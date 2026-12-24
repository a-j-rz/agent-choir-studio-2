"""Phase 12's tranche runner (P12-A_01b, S6): the hundred questions, ten at a time, then the repeats.

    scripts/phase12.sh freeze          seal the study: every input's SHA-256, to heldout/phase12_freeze.json
    scripts/phase12.sh run N           tranche N (1 to 13): its checks, then its runs, one at a time
    scripts/phase12.sh status          counts by arm and state, cost, time, the next command
    scripts/phase12.sh test-push       one "finished" and one "stopped" message; prints each one's class

Run it through scripts/phase12.sh, the wrapper: if this process dies without sending a message, the
wrapper's trap runs `after-exit`, which stops any run it left behind and sends "stopped".

freeze writes the SHA-256 of every prompt file, core/config.py, each roster figure's chunks.jsonl and
compiled Horizon, every pinned dossier (and dossiers/ADOPTED.json), and the question set
(heldout/phase12_set.json, from scripts.phase12_questions), with the commit HEAD is at. It refuses a
tree that is not clean, and any prompt that is not byte for byte the one at the commit the draw recorded.

run N refuses, naming the reason, unless: the freeze's hashes hold; the tracked tree is clean; HEAD
differs from the freeze commit only under docs/ or in the freeze file; the laptop is on mains power
(pmset); api.openai.com and api.exa.ai each answer an HTTPS connection (a TLS handshake: no key, no
request); no other runner holds the lock; every earlier tranche is finished; and
`run_deliberation --check` passes.

Each run is a child process of scripts.run_deliberation, its command line built in command() alone (and
proven against that module's own parser by the self-test). Its output goes to a log under
traces/phase12/runs/, never to this terminal: the findings stay unread until the last tranche. A host
run is answered "No more detail is available." at a clarify. The order, question by question: the Host;
then, for a token-ring, the two stances in the question's drawn order with the openings run straight
after the adversarial one, then the two solos in their drawn order; for hub-and-spoke one replay; for a
Host that ended the run, nothing more. Tranches 11 to 13 are the repeats: the first 20 questions of the
set's repeat order whose Host went to a token-ring, 7, 7 and 6 of them, each given two further runs of
each stance on its existing Host decision (first stance, second, first, second); no solo, no openings.

The state is traces/phase12/state.jsonl, append-only, each line flushed and fsynced: a line before each
run starts, its child's pid, and one when it ends (run id, status, cost, seconds). A restart skips what
ended and marks what started and never ended `interrupted`: nothing is ever run twice, a failure
included. An arm whose source failed is recorded `skipped`, with why.

It stops on: the state's spend reaching $90 in all or $10 in this tranche; three failed runs in a row; a
run refused by its own preflight; a checked hash changing part-way (checked before every run). It warns
once at $75. One Ctrl-C lets the current run finish, then stops; a second kills it. A wall-clock gap of
more than two minutes beyond the monotonic clock (the laptop slept) is recorded beside the run, and the
tranche goes on. caffeinate -dims holds the laptop awake for the runner's life.

Notifications (ntfy): "finished" or "stopped", once per `run`: the tranche, counts, cost and the stop's
reason class; never a question, a figure's words, run content, or a machine or user name. NTFY_TOPIC and
the optional NTFY_TOKEN are read from .env (dotenv_values: never put into this process's environment,
so no child inherits them). Both are secrets: never printed, logged, put in an error, the state file or
a message, nor passed on a command line. With a token the request carries `Authorization: Bearer`;
without, no such header. No topic: it says so and goes on. A push has a 5-second timeout, is tried once,
and never stops or changes a run; a failure is logged by its class alone (401 or 403: push_refused).

PHASE12_FAKE (the offline proof only) names a JSON file that replaces the repository root, the child,
the env file, the ntfy address, the power and network checks and caffeinate. Every state line then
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
FAILS_IN_A_ROW = 3
SLEEP_GAP_S = 120.0
PUSH_TIMEOUT_S = 5.0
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

def read_run(run_id: str | None) -> dict[str, Any]:
    """status, cost and (a host run) the decision, from the run's own folder."""
    if run_id is None:
        return {"status": "refused", "cost_usd": 0.0}
    folder = TRACES / run_id
    try:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        events = [json.loads(l) for l in (folder / "events.jsonl").read_text(encoding="utf-8").splitlines()
                  if l.strip()]
    except (OSError, ValueError):
        return {"status": "failed", "cost_usd": 0.0, "why": "no readable summary"}
    cost = sum(e["payload"].get("est_cost_usd") or 0.0 for e in events
               if e["type"] in ("round_trip", "research_results"))
    failure = (summary.get("annotations") or {}).get("failure") or {}
    status = summary.get("status")
    out = {"status": "refused" if failure.get("class") == "replay_refused"
           else "complete" if status == "complete" else "failed", "cost_usd": round(cost, 8)}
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
    print("commit it, then: scripts/phase12.sh run 1")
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


def check_passes() -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    with (RUNS_DIR / "check.log").open("w", encoding="utf-8") as log:
        code = subprocess.run(command({"arm": "check"}), cwd=REPO, stdin=subprocess.DEVNULL,
                              stdout=log, stderr=subprocess.STDOUT).returncode
    if code != 0:
        raise Refused("check_failed", "run_deliberation --check failed (see traces/phase12/runs/check.log)")


def preflight(n: int, the_set, state) -> None:
    """Every check run N makes before its first run, in order; the first to fail refuses."""
    hashes_hold()
    clean_tree()
    head_matches_freeze()
    on_mains()
    reachable()
    for earlier in range(1, n):
        if not tranche_finished(earlier, the_set, state):
            raise Refused("earlier_unfinished", f"tranche {earlier} is not finished")
    check_passes()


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


def notify(kind: str, n: int, reason: str | None, say) -> None:
    state = read_state()
    cls = push(message(kind, n, state, reason))
    append({"event": "push", "invocation": os.environ.get("PHASE12_INVOCATION"), "tranche": n,
            "message": kind, "class": cls})
    say(f"push {kind}: {cls}" + (" (no NTFY_TOPIC in .env: no message sent)" if cls == "no_topic" else ""))


# ---------------------------------------------------------------- one tranche

def sleep_gap(wall_s: float, mono_s: float) -> float | None:
    """The seconds the wall clock ran ahead of the monotonic one (which stops while the laptop
    sleeps), when that is more than SLEEP_GAP_S; else None."""
    gap = wall_s - mono_s
    return round(gap, 1) if gap > SLEEP_GAP_S else None

class Runner:
    def __init__(self, n: int):
        self.n, self.stop_asked, self.child = n, 0, None
        DIR.mkdir(parents=True, exist_ok=True)
        self.log = RUNNER_LOG.open("a", encoding="utf-8")

    def say(self, text: str) -> None:
        print(text, flush=True)
        self.log.write(f"{now()} {text}\n")
        self.log.flush()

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
        append({"event": "start", **{k: item[k] for k in item}, "log": log_path.relative_to(ROOT).as_posix()})
        wall, mono = time.time(), time.monotonic()
        with log_path.open("w", encoding="utf-8") as log:
            self.child = subprocess.Popen(argv, cwd=REPO, stdin=subprocess.DEVNULL, stdout=log,
                                          stderr=subprocess.STDOUT, start_new_session=True)
            append({"event": "pid", "item": item["item"], "tranche": self.n, "pid": self.child.pid})
            while True:
                try:
                    code = self.child.wait()
                    break
                except InterruptedError:
                    continue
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
        append({"event": "invocation", "invocation": os.environ.get("PHASE12_INVOCATION"),
                "command": "run", "tranche": n})
        self.say(SAY_AT_START)
        if not 1 <= n <= LAST:
            self.say(f"refused: no tranche {n} (1 to {LAST})")
            return 2
        try:
            the_set = json.loads(SET_FILE.read_text(encoding="utf-8"))
            lock = Lock()  # noqa: F841 — held for the life of the process
            state = read_state()
            for i, r in started(state).items():
                if i not in status_of(state):
                    log = ROOT / r["log"]
                    found = RUN_ID.findall(log.read_text(encoding="utf-8", errors="replace")) \
                        if log.exists() else []
                    read = read_run(found[-1]) if found else {"cost_usd": 0.0}
                    append({"event": "interrupted", "tranche": r["tranche"], "item": i, "arm": r["arm"],
                            "code": r["code"], "run_id": found[-1] if found else None,
                            "cost_usd": read["cost_usd"], "why": "started and never ended"})
                    self.say(f"T{r['tranche']} {i}: interrupted (never run again)")
            preflight(n, the_set, read_state())
        except Refused as refusal:
            append({"event": "stop", "tranche": n, "reason": refusal.reason, "detail": refusal.detail})
            self.say(f"refused: {refusal.reason}" + (f" ({refusal.detail})" if refusal.detail else ""))
            notify("stopped", n, refusal.reason, self.say)
            return 1
        caffeinate = subprocess.Popen((FAKE.get("caffeinate") if FAKE else ["caffeinate", "-dims"])
                                      + ["-w", str(os.getpid())],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        signal.signal(signal.SIGINT, self.on_int)
        reason = None
        try:
            while True:
                state = read_state()
                if self.stop_asked:
                    reason = "stopped_by_owner"
                    break
                if spend(state) >= CAP_ALL:
                    reason = "spend_cap_all"
                    break
                if spend(state, n) >= CAP_TRANCHE:
                    reason = "spend_cap_tranche"
                    break
                if spend(state) >= WARN_AT and not any(r["event"] == "warned" for r in state):
                    append({"event": "warned", "tranche": n, "at_usd": WARN_AT})
                    self.say(f"warning: the study's spend has reached ${WARN_AT:.0f} (stops at ${CAP_ALL:.0f})")
                if failures_in_a_row(state) >= FAILS_IN_A_ROW:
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
                end = self.run_one(item, the_set)
                if end["status"] == "refused":
                    reason = "preflight_refused"
                    break
                if end["status"] == "killed":
                    reason = "stopped_by_owner"
                    break
        finally:
            caffeinate.terminate()
        state = read_state()
        if reason is None:
            append({"event": "finished", "tranche": n})
            self.say(f"tranche {n} finished · ${spend(state, n):.2f} this tranche · ${spend(state):.2f} in all")
            notify("finished", n, None, self.say)
            return 0
        append({"event": "stop", "tranche": n, "reason": reason})
        self.say(f"tranche {n} stopped: {reason}")
        notify("stopped", n, reason, self.say)
        return 1


def after_exit(code: int) -> int:
    """The wrapper's trap: if this invocation sent no message, stop any run it left behind and send
    "stopped"."""
    inv = os.environ.get("PHASE12_INVOCATION")
    state = read_state()
    if inv is None or any(r["event"] == "push" and r.get("invocation") == inv for r in state):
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
        print("next: scripts/phase12.sh freeze")
        return 0
    nxt = next((n for n in range(1, LAST + 1) if not tranche_finished(n, the_set, state)), None)
    print("next: the study is finished" if nxt is None else f"next: scripts/phase12.sh run {nxt}")
    return 0


def test_push() -> int:
    for kind in ("finished", "stopped"):
        print(f"{kind}: {push(f'Phase 12 test: a {kind} message. Nothing ran.')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("freeze")
    run = sub.add_parser("run")
    run.add_argument("n", type=int)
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
        return Runner(args.n).go()
    if args.cmd == "status":
        return status()
    if args.cmd == "test-push":
        return test_push()
    return after_exit(args.code)


def selftest() -> int:
    """The command lines against run_deliberation's own parser; the plan's order. The end-to-end proof
    (a fake child, a fake push endpoint) is the brief's, run from _tmp."""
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
    for f in fails:
        print(f"FAIL  {f}")
    print("SELFTEST PASSED" if not fails else f"SELFTEST FAILED ({len(fails)})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
