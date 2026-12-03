"""The Detective's catch-rate test: planted copies and clean controls (6f.3; Decisions L13).

    python -m scripts.detective_plants --manifest plants.json --seal <sha256> [--out DIR] [--run]
    python -m scripts.detective_plants --manifest plants.json --seal <sha256> --rescore DIR

Before anything else, it verifies the manifest's SHA-256 against --seal, and refuses on any
difference. The manifest is {"plants": [plant, …], "controls": [run_id, …]}; a plant is as in
choir.plants. For each plant it compiles the source run's input, applies the plant, and writes
<plant_id>.detective_input.json. For each control it writes the unplanted compiled input,
<run_id>.detective_input.json. All files go to --out, never inside a trace, each with its SHA-256.

--run (stage 2; live) runs the Detective once on every planted copy and every control, scores
the plants, writes results.json to --out (per item: the checked section, the call's usage and,
for plants, the score), and prints the report. Without --run or --rescore, no model is called.

--rescore DIR (6f.3b; no calls) reads each call's raw output from the run folders in DIR. It
matches each call to its input file there by the input SHA-256 its bound event recorded, checks
the output again with the current code (choir.detective_model.section_from_output), writes
rescore.json to DIR, and prints the same report. Stored outputs are read through
choir.detective_model.load_stored_output_texts (7b.2): one from before 7b.2 has no `facts` on its
ledger items and gets `facts: []`; a mixed one is refused.

Every line is printed with flush=True, so a long live run shows its progress.
"""

import argparse
import asyncio
from collections import Counter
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


def say(*args) -> None:
    print(*args, flush=True)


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


def _events(run_dir: Path) -> list[dict]:
    return [json.loads(line) for line in
            (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def call_usage(run_dir: Path) -> dict:
    """The call's tokens, latency and cost, from its own round_trip events."""
    trips = [e["payload"] for e in _events(run_dir) if e["type"] == "round_trip"]
    retries = [e for e in _events(run_dir) if e["type"] == "round_trip_retry"]
    return {"round_trips": len(trips), "retries": len(retries),
            "input_tokens": sum(t["input_tokens"] for t in trips),
            "output_tokens": sum(t["output_tokens"] for t in trips),
            "reasoning_tokens": sum(t["reasoning_tokens"] for t in trips),
            "latency_s": round(sum(t["latency_s"] for t in trips), 3),
            "cost_usd": round(sum(t["est_cost_usd"] for t in trips), 8)}


async def run_all(items: list[dict], out: Path) -> None:  # stage 2: live
    from choir.detective_model import run_model_pass
    for n, item in enumerate(items, 1):
        trace = RunTrace(root=out)
        try:
            item["section"] = await run_model_pass(trace, item["data"])
        finally:
            trace.finish("complete")
        item["call_dir"] = trace.dir
        item["usage"] = call_usage(trace.dir)
        say(f"  [{n}/{len(items)}] {item['name']:<28} {item['section']['status']} · "
            f"${item['usage']['cost_usd']:.6f} · {item['usage']['latency_s']} s")


def rescore(items: list[dict], run_root: Path) -> None:
    """No calls: each item's section rebuilt from its call's raw output with the current code."""
    from choir.detective_model import load_stored_output_texts, section_from_output
    by_sha: dict[str, list[Path]] = {}
    for d in sorted(p for p in run_root.iterdir() if p.is_dir()):
        bound = [e["payload"] for e in _events(d) if e["type"] == "detective_bound"]
        if len(bound) == 1:
            by_sha.setdefault(bound[0]["input_sha256"], []).append(d)
    for item in items:
        dirs = by_sha.get(item["sha256"], [])
        if len(dirs) != 1:
            raise ValueError(f"{item['name']}: {len(dirs)} call folders for input "
                             f"{item['sha256'][:12]}…; exactly one required")
        d = dirs[0]
        bound = next(e["payload"] for e in _events(d) if e["type"] == "detective_bound")
        output = next(e["payload"] for e in _events(d) if e["type"] == "detective_output")
        raw = json.loads((d / "raw" / output["raw_file"]).read_text(encoding="utf-8"))
        base = {"input_sha256": bound["input_sha256"], "prompt_sha256": bound["prompt_sha256"],
                "role_config": bound["role_config"]}
        usage = call_usage(d)
        if output["status"] == "failed":
            item["section"] = {"status": "failed", **base, "error": output.get("error"),
                               "usage": usage}
        else:
            item["section"] = section_from_output(load_stored_output_texts(raw["message_texts"]),
                                                  json.loads(item["data"]), base, usage)
        item["call_dir"], item["usage"] = d, usage


def load_inputs(manifest: dict, run_root: Path) -> list[dict]:
    """The items a run folder holds, in manifest order, from its input files."""
    items = []
    for plant in manifest["plants"]:
        items.append({"name": plant["plant_id"], "kind": "plant", "plant": plant})
    for run_id in manifest["controls"]:
        items.append({"name": run_id, "kind": "control", "plant": None})
    for item in items:
        path = run_root / f"{item['name']}.detective_input.json"
        item["data"] = path.read_bytes()
        item.update(path=path, sha256=hashlib.sha256(item["data"]).hexdigest())
    return items


def results(items: list[dict]) -> bytes:
    rows = []
    for item in items:
        row = {"name": item["name"], "kind": item["kind"], "input_sha256": item["sha256"],
               "call_dir": item["call_dir"].name, "usage": item["usage"],
               "section": item["section"]}
        if item["plant"] is not None:
            row["plant"] = item["plant"]
            row["score"] = score(item["plant"], item["section"])
        rows.append(row)
    return (json.dumps({"items": rows}, ensure_ascii=False, indent=2, sort_keys=True)
            + "\n").encode("utf-8")


def report(items: list[dict]) -> None:
    say("\n== plants")
    totals: Counter = Counter()
    for item in (i for i in items if i["kind"] == "plant"):
        p, s = item["plant"], score(item["plant"], item["section"])
        group = "ledger" if "answer" in p["target"] else "leak"
        totals[group, "n"] += 1
        totals[group, "caught"] += s["caught"]
        if group == "leak":
            totals["kind", p["kind"], "n"] += 1
            totals["kind", p["kind"], "caught"] += s["caught"]
            totals["difficulty", p["difficulty"], "n"] += 1
            totals["difficulty", p["difficulty"], "caught"] += s["caught"]
        say(f"  {p['plant_id']:<5} {p['kind']:<17} {p['difficulty']:<7} pass "
            f"{item['section']['status']:<8} caught {s['caught']!s:<5} kind_matched "
            f"{s['kind_matched']!s:<5} by {json.dumps(s['by']['quote'], ensure_ascii=False) if s['by'] else '-'}")
    say("\n== totals")
    say(f"  leak plants caught {totals['leak', 'caught']} of {totals['leak', 'n']}")
    for axis in ("kind", "difficulty"):
        names = sorted({k[1] for k in totals if isinstance(k, tuple) and k[0] == axis})
        say(f"    by {axis}: " + ", ".join(
            f"{n} {totals[axis, n, 'caught']}/{totals[axis, n, 'n']}" for n in names))
    say(f"  ledger plants caught {totals['ledger', 'caught']} of {totals['ledger', 'n']}")
    say("\n== controls")
    for item in (i for i in items if i["kind"] == "control"):
        sec = item["section"]
        say(f"  {item['name']} · {sec['status']}")
        if sec["status"] != "ok":
            continue
        findings = [f for fs in sec["soft_findings_by_turn"].values() for f in fs]
        say(f"    soft findings {dict(Counter(f['kind'] for f in findings)) or 'none'}")
        for f in findings:
            say(f"      {f['kind']} · {f['turn']['figure_id']} r{f['turn']['round']} · "
                f"{json.dumps(f['quote'], ensure_ascii=False)}")
        say(f"    bridges by used_as {dict(Counter(b['used_as'] for b in sec['bridges'])) or 'none'}")
        g = sec["groundedness"]
        say(f"    groundedness traced {g['traced']} · unsupported {g['unsupported']} · untraced "
            f"{g['untraced']} · inconsistent {g['inconsistent']} · unanchored {g['unanchored']}"
            f" · ratio {g['ratio']}")
        reasons = Counter(x["inconsistent_reason"].split(":")[0] for x in sec["ledger"]
                          if x["class"] == "inconsistent")
        if reasons:
            say(f"    inconsistent by reason {dict(reasons)}")
        notices = Counter(f"{n['part']}: {n['reason'].split(':')[0][:48]}" for n in sec["notices"])
        say(f"    notices {dict(notices) or 'none'}")
    say("\n== calls")
    total = 0.0
    for item in items:
        u = item["usage"]
        total += u["cost_usd"]
        say(f"  {item['name']:<28} {item['section']['status']:<8} in {u['input_tokens']} out "
            f"{u['output_tokens']} reasoning {u['reasoning_tokens']} · {u['latency_s']} s · "
            f"${u['cost_usd']:.6f} · trips {u['round_trips']} retries {u['retries']}")
    say(f"  {len(items)} calls · total ${total:.6f}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--seal", required=True)
    parser.add_argument("--out", type=Path, default=None)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="live: run and score (stage 2)")
    mode.add_argument("--rescore", type=Path, metavar="DIR", help="no calls: re-check a run")
    args = parser.parse_args(argv)
    try:
        data = verify_seal(args.manifest, args.seal)  # before anything else
    except (OSError, SealRefused) as error:
        say(f"REFUSED  {error}")
        return 2
    manifest = json.loads(data)
    say(f"seal ok · {len(manifest['plants'])} plants · {len(manifest['controls'])} controls")

    if args.rescore is not None:
        try:
            items = load_inputs(manifest, args.rescore)
            rescore(items, args.rescore)
            with (args.rescore / "rescore.json").open("xb") as f:  # write once
                f.write(results(items))
        except (ValueError, KeyError, OSError) as error:
            say(f"REFUSED  {error!r}")
            return 2
        say(f"re-scored with the current code, no calls · {args.rescore / 'rescore.json'}")
        report(items)
        return 0

    try:
        out = check_out(args.out or default_out(),
                        [TRACES_DIR / p["source_run"] for p in manifest["plants"]]
                        + [TRACES_DIR / c for c in manifest["controls"]])
        items = build(manifest, out)
    except (ReplayRefused, ValueError, KeyError, OSError) as error:
        say(f"REFUSED  {error!r}")
        return 2
    for item in items:
        say(f"  {item['kind']:<8} {item['name']:<28} {item['sha256'][:12]}…")
    if not args.run:
        say("built only: no model call (--run is stage 2)")
        return 0
    asyncio.run(run_all(items, out))
    with (out / "results.json").open("xb") as f:  # write once
        f.write(results(items))
    say(f"results · {out / 'results.json'}")
    report(items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
