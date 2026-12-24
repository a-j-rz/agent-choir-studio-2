"""Phase 12's tranche runner (P12-A_01b, S6): the hundred questions, ten at a time, then the repeats.

    bash scripts/phase12.sh freeze               seal the study: every input's SHA-256, to heldout/phase12_freeze.json
    bash scripts/phase12.sh run N                tranche N (1 to 13): its checks, then its runs, one at a time
    bash scripts/phase12.sh run N --tranche-cap USD    the same, this tranche's cap raised (above 10, at most 25)
    bash scripts/phase12.sh preflight N          every check run N makes; starts nothing, sends nothing
    bash scripts/phase12.sh status               counts by arm and state, cost, time, the next command
    bash scripts/phase12.sh test-push            one "finished", one "stopped", one "progress"; prints each one's class

Run it through scripts/phase12.sh, the wrapper (with bash: it uses the repository's .venv when there is
one): if this process dies without sending a message, the wrapper's trap runs `after-exit`, which stops
any run it left behind and sends "stopped".

freeze writes the SHA-256 of every prompt file, core/config.py, each roster figure's chunks.jsonl and
compiled Horizon, every pinned dossier (and dossiers/ADOPTED.json), and the question set
(heldout/phase12_set.json, from scripts.phase12_questions), with the commit HEAD is at. It refuses a
tree that is not clean, and any prompt that is not byte for byte the one at the commit the draw recorded.

run N refuses, naming the reason, unless: the freeze's hashes hold; the tracked tree is clean; HEAD
differs from the freeze commit only under docs/ or in the freeze file; the laptop is on mains power
(pmset); api.openai.com and api.exa.ai each answer an HTTPS connection (a TLS handshake: no key, no
request); no other runner holds the lock; every earlier tranche is finished; and
`run_deliberation --check` passes. `preflight N` makes exactly those checks, and the spend caps, on the
state as run N would see it (an unfinished run counted as interrupted), and writes one state line, its
own; it starts no run and sends no message.

Each run is a child process of scripts.run_deliberation, its command line built in command() alone (and
proven against that module's own parser by the self-test). Every run is given --checked (P12-A_06): the
full check of all 28 figures runs once at the start of `run N`, in its checks, and again before the next
run when the last one recorded a sleep gap, not before every run; the start line says checked: true.
Its output goes to a log under traces/phase12/runs/, never to this terminal: the findings stay unread
until the last tranche. A host run is answered "No more detail is available." at a clarify. The order,
question by question: the Host; then, for a token-ring, the two stances in the question's drawn order
with the openings run straight after the adversarial one, then the two solos in their drawn order; for
hub-and-spoke one replay; for a Host that ended the run, nothing more. Tranches 11 to 13 are the
repeats: the first 20 questions of the set's repeat order whose Host went to a token-ring, 7, 7 and 6 of
them, each given two further runs of each stance on its existing Host decision (first stance, second,
first, second); no solo, no openings.

The state is traces/phase12/state.jsonl, append-only, each line flushed and fsynced: a line before each
run starts, its child's pid, and one when it ends (run id, status, cost, seconds). The run id is read
from the child's log, where run_deliberation prints `trace: traces/<id>` at its first event and again
at its end (P12-A_04), so a run killed part-way still has one; its cost is then read from its
events.jsonl, whose last line may be cut short. A restart skips what ended and marks what started and
never ended `interrupted`: nothing is ever run twice, a failure included. An arm whose source failed is
recorded `skipped`, with why; so is the openings run of an adversarial run that completed with a figure
lost in its round 1 (degraded), which the openings run would refuse.

It stops on: the state's spend reaching $90 in all or this tranche's cap (10, or what --tranche-cap
sets for this invocation, recorded in the state; the $90 never moves); three failed runs in a row in
this invocation (a restart counts afresh); a run refused by its own preflight; a checked hash changing
part-way (checked before every run). Every stop's last line says how to go on: the exact command, with
--tranche-cap where the tranche's cap was reached. It warns once at $75. One Ctrl-C lets the current run finish, then stops; a second kills it. A wall-clock gap of
more than two minutes beyond the monotonic clock (the laptop slept) is recorded beside the run, the full
check runs again before the next run (a `check` state line; if it fails, the tranche stops,
check_failed), and the tranche goes on. caffeinate -dims holds the laptop awake for the runner's life.

Notifications (ntfy): "finished" or "stopped", once per `run`: the tranche, counts, cost and the stop's
reason class; never a question, a figure's words, run content, or a machine or user name. And
"progress" once an hour of the invocation (P12-A_08), by the monotonic clock, while a run is going as
well as between runs (the runner waits on a child, or on --check, in short steps), so an hour's silence
means something is wrong: the question it is on of the tranche's, runs done and failed, the cost, the
time in, and how long the current run has been going; one message after a gap, not several; none in
the first hour. It is sent on a thread, so it never delays a run or the wait on it. Only "finished"
and "stopped" end an invocation: the trap ignores progress. NTFY_TOPIC and
the optional NTFY_TOKEN are read from .env (dotenv_values: never put into this process's environment,
so no child inherits them). Both are secrets: never printed, logged, put in an error, the state file or
a message, nor passed on a command line. With a token the request carries `Authorization: Bearer`;
without, no such header. No topic: it says so and goes on. A push has a 5-second timeout, is tried once,
and never stops or changes a run; a failure is logged by its class alone (401 or 403: push_refused).

PHASE12_FAKE (the offline proof only) names a JSON file that replaces the repository root, the child,
the env file, the ntfy address, the power and network checks and caffeinate, and can shorten the
progress interval. Every state line then
says fake: true.
"""

import argparse
import datetime as dt
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from typing import Any
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parent.parent
FAKE: dict[str, Any] | None = (json.loads(Path(os.environ["PHASE12_FAKE"]).read_text(encoding="utf-8"))
                               if os.environ.get("PHASE12_FAKE") else None)
ROOT = Path(FAKE["root"]) if FAKE else REPO
SET_FILE = ROOT / "heldout" / "phase12_set.json"
FREEZE_FILE = ROOT / "heldout" / "phase12_freeze.json"
FREEZE_REL = "heldout/phase12_freeze.json"
DIR = ROOT / "traces" / "phase12"
STATE = DIR / "state.jsonl"
RUNNER_LOG = DIR / "runner.log"
RUNS_DIR = DIR / "runs"
LOCK = DIR / "lock"
TRACES = ROOT / "traces"

CLARIFY = "No more detail is available."
CAP_ALL, CAP_TRANCHE, WARN_AT = 90.0, 10.0, 75.0
CAP_TRANCHE_MAX = 25.0  # --tranche-cap: above CAP_TRANCHE, at most this
FAILS_IN_A_ROW = 3
SLEEP_GAP_S = 120.0
PUSH_TIMEOUT_S = 5.0
PROGRESS_S = 3600.0  # a progress message each hour of an invocation (P12-A_08); only PHASE12_FAKE shortens it
WAIT_STEP_S = 1.0  # the longest single wait on a child, so the hour is seen while a run is going
ENDINGS = ("finished", "stopped")  # the messages that end an invocation; "progress" is not one
NTFY_BASE = "https://ntfy.sh"
HOSTS = ("api.openai.com", "api.exa.ai")
TRANCHES, LAST = 10, 13
REPEATS, REPEAT_SPLIT = 20, (7, 7, 6)
STANCES = ("collegiate", "adversarial")
SOLOS = ("terra", "astra")
TERMINAL = ("end", "interrupted", "skipped")
RUN_ID = re.compile(r"^trace: traces/(\d{8}T\d{6}Z-[0-9a-f]{4,8})\s*$", re.M)
SAY_AT_START = "Keep it plugged in with the lid open."


# ---------------------------------------------------------------- the command lines, in one place

def child_prefix() -> list[str]:
    return list(FAKE["child"]) if FAKE else [sys.executable, "-m", "scripts.run_deliberation"]


def arguments(item: dict[str, Any], question: str | None = None) -> list[str]:
    """The one place a child's arguments are built. item: its arm, and its source (a run id) for a
    replay or an openings run; question: a host run's."""
    arm, source = item["arm"], item.get("source")
    if arm == "check":
        return ["--check"]
    return [*run_arguments(arm, source, question), "--checked"]  # P12-A_06: the runner ran --check


def run_arguments(arm: str, source: str | None, question: str | None) -> list[str]:
    if arm == "host":
        return ["--host-only", question, "--scripted-answers", CLARIFY]
    if arm == "hub":
        return ["--replay-host", source, "--arm", "adopted"]
    if arm in STANCES:
        return ["--replay-host", source, "--arm", "adopted", "--stance", arm]
    if arm == "openings":
        return ["--openings-of", source]
    if arm.startswith("solo-"):
        return ["--replay-host", source, "--arm", "adopted", "--solo", arm.removeprefix("solo-")]
    raise ValueError(f"no command for arm {arm!r}")


def command(item: dict[str, Any], question: str | None = None) -> list[str]:
    return [*child_prefix(), *arguments(item, question)]


# ---------------------------------------------------------------- the state file

def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append(record: dict[str, Any]) -> None:
    """One line, flushed and fsynced before this returns."""
    DIR.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"at": now(), **record, **({"fake": True} if FAKE else {})}, sort_keys=True)
    with STATE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_state() -> list[dict[str, Any]]:
    if not STATE.exists():
        return []
    return [json.loads(line) for line in STATE.read_text(encoding="utf-8").splitlines() if line.strip()]


def status_of(state: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """item → its terminal record (end, interrupted or skipped), if it has one."""
    out = {}
    for r in state:
        if r["event"] in TERMINAL:
            out[r["item"]] = r
    return out


def started(state: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["item"]: r for r in state if r["event"] == "start"}


def spend(state: list[dict[str, Any]], tranche: int | None = None) -> float:
    """What the state says was spent: every ended run's cost, and an interrupted one's as far as its
    own trace shows it."""
    return round(sum(r.get("cost_usd") or 0.0 for r in state if r["event"] in ("end", "interrupted")
                     and (tranche is None or r["tranche"] == tranche)), 6)


def failures_in_a_row(state: list[dict[str, Any]]) -> int:
    """The failed runs at the end of `state`: the caller passes this invocation's lines alone."""
    n = 0
    for r in reversed([r for r in state if r["event"] == "end"]):
        if r["status"] != "failed":
            break
        n += 1
    return n


# ---------------------------------------------------------------- the plan

def item_id(code: str, arm: str, repeat: int | None = None) -> str:
    return f"{code}:{arm}" if repeat is None else f"{code}:{arm}:repeat{repeat}"


def ring_arms(order: dict[str, str]) -> list[str]:
    first, second = order["stance_first"], [s for s in STANCES if s != order["stance_first"]][0]
    stances = [first, second]
    out = []
    for s in stances:
        out.append(s)
        if s == "adversarial":
            out.append("openings")
    solo_first = order["solo_first"]
    out += [f"solo-{solo_first}", f"solo-{[s for s in SOLOS if s != solo_first][0]}"]
    return out


def ring_codes(the_set: dict[str, Any], done: dict[str, dict[str, Any]]) -> list[str]:
    """The repeats' questions: the first REPEATS of the repeat order whose Host went to a ring."""
    out = []
    for code in the_set["repeat_order"]:
        host = done.get(item_id(code, "host"))
        if host and host["event"] == "end" and host["status"] == "complete" \
                and (host.get("decision") or {}).get("topology") == "token_ring":
            out.append(code)
    return out[:REPEATS]


def repeat_codes(the_set, done, n: int) -> list[str]:
    codes = ring_codes(the_set, done)
    start = sum(REPEAT_SPLIT[:n - TRANCHES - 1])
    return codes[start:start + REPEAT_SPLIT[n - TRANCHES - 1]]


def next_item(n: int, the_set: dict[str, Any], state: list[dict[str, Any]]):
    """(the next item to run in tranche n, or None when it is finished; skipped records to append).
    Items are taken in order; an item with a terminal record is passed over."""
    done = status_of(state)
    skips: list[dict[str, Any]] = []

    def terminal(i):
        return i in done or any(s["item"] == i for s in skips)

    def ended_ok(i):
        r = done.get(i)
        return r is not None and r["event"] == "end" and r["status"] == "complete"

    def skip(i, arm, code, why):
        skips.append({"event": "skipped", "tranche": n, "item": i, "arm": arm, "code": code, "why": why})

    if n <= TRANCHES:
        codes = next(t["codes"] for t in the_set["tranches"] if t["tranche"] == n)
        for code in codes:
            host = item_id(code, "host")
            if not terminal(host):
                return {"tranche": n, "item": host, "arm": "host", "code": code}, skips
            rec = done[host]
            decision = rec.get("decision") or {}
            if not ended_ok(host):  # its decision is unknown: whatever would follow is skipped, once
                i = item_id(code, "arms")
                if not terminal(i):
                    skip(i, "arms", code, "its host run did not complete")
                continue
            elif not decision.get("proceed"):
                arms = []  # the Host ended the run: nothing more
            elif decision.get("topology") == "hub_and_spoke":
                arms = ["hub"]
            else:
                arms = ring_arms(the_set["order"][code])
            for arm in arms:
                i = item_id(code, arm)
                if terminal(i):
                    continue
                if arm == "openings":
                    adv = item_id(code, "adversarial")
                    if not ended_ok(adv):
                        skip(i, arm, code, "its adversarial run did not complete")
                        continue
                    if done[adv].get("round_1_lost"):  # the openings run would refuse it
                        skip(i, arm, code, "a figure failed in its round 1")
                        continue
                    return {"tranche": n, "item": i, "arm": arm, "code": code,
                            "source": done[adv]["run_id"]}, skips
                return {"tranche": n, "item": i, "arm": arm, "code": code,
                        "source": rec["run_id"]}, skips
        return None, skips
    for code in repeat_codes(the_set, done, n):
        host = done[item_id(code, "host")]
        first = the_set["order"][code]["stance_first"]
        second = [s for s in STANCES if s != first][0]
        for k, stance in ((1, first), (1, second), (2, first), (2, second)):
            i = item_id(code, stance, k)
            if not terminal(i):
                return {"tranche": n, "item": i, "arm": stance, "code": code,
                        "source": host["run_id"], "repeat": k}, skips
    return None, skips


def tranche_finished(n: int, the_set, state) -> bool:
    item, skips = next_item(n, the_set, state)
    return item is None


# ---------------------------------------------------------------- what a child's run says

def read_events(folder: Path) -> list[dict[str, Any]]:
    """A run's events; a last line cut short (the run was killed while writing it) is left out."""
    try:
        lines = [l for l in (folder / "events.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        return []
    out = []
    for k, line in enumerate(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            if k != len(lines) - 1:
                raise
    return out


def events_cost(events: list[dict[str, Any]]) -> float:
    return round(sum(e["payload"].get("est_cost_usd") or 0.0 for e in events
                     if e["type"] in ("round_trip", "research_results")), 8)


def read_run(run_id: str | None) -> dict[str, Any]:
    """status, cost and (a host run) the decision, from the run's own folder. With no summary.json
    (killed, or still running) the cost is still its events' (P12-A_04)."""
    if run_id is None:
        return {"status": "refused", "cost_usd": 0.0}
    folder = TRACES / run_id
    try:
        events = read_events(folder)
    except ValueError:
        return {"status": "failed", "cost_usd": 0.0, "why": "an unreadable events.jsonl"}
    cost = events_cost(events)
    try:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "failed", "cost_usd": cost, "why": "no readable summary"}
    failure = (summary.get("annotations") or {}).get("failure") or {}
    status = summary.get("status")
    out = {"status": "refused" if failure.get("class") == "replay_refused"
           else "complete" if status == "complete" else "failed", "cost_usd": cost}
    try:  # F3: who did not contribute in round 1 (a token-ring or solo run's baseline)
        baseline = json.loads((folder / "baseline.json").read_text(encoding="utf-8"))
        out["round_1_lost"] = [f["figure_id"] for f in baseline.get("figures") or []
                               if f.get("outcome") != "contributed"]
    except (OSError, ValueError):
        pass
    record = next((e["payload"] for e in events if e["type"] == "host_decision_record"), None)
    if record is not None:
        out["decision"] = {"proceed": (record.get("triage") or {}).get("outcome") == "proceed",
                           "topology": (record.get("scoring") or {}).get("topology")}
    elif any(e["type"] == "host_triage" for e in events):
        out["decision"] = {"proceed": False, "topology": None}
    return out


# ---------------------------------------------------------------- the checks before a tranche

def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True,
                          text=True).stdout


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_paths() -> list[str]:
    """Every path freeze hashes, relative to the root, sorted."""
    roster = json.loads((ROOT / "host" / "roster.json").read_text(encoding="utf-8"))["figures"]
    figures = [f["figure_id"] for f in roster]
    pins = json.loads((ROOT / "dossiers" / "ADOPTED.json").read_text(encoding="utf-8"))["adopted"]
    paths = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "prompts").glob("*.md"))]
    paths += ["core/config.py", "dossiers/ADOPTED.json", "heldout/phase12_set.json"]
    for fid in figures:
        paths += [f"corpora/{fid}/data/chunks.jsonl", f"horizons/compiled/{fid}.json"]
    paths += [f"dossiers/{fid}.json" for fid in sorted(pins)]
    return sorted(set(paths))


class Refused(RuntimeError):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


def clean_tree() -> None:
    dirty = git("status", "--porcelain", "--untracked-files=no")
    if dirty.strip():
        raise Refused("tree_not_clean", f"{len(dirty.splitlines())} tracked path(s) changed")


def freeze() -> int:
    clean_tree()
    the_set = json.loads(SET_FILE.read_text(encoding="utf-8"))
    drew = the_set["source"]["commit"]
    then = set(git("ls-tree", "--name-only", f"{drew}:prompts").split())
    here = {p.name for p in (ROOT / "prompts").glob("*.md")}
    if then != here:
        raise Refused("prompts_changed", f"prompt files differ from the draw's commit {drew[:12]}")
    for name in sorted(here):
        old = subprocess.run(["git", "show", f"{drew}:prompts/{name}"], cwd=ROOT, check=True,
                             capture_output=True).stdout
        if old != (ROOT / "prompts" / name).read_bytes():
            raise Refused("prompts_changed", f"prompts/{name} is not the draw commit's")
    files = {}
    for rel in frozen_paths():
        if not (ROOT / rel).is_file():
            raise Refused("missing_input", rel)
        files[rel] = sha_file(ROOT / rel)
    data = (json.dumps({"schema_version": 1, "commit": git("rev-parse", "HEAD").strip(),
                        "draw_commit": drew, "files": files}, sort_keys=True, indent=2) + "\n").encode()
    FREEZE_FILE.write_bytes(data)
    print(f"froze {len(files)} files · {FREEZE_REL} sha256 {hashlib.sha256(data).hexdigest()}")
    print("commit it, then: bash scripts/phase12.sh run 1")
    return 0


def hashes_hold() -> None:
    if not FREEZE_FILE.exists():
        raise Refused("not_frozen", "no heldout/phase12_freeze.json: run freeze first")
    frozen = json.loads(FREEZE_FILE.read_text(encoding="utf-8"))
    if sorted(frozen["files"]) != frozen_paths():
        raise Refused("hash_changed", "the set of frozen files is not the freeze's")
    for rel, digest in frozen["files"].items():
        path = ROOT / rel
        if not path.is_file() or sha_file(path) != digest:
            raise Refused("hash_changed", rel)


def head_matches_freeze() -> None:
    frozen = json.loads(FREEZE_FILE.read_text(encoding="utf-8"))
    changed = git("diff", "--name-only", frozen["commit"], "HEAD").split()
    other = [p for p in changed if not p.startswith("docs/") and p != FREEZE_REL]
    if other:
        raise Refused("head_moved", f"{len(other)} path(s) outside docs/ differ from the freeze commit")


def on_mains() -> None:
    argv = FAKE["power"] if FAKE else ["pmset", "-g", "batt"]
    out = subprocess.run(argv, capture_output=True, text=True).stdout
    if "AC Power" not in out:
        raise Refused("not_on_mains", "plug the laptop in")


def reachable() -> None:
    for host in HOSTS:
        target = (FAKE.get("hosts") or {}).get(host) if FAKE else [host, 443, True]
        if target is None:  # a proof never reaches a real host
            raise Refused("unreachable", host)
        addr, port, tls = target
        try:
            with socket.create_connection((addr, port), timeout=10) as sock:
                if tls:
                    with ssl.create_default_context().wrap_socket(sock, server_hostname=host):
                        pass
        except OSError:
            raise Refused("unreachable", host) from None


class Lock:
    def __init__(self):
        DIR.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self.fd)
            raise Refused("locked", "another runner holds traces/phase12/lock") from None


def waited(child: subprocess.Popen, tick=None, started: float | None = None) -> int:
    """The child's exit code, waited for in steps; `tick(started)` after each step that ends with the
    child still going (P12-A_08: the progress message is due during a run, not only between runs)."""
    step = min(WAIT_STEP_S, progress_interval() / 4)
    while True:
        try:
            return child.wait(timeout=step)
        except subprocess.TimeoutExpired:
            if tick is not None:
                tick(started)
        except InterruptedError:
            continue


def check_passes(tick=None) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    with (RUNS_DIR / "check.log").open("w", encoding="utf-8") as log:
        child = subprocess.Popen(command({"arm": "check"}), cwd=REPO, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT)
        code = waited(child, tick)
    if code != 0:
        raise Refused("check_failed", "run_deliberation --check failed (see traces/phase12/runs/check.log)")


def preflight(n: int, the_set, state, tick=None) -> None:
    """Every check run N makes before its first run, in order; the first to fail refuses. `tick`: the
    progress message's, while --check runs."""
    hashes_hold()
    clean_tree()
    head_matches_freeze()
    on_mains()
    reachable()
    for earlier in range(1, n):
        if not tranche_finished(earlier, the_set, state):
            raise Refused("earlier_unfinished", f"tranche {earlier} is not finished")
    check_passes(tick)


# ---------------------------------------------------------------- notifications

def secrets() -> tuple[str | None, str | None]:
    from dotenv import dotenv_values
    path = Path(FAKE["env_file"]) if FAKE else REPO / ".env"
    values = dotenv_values(path) if path.is_file() else {}
    return (values.get("NTFY_TOPIC") or None), (values.get("NTFY_TOKEN") or None)


def push(text: str) -> str:
    """Send one message; return its class (ok, no_topic, push_refused, push_http, push_timeout,
    push_failed). Never raises, never prints, never logs anything but the class."""
    try:
        topic, token = secrets()
        if not topic:
            return "no_topic"
        base = urlsplit(FAKE.get("ntfy", NTFY_BASE) if FAKE else NTFY_BASE)
        conn_cls = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
        conn = conn_cls(base.hostname, base.port, timeout=PUSH_TIMEOUT_S)
        headers = {"Content-Type": "text/plain; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            conn.request("POST", f"{base.path.rstrip('/')}/{topic}", body=text.encode("utf-8"),
                         headers=headers)
            code = conn.getresponse().status
        finally:
            conn.close()
        if code in (401, 403):
            return "push_refused"
        return "ok" if 200 <= code < 300 else "push_http"
    except (socket.timeout, TimeoutError):
        return "push_timeout"
    except Exception:  # noqa: BLE001 — the class alone: an error's text may hold the address
        return "push_failed"


def counts(state, n: int) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in status_of(state).values():
        if r["tranche"] != n:
            continue
        key = r["status"] if r["event"] == "end" else r["event"]
        out[key] = out.get(key, 0) + 1
    return out


def message(kind: str, n: int, state, reason: str | None = None) -> str:
    c = counts(state, n)
    parts = ", ".join(f"{v} {k}" for k, v in sorted(c.items())) or "no runs"
    head = f"Phase 12 tranche {n} {kind}" + (f" ({reason})" if reason else "")
    return f"{head}: {parts}; ${spend(state, n):.2f} this tranche, ${spend(state):.2f} in all."


def progress_interval() -> float:
    """PROGRESS_S; a proof's PHASE12_FAKE may shorten it ("progress_s"), never lengthen it."""
    return min(float(FAKE.get("progress_s") or PROGRESS_S), PROGRESS_S) if FAKE else PROGRESS_S


def tranche_codes(n: int, the_set, state) -> list[str]:
    """The tranche's own questions: ten, or for the repeats 7, 7 or 6."""
    if n <= TRANCHES:
        return next(t["codes"] for t in the_set["tranches"] if t["tranche"] == n)
    return repeat_codes(the_set, status_of(state), n)


def progress_message(n: int, the_set, state, in_s: float, run_s: float | None = None) -> str:
    """P12-A_08: counts, cost and time only; never an arm, a question, a finding or a figure. Q: the
    place, among the tranche's questions, of the one its last run started was on (0 before any)."""
    codes = tranche_codes(n, the_set, state)
    begun = [r["code"] for r in state if r["event"] == "start" and r.get("tranche") == n]
    q = codes.index(begun[-1]) + 1 if begun and begun[-1] in codes else 0
    done = [r for r in status_of(state).values()
            if r.get("tranche") == n and r["event"] in ("end", "interrupted")]
    failed = sum(1 for r in done if r["event"] == "interrupted" or r["status"] != "complete")
    m = int(in_s // 60)
    text = (f"Phase 12 tranche {n} progress: question {q} of {len(codes)}; {len(done)} runs done, "
            f"{failed} failed; ${spend(state, n):.2f} this tranche, ${spend(state):.2f} in all; "
            f"{m // 60} h {m % 60} min in")
    if run_s is not None:
        text += f"; this run {int(run_s // 60)} min"
    return text + "."


def notify(kind: str, n: int, reason: str | None, say) -> None:
    state = read_state()
    cls = push(message(kind, n, state, reason))
    append({"event": "push", "invocation": os.environ.get("PHASE12_INVOCATION"), "tranche": n,
            "message": kind, "class": cls})
    say(f"push {kind}: {cls}" + (" (no NTFY_TOPIC in .env: no message sent)" if cls == "no_topic" else ""))


# ---------------------------------------------------------------- how to go on

def run_command(n: int, cap: float | None = None) -> str:
    return f"bash scripts/phase12.sh run {n}" + (f" --tranche-cap {cap:g}" if cap is not None else "")


def go_on(reason: str, n: int, cap: float, detail: str = "") -> str:
    """A stop's last line: what to do, and the exact command."""
    again = run_command(n, cap if cap != CAP_TRANCHE else None)
    if reason == "spend_cap_all":
        return f"the study's ${CAP_ALL:.0f} cap is reached and does not move: the study ends here"
    if reason == "spend_cap_tranche":
        if cap >= CAP_TRANCHE_MAX:
            return (f"this tranche has reached ${CAP_TRANCHE_MAX:.0f}, the most --tranche-cap allows: "
                    "it does not go on")
        return f"to go on, with this tranche's cap raised: {run_command(n, CAP_TRANCHE_MAX)}"
    if reason == "earlier_unfinished":  # detail: "tranche K is not finished"
        k = int(detail.split()[1])
        return f"to go on: finish tranche {k} first: {run_command(k)}"
    first = {"hash_changed": "put the changed file back, then",
             "tree_not_clean": "restore or commit the changed files, then",
             "head_moved": "go back to the freeze commit, then",
             "not_on_mains": "plug the laptop in, then",
             "unreachable": "when the network is back",
             "locked": "when the other runner has ended",
             "check_failed": "fix what run_deliberation --check says, then",
             "not_frozen": "freeze first (bash scripts/phase12.sh freeze), then"}.get(reason, "to go on")
    return f"{first}: {again}"


def interrupted_records(state: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each run that started and never ended: its interrupted record, its id and cost from its log
    and its own events."""
    out = []
    for i, r in started(state).items():
        if i in status_of(state):
            continue
        log = ROOT / r["log"]
        found = RUN_ID.findall(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else []
        read = read_run(found[-1]) if found else {"cost_usd": 0.0}
        out.append({"event": "interrupted", "tranche": r["tranche"], "item": i, "arm": r["arm"],
                    "code": r["code"], "run_id": found[-1] if found else None,
                    "cost_usd": read["cost_usd"], "why": "started and never ended"})
    return out


def check_cap(cap: float | None) -> float:
    """--tranche-cap: above CAP_TRANCHE and at most CAP_TRANCHE_MAX; None is CAP_TRANCHE."""
    if cap is None:
        return CAP_TRANCHE
    if not CAP_TRANCHE < cap <= CAP_TRANCHE_MAX:
        raise Refused("bad_tranche_cap", f"--tranche-cap must be above {CAP_TRANCHE:g} and at most "
                                         f"{CAP_TRANCHE_MAX:g}, not {cap:g}")
    return cap


def spend_stop(state: list[dict[str, Any]], n: int, cap: float) -> str | None:
    if spend(state) >= CAP_ALL:
        return "spend_cap_all"
    if spend(state, n) >= cap:
        return "spend_cap_tranche"
    return None


def preflight_only(n: int, cap_arg: float | None) -> int:
    """`preflight N`: every check run N makes before its first run, and the spend caps, on the state as
    run N would see it. One state line, its own; no run, no message."""
    try:
        if not 1 <= n <= LAST:
            raise Refused("no_such_tranche", f"no tranche {n} (1 to {LAST})")
        cap = check_cap(cap_arg)
        the_set = json.loads(SET_FILE.read_text(encoding="utf-8"))
        lock = Lock()  # noqa: F841 — refused if a runner holds it; released when this ends
        state = read_state()
        state = state + interrupted_records(state)
        preflight(n, the_set, state)
        reason = spend_stop(state, n, cap)
        if reason:
            raise Refused(reason, f"${spend(state, n):.2f} this tranche, ${spend(state):.2f} in all")
    except Refused as refusal:
        append({"event": "preflight", "tranche": n, "result": refusal.reason, "detail": refusal.detail})
        print(f"preflight {n}: refused: {refusal.reason}" + (f" ({refusal.detail})" if refusal.detail else ""))
        if refusal.reason not in ("no_such_tranche", "bad_tranche_cap"):
            print(go_on(refusal.reason, n, check_cap(cap_arg) if refusal.reason != "bad_tranche_cap"
                        else CAP_TRANCHE, refusal.detail))
        return 1
    append({"event": "preflight", "tranche": n, "result": "ok", "tranche_cap_usd": cap})
    print(f"preflight {n}: every check passes · ${spend(state, n):.2f} of ${cap:g} this tranche, "
          f"${spend(state):.2f} of ${CAP_ALL:.0f} in all")
    print(f"next: {run_command(n, cap if cap != CAP_TRANCHE else None)}")
    return 0


# ---------------------------------------------------------------- one tranche

def sleep_gap(wall_s: float, mono_s: float) -> float | None:
    """The seconds the wall clock ran ahead of the monotonic one (which stops while the laptop
    sleeps), when that is more than SLEEP_GAP_S; else None."""
    gap = wall_s - mono_s
    return round(gap, 1) if gap > SLEEP_GAP_S else None

class Runner:
    def __init__(self, n: int, cap: float | None = None):
        self.n, self.cap_arg, self.stop_asked, self.child = n, cap, 0, None
        self.since = 0  # the first state line of this invocation: failures in a row count from it
        self.t0 = time.monotonic()  # P12-A_08: the progress message's clock, from this invocation's start
        self.ticks, self.pending, self.the_set = 0, None, None
        DIR.mkdir(parents=True, exist_ok=True)
        self.log = RUNNER_LOG.open("a", encoding="utf-8")

    def say(self, text: str) -> None:
        print(text, flush=True)
        self.log.write(f"{now()} {text}\n")
        self.log.flush()

    def tick(self, run_started: float | None = None) -> None:
        """P12-A_08: a progress message at each PROGRESS interval of this invocation, one after a gap, not
        several. Its push runs on a thread; its state line is written here, once the push has returned."""
        self.collect()
        due = int((time.monotonic() - self.t0) // progress_interval())
        if due <= self.ticks or self.pending is not None or self.the_set is None:
            return
        self.ticks = due
        now_s = time.monotonic()
        text = progress_message(self.n, self.the_set, read_state(), now_s - self.t0,
                                None if run_started is None else now_s - run_started)
        box: dict[str, str] = {}
        thread = threading.Thread(target=lambda: box.update(cls=push(text)), daemon=True)
        thread.start()
        self.pending = (thread, box, due)

    def collect(self, wait: bool = False) -> None:
        """The progress push's state line, once it has returned (with `wait`, for at most its timeout)."""
        if self.pending is None:
            return
        thread, box, due = self.pending
        if wait:
            thread.join(2 * PUSH_TIMEOUT_S)
        if thread.is_alive():
            return
        self.pending = None
        cls = box.get("cls", "push_failed")
        append({"event": "push", "invocation": os.environ.get("PHASE12_INVOCATION"), "tranche": self.n,
                "message": "progress", "tick": due, "class": cls})  # tick: intervals in, when sent
        self.say(f"push progress: {cls}")

    def on_int(self, *_):
        self.stop_asked += 1
        if self.stop_asked == 1:
            self.say("Ctrl-C: the current run will finish, then the tranche stops (again to kill it)")
        elif self.child is not None and self.child.poll() is None:
            self.say("Ctrl-C again: killing the current run")
            try:
                os.killpg(self.child.pid, signal.SIGKILL)
            except OSError:
                pass

    def run_one(self, item: dict[str, Any], the_set) -> dict[str, Any]:
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        log_path = RUNS_DIR / f"T{self.n:02d}-{item['item'].replace(':', '-')}.log"
        argv = command(item, the_set["questions"][item["code"]] if item["arm"] == "host" else None)
        append({"event": "start", **{k: item[k] for k in item}, "log": log_path.relative_to(ROOT).as_posix(),
                "checked": "--checked" in argv})
        wall, mono = time.time(), time.monotonic()
        with log_path.open("w", encoding="utf-8") as log:
            self.child = subprocess.Popen(argv, cwd=REPO, stdin=subprocess.DEVNULL, stdout=log,
                                          stderr=subprocess.STDOUT, start_new_session=True)
            append({"event": "pid", "item": item["item"], "tranche": self.n, "pid": self.child.pid})
            code = waited(self.child, self.tick, mono)  # P12-A_08: the hour is seen while it runs
        self.child = None
        seconds = time.monotonic() - mono
        skew = float((FAKE.get("skew") or {}).get(item["item"], 0)) if FAKE else 0.0  # the proof's sleep
        gap = sleep_gap(time.time() - wall + skew, seconds)
        found = RUN_ID.findall(log_path.read_text(encoding="utf-8", errors="replace"))
        run_id = found[-1] if found else None
        read = read_run(run_id)
        if code < 0 and self.stop_asked >= 2:
            read["status"] = "killed"
        end = {"event": "end", "tranche": self.n, "item": item["item"], "arm": item["arm"],
               "code": item["code"], "run_id": run_id, "exit": code, "seconds": round(seconds, 1),
               **read}
        if gap is not None:
            end["sleep_gap_s"] = gap
        append(end)
        self.say(f"T{self.n} {item['item']:<26} {end['status']:<9} ${end['cost_usd']:.4f} "
                 f"{end['seconds']:.0f}s" + (f" (slept {gap:.0f}s)" if gap is not None else ""))
        return end

    def go(self) -> int:
        n = self.n
        self.since = len(read_state())
        try:
            cap = check_cap(self.cap_arg)
        except Refused as refusal:
            append({"event": "invocation", "invocation": os.environ.get("PHASE12_INVOCATION"),
                    "command": "run", "tranche": n})
            self.say(f"refused: {refusal.detail}")
            return 2
        self.cap = cap
        append({"event": "invocation", "invocation": os.environ.get("PHASE12_INVOCATION"),
                "command": "run", "tranche": n, "tranche_cap_usd": cap})
        self.say(SAY_AT_START)
        if not 1 <= n <= LAST:
            self.say(f"refused: no tranche {n} (1 to {LAST})")
            return 2
        try:
            the_set = json.loads(SET_FILE.read_text(encoding="utf-8"))
            lock = Lock()  # noqa: F841 — held for the life of the process
            for rec in interrupted_records(read_state()):
                append(rec)
                self.say(f"T{rec['tranche']} {rec['item']}: interrupted (never run again)")
            self.the_set = the_set
            preflight(n, the_set, read_state(), tick=self.tick)
        except Refused as refusal:
            self.collect(wait=True)
            append({"event": "stop", "tranche": n, "reason": refusal.reason, "detail": refusal.detail})
            self.say(f"refused: {refusal.reason}" + (f" ({refusal.detail})" if refusal.detail else ""))
            notify("stopped", n, refusal.reason, self.say)
            self.say(go_on(refusal.reason, n, cap, refusal.detail))
            return 1
        caffeinate = subprocess.Popen((FAKE.get("caffeinate") if FAKE else ["caffeinate", "-dims"])
                                      + ["-w", str(os.getpid())],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        signal.signal(signal.SIGINT, self.on_int)
        reason, slept = None, None  # slept: the last run's item, when it recorded a sleep gap
        try:
            while True:
                self.tick()  # P12-A_08: between runs
                state = read_state()
                if self.stop_asked:
                    reason = "stopped_by_owner"
                    break
                reason = spend_stop(state, n, self.cap)
                if reason:
                    break
                if spend(state) >= WARN_AT and not any(r["event"] == "warned" for r in state):
                    append({"event": "warned", "tranche": n, "at_usd": WARN_AT})
                    self.say(f"warning: the study's spend has reached ${WARN_AT:.0f} (stops at ${CAP_ALL:.0f})")
                if failures_in_a_row(state[self.since:]) >= FAILS_IN_A_ROW:
                    reason = "three_failures"
                    break
                try:
                    hashes_hold()
                except Refused:
                    reason = "hash_changed"
                    break
                item, skips = next_item(n, the_set, state)
                for s in skips:
                    append(s)
                    self.say(f"T{n} {s['item']:<26} skipped ({s['why']})")
                if item is None:
                    break
                if slept is not None:  # P12-A_06: the laptop slept, so the full check runs again
                    try:
                        check_passes(self.tick)
                    except Refused:
                        append({"event": "check", "tranche": n, "after_sleep_of": slept, "result": "failed"})
                        reason = "check_failed"
                        break
                    append({"event": "check", "tranche": n, "after_sleep_of": slept, "result": "ok"})
                    self.say(f"T{n} the full check again, after a sleep: ok")
                end = self.run_one(item, the_set)
                slept = item["item"] if end.get("sleep_gap_s") is not None else None
                if end["status"] == "refused":
                    reason = "preflight_refused"
                    break
                if end["status"] == "killed":
                    reason = "stopped_by_owner"
                    break
        finally:
            caffeinate.terminate()
        self.collect(wait=True)  # a progress push still going: its line before the last message's
        state = read_state()
        if reason is None:
            append({"event": "finished", "tranche": n})
            self.say(f"tranche {n} finished · ${spend(state, n):.2f} this tranche · ${spend(state):.2f} in all")
            notify("finished", n, None, self.say)
            return 0
        append({"event": "stop", "tranche": n, "reason": reason})
        self.say(f"tranche {n} stopped: {reason}")
        notify("stopped", n, reason, self.say)
        self.say(go_on(reason, n, self.cap))
        return 1


def after_exit(code: int) -> int:
    """The wrapper's trap: if this invocation sent no "finished" or "stopped" (a progress message does
    not count), stop any run it left behind and send "stopped"."""
    inv = os.environ.get("PHASE12_INVOCATION")
    state = read_state()
    if inv is None or any(r["event"] == "push" and r.get("invocation") == inv
                          and r.get("message") in ENDINGS for r in state):  # P12-A_08: never progress
        return 0
    mine = [r for r in state if r["event"] == "invocation" and r.get("invocation") == inv]
    n = mine[-1]["tranche"] if mine else 0
    pids = {r["item"]: r["pid"] for r in state if r["event"] == "pid"}
    done = status_of(state)
    for i, pid in pids.items():
        if i not in done:
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                pass
    append({"event": "stop", "tranche": n, "reason": "runner_died", "exit": code})
    print(f"the runner ended (exit {code}) without a message: sending stopped")
    notify("stopped", n, "runner_died", print)
    return 0


def status() -> int:
    state = read_state()
    done = status_of(state)
    by_arm: dict[str, dict[str, int]] = {}
    for r in done.values():
        key = r["status"] if r["event"] == "end" else r["event"]
        by_arm.setdefault(r["arm"], {}).setdefault(key, 0)
        by_arm[r["arm"]][key] += 1
    for arm, c in sorted(by_arm.items()):
        print(f"{arm:<12} " + " · ".join(f"{k} {v}" for k, v in sorted(c.items())))
    secs = sum(r.get("seconds") or 0 for r in state if r["event"] == "end")
    print(f"cost ${spend(state):.2f} · run time {secs / 3600:.1f} h")
    if not SET_FILE.exists():
        print("next: python -m scripts.phase12_questions FILE")
        return 0
    the_set = json.loads(SET_FILE.read_text(encoding="utf-8"))
    if not FREEZE_FILE.exists():
        print("next: bash scripts/phase12.sh freeze")
        return 0
    nxt = next((n for n in range(1, LAST + 1) if not tranche_finished(n, the_set, state)), None)
    print("next: the study is finished" if nxt is None else f"next: bash scripts/phase12.sh run {nxt}")
    return 0


def test_push() -> int:
    for kind in ("finished", "stopped", "progress"):
        print(f"{kind}: {push(f'Phase 12 test: a {kind} message. Nothing ran.')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("freeze")
    run = sub.add_parser("run")
    run.add_argument("n", type=int)
    run.add_argument("--tranche-cap", type=float, default=None, dest="tranche_cap")
    pre = sub.add_parser("preflight")
    pre.add_argument("n", type=int)
    pre.add_argument("--tranche-cap", type=float, default=None, dest="tranche_cap")
    sub.add_parser("status")
    sub.add_parser("test-push")
    after = sub.add_parser("after-exit")
    after.add_argument("code", type=int)
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    args = parser.parse_args()
    if FAKE:
        print("PHASE12_FAKE is set: a proof, not the study")
    if args.cmd == "freeze":
        try:
            return freeze()
        except Refused as refusal:
            print(f"refused: {refusal.reason} ({refusal.detail})")
            return 1
    if args.cmd == "run":
        return Runner(args.n, args.tranche_cap).go()
    if args.cmd == "preflight":
        return preflight_only(args.n, args.tranche_cap)
    if args.cmd == "status":
        return status()
    if args.cmd == "test-push":
        return test_push()
    return after_exit(args.code)


def selftest() -> int:
    """The command lines against run_deliberation's own parser; the plan's order. The end-to-end proof
    (a fake child, a fake push endpoint) is the brief's, run from _tmp."""
    import contextlib
    import io
    from scripts.run_deliberation import parse_args
    fails = []
    q = "How should a careful neighbour keep a shared garden?"
    rid = "20261223T120000Z-0123abcd"
    cases = [{"arm": "check"}, {"arm": "host"}, {"arm": "hub", "source": rid},
             {"arm": "collegiate", "source": rid}, {"arm": "adversarial", "source": rid},
             {"arm": "openings", "source": rid}, {"arm": "solo-terra", "source": rid},
             {"arm": "solo-astra", "source": rid}]
    for case in cases:
        argv = arguments(case, q)
        try:
            parse_args(argv)
        except SystemExit:
            fails.append(f"the parser refused {case['arm']}: {argv}")
        if (argv[-1] == "--checked") == (case["arm"] == "check") or argv.count("--checked") > 1:
            fails.append(f"P12-A_06: --checked on {case['arm']}: {argv}")
    for bad in ([q, "--checked"], ["--auto", q, "--checked"], ["--check", "--checked"],
                ["--prepare", "--checked"]):  # P12-A_06: never on a run the caller did not check
        try:
            with contextlib.redirect_stderr(io.StringIO()):  # the parser's usage line, unread
                parse_args(bad)
            fails.append(f"P12-A_06: the parser accepted {bad}")
        except SystemExit:
            pass
    order = {"stance_first": "adversarial", "solo_first": "astra"}
    want = ["adversarial", "openings", "collegiate", "solo-astra", "solo-terra"]
    if ring_arms(order) != want:
        fails.append(f"ring arms {ring_arms(order)}")
    if ring_arms({"stance_first": "collegiate", "solo_first": "terra"}) != [
            "collegiate", "adversarial", "openings", "solo-terra", "solo-astra"]:
        fails.append("ring arms, collegiate first")
    if sleep_gap(500.0, 100.0) != 400.0 or sleep_gap(150.0, 100.0) is not None:
        fails.append("the sleep gap")
    if sum(REPEAT_SPLIT) != REPEATS or len(REPEAT_SPLIT) != LAST - TRANCHES:
        fails.append("the repeats' split")
    # P12-A_04: the tranche cap's bounds, and each stop's way on
    for cap, ok in ((None, CAP_TRANCHE), (10.01, 10.01), (25.0, 25.0)):
        if check_cap(cap) != ok:
            fails.append(f"--tranche-cap {cap}")
    for bad in (10.0, 9.0, 25.01, 90.0):
        try:
            check_cap(bad)
            fails.append(f"--tranche-cap {bad} accepted")
        except Refused:
            pass
    if go_on("spend_cap_tranche", 4, CAP_TRANCHE) != "to go on, with this tranche's cap raised: " \
            "bash scripts/phase12.sh run 4 --tranche-cap 25" or "does not go on" not in \
            go_on("spend_cap_tranche", 4, 25.0) or "run" in go_on("spend_cap_all", 4, 25.0) \
            or not go_on("three_failures", 4, CAP_TRANCHE).endswith("bash scripts/phase12.sh run 4") \
            or not go_on("three_failures", 4, 20.0).endswith("run 4 --tranche-cap 20") \
            or not go_on("earlier_unfinished", 4, CAP_TRANCHE, "tranche 2 is not finished").endswith("run 2"):
        fails.append("a stop's way on")
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "events.jsonl").write_text(
            '{"type": "round_trip", "payload": {"est_cost_usd": 0.25}}\n{"type": "round_tr', encoding="utf-8")
        if read_events(Path(tmp)) != [{"type": "round_trip", "payload": {"est_cost_usd": 0.25}}] \
                or events_cost(read_events(Path(tmp))) != 0.25:
            fails.append("a last line cut short")
    the_set = {"tranches": [{"tranche": 1, "codes": ["A1-01"]}],
               "order": {"A1-01": {"stance_first": "adversarial", "solo_first": "terra"}}}
    state = [{"event": "end", "item": "A1-01:host", "status": "complete", "run_id": "h",
              "decision": {"proceed": True, "topology": "token_ring"}},
             {"event": "end", "item": "A1-01:adversarial", "status": "complete", "run_id": "a",
              "round_1_lost": ["plato"]}]
    item, skips = next_item(1, the_set, state)
    if [x["why"] for x in skips] != ["a figure failed in its round 1"] or item["arm"] != "collegiate":
        fails.append(f"F3: {skips} {item}")
    # P12-A_08: the progress message: its words, its counts, the repeats' own question counts
    if not FAKE and progress_interval() != PROGRESS_S:
        fails.append("the progress interval")
    qs = [f"A1-{i:02d}" for i in range(1, 21)]
    tset = {"tranches": [{"tranche": 1, "codes": qs[:10]}], "repeat_order": qs,
            "order": {c: {"stance_first": "adversarial", "solo_first": "terra"} for c in qs}}
    st = [{"event": "end", "tranche": 1, "item": f"{c}:host", "arm": "host", "code": c, "run_id": c,
           "status": "complete", "cost_usd": 0.5, "decision": {"proceed": True, "topology": "token_ring"}}
          for c in qs[:2]]
    st += [{"event": "start", "tranche": 1, "item": f"{qs[2]}:host", "arm": "host", "code": qs[2]},
           {"event": "end", "tranche": 1, "item": f"{qs[2]}:host", "arm": "host", "code": qs[2],
            "status": "failed", "cost_usd": 0.25}]
    got = progress_message(1, tset, st, 3900.0, 754.0)
    if got != ("Phase 12 tranche 1 progress: question 3 of 10; 3 runs done, 1 failed; $1.25 this tranche, "
               "$1.25 in all; 1 h 5 min in; this run 12 min."):
        fails.append(f"the progress message: {got}")
    if any(w in got.lower() for w in ("host", "hub", "collegiate", "adversarial", "openings", "solo")):
        fails.append(f"an arm in the progress message: {got}")
    rings = [{"event": "end", "tranche": 1, "item": f"{c}:host", "arm": "host", "code": c, "run_id": c,
              "status": "complete", "decision": {"proceed": True, "topology": "token_ring"}} for c in qs]
    for n, t in ((11, 7), (12, 7), (13, 6)):
        if not progress_message(n, tset, rings, 60.0).startswith(
                f"Phase 12 tranche {n} progress: question 0 of {t}; 0 runs done, 0 failed; $0.00 "):
            fails.append(f"the progress message of tranche {n}: {progress_message(n, tset, rings, 60.0)}")
    for f in fails:
        print(f"FAIL  {f}")
    print("SELFTEST PASSED" if not fails else f"SELFTEST FAILED ({len(fails)})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
