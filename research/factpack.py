"""The fact pack (Phase 7a; Topology & Steering §8): its schemas, verify() and the Choir view.

    gap → query → result list → fetched page (hashed) → extract (verbatim) → claim (numbers) → pack

The model writes a ResearcherOutput. Code alone turns it into a FactPack with verify(): every
claim is checked against the pages this run fetched, and a claim that fails any check is moved to
`rejected` with the name of every check it failed. Nothing is repaired.

verify() runs in two passes. Pass 1 checks each claim on its own (page, extract, length, numbers,
and that every id it names exists in the output). Pass 2 resolves references against the claims
that passed: a contestation naming a rejected claim is dropped, a corroborated_by entry naming one
is removed, and each removal is recorded on the claim as references_dropped ("F4: rejected
(contestation)"); then contestation_number checks what remains against the extracts of this gap's
accepted claims. A claim pass 2 rejects can orphan another's reference, so pass 2 repeats until
nothing changes (at most once per claim). A pack whose structure is
wrong (gap ids, claim counts, duplicate ids) is invalid: verify() raises ResearchFailed.

The extract is checked against the page text exactly as it was returned to the model (cut at
RESEARCH_PAGE_TEXT_MAX_CHARS, marker included): the model can only quote what it saw.

choir_view() is the only text 7b will hand a figure: claim, tier and date. Never a URL, an extract,
a tier_reason, a rejected claim or the canonical question.

Known gaps (what code does not check):
  - Number words ("twelve", "a dozen", "half") are not numbers here: a claim that says "twelve"
    over an extract saying "12", or the reverse, passes or fails on words alone.
  - A claim that says more than its extract (wider scope, a stronger verb, a causal reading) is not
    caught. That is left for blind reading in stage 2.
"""

import re
import unicodedata
from typing import Literal, Mapping

from pydantic import BaseModel, ConfigDict

from core.config import (RESEARCH_EXTRACT_MAX_WORDS, RESEARCH_EXTRACT_MIN_WORDS,
                         RESEARCH_MAX_CLAIMS_PER_GAP)

SCHEMA_VERSION = "1"

GapStatus = Literal["found", "searched_not_found", "not_searched"]
CheckedStatus = Literal["found", "searched_not_found", "not_searched", "claims_rejected"]

CLAIM_CHECKS = ("url_not_fetched_ok", "extract_not_verbatim", "extract_length",
                "number_not_in_extract", "bad_reference", "contestation_number")
INVALID = ("gap_missing", "gap_unknown", "gap_duplicated", "too_many_claims",
           "claims_on_unfound", "found_without_claims", "duplicate_claim_id")

_FROZEN = ConfigDict(frozen=True, extra="forbid")


# ---- input ----------------------------------------------------------------------------------

class Gap(BaseModel):
    model_config = _FROZEN
    gap_id: str  # "G1", "G2", … assigned by code in triage order
    text: str  # the triage gap text, verbatim


class ResearchInput(BaseModel):
    model_config = _FROZEN
    schema_version: Literal["1"] = SCHEMA_VERSION
    canonical_question: str  # context only
    gaps: list[Gap]  # only the needs_research gaps, in triage order


# ---- the model's output (H4) ----------------------------------------------------------------

class Claim(BaseModel):
    model_config = _FROZEN
    id: str
    claim: str
    url: str
    extract: str
    source_type: Literal[1, 2, 3, 4, 5]
    tier_reason: str
    date: str | None
    corroborated_by: list[str]
    contestation: str | None


class GapResult(BaseModel):
    model_config = _FROZEN
    gap_id: str
    status: GapStatus
    # The cap and "claims only when found" are verify()'s checks, not the parser's, so that a
    # breach carries its own name (too_many_claims, claims_on_unfound) instead of a parse failure.
    claims: list[Claim]


class ResearcherOutput(BaseModel):
    model_config = _FROZEN
    schema_version: Literal["1"] = SCHEMA_VERSION  # added by our code; the model never writes it
    gaps: list[GapResult]


_CLAIM_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "claim": {"type": "string"},
        "url": {"type": "string"},
        "extract": {"type": "string"},
        "source_type": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "tier_reason": {"type": "string"},
        "date": {"type": ["string", "null"]},
        "corroborated_by": {"type": "array", "items": {"type": "string"}},
        "contestation": {"type": ["string", "null"]},
    },
    "required": ["id", "claim", "url", "extract", "source_type", "tier_reason", "date",
                 "corroborated_by", "contestation"],
    "additionalProperties": False,
}
_GAP_SCHEMA = {
    "type": "object",
    "properties": {
        "gap_id": {"type": "string"},
        "status": {"type": "string", "enum": ["found", "searched_not_found", "not_searched"]},
        "claims": {"type": "array", "items": _CLAIM_SCHEMA,
                   "maxItems": RESEARCH_MAX_CLAIMS_PER_GAP},
    },
    "required": ["gap_id", "status", "claims"],
    "additionalProperties": False,
}
TEXT_FORMAT = {
    "type": "json_schema",
    "name": "researcher_output",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"gaps": {"type": "array", "items": _GAP_SCHEMA}},
        "required": ["gaps"],
        "additionalProperties": False,
    },
}
assert set(_CLAIM_SCHEMA["properties"]) == set(Claim.model_fields)
assert set(_GAP_SCHEMA["properties"]) == set(GapResult.model_fields)
assert set(TEXT_FORMAT["schema"]["properties"]) == set(ResearcherOutput.model_fields) - {"schema_version"}


# ---- what code produces ---------------------------------------------------------------------

class RejectedClaim(BaseModel):
    model_config = _FROZEN
    claim: Claim
    reasons: list[str]  # names from CLAIM_CHECKS, in that order


class AcceptedClaim(Claim):
    """A claim that passed, as code leaves it after pass 2: references to rejected claims gone."""
    references_dropped: list[str] = []  # e.g. "F4: rejected (contestation)"


class CheckedGap(BaseModel):
    model_config = _FROZEN
    gap_id: str
    text: str
    status: CheckedStatus
    accepted: list[AcceptedClaim]
    rejected: list[RejectedClaim]


class FactPack(BaseModel):
    model_config = _FROZEN
    schema_version: Literal["1"] = SCHEMA_VERSION
    input: ResearchInput
    gaps: list[CheckedGap]


class ResearchFailed(Exception):
    """The Researcher's output is invalid, or could not be parsed. Never repaired."""

    def __init__(self, reasons: list[str], detail: object = None):
        super().__init__(f"research invalid: {', '.join(reasons)}")
        self.reasons = reasons
        self.detail = detail


# ---- helpers (pure, deterministic) ----------------------------------------------------------

_TO_ASCII = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-",
    "−": "-",
})
_SPACE = re.compile(r"\s+")
# A digit run with optional thousands separators (1,200), an optional decimal part (3.5) and an
# optional trailing %. Thousands groups are tried first, so "1,200" is one number, not "1" and "200".
# A digit run straight after a letter is not a number: the 1 in the claim id "F1" is a name.
_NUMBER = re.compile(r"(?<![^\W\d_])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|\d+(?:\.\d+)?%?)")
_CLAIM_ID = re.compile(r"\bF\d+\b")


def normalise(text: str) -> str:
    """NFKC; curly quotes and dashes to ASCII; every whitespace run to one space; trimmed."""
    text = unicodedata.normalize("NFKC", text).translate(_TO_ASCII)
    return _SPACE.sub(" ", text).strip()


def numbers(text: str) -> list[str]:
    """The numbers in a text, thousands separators removed: "1,200" → "1200"; "12%" stays "12%"."""
    return [m.replace(",", "") for m in _NUMBER.findall(normalise(text))]


def word_count(text: str) -> int:
    return len(normalise(text).split())


# ---- verify ---------------------------------------------------------------------------------

def _invalid(output: ResearcherOutput, research_input: ResearchInput) -> list[str]:
    """The structural checks, in INVALID's order. Any one makes the whole output invalid."""
    wanted = [g.gap_id for g in research_input.gaps]
    got = [g.gap_id for g in output.gaps]
    reasons = []
    if any(g not in got for g in wanted):
        reasons.append("gap_missing")
    if any(g not in wanted for g in got):
        reasons.append("gap_unknown")
    if len(set(got)) != len(got):
        reasons.append("gap_duplicated")
    if any(len(g.claims) > RESEARCH_MAX_CLAIMS_PER_GAP for g in output.gaps):
        reasons.append("too_many_claims")
    if any(g.claims and g.status != "found" for g in output.gaps):
        reasons.append("claims_on_unfound")
    if any(g.status == "found" and not g.claims for g in output.gaps):
        reasons.append("found_without_claims")
    ids = [c.id for g in output.gaps for c in g.claims]
    if len(set(ids)) != len(ids):
        reasons.append("duplicate_claim_id")
    return reasons


def check_claim(claim: Claim, pack_ids: set[str], fetched_ok: Mapping[str, str]) -> list[str]:
    """Pass 1: every check this claim fails on its own, by name, in CLAIM_CHECKS order."""
    reasons = []
    page = fetched_ok.get(claim.url)
    if page is None:
        reasons.append("url_not_fetched_ok")
    if page is not None and normalise(claim.extract) not in normalise(page):  # no page: no text
        reasons.append("extract_not_verbatim")
    if not RESEARCH_EXTRACT_MIN_WORDS <= word_count(claim.extract) <= RESEARCH_EXTRACT_MAX_WORDS:
        reasons.append("extract_length")
    in_extract = set(numbers(claim.extract))
    if any(n not in in_extract for n in numbers(claim.claim)):
        reasons.append("number_not_in_extract")
    named = list(claim.corroborated_by) + _CLAIM_ID.findall(claim.contestation or "")
    if any(ref not in pack_ids for ref in named):
        reasons.append("bad_reference")
    return reasons


def resolve(claim: Claim, accepted_ids: set[str]) -> AcceptedClaim:
    """Pass 2: the claim with every reference to a rejected claim taken out, and each recorded."""
    dropped = [f"{ref}: rejected (corroborated_by)" for ref in claim.corroborated_by
               if ref not in accepted_ids]
    corroborated = [ref for ref in claim.corroborated_by if ref in accepted_ids]
    contestation = claim.contestation
    named_rejected = [ref for ref in _CLAIM_ID.findall(contestation or "")
                      if ref not in accepted_ids]
    if named_rejected:
        dropped += [f"{ref}: rejected (contestation)" for ref in named_rejected]
        contestation = None
    return AcceptedClaim(**{**claim.model_dump(), "corroborated_by": corroborated,
                            "contestation": contestation, "references_dropped": dropped})


def verify(output: ResearcherOutput, research_input: ResearchInput,
           fetched_ok: Mapping[str, str]) -> FactPack:
    """The FactPack, built by code from the model's output. Raises ResearchFailed if invalid.

    fetched_ok: url → page text as returned to the model, for every fetch with status ok.
    """
    reasons = _invalid(output, research_input)
    if reasons:
        raise ResearchFailed(reasons)
    pack_ids = {c.id for g in output.gaps for c in g.claims}
    failed = {c.id: check_claim(c, pack_ids, fetched_ok) for g in output.gaps for c in g.claims}
    while True:  # pass 2, to a fixed point: each round rejects at least one more claim, or stops
        accepted_ids = {cid for cid, why in failed.items() if not why}
        resolved = {}
        changed = False
        for gap in output.gaps:
            extracts = {n for c in gap.claims if c.id in accepted_ids for n in numbers(c.extract)}
            for claim in gap.claims:
                if claim.id not in accepted_ids:
                    continue
                kept = resolve(claim, accepted_ids)
                if kept.contestation and any(n not in extracts
                                             for n in numbers(kept.contestation)):
                    failed[claim.id].append("contestation_number")
                    changed = True
                resolved[claim.id] = kept
        if not changed:
            break
    by_id = {g.gap_id: g for g in output.gaps}
    checked = []
    for gap in research_input.gaps:
        result = by_id[gap.gap_id]
        accepted = [resolved[c.id] for c in result.claims if not failed[c.id]]
        rejected = [RejectedClaim(claim=c, reasons=failed[c.id]) for c in result.claims
                    if failed[c.id]]
        status = result.status
        if status == "found" and not accepted:
            status = "claims_rejected"
        checked.append(CheckedGap(gap_id=gap.gap_id, text=gap.text, status=status,
                                  accepted=accepted, rejected=rejected))
    return FactPack(input=research_input, gaps=checked)


# ---- the Choir view -------------------------------------------------------------------------

NO_CLAIM = {"searched_not_found": "Searched, not found",
            "not_searched": "Not searched",
            "claims_rejected": "Claims did not pass checks"}


def choir_view(pack: FactPack) -> str:
    """What a figure would see: one line per accepted claim, one per gap with none. Nothing else."""
    lines = []
    for gap in pack.gaps:
        for c in gap.accepted:
            lines.append(f"{c.id} [tier {c.source_type}, {c.date or 'undated'}] {c.claim}")
            if c.contestation:
                lines.append(f"  Disputed: {c.contestation}")
        if not gap.accepted:
            lines.append(f"{gap.gap_id} {NO_CLAIM[gap.status]}: {gap.text}")
    return "\n".join(lines)
