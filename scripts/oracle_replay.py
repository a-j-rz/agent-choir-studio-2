"""Oracle replay (Decision D6): the trace census, and the replay of past unmapped lookups.

    python -m scripts.oracle_replay --census    # read-only over traces/; no calls; writes nothing
    python -m scripts.oracle_replay --replay    # no calls; writes traces/replay_<UTC>.json only
    python -m scripts.oracle_replay --selftest  # synthetic trace directories in a temp dir

The census counts what there is to replay. The replay takes every oracle_request in a live run
whose recorded lookup kind was "unmapped" and runs its concept through the Oracle's own lookup
(choir.oracle.lookup, not a copy) against the figure's current compiled Horizon, which must be
current (horizon.check). An event with no figure field is counted as not replayable, never
guessed. Neither mode prints a concept: the unmapped ones are held out, so the terminal gets
counts only; the per-concept table goes to the gitignored traces/ directory.

Live or offline, per trace directory, decided by run_report.liveness (one rule, not a copy):
  live          every completed round_trip's raw response body is the Responses API's own
                envelope (object "response", id "resp_…"), and there is at least one
  offline       a round_trip whose raw body lacks that envelope (a scripted response), or no
                round_trip and no failed request at all (no model call was made)
  unclassified  no events.jsonl or no summary.json; or no completed round_trip but a
                round_trip_failed or round_trip_retry event (a request that failed before any
                response, which the trace cannot tell from a scripted failure)
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from choir.oracle import lookup
from core.trace import TRACES_DIR
from epistemic import horizon
from scripts.run_report import liveness

KINDS = ("beyond", "unreached", "his", "unmapped")
FAILED_REQUEST = ("round_trip_failed", "round_trip_retry")


def events_of(run_dir: Path, types):
    """The run's events of the given types, in file order. A cheap substring test first."""
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if any(f'"{t}"' in line for t in types):
                event = json.loads(line)
                if event["type"] in types:
                    yield event


def classify_run(run_dir: Path) -> tuple[str, str]:
    """(state, reason): state is live | offline | unclassified (see the module docstring)."""
    if not (run_dir / "events.jsonl").is_file():
        return "unclassified", "no events.jsonl"
    if not (run_dir / "summary.json").is_file():
        return "unclassified", "no summary.json"
    state = liveness(run_dir)
    if state == "live":
        return "live", "every round_trip body is the API envelope"
    if state == "scripted":
        return "offline", "a round_trip body without the API envelope"
    if next(events_of(run_dir, FAILED_REQUEST), None) is not None:
        return "unclassified", "no completed round_trip, but a failed request"
    return "offline", "no model call"


def census(root: Path) -> dict:
    states, reasons = Counter(), Counter()
    dates, held_elsewhere = [], Counter()
    events = Counter()
    by_figure = defaultdict(Counter)
    distinct = defaultdict(set)  # kind -> {norm_term(concept)}
    distinct_by_figure = defaultdict(lambda: defaultdict(set))
    for run_dir in sorted(p for p in Path(root).iterdir() if p.is_dir()):
        state, reason = classify_run(run_dir)
        states[state] += 1
        reasons[(state, reason)] += 1
        if state != "live":
            if state == "unclassified" and (run_dir / "events.jsonl").is_file():
                held_elsewhere["oracle_request in unclassified runs"] += sum(
                    1 for _ in events_of(run_dir, ("oracle_request",)))
            continue
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        dates.append(summary.get("started_at") or run_dir.name)
        for event in events_of(run_dir, ("oracle_request",)):
            kind = event["payload"]["lookup"]["kind"]
            figure = event.get("figure") or "(no figure field)"
            concept = horizon.norm_term(event["payload"]["concept"])
            events[kind] += 1
            by_figure[figure][kind] += 1
            distinct[kind].add(concept)
            distinct_by_figure[figure][kind].add(concept)
    unknown_kinds = sorted(set(events) - set(KINDS))
    kinds = (*KINDS, *unknown_kinds)
    return {
        "trace_directories": sum(states.values()),
        "states": {s: states[s] for s in ("live", "offline", "unclassified")},
        "reasons": [{"state": s, "reason": r, "directories": n}
                    for (s, r), n in sorted(reasons.items())],
        "live_date_range": [min(dates), max(dates)] if dates else None,
        "oracle_request": {
            "events": sum(events.values()),
            "by_kind": {k: {"events": events[k], "distinct_concepts": len(distinct[k])}
                        for k in kinds},
            "distinct_concepts_all_kinds": len(set().union(*distinct.values()))
            if distinct else 0,
            "by_figure": {f: {k: {"events": by_figure[f][k],
                                  "distinct_concepts": len(distinct_by_figure[f][k])}
                              for k in kinds}
                          for f in sorted(by_figure)},
        },
        "not_counted": dict(held_elsewhere),
        "distinct_rule": "concepts compared trimmed and case-insensitive (horizon.norm_term)",
    }


def render(report: dict) -> str:
    out = [f"trace directories: {report['trace_directories']}",
           "  " + " · ".join(f"{s} {n}" for s, n in report["states"].items())]
    out += [f"    {r['state']:<13} {r['directories']:>6}  {r['reason']}" for r in report["reasons"]]
    rng = report["live_date_range"]
    out.append(f"live runs started: {rng[0]} … {rng[1]}" if rng else "live runs: none")
    o = report["oracle_request"]
    out += ["", f"oracle_request events in live runs: {o['events']} "
            f"({o['distinct_concepts_all_kinds']} distinct concepts, all kinds)",
            f"  {'kind':<11}{'events':>8}{'distinct':>10}"]
    out += [f"  {k:<11}{v['events']:>8}{v['distinct_concepts']:>10}" for k, v in o["by_kind"].items()]
    kinds = list(o["by_kind"])
    out += ["", "by figure: events / distinct concepts",
            f"  {'figure':<20}" + "".join(f"{k:>14}" for k in kinds)]
    for figure, row in o["by_figure"].items():
        out.append(f"  {figure:<20}" + "".join(
            f"{row[k]['events']:>8} / {row[k]['distinct_concepts']:<3}" for k in kinds))
    for label, n in report["not_counted"].items():
        out.append(f"\nnot counted: {n} {label}")
    out.append(f"distinct: {report['distinct_rule']}")
    return "\n".join(out)


# ---- the replay: past unmapped lookups through the current compiled Horizons ----

def horizon_context(horizons_root: Path, figure_id: str):
    """(compiled, senses) as the Oracle's lookup takes them, or None if the figure has no
    current compiled Horizon. senses comes from the lineage files, as choir.oracle.load_context."""
    if horizon.check(horizons_root, figure_id):
        return None
    compiled = json.loads(horizon.compiled_path(horizons_root, figure_id)
                          .read_text(encoding="utf-8"))
    _, lineages, _, _ = horizon.load(horizons_root, figure_id)
    return compiled, {s.sense_id: s for lin in lineages for s in lin.senses}


def replay(traces_root: Path, horizons_root: Path) -> tuple[dict, list[dict]]:
    """(counts, table). counts holds no concept; table has one row per distinct (figure,
    concept), concepts compared by horizon.norm_term."""
    contexts, rows = {}, {}
    not_replayable = Counter()
    for run_dir in sorted(p for p in Path(traces_root).iterdir() if p.is_dir()):
        if classify_run(run_dir)[0] != "live":
            continue
        for event in events_of(run_dir, ("oracle_request",)):
            recorded = event["payload"]["lookup"]
            if recorded["kind"] != "unmapped":
                continue
            figure = event.get("figure")
            if not figure:
                not_replayable["no figure field"] += 1
                continue
            if figure not in contexts:
                contexts[figure] = horizon_context(horizons_root, figure)
            if contexts[figure] is None:
                not_replayable["no current compiled Horizon"] += 1
                continue
            concept = event["payload"]["concept"]
            key = (figure, horizon.norm_term(concept))
            if key not in rows:
                look = lookup(concept, *contexts[figure])
                sense = look["target_sense"] or look["asker_sense"]
                rows[key] = {"figure": figure, "concept": key[1], "old_kind": recorded["kind"],
                             "new_kind": look["kind"], "lineage_id": look["lineage_id"],
                             "sense_id": sense["sense_id"] if sense else None,
                             "bridge_distance": look["bridge_distance"], "events": 0,
                             "run_ids": []}
            rows[key]["events"] += 1
            if run_dir.name not in rows[key]["run_ids"]:
                rows[key]["run_ids"].append(run_dir.name)
    table = sorted(rows.values(), key=lambda r: (r["figure"], r["concept"]))
    kinds = (*KINDS, *sorted({r["new_kind"] for r in table} - set(KINDS)))

    def tally(subset):
        return {"distinct_concepts": {k: sum(r["new_kind"] == k for r in subset) for k in kinds},
                "events": {k: sum(r["events"] for r in subset if r["new_kind"] == k)
                           for k in kinds}}

    figures = sorted({r["figure"] for r in table})
    counts = {"replayed": {"distinct_figure_concepts": len(table),
                           "events": sum(r["events"] for r in table)},
              "overall": tally(table),
              "by_figure": {f: tally([r for r in table if r["figure"] == f]) for f in figures},
              "not_replayable": dict(not_replayable),
              "distinct_rule": "one row per (figure, concept); concepts compared trimmed and "
                               "case-insensitive (horizon.norm_term)"}
    return counts, table


def render_replay(counts: dict) -> str:
    kinds = list(counts["overall"]["events"])
    r = counts["replayed"]
    out = [f"replayed: {r['distinct_figure_concepts']} distinct (figure, concept) pairs, "
           f"{r['events']} events, all recorded unmapped",
           "", f"  {'figure':<20}{'':>10}" + "".join(f"{k:>11}" for k in kinds)]
    for name, tally in [*counts["by_figure"].items(), ("overall", counts["overall"])]:
        for unit in ("distinct_concepts", "events"):
            label = "distinct" if unit == "distinct_concepts" else "events"
            out.append(f"  {name if unit == 'distinct_concepts' else '':<20}{label:>10}"
                       + "".join(f"{tally[unit][k]:>11}" for k in kinds))
    nr = counts["not_replayable"]
    out += ["", "not replayable: " + (", ".join(f"{n} event(s), {why}" for why, n in nr.items())
                                      if nr else "none"),
            f"distinct: {counts['distinct_rule']}"]
    return "\n".join(out)


# ---- selftest: synthetic trace directories in a temp dir ----

def _toy_run(root, name, events, raw=None, summary=True):
    run = Path(root) / name
    (run / "raw").mkdir(parents=True)
    for file, body in (raw or {}).items():
        (run / "raw" / file).write_text(json.dumps(body), encoding="utf-8")
    if events is not None:
        (run / "events.jsonl").write_text(
            "".join(json.dumps({"type": t, "figure": f, "payload": p}) + "\n"
                    for t, f, p in events), encoding="utf-8")
    if summary:
        (run / "summary.json").write_text(json.dumps(
            {"started_at": f"2026-01-0{name[-1]}T00:00:00.000Z"}), encoding="utf-8")


def _ask(concept, kind):
    """An oracle_request as a live run records it; the lookup in choir.oracle.lookup's shape."""
    return ("oracle_request", "toy", {"concept": concept, "lookup": {
        "kind": kind, "lineage_id": None, "asker_sense": None, "target_sense": None,
        "bridge_distance": None, "hits": []}})


def _case(label, ok, detail=""):
    print(f"  {label:<66} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def replay_selftest():
    """The compile selftest's toy tree (profile A, horizon 350): 'delta' is a beyond term
    (L1.s4, A from 500); 'omega' is in no lineage. Both were recorded unmapped."""
    import tempfile
    from scripts.compile_horizon import toy_files, write_tree
    failures = 0
    print("\nREPLAY (toy tree, figure 'toy')")
    trip = ("round_trip", None, {"raw_file": "rt1.json"})
    envelope = {"rt1.json": {"response": {"object": "response", "id": "resp_toy"}}}
    with tempfile.TemporaryDirectory() as tmp:
        tree, traces = Path(tmp) / "horizons", Path(tmp) / "traces"
        write_tree(tree, toy_files())
        horizon.compiled_path(tree, "toy").parent.mkdir(parents=True)
        horizon.compiled_path(tree, "toy").write_text(horizon.build(tree, "toy"), encoding="utf-8")
        traces.mkdir()
        _toy_run(traces, "run1", [trip, _ask("Delta", "unmapped"), _ask("delta ", "unmapped"),
                                  _ask("omega", "unmapped"), _ask("zeta", "beyond"),
                                  ("oracle_request", None,
                                   _ask("delta", "unmapped")[2])],
                 raw=envelope)
        _toy_run(traces, "run2", [trip, _ask("epsilon", "unmapped")],
                 raw={"rt1.json": {"response": {"offline_canned": True}}})
        counts, table = replay(traces, tree)
        rows = {r["concept"]: r for r in table}
        delta, omega = rows.get("delta", {}), rows.get("omega", {})
        failures += _case("(f) recorded unmapped, mapped by the tree now: comes back beyond",
                          delta.get("new_kind") == "beyond" and delta.get("sense_id") == "L1.s4"
                          and delta.get("events") == 2, str({k: delta.get(k) for k in
                                                             ("new_kind", "sense_id", "events")}))
        failures += _case("(g) recorded unmapped, in no lineage: stays unmapped",
                          omega.get("new_kind") == "unmapped", str(omega.get("new_kind")))
        failures += _case("(h) a no-figure event is counted as not replayable",
                          counts["not_replayable"] == {"no figure field": 1},
                          str(counts["not_replayable"]))
        failures += _case("(i) only live runs' unmapped requests are replayed",
                          sorted(rows) == ["delta", "omega"]
                          and counts["replayed"] == {"distinct_figure_concepts": 2, "events": 3},
                          str(counts["replayed"]))
        text = render_replay(counts).lower() + json.dumps(counts).lower()
        failures += _case("(j) the counts print no concept", not any(
            c in text for c in ("delta", "omega", "zeta", "epsilon")))
    return failures


def selftest():
    import tempfile
    failures = 0
    trip = ("round_trip", None, {"raw_file": "rt1.json"})
    with tempfile.TemporaryDirectory() as tmp:
        _toy_run(tmp, "run1", [trip, _ask(" Inflation", "unmapped"), _ask("inflation ", "unmapped"),
                               _ask("INFLATION", "unmapped"), _ask("telegraph", "beyond")],
                 raw={"rt1.json": {"response": {"object": "response", "id": "resp_toy"}}})
        _toy_run(tmp, "run2", [trip, _ask("radio", "beyond")],
                 raw={"rt1.json": {"response": {"offline_canned": True}}})
        _toy_run(tmp, "run3", [("round_trip_failed", None, {"error": "toy"}),
                               _ask("radio", "beyond")])
        _toy_run(tmp, "run4", None)
        got = {d.name: classify_run(d) for d in sorted(Path(tmp).iterdir())}
        want = {"run1": "live", "run2": "offline", "run3": "unclassified", "run4": "unclassified"}
        failures += _case("(a) live, offline, failed-only and no-events runs classified",
                          {k: v[0] for k, v in got.items()} == want, str(got))
        report = census(tmp)
        failures += _case("(b) totals: 4 directories, live 1, offline 1, unclassified 2",
                          report["trace_directories"] == 4 and report["states"] ==
                          {"live": 1, "offline": 1, "unclassified": 2}, str(report["states"]))
        o = report["oracle_request"]
        failures += _case("(c) only the live run's requests are counted",
                          o["events"] == 4 and o["by_kind"]["beyond"]["events"] == 1
                          and report["live_date_range"] == ["2026-01-01T00:00:00.000Z"] * 2,
                          f"{o['events']} events")
        failures += _case("(d) distinct concepts: trimmed and case-insensitive",
                          o["by_kind"]["unmapped"] == {"events": 3, "distinct_concepts": 1}
                          and o["distinct_concepts_all_kinds"] == 2, str(o["by_kind"]["unmapped"]))
        text = render(report).lower() + json.dumps(report).lower()
        failures += _case("(e) no concept is printed", not any(
            c in text for c in ("inflation", "telegraph", "radio")))
    failures += replay_selftest()
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--census", action="store_true")
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--root", type=Path, default=TRACES_DIR)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.replay:
        counts, table = replay(args.root, horizon.HORIZONS_DIR)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = Path(args.root) / f"replay_{stamp}.json"
        out.write_text(json.dumps({"counts": counts, "table": table}, indent=2,
                                  ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(counts, indent=2, sort_keys=True) if args.json else render_replay(counts))
        print(f"\nwrote {out.name} in the traces directory ({len(table)} rows; holds concepts)")
        sys.exit(0)
    if not args.census:
        parser.error("give --census, --replay or --selftest")
    result = census(args.root)
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else render(result))
