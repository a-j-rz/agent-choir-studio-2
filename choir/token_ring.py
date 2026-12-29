"""Token-ring: four figures deliberate in rounds (Decisions L1–L5).

    round 1     blind: the four lanes at once, exactly as hub-and-spoke runs them (run_lanes),
                each turn a Contribution; seat order is the cast order; the registry applies the
                four in seat order; the independent baseline is written (topology token_ring)
    round 2 on  sequential, to LAST_ROUND: seats in seat_order(cast, round); each live figure takes one turn,
                shown what L1 allows (figure_turn.SeatView); the registry applies each turn as it
                lands; after each round, stop_check (never on a hard fail) and round_complete
    end         ring.json written once, named by SHA-256 in ring_complete

The exceptional intervention (7c; host.intervention): after a round that is eligible (not the
last, not a hard fail, not a stop, and no intervention approved yet), the Host checks once whether
the deliberation now depends on a present-day fact nobody supplied. On a yes the Researcher runs
once and its facts are appended to the ChoirInput every later turn receives; on a failure the
ChoirInput is unchanged. Either way no further check runs. The run's final ChoirInput is returned
in RingResult, for the Editor.

With a document (V2.1) there is no check and no intervention: a search could carry the document outside.
Each round that would have had one records research_skipped instead.

The rules are choir.ring's (6a); this module only runs them. A failure is permanent (L3): the
first failed figure is marked and its seat is empty thereafter; a second is the run's hard fail
(Decisions, locked product behaviour), decided here *before* a second mark_failed, so 6a's assertion stays an invariant.
An aborted run writes no ring.json: the turn in flight is cancelled with the run, and nothing
here awaits in a `finally`.
"""

from dataclasses import asdict
from functools import partial
import json
import time
from typing import Any, NamedTuple

from choir.figure_turn import DEFAULT_STANCE, Arm, SeatView, Stance, ring_figure_turn
from choir.hub_and_spoke import ChoirHardFail, _baseline, _lane, run_lanes
from choir.ring import (FAILED, LAST_ROUND, RingRegistry, TurnRecord, said_fields, said_text,
                        seat_order, stop_check)
from choir.ring_turn import load_stored_turn
from core.trace import RunTrace
from host.cast import load_roster
from host.intervention import eligible, intervene, run_check
from host.records import ChoirInput
from host.run import research_skipped
from retrieval import vectors

RING_SCHEMA_VERSION = 1
ANSWERED = ("bridged", "cannot_bridge")


class RingResult(NamedTuple):
    summary: dict[str, Any]  # what the run returns
    baseline: dict[str, Any]  # exactly what baseline.json holds (round 1)
    ring: dict[str, Any]  # exactly what ring.json holds
    # In memory only: every turn's full result, (round, figure) → result; the ring Editor's input
    # is built from these (cited passages in full, bridges received).
    results: dict[tuple[int, str], dict[str, Any]]
    # 7c: the ChoirInput the run ended with: the one it began with, or with appended_facts.
    choir_input: ChoirInput | None = None


def consulted_oracle(result: dict[str, Any]) -> bool:
    """True iff the turn's Oracle record has an answered request: derived, never from its text."""
    return any(r.get("outcome") in ANSWERED for r in result["oracle_requests"])


class _Ring:
    """One run's ring state: the registry, every turn's entry, and what to emit."""

    def __init__(self, trace: RunTrace, cast: list[str], names: dict[str, str]):
        self.trace, self.cast, self.names = trace, list(cast), names
        self.registry = RingRegistry(cast)
        self.results: dict[tuple[int, str], dict[str, Any]] = {}  # (round, figure) → result
        self.rounds: list[dict[str, Any]] = []  # per round: seat order, turn entries, stop record

    # --- what a seat is shown (L1, L4(3))

    def transcript_entry(self, record: TurnRecord) -> dict[str, Any]:
        speaker = self.names[record.figure_id]
        if record.turn == FAILED:
            return {"round": record.round, "seat": record.seat, "speaker": speaker,
                    "speaker_id": record.figure_id, "failed": True}
        result = self.results[(record.round, record.figure_id)]
        points = getattr(record.turn, "points", None)  # V2.1: with the document's words each is about
        return {"round": record.round, "seat": record.seat, "speaker": speaker,
                "speaker_id": record.figure_id, "said": said_fields(record.turn),
                **({} if points is None else {"points": [p.model_dump() for p in points]}),
                "citations": [{"passage_id": p["passage_id"], "locator": p["locator"]}
                              for p in result["editor_passages"]],
                "fact_citations": list(dict.fromkeys(c.fact_id
                                                     for c in record.turn.fact_citations)),
                "consulted_oracle": consulted_oracle(result)}

    def seat_view(self, figure: str, round: int, seat: int) -> SeatView:
        earlier = list(self.registry.records)  # every applied turn is earlier: rounds are sequential
        own = [(r, res) for (r, fid), res in sorted(self.results.items()) if fid == figure]
        carried = [{**req, "round": r} for r, res in own for req in res["oracle_requests"]
                   if req.get("outcome") in ANSWERED]
        return SeatView(
            round=round, seat=seat,
            transcript=[self.transcript_entry(rec) for rec in earlier],
            oracle_answers=[{"round": c["round"], "number": c["number"], "concept": c["concept"],
                             "returned": c["returned"]} for c in carried],
            obligations=self.registry.obligations_for(figure),
            transcript_channels=[(f"turn:{rec.round}.{rec.seat}:{rec.figure_id}",
                                  said_text(rec.turn)) for rec in earlier if rec.turn != FAILED],
            carried=carried,
            first_number=1 + sum(len(res["oracle_requests"]) for _, res in own),
            cast=self.cast, opened_before=tuple(p for _, res in own for p in res.get("opened", ())))

    # --- taking a turn's outcome

    def emit_notices(self, notices: list[dict[str, Any]], round: int) -> None:
        for n in notices:
            self.trace.for_figure(n["figure"]).emit("ring_notice", "system", n, round=round)

    def take(self, round: int, seat: int, figure: str, lane: dict[str, Any],
             entries: list[dict[str, Any]]) -> bool:
        """Record one turn's outcome and apply it to the registry. Returns True when it is the
        run's hard fail: a second failed figure, decided before any second mark_failed (the
        failure is recorded in `entries`, never applied). A lane cancelled_by_hard_fail (round 1)
        is recorded as itself: never applied as FAILED, never counted toward the hard fail."""
        entry = {"round": round, "seat": seat, "figure_id": figure,
                 "speaker": self.names[figure], "outcome": lane["outcome"],
                 "latency_s": lane.get("latency_s")}
        entries.append(entry)
        if lane["outcome"] == "cancelled_by_hard_fail":
            entry["notices"] = []
            return False
        if lane["outcome"] != "contributed":
            entry.update(failure_class=lane.get("failure_class"), error=lane.get("error"))
            if self.registry.failed:
                return True
            notices = self.registry.apply(TurnRecord(round, seat, figure, FAILED))
        else:
            result = lane["result"]
            self.results[(round, figure)] = result
            turn = (load_stored_turn("contribution", result["contribution"]) if round == 1
                    else load_stored_turn("ring_turn", result["turn"]))
            entry.update(status=turn.status, turn=turn.model_dump(),
                         consulted_oracle=consulted_oracle(result),
                         oracle=[{k: r.get(k) for k in ("number", "concept", "outcome",
                                                        "repeat_of", "reason")}
                                 for r in result["oracle_requests"]],
                         search_queries=result["search_queries"], cited=result["cited"],
                         oracle_unresolved=result["oracle_unresolved"])  # 8b (D3)
            notices = self.registry.apply(TurnRecord(round, seat, figure, turn))
        entry["notices"] = notices
        self.emit_notices(notices, round)
        return False

    # --- per round and at the end

    def turn_costs(self) -> dict[tuple[str, int], dict[str, float]]:
        """Per (figure, round): figure and Oracle tokens and cost, read back from this run's
        round_trip events; a lane's turns are split at its turn_view events."""
        costs: dict[tuple[str, int], dict[str, float]] = {}
        current: dict[str, int] = {}
        with (self.trace.dir / "events.jsonl").open(encoding="utf-8") as f:
            for line in f:
                event = json.loads(line)
                fid = event.get("figure")
                if fid is None:
                    continue
                if event["type"] == "turn_view":
                    current[fid] = event["payload"]["round"]
                elif event["type"] == "round_trip":
                    c = costs.setdefault((fid, current.get(fid, 1)), {
                        "input_tokens": 0, "figure_cost_usd": 0.0, "oracle_cost_usd": 0.0})
                    c["input_tokens"] += event["payload"]["input_tokens"]
                    c[f"{event['role']}_cost_usd"] += event["payload"]["est_cost_usd"]
        return costs

    def stop_record(self, round: int, hard_fail: bool) -> dict[str, Any] | None:
        """The round's stop check, or None when the round ended in a hard fail: stop_check reads
        only the registry, where a seat with no applied turn (cancelled, or a second failure
        recorded but never applied) would vote "failed". A hard-failed run has no stop to judge."""
        return None if hard_fail else stop_check(self.registry, round)

    def failed_classes(self) -> dict[str, str]:
        """8a: every failed figure in the recorded rounds → its failure_class (its first failure).
        A lane cancelled by the hard fail is not a failure."""
        out: dict[str, str] = {}
        for rnd in self.rounds:
            for e in rnd["turns"]:
                if e["outcome"] == "failed":
                    out.setdefault(e["figure_id"], e.get("failure_class"))
        return out

    def round_complete(self, round: int, order: list[str], entries: list[dict[str, Any]],
                       stop: dict[str, Any] | None, wall_s: float, hard_fail: bool = False) -> None:
        """wall_s: the round's elapsed time, measured by the runner from the round's start to its
        last turn's end. Round 1's lanes overlap, so it is less than the sum of turn latencies.
        On a hard fail, stop is None and hard_fail True."""
        costs = self.turn_costs()
        turns = []
        for e in entries:
            c = costs.get((e["figure_id"], round), {"input_tokens": 0, "figure_cost_usd": 0.0,
                                                    "oracle_cost_usd": 0.0})
            turns.append({"seat": e["seat"], "figure": e["figure_id"],
                          "status": e.get("status") or ("cancelled_by_hard_fail"
                                                        if e["outcome"] == "cancelled_by_hard_fail"
                                                        else "failed"),
                          "input_tokens": c["input_tokens"],
                          "latency_s": e["latency_s"],
                          "figure_cost_usd": round_8(c["figure_cost_usd"]),
                          "oracle_cost_usd": round_8(c["oracle_cost_usd"])})
        totals = {"input_tokens": sum(t["input_tokens"] for t in turns),
                  "wall_s": round_3(wall_s),
                  "turn_latency_sum_s": round_3(sum(t["latency_s"] or 0 for t in turns)),
                  "cost_usd": round_8(sum(t["figure_cost_usd"] + t["oracle_cost_usd"]
                                          for t in turns))}
        self.rounds.append({"round": round, "seat_order": order, "turns": entries, "stop": stop,
                            "hard_fail": hard_fail})
        # last_round (P10-J): the limit this run has, for whoever reads the trace. It is in no record
        # a model's input is built from (ring.json, the registry).
        self.trace.emit("round_complete", "system", {
            "round": round, "last_round": LAST_ROUND, "seat_order": order, "turns": turns,
            "totals": totals, "stop": stop, "hard_fail": hard_fail}, round=round)

    def finish(self, outcome: str) -> dict[str, Any]:
        """ring.json, written once, then ring_complete naming it."""
        last = self.rounds[-1]["stop"] if self.rounds else None
        ring = {
            "schema_version": RING_SCHEMA_VERSION, "run_id": self.trace.run_id,
            "topology": "token_ring", "cast": self.cast,
            "names": {fid: self.names[fid] for fid in self.cast},
            "rounds": self.rounds,
            "registry": {"questions": [asdict(q) for q in self.registry.questions.values()],
                         "challenges": [asdict(c) for c in self.registry.challenges.values()],
                         "failed": dict(self.registry.failed)},
            "challenge_end_states": self.registry.challenge_end_states(),
            "question_end_states": self.registry.question_end_states(),  # P10-J: for the Editor
            "stop_reason": last["reason"] if last and last["decision"] == "stop" else None,
            "outcome": outcome,
        }
        name, sha = self.trace.write_ring(ring)
        self.trace.emit("ring_complete", "system", {
            "file": name, "sha256": sha, "rounds": len(self.rounds),
            "stop_reason": ring["stop_reason"], "outcome": outcome,
            "challenge_end_states": ring["challenge_end_states"]})
        return {**ring, "sha256": sha}


async def _after_round(trace: RunTrace, ring: _Ring, choir_input: ChoirInput, round: int,
                       stop: dict[str, Any] | None, approved: bool) -> tuple[ChoirInput, bool]:
    """After round_complete: the Host's check if the round is eligible, and on a yes the
    intervention. Returns (the ChoirInput the next round receives, whether one was approved)."""
    if not eligible("token_ring", round, False, stop, approved):
        return choir_input, approved
    if choir_input.document is not None:
        research_skipped(trace, "after_round", [], round=round)
        return choir_input, approved
    check = await run_check(trace, choir_input, round, list(ring.registry.records))
    if not check.approved:
        return choir_input, False
    return await intervene(trace, choir_input, round, check.output.gap), True


def round_8(value: float) -> float:
    return round(value, 8)


def round_3(value: float) -> float:
    return round(value, 3)


async def token_ring(trace: RunTrace, choir_input: ChoirInput, cast: list[str],
                     condition: str = "A", arm: Arm = "D0", stance: Stance = DEFAULT_STANCE,
                     reached_round_2=None) -> RingResult:
    """stance (P11-A_02): reaches the ring turns of rounds 2 on and nothing else; round 1 is
    blind and the same in either. reached_round_2: called once, as round 2 begins."""
    trace.annotate("condition", condition)
    model = await vectors.on_model(vectors.get_model)
    names = {f.figure_id: f.name for f in load_roster()}
    ring = _Ring(trace, cast, names)

    # Round 1: blind and concurrent, as hub-and-spoke; the Oracle redacts the whole cast.
    order = seat_order(cast, 1)
    started = time.monotonic()
    lanes = await run_lanes(trace, choir_input, cast, condition, model, oracle_cast=cast,
                            arm=arm)
    wall_s = time.monotonic() - started  # the last lane's end
    # The hard fail comes from the lanes' actual failures, two or more. Every seat is recorded,
    # each failed figure with its failure class; the registry marks only the first failure in
    # seat order (6a's invariant), and never a cancelled lane.
    failed_1 = [fid for fid in order if lanes[fid]["outcome"] == "failed"]
    hard = len(failed_1) >= 2
    entries: list[dict[str, Any]] = []
    for seat, fid in enumerate(order, 1):
        ring.take(1, seat, fid, lanes[fid], entries)
    run_outcome = "complete" if not failed_1 else "degraded" if len(failed_1) == 1 else "hard_fail"
    baseline = _baseline(trace, choir_input, cast, lanes, run_outcome, topology="token_ring")
    base_name, base_sha = trace.write_baseline(baseline)
    trace.emit("independent_baseline", "system", {
        "file": base_name, "sha256": base_sha,
        "figures": {fid: lanes[fid]["outcome"] for fid in cast}, "run_outcome": run_outcome})
    stop_1 = ring.stop_record(1, hard)
    ring.round_complete(1, order, entries, stop_1, wall_s, hard_fail=hard)
    if hard:
        ring.finish("hard_fail")
        raise ChoirHardFail(_hard_message(lanes, failed_1),
                            figures={fid: lanes[fid]["failure_class"] for fid in failed_1})
    choir_input, approved = await _after_round(trace, ring, choir_input, 1, stop_1, False)

    # Round 2 on: sequential, one turn at a time, each shown what came before it.
    for r in range(2, LAST_ROUND + 1):
        if r == 2 and reached_round_2 is not None:
            reached_round_2()
        order = seat_order(cast, r)
        entries = []
        started = time.monotonic()
        for seat, fid in enumerate(order, 1):
            if fid in ring.registry.failed:
                continue  # the seat is empty for the rest of the run
            view = ring.seat_view(fid, r, seat)
            turn = partial(ring_figure_turn, choir_input=choir_input, condition=condition,
                           model=model, view=view, arm=arm, stance=stance)
            lane = await _lane(trace, fid, turn, round=r)  # every lane event carries r
            wall_s = time.monotonic() - started  # to this turn's end: the last, when the round ends
            if ring.take(r, seat, fid, lane, entries):
                ring.round_complete(r, order, entries, ring.stop_record(r, True), wall_s,
                                    hard_fail=True)
                ring.finish("hard_fail")
                raise ChoirHardFail(f"a second figure failed: {fid} ({lane['failure_class']}) "
                                    f"after {', '.join(ring.registry.failed)}",
                                    figures=ring.failed_classes())
        stop = ring.stop_record(r, False)
        ring.round_complete(r, order, entries, stop, wall_s)
        if stop["decision"] == "stop":
            break
        choir_input, approved = await _after_round(trace, ring, choir_input, r, stop, approved)

    failed = list(ring.registry.failed)
    outcome = "degraded" if failed else "complete"
    if failed:
        trace.annotate("degraded", failed)
        classes = ring.failed_classes()
        trace.annotate("degraded_classes", {fid: classes.get(fid) for fid in failed})
    record = ring.finish(outcome)
    summary = {"topology": "token_ring", "run_outcome": outcome, "rounds": len(ring.rounds),
               "stop_reason": record["stop_reason"],
               "figures": {fid: "failed" if fid in ring.registry.failed else "contributed"
                           for fid in cast},
               "baseline_sha256": base_sha, "ring_sha256": record["sha256"]}
    return RingResult(summary, baseline, {k: v for k, v in record.items() if k != "sha256"},
                      dict(ring.results), choir_input)


def _hard_message(lanes: dict[str, dict[str, Any]], failed: list[str]) -> str:
    return f"{len(failed)} figures failed: " + ", ".join(
        f"{fid} ({lanes[fid]['failure_class']})" for fid in failed)
