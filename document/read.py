"""A Word or PowerPoint file becomes numbered parts, by code alone (Decisions S21).

    python -m document.read FILE              # the outline, then what was not read
    python -m document.read FILE --text       # the numbered text, as the panel will be given it
    python -m document.read FILE --json OUT   # the whole record, only under _tmp/

The rule everything here serves: nothing is left out in silence. Before walking a file, every text element
in it (w:t, a:t) is listed. The walk ticks one off when it reads it, or when it leaves it out and says why.
Whatever is unticked at the end goes in not_read as "unknown". So text in a place nobody thought of is
reported, not lost.

The libraries open the file and give its parts, their links and Word's styles. The text is taken from the
XML itself: python-docx's own paragraph.text drops tracked insertions and whole content controls.

Text is only ever text: no link is opened, nothing is fetched, no entity is resolved. The file's name and
its properties (author, title, company) are never read; nor is who made a change or a comment.
"""

import argparse
from functools import cache
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys
from typing import Any, Literal, Mapping, NamedTuple, Sequence
import zipfile
import zlib

import docx
from lxml import etree
import pptx
from pydantic import BaseModel, ConfigDict, model_serializer

REPO = Path(__file__).resolve().parent.parent
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024

BlockKind = Literal["paragraph", "list_item", "table", "chart", "diagram", "text_box", "footnote", "endnote", "notes"]


# ---------------------------------------------------------------- the record

class Block(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: BlockKind
    text: str
    sha256: str  # of the text alone


class Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: Literal["section", "slide"]
    heading: str  # empty where there is none
    level: int | None  # Title 0, Heading 1 is 1; None for D0 and for slides
    under: tuple[str, ...]  # the headings above it, outermost first
    blocks: tuple[Block, ...]


class NotRead(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str
    count: int
    parts: tuple[str, ...]  # empty where it belongs to the whole file
    each: tuple[int, ...]  # how many in each of `parts`
    sentence: str


class Document(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    format: Literal["docx", "pptx"]
    file_sha256: str
    text_sha256: str  # over parts and not_read only
    words: int
    parts: tuple[Part, ...]
    not_read: tuple[NotRead, ...]
    # A slide with no title → the pieces that read as one: its largest words near the top. For a person to know the slide
    # by, never for a model: render doesn't have it. Left out of the record where there is none.
    labels: dict[str, tuple[str, ...]] = {}

    @model_serializer(mode="wrap")
    def _without_empty(self, handler):
        out = handler(self)
        if not self.labels:
            out.pop("labels", None)
        return out


class DocumentRefused(Exception):
    """The file cannot be read: the message is one sentence a person can act on."""


# Every kind in not_read, in the order it is listed, with its sentence.
SENTENCES = {
    "insertions": "Tracked insertions were read as if accepted: {n}.",
    "deletions": "Tracked deletions were left out, as if accepted: {n}.",
    "hidden_text": "Hidden text was left out: {n}. It may be a mistake, or words meant for a machine.",
    "hidden_slides": "Hidden slides were left out, with their notes: {n}. They still count in the numbering.",
    "automatic_numbers": "Paragraphs with an automatic number, like the 3.2.1 beside a clause: {n}. The program draws "
                         "those numbers itself, so they are not in the text here.",
    "table_of_contents": "Tables of contents were left out: {n}.",
    "headers_footers": "Headers and footers were not read: {n}.",
    "placeholders": "Date, footer and slide-number boxes were not read: {n}.",
    "comments": "Comments were not read: {n}.",
    "pictures": "Pictures were not read, nor any words inside them: {n}.",
    "media": "Sound and video were not read: {n}.",
    "charts": "Charts were not read, so numbers shown only in a chart are missing: {n}.",
    "diagram_arrangement": "Diagrams were read as a list of their words: {n}. How the words were arranged was lost.",
    "embedded_objects": "Embedded files and objects were not read: {n}.",
    "equations": "Equations were not read: {n}.",
    "animations": "Slides whose animations were not read: {n}.",
    "field_codes": "Words inside field codes, which the page does not show, were left out: {n}.",
    "background_text": "Words on the layout behind the slides were not read: {n}.",
    "template_text": "Words that belong to the template and show on no slide were left out: {n}.",
    "unknown": "Text of a kind this reader does not handle was not read: {n} ({what}).",
}

UNPRINTED = ("background_text", "template_text")  # in the record, and not worth a reader's line
# What render says was there and could not be read, for one and for several.
MARKED = {"pictures": ("picture", "pictures"), "charts": ("chart", "charts"),
          "embedded_objects": ("embedded object", "embedded objects"),
          "unknown": ("piece of another kind", "pieces of another kind")}


# ---------------------------------------------------------------- opening the file

OTHER = "This is not a Word (.docx) or PowerPoint (.pptx) file. Save it as one of those and try again."
STRICT = "This file is in the Strict Open XML form. Save it as an ordinary .docx or .pptx and try again."
VARIANT = ("This is a template, a slide show or a file with macros. Save it as an ordinary .docx or .pptx and "
           "try again.")
OLD = "This is an old .doc or .ppt file. Open it, save it as .docx or .pptx, and try again."
PASSWORD = "This file is protected by a password. Remove the password, save it, and try again."
BROKEN = "This file is damaged and could not be opened. Open it in Word or PowerPoint, save a new copy, and try again."
EMPTY = "No text was found in this file. If its pages are pictures, a version with real text is needed."
TOO_BIG = "This file is over 20 MB. Make the pictures smaller, or take them out, and try again."
TOO_BIG_UNPACKED = "This file unpacks to more than 200 MB. Take out the large pictures or objects and try again."

MAIN = {"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml": "docx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml": "pptx"}


def parse_xml(data: bytes):
    """One XML part. A document type declaration, the only way to declare an entity, is refused: Office writes none."""
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                                                  remove_comments=True, remove_pis=True))
    if root.getroottree().docinfo.internalDTD is not None:
        raise DocumentRefused(BROKEN)
    return root


def unzip(data: bytes) -> dict[str, bytes]:
    """Every member's bytes, counted as they come out. zipfile itself stops at the size a member claims, and
    so would hide a false claim; this inflates by hand, stops at the limit, then holds each claim to account."""
    files: dict[str, bytes] = {}
    total = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = z.infolist()
    for m in members:
        if m.is_dir():
            continue
        if m.flag_bits & 1:
            raise DocumentRefused(PASSWORD)
        head = data[m.header_offset:m.header_offset + 30]
        if head[:4] != b"PK\x03\x04" or m.filename in files:
            raise DocumentRefused(BROKEN)
        start = m.header_offset + 30 + sum(struct.unpack("<HH", head[26:30]))
        packed = data[start:start + m.compress_size]
        if m.compress_type == zipfile.ZIP_STORED:
            out, whole = packed, True
            total += len(out)
        elif m.compress_type == zipfile.ZIP_DEFLATED:
            inflate, pieces = zlib.decompressobj(-15), []
            while not inflate.eof:
                piece = inflate.decompress(packed, 1 << 20)
                packed = inflate.unconsumed_tail
                if not piece and not packed:
                    break
                pieces.append(piece)
                total += len(piece)
                if total > MAX_UNPACKED_BYTES:
                    raise DocumentRefused(TOO_BIG_UNPACKED)
            out, whole = b"".join(pieces), inflate.eof
        else:
            raise DocumentRefused(BROKEN)
        if total > MAX_UNPACKED_BYTES:
            raise DocumentRefused(TOO_BIG_UNPACKED)
        if not whole or len(out) != m.file_size or zlib.crc32(out) != m.CRC:
            raise DocumentRefused(BROKEN)
        files[m.filename] = out
    return files


def open_package(data: bytes):
    """(format, the library's object, {part name: its XML root}), or a refusal by its own cause."""
    if len(data) > MAX_FILE_BYTES:
        raise DocumentRefused(TOO_BIG)
    if data[:8] == bytes.fromhex("d0cf11e0a1b11ae1"):  # the old container; a password puts a new file in one too
        if "EncryptedPackage".encode("utf-16-le") in data:
            raise DocumentRefused(PASSWORD)
        old = any(name.encode("utf-16-le") in data for name in ("WordDocument", "PowerPoint Document"))
        raise DocumentRefused(OLD if old else OTHER)
    if data[:2] != b"PK":
        raise DocumentRefused(OTHER)
    try:
        files = unzip(data)
        if "[Content_Types].xml" not in files:
            raise DocumentRefused(OTHER)
        types = parse_xml(files["[Content_Types].xml"])
        by_end = {e.get("Extension", "").lower(): e.get("ContentType", "") for e in types.iter("{*}Default")}
        by_name = {e.get("PartName", "")[1:]: e.get("ContentType", "") for e in types.iter("{*}Override")}
        kind_of = {n: by_name.get(n) or by_end.get(n.rpartition(".")[2].lower(), "") for n in files}
        kinds = {*kind_of.values(), *by_name.values()}  # a part that is listed and missing is damage, not another format
        formats = {MAIN[k] for k in kinds if k in MAIN}
        if len(formats) != 1:
            near = any(k.endswith("main+xml") and re.search("word|presentation|powerpoint|slideshow", k) for k in kinds)
            raise DocumentRefused(VARIANT if near else OTHER)
        if b"purl.oclc.org/ooxml" in files.get("_rels/.rels", b""):
            raise DocumentRefused(STRICT)
        trees = {n: parse_xml(files[n]) for n, k in kind_of.items()
                 if k.endswith("xml") and "svg" not in k and n != "[Content_Types].xml"}
        checked = io.BytesIO()
        with zipfile.ZipFile(checked, "w") as z:  # the library is handed only bytes that passed the checks above
            for name, content in files.items():
                z.writestr(name, content)
        checked.seek(0)
        form = formats.pop()
        return form, (docx.Document if form == "docx" else pptx.Presentation)(checked), trees
    except DocumentRefused:
        raise
    except Exception:  # whatever a library makes of a damaged file; its own message may hold a name
        raise DocumentRefused(BROKEN) from None


# ---------------------------------------------------------------- names in the XML

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "cx": "http://schemas.microsoft.com/office/drawing/2014/chartex",
    "dgm": "http://schemas.openxmlformats.org/drawingml/2006/diagram",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "a14": "http://schemas.microsoft.com/office/drawing/2010/main",
    "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "v": "urn:schemas-microsoft-com:vml",
    "o": "urn:schemas-microsoft-com:office:office",
}


@cache
def q(name: str) -> str:
    """'w:p' as lxml spells it."""
    prefix, _, local = name.partition(":")
    return f"{{{NS[prefix]}}}{local}"


@cache
def qs(names: str) -> tuple[str, ...]:
    return tuple(q(n) for n in names.split())


TEXT = qs("w:t a:t")
ALTERNATE, FALLBACK = qs("mc:AlternateContent mc:Fallback")
EQUATION = qs("m:oMath m:oMathPara a14:m")
VAL = q("w:val")
OFF = ("0", "false", "off")


def at(node, path: str):
    """The first element down a path of direct children, or None: at(p, 'w:pPr w:numPr')."""
    for name in path.split():
        node = node.find(q(name)) if node is not None else None
    return node


def on(node) -> bool:
    return node is not None and node.get(VAL) not in OFF


def whole(text, default: int = 0) -> int:
    return int(text) if text and re.fullmatch(r"\d{1,9}", text) else default


def chosen(alternate):
    """The one version to read of something stored twice, for new programs and old: the first that holds anything."""
    versions = [v for v in alternate if len(v)]
    return versions[0] if versions else None


def superseded(node) -> bool:
    """In the old version of something whose new version is the one read."""
    return any(chosen(f.getparent()) is not f for f in node.iterancestors(FALLBACK))


def opened(node):
    """The children, with each choice between versions replaced by the children of the one to read."""
    for child in node:
        if child.tag == ALTERNATE:
            version = chosen(child)
            if version is not None:
                yield from opened(version)
        else:
            yield child


def pieces(node) -> list:
    """The text elements in a node that hold anything but space."""
    return [t for t in node.iter(*TEXT) if (t.text or "").strip() and not superseded(t)]


def flat(text: str | None) -> str:
    """A tab or a line's end typed inside a text element shows as a space."""
    return re.sub(r"[\t\r\n]", " ", text or "")


def rows_text(rows: list[list[str]], cell: str = " | ", row: str = "\n") -> str:
    return row.join(cell.join(c) for c in rows) if any(any(c) for c in rows) else ""


# ---------------------------------------------------------------- the ledger both walkers share

def table_rows(text: str) -> list[list[str]]:
    """rows_text read back, from a new text for a table: each row's cells as they stand, without the empty lines at the end."""
    lines = text.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return [line.split("|") for line in lines]


def other_shape(old: list[list[Any]], new: list[list[Any]]) -> bool:
    """Whether a table's new rows and cells aren't the old ones': as many rows, and as many cells in each."""
    return [len(r) for r in new] != [len(r) for r in old]


class OpenPart:
    """A part while it is being filled. Tails (footnotes, endnotes, notes) are numbered apart and come last."""

    def __init__(self, id: str, kind: str, heading: str = "", level: int | None = None, under: tuple = ()):
        self.id, self.kind, self.heading, self.level, self.under = id, kind, heading, level, under
        self.blocks: list[tuple[str, str]] = []
        self.tails: list[tuple[str, str]] = []

    def close(self) -> Part:
        numbered = [(f"{self.id}.{n}", *b) for n, b in enumerate(self.blocks, 1)]
        for tail in ("footnote", "endnote", "notes"):
            mine = [text for kind, text in self.tails if kind == tail]
            numbered += [(f"{self.id}.{tail[0]}{n}", tail, text) for n, text in enumerate(mine, 1)]
        return Part(id=self.id, kind=self.kind, heading=self.heading, level=self.level, under=self.under,
                    blocks=tuple(Block(id=i, kind=k, text=t, sha256=sha(t.encode())) for i, k, t in numbered))


class Ledger:
    CARRIED = ("chart", "chartEx", "chartUserShapes", "notesSlide", "comments")

    def __init__(self, trees: dict):
        self.trees = trees
        # Held for the whole walk: lxml gives the same object for an element only while one is kept alive.
        self.texts = {name: list(root.iter(*TEXT)) for name, root in trees.items()}
        self.done: set = set()  # text elements read, or left out and named
        self.settled: set[str] = set()  # parts of the file dealt with whole
        self.parts: list[OpenPart] = []
        self.counts: dict[str, int] = {}
        self.where: dict[str, dict[str, int]] = {}  # kind: how many in each part
        self.what: dict[str, int] = {}  # for "unknown": what it was
        self.source = None  # the library's part whose links are being followed
        # Each thing counted under "pictures": (its parts, how many, its element or None where it lies behind the
        # page, the library's part it links from, whether the page shows it). For document.pictures.
        self.pictures: list[tuple] = []
        self.known_by: dict[str, tuple[str, ...]] = {}  # Document's

    def note(self, kind: str, n: int = 1, where: tuple[str, ...] = (), what: str = "") -> None:
        self.counts[kind] = self.counts.get(kind, 0) + n
        there = self.where.setdefault(kind, {})
        for part in where:
            there[part] = there.get(part, 0) + n
        if kind == "unknown":
            self.what[what] = self.what.get(what, 0) + n

    def here(self) -> tuple[str, ...]:
        return (self.parts[-1].id,)

    def leave(self, kind: str, n: int = 1, what: str = "", node=None) -> None:
        """Something left out at the place being read. node: a picture's element."""
        self.note(kind, n, self.here(), what)
        if kind == "pictures":
            self.pictures.append((self.here(), n, node, self.source, True))

    def skip(self, node, kind: str = "", what: str = "") -> None:
        """Leave out a node and all it holds. With a kind, count its pieces of text under it."""
        found = [t for t in pieces(node) if t not in self.done]
        self.done.update(node.iter(*TEXT))
        links = {v for e in node.iter() for name, v in e.attrib.items() if name.startswith(f"{{{NS['r']}}}")}
        for rel in filter(None, map(self.source.rels.get, links)):
            if self.carried(rel):
                self.settle(rel.target_part)
        if kind and found:
            self.leave(kind, len(found), what)

    def related(self, link: str):
        """The part a link leads to, or None: outside the file, or nowhere."""
        rel = self.source.rels.get(link)
        return None if rel is None or rel.is_external else rel.target_part

    def linked(self, part, *ends: str) -> list:
        return [r.target_part for r in part.rels.values() if not r.is_external and r.reltype.endswith(ends)]

    def tree(self, part):
        return self.trees.get(name_of(part))

    def settle(self, part) -> None:
        """A part of the file, and what hangs from it, needs no more accounting."""
        if part is None or name_of(part) in self.settled:
            return
        self.settled.add(name_of(part))
        for r in part.rels.values():
            if self.carried(r):
                self.settle(r.target_part)

    def carried(self, rel) -> bool:
        """Whether a link leads to something that stands or falls with the thing that links to it."""
        end = rel.reltype.rpartition("/")[2]
        return not rel.is_external and (end in self.CARRIED or end.startswith("diagram"))

    def diagram(self, ids) -> list[str]:
        """The words of a SmartArt, a line for each text in it; its stored drawing repeats them."""
        data = self.related(ids.get(q("r:dm"), ""))
        root = self.tree(data) if data is not None else None
        if root is None:
            return []
        lines = []
        for point in root.iter(q("dgm:pt")):
            self.done.update(point.iter(*TEXT))
            line = " ".join("".join(flat(t.text) for t in p.iter(*TEXT)).strip() for p in point.iter(q("a:p"))).strip()
            lines += [line] if line else []
        for name in ("lo", "qs", "cs"):
            self.settle(self.related(ids.get(q(f"r:{name}"), "")))
        for e in root.iter("{*}dataModelExt"):
            self.settle(self.related(e.get("relId", "")))
        return lines

    def sweep(self) -> None:
        """Whatever was neither read nor left out by name is said to be unknown."""
        for name, texts in self.texts.items():
            if name in self.settled:
                continue
            root = etree.QName(self.trees[name]).localname
            template = root in ("sldLayout", "sldMaster", "notesMaster", "handoutMaster")
            left = [t for t in texts if t not in self.done and (t.text or "").strip() and not superseded(t)]
            if left:
                self.note("template_text" if template else "unknown", len(left),
                          what={"glossaryDocument": "entries kept for reuse", "endnotes": "endnotes"}.get(root, "other text"))

    def finish(self, form: str, data: bytes) -> Document:
        self.sweep()
        parts = tuple(p.close() for p in self.parts)
        if not any(p.heading or p.blocks for p in parts):
            raise DocumentRefused(EMPTY)
        what = ", ".join(f"{name} {n}" for name, n in sorted(self.what.items()))
        placed = {k: sorted(there.items(), key=lambda at: int(at[0][1:])) for k, there in self.where.items()}
        not_read = tuple(NotRead(kind=k, count=self.counts[k], parts=[i for i, _ in placed[k]], each=[n for _, n in placed[k]],
                                 sentence=s.format(n=self.counts[k], what=what))
                         for k, s in SENTENCES.items() if self.counts.get(k))
        said = json.dumps([[p.model_dump(mode="json") for p in parts], [n.model_dump(mode="json") for n in not_read]],
                          ensure_ascii=False, sort_keys=True)
        return Document(format=form, file_sha256=sha(data), text_sha256=sha(said.encode()),
                        words=sum(part_words(p) for p in parts), parts=parts, not_read=not_read, labels=self.known_by)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def name_of(part) -> str:
    return str(part.partname)[1:]


def count_words(text: str) -> int:
    return sum(any(c.isalnum() for c in word) for word in text.split())


def part_words(part: Part) -> int:
    return count_words(part.heading) + sum(count_words(b.text) for b in part.blocks)


# ---------------------------------------------------------------- Word

P, TBL, TR, TC, R, SDT, TXBX, FLDCHAR = qs("w:p w:tbl w:tr w:tc w:r w:sdt w:txbxContent w:fldChar")
INSERTED, DELETED = qs("w:ins w:moveTo"), qs("w:del w:moveFrom")
WRAPPERS = qs("w:customXml w:smartTag")
INLINE = qs("w:r w:hyperlink w:fldSimple w:dir w:bdo")
CONTENTS = re.compile(r"\s*TOC\b", re.I)

# What the fonts that draw symbols mean by each code: Symbol whole, Wingdings its ticks, boxes and arrow.
SYMBOL = dict(zip([*range(0x20, 0x7F), *range(0xA1, 0xE6)],
                  " !∀#∃%&∋()∗+,−./0123456789:;<=>?≅ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ[∴]⊥_‾αβχδεφγηιϕκλμνοπθρστυϖωξψζ{|}∼"
                  "ϒ′≤⁄∞ƒ♣♦♥♠↔←↑→↓°±″≥×∝∂•÷≠≡≈…⏐⎯↵ℵℑℜ℘⊗⊕∅∩∪⊃⊇⊄⊂⊆∈∉∠∇®©™∏√⋅¬∧∨⇔⇐⇑⇒⇓◊〈®©™∑", strict=True))
WINGDINGS = {0x6F: "□", 0xA7: "▪", 0xA8: "◻", 0xE0: "→", 0xFB: "✗", 0xFC: "✓", 0xFD: "☒", 0xFE: "☑"}


class Field:
    """A field being read: its code comes first and is never text, then the result the page shows."""

    def __init__(self):
        self.code, self.shown = "", False


class Word(Ledger):
    def __init__(self, document, trees: dict):
        super().__init__(trees)
        self.source = self.main = document.part
        self.body = at(self.tree(self.main), "w:body")
        if self.body is None:
            raise DocumentRefused(BROKEN)
        self.styles = {s.get(q("w:styleId")): s for s in document.styles.element.iter(q("w:style"))}
        self.default = next((i for i, s in self.styles.items() if s.get(q("w:type")) == "paragraph"
                             and s.get(q("w:default")) in ("1", "true", "on")), None)
        numbering = next((self.tree(p) for p in self.linked(self.main, "/numbering")), None)
        find = (lambda tag, key: {} if numbering is None else {e.get(q(key)): e for e in numbering.iter(q(tag))})
        self.nums, self.abstracts = find("w:num", "w:numId"), find("w:abstractNum", "w:abstractNumId")
        self.feet = self.notes_of("/footnotes", "w:footnote")
        self.ends = self.notes_of("/endnotes", "w:endnote")
        self.fields: list[Field] = []
        self.unclosed: set = set()
        self.para = None
        self.inside = 0  # how many tables deep the walk is
        self.unseen = False  # in a run the page does not show
        # Met inside a paragraph or a table, and placed once it is known which section that belongs to.
        self.loose: list[tuple] = []
        self.boxes: list = []
        self.refs: list = []

    def notes_of(self, end: str, tag: str) -> dict:
        return {n.get(q("w:id")): n for part in self.linked(self.main, end) for n in self.tree(part).iter(q(tag))}

    def leave(self, kind: str, n: int = 1, what: str = "", node=None) -> None:
        self.loose.append((kind, n, what, node, self.source, not self.unseen))

    def skip(self, node, kind: str = "", what: str = "") -> None:
        super().skip(node, kind, what)
        for held, tag in ((self.feet, "w:footnoteReference"), (self.ends, "w:endnoteReference")):
            for ref in node.iter(q(tag)):  # a note goes with the text that refers to it
                note = held.get(ref.get(q("w:id")))
                self.done.update(note.iter(*TEXT) if note is not None else ())

    # ---- styles

    def chain(self, style_id: str | None) -> list:
        """A style, then each one it is based on."""
        out = []
        while (style := self.styles.get(style_id)) is not None and style not in out:
            out.append(style)
            based = at(style, "w:basedOn")
            style_id = based.get(VAL) if based is not None else None
        return out

    def styles_of(self, p) -> list:
        named = at(p, "w:pPr w:pStyle")
        found = self.chain(named.get(VAL)) if named is not None else []
        return found or self.chain(self.default)

    def level(self, p) -> int | None:
        """The heading's level, or None. Word treats its own 'heading 1' to 'heading 9' as such even where a
        file leaves their outline level unsaid."""
        for holder in (p, *self.styles_of(p)):
            outline = at(holder, "w:pPr w:outlineLvl")
            if outline is not None:
                n = whole(outline.get(VAL), 9)
                return n + 1 if n < 9 else None
            name = at(holder, "w:name")
            name = name.get(VAL, "").lower() if holder is not p and name is not None else ""
            if name == "title":
                return 0
            if re.fullmatch("heading [1-9]", name):
                return int(name[-1])
        return None

    def numbering(self, p) -> str | None:
        """'number' or 'bullet' where Word draws one beside the paragraph."""
        num = level = via = None
        for holder in (p, *self.styles_of(p)):
            found, depth = at(holder, "w:pPr w:numPr w:numId"), at(holder, "w:pPr w:numPr w:ilvl")
            level = depth.get(VAL) if level is None and depth is not None else level
            if found is not None:
                num, via = found.get(VAL), holder.get(q("w:styleId"))
                break
        for _ in range(5):  # a list may be defined by a style that names another list
            entry = self.nums.get(num)
            link = at(entry, "w:abstractNumId")
            abstract = self.abstracts.get(link.get(VAL)) if link is not None else None
            styled = at(abstract, "w:numStyleLink")
            onward = at(self.styles.get(styled.get(VAL)), "w:pPr w:numPr w:numId") if styled is not None else None
            if onward is None:
                break
            num = onward.get(VAL)
        if abstract is None:
            return None
        levels = {e.get(q("w:ilvl")): e for e in abstract.findall(q("w:lvl"))}
        if level is None:
            level = next((i for i, e in levels.items() if via and at(e, "w:pStyle") is not None
                          and at(e, "w:pStyle").get(VAL) == via), "0")
        own = {e.get(q("w:ilvl")): at(e, "w:lvl") for e in entry.findall(q("w:lvlOverride"))}
        drawn = own.get(level) if own.get(level) is not None else levels.get(level)
        form, text = at(drawn, "w:numFmt"), at(drawn, "w:lvlText")
        if form is not None and form.get(VAL) == "bullet":
            return "bullet"
        return "number" if text is not None and text.get(VAL, "").strip() else None

    def hidden(self, run) -> bool:
        own = at(run, "w:rPr w:vanish")
        if own is not None:
            return on(own)
        named = at(run, "w:rPr w:rStyle")

        def says(chain):
            return on(next((v for s in chain if (v := at(s, "w:rPr w:vanish")) is not None), None))
        # Word's rule for a setting like this: said by both the word's style and the paragraph's, it cancels out.
        return says(self.chain(named.get(VAL)) if named is not None else []) != says(self.styles_of(self.para))

    # ---- the walk

    def unwrapped(self, node, wanted: tuple[str, ...]):
        """The wanted children, looking inside content controls and tracked changes. The rest is named."""
        for child in opened(node):
            tag, gallery = child.tag, at(child, "w:sdtPr w:docPartObj w:docPartGallery")
            contents = gallery is not None and gallery.get(VAL) == "Table of Contents"
            if tag in wanted:
                yield child
            elif tag == SDT:
                if contents:
                    self.skip(child)
                    self.leave("table_of_contents")
                elif at(child, "w:sdtContent") is not None:
                    yield from self.unwrapped(at(child, "w:sdtContent"), wanted)
            elif tag in WRAPPERS:
                yield from self.unwrapped(child, wanted)
            elif tag in INSERTED:
                self.leave("insertions")
                yield from self.unwrapped(child, wanted)
            elif tag in DELETED:
                self.skip(child)
                self.leave("deletions")
            elif tag in EQUATION:
                self.skip(child)
                self.leave("equations")
            elif tag in qs("w:altChunk w:subDoc"):
                self.leave("unknown", 1, "inserted files")
            else:
                self.skip(child, "unknown", "other text")
            if wanted == (P, TBL) and not self.inside and (contents or tag not in (P, TBL, SDT, *WRAPPERS, *INSERTED)):
                self.settle_loose()  # it stood between paragraphs, so it belongs to the section before, not the next

    def paragraphs(self, node):
        """Each paragraph and table in a node, with its text. A paragraph whose end was deleted runs on into the next."""
        carry, last = "", None
        for child in self.unwrapped(node, (P, TBL)):
            if child.tag == TBL:
                if carry.strip():
                    yield last, carry.strip()
                carry = ""
                yield child, self.table(child)
                continue
            self.para, last, out = child, child, []
            self.inline(child, out)
            text, mark = carry + "".join(out), at(child, "w:pPr w:rPr")
            carry = ""
            if mark is not None and any(e.tag in DELETED for e in mark):
                carry = text
                if text.strip():
                    self.leave("deletions")
                continue
            if text.strip() and self.numbering(child) == "number":
                self.leave("automatic_numbers")
            yield child, text.strip()
        if carry.strip():
            yield last, carry.strip()

    def story(self, node) -> str:
        """The text of something with its own run of fields: a text box or a footnote."""
        outer = self.fields, self.unclosed
        self.start_fields(node)
        text = "\n".join(t for _, t in self.paragraphs(node) if t)
        self.fields, self.unclosed = outer
        return text

    def start_fields(self, node) -> None:
        """A field that never ends must not swallow what follows it, so those are found first and ignored."""
        waiting = []
        for mark in node.iter(FLDCHAR):
            around = []
            for a in mark.iterancestors():
                if a is node:
                    break
                around.append(a.tag)
            if any(tag in (TXBX, *DELETED) for tag in around) or superseded(mark):
                continue
            kind = mark.get(q("w:fldCharType"))
            if kind == "begin":
                waiting.append(mark)
            elif kind == "end" and waiting:
                waiting.pop()
        self.fields, self.unclosed = [], set(waiting)

    def table(self, tbl) -> str:
        """A row a line. A table inside a cell is read there, on the cell's one line, its own cells parted by commas."""
        marks = (", ", "; ") if self.inside else (" | ", "\n")
        self.inside += 1
        rows = []
        for tr in self.unwrapped(tbl, (TR,)):
            if at(tr, "w:trPr w:del") is not None:
                self.skip(tr)
                self.leave("deletions")
                continue
            if at(tr, "w:trPr w:ins") is not None:
                self.leave("insertions")
            if on(at(tr, "w:trPr w:hidden")):
                self.skip(tr, "hidden_text")
                continue
            cells = []
            for tc in self.unwrapped(tr, (TC,)):
                if at(tc, "w:tcPr w:cellDel") is not None:
                    self.skip(tc)
                    self.leave("deletions")
                    continue
                if at(tc, "w:tcPr w:cellIns") is not None:
                    self.leave("insertions")
                merges = [m for m in (at(tc, "w:tcPr w:vMerge"), at(tc, "w:tcPr w:hMerge")) if m is not None]
                if any(m.get(VAL, "continue") == "continue" for m in merges):  # the rest of a merged cell
                    self.skip(tc, "unknown", "text under a merged cell")
                    cells.append("")
                else:
                    cells.append(" ".join(t.replace("\n", " ") for _, t in self.paragraphs(tc) if t))
                span = at(tc, "w:tcPr w:gridSpan")
                cells += [""] * (min(whole(span.get(VAL), 1), 63) - 1 if span is not None else 0)
            rows.append(cells)
        self.inside -= 1
        return rows_text(rows, *marks)

    def inline(self, node, out: list[str]) -> None:
        for child in self.unwrapped(node, INLINE):
            if child.tag == R:
                self.run(child, out)
            elif child.tag == q("w:fldSimple") and CONTENTS.match(child.get(q("w:instr"), "")):
                self.skip(child)
                self.leave("table_of_contents")
            else:
                self.inline(child, out)

    def away(self, hidden: bool) -> str:
        """Why text at this point is not on the page; empty where it is."""
        if any(f.shown and CONTENTS.match(f.code) for f in self.fields):
            return "table_of_contents"
        if any(not f.shown for f in self.fields):
            return "field_codes"
        return "hidden_text" if hidden else ""

    def run(self, run, out: list[str]) -> None:
        hidden = self.hidden(run)
        for child in opened(run):
            tag, away = etree.QName(child).localname if child.tag.startswith(f"{{{NS['w']}}}") else "", self.away(hidden)
            if tag == "fldChar":
                self.field(child)
            elif tag == "instrText":
                if self.fields:
                    self.fields[-1].code += child.text or ""
            elif tag in ("rPr", "delText", "delInstrText", "footnoteRef", "endnoteRef", "annotationRef"):
                pass
            elif tag == "commentReference":
                self.leave("comments", 0)
            elif away and tag in ("footnoteReference", "endnoteReference"):
                self.leave_out((self.feet if tag[0] == "f" else self.ends).get(child.get(q("w:id"))), away)
            elif away and child.find(f".//{q('dgm:relIds')}") is not None:  # a SmartArt, its words elsewhere
                self.diagram(child.find(f".//{q('dgm:relIds')}"))
                self.leave(away)
            elif away and pieces(child):
                self.leave_out(child, away)
            elif tag == "t":
                self.done.add(child)
                out.append("" if away else flat(child.text))
            elif tag in ("tab", "ptab"):
                out.append("" if away else " ")
            elif tag in ("br", "cr"):
                out.append("" if away else "\n")
            elif tag == "noBreakHyphen":
                out.append("" if away else "\u2011")
            elif tag == "sym":
                if away == "hidden_text":
                    self.leave(away)
                elif not away:
                    out.append(self.symbol(child))
            elif tag in ("footnoteReference", "endnoteReference"):
                self.refs.append((tag.removesuffix("Reference"), child.get(q("w:id"))))
            elif tag == "ruby":  # the word itself; the small guide above it is named as unknown
                if at(child, "w:rubyBase") is not None:
                    self.inline(at(child, "w:rubyBase"), out)
                self.skip(child, "unknown", "guides to pronunciation")
            elif tag in ("drawing", "pict"):
                self.unseen = bool(away)
                self.graphic(child)
                self.unseen = False
            elif tag == "object":
                self.skip(child, "unknown", "text on an embedded object")
                self.leave("embedded_objects")
            else:
                self.skip(child, "unknown", "other text")

    def leave_out(self, node, away: str) -> None:
        """Text that is not on the page. A table of contents is counted once, where it starts, not by its words."""
        if node is not None:
            self.skip(node, "" if away == "table_of_contents" else away)

    def field(self, mark) -> None:
        kind = mark.get(q("w:fldCharType"))
        if kind == "begin" and mark not in self.unclosed:
            self.fields.append(Field())
            if any(True for _ in mark.iter(*qs("w:ddList w:checkBox"))):
                self.leave("unknown", 1, "answers in form boxes")
        elif kind == "separate" and self.fields:
            self.fields[-1].shown = True
            if CONTENTS.match(self.fields[-1].code):
                self.leave("table_of_contents")
        elif kind == "end" and self.fields:
            self.fields.pop()

    def symbol(self, sym) -> str:
        font, raw = sym.get(q("w:font"), "").lower(), sym.get(q("w:char"), "")
        code = int(raw, 16) if re.fullmatch("[0-9A-Fa-f]{1,4}", raw) else 0
        table = {"symbol": SYMBOL, "wingdings": WINGDINGS}.get(font)
        if table is not None or 0xF000 <= code <= 0xF0FF:
            found = (table or {}).get(code & 0xFF)
        else:
            found = chr(code) if code >= 0x20 and not 0xD800 <= code <= 0xF8FF else None
        if found is None:
            self.leave("unknown", 1, "symbols shown here as \ufffd")
        return found or "\ufffd"

    def graphic(self, node) -> None:
        for child in opened(node):
            tag = child.tag
            if tag == TXBX:
                self.boxes.append(("text_box", child))
            elif tag in qs("pic:pic a:blip v:imagedata"):
                self.leave("pictures", node=child)
            elif tag in qs("c:chart cx:chart"):
                self.skip(child)
                self.leave("charts")
            elif tag == q("dgm:relIds"):
                self.boxes.append(("diagram", "\n".join(self.diagram(child))))
                self.leave("diagram_arrangement")
            elif tag == q("o:OLEObject"):
                self.leave("embedded_objects")
            elif tag == q("v:textpath") and child.get("string"):
                self.leave("unknown", 1, "WordArt")
            elif tag in TEXT:
                self.skip(child, "unknown", "words on a drawing")
            else:
                self.graphic(child)

    def put(self) -> OpenPart:
        """The section being filled; D0 is made only if something comes before the first heading."""
        if not self.parts:
            self.parts.append(OpenPart("D0", "section"))
        return self.parts[-1]

    def settle_loose(self) -> None:
        """Place what the last paragraph or table held besides its own text."""
        while self.loose or self.boxes or self.refs:
            part = self.put()
            for kind, n, what, node, source, seen in self.loose:
                self.note(kind, n, (part.id,), what)
                if kind == "pictures":
                    self.pictures.append(((part.id,), n, node, source, seen))
            boxes, refs, self.loose, self.boxes, self.refs = self.boxes, self.refs, [], [], []
            for kind, box in boxes:
                text = box if kind == "diagram" else self.story(box)
                if text:
                    part.blocks.append((kind, text))
            for kind, ref in refs:
                note = (self.feet if kind == "footnote" else self.ends).pop(ref, None)  # one referred to twice is read once
                if note is not None:
                    self.source = self.linked(self.main, f"/{kind}s")[0]
                    text = self.story(note)
                    self.source = self.main
                    if text:
                        part.tails.append((kind, text))

    def read(self) -> None:
        above: list[OpenPart] = []
        self.start_fields(self.body)
        for node, text in self.paragraphs(self.body):
            level = self.level(node) if node.tag == P else None
            if text and level is not None:
                above = [p for p in above if p.level < level]
                number = len(self.parts) + (not self.parts or self.parts[0].id != "D0")
                self.parts.append(OpenPart(f"D{number}", "section", " ".join(text.split()), level,
                                           tuple(p.id for p in above)))
                above.append(self.parts[-1])
            elif text:
                kind = "table" if node.tag == TBL else "list_item" if self.numbering(node) else "paragraph"
                self.put().blocks.append((kind, text))
            self.settle_loose()
        self.settle_loose()
        for part in self.linked(self.main, "/comments"):
            self.note("comments", sum(1 for _ in self.tree(part).iter(q("w:comment"))))
            self.settle(part)
        for part in self.linked(self.main, "/header", "/footer"):
            root = self.tree(part)
            if pieces(root) or any(e.tag in qs("a:blip v:imagedata") or e.get("string") for e in root.iter()):
                self.note("headers_footers")
            self.settle(part)


# ---------------------------------------------------------------- PowerPoint

SP, GROUP, PICTURE, FRAME, CONNECTOR, INK = qs("p:sp p:grpSp p:pic p:graphicFrame p:cxnSp p:contentPart")
TITLES = ("title", "ctrTitle")
FURNITURE = ("dt", "ftr", "sldNum", "hdr")


def holder_of(shape):
    """The p:ph of a shape that fills a place in its layout, or None."""
    return next((e for wrap in ("p:nvSpPr", "p:nvPicPr", "p:nvGraphicFramePr")
                 if (e := at(shape, f"{wrap} p:nvPr p:ph")) is not None), None)


def holder_type(shape) -> str | None:
    ph = holder_of(shape)
    return None if ph is None else ph.get("type", "obj")


class Slides(Ledger):
    def __init__(self, presentation, trees: dict):
        super().__init__(trees)
        self.presentation = presentation
        self.layout = self.master = None  # XML of what lies behind the slide being read
        self.lines: list[Line] = []  # the slide's own, outside tables, charts and notes

    # ---- text

    def body(self, body, shape=None) -> list[tuple[str, str]]:
        """(kind, text) of each paragraph that holds text."""
        out = []
        for p in body.iter(q("a:p")) if body is not None else ():
            text = []
            for child in opened(p):
                if child.tag in qs("a:r a:fld"):
                    found = child.findall(q("a:t"))
                    self.done.update(found)
                    text += [flat(t.text) for t in found]
                elif child.tag == q("a:br"):
                    text.append("\n")
                elif child.tag in EQUATION:
                    self.skip(child)
                    self.leave("equations")
                else:
                    self.skip(child, "unknown", "other text")
            joined = "".join(text).strip()
            if joined:
                bullet = self.bullet(p, body, shape)
                if bullet == "number":
                    self.leave("automatic_numbers")
                out.append(("list_item" if bullet else "paragraph", joined))
        return out

    def bullet(self, p, body, shape) -> str | None:
        """'number' or 'bullet' where one is drawn: said by the paragraph, its shape, or what lies behind it."""
        for source in said_of(p, body, shape, self.layout, self.master):
            for tag, answer in (("a:buNone", None), ("a:buAutoNum", "number"), ("a:buChar", "bullet"), ("a:buBlip", "bullet")):
                if at(source, tag) is not None:
                    return answer
        return None

    # ---- shapes

    def put(self, kind: str, text: str, notes: bool) -> None:
        if text and notes:
            self.parts[-1].tails.append(("notes", text))
        elif text:
            self.parts[-1].blocks.append((kind, text))

    def shapes(self, node, title=None, notes: bool = False) -> None:
        for shape in opened(node):
            if shape is title:
                continue
            named = next((e for wrap in shape if (e := at(wrap, "p:cNvPr")) is not None), None)
            if named is not None and named.get("hidden") in ("1", "true"):
                if not pieces(shape) and any(True for _ in shape.iter(FRAME)):  # a chart or diagram, its words elsewhere
                    self.leave("hidden_text")
                self.skip(shape, "hidden_text")
            elif holder_type(shape) in FURNITURE:
                if pieces(shape):
                    self.skip(shape)
                    self.leave("placeholders")
            elif shape.tag == SP:
                said, had = self.body(at(shape, "p:txBody"), shape), len(self.parts[-1].blocks)
                for kind, text in said:
                    self.put(kind, text, notes)
                held = [] if notes or not said else [p for p in at(shape, "p:txBody").iter(q("a:p")) if pieces(p)]
                if len(held) == len(said):
                    self.lines += [Line(had + n, text, p, shape) for n, ((_, text), p) in enumerate(zip(said, held), 1)]
                if at(shape, "p:spPr a:blipFill") is not None:
                    self.leave("pictures", node=at(shape, "p:spPr a:blipFill"))
            elif shape.tag == GROUP:
                self.shapes(shape, notes=notes)
            elif shape.tag == PICTURE:
                inner = at(shape, "p:nvPicPr p:nvPr")
                media = inner is not None and any(etree.QName(e).localname in ("videoFile", "audioFile", "wavAudioFile",
                                                                              "audioCd", "quickTimeFile", "media")
                                                  for e in inner.iter())
                self.leave("media" if media else "pictures", node=shape)
            elif shape.tag == INK:
                self.leave("pictures", node=shape)
            elif shape.tag == FRAME:
                self.frame(shape, notes)
            else:
                self.skip(shape, "unknown", "other text")

    def frame(self, shape, notes: bool) -> None:
        data = at(shape, "a:graphic a:graphicData")
        for thing in opened(data) if data is not None else ():
            if thing.tag == q("a:tbl"):
                self.put("table", self.table(thing), notes)
            elif thing.tag == q("c:chart"):
                self.put("chart", self.chart(thing), notes)
            elif thing.tag == q("dgm:relIds"):
                self.put("diagram", "\n".join(self.diagram(thing)), notes)
                self.leave("diagram_arrangement")
            elif thing.tag == q("p:oleObj"):
                self.skip(thing, "unknown", "text on an embedded object")
                self.leave("embedded_objects")
            else:
                newer = thing.tag == q("cx:chart")
                self.skip(thing)
                self.leave("unknown", 1, "charts of the newer kind" if newer else "objects of another kind")

    def table(self, tbl) -> str:
        rows = []
        for tr in tbl.iter(q("a:tr")):
            cells = []
            for tc in tr.findall(q("a:tc")):
                if tc.get("hMerge") in ("1", "true") or tc.get("vMerge") in ("1", "true"):
                    self.skip(tc, "unknown", "text under a merged cell")
                    cells.append("")
                else:
                    cells.append(" ".join(t.replace("\n", " ") for _, t in self.body(at(tc, "a:txBody"))))
            rows.append(cells)
        return rows_text(rows)

    def chart(self, link) -> str:
        """A chart's type, titles, categories, series, values and written labels, each exactly as the file stores it."""
        part = self.related(link.get(q("r:id"), ""))
        root = self.tree(part) if part is not None else None
        plot = at(root, "c:chart c:plotArea")
        series = [s for kind in plot if kind.tag.endswith("Chart") for s in kind.findall(q("c:ser"))] if plot is not None else []
        if not any(True for s in series for _ in s.iter(q("c:v"))):
            self.leave("charts")
            self.settle(part)
            return ""
        lines = ["Chart: " + " and ".join(dict.fromkeys(chart_type(k) for k in plot if k.tag.endswith("Chart")))]
        slide, self.source = self.source, part
        titled = [("Title", at(root, "c:chart c:title"))]
        titled += [(f"{name} axis", axis.find(q("c:title"))) for axis in plot
                   for tag, name in (("c:catAx", "Category"), ("c:valAx", "Value"), ("c:dateAx", "Date"), ("c:serAx", "Series"))
                   if axis.tag == q(tag) and getattr(at(axis, "c:delete"), "attrib", {"val": "0"}).get("val", "1") in OFF]
        for name, title in titled:
            words = "" if title is None else " ".join(t for _, t in self.body(title)) or " ".join(points(title))
            lines += [f"{name}: " + " ".join(words.split())] if words else []
        shared = None
        for n, s in enumerate(series, 1):
            groups = [points(at(s, tag)) for tag in ("c:cat", "c:xVal")]
            across = next((g for g in groups if g), [])
            if across and across != shared:
                lines.append("Categories: " + " | ".join(across))
                shared = across
            name = " ".join(points(at(s, "c:tx"))) or str(n)
            values = points(at(s, "c:val")) or points(at(s, "c:yVal"))
            lines.append(f"Series {name}: " + " | ".join(values))
            sizes = points(at(s, "c:bubbleSize"))
            lines += [f"Sizes {name}: " + " | ".join(sizes)] if sizes else []
            labels = self.labels(s, name, shared or [], values)
            lines += [f"Labels {name}: " + " | ".join(labels)] if labels else []
        self.skip(root, "unknown", "other words on charts")
        self.source = slide
        for drawn in self.linked(part, "/chartUserShapes"):
            self.skip(self.tree(drawn), "unknown", "other words on charts")
        return "\n".join(flat(line) for line in lines)

    def labels(self, series, name: str, across: list[str], values: list[str]) -> list[str]:
        """The labels someone wrote on a series' points, each after its category."""
        def nth(found: list[str], i: int) -> str:
            return found[i] if i < len(found) else ""
        cells = points(next(series.iter("{*}dlblRangeCache"), None))  # labels taken from cells
        written = {whole(at(d, "c:idx").get("val")): " ".join(t for _, t in self.body(at(d, "c:tx")))
                   for d in series.iter(q("c:dLbl")) if at(d, "c:idx") is not None}
        if cells and not any(written.values()):
            written = dict(enumerate(cells))
        out = []
        for i, text in sorted(written.items()):
            for mark, said in (("[CELLRANGE]", nth(cells, i)), ("[VALUE]", nth(values, i)),
                               ("[CATEGORY NAME]", nth(across, i)), ("[SERIES NAME]", name)):
                text = text.replace(mark, said)
            text = " ".join(text.split())
            out += [f"{nth(across, i) or i + 1}: {text}"] if text else []
        return out

    # ---- slides

    def label(self) -> None:
        """The slide's largest words near the top, where they stand out: larger than the most of its other words, and no
        other shape up there has any as large."""
        height = self.presentation.slide_height or 0
        sizes = [size_of(x, self.layout, self.master, self.presentation.element) for x in self.lines]
        near = [n for n, x in enumerate(self.lines) if (y := top_of(x.shape, self.layout, self.master)) is not None
                and y < LABEL_ABOVE * height]
        if not near:
            return
        largest = max(sizes[n] for n in near)
        mine = [n for n in near if sizes[n] == largest]
        others = sorted(size for n, size in enumerate(sizes) if n not in mine for _ in self.lines[n].text)
        together = mine == list(range(mine[0], mine[-1] + 1)) and all(self.lines[n].shape is self.lines[mine[0]].shape for n in mine)
        if (together and len(mine) <= LABEL_LINES and sum(count_words(self.lines[n].text) for n in mine) <= LABEL_WORDS
                and (not others or largest >= LABEL_LARGER * others[len(others) // 2])):
            slide = self.parts[-1].id
            self.known_by[slide] = tuple(f"{slide}.{self.lines[n].block}" for n in mine)

    def behind(self, slide_part) -> list:
        """The layout and the master, each with whether its own shapes show on the slide."""
        layout = self.linked(slide_part, "/slideLayout")[0]
        master = self.linked(layout, "/slideMaster")[0]
        shows = [self.tree(p).get("showMasterSp") not in OFF for p in (slide_part, layout)]
        return [(layout, shows[0]), (master, all(shows))]

    def comments(self, part) -> None:
        for found in self.linked(part, "/comments"):
            root = self.tree(found)
            self.leave("comments", sum(etree.QName(e).localname in ("cm", "reply") for e in root.iter()))
            self.settle(found)

    def slide(self, n: int, part) -> list:
        root, self.source = self.tree(part), part
        if root.get("show") in OFF:
            self.note("hidden_slides", 1, (f"S{n}",))
            self.settle(part)
            return []
        self.parts.append(OpenPart(f"S{n}", "slide"))
        behind = self.behind(part)
        self.layout, self.master = (self.tree(p) for p, _ in behind)
        tree = at(root, "p:cSld p:spTree")
        title = next((s for s in opened(tree) if s.tag == SP and holder_type(s) in TITLES and pieces(s)), None)
        if title is not None:
            self.parts[-1].heading = " ".join(" ".join(t for _, t in self.body(at(title, "p:txBody"), title)).split())
        self.lines = []
        self.shapes(tree, title)
        if not self.parts[-1].heading:
            self.label()
        if at(root, "p:cSld p:bg") is not None and any(True for _ in at(root, "p:cSld p:bg").iter(q("a:blip"))):
            self.leave("pictures")
        if at(root, "p:cSld p:controls") is not None:
            self.leave("embedded_objects", len(at(root, "p:cSld p:controls")))
        if any(e.get("presetClass") for timing in root.iter(q("p:timing")) for e in timing.iter(q("p:cTn"))):
            self.leave("animations")
        self.comments(part)
        self.layout = self.master = None
        for notes in self.linked(part, "/notesSlide"):
            self.source = notes
            self.shapes(at(self.tree(notes), "p:cSld p:spTree"), notes=True)
        return [p for p, shown in behind if shown]

    def read(self) -> None:
        shown: dict = {}
        for n, slide in enumerate(self.presentation.slides, 1):
            for part in self.slide(n, slide.part):
                shown.setdefault(name_of(part), []).append(f"S{n}")
        for name, slides in shown.items():
            for shape in opened(at(self.trees[name], "p:cSld p:spTree")):
                if holder_of(shape) is None:
                    found = pieces(shape)
                    self.done.update(found)
                    pictures = sum(1 for _ in shape.iter(PICTURE))
                    for kind, count in (("background_text", len(found)), ("pictures", pictures)):
                        if count:
                            self.note(kind, count, tuple(slides))
                            if kind == "pictures":
                                self.pictures.append((tuple(slides), count, None, None, True))
        names = [e for e in self.tree(self.presentation.part).iter(q("p14:section")) if e.get("name")]
        if names:
            self.note("unknown", len(names), what="names of the deck's own sections")


# What counts as standing out, for a slide's label: judged by eye on a few decks, not measured.
LABEL_ABOVE, LABEL_LARGER, LABEL_LINES, LABEL_WORDS = 0.4, 1.15, 3, 25


class Line(NamedTuple):
    block: int  # its number in the slide
    text: str
    p: Any
    shape: Any


def holders(shape, layout, master) -> list:
    """The shapes behind one that fills a place: the layout's, then the master's."""
    ph = holder_of(shape) if shape is not None else None
    if ph is None or layout is None:
        return []
    family = "title" if ph.get("type", "obj") in TITLES else "body"
    return [sp for root, same in ((layout, lambda e: e.get("idx", "0") == ph.get("idx", "0")),
                                  (master, lambda e: e.get("type", "obj") == family))
            for sp in [sp for sp in root.iter(SP) if holder_of(sp) is not None and same(holder_of(sp))][:1]]


def said_of(p, body, shape, layout, master, presentation=None) -> list:
    """Where a paragraph's look is said, the nearest first: itself, its shape, and what lies behind a shape that fills a
    place. With the presentation, then what every other shape starts from. Any may be None."""
    own = at(p, "a:pPr")
    level = f"a:lvl{min(whole(own.get('lvl') if own is not None else None), 8) + 1}pPr"
    said = [own, at(body, f"a:lstStyle {level}")]
    ph = holder_of(shape) if shape is not None else None
    if ph is not None and layout is not None:
        family = "title" if ph.get("type", "obj") in TITLES else "body"
        said += [at(sp, f"p:txBody a:lstStyle {level}") for sp in holders(shape, layout, master)]
        said.append(at(master, f"p:txStyles p:{family}Style {level}"))
    elif presentation is not None:
        said += [at(master, f"p:txStyles p:otherStyle {level}"), at(presentation, f"p:defaultTextStyle {level}")]
    return said


def size_of(line: Line, layout, master, presentation) -> int:
    """The size most of its characters have, in hundredths of a point, as shrunk to fit."""
    body = at(line.shape, "p:txBody")
    behind = next((whole(e.get("sz")) for s in said_of(line.p, body, line.shape, layout, master, presentation)
                   if (e := at(s, "a:defRPr")) is not None and e.get("sz")), 1800)
    sizes: dict[int, int] = {}
    for t in pieces(line.p):
        props = at(t.getparent(), "a:rPr")
        size = whole(props.get("sz") if props is not None else None) or behind
        sizes[size] = sizes.get(size, 0) + len(t.text)
    fit = at(body, "a:bodyPr a:normAutofit")
    return max(sizes, key=sizes.get, default=behind) * (whole(fit.get("fontScale") if fit is not None else None) or 100000) // 100000


def top_of(shape, layout, master) -> float | None:
    """How far down the slide it begins, or None where nothing says: its own, or that of the shape behind it."""
    off = next((e for s in (shape, *holders(shape, layout, master)) if (e := at(s, "p:spPr a:xfrm a:off")) is not None), None)
    if off is None:
        return None
    try:
        y = float(off.get("y"))
        for group in shape.iterancestors(GROUP):
            moved = at(group, "p:grpSpPr a:xfrm")
            if at(moved, "a:chOff") is not None:
                inner, outer = (float(at(moved, tag).get("cy")) for tag in ("a:chExt", "a:ext"))
                y = (y - float(at(moved, "a:chOff").get("y"))) * (outer / inner if inner else 1) + float(at(moved, "a:off").get("y"))
        return y
    except (TypeError, ValueError, AttributeError):  # a place that is no number
        return None


def chart_type(kind) -> str:
    """barChart as 'bar chart'; one whose bars stand up is a column chart."""
    name = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=D)(?=[A-Z])", " ", etree.QName(kind).localname)
    direction = kind.find(q("c:barDir"))
    if direction is not None and direction.get("val", "col") == "col":
        name = name.replace("bar", "column")
    return name[0] + name[1:].replace("Chart", "chart")


def points(node) -> list[str]:
    """The stored values of one reference, in place: a gap is left blank, and levels of a category are joined."""
    if node is None:
        return []
    levels = list(node.iter(q("c:lvl"))) or [node]
    columns = []
    for level in levels:
        found = {whole(pt.get("idx")): "".join(v.text or "" for v in pt.iter(q("c:v"))) for pt in level.iter(q("c:pt"))}
        if not found:
            columns.append({0: v.text or "" for v in level.findall(q("c:v"))})
        else:
            columns.append(found)
    last = max((i for c in columns for i in c), default=-1)
    total = max([last + 1, *(whole(e.get("val")) for e in node.iter(q("c:ptCount")))])
    stored = sorted({i for c in columns for i in c})
    places = range(total) if total <= 10 * len(stored) + 1000 else stored  # a false count makes no million blanks
    return [" / ".join(c[i] for c in reversed(columns) if c.get(i)) for i in places] if stored else []


# ---------------------------------------------------------------- the two things given

def walked(data: bytes):
    """(the document, the walker that read it: document.pictures takes the pictures it met)"""
    form, opened_by_library, trees = open_package(data)
    try:
        walker = (Word if form == "docx" else Slides)(opened_by_library, trees)
        walker.read()
        return walker.finish(form, data), walker
    except (RecursionError, LookupError):  # nested past all reason, or a link to something that is not there
        raise DocumentRefused(BROKEN) from None


def read_document(data: bytes) -> Document:
    return walked(data)[0]


UNTITLED = {"section": "(before the first heading)", "slide": "(no title)"}


def title_of(part: Part) -> str:
    return part.heading or UNTITLED[part.kind]


def labelled(document: Document) -> dict[str, str]:
    """Each slide with no title, and the words it can be known by: for a person, and never in render."""
    text = {b.id: b.text for p in document.parts for b in p.blocks}
    return {slide: " ".join(" ".join(text[i] for i in pieces if i in text).split()) for slide, pieces in document.labels.items()}


# The kinds of piece that nothing can be added after, by format: what document.redraft.insert refuses as `kind`.
SHUT = {"pptx": ("table", "chart", "diagram"), "docx": ("chart", "diagram", "text_box", "footnote", "endnote")}


def no_new_after(document: Document) -> list[str]:
    """The places that can't have a new piece after them, in the document's order. On a slide also its title, whether or
    not it has one, and the pieces that stand for one: a piece added there would land in the title's own box."""
    slides = document.format == "pptx"
    titles = {i for pieces in document.labels.values() for i in pieces}
    return [i for p in document.parts for i, shut in
            [(p.id, slides), *((b.id, b.kind in SHUT[document.format] or b.id in titles) for b in p.blocks)] if shut]


# What stands before a picture's description, by whether the asker corrected it. No figure sees a picture.
DESCRIBED = {False: "A picture, described by a model, not the author's words: ",
             True: "A picture, described by a model and corrected by the asker, not the author's words: "}


def is_picture(id: str) -> bool:
    """S10.p1: a picture's own kind of id, which no block has."""
    return re.fullmatch(r"[DS]\d+\.p\d+", id) is not None


def render(document: Document, pictures: Sequence[Mapping[str, Any]] = ()) -> str:
    """The one text the panel will be given. A block's later lines are indented, so only a real id starts a line.
    What a part held and nobody could read is said after its blocks, so that the part is not taken to be empty.
    pictures: those that were described, each with its id, its text and whether the asker corrected it."""
    out = []
    for part in document.parts:
        out.append(f"{'#' * ((part.level or 0) + 1)} {part.id} {title_of(part)}")
        out += [f"[{b.id}] " + b.text.replace("\n", "\n    ") for b in part.blocks]
        mine = [p for p in pictures if p["id"].startswith(f"{part.id}.")]
        out += [f"[{p['id']}] {DESCRIBED[p['corrected']]}" + p["text"].replace("\n", "\n    ") for p in mine]
        lost = unreadable(document, part.id, len(mine))
        out += [f"[{part.id}: {lost} here could not be read]"] if lost else []
        out.append("")
    return "\n".join(out)


def unreadable(document: Document, id: str, described: int = 0) -> str:
    """'3 pictures and 1 chart', or nothing. described: how many of its pictures were."""
    found = {n.kind: dict(zip(n.parts, n.each)).get(id, 0) - (described if n.kind == "pictures" else 0) for n in document.not_read}
    said = [f"{found[kind]} {names[found[kind] > 1]}" for kind, names in MARKED.items() if found.get(kind)]
    return " and ".join(filter(None, [", ".join(said[:-1]), *said[-1:]]))


def places(text: str) -> dict[str, str]:
    """render read back: each id's own text (a part's id: its heading; a picture's: its description, without the words
    before it that say so), in the document's order."""
    out: dict[str, str] = {}
    last = None
    for line in text.split("\n"):
        part, block = re.match(r"#+ ([DS]\d+) (.*)", line), re.match(r"\[([DS]\d+\.[a-z]?\d+)\] (.*)", line)
        if part or block:
            last = (part or block)[1]
            out[last] = "" if part and part[2] in UNTITLED.values() else (part or block)[2]
            if is_picture(last):
                out[last] = out[last].removeprefix(DESCRIBED[False]).removeprefix(DESCRIBED[True])
        elif line.startswith("    ") and last:
            out[last] += "\n" + line[4:]
    return out


def under(text: str) -> dict[str, tuple[str, ...]]:
    """Each part's id → every place in it, in order: its heading, its pieces, and the parts inside it with theirs. The
    text before the first heading holds only its own pieces."""
    out: dict[str, list[str]] = {}
    open_: list[tuple[int, str]] = []  # the parts the walk is inside, outermost first
    for id in places(text):
        if "." not in id:
            marks, heading = re.search(rf"^(#+) {id} (.*)$", text, re.M).groups()
            open_ = [(d, i) for d, i in open_ if d < len(marks)]
            open_.append((99 if heading == UNTITLED["section"] else len(marks), id))  # 99: nothing is inside it
            out[id] = []
        for _, part in open_:
            out[part].append(id)
    return {i: tuple(held) for i, held in out.items()}


def printed(document: Document) -> list[NotRead]:
    """What was not read, as a person is told it."""
    return [n for n in document.not_read if n.kind not in UNPRINTED]


def outline(document: Document) -> str:
    name = {"docx": "Word", "pptx": "PowerPoint"}[document.format]
    out = [f"{name}: {len(document.parts)} parts, {document.words} words", ""]
    for part in document.parts:
        out.append(f"{'  ' * len(part.under)}{part.id}  {title_of(part)}  "
                   f"(blocks {len(part.blocks)}, words {part_words(part)})")
    left = printed(document)
    out += ["", "Not read, or read with a loss:" if left else "Nothing was left out."]
    out += [f"  {n.kind}: {n.sentence}" + (f" In {', '.join(n.parts)}." if n.parts else "") for n in left]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--text", action="store_true", help="print the numbered text instead of the outline")
    parser.add_argument("--json", type=Path, metavar="OUT", help="write the record, only under _tmp/")
    args = parser.parse_args()
    if args.json and not args.json.resolve().is_relative_to(REPO / "_tmp"):
        print("The record can only be written under _tmp/.")
        return 1
    try:
        try:
            data = args.file.read_bytes()
        except OSError:
            raise DocumentRefused("That file could not be opened. Check that it is there and try again.") from None
        document = read_document(data)
    except DocumentRefused as refusal:
        print(refusal)
        return 1
    if args.json:
        args.json.resolve().parent.mkdir(parents=True, exist_ok=True)
        args.json.resolve().write_text(document.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(render(document) if args.text else outline(document))
    return 0


if __name__ == "__main__":
    sys.exit(main())
