"""The Host's records (Decisions J1–J4).

TriageOutput is call 1's output, validated against TEXT_FORMAT; ClassificationOutput is call 2's,
validated against SCORE_TEXT_FORMAT; CastOutput is call 3's, validated against CAST_TEXT_FORMAT.
Our code adds schema_version (the model is never asked to echo a constant). Scoring and CastRecord
are computed by code; the model never sees them.
ChoirInput is what crosses to the Choir. HostDecisionRecord is what the Host decided and why, for
the trace and the user only.
"""

import copy
import hashlib
import re
from typing import Annotated, Any, ClassVar, Literal, get_args

from pydantic import BaseModel, BeforeValidator, ConfigDict, model_serializer, model_validator

from document.carry import RunDocument, with_document

Outcome = Literal["answer_directly", "clarify", "reframe_or_reject", "proceed"]


class FactualGap(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    gap: str
    kind: Literal["user_can_supply", "needs_research", "unknowable"]


class TriageOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"  # added by our code; the model never writes it
    outcome: Outcome
    reason: str
    direct_answer: str | None  # answer_directly
    clarifying_question: str | None  # clarify
    explanation: str | None  # reframe_or_reject
    suggested_question: str | None  # reframe_or_reject, optional
    canonical_question: str | None  # proceed
    answer_criterion: str | None  # proceed
    factual_posture: Literal["normative", "quantitative", "mixed", "conceptual"] | None  # proceed
    factual_gaps: list[FactualGap]  # proceed; may be empty


_NULLABLE = {"type": ["string", "null"]}

# Hand-written so it can be read. Strict mode: every field required (nullable where it does not
# belong to the outcome), no extra properties. Which fields are filled is checked in code.
TEXT_FORMAT = {
    "type": "json_schema",
    "name": "host_triage",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "outcome": {"type": "string",
                        "enum": ["answer_directly", "clarify", "reframe_or_reject", "proceed"]},
            "reason": {"type": "string"},
            "direct_answer": _NULLABLE,
            "clarifying_question": _NULLABLE,
            "explanation": _NULLABLE,
            "suggested_question": _NULLABLE,
            "canonical_question": _NULLABLE,
            "answer_criterion": _NULLABLE,
            "factual_posture": {"type": ["string", "null"],
                                "enum": ["normative", "quantitative", "mixed", "conceptual", None]},
            "factual_gaps": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "gap": {"type": "string"},
                        "kind": {"type": "string",
                                 "enum": ["user_can_supply", "needs_research", "unknowable"]},
                    },
                    "required": ["gap", "kind"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["outcome", "reason", "direct_answer", "clarifying_question", "explanation",
                     "suggested_question", "canonical_question", "answer_criterion",
                     "factual_posture", "factual_gaps"],
        "additionalProperties": False,
    },
}

# The schema and the classes must not drift apart: checked at import.
_schema = TEXT_FORMAT["schema"]
assert set(_schema["properties"]) == set(TriageOutput.model_fields) - {"schema_version"}
assert set(_schema["required"]) == set(_schema["properties"])
_gap = _schema["properties"]["factual_gaps"]["items"]
assert set(_gap["properties"]) == set(_gap["required"]) == set(FactualGap.model_fields)
assert _schema["properties"]["outcome"]["enum"] == list(Outcome.__args__)
# P11-A_02: the posture's enum too (conceptual added), so the schema and the class cannot differ.
assert _schema["properties"]["factual_posture"]["enum"] == [
    *get_args(get_args(TriageOutput.model_fields["factual_posture"].annotation)[0]), None]
assert _gap["properties"]["kind"]["enum"] == list(FactualGap.model_fields["kind"].annotation.__args__)


# ---------------------------------------------------------------- call 2: classification and scoring

# Exactly as written in prompts/host_score.md.
Archetype = Literal["Moral / Ethical", "Strategic / Competitive", "Political / Institutional",
                    "Economic / Systemic", "Psychological / Interpersonal", "Scientific / Epistemic",
                    "Personal / Existential", "Social / Cultural"]
DIMENSIONS = ["value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
              "challenge_value", "consequence_stakes"]


class DimensionScore(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # rationale first: structured output is generated in field order, so the score follows it
    rationale: str
    score: Literal[0, 1, 2]


class ScoredUnit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    depends_on: int | None  # nested only: index of the unit this one depends on
    value_conflict: DimensionScore
    interpretive_ambiguity: DimensionScore
    cross_domain_interaction: DimensionScore
    challenge_value: DimensionScore
    consequence_stakes: DimensionScore


class ClassificationOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"  # added by our code; the model never writes it
    decomposition: Literal["single", "compound", "nested"]
    primary_archetype: Archetype
    secondary_archetypes: list[Archetype]  # at most 2, distinct, not the primary: checked in code
    units: list[ScoredUnit]


_DIMENSION_SCHEMA = {
    "type": "object",
    "properties": {
        "rationale": {"type": "string"},
        "score": {"type": "integer", "enum": [0, 1, 2]},
    },
    "required": ["rationale", "score"],
    "additionalProperties": False,
}
_ARCHETYPE_SCHEMA = {"type": "string", "enum": list(Archetype.__args__)}

# Hand-written so it can be read. No field for a total or a topology: those are code's.
SCORE_TEXT_FORMAT = {
    "type": "json_schema",
    "name": "host_classification",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "decomposition": {"type": "string", "enum": ["single", "compound", "nested"]},
            "primary_archetype": _ARCHETYPE_SCHEMA,
            "secondary_archetypes": {"type": "array", "items": _ARCHETYPE_SCHEMA},
            "units": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "depends_on": {"type": ["integer", "null"]},
                        **{d: _DIMENSION_SCHEMA for d in DIMENSIONS},
                    },
                    "required": ["text", "depends_on", *DIMENSIONS],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["decomposition", "primary_archetype", "secondary_archetypes", "units"],
        "additionalProperties": False,
    },
}

# The schema and the classes must not drift apart: checked at import.
_score = SCORE_TEXT_FORMAT["schema"]
assert set(_score["properties"]) == set(ClassificationOutput.model_fields) - {"schema_version"}
assert set(_score["required"]) == set(_score["properties"])
_unit = _score["properties"]["units"]["items"]
assert set(_unit["properties"]) == set(_unit["required"]) == set(ScoredUnit.model_fields)
assert set(DIMENSIONS) == set(ScoredUnit.model_fields) - {"text", "depends_on"}
assert list(_DIMENSION_SCHEMA["properties"]) == list(DimensionScore.model_fields) == ["rationale", "score"]
assert _DIMENSION_SCHEMA["properties"]["score"]["enum"] == list(
    DimensionScore.model_fields["score"].annotation.__args__)
assert _score["properties"]["decomposition"]["enum"] == list(
    ClassificationOutput.model_fields["decomposition"].annotation.__args__)


class Scoring(BaseModel):
    """Computed by code from ClassificationOutput (Decisions J1). Never by a model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit_totals: list[int]
    governing_unit: int  # index of the highest total; ties go to the lowest index
    governing_total: int
    topology: Literal["hub_and_spoke", "token_ring"]
    rule: str  # e.g. "governing total 6 ≥ 5 → token_ring"
    # 7b.1: "provisional" (before the Researcher) or "final". The third value is written by
    # pre-7b.1 runs only; it stays so their traces still read.
    score_status: Literal["provisional", "final", "provisional_is_final_research_not_run"]


class DimensionChange(BaseModel):
    """One score that changed between the provisional and the final scoring."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: int
    dimension: str
    score: list[int]  # [before, after]
    rationale: list[str]  # [before, after]


class ScoreChange(BaseModel):
    """Provisional → final, computed in code (Decisions M3). dimensions is empty when the unit
    counts differ; note then says so."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    governing_total: list[int]  # [before, after]
    topology: list[str]  # [before, after]
    units: list[int]  # [n_before, n_after]
    dimensions: list[DimensionChange]
    note: str | None  # "units changed" when the unit counts differ


# ---------------------------------------------------------------- call 3: cast assessment and selection

Rating = Literal["strong", "adequate", "weak"]
CorpusRating = Literal["strong", "adequate", "weak", "unassessable"]


class Judged(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: str  # first: the rating follows its reason
    rating: Rating


class CorpusJudged(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: str
    rating: CorpusRating  # unassessable if and only if the corpus is not built: checked in code


class CandidateAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    figure_id: str
    archetype_relevance: Judged
    question_fit: Judged
    corpus_suitability: CorpusJudged


class NearMiss(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    figure_id: str
    reason: str


def _as_texts(value: Any) -> Any:
    """Whatever stands where the second four should: a list of texts, for code to check (P10-J). A
    fault there is recorded and never ends a run, so it must not fail the whole reply."""
    return [x if isinstance(x, str) else repr(x)
            for x in (value if isinstance(value, list) else [value])]


class _LaterFields(BaseModel):
    """A record read back from before a field was added says so: the fields named in LATER are left
    out of its dump when it did not have them, so it is written as it was read, byte for byte."""

    LATER: ClassVar[tuple[str, ...]] = ()

    @model_serializer(mode="wrap")
    def _as_it_was(self, handler):
        out = handler(self)
        return {k: v for k, v in out.items() if k not in self.LATER or k in self.model_fields_set}


class CastOutput(_LaterFields):
    """Field order is generation order: every candidate is assessed before any is selected, and
    everything about the first four is written before the second (`alternates`, P10-J)."""

    LATER: ClassVar[tuple[str, ...]] = ("alternates",)

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"  # added by our code; the model never writes it
    candidate_assessments: list[CandidateAssessment]
    selected: list[str]
    panel_diversity: str
    panel_redundancy: str
    panel_tension: str
    near_misses: list[NearMiss]
    # P10-J: the Host's second four, as it wrote them; CastRecord.alternates holds the four to offer.
    alternates: Annotated[list[str], BeforeValidator(_as_texts)] = []


def _judged_schema(ratings: list[str]) -> dict:
    return {"type": "object",
            "properties": {"reason": {"type": "string"},
                           "rating": {"type": "string", "enum": ratings}},
            "required": ["reason", "rating"], "additionalProperties": False}


# Hand-written so it can be read. Here figure_id is a plain string; each call uses
# cast_text_format(roster ids), which makes every figure_id an enum of the roster (below).
CAST_TEXT_FORMAT = {
    "type": "json_schema",
    "name": "host_cast",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "candidate_assessments": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "figure_id": {"type": "string"},
                        "archetype_relevance": _judged_schema(list(Rating.__args__)),
                        "question_fit": _judged_schema(list(Rating.__args__)),
                        "corpus_suitability": _judged_schema(list(CorpusRating.__args__)),
                    },
                    "required": ["figure_id", "archetype_relevance", "question_fit",
                                 "corpus_suitability"],
                    "additionalProperties": False,
                },
            },
            "selected": {"type": "array", "items": {"type": "string"}},
            "panel_diversity": {"type": "string"},
            "panel_redundancy": {"type": "string"},
            "panel_tension": {"type": "string"},
            "near_misses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"figure_id": {"type": "string"}, "reason": {"type": "string"}},
                    "required": ["figure_id", "reason"],
                    "additionalProperties": False,
                },
            },
            "alternates": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["candidate_assessments", "selected", "panel_diversity", "panel_redundancy",
                     "panel_tension", "near_misses", "alternates"],
        "additionalProperties": False,
    },
}

# The schema and the classes must not drift apart, in membership and in order: checked at import.
_cast = CAST_TEXT_FORMAT["schema"]
assert list(_cast["properties"]) == [f for f in CastOutput.model_fields if f != "schema_version"]
assert _cast["required"] == list(_cast["properties"])
_cand = _cast["properties"]["candidate_assessments"]["items"]
assert list(_cand["properties"]) == _cand["required"] == list(CandidateAssessment.model_fields)
for _name, _cls in (("archetype_relevance", Judged), ("question_fit", Judged),
                    ("corpus_suitability", CorpusJudged)):
    _j = _cand["properties"][_name]
    assert list(_j["properties"]) == _j["required"] == list(_cls.model_fields) == ["reason", "rating"]
    assert _j["properties"]["rating"]["enum"] == list(_cls.model_fields["rating"].annotation.__args__)
_near = _cast["properties"]["near_misses"]["items"]
assert list(_near["properties"]) == _near["required"] == list(NearMiss.model_fields)


def cast_text_format(figure_ids: list[str], second_four: bool = True) -> dict:
    """CAST_TEXT_FORMAT with every figure id (assessed, selected, near miss, alternate) an enum of the
    roster's ids, so a strict-schema call cannot name a figure the roster lacks. Built per call
    from the roster, so it still needs no edit when the roster changes. Phase 9 step 4: a live
    cast selected "shakespeare" for william_shakespeare (20261208T110655Z-7666); code's id check
    stays as a second guard. Never repairs an id (H4). second_four False: the format as it was before
    P10-J, for the prompt that asks for one four (scripts.cast_replay)."""
    if not figure_ids or len(set(figure_ids)) != len(figure_ids):
        raise ValueError(f"cast_text_format needs distinct figure ids, got {figure_ids}")
    fmt = copy.deepcopy(CAST_TEXT_FORMAT)
    props = fmt["schema"]["properties"]
    ids = {"type": "string", "enum": list(figure_ids)}
    props["candidate_assessments"]["items"]["properties"]["figure_id"] = dict(ids)
    props["selected"]["items"] = dict(ids)
    props["near_misses"]["items"]["properties"]["figure_id"] = dict(ids)
    props["alternates"]["items"] = dict(ids)
    if not second_four:
        del props["alternates"]
        fmt["schema"]["required"].remove("alternates")
    return fmt


class CastRecord(_LaterFields):
    """Call 3's output plus what code derives from it. Trace and user only; never the Choir. Everything
    about how well the Host chose is about its first four, whichever four were asked (P10-J)."""

    LATER: ClassVar[tuple[str, ...]] = ("alternates", "alternates_fault")

    model_config = ConfigDict(frozen=True, extra="forbid")

    output: CastOutput
    would_reject: list[str]  # selected figures whose corpus suitability is weak
    gate_unassessable: list[str]  # selected figures whose corpus suitability is unassessable
    # If either list is non-empty: "host overrode the gate" when an unselected roster figure is
    # rated strong or adequate on corpus suitability, else "roster exhausted" (9S, R2). Else None.
    gate_not_applied: str | None
    near_miss_note: str | None  # set when the roster minus the cast is empty
    # a prediction, recorded (J6): fewer than CAST_SIZE - 1 roster figures rated
    # strong/adequate on corpus suitability; the run proceeds
    # (The default is for records stored before 9S, which pack_cite_probe case 12 and
    # intervention_probe case 10 re-validate from traces.)
    no_viable_panel: bool = False
    # P10-J: the second four to offer the asker, or empty; and which rule broke if the Host wrote one
    # that cannot be offered (host.cast.check_alternates). Neither is in a record from before.
    alternates: list[str] = []
    alternates_fault: str | None = None


class FactPackForChoir(BaseModel):
    """The frozen fact pack as the Choir receives it (7b.1): choir_view() and its hashes; from
    7b.2, the accepted claims' ids (research.factpack.fact_ids), which the view already shows."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    view_text: str
    view_sha256: str
    pack_sha256: str  # sha256 of the whole FactPack's JSON (trace only; the figures see view_text)
    fact_ids: list[str]  # 7b.2: derived by code from the FactPack, in pack order; never parsed


class AppendedFacts(BaseModel):
    """Facts added mid-run by the one token-ring intervention (7c; Decisions M8): the
    renumbered pack's choir_view() and its hashes, its fact ids, and the gap it answered."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    after_round: int  # the round after which the substrate changed; figures see it from the next
    view_text: str
    view_sha256: str
    fact_ids: list[str]  # renumbered: never an id the pre-panel pack used
    pack_sha256: str  # sha256 of the renumbered FactPack's JSON
    gap_id: str  # G{n+1}: after the pre-panel gaps


# The one template between question and pack (7b.1). It says nothing about how to use the facts.
PACK_TEMPLATE = "{question}\n\nFacts supplied with this question, from current sources:\n{view_text}"
PACK_BLOCK_SHA256 = hashlib.sha256(PACK_TEMPLATE.encode("utf-8")).hexdigest()
# 7c: the appended block, after the question message (with any pack) and a blank line.
APPENDED_TEMPLATE = "Facts added after round {after_round}, from current sources:\n{view_text}"
APPENDED_BLOCK_SHA256 = hashlib.sha256(APPENDED_TEMPLATE.encode("utf-8")).hexdigest()


def question_message(canonical_question: str, fact_pack: "FactPackForChoir | None",
                     appended: "AppendedFacts | None" = None) -> str:
    """The question as a model receives it: the canonical question alone, byte for byte, or with
    the pack block. The one composer for the score call and, through figure_message, for round 1
    and every ring round. With `appended` (7c: ring rounds after the intervention only; never round 1
    or the score call), that same text, a blank line, then the appended block."""
    if fact_pack is None:
        message = canonical_question
    else:
        message = PACK_TEMPLATE.format(question=canonical_question, view_text=fact_pack.view_text)
    if appended is None:
        return message
    return message + "\n\n" + APPENDED_TEMPLATE.format(after_round=appended.after_round,
                                                         view_text=appended.view_text)


# P10-J: a question put to the figures themselves is asked of "each thinker", and a figure read that as
# other people: nothing told it that it is one of them.
EACH_THINKER = re.compile(r"\b(?:each thinker|every thinker|each of the thinkers|the thinkers)\b", re.IGNORECASE)
THINKER_LINE = ('Here "each thinker" means you. Answer for yourself alone, from your own writings. Nobody else '
                "needs naming or answering for.")


def each_thinker(text: str | None) -> bool:
    """Whether it is asked of all of them: "the thinker" alone is one imagined person again."""
    return bool(text and EACH_THINKER.search(text))


def figure_message(canonical_question: str, fact_pack: "FactPackForChoir | None",
                   appended: "AppendedFacts | None" = None,
                   document: RunDocument | None = None) -> str:
    """question_message as a figure is sent it, in every round. Where the question asks it of each
    thinker, THINKER_LINE follows the question, after a blank line and before any facts; for any other
    question the two are the same bytes. A document comes last (V2.1), the same bytes in every request.
    Figures only: no other seat's message is composed here."""
    asked = (f"{canonical_question}\n\n{THINKER_LINE}" if each_thinker(canonical_question)
             else canonical_question)
    return with_document(question_message(asked, fact_pack, appended), document)


class ChoirInput(_LaterFields):
    """Everything a figure is given about the question. The only type Phase 5 hands a figure.

    It carries the canonical question and, from Phase 7 (7b.1), the frozen fact pack; from 7c, in
    token-ring, any facts appended by the one intervention; from V2.1, the document the question came
    with, if it came with one — nothing else.
    It must never carry (Decisions J4): the original wording, the clarification
    exchange, the user's own view, archetype labels, complexity scores or rationale, cast
    rationale, or near-miss candidates. Those stay in HostDecisionRecord and the trace.
    """

    LATER: ClassVar[tuple[str, ...]] = ("document",)  # a run without one is written as it always was

    model_config = ConfigDict(frozen=True, extra="forbid")

    # 2: fact_pack (7b.1). 3: fact_pack.fact_ids (7b.2). 4: appended_facts (7c). 5: only with a document (V2.1)
    schema_version: Literal["4", "5"] = "4"
    canonical_question: str
    fact_pack: FactPackForChoir | None = None  # None when no research ran
    appended_facts: AppendedFacts | None = None  # 7c: set from the round after an intervention
    document: RunDocument | None = None  # V2.1

    @model_validator(mode="after")
    def _version_says_document(self):
        if (self.schema_version == "5") != (self.document is not None):
            raise ValueError("schema 5 is a ChoirInput with a document, and only that")
        return self


class Clarification(BaseModel):
    """What the asker added in the run (5e): the clarify exchange and any correction. Trace, user
    and the Editor's read-only block only (K7); never the Choir (Decisions J4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    question: str | None  # call 1's clarifying question, if one was asked and answered
    answer: str | None  # the asker's answer to it
    correction: str | None  # the asker's correction at the boundary, if any


class ResearchSummary(BaseModel):
    """What the Researcher delivered, by hash and count (7b.1). The pack itself is in the trace."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pack_sha256: str
    choir_view_sha256: str
    gaps_passed: int
    gaps_by_status: dict[str, int]


class HostDecisionRecord(_LaterFields):
    """What the Host decided and on what input. Trace and user only; never reaches the Choir.

    2: classification and scoring (4b). 3: cast (4c). 4: clarification (5e). 5: the Researcher,
    the provisional scoring and the score change (7b.1). cast_asked (P10-J) is in every record since,
    and absent from those before.
    """

    LATER: ClassVar[tuple[str, ...]] = ("cast_asked",)

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["5"] = "5"
    original_question: str  # verbatim
    prompt_sha256: dict[str, str]  # {"triage": ...}, plus "score" and "cast" when they ran
    triage: TriageOutput
    research_needed: bool | None  # derived in code on proceed; None otherwise
    # None when research was not needed; "off": it was, and the run has a document (V2.1), which a search could
    # have carried outside
    researcher_status: Literal["ran", "failed", "off"] | None
    research: ResearchSummary | None  # when the Researcher ran
    classification: ClassificationOutput | None  # call 2 (the final one); None unless proceed
    scoring_provisional: Scoring | None  # before the Researcher; None when it did not run
    scoring: Scoring | None  # always the final scoring; None unless proceed (or research failed)
    score_change: ScoreChange | None  # provisional → final, when the Researcher ran
    cast: CastRecord | None  # call 3; None unless scored
    clarification: Clarification | None  # what the asker added in the run (5e); None if nothing
    cast_asked: Literal["first", "alternates"] | None = None  # P10-J: which four sit; None: no cast


def seated(record: HostDecisionRecord | dict[str, Any] | None) -> list[str]:
    """Who sits in this run, in seat order: the Host's first four, or its alternates where the asker
    chose them (P10-J). The one place that says so: whatever concerns who speaks reads it here, and
    whatever concerns how well the Host chose reads `selected`. From a record or a saved one's payload;
    empty where there is no cast."""
    data = record.model_dump() if isinstance(record, HostDecisionRecord) else record or {}
    cast = data.get("cast") or {}
    if data.get("cast_asked") == "alternates":
        return list(cast["alternates"])
    return list((cast.get("output") or {}).get("selected") or [])
