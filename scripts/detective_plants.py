"""The Detective's catch-rate test: planted copies and clean controls (6f.3; Decisions L13).

    python -m scripts.detective_plants --manifest plants.json --seal <sha256> [--out DIR] [--run]

Before anything else, it verifies the manifest's SHA-256 against --seal, and refuses on any
difference. The manifest is {"plants": [plant, …], "controls": [run_id, …]}; a plant is as in
choir.plants. For each plant it compiles the source run's input, applies the plant, and writes
<plant_id>.detective_input.json. For each control it writes the unplanted compiled input,
<run_id>.detective_input.json. All files go to --out, never inside a trace, each with its SHA-256.

--run (stage 2 only; live): runs the Detective once on every planted copy and every control, then
scores the plants. It prints per plant caught / kind / by, and the totals; per control, its soft
findings and notices. Without --run, no model is called.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from choir.detective_input import compile_detective_input
from choir.plants import apply_plant, score
from core.trace import TRACES_DIR, RunTrace
from scripts.detective import ReplayRefused, check_out, default_out


class SealRefused(ValueError):
    pass


def verify_seal(manifest: Path, seal: str) -> bytes:
    data = manifest.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != seal.lower():
        raise SealRefused(f"manifest SHA-256 {actual} does not match the seal {seal}")
    return data


def build(manifest: dict, out: Path, traces: Path = TRACES_DIR) -> list[dict]:
    """Every planted copy and control, written once; returns [{name, kind, plant, sha256, path}]."""
    out.mkdir(parents=True, exist_ok=True)
    compiled: dict[str, bytes] = {}

    def source(run_id: str) -> bytes:
        if run_id not in compiled:
            compiled[run_id] = compile_detective_input(traces / run_id)
        return compiled[run_id]

    items = []
    for plant in manifest["plants"]:
        data = apply_plant(source(plant["source_run"]), plant)
        items.append({"name": plant["plant_id"], "kind": "plant", "plant": plant, "data": data})
    for run_id in manifest["controls"]:
        items.append({"name": run_id, "kind": "control", "plant": None, "data": source(run_id)})
    for item in items:
        path = out / f"{item['name']}.detective_input.json"
        with path.open("xb") as f:  # write once
            f.write(item["data"])
        item.update(path=path, sha256=hashlib.sha256(item["data"]).hexdigest())
    return items


async def run_all(items: list[dict], out: Path) -> None:  # stage 2: live
    from choir.detective_model import run_model_pass
    for item in items:
        trace = RunTrace(root=out)
        try:
            item["section"] = await run_model_pass(trace, item["data"])
        finally:
            trace.finish("complete")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--seal", required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--run", action="store_true", help="live: run and score (stage 2)")
    args = parser.parse_args(argv)
    try:
        data = verify_seal(args.manifest, args.seal)  # before anything else
    except (OSError, SealRefused) as error:
        print(f"REFUSED  {error}")
        return 2
    manifest = json.loads(data)
    try:
        out = check_out(args.out or default_out(),
                        [TRACES_DIR / p["source_run"] for p in manifest["plants"]]
                        + [TRACES_DIR / c for c in manifest["controls"]])
        items = build(manifest, out)
    except (ReplayRefused, ValueError, KeyError, OSError) as error:
        print(f"REFUSED  {error!r}")
        return 2
    print(f"seal ok · {len(manifest['plants'])} plants · {len(manifest['controls'])} controls")
    for item in items:
        print(f"  {item['kind']:<8} {item['name']:<28} {item['sha256'][:12]}…")
    if not args.run:
        print("built only: no model call (--run is stage 2)")
        return 0
    asyncio.run(run_all(items, out))
    caught = 0
    for item in items:
        if item["kind"] == "plant":
            s = score(item["plant"], item["section"])
            caught += s["caught"]
            by = s["by"]["quote"][:60] if s["by"] else "-"
            print(f"  plant   {item['name']:<28} caught {s['caught']!s:<5} kind "
                  f"{s['kind_matched']!s:<5} by {by}")
        else:
            sec = item["section"]
            print(f"  control {item['name']:<28} {sec['status']} soft {sec.get('soft_count')} "
                  f"notices {len(sec.get('notices', []))}")
    print(f"caught {caught} of {len(manifest['plants'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
