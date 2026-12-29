"""Hub-and-spoke: four figure turns at once, isolated, each in its own lane (Decisions K9).

    get the embedding model (worker thread)
    → one task per figure, in cast order: figure_turn in its lane; the lane catches its own error,
      classifies it, emits figure_failed and returns — no exception escapes a lane
    → await lanes as they finish; a second failure cancels the rest (cancelled_by_hard_fail)
    → the independent baseline, written once, on every outcome
    → 0 failed: complete · 1 failed: complete, degraded · 2+ failed: ChoirHardFail (run failed)

Not a TaskGroup: it cancels every sibling on the first failure, and one failure must only
degrade the run. And because asyncio.wait does not cancel what it waits on when the waiter is
cancelled, a `finally` cancels any lane still pending — or an aborted run keeps paying for four.

8b (D1, D2): two things a lane does not turn into a figure failure. BudgetExhausted (the run's
cap or the account's quota) and an internal_error (an exception no class names: a bug in our own
code) leave the lane; run_lanes cancels the other lanes, naming the cause, and re-raises: the run
fails, with no baseline.
"""

import asyncio
import json
import time
from typing import Any, Awaitable, Callable, NamedTuple

from choir.contribution import ContributionInvalid
from choir.figure_turn import Arm, RoundTripCapReached, figure_turn
from choir.ring_turn import RingTurnInvalid
import openai

from core.config import RoleConfig
from core.llm import BudgetExhausted, ToolCallInvalid, ToolError, TransientExhausted
from core.trace import LaneTrace, RunTrace
from host.records import ChoirInput
from retrieval import vectors

BASELINE_SCHEMA_VERSION = 1


class ChoirResult(NamedTuple):
    summary: dict[str, Any]  # what the run returns
    baseline: dict[str, Any]  # exactly what baseline.json holds
    editor_passages: dict[str, list[dict[str, Any]]]  # per contributing figure; in memory only
    results: dict[str, dict[str, Any]] = {}  # the same figures' whole results; in memory only


class ChoirHardFail(Exception):
    """Two or more figures failed: the run hard-fails, with no synthesis (Decisions,
    locked product behaviour).
    figures (8a): every failed figure → its failure_class, for summary.json's `failure`; a lane
    cancelled by the hard fail is not a failed figure."""

    def __init__(self, message: str, figures: dict[str, str] | None = None):
        super().__init__(message)
        self.figures = dict(figures or {})


class FigureInternalError(Exception):
    """8b (D2): an exception no failure class names, inside a figure's lane: our own bug. It is
    not a figure failure: the lane re-raises it and the run fails (stage choir, internal_error)."""

    def __init__(self, figure_id: str, error: BaseException):
        super().__init__(f"internal error in {figure_id}'s lane: {error!r}")
        self.figure_id, self.error = figure_id, error


def classify(error: BaseException) -> str:
    """A lane's failure class, in the 8b order. internal_error is not a figure failure: _lane
    re-raises it. BudgetExhausted never reaches here (_lane re-raises it first)."""
    if isinstance(error, TransientExhausted):
        return "transient_exhausted"
    if isinstance(error, openai.OpenAIError):  # a 400 on this figure's input, say
        return "non_transient"
    if isinstance(error, ContributionInvalid):
        return "contribution_invalid"
    if isinstance(error, RingTurnInvalid):
        return "ring_turn_invalid"
    if isinstance(error, RoundTripCapReached):
        return "round_trip_cap"
    if isinstance(error, FileNotFoundError):  # includes vectors.CorpusUnavailable
        return "cannot_access_corpus"
    if isinstance(error, ToolCallInvalid):
        return "tool_call_invalid"
    if isinstance(error, ToolError):
        return "tool_error"
    return "internal_error"  # 8b (D2): before 8b this was "other", and degraded the run


def _since(started: float) -> float:
    """Seconds since `started`, to the millisecond (_lane's own `round` parameter hides round())."""
    return round(time.monotonic() - started, 3)


async def _lane(trace: RunTrace, figure_id: str,
                turn: Callable[[LaneTrace], Awaitable[dict[str, Any]]],
                round: int | None = None) -> dict[str, Any]:
    """One figure's turn (`turn(lane)`). Returns its result, with the turn's wall time;
    never raises, except when cancelled. Token-ring runs its sequential turns through it too,
    giving `round` (rounds 2 on): every event the lane emits then carries it (N8 (1))."""
    lane = trace.for_figure(figure_id, round)
    started = time.monotonic()
    try:
        result = await turn(lane)
        return {"figure_id": figure_id, "outcome": "contributed", "result": result,
                "latency_s": _since(started)}
    except asyncio.CancelledError as cancel:
        reason = str(cancel.args[0]) if cancel.args else "cancelled"
        try:
            lane.emit("figure_cancelled", "figure", {"reason": reason})
        except RuntimeError:
            pass  # the run already finished (aborted): run_aborted records it; nothing to add
        raise
    except BudgetExhausted:
        raise  # 8b (D1): the run's budget, never a figure failure
    except Exception as error:
        failure = classify(error)
        if failure == "internal_error":  # 8b (D2): our bug, not the figure's: the run fails
            lane.emit("internal_error", "figure", {"error": repr(error)})
            raise FigureInternalError(figure_id, error) from error
        lane.emit("figure_failed", "figure", {"failure_class": failure, "error": repr(error)})
        return {"figure_id": figure_id, "outcome": "failed", "failure_class": failure,
                "error": repr(error), "latency_s": _since(started)}


def _lane_costs(trace: RunTrace) -> dict[str, dict[str, Any]]:
    """Per figure, the tokens and cost of every round trip in its lane, figure and Oracle,
    read back from this run's own events.jsonl (written and flushed before each emit returned)."""
    costs: dict[str, dict[str, Any]] = {}
    with (trace.dir / "events.jsonl").open(encoding="utf-8") as f:
        for line in f:
            event = json.loads(line)
            if event["type"] != "round_trip" or event.get("figure") is None:
                continue
            p = event["payload"]
            c = costs.setdefault(event["figure"], {
                "round_trips": 0, "input_tokens": 0, "cached_input_tokens": 0,
                "output_tokens": 0, "reasoning_tokens": 0, "est_cost_usd": 0.0})
            c["round_trips"] += 1
            for key in ("input_tokens", "cached_input_tokens", "output_tokens",
                        "reasoning_tokens", "est_cost_usd"):
                c[key] += p[key]
    for c in costs.values():
        c["est_cost_usd"] = round(c["est_cost_usd"], 8)
    return costs


def _baseline(trace: RunTrace, choir_input: ChoirInput, cast: list[str],
              lanes: dict[str, dict[str, Any]], run_outcome: str,
              topology: str = "hub_and_spoke") -> dict[str, Any]:
    costs = _lane_costs(trace)
    figures = []
    for figure_id in cast:
        lane = lanes[figure_id]
        entry = {"figure_id": figure_id, "outcome": lane["outcome"],
                 "tokens_and_cost": costs.get(figure_id, {
                     "round_trips": 0, "input_tokens": 0, "cached_input_tokens": 0,
                     "output_tokens": 0, "reasoning_tokens": 0, "est_cost_usd": 0.0})}
        if lane["outcome"] == "contributed":
            r = lane["result"]
            entry.update({k: r[k] for k in ("contribution", "check_flags", "search_queries",
                                            "opened", "cited", "oracle_bridges",
                                            "oracle_unresolved")})  # 8b (D3)
            if "points_check" in r:  # V2.1: a run with a document
                entry["points_check"] = r["points_check"]
        else:
            entry.update({"failure_class": lane.get("failure_class"), "error": lane.get("error")})
        figures.append(entry)
    return {"schema_version": BASELINE_SCHEMA_VERSION, "run_id": trace.run_id,
            "topology": topology, "choir_input": choir_input.model_dump(),
            "cast": list(cast), "figures": figures, "run_outcome": run_outcome}


STOP_EVENTS = ("budget_exhausted", "internal_error")  # how a lane records that it stopped the run


def first_recorded(trace: RunTrace, stops: list[tuple[str, BaseException]],
                   cast: list[str]) -> BaseException:
    """Of the lanes that stopped the run, the exception of the one whose failure event the trace
    recorded first (lowest seq), read back from events.jsonl (written before each emit returned).
    Never set or completion order. A lane with no such event goes last, in cast order."""
    first: dict[str, int] = {}
    with (trace.dir / "events.jsonl").open(encoding="utf-8") as f:
        for line in f:
            event = json.loads(line)
            if event["type"] in STOP_EVENTS and event.get("figure") is not None:
                first.setdefault(event["figure"], event["seq"])
    fid, error = min(stops, key=lambda s: (first.get(s[0], float("inf")), cast.index(s[0])))
    return error


async def run_lanes(trace: RunTrace, choir_input: ChoirInput, cast: list[str], condition: str,
                    model, oracle_cast: list[str] | None = None,
                    arm: Arm = "D0", config: RoleConfig | None = None) -> dict[str, dict[str, Any]]:
    """The four blind turns at once, one lane each; a second failure cancels the rest. Shared by
    hub-and-spoke, token-ring's round 1 and the solo arm. oracle_cast: token-ring's cast, for
    redaction. arm: the dossier A/B's arm (P9-D_12), for every turn. config (P12-A_01b): the solo
    arm's model and effort for the figures' own calls; None everywhere else."""
    def turn(lane):
        return figure_turn(lane, choir_input, condition, model, oracle_cast=oracle_cast, arm=arm,
                           config=config)
    tasks = {asyncio.create_task(_lane(trace, fid, turn), name=f"lane:{fid}"): fid
             for fid in cast}
    lanes: dict[str, dict[str, Any]] = {}
    try:
        pending = set(tasks)
        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            stops: list[tuple[str, BaseException]] = []  # lanes that stop the run (8b D1, D2)
            unexpected: list[BaseException] = []
            for task in done:
                fid = tasks[task]
                if task.cancelled():
                    lanes[fid] = {"figure_id": fid, "outcome": "cancelled_by_hard_fail"}
                    continue
                error = task.exception()  # retrieved for every finished lane
                if error is None:
                    lanes[fid] = task.result()
                elif isinstance(error, (BudgetExhausted, FigureInternalError)):
                    stops.append((fid, error))
                else:
                    unexpected.append(error)  # _lane lets nothing else out
            if unexpected:  # as before, it propagates; every finished lane's was retrieved first
                raise unexpected[0]
            if stops:
                # 8b (D1, D2): the run stops. The other lanes are cancelled, naming why, and each
                # records figure_cancelled before the error leaves (no finally). The error raised
                # is the one the trace recorded first (O17's race), never set order.
                stop = first_recorded(trace, stops, cast)
                why = ("budget_exhausted" if isinstance(stop, BudgetExhausted)
                       else f"internal_error in {stop.figure_id}")
                for other in pending:
                    other.cancel(f"run stopped: {why}")
                if pending:
                    await asyncio.wait(pending)
                    for task in pending:  # a lane may have stopped too before its cancel landed
                        if not task.cancelled() and isinstance(
                                task.exception(), (BudgetExhausted, FigureInternalError)):
                            stops.append((tasks[task], task.exception()))
                    stop = first_recorded(trace, stops, cast)
                raise stop
            failed = [f for f, r in lanes.items() if r["outcome"] == "failed"]
            if len(failed) >= 2 and pending:
                for task in pending:
                    task.cancel("cancelled_by_hard_fail")
                # Let each cancelled lane record figure_cancelled before the baseline is written.
                await asyncio.wait(pending)
                for task in pending:
                    lanes[tasks[task]] = {"figure_id": tasks[task],
                                          "outcome": "cancelled_by_hard_fail"}
                pending = set()
    finally:
        # No await here: the run may be mid-cancellation. Synchronous cancels only.
        for task in tasks:
            if not task.done():
                task.cancel("run cancelled while lanes were running")
    return lanes


async def hub_and_spoke(trace: RunTrace, choir_input: ChoirInput, cast: list[str],
                        condition: str = "A", arm: Arm = "D0") -> ChoirResult:
    trace.annotate("condition", condition)
    model = await vectors.on_model(vectors.get_model)
    lanes = await run_lanes(trace, choir_input, cast, condition, model, arm=arm)

    failed = [fid for fid in cast if lanes[fid]["outcome"] == "failed"]
    run_outcome = "complete" if not failed else "degraded" if len(failed) == 1 else "hard_fail"
    baseline = _baseline(trace, choir_input, cast, lanes, run_outcome)
    name, sha = trace.write_baseline(baseline)
    trace.emit("independent_baseline", "system", {
        "file": name, "sha256": sha,
        "figures": {fid: lanes[fid]["outcome"] for fid in cast}, "run_outcome": run_outcome})

    if len(failed) >= 2:
        raise ChoirHardFail(f"{len(failed)} figures failed: " + ", ".join(
            f"{fid} ({lanes[fid]['failure_class']})" for fid in failed),
            figures={fid: lanes[fid]["failure_class"] for fid in failed})
    if failed:
        trace.annotate("degraded", failed)
        trace.annotate("degraded_classes", {fid: lanes[fid]["failure_class"] for fid in failed})
    summary = {"topology": "hub_and_spoke", "run_outcome": run_outcome,
               "figures": {fid: lanes[fid]["outcome"] for fid in cast}, "baseline_sha256": sha}
    passages = {fid: lanes[fid]["result"]["editor_passages"] for fid in cast
                if lanes[fid]["outcome"] == "contributed"}
    results = {fid: lanes[fid]["result"] for fid in passages}
    return ChoirResult(summary, baseline, passages, results)
