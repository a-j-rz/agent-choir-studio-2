"""Replay one run's frozen Editor input through the current Editor prompt: one Editor call.

    python -m scripts.editor_replay <trace_dir> --check   # no model calls
    python -m scripts.editor_replay <trace_dir>           # live: --check, then one Editor call
    python -m scripts.editor_replay <trace_dir> [--check] --model gpt-6.2-sol --effort max
                                                          # either mode: override model and effort
    python -m scripts.editor_replay <trace_dir> [--check] --split \
        [--audit-model M --audit-effort E | --audit-from <trace_dir>] \
        [--synthesis-model M --synthesis-effort E]        # the split Editor (6e): two calls, or one
    … [--detail one_paragraph|three_paragraphs|short_essay]  # the answer's length; not with --split

An offline script over a frozen input, as Decisions K1 and K10 intend for the Editor model test:
nothing from a past run enters a run. --check reads the source trace's editor_input.json and
baseline.json, refuses unless the input's SHA-256 equals the one its editor_input event recorded,
and derives would_reject (from the input's host.figures) and degraded (from the baseline). A live
replay is a new traced run: it records editor_replay naming the source, writes the same input
bytes, and sends them through choir.editor.call_editor, exactly the code a run uses. One call,
never a retry. --model and --effort override the configured Editor for the replay only (the
Editor model test, 5d); with neither, the replay is the configured Editor exactly.

--detail (P10-G) is the level the answer is asked for, one_paragraph when not given. It goes beside the
frozen input, never into it, so one saved input can be replayed at every level.

The input says its topology (host.scoring.topology): a token-ring input (6c) is replayed with
editor_ring.md, its format and its checks (call_ring_editor), whose facts come from the source
trace's ring.json; a hub-and-spoke input exactly as before. The hash check comes first either way.

--split (6e; Decisions L11) replays a token-ring input through the split Editor
(choir.editor.call_ring_editor_split): an audit call, then a synthesis call; refused on a
hub-and-spoke input. Each half has its own --*-model and --*-effort (unset: the configured
Editor). --audit-from <trace_dir> makes no audit call: that trace's audit is reused byte for byte,
after its bytes and its input SHA-256 are checked against this input (refused otherwise), so the
arm is one call. --check --split does everything up to the first call: the source hash check, the
audit source check, then the input's size and hashes and both prompts' hashes. Not wired into runs.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from pydantic import ValidationError

from choir.editor import (DEFAULT_DETAIL, DETAIL_LEVELS, HUB_SPEC, RING_AUDIT_SPEC, RING_SPEC, RING_SYNTHESIS_SPEC, ROLE, ROOT,
                          AuditSourceRefused, call_editor, call_ring_editor,
                          call_ring_editor_split, load_audit_from, load_prompt, ring_check_facts)
from core.config import RoleConfig, price_for, role_config
from core.events import Event
from core.runner import relay
from core.trace import EDITOR_INPUT_FILE, RING_FILE


def line(event: Event) -> str:
    p = event.payload
    if event.type == "round_trip":
        d = (f"{p['latency_s']}s · in {p['input_tokens']} / out {p['output_tokens']} "
             f"(reasoning {p['reasoning_tokens']}) · ${p['est_cost_usd']:.6f}")
    else:
        d = json.dumps(p, ensure_ascii=False)[:200]
    return f"#{event.seq:<3} {event.type:<22} {event.role:<7} {d}"


def load_source(source: Path) -> dict | None:
    """The source run's frozen input and what the replay needs from it, or None after saying why."""
    paths = {name: source / name for name in (EDITOR_INPUT_FILE, "baseline.json", "events.jsonl")}
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        print(f"FAIL  {source}: missing {', '.join(missing)}")
        return None
    events = [json.loads(l) for l in paths["events.jsonl"].read_text(encoding="utf-8").splitlines()]
    recorded = [e["payload"]["sha256"] for e in events if e["type"] == "editor_input"]
    bound = [e["payload"]["prompt_sha256"] for e in events if e["type"] == "editor_bound"]
    raw = paths[EDITOR_INPUT_FILE].read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if len(recorded) != 1:
        print(f"FAIL  {source}: {len(recorded)} editor_input events; exactly one required")
        return None
    if actual != recorded[0]:
        print(f"FAIL  {source}: {EDITOR_INPUT_FILE} SHA-256 mismatch: file {actual}, "
              f"editor_input event {recorded[0]}")
        return None
    text = raw.decode("utf-8")
    editor_input = json.loads(text)
    baseline = json.loads(paths["baseline.json"].read_text(encoding="utf-8"))
    topology = editor_input["host"]["scoring"]["topology"]
    facts, degraded = None, baseline["run_outcome"] == "degraded"
    # Check 13 (7b.2) holds fact references to the fact ids this input showed: none in an input
    # before 7b.2 (no facts block) or without a pack (null).
    facts_in = editor_input.get("facts") or {}
    fact_ids = [*facts_in.get("fact_ids", []),  # 7c: and any appended ids
                *((facts_in.get("appended") or {}).get("fact_ids", []))]
    if topology == "token_ring":  # the checks' facts come from the run's own ring.json
        if not (source / RING_FILE).is_file():
            print(f"FAIL  {source}: a token-ring input needs {RING_FILE}; missing")
            return None
        facts = ring_check_facts(json.loads((source / RING_FILE).read_text(encoding="utf-8")),
                                 fact_ids)
        degraded = facts["degraded"]
    return {"run_id": source.name, "text": text, "sha256": actual, "baseline": baseline,
            "topology": topology, "spec": RING_SPEC if topology == "token_ring" else HUB_SPEC,
            "facts": facts, "fact_ids": fact_ids,
            "would_reject": [f["figure_id"] for f in editor_input["host"]["figures"]
                             if f["would_reject"]],
            "degraded": degraded,
            "source_prompt_sha256": bound[0] if bound else None}


def editor_config(model: str | None, effort: str | None) -> RoleConfig | None:
    """The override, or None for the configured Editor. Raises naming a bad effort or an unpriced model."""
    if model is None and effort is None:
        return None
    base = role_config(ROLE)
    try:
        cfg = RoleConfig(model=model or base.model, reasoning_effort=effort or base.reasoning_effort)
    except ValidationError as error:
        raise ValueError(f"effort {effort!r} is not a reasoning effort: "
                         f"{error.errors()[0]['msg']}") from None
    price_for(cfg.model)  # a model with no price raises KeyError naming it
    return cfg


def check(source: Path, model: str | None = None, effort: str | None = None,
          detail: str = DEFAULT_DETAIL) -> dict | None:
    """--check: print what a replay would send, then check: ok. No model calls."""
    try:
        config = editor_config(model, effort)
    except (ValueError, KeyError) as error:
        print(f"FAIL  {error.args[0]}")
        print("check: FAILED")
        return None
    loaded = load_source(source)
    if loaded is None:
        print("check: FAILED")
        return None
    cfg = config or role_config(ROLE)
    price = price_for(cfg.model)
    _, prompt_sha = load_prompt(loaded["spec"].prompt)
    print(f"source run          {loaded['run_id']}")
    print(f"topology            {loaded['topology']}")
    print(f"prompt file         {loaded['spec'].prompt.relative_to(ROOT)}")
    print(f"input sha256        {loaded['sha256']}")
    print(f"would_reject        {loaded['would_reject']}")
    print(f"degraded            {loaded['degraded']}")
    print(f"source prompt       {loaded['source_prompt_sha256']}")
    print(f"current prompt      {prompt_sha}")
    print(f"model · effort      {cfg.model} · {cfg.reasoning_effort}"
          + (" (override)" if config else " (configured Editor)"))
    print(f"detail level        {detail}")
    print(f"price per 1M        input ${price.input} · cached ${price.cached_input} · "
          f"cache write ${price.cache_write} · output ${price.output}")
    print("check: ok")
    return {**loaded, "config": config, "used": cfg, "detail": detail}


def check_split(source: Path, audit: tuple, synthesis: tuple,
                audit_from: Path | None) -> dict | None:
    """--check --split: everything up to the first call, then check: ok. No model calls.
    audit and synthesis are (model, effort) pairs; either may be (None, None)."""
    try:
        audit_cfg, synthesis_cfg = editor_config(*audit), editor_config(*synthesis)
    except (ValueError, KeyError) as error:
        print(f"FAIL  {error.args[0]}")
        print("check: FAILED")
        return None
    if audit_from is not None and audit_cfg is not None:
        print("FAIL  --audit-from reuses an audit: --audit-model/--audit-effort would never be used")
        print("check: FAILED")
        return None
    loaded = load_source(source)  # the source hash check comes first
    if loaded is None:
        print("check: FAILED")
        return None
    if loaded["topology"] != "token_ring":
        print(f"FAIL  {source}: --split is for a token-ring input; this one is "
              f"{loaded['topology']}")
        print("check: FAILED")
        return None
    reused = None
    if audit_from is not None:
        try:
            reused = load_audit_from(audit_from, loaded["sha256"])
        except (AuditSourceRefused, OSError) as error:
            print(f"FAIL  --audit-from refused: {error}")
            print("check: FAILED")
            return None
    used = {"audit": audit_cfg or role_config(ROLE), "synthesis": synthesis_cfg or role_config(ROLE)}
    print(f"source run          {loaded['run_id']}")
    print(f"topology            {loaded['topology']} · split")
    print(f"input size          {len(loaded['text'].encode('utf-8'))} bytes · "
          f"{len(loaded['text'])} characters")
    print(f"input sha256        {loaded['sha256']} (= the source's editor_input event)")
    print(f"would_reject        {loaded['would_reject']}")
    print(f"degraded            {loaded['degraded']}")
    print(f"source prompt       {loaded['source_prompt_sha256']} (the one call)")
    for half, spec in (("audit", RING_AUDIT_SPEC), ("synthesis", RING_SYNTHESIS_SPEC)):
        _, prompt_sha = load_prompt(spec.prompt)
        print(f"{half + ' prompt':<20}{spec.prompt.relative_to(ROOT)} · {prompt_sha}")
    if reused:
        cfg = reused["config"] or {}
        print(f"audit               reused from {reused['run_id']} · no call · output sha256 "
              f"{reused['sha256']} (matches its event; same input)")
        print(f"audit model         {cfg.get('model')} · {cfg.get('reasoning_effort')} "
              "(the source's call)")
    else:
        print(f"audit model         {used['audit'].model} · {used['audit'].reasoning_effort}"
              + (" (override)" if audit_cfg else " (configured Editor)"))
    print(f"synthesis model     {used['synthesis'].model} · {used['synthesis'].reasoning_effort}"
          + (" (override)" if synthesis_cfg else " (configured Editor)"))
    for half in (() if reused else ("audit",)) + ("synthesis",):
        price = price_for(used[half].model)
        print(f"{half + ' price/1M':<20}input ${price.input} · cached ${price.cached_input} · "
              f"cache write ${price.cache_write} · output ${price.output}")
    print(f"calls               {1 if reused else 2}")
    print("check: ok")
    return {**loaded, "split": True, "audit_config": audit_cfg,
            "synthesis_config": synthesis_cfg, "audit_from": audit_from,
            "audit_from_run_id": reused["run_id"] if reused else None}


async def replay(trace, loaded: dict) -> dict:
    """The run body: record the source, write the same bytes, then the Editor call a run makes."""
    if loaded.get("split"):
        trace.emit("editor_replay", "system", {
            "source_run_id": loaded["run_id"], "source_input_sha256": loaded["sha256"],
            "source_prompt_sha256": loaded["source_prompt_sha256"], "split": True,
            "audit_from": loaded["audit_from_run_id"]})
    else:
        trace.emit("editor_replay", "system", {
            "source_run_id": loaded["run_id"], "source_input_sha256": loaded["sha256"],
            "source_prompt_sha256": loaded["source_prompt_sha256"],
            "model": loaded["used"].model, "reasoning_effort": loaded["used"].reasoning_effort})
    input_file, input_sha = trace.write_editor_input(loaded["text"])
    assert input_sha == loaded["sha256"], f"written input {input_sha} != source {loaded['sha256']}"
    trace.emit("editor_input", ROLE, {"file": input_file, "sha256": input_sha})  # as run_editor does
    sent = (trace.dir / input_file).read_text(encoding="utf-8")
    if loaded.get("split"):
        return await call_ring_editor_split(
            trace, sent, input_sha, loaded["facts"], loaded["would_reject"],
            audit_config=loaded["audit_config"], synthesis_config=loaded["synthesis_config"],
            audit_from=loaded["audit_from"])
    if loaded["topology"] == "token_ring":
        return await call_ring_editor(trace, sent, input_sha, loaded["facts"],
                                      loaded["would_reject"], config=loaded["config"],
                                      detail=loaded["detail"])
    return await call_editor(trace, sent, input_sha, loaded["baseline"],
                             loaded["would_reject"], loaded["degraded"], loaded["fact_ids"],
                             config=loaded["config"], detail=loaded["detail"])


async def live(loaded: dict | None) -> int:
    if loaded is None:
        print("no replay started: --check failed (0 model calls)")
        return 1
    events, error = [], None
    try:
        async for event in relay(lambda trace: replay(trace, loaded),
                                 f"Editor replay of {loaded['run_id']}", render=lambda e: e):
            print(line(event), flush=True)
            events.append(event)
    except Exception as exc:  # the run failed; it is in the trace as run_failed
        error = repr(exc)
    if not events:
        print(f"REPLAY FAILED before any event: {error}")
        return 1
    output = next((e.payload for e in events if e.type == "editor_output"), None)
    invalid = next((e.payload for e in events if e.type == "editor_invalid"), None)
    synthesis = next((e.payload for e in events if e.type == "editor_synthesis"), None)
    trips = [e.payload for e in events if e.type == "round_trip"]
    print("\n--- replay")
    print(f"editor       {'valid' if output and output['valid'] else 'invalid'}")
    for message in (invalid or {}).get("errors", []) + (invalid or {}).get("violations", []):
        print(f"  {message}")
    if synthesis:
        print(f"disposition  {synthesis['disposition']}")
    print(f"calls        {len(trips)} · estimated cost ${sum(t['est_cost_usd'] for t in trips):.6f}")
    if error:
        print(f"run failed   {error}")
    print(f"trace: traces/{events[-1].run_id}")
    return 0 if events[-1].type == "run_complete" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dir", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--effort")
    parser.add_argument("--split", action="store_true")
    parser.add_argument("--audit-model")
    parser.add_argument("--audit-effort")
    parser.add_argument("--synthesis-model")
    parser.add_argument("--synthesis-effort")
    parser.add_argument("--audit-from", type=Path)
    parser.add_argument("--detail", choices=DETAIL_LEVELS)
    args = parser.parse_args()
    halves = (args.audit_model, args.audit_effort, args.synthesis_model, args.synthesis_effort,
              args.audit_from)
    if args.split and (args.model or args.effort):
        parser.error("--split takes --audit-*/--synthesis-*, not --model/--effort")
    if not args.split and any(x is not None for x in halves):
        parser.error("--audit-*, --synthesis-* and --audit-from need --split")
    if args.split and args.detail is not None:
        parser.error("--detail is for the one-call Editor: the split's prompts (6e) know no level")
    if args.split:
        loaded = check_split(args.trace_dir, (args.audit_model, args.audit_effort),
                             (args.synthesis_model, args.synthesis_effort), args.audit_from)
    else:
        loaded = check(args.trace_dir, args.model, args.effort, args.detail or DEFAULT_DETAIL)
    if args.check:
        sys.exit(0 if loaded else 1)
    sys.exit(asyncio.run(live(loaded)))


if __name__ == "__main__":
    main()
