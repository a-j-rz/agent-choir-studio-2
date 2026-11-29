"""Run one deliberation from the command line: the Host, then the Choir, then the Editor.

    python -m scripts.run_deliberation --prepare          # no model calls: build missing vector caches
    python -m scripts.run_deliberation --check            # no model calls: would a run load every figure?
    python -m scripts.run_deliberation "<question>"       # live: --check, then one deliberation run

It adds no run logic: a live run is choir.deliberation.deliberation_run (condition A) through
core.runner.relay, as host_probe runs host_run. --prepare and --check make no model calls and
write no trace; they need the embedding model in the local Hugging Face cache (vector_probe
--download). --check is the guard before any paid call: the Horizon pre-flight, then, for every
built figure, the exact load a run's lane makes (allow_build=False). A live run is one run,
never retried, whatever happens.
"""

import argparse
import asyncio
from functools import partial
import json
import sys
import time

from choir.deliberation import deliberation_run, horizon_preflight
from core.events import Event
from core.runner import relay
from core.trace import TRACES_DIR
from host.cast import load_roster
from retrieval import hybrid, vectors


def line(event: Event) -> str:
    p = event.payload
    if event.type == "round_trip":
        d = (f"{p['latency_s']}s · in {p['input_tokens']} / out {p['output_tokens']} "
             f"(reasoning {p['reasoning_tokens']}) · ${p['est_cost_usd']:.6f}"
             + (" · OFFLINE CANNED" if p.get("offline_canned") else ""))
    elif event.type in ("host_bound", "host_score_bound", "host_cast_bound"):
        d = f"{p['prompt_file']} sha256 {p['prompt_sha256'][:12]}… · {p['role_config']}"
    elif event.type == "host_scoring":
        d = f"totals {p['unit_totals']} · governing unit {p['governing_unit']} · {p['rule']} · {p['score_status']}"
    else:
        d = json.dumps(p, ensure_ascii=False)[:200]
    return f"#{event.seq:<3} {event.type:<22} {event.role:<7} {d}"


def built_figures() -> list[str]:
    return [f.figure_id for f in load_roster() if f.corpus == "built"]


def local_model():
    """The embedding model from the local cache, or None after saying why."""
    try:
        return vectors.get_model()
    except Exception as error:  # noqa: BLE001 — any load failure means no run can embed
        print(f"embedding model unavailable locally: {error!r}\n"
              "fetch it once with: python -m scripts.vector_probe --download")
        return None


def prepare() -> int:
    """Build any missing or stale vector cache for every built figure. No model calls."""
    model = local_model()
    if model is None:
        return 1
    for figure_id in built_figures():
        started = time.perf_counter()
        figure = hybrid.load_figure(figure_id, model, allow_build=True)
        cache = figure["cache"]
        status = "already present" if cache["status"] == "hit" else f"built now ({cache['reason']})"
        print(f"{figure_id:<20} {len(figure['chunks']):>5} chunks · cache {status} · "
              f"chunks_sha256 {figure['vectors']['meta']['chunks_sha256']} · "
              f"{time.perf_counter() - started:.1f} s")
    return 0


def check() -> int:
    """Would a run load every figure? The Horizon pre-flight, then each lane's load. No model calls."""
    problems = []
    try:
        horizon_preflight()
    except RuntimeError as error:
        problems.append(str(error))
    model = local_model()
    if model is None:
        return 1
    for figure_id in built_figures():
        try:
            figure = hybrid.load_figure(figure_id, model, allow_build=False)
        except Exception as error:  # noqa: BLE001 — every failure is reported, then the check fails
            problems.append(f"{figure_id}: {type(error).__name__}: {error}")
            continue
        print(f"{figure_id:<20} {len(figure['chunks']):>5} chunks · cache {figure['cache']['status']}")
    for problem in problems:
        print(f"FAIL  {problem}")
    print("check: ok" if not problems else f"check: FAILED ({len(problems)})")
    return 0 if not problems else 1


async def live(question: str) -> int:
    """--check, then exactly one deliberation run. Never a retry."""
    if check() != 0:
        print("no run started: --check failed (0 model calls)")
        return 1
    events, error = [], None
    try:
        async for event in relay(partial(deliberation_run, question=question, condition="A"),
                                 "deliberation run (first live four-figure run)",
                                 render=lambda e: e):
            print(line(event), flush=True)
            events.append(event)
    except Exception as exc:  # the run failed; it is in the trace as run_failed
        error = repr(exc)
    if not events:
        print(f"RUN FAILED before any event: {error}")
        return 1
    if error:
        print(f"RUN FAILED: {error}")
    run_id = events[-1].run_id
    summary = json.loads((TRACES_DIR / run_id / "summary.json").read_text(encoding="utf-8"))
    notes = summary.get("annotations", {})

    record = next((e.payload for e in events if e.type == "host_decision_record"), None)
    baseline = next((e.payload for e in events if e.type == "independent_baseline"), None)
    failures = {e.figure: e.payload.get("failure_class") for e in events if e.type == "figure_failed"}
    trips = [e.payload for e in events if e.type == "round_trip"]

    print("\n--- run")
    print(f"outcome      {notes.get('outcome') or notes.get('host_outcome')}")
    scoring = (record or {}).get("scoring")
    print(f"topology     {scoring['topology']} · {scoring['rule']}" if scoring else "topology     -")
    cast = (record or {}).get("cast")
    print(f"cast         {', '.join(cast['output']['selected'])}" if cast else "cast         -")
    if baseline:
        for figure_id, status in baseline["figures"].items():
            extra = f" ({failures[figure_id]})" if figure_id in failures else ""
            print(f"  {figure_id:<20} {status}{extra}")
        print(f"choir        {baseline['run_outcome']}")
    editor_invalid = any(e.type == "editor_invalid" for e in events)
    print(f"editor       {notes.get('disposition') or ('invalid' if editor_invalid else 'did not run')}")
    print(f"calls        {len(trips)} · estimated cost ${sum(t['est_cost_usd'] for t in trips):.6f}")
    print(f"last event   {events[-1].type}")
    print(f"trace: traces/{run_id}")
    return 0 if events[-1].type == "run_complete" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if sum((args.prepare, args.check, args.question is not None)) != 1:
        parser.error("give exactly one of --prepare, --check or a question")
    if args.prepare:
        sys.exit(prepare())
    if args.check:
        sys.exit(check())
    sys.exit(asyncio.run(live(args.question)))


if __name__ == "__main__":
    main()
