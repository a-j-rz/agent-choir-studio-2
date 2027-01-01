import asyncio
import base64
import binascii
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
from typing import Annotated, Any, AsyncIterator, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import (FileResponse, HTMLResponse, RedirectResponse, Response,
                               StreamingResponse)
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from choir.deliberation import RUN_ID, deliberation_run
from choir.describer import DescriberRefused, chosen, described, describer_run, likely_usd, taken_back
from choir.describer import configured as describer_configured
from choir.detective import load_events
from choir.editor import DEFAULT_DETAIL, DetailLevel
from choir.figure_turn import DEFAULT_STANCE, Stance
from choir.record import document_record
from choir.scorecard import build_scorecard
from choir.view import load_names, load_view, sort_years, stance_of
from choir.writer import WriterRefused, configured, latest_draft, load_source, to_put_in, writer_run
from choir.writer_asks import asking_run, latest_asking, load_asking, to_write
from core import pause
from core.events import Event
from core.llm import get_client
from core.runner import relay
from core.trace import TRACES_DIR
from document.carry import DETAIL, OTHER_LENGTH, DocumentPromptRefused, Held, check_frozen, frozen, load, with_pictures
from retrieval.vectors import get_model, on_model
from scripts.run_deliberation import find_problems
from scripts.run_pdf import render_pdf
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


@app.get("/")
def index():
    return RedirectResponse("/view")


@app.get("/health")
def health():
    return {"status": "ok"}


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


# What may cost money, or read a file: this server's own page only, and a body only so big (V2.1). Both are
# settled here, before a route sees the request, and the size while it arrives, not after.

MAX_FILE_BYTES = 20 * 1024 * 1024  # document.read's own; that module opens the document libraries, so not here
FILE_TOO_BIG = "This file is over 20 MB. Make the pictures smaller, or take them out, and try again."
MAX_FILE_BASE64 = (MAX_FILE_BYTES + 2) // 3 * 4


def page_only(most: int) -> type[APIRoute]:
    class PageOnly(APIRoute):
        def get_route_handler(self):
            handle = super().get_route_handler()

            async def limited(request: Request) -> Response:
                if request.headers.get("sec-fetch-site") not in (None, "same-origin"):  # another site's page
                    raise HTTPException(status_code=403, detail="only this server's own page may ask")
                size = 0

                async def receive():
                    nonlocal size
                    message = await request.receive()
                    size += len(message.get("body", b""))
                    if size > most:
                        raise HTTPException(status_code=413, detail=FILE_TOO_BIG)
                    return message
                return await handle(Request(request.scope, receive))
            return limited
    return PageOnly


files = APIRouter(route_class=page_only(MAX_FILE_BYTES))
asks = APIRouter(route_class=page_only(MAX_FILE_BASE64 + 64 * 1024))  # the question and the rest, beside the file


async def read_held(data: bytes) -> Held:
    """The document, or a 422 with the reader's own sentence. Kept nowhere but where the caller puts it."""
    from document.read import DocumentRefused
    try:
        return await asyncio.to_thread(load, data)
    except DocumentRefused as refusal:
        raise HTTPException(status_code=422, detail=str(refusal)) from None


@files.post("/document/read")
async def document_read(request: Request):
    """What the page shows of a file before anything is asked: its parts, what couldn't be read, and its pictures, with
    what each may cost to describe. No model call, nothing written, nothing kept: /ask is given the file again."""
    from document.pictures import because, different, find
    from document.read import labelled, part_words, title_of
    data = await request.body()
    record, given, _ = await read_held(data)
    labels = labelled(record)
    found = await asyncio.to_thread(find, data)
    return {"format": record.format, "words": record.words, "not_read": given.not_read, "parts": [
        {"id": p.id, "title": labels.get(p.id) or title_of(p), "depth": len(p.under), "words": part_words(p)} for p in record.parts],
        "pictures": [{"ids": ids, "aside": p.aside, "likely_usd": likely_usd(p)} for p, ids in different(found)],
        "pictures_unread": because([{"count": p.count, "why": p.why} for p in found])}


@files.post("/document/pictures/small")
async def small_pictures(request: Request):
    """Each picture as the document's page shows it, small, by the id of its first place: for the asker to check a
    description against. From the file, and kept nowhere."""
    from document.pictures import Unreadable, different, find, small
    from document.read import DocumentRefused

    def drawn(data: bytes) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        for picture, ids in different(find(data)):
            try:
                out[ids[0]] = f"data:image/jpeg;base64,{base64.b64encode(small(picture)).decode()}"
            except Unreadable:
                out[ids[0]] = None
        return out
    try:
        return Response(json.dumps(await asyncio.to_thread(drawn, await request.body())), media_type="application/json",
                        headers={"Cache-Control": "no-store"})
    except DocumentRefused as refusal:
        raise HTTPException(status_code=422, detail=str(refusal)) from None


class PicturesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: str  # as AskRequest's
    pictures: list[str] | None = None  # their ids, where not the usual ones


def _picture_ring(event: Event) -> str:
    """As _ring, and for a picture that is done its places: ids such as S10.p1, never a word of what was said."""
    if event.type not in ("picture_described", "picture_unread"):
        return _ring(event)
    return f"data: {json.dumps({'run_id': event.run_id, 'seq': event.seq, 'type': event.type, 'ids': event.payload['ids']})}\n\n"


async def _describes(found, asked) -> AsyncIterator[str]:
    try:
        async for ring in relay(partial(describer_run, found=found, asked=asked), "asked from the page: a document's pictures",
                                _picture_ring, configure=describer_configured):
            yield ring
    except Exception as error:  # its own trace says so already
        log.warning("pictures asked from the page were not all described: %s", type(error).__name__)


@asks.post("/document/pictures")
async def describe_pictures(body: PicturesRequest):
    """Costs money: one model call for each picture, in a run of its own, before any question. Closing the stream
    aborts it. The descriptions are read at the GET below, never from the stream."""
    global _asking
    from document.pictures import find
    from document.read import DocumentRefused
    if _asking:
        raise HTTPException(status_code=409, detail="a run asked from the page is already going")
    _asking = True
    try:
        try:
            frozen("document_picture.md")
            found = await asyncio.to_thread(find, _bytes(body.document))
            asked = chosen(found, body.pictures)
        except (DocumentRefused, DocumentPromptRefused, DescriberRefused) as refusal:
            raise HTTPException(status_code=422, detail=str(refusal)) from None
    except BaseException:
        _asking = False
        raise
    return Doorbell(_describes(found, asked), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/document/pictures/{run_id}")
def described_pictures(run_id: str):
    """What that run has described so far, from its trace."""
    try:
        return described(_run_dir(run_id))
    except DescriberRefused as refusal:
        raise HTTPException(status_code=404, detail=str(refusal)) from None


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


async def _rings(question: str, detail: DetailLevel, stance: Stance = DEFAULT_STANCE,
                 document: Held | None = None) -> AsyncIterator[str]:
    body = partial(deliberation_run, question=question, condition="A", interactive=True, detail=detail,
                   stance=stance, document=document)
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


class Described(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(pattern=r"^[DS]\d{1,6}\.p\d{1,6}$")]
    text: Annotated[str, StringConstraints(max_length=20_000)]


class DescribedPictures(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: str  # the describer's
    texts: Annotated[list[Described], Field(min_length=1, max_length=2_000)]  # as the asker left them


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    detail: DetailLevel = DEFAULT_DETAIL  # how much of the deliberation the answer carries
    stance: Stance = DEFAULT_STANCE  # P11-A_02: the debate's stance, when the panel takes turns
    document: str | None = None  # V2.1: a .docx or .pptx file's bytes in base64, never its name
    pictures: DescribedPictures | None = None  # what its pictures show, once a model has described them and he has checked


def _bytes(document: str) -> bytes:
    try:
        data = base64.b64decode(document, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="The file did not arrive whole. Add it again.") from None
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail=FILE_TOO_BIG)
    return data


async def _held(document: str | None, pictures: DescribedPictures | None = None) -> Held | None:
    if document is None:
        return None
    from document.read import DocumentRefused
    data = _bytes(document)
    held = await read_held(data)
    if pictures is None:
        return held

    def described_too() -> Held:
        from document.pictures import find
        return with_pictures(held, taken_back(find(data), _run_dir(pictures.run), {p.id: p.text for p in pictures.texts}))
    try:
        return await asyncio.to_thread(described_too)
    except (DescriberRefused, DocumentRefused) as refusal:
        raise HTTPException(status_code=422, detail=str(refusal)) from None


@asks.post("/ask")
async def ask(body: AskRequest):
    """Costs money: one whole deliberation run, interactive (its pauses are answered through
    /run/{run_id}/respond). Closing the stream aborts the run."""
    global _asking
    if body.document is not None and body.detail != DETAIL:
        raise HTTPException(status_code=422, detail=OTHER_LENGTH)
    if body.pictures is not None and body.document is None:
        raise HTTPException(status_code=422, detail="Descriptions of pictures go with the document they are in.")
    if _asking:
        raise HTTPException(status_code=409, detail="a run asked from the page is already going")
    _asking = True  # before the first await, so two requests at once cannot both pass
    try:
        document = await _held(body.document, body.pictures)
        problems = await not_ready()
        if document is not None and not problems:
            try:
                check_frozen()
            except DocumentPromptRefused as refusal:
                problems = [str(refusal)]
    except BaseException:
        _asking = False
        raise
    if problems:
        _asking = False
        raise HTTPException(status_code=503, detail=problems)
    return Doorbell(_rings(body.question, body.detail, body.stance, document), media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache"})


# The deliberation view (Phase 10a). GET only: no route here calls a model, and the one file written
# is the list's index. Plain `def` routes, so FastAPI reads the disk in a worker thread and the
# event loop never waits.

INDEX_FILE = "view_index.json"  # in traces/ (gitignored)
INDEX_VERSION = 3  # raise it when _row's judgement or its fields change: older indexes are rebuilt
ROW_FIELDS = {"run_id", "question", "topology", "status", "arm", "outcome", "cast", "document", "debated"}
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
    events = load_events(run_dir)
    if not any(e["type"] == "host_bound" for e in events):
        return None
    view = load_view(run_dir)["view"]
    host = view["host"] or {}
    return {"run_id": run_dir.name, "question": host.get("asked"),
            # P12-A_01b: a solo or openings run's own, never the Host's token_ring
            "topology": view["run"].get("topology") or host.get("topology"),
            "status": view["run"]["status"], "arm": view["run"]["arm"],
            "document": any(e["type"] == "document_read" for e in events),
            # whether anyone answered another; None where nobody spoke
            "debated": any((t["round"] or 1) > 1 for t in view["turns"]) if view["turns"] else None,
            "outcome": (host.get("triage") or {}).get("outcome"),
            # who sat, which need not be the Host's first choice (P10-J)
            "cast": [c["figure_id"] for c in view["cast"]] if host.get("chosen") else []}


@app.get("/view")
def view_page():
    return FileResponse(FRONTEND / "view.html")


@app.get("/view/avatars.js")
def view_avatars():
    return FileResponse(FRONTEND / "avatars.js", media_type="text/javascript")


@app.get("/view/scenes.js")
def view_scenes():
    return FileResponse(FRONTEND / "scenes.js", media_type="text/javascript")


def _roster() -> list[dict[str, Any]]:
    """In the roster's order; sort_year (P11-A_02) lets the page show the faces in time order."""
    years = sort_years()
    return [{"figure_id": f, "name": name, "sort_year": years[f]} for f, name in load_names().items()]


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


# V2.1: the comments of a run that had a document, new wording for the ones the author ticks, and his own file with it in.

def _document_read(run_dir: Path) -> dict[str, Any] | None:
    return next((e["payload"] for e in load_events(run_dir) if e["type"] == "document_read"), None)


@app.get("/view/runs/{run_id}/comments")
def view_comments(run_id: str):
    """What the page's recommendations show, which is the only place it is shown; the latest draft made for it; and the asking
    behind the newest thing made, for its to-do list."""
    run_dir = _run_dir(run_id)
    if not (run_dir / "summary.json").is_file():
        raise HTTPException(status_code=409, detail="the run has not finished")
    record = document_record(run_dir, load_events(run_dir))
    if record is None:
        raise HTTPException(status_code=404, detail="this run had no document")
    return {**{k: record[k] for k in ("counted", "notes", "counts", "not_read")},
            "format": _document_read(run_dir)["format"], "draft": latest_draft(TRACES_DIR, run_id),
            "asking": latest_asking(TRACES_DIR, run_id)}


class Ticked(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    adds: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[^\r\n]*$")] | None = None


class AskingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: Annotated[list[Ticked], Field(min_length=1)]


class WriteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asking: str  # the run that sorted the comments and asked
    # one for each question, in their order; None or nothing for one that is skipped
    answers: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[^\r\n]*$")] | None] = []


def _writing_ring(event: Event) -> str:
    """As _ring, and for the Writer's progress the place whose change is whole: an id such as D6.3, never a word of it."""
    if event.type != "writer_progress":
        return _ring(event)
    return f"data: {json.dumps({'run_id': event.run_id, 'seq': event.seq, 'type': event.type, **event.payload})}\n\n"


async def _writes(body, note: str) -> AsyncIterator[str]:
    try:
        async for ring in relay(body, note, _writing_ring, configure=configured):
            yield ring
    except Exception as error:  # its own trace says so already
        log.warning("a draft asked from the page did not complete: %s", type(error).__name__)


async def _for_the_writer(run_id: str, prompt: str, made) -> Doorbell:
    """Holds the one place for a run, then starts what `made` gives for the source: (a run body, its note)."""
    global _asking
    run_dir = _run_dir(run_id)
    if _asking:
        raise HTTPException(status_code=409, detail="a run asked from the page is already going")
    _asking = True
    try:
        try:
            frozen(prompt)
            work = made(await asyncio.to_thread(load_source, run_dir))
        except (WriterRefused, DocumentPromptRefused) as refusal:
            raise HTTPException(status_code=422, detail=str(refusal)) from None
    except BaseException:
        _asking = False
        raise
    return Doorbell(_writes(*work), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@asks.post("/view/runs/{run_id}/asking")
async def asking(run_id: str, body: AskingRequest):
    """Costs money: one model call, in a run of its own, which sorts the ticked comments and asks for missing facts. The
    source run is only read. Nothing waits here for the answers: they come back with /write."""
    asked = {n.id: n.adds or None for n in body.notes}

    def made(source):
        if len(asked) < len(body.notes) or not asked.keys() <= source.notes.keys():
            raise WriterRefused("These are not this run's comments. Open the run again.")
        return partial(asking_run, source=source, asked=asked), "asked from the page: what new wording needs"
    return await _for_the_writer(run_id, "document_ask.md", made)


@app.get("/view/runs/{run_id}/asking/{asking_id}")
def view_asking(run_id: str, asking_id: str):
    try:
        return load_asking(_run_dir(asking_id), _run_dir(run_id).name)
    except WriterRefused as refusal:
        raise HTTPException(status_code=404, detail=str(refusal)) from None


@asks.post("/view/runs/{run_id}/write")
async def write(run_id: str, body: WriteRequest):
    """Costs money: one model call, in a run of its own, for what an asking left to rewrite. Which comments, and what was
    typed beside them, are that run's. Closing the stream aborts it."""
    asking_dir = _run_dir(body.asking)

    def made(source):
        asked, answers = to_write(load_asking(asking_dir, run_id), body.answers)
        return partial(writer_run, source=source, asked=asked, answers=answers, asking=body.asking), "asked from the page: new wording"
    return await _for_the_writer(run_id, "document_writer.md", made)


class RedraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: str  # the asker's own file again, in base64, never its name: the server kept none
    draft: str  # the Writer's run
    form: Literal["tracked", "clean"]
    leave_out: list[int] = []  # changes not wanted, by their number in the draft


def _redraft(run_dir: Path, body: RedraftRequest) -> tuple[bytes, dict[str, Any], str]:
    """(the new file, what went in and what didn't, its format). Reads both runs, and writes nothing."""
    from document.read import DocumentRefused
    from document.redraft import check_same, redrafted
    was = _document_read(run_dir)
    if was is None:
        raise HTTPException(status_code=404, detail="this run had no document")
    try:
        data = base64.b64decode(body.document, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="The file did not arrive whole. Pick it again.") from None
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail=FILE_TOO_BIG)
    try:
        changes, when = to_put_in(_run_dir(body.draft), run_dir.name)
        check_same(data, was["file_sha256"], was["text_sha256"])
        wanted = [n for n in range(len(changes)) if n not in body.leave_out]
        made = redrafted(data, [changes[n] for n in wanted], body.form, when)
    except (WriterRefused, DocumentRefused) as refusal:
        raise HTTPException(status_code=422, detail=str(refusal)) from None
    held = [changes[wanted[n]] for n in made.put_in]
    return made.data, {"put_in": [wanted[n] for n in made.put_in], "not_in": [[wanted[n], why] for n, why in made.not_in],
                       "gaps": sum(len(c["gaps"]) for c in held), "facts": sum(len(c["facts"]) for c in held)}, was["format"]


@asks.post("/view/runs/{run_id}/document")
async def redrafted_document(run_id: str, body: RedraftRequest):
    """The asker's own file with the new wording in it. No model call; nothing is written, kept or logged. What went in
    is said in a header, by number and by code, with no word of the document."""
    data, said, kind = await asyncio.to_thread(_redraft, _run_dir(run_id), body)
    office = {"docx": "wordprocessingml.document", "pptx": "presentationml.presentation"}[kind]
    return Response(data, media_type=f"application/vnd.openxmlformats-officedocument.{office}",
                    headers={"X-Redraft": json.dumps(said), "Cache-Control": "no-store"})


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


@app.get("/view/runs/{run_id}/pdf")
def view_pdf(run_id: str):
    """The run as a short PDF, to download. Made on request, written nowhere."""
    run_dir = _run_dir(run_id)
    if not (run_dir / "summary.json").is_file():
        raise HTTPException(status_code=409, detail="The run has not finished, so there is no PDF yet.")
    try:
        data = render_pdf(build_scorecard(run_dir), latest_asking(TRACES_DIR, run_id), stance_of(load_events(run_dir)))
    except Exception as error:  # noqa: BLE001 — whatever it is, the page says so in a sentence, and the log has its kind alone
        log.warning("no PDF for %s: %s", run_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="The PDF could not be made for this run.") from None
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="agent-choir-{run_dir.name}.pdf"', "Cache-Control": "no-store"})


# The About screen (Phase 10). One source each: the maps are the files GitHub Pages serves, the
# README is the repository's, and so are its pictures. The senses and works maps and the architecture
# page get the app's look as they are served.

ROOT = Path(__file__).parent
ABOUT = {  # every path under /about/, and the one file each gives
    "senses/": ROOT / "docs" / "senses" / "index.html",
    "senses/data.json": ROOT / "docs" / "senses" / "data.json",
    "works/": ROOT / "docs" / "works" / "index.html",
    "works/data.json": ROOT / "docs" / "works" / "data.json",
    "built/": ROOT / "docs" / "built" / "index.html",
    "built/data.json": ROOT / "docs" / "built" / "data.json",
    "built/built.svg": ROOT / "docs" / "built" / "built.svg",
    "readme": FRONTEND / "about" / "readme.html",
    "README.md": ROOT / "README.md",
    **{f"docs/{name}": ROOT / "docs" / name for name in (  # the README's pictures, by their own links
        "images/debate.png", "built/built.svg", "images/report.png")},
    "skin.css": FRONTEND / "about" / "skin.css",
    "skin.js": FRONTEND / "about" / "skin.js",
    **{f"lib/{name}": FRONTEND / "about" / "lib" / name for name in (
        "marked.min.js", "mermaid.min.js", "LICENSE-marked.txt", "LICENSE-mermaid.txt")},
}
SKINNED = ("senses/", "works/", "built/")
ABOUT_TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
               ".json": "application/json", ".md": "text/markdown", ".txt": "text/plain",
               ".png": "image/png", ".svg": "image/svg+xml"}
ABOUT_HEADERS = {"Content-Security-Policy": "default-src 'self' 'unsafe-inline'; "
                                            "img-src 'self' data:; frame-ancestors 'self'",
                 "Cache-Control": "no-cache"}  # P12-A_01b (S7): a changed page is fetched again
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


app.include_router(files)
app.include_router(asks)
