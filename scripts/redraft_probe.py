"""The offline proof of the new document: the Writer's wording in the author's own file, its download, and the run on
paper (V2.1). On scripts.document_probe's files, scripts.document_run_probe's fake model and the page's own code.

    source guard.sh; python -m scripts.redraft_probe --offline [PART ...]     # free to run side by side

    word, slides   every place of every test file changed four ways, in every form: the new file read again; our changes
                   accepted, and refused, by code of this file's own; every untouched part the same bytes; highlights
    look           bold, a link and a colour inside a paragraph that changes, and runs split as Word leaves them
    cannot         each kind of place that can't be changed safely is left as it was, and listed
    route          the right file, the same words saved again, another file; nothing kept, logged or named
    ticks          a place is told only when its change is whole; a stream that breaks, Stop and a failed call
    page           the tab while the Writer works and after it, and the download line, by the page's own code
    print          the run on paper: every line is in the report or the tab; a serious finding first; HTML is text
"""

import argparse
import asyncio
import contextlib
from collections import Counter
import io
import json
import logging
import os
import re
import sys
import zipfile

from lxml import etree

import scripts.document_probe as dp
import scripts.document_run_probe as drp
import scripts.writer_probe as wp
from document.read import DocumentRefused, read_document
from document.redraft import AUTHOR, NO_TRACKING, OTHER_FILE, check_same, redrafted

RESULTS, check = drp.RESULTS, drp.check
WHEN = "2026-01-31T10:00:00Z"
W, A = dp.SPACES["w"], dp.SPACES["a"]
GAP = "[how many?]"
VERSION = {"word": "docx", "slides": "pptx"}


# ---------------------------------------------------------------- a file, taken apart by this probe alone

def tag(name: str) -> str:
    prefix, _, local = name.partition(":")
    return f"{{{dp.SPACES[prefix]}}}{local}"


def parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def ours(e) -> bool:
    return e.get(tag("w:author")) == AUTHOR


def unwrap(e) -> None:
    for child in list(e):
        e.addprevious(child)
    e.getparent().remove(e)


def resolved(xml: bytes, accept: bool):
    """The part with our tracked changes accepted, or refused, as Word does it. Anyone else's are not touched."""
    root = etree.fromstring(xml)
    for mark in [e for e in root.iter(tag("w:ins")) if ours(e) and e.getparent().tag == tag("w:rPr")]:
        props, paragraph = mark.getparent(), next(mark.iterancestors(tag("w:p")))
        props.remove(mark)
        if not accept:
            paragraph.set("ours", "1")
        if not len(props):
            props.getparent().remove(props)
    for name, stays in (("w:ins", accept), ("w:del", not accept)):
        for e in [e for e in root.iter(tag(name)) if ours(e)]:
            for t in e.iter(tag("w:delText")):
                t.tag = tag("w:t")
            unwrap(e) if stays else e.getparent().remove(e)
    for p in [p for p in root.iter(tag("w:p")) if p.get("ours")]:
        if [c for c in p if c.tag != tag("w:pPr")]:
            raise AssertionError("words of someone else's in a paragraph of ours")
        p.getparent().remove(p)
    return root


def shape(node):
    """An element as nested tuples, for comparing: neighbouring runs of one look are one, and an empty one is none."""
    if not isinstance(node.tag, str):
        return None
    kids = []
    for c in filter(None, map(shape, node)):
        name, attributes, text, inner = c
        run, words = name in (tag("w:r"), tag("a:r")), name in (tag("w:t"), tag("w:delText"), tag("a:t"))
        look = [x for x in inner if x[0] in (tag("w:rPr"), tag("a:rPr"))] if run else []
        if run and len(inner) == len(look) or words and not text or name in (tag("w:hyperlink"), tag("w:pPr"), tag("w:rPr")) and not inner:
            continue
        last = kids[-1] if kids else None
        if words and last and last[0] == name:
            kids[-1] = (name, attributes, last[2] + text, inner)
        elif run and last and last[:2] == (name, attributes) and [x for x in last[3] if x[0] in (tag("w:rPr"), tag("a:rPr"))] == look:
            joined = [*last[3]]
            for x in inner[len(look):]:
                if joined[-1][0] == x[0] in (tag("w:t"), tag("w:delText"), tag("a:t")):
                    joined[-1] = (x[0], x[1], joined[-1][2] + x[2], x[3])
                else:
                    joined.append(x)
            kids[-1] = (name, attributes, last[2], tuple(joined))
        else:
            kids.append(c)
    space = "{http://www.w3.org/XML/1998/namespace}space"
    text = (node.text or "") if not len(node) and node.tag in (tag("w:t"), tag("w:delText"), tag("a:t"), tag("w:instrText")) else (node.text or "").strip()
    return node.tag, tuple(sorted((k, v) for k, v in node.attrib.items() if k != space)), text, tuple(kids)


def highlighted(data: bytes) -> list[str]:
    """Each stretch of words under a yellow highlight, in order; not those that are cut."""
    out = []
    for name, xml in parts(data).items():
        if not re.fullmatch(r"(word/(document|footnotes|endnotes)|ppt/(slides|notesSlides)/\w+)\.xml", name):
            continue
        last = None
        for run in etree.fromstring(xml).iter(tag("w:r"), tag("a:r")):
            mark = run.find(f"{tag('w:rPr')}/{tag('w:highlight')}")
            slide = run.find(f"{tag('a:rPr')}/{tag('a:highlight')}/{tag('a:srgbClr')}")
            words = "".join(t.text or "" for t in run.iter(tag("w:t"), tag("a:t")))
            if not words or not (mark is not None and mark.get(tag("w:val")) == "yellow" or slide is not None and slide.get("val") == "FFFF00"):
                last = None if words else last
                continue
            if last is not None and last == run.getparent():
                out[-1] += words
            else:
                out.append(words)
            last = run.getparent()
    return out


# ---------------------------------------------------------------- every place of every test file

def swap(text):  # a word in the middle for two and a gap
    found = list(re.finditer(r"[^\W_]+", text))
    if not found:
        return None
    w = found[len(found) // 2]
    return text[:w.start()] + f"kestrel {GAP}" + text[w.end():]


def edges(text):  # a word more at the start of every cell, line and piece, and its last word gone
    return None if "|" in text else re.sub(r"\s*\S+$", "", "Kestrel " + text) + f" {GAP}"


def anew(text):  # nothing of the old, but as many rows, cells and lines
    return "\n".join("|".join(" kestrel anew " if c.strip() else c for c in line.split("|")) for line in text.split("\n"))


WAYS = {"a word": swap, "the edges": edges, "all of it": anew, "a new piece after it": lambda text: f"A piece of its own, by the kestrel {GAP}."}


def changes_of(record, way: str) -> list[dict]:
    pieces = [(p.id, "heading", p.heading) for p in record.parts] + [(b.id, b.kind, b.text) for p in record.parts for b in p.blocks]
    out = []
    for place, kind, text in pieces:
        new = WAYS[way](text) if text else None
        if new:
            marks = [(m.start(), m.end()) for m in re.finditer(re.escape(GAP), new)]
            out.append({"place": place, "kind": "insert_after" if "after" in way else "replace", "text": new, "old": text, "marks": marks, "of": kind})
    return out


def reads(record) -> list[tuple[str, str]]:
    return [x for p in record.parts for x in [("heading", p.heading), *((b.kind, b.text) for b in p.blocks)]]


def as_read(text: str, kind: str) -> str:
    return "\n".join(" | ".join(c.strip() for c in line.split("|")) for line in text.split("\n")) if kind == "table" else re.sub(r"\s+", " ", text).strip() if kind == "heading" else text.strip()


def in_place(record, new, put) -> str:
    """Nothing, or what is wrong: each changed piece reads as exactly its new text, and every other as it did."""
    now = reads(new)
    if put and put[0]["kind"] == "replace":
        by = {c["place"]: as_read(c["text"], c["of"]) for c in put}
        want = [by.get(i, t) for p in record.parts for i, t in [(p.id, p.heading), *((b.id, b.text) for b in p.blocks)]]
        return next((f"{got[1][:60]!r} for {w[:60]!r}" for got, w in zip(now, want) if got[1] != w), "" if len(now) == len(want) else "another number of pieces")
    text = put[0]["text"] if put else None
    if [x for x in now if x[1] != text] != reads(record):
        return "an old piece reads otherwise"
    after, last = [], None
    for kind, t in now:
        if t == text:
            after.append(last)
        elif kind not in ("text_box", "diagram"):
            last = t
    return "" if after == [c["old"] for p in record.parts for c in put if c["place"].split(".")[0] == p.id] or Counter(after) == Counter(c["old"] for c in put) else "a new piece stands elsewhere"


def everywhere(label: str, data: bytes) -> dict[tuple[str, str], int]:
    """All four ways and every form over one file. Gives how many places were refused, by kind and reason."""
    record, was, refused = read_document(data), parts(data), Counter()
    forms = ("tracked", "clean") if record.format == "docx" else ("clean",)
    wrong, put_in, told = [], 0, 0
    for way in WAYS:
        changes = changes_of(record, way)
        made = {f: redrafted(data, changes, f, WHEN) for f in forms}
        for form, got in made.items():
            def say(ok, what, detail=""):
                if not ok:
                    wrong.append(f"{way}, {form}: {what} {detail}")
            put = [changes[n] for n in got.put_in]
            told += len(changes)
            put_in += len(put)
            say(sorted([*got.put_in, *(n for n, _ in got.not_in)]) == list(range(len(changes))), "every change is put in or listed")
            refused.update((changes[n]["of"], why, "after" in way) for n, why in got.not_in)
            new = read_document(got.data)
            say(not in_place(record, new, put), "the new file read again", in_place(record, new, put))
            now = parts(got.data)
            held = [n for n in was if now.get(n) != was[n]]
            say(list(now) == list(was) and all(re.fullmatch(r"(word/(document|footnotes|endnotes)|ppt/(slides/slide|notesSlides/notesSlide)\d+)\.xml|word/(document|footnotes|endnotes)\.xml", n) for n in held),
                "untouched parts are the same bytes", held)
            say(put or got.data == data, "with nothing to put in, the file is the same bytes")
            before = highlighted(data)
            say(sorted(highlighted(got.data)) == sorted([*before, *(GAP for c in put for _ in c["marks"])]) or any(c["of"] == "text_box" for c in put),
                "every gap is highlighted, and nothing else", highlighted(got.data)[:4])
            if form == "tracked":
                for n in held:
                    say(shape(resolved(now[n], False)) == shape(etree.fromstring(was[n])), "refusing every change gives the original back", n)
                    ids = [e.get(tag("w:id")) for e in etree.fromstring(now[n]).iter(tag("w:ins"), tag("w:del")) if ours(e)]
                    say(len(set(ids)) == len(ids) and all(e.get(tag("w:date")) == WHEN for e in etree.fromstring(now[n]).iter() if ours(e)), "ids are single, and dated when the draft was made")
        if len(made) == 2:
            a, b = (parts(made[f].data) for f in forms)
            if made["tracked"].put_in != made["clean"].put_in or any(shape(resolved(a[n], True)) != shape(etree.fromstring(b[n])) for n in a if a[n] != was[n]):
                wrong.append(f"{way}: accepting every change gives the clean copy")
    check(not wrong, f"{label}: {put_in} of {told} changes in, each exactly, and all else as it was", wrong[:4])
    return refused


def test_files(kind: str) -> list[tuple[str, bytes]]:
    """Every file scripts.document_probe reads, and the invented plan."""
    with contextlib.redirect_stdout(io.StringIO()):
        for part in ("word", "slides", "long"):
            dp.PARTS[part]()
    held = [*dp.files, ("the invented plan", drp.village())]
    return [(n, d) for n, d in held if read_document(d).format == VERSION[kind]]


def sweep(kind: str) -> None:
    total = Counter()
    for label, data in test_files(kind):
        total += Counter(everywhere(label, data))
    print("      refused:", *(f"{k} {'after ' if after else ''}{why} {n};" for (k, why, after), n in sorted(total.items())))
    return total


# What is refused as "unsafe" in the test files, and why it is right to: words in a field's code, a symbol, ruby text, a
# paragraph that runs on into the next because its end was deleted, a table whose cells aren't all the reader's own.
UNSAFE = {"paragraph": 22, "table": 10}


def part_word() -> None:
    total = sweep("word")
    unsafe = {k: n for (k, why, _), n in total.items() if why == "unsafe"}
    check(unsafe == UNSAFE, "word: what is refused only as unsafe is what was looked at, one by one", unsafe)
    check(not any(k in ("heading", "list_item") for k, _, _ in total), "word: every heading and list item can be changed, and followed", total)


def part_slides() -> None:
    total = sweep("slides")
    check({why for _, why, _ in total} == {"kind", "field"}, "slides: nothing is refused but a chart, a diagram, a field, and a piece after what holds none", total)
    data = dp.board()
    try:
        redrafted(data, changes_of(read_document(data), "a word"), "tracked", WHEN)
        said = ""
    except DocumentRefused as refusal:
        said = str(refusal)
    check(said == NO_TRACKING, "slides: tracked changes are refused in a sentence", said)


# ---------------------------------------------------------------- what the words look like

def looks(data: bytes) -> list[tuple[str, str]]:
    """(word, its look) of the first paragraph that has a link: B bold, C coloured, L in a link, H highlighted."""
    for name in ("word/document.xml", "ppt/slides/slide1.xml"):
        if name not in parts(data):
            continue
        root = resolved(parts(data)[name], True)
        p = next(p for p in root.iter(tag("w:p"), tag("a:p")) if any(e.tag in (tag("w:hyperlink"), tag("a:hlinkClick")) for e in p.iter()))
        chars = []
        for run in p.iter(tag("w:r"), tag("a:r")):
            props = next((c for c in run if c.tag in (tag("w:rPr"), tag("a:rPr"))), None)
            has = lambda *names: props is not None and any(props.find(tag(n)) is not None for n in names)  # noqa: E731
            look = ("B" if has("w:b") or props is not None and props.get("b") == "1" else "") + ("C" if has("w:color", "a:solidFill") else "") + (
                "L" if has("a:hlinkClick") or run.getparent().tag == tag("w:hyperlink") else "") + ("H" if has("w:highlight", "a:highlight") else "")
            chars += [(c, look) for t in run.iter(tag("w:t"), tag("a:t")) for c in t.text or ""]
        out = []
        for m in re.finditer(r"\S+", "".join(c for c, _ in chars)):
            out.append((m.group(0), "|".join(dict.fromkeys(look for _, look in chars[m.start():m.end()]))))
        return out
    return []


def split_paragraph() -> dict[str, bytes]:
    """One paragraph as an author leaves it: each run cut in odd places."""
    red = '<w:color w:val="C00000"/>'
    in_word = dp.word(dp.p(
        dp.t("T") + dp.t("he ") + dp.t("pay", "<w:b/>") + '<w:proofErr w:type="spellStart"/>' + dp.t("ment", "<w:b/>") + dp.t(" i") + dp.t("s ")
        + f'<w:hyperlink r:id="rIdNone">{dp.t("due n", "<w:u/>")}{dp.t("ow", "<w:u/>")}</w:hyperlink>' + dp.t(" by ") + dp.t("mid", red) + dp.t("night", red)
        + dp.t(" on Fri") + '<w:bookmarkStart w:id="7" w:name="held"/>' + dp.t("day") + dp.t(".")), dp.p(dp.t("Left alone.")))

    def run(text, props="", attributes=""):
        return f"<a:r><a:rPr{attributes}>{props}</a:rPr><a:t>{text}</a:t></a:r>"
    fill, link = '<a:solidFill><a:srgbClr val="C00000"/></a:solidFill>', '<a:hlinkClick r:id="rIdNone"/>'
    line = "<a:p>" + "".join([run("T"), run("he "), run("pay", "", ' b="1"'), run("ment", "", ' b="1"'), run(" i"), run("s "), run("due n", link), run("ow", link), run(" by "),
                              run("mid", fill), run("night", fill), run(" on Fri"), run("day"), run(".")]) + "</a:p>"
    return {"Word": in_word, "PowerPoint": dp.deck(("", [dp.sp(line)], "", False))}


def part_look() -> None:
    old = "The payment is due now by midnight on Friday."
    for kind, data in split_paragraph().items():
        record = read_document(data)
        place, was = next((b.id, b.text) for x in record.parts for b in x.blocks)
        plain = [(w, {"payment": "B", "due": "L", "now": "L", "midnight": "C"}.get(w, "")) for w in old.split()]
        check(was == old and looks(data) == plain, f"look, {kind}: the paragraph is the one meant", (was, looks(data)))
        ways = {"a plain word changes": (old.replace("Friday", "Monday"), {"Friday.": [("Monday.", "")]}),
                "the bold word changes": (old.replace("payment", "deposit"), {"payment": [("deposit", "B")]}),
                "a word in the link changes": (old.replace("now", "soon"), {"now": [("soon", "L")]}),
                "the coloured word changes": (old.replace("midnight", "noon"), {"midnight": [("noon", "C")]}),
                "a word goes in after the bold one": (old.replace("payment", "payment plan"), {"payment": [("payment", "B"), ("plan", "B")]}),
                "a word goes in after the link": (old.replace("now", "now, always"), {"now": [("now,", "L|"), ("always", "")]}),
                "a gap goes in": (old.replace("Friday", "[which day?]"), {"Friday.": [("[which", "H"), ("day?].", "H|")]})}
        for name, (new, swaps) in ways.items():
            want = [x for pair in plain for x in swaps.get(pair[0], [pair])]
            marks = [(m.start(), m.end()) for m in re.finditer(r"\[.*?\]", new)]
            change = [{"place": place, "kind": "replace", "text": new, "old": old, "marks": marks}]
            for form in ("tracked", "clean") if kind == "Word" else ("clean",):
                got = redrafted(data, change, form, WHEN)
                check(got.put_in == (0,) and looks(got.data) == want, f"look, {kind}, {form}: {name}, and every other keeps its look", looks(got.data))
                if form == "tracked":
                    cut = [t.text for t in etree.fromstring(parts(got.data)["word/document.xml"]).iter(tag("w:delText"))]
                    check(len("".join(cut)) < 12, f"look, {kind}: {name}: only the words that changed are cut", cut)
                    names = [e.tag for e in etree.fromstring(parts(got.data)["word/document.xml"]).iter() if e.tag in (tag("w:bookmarkStart"), tag("w:proofErr"))]
                    check(len(names) == 2, f"look, {kind}: {name}: what stands between the runs is still there")
    data = drp.village()
    record = read_document(data)
    item = next(b for x in record.parts for b in x.blocks if b.kind == "paragraph")
    made = redrafted(data, [{"place": item.id, "kind": "insert_after", "text": "One more.", "old": item.text, "marks": []}], "tracked", WHEN).data
    held = list(etree.fromstring(parts(made)["word/document.xml"]).iter(tag("w:p")))
    n = next(i for i, x in enumerate(held) if "".join(t.text for t in x.iter(tag("w:t"))) == "One more.")
    style = lambda x: [e.get(tag("w:val")) for e in x.iter(tag("w:pStyle"))]  # noqa: E731
    check(style(held[n]) == style(held[n - 1]), "look: a new piece has the style of the one it follows")
    listed = dp.word(dp.p(dp.t("An item"), props='<w:numPr><w:ilvl w:val="0"/><w:numId w:val="77"/></w:numPr>'), dp.p(dp.t("After")))
    got = read_document(redrafted(listed, [{"place": "D0.1", "kind": "insert_after", "text": "Another", "old": "An item", "marks": []}], "clean", WHEN).data)
    check([(b.kind, b.text) for b in got.parts[0].blocks][:2] == [("list_item", "An item"), ("list_item", "Another")], "look: a new piece after a list item is one too")


# ---------------------------------------------------------------- what can't go in

def part_cannot() -> None:
    page_break, section = '<w:r><w:br w:type="page"/></w:r>', "<w:sectPr/>"
    table = dp.tbl(dp.row(dp.cell(dp.p(dp.t("Item"))), dp.cell(dp.p(dp.t("Cost")))), dp.row(dp.cell(dp.p(dp.t("Oil"))), dp.cell(dp.p(dp.t("Two")))))
    held = dp.word(
        dp.p(dp.t("An open line.")), table, dp.p(dp.t("Kept ") + dp.tracked("ins", dp.t("theirs"))), dp.p(dp.t("On ") + dp.field("DATE", dp.t("a day in June"))),
        dp.p(dp.t("Before") + page_break + dp.t("behind")), dp.p(dp.t("A section ends."), props=section),
        "<w:sdt><w:sdtPr><w:dataBinding/></w:sdtPr><w:sdtContent>" + dp.p(dp.t("Filled in elsewhere")) + "</w:sdtContent></w:sdt>", dp.p(dp.t("Last line.")))
    record = read_document(held)
    at = {b.text: b.id for x in record.parts for b in x.blocks}
    grid = "Item | Cost\nOil | Two"

    def change(old, new, kind="replace", place=None):
        return {"place": place or at[old], "kind": kind, "text": new, "old": old, "marks": []}
    good = change("Last line.", "Last line of all.")
    cases = [("a table with a row more", "shape", [change(grid, grid + "\nWick | One")]), ("a table with a cell fewer", "shape", [change(grid, "Item | Cost\nOil")]),
             ("a piece with someone's tracked changes", "tracked", [change("Kept theirs", "Kept ours")]), ("a new piece after one", "tracked", [change("Kept theirs", "More", "insert_after")]),
             ("words in a field", "field", [change("On a day in June", "On a day in July")]), ("a box that is filled in elsewhere", "field", [change("Filled in elsewhere", "Filled in here")]),
             ("a page break that would go", "section", [change("Before\nbehind", "Before and behind")]), ("a new piece after a section's end", "section", [change("A section ends.", "More", "insert_after")]),
             ("a place changed twice", "twice", [change("An open line.", "A shut line."), change("An open line.", "No line.")]), ("a place that isn't there", "no_place", [change("x", "y", place="D9.9")]),
             ("a piece that reads otherwise", "other_words", [change("Another line.", "y", place=at["An open line."])]), ("nothing in place of a piece", "empty", [change("An open line.", " ")])]
    for form in ("tracked", "clean"):
        for name, why, changes in cases:
            alone, beside = redrafted(held, changes, form, WHEN), redrafted(held, [*changes, good], form, WHEN)
            check(alone.data == held and alone.not_in == tuple((n, why) for n in range(len(changes))), f"cannot, {form}: {name}: left as it was, and listed", alone.not_in)
            check(beside.put_in == (len(changes),) and beside.not_in == alone.not_in and not in_place(record, read_document(beside.data), [{**good, "of": "paragraph"}]),
                  f"cannot, {form}: {name}: and what can go in beside it does", (beside.put_in, beside.not_in))
    got = redrafted(held, [change("On a day in June", "Set on a day in June"), change("Kept theirs", "Kept ours")], "tracked", WHEN)
    check(got.put_in == (0,) and b"instrText" in parts(got.data)["word/document.xml"], "cannot: words beside a field can change, and the field stays", got.not_in)
    big, slides = dp.policy(), dp.board()
    for name, data, kind in (("diagram in Word", big, "diagram"), ("chart in PowerPoint", slides, "chart"), ("diagram in PowerPoint", slides, "diagram")):
        found = next(b for x in read_document(data).parts for b in x.blocks if b.kind == kind)
        got = redrafted(data, [{"place": found.id, "kind": "replace", "text": "New words", "old": found.text, "marks": []}], "clean", WHEN)
        check(got.data == data and got.not_in == ((0, "kind"),), f"cannot: a {name}: left as it was, and listed", got.not_in)


# ---------------------------------------------------------------- the download

def saved_again(data: bytes) -> bytes:
    """The same words, as a program leaves them that has opened the file and saved it."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, held in parts(data).items():
            z.writestr(name, held)
    return out.getvalue()


WRITES: list[str] | None = None  # while a list: every file opened for writing, anywhere


def _watch(event, args) -> None:
    if WRITES is not None and event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        mode, flags = args[1] or "", args[2] or 0
        if set(mode) & set("wax+") or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            WRITES.append(str(args[0]))


async def part_route() -> None:
    global WRITES
    sys.addaudithook(_watch)
    data, held = drp.village(), drp.held()
    text = f"One gift from Periander pays for the first winter of the {drp.MARK} room. The second needs [how much?]."
    script, spread = drp.place_of(held.given.text, "<script>"), drp.place_of(held.given.text, "Word of the")

    def writer(sent):
        made = wp.writes(text=text)(sent)
        ids = made["changes"][0]["comments"]
        made["changes"] += [{"place": script, "kind": "replace", "comments": ids[:1], "text": "What a careful clerk typed.", "why": "Careless."},
                            {"place": spread, "kind": "insert_after", "comments": ids[:1], "text": "Someone is named to spread it.", "why": "Nobody was."},
                            {"place": "D77.1", "kind": "replace", "comments": ids[:1], "text": "Nowhere.", "why": "A slip."}]
        return made
    model = wp.Model(drp.HUB, drp.good_points(held.given.text), drp.alone, writer=writer)
    logged, printed = io.StringIO(), io.StringIO()
    handler, root = logging.StreamHandler(logged), logging.getLogger()
    level = root.level
    async with wp.serving(model) as (server, http):
        run_id, second = await wp.source_run(server, http, model), await wp.source_run(server, http, model)
        ids = [n["id"] for n in (await http.get(f"/view/runs/{run_id}/comments")).json()["notes"]]
        await wp.follow(http, f"/view/runs/{run_id}/write", {"notes": [{"id": i} for i in ids]})
        got = (await http.get(f"/view/runs/{run_id}/comments")).json()
        draft = got["draft"]["run_id"]
        bare = wp.Model(drp.HUB, triage=drp.probe.TRIAGE)
        with drp.faked(bare):
            _, plain, _ = await drp.run(bare)
        folders, was, n = wp.folders(), {r: wp.hashes(r) for r in (run_id, second, draft)}, len(model.sent)
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)

        async def ask(file=data, run=run_id, **more):
            body = {"document": wp.b64(file) if isinstance(file, bytes) else file, "draft": draft, "form": "tracked", **more}
            return await http.post(f"/view/runs/{run}/document", json=body)
        WRITES = []
        try:
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
                good, clean, again = await ask(), await ask(form="clean"), await ask(saved_again(data))
                left = await ask(leave_out=[0])
                other = await ask(drp.village(extra=("One more line.",)))
                bad = [await ask(b"not a document"), await ask("not base64!"), await ask(draft=run_id), await ask(run=second), await ask(run=plain.name), await ask(form="pdf"), await ask(run="20260101T000007Z-0000"),
                       await http.post(f"/view/runs/{run_id}/document", json={"document": "", "draft": draft, "form": "clean", "name": wp.FILE_NAME})]
                cross = await http.post(f"/view/runs/{run_id}/document", json={}, headers={"sec-fetch-site": "cross-site"})
        finally:
            opened, WRITES = WRITES, None
            root.removeHandler(handler)
            root.setLevel(level)
        after = wp.folders(), {r: wp.hashes(r) for r in was}, len(model.sent)
    if good.status_code != 200:
        raise RuntimeError(f"{good.status_code} {good.text[:300]}")
    said = json.loads(good.headers["x-redraft"])
    record, new = read_document(data), read_document(good.content)
    changes = [{"place": drp.place_of(held.given.text, "One gift pays"), "text": text}, {"place": script, "text": "What a careful clerk typed."}]
    by = {b.id: b.text for x in record.parts for b in x.blocks}
    put = [{**c, "kind": "replace", "of": "paragraph", "old": by[c["place"]]} for c in changes]
    spread_new = "Someone is named to spread it."
    now = [t for _, t in reads(new)]
    check(good.status_code == 200 and said["put_in"] == [0, 1, 2] and said["not_in"] == [[3, "no_place"]] and now.index(spread_new) == now.index(by[spread]) + 1, "route: the new file has what can go in, and says what can't", said)
    check([t for t in now if t != spread_new] == [{c["place"]: c["text"] for c in put}.get(i, t) for p in record.parts for i, t in [(p.id, p.heading), *((b.id, b.text) for b in p.blocks)]],
          "route: each changed piece has its new text, and every other its old")
    check((said["gaps"], said["facts"]) == (1, 1) and sorted(highlighted(good.content)) == sorted(highlighted(clean.content)) == ["Periander", "[how much?]"],
          "route: the gap and the name that is nowhere are highlighted in both forms, and counted", (said, highlighted(good.content), highlighted(clean.content)))
    check([(c["gaps"], c["facts"]) for c in got["draft"]["changes"]] == [(1, 1), (0, 0), (0, 0), (0, 0)], "route: and the tab counts the same", [(c["gaps"], c["facts"]) for c in got["draft"]["changes"]])
    marks = [e for e in etree.fromstring(parts(good.content)["word/document.xml"]).iter(tag("w:ins"), tag("w:del"))]
    made = wp.payload([e for e in wp.events_of(draft)], "writer_output") and next(e["ts"] for e in wp.events_of(draft) if e["type"] == "writer_output")
    check(marks and {(e.get(tag("w:author")), e.get(tag("w:date"))) for e in marks} == {("Agent Choir", made[:19] + "Z")}, "route: tracked changes are by Agent Choir, dated when the draft was made")
    check(again.status_code == 200 and [t for _, t in reads(read_document(again.content))] == now, "route: the same words, saved again, are taken")
    check(json.loads(left.headers["x-redraft"])["put_in"] == [1, 2] and [t for _, t in reads(read_document(left.content))] == [by[put[0]["place"]] if t == text else t for t in now]
          and json.loads(left.headers["x-redraft"])["gaps"] == 0, "route: a change that is left out is not in the file, nor counted", left.headers["x-redraft"])
    check(other.status_code == 422 and other.json()["detail"] == OTHER_FILE, "route: another file is refused in a sentence", other.text[:200])
    check([r.status_code for r in bad] == [422, 422, 422, 422, 404, 422, 404, 422] and cross.status_code == 403, "route: what can't be read, another run's draft, a run without a document, and a name are refused",
          ([r.status_code for r in bad], cross.status_code))
    check(after == (folders, was, n) and not opened, "route: nothing is kept: no file is written anywhere, no run touched, no call made", opened)
    words = logged.getvalue() + printed.getvalue()
    check(drp.MARK not in words and "Periander" not in words and wp.FILE_NAME not in words, "route: nothing of the document is logged or printed", words[:300])
    check(drp.MARK not in json.dumps(dict(good.headers)) and "content-disposition" not in good.headers and good.headers["cache-control"] == "no-store", "route: no word of it in a header, and no name", dict(good.headers))
    check(check_same(data, "", record.text_sha256).text_sha256 == record.text_sha256, "route: the file is known by its words alone")


# ---------------------------------------------------------------- a place is told when its change is whole

AWKWARD = [("D1.1", 'He said "no}]," and {left}: [a, "b"]'), ("D2.3", "Back\\slash at the end \\"), ("S4.2", "é \u2014 🕯 }\n]\t"), ("D9.1", '"place": "D1.1", "text": "x"}'), ("D5.2", "")]


def part_ticks() -> None:
    from choir.writer import ChangeReader
    changes = [{"place": p, "kind": "replace", "comments": ["C1", "{C2}"], "text": t, "why": 'Why "}" and ]'} for p, t in AWKWARD]
    changes[1] = dict(reversed(changes[1].items()))  # its text before its place
    for how, raw in (("close", json.dumps({"changes": changes, "not_changed": [{"comment": "C9", "why": '{"place": "D8.8", "text": "no"}'}]}, separators=(",", ":"))),
                     ("spaced and escaped", json.dumps({"not_changed": [{"place": "D8.8", "text": "no"}], "changes": changes}, indent=1, ensure_ascii=True)),
                     ("plain letters", json.dumps({"changes": changes, "not_changed": []}, ensure_ascii=False))):
        at, ends = raw.index("[", raw.index('"changes"')) + 1, []
        begins = raw.index("{", at)
        for _ in changes:
            _, at = json.JSONDecoder().raw_decode(raw, raw.index("{", at))
            ends.append(at)
        for step in (1, 2, 3, 7, 50, len(raw)):
            told, upto = [], 0
            reader = ChangeReader(lambda x: told.append((x["place"], upto)))
            for upto in [*range(step, len(raw), step), len(raw)]:
                reader(raw[:upto], 1)
            whole = lambda n: min(-(-n // step) * step, len(raw))  # noqa: E731, B023  the first piece that has it all
            want = [(None, whole(begins + 1)), *((p, whole(e)) for (p, _), e in zip(AWKWARD, ends))]
            check(told == want, f"ticks, {how}, {step} at a time: each place once, as its closing bracket comes, and never before", (told, want))
    told = []
    reader = ChangeReader(told.append)
    raw = json.dumps({"changes": changes})
    reader(raw[:raw.index("D2.3") + 2], 1)
    check([x["place"] for x in told] == [None, "D1.1"], "ticks: a stream that breaks has told only what was whole", told)
    reader(raw, 2)
    check([(x["attempt"], x["place"]) for x in told[2:]] == [(2, None), *((2, p) for p, _ in AWKWARD)], "ticks: a new attempt begins again", told)
    told.clear()
    for piece in ('{"changes": []}', "not json at all }]", '{"changes": [{"place": "D1.1"}]}', '{"changes": [{"text": "x"}, {"place": "D1.'):
        ChangeReader(told.append)(piece, 1)
    check(all(x["place"] is None for x in told), "ticks: an answer with no whole change ticks nothing", told)


async def live_ticks() -> None:
    """The same through the app: the rings, and what is left when it fails."""
    model = wp.Model(drp.HUB, drp.good_points(drp.held().given.text), drp.alone, writer=wp.writes())
    async with wp.serving(model) as (server, http):
        run_id = await wp.source_run(server, http, model)
        url, first = f"/view/runs/{run_id}/write", (await http.get(f"/view/runs/{run_id}/comments")).json()
        _, rings, _ = await wp.follow(http, url, {"notes": [{"id": n["id"]} for n in first["notes"]]})
        place = drp.place_of(drp.held().given.text, "One gift pays")
        told = [r for r in rings if r["type"] == "writer_progress"]
        check([(r["place"], r["attempt"]) for r in told] == [(None, 1), (place, 1)] and all(set(r) == {"run_id", "seq", "type", "attempt", "place"} for r in told), "ticks: the page hears the place and no word of it", told)
        check(rings.index(told[-1]) < next(i for i, r in enumerate(rings) if r["type"] == "writer_output") and all(set(r) == {"run_id", "seq", "type"} for r in rings if r not in told),
              "ticks: before the draft is in, and every other ring is as it was")
        check([e["payload"] for e in wp.events_of(rings[0]["run_id"]) if e["type"] == "writer_progress"] == [{k: r[k] for k in ("attempt", "place")} for r in told], "ticks: the trace holds each first")


# ---------------------------------------------------------------- the page, by its own code

FLOW = ("sentence", "ticked", "getNotes", "heard", "draft", "base64", "renamed", "takeAway", "pickAgain", "MOST", "leftover")


def page(code: str, data, extra=()):
    names = [n for n in dict.fromkeys([*wp.WORDS, *FLOW, *extra]) if n != "sendable"]
    before = f"{wp.comments_js()} globalThis.sendable = () => {{}}; globalThis.paneHtml = () => ''; const saves = []; globalThis.save = (blob, name) => saves.push(name); V = {{cast: [], run: {{document: true, status: 'complete'}}}}; notes = {{run: 'r', data: {json.dumps(data)}}};"
    return wp.ran(before + code, *names)


async def part_page() -> None:
    evil = "<img src=x onerror=alert(1)>"
    held = drp.held()
    text = f"One gift from Periander pays {evil} for it. The second needs [how much?]."
    model = wp.Model(drp.HUB, drp.good_points(held.given.text), drp.alone, writer=wp.writes(text=text))
    async with wp.serving(model) as (server, http):
        run_id = await wp.source_run(server, http, model)
        plain = (await http.get(f"/view/runs/{run_id}/comments")).json()
        ids = [n["id"] for n in plain["notes"]]
        await wp.follow(http, f"/view/runs/{run_id}/write", {"notes": [{"id": i} for i in ids]})
        data = (await http.get(f"/view/runs/{run_id}/comments")).json()
    D = data["draft"]["run_id"]
    place, script = (drp.place_of(held.given.text, x) for x in ("One gift pays", "<script>"))

    # "Use them all and redraft", and the picture while the Writer works
    top = page("return PANE.comments();", plain)
    check(top.index('id="useall"') < top.index('class="note"') and "Use them all and redraft" in top and "Draft new wording" in top and "disabled" not in top[top.index('id="useall"'):top.index('id="useall"') + 40],
          "page: the main button is at the top, and the other stays")
    rings = lambda *more: json.dumps([{"type": "run_started"}, *more])  # noqa: E731
    works = f"""const seen = []; eachRing = async (reply, heard) => {{ for (const r of RINGS) {{ heard(r); seen.push(PANE.comments()); }} END }}; ticks.r = {{{ids[0]}: {{on: false, adds: 'twelve'}}}};
        answers = [said(200, {{}}), said(200, {json.dumps(data)})]; await draft(true); return {{seen, body: JSON.parse(calls[0][1].body), ticks, told: toldOf.r, drafting, after: PANE.comments(), same: JSON.stringify(notes.data) === {json.dumps(json.dumps(plain, separators=(",", ":"), ensure_ascii=False))}}};"""
    begun, whole = {"type": "writer_progress", "attempt": 1, "place": None}, {"type": "writer_progress", "attempt": 1, "place": place}
    got = page(works.replace("RINGS", rings(begun, whole, {"type": "run_complete"})).replace("END", ""), plain)
    check([n["id"] for n in got["body"]["notes"]] == ids and got["body"]["notes"][0]["adds"] == "twelve" and all(got["ticks"]["r"][i]["on"] for i in ids), "page: it ticks every one and keeps what was typed", (got["told"], got["ticks"]))
    start, first, then = got["seen"][:3]
    ok = lambda html: re.findall(r'<li class="ok"[^>]*>(?s:.*?)</li>', html)  # noqa: E731
    check("The Writer is redrafting your document" in start and 'class="scene"' in start and "The Writer is reading." in start and "<li" not in start[start.index('id="places"'):start.index("</section>")],
          "page: before anything can be told, only that the Writer is reading")
    listed = first[first.index('id="places"'):first.index("</section>")]
    check(not ok(first) and place in listed and script in listed and "Money" in listed and "reading" not in listed, "page: then the places by their headings, none ticked", listed[:300])
    check(len(ok(then)) == 1 and place in ok(then)[0], "page: a place is ticked when its change is whole, and no other", ok(then))
    again = page(works.replace("RINGS", rings(begun, whole, {"type": "round_trip_retry"}, {**begun, "attempt": 2})).replace("END", ""), plain)
    check("The Writer is reading." in again["seen"][3] and not ok(again["seen"][4]), "page: a second attempt takes the ticks away")
    check(got["drafting"] is None and 'id="atwork"' not in got["after"] and 'id="take"' in got["after"], "page: and at the end the draft and its download are there")
    for name, how, says in (("a stream that breaks", "throw new Error('cut');", "The draft failed"), ("Stop", "drafting.stopped = true; throw new Error('aborted');", "Stopped, so"), ("a failed call", "heard({type: 'run_failed'});", "The draft failed")):
        bad = page(works.replace("RINGS", rings(begun, whole)).replace("END", how), plain)
        check(bad["same"] and not any(t["on"] for t in bad["ticks"]["r"].values()) and bad["ticks"]["r"][ids[0]]["adds"] == "twelve" and bad["told"].startswith(says) and 'id="atwork"' not in bad["after"],
              f"page: {name} leaves the recommendations, the ticks and what was typed as they were, and says so", (bad["told"], bad["ticks"]))

    # the download
    none = page("return PANE.comments();", data)
    check("Pick the same file again, so the new wording can go into it." in none and "data-take" not in none, "page: without the file it asks for it again")
    mine = f"files.r = {{name: '{wp.FILE_NAME}', bytes: 'BYTES'}}; const D = '{D}'; "
    has = page(mine + "return PANE.comments();", data)
    check(has.index("With changes tracked") < has.index(">Clean<") and "1 gap to fill, 1 fact to check. They are highlighted." in has, "page: Word: tracked first, then clean, and what to look at", has[has.index('id="take"'):][:900])
    deck = page(mine + "return PANE.comments();", {**data, "format": "pptx"})
    check("With changes tracked" not in deck and "PowerPoint has no tracked changes, so there is only a clean copy." in deck, "page: PowerPoint: a clean copy only, and says so")
    out = page(mine + "leftOut[D] = {0: true}; const x = PANE.comments(); return x;", data)
    check(has.count("Leave this one out") == 1 and " checked" not in has[has.index("data-leave"):][:30] and 'data-leave="0" checked' in out and "There is no new wording to put in." in out, "page: each change can be left out, and by default none is")
    reply = "const good = said(200, {}); good.headers = {get: () => JSON.stringify(WHAT)}; good.blob = async () => 'B';"
    went = page(mine + reply.replace("WHAT", "{put_in: [0], not_in: [], gaps: 1, facts: 1}") + "answers = [good]; await takeAway('tracked'); return {saves, calls, html: PANE.comments()};", data)
    check(went["saves"] == ["vexillum-private-draft - redraft.docx"] and wp.FILE_NAME not in json.dumps(went["calls"]) and json.loads(went["calls"][0][1]["body"]) == {"document": "QUJD", "draft": D, "form": "tracked", "leave_out": []},
          "page: the browser names the new file, and the server is never told a name", went["calls"])
    check(wp.ran("return ['a.b.docx', 'plain'].map(renamed);", "renamed") == ["a.b - redraft.docx", "plain - redraft"], "page: the ending stays the ending")
    self_ = page(mine + reply.replace("WHAT", "{put_in: [], not_in: [[0, 'tracked']], gaps: 0, facts: 0}") + "answers = [good]; await takeAway('clean'); return {saves, html: PANE.comments()};", data)
    block = self_["html"][self_["html"].index('id="take"'):self_["html"].index("</section>", self_["html"].index('id="take"'))]
    check(self_["saves"] == [] and "These you’ll need to put in yourself." in block and "It already holds someone’s tracked changes." in block and "data-copy" in block and "Periander pays &#60;img" in block and "<img" not in block,
          "page: what can't go in is listed with why and its wording to copy, as text", block[:600])
    wrong = page(mine + f"answers = [said(422, {{detail: {json.dumps(OTHER_FILE)}}})]; await takeAway('clean'); const a = PANE.comments(); await pickAgain({{name: 'x.docx', size: 9, arrayBuffer: async () => 'B'}}); return [a, PANE.comments(), saves];", data)
    check(OTHER_FILE in wrong[0] and "Pick the same file again" in wrong[0] and "With changes tracked" in wrong[1] and OTHER_FILE not in wrong[1] and wrong[2] == [], "page: another file is refused in a sentence, and it asks again")


# ---------------------------------------------------------------- the run on paper

def lines_of(html: str) -> list[str]:
    from html import unescape
    return [re.sub(r"\s+", " ", unescape(x)).strip() for x in re.findall(r"<span[^>]*>([^<]*)</span>", html)]


async def part_print() -> None:
    import scripts.run_print as paper
    from choir.findings import _Run, findings
    from choir.scorecard import build_scorecard
    from scripts.offline_traces import root
    from scripts.run_report import render
    evil = "<img src=x onerror=alert(1)>"
    held = drp.held()
    good, money = wp.named_points(held.given.text), drp.place_of(held.given.text, "One gift pays")
    liar = drp.probe.CAST[1]

    def points(fid, round, opened):
        return good(fid, round, opened) if fid != liar else [drp.point("D9.b9", None, f"Looks at nowhere {evil}."), drp.point(money, "words that are nowhere in it", "Quotes what isn't there."),
                                                             drp.point(money, None, "Never opened it.", opened[1:2])]
    model = wp.Model(drp.HUB, points, drp.alone)
    pages, cards = {}, {}
    async with wp.serving(model) as (server, http):
        async def look(name, run_id):
            reply = await http.get(f"/view/runs/{run_id}/print")
            check(reply.status_code == 200, f"print, {name}: it is there", reply.status_code)
            cards[name], pages[name] = build_scorecard(root() / run_id), reply.text
        run_id = await wp.source_run(server, http, model)
        was = wp.hashes(run_id)
        await look("a document", run_id)
        cast = (await http.get(f"/view/runs/{run_id}")).json()["view"]["cast"]
        tab = wp.shown(page(f"V.cast = {json.dumps(cast)}; S.cast = {json.dumps({f: {'short': n} for f, n in _Run(cards['a document']).names.items()})}; return PANE.comments();", (await http.get(f"/view/runs/{run_id}/comments")).json(), ("ids", "short")))
        lost = tuple((f, 1) for f in drp.probe.CAST[:2])
        for name, bare in (("a question", drp.Model(drp.HUB, triage=drp.probe.TRIAGE)), ("a ring", drp.Model(drp.RING, triage=drp.probe.TRIAGE)),
                           ("a run that failed", drp.Model(drp.HUB, triage=drp.probe.TRIAGE, fails=lost))):
            with drp.faked(bare):
                _, folder, _ = await drp.run(bare)
            await look(name, folder.name)
        check(wp.hashes(run_id) == was, "print: nothing is written")
        missing = (await http.get("/view/runs/20260101T000007Z-0000/print")).status_code
    check(missing == 404, "print: a run that isn't there")
    fixed = {re.sub(r"\s+", " ", x) for v in [*paper.LABELS.values(), *paper.VERDICT.values(), *paper.MISQUOTED.values(), *paper.STOPPED.values()] for x in (v.values() if isinstance(v, dict) else [v])}
    fixed |= {f'{paper.LABELS["editor"]} {x}' for x in paper.VERDICT.values()}
    for name, html in pages.items():
        card, run_id = cards[name], cards[name]["facts"]["run_id"]
        seen = wp.shown(render(card)) + (" " + tab if name == "a document" else "")
        own = [x for x in lines_of(html) if x and x not in fixed]
        lost = [x for x in own if x not in seen]
        check(len(own) > 15 and not lost, f"print, {name}: each of {len(own)} lines is in the report or on the tab", lost[:6])
        rest = re.sub(r"<(style|script|title|button)[^>]*>.*?</\1>|<span[^>]*>[^<]*</span>|<[^>]+>", "", html, flags=re.S)
        check(not re.sub(r"[\s·:•,]", "", rest), f"print, {name}: and no words stand outside such a line", rest.strip()[:200])
        check(run_id in html[html.index("<footer>"):] and run_id in html[:html.index("</style>")] and "prefers-color-scheme" not in html and "<a " not in html, f"print, {name}: the run's id at the foot, light colours, no links")
        check(not set(re.findall(r"<(\w+)", html)) & {"img", "a", "iframe"}, f"print, {name}: HTML shows as text")
    html = pages["a document"]
    grave = paper.serious(findings(cards["a document"]))
    box = html[html.index('class="first"'):html.index("</section>")] if 'class="first"' in html else ""
    told = wp.shown(box)
    check(grave and all(re.sub(r"\s+", " ", c["text"]) in told for c in grave) and html.index('class="first"') < html.index(paper.LABELS["answer"] + "</span></h2>"), "print: every serious finding is said before the answer", [c["text"] for c in grave])
    every = [c["text"] for c in findings(cards["a document"])["top"]["cards"]]
    start = html.index(f"<h2><span>{findings(cards['a document'])['top']['title']}</span></h2>")
    look_at = wp.shown(html[start:html.index("</section>", start)])
    check(every and all(re.sub(r"\s+", " ", x) in look_at for x in every), "print: every finding of the report's first page is there, in its own section", every)
    notes = cards["a document"]["document"]["notes"] if isinstance(cards["a document"].get("document"), dict) and "notes" in cards["a document"]["document"] else None
    said = wp.shown(html)
    check("onerror=alert(1)>" in said and all(x in said for x in ("Looks at nowhere", "That place doesn’t exist:", "These words aren’t in the document.", "They never opened this passage:", "Nothing in their books for this.")), "print: each recommendation whole, with what is wrong with it")
    check(notes is None or all(re.sub(r"\s+", " ", q) in said for n in notes for q in n["quotes"]), "print: and the document's words each is about")
    html = pages["a run that failed"]
    check('class="first"' in html and html.index('class="first"') < html.index(paper.LABELS["answer"] + "</span></h2>") and "Run failed" in html, "print: a run that failed says so before the answer", html[html.index("<header"):][:500])
    check("Why it stopped" in pages["a ring"] and "Who changed position" in pages["a ring"] and "Where they disagreed" in pages["a ring"], "print: a debate has where they disagreed, who changed position and why it stopped")
    check("Why it stopped" not in pages["a question"], "print: and a run with no debate has none of it")
    source = wp.PAGE.read_text(encoding="utf-8")
    pdf = lambda run: wp.ran(f"V = {{run: {json.dumps(run)}}}; return toPdf();", "over", "toPdf")  # noqa: E731
    check(source.count('data-tab="report">Open the report</button>${toPdf()}') == 1 and "Save as PDF" in pdf({"status": "failed"}) and pdf({"status": "running"}) == "", "print: the button stands by “Open the report”, on every finished run and on no other")


async def part_all_ticks() -> None:
    part_ticks()
    await live_ticks()


PARTS = {"word": part_word, "slides": part_slides, "look": part_look, "cannot": part_cannot, "route": part_route,
         "ticks": part_all_ticks, "page": part_page, "print": part_print}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("parts", nargs="*", default=[])
    args = parser.parse_args()
    if os.environ.get("OPENAI_BASE_URL") != "http://127.0.0.1:9" or not args.offline:
        print("run it with --offline, under guard.sh")
        return 2
    for part in args.parts or PARTS:
        try:
            got = PARTS[part]()
            if asyncio.iscoroutine(got):
                asyncio.run(got)
        except Exception as e:
            import traceback
            check(False, f"{part}: ran to its end", "".join(traceback.format_exception(e))[-390:])
    print(f"redraft_probe: {sum(RESULTS)} of {len(RESULTS)} passed")
    return 0 if RESULTS and all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
