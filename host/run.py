"""The Host's run bodies: call 1, then calls 2 and 3 if and only if call 1 returned proceed.

Call 3 receives the canonical question and call 2's archetypes, and nothing else: not the scores,
not the topology, not the original wording.

The decision record is emitted once, at the end, carrying everything. ChoirInput is emitted just
before it, on proceed only: the canonical question, and nothing the Host learned on the way.

In a deliberation run (5e; Decisions K8, J7) the asker may be asked, through `ask`: one clarifying
question from call 1, then call 1 again with the exchange appended; and, with `boundary`, the
correction boundary after calls 2–3, where a correction re-runs calls 1–3 once (decision_delta
records before and after) and no second boundary follows. With no `ask` (--auto, the probes) the
boundary is recorded as auto_accepted and a clarify ends the run, as before (J5).
"""

from typing import Any, Awaitable, Callable, NamedTuple

from core.trace import RunTrace
from host.cast import Cast, select_cast
from host.records import ChoirInput, Clarification, HostDecisionRecord
from host.score import Scored, score_canonical
from host.triage import Triaged, host_outcome, run_triage


class HostDecision(NamedTuple):
    """Everything the Host decided, reachable by whoever runs the Choir next."""

    triaged: Triaged
    scored: Scored | None
    cast: Cast | None
    record: HostDecisionRecord
    choir_input: ChoirInput | None  # on proceed only
    returned: dict[str, Any]  # exactly what host_run returns


Ask = Callable[[str, dict[str, Any]], Awaitable[Any]]  # (kind, what is asked) -> the answer


def _finish(trace: RunTrace, question: str, t: Triaged, scored: Scored | None,
            cast: Cast | None = None, clarification: Clarification | None = None,
            outcome: str | None = None) -> HostDecision:
    out = t.output
    prompts = {"triage": t.prompt_sha256}
    if scored is not None:
        prompts["score"] = scored.prompt_sha256
    if cast is not None:
        prompts["cast"] = cast.prompt_sha256
    record = HostDecisionRecord(
        original_question=question, prompt_sha256=prompts, triage=out,
        research_needed=t.research_needed,
        researcher_status="not_built" if t.research_needed else None,
        classification=scored.classification if scored else None,
        scoring=scored.scoring if scored else None,
        cast=cast.record if cast else None, clarification=clarification)

    choir_input = None
    if out.outcome == "proceed":
        choir_input = ChoirInput(canonical_question=out.canonical_question)
        trace.emit("choir_input", "host", choir_input.model_dump())
    trace.emit("host_decision_record", "host", record.model_dump())

    outcome = outcome or host_outcome(out)
    trace.annotate("host_outcome", outcome)
    if scored is not None:
        trace.annotate("topology", scored.scoring.topology)  # the decided one, after any correction
    returned = {"host_outcome": outcome}
    if out.outcome == "answer_directly":
        returned["answer"] = out.direct_answer
    if scored is not None:
        returned["topology"] = scored.scoring.topology
    return HostDecision(t, scored, cast, record, choir_input, returned)


async def _score_and_cast(trace: RunTrace, t: Triaged) -> tuple[Scored, Cast]:
    scored = await score_canonical(trace, t.output.canonical_question,
                                   research_needed=bool(t.research_needed))
    c = scored.classification
    cast = await select_cast(trace, t.output.canonical_question, c.primary_archetype,
                             list(c.secondary_archetypes))
    return scored, cast


def _snapshot(t: Triaged, scored: Scored | None, cast: Cast | None) -> dict[str, Any]:
    """What a correction can change, for decision_delta."""
    return {"canonical_question": t.output.canonical_question,
            "governing_total": scored.scoring.governing_total if scored else None,
            "topology": scored.scoring.topology if scored else None,
            "cast": list(cast.record.output.selected) if cast else None}


async def host_decide(trace: RunTrace, question: str, ask: Ask | None = None,
                      boundary: bool = False) -> HostDecision:
    """Triage, then (on proceed) scoring and cast; with `ask`, the clarify pause; with `boundary`,
    the correction boundary. With neither, the same events as host_run, in the same order."""
    call1_input, own_words = question, [question]
    asked = answered = correction = None
    outcome = None  # set only when the pauses decide it
    t = await run_triage(trace, call1_input, own_words)
    if t.output.outcome == "clarify" and ask is not None:
        asked = t.output.clarifying_question
        answered = await ask("clarify", {"question": asked})
        call1_input = f"{question}\n\nThe asker was asked: {asked}\nThey answered: {answered}"
        own_words.append(answered)
        t = await run_triage(trace, call1_input, own_words)
        if t.output.outcome == "clarify":
            outcome = "clarification_unresolved"  # at most one clarify answer per run
    scored = cast = None
    if t.output.outcome == "proceed":
        scored, cast = await _score_and_cast(trace, t)
        if boundary and ask is None:
            trace.emit("user_response", "system", {"kind": "correction", "answer": {"accept": True},
                                                   "via": "auto", "correction": "auto_accepted"})
        elif boundary:
            answer = await ask("correction", {
                "canonical_question": t.output.canonical_question,
                "answer_criterion": t.output.answer_criterion,
                "topology": scored.scoring.topology, "rule": scored.scoring.rule,
                "cast": list(cast.record.output.selected)})
            if "correction" in answer:  # one correction per run, and no second boundary
                correction = answer["correction"]
                before = _snapshot(t, scored, cast)
                call1_input += (f"\n\nAfter reading the restated question "
                                f"\"{t.output.canonical_question}\", the asker corrected it: "
                                f"{correction}")
                own_words.append(correction)
                t = await run_triage(trace, call1_input, own_words)
                scored = cast = None
                if t.output.outcome == "proceed":
                    scored, cast = await _score_and_cast(trace, t)
                elif t.output.outcome == "clarify":
                    outcome = "clarification_unresolved"  # the asker is not asked again
                trace.emit("decision_delta", "host",
                           {"before": before, "after": _snapshot(t, scored, cast)})
    clarification = (Clarification(question=asked, answer=answered, correction=correction)
                     if asked is not None or correction is not None else None)
    return _finish(trace, question, t, scored, cast, clarification, outcome)


async def host_run(trace: RunTrace, question: str) -> dict[str, Any]:
    """The Host alone, as a run body. Returns outcome, answer, topology."""
    return (await host_decide(trace, question)).returned


async def host_triage_only(trace: RunTrace, question: str) -> dict[str, Any]:
    """Call 1 alone (stage 2a). On proceed the record's classification and scoring stay null."""
    trace.annotate("host_mode", "triage_only")
    return _finish(trace, question, await run_triage(trace, question), None).returned
