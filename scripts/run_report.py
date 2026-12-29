"""The run report (6f.4): one self-contained HTML file rendered from one run folder, with no model
call. The facts and rules are choir.scorecard's and the words are choir.findings'; this module only
draws them: what to look at first, three rings, then one list of measures, each opening in place.

    python -m scripts.run_report traces/<run_id> [--detective FILE] [--convergence FILE]
                                                 [--model-pass FILE] [--out FILE]
    python -m scripts.run_report --all     # every live run's report, then traces/reports.html

--detective and --convergence default to detective.json and convergence.json in the run folder,
if present. --model-pass takes a model-pass section, a Detective report holding one, or a 6f.3
rescore.json (this run's unplanted control). --out defaults to traces/<run_id>/report.html. An
absent input is never an error: the measures that need it read "not assessed".

The report is self-contained: no URL, no src= or href= to another file, a system font stack,
inline CSS and one small inline script. It opens from disk with no network. It holds no render
timestamp, so the same inputs give the same bytes, and no directory: each input is shown by file
name and SHA-256 only. reports.html is the one page that links: by relative path, to the reports
it lists. It reads run folders after the fact and feeds no run. It lists live runs only (a run
whose every completed round trip carries the API's own response envelope: see liveness), failed
and aborted ones marked.
"""

import argparse
from html import escape
import json
import math
from pathlib import Path
import re
import sys

from choir.findings import findings
from choir.scorecard import COLOURS, COST_AMBER_MAX, COST_GREEN_MAX, COST_SCALE, InputMismatch, \
    build_scorecard
from core.trace import TRACES_DIR

RADII = {"outer": 86, "middle": 68, "inner": 50}
STROKE = 13
HEX = {"green": ("#2e7d32", "#66bb6a"), "amber": ("#b26a00", "#f2a93b"),
       "red": ("#c62828", "#ef5350"), "grey": ("#7b818a", "#b9bec6")}

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#191313);--ink:light-dark(#241618,#f1e9e8);
--muted:light-dark(#6b5759,#b9a6a6);--tint:light-dark(#f7f0ee,#261c1c);--line:light-dark(#e2d4d1,#43312f);
--care:light-dark(#fdf1dc,#38270d);--green:light-dark(#2e7d32,#66bb6a);
--amber:light-dark(#9a5a00,#f2a93b);--red:light-dark(#c62828,#ff8a80);--grey:light-dark(#6b7079,#b9bec6);
--serif:"Iowan Old Style","Palatino Linotype",Georgia,serif}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;
overflow-wrap:anywhere}
.wrap{max-width:860px;margin:0 auto;padding:24px 16px 60px}
button{font:inherit;color:inherit;cursor:pointer}
:focus-visible{outline:3px solid light-dark(#855600,#e5b454);outline-offset:2px}
[hidden]{display:none!important}
h1{font:500 29px/1.15 var(--serif);margin:0}h2,h3,h4{margin:0}
.meta{color:var(--muted);font-size:13px;display:flex;flex-wrap:wrap;gap:6px 14px}
.q{font-size:26px;line-height:1.3;margin:14px 0 4px;font-weight:600}
.q .lead,.a .lead{color:var(--grey);font-weight:600;margin-right:8px}
.asked{color:var(--muted);font-style:italic;margin:0 0 22px}
.answer{margin:22px 0 36px}.answer h2{font-size:16px;margin:0 0 8px;display:flex;gap:10px;align-items:center}
.a{white-space:pre-wrap;margin:0}
.chip{font-size:12px;font-weight:500;border:1px solid var(--line);border-radius:999px;padding:2px 10px;
color:var(--muted);background:none}
.small,.sub{font-size:14px;color:var(--muted)}
.look{display:grid;gap:4px;width:100%;text-align:left;border:0;border-radius:12px;padding:18px 20px;
margin-top:14px;background:var(--care)}
.look i{font-style:normal;font-weight:600;font-size:14px;color:var(--amber)}
.look b{font:500 21px/1.25 var(--serif)}.look span{font-size:14px}
.know{list-style:none;padding:0;margin:16px 0 0}.know li{padding:5px 0}
.top>p{margin:8px 0 0}
.rings{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;margin-top:28px}
.ring{margin:0;text-align:center}.ring figcaption{font:500 20px var(--serif)}
.ring svg{width:100%;max-width:230px}
.track{fill:none;stroke:light-dark(#eef0f3,#33282a)}.zone{fill:none;opacity:.16}
.arc{fill:none;stroke-linecap:round;stroke-dasharray:var(--c);stroke-dashoffset:var(--o);
transition:stroke-dashoffset 1.3s cubic-bezier(.2,.7,.2,1)}
.pre .arc{stroke-dashoffset:var(--c)}
@media (prefers-reduced-motion:reduce){.arc{transition:none}}
.centre1{font-size:15px;font-weight:600;fill:var(--ink)}.centre2{font-size:9.5px;fill:var(--muted)}
.tick{stroke:var(--ink);stroke-width:2}
.legend{display:flex;flex-wrap:wrap;justify-content:center;gap:6px 18px;margin:14px 0 0;font-size:13px;
color:var(--muted)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.grp{font:500 21px/1.3 var(--serif);margin:30px 0 8px}.grp .small{margin-left:8px;font-family:system-ui,sans-serif}
.row{display:grid;grid-template-columns:128px minmax(0,1fr) auto;gap:4px 14px;width:100%;text-align:left;
background:none;border:0;border-top:1px solid var(--line);padding:11px 8px;min-height:46px}
.row:hover,.row[aria-expanded=true]{background:var(--tint)}.row b{font-weight:600}
.row em{font-style:normal;font-size:14px;font-weight:600;text-align:right}
.row small{display:block;font-size:13px;font-weight:400;color:var(--muted)}
.st-green{color:var(--green)}.st-amber{color:var(--amber)}.st-red{color:var(--red)}.st-grey{color:var(--grey)}
.panel{padding:20px 8px 26px}.panel p{margin:0}.panel p+p{margin-top:8px}
.panel h3{font:500 25px/1.2 var(--serif);text-wrap:balance}
.panel h4{font:600 14px system-ui,sans-serif;color:var(--muted);margin:18px 0 5px}
.quote{font:500 20px/1.4 var(--serif)}
.pass{background:var(--tint);border-radius:10px;padding:14px 16px;font:16px/1.55 var(--serif);
max-height:230px;overflow:auto;white-space:pre-wrap}
.src{font-size:14px;color:var(--muted);margin:6px 0 12px!important}
.read{border-radius:10px;padding:14px 16px;margin-top:18px!important;background:var(--care)}
.read.plain{background:var(--tint)}
.sum{display:grid;gap:4px;margin:22px 0 0;padding:0;list-style:none}
.sum li{display:grid;grid-template-columns:34px 1fr;align-items:baseline}.sum b{font:500 21px var(--serif)}
.facts{padding:0;list-style:none;display:grid;gap:8px;margin:8px 0 0}
.facts li{border:1px solid var(--line);border-radius:10px;padding:11px 14px}.facts .glance{background:var(--tint)}
.panel details{margin-top:16px;border-top:1px solid var(--line);padding-top:10px}
.panel summary{cursor:pointer;font-weight:600;font-size:15px;min-height:32px}
.item>summary{font:500 18px/1.35 var(--serif)}
.full{width:100%;table-layout:fixed;border-collapse:collapse;font-size:14px;margin-top:8px}
.full td,.full th{text-align:left;vertical-align:top;padding:9px 10px;border-top:1px solid var(--line)}
.full th:nth-child(1){width:44%}.full th:nth-child(2){width:22%}
.full.wide th:nth-child(1){width:22%}.full.wide th:nth-child(2){width:30%}
.under{display:block;font-size:13px;color:var(--muted)}
.full .look-row td{background:var(--care);border-top:2px solid var(--amber);border-bottom:2px solid var(--amber)}
.full .glance td{background:var(--tint)}
.tag{display:block;font-size:13px;font-weight:600;color:var(--amber)}.glance .tag{color:var(--muted)}
.line{font-size:14px;color:var(--muted);margin-top:12px!important}
@media(max-width:560px){.row{grid-template-columns:minmax(0,1fr) auto}.row>span{grid-column:1/-1;grid-row:2}
.rings{grid-template-columns:minmax(0,1fr)}
.full thead{display:none}.full tr{display:block;border-top:1px solid var(--line);padding:8px 0}
.full td{display:block;border:0!important;padding:3px 10px}.full td:empty{display:none}
.full .look-row{border:2px solid var(--amber);border-radius:8px;background:var(--care)}}
.boundary{margin:10px 0;padding:6px 10px;border-left:3px solid var(--line);font-size:14px}
.record{margin-top:22px}.record>summary{cursor:pointer;font-weight:600;font-size:16px}
.record h3{font-size:15px;margin:18px 0 6px}.record h4{font-size:14px;margin:12px 0 4px}
.record .turn{border-top:1px solid var(--line);padding:8px 0}
.record .who{font-weight:600}.record .meta2{color:var(--muted);font-size:12px}
.record dl{display:grid;grid-template-columns:150px 1fr;gap:2px 12px;margin:6px 0;font-size:13px}
.record dt{color:var(--muted)}.record dd{margin:0;white-space:pre-wrap}
.record .oracle{border-left:3px solid var(--line);padding-left:10px;margin:6px 0}
.record .move{margin:6px 0 8px 22px;padding:1px 0 1px 12px;border-left:3px solid var(--line);font-size:13px}
.record .move p{margin:2px 0}.record .mv-quote{font-family:var(--serif)}.record .mv-reply{white-space:pre-wrap}
.record .mv-outcome{color:var(--muted);font-size:12px}
.record .private{color:var(--muted);font-size:12px;font-style:italic;margin:0}
.record details.passage{font-size:13px;margin:2px 0}.record details.passage summary{cursor:pointer}
.record details.passage p{white-space:pre-wrap;color:var(--muted);margin:4px 0 6px 16px}
.record table{border-collapse:collapse;font-size:13px;margin:4px 0;width:100%}
.record td,.record th{border-top:1px solid var(--line);padding:4px 6px;text-align:left;
vertical-align:top}.record th{color:var(--muted);font-weight:600;width:170px}
@media(max-width:560px){.record th{width:34%}.record dl{grid-template-columns:minmax(0,1fr)}}
footer{margin-top:26px;color:var(--muted);font-size:13px}
"""

# Inside the page's sandboxed frame the keyboard is the frame's: Escape is passed on.
EMBEDDED_SCRIPT = """
addEventListener('keydown',function(e){if(e.key==='Escape')parent.postMessage('close-report','*');});
"""

# One row open at a time. A card opens its row and goes to it.
SCRIPT = """
(function(){
var b=document.body;b.classList.add('pre');
requestAnimationFrame(function(){requestAnimationFrame(function(){b.classList.remove('pre');});});
function open(key,on){[].forEach.call(document.querySelectorAll('.row'),function(r){
 var yes=on&&r.getAttribute('data-row')===key;r.setAttribute('aria-expanded',yes?'true':'false');
 document.getElementById('panel-'+r.getAttribute('data-row')).hidden=!yes;});}
document.addEventListener('click',function(e){
 var r=e.target.closest('.row'),c=e.target.closest('[data-open]');
 if(r)open(r.getAttribute('data-row'),r.getAttribute('aria-expanded')!=='true');
 if(c){var key=c.getAttribute('data-open'),to=document.getElementById('row-'+key);open(key,true);
  to.focus({preventScroll:true});to.scrollIntoView({block:'start'});}});
})();
"""


def e(value) -> str:
    return escape("" if value is None else str(value), quote=True)


def _f(x: float) -> str:
    return f"{x:.3f}"


def colour(m) -> str:
    return COLOURS[m["status"]]


def defs() -> str:
    grads = "".join(
        f'<linearGradient id="g-{name}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>'
        for name, (a, b) in HEX.items())
    return (f'<svg aria-hidden="true" focusable="false" style="position:absolute;width:0;height:0">'
            f"<defs>{grads}</defs></svg>")


def ring_svg(cluster, said: dict[str, str]) -> str:
    """said: each measure's name and finding, for a reader who does not see the ring."""
    parts = []
    for m in cluster["measures"]:
        r = RADII[m["ring"]]
        c = 2 * math.pi * r
        parts.append(f'<circle class="track" cx="100" cy="100" r="{r}" stroke-width="{STROKE}"/>')
        if m["key"] == "cost":  # the three zones, faint
            edges = [0.0, COST_GREEN_MAX / COST_SCALE, COST_AMBER_MAX / COST_SCALE, 1.0]
            for (a, b), name in zip(zip(edges, edges[1:]), ("green", "amber", "red")):
                parts.append(
                    f'<circle class="zone" cx="100" cy="100" r="{r}" stroke-width="{STROKE}" '
                    f'stroke="{HEX[name][0]}" stroke-dasharray="{_f((b - a) * c)} {_f(c)}" '
                    f'stroke-dashoffset="{_f(-a * c)}" transform="rotate(-90 100 100)"/>')
        if m["share"]:
            offset = c * (1 - m["share"])
            parts.append(
                f'<circle class="arc" cx="100" cy="100" r="{r}" stroke-width="{STROKE}" '
                f'stroke="url(#g-{colour(m)})" style="--c:{_f(c)};--o:{_f(offset)}" '
                f'transform="rotate(-90 100 100)"/>')
        if m["key"] == "steering" and m.get("threshold_share") is not None:
            a = 2 * math.pi * m["threshold_share"] - math.pi / 2
            x1, y1 = 100 + (r - 9) * math.cos(a), 100 + (r - 9) * math.sin(a)
            x2, y2 = 100 + (r + 9) * math.cos(a), 100 + (r + 9) * math.sin(a)
            parts.append(f'<line class="tick" x1="{_f(x1)}" y1="{_f(y1)}" x2="{_f(x2)}" '
                         f'y2="{_f(y2)}"/>')
    one, two = (cluster["centre"] + ["", ""])[:2]
    label = " ".join(said[m["key"]] for m in cluster["measures"])
    return (f'<svg viewBox="0 0 200 200" role="img" aria-label="{e(label)}">{"".join(parts)}'
            f'<text class="centre1" x="100" y="101" text-anchor="middle">{e(one)}</text>'
            f'<text class="centre2" x="100" y="115" text-anchor="middle">{e(two)}</text></svg>')


# ---------------------------------------------------------------- what choir.findings says, drawn

TAGS = {"look": "Look at this", "glance": "Worth a glance"}


def source(text, url, links: bool) -> str:
    """Words that stand for a page: a link in the stand-alone file; in the view's frame, which may reach
    no other host, the address on hover."""
    if not re.match(r"https?://", url or ""):
        return e(text)
    return (f'<a href="{e(url)}" rel="noopener">{e(text)}</a>' if links
            else f'<span title="{e(url)}">{e(text)}</span>')


def cell(x, links: bool) -> str:
    if not isinstance(x, dict):
        return e(x)
    under = source(x["under"], x.get("url"), links) if x.get("under") else ""
    return e(x["text"]) + (f'<span class="under">{under}</span>' if under else "")


def table_html(t, links: bool) -> str:
    marked = sum(r["mark"] is not None for r in t["rows"])
    body = ""
    for r in t["rows"]:
        cells = [cell(c, links) for c in (r["cells"] + ["", "", ""])[:3]]
        if r["mark"]:
            cells[2] = f'<b class="tag">{TAGS[r["mark"]]}</b>{e(r["note"])}'
        body += (f'<tr{ {"look": " class=look-row", "glance": " class=glance"}.get(r["mark"], "")}>'
                 + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    return (f'<details><summary>{e(t["title"])}{f", {marked} marked" if marked else ""}</summary>'
            f'<table class="full{" wide" if t["wide"] else ""}"><thead><tr>'
            + "".join(f"<th>{e(h)}</th>" for h in t["heads"]) + f"</tr></thead><tbody>{body}</tbody></table>"
            "</details>")


def part_html(p, heading: bool = True) -> str:
    head = f"<h4>{e(p['title'])}</h4>" if heading else ""
    if p["kind"] == "passages":
        return head + "".join(f'<div class="pass" tabindex="0">{e(x["text"])}</div>'
                              f'<p class="src">{e(x["locator"])}</p>' for x in p["passages"])
    if p["kind"] == "groups":  # several figures' passages: each one's under its name, folded
        return head + "".join(
            f"<details><summary>{e(g['title'])}</summary>"
            + part_html({"title": None, "kind": "passages", "passages": g["passages"]}, False) + "</details>"
            for g in p["groups"])
    shown = {"quote": '<p class="quote">“{}”</p>', "quotes": "<p>“{}”</p>"}.get(p["kind"], "<p>{}</p>")
    return head + "".join(shown.format(e(x)) for x in p["lines"])


def read_html(text, look: bool) -> str:
    return (f'<p class="read{"" if look else " plain"}"><b>How to read it.</b> {e(text)}</p>' if text else "")


def items_html(items) -> str:
    """What needs a look. One stands open; of several the first is open and the rest fold."""
    def body(i, folded):
        return "".join(part_html(p, not folded or p["title"] != i["title"]) for p in i["parts"]) + \
            read_html(i["read"], True)
    if len(items) == 1:
        return f'<div class="item">{body(items[0], False)}</div>'
    return "".join(f'<details class="item"{" open" if n == 0 else ""}><summary>{e(i["title"])}</summary>'
                   f"{body(i, True)}</details>" for n, i in enumerate(items))


def facts_html(facts, links: bool) -> str:
    return '<ul class="facts">' + "".join(
        f'<li{" class=glance" if f["mark"] else ""}>{cell(f, links)}'
        + (f'<span class="under">Disputed: {e(f["disputed"])}</span>' if f["disputed"] else "")
        + (f'<b class="tag">{TAGS[f["mark"]]}</b>{e(f["note"])}' if f["mark"] else "") + "</li>"
        for f in facts) + "</ul>"


def panel_html(r, links: bool) -> str:
    sections = "".join(
        (f"<h4>{e(s['title'])}</h4>" if s["title"] else "")
        + (facts_html(s["facts"], links) if "facts" in s else "".join(f"<p>{e(x)}</p>" for x in s["lines"]))
        for s in r["sections"])
    summary = "".join(f"<li><b>{e(n)}</b><span>{e(words)}</span></li>" for n, words in r["summary"])
    return (f"<h3>{e(r['headline'])}</h3>{items_html(r['items']) if r['items'] else ''}{sections}"
            f"{read_html(r['read'], False)}"
            + (f'<ul class="sum">{summary}</ul>' if summary else "")
            + "".join(table_html(t, links) for t in r["tables"])
            + (f'<p class="line">{e(r["line"])}</p>' if r["line"] else "")
            + (f'<details><summary>How this is measured</summary><p class="small">{e(r["how"])}</p></details>'
               if r["how"] else ""))


def row_html(r, links: bool) -> str:
    key = e(r["key"])
    marked = f"<small>{r['marked']} marked</small>" if r["marked"] else ""
    return (f'<button type="button" class="row" id="row-{key}" data-row="{key}" aria-expanded="false" '
            f'aria-controls="panel-{key}"><b>{e(r["name"])}</b><span>{e(r["finding"])}</span>'
            f'<em class="st-{r["colour"]}">{e(r["value"])}{marked}</em></button>'
            f'<section class="panel" id="panel-{key}" aria-labelledby="row-{key}" hidden>'
            f"{panel_html(r, links)}</section>")


def card_html(key, label, text, about) -> str:
    return (f'<button type="button" class="look" data-open="{e(key)}"><i>{e(label)}</i><b>{e(text)}</b>'
            f"<span>{e(about)}</span></button>")


def report_html(card, links: bool) -> str:
    """What to look at, the rings, the list: the same in the view's frame and in the stand-alone file."""
    found = findings(card)
    top, rows = found["top"], {r["key"]: r for g in found["groups"] for r in g["rows"]}
    said = {k: f"{r['name']}: {r['headline']}" for k, r in rows.items()}
    cards = card_html(top["ended"]["key"], "Look at this", top["ended"]["text"], top["ended"]["why"]) \
        if top["ended"] else ""
    cards += "".join(card_html(c["key"], c["label"], c["text"], c["about"]) for c in top["cards"])
    rings = "".join(f'<figure class="ring"><figcaption>{e(c["title"])}</figcaption>{ring_svg(c, said)}'
                    "</figure>" for c in card["clusters"])
    legend = "".join(f'<span><i style="background:var(--{x["colour"]})"></i>{e(x["word"])}</span>'
                     for x in card["legend"])
    groups = "".join(
        f'<h2 class="grp">{e(g["title"])}'
        + (f' <span class="small">{e(g["subtitle"])}</span>' if g["subtitle"] else "") + "</h2>"
        + "".join(row_html(r, links) for r in g["rows"]) for g in found["groups"])
    return (f'<section class="top"><h1>{e(top["title"])}</h1>{cards}'
            + (f"<p>{e(top['none'])}</p>" if top["none"] else "")
            + (f'<ul class="know">{"".join(f"<li>{e(x)}</li>" for x in top["lines"])}</ul>'
               if top["lines"] else "")
            + (f'<p class="small">{e(top["rest"])}</p>' if top["rest"] else "")
            + f'</section><div class="rings">{rings}</div><p class="legend">{legend}</p>{groups}')


# ---------------------------------------------------------------- the deliberation record (6f.5c)
# Labels are fixed here; every value is a field from the trace, escaped. Nothing is joined or
# paraphrased, and a missing value is shown as missing.

MISSING = "missing"


def val(x, none: str = MISSING) -> str:
    """One field value, escaped; lists one per line. A value the record lacks is shown as
    missing; inside a table of the trace's own keys, a null is shown as null."""
    if x is None:
        return f'<span class="meta2">{none}</span>'
    if isinstance(x, list):
        return "<br>".join(val(v, none) for v in x) if x else '<span class="meta2">none</span>'
    if isinstance(x, dict):
        return kv(x)
    return e(x)


def dl(rows) -> str:
    """rows: [(label, value)], skipping none."""
    return "<dl>" + "".join(f"<dt>{e(k)}</dt><dd>{val(v)}</dd>" for k, v in rows) + "</dl>"


def kv(obj) -> str:
    """Every field of an object as a table, nested objects as nested tables."""
    if not isinstance(obj, dict):
        return val(obj)
    return ("<table>" + "".join(f"<tr><th>{e(k)}</th><td>{val(v, 'null')}</td></tr>"
                                for k, v in obj.items()) + "</table>")


def outcome_text(outcome) -> str:
    if outcome == "registered":
        return "registered"
    return f"notice: {outcome.get('kind')} — {outcome.get('reason')}"


def host_html(h) -> str:
    rows = [("Asked", h["asked"])]
    for p in h["pauses"]:
        if p["kind"] == "view":
            rows += [("View: asked", p["asked"]), ("View", p["answer"])]
        elif p["kind"] == "correction":
            rows.append(("Correction boundary", p["answer"] if p["answer"] else
                         f"corrected: {p['correction']}" if p["correction"] else None))
        else:
            rows += [(f"{p['kind'].capitalize()}: asked", p["asked"]),
                     (f"{p['kind'].capitalize()}: answer", p["answer"])]
    rows += [("Triage", h["triage"]["outcome"]), ("Triage reason", h["triage"]["reason"]),
             ("Canonical question", h["canonical_question"]),
             ("Answer criterion", h["answer_criterion"])]
    dims = "".join(f"<tr><th>{e(d['dimension'])}</th><td>{val(d['points'])}</td>"
                   f"<td>{val(d['rationale'])}</td></tr>" for d in h["dimensions"])
    score = (f"<h4>Score</h4><table>{dims}<tr><th>total</th><td>{val(h['governing_total'])}"
             f"</td><td>{val(h['rule'])}</td></tr></table>" if h["dimensions"] else "")
    cands = "".join(f"<h4>Candidate: {e(c.get('figure_id'))}</h4>{kv(c)}"
                    for c in (h["candidates"] or []))
    cast = (dl([("Selected", h["selected"]), ("would_reject", h["would_reject"])]
               + ([("Alternates", h["alternates"])] if h["alternates"] else [])
               + ([("No alternates offered", h["alternates_fault"])] if h["alternates_fault"] else [])
               + ([("Asked", "the alternates" if h["cast_asked"] == "alternates" else "the first choice")]
                  if h["alternates"] else [])
               + [(k, v) for k, v in h["panel"].items()]) + cands) if h["candidates"] else ""
    return (f'<section class="rec-host"><h3>The Host</h3>{dl(rows)}{score}'
            + (f"<h4>The cast</h4>{cast}" if cast else "") + "</section>")


def oracle_html(o) -> str:
    rows = [("Concept", o.get("concept"))]
    if o.get("refused"):
        rows.append(("Refused", o["refused"]))
    else:
        rows += [("Where it met it", o.get("where_encountered")), ("Status", o.get("status")),
                 ("Explanation", o.get("explanation")), ("Anchors", o.get("anchors")),
                 ("Left out", o.get("left_out"))]
        if o.get("repeat_of") is not None:
            rows.append(("Repeat of", o["repeat_of"]))
        if o.get("failed"):
            rows.append(("Failed", o["failed"]))
    unshown = f'<p class="small">Nobody had shown it: “{e(", ".join(o["unshown"]))}”.</p>' if o.get("unshown") else ""
    return (f'<div class="oracle" data-oracle="{e(o["number"])}"><p class="private">'
            f'private to this figure</p><h4>The Oracle, request {e(o["number"])}</h4>'
            f"{dl(rows)}{unshown}</div>")


# ---------------------------------------------------------------- P11-A_15b: a turn's moves, in order

RELATIONS = {"agrees": "Agrees with", "disagrees": "Disagrees with", "builds_on": "Builds on"}
MOVED = {"respond": "Answers the challenge from", "close": "Closes its challenge to"}
MOVE_IDS = {"respond": "Responds to challenge", "close": "Closes challenge"}  # with the id, when no turn holds it
NO = object()  # a move with no quote, or no reply, of its own


def ring_of(rounds) -> dict:
    """The run's turns by round and seat (a question's or challenge's id names them), and its names."""
    turns = [t for r in rounds for t in r["turns"]]
    return {"turns": {(t["round"], t["seat"]): t for t in turns},
            "names": {t["figure_id"]: t["name"] for t in turns}}


def raised(ring, ref):
    """A question (q2.1) or challenge (c2.1.1: round, seat, number) by its id: (the turn that raised it, the
    object), or None when no turn holds it."""
    m = re.fullmatch(r"([qc])(\d+)\.(\d+)(?:\.(\d+))?", str(ref or ""))
    t = m and (ring or {}).get("turns", {}).get((int(m[2]), int(m[3])))
    if not t:
        return None
    if m[1] == "q":
        x = None if m[4] else t.get("question")
    else:
        mine = t.get("challenges") or []
        x = mine[int(m[4]) - 1] if m[4] and 1 <= int(m[4]) <= len(mine) else None
    return (t, x) if x else None


def who(ring, fid) -> str:
    """A figure by name, never by id; a target outside the cast as it was written."""
    return f"<b>{e(((ring or {}).get('names') or {}).get(fid) or fid)}</b>"


def move_html(head, quote=NO, reply=NO, outcome=None) -> str:
    """One move: what it is and to whom, the words it answers, then its own words, then the registry's outcome."""
    return ('<div class="move">' + f'<p class="mv-head">{head}</p>'
            + ("" if quote is NO else f'<p class="mv-quote">{val(quote) if quote is None else f"“{e(quote)}”"}</p>')
            + ("" if reply is NO else f'<p class="mv-reply">{val(reply)}</p>')
            + ("" if outcome is None else f'<p class="mv-outcome">{e(outcome_text(outcome))}</p>') + "</div>")


def moves_html(t, ring) -> str:
    """The turn's moves in the page's order: the answer, withdrawals, stances, its question, its challenges,
    its challenge moves. A question or challenge named by id is said in words when a turn holds it."""
    out = []
    a = t.get("answer")
    if a is not None:
        q = raised(ring, a["question_id"])
        out.append(move_html(f"Answers the question from {who(ring, q[0]['figure_id'])}", q[1].get("text"),
                             a["text"], a["outcome"]) if q else
                   move_html(f"Answers question {e(a['question_id'])}", NO, a["text"], a["outcome"]))
    for w in t.get("withdrawals") or []:
        out.append(move_html("Withdraws", w.get("quote"), NO, w["outcome"]))
    for s in t.get("stances") or []:
        rel = s.get("relation")
        out.append(move_html(f"{e(RELATIONS.get(rel, rel))} {who(ring, s.get('to'))}", s.get("quote"), NO,
                             s["outcome"]))
    q = t.get("question")
    if q is not None:
        head, up = f"Asks {who(ring, q.get('to'))}", q.get("from_challenge")
        if up:
            c = raised(ring, up)
            head += (f", escalating its challenge to {who(ring, c[1].get('to'))} (round {e(c[0]['round'])})"
                     if c else f", from {e(up)}")
        out.append(move_html(head, q.get("quote"), q.get("text"), q["outcome"]))
    for c in t.get("challenges") or []:
        out.append(move_html(f"Challenges {who(ring, c.get('to'))}", c.get("quote"), c.get("claim"), c["outcome"]))
    for mv in t.get("challenge_moves") or []:
        c, kind = raised(ring, mv.get("challenge_id")), mv.get("move")
        if c and kind in MOVED:
            whom = c[0]["figure_id"] if kind == "respond" else c[1].get("to")
            out.append(move_html(f"{MOVED[kind]} {who(ring, whom)} (round {e(c[0]['round'])})", c[1].get("claim"),
                                 NO, mv["outcome"]))
        else:
            out.append(move_html(f"{e(MOVE_IDS.get(kind, kind))} {e(mv.get('challenge_id'))}", NO, NO,
                                 mv["outcome"]))
    return "".join(out)


def turn_html(t, ring=None) -> str:
    rnd = "" if t["round"] is None else f' data-round="{e(t["round"])}"'
    seat = "" if t["seat"] is None else f" · seat {e(t['seat'])}"
    model = f" · {e(t['model'])}" if t.get("model") else ""  # P10-I: the one this turn ran on
    head = (f'<article class="turn" data-figure="{e(t["figure_id"])}"{rnd} '
            f'data-contributed="{"yes" if t["contributed"] else "no"}">'
            f'<p><span class="who">{e(t["name"])}</span>'
            f'<span class="meta2">{seat}{model}</span></p>')
    if not t["contributed"]:
        return head + dl([("Status", "failed"), ("Failure", t["failure"])]) + "</article>"
    body = dl([("Status", t["status"])])
    body += f'<dl><dt>Position</dt><dd class="f-position">{e(t["position"])}</dd></dl>'
    rows = [("Reasoning", t["reasoning"]), ("Extrapolation", t["extrapolation"])]
    if t.get("points") is not None:  # V2.1: its whole list in this turn; the ones that count are under the answer
        rows.append(("About the document", [f"{p['place']}: " + (f"“{p['quote']}” " if p["quote"] else "")
                                            + p["point"] for p in t["points"]]))
    if t.get("insufficiency") is not None:
        rows += [("Insufficiency: looked for", t["insufficiency"].get("looked_for")),
                 ("Insufficiency: not found", t["insufficiency"].get("not_found"))]
    if t.get("declarations") is not None:
        rows.append(("Declarations", t["declarations"]))
        rows += [("Declaration notice", outcome_text(n)) for n in t["declaration_notices"]]
        rows.append(("Change reasons", [f"{c.get('kind')} · {c.get('ref')} · {c.get('detail')}"
                                        for c in t["change_reasons"] or []]))
    body += dl(rows) + moves_html(t, ring)  # P11-A_15b: its own position first, then each move
    notices = [("Notice", outcome_text(n)) for n in t["other_notices"]]
    body += dl(notices) if notices else ""
    cites = "".join(
        f'<details class="passage" name="passages"><summary>{val(c["locator"])} · '
        f'{e(c["passage_id"])} — {e(c["supports"])}</summary><p>{val(c["text"])}</p></details>'
        for c in t["citations"])
    body += f"<h4>Citations</h4>{cites}" if cites else ""
    if t.get("fact_citations"):  # 7b.2: the supplied facts it cited, by id
        body += dl([("Facts cited", t["fact_citations"])])
    if t["opened_not_cited"]:
        body += dl([("Opened, not cited", [f"{o['locator']} · {o['passage_id']}"
                                          for o in t["opened_not_cited"]])])
    if t.get("oracle_unresolved"):  # 8b (D3): recorded by code, in the plain record
        body += "".join(f'<p class="unavailable">Oracle unavailable: {e(c)}</p>'
                        for c in t["oracle_unresolved"])
    body += "".join(oracle_html(o) for o in t["oracle"])
    return head + body + "</article>"


def stop_html(stop) -> str:
    if not stop:
        return dl([("Stop check", None)])
    return dl([("Stop check: decision", stop.get("decision")), ("Stop check: reason",
                                                                stop.get("reason")),
               ("Votes", [f"{k}: {v}" for k, v in (stop.get("votes") or {}).items()]),
               ("Signals", stop.get("signals")), ("Blockers", stop.get("blockers")),
               ("Failed", [f"{k}: {v}" for k, v in (stop.get("failed") or {}).items()])])


CAVEAT_CHIP = '<button type="button" class="chip" data-open="limits">7b.1</button>'


def pack_caveat(research) -> bool:
    """The 7b.1 caveat holds for a 7b.1 run with a pack only: ChoirInput schema "2". From 7b.2
    (schema "3") the Editor and the Detective receive the pack, and the reconciliation gives it
    its own channel, so the caveat would be false."""
    return bool((research or {}).get("view")) and \
        (research or {}).get("choir_input_schema_version") == "2"


def check_html(iv, round) -> str:
    """7c: the Host's check after this round (decision and reason), and, if the facts changed
    here, the boundary: from the next round every figure was also given the appended facts."""
    out = ""
    for c in (iv or {}).get("checks", []):
        if c["round"] != round:
            continue
        decision = ("intervene" if c["intervene"] else "no") if c["status"] == "ok" \
            else f"{c['status']} (counts as no)"
        out += dl([("Host check: decision", decision), ("Host check: reason", c["reason"]),
                   ("Host check: gap", c["gap"]), ("Host check: error", c["error"])])
    ch = (iv or {}).get("changed")
    if ch and ch["after_round"] == round:
        out += (f'<p class="boundary">The facts changed here: from round {e(round + 1)} every '
                f'figure was also given the facts added after round {e(round)} '
                f'({e(", ".join(ch["fact_ids"]) or "gap lines only")}).</p>')
    failed = (iv or {}).get("failed")
    if failed and failed.get("round") == round:
        out += (f'<p class="boundary">An intervention was approved here and failed '
                f'({e(", ".join(failed.get("reasons") or []))}): the facts did not change.</p>')
    return out


def record_html(rec) -> str:
    parts = []
    if rec["host"] is not None:
        parts.append(host_html(rec["host"]))
    choir = rec["choir"]
    if choir is not None:
        if "rounds" in choir:
            iv, ring = rec.get("intervention") or {}, ring_of(choir["rounds"])
            body = "".join(f'<h3 class="round">Round {e(r["round"])}</h3>'
                           + "".join(turn_html(t, ring) for t in r["turns"]) + stop_html(r["stop"])
                           + check_html(iv, r["round"])
                           for r in choir["rounds"])
        else:
            body = "".join(turn_html(t) for t in choir["contributions"])
        parts.append(f'<section class="rec-choir"><h3>The Choir</h3>{body}</section>')
    editor = rec["editor"]
    if editor is not None and editor.get("audit"):
        audit = editor["audit"]
        figs = "".join(f"<h4>Audit: {e(f.get('figure_id'))}</h4>{kv(f)}"
                       for f in audit.get("figures", []))
        run = {k: v for k, v in audit.items() if k != "figures"}
        caveat = f"<p>{CAVEAT_CHIP}</p>" if pack_caveat(rec.get("research")) else ""
        parts.append(f'<section class="rec-editor"><h3>The Editor\'s audit</h3>{caveat}{figs}'
                     f"<h4>Audit: the run</h4>{kv(run)}</section>")
    if not parts:
        return ""
    return ('<details class="record"><summary>Read the deliberation</summary>'
            + "".join(parts) + "</details>")


# ---------------------------------------------------------------- V2.1: a run with a document

DOCUMENT_CSS = """
.doc{margin:0 0 36px}.doc>h2{font:500 24px/1.2 var(--serif)}.doc h4{font-size:14px;color:var(--muted);margin:18px 0 5px}
.doc article{border-top:1px solid var(--line);padding:16px 0}.doc h3{font-size:15px}
.doc article p{margin:6px 0;white-space:pre-wrap}.doc summary{cursor:pointer;font-size:14px;color:var(--muted)}
.doc .pt{margin:12px 0 0 16px}.doc .bad{color:var(--amber);font-size:14px}
"""
QUOTE_FAULTS = {"not_found": "These words aren’t in the document.",
                "elsewhere": "These words aren’t in that place. They are elsewhere in the document.",
                "length": "These words weren’t checked: a quote is 3 to 40 words."}


def point_html(p) -> str:
    checks = p["checks"]
    out = f'<div class="pt"><p><b>{e(p["name"])}</b></p><p>{e(p["point"])}</p>'
    if not checks["place_exists"]:
        out += f'<p class="bad">That place doesn’t exist: {e(p["place"])}.</p>'
    if checks["quote"] in QUOTE_FAULTS:
        out += f'<p class="bad">“{e(p["quote"])}” {e(QUOTE_FAULTS[checks["quote"]])}</p>'
    for x in checks["passages"]:
        work, at = x["work"] or "", x["locator"] or ""
        where = at if at.startswith(work) else f"{work}, {at}" if at else work
        if not x["opened"]:
            out += f'<p class="bad">They never opened this passage: {e(where or x["passage_id"])}.</p>'
        else:
            out += (f'<details><summary>{e(where)}</summary><div class="pass" tabindex="0">'
                    f'{e(x["text"] or "The run doesn’t hold this passage’s text.")}</div></details>')
    if not checks["passages"]:
        out += '<p class="small">Nothing in their books for this.</p>'
    return out + "</div>"


def document_html(doc) -> str:
    """What each figure said about which place, in the document's order. Everything from the document is
    escaped: a file that holds HTML shows as text."""
    n = doc["counts"]
    counts = (f'{n["points"]} point{"" if n["points"] == 1 else "s"} · {n["with_passage"]} with a passage · '
              f'{n["quotes_not_found"]} quote{"" if n["quotes_not_found"] == 1 else "s"} not found')
    notes = ""
    for note in doc["notes"]:
        where = " · ".join(e(x["id"]) + (f' {e(x["heading"])}' if x["heading"] else "") for x in note["places"])
        notes += (f"<article><h3>{where}</h3>" + "".join(f'<p class="quote">“{e(q)}”</p>' for q in note["quotes"])
                  + "".join(point_html(p) for p in note["points"]) + "</article>")
    if not doc["counted"]:
        notes, counts = "<p>The run ended before their points were counted.</p>", ""
    elif not doc["notes"]:
        notes = "<p>Nobody made a point about it.</p>"
    lost = "".join(f"<li>{e(x)}</li>" for x in doc["not_read"])
    return (f'<section class="doc"><h2>What they said about your document</h2>'
            + (f'<p class="small">{counts}</p>' if counts else "") + notes
            + (f"<h4>What couldn’t be read</h4><ul>{lost}</ul>" if lost else "") + "</section>")


SHORTFALL = "What this length asked for and the debate did not give"
SOLO_WORDS = "Four figures alone; no answer was written."  # P12-A_01b: a solo run's answer line


def render(card, embedded: bool = False) -> str:
    """The report as one HTML document. embedded (Phase 10b): for the deliberation view's frame, without
    what the view already shows (the header, the answer, the deliberation). A source is then its site
    with the address on hover, never a link: the frame may reach no other host. No error's text is in
    either one's findings (Decisions N8); the stand-alone file's deliberation holds the trace's own."""
    f = card["facts"]
    header = record = ""
    doc = card["record"].get("document")
    document, css = (document_html(doc), CSS + DOCUMENT_CSS) if doc else ("", CSS)
    if not embedded:
        when = f["started_at"].replace("T", " ")[:16] + " UTC"
        topo = (f["topology"] or "no topology").replace("_", "-")
        rounds = f" · {f['rounds']} rounds" if f["rounds"] else ""
        cast = " · ".join(c["name"] for c in f["cast"]) or "no cast"
        question = f["question"] or f["original_question"] or "(no question recorded)"
        asked = (f'<p class="asked">Asked as: "{e(f["original_question"])}"</p>'
                 if f["original_question"] else '<p class="asked">Asked as: not recorded</p>')
        header = (
            f"<header><div class=\"meta\"><span>{e(f['run_id'])}</span>"
            f"<span>{e(when)}</span><span>{e(topo)}{e(rounds)}</span><span>{e(cast)}</span></div>"
            f"<p class=\"q\"><span class=\"lead\">Q:</span>{e(question)}</p>{asked}</header>"
            f"<section class=\"answer\">{answer_html(f)}</section>")
        record = record_html(card["record"])
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>Run report · {e(f['run_id'])}</title><style>{css}</style></head><body>"
        # The owner's pyramid: question, answer, what to look at, the measures, the deliberation.
        f"{defs()}<div class=\"wrap\">{header}{document}{report_html(card, links=not embedded)}{record}"
        f"<footer>Built from the saved run by code, with no model call.</footer></div>"
        f"<script>{SCRIPT}{EMBEDDED_SCRIPT if embedded else ''}</script></body></html>\n")


def answer_html(f) -> str:
    ans, host = f["answer"], f.get("host_answer")
    if ans:
        length = (f'<p class="meta">{e(ans["detail"].replace("_", " ").capitalize())}, '
                  f'{e(ans["words"])} word{"" if ans["words"] == 1 else "s"}</p>' if ans["detail"] else "")
        short = (f'<h2 style="margin-top:18px">{SHORTFALL}</h2><p class="a">{e(ans["shortfall"])}</p>'
                 if (ans["shortfall"] or "").strip() else "")
        return (f'<h2>Quality: yours to judge <span class="chip">{e(ans["disposition"])}</span>'
                f'</h2>{length}<p class="a"><span class="lead">A:</span>{e(ans["answer"])}</p>{short}')
    if host:  # the Host ended the run itself: its own words, no disposition chip
        return (f'<h2>{e(host["label"])}</h2>'
                f'<p class="a"><span class="lead">A:</span>{e(host["text"])}</p>'
                + (f'<p class="asked">Suggested question: "{e(host["suggested_question"])}"</p>'
                   if host.get("suggested_question") else ""))
    if f.get("topology") == "solo":  # P12-A_01b: no Editor by design, and never a debate
        return ('<h2>Quality: yours to judge</h2><p class="a"><span class="lead">A:</span>'
                f'{e(SOLO_WORDS)}</p>')
    return ('<h2>Quality: yours to judge</h2><p class="a"><span class="lead">A:</span>'
            'No Editor answer in this run.</p>')


def render_run(run_dir: Path, detective=None, convergence=None, model_pass=None) -> str:
    return render(build_scorecard(run_dir, detective, convergence, model_pass))


# ---------------------------------------------------------------- the reports page


def finished_runs(root: Path) -> list[Path]:
    """Run folders that finished (summary.json written), newest first by run id."""
    return sorted((d for d in root.iterdir() if d.is_dir() and (d / "events.jsonl").is_file()
                   and (d / "summary.json").is_file()), key=lambda d: d.name, reverse=True)


def live_body(body) -> bool:
    """The Responses API's own envelope: object "response" and an id the server issued. core.llm
    writes the HTTP body exactly as returned (raw.text) before the round_trip event that names
    it; a scripted response carries only the fields our code reads."""
    return (isinstance(body, dict) and body.get("object") == "response"
            and str(body.get("id", "")).startswith("resp_"))


def liveness(run_dir: Path) -> str:
    """"live" when the run has at least one completed round trip and every round trip's raw
    body is the API's envelope. Otherwise "scripted" (a body without it: an offline probe, or a
    probe that made one real call among scripted ones) or "no_completed_call" (nothing to read:
    no model call, or every request failed before a response, which the trace cannot tell apart
    from a scripted failure)."""
    seen = 0
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if '"round_trip"' not in line:
                continue
            event = json.loads(line)
            if event["type"] != "round_trip":
                continue
            try:
                raw = json.loads((run_dir / "raw" / event["payload"]["raw_file"])
                                 .read_text(encoding="utf-8"))
            except (OSError, KeyError, ValueError):
                return "scripted"
            if not live_body(raw.get("response")):
                return "scripted"
            seen += 1
    return "live" if seen else "no_completed_call"


def option_label(card) -> str:
    f = card["facts"]
    words = (f["question"] or f["original_question"] or "(no question)").split()
    first = " ".join(words[:8]) + (" …" if len(words) > 8 else "")
    mark = "" if f["status"] == "complete" else f" [{str(f['status']).upper()}]"
    return (f"{f['run_id']}{mark} · {f['started_at'][:10]} · "
            f"{(f['topology'] or 'no topology').replace('_', '-')} · {first}")


def reports_page(entries: list[tuple[str, str]]) -> str:
    """entries: [(run_id, label)], newest first. Links are relative: <run_id>/report.html."""
    options = "".join(f'<option value="{e(rid)}">{e(label)}</option>' for rid, label in entries)
    first = entries[0][0] if entries else ""
    script = """
(function(){var s=document.getElementById('pick'),f=document.getElementById('frame');
function go(id){if(!id)return;s.value=id;f.src=id+'/report.html';
 if(location.hash!=='#'+id)history.replaceState(null,'','#'+id);}
s.addEventListener('change',function(){go(s.value);});
window.addEventListener('hashchange',function(){go(location.hash.slice(1));});
var h=location.hash.slice(1);if(h&&[].some.call(s.options,function(o){return o.value===h;}))go(h);
})();"""
    frame = (f'<iframe id="frame" title="Run report" src="{e(first)}/report.html"></iframe>'
             if first else "<p>No rendered runs.</p>")
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Run reports</title><style>"
            "body{margin:0;font:14px -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,"
            "sans-serif;display:flex;flex-direction:column;height:100vh}"
            ".bar{display:flex;gap:10px;align-items:center;padding:8px 14px;border-bottom:1px solid "
            "#e3e6ea;background:#fff}select{flex:1;font:inherit;padding:4px}"
            "iframe{flex:1;border:0;width:100%}</style></head><body>"
            f"<div class=\"bar\"><label for=\"pick\">Run</label><select id=\"pick\">{options}"
            f"</select><span>{len(entries)} runs</span></div>{frame}<script>{script}</script>"
            "</body></html>\n")


def render_all(root: Path = TRACES_DIR) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Render the report of every finished live run (liveness), complete, failed or aborted,
    with its defaults, then reports.html listing exactly those. Runs from offline probes are
    neither rendered nor listed. Returns (rendered [(run_id, label)], failures)."""
    entries, failures = [], []
    for d in finished_runs(root):
        if liveness(d) != "live":
            continue
        try:
            card = build_scorecard(d)
            (d / "report.html").write_text(render(card), encoding="utf-8")
            entries.append((d.name, option_label(card)))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
            failures.append((d.name, repr(error)))
    (root / "reports.html").write_text(reports_page(entries), encoding="utf-8")
    return entries, failures


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path, nargs="?")
    parser.add_argument("--detective", type=Path)
    parser.add_argument("--convergence", type=Path)
    parser.add_argument("--model-pass", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    if args.all:
        if args.run_dir or args.detective or args.convergence or args.model_pass or args.out:
            parser.error("--all takes no other argument")
        entries, failures = render_all()
        for rid, err in failures:
            print(f"FAIL  {rid}: {err}")
        print(f"rendered {len(entries)} reports · {len(failures)} failures · "
              f"{TRACES_DIR / 'reports.html'}")
        return 1 if failures else 0
    if args.run_dir is None:
        parser.error("a run folder, or --all")
    try:
        html = render_run(args.run_dir, args.detective, args.convergence, args.model_pass)
    except InputMismatch as error:
        print(f"REFUSED  {error}")
        return 2
    out = args.out or args.run_dir / "report.html"
    out.write_text(html, encoding="utf-8")
    print(f"written {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
