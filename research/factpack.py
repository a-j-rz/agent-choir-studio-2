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
nothing changes (at most once per claim).

Before both, settle() (P10-J) deals with faults in the form: a gap left out, added or given twice, claims
under a gap that is not `found`, a claim id used twice, too many claims. Each is settled by one rule and
always towards giving the figures less: a claim it touches is rejected, with a name from FORM_FAULTS, and
never moved, relabelled or counted as support for another. What was settled is returned as `faults`.

The extract is checked against the page text exactly as it was returned to the model (cut at
RESEARCH_PAGE_TEXT_MAX_CHARS, marker included): the model can only quote what it saw. Both sides
are normalised (7a.5: C0 control characters other than tab and newline become spaces; the soft
hyphen U+00AD is removed). If the extract is not found, it gets a second chance against two
copies of the page where a word split at a line break ("ver-\nsus", or "ver- sus") is joined:
first with the hyphen dropped ("versus": matched_on "dehyphenated"), then with it kept
("socio-\neconomic" → "socio-economic": matched_on "rejoined_hyphen"). The joins are made on the
page text only; the extract is never changed. Last (7b.1 stage 3), a whitespace-insensitive
chance: with every whitespace character removed from both sides (the page as it is and in both
joins), so a PDF whose extracted text runs words together ("studied.However,pornographyconsumption")
or splits a token ("- .10") still matches; letters, digits and punctuation must match exactly
(matched_on "whitespace_insensitive"). matched_on is "exact" otherwise. Because the exact
match is tried first, a hyphen the page really has can never make a correct extract fail.

Dates (7a.5): the model's `date` string is kept as written; code adds date_iso (YYYY, YYYY-MM or
YYYY-MM-DD) and date_precision (year, month, day) where it parses (parse_date), else both null.

choir_view() is the only text 7b will hand a figure: claim, tier and date. Never a URL, an extract,
a tier_reason, a rejected claim or the canonical question.

Known gaps (what code does not check):
  - Number words ("twelve", "a dozen", "half") are not numbers here: a claim that says "twelve"
    over an extract saying "12", or the reverse, passes or fails on words alone.
  - A claim that says more than its extract (wider scope, a stronger verb, a causal reading) is not
    caught. That is left for blind reading in stage 2.
"""

import calendar
from collections import Counter
import datetime
import re
import unicodedata
from typing import Any, Literal, Mapping, NamedTuple

from pydantic import BaseModel, ConfigDict

from core.config import (RESEARCH_EXTRACT_MAX_WORDS, RESEARCH_EXTRACT_MIN_WORDS,
                         RESEARCH_MAX_CLAIMS_PER_GAP)

SCHEMA_VERSION = "1"

GapStatus = Literal["found", "searched_not_found", "not_searched"]
CheckedStatus = Literal["found", "searched_not_found", "not_searched", "claims_rejected"]

CLAIM_CHECKS = ("url_not_fetched_ok", "extract_not_verbatim", "extract_length",
                "number_not_in_extract", "bad_reference", "contestation_number")
# Why settle() rejects a claim, whatever it says.
FORM_FAULTS = ("claim_on_unfound_gap", "duplicated", "over_the_limit")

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
    # The cap and "claims only when found" are settle()'s, not the parser's: a breach rejects the
    # claims concerned under its own name, instead of losing the whole output.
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
    reasons: list[str]  # names from CLAIM_CHECKS, in that order; or from FORM_FAULTS alone


class AcceptedClaim(Claim):
    """A claim that passed, as code leaves it after pass 2: references to rejected claims gone.
    Every added field is code's, never the model's."""
    references_dropped: list[str] = []  # e.g. "F4: rejected (contestation)"
    matched_on: Literal["exact", "dehyphenated", "rejoined_hyphen",
                        "whitespace_insensitive"] = "exact"
    date_iso: str | None = None
    date_precision: Literal["year", "month", "day"] | None = None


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
    """The Researcher gave no output that can be read (or its call stopped short). Never repaired."""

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
    # 7a.5: C0 controls other than tab and newline become spaces; the soft hyphen is removed
    **{chr(i): " " for i in range(0x20) if chr(i) not in "\t\n"}, "\u00ad": "",
})
_SPACE = re.compile(r"\s+")
# A digit run with optional thousands separators (1,200), an optional decimal part (3.5) and an
# optional trailing %. Thousands groups are tried first, so "1,200" is one number, not "1" and "200".
# A digit run straight after a letter is not a number: the 1 in the claim id "F1" is a name.
_NUMBER = re.compile(r"(?<![^\W\d_])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|\d+(?:\.\d+)?%?)")
_CLAIM_ID = re.compile(r"\bF\d+\b")


def normalise(text: str) -> str:
    """NFKC; curly quotes and dashes to ASCII; C0 controls (but tab and newline) to spaces; the
    soft hyphen removed; every whitespace run to one space; trimmed."""
    text = unicodedata.normalize("NFKC", text).translate(_TO_ASCII)
    return _SPACE.sub(" ", text).strip()


def numbers(text: str) -> list[str]:
    """The numbers in a text, thousands separators removed: "1,200" → "1200"; "12%" stays "12%"."""
    return [m.replace(",", "") for m in _NUMBER.findall(normalise(text))]


# A letter, a hyphen, then a line break (with any spaces around it) or exactly one space, then a
# lower-case letter: a word split at a line break. Lookarounds, so "a- b- c" joins both.
_LINE_BREAK_HYPHEN = re.compile(r"(?<=[^\W\d_])[-\u2010\u2011](?:[^\S\n]*\n\s*| )(?=([^\W\d_]))")


def dehyphenate(text: str, keep_hyphen: bool = False) -> str:
    """The page text with words split at a line break joined: "ver- sus" → "versus", or with
    keep_hyphen, "socio- economic" → "socio-economic"."""
    def join(m):
        if not m.group(1).islower():
            return m.group(0)
        return m.group(0)[0] if keep_hyphen else ""
    return _LINE_BREAK_HYPHEN.sub(join, text)


_WHITESPACE = re.compile(r"\s+")


def match_extract(extract: str, page: str
                  ) -> Literal["exact", "dehyphenated", "rejoined_hyphen",
                               "whitespace_insensitive"] | None:
    """Exact first; then the two joins of the page; then, last, whitespace ignored on both sides
    (the only change ever made to the extract's side, and whitespace only)."""
    wanted = normalise(extract)
    if wanted in normalise(page):
        return "exact"
    if wanted in normalise(dehyphenate(page)):
        return "dehyphenated"
    if wanted in normalise(dehyphenate(page, keep_hyphen=True)):
        return "rejoined_hyphen"
    squeezed = _WHITESPACE.sub("", wanted)
    for variant in (page, dehyphenate(page), dehyphenate(page, keep_hyphen=True)):
        if squeezed in _WHITESPACE.sub("", normalise(variant)):
            return "whitespace_insensitive"
    return None


_MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
_MONTHS |= {name.lower(): i for i, name in enumerate(calendar.month_abbr) if name}
_MONTHS["sept"] = 9
_DATE_FORMS = (  # (pattern, the groups' meaning)
    (re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[T ][\d:.]+(?:Z|[+-]\d{2}:?\d{2})?)?"), "ymd"),
    (re.compile(r"(\d{4})-(\d{2})"), "ym"),
    (re.compile(r"(\d{4})"), "y"),
    (re.compile(r"([A-Za-z]+)\.? (\d{1,2}),? (\d{4})"), "Mdy"),
    (re.compile(r"(\d{1,2}) ([A-Za-z]+)\.?,? (\d{4})"), "dMy"),
    (re.compile(r"([A-Za-z]+)\.?,? (\d{4})"), "My"),
)


def parse_date(raw: str | None) -> tuple[str | None, str | None]:
    """(date_iso, date_precision) from the source's date string, or (None, None)."""
    text = " ".join((raw or "").split())
    for pattern, form in _DATE_FORMS:
        m = pattern.fullmatch(text)
        if not m:
            continue
        parts = dict(zip(form, m.groups()))
        if "M" in parts:
            if parts["M"].lower() not in _MONTHS:
                return None, None
            parts["m"] = str(_MONTHS[parts["M"].lower()])
        year, month, day = int(parts["y"]), int(parts.get("m", 1)), int(parts.get("d", 1))
        try:
            datetime.date(year, month, day)
        except ValueError:
            return None, None
        if "d" in parts:
            return f"{year:04d}-{month:02d}-{day:02d}", "day"
        if "m" in parts:
            return f"{year:04d}-{month:02d}", "month"
        return f"{year:04d}", "year"
    return None, None


def word_count(text: str) -> int:
    return len(normalise(text).split())


# ---- verify ---------------------------------------------------------------------------------

class Settled(NamedTuple):
    """The output with its form settled: every gap asked for, once, in the input's order."""
    gaps: list[tuple[GapResult, list[list[str]]]]  # (the gap, per claim its FORM_FAULTS reasons)
    faults: list[dict[str, Any]]  # what was settled, for the research_faults event


def settle(output: ResearcherOutput, research_input: ResearchInput) -> Settled:
    """Faults in the form, settled by code and always towards giving less (see the module's note)."""
    faults: list[dict[str, Any]] = []

    def fault(kind: str, gap_id: str, claims=()) -> None:
        faults.append({"fault": kind, "gap_id": gap_id, "claim_ids": [c.id for c in claims]})

    wanted = [g.gap_id for g in research_input.gaps]
    uses = Counter(c.id for g in output.gaps for c in g.claims)
    for g in output.gaps:
        if g.gap_id not in wanted:
            fault("gap_not_asked_for", g.gap_id, g.claims)
    settled = []
    for gap_id in wanted:
        given = [g for g in output.gaps if g.gap_id == gap_id]
        if not given:
            fault("gap_left_out", gap_id)
            settled.append((GapResult(gap_id=gap_id, status="not_searched", claims=[]), []))
            continue
        claims = [c for g in given for c in g.claims]
        twice = len(given) > 1
        if twice:
            fault("gap_given_twice", gap_id, claims)
        reasons: list[list[str]] = []
        for g in given:
            if g.claims and g.status != "found":
                fault("claims_on_unfound_gap", gap_id, g.claims)
            if len(g.claims) > RESEARCH_MAX_CLAIMS_PER_GAP:
                fault("over_the_limit", gap_id, g.claims[RESEARCH_MAX_CLAIMS_PER_GAP:])
            for n, c in enumerate(g.claims):
                reasons.append([name for name, at_fault in zip(FORM_FAULTS, (
                    g.status != "found", twice or uses[c.id] > 1,
                    n >= RESEARCH_MAX_CLAIMS_PER_GAP)) if at_fault])
        reused = [c for c in claims if uses[c.id] > 1]
        if reused:
            fault("claim_id_used_twice", gap_id, reused)
        status = given[0].status
        if twice:  # no claim of either is left: the furthest that both can still be taken to say
            said = {g.status for g in given}
            status = "found" if any(g.claims and g.status == "found" for g in given) else \
                "not_searched" if said == {"not_searched"} else "searched_not_found"
        elif status == "found" and not claims:
            fault("found_without_claims", gap_id)
            status = "searched_not_found"
        settled.append((GapResult(gap_id=gap_id, status=status, claims=claims), reasons))
    return Settled(settled, faults)


def check_claim(claim: Claim, pack_ids: set[str], fetched_ok: Mapping[str, str]) -> list[str]:
    """Pass 1: every check this claim fails on its own, by name, in CLAIM_CHECKS order."""
    reasons = []
    page = fetched_ok.get(claim.url)
    if page is None:
        reasons.append("url_not_fetched_ok")
    if page is not None and match_extract(claim.extract, page) is None:  # no page: no text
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


def resolve(claim: Claim, accepted_ids: set[str], page: str) -> AcceptedClaim:
    """Pass 2: the claim with every reference to a rejected claim taken out, and each recorded;
    with code's matched_on and parsed date."""
    dropped = [f"{ref}: rejected (corroborated_by)" for ref in claim.corroborated_by
               if ref not in accepted_ids]
    corroborated = [ref for ref in claim.corroborated_by if ref in accepted_ids]
    contestation = claim.contestation
    named_rejected = [ref for ref in _CLAIM_ID.findall(contestation or "")
                      if ref not in accepted_ids]
    if named_rejected:
        dropped += [f"{ref}: rejected (contestation)" for ref in named_rejected]
        contestation = None
    date_iso, date_precision = parse_date(claim.date)
    return AcceptedClaim(**{**claim.model_dump(), "corroborated_by": corroborated,
                            "contestation": contestation, "references_dropped": dropped,
                            "matched_on": match_extract(claim.extract, page),
                            "date_iso": date_iso, "date_precision": date_precision})


def verify(output: ResearcherOutput, research_input: ResearchInput,
           fetched_ok: Mapping[str, str]) -> FactPack:
    """The FactPack, built by code from the model's output, its form settled first (settle).

    fetched_ok: url → page text as returned to the model, for every fetch with status ok.
    """
    gaps = settle(output, research_input).gaps
    pack_ids = {c.id for g, _ in gaps for c in g.claims}
    # Per gap, per claim: why it is rejected. By place, not by id: an id can be given twice.
    failed = [[list(why) or check_claim(c, pack_ids, fetched_ok) for c, why in zip(g.claims, form)]
              for g, form in gaps]
    while True:  # pass 2, to a fixed point: each round rejects at least one more claim, or stops
        accepted_ids = {c.id for (g, _), whys in zip(gaps, failed)
                        for c, why in zip(g.claims, whys) if not why}
        accepted: list[list[AcceptedClaim]] = []
        changed = False
        for (gap, _), whys in zip(gaps, failed):
            standing = [(c, why) for c, why in zip(gap.claims, whys) if not why]
            extracts = {n for c, _ in standing for n in numbers(c.extract)}
            accepted.append([])
            for claim, why in standing:
                kept = resolve(claim, accepted_ids, fetched_ok[claim.url])
                if kept.contestation and any(n not in extracts
                                             for n in numbers(kept.contestation)):
                    why.append("contestation_number")
                    changed = True
                accepted[-1].append(kept)
        if not changed:
            break
    checked = []
    for asked, (gap, _), whys, kept in zip(research_input.gaps, gaps, failed, accepted):
        status = "claims_rejected" if gap.status == "found" and not kept else gap.status
        checked.append(CheckedGap(
            gap_id=asked.gap_id, text=asked.text, status=status, accepted=kept,
            rejected=[RejectedClaim(claim=c, reasons=why) for c, why in zip(gap.claims, whys) if why]))
    return FactPack(input=research_input, gaps=checked)


# ---- the Choir view -------------------------------------------------------------------------

NO_CLAIM = {"searched_not_found": "Searched, not found",
            "not_searched": "Not searched",
            "claims_rejected": "Claims did not pass checks"}


def fact_ids(pack: FactPack) -> list[str]:
    """The accepted claims' ids, in pack order: the order choir_view() lists them (7b.2). Read
    from the pack, never parsed from the view text. A gap's id (G1…) is never a fact id."""
    return [c.id for gap in pack.gaps for c in gap.accepted]


def choir_view(pack: FactPack) -> str:
    """What a figure would see: one line per accepted claim, one per gap with none. Nothing else."""
    lines = []
    for gap in pack.gaps:
        for c in gap.accepted:
            lines.append(f"{c.id} [tier {c.source_type}, {c.date_iso or c.date or 'undated'}] {c.claim}")
            if c.contestation:
                lines.append(f"  Disputed: {c.contestation}")
        if not gap.accepted:
            lines.append(f"{gap.gap_id} {NO_CLAIM[gap.status]}: {gap.text}")
    return "\n".join(lines)
