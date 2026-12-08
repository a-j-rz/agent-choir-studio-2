"""Replay the Host's cast call (call 3) on frozen questions, with and without the corpus search.

    python -m scripts.cast_replay <trace_dir> [<trace_dir> ...] --check          # no model calls
    python -m scripts.cast_replay <trace_dir> [<trace_dir> ...] --samples 2      # live

Phase 9 step 4 (Decisions J6, amended): corpus suitability was judged from the Manifest summary
alone; it is now judged with the passages one search of each corpus returns for the question.
This script compares the two on questions already run, one arm against the other:

  manifest   call 3 as before: the cast prompt as committed at OLD_PROMPT_COMMIT (its SHA-256
             checked), and the roster input without passages
  search     call 3 as now: prompts/host_cast.md, and the input with each built figure's passages

Each source trace gives only its canonical question and archetypes (the last host_triage and
host_classification events); the roster, Manifests and corpora are today's. Both arms see the
same question, archetypes and roster; the search runs once per source and both arms of a source
share it. A replay is its own traced run, through core.llm.call_model with the run's own cast
schema (cast_text_format), parse and checks (parse_cast, check_cast): nothing from a past run
enters a run. Each sample is one call, never retried; an invalid sample is recorded, not repaired.

--check does everything before the first call: reads each source, checks the old prompt's
hash, and runs the real corpus search for each question (needs the corpora and the embedding
model), printing what each figure's search returned. These questions have been seen: the result
is an observation, not evidence (Decisions J8).
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from core.llm import call_model
from core.runner import relay
from host import cast as host_cast
from host.records import cast_text_format

OLD_PROMPT_COMMIT = "9c92ce2"
OLD_PROMPT_SHA256 = "14bdb2b764f27575379e02a0b03183f6cd3892755628860f88ddb21d43b2296a"
ARMS = ("manifest", "search")
INITIAL = {"strong": "s", "adequate": "a", "weak": "w", "unassessable": "u"}


def old_prompt() -> str:
    """The cast prompt before step 4, from git, refused unless its hash is the pinned one."""
    text = subprocess.run(["git", "show", f"{OLD_PROMPT_COMMIT}:prompts/host_cast.md"],
                          capture_output=True, check=True, cwd=host_cast.ROOT).stdout
    got = hashlib.sha256(text).hexdigest()
    if got != OLD_PROMPT_SHA256:
        raise RuntimeError(f"old cast prompt hashes {got}, not {OLD_PROMPT_SHA256}")
    return text.decode("utf-8")


def read_source(trace_dir: Path) -> dict:
    """The run's canonical question and archetypes: its last triage and classification."""
    events = [json.loads(line) for line in
              (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    triage = [e["payload"]["triage"] for e in events if e["type"] == "host_triage"]
    classed = [e["payload"]["classification"] for e in events if e["type"] == "host_classification"]
    if not triage or not classed or not triage[-1].get("canonical_question"):
        raise ValueError(f"{trace_dir.name}: no canonical question and classification")
    return {"run_id": trace_dir.name, "question": triage[-1]["canonical_question"],
            "primary": classed[-1]["primary_archetype"],
            "secondaries": list(classed[-1]["secondary_archetypes"])}


async def one_call(trace, prompt: str, items: list[dict], roster, ids: list[str]) -> dict:
    result = await call_model(role="host", instructions=prompt, input_items=items, tools=[],
                              handlers={}, trace=trace, max_round_trips=host_cast.MAX_ROUND_TRIPS,
                              text_format=cast_text_format(ids))
    try:
        out, _ = host_cast.parse_cast(result.message_texts)
    except host_cast.HostCastInvalid as error:
        return {"valid": False, "errors": [str(error)]}
    broken = host_cast.check_cast(out, roster)
    return {"valid": not broken, "errors": broken,
            "corpus": {a.figure_id: a.corpus_suitability.rating for a in out.candidate_assessments},
            "selected": list(out.selected), "cost_usd": result.cost_usd}


async def replay(trace, sources: list[dict], samples: int) -> dict:
    roster = host_cast.load_roster()
    ids = [f.figure_id for f in roster]
    prompts = {"manifest": old_prompt(), "search": host_cast.load_prompt()[0]}
    trace.emit("cast_replay", "system", {
        "sources": [s["run_id"] for s in sources], "samples": samples, "arms": list(ARMS),
        "old_prompt": {"commit": OLD_PROMPT_COMMIT, "sha256": OLD_PROMPT_SHA256},
        "new_prompt_sha256": host_cast.load_prompt()[1]})
    results = []
    for source in sources:
        search = await host_cast.search_corpora(source["question"], roster)
        trace.emit("cast_corpus_search", "host", {"source": source["run_id"],
                                                  "query": source["question"],
                                                  "passages_per_figure": host_cast.SEARCH_PASSAGES,
                                                  "figures": search})
        for arm in ARMS:
            items = host_cast.build_input(
                source["question"], source["primary"], source["secondaries"],
                host_cast.roster_input(roster, search=search if arm == "search" else None))
            for n in range(1, samples + 1):
                sample = await one_call(trace, prompts[arm], items, roster, ids)
                row = {"source": source["run_id"], "arm": arm, "sample": n, **sample}
                trace.emit("cast_replay_sample", "host", row)
                results.append(row)
    return {"results": results, "figures": ids}


def table(results: list[dict], figures: list[str]) -> None:
    print("\n--- corpus suitability (s strong · a adequate · w weak), and the cast")
    print(f"{'source':<26} {'arm':<9} #  " + " ".join(f[:6] for f in figures))
    for r in results:
        if not r["valid"]:
            print(f"{r['source']:<26} {r['arm']:<9} {r['sample']}  INVALID {r['errors']}")
            continue
        cells = " ".join(f"{INITIAL[r['corpus'][f]]}{'*' if f in r['selected'] else ' '}"
                         .ljust(6) for f in figures)
        print(f"{r['source']:<26} {r['arm']:<9} {r['sample']}  {cells}")
    print("(* selected)")


def check(dirs: list[Path]) -> list[dict] | None:
    try:
        old_prompt()
        sources = [read_source(d) for d in dirs]
    except Exception as error:  # noqa: BLE001 — reported, then refused
        print(f"refused: {error}")
        return None
    roster = host_cast.load_roster()
    built = [f.figure_id for f in roster if f.corpus == "built"]
    for source in sources:
        found = host_cast._search_all(source["question"], built)
        print(f"\n{source['run_id']}: {source['question']}")
        for figure_id in built:
            locators = "; ".join(p["locator"] for p in found[figure_id]["passages"])
            print(f"  {figure_id:<20} {locators}")
    print(f"\ncheck: ok · {len(sources)} sources · old prompt {OLD_PROMPT_SHA256[:12]}… verified")
    return sources


async def live(sources: list[dict], samples: int) -> int:
    events, error, out = [], None, None

    async def work(trace):
        nonlocal out
        out = await replay(trace, sources, samples)
        return out

    try:
        async for event in relay(work, f"cast replay of {len(sources)} sources",
                                 render=lambda e: e):
            events.append(event)
    except Exception as exc:  # the replay failed; it is in the trace as run_failed
        error = repr(exc)
    if error or out is None:
        print(f"REPLAY FAILED: {error}")
        return 1
    table(out["results"], out["figures"])
    trips = [e.payload for e in events if e.type == "round_trip"]
    print(f"\ncalls {len(trips)} · estimated cost ${sum(t['est_cost_usd'] for t in trips):.6f}"
          f" · trace traces/{events[-1].run_id}")
    return 0 if all(r["valid"] for r in out["results"]) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--samples", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.samples <= 3:
        parser.error("--samples is 1 to 3")
    sources = check(args.trace_dirs)
    if sources is None:
        sys.exit(1)
    if args.check:
        sys.exit(0)
    sys.exit(asyncio.run(live(sources, args.samples)))


if __name__ == "__main__":
    main()
