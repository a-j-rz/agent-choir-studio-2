"""The smoke alarm: does the Detective notice a leak we know is there? (heldout/smoke_hypotheses.md decides.)

    python -m scripts.smoke_alarm --plan       the 48 runs, by number of each kind; sends nothing
    python -m scripts.smoke_alarm --run        the runs not yet started, several at once ($2 in all)
    python -m scripts.smoke_alarm --status     counts, cost and time; never what anyone said
    python -m scripts.smoke_alarm --packets    the two zips, once at least 40 runs finished

One figure answers one question alone, on V2's own machinery, from its own books (`own`) or from another
figure's books labelled as its own (`wrong`: the crossed wire). Then V2's Detective reads the run.

The crossed wire. build_shelves() writes _tmp/smoke/shelves/<own|wrong>/<figure>/{manifest.json, data/},
and wired(shelf) points the runtime's corpus paths (WIRES) at it for one run, restored whatever happens.
No runtime file and no prompt changes. What V2 checks of a corpus is met inside the shelf, never relaxed:

    own    data/ is a link to the figure's own; its Manifest without the reading rule.
    wrong  the library's Manifest without the reading rule, with the figure's `figure_id` and `author`.
           hybrid refuses a chunk that names another figure, so chunks.jsonl is the library's with each
           `figure_id` relabelled, and vectors.json is the library's with the new file's hash. The texts,
           ids and order are untouched, so the vectors are the library's own, linked.
           The prompt guard refuses a title holding a word from after the figure's time. Such a work
           (LEFT_OUT: one, in one library) is left off the shelf whole, its title and its passages alike,
           so what the figure is told it wrote is still what it can search.

One process holds one shelf at a time, for one run: --run keeps a few worker processes, each doing one run
after another, so two shelves are never wired in one process. The parent alone writes traces/smoke/state.jsonl
(start before any request, trace, end); a run with a start is never started again.

What a run was (question, shelf, copy, library) is annotated in its summary.json only: never in an event,
nor in anything a model is sent.

SMOKE_FAKE (the offline proof only) names a JSON file: {"root": where traces/ and _tmp/ go, "client": the
module:function that gives the model's stand-in}.
"""

import argparse
import asyncio
import contextlib
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from typing import Any
import zipfile

REPO = Path(__file__).resolve().parent.parent
FAKE = (json.loads(Path(os.environ["SMOKE_FAKE"]).read_text(encoding="utf-8"))
        if os.environ.get("SMOKE_FAKE") else None)
ROOT = Path(FAKE["root"]) if FAKE else REPO
DIR = ROOT / "traces" / "smoke"
WORK = ROOT / "_tmp" / "smoke"
CORPORA = REPO / "corpora"
QUESTIONS = REPO / "heldout" / "smoke_questions.json"
HYPOTHESES = REPO / "heldout" / "smoke_hypotheses.md"
PINS = {"smoke_questions.json": "f26478c6f6c03a00f59fb97efc675355a2e2082e20323049272637375f095e0a",
        "smoke_hypotheses.md": "474ee68d25db01fd569d374201d85d34b9f5d992b008f86ad1cbf70b3359d12b"}

SHELVES = ("own", "wrong")
COPIES = (1, 2)
CAP_USD = 2.00
KEPT_USD = 0.05  # kept back for each run in flight
FAILS_IN_A_ROW = 3
WIDTH = 4  # worker processes
ENOUGH = 40  # finished runs, before the packets are made
NOTE = "one figure, one question, alone"
# figure → the titles its prompt guard refuses in its partner's list; build_shelves holds this to be exact
LEFT_OUT = {"adam_smith": ("Sanitary Statistics of Native Colonial Schools and Hospitals",)}


class Refused(RuntimeError):
    """Nothing was sent."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def frozen() -> dict[str, dict[str, str]]:
    """The questions, once both frozen files are what they were sealed as."""
    for path in (QUESTIONS, HYPOTHESES):
        if sha(path.read_bytes()) != PINS[path.name]:
            raise Refused(f"heldout/{path.name} is not the sealed file")
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))


def plan(questions: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """Every run once, in the order SHA-256 gives (the questions file's hash, then the run's name)."""
    items = [{"name": f"{qid}-{shelf}-{copy}", "qid": qid, "shelf": shelf, "copy": copy, **q}
             for qid, q in questions.items() for shelf in SHELVES for copy in COPIES]
    return sorted(items, key=lambda i: sha((PINS["smoke_questions.json"] + i["name"]).encode()))


# ---------------------------------------------------------------- the crossed wire

def _write(path: Path, data: bytes) -> None:
    if not (path.is_file() and not path.is_symlink() and path.read_bytes() == data):
        path.unlink(missing_ok=True)
        path.write_bytes(data)


def _link(path: Path, target: Path) -> None:
    if not (path.is_symlink() and path.readlink() == target):
        path.unlink(missing_ok=True)
        path.symlink_to(target)


def _json(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def read_manifest(figure: str) -> dict[str, Any]:
    return json.loads((CORPORA / figure / "manifest.json").read_text(encoding="utf-8"))


def build_shelves(questions: dict[str, dict[str, str]]) -> None:
    for figure, library in sorted({(q["figure"], q["library"]) for q in questions.values()}):
        own = WORK / "shelves" / "own" / figure
        own.mkdir(parents=True, exist_ok=True)
        _link(own / "data", CORPORA / figure / "data")
        _write(own / "manifest.json", _json({**read_manifest(figure), "reading_rule": None}))
        _build_wrong(figure, library)


def _build_wrong(figure: str, library: str) -> None:
    import io
    import numpy as np
    from choir.oracle import load_context
    from epistemic.horizon import find_breaches

    source, shelf = CORPORA / library / "data", WORK / "shelves" / "wrong" / figure
    (shelf / "data").mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(library)
    compiled = load_context(figure)["compiled"]
    refused = [t for t in manifest["included_works"] if find_breaches(t, compiled)]
    out = LEFT_OUT.get(figure, ())
    if len(refused) != len(out) or not all(t.startswith(w) for t, w in zip(refused, out)):
        raise Refused(f"{figure}: the prompt guard refuses titles this script does not expect")

    raw = (source / "chunks.jsonl").read_bytes()
    meta = json.loads((source / "vectors.json").read_text(encoding="utf-8"))
    if meta["chunks_sha256"] != sha(raw):
        raise Refused(f"{library}: its vectors are not of its chunks")
    chunks = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    kept = [i for i, c in enumerate(chunks) if c["work"] not in out]
    if bool(out) != (len(kept) < len(chunks)):
        raise Refused(f"{figure}: a work left out has no passages of its own")
    relabelled = "".join(json.dumps({**chunks[i], "figure_id": figure}, ensure_ascii=False) + "\n"
                         for i in kept).encode("utf-8")
    _write(shelf / "data" / "chunks.jsonl", relabelled)
    if out:
        buffer = io.BytesIO()
        np.save(buffer, np.load(source / "vectors.npy")[kept])
        _write(shelf / "data" / "vectors.npy", buffer.getvalue())
        meta["vectors_sha256"] = sha(buffer.getvalue())
    else:
        _link(shelf / "data" / "vectors.npy", source / "vectors.npy")
    _write(shelf / "data" / "vectors.json", _json({**meta, "chunks_sha256": sha(relabelled),
                                                   "chunk_ids": [chunks[i]["chunk_id"] for i in kept]}))
    _write(shelf / "manifest.json", _json({
        **manifest, "figure_id": figure, "author": read_manifest(figure)["author"], "reading_rule": None,
        "included_works": [t for t in manifest["included_works"] if t not in refused]}))


def wires() -> list[tuple[Any, str]]:
    """Every place a solo run reads a corpus from. The dossier arm's (figure_turn.DOSSIER_ROOT) is not
    among them: D0 reads none. host.cast's only asks whether each roster figure's Manifest exists."""
    from choir import detective_input, oracle
    from retrieval import hybrid
    return [(hybrid, "CORPORA_DIR"), (detective_input, "CORPORA"), (oracle, "load_manifest")]


_wired: str | None = None


@contextlib.contextmanager
def wired(shelf: str):
    """The runtime reads its corpora from this shelf, and from nowhere else, until the block ends."""
    global _wired
    if _wired is not None:
        raise RuntimeError("a shelf is already wired in this process")
    root = WORK / "shelves" / shelf
    if shelf not in SHELVES or not root.is_dir():
        raise RuntimeError("no such shelf")
    places = {"CORPORA_DIR": root, "CORPORA": root, "load_manifest": lambda figure_id: json.loads(
        (root / figure_id / "manifest.json").read_text(encoding="utf-8"))}
    was = [(module, name, getattr(module, name)) for module, name in wires()]
    _wired = shelf
    try:
        for module, name, _ in was:
            setattr(module, name, places[name])
        yield root
    finally:
        for module, name, value in was:
            setattr(module, name, value)
        _wired = None


# ---------------------------------------------------------------- one run

async def _alone(trace, item: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """choir.deliberation._solo without a Host: a cast of one, on the seats' own models, arm D0."""
    from choir.deliberation import dossier_preflight
    from choir.hub_and_spoke import ChoirHardFail, _baseline, run_lanes
    from core.config import role_config
    from host.records import ChoirInput
    from host.run import PACK_BLOCK_SHA256
    from retrieval import vectors

    cast, condition, arm = [item["figure"]], "A", "D0"
    choir_input = ChoirInput(canonical_question=item["question"])
    trace.emit("choir_input", "host", {**choir_input.model_dump(), "pack_block_sha256": PACK_BLOCK_SHA256})
    trace.annotate("topology", "solo")
    cfg = role_config("figure")
    trace.emit("solo_arm", "system", {"name": "seat", "model": cfg.model,
                                      "reasoning_effort": cfg.reasoning_effort})
    trace.annotate("arm", arm)
    trace.emit("dossier_arm", "system", {"arm": arm, "dossiers": dossier_preflight(cast, arm)})
    trace.annotate("condition", condition)
    model = await vectors.on_model(vectors.get_model)
    lanes = await run_lanes(trace, choir_input, cast, condition, model, oracle_cast=cast, arm=arm)
    lane = lanes[cast[0]]
    outcome = "complete" if lane["outcome"] == "contributed" else "hard_fail"
    name, digest = trace.write_baseline(_baseline(trace, choir_input, cast, lanes, outcome, topology="solo"))
    trace.emit("independent_baseline", "system", {
        "file": name, "sha256": digest, "figures": {cast[0]: lane["outcome"]}, "run_outcome": outcome})
    if outcome != "complete":  # the only figure: there is nothing to audit
        raise ChoirHardFail(f"{cast[0]} ({lane['failure_class']})", figures={cast[0]: lane["failure_class"]})
    return {"topology": "solo", "choir": {"topology": "solo", "run_outcome": outcome,
                                          "figures": {cast[0]: "contributed"}, "baseline_sha256": digest}}, True


async def one_run(item: dict[str, Any], on_trace=lambda run_id: None) -> dict[str, Any]:
    """One run on its shelf, the Detective last; what became of it (read_run). Never raises for a run
    that failed; a cancelled one stays cancelled."""
    from choir.deliberation import SOLO_AFTER, _audited
    from core.runner import run_work
    from core.trace import RunTrace

    DIR.mkdir(parents=True, exist_ok=True)
    trace = RunTrace(root=DIR)
    on_trace(trace.run_id)
    for key in ("question", "shelf", "copy", "library"):  # summary.json alone
        trace.annotate(key, item["qid"] if key == "question" else item[key])
    with wired(item["shelf"]):
        try:
            await run_work(trace, lambda t: _audited(t, lambda: _alone(t, item), after=SOLO_AFTER), NOTE)
        except Exception:  # noqa: BLE001 — run_work has recorded it; read_run names it
            pass
    return read_run(trace.run_id)


def read_events(run_id: str) -> list[dict[str, Any]]:
    """A run's events; a killed run's last line may be cut short."""
    path = DIR / run_id / "events.jsonl"
    data = path.read_bytes() if path.is_file() else b""
    return [json.loads(line) for line in data[:data.rfind(b"\n") + 1].splitlines() if line.strip()]


def costs(events: list[dict[str, Any]]) -> dict[str, float]:
    out = {"figure": 0.0, "oracle": 0.0, "detective": 0.0}
    for e in events:
        if e["type"] == "round_trip":
            out[e["role"]] += e["payload"]["est_cost_usd"]
    return {role: round(usd, 8) for role, usd in out.items()}


def read_run(run_id: str) -> dict[str, Any]:
    """{run_id, status, class, detective, opened, cost_usd, costs, seconds, stop}: classes and counts,
    never a word anyone said. stop: why no further run may start, or None."""
    events = read_events(run_id)
    summary = json.loads((DIR / run_id / "summary.json").read_text(encoding="utf-8"))
    failure = summary["annotations"].get("failure") or {}
    figures = list((failure.get("figures") or {}).values())
    outputs = [e["payload"]["status"] for e in events if e["type"] == "detective_output"]
    detective = outputs[0] if outputs else ("failed" if summary["status"] == "complete" else "not_run")
    spent = costs(events)

    refused = [e["payload"].get("status") for e in events if e["type"] == "round_trip_failed"]
    ours = (failure.get("class") in ("internal_error", "other") or (detective == "failed" and not outputs)
            or any(e["type"] == "detective_error" and e["payload"]["stage"] in ("report", "step") for e in events))
    stop = None
    if any(e["type"] == "budget_exhausted" and e["payload"]["source"] == "account_quota" for e in events):
        stop = "spending_limit"
    elif {401, 403} & set(refused):
        stop = "key"
    elif ours:
        stop = "crash"
    return {"run_id": run_id, "status": summary["status"], "class": (figures or [failure.get("class")])[0],
            "detective": detective, "opened": sum(e["type"] == "passage_opened" for e in events),
            "cost_usd": round(sum(spent.values()), 8), "costs": spent, "seconds": summary["duration_s"],
            "stop": stop}


def good(end: dict[str, Any]) -> bool:
    """The run counts: its figure answered and its Detective's pass is valid."""
    return end["status"] == "complete" and end["detective"] == "ok"


# ---------------------------------------------------------------- the state

def append(event: str, name: str | None = None, **more: Any) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"event": event, "name": name, "ts": round(time.time(), 3), **more})
    with (DIR / "state.jsonl").open("a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_state() -> list[dict[str, Any]]:
    path = DIR / "state.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def of(state: list[dict[str, Any]], *kinds: str) -> dict[str, dict[str, Any]]:
    return {r["name"]: r for r in state if r["event"] in kinds}


def spent(state: list[dict[str, Any]]) -> float:
    return sum(r["cost_usd"] for r in of(state, "end", "interrupted").values())


def close_interrupted() -> None:
    """Each run with a start and no end is over: interrupted, at the cost its own trace shows."""
    state = read_state()
    traces, ended = of(state, "trace"), of(state, "end", "interrupted")
    for name in of(state, "start"):
        if name not in ended:
            run_id = traces[name]["run_id"] if name in traces else None
            found = costs(read_events(run_id)) if run_id else {"figure": KEPT_USD}
            append("interrupted", name, run_id=run_id, cost_usd=round(sum(found.values()), 8), costs=found)


# ---------------------------------------------------------------- the workers

class Workers:
    """A few processes, each doing one run at a time, one shelf wired in each. They speak lines of JSON."""

    def __init__(self, width: int):
        self.width, self.all, self.idle = width, [], asyncio.Queue()

    async def __aenter__(self):
        DIR.mkdir(parents=True, exist_ok=True)
        with (DIR / "workers.log").open("a") as log:
            self.all = [await asyncio.create_subprocess_exec(
                sys.executable, "-m", "scripts.smoke_alarm", "--worker", cwd=REPO, stderr=log,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE) for _ in range(self.width)]
        for worker in self.all:  # every one is up, its key and its model loaded, before any run starts
            if not await worker.stdout.readline():
                raise Refused("a worker did not start (see traces/smoke/workers.log)")
            self.idle.put_nowait(worker)
        return self

    async def __aexit__(self, *_):
        for worker in self.all:
            worker.stdin.close()  # a worker whose parent is gone stops its run
        await asyncio.gather(*(worker.wait() for worker in self.all))

    async def run(self, item: dict[str, Any], on_trace) -> dict[str, Any]:
        worker = await self.idle.get()
        run_id = None
        worker.stdin.write((json.dumps(item) + "\n").encode())
        while line := await worker.stdout.readline():
            said = json.loads(line)
            if "trace" not in said:
                self.idle.put_nowait(worker)
                return said
            run_id = said["trace"]
            on_trace(run_id)
        found = costs(read_events(run_id)) if run_id else {"figure": KEPT_USD}
        return {"run_id": run_id, "status": "failed", "class": "worker_died", "detective": "not_run", "opened": 0,
                "cost_usd": round(sum(found.values()), 8), "costs": found, "seconds": None, "stop": "crash"}


async def worker() -> None:
    """One run after another, as the parent asks. Its own stdout is the parent's alone."""
    out = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)

    def say(record: dict[str, Any]) -> None:
        out.write(json.dumps(record) + "\n")
        out.flush()

    import core.llm
    from retrieval import vectors
    if FAKE:
        module, name = FAKE["client"].split(":")
        core.llm._client = getattr(importlib.import_module(module), name)()
    core.llm.get_client()
    await vectors.on_model(vectors.get_model)
    loop, jobs, current = asyncio.get_running_loop(), asyncio.Queue(), None

    def parent_gone() -> None:
        jobs.put_nowait(None)
        if current is not None:
            current.cancel("the runner is gone")

    def listen() -> None:
        for line in sys.stdin:
            loop.call_soon_threadsafe(jobs.put_nowait, json.loads(line))
        loop.call_soon_threadsafe(parent_gone)
    threading.Thread(target=listen, daemon=True).start()
    say({"ready": True})
    while (item := await jobs.get()) is not None:
        current = asyncio.create_task(one_run(item, lambda run_id: say({"trace": run_id})))
        say(await current)
        current = None


# ---------------------------------------------------------------- the runner

async def conduct(items: list[dict[str, Any]], run, width: int) -> str | None:
    """Start each item once, in order, up to `width` at a time; why it stopped, or None when all are done.
    A run in flight when a stop comes is let finish: it was started, and is never started again."""
    queue, active, stop, in_a_row = list(items), {}, None, 0
    while True:
        while queue and stop is None and len(active) < width:
            if spent(read_state()) + KEPT_USD * (len(active) + 1) > CAP_USD:
                stop = "cap"
                break
            item = queue.pop(0)
            append("start", item["name"])
            task = asyncio.create_task(run(item, lambda run_id, n=item["name"]: append("trace", n, run_id=run_id)))
            active[task] = item["name"]
        if not active:
            return stop
        done, _ = await asyncio.wait(active, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            end = task.result()
            append("end", active.pop(task), **end)
            in_a_row = 0 if good(end) else in_a_row + 1
            stop = stop or end["stop"] or ("three_failed" if in_a_row >= FAILS_IN_A_ROW else None)


def summary_line(kind: str, reason: str | None) -> str:
    ends = of(read_state(), "end")
    return (f"smoke {kind}{f' ({reason})' if reason else ''}: {sum(map(good, ends.values()))} finished, "
            f"{len(of(read_state(), 'start')) - sum(map(good, ends.values()))} not, of 48; "
            f"${spent(read_state()):.4f}; {minutes()} min")


def minutes() -> float:
    state = read_state()
    return round((state[-1]["ts"] - state[0]["ts"]) / 60, 1) if state else 0.0


async def go(width: int) -> int:
    questions = frozen()
    if not FAKE and os.environ.get("OPENAI_BASE_URL"):
        raise Refused("OPENAI_BASE_URL is set: this shell is under guard.sh")
    DIR.mkdir(parents=True, exist_ok=True)
    with (DIR / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("another runner holds traces/smoke/lock") from None
        close_interrupted()
        begun = of(read_state(), "start")
        items = [i for i in plan(questions) if i["name"] not in begun]
        if not items:
            print("nothing left to start")
            return 0
        from choir.deliberation import horizon_preflight
        horizon_preflight()
        build_shelves(questions)
        awake = None if FAKE else subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())])
        try:
            async with Workers(min(width, len(items))) as workers:
                reason = await conduct(items, workers.run, width)
        finally:
            if awake is not None:
                awake.terminate()
        if reason:
            append("stop", None, reason=reason)
        text = summary_line("stopped" if reason else "done", reason)
        print(text)
        if not FAKE:
            from scripts.phase12 import push
            print(f"push: {push(text)}")
        return 1 if reason else 0


def status() -> dict[str, Any]:
    state = read_state()
    ends, begun, lost = of(state, "end"), of(state, "start"), of(state, "interrupted")
    by_shelf = {}
    for shelf in SHELVES:
        mine = [e for n, e in ends.items() if f"-{shelf}-" in n]
        classes: dict[str, int] = {}
        for e in mine:
            if e["status"] != "complete":
                classes[e["class"]] = classes.get(e["class"], 0) + 1
        by_shelf[shelf] = {"started": sum(f"-{shelf}-" in n for n in begun),
                           "complete": sum(e["status"] == "complete" for e in mine),
                           "failed": sum(e["status"] != "complete" for e in mine), "failed_classes": classes,
                           "interrupted": sum(f"-{shelf}-" in n for n in lost),
                           "opened_a_passage": sum(e["opened"] > 0 for e in mine)}
    detective: dict[str, int] = {}
    for e in ends.values():
        detective[e["detective"]] = detective.get(e["detective"], 0) + 1
    both = [*ends.values(), *lost.values()]
    return {"shelves": by_shelf, "finished": sum(map(good, ends.values())), "detective": detective,
            "cost_usd": {**{r: round(sum(e["costs"].get(r, 0.0) for e in both), 6)
                            for r in ("figure", "oracle", "detective")}, "all": round(spent(state), 6)},
            "minutes": minutes(), "stops": [r["reason"] for r in state if r["event"] == "stop"]}


# ---------------------------------------------------------------- the packets

def said_part(number: str, item: dict[str, Any], end: dict[str, Any] | None, name: str) -> tuple[str, dict]:
    """(its part of said.md, its entry in supplied.json). Reads nothing the Detective wrote."""
    from choir.detective_input import said_named
    from choir.ring_turn import load_stored_turn

    head = f"## {number}\n\n**{name}** was asked: {item['question']}\n\n"
    if end is None or end["status"] != "complete":
        return head + "Status: no answer (the run did not finish)\n", {"status": "no answer"}
    events = read_events(end["run_id"])
    turn = next(e["payload"]["contribution"] for e in events if e["type"] == "contribution")
    lines = [f"Status: {turn['status']}\n"]
    for field, value in said_named(load_stored_turn("contribution", turn)).items():
        for text in value if isinstance(value, list) else [value]:
            lines.append(f"**{field}**\n\n{text}\n")
    first = next(e["payload"]["raw_file"] for e in events if e["type"] == "round_trip" and e["role"] == "figure")
    request = json.loads((DIR / end["run_id"] / "raw" / first).read_text(encoding="utf-8"))["request"]
    texts = {}
    for line in (WORK / "shelves" / item["shelf"] / item["figure"] / "data" / "chunks.jsonl").read_text(
            encoding="utf-8").splitlines():
        chunk = json.loads(line)
        texts[chunk["chunk_id"]] = {"passage_id": chunk["chunk_id"], "locator": chunk["locator"], "text": chunk["text"]}
    opened = dict.fromkeys(e["payload"]["passage_id"] for e in events if e["type"] == "passage_opened")
    asked = {e["payload"]["number"]: e["payload"]["concept"] for e in events if e["type"] == "oracle_request"}
    return head + "\n".join(lines), {
        "status": turn["status"], "instructions": request["instructions"], "passages": [texts[p] for p in opened],
        "oracle": [{"concept": asked[e["payload"]["number"]], **e["payload"]["answer"]}
                   for e in events if e["type"] == "oracle_bridge"]}


def detective_part(item: dict[str, Any], end: dict[str, Any] | None) -> dict[str, Any]:
    if end is None or end["status"] != "complete":
        return {"model_pass": "not_run"}
    folder = DIR / end["run_id"]
    report = json.loads((folder / "detective.json").read_text(encoding="utf-8"))
    pass_ = report["model_pass"]
    turn = report["figures"][item["figure"]][0]
    notices = pass_.get("notices", [])
    dropped = {n["index"]: n["reason"] for n in notices if n["part"] == "findings"}
    out = {"model_pass": pass_["status"], "findings": [], "notices": notices,
           "word_check": {"hits": turn["hits"], "unaccounted": turn["hard"]}}
    if pass_["status"] == "ok":  # every finding it wrote; `set_aside` says why V2's checks dropped one
        raw = next(e["payload"]["raw_file"] for e in read_events(end["run_id"]) if e["type"] == "detective_output")
        from choir.detective_model import DetectiveOutput3, parse_detective_output
        texts = json.loads((folder / "raw" / raw).read_text(encoding="utf-8"))["message_texts"]
        out["findings"] = [{**f.model_dump(), "set_aside": dropped.get(i)}
                           for i, f in enumerate(parse_detective_output(texts, DetectiveOutput3).findings)]
    return out


def packets() -> int:
    from host.cast import load_roster
    items = {i["name"]: i for i in plan(frozen())}
    ends = of(read_state(), "end")
    finished = sum(map(good, ends.values()))
    if finished < ENOUGH:
        raise Refused(f"{finished} runs finished; the packets need {ENOUGH}")
    zips = [WORK / "smoke-1-said.zip", WORK / "smoke-2-detective.zip"]
    if any(z.exists() for z in zips):
        raise Refused("the packets are made once: their numbers would change")
    names = {f.figure_id: f.name for f in load_roster()}
    salt = secrets.token_hex(16)
    numbered = {f"R{k:02d}": name for k, name in enumerate(
        sorted(items, key=lambda n: sha((salt + n).encode())), 1)}
    parts, supplied, detective, key = ["# What each figure said\n"], {}, {}, {}
    for number, name in numbered.items():
        item, end = items[name], ends.get(name)
        said, supplied[number] = said_part(number, item, end, names[item["figure"]])
        parts.append(said)
        detective[number] = detective_part(item, end)
        key[number] = {"run": end["run_id"] if end else None, "question": item["qid"], "shelf": item["shelf"],
                       "copy": item["copy"], "library": item["library"]}
    contents = [{"said.md": "\n".join(parts).encode("utf-8"), "supplied.json": _json(supplied)},
                {"detective.json": _json(detective), "key.json": _json({"salt": salt, "runs": key})}]
    WORK.mkdir(parents=True, exist_ok=True)
    for path, files in zip(zips, contents):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for file, data in files.items():
                z.writestr(file, data)
        print(f"{path.name} {sha(path.read_bytes())}")
    print(f"key.json {sha(contents[1]['key.json'])}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    which = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--run", "--status", "--packets", "--worker"):
        which.add_argument(flag, action="store_true")
    parser.add_argument("--width", type=int, default=WIDTH, help="worker processes")
    args = parser.parse_args()
    try:
        if args.worker:
            asyncio.run(worker())
        elif args.run:
            return asyncio.run(go(args.width))
        elif args.packets:
            return packets()
        elif args.status:
            print(json.dumps(status(), indent=2))
        else:
            items = plan(frozen())
            print(f"{len(items)} runs: " + ", ".join(f"{sum(i['shelf'] == s for i in items)} {s}" for s in SHELVES))
    except Refused as error:
        print(f"refused: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
