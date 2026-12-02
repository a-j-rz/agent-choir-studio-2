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
from html import escape
import json
import math
from pathlib import Path
import sys

from choir.scorecard import COLOURS, COST_AMBER_MAX, COST_GREEN_MAX, COST_SCALE, RULES_VERSION, \
    InputMismatch, build_scorecard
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
.answer{margin-top:22px}
.answer h2{font-size:16px;margin:0 0 8px;display:flex;gap:10px;align-items:center}
.chip{font-size:12px;font-weight:500;border:1px solid var(--line);border-radius:999px;
padding:2px 10px;color:var(--muted)}
.a{font-size:16px;white-space:pre-wrap;margin:0}
footer{margin-top:26px;color:var(--muted);font-size:12px}
footer p{margin:6px 0}footer code{font-size:11px}
@media (max-width:860px){.clusters,.tiles{grid-template-columns:1fr}}
"""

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


def tile(m) -> str:
    return (f'<button type="button" class="tile c-{colour(m)}" data-m="{e(m["key"])}" '
            f'aria-pressed="false"><span class="head"><span>{e(m["label"])}</span>'
            f'<span class="st st-{colour(m)}">{e(m["status_word"])}</span></span>'
            f'<span class="big" style="display:block">{e(m["display"])}</span>'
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
            f'<p class="note">{e(m["note"])}</p><p class="note">Rule v{RULES_VERSION}: '
            f'{e(m["rule"])}</p>{table}</section>')


def render(card) -> str:
    f = card["facts"]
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
        answer = (f'<h2>Quality: yours to judge <span class="chip">{e(ans["disposition"])}</span>'
                  f'</h2><p class="a"><span class="lead">A:</span>{e(ans["answer"])}</p>')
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
    view_hidden = {"rings": "" if DEFAULT_VIEW == "rings" else " hidden",
                   "tiles": "" if DEFAULT_VIEW == "tiles" else " hidden"}
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>Run report · {e(f['run_id'])}</title><style>{CSS}</style></head><body>"
        f"{defs()}<div class=\"wrap\"><header><div class=\"meta\"><span>{e(f['run_id'])}</span>"
        f"<span>{e(when)}</span><span>{e(topo)}{e(rounds)}</span><span>{e(cast)}</span></div>"
        f"<p class=\"q\"><span class=\"lead\">Q:</span>{e(question)}</p>{asked}</header>"
        f"<section class=\"card\" id=\"band\" data-view=\"{DEFAULT_VIEW}\" aria-label=\"Scorecard\">"
        f"<div class=\"legend\">{legend}{toggle}</div>"
        f"<div id=\"rings\" class=\"clusters\"{view_hidden['rings']}>{rings}</div>"
        f"<div id=\"tiles\" class=\"tiles\"{view_hidden['tiles']}>{tiles}</div>{strip}</section>"
        f"{''.join(panel(m) for m in measures)}"
        "<div id=\"live\" class=\"sr\" aria-live=\"polite\" style=\"position:absolute;left:-9999px\">"
        "</div>"
        f"<section class=\"answer\">{answer}</section>"
        f"<footer>{statements}{inputs}<p>Rendered from the trace by code, with no model call. "
        f"Rules v{RULES_VERSION}.</p></footer></div><script>{SCRIPT}</script></body></html>\n")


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
