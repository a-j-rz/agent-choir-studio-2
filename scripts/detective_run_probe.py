"""Prove the Detective as every run's last step, offline (6f.5 stage 1). No model calls.

    python -m scripts.detective_run_probe --offline

Each case is a traced deliberation run (choir.deliberation.deliberation_run) on
scripts.choir_probe's fakes. A thin client in front of choir_probe's fake client scripts the
Detective's call:
- "ok": one soft finding quoting a turn, one untraced ledger item quoting the answer, and every
  bridge, each reason carrying a marker;
- "fail": a final error;
- "invalid": text that is not the schema;
- "slow": waits, so a cancel lands inside the call.

     1  order: in a token-ring run and a hub-and-spoke run, every Detective event comes after
        editor_output and before run_complete; detective.json and convergence.json exist and
        are named by their events' SHA-256
     2  failure leaves the run alone: with the call failing, then invalid, the run's status and
        outcome equal the clean run's; detective.json says failed / invalid, soft not assessed,
        "not yet" kept
     3  skips: a run that ends at the Host, and a run with an invalid Editor, each get exactly one
        detective_skipped and no detective.json
     4  the prefix hash: the live detective.json is accepted by the scorecard; one byte changed in
        an event before events_upto_seq is refused; one changed after it is accepted; the eight
        replayed 6f.1 reports are still accepted
     5  one cost: the scorecard's total equals the sum of the run's calls' cost_usd, Detective
        included, once, in one row
     6  the report from the folder alone: no flags; all nine measures assessed in the ring run;
        in the hub run only the two the topology rules out
     7  no leak forward: no raw request in the run holds the Detective's output or a key of
        detective.json
     8  abort: a run cancelled inside the Detective's call is aborted, with no detective.json
"""

import argparse
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import core.llm as llm
import scripts.choir_probe as probe
from choir import scorecard as sc
from core.trace import TRACES_DIR
from scripts import offline_traces
from scripts import run_deliberation
from scripts import run_report as rr
from scripts.skip import Skip, check_tally, closing, tally, verdict  # 8a: case 4's history

RING_SCORES, HUB_SCORES = (2, 2, 1, 0, 0), (1, 0, 1, 0, 1)
MARKER = "DETECTIVE-MARKER-7f3a"
REPLAYS = TRACES_DIR / "detective-replay-20261201T174103297161Z"
DETECTIVE_KEYS = ("soft_findings_by_turn", "groundedness", "second_hand_chains",
                  "channels_checked_not_carrying", "self_limitation", "model_pass",
                  "audited_after", "events_upto_seq")
check = probe.check


def words(text, n):
    return " ".join(text.split()[:n])


def strings(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif isinstance(value, str):
        yield value


def scripted_detective(doc: dict) -> dict:
    """A valid output, quoting what the input holds: a finding on the first turn, an untraced
    ledger item from the answer, every bridge used as an argument when it has one."""
    first = doc["turns"][0]
    turn_text = first["said"]["position"]
    findings = [{"turn": {"figure_id": first["figure_id"], "round": first["round"]},
                 "quote": words(turn_text, 5), "reason": f"{MARKER} probe finding",
                 "kind": "modern_knowledge", "confidence": "low"}]
    bridges = [{"figure_id": f["figure_id"], "round": e["round"], "number": e["number"],
                "reason": f"{MARKER} probe bridge", "used_as": "not_used", "quote": None}
               for f in doc["figures"] for e in f["explanations"]]
    leaves = [s for s in strings(doc["answer"]) if len(s.split()) >= 3]  # the fake answer is
    ledger = [{"quote": words(leaves[0], 6), "figures": [], "turns": [], "passages": [],  # two words
               "facts": [], "reason": f"{MARKER} probe claim", "status": "untraced"}]
    return {"findings": findings, "bridges": bridges, "ledger": ledger}


ANSWER = "Reason should govern the mind, and the figures say so in their own words."


def lengthen_answer(raw, request):
    """choir_probe's Editor answers "probe answer"; a ledger quote needs three words. Only the
    answer text changes, so every Editor check still sees the same output."""
    body = json.loads(raw.text)
    for item in body["output"]:
        if item["type"] == "message":
            for part in item["content"]:
                out = json.loads(part["text"])
                if isinstance(out, dict) and "synthesis" in out:
                    out["synthesis"]["answer"] = ANSWER
                    part["text"] = json.dumps(out)
    return probe.FakeRaw(body, request)


class Client:
    def __init__(self):
        self.mode = "ok"

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        if fmt in ("editor_output", "editor_ring_output"):
            return lengthen_answer(
                await probe.FAKE_CLIENT.responses.with_raw_response.create(**request), request)
        if fmt != "detective_output":
            return await probe.FAKE_CLIENT.responses.with_raw_response.create(**request)
        if self.mode == "fail":
            raise probe.err_quota()
        if self.mode == "slow":
            await asyncio.sleep(5)
        if self.mode == "invalid":
            return probe.FakeRaw({"output": [probe.message("not a detective output")]}, request)
        doc = json.loads(request["input"][0]["content"])
        return probe.FakeRaw({"output": [probe.message(scripted_detective(doc))]}, request)


CLIENT_STATE = Client()
CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=SimpleNamespace(
    create=CLIENT_STATE.create)))


async def run(scores=RING_SCORES, mode="ok", on_event=None, **scenario):
    CLIENT_STATE.mode = mode
    events, error, run_dir, summary = await probe.run_case(
        probe.Scenario(scores=scores, **scenario), on_event=on_event)
    return events, error, run_dir, summary


def of(events, kind):
    return [e for e in events if e.type == kind]


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def outcome(events):
    done = of(events, "run_complete")
    if not done:
        return None
    p = done[0].payload
    return {"host_outcome": p.get("host_outcome"), "topology": p.get("topology"),
            "choir": (p.get("choir") or {}).get("run_outcome"),
            "disposition": (p.get("editor") or {}).get("disposition")}


# ---------------------------------------------------------------- cases

async def case_1(runs):
    misses = []
    for name in ("ring", "hub"):
        events, error, run_dir, summary = runs[name]
        check(summary["status"] == "complete", f"{name}: status {summary['status']} {error}",
              misses)
        types = [e.type for e in events]
        editor_at = types.index("editor_output") if "editor_output" in types else None
        done_at = types.index("run_complete") if "run_complete" in types else None
        det = [i for i, e in enumerate(events) if e.role == "detective"]
        check(editor_at is not None and done_at is not None and det
              and all(editor_at < i < done_at for i in det),
              f"{name}: Detective events at {det}, editor_output {editor_at}, "
              f"run_complete {done_at}", misses)
        for kind, file in (("detective_report", "detective.json"),
                           ("convergence_report", "convergence.json")):
            ev = of(events, kind)
            path = run_dir / file
            check(len(ev) == 1 and path.is_file() and ev[0].payload["file"] == file
                  and ev[0].payload["sha256"] == file_sha(path),
                  f"{name}: {kind} {[e.payload for e in ev]} vs {file}", misses)
        check(not of(events, "detective_error") and not of(events, "detective_skipped"),
              f"{name}: {[e.payload for e in events if e.type.startswith('detective_e')]}",
              misses)
    return runs["ring"][2], misses


async def case_2(clean):
    misses = []
    for mode in ("fail", "invalid"):
        events, error, run_dir, summary = await run(mode=mode)
        check(summary["status"] == clean[3]["status"] == "complete",
              f"{mode}: status {summary['status']} {error}", misses)
        check(outcome(events) == outcome(clean[0]),
              f"{mode}: outcome {outcome(events)} vs {outcome(clean[0])}", misses)
        path = run_dir / "detective.json"
        if not path.is_file():
            check(False, f"{mode}: no detective.json", misses)
            continue
        report = json.loads(path.read_text())
        mp = report["model_pass"]
        check(mp["status"] == ("failed" if mode == "fail" else "invalid"),
              f"{mode}: model_pass {mp.get('status')}", misses)
        check(report["run_level"]["soft"] == "not assessed (6f.3)"
              and "not_yet" in report["statements"],
              f"{mode}: soft {report['run_level']['soft']}", misses)
    return None, misses


async def case_3():
    misses = []
    saved = probe.TRIAGE
    probe.TRIAGE = {**saved, "outcome": "answer_directly", "direct_answer": "Plainly.",
                    "canonical_question": None, "answer_criterion": None,
                    "factual_posture": None, "factual_gaps": []}
    try:
        host_end = await run()
    finally:
        probe.TRIAGE = saved
    bad_editor = await run(editor=("c1",))
    for name, (events, error, run_dir, summary) in (("host end", host_end),
                                                     ("invalid Editor", bad_editor)):
        skips = of(events, "detective_skipped")
        check(len(skips) == 1 and not (run_dir / "detective.json").exists()
              and not [e for e in events if e.role == "detective"
                       and e.type != "detective_skipped"],
              f"{name}: skips {[s.payload for s in skips]} status {summary['status']}", misses)
    check(of(bad_editor[0], "editor_invalid"), "the invalid-Editor run had a valid Editor", misses)
    check(of(host_end[0], "run_complete") and outcome(host_end[0])["host_outcome"] ==
          "answered_directly", f"host end {outcome(host_end[0])}", misses)
    return None, misses


async def case_4(ring):
    misses = []
    run_dir = ring[2]
    report = json.loads((run_dir / "detective.json").read_text())
    upto = report["run"]["events_upto_seq"]
    try:
        sc.build_scorecard(run_dir)
        accepted = True
    except sc.InputMismatch as error:
        accepted = False
        misses.append(f"live detective.json refused: {error}")
    check(accepted and upto < ring[0][-1].seq, f"upto {upto}", misses)
    with tempfile.TemporaryDirectory() as tmp:
        for where, expect_refused in (("before", True), ("after", False)):
            copy_dir = Path(tmp) / f"{where}-{run_dir.name}"
            shutil.copytree(run_dir, copy_dir)
            lines = (copy_dir / "events.jsonl").read_bytes().splitlines(keepends=True)
            seqs = [json.loads(line)["seq"] for line in lines]
            i = seqs.index(2) if where == "before" else len(lines) - 1  # an early event; the last
            assert (seqs[i] <= upto) == (where == "before")
            lines[i] = lines[i].replace(b'"seq":', b'"seq" :', 1)  # one byte, still valid JSON
            (copy_dir / "events.jsonl").write_bytes(b"".join(lines))
            try:
                sc.build_scorecard(copy_dir)
                refused = False
            except sc.InputMismatch:
                refused = True
            check(refused == expect_refused,
                  f"a byte changed {where} seq {upto}: refused {refused}", misses)
    if not REPLAYS.is_dir():  # 8a: the replayed-report part is about one historical local folder
        if misses:  # the mechanism part above failed: the case fails, whatever is absent
            return run_dir, misses
        return Skip(f"{REPLAYS.name} not in traces/ (the prefix-hash mechanism part passed)"), []
    replayed = sorted(REPLAYS.glob("*.detective.json"))
    for path in replayed:
        source = TRACES_DIR / path.name.split(".")[0]
        try:
            sc.build_scorecard(source, detective=path)
        except sc.InputMismatch as error:
            misses.append(f"replay {path.name} refused: {error}")
    check(len(replayed) == 8, f"{len(replayed)} replayed reports found", misses)
    return run_dir, misses


async def case_5(ring):
    misses = []
    events, _, run_dir, _ = ring
    calls = sum(e.payload["est_cost_usd"] for e in of(events, "round_trip"))
    detective = sum(e.payload["est_cost_usd"] for e in of(events, "round_trip")
                    if e.role == "detective")
    cost = sc.build_scorecard(run_dir)["clusters"][0]["measures"][0]
    rows = [r for r in cost["breakdown"]["rows"] if r[0].startswith("Detective")]
    check(detective > 0 and abs(cost["value"] - round(calls, 8)) < 1e-9
          and abs(cost["detective_cost_usd"] - detective) < 1e-12 and len(rows) == 1
          and "in this run" in rows[0][2],
          f"calls {calls} detective {detective} scorecard {cost['value']} rows {rows}", misses)
    return run_dir, misses


async def case_6(runs):
    misses = []
    for name, allowed in (("ring", set()), ("hub", {"stop_votes", "challenges"})):
        run_dir = runs[name][2]
        card = sc.build_scorecard(run_dir)  # the folder alone: no flags
        html = rr.render(card)
        statuses = {m["key"]: m["status"] for c in card["clusters"] for m in c["measures"]}
        grey = {k for k, s in statuses.items() if s in ("not_assessed", "not_in_topology")}
        check(card["inputs"]["detective"] and card["inputs"]["convergence"]
              and card["inputs"]["model_pass"] and grey == allowed
              and card["independence"]["status"] == "signal"
              and all(statuses[k] == "not_in_topology" for k in allowed) and "<svg" in html,
              f"{name}: {statuses} inputs {[k for k, v in card['inputs'].items() if v]}", misses)
        # run_deliberation's own step: after the relay, from the folder alone, no flags
        (run_dir / "report.html").unlink(missing_ok=True)
        shown = run_deliberation.render_report(run_dir.name)
        check(shown == f"traces/{run_dir.name}/report.html"
              and (run_dir / "report.html").read_text(encoding="utf-8") == html,
              f"{name}: render_report → {shown}", misses)
    return runs["ring"][2], misses


async def case_7(runs):
    misses = []
    for name in ("ring", "hub"):
        run_dir = runs[name][2]
        report_text = (run_dir / "detective.json").read_text()
        check(MARKER in report_text, f"{name}: the scripted output did not reach the report",
              misses)
        for raw in sorted((run_dir / "raw").glob("*.json")):
            body = json.loads(raw.read_text())
            if not isinstance(body, dict) or "request" not in body:
                continue
            text = json.dumps(body["request"], ensure_ascii=False)
            leaks = [k for k in DETECTIVE_KEYS if f'"{k}"' in text or f'\\"{k}\\"' in text]
            if MARKER in text:
                leaks.append(MARKER)
            check(not leaks, f"{name}: {raw.name} request holds {leaks}", misses)
    return runs["ring"][2], misses


async def case_8():
    misses = []
    events, error, run_dir, summary = await run(mode="slow",
                                                on_event=lambda e: e.type == "detective_bound")
    check(summary["status"] == "aborted" and of(events, "detective_bound")
          and not (run_dir / "detective.json").exists()
          and not (run_dir / "convergence.json").exists(),
          f"status {summary['status']} files {[p.name for p in run_dir.iterdir()]}", misses)
    return run_dir, misses


async def offline() -> int:
    restore = probe.install_fakes()
    saved_client = llm._client
    llm._client = CLIENT
    rows = []

    async def go(label, coro):
        try:
            where, misses = await coro
        except Exception as error:  # a case that crashes is a failing case
            where, misses = None, [f"case raised {error!r}"]
        rows.append((label, where, misses))

    try:
        runs = {"ring": await run(RING_SCORES), "hub": await run(HUB_SCORES)}
        await go("1  order: after editor_output, before run_complete; files named", case_1(runs))
        await go("2  a failed / invalid Detective leaves the run alone", case_2(runs["ring"]))
        await go("3  skips: Host end, invalid Editor", case_3())
        await go("4  the prefix hash", case_4(runs["ring"]))
        await go("5  one cost: the Detective once", case_5(runs["ring"]))
        await go("6  the report from the folder alone", case_6(runs))
        await go("7  no leak forward", case_7(runs))
        await go("8  abort inside the Detective's call", case_8())
    finally:
        llm._client = saved_client
        restore()
    for label, where, misses in rows:
        shown = (where.reason if isinstance(where, Skip)
                 else where.name if hasattr(where, "name") else "-")
        print(f"{verdict(where, misses)}  {label:<64} {shown}")
        for miss in misses:
            print(f"      {miss}")
    counts = tally(rows)
    problems = check_tally(rows, counts)
    for problem in problems:
        print(f"FAIL  tally: {problem}")
    print("\n" + closing(len(rows), counts, problems, "0 live model calls"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
