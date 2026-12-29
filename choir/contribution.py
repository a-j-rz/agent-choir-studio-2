"""A figure's structured contribution (Decisions D2, H4).

The model writes JSON against TEXT_FORMAT; we validate it into Contribution, which adds
schema_version itself (the model is never asked to echo a constant). Parsing never repairs
and never guesses: exactly one message item must validate, or the turn fails.

Schema 2 (Decisions J10, K9): `insufficiency` says what was looked for and not found. A status of
insufficient_corpus_basis without it fails parsing. From 10d a grounded turn may carry it: the
figure says what its texts do not settle. That is stored as written and flagged
(insufficiency_beside_grounded), never a failure. `status` alone decides; the field's presence
never stands for it.

Schema 3 (7b.2): `fact_citations`, after `citations`: each supplied fact the answer relies on, by
its id (F1, …), and what it supports. Required, may be empty. Which ids are real is recorded by
the citation check, never enforced here. A stored schema 2 record is read through
choir.ring_turn.load_stored_turn, never through the live parser, which stays strict.

With a document (V2.1) a turn has one more field, `points`: what the figure would say to the document's
author. DocumentContribution and DOCUMENT_TEXT_FORMAT are that turn; nothing else about a turn differs, and
a run without a document uses neither. What a point claims is checked by choir.points, never here.
"""

import copy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    passage_id: str
    supports: str  # what this passage supports in the contribution


class FactCitation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fact_id: str  # a supplied fact's id, as the pack shows it (F1, …)
    supports: str  # what this fact supports in the contribution


class Insufficiency(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    looked_for: str  # what the figure searched its writings for
    not_found: str  # what it did not find

    @field_validator("looked_for", "not_found")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be a non-empty string")
        return value


class Contribution(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = 3
    status: Literal["grounded", "insufficient_corpus_basis"]
    position: str
    reasoning: str
    citations: list[Citation]
    fact_citations: list[FactCitation]  # 7b.2: supplied facts relied on; may be empty
    extrapolation: list[str]  # reasoning beyond what the opened passages say; may be empty
    insufficiency: Insufficiency | None  # required when status is insufficient_corpus_basis

    @model_validator(mode="after")
    def _insufficient_says_why(self):
        if self.status == "insufficient_corpus_basis" and self.insufficiency is None:
            raise ValueError("insufficient_corpus_basis requires insufficiency")
        return self


class Point(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    place: str  # the id of the piece of the document it is about
    quote: str | None  # that piece's own words; None where something is missing from it
    point: str
    passages: list[str]  # the figure's ground for it, by id; empty where its writings give none


class DocumentContribution(Contribution):
    points: list[Point]


# Hand-written so it can be read. Strict mode: every field required, no extra properties.
TEXT_FORMAT = {
    "type": "json_schema",
    "name": "contribution",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["grounded", "insufficient_corpus_basis"]},
            "position": {"type": "string"},
            "reasoning": {"type": "string"},
            "citations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "passage_id": {"type": "string"},
                        "supports": {"type": "string"},
                    },
                    "required": ["passage_id", "supports"],
                    "additionalProperties": False,
                },
            },
            "fact_citations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "fact_id": {"type": "string"},
                        "supports": {"type": "string"},
                    },
                    "required": ["fact_id", "supports"],
                    "additionalProperties": False,
                },
            },
            "extrapolation": {"type": "array", "items": {"type": "string"}},
            "insufficiency": {
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {
                            "looked_for": {"type": "string"},
                            "not_found": {"type": "string"},
                        },
                        "required": ["looked_for", "not_found"],
                        "additionalProperties": False,
                    },
                    {"type": "null"},
                ],
            },
        },
        "required": ["status", "position", "reasoning", "citations", "fact_citations",
                     "extrapolation", "insufficiency"],
        "additionalProperties": False,
    },
}

# The schema and the classes must not drift apart: checked at import.
_schema = TEXT_FORMAT["schema"]
assert set(_schema["properties"]) == set(Contribution.model_fields) - {"schema_version"}
assert list(_schema["properties"]) == [f for f in Contribution.model_fields
                                       if f != "schema_version"]
assert set(_schema["required"]) == set(_schema["properties"])
_citation = _schema["properties"]["citations"]["items"]
assert set(_citation["properties"]) == set(_citation["required"]) == set(Citation.model_fields)
_fact_citation = _schema["properties"]["fact_citations"]["items"]
assert list(_fact_citation["properties"]) == _fact_citation["required"] == list(
    FactCitation.model_fields)
_insufficiency = _schema["properties"]["insufficiency"]["anyOf"][0]
assert set(_insufficiency["properties"]) == set(_insufficiency["required"]) == set(
    Insufficiency.model_fields)


def with_points(text_format: dict[str, Any]) -> dict[str, Any]:
    """A turn's format with `points` after `extrapolation`, five at most."""
    fmt = copy.deepcopy(text_format)
    schema, properties = fmt["schema"], {}
    for name, value in schema["properties"].items():
        properties[name] = value
        if name == "extrapolation":
            properties["points"] = {"type": "array", "maxItems": 5, "items": {
                "type": "object",
                "properties": {"place": {"type": "string"}, "quote": {"type": ["string", "null"]},
                               "point": {"type": "string"},
                               "passages": {"type": "array", "items": {"type": "string"}}},
                "required": ["place", "quote", "point", "passages"], "additionalProperties": False}}
    schema["properties"], schema["required"] = properties, list(properties)
    return fmt


DOCUMENT_TEXT_FORMAT = with_points(TEXT_FORMAT)
_points = DOCUMENT_TEXT_FORMAT["schema"]["properties"]["points"]["items"]
assert list(_points["properties"]) == _points["required"] == list(Point.model_fields)
assert set(DOCUMENT_TEXT_FORMAT["schema"]["required"]) == set(DocumentContribution.model_fields) - {"schema_version"}


class ContributionInvalid(Exception):
    def __init__(self, reason: str, errors: list[str | None]):
        super().__init__(reason)
        self.reason = reason
        self.errors = errors  # per message item: the validation error, or None if it validated


def parse_contribution(message_texts: list[str],
                       model: type[Contribution] = Contribution) -> tuple[Contribution, int]:
    """Exactly one item must validate. Returns (contribution, extra message items)."""
    valid, errors = [], []
    for text in message_texts:
        try:
            valid.append(model.model_validate_json(text))
            errors.append(None)
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        raise ContributionInvalid(
            f"{len(valid)} of {len(message_texts)} message item(s) validated; exactly 1 required",
            errors)
    return valid[0], len(message_texts) - 1
