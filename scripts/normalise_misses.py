"""The concept normaliser on the Oracle's live misses: what would it have mapped?

    python -m scripts.normalise_misses <trace_dir> [<trace_dir> ...] --check   # no model calls
    python -m scripts.normalise_misses <trace_dir> [<trace_dir> ...]           # live

Evidence for one decision (owner, 2026-12-08): whether to put the normaliser (Decisions O35:
chooser, then confirmer; a pick stands only on the confirmer's yes) into the live Oracle path.
Each item is one (figure, concept) the Oracle looked up and recorded `unmapped` in the given live
runs, kept once. For each: the embedding shortlist, the frozen chooser, and on a pick the frozen
confirmer, exactly as scripts/normalise_probe.py's stage 3 runs them; then where the accepted
sense sits on that figure's compiled Horizon (beyond, unreached or his). One call each, never
retried; an invalid output is recorded, not repaired.

Annotation only, as O35: nothing here enters a run, and the tree does not grow from it. These
concepts have been seen by the design chat, so the result is an observation, not a test. Unlike
normalise_probe, this prints each concept and the sense chosen: the point is to read them.
--check collects the items and builds their shortlists (the local embedding model) and stops.
"""

import argparse
import asyncio
import json
from pathlib import Path
import sys

from core.config import NORMALISE
from core.llm import call_model
from core.runner import relay
from epistemic import horizon
from epistemic import normalise as nz
from scripts import horizon_coverage_probe as hcp

MAX_ITEMS = 40
RUN_CAP_USD = 0.05


def collect(dirs: list[Path]) -> list[dict]:
    """(figure, concept) pairs the Oracle looked up and recorded unmapped, in run order, once."""
    items, seen = [], set()
    for run_dir in dirs:
        for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            if event["type"] != "oracle_request" or not event.get("figure"):
                continue
            payload = event["payload"]
            if payload["lookup"]["kind"] != "unmapped":
                continue
            key = (event["figure"], horizon.norm_term(payload["concept"]))
            if key in seen:
                continue
            seen.add(key)
            items.append({"item_id": f"miss:{len(items) + 1:03d}", "run_id": run_dir.name,
                          "figure": event["figure"], "text": payload["concept"], "gloss": None})
    if len(items) > MAX_ITEMS:
        raise nz.NormaliseError(f"{len(items)} items, more than {MAX_ITEMS}")
    return items


def shortlists(items: list[dict], records: list[dict]) -> dict:
    from retrieval.vectors import get_model
    model = get_model()
    index = nz.build_index(model, records)
    return {i["item_id"]: nz.shortlist(index, model, nz.query_text(i), NORMALISE.shortlist_k)
            for i in items}


async def body(trace, items, shorts, records, call=call_model) -> list[dict]:
    trace.set_run_cap(RUN_CAP_USD, "cli")
    prompt, confirm_prompt = nz.load_prompt(), nz.load_confirm_prompt()
    by_id = {r["sense_id"]: r for r in records}
    compiled = {f: hcp.load_compiled(f) for f in sorted({i["figure"] for i in items})}
    rows = []
    for item in items:
        short = shorts[item["item_id"]]
        result = await call(role="normaliser", instructions=prompt,
                            input_items=[nz.chooser_input(item, short, records)], tools=[],
                            handlers={}, trace=trace, max_round_trips=1,
                            text_format=nz.text_format(short))
        chooser = nz.check_choice(result.message_texts, short)
        confirm = None
        if chooser["status"] == "chose":
            answer = await call(role="normaliser_confirm", instructions=confirm_prompt,
                                input_items=[nz.confirm_input(item, by_id[chooser["sense_id"]])],
                                tools=[], handlers={}, trace=trace, max_round_trips=1,
                                text_format=nz.confirm_format())
            confirm = nz.check_confirm(answer.message_texts)
        final = nz.decide(chooser, confirm)
        row = {**item, "chooser": chooser.get("sense_id") if chooser["status"] == "chose"
               else chooser["status"], "confirm": None if confirm is None else confirm["status"],
               "final": final["status"], "sense_id": final["sense_id"],
               "label": by_id[final["sense_id"]]["label"] if final["sense_id"] else None,
               "place": nz.place(final["sense_id"], compiled[item["figure"]])}
        trace.emit("normalise_miss", "normaliser", row)
        rows.append(row)
    return rows


def show(rows: list[dict]) -> None:
    print("\n--- the Oracle's unmapped lookups, through the normaliser")
    for r in rows:
        chosen = (f"{r['sense_id']} ({r['label']}) → {r['place']}" if r["sense_id"]
                  else f"{r['final']} (chooser {r['chooser']}, confirmer {r['confirm']})")
        print(f"{r['figure']:<20} {r['text']!r:<55} {chosen}")
    mapped = sum(1 for r in rows if r["sense_id"])
    print(f"\nmapped {mapped} of {len(rows)}")


async def live(items, shorts, records) -> int:
    events, error, rows = [], None, None

    async def work(trace):  # relay records the return value as an event payload: a dict
        nonlocal rows
        rows = await body(trace, items, shorts, records)
        return {"items": len(rows), "mapped": sum(1 for r in rows if r["sense_id"])}

    try:
        async for event in relay(work, f"normaliser on {len(items)} Oracle misses",
                                 render=lambda e: e):
            events.append(event)
    except Exception as exc:  # recorded in the trace as run_failed
        error = repr(exc)
    if error or rows is None:
        print(f"RUN FAILED: {error}")
        return 1
    show(rows)
    trips = [e.payload for e in events if e.type == "round_trip"]
    print(f"calls {len(trips)} · estimated cost ${sum(t['est_cost_usd'] for t in trips):.6f}"
          f" · trace traces/{events[-1].run_id}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    nz.load_prompt(), nz.load_confirm_prompt()  # both frozen prompts, hash-checked, before work
    items = collect(args.trace_dirs)
    records = nz.sense_records(horizon.load_tree(horizon.HORIZONS_DIR)[1])
    shorts = shortlists(items, records)
    print(f"items {len(items)} · senses {len(records)} · shortlist k {NORMALISE.shortlist_k}")
    for i in items:
        print(f"  {i['figure']:<20} {i['text']!r}")
    if args.check:
        sys.exit(0)
    sys.exit(asyncio.run(live(items, shorts, records)))


if __name__ == "__main__":
    main()
