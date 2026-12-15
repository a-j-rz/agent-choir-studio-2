"""Editor mechanics check (slice 5c, Stage 2; Decisions K10). Two runs: clean, then degraded.

    python -m scripts.editor_smoke --offline   # dry run: the probe's fake Editor answers
    python -m scripts.editor_smoke --live      # exactly 2 live calls: only the Editor's

The deliberation is the offline probe's synthetic one — fake Host, fake figures, fake passages,
all through scripts.choir_probe's fakes. Only the Editor call differs: in --live it goes to the
real API, once per run. This tests mechanics (schema accepted, output parsed, checks, length,
reasoning tokens, cost), not quality: the content is filler. Offline only, a third case replays
the clean run's frozen input through call_editor with a config override (Sol at max; 5d) and
checks the override reaches the request, the editor_bound event and the price.
"""

import argparse
import asyncio
import json
import sys

import core.llm as llm
import scripts.choir_probe as probe
from choir import editor
from core.config import SOL, RoleConfig, price_for, role_config
from core.llm import estimate_cost
from core.runner import relay
from scripts import offline_traces
from scripts.offline_traces import run_folder

RUNS = [("clean", {}), ("degraded (one figure's contribution invalid)",
                        {"figure": {"plato": "invalid"}})]


def check_table(violations):
    """Every check, 1–10, with its result: the violations name their check numbers."""
    rows = []
    for n in range(1, 11):
        hits = [v for v in violations if v.startswith(f"check {n}:")]
        rows.append(f"  check {n:>2}: {'FAIL ' + '; '.join(hits) if hits else 'pass'}")
    return "\n".join(rows)


def cost_by_hand(trip):
    """The cost arithmetic, by hand, for a call that reasoned: reasoning sits inside output."""
    price = price_for(role_config("editor").model)
    plain = trip["input_tokens"] - trip["cached_input_tokens"] - trip["cache_write_tokens"]
    inside = (plain * price.input + trip["cached_input_tokens"] * price.cached_input
              + trip["cache_write_tokens"] * price.cache_write
              + trip["output_tokens"] * price.output) / 1e6
    on_top = inside + trip["reasoning_tokens"] * price.output / 1e6
    return "\n".join([
        f"  prices (USD per 1M): input {price.input}, cached {price.cached_input}, cache write "
        f"{price.cache_write}, output {price.output}",
        f"  ({plain} × {price.input} + {trip['cached_input_tokens']} × {price.cached_input} + "
        f"{trip['cache_write_tokens']} × {price.cache_write} + {trip['output_tokens']} × "
        f"{price.output}) / 1e6 = {inside:.8f}",
        f"  reasoning inside output: {inside:.8f} · if added on top: {on_top:.8f} · recorded "
        f"est_cost_usd: {trip['est_cost_usd']:.8f} → "
        + ("reasoning is priced inside output, not on top"
           if round(inside, 8) == trip["est_cost_usd"] else "MISMATCH")])


async def one_run(label, scenario_kwargs):
    events, error, run_dir, summary = await probe.run_case(probe.Scenario(**scenario_kwargs))
    print(f"\n################ {label}")
    print(f"trace: {run_dir.name} · status {summary['status']}"
          + (f" · error {error}" if error else ""))
    trips = [e.payload for e in events if e.type == "round_trip" and e.role == "editor"]
    failed = [e.payload for e in events if e.type == "round_trip_failed" and e.role == "editor"]
    out_path = run_dir / "editor_output.json"
    output = json.loads(out_path.read_text()) if out_path.exists() else None
    print(f"schema accepted: {bool(trips) and not failed}"
          + (f" · call failed: {failed}" if failed else ""))
    parsed = output and output["parsed"]
    print(f"output parsed: {bool(parsed)}")
    if parsed:
        baseline = json.loads((run_dir / "baseline.json").read_text())
        record = next(e.payload for e in events if e.type == "host_decision_record")
        out = editor.EditorOutput.model_validate(parsed)
        sent = json.loads((run_dir / "editor_input.json").read_text(encoding="utf-8"))
        violations = editor.check_editor_output(
            out, baseline, record["cast"]["would_reject"],
            degraded=baseline["run_outcome"] == "degraded",
            fact_ids=(sent.get("facts") or {}).get("fact_ids", []))
        print("checks:\n" + check_table(violations))
        print(f"disposition: {out.synthesis.disposition}")
    print("full output (verbatim message texts):")
    for text in (output or {}).get("message_texts", []):
        print(text)
    for t in trips:
        print(f"tokens: input {t['input_tokens']} (cached {t['cached_input_tokens']}) · output "
              f"{t['output_tokens']} · reasoning {t['reasoning_tokens']} · latency "
              f"{t['latency_s']}s · cost ${t['est_cost_usd']:.8f}")
        if t["reasoning_tokens"] > 0:
            print(cost_by_hand(t))
    return len(trips), sum(t["est_cost_usd"] for t in trips)


async def override_case() -> bool:
    """5d: call_editor with config=RoleConfig(SOL, max) reaches the request, the editor_bound
    event and the price. Offline only (the fake Editor answers); its own clean run as input."""
    print("\n################ override: Sol at max through call_editor (offline)")
    events, error, run_dir, summary = await probe.run_case(probe.Scenario())
    record = next(e.payload for e in events if e.type == "host_decision_record")
    baseline = json.loads((run_dir / "baseline.json").read_text())
    text = (run_dir / "editor_input.json").read_text(encoding="utf-8")
    config = RoleConfig(model=SOL, reasoning_effort="max")

    async def body(trace):
        input_file, input_sha = trace.write_editor_input(text)
        sent = (trace.dir / input_file).read_text(encoding="utf-8")
        fact_ids = (json.loads(sent).get("facts") or {}).get("fact_ids", [])
        return await editor.call_editor(trace, sent, input_sha, baseline,
                                        record["cast"]["would_reject"],
                                        baseline["run_outcome"] == "degraded", fact_ids,
                                        config=config)
    replayed, error = [], None
    try:
        async for event in relay(body, "editor_smoke: config override (5d)", render=lambda e: e):
            replayed.append(event)
    except Exception as exc:
        error = repr(exc)
    replay_dir = run_folder(replayed[0].run_id)
    bound = next(e.payload for e in replayed if e.type == "editor_bound")
    trip = next(e.payload for e in replayed if e.type == "round_trip")
    request = json.loads((replay_dir / "raw" / trip["raw_file"]).read_text())["request"]
    tokens = (trip["input_tokens"], trip["cached_input_tokens"], trip["cache_write_tokens"],
              trip["output_tokens"])
    sol = round(estimate_cost(price_for(SOL), *tokens), 8)
    luna = round(estimate_cost(price_for(role_config("editor").model), *tokens), 8)
    checks = [
        ("request model", request["model"] == SOL, request["model"]),
        ("request reasoning.effort", request["reasoning"]["effort"] == "max",
         request["reasoning"]["effort"]),
        ("editor_bound role_config", bound["role_config"] == config.model_dump(),
         bound["role_config"]),
        ("priced at Sol's rates", trip["est_cost_usd"] == sol != luna,
         f"recorded {trip['est_cost_usd']:.8f}, Sol {sol:.8f}, Luna {luna:.8f}"),
        ("run complete", replayed[-1].type == "run_complete", error or replayed[-1].type)]
    for label, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {detail}")
    print(f"trace: {replay_dir.name}")
    return all(ok for _, ok, _ in checks)


async def main(live: bool) -> int:
    real_client = llm.get_client() if live else None  # before the fakes replace it
    restore = probe.install_fakes()
    probe.EDITOR_LIVE = real_client.responses.with_raw_response.create if live else None
    calls, cost, override_ok = 0, 0.0, True
    try:
        for label, kwargs in RUNS:
            n, c = await one_run(label, kwargs)
            calls, cost = calls + n, cost + c
        if not live:  # never live: the override case's Editor call must be the fake's
            override_ok = await override_case()
    finally:
        probe.EDITOR_LIVE = None
        restore()
    print(f"\nEditor calls: {calls} ({'live' if live else 'offline: fake Editor'}) · "
          f"estimated cost: ${cost:.8f}")
    return 0 if override_ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--live", action="store_true")
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    sys.exit(asyncio.run(main(live=True)) if args.live
             else offline_traces.offline(lambda: main(live=False), args.keep))
