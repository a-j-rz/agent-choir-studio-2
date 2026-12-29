"""The run report's acceptance tests (6f.4), offline. No model calls.

    python -m scripts.run_report_probe --offline [--list FILE] [--keep]

It makes its own runs first (P11-A F3), through the real deliberation_run on choir_probe's fakes and
ring_run_probe's ring client, in a temporary folder (scripts.offline_traces), never traces/. Each
run is scripted to carry what its cases test; the Detective, convergence and model-pass inputs the
report reads are the runs' own, made by the real Detective step on the fake model. Every run is in
arm D0 (no dossier), so none needs a corpus's files: the probe runs on a fresh clone.

    ring       token-ring, interactive: three rounds; one `disagrees` stance and no challenge;
               Oracle exchanges; two waits for the asker (the correction boundary, the view)
    hub        hub-and-spoke: four contributions, one of them insufficient
    direct     the Host answered directly          reframed   the Host reframed the question
    rejected   the Host rejected it, with a scripted body (a host_probe-style trace, never listed)
    failed     token-ring, the Editor refused (a 400): failed; three rounds, no stance
    moves      token-ring (P11-A_15b): every kind of move, registered by the real ring: a question and a
               challenge to Marcus; his answer, withdrawal, stance, question, challenge and response; their close
    replayed   hub-and-spoke whose own Detective call was refused (a 400): no Detective round trip in
               the run; its model pass is then made the way a replay makes one
               (scripts.detective.model_pass, the real Detective call on the fake model)
Every run but `rejected` is live-style: each round trip's body carries the API's envelope, so the
reports page lists it. Generated runs are rendered while the fakes are installed (the model pass's
input is compiled again from the fake chunks); then the fakes come off for the historical cases and
for the local traces of case 13, which are read where they are and never written inside: --all is
exercised on copies in a temporary folder. --list writes test 13's per-run statuses (every local run
with run_complete) to FILE.

     1  deterministic: the same inputs give byte-identical HTML
     2  self-contained: no http(s)://, no src= or href= to another file
     3  the cost rule at its edges, and the ring share (cost / 0.50, capped, "over scale")
     4  time is never coloured: Signal at 1 s and 10,000 s; 10,000 s fills the ring, over scale
     5  machine time excludes waiting, on 20261201T133231Z-7893 (figures printed); history
     5g the same on the generated ring: two waits, machine = duration − waiting
     6  cost sums: the run's total equals its calls' cost; a Detective call made in the run is
        one of them, with or without its report; a replayed pass is added only when given, in its
        own row
     7  the Detective is never green; 0 and 0 reads "nothing found" and the catch-rate line;
        the line is "caught 11 of 12" for 747f692e (7b.2 stage 2) and gone for bdea4e7d; 7893's
        display (history)
     7g the generated ring's Detective: signal, "nothing found; " and its own prompt's catch line
     8  Groundedness at its edges; no model pass → not assessed, grey
     9  no composite: no key at any level names or acts as an overall score, total or grade
    10  missing inputs: a report renders, and each dependent measure reads not assessed, grey
    11  what to look at, the rings, then one list: thirteen rows in four groups, every one closed, and no
        switch, tiles or strip (P10-J)
    12  the reports page: newest first, every target exists, --all byte-identical to alone
    14  live runs only: a probe-style trace is excluded; a live failed run is listed, marked
    15  inputs given by absolute path: no absolute path or home-directory segment in the HTML (the home's
        name matched as a path segment only: P11-A_02, a home named root is not CSS's :root)
    16  a run the Host ended itself shows the Host's words, led "A:", labelled by its outcome
        (answered directly, reframed, rejected), with no disposition chip
    17  a run with no topology: the deliberation centre is a dash over "no debate", never "None"; the
        evidence centre's label is "claims grounded" (7b.2), never "claims traced"
    18  the deliberation centre counts disagreement: one disagrees stance → "1" over "contest
        raised"; none → "0" over "contests raised" (P10-J); the Challenges measure itself unchanged

6f.5c: the deliberation record
    19  every turn appears: one block per contributed turn (ring and hub), each block's position
        exactly the turn's recorded position
    20  the view stays out: a run whose view answer is non-empty never shows its text
    21  private is labelled: every Oracle exchange sits in its own figure's turn, labelled
    21b (Phase 13) the requests to the Oracle in words nobody had shown the figure: a line under each, in its
        own figure's turn, and one line with the Detective's row
    22  escaped: a position holding <script> and & renders as text, with no new element
    23  hub-and-spoke: four contributions with their insufficiency blocks, no rounds
    24  a run that ended at the Host: the Host block only, no empty Choir or Editor

P11-A_15b: a turn reads in order (the `moves` run)
    25  each turn's position comes before its moves; Marcus's six in the page's order: the answer, withdrawals,
        stances, the question, challenges, challenge moves
    26  in each move the quote, then the reply
    27  a question or challenge named by id reads in words (whose, which round); no c… or q… id where a turn
        holds it; every move registered by the ring
    28  a move names every figure by name, never by id
    13  every generated run renders, then every local trace with run_complete; both topologies
        (met by the generated runs: the result does not depend on what is in traces/)

     0  the generated runs: each ended as it was scripted to (complete, or failed for `failed`)

Cases 5 and 7's display part are about one historical run and SKIP when it is absent (8a); every
other case runs on the generated runs and never skips. A crash while the runs are made or read is a
failing case, named, never a traceback.
"""

import argparse
import asyncio
from collections import Counter
from functools import partial
import html as html_lib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace

import openai

from choir import scorecard as sc
from choir.oracle_origin import unshown
from choir.deliberation import deliberation_run
from core import pause
import core.llm as llm
from core.runner import relay
from core.trace import TRACES_DIR
from scripts import offline_traces, run_report as rr
import scripts.choir_probe as probe
from scripts.offline_traces import run_folder
import scripts.ring_run_probe as rrp
from scripts.skip import Skip, absent, check_tally, closing, tally, verdict  # 8a: history SKIPs

RUN = TRACES_DIR / "20261201T133231Z-7893"
REPLAY_61 = TRACES_DIR / "detective-replay-20261201T174103297161Z"
RESCORE = TRACES_DIR / "detective-replay-20261201T181833064320Z" / "rescore.json"
DET = REPLAY_61 / "20261201T133231Z-7893.detective.json"
CONV = REPLAY_61 / "20261201T133231Z-7893.convergence.json"
FULL = dict(detective=DET, convergence=CONV, model_pass=RESCORE)  # paths only: nothing read here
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
               # ledger version 3 on: the claims measure's two classes counted beside Groundedness,
               # never in it (scorecard BESIDE). 7893's version 2 pass never had them (P11-A).
               "beside",
               # P10-J: what the report's words are made from
               "items", "ledger_version", "parts", "hard_items", "soft_items", "turns", "pass_status",
               "catch"}

# ---------------------------------------------------------------- the generated runs (P11-A F3)

A, B, C, D = probe.CAST
WAIT_S = 0.3  # how long the scripted asker takes to answer each pause: the waits case 5g reads
VIEW_SECRET = "VIEW-TEXT-91c2 my own private opinion"  # the ring's view answer (case 20)
DISAGREES = {"to": A, "relation": "disagrees", "quote": rrp.QUOTE_1}  # A's round 1 words
# P11-A_15b: every kind of move, registered by the real ring. Round 2 seats B C D A: Plato (seat 1) asks Marcus a
# question (q2.1) and challenges him (c2.1.1); Marcus (seat 4) answers it, withdraws, builds on Douglass, asks
# Darwin, challenges Plato and responds to c2.1.1. Round 3 seats C D A B: Plato closes c2.1.1.
EVERY_MOVE = {
    (2, B): [[probe.message(rrp.turn(B, 2, ("new_argument",), question={
        "to": A, "text": "What governs the mind when judgement fails?", "quote": rrp.QUOTE_1, "from_challenge": None},
        challenges=[{"to": A, "claim": "Judgement alone cannot govern the mind.", "quote": "what is in your power"}]))]],
    (2, A): [[probe.message(rrp.turn(A, 2, ("refined_position",),
        answer={"question_id": "q2.1", "text": "Habit governs it, until judgement returns."},
        change_reasons=[{"kind": "another_figures_argument", "ref": B, "detail": "Plato's question."}],
        withdrawals=[{"quote": rrp.QUOTE_1}],
        stances=[{"to": C, "relation": "builds_on", "quote": "judging what is in your power"}],
        question={"to": D, "text": "Is a habit a judgement?", "quote": "what is in your", "from_challenge": None},
        challenges=[{"to": B, "claim": "A question is not yet an argument.", "quote": "that judgement governs"}],
        challenge_moves=[{"challenge_id": "c2.1.1", "move": "respond"}]))]],
    (3, B): [[probe.message(rrp.turn(B, 3, ("new_argument",),
        challenge_moves=[{"challenge_id": "c2.1.1", "move": "close"}]))]]}
TRIAGES = {
    "direct": {**probe.TRIAGE, "outcome": "answer_directly", "canonical_question": None,
               "answer_criterion": None, "factual_posture": None,
               "direct_answer": "Judge only what is in your power, and let the rest go."},
    "reframed": {**probe.TRIAGE, "outcome": "reframe_or_reject", "canonical_question": None,
                 "answer_criterion": None, "factual_posture": None,
                 "explanation": "The question asks for a rule where it needs a practice.",
                 "suggested_question": "What daily practice helps a person govern their mind?"},
    "rejected": {**probe.TRIAGE, "outcome": "reframe_or_reject", "canonical_question": None,
                 "answer_criterion": None, "factual_posture": None,
                 "explanation": "No reasoning from these texts can settle that question."}}


class Client:
    """ring_run_probe's ring client (which hands the rest to choir_probe's fakes), with the Host's
    triage replaced where a run says, and each body given the API's envelope unless the run is
    scripted-style."""

    def __init__(self):
        self.triage, self.envelope, self.n = None, True, 0

    async def create(self, **request):
        if request["text"]["format"]["name"] == "host_triage" and self.triage is not None:
            raw = probe.FakeRaw({"output": [probe.message(self.triage)]}, request)
        else:
            raw = await rrp.SCRIPT.create(**request)
        if not self.envelope:
            return raw
        self.n += 1
        return probe.FakeRaw({"object": "response", "id": f"resp_probe{self.n:04d}",
                              **raw._body}, request)


CLIENT = Client()


async def make(label, scenario, ring=None, triage=None, envelope=True, interactive=False):
    """One generated run through deliberation_run; its folder. An interactive run's pauses are
    answered after WAIT_S each: the boundary accepted, the view given VIEW_SECRET."""
    probe.SCENARIO = scenario  # choir_probe's fake client reads its module's SCENARIO
    rrp.SCRIPT.reset(ring)
    CLIENT.triage, CLIENT.envelope = triage, envelope
    answers = {"correction": {"accept": True}, "view": VIEW_SECRET, "clarify": "probe"}

    async def answer(event):
        await asyncio.sleep(WAIT_S)
        kind = event.payload["kind"]
        pause.respond(event.run_id, kind, answers[kind], via="scripted")
    events, pending = [], []
    try:
        async for event in relay(partial(deliberation_run, question=probe.QUESTION,
                                         interactive=interactive, arm="D0"),
                                 f"run_report_probe: {label}", render=lambda e: e):
            events.append(event)
            if event.type == "awaiting_user":
                pending.append(asyncio.create_task(answer(event)))
    except Exception:  # noqa: BLE001 — the failed run fails on purpose; its trace is the point
        pass
    finally:
        CLIENT.triage, CLIENT.envelope = None, True
    await asyncio.gather(*pending)
    run_dir = run_folder(events[0].run_id)
    for _ in range(50):
        if (run_dir / "summary.json").exists():
            break
        await asyncio.sleep(0.02)
    return run_dir


async def generate() -> dict[str, Path]:
    ring = rrp.RING_SCORES
    return {
        "ring": await make("ring", probe.Scenario(scores=ring), interactive=True, ring={
            (2, B): [[probe.message(rrp.turn(B, 2, ("new_argument",), stances=[DISAGREES]))]]}),
        "hub": await make("hub", probe.Scenario(figure={D: "insufficient_no_search"})),
        "direct": await make("direct", probe.Scenario(), triage=TRIAGES["direct"]),
        "reframed": await make("reframed", probe.Scenario(), triage=TRIAGES["reframed"]),
        "rejected": await make("rejected", probe.Scenario(), triage=TRIAGES["rejected"],
                               envelope=False),
        "failed": await make("failed", probe.Scenario(scores=ring, errors={("editor", 1): [
            refused()]}), ring={(2, B): [[probe.message(rrp.turn(B, 2, ("new_argument",)))]]}),
        "replayed": await make("replayed", probe.Scenario(errors={("detective", 1): [refused()]})),
        "moves": await make("moves", probe.Scenario(scores=ring), ring=EVERY_MOVE),
    }


def refused():
    return openai.BadRequestError("probe 400", response=probe.httpx2.Response(
        400, request=probe.REQUEST), body=None)


async def replay_pass(run: Path) -> Path:
    """A model pass made the way scripts.detective --model-pass makes one, on the fake model: the
    run's input compiled, the real Detective call in a run of its own, the report written beside.
    Returns the report's path, which build_scorecard takes as model_pass."""
    from choir import detective
    from choir.detective_model import ledger_input
    from scripts import detective as replay
    out = offline_traces.root() / "detective-replay-generated"
    out.mkdir(exist_ok=True)
    data = ledger_input(run)
    section = await replay.model_pass(out, run, data)
    report = detective.build_report(run, section)
    return replay.write_replay(out, run, "detective", report, detective.serialise(report))


# ---------------------------------------------------------------- reading a report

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


def copy_core(src, root):
    """The files a report reads, and raw/ (liveness reads it): as case 12 has always copied."""
    (root / src.name).mkdir()
    for name in COPY_FILES:
        if (src / name).is_file():
            shutil.copy2(src / name, root / src.name / name)
    shutil.copytree(src / "raw", root / src.name / "raw")


def edit_events(run_dir, change):
    lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines:
        ev = json.loads(line)
        change(ev)
        out.append(json.dumps(ev, ensure_ascii=False))
    (run_dir / "events.jsonl").write_text("\n".join(out) + "\n", encoding="utf-8")


def said_turns(run):
    """(figure, round) → the position each contributed turn recorded."""
    said = {}
    for ev in sc.load_events(run):
        if ev["type"] == "contribution":
            said[(ev["figure"], "1")] = ev["payload"]["contribution"]["position"]
        elif ev["type"] == "ring_turn":
            said[(ev["figure"], str(ev["payload"]["round"]))] = ev["payload"]["turn"]["position"]
    return said


def shown_turns(page):
    shown = {}
    for attrs, inner in blocks(page):
        if attr(attrs, "data-contributed") != "yes":
            continue
        m = re.search(r'<dd class="f-position">(.*?)</dd>', inner, re.S)
        shown[(attr(attrs, "data-figure"), attr(attrs, "data-round") or "1")] = (
            html_lib.unescape(m.group(1)) if m else None)
    return shown


def oracle_placement(run, page):
    """(every exchange in its own figure's turn, every one labelled, how many outside, how many)."""
    expected = Counter(ev["figure"] for ev in sc.load_events(run)
                       if ev["type"] in ("oracle_request", "oracle_request_refused"))
    got, labelled = Counter(), True
    for attrs, inner in blocks(page):
        n = len(re.findall(r'<div class="oracle"', inner))
        got[attr(attrs, "data-figure")] += n
        labelled &= inner.count('<p class="private">private to this figure</p>') == n
    outside = len(re.findall(r'<div class="oracle"', page)) - sum(got.values())
    return +expected == +got, labelled, outside, sum(got.values())  # +: a figure with none


# ---------------------------------------------------------------- the cases

def generated_cases(gen: dict[str, Path], case) -> list[tuple[str, Path]]:
    """Every mechanism case, on the generated runs. Returns case 13's renders [(name, error)]."""
    ring, hub, direct, failed = gen["ring"], gen["hub"], gen["direct"], gen["failed"]
    card = sc.build_scorecard(ring)  # its own detective.json, convergence.json and model pass
    html = rr.render(card)
    with tempfile.TemporaryDirectory() as tmp:
        none = Path(tmp) / "none.json"
        plain_card = sc.build_scorecard(ring, detective=none, convergence=none)
    hub_html = rr.render(sc.build_scorecard(hub))

    # 1
    with tempfile.TemporaryDirectory() as tmp:
        none = Path(tmp) / "none.json"
        plain = [rr.render(sc.build_scorecard(ring, detective=none, convergence=none))
                 for _ in range(2)]
    case("1  deterministic: two renders byte-identical",
         html == rr.render(sc.build_scorecard(ring)) and plain[0] == plain[1])

    # 2
    bad = re.findall(r"https?://|\b(?:src|href)\s*=", html)
    case("2  self-contained: no URL, no src= or href=",
         not bad and not re.findall(r"https?://|\b(?:src|href)\s*=", hub_html), str(bad[:3]))

    # 5g
    t = next(m for m in card["clusters"][0]["measures"] if m["key"] == "time")
    ws = [(w["kind"], w["seconds"]) for w in t["waits"]]
    case("5g machine time excludes waiting (generated ring: two waits)",
         [k for k, _ in ws] == ["correction", "view"] and all(s >= WAIT_S * 0.9 for _, s in ws)
         and abs(t["waiting_s"] - sum(s for _, s in ws)) < 1e-6
         and abs(t["value"] - (t["duration_s"] - t["waiting_s"])) < 1e-6
         and t["value"] < t["duration_s"],
         f"duration {t['duration_s']} waits {ws} machine {t['value']}")

    # 6: the ring called its Detective itself; the replayed run's pass is given from outside
    def cost_of(c):
        m = next(m for m in c["clusters"][0]["measures"] if m["key"] == "cost")
        return m, [r for r in m["breakdown"]["rows"] if r[0].startswith("Detective")]

    def trips(run, detective):
        return sum(e["payload"]["est_cost_usd"] for e in sc.load_events(run)
                   if e["type"] == "round_trip" and (e["role"] == "detective") == detective)
    events = sc.load_events(ring)
    own, own_rows = cost_of(card)
    own_plain, _ = cost_of(plain_card)
    replayed = gen["replayed"]
    given, given_rows = cost_of(sc.build_scorecard(replayed, model_pass=gen["replay_pass"]))
    bare, bare_rows = cost_of(sc.build_scorecard(replayed))
    calls = trips(replayed, False)
    case("6  cost sums; a Detective call in the run is one of them; a replayed pass only when "
         "given, in its own row",
         trips(ring, True) > 0 and own["value"] == own_plain["value"]
         == round(trips(ring, False) + trips(ring, True), 8)
         and own["detective_cost_usd"] == own_plain["detective_cost_usd"] == trips(ring, True)
         and len(own_rows) == 1 and own_rows[0][2].endswith("in this run")
         and trips(replayed, True) == 0 and abs(bare["value"] - round(calls, 8)) < 1e-9
         and bare["detective_cost_usd"] is None and bare_rows[0][1] == "—"
         and given["detective_cost_usd"] > 0
         and abs(given["value"] - round(calls + given["detective_cost_usd"], 8)) < 1e-9
         and len(given_rows) == 1 and given_rows[0][0].endswith("replayed)")
         and given_rows[0][1] == f"${given['detective_cost_usd']:.6f}",
         f"ring {own['value']} / {own_plain['value']} rows {own_rows} · replayed calls {calls} "
         f"bare {bare['value']} {bare_rows} given {given['value']} {given_rows}")

    # 7g
    det = next(m for m in card["clusters"][1]["measures"] if m["key"] == "detective")
    prompt = json.loads((ring / "detective.json").read_text())["model_pass"].get("prompt_sha256")
    case("7g the generated ring's Detective: signal, nothing found, its prompt's catch line",
         det["status"] == "signal" and det["display"] == "nothing found; " + sc.catch_line(prompt),
         f"{det['status']} {det['display']!r}")

    # 9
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
    st = dict(statuses(plain_card))
    bare_html = rr.render(plain_card)
    case("10 missing inputs: renders; claims, Detective and Independence not assessed, grey",
         st["claims"] == st["detective"] == "not_assessed"
         and plain_card["independence"]["status"] == "not_assessed"
         and all(m["colour"] == "grey" for c in plain_card["clusters"] for m in c["measures"]
                 if m["key"] in ("claims", "detective"))
         and plain_card["inputs"]["detective"] is None and "Not given" in bare_html, str(st))

    # 11
    order = [html.index(x) for x in ('<section class="top">', '<div class="rings">',
                                     '<h2 class="grp">')]
    case("11 the top, the rings, one list",
         order == sorted(order)
         and html.count('class="row"') == html.count('aria-expanded="false"') == 13
         and len(re.findall(r'<section class="panel"[^>]* hidden>', html)) == 13
         and html.count('<h2 class="grp">') == 4 and html.count('<figure class="ring">') == 3
         and not re.search(r'class="(?:toggle|tiles?|strip|key)\b', html), str(order))

    # 12
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for src in (ring, hub, failed):
            copy_core(src, root)
        _, failures = rr.render_all(root)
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

    # 14
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for src in (failed, gen["rejected"]):
            shutil.copytree(src, root / src.name, ignore=shutil.ignore_patterns("report.html"))
        _, failures = rr.render_all(root)
        page = (root / "reports.html").read_text(encoding="utf-8")
        listed = re.findall(r'<option value="([^"]+)">([^<]*)</option>', page)
        rejected = root / gen["rejected"].name
        case("14 live runs only: a probe-style trace excluded, a live failed run listed, marked",
             not failures and [rid for rid, _ in listed] == [failed.name]
             and "[FAILED]" in listed[0][1] and not (rejected / "report.html").exists()
             and rr.liveness(rejected) == "scripted" and rr.liveness(root / failed.name) == "live",
             f"{listed} {failures}")

    # 15
    def segment(name, text):
        """Each place the home directory's name stands as a path segment: after a / or a backslash, and
        before another, or the end of the path. A bare substring found CSS's :root on a machine whose
        home is /root."""
        return re.findall(rf"[/\\]{re.escape(name)}(?=[/\\]|$|[\s\"'<>)])", text, re.M) if name else []

    absolute = {"detective": (ring / "detective.json").resolve(),
                "convergence": (ring / "convergence.json").resolve(),
                "model_pass": (ring / "detective.json").resolve()}
    abs_html = rr.render(sc.build_scorecard(ring.resolve(), **absolute))
    home = Path.home()
    leaks = [x for x in (str(home), str(ring.parent), str(TRACES_DIR.parent)) if x and x in abs_html]
    leaks += segment(home.name, abs_html)  # P11-A_02 (S6): as a path segment, so CSS's :root is not a home
    leaks += re.findall(r"(?:^|[\s\"'(>=])/(?:Users|home|private|var|tmp|Volumes|opt)/", abs_html)
    leaks += re.findall(r"\b[A-Za-z]:\\[^\s<]", abs_html)  # a Windows drive path
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(ring, root / ring.name, ignore=shutil.ignore_patterns("report.html"))
        rr.render_all(root)
        page = (root / "reports.html").read_text(encoding="utf-8")
        leaks += [x for x in (str(home), str(root)) if x in page] + segment(home.name, page)
    case("15 inputs by absolute path: no absolute path, no home-directory segment",
         not leaks and all(f'<span class="under">{p.name}</span>' in abs_html
                           for p in absolute.values()), f"{len(leaks)} leak(s)")

    # 16
    seen = {}
    for name, label in (("direct", "Answered directly by the Host"),
                        ("reframed", "Reframed by the Host"), ("rejected", "Rejected by the Host")):
        c = sc.build_scorecard(gen[name])
        page = rr.render(c)
        host = c["facts"]["host_answer"]
        start = page.index('<section class="answer">')
        answer = page[start:page.index("</section>", start)]
        escaped = html_lib.escape(host["text"], quote=True) if host else None
        want = (TRIAGES[name]["direct_answer"] if name == "direct"
                else TRIAGES[name]["explanation"])
        seen[name] = (host is not None and host["label"] == label and host["text"] == want
                      and f"<h2>{label}</h2>" in answer
                      and f'<span class="lead">A:</span>{escaped}' in answer
                      and 'class="chip"' not in answer
                      and "Quality: yours to judge" not in answer
                      and "No Editor answer" not in answer)
    case("16 the Host's answer or explanation, labelled by outcome, no chip",
         all(seen.values()), str(seen))

    # 17
    c = sc.build_scorecard(direct)
    page = rr.render(c)
    centres = [cl["centre"] for cl in c["clusters"]]
    case("17 no topology: the deliberation centre is a dash, never None; the evidence centre "
         "says claims grounded (7b.2)",
         c["facts"]["topology"] is None and centres[2] == ["–", "no debate"]
         and centres[1] == ["–", "not assessed"] and "None" not in " ".join(sum(centres, []))
         and sc.evidence_centre({"status": "green", "display": "1 of 1"})
         == ["1 of 1", "claims grounded"] and "claims traced" not in page, str(centres))

    # 18
    rows18 = {}
    for name, run in (("one disagrees", ring), ("none", failed)):
        c = sc.build_scorecard(run)
        m = c["clusters"][2]["measures"][2]
        rows18[name] = (c["clusters"][2]["centre"], m["display"], m["status"], m["rule"])
    case("18 the centre counts disagreement; the Challenges measure unchanged",
         rows18["one disagrees"][0] == ["1", "contest raised"]
         and rows18["none"][0] == ["0", "contests raised"]
         and all(r[1:] == ("No contest", "signal", sc.RULES["challenges"])
                 for r in rows18.values()), str(rows18))

    # 19
    found19 = {}
    for name, run, page in (("ring", ring, html), ("hub", hub, hub_html)):
        said, shown = said_turns(run), shown_turns(page)
        found19[name] = (len(shown), len(said), shown == said)
    case("19 every contributed turn appears, its position exact (ring, hub)",
         found19["ring"][1] == 12 and found19["hub"][1] == 4
         and all(n == m and same for n, m, same in found19.values()), str(found19))

    # 20
    case("20 the view stays out: its text appears nowhere; the record says answered",
         VIEW_SECRET not in html and "VIEW-TEXT-91c2" not in html
         and "<dt>View</dt><dd>answered</dd>" in html
         and any(e["type"] == "user_response" and e["payload"].get("answer") == VIEW_SECRET
                 for e in events),
         "view text found" if "VIEW-TEXT-91c2" in html else "no answered row, or no view given")

    # 21
    seen21 = {name: oracle_placement(run, page)
              for name, run, page in (("ring", ring, html), ("hub", hub, hub_html))}
    case("21 every Oracle exchange in its own figure's turn, labelled private",
         all(v[:3] == (True, True, 0) and v[3] > 0 for v in seen21.values()), str(seen21))

    # 21b
    lines = {}
    for name, run, page in (("ring", ring, html), ("hub", hub, hub_html)):
        want = sorted((r["figure"], f"Nobody had shown it: “{', '.join(r['missing'])}”.")
                      for r in unshown(sc.load_events(run), run))
        got = sorted((attr(a, "data-figure"), html_lib.unescape(x)) for a, inner in blocks(page)
                     for x in re.findall(r"Nobody had shown it: “[^”]*”[.]", inner))
        lead = f"{len(want)} request{'' if len(want) == 1 else 's'} to the Oracle used words nobody had shown the figure."
        m = next(m for c in sc.build_scorecard(run)["clusters"] for m in c["measures"] if m["key"] == "detective")
        counted = json.loads((run / "detective.json").read_text(encoding="utf-8"))
        lines[name] = (got == want and bool(want) and page.count(lead) == 1,
                       m["soft"] == counted["model_pass"].get("soft_count") and m["hard"] == counted["run_level"][
                           "hard_findings"], len(want))
    case("21b requests in words nobody had shown: said under each, and once with the Detective's row",
         all(v[:2] == (True, True) for v in lines.values()), str(lines))

    # 22
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        base = copy_run(ring, root, "base-" + ring.name)
        hostile = copy_run(ring, root, "hostile-" + ring.name)
        injected = "<script>alert('x')</script> & <b>bold</b>"

        def plant_markup(ev):
            if ev["type"] == "ring_turn" and ev["payload"]["round"] == 2 and \
                    ev["payload"]["seat"] == 1:
                ev["payload"]["turn"]["position"] = \
                    injected + " " + ev["payload"]["turn"]["position"]
        edit_events(hostile, plant_markup)
        base_page = rr.render(sc.build_scorecard(base))
        hostile_page = rr.render(sc.build_scorecard(hostile))
        case("22 escaped: <script> and & render as text, no new element",
             tags_of(hostile_page) == tags_of(base_page)
             and html_lib.escape(injected, quote=True) in hostile_page
             and "<b>bold</b>" not in hostile_page and hostile_page.count("<script") == 1,
             f"tags differ by {tags_of(hostile_page) - tags_of(base_page)}")

    # 23
    insufficient = sum(1 for ev in sc.load_events(hub) if ev["type"] == "contribution"
                       and ev["payload"]["contribution"]["insufficiency"] is not None)
    hub_blocks = blocks(hub_html)
    case("23 hub-and-spoke: four contributions, insufficiency blocks, no rounds",
         len(hub_blocks) == 4 and all(attr(a, "data-round") is None for a, _ in hub_blocks)
         and 'class="round"' not in hub_html and insufficient > 0
         and hub_html.count("<dt>Insufficiency: looked for</dt>") == insufficient,
         f"{len(hub_blocks)} blocks, insufficient {insufficient}")

    # 24
    page = rr.render(sc.build_scorecard(direct))
    case("24 a run that ended at the Host: the Host block only",
         '<details class="record">' in page and 'class="rec-host"' in page
         and 'class="rec-choir"' not in page and 'class="rec-editor"' not in page
         and '<article class="turn"' not in page)

    # 25 to 28 (P11-A_15b): a turn reads in order, on the run with every kind of move
    moves_page = rr.render(sc.build_scorecard(gen["moves"]))
    turns = [(attr(a, "data-figure"), attr(a, "data-round"), inner) for a, inner in blocks(moves_page)]
    mine = re.findall(r'<div class="move">(.*?)</div>', moves_page, re.S)
    text = [re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]*>", " ", x))) for x in mine]  # one space between words
    heads = {(f, r): [html_lib.unescape(re.sub(r"<[^>]*>", "", h)) for h in re.findall(r'<p class="mv-head">(.*?)</p>', inner)]
             for f, r, inner in turns}
    want = ["Answers the question from", "Withdraws", "Builds on", "Asks", "Challenges", "Answers the challenge from"]
    late = [(f, r) for f, r, inner in turns if 'class="move"' in inner
            and not -1 < inner.find('class="f-position"') < inner.find('class="move"')]
    case("25 a turn's position, then its moves in the page's order",
         not late and len(mine) == 9 and len(heads[A, "2"]) == 6
         and all(h.startswith(w) for h, w in zip(heads[A, "2"], want)),
         f"moves before the position in {late}; {len(mine)} moves; Marcus's: {heads.get((A, '2'))}")
    replied = [x for x in mine if 'class="mv-reply"' in x]
    case("26 in each move the quote, then the reply",
         len(replied) == 5 and all(-1 < x.find('class="mv-quote"') < x.find('class="mv-reply"') for x in replied)
         and all('class="mv-quote"' in x for x in mine),
         f"{len(replied)} moves with a reply; out of order: {[t[:80] for t, x in zip(text, mine) if x in replied and x.find('mv-quote') > x.find('mv-reply')]}")
    ids = [t for t in text if re.search(r"\b[cq]\d+\.\d", t)]
    said = " | ".join(text)
    registered = all(re.search(r'<p class="mv-outcome">registered</p>', x) for x in mine)
    case("27 questions and challenges in words: no id where a turn holds it",
         not ids and registered and f"Answers the question from {probe.NAMES[B]}" in said
         and f"Answers the challenge from {probe.NAMES[B]} (round 2)" in said
         and f"Closes its challenge to {probe.NAMES[A]} (round 2)" in said,
         f"ids in {ids[:2]}; all registered: {registered}")
    shown_ids = [f for f in probe.CAST if any(re.search(rf"\b{f}\b", t) for t in text)]
    case("28 a move names figures by name, never by id",
         not shown_ids and all(probe.NAMES[f] in said for f in probe.CAST), f"ids shown: {shown_ids}")

    # 13, first part: every generated run renders, and both topologies are among them
    renders = []
    for name, run in ((n, r) for n, r in gen.items() if n != "replay_pass"):
        try:
            c = sc.build_scorecard(run)
            rr.render(c)
            renders.append((name, None, c["facts"]["topology"] or "none"))
        except Exception as error:  # noqa: BLE001 — every failure is listed, none hidden
            renders.append((name, repr(error), None))
    return renders


def historical_cases(case, skipped) -> str | None:
    """The cases about one historical run: 5 and 7's display part. Returns case 5's figures."""
    FULL_PATHS = (RUN, DET, CONV, RESCORE)
    memo = {}

    def full():
        """7893's scorecard with its Detective, convergence and model pass."""
        if "card" not in memo:
            memo["card"] = sc.build_scorecard(RUN, **FULL)
        return memo["card"]

    five = None
    # 5
    if s := absent(*FULL_PATHS):
        skipped("5  machine time excludes waiting (7893)", s)
    else:
        t = next(m for m in full()["clusters"][0]["measures"] if m["key"] == "time")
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
             and four == "caught 12 of 12 planted (an upper bound)"
             and rate == {"caught": [12], "planted": 12}
             and other == "catch rate not tested for this prompt")
    detail7 = f"{three!r} {combos} · new {new!r} · old {old!r}"
    if (s := absent(*FULL_PATHS)) and pure7:
        skipped(label7, Skip(s.reason + " (the pure catch-rate part passed)"))
    elif s:
        case(label7, False, detail7)
    else:
        det = next(m for m in full()["clusters"][1]["measures"] if m["key"] == "detective")
        case(label7, pure7 and det["status"] == "signal"
             and det["display"] == "nothing found; catch rate not tested for this prompt",
             f"{detail7} · {det['display']}")
    return five


async def offline(list_file: Path | None) -> int:
    """Generated runs and their cases with the fakes installed; then, with them off, the
    historical cases (each reads its own traces inside the case: absent → SKIP, 8a) and case 13's
    local traces."""
    rows = []  # (label, where, misses): where is a Skip for a historical case whose run is absent

    def case(label, cond, detail=""):
        rows.append((label, None, [] if cond else [detail or "check failed"]))

    def skipped(label, skip):
        rows.append((label, skip, []))

    restore = probe.install_fakes()
    saved_client = llm._client
    llm._client = SimpleNamespace(responses=SimpleNamespace(
        with_raw_response=SimpleNamespace(create=CLIENT.create)))
    renders = []
    try:
        gen = await generate()
        ended = {name: json.loads((run / "summary.json").read_text())["status"]
                 for name, run in gen.items()}
        case("0  the generated runs: each ended as scripted",
             ended == {**{name: "complete" for name in gen}, "failed": "failed"}, str(ended))
        gen["replay_pass"] = await replay_pass(gen["replayed"])
        renders = generated_cases(gen, case)
    except Exception as error:  # noqa: BLE001 — a crash is a failing case, named
        case("0  the generated runs were made and read", False, f"raised {error!r}")
    finally:
        llm._client = saved_client
        restore()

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

    five = historical_cases(case, skipped)

    # 13: every generated run (rendered above, with the fakes), then every local trace with
    # run_complete. Both topologies come from the generated runs; a local failure still fails.
    tally13: Counter = Counter()
    not_in = Counter()
    lines, failed = [], [(f"generated {name}", error) for name, error, _ in renders if error]
    local = [d for d in offline_traces.may_open(sorted(TRACES_DIR.iterdir()) if TRACES_DIR.is_dir() else []) if (d / "summary.json").is_file()
             and (d / "events.jsonl").is_file()]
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
    made = Counter(topo for _, error, topo in renders if not error)
    case("13 every generated run renders, then every local trace with run_complete; both "
         "topologies", not failed and made["token_ring"] > 0 and made["hub_and_spoke"] > 0,
         f"{len(failed)} failed: {failed[:3]} · generated topologies {dict(made)}")

    for label, where, misses in rows:
        print(f"{verdict(where, misses)}  {label}"
              + (f"  ·  {where.reason}" if isinstance(where, Skip) else ""))
        for miss in misses:
            print(f"      {miss}")
    if five:
        print(f"\n5  {five}")
    print(f"\n13 rendered {len(renders)} generated runs ({', '.join(n for n, _, _ in renders)}) "
          f"and {len(lines)} local runs with run_complete · {len(failed)} failures")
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
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    sys.exit(offline_traces.offline(lambda: offline(args.list), args.keep))
