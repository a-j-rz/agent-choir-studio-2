"""The in-run pause (Decisions K8, J7): a run stops and waits for the asker, in memory.

    run_work opens the run here at start and closes it at finish, so nothing outlives a run.
    ask_user(trace, kind, payload)  → awaiting_user … (the answer) … user_response → the answer
    respond(run_id, kind, answer, via) → the one way to answer: the terminal, HTTP, a fixed
    script (--scripted-answers), or a probe

A live run holds at most one open slot: what was asked (`clarify`, `correction` or `view`) and a
future for the answer. The slot is cleared in every outcome: answered, timed out, cancelled or
failed. A timeout raises RunAborted("pause_timeout: <kind>"), which run_work records as the run's
abort reason. Nothing here is persisted: state lives within one run, never across runs.
"""

import asyncio
from dataclasses import dataclass, field
import threading
from typing import Any, Literal

from core.config import PAUSE
from core.trace import RunTrace

Kind = Literal["clarify", "correction", "view"]
Via = Literal["terminal", "http", "auto", "scripted"]  # scripted: run_deliberation --scripted-answers


class RunAborted(Exception):
    """A body ends its run as aborted, not failed, with this reason (run_work records it)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class UnknownRun(LookupError):
    """No live run has this id."""


class PauseConflict(Exception):
    """The run is live, but has no open slot of this kind, or it was already answered."""


@dataclass
class _Slot:
    kind: str
    asked: dict[str, Any]
    future: asyncio.Future
    loop: asyncio.AbstractEventLoop
    answered: bool = False


@dataclass
class _Run:
    slot: _Slot | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


_RUNS: dict[str, _Run] = {}


def open_run(run_id: str) -> None:
    """Called by run_work at run start."""
    _RUNS[run_id] = _Run()


def close_run(run_id: str) -> None:
    """Called by run_work at finish, from its `finally`: synchronous, never fails."""
    run = _RUNS.pop(run_id, None)
    if run is not None and run.slot is not None and not run.slot.future.done():
        run.slot.future.cancel()


def open_runs() -> dict[str, str | None]:
    """run id → the kind of its open slot (or None). For probes: empty between runs."""
    return {run_id: (run.slot.kind if run.slot else None) for run_id, run in _RUNS.items()}


ACCEPTS = ({"accept": True}, {"accept": True, "cast": "first"}, {"accept": True, "cast": "alternates"})


def check_answer(kind: str, answer: Any, asked: dict[str, Any] | None = None) -> None:
    """Raises ValueError unless `answer` has the shape `kind` needs. `asked`: what was asked, since the
    alternates can be accepted only where some were offered (P10-J)."""
    if kind == "clarify":
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("a clarify answer is non-empty text")
    elif kind == "correction":
        if answer not in ACCEPTS and not (
                isinstance(answer, dict) and set(answer) == {"correction"}
                and isinstance(answer["correction"], str) and answer["correction"].strip()):
            raise ValueError('a correction answer is {"accept": true}, with "cast": "first" or '
                             '"alternates" if you like, or {"correction": "<text>"}')
        if answer.get("cast") == "alternates" and not (asked or {}).get("alternates"):
            raise ValueError("there are no alternates to ask")
    elif kind == "view":
        if not isinstance(answer, str):
            raise ValueError("a view answer is text, empty to skip")
    else:
        raise ValueError(f"unknown pause kind {kind!r}")


def respond(run_id: str, kind: str, answer: Any, via: Via) -> None:
    """Answer the run's open slot. UnknownRun, PauseConflict or ValueError; never twice.

    Safe from another thread: the future is resolved on the run's own event loop.
    """
    run = _RUNS.get(run_id)
    if run is None:
        raise UnknownRun(f"no live run {run_id!r}")
    with run.lock:
        slot = run.slot
        if slot is None:
            raise PauseConflict(f"run {run_id} is not waiting for an answer")
        if slot.kind != kind:
            raise PauseConflict(f"run {run_id} is waiting for {slot.kind!r}, not {kind!r}")
        if slot.answered:
            raise PauseConflict(f"run {run_id}'s {kind!r} was already answered")
        check_answer(kind, answer, slot.asked)
        slot.answered = True

    def resolve():
        if not slot.future.done():
            slot.future.set_result((answer, via))
    slot.loop.call_soon_threadsafe(resolve)


async def ask_user(trace: RunTrace, kind: Kind, payload: dict[str, Any],
                   timeout_s: float | None = None) -> Any:
    """Emit awaiting_user, wait for respond() or the timeout, emit user_response, return the answer."""
    run = _RUNS.get(trace.run_id)
    if run is None:
        raise RuntimeError(f"run {trace.run_id} is not open: run it through core.runner")
    if run.slot is not None:
        raise RuntimeError(f"run {trace.run_id} already has an open {run.slot.kind!r} slot")
    timeout_s = PAUSE.timeout_s if timeout_s is None else timeout_s
    loop = asyncio.get_running_loop()
    slot = _Slot(kind, payload, loop.create_future(), loop)
    run.slot = slot
    try:
        trace.emit("awaiting_user", "system", {"kind": kind, "asked": payload,
                                               "timeout_s": timeout_s})
        try:
            answer, via = await asyncio.wait_for(slot.future, timeout_s)
        except asyncio.TimeoutError:
            raise RunAborted(f"pause_timeout: {kind}") from None
        trace.emit("user_response", "system", {"kind": kind, "answer": answer, "via": via})
        return answer
    finally:
        # Synchronous: the run may be mid-cancellation. The slot never outlives its question.
        run.slot = None
