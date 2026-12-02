"""7b.1 stage 3, Part B: the paired test. Per question, arm A (with pack), then arm B (without).

    python -m scripts.paired_7b1 --list-pairs   # the selection, counts only, no network
    python -m scripts.paired_7b1 --run          # live: A then B per question, once each
    python -m scripts.paired_7b1 --compare      # from run folders only (traces/paired_7b1/)

Arm A is a normal full run (run_deliberation's live run, --auto). Arm B replays arm A's Host:
call_model's client is wrapped so that the Host's three formats (triage, classification, cast)
are answered from arm A's recorded raw responses — the classification is arm A's final one — and
every other call (figures, Oracle, Editor, Detective) goes to the real client. The Researcher is
off: the Host's score-and-cast step is replaced, for arm B only, by one final score and the cast,
so ChoirInput.fact_pack is null. Both arms therefore have the same canonical question, cast and
topology; the only difference a figure can see is the pack. A replayed response is recorded with
zero usage (it was paid for in arm A) and its id marked "replay:…", so no cost is counted twice and
no replay passes for a fresh API response. Arm B's trace has a paired_run event and annotations
paired_with: <arm A run id>, host: replayed, researcher: off.

Selection (B2, fixed): live runs dated 2026-11-30 or earlier, topology hub-and-spoke, at least
one needs_research gap and at least one figure turn; most recent first, at most 4; each one's
original_question verbatim. Budget (B3): at most 8 runs, OpenAI at most $1.50, Exa at most $0.10;
crossing a ceiling stops before the next run; Exa 401/402 stops the batch; nothing is re-run.
"""

import argparse
import asyncio
import json
import sys
from functools import partial
from types import SimpleNamespace

import core.llm as llm
import host.run as host_run
from choir.deliberation import deliberation_run
from core.config import EXA_PRICE_PER_REQUEST_USD
from core.runner import relay
from core.trace import TRACES_DIR
from host.cast import select_cast
from host.score import score_canonical
from scripts.compare_7b1 import measure
from scripts.run_report import finished_runs, liveness

MAX_PAIRS = 4
MAX_RUNS = 8
OPENAI_CEILING_USD = 1.50
EXA_CEILING_USD = 0.10
LATEST_DAY = "20261130"
OUT = TRACES_DIR / "paired_7b1"
HOST_FORMATS = ("host_triage", "host_classification", "host_cast")


def events_of(run_id):
    return [json.loads(x) for x in
            (TRACES_DIR / run_id / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def select_pairs() -> list[dict]:
    chosen = []
    for d in finished_runs(TRACES_DIR):
        if d.name[:8] > LATEST_DAY:
            continue
        events = events_of(d.name)
        rec = next((e["payload"] for e in events if e["type"] == "host_decision_record"), None)
        if not rec or (rec.get("scoring") or {}).get("topology") != "hub_and_spoke":
            continue
        gaps = (rec.get("triage") or {}).get("factual_gaps") or []
        needs = sum(g["kind"] == "needs_research" for g in gaps)
        turns = sum(e["type"] in ("contribution", "ring_turn") for e in events)
        if not needs or not turns or liveness(d) != "live":
            continue
        chosen.append({"source": d.name, "needs_research": needs, "other_gaps": len(gaps) - needs,
                       "figure_turns": turns, "question": rec["original_question"]})
        if len(chosen) == MAX_PAIRS:
            break
    return chosen


def list_pairs() -> int:
    pairs = select_pairs()
    print(f"{len(pairs)} source run(s) selected (at most {MAX_PAIRS}):")
    for p in pairs:
        print(f"  {p['source']} · needs_research gaps {p['needs_research']} · other gaps "
              f"{p['other_gaps']} · figure turns {p['figure_turns']}")
    print("network calls: 0")
    return 0


# ---- arm B's Host replay ------------------------------------------------------------------------

def recorded_host(run_id) -> dict[str, dict]:
    """Arm A's raw Host response bodies by format: the last of each (the final classification)."""
    bodies = {}
    for e in events_of(run_id):
        if e["type"] == "round_trip" and e["role"] == "host":
            raw = json.loads((TRACES_DIR / run_id / "raw" / e["payload"]["raw_file"]).read_text())
            bodies[raw["request"]["text"]["format"]["name"]] = raw["response"]
    missing = [f for f in HOST_FORMATS if f not in bodies]
    if missing:
        raise RuntimeError(f"arm A {run_id} has no recorded {missing}")
    return bodies


ZERO_USAGE = SimpleNamespace(
    input_tokens=0, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0),
    output_tokens=0, output_tokens_details=SimpleNamespace(reasoning_tokens=0))


class Replayed:
    """One replayed Host response, as call_model reads a raw response."""

    def __init__(self, body: dict, arm_a: str):
        body = {**body, "id": f"replay:{body.get('id')}", "replayed_from": arm_a,
                "usage": {"input_tokens": 0, "output_tokens": 0}}
        self.text = json.dumps(body)
        self._body = body

    def parse(self):
        text = "".join(part["text"] for item in self._body["output"] if item["type"] == "message"
                       for part in item.get("content", []) if part.get("type") == "output_text")
        return SimpleNamespace(usage=ZERO_USAGE, output_text=text)


class HostReplayClient:
    """The Host's formats from arm A's recording; everything else from the real client."""

    def __init__(self, real, bodies: dict[str, dict], arm_a: str):
        self.real, self.bodies, self.arm_a = real, bodies, arm_a
        self.replayed: list[str] = []
        self.responses = SimpleNamespace(with_raw_response=SimpleNamespace(create=self._create))

    async def _create(self, **request):
        name = (request.get("text") or {}).get("format", {}).get("name")
        if name in HOST_FORMATS:
            self.replayed.append(name)
            return Replayed(self.bodies[name], self.arm_a)
        return await self.real.responses.with_raw_response.create(**request)


async def no_research_score_and_cast(trace, t):
    """Arm B: one final score (served from arm A's final classification) and the cast; no
    Researcher, so no pack."""
    question = t.output.canonical_question
    scored = await score_canonical(trace, question, status="final")
    c = scored.classification
    cast = await select_cast(trace, question, c.primary_archetype, list(c.secondary_archetypes))
    return host_run.HostPath(scored, None, None, None, None, cast)


async def arm_b_body(trace, question, arm_a):
    trace.annotate("paired_with", arm_a)
    trace.annotate("host", "replayed")
    trace.annotate("researcher", "off")
    trace.emit("paired_run", "system", {"paired_with": arm_a, "host": "replayed",
                                        "researcher": "off"})
    return await deliberation_run(trace, question=question, condition="A", interactive=False)


async def run_arm_b(question, arm_a) -> tuple[str | None, str | None, list[str]]:
    real_client = llm.get_client()
    client = HostReplayClient(real_client, recorded_host(arm_a), arm_a)
    saved = llm._client, host_run._score_and_cast
    llm._client, host_run._score_and_cast = client, no_research_score_and_cast
    run_id, error = None, None
    try:
        async for event in relay(partial(arm_b_body, question=question, arm_a=arm_a),
                                 f"7b.1 paired arm B (paired with {arm_a})", render=lambda e: e):
            run_id = event.run_id
            if event.type == "run_failed":
                error = event.payload["error"]
    except Exception as exc:  # recorded; the batch moves on
        error = error or repr(exc)
    finally:
        llm._client, host_run._score_and_cast = saved
    if run_id:
        from scripts.run_deliberation import render_report
        render_report(run_id)
    return run_id, error, client.replayed


# ---- the batch ----------------------------------------------------------------------------------

def run_costs(run_id) -> tuple[float, int, list]:
    events = events_of(run_id)
    usd = sum(e["payload"]["est_cost_usd"] for e in events if e["type"] == "round_trip")
    searches = sum(e["type"] == "research_query" for e in events)
    codes = [e["payload"].get("http_status") for e in events if e["type"] == "research_refused"
             and e["payload"]["reason"] == "search_failed"]
    return usd, searches, codes


def run_dirs() -> set[str]:
    return {d.name for d in TRACES_DIR.iterdir() if d.is_dir() and (d / "events.jsonl").is_file()}


async def run_batch() -> int:
    from scripts.run_deliberation import check, live
    pairs = select_pairs()
    if len(pairs) < 2:
        print(f"{len(pairs)} pair(s) qualify: fewer than 2, no run started")
        return 1
    if check() != 0:
        print("pre-flight failed: no run started (0 model calls)")
        return 1
    openai_usd = exa_usd = 0.0
    runs, out, stop = 0, [], None

    def ceiling():
        if runs >= MAX_RUNS:
            return f"{MAX_RUNS} runs reached"
        if openai_usd > OPENAI_CEILING_USD or exa_usd > EXA_CEILING_USD:
            return f"ceiling crossed (OpenAI ${openai_usd:.4f}, Exa ${exa_usd:.3f})"
        return None

    for n, p in enumerate(pairs, 1):
        entry = {"source": p["source"], "a": None, "b": None, "skipped": None}
        out.append(entry)
        if (stop := ceiling()):
            entry["skipped"] = f"batch stopped before arm A: {stop}"
            break
        before = run_dirs()
        code = await live(p["question"], interactive=False)
        new = sorted(run_dirs() - before)
        runs += 1
        if len(new) != 1:
            entry["skipped"] = f"arm A: expected one new run folder, found {new}"
            continue
        entry["a"] = a = new[0]
        usd, searches, codes = run_costs(a)
        openai_usd += usd
        exa_usd += searches * EXA_PRICE_PER_REQUEST_USD
        print(f"\n######## pair {n} arm A {p['source']} → traces/{a} · exit {code} · cumulative "
              f"OpenAI ${openai_usd:.4f} · Exa ${exa_usd:.3f}", flush=True)
        if any(c in (401, 402) for c in codes):
            stop = f"Exa HTTP {codes}: key or credit"
            entry["skipped"] = f"arm B not run: {stop}"
            break
        a_events = events_of(a)
        ci = next((e["payload"] for e in a_events if e["type"] == "choir_input"), None)
        turns = sum(e["type"] in ("contribution", "ring_turn") for e in a_events)
        if ci is None or ci.get("fact_pack") is None or not turns:
            entry["skipped"] = ("arm B not run: arm A ended without a pack" if ci and not
                                ci.get("fact_pack") else "arm B not run: arm A did not reach "
                                "the Choir")
            print(f"######## pair {n}: {entry['skipped']}")
            continue
        if (stop := ceiling()):
            entry["skipped"] = f"arm B not run: {stop}"
            break
        b, error, replayed = await run_arm_b(p["question"], a)
        runs += 1
        entry.update(b=b, b_error=error, host_replayed=replayed)
        if b:
            usd, searches, _ = run_costs(b)
            openai_usd += usd
            exa_usd += searches * EXA_PRICE_PER_REQUEST_USD
        print(f"\n######## pair {n} arm B → traces/{b} · {'FAILED ' + error[:100] if error else 'ok'}"
              f" · Host replayed {replayed} · cumulative OpenAI ${openai_usd:.4f} · Exa "
              f"${exa_usd:.3f}", flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / "batch.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"\nbatch: {runs} run(s) · OpenAI ${openai_usd:.4f} · Exa ${exa_usd:.3f}"
          + (f" · stopped: {stop}" if stop else ""))
    return 0


# ---- B4: the comparison, from run folders only --------------------------------------------------

def editor_view(run_id) -> dict:
    events = events_of(run_id)
    summary = json.loads((TRACES_DIR / run_id / "summary.json").read_text())
    audit = next((e["payload"] for e in events if e["type"] == "editor_audit"), None)
    return {"disposition": summary["annotations"].get("disposition"),
            "answer_class": {f["figure_id"]: f["answer_class"] for f in (audit or {}).get("figures", [])}}


def compare() -> int:
    batch = json.loads((OUT / "batch.json").read_text())
    totals = {"A": [0, 0, 0, 0, 0], "B": [0, 0, 0, 0, 0]}  # turns, declines, asked, naming, $
    moves = []
    for entry in batch:
        print(f"\n=== pair {entry['source']}")
        if entry.get("skipped"):
            print(f"  {entry['skipped']}")
        if not (entry.get("a") and entry.get("b")):
            continue
        a, b = measure(entry["a"]), measure(entry["b"])
        ea, eb = editor_view(entry["a"]), editor_view(entry["b"])
        print(f"  arm A traces/{entry['a']}/report.html · arm B traces/{entry['b']}/report.html")
        print(f"  same question {a['question'] == b['question']} · topology {a['topology']} / "
              f"{b['topology']} · cast same "
              f"{sorted(a['figures']) == sorted(b['figures'])} · pack A {bool(a['pack'])} / B "
              f"{bool(b['pack'])}")
        if a["pack"]:
            print("  arm A pack:")
            print("\n".join(f"    | {x}" for x in a["pack"]["view_text"].splitlines()))
        print(f"  {'':<28}{'A (pack)':<40}B (no pack)")
        for label, key in (("figure turns", "turns"), ("declines", "declines"),
                           ("Oracle sent", "oracle_requests"), ("…naming", "oracle_naming"),
                           ("Oracle refused", "oracle_refused"), ("…by reason", "oracle_refused_by"),
                           ("…naming", "oracle_refused_naming"), ("OpenAI $", "openai_usd"),
                           ("wall s", "wall_s")):
            print(f"  {label:<28}{str(a[key]):<40}{b[key]}")
        print(f"  {'Editor disposition':<28}{str(ea['disposition']):<40}{eb['disposition']}")
        print(f"  {'A: turns echoing a claim':<28}{a['echo_turns']} of {a['turns']}")
        print(f"  {'A: turns mentioning facts':<28}{a['mention_turns']} of {a['turns']}")
        for fid in sorted(set(a["figures"]) | set(b["figures"])):
            fa, fb = a["figures"].get(fid), b["figures"].get(fid)
            sa = ",".join(fa["statuses"]) if fa else "-"
            sb = ",".join(fb["statuses"]) if fb else "-"
            print(f"  {fid:<28}{sa + ' / ' + str(ea['answer_class'].get(fid)):<40}"
                  f"{sb} / {eb['answer_class'].get(fid)}")
            if fa and fb and fa["declined"] != fb["declined"]:
                moves.append(f"{fid} ({entry['source'][-4:]}): "
                             f"{'declined with pack, grounded without' if fa['declined'] else 'grounded with pack, declined without'}")
        for arm, m in (("A", a), ("B", b)):
            t = totals[arm]
            t[0] += m["turns"]; t[1] += m["declines"]
            t[2] += m["oracle_requests"] + m["oracle_refused"]
            t[3] += m["oracle_naming"] + m["oracle_refused_naming"]
            t[4] += m["openai_usd"]
    print("\n=== totals (observations from single samples, not effect sizes)")
    for arm in ("A", "B"):
        t = totals[arm]
        print(f"  arm {arm}: declines {t[1]} of {t[0]} figure turns · Oracle requests naming the "
              f"question {t[3]} of {t[2]} (sent + refused) · OpenAI ${t[4]:.4f}")
    print("  figures moving between decline and grounded across arms: "
          + ("; ".join(moves) if moves else "none"))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list-pairs", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    if args.list_pairs:
        return list_pairs()
    if args.run:
        return asyncio.run(run_batch())
    return compare()


if __name__ == "__main__":
    sys.exit(main())
