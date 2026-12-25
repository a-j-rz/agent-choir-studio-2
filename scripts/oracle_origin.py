"""Where a figure's Oracle requests came from (Phase 12, after the study): a reader of finished runs.

    python -m scripts.oracle_origin --json OUT      the study's runs, from traces/phase12/state.jsonl
    python -m scripts.oracle_origin --selftest

A figure asks the Oracle about a concept; the Oracle explains it; from then on the reconciliation and
the Detective count every use of it as supplied. Nothing checks where the figure met the concept. This
counts it, by code, for every request the Oracle was sent: were the concept's words in anything the
figure had been shown by then?

*Shown by then:* the canonical question; the facts bound to the turn; the passages it had opened, in
full; the previews its searches had returned; the Oracle's earlier explanations to it; and, in a ring,
the turns it was shown. *The concept's words:* its stems (retrieval.bm25.analyse, as the
reconciliation matches), without stop words and the words in GENERIC.

    named     every one of them had been shown
    partly    some had; `missing` lists the rest
    unnamed   none had

It is a match on words, so it can be wrong both ways: a concept put in other words reads as partly or
unnamed, and words met apart ("employer" in one passage, "visa" in another) read as named. It decides
nothing. Openings runs are left out: they replay another run's round 1. It calls no model and writes
only OUT, never inside traces/.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from choir.detective import load_events, segment_turns
from core.config import RETRIEVAL
from retrieval.bm25 import analyse
from scripts.compare_traces import STOP, _said

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
GENERIC = frozenset("modern concept idea meaning term contemporary today current present".split())
MASK = "[redacted]"
CLASSES = ("named", "partly", "unnamed")


def words(text: str | None) -> dict[str, str]:
    """stem → surface, without stop words, single letters and GENERIC."""
    return {stem: surface for surface, stem in analyse(text or "")
            if len(surface) > 1 and surface.lower() not in STOP and surface.lower() not in GENERIC}


def classify(concept: str, shown: set[str]) -> tuple[str, list[str]]:
    asked = words(concept)
    missing = [surface for stem, surface in asked.items() if stem not in shown]
    if not missing:
        return "named", []
    return ("unnamed" if len(missing) == len(asked) else "partly"), missing


def claims(pack) -> str:
    return " ".join(f"{a.get('claim') or ''} {a.get('date') or ''}" for g in (pack or {}).get("gaps") or []
                    for a in g.get("accepted") or [])


def with_searches(turns: list[dict], events: list[dict]) -> list[dict]:
    """The turns with their corpus searches put back in order: segment_turns leaves them out."""
    starts = defaultdict(list)
    for t in turns:
        starts[t["figure"]].append((t["events"][0]["seq"], t))
    for e in events:
        if e["type"] == "corpus_search":
            before = [t for seq, t in starts[e["figure"]] if seq < e["seq"]]
            if before:
                before[-1]["events"].append(e)
    for t in turns:
        t["events"].sort(key=lambda e: e["seq"])
    return turns


def read_requests(events: list[dict], topology: str, passage) -> list[dict]:
    """Every request the Oracle was sent, with its class. passage(figure, id, locator) → the passage's text."""
    question = next((e["payload"]["canonical_question"] for e in events if e["type"] == "choir_input"), "")
    packs = [e["payload"].get("pack") for e in events if e["type"] == "fact_pack"]
    first = any(e["payload"].get("fact_pack_view_sha256") for e in events if e["type"] == "figure_bound")
    added = packs[1:] if first else packs  # a run can gain its only facts mid-debate
    orders = {e["payload"]["round"]: e["payload"]["seat_order"] for e in events if e["type"] == "round_complete"}
    said, bridges, out = _said(events), defaultdict(dict), []
    for turn in with_searches(segment_turns(events, topology), events):
        fid, shown = turn["figure"], set(words(question))
        for e in turn["events"]:
            p, kind = e["payload"], e["type"]
            if kind == "figure_bound":
                if p.get("fact_pack_view_sha256") and packs:
                    shown |= set(words(claims(packs[0])))
                if p.get("appended_view_sha256"):
                    for pack in added:
                        shown |= set(words(claims(pack)))
            elif kind == "turn_view":
                for r, s in p["transcript_turns"]:
                    who = orders[r][s - 1]
                    shown |= set(words(" ".join((said.get(f"{who}:{r}") or {}).values())))
                for number in p["oracle_requests_carried"]:
                    shown |= set(words(bridges[fid].get(number)))
            elif kind == "passage_opened":
                shown |= set(words(passage(fid, p["passage_id"], p.get("locator"))))
            elif kind == "corpus_search":
                for m in p["merged"]:
                    shown |= set(words(passage(fid, m["passage_id"], m.get("locator"))[:RETRIEVAL.preview_chars]))
            elif kind == "oracle_bridge":
                bridges[fid][p["number"]] = p["answer"].get("explanation") or ""
                shown |= set(words(bridges[fid][p["number"]]))
            elif kind == "oracle_request":
                label, missing = classify(p["concept"], shown)
                in_question, _ = classify(p["concept"], set(words(question)))
                out.append({"figure": fid, "round": turn["round"] or 1, "number": p["number"],
                            "concept": p["concept"], "where_encountered": p.get("where_encountered"),
                            "class": label, "missing": missing, "against_question_alone": in_question})
    return out


def find(chunks: list[dict], pid: str, locator: str | None) -> str:
    """The passage's text. core.redact takes the "sk-" in some of Darwin's ids for an API key and masks
    the rest, so a masked id is found by its locator; if several share it, all their texts count."""
    if MASK in pid:
        head = pid.split(MASK)[0]
        found = [c["text"] for c in chunks if c["chunk_id"].startswith(head) and c["locator"] == locator]
    else:
        found = [c["text"] for c in chunks if c["chunk_id"] == pid]
    if not found:
        raise KeyError(f"{pid} ({locator})")
    return " ".join(found)


def passages():
    cache: dict[str, list[dict]] = {}

    def passage(fid: str, pid: str, locator: str | None) -> str:
        if fid not in cache:
            path = ROOT / "corpora" / fid / "data" / "chunks.jsonl"
            cache[fid] = [json.loads(l) for l in path.open(encoding="utf-8") if l.strip()]
        return find(cache[fid], pid, locator)
    return passage


def group(arm: str, rnd: int) -> str:
    """The model that spoke: solo arms by name; a ring's round 1 and the hub on Luna; later rounds on Terra."""
    if arm.startswith("solo-"):
        return arm
    return "hub (Luna)" if arm == "hub" else "debate round 1 (Luna)" if rnd == 1 else "debate rounds 2-3 (Terra)"


def study() -> dict:
    state = [json.loads(l) for l in (TRACES / "phase12" / "state.jsonl").open(encoding="utf-8") if l.strip()]
    rows, turns, asked, passage = [], Counter(), Counter(), passages()
    runs = [r for r in state if r["event"] == "end" and r["status"] == "complete" and r["arm"] not in ("host", "openings")]
    for r in runs:
        events = load_events(TRACES / r["run_id"])
        topology = "token_ring" if r["arm"] in ("collegiate", "adversarial") else r["arm"]
        found = read_requests(events, topology, passage)
        question = next(e["payload"]["canonical_question"] for e in events if e["type"] == "choir_input")
        for t in segment_turns(events, topology):
            g = group(r["arm"], t["round"] or 1)
            turns[g] += 1
            asked[g] += any(x["figure"] == t["figure"] and x["round"] == (t["round"] or 1) for x in found)
        rows += [{"item": r["item"], "run_id": r["run_id"], "group": group(r["arm"], x["round"]),
                  "question": question, **x} for x in found]
    table = {g: {"turns": turns[g], "turns_that_asked": asked[g],
                 **{c: sum(1 for x in rows if x["group"] == g and x["class"] == c) for c in CLASSES}}
             for g in sorted(turns)}
    return {"tool": "oracle_origin", "runs": len(runs), "requests": len(rows), "by_group": table, "rows": rows}


def selftest() -> None:
    def ev(kind, fig=None, rnd=None, **p):
        return {"type": kind, "figure": fig, "round": rnd, "payload": p}
    text = {"p1": "The employer dismissed him.", "p2": "x" * RETRIEVAL.preview_chars + " passport", "p3": "the telegraph"}
    events = [
        ev("choir_input", canonical_question="How can a country keep orderly borders?"),
        ev("fact_pack", pack={"gaps": [{"accepted": [{"claim": "Robots block pavements", "date": None}]}]}),
        ev("figure_bound", "a", fact_pack_view_sha256="h"),
        ev("oracle_request", "a", number=1, concept="modern orderly border", where_encountered="q"),
        ev("oracle_request", "a", number=2, concept="employer visa", where_encountered="q"),
        ev("passage_opened", "a", passage_id="p1"),
        ev("corpus_search", "a", merged=[{"passage_id": "p2"}, {"passage_id": "p3"}]),
        ev("oracle_request", "a", number=3, concept="employer visa", where_encountered="q"),
        ev("oracle_request", "a", number=4, concept="passport", where_encountered="q"),
        ev("oracle_bridge", "a", number=2, answer={"status": "bridged", "explanation": "A visa is leave to enter."}),
        ev("oracle_request", "a", number=5, concept="employer visa", where_encountered="q"),
        ev("oracle_request", "a", number=6, concept="telegraph", where_encountered="q"),
        ev("figure_bound", "b"),
        ev("oracle_request", "b", number=1, concept="robots", where_encountered="q"),
    ]
    for seq, e in enumerate(events, 1):
        e["seq"] = seq
    got = {(x["figure"], x["number"]): (x["class"], x["missing"])
           for x in read_requests(events, "hub", lambda f, p, l: text[p])}
    want = {("a", 1): ("named", []), ("a", 2): ("unnamed", ["employer", "visa"]), ("a", 3): ("partly", ["visa"]),
            ("a", 4): ("unnamed", ["passport"]), ("a", 5): ("named", []), ("a", 6): ("named", []),
            ("b", 1): ("unnamed", ["robots"])}
    assert got == want, got
    ring = [
        ev("choir_input", canonical_question="Is it fair?"),
        ev("figure_bound", "a", 1), ev("ring_turn", "a", 1, round=1, turn={"position": "Think of a telephone.", "reasoning": ""}),
        ev("figure_bound", "b", 1), ev("oracle_request", "b", 1, number=1, concept="telephone", where_encountered="q"),
        ev("round_complete", round=1, seat_order=["a", "b"], turns=[]),
        ev("figure_bound", "b", 2), ev("turn_view", "b", 2, transcript_turns=[[1, 1]], oracle_requests_carried=[]),
        ev("oracle_request", "b", 2, number=2, concept="telephone", where_encountered="a said it"),
        ev("corpus_search", "b", 2, merged=[{"passage_id": "p3"}]),
        ev("oracle_request", "b", 2, number=3, concept="telegraph", where_encountered="q"),
        ev("fact_pack", pack={"gaps": [{"accepted": [{"claim": "Radio is common", "date": None}]}]}),
        ev("figure_bound", "b", 3, appended_view_sha256="h"),
        ev("oracle_request", "b", 3, number=4, concept="radio", where_encountered="q"),
    ]
    for seq, e in enumerate(ring, 1):
        e["seq"] = seq
    got = [(x["round"], x["class"]) for x in read_requests(ring, "token_ring", lambda f, p, l: text[p])]
    assert got == [(1, "unnamed"), (2, "named"), (2, "named"), (3, "named")], got
    chunks = [{"chunk_id": "x-sk-1", "locator": "L1", "text": "one"}, {"chunk_id": "x-sk-2", "locator": "L2", "text": "two"},
              {"chunk_id": "x-3", "locator": "L2", "text": "three"}]
    assert find(chunks, "x-sk-[redacted]", "L2") == "two" and find(chunks, "x-3", None) == "three"
    try:
        find(chunks, "x-9", "L1")
    except KeyError:
        pass
    else:
        raise AssertionError("an unknown passage must stop the count")
    print("oracle_origin selftest: 14 of 14")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--json", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    if args.json is None or TRACES in args.json.resolve().parents:
        parser.error("--json OUT is needed, and never inside traces/")
    doc = study()
    args.json.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{doc['runs']} runs, {doc['requests']} requests to the Oracle")
    for g, t in doc["by_group"].items():
        print(f"  {g}: {t['turns_that_asked']} of {t['turns']} turns asked · named {t['named']} · partly {t['partly']} · unnamed {t['unnamed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
