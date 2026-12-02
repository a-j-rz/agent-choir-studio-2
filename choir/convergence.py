"""Voice convergence (6f.2; Decisions L10, carried from 6d): how alike the figures sound, beyond
how alike their sources are.

    measure(run_dir, embedder) -> dict

It reads a frozen trace. The texts come from events.jsonl and editor_input.json: each figure's
said text per round (ring.said_text over its contribution or ring_turn), the canonical question,
and the full text of every passage the figure cited that turn (from editor_input.json; no corpus
is read). It reports two snapshots: round 1, which is blind and independent, and the last round
each figure spoke in. Hub-and-spoke has round 1 only.

Phrasing. Word trigrams from retrieval.bm25.tokenise (lower-cased letter runs), taken within
each said field and each passage, never across two. Every trigram that occurs in the canonical
question is removed from both sides. For each figure pair: the Jaccard of their answers' trigram
sets, and the Jaccard of their cited passages' trigram sets (the union per figure).
excess = mean answer overlap − mean source overlap.

Meaning. The embedder is injected (passages mode, no query instruction). For each pair: the
cosine of their positions, and the cosine of their cited passages' centroids.
excess = mean position cosine − mean source cosine.

A figure with no cited text makes its source pairs null. The means use the pairs that exist and
say how many. Without editor_input.json there is no passage text: source overlap is null, and so
is the whole meaning measure, each with the reason.
"""

from itertools import combinations
import json
from pathlib import Path
from typing import Any, Callable

import numpy as np

from choir.contribution import Contribution
from choir.detective import events_prefix, sha256_file, topology_of, cast_of, load_ring
from choir.ring import said_fields
from choir.ring_turn import RingTurn
from retrieval.bm25 import tokenise

SCHEMA_VERSION = 1
METHOD_VERSION = "6f.2/1"
STATEMENT = ("A signal, not a verdict. Some convergence is the instrument's own: one shared "
             "prompt and one schema shape every answer.")
TOP_SHARED = 15
PLACES = 6
NO_EDITOR_INPUT = "no editor_input.json in this trace: no cited passage text"

Embedder = Callable[[list[str]], np.ndarray]


def embedder_name() -> str:
    """How the real embedder is recorded in a report: the pinned model, passages mode."""
    from core.config import EMBEDDING
    return f"{EMBEDDING.model_id}@{EMBEDDING.revision[:12]} (passages, no instruction)"


def passages_embedder(model) -> Embedder:
    """Texts embedded exactly as passages are (retrieval.vectors.embed_passages), with a model
    already loaded. Call it only on the model's one owner thread (K9)."""
    from retrieval import vectors

    def embed(texts):
        chunks = [{"chunk_id": f"text-{i}", "locator": "-", "text": t} for i, t in enumerate(texts)]
        return vectors.embed_passages(model, chunks)
    return embed


def trigrams(text: str) -> set[tuple[str, str, str]]:
    tokens = tokenise(text)
    return {tuple(tokens[i:i + 3]) for i in range(len(tokens) - 2)}


def trigram_set(texts: list[str], exclude: set) -> set:
    out: set = set()
    for t in texts:
        out |= trigrams(t)
    return out - exclude


def jaccard(a: set, b: set) -> float | None:
    union = a | b
    return len(a & b) / len(union) if union else None


def _r(x: float | None) -> float | None:
    return None if x is None else round(float(x), PLACES)


def mean(values: list[float | None]) -> tuple[float | None, int]:
    present = [v for v in values if v is not None]
    return (sum(present) / len(present) if present else None), len(present)


def excess(answer: float | None, source: float | None) -> float | None:
    return None if answer is None or source is None else answer - source


def turns_by_round(events: list[dict[str, Any]], topology: str) -> dict[str, dict[int, Any]]:
    """figure → {round: Contribution | RingTurn}. Hub-and-spoke contributions are round 1."""
    out: dict[str, dict[int, Any]] = {}
    for e in events:
        if e["type"] == "contribution":
            out.setdefault(e["figure"], {})[1] = Contribution.model_validate(
                e["payload"]["contribution"])
        elif e["type"] == "ring_turn":
            out.setdefault(e["figure"], {})[e["payload"]["round"]] = RingTurn.model_validate(
                e["payload"]["turn"])
    return out


def passage_texts(run_dir: Path) -> dict[str, dict[str, str]] | None:
    """figure → {passage_id: full text}, from editor_input.json; None if there is none."""
    path = run_dir / "editor_input.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    # A failed figure's entry (a degraded run) has no cited_passages.
    return {f["figure_id"]: {p["passage_id"]: p["text"] for p in f.get("cited_passages", [])
                             if p.get("text")}
            for f in data["figures"]}


def _cos(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def snapshot(picked: dict[str, tuple[int, Any]], question: set, texts, embedder) -> dict[str, Any]:
    """One snapshot: picked is figure → (round, turn)."""
    figures = list(picked)
    cited = {fid: list(dict.fromkeys(c.passage_id for c in turn.citations))
             for fid, (_, turn) in picked.items()}
    passages = None if texts is None else {
        fid: [texts.get(fid, {})[pid] for pid in cited[fid] if pid in texts.get(fid, {})]
        for fid in figures}
    answer_sets = {fid: trigram_set(said_fields(turn), question)
                   for fid, (_, turn) in picked.items()}
    source_sets = None if passages is None else {
        fid: (trigram_set(passages[fid], question) if passages[fid] else None) for fid in figures}

    pairs, answer_vals, source_vals = [], [], []
    for a, b in combinations(figures, 2):
        ans = jaccard(answer_sets[a], answer_sets[b])
        src = (None if source_sets is None or source_sets[a] is None or source_sets[b] is None
               else jaccard(source_sets[a], source_sets[b]))
        pairs.append({"a": a, "b": b, "answer": _r(ans), "source": _r(src)})
        answer_vals.append(ans)
        source_vals.append(src)
    answer_mean, answer_n = mean(answer_vals)
    source_mean, source_n = mean(source_vals)
    users: dict[tuple, int] = {}
    for s in answer_sets.values():
        for g in s:
            users[g] = users.get(g, 0) + 1
    shared = sorted(((g, n) for g, n in users.items() if n >= 2), key=lambda x: (-x[1], x))
    phrasing = {
        "pairs": pairs,
        "answer_mean": _r(answer_mean), "answer_pairs_counted": answer_n,
        "source_mean": _r(source_mean), "source_pairs_counted": source_n,
        "source_null_reason": NO_EDITOR_INPUT if passages is None else None,
        "excess": _r(excess(answer_mean, source_mean)),
        "top_shared": [{"trigram": " ".join(g), "figures": n} for g, n in shared[:TOP_SHARED]],
    }

    if passages is None:
        meaning: dict[str, Any] | None = None
        meaning_reason = NO_EDITOR_INPUT
    else:
        meaning_reason = None
        positions = embedder([picked[fid][1].position for fid in figures])
        pos = dict(zip(figures, positions))
        centroid = {}
        for fid in figures:
            if passages[fid]:
                centroid[fid] = np.mean(embedder(passages[fid]), axis=0)
        m_pairs, pos_vals, src_vals = [], [], []
        for a, b in combinations(figures, 2):
            p = _cos(pos[a], pos[b])
            s = _cos(centroid[a], centroid[b]) if a in centroid and b in centroid else None
            m_pairs.append({"a": a, "b": b, "position": _r(p), "source": _r(s)})
            pos_vals.append(p)
            src_vals.append(s)
        pos_mean, pos_n = mean(pos_vals)
        src_mean, src_n = mean(src_vals)
        meaning = {"pairs": m_pairs,
                   "position_mean": _r(pos_mean), "position_pairs_counted": pos_n,
                   "source_mean": _r(src_mean), "source_pairs_counted": src_n,
                   "excess": _r(excess(pos_mean, src_mean))}

    return {
        "figures": {fid: {"round": rnd, "cited": cited[fid],
                          "cited_with_text": None if passages is None else len(passages[fid])}
                    for fid, (rnd, _) in picked.items()},
        "phrasing": phrasing,
        "meaning": meaning,
        "meaning_null_reason": meaning_reason,
    }


def measure(run_dir: Path, embedder: Embedder, embedder_name: str = "injected") -> dict[str, Any]:
    run_dir = Path(run_dir)
    # The prefix read, named and hashed (6f.5): inside a live run events.jsonl keeps growing.
    events, upto_seq, events_sha = events_prefix(run_dir)
    ring = load_ring(run_dir)
    topology = topology_of(events, ring)
    cast = cast_of(events, ring)
    question_text = next(e["payload"]["canonical_question"] for e in events
                         if e["type"] == "choir_input")
    question = trigrams(question_text)
    by_figure = turns_by_round(events, topology)
    texts = passage_texts(run_dir)
    order = [fid for fid in cast if fid in by_figure]

    round_1 = {fid: (1, by_figure[fid][1]) for fid in order if 1 in by_figure[fid]}
    snapshots = {"round_1": snapshot(round_1, question, texts, embedder)}
    if topology == "token_ring":
        last = {fid: (max(by_figure[fid]), by_figure[fid][max(by_figure[fid])]) for fid in order}
        snapshots["last_round"] = snapshot(last, question, texts, embedder)

    return {
        "schema_version": SCHEMA_VERSION,
        "run": {"run_id": events[0]["run_id"] if events else run_dir.name,
                "topology": topology, "cast": cast,
                "events_sha256": events_sha, "events_upto_seq": upto_seq,
                "editor_input_sha256": (sha256_file(run_dir / "editor_input.json")
                                        if texts is not None else None),
                "method_version": METHOD_VERSION},
        "question_trigrams_excluded": len(question),
        "method": {
            "phrasing": ("word trigrams from retrieval.bm25.tokenise, within each said field and "
                         "each passage; trigrams of the canonical question removed from both; "
                         "Jaccard per figure pair; excess = mean answer overlap − mean source "
                         "overlap"),
            "meaning": ("cosine of positions and of cited-passage centroids, embedded in "
                        "passages mode with no query instruction; excess = mean position "
                        "cosine − mean source cosine"),
            "embedder": embedder_name,
        },
        "statement": STATEMENT,
        "snapshots": snapshots,
    }
