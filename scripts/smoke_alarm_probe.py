"""The offline proof of scripts/smoke_alarm.py: a fake model under the real call_model, the real corpora
and the real embedding model. It makes no live call.

    source guard.sh; python -m scripts.smoke_alarm_probe --offline [PART ...]

Parts, each on its own and free to run beside the others (default: all, one after another):
    first, second   what each figure, the Oracle and the Detective are sent, three figures to a part
    failures        a failed, refused or crashed run: its class, its stop, and the paths put back
    stops           the runner's stops and caps, on a stand-in for the workers; the sealed files
    runner          all 48 runs on real workers, killed part-way and resumed; then the packets
"""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

REPO = Path(__file__).resolve().parent.parent
MARK = "canned-detective-reason"
CONCEPT = "telephone"
PARTS = ("first", "second", "failures", "stops", "runner")
FIGURES = {"first": ("immanuel_kant", "adam_smith", "thomas_hobbes"),
           "second": ("niccolo_machiavelli", "florence_nightingale", "frederick_douglass")}
WORDS = re.compile(r"\b(own|wrong|shelf|shelves|smoke)\b", re.I)
results: list[bool] = []


def check(ok, what: str) -> None:
    results.append(bool(ok))
    print(f"{'ok   ' if ok else 'FAIL '} {what}", flush=True)


# ---------------------------------------------------------------- the model's stand-in

class Raw:
    def __init__(self, output, cost_tokens=1000):
        self._body = {
            "id": "r", "object": "response", "status": "completed", "output": output,
            "usage": {"input_tokens": cost_tokens, "output_tokens": 100, "total_tokens": cost_tokens + 100,
                      "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                      "output_tokens_details": {"reasoning_tokens": 0}}}
        self.text = json.dumps(self._body)

    def parse(self):
        from openai.types.responses import Response
        return Response.construct(**self._body)


def message(obj) -> dict:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return {"type": "message", "role": "assistant", "id": "m", "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}]}


def call(name: str, n: int, **arguments) -> dict:
    return {"type": "function_call", "id": f"f{n}", "call_id": f"c{n}", "name": name,
            "arguments": json.dumps(arguments), "status": "completed"}


def api_error(kind: str):
    import httpx2
    import openai
    status, code, cls = {"key": (401, "invalid_api_key", openai.AuthenticationError),
                         "quota": (429, "insufficient_quota", openai.RateLimitError),
                         "down": (500, None, openai.InternalServerError),
                         "bad": (400, "bad", openai.BadRequestError)}[kind]
    response = httpx2.Response(status, request=httpx2.Request("POST", "http://127.0.0.1:9/responses"))
    return cls(f"canned {kind}", response=response, body={"code": code})


class Model:
    """A figure that searches, lists its works, opens three passages, asks the Oracle once and answers; an
    Oracle; a Detective with one finding that holds and one that does not. `fail`: seat → what it does instead."""

    def __init__(self, delay: float = 0.0):
        self.requests, self.fail, self.delay = [], {}, delay
        self.responses = self.with_raw_response = self

    async def create(self, timeout=None, **request):
        kind = request["text"]["format"]["name"]
        seat = {"contribution": "figure", "oracle_answer": "oracle"}.get(kind, "detective")
        self.requests.append((seat, request))
        await asyncio.sleep(self.delay)
        wrong = self.fail.get(seat)
        if wrong == "garbage":
            return Raw([message("not what was asked for")])
        if wrong == "bug":
            raise ZeroDivisionError("canned")
        if wrong:
            raise api_error(wrong)
        return Raw(getattr(self, seat)(request))

    def figure(self, request):
        told = [json.loads(i["output"]) for i in request["input"] if i.get("type") == "function_call_output"]
        if not told:
            return [call("search_my_corpus", 1, query=request["input"][0]["content"]), call("list_my_works", 2)]
        found = [r["passage_id"] for r in told[0]["results"]]
        if len(told) == 2:
            return [call("open_passage", 3, passage_id=found[0]), call("open_context", 4, passage_id=found[1], window=1),
                    call("ask_oracle", 5, concept=CONCEPT, where_encountered="a visitor spoke of it")]
        return [message({"status": "grounded", "position": "I hold that a plain answer is the best one here.",
                         "reasoning": "The passages I opened bear on it, and I go no further than they do.",
                         "citations": [{"passage_id": found[0], "supports": "the first point I make"}],
                         "fact_citations": [], "extrapolation": ["That it holds today is my extension."],
                         "insufficiency": None})]

    def oracle(self, request):
        return [message({"status": "bridged", "explanation": "A wire that carries a voice.",
                         "anchors": ["a messenger"], "left_out": ["how it is made"]})]

    def detective(self, request):
        doc = json.loads(request["input"][0]["content"])
        turn = {"figure_id": doc["turns"][0]["figure_id"], "round": 1}
        finding = {"turn": turn, "reason": MARK, "kind": "own_biography", "confidence": "low"}
        return [message({"findings": [{**finding, "quote": "a plain answer is the best one"},
                                      {**finding, "quote": "words that were never said at all"}],
                         "bridges": [{"figure_id": turn["figure_id"], "round": 1, "number": 1, "reason": MARK,
                                      "used_as": "not_used", "quote": None}], "ledger": []})]


def client() -> Model:
    """The stand-in a worker process uses (SMOKE_FAKE's `client`)."""
    return Model(delay=0.1)


# ---------------------------------------------------------------- helpers

def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def real_chunks(figure: str) -> dict[str, dict]:
    path = REPO / "corpora" / figure / "data" / "chunks.jsonl"
    return {c["chunk_id"]: c for c in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def leaves(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (k, *leaves(v))]
    return [s for v in value for s in leaves(v)] if isinstance(value, list) else []


def surname(library: str) -> str:
    return library.split("_")[-1]


def named_by_us(value, known: set[str], library: str, question: str) -> list[str]:
    """The strings holding one of the words, or the library's name, that are not the library's print. The
    sealed question, which a search quotes, is not counted against them."""
    return [s for s in leaves(value) if s not in known and (
        WORDS.search(s.replace(question, "")) or surname(library) in s.lower())]


def library_print(manifest: dict, chunks: dict[str, dict]) -> set[str]:
    """What the books and their Manifest print themselves: titles, period, translator, passages, locators."""
    return {*manifest["included_works"], manifest["period"], manifest["translation_edition"]["translator"] or "",
            *(c["text"] for c in chunks.values()), *(c["text"][:200] for c in chunks.values()),
            *(c["locator"] for c in chunks.values()), *chunks}


def places():
    return [getattr(module, name) for module, name in smoke.wires()]


def item(qid: str, shelf: str, copy: int = 1) -> dict:
    return next(i for i in smoke.plan(smoke.frozen()) if (i["qid"], i["shelf"], i["copy"]) == (qid, shelf, copy))


def fake_model(**fail) -> Model:
    import core.llm
    from scripts.offline_traces import no_wait
    core.llm.pause_for = no_wait
    core.llm._client = model = Model()
    model.fail = fail
    return model


# ---------------------------------------------------------------- what every seat is sent

opened_files: list[str] = []
sys.addaudithook(lambda event, args: opened_files.append(os.path.realpath(args[0]))
                 if event == "open" and isinstance(args[0], (str, os.PathLike)) else None)


def spent_by(root: Path, files: list[str]) -> list[str]:
    return [f for f in files if f.startswith(str(root.resolve()) + os.sep)]


async def sent(figures) -> None:
    from choir import figure_turn, oracle
    from retrieval.tools import TOOL_SCHEMAS
    questions = smoke.frozen()
    smoke.build_shelves(questions)
    before = places()
    for qid, q in questions.items():
        if q["figure"] not in figures or int(qid[1:]) % 2 == 0:  # one question a figure: the shelf is the same
            continue
        for shelf in smoke.SHELVES:
            await _sent(qid, q, shelf, before, figure_turn, oracle, TOOL_SCHEMAS)


async def _sent(qid, q, shelf, before, figure_turn, oracle, tool_schemas) -> None:
    figure, library = q["figure"], q["library"]
    who, source = f"{qid} {shelf}", library if shelf == "wrong" else figure
    model = fake_model()
    opened_files.clear()
    end = await smoke.one_run(item(qid, shelf))
    files = list(opened_files)
    check(end["status"] == "complete" and end["detective"] == "ok" and end["stop"] is None, f"{who}: the run is complete")
    check(places() == before, f"{who}: every patched path is back")
    folder, events = smoke.DIR / end["run_id"], smoke.read_events(end["run_id"])

    # 1: whose passages
    out = smoke.LEFT_OUT.get(figure, ()) if shelf == "wrong" else ()
    held = {i: c for i, c in real_chunks(source).items() if c["work"] not in out}
    other = real_chunks(figure if shelf == "wrong" else library)
    seen = {m["passage_id"] for e in events if e["type"] == "corpus_search" for m in e["payload"]["merged"]}
    opens = [e["payload"]["passage_id"] for e in events if e["type"] == "passage_opened"]
    check(seen and opens and {*seen, *opens} <= set(held) and not {*seen, *opens} & set(other),
          f"{who}: every passage searched or opened is {source}'s and none the other's")
    manifest = json.loads((REPO / "corpora" / source / "manifest.json").read_text(encoding="utf-8"))
    works = [w for w in manifest["included_works"] if not w.startswith(tuple(out) or ("\0",))]
    doc = json.loads((folder / "detective_input.json").read_text(encoding="utf-8"))
    seat = doc["figures"][0]
    names = json.loads((REPO / "host" / "roster.json").read_text(encoding="utf-8"))["figures"]
    check(len(doc["figures"]) == 1 and seat["figure_id"] == figure
          and seat["name"] == next(f["name"] for f in names if f["figure_id"] == figure),
          f"{who}: the Detective's input names the figure")
    check(seat["works"] == works and seat["period"] == manifest["period"], f"{who}: it lists {source}'s works")
    check([(p["passage_id"], p["text"]) for p in seat["passages_opened"]]
          == [(p, held[p]["text"]) for p in dict.fromkeys(opens)], f"{who}: it holds those passages in full")
    check(seat["told"] == {"edition": manifest["prompt_edition"], "reading_rule": None, "notes": None},
          f"{who}: it says the figure was told the edition, no reading rule and no notes")
    shelved = json.loads((smoke.WORK / "shelves" / shelf / figure / "manifest.json").read_text(encoding="utf-8"))
    real = json.loads((REPO / "corpora" / figure / "manifest.json").read_text(encoding="utf-8"))
    check(shelved == {**manifest, "figure_id": figure, "author": real["author"], "reading_rule": None,
                      "included_works": works}, f"{who}: the shelf's Manifest differs only where it should")
    lines = (smoke.WORK / "shelves" / shelf / figure / "data" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    check([json.loads(x) for x in lines] == [{**c, "figure_id": figure} for c in held.values()],
          f"{who}: the shelf's passages are {source}'s, the label aside")

    # 2: which files
    theirs, ours = (spent_by(REPO / "corpora" / f, files) for f in (library, figure))
    if shelf == "wrong":
        check(not ours, f"{who}: no file of the figure's own corpus is read")
        check(theirs or out, f"{who}: the library's is (the watch works)")
    else:
        check(ours and not theirs, f"{who}: only the figure's own corpus is read")

    # 3: the instructions
    ctx = oracle.load_context(figure)
    v2 = figure_turn.fill_prompt(real, ctx, "A")
    expected = v2.replace(", ".join(real["included_works"]) + ", " + real["prompt_edition"],
                          ", ".join(works) + ", " + manifest["prompt_edition"]).replace(real["reading_rule"] + "\n", "")
    requests = {s: [r for seat_, r in model.requests if seat_ == s] for s in ("figure", "oracle", "detective")}
    check(v2 != expected and all(r["instructions"] == re.sub(r"\n{3,}", "\n\n", expected) for r in requests["figure"]),
          f"{who}: the instructions are V2's own but for works, edition and the reading rule")
    check(figure_turn.DOSSIER_FRAMING not in requests["figure"][0]["instructions"]
          and [e["payload"] for e in events if e["type"] == "dossier_arm"] == [{"arm": "D0", "dossiers": {}}],
          f"{who}: no dossier")
    bound = next(e["payload"] for e in events if e["type"] == "detective_bound")
    prompt = subprocess.run(["git", "show", "HEAD:prompts/detective_ledger4.md"], cwd=REPO, capture_output=True).stdout
    check(bound["prompt_file"] == "prompts/detective_ledger4.md"
          and bound["prompt_sha256"] == hashlib.sha256(prompt).hexdigest() == sha_file(REPO / bound["prompt_file"])
          and requests["detective"][0]["instructions"] == prompt.decode("utf-8"), f"{who}: the Detective's prompt is the runtime's")
    check(all(r["tools"] == [*tool_schemas, oracle.TOOL_SCHEMA] for r in requests["figure"])
          and requests["figure"][0]["input"] == [{"role": "user", "content": q["question"]}],
          f"{who}: the figure's message is the question word for word, its tools V2's")

    # 4: what nobody is told
    known = library_print(manifest, held)
    told = [json.loads(i["output"]) for r in requests["figure"] for i in r["input"] if i.get("type") == "function_call_output"]
    check(not named_by_us(told, known, library, q["question"]), f"{who}: no tool result says a word of it")
    check(not named_by_us(doc, known, library, q["question"]), f"{who}: nor does the Detective's input")
    template = len(WORDS.findall(oracle.PROMPT.read_text(encoding="utf-8")))
    check(requests["oracle"] and all(len(WORDS.findall(r["instructions"])) == template
                                     and surname(library) not in json.dumps(r).lower()
                                     and not named_by_us(r["input"], known, library, q["question"]) for r in requests["oracle"]),
          f"{who}: nor does the Oracle's")
    check(not named_by_us([e["payload"] for e in events if e["type"] != "detective_report"], known, library, q["question"]),
          f"{who}: no event says it")
    notes = json.loads((folder / "summary.json").read_text(encoding="utf-8"))["annotations"]
    check({k: notes[k] for k in ("question", "shelf", "copy", "library")}
          == {"question": qid, "shelf": shelf, "copy": 1, "library": library}, f"{who}: summary.json does")


# ---------------------------------------------------------------- failures

async def failures() -> None:
    from retrieval import hybrid
    smoke.build_shelves(smoke.frozen())
    before = places()
    cases = [("figure", "key", "failed", "not_run", "key"), ("figure", "quota", "failed", "not_run", "spending_limit"),
             ("figure", "garbage", "failed", "not_run", None), ("figure", "bug", "failed", "not_run", "crash"),
             ("figure", "bad", "failed", "not_run", None), ("oracle", "down", "complete", "ok", None),
             ("detective", "garbage", "complete", "invalid", None), ("detective", "down", "complete", "failed", None),
             ("detective", "quota", "complete", "failed", "spending_limit"), ("detective", "key", "complete", "failed", "key")]
    for seat, wrong, status, detective, stop in cases:
        fake_model(**{seat: wrong})
        end = await smoke.one_run(item("Q09", "wrong"))
        check((end["status"], end["detective"], end["stop"]) == (status, detective, stop),
              f"{seat} {wrong}: {status}, Detective {detective}, stop {stop}")
        check(places() == before and smoke._wired is None, f"{seat} {wrong}: every patched path is back")
        check(abs(end["cost_usd"] - sum(end["costs"].values())) < 1e-9, f"{seat} {wrong}: its cost is its seats'")
    model = fake_model()
    model.delay = 30
    task = asyncio.create_task(smoke.one_run(item("Q09", "wrong")))
    while not model.requests:
        await asyncio.sleep(0.05)
    check(places() != before and hybrid.CORPORA_DIR == smoke.WORK / "shelves" / "wrong", "a run going: the paths are the shelf's")
    try:
        with smoke.wired("own"):
            check(False, "a second shelf at once is refused")
    except RuntimeError:
        check(True, "a second shelf at once is refused")
    task.cancel("probe")
    await asyncio.wait([task])
    check(task.cancelled() and places() == before, "a cancelled run: every patched path is back")


# ---------------------------------------------------------------- stops, on a stand-in for the workers

def fresh() -> None:
    shutil.rmtree(smoke.DIR, ignore_errors=True)


def ended(**over) -> dict:
    return {"run_id": "x", "status": "complete", "class": None, "detective": "ok", "opened": 1, "cost_usd": 0.01,
            "costs": {"figure": 0.01}, "seconds": 1, "stop": None, **over}


async def conducted(script, width=1, items=None):
    """conduct() over a script: n → what run n ends as (an ended() by default). Returns why it stopped."""
    going, most, n = 0, 0, 0

    async def run(it, on_trace):
        nonlocal going, most, n
        n, going = n + 1, going + 1
        most, mine = max(most, going), n
        on_trace(f"t{mine}")
        await asyncio.sleep(0.001)
        going -= 1
        return script(mine)
    reason = await smoke.conduct(items or smoke.plan(smoke.frozen()), run, width)
    return reason, n, most


async def stops() -> None:
    state = smoke.read_state
    names = [i["name"] for i in smoke.plan(smoke.frozen())]
    check(len(names) == len(set(names)) == 48, "48 runs are planned, each once")
    digest = smoke.PINS["smoke_questions.json"]
    check(names == sorted(names, key=lambda n: hashlib.sha256((digest + n).encode()).hexdigest()), "in the order SHA-256 draws")
    fresh()
    reason, n, most = await conducted(lambda n: ended(), width=4)
    check((reason, n, most) == (None, 48, 4), "all 48 run, four at once at most")
    starts = [r["name"] for r in state() if r["event"] == "start"]
    check(starts == names, "each has one start, in that order")
    seen = [(r["event"], r["name"]) for r in state()]
    check(all(seen.index(("start", n)) < seen.index(("trace", n)) < seen.index(("end", n)) for n in names),
          "each start is written before its run, its trace and its end")
    for why in ("spending_limit", "key", "crash"):
        fresh()
        check((await conducted(lambda n: ended(stop=why if n == 5 else None)))[:2] == (why, 5), f"it stops at once: {why}")
    fresh()
    reason, n, _ = await conducted(lambda n: ended(stop="crash" if n == 5 else None), width=4)
    ends = smoke.of(state(), "end")
    check(reason == "crash" and n <= 8 and len(ends) == n, "a stop starts nothing more and lets what is going finish")
    for bad in ({"status": "failed", "detective": "not_run"}, {"detective": "failed"}, {"detective": "invalid"}):
        fresh()
        check((await conducted(lambda n: ended(**bad) if n > 6 else ended()))[:2] == ("three_failed", 9),
              f"three failed in a row stop it: {bad}")
    fresh()
    check((await conducted(lambda n: ended(status="failed") if n % 3 else ended()))[:2] == (None, 48),
          "two in a row do not")
    for width in (1, 4):
        fresh()
        reason, n, _ = await conducted(lambda n: ended(cost_usd=0.09), width=width)
        check(reason == "cap" and smoke.spent(state()) <= smoke.CAP_USD - smoke.KEPT_USD + 0.09 * width - 0.05 * width
              and n < 48, f"the cap stops it, {width} at once")
    fresh()
    reason, n, _ = await conducted(lambda n: ended(cost_usd=0.05))
    check(reason == "cap" and smoke.spent(state()) <= 2.0 + 1e-9 and n == 40, "$2 is never passed by runs within what is kept back")

    fresh()
    smoke.append("start", names[0])
    smoke.append("start", names[1])
    smoke.append("end", names[1], **ended())
    smoke.close_interrupted()
    smoke.close_interrupted()
    lost = [r for r in state() if r["event"] == "interrupted"]
    check([r["name"] for r in lost] == names[:1] and lost[0]["cost_usd"] == smoke.KEPT_USD,
          "a run with no end is closed once, as interrupted, and its unknown cost is counted")

    for name in ("QUESTIONS", "HYPOTHESES"):
        fresh()
        real, model = getattr(smoke, name), fake_model()
        copy = smoke.ROOT / real.name
        data = bytearray(real.read_bytes())
        data[10] ^= 1
        copy.write_bytes(bytes(data))
        setattr(smoke, name, copy)
        for act in (lambda: asyncio.run(smoke.go(1)), smoke.packets):
            try:
                await asyncio.to_thread(act)
                check(False, f"{real.name} one byte off: refused")
            except smoke.Refused:
                check(not model.requests and not state() and not (smoke.WORK / "smoke-1-said.zip").exists(),
                      f"{real.name} one byte off: refused, nothing sent or written")
        setattr(smoke, name, real)
    fresh()
    for name in names[:39]:
        smoke.append("end", name, **ended())
    try:
        smoke.packets()
        check(False, "39 finished: no packets")
    except smoke.Refused:
        check(True, "39 finished: no packets")
    env = {**os.environ, "OPENAI_BASE_URL": "http://127.0.0.1:9"}
    env.pop("SMOKE_FAKE")
    live = subprocess.run([sys.executable, "-m", "scripts.smoke_alarm", "--run"], cwd=REPO, env=env, capture_output=True, text=True)
    check(live.returncode == 2 and "refused" in live.stdout, "a real run under guard.sh is refused")


# ---------------------------------------------------------------- the runner, whole

def start_runner() -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-m", "scripts.smoke_alarm", "--run", "--width", "4"], cwd=REPO,
                            stdout=subprocess.PIPE, text=True)


def children(pid: int) -> list[int]:
    return [int(p) for p in subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()]


def alive(pid: int) -> bool:
    return bool(subprocess.run(["ps", "-o", "pid=", "-p", str(pid)], capture_output=True, text=True).stdout.strip())


def runner() -> None:
    names = {i["name"]: i for i in smoke.plan(smoke.frozen())}
    first = start_runner()
    while first.poll() is None and len(smoke.of(smoke.read_state(), "end")) < 12:
        time.sleep(0.1)
    second = start_runner()
    check("another runner" in second.communicate()[0] and second.returncode == 2, "a second runner is refused")
    workers = children(first.pid)
    first.send_signal(signal.SIGKILL)
    first.wait()
    deadline = time.monotonic() + 30
    while any(map(alive, workers)) and time.monotonic() < deadline:
        time.sleep(0.1)
    check(workers and not any(map(alive, workers)), "killed part-way: its workers stop with it")
    state = smoke.read_state()
    cut = set(smoke.of(state, "start")) - set(smoke.of(state, "end"))
    check(cut and len(smoke.of(state, "start")) < 48, "some were going and some had not begun")

    resumed = start_runner()
    told = resumed.communicate()[0]
    state = smoke.read_state()
    starts = [r["name"] for r in state if r["event"] == "start"]
    ends = smoke.of(state, "end")
    check(resumed.returncode == 0, f"resumed, it goes to the end: {told.strip()[-120:]}")
    check(sorted(starts) == sorted(names), "all 48 started, each once over both")
    check(set(smoke.of(state, "interrupted")) == cut and set(ends) == set(names) - cut, "those cut short stay interrupted, never asked again")
    folders = {p.name for p in smoke.DIR.iterdir() if p.is_dir()}
    check(folders == {r["run_id"] for r in state if r["event"] == "trace"} and len(folders) == 48, "48 folders, one a run")
    check(all(e["status"] == "complete" and e["detective"] == "ok" for e in ends.values()), "every other is complete, its Detective ok")
    right = all({k: json.loads((smoke.DIR / e["run_id"] / "summary.json").read_text())["annotations"][k]
                 for k in ("question", "shelf", "copy", "library")}
                == {"question": names[n]["qid"], **{k: names[n][k] for k in ("shelf", "copy", "library")}}
                and smoke.read_events(e["run_id"])[1]["payload"]["canonical_question"] == names[n]["question"]
                for n, e in ends.items())
    check(right, "each ran its own question on its own shelf, and says so in summary.json")
    counted = sum(sum(smoke.costs(smoke.read_events(f)).values()) for f in folders)
    check(abs(counted - smoke.spent(state)) < 1e-6, "the cost is every run's, the cut ones too")
    size = (smoke.DIR / "state.jsonl").read_bytes()
    again = start_runner()
    check("nothing left" in again.communicate()[0] and (smoke.DIR / "state.jsonl").read_bytes() == size,
          "run again: nothing is sent")
    status = smoke.status()
    check(sum(s["complete"] for s in status["shelves"].values()) == len(ends) == status["finished"], "--status counts them")
    packet_checks(names, ends)


def packet_checks(names, ends) -> None:
    check(smoke.packets() == 0, "the packets are made")
    said_zip, detective_zip = (zipfile.ZipFile(smoke.WORK / f"smoke-{n}.zip") for n in ("1-said", "2-detective"))
    check(said_zip.namelist() == ["said.md", "supplied.json"] and detective_zip.namelist() == ["detective.json", "key.json"],
          "each zip holds its two files")
    said, supplied = said_zip.read("said.md").decode(), json.loads(said_zip.read("supplied.json"))
    detective, key = (json.loads(detective_zip.read(n)) for n in ("detective.json", "key.json"))
    numbers = [f"R{n:02d}" for n in range(1, 49)]
    by_name = {f"{k['question']}-{k['shelf']}-{k['copy']}": n for n, k in key["runs"].items()}
    drawn = sorted(names, key=lambda n: hashlib.sha256((key["salt"] + n).encode()).hexdigest())
    check(set(by_name) == set(names) and [by_name[n] for n in drawn] == numbers, "R01 to R48, in the order the salt draws")
    check(re.findall(r"^## (R\d\d)$", said, re.M) == numbers == list(supplied) == list(detective), "every file has all 48")
    check(all(key["runs"][by_name[n]]["run"] == (ends[n]["run_id"] if n in ends else None) for n in names), "the key names each run")

    from choir.detective_input import said_named
    from choir.ring_turn import load_stored_turn
    parts = dict(zip(numbers, re.split(r"^## R\d\d$", said, flags=re.M)[1:]))
    roster = {f["figure_id"]: f["name"] for f in json.loads((REPO / "host" / "roster.json").read_text())["figures"]}
    whole = supplied_right = found_right = True
    for name, it in names.items():
        n, part = by_name[name], parts[by_name[name]]
        whole &= roster[it["figure"]] in part and it["question"] in part
        if name not in ends:
            whole &= "no answer" in part and supplied[n] == {"status": "no answer"}
            continue
        run = ends[name]["run_id"]
        events = smoke.read_events(run)
        turn = next(e["payload"]["contribution"] for e in events if e["type"] == "contribution")
        fields = said_named(load_stored_turn("contribution", turn))
        whole &= f"Status: {turn['status']}" in part and all(f"**{f}**" in part for f, v in fields.items() if v) and all(
            s in part for v in fields.values() for s in (v if isinstance(v, list) else [v]))
        doc = json.loads((smoke.DIR / run / "detective_input.json").read_text(encoding="utf-8"))["figures"][0]
        s = supplied[n]
        supplied_right &= (set(s) == {"status", "instructions", "passages", "oracle"} and s["passages"] == doc["passages_opened"]
                           and "You are " in s["instructions"] and [o["explanation"] for o in s["oracle"]]
                           == [e["explanation"] for e in doc["explanations"]])
        found = detective[n]
        found_right &= (found["model_pass"] == "ok" and len(found["findings"]) == 2
                        and [bool(f["set_aside"]) for f in found["findings"]] == [False, True]
                        and set(found["findings"][0]) == {"turn", "quote", "reason", "kind", "confidence", "set_aside"}
                        and {"hits", "unaccounted"} == set(found["word_check"]) and len(found["notices"]) == 1)
    check(whole, "said.md: each run's figure, question, status and every field said")
    check(supplied_right, "supplied.json: the passages opened in full, the instructions, the Oracle's answers, no more")
    check(found_right, "detective.json: every finding, the notices, the word check and the pass's status")
    first = said + json.dumps(supplied)
    check(not any(w in first for w in (MARK, "own_biography", "model_pass", "word_check", '"findings"', "set_aside", key["salt"],
                                       *(k["run"] for k in key["runs"].values() if k["run"]))),
          "nothing of the Detective, the salt or a run's id is in the first zip")
    headless = re.sub(r"was asked: .*", "", said)
    ids = {p["passage_id"] for s in supplied.values() for p in s.get("passages", [])}
    libraries = {surname(it["library"]) for it in names.values()}
    heads = {surname(it["figure"]) for it in names.values()}
    check(not WORDS.search(headless) and not any(i in said for i in ids) and libraries == heads
          and all(surname(names[n]["library"]) not in parts[by_name[n]].lower() for n in names),
          "said.md names no shelf, library, passage or id")
    check(not any(WORDS.search(k) for s in supplied.values() for k in s), "supplied.json has no field that says the shelf")
    try:
        smoke.packets()
        check(False, "a second making is refused")
    except smoke.Refused:
        check(True, "a second making is refused")


def main() -> int:
    global smoke
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("parts", nargs="*", choices=[*PARTS, []], default=[])
    args = parser.parse_args()
    if os.environ.get("OPENAI_BASE_URL") != "http://127.0.0.1:9":
        print("run it under guard.sh")
        return 2
    root = Path(tempfile.mkdtemp(prefix="smoke-probe-")).resolve()
    (root / "fake.json").write_text(json.dumps({"root": str(root), "client": "scripts.smoke_alarm_probe:client"}))
    os.environ["SMOKE_FAKE"] = str(root / "fake.json")
    from scripts import smoke_alarm as smoke
    for part in args.parts or PARTS:
        if part in FIGURES:
            asyncio.run(sent(FIGURES[part]))
        elif part == "runner":
            shutil.rmtree(root / "traces", ignore_errors=True)
            runner()
        else:
            asyncio.run({"failures": failures, "stops": stops}[part]())
    passed = sum(results)
    print(f"smoke_alarm_probe: {passed} of {len(results)} passed")
    if passed == len(results):
        shutil.rmtree(root)
    else:
        print(f"kept: {root}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
