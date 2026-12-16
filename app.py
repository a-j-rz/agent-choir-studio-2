import asyncio
from functools import partial
import json
import logging
import os
import re
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, AsyncIterator

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import (FileResponse, HTMLResponse, RedirectResponse, Response,
                               StreamingResponse)
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from choir.deliberation import RUN_ID, deliberation_run
from choir.detective import load_events
from choir.editor import DEFAULT_DETAIL, DetailLevel
from choir.scorecard import build_scorecard
from choir.view import load_names, load_view
from core import pause
from core.events import Event
from core.llm import get_client
from core.runner import relay, stream_run
from core.trace import TRACES_DIR, RunTrace
from demo.live_demo import editor_demo
from host.run import host_run
from retrieval.vectors import get_model, on_model
from scripts.run_deliberation import find_problems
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
    # The readiness check, in the background (10c): the first question need not wait for it, and
    # it leaves the figures in memory. Browsing never waits for it.
    global _stopping
    _stopping = False
    start_check()
    yield
    _stopping = True  # a check still running stops after the figure it is on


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


# Asking a question from the page (Phase 10c). The trace is written before anything hears of it, so a
# live run is a finished run whose file is still growing: the stream below is only a doorbell, and
# the page fetches the view of what is on disk from the same route as ever.

_ready = False  # find_problems found none, once; a failure is never kept
_checking: asyncio.Task | None = None  # the latest check; at most one runs
_checking_since = 0.0
_stopping = False  # the server is shutting down
CHECK_TURN_S = 0.00002
_asking = False  # a run asked from the page is going


def _check() -> list[str]:
    """What would stop a run, [] when nothing would. Runs on the model's owner thread."""
    global _ready
    said: list[str] = []

    def say(line: str) -> None:
        if _stopping:
            raise RuntimeError("the server is stopping")
        said.append(line)
    # A minute of pure Python on this thread: every other thread that so much as touches the disk
    # then queues for the interpreter, 5 ms a time, and the list of runs touches it 100,000 times.
    # Shorter turns while the check runs, so browsing is not held up.
    interval = sys.getswitchinterval()
    sys.setswitchinterval(CHECK_TURN_S)
    try:
        problems = find_problems(say)
    except Exception as error:  # the check itself broke: as good a reason not to start a run
        problems = [f"the check failed: {type(error).__name__}: {error}"]
    finally:
        sys.setswitchinterval(interval)
    if problems is None:  # no embedding model: the last line says why
        problems = said[-1:]
    _ready = not problems
    return problems


def start_check() -> asyncio.Task:
    """The check now running, or a new one when none is."""
    global _checking, _checking_since
    if _checking is None or _checking.done():
        _checking_since = time.monotonic()
        _checking = asyncio.create_task(on_model(_check))
    return _checking


async def not_ready() -> list[str]:
    """Waits for a check already running; shielded, so a caller who leaves does not end it."""
    return [] if _ready else await asyncio.shield(start_check())


@app.get("/ask/ready")
async def ask_ready(wait: bool = True):
    """No model call: what `run_deliberation --check` does before any paid one. wait=false answers
    at once and starts nothing: how long a running check has been going, for the page's clock."""
    if not wait:
        running = not _ready and _checking is not None and not _checking.done()
        return {"ready": _ready,
                "checking_s": round(time.monotonic() - _checking_since, 1) if running else None}
    problems = await not_ready()
    return {"ready": False, "problems": problems} if problems else {"ready": True}


def _ring(event: Event) -> str:
    """There is more. Never the event's payload: the page reads the view instead."""
    return f"data: {json.dumps({'run_id': event.run_id, 'seq': event.seq, 'type': event.type})}\n\n"


async def _rings(question: str, detail: DetailLevel) -> AsyncIterator[str]:
    body = partial(deliberation_run, question=question, condition="A", interactive=True, detail=detail)
    try:
        async for ring in relay(body, "asked from the page", _ring):
            yield ring
    except Exception as error:  # the run failed or gave up waiting: its trace says so already
        log.warning("a run asked from the page did not complete: %s", type(error).__name__)


class Doorbell(StreamingResponse):
    """Holds the one place for a run until the response is over, however it ends: the run done, the
    reader gone, or the stream never begun."""

    async def __call__(self, scope, receive, send) -> None:
        global _asking
        try:
            await super().__call__(scope, receive, send)
        finally:
            _asking = False


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    detail: DetailLevel = DEFAULT_DETAIL  # how much of the deliberation the answer carries


@app.post("/ask")
async def ask(body: AskRequest, sec_fetch_site: Annotated[str | None, Header()] = None):
    """Costs money: one whole deliberation run, interactive (its pauses are answered through
    /run/{run_id}/respond). Closing the stream aborts the run."""
    global _asking
    if sec_fetch_site not in (None, "same-origin"):  # another site, spending through the browser
        raise HTTPException(status_code=403, detail="only this server's own page may ask")
    if _asking:
        raise HTTPException(status_code=409, detail="a run asked from the page is already going")
    _asking = True  # before the first await, so two requests at once cannot both pass
    try:
        problems = await not_ready()
    except BaseException:
        _asking = False
        raise
    if problems:
        _asking = False
        raise HTTPException(status_code=503, detail=problems)
    return Doorbell(_rings(body.question, body.detail), media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache"})


# The deliberation view (Phase 10a). GET only: no route here calls a model, and the one file written
# is the list's index. Plain `def` routes, so FastAPI reads the disk in a worker thread and the
# event loop never waits.

INDEX_FILE = "view_index.json"  # in traces/ (gitignored)
INDEX_VERSION = 2  # raise it when _row's judgement or its fields change: older indexes are rebuilt
ROW_FIELDS = {"run_id", "question", "topology", "status", "arm", "outcome", "cast"}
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
            "outcome": (host.get("triage") or {}).get("outcome"),
            "cast": [c["figure_id"] for c in host.get("chosen") or []]}


@app.get("/view")
def view_page():
    return FileResponse(FRONTEND / "view.html")


@app.get("/view/avatars.js")
def view_avatars():
    return FileResponse(FRONTEND / "avatars.js", media_type="text/javascript")


@app.get("/view/scenes.js")
def view_scenes():
    return FileResponse(FRONTEND / "scenes.js", media_type="text/javascript")


def _roster() -> list[dict[str, str]]:
    return [{"figure_id": f, "name": name} for f, name in load_names().items()]


@app.get("/view/roster")
def view_roster():
    """The figures' names alone, for the first screen: the list below can take minutes."""
    return _roster()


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
    return {"runs": rows, "roster": _roster()}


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


# The About screen (Phase 10). One source each: the maps are the files GitHub Pages serves, the
# README is the repository's. The two older maps get the app's look as they are served.

ROOT = Path(__file__).parent
ABOUT = {  # every path under /about/, and the one file each gives
    "run/": ROOT / "docs" / "run" / "index.html",
    "run/avatars.js": ROOT / "docs" / "run" / "avatars.js",
    "senses/": ROOT / "docs" / "senses" / "index.html",
    "senses/data.json": ROOT / "docs" / "senses" / "data.json",
    "works/": ROOT / "docs" / "works" / "index.html",
    "works/data.json": ROOT / "docs" / "works" / "data.json",
    "readme": FRONTEND / "about" / "readme.html",
    "README.md": ROOT / "README.md",
    "skin.css": FRONTEND / "about" / "skin.css",
    "skin.js": FRONTEND / "about" / "skin.js",
    **{f"lib/{name}": FRONTEND / "about" / "lib" / name for name in (
        "marked.min.js", "mermaid.min.js", "LICENSE-marked.txt", "LICENSE-mermaid.txt")},
}
SKINNED = ("senses/", "works/")
ABOUT_TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
               ".json": "application/json", ".md": "text/markdown", ".txt": "text/plain"}
ABOUT_HEADERS = {"Content-Security-Policy": "default-src 'self' 'unsafe-inline'; "
                                            "img-src 'self' data:; frame-ancestors 'self'"}
SKIN = ('<link rel="stylesheet" href="/about/skin.css"><script src="/view/avatars.js"></script>'
        '<script src="/view/scenes.js"></script><script src="/about/skin.js"></script>')


def skinned(page: str) -> str:
    """A map in the app's look: its links to other hosts' fonts out, the skin in before </body>.
    Raises when there is not exactly one place for it: a page is never served half dressed."""
    if page.count("</body>") != 1:
        raise ValueError(f"{page.count('</body>')} places for the skin; exactly 1 required")
    page = re.sub(r"<link\b[^>]*\bhref=\"(?:https?:)?//[^>]*>\n?", "", page)
    return page.replace("</body>", SKIN + "</body>")


@app.get("/about/{path:path}")
def about(path: str, request: Request) -> Response:
    """`path` is only ever looked up in ABOUT, never made into a file's name."""
    if f"{path}/" in ABOUT:
        query = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse(f"/about/{path}/{query}", headers=ABOUT_HEADERS)
    if path not in ABOUT:
        raise HTTPException(status_code=404, detail="no such page")
    file = ABOUT[path]
    if path not in SKINNED:
        return FileResponse(file, media_type=ABOUT_TYPES[file.suffix], headers=ABOUT_HEADERS)
    try:
        return HTMLResponse(skinned(file.read_text(encoding="utf-8")), headers=ABOUT_HEADERS)
    except ValueError as error:
        log.error("/about/%s is not served: %s", path, error)
        raise HTTPException(status_code=500, detail=f"this map cannot be shown: {error}") from None
