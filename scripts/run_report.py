"""The run report (6f.4): one self-contained HTML file rendered from one run folder, with no model
call. The facts and rules are choir.scorecard's; this module only draws them.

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
from collections import Counter
from html import escape
import json
import math
from pathlib import Path
import re
import sys

from choir.scorecard import BESIDE, COLOURS, COST_AMBER_MAX, COST_GREEN_MAX, COST_SCALE, RULES_VERSION, \
    InputMismatch, build_scorecard
from choir.veneer import short
from core.trace import TRACES_DIR

DEFAULT_VIEW = "rings"
RADII = {"outer": 86, "middle": 68, "inner": 50}
STROKE = 13
HEX = {"green": ("#2e7d32", "#66bb6a"), "amber": ("#b26a00", "#f2a93b"),
       "red": ("#c62828", "#ef5350"), "grey": ("#7b818a", "#b9bec6")}

CSS = """
:root{--ink:#1d2430;--muted:#5f6773;--line:#e3e6ea;--bg:#f4f5f7;--card:#fff;
--green:#2e7d32;--amber:#b26a00;--red:#c62828;--grey:#7b818a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,
"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:28px 24px 48px}
.meta{color:var(--muted);font-size:13px;display:flex;flex-wrap:wrap;gap:6px 14px}
.q{font-size:28px;line-height:1.3;margin:14px 0 4px;font-weight:600}
.q .lead,.a .lead{color:var(--grey);font-weight:600;margin-right:8px}
.asked{color:var(--muted);font-style:italic;margin:0 0 22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px}
.legend{display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;font-size:13px;
color:var(--muted);margin-bottom:14px}
.legend .sw{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;
vertical-align:-1px}
.toggle{margin-left:auto;display:inline-flex;border:1px solid var(--line);border-radius:8px;
overflow:hidden}
.toggle button{border:0;background:#fff;padding:5px 12px;font:inherit;color:var(--muted);
cursor:pointer}
.toggle button[aria-pressed="true"]{background:var(--ink);color:#fff}
.clusters{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.cluster h2{font-size:16px;margin:0}.cluster .sub{color:var(--muted);font-size:13px;margin:0 0 8px}
.ring svg{width:100%;max-width:240px;display:block;margin:0 auto}
.track{fill:none;stroke:#eef0f3}.zone{fill:none;opacity:.16}
.arc{fill:none;stroke-linecap:round;stroke-dasharray:var(--c);stroke-dashoffset:var(--o);
transition:stroke-dashoffset 1.3s cubic-bezier(.2,.7,.2,1)}
.pre .arc{stroke-dashoffset:var(--c)}
@media (prefers-reduced-motion:reduce){.arc{transition:none}}
.centre1{font-size:14px;font-weight:600;fill:var(--ink)}.centre2{font-size:9.5px;fill:var(--muted)}
.tick{stroke:var(--ink);stroke-width:2}
.key{display:flex;width:100%;gap:8px;align-items:baseline;border:0;border-top:1px solid
var(--line);background:none;padding:7px 2px;font:inherit;font-size:13px;text-align:left;
cursor:pointer;color:var(--ink)}
.key:hover,.tile:hover,.strip:hover{background:#f8f9fb}
.key[aria-pressed="true"],.tile[aria-pressed="true"],.strip[aria-pressed="true"]{background:#eef2f8}
.key .pos{color:var(--muted);font-size:11px;letter-spacing:.04em;min-width:52px}
.key .val{color:var(--muted)}.key .st{margin-left:auto;font-weight:600;white-space:nowrap}
.fills{color:var(--muted);font-size:12px;margin:6px 2px 0}
.st-green{color:var(--green)}.st-amber{color:var(--amber)}.st-red{color:var(--red)}
.st-grey{color:var(--grey)}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.tile{display:block;width:100%;text-align:left;font:inherit;background:#fff;border:1px solid
var(--line);border-top:4px solid var(--grey);border-radius:10px;padding:10px 12px;margin:0 0 10px;
cursor:pointer;color:var(--ink)}
.tile.c-green{border-top-color:var(--green)}.tile.c-amber{border-top-color:var(--amber)}
.tile.c-red{border-top-color:var(--red)}
.tile .head{display:flex;font-size:13px}.tile .head .st{margin-left:auto;font-weight:600}
.tile .big{font-size:22px;font-weight:600;margin:4px 0}.tile .rule{color:var(--muted);font-size:12px}
.strip{display:flex;gap:12px;align-items:baseline;width:100%;margin-top:16px;border:1px solid
var(--line);border-radius:10px;background:#fff;padding:10px 14px;font:inherit;text-align:left;
cursor:pointer;color:var(--ink)}
.strip .st{margin-left:auto;font-weight:600}
[hidden]{display:none!important}
.panel{margin-top:16px}
.panel h3{margin:0;font-size:18px}.panel .pv{font-size:15px;margin:2px 0 8px}
.panel .note{color:var(--muted);margin:6px 0}
.panel table{width:100%;border-collapse:collapse;font-size:13px;margin-top:10px}
.panel th,.panel td{border-top:1px solid var(--line);padding:6px 8px;text-align:left;
vertical-align:top}
.panel th{color:var(--muted);font-weight:600}
.panel tr.after td{background:#fafbfc}
.close{float:right;border:1px solid var(--line);background:#fff;border-radius:8px;padding:3px 10px;
font:inherit;cursor:pointer}
.answer{margin:22px 0 32px}
.answer h2{font-size:16px;margin:0 0 8px;display:flex;gap:10px;align-items:center}
.chip{font-size:12px;font-weight:500;border:1px solid var(--line);border-radius:999px;
padding:2px 10px;color:var(--muted)}
.a{font-size:16px;white-space:pre-wrap;margin:0}
footer{margin-top:26px;color:var(--muted);font-size:12px}
footer p{margin:6px 0}footer code{font-size:11px}
.research{margin-top:18px;overflow-wrap:anywhere}.research h2{font-size:16px;margin:0 0 6px}
.research h3{font-size:14px;margin:12px 0 4px}.research .line{margin:4px 0;font-size:14px}
.research .meta2{color:var(--muted);font-size:12px}
.research ul.given{margin:4px 0;padding-left:0;list-style:none}
.research ul.given li{margin:4px 0;font-size:14px;line-height:1.45}
.research .fid{font-weight:600;margin-right:4px}.research .gap{color:var(--muted)}
.research .dispute{margin:2px 0 0 22px;font-size:13px;color:var(--muted)}
.research .research-detail table{border-collapse:collapse;font-size:13px;margin:4px 0;width:100%}
.research .research-detail th,.research .research-detail td{border-top:1px solid var(--line);
padding:4px 6px;text-align:left;vertical-align:top;width:auto}
.research details.rejected{font-size:13px;margin:4px 0}
.boundary{margin:10px 0;padding:6px 10px;border-left:3px solid var(--line);font-size:14px}
.record{margin-top:22px}.record>summary{cursor:pointer;font-weight:600;font-size:16px}
.record h3{font-size:15px;margin:18px 0 6px}.record h4{font-size:14px;margin:12px 0 4px}
.record .turn{border-top:1px solid var(--line);padding:8px 0}
.record .who{font-weight:600}.record .meta2{color:var(--muted);font-size:12px}
.record dl{display:grid;grid-template-columns:150px 1fr;gap:2px 12px;margin:6px 0;font-size:13px}
.record dt{color:var(--muted)}.record dd{margin:0;white-space:pre-wrap}
.record .oracle{border-left:3px solid var(--line);padding-left:10px;margin:6px 0}
.record .private{color:var(--muted);font-size:12px;font-style:italic;margin:0}
.record details.passage{font-size:13px;margin:2px 0}.record details.passage summary{cursor:pointer}
.record details.passage p{white-space:pre-wrap;color:var(--muted);margin:4px 0 6px 16px}
.record table{border-collapse:collapse;font-size:13px;margin:4px 0;width:100%}
.record td,.record th{border-top:1px solid var(--line);padding:4px 6px;text-align:left;
vertical-align:top}.record th{color:var(--muted);font-weight:600;width:170px}
@media (max-width:860px){.clusters,.tiles{grid-template-columns:1fr}}
"""

# The embedded report (Phase 10b): the deliberation view's colours and type over the report's own,
# dark theme included. What each colour means does not change.
EMBEDDED_CSS = """
:root{color-scheme:light dark;--ink:light-dark(#241618,#f1e9e8);--muted:light-dark(#6b5759,#b9a6a6);
--line:light-dark(#e2d4d1,#43312f);--bg:light-dark(#fff,#191313);--card:light-dark(#fff,#191313);
--tint:light-dark(#f7f0ee,#261c1c);--wall:light-dark(#4a1520,#a86b74);
--green:light-dark(#2e7d32,#66bb6a);--amber:light-dark(#b26a00,#f2a93b);
--red:light-dark(#c62828,#ef5350);--grey:light-dark(#6b7079,#b9bec6)}
body{font-family:system-ui,sans-serif;overflow-wrap:break-word}
.wrap{padding:16px 20px 40px}
.cluster h2,.panel h3,.research h2{font-family:"Iowan Old Style","Palatino Linotype",Georgia,serif;
font-weight:500;font-size:20px}
.tile,.strip,.close,.toggle button{background:var(--bg)}
.toggle button,.close,.key,.tile,.strip{min-height:36px}
.toggle button[aria-pressed="true"]{background:var(--wall);color:var(--bg)}
.key:hover,.tile:hover,.strip:hover,.panel tr.after td{background:var(--tint)}
.key[aria-pressed="true"],.tile[aria-pressed="true"],.strip[aria-pressed="true"]{
background:var(--tint);box-shadow:inset 3px 0 var(--wall)}
.track{stroke:light-dark(#eef0f3,#33282a)}
:focus-visible{outline:3px solid light-dark(#855600,#e5b454);outline-offset:1px}
@media (max-width:860px){.panel,.research{overflow-x:auto}}
@media (max-width:500px){.wrap{padding:12px 10px 30px}.card{padding:12px}.strip{flex-wrap:wrap}}
"""
# Inside the page's sandboxed frame the keyboard is the frame's: Escape is passed on.
EMBEDDED_SCRIPT = """
addEventListener('keydown',function(e){if(e.key==='Escape')parent.postMessage('close-report','*');});
"""
_LINK = re.compile(r'<a href="(https?:[^"]*)" rel="noopener">(.*?)</a>')

SCRIPT = """
(function(){
var b=document.body;b.classList.add('pre');
requestAnimationFrame(function(){requestAnimationFrame(function(){b.classList.remove('pre');});});
var band=document.getElementById('band'),live=document.getElementById('live'),open=null;
function view(v){band.setAttribute('data-view',v);
 document.getElementById('rings').hidden=(v!=='rings');document.getElementById('tiles').hidden=(v!=='tiles');
 [].forEach.call(document.querySelectorAll('.toggle button'),function(t){
  t.setAttribute('aria-pressed',t.getAttribute('data-v')===v?'true':'false');});}
[].forEach.call(document.querySelectorAll('.toggle button'),function(t){
 t.addEventListener('click',function(){view(t.getAttribute('data-v'));});});
function show(m){
 [].forEach.call(document.querySelectorAll('.panel'),function(p){p.hidden=true;});
 [].forEach.call(document.querySelectorAll('[data-m]'),function(x){x.setAttribute('aria-pressed','false');});
 if(m===null||m===open){open=null;live.textContent='Breakdown closed';return;}
 open=m;var p=document.getElementById('panel-'+m);p.hidden=false;
 [].forEach.call(document.querySelectorAll('[data-m="'+m+'"]'),function(x){x.setAttribute('aria-pressed','true');});
 live.textContent='Breakdown open: '+p.getAttribute('data-title');}
[].forEach.call(document.querySelectorAll('[data-m]'),function(x){
 x.addEventListener('click',function(){show(x.getAttribute('data-m'));});});
[].forEach.call(document.querySelectorAll('.close'),function(x){
 x.addEventListener('click',function(){show(null);});});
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


def ring_svg(cluster) -> str:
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
    label = "; ".join(f"{m['label']}: {m['display']}, {m['status_word']}"
                      for m in cluster["measures"])
    return (f'<svg viewBox="0 0 200 200" role="img" aria-label="{e(label)}">{"".join(parts)}'
            f'<text class="centre1" x="100" y="100" text-anchor="middle">{e(one)}</text>'
            f'<text class="centre2" x="100" y="114" text-anchor="middle">{e(two)}</text></svg>')


def key_row(m) -> str:
    return (f'<button type="button" class="key" data-m="{e(m["key"])}" aria-pressed="false">'
            f'<span class="pos">{e(m["ring"].upper())}</span><span>{e(m["label"])}</span>'
            f'<span class="val">{e(m["display"])}</span>'
            f'<span class="st st-{colour(m)}">{e(m["status_word"])}</span></button>')


def beside(m) -> str:
    """What is counted beside a measure and never in it (ledger version 3's two classes)."""
    return " · ".join(f"{BESIDE[k]} {n}" for k, n in (m.get("beside") or {}).items())


def tile(m) -> str:
    return (f'<button type="button" class="tile c-{colour(m)}" data-m="{e(m["key"])}" '
            f'aria-pressed="false"><span class="head"><span>{e(m["label"])}</span>'
            f'<span class="st st-{colour(m)}">{e(m["status_word"])}</span></span>'
            f'<span class="big" style="display:block">{e(m["display"])}</span>'
            + (f'<span class="rule" style="display:block">Beside it: {e(beside(m))}</span>'
               if beside(m) else "") +
            f'<span class="rule" style="display:block">Rule v{RULES_VERSION}: {e(m["rule"])}'
            f'</span></button>')


def panel(m) -> str:
    b = m["breakdown"]
    head = "".join(f"<th>{e(c)}</th>" for c in b["columns"])
    body = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in row) + "</tr>"
                   for row in b["rows"])
    after = "".join('<tr class="after">' + "".join(f"<td>{e(c)}</td>" for c in row) + "</tr>"
                    for row in b["after"])
    table = (f"<table><thead><tr>{head}</tr></thead><tbody>{body}{after}</tbody></table>"
             if (b["rows"] or b["after"]) else '<p class="note">No rows.</p>')
    reason = f'<p class="note">Why: {e(m["reason"])}</p>' if m.get("reason") else ""
    return (f'<section class="card panel" id="panel-{e(m["key"])}" data-title="{e(m["label"])}" '
            f'hidden><button type="button" class="close">Close</button>'
            f'<h3>{e(m["label"])}</h3><p class="pv">{e(m["display"])} · '
            f'<span class="st-{colour(m)}">{e(m["status_word"])}</span></p>{reason}'
            + (f'<p class="note">Beside it, never in it: {e(beside(m))}</p>' if beside(m) else "") +
            f'<p class="note">{e(m["note"])}</p><p class="note">Rule v{RULES_VERSION}: '
            f'{e(m["rule"])}</p>{table}</section>')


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
    return (f'<div class="oracle" data-oracle="{e(o["number"])}"><p class="private">'
            f'private to this figure</p><h4>The Oracle, request {e(o["number"])}</h4>'
            f"{dl(rows)}</div>")


def turn_html(t) -> str:
    rnd = "" if t["round"] is None else f' data-round="{e(t["round"])}"'
    seat = "" if t["seat"] is None else f" · seat {e(t['seat'])}"
    model = f" · {e(t['model'])}" if t.get("model") else ""  # P10-I: the one this turn ran on
    head = (f'<article class="turn" data-figure="{e(t["figure_id"])}"{rnd} '
            f'data-contributed="{"yes" if t["contributed"] else "no"}">'
            f'<p><span class="who">{e(t["name"])}</span>'
            f'<span class="meta2">{seat}{model}</span></p>')
    if not t["contributed"]:
        return head + dl([("Status", "failed"), ("Failure", t["failure"])]) + "</article>"
    rows = [("Status", t["status"])]
    if t.get("answer") is not None:
        rows += [("Answer to", t["answer"]["question_id"]), ("Answer", t["answer"]["text"]),
                 ("Answer outcome", outcome_text(t["answer"]["outcome"]))]
    body = dl(rows)
    body += f'<dl><dt>Position</dt><dd class="f-position">{e(t["position"])}</dd></dl>'
    rows = [("Reasoning", t["reasoning"]), ("Extrapolation", t["extrapolation"])]
    if t.get("insufficiency") is not None:
        rows += [("Insufficiency: looked for", t["insufficiency"].get("looked_for")),
                 ("Insufficiency: not found", t["insufficiency"].get("not_found"))]
    if t.get("declarations") is not None:
        rows.append(("Declarations", t["declarations"]))
        rows += [("Declaration notice", outcome_text(n)) for n in t["declaration_notices"]]
        rows.append(("Change reasons", [f"{c.get('kind')} · {c.get('ref')} · {c.get('detail')}"
                                        for c in t["change_reasons"] or []]))
    for key, label, fields in (("withdrawals", "Withdrawal", ("quote",)),
                               ("stances", "Stance", ("relation", "to", "quote")),
                               ("challenges", "Challenge", ("to", "claim", "quote")),
                               ("challenge_moves", "Move", ("challenge_id", "move"))):
        for obj in t.get(key) or []:
            rows.append((label, " · ".join(str(obj.get(f)) for f in fields)
                         + " — " + outcome_text(obj["outcome"])))
    if t.get("question") is not None:
        q = t["question"]
        rows.append(("Question", f"{q.get('to')} · {q.get('text')} · {q.get('quote')}"
                     + (f" · from {q.get('from_challenge')}" if q.get("from_challenge") else "")
                     + " — " + outcome_text(q["outcome"])))
    rows += [("Notice", outcome_text(n)) for n in t["other_notices"]]
    body += dl(rows)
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


PACK_CAVEAT = ("7b.1: the deterministic Horizon reconciliation knows the fact pack: a modern term "
               "the pack supplied counts as given with the question, not as a breach. The "
               "Detective's model pass and the Editor did not receive the pack; their verdicts "
               "on statements a figure took from it are not meaningful in this run.")


def _domain(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url).netloc or url[:40]


def _source(url: str) -> str:
    """A source as its domain, linked to the full URL: no URL is printed in full in the body."""
    return f'<a href="{e(url)}" rel="noopener">{e(_domain(url))}</a>'


CAVEAT_CHIP = '<a class="chip" href="#caveat-7b1">7b.1</a>'


def pack_caveat(research) -> bool:
    """The 7b.1 caveat holds for a 7b.1 run with a pack only: ChoirInput schema "2". From 7b.2
    (schema "3") the Editor and the Detective receive the pack, and the reconciliation gives it
    its own channel, so the caveat would be false."""
    return bool((research or {}).get("view")) and \
        (research or {}).get("choir_input_schema_version") == "2"


def added_html(iv) -> str:
    """7c: the facts the token-ring intervention appended, under "Added after round r", with the
    Host's reason; or the intervention's failure. The view's own lines, exactly as figures saw."""
    if not iv:
        return ""
    ch, failed = iv.get("changed"), iv.get("failed")
    if ch:
        lines = "".join(f"<li>{e(line)}</li>" for line in ch["view_text"].split("\n"))
        c = iv["cost"]
        return (f'<h3>Added after round {e(ch["after_round"])}</h3>'
                f'<p class="line">The Host: {e(ch["reason"])}</p>'
                f'<p class="line meta2">Gap {e(ch["gap_id"])}: {e(ch["gap"])} · ids renumbered '
                f'{e(", ".join(f"{k}→{v}" for k, v in ch["id_mapping"].items()) or "none")} · '
                f'{e(c["searches"])} searches · ${e(f"{c['openai_usd'] + c['exa_usd_est']:.4f}")}'
                f'</p><ul class="given">{lines}</ul>')
    if failed:
        return (f'<h3>An intervention after round {e(failed["round"])} failed</h3>'
                f'<p class="line">{e(", ".join(failed.get("reasons") or []))}: the figures '
                f"kept the facts they had.</p>")
    return ""


def research_html(r, iv=None) -> str:
    """The Researcher's part of the run (7b.1): a compact card, always visible, between the
    scorecard and the answer (what the figures were given, then what they concluded), and the
    detail behind one click, "Read the research". From 7c, the facts added mid-run (added_html),
    in the same card; a run whose only research was the intervention gets a card with that."""
    added = added_html(iv)
    if r is None:
        return (f'<section class="card research" aria-label="Research"><h2>Research</h2>'
                f"{added}</section>") if added else ""
    c, sp, sf, ch = r["cost"], r["scoring_provisional"], r["scoring"], r["score_change"]
    gaps = r["gaps"] or []
    statuses = Counter(f["status"] for f in r["fetches"])
    ok_first = ["ok", "fetch_blocked", "fetch_challenged", "fetch_empty", "fetch_failed",
                "fetch_unsupported", "fetch_too_large"]
    pages = ", ".join(f"{statuses[k]} {k.replace('fetch_', '')}" for k in ok_first if statuses[k])
    facts = sum(len(g["accepted"]) for g in gaps)
    rejected = sum(len(g["rejected"]) for g in gaps)
    cost = c["openai_usd"] + c["exa_usd_est"]
    lines = [f'<p class="line">Research: {e(c["searches"])} searches · {len(r["fetches"])} pages'
             + (f" ({e(pages)})" if pages else "") + f" · {facts} facts, {rejected} rejected · "
             f"${e(f'{cost:.4f}')}</p>"]
    if r["failure"]:
        lines.append(f'<p class="line">The Researcher failed: '
                     f'{e(", ".join(r["failure"].get("reasons") or []) or r["failure"].get("error"))}'
                     "</p>")
    if sf or sp:
        if ch:
            changed = ", ".join(f"{d['dimension'].replace('_', ' ')} {d['score'][0]}→{d['score'][1]}"
                                for d in ch["dimensions"]) or (
                "units changed" if ch["note"] else "unchanged")
        else:
            changed = "not rescored"
        line = (f"Score {val(sp['governing_total']) if sp else '–'} → "
                f"{val(sf['governing_total']) if sf else '–'} · "
                f"{e((sf or sp)['topology'].replace('_', '-'))} · changed: {e(changed)}")
        lines.append(f'<p class="line">{line}</p>')
    given = []
    for g in gaps:
        for a in g["accepted"]:
            chip = f"tier {a['tier']} · {a['date'] or 'undated'}"
            given.append(f'<li><span class="fid">{e(a["id"])}</span> {e(a["claim"])} '
                         f'<span class="chip">{e(chip)}</span>'
                         + (f'<div class="dispute">Disputed: {e(a["contestation"])}</div>'
                            if a.get("contestation") else "") + "</li>")
        if not g["accepted"]:
            word = {"searched_not_found": "Searched, not found", "not_searched": "Not searched",
                    "claims_rejected": "Claims did not pass checks"}.get(g["status"], g["status"])
            given.append(f'<li class="gap"><span class="fid">{e(g["gap_id"])}</span> '
                         f'{e(word)}: {e(g["text"])}</li>')
    if given:
        lines.append(f'<h3>What the figures were given</h3><ul class="given">{"".join(given)}</ul>')
    if pack_caveat(r):
        lines.append(f'<p class="line meta2">The Editor and Detective did not see this pack '
                     f'(7b.1). {CAVEAT_CHIP}</p>')
    if added:
        lines.append(added)

    detail = []
    for g in gaps:
        rows = "".join(f"<tr><td>{e(a['id'])}</td><td>tier {e(a['tier'])}</td>"
                       f"<td>{val(a['date'], 'undated')}</td><td>{val(a['matched_on'])}</td>"
                       f"<td>{_source(a['url'])}</td><td>{e(a['claim'])}</td></tr>"
                       for a in g["accepted"])
        head = ("<tr><th>id</th><th>tier</th><th>date</th><th>matched on</th><th>source</th>"
                "<th>claim</th></tr>")
        rej = "".join(f"<li>{e(x['id'])}: {e(', '.join(x['reasons']))} — {e(x['claim'])}</li>"
                      for x in g["rejected"])
        detail.append(f"<h4>{e(g['gap_id'])} · {e(g['status'])}: {e(g['text'])}</h4>"
                      + (f"<table>{head}{rows}</table>" if rows else "")
                      + (f'<details class="rejected"><summary>{len(g["rejected"])} rejected '
                         f"claim(s)</summary><ul>{rej}</ul></details>" if rej else ""))
    if r["queries"]:
        detail.append("<h4>Queries</h4><table><tr><th>query</th><th>gap</th><th>results</th></tr>"
                      + "".join(f"<tr><td>{e(q['query_id'])} · {e(q['query'])}</td>"
                                f"<td>{e(q['gap_id'])}</td><td>{e(q['results'])}</td></tr>"
                                for q in r["queries"]) + "</table>")
    if r["refusals"]:
        detail.append("<h4>Refused</h4><table><tr><th>tool</th><th>reason</th></tr>"
                      + "".join(f"<tr><td>{e(x['tool'])}</td><td>{e(x['reason'])}</td></tr>"
                                for x in r["refusals"]) + "</table>")
    if r["fetches"]:
        detail.append("<h4>Fetches</h4><table><tr><th>source</th><th>status</th>"
                      "<th>error class</th><th>size</th></tr>"
                      + "".join(f"<tr><td>{_source(f['url'])}</td><td>{e(f['status'])}</td>"
                                f"<td>{val(f['error_class'] or f['challenge_marker'], '–')}</td>"
                                f"<td>{val(f['byte_count'], '–')} bytes</td></tr>"
                                for f in r["fetches"]) + "</table>")
    for d in (ch or {}).get("dimensions", []):
        detail.append(f"<h4>Unit {e(d['unit'])} · {e(d['dimension'].replace('_', ' '))}: "
                      f"{e(d['score'][0])} → {e(d['score'][1])}</h4>"
                      + dl([("Before", d["rationale"][0]), ("After", d["rationale"][1])]))
    openai_usd, exa_usd = c["openai_usd"], c["exa_usd_est"]
    detail.append(f"<p>Cost: {e(c['round_trips'])} Researcher round trips, ${openai_usd:.6f} · "
                  f"{e(c['searches'])} searches, est. ${exa_usd:.3f}</p>")
    fold = ('<details class="record research-detail"><summary>Read the research</summary>'
            + "".join(detail) + "</details>")
    return (f'<section class="card research" aria-label="Research"><h2>Research</h2>'
            f'{"".join(lines)}{fold}</section>')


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
            iv = rec.get("intervention") or {}
            body = "".join(f'<h3 class="round">Round {e(r["round"])}</h3>'
                           + "".join(turn_html(t) for t in r["turns"]) + stop_html(r["stop"])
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


def with_names(card) -> dict:
    """The card's clusters, strip and research with each figure of the cast called by its short name where
    its id stands, as the deliberation view does it (P10-J): whole words, exact lower case. A copy, for
    drawing only; a passage's id never holds a figure's."""
    names = {c["figure_id"]: short(c["figure_id"], c["name"]) for c in card["facts"]["cast"]}
    if not names:
        return card
    ids = re.compile(rf"(?<!\w)(?:{'|'.join(names)})(?!\w)")

    def drawn(x):
        if isinstance(x, str):
            return ids.sub(lambda found: names[found[0]], x)
        if isinstance(x, dict):
            return {k: v if k == "url" else drawn(v) for k, v in x.items()}  # an address is not words
        return [drawn(v) for v in x] if isinstance(x, (list, tuple)) else x
    record = {**card["record"], **{k: drawn(card["record"].get(k)) for k in ("research", "intervention")}}
    return {**card, "clusters": drawn(card["clusters"]), "independence": drawn(card["independence"]),
            "record": record}


SHORTFALL = "What this length asked for and the debate did not give"


def render(card, embedded: bool = False) -> str:
    """The report as one HTML document. embedded (Phase 10b): for the deliberation view's frame,
    without what the view already shows (the header, the answer, the deliberation), in the view's
    colours and with its short names for the figures' ids. A source is then its domain with the URL on
    hover, never a link: the frame may reach no other host. Nor does it carry an error's text, which can
    hold part of a key (Decisions N8)."""
    f = card["facts"]
    if embedded:
        run = card["clusters"][0]
        record, research = card["record"], card["record"].get("research")
        if (research or {}).get("failure"):
            record = {**record, "research": {**research, "failure": {**research["failure"],
                                                                     "error": None}}}
        card = {**card, "record": record, "clusters": [
            {**run, "centre": [str(f["status"]).capitalize(), *run["centre"][1:]]},
            *card["clusters"][1:]]}
        card = with_names(card)
    measures = [m for c in card["clusters"] for m in c["measures"]] + [card["independence"]]
    when = f["started_at"].replace("T", " ")[:16] + " UTC"
    topo = (f["topology"] or "no topology").replace("_", "-")
    rounds = f" · {f['rounds']} rounds" if f["rounds"] else ""
    cast = " · ".join(c["name"] for c in f["cast"]) or "no cast"
    question = f["question"] or f["original_question"] or "(no question recorded)"
    asked = (f'<p class="asked">Asked as: "{e(f["original_question"])}"</p>'
             if f["original_question"] else '<p class="asked">Asked as: not recorded</p>')
    legend = "".join(f'<span><span class="sw" style="background:var(--{x["colour"]})"></span>'
                     f'{e(x["word"])}</span>' for x in card["legend"])
    toggle = ('<span class="toggle" role="group" aria-label="View">'
              + "".join(f'<button type="button" data-v="{v}" aria-pressed='
                        f'"{"true" if v == DEFAULT_VIEW else "false"}">{v.capitalize()}</button>'
                        for v in ("rings", "tiles")) + "</span>")
    rings = "".join(
        f'<div class="cluster"><h2>{e(c["title"])}</h2><p class="sub">{e(c["subtitle"])}</p>'
        f'<div class="ring">{ring_svg(c)}</div>{"".join(key_row(m) for m in c["measures"])}'
        f'<p class="fills">{e(c["fills"])}</p></div>' for c in card["clusters"])
    tiles = "".join(
        f'<div class="cluster"><h2>{e(c["title"])}</h2><p class="sub">{e(c["subtitle"])}</p>'
        f'{"".join(tile(m) for m in c["measures"])}</div>' for c in card["clusters"])
    ind = card["independence"]
    strip = (f'<button type="button" class="strip" data-m="independence" aria-pressed="false">'
             f'<strong>Independence</strong><span>{e(ind["display"])}</span>'
             f'<span class="st st-{colour(ind)}">{e(ind["status_word"])}</span></button>')
    ans, host = f["answer"], f.get("host_answer")
    if ans:
        length = (f'<p class="meta">{e(ans["detail"].replace("_", " ").capitalize())}, '
                  f'{e(ans["words"])} word{"" if ans["words"] == 1 else "s"}</p>' if ans["detail"] else "")
        short = (f'<h2 style="margin-top:18px">{SHORTFALL}</h2><p class="a">{e(ans["shortfall"])}</p>'
                 if (ans["shortfall"] or "").strip() else "")
        answer = (f'<h2>Quality: yours to judge <span class="chip">{e(ans["disposition"])}</span>'
                  f'</h2>{length}<p class="a"><span class="lead">A:</span>{e(ans["answer"])}</p>{short}')
    elif host:  # the Host ended the run itself: its own words, no disposition chip
        answer = (f'<h2>{e(host["label"])}</h2>'
                  f'<p class="a"><span class="lead">A:</span>{e(host["text"])}</p>'
                  + (f'<p class="asked">Suggested question: "{e(host["suggested_question"])}"</p>'
                     if host.get("suggested_question") else ""))
    else:
        answer = ('<h2>Quality: yours to judge</h2><p class="a"><span class="lead">A:</span>'
                  'No Editor answer in this run.</p>')
    inputs = "".join(
        f"<p>Input · {e(name)}: {e(ref['file'])} · <code>{e(ref['sha256'])}</code>"
        + (f" · {e(ref['used'])}" if ref.get("used") else "") + "</p>"
        if ref else f"<p>Input · {e(name)}: not given</p>"
        for name, ref in card["inputs"].items())
    statements = "".join(f"<p>{e(s)}</p>" for s in card["statements"])
    if pack_caveat(card["record"].get("research")):  # 7b.1: beside the Detective's
        statements += f'<p id="caveat-7b1"><strong>{e(PACK_CAVEAT)}</strong></p>'
    view_hidden = {"rings": "" if DEFAULT_VIEW == "rings" else " hidden",
                   "tiles": "" if DEFAULT_VIEW == "tiles" else " hidden"}
    header = (
        f"<header><div class=\"meta\"><span>{e(f['run_id'])}</span>"
        f"<span>{e(when)}</span><span>{e(topo)}{e(rounds)}</span><span>{e(cast)}</span></div>"
        f"<p class=\"q\"><span class=\"lead\">Q:</span>{e(question)}</p>{asked}</header>"
        f"<section class=\"answer\">{answer}</section>")
    record = record_html(card["record"])
    research = research_html(card["record"].get("research"), card["record"].get("intervention"))
    css, script = CSS, SCRIPT
    if embedded:
        header = record = ""
        research = _LINK.sub(r'<span title="\1">\2</span>', research)
        css, script = CSS + EMBEDDED_CSS, SCRIPT + EMBEDDED_SCRIPT
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>Run report · {e(f['run_id'])}</title><style>{css}</style></head><body>"
        f"{defs()}<div class=\"wrap\">{header}"
        # The owner's pyramid: question, answer, the scorecard and its panels, the deliberation,
        # then the research (what the figures were given; the detail behind one click).
        f"<section class=\"card\" id=\"band\" data-view=\"{DEFAULT_VIEW}\" aria-label=\"Scorecard\">"
        f"<div class=\"legend\">{legend}{toggle}</div>"
        f"<div id=\"rings\" class=\"clusters\"{view_hidden['rings']}>{rings}</div>"
        f"<div id=\"tiles\" class=\"tiles\"{view_hidden['tiles']}>{tiles}</div>{strip}</section>"
        f"{''.join(panel(m) for m in measures)}"
        "<div id=\"live\" class=\"sr\" aria-live=\"polite\" style=\"position:absolute;left:-9999px\">"
        "</div>"
        f"{record}{research}"
        f"<footer>{statements}{inputs}<p>Rendered from the trace by code, with no model call. "
        f"Rules v{RULES_VERSION}.</p></footer></div><script>{script}</script></body></html>\n")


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
