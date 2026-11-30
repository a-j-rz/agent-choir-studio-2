"""Prove the token-ring runner offline (6b; Decisions L1–L5). No network, no model calls.

    python -m scripts.ring_run_probe --offline

Each case is a traced deliberation run through choir.deliberation.deliberation_run, on
scripts.choir_probe's fakes (figures, Oracle context, embedding model, Host). A thin client in
front of choir_probe's fake client serves ring turns scripted per (round, figure), round 1
contributions where a case scripts them, and Oracle answers that name the concept asked (so one
figure's bridge is told apart from another's); it records every request with its timeout.
The Host scores token-ring (governing total 5) unless a case runs hub-and-spoke.

    1  a token-ring routing runs rounds and ends editor_not_built; seat order per round is §10's;
       turn_view precedes every ring turn's first round trip; round_complete per round, with
       wall_s below turn_latency_sum_s in round 1, whose lanes overlap
    2  what a seat sees: earlier said fields verbatim and locators; no passage text; no other
       figure's Oracle answer; its own carried bridges; a later seat sees this round's earlier seats
    3  consulted_oracle is true exactly for turns with an answered request, never from the text
    4  early stop: all four no_material_change in round 2 → two rounds, all_no_material_change
    5  the guard: a figure fails in round 2 → seat empty after, no early stop, round_cap; a
       question to it voided
    6  a second failure → ChoirHardFail, ring.json written, no further turn; no stop check
    7  notices reach the trace: a second question → ring_notice limit_exceeded
    8  Oracle (1): a fellow cast member's name in where_encountered is redacted in what is sent
    9  Oracle (2): "?" and seven words → not_a_concept, no call, budget unspent; two words go
       through; the same in hub-and-spoke
   10  Oracle (3): a concept asked in round 2 and again in round 3 → repeat_of; numbering continues
   11  second-hand term: A's bridged term, repeated by B → B's channel turn:1.1:A, not unbridged;
       A's channel oracle:1
   12  timeout per role: the Editor's request carries 600, a figure's 180; the trace says so
   13  show_ring on case 5's trace prints, with its stop records
   14  an abort mid-round cancels the turn in flight: no round trip after it, no ring.json, and
       show_ring prints the trace from events.jsonl alone
   15  round 1 hard fail with a cancelled lane seated before both failures: cancelled is its own
       outcome, never failed in the registry; both failures recorded; ring.json names them; no
       stop check on a hard fail (stop null, hard_fail true)
"""

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import re
import sys
from types import SimpleNamespace

import core.llm as llm
import scripts.choir_probe as probe
from choir.contribution import Contribution
from choir.figure_turn import view_sha256
from choir.reconcile import figure_text
from choir.ring import said_text, seat_order
from scripts import show_ring

CAST = probe.CAST  # marcus_aurelius, plato, frederick_douglass, charles_darwin: A, B, C, D
A, B, C, D = CAST
RING_SCORES, HUB_SCORES = (2, 2, 1, 0, 0), (1, 0, 1, 0, 1)
POSITION_1 = "Govern the mind by judging what is in your power."  # choir_probe's round 1
QUOTE_1 = "Govern the mind by judging"
check = probe.check


# ---------------------------------------------------------------- scripted turns

def turn(fid, rnd, declarations=("no_material_change",), **over):
    """A ring turn's JSON, with a position unique to the figure and round."""
    out = {**probe.ring_turn_default(),
           "position": f"{probe.NAMES[fid]} holds in round {rnd} that judgement governs.",
           "declarations": list(declarations)}
    return {**out, **over}


def ask(concept, where="a fellow speaker mentioned it", n=1):
    return probe.call("ask_oracle", n, concept=concept, where_encountered=where)


def contribution_with(fid, concept, position=None):
    """Round 1 scripted: open the first passage and ask the Oracle, then cite it."""
    pid = f"{probe.PREFIX[fid]}-001"
    body = {**probe.contribution("grounded", cited=[pid]),
            "position": position or f"{probe.NAMES[fid]} in round 1: judge what is yours."}
    return [[probe.call("open_passage", 1, passage_id=pid), ask(concept, n=2)],
            [probe.message(body)]]


def trips_so_far(items):
    """Earlier responses in this turn: each left one run of function_call items in the input
    (a response may hold several calls; counting outputs would count calls, not responses)."""
    runs, inside = 0, False
    for item in items:
        is_call = item.get("type") == "function_call"
        runs += is_call and not inside
        inside = is_call
    return runs


class Scripted:
    """Ring turns, scripted round 1 contributions and Oracle answers; the rest to choir_probe."""

    def __init__(self):
        self.reset()

    def reset(self, ring=None, round1=None, delay=None):
        self.ring = ring or {}  # (round, fid) → [trip outputs] (each a list of output items)
        self.round1 = round1 or {}  # fid → [trip outputs], format "contribution"
        self.delay = delay or {}  # (round, fid, trip) → seconds
        self.turns_begun: dict[str, int] = {}
        self.log: list[dict] = []  # every request: fmt, fid, round, trip, timeout
        self.finished: list[tuple] = []  # (round, fid, trip) of ring responses that returned

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        timeout = request.get("timeout")
        fid = None
        if fmt in ("contribution", "ring_turn"):
            author = re.search(r"You are (.+?)\. You answer", request["instructions"]).group(1)
            fid = next(f for f, n in probe.NAMES.items() if n == author)
        trip = trips_so_far(request["input"]) + 1
        rnd = None
        if fmt == "ring_turn":
            if trip == 1:
                self.turns_begun[fid] = self.turns_begun.get(fid, 0) + 1
            rnd = self.turns_begun[fid] + 1
        elif fmt == "contribution":
            rnd = 1
        self.log.append({"fmt": fmt, "fid": fid, "round": rnd, "trip": trip, "timeout": timeout})
        script = (self.ring.get((rnd, fid)) if fmt == "ring_turn"
                  else self.round1.get(fid) if fmt == "contribution" else None)
        if fmt == "ring_turn" or script is not None:
            await asyncio.sleep(self.delay.get((rnd, fid, trip), 0.005))
            output = (script[trip - 1] if script else
                      [probe.message(turn(fid, rnd))])
            self.finished.append((rnd, fid, trip))
            return probe.FakeRaw({"output": output}, request)
        if fmt == "oracle_answer":
            concept = request["input"][0]["content"]
            answer = {**probe.ORACLE_ANSWER, "explanation": f"An explanation of {concept}."}
            return probe.FakeRaw({"output": [probe.message(answer)]}, request)
        return await probe.FAKE_CLIENT.responses.with_raw_response.create(**request)

    def calls(self, fmt):
        return [entry for entry in self.log if entry["fmt"] == fmt]


SCRIPT = Scripted()
CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=SimpleNamespace(
    create=SCRIPT.create)))


async def run(ring=None, round1=None, scores=RING_SCORES, delay=None, on_event=None,
              lane_delay=None, figures=None):
    """lane_delay: choir_probe's per-figure sleep before each response it serves (round 1);
    figures: choir_probe's named round 1 scripts per figure (e.g. "invalid")."""
    SCRIPT.reset(ring, round1, delay)
    return await probe.run_case(probe.Scenario(figure=figures, scores=scores, delay=lane_delay),
                                on_event=on_event)


def of(events, kind, figure=None, rnd=None):
    return [e for e in events if e.type == kind and (figure is None or e.figure == figure)
            and (rnd is None or e.round == rnd)]


def views(run_dir, events, figure=None, rnd=None):
    """Each turn_view's composed input, as written to raw: (event, composed)."""
    return [(e, json.loads((run_dir / "raw" / e.payload["input_file"]).read_text()))
            for e in of(events, "turn_view", figure, rnd)]


def doc(composed, i):
    return json.loads(composed["input"][i]["content"])


def stops(events):
    return {e.payload["round"]: e.payload["stop"] for e in of(events, "round_complete")}


def reconciliation(events, figure, rnd=None):
    found = [e for e in of(events, "horizon_reconciliation", figure)
             if (rnd is None and e.round is None) or e.round == rnd]
    return found[0].payload if found else None


# ---------------------------------------------------------------- cases

async def case_1():
    moving = {(r, f): [[probe.message(turn(f, r, ("new_argument",)))]]
              for r in (2, 3, 4) for f in CAST}
    # A small sleep per round 1 response, so the four lanes overlap in time.
    events, error, run_dir, summary = await run(moving, lane_delay={f: 0.05 for f in CAST})
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    check(summary["annotations"].get("outcome") == "editor_not_built",
          f"outcome {summary['annotations'].get('outcome')}", misses)
    orders = {e.payload["round"]: e.payload["seat_order"] for e in of(events, "round_complete")}
    want = {r: seat_order(CAST, r) for r in (1, 2, 3, 4)}
    check(orders == want, f"seat orders {orders}", misses)
    check(stops(events)[4]["reason"] == "round_cap", "round 4 not round_cap", misses)
    totals = {e.payload["round"]: e.payload["totals"] for e in of(events, "round_complete")}
    check(all({"wall_s", "turn_latency_sum_s"} <= set(t) for t in totals.values()),
          f"round totals lack wall_s / turn_latency_sum_s: {totals}", misses)
    t1 = totals.get(1, {})
    check(t1.get("wall_s", 0) < t1.get("turn_latency_sum_s", 0),
          f"round 1: wall_s {t1.get('wall_s')} not below the overlapping lanes' sum "
          f"{t1.get('turn_latency_sum_s')}", misses)
    tv = [(e.payload["round"], e.payload["seat"], e.figure) for e in of(events, "turn_view")]
    check(tv == [(r, s, f) for r in (2, 3, 4) for s, f in enumerate(want[r], 1)],
          f"turn_view order {tv}", misses)
    # In each lane: between a finished turn (contribution / ring_turn) and the next turn_view,
    # no figure round trip; after each turn_view, a figure round trip before its ring_turn.
    for fid in CAST:
        lane = [e for e in events if e.figure == fid
                and e.type in ("contribution", "ring_turn", "turn_view", "round_trip")
                and (e.type != "round_trip" or e.role == "figure")]
        state = "done"
        for e in lane[lane.index(of(events, "contribution", fid)[0]) + 1:]:
            if e.type == "round_trip" and state == "done":
                misses.append(f"{fid}: a figure round trip #{e.seq} before its turn_view")
            state = {"turn_view": "viewed", "ring_turn": "done"}.get(e.type, state)
    ring_done = of(events, "ring_complete")
    check(ring_done and hashlib.sha256((run_dir / "ring.json").read_bytes()).hexdigest()
          == ring_done[0].payload["sha256"], "ring.json SHA-256 ≠ ring_complete", misses)
    for e, composed in views(run_dir, events):
        check(view_sha256(composed) == e.payload["input_sha256"],
              f"turn_view #{e.seq}: input_sha256 ≠ the raw file", misses)
    return run_dir, misses


CONCEPTS = {A: "telegraph", B: "electricity", C: "smartphone", D: "telescope"}


async def case_2():
    round1 = {f: contribution_with(f, CONCEPTS[f]) for f in CAST}
    ring = {(2, B): [[probe.message(turn(B, 2, ("new_argument",)))]]}  # round 3 happens
    events, error, run_dir, summary = await run(ring, round1)
    misses = []
    for e, composed in views(run_dir, events):
        fid, rnd, seat = e.figure, e.payload["round"], e.payload["seat"]
        text = json.dumps(composed, ensure_ascii=False)
        check("marker" not in text, f"{fid} r{rnd}: passage text in the composed input", misses)
        answers = doc(composed, 2)["your_oracle_answers"]
        check([a["concept"] for a in answers] == [CONCEPTS[fid]],
              f"{fid} r{rnd}: carried {[a['concept'] for a in answers]}", misses)
        for other in CAST:
            if other != fid:
                check(f"An explanation of {CONCEPTS[other]}" not in text,
                      f"{fid} r{rnd}: {other}'s Oracle answer is in its input", misses)
        transcript = doc(composed, 1)["transcript"]
        keys = [[t["round"], t["seat"]] for t in transcript]
        want = [[r, s] for r in range(1, rnd + 1) for s in range(1, 5) if (r, s) < (rnd, seat)]
        check(keys == want, f"{fid} r{rnd} s{seat}: transcript {keys}", misses)
        first = transcript[0]
        check(first["said"][0] == f"{probe.NAMES[A]} in round 1: judge what is yours."
              and first["citations"] == [{"passage_id": "mar-001", "locator": "1"}],
              f"{fid} r{rnd}: round 1 seat 1 is {first}", misses)
    seat4 = views(run_dir, events, A, 2)[0][1]
    said_2 = [t["said"][0] for t in doc(seat4, 1)["transcript"] if t["round"] == 2]
    check(said_2 == [turn(f, 2)["position"] for f in (B, C, D)],
          f"round 2 seat 4 sees this round's {said_2}", misses)
    return run_dir, misses


async def case_3():
    ring = {(2, B): [[ask("telegraph")], [probe.message(turn(B, 2, ("new_argument",)))]],
            (2, C): [[probe.message(turn(C, 2, position="The Oracle told me nothing: I hold."))]],
            (2, D): [[ask("what is a telescope?")], [probe.message(turn(D, 2))]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    composed = views(run_dir, events, C, 3)[0][1]
    labels = {(t["round"], t["seat"]): t["consulted_oracle"] for t in doc(composed, 1)["transcript"]}
    want = {(1, s): True for s in range(1, 5)}  # choir_probe's round 1 asks the Oracle
    want.update({(2, 1): True, (2, 2): False, (2, 3): False, (2, 4): False})
    check(labels == want, f"consulted_oracle {labels}", misses)
    return run_dir, misses


async def case_4():
    events, error, run_dir, summary = await run()
    misses = []
    s = stops(events)
    check(sorted(s) == [1, 2] and s[2]["decision"] == "stop"
          and s[2]["reason"] == "all_no_material_change", f"stops {s}", misses)
    check(json.loads((run_dir / "ring.json").read_text())["stop_reason"]
          == "all_no_material_change", "ring.json stop_reason", misses)
    return run_dir, misses


GUARD = {}


async def case_5():
    ring = {(2, B): [[probe.message(turn(B, 2, question={
                "to": C, "text": "What would change your mind?", "quote": QUOTE_1,
                "from_challenge": None}))]],
            (2, C): [[probe.message("this is not a ring turn")]]}
    events, error, run_dir, summary = await run(ring)
    GUARD["run_dir"] = run_dir
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    failed = of(events, "figure_failed", C)
    check(len(failed) == 1 and failed[0].payload["failure_class"] == "ring_turn_invalid",
          f"C failed {[e.payload for e in failed]}", misses)
    for r in (3, 4):
        check(not of(events, "turn_view", C, r), f"C took a turn in round {r}", misses)
    s = stops(events)
    check([s[r]["decision"] for r in (2, 3, 4)] == ["continue", "continue", "stop"]
          and s[4]["reason"] == "round_cap", f"decisions {[(r, s[r]['reason']) for r in s]}",
          misses)
    check(all(f"strong_pattern_unavailable: {C}" in s[r]["signals"] for r in (2, 3, 4)),
          "strong_pattern_unavailable missing", misses)
    check(s[3]["votes"][C] == "failed" and list(s[3]["votes"].values()).count(
        "no_material_change") == 3, f"round 3 votes {s[3]['votes']}", misses)
    voided = [e.payload for e in of(events, "ring_notice", B)
              if e.payload["kind"] == "void_target_failed"]
    check([v["ref"] for v in voided] == ["q2.1"], f"voided {voided}", misses)
    check(not s[2]["blockers"], f"round 2 blockers {s[2]['blockers']}", misses)
    check(summary["annotations"].get("degraded") == [C], "degraded annotation", misses)
    return run_dir, misses


async def case_6():
    ring = {(2, C): [[probe.message("not a ring turn")]], (2, D): [[probe.message("nor this")]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    check(summary["status"] == "failed" and error and "ChoirHardFail" in error,
          f"status {summary['status']}, error {error}", misses)
    ring_file = run_dir / "ring.json"
    check(ring_file.exists() and json.loads(ring_file.read_text())["outcome"] == "hard_fail",
          "ring.json missing or not hard_fail", misses)
    check(not of(events, "turn_view", A, 2), "A (seat 4) took a turn after the hard fail", misses)
    check(not [e for e in SCRIPT.log if e["fmt"] == "ring_turn" and e["fid"] == A],
          "A's ring turn was requested", misses)
    check(of(events, "ring_complete") and of(events, "run_failed"), "ring_complete / run_failed",
          misses)
    last = of(events, "round_complete")[-1].payload
    check(last["round"] == 2 and last["stop"] is None and last["hard_fail"] is True,
          f"round 2 round_complete: stop {last['stop']}, hard_fail {last.get('hard_fail')}", misses)
    check(json.loads(ring_file.read_text())["rounds"][-1]["stop"] is None,
          "ring.json round 2 has a stop record", misses)
    return run_dir, misses


async def case_7():
    q = lambda to: {"to": to, "text": "What would change your mind?", "quote": QUOTE_1,
                    "from_challenge": None}
    ring = {(2, B): [[probe.message(turn(B, 2, question=q(C)))]],
            (3, B): [[probe.message(turn(B, 3, question=q(D)))]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    notices = [(e.round, e.figure, e.payload["kind"], e.payload["ref"])
               for e in of(events, "ring_notice")]
    check((3, B, "limit_exceeded", "q3.4") in notices, f"notices {notices}", misses)
    check((2, C, "answer_missing", "q2.1") in notices, f"notices {notices}", misses)
    return run_dir, misses


async def case_8():
    where = "Marcus Aurelius and Frederick Douglass both spoke of it"
    ring = {(2, B): [[ask("telegraph", where)], [probe.message(turn(B, 2))]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    req = [e for e in of(events, "oracle_request", B) if e.payload["concept"] == "telegraph"]
    check(len(req) == 1 and req[0].payload["redacted"], f"request {req}", misses)
    if req:
        sent = (run_dir / "raw" / req[0].payload["input_file"]).read_text()
        for name in ("Marcus", "Aurelius", "Frederick", "Douglass"):
            check(name not in sent, f"{name} reached the Oracle", misses)
        check("[name]" in sent, "no [name] in what was sent", misses)
        check(req[0].payload["where_encountered"] == where, "the trace lost the original", misses)
    return run_dir, misses


async def case_9():
    misses, dirs = [], []
    seven = "the small device every traveller carries now"
    asks = [ask("what is a smartphone?", n=1), ask(seven, n=2), ask("steam engine", n=3)]
    ring = {(2, B): [asks, [probe.message(turn(B, 2))]]}
    pid = f"{probe.PREFIX[A]}-001"
    hub_round1 = {A: [[probe.call("open_passage", 1, passage_id=pid), *asks],
                      [probe.message(probe.contribution("grounded", cited=[pid]))]]}
    # Lane events inside a turn carry no round: the ring's are told apart by concept. In the ring
    # B's round 1 (choir_probe's turn) also asks "smartphone", answered: one Oracle call.
    for label, kwargs, who, earlier_calls in (
            ("ring", {"ring": ring}, B, 1),
            ("hub", {"round1": hub_round1, "scores": HUB_SCORES}, A, 0)):
        events, error, run_dir, summary = await run(**kwargs)
        dirs.append(run_dir.name)
        refused = [e.payload for e in of(events, "oracle_request_refused", who)]
        sent = [e.payload for e in of(events, "oracle_request", who)
                if e.payload["concept"] == "steam engine"]
        check([r["reason"] for r in refused] == ["not_a_concept", "not_a_concept"],
              f"{label}: refused {refused}", misses)
        check(all(r["requests_used"] == 0 for r in refused), f"{label}: budget spent", misses)
        check(len(sent) == 1 and sent[0]["requests_used"] == 1,
              f"{label}: two-word concept {sent}", misses)
        calls = [e for e in of(events, "round_trip", who) if e.role == "oracle"]
        check(len(calls) == earlier_calls + 1,
              f"{label}: {len(calls)} Oracle calls, expected {earlier_calls + 1}", misses)
    return " · ".join(dirs), misses


async def case_10():
    ring = {(2, B): [[ask("telegraph")], [probe.message(turn(B, 2, ("new_argument",)))]],
            (3, B): [[ask("telegraph")], [probe.message(turn(B, 3))]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    reqs = [(e.round, e.payload["number"], e.payload["concept"], e.payload["repeat_of"])
            for e in of(events, "oracle_request", B)]
    # Round 1 (choir_probe's turn) asks "smartphone" as #1: rounds 2 and 3 continue at #2, #3.
    check(reqs == [(None, 1, "smartphone", None), (None, 2, "telegraph", None),
                   (None, 3, "telegraph", 2)], f"requests {reqs}", misses)
    tv = of(events, "turn_view", B, 3)
    check(tv and tv[0].payload["oracle_requests_carried"] == [1, 2],
          f"carried {tv[0].payload['oracle_requests_carried'] if tv else None}", misses)
    return run_dir, misses


async def case_11():
    term = "telegraph"
    round1 = {A: contribution_with(A, term, position=f"The {term} carries judgement far.")}
    ring = {(2, B): [[probe.message(turn(B, 2, position=f"I too speak of the {term} now."))]]}
    events, error, run_dir, summary = await run(ring, round1)
    misses = []
    a = reconciliation(events, A)
    b = reconciliation(events, B, 2)
    a_hit = [h for h in (a or {}).get("hits", []) if h["matched_surface"] == term]
    b_hit = [h for h in (b or {}).get("hits", []) if h["matched_surface"] == term]
    check(a_hit and "oracle:1" in a_hit[0]["channels"], f"A's channels {a_hit}", misses)
    check(b_hit and f"turn:1.1:{A}" in b_hit[0]["channels"], f"B's channels {b_hit}", misses)
    check(b and not [h for h in b["unbridged"] if h["matched_surface"] == term],
          "B's term reads unbridged", misses)
    # Reconciled text is said_text for a Contribution too (owner, 6b): insufficiency included.
    c = Contribution.model_validate(probe.contribution("insufficient_corpus_basis", insufficiency={
        "looked_for": "a telegraph", "not_found": "any telegraph"}))
    check(figure_text(c) == said_text(c) and "any telegraph" in figure_text(c),
          "figure_text ≠ said_text", misses)
    return run_dir, misses


async def case_12():
    events, error, run_dir, summary = await run(scores=HUB_SCORES)
    misses = []
    by_fmt = {}
    for entry in SCRIPT.log:
        by_fmt.setdefault(entry["fmt"], set()).add(entry["timeout"])
    check(by_fmt.get("editor_output") == {600}, f"Editor timeouts {by_fmt.get('editor_output')}",
          misses)
    check(by_fmt.get("contribution") == {180}, f"figure timeouts {by_fmt.get('contribution')}",
          misses)
    trips = {(e.role, e.payload["timeout_s"]) for e in of(events, "round_trip")}
    check(trips == {("host", 180), ("figure", 180), ("oracle", 180), ("editor", 600)},
          f"round_trip timeout_s {sorted(trips)}", misses)
    calls = summary["config"]["calls"]
    check(calls["timeout_s"] == 180 and calls["role_timeout_s"] == {"editor": 600},
          f"config snapshot {calls}", misses)
    return run_dir, misses


async def case_13():
    misses = []
    run_dir = GUARD.get("run_dir")
    if run_dir is None:
        return None, ["case 5 did not run"]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = show_ring.main([str(run_dir)])
    text = out.getvalue()
    check(code == 0, f"exit {code}", misses)
    for needle in ("ROUND 4", "STOP CHECK  stop · round_cap", "strong_pattern_unavailable",
                   "FAILED (ring_turn_invalid)", "void_target_failed", "challenge end states"):
        check(needle in text, f"show_ring output lacks {needle!r}", misses)
    return run_dir, misses


async def case_14():
    ring = {(2, C): [[probe.call("search_my_corpus", 1, query="mind and judgement")],
                     [probe.message(turn(C, 2))]]}
    abort_at = {}

    def on_event(event):
        if event.type == "tool_result" and event.figure == C and "seq" not in abort_at \
                and any(e for e in SCRIPT.log if e["fid"] == C and e["round"] == 2):
            abort_at["seq"] = event.seq
            return True
        return False

    events, error, run_dir, summary = await run(ring, delay={(2, C, 2): 1.0}, on_event=on_event)
    await asyncio.sleep(1.5)  # long enough for the delayed response, had it not been cancelled
    misses = []
    check(summary["status"] == "aborted", f"status {summary['status']}", misses)
    check("seq" in abort_at, "never reached C's round 2 tool result", misses)
    started = [e for e in SCRIPT.log if e["fid"] == C and e["round"] == 2]
    check([e["trip"] for e in started] == [1, 2], f"C's round 2 requests {started}", misses)
    check((2, C, 2) not in SCRIPT.finished, "the turn in flight was not cancelled", misses)
    written = [json.loads(line) for line in (run_dir / "events.jsonl").read_text().splitlines()]
    late = [e for e in written if e["type"] == "round_trip" and e["seq"] > abort_at.get("seq", 0)]
    check(not late, f"round trips after the abort: {[e['seq'] for e in late]}", misses)
    check(not (run_dir / "ring.json").exists(), "ring.json written on abort", misses)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = show_ring.main([str(run_dir)])
    check(code == 0 and "ring.json is absent because the run aborted" in out.getvalue()
          and "STOP CHECK  continue · round_1_blind" in out.getvalue(),
          f"show_ring on the aborted trace: {out.getvalue()[:200]!r}", misses)
    return run_dir, misses


async def case_15():
    # Seats: A, B, C, D. B and D fail at once; A and C are slow, so the second failure cancels
    # them: A is cancelled and seated before both failures.
    events, error, run_dir, summary = await run(
        figures={B: "invalid", D: "invalid"}, lane_delay={A: 0.4, C: 0.4})
    misses = []
    check(summary["status"] == "failed" and error and "ChoirHardFail" in error,
          f"status {summary['status']}, error {error}", misses)
    ring_file = run_dir / "ring.json"
    if not ring_file.exists():
        return run_dir, misses + ["no ring.json"]
    ring = json.loads(ring_file.read_text())
    entries = {t["figure_id"]: (t["seat"], t["outcome"], t.get("failure_class"))
               for t in ring["rounds"][0]["turns"]}
    want = {A: (1, "cancelled_by_hard_fail", None), B: (2, "failed", "contribution_invalid"),
            C: (3, "cancelled_by_hard_fail", None), D: (4, "failed", "contribution_invalid")}
    check(entries == want, f"round 1 entries {entries}", misses)
    check(ring["registry"]["failed"] == {B: 1}, f"registry.failed {ring['registry']['failed']}",
          misses)
    check(ring["outcome"] == "hard_fail", f"outcome {ring['outcome']}", misses)
    check(B in error and D in error and A not in error, f"hard fail names {error}", misses)
    rc = of(events, "round_complete")[0].payload
    check(rc["stop"] is None and rc["hard_fail"] is True and ring["rounds"][0]["stop"] is None,
          f"round 1: stop {rc['stop']}, hard_fail {rc.get('hard_fail')}", misses)
    statuses = {t["figure"]: t["status"] for t in rc["turns"]}
    check(statuses == {A: "cancelled_by_hard_fail", B: "failed", C: "cancelled_by_hard_fail",
                       D: "failed"}, f"round_complete statuses {statuses}", misses)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        show_ring.main([str(run_dir)])
    text = out.getvalue()
    for line in (f"seat 1  {probe.NAMES[A]}  — CANCELLED (by hard fail)",
                 f"seat 2  {probe.NAMES[B]}  — FAILED (contribution_invalid)",
                 f"seat 3  {probe.NAMES[C]}  — CANCELLED (by hard fail)",
                 f"seat 4  {probe.NAMES[D]}  — FAILED (contribution_invalid)"):
        check(line in text, f"show_ring lacks {line!r}", misses)
    check("FAILED (None)" not in text, "show_ring prints FAILED (None)", misses)
    check("STOP CHECK  not run (hard fail)" in text, "show_ring lacks the not-run stop", misses)
    return run_dir, misses


CASES = [("1  rounds, §10 seats, turn_view first, round_complete", case_1),
         ("2  what a seat sees (and never sees)", case_2),
         ("3  consulted_oracle from the record, not the text", case_3),
         ("4  early stop: all_no_material_change in round 2", case_4),
         ("5  the guard end to end: round_cap, voided", case_5),
         ("6  second failure → ChoirHardFail, ring.json", case_6),
         ("7  ring_notice limit_exceeded in the trace", case_7),
         ("8  Oracle: a fellow cast member's name redacted", case_8),
         ("9  Oracle: not_a_concept, ring and hub", case_9),
         ("10 Oracle: repeat_of across rounds, numbering", case_10),
         ("11 second-hand term: turn → bridge", case_11),
         ("12 timeout per role: Editor 600, figure 180", case_12),
         ("13 show_ring on case 5's trace", case_13),
         ("14 abort mid-round: in-flight turn cancelled", case_14),
         ("15 round 1 hard fail: cancelled ≠ failed", case_15)]


async def offline() -> int:
    restore = probe.install_fakes()
    saved_client = llm._client
    llm._client = CLIENT
    rows = []
    try:
        for label, case in CASES:
            try:
                where, misses = await case()
            except Exception as error:  # a case that crashes is a failing case
                where, misses = None, [f"case raised {error!r}"]
            rows.append((label, where, misses))
    finally:
        llm._client = saved_client
        restore()
    for label, where, misses in rows:
        shown = f"traces/{where.name}" if hasattr(where, "name") else (where or "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<54} {shown}")
        for miss in misses:
            print(f"      {miss}")
    ok = all(not m for _, _, m in rows)
    print(f"\n{len(rows)} cases · all checks {'passed' if ok else 'FAILED'} · 0 live model calls")
    return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(asyncio.run(offline()))
