"""The bibliography: docs/AGENT_CHOIR_V2_BIBLIOGRAPHY.md, generated from the repository alone.

    python -m scripts.bibliography              # writes the document
    python -m scripts.bibliography --check      # writes nothing; exit 1 naming the first differing line
    python -m scripts.bibliography --selftest   # writes nothing; cases on toy trees

Deterministic: no date, no machine name, nothing from outside the tree, so the same tree always
gives the same bytes. Zero model calls, no network.

Inputs (read-only):
  - host/roster.json, and corpora/<id>/manifest.json for every figure the roster marks built:
    author, included_works, prompt_edition, translation_edition, source_provenance (a list or a
    single dict), rights_status. Any other shape is refused, naming the file.
  - every `citation` in horizons/lineages/*.json, with the sense that cites it.
  inputs_sha256 is over each input's repo-relative path, NUL, bytes, NUL, in sorted path order.

Horizon citations are grouped into works by a rule, never by an alias list and never by editing
a citation (work_key):
  1. A citation splits into parts at semicolons outside brackets.
  2. A part's first parenthesis holding a date (a year of three or four digits, BCE/CE, "c. n",
     a century) is the work's date; everything after it is locus or comment and is dropped. A
     parenthesis opening "d.", "fl." or "b." is a person's dates, not the work's.
  3. Before that date (or in the whole part, if there is none), the work ends where locus
     material starts: after the first word, a word that is a Roman or Arabic reference ("II.1",
     "XI", "133–134", "1113b30-1114a21") or a locus word followed by one ("ch. 20", "Art. 26",
     "Book I"), or a "§". A four-digit year standing alone is part of the title ("Road Traffic
     Act 1930"); a parenthesis that is not a date stays with the title.
  4. Keys compare case-insensitively, ignoring punctuation and dash variants (norm).
  5. A part with no title of its own (every word locus material, as "II.11-20, II.36" or "book IV
     ch. 2"; titleless) belongs to the work of the part before it in the same citation.
Near-duplicate groups (keys sharing their first three normalised words) are listed for a reader
to judge, never merged.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

REPO = Path(__file__).resolve().parent.parent
OUT_REL = "docs/AGENT_CHOIR_V2_BIBLIOGRAPHY.md"
SCRIPT = "scripts/bibliography.py"

LOCUS_WORDS = {"art", "arts", "article", "articles", "bk", "book", "books", "ch", "chap", "chapter",
               "chapters", "chs", "fr", "frag", "fragment", "l", "line", "lines", "ll", "no", "nos",
               "p", "para", "part", "pp", "pt", "q", "qu", "sec", "sect", "section", "sections",
               "verse", "verses", "vol", "vols", "s", "ss", "title"}
ROMAN = re.compile(r"[IVXLC]+(?:[.\-–—][0-9IVXLCivxlc]+[a-z]?)*")
ARABIC = re.compile(r"\d[\dA-Za-z.:/\-–—()]*")
TITLE_YEAR = re.compile(r"\d{4}|\d{3,4}s")
DATE = re.compile(r"\d{3,4}|\bB?CE\b|\bAD\b|\bc\. ?\d|\bcentur")
PERSON_DATES = re.compile(r"(?:d|fl|b)\.\s")
SPLIT_AT_SEMICOLONS = True   # rule 1 (mutation B2 sets False)
PERSON_DATES_EXCLUDED = True  # rule 2's exception (mutation B3 sets False)
JOIN_TITLELESS = True  # rule 5 (mutation B5 sets False)


class Refused(Exception):
    """An input of a shape not foreseen: the message names the file."""


# ---- the grouping rule ------------------------------------------------------------------------

def split_parts(citation: str) -> list[str]:
    """Rule 1: split at semicolons outside () and []."""
    if not SPLIT_AT_SEMICOLONS:
        return [citation.strip()]
    parts, depth, start = [], 0, 0
    for i, c in enumerate(citation):
        if c in "([":
            depth += 1
        elif c in ")]":
            depth = max(0, depth - 1)
        elif c == ";" and depth == 0:
            parts.append(citation[start:i])
            start = i + 1
    parts.append(citation[start:])
    return [p.strip() for p in parts if p.strip()]


def atoms(part: str) -> list[tuple[int, int]]:
    """Whitespace-separated words as (start, end); a parenthesis is consumed whole, spaces and
    all, with whatever is attached to it, so '(d. 1058),' is one atom."""
    out, i, n = [], 0, len(part)
    while i < n:
        if part[i].isspace():
            i += 1
            continue
        start, depth = i, 0
        while i < n and (depth or not part[i].isspace()):
            if part[i] == "(":
                depth += 1
            elif part[i] == ")":
                depth = max(0, depth - 1)
            i += 1
        out.append((start, i))
    return out


def is_date_paren(text: str) -> bool:
    """A parenthesis holding a date of composition or publication; not a person's dates."""
    inner = text[text.index("(") + 1:text.rindex(")")] if ")" in text else text[1:]
    if PERSON_DATES_EXCLUDED and PERSON_DATES.match(inner):
        return False
    return bool(DATE.search(inner))


def is_numeral(word: str) -> bool:
    """A Roman or Arabic reference. A Roman letter with a period ("L.") is an initial; a year
    standing alone ("1930", "1960s") is part of the title."""
    core = word.rstrip(",;:")
    if TITLE_YEAR.fullmatch(core.rstrip(".")):
        return False
    return bool(ROMAN.fullmatch(core) or ARABIC.fullmatch(core))


def is_locus(words: list[str], k: int) -> bool:
    w = words[k]
    if w.startswith("§"):
        return True
    if k == 1 and w.endswith(",") and ROMAN.fullmatch(w[:-1]):
        return False  # a regnal number in the name before the title: "James I, A Counterblaste"
    if is_numeral(w):
        return True
    core = w.strip(",;:.").lower()
    return core in LOCUS_WORDS and k + 1 < len(words) and is_numeral(words[k + 1])


def titleless(part: str) -> bool:
    """Rule 5: every word is locus material (a reference, a "§", or a locus word followed by a
    reference) and any parenthesis is a date; nothing names a work."""
    words = [part[a:b] for a, b in atoms(part)]
    for k, w in enumerate(words):
        if w.startswith("("):
            if is_date_paren(w):
                continue
            return False
        if w.startswith("§") or is_numeral(w):
            continue
        if w.strip(",;:.").lower() in LOCUS_WORDS and k + 1 < len(words) and is_numeral(words[k + 1]):
            continue
        return False
    return True


def work_key(part: str) -> str:
    """Rules 2 and 3: the part's work, as written (compare with norm)."""
    spans = atoms(part)
    words = [part[a:b] for a, b in spans]
    date_at = next((k for k, w in enumerate(words) if w.startswith("(") and is_date_paren(w)), None)
    head = range(date_at if date_at is not None else len(words))
    cut = next((k for k in head if k >= 1 and not words[k].startswith("(") and is_locus(words, k)),
               None)
    end = cut if cut is not None else len(head)
    title = part[:spans[end - 1][1]] if end else ""
    title = title.rstrip(" ,;:")
    if date_at is None:
        return title
    date = words[date_at]
    date = date[:date.rindex(")") + 1]
    return f"{title} {date}".strip()


def norm(key: str) -> str:
    """Case-insensitive; punctuation and dash variants ignored."""
    return " ".join(re.sub(r"[\W_]+", " ", key.casefold()).split())


# ---- inputs -----------------------------------------------------------------------------------

def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def built(root: Path) -> list[dict]:
    """The roster's built figures, in roster order."""
    return [f for f in load(root / "host" / "roster.json")["figures"] if f["corpus"] == "built"]


def input_paths(root: Path) -> list[Path]:
    paths = [root / "host" / "roster.json",
             *(root / "corpora" / f["figure_id"] / "manifest.json" for f in built(root)),
             *(root / "horizons" / "lineages").glob("*.json")]
    return sorted(paths, key=lambda p: rel(p, root))


def inputs_sha256(root: Path) -> str:
    h = hashlib.sha256()
    for path in input_paths(root):
        h.update(rel(path, root).encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def _need(ok, where, what):
    if not ok:
        raise Refused(f"{where}: {what} — a shape not foreseen")


def corpus(root: Path, figure: dict) -> dict:
    """One built figure's Manifest, shape-checked; sources with edition and translator resolved."""
    path = root / "corpora" / figure["figure_id"] / "manifest.json"
    where = rel(path, root)
    m = load(path)
    _need(isinstance(m.get("author"), str), where, "author is not a string")
    works = m.get("included_works")
    _need(isinstance(works, list) and all(isinstance(w, str) for w in works), where,
          "included_works is not a list of strings")
    _need(isinstance(m.get("prompt_edition"), str), where, "prompt_edition is not a string")
    te = m.get("translation_edition")
    _need(isinstance(te, dict) and (te.get("translator") is None
                                    or isinstance(te["translator"], str)), where,
          "translation_edition is not a dict with a string or null translator")
    printed = te.get("print_edition")
    _need(printed is None or isinstance(printed, str) or (
        isinstance(printed, list) and all(isinstance(e, dict) and isinstance(
            e.get("gutenberg_number"), int) for e in printed)), where,
        "translation_edition.print_edition is not a string or a list of numbered entries")
    sp = m.get("source_provenance")
    sp = [sp] if isinstance(sp, dict) else sp
    _need(isinstance(sp, list) and sp and all(isinstance(s, dict) for s in sp), where,
          "source_provenance is not a dict or a list of dicts")
    sources = []
    for s in sp:
        _need(isinstance(s.get("gutenberg_number"), int) and isinstance(s.get("url"), str)
              and isinstance(s.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", s["sha256"])
              and (s.get("edition") is None or isinstance(s["edition"], str)), where,
              f"source {s.get('gutenberg_number')!r} lacks a number, url, sha256 or string edition")
        entry = next((e for e in printed if e["gutenberg_number"] == s["gutenberg_number"]), {}) \
            if isinstance(printed, list) else {}
        edition = s.get("edition") or entry.get("edition") or (
            printed if isinstance(printed, str) and len(sp) == 1 else None)
        translator = entry.get("translator") or te.get("translator")
        sources.append({"number": s["gutenberg_number"], "url": s["url"], "sha256": s["sha256"],
                        "edition": edition, "translator": translator})
    rights = m.get("rights_status")
    if isinstance(rights, dict):
        _need(set(rights) <= {"source_statement", "scope"} and all(
            isinstance(v, str) for v in rights.values()), where,
            "rights_status dict has keys other than source_statement and scope")
        rights = " ".join(rights[k] for k in ("source_statement", "scope") if k in rights)
    _need(isinstance(rights, str), where, "rights_status is not a string or a dict")
    return {"figure_id": figure["figure_id"], "name": figure["name"], "author": m["author"],
            "works": works, "prompt_edition": m["prompt_edition"], "sources": sources,
            "rights": rights}


def citations(root: Path) -> list[dict]:
    """Every citation with its citing sense, in file then stored order."""
    out = []
    for path in sorted((root / "horizons" / "lineages").glob("*.json"), key=lambda p: p.name):
        for sense in load(path)["senses"]:
            first = min(sense["available_in"], key=lambda a: (a["from"], a["tradition"]))
            for source in sense.get("sources", []):
                out.append({"citation": source["citation"], "sense_id": sense["sense_id"],
                            "label": sense["label"], "year": first["from"],
                            "tradition": first["tradition"]})
    return out


# ---- the document -----------------------------------------------------------------------------

def year(y: int) -> str:
    return f"{-y} BCE" if y < 0 else str(y)


def works(cites: list[dict]) -> tuple[int, dict]:
    """(number of parts, {norm key: work}), each work with its display key, citing parts and the
    citation strings that differ from the key."""
    grouped, parts = {}, 0
    for c in cites:
        key = None
        for part in split_parts(c["citation"]):
            parts += 1
            if not (JOIN_TITLELESS and key is not None and titleless(part)):
                key = work_key(part)
            w = grouped.setdefault(norm(key), {"keys": set(), "cites": [], "strings": set()})
            w["keys"].add(key)
            w["cites"].append(c)
            w["strings"].add(c["citation"])
    for w in grouped.values():
        w["key"] = sorted(w["keys"])[0]
        w["strings"] = sorted(s for s in w["strings"] if norm(s) != norm(w["key"]))
    return parts, grouped


def near_duplicates(grouped: dict) -> list[list[str]]:
    """Keys sharing their first three normalised words, two or more works per group."""
    by_prefix = {}
    for k in sorted(grouped):
        words = k.split()
        if len(words) >= 3:
            by_prefix.setdefault(" ".join(words[:3]), []).append(k)
    return [ks for _, ks in sorted(by_prefix.items()) if len(ks) > 1]


def md(text: str) -> str:
    """Inline text made safe for a Markdown list item or table cell."""
    return text.replace("|", "\\|").replace("*", "\\*").replace("_", "\\_").replace("\n", " ")


def render(root: Path) -> str:
    figures = [corpus(root, f) for f in built(root)]
    cites = citations(root)
    parts, grouped = works(cites)
    groups = near_duplicates(grouped)
    n_sources = sum(len(f["sources"]) for f in figures)
    L = [f"*Generated by `{SCRIPT}` from the repository; never edited by hand. "
         f"Inputs SHA-256 `{inputs_sha256(root)}`.*", "",
         "# Agent Choir V2 — Bibliography", "",
         f"{len(figures)} figures · {n_sources} corpus sources · {len(cites)} Horizon citations · "
         f"{parts} citation parts · {len(grouped)} works · {len(groups)} near-duplicate groups", "",
         "Two kinds of source: the texts each built figure speaks from (its corpus, from its "
         "Manifest), and the works the Horizon lineages cite to date their senses. Regenerate "
         f"with `python -m scripts.bibliography`; `--check` says whether this file is current.", "",
         "## Corpora", "",
         "By roster order; built figures only.", ""]
    for f in figures:
        L += [f"### {md(f['name'])}", "",
              f"- **Author:** {md(f['author'])}",
              "- **Works:** " + "; ".join(md(w) for w in f["works"]),
              f"- **Read:** {md(f['prompt_edition'])}",
              "- **Sources:**"]
        for s in f["sources"]:
            bits = [f"[Project Gutenberg #{s['number']}]({s['url']})",
                    f"edition: {md(s['edition'])}" if s["edition"] else "edition: not stated",
                    f"translator: {md(s['translator'])}" if s["translator"] else "no translator",
                    f"SHA-256 `{s['sha256'][:12]}`"]
            L.append("  - " + " · ".join(bits))
        L += [f"- **Rights:** {md(f['rights'])}", ""]
    L += ["## Horizon sources", "",
          "Each work once, alphabetical by its key; beneath it every sense that cites it (id, "
          "label, earliest year and tradition), then the exact citations where they differ "
          "from the key.", ""]
    for k in sorted(grouped):
        w = grouped[k]
        L.append(f"- **{md(w['key'])}** · cited {len(w['cites'])}×")
        for c in w["cites"]:
            L.append(f"  - `{c['sense_id']}` — {md(c['label'])} · {year(c['year'])} · "
                     f"{c['tradition']}")
        for s in w["strings"]:
            L.append(f"  - as cited: “{md(s)}”")
    L += ["", "## Near-duplicate groups", "",
          "Work keys sharing their first three normalised words, side by side for a reader to "
          "judge. Not merged: some are one work cited two ways, others distinct works.", ""]
    if not groups:
        L.append("None.")
    for i, ks in enumerate(groups, 1):
        L += [f"{i}. " + " · ".join(f"**{md(grouped[k]['key'])}** ({len(grouped[k]['cites'])})"
                                    for k in ks)]
    return "\n".join(L) + "\n"


def check(root: Path = REPO) -> str | None:
    """None if the file on disk is what would be written, else the first differing line. Line 1
    (the inputs hash) differs whenever any input does, so the first differing line after it is
    named; line 1 only when nothing else differs."""
    path = root / OUT_REL
    if not path.is_file():
        return f"{OUT_REL} does not exist"
    fresh = render(root).split("\n")
    on_disk = path.read_text(encoding="utf-8").split("\n")
    if fresh == on_disk:
        return None
    n = next((i for i, (a, b) in enumerate(zip(fresh, on_disk)) if i and a != b),
             min(len(fresh), len(on_disk)))
    if n == min(len(fresh), len(on_disk)) and len(fresh) == len(on_disk):
        n = 0
    got = on_disk[n] if n < len(on_disk) else "(end of file)"
    want = fresh[n] if n < len(fresh) else "(end of file)"
    return f"{OUT_REL} line {n + 1} differs: on disk {got[:120]!r}, fresh {want[:120]!r}"


def write(root: Path = REPO) -> Path:
    path = root / OUT_REL
    path.write_text(render(root), encoding="utf-8")
    return path


# ---- selftest ---------------------------------------------------------------------------------

def _toy(root: Path):
    (root / "host").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "horizons" / "lineages").mkdir(parents=True)
    (root / "corpora" / "toy").mkdir(parents=True)
    (root / "host" / "roster.json").write_text(json.dumps({"figures": [
        {"figure_id": "toy", "name": "Toy Figure", "corpus": "built"},
        {"figure_id": "other", "name": "Other", "corpus": "not_built"}]}))
    (root / "corpora" / "toy" / "manifest.json").write_text(json.dumps({
        "author": "Toy Author", "included_works": ["Toy Work"], "prompt_edition": "in English",
        "translation_edition": {"translator": None, "language": "English"},
        "source_provenance": {"gutenberg_number": 1, "url": "https://example.org/1.txt",
                              "sha256": "0" * 64, "edition": "first"},
        "rights_status": "Public domain."}))
    sense = {"label": "Toy", "available_in": [{"tradition": "t", "from": 1800,
                                              "precision": "exact"}]}
    (root / "horizons" / "lineages" / "toy.json").write_text(json.dumps({"senses": [
        {**sense, "sense_id": "toy.a", "sources": [
            {"citation": "Jean Bodin, Reply to Malestroit (1568); David Hume, 'Of Money' (1752)"},
            {"citation": "Aristotle, Nicomachean Ethics II.1"}]}]}))


def _case(label, ok, detail=""):
    print(f"  {label:<72} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def selftest() -> int:
    failures = 0

    def same(a, b):
        return norm(work_key(a)) == norm(work_key(b))

    def is_key(part, want):
        return norm(work_key(part)) == norm(want)

    ne = ("Aristotle, Nicomachean Ethics II.1", "Aristotle, Nicomachean Ethics III.5, "
          "1113b30-1114a21")
    failures += _case("(a) Nicomachean Ethics II.1 and III.5, 1113b30… → one work",
                      same(*ne) and is_key(ne[0], "Aristotle, Nicomachean Ethics"),
                      repr(work_key(ne[1])))
    wn = "Adam Smith, An Inquiry into the Nature and Causes of the Wealth of Nations (1776)"
    failures += _case("(b) Wealth of Nations (1776), Book I… and I.xi… → one work, (1776) kept",
                      same(wn + ", Book I, chapter 1", wn + ", I.xi, conclusion")
                      and is_key(wn + ", Book I, chapter 1", wn), repr(work_key(wn + ", I.xi, conclusion")))
    mw = "al-Mawardi (d. 1058), al-Ahkam al-Sultaniyya"
    failures += _case("(c) al-Mawardi (d. 1058), al-Ahkam…, ch. 20 / ch. 7 → one work, the title",
                      same(mw + ", ch. 20, on hisba", mw + ", ch. 7, on the vizierate")
                      and is_key(mw + ", ch. 20, on hisba", mw), repr(work_key(mw + ", ch. 20, on hisba")))
    failures += _case("(d) Road Traffic Act 1930 (UK) and 1934 (UK) → two works",
                      not same("Road Traffic Act 1930 (UK)", "Road Traffic Act 1934 (UK)"))
    failures += _case("(e) Factory Act 1833 and Factory Act (1833) → one work",
                      same("Factory Act 1833", "Factory Act (1833)"))
    failures += _case("(f) UDHR Art. 26 (1948) and UDHR (1948) → one work",
                      same("Universal Declaration of Human Rights Art. 26 (1948)",
                           "Universal Declaration of Human Rights (1948)"),
                      repr(work_key("Universal Declaration of Human Rights Art. 26 (1948)")))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _toy(root)
        _, grouped = works(citations(root))
        bodin = grouped.get(norm("Jean Bodin, Reply to Malestroit (1568)"))
        hume = grouped.get(norm("David Hume, 'Of Money' (1752)"))
        failures += _case("(g) Bodin (1568); Hume (1752) → two works, each linked to the sense",
                          bool(bodin and hume) and all(
                              [c["sense_id"] for c in w["cites"]] == ["toy.a"]
                              for w in (bodin, hume)), f"{sorted(grouped)}")
        failures += _case("(h) Liebig, Organic Chemistry… (1840) and Animal Chemistry (1842) → two",
                          not same("Justus von Liebig, Organic Chemistry in its Application to "
                                   "Agriculture (1840)", "Justus von Liebig, Animal Chemistry (1842)"))
        failures += _case("(i) two builds of the toy tree give byte-identical output",
                          render(root).encode() == render(root).encode())
        write(root)
        current = check(root)
        path = root / "horizons" / "lineages" / "toy.json"
        path.write_text(path.read_text().replace("II.1", "II.2"))
        stale = check(root)
        failures += _case("(j) --check passes unchanged, fails on a changed citation",
                          current is None and bool(stale) and "differs" in stale, f"{stale}")
        shape = root / "corpora" / "toy" / "manifest.json"
        m = load(shape)
        m["included_works"] = "Toy Work"
        shape.write_text(json.dumps(m))
        try:
            render(root)
            refused = ""
        except Refused as error:
            refused = str(error)
        failures += _case("(k) an unforeseen Manifest shape is refused, naming the file",
                          "corpora/toy/manifest.json" in refused, refused)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _toy(root)
        path = root / "horizons" / "lineages" / "toy.json"
        path.write_text(path.read_text().replace(
            "Aristotle, Nicomachean Ethics II.1",
            "Francis Bacon, Novum Organum (1620), I.46; II.11-20, II.36"))
        parts, grouped = works(citations(root))
        bacon = grouped.get(norm("Francis Bacon, Novum Organum (1620)"))
        failures += _case("(l) Bacon, Novum Organum (1620), I.46; II.11-20, II.36 → one work",
                          bool(bacon) and len(bacon["cites"]) == 2 and not any(
                              k.startswith("ii") for k in grouped), f"{sorted(grouped)}")
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    try:
        if args.check:
            reason = check()
            print(f"STALE: {reason}" if reason else f"current: {OUT_REL}")
            sys.exit(1 if reason else 0)
        path = write()
    except Refused as error:
        print(f"REFUSED: {error}")
        sys.exit(1)
    data = path.read_bytes()
    print(f"wrote {OUT_REL} · {len(data)} bytes · sha256 {hashlib.sha256(data).hexdigest()} · "
          f"inputs_sha256 {inputs_sha256(REPO)}")
