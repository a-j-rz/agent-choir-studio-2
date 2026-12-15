import asyncio
from functools import partial
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from choir.deliberation import RUN_ID
from choir.detective import load_events
from choir.scorecard import build_scorecard
from choir.view import load_names, load_view
from core import pause
from core.llm import get_client
from core.runner import stream_run
from core.trace import TRACES_DIR, RunTrace
from demo.live_demo import editor_demo
from host.run import host_run
from retrieval.vectors import get_model, on_model
from scripts.run_report import finished_runs, liveness, render

log = logging.getLogger("uvicorn.error")  # uvicorn's own logger, so the line shows in its output


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once at server start, before any request: do the client's one-off blocking setup
    here, so it never stalls the event loop inside a run. No network call is made."""
    t0 = time.monotonic()
    get_client()
    log.info("OpenAI client created at startup in %.0f ms", (time.monotonic() - t0) * 1000)
    # The embedding model once, at startup (Decisions K9): a run then only fetches it.
    t0 = time.monotonic()
    await on_model(get_model)
    log.info("embedding model loaded at startup in %.0f ms", (time.monotonic() - t0) * 1000)
    yield


app = FastAPI(title="Agent Choir Studio V2", lifespan=lifespan)

FRONTEND = Path(__file__).parent / "frontend"


async def fake_body(trace: RunTrace) -> dict[str, Any]:
    """The free test run: three timed test events, no model calls."""
    for step in range(1, 4):
        await asyncio.sleep(1)
        trace.emit("test_event", "system", {"step": step})
    return {"note": "done"}


def sse(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(events, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/stream")
def stream():
    return sse(stream_run(fake_body, "skeleton run"))


@app.get("/stream/live")
def stream_live():
    """Costs money: one real call_model() run (demo fixture, ~2 model calls)."""
    return sse(stream_run(editor_demo, "live demo: editor, fake corpus"))


class HostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)


@app.post("/run/host")
def run_host(body: HostRequest):
    """Costs money: up to three Host calls (triage; then scoring and cast on proceed). POST, so
    a prefetch or link preview cannot fire it."""
    return sse(stream_run(partial(host_run, question=body.question), "host run (4c)"))


class RespondRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    answer: Any


@app.post("/run/{run_id}/respond")
def respond(run_id: str, body: RespondRequest):
    """Answer a live run's pause (Decisions K8): 404 no such live run; 409 not waiting for this
    kind, or already answered; 422 an answer of the wrong shape. No model call here."""
    try:
        pause.respond(run_id, body.kind, body.answer, via="http")
    except pause.UnknownRun as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except pause.PauseConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return {"status": "accepted", "run_id": run_id, "kind": body.kind}


# The deliberation view (Phase 10a). GET only: no route here calls a model, and the one file written
# is the list's index. Plain `def` routes, so FastAPI reads the disk in a worker thread and the
# event loop never waits.

INDEX_FILE = "view_index.json"  # in traces/ (gitignored)
INDEX_VERSION = 1  # raise it when _row's judgement or its fields change: older indexes are rebuilt
ROW_FIELDS = {"run_id", "question", "topology", "status", "arm", "outcome"}
_listed: dict[str, dict[str, Any] | None] = {}  # finished run → its row, or None when not listed
_listing = Lock()  # two first requests at once: one reads every trace, the other waits for it


def _read_index() -> dict[str, dict[str, Any] | None]:
    """The saved verdicts. Empty when the index is missing, corrupt or of another version: the
    list is then judged afresh, never refused."""
    try:
        index = json.loads((TRACES_DIR / INDEX_FILE).read_text(encoding="utf-8"))
        if index["version"] != INDEX_VERSION or any(set(r) != ROW_FIELDS for r in index["listed"]):
            return {}
        return {**dict.fromkeys(index["not_listed"]), **{r["run_id"]: r for r in index["listed"]}}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _write_index() -> None:
    """Whole or not at all: a temporary file beside it, then a replace."""
    temporary = TRACES_DIR / f"{INDEX_FILE}.{os.getpid()}.tmp"
    try:
        temporary.write_text(json.dumps({
            "version": INDEX_VERSION, "listed": [r for r in _listed.values() if r is not None],
            "not_listed": [i for i, r in _listed.items() if r is None]}) + "\n", encoding="utf-8")
        os.replace(temporary, TRACES_DIR / INDEX_FILE)
    except OSError as error:  # the list is still right; only the next start is slow
        log.warning("the view's index was not saved: %r", error)


def _row(run_dir: Path) -> dict[str, Any] | None:
    """A run's line in the list, or None: only a live run (liveness reads its raw files) that
    reached the Host is a deliberation. One that failed there is listed, with its status."""
    if not RUN_ID.fullmatch(run_dir.name) or liveness(run_dir) != "live":
        return None
    if not any(e["type"] == "host_bound" for e in load_events(run_dir)):
        return None
    view = load_view(run_dir)["view"]
    host = view["host"] or {}
    return {"run_id": run_dir.name, "question": host.get("asked"), "topology": host.get("topology"),
            "status": view["run"]["status"], "arm": view["run"]["arm"],
            "outcome": (host.get("triage") or {}).get("outcome")}


@app.get("/view")
def view_page():
    return FileResponse(FRONTEND / "view.html")


@app.get("/view/avatars.js")
def view_avatars():
    return FileResponse(FRONTEND / "avatars.js", media_type="text/javascript")


@app.get("/view/runs")
def view_runs():
    """Finished live deliberations, newest first, and the roster. A finished run never changes, so
    each is judged once and its verdict saved; an unfinished one is never judged."""
    with _listing:
        if not _listed:
            _listed.update(_read_index())
        runs = finished_runs(TRACES_DIR)
        gone = _listed.keys() - {d.name for d in runs}
        for run_id in gone:
            del _listed[run_id]
        new = [d for d in runs if d.name not in _listed]
        for d in new:
            _listed[d.name] = _row(d)
        if gone or new:
            _write_index()
        rows = [row for d in runs if (row := _listed[d.name]) is not None]
    return {"runs": rows,
            "roster": [{"figure_id": f, "name": name} for f, name in load_names().items()]}


def _run_dir(run_id: str) -> Path:
    if not RUN_ID.fullmatch(run_id):  # before any path is built from it
        raise HTTPException(status_code=404, detail="no such run")
    run_dir = TRACES_DIR / run_id
    if not (run_dir / "events.jsonl").is_file():
        raise HTTPException(status_code=404, detail="no such run")
    return run_dir


@app.get("/view/runs/{run_id}")
def view_run(run_id: str, upto: int | None = None):
    run_dir = _run_dir(run_id)
    try:
        return load_view(run_dir, upto)
    except ValueError:
        raise HTTPException(status_code=422, detail="no event with this seq") from None


REPORT_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                             "script-src 'unsafe-inline'; frame-ancestors 'self'"}
NO_REPORT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>No report</title>
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;margin:24px}</style>
</head><body><p>The report cannot be drawn for this run: its records do not fit the scorecard.</p>
</body></html>
"""


@app.get("/view/runs/{run_id}/report")
def view_report(run_id: str):
    """The run report, for the view's frame: rendered on request, written nowhere."""
    run_dir = _run_dir(run_id)
    if not (run_dir / "summary.json").is_file():
        raise HTTPException(status_code=409, detail="the run has not finished")
    try:
        page = render(build_scorecard(run_dir), embedded=True)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:  # InputMismatch is one
        log.warning("no report for %s: %s", run_id, type(error).__name__)
        page = NO_REPORT
    return HTMLResponse(page, headers=REPORT_HEADERS)
