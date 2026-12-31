"""RunTrace owns one run's directory: traces/<run_id>/{events.jsonl, raw/, summary.json}.

It also owns the run's live channel: every event, once written, is put on `live` for whoever is
relaying the run to a browser. `finish()` puts `None` there to say the run is over.
"""

import asyncio
import hashlib
import json
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, get_args

from core.config import CALLS, config_snapshot
from core.events import Event, utc_iso
from core.redact import redact_secrets, without_images

TRACES_DIR = Path(__file__).resolve().parent.parent / "traces"

RunStatus = Literal["complete", "failed", "aborted"]
BASELINE_FILE = "baseline.json"
EDITOR_INPUT_FILE = "editor_input.json"
EDITOR_OUTPUT_FILE = "editor_output.json"
EDITOR_AUDIT_FILE = "editor_audit_output.json"  # the split Editor's audit call (6e)
DETECTIVE_INPUT_FILE = "detective_input.json"  # the Detective step's compiled input (6f.5)
DETECTIVE_FILE = "detective.json"  # the Detective's report (6f.5; L13)
CONVERGENCE_FILE = "convergence.json"  # voice convergence (6f.5; L10)
RING_FILE = "ring.json"

# summary.json's own shape version, separate from the event schema (core.events).
# 17: config gains `solo` (the solo arm's models, prices and run caps); annotations gain `solo`
#    ({model, reasoning_effort}) and `openings_of` (a source run id); the `topology` annotation, and
#    run_complete's, may be `solo` or `openings`; run_cap_source may be `solo` (P12-A_01b).
# 16: a refused replay (choir.deliberation.ReplayRefused) is failure class replay_refused, stage
#    preflight, role system, where null, and its stance reason replay_refused; until 16 it was
#    internal_error at stage choir and ended_at_host (R10, P11-A_07).
# 15: annotations gain `stance` (a deliberation or replay run: {chosen, applied, reason,
#    appendix_sha256}); config gains calls.store_responses (P11-A_02).
# 14: the failure annotation gains `where` (null but for our own crash), and an exception that is
#    neither a model call's error nor a named class is class internal_error, its stage read from
#    the traceback, not unknown / other (P11-A; O38). Event payloads and annotations are redacted
#    of key fragments (N8 (2)).
# 13: the config snapshot gains the figure_ring role, and every round_trip event the model and effort it
#    ran with (P10-I).
# 12: config gains calls.busy_retry_waits_s, and calls.retry_wait_s is the wait after a timeout or a
#    connection error only (10d).
# 11: the config snapshot gains the normaliser_confirm role and normalise.confirm_prompt_path
# 10: the config snapshot gains normalise
# 9: annotations gain run_cap_usd and run_cap_source (every run) and fault_injection (a run given
#    --run-cap or --role-timeout); config gains calls.run_cap_usd (8b).
# 8: a failed run's annotations gain `failure` (core.failure.describe_failure); a degraded run's
#    gain `degraded_classes` beside `degraded`; config gains `research` and `intervention` (8a).
# 7: config gains calls.role_timeout_s and oracle.concept_max_words (6b).
# 6: config gains pause (5e: the in-run pause timeout).
# 5: config gains calls (5a: timeout and retry waits).
# 4: annotations (3c). 3: config gains oracle (3b). 2: config nested as {roles, embedding, retrieval} (2e).
# 1: config was {role: ...} flat.
SUMMARY_SCHEMA_VERSION = "17"


def new_run_id(now: datetime) -> str:
    """Time-sortable and unique: 20261112T151400Z-a3f91c07 (UTC second + 8 random hex chars). Until
    P10-J there were four, and two runs of one second could draw the same: old ids still work."""
    return now.strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(4)


class RunTrace:
    def __init__(self, root: Path = TRACES_DIR):
        self.started_at = datetime.now(timezone.utc)
        self._started_clock = time.monotonic()  # for duration: immune to wall-clock jumps
        self.run_id = new_run_id(self.started_at)
        # Taken now, not at finish: the trace records the config this run ran with.
        self._config = config_snapshot()
        self.dir = root / self.run_id
        # exist_ok=False: a run_id collision fails loudly rather than mixing two runs.
        (self.dir / "raw").mkdir(parents=True, exist_ok=False)
        self._events_file = (self.dir / "events.jsonl").open("w", encoding="utf-8")
        self._seq = 0
        self._last_type: str | None = None
        self._finished = False
        self._annotations: dict[str, Any] = {}  # run-level facts a body records for summary.json
        # 8b (D1): spend so far, counted in one place for the whole run (LaneTrace shares it):
        # every round trip's est_cost_usd (core.llm) and every sent search (the Researcher).
        self.spent_usd = 0.0
        # The run's own cap and per-role timeouts: set by run_deliberation's flags through
        # set_run_cap / set_role_timeout; global config is never changed.
        self.run_cap_usd = CALLS.run_cap_usd
        self.role_timeouts: dict[str, float] = {}
        self._annotations.update(run_cap_usd=self.run_cap_usd, run_cap_source="config")
        self._written_once: set[str] = set()  # files a run writes exactly once (baseline, Editor)
        # Unbounded, so put_nowait can never raise QueueFull: emit() must never block or await,
        # because it runs inside `finally` blocks. Nobody reading it (a CLI run) is harmless.
        self.live: asyncio.Queue[Event | None] = asyncio.Queue()

    def emit(
        self,
        type: str,
        role: str,
        payload: dict[str, Any] | None = None,
        round: int | None = None,
        figure: str | None = None,
    ) -> Event:
        """Record an event durably, then hand it back for the caller to send.

        Write + flush happen before the event goes on `live`, so anything the browser sees is
        already in the trace. The payload is redacted first (core.redact, N8 (2)): no key fragment
        reaches the file or the live view, and both hold the same event.
        """
        if self._finished:
            raise RuntimeError(f"run {self.run_id} is finished; cannot emit {type!r}")
        payload = redact_secrets(payload or {})
        self._seq += 1
        event = Event(
            run_id=self.run_id,
            seq=self._seq,
            ts=utc_iso(),
            type=type,
            role=role,
            figure=figure,
            round=round,
            payload=payload,
        )
        self._events_file.write(event.model_dump_json() + "\n")
        self._events_file.flush()  # out of Python's buffer, into the OS: survives a process crash
        self._last_type = type
        self.live.put_nowait(event)  # after the write: the live view never leads the trace
        return event

    def write_raw(self, stem: str, data: Any, figure: str | None = None) -> str:
        """Write a raw payload to raw/<seq>-<stem>.json (or <seq>-<figure>-<stem>.json in a
        figure's lane) and return the file name.

        <seq> is the seq the *next* emitted event will get: write the evidence, then emit the
        event that names it. Do not `await` between the two, or another coroutine could take
        that seq first. Not redacted: a raw file holds a request or response body, which carries
        no key (N8 (2)). A picture in a request is not kept: its hash, size and type are (V2.1).
        """
        if self._finished:
            raise RuntimeError(f"run {self.run_id} is finished; cannot write raw {stem!r}")
        name = f"{self._seq + 1:04d}-{figure + '-' if figure else ''}{stem}.json"
        (self.dir / "raw" / name).write_text(json.dumps(without_images(data), indent=2) + "\n", encoding="utf-8")
        return name

    def add_spend(self, usd: float) -> None:
        """8b (D1): add one round trip's or one search's estimated cost to the run's spend."""
        self.spent_usd += usd

    def set_run_cap(self, usd: float, source: str) -> None:
        """8b (D1): this run's cap, from `source` ("config" or "cli"); recorded in summary.json."""
        self.run_cap_usd = usd
        self._annotations.update(run_cap_usd=usd, run_cap_source=source)

    def set_role_timeout(self, role: str, seconds: float) -> None:
        """8b (§4): this run's request timeout for one role; CALLS is never changed."""
        self.role_timeouts[role] = seconds

    def for_figure(self, figure_id: str, round: int | None = None) -> "LaneTrace":
        """The only trace a figure turn receives: stamps `figure` on every event and raw file, and
        `round` on every event that names none (N8 (1)). A token-ring's rounds 2 on give it; round 1
        and hub-and-spoke do not, so their lane events keep a null round ("no round, in a
        token-ring, is round 1", as the view, the scorecard and the record read it)."""
        return LaneTrace(self, figure_id, round)

    def _write_once(self, name: str, data: bytes) -> tuple[str, str]:
        """Write a run-level file exactly once; return (file name, SHA-256). A second write raises."""
        if self._finished:
            raise RuntimeError(f"run {self.run_id} is finished; cannot write {name}")
        if name in self._written_once:
            raise RuntimeError(f"run {self.run_id} already has {name}; it is written once")
        (self.dir / name).write_bytes(data)
        self._written_once.add(name)
        return name, hashlib.sha256(data).hexdigest()

    def write_baseline(self, obj: Any) -> tuple[str, str]:
        """Write baseline.json once; return (file name, SHA-256). A second call raises."""
        data = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        return self._write_once(BASELINE_FILE, data)

    def write_ring(self, obj: Any) -> tuple[str, str]:
        """Write ring.json once (6b): every turn, notice and stop record; return (name, SHA-256)."""
        data = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        return self._write_once(RING_FILE, data)

    def write_editor_input(self, text: str) -> tuple[str, str]:
        """Write the frozen Editor input, exactly this text, once (Decisions K10)."""
        return self._write_once(EDITOR_INPUT_FILE, text.encode("utf-8"))

    def write_editor_output(self, obj: Any) -> tuple[str, str]:
        """Write what the Editor returned (raw texts, and the parsed output if any), once."""
        data = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        return self._write_once(EDITOR_OUTPUT_FILE, data)

    def write_editor_audit_output(self, data: bytes) -> tuple[str, str]:
        """Write the split Editor's audit output, exactly these bytes, once (6e; Decisions L11)."""
        return self._write_once(EDITOR_AUDIT_FILE, data)

    def write_detective_input(self, data: bytes) -> tuple[str, str]:
        """Write the Detective's compiled input, exactly these bytes, once (6f.5)."""
        return self._write_once(DETECTIVE_INPUT_FILE, data)

    def write_detective(self, data: bytes) -> tuple[str, str]:
        """Write detective.json, exactly these bytes, once (6f.5)."""
        return self._write_once(DETECTIVE_FILE, data)

    def write_convergence(self, data: bytes) -> tuple[str, str]:
        """Write convergence.json, exactly these bytes, once (6f.5)."""
        return self._write_once(CONVERGENCE_FILE, data)

    def annotate(self, key: str, value: Any) -> None:
        """Record a run-level fact (e.g. an experimental condition) for summary.json.

        A key may be set once; a second, different value fails loudly. The value is redacted
        (core.redact, N8 (2)): the failure annotation copies a provider's error text.
        """
        if self._finished:
            raise RuntimeError(f"run {self.run_id} is finished; cannot annotate {key!r}")
        value = redact_secrets(value)
        if key in self._annotations and self._annotations[key] != value:
            raise ValueError(f"annotation {key!r} already set to {self._annotations[key]!r}")
        self._annotations[key] = value

    def finish(self, status: RunStatus) -> None:
        """Close events.jsonl and write summary.json. A second call is a no-op."""
        if self._finished:
            return
        if status not in get_args(RunStatus):
            raise ValueError(f"unknown run status {status!r}")
        self._finished = True
        self._events_file.close()
        ended_at = datetime.now(timezone.utc)
        summary = {
            "schema_version": SUMMARY_SCHEMA_VERSION,
            "run_id": self.run_id,
            "status": status,
            "started_at": utc_iso(self.started_at),
            "ended_at": utc_iso(ended_at),
            "duration_s": round(time.monotonic() - self._started_clock, 3),
            "event_count": self._seq,
            "last_event_type": self._last_type,
            "config": self._config,
            "annotations": self._annotations,
        }
        (self.dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        self.live.put_nowait(None)  # end of stream: the relay stops after the summary exists


class LaneTrace:
    """One figure's view of a RunTrace (Decisions K9): the same seq, the same events.jsonl.

    It exposes only emit and write_raw, each stamping this figure, and emit this lane's round when
    the event names none (null unless the lane was given one). annotate, finish, live and
    write_baseline are deliberately absent: a lane cannot record run-level facts.
    """

    __slots__ = ("_trace", "_figure_id", "_round")

    def __init__(self, trace: RunTrace, figure_id: str, round: int | None = None):
        self._trace = trace
        self._figure_id = figure_id
        self._round = round

    @property
    def figure_id(self) -> str:
        return self._figure_id

    @property
    def run_id(self) -> str:
        return self._trace.run_id

    def emit(self, type: str, role: str, payload: dict[str, Any] | None = None,
             round: int | None = None) -> Event:
        """The explicit round when given, else the lane's."""
        return self._trace.emit(type, role, payload, round=self._round if round is None else round,
                                figure=self._figure_id)

    def write_raw(self, stem: str, data: Any) -> str:
        return self._trace.write_raw(stem, data, figure=self._figure_id)

    # 8b (D1, §4): the run's one spend, cap and timeouts, shared, never the lane's own.
    @property
    def spent_usd(self) -> float:
        return self._trace.spent_usd

    @property
    def run_cap_usd(self) -> float:
        return self._trace.run_cap_usd

    @property
    def role_timeouts(self) -> dict[str, float]:
        return self._trace.role_timeouts

    def add_spend(self, usd: float) -> None:
        self._trace.add_spend(usd)
