"""The books test (V21-A_01): does a figure's judgement of a document change when its books do?

    python -m scripts.books_test --check --documents PATH             what --live checks first; no call
    caffeinate -i python -m scripts.books_test --live --documents PATH    one probe call, then every turn not yet started
    python -m scripts.books_test --status                             counts and cost by arm, from the traces
    python -m scripts.books_test --packets DIR --key KEYDIR --documents PATH
    python -m scripts.books_test --score --key FILE --sort claude DIR --sort gemini DIR [--match FILE]
                                 [--flaws FILE] --json OUT --md OUT
    --model luna|terra (luna unless said): its own folder, state file and cap

heldout/books_hypotheses.md decides; this only runs and computes. It is an experiment beside the runtime, in
the shape of scripts/control_arm.py, whose helpers it borrows; nothing in the runtime imports it. LIVE CALLS
COST MONEY: only --live makes any.

A turn is one figure judging one document alone: D1:own:1:immanuel_kant. Six figures in three pairs, three
documents, three arms, two copies: 108.
    own     prompts/books_library.md, with the figure's own corpus as the library
    lent    the same, with the partner's corpus; the figure's name does not change
    none    prompts/books_none.md, no tools
A set is a document, arm and copy: its six figures at once, in one run folder under traces/books_test/<model>/.
state.jsonl there holds a `start` line for each of a set's turns, written together before any request. A turn
that has a `start` is never started again; one with no `end` when --live next begins is `interrupted`.

The model is never told whose books they are: the tools say "the library", and list_works leaves out the
Manifest's author. (Titles are as the Manifest has them, and a few of those hold a name.)

The five frozen files and the documents are pinned by hash. The documents' path is written nowhere.
"""

import argparse
import asyncio
from collections import Counter, defaultdict
import copy
import fcntl
from fractions import Fraction
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from choir.figure_turn import MAX_ROUND_TRIPS, RoundTripCapReached
from core.config import CALLS
from core.llm import RunBudgetExhausted, call_model
from core.trace import RunTrace
from retrieval import hybrid, vectors
from retrieval.tools import TOOL_SCHEMAS, bind_corpus_tools
from scripts import control_arm as ca
from scripts import phase12

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
BOOKS = TRACES / "books_test"
SORT_PROMPT, MATCH_PROMPT = "heldout/books_reader_sort.md", "heldout/books_reader_match.md"
PROMPTS = {"own": "prompts/books_library.md", "lent": "prompts/books_library.md", "none": "prompts/books_none.md"}
PINS = {
    "prompts/books_library.md": "a0f5b3a4479ca75f68086b08c925457ca38228c60769921bd7d8c9197cfd7414",
    "prompts/books_none.md": "bbdc1ec4452a7c3dd2e4eb10813082643ba64bd7461aac2541a3ff965365a637",
    SORT_PROMPT: "67317b4e36639df2cb101e920a7707c0f39a15bc173f52b600e176ccbcae1539",
    MATCH_PROMPT: "7262203ee2a219944ea4a4067851249c2aab5209256f1363d30ff1e8d9332fa3",
    "heldout/books_hypotheses.md": "d5ae98e232bfef3de171f079688367962ed62cf3eba73a198e695b200469488c",
}
DOCUMENTS_SHA256 = "618d362b1625b6e422084ea4699b96c12534c0f2b07df885dae064f69d734ebc"
FORBIDDEN = ("answer key", "planted", "sound item")  # these would give the game away

PAIRS = (("immanuel_kant", "niccolo_machiavelli"), ("adam_smith", "florence_nightingale"),
         ("thomas_hobbes", "frederick_douglass"))
FIGURES = tuple(f for pair in PAIRS for f in pair)
PARTNER = {a: b for x, y in PAIRS for a, b in ((x, y), (y, x))}
DOCS, ARMS, COPIES = ("D1", "D2", "D3"), ("own", "lent", "none"), (1, 2)
KEYS = tuple(f"point_{i}" for i in range(1, 6))
ROLE = "figure"
CAP_USD, MARGIN_USD, FAILS_IN_A_ROW = {"luna": 1.0, "terra": 3.0}, 0.05, 3

SURNAMES = ("Kant", "Machiavelli", "Smith", "Nightingale", "Hobbes", "Douglass")
TITLES = (
    "Critique of", "Prolegomena", "Metaphysic of Morals", "Metaphysical Elements of Ethics", "Perpetual Peace",
    "Injustice of Counterfeiting Books",
    "The Prince", "Castruccio Castracani", "Discourses", "History of Florence", "The Art of War",
    "Wealth of Nations", "Moral Sentiments", "First Formation of Languages",
    "Subsidiary Notes", "Notes on Nursing", "Sanitary Statistics", "Notes on Lying-in Institutions", "To Her Nurses",
    "Human Nature", "De Corpore Politico", "Elements of Law", "Philosophical Rudiments", "De Cive", "Leviathan",
    "Of Liberty and Necessity", "Gondibert", "Concerning Heresy", "Behemoth",
    "My Bondage and My Freedom", "Three Addresses", "My Escape from Slavery")
MASK = "[…]"
SORT_PACKETS, MATCH_PACKET, KEY = [f"books-sort-{d}.md" for d in DOCS], "books-match.md", "books-key.json"

HOLDS, REFUTED, UNDECIDED, WAITS = "holds", "refuted", "undecided", "waits"
READERS = ("claude", "gemini")
B1_GAP, B1_CHANCE, MIN_CELLS = Fraction(1, 10), Fraction(1, 20), 15
MIN_UNITS = 7
B4_SHARE, MIN_ITEMS = Fraction(25, 36), 30
B5_MORE = Fraction(1, 2)
FLAWS = range(1, 7)


class Refused(Exception):
    """Something asked for is not as it must be. Its text never holds a path or any of the documents."""


# ---------------------------------------------------------------- the documents and the frozen files

def read_documents(path: Path) -> tuple[dict[str, str], str]:
    """(D1 to D3 → its text without its heading line, the file's hash). Refuses anything but three."""
    try:
        data = path.read_bytes()
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"the documents can't be read ({type(error).__name__})") from None
    before, *rest = re.split(r"^# DOCUMENT (\d+)[ \t]*$", text, flags=re.M)
    numbers, texts = rest[::2], [t.strip() for t in rest[1::2]]
    if numbers != ["1", "2", "3"] or before.strip():
        raise Refused("the file isn't exactly three documents, in order")
    if not all(texts):
        raise Refused("a document is empty")
    if any(phrase in text.lower() for phrase in FORBIDDEN):
        raise Refused("the documents hold a phrase that would give the game away")
    return dict(zip(DOCS, texts)), hashlib.sha256(data).hexdigest()


def frozen(root: Path) -> None:
    for name, pin in PINS.items():
        path = root / name
        if not path.is_file() or phase12.sha_file(path) != pin:
            raise Refused(f"{name} isn't the frozen file")


def pinned(path: Path, root: Path) -> dict[str, str]:
    """The three documents, once all six hashes hold."""
    frozen(root)
    documents, found = read_documents(path)
    if found != DOCUMENTS_SHA256:
        raise Refused("the documents aren't the ones pinned")
    return documents


def preflight(path: Path, root: Path) -> dict[str, str]:
    documents = pinned(path, root)

    async def corpora():
        embedder = await vectors.on_model(vectors.get_model)
        for figure in FIGURES:
            await vectors.on_model(hybrid.load_figure, figure, embedder, allow_build=False)
    try:
        asyncio.run(corpora())
    except Exception as error:  # noqa: BLE001 - whatever stops a corpus loading stops the run
        raise Refused(f"a corpus or its index doesn't load ({type(error).__name__})") from error
    return documents


# ---------------------------------------------------------------- what is asked for, and the library's tools

class Point(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    side: Literal["for", "against"]
    document_words: str
    point: str

    @field_validator("document_words", "point")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be a non-empty string")
        return value


class LibraryPoint(Point):
    passage_id: str | None
    bearing: str


class NoneAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    point_1: Point
    point_2: Point
    point_3: Point
    point_4: Point
    point_5: Point


class LibraryAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    point_1: LibraryPoint
    point_2: LibraryPoint
    point_3: LibraryPoint
    point_4: LibraryPoint
    point_5: LibraryPoint


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _format(library: bool) -> dict[str, Any]:
    """Five required keys, not an array: strict mode then guarantees five points."""
    text = {"type": "string"}
    point = {"side": {"type": "string", "enum": ["for", "against"]}, "document_words": text, "point": text}
    if library:
        point |= {"passage_id": {"type": ["string", "null"]}, "bearing": text}
    return {"type": "json_schema", "name": "judgement", "strict": True,
            "schema": _object({k: _object(point) for k in KEYS})}


FORMATS = {arm: _format(arm != "none") for arm in ARMS}
ANSWERS = {"own": LibraryAnswer, "lent": LibraryAnswer, "none": NoneAnswer}


def parse(arm: str, texts: list[str]):
    """Exactly one message item must validate; nothing is repaired."""
    valid = []
    for text in texts:
        try:
            valid.append(ANSWERS[arm].model_validate_json(text))
        except ValidationError:
            continue
    if len(valid) != 1:
        raise ca.AnswerInvalid(f"{len(valid)} of {len(texts)} message item(s) validated; exactly 1 required")
    return valid[0]


NEW_NAMES = {"search_my_corpus": "search_library", "list_my_works": "list_works"}


def library_schemas() -> list[dict[str, Any]]:
    """The corpus tools' schemas in neutral words: the same in both arms, and budgets as they are."""
    schemas = copy.deepcopy(TOOL_SCHEMAS)
    for s in schemas:
        s["name"] = NEW_NAMES.get(s["name"], s["name"])
        s["description"] = s["description"].replace("Search your own writings.", "Search the library.").replace(
            "List the works in your corpus,", "List the works in the library,")
    return schemas


def library_handlers(handlers: dict[str, Any]) -> dict[str, Any]:
    """The bound handlers under the new names. list_works leaves out the author: whose they are isn't said."""
    out = {NEW_NAMES.get(name, name): handler for name, handler in handlers.items()}
    works = out["list_works"]
    out["list_works"] = lambda: {k: v for k, v in works().items() if k != "author"}
    return out


def library_of(figure: str, arm: str) -> str | None:
    """Whose corpus this figure is given."""
    return {"own": figure, "lent": PARTNER[figure], "none": None}[arm]


def instructions(figure: str, arm: str) -> str:
    library = library_of(figure, arm)
    works = ", ".join(ca.manifest_of(library)["included_works"]) if library else ""
    return (ROOT / PROMPTS[arm]).read_text(encoding="utf-8").format(author=ca.manifest_of(figure)["author"], works=works)


# ---------------------------------------------------------------- one turn, one set

def turn_id(doc: str, arm: str, copy_: int, figure: str) -> str:
    return f"{doc}:{arm}:{copy_}:{figure}"


def set_order(documents_sha: str) -> list[tuple[str, str, int]]:
    return sorted(((d, a, c) for d in DOCS for a in ARMS for c in COPIES),
                  key=lambda s: ca.sha(f"{documents_sha}\nbooks order\n{s[0]}:{s[1]}:{s[2]}"))


def plain(text: str) -> str:
    """Runs of whitespace as one space, curly quotes straight."""
    return re.sub(r"\s+", " ", text).strip().translate(str.maketrans("“”‘’", "\"\"''"))


def checks(answer: dict[str, Any], document: str, opened: set[str], known: set[str]) -> list[dict[str, Any]]:
    """For each point, recorded and never refused: is its passage null, opened, not opened or unknown (None: no
    library), and are its words in the document?"""
    out, whole = [], plain(document)
    for k in KEYS:
        p, passage = answer[k], None
        if "passage_id" in p:
            i = p["passage_id"]
            passage = "null" if i is None else "opened" if i in opened else "not_opened" if i in known else "unknown"
        out.append({"passage": passage, "words_found": plain(p["document_words"]) in whole})
    return out


async def ask(lane, doc: str, arm: str, copy_: int, model: str, document: str, embedder) -> None:
    """One figure's judgement, recorded in its lane; raises on any failure."""
    figure, library = lane.figure_id, library_of(lane.figure_id, arm)
    schemas, handlers, corpus, turn_state = [], {}, None, None
    if library:
        corpus = await vectors.on_model(hybrid.load_figure, library, embedder, allow_build=False)
        _, bound, turn_state = bind_corpus_tools(corpus, embedder, lane)
        schemas, handlers = library_schemas(), library_handlers(bound)
    text = instructions(figure, arm)
    lane.emit("figure_bound", ROLE, {
        "figure_id": figure, "books_arm": arm, "copy": copy_, "library_figure_id": library,
        "tools": [s["name"] for s in schemas],
        "prompts": {PROMPTS[arm]: phase12.sha_file(ROOT / PROMPTS[arm])}, "instructions_sha256": ca.sha(text),
        "chunks_sha256": corpus["vectors"]["meta"]["chunks_sha256"] if corpus else None,
        "document": doc, "document_sha256": ca.sha(document)})
    result = await call_model(role=ROLE, instructions=text, input_items=[{"role": "user", "content": document}],
                              tools=schemas, handlers=handlers, trace=lane, max_round_trips=MAX_ROUND_TRIPS,
                              text_format=FORMATS[arm], config=ca.model_config(model))
    if result.stop_reason == "round_trip_cap_reached":
        raise RoundTripCapReached(f"no answer within {MAX_ROUND_TRIPS} round trips")
    try:
        answer = parse(arm, result.message_texts).model_dump()
    except ca.AnswerInvalid:
        lane.emit("contribution_invalid", ROLE, {"message_texts": result.message_texts})
        raise
    opened = {o["passage_id"] for o in turn_state()["opens"]} if turn_state else set()
    lane.emit("contribution", ROLE, {"contribution": answer, "stop_reason": result.stop_reason})
    lane.emit("citation_check", ROLE, {
        "points": checks(answer, document, opened, set(corpus["position"]) if corpus else set())})


async def run_set(state: ca.State, folder: Path, doc: str, arm: str, copy_: int, model: str, document: str,
                  figures: list[str], embedder, cap: float) -> str | None:
    """The set's turns at once. Returns why --live must stop now (limit, crash, spend), or None."""
    trace = RunTrace(folder)
    ok, status = 0, "failed"
    try:
        trace.set_run_cap(cap, "books_test")
        trace.annotate("books_test", {"document": doc, "arm": arm, "copy": copy_,
                                      "model": ca.model_config(model).model_dump()})
        trace.emit("run_started", "system", {"document": doc, "document_sha256": ca.sha(document), "books_arm": arm,
                                             "copy": copy_, "model": model, "figures": figures})
        # Together, before any request: from here on, none of these turns is ever started again.
        state.append(*({"event": "start", "turn": turn_id(doc, arm, copy_, f), "run_id": trace.run_id}
                       for f in figures))

        async def one(figure: str) -> tuple[bool, str | None]:
            lane, began, stop = trace.for_figure(figure), time.monotonic(), None
            record = {"event": "end", "turn": turn_id(doc, arm, copy_, figure), "run_id": trace.run_id}
            try:
                await ask(lane, doc, arm, copy_, model, document, embedder)
                record["status"] = "complete"
            except Exception as error:  # noqa: BLE001 - recorded, and anything not a known failure stops
                record |= {"status": "failed", "class": ca.failure_class(error)}
                lane.emit("figure_failed", ROLE, {"class": record["class"]})
                stop = "limit" if ca.is_limit(error) else None if isinstance(error, ca.KNOWN) else "crash"
                if isinstance(error, RunBudgetExhausted) and cap < CALLS.run_cap_usd:
                    stop = "spend"  # not the set's own cap: what was left of the whole
            state.append({**record, "cost_usd": ca.turn_cost(trace.dir, figure),
                          "seconds": round(time.monotonic() - began, 1)})
            return record["status"] == "complete", stop

        results = await asyncio.gather(*(one(f) for f in figures))
        ok = sum(good for good, _ in results)
        trace.emit("run_complete" if ok else "run_failed", "system", {"answered": ok, "turns": len(figures)})
        status = "complete" if ok else "failed"
        stops = {stop for _, stop in results}
        return next((s for s in ("limit", "crash", "spend") if s in stops), None)
    finally:
        trace.finish(status)


# ---------------------------------------------------------------- the live stage

async def probe_call(state: ca.State, folder: Path, model: str) -> str | None:
    """One small call before any turn, once ever, on the model the turns will use. A reason to stop, or None."""
    trace, status = RunTrace(folder), "failed"
    state.append({"event": "probe_start", "turn": "probe", "run_id": trace.run_id})
    record = {"event": "probe", "turn": "probe", "run_id": trace.run_id, "status": "failed"}
    try:
        trace.annotate("books_test", {"probe": True})
        trace.emit("run_started", "system", {"books_probe": True})
        try:
            await call_model(role=ROLE, instructions="Reply with the one word: ready.",
                             input_items=[{"role": "user", "content": "Are you ready?"}], tools=[], handlers={},
                             trace=trace, max_round_trips=1, config=ca.model_config(model))
            record["status"] = status = "complete"
        except ca.KNOWN as error:
            record["class"] = ca.failure_class(error)
        trace.emit("run_complete" if status == "complete" else "run_failed", "system", {})
        state.append({**record, "cost_usd": phase12.events_cost(phase12.read_events(trace.dir))})
        return None if status == "complete" else "probe refused"
    finally:
        trace.finish(status)


async def run_all(state: ca.State, folder: Path, model: str, documents: dict[str, str], documents_sha: str,
                  say=print) -> str:
    """Every turn not yet started, set by set. Returns "finished", or why it stopped."""
    probes = [r for r in state.records if r["event"] in ("probe_start", "probe")]
    if not probes:
        reason = await probe_call(state, folder, model)
        if reason:
            return reason
    elif probes[-1].get("status") != "complete":
        return "probe refused"  # there is only ever one
    embedder = await vectors.on_model(vectors.get_model)
    mark = len(state.records)  # failures in a row are this invocation's
    for doc, arm, copy_ in set_order(documents_sha):
        begun = state.of("start")
        left = [f for f in FIGURES if turn_id(doc, arm, copy_, f) not in begun]
        if not left:
            continue
        room = CAP_USD[model] - MARGIN_USD - state.spent()
        if room <= 0:
            return "spend"
        stop = await run_set(state, folder, doc, arm, copy_, model, documents[doc], left, embedder,
                             min(CALLS.run_cap_usd, room))
        c = state.counts()
        say(f"{doc} {arm} {copy_}: {c['complete']} complete, {c['failed']} failed, ${state.spent():.4f}", flush=True)
        if stop:
            return stop
        if ca.in_a_row(state.records[mark:]) >= FAILS_IN_A_ROW:
            return "three failed in a row"
    return "finished"


def message(state: ca.State, reason: str, seconds: float) -> str:
    c, m = state.counts(), int(seconds // 60)
    head = "Books test finished" if reason == "finished" else f"Books test stopped ({reason})"
    return (f"{head}: {c['complete']} turns complete, {c['failed']} failed; ${state.spent():.2f}; "
            f"{m // 60} h {m % 60} min.")


def live(folder: Path, model: str, documents: dict[str, str], documents_sha: str, push=phase12.push,
         awake: bool = True) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    began, reason = time.monotonic(), "crash"
    with (folder / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("refused: another --live holds the lock")
            return 2
        if awake:  # held for this process's life, however it was started
            subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        state = ca.State(folder)
        try:
            interrupted = ca.close_interrupted(state, folder)
            if interrupted:
                print(f"{interrupted} interrupted turn(s) recorded; they are not repeated")
            reason = asyncio.run(run_all(state, folder, model, documents, documents_sha))
        except KeyboardInterrupt:
            reason = "by hand"
        finally:
            text = message(state, reason, time.monotonic() - began)
            print(text)
            state.append({"event": "push", "turn": "push", "class": push(text), "reason": reason})
    return 0 if reason == "finished" else 1


# ---------------------------------------------------------------- what the traces hold

def complete_turns(folder: Path) -> dict[str, dict[str, Any]]:
    """turn → its five points, their checks, and the passages it opened (id → text)."""
    out, events_of = {}, {}
    for turn, rec in sorted(ca.State(folder).of("end").items()):
        if rec["status"] != "complete":
            continue
        figure, run = turn.split(":")[3], rec["run_id"]
        events = events_of.setdefault(run, phase12.read_events(folder / run))
        mine = {e["type"]: e["payload"] for e in events if e.get("figure") == figure}
        out[turn] = {"points": [mine["contribution"]["contribution"][k] for k in KEYS],
                     "checks": mine["citation_check"]["points"], "opened": ca.opened_texts(events, figure),
                     "searched": any(e["type"] == "corpus_search" and e.get("figure") == figure for e in events)}
    return out


def status(folder: Path) -> dict[str, Any]:
    """Counts and cost only."""
    state, turns, arms = ca.State(folder), complete_turns(folder), {}
    ended = state.of("end", "interrupted")
    for arm in ARMS:
        records = [r for t, r in ended.items() if t.split(":")[1] == arm]
        mine = [t for turn, t in turns.items() if turn.split(":")[1] == arm]
        points = [c for t in mine for c in t["checks"]]
        passages = Counter(c["passage"] for c in points)
        arms[arm] = {
            "complete": len(mine), "failed": sum(r.get("status") == "failed" for r in records),
            "interrupted": sum(r["event"] == "interrupted" for r in records),
            "cost_usd": round(sum(r.get("cost_usd") or 0.0 for r in records), 6),
            "searched": sum(t["searched"] for t in mine), "opened_a_passage": sum(bool(t["opened"]) for t in mine),
            "points": len(points), "with_a_passage": len(points) - passages["null"] - passages[None],
            "null": passages["null"], "not_opened": passages["not_opened"], "unknown": passages["unknown"],
            "words_not_found": sum(not c["words_found"] for c in points)}
    return {**state.counts(), "cost_usd": round(state.spent(), 6), "arms": arms,
            "failure_classes": dict(Counter(r["class"] for r in ended.values() if r.get("class"))),
            "probe_calls": sum(r["event"] == "probe_start" for r in state.records)}


# ---------------------------------------------------------------- the blind packets

def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def masked(text: str, document: str) -> tuple[str, int]:
    """(the text with every surname and title out, how many). One that the document itself holds stays."""
    terms = sorted((*SURNAMES, *TITLES), key=len, reverse=True)
    out = [t for t in terms if not re.search(rf"\b{re.escape(t)}\b", document)]
    return re.subn(rf"\b(?:{'|'.join(map(re.escape, out))})\b", MASK, text)


def written(number: str, point: dict[str, Any], document: str) -> tuple[str, int]:
    words, n = masked(one_line(point["document_words"]), document)
    said, m = masked(one_line(point["point"]), document)
    return f"**{number}** ({point['side']})\nWords: \"{words}\"\nPoint: {said}\n", n + m


def match_item(turns, doc: str, arm: str, figure: str, salt: str) -> dict[str, Any] | None:
    """One point whose passage was opened, and another passage opened in the same turn. Copy 1, else copy 2."""
    for copy_ in COPIES:
        turn = turn_id(doc, arm, copy_, figure)
        opened = turns[turn]["opened"] if turn in turns else {}
        points = [(i, p["passage_id"]) for i, p in enumerate(turns[turn]["points"], 1)
                  if p["passage_id"] in opened] if len(opened) > 1 else []
        if points:
            i, cited = min(points, key=lambda x: ca.sha(f"{salt}\nmatch point\n{turn}:{x[0]}"))
            decoy = min((p for p in opened if p != cited), key=lambda p: ca.sha(f"{salt}\nmatch decoy\n{turn}:{p}"))
            answer = 1 + int(ca.sha(f"{salt}\nmatch side\n{turn}")[:8], 16) % 2
            return {"turn": turn, "point": i, "cited": cited, "decoy": decoy, "answer": answer}
    return None


def packets(turns: dict[str, dict[str, Any]], documents: dict[str, str], documents_sha: str, model: str,
            salt: str, root: Path = ROOT) -> tuple[dict[str, str], dict[str, Any]]:
    """(file name → the reader's packet, the key)."""
    files, points, parts = {}, {}, {}
    masks = {kind: dict.fromkeys(ARMS, 0) for kind in ("sort", "match")}
    for doc, name in zip(DOCS, SORT_PACKETS):
        out = [(root / SORT_PROMPT).read_text(encoding="utf-8").rstrip(), "# The document", documents[doc]]
        points[doc], parts[doc] = {}, {}
        for letter, pair in zip("ABC", sorted(PAIRS, key=lambda p: ca.sha(f"{salt}\nparts\n{doc}:{p[0]}"))):
            parts[doc][letter] = list(pair)
            mine = [(t, i) for t in turns if t.split(":")[0] == doc and t.split(":")[3] in pair for i in range(1, 6)]
            out.append(f"# Part {letter}")
            for n, (turn, i) in enumerate(sorted(mine, key=lambda x: ca.sha(f"{salt}\n{x[0]}:{x[1]}")), 1):
                number = f"{letter}{n:02d}"
                text, hidden = written(number, turns[turn]["points"][i - 1], documents[doc])
                out.append(text.rstrip())
                masks["sort"][turn.split(":")[1]] += hidden
                points[doc][number] = {"turn": turn, "point": i, **turns[turn]["checks"][i - 1]}
        files[name] = "\n\n".join(out) + "\n"
    drawn = [match_item(turns, d, a, f, salt) for f in FIGURES for d in DOCS for a in ("own", "lent")]
    out, items = [(root / MATCH_PROMPT).read_text(encoding="utf-8").rstrip()], {}
    for n, item in enumerate(sorted(filter(None, drawn), key=lambda i: ca.sha(f"{salt}\nmatch order\n{i['turn']}")), 1):
        number, turn = f"M{n:02d}", turns[item["turn"]]
        doc, arm = item["turn"].split(":")[:2]
        text, hidden = written(number, turn["points"][item["point"] - 1], documents[doc])
        both = [item["cited"], item["decoy"]][::1 if item["answer"] == 1 else -1]
        out += [text.rstrip(), *(x for k, p in enumerate(both, 1) for x in (f"**Passage {k}**", turn["opened"][p].strip()))]
        masks["match"][arm] += hidden
        items[number] = item
    files[MATCH_PACKET] = "\n\n".join(out) + "\n"
    return files, {"salt": salt, "model": model, "documents_sha256": documents_sha, "parts": parts,
                   "points": points, "items": items, "masks": masks}


# ---------------------------------------------------------------- the readings

def _once(found: list[str], wanted, what: str) -> None:
    """Every number exactly once, or refuse, naming those that aren't."""
    count = Counter(found)
    wrong = {"missing": sorted(set(wanted) - set(count)), "repeated": sorted(n for n, k in count.items() if k > 1),
             "unknown": sorted(set(count) - set(wanted))}
    if any(wrong.values()):
        raise Refused(f"{what}: " + "; ".join(f"{k} {', '.join(v)}" for k, v in wrong.items() if v))


def read_text(path: Path, what: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{what} can't be read ({type(error).__name__})") from None


def read_sort(folder: Path, key: dict[str, Any], reader: str) -> dict[str, dict[str, str]]:
    """document → number → its group within its part. Lines not in the form are ignored."""
    out = {}
    for doc in DOCS:
        rows = re.findall(r"^\s*([A-Z]\d+)\s*\|\s*(\d+)\s*$", read_text(folder / f"{doc}.md", f"{reader} {doc}"), re.M)
        _once([n for n, _ in rows], key["points"][doc], f"{reader} {doc}")
        out[doc] = {n: str(int(g)) for n, g in rows}
    return out


def read_match(path: Path, key: dict[str, Any]) -> dict[str, tuple[int, str]]:
    rows = re.findall(r"^\s*(M\d+)\s*\|\s*([12])\s*\|\s*(high|medium|low)\s*$", read_text(path, "the match reading"),
                      re.M | re.I)
    _once([n for n, _, _ in rows], key["items"], "the match reading")
    return {n: (int(a), sure.lower()) for n, a, sure in rows}


def read_flaws(path: Path, reading: dict[str, dict[str, str]]) -> dict[tuple[str, str, str], set[int]]:
    """(document, part, group) → the flaws it finds, for exactly the groups of the claude reading."""
    try:
        data = json.loads(read_text(path, "the flaws file"))
        rows = [(f"{d}:{part}:{int(g)}", found) for d, by_part in data.items() for part, groups in by_part.items()
                for g, found in groups.items()]
        good = all(isinstance(found, list) and all(type(x) is int and x in FLAWS for x in found) for _, found in rows)
    except (ValueError, AttributeError):
        good = False
    if not good:
        raise Refused("the flaws file isn't document → part → group → a list of flaws, 1 to 6")
    _once([g for g, _ in rows], {f"{d}:{n[0]}:{g}" for d in DOCS for n, g in reading[d].items()}, "the flaws file")
    return {tuple(g.split(":")): set(found) for g, found in rows}


# ---------------------------------------------------------------- the arithmetic

def overlap(a: list[str], b: list[str]) -> Fraction:
    """The points two answers share, out of five: over the groups, the lesser of their two counts."""
    x, y = Counter(a), Counter(b)
    return Fraction(sum(min(x[g], y[g]) for g in x), 5)


def gap(within: tuple[Fraction, Fraction], between: tuple[Fraction, ...]) -> Fraction:
    return sum(within) / 2 - sum(between) / 4


def three(x1, x2, y1, y2) -> tuple[Fraction, Fraction, Fraction]:
    """The cell's gap as it is, and for the two other ways of pairing off its four answers."""
    def paired(a, b, c, d):
        return gap((overlap(a, b), overlap(c, d)), (overlap(a, c), overlap(a, d), overlap(b, c), overlap(b, d)))
    return paired(x1, x2, y1, y2), paired(x1, y1, x2, y2), paired(x1, y2, x2, y1)


def chance(cells: list[tuple[Fraction, Fraction, Fraction]]) -> Fraction:
    """The share of all 3^n relabellings whose gap is at least the one found. Exact: each value is a whole
    number of twentieths (a mean of four overlaps in fifths), and the counts are convolved cell by cell."""
    ways = Counter({0: 1})
    for values in cells:
        step = Counter()
        for total, n in ways.items():
            for v in values:
                assert (v * 20).denominator == 1
                step[total + int(v * 20)] += n
        ways = step
    found = sum(int(c[0] * 20) for c in cells)
    return Fraction(sum(n for total, n in ways.items() if total >= found), 3 ** len(cells))


def mean(values) -> Fraction | None:
    values = list(values)
    return sum(values, Fraction(0)) / len(values) if values else None


def together(each: list[bool], enough: bool) -> str:
    """B1 to B3: for both readers, for neither, or undecided; undecided too on too few cells."""
    return UNDECIDED if not enough or len(set(each)) > 1 else HOLDS if each[0] else REFUTED


def number(x: Fraction | None) -> dict[str, Any] | None:
    return None if x is None else {"exact": str(x), "value": round(float(x), 4)}


KINDS = {  # the overlaps printed beside: name → (is it the figure's partner on the other side?, the two arms)
    "own with own": (False, "own", "own"), "lent with lent": (False, "lent", "lent"),
    "none with none": (False, "none", "none"), "own with lent (same name)": (False, "own", "lent"),
    "own with none": (False, "own", "none"), "lent with none": (False, "lent", "none"),
    "own with partner's lent (same books)": (True, "own", "lent"),
    "own with partner's own (different name and books)": (True, "own", "own")}


def overlaps(answers: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Every overlap of the kinds above, one row each, for each pair of complete answers once."""
    rows = []
    for doc in DOCS:
        for pair in PAIRS:
            for kind, (partner, a, b) in KINDS.items():
                seen = set()
                for f in pair:
                    for i in COPIES:
                        for j in COPIES:
                            two = (turn_id(doc, a, i, f), turn_id(doc, b, j, PARTNER[f] if partner else f))
                            if two[0] == two[1] or frozenset(two) in seen or not all(t in answers for t in two):
                                continue
                            seen.add(frozenset(two))
                            rows.append({"document": doc, "pair": "/".join(pair), "kind": kind, "turns": list(two),
                                         "overlap": overlap(answers[two[0]], answers[two[1]])})
    return rows


def reader_scores(answers: dict[str, list[str]]) -> dict[str, Any]:
    """One reader's gaps, chance and name-against-books, and whether each of B1 to B3 holds for them."""
    def cell(doc, f, arms):
        turns = [turn_id(doc, a, c, f) for a in arms for c in COPIES]
        return [answers[t] for t in turns] if all(t in answers for t in turns) else None
    cells = [(d, f) for d in DOCS for f in FIGURES]
    four = [three(*x) for d, f in cells if (x := cell(d, f, ("own", "lent")))]
    six = [x for d, f in cells if (x := cell(d, f, ARMS))]
    lent, none = mean(three(*x[:4])[0] for x in six), mean(three(*x[:2], *x[4:])[0] for x in six)
    found = mean(v[0] for v in four)
    luck = chance(four)
    units = []
    for d in DOCS:
        for pair in PAIRS:
            both = {f: cell(d, f, ("own", "lent")) for f in pair}
            if all(both.values()):
                units.append(tuple(mean(overlap(o, l) for f in pair for o in both[f][:2] for l in both[g(f)][2:])
                                   for g in (lambda f: f, PARTNER.get)))
    name, books = mean(u[0] for u in units), mean(u[1] for u in units)
    return {"B1": {"cells": len(four), "gap": found, "chance": luck,
                   "holds": bool(four) and found >= B1_GAP and luck < B1_CHANCE},
            "B2": {"cells": len(six), "own_lent": lent, "own_none": none, "holds": bool(six) and lent > none},
            "B3": {"units": len(units), "same_name": name, "same_books": books,
                   "holds": bool(units) and name > books}}


def agreement(first: dict, second: dict, docs=DOCS) -> dict[str, Any]:
    """Over every pair of points within a part: how often both say same or both say different; Cohen's kappa."""
    n = Counter()
    for doc in docs:
        for a, b in combinations(sorted(first[doc]), 2):
            if a[0] == b[0]:
                n[first[doc][a] == first[doc][b], second[doc][a] == second[doc][b]] += 1
    total = sum(n.values())
    if not total:
        return {"pairs": 0, "share": None, "kappa": None}
    share = Fraction(n[True, True] + n[False, False], total)
    p, q = (Fraction(sum(v for k, v in n.items() if k[i]), total) for i in (0, 1))
    luck = p * q + (1 - p) * (1 - q)
    return {"pairs": total, "share": share, "kappa": (share - luck) / (1 - luck) if luck != 1 else None}


def score(key: dict[str, Any], sorts: dict[str, dict], match: dict | None = None,
          flaws: dict | None = None) -> dict[str, Any]:
    numbers = defaultdict(list)
    for doc in DOCS:
        for n, p in key["points"][doc].items():
            numbers[p["turn"]].append((doc, n))
    if any(len(v) != 5 for v in numbers.values()):
        raise Refused("the key has an answer without five points")
    readers, beside = {}, {}
    for reader in READERS:
        answers = {t: [f"{n[0]}:{sorts[reader][d][n]}" for d, n in v] for t, v in numbers.items()}
        readers[reader] = reader_scores(answers)
        beside[reader] = overlaps(answers)
    verdicts = {b: together([readers[r][b]["holds"] for r in READERS], readers["claude"][b][count] >= least)
                for b, count, least in (("B1", "cells", MIN_CELLS), ("B2", "cells", MIN_CELLS), ("B3", "units", MIN_UNITS))}
    doc = {"schema_version": 1, "model": key["model"], "answers": len(numbers), "readers": readers, "overlaps": beside,
           "agreement": {"all": agreement(sorts["claude"], sorts["gemini"]),
                         **{d: agreement(sorts["claude"], sorts["gemini"], (d,)) for d in DOCS}}}

    verdicts["B4"] = verdicts["B5"] = WAITS
    if match is not None:
        rows = [(item["turn"].split(":")[1], match[n][1], match[n][0] == item["answer"]) for n, item in key["items"].items()]
        right = sum(r[2] for r in rows)
        verdicts["B4"] = UNDECIDED if len(rows) < MIN_ITEMS else HOLDS if right >= B4_SHARE * len(rows) else REFUTED

        def split(of):
            return {k: {"items": sum(of(r) == k for r in rows), "right": sum(of(r) == k and r[2] for r in rows)}
                    for k in sorted({of(r) for r in rows})}
        doc["match"] = {"items": len(rows), "right": right, "by_arm": split(lambda r: r[0]),
                        "by_confidence": split(lambda r: r[1])}
    if flaws is not None:
        found = {t: len(set().union(*(flaws[d, n[0], sorts["claude"][d][n]] for d, n in v))) for t, v in numbers.items()}
        by = {a: [n for t, n in found.items() if t.split(":")[1] == a] for a in ARMS}
        if by["own"] and by["none"]:
            more = mean(by["own"]) - mean(by["none"])
            verdicts["B5"] = HOLDS if more < B5_MORE else REFUTED
        else:
            more, verdicts["B5"] = None, UNDECIDED
        doc["flaws"] = {"own_less_none": more, "by_arm": {
            a: {"answers": len(by[a]), "mean": mean(by[a]),
                **{d: mean(n for t, n in found.items() if t.startswith(f"{d}:{a}:")) for d in DOCS}} for a in ARMS}}
    points = [p for d in DOCS for p in key["points"][d].values()]
    doc["citations"] = {a: {"points": len(mine), **{k: sum(p["passage"] == k for p in mine)
                                                   for k in ("opened", "null", "not_opened", "unknown")},
                            "words_not_found": sum(not p["words_found"] for p in mine)}
                        for a in ARMS for mine in [[p for p in points if p["turn"].split(":")[1] == a]]}
    return {**doc, "masks": key["masks"], "verdicts": dict(sorted(verdicts.items()))}


def plain_json(x: Any) -> Any:
    """Every Fraction as its exact form and a rounded value."""
    if isinstance(x, Fraction):
        return number(x)
    if isinstance(x, dict):
        return {k: plain_json(v) for k, v in x.items()}
    return [plain_json(v) for v in x] if isinstance(x, (list, tuple)) else x


def markdown(doc: dict[str, Any]) -> str:
    def show(x, places=3):
        return "–" if x is None else f"{float(x):.{places}f}" if isinstance(x, Fraction) else str(x)

    def table(head, rows):
        return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
                *("| " + " | ".join(show(c) for c in r) + " |" for r in rows), ""]
    out = ["# The books test, scored", "", f"`heldout/books_hypotheses.md` decides; `scripts/books_test.py` computed. "
           f"Model: {doc['model']}. Complete answers: {doc['answers']}.", "",
           *table(["", "verdict"], doc["verdicts"].items()), "## For each reader", ""]
    rows = []
    for r in READERS:
        b1, b2, b3 = (doc["readers"][r][b] for b in ("B1", "B2", "B3"))
        rows += [[r, "B1", f"{b1['cells']} cells", f"gap {show(b1['gap'])}, chance {show(b1['chance'], 5)}", b1["holds"]],
                 [r, "B2", f"{b2['cells']} cells", f"own-lent {show(b2['own_lent'])}, own-none {show(b2['own_none'])}", b2["holds"]],
                 [r, "B3", f"{b3['units']} pairs and documents",
                  f"same name {show(b3['same_name'])}, same books {show(b3['same_books'])}", b3["holds"]]]
    out += table(["reader", "", "over", "found", "holds for them"], rows)
    if "match" in doc:
        m = doc["match"]
        out += ["## B4: which passage", "", f"{m['right']} of {m['items']} right.", "",
                *table(["", "items", "right"], [[k, v["items"], v["right"]] for by in ("by_arm", "by_confidence")
                                                for k, v in m[by].items()])]
    if "flaws" in doc:
        f = doc["flaws"]
        out += ["## B5: flaws found, an answer", "", f"Own less none: {show(f['own_less_none'])}.", "",
                *table(["arm", "answers", "mean", *DOCS], [[a, v["answers"], v["mean"], *(v[d] for d in DOCS)]
                                                           for a, v in f["by_arm"].items()])]
    out += ["# Beside, deciding nothing", "", "## Overlaps, the mean and how many", ""]
    for reader in READERS:
        rows, kinds = doc["overlaps"][reader], list(KINDS)

        def cells(keep):
            each = [[r["overlap"] for r in rows if r["kind"] == k and keep(r)] for k in kinds]
            return [f"{show(mean(v))} ({len(v)})" for v in each]
        out += [f"### {reader.capitalize()}", "", *table(["", *kinds], [
            ["all", *cells(lambda r: True)], *([d, *cells(lambda r, d=d: r["document"] == d)] for d in DOCS),
            *([p, *cells(lambda r, p=p: r["pair"] == p)] for p in ("/".join(x) for x in PAIRS))])]
    out += ["## The readers' agreement, over pairs of points within a part", "", *table(
        ["", "pairs", "share", "kappa"], [[k, v["pairs"], v["share"], v["kappa"]] for k, v in doc["agreement"].items()]),
        "## Citations and copied words, by points", "", *table(
        ["arm", "points", "opened", "null", "not opened", "unknown", "words not in the document"],
        [[a, *v.values()] for a, v in doc["citations"].items()])]
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- the command line

def fresh(paths: list[Path]) -> None:
    for path in paths:
        if path.exists() or path.resolve().is_relative_to(TRACES.resolve()):
            raise Refused(f"{path.name} exists, or would be inside the traces folder")


def write(files: dict[Path, str]) -> None:
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            f.write(text)


def main(argv=None, folder: Path | None = None, root: Path = ROOT, **live_with) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--check", action="store_true")
    what.add_argument("--live", action="store_true", help="LIVE: costs money")
    what.add_argument("--status", action="store_true")
    what.add_argument("--packets", type=Path, metavar="DIR")
    what.add_argument("--score", action="store_true")
    parser.add_argument("--documents", type=Path, metavar="PATH")
    parser.add_argument("--model", choices=sorted(CAP_USD), default="luna")
    parser.add_argument("--key", type=Path, help="with --packets the key's folder, with --score the key")
    parser.add_argument("--sort", nargs=2, action="append", default=[], metavar=("READER", "DIR"))
    parser.add_argument("--match", type=Path)
    parser.add_argument("--flaws", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--md", type=Path)
    args = parser.parse_args(argv)
    folder = folder or BOOKS / args.model
    if (args.check or args.live or args.packets) and not args.documents:
        parser.error("this needs --documents")
    if args.packets and not args.key:
        parser.error("--packets needs --key, another folder")
    if args.score and not (args.key and args.json and args.md and sorted(r for r, _ in args.sort) == sorted(READERS)):
        parser.error("--score needs --key, --json, --md, and --sort once for each of claude and gemini")
    try:
        if args.status:
            print(json.dumps(status(folder), indent=1))
        elif args.check or args.live:
            documents = preflight(args.documents, root)
            for doc, text in documents.items():
                print(f"{doc}: {len(text.split())} words; " + ", ".join(
                    f"\"{w}\" {len(re.findall(w, text, re.I))}" for w in ("weakness", "flaw")))
            print("six hashes hold; three documents; six corpora and indexes load")
            if args.live:
                return live(folder, args.model, documents, DOCUMENTS_SHA256, **live_with)
        elif args.packets:
            if args.key.resolve().is_relative_to(args.packets.resolve()):
                raise Refused("the key can't go in the packets' folder")
            fresh([*(args.packets / n for n in (*SORT_PACKETS, MATCH_PACKET)), args.key / KEY])
            documents, turns = pinned(args.documents, root), complete_turns(folder)
            files, key = packets(turns, documents, DOCUMENTS_SHA256, args.model, secrets.token_hex(16), root)
            write({args.key / KEY: json.dumps(key, indent=1, sort_keys=True) + "\n",
                   **{args.packets / n: t for n, t in files.items()}})
            print(json.dumps({"complete_answers": len(turns), "points": {d: len(p) for d, p in key["points"].items()},
                              "match_items": len(key["items"]),
                              "masks": sum(sum(v.values()) for v in key["masks"].values())}))
        else:
            fresh([args.json, args.md])
            frozen(root)
            key = json.loads(read_text(args.key, "the key"))
            if key["documents_sha256"] != DOCUMENTS_SHA256:
                raise Refused("the key is of other documents")
            sorts = {r: read_sort(Path(d), key, r) for r, d in args.sort}
            doc = score(key, sorts, read_match(args.match, key) if args.match else None,
                        read_flaws(args.flaws, sorts["claude"]) if args.flaws else None)
            write({args.json: json.dumps(plain_json(doc), indent=1) + "\n", args.md: markdown(doc)})
            print(json.dumps(doc["verdicts"]))
    except Refused as error:
        print(f"refused: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
