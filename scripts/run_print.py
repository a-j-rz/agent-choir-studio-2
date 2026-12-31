"""A finished run on about two pages, for the browser's own print window and its Save as PDF (V2.1).

    render_print(card)  → one HTML document, from choir.scorecard's card. No model call, and nothing is written.

It chooses and draws; it finds nothing. Every line is a value the run report or the Recommendations tab shows too, or
one of the fixed words in LABELS. A run that failed, or a finding about the evidence or in red, is said before the answer.
The passages' own texts are left out. Always in light colours, for paper; a source's address is text, never a link.
"""

from choir.findings import LOOK, _Run, findings
from scripts.run_report import SHORTFALL, SOLO_WORDS, e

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
    "ended": {"complete": "Run complete", "failed": "Run failed", "aborted": "Run aborted"},
    "asked": "Asked as:", "four": "Who answered:", "none": "Nobody was asked.", "answer": "The answer",
    "no_answer": "No Editor answer in this run.", "suggested": "Suggested question:",
    "first": "Before you rely on this", "disagreed": "Where they disagreed", "changed": "Who changed position",
    "stopped": "Why it stopped", "after": "After round", "measures": "The measures", "care": "How to read it:",
    "recommendations": "Recommendations", "nobody": "Nobody had a recommendation.",
    "uncounted": "The run ended before it had any recommendations.", "unread": "What couldn’t be read",
    "no_place": "That place doesn’t exist:", "unopened": "They never opened this passage:",
    "nothing": "Nothing in their books for this.", "editor": "The Editor: this",
    "foot": "Built from the saved run by code, with no model call. Run", "print": "Print or save as PDF",
}

CSS = """
:root{color-scheme:light only}*{box-sizing:border-box}
@page{size:auto;margin:16mm 16mm 18mm;@bottom-left{content:"RUN_ID";font:8pt system-ui,sans-serif;color:#666}
@bottom-right{content:counter(page) " of " counter(pages);font:8pt system-ui,sans-serif;color:#666}}
body{margin:0 auto;max-width:178mm;padding:20px 16px;background:#fff;color:#1d1515;font:10pt/1.36 system-ui,sans-serif;overflow-wrap:anywhere}
h1{font:500 19pt/1.2 Georgia,serif;margin:0 0 6px}h2{font:500 13.5pt/1.25 Georgia,serif;margin:14px 0 4px;break-after:avoid}
h3{font-size:10.5pt;margin:0 0 3px;break-after:avoid}p{margin:0 0 5px;orphans:3;widows:3}
.meta,.small{color:#5d5050;font-size:9pt}.pre{white-space:pre-wrap}
.first{border:1.5pt solid #b23a00;border-radius:6px;padding:8px 12px;margin:10px 0}.first h2{margin:0 0 4px;font-size:12pt}
.keep,.first,tr{break-inside:avoid}.look{margin:0 0 8px;padding-left:10px;border-left:2pt solid #d8b27a}
table{width:100%;border-collapse:collapse;font-size:9pt}td{border-top:.5pt solid #cbbdb9;padding:3px 8px 3px 0;vertical-align:top}
td:nth-child(1){width:29mm;font-weight:600}td:nth-child(2){width:26mm}
.rec{border-top:.5pt solid #cbbdb9;padding-top:7px;margin-top:9px}.pt{margin:5px 0 7px 12px}.q{font-family:Georgia,serif}
.warn{color:#9a3300}footer{margin-top:10px;break-before:avoid;color:#5d5050;font-size:8.5pt}button{font:inherit;padding:8px 14px}
@media print{body{padding:0;max-width:none}button{display:none}}
"""
SCRIPT = ("document.querySelector('button').onclick=function(){print()};"
          "addEventListener('load',function(){setTimeout(function(){print()},150)});")


def s(value, cls: str = "") -> str:
    """One value, or one label, in an element of its own, so that each line can be traced to where it came from."""
    return f'<span{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>{e(value)}</span>'


def p(*values, cls: str = "", between: str = " ") -> str:
    return f'<p{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>' + between.join(s(v) for v in values if v) + "</p>"


def serious(found) -> list[dict]:
    """The report's own cards that are about the evidence, or in red."""
    colours = {r["key"]: (g["key"], r["colour"]) for g in found["groups"] for r in g["rows"]}
    return [c for c in found["top"]["cards"] if colours[c["key"]][0] == "evidence" or colours[c["key"]][1] == "red"]


def head_html(card, found) -> str:
    f, ended = card["facts"], found["top"]["ended"]
    asked = f["original_question"]
    question = f["question"] or asked or "(no question recorded)"
    four = [c["name"] for c in f["cast"]]
    first = [p(ended["text"], ended["why"])] if ended else []
    first += [p(c["text"]) for c in serious(found)]
    return (f'<header><h1>{s(question)}</h1>' + (p(LABELS["asked"], f'"{asked}"', cls="small") if asked and asked != question else "")
            + f'<p class="meta">{s(f["started_at"].replace("T", " ")[:16] + " UTC")} · '
            + s(LABELS["ended"].get(f["status"], f["status"])) + "</p><p class=\"meta\">"
            + (f'{s(LABELS["four"])} ' + " · ".join(map(s, four)) if four else s(LABELS["none"])) + "</p></header>"
            + (f'<section class="first"><h2>{s(LABELS["first"])}</h2>{"".join(first)}</section>' if first else ""))


def answer_html(f) -> str:
    answer, host = f["answer"], f.get("host_answer")
    if answer:
        short = answer["shortfall"] if (answer["shortfall"] or "").strip() else None
        body = f'<p class="pre">{s(answer["answer"])}</p>' + (f"<h3>{s(SHORTFALL)}</h3><p class=\"pre\">{s(short)}</p>" if short else "")
    elif host:
        body = f'<h3>{s(host["label"])}</h3><p class="pre">{s(host["text"])}</p>' + (
            p(LABELS["suggested"], f'"{host["suggested_question"]}"') if host.get("suggested_question") else "")
    else:
        body = p(SOLO_WORDS if f.get("topology") == "solo" else LABELS["no_answer"])
    return f'<section><h2>{s(LABELS["answer"])}</h2>{body}</section>'


def look_html(found) -> str:
    """What the report puts first, each with what it is about: every finding, whole."""
    top, rows = found["top"], {r["key"]: r for g in found["groups"] for r in g["rows"]}
    out = ""
    for c in top["cards"]:
        items = ""
        for i in rows[c["key"]]["items"]:
            if i["mark"] == LOOK:
                said = [x for part in i["parts"] if part["kind"] == "text" for x in part["lines"]]
                items += p(i["title"], *said, i["read"], cls="small", between=" · ")
        out += f'<div class="look"><h3>{s(c["text"])}</h3>{items}</div>'
    out += p(top["ended"]["text"], top["ended"]["why"]) if top["ended"] else ""
    out += "".join(p(x) for x in [top["none"], *top["lines"], top["rest"]] if x)
    return f'<section><h2>{s(top["title"])}</h2>{out}</section>'


def debate_html(run, found) -> str:
    if run.alone or not any((t["round"] or 0) > 1 for t in run.turns):
        return ""
    rows = {r["key"]: r for g in found["groups"] for r in g["rows"]}

    def marked(key):
        out = ""
        for r in (r for t in rows[key]["tables"] for r in t["rows"] if r["mark"]):
            who, did = r["cells"][:2]
            did = [did] if isinstance(did, str) else [did["text"], did["under"]]
            out += p(who, *did, r["note"], cls="small keep")
        return p(rows[key]["finding"]) + out
    last = next((r for r in reversed(run.rounds) if (r["stop"] or {}).get("reason")), None)
    why = STOPPED.get(last["stop"]["reason"], last["stop"]["reason"]) if last else None
    return (f'<section><h2>{s(LABELS["disagreed"])}</h2>{marked("challenges")}</section>'
            f'<section><h2>{s(LABELS["changed"])}</h2>{marked("stop_votes")}</section>'
            + (f'<section class="keep"><h2>{s(LABELS["stopped"])}</h2>{p(LABELS["after"], last["round"], why)}</section>' if last else ""))


def measures_html(found) -> str:
    rows = "".join(f'<tr><td>{s(r["name"])}</td><td>{s(r["value"])}</td><td>{s(r["finding"])}'
                   + (f' {s(LABELS["care"], "small")} {s(r["read"], "small")}' if r["read"] else "") + "</td></tr>"
                   for g in found["groups"] if g["key"] in MEASURES for r in g["rows"])
    return f'<section><h2>{s(LABELS["measures"])}</h2><table>{rows}</table></section>'


def where(note) -> str:
    """A recommendation's place, as the tab gives it."""
    return " · ".join(x["id"] + (f' {x["heading"]}' if x["heading"] else "") + (f': {", ".join(x["pieces"])}' if x["pieces"] else "")
                      for x in note["where"])


def point_html(run, point) -> str:
    checks = point["checks"]
    out = f'<h3>{s(point["name"])}</h3><p class="pre">{s(run.words(point["point"]))}</p>'
    if not checks["place_exists"]:
        out += p(LABELS["no_place"], point["place"], cls="small warn")
    if checks["quote"] in MISQUOTED:
        out += p(f'“{run.words(point["quote"])}”', MISQUOTED[checks["quote"]], cls="small warn")
    for x in checks["passages"]:
        work, at = x["work"] or "", x["locator"] or ""
        source = (at if at.startswith(work) else f"{work}, {at}" if at else work) or x["passage_id"]
        out += (p(LABELS["unopened"], source, cls="small warn") if not x["opened"] else
                p(source, *([f'{LABELS["editor"]} {VERDICT.get(x["verdict"], x["verdict"])}'] if x["verdict"] else []), cls="small", between=" · "))
    return f'<div class="pt keep">{out}{"" if checks["passages"] else p(LABELS["nothing"], cls="small")}</div>'


def document_html(run) -> str:
    document = run.document
    if document is None:
        return ""
    title, notes = f'<h2>{s(LABELS["recommendations"])}</h2>', ""
    for n in document["notes"]:  # the title and a place stay on one page with the first that speaks of it
        first, *more = [point_html(run, x) for x in n["points"]]
        notes += (f'<div class="keep">{title}<div class="rec"><h3>{s(where(n))}</h3>' + "".join(f'<p class="q">{s(f"“{q}”")}</p>' + (p(n["pictured"][q], cls="small") if q in n.get("pictured", ()) else "")
                            for q in n["quotes"])
                  + f'{first}</div></div>{"".join(more)}')
        title = ""
    notes = notes or title + p(LABELS["nobody"] if document["counted"] else LABELS["uncounted"])
    unread = f'<h2>{s(LABELS["unread"])}</h2>' + "".join(p(x, cls="small") for x in document["not_read"]) if document["not_read"] else ""
    return f'<section>{notes}</section><section class="keep">{unread}</section>'


def render_print(card) -> str:
    run, found, run_id = _Run(card), findings(card), e(card["facts"]["run_id"])
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Agent Choir, run {run_id}</title><style>{CSS.replace("RUN_ID", run_id)}</style></head><body>'
            f'<button type="button">{LABELS["print"]}</button>{head_html(card, found)}{answer_html(card["facts"])}{look_html(found)}'
            f'{debate_html(run, found)}{document_html(run)}{measures_html(found)}'
            f'<footer>{s(LABELS["foot"])} {s(card["facts"]["run_id"])}</footer><script>{SCRIPT}</script></body></html>\n')
