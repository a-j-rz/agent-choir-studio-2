"""Prove voice convergence offline on synthetic traces, with a stub embedder (6f.2). No model
calls, and no embedding model loaded.

    python -m scripts.convergence_probe --offline

Each case builds a trace directory in a temporary folder: events.jsonl (choir_input, host_cast,
contributions and ring turns that validate against their schemas) and editor_input.json (the
cited passages' text). The stub embeds a text as a bag of words over a fixed vocabulary, so equal
texts have cosine 1 and texts with no words in common have cosine 0.

    1  identical texts → overlap 1 and cosine 1; disjoint texts → overlap 0 and cosine 0
    2  a trigram from the question is excluded (from overlap and from the shared list)
    3  excess is answer minus source (phrasing and meaning), not a ratio
    4  a figure without citations yields null source pairs, and the means state their count
    5  deterministic: two measures are byte-identical
    6  round 1 and the last round are both reported for a ring; hub-and-spoke has round 1 only
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

from choir import convergence as conv
from choir.detective import serialise
from retrieval.bm25 import tokenise

QUESTION = "What is the stoic way to live?"
DIM = 256


def stub_embedder(texts):
    """A bag of words, hashed into DIM buckets. Deterministic; no model."""
    out = np.zeros((len(texts), DIM), dtype=np.float64)
    for i, t in enumerate(texts):
        for w in tokenise(t):
            out[i, int(hashlib.sha256(w.encode()).hexdigest(), 16) % DIM] += 1.0
    return out


def said(position, citations=(), reasoning=None):
    return {"status": "grounded", "position": position, "reasoning": reasoning or position,
            "citations": [{"passage_id": p, "supports": position} for p in citations],
            "fact_citations": [], "extrapolation": [], "insufficiency": None}


def ring_said(position, citations=()):
    return {**said(position, citations), "answer": None, "declarations": ["no_material_change"],
            "change_reasons": [], "withdrawals": [], "stances": [], "question": None,
            "challenges": [], "challenge_moves": []}


def build(root: Path, name: str, rounds: dict[int, dict[str, tuple[str, list[str]]]],
          passages: dict[str, dict[str, str]] | None, topology="hub_and_spoke") -> Path:
    """rounds: {round: {figure: (text, cited ids)}}; passages: figure → {id: text}."""
    d = root / name
    d.mkdir()
    cast = list(rounds[1])
    events = [{"type": "run_started", "payload": {}, "figure": None},
              {"type": "host_cast", "payload": {"cast": {"output": {"selected": cast}}},
               "figure": None},
              {"type": "choir_input", "payload": {"canonical_question": QUESTION},
               "figure": None}]
    for r, turns in sorted(rounds.items()):
        for fid, (text, cited) in turns.items():
            if r == 1:
                events.append({"type": "contribution", "figure": fid,
                               "payload": {"contribution": said(text, cited)}})
            else:
                events.append({"type": "ring_turn", "figure": fid,
                               "payload": {"round": r, "seat": 1, "turn": ring_said(text, cited)}})
    events.append({"type": "run_complete", "figure": None,
                   "payload": {"topology": topology, "choir": {"run_outcome": "complete"}}})
    with (d / "events.jsonl").open("w", encoding="utf-8") as f:
        for i, e in enumerate(events, 1):
            f.write(json.dumps({"seq": i, "run_id": name, "round": None, **e}) + "\n")
    if passages is not None:
        (d / "editor_input.json").write_text(json.dumps({"figures": [
            {"figure_id": fid, "cited_passages": [{"passage_id": p, "text": t}
                                                  for p, t in ps.items()]}
            for fid, ps in passages.items()]}), encoding="utf-8")
    return d


def pair(snapshot, kind, a, b):
    return next(p for p in snapshot[kind]["pairs"] if {p["a"], p["b"]} == {a, b})


def offline() -> int:
    rows = []

    def case(label, cond, detail=""):
        rows.append((label, bool(cond), detail))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        same = "Reason governs the soul and keeps it calm"
        other = "Freedom demands courage against cruel masters"
        passages = {"a": {"a1": "the ruling faculty guides every act"},
                    "b": {"b1": "the ruling faculty guides every act"},
                    "c": {"c1": "chains were broken by moral force"}}

        # 1
        d = build(root, "identity", {1: {"a": (same, ["a1"]), "b": (same, ["b1"]),
                                         "c": (other, ["c1"])}}, passages)
        s = conv.measure(d, stub_embedder)["snapshots"]["round_1"]
        ab, ac = pair(s, "phrasing", "a", "b"), pair(s, "phrasing", "a", "c")
        mab, mac = pair(s, "meaning", "a", "b"), pair(s, "meaning", "a", "c")
        case("1  identical → 1, disjoint → 0 (phrasing and meaning)",
             ab["answer"] == 1.0 and ab["source"] == 1.0 and ac["answer"] == 0.0
             and ac["source"] == 0.0 and mab["position"] == 1.0 and mab["source"] == 1.0
             and mac["position"] == 0.0 and mac["source"] == 0.0,
             f"{ab} {ac} {mab} {mac}")

        # 2
        d = build(root, "question", {1: {
            "a": ("Truly the stoic way to endure begins at dawn", ["a1"]),
            "b": ("Plainly the stoic way to judge requires argument", ["b1"])}}, passages)
        rep = conv.measure(d, stub_embedder)
        s = rep["snapshots"]["round_1"]
        shared = [t["trigram"] for t in s["phrasing"]["top_shared"]]
        case("2  question trigrams excluded",
             pair(s, "phrasing", "a", "b")["answer"] == 0.0
             and "the stoic way" not in shared and "stoic way to" not in shared
             and rep["question_trigrams_excluded"] == len(conv.trigrams(QUESTION)),
             f"{pair(s, 'phrasing', 'a', 'b')} shared {shared}")

        # 3
        d = build(root, "excess", {1: {
            "a": ("calm reason rules the soul at dawn", ["a1"]),
            "b": ("calm reason rules the soul at dusk", ["b1"]),
            "c": ("calm reason rules the city at noon", ["c1"])}}, passages)
        s = conv.measure(d, stub_embedder)["snapshots"]["round_1"]
        ph, me = s["phrasing"], s["meaning"]
        case("3  excess = answer − source",
             ph["source_mean"] not in (None, 0.0, 1.0)
             and abs(ph["excess"] - (ph["answer_mean"] - ph["source_mean"])) < 2e-6
             and abs(me["excess"] - (me["position_mean"] - me["source_mean"])) < 2e-6
             and abs(ph["excess"] - ph["answer_mean"] / ph["source_mean"]) > 1e-3,
             f"phrasing {ph['answer_mean']} {ph['source_mean']} {ph['excess']} meaning "
             f"{me['position_mean']} {me['source_mean']} {me['excess']}")

        # 4
        d = build(root, "uncited", {1: {"a": (same, ["a1"]), "b": (same, ["b1"]),
                                        "c": (other, [])}}, passages)
        s = conv.measure(d, stub_embedder)["snapshots"]["round_1"]
        case("4  no citations → null source pairs, counts stated",
             pair(s, "phrasing", "a", "c")["source"] is None
             and pair(s, "phrasing", "b", "c")["source"] is None
             and pair(s, "meaning", "a", "c")["source"] is None
             and s["phrasing"]["source_pairs_counted"] == 1
             and s["meaning"]["source_pairs_counted"] == 1
             and s["phrasing"]["answer_pairs_counted"] == 3
             and s["figures"]["c"]["cited_with_text"] == 0,
             json.dumps(s["phrasing"]))

        # 5
        d = root / "excess"
        case("5  deterministic",
             serialise(conv.measure(d, stub_embedder)) == serialise(conv.measure(d, stub_embedder)))

        # 6
        d = build(root, "ring", {
            1: {"a": (same, ["a1"]), "b": (other, ["b1"]), "c": (other, ["c1"])},
            2: {"a": (other, ["a1"]), "b": (other, ["b1"]), "c": (same, ["c1"])},
            3: {"a": (same, ["a1"]), "b": (same, ["b1"])}}, passages, topology="token_ring")
        rep = conv.measure(d, stub_embedder)
        last = rep["snapshots"].get("last_round", {})
        hub_rep = conv.measure(root / "identity", stub_embedder)
        case("6  ring: round 1 and last round; hub: round 1 only",
             set(rep["snapshots"]) == {"round_1", "last_round"}
             and {f: v["round"] for f, v in last.get("figures", {}).items()}
             == {"a": 3, "b": 3, "c": 2}
             and pair(last, "phrasing", "a", "b")["answer"] == 1.0
             and pair(rep["snapshots"]["round_1"], "phrasing", "a", "b")["answer"] == 0.0
             and set(hub_rep["snapshots"]) == {"round_1"},
             f"{list(rep['snapshots'])} {last.get('figures')} {list(hub_rep['snapshots'])}")

        # statement, always
        case("   statement present verbatim",
             rep["statement"] == ("A signal, not a verdict. Some convergence is the "
                                  "instrument's own: one shared prompt and one schema shape "
                                  "every answer."))

    for label, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(f"      {detail}")
    failed = [" ".join(label.split()) for label, c, _ in rows if not c]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(offline())
