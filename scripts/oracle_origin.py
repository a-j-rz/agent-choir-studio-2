"""Where a figure's Oracle requests came from (Phase 12, after the study): a reader of finished runs.

    python -m scripts.oracle_origin --json OUT      the study's runs, from traces/phase12/state.jsonl
    python -m scripts.oracle_origin --selftest

A figure asks the Oracle about a concept; the Oracle explains it; from then on the reconciliation and
the Detective count every use of it as supplied. Nothing checks where the figure met the concept. This
counts it, by code, for every request the Oracle was sent: were the concept's words in anything the
figure had been sent by then?

*Sent by then:* every word of the saved request in which the figure asked: its instructions, its
messages (the question and facts, the transcript, its Oracle answers, its obligations) and the tool
results returned earlier in that turn; never the figure's own words, however they came back to it.
*The concept's words:* its stems (retrieval.bm25.analyse, as the reconciliation matches), without stop
words and the words in GENERIC.

    named         every one of them had been sent
    partly        some had; `missing` lists the rest
    unnamed       none had
    unavailable   the saved request can't be read

It is a match on words, so it can be wrong both ways: a concept put in other words reads as partly or
unnamed, and words met apart ("employer" in one passage, "visa" in another) read as named. It decides
nothing. Openings runs are left out: they replay another run's round 1. It calls no model and writes
only OUT, never inside traces/.

The rule is choir.oracle_origin's; this only runs it over the study. Until P13-A_03 "sent" was pieced
together from the events, and missed what a transcript carries beside its positions and answers: the
extrapolations, the citations and more.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

from choir.detective import load_events, segment_turns
from choir.oracle_origin import CLASSES, UNAVAILABLE, read_requests

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"


def group(arm: str, rnd: int) -> str:
    """The model that spoke: solo arms by name; a ring's round 1 and the hub on Luna; later rounds on Terra."""
    if arm.startswith("solo-"):
        return arm
    return "hub (Luna)" if arm == "hub" else "debate round 1 (Luna)" if rnd == 1 else "debate rounds 2-3 (Terra)"


def study() -> dict:
    state = [json.loads(l) for l in (TRACES / "phase12" / "state.jsonl").open(encoding="utf-8") if l.strip()]
    rows, turns, asked = [], Counter(), Counter()
    runs = [r for r in state if r["event"] == "end" and r["status"] == "complete" and r["arm"] not in ("host", "openings")]
    for r in runs:
        events = load_events(TRACES / r["run_id"])
        topology = "token_ring" if r["arm"] in ("collegiate", "adversarial") else r["arm"]
        found = read_requests(events, topology, TRACES / r["run_id"])
        question = next(e["payload"]["canonical_question"] for e in events if e["type"] == "choir_input")
        for t in segment_turns(events, topology):
            g = group(r["arm"], t["round"] or 1)
            turns[g] += 1
            asked[g] += any(x["figure"] == t["figure"] and x["round"] == (t["round"] or 1) for x in found)
        rows += [{"item": r["item"], "run_id": r["run_id"], "group": group(r["arm"], x["round"]),
                  "question": question, **x} for x in found]
    table = {g: {"turns": turns[g], "turns_that_asked": asked[g],
                 **{c: sum(1 for x in rows if x["group"] == g and x["class"] == c) for c in (*CLASSES, UNAVAILABLE)}}
             for g in sorted(turns)}
    return {"tool": "oracle_origin", "runs": len(runs), "requests": len(rows), "by_group": table, "rows": rows}


def selftest() -> None:
    """The rule on one saved request, and the group each arm falls in. Every other case is detective_probe's."""
    def ev(seq, kind, role, **p):
        return {"seq": seq, "type": kind, "role": role, "figure": "a", "round": None, "payload": p}
    events = [ev(1, "choir_input", "host", canonical_question="Is it fair?"), ev(2, "figure_bound", "figure")]
    for n, concept in enumerate(("modern employer", "employer visa", "passport"), 1):
        events += [ev(2 * n + 1, "round_trip", "figure", raw_file="r.json", tool_calls_requested=[{"name": "ask_oracle"}]),
                   ev(2 * n + 2, "oracle_request", "oracle", number=n, concept=concept)]
    with tempfile.TemporaryDirectory() as tmp:
        def classes():
            return [(x["class"], x["missing"]) for x in read_requests(events, "hub_and_spoke", Path(tmp))]
        assert classes() == [(UNAVAILABLE, [])] * 3, classes()
        (Path(tmp) / "raw").mkdir()
        (Path(tmp) / "raw" / "r.json").write_text(json.dumps({"request": {
            "instructions": "Be brief.", "input": [{"role": "user", "content": "The employer paid. Is it fair?"}]}}))
        assert classes() == [("named", []), ("partly", ["visa"]), ("unnamed", ["passport"])], classes()
    assert [group(*x) for x in (("solo-astra", 1), ("hub", 1), ("collegiate", 1), ("adversarial", 3))] == [
        "solo-astra", "hub (Luna)", "debate round 1 (Luna)", "debate rounds 2-3 (Terra)"]
    print("oracle_origin selftest: 3 of 3")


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
        print(f"  {g}: {t['turns_that_asked']} of {t['turns']} turns asked · named {t['named']} · partly {t['partly']} · unnamed {t['unnamed']}"
              + (f" · unavailable {t[UNAVAILABLE]}" if t[UNAVAILABLE] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
