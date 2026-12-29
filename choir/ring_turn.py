"""A figure's token-ring turn, round 2 on (Decisions L2).

Round 1 is a `Contribution`, as in hub-and-spoke, so the blind baseline compares field for field
with hub-and-spoke. Later rounds use `RingTurn`: the Contribution's fields plus what the figure
*declares*: its answer, its change of mind and why, withdrawals, stances, at most one question,
challenges and moves on challenges. Schema 3 (6c) took Contribution schema 2's fields; schema 4
(7b.2) takes schema 3's, so it gains `fact_citations` after `citations`. Nothing here needs run
context: these are the declarations alone, checked for internal consistency. What code makes of
them (ids, limits, anchors, states) is registered in choir.ring; what code already knows (seat,
round, Oracle use) is never asked.

Parsing never repairs and never guesses (H4): exactly one message item must validate, or the
turn fails. `answer` comes first in TEXT_FORMAT, so "answer first" is structural.

Stored records (7b.2): load_stored_turn is the one way a recorded turn is read back. A Contribution
schema 2 or RingTurn schema 3 record predates fact citations, so it had none: it is read with
`fact_citations` empty. That is what the record means, not a repair. Any other record is
validated as it stands. The live parsers never call it.

Parsing checks structure only (6c.1; Decisions L9): the schema, and that a status of
insufficient_corpus_basis says what was missing. The converse, a grounded turn that fills
insufficiency too, is a declaration rule from 10d. The declaration rules (declaration_breaches,
question_breach) are applied by the registry, never here: a breach is a notice, and the turn still
counts. Declarations have two axes: position (MOVEMENT, or no_material_change) and contribution
(CONTRIBUTION), which may stand beside no_material_change.

With a document (V2.1): DocumentRingTurn and DOCUMENT_TEXT_FORMAT, as choir.contribution has them.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from choir.contribution import (TEXT_FORMAT as CONTRIBUTION_FORMAT, Citation, Contribution,
                                DocumentContribution, FactCitation, Insufficiency, Point, with_points)

DECLARATIONS = ("changed_position", "refined_position", "new_argument", "new_evidence",
                "direct_challenge_remains", "no_material_change", "insufficient_corpus_basis")
MOVEMENT = ("changed_position", "refined_position")  # position movement only (L9)
CONTRIBUTION = ("new_argument", "new_evidence")  # new material: may stand beside no_material_change
CHANGE_REASON_KINDS = ("new_corpus_evidence", "another_figures_argument", "oracle_clarification",
                       "unsupported_prior_claim", "missed_distinction")

Declaration = Literal["changed_position", "refined_position", "new_argument", "new_evidence",
                      "direct_challenge_remains", "no_material_change",
                      "insufficient_corpus_basis"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Answer(_Frozen):
    question_id: str  # the registered id of the question answered, e.g. "q2.1"
    text: str


class ChangeReason(_Frozen):
    kind: Literal["new_corpus_evidence", "another_figures_argument", "oracle_clarification",
                  "unsupported_prior_claim", "missed_distinction"]
    ref: str | None  # a passage id, a figure id, or "oracle:N"
    detail: str


class Withdrawal(_Frozen):
    quote: str  # the figure's own earlier words, verbatim


class Stance(_Frozen):
    to: str
    relation: Literal["agrees", "disagrees", "builds_on"]
    quote: str


class Question(_Frozen):
    to: str
    text: str
    quote: str
    from_challenge: str | None  # the asker's own open challenge this escalates, or null


class Challenge(_Frozen):
    to: str
    claim: str
    quote: str


class ChallengeMove(_Frozen):
    challenge_id: str
    move: Literal["respond", "close"]


class RingTurn(_Frozen):
    schema_version: Literal[4] = 4
    answer: Answer | None
    status: Literal["grounded", "insufficient_corpus_basis"]
    position: str
    reasoning: str
    citations: list[Citation]
    fact_citations: list[FactCitation]  # 7b.2
    extrapolation: list[str]
    insufficiency: Insufficiency | None
    declarations: list[Declaration]
    change_reasons: list[ChangeReason]
    withdrawals: list[Withdrawal]
    stances: list[Stance]
    question: Question | None
    challenges: list[Challenge]
    challenge_moves: list[ChallengeMove]

    @model_validator(mode="after")
    def _consistent(self):
        # As Contribution: the only rule parsing enforces beyond the schema (L9).
        if self.status == "insufficient_corpus_basis" and self.insufficiency is None:
            raise ValueError("insufficient_corpus_basis requires insufficiency")
        return self


class DocumentRingTurn(RingTurn):
    points: list[Point]


def declaration_breaches(turn: RingTurn) -> list[str]:
    """Each declaration rule the turn breaks, in words (L2, L9). Applied by the registry as
    notices, never by the parser; never raises, never repairs."""
    declared = set(turn.declarations)
    shown = f"declarations {list(turn.declarations)}"
    breaches = []
    if not turn.declarations:
        breaches.append("declarations must name at least one")
    if len(declared) != len(turn.declarations):
        breaches.append(f"declarations must be unique: {shown}")
    if "no_material_change" in declared:
        excluded = sorted(declared & set(MOVEMENT)) + (["withdrawals"] if turn.withdrawals else [])
        if excluded:
            breaches.append(f"no_material_change excludes {excluded}: {shown}")
    if ("insufficient_corpus_basis" in declared) != (turn.status == "insufficient_corpus_basis"):
        breaches.append(f"insufficient_corpus_basis is declared exactly when it is the status "
                        f"(status {turn.status}): {shown}")
    if turn.insufficiency is not None and turn.status != "insufficient_corpus_basis":
        breaches.append("insufficiency is given only when the status is "
                        f"insufficient_corpus_basis (status {turn.status})")
    needs_reason = bool(declared & set(MOVEMENT)) or bool(turn.withdrawals)
    if needs_reason != bool(turn.change_reasons):
        breaches.append(f"change_reasons are given exactly when a position changed or was "
                        f"refined, or something was withdrawn ({len(turn.change_reasons)} given, "
                        f"{len(turn.withdrawals)} withdrawal(s)): {shown}")
    return breaches


def question_breach(turn: RingTurn) -> str | None:
    """The question's one rule beyond the schema: exactly one "?" (K6)."""
    if turn.question is not None and turn.question.text.count("?") != 1:
        return f"question.text must contain exactly one '?', found {turn.question.text.count('?')}"
    return None


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


_STR = {"type": "string"}
_NULLABLE_STR = {"type": ["string", "null"]}
_contribution = CONTRIBUTION_FORMAT["schema"]["properties"]

# Hand-written so it can be read. Strict mode: every field required, no extra properties.
# Schema 2's fields are taken from Contribution's TEXT_FORMAT, so they cannot drift apart.
TEXT_FORMAT = {
    "type": "json_schema",
    "name": "ring_turn",
    "strict": True,
    "schema": _object({
        "answer": _nullable(_object({"question_id": _STR, "text": _STR})),
        "status": _contribution["status"],
        "position": _contribution["position"],
        "reasoning": _contribution["reasoning"],
        "citations": _contribution["citations"],
        "fact_citations": _contribution["fact_citations"],
        "extrapolation": _contribution["extrapolation"],
        "insufficiency": _contribution["insufficiency"],
        "declarations": {"type": "array", "items": {"type": "string", "enum": list(DECLARATIONS)}},
        "change_reasons": {"type": "array", "items": _object({
            "kind": {"type": "string", "enum": list(CHANGE_REASON_KINDS)},
            "ref": _NULLABLE_STR,
            "detail": _STR})},
        "withdrawals": {"type": "array", "items": _object({"quote": _STR})},
        "stances": {"type": "array", "items": _object({
            "to": _STR,
            "relation": {"type": "string", "enum": ["agrees", "disagrees", "builds_on"]},
            "quote": _STR})},
        "question": _nullable(_object({
            "to": _STR, "text": _STR, "quote": _STR, "from_challenge": _NULLABLE_STR})),
        "challenges": {"type": "array", "items": _object({
            "to": _STR, "claim": _STR, "quote": _STR})},
        "challenge_moves": {"type": "array", "items": _object({
            "challenge_id": _STR,
            "move": {"type": "string", "enum": ["respond", "close"]}})},
    }),
}

# The schema and the classes must not drift apart: checked at import.
_schema = TEXT_FORMAT["schema"]
_props = _schema["properties"]
assert list(_props) == [f for f in RingTurn.model_fields if f != "schema_version"]
assert list(_props)[0] == "answer"
assert set(_schema["required"]) == set(_props)
for _name, _cls, _part in (("answer", Answer, _props["answer"]["anyOf"][0]),
                           ("question", Question, _props["question"]["anyOf"][0]),
                           ("change_reasons", ChangeReason, _props["change_reasons"]["items"]),
                           ("withdrawals", Withdrawal, _props["withdrawals"]["items"]),
                           ("stances", Stance, _props["stances"]["items"]),
                           ("challenges", Challenge, _props["challenges"]["items"]),
                           ("challenge_moves", ChallengeMove, _props["challenge_moves"]["items"]),
                           ("fact_citations", FactCitation, _props["fact_citations"]["items"])):
    assert list(_part["properties"]) == list(_part["required"]) == list(_cls.model_fields), _name
assert tuple(_props["declarations"]["items"]["enum"]) == Declaration.__args__
assert tuple(_props["change_reasons"]["items"]["properties"]["kind"]["enum"]) == (
    ChangeReason.model_fields["kind"].annotation.__args__)

DOCUMENT_TEXT_FORMAT = with_points(TEXT_FORMAT)
assert set(DOCUMENT_TEXT_FORMAT["schema"]["required"]) == set(DocumentRingTurn.model_fields) - {"schema_version"}


class RingTurnInvalid(Exception):
    def __init__(self, reason: str, errors: list[str | None]):
        super().__init__(reason)
        self.reason = reason
        self.errors = errors  # per message item: the validation error, or None if it validated


def parse_ring_turn(message_texts: list[str], model: type[RingTurn] = RingTurn) -> tuple[RingTurn, int]:
    """Exactly one item must validate. Returns (ring turn, extra message items)."""
    valid, errors = [], []
    for text in message_texts:
        try:
            valid.append(model.model_validate_json(text))
            errors.append(None)
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        raise RingTurnInvalid(
            f"{len(valid)} of {len(message_texts)} message item(s) validated; exactly 1 required",
            errors)
    return valid[0], len(message_texts) - 1


# The schema version each kind of stored record had before fact citations (7b.2).
_BEFORE_FACT_CITATIONS = {"contribution": 2, "ring_turn": 3}


def load_stored_turn(kind: Literal["contribution", "ring_turn"],
                     record: dict) -> Contribution | RingTurn:
    """A recorded turn, read back from a trace (events, baseline.json, ring.json): the only
    reader of stored turns. A record from before 7b.2 (Contribution schema 2, RingTurn schema 3)
    had no fact citations, so it is read with fact_citations empty; one that carries the field
    anyway is refused. Every other record is validated as it stands. Never on a model's output:
    parse_contribution and parse_ring_turn stay strict. One with `points` is from a run with a document."""
    models = (DocumentContribution, DocumentRingTurn) if "points" in record else (Contribution, RingTurn)
    model = models[kind == "ring_turn"]
    if record.get("schema_version") == _BEFORE_FACT_CITATIONS[kind]:
        if "fact_citations" in record:
            raise ValueError(f"a stored {kind} at schema {record['schema_version']} cannot carry "
                             "fact_citations")
        record = {**record, "schema_version": model.model_fields["schema_version"].default,
                  "fact_citations": []}
    return model.model_validate(record)
