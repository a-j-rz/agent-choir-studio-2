"""7b.2 stage 1, Part A: the baseline from the 7b.1 traces. Read only; no model call, no write.

    python -m scripts.baseline_7b2

Selects every live run whose events hold `fact_pack_shown` (offline probe runs, whose responses
are scripted, are counted and left out) and prints for each, in full, in plain text:

    1  run id, topology, and the 7b.1 arm where the trace (annotation paired_with) or
       paired_7b1's output (traces/paired_7b1/batch.json) records one
    2  the pack's view text exactly as the figures saw it (choir_input.fact_pack.view_text)
    3  every valid Detective finding of kind modern_knowledge: turn, quote, and numbers_in_pack
       (the quote holds at least one number and every number in it occurs in the view text,
       by research.factpack.numbers). A candidate marker, not a verdict
    4  the Editor's answer_class per figure beside that figure's last-turn status, and how many
       figures were declined_on_evidence while their last turn was grounded
    5  Groundedness counts from detective.json

Then the totals, and for each 7b.1 pair it can identify, arm A's modern_knowledge count beside
arm B's.
"""

import json
from pathlib import Path

from research.factpack import numbers
from scripts.run_report import liveness

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
COUNTS = ("traced", "unsupported", "untraced", "inconsistent")


def events_of(run_dir: Path) -> list[dict]:
    return [json.loads(line) for line in
            (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def pairs() -> dict[str, str]:
    """arm A run id → arm B run id, from paired_7b1's output and from arm B's own annotation.
    Every pair, live or scripted: main() keeps those whose arm A is live."""
    found = {}
    for p in read_json(TRACES / "paired_7b1" / "batch.json") or []:
        if p.get("a") and p.get("b"):
            found[p["a"]] = p["b"]
    for d in TRACES.iterdir():
        summary = read_json(d / "summary.json") if d.is_dir() else None
        a = ((summary or {}).get("annotations") or {}).get("paired_with")
        if a:
            if found.get(a, d.name) != d.name:
                raise ValueError(f"{a}: batch.json pairs it with {found[a]}, {d.name}'s trace "
                                 "with itself")
            found[a] = d.name
    return found


def modern_findings(detective: dict | None) -> list[dict] | None:
    """The model pass's valid findings of kind modern_knowledge, or None when it did not run."""
    mp = (detective or {}).get("model_pass") or {}
    if mp.get("status") != "ok":
        return None
    return [f for fs in mp["soft_findings_by_turn"].values() for f in fs
            if f["kind"] == "modern_knowledge"]


def numbers_in_pack(quote: str, view_numbers: set[str]) -> bool:
    found = numbers(quote)
    return bool(found) and all(n in view_numbers for n in found)


def last_status(events: list[dict]) -> dict[str, str]:
    """Each figure's status in its last contributed turn."""
    out = {}
    for e in events:
        if e["type"] == "contribution":
            out[e["figure"]] = e["payload"]["contribution"]["status"]
        elif e["type"] == "ring_turn":
            out[e["figure"]] = e["payload"]["turn"]["status"]
    return out


def report_run(run_dir: Path, arm: str) -> dict:
    events = events_of(run_dir)
    summary = read_json(run_dir / "summary.json") or {}
    topology = (summary.get("annotations") or {}).get("topology")
    choir_input = next(e["payload"] for e in events if e["type"] == "choir_input")
    view = choir_input["fact_pack"]["view_text"]
    view_numbers = set(numbers(view))
    detective = read_json(run_dir / "detective.json")
    findings = modern_findings(detective)
    output = (read_json(run_dir / "editor_output.json") or {}).get("parsed")
    classes = ({f["figure_id"]: f["answer_class"] for f in output["audit"]["figures"]}
               if output else {})
    statuses = last_status(events)

    print(f"=== {run_dir.name}")
    print(f"topology: {topology}")
    print(f"7b.1 arm: {arm}")
    print("view text, as the figures saw it:")
    for line in view.splitlines():
        print(f"    {line}")
    flagged = 0
    if findings is None:
        print("modern_knowledge findings: model pass did not run")
    else:
        print(f"modern_knowledge findings (valid): {len(findings)}")
        for f in findings:
            flag = numbers_in_pack(f["quote"], view_numbers)
            flagged += flag
            print(f"  - turn {f['turn']['figure_id']} round {f['turn']['round']} · "
                  f"numbers_in_pack {str(flag).lower()}")
            print(f"    quote: {f['quote']}")
    declined_grounded = 0
    print("Editor answer_class · last-turn status:")
    for fid in dict.fromkeys([*classes, *statuses]):
        cls, st = classes.get(fid, "(no Editor output)"), statuses.get(fid, "(no turn)")
        declined_grounded += cls == "declined_on_evidence" and st == "grounded"
        print(f"  {fid}: {cls} · {st}")
    print(f"declined_on_evidence on a grounded last turn: {declined_grounded}")
    g = ((detective or {}).get("model_pass") or {}).get("groundedness")
    if g is None:
        print("Groundedness: not assessed")
    else:
        print("Groundedness: " + " · ".join(f"{k} {g.get(k, 0)}" for k in COUNTS)
              + f" · ratio {g.get('ratio')}")
    print()
    return {"modern": None if findings is None else len(findings), "flagged": flagged,
            "declined_grounded": declined_grounded,
            "groundedness": {k: (g or {}).get(k, 0) for k in COUNTS}}


def main() -> int:
    every_pair = pairs()
    # Arm A decides: arm B replays arm A's Host (ids "replay:…"), so liveness() never calls a
    # real arm B live.
    paired = {a: b for a, b in every_pair.items() if liveness(TRACES / a) == "live"}
    arm_of = {a: f"A (paired with {b})" for a, b in paired.items()}
    arm_of |= {b: f"B (paired with {a})" for a, b in paired.items()}
    selected, scripted = [], 0
    for d in sorted(TRACES.iterdir()):
        if not (d.is_dir() and (d / "events.jsonl").is_file()):
            continue
        if '"fact_pack_shown"' not in (d / "events.jsonl").read_text(encoding="utf-8"):
            continue
        if liveness(d) != "live":
            scripted += 1
            continue
        selected.append(d)
    print(f"runs with fact_pack_shown: {len(selected) + scripted} · live {len(selected)} · "
          f"offline probe runs left out {scripted}\n")
    results = {d.name: report_run(d, arm_of.get(d.name, "none recorded")) for d in selected}

    print("=== totals")
    assessed = [r for r in results.values() if r["modern"] is not None]
    print(f"runs: {len(results)} · with a model pass: {len(assessed)}")
    print(f"modern_knowledge findings: {sum(r['modern'] for r in assessed)} · "
          f"numbers_in_pack true: {sum(r['flagged'] for r in assessed)}")
    print(f"declined_on_evidence on a grounded last turn: "
          f"{sum(r['declined_grounded'] for r in results.values())}")
    print("Groundedness: " + " · ".join(
        f"{k} {sum(r['groundedness'][k] for r in results.values())}" for k in COUNTS))
    print(f"pairs (modern_knowledge, arm A · arm B): {len(paired)} live; "
          f"{len(every_pair) - len(paired)} offline probe pair(s) left out")
    for a, b in sorted(paired.items()):
        b_det = read_json(TRACES / b / "detective.json")
        b_findings = modern_findings(b_det)
        a_count = (results.get(a) or {}).get("modern")
        print(f"  {a} · {b}: {a_count if a_count is not None else 'not assessed'} · "
              f"{len(b_findings) if b_findings is not None else 'not assessed'}")
    print("\nnetwork calls: 0 · files written: 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
