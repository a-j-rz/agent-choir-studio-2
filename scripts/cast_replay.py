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

    python -m scripts.cast_replay <trace_dir> ... --second-four --check              # no model calls
    python -m scripts.cast_replay <trace_dir> ... --second-four --out results.json   # live

P10-J: does asking the Host for a second four change its first? Two arms on each source's own frozen
cast input (`input_items` of its last host_cast_bound, unchanged, which must have been sent with the
old prompt), each prompt with its own format, SECOND_SAMPLES calls each, at most AT_ONCE at a time:

  old   the cast prompt as committed at ONE_FOUR_COMMIT, and the format without `alternates`
  new   prompts/host_cast.md as it stands, and the format with it

An invalid reply is a result. What comes out is ids, ratings, tokens and seconds: never a question or
a reason. The rule was fixed before the calls (verdict): adopted if B, the mean number of the first
four shared between an old choice and a new one, is at least A, the same between two old choices,
minus ALLOWED; and at least ENOUGH of the new replies have a second four without fault, or leave it
empty with fewer than four to choose from. The saved choice counts as an old one.
"""

import argparse
import asyncio
import hashlib
from itertools import combinations, product
import json
from pathlib import Path
import subprocess
import sys
import time

from core.llm import call_model
from core.runner import relay
from host import cast as host_cast
from host.records import cast_text_format

OLD_PROMPT_COMMIT = "9c92ce2"
OLD_PROMPT_SHA256 = "14bdb2b764f27575379e02a0b03183f6cd3892755628860f88ddb21d43b2296a"
ARMS = ("manifest", "search")
INITIAL = {"strong": "s", "adequate": "a", "weak": "w", "unassessable": "u"}


# P10-J: the last prompt that asked for one four
ONE_FOUR_COMMIT = "9e8a911"
ONE_FOUR_SHA256 = "2562d255ca7700476e544614dcf53a6b90cac62a633a25f1b5ec91fef9471f10"
SECOND_SAMPLES, AT_ONCE = 2, 4
ALLOWED, ENOUGH = 0.5, 14 / 16


def committed_prompt(commit: str, sha256: str) -> str:
    """The cast prompt as it was at a commit, from git, refused unless its hash is the pinned one."""
    text = subprocess.run(["git", "show", f"{commit}:prompts/host_cast.md"],
                          capture_output=True, check=True, cwd=host_cast.ROOT).stdout
    got = hashlib.sha256(text).hexdigest()
    if got != sha256:
        raise RuntimeError(f"old cast prompt hashes {got}, not {sha256}")
    return text.decode("utf-8")


def old_prompt() -> str:
    """The cast prompt before step 4."""
    return committed_prompt(OLD_PROMPT_COMMIT, OLD_PROMPT_SHA256)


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


async def one_call(trace, prompt: str, items: list[dict], roster, ids: list[str],
                   second_four: bool) -> dict:
    result = await call_model(role="host", instructions=prompt, input_items=items, tools=[],
                              handlers={}, trace=trace, max_round_trips=host_cast.MAX_ROUND_TRIPS,
                              text_format=cast_text_format(ids, second_four))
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
                sample = await one_call(trace, prompts[arm], items, roster, ids,
                                        second_four=arm == "search" and host_cast.SECOND_FOUR)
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


# ---------------------------------------------------------------- a second four (P10-J)

def read_frozen(trace_dir: Path) -> dict:
    """A run's last cast call as it was sent, and the four it chose."""
    events = [json.loads(line) for line in
              (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    bound = [e["payload"] for e in events if e["type"] == "host_cast_bound"]
    chose = [e["payload"]["cast"] for e in events if e["type"] == "host_cast"]
    if not bound or len(bound) != len(chose):
        raise ValueError(f"{trace_dir.name}: {len(bound)} cast calls bound, {len(chose)} answered")
    if bound[-1]["prompt_sha256"] != ONE_FOUR_SHA256:
        raise ValueError(f"{trace_dir.name}: its cast call was not sent with the old prompt")
    out = chose[-1]["output"]
    return {"run_id": trace_dir.name, "items": bound[-1]["input_items"],
            "ids": bound[-1]["figure_id_enum"], "role_config": bound[-1]["role_config"],
            "selected": list(out["selected"]),
            "corpus": {a["figure_id"]: a["corpus_suitability"]["rating"]
                       for a in out["candidate_assessments"]}}


async def second_four_call(trace, source: dict, arm: str, sample: int, prompt: str, roster) -> dict:
    """One call on a frozen input. Whatever comes back, or does not, is a row: ids, ratings, numbers."""
    row = {"source": source["run_id"], "arm": arm, "sample": sample, "valid": False, "errors": []}
    started = time.monotonic()
    try:
        result = await call_model(role="host", instructions=prompt, input_items=source["items"], tools=[],
                                  handlers={}, trace=trace, max_round_trips=host_cast.MAX_ROUND_TRIPS,
                                  text_format=cast_text_format(source["ids"], second_four=arm == "new"))
    except Exception as error:  # noqa: BLE001 — a call that fails is a result, named by its class alone
        return {**row, "errors": [type(error).__name__], "seconds": round(time.monotonic() - started, 1)}
    row.update(seconds=round(time.monotonic() - started, 1), output_tokens=result.output_tokens,
               cost_usd=result.cost_usd)
    try:
        out, _ = host_cast.parse_cast(result.message_texts)
    except host_cast.HostCastInvalid:
        return {**row, "errors": ["H4"]}
    broken = host_cast.check_cast(out, roster)
    row.update(valid=not broken, errors=broken, selected=list(out.selected),
               near_misses=[n.figure_id for n in out.near_misses],
               corpus={a.figure_id: a.corpus_suitability.rating for a in out.candidate_assessments})
    if arm == "new" and not broken:
        record = host_cast.cast_record(out, roster)
        left = sum(row["corpus"][f] in host_cast.VIABLE for f in source["ids"] if f not in out.selected)
        row.update(wrote=list(out.alternates), offered=list(record.alternates),
                   fault=record.alternates_fault, left_to_choose=left)
    return row


async def second_four(trace, sources: list[dict]) -> list[dict]:
    roster = host_cast.load_roster()
    new, new_sha = host_cast.load_prompt()
    prompts = {"old": committed_prompt(ONE_FOUR_COMMIT, ONE_FOUR_SHA256), "new": new}
    trace.emit("cast_replay", "system", {
        "test": "second_four", "sources": [s["run_id"] for s in sources], "samples": SECOND_SAMPLES,
        "old_prompt_sha256": ONE_FOUR_SHA256, "new_prompt_sha256": new_sha})
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(source, arm, n):
        async with gate:
            row = await second_four_call(trace, source, arm, n, prompts[arm], roster)
        trace.emit("cast_replay_sample", "host", row)
        return row
    return list(await asyncio.gather(*(one(s, arm, n) for n in range(1, SECOND_SAMPLES + 1)
                                       for s in sources for arm in ("old", "new"))))


def shared(one: list[str], other: list[str]) -> int:
    """How many of the first four two choices have in common, whatever their order."""
    return len(set(one) & set(other))


def fine(row: dict) -> bool:
    """A new reply whose second four can be offered, or is rightly empty."""
    return bool(row["valid"] and not row["fault"]
                and (row["offered"] or row["left_to_choose"] < host_cast.CAST_SIZE))


def verdict(sources: list[dict], rows: list[dict]) -> dict:
    """The rule, fixed before the calls. An invalid reply has no choice, so no pair has it, and a new one
    counts against the second four."""
    by, pairs_a, pairs_b = {}, [], []
    for s in sources:
        mine = [r for r in rows if r["source"] == s["run_id"] and r["valid"]]
        old = [s["selected"], *(r["selected"] for r in mine if r["arm"] == "old")]
        new = [r["selected"] for r in mine if r["arm"] == "new"]
        a = [shared(x, y) for x, y in combinations(old, 2)]
        b = [shared(x, y) for x, y in product(old, new)]
        pairs_a, pairs_b = pairs_a + a, pairs_b + b
        by[s["run_id"]] = {"A": a, "B": b}
    replies = [r for r in rows if r["arm"] == "new"]
    mean_a, mean_b = (sum(p) / len(p) if p else None for p in (pairs_a, pairs_b))
    good = sum(map(fine, replies))
    first = mean_a is not None and mean_b is not None and mean_b >= mean_a - ALLOWED
    second = bool(replies) and good >= ENOUGH * len(replies)
    return {"A": mean_a, "B": mean_b, "pairs": [len(pairs_a), len(pairs_b)], "by_question": by,
            "new_replies": len(replies), "fine": good, "first_four_holds": first,
            "second_four_holds": second, "adopted": first and second}


def check_second(dirs: list[Path]) -> list[dict] | None:
    """Everything before the first call: the frozen inputs, the old prompt, today's roster and seat."""
    try:
        committed_prompt(ONE_FOUR_COMMIT, ONE_FOUR_SHA256)
        sources = [read_frozen(d) for d in dirs]
        ids = [f.figure_id for f in host_cast.load_roster()]
        now = host_cast.role_config("host").model_dump()
        for s in sources:
            if s["ids"] != ids or s["role_config"] != now:
                raise ValueError(f"{s['run_id']}: its roster or its Host's model is not today's")
    except Exception as error:  # noqa: BLE001 — reported, then refused
        print(f"refused: {error}")
        return None
    for s in sources:
        print(f"{s['run_id']}  {', '.join(s['selected'])}")
    print(f"check: ok · {len(sources)} sources · {len(sources) * 2 * SECOND_SAMPLES} calls · old prompt "
          f"{ONE_FOUR_SHA256[:12]}… · new prompt {host_cast.load_prompt()[1][:12]}…")
    return sources


async def live_second(sources: list[dict], out: Path) -> int:
    events, rows, error = [], None, None

    async def work(trace):
        nonlocal rows
        rows = await second_four(trace, sources)
        return {"rows": len(rows)}
    try:
        async for event in relay(work, f"a second four: cast replay of {len(sources)} sources",
                                 render=lambda e: e):
            events.append(event)
    except Exception as exc:  # it is in the trace as run_failed
        error = repr(exc)
    if rows is None:
        print(f"REPLAY FAILED: {error}")
        return 1
    result = verdict(sources, rows)
    out.write_text(json.dumps({
        "trace": events[-1].run_id, "sources": [{k: s[k] for k in ("run_id", "selected", "corpus")}
                                                for s in sources], "rows": rows, "verdict": result},
        indent=1), encoding="utf-8")
    trips = [e.payload for e in events if e.type == "round_trip"]
    print(f"calls {len(trips)} · estimated cost ${sum(t['est_cost_usd'] for t in trips):.6f} · trace "
          f"traces/{events[-1].run_id}")
    print(json.dumps({k: v for k, v in result.items() if k != "by_question"}))
    return 0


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
    parser.add_argument("--second-four", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.second_four:
        if not args.check and args.out is None:
            parser.error("--second-four needs --check or --out FILE")
        sources = check_second(args.trace_dirs)
        if sources is None:
            sys.exit(1)
        sys.exit(0 if args.check else asyncio.run(live_second(sources, args.out)))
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
