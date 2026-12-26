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
    7  Host triage call, four transient errors: host_triage, transient_exhausted, three retries
    8  Host score invalid, then Host score transient-exhausted: stage host_score both times
    9  Researcher failed: stage researcher; host_outcome still researcher_failed
    10 Editor invalid (unparseable): stage editor, class invalid
    11 Editor transient exhausted: stage editor, class transient_exhausted, three retries, no
       synthesis
    12 preflight refusal (the real guard, a temporary horizons copy, a file missing): preflight
    13 abort mid-lane: aborted, no failure annotation
    14 config_snapshot(): research and intervention, every constant; a patched one shows
    15 the finally guard passes on the tree, fails on a copy of core/runner.py awaiting in finally
    16 the SKIP sentinel: intervention_probe case 10 on an empty OLD_RUN is SKIP, not pass or fail

8b: the failure matrix as a table (ROWS), one line per row, `PASS/FAIL  #<row> <label>`. Each row
builds a run on the same fakes, injects one fault, and asserts the whole tuple: status; the
failure annotation (stage, role, figure, class, and figures, source, spent_usd, cap_usd,
overshoot_usd where they apply); degraded and degraded_classes; round_trip_retry events; whether
the Editor ran; the detective_skipped reason; whether baseline.json and ring.json exist; in ring
rows the failed figure's votes; in the D3 rows oracle_unresolved. A request sent while the run's
spend is at or over its cap fails any row. Rows: #1 one transient per role, recovered; #2 a 400
on one figure; #3 each figure failure class; #4 two fail; #11 a bug in a lane; #12 impossible
usage; #13/14 the Oracle fails; #15/16 the Host; #17 the Researcher; #19/20 the intervention;
#22 the Editor; #24 abort mid-ring; #25 the run cap at each stage; #26 the account's quota and the
project's spend limit, in both topologies; S14 what the redactor masks and what it leaves; the
--run-cap and --role-timeout flags; our own crash after the lanes (until P11-A the unknown path).
P11-A: O38, our own crash names itself (internal_error, stage from the traceback, where): a KeyError
in host.cast.roster_input, a TypeError in a core/ helper while the Host scores, one where no frame
maps; N8 (2), a key fragment in a provider's 401 reaches no file of the run. P11-A_07 (R10): a
replay of a full run is class replay_refused at stage preflight, its stance reason replay_refused.

10d: waiting out a busy server (K9, amended), and where probes write
    17 503 three times, then an answer: complete; retries 1, 2 and 3 of 3, after 5, 15 and 40 s; four
       times: transient_exhausted, attempts 4. For a figure, the Host, the Oracle and the Editor
    18 timeouts: one retry; a timeout and then 503s, or the other way round: never a fifth request
    19 the run reaches its cap while a figure waits to retry: the budget stops it, nothing is sent
    20 Retry-After 1, 30 and 600 against the first step: 5, 30 and 60 s; unreadable ones: the step
    21 an offline probe that passes leaves traces/ as it was; a failing one keeps its folder and
       prints it; every probe that makes runs goes through scripts.offline_traces

P10-J: one model call read as it is written, through the real SDK over a local transport
    22 without on_text: the request, the result and the events are as ever, and nothing is streamed;
       with it: the same request and `stream`, and the same result, events and raw/ body
    23 the final response is the result, not the text gathered on the way; a difference is an event
    24 the role's time limit covers the whole reply, though every gap is short: a timeout, one retry
    25 a dropped connection, no final response, an error event of either shape, an event that cannot be
       read: one retry, the next attempt number; twice: failed. An HTTP error first: as ever
    26 response.failed and response.incomplete: as the same body unstreamed; with no usage, failed,
       final, and no cost
    27 on_text raises: one event, not called again, not on the retry either, and the call goes on
"""

import argparse
import asyncio
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from typing import Any

import openai

import choir.deliberation as deliberation
import choir.figure_turn as figure_turn
import core.config as config
from choir.findings import ACCOUNT_LIMIT, findings
from choir.scorecard import build_scorecard
from core.failure import _call_class
import core.llm as llm
from core.redact import redact_secrets
from core.trace import RunTrace
from epistemic import horizon
import host.cast as host_cast
import host.run as host_run_mod
from host.cast import load_roster
from research.search import ReplaySearch
from retrieval import hybrid
import scripts.choir_probe as probe
import scripts.ring_run_probe as rrp
from scripts import fake_stream as fs, finally_guard, offline_traces
from scripts.offline_traces import run_folder
from scripts.run_deliberation import fault_configure, parse_role_timeouts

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
    ring_run_probe's ring client, which hands what it does not script to choir_probe's fakes.
    8b, for the matrix: an Oracle request naming a concept in oracle_fail gets a 400; every
    request is logged (format, timeout); and a request sent while the watched run's spend is at
    or over its cap is recorded in over_cap (the cap is checked before spending, never after)."""

    def __init__(self):
        self.override: dict[str, str] = {}
        self.oracle_fail: set[str] = set()
        self.sent: list[tuple[str, Any]] = []
        self.watched = None  # the run's RunTrace, from the matrix's configure hook
        self.over_cap: list[tuple[str, float, float]] = []
        self.fmt_errors: dict[str, list] = {}  # format → one exception (or None) per request
        self.concept_errors: dict[str, list] = {}  # concept → errors, for that Oracle request alone
        self.split = None  # the split Editor's halves' fake (editor_split_probe's), when a row sets it

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        trace = self.watched
        if trace is not None and trace.spent_usd >= trace.run_cap_usd:
            self.over_cap.append((fmt, trace.spent_usd, trace.run_cap_usd))
        self.sent.append((fmt, request.get("timeout")))
        planned = self.fmt_errors.get(fmt)
        if planned:  # ring_run_probe answers the Oracle itself: its errors are injected here
            error = planned.pop(0)
            if error is not None:
                raise error
        if fmt == "oracle_answer":
            for concept, errors in self.concept_errors.items():
                if concept in request["input"][0]["content"] and errors:
                    raise errors.pop(0)
        if fmt == "oracle_answer" and any(c in request["input"][0]["content"]
                                          for c in self.oracle_fail):
            raise err_400()
        if fmt in self.override:
            return probe.FakeRaw({"output": [probe.message(self.override[fmt])]}, request)
        if self.split is not None and fmt in ("editor_ring_audit", "editor_ring_synthesis"):
            return await self.split.create(**request)
        return await rrp.SCRIPT.create(**request)


CLIENT = Client()


async def run(scenario, ring=None, override=None, on_event=None, round1=None, ring_errors=None,
              configure=None):
    CLIENT.override = dict(override or {})
    rrp.SCRIPT.reset(ring, round1, errors=ring_errors)
    try:
        events, error, run_dir, summary = await probe.run_case(scenario, on_event=on_event,
                                                               configure=configure)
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
    check(summary["status"] == "failed" and summary["schema_version"] == "17",
          f"status {summary['status']} schema {summary['schema_version']}", misses)
    check(f.get("stage") == stage and f.get("class") == cls
          and (role is None or f.get("role") == role) and f.get("error"),
          f"failure {f}", misses)
    return f


# ---------------------------------------------------------------- 1–5: the Choir

async def case_1():
    misses = []
    _, error, run_dir, summary = await run(probe.Scenario())
    check(summary["status"] == "complete" and summary["schema_version"] == "17"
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
        errors={("host_triage", 1): five(4)}))
    expect_failure(summary, misses, "host_triage", "transient_exhausted", "host")
    retries = of(events, "round_trip_retry", "host")
    check(len(retries) == 3, f"{len(retries)} round_trip_retry", misses)
    return run_dir, misses


async def case_8():
    misses = []
    _, _, run_dir, summary = await run(probe.Scenario(),
                                       override={"host_classification": "not a score"})
    expect_failure(summary, misses, "host_score", "invalid", "host")
    events, _, run_dir2, summary2 = await run(probe.Scenario(
        errors={("host_classification", 1): five(4)}))
    f = expect_failure(summary2, misses, "host_score", "transient_exhausted", "host")
    check(of(events, "host_triage") and len(of(events, "round_trip_retry", "host")) == 3,
          f"transient: triage ran first, three retries · {f}", misses)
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
        errors={("editor", 1): five(4)}))
    expect_failure(summary, misses, "editor", "transient_exhausted", "editor")
    out = run_dir / "editor_output.json"
    no_synthesis = (not of(events, "editor_synthesis")
                    and (not out.exists() or not json.loads(out.read_text()).get("parsed")))
    check(len(of(events, "round_trip_retry", "editor")) == 3 and no_synthesis,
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


# ---------------------------------------------------------------- 10d: retries, and traces/


def timeout():
    return openai.APITimeoutError(request=probe.REQUEST)


def tried(events, role, figure=None):
    """(retries as (attempt, of, wait_s), attempts of the last round_trip_failed or None)."""
    mine = [e for e in events if e.role == role and e.figure == figure]
    failed = of(mine, "round_trip_failed")
    return ([(e.payload["attempt"], e.payload["of"], e.payload["wait_s"])
             for e in of(mine, "round_trip_retry")],
            failed[-1].payload["attempts"] if failed else None)


BUSY = [(1, 3, 5), (2, 3, 15), (3, 3, 40)]


async def case_17():
    misses = []
    for n in (3, 4):
        for label, role, figure, key in (("figure", "figure", B, (B, 1)),
                                         ("Host", "host", None, ("host_triage", 1)),
                                         ("Oracle", "oracle", B, None),
                                         ("Editor", "editor", None, ("editor", 1))):
            CLIENT.concept_errors = {CONCEPT: five(n)} if key is None else {}
            round1 = {B: rrp.contribution_with(B, CONCEPT)} if key is None else None
            events, error, run_dir, summary = await run(
                probe.Scenario(errors={key: five(n)} if key else None), round1=round1)
            CLIENT.concept_errors = {}
            got = tried(events, role, figure)
            check(got == (BUSY, None if n == 3 else 4), f"{label}, {n} times: {got}", misses)
            if n == 3 or label == "Oracle":  # the Oracle's failure is never the run's (N4)
                check(summary["status"] == "complete" and "degraded" not in notes(summary),
                      f"{label}, {n} times: {summary['status']} {error}", misses)
                check(len(of(events, "oracle_failed")) == (n == 4), f"{label}, {n}: oracle", misses)
            elif label == "figure":
                check(notes(summary).get("degraded_classes") == {B: "transient_exhausted"},
                      f"figure: {notes(summary).get('degraded_classes')}", misses)
            else:
                check(failure(summary).get("class") == "transient_exhausted",
                      f"{label}: {failure(summary)}", misses)
            if key:
                sent = probe.SCENARIO.attempts[key]
                check(sent == 4, f"{label}, {n} times: {sent} requests", misses)
    return run_dir, misses


async def case_18():
    misses = []
    for label, errors, want, sent in (
            ("two timeouts", [timeout(), timeout()], ([(1, 1, 2)], 2), 2),
            ("a timeout, then an answer", [timeout()], ([(1, 1, 2)], None), 2),
            ("a timeout, then 503s", [timeout(), *five(5)], ([(1, 1, 2), (2, 3, 5), (3, 3, 15)], 4), 4),
            ("a 503, then timeouts", [*five(1), timeout(), timeout()], ([(1, 3, 5), (2, 2, 2)], 3), 3),
            ("503s, then a timeout", [*five(3), timeout()], (BUSY, 4), 4),
            ("a 503, then a 400", [*five(1), err_400()], ([(1, 3, 5)], 2), 2),
            ("a 400", [err_400()], ([], 1), 1), ("a 401", [err_401()], ([], 1), 1)):
        events, _, run_dir, _ = await run(probe.Scenario(errors={(B, 1): errors}))
        got, made = tried(events, "figure", B), probe.SCENARIO.attempts[(B, 1)]
        check((got, made) == (want, sent), f"{label}: {got}, {made} requests", misses)
    return run_dir, misses


async def case_19():
    misses, held = [], {}

    def configure(trace):
        held["trace"] = trace

    async def spend_meanwhile(_seconds):  # another lane's calls, while this one waits
        trace = held["trace"]
        trace.add_spend(trace.run_cap_usd - trace.spent_usd)
    with Patched((llm, "pause_for", spend_meanwhile)):
        events, _, run_dir, summary = await run(probe.Scenario(
            errors={(B, 1): five(4)}, delay={A: 0.4, C: 0.4, D: 0.4}), configure=configure)
    f = failure(summary)
    check((summary["status"], f.get("class"), f.get("source"), f.get("figure"))
          == ("failed", "budget_exhausted", "run_cap", B), f"{summary['status']} {f}", misses)
    check(probe.SCENARIO.attempts[(B, 1)] == 1 and tried(events, "figure", B) == (BUSY[:1], None),
          f"{probe.SCENARIO.attempts[(B, 1)]} requests, {tried(events, 'figure', B)}", misses)
    return run_dir, misses


async def case_20():
    misses = []
    for header, want in (("1", (5, "config")), ("30", (30, "retry_after")),
                         ("600", (60, "retry_after")), (None, (5, "config")),
                         ("-3", (5, "config")), ("nan", (5, "config")),
                         ("Wed, 21 Oct 2026 07:28:00 GMT", (5, "config"))):
        events, _, run_dir, _ = await run(probe.Scenario(errors={(B, 1): [probe.err_5xx(header)]}))
        got = [(e.payload["wait_s"], e.payload["wait_source"])
               for e in of(events, "round_trip_retry")]
        check(got == [want], f"Retry-After {header}: {got}", misses)
    snap = json.loads((run_dir / "summary.json").read_text())["config"]["calls"]
    check((snap["retry_wait_s"], snap["busy_retry_waits_s"], snap["max_retry_wait_s"])
          == (2, [5, 15, 40], 60), f"the snapshot's waits {snap}", misses)
    return run_dir, misses


# How a script makes a run: through the runner, or through another probe that does.
MAKES_RUNS = re.compile(r"^\s*(?:from|import) .*(?:core\.runner|choir_probe|ring_run_probe)\b",
                        re.MULTILINE)


async def case_21():
    misses = []
    for path in sorted((ROOT / "scripts").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        starts = source.split('if __name__ == "__main__":')[-1]
        is_offline = '"--offline"' in source or (
            '"--selftest"' in source and path.name in ("class_coverage_probe.py",
                                                       "retrieval_probe.py"))
        if is_offline and MAKES_RUNS.search(source) and path.name != "view_probe.py":
            check("offline_traces.offline(" in source and "asyncio.run(offline())" not in starts,
                  f"{path.name} does not go through offline_traces", misses)
    folder = ROOT / "traces"
    listed = lambda: sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
    before = listed()
    done = await asyncio.to_thread(subprocess.run, [
        sys.executable, "-m", "scripts.oracle_probe", "--offline"], cwd=ROOT, capture_output=True,
        text=True, timeout=300)
    check(done.returncode == 0 and "run_complete" in done.stdout, f"oracle_probe: {done.returncode} "
          f"{done.stderr[-200:]}", misses)
    check(listed() == before, f"traces/ gained {sorted(set(listed()) - set(before))}", misses)
    check("kept in" not in done.stdout, "a probe that passed kept its folder", misses)

    def a_run(code):
        def main():
            made = RunTrace()
            made.finish("complete")
            seen.append(made.dir)
            return code
        return main
    for code, keep, kept in ((0, False, False), (1, False, True), (0, True, True)):
        seen, said = [], io.StringIO()
        with contextlib.redirect_stdout(said):
            got = offline_traces.offline(a_run(code), keep=keep)
        there = (seen[0] / "summary.json").is_file()
        check((got, there, str(seen[0].parent) in said.getvalue()) == (code, kept, kept)
              and folder not in seen[0].parents, f"code {code}, keep {keep}: kept {there}", misses)
        shutil.rmtree(seen[0].parent.parent, ignore_errors=True)
    return f"{len(before)} entries in traces/, unchanged", misses


# ---------------------------------------------------------------- 8b: the matrix, table-driven
#
# Each row builds a run on the fakes above, injects one fault, and asserts the whole tuple:
# status; the failure annotation (stage, role, figure, class, and figures / source / spent_usd /
# cap_usd / overshoot_usd where they apply); degraded and degraded_classes; round_trip_retry
# events; whether the Editor ran (an editor_input event); the detective_skipped reason; whether
# baseline.json and ring.json exist; in ring rows, the failed figure's votes; in D3 rows,
# oracle_unresolved. A request sent at or over the run's cap fails any row.

SKIP_HARD = "the Choir hard-failed"
SKIP_EDITOR = "the Editor's output is invalid"
SKIP_BUDGET = "budget_exhausted"


def err_400():
    return openai.BadRequestError("probe 400", response=probe.httpx2.Response(
        400, request=probe.REQUEST), body=None)


def err_401():
    return openai.AuthenticationError("probe 401", response=probe.httpx2.Response(
        401, request=probe.REQUEST), body=None)


def five(n=1):
    return [probe.err_5xx("0") for _ in range(n)]


def fmt_of(request):
    return request["text"]["format"]["name"]


def author_of(request):
    """The figure a contribution or ring turn request is for, else None."""
    if fmt_of(request) not in ("contribution", "ring_turn"):
        return None
    return next(f for f, n in probe.NAMES.items() if f"You are {n}. You answer"
                in request["instructions"])


def trip_of(request):
    return rrp.trips_so_far(request["input"]) + 1


def usage_of(input_tokens=0, output_tokens=0, cached=0):
    return SimpleNamespace(
        input_tokens=input_tokens,
        input_tokens_details=SimpleNamespace(cached_tokens=cached, cache_write_tokens=0),
        output_tokens=output_tokens,
        output_tokens_details=SimpleNamespace(reasoning_tokens=0))


def tokens_for(usd, role):
    """Input tokens that cost `usd` (or a little more) at `role`'s model's input price."""
    price = config.price_for(config.role_config(role).model).input
    return int(usd / price * 1e6) + 1


class Priced:
    """choir_probe's usage() replaced for one row: rule(request) gives a usage, or None for the
    default. Restored on exit."""

    def __init__(self, rule):
        self.rule = rule

    def __enter__(self):
        self.saved = probe.usage
        probe.usage = lambda request: self.rule(request) or self.saved(request)

    def __exit__(self, *exc):
        probe.usage = self.saved


class Patched:
    """Attributes replaced for one row, restored on exit: [(object, name, value), …]."""

    def __init__(self, *patches):
        self.patches = patches

    def __enter__(self):
        self.saved = [(o, n, getattr(o, n)) for o, n, _ in self.patches]
        for o, n, v in self.patches:
            setattr(o, n, v)

    def __exit__(self, *exc):
        for o, n, v in self.saved:
            setattr(o, n, v)


async def mrun(scenario, *, ring=None, round1=None, ring_errors=None, override=None,
               cap=None, flags=None, oracle_fail=(), on_event=None, fmt_errors=None):
    """One matrix run. cap: this run's cap (as --run-cap would set it, without the annotation);
    flags: run_deliberation's fault_configure, applied as the CLI applies it."""
    CLIENT.over_cap, CLIENT.sent, CLIENT.oracle_fail = [], [], set(oracle_fail)
    CLIENT.fmt_errors = {k: list(v) for k, v in (fmt_errors or {}).items()}

    def configure(trace):
        CLIENT.watched = trace
        if cap is not None:
            trace.run_cap_usd = cap
        if flags is not None:
            flags(trace)
    try:
        return await run(scenario, ring=ring, override=override, on_event=on_event,
                         round1=round1, ring_errors=ring_errors, configure=configure)
    finally:
        CLIENT.watched, CLIENT.oracle_fail, CLIENT.fmt_errors = None, set(), {}


def votes(events):
    """The last stop record's votes (None when no round ran a stop check)."""
    stops = [e.payload["stop"] for e in of(events, "round_complete") if e.payload.get("stop")]
    return stops[-1]["votes"] if stops else None


def expect(got, misses, *, status, failure=None, degraded=None, classes=None, retries=0,
           editor=True, skipped=None, baseline=False, ring=False):
    """The row's tuple. failure: the keys the annotation must hold exactly (None: no failure)."""
    events, _, run_dir, summary = got
    n = notes(summary)
    check(summary["status"] == status, f"status {summary['status']} (want {status})", misses)
    if failure is None:
        check("failure" not in n, f"failure {n.get('failure')}", misses)
    else:
        f = n.get("failure") or {}
        wrong = {k: f.get(k) for k, v in failure.items() if f.get(k) != v}
        check(not wrong and f.get("error"), f"failure {wrong or f} (want {failure})", misses)
    check(n.get("degraded") == degraded, f"degraded {n.get('degraded')} (want {degraded})",
          misses)
    check(n.get("degraded_classes") == classes,
          f"degraded_classes {n.get('degraded_classes')} (want {classes})", misses)
    got_retries = len(of(events, "round_trip_retry"))
    check(got_retries == retries, f"{got_retries} round_trip_retry (want {retries})", misses)
    ran = bool(of(events, "editor_input"))
    check(ran == editor, f"Editor ran {ran} (want {editor})", misses)
    reasons = [e.payload["reason"] for e in of(events, "detective_skipped")]
    check(reasons == ([] if skipped is None else [skipped]),
          f"detective_skipped {reasons} (want {skipped})", misses)
    for name, want in (("baseline.json", baseline), ("ring.json", ring)):
        check((run_dir / name).exists() == want, f"{name} exists {not want}", misses)
    check(not CLIENT.over_cap, f"requests sent at or over the cap: {CLIENT.over_cap}", misses)
    return n.get("failure") or {}


def budget_tuple(f, misses):
    """#25/#26: spent, cap and overshoot recorded, overshoot = spent − cap, never negative."""
    s, c, o = f.get("spent_usd"), f.get("cap_usd"), f.get("overshoot_usd")
    check(None not in (s, c, o) and o >= 0 and abs(o - max(0.0, s - c)) < 1e-6,
          f"spent {s} cap {c} overshoot {o}", misses)


def no_figure_failed(events, misses):
    failed = [e.figure for e in of(events, "figure_failed")]
    check(not failed, f"figures counted failed: {failed}", misses)


# #1: one transient error, recovered, per role → complete, one retry

def row_1(scenario, ring=False, ring_errors=None, fmt_errors=None):
    async def go():
        misses = []
        got = await mrun(scenario, ring_errors=ring_errors, fmt_errors=fmt_errors)
        expect(got, misses, status="complete", retries=1, baseline=True, ring=ring)
        return got[2], misses
    return go


# #2: a 400 on one figure (hub) → degraded, non_transient

async def row_2():
    misses = []
    got = await mrun(probe.Scenario(errors={(B, 1): [err_400()]}))
    expect(got, misses, status="complete", degraded=[B], classes={B: "non_transient"},
           baseline=True)
    return got[2], misses


# #3: one figure fails, each class → degraded, exact class, the Editor ran with the gap named

def loop_turn():
    """A turn that only ever searches: it never answers within the round-trip cap."""
    return [[probe.call("search_my_corpus", i, query=f"mind and duty plamarker {i}")]
            for i in range(1, figure_turn.MAX_ROUND_TRIPS + 3)]


def search_raising(error):
    real = hybrid.search

    def search(figure, model, query, depth=None):
        if figure["figure_id"] == B:
            raise error
        return real(figure, model, query, depth)
    return search


def row_3(cls, scenario, *, ring=False, round1=None, ring_errors=None, patches=(),
          retries=0, unbuilt=()):
    async def go():
        misses = []
        probe.STATE["unbuilt"] = set(unbuilt)
        try:
            with Patched(*patches):
                got = await mrun(scenario, round1=round1, ring_errors=ring_errors,
                                 ring=rrp_ring_r3() if ring == "R3" else None)
        finally:
            probe.STATE["unbuilt"] = set()
        events = got[0]
        expect(got, misses, status="complete", degraded=[B], classes={B: cls}, retries=retries,
               baseline=True, ring=bool(ring))
        synth = of(events, "editor_synthesis")
        check(synth and synth[0].payload.get("missing_perspective"),
              "the Editor's synthesis names no missing perspective", misses)
        if ring:
            v = votes(events)
            check(v is not None and v.get(B) == "failed", f"votes {v}", misses)
        return got[2], misses
    return go


def rrp_ring_r3(extra=None):
    """Round 2 with one new argument, so round 3 happens; `extra` adds (round, fid) scripts."""
    return {(2, A): [[probe.message(rrp.turn(A, 2, ("new_argument",)))]], **(extra or {})}


# #4: two fail → hard fail, figures exact, cancelled lanes not in figures

def row_4(scenario, want, *, ring=False, ring_script=None, ring_errors=None):
    async def go():
        misses = []
        got = await mrun(scenario, ring=ring_script, ring_errors=ring_errors)
        events = got[0]
        f = expect(got, misses, status="failed",
                   failure={"stage": "choir", "role": "figure", "figure": None,
                            "class": "hard_fail", "figures": want},
                   retries=sum(3 for c in want.values() if c == "transient_exhausted"),
                   editor=False, skipped=SKIP_HARD, baseline=True, ring=ring)
        cancelled = sorted({e.figure for e in of(events, "figure_cancelled")})
        check(not set(cancelled) & set(f.get("figures") or {}),
              f"cancelled {cancelled} named in figures {f.get('figures')}", misses)
        if ring:  # a hard fail has no stop check: the failed figures cast no votes that round
            last = of(events, "round_complete")[-1].payload if of(events, "round_complete") else {}
            check(last.get("stop") is None and last.get("hard_fail") is True,
                  f"last round_complete: stop {last.get('stop')} hard_fail "
                  f"{last.get('hard_fail')}", misses)
        return got[2], misses
    return go


# #11: a bug in our own code inside a lane → failed, internal_error, the figure named, and where
# it broke (P11-A: from the lane's own error, the FigureInternalError's __cause__)

def reconcile_raising(when):
    real = figure_turn.reconcile

    def reconcile(turn, question, requests, opened, *args, **kwargs):
        if when(turn, opened):
            raise RuntimeError("probe: a bug in reconciliation")
        return real(turn, question, requests, opened, *args, **kwargs)
    return reconcile


def row_11(ring=False):
    async def go():
        misses = []
        if ring:
            when = lambda turn, opened: "Plato holds in round 2" in turn.position
            scenario = probe.Scenario(scores=RING)
        else:
            when = lambda turn, opened: any(p.startswith("pla-") for p, _ in opened)
            scenario = probe.Scenario(delay={A: 0.4, C: 0.4, D: 0.4})
        with Patched((figure_turn, "reconcile", reconcile_raising(when))):
            got = await mrun(scenario)
        events = got[0]
        f = expect(got, misses, status="failed",
                   failure={"stage": "choir", "role": "figure", "figure": B,
                            "class": "internal_error", "figures": None},
                   editor=False, skipped="the run failed before a valid Editor output "
                                         "(FigureInternalError)", baseline=ring)
        where_is(f, "scripts/failure_probe.py", "reconcile", misses)  # P11-A: what raised, in the lane
        no_figure_failed(events, misses)
        check(len(of(events, "internal_error")) == 1, "no internal_error event", misses)
        if not ring:
            cancelled = sorted(e.figure for e in of(events, "figure_cancelled"))
            check(cancelled == sorted([A, C, D]), f"cancelled lanes {cancelled}", misses)
        return got[2], misses
    return go


# #12: impossible usage slices on a figure's round trip → failed, internal_error

async def row_12():
    misses = []
    rule = lambda r: (usage_of(100, 40, cached=500) if author_of(r) == B and trip_of(r) == 2
                      else None)
    with Priced(rule):
        got = await mrun(probe.Scenario(delay={A: 0.4, C: 0.4, D: 0.4}))
    expect(got, misses, status="failed",
           failure={"stage": "choir", "role": "figure", "figure": B, "class": "internal_error"},
           editor=False, skipped="the run failed before a valid Editor output "
                                 "(FigureInternalError)")
    no_figure_failed(got[0], misses)
    return got[2], misses


# #13/14: the Oracle fails → complete, not degraded, the unresolved concept recorded by code

CONCEPT = "telegraph"


def row_13(ring=False):
    async def go():
        misses = []
        if ring:
            script = {(2, B): [[rrp.ask(CONCEPT)], [probe.message(rrp.turn(B, 2))]]}
            got = await mrun(probe.Scenario(scores=RING), ring=script, oracle_fail={CONCEPT})
        else:
            got = await mrun(probe.Scenario(), round1={B: rrp.contribution_with(B, CONCEPT)},
                             oracle_fail={CONCEPT})
        events, _, run_dir, _ = got
        expect(got, misses, status="complete", baseline=True, ring=ring)
        failed = [(e.figure, e.payload["concept"]) for e in of(events, "oracle_failed")]
        check(failed == [(B, CONCEPT)], f"oracle_failed {failed}", misses)
        kind = "ring_turn" if ring else "contribution"
        said = [e.payload.get("oracle_unresolved") for e in of(events, kind) if e.figure == B]
        check(said and said[-1] == [CONCEPT], f"{kind} event oracle_unresolved {said}", misses)
        others = [e.payload.get("oracle_unresolved") for e in of(events, kind) if e.figure != B]
        check(others and all(o == [] for o in others), f"other turns {others}", misses)
        if ring:
            turns = [t for r in json.loads((run_dir / "ring.json").read_text())["rounds"]
                     if r["round"] == 2 for t in r["turns"] if t["figure_id"] == B]
            recorded = turns[0].get("oracle_unresolved") if turns else None
        else:
            figs = json.loads((run_dir / "baseline.json").read_text())["figures"]
            recorded = next(f for f in figs if f["figure_id"] == B).get("oracle_unresolved")
        check(recorded == [CONCEPT], f"{'ring.json' if ring else 'baseline'}: {recorded}", misses)
        report = json.loads((run_dir / "detective.json").read_text())
        entries = [r for r in report["figures"][B] if r["round"] == (2 if ring else None)]
        check(entries and entries[0].get("oracle_unresolved") == [CONCEPT],
              f"detective per-turn {[e.get('oracle_unresolved') for e in entries]}", misses)
        sent = [e.payload["file"] for e in of(events, "editor_input")]
        text = (run_dir / sent[0]).read_text() if sent and (run_dir / sent[0]).exists() else ""
        check(text and "oracle_unresolved" not in text,
              "oracle_unresolved is in the Editor input (or no input found)", misses)
        return run_dir, misses
    return go


# #15/16: the Host

GUARD_TRIAGE = json.dumps({**probe.TRIAGE,
                           "canonical_question": "What is the archetype of governing a mind?"})


def row_15(stage, cls, *, override=None, errors=None, retries=0):
    async def go():
        misses = []
        got = await mrun(probe.Scenario(errors=errors), override=override)
        expect(got, misses, status="failed",
               failure={"stage": stage, "role": "host", "figure": None, "class": cls},
               retries=retries, editor=False,
               skipped=f"the run failed before a valid Editor output ({EXC[stage, cls]})")
        return got[2], misses
    return go


EXC = {("host_triage", "guard_tripped"): "HostGuardTripped",
       ("host_cast", "invalid"): "HostCastInvalid",
       ("host_triage", "non_transient"): "AuthenticationError",
       ("host_cast", "transient_exhausted"): "TransientExhausted"}


# #17: the Researcher

def row_17(kind):
    async def go():
        misses = []
        patches, errors, researcher = [], None, "replay"
        if kind == "invalid":
            researcher = "invalid"
        elif kind == "transient":
            errors = {("researcher", 1): five(4)}
        else:  # identity terms missing: a live-named backend and no terms file
            exa = ReplaySearch(probe.RESEARCH_RUN)
            exa.name = "exa"
            patches = [(host_run_mod, "research_backends",
                        lambda: (exa, probe.replay_backends()[1]))]
        saved = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
        if kind == "identity":
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(Path(tempfile.mkdtemp()) / "absent")
        try:
            with Patched(*patches):
                got = await mrun(probe.Scenario(research=True, researcher=researcher,
                                                errors=errors))
        finally:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved
        f = expect(got, misses, status="failed",
                   failure={"stage": "researcher", "role": "researcher", "figure": None,
                            "class": "researcher_failed"},
                   retries=3 if kind == "transient" else 0, editor=False,
                   skipped="the run failed before a valid Editor output (ResearcherFailed)")
        events = got[0]
        check(of(events, "researcher_failed"), "no researcher_failed event", misses)
        # The reasons, as describe_failure appends them (the exception's repr alone can name the
        # same word); a transient exhaustion has none, and names its cause.
        want = {"invalid": "· reasons ['unparseable']", "transient": "TransientExhausted",
                "identity": "· reasons ['identity_terms_missing']"}[kind]
        check(want in (f.get("error") or ""), f"error {f.get('error')!r} lacks {want!r}", misses)
        return got[2], misses
    return go


# #19/20: the intervention → a "no"; or the substrate unchanged. Never degraded.

INTERVENE = {1: {"reason": "probe: a present-day gap", "intervene": True,
                 "gap": "Whether evening screen light delays sleep."}}


def row_19(kind):
    async def go():
        misses = []
        if kind == "check":
            scenario = probe.Scenario(scores=RING, errors={("host_intervention", 1): five(4)})
        else:
            scenario = probe.Scenario(scores=RING, intervention=INTERVENE,
                                      intervention_researcher="invalid")
        got = await mrun(scenario)
        events = got[0]
        expect(got, misses, status="complete", retries=3 if kind == "check" else 0,
               baseline=True, ring=True)
        checks = [e.payload["status"] for e in of(events, "intervention_check")]
        if kind == "check":
            check(checks[:1] == ["failed"] and not of(events, "intervention_started"),
                  f"checks {checks} started {len(of(events, 'intervention_started'))}", misses)
        else:
            check(of(events, "intervention_failed") and not of(events, "substrate_changed")
                  and checks == ["ok"],
                  f"failed {len(of(events, 'intervention_failed'))} substrate_changed "
                  f"{len(of(events, 'substrate_changed'))} checks {checks}", misses)
        return got[2], misses
    return go


# #22: the Editor

def row_22(ring):
    async def go():
        misses = []
        errors = {("editor", 1): five(4) if ring else [err_400()]}
        got = await mrun(probe.Scenario(scores=RING if ring else (1, 0, 1, 0, 1), errors=errors))
        expect(got, misses, status="failed",
               failure={"stage": "editor", "role": "editor", "figure": None,
                        "class": "transient_exhausted" if ring else "non_transient"},
               retries=3 if ring else 0, skipped=SKIP_EDITOR, baseline=True, ring=ring)
        return got[2], misses
    return go


# #24: abort mid-ring → aborted, no failure

async def row_24():
    misses = []
    script = {(2, C): [[probe.call("search_my_corpus", 1, query="mind and judgement")],
                       [probe.message(rrp.turn(C, 2))]]}
    rrp.SCRIPT.reset(script, delay={(2, C, 2): 1.0})

    def stop(event):  # as ring_run_probe case 14: C's round 2 search has returned
        return (event.type == "tool_result" and event.figure == C
                and any(e["fid"] == C and e["round"] == 2 for e in rrp.SCRIPT.log))
    CLIENT.over_cap, CLIENT.sent = [], []
    events, _, run_dir, summary = await probe.run_case(probe.Scenario(scores=RING),
                                                       on_event=stop)
    await asyncio.sleep(1.2)
    check(summary["status"] == "aborted" and "failure" not in notes(summary)
          and not (run_dir / "ring.json").exists() and not of(events, "detective_skipped"),
          f"status {summary['status']} annotations {sorted(notes(summary))} ring.json "
          f"{(run_dir / 'ring.json').exists()}", misses)
    return run_dir, misses


# #25: the run cap

def stop_tuple(got, misses, stage, role, figure, cap, *, baseline=False, retries=0,
               skipped=SKIP_BUDGET):
    f = expect(got, misses, status="failed",
               failure={"stage": stage, "role": role, "figure": figure,
                        "class": "budget_exhausted", "source": "run_cap", "cap_usd": cap,
                        "figures": None},
               retries=retries, editor=stage in ("editor",), skipped=skipped,
               baseline=baseline, ring=False)
    budget_tuple(f, misses)
    no_figure_failed(got[0], misses)
    check(len(of(got[0], "budget_exhausted")) >= 1, "no budget_exhausted event", misses)
    return f


async def row_25_round1():
    misses = []
    big = tokens_for(0.6, "figure")
    with Priced(lambda r: usage_of(big, 10) if fmt_of(r) == "contribution" else None):
        got = await mrun(probe.Scenario())
    stopped = of(got[0], "budget_exhausted")
    who = stopped[0].figure if stopped else None  # the lane whose check fired
    stop_tuple(got, misses, "choir", "figure", who, config.CALLS.run_cap_usd)
    check(who in CAST, f"budget stop figure {who}", misses)
    return got[2], misses


class LateFirst:
    """hub_and_spoke's asyncio, except that wait() returns its done set as a list with the lane
    named `late` first: what set iteration may do, made certain. Records each done batch."""

    def __init__(self, late):
        self.late, self.batches = late, []

    def __getattr__(self, name):
        return getattr(asyncio, name)

    async def wait(self, fs, **kwargs):
        done, pending = await asyncio.wait(fs, **kwargs)
        ordered = sorted(done, key=lambda t: t.get_name() != f"lane:{self.late}")
        self.batches.append([t.get_name() for t in ordered])
        return ordered, pending


async def row_25_order():
    """O17's race: two lanes stop the run in one wait. The earlier records budget_exhausted
    first but raises after the later; wait() hands back the later first. The earlier is named,
    and no task's exception is left unretrieved."""
    import gc
    import choir.hub_and_spoke as hs
    from host.records import ChoirInput
    misses = []
    early, late = CAST[0], CAST[1]
    go = asyncio.Event()

    async def fake_turn(lane, *args, **kwargs):
        fid = lane.figure_id
        if fid not in (early, late):
            await asyncio.sleep(30)  # still running when the run stops: cancelled
        if fid == late:
            await asyncio.sleep(0.05)  # records its stop second
        lane.emit("budget_exhausted", "figure", {"role": "figure", "figure": fid,
                                                  "spent_usd": 1.0, "cap_usd": 0.2,
                                                  "source": "run_cap"})
        if fid == early:
            await go.wait()  # raises only once the later lane has recorded and raised
        else:
            go.set()
        raise llm.RunBudgetExhausted(f"run cap at {fid}", source="run_cap", role="figure",
                                     figure=fid, spent_usd=1.0, cap_usd=0.2)

    loop = asyncio.get_running_loop()
    seen, old_handler = [], loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: seen.append(str(context.get("message"))))
    proxy = LateFirst(late)
    saved = (hs.figure_turn, hs.asyncio)
    hs.figure_turn, hs.asyncio = fake_turn, proxy
    trace = RunTrace()
    raised = None
    try:
        await hs.run_lanes(trace, ChoirInput(canonical_question="q", fact_pack=None),
                           list(CAST), "A", model=None)
    except llm.BudgetExhausted as error:
        raised = error
    finally:
        hs.figure_turn, hs.asyncio = saved
        trace.finish("failed")
    gc.collect()
    await asyncio.sleep(0)
    loop.set_exception_handler(old_handler)
    events = [json.loads(line) for line in (trace.dir / "events.jsonl").open()]
    order = [e["figure"] for e in events if e["type"] == "budget_exhausted"]
    check(order == [early, late], f"recorded order {order}", misses)
    check(any(b[:2] == [f"lane:{late}", f"lane:{early}"] for b in proxy.batches),
          f"never both in one wait, later first: {proxy.batches}", misses)
    check(getattr(raised, "figure", None) == early,
          f"raised {getattr(raised, 'figure', None)} (want {early}, recorded first)", misses)
    check(not [m for m in seen if "never retrieved" in m], f"unretrieved: {seen}", misses)
    return trace.dir, misses


async def row_25_ring_r3():
    misses = []
    x = tokens_for(0.1, "figure_ring")
    with Priced(lambda r: usage_of(x, 0) if fmt_of(r) == "ring_turn" else None):
        got = await mrun(probe.Scenario(scores=RING), ring=rrp_ring_r3(), cap=0.47)
    events = got[0]
    stopped = of(events, "budget_exhausted")
    stop_tuple(got, misses, "choir", "figure", stopped[0].figure if stopped else "?", 0.47,
               baseline=True)
    done = [e.payload["round"] for e in of(events, "round_complete")]
    r3 = [e for e in rrp.SCRIPT.log if e["fmt"] == "ring_turn" and e["round"] == 3]
    check(done == [1, 2] and r3 and stopped and stopped[0].figure in CAST,
          f"rounds complete {done}, round 3 requests {len(r3)}", misses)
    return got[2], misses


async def row_25_oracle():
    misses = []
    big = tokens_for(0.6, "figure")
    rule = lambda r: usage_of(big, 0) if author_of(r) == B and trip_of(r) == 2 else None
    with Priced(rule):
        got = await mrun(probe.Scenario(delay={A: 0.5, C: 0.5, D: 0.5}))
    stop_tuple(got, misses, "choir", "oracle", B, config.CALLS.run_cap_usd)
    return got[2], misses


async def row_25_researcher():
    misses = []
    priced = ReplaySearch(probe.RESEARCH_RUN)
    priced.price_per_request_usd = 0.55  # one search crosses the default cap
    with Priced(lambda r: usage_of(0, 0)), \
            Patched((host_run_mod, "research_backends",
                     lambda: (priced, probe.replay_backends()[1]))):
        got = await mrun(probe.Scenario(research=True))
    f = stop_tuple(got, misses, "researcher", "researcher", None, config.CALLS.run_cap_usd)
    check(f.get("spent_usd") == 0.55, f"spent {f.get('spent_usd')} (search spend alone)", misses)
    return got[2], misses


def slow_last(fmt_wanted=None):
    """D answers last (slow lane); its final trip alone crosses the cap: the next check is the
    stage after round 1."""
    big = tokens_for(0.6, "figure")
    return lambda r: usage_of(big, 0) if author_of(r) == D and trip_of(r) == 3 else None


async def row_25_intervention():
    misses = []
    with Priced(slow_last()):
        got = await mrun(probe.Scenario(scores=RING, delay={D: 0.3}))
    stop_tuple(got, misses, "intervention", "host_intervention", None, config.CALLS.run_cap_usd,
               baseline=True)
    return got[2], misses


async def row_25_editor():
    misses = []
    with Priced(slow_last()):
        got = await mrun(probe.Scenario(delay={D: 0.3}))
    stop_tuple(got, misses, "editor", "editor", None, config.CALLS.run_cap_usd, baseline=True)
    return got[2], misses


async def row_25_detective():
    misses = []
    big = tokens_for(0.6, "editor")
    with Priced(lambda r: usage_of(big, 0) if fmt_of(r) == "editor_output" else None):
        got = await mrun(probe.Scenario())
    events, _, run_dir, summary = got
    expect(got, misses, status="complete", baseline=True)
    mp = json.loads((run_dir / "detective.json").read_text())["model_pass"]
    stopped = of(events, "budget_exhausted")
    check(mp.get("status") == "failed" and mp.get("class") == "budget_exhausted",
          f"detective model pass {mp.get('status')} {mp.get('class')}", misses)
    check([e.role for e in stopped] == ["detective"], f"budget_exhausted by "
                                                       f"{[e.role for e in stopped]}", misses)
    spent, cap = stopped[0].payload["spent_usd"] if stopped else None, config.CALLS.run_cap_usd
    check(spent is not None and spent >= cap, f"spent {spent} cap {cap}", misses)
    return run_dir, misses


async def row_25_editor_split():
    """The split Editor (6e) is not wired into runs (K20): it runs in an editor_replay run, on a
    ring deliberation's frozen input. The audit call crosses the cap; the synthesis call's check,
    inside _split_call, stops the run. A replay has no Host, lanes or Detective: no
    detective_skipped, no baseline.json or ring.json of its own."""
    import scripts.editor_replay as editor_replay
    import scripts.editor_split_probe as esp
    from core.runner import relay
    misses = []
    source = (await mrun(probe.Scenario(scores=RING)))[2]
    loaded, _ = esp.quiet(editor_replay.check_split, source, (None, None), (None, None), None)
    if loaded is None:
        return source, ["check_split refused the ring source"]
    big = tokens_for(0.6, "editor")
    esp.FAKE.reset()
    CLIENT.split, CLIENT.over_cap, CLIENT.sent = esp.FAKE, [], []

    def configure(trace):
        CLIENT.watched = trace
    events, error = [], None
    try:
        with Priced(lambda r: usage_of(big, 0) if fmt_of(r) == "editor_ring_audit" else None):
            async for event in relay(lambda trace: editor_replay.replay(trace, loaded),
                                     "failure_probe #25 split", render=lambda e: e,
                                     configure=configure):
                events.append(event)
    except Exception as exc:
        error = repr(exc)
    finally:
        CLIENT.split, CLIENT.watched = None, None
    run_dir = run_folder(events[0].run_id)
    for _ in range(50):
        if (run_dir / "summary.json").exists():
            break
        await asyncio.sleep(0.02)
    summary = json.loads((run_dir / "summary.json").read_text())
    stop_tuple((events, error, run_dir, summary), misses, "editor", "editor", None,
               config.CALLS.run_cap_usd, skipped=None)
    sent = [fmt for fmt, _ in CLIENT.sent]
    check(sent == ["editor_ring_audit"] and of(events, "editor_split")
          and [e.role for e in of(events, "budget_exhausted")] == ["editor"]
          and of(events, "editor_synthesis_bound") and not of(events, "editor_invalid"),
          f"requests {sent}; the stop was not the synthesis call's own check", misses)
    return run_dir, misses


# #26: the account's quota

def row_26(where, code="insufficient_quota"):
    async def go():
        misses = []
        if where == "ring":  # round 2: round 1 is over, and the ring stops the run
            got = await mrun(probe.Scenario(scores=RING), ring_errors={(2, A, 1): [probe.err_quota(code)]})
            stage, role, figure = "choir", "figure", A
        elif where == "figure":
            got = await mrun(probe.Scenario(errors={(B, 1): [probe.err_quota(code)]},
                                            delay={A: 0.4, C: 0.4, D: 0.4}))
            stage, role, figure = "choir", "figure", B
        else:
            got = await mrun(probe.Scenario(errors={("host_triage", 1): [probe.err_quota(code)]}))
            stage, role, figure = "host_triage", "host", None
        f = expect(got, misses, status="failed",
                   failure={"stage": stage, "role": role, "figure": figure,
                            "class": "budget_exhausted", "source": "account_quota",
                            "cap_usd": config.CALLS.run_cap_usd},
                   editor=False, skipped=SKIP_BUDGET, baseline=where == "ring")
        budget_tuple(f, misses)
        no_figure_failed(got[0], misses)
        last = of(got[0], "round_trip_failed")
        check([(e.payload["code"], e.payload["attempts"]) for e in last] == [(code, 1)],
              f"round_trip_failed {[e.payload for e in last]}", misses)
        check("spending limit was reached" in f.get("error", "") and "nothing is wrong with the question"
              in f["error"], f"the error says {f.get('error')!r}", misses)
        why = findings(build_scorecard(got[2]))["top"]["ended"]["why"]
        check(why == ACCOUNT_LIMIT, f"the report says {why!r}", misses)
        return got[2], misses
    return go


# — the flags; the unknown path

async def row_flags():
    misses = []
    big = tokens_for(0.06, "figure")
    flags = fault_configure(run_cap=0.05, role_timeouts={"figure": 7.0})
    with Priced(lambda r: usage_of(big, 0) if fmt_of(r) == "contribution" else None):
        got = await mrun(probe.Scenario(), flags=flags)
    n = notes(got[3])
    f = n.get("failure") or {}
    check(n.get("fault_injection") == {"--run-cap": 0.05, "--role-timeout": {"figure": 7.0}}
          and n.get("run_cap_usd") == 0.05 and n.get("run_cap_source") == "cli",
          f"fault_injection {n.get('fault_injection')} cap {n.get('run_cap_usd')} "
          f"{n.get('run_cap_source')}", misses)
    check(f.get("class") == "budget_exhausted" and f.get("cap_usd") == 0.05,
          f"the cap was not applied: failure {f}", misses)
    timeouts = {t for fmt, t in CLIENT.sent if fmt == "contribution"}
    check(timeouts == {7.0}, f"figure request timeouts {timeouts}", misses)
    check(fault_configure() is None, "fault_configure() with no flags is not None", misses)
    check(parse_role_timeouts(["figure=7"]) == {"figure": 7.0}, "figure is refused", misses)
    try:  # P10-J: no call is made as figure_ring, so a timeout for it would do nothing
        misses.append(f"figure_ring is accepted: {parse_role_timeouts(['figure_ring=7'])}")
    except ValueError as error:
        check("use figure, which covers every round" in str(error), f"figure_ring: {error}", misses)
    clean = await mrun(probe.Scenario(), flags=fault_configure())
    m = notes(clean[3])
    check("fault_injection" not in m and m.get("run_cap_source") == "config"
          and clean[3]["status"] == "complete",
          f"no flags: {clean[3]['status']} {sorted(m)}", misses)
    return got[2], misses


async def row_unknown():
    """Until P11-A (O38) this crash was stage unknown, class other. Now: our own crash, its stage
    read from the traceback (choir/deliberation.py called the broken function), where named; the
    role and figure still from the last round_trip_failed."""
    misses = []

    async def editor_bug(*args, **kwargs):
        raise RuntimeError("probe: a bug after the lanes")
    with Patched((deliberation, "run_editor", editor_bug)):
        got = await mrun(probe.Scenario(), round1={B: rrp.contribution_with(B, CONCEPT)},
                         oracle_fail={CONCEPT})
    f = expect(got, misses, status="failed",
               failure={"stage": "choir", "role": "oracle", "figure": B,
                        "class": "internal_error"},
               editor=False, baseline=True,
               skipped="the run failed before a valid Editor output (RuntimeError)")
    where = f.get("where") or ""
    check(where.startswith("scripts/failure_probe.py:") and where.endswith(" in editor_bug"),
          f"where {where!r}", misses)
    return got[2], misses


# — P11-A (O38): our own crash names itself; (N8 (2)) a key fragment never reaches a trace

def where_is(f, path, function, misses):
    """`where` names path and function, repo-relative: no absolute path, no home directory."""
    where = f.get("where") or ""
    check(where.startswith(f"{path}:") and where.endswith(f" in {function}")
          and not where.startswith("/") and Path.home().name not in where,
          f"where {where!r} (want {path}:… in {function})", misses)


async def row_o38():
    """O38 reproduced: a built figure's Manifest with no translator, read by roster_input when the
    Host's cast call is composed, after scoring. Its role is the stage's: host (P11-A)."""
    misses = []
    four = [f.figure_id for f in probe.MACHINE_FOUR]
    corpora = Path(tempfile.mkdtemp()) / "corpora"
    for fid in four:
        (corpora / fid).mkdir(parents=True)
        shutil.copy(host_cast.CORPORA / fid / "manifest.json", corpora / fid / "manifest.json")
    path = corpora / four[0] / "manifest.json"
    broken = json.loads(path.read_text(encoding="utf-8"))
    del broken["translation_edition"]["translator"]
    path.write_text(json.dumps(broken), encoding="utf-8")
    try:
        with Patched((host_cast.roster_input, "__defaults__", (corpora, None))):
            got = await mrun(probe.Scenario())
    finally:
        shutil.rmtree(corpora.parent, ignore_errors=True)
    f = expect(got, misses, status="failed",
               failure={"stage": "host_cast", "role": "host", "figure": None,
                        "class": "internal_error", "error": "KeyError('translator')"},
               editor=False, skipped="the run failed before a valid Editor output (KeyError)")
    where_is(f, "host/cast.py", "roster_input", misses)
    seen = [e.type for e in got[0] if e.type in ("host_scoring", "host_cast_bound")]
    check(seen == ["host_scoring"], f"scored, then raised before the cast call: {seen}", misses)
    return got[2], misses


async def row_core_helper():
    """A TypeError raised in core/ (core.llm.estimate_cost, on a usage with no input tokens) while
    the Host scores: the core/ frame is passed over, host/score.py names the stage, and the role
    follows it: host (P11-A)."""
    misses = []
    rule = lambda r: usage_of(None, 10) if fmt_of(r) == "host_classification" else None
    with Priced(rule):
        got = await mrun(probe.Scenario())
    f = expect(got, misses, status="failed",
               failure={"stage": "host_score", "role": "host", "figure": None,
                        "class": "internal_error"},
               editor=False, skipped="the run failed before a valid Editor output (TypeError)")
    where_is(f, "core/llm.py", "estimate_cost", misses)
    return got[2], misses


async def row_no_stage():
    """Raised where no frame maps: a body of our own (scripts/) whose call into core/ raises
    (an annotation set twice, two values). stage unknown, class internal_error, where named."""
    from core.runner import relay
    misses = []

    async def body(trace):
        trace.annotate("probe", 1)
        trace.annotate("probe", 2)  # raises ValueError in core/trace.py
        return {}
    events = [e async for e in _quiet_relay(relay(body, "failure_probe: no stage", render=lambda e: e))]
    run_dir = run_folder(events[0].run_id)
    summary = json.loads((run_dir / "summary.json").read_text())
    f = failure(summary)
    check((summary["status"], f.get("stage"), f.get("role"), f.get("class"))
          == ("failed", "unknown", "system", "internal_error"), f"{summary['status']} {f}", misses)
    where_is(f, "core/trace.py", "annotate", misses)
    return run_dir, misses


# — R10 (P11-A_07): a refused replay says it was refused

async def row_replay_refused():
    """A replay of a full run (the Host and the Choir, not host-only): ReplayRefused before any
    model call. failed; class replay_refused, stage preflight, role system, where and figure null;
    the stance annotation's reason replay_refused, not applied; 0 round trips, no request sent."""
    misses = []
    src = await mrun(probe.Scenario())
    check(src[3]["status"] == "complete", f"source {src[3]['status']} {src[1]}", misses)
    CLIENT.sent = []
    events, error, run_dir, summary = await rrp.run_body(
        lambda trace: deliberation.replay_run(trace, src[2].name, stance="adversarial"),
        "failure_probe: replay refused")
    f = failure(summary)
    check((summary["status"], summary["schema_version"], f.get("class"), f.get("stage"),
           f.get("role"), f.get("figure"), f.get("figures"), f.get("where"))
          == ("failed", "17", "replay_refused", "preflight", "system", None, None, None),
          f"{summary['status']} schema {summary['schema_version']} {f}", misses)
    check("ReplayRefused" in (f.get("error") or "") and "not a host-only run" in f["error"],
          f"error {f.get('error')!r}", misses)
    stance = notes(summary).get("stance")
    check(stance == {"chosen": "adversarial", "applied": False, "reason": "replay_refused",
                     "appendix_sha256": figure_turn.stance_appendix_sha256("adversarial")},
          f"stance {stance}", misses)
    trips = of(events, "round_trip")
    check(not trips and not CLIENT.sent, f"{len(trips)} round trips, sent {CLIENT.sent}", misses)
    reasons = [e.payload["reason"] for e in of(events, "detective_skipped")]
    check(reasons == ["the run failed before a valid Editor output (ReplayRefused)"],
          f"detective_skipped {reasons}", misses)
    return run_dir, misses


async def _quiet_relay(agen):
    """Every event of a run that fails; its exception is the run's, already in the trace."""
    try:
        async for event in agen:
            yield event
    except Exception:  # noqa: BLE001
        return


KEY_TEXT = ("Error code: 401 - {'error': {'message': 'Incorrect API key provided: "
            "sk-proj-abc1********************wxyz.', 'type': 'invalid_request_error', "
            "'param': None, 'code': 'invalid_api_key'}}")
KEY_LIKE = re.compile(r"\bsk-[A-Za-z0-9_*\-]{4,}")


def err_key():
    return openai.AuthenticationError(KEY_TEXT, response=probe.httpx2.Response(
        401, request=probe.REQUEST), body=None)


async def row_key():
    """N8 (2): a 401 whose message holds a masked key fragment, at the Host's first call. No file
    in the run folder (raw/ included) holds the fragment; the annotation still names the class and
    the status. Words that only look like it ("risk-averse", "task-based") are left alone."""
    misses = []
    got = await mrun(probe.Scenario(errors={("host_triage", 1): [err_key()]}))
    run_dir = got[2]
    f = expect(got, misses, status="failed",
               failure={"stage": "host_triage", "role": "host", "figure": None,
                        "class": "non_transient"},
               editor=False,
               skipped="the run failed before a valid Editor output (AuthenticationError)")
    check("401" in (f.get("error") or "") and "sk-[redacted]" in (f.get("error") or ""),
          f"error {f.get('error')!r}", misses)
    found = []
    for path in sorted(p for p in run_dir.rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8", errors="replace")
        found += [f"{path.relative_to(run_dir)}: {m}" for m in KEY_LIKE.findall(text)]
        if "abc1****" in text or "sk-proj" in text:
            found.append(f"{path.relative_to(run_dir)}: the fragment")
    check(not found and (run_dir / "raw").is_dir(), f"key fragments in the run folder: {found}",
          misses)
    check(any(e.type == "round_trip_failed" for e in got[0]), "no round_trip_failed", misses)
    plain = "a risk-averse, task-based plan"
    trace = RunTrace()
    trace.emit("probe", "system", {"text": plain, "nested": [{"t": plain}]})
    trace.finish("complete")
    back = json.loads((trace.dir / "events.jsonl").read_text().splitlines()[0])["payload"]
    check(back == {"text": plain, "nested": [{"t": plain}]}, f"look-alikes changed: {back}", misses)
    return run_dir, misses


async def row_ids():
    """S14. A key is masked wherever it stands, after "key-" too; an "sk-" right after a letter or digit and a
    hyphen is left only where the tail of an id follows and nothing more. Every chunk_id of the corpora built here comes through, alone and inside a sentence, a list and a dict."""
    misses, key = [], "sk-proj-abc1****wxyz"
    for before in ("", " ", '"', "'", "=", ":", "(", "/", "\n", "x ", "key=", "Bearer: ", "-", " -", "--", "_-", "key-", "x-", "9-"):
        got = redact_secrets({"t": [f"{before}{key}"]})["t"][0]
        check(got == f"{before}sk-[redacted]", f"after {before!r}: {got!r}", misses)
    for text in ("key-sk-00-p1abcdef", "x-sk-abc123", "9-sk-abcdef", "x-sk-00-p1234", "x-sk-000-p1", "x-sk-00-p1-p2",
                 "x-sk-00-p1_a", "x-sk-00-p1*", "x-sk-00-pa", "x-sk-0a-p1", "-sk-00-p1", "sk-00-p1"):
        want = text[:text.index("sk-")] + "sk-[redacted]"
        got = redact_secrets(f"sent {text}, refused")
        check(got == f"sent {want}, refused", f"{text!r}: {got!r}", misses)
    ids = ["cd-o-sk-00-p1", "cd-o-sk-00-p123", "cd-o-sk-00"]
    for path in sorted((ROOT / "corpora").glob("*/data/chunks.jsonl")):
        ids += [json.loads(line)["chunk_id"] for line in path.open(encoding="utf-8") if line.strip()]
    changed = [i for i in ids if redact_secrets([i, f"It cites {i}, and ({i}).", {"id": i, "of": [i]}])
               != [i, f"It cites {i}, and ({i}).", {"id": i, "of": [i]}]]
    check(not changed, f"{len(changed)} ids changed: {changed[:3]}", misses)
    return f"{len(ids)} ids", misses


SPEND_LIMIT = "project_spend_limit_exceeded"
ROWS = [
    ("1", "figure (hub) transient, recovered", row_1(probe.Scenario(errors={(A, 1): five()}))),
    ("1", "figure (ring R2) transient, recovered",
     row_1(probe.Scenario(scores=RING), ring=True, ring_errors={(2, A, 1): five()})),
    ("1", "Oracle transient, recovered",
     row_1(probe.Scenario(), fmt_errors={"oracle_answer": five()})),
    ("1", "Host triage transient, recovered",
     row_1(probe.Scenario(errors={("host_triage", 1): five()}))),
    ("1", "Host score transient, recovered",
     row_1(probe.Scenario(errors={("host_classification", 1): five()}))),
    ("1", "Host cast transient, recovered",
     row_1(probe.Scenario(errors={("host_cast", 1): five()}))),
    ("1", "Researcher transient, recovered",
     row_1(probe.Scenario(research=True, errors={("researcher", 1): five()}))),
    ("1", "intervention check transient, recovered",
     row_1(probe.Scenario(scores=RING, errors={("host_intervention", 1): five()}), ring=True)),
    ("1", "Editor (hub) transient, recovered",
     row_1(probe.Scenario(errors={("editor", 1): five()}))),
    ("1", "Editor (ring) transient, recovered",
     row_1(probe.Scenario(scores=RING, errors={("editor", 1): five()}), ring=True)),
    ("1", "Detective transient, recovered",
     row_1(probe.Scenario(errors={("detective", 1): five()}))),
    ("2", "a 400 on one figure (hub): non_transient", row_2),
    ("3", "transient_exhausted (hub)",
     row_3("transient_exhausted", probe.Scenario(errors={(B, 1): five(4)}), retries=3)),
    ("3", "transient_exhausted (ring R1)",
     row_3("transient_exhausted", probe.Scenario(scores=RING, errors={(B, 1): five(4)}),
           ring=True, retries=3)),
    ("3", "transient_exhausted (ring R3)",
     row_3("transient_exhausted", probe.Scenario(scores=RING), ring="R3",
           ring_errors={(3, B, 1): five(4)}, retries=3)),
    ("3", "round_trip_cap (hub)", row_3("round_trip_cap", probe.Scenario(),
                                        round1={B: loop_turn()})),
    ("3", "cannot_access_corpus at load (ring R1)",
     row_3("cannot_access_corpus", probe.Scenario(scores=RING), ring=True, unbuilt={B})),
    ("3", "cannot_access_corpus mid-turn search (hub)",
     row_3("cannot_access_corpus", probe.Scenario(),
           patches=[(hybrid, "search", search_raising(FileNotFoundError("probe: index gone")))])),
    ("3", "tool_call_invalid: unknown tool (hub)",
     row_3("tool_call_invalid", probe.Scenario(),
           round1={B: [[probe.call("no_such_tool", 1, query="mind")]]})),
    ("3", "tool_call_invalid: bad args (hub)",
     row_3("tool_call_invalid", probe.Scenario(),
           round1={B: [[probe.call("search_my_corpus", 1, wrong_arg="mind")]]})),
    ("3", "tool_error (hub)",
     row_3("tool_error", probe.Scenario(),
           patches=[(hybrid, "search", search_raising(RuntimeError("probe: search broke")))])),
    ("4", "two fail (hub): transient + invalid",
     row_4(probe.Scenario(figure={D: "invalid"}, errors={(B, 1): five(4)},
                          delay={A: 0.4, C: 0.4}),
           {B: "transient_exhausted", D: "contribution_invalid"})),
    ("4", "two fail (ring R1), as ring_run case 15",
     row_4(probe.Scenario(scores=RING, figure={B: "invalid", D: "invalid"},
                          delay={A: 0.4, C: 0.4}),
           {B: "contribution_invalid", D: "contribution_invalid"}, ring=True)),
    ("4", "two fail (ring R3)",
     row_4(probe.Scenario(scores=RING), {B: "ring_turn_invalid", D: "ring_turn_invalid"},
           ring=True, ring_script=rrp_ring_r3({
               (3, B): [[probe.message("not a ring turn")]],
               (3, D): [[probe.message("nor this")]]}))),
    ("11", "internal_error in a lane (hub)", row_11()),
    ("11", "internal_error in a lane (ring R2)", row_11(ring=True)),
    ("12", "impossible usage slices: internal_error", row_12),
    ("13/14", "Oracle fails (hub): oracle_unresolved", row_13()),
    ("13/14", "Oracle fails (ring R2): oracle_unresolved", row_13(ring=True)),
    ("15/16", "Host triage guard tripped",
     row_15("host_triage", "guard_tripped", override={"host_triage": GUARD_TRIAGE})),
    ("15/16", "Host cast invalid",
     row_15("host_cast", "invalid", override={"host_cast": "not a cast"})),
    ("15/16", "Host triage 401: non_transient",
     row_15("host_triage", "non_transient", errors={("host_triage", 1): [err_401()]})),
    ("15/16", "Host cast transient exhausted",
     row_15("host_cast", "transient_exhausted", errors={("host_cast", 1): five(4)},
            retries=3)),
    ("17", "Researcher invalid output: reasons in error", row_17("invalid")),
    ("17", "Researcher transient exhausted", row_17("transient")),
    ("17", "Researcher identity terms missing", row_17("identity")),
    ("19/20", "intervention check fails: a no", row_19("check")),
    ("19/20", "intervention Researcher fails: substrate unchanged", row_19("researcher")),
    ("22", "Editor (ring) transient exhausted", row_22(ring=True)),
    ("22", "Editor (hub) non_transient", row_22(ring=False)),
    ("24", "abort mid-ring: aborted, no failure", row_24),
    ("25", "run cap: round-1 lanes", row_25_round1),
    ("25", "run cap: two lanes in one wait, first named", row_25_order),
    ("25", "run cap: ring R3", row_25_ring_r3),
    ("25", "run cap: inside an Oracle request", row_25_oracle),
    ("25", "run cap: Researcher by search spend alone", row_25_researcher),
    ("25", "run cap: intervention check", row_25_intervention),
    ("25", "run cap: Editor", row_25_editor),
    ("25", "run cap: Editor split call (replay)", row_25_editor_split),
    ("25", "run cap: Detective (run completes)", row_25_detective),
    ("26", "insufficient_quota in a figure lane", row_26("figure")),
    ("26", "insufficient_quota in a Host call", row_26("host")),
    ("26", "insufficient_quota in ring round 2", row_26("ring")),
    ("26", "project_spend_limit_exceeded in a figure lane", row_26("figure", SPEND_LIMIT)),
    ("26", "project_spend_limit_exceeded in a Host call", row_26("host", SPEND_LIMIT)),
    ("26", "project_spend_limit_exceeded in ring round 2", row_26("ring", SPEND_LIMIT)),
    ("—", "flags: --run-cap, --role-timeout recorded and applied", row_flags),
    ("—", "our own crash after the lanes: choir from the traceback, role from round_trip_failed",
     row_unknown),
    ("O38", "KeyError in host.cast.roster_input: host_cast, where named", row_o38),
    ("O38", "TypeError in a core/ helper while scoring: host_score", row_core_helper),
    ("O38", "raised where no frame maps: unknown, internal_error", row_no_stage),
    ("N8", "a key fragment in a provider's 401: nowhere in the run folder", row_key),
    ("S14", "the redactor: every key masked, every corpus id left alone", row_ids),
    ("R10", "a replay of a full run: replay_refused, preflight", row_replay_refused),
]


# ---------------------------------------------------------------- P10-J: a reply read as it is written

TEXT = '{"a": "one two three"}'
PIECES = [fs.delta(TEXT[i:i + 4]) for i in range(0, len(TEXT), 4)]
WHOLE = fs.Answer([*PIECES, fs.final(fs.response(TEXT))])
UNSTEADY = ("started_at", "latency_s", "raw_file")


async def one_call(serve, on_text=None, timeout=None):
    """One model call through the real SDK. (result or error, its events, the requests sent, its trace)"""
    trace, kept = RunTrace(), llm._client
    if timeout:
        trace.set_role_timeout("host", timeout)
    async with fs.sdk_client(serve) as (client, sent):
        llm._client = client
        try:
            got = await llm.call_model(role="host", instructions="i", tools=[], handlers={}, trace=trace,
                                       input_items=[{"role": "user", "content": "q"}], max_round_trips=1,
                                       text_format={"type": "json_schema", "name": "probe", "schema": {}},
                                       **({"on_text": on_text} if on_text else {}))
        except Exception as error:
            got = error
        finally:
            llm._client = kept
            trace.finish("complete")
    events = [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()]
    return got, events, sent, trace


def told(events):
    return [(e["type"], {k: v for k, v in e["payload"].items() if k not in UNSTEADY}) for e in events]


def raw_of(events, trace):
    name = next(e["payload"]["raw_file"] for e in events if e["type"] == "round_trip")
    return json.loads((trace.dir / "raw" / name).read_text())


def whole(body):
    return fs.Answer([json.dumps(body).encode()], content_type="application/json")


async def case_22():
    misses, heard, body = [], [], fs.response(TEXT)
    got, events, sent, trace = await one_call(lambda n, r: whole(body))
    request = {"model": config.role_config("host").model, "instructions": "i", "tools": [],
               "input": [{"role": "user", "content": "q"}],
               "reasoning": {"effort": config.role_config("host").reasoning_effort},
               # P11-A (S1): the provider stores nothing; the reasoning comes back encrypted
               "store": False, "include": ["reasoning.encrypted_content"],
               "text": {"format": {"type": "json_schema", "name": "probe", "schema": {}}}}
    check(sent == [request], f"without on_text it sent {sent}", misses)
    check([e["type"] for e in events] == ["round_trip"], f"events {told(events)}", misses)
    check(raw_of(events, trace) == {"request": request, "response": body}, "its raw file", misses)
    got2, events2, sent2, trace2 = await one_call(lambda n, r: WHOLE, lambda t, a: heard.append((t, a)))
    check(sent2 == [{**request, "stream": True}], f"with it: {sent2}", misses)
    check(got2 == got and got.text == TEXT and got.cost_usd > 0, f"results {got} {got2}", misses)
    check(told(events2) == told(events), f"events {told(events2)}", misses)
    check(raw_of(events2, trace2) == {"request": {**request, "stream": True}, "response": body},
          "raw/ is not the request and the response as sent", misses)
    check(heard == [(TEXT[:n + 4], 1) for n in range(0, len(TEXT), 4)], f"heard {heard}", misses)
    check(trace2.spent_usd == trace.spent_usd > 0, "the spend", misses)
    return "", misses


async def case_23():
    misses = []
    other = fs.Answer([fs.delta("something "), fs.delta("else"), fs.final(fs.response(TEXT))])
    got, events, _, trace = await one_call(lambda n, r: other, lambda t, a: None)
    check(getattr(got, "text", None) == TEXT and got.message_texts == [TEXT], f"the result is {got}", misses)
    check([e["type"] for e in events] == ["round_trip", "stream_text_differs"], f"{told(events)}", misses)
    p = events[-1]["payload"]
    check((p["gathered"]["chars"], p["final"]["chars"]) == (14, len(TEXT)), f"{p}", misses)
    return "", misses


async def case_24():
    misses, heard = [], []
    slow = [part for piece in PIECES for part in (0.06, piece)] + [fs.final(fs.response(TEXT))]
    got, events, sent, _ = await one_call(lambda n, r: fs.Answer(slow) if n == 1 else WHOLE,
                                          lambda t, a: heard.append(a), timeout=0.2)
    check([e["type"] for e in events] == ["round_trip_retry", "round_trip"], f"{told(events)}", misses)
    p = events[0]["payload"]
    check((p["error_class"], p["attempt"], p["of"]) == ("APITimeoutError", 1, 1), f"{p}", misses)
    check(got.text == TEXT and set(heard) == {1, 2}, f"then {got}, heard {heard}", misses)
    got, events, sent, _ = await one_call(lambda n, r: fs.Answer(slow), lambda t, a: None, timeout=0.2)
    check(isinstance(got, llm.TransientExhausted) and len(sent) == 2, f"twice: {got!r}, {len(sent)}", misses)
    return "", misses


async def case_25():
    import httpx2
    misses = []
    cut = PIECES[:3]
    breaks = {"dropped": [*cut, httpx2.RemoteProtocolError("peer closed")], "no final response": cut,
              "error": [*cut, {"type": "error", "code": "server_error", "message": "m", "param": None}],
              "nested error": [*cut, {"type": "error", "error": {"code": "x", "message": "m"}}],
              "unreadable": [*cut, b'event: x\ndata: {"type": "resp\n\n']}
    for name, parts in breaks.items():
        heard = []
        got, events, sent, _ = await one_call(lambda n, r: fs.Answer(parts) if n == 1 else WHOLE,
                                              lambda t, a: heard.append(a))
        check(getattr(got, "text", None) == TEXT and len(sent) == 2 and sent[0] == sent[1],
              f"{name}: {got!r}, {len(sent)} requests", misses)
        check([e["type"] for e in events] == ["round_trip_retry", "round_trip"], f"{name}: {told(events)}", misses)
        p = events[0]["payload"]
        check((p["error_class"], p["attempt"], p["of"], p["wait_s"]) == (
            "APIConnectionError", 1, 1, config.CALLS.retry_wait_s), f"{name}: {p}", misses)
        check(heard == [1] * 3 + [2] * len(PIECES), f"{name}: attempts {heard}", misses)
        got, events, sent, trace = await one_call(lambda n, r: fs.Answer(parts), lambda t, a: None)
        check(isinstance(got, llm.TransientExhausted) and len(sent) == 2 and trace.spent_usd == 0
              and events[-1]["type"] == "round_trip_failed" and events[-1]["payload"]["transient"],
              f"{name}, twice: {got!r}, {told(events)}", misses)
    busy = fs.Answer([b'{"error": {"message": "m"}}'], 503, "application/json")
    for hear in (None, lambda t, a: None):
        got, events, _, _ = await one_call(
            lambda n, r: busy if n < 3 else WHOLE if hear else whole(fs.response(TEXT)), hear)
        p = [e["payload"] for e in events if e["type"] == "round_trip_retry"]
        check(got.text == TEXT and [(x["status"], x["attempt"], x["of"]) for x in p] == [(503, 1, 3), (503, 2, 3)],
              f"503, {'streamed' if hear else 'not'}: {p}", misses)
        refused = fs.Answer([b'{"error": {"message": "m"}}'], 400, "application/json")
        got, events, sent, _ = await one_call(lambda n, r: refused, hear)
        check(isinstance(got, openai.BadRequestError) and len(sent) == 1
              and events[-1]["payload"]["transient"] is False, f"400: {got!r}", misses)
    return "", misses


async def case_26():
    misses = []
    for status in ("failed", "incomplete"):
        for text in ("", TEXT[:9]):
            body = fs.response(text, status)
            plain = await one_call(lambda n, r: whole(body))
            got = await one_call(lambda n, r: fs.Answer([*([fs.delta(text)] if text else []), fs.final(
                body, f"response.{status}")]), lambda t, a: None)
            check(got[0] == plain[0] and told(got[1]) == told(plain[1]) and got[0].cost_usd > 0,
                  f"{status}: {got[0]} {told(got[1])}, unstreamed {plain[0]}", misses)
        for kind, body in ((f"response.{status}", fs.response("", status, None, error={
                "code": "server_error", "message": "m"})), ("response.completed", fs.response(TEXT, usage=None))):
            got, events, sent, trace = await one_call(lambda n, r: fs.Answer([fs.final(body, kind)]), lambda t, a: None)
            p = events[-1]["payload"]
            check(isinstance(got, llm.NoUsage) and len(sent) == 1 and trace.spent_usd == 0
                  and [e["type"] for e in events] == ["round_trip_failed"] and p["transient"] is False,
                  f"{kind}, no usage: {got!r} {told(events)}", misses)
            check(_call_class(got) == "non_transient", f"{kind}: its class", misses)
    return "", misses


async def case_27():
    misses, calls = [], []
    for wrong in (ValueError("probe"), RuntimeError("probe"), TimeoutError("probe")):
        def always(text, attempt):
            raise wrong
        got, events, sent, _ = await one_call(lambda n, r: WHOLE, always)
        check(getattr(got, "text", None) == TEXT and len(sent) == 1
              and [e["type"] for e in events] == ["on_text_failed", "round_trip"],
              f"{wrong!r}: {got!r}, {len(sent)} requests, {told(events)}", misses)

    def on_text(text, attempt):
        calls.append(attempt)
        if len(calls) == 2:
            raise ValueError("probe")
    cut = fs.Answer(PIECES[:3])
    got, events, _, _ = await one_call(lambda n, r: cut if n == 1 else WHOLE, on_text)
    check(getattr(got, "text", None) == TEXT, f"the call: {got!r}", misses)
    check([e["type"] for e in events] == ["on_text_failed", "round_trip_retry", "round_trip"],
          f"{told(events)}", misses)
    check(calls == [1, 1], f"called {calls}", misses)
    check(events[0]["payload"] == {"trip": 1, "attempt": 1, "error": "ValueError('probe')"},
          f"{events[0]['payload']}", misses)
    return "", misses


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
         ("16 the SKIP sentinel", case_16),
         ("17 503 ×3 recovers, ×4 does not: four seats", case_17),
         ("18 each error by its kind; never a fifth request", case_18),
         ("19 the cap reached while waiting to retry", case_19),
         ("20 Retry-After against the first step", case_20),
         ("21 traces/ is left as it was", case_21),
         ("22 streamed only when asked, and otherwise the same", case_22),
         ("23 the final response is the only result", case_23),
         ("24 the time limit covers the whole reply", case_24),
         ("25 a broken stream is a connection error", case_25),
         ("26 a response that failed or is incomplete", case_26),
         ("27 on_text cannot harm the call", case_27)]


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
        for number, label, row in ROWS:  # 8b: the matrix
            try:
                where, misses = await row()
            except Exception as error:  # a row that crashes is a failing row
                where, misses = None, [f"row raised {error!r}"]
            rows.append((f"#{number} {label}", where, misses))
    finally:
        llm._client = saved_client
        restore()
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    for label, where, misses in rows:
        shown = where.name if hasattr(where, "name") else (where or "-")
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
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
