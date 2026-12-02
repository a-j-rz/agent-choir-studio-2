"""The Detective's input (6f.3; Decisions L13): compiled by code from a frozen trace and the local
corpora. It is deterministic and hashed.

    compile_detective_input(run_dir) -> bytes

The document holds exactly what prompts/detective.md describes, in that order:

    question   the canonical question only
    figures    cast order: figure_id, name, lived, horizon_year (Horizon profile); works, period
               (Manifest); passages_opened (every passage opened in any turn, once, first-opened
               order, full text from corpora/<figure>/data/chunks.jsonl); explanations (every
               bridge received: round, number, concept, explanation, left_out)
    turns      round, then seat (hub-and-spoke: round 1, no seats): figure_id, round, seat, said
               (said fields by name), opened, cited, explanations_held ([round, number]), shown
               ([round, seat] of earlier turns shown); failed turns are absent, named in `failed`
    answer     the Editor's synthesis: answer, convergence, unresolved, historical_citations,
               modern_references; null without a valid Editor output
    provenance the source events.jsonl SHA-256 and each chunks file's SHA-256

Never in it: the Editor's audit, the answer criterion, the Host's scoring or cast reasoning, any
reconciliation or deterministic Detective finding, search queries or candidates, prompts, or the
asker's view. FORBIDDEN_KEYS is checked on every compile.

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
from choir.ring_turn import RingTurn
from host.cast import load_roster

ROOT = Path(__file__).resolve().parent.parent
CORPORA = ROOT / "corpora"
HORIZON_PROFILES = ROOT / "horizons" / "profiles"
SCHEMA_VERSION = 1
ANSWER_FIELDS = ("answer", "convergence", "unresolved", "historical_citations",
                 "modern_references")

# Keys that would hand the Detective a conclusion, or something it must not see.
FORBIDDEN_KEYS = {
    "audit", "modern_knowledge", "evidence", "answer_class", "declaration_fit", "gate_check",
    "answer_criterion", "criterion", "scoring", "units", "candidate_assessments",
    "archetype_relevance", "question_fit", "corpus_suitability", "panel_diversity", "rationale",
    "horizon_reconciliation", "reconciliation", "hits", "unbridged", "channels", "uptake",
    "bridges_unused", "horizon_gaps", "signals", "hard", "findings", "notices",
    "search_queries", "queries", "candidates", "lexical_rank", "semantic_rank", "rrf_score",
    "instructions", "prompt", "prompt_sha256", "view", "user_response", "original_question",
}


class ForbiddenKey(ValueError):
    pass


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
    if turn.insufficiency is not None:
        out["looked_for"] = keep(turn.insufficiency.looked_for)
        out["not_found"] = keep(turn.insufficiency.not_found)
    out["citation_supports"] = [c.supports for c in turn.citations if c.supports.strip()]
    if isinstance(turn, RingTurn):
        if turn.answer is not None:
            out["answer"] = keep(turn.answer.text)
        if turn.question is not None:
            out["question"] = keep(turn.question.text)
        out["challenges"] = [c.claim for c in turn.challenges if c.claim.strip()]
    return {k: v for k, v in out.items() if v is not None}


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


def _editor_answer(run_dir: Path, events: list[dict[str, Any]]) -> dict[str, Any] | None:
    outputs = [e["payload"] for e in events if e["type"] == "editor_output"]
    path = run_dir / "editor_output.json"
    if len(outputs) != 1 or not outputs[0].get("valid") or not path.is_file():
        return None
    parsed = json.loads(path.read_text(encoding="utf-8"))["parsed"]
    if parsed is None:
        return None
    synthesis = parsed["synthesis"]
    return {k: synthesis[k] for k in ANSWER_FIELDS}


def build_detective_input(run_dir: Path, upto_seq: int | None = None) -> dict[str, Any]:
    """upto_seq (6f.5): read events only up to this seq, as a live run's Detective step does,
    and record it, so the same input can be compiled again from the finished trace. Without it
    the whole file is read and the bytes are exactly as before 6f.5."""
    run_dir = Path(run_dir)
    events, _, events_sha = events_prefix(run_dir, upto_seq)
    ring = load_ring(run_dir)
    topology = topology_of(events, ring)
    cast = cast_of(events, ring)
    names = {f.figure_id: f.name for f in load_roster()}
    question = next(e["payload"]["canonical_question"] for e in events
                    if e["type"] == "choir_input")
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
        said = (RingTurn.model_validate(payloads["ring_turn"]["turn"]) if "ring_turn" in payloads
                else Contribution.model_validate(payloads["contribution"]["contribution"]))
        held = [[round_of(t), e["payload"]["number"]] for e in t["events"]
                if e["type"] == "oracle_bridge" and e["payload"]["answer"]["status"] in ANSWERED]
        view = payloads.get("turn_view")
        if view is not None:
            held += [[received[t["figure"]][n], n] for n in view["oracle_requests_carried"]]
        shown = [] if view is None else [[r, s] for r, s in view["transcript_turns"]
                                         if (r, s) not in failed_keys]
        out_turns.append({
            "figure_id": t["figure"], "round": round_of(t), "seat": t["seat"],
            "said": said_named(said),
            "opened": list(dict.fromkeys(e["payload"]["passage_id"] for e in t["events"]
                                         if e["type"] == "passage_opened")),
            "cited": list(dict.fromkeys(c.passage_id for c in said.citations)),
            "explanations_held": sorted(held),
            "shown": shown})

    doc = {
        "question": question,
        "figures": figures,
        "turns": out_turns,
        "failed": failed,
        "answer": _editor_answer(run_dir, events),
        "provenance": {
            "schema_version": SCHEMA_VERSION, "run_id": events[0]["run_id"],
            "topology": topology,
            "events_sha256": events_sha,
            **({} if upto_seq is None else {"upto_seq": upto_seq}),
            "chunks_sha256": chunk_shas},
    }
    check_forbidden(doc)
    return doc


def compile_detective_input(run_dir: Path, upto_seq: int | None = None) -> bytes:
    return serialise(build_detective_input(run_dir, upto_seq))
