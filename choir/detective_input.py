"""The Detective's input (6f.3; Decisions L13): compiled by code from a frozen trace and the local
corpora. It is deterministic and hashed.

    compile_detective_input(run_dir) -> bytes

The document holds exactly what prompts/detective.md describes, in that order:

    question   the canonical question only
    document   (V2.1) only when the question came with one: its text, exactly as every figure saw it; each
               turn then holds the figure's `points` too, and `said` their texts
    facts      (schema 2, 7b.2) the pack's view text exactly as the figures saw it, and its fact
               ids; null without a pack (trace_facts). Schema 3 (7c) adds `appended`: the facts
               the token-ring intervention added ({after_round, view_text, fact_ids}, from
               substrate_changed), or null
    figures    cast order: figure_id, name, lived, horizon_year (Horizon profile); works, period
               (Manifest); passages_opened (every passage opened in any turn, once, first-opened
               order, full text from corpora/<figure>/data/chunks.jsonl); explanations (every
               bridge received: round, number, concept, explanation, left_out)
    turns      round, then seat (hub-and-spoke: round 1, no seats): figure_id, round, seat, said
               (said fields by name), opened, cited, cited_facts (schema 2), facts_version
               (schema 3: 2 for a turn that received appended facts, else 1), explanations_held
               ([round, number]), shown ([round, seat] of earlier turns shown); failed turns are
               absent, named in `failed`
    answer     the Editor's synthesis: answer, convergence, unresolved, historical_citations,
               modern_references, and (schema 2) fact_references; null without a valid Editor
               output. An Editor output of schema 1 predates fact references: it had none
    provenance the source events.jsonl SHA-256 and each chunks file's SHA-256

Never in it: the Editor's audit, the answer criterion, the Host's scoring or cast reasoning, any
reconciliation or deterministic Detective finding, search queries or candidates, prompts, or the
asker's view; nothing of the pack but its view text and fact ids (no URL, extract, tier_reason,
rejected claim or corroboration). FORBIDDEN_KEYS is checked on every compile.

Schema 1 (6f.3) and schema 2 (7b.2) are still compiled on request, byte for byte as before, so
that a model pass that read an older input can still be verified against its run
(choir.scorecard). The pre-panel pack is the fact_pack without `stage` (7c): the intervention's
carries stage "intervention" and is reached only through substrate_changed.

Known limit (7c): prompts/detective.md, frozen, says the supplied facts reach the figures "from
their first turn". Appended facts reach them only from the round after the intervention; a turn's
facts_version says which it had, but the prompt does not explain it.
Stored turns are read through choir.ring_turn.load_stored_turn.

What each figure was told (told_of, P10-J) is no part of this document: ledger version 4 adds it, as
version 3 adds the declarations (choir.detective_model.ledger_input).

Serialised as the Editor's input is (choir.editor.serialise): two-space indent, UTF-8, keys in
the order built, so the order the prompt describes survives.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from choir.contribution import Contribution
from choir.detective import (ANSWERED, cast_of, events_prefix, load_ring, segment_turns,
                             topology_of, turn_status)
from choir.editor import serialise as editor_serialise
from choir.ring_turn import RingTurn, load_stored_turn
from host.cast import load_roster
from research.factpack import FactPack, fact_ids as pack_fact_ids

ROOT = Path(__file__).resolve().parent.parent
CORPORA = ROOT / "corpora"
DOSSIERS = ROOT / "dossiers"
HORIZON_PROFILES = ROOT / "horizons" / "profiles"
SCHEMA_VERSION = 3  # 2: facts, cited_facts, fact_references, fact_supports (7b.2). 3: appended,
#                    facts_version (7c)
ANSWER_FIELDS = ("answer", "convergence", "unresolved", "historical_citations",
                 "modern_references", "fact_references")
ANSWER_FIELDS_V1 = ANSWER_FIELDS[:-1]

# Keys that would hand the Detective a conclusion, or something it must not see.
FORBIDDEN_KEYS = {
    "audit", "modern_knowledge", "evidence", "answer_class", "declaration_fit", "gate_check",
    "answer_criterion", "criterion", "scoring", "units", "candidate_assessments",
    "archetype_relevance", "question_fit", "corpus_suitability", "panel_diversity", "rationale",
    "horizon_reconciliation", "reconciliation", "hits", "unbridged", "channels", "uptake",
    "bridges_unused", "horizon_gaps", "signals", "hard", "findings", "notices",
    "search_queries", "queries", "candidates", "lexical_rank", "semantic_rank", "rrf_score",
    "instructions", "prompt", "prompt_sha256", "view", "user_response", "original_question",
    # 7b.2: the pack reaches the Detective as its view text and fact ids only
    "url", "extract", "tier_reason", "rejected", "corroborated_by",
}


class ForbiddenKey(ValueError):
    pass


class ToldRefused(ValueError):
    """What a figure was told cannot be shown: its dossier is not the one the run gave it."""


def all_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from all_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from all_keys(v)


def check_forbidden(doc: dict[str, Any]) -> None:
    leaked = sorted(set(all_keys(doc)) & FORBIDDEN_KEYS)
    if leaked:
        raise ForbiddenKey(f"forbidden keys in the Detective input: {leaked}")


def serialise(doc: dict[str, Any]) -> bytes:
    return editor_serialise(doc).encode("utf-8")


def said_named(turn: Contribution | RingTurn) -> dict[str, Any]:
    """The said fields by name: the same strings ring.said_fields reads, in its order, blanks
    dropped as it drops them. flatten_said(said_named(t)) == said_fields(t)."""
    def keep(s):
        return s if s.strip() else None
    out: dict[str, Any] = {"position": keep(turn.position), "reasoning": keep(turn.reasoning),
                           "extrapolation": [e for e in turn.extrapolation if e.strip()]}
    if hasattr(turn, "points"):  # with a document (V2.1)
        out["points"] = [p.point for p in turn.points if p.point.strip()]
    if turn.insufficiency is not None:
        out["looked_for"] = keep(turn.insufficiency.looked_for)
        out["not_found"] = keep(turn.insufficiency.not_found)
    out["citation_supports"] = [c.supports for c in turn.citations if c.supports.strip()]
    out["fact_supports"] = [c.supports for c in turn.fact_citations if c.supports.strip()]
    if isinstance(turn, RingTurn):
        if turn.answer is not None:
            out["answer"] = keep(turn.answer.text)
        if turn.question is not None:
            out["question"] = keep(turn.question.text)
        out["challenges"] = [c.claim for c in turn.challenges if c.claim.strip()]
    return {k: v for k, v in out.items() if v is not None}


def insufficient_turns(run_dir: Path, upto_seq: int | None = None) -> set[tuple[str, int]]:
    """(figure, round) of every turn whose status is insufficient_corpus_basis, from the same
    events the input is compiled from. The compiled input does not carry a turn's status, and from
    10d a grounded turn may fill the insufficiency fields too, so this goes beside the input to
    the checks on the model's output; the model never sees it."""
    events, _, _ = events_prefix(Path(run_dir), upto_seq)
    out = set()
    for t in segment_turns(events, topology_of(events, load_ring(Path(run_dir)))):
        for e in t["events"]:
            said = e["payload"].get({"contribution": "contribution", "ring_turn": "turn"}
                                    .get(e["type"], ""))
            if said and said["status"] == "insufficient_corpus_basis":
                out.add((t["figure"], t["round"] if t["round"] is not None else 1))
    return out


def flatten_said(said: dict[str, Any]) -> list[str]:
    """said_named's strings, in order: the fields a quote may be anchored in (one, never two)."""
    out: list[str] = []
    for value in said.values():
        out += value if isinstance(value, list) else [value]
    return out


def _chunks(figure_id: str) -> tuple[dict[str, dict[str, Any]], str]:
    path = CORPORA / figure_id / "data" / "chunks.jsonl"
    data = path.read_bytes()
    chunks = {}
    for line in data.decode("utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            chunks[c["chunk_id"]] = c
    return chunks, hashlib.sha256(data).hexdigest()


def told_of(run_dir: Path, upto_seq: int | None = None) -> dict[str, dict[str, Any] | None]:
    """figure → what its instructions told it before it began (P10-J; ledger version 4): its Manifest's
    edition and reading rule, and its dossier's block, or None where there is none of the three.

    The block is the one whose hash the run's own dossier_arm event recorded, or this raises. No event (a
    run from before dossiers), or none for this figure: notes is null, and no dossier is read."""
    events, _, _ = events_prefix(Path(run_dir), upto_seq)
    recorded = next((e["payload"]["dossiers"] for e in events if e["type"] == "dossier_arm"), {})
    out: dict[str, dict[str, Any] | None] = {}
    for fid in cast_of(events, load_ring(Path(run_dir))):
        manifest = json.loads((CORPORA / fid / "manifest.json").read_text(encoding="utf-8"))
        notes = None
        if recorded.get(fid) is not None:
            notes = json.loads((DOSSIERS / f"{fid}.json").read_text(encoding="utf-8"))["block"]
            now = hashlib.sha256(notes.encode("utf-8")).hexdigest()
            if now != recorded[fid]:
                raise ToldRefused(f"{fid}: the run gave it dossier block {recorded[fid][:12]}…, and "
                                  f"dossiers/{fid}.json now holds {now[:12]}…")
        told = {"edition": manifest.get("prompt_edition") or None,
                "reading_rule": manifest.get("reading_rule") or None, "notes": notes}
        out[fid] = told if any(told.values()) else None
    return out


def _editor_answer(run_dir: Path, events: list[dict[str, Any]],
                   schema: int) -> dict[str, Any] | None:
    outputs = [e["payload"] for e in events if e["type"] == "editor_output"]
    path = run_dir / "editor_output.json"
    if len(outputs) != 1 or not outputs[0].get("valid") or not path.is_file():
        return None
    parsed = json.loads(path.read_text(encoding="utf-8"))["parsed"]
    if parsed is None:
        return None
    synthesis = parsed["synthesis"]
    if schema == 1:
        return {k: synthesis[k] for k in ANSWER_FIELDS_V1}
    if parsed.get("schema_version") == 1:  # an output from before fact references had none
        if "fact_references" in synthesis:
            raise ValueError("an Editor output of schema 1 cannot carry fact_references")
        synthesis = {**synthesis, "fact_references": []}
    return {k: synthesis[k] for k in ANSWER_FIELDS}


def trace_facts(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The facts block, from the trace (7b.2): the view text as choir_input recorded it, and the
    fact ids recorded beside it. A 7b.1 choir_input has no fact ids: they are derived by code
    (research.factpack.fact_ids) from the FactPack the Researcher recorded, once its SHA-256 is
    the pack_sha256 the choir_input names. Never parsed from the view text. None: no pack.
    The recorded pack is a pre-panel one (no `stage`; 7c), chosen by its hash, never by
    position: a correction can leave two."""
    pack = next(e["payload"] for e in events if e["type"] == "choir_input").get("fact_pack")
    if pack is None:
        return None
    ids = pack.get("fact_ids")
    if ids is None:
        shas = []
        for e in events:
            if e["type"] != "fact_pack" or "stage" in e["payload"]:
                continue
            recorded = FactPack.model_validate(e["payload"]["pack"])
            shas.append(hashlib.sha256(recorded.model_dump_json().encode("utf-8")).hexdigest())
            if shas[-1] == pack["pack_sha256"]:
                ids = pack_fact_ids(recorded)
                break
        if ids is None:
            raise ValueError(f"no pre-panel FactPack hashes to the choir_input's pack_sha256 "
                             f"{pack['pack_sha256']} (recorded: {shas})")
    return {"view_text": pack["view_text"], "fact_ids": list(ids)}


def trace_appended(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The facts the token-ring intervention appended (7c), from substrate_changed: after_round,
    view_text, fact_ids; None when the substrate never changed."""
    changed = [e["payload"] for e in events if e["type"] == "substrate_changed"]
    if not changed:
        return None
    a = changed[0]["appended_facts"]
    return {"after_round": a["after_round"], "view_text": a["view_text"],
            "fact_ids": list(a["fact_ids"])}


def facts_doc(events: list[dict[str, Any]], schema: int) -> dict[str, Any] | None:
    """The facts block at a schema: 2 as trace_facts gives it; 3 with `appended` (as the Editor's
    facts_block builds it: view_text null and no ids when only appended facts exist)."""
    pre = trace_facts(events)
    if schema == 2:
        return pre
    appended = trace_appended(events)
    if pre is None and appended is None:
        return None
    return {**(pre or {"view_text": None, "fact_ids": []}), "appended": appended}


def build_detective_input(run_dir: Path, upto_seq: int | None = None,
                          schema: int = SCHEMA_VERSION) -> dict[str, Any]:
    """upto_seq (6f.5): read events only up to this seq, as a live run's Detective step does,
    and record it, so the same input can be compiled again from the finished trace. Without it
    the whole file is read and the bytes are exactly as before 6f.5.

    schema: 2 (7b.2), or 1, exactly as before 7b.2 (no facts block, no cited_facts, no
    fact_supports, no fact_references), to verify a pass that read a schema 1 input; 2, exactly as
    before 7c (no appended, no facts_version)."""
    if schema not in (1, 2, 3):
        raise ValueError(f"no Detective input schema {schema}")
    run_dir = Path(run_dir)
    events, _, events_sha = events_prefix(run_dir, upto_seq)
    ring = load_ring(run_dir)
    topology = topology_of(events, ring)
    cast = cast_of(events, ring)
    names = {f.figure_id: f.name for f in load_roster()}
    choir_input = next(e["payload"] for e in events if e["type"] == "choir_input")
    question, document = choir_input["canonical_question"], choir_input.get("document")
    turns = segment_turns(events, topology)
    orders = {e["payload"]["round"]: e["payload"]["seat_order"]
              for e in events if e["type"] == "round_complete"}

    def round_of(t):
        return t["round"] if t["round"] is not None else 1  # hub-and-spoke: round 1

    concepts = {}  # (figure, number) → concept, from oracle_request
    for e in events:
        if e["type"] == "oracle_request":
            concepts[(e["figure"], e["payload"]["number"])] = e["payload"]["concept"]

    figures, chunk_shas = [], {}
    received: dict[str, dict[int, int]] = {}  # figure → {number: round received}
    for fid in cast:
        profile = json.loads((HORIZON_PROFILES / f"{fid}.json").read_text(encoding="utf-8"))
        manifest = json.loads((CORPORA / fid / "manifest.json").read_text(encoding="utf-8"))
        chunks, chunk_shas[fid] = _chunks(fid)
        mine = [t for t in turns if t["figure"] == fid]
        opened_ids = list(dict.fromkeys(e["payload"]["passage_id"] for t in mine
                                        for e in t["events"] if e["type"] == "passage_opened"))
        missing = [p for p in opened_ids if p not in chunks]
        if missing:
            raise KeyError(f"{fid}: opened passages not in chunks.jsonl: {missing}")
        explanations = []
        for t in mine:
            for e in t["events"]:
                if e["type"] == "oracle_bridge":
                    p = e["payload"]
                    received.setdefault(fid, {})[p["number"]] = round_of(t)
                    explanations.append({
                        "round": round_of(t), "number": p["number"],
                        "concept": concepts[(fid, p["number"])],
                        "explanation": p["answer"]["explanation"],
                        "left_out": p["answer"]["left_out"]})
        figures.append({
            "figure_id": fid, "name": names[fid],
            "lived": profile["lived"], "horizon_year": profile["horizon_year"],
            "works": manifest["included_works"], "period": manifest["period"],
            "passages_opened": [{"passage_id": p, "locator": chunks[p]["locator"],
                                 "text": chunks[p]["text"]} for p in opened_ids],
            "explanations": explanations})

    failed_keys = {(round_of(t), t["seat"]) for t in turns if turn_status(t)[0] != "contributed"}
    out_turns, failed = [], []
    for t in sorted(turns, key=lambda t: (round_of(t), t["seat"] or 0, cast.index(t["figure"]))):
        status, failure = turn_status(t)
        if status != "contributed":
            failed.append({"figure_id": t["figure"], "round": round_of(t), "seat": t["seat"],
                           "status": status})
            continue
        payloads = {e["type"]: e["payload"] for e in t["events"]}
        said = (load_stored_turn("ring_turn", payloads["ring_turn"]["turn"])
                if "ring_turn" in payloads
                else load_stored_turn("contribution", payloads["contribution"]["contribution"]))
        held = [[round_of(t), e["payload"]["number"]] for e in t["events"]
                if e["type"] == "oracle_bridge" and e["payload"]["answer"]["status"] in ANSWERED]
        view = payloads.get("turn_view")
        if view is not None:
            held += [[received[t["figure"]][n], n] for n in view["oracle_requests_carried"]]
        shown = [] if view is None else [[r, s] for r, s in view["transcript_turns"]
                                         if (r, s) not in failed_keys]
        named = said_named(said)
        if schema == 1 and named.pop("fact_supports"):  # before 7b.2 there was no such field
            raise ValueError("a turn with fact supports cannot be compiled at schema 1")
        turn_doc = {
            "figure_id": t["figure"], "round": round_of(t), "seat": t["seat"],
            "said": named,
            **({"points": [p.model_dump() for p in said.points]} if document is not None else {}),
            "opened": list(dict.fromkeys(e["payload"]["passage_id"] for e in t["events"]
                                         if e["type"] == "passage_opened")),
            "cited": list(dict.fromkeys(c.passage_id for c in said.citations))}
        if schema >= 2:
            turn_doc["cited_facts"] = list(dict.fromkeys(c.fact_id for c in said.fact_citations))
        if schema >= 3:  # which substrate the turn ran on, from its own figure_bound
            bound = next((e["payload"] for e in t["events"] if e["type"] == "figure_bound"), {})
            turn_doc["facts_version"] = 2 if bound.get("appended_view_sha256") else 1
        out_turns.append({**turn_doc, "explanations_held": sorted(held), "shown": shown})

    doc = {"question": question}
    if document is not None:
        doc["document"] = document["text"]
    if schema >= 2:
        doc["facts"] = facts_doc(events, schema)
    doc |= {
        "figures": figures,
        "turns": out_turns,
        "failed": failed,
        "answer": _editor_answer(run_dir, events, schema),
        "provenance": {
            "schema_version": schema, "run_id": events[0]["run_id"],
            "topology": topology,
            "events_sha256": events_sha,
            **({} if upto_seq is None else {"upto_seq": upto_seq}),
            "chunks_sha256": chunk_shas},
    }
    check_forbidden(doc)
    return doc


def compile_detective_input(run_dir: Path, upto_seq: int | None = None,
                            schema: int = SCHEMA_VERSION) -> bytes:
    return serialise(build_detective_input(run_dir, upto_seq, schema))
