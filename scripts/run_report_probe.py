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
     7  the Detective is never green; 0 and 0 reads "nothing found" and the catch-rate line;
        the line is "caught 11 of 12" for 747f692e (7b.2 stage 2) and gone for bdea4e7d
     8  Groundedness at its edges; no model pass → not assessed, grey
     9  no composite: no key at any level names or acts as an overall score, total or grade
    10  missing inputs: a report renders, and each dependent measure reads not assessed, grey
    11  what to look at, the rings, then one list: thirteen rows in four groups, every one closed, and no
        switch, tiles or strip (P10-J)
    12  the reports page: newest first, every target exists, --all byte-identical to alone
    14  live runs only: a probe-style trace is excluded; a live failed run is listed, marked
    15  inputs given by absolute path: no absolute path or home-directory segment in the HTML
    16  a run the Host ended itself shows the Host's words, led "A:", labelled by its outcome
        (answered directly, reframed, rejected), with no disposition chip
    17  a run with no topology: the deliberation centre is a dash over "no debate", never "None"; the
        evidence centre's label is "claims grounded" (7b.2), never "claims traced"
    18  the deliberation centre counts disagreement: 5f55 → "1" over "contest raised"; 7893 → "0" over
        "contests raised" (P10-J); the Challenges measure itself is unchanged

6f.5c: the deliberation record
    19  every turn appears: 7893 and 5f55 hold one block per contributed turn (16 each), each
        block's position exactly the turn's recorded position
    20  the view stays out: a run whose view answer is non-empty never shows its text
    21  private is labelled: every Oracle exchange sits in its own figure's turn, labelled
    22  escaped: a position holding <script> and & renders as text, with no new element
    23  hub-and-spoke (0fe6): four contributions with their insufficiency blocks, no rounds
    24  a run that ended at the Host (2298): the Host block only, no empty Choir or Editor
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
from scripts.skip import Skip, absent, check_tally, closing, tally, verdict  # 8a: history SKIPs

RUN = TRACES_DIR / "20261201T133231Z-7893"
REPLAY_61 = TRACES_DIR / "detective-replay-20261201T174103297161Z"
RESCORE = TRACES_DIR / "detective-replay-20261201T181833064320Z" / "rescore.json"
DET = REPLAY_61 / "20261201T133231Z-7893.detective.json"
CONV = REPLAY_61 / "20261201T133231Z-7893.convergence.json"
HUB = TRACES_DIR / "20261130T150207Z-0fe6"
FULL = dict(detective=DET, convergence=CONV, model_pass=RESCORE)  # paths only: nothing read here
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
               "disagrees",
               # P10-J: what the report's words are made from
               "items", "ledger_version", "parts", "hard_items", "soft_items", "turns", "pass_status",
               "catch"}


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
    """Each case reads the historical traces it uses itself, inside the case: a case whose trace
    is absent SKIPs, naming it (8a: a fresh clone has no traces/). Nothing is read at start-up."""
    rows = []  # (label, where, misses): where is a Skip for a historical case whose run is absent
    memo = {}

    def case(label, cond, detail=""):
        rows.append((label, None, [] if cond else [detail or "check failed"]))

    def skipped(label, skip):
        rows.append((label, skip, []))

    def full():
        """7893's scorecard and report with its Detective, convergence and model pass."""
        if "card" not in memo:
            memo["card"] = sc.build_scorecard(RUN, **FULL)
            memo["html"] = rr.render(memo["card"])
        return memo["card"], memo["html"]

    FULL_PATHS = (RUN, DET, CONV, RESCORE)
    five = None

    # 1
    if s := absent(*FULL_PATHS):
        skipped("1  deterministic: two renders byte-identical", s)
    else:
        card, html = full()
        case("1  deterministic: two renders byte-identical",
             html == rr.render(sc.build_scorecard(RUN, **FULL))
             and rr.render(sc.build_scorecard(RUN)) == rr.render(sc.build_scorecard(RUN)))

    # 2
    if s := absent(*FULL_PATHS, HUB):
        skipped("2  self-contained: no URL, no src= or href=", s)
    else:
        card, html = full()
        bad = re.findall(r"https?://|\b(?:src|href)\s*=", html)
        bare = rr.render(sc.build_scorecard(HUB))
        case("2  self-contained: no URL, no src= or href=",
             not bad and not re.findall(r"https?://|\b(?:src|href)\s*=", bare), str(bad[:3]))

    # 3
    edges = {0.2: "green", 0.2001: "amber", 0.3: "amber", 0.3001: "red", 0.0: "green"}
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
    if s := absent(*FULL_PATHS):
        skipped("5  machine time excludes waiting (7893)", s)
    else:
        card, html = full()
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
    if s := absent(*FULL_PATHS):
        skipped("6  cost sums; the Detective only with a pass, in its own row", s)
    else:
        card, html = full()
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

    # 7: the pure part runs always; the 7893 display part only with 7893 present
    label7 = ("7  the Detective is never green; 0 and 0 → nothing found + catch-rate line (7b.2: "
              "747f692e caught 11 of 12; bdea4e7d no longer shows a rate)")
    combos = {(h, s): sc.detective_status(h, s) for h in (0, 1, 3) for s in (None, 0, 1, 4)}
    other = sc.catch_line("0" * 64)
    new = sc.catch_line("747f692ee27de73ce6fcfc67178ad81ec1149fbb356066643c5ce4d38e90f82c")
    old = sc.catch_line("bdea4e7db0dff62dbda896481bd883071a5677f7a49f8f22aba421fbc02c7436")
    three = sc.catch_line("e3c383fa8a884b9277b91174e38129cbacbc518778b11f2594244e47fa308d70")
    # P10-J: ledger version 4's, read once
    told = "afbe099131eda129d28025852763eb6224992f6238550b5a4ad89cf5577c7bbd"
    four, rate = sc.catch_line(told), sc.catch_rate(told)
    pure7 = ("green" not in combos.values() and combos[(0, 0)] == "signal"
             and combos[(1, 0)] == "red" and combos[(0, 1)] == "amber"
             and new == "caught 11 of 12 planted (an upper bound)"
             and three == "12 planted leaks, read twice: caught 11, then 12 (an upper bound)"
             and old == "catch rate not tested for this prompt"
             and four == "caught 12 of 12 planted (an upper bound)" and rate == {"caught": [12], "planted": 12}
             and other == "catch rate not tested for this prompt")
    detail7 = f"{three!r} {combos} · new {new!r} · old {old!r}"
    if (s := absent(*FULL_PATHS)) and pure7:
        skipped(label7, Skip(s.reason + " (the pure catch-rate part passed)"))
    elif s:
        case(label7, False, detail7)
    else:
        card, html = full()
        det = next(m for m in card["clusters"][1]["measures"] if m["key"] == "detective")
        case(label7, pure7 and det["status"] == "signal"
             and det["display"] == "nothing found; catch rate not tested for this prompt",
             f"{detail7} · {det['display']}")

    # 8
    g = sc.claims_status
    case("8  Groundedness at its edges; no model pass → not assessed",
         g(8, 0, 2, 0, 0, 0) == "green" and g(8, 0, 1, 0, 1, 0) == "amber"
         and g(5, 0, 5, 0, 0, 0) == "amber"
         and g(499, 0, 501, 0, 0, 0) == "red" and g(0, 0, 0, 0, 0, 0) is None
         and sc.measure_claims(None)["status"] == "not_assessed"
         and sc.measure_claims(None)["colour"] == "grey",
         f"{g(8, 0, 2, 0, 0, 0)} {g(8, 0, 1, 0, 1, 0)} {g(5, 0, 5, 0, 0, 0)} "
         f"{g(499, 0, 501, 0, 0, 0)}")

    # 9
    if s := absent(*FULL_PATHS):
        skipped("9  no composite key at any level; top and cluster keys from an allow-list", s)
    else:
        card, html = full()
        found = [p for d, p, k in keys_at(card) if COMPOSITE.search(k)]
        measure_keys = {k for c in card["clusters"] for m in c["measures"] for k in m} | set(
            card["independence"])
        allowed = {"key", "label", "ring", "value", "display", "share", "over_scale", "reason",
                   "note", "breakdown", "status", "colour", "status_word", "rule"} | MEASURE_OWN
        top = set(card) == {"rules_version", "facts", "inputs", "clusters", "independence",
                            "statements", "legend", "record", "found"}
        cluster_keys = {k for c in card["clusters"] for k in c}
        case("9  no composite key at any level; top and cluster keys from an allow-list",
             not found and top and measure_keys <= allowed
             and cluster_keys == {"key", "title", "subtitle", "measures", "centre", "fills"},
             f"found {found} extra {measure_keys - allowed}")

    # 10
    if s := absent(RUN):
        skipped("10 missing inputs: renders; claims, Detective and Independence not assessed, "
                "grey", s)
    else:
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
             and bare_card["inputs"]["detective"] is None and "Not given" in bare_html,
             str(st))

    # 11
    if s := absent(*FULL_PATHS):
        skipped("11 the top, the rings, one list", s)
    else:
        card, html = full()
        order = [html.index(x) for x in ('<section class="top">', '<div class="rings">', '<h2 class="grp">')]
        case("11 the top, the rings, one list",
             order == sorted(order) and html.count('class="row"') == html.count('aria-expanded="false"') == 13
             and len(re.findall(r'<section class="panel"[^>]* hidden>', html)) == 13
             and html.count('<h2 class="grp">') == 4 and html.count('<figure class="ring">') == 3
             and not re.search(r'class="(?:toggle|tiles?|strip|key)\b', html), str(order))

    # 12
    run_8429 = TRACES_DIR / "20261201T110546Z-8429"
    if s := absent(RUN, HUB, run_8429):
        skipped("12 reports page: newest first, targets exist, --all = alone", s)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for src in (RUN, HUB, run_8429):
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
    live_failed = TRACES_DIR / "20261201T104323Z-7310"  # a live ring that hard-failed
    if s := absent(live_failed):
        skipped("14 live runs only: a probe-style trace excluded, a live failed run listed, "
                "marked", s)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(live_failed, root / live_failed.name,
                            ignore=shutil.ignore_patterns("report.html"))
            probe = root / "20261202T235959Z-0000"  # newer, so it would sort first if listed
            shutil.copytree(live_failed, probe, ignore=shutil.ignore_patterns("report.html"))
            for f in (probe / "raw").glob("*.json"):  # a scripted client leaves no envelope
                raw = json.loads(f.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("response"), dict):
                    raw["response"] = {"output": raw["response"].get("output", [])}
                    f.write_text(json.dumps(raw), encoding="utf-8")
            entries, failures = rr.render_all(root)
            page = (root / "reports.html").read_text(encoding="utf-8")
            listed = re.findall(r'<option value="([^"]+)">([^<]*)</option>', page)
            case("14 live runs only: a probe-style trace excluded, a live failed run listed, "
                 "marked",
                 not failures and [rid for rid, _ in listed] == [live_failed.name]
                 and "[FAILED]" in listed[0][1] and not (probe / "report.html").exists()
                 and rr.liveness(probe) == "scripted" and rr.liveness(root / live_failed.name)
                 == "live",
                 f"{listed} {failures}")

    # 15: no absolute path and no home-directory segment in a report or the page
    if s := absent(*FULL_PATHS):
        skipped("15 inputs by absolute path: no absolute path, no home-directory segment", s)
    else:
        absolute = {k: Path(v).resolve() for k, v in FULL.items()}
        abs_html = rr.render(sc.build_scorecard(RUN.resolve(), **absolute))
        home = Path.home()
        leaks = [x for x in (str(home), home.name, str(TRACES_DIR.parent), "detective-replay-")
                 if x and x in abs_html]
        leaks += re.findall(r"(?:^|[\s\"'(>=])/(?:Users|home|private|var|tmp|Volumes|opt)/",
                            abs_html)
        leaks += re.findall(r"\b[A-Za-z]:\\[^\s<]", abs_html)  # a Windows drive path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(RUN, root / RUN.name, ignore=shutil.ignore_patterns("report.html"))
            rr.render_all(root)
            page = (root / "reports.html").read_text(encoding="utf-8")
            leaks += [x for x in (str(home), home.name, str(root)) if x in page]
        case("15 inputs by absolute path: no absolute path, no home-directory segment",
             not leaks and all(f'<span class="under">{p.name}</span>' in abs_html for p in absolute.values()),
             f"{len(leaks)} leak(s)")

    # 16: the Host's own words when it ended the run
    import html as html_lib
    if s := absent(DIRECT, REFRAMED, REJECTED):
        skipped("16 the Host's answer or explanation, labelled by outcome, no chip", s)
    else:
        seen = {}
        for name, run, label in (("direct", DIRECT, "Answered directly by the Host"),
                                 ("reframed", REFRAMED, "Reframed by the Host"),
                                 ("rejected", REJECTED, "Rejected by the Host")):
            c = sc.build_scorecard(run)
            page = rr.render(c)
            host = c["facts"]["host_answer"]
            start = page.index('<section class="answer">')
            answer = page[start:page.index("</section>", start)]
            escaped = html_lib.escape(host["text"], quote=True) if host else None
            seen[name] = (host is not None and host["label"] == label
                          and f"<h2>{label}</h2>" in answer
                          and f'<span class="lead">A:</span>{escaped}' in answer
                          and 'class="chip"' not in answer
                          and "Quality: yours to judge" not in answer
                          and "No Editor answer" not in answer)
        direct_text = sc.load_events(DIRECT)[-1]["payload"]["answer"]
        case("16 the Host's answer or explanation, labelled by outcome, no chip",
             all(seen.values()) and sc.build_scorecard(DIRECT)["facts"]["host_answer"]["text"]
             == direct_text, str(seen))

    # 17: no "None" in the centre
    if s := absent(DIRECT):
        skipped("17 no topology: the deliberation centre is a dash, never None; the "
                "evidence centre says claims grounded (7b.2)", s)
    else:
        c = sc.build_scorecard(DIRECT)
        page = rr.render(c)
        centres = [cl["centre"] for cl in c["clusters"]]
        case("17 no topology: the deliberation centre is a dash, never None; the "
             "evidence centre says claims grounded (7b.2)",
             c["facts"]["topology"] is None and centres[2] == ["–", "no debate"]
             and centres[1] == ["–", "not assessed"] and "None" not in " ".join(sum(centres, []))
             and sc.evidence_centre({"status": "green", "display": "1 of 1"}) == ["1 of 1", "claims grounded"]
             and "claims traced" not in page, str(centres))

    # 18: disagreement in the centre; the Challenges measure unchanged
    if s := absent(DISAGREES, RUN):
        skipped("18 the centre counts disagreement; the Challenges measure unchanged", s)
    else:
        rows18 = {}
        for name, run in (("5f55", DISAGREES), ("7893", RUN)):
            c = sc.build_scorecard(run)
            m = c["clusters"][2]["measures"][2]
            rows18[name] = (c["clusters"][2]["centre"], m["display"], m["status"], m["rule"])
        case("18 the centre counts disagreement; the Challenges measure unchanged",
             rows18["5f55"][0] == ["1", "contest raised"]
             and rows18["7893"][0] == ["0", "contests raised"]
             and all(r[1:] == ("No contest", "signal", sc.RULES["challenges"])
                     for r in rows18.values()), str(rows18))

    # 19–24: the deliberation record (6f.5c)
    from html.parser import HTMLParser

    class Tags(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags = Counter()

        def handle_starttag(self, tag, attrs):
            self.tags[tag] += 1

    def tags_of(page):
        parser = Tags()
        parser.feed(page)
        return parser.tags

    def blocks(page):
        """Each turn block: (attributes text, inner html)."""
        return re.findall(r'<article class="turn"([^>]*)>(.*?)</article>', page, re.S)

    def attr(attrs, name):
        m = re.search(rf'{name}="([^"]*)"', attrs)
        return m.group(1) if m else None

    def copy_run(src, root, name):
        dest = root / name
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(
            "report.html", "detective.json", "convergence.json", "detective_input.json"))
        return dest

    def edit_events(run_dir, change):
        lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        out = []
        for line in lines:
            ev = json.loads(line)
            change(ev)
            out.append(json.dumps(ev, ensure_ascii=False))
        (run_dir / "events.jsonl").write_text("\n".join(out) + "\n", encoding="utf-8")

    if s := absent(RUN, DISAGREES):
        skipped("19 every contributed turn appears, its position exact (7893, 5f55)", s)
    else:
        found19 = {}
        for run in (RUN, DISAGREES):
            page = rr.render(sc.build_scorecard(run))
            said = {}
            for ev in sc.load_events(run):
                if ev["type"] == "contribution":
                    said[(ev["figure"], "1")] = ev["payload"]["contribution"]["position"]
                elif ev["type"] == "ring_turn":
                    said[(ev["figure"], str(ev["payload"]["round"]))] = \
                        ev["payload"]["turn"]["position"]
            shown = {}
            for attrs, inner in blocks(page):
                if attr(attrs, "data-contributed") != "yes":
                    continue
                m = re.search(r'<dd class="f-position">(.*?)</dd>', inner, re.S)
                shown[(attr(attrs, "data-figure"), attr(attrs, "data-round"))] = (
                    html_lib.unescape(m.group(1)) if m else None)
            found19[run.name] = (len(shown), len(said), shown == said)
        case("19 every contributed turn appears, its position exact (7893, 5f55)",
             all(v == (16, 16, True) for v in found19.values()), str(found19))

    label20 = "20 the view stays out: its text appears nowhere; the record says answered"
    label22 = "22 escaped: <script> and & render as text, no new element"
    if s := absent(DISAGREES):
        skipped(label20, s)
        skipped(label22, s)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret = "VIEW-TEXT-91c2 my own private opinion"
            viewed = copy_run(DISAGREES, root, DISAGREES.name)

            def plant_view(ev):
                if ev["type"] == "user_response" and ev["payload"].get("kind") == "view":
                    ev["payload"]["answer"] = secret
            edit_events(viewed, plant_view)
            page = rr.render(sc.build_scorecard(viewed))
            case(label20,
                 secret not in page and "VIEW-TEXT-91c2" not in page
                 and "<dt>View</dt><dd>answered</dd>" in page, "view text found"
                 if secret in page else "no answered row")

            base = copy_run(DISAGREES, root, "base-" + DISAGREES.name)
            hostile = copy_run(DISAGREES, root, "hostile-" + DISAGREES.name)
            injected = "<script>alert('x')</script> & <b>bold</b>"

            def plant_markup(ev):
                if ev["type"] == "ring_turn" and ev["payload"]["round"] == 2 and \
                        ev["payload"]["seat"] == 1:
                    ev["payload"]["turn"]["position"] = \
                        injected + " " + ev["payload"]["turn"]["position"]
            edit_events(hostile, plant_markup)
            base_page = rr.render(sc.build_scorecard(base))
            hostile_page = rr.render(sc.build_scorecard(hostile))
            case(label22,
                 tags_of(hostile_page) == tags_of(base_page)
                 and html_lib.escape(injected, quote=True) in hostile_page
                 and "<b>bold</b>" not in hostile_page and hostile_page.count("<script") == 1,
                 f"tags differ by {tags_of(hostile_page) - tags_of(base_page)}")

    if s := absent(RUN, HUB):
        skipped("21 every Oracle exchange in its own figure's turn, labelled private", s)
    else:
        seen21 = {}
        for run in (RUN, HUB):
            page = rr.render(sc.build_scorecard(run))
            expected = Counter()
            for ev in sc.load_events(run):
                if ev["type"] in ("oracle_request", "oracle_request_refused"):
                    expected[ev["figure"]] += 1
            got21, labelled = Counter(), True
            for attrs, inner in blocks(page):
                n = len(re.findall(r'<div class="oracle"', inner))
                got21[attr(attrs, "data-figure")] += n
                labelled &= inner.count('<p class="private">private to this figure</p>') == n
            outside = len(re.findall(r'<div class="oracle"', page)) - sum(got21.values())
            seen21[run.name] = (dict(expected) == dict(got21), labelled, outside,
                                sum(got21.values()))
        case("21 every Oracle exchange in its own figure's turn, labelled private",
             all(v[:3] == (True, True, 0) and v[3] > 0 for v in seen21.values()), str(seen21))

    if s := absent(HUB):
        skipped("23 hub-and-spoke: four contributions, insufficiency blocks, no rounds", s)
    else:
        page = rr.render(sc.build_scorecard(HUB))
        insufficient = sum(1 for ev in sc.load_events(HUB) if ev["type"] == "contribution"
                           and ev["payload"]["contribution"]["insufficiency"] is not None)
        hub_blocks = blocks(page)
        case("23 hub-and-spoke: four contributions, insufficiency blocks, no rounds",
             len(hub_blocks) == 4 and all(attr(a, "data-round") is None for a, _ in hub_blocks)
             and 'class="round"' not in page and insufficient > 0
             and page.count("<dt>Insufficiency: looked for</dt>") == insufficient,
             f"{len(hub_blocks)} blocks, insufficient {insufficient}")

    if s := absent(DIRECT):
        skipped("24 a run that ended at the Host: the Host block only", s)
    else:
        page = rr.render(sc.build_scorecard(DIRECT))
        case("24 a run that ended at the Host: the Host block only",
             '<details class="record">' in page and 'class="rec-host"' in page
             and 'class="rec-choir"' not in page and 'class="rec-editor"' not in page
             and '<article class="turn"' not in page)

    # 13: every local trace with run_complete; none at all (a fresh clone) is a SKIP
    tally13: Counter = Counter()
    not_in = Counter()
    lines, failed = [], []
    local = [d for d in sorted(TRACES_DIR.iterdir()) if (d / "summary.json").is_file()
             and (d / "events.jsonl").is_file()] if TRACES_DIR.is_dir() else []
    for d in local:
        text = (d / "events.jsonl").read_text(encoding="utf-8")
        if '"type": "run_complete"' not in text and '"type":"run_complete"' not in text:
            continue
        try:
            c = sc.build_scorecard(d)
            rr.render(c)
        except Exception as error:  # every failure is listed, none hidden
            failed.append((d.name, repr(error)))
            continue
        st13 = statuses(c)
        topo = c["facts"]["topology"] or "none"
        tally13[topo, tuple(x for _, x in st13)] += 1
        for k, x in st13:
            if x == "not_in_topology":
                not_in[topo, k] += 1
        lines.append(f"{d.name}\t{topo}\t" + "\t".join(f"{k}={x}" for k, x in st13))
    if list_file:
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    topologies = Counter(k[0] for k in tally13.elements())
    label13 = "13 every local trace with run_complete renders, both topologies"
    if not lines and not failed:
        skipped(label13, Skip("no local run with run_complete in traces/"))
    else:
        case(label13, not failed and topologies["token_ring"] > 0
             and topologies["hub_and_spoke"] > 0, f"{len(failed)} failed: {failed[:3]}")

    for label, where, misses in rows:
        print(f"{verdict(where, misses)}  {label}"
              + (f"  ·  {where.reason}" if isinstance(where, Skip) else ""))
        for miss in misses:
            print(f"      {miss}")
    if five:
        print(f"\n5  {five}")
    print(f"\n13 rendered {len(lines)} runs with run_complete · {len(failed)} failures")
    for (topo, pattern), n in sorted(tally13.items(), key=lambda x: (-x[1], str(x[0]))):
        print(f"   {n:>5}  {topo:<14} " + " ".join(pattern))
    print("   not in this topology: " + ", ".join(f"{t} {k} ×{n}" for (t, k), n in
                                                   sorted(not_in.items())))
    counts = tally(rows)
    problems = check_tally(rows, counts)  # 8a: a SKIP counted as anything else fails the run
    for problem in problems:
        print(f"FAIL  tally: {problem}")
    print("\n" + closing(len(rows), counts, problems, "0 model calls"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--list", type=Path, default=None)
    args = parser.parse_args()
    sys.exit(offline(args.list))
