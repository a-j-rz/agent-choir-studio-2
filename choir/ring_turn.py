"""A figure's token-ring turn, rounds 2–4 (Decisions L2; Topology & Steering §10, §11).

Round 1 stays `Contribution` schema 2, unchanged, so the blind baseline compares field for field
with hub-and-spoke. Rounds 2–4 use `RingTurn`, schema 3: schema 2's fields plus what the figure
*declares*: its answer, its change of mind and why, withdrawals, stances, at most one question,
challenges and moves on challenges. Nothing here needs run context: these are the declarations
alone, checked for internal consistency. What code makes of them (ids, limits, anchors, states)
is registered in choir.ring; what code already knows (seat, round, Oracle use) is never asked.

Parsing never repairs and never guesses (H4): exactly one message item must validate, or the
turn fails. `answer` comes first in TEXT_FORMAT, so "answer first" is structural.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from choir.contribution import TEXT_FORMAT as CONTRIBUTION_FORMAT, Citation, Insufficiency

DECLARATIONS = ("changed_position", "refined_position", "new_argument", "new_evidence",
                "direct_challenge_remains", "no_material_change", "insufficient_corpus_basis")
MOVEMENT = ("changed_position", "refined_position", "new_argument", "new_evidence")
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
    schema_version: Literal[3] = 3
    answer: Answer | None
    status: Literal["grounded", "insufficient_corpus_basis"]
    position: str
    reasoning: str
    citations: list[Citation]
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
        declared = set(self.declarations)
        insufficient = self.status == "insufficient_corpus_basis"
        # As Contribution schema 2.
        if insufficient and self.insufficiency is None:
            raise ValueError("insufficient_corpus_basis requires insufficiency")
        if not insufficient and self.insufficiency is not None:
            raise ValueError(f"insufficiency must be null when status is {self.status}")
        if not self.declarations:
            raise ValueError("declarations must name at least one")
        if len(declared) != len(self.declarations):
            raise ValueError("declarations must be unique")
        # Parse-level rules (L2).
        if "no_material_change" in declared:
            moved = sorted(declared & set(MOVEMENT))
            if moved or self.withdrawals:
                raise ValueError("no_material_change excludes movement and withdrawals: "
                                 f"{moved + (['withdrawals'] if self.withdrawals else [])}")
        if ("insufficient_corpus_basis" in declared) != insufficient:
            raise ValueError("insufficient_corpus_basis is declared exactly when it is the status")
        needs_reason = bool(declared & {"changed_position", "refined_position"}) or bool(
            self.withdrawals)
        if needs_reason != bool(self.change_reasons):
            raise ValueError("change_reasons are given exactly when a position changed or was "
                             "refined, or something was withdrawn")
        if self.question is not None and self.question.text.count("?") != 1:
            raise ValueError(f"question.text must contain exactly one '?', "
                             f"found {self.question.text.count('?')}")
        return self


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
                           ("challenge_moves", ChallengeMove, _props["challenge_moves"]["items"])):
    assert list(_part["properties"]) == list(_part["required"]) == list(_cls.model_fields), _name
assert tuple(_props["declarations"]["items"]["enum"]) == Declaration.__args__
assert tuple(_props["change_reasons"]["items"]["properties"]["kind"]["enum"]) == (
    ChangeReason.model_fields["kind"].annotation.__args__)


class RingTurnInvalid(Exception):
    def __init__(self, reason: str, errors: list[str | None]):
        super().__init__(reason)
        self.reason = reason
        self.errors = errors  # per message item: the validation error, or None if it validated


def parse_ring_turn(message_texts: list[str]) -> tuple[RingTurn, int]:
    """Exactly one item must validate. Returns (ring turn, extra message items)."""
    valid, errors = [], []
    for text in message_texts:
        try:
            valid.append(RingTurn.model_validate_json(text))
            errors.append(None)
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        raise RingTurnInvalid(
            f"{len(valid)} of {len(message_texts)} message item(s) validated; exactly 1 required",
            errors)
    return valid[0], len(message_texts) - 1
