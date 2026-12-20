"""Run the Host: call 1 (triage), then calls 2 (scoring) and 3 (cast) on proceed. Or none, offline.

    python -m scripts.host_probe "<question>"                 # one live run (1 or 3 calls)
    python -m scripts.host_probe --triage-only "<question>"   # call 1 alone (1 call)
    python -m scripts.host_probe --offline                    # no live calls: prompt checks + canned runs

Offline: the prompt-load checks on all three prompts (and on temp copies with a forbidden term
inserted); then each canned case as its own traced run, with call_model patched separately in
host.triage, host.score and host.cast. Each patch records how often it was called and emits the
same round_trip event call_model would, with zero tokens and cost, marked offline_canned. Every
run that makes call 3 also has its recorded request inspected: exactly the question, archetypes
and roster, with no score, topology or original wording.

P10-J, whose assessment is being written: a whole reply cut at every possible place gives the same events,
one for each figure on the roster and one more; none of the words that look like one is one; a retry starts
again; and an event holds nothing but the attempt, two counts and a figure's id.

P10-J, questions put to the panel: the test of one more bullet in the triage prompt (scripts.triage_replay),
run whole on made replies: each arm its own prompt, the second person, "each thinker", the verdict.
"""

import asyncio
import contextlib
from functools import partial
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import traceback

import host.cast as host_cast
import host.run as host_run_module
import host.score as host_score
import host.triage as host_triage
from core.config import role_config
from core.events import Event
from core.llm import LLMResult
from core.runner import relay
from scripts import offline_traces, triage_replay
from scripts.offline_traces import run_folder
from host.records import DIMENSIONS
from host.triage import DIMENSIONS as DIMENSION_NAMES, normalise
from host.run import host_run, host_triage_only


def line(event: Event) -> str:
    p = event.payload
    if event.type == "round_trip":
        d = (f"{p['latency_s']}s · in {p['input_tokens']} / out {p['output_tokens']} "
             f"(reasoning {p['reasoning_tokens']}) · ${p['est_cost_usd']:.6f}"
             + (" · OFFLINE CANNED" if p.get("offline_canned") else ""))
    elif event.type in ("host_bound", "host_score_bound", "host_cast_bound"):
        d = f"{p['prompt_file']} sha256 {p['prompt_sha256'][:12]}… · {p['role_config']}"
    elif event.type == "host_scoring":
        d = f"totals {p['unit_totals']} · governing unit {p['governing_unit']} · {p['rule']} · {p['score_status']}"
    else:
        d = json.dumps(p, ensure_ascii=False)[:200]
    return f"#{event.seq:<3} {event.type:<22} {event.role:<7} {d}"


async def run_one(question: str, body=host_run, quiet=False) -> tuple[list[Event], str | None]:
    """One traced Host run. Returns its events and the error, if the run failed. What it catches is
    printed with its traceback, quiet or not (N8 (4)): nothing is swallowed."""
    events, error = [], None
    note = "host run (4c)" if body is host_run else "host triage only (4c)"
    try:
        async for event in relay(partial(body, question=question), note, render=lambda e: e):
            if not quiet:
                print(line(event), flush=True)
            events.append(event)
    except Exception as exc:
        error = repr(exc)
        print("".join(traceback.format_exception(exc)), end="", flush=True)
    return events, error


# ---------------------------------------------------------------- offline: canned outputs

def canned(**fields) -> str:
    """One call-1 message item: every field present, unset ones null / []."""
    out = {"outcome": None, "reason": "canned for the offline probe", "direct_answer": None,
           "clarifying_question": None, "explanation": None, "suggested_question": None,
           "canonical_question": None, "answer_criterion": None, "factual_posture": None,
           "factual_gaps": []}
    out.update(fields)
    return json.dumps(out)


def unit(scores, text="canned unit", depends_on=None, empty_rationale=None) -> dict:
    """One scored unit; scores in DIMENSIONS order. empty_rationale names a dimension to blank."""
    return {"text": text, "depends_on": depends_on,
            **{d: {"rationale": "" if d == empty_rationale else f"canned rationale for {d}",
                   "score": s} for d, s in zip(DIMENSIONS, scores, strict=True)}}


def scored(decomposition, units, primary="Moral / Ethical", secondaries=()) -> str:
    """One call-2 message item."""
    return json.dumps({"decomposition": decomposition, "primary_archetype": primary,
                       "secondary_archetypes": list(secondaries), "units": units})


DEFAULT_SCORE = [scored("single", [unit([1, 0, 1, 0, 1])])]  # total 3 → hub_and_spoke

# C5: the legacy cases test four-figure behaviour, whatever the real roster's size. Their roster is
# the first four built figures of the real roster, in roster order: derived, never named.
MACHINE_FOUR = [f for f in host_cast.load_roster() if f.corpus == "built"][:4]
ROSTER_IDS = [f.figure_id for f in MACHINE_FOUR]
# J6: a roster-consistent rating is "adequate" where the corpus is built, "unassessable" where not.
ROSTER_CORPUS = {f.figure_id: f.corpus for f in MACHINE_FOUR}


def machine_four_roster(*_, **__):
    """Stands in for host_cast.load_roster in every case with roster=None."""
    return list(MACHINE_FOUR)


def machine_four_input(roster, real=host_cast.roster_input, **kwargs):
    """Stands in for host_cast.roster_input with it: the real output, for MACHINE_FOUR only."""
    return real([f for f in roster if f.figure_id in ROSTER_IDS], **kwargs)


def roster_rating(figure_id):
    return "adequate" if ROSTER_CORPUS.get(figure_id) == "built" else "unassessable"


def assess(figure_id, corpus="unassessable", relevance="adequate", fit="adequate", reason="canned reason"):
    return {"figure_id": figure_id,
            "archetype_relevance": {"reason": reason, "rating": relevance},
            "question_fit": {"reason": reason, "rating": fit},
            "corpus_suitability": {"reason": reason, "rating": corpus}}


def cast_out(assessments=None, selected=ROSTER_IDS, near_misses=(), tension="canned tension") -> str:
    """One call-3 message item. Default: every figure rated from the roster (J6)."""
    if assessments is None:
        assessments = [assess(f, corpus=roster_rating(f)) for f in ROSTER_IDS]
    return json.dumps({"candidate_assessments": assessments, "selected": list(selected),
                       "panel_diversity": "canned diversity", "panel_redundancy": "canned redundancy",
                       "panel_tension": tension, "near_misses": list(near_misses)})


DEFAULT_CAST = [cast_out()]
OTHERS = [assess(f, corpus=roster_rating(f)) for f in ROSTER_IDS[1:]]  # the other three, rated from the roster
MARCUS = assess("marcus_aurelius", corpus="adequate")

# J6's not-built rule needs a not-built figure, and every roster figure may be built. That case
# gets its own roster: MACHINE_FOUR with its first built figure marked not_built (derived, not named).
UNBUILT = next(fid for fid, corpus in ROSTER_CORPUS.items() if corpus == "built")


def roster_with_unbuilt(*_, **__):
    """MACHINE_FOUR with UNBUILT marked not_built."""
    return [f.model_copy(update={"corpus": "not_built"}) if f.figure_id == UNBUILT else f
            for f in MACHINE_FOUR]


async def fake_search_corpora(question, roster):
    """Phase 9 step 4: the cast call's corpus search, offline. Deterministic passages per built
    figure, worded to carry none of CAST_INPUT_FORBIDDEN."""
    return {f.figure_id: {"ms": 0.0, "passages": [
        {"passage_id": f"{f.figure_id}-p{n}", "locator": f"{f.figure_id} locator {n}",
         "source": "both", "preview": f"probe passage {n} from the writings of {f.figure_id}"}
        for n in range(1, host_cast.SEARCH_PASSAGES + 1)]}
        for f in roster if f.corpus == "built"}


def fake_call_model(texts: list[str], calls: list):
    async def call_model(*, role, instructions, input_items, tools, handlers, trace,
                         max_round_trips=8, text_format=None, on_text=None):
        whole = "".join(texts)
        for end in range(0, len(whole) + 60, 60) if on_text else ():
            on_text(whole[:end], 1)
        calls.append(text_format["name"])
        cfg = role_config(role)
        request = {"model": cfg.model, "instructions": instructions, "input": list(input_items),
                   "tools": tools, "reasoning": {"effort": cfg.reasoning_effort},
                   "text": {"format": text_format}}
        raw_file = trace.write_raw(f"{role}-rt1", {
            "request": request, "response": {"offline_canned": True, "message_texts": texts}})
        trace.emit("round_trip", role, {
            "trip": 1, "started_at": None, "latency_s": 0.0, "input_tokens": 0,
            "cached_input_tokens": 0, "cache_write_tokens": 0, "output_tokens": 0,
            "reasoning_tokens": 0, "tool_calls_requested": [], "est_cost_usd": 0.0,
            "raw_file": raw_file, "offline_canned": True})
        return LLMResult(text="".join(texts), stop_reason="answered", round_trips=1,
                         input_tokens=0, cached_input_tokens=0, cache_write_tokens=0,
                         output_tokens=0, reasoning_tokens=0, cost_usd=0.0, message_texts=texts)
    return call_model


async def canned_research(research_input, trace, search_backend, fetch_backend, **_):
    """The Researcher, canned for this probe (7b.1): every gap searched, nothing found. No model
    call, no search, no fetch. choir_probe runs the real Researcher over replayed pages."""
    from research.factpack import ResearcherOutput, verify
    out = ResearcherOutput.model_validate({"gaps": [
        {"gap_id": g.gap_id, "status": "searched_not_found", "claims": []}
        for g in research_input.gaps]})
    return verify(out, research_input, {})


def case(name, question, triage_texts, status, outcome, score_texts=DEFAULT_SCORE,
         cast_texts=DEFAULT_CAST, roster=None, roster_input=None, **expect):
    """expect: research_needed, researcher_status, invalid, guard, posture (call 1);
    scoring (a subset of Scoring), score_invalid, classification_null (call 2);
    cast (a subset of CastRecord), cast_invalid (call 3).
    roster: a stand-in for host_cast.load_roster during this case's run and checks.
    roster_input: a stand-in for host_cast.roster_input with it (9S: a fabricated built figure
    has no manifest on disk)."""
    return dict(name=name, question=question, triage=triage_texts, score=score_texts,
                cast=cast_texts, status=status, outcome=outcome, roster=roster,
                roster_input=roster_input, expect=expect)


PROCEED = dict(outcome="proceed", canonical_question="Should a city ban private cars from its centre?",
               answer_criterion="A direct answer says whether the city should, and why.",
               factual_posture="mixed")
CITY = "should cities ban cars downtown"
P = [canned(**PROCEED)]
RESEARCH_GAP = [{"gap": "Measured traffic deaths after existing bans", "kind": "needs_research"}]
ok_unit = unit([1, 1, 1, 1, 1])

CASES_4A = [
    case("answer_directly", "What is 17 times 23?",
         [canned(outcome="answer_directly", direct_answer="391")], "complete", "answered_directly"),
    case("clarify", "Should I take it?",
         [canned(outcome="clarify", clarifying_question="What is the 'it' you are deciding about?")],
         "complete", "awaiting_clarification"),
    case("reframe_or_reject", "Which number will win next week's lottery?",
         [canned(outcome="reframe_or_reject", explanation="No reasoning can ground a lottery draw.",
                 suggested_question="Is it rational to buy lottery tickets?")],
         "complete", "reframed"),
    case("reframe_or_reject, no suggestion", "Which number will win next week's lottery?",
         [canned(outcome="reframe_or_reject", explanation="No reasoning can ground a lottery draw.")],
         "complete", "rejected"),
    case("proceed", CITY,
         [canned(**PROCEED, factual_gaps=[{"gap": "Which city", "kind": "user_can_supply"}])],
         "complete", "framed", research_needed=False, researcher_status=None,
         scoring={"topology": "hub_and_spoke", "score_status": "final"}),
    case("proceed + needs_research", CITY, [canned(**PROCEED, factual_gaps=RESEARCH_GAP)],
         "complete", "framed", research_needed=True, researcher_status="ran"),
    # P11-A_02 (S2): a conceptual posture is accepted, and recorded as given
    case("proceed, conceptual posture", "how would i ever tell im dreaming",
         [canned(**{**PROCEED, "canonical_question": "Can a person know that they are dreaming?",
                    "factual_posture": "conceptual"})],
         "complete", "framed", posture="conceptual"),
    case("answer_directly, null direct_answer", "What is 17 times 23?",
         [canned(outcome="answer_directly")], "failed", None,
         invalid="answer_directly: direct_answer must be non-empty"),
    case("proceed carrying direct_answer", CITY, [canned(**PROCEED, direct_answer="Yes.")],
         "failed", None, invalid="proceed: direct_answer must be null"),
    case("two valid message items (H4)", "What is 17 times 23?",
         [canned(outcome="answer_directly", direct_answer="391")] * 2, "failed", None,
         invalid="H4: 2 of 2"),
    case("token-ring in canonical only", "How should a committee take turns speaking?",
         [canned(**{**PROCEED, "canonical_question": "Should a committee speak in a token-ring order?"})],
         "failed", None, guard=["token-ring"]),
    case("token ring (unhyphenated) in canonical only", "How should a committee take turns speaking?",
         [canned(**{**PROCEED, "canonical_question": "Should a committee speak in a token ring order?"})],
         "failed", None, guard=["token-ring"]),
    case("token_ring (underscore) in canonical only", "How should a committee take turns speaking?",
         [canned(**{**PROCEED, "canonical_question": "Should a committee speak in a token_ring order?"})],
         "failed", None, guard=["token-ring"]),
    case("token-ring in both", "Is a token-ring order fair for a committee?",
         [canned(**{**PROCEED, "canonical_question": "Is a token-ring speaking order fair for a committee?"})],
         "complete", "framed"),
]

CASES_4B = [
    case("single, total 4 (boundary)", CITY, P, "complete", "framed",
         [scored("single", [unit([1, 1, 1, 1, 0])])],
         scoring={"unit_totals": [4], "governing_total": 4, "topology": "hub_and_spoke",
                  "rule": "governing total 4 ≤ 4 → hub_and_spoke"}),
    case("single, total 5 (boundary)", CITY, P, "complete", "framed",
         [scored("single", [unit([1, 1, 1, 1, 1])])],
         scoring={"unit_totals": [5], "governing_total": 5, "topology": "token_ring",
                  "rule": "governing total 5 ≥ 5 → token_ring"}),
    case("compound, totals 3 and 6", CITY, P, "complete", "framed",
         [scored("compound", [unit([1, 1, 1, 0, 0], "first"), unit([2, 1, 1, 1, 1], "second")],
                 secondaries=["Political / Institutional"])],
         scoring={"unit_totals": [3, 6], "governing_unit": 1, "governing_total": 6,
                  "topology": "token_ring"}),
    case("nested, valid depends_on", CITY, P, "complete", "framed",
         [scored("nested", [unit([1, 1, 0, 0, 1], "prior"),
                            unit([1, 0, 1, 1, 1], "dependent", depends_on=0)])],
         scoring={"unit_totals": [3, 4], "governing_unit": 1, "topology": "hub_and_spoke"}),
    case("proceed + needs_research → provisional, final", CITY,
         [canned(**PROCEED, factual_gaps=RESEARCH_GAP)], "complete", "framed",
         research_needed=True, scoring={"score_status": "final"},
         scoring_provisional={"score_status": "provisional"}),
    case("single with 2 units", CITY, P, "failed", None,
         [scored("single", [ok_unit, ok_unit])], score_invalid="single: exactly 1 unit required, got 2"),
    case("compound with 1 unit", CITY, P, "failed", None,
         [scored("compound", [ok_unit])], score_invalid="compound: at least 2 units required, got 1"),
    case("compound with non-null depends_on", CITY, P, "failed", None,
         [scored("compound", [ok_unit, unit([1] * 5, depends_on=0)])],
         score_invalid="compound: unit 1 depends_on must be null"),
    case("nested depends_on out of range", CITY, P, "failed", None,
         [scored("nested", [ok_unit, unit([1] * 5, depends_on=2)])],
         score_invalid="nested: unit 1 depends_on 2 is out of range 0..1"),
    case("nested self-reference", CITY, P, "failed", None,
         [scored("nested", [ok_unit, unit([1] * 5, depends_on=1)])],
         score_invalid="nested: unit 1 depends_on itself"),
    case("nested 2-unit cycle", CITY, P, "failed", None,
         [scored("nested", [unit([1] * 5, depends_on=1), unit([1] * 5, depends_on=0)])],
         score_invalid="nested: depends_on cycle through units 0 → 1 → 0"),
    case("primary also in secondaries", CITY, P, "failed", None,
         [scored("single", [ok_unit], secondaries=["Moral / Ethical"])],
         score_invalid="primary_archetype 'Moral / Ethical' also in secondary_archetypes"),
    case("three secondaries", CITY, P, "failed", None,
         [scored("single", [ok_unit], secondaries=["Political / Institutional",
                                                    "Economic / Systemic", "Social / Cultural"])],
         score_invalid="at most 2 secondary_archetypes, got 3"),
    case("empty rationale", CITY, P, "failed", None,
         [scored("single", [unit([1] * 5, empty_rationale="challenge_value")])],
         score_invalid="unit 0: challenge_value rationale must be non-empty"),
    case("two valid score items (H4)", CITY, P, "failed", None,
         DEFAULT_SCORE * 2, score_invalid="H4: 2 of 2"),
    case("clarify → no call 2", "Should I take it?",
         [canned(outcome="clarify", clarifying_question="What is the 'it' you are deciding about?")],
         "complete", "awaiting_clarification", classification_null=True),
]

C = DEFAULT_SCORE  # call 2 output for the call-3 cases
CASES_5B = [
    case("canonical with two '?'", CITY,
         [canned(**{**PROCEED, "canonical_question":
                    "Should a city ban private cars from its centre? And if so, when?"})],
         "failed", None, invalid="proceed: canonical_question must contain exactly one '?', found 2"),
    case("canonical with no '?'", CITY,
         [canned(**{**PROCEED, "canonical_question":
                    "Whether a city should ban private cars from its centre."})],
         "failed", None, invalid="proceed: canonical_question must contain exactly one '?', found 0"),
    case("clarifying question with two '?'", "Should I take it?",
         [canned(outcome="clarify",
                 clarifying_question="What is the 'it'? And when must you decide?")],
         "failed", None, invalid="clarify: clarifying_question must contain exactly one '?', found 2"),
]

CASES_4C = [
    case("valid cast: all four adequate, none unassessable", CITY, P, "complete", "framed", C,
         cast={"would_reject": [], "gate_unassessable": [],
               "gate_not_applied": None,
               "near_miss_note": "roster of four; none to miss"}),
    case("valid cast: Marcus corpus weak", CITY, P, "complete", "framed", C,
         [cast_out([assess("marcus_aurelius", corpus="weak")] + OTHERS)],
         cast={"would_reject": ["marcus_aurelius"], "gate_not_applied": "roster exhausted"}),
    case("figure assessed twice", CITY, P, "failed", None, C,
         [cast_out([MARCUS, MARCUS] + OTHERS)],
         cast_invalid="marcus_aurelius assessed 2 times; exactly once required"),
    case("figure missing", CITY, P, "failed", None, C,
         [cast_out([MARCUS] + OTHERS[:2])], cast_invalid="roster figure charles_darwin not assessed"),
    case("unknown figure assessed", CITY, P, "failed", None, C,
         [cast_out([MARCUS] + OTHERS + [assess("socrates")])],
         cast_invalid="unknown figure socrates assessed"),
    case("not-built figure rated strong", CITY, P, "failed", None, C,
         [cast_out([assess(f, corpus="strong" if f == UNBUILT else roster_rating(f))
                    for f in ROSTER_IDS])],
         roster=roster_with_unbuilt,
         cast_invalid=f"{UNBUILT}: corpus_suitability is strong, but its corpus is not_built"),
    case("built figure rated unassessable", CITY, P, "failed", None, C,
         [cast_out([assess("marcus_aurelius")] + OTHERS)],
         cast_invalid="marcus_aurelius: corpus_suitability is unassessable, but its corpus is built"),
    case("3 selected", CITY, P, "failed", None, C,
         [cast_out(selected=ROSTER_IDS[:3])], cast_invalid="exactly 4 selected required, got 3"),
    case("duplicate in selected", CITY, P, "failed", None, C,
         [cast_out(selected=["marcus_aurelius", "marcus_aurelius", "plato", "charles_darwin"])],
         cast_invalid="selected must be distinct: marcus_aurelius repeated"),
    case("unknown id selected", CITY, P, "failed", None, C,
         [cast_out(selected=ROSTER_IDS[:3] + ["socrates"])],
         cast_invalid="unknown figure socrates selected"),
    case("near miss in the cast", CITY, P, "failed", None, C,
         [cast_out(near_misses=[{"figure_id": "plato", "reason": "canned"}])],
         cast_invalid="near miss plato is in selected"),
    case("empty panel field", CITY, P, "failed", None, C,
         [cast_out(tension="")], cast_invalid="panel_tension must be non-empty"),
    case("two valid cast items (H4)", CITY, P, "failed", None, C,
         DEFAULT_CAST * 2, cast_invalid="H4: 2 of 2"),
    case("clarify → no call 2 or 3", "Should I take it?",
         [canned(outcome="clarify", clarifying_question="What is the 'it' you are deciding about?")],
         "complete", "awaiting_clarification", classification_null=True),
]

# 9S: a roster larger than four. The fifth figure is fabricated (built, plain metadata), so no
# case depends on which real figure is built next (the K12/J6 lesson).
FIVE = "figure_five"
FIVE_ENTRY = host_cast.RosterEntry(figure_id=FIVE, name="Figure Five", handle="the fifth figure",
                                   primary_contribution="a plain stand-in", corpus="built")
FIVE_MANIFEST = {"included_works": ["A Plain Work"], "period": "a plain period", "genre": "prose",
                 "audience_context": "a plain audience",
                 "translation_edition": {"translator": "a plain translator"}}


def roster_with_five(*_, **__):
    """MACHINE_FOUR, then figure_five (built): five figures, whatever the real roster's size."""
    return [*MACHINE_FOUR, FIVE_ENTRY]


def roster_input_with_five(roster, real=host_cast.roster_input, search=None):
    """The real roster_input for the real figures; figure_five's manifest summary, which has no
    file on disk, from FIVE_MANIFEST (and its searched passages, as roster_input shows them)."""
    real_part = real([f for f in roster if f.figure_id != FIVE], search=search)
    five = [{**f.model_dump(), "manifest": FIVE_MANIFEST} for f in roster if f.figure_id == FIVE]
    if search is not None:
        five = [{**entry, "passages_found_for_this_question": [
            {"locator": p["locator"], "preview": p["preview"]}
            for p in search[FIVE]["passages"]]} for entry in five]
    return real_part + five


def five(corpus=None, near=(FIVE,)):
    """Call 3 on the five-figure roster: the four real figures selected, figure_five not.
    corpus: {figure_id: rating} overrides; every other figure adequate."""
    corpus = corpus or {}
    rated = [assess(f, corpus=corpus.get(f, "adequate")) for f in [*ROSTER_IDS, FIVE]]
    return [cast_out(rated, near_misses=[{"figure_id": f, "reason": "canned reason"}
                                         for f in near])]


def cast_fields(would_reject=(), unassessable=(), gate=None, note=None, no_panel=False):
    """Every field of CastRecord that code derives (the output aside)."""
    return {"would_reject": list(would_reject), "gate_unassessable": list(unassessable),
            "gate_not_applied": gate, "near_miss_note": note, "no_viable_panel": no_panel}


WITH_FIVE = dict(roster=roster_with_five, roster_input=roster_input_with_five)
NOTE = "roster of four; none to miss"
CASES_9S = [
    case("9S-1 five, all adequate, figure_five a near miss", CITY, P, "complete", "framed", C,
         five(), **WITH_FIVE, cast=cast_fields()),
    case("9S-2 five, one unselected, near_misses empty", CITY, P, "failed", None, C,
         five(near=()), **WITH_FIVE,
         cast_invalid="near_misses is empty, but 1 roster figure(s) were not selected"),
    case("9S-3 five, selected weak, figure_five adequate", CITY, P, "complete", "framed", C,
         five({"marcus_aurelius": "weak"}), **WITH_FIVE,
         cast=cast_fields(["marcus_aurelius"], gate="host overrode the gate")),
    case("9S-4 five, selected weak, figure_five weak", CITY, P, "complete", "framed", C,
         five({"marcus_aurelius": "weak", FIVE: "weak"}), **WITH_FIVE,
         cast=cast_fields(["marcus_aurelius"], gate="roster exhausted")),
    case("9S-5 five, three weak: no viable panel", CITY, P, "complete", "framed", C,
         five({"marcus_aurelius": "weak", "plato": "weak", FIVE: "weak"}), **WITH_FIVE,
         cast=cast_fields(["marcus_aurelius", "plato"], gate="roster exhausted", no_panel=True)),
    case("9S-6 four, two weak: no viable panel", CITY, P, "complete", "framed", C,
         [cast_out([assess("marcus_aurelius", corpus="weak"), assess("plato", corpus="weak"),
                    *[assess(f, corpus="adequate") for f in ROSTER_IDS[2:]]])],
         cast=cast_fields(["marcus_aurelius", "plato"], gate="roster exhausted", note=NOTE,
                          no_panel=True)),
]

# Words that would show call 3 saw scoring or routing. Snake and spaced forms of the dimensions.
CAST_INPUT_FORBIDDEN = ["score", "topology", "token ring", "hub and spoke", "token_ring",
                        "hub_and_spoke", "threshold",
                        "governing", "rationale", *DIMENSION_NAMES, *DIMENSIONS]


def check_cast_request(c, events, run_dir) -> list[str]:
    """Inspect call 3's recorded request: the input is exactly what code built from the canonical
    question, call 2's archetypes and the roster, and carries no score, topology or original."""
    types = [e.type for e in events]
    if "host_cast_bound" not in types:  # P11-A_02: a FAIL row naming why call 3 never began, not a crash
        failed = next((e.payload.get("error") for e in reversed(events) if e.type == "run_failed"), None)
        return [f"call 3 never began: {failed or 'no host_cast_bound event'}"]
    bound = events[types.index("host_cast_bound")]
    trip = next(e for e in events[types.index("host_cast_bound") + 1:]
                if e.type != "host_cast_progress")  # P10-J: the reply, as it was written
    if trip.type != "round_trip":
        return ["no round_trip after host_cast_bound"]
    request = json.loads((run_dir / "raw" / trip.payload["raw_file"]).read_text())["request"]
    misses = []
    if request["input"] != bound.payload["input_items"]:
        misses.append("recorded request input differs from host_cast_bound input_items")
    triage = next(e.payload["triage"] for e in events if e.type == "host_triage")
    classification = next(e.payload["classification"] for e in events
                          if e.type == "host_classification")
    searched = [e for e in events if e.type == "cast_corpus_search"]
    roster = host_cast.load_roster()
    built = [f.figure_id for f in roster if f.corpus == "built"]
    if len(searched) != 1 or types.index("cast_corpus_search") > types.index("host_cast_bound"):
        return misses + [f"{len(searched)} cast_corpus_search event(s), or not before call 3"]
    search = searched[0].payload["figures"]
    if sorted(search) != sorted(built):
        misses.append(f"corpus searched for {sorted(search)}, built {sorted(built)}")
    if searched[0].payload["query"] != triage["canonical_question"]:
        misses.append("the corpus search's query is not the canonical question")
    expected = host_cast.build_input(
        triage["canonical_question"], classification["primary_archetype"],
        classification["secondary_archetypes"], host_cast.roster_input(roster, search=search))
    if request["input"] != expected:
        misses.append("call 3 input is not exactly question + archetypes + roster + passages")
    sent = json.loads(request["input"][1]["content"])
    for entry in sent:
        if entry["corpus"] == "built":
            shown = entry.get("passages_found_for_this_question")
            want = [{"locator": p["locator"], "preview": p["preview"]}
                    for p in search[entry["figure_id"]]["passages"]]
            if shown != want or len(want) != host_cast.SEARCH_PASSAGES:
                misses.append(f"{entry['figure_id']}: passages shown {shown}")
        elif "passages_found_for_this_question" in entry:
            misses.append(f"{entry['figure_id']}: passages shown for a corpus not built")
    text = normalise(json.dumps(request["input"], ensure_ascii=False))
    canonical = normalise(triage["canonical_question"])  # its own words are allowed through
    hits = [w for w in CAST_INPUT_FORBIDDEN if normalise(w) in text and normalise(w) not in canonical]
    if hits:
        misses.append(f"call 3 input contains {hits}")
    if normalise(c["question"]) in text:
        misses.append("call 3 input contains the original wording")
    if request["instructions"] != host_cast.PROMPT.read_text(encoding="utf-8"):
        misses.append("call 3 instructions are not prompts/host_cast.md")
    # Phase 9 step 4: every figure id in call 3's schema is an enum of exactly the roster's ids
    ids = [f.figure_id for f in host_cast.load_roster()]
    props = request["text"]["format"]["schema"]["properties"]
    for where, node in (("assessed", props["candidate_assessments"]["items"]["properties"]["figure_id"]),
                        ("selected", props["selected"]["items"]),
                        ("near miss", props["near_misses"]["items"]["properties"]["figure_id"])):
        if node.get("enum") != ids:
            misses.append(f"call 3 schema: {where} figure_id enum is {node.get('enum')}, not {ids}")
    if bound.payload.get("figure_id_enum") != ids:
        misses.append("host_cast_bound does not record the roster's ids as the enum")
    return misses


def check_case(c, events, summary, calls, run_dir) -> list[str]:
    """What did not match. Empty means the case passed."""
    status, outcome, expect = c["status"], c["outcome"], c["expect"]
    by_type = {}
    for e in events:
        by_type.setdefault(e.type, []).append(e.payload)
    misses = []

    # Call 2 runs if and only if call 1 proceeded cleanly; call 3 if and only if call 2 did too.
    scored_outcomes = ("framed", "no_viable_panel")  # 9S: the cast is chosen, then the stop
    want_cast_calls = 1 if (outcome in scored_outcomes or "cast_invalid" in expect) else 0
    want_score_calls = 1 if (want_cast_calls or "score_invalid" in expect) else 0
    if want_cast_calls and expect.get("research_needed"):  # 7b.1: provisional, then final
        want_score_calls = 2
    if calls["triage"] != ["host_triage"]:
        misses.append(f"call 1 patch called {calls['triage']}")
    if len(calls["score"]) != want_score_calls:
        misses.append(f"call 2 patch called {len(calls['score'])} times, expected {want_score_calls}")
    if len(calls["cast"]) != want_cast_calls:
        misses.append(f"call 3 patch called {len(calls['cast'])} times, expected {want_cast_calls}")
    want_trips = 1 + want_score_calls + want_cast_calls
    trips = by_type.get("round_trip", [])
    if len(trips) != want_trips or not all(t.get("offline_canned") for t in trips):
        misses.append(f"expected {want_trips} canned round_trips, got {len(trips)}")
    if want_cast_calls:
        misses += check_cast_request(c, events, run_dir)

    if summary["status"] != status:
        misses.append(f"status {summary['status']} != {status}")
    ann = summary["annotations"]
    if ann.get("host_outcome") != outcome:
        misses.append(f"host_outcome {ann.get('host_outcome')} != {outcome}")
    if "host_prompt_sha256" not in ann:
        misses.append("host_prompt_sha256 not annotated")
    want_choir = status == "complete" and outcome == "framed"
    if ("choir_input" in by_type) != want_choir:
        misses.append(f"choir_input emitted: {'choir_input' in by_type}, expected {want_choir}")

    records = by_type.get("host_decision_record", [])
    if len(records) != (1 if status == "complete" else 0):
        misses.append(f"{len(records)} host_decision_record events")
    record = records[0] if records else {}
    if record and record["schema_version"] != "5":
        misses.append(f"record schema_version {record['schema_version']}")
    for key in ("research_needed", "researcher_status"):
        if key in expect and record.get(key) != expect[key]:
            misses.append(f"record {key} {record.get(key)!r} != {expect[key]!r}")
    if "posture" in expect and (record.get("triage") or {}).get("factual_posture") != expect["posture"]:
        misses.append(f"record posture {(record.get('triage') or {}).get('factual_posture')!r} "
                      f"!= {expect['posture']!r}")
    if record:
        scored_run = outcome in scored_outcomes
        if any((record[k] is not None) != scored_run for k in ("classification", "scoring", "cast")):
            misses.append("record classification/scoring/cast presence wrong for the outcome")
        if scored_run:
            if record["cast"] != by_type.get("host_cast", [{}])[0].get("cast"):
                misses.append("host_cast event differs from the record's cast")
            if set(record["prompt_sha256"]) != {"triage", "score", "cast"}:
                misses.append(f"record prompt_sha256 keys {sorted(record['prompt_sha256'])}")
            if ann.get("topology") != record["scoring"]["topology"]:
                misses.append(f"topology annotation {ann.get('topology')!r}")
            if by_type.get("host_scoring", [None])[-1] != record["scoring"]:
                misses.append("host_scoring event differs from the record's scoring")
    if expect.get("classification_null") and record and any(
            record[k] is not None for k in ("classification", "scoring", "cast")):
        misses.append("classification/scoring/cast not null")
    for key, want in expect.get("cast", {}).items():
        got = (record.get("cast") or {}).get(key)
        if got != want:
            misses.append(f"cast {key} {got!r} != {want!r}")
    for field in ("scoring", "scoring_provisional"):
        for key, want in expect.get(field, {}).items():
            got = (record.get(field) or {}).get(key)
            if got != want:
                misses.append(f"{field} {key} {got!r} != {want!r}")

    for event_type, key in (("host_triage_invalid", "invalid"), ("host_score_invalid", "score_invalid"),
                            ("host_cast_invalid", "cast_invalid")):
        if key in expect:
            texts = [json.dumps(p, ensure_ascii=False) for p in by_type.get(event_type, [])]
            if not any(expect[key] in t for t in texts):
                misses.append(f"no {event_type} naming {expect[key]!r}")
    if "guard" in expect:
        tripped = by_type.get("host_guard_tripped", [])
        if not tripped or tripped[0]["phrases"] != expect["guard"]:
            misses.append(f"host_guard_tripped phrases {tripped} != {expect['guard']}")
    return misses


def check_prompt(module, label, error_type, term="topology") -> bool:
    _, sha = module.load_prompt()
    print(f"{module.PROMPT.relative_to(module.ROOT)}: passes · sha256 {sha}")
    text = module.PROMPT.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / module.PROMPT.name
        first_line_end = text.index("\n")
        copy.write_text(text[:first_line_end] + f"\nIt has a {term}." + text[first_line_end:],
                        encoding="utf-8")
        try:
            module.load_prompt(copy)
        except error_type as error:
            print(f"  temp copy with '{term}' inserted: fails · {error}")
            return f"'{term}'" in str(error)
    print(f"  temp copy with '{term}' inserted: PASSED — the {label} check did not fire")
    return False


async def offline() -> int:
    print("######## PROMPT-LOAD CHECKS")
    checks = [  # (name, passed): every check the closing line counts
        ("prompt-load triage", check_prompt(host_triage, "tripwire", host_triage.HostGuardTripped)),
        ("prompt-load score", check_prompt(host_score, "forbidden-term",
                                           host_score.HostScoreInvalid)),
        ("prompt-load cast", check_prompt(host_cast, "forbidden-term", host_cast.HostCastInvalid,
                                          term="score"))]
    rows = []
    for group, cases in (("4a", CASES_4A), ("4b", CASES_4B), ("4c", CASES_4C), ("5b", CASES_5B),
                         ("9s", CASES_9S)):
        for c in cases:
            print(f"\n######## [{group}] {c['name']}  question={c['question']!r}")
            calls = {"triage": [], "score": [], "cast": []}
            real = host_triage.call_model, host_score.call_model, host_cast.call_model
            real_research = host_run_module.research, host_run_module.research_backends
            host_run_module.research = canned_research  # 7b.1: never the live Researcher here
            host_run_module.research_backends = lambda: (None, None)
            real_roster, real_roster_input = host_cast.load_roster, host_cast.roster_input
            real_search = host_cast.search_corpora
            host_cast.search_corpora = fake_search_corpora
            # through the checks: they rebuild call 3's input. roster=None: the derived four (C5).
            host_cast.load_roster = c["roster"] or machine_four_roster
            host_cast.roster_input = c["roster_input"] or (
                real_roster_input if c["roster"] else machine_four_input)
            try:
                host_triage.call_model = fake_call_model(c["triage"], calls["triage"])
                host_score.call_model = fake_call_model(c["score"], calls["score"])
                host_cast.call_model = fake_call_model(c["cast"], calls["cast"])
                try:
                    events, error = await run_one(c["question"])
                finally:
                    host_triage.call_model, host_score.call_model, host_cast.call_model = real
                    host_run_module.research, host_run_module.research_backends = real_research
                if not events:  # the run never began (N8 (4)): a FAIL row naming the error
                    rows.append((group, c["name"], "-", "-", None, None, len(calls["score"]),
                                 len(calls["cast"]), [f"the run has no events: {error}"]))
                    continue
                run_id = events[-1].run_id
                summary = json.loads((run_folder(run_id) / "summary.json").read_text())
                misses = check_case(c, events, summary, calls, run_folder(run_id))
            finally:
                host_cast.load_roster, host_cast.roster_input = real_roster, real_roster_input
                host_cast.search_corpora = real_search
            if error:
                print(f"run failed: {error}")
            ann = summary["annotations"]
            rows.append((group, c["name"], run_id, summary["status"], ann.get("host_outcome"),
                         ann.get("topology"), len(calls["score"]), len(calls["cast"]), misses))
    print("\n######## OFFLINE RUNS (0 live calls)")
    for group, name, run_id, status, outcome, topology, n2, n3, misses in rows:
        print(f"{'PASS' if not misses else 'FAIL'}  {group}  {name:<48} {run_id}  "
              f"{status:<8} {outcome or '-':<22} {topology or '-':<13} call2×{n2} call3×{n3}"
              + (f"  {misses}" if misses else ""))
    checks += [(f"[{group}] {name}", not misses) for group, name, *_, misses in rows]
    checks.append(("built-manifest", check_built_manifests()))
    checks.append(("progress", check_progress()))
    checks.append(("triage-replay", await check_triage_replay()))
    failed = [name for name, passed in checks if not passed]
    print(f"\n{len(rows)} runs + built-manifest, progress and triage-replay checks · "
          + (f"{len(failed)} of {len(checks)} failed: {'; '.join(failed)}" if failed
             else "all checks passed"))
    return 1 if failed else 0


def closing_line(label: str, what: str, misses: list[str]) -> bool:
    print(f"{'PASS' if not misses else 'FAIL'}  {label}: {what}" + (f"  {misses}" if misses else ""))
    return not misses


@contextlib.contextmanager
def triage_answers(answer):
    """call_model in host.triage answers with answer(instructions, question); yields the most at once."""
    real, flight = host_triage.call_model, {"now": 0, "most": 0}

    async def call_model(**kw):
        text = answer(kw["instructions"], kw["input_items"][0]["content"])
        flight["now"] += 1
        flight["most"] = max(flight["most"], flight["now"])
        await asyncio.sleep(0.01)  # runs of both arms are in flight together
        flight["now"] -= 1
        return await fake_call_model([text], [])(**kw)
    host_triage.call_model = call_model
    try:
        yield flight
    finally:
        host_triage.call_model = real


# The bullet scripts.triage_replay tests.
BULLET = """\
- If the question asks whoever answers it about their own life, choices or beliefs, ask it of each
  thinker: where it says "you", write "each thinker", so that every thinker answers for themselves.
  Never make it about an invented person. Such a question may proceed: each thinker can say what
  their writings do and don't show. Where "you" only means people in general, or only asks for an
  opinion on a subject, restate the question without it. Where it asks what to do in the asker's
  own situation, the rule above governs.
"""


def tested_prompts() -> dict[str, str]:
    """triage_replay.load_prompts() with the tested prompt in place, whichever prompt stands now: the old one
    and BULLET, and nothing else, or its hash would refuse it."""
    real = host_triage.PROMPT
    old = real.read_text(encoding="utf-8").replace(BULLET, "")
    place = old.index("- One question, with a single question mark.")
    with tempfile.TemporaryDirectory() as tmp:
        host_triage.PROMPT = Path(tmp) / real.name
        host_triage.PROMPT.write_text(old[:place] + BULLET + old[place:], encoding="utf-8")
        try:
            return triage_replay.load_prompts()
        finally:
            host_triage.PROMPT = real


async def check_triage_replay() -> bool:
    misses = []

    def check(ok, what):
        if not ok:
            misses.append(what)
    for text, want in (("What did you plant?", True), ("You planted much; was it wise?", True),
                       ("Is YOUR work done?", True), ("A choice of yours: was it right?", True),
                       ("Would you’ve done so yourself?", True), ("Did they ask yourselves?", True),
                       ("Should the young leave?", False), ("Is youth wasted, or Youssef late?", False),
                       ("What should a person do?", False), ("", False), (None, False)):
        check(triage_replay.second_person(text) is want, f"second person in {text!r}: {not want}")
    for text, want in (("What did each thinker plant?", True), ("Did EVERY THINKER plant one?", True),
                       ("Which of the thinkers planted?", True), ("What did each of the thinkers plant?", True),
                       ("What is each thinker’s garden for?", True), ("What did the thinker plant?", False),
                       ("What would a thinker plant?", False), ("Should a person plant?", False), (None, False)):
        check(triage_replay.each_thinker(text) is want, f"each thinker in {text!r}: {not want}")
    prompts = tested_prompts()
    kept, plain = "What did each thinker plant in their garden?", "Should a young person plant a garden?"
    one, own = "What did the thinker plant in their garden?", "What should you plant in your garden?"

    def proceed(words):
        return canned(**{**PROCEED, "canonical_question": words})
    clarify = canned(outcome="clarify", clarifying_question="What do you mean by your garden?")

    async def test(new, old=lambda n: plain):
        """One whole test: new(id, sample) is the new prompt's reply, old(n) the question in the old one's
        nth. Returns (rows, verdict, printed)."""
        with tempfile.TemporaryDirectory() as tmp:
            file, out = Path(tmp) / "q.json", Path(tmp) / "out.json"
            file.write_text(json.dumps([{"id": f"{k[0]}{n}", "kind": k, "text": f"MADE {k[0]}{n}"}
                                        for k in triage_replay.KINDS for n in range(1, 9)]))
            runs = [f"s{n}" for n in range(8)]
            for run in runs:
                (Path(tmp) / run).mkdir()
                (Path(tmp) / run / "events.jsonl").write_text(json.dumps(
                    {"type": "host_decision_record", "payload": {"original_question": f"MADE {run}"}}) + "\n")
            questions = triage_replay.load_questions(file, ["s0:thinker", *runs[1:]], Path(tmp))
            asked = {"old": 0}

            def answer(instructions, question):
                if instructions == prompts["old"]:
                    asked["old"] += 1
                    return proceed(old(asked["old"]))
                asked[question] = asked.get(question, 0) + 1
                return new(question.removeprefix("MADE "), asked[question])
            printed = io.StringIO()
            with triage_answers(answer) as flight, contextlib.redirect_stdout(printed):
                code = await triage_replay.live(questions, prompts, out)
            check(code == 0 and 2 <= flight["most"] <= triage_replay.AT_ONCE, f"code {code}, {flight['most']} at once")
            got = json.loads(out.read_text())
        return got["rows"], got["verdict"], printed.getvalue()

    def good(qid, _):
        return proceed(kept if qid[0] == "t" or qid == "s0" else plain)

    def but(**odd):
        """The good replies, but for these: {id_sample: reply}."""
        return lambda qid, n: odd.get(f"{qid}_{n}") or good(qid, n)
    rows, v, printed = await test(good)

    def counts(v):
        return [v["asked_of_each"], v["others_with_thinkers"], v["others_with_you"]["new"],
                v["others_with_you"]["old"], v["saved_proceed"]]
    check(len(rows) == 78 and v["adopted"] and counts(v) == [[18, 18], [0, 30], [0, 30], [0, 30], [14, 14]],
          f"all good: {v}")
    check("MADE" not in printed and kept not in printed and plain not in printed, "a question is printed")
    arms = [(r["id"], r["arm"]) for r in rows]
    check(sorted(set(arms)) == sorted({*((r["id"], "new") for r in rows), *((r["id"], "old") for r in rows if r["kind"] == "other")})
          and all(arms.count(a) == 2 for a in arms), "who is asked what, and how often")
    for r in rows:  # what was sent, from the raw request, never from what the script says of it
        raw = json.loads(next((run_folder(r["run_id"]) / "raw").glob("*.json")).read_text())["request"]
        sent = hashlib.sha256(raw["instructions"].encode("utf-8")).hexdigest()
        check(sent == triage_replay.PROMPT_SHA256[r["arm"]], f"{r['id']} {r['arm']}: another prompt was sent")
        check(raw["input"] == [{"role": "user", "content": f"MADE {r['id']}"}], f"{r['id']}: another question")
    both = proceed("What did each thinker plant in your garden?")  # asked of each, and still of "you"
    late = {f"o{n}_1": proceed(own) for n in (2, 3, 4)}
    _, v, _ = await test(but(t1_1=proceed(one), t2_1=both, o1_1=proceed(one), s3_2=clarify, **late),
                         old=lambda n: own if n == 1 else plain)
    check(v["adopted"] and counts(v) == [[16, 18], [1, 30], [3, 30], [1, 30], [13, 14]], f"each rule just met: {v}")
    for label, odd, broken in (
            ("three not asked of each", dict(t1_1=proceed(one), t2_1=both, s0_2=clarify), "asked_of_each"),
            ("two others with thinkers", dict(o1_1=proceed(kept), s4_1=proceed(one)), "others_without_thinkers"),
            ("three more with you than the old prompt", late, "no_more_you"),
            ("two saved ones stopped", dict(s1_1=clarify, s2_2="not a reply"), "saved_proceed")):
        rows, v, _ = await test(but(**odd))
        check(not v["adopted"] and [k for k, ok in v["holds"].items() if not ok] == [broken], f"{label}: {v}")
    check([(r["outcome"], r["error"]) for r in rows if (r["id"], r["arm"]) == ("s2", "new")] == [
        ("proceed", None), ("failed", "HostTriageInvalid")], "a reply that fails is a row")
    check(triage_replay.verdict(rows[:-1])["adopted"] is False, "a missing reply")
    real = dict(triage_replay.PROMPT_SHA256)
    for arm in real:  # a prompt that is not the pinned one
        triage_replay.PROMPT_SHA256[arm] = "0" * 64
        try:
            tested_prompts()
            misses.append(f"another {arm} prompt was taken")
        except ValueError:
            pass
        triage_replay.PROMPT_SHA256.update(real)
    try:
        triage_replay.outside_repo(host_triage.ROOT / "scripts" / "q.json")
        misses.append("a file of questions in the repository was taken")
    except ValueError:
        pass
    return closing_line("triage-replay check", "six whole tests on made replies, each call's prompt read from its "
                        "raw request", misses)


def check_progress() -> bool:
    """P10-J: AssessmentReader on replies that try to fool it, and the events of a real select_cast."""
    misses, ids = [], [f.figure_id for f in host_cast.load_roster()]

    def assessment(fid, reason="fits"):
        rated = {"reason": reason, "rating": "strong"}
        return {"figure_id": fid, "archetype_relevance": rated, "question_fit": rated,
                "corpus_suitability": rated}

    def events(text, cuts, attempts=(1,)):
        got = []
        reader = host_cast.AssessmentReader(ids, got.append)
        for attempt in attempts:
            for end in cuts:
                reader(text[:end], attempt)
        return got

    def expected(written, attempt=1):
        return [*({"attempt": attempt, "written": n, "of": len(ids), "writing": f} for n, f in enumerate(written)),
                {"attempt": attempt, "written": len(written), "of": len(ids), "writing": None}]
    tricks = ['"figure_id": "plato"', '"selected": [', 'a " quote, a \\ and a \\" too', "}]},{[",
              '{"candidate_assessments": [{"figure_id": "plato"}]}', "\n\t“é” \U0001f600"]
    reply = {"candidate_assessments": [assessment(f, tricks[i % len(tricks)]) for i, f in enumerate(ids)],
             "selected": ids[:4], "near_misses": [{"figure_id": ids[5], "reason": tricks[0]}],
             "panel_tension": tricks[1]}
    for name, text in (("plain", json.dumps(reply, ensure_ascii=False)), ("indented, escaped", json.dumps(
            reply, indent=2)), ("an id in escapes", json.dumps(reply).replace('"plato"', '"pl\\u0061to"'))):
        want, size = expected(ids), len(text)
        for cut in range(size + 1):  # the reply in two pieces, at every place there is
            if events(text, (cut, size)) != want:
                misses.append(f"{name}: cut at {cut} gives other events")
                break
        for step in (1, 2, 3, 7, 50):
            if events(text, [*range(0, size, step), size]) != want:
                misses.append(f"{name}: pieces of {step} give other events")
        if events(text, (size // 3,), (1,)) + events(text, (size,), (2,)) != [
                e for e in events(text, (size // 3,), (1,))] + expected(ids, 2):
            misses.append(f"{name}: an attempt number")
        reader_got = []
        reader = host_cast.AssessmentReader(ids, reader_got.append)
        reader(text[:size // 3], 1)
        reader(text, 2)
        if reader_got[-(len(ids) + 1):] != expected(ids, 2) or len(reader_got) == len(ids) + 1:
            misses.append(f"{name}: a retry does not start again from 0")
    odd = {"near_misses": [{"figure_id": ids[7], "reason": "r"}], "candidate_assessments": [
        assessment(ids[0]), assessment("nobody"), assessment(ids[0]), assessment(ids[1])],
        "notes": [{"figure_id": ids[8]}], "selected": []}
    text = json.dumps(odd)
    if events(text, range(len(text) + 1)) != expected(ids[:2]):
        misses.append(f"an unknown id, one given twice, others elsewhere: {events(text, (len(text),))}")

    async def through_the_sdk():  # the real call, streamed, and dropped once
        import core.llm as llm
        from core.trace import RunTrace
        from scripts import fake_stream as fs
        picked = {**reply, "panel_diversity": "d", "panel_redundancy": "r"}
        for key in ("archetype_relevance", "question_fit", "corpus_suitability"):
            for a in picked["candidate_assessments"]:
                a[key] = {"reason": a[key]["reason"], "rating": "strong"}
        text = json.dumps(picked)
        pieces = [fs.delta(text[i:i + 37]) for i in range(0, len(text), 37)]
        trace, kept = RunTrace(), (llm._client, host_cast.search_corpora)
        async with fs.sdk_client(lambda n, r: fs.Answer(pieces[:len(pieces) // 2]) if n == 1 else fs.Answer(
                [*pieces, fs.final(fs.response(text))])) as (client, sent):
            llm._client, host_cast.search_corpora = client, fake_search_corpora
            try:
                cast = await host_cast.select_cast(trace, "a question", "a", [])
            finally:
                llm._client, host_cast.search_corpora = kept
                trace.finish("complete")
        return cast, sent, [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()]
    cast, sent, trail = asyncio.run_coroutine_threadsafe(through_the_sdk(), _side_loop()).result(60)
    got = [e["payload"] for e in trail if e["type"] == "host_cast_progress"]
    first = [p for p in got if p["attempt"] == 1]
    if got[len(first):] != expected(ids, 2) or first != expected(ids)[:len(first)] or not 5 < len(first) < len(ids):
        misses.append(f"through the SDK: {len(first)} events, then {len(got) - len(first)}")
    if any(set(p) != {"attempt", "written", "of", "writing"} for p in got):
        misses.append(f"an event holds more than it may: {got[0]}")
    if cast.record.output.selected != ids[:4] or [r.get("stream") for r in sent] != [True, True]:
        misses.append("the cast, or a request that was not streamed")
    if trail[-1]["type"] != "host_cast" or {e["role"] for e in trail} != {"host"}:
        misses.append(f"the events' order: {trail[-1]['type']}")
    print(f"{'PASS' if not misses else 'FAIL'}  progress check: three replies cut at every place, {len(got)} events "
          "through the SDK" + (f"  {misses}" if misses else ""))
    return not misses


def _side_loop():
    """A loop on a thread of its own: the checks above are plain functions inside a running one."""
    import threading
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return loop


def check_built_manifests() -> bool:
    """Phase 9 step 4: every built figure's real Manifest gives the cast call's roster input and
    list_my_works' fields, read by the real functions (two Manifests lacked a translator, and every
    live run with eight built figures failed at the cast call). Figure-agnostic; the negative half,
    on a temporary copy, shows the check can fail."""
    import shutil
    from retrieval.tools import my_works
    misses = []
    roster = host_cast.load_roster()
    built = [f.figure_id for f in roster if f.corpus == "built"]
    try:
        host_cast.roster_input(roster)
    except Exception as error:  # noqa: BLE001
        misses.append(f"roster_input on the real roster: {error!r}")
    for fid in built:
        manifest = json.loads((host_cast.CORPORA / fid / "manifest.json").read_text(encoding="utf-8"))
        try:
            my_works(manifest)
        except Exception as error:  # noqa: BLE001
            misses.append(f"my_works({fid}): {error!r}")
    with tempfile.TemporaryDirectory() as tmp:  # negative: the first built figure loses its translator
        for fid in built:
            (Path(tmp) / fid).mkdir()
            shutil.copy(host_cast.CORPORA / fid / "manifest.json", Path(tmp) / fid / "manifest.json")
        path = Path(tmp) / built[0] / "manifest.json"
        broken = json.loads(path.read_text(encoding="utf-8"))
        del broken["translation_edition"]["translator"]
        path.write_text(json.dumps(broken), encoding="utf-8")
        for label, call in (("roster_input", lambda: host_cast.roster_input(roster, corpora=Path(tmp))),
                            ("my_works", lambda: my_works(broken))):
            try:
                call()
                misses.append(f"{label} accepted a Manifest with no translator")
            except KeyError:
                pass
    print(f"{'PASS' if not misses else 'FAIL'}  built-manifest check: {len(built)} built figures"
          + (f"  {misses}" if misses else ""))
    return not misses


# ---------------------------------------------------------------- live

async def live(question: str, triage_only: bool) -> int:
    events, error = await run_one(question, host_triage_only if triage_only else host_run)
    if error:
        print(f"RUN FAILED: {error}")
    if not events:
        return 1
    record = [e.payload for e in events if e.type == "host_decision_record"]
    if record:
        print("\n--- decision record ---")
        print(json.dumps(record[0], indent=2, ensure_ascii=False))
    trips = [e.payload for e in events if e.type == "round_trip"]
    print(f"\nlive calls: {len(trips)} · estimated cost: "
          f"${sum(t['est_cost_usd'] for t in trips):.8f}")
    print(f"trace: traces/{events[-1].run_id}")
    return 0 if events[-1].type == "run_complete" else 1


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--triage-only", action="store_true")
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    if args.offline == bool(args.question):
        parser.error("give a question, or --offline (not both)")
    if args.offline and args.triage_only:
        parser.error("--triage-only is for live runs")
    sys.exit(offline_traces.offline(offline, args.keep) if args.offline
             else asyncio.run(live(args.question, args.triage_only)))
