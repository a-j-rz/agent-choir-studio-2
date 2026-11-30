"""Print one token-ring trace in the terminal, so the owner can read a ring before any view (6b).

    python -m scripts.show_ring traces/<run_id>          # per round: who spoke, what they did
    python -m scripts.show_ring traces/<run_id> --full   # adds reasoning and extrapolation

Reads ring.json and events.jsonl only: no model, deterministic. Per round: the seat order; per
turn the speaker, status, declarations, position in full, stances, question, challenges and moves
with their registered ids, the answer, consulted_oracle and the figure's own Oracle concepts, and
any notices; then the stop record. At the end: challenge end states, totals and the outcome.
An aborted run has no ring.json: it is printed from events.jsonl alone, and says so.
"""

import argparse
import json
from pathlib import Path
import sys
import textwrap

WIDTH = 100


def load(trace_dir: Path):
    events = [json.loads(line) for line in
              (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    ring_path = trace_dir / "ring.json"
    ring = json.loads(ring_path.read_text(encoding="utf-8")) if ring_path.exists() else None
    summary_path = trace_dir / "summary.json"
    summary = (json.loads(summary_path.read_text(encoding="utf-8"))
               if summary_path.exists() else None)
    return events, ring, summary


def wrap(label: str, text: str, indent: int = 6) -> str:
    pad = " " * indent
    return textwrap.fill(text, WIDTH, initial_indent=f"{pad}{label:<13}",
                         subsequent_indent=pad + " " * 13)


def print_turn(turn: dict, registered: set[str], full: bool) -> None:
    head = f"  seat {turn['seat']}  {turn['speaker']}"
    if turn["outcome"] == "cancelled_by_hard_fail":
        print(f"{head}  — CANCELLED (by hard fail)")
        return
    if turn["outcome"] != "contributed":
        print(f"{head}  — FAILED ({turn.get('failure_class')})")
        for n in turn.get("notices", []):
            print(f"      notice       {n['kind']} · {n['figure']} · {n['ref']} · {n['reason']}")
        return
    body, rnd, seat = turn["turn"], turn["round"], turn["seat"]
    oracle = ", ".join(f"#{o['number']} {o['concept']!r} ({o['outcome']}"
                       + (f", repeat of #{o['repeat_of']}" if o.get("repeat_of") else "") + ")"
                       for o in turn.get("oracle", [])) or "-"
    print(f"{head}  · {body['status']} · consulted_oracle {str(turn['consulted_oracle']).lower()}")
    if "declarations" in body:
        print(wrap("declares", ", ".join(body["declarations"])))
        for c in body["change_reasons"]:
            print(wrap("because", f"{c['kind']} ({c['ref']}): {c['detail']}"))
    if body.get("answer"):
        print(wrap("answers", f"{body['answer']['question_id']}: {body['answer']['text']}"))
    print(wrap("position", body["position"]))
    if full:
        print(wrap("reasoning", body["reasoning"]))
        for x in body["extrapolation"]:
            print(wrap("extrapolates", x))
    if body.get("insufficiency"):
        print(wrap("looked for", body["insufficiency"]["looked_for"]))
        print(wrap("not found", body["insufficiency"]["not_found"]))
    for w in body.get("withdrawals", []):
        print(wrap("withdraws", f'"{w["quote"]}"'))
    for s in body.get("stances", []):
        print(wrap("stance", f'{s["relation"]} {s["to"]}: "{s["quote"]}"'))
    if body.get("question"):
        q, qid = body["question"], f"q{rnd}.{seat}"
        state = qid if qid in registered else f"{qid} not registered"
        esc = f", escalates {q['from_challenge']}" if q.get("from_challenge") else ""
        print(wrap("asks", f'[{state}{esc}] {q["to"]}: {q["text"]} (quoting "{q["quote"]}")'))
    for n, c in enumerate(body.get("challenges", []), 1):
        cid = f"c{rnd}.{seat}.{n}"
        state = cid if cid in registered else f"{cid} not registered"
        print(wrap("challenges", f'[{state}] {c["to"]}: {c["claim"]} (quoting "{c["quote"]}")'))
    for m in body.get("challenge_moves", []):
        print(wrap("move", f"{m['move']} {m['challenge_id']}"))
    print(wrap("oracle", oracle))
    for n in turn.get("notices", []):
        print(wrap("notice", f"{n['kind']} · {n['figure']} · {n['ref']} · {n['reason']}"))


def print_stop(stop: dict | None) -> None:
    if stop is None:
        print("  STOP CHECK  not run (hard fail)")
        return
    print(f"  STOP CHECK  {stop['decision']} · {stop['reason']}")
    print(wrap("votes", ", ".join(f"{f}: {v}" for f, v in stop["votes"].items())))
    blockers = ", ".join(f"{b['kind']} {b['id']} ({b['from']} → {b['to']})"
                         for b in stop["blockers"]) or "none"
    print(wrap("blockers", blockers))
    print(wrap("signals", ", ".join(stop["signals"]) or "none"))
    if stop["failed"]:
        print(wrap("failed", ", ".join(f"{f} (round {r})" for f, r in stop["failed"].items())))
    if stop["round"] > 1:
        print("      positions (last round, then this round):")
        for f, p in stop["positions"].items():
            print(f"        {f}")
            print(wrap("last round", p["last_round"] or "(no turn)", indent=10))
            print(wrap("this round", p["this_round"] or "(no turn)", indent=10))


def from_ring(ring: dict, events: list[dict], summary: dict | None, full: bool) -> None:
    registered = ({q["id"] for q in ring["registry"]["questions"]}
                  | {c["id"] for c in ring["registry"]["challenges"]})
    totals = {e["payload"]["round"]: e["payload"]["totals"] for e in events
              if e["type"] == "round_complete"}
    print(f"cast: " + ", ".join(f"{ring['names'][f]} ({f})" for f in ring["cast"]))
    for rnd in ring["rounds"]:
        print("\n" + "=" * WIDTH)
        print(f"ROUND {rnd['round']}  seats: " + " → ".join(
            ring["names"][f] for f in rnd["seat_order"]))
        print("=" * WIDTH)
        taken = {t["seat"]: t for t in rnd["turns"]}
        failed = ring["registry"]["failed"]
        for seat, fid in enumerate(rnd["seat_order"], 1):
            if seat in taken:
                print_turn(taken[seat], registered, full)
            elif fid in failed and failed[fid] < rnd["round"]:
                print(f"  seat {seat}  {ring['names'][fid]}  — empty (failed in round {failed[fid]})")
        print_stop(rnd["stop"])
        t = totals.get(rnd["round"])
        if t:
            print(f"      round total  {t['input_tokens']} input tokens · {t['wall_s']} s · "
                  f"${t['cost_usd']:.6f}")
    print("\n" + "=" * WIDTH)
    print("challenge end states: " + (", ".join(
        f"{c}: {s}" for c, s in ring["challenge_end_states"].items()) or "none"))
    all_t = list(totals.values())
    print(f"totals: {len(ring['rounds'])} rounds · {sum(t['input_tokens'] for t in all_t)} input "
          f"tokens · ${sum(t['cost_usd'] for t in all_t):.6f}")
    editor_out = next((e["payload"] for e in events if e["type"] == "editor_output"), None)
    disposition = (summary or {}).get("annotations", {}).get("disposition")
    editor = (disposition if disposition else "invalid" if editor_out else "did not run")
    print(f"ring outcome: {ring['outcome']} · stop: {ring['stop_reason']} · editor: {editor} · "
          f"status: {(summary or {}).get('status')}")


def from_events(events: list[dict], summary: dict | None, full: bool) -> None:
    """No ring.json: the run never reached the ring's end. What the trace holds, by round."""
    status = (summary or {}).get("status")
    reason = ("because the run aborted" if status == "aborted"
              else f"(run status: {status})")
    print(f"ring.json is absent {reason}: printed from events.jsonl alone.")
    for e in events:
        p, t = e["payload"], e["type"]
        if t == "round_complete":
            print_stop(p["stop"])
        elif t == "contribution":
            print(f"  round 1  {e['figure']} · {p['contribution']['status']}")
            print(wrap("position", p["contribution"]["position"]))
        elif t == "turn_view":
            print(f"\n  round {p['round']} seat {p['seat']}  {e['figure']} — shown "
                  f"{len(p['transcript_turns'])} earlier turns")
        elif t == "ring_turn":
            print(wrap("declares", ", ".join(p["turn"]["declarations"])))
            print(wrap("position", p["turn"]["position"]))
            if full:
                print(wrap("reasoning", p["turn"]["reasoning"]))
        elif t == "ring_notice":
            print(wrap("notice", f"{p['kind']} · {p['figure']} · {p['ref']} · {p['reason']}"))
        elif t in ("figure_failed", "figure_cancelled", "run_aborted", "run_failed"):
            print(f"  {t}  {e.get('figure') or ''} {json.dumps(p, ensure_ascii=False)[:160]}")
    print(f"\nstatus: {status} · last event: {events[-1]['type'] if events else '-'}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dir", type=Path)
    parser.add_argument("--full", action="store_true", help="add reasoning and extrapolation")
    args = parser.parse_args(argv)
    events, ring, summary = load(args.trace_dir)
    print(f"trace {args.trace_dir.name}")
    if ring is not None:
        from_ring(ring, events, summary, args.full)
    else:
        from_events(events, summary, args.full)
    return 0


if __name__ == "__main__":
    sys.exit(main())
