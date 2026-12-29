"""The Detective's model pass (6f.3; Decisions L13, C4, H4).

One call per run, on prompts/detective_ledger4.md (frozen; ledger version 4, LEDGER_VERSION), over
the compiled input (choir.detective_input) with what each ring turn declared and what each figure was told
(ledger_input). The output has three parts: soft findings, how each bridge travelled,
and the claim ledger for the Editor's answer.

Parsing follows H4: exactly one output item validates, never repaired. call_model does the one
transport retry, and nothing more is retried. A failed or invalid call is recorded. It never
fails the run: the Detective is terminal and read-only (C4). The pass then reports
`status: failed` or `invalid`.

Checks register; they don't repair (check_detective_output). A finding or bridge that fails a
check stays in the raw output, is listed in `notices`, and is not counted. Model findings are
always graded `soft`: `hard` belongs to the deterministic layer alone.

The ledger (6f.3b). A quote is a claim when it is verbatim (at least 3 words) within any one string
of the answer object; a quote anchored nowhere is a notice and is not a claim. Every anchored item
is classified by code and kept.

7b.2: a ledger item also lists the supplied `facts` that carry it, and there are five statuses
(traced, declared, unsupported, pack_only, untraced). Code classifies each anchored item into six
classes (classify): those five, or inconsistent, with why. `declared` holds only where code
confirms that the figure declared insufficient_corpus_basis in some turn: from the turns' own
status (`insufficient`, choir.detective_input.insufficient_turns), never from the presence of the
insufficiency fields, which a grounded turn may fill too (10d). Groundedness =
(traced + declared) / all six classes, so a malformed item can lower it, never raise it.

All of that is ledger version 2, which every run used until P10-I. In version 3 an
item names several figures and the turns it rests on; `synthesis` and `debate` are classes of their
own, counted beside Groundedness and never in it. Its two ratios are not comparable. Findings, bridges,
parsing and anchoring are the same code for both. A section says which it is in `ledger_version`; one
that does not is version 2. Version 2 stays, on prompts/detective.md, for the tests that compare the two
and for stored outputs; nothing stored is classified again.

Version 4 (P10-J) is version 3 with one more thing shown: what each figure was `told` before it began, on
prompts/detective_ledger4.md. Its output, classes, checks and Groundedness are version 3's own code. It is
what a run uses now: its live test (scripts.ledger_test --told) adopted it.

With a document (V2.1) prompts/document_detective.md follows version 4's: `misread_document` is a kind of
finding, a ledger item's `facts` may name places in the document, and a place carries a claim for a figure
whose points name it.
"""

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Collection, Literal, NamedTuple, get_args

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.detective_input import (SCHEMA_VERSION, check_forbidden, compile_detective_input,
                                   flatten_said, serialise, told_of)
from choir.editor import _drift, _enum, _obj
from choir.ring import QUOTE_MIN_WORDS, anchor_valid, normalise
from core.config import role_config
from core.llm import BudgetExhausted, call_model
from document.carry import after

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "prompts" / "detective.md"
ROLE = "detective"
MAX_ROUND_TRIPS = 1
GRADE = "soft"
GROUNDEDNESS_METHOD = ("Claims split and verdicts given by a model; the Editor and the Detective "
                       "are one model, so a confirmed verdict is one judgement read twice. An "
                       "item the checks find inconsistent counts as not traced: a malformed item "
                       "can lower this ratio, never raise it. A declared item (a statement of "
                       "what a figure's writings do not show) counts as grounded only where code "
                       "confirms that the figure itself declared insufficient corpus basis in a "
                       "turn. A pack_only item (a supplied fact no figure said) counts against "
                       "the ratio without being a fifth voice.")
# 6f.3b: four; 7b.2: six. Grounded: traced and declared.
CLASSES = ("traced", "declared", "unsupported", "pack_only", "untraced", "inconsistent")
COMPARISON_LABEL = ("a weak signal: the Editor's audit and the Detective are one model, so "
                    "agreement is one judgement read twice")

Kind = Literal["modern_knowledge", "own_biography", "panel_knowledge"]
Confidence = Literal["low", "medium"]
UsedAs = Literal["term", "argument", "not_used"]
Status = Literal["traced", "declared", "unsupported", "pack_only", "untraced"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TurnRef(_Model):
    figure_id: str
    round: int


class Finding(_Model):
    turn: TurnRef
    quote: str
    reason: str
    kind: Kind
    confidence: Confidence


class BridgeUse(_Model):
    figure_id: str
    round: int
    number: int
    reason: str
    used_as: UsedAs
    quote: str | None


class LedgerItem(_Model):
    quote: str
    figure_id: str | None
    passages: list[str]
    facts: list[str]  # 7b.2: supplied facts, by id
    reason: str
    status: Status


class DetectiveOutput(_Model):
    findings: list[Finding]
    bridges: list[BridgeUse]
    ledger: list[LedgerItem]


_S = {"type": "string"}
_INT = {"type": "integer"}
DETECTIVE_FORMAT = {
    "type": "json_schema",
    "name": "detective_output",
    "strict": True,
    "schema": _obj({
        "findings": {"type": "array", "items": _obj({
            "turn": _obj({"figure_id": _S, "round": _INT}),
            "quote": _S, "reason": _S,
            "kind": _enum(Kind.__args__), "confidence": _enum(Confidence.__args__)})},
        "bridges": {"type": "array", "items": _obj({
            "figure_id": _S, "round": _INT, "number": _INT, "reason": _S,
            "used_as": _enum(UsedAs.__args__), "quote": {"type": ["string", "null"]}})},
        "ledger": {"type": "array", "items": _obj({
            "quote": _S, "figure_id": {"type": ["string", "null"]},
            "passages": {"type": "array", "items": _S},
            "facts": {"type": "array", "items": _S}, "reason": _S,
            "status": _enum(Status.__args__)})},
    }),
}
_drift(DETECTIVE_FORMAT["schema"], DetectiveOutput, skip=())


# ---------------------------------------------------------------- ledger version 3 (P10-I)

PROMPT_3 = ROOT / "prompts" / "detective_ledger3.md"
PROMPT_4 = ROOT / "prompts" / "detective_ledger4.md"  # P10-J: what each figure was told
Status3 = Literal["traced", "declared", "unsupported", "synthesis", "debate", "pack_only",
                  "untraced"]
CLASSES_3 = (*Status3.__args__, "inconsistent")
BESIDE_3 = ("synthesis", "debate")  # counted beside Groundedness, never in it
GROUNDEDNESS_METHOD_3 = ("Ledger version 3. Claims split and verdicts given by a model; code holds "
                         "each item to its status's terms, and one that does not meet them is "
                         "inconsistent. (traced + declared) over every class but synthesis and "
                         "debate, which are counted beside the ratio. A malformed item can lower "
                         "the ratio, never raise it. Code confirms that a declared item lists a "
                         "turn of each figure it names, not what that turn says.")


class LedgerItem3(_Model):
    quote: str
    figures: list[str]
    turns: list[TurnRef]
    passages: list[str]
    facts: list[str]
    reason: str
    status: Status3


class DetectiveOutput3(_Model):
    findings: list[Finding]
    bridges: list[BridgeUse]
    ledger: list[LedgerItem3]


_LIST = {"type": "array", "items": _S}
DETECTIVE_FORMAT_3 = {
    **DETECTIVE_FORMAT,
    "schema": _obj({
        **DETECTIVE_FORMAT["schema"]["properties"],
        "ledger": {"type": "array", "items": _obj({
            "quote": _S, "figures": _LIST,
            "turns": {"type": "array", "items": _obj({"figure_id": _S, "round": _INT})},
            "passages": _LIST, "facts": _LIST, "reason": _S,
            "status": _enum(Status3.__args__)})},
    }),
}
_drift(DETECTIVE_FORMAT_3["schema"], DetectiveOutput3, skip=())


# With a document (V2.1): a fourth kind of finding. The ledger is version 4's, and `facts` may name places.
DOCUMENT_ADDITION = "document_detective.md"
DocumentKind = Literal[Kind, "misread_document"]


class DocumentFinding(Finding):
    kind: DocumentKind


class DocumentDetectiveOutput(DetectiveOutput3):
    findings: list[DocumentFinding]


DOCUMENT_DETECTIVE_FORMAT = copy.deepcopy(DETECTIVE_FORMAT_3)
DOCUMENT_DETECTIVE_FORMAT["schema"]["properties"]["findings"]["items"]["properties"]["kind"] = _enum(
    get_args(DocumentKind))
_drift(DOCUMENT_DETECTIVE_FORMAT["schema"], DocumentDetectiveOutput, skip=())


class _Ledger(NamedTuple):
    """What differs between the ledger's versions in a call and in reading its output."""
    prompt: Path
    text_format: dict[str, Any]
    output: type[BaseModel]


LEDGER_VERSION = 4  # what a run uses


def _ledger(version: int, document: bool = False) -> _Ledger:
    if document:
        if version != LEDGER_VERSION:
            raise ValueError(f"a run with a document is read in ledger version {LEDGER_VERSION} alone")
        return _Ledger(PROMPT_4, DOCUMENT_DETECTIVE_FORMAT, DocumentDetectiveOutput)
    if version == 2:
        return _Ledger(PROMPT, DETECTIVE_FORMAT, DetectiveOutput)
    if version == 3:
        return _Ledger(PROMPT_3, DETECTIVE_FORMAT_3, DetectiveOutput3)
    if version == 4:
        return _Ledger(PROMPT_4, DETECTIVE_FORMAT_3, DetectiveOutput3)
    raise ValueError(f"no ledger version {version!r}")


def declarations_of(run_dir: Path) -> dict[tuple[str, int], list[str]]:
    """(figure, round) → the turn's declarations as the figure gave them, for every ring turn."""
    events = [json.loads(line) for line in
              (Path(run_dir) / "events.jsonl").read_text(encoding="utf-8").splitlines()
              if line.strip()]
    return {(e["figure"], e["payload"]["round"]): list(e["payload"]["turn"]["declarations"])
            for e in events if e["type"] == "ring_turn"}


def with_declarations(input_bytes: bytes, declared: dict[tuple[str, int], list[str]]) -> bytes:
    """A compiled input as version 3 reads it: each ring turn's declarations, before `shown`, as
    the prompt lists them. A round 1 turn declared nothing and gains no key."""
    doc = json.loads(input_bytes)
    turns = []
    for t in doc["turns"]:
        if t["round"] > 1:
            said = declared[(t["figure_id"], t["round"])]  # a ring turn without any raises
            t = {**{k: v for k, v in t.items() if k != "shown"}, "declarations": said,
                 "shown": t["shown"]}
        turns.append(t)
    doc["turns"] = turns
    check_forbidden(doc)
    return serialise(doc)


def with_told(input_bytes: bytes, told: dict[str, dict[str, Any] | None]) -> bytes:
    """An input as version 4 reads it: what each figure was told, last in its block."""
    doc = json.loads(input_bytes)
    doc["figures"] = [{**f, "told": told[f["figure_id"]]} for f in doc["figures"]]
    check_forbidden(doc)
    return serialise(doc)


def ledger_input(run_dir: Path, upto_seq: int | None = None, schema: int = SCHEMA_VERSION,
                 ledger_version: int = LEDGER_VERSION) -> bytes:
    """What the Detective reads of a run in a ledger version: its compiled input (2), with the
    declarations (3), and with what each figure was told (4)."""
    data = compile_detective_input(run_dir, upto_seq, schema)
    if ledger_version >= 3:
        data = with_declarations(data, declarations_of(run_dir))
    if ledger_version >= 4:
        data = with_told(data, told_of(run_dir, upto_seq))
    return data


class DetectiveInvalid(Exception):
    pass


def load_prompt(path: Path | None = None) -> tuple[str, str]:
    text = (path or PROMPT).read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_detective_output(message_texts: list[str],
                           output: type[BaseModel] = DetectiveOutput) -> BaseModel:
    """H4: exactly one message item must validate. Never repaired."""
    valid, errors = [], []
    for text in message_texts:
        try:
            valid.append(output.model_validate_json(text))
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        raise DetectiveInvalid(f"H4: {len(valid)} of {len(message_texts)} message item(s) "
                               f"validated; exactly 1 required", errors)
    return valid[0]


def load_stored_output_texts(message_texts: list[str]) -> list[str]:
    """Stored Detective message texts, read for a re-score (7b.2): an output from before 7b.2 has
    no `facts` on its ledger items, by definition none, so each gets `facts: []`. Only an output
    whose ledger has no `facts` key at all is filled; one where every item has it passes
    unchanged; a mixed one is refused. A text that is not a JSON object passes unchanged, for the
    parser to judge. Used only on stored outputs (scripts.detective_plants --rescore), never by
    the live parser, which stays strict."""
    out = []
    for text in message_texts:
        try:
            obj = json.loads(text)
        except ValueError:
            out.append(text)
            continue
        ledger = obj.get("ledger") if isinstance(obj, dict) else None
        items = [x for x in ledger if isinstance(x, dict)] if isinstance(ledger, list) else []
        has = [("facts" in x) for x in items]
        if all(has):
            out.append(text)
            continue
        if any(has):
            raise ValueError(f"a stored Detective output with `facts` on {sum(has)} of "
                             f"{len(has)} ledger items: mixed, refused")
        obj["ledger"] = [_with_facts(x) if isinstance(x, dict) else x for x in ledger]
        out.append(json.dumps(obj, ensure_ascii=False))
    return out


def _with_facts(item: dict[str, Any]) -> dict[str, Any]:
    """The item with `facts: []` after `passages`, where LedgerItem puts it."""
    out: dict[str, Any] = {}
    for key, value in item.items():
        out[key] = value
        if key == "passages":
            out["facts"] = []
    out.setdefault("facts", [])
    return out


def anchored(quote: str | None, fields: list[str]) -> bool:
    """A quote copied from one field (never across two), after ring.normalise, of at least
    QUOTE_MIN_WORDS words and with no maximum (owner, 6f.3). Bridge and ledger quotes use this;
    findings use anchor_valid (3–40)."""
    if not quote:
        return False
    q = normalise(quote)
    if len(q.split()) < QUOTE_MIN_WORDS:
        return False
    return any(q in normalise(f) for f in fields)


def check_detective_output(out: DetectiveOutput | DetectiveOutput3, doc: dict[str, Any],
                           insufficient: Collection[tuple[str, int]],
                           ledger_version: int = 2) -> dict[str, Any]:
    """{findings, bridges, ledger: valid items (dicts), notices: [{part, index, reason}]}.
    insufficient: the (figure, round) turns whose status is insufficient_corpus_basis, which the
    document does not say."""
    turns = {(t["figure_id"], t["round"]): flatten_said(t["said"]) for t in doc["turns"]}
    by_figure: dict[str, list[str]] = {}
    for t in doc["turns"]:
        by_figure.setdefault(t["figure_id"], []).extend(flatten_said(t["said"]))
    own: dict[str, str] = {}  # V2.1: the document's places, which a figure's points name
    if "document" in doc:
        from document.read import places
        own = places(doc["document"])
    cited_and_opened, facts_cited, declared = {}, {}, {}
    for f in doc["figures"]:
        fid = f["figure_id"]
        mine = [t for t in doc["turns"] if t["figure_id"] == fid]
        points = [p for t in mine for p in t.get("points", [])]
        cited = {p for t in mine for p in t["cited"]} | {p for x in points for p in x["passages"]}
        opened = {p["passage_id"] for p in f["passages_opened"]}
        cited_and_opened[fid] = cited & opened
        facts_cited[fid] = {x for t in mine for x in t.get("cited_facts", [])}  # none at schema 1
        facts_cited[fid] |= {x["place"] for x in points if x["place"] in own}
        declared[fid] = any((fid, t["round"]) in insufficient for t in mine)
    facts = doc.get("facts") or {}  # 7c: the pack's ids and any appended ones, one union
    fact_ids = [*facts.get("fact_ids", []), *((facts.get("appended") or {}).get("fact_ids", [])),
                *own]
    listed = [(f["figure_id"], e["round"], e["number"])
              for f in doc["figures"] for e in f["explanations"]]
    answer_strings = list(_strings(doc["answer"])) if doc.get("answer") else []

    notices: list[dict[str, Any]] = []

    def notice(part, index, reason):
        notices.append({"part": part, "index": index, "reason": reason})

    findings = []
    for i, f in enumerate(out.findings):
        key = (f.turn.figure_id, f.turn.round)
        if key not in turns:
            notice("findings", i, f"no turn {key[0]} round {key[1]}")
        elif not anchor_valid(f.quote, turns[key]):
            notice("findings", i, "quote not anchored in that turn's said fields (3–40 words, "
                                  "verbatim, one field)")
        else:
            findings.append({**f.model_dump(), "grade": GRADE})

    bridges = []
    seen: dict[tuple, list[int]] = {}
    for i, b in enumerate(out.bridges):
        seen.setdefault((b.figure_id, b.round, b.number), []).append(i)
    for key in listed:
        if key not in seen:
            notice("bridges", None, f"bridge {key[0]} round {key[1]} number {key[2]} missing")
    for key, idxs in seen.items():
        if key not in listed:
            for i in idxs:
                notice("bridges", i, f"bridge {key[0]} round {key[1]} number {key[2]} "
                                     "is not in the input")
            continue
        if len(idxs) > 1:
            for i in idxs:
                notice("bridges", i, f"bridge {key[0]} round {key[1]} number {key[2]} "
                                     f"appears {len(idxs)} times")
            continue
        i = idxs[0]
        b = out.bridges[i]
        if b.used_as == "not_used":
            if b.quote is not None:
                notice("bridges", i, "not_used with a quote")
                continue
        elif not anchored(b.quote, by_figure.get(b.figure_id, [])):
            notice("bridges", i, f"used_as {b.used_as}: quote not anchored in a turn of "
                                 f"{b.figure_id}")
            continue
        bridges.append(b.model_dump())

    # The ledger (6f.3b). A quote anchored in no one string of the answer object is not a claim:
    # a notice, outside the denominator. Every anchored item is classified, never dropped.
    ledger = []
    for i, item in enumerate(out.ledger):
        if not answer_strings:
            notice("ledger", i, "no answer in the input")
            continue
        if not anchored(item.quote, answer_strings):
            notice("ledger", i, "quote not anchored in any one string of the answer (verbatim, "
                                f"at least {QUOTE_MIN_WORDS} words)")
            continue
        cls, why = (classify_3(item, cited_and_opened, facts_cited, set(turns), fact_ids, own)
                    if ledger_version >= 3 else
                    classify(item, cited_and_opened, facts_cited, declared, fact_ids))
        ledger.append({**item.model_dump(), "class": cls, "inconsistent_reason": why})

    return {"findings": findings, "bridges": bridges, "ledger": ledger, "notices": notices}


def _strings(value):
    """Every string leaf of a JSON value, in order."""
    if isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, str):
        yield value


def classify(item: LedgerItem, cited_and_opened: dict[str, set[str]],
             facts_cited: dict[str, set[str]], declared: dict[str, bool],
             fact_ids: list[str]) -> tuple[str, str | None]:
    """(class, reason), from what the item lists and what the run shows (7b.2):

        figure set, not in the run                    inconsistent
        figure set: a passage it did not cite and open; a fact not in the pack's fact_ids
        (even one the figure cited); a fact it did not cite (any turn)
                                                      inconsistent
        figure null: any passage; any fact not in the pack's fact_ids
                                                      inconsistent
        figure + passages or facts                    traced
        figure + nothing                              declared, if the model said declared and
                                                      the figure declared insufficient_corpus_basis
                                                      in some turn (said declared without that:
                                                      inconsistent); otherwise unsupported
        no figure + facts                             pack_only
        no figure + nothing                           untraced

    and a model status that is not the shape is inconsistent. The class is code's; the model's
    status is kept."""
    fid, passages, facts = item.figure_id, item.passages, item.facts
    if fid is not None and fid not in cited_and_opened:
        return "inconsistent", f"{fid} is not a figure in this run"
    if fid is not None:
        outside = [p for p in passages if p not in cited_and_opened[fid]]
        if outside:
            return "inconsistent", f"passages not both cited and opened by {fid}: {outside}"
        not_in_pack = [x for x in facts if x not in fact_ids]
        if not_in_pack:
            return "inconsistent", "; ".join(f"fact {x} is not in the pack" for x in not_in_pack)
        uncited = [x for x in facts if x not in facts_cited.get(fid, set())]
        if uncited:
            return "inconsistent", f"facts not cited by {fid}: {uncited}"
    else:
        if passages:
            return "inconsistent", "passages listed with no figure"
        not_in_pack = [x for x in facts if x not in fact_ids]
        if not_in_pack:
            return "inconsistent", "; ".join(f"fact {x} is not in the pack" for x in not_in_pack)
    if fid is not None:
        if passages or facts:
            shape = "traced"
        elif item.status == "declared":
            if not declared.get(fid, False):
                return "inconsistent", (f"status declared but {fid} never declared "
                                        "insufficient_corpus_basis")
            shape = "declared"
        else:
            shape = "unsupported"
    else:
        shape = "pack_only" if facts else "untraced"
    if shape != item.status:
        return "inconsistent", (f"status {item.status} but the item's shape is {shape} "
                                f"(figure {'set' if fid else 'null'}, {len(passages)} passage(s), "
                                f"{len(facts)} fact(s))")
    return shape, None


def classify_3(item: LedgerItem3, cited_and_opened: dict[str, set[str]],
               facts_cited: dict[str, set[str]], turns: Collection[tuple[str, int]],
               fact_ids: list[str], places: Collection[str] = ()) -> tuple[str, str | None]:
    """(class, reason) in ledger version 3: the item's own status when it meets that status's
    terms, else inconsistent.

        every status  each listed turn is in the run
        traced        at least one figure, all in the run; each has a listed passage it cited and
                      opened, or a listed fact it cited; every listed passage was cited and
                      opened by one of them
        declared      at least one figure, each with a listed turn of its own
        unsupported   at least one figure, all in the run
        synthesis     no figures; listed turns by at least two figures
        debate        at least one listed turn
        pack_only     no figures; at least one fact, all in the pack
        untraced      no terms of its own

    What a status's terms do not name is kept on the item and not judged. With a document (V2.1), traced also needs
    no figure where its facts are all `places` in it: a true statement of what the document says."""
    figures = list(dict.fromkeys(item.figures))
    listed = [(t.figure_id, t.round) for t in item.turns]
    status = item.status

    def bad(reason: str) -> tuple[str, str]:
        return "inconsistent", f"status {status}: {reason}"

    missing = [t for t in listed if t not in turns]
    if missing:
        return bad(f"turns not in this run: {missing}")
    if status == "traced" and not figures and item.facts and set(item.facts) <= set(places):
        return status, None
    if status in ("traced", "declared", "unsupported"):
        if not figures:
            return bad("no figure named")
        outside = [f for f in figures if f not in cited_and_opened]
        if outside:
            return bad(f"not figures in this run: {outside}")
    if status in ("synthesis", "pack_only") and figures:
        return bad(f"credited to {figures}")

    if status == "traced":
        bare = [f for f in figures if not (set(item.passages) & cited_and_opened[f]
                                           or set(item.facts) & facts_cited[f])]
        if bare:
            return bad(f"no listed passage or fact carries it for {bare}")
        strays = [p for p in item.passages if not any(p in cited_and_opened[f] for f in figures)]
        if strays:
            return bad(f"passages none of {figures} both cited and opened: {strays}")
    elif status == "declared":
        silent = [f for f in figures if f not in {fid for fid, _ in listed}]
        if silent:
            return bad(f"no listed turn by {silent}")
    elif status == "synthesis" and len({fid for fid, _ in listed}) < 2:
        return bad("needs listed turns by at least two figures")
    elif status == "debate" and not listed:
        return bad("no turn listed")
    elif status == "pack_only":
        not_in_pack = [x for x in item.facts if x not in fact_ids]
        if not item.facts or not_in_pack:
            return bad(f"facts not in the pack: {not_in_pack}" if item.facts else "no fact listed")
    return status, None


def groundedness_3(checked: dict[str, Any], doc: dict[str, Any],
                   unanchored: int) -> dict[str, Any]:
    """(traced + declared) over every class but synthesis and debate, which are counted beside it.
    Null when the answer is null or nothing is left to divide by."""
    counts = {c: sum(1 for item in checked["ledger"] if item["class"] == c) for c in CLASSES_3}
    counted = sum(n for c, n in counts.items() if c not in BESIDE_3)
    ratio = (None if doc.get("answer") is None or counted == 0
             else (counts["traced"] + counts["declared"]) / counted)
    return {"ratio": None if ratio is None else round(ratio, 6), **counts, "counted": counted,
            "anchored": sum(counts.values()), "unanchored": unanchored,
            "method": GROUNDEDNESS_METHOD_3}


def groundedness(checked: dict[str, Any], doc: dict[str, Any], unanchored: int) -> dict[str, Any]:
    """(traced + declared) / all six classes, over anchored ledger items (7b.2); unanchored
    quotes are not claims and stand outside. Null when the answer is null or no item is
    anchored."""
    counts = {c: sum(1 for item in checked["ledger"] if item["class"] == c) for c in CLASSES}
    total = sum(counts.values())
    grounded = counts["traced"] + counts["declared"]
    ratio = None if doc.get("answer") is None or total == 0 else grounded / total
    return {"ratio": None if ratio is None else round(ratio, 6), **counts,
            "anchored": total, "unanchored": unanchored, "method": GROUNDEDNESS_METHOD}


def comparison(doc: dict[str, Any], editor_audit: dict[str, Any] | None,
               findings: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Per figure: the Editor audit's modern_knowledge count beside the Detective's valid
    modern_knowledge findings. Code only; labelled a weak signal."""
    editor = ({f["figure_id"]: len(f["modern_knowledge"]) for f in editor_audit["figures"]}
              if editor_audit else {})
    return {"label": COMPARISON_LABEL, "figures": {
        f["figure_id"]: {
            "editor_modern_knowledge": editor.get(f["figure_id"]),
            "detective_modern_knowledge": (None if findings is None else sum(
                1 for x in findings if x["kind"] == "modern_knowledge"
                and x["turn"]["figure_id"] == f["figure_id"]))}
        for f in doc["figures"]}}


def editor_audit(run_dir: Path) -> dict[str, Any] | None:
    """The Editor's audit from a trace's editor_output.json, when the output is valid. Read here,
    after the call, for the comparison only: never part of the Detective's input."""
    run_dir = Path(run_dir)
    path = run_dir / "editor_output.json"
    events = [json.loads(line) for line in
              (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    outputs = [e["payload"] for e in events if e["type"] == "editor_output"]
    if not path.is_file() or len(outputs) != 1 or not outputs[0].get("valid"):
        return None
    parsed = json.loads(path.read_text(encoding="utf-8"))["parsed"]
    return parsed["audit"] if parsed else None


def with_comparison(section: dict[str, Any], doc: dict[str, Any],
                    run_dir: Path) -> dict[str, Any]:
    """The pass's section with the code-only comparison added, when the pass ran."""
    if section.get("status") != "ok":
        return section
    findings = [f for fs in section["soft_findings_by_turn"].values() for f in fs]
    return {**section, "comparison": comparison(doc, editor_audit(run_dir), findings)}


async def run_model_pass(trace, input_bytes: bytes, insufficient: Collection[tuple[str, int]],
                         call=call_model,
                         ledger_version: int = LEDGER_VERSION) -> dict[str, Any]:
    """One Detective call on a compiled input. Never raises for a model failure: the result's
    status is ok, invalid or failed. `insufficient` is for the checks on the output
    (check_detective_output); it is not sent. `trace` receives the bound event, the call's own
    events and raw files, and the output record. The input is the one
    ledger_input gives for the same `ledger_version`."""
    doc = json.loads(input_bytes)
    ledger = _ledger(ledger_version, "document" in doc)
    marked = {} if ledger_version == 2 else {"ledger_version": ledger_version}
    input_sha = hashlib.sha256(input_bytes).hexdigest()
    cfg = role_config(ROLE)
    prompt, prompt_sha = load_prompt(ledger.prompt)
    added, sent_sha = {}, prompt_sha
    if "document" in doc:  # V2.1: the section names the prompt as sent, which no catch rate was measured on
        prompt, files = after(prompt, DOCUMENT_ADDITION)
        added, sent_sha = {"document_prompt": files}, hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    trace.emit("detective_bound", ROLE, {
        "prompt_file": str(ledger.prompt.relative_to(ROOT)), "prompt_sha256": prompt_sha,
        "role_config": cfg.model_dump(), "max_round_trips": MAX_ROUND_TRIPS,
        "input_sha256": input_sha, **marked, **added})
    base = {"input_sha256": input_sha, "prompt_sha256": sent_sha,
            "role_config": cfg.model_dump(), **marked, **added}

    result, call_error = None, None
    try:
        result = await call(role=ROLE, instructions=prompt,
                            input_items=[{"role": "user", "content": input_bytes.decode("utf-8")}],
                            tools=[], handlers={}, trace=trace, max_round_trips=MAX_ROUND_TRIPS,
                            text_format=ledger.text_format)
    except BudgetExhausted as error:
        # L13 (locked) and D1 (8b): the one place a budget stop does not stop the run. A Detective
        # failure never fails the run, so the pass is recorded failed, class budget_exhausted; the
        # deterministic report and convergence (no calls) still run, and the run completes.
        call_error = error
    except Exception as error:  # recorded; the run is not failed by its Detective (C4)
        call_error = error

    usage = None if result is None else {
        "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
        "reasoning_tokens": result.reasoning_tokens, "cost_usd": result.cost_usd}
    texts = result.message_texts if result else []
    raw = trace.write_raw("detective-output", {
        "message_texts": texts, "stop_reason": result.stop_reason if result else None,
        "call_error": repr(call_error) if call_error else None})

    if call_error is not None:
        budget = {"class": "budget_exhausted"} if isinstance(call_error, BudgetExhausted) else {}
        trace.emit("detective_output", ROLE, {"status": "failed", "raw_file": raw,
                                              "error": repr(call_error), **budget})
        return {"status": "failed", **budget, **base, "error": repr(call_error), "usage": usage}
    section = section_from_output(texts, doc, base, usage, insufficient, ledger_version)
    if section["status"] == "invalid":
        trace.emit("detective_output", ROLE, {"status": "invalid", "raw_file": raw,
                                              "errors": section["errors"]})
        return section
    trace.emit("detective_output", ROLE, {
        "status": "ok", "raw_file": raw, "soft_count": section["soft_count"],
        "notices": len(section["notices"]), "groundedness": section["groundedness"]["ratio"],
        **({**marked, "classes": {c: section["groundedness"][c] for c in CLASSES_3}}
           if marked else {})})
    return section


def section_from_output(texts: list[str], doc: dict[str, Any], base: dict[str, Any],
                        usage: dict[str, Any] | None,
                        insufficient: Collection[tuple[str, int]],
                        ledger_version: int = 2) -> dict[str, Any]:
    """The checked section from a call's message texts: parse (H4), check, Groundedness. Pure,
    so a live pass and a re-score (scripts.detective_plants --rescore) are one code path."""
    try:
        parsed = parse_detective_output(texts, _ledger(ledger_version, "document" in doc).output)
    except DetectiveInvalid as error:
        return {"status": "invalid", **base, "errors": [error.args[0], *error.args[1]],
                "usage": usage}
    checked = check_detective_output(parsed, doc, insufficient, ledger_version)
    unanchored = sum(1 for n in checked["notices"] if n["part"] == "ledger")
    by_turn: dict[str, list[dict[str, Any]]] = {}
    for f in checked["findings"]:
        by_turn.setdefault(f"{f['turn']['figure_id']}:{f['turn']['round']}", []).append(f)
    return {
        "status": "ok", **base,
        "soft_findings_by_turn": by_turn,
        "soft_count": len(checked["findings"]),
        "bridges": checked["bridges"],
        "ledger": checked["ledger"],
        "notices": checked["notices"],
        "groundedness": (groundedness_3 if ledger_version >= 3 else groundedness)(
            checked, doc, unanchored),
        "usage": usage,
    }
