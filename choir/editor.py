"""The hub-and-spoke Editor: a frozen input, one call, checked output (Decisions K10).

    after the baseline:
    compile the Editor input from the decision record, the baseline and the cited passages
    → write editor_input.json once, name it by SHA-256 (`editor_input`)
    → read the written text back and send exactly that (`editor_bound`, then the call)
    → write editor_output.json once, always: the raw texts and, if it parsed, the output
    → parse (H4) and run every check → editor_audit + editor_synthesis, or editor_invalid

The token-ring Editor (6c; Decisions L8) is the same step with its own input, prompt
(prompts/editor_ring.md), output model and checks: compile_ring_editor_input, call_ring_editor,
run_ring_editor. The two share the question and host blocks, the output models where the job is
the same, the checks they have in common, and one call path.

The split Editor (6e; Decisions L11) is a test, not wired into runs (K20): call_ring_editor_split
sends the same frozen input to an audit call (editor_ring_audit.md), then the input unchanged and
the audit as a second document to a synthesis call (editor_ring_synthesis.md), assembles the two
into one RingEditorOutput and runs every check on it, so a split arm's trace reads as a one-call
trace downstream. The audit may instead be reused, byte for byte, from another trace on the same
input (audit_from): one variable at a time.

Schema 2, input and output, both Editors (7b.2): the input gains a `facts` block after
`question` (the pack's view text, exactly as the figures saw it, and its fact ids; null without a
pack), and each figure's record carries its fact citations (per turn in the ring); the synthesis
gains `fact_references` after `modern_references`, held by check 13 to facts in the pack that the
named figure cited. The split Editor stays on output schema 1 (SynthesisV1, RingEditorOutputV1):
its prompts are 6e's, frozen, and ask for no fact references. Stored schema 1 outputs are read
with the V1 models (stored_output_model).

Output schema 3, both Editors (P10-G): the synthesis gains `shortfall` after `answer`: what the
detail level asked for and the deliberation did not give, or null; never a failure. The level
(DetailLevel) is how much of the deliberation the answer carries. It goes to the Editor as a second
input item after the frozen document, which it never enters, so one saved input can be answered at
every level; no other seat is told it. The ids the model writes are enums (editor_request), from the
facts the checks use: a passage is one this run's figures cited, a figure one of this run's cast.
Every check stays: no enum can say which figure cited which. The ids the answer prints are recorded
(ids_in_answer), a measure and never a check.

Input schema 3, both Editors (7c): the facts block gains `appended`, the facts the token-ring
intervention added after a round ({after_round, view_text, fact_ids}), or null. Check 13 and
ring_check_facts accept an appended id as a fact the figures were given. The prompts are unchanged.

The input is the point where probabilistic contributions become a fixed document: 5d re-runs the
same bytes offline. Code checks the structured lists (cast, cited passages, received bridges,
would_reject, degraded state), never the prose. Any failure is an Editor failure and fails the
run (§14), with the baseline, the input and the raw output kept. Nothing is repaired or re-called.
"""

import copy
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable, Collection, Literal, NamedTuple, get_args

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.points import check_notes, in_order
from choir.ring_turn import load_stored_turn
from core.config import RoleConfig, role_config
from core.llm import BudgetExhausted, call_model
from core.trace import RunTrace
from document.carry import RunDocument, after
from host.records import seated

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "prompts" / "editor_hub.md"
RING_PROMPT = ROOT / "prompts" / "editor_ring.md"
RING_AUDIT_PROMPT = ROOT / "prompts" / "editor_ring_audit.md"
RING_SYNTHESIS_PROMPT = ROOT / "prompts" / "editor_ring_synthesis.md"
MAX_ROUND_TRIPS = 1
ROLE = "editor"
INPUT_SCHEMA_VERSION = 3  # 2: the facts block (7b.2). 3: facts.appended (7c)
RING_INPUT_SCHEMA_VERSION = 3  # 2: the facts block (7b.2). 3: facts.appended (7c)
ANSWERED = ("bridged", "cannot_bridge")

AnswerClass = Literal["answered", "answered_neighbour", "declined_on_evidence", "over_declared",
                      "under_declared", "not_contributed"]
Verdict = Literal["supports", "partly", "does_not_support", "out_of_context"]
Kind = Literal["empirical", "normative", "mixed"]
Disposition = Literal["recommended_conclusion", "balanced_split", "insufficient_basis"]
Fit = Literal["consistent", "declared_no_change_but_shifted", "declared_change_not_visible"]
TopologyValue = Literal["added_value", "little_added", "poor_routing"]
DetailLevel = Literal["one_paragraph", "three_paragraphs", "short_essay"]  # the one list of them
DETAIL_LEVELS: tuple[DetailLevel, ...] = get_args(DetailLevel)
DEFAULT_DETAIL: DetailLevel = "one_paragraph"


class EditorInvalid(Exception):
    """The Editor's output did not parse, failed a check, or the call failed: the run fails."""


class UnknownDetail(ValueError):
    """Not one of DETAIL_LEVELS: refused before anything is recorded or sent."""


class AuditSourceRefused(ValueError):
    """audit_from: the source trace's audit cannot be reused on this input (6e)."""


# ---------------------------------------------------------------- output types (field order matters)

class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Evidence(_Model):
    passage_id: str
    note: str
    verdict: Verdict


class GateCheck(_Model):
    reason: str
    borne_out: bool


class AuditFigure(_Model):
    figure_id: str
    reason: str
    answer_class: AnswerClass
    evidence: list[Evidence]
    gate_check: GateCheck | None
    modern_knowledge: list[str]


class Disagreement(_Model):
    about: str
    figures: list[str]
    kind: Kind


class Consensus(_Model):
    note: str
    counterfeit: bool


class Audit(_Model):
    figures: list[AuditFigure]
    disagreements: list[Disagreement]
    consensus: Consensus


class Point(_Model):
    point: str
    figures: list[str]


class UnresolvedPoint(_Model):
    point: str
    figures: list[str]
    kind: Kind


class HistoricalCitation(_Model):
    figure_id: str
    passage_id: str
    supports: str


class ModernReference(_Model):
    figure_id: str
    bridge_number: int
    used_for: str


class FactReference(_Model):
    figure_id: str
    fact_id: str
    used_for: str


class SynthesisV1(_Model):
    """Output schema 1: every output before 7b.2, and the split Editor's (6e) still."""
    rationale: str
    disposition: Disposition
    answer: str
    convergence: list[Point]
    unresolved: list[UnresolvedPoint]
    historical_citations: list[HistoricalCitation]
    modern_references: list[ModernReference]
    what_would_change: list[str]
    missing_perspective: str | None


class SynthesisV2(_Model):
    """Output schema 2 (7b.2): schema 1 with fact_references after modern_references."""
    rationale: str
    disposition: Disposition
    answer: str
    convergence: list[Point]
    unresolved: list[UnresolvedPoint]
    historical_citations: list[HistoricalCitation]
    modern_references: list[ModernReference]
    fact_references: list[FactReference]
    what_would_change: list[str]
    missing_perspective: str | None


class Synthesis(_Model):
    """Output schema 3 (P10-G): schema 2 with shortfall after answer."""
    rationale: str
    disposition: Disposition
    answer: str
    shortfall: str | None
    convergence: list[Point]
    unresolved: list[UnresolvedPoint]
    historical_citations: list[HistoricalCitation]
    modern_references: list[ModernReference]
    fact_references: list[FactReference]
    what_would_change: list[str]
    missing_perspective: str | None


class EditorOutputV1(_Model):
    schema_version: Literal[1] = 1
    audit: Audit
    synthesis: SynthesisV1


class EditorOutputV2(_Model):
    schema_version: Literal[2] = 2
    audit: Audit
    synthesis: SynthesisV2


class EditorOutput(_Model):
    schema_version: Literal[3] = 3  # added by our code; the model never writes it
    audit: Audit
    synthesis: Synthesis


# The token-ring Editor (L8): the hub-and-spoke models where the job is the same.

class DeclarationFit(_Model):
    reason: str
    fit: Fit


class Topology(_Model):
    note: str
    value: TopologyValue


class RingAuditFigure(AuditFigure):
    declaration_fit: DeclarationFit | None  # null exactly when no turn after round 1


class RingAudit(_Model):
    figures: list[RingAuditFigure]
    disagreements: list[Disagreement]
    consensus: Consensus
    topology: Topology


class RingEditorOutputV1(_Model):
    schema_version: Literal[1] = 1  # the split Editor's assembled output (6e), and stored ones
    audit: RingAudit
    synthesis: SynthesisV1


class RingEditorOutputV2(_Model):
    schema_version: Literal[2] = 2
    audit: RingAudit
    synthesis: SynthesisV2


class RingEditorOutput(_Model):
    schema_version: Literal[3] = 3  # added by our code; the model never writes it
    audit: RingAudit
    synthesis: Synthesis


# With a document (V2.1): the same output, and the figures' points in groups, each a list of point ids.

class DocumentEditorOutput(EditorOutput):
    schema_version: Literal[4] = 4
    notes: list[list[str]]


class DocumentRingEditorOutput(RingEditorOutput):
    schema_version: Literal[4] = 4
    notes: list[list[str]]


class DocumentPoints(NamedTuple):
    """What an Editor is given of a run with a document, beside the rest of its input."""
    document: RunDocument
    points: list[dict[str, Any]]  # choir.points.numbered
    passages: dict[str, list[dict[str, Any]]]  # per figure, what its points rest on, in full


def stored_output_model(topology: str, schema_version: int) -> type[BaseModel]:
    """The model a stored editor_output.json's `parsed` reads with, by its own schema_version."""
    return {("hub_and_spoke", 1): EditorOutputV1, ("hub_and_spoke", 2): EditorOutputV2,
            ("hub_and_spoke", 3): EditorOutput, ("hub_and_spoke", 4): DocumentEditorOutput,
            ("token_ring", 4): DocumentRingEditorOutput, ("token_ring", 1): RingEditorOutputV1,
            ("token_ring", 2): RingEditorOutputV2,
            ("token_ring", 3): RingEditorOutput}[(topology, schema_version)]


def _obj(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _enum(values) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


_S = {"type": "string"}
_IDS = {"type": "array", "items": _S}

# Hand-written so it can be read; strict. Property order is the order the model writes in.
EDITOR_FORMAT = {
    "type": "json_schema",
    "name": "editor_output",
    "strict": True,
    "schema": _obj({
        "audit": _obj({
            "figures": {"type": "array", "items": _obj({
                "figure_id": _S,
                "reason": _S,
                "answer_class": _enum(AnswerClass.__args__),
                "evidence": {"type": "array", "items": _obj({
                    "passage_id": _S, "note": _S, "verdict": _enum(Verdict.__args__)})},
                "gate_check": {"anyOf": [_obj({"reason": _S, "borne_out": {"type": "boolean"}}),
                                         {"type": "null"}]},
                "modern_knowledge": {"type": "array", "items": _S},
            })},
            "disagreements": {"type": "array", "items": _obj({
                "about": _S, "figures": _IDS, "kind": _enum(Kind.__args__)})},
            "consensus": _obj({"note": _S, "counterfeit": {"type": "boolean"}}),
        }),
        "synthesis": _obj({
            "rationale": _S,
            "disposition": _enum(Disposition.__args__),
            "answer": _S,
            "shortfall": {"type": ["string", "null"]},
            "convergence": {"type": "array", "items": _obj({"point": _S, "figures": _IDS})},
            "unresolved": {"type": "array", "items": _obj({
                "point": _S, "figures": _IDS, "kind": _enum(Kind.__args__)})},
            "historical_citations": {"type": "array", "items": _obj({
                "figure_id": _S, "passage_id": _S, "supports": _S})},
            "modern_references": {"type": "array", "items": _obj({
                "figure_id": _S, "bridge_number": {"type": "integer"}, "used_for": _S})},
            "fact_references": {"type": "array", "items": _obj({
                "figure_id": _S, "fact_id": _S, "used_for": _S})},
            "what_would_change": {"type": "array", "items": _S},
            "missing_perspective": {"type": ["string", "null"]},
        }),
    }),
}


def _drift(schema: dict[str, Any], model: type[BaseModel], skip=("schema_version",)) -> None:
    """Schema properties equal the model's fields, in the same order; recurse into objects."""
    props = schema["properties"]
    fields = [f for f in model.model_fields if f not in skip]
    assert list(props) == fields == schema["required"], (model.__name__, list(props), fields)
    for name, sub in props.items():
        annotation = model.model_fields[name].annotation
        inner = getattr(annotation, "__args__", (annotation,))
        target = next((a for a in inner if isinstance(a, type) and issubclass(a, BaseModel)), None)
        if target is None:
            continue
        node = sub.get("items", sub)
        node = next((n for n in node.get("anyOf", [node]) if n.get("type") == "object"), node)
        _drift(node, target, skip=())


# The schema and the classes must not drift apart, in membership and in order: checked at import.
_drift(EDITOR_FORMAT["schema"], EditorOutput)


def _ring_format() -> dict[str, Any]:
    """EDITOR_FORMAT's parts, plus declaration_fit (last in each audit figure) and topology."""
    fmt = copy.deepcopy(EDITOR_FORMAT)
    fmt["name"] = "editor_ring_output"
    audit = fmt["schema"]["properties"]["audit"]
    figure = audit["properties"]["figures"]["items"]
    figure["properties"]["declaration_fit"] = {"anyOf": [
        _obj({"reason": _S, "fit": _enum(Fit.__args__)}), {"type": "null"}]}
    figure["required"] = list(figure["properties"])
    audit["properties"]["topology"] = _obj({"note": _S, "value": _enum(TopologyValue.__args__)})
    audit["required"] = list(audit["properties"])
    return fmt


EDITOR_RING_FORMAT = _ring_format()
_drift(EDITOR_RING_FORMAT["schema"], RingEditorOutput)


def _schema_1(fmt: dict[str, Any]) -> dict[str, Any]:
    """A format as it was at output schema 1: the synthesis without fact_references (schema 2) and
    shortfall (schema 3)."""
    fmt = copy.deepcopy(fmt)
    synthesis = fmt["schema"]["properties"]["synthesis"]
    del synthesis["properties"]["fact_references"], synthesis["properties"]["shortfall"]
    synthesis["required"] = list(synthesis["properties"])
    return fmt


EDITOR_RING_FORMAT_V1 = _schema_1(EDITOR_RING_FORMAT)  # the split's parts are read from it
_drift(EDITOR_RING_FORMAT_V1["schema"], RingEditorOutputV1)


class EditorSpec(NamedTuple):
    """What differs between the two Editors' calls."""
    prompt: Path
    text_format: dict[str, Any]
    model: type[BaseModel]
    addition: str | None = None  # V2.1: the frozen prompt that follows it when the run has a document


HUB_SPEC = EditorSpec(PROMPT, EDITOR_FORMAT, EditorOutput)
RING_SPEC = EditorSpec(RING_PROMPT, EDITOR_RING_FORMAT, RingEditorOutput)


def _with_notes(spec: EditorSpec, model: type[BaseModel]) -> EditorSpec:
    fmt = copy.deepcopy(spec.text_format)
    fmt["schema"]["properties"]["notes"] = {"type": "array", "items": {"type": "array", "items": _S}}
    fmt["schema"]["required"] = list(fmt["schema"]["properties"])
    _drift(fmt["schema"], model)
    return EditorSpec(spec.prompt, fmt, model, "document_editor.md")


HUB_DOCUMENT_SPEC = _with_notes(HUB_SPEC, DocumentEditorOutput)
RING_DOCUMENT_SPEC = _with_notes(RING_SPEC, DocumentRingEditorOutput)


def _part_format(name: str, part: str) -> dict[str, Any]:
    """One part of EDITOR_RING_FORMAT_V1 as a format of its own. The schema is the 6e one call's
    own object, by reference, never a copy: the split cannot ask for a different shape (6e). It
    stays on output schema 1 (7b.2): its prompts are 6e's and ask for no fact references."""
    return {"type": "json_schema", "name": name, "strict": True,
            "schema": EDITOR_RING_FORMAT_V1["schema"]["properties"][part]}


EDITOR_RING_AUDIT_FORMAT = _part_format("editor_ring_audit", "audit")
EDITOR_RING_SYNTHESIS_FORMAT = _part_format("editor_ring_synthesis", "synthesis")
_drift(EDITOR_RING_AUDIT_FORMAT["schema"], RingAudit, skip=())
_drift(EDITOR_RING_SYNTHESIS_FORMAT["schema"], SynthesisV1, skip=())
RING_AUDIT_SPEC = EditorSpec(RING_AUDIT_PROMPT, EDITOR_RING_AUDIT_FORMAT, RingAudit)
RING_SYNTHESIS_SPEC = EditorSpec(RING_SYNTHESIS_PROMPT, EDITOR_RING_SYNTHESIS_FORMAT, SynthesisV1)


def load_prompt(path: Path = PROMPT) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- the detail level and the request

def check_detail(detail: str) -> DetailLevel:
    if detail not in DETAIL_LEVELS:
        raise UnknownDetail(f"unknown detail level {detail!r}; one of {', '.join(DETAIL_LEVELS)}")
    return detail


def cited_passages(facts: dict[str, Any]) -> list[str]:
    """Every passage this run's figures cited, once each, in cast order and by id within a figure:
    from hub_check_facts or ring_check_facts, so from exactly what checks 3 and 6 compare with."""
    return list(dict.fromkeys(p for fid in facts["cast"] for p in sorted(facts["cited"][fid])))


def editor_request(spec: EditorSpec, sent: str, detail: DetailLevel,
                   facts: dict[str, Any], point_ids: Collection[str] = ()) -> dict[str, Any]:
    """What one Editor call sends beside its prompt: the frozen input exactly as it is, then the
    level on a line of its own; and the format, with two lists from `facts` (hub_check_facts or
    ring_check_facts), each defined once ($defs, which strict mode allows): every figure id one of
    the cast, every passage id one that was cited. Nothing cited: passage ids stay plain strings.
    point_ids (V2.1): what `notes` may name, in the same way."""
    fmt = copy.deepcopy(spec.text_format)
    schema = fmt["schema"]
    audit, synthesis = (schema["properties"][part]["properties"] for part in ("audit", "synthesis"))
    figure = {"$ref": "#/$defs/cast_figure"}
    schema["$defs"] = {"cast_figure": _enum(facts["cast"])}
    for one in (audit["figures"], synthesis["historical_citations"],
                synthesis["modern_references"], synthesis["fact_references"]):
        one["items"]["properties"]["figure_id"] = figure
    for several in (audit["disagreements"], synthesis["convergence"], synthesis["unresolved"]):
        several["items"]["properties"]["figures"] = {"type": "array", "items": figure}
    cited = cited_passages(facts)
    if cited:
        for item in (audit["figures"]["items"]["properties"]["evidence"]["items"],
                     synthesis["historical_citations"]["items"]):
            item["properties"]["passage_id"] = {"$ref": "#/$defs/cited_passage"}
        schema["$defs"]["cited_passage"] = _enum(cited)
    if point_ids:
        schema["properties"]["notes"]["items"]["items"] = {"$ref": "#/$defs/point"}
        schema["$defs"]["point"] = _enum(point_ids)
    return {"input_items": [{"role": "user", "content": sent},
                            {"role": "user", "content": f"Detail level: {check_detail(detail)}"}],
            "text_format": fmt}


def measure_answer(answer: str) -> tuple[int, int]:
    """(words, paragraphs): split on whitespace, and on blank lines. Measures, never checks."""
    return len(answer.split()), sum(1 for p in re.split(r"\n\s*\n", answer) if p.strip())


def ids_in_answer(answer: str, facts: dict[str, Any]) -> list[str]:
    """The cited passage ids and the fact ids of this run that the answer prints, as whole words, in
    the order they first appear, each once. A measure, never a check: nothing is taken out. A passage
    id inside a longer hyphenated one is not a whole word; a fact id may stand beside a hyphen (F1-F3)."""
    def any_of(ids):  # the longest first, so an id that begins another never stands for it
        return "|".join(map(re.escape, sorted(ids, key=len, reverse=True))) or r"(?!)"
    found = re.finditer(rf"(?<![^\W_])(?<!-)(?:{any_of(cited_passages(facts))})(?!-?[^\W_])"
                        rf"|(?<![^\W_])(?:{any_of(facts['fact_ids'])})(?![^\W_])", answer)
    return list(dict.fromkeys(match.group() for match in found))


# ---------------------------------------------------------------- the frozen input

def compile_editor_input(choir_input, record, baseline: dict[str, Any],
                         editor_passages: dict[str, list[dict[str, Any]]],
                         names: dict[str, str]) -> dict[str, Any]:
    """The Editor's whole input, built deterministically. Keys are written in a fixed order.

    Never included: passages opened but not cited, reconciliation or leakage flags, candidate
    lists, prompts, anything from another run; from the pack, anything but its view text and
    fact ids (no URL, extract, tier_reason, rejected claim or gap search record).
    """
    figures = []
    for entry in baseline["figures"]:
        fid = entry["figure_id"]
        block: dict[str, Any] = {"figure_id": fid, "name": names[fid], "outcome": entry["outcome"]}
        if entry["outcome"] != "contributed":
            block["failure_class"] = entry.get("failure_class")
            figures.append(block)
            continue
        cited = []
        for p in editor_passages[fid]:
            cited.append({
                "passage_id": p["passage_id"], "locator": p["locator"], "text": p["text"],
                "context_neighbours": [{"side": n["side"], "passage_id": n["passage_id"],
                                        "locator": n["locator"], "text": n["text"]}
                                       for n in p["neighbours"]]})
        explanations = []
        for b in entry["oracle_bridges"]:
            if b["returned"].get("status") == "bridged":
                explanations.append({"number": b["number"], "concept": b["concept"],
                                     "returned": b["returned"]})
            else:
                explanations.append({"number": b["number"], "concept": b["concept"],
                                     "unanswered": True})
        contribution = load_stored_turn("contribution", entry["contribution"]).model_dump()
        block.update({"contribution": contribution, "check_flags": entry["check_flags"],
                      "search_queries": entry["search_queries"], "cited_passages": cited,
                      "modern_explanations": explanations})
        figures.append(block)

    return {
        "schema_version": INPUT_SCHEMA_VERSION,
        "question": _question_block(choir_input, record),
        "facts": facts_block(choir_input),
        "host": _host_block(record, baseline["cast"]),
        "figures": figures,
    }


def _question_block(choir_input, record) -> dict[str, Any]:
    """The question as both Editors receive it."""
    return {
        "canonical_question": choir_input.canonical_question,
        "answer_criterion": record.triage.answer_criterion,
        "read_only": {"original_question": record.original_question,
                      "clarification": (record.clarification.model_dump()
                                        if record.clarification else None)},
    }


def facts_block(choir_input) -> dict[str, Any] | None:
    """The pack as both Editors and the Detective receive it (7b.2): the view text exactly as
    every figure saw it, and its fact ids; None without a pack. Nothing else of the pack.
    7c: `appended`, the facts the token-ring intervention added ({after_round, view_text,
    fact_ids}), or null; only a ring can carry one. A run with appended facts but no pre-panel
    pack has view_text null and no fact ids."""
    pack, appended = choir_input.fact_pack, getattr(choir_input, "appended_facts", None)
    if pack is None and appended is None:
        return None
    return {"view_text": pack.view_text if pack else None,
            "fact_ids": list(pack.fact_ids) if pack else [],
            "appended": None if appended is None else {
                "after_round": appended.after_round, "view_text": appended.view_text,
                "fact_ids": list(appended.fact_ids)}}


def seats_rejected(record) -> list[str]:
    """Who of those who sit the gate would have rejected: would_reject is about the Host's first four,
    which need not be the four asked (P10-J)."""
    seats = seated(record)
    return [fid for fid in record.cast.would_reject if fid in seats]


def _host_block(record, cast: list[str]) -> dict[str, Any]:
    """The Host's classification, scoring and per-figure assessment, as both Editors receive it."""
    cast_record = record.cast
    would_reject = set(cast_record.would_reject)
    assessments = {a.figure_id: a for a in cast_record.output.candidate_assessments}
    classification, scoring = record.classification, record.scoring
    dims = ["value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
            "challenge_value", "consequence_stakes"]
    return {
        "primary_archetype": classification.primary_archetype,
        "secondary_archetypes": list(classification.secondary_archetypes),
        "scoring": {
            "units": [{"text": u.text, **{d: getattr(u, d).score for d in dims}}
                      for u in classification.units],
            "governing_total": scoring.governing_total,
            "topology": scoring.topology,
            "rule": scoring.rule,
        },
        "figures": [{"figure_id": fid,
                     "assessment": assessments[fid].model_dump(exclude={"figure_id"}),
                     "would_reject": fid in would_reject}
                    for fid in cast],
    }


def _passage_block(p: dict[str, Any]) -> dict[str, Any]:
    return {"passage_id": p["passage_id"], "locator": p["locator"], "text": p["text"],
            "context_neighbours": [{"side": n["side"], "passage_id": n["passage_id"],
                                    "locator": n["locator"], "text": n["text"]}
                                   for n in p["neighbours"]]}


def compile_ring_editor_input(choir_input, record, ring: dict[str, Any],
                              results: dict[tuple[int, str], dict[str, Any]],
                              names: dict[str, str]) -> dict[str, Any]:
    """The token-ring Editor's whole input (L8), built deterministically, keys in a fixed order.

    ring: what ring.json holds; results: every turn's in-memory result, (round, figure) → result.
    Never included: reconciliation or leakage flags (K7), what a seat was shown (turn_view
    inputs), prompts, passages opened but not cited, anything from another run.
    """
    cast, failed = ring["cast"], ring["registry"]["failed"]
    turns_of: dict[str, list[dict[str, Any]]] = {fid: [] for fid in cast}
    for rnd in ring["rounds"]:
        for t in rnd["turns"]:
            turns_of[t["figure_id"]].append(t)

    figures = []
    for fid in cast:
        mine = turns_of[fid]
        block: dict[str, Any] = {"figure_id": fid, "name": names[fid]}
        if fid in failed:
            lost = next(t for t in mine if t["outcome"] == "failed")
            block.update(outcome="failed", failure_class=lost.get("failure_class"),
                         round_failed=failed[fid])
        elif any(t["outcome"] == "cancelled_by_hard_fail" for t in mine):
            block["outcome"] = "cancelled_by_hard_fail"
        else:
            block["outcome"] = "contributed"
        rounds = [t["round"] for t in mine if t["outcome"] == "contributed"]
        cited, seen = [], set()
        for r in rounds:  # every passage cited in any round, once, first citation first
            for p in results[(r, fid)]["editor_passages"]:
                if p["passage_id"] not in seen:
                    seen.add(p["passage_id"])
                    cited.append(_passage_block(p))
        block.update({
            "search_queries": [{"round": r, "queries": results[(r, fid)]["search_queries"]}
                               for r in rounds],
            "cited_passages": cited,
            "modern_explanations": [{"round": r, "number": q["number"], "concept": q["concept"],
                                     "returned": q["returned"]}
                                    for r in rounds for q in results[(r, fid)]["oracle_requests"]
                                    if q.get("outcome") in ANSWERED],
        })
        figures.append(block)

    registered = ({q["id"] for q in ring["registry"]["questions"]}
                  | {c["id"] for c in ring["registry"]["challenges"]})
    rounds_out = []
    for rnd in ring["rounds"]:
        turns = []
        for t in rnd["turns"]:
            item: dict[str, Any] = {"seat": t["seat"], "figure_id": t["figure_id"],
                                    "outcome": t["outcome"]}
            if t["outcome"] == "contributed":
                turn = load_stored_turn("contribution" if rnd["round"] == 1 else "ring_turn",
                                        t["turn"])
                body = {k: v for k, v in turn.model_dump().items() if k != "schema_version"}
                item["turn"] = body
                if rnd["round"] > 1:
                    item["registry"] = _turn_outcomes(body, t["notices"], rnd["round"], t["seat"],
                                                      registered)
            elif t["outcome"] == "failed":
                item["failure_class"] = t.get("failure_class")
            item["notices"] = [{k: n[k] for k in ("kind", "figure", "ref", "reason")}
                               for n in t.get("notices", [])]
            turns.append(item)
        rounds_out.append({"round": rnd["round"], "seat_order": rnd["seat_order"],
                           "turns": turns, "stop": rnd["stop"],
                           "hard_fail": rnd.get("hard_fail", False)})

    return {
        "schema_version": RING_INPUT_SCHEMA_VERSION,
        "question": _question_block(choir_input, record),
        "facts": facts_block(choir_input),
        "host": _host_block(record, cast),
        "figures": figures,
        "ring": {
            "rounds": rounds_out,
            # P10-J: `no_turn_left` for a question after its target's last turn; a ring from before
            # question_end_states keeps the registry's own state.
            "questions": [{**{k: q[k] for k in ("id", "asker", "to", "text", "state",
                                                "from_challenge")},
                           "state": ring.get("question_end_states", {}).get(q["id"], q["state"])}
                          for q in ring["registry"]["questions"]],
            "challenge_end_states": ring["challenge_end_states"],
            "stop_reason": ring["stop_reason"],
        },
    }


def add_document(editor_input: dict[str, Any], held: DocumentPoints) -> dict[str, Any]:
    """Either Editor's input for a run with a document (V2.1): the document after the question; in each figure's
    block its numbered points with what code found of them, and the text of the passages they rest on that it
    did not also cite. Those points are its last turn's, so that turn's own copy is left out; earlier rounds
    keep theirs."""
    figures, last = [], {p["figure_id"]: p["round"] for p in held.points}
    for block in editor_input["figures"]:
        fid = block["figure_id"]
        if "contribution" in block:
            block = {**block, "contribution": {k: v for k, v in block["contribution"].items() if k != "points"}}
        cited = {p["passage_id"] for p in block.get("cited_passages", [])}
        figures.append({**block, "points": [{k: v for k, v in p.items() if k != "figure_id"}
                                            for p in held.points if p["figure_id"] == fid],
                        "point_passages": [p for p in held.passages.get(fid, []) if p["passage_id"] not in cited]})
    out = {}
    for key, value in editor_input.items():
        out[key] = value
        if key == "question":
            out["document"] = held.document.text
    out["figures"] = figures
    if "ring" in out:
        out["ring"] = {**out["ring"], "rounds": [{**r, "turns": [
            {**t, "turn": {k: v for k, v in t["turn"].items() if k != "points"}}
            if "turn" in t and last.get(t["figure_id"]) == r["round"] else t for t in r["turns"]]}
            for r in out["ring"]["rounds"]]}
    return out


def _turn_outcomes(body: dict[str, Any], notices: list[dict[str, Any]], round: int, seat: int,
                   registered: set[str]) -> dict[str, Any]:
    """What the registry did with each object the turn declared: its registered id, or the
    notice's kind and reason. Matched by the notice's ref (6a's ids and list positions).
    A question or challenge neither registered nor noticed is a registry bug: it raises, naming
    the object, and is never relabelled (L2: register, don't repair; 6e)."""
    def refused(ref, kinds=None):
        n = next((n for n in notices if n["ref"] == ref and (kinds is None or n["kind"] in kinds)),
                 None)
        return {"notice": n["kind"], "reason": n["reason"]} if n else None

    def noticed(ref):
        found = refused(ref)
        if found is None:
            raise AssertionError(f"registry bug: {ref} (round {round}, seat {seat}) was neither "
                                 "registered nor given a notice")
        return found

    out: dict[str, Any] = {}
    if body.get("answer") is not None:
        qid = body["answer"]["question_id"]
        out["answer"] = refused(qid, ("answer_unmatched",)) or {"outcome": "matched",
                                                                 "question_id": qid}
    if body.get("question") is not None:
        qid = f"q{round}.{seat}"
        out["question"] = ({"id": qid, "outcome": "registered"} if qid in registered
                           else {"id": qid, **noticed(qid)})
    out["challenges"] = []
    for n, _ in enumerate(body.get("challenges", []), 1):
        cid = f"c{round}.{seat}.{n}"
        out["challenges"].append({"id": cid, "outcome": "registered"} if cid in registered
                                 else {"id": cid, **noticed(cid)})
    out["stances"] = [refused(f"stances[{i}]") or {"outcome": "accepted"}
                      for i, _ in enumerate(body.get("stances", []), 1)]
    out["withdrawals"] = [refused(f"withdrawals[{i}]") or {"outcome": "accepted"}
                          for i, _ in enumerate(body.get("withdrawals", []), 1)]
    out["challenge_moves"] = [refused(m["challenge_id"], ("bad_move",)) or {"outcome": "applied"}
                              for m in body.get("challenge_moves", [])]
    return out


def serialise(editor_input: dict[str, Any]) -> str:
    return json.dumps(editor_input, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------- parsing and checks

def parse_editor_output(message_texts: list[str], model: type[BaseModel] = EditorOutput):
    """H4: exactly one message item must validate. Never repaired."""
    valid, errors = [], []
    for text in message_texts:
        try:
            valid.append(model.model_validate_json(text))
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        raise EditorInvalid(f"H4: {len(valid)} of {len(message_texts)} message item(s) "
                            f"validated; exactly 1 required", errors)
    return valid[0]


def hub_check_facts(baseline: dict[str, Any], fact_ids: list[str]) -> dict[str, Any]:
    """What the hub Editor's checks compare against, from baseline.json: per figure, any
    contribution, the passages it cited, the bridged answers it received and (7b.2) the facts it
    cited; plus the pack's fact_ids, as the Editor's input showed them."""
    entries = {f["figure_id"]: f for f in baseline["figures"]}
    contributed = {fid for fid, f in entries.items() if f["outcome"] == "contributed"}
    return {
        "cast": list(baseline["cast"]), "contributed": contributed,
        "cited": {fid: set(f.get("cited", [])) for fid, f in entries.items()},
        "bridged": {fid: {b["number"] for b in f.get("oracle_bridges", [])
                          if b["returned"].get("status") == "bridged"}
                    for fid, f in entries.items()},
        "facts_cited": {fid: {c.fact_id for c in load_stored_turn(
                            "contribution", entries[fid]["contribution"]).fact_citations}
                        for fid in contributed},
        "fact_ids": list(fact_ids)}


def check_editor_output(out: EditorOutput, baseline: dict[str, Any], would_reject: list[str],
                        degraded: bool, fact_ids: list[str]) -> list[str]:
    """Every check runs; every violation is returned, each named by its check number: 1–10,
    then 13 (7b.2)."""
    f = hub_check_facts(baseline, fact_ids)
    return (_common_checks(out, f["cast"], f["contributed"], f["cited"], f["bridged"],
                           would_reject, degraded)
            + _fact_reference_checks(out, f["facts_cited"], f["fact_ids"]))


def ring_check_facts(ring: dict[str, Any], fact_ids: list[str]) -> dict[str, Any]:
    """What the ring Editor's checks compare against, from ring.json (the run's own record), as
    hub-and-spoke's come from baseline.json: per figure, any contribution, the passages cited in
    any round, the bridged answers received in any round, whether it took a ring turn, and (7b.2)
    the facts it cited in any round; plus the pack's fact_ids, as the Editor's input showed them."""
    cast = list(ring["cast"])
    contributed: set[str] = set()
    ring_turns: set[str] = set()
    cited: dict[str, set[str]] = {fid: set() for fid in cast}
    bridged: dict[str, set[int]] = {fid: set() for fid in cast}
    facts_cited: dict[str, set[str]] = {fid: set() for fid in cast}
    for rnd in ring["rounds"]:
        for t in rnd["turns"]:
            if t["outcome"] != "contributed":
                continue
            fid = t["figure_id"]
            contributed.add(fid)
            cited[fid] |= set(t["cited"])
            bridged[fid] |= {o["number"] for o in t["oracle"] if o["outcome"] == "bridged"}
            turn = load_stored_turn("contribution" if rnd["round"] == 1 else "ring_turn",
                                    t["turn"])
            facts_cited[fid] |= {c.fact_id for c in turn.fact_citations}
            if rnd["round"] > 1:
                ring_turns.add(fid)
    return {"cast": cast, "contributed": contributed, "cited": cited, "bridged": bridged,
            "ring_turns": ring_turns, "degraded": ring["outcome"] == "degraded",
            "facts_cited": facts_cited, "fact_ids": list(fact_ids)}


def check_ring_editor_output(out: RingEditorOutput | RingEditorOutputV1, facts: dict[str, Any],
                             would_reject: list[str]) -> list[str]:
    """Checks 1–10 as hub-and-spoke's, over every round; then 11 and 12 (L8); then 13 (7b.2)."""
    v = _common_checks(out, facts["cast"], facts["contributed"], facts["cited"],
                       facts["bridged"], would_reject, facts["degraded"])
    for f in out.audit.figures:  # 11
        took = f.figure_id in facts["ring_turns"]
        if (f.declaration_fit is not None) != took:
            v.append(f"check 11: {f.figure_id} declaration_fit "
                     f"{'present' if f.declaration_fit else 'null'} but it "
                     f"{'took' if took else 'took no'} turn after round 1")
    if out.audit.topology.value not in TopologyValue.__args__:  # 12 (also enforced by the schema)
        v.append(f"check 12: topology value {out.audit.topology.value!r} is not a locked label")
    return v + _fact_reference_checks(out, facts["facts_cited"], facts["fact_ids"])


def _fact_reference_checks(out, facts_cited: dict[str, set[str]],
                           fact_ids: list[str]) -> list[str]:
    """Check 13 (7b.2): each fact_references item names a fact id in the pack (7c: or appended),
    and one its figure cited (in any turn). A schema 1 synthesis (the split Editor's) has none."""
    v = []
    for r in getattr(out.synthesis, "fact_references", ()):
        if r.fact_id not in fact_ids:
            v.append(f"check 13: fact reference {r.figure_id}/{r.fact_id} is not a fact in the "
                     "pack")
        if r.fact_id not in facts_cited.get(r.figure_id, set()):
            v.append(f"check 13: fact reference {r.figure_id}/{r.fact_id} is not a fact that "
                     "figure cited")
    return v


def _common_checks(out, cast: list[str], contributed: set[str], cited: dict[str, set[str]],
                   bridged: dict[str, set[int]], would_reject: list[str],
                   degraded: bool) -> list[str]:
    """Checks 1–10, shared by both Editors. Every check runs; every violation is returned."""
    audit, synth = out.audit, out.synthesis
    v = []

    ids = [f.figure_id for f in audit.figures]
    if ids != cast:  # 1
        v.append(f"check 1: audit.figures ids {ids} are not the cast {cast}, in order, once each")
    for f in audit.figures:  # 2
        if (f.answer_class == "not_contributed") != (f.figure_id not in contributed):
            v.append(f"check 2: {f.figure_id} answer_class {f.answer_class!r} but its lane "
                     f"{'contributed' if f.figure_id in contributed else 'did not contribute'}")
    for f in audit.figures:  # 3
        got = {e.passage_id for e in f.evidence}
        want = cited.get(f.figure_id, set()) if f.figure_id in contributed else set()
        if got != want:
            v.append(f"check 3: {f.figure_id} evidence ids {sorted(got)} != cited {sorted(want)}")
    for f in audit.figures:  # 4
        if (f.gate_check is not None) != (f.figure_id in would_reject):
            v.append(f"check 4: {f.figure_id} gate_check "
                     f"{'present' if f.gate_check else 'null'} but would_reject "
                     f"{'names' if f.figure_id in would_reject else 'does not name'} it")
    for where, items, minimum in (("disagreements", audit.disagreements, 2),
                                  ("unresolved", synth.unresolved, 2),
                                  ("convergence", synth.convergence, 1)):  # 5
        for i, item in enumerate(items):
            outside = [x for x in item.figures if x not in cast]
            if len(set(item.figures)) < minimum or outside:
                v.append(f"check 5: {where}[{i}] names {item.figures}: needs at least {minimum} "
                         f"distinct cast figure(s)" + (f", not in cast {outside}" if outside else ""))
    for c in synth.historical_citations:  # 6
        if c.passage_id not in cited.get(c.figure_id, set()):
            v.append(f"check 6: historical citation {c.figure_id}/{c.passage_id} is not a passage "
                     "that figure cited")
    for m in synth.modern_references:  # 7
        if m.bridge_number not in bridged.get(m.figure_id, set()):
            v.append(f"check 7: modern reference {m.figure_id}/bridge {m.bridge_number} is not a "
                     "bridged answer that figure received")
    if not synth.what_would_change or any(not s.strip() for s in synth.what_would_change):  # 8
        v.append(f"check 8: what_would_change must be non-empty with no empty strings: "
                 f"{synth.what_would_change}")
    has_missing = synth.missing_perspective is not None and synth.missing_perspective.strip() != ""
    if has_missing != degraded:  # 9
        v.append(f"check 9: missing_perspective {'present' if has_missing else 'missing'} on a "
                 f"{'degraded' if degraded else 'complete'} run")
    if synth.disposition not in Disposition.__args__:  # 10 (also enforced by the schema)
        v.append(f"check 10: disposition {synth.disposition!r} is not a locked label")
    return v


# ---------------------------------------------------------------- the run step

async def run_editor(trace: RunTrace, choir_input, record, choir_result, names: dict[str, str],
                     degraded: bool, detail: DetailLevel = DEFAULT_DETAIL,
                     points: DocumentPoints | None = None) -> dict[str, Any]:
    """Compile, freeze, call, record, check. Returns the disposition; raises EditorInvalid.
    points: with a document only (V2.1)."""
    baseline = choir_result.baseline
    editor_input = compile_editor_input(choir_input, record, baseline,
                                        choir_result.editor_passages, names)
    if points is not None:
        editor_input = add_document(editor_input, points)
    input_file, input_sha = trace.write_editor_input(serialise(editor_input))
    trace.emit("editor_input", ROLE, {"file": input_file, "sha256": input_sha})
    # Exactly what was written is what is sent: read back, never rebuilt.
    sent = (trace.dir / input_file).read_text(encoding="utf-8")
    return await call_editor(trace, sent, input_sha, baseline, seats_rejected(record),
                             degraded, _fact_ids(choir_input), detail=detail, points=points)


async def run_ring_editor(trace: RunTrace, choir_input, record, ring_result,
                          names: dict[str, str],
                          detail: DetailLevel = DEFAULT_DETAIL,
                          points: DocumentPoints | None = None) -> dict[str, Any]:
    """The token-ring Editor (L8): compile, freeze, call, record, check. Raises EditorInvalid.
    points: with a document only (V2.1)."""
    ring = ring_result.ring
    editor_input = compile_ring_editor_input(choir_input, record, ring, ring_result.results, names)
    if points is not None:
        editor_input = add_document(editor_input, points)
    input_file, input_sha = trace.write_editor_input(serialise(editor_input))
    trace.emit("editor_input", ROLE, {"file": input_file, "sha256": input_sha})
    sent = (trace.dir / input_file).read_text(encoding="utf-8")  # read back, never rebuilt
    return await call_ring_editor(trace, sent, input_sha,
                                  ring_check_facts(ring, _fact_ids(choir_input)),
                                  seats_rejected(record), detail=detail, points=points)


def _fact_ids(choir_input) -> list[str]:
    """Every fact id a figure could cite: the pack's, then (7c) the appended ones."""
    appended = getattr(choir_input, "appended_facts", None)
    return ([*(choir_input.fact_pack.fact_ids if choir_input.fact_pack else []),
             *(appended.fact_ids if appended else [])])


async def call_editor(trace: RunTrace, sent: str, input_sha: str, baseline: dict[str, Any],
                      would_reject: list[str], degraded: bool, fact_ids: list[str],
                      config: RoleConfig | None = None,
                      detail: DetailLevel = DEFAULT_DETAIL,
                      points: DocumentPoints | None = None) -> dict[str, Any]:
    """Send one frozen hub-and-spoke input (`sent`, already written to the trace) to the Editor;
    record and check. Returns the disposition; raises EditorInvalid. run_editor and the replay
    use it. `config` overrides the Editor's model and effort (the replay's model test)."""
    return await _call(trace, sent, input_sha, HUB_SPEC if points is None else HUB_DOCUMENT_SPEC,
                       lambda out: check_editor_output(out, baseline, would_reject, degraded,
                                                       fact_ids),
                       config, detail, hub_check_facts(baseline, fact_ids), points)


async def call_ring_editor(trace: RunTrace, sent: str, input_sha: str, facts: dict[str, Any],
                           would_reject: list[str], config: RoleConfig | None = None,
                           detail: DetailLevel = DEFAULT_DETAIL,
                           points: DocumentPoints | None = None) -> dict[str, Any]:
    """As call_editor, for a frozen token-ring input: editor_ring.md, its format and checks."""
    return await _call(trace, sent, input_sha, RING_SPEC if points is None else RING_DOCUMENT_SPEC,
                       lambda out: check_ring_editor_output(out, facts, would_reject), config,
                       detail, facts, points)


async def _call(trace: RunTrace, sent: str, input_sha: str, spec: EditorSpec,
                check: Callable[[Any], list[str]], config: RoleConfig | None,
                detail: DetailLevel, facts: dict[str, Any],
                points: DocumentPoints | None = None) -> dict[str, Any]:
    """One Editor call on a frozen input: bind, call, write the output, parse (H4), check. With a document
    (V2.1) its groups of points are checked too; a fault there is recorded, and never fails the run."""
    ids = [p["id"] for p in points.points] if points is not None else []
    request = editor_request(spec, sent, detail, facts, ids)  # an unknown level stops here
    cfg = config if config is not None else role_config(ROLE)
    prompt, prompt_sha = load_prompt(spec.prompt)
    more = {}
    if spec.addition is not None:
        prompt, added = after(prompt, spec.addition)
        more = {"document_prompt": added}
    trace.annotate("editor_prompt_sha256", prompt_sha)
    trace.emit("editor_bound", ROLE, {
        "prompt_file": str(spec.prompt.relative_to(ROOT)), "prompt_sha256": prompt_sha,
        "role_config": cfg.model_dump(), "max_round_trips": MAX_ROUND_TRIPS,
        "input_sha256": input_sha, "detail": detail, **more})

    result, call_error = None, None
    try:
        result = await call_model(role=ROLE, instructions=prompt, tools=[], handlers={},
                                  trace=trace, max_round_trips=MAX_ROUND_TRIPS, config=config,
                                  **request)
    except BudgetExhausted:
        raise  # 8b (D1): the run's budget, never EditorInvalid
    except Exception as error:  # transient exhausted, or final: recorded below, then the run fails
        call_error = error

    texts = result.message_texts if result else []
    parsed, errors, violations = None, [], []
    if call_error is not None:
        errors.append(f"call failed: {call_error!r}")
    else:
        try:
            parsed = parse_editor_output(texts, spec.model)
        except EditorInvalid as error:
            errors.append(error.args[0])
            errors.extend(e for e in error.args[1])
    if parsed is not None:
        violations = check(parsed)
    valid = parsed is not None and not violations

    out_file, out_sha = trace.write_editor_output({
        "message_texts": texts, "parsed": parsed.model_dump() if parsed else None,
        "stop_reason": result.stop_reason if result else None,
        "call_error": repr(call_error) if call_error else None})
    words, paragraphs = measure_answer(parsed.synthesis.answer) if parsed else (None, None)
    printed = ids_in_answer(parsed.synthesis.answer, facts) if parsed else None
    trace.emit("editor_output", ROLE, {"file": out_file, "sha256": out_sha, "valid": valid,
                                       "parsed": parsed is not None, "detail": detail,
                                       "answer_words": words, "answer_paragraphs": paragraphs,
                                       "ids_in_answer": printed})
    if not valid:
        trace.emit("editor_invalid", ROLE, {"errors": errors, "violations": violations})
        raise EditorInvalid(f"Editor output invalid: {len(errors)} error(s), "
                            f"{len(violations)} check violation(s)") from call_error
    trace.emit("editor_audit", ROLE, parsed.audit.model_dump())
    trace.emit("editor_synthesis", ROLE, parsed.synthesis.model_dump())
    if points is not None:
        groups, faults = check_notes(parsed.notes, points.points)
        trace.emit("document_notes", ROLE, {"notes": in_order(groups, points.points, points.document.ids),
                                            "fell_back": bool(faults), "faults": faults})
    trace.annotate("disposition", parsed.synthesis.disposition)
    return {"disposition": parsed.synthesis.disposition, "input_sha256": input_sha,
            "output_sha256": out_sha}


# ---------------------------------------------------------------- the split Editor (6e; L11)

def load_audit_from(source: Path, input_sha: str) -> dict[str, Any]:
    """A source trace's audit, verified for reuse, or AuditSourceRefused naming why: its bytes
    must match the SHA-256 its editor_audit_output event recorded, and the source must have read
    this same input. Returns the bytes, their SHA-256, the parsed audit and the config that
    wrote it."""
    events = [json.loads(l) for l in
              (source / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    audits = [e["payload"] for e in events if e["type"] == "editor_audit_output"]
    if len(audits) != 1:
        raise AuditSourceRefused(f"{source.name}: {len(audits)} editor_audit_output events; "
                                 "exactly one required")
    data = (source / audits[0]["file"]).read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != audits[0]["sha256"]:
        raise AuditSourceRefused(f"{source.name}: {audits[0]['file']} SHA-256 {actual} does not "
                                 f"match its event's {audits[0]['sha256']}")
    source_inputs = [e["payload"]["sha256"] for e in events if e["type"] == "editor_input"]
    if source_inputs != [input_sha]:
        raise AuditSourceRefused(f"{source.name}: its audit read input {source_inputs}, not this "
                                 f"input {input_sha}")
    parsed = json.loads(data)["parsed"]
    if parsed is None:
        raise AuditSourceRefused(f"{source.name}: its audit did not parse; nothing to reuse")
    split = [e["payload"] for e in events if e["type"] == "editor_split"]
    return {"run_id": source.name, "bytes": data, "sha256": actual,
            "audit": RingAudit.model_validate(parsed),
            "config": split[0]["audit"] if len(split) == 1 else None}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _split_call(trace: RunTrace, spec: EditorSpec, bound: str, cfg: RoleConfig,
                      content, record: dict[str, Any]):
    """Bind and call one half of the split, as _call does: its own bound event (prompt file and
    hash, role config, what was sent). Returns (texts, stop_reason, call_error); never raises."""
    prompt, prompt_sha = load_prompt(spec.prompt)
    trace.annotate(f"{bound.removesuffix('_bound')}_prompt_sha256", prompt_sha)
    trace.emit(bound, ROLE, {
        "prompt_file": str(spec.prompt.relative_to(ROOT)), "prompt_sha256": prompt_sha,
        "role_config": cfg.model_dump(), "max_round_trips": MAX_ROUND_TRIPS, **record})
    try:
        result = await call_model(role=ROLE, instructions=prompt,
                                  input_items=[{"role": "user", "content": content}], tools=[],
                                  handlers={}, trace=trace, max_round_trips=MAX_ROUND_TRIPS,
                                  text_format=spec.text_format, config=cfg)
    except BudgetExhausted:
        raise  # 8b (D1): the run's budget, never EditorInvalid
    except Exception as error:  # transient exhausted, or final: recorded by the caller
        return [], None, error
    return result.message_texts, result.stop_reason, None


def _parse_part(texts: list[str], call_error, model: type[BaseModel]):
    """H4 on one half: (parsed or None, errors)."""
    if call_error is not None:
        return None, [f"call failed: {call_error!r}"]
    try:
        return parse_editor_output(texts, model), []
    except EditorInvalid as error:
        return None, [error.args[0], *error.args[1]]


def _output_bytes(texts: list[str], parsed, stop_reason, call_error) -> dict[str, Any]:
    return {"message_texts": texts, "parsed": parsed.model_dump() if parsed else None,
            "stop_reason": stop_reason, "call_error": repr(call_error) if call_error else None}


async def call_ring_editor_split(trace: RunTrace, sent: str, input_sha: str,
                                 facts: dict[str, Any], would_reject: list[str],
                                 audit_config: RoleConfig | None = None,
                                 synthesis_config: RoleConfig | None = None,
                                 audit_from: Path | None = None) -> dict[str, Any]:
    """The split Editor on one frozen token-ring input (`sent`, already written to the trace).

    1. Audit: one call on `sent` (editor_audit_bound), written to editor_audit_output.json with
       its SHA-256; if it fails, recorded and raised, with no synthesis call. Or, with
       audit_from, no call: the source's audit bytes, verified (load_audit_from), copied as is.
    2. Synthesis: one user message, two input-text parts: `sent` unchanged, then the audit as
       serialise writes it; both parts' SHA-256 in editor_synthesis_bound. Parsed as SynthesisV1.
    3. Assembled into a RingEditorOutputV1 (output schema 1: the split is 6e's), every check
       run, written as editor_output.json with the editor_output event, exactly as the one call
       does. Raises EditorInvalid.
    """
    if audit_from is not None and audit_config is not None:
        raise ValueError("audit_from reuses an audit; an audit config would never be used")
    reused = load_audit_from(audit_from, input_sha) if audit_from is not None else None
    audit_cfg = audit_config or role_config(ROLE)
    synthesis_cfg = synthesis_config or role_config(ROLE)
    trace.emit("editor_split", ROLE, {
        "audit": reused["config"] if reused else audit_cfg.model_dump(),
        "synthesis": synthesis_cfg.model_dump(),
        "audit_from": reused["run_id"] if reused else None})

    if reused:  # no call: the source's bytes, already verified
        audit = reused["audit"]
        audit_file, audit_sha = trace.write_editor_audit_output(reused["bytes"])
        trace.emit("editor_audit_output", ROLE, {"file": audit_file, "sha256": audit_sha,
                                                 "valid": True, "reused_from": reused["run_id"]})
    else:
        texts, stop, call_error = await _split_call(
            trace, RING_AUDIT_SPEC, "editor_audit_bound", audit_cfg, sent,
            {"input_sha256": input_sha})
        audit, errors = _parse_part(texts, call_error, RingAudit)
        data = (json.dumps(_output_bytes(texts, audit, stop, call_error), indent=2,
                           ensure_ascii=False) + "\n").encode("utf-8")
        audit_file, audit_sha = trace.write_editor_audit_output(data)
        trace.emit("editor_audit_output", ROLE, {"file": audit_file, "sha256": audit_sha,
                                                 "valid": audit is not None, "reused_from": None})
        if audit is None:  # no synthesis on a failed audit
            trace.emit("editor_invalid", ROLE, {"stage": "audit", "errors": errors,
                                                "violations": []})
            raise EditorInvalid(f"Editor audit invalid: {len(errors)} error(s)") from call_error

    audit_text = serialise(audit.model_dump())
    parts = [sent, audit_text]  # the frozen input exactly as sent, then the audit
    texts, stop, call_error = await _split_call(
        trace, RING_SYNTHESIS_SPEC, "editor_synthesis_bound", synthesis_cfg,
        [{"type": "input_text", "text": part} for part in parts],
        {"input_sha256": input_sha, "audit_output_sha256": audit_sha,
         "parts_sha256": [_sha(part) for part in parts]})
    synthesis, errors = _parse_part(texts, call_error, SynthesisV1)
    out = RingEditorOutputV1(audit=audit, synthesis=synthesis) if synthesis is not None else None
    violations = check_ring_editor_output(out, facts, would_reject) if out is not None else []
    valid = out is not None and not violations

    out_file, out_sha = trace.write_editor_output(_output_bytes(texts, out, stop, call_error))
    trace.emit("editor_output", ROLE, {"file": out_file, "sha256": out_sha, "valid": valid,
                                       "parsed": out is not None})
    if not valid:
        trace.emit("editor_invalid", ROLE, {"stage": "synthesis", "errors": errors,
                                            "violations": violations})
        raise EditorInvalid(f"Editor output invalid: {len(errors)} error(s), "
                            f"{len(violations)} check violation(s)") from call_error
    trace.emit("editor_audit", ROLE, out.audit.model_dump())
    trace.emit("editor_synthesis", ROLE, out.synthesis.model_dump())
    trace.annotate("disposition", out.synthesis.disposition)
    return {"disposition": out.synthesis.disposition, "input_sha256": input_sha,
            "audit_output_sha256": audit_sha, "output_sha256": out_sha}
