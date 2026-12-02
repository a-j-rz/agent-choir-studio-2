"""The run report's acceptance tests (6f.4), offline. No model calls.

    python -m scripts.run_report_probe --offline [--list FILE]

It renders real local traces, never writing inside them: --all is exercised on copies in a
temporary folder. --list writes test 13's per-run statuses (every run with run_complete) to FILE.

     1  deterministic: the same inputs give byte-identical HTML
     2  self-contained: no http(s)://, no src= or href= to another file
     3  the cost rule at its edges, and the ring share (cost / 0.50, capped, "over scale")
     4  time is never coloured: Signal at 1 s and 10,000 s; 10,000 s fills the ring, over scale
     5  machine time excludes waiting, on 20261201T133231Z-7893 (figures printed)
     6  cost sums: the run's total equals its calls' cost; the Detective added only with a pass
     7  the Detective is never green; 0 and 0 reads "nothing found" and the catch-rate line
     8  Groundedness at its edges; no model pass → not assessed, grey
     9  no composite: no key at any level names or acts as an overall score, total or grade
    10  missing inputs: a report renders, and each dependent measure reads not assessed, grey
    11  rings by default
    12  the reports page: newest first, every target exists, --all byte-identical to alone
    14  live runs only: a probe-style trace is excluded; a live failed run is listed, marked
    15  inputs given by absolute path: no absolute path or home-directory segment in the HTML
    16  a run the Host ended itself shows the Host's words, led "A:", labelled by its outcome
        (answered directly, reframed, rejected), with no disposition chip
    17  a run with no topology: the deliberation centre reads "not assessed", never "None"
    18  the deliberation centre counts disagreement: 5f55 → "0 challenges · 1 disagrees"; 7893
        → "No contest"; the Challenges measure itself is unchanged
    13  every local trace with run_complete renders, in both topologies
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from choir import scorecard as sc
from core.trace import TRACES_DIR
from scripts import run_report as rr

RUN = TRACES_DIR / "20261201T133231Z-7893"
REPLAY_61 = TRACES_DIR / "detective-replay-20261201T174103297161Z"
RESCORE = TRACES_DIR / "detective-replay-20261201T181833064320Z" / "rescore.json"
DET = REPLAY_61 / "20261201T133231Z-7893.detective.json"
CONV = REPLAY_61 / "20261201T133231Z-7893.convergence.json"
HUB = TRACES_DIR / "20261130T150207Z-0fe6"
DIRECT = TRACES_DIR / "20261202T135947Z-2298"  # live; the Host answered directly
REFRAMED = TRACES_DIR / "20261126T174125Z-2768"  # live; the Host reframed the question
REJECTED = TRACES_DIR / "20261125T174216Z-65b6"  # a host_probe trace (no live run was rejected)
DISAGREES = TRACES_DIR / "20261202T140713Z-5f55"  # live ring: one disagrees stance, no challenge
COPY_FILES = ("events.jsonl", "summary.json", "editor_output.json", "editor_input.json",
              "ring.json", "baseline.json")
COMPOSITE = re.compile(r"overall|composite|grade|aggregate|quality|total_score|run_score|"
                       r"^score$|^total$", re.I)
# Keys a measure may hold: its own facts, never a figure across measures.
MEASURE_OWN = {"run_cost_usd", "detective_cost_usd", "duration_s", "waiting_s", "waits",
               "cast_size", "counts", "unanchored", "method", "cited", "never_opened",
               "outside", "turns_audited", "hard", "soft", "catch_line", "threshold",
               "threshold_share", "topology", "ring_turns", "challenges", "questions",
               "disagrees"}


def statuses(card) -> list[tuple[str, str]]:
    return [(m["key"], m["status"]) for c in card["clusters"] for m in c["measures"]]


def keys_at(obj, depth=0, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield depth, f"{path}.{k}", k
            yield from keys_at(v, depth + 1, f"{path}.{k}")
    elif isinstance(obj, list):
        for v in obj:
            yield from keys_at(v, depth, path)


def offline(list_file: Path | None) -> int:
    rows = []

    def case(label, cond, detail=""):
        rows.append((label, bool(cond), detail))

    full = dict(detective=DET, convergence=CONV, model_pass=RESCORE)
    card = sc.build_scorecard(RUN, **full)
    html = rr.render(card)

    # 1
    case("1  deterministic: two renders byte-identical",
         html == rr.render(sc.build_scorecard(RUN, **full))
         and rr.render(sc.build_scorecard(RUN)) == rr.render(sc.build_scorecard(RUN)))

    # 2
    bad = re.findall(r"https?://|\b(?:src|href)\s*=", html)
    bare = rr.render(sc.build_scorecard(HUB))
    case("2  self-contained: no URL, no src= or href=",
         not bad and not re.findall(r"https?://|\b(?:src|href)\s*=", bare), str(bad[:3]))

    # 3
    edges = {0.05: "green", 0.0501: "amber", 0.15: "amber", 0.1501: "red", 0.0: "green"}
    got = {c: sc.cost_status(c) for c in edges}
    shares = [sc.cost_share(0.25), sc.cost_share(0.5), sc.cost_share(0.75)]
    case("3  cost rule at its edges; share = cost / 0.50, capped, over scale above",
         got == edges and shares == [(0.5, False), (1.0, False), (1.0, True)],
         f"{got} {shares}")

    # 4
    case("4  time is never coloured; 10,000 s fills the ring, over scale",
         sc.time_status(1) == sc.time_status(10_000) == "signal"
         and sc.time_share(10_000) == (1.0, True) and sc.time_share(300) == (0.5, False),
         f"{sc.time_status(1)} {sc.time_status(10_000)} {sc.time_share(10_000)}")

    # 5
    t = next(m for m in card["clusters"][0]["measures"] if m["key"] == "time")
    ws = [(w["kind"], w["seconds"]) for w in t["waits"]]
    case("5  machine time excludes waiting (7893)",
         t["duration_s"] == 430.561 and len(ws) == 2 and abs(t["waiting_s"] - 175) < 2
         and abs(t["value"] - 256) < 2
         and abs(t["value"] - (t["duration_s"] - t["waiting_s"])) < 1e-9,
         f"duration {t['duration_s']} waits {ws} machine {t['value']}")
    five = (f"duration {t['duration_s']} s (summary.json) · waits "
            + " + ".join(f"{k} {s} s" for k, s in ws)
            + f" = {t['waiting_s']} s (awaiting_user → user_response timestamps) · machine "
              f"{t['value']} s")

    # 6
    events = sc.load_events(RUN)
    calls = sum(e["payload"]["est_cost_usd"] for e in events if e["type"] == "round_trip")
    cost = next(m for m in card["clusters"][0]["measures"] if m["key"] == "cost")
    plain = next(m for m in sc.build_scorecard(RUN)["clusters"][0]["measures"]
                 if m["key"] == "cost")
    det_rows = [r for r in cost["breakdown"]["rows"] if r[0].startswith("Detective")]
    case("6  cost sums; the Detective only with a pass, in its own row",
         abs(plain["value"] - round(calls, 8)) < 1e-9 and plain["detective_cost_usd"] is None
         and abs(cost["value"] - round(calls + cost["detective_cost_usd"], 8)) < 1e-9
         and cost["detective_cost_usd"] > 0 and len(det_rows) == 1
         and det_rows[0][1] == f"${cost['detective_cost_usd']:.6f}",
         f"calls {calls} plain {plain['value']} with {cost['value']}")

    # 7
    combos = {(h, s): sc.detective_status(h, s) for h in (0, 1, 3) for s in (None, 0, 1, 4)}
    det = next(m for m in card["clusters"][1]["measures"] if m["key"] == "detective")
    other = sc.catch_line("0" * 64)
    case("7  the Detective is never green; 0 and 0 → nothing found + catch-rate line",
         "green" not in combos.values() and combos[(0, 0)] == "signal"
         and combos[(1, 0)] == "red" and combos[(0, 1)] == "amber"
         and det["status"] == "signal"
         and det["display"] == "nothing found; caught 12 of 12 planted (an upper bound)"
         and other == "catch rate not tested for this prompt",
         f"{combos} {det['display']}")

    # 8
    g = sc.claims_status
    case("8  Groundedness at its edges; no model pass → not assessed",
         g(8, 2, 0, 0) == "green" and g(8, 1, 1, 0) == "amber" and g(5, 5, 0, 0) == "amber"
         and g(499, 501, 0, 0) == "red" and g(0, 0, 0, 0) is None
         and sc.measure_claims(None)["status"] == "not_assessed"
         and sc.measure_claims(None)["colour"] == "grey",
         f"{g(8, 2, 0, 0)} {g(8, 1, 1, 0)} {g(5, 5, 0, 0)} {g(499, 501, 0, 0)}")

    # 9
    found = [p for d, p, k in keys_at(card) if COMPOSITE.search(k)]
    measure_keys = {k for c in card["clusters"] for m in c["measures"] for k in m} | set(
        card["independence"])
    allowed = {"key", "label", "ring", "value", "display", "share", "over_scale", "reason",
               "note", "breakdown", "status", "colour", "status_word", "rule"} | MEASURE_OWN
    top = set(card) == {"rules_version", "facts", "inputs", "clusters", "independence",
                        "statements", "legend"}
    cluster_keys = {k for c in card["clusters"] for k in c}
    case("9  no composite key at any level; top and cluster keys from an allow-list",
         not found and top and measure_keys <= allowed
         and cluster_keys == {"key", "title", "subtitle", "measures", "centre", "fills"},
         f"found {found} extra {measure_keys - allowed}")

    # 10
    with tempfile.TemporaryDirectory() as tmp:
        bare_card = sc.build_scorecard(RUN, detective=Path(tmp) / "none.json",
                                       convergence=Path(tmp) / "none.json")
    st = dict(statuses(bare_card))
    bare_html = rr.render(bare_card)
    case("10 missing inputs: renders; claims, Detective and Independence not assessed, grey",
         st["claims"] == st["detective"] == "not_assessed"
         and bare_card["independence"]["status"] == "not_assessed"
         and all(m["colour"] == "grey" for c in bare_card["clusters"] for m in c["measures"]
                 if m["key"] in ("claims", "detective"))
         and bare_card["inputs"]["detective"] is None and "not given" in bare_html,
         str(st))

    # 11
    case("11 rings by default",
         'id="band" data-view="rings"' in html and '<div id="rings" class="clusters">' in html
         and '<div id="tiles" class="tiles" hidden>' in html
         and 'data-v="rings" aria-pressed="true"' in html)

    # 12
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for src in (RUN, HUB, TRACES_DIR / "20261201T110546Z-8429"):
            (root / src.name).mkdir()
            for name in COPY_FILES:
                if (src / name).is_file():
                    shutil.copy2(src / name, root / src.name / name)
            shutil.copytree(src / "raw", root / src.name / "raw")  # liveness reads it
        entries, failures = rr.render_all(root)
        page = (root / "reports.html").read_text(encoding="utf-8")
        ids = re.findall(r'<option value="([^"]+)"', page)
        alone = {rid: rr.render(sc.build_scorecard(root / rid)) for rid in ids}
        same = all((root / rid / "report.html").read_text(encoding="utf-8") == alone[rid]
                   for rid in ids)
        targets = all((root / rid / "report.html").is_file() for rid in ids)
        links = re.findall(r'src="([^"]+)"', page)
        case("12 reports page: newest first, targets exist, --all = alone",
             not failures and ids == sorted(ids, reverse=True) and len(ids) == 3 and targets
             and same and links == [f"{ids[0]}/report.html"] and "#" in page,
             f"{ids} {failures} same {same}")

    # 14: live runs only (the API's own response envelope in every raw body), failed marked
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        live_failed = TRACES_DIR / "20261201T104323Z-7310"  # a live ring that hard-failed
        shutil.copytree(live_failed, root / live_failed.name,
                        ignore=shutil.ignore_patterns("report.html"))
        probe = root / "20261202T235959Z-0000"  # newer, so it would sort first if listed
        shutil.copytree(live_failed, probe, ignore=shutil.ignore_patterns("report.html"))
        for f in (probe / "raw").glob("*.json"):  # what a scripted client leaves: no envelope
            raw = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("response"), dict):
                raw["response"] = {"output": raw["response"].get("output", [])}
                f.write_text(json.dumps(raw), encoding="utf-8")
        entries, failures = rr.render_all(root)
        page = (root / "reports.html").read_text(encoding="utf-8")
        listed = re.findall(r'<option value="([^"]+)">([^<]*)</option>', page)
        case("14 live runs only: a probe-style trace excluded, a live failed run listed, marked",
             not failures and [rid for rid, _ in listed] == [live_failed.name]
             and "[FAILED]" in listed[0][1] and not (probe / "report.html").exists()
             and rr.liveness(probe) == "scripted" and rr.liveness(root / live_failed.name)
             == "live",
             f"{listed} {failures}")

    # 15: no absolute path and no home-directory segment in a report or the page
    absolute = {k: Path(v).resolve() for k, v in full.items()}
    abs_html = rr.render(sc.build_scorecard(RUN.resolve(), **absolute))
    home = Path.home()
    leaks = [s for s in (str(home), home.name, str(TRACES_DIR.parent), "detective-replay-")
             if s and s in abs_html]
    leaks += re.findall(r"(?:^|[\s\"'(>=])/(?:Users|home|private|var|tmp|Volumes|opt)/", abs_html)
    leaks += re.findall(r"\b[A-Za-z]:\\[^\s<]", abs_html)  # a Windows drive path
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(RUN, root / RUN.name, ignore=shutil.ignore_patterns("report.html"))
        rr.render_all(root)
        page = (root / "reports.html").read_text(encoding="utf-8")
        leaks += [s for s in (str(home), home.name, str(root)) if s in page]
    case("15 inputs by absolute path: no absolute path, no home-directory segment",
         not leaks and all(f"{p.name} · <code>" in abs_html for p in absolute.values()),
         f"{len(leaks)} leak(s)")

    # 16: the Host's own words when it ended the run
    import html as html_lib
    seen = {}
    for name, run, label in (("direct", DIRECT, "Answered directly by the Host"),
                             ("reframed", REFRAMED, "Reframed by the Host"),
                             ("rejected", REJECTED, "Rejected by the Host")):
        c = sc.build_scorecard(run)
        page = rr.render(c)
        host = c["facts"]["host_answer"]
        answer = page[page.index('<section class="answer">'):page.index("</section>",
                                                                       page.index('<section class="answer">'))]
        seen[name] = (host is not None and host["label"] == label
                      and f"<h2>{label}</h2>" in answer
                      and f'<span class="lead">A:</span>{html_lib.escape(host["text"], quote=True)}'
                      in answer
                      and 'class="chip"' not in answer and "Quality: yours to judge" not in answer
                      and "No Editor answer" not in answer)
    direct_text = sc.load_events(DIRECT)[-1]["payload"]["answer"]
    case("16 the Host's answer or explanation, labelled by outcome, no chip",
         all(seen.values()) and sc.build_scorecard(DIRECT)["facts"]["host_answer"]["text"]
         == direct_text, str(seen))

    # 17: no "None" in the centre
    c = sc.build_scorecard(DIRECT)
    page = rr.render(c)
    centres = [cl["centre"] for cl in c["clusters"]]
    case("17 no topology: the deliberation centre reads not assessed, never None",
         c["facts"]["topology"] is None and centres[2] == ["not assessed", ""]
         and ">None<" not in page and "None" not in " ".join(sum(centres, [])), str(centres))

    # 18: disagreement in the centre; the Challenges measure unchanged
    rows18 = {}
    for name, run in (("5f55", DISAGREES), ("7893", RUN)):
        c = sc.build_scorecard(run)
        m = c["clusters"][2]["measures"][2]
        rows18[name] = (c["clusters"][2]["centre"][0], m["display"], m["status"], m["rule"])
    case("18 the centre counts disagreement; the Challenges measure unchanged",
         rows18["5f55"][0] == "0 challenges · 1 disagrees" and rows18["7893"][0] == "No contest"
         and all(r[1:] == ("No contest", "signal", sc.RULES["challenges"])
                 for r in rows18.values()), str(rows18))

    # 13
    tally: Counter = Counter()
    not_in = Counter()
    lines, failed = [], []
    for d in sorted(TRACES_DIR.iterdir()):
        if not (d / "summary.json").is_file() or not (d / "events.jsonl").is_file():
            continue
        if '"type": "run_complete"' not in (d / "events.jsonl").read_text(encoding="utf-8") \
                and '"type":"run_complete"' not in (d / "events.jsonl").read_text(encoding="utf-8"):
            continue
        try:
            c = sc.build_scorecard(d)
            rr.render(c)
        except Exception as error:  # every failure is listed, none hidden
            failed.append((d.name, repr(error)))
            continue
        s = statuses(c)
        topo = c["facts"]["topology"] or "none"
        tally[topo, tuple(x for _, x in s)] += 1
        for k, x in s:
            if x == "not_in_topology":
                not_in[topo, k] += 1
        lines.append(f"{d.name}\t{topo}\t" + "\t".join(f"{k}={x}" for k, x in s))
    if list_file:
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    topologies = Counter(k[0] for k in tally.elements())
    case("13 every local trace with run_complete renders, both topologies",
         not failed and topologies["token_ring"] > 0 and topologies["hub_and_spoke"] > 0,
         f"{len(failed)} failed: {failed[:3]}")

    for label, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(f"      {detail}")
    print(f"\n5  {five}")
    print(f"\n13 rendered {len(lines)} runs with run_complete · {len(failed)} failures")
    for (topo, pattern), n in sorted(tally.items(), key=lambda x: (-x[1], str(x[0]))):
        print(f"   {n:>5}  {topo:<14} " + " ".join(pattern))
    print("   not in this topology: " + ", ".join(f"{t} {k} ×{n}" for (t, k), n in
                                                   sorted(not_in.items())))
    ok = all(c for _, c, _ in rows)
    print(f"\n{len(rows)} cases · all checks {'passed' if ok else 'FAILED'} · 0 model calls")
    return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--list", type=Path, default=None)
    args = parser.parse_args()
    sys.exit(offline(args.list))
