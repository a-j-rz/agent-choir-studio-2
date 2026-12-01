"""Compare the audits of Editor arms on one frozen input, field by field. Offline, not blind.

    python -m scripts.editor_compare <trace_dir> <trace_dir> [<trace_dir> …]

For the Editor split test (6e; Decisions L11): evidence beside the rule, not part of it. Run it
only after both blind readings are sealed: it names every arm. Refuses unless every trace holds
an editor_input and all share one SHA-256. Prints, per figure, answer_class, each evidence
verdict, gate_check.borne_out, declaration_fit.fit and the count of modern_knowledge; across the
audit, the disagreement count and kinds, consensus.counterfeit and topology.value; how many fields
every arm agrees on, and each pair; then per arm the tokens (input, output, reasoning), latency
and cost of its own Editor calls. An arm that reused an audit (audit_from) shows its own cost and
the arm's full cost, the source's audit call added. It prints no synthesis text.
"""

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

from core.trace import EDITOR_AUDIT_FILE, EDITOR_OUTPUT_FILE


def events_of(trace_dir: Path) -> list[dict]:
    return [json.loads(l) for l in
            (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def editor_trips(events: list[dict], after: str | None = None,
                 before: str | None = None) -> list[dict]:
    """The Editor's round trips, optionally only those between two event types (by seq)."""
    seqs = {e["type"]: e["seq"] for e in events}
    lo = seqs.get(after, -1) if after else -1
    hi = seqs.get(before, float("inf")) if before else float("inf")
    return [e["payload"] for e in events
            if e["type"] == "round_trip" and e["role"] == "editor" and lo < e["seq"] < hi]


def load_arm(trace_dir: Path) -> dict:
    """One arm: its input SHA-256, its audit (the assembled output's, else the audit call's),
    its shape and its Editor calls. Raises ValueError naming the trace."""
    events = events_of(trace_dir)
    inputs = [e["payload"]["sha256"] for e in events if e["type"] == "editor_input"]
    if len(inputs) != 1:
        raise ValueError(f"{trace_dir.name}: {len(inputs)} editor_input events; exactly one")
    audit = None
    for name in (EDITOR_OUTPUT_FILE, EDITOR_AUDIT_FILE):
        path = trace_dir / name
        if path.is_file():
            parsed = json.loads(path.read_text(encoding="utf-8"))["parsed"]
            if parsed is not None:
                audit = parsed["audit"] if name == EDITOR_OUTPUT_FILE else parsed
                break
    split = [e["payload"] for e in events if e["type"] == "editor_split"]
    audit_from = split[0]["audit_from"] if split else None
    output = [e["payload"] for e in events if e["type"] == "editor_output"]
    arm = {"run_id": trace_dir.name, "input_sha256": inputs[0], "audit": audit,
           "shape": "split" if split else "one_call", "audit_from": audit_from,
           "valid": bool(output and output[0]["valid"]), "own": editor_trips(events),
           "source_audit": []}
    if audit_from:  # the reused audit's own call, from its source trace
        source = trace_dir.parent / audit_from
        arm["source_audit"] = editor_trips(events_of(source), "editor_audit_bound",
                                           "editor_audit_output")
    return arm


def fields(audit: dict | None) -> dict[str, str]:
    """The compared fields of one audit, flattened to label → value."""
    if audit is None:
        return {}
    out: dict[str, str] = {}
    for f in audit["figures"]:
        fid = f["figure_id"]
        out[f"{fid} · answer_class"] = f["answer_class"]
        for e in f["evidence"]:
            out[f"{fid} · evidence {e['passage_id']}"] = e["verdict"]
        out[f"{fid} · gate_check.borne_out"] = (str(f["gate_check"]["borne_out"]).lower()
                                                if f["gate_check"] else "null")
        fit = f.get("declaration_fit")
        out[f"{fid} · declaration_fit"] = fit["fit"] if fit else "null"
        out[f"{fid} · modern_knowledge (count)"] = str(len(f["modern_knowledge"]))
    out["disagreements (count)"] = str(len(audit["disagreements"]))
    out["disagreements (kinds)"] = ", ".join(sorted(d["kind"] for d in audit["disagreements"])) or "-"
    out["consensus.counterfeit"] = str(audit["consensus"]["counterfeit"]).lower()
    if "topology" in audit:
        out["topology.value"] = audit["topology"]["value"]
    return out


def totals(trips: list[dict]) -> dict[str, float]:
    return {"calls": len(trips),
            "input": sum(t["input_tokens"] for t in trips),
            "output": sum(t["output_tokens"] for t in trips),
            "reasoning": sum(t["reasoning_tokens"] for t in trips),
            "latency_s": round(sum(t["latency_s"] for t in trips), 3),
            "cost_usd": sum(t["est_cost_usd"] for t in trips)}


def compare(trace_dirs: list[Path]) -> int:
    try:
        arms = [load_arm(d) for d in trace_dirs]
    except (OSError, ValueError, KeyError) as error:
        print(f"FAIL  {error}")
        return 1
    if len({a["input_sha256"] for a in arms}) != 1:
        print("FAIL  the traces do not share one editor_input: "
              + ", ".join(f"{a['run_id']} {a['input_sha256'][:12]}…" for a in arms))
        return 1
    labels = [f"{chr(65 + i)}" for i in range(len(arms))]
    print(f"input sha256  {arms[0]['input_sha256']}")
    for label, a in zip(labels, arms):
        reused = f" · audit from {a['audit_from']}" if a["audit_from"] else ""
        print(f"arm {label}         {a['run_id']} · {a['shape']}{reused} · output "
              f"{'valid' if a['valid'] else 'INVALID'}"
              + ("" if a["audit"] is not None else " · no audit parsed"))

    per_arm = [fields(a["audit"]) for a in arms]
    rows = list(dict.fromkeys(k for f in per_arm for k in f))
    width = max([len(r) for r in rows] + [10])
    print(f"\n{'field':<{width}}  " + "  ".join(f"{l:<24}" for l in labels) + "  same")
    agree = 0
    for row in rows:
        values = [f.get(row, "-") for f in per_arm]
        same = len(set(values)) == 1
        agree += same
        print(f"{row:<{width}}  " + "  ".join(f"{v:<24}" for v in values)
              + f"  {'yes' if same else 'NO'}")
    print(f"\nall arms agree on {agree} of {len(rows)} fields")
    for (i, a), (j, b) in combinations(enumerate(per_arm), 2):
        n = sum(1 for row in rows if a.get(row, "-") == b.get(row, "-"))
        print(f"{labels[i]} and {labels[j]} agree on {n} of {len(rows)} fields")

    print("\ncost (Editor calls; reasoning is inside output)")
    for label, a in zip(labels, arms):
        own = totals(a["own"])
        print(f"arm {label}  own   {own['calls']} call(s) · in {own['input']} · out {own['output']} "
              f"(reasoning {own['reasoning']}) · {own['latency_s']} s · ${own['cost_usd']:.6f}")
        if a["audit_from"]:
            full = totals(a["own"] + a["source_audit"])
            print(f"arm {label}  full  {full['calls']} call(s) · in {full['input']} · out "
                  f"{full['output']} (reasoning {full['reasoning']}) · {full['latency_s']} s · "
                  f"${full['cost_usd']:.6f}  (with the reused audit's call)")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    args = parser.parse_args()
    if len(args.trace_dirs) < 2:
        parser.error("two or more traces")
    sys.exit(compare(args.trace_dirs))


if __name__ == "__main__":
    main()
