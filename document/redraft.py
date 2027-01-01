"""New wording put into the author's own file (V2.1), at the words that changed. By code alone; nothing is kept.

    redrafted(data, changes, form, when)  → Redraft: the new file, what went in, and what didn't and why
    check_same(data, file_sha256, text_sha256)  → the parsed record, or DocumentRefused: another file

A change: {"place", "kind": "replace" | "insert_after", "text", "old", "marks": [(start, end)]}. `old`: the piece as
the Writer was given it, so a piece that reads otherwise here is not touched. `marks`: each gap and each flagged fact
in `text`; both are highlighted: in yellow, or under light words, where yellow couldn't be read, in a dark red.

How it works, in order:
  1. The reader (document.read) walks the file as ever. Placing and PlacingSlides are that same walk; they only keep
     the XML element each piece came from.
  2. A piece becomes units, one a character, each knowing the text element it stands in. If the units don't spell the
     piece exactly as the reader gave it, it isn't touched. A character is locked where it can't be changed safely:
     in a field, a bound content control, a symbol, or the join between two paragraphs of one piece.
  3. Old and new are compared by whole words. Only the runs that hold a change are split. What is cut goes, or is
     marked as cut; what is new takes the look of the words it stands beside or replaces.
  4. The new file is read again. Every changed piece must read as its new text, every other as before, and nothing
     that was named as unread may have gone. A change that fails this is taken out again, and said.

Only the parts of the file that hold a change are written anew: every other one is the same bytes.
"""

from collections import Counter
from copy import deepcopy
import difflib
import io
import re
from typing import Any, Iterable, NamedTuple
import zipfile

from lxml import etree

from document.colours import SlideColours, WordColours
from document.read import (ALTERNATE, FALLBACK, FLDCHAR, NS, P, R, SDT, SP, TBL, TC, TITLES, TR, TXBX, Document,
                           DocumentRefused, Slides, Word, at, flat, holder_type, is_picture, on, open_package, opened, other_shape, pieces, q, qs,
                           read_document, rows_text, table_rows, unzip, whole)

AUTHOR = "Agent Choir"
FORMS = ("tracked", "clean")
OTHER_FILE = "This isn’t the file this run was about. Pick the one you gave it."
NO_TRACKING = "PowerPoint has no tracked changes. Take the clean copy instead."
# Why a change was not put in. The page has the words for each.
REASONS = ("no_place", "twice", "other_words", "tracked", "field", "shape", "kind", "empty", "section", "unsafe",
           "picture")  # a picture is not changed: the place holds a model's description, and none of the file's words


def element(name: str, **attributes: str):
    """A new element under the prefix that Office itself uses for it."""
    prefix = name.partition(":")[0]
    return etree.Element(q(name), {q(f"{prefix}:{k}"): v for k, v in attributes.items()}, nsmap={prefix: NS[prefix]})


class NotSafe(Exception):
    """This change can't be put in: one of REASONS."""


class Redraft(NamedTuple):
    data: bytes
    put_in: tuple[int, ...]  # by their number in `changes`
    not_in: tuple[tuple[int, str], ...]  # (number, reason)


def check_same(data: bytes, file_sha256: str, text_sha256: str) -> Document:
    record = read_document(data)
    if record.file_sha256 != file_sha256 and record.text_sha256 != text_sha256:
        raise DocumentRefused(OTHER_FILE)
    return record


# ---------------------------------------------------------------- where each piece came from

class Placed(str):
    """A piece's text, as the reader gives it, that knows its element."""
    node = None

    def __new__(cls, text: str, node):
        made = super().__new__(cls, text)
        made.node = node
        return made


class Placing(Word):
    def __init__(self, *args):
        super().__init__(*args)
        self.heads: dict[str, Any] = {}

    def paragraphs(self, node):
        for child, text in super().paragraphs(node):
            before = len(self.parts)
            yield child, Placed(text, child)
            if node is self.body and len(self.parts) > before and self.parts[-1].heading:
                self.heads[self.parts[-1].id] = child

    def story(self, node) -> str:
        return Placed(super().story(node), node)


class PlacingSlides(Slides):
    def __init__(self, *args):
        super().__init__(*args)
        self.heads: dict[str, Any] = {}
        self.slides: dict[Any, Any] = {}  # a slide's XML → its part

    def body(self, body, shape=None):
        said = super().body(body, shape)
        # The reader gives only the paragraphs that hold text, in order; the same ones are picked here by their text.
        held = [p for p in body.iter(q("a:p")) if _slide_text(p).strip()] if said else []
        return [(kind, Placed(text, p)) for (kind, text), p in zip(said, held)] if len(held) == len(said) else said

    def table(self, tbl) -> str:
        return Placed(super().table(tbl), tbl)

    def slide(self, n: int, part):
        behind = super().slide(n, part)
        self.slides[self.tree(part)] = part
        if self.parts and self.parts[-1].id == f"S{n}":
            tree = at(self.tree(part), "p:cSld p:spTree")
            title = next((s for s in opened(tree) if s.tag == SP and holder_type(s) in TITLES and pieces(s)), None)
            if title is not None:
                self.heads[f"S{n}"] = at(title, "p:txBody")
        return behind


def _slide_text(p) -> str:
    return "".join("\n" if c.tag == q("a:br") else "".join(flat(t.text) for t in c.findall(q("a:t")))
                   for c in opened(p) if c.tag in qs("a:r a:fld a:br"))


class Piece(NamedTuple):
    kind: str  # the block's, or "heading"
    text: str
    node: Any  # None where the reader kept none: a chart, a diagram


def placed(walker) -> dict[str, Piece]:
    """Each place's element. The ids are given as OpenPart.close gives them."""
    out = {}
    for part in walker.parts:
        out[part.id] = Piece("heading", part.heading, walker.heads.get(part.id))
        blocks = part.close().blocks
        tails = [t for kind in ("footnote", "endnote", "notes") for k, t in part.tails if k == kind]
        for block, text in zip(blocks, [*(t for _, t in part.blocks), *tails], strict=True):
            out[block.id] = Piece(block.kind, block.text, getattr(text, "node", None))
    return out


# ---------------------------------------------------------------- a piece as units

class Unit(NamedTuple):
    char: str
    atoms: tuple[tuple[Any, Any, int], ...]  # (run, the element in it, which character of that element's text)
    lock: str = ""  # why it can't be changed; empty where it can


CHANGES = qs("w:ins w:del w:moveFrom w:moveTo w:rPrChange w:pPrChange w:tblPrChange w:trPrChange w:tcPrChange w:cellIns "
             "w:cellDel w:cellMerge w:numberingChange w:sectPrChange w:tblGridChange w:tblPrExChange "
             "w:moveFromRangeStart w:moveToRangeStart")
INSIDE = qs("w:hyperlink w:smartTag w:customXml w:dir w:bdo")
LINK = q("w:hyperlink")
BOUND = qs("w:dataBinding w:checkbox w:dropDownList w:comboBox w:date w:picture w:docPartObj")
SHUT = ("contentLocked", "sdtContentLocked", "sdtLocked")


def holds_changes(node) -> bool:
    """Whether someone's tracked change is in it, or it is inside one: a row or a cell that was added, too."""
    def said(a, props: str) -> bool:
        held = at(a, props)
        return held is not None and any(e.tag in CHANGES for e in held)
    return any(e.tag in CHANGES for e in node.iter()) or any(
        a.tag in CHANGES or a.tag == TR and said(a, "w:trPr") or a.tag == TC and said(a, "w:tcPr") for a in node.iterancestors())


def bound(sdt) -> bool:
    """A content control whose words come from elsewhere, or that may not be edited."""
    props = at(sdt, "w:sdtPr")
    if props is None:
        return False
    lock = at(props, "w:lock")
    return any(e.tag in BOUND or etree.QName(e).localname in ("checkbox", "dataBinding") for e in props) or (
        lock is not None and lock.get(q("w:val")) in SHUT)


def runs_in_fields(root) -> set:
    """Every run that is part of a field that ends, from the run where it begins to the one where it does."""
    out, waiting = set(), []
    for run in root.iter(R):
        for held in waiting:
            held.append(run)
        for mark in run.findall(FLDCHAR):
            kind = mark.get(q("w:fldCharType"))
            if kind == "begin":
                waiting.append([run])
            elif kind == "end" and waiting:
                out.update(waiting.pop())
    for simple in root.iter(q("w:fldSimple")):
        out.update(simple.iter(R))
    return out


class WordUnits:
    """Units of a Word piece, and the runs made for new words."""
    paragraph, run = P, R

    def __init__(self, walker):
        self.walker = walker
        self.colours = WordColours(walker)
        self.fields: dict[Any, set] = {}

    def of(self, p) -> list[Unit]:
        self.walker.para = p  # the reader's own rule for hidden words asks it
        root = p.getroottree().getroot()
        if root not in self.fields:
            self.fields[root] = runs_in_fields(root)
        shut = "field" if any(bound(a) for a in p.iterancestors(SDT)) else ""
        return list(self._inside(p, self.fields[root], shut))

    def _inside(self, node, fields, lock):
        for child in node:
            if child.tag == R:
                yield from self._run(child, lock or ("field" if child in fields else ""))
            elif child.tag in INSIDE:
                yield from self._inside(child, fields, lock)
            elif child.tag == q("w:fldSimple"):
                yield from self._inside(child, fields, "field")
            elif child.tag == SDT and at(child, "w:sdtContent") is not None:
                yield from self._inside(at(child, "w:sdtContent"), fields, lock or ("field" if bound(child) else ""))

    def _run(self, run, lock):
        if self.walker.hidden(run):
            return
        for child in run:
            if child.tag == q("w:t"):
                yield from (Unit(c, ((run, child, i),), lock) for i, c in enumerate(flat(child.text)))
            elif child.tag in qs("w:tab w:ptab"):
                yield Unit(" ", ((run, child, 0),), lock)
            elif child.tag in qs("w:br w:cr"):
                yield Unit("\n", ((run, child, 0),), lock or ("section" if child.get(q("w:type")) in ("page", "column") else ""))
            elif child.tag == q("w:noBreakHyphen"):
                yield Unit("\u2011", ((run, child, 0),), lock)
            elif child.tag == q("w:sym"):
                left = len(self.walker.loose)
                yield Unit(self.walker.symbol(child), ((run, child, 0),), "unsafe")
                del self.walker.loose[left:]

    def link(self, run):
        """What makes this run part of a link, or None."""
        return next((a for a in run.iterancestors(LINK)), None)

    def look(self, run, linked: bool):
        """The run's properties, for new words beside it; outside a link, without the link's own style."""
        props = deepcopy(at(run, "w:rPr"))
        if props is not None and not linked:
            for e in props.findall(q("w:rStyle")):
                props.remove(e)
        return props

    def empty_look(self, p):
        props = deepcopy(at(p, "w:pPr w:rPr"))
        if props is not None:
            for e in [e for e in props if e.tag in CHANGES]:
                props.remove(e)
        return props

    def text_run(self, props, text: str, mark: bool, p):
        """p: the paragraph it goes in, or whose look it takes: None where there is none."""
        run = element("w:r")
        props = deepcopy(props) if props is not None else None
        if mark:
            props = _highlighted(props if props is not None else element("w:rPr"), "w:highlight", AFTER_WORD)
            at(props, "w:highlight").set(q("w:val"), "darkRed" if p is not None and self.colours.light(props, p) else "yellow")
        if props is not None and len(props):
            run.append(props)
        for n, line in enumerate(text.split("\n")):
            if n:
                run.append(element("w:br"))
            if line:
                run.append(element("w:t"))
                _word_text(run[-1], line)
        return [run]


# In w:rPr and a:rPr the order is fixed: a highlight stands before the first of these.
AFTER_WORD = qs("w:u w:effect w:bdr w:shd w:fitText w:vertAlign w:rtl w:cs w:em w:lang w:eastAsianLayout w:specVanish w:oMath")
AFTER_SLIDE = qs("a:uLnTx a:uLn a:uFillTx a:uFill a:latin a:ea a:cs a:sym a:hlinkClick a:hlinkMouseOver a:rtl a:extLst")


def _highlighted(props, name: str, after: tuple[str, ...]):
    tag = q(name)
    for e in props.findall(tag):
        props.remove(e)
    spot = next((n for n, e in enumerate(props) if e.tag in after or not e.tag.startswith(tag.split("}")[0])), len(props))
    props.insert(spot, element(name))
    return props


def _word_text(t, text: str) -> None:
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


class SlideUnits:
    """Units of a PowerPoint piece. A run holds one text; a line's end is an element of its own, beside the runs."""
    paragraph, run = q("a:p"), q("a:r")

    def __init__(self, walker):
        self.colours = SlideColours(walker)

    def of(self, p) -> list[Unit]:
        out = []
        shut = "kind" if any(a.tag == ALTERNATE for a in p.iterancestors()) else ""  # stored twice, for new and old
        for child in opened(p):
            lock = shut or ("field" if child.tag == q("a:fld") else "" if child.getparent() is p else "kind")
            if child.tag in qs("a:r a:fld"):
                out += [Unit(c, ((child, t, i),), lock) for t in child.findall(q("a:t")) for i, c in enumerate(flat(t.text))]
            elif child.tag == q("a:br"):
                out.append(Unit("\n", ((child, child, 0),), lock))
        return out

    def link(self, run):
        found = at(run, "a:rPr a:hlinkClick")
        return None if found is None else found.get(q("r:id"), "")

    def look(self, run, linked: bool):
        props = deepcopy(at(run, "a:rPr"))
        if props is not None and not linked:
            for e in [*props.findall(q("a:hlinkClick")), *props.findall(q("a:hlinkMouseOver"))]:
                props.remove(e)
        return props

    def empty_look(self, p):
        props = deepcopy(at(p, "a:endParaRPr"))
        if props is not None:
            props.tag = q("a:rPr")
        return props

    def text_run(self, props, text: str, mark: bool, p):
        out = []
        props = deepcopy(props) if props is not None else element("a:rPr")
        if mark:
            colour = element("a:srgbClr")
            colour.set("val", "8B0000" if p is not None and self.colours.light(props, p) else "FFFF00")
            at(_highlighted(props, "a:highlight", AFTER_SLIDE), "a:highlight").append(colour)
        for n, line in enumerate(text.split("\n")):
            if n:
                out.append(element("a:br"))
                out[-1].append(deepcopy(props))
            if line:
                out.append(element("a:r"))
                out[-1].append(deepcopy(props))
                out[-1].append(element("a:t"))
                out[-1][-1].text = line
        return out


def joined(lines: list[list[Unit]], between: str) -> list[Unit]:
    """Several paragraphs of one piece: each trimmed, the empty ones left out, and a locked join between them."""
    out: list[Unit] = []
    for units in map(trimmed, lines):
        out += [Unit(between, (), "shape")] if out and units else []
        out += units
    return out


def trimmed(units: list[Unit]) -> list[Unit]:
    text = "".join(u.char for u in units)
    return units[len(text) - len(text.lstrip()):len(text.rstrip())]


def collapsed(units: list[Unit]) -> list[Unit]:
    """As a heading is read: each stretch of space is one, and stands for all of it."""
    out: list[Unit] = []
    for u in trimmed(units):
        if u.char.isspace() and out and out[-1].char == " ":
            out[-1] = Unit(" ", out[-1].atoms + u.atoms, out[-1].lock or u.lock)
        else:
            out.append(u._replace(char=" ") if u.char.isspace() else u)
    return out


def one_line(units: list[Unit]) -> list[Unit]:
    return [u._replace(char=" ") if u.char == "\n" else u for u in units]


# ---------------------------------------------------------------- the new text, and what differs

ILLEGAL = re.compile("[^\n\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def settled(text: str, marks: Iterable[tuple[int, int]], heading: bool = False) -> list[tuple[str, int]]:
    """(character, the number of the mark it is in, or 0) of the new text, as the reader will give it back."""
    flags = [0] * len(text)
    for n, (a, b) in enumerate(sorted(marks), 1):
        for i in range(a, b):
            flags[i] = flags[i] or n
    out = [("\n" if c == "\n" else " " if c in "\t\r" else c, f) for (c, f), after in zip(zip(text, flags), [*text[1:], ""])
           if not (c == "\r" and after == "\n") and (c in "\t\r" or not ILLEGAL.match(c))]
    if heading:
        out = [(" " if c.isspace() else c, f) for c, f in out]
        out = [x for n, x in enumerate(out) if not (x[0] == " " and n and out[n - 1][0] == " ")]
    while out and out[0][0].isspace():
        out.pop(0)
    while out and out[-1][0].isspace():
        out.pop()
    return out


class Edit(NamedTuple):
    start: int  # the units from start to end go
    end: int
    new: list[tuple[str, bool]]  # (text, whether it is highlighted) put in their place


def _tokens(chars: list[tuple[str, int]]) -> list[tuple[Any, list[tuple[str, int]]]]:
    """Whole words, spaces and signs. A marked stretch is one, and equals nothing in the old text: it goes in whole."""
    out, i = [], 0
    while i < len(chars):
        c, flag = chars[i]
        kind = (lambda x: x.isspace()) if c.isspace() else (lambda x: x.isalnum() or x == "_") if c.isalnum() or c == "_" else None
        j = i + 1
        while j < len(chars) and chars[j][1] == flag and (flag or kind and kind(chars[j][0])):
            j += 1
        out.append((object() if flag else "".join(x for x, _ in chars[i:j]), chars[i:j]))
        i = j
    return out


def edits(old: str, new: list[tuple[str, int]]) -> list[Edit]:
    """What to cut and what to add, as the page shows it: a space that stays between two words that change goes too."""
    a, b = _tokens([(c, 0) for c in old]), _tokens(new)
    steps = difflib.SequenceMatcher(None, [t for t, _ in a], [t for t, _ in b], autojunk=False).get_opcodes()
    out: list[Edit] = []
    at_ = 0
    for n, (what, i, i2, j, j2) in enumerate(steps):
        size = sum(len(x) for _, x in a[i:i2])
        space = 0 < n < len(steps) - 1 and all(isinstance(t, str) and t.isspace() for t, _ in a[i:i2])
        if what != "equal" or space:
            added = [x for _, xs in b[j:j2] for x in xs]
            if out and out[-1].end == at_:
                last = out.pop()
                out.append(Edit(last.start, at_ + size, last.new + added))
            else:
                out.append(Edit(at_, at_ + size, added))
        at_ += size
    return [Edit(e.start, e.end, _segments(e.new)) for e in out]


def _segments(chars: list[tuple[str, int]]) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    for c, flag in chars:
        if out and out[-1][1] == bool(flag):
            out[-1] = (out[-1][0] + c, bool(flag))
        else:
            out.append((c, bool(flag)))
    return out


# ---------------------------------------------------------------- putting a change in

class Writing:
    """One file while it is changed: how cut and new words are written, and which parts were touched."""

    def __init__(self, walker, form: str, when: str):
        self.word = isinstance(walker, Word)
        self.units = WordUnits(walker) if self.word else SlideUnits(walker)
        self.tracked = form == "tracked" and self.word
        self.when = when
        self.used = {e.get(q("w:id")) for root in walker.trees.values() for e in root.iter() if e.get(q("w:id"))} if self.word else set()
        self.next = 1
        self.roots: list = []

    def touch(self, node) -> None:
        root = node.getroottree().getroot()
        if not any(r is root for r in self.roots):
            self.roots.append(root)

    def marked(self, tag: str):
        """An empty w:ins or w:del of ours, with an id nothing else in the file has."""
        while str(self.next) in self.used:
            self.next += 1
        self.used.add(str(self.next))
        return element(tag, id=str(self.next), author=AUTHOR, date=self.when)

    # ---- one paragraph's worth, or a piece of several

    def planned(self, units: list[Unit], changes: list[Edit], empty=None):
        """What will do it, once called: a refusal comes here, before anything is touched. empty: the paragraph that
        new words go in where there are no units."""
        plan: dict[Any, dict[str, Any]] = {}  # run → {"cut": {(element, character)}, "after": …, "before": …}
        outside: list[tuple[str, Any, list]] = []
        for e in changes:
            gone = units[e.start:e.end]
            lock = next((u.lock for u in gone if u.lock), "")
            if lock:
                raise NotSafe(lock)
            for u in gone:
                for run, child, i in u.atoms:
                    plan.setdefault(run, {"cut": set(), "after": {}, "before": {}})["cut"].add((child, i))
            if e.new:
                self._place(units, e, gone, plan, outside, empty)

        def do() -> None:
            for how, spot, made in outside:
                self.touch(spot)
                if how == "in":
                    self._append(spot, made)
                else:
                    for new in (made if how == "before" else reversed(made)):
                        (spot.addprevious if how == "before" else spot.addnext)(new)
            for run, what in plan.items():
                self.touch(run)
                self._rebuild(run, what)
        return do

    def _place(self, units, e, gone, plan, outside, empty) -> None:
        """Where new words go, and whose look they take: the words they replace, else the ones before, else after."""
        U = self.units
        if gone:
            links = [U.link(u.atoms[0][0]) for u in gone]
            same = all(x is links[0] or x == links[0] for x in links)
            first = gone[0] if same else next((u for u, x in zip(gone, links) if x is None), gone[0])
            run = first.atoms[0][0]
            last = [a for u in gone for a in u.atoms if a[0] is run][-1]
            plan[run]["after"].setdefault(last[1:], []).extend(self._new(U.look(run, U.link(run) is not None), e.new, self._paragraph(run)))
            return
        before = next((u.atoms[-1] for u in units[e.start - 1:e.start] if not u.lock), None) if e.start else None
        after = next((u.atoms[0] for u in units[e.start:e.start + 1] if not u.lock), None)
        if before is None and after is None:
            if units or empty is None:
                raise NotSafe(next((u.lock for u in units[max(0, e.start - 1):e.start + 1] if u.lock), "unsafe"))
            outside.append(("in", empty, self._new(U.empty_look(empty), e.new, empty)))
            return
        ends = [None if x is None else U.link(x[0]) for x in (before, after)]
        within = before is not None and after is not None and ends[0] is not None and ends[0] == ends[1]
        if before is not None and (ends[0] is None or within):
            side, atom = "after", before
        elif after is not None and ends[1] is None:
            side, atom = "before", after
        else:  # only a link beside it: next to the link, not in it
            atom = before or after
            plain = next((u.atoms[0][0] for u in units if u.atoms and not u.lock and U.link(u.atoms[0][0]) is None), None)
            made = self._new(U.look(plain if plain is not None else atom[0], False), e.new, self._paragraph(atom[0]))
            if self.word:
                outside.append(("after" if before else "before", U.link(atom[0]), made))
            else:
                plan.setdefault(atom[0], {"cut": set(), "after": {}, "before": {}})["after" if before else "before"].setdefault(atom[1:], []).extend(made)
            return
        run = atom[0]
        plan.setdefault(run, {"cut": set(), "after": {}, "before": {}})[side].setdefault(atom[1:], []).extend(
            self._new(U.look(run, within), e.new, self._paragraph(run)))

    def _paragraph(self, run):
        return next(run.iterancestors(self.units.paragraph), None)

    def _new(self, props, segments, p) -> list:
        runs = [r for text, mark in segments for r in self.units.text_run(props, text, mark, p)]
        if not self.tracked:
            return runs
        added = self.marked("w:ins")
        added.extend(runs)
        return [added]

    def _append(self, p, made) -> None:
        end = at(p, "a:endParaRPr") if not self.word else None
        for new in made:
            end.addprevious(new) if end is not None else p.append(new)

    def _rebuild(self, run, what) -> None:
        """The run again, split only where something changes. Whatever is not text stays, in its place."""
        out: list = []
        keep = cut = None  # the run being filled, for words that stay and for words that go

        def shell():
            new = element("w:r" if self.word else "a:r")
            new.attrib.update(run.attrib)
            props = at(run, "w:rPr" if self.word else "a:rPr")
            if props is not None:
                new.append(deepcopy(props))
            return new

        def put(child, gone: bool, text: str | None = None):
            nonlocal keep, cut
            if gone and not self.tracked:
                keep = None
                return
            if gone:
                if cut is None:
                    holder, cut = self.marked("w:del"), shell()
                    holder.append(cut)
                    out.append(holder)
                keep, into = None, cut
            else:
                if keep is None:
                    keep = shell()
                    out.append(keep)
                cut, into = None, keep
            new = child if text is None else deepcopy(child)  # what isn't text is moved, not copied: a text box stays itself
            if text is not None:
                if self.word:
                    _word_text(new, text)
                    new.tag = q("w:delText") if gone else new.tag
                else:
                    new.text = text
            into.append(new)

        def add(made):
            nonlocal keep, cut
            if made:
                out.extend(made)
                keep = cut = None

        if run.tag == q("a:br"):  # a line's end in PowerPoint is no run: it stays or goes whole
            add(what["before"].get((run, 0)))
            if (run, 0) not in what["cut"]:
                out.append(deepcopy(run))
                out[-1].tail = None
            add(what["after"].get((run, 0)))
        else:
            for child in list(run):
                if child.tag in qs("w:rPr a:rPr"):
                    continue
                if child.tag not in qs("w:t a:t"):
                    add(what["before"].get((child, 0)))
                    put(child, (child, 0) in what["cut"])
                    add(what["after"].get((child, 0)))
                    continue
                text, start = child.text or "", 0
                for i in range(len(text) + 1):
                    here = (child, i)
                    ends = i == len(text) or here in what["before"] or i and (
                        (here in what["cut"]) != ((child, i - 1) in what["cut"]) or (child, i - 1) in what["after"])
                    if ends and i > start:
                        put(child, (child, start) in what["cut"], text[start:i])
                        start = i
                        add(what["after"].get((child, i - 1)))
                    if i < len(text):
                        add(what["before"].get(here))
        for new in out:
            run.addprevious(new)
        around = run.getparent()
        around.remove(run)
        if not self.tracked and around.tag == LINK and around.find(f".//{R}") is None:
            around.getparent().remove(around)

    # ---- a new piece

    def insert(self, node, style_from, text: list[tuple[str, int]]) -> None:
        """A paragraph after this one. style_from: the paragraph whose style and look it takes, or None."""
        new, props = element("w:p" if self.word else "a:p"), None
        if style_from is not None:
            props = deepcopy(at(style_from, "w:pPr" if self.word else "a:pPr"))
            for e in [] if props is None else [e for e in props if e.tag in qs("w:sectPr w:pageBreakBefore w:framePr w:rPr")]:
                props.remove(e)
        if self.tracked:
            props = element("w:pPr") if props is None else props
            props.append(element("w:rPr"))
            props[-1].append(self.marked("w:ins"))
        if props is not None:
            new.append(props)
        for made in self._new(self._usual(style_from), _segments(text), style_from if style_from is not None else node):
            new.append(made)
        end = at(style_from, "a:endParaRPr") if not self.word and style_from is not None else None
        if end is not None:
            new.append(deepcopy(end))
        self.touch(node)
        node.addnext(new)

    def _usual(self, p):
        """The look most of its words have, links aside."""
        if p is None:
            return None
        looks: Counter = Counter()
        held = {}
        for u in self.units.of(p):
            if u.atoms and not u.lock and self.units.link(u.atoms[0][0]) is None:
                props = self.units.look(u.atoms[0][0], False)
                key = b"" if props is None else etree.tostring(props)
                looks[key] += 1
                held[key] = props
        return held[looks.most_common(1)[0][0]] if looks else self.units.empty_look(p)


# ---------------------------------------------------------------- each kind of piece

def _paragraphs(node, tag: str) -> list:
    return [p for p in node.iterchildren(tag)]


def units_of(writing: Writing, piece: Piece) -> list[Unit]:
    U = writing.units
    if piece.node.tag == U.paragraph:
        units = U.of(piece.node)
        return collapsed(units) if piece.kind == "heading" else trimmed(units)
    lines = [U.of(p) for p in _paragraphs(piece.node, U.paragraph)]
    if piece.kind == "heading":  # a slide's title may be several
        return collapsed(joined(lines, " "))
    return joined(lines, "\n")


def spelled(units: list[Unit]) -> str:
    return "".join(u.char for u in units)


def replace(writing: Writing, piece: Piece, change: dict[str, Any]) -> str:
    """Puts it in, and gives back the piece as the new file must read."""
    if piece.kind == "table":
        return replace_table(writing, piece, change)
    units, new = units_of(writing, piece), settled(change["text"], change["marks"], piece.kind == "heading")
    if spelled(units) != piece.text:
        raise NotSafe("unsafe")
    if not new:
        raise NotSafe("empty")
    text = "".join(c for c, _ in new)
    todo = edits(piece.text, new)
    twin = _twin(piece) if writing.word and piece.kind == "text_box" else None
    copy = None if twin is None else units_of(writing, piece._replace(node=twin))
    if copy is not None and spelled(copy) != piece.text:
        raise NotSafe("unsafe")
    for do in [writing.planned(u, todo) for u in (units, copy) if u is not None]:
        do()
    return text


def _twin(piece: Piece):
    """A text box is stored twice, for new programs and old: the old one's copy, None where there is none."""
    choice = next((a for a in piece.node.iterancestors() if a.getparent() is not None and a.getparent().tag == ALTERNATE), None)
    if choice is None:
        return None
    mine = list(choice.iter(TXBX))
    others = [t for f in choice.getparent().iterchildren(FALLBACK) for t in f.iter(TXBX)]
    if not others:
        return None
    if len(others) != len(mine):
        raise NotSafe("unsafe")
    return others[next(n for n, t in enumerate(mine) if t is piece.node)]


def grid(writing: Writing, tbl) -> list[list[Any]]:
    """The cells as the reader lines them up: an element, or None where a merged cell leaves a blank."""
    out = []
    if not writing.word:
        return [[None if any(tc.get(m) in ("1", "true") for m in ("hMerge", "vMerge")) else tc for tc in tr.findall(q("a:tc"))]
                for tr in tbl.iter(q("a:tr"))]
    for tr in tbl.findall(TR):
        if on(at(tr, "w:trPr w:hidden")):
            raise NotSafe("unsafe")
        cells: list[Any] = []
        for tc in tr.findall(TC):
            merged = [m for m in (at(tc, "w:tcPr w:vMerge"), at(tc, "w:tcPr w:hMerge")) if m is not None]
            cells.append(None if any(m.get(q("w:val"), "continue") == "continue" for m in merged) else tc)
            span = at(tc, "w:tcPr w:gridSpan")
            cells += [None] * (min(whole(span.get(q("w:val")), 1), 63) - 1 if span is not None else 0)
        out.append(cells)
    return out


def replace_table(writing: Writing, piece: Piece, change: dict[str, Any]) -> str:
    """Cell by cell, and only where every row and cell of the old one is there in the new."""
    cells = grid(writing, piece.node)
    U = writing.units

    def inside(tc) -> list:
        return _paragraphs(tc if writing.word else at(tc, "a:txBody"), U.paragraph)
    units = [[[] if tc is None else joined([one_line(U.of(p)) for p in inside(tc)], " ") for tc in row] for row in cells]
    old = [[spelled(u) for u in row] for row in units]
    if rows_text(old) != piece.text or any("|" in c for row in old for c in row):
        raise NotSafe("unsafe")
    text = change["text"]
    marks = change["marks"]
    new, here = [], 0
    for cells_said in table_rows(text):
        row = []
        for said in cells_said:
            row.append(settled(said, [(max(a, here) - here, min(b, here + len(said)) - here) for a, b in marks
                                      if a < here + len(said) and b > here]))
            here += len(said) + 1  # the bar after it, or the line's end
        new.append(row)
    if other_shape(old, new):
        raise NotSafe("shape")
    todo = []
    for r, row in enumerate(new):
        for c, chars in enumerate(row):
            if cells[r][c] is None:
                if chars:
                    raise NotSafe("shape")
            elif "".join(x for x, _ in chars) != old[r][c] or any(f for _, f in chars):
                empty = None if units[r][c] else next(iter(inside(cells[r][c])), None)
                todo.append((units[r][c], edits(old[r][c], chars), empty))
    for do in [writing.planned(*x) for x in todo]:
        do()
    return rows_text([["".join(x for x, _ in chars) for chars in row] for row in new])


def shut(writing: Writing, piece: Piece, titles: set[str], place: str) -> bool:
    """Whether nothing can stand after it as a piece of its own. document.read.no_new_after says the same from the record
    alone. titles: the pieces that stand for a slide's title."""
    return (piece.node is None or place in titles or piece.node.tag not in (writing.units.paragraph, TBL)
            or piece.kind in ("text_box", "footnote", "endnote"))


def insert(writing: Writing, piece: Piece, neighbour, change: dict[str, Any]) -> str:
    text = settled(change["text"], change["marks"])
    if not text:
        raise NotSafe("empty")
    if piece.kind == "table" and any(c == "|" for c, _ in text):
        raise NotSafe("shape")  # rows for the table, not a paragraph after it
    if at(piece.node, "w:pPr w:sectPr") is not None:
        raise NotSafe("section")
    if any(a.tag == SDT and bound(a) or a.tag == ALTERNATE for a in piece.node.iterancestors()):
        raise NotSafe("field")
    if writing.word and _open_field(piece.node):
        raise NotSafe("field")
    own = piece.node.tag == writing.units.paragraph and piece.kind != "heading"
    writing.insert(piece.node, piece.node if own else neighbour, text)
    return "".join(c for c, _ in text)


def _open_field(node) -> bool:
    """Whether a field that began in this piece, or before it, is still open at its end."""
    marks = [e for e in node.getroottree().getroot().iter() if e.tag == FLDCHAR or e is node]
    upto = marks.index(node) + 1 + sum(1 for _ in node.iter(FLDCHAR))
    kinds = [e.get(q("w:fldCharType")) for e in marks[:upto] if e is not node]
    return kinds.count("begin") > kinds.count("end")


# ---------------------------------------------------------------- the whole

def redrafted(data: bytes, changes: list[dict[str, Any]], form: str, when: str) -> Redraft:
    """changes: only those to put in. `when`: the time the draft was made, 2026-01-31T10:00:00Z."""
    first = read_document(data)
    if form not in FORMS or first.format == "pptx" and form == "tracked":
        raise DocumentRefused(NO_TRACKING)
    named = Counter(c["place"] for c in changes)
    refused = {n: "picture" if is_picture(c["place"]) else "twice" for n, c in enumerate(changes)
               if is_picture(c["place"]) or named[c["place"]] > 1}
    while True:
        left = [n for n in range(len(changes)) if n not in refused]
        made, expected, more = _attempt(data, [(n, changes[n]) for n in left], form, when)
        refused |= more
        put_in = [n for n in left if n not in more]
        wrong = _misread(first, made, expected, form, bool(put_in))
        if not wrong:
            return Redraft(made, tuple(put_in), tuple(sorted(refused.items())))
        # The new file doesn't read as it must. What does so alone is taken out; if nothing does, the last one is.
        alone = [n for n in put_in if len(put_in) > 1 and _wrong_alone(data, first, n, changes[n], form, when)]
        refused |= dict.fromkeys(alone or put_in[-1:], "unsafe")


def _wrong_alone(data, first, n, change, form, when) -> bool:
    made, expected, more = _attempt(data, [(n, change)], form, when)
    return bool(more) or _misread(first, made, expected, form, True)


def _attempt(data: bytes, changes, form: str, when: str):
    """(the new file, {place: its new text} and the new pieces, {number: why it was refused})"""
    kind, library, trees = open_package(data)
    walker = (Placing if kind == "docx" else PlacingSlides)(library, trees)
    walker.read()
    own = placed(walker)
    writing = Writing(walker, form, when)
    new, added, refused = {}, {}, {}
    titles = {i for pieces in walker.known_by.values() for i in pieces}
    # Asked of all before the first is touched: our own marks are not someone else's.
    theirs = {i for i in {c["place"] for _, c in changes} & own.keys() if writing.word and own[i].node is not None
              and holds_changes(own[i].node)}
    for n, c in changes:
        piece = own.get(c["place"])
        try:
            after = c["kind"] == "insert_after"
            if piece is None or not piece.text:  # the one piece with no text is a part without a heading
                raise NotSafe("kind" if piece is not None and after and not writing.word else "no_place")
            if piece.text != c["old"]:
                raise NotSafe("other_words")
            if piece.node is None or after and shut(writing, piece, titles, c["place"]):
                raise NotSafe("kind")
            if c["place"] in theirs:
                raise NotSafe("tracked")
            if c["kind"] == "replace":
                new[c["place"]] = replace(writing, piece, c)
            else:
                part = c["place"].split(".")[0]
                beside = next((own[i].node for i in own if i.startswith(f"{part}.") and own[i].kind == "paragraph"), None)
                added[c["place"]] = insert(writing, piece, beside, c)
        except NotSafe as why:
            refused[n] = str(why)
    touched = {name: root for name, root in trees.items() if any(r is root for r in writing.roots)}
    return repacked(data, touched), (new, added), refused


def repacked(data: bytes, touched: dict[str, Any]) -> bytes:
    """The same package, in its order, with only these parts written anew."""
    if not touched:
        return data
    files, out = unzip(data), io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as was, zipfile.ZipFile(out, "w") as z:
        for info in was.infolist():
            if info.is_dir():
                continue
            root = touched.get(info.filename)
            held = files[info.filename] if root is None else etree.tostring(
                root, xml_declaration=True, encoding="UTF-8", standalone=True)
            same = zipfile.ZipInfo(info.filename, info.date_time)
            same.compress_type, same.external_attr = info.compress_type, info.external_attr
            z.writestr(same, held)
    return out.getvalue()


def _misread(first: Document, data: bytes, expected, form: str, changed: bool) -> bool:
    """Whether the new file reads as anything but the old one with these changes."""
    if not changed:
        return False
    new, added = expected
    try:
        now = read_document(data)
    except DocumentRefused:
        return True

    def same(was, now) -> bool:
        got, waiting = iter([now.heading, *(b.text for b in now.blocks), None]), None
        for place, kind, text in [(was.id, "heading", was.heading), *((b.id, b.kind, b.text) for b in was.blocks)]:
            read = next(got, None)
            if waiting is not None and read == waiting:
                read, waiting = next(got, None), None
            if read != new.get(place, text) or waiting is not None and kind not in ("text_box", "diagram"):
                return False  # only a box or a diagram in the paragraph before a new piece is read before it
            waiting = added.get(place, waiting)
        return (waiting is None or next(got) == waiting) and next(got, None) is None
    if len(now.parts) != len(first.parts) or not all(map(same, first.parts, now.parts)):
        return True
    may = {"insertions", "deletions"} if form == "tracked" else set()
    may |= {"automatic_numbers"} if added else set()
    was, is_ = ({n.kind: n.count for n in d.not_read if n.kind not in may} for d in (first, now))
    return was != is_

