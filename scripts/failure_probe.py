"""Failures, named in the record (8a; 8b extends it). Offline: scripted fakes, no network.

    python -m scripts.failure_probe --offline

Built on choir_probe's fakes (install_fakes, Scenario, run_case) and, where a ring is needed,
ring_run_probe's ring client. Each case asserts on summary.json, not only on events: the
`failure` annotation (core.failure.describe_failure), `degraded` and `degraded_classes`, the
config snapshot's research and intervention sections, the finally guard, and the SKIP sentinel.

    1  clean hub run: complete; no failure; no degraded_classes
    2  degraded hub run (one invalid figure): degraded, degraded_classes
    3  degraded ring run (a figure fails in round 2): degraded_classes names ring_turn_invalid
    4  hub hard fail: stage choir, class hard_fail, figures both failed; a cancelled lane is not
    5  ring hard fail in round 2: the same, from the ring's raise site
    6  Host triage invalid: stage host_triage, class invalid
    7  Host triage call, two transient errors: host_triage, transient_exhausted, one retry
    8  Host score invalid, then Host score transient-exhausted: stage host_score both times
    9  Researcher failed: stage researcher; host_outcome still researcher_failed
    10 Editor invalid (unparseable): stage editor, class invalid
    11 Editor transient exhausted: stage editor, class transient_exhausted, one retry, no synthesis
    12 preflight refusal (the real guard, a temporary horizons copy, a file missing): preflight
    13 abort mid-lane: aborted, no failure annotation
    14 config_snapshot(): research and intervention, every constant; a patched one shows
    15 the finally guard passes on the tree, fails on a copy of core/runner.py awaiting in finally
    16 the SKIP sentinel: intervention_probe case 10 on an empty OLD_RUN is SKIP, not pass or fail
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import choir.deliberation as deliberation
import core.config as config
import core.llm as llm
from epistemic import horizon
from host.cast import load_roster
import scripts.choir_probe as probe
import scripts.ring_run_probe as rrp
from scripts import finally_guard

ROOT = Path(__file__).resolve().parent.parent
CAST = probe.CAST
A, B, C, D = CAST  # marcus_aurelius, plato, frederick_douglass, charles_darwin
RING = rrp.RING_SCORES
check = probe.check
RESEARCH_CONSTANTS = [
    "EXA_NUM_RESULTS", "EXA_PRICE_PER_REQUEST_USD", "EXA_SEARCH_TYPE", "EXA_SEARCH_URL",
    "RESEARCH_CHALLENGE_MARKERS", "RESEARCH_CHALLENGE_MAX_CHARS", "RESEARCH_EXTRACT_MAX_WORDS",
    "RESEARCH_EXTRACT_MIN_WORDS", "RESEARCH_FETCH_MAX_BYTES", "RESEARCH_FETCH_TIMEOUT_S",
    "RESEARCH_MAX_CLAIMS_PER_GAP", "RESEARCH_MAX_FETCHES", "RESEARCH_MAX_FETCHES_PER_QUERY",
    "RESEARCH_MAX_QUERIES", "RESEARCH_MAX_ROUND_TRIPS", "RESEARCH_PAGE_TEXT_MAX_CHARS"]
INTERVENTION_CONSTANTS = ["INTERVENTION_MAX_ROUND_TRIPS", "INTERVENTION_SUBSTRATE_VERSION"]


class Client:
    """A call format's output replaced as a case says (an unparseable answer); everything else to
    ring_run_probe's ring client, which hands what it does not script to choir_probe's fakes."""

    def __init__(self):
        self.override: dict[str, str] = {}

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        if fmt in self.override:
            return probe.FakeRaw({"output": [probe.message(self.override[fmt])]}, request)
        return await rrp.SCRIPT.create(**request)


CLIENT = Client()


async def run(scenario, ring=None, override=None, on_event=None):
    CLIENT.override = dict(override or {})
    rrp.SCRIPT.reset(ring)
    try:
        events, error, run_dir, summary = await probe.run_case(scenario, on_event=on_event)
    finally:
        CLIENT.override = {}
    return events, error, run_dir, summary


def notes(summary):
    return summary.get("annotations", {})


def failure(summary):
    return notes(summary).get("failure") or {}


def of(events, kind, role=None):
    return [e for e in events if e.type == kind and (role is None or e.role == role)]


def expect_failure(summary, misses, stage, cls, role=None):
    f = failure(summary)
    check(summary["status"] == "failed" and summary["schema_version"] == "8",
          f"status {summary['status']} schema {summary['schema_version']}", misses)
    check(f.get("stage") == stage and f.get("class") == cls
          and (role is None or f.get("role") == role) and f.get("error"),
          f"failure {f}", misses)
    return f


# ---------------------------------------------------------------- 1–5: the Choir

async def case_1():
    misses = []
    _, error, run_dir, summary = await run(probe.Scenario())
    check(summary["status"] == "complete" and summary["schema_version"] == "8"
          and "failure" not in notes(summary) and "degraded_classes" not in notes(summary),
          f"status {summary['status']} {error} annotations {sorted(notes(summary))}", misses)
    return run_dir, misses


async def case_2():
    misses = []
    _, error, run_dir, summary = await run(probe.Scenario(figure={B: "invalid"}))
    check(summary["status"] == "complete" and notes(summary).get("degraded") == [B]
          and notes(summary).get("degraded_classes") == {B: "contribution_invalid"}
          and "failure" not in notes(summary),
          f"degraded {notes(summary).get('degraded')} classes "
          f"{notes(summary).get('degraded_classes')}", misses)
    return run_dir, misses


async def case_3():
    misses = []
    ring = {(2, C): [[probe.message("this is not a ring turn")]]}
    _, error, run_dir, summary = await run(probe.Scenario(scores=RING), ring)
    check(summary["status"] == "complete" and notes(summary).get("degraded") == [C]
          and notes(summary).get("degraded_classes") == {C: "ring_turn_invalid"},
          f"{summary['status']} {error} degraded {notes(summary).get('degraded')} classes "
          f"{notes(summary).get('degraded_classes')}", misses)
    return run_dir, misses


async def case_4():
    misses = []
    events, error, run_dir, summary = await run(probe.Scenario(
        figure={B: "invalid", D: "invalid"}, delay={A: 0.4, C: 0.4}))
    f = expect_failure(summary, misses, "choir", "hard_fail", "figure")
    outcomes = of(events, "independent_baseline")[0].payload["figures"]
    cancelled = sorted(fid for fid, o in outcomes.items() if o == "cancelled_by_hard_fail")
    check(f.get("figures") == {B: "contribution_invalid", D: "contribution_invalid"}
          and cancelled and not set(cancelled) & set(f.get("figures") or {}),
          f"figures {f.get('figures')} cancelled {cancelled}", misses)
    return run_dir, misses


async def case_5():
    misses = []
    ring = {(2, C): [[probe.message("not a ring turn")]], (2, D): [[probe.message("nor this")]]}
    _, error, run_dir, summary = await run(probe.Scenario(scores=RING), ring)
    f = expect_failure(summary, misses, "choir", "hard_fail", "figure")
    check(f.get("figures") == {C: "ring_turn_invalid", D: "ring_turn_invalid"},
          f"figures {f.get('figures')}", misses)
    return run_dir, misses


# ---------------------------------------------------------------- 6–9: the Host, the Researcher

async def case_6():
    misses = []
    _, _, run_dir, summary = await run(probe.Scenario(), override={"host_triage": "not a triage"})
    expect_failure(summary, misses, "host_triage", "invalid", "host")
    return run_dir, misses


async def case_7():
    misses = []
    events, _, run_dir, summary = await run(probe.Scenario(
        errors={("host_triage", 1): [probe.err_5xx("0"), probe.err_5xx("0")]}))
    expect_failure(summary, misses, "host_triage", "transient_exhausted", "host")
    retries = of(events, "round_trip_retry", "host")
    check(len(retries) == 1, f"{len(retries)} round_trip_retry", misses)
    return run_dir, misses


async def case_8():
    misses = []
    _, _, run_dir, summary = await run(probe.Scenario(),
                                       override={"host_classification": "not a score"})
    expect_failure(summary, misses, "host_score", "invalid", "host")
    events, _, run_dir2, summary2 = await run(probe.Scenario(
        errors={("host_classification", 1): [probe.err_5xx("0"), probe.err_5xx("0")]}))
    f = expect_failure(summary2, misses, "host_score", "transient_exhausted", "host")
    check(of(events, "host_triage") and len(of(events, "round_trip_retry", "host")) == 1,
          f"transient: triage ran first, one retry · {f}", misses)
    return run_dir2, misses


async def case_9():
    misses = []
    _, _, run_dir, summary = await run(probe.Scenario(research=True, researcher="invalid"))
    f = expect_failure(summary, misses, "researcher", "researcher_failed", "researcher")
    check(notes(summary).get("host_outcome") == "researcher_failed" and "unparseable"
          in (f.get("error") or ""), f"host_outcome {notes(summary).get('host_outcome')} "
                                     f"error {f.get('error')}", misses)
    return run_dir, misses


# ---------------------------------------------------------------- 10–13: the Editor, the rest

async def case_10():
    misses = []
    _, _, run_dir, summary = await run(probe.Scenario(),
                                       override={"editor_output": "not an editor output"})
    expect_failure(summary, misses, "editor", "invalid", "editor")
    return run_dir, misses


async def case_11():
    misses = []
    events, _, run_dir, summary = await run(probe.Scenario(
        errors={("editor", 1): [probe.err_5xx("0"), probe.err_5xx("0")]}))
    expect_failure(summary, misses, "editor", "transient_exhausted", "editor")
    out = run_dir / "editor_output.json"
    no_synthesis = (not of(events, "editor_synthesis")
                    and (not out.exists() or not json.loads(out.read_text()).get("parsed")))
    check(len(of(events, "round_trip_retry", "editor")) == 1 and no_synthesis,
          f"retries {len(of(events, 'round_trip_retry', 'editor'))} synthesis "
          f"{len(of(events, 'editor_synthesis'))}", misses)
    return run_dir, misses


async def case_12():
    misses = []
    subject = next(f.figure_id for f in load_roster() if f.corpus == "built")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "horizons"
        shutil.copytree(horizon.HORIZONS_DIR, root)
        horizon.compiled_path(root, subject).unlink()
        deliberation.horizon_preflight = lambda: probe._real_horizon_preflight(root)
        try:
            _, _, run_dir, summary = await run(probe.Scenario())
        finally:
            deliberation.horizon_preflight = lambda: None  # as install_fakes leaves it
    f = expect_failure(summary, misses, "preflight", "horizon_preflight", "system")
    check(subject in (f.get("error") or ""), f"error {f.get('error')}", misses)
    return run_dir, misses


async def case_13():
    misses = []
    seen = {"n": 0}

    def stop(event):  # leave once the lanes are mid-call
        seen["n"] += event.type == "round_trip" and event.figure is not None
        return seen["n"] >= 2

    _, _, run_dir, summary = await run(probe.Scenario(delay={f: 0.3 for f in CAST}),
                                       on_event=stop)
    await asyncio.sleep(0.15)
    for t in asyncio.all_tasks():  # keep later cases clean
        if t.get_name().startswith("lane:"):
            t.cancel()
    await asyncio.sleep(0.05)
    check(summary["status"] == "aborted" and "failure" not in notes(summary),
          f"status {summary['status']} annotations {sorted(notes(summary))}", misses)
    return run_dir, misses


# ---------------------------------------------------------------- 14–16: config, guard, SKIP

async def case_14():
    misses = []
    snap = config.config_snapshot()
    research, intervention = snap.get("research", {}), snap.get("intervention", {})
    check(sorted(research) == sorted(RESEARCH_CONSTANTS)
          and sorted(intervention) == sorted(INTERVENTION_CONSTANTS),
          f"research {sorted(research)} intervention {sorted(intervention)}", misses)
    check(all(research.get(n) == (list(getattr(config, n)) if isinstance(getattr(config, n), tuple)
                                  else getattr(config, n)) for n in RESEARCH_CONSTANTS)
          and isinstance(research.get("RESEARCH_CHALLENGE_MARKERS"), list),
          "a research value differs from its constant (or a tuple is not a list)", misses)
    check(json.loads(json.dumps(snap)) == snap, "the snapshot is not plain JSON", misses)
    saved = config.RESEARCH_MAX_QUERIES
    config.RESEARCH_MAX_QUERIES = saved + 97
    try:
        patched = config.config_snapshot()["research"]["RESEARCH_MAX_QUERIES"]
    finally:
        config.RESEARCH_MAX_QUERIES = saved
    check(patched == saved + 97, f"patched RESEARCH_MAX_QUERIES shows {patched}", misses)
    return f"{len(research)} research · {len(intervention)} intervention", misses


async def case_15():
    misses = []
    clean = finally_guard.violations()
    check(clean == [], f"the tree: {clean}", misses)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "core" / "runner.py"
        copy.parent.mkdir()
        src = (ROOT / "core" / "runner.py").read_text(encoding="utf-8")
        anchor = "        pause.close_run(trace.run_id)  # nothing outlives the run\n"
        check(src.count(anchor) == 1, "the run_work finally anchor is not in core/runner.py",
              misses)
        copy.write_text(src.replace(anchor, "        await asyncio.sleep(0)\n" + anchor),
                        encoding="utf-8")
        found = finally_guard.violations(Path(tmp))
    check(len(found) == 1 and found[0][0] == "core/runner.py" and found[0][2] == "Await",
          f"the mutated copy: {found}", misses)
    return f"tree clean · copy flagged {found[:1]}", misses


async def case_16():
    import scripts.intervention_probe as ip
    misses = []
    saved = ip.OLD_RUN
    with tempfile.TemporaryDirectory() as tmp:
        ip.OLD_RUN = Path(tmp) / "an-absent-run"
        ip.OLD_RUN.mkdir()
        try:
            where, got = await ip.case_10()
        finally:
            ip.OLD_RUN = saved
    word = ip.verdict(where, got)
    counts = ip.tally([(10, "0239 compiles", where, got)])
    check(word == "SKIP" and counts == {"passed": 0, "failed": 0, "skipped": 1}
          and "not in traces/" in getattr(where, "reason", ""),
          f"verdict {word} counts {counts} reason {getattr(where, 'reason', None)}", misses)
    return f"{word}: {getattr(where, 'reason', '-')}", misses


CASES = [("1  clean hub: complete, no failure", case_1),
         ("2  degraded hub: degraded_classes", case_2),
         ("3  degraded ring: ring_turn_invalid", case_3),
         ("4  hub hard fail: figures, no cancelled lane", case_4),
         ("5  ring hard fail, round 2", case_5),
         ("6  Host triage invalid", case_6),
         ("7  Host triage transient exhausted", case_7),
         ("8  Host score invalid; transient exhausted", case_8),
         ("9  Researcher failed", case_9),
         ("10 Editor invalid", case_10),
         ("11 Editor transient exhausted", case_11),
         ("12 preflight refusal", case_12),
         ("13 abort mid-lane: no failure", case_13),
         ("14 config_snapshot: research, intervention", case_14),
         ("15 the finally guard", case_15),
         ("16 the SKIP sentinel", case_16)]


async def offline() -> int:
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # never the real terms
    terms.write_text(f"# probe only\n{probe.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    restore = probe.install_fakes()
    saved_client = llm._client
    llm._client = SimpleNamespace(responses=SimpleNamespace(
        with_raw_response=SimpleNamespace(create=CLIENT.create)))
    rows = []
    try:
        for label, case in CASES:
            try:
                where, misses = await case()
            except Exception as error:  # a case that crashes is a failing case
                where, misses = None, [f"case raised {error!r}"]
            rows.append((label, where, misses))
    finally:
        llm._client = saved_client
        restore()
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    for label, where, misses in rows:
        shown = f"traces/{where.name}" if hasattr(where, "name") else (where or "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<46} {shown}")
        for miss in misses:
            print(f"      {miss}")
    failed = sum(bool(m) for *_, m in rows)
    print(f"\n{len(rows)} cases · {len(rows) - failed} passed · {failed} failed · 0 skipped · "
          f"{'all checks passed' if not failed else 'checks FAILED'} · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(asyncio.run(offline()))
