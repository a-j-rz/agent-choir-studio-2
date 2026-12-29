"""The Host's run bodies: call 1, then calls 2 and 3 if and only if call 1 returned proceed.

Call 3 receives the canonical question and call 2's archetypes, and nothing else: not the scores,
not the topology, not the original wording.

The decision record is emitted once, at the end, carrying everything. ChoirInput is emitted just
before it, on proceed only: the canonical question, and nothing the Host learned on the way.

In a deliberation run (5e; Decisions K8, J7) the asker may be asked, through `ask`: one clarifying
question from call 1, then call 1 again with the exchange appended; and, with `boundary`, the
correction boundary after calls 2–3, where a correction re-runs calls 1–3 once (decision_delta
records before and after) and no second boundary follows. The boundary shows the Host's alternates
beside its first four (P10-J); the asker may accept either, and after a correction the first is asked. With no `ask` (--auto, the probes) the
boundary is recorded as auto_accepted and a clarify ends the run, as before (J5).

The Researcher (7b.1; Decisions M3): when triage lists a needs_research gap, call 2
scores provisionally, the Researcher runs on those gaps, call 2 scores again with the pack (its
input: the question, then the pack block; the prompt is unchanged), and the topology comes from
that final score. The pack is frozen into ChoirInput. A correction at the boundary repeats the
whole path, the Researcher included, so it spends a second query budget. Any Researcher exception
fails the run with outcome researcher_failed; a pack with nothing found is not a failure.

With a document (V2.1) every one of the Host's calls is shown it, after a correction too, and the
Researcher is off: what it searches for could carry the document outside. The gaps it would have looked into are in one research_skipped event.
"""

from collections import Counter
import hashlib
from typing import Any, Awaitable, Callable, NamedTuple

from core.llm import BudgetExhausted
from core.trace import RunTrace
from document.carry import RunDocument
from host.cast import Cast, select_cast
from host.records import (ChoirInput, Clarification, FactPackForChoir, HostDecisionRecord,
                          PACK_BLOCK_SHA256, ResearchSummary, ScoreChange)
from host.score import Scored, score_canonical, score_change
from host.triage import Triaged, host_outcome, run_triage
from research.factpack import Gap, ResearchInput, choir_view, fact_ids
from research.fetch import LiveFetch
from research.researcher import research
from research.search import ExaSearch


def research_backends():
    """(search, fetch) for a live run. The offline probes replace this with replay backends."""
    return ExaSearch(), LiveFetch()


class ResearcherFailed(Exception):
    """The Researcher raised: the run fails with outcome researcher_failed (7b.1)."""

    def __init__(self, cause: Exception, provisional: Scored):
        super().__init__(f"researcher failed: {cause!r}")
        self.cause, self.provisional = cause, provisional


class HostPath(NamedTuple):
    """What calls 2–3 and the Researcher produced on one pass."""

    scored: Scored  # the final scoring
    provisional: Scored | None  # before the Researcher; None when it did not run
    research: ResearchSummary | None
    fact_pack: FactPackForChoir | None
    change: ScoreChange | None
    cast: Cast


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
            outcome: str | None = None, path: HostPath | None = None,
            failed: ResearcherFailed | None = None, cast_asked: str = "first",
            document: RunDocument | None = None) -> HostDecision:
    out = t.output
    prompts = {"triage": t.prompt_sha256}
    if scored is not None:
        prompts["score"] = scored.prompt_sha256
    if cast is not None:
        prompts["cast"] = cast.prompt_sha256
    provisional = failed.provisional if failed else (path.provisional if path else None)
    if provisional is not None:
        prompts["score"] = provisional.prompt_sha256
    record = HostDecisionRecord(
        original_question=question, prompt_sha256=prompts, triage=out,
        research_needed=t.research_needed,
        researcher_status=("failed" if failed else "ran" if path and path.research else
                           "off" if document is not None and t.research_needed else None),
        research=path.research if path else None,
        classification=scored.classification if scored else None,
        scoring_provisional=provisional.scoring if provisional else None,
        scoring=scored.scoring if scored else None,
        score_change=path.change if path else None,
        cast=cast.record if cast else None, clarification=clarification,
        cast_asked=cast_asked if cast else None)

    choir_input = None
    if out.outcome == "proceed" and failed is None:
        with_it = {} if document is None else {"schema_version": "5", "document": document}
        choir_input = ChoirInput(canonical_question=out.canonical_question,
                                 fact_pack=path.fact_pack if path else None, **with_it)
        trace.emit("choir_input", "host", {**choir_input.model_dump(),
                                           "pack_block_sha256": PACK_BLOCK_SHA256})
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


def research_input(t: Triaged) -> ResearchInput:
    """The canonical question and the needs_research gaps only, G1… in triage order."""
    gaps = [g for g in t.output.factual_gaps if g.kind == "needs_research"]
    assert all(g.kind == "needs_research" for g in gaps)  # no other kind is ever passed
    return ResearchInput(canonical_question=t.output.canonical_question,
                         gaps=[Gap(gap_id=f"G{i}", text=g.gap) for i, g in enumerate(gaps, 1)])


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def research_skipped(trace: RunTrace, stage: str, gaps: list[str], round: int | None = None) -> None:
    """A run with a document searches for nothing (V2.1): what it would have looked for, and why not."""
    trace.emit("research_skipped", "host", {"reason": "document", "stage": stage, "gaps": gaps}, round=round)


async def _score_and_cast(trace: RunTrace, t: Triaged, document: RunDocument | None = None) -> HostPath:
    """Score; with a needs_research gap, provisional → Researcher → final. Then the cast. A document
    turns the Researcher off, and both calls are shown it."""
    question = t.output.canonical_question
    provisional = summary = fact_pack = change = None
    if document is not None and t.research_needed:
        research_skipped(trace, "pre_panel", [g.text for g in research_input(t).gaps])
    if t.research_needed and document is None:
        provisional = await score_canonical(trace, question, status="provisional")
        search, fetch = research_backends()
        try:
            pack = await research(research_input(t), trace, search, fetch)
        except BudgetExhausted:
            raise  # 8b (D1): the run's budget, never researcher_failed
        except Exception as error:  # any Researcher failure fails the run; never retried
            raise ResearcherFailed(error, provisional) from error
        view = choir_view(pack)
        fact_pack = FactPackForChoir(view_text=view, view_sha256=_sha(view),
                                     pack_sha256=_sha(pack.model_dump_json()),
                                     fact_ids=fact_ids(pack))
        summary = ResearchSummary(
            pack_sha256=fact_pack.pack_sha256, choir_view_sha256=fact_pack.view_sha256,
            gaps_passed=len(pack.gaps), gaps_by_status=dict(Counter(g.status for g in pack.gaps)))
        scored = await score_canonical(trace, question, status="final", fact_pack=fact_pack)
        change = score_change(provisional, scored)
    else:
        scored = await score_canonical(trace, question, status="final", document=document)
    c = scored.classification
    cast = await select_cast(trace, question, c.primary_archetype, list(c.secondary_archetypes), document)
    return HostPath(scored, provisional, summary, fact_pack, change, cast)


async def _research_failed(trace: RunTrace, question: str, t: Triaged, failure: ResearcherFailed,
                           clarification: Clarification | None):
    """The record, with researcher_status failed and no ChoirInput; then the run fails."""
    cause = failure.cause
    trace.emit("researcher_failed", "host", {"error": repr(cause),
                                             "reasons": getattr(cause, "reasons", None)})
    _finish(trace, question, t, None, None, clarification, outcome="researcher_failed",
            failed=failure)
    raise failure


def _snapshot(t: Triaged, scored: Scored | None, cast: Cast | None) -> dict[str, Any]:
    """What a correction can change, for decision_delta."""
    return {"canonical_question": t.output.canonical_question,
            "governing_total": scored.scoring.governing_total if scored else None,
            "topology": scored.scoring.topology if scored else None,
            "cast": list(cast.record.output.selected) if cast else None}


async def host_decide(trace: RunTrace, question: str, ask: Ask | None = None,
                      boundary: bool = False, document: RunDocument | None = None) -> HostDecision:
    """Triage, then (on proceed) scoring and cast; with `ask`, the clarify pause; with `boundary`,
    the correction boundary. With neither, the same events as host_run, in the same order."""
    call1_input, own_words = question, [question]
    asked = answered = correction = None
    outcome = None  # set only when the pauses decide it
    cast_asked = "first"  # P10-J: the alternates only where the asker says so
    t = await run_triage(trace, call1_input, own_words, document)
    if t.output.outcome == "clarify" and ask is not None:
        asked = t.output.clarifying_question
        answered = await ask("clarify", {"question": asked})
        call1_input = f"{question}\n\nThe asker was asked: {asked}\nThey answered: {answered}"
        own_words.append(answered)
        t = await run_triage(trace, call1_input, own_words, document)
        if t.output.outcome == "clarify":
            outcome = "clarification_unresolved"  # at most one clarify answer per run
    scored = cast = path = None
    if t.output.outcome == "proceed":
        try:
            path = await _score_and_cast(trace, t, document)
        except ResearcherFailed as failure:
            await _research_failed(trace, question, t, failure,
                                   Clarification(question=asked, answer=answered, correction=None)
                                   if asked is not None else None)
        scored, cast = path.scored, path.cast
        if boundary and ask is None:
            trace.emit("user_response", "system", {"kind": "correction", "answer": {"accept": True},
                                                   "via": "auto", "correction": "auto_accepted"})
        elif boundary:
            answer = await ask("correction", {
                "canonical_question": t.output.canonical_question,
                "answer_criterion": t.output.answer_criterion,
                "topology": scored.scoring.topology, "rule": scored.scoring.rule,
                "cast": list(cast.record.output.selected),
                "alternates": list(cast.record.alternates)})
            cast_asked = answer.get("cast", "first")
            if "correction" in answer:  # one correction per run, and no second boundary
                correction = answer["correction"]
                before = _snapshot(t, scored, cast)
                call1_input += (f"\n\nAfter reading the restated question "
                                f"\"{t.output.canonical_question}\", the asker corrected it: "
                                f"{correction}")
                own_words.append(correction)
                t = await run_triage(trace, call1_input, own_words, document)
                scored = cast = path = None
                cast_asked = "first"  # the Host chooses again, and nobody is asked again
                if t.output.outcome == "proceed":  # the whole path again, Researcher included
                    try:
                        path = await _score_and_cast(trace, t, document)
                    except ResearcherFailed as failure:
                        await _research_failed(trace, question, t, failure,
                                               Clarification(question=asked, answer=answered,
                                                             correction=correction))
                    scored, cast = path.scored, path.cast
                elif t.output.outcome == "clarify":
                    outcome = "clarification_unresolved"  # the asker is not asked again
                trace.emit("decision_delta", "host",
                           {"before": before, "after": _snapshot(t, scored, cast)})
    clarification = (Clarification(question=asked, answer=answered, correction=correction)
                     if asked is not None or correction is not None else None)
    return _finish(trace, question, t, scored, cast, clarification, outcome, path,
                   cast_asked=cast_asked, document=document)


async def host_run(trace: RunTrace, question: str) -> dict[str, Any]:
    """The Host alone, as a run body. Returns outcome, answer, topology."""
    return (await host_decide(trace, question)).returned


async def host_triage_only(trace: RunTrace, question: str) -> dict[str, Any]:
    """Call 1 alone (stage 2a). On proceed the record's classification and scoring stay null."""
    trace.annotate("host_mode", "triage_only")
    return _finish(trace, question, await run_triage(trace, question), None).returned
