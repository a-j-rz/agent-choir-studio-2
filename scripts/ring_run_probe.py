"""Prove the token-ring runner offline (6b; Decisions L1–L5). No network, no model calls.

    python -m scripts.ring_run_probe --offline

Each case is a traced deliberation run through choir.deliberation.deliberation_run, on
scripts.choir_probe's fakes (figures, Oracle context, embedding model, Host). A thin client in
front of choir_probe's fake client serves ring turns scripted per (round, figure), round 1
contributions where a case scripts them, and Oracle answers that name the concept asked (so one
figure's bridge is told apart from another's); it records every request with its timeout.
The Host scores token-ring (governing total 5) unless a case runs hub-and-spoke.

    1  a token-ring routing runs rounds, then the ring Editor; seat order per round is §10's;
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

6c: the frozen ring prompt and the token-ring Editor (Decisions L7, L8)
   16  the filled ring prompt holds ring.py's constants; changing one changes the prompt; the
       breach guard runs on the combined instructions
   17  every transcript entry carries speaker_id (failed entries too); a question to an id registers
   18  the Editor input: every passage cited in any round, once, with neighbours; notices for
       unregistered objects; stop records; end states; no reconciliation, turn_view input or prompt;
       run in arm D1 (P9-D_12): the dossier slot's framing and each figure's block reach the
       figures' prompts and no Editor input (editor_input.json, nor any raw Editor request)
   19  a valid ring Editor output passes every check; each check fails on a crafted violation; an
       invalid output fails the run
   20  a degraded ring (a figure fails in round 3): its rounds 1–2 citations are its evidence;
       missing_perspective required; its declaration_fit may not be null
   21  deliberation_run on a token-ring routing ends with a valid ring Editor (editor_ring.md, 600 s)
   22  editor_replay on a frozen ring input: refuses a wrong hash; uses editor_ring.md

6c.1: register, don't fail (Decisions L9)
   23  an inconsistent declaration (changed_position, no change_reasons) completes the ring: the
       figure is not failed; its notice is in the trace and the Editor input; it votes other; the
       ring does not stop early on it

6e: nothing is silently relabelled (Decisions L2)
   24  the Editor input's registry outcomes: a question or a challenge the registry neither
       registered nor noticed raises, naming the object; registered and noticed ones do not

10d: a grounded turn may say what its texts do not settle
   25  a figure's real message (d5ec, round 2) in rounds 1 and 2: stored as written, the flag, one
       notice, the vote `other`; the ring goes on with four figures

P11-A: a later round's lane events carry their round (N8 (1))
   26  in two rings, every event carrying a figure has round null in round 1 and its turn's round
       in rounds 2 on, up to ring_complete: one with an Oracle request that fails in round 2
       (oracle_failed), one whose budget is spent inside a round 2 lane (budget_exhausted)

P11-A_02 (S1): the provider stores nothing
   27  a ring run with research: every request (Host, figures, Oracle, Researcher, Editor,
       Detective) carries store false and include reasoning.encrypted_content, raw/ too; the
       fakes refuse a reasoning item sent back bare, and the multi-trip turns complete

P11-A_02 (S3): the debate's stance
   28  collegiate: every ring turn's instructions are the base's composition, by SHA-256;
       adversarial: the filled appendix after the ring prompt in every round 2+ request and in no
       round 1, Oracle, Editor, Detective or Host request (raw files scanned), the Editor's input
       blind to it; hub-and-spoke: applied false, hub_and_spoke, no appendix; the annotation when
       the ring ends in round 1 and when the run ends at the Host; each turn_view's stance
   29  a host-only run replayed with each stance: one Host record, no Host call; the appendix in
       the adversarial replay's ring turns alone

P11-A_02 (S5): the plural of a spelled term
   30  "programmers" in Marcus's round 2 turn: a breach on his compiled Horizon, unbridged in the
       reconciliation, a hard finding for the Detective; "values" beside it is not a breach

P12-A_01b (S1): every prompt's hash in every run
   31  a collegiate and an adversarial ring with research and Oracle calls in rounds 1 and 2: every
       figure_bound names exactly its prompt files (the stand-in; from round 2 the ring prompt; in an
       adversarial ring turn the appendix too), each hash the file's own, and instructions_sha256 that
       of the instructions its first request sent; every oracle_request and the research_input name
       prompts/oracle.md and prompts/researcher.md by their files' hashes

P12-A_01b (S2, S3): the solo arm and the openings write-up
   32  solo on a host-only run: each figure's requests equal the collegiate replay's round 1 byte
       for byte but for `model` (Terra, Astra); its Oracle on Luna, the cast redacted for it; no
       Editor, no round 2; topology solo in run_complete, the annotation, the Detective's input and
       report, the scorecard, the run report ("Four figures alone; no answer was written") and the
       view (no chat, no round); the Detective's model pass ran with soft findings by turn, a ledger
       item noticed, Groundedness null; the run cap (0.50, 2.00, source solo), annotations solo and
       stance; one failed figure degrades, two hard-fail; a hub source and a proceed-less one refused
   33  openings of an adversarial replay with a pack, a round-2 sentinel and appended facts: the hub
       Editor (editor_hub.md) reads each figure's round-1 contribution and passages (equal to the ring
       Editor's round-1 passages) and nothing of rounds 2 or 3 or the appended facts (sentinels
       scanned in its input, the Detective's and the events); the pack as the figures saw it in round
       1, its events the source's pre-panel ones (role host), the intervention's staged one not
       copied, and no Researcher event (P12-A_02); four Detective turns, all round 1; the
       source's round-1 events re-emitted unchanged and no round trip; the baseline copied byte for
       byte; the source folder untouched by hash; host-only, hub, solo, openings, failed and degraded
       sources refused, and a changed corpus
   34  the command line: the exact solo and openings lines parse; each bad pairing is refused

P12-A_02 (A): a replay keeps its facts
   35  a host-only run with a pack, replayed collegiate and adversarial with the Host intervening
       after round 1: the source's pre-panel fact_pack events re-emitted (payloads equal, role host,
       before choir_input) and no other Researcher event; the appended facts numbered after the pack's
       highest, in every round 2 and round 3 turn and in no round 1 request, in the ring Editor's
       input and the Detective's with the pack; nothing fails, and every reader takes the run (the
       scorecard counts no research for the copied pack); a solo run holds the pack too; a replay, a
       solo run and an openings run of a source whose choir_input names a pack nothing records are
       refused (replay_refused) before any call
"""

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace

import core.llm as llm
import scripts.choir_probe as probe
from choir import editor as editor_mod
from choir import figure_turn
from choir import ring as ring_rules
from choir.contribution import Contribution
from choir.figure_turn import view_sha256
from choir.reconcile import figure_text
from choir.ring import said_text, seat_order
from core.runner import relay
from scripts import editor_replay, offline_traces, show_ring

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

    def reset(self, ring=None, round1=None, delay=None, errors=None):
        self.ring = ring or {}  # (round, fid) → [trip outputs] (each a list of output items)
        self.round1 = round1 or {}  # fid → [trip outputs], format "contribution"
        self.delay = delay or {}  # (round, fid, trip) → seconds
        # 8b: (round, fid, trip) → one exception (or None) per attempt, for a ring turn or a
        # scripted round 1 contribution; an attempt past the list is served as scripted
        self.errors = errors or {}
        self.attempts: dict[tuple, int] = {}
        self.turns_begun: dict[str, int] = {}
        self.first_sent: dict[str, str] = {}  # fid → its last turn's first request (8b)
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
            # A retried request is byte-identical to its first attempt (8b): not a new turn.
            sig = json.dumps(request["input"], sort_keys=True)
            if trip == 1 and self.first_sent.get(fid) != sig:
                self.turns_begun[fid] = self.turns_begun.get(fid, 0) + 1
                self.first_sent[fid] = sig
            rnd = self.turns_begun[fid] + 1
        elif fmt == "contribution":
            rnd = 1
        self.log.append({"fmt": fmt, "fid": fid, "round": rnd, "trip": trip, "timeout": timeout})
        script = (self.ring.get((rnd, fid)) if fmt == "ring_turn"
                  else self.round1.get(fid) if fmt == "contribution" else None)
        if fmt == "ring_turn" or script is not None:
            await asyncio.sleep(self.delay.get((rnd, fid, trip), 0.005))
            key = (rnd, fid, trip)
            attempt = self.attempts[key] = self.attempts.get(key, 0) + 1
            planned = self.errors.get(key, [])
            if attempt <= len(planned) and planned[attempt - 1] is not None:
                raise planned[attempt - 1]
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
              lane_delay=None, figures=None, editor=()):
    """lane_delay: choir_probe's per-figure sleep before each response it serves (round 1);
    figures: choir_probe's named round 1 scripts per figure (e.g. "invalid"); editor: named
    violations applied to the fake Editor's otherwise valid output."""
    SCRIPT.reset(ring, round1, delay)
    return await probe.run_case(probe.Scenario(figure=figures, scores=scores, delay=lane_delay,
                                               editor=editor), on_event=on_event)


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
              for r in (2, 3) for f in CAST}
    # A small sleep per round 1 response, so the four lanes overlap in time.
    events, error, run_dir, summary = await run(moving, lane_delay={f: 0.05 for f in CAST})
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    check(summary["annotations"].get("disposition") and "outcome" not in summary["annotations"],
          f"annotations {summary['annotations'].get('outcome')} / no disposition", misses)
    orders = {e.payload["round"]: e.payload["seat_order"] for e in of(events, "round_complete")}
    want = {r: seat_order(CAST, r) for r in (1, 2, 3)}
    check(orders == want, f"seat orders {orders}", misses)
    check(stops(events)[3]["reason"] == "round_cap", "round 3 not round_cap", misses)
    limits = [e.payload["last_round"] for e in of(events, "round_complete")]
    check(limits == [3, 3, 3], f"the limit each round_complete states: {limits}", misses)
    totals = {e.payload["round"]: e.payload["totals"] for e in of(events, "round_complete")}
    check(all({"wall_s", "turn_latency_sum_s"} <= set(t) for t in totals.values()),
          f"round totals lack wall_s / turn_latency_sum_s: {totals}", misses)
    t1 = totals.get(1, {})
    check(t1.get("wall_s", 0) < t1.get("turn_latency_sum_s", 0),
          f"round 1: wall_s {t1.get('wall_s')} not below the overlapping lanes' sum "
          f"{t1.get('turn_latency_sum_s')}", misses)
    tv = [(e.payload["round"], e.payload["seat"], e.figure) for e in of(events, "turn_view")]
    check(tv == [(r, s, f) for r in (2, 3) for s, f in enumerate(want[r], 1)],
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
    check(not of(events, "turn_view", C, 3), "C took a turn in round 3", misses)
    s = stops(events)
    check(sorted(s) == [1, 2, 3] and [s[r]["decision"] for r in (2, 3)] == ["continue", "stop"]
          and s[3]["reason"] == "round_cap", f"decisions {[(r, s[r]['reason']) for r in s]}",
          misses)
    check(all(f"strong_pattern_unavailable: {C}" in s[r]["signals"] for r in (2, 3)),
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
    # P11-A (N8 (1)): a later round's lane events carry their round; round 1's stays null.
    check(reqs == [(None, 1, "smartphone", None), (2, 2, "telegraph", None),
                   (3, 3, "telegraph", 2)], f"requests {reqs}", misses)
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
    check(trips == {("host", 180), ("figure", 180), ("oracle", 180), ("editor", 600),
                    ("detective", 600)},  # 6f.5: the Detective is every run's last call
          f"round_trip timeout_s {sorted(trips)}", misses)
    calls = summary["config"]["calls"]
    check(calls["timeout_s"] == 180
          and calls["role_timeout_s"] == {"editor": 600, "detective": 600},  # 6f.3: Detective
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
    for needle in ("ROUND 3", "STOP CHECK  stop · round_cap", "strong_pattern_unavailable",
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


# ---------------------------------------------------------------- 6c

def cite_turn(fid, rnd, pid, declarations=("no_material_change",), **over):
    """A ring turn that opens `pid` on trip 1 and cites it on trip 2."""
    body = turn(fid, rnd, declarations, citations=[{"passage_id": pid, "supports": "judgement"}],
                **over)
    return [[probe.call("open_passage", 1, passage_id=pid)], [probe.message(body)]]


def frozen(run_dir):
    text = (run_dir / "editor_input.json").read_text(encoding="utf-8")
    return text, json.loads(text), json.loads((run_dir / "ring.json").read_text())


def all_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from all_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from all_keys(v)


async def case_16():
    misses = []
    filled = figure_turn.fill_ring_prompt()
    flat = lambda text: " ".join(text.split())  # the template wraps its lines
    for want in ("rounds 2 to 3.", "exactly: 3 to 40 words", "only 1 open at a time",
                 "at most 2 open at a time"):
        check(want in flat(filled), f"filled prompt lacks {want!r}", misses)
    check("{" not in filled and "}" not in filled, "an unfilled placeholder remains", misses)
    saved = (ring_rules.QUOTE_MAX_WORDS, ring_rules.CHALLENGE_LIMIT)
    ring_rules.QUOTE_MAX_WORDS, ring_rules.CHALLENGE_LIMIT = 12, 3
    try:
        changed = figure_turn.fill_ring_prompt()
    finally:
        ring_rules.QUOTE_MAX_WORDS, ring_rules.CHALLENGE_LIMIT = saved
    check("3 to 12 words" in flat(changed) and "at most 3 open" in flat(changed),
          "changing the constants did not change the prompt", misses)
    figure = probe.fake_load_figure(B, probe.MODEL)
    ctx = probe.fake_load_context(B)
    try:
        figure_turn.fill_prompt(figure["manifest"], ctx, "A", appendix=filled)
    except RuntimeError as error:
        misses.append(f"the clean filled prompt tripped the guard: {error}")
    try:
        figure_turn.fill_prompt(figure["manifest"], ctx, "A", appendix=filled + "\nA telegraph.")
        misses.append("a breach term in the ring prompt did not trip the guard")
    except RuntimeError:
        pass
    events, error, run_dir, summary = await run()
    composed = views(run_dir, events, B, 2)[0][1]
    check(composed["instructions"].endswith(filled), "a ring turn's instructions lack the "
          "filled ring prompt at their end", misses)
    return run_dir, misses


async def case_17():
    q = {"to": C, "text": "What would change your mind?", "quote": QUOTE_1, "from_challenge": None}
    ring = {(2, B): [[probe.message(turn(B, 2, ("new_argument",), question=q))]],
            (2, C): [[probe.message(turn(C, 2, answer={"question_id": "q2.1", "text": "This."}))]],
            (2, D): [[probe.message("not a ring turn")]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    names = {f: probe.NAMES[f] for f in CAST}
    entries = [t for _, composed in views(run_dir, events) for t in doc(composed, 1)["transcript"]]
    check(entries and all(t.get("speaker_id") in CAST and names[t["speaker_id"]] == t["speaker"]
                          for t in entries), "a transcript entry lacks a matching speaker_id",
          misses)
    check(any(t.get("failed") and t.get("speaker_id") == D for t in entries),
          "the failed entry lacks speaker_id", misses)
    questions = json.loads((run_dir / "ring.json").read_text())["registry"]["questions"]
    check([(x["id"], x["to"], x["state"]) for x in questions] == [("q2.1", C, "answered")],
          f"questions {questions}", misses)
    check(not [e for e in of(events, "ring_notice") if e.payload["kind"] == "bad_target"],
          "a bad_target notice", misses)
    return run_dir, misses


def dossier_block(fid):
    """Case 18's toy dossier for one fake figure: a distinctive line per figure."""
    return ("How you reason, from your own writings:\n\nHow you argue\n"
            f"- You weigh each {probe.PREFIX[fid]}dossiermarker claim against plain experience.\n")


async def run_d1(ring):
    """run(ring), in arm D1, each fake figure's dossier a toy one in a temporary root."""
    from functools import partial
    from scripts.dossier_ab_probe import toy_root, with_root
    import choir.deliberation as deliberation
    restore_root = with_root(toy_root({f: dossier_block(f) for f in CAST}))
    saved = probe.deliberation_run
    probe.deliberation_run = partial(deliberation.deliberation_run, arm="D1")
    try:
        return await run(ring)
    finally:
        probe.deliberation_run = saved
        restore_root()


async def case_18():
    stance = {"to": A, "relation": "disagrees", "quote": "words nobody ever said here"}
    bad_q = {"to": "nobody", "text": "Who are you?", "quote": QUOTE_1, "from_challenge": None}
    ring = {(2, B): cite_turn(B, 2, "pla-003", ("new_argument",), stances=[stance]),
            (2, C): [[probe.message(turn(C, 2, question=bad_q))]],
            (3, B): cite_turn(B, 3, "pla-001")}
    events, error, run_dir, summary = await run_d1(ring)
    misses = []
    if not (run_dir / "editor_input.json").exists():
        return run_dir, [f"no editor_input.json ({summary['status']}, {error})"]
    text, inp, ring_json = frozen(run_dir)
    fig_b = next(f for f in inp["figures"] if f["figure_id"] == B)
    ids = [p["passage_id"] for p in fig_b["cited_passages"]]
    check(ids == ["pla-001", "pla-003"], f"B's cited passages {ids}", misses)
    check(all(p["text"] and p["context_neighbours"] for p in fig_b["cited_passages"]),
          "a cited passage lacks its text or neighbours", misses)
    check([q["round"] for q in fig_b["search_queries"]] == [1, 2, 3],
          f"B's searches by round {fig_b['search_queries']}", misses)
    turns = {(r["round"], t["figure_id"]): t for r in inp["ring"]["rounds"] for t in r["turns"]}
    check(turns[(2, B)]["registry"]["stances"] == [{"notice": "anchor_not_found",
                                                    "reason": f"not in {A}'s earlier said text"}],
          f"B's stance outcome {turns[(2, B)]['registry']['stances']}", misses)
    check(turns[(2, C)]["registry"]["question"].get("notice") == "bad_target",
          f"C's question outcome {turns[(2, C)]['registry']['question']}", misses)
    stops = [(r["round"], (r["stop"] or {}).get("reason")) for r in inp["ring"]["rounds"]]
    check(stops == [(r["round"], r["stop"]["reason"]) for r in ring_json["rounds"]] and
          stops[0] == (1, "round_1_blind"), f"stop records {stops}", misses)
    check(inp["ring"]["challenge_end_states"] == ring_json["challenge_end_states"]
          and inp["ring"]["stop_reason"] == ring_json["stop_reason"], "end states", misses)
    keys = set(all_keys(inp))
    forbidden = {"reconciliation", "horizon_reconciliation", "hits", "unbridged", "channels",
                 "uptake", "transcript", "your_oracle_answers", "your_obligations",
                 "instructions", "input_file", "check_flags"}
    check(not keys & forbidden, f"forbidden keys {sorted(keys & forbidden)}", misses)
    for prompt in ("figure_ring.md", "editor_ring.md"):
        first = (editor_mod.ROOT / "prompts" / prompt).read_text().splitlines()[0]
        check(first not in text, f"{prompt}'s text is in the input", misses)
    # P9-D_12: a D1 ring. The slot reached the figures (else the check below proves nothing),
    # and neither its framing nor any figure's block reached any Editor input.
    arm = [e.payload for e in of(events, "dossier_arm")]
    check([a["arm"] for a in arm] == ["D1"], f"dossier_arm {arm}", misses)
    framing = figure_turn.DOSSIER_FRAMING
    lines = [line for f in CAST for line in dossier_block(f).splitlines() if line.startswith("- ")]
    shown = [c["instructions"] for _, c in views(run_dir, events)]
    check(shown and all(framing in i for i in shown)
          and all(any(line in i for i in shown) for line in lines),
          "the dossier slot did not reach the figures' ring prompts", misses)
    editor_inputs = [("editor_input.json", text)] + [
        (f.name, json.dumps(json.loads(f.read_text(encoding="utf-8"))["request"],
                            ensure_ascii=False))
        for f in sorted((run_dir / "raw").glob("*-editor-*.json"))]
    check(len(editor_inputs) > 1, "no raw Editor request found", misses)
    for name, body in editor_inputs:
        leaked = [x for x in [framing, *lines] if x in body]
        check(not leaked, f"{name} carries dossier text: {[x[:40] for x in leaked]}", misses)
    check(not any(e.type == "editor_invalid" for e in events), "the Editor was invalid", misses)
    return run_dir, misses


def checked(text, facts, would_reject, violations=(), update=None):
    """Check a crafted output directly: (violations found, or the parse error)."""
    out = editor_mod.RingEditorOutput.model_validate(
        probe.ring_editor_output(text, violations))
    if update:
        out = update(out)
    return editor_mod.check_ring_editor_output(out, facts, would_reject)


async def case_19():
    # D fails in round 2, so one figure took no ring turn (c11_extra) and the run is degraded.
    events, error, run_dir, summary = await run({(2, D): [[probe.message("not a ring turn")]]})
    misses = []
    text, inp, ring_json = frozen(run_dir)
    facts = editor_mod.ring_check_facts(ring_json,
                                        (inp.get("facts") or {}).get("fact_ids", []))
    wr = [f["figure_id"] for f in inp["host"]["figures"] if f["would_reject"]]
    check(checked(text, facts, wr) == [], f"valid output: {checked(text, facts, wr)}", misses)
    check([e.payload["valid"] for e in of(events, "editor_output")] == [True],
          "the run's own Editor output is not valid", misses)
    for name, number in (("c1", 1), ("c2", 2), ("c3", 3), ("c4", 4), ("c5", 5), ("c6", 6),
                         ("c7", 7), ("c8", 8), ("c9", 9), ("c11", 11), ("c11_extra", 11)):
        found = checked(text, facts, wr, (name,))
        check(any(v.startswith(f"check {number}:") for v in found),
              f"{name}: check {number} did not fire: {found}", misses)
    # 10 and 12 are also enforced by the schema: crafted past it to reach the code check.
    bad_disposition = lambda out: out.model_copy(update={"synthesis": out.synthesis.model_copy(
        update={"disposition": "a_new_label"})})
    bad_topology = lambda out: out.model_copy(update={"audit": out.audit.model_copy(update={
        "topology": editor_mod.Topology.model_construct(note="probe", value="a_new_label")})})
    for number, update in ((10, bad_disposition), (12, bad_topology)):
        found = checked(text, facts, wr, update=update)
        check(any(v.startswith(f"check {number}:") for v in found),
              f"check {number} did not fire: {found}", misses)
    try:
        editor_mod.RingEditorOutput.model_validate(probe.ring_editor_output(text, ("c12",)))
        misses.append("the schema accepted a topology value outside its set")
    except Exception:
        pass
    events, error, bad_dir, summary = await run(editor=("c11",))
    invalid = [e.payload for e in of(events, "editor_invalid")]
    check(summary["status"] == "failed" and invalid
          and any(v.startswith("check 11:") for v in invalid[0]["violations"]),
          f"an invalid output: status {summary['status']}, {invalid}", misses)
    return f"{run_dir.name} · {bad_dir.name}", misses


async def case_20():
    ring = {(2, B): [[probe.message(turn(B, 2, ("new_argument",)))]],
            (2, C): cite_turn(C, 2, "fre-003"),
            (3, C): [[probe.message("not a ring turn")]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    if not (run_dir / "editor_input.json").exists():
        return run_dir, misses + ["no editor_input.json"]
    text, inp, ring_json = frozen(run_dir)
    fig_c = next(f for f in inp["figures"] if f["figure_id"] == C)
    check((fig_c["outcome"], fig_c.get("round_failed"), fig_c.get("failure_class"))
          == ("failed", 3, "ring_turn_invalid"), f"C's block {fig_c['outcome']}", misses)
    check([p["passage_id"] for p in fig_c["cited_passages"]] == ["fre-001", "fre-003"],
          f"C's cited {[p['passage_id'] for p in fig_c['cited_passages']]}", misses)
    facts = editor_mod.ring_check_facts(ring_json,
                                        (inp.get("facts") or {}).get("fact_ids", []))
    check(facts["degraded"] and facts["cited"][C] == {"fre-001", "fre-003"} and C in
          facts["ring_turns"], f"facts for C {facts['cited'][C]}, degraded {facts['degraded']}",
          misses)
    wr = [f["figure_id"] for f in inp["host"]["figures"] if f["would_reject"]]
    check(checked(text, facts, wr) == [], f"valid degraded output: {checked(text, facts, wr)}",
          misses)
    found = checked(text, facts, wr, ("c9",))
    check(any(v.startswith("check 9:") for v in found), f"missing_perspective unchecked {found}",
          misses)

    def c_null(out):
        figures = [f.model_copy(update={"declaration_fit": None}) if f.figure_id == C else f
                   for f in out.audit.figures]
        return out.model_copy(update={"audit": out.audit.model_copy(update={"figures": figures})})
    found = checked(text, facts, wr, update=c_null)
    check(any(v.startswith(f"check 11: {C}") for v in found),
          f"C's null declaration_fit passed: {found}", misses)
    out = json.loads((run_dir / "editor_output.json").read_text())["parsed"]
    ev = next(f for f in out["audit"]["figures"] if f["figure_id"] == C)["evidence"]
    check({e["passage_id"] for e in ev} == {"fre-001", "fre-003"}, f"C's evidence {ev}", misses)
    check(out["synthesis"]["missing_perspective"], "no missing_perspective", misses)
    return run_dir, misses


CASE_21 = {}


async def case_21():
    events, error, run_dir, summary = await run()
    CASE_21["run_dir"] = run_dir
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    bound = [e.payload for e in of(events, "editor_bound")]
    check(len(bound) == 1 and bound[0]["prompt_file"] == "prompts/editor_ring.md",
          f"editor_bound {bound}", misses)
    check([e.payload["valid"] for e in of(events, "editor_output")] == [True],
          "editor output not valid", misses)
    check(of(events, "editor_audit") and of(events, "editor_synthesis"), "no audit/synthesis",
          misses)
    trips = [e.payload["timeout_s"] for e in of(events, "round_trip") if e.role == "editor"]
    check(trips == [600], f"Editor timeouts {trips}", misses)
    check(SCRIPT.calls("editor_ring_output") and not SCRIPT.calls("editor_output"),
          "the hub-and-spoke Editor format was requested", misses)
    check("outcome" not in summary["annotations"] and summary["annotations"].get("disposition"),
          f"annotations {summary['annotations']}", misses)
    return run_dir, misses


async def case_22():
    misses = []
    run_dir = CASE_21.get("run_dir")
    if run_dir is None:
        return None, ["case 21 did not run"]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        loaded = editor_replay.check(run_dir)
    printed = out.getvalue()
    check(loaded is not None and "prompt file         prompts/editor_ring.md" in printed
          and "topology            token_ring" in printed, f"--check printed {printed!r}", misses)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / run_dir.name
        shutil.copytree(run_dir, copy)
        with (copy / "editor_input.json").open("a", encoding="utf-8") as f:
            f.write(" ")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            refused = editor_replay.check(copy)
        check(refused is None and "SHA-256 mismatch" in out.getvalue(),
              f"a tampered input was not refused: {out.getvalue()!r}", misses)
    if loaded is None:
        return run_dir, misses
    events = []
    async for event in relay(lambda trace: editor_replay.replay(trace, loaded),
                             "ring_run_probe replay (6c)", render=lambda e: e):
        events.append(event)
    bound = [e.payload for e in of(events, "editor_bound")]
    check(bound and bound[0]["prompt_file"] == "prompts/editor_ring.md",
          f"replay bound {bound}", misses)
    check([e.payload["valid"] for e in of(events, "editor_output")] == [True],
          "the replay's output is not valid", misses)
    return f"{run_dir.name} → {events[0].run_id}", misses


async def case_23():
    # Round 2: B (seat 1) declares a change with no reason; everyone else no_material_change.
    ring = {(2, B): [[probe.message(turn(B, 2, ("changed_position",)))]]}
    events, error, run_dir, summary = await run(ring)
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    check(not of(events, "figure_failed"), "a figure was failed", misses)
    notices = [e for e in of(events, "ring_notice", B, 2)
               if e.payload["kind"] == "declaration_inconsistent"]
    check(len(notices) == 1 and "change_reasons" in notices[0].payload["reason"],
          f"B's notices {[e.payload for e in of(events, 'ring_notice', B)]}", misses)
    s = stops(events)
    check(s[2]["votes"][B] == "other" and s[2]["decision"] == "continue"
          and s[2]["reason"] == "no_stop_signal", f"round 2 {s[2]['votes']} {s[2]['reason']}",
          misses)
    check(sorted(s) == [1, 2, 3] and s[3]["reason"] == "round_cap"  # the last round: the cap comes first
          and s[3]["signals"] == ["all_no_material_change"],
          f"stops {[(r, s[r]['reason']) for r in sorted(s)]}", misses)
    if (run_dir / "editor_input.json").exists():
        _, inp, _ = frozen(run_dir)
        b2 = next(t for r in inp["ring"]["rounds"] if r["round"] == 2 for t in r["turns"]
                  if t["figure_id"] == B)
        check(b2["outcome"] == "contributed" and b2["turn"]["declarations"] == ["changed_position"]
              and [n["kind"] for n in b2["notices"]] == ["declaration_inconsistent"],
              f"Editor input turn {b2.get('notices')}", misses)
    else:
        misses.append("no editor_input.json")
    check([e.payload["valid"] for e in of(events, "editor_output")] == [True],
          "the Editor did not run valid", misses)
    return run_dir, misses


async def case_24():
    misses = []
    q = {"to": B, "text": "Why?", "quote": QUOTE_1, "from_challenge": None}
    c = {"to": B, "claim": "probe", "quote": QUOTE_1}
    for body, ref in (({"question": q}, "q2.1"), ({"question": None, "challenges": [c]}, "c2.1.1")):
        try:
            got = editor_mod._turn_outcomes(body, [], 2, 1, set())
            misses.append(f"{ref} dropped without a notice was reported as {got}")
        except AssertionError as error:
            check(ref in str(error) and "registry bug" in str(error),
                  f"the assertion does not name {ref}: {error}", misses)
    noticed = [{"kind": "limit_exceeded", "figure": A, "ref": "q2.1", "reason": "probe"}]
    got = editor_mod._turn_outcomes({"question": q}, noticed, 2, 1, set())
    check(got["question"] == {"id": "q2.1", "notice": "limit_exceeded", "reason": "probe"},
          f"a noticed question: {got['question']}", misses)
    got = editor_mod._turn_outcomes({"question": None, "challenges": [c]}, [], 2, 1, {"c2.1.1"})
    check(got["challenges"] == [{"id": "c2.1.1", "outcome": "registered"}],
          f"a registered challenge: {got['challenges']}", misses)
    return "-", misses


async def case_25():
    mill = probe.GROUNDED
    first = [[probe.message({k: mill[k] for k in probe.contribution()})]]
    events, error, run_dir, summary = await run({(2, B): [[probe.message(mill)]]}, {B: first})
    misses, flag = [], "insufficiency_beside_grounded"
    check(summary["status"] == "complete" and "degraded" not in summary["annotations"]
          and not of(events, "figure_failed"), f"{summary['status']} {error}", misses)
    check(len(of(events, "ring_turn", rnd=2)) == 4 and len(of(events, "ring_turn", rnd=3)) == 4,
          "not four figures in rounds 2 and 3", misses)
    said = [e.payload["turn"] for e in of(events, "ring_turn", B, 2)]
    check(said == [{"schema_version": 4, **mill}], f"stored {said}", misses)
    got = [(e.payload["kind"], e.payload["reason"]) for e in of(events, "ring_notice", B, 2)]
    check(got == [("declaration_inconsistent", "insufficiency is given only when the status is "
                   "insufficient_corpus_basis (status grounded)")], f"notices {got}", misses)
    votes = stops(events)[2]["votes"]
    check(votes[B] == "other" and stops(events)[2]["decision"] == "continue", f"{votes}", misses)
    flags = {(e.figure, e.round) for e in of(events, "citation_check") if e.payload.get(flag)}
    check(flags == {(B, None), (B, 2)}, f"flagged {flags}", misses)
    report = json.loads((run_dir / "detective.json").read_text())
    check(report["run_level"]["signals"].get(flag) == 2, "the Detective's signals", misses)
    return run_dir, misses


def rounds_stamped(events):
    """Each figure event up to ring_complete whose round is not what it should be: null before the
    first round_complete (round 1), else 1 + the round_complete events seen."""
    wrong, done = [], 0
    for e in events:
        if e.type == "ring_complete":
            break
        if e.type == "round_complete":
            done += 1
        elif e.figure is not None:
            want = None if done == 0 else done + 1
            if e.round != want:
                wrong.append((e.seq, e.type, e.figure, e.round, want))
    return wrong


async def case_26():
    import openai
    misses = []
    real = CLIENT.responses.with_raw_response.create
    held = {}

    async def create(**request):  # the Oracle refuses "telegraph"; C's round 2 spends the cap
        if request["text"]["format"]["name"] == "oracle_answer" and \
                "telegraph" in request["input"][0]["content"]:
            raise openai.BadRequestError("probe 400", response=probe.httpx2.Response(
                400, request=probe.REQUEST), body=None)
        raw = await real(**request)
        last = SCRIPT.log[-1]
        if (last["fmt"], last["fid"], last["round"], last["trip"]) == ("ring_turn", C, 2, 1) \
                and "trace" in held:
            held["trace"].add_spend(held["trace"].run_cap_usd)
        return raw
    CLIENT.responses.with_raw_response.create = create
    try:
        SCRIPT.reset({(2, B): [[ask("telegraph")], [probe.message(turn(B, 2))]]})
        failed = await probe.run_case(probe.Scenario(scores=RING_SCORES))
        SCRIPT.reset({(2, C): [[probe.call("search_my_corpus", 1, query="mind and judgement")],
                               [probe.message(turn(C, 2))]]})
        spent = await probe.run_case(probe.Scenario(scores=RING_SCORES),
                                     configure=lambda trace: held.update(trace=trace))
    finally:
        CLIENT.responses.with_raw_response.create = real
    for name, (events, error, run_dir, summary), kind, fid in (
            ("oracle", failed, "oracle_failed", B), ("budget", spent, "budget_exhausted", C)):
        wrong = rounds_stamped(events)
        check(not wrong, f"{name} run: {len(wrong)} events off their round, e.g. {wrong[:3]}",
              misses)
        seen = [(e.figure, e.round) for e in events if e.type == kind]
        check(seen == [(fid, 2)], f"{name} run: {kind} {seen} (want [({fid!r}, 2)])", misses)
        later = [e for e in events if e.figure and e.round == 2]
        check(any(e.type == "round_trip" for e in later),
              f"{name} run: no round 2 round_trip carries its round", misses)
    check(spent[3]["status"] == "failed" and failed[3]["status"] == "complete",
          f"statuses {failed[3]['status']} {spent[3]['status']}", misses)
    return spent[2], misses


# P11-A (S1): what each seat's requests are named by (text.format.name); a ring run with research
SEATS = {"host": ("host_triage", "host_classification", "host_cast", "host_intervention"),
         "figure": ("contribution", "ring_turn"), "oracle": ("oracle_answer",),
         "researcher": ("researcher_output",), "editor": ("editor_ring_output",),
         "detective": ("detective_output",)}


async def case_27():
    """P11-A (S1): every request of an offline ring run, every seat, says store false and asks for
    the reasoning's encrypted_content; the strict fakes refuse a reasoning item sent back without
    it, so a multi-trip turn completes only if the include did its work."""
    import os
    misses, sent = [], []
    real = CLIENT.responses.with_raw_response.create

    async def create(**request):
        sent.append(json.loads(json.dumps({k: v for k, v in request.items() if k != "timeout"})))
        return await real(**request)
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # the Researcher's: never the real terms
    terms.write_text(f"# probe only\n{probe.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    CLIENT.responses.with_raw_response.create = create
    try:
        SCRIPT.reset({(2, B): [[ask("telegraph")], [probe.message(turn(B, 2))]]})
        events, error, run_dir, summary = await probe.run_case(
            probe.Scenario(scores=RING_SCORES, research=True))
    finally:
        CLIENT.responses.with_raw_response.create = real
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    names = {r["text"]["format"]["name"] for r in sent}
    for seat, formats in SEATS.items():
        check(names & set(formats), f"no {seat} request in the run ({sorted(names)})", misses)
    wrong = [(r["text"]["format"]["name"], r.get("store", "absent"), r.get("include", "absent"))
             for r in sent if r.get("store") is not False
             or r.get("include") != ["reasoning.encrypted_content"]]
    check(sent and not wrong, f"{len(wrong)} of {len(sent)} requests without both keys, e.g. "
                              f"{wrong[:3]}", misses)
    raws = [doc["request"] for doc in (json.loads(f.read_text()) for f in (run_dir / "raw").iterdir())
            if isinstance(doc, dict) and "request" in doc]
    check(raws and all(r.get("store") is False for r in raws),
          f"raw/: {sum(r.get('store') is not False for r in raws)} of {len(raws)} requests stored",
          misses)
    back = [(r["text"]["format"]["name"], i) for r in sent for i in r["input"]
            if isinstance(i, dict) and i.get("type") == "reasoning"]
    check({n for n, _ in back} >= {"contribution", "ring_turn", "researcher_output"},
          f"reasoning items sent back only in {sorted({n for n, _ in back})}", misses)
    check(back and all(i.get("encrypted_content") for _, i in back),
          f"{sum(not i.get('encrypted_content') for _, i in back)} reasoning items sent back bare",
          misses)
    multi = [(e.figure, e.round) for e in of(events, "round_trip")
             if e.role == "figure" and e.payload["trip"] >= 2]
    check((B, 2) in multi and of(events, "ring_turn", B, 2),
          f"B's round 2 turn: trips beyond the first {multi}", misses)
    check(len(of(events, "contribution")) == 4 and {f for f, r in multi if r is None} == set(CAST),
          f"round 1: multi-trip turns completed by {sorted({f for f, r in multi if r is None})}",
          misses)
    return run_dir, misses


def raw_requests(run_dir):
    """(format name, request) of every request raw/ holds, in file order."""
    out = []
    for f in sorted((run_dir / "raw").iterdir()):
        doc = json.loads(f.read_text())
        if isinstance(doc, dict) and isinstance(doc.get("request"), dict):
            out.append((doc["request"]["text"]["format"]["name"], doc["request"]))
    return out


def base_ring_instructions(fid):
    """A ring turn's instructions as the base composed them, for the same inputs: the stand-in
    (this run's arm, adopted) and the filled ring prompt, nothing after it."""
    return figure_turn.fill_prompt(probe.fake_load_figure(fid, probe.MODEL)["manifest"],
                                   probe.fake_load_context(fid), "A",
                                   appendix=figure_turn.fill_ring_prompt(),
                                   dossier=figure_turn.arm_slot(fid, "adopted"))


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def case_28():
    """P11-A_02 (S3): the stance. Collegiate: every ring turn's instructions are the base's, by
    SHA-256. Adversarial: the appendix in every round 2+ figure request and in no other (raw
    files scanned), and the Editor's input blind to it. Hub-and-spoke: applied false, no appendix.
    The annotation in every way a run ends, and each ring turn_view's stance."""
    import openai
    misses = []
    appendix = figure_turn.fill_stance_appendix()
    app_sha = sha(appendix)
    check(figure_turn.ring_appendix("collegiate") == figure_turn.fill_ring_prompt()
          and figure_turn.stance_appendix_sha256("collegiate") is None, "collegiate adds something",
          misses)
    check("{" not in appendix and f"rounds 2 to {ring_rules.LAST_ROUND}," in appendix
          and figure_turn.stance_appendix_sha256("adversarial") == app_sha,
          "the appendix is not filled with the last round", misses)
    moving = {(2, f): [[probe.message(turn(f, 2, ("new_argument",)))]] for f in CAST}  # 3 rounds
    runs = {}
    for name, scores, stance in (("collegiate", RING_SCORES, "collegiate"),
                                 ("adversarial", RING_SCORES, "adversarial"),
                                 ("hub", HUB_SCORES, "adversarial")):
        SCRIPT.reset(moving)
        runs[name] = await probe.run_case(probe.Scenario(scores=scores), stance=stance)
    SCRIPT.reset()  # round 1 hard-fails: two invalid contributions
    runs["round 1"] = await probe.run_case(probe.Scenario(scores=RING_SCORES, figure={
        B: "invalid", C: "invalid"}), stance="adversarial")
    refused = openai.BadRequestError("probe 400", response=probe.httpx2.Response(
        400, request=probe.REQUEST), body=None)
    runs["host"] = await probe.run_case(probe.Scenario(errors={("host_triage", 1): [refused]}),
                                        stance="adversarial")
    want = {"collegiate": ("complete", "collegiate", True, None),
            "adversarial": ("complete", "adversarial", True, None),
            "hub": ("complete", "adversarial", False, "hub_and_spoke"),
            "round 1": ("failed", "adversarial", False, "ended_in_round_1"),
            "host": ("failed", "adversarial", False, "ended_at_host")}
    for name, (status, chosen, applied, reason) in want.items():
        events, error, run_dir, summary = runs[name]
        check(summary["status"] == status, f"{name}: status {summary['status']} {error}", misses)
        got = summary["annotations"].get("stance")
        check(got == {"chosen": chosen, "applied": applied, "reason": reason,
                      "appendix_sha256": app_sha if chosen == "adversarial" else None},
              f"{name}: the stance annotation {got}", misses)
        check(summary["schema_version"] == "17", f"{name}: schema {summary['schema_version']}", misses)
        views_ = [e.payload.get("stance") for e in of(events, "turn_view")]
        check(views_ == [chosen] * len(views_) and bool(views_) == applied,
              f"{name}: turn_view stances {views_}", misses)
        requests = raw_requests(run_dir)
        for fmt, request in requests:
            text = json.dumps(request, ensure_ascii=False)
            has = "This debate is adversarial." in text or "STANCE — adversarial" in text
            if fmt == "ring_turn" and name == "adversarial":
                check(request["instructions"].endswith("\n\n" + appendix),
                      f"{name}: a ring turn request without the appendix after the ring prompt",
                      misses)
            else:
                check(not has, f"{name}: the appendix in a {fmt} request", misses)
            if fmt in ("editor_ring_output", "editor_output", "detective_output") or \
                    fmt.startswith("host"):
                check("adversarial" not in text, f"{name}: the stance in a {fmt} request", misses)
        if (run_dir / "editor_input.json").exists():
            check("adversarial" not in (run_dir / "editor_input.json").read_text(),
                  f"{name}: the stance in editor_input.json", misses)
        fmts = {fmt for fmt, _ in requests}
        if name in ("collegiate", "adversarial"):
            check({"ring_turn", "contribution", "oracle_answer", "editor_ring_output",
                   "detective_output", "host_triage", "host_intervention"} <= fmts,
                  f"{name}: requests scanned {sorted(fmts)}", misses)
            rounds = sorted({e.payload["round"] for e in of(events, "turn_view")})
            check(rounds == [2, 3], f"{name}: ring rounds {rounds}", misses)
    events, error, run_dir, summary = runs["collegiate"]
    bases = {fid: sha(base_ring_instructions(fid)) for fid in CAST}
    ring_turns = [(r["instructions"], r) for fmt, r in raw_requests(run_dir) if fmt == "ring_turn"]
    differ = [i for i, (text, _) in enumerate(ring_turns)
              if sha(text) not in bases.values() or "STANCE" in text]
    check(ring_turns and not differ, f"collegiate: {len(differ)} of {len(ring_turns)} ring turn "
                                     "instructions are not the base's", misses)
    for e, composed in views(run_dir, events):
        check(sha(composed["instructions"]) == bases[e.figure],
              f"collegiate: {e.figure} r{e.payload['round']}: instructions ≠ the base's", misses)
    return runs["adversarial"][2], misses


async def run_body(body, note):
    """One relayed run; every pause answered by run_deliberation's scripted protocol."""
    import scripts.run_deliberation as rd
    events, error = [], None
    try:
        async for event in relay(body, note, render=lambda e: e):
            events.append(event)
            if event.type == "awaiting_user":
                with contextlib.redirect_stdout(io.StringIO()):  # its banner is the terminal's
                    await rd.scripted_pause(event, "probe clarify")
    except Exception as exc:
        error = repr(exc)
    run_dir = probe.run_folder(events[0].run_id)
    return events, error, run_dir, json.loads((run_dir / "summary.json").read_text())


async def case_29():
    """P11-A_02 (S3 d): a host-only run replayed with each stance: the same Host record in both
    (and as the source's); the stance applied in each, its appendix only in the adversarial one."""
    from choir import deliberation
    misses = []
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES)
    SCRIPT.reset()
    src = await run_body(lambda trace: deliberation.host_only_run(trace, probe.QUESTION,
                                                                  interactive=True), "probe host-only")
    check(src[1] is None and "stance" not in src[3]["annotations"],
          f"host-only: {src[1]} {src[3]['annotations'].get('stance')}", misses)
    out = {}
    for stance in ("collegiate", "adversarial"):
        SCRIPT.reset()
        out[stance] = await run_body(lambda trace, s=stance: deliberation.replay_run(
            trace, src[2].name, stance=s), f"probe replay {stance}")
    record = lambda run: [e.payload for e in run[0] if e.type == "host_decision_record"]
    check(record(out["collegiate"]) == record(out["adversarial"]) == record(src)
          and len(record(src)) == 1, "the replays' Host records differ", misses)
    for stance, (events, error, run_dir, summary) in out.items():
        check(summary["status"] == "complete", f"{stance}: {summary['status']} {error}", misses)
        got = summary["annotations"].get("stance") or {}
        check((got.get("chosen"), got.get("applied")) == (stance, True), f"{stance}: {got}", misses)
        found = [fmt for fmt, r in raw_requests(run_dir)
                 if "This debate is adversarial." in json.dumps(r, ensure_ascii=False)]
        check(set(found) == ({"ring_turn"} if stance == "adversarial" else set()),
              f"{stance}: the appendix in {sorted(set(found))}", misses)
        check(not [e for e in events if e.role == "host" and e.type == "round_trip"],
              f"{stance}: a Host call in a replay", misses)
    return out["adversarial"][2], misses


async def case_30():
    """P11-A_02 (S5): "programmers", the plural of a spelled term, in Marcus's round 2 turn: a breach
    on his compiled Horizon, unbridged, a hard finding for the Detective; "values" beside it is not."""
    from epistemic import horizon
    misses = []
    marcus = json.loads((horizon.HORIZONS_DIR / "compiled" / "marcus_aurelius.json").read_text())
    direct = [(h["matched_surface"], h["lineages"]) for h in horizon.find_breaches(
        "Programmers have values.", marcus)]
    check(direct == [("programmers", ["computing"])], f"on his compiled Horizon: {direct}", misses)
    words = "Programmers and their values: I know nothing of programmers."
    events, error, run_dir, summary = await run({(2, A): [[probe.message(turn(A, 2, position=words))]]})
    rec = reconciliation(events, A, 2) or {}
    unbridged = [h["matched_surface"] for h in rec.get("unbridged", [])]
    check(unbridged == ["programmers", "programmers"], f"Marcus's round 2 unbridged: {unbridged}", misses)
    report = json.loads((run_dir / "detective.json").read_text())
    hard = [h for turn in report["figures"].get(A, []) for h in turn.get("hard", [])]
    check([(h["surface"], h["lineages"]) for h in hard] == [("programmers", ["computing"])] * 2
          and report["run_level"]["figures_with_hard"] == [A],
          f"the Detective's hard findings: {[(h['surface'], h['lineages']) for h in hard]}", misses)
    return run_dir, misses


def file_sha(rel):
    return hashlib.sha256((Path(figure_turn.REPO) / rel).read_bytes()).hexdigest()


async def case_31():
    """P12-A_01b (S1): every prompt file a figure turn, an Oracle request and the Researcher were
    built from, recorded by the hash of its file; and each figure turn's instructions as sent."""
    import os
    misses = []
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"
    terms.write_text(f"# probe only\n{probe.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    standin, ring, appendix = ("prompts/figure_standin.md", "prompts/figure_ring.md",
                               "prompts/figure_ring_adversarial.md")
    runs = {}
    try:
        for stance in ("collegiate", "adversarial"):
            SCRIPT.reset({(2, B): [[ask("telegraph")], [probe.message(turn(B, 2))]],
                          **{(2, f): [[probe.message(turn(f, 2, ("new_argument",)))]]
                             for f in (A, C, D)}},
                         {A: contribution_with(A, "steam engine")})
            runs[stance] = await probe.run_case(probe.Scenario(scores=RING_SCORES, research=True),
                                                stance=stance)
    finally:
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    for stance, (events, error, run_dir, summary) in runs.items():
        check(summary["status"] == "complete", f"{stance}: {summary['status']} {error}", misses)
        bound = of(events, "figure_bound")
        rounds = sorted({e.round or 1 for e in bound})
        check(len(bound) >= 8 and rounds[0] == 1 and 2 in rounds,
              f"{stance}: figure turns bound in rounds {rounds} ({len(bound)})", misses)
        for e in bound:
            r = e.round or 1
            want = {standin} | ({ring} if r >= 2 else set()) | (
                {appendix} if r >= 2 and stance == "adversarial" else set())
            got = e.payload.get("prompts") or {}
            check(set(got) == want, f"{stance} {e.figure} r{r}: prompts {sorted(got)}, want "
                                    f"{sorted(want)}", misses)
            wrong = [k for k, v in got.items() if v != file_sha(k)]
            check(not wrong, f"{stance} {e.figure} r{r}: hashes not the file's: {wrong}", misses)
            trip = next((t for t in events if t.type == "round_trip" and t.figure == e.figure
                         and t.role == "figure" and t.seq > e.seq and t.round == e.round), None)
            sent = json.loads((run_dir / "raw" / trip.payload["raw_file"]).read_text())["request"] \
                if trip else {}
            check(e.payload.get("instructions_sha256") == sha(sent.get("instructions", "")),
                  f"{stance} {e.figure} r{r}: instructions_sha256 is not the sent instructions'", misses)
        oracles = of(events, "oracle_request")
        check(len(oracles) >= 2 and {e.round or 1 for e in oracles} >= {1, 2},
              f"{stance}: Oracle requests in rounds {sorted({e.round or 1 for e in oracles})}", misses)
        for e in oracles:
            check((e.payload.get("prompt_file"), e.payload.get("prompt_sha256"))
                  == ("prompts/oracle.md", file_sha("prompts/oracle.md")),
                  f"{stance}: oracle_request {e.payload['number']} names "
                  f"{e.payload.get('prompt_file')} {str(e.payload.get('prompt_sha256'))[:12]}", misses)
        research = of(events, "research_input")
        check(research and all((e.payload.get("prompt_file"), e.payload.get("prompt_sha256"))
                               == ("prompts/researcher.md", file_sha("prompts/researcher.md"))
                               for e in research),
              f"{stance}: research_input prompt {[(e.payload.get('prompt_file')) for e in research]}",
              misses)
    return runs["adversarial"][2], misses


def solo_detective():
    """The Detective's canned output for a run with no answer: a soft finding in A's round 1, a
    ledger item (noticed: there is no answer to anchor it in)."""
    return {"findings": [{"turn": {"figure_id": A, "round": 1}, "quote": "judge what is yours",
                          "reason": "probe", "kind": "modern_knowledge", "confidence": "low"}],
            "bridges": [],
            "ledger": [{"quote": "judge what is yours", "figures": [A],
                        "turns": [{"figure_id": A, "round": 1}], "passages": [], "facts": [],
                        "reason": "probe", "status": "traced"}]}


def tree_sha(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def by_turn(run_dir, fmt):
    """(figure, trip) → request minus model, model; of every `fmt` request in raw/, in file order."""
    out = {}
    for f in sorted((run_dir / "raw").iterdir()):
        doc_ = json.loads(f.read_text())
        req = doc_.get("request") if isinstance(doc_, dict) else None
        if not isinstance(req, dict) or req["text"]["format"]["name"] != fmt:
            continue
        fid = f.name.split("-")[1] if fmt != "oracle_answer" else f.name.split("-")[1]
        trip = int(f.name.rsplit("-rt", 1)[1].split(".")[0]) if "-rt" in f.name else 1
        out.setdefault((fid, trip), []).append(req)
    return out


async def case_32():
    """P12-A_01b (S2): the solo arm, offline."""
    from choir import deliberation, scorecard
    from choir import view as view_mod
    from choir.veneer import script as veneer_script
    from core.config import LUNA, SOLO
    from scripts import run_report
    misses = []
    round1 = {A: [[probe.call("open_passage", 1, passage_id=f"{probe.PREFIX[A]}-001"),
                   ask("academy", where=f"{probe.NAMES[B]}'s pupils spoke of it", n=2)],
                  [probe.message({**probe.contribution("grounded", cited=[f"{probe.PREFIX[A]}-001"]),
                                  "position": "In round 1: judge what is yours."})]]}
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES, research=True)
    SCRIPT.reset()
    src = await run_body(lambda t: deliberation.host_only_run(t, probe.QUESTION, interactive=True),
                         "probe host-only (ring)")
    SCRIPT.reset(None, round1)
    ring = await run_body(lambda t: deliberation.replay_run(t, src[2].name, arm="adopted"),
                          "probe ring replay")
    saved_detective = probe.DETECTIVE_OUTPUT
    probe.DETECTIVE_OUTPUT = solo_detective()
    solos = {}
    try:
        for name in ("terra", "astra"):
            SCRIPT.reset(None, round1)
            solos[name] = await run_body(lambda t, n=name: deliberation.solo_run(t, src[2].name, n),
                                         f"probe solo {name}")
    finally:
        probe.DETECTIVE_OUTPUT = saved_detective
    ring_r1 = by_turn(ring[2], "contribution")
    for name, (events, error, run_dir, summary) in solos.items():
        notes = summary["annotations"]
        check(summary["status"] == "complete", f"{name}: {summary['status']} {error}", misses)
        mine = by_turn(run_dir, "contribution")
        check(set(mine) == set(ring_r1) and len(mine) >= 8,
              f"{name}: figure requests {sorted(mine)} vs the ring's round 1 {sorted(ring_r1)}", misses)
        for key in mine:
            a, b = mine[key], ring_r1.get(key, [])
            same = [{k: v for k, v in x.items() if k != "model"} for x in a] == \
                   [{k: v for k, v in x.items() if k != "model"} for x in b]
            check(same, f"{name} {key}: the request differs from the ring's round 1 beyond its model",
                  misses)
            check({x["model"] for x in a} == {SOLO[name].model} and {x["model"] for x in b} == {LUNA},
                  f"{name} {key}: models {[x['model'] for x in a]} vs {[x['model'] for x in b]}", misses)
        oracles = [json.loads(f.read_text())["request"] for f in sorted((run_dir / "raw").iterdir())
                   if "oracle-rt" in f.name]
        check(oracles and {r["model"] for r in oracles} == {LUNA},
              f"{name}: Oracle models {sorted({r['model'] for r in oracles})}", misses)
        sent = [r for r in oracles if "academy" in json.dumps(r)]
        ring_sent = [json.loads(f.read_text())["request"] for f in sorted((ring[2] / "raw").iterdir())
                     if "oracle-rt" in f.name and "academy" in f.read_text()]
        check(sent and "[name]" in json.dumps(sent[0]) and probe.NAMES[B] not in json.dumps(sent[0])
              and [{k: v for k, v in r.items()} for r in sent] == ring_sent,
              f"{name}: the Oracle request naming a fellow figure is not redacted as the ring's", misses)
        kinds = {e.type for e in events}
        check(not kinds & {"editor_input", "editor_output", "turn_view", "ring_turn", "round_complete",
                           "ring_complete"} and not (run_dir / "ring.json").exists(),
              f"{name}: an Editor or a later round ran: {sorted(kinds & {'editor_input', 'turn_view'})}",
              misses)
        done = next((e.payload for e in events if e.type == "run_complete"), {})
        det = json.loads((run_dir / "detective.json").read_text())
        dinput = json.loads((run_dir / "detective_input.json").read_text())
        check(done.get("topology") == "solo" and notes.get("topology") == "solo"
              and det["run"]["topology"] == "solo" and dinput["provenance"]["topology"] == "solo"
              and det["run"].get("audited_after") == "independent_baseline",
              f"{name}: topology {done.get('topology')} {notes.get('topology')} "
              f"{det['run']['topology']} {dinput['provenance']['topology']}", misses)
        check(dinput["answer"] is None and len(dinput["turns"]) == 4
              and {t["round"] for t in dinput["turns"]} == {1},
              f"{name}: the Detective's input: answer {dinput['answer']!r}, "
              f"{len(dinput['turns'])} turns", misses)
        mp = det["model_pass"]
        check(mp["status"] == "ok" and mp["soft_findings_by_turn"].get(f"{A}:1")
              and mp["groundedness"]["ratio"] is None
              and any(n["reason"] == "no answer in the input" for n in mp["notices"]),
              f"{name}: model pass {mp['status']} soft {list(mp.get('soft_findings_by_turn', {}))} "
              f"Groundedness {mp.get('groundedness', {}).get('ratio')!r}", misses)
        cap = {"terra": 0.50, "astra": 2.00}[name]
        check((notes.get("run_cap_usd"), notes.get("run_cap_source")) == (cap, "solo")
              and "fault_injection" not in notes, f"{name}: cap {notes.get('run_cap_usd')} "
                                                  f"{notes.get('run_cap_source')}", misses)
        check(notes.get("solo") == {"model": SOLO[name].model,
                                    "reasoning_effort": SOLO[name].reasoning_effort}
              and notes.get("stance") == {"chosen": None, "applied": False, "reason": "solo",
                                          "appendix_sha256": None},
              f"{name}: annotations solo {notes.get('solo')} stance {notes.get('stance')}", misses)
        baseline = json.loads((run_dir / "baseline.json").read_text())
        check(baseline["topology"] == "solo" and summary["config"]["solo"][name]["model"] ==
              SOLO[name].model, f"{name}: baseline {baseline['topology']}", misses)
        card = scorecard.build_scorecard(run_dir)
        html = run_report.render(card)
        check(card["facts"]["topology"] == "solo" and "Four figures alone; no answer was written" in html
              and "debated" not in html and "token-ring" not in html.split("<footer")[0].split("</header>")[0],
              f"{name}: the report: topology {card['facts']['topology']}", misses)
        loaded = view_mod.load_view(run_dir)
        v = loaded["view"]
        check(v["run"].get("topology") == "solo" and not v["rounds"]
              and all(t["round"] is None for t in v["turns"])
              and loaded["script"]["opens_round_1"] is None,
              f"{name}: the view: {v['run'].get('topology')} rounds {len(v['rounds'])} "
              f"turn rounds {sorted({str(t['round']) for t in v['turns']})}", misses)
    # one failed figure degrades; two hard-fail; a hub source and a proceed-less one are refused
    for figs, want in (({B: "invalid"}, ("complete", "degraded")),
                       ({B: "invalid", C: "invalid"}, ("failed", "hard_fail"))):
        probe.SCENARIO = probe.Scenario(scores=RING_SCORES, research=True, figure=figs)
        SCRIPT.reset()
        events, error, run_dir, summary = await run_body(
            lambda t: deliberation.solo_run(t, src[2].name, "terra"), "probe solo failing")
        outcome = next((e.payload["run_outcome"] for e in events if e.type == "independent_baseline"),
                       None)
        check((summary["status"], outcome) == want, f"solo with {sorted(figs)} failing: "
                                                    f"{summary['status']} {outcome}", misses)
    probe.SCENARIO = probe.Scenario(scores=HUB_SCORES)
    SCRIPT.reset()
    hub = await run_body(lambda t: deliberation.host_only_run(t, probe.QUESTION, interactive=True),
                         "probe host-only (hub)")
    ended = src[2].parent / (src[2].name[:-8] + "0bad0bad")
    shutil.copytree(src[2], ended)
    lines = [json.loads(x) for x in (ended / "events.jsonl").read_text().splitlines()]
    for e in lines:
        if e["type"] == "host_decision_record":
            e["payload"]["triage"]["outcome"] = "answer_directly"
    (ended / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in lines))
    for source, why in ((hub[2].name, "not a token-ring"), (ended.name, "did not proceed")):
        SCRIPT.reset()
        events, error, run_dir, summary = await run_body(
            lambda t, x=source: deliberation.solo_run(t, x, "terra"), "probe solo refused")
        f = summary["annotations"].get("failure") or {}
        check(summary["status"] == "failed" and f.get("class") == "replay_refused"
              and why in (f.get("error") or "")
              and not [e for e in events if e.type == "round_trip"],
              f"solo on a source that {why}: {summary['status']} {f.get('class')} {f.get('error')}",
              misses)
    return solos["terra"][2], misses


async def case_33():
    """P12-A_01b (S3): the openings write-up, offline."""
    from choir import deliberation
    from scripts.intervention_probe import YES
    misses = []
    sentinel = "ROUNDTWOSENTINEL"
    # P12-A_02: the source has a pre-panel pack and facts appended after round 1 (a replay re-emits the
    # pack, so its intervention numbers after it).
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES, research=True)
    SCRIPT.reset()
    src = await run_body(lambda t: deliberation.host_only_run(t, probe.QUESTION, interactive=True),
                         "probe host-only (ring, pack)")
    later = f"{probe.PREFIX[B]}-005"  # cited in round 2 alone
    ring_script = {(2, B): cite_turn(B, 2, later, ("new_argument",),
                                     position=f"{sentinel} holds that judgement governs."),
                   **{(2, f): [[probe.message(turn(f, 2, ("new_argument",)))]] for f in (A, C, D)}}
    # The replay's Researcher call is the intervention's: research=False tells the fake so (the pack is
    # the host-only run's, frozen in its choir_input).
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES, intervention={1: YES})
    SCRIPT.reset(ring_script)
    adv = await run_body(lambda t: deliberation.replay_run(t, src[2].name, arm="adopted",
                                                           stance="adversarial"), "probe adversarial")
    check(adv[3]["status"] == "complete", f"the source: {adv[3]['status']} {adv[1]}", misses)
    changed = [e.payload for e in adv[0] if e.type == "substrate_changed"]
    src_packs = [e.payload for e in adv[0] if e.type == "fact_pack" and "stage" not in e.payload]
    staged = [e.payload for e in adv[0] if e.type == "fact_pack" and "stage" in e.payload]
    check(src_packs and staged and changed, f"the source: {len(src_packs)} pre-panel packs, {len(staged)} "
                                            f"staged, {len(changed)} substrate_changed", misses)
    # One line of the appended view, with nothing JSON would escape, so a scan of a JSON file finds it
    lines_ = [x for x in (changed[0]["appended_facts"]["view_text"] if changed else "").splitlines()
              if len(x) > 20 and '"' not in x and "\\" not in x and x.isascii()]
    appended = max(lines_, key=len) if lines_ else None
    check(bool(appended), "the source has no appended facts", misses)
    check(appended is None or appended in (adv[2] / "events.jsonl").read_text(),
          "the appended line is not findable in the source's own events", misses)
    ring_text = (adv[2] / "editor_input.json").read_text() + (adv[2] / "events.jsonl").read_text()
    check(sentinel in ring_text and later in (adv[2] / "editor_input.json").read_text(),
          "the source lacks the planted round-2 sentinel or round-2 passage", misses)
    before = tree_sha(adv[2])
    SCRIPT.reset()
    events, error, run_dir, summary = await run_body(
        lambda t: deliberation.openings_run(t, adv[2].name), "probe openings")
    notes = summary["annotations"]
    check(summary["status"] == "complete", f"openings: {summary['status']} {error}", misses)
    check(tree_sha(adv[2]) == before, "the source folder changed", misses)
    ed_in = (run_dir / "editor_input.json").read_text()
    det_in = (run_dir / "detective_input.json").read_text()
    raw_events = (run_dir / "events.jsonl").read_text()
    for label, text in (("Editor input", ed_in), ("Detective input", det_in), ("events", raw_events)):
        check(sentinel not in text, f"the round-2 sentinel in the openings run's {label}", misses)
        check(appended not in text, f"the appended facts in the openings run's {label}", misses)
        if label != "events":  # round 1's own search results may list it: surfaced, never cited
            check(later not in text, f"a passage cited only in round 2 in the openings run's {label}",
                  misses)
    ed = json.loads(ed_in)
    src_events = [json.loads(x) for x in (adv[2] / "events.jsonl").read_text().splitlines()]
    r1 = {e["figure"]: e["payload"]["contribution"] for e in src_events if e["type"] == "contribution"}
    ring_in = json.loads((adv[2] / "editor_input.json").read_text())
    ring_cited = {f["figure_id"]: f["cited_passages"] for f in ring_in["figures"]}
    for f in ed["figures"]:
        fid = f["figure_id"]
        check(f["contribution"]["position"] == r1[fid]["position"]
              and f["cited_passages"] == ring_cited[fid][:len(f["cited_passages"])]
              and f["cited_passages"],
              f"openings: {fid}'s contribution or passages are not its round 1's", misses)
    bound = next(e.payload for e in events if e.type == "editor_bound")
    fmts = [fmt for fmt, _ in raw_requests(run_dir)]
    check(bound["prompt_file"] == "prompts/editor_hub.md" and "editor_output" in fmts
          and "editor_ring_output" not in fmts and not {"contribution", "ring_turn", "oracle_answer"} & set(fmts),
          f"openings: prompt {bound['prompt_file']} requests {fmts}", misses)
    dinput = json.loads(det_in)
    check(len(dinput["turns"]) == 4 and {t["round"] for t in dinput["turns"]} == {1}
          and dinput["provenance"]["topology"] == "openings" and dinput["answer"] is not None,
          f"openings: Detective turns {[(t['figure_id'], t['round']) for t in dinput['turns']]}", misses)
    copied = [(e["type"], e["figure"], e["payload"]) for e in src_events
              if e.get("figure") and e["role"] in ("figure", "oracle") and e.get("round") is None
              and e["type"] != "round_trip"]
    again = [(e.type, e.figure, e.payload) for e in events if e.figure]
    check(copied and again == copied, f"openings: {len(again)} figure events, {len(copied)} in the "
                                      "source's round 1", misses)
    trips = [e for e in events if e.type == "round_trip"]
    check({e.role for e in trips} == {"editor", "detective"}, f"round trips {[e.role for e in trips]}",
          misses)
    sha = hashlib.sha256((adv[2] / "baseline.json").read_bytes()).hexdigest()
    opened = next((e.payload for e in events if e.type == "openings_replayed"), {})
    check(opened == {"source_run_id": adv[2].name, "baseline_sha256": sha}
          and hashlib.sha256((run_dir / "baseline.json").read_bytes()).hexdigest() == sha,
          f"openings_replayed {opened}", misses)
    done = next((e.payload for e in events if e.type == "run_complete"), {})
    check(notes.get("openings_of") == adv[2].name and notes.get("topology") == "openings"
          and done.get("topology") == "openings"
          and notes.get("stance") == {"chosen": None, "applied": False, "reason": "openings",
                                      "appendix_sha256": None},
          f"openings: annotations {notes.get('openings_of')} {notes.get('topology')} "
          f"{notes.get('stance')}", misses)
    # every reader takes it, and none presents it as a debate or a hub run
    from choir import scorecard
    from choir import view as view_mod
    from scripts import run_report
    card = scorecard.build_scorecard(run_dir)
    html = run_report.render(card)
    loaded = view_mod.load_view(run_dir)
    v = loaded["view"]
    check(card["facts"]["topology"] == "openings" and "the four debated" not in html
          and "each figure answered alone" not in html and "openings" in html
          and v["run"].get("topology") == "openings" and not v["rounds"]
          and all(t["round"] is None for t in v["turns"]) and loaded["script"]["opens_round_1"] is None,
          f"openings readers: {card['facts']['topology']} {v['run'].get('topology')} "
          f"rounds {len(v['rounds'])}", misses)
    # the pack goes in as the figures saw it in round 1 (P12-A_02): its events copied, the staged one not
    view_text = next(e.payload["fact_pack"]["view_text"] for e in src[0] if e.type == "choir_input")
    facts = json.loads(ed_in)["facts"]
    check(facts and facts["view_text"] == view_text and facts["appended"] is None,
          f"openings with a pack: facts {str(facts)[:80]}", misses)
    mine = [e for e in events if e.type == "fact_pack"]
    check([e.payload for e in mine] == src_packs and {e.role for e in mine} == {"host"}
          and not [e for e in events if e.role == "researcher"],
          f"openings: fact_pack events {[(e.role, sorted(e.payload)) for e in mine]}, the source's "
          f"pre-panel {len(src_packs)}", misses)
    # refused: host-only, hub, solo, openings, failed, degraded, and a changed corpus
    probe.SCENARIO = probe.Scenario(scores=HUB_SCORES)
    SCRIPT.reset()
    hub_src = await run_body(lambda t: deliberation.host_only_run(t, probe.QUESTION, interactive=True),
                             "probe host-only (hub)")
    SCRIPT.reset()
    hub = await run_body(lambda t: deliberation.replay_run(t, hub_src[2].name, arm="adopted"), "hub")
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES)
    SCRIPT.reset()
    solo = await run_body(lambda t: deliberation.solo_run(t, src[2].name, "terra"), "probe solo")
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES, figure={B: "invalid"})
    SCRIPT.reset()
    degraded = await run_body(lambda t: deliberation.replay_run(t, src[2].name, arm="adopted"),
                              "probe degraded ring")
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES, editor=("unparseable",))
    SCRIPT.reset()
    failed = await run_body(lambda t: deliberation.replay_run(t, src[2].name, arm="adopted"),
                            "probe failed ring")
    check(failed[3]["status"] == "failed" and degraded[3]["status"] == "complete",
          f"the failed and degraded sources: {failed[3]['status']} {degraded[3]['status']}", misses)
    real_load = probe.hybrid.load_figure

    def changed_corpus(fid, model, allow_build=True):
        figure = real_load(fid, model, allow_build)
        if fid == C:
            figure = {**figure, "vectors": {**figure["vectors"], "meta": {"chunks_sha256": "changed"}}}
        return figure
    for label, source, why in (("host-only", src[2].name, "not a token-ring"),
                               ("hub", hub[2].name, "not a token-ring"),
                               ("solo", solo[2].name, "not a token-ring"),
                               ("openings", run_dir.name, "not a token-ring"),
                               ("failed", failed[2].name, "did not complete"),
                               ("degraded", degraded[2].name, "did not contribute"),
                               ("changed corpus", adv[2].name, "chunks have changed")):
        SCRIPT.reset()
        if label == "changed corpus":
            probe.hybrid.load_figure = changed_corpus
        try:
            ev, err, rd, sm = await run_body(lambda t, x=source: deliberation.openings_run(t, x),
                                             f"probe openings of {label}")
        finally:
            probe.hybrid.load_figure = real_load
        f = sm["annotations"].get("failure") or {}
        check(sm["status"] == "failed" and f.get("class") == "replay_refused"
              and why in (f.get("error") or "") and not [e for e in ev if e.type == "round_trip"]
              and not [e for e in ev if e.figure],
              f"openings of a {label} run: {sm['status']} {f.get('class')} {f.get('error')}", misses)
    return run_dir, misses


def safe_lines(text):
    """The lines of a view text that JSON writes as they are (no quote, backslash or non-ASCII), so a
    scan of any JSON file, however deeply its strings are encoded, finds them."""
    return [x for x in (text or "").splitlines()
            if len(x) > 20 and '"' not in x and "\\" not in x and x.isascii()]


def holds(text, lines):
    return bool(lines) and all(x in text for x in lines)


def without_packs(run_dir, role=None):
    """A copy of a run folder, under a new run id, with its pre-panel fact_pack events taken out
    (those of `role`, when given): a source whose choir_input names a pack nothing records."""
    other = run_dir.parent / (run_dir.name[:-8] + "0badfeed")
    shutil.copytree(run_dir, other)
    kept = [x for x in (run_dir / "events.jsonl").read_text().splitlines()
            if not (json.loads(x)["type"] == "fact_pack" and "stage" not in json.loads(x)["payload"]
                    and role in (None, json.loads(x)["role"]))]
    (other / "events.jsonl").write_text("\n".join(kept) + "\n")
    return other


async def case_35():
    """P12-A_02 (A): a replay of a question that had a pack adds facts after round 1, in both stances."""
    from choir import deliberation, scorecard
    from choir import view as view_mod
    from host.intervention import highest_fact_number
    from research.factpack import FactPack
    from scripts import run_report
    from scripts.intervention_probe import YES
    misses = []
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES, research=True)
    SCRIPT.reset()
    src = await run_body(lambda t: deliberation.host_only_run(t, probe.QUESTION, interactive=True),
                         "probe host-only (ring, pack)")
    packs = [e.payload for e in src[0] if e.type == "fact_pack" and "stage" not in e.payload]
    pack_view = next(e.payload["fact_pack"]["view_text"] for e in src[0] if e.type == "choir_input")
    m = highest_fact_number(FactPack.model_validate(packs[-1]["pack"])) if packs else 0
    check(packs and m > 0 and safe_lines(pack_view), f"the source: {len(packs)} packs, highest F{m}",
          misses)
    moving = {(r, f): [[probe.message(turn(f, r, ("new_argument",)))]] for r in (2, 3) for f in CAST}
    replays = {}
    for stance in ("collegiate", "adversarial"):
        probe.SCENARIO = probe.Scenario(scores=RING_SCORES, intervention={1: YES})
        SCRIPT.reset(moving)
        events, error, run_dir, summary = replays[stance] = await run_body(
            lambda t, s=stance: deliberation.replay_run(t, src[2].name, arm="adopted", stance=s),
            f"probe {stance} replay, intervening")
        check(summary["status"] == "complete" and not summary["annotations"].get("failure")
              and not of(events, "intervention_failed"),
              f"{stance}: {summary['status']} {error} {[e.payload for e in of(events, 'intervention_failed')]}",
              misses)
        copied = [e for e in events if e.type == "fact_pack" and "stage" not in e.payload]
        first_choir = next(e.seq for e in events if e.type == "choir_input")
        check([e.payload for e in copied] == packs and {e.role for e in copied} == {"host"}
              and all(e.seq < first_choir for e in copied),
              f"{stance}: copied packs {[(e.role, e.seq) for e in copied]}, the source's {len(packs)}", misses)
        others = [e.type for e in events if e.role == "researcher" and e.payload.get("stage") != "intervention"]
        check(not others, f"{stance}: Researcher events copied or made outside the intervention: {others}",
              misses)
        changed = of(events, "substrate_changed")
        added = changed[0].payload["fact_ids_added"] if changed else []
        nums = [int(x[1:]) for x in added]
        check(len(changed) == 1 and changed[0].payload["after_round"] == 1
              and nums == list(range(m + 1, m + 1 + len(nums))) and nums,
              f"{stance}: appended {added} after the pack's F{m}", misses)
        lines = safe_lines(changed[0].payload["appended_facts"]["view_text"] if changed else "")
        for rnd in (2, 3):
            seen = [(e.figure, holds(json.dumps(c, ensure_ascii=False), lines))
                    for e, c in views(run_dir, events) if e.payload["round"] == rnd]
            check(len(seen) == 4 and all(ok for _, ok in seen),
                  f"{stance}: the appended facts in round {rnd}'s turns: {seen}", misses)
        r1 = [json.dumps(r, ensure_ascii=False) for f, r in raw_requests(run_dir) if f == "contribution"]
        check(r1 and not any(holds(x, lines) for x in r1), f"{stance}: the appended facts in round 1", misses)
        for name in ("editor_input.json", "detective_input.json"):
            text = (run_dir / name).read_text()
            check(holds(text, lines) and holds(text, safe_lines(pack_view)),
                  f"{stance}: {name} lacks the appended facts or the pack", misses)
        fmts = [f for f, _ in raw_requests(run_dir)]
        check("editor_ring_output" in fmts and "detective_output" in fmts, f"{stance}: requests {fmts}",
              misses)
        try:  # every reader takes it
            card = scorecard.build_scorecard(run_dir)
            run_report.render(card)
            view_mod.load_view(run_dir)
            research = card["record"]["research"]
            check(research["queries"] == [] and research["cost"]["round_trips"] == 0
                  and research["gaps"] is None,
                  f"{stance}: the scorecard counts the copied pack as research: {research['cost']}", misses)
        except Exception as exc:
            misses.append(f"{stance}: a reader raised {exc!r}")
    # a solo run holds the pack too
    probe.SCENARIO = probe.Scenario(scores=RING_SCORES)
    SCRIPT.reset()
    solo = await run_body(lambda t: deliberation.solo_run(t, src[2].name, "terra"), "probe solo (pack)")
    mine = [e for e in solo[0] if e.type == "fact_pack"]
    check(solo[3]["status"] == "complete" and [e.payload for e in mine] == packs
          and {e.role for e in mine} == {"host"},
          f"solo: {solo[3]['status']} {solo[1]} packs {[e.role for e in mine]}", misses)
    # refused: a source whose choir_input names a pack that nothing records
    bare = without_packs(src[2])
    bare_ring = without_packs(replays["adversarial"][2])
    for label, body in (("replay", lambda t: deliberation.replay_run(t, bare.name, arm="adopted")),
                        ("solo", lambda t: deliberation.solo_run(t, bare.name, "terra")),
                        ("openings", lambda t: deliberation.openings_run(t, bare_ring.name))):
        SCRIPT.reset()
        ev, err, rd, sm = await run_body(body, f"probe {label} of a source without its pack")
        f = sm["annotations"].get("failure") or {}
        check(sm["status"] == "failed" and f.get("class") == "replay_refused"
              and "no pre-panel fact_pack" in (f.get("error") or "")
              and not [e for e in ev if e.type == "round_trip"] and not [e for e in ev if e.figure],
              f"{label} of a source without its pack: {sm['status']} {f.get('class')} {f.get('error')}",
              misses)
    return replays["adversarial"][2], misses


async def case_34():
    """P12-A_01b: the command line. The exact solo and openings lines parse; bad pairings exit 2."""
    from scripts.run_deliberation import parse_args
    misses = []
    rid = "20261223T120000Z-0123abcd"
    for solo in ("terra", "astra"):
        args = parse_args(["--replay-host", rid, "--arm", "adopted", "--solo", solo])
        check((args.replay_host, args.arm, args.solo, args.stance, args.detail)
              == (rid, "adopted", solo, None, None), f"--solo {solo}: {args}", misses)
    args = parse_args(["--openings-of", rid])
    check(args.openings_of == rid and args.replay_host is None, f"--openings-of: {args}", misses)
    bad = [["--solo", "terra"], ["--replay-host", rid, "--solo", "terra"],
           ["--replay-host", rid, "--arm", "adopted", "--solo", "sol"],
           ["--replay-host", rid, "--arm", "adopted", "--solo", "terra", "--stance", "adversarial"],
           ["--replay-host", rid, "--arm", "adopted", "--solo", "terra", "--detail", "short_essay"],
           ["--replay-host", rid, "--arm", "adopted", "--solo", "terra", "--run-cap", "1"],
           ["a question?", "--solo", "terra"],
           ["--openings-of", rid, "--arm", "adopted"], ["--openings-of", rid, "--stance", "collegiate"],
           ["--openings-of", rid, "--detail", "short_essay"], ["--openings-of", rid, "--solo", "terra"],
           ["--openings-of", rid, "--replay-host", rid, "--arm", "adopted"],
           ["--openings-of", rid, "a question?"]]
    for argv in bad:
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                parse_args(argv)
            check(False, f"accepted: {argv}", misses)
        except SystemExit as exit_:
            check(exit_.code == 2, f"{argv}: exit {exit_.code}", misses)
    return None, misses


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
         ("15 round 1 hard fail: cancelled ≠ failed", case_15),
         ("16 ring prompt filled from the constants; guard", case_16),
         ("17 speaker_id in every entry; id-addressed question", case_17),
         ("18 Editor input: every round's citations, outcomes", case_18),
         ("19 ring Editor checks: valid passes, each fails", case_19),
         ("20 degraded in round 3: evidence, perspective, fit", case_20),
         ("21 token-ring ends with a valid ring Editor", case_21),
         ("22 editor_replay on a ring input", case_22),
         ("23 inconsistent declaration: registered, not failed", case_23),
         ("24 an object neither registered nor noticed raises", case_24),
         ("25 the d5ec turn, rounds 1 and 2: counted, flagged", case_25),
         ("26 a later round's lane events carry their round", case_26),
         ("27 store false, encrypted reasoning, every seat", case_27),
         ("28 the stance: requests, record, every way it ends", case_28),
         ("29 --replay-host with each stance: one Host record", case_29),
         ("30 'programmers' in a Marcus turn is a breach", case_30),
         ("31 S1: every prompt's hash, figure, Oracle, Researcher", case_31),
         ("32 S2: the solo arm, every request but its model", case_32),
         ("33 S3: the openings write-up, round 1 alone", case_33),
         ("34 the command line: --solo, --openings-of", case_34),
         ("35 a replay with a pack adds facts after round 1", case_35)]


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
        shown = where.name if hasattr(where, "name") else (where or "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<54} {shown}")
        for miss in misses:
            print(f"      {miss}")
    failed = [" ".join(label.split()) for label, _, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 live model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
