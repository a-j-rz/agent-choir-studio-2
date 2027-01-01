"""A finished run as a short PDF for paper, made by code (V2.1).

    render_pdf(card, asking, stance)   → the PDF's bytes, from choir.scorecard's card; choir.writer_asks' asking for its
                                 to-do list, or None; and choir.view's stance of a debate, or None. No model call, and
                                 nothing is written.
    choose(card, asking, stance) → what it says: sections of blocks of lines, in order
    draw(sections, run_id)     → those lines on A4

Choosing and drawing are apart. The first half chooses, and finds nothing: every line is a value the run report or the
page's recommendations show too, or one of the fixed words in LABELS. A run that failed, or a finding about the evidence or
in red, is said before the answer. The passages' own texts are left out.

The second half draws, and chooses nothing. Every word from a run is escaped before reportlab reads it, so markup prints
as it was typed and nothing is fetched. The same run always gives the same bytes. The file's own properties name the run
and nothing else: no question, and nothing of the document.
"""

import io
from pathlib import Path
import re
from typing import NamedTuple
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, FrameBG, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table

from choir.findings import LOOK, _Run, findings
from scripts.run_report import SHORTFALL, SOLO_WORDS

VERDICT = {"supports": "supports it", "partly": "only partly supports it", "does_not_support": "doesn’t support it",
           "out_of_context": "is out of context"}  # as the page's
MISQUOTED = {"not_found": "These words aren’t in the document.",
             "elsewhere": "These words aren’t in that place. They are elsewhere in the document.",
             "length": "These words weren’t checked: a quote is 3 to 40 words."}
STOPPED = {"all_no_material_change": "Nobody’s position had changed in a way that mattered.",
           "persistent_insufficient_basis": "Their texts didn’t settle it, two rounds running.",
           "round_cap": "It had reached the most rounds a debate may have.",
           "hard_fail": "Two figures had failed, and it can’t go on with two."}
MEASURES = ("evidence", "deliberation", "run")  # what is behind the report stays in the report
LABELS = {
    "stance": {"adversarial": "Adversarial debate", "collegiate": "Collegiate debate"},
    "ended": {"complete": "Run complete", "failed": "Run failed", "aborted": "Run aborted"},
    "asked": "Asked as:", "four": "Who answered:", "none": "Nobody was asked.", "answer": "The answer",
    "no_question": "(no question recorded)",
    "no_answer": "No Editor answer in this run.", "suggested": "Suggested question:",
    "first": "Before you rely on this", "disagreed": "Challenges and questions", "changed": "Who changed position",
    "stopped": "Why it stopped", "after": "It stopped after round", "measures": "The measures", "care": "How to read it:",
    "to_do": "For you to do", "to_do_why": "New words can’t do these.", "unsaid": "Nothing was said of what to do here. Read the recommendation.",
    "recommendations": "Recommendations", "nobody": "Nobody had a recommendation.",
    "uncounted": "The run ended before it had any recommendations.", "unread": "What couldn’t be read",
    "no_place": "That place doesn’t exist:", "unopened": "They never opened this passage:",
    "nothing": "Nothing in their books for this.", "editor": "The Editor: this",
    "foot": "Built from the saved run by code, with no model call. Run",
}


# ---------------------------------------------------------------- choosing

class Line(NamedTuple):
    """One line, or one paragraph. Each part is one value or one label, so that it can be traced to where it came from."""
    look: str  # one of STYLES
    parts: tuple[str, ...]
    between: str = " "
    label: str = ""  # one of LABELS, said before them

    @property
    def text(self) -> str:
        return " ".join(filter(None, [self.label, self.between.join(self.parts)]))


class Section(NamedTuple):
    title: str  # or nothing
    blocks: list[list[Line]]  # a block is what stays together on a page, if it is short
    kind: str = ""  # "first": in a box. "measures": each block is a row: its name, its value, what was found


def line(look: str, *values, between: str = " ", label: str = "") -> Line:
    return Line(look, tuple(str(v) for v in values if v), between, label)


def serious(found) -> list[dict]:
    """The report's own cards that are about the evidence, or in red."""
    colours = {r["key"]: (g["key"], r["colour"]) for g in found["groups"] for r in g["rows"]}
    return [c for c in found["top"]["cards"] if colours[c["key"]][0] == "evidence" or colours[c["key"]][1] == "red"]


def head(card, found, stance=None) -> list[Section]:
    f, ended = card["facts"], found["top"]["ended"]
    asked = f["original_question"]
    question = f["question"] or asked or LABELS["no_question"]
    four = [c["name"] for c in f["cast"]]
    lines = [line("title", question)]
    if asked and asked != question:
        lines.append(line("small", f'"{asked}"', label=LABELS["asked"]))
    lines.append(line("small", f["started_at"].replace("T", " ")[:16] + " UTC", LABELS["ended"].get(f["status"], f["status"]),
                      LABELS["stance"].get(stance), between=" · "))
    lines.append(line("small", *four, between=" · ", label=LABELS["four"]) if four else line("small", LABELS["none"]))
    first = [line("text", ended["text"], ended["why"])] if ended else []
    first += [line("text", c["text"]) for c in serious(found)]
    return [Section("", [lines]), *([Section(LABELS["first"], [first], "first")] if first else [])]


def answer(f) -> Section:
    given, host = f["answer"], f.get("host_answer")
    if given:
        blocks = [[line("pre", given["answer"])]]
        if (given["shortfall"] or "").strip():
            blocks.append([line("h3", SHORTFALL), line("pre", given["shortfall"])])
    elif host:
        blocks = [[line("h3", host["label"]), line("pre", host["text"])]]
        if host.get("suggested_question"):
            blocks.append([line("text", f'"{host["suggested_question"]}"', label=LABELS["suggested"])])
    else:
        blocks = [[line("text", SOLO_WORDS if f.get("topology") == "solo" else LABELS["no_answer"])]]
    return Section(LABELS["answer"], blocks)


def look(found) -> Section:
    """What the report puts first, each with what it is about: every finding, whole."""
    top, rows = found["top"], {r["key"]: r for g in found["groups"] for r in g["rows"]}
    blocks = []
    for c in top["cards"]:
        about = []
        for i in rows[c["key"]]["items"]:
            if i["mark"] == LOOK:
                said = [x for part in i["parts"] if part["kind"] == "text" for x in part["lines"]]
                about.append(line("small", i["title"], *said, i["read"], between=" · "))
        blocks += [[line("h3", c["text"]), *about[:1]], *([x] for x in about[1:])]
    blocks += [[line("text", top["ended"]["text"], top["ended"]["why"])]] if top["ended"] else []
    return Section(top["title"], blocks + [[line("text", x)] for x in [top["none"], *top["lines"], top["rest"]] if x])


def debate(run, found) -> list[Section]:
    if run.alone or not any((t["round"] or 0) > 1 for t in run.turns):
        return []
    rows = {r["key"]: r for g in found["groups"] for r in g["rows"]}

    def marked(key):
        blocks = [[line("text", rows[key]["finding"])]]
        for r in (r for t in rows[key]["tables"] for r in t["rows"] if r["mark"]):
            who, did = r["cells"][:2]
            did = [did] if isinstance(did, str) else [did["text"], did["under"]]
            blocks.append([line("small", who, *did, r["note"])])
        return blocks
    last = next((r for r in reversed(run.rounds) if (r["stop"] or {}).get("reason")), None)
    why = STOPPED.get(last["stop"]["reason"], last["stop"]["reason"]) if last else None
    return [Section(LABELS["disagreed"], marked("challenges")), Section(LABELS["changed"], marked("stop_votes")),
            *([Section(LABELS["stopped"], [[line("text", last["round"], why, between=". ", label=LABELS["after"])]])] if last else [])]


def measures(found) -> Section:
    return Section(LABELS["measures"], [
        [Line("h3", (r["name"],)), Line("text", (r["value"] or "",)), line("text", r["finding"]),
         *([line("small", r["read"], label=LABELS["care"])] if r["read"] else [])]
        for g in found["groups"] if g["key"] in MEASURES for r in g["rows"]], "measures")


def where(note) -> str:
    """A recommendation's place, or a to-do's, as the tab gives it."""
    return " · ".join(x["id"] + (f' {x["heading"]}' if x["heading"] else "") + (f': {", ".join(x["pieces"])}' if x["pieces"] else "")
                      for x in note["where"])


def point(run, said) -> list[Line]:
    checks = said["checks"]
    lines = [line("h3", said["name"]), line("pre", run.words(said["point"]))]
    if not checks["place_exists"]:
        lines.append(line("warn", said["place"], label=LABELS["no_place"]))
    if checks["quote"] in MISQUOTED:
        lines.append(line("warn", f'“{run.words(said["quote"])}”', MISQUOTED[checks["quote"]]))
    sources: dict[tuple, int] = {}  # (as printed, whether it was opened, the verdict) → how many passages, in order
    for x in checks["passages"]:
        work, at = x["work"] or "", x["locator"] or ""
        source = (at if at.startswith(work) else f"{work}, {at}" if at else work) or x["passage_id"]
        key = source, x["opened"], x["verdict"]
        sources[key] = sources.get(key, 0) + 1
    for (source, opened, verdict), n in sources.items():
        source += f" ({n} passages)" if n > 1 else ""
        if not opened:
            lines.append(line("warn", source, label=LABELS["unopened"]))
        else:
            lines.append(line("small", source, *([f'{LABELS["editor"]} {VERDICT.get(verdict, verdict)}'] if verdict else []), between=" · "))
    return lines if checks["passages"] else [*lines, line("small", LABELS["nothing"])]


def to_do(run, asking) -> list[Section]:
    """What the author has to do himself, before the recommendations."""
    if run.document is None or not asking or not (asking["to_do"] or asking["unsaid"]):
        return []
    of = {n["id"]: n for n in run.document["notes"]}
    blocks = [[line("text", "☐", x["do"]), *([line("small", where(x))] if x["where"] else [])] for x in asking["to_do"]]
    blocks += [[line("text", "☐", where(of[i])), line("small", LABELS["unsaid"])] for i in asking["unsaid"] if i in of]
    return [Section(LABELS["to_do"], [[line("small", LABELS["to_do_why"])], *blocks])]


def recommendations(run) -> list[Section]:
    document = run.document
    if document is None:
        return []
    blocks = []
    for n in document["notes"]:  # a place stays on one page with the first that speaks of it
        place = [line("place", where(n))]
        for q in n["quotes"]:
            place.append(line("quote", f"“{q}”"))
            if q in n.get("pictured", ()):
                place.append(line("small", n["pictured"][q]))
        first, *more = [point(run, x) for x in n["points"]]
        blocks += [place + first, *more]
    blocks = blocks or [[line("text", LABELS["nobody"] if document["counted"] else LABELS["uncounted"])]]
    unread = [line("small", x) for x in document["not_read"]]
    return [Section(LABELS["recommendations"], blocks), *([Section(LABELS["unread"], [unread])] if unread else [])]


def choose(card, asking=None, stance=None) -> list[Section]:
    run, found = _Run(card), findings(card)
    return [*head(card, found, stance), answer(card["facts"]), look(found), *debate(run, found), *to_do(run, asking),
            *recommendations(run), measures(found), Section("", [[line("foot", card["facts"]["run_id"], label=LABELS["foot"])]])]


# ---------------------------------------------------------------- drawing

FONTS = Path(__file__).resolve().parent.parent / "fonts"
PLAIN, BOLD = "DejaVuSansCondensed", "DejaVuSansCondensed-Bold"
for _name in (PLAIN, BOLD):
    pdfmetrics.registerFont(TTFont(_name, FONTS / f"{_name}.ttf"))
MARGIN, FOOT = 20 * mm, 11 * mm
WIDTH, HEIGHT = A4[0] - 2 * MARGIN, A4[1] - 2 * MARGIN
INK, QUIET, WARN, RULE, TINT = map(HexColor, ("#1d1515", "#5d5050", "#9a3300", "#cbbdb9", "#fdf3ea"))


def _style(name, size=10.5, **more) -> ParagraphStyle:
    return ParagraphStyle(name, **{"fontName": PLAIN, "fontSize": size, "leading": size * 1.36, "textColor": INK, "spaceAfter": 4,
                                   "allowWidows": 0, "allowOrphans": 0, **more})


STYLES = {"title": _style("title", 17, fontName=BOLD, leading=22, spaceAfter=6), "h2": _style("h2", 13, fontName=BOLD, spaceBefore=12),
          "h3": _style("h3", fontName=BOLD, spaceBefore=6, spaceAfter=2), "place": _style("place", 11, fontName=BOLD, spaceBefore=10, textColor=HexColor("#4b1320")),
          "text": _style("text"), "pre": _style("pre"), "quote": _style("quote", leftIndent=10), "small": _style("small", 9, textColor=QUIET),
          "warn": _style("warn", 9, textColor=WARN), "foot": _style("foot", 9, textColor=QUIET, spaceBefore=10), "box": _style("box", 12, fontName=BOLD)}
HEADINGS = ("h2", "h3", "place", "box")
_ODD = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff]")  # no font draws these, and XML forbids most


def markup(text: str, as_typed: bool = False) -> str:
    """The text, for reportlab's Paragraph, which reads markup: none of it is markup. as_typed: its lines and spaces too."""
    text = escape(_ODD.sub("\ufffd", text.replace("\r\n", "\n")))
    if as_typed:
        text = re.sub(r"(?<= ) |(?m:^) ", "\u00a0", text.replace("\t", "    ")).replace("\n", "<br/>")
    return text


def _paragraph(x: Line) -> Paragraph:
    return Paragraph(markup(x.text, x.look == "pre"), STYLES[x.look])


def _together(flow: list) -> list:
    """These on one page if they are short. If they are long, they may split, but never just after a heading."""
    tall, need = 0, None
    for x in flow:
        height = x.wrap(WIDTH, HEIGHT)[1] + x.getSpaceBefore() + x.getSpaceAfter()
        if need is None and isinstance(x, (Paragraph, Table)) and getattr(x, "style", None) not in [STYLES[h] for h in HEADINGS]:
            need = tall + min(height, 4 * STYLES["text"].leading)
        tall += height
    return [KeepTogether(flow)] if tall <= HEIGHT / 2 else [CondPageBreak(need or tall), *flow]


def _row(block: list[Line]) -> Table:
    """One measure: its name, its value, and what was found."""
    name, value, *found = map(_paragraph, block)
    return Table([[name, value, found]], colWidths=[34 * mm, 30 * mm, WIDTH - 64 * mm], splitInRow=1, style=[
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEABOVE", (0, 0), (-1, 0), 0.5, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)])


def _story(sections: list[Section]) -> list:
    out = []
    for section in sections:
        title = [Paragraph(markup(section.title), STYLES["box" if section.kind == "first" else "h2"])] if section.title else []
        for n, block in enumerate(section.blocks):
            flow = [_row(block)] if section.kind == "measures" else [_paragraph(x) for x in block if x.text]
            if n == 0:  # a title stays with what it is the title of
                flow = title + flow
            if section.kind == "first":
                flow = [Spacer(0, 6), FrameBG(TINT, -6, -6, True, 1, WARN), *flow, Spacer(0, 4), FrameBG(start=False), Spacer(0, 4)]
            out += _together(flow)
    return out


def _built(sections: list[Section], run_id: str, total: int) -> tuple[bytes, int]:
    def foot(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont(PLAIN, 8)
        canvas.setFillColor(QUIET)
        canvas.drawString(MARGIN, FOOT, run_id)
        canvas.drawRightString(A4[0] - MARGIN, FOOT, f"Page {doc.page} of {total}")
        canvas.restoreState()
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=MARGIN - 6, bottomMargin=MARGIN - 6,  # a frame pads by 6
                            title=f"Agent Choir run {run_id}", author="", subject="", creator="Agent Choir", lang="en", invariant=1)
    doc.build(_story(sections), onFirstPage=foot, onLaterPages=foot)
    return out.getvalue(), doc.page


def draw(sections: list[Section], run_id: str) -> bytes:
    """Drawn twice: the first time only to count the pages."""
    _, total = _built(sections, run_id, 0)
    return _built(sections, run_id, total)[0]


def render_pdf(card, asking=None, stance=None) -> bytes:
    return draw(choose(card, asking, stance), card["facts"]["run_id"])
