"""Asking a question from the page, and watching it live (Phase 10c), offline. No model calls.

    python -m scripts.ask_probe --offline

Each run goes through the app itself over a real local socket (an in-process transport would hold a
whole stream back), on scripts.choir_probe's fakes, with the server's readiness check stubbed
except where it is the thing tested. Traces go to a temporary folder, never to traces/.

     1  ask → doorbells → a complete run; a ring holds run_id, seq and type, and no payload's text
     2  at each ring the view fetched then is at or past that ring's event
     3  the last view before the end is the finished run's view at the same event, script included
     4  the pauses over HTTP: clarify, correction accepted and given, view answered and skipped
     5  the asker's view is in no view, no script and no model request
     6  a pause that times out: the run aborts, its view says so, and a new question is accepted
     7  the reader leaves, mid-run and mid-pause: aborted, no further model call, the place freed
     8  refused before anything starts: a second run, not ready, another site, a malformed body
     9  `now` through a whole run, in order: both topologies, and with a Researcher
    10  a run that fails mid-way: the stream ends, the view says failed, no error text anywhere
    11  run_deliberation --check prints and returns what it did before it was split
    12  the page opens its stream once: no EventSource, no reconnect
    13  readiness: a failure is never kept, a success is
    14  the check starts with the server and holds nothing up; whoever asks meanwhile waits for it,
        and no second one starts; after a failure the next to ask starts another
    15  through a live run with a Researcher and the Oracle: at each ring `now` and `progress` agree
        with the events on disk, and no search is there before its own event
"""

import argparse
import asyncio
from collections import deque
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

import httpx2
import openai
import uvicorn

import app as server
import core.llm as llm
from choir import veneer
from choir.view import build_view, load_names
from core import pause
from core.config import PauseConfig
from core.trace import RunTrace
import scripts.choir_probe as probe
from scripts.pause_probe import (ANSWER, CANONICAL, CLARIFYING, CORRECTED, CORRECTION, HUB, RING,
                                 Queued, triage)
import scripts.run_deliberation as cli
from scripts.skip import Skip, check_tally, closing, tally, verdict

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "frontend" / "view.html"
BEFORE_SPLIT = "f4f21de"  # the commit before --check was split (case 11)
QUESTION = "Should I take the job?"
NAMES = load_names()
POSITION = "zebra-quartz-position"
VIEW = "zebra-quartz-view: I think they should take it."
SECRET = "sk-zebra-quartz-error-token"
ACCEPT = {"accept": True}


class Client(Queued):
    """pause_probe's queued fakes, with every request kept, a token in each position, and an
    optional delay, so a run lasts long enough to be left."""

    def __init__(self):
        super().__init__()
        self.requests, self.delay = [], 0.0

    async def create(self, **request):
        self.requests.append(request)
        await asyncio.sleep(self.delay)
        raw = await super().create(**request)
        if request["text"]["format"]["name"] in ("contribution", "ring_turn"):
            raw.text = raw.text.replace('\\"position\\": \\"', f'\\"position\\": \\"{POSITION} ')
            raw._body = json.loads(raw.text)
        return raw


CLIENT = Client()


def script(triages=None, scores=(HUB,), delay=0.0, **scenario):
    """What the fakes do in the next run."""
    probe.SCENARIO = probe.Scenario(**scenario)
    CLIENT.triage, CLIENT.scores = deque(triages or [triage()]), deque(scores)
    CLIENT.requests, CLIENT.delay = [], delay


class Asked:
    """One question asked over HTTP and followed to the end of its stream."""

    def __init__(self):
        self.rings, self.views, self.text, self.status = [], [], "", None


async def ask(http, answers=None, until=None, fetch=True) -> Asked:
    """Ask, ring by ring. answers: kind → answer, sent over HTTP when that pause opens. until:
    leave (close the connection) at the first ring for which it is true."""
    got = Asked()
    async with http.stream("POST", "/ask", json={"question": QUESTION}) as reply:
        got.status = reply.status_code
        held = ""
        async for chunk in reply.aiter_text():
            got.text += chunk
            held += chunk
            *whole, held = held.split("\n\n")
            for ring in (json.loads(x.removeprefix("data: ")) for x in whole):
                got.rings.append(ring)
                if fetch:
                    view = (await http.get(f"/view/runs/{ring['run_id']}")).json()
                    got.views.append(view)
                    opened = [p for p in view["view"]["pauses"] if p["open"]]
                    if ring["type"] == "awaiting_user" and opened:
                        kind = opened[0]["kind"]
                        if kind in (answers or {}):
                            sent = await http.post(f"/run/{ring['run_id']}/respond", json={
                                "kind": kind, "answer": answers[kind]})
                            assert sent.status_code == 200, sent.text
                if until and until(ring):
                    return got
    return got


def folder(got) -> Path:
    return server.TRACES_DIR / got.rings[0]["run_id"]


def events_of(got) -> list[dict]:
    return [json.loads(x) for x in (folder(got) / "events.jsonl").read_text().splitlines()]


async def finished(got) -> dict:
    """The run's summary, once its own clean-up has written it."""
    for _ in range(200):
        if (folder(got) / "summary.json").is_file():
            return json.loads((folder(got) / "summary.json").read_text())
        await asyncio.sleep(0.02)
    return {"status": "never finished"}


def runs() -> int:
    return sum(d.is_dir() for d in server.TRACES_DIR.iterdir())


def check(ok, miss, misses):
    if not ok:
        misses.append(miss)


ALL = {"clarify": ANSWER, "correction": ACCEPT, "view": VIEW}


# ---------------------------------------------------------------- cases


async def case_1_2_3(http):
    m1, m2, m3 = [], [], []
    for scores in ((HUB,), (RING,)):
        error = openai.APIConnectionError(message=SECRET, request=probe.REQUEST)
        script(scores=scores, errors={("plato", 1): [error, error]})  # one figure fails: degraded
        got = await ask(http, ALL)
        summary = await finished(got)
        check(summary["status"] == "complete" and got.rings[-1]["type"] == "run_complete",
              f"status {summary['status']}, last ring {got.rings[-1]}", m1)
        check(all(set(r) == {"run_id", "seq", "type"} for r in got.rings), "a ring holds more", m1)
        check([r["seq"] for r in got.rings] == list(range(1, len(got.rings) + 1)),
              "rings missing or out of order", m1)
        held = (folder(got) / "events.jsonl").read_text()
        for token in (POSITION, VIEW, SECRET):
            check(token in held, f"the probe's own trace lacks {token}", m1)
            check(token not in got.text, f"the stream carries {token}", m1)
        for ring, view in zip(got.rings, got.views):
            seen = view["view"]["run"]["upto_seq"]
            check(seen >= ring["seq"], f"ring {ring['seq']}: the view is at {seen}", m2)
        last = next(v for v in reversed(got.views) if v["view"]["run"]["status"] == "running")
        seq = last["view"]["run"]["upto_seq"]
        after = (await http.get(f"/view/runs/{got.rings[0]['run_id']}?upto={seq}")).json()
        for part in ("view", "script"):
            check(json.dumps(last[part]) == json.dumps(after[part]),
                  f"the {part} at {seq} differs once the run is over", m3)
    return m1, m2, m3


async def case_4(http):
    m = []
    script([triage("clarify"), triage(), triage(canonical=CORRECTED)], scores=(HUB, HUB))
    got = await ask(http, {**ALL, "correction": {"correction": CORRECTION}})
    check((await finished(got))["status"] == "complete", "corrected: not complete", m)
    shown = [[(p["kind"], p["open"]) for p in v["view"]["pauses"]] for v in got.views]
    for kind in ALL:
        states = [dict(s).get(kind) for s in shown]
        check(True in states, f"{kind} was never open", m)
        check(states[-1] is False, f"{kind} is still open at the end", m)
    vias = [e["payload"]["via"] for e in events_of(got) if e["type"] == "user_response"]
    check(vias == ["http"] * 3, f"answered via {vias}", m)
    clarify, corrected, view = got.views[-1]["view"]["pauses"]
    check(clarify["asked"] == CLARIFYING and clarify["answer"] == ANSWER, f"clarify {clarify}", m)
    check(corrected["correction"] == CORRECTION and view["answer"] == "answered", "replies", m)
    proposal = corrected["proposal"]
    check(proposal["canonical_question"] == CANONICAL and proposal["topology"] == "hub_and_spoke"
          and [c["name"] for c in proposal["cast"]] == [NAMES[f] for f in probe.CAST],
          f"proposal {proposal}", m)
    check(corrected["timeout_s"] == pause.PAUSE.timeout_s and corrected["asked_at"], "no clock", m)
    seen = nows(events_of(got))
    after = seen[seen.index("waiting", seen.index("casting")) + 1:]
    check("triage" in after, f"a correction does not go back to triage: {seen}", m)
    script()
    got = await ask(http, {"correction": ACCEPT, "view": ""})
    check((await finished(got))["status"] == "complete", "skipped: not complete", m)
    check([p["answer"] for p in got.views[-1]["view"]["pauses"]] == ["accepted", "skipped"],
          f"pauses {got.views[-1]['view']['pauses']}", m)
    return m


async def case_5(http):
    m = []
    script(scores=(RING,))
    got = await ask(http, ALL)
    summary = await finished(got)
    check(summary["status"] == "complete", f"status {summary['status']}", m)
    check(VIEW in (folder(got) / "events.jsonl").read_text(), "the view answer is not recorded", m)
    check("zebra-quartz-view" not in json.dumps(got.views), "in a view or a script", m)
    check("zebra-quartz-view" not in json.dumps(CLIENT.requests), "in a model request", m)
    check(len(CLIENT.requests) > 10, "no model requests were kept", m)
    return m


async def free(http, label, m):
    """A new question is accepted, and runs to its end."""
    script()
    again = await ask(http, ALL, fetch=True)
    check(again.status == 200, f"{label}: a new question is refused ({again.status})", m)


async def case_6(http):
    m, kept = [], pause.PAUSE
    pause.PAUSE = PauseConfig(timeout_s=0.3)
    try:
        script()
        got = await ask(http, {})
    finally:
        pause.PAUSE = kept
    summary = await finished(got)
    check(summary["status"] == "aborted" and got.rings[-1]["type"] == "run_aborted",
          f"status {summary['status']}, last ring {got.rings[-1]}", m)
    view = (await http.get(f"/view/runs/{got.rings[0]['run_id']}")).json()["view"]
    check((view["run"]["status"], view["now"]) == ("aborted", None), f"view {view['run']}", m)
    check(not any(p["open"] for p in view["pauses"]), "a pause is open after the run ended", m)
    await free(http, "after a timeout", m)
    return m


async def case_7(http):
    m = []
    for label, leave in (("mid-run", lambda r: r["type"] == "figure_bound"),
                         ("mid-pause", lambda r: r["type"] == "awaiting_user")):
        script(delay=0.15)
        got = await ask(http, ALL if label == "mid-run" else {}, until=leave)
        summary = await finished(got)
        events = events_of(got)
        check(summary["status"] == "aborted" and events[-1]["type"] == "run_aborted",
              f"{label}: {summary['status']}, {events[-1]['type']}", m)
        calls = len(CLIENT.requests)
        await asyncio.sleep(0.5)
        check(len(CLIENT.requests) == calls, f"{label}: the model was called after the reader left",
              m)
        check(pause.open_runs() == {}, f"{label}: still open {pause.open_runs()}", m)
        await free(http, label, m)
    return m


async def case_8(http):
    m = []
    body = {"question": QUESTION}
    script(delay=0.05)
    first = asyncio.create_task(ask(http, ALL))
    for _ in range(100):
        await asyncio.sleep(0.02)
        if runs() and server._asking:
            break
    before = runs()
    second = await timed(http, body)
    check(second == 409, f"a second question: {second}", m)
    got = await first
    check((await finished(got))["status"] == "complete", "the first run was harmed", m)
    before = runs()

    async def stub():
        return ["plato: no cache"]
    kept, server.not_ready = server.not_ready, stub
    try:
        refused = await timed(http, body, whole=True)
    finally:
        server.not_ready = kept
    check(refused[0] == 503 and "plato: no cache" in refused[1], f"not ready: {refused}", m)
    for site in ("cross-site", "same-site", "none"):
        status = await timed(http, body, headers={"Sec-Fetch-Site": site})
        check(status == 403, f"Sec-Fetch-Site {site}: {status}", m)
    for label, bad in (("empty", {"question": "  \n "}), ("missing", {}), ("extra", {**body, "arm": "D0"}),
                       ("too long", {"question": "x" * 4001}), ("not text", {"question": 4})):
        status = await timed(http, bad)
        check(status == 422, f"{label}: {status}", m)
    check(runs() == before, f"{runs() - before} run folder(s) made by refused questions", m)
    script()
    status = await timed(http, {"question": "x" * 4000}, headers={"Sec-Fetch-Site": "same-origin"})
    check(status == 200, f"4,000 characters from the page itself: {status}", m)
    return m


async def timed(http, body, headers=None, whole=False):
    """The status of one POST /ask, leaving at once if it was accepted."""
    async with http.stream("POST", "/ask", json=body, headers=headers or {}) as reply:
        if reply.status_code != 200:
            text = (await reply.aread()).decode()
            return (reply.status_code, text) if whole else reply.status_code
        async for _ in reply.aiter_text():
            break
    for _ in range(100):  # it was let in: wait until its place is free again
        if not server._asking and not pause.open_runs():
            break
        await asyncio.sleep(0.02)
    return (200, "") if whole else 200


def nows(events) -> list[str | None]:
    """What `now` says over every prefix, each change once."""
    out: list = []
    for n in range(1, len(events) + 1):
        now = build_view(events[:n], NAMES)["now"]
        if not out or out[-1] != now:
            out.append(now)
    return out


async def case_9(http):
    m = []
    host = ["triage", "scoring", "casting", "waiting", "casting", "gathering", "waiting",
            "gathering"]
    rest = ["deliberating", "editing", "detecting", None]
    for label, scores in (("private rooms", (HUB,)), ("chat", (RING,))):
        script(scores=scores)
        got = await ask(http, ALL)
        seen = nows(events_of(got))
        check(seen == host + rest, f"{label}: {seen}", m)
    gaps = {"factual_gaps": probe.TRIAGE_RESEARCH["factual_gaps"]}
    script([{**triage(), **gaps}], scores=(HUB, HUB), research=True)
    got = await ask(http, ALL)
    seen = nows(events_of(got))
    check(seen == ["triage", "scoring", "researching", *host[1:], *rest], f"researched: {seen}", m)
    script([triage("clarify"), {**triage(), "outcome": "answer_directly", "direct_answer": "Yes.",
                                "canonical_question": None, "answer_criterion": None,
                                "factual_posture": None}])
    got = await ask(http, ALL)
    seen = nows(events_of(got))
    check(seen == ["triage", "waiting", "triage", None], f"answered by the Host: {seen}", m)
    said = {code: veneer.NOW.get(code) for code in (*host, *rest[:-1], "researching")}
    check([c for c, line in said.items() if line is None] == ["waiting", "deliberating", "editing"],
          f"codes without a line {said}", m)
    return m


async def case_10(http):
    m = []
    script(scores=(RING,), errors={("plato", 1): [RuntimeError(SECRET)]})  # our own bug: it stops
    got = await ask(http, ALL)
    summary = await finished(got)
    check(summary["status"] == "failed" and got.rings[-1]["type"] == "run_failed",
          f"status {summary['status']}, last ring {got.rings[-1]}", m)
    check(SECRET in (folder(got) / "events.jsonl").read_text(), "the probe's error is not there", m)
    final = (await http.get(f"/view/runs/{got.rings[0]['run_id']}")).json()
    check(final["view"]["run"]["status"] == "failed", "the view does not say failed", m)
    check(SECRET not in got.text + json.dumps(got.views) + json.dumps(final), "error text shown", m)
    await free(http, "after a failure", m)
    return m


def case_11():
    """(where, misses): --check, before and after the split, passing and failing."""
    m = []
    old = subprocess.run(["git", "show", f"{BEFORE_SPLIT}:scripts/run_deliberation.py"], cwd=ROOT,
                         capture_output=True, text=True)
    if old.returncode:
        return Skip(f"commit {BEFORE_SPLIT} is not in this clone"), m
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "before.py"
        path.write_text(old.stdout, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("run_deliberation_before", path)
        before = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(before)

    def told(module, preflight, get_model, unbuilt):
        kept = module.load_roster, module.horizon_preflight, module.vectors.get_model
        module.load_roster = lambda *_, **__: list(probe.MACHINE_FOUR)
        module.horizon_preflight = preflight
        module.vectors.get_model = get_model
        probe.STATE["unbuilt"] = unbuilt
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = module.check()
        finally:
            module.load_roster, module.horizon_preflight, module.vectors.get_model = kept
            probe.STATE["unbuilt"] = set()
        return code, out.getvalue()

    def stale():
        raise RuntimeError("horizon preflight: plato: compiled file is stale")

    def no_model():
        raise OSError("not in the local cache")
    fine, model = (lambda: None), (lambda: probe.MODEL)
    for label, want, *how in (("passing", 0, fine, model, set()),
                              ("failing", 1, stale, model, {"plato"}),
                              ("no model", 1, fine, no_model, set())):
        was, now = told(before, *how), told(cli, *how)
        check(was == now, f"{label}: before {was}, now {now}", m)
        check(now[0] == want and now[1].strip() != "", f"{label}: {now}", m)
    return None, m


def case_12():
    m, source = [], PAGE.read_text(encoding="utf-8")
    check("EventSource" not in source, "the page uses EventSource, which reconnects", m)
    check(len(re.findall(r"fetch\('/ask'", source)) == 1, "not exactly one place opens a run", m)
    check(len(re.findall(r"\bsend\(\)", source)) == 3,  # its definition, the button, the keys
          "something else asks", m)
    return m


async def case_13(http):
    m, calls = [], []
    results = deque([["plato: no cache"], None, [], ["never reached"]])

    def stub(say):
        calls.append(1)
        say("the model is missing")
        return results.popleft()
    with unchecked(stub):
        got = [(await http.get("/ask/ready")).json() for _ in range(5)]
    want = [{"ready": False, "problems": ["plato: no cache"]},
            {"ready": False, "problems": ["the model is missing"]}, *[{"ready": True}] * 3]
    check(got == want, f"answers {got}", m)
    check(len(calls) == 3, f"checked {len(calls)} times, not 3", m)
    return m


async def case_14(http):
    m, calls, release = [], [], threading.Event()
    results = deque([["plato: no cache"], []])

    def slow(say):
        calls.append(threading.current_thread().name)
        release.wait(10)
        return results.popleft()

    async def status():
        return (await http.get("/ask/ready?wait=false")).json()
    kept, server.get_model = server.get_model, lambda: None
    try:
        with unchecked(slow):
            check(await status() == {"ready": False, "checking_s": None}, "a check before one began", m)
            check(not calls, "asking for the status starts a check", m)
            async with server.lifespan(server.app):
                await asyncio.sleep(0.1)
                check(len(calls) == 1, f"{len(calls)} checks began with the server", m)
                started = time.monotonic()
                page = await http.get("/view")
                check(page.status_code == 200 and time.monotonic() - started < 1,
                      "browsing waits for the check", m)
                waiting = [asyncio.create_task(http.get("/ask/ready")) for _ in range(3)]
                await asyncio.sleep(0.2)
                check(not any(w.done() for w in waiting), "an answer before the check is over", m)
                now = await status()
                check(now["ready"] is False and (now["checking_s"] or 0) > 0, f"the status {now}", m)
                leaver = asyncio.create_task(http.get("/ask/ready", timeout=0.1))
                await asyncio.gather(leaver, return_exceptions=True)  # leaves: the check goes on
                release.set()
                got = [(await w).json() for w in waiting]
                check(got == [{"ready": False, "problems": ["plato: no cache"]}] * 3, f"{got}", m)
                check(len(calls) == 1, f"{len(calls)} checks for one start and four askers", m)
                got = [(await http.get("/ask/ready")).json() for _ in range(2)]
                check(got == [{"ready": True}] * 2 and len(calls) == 2,
                      f"after a failure: {got}, {len(calls)} checks", m)
                check(await status() == {"ready": True, "checking_s": None}, "the last status", m)
                check(all(name.startswith("model") for name in calls),
                      f"the check ran on {calls}, not the model's owner thread", m)
            check(server._stopping, "shutting down does not tell the check", m)
    finally:
        server.get_model, server._stopping = kept, False

    def talks(say):
        say("plato")
        calls.append("went on")
        return []
    server._stopping = True
    try:
        with unchecked(talks):
            calls.clear()
            got = await REAL_NOT_READY()
        check(len(got) == 1 and "stopping" in got[0] and not calls, f"while stopping: {got} {calls}", m)
    finally:
        server._stopping = False
    return m


async def case_15(http):
    m = []
    gaps = {"factual_gaps": probe.TRIAGE_RESEARCH["factual_gaps"]}
    script([{**triage(), **gaps}], scores=(RING, RING), research=True, delay=0.02)
    got = await ask(http, ALL)
    check((await finished(got))["status"] == "complete", "not complete", m)
    events = events_of(got)
    for ring, reply in zip(got.rings, got.views):
        view = reply["view"]
        disk = build_view(events[:view["run"]["upto_seq"]], NAMES)
        for key in ("now", "progress"):
            check(view[key] == disk[key], f"ring {ring['seq']}: {key} {view[key]}, disk {disk[key]}", m)
        sent = [e["payload"]["query"] for e in events[:view["run"]["upto_seq"]]
                if e["type"] == "research_query"]
        shown = [s["query"] for s in (view["progress"]["research"] or {"searches": []})["searches"]]
        check(shown == sent, f"ring {ring['seq']}: searches {shown}, sent {sent}", m)
    last = got.views[-1]["view"]["progress"]
    check(last["research"]["state"] == "done" and last["research"]["facts"] == 2
          and all(s["results"] is not None and s["opened"] for s in last["research"]["searches"]),
          f"at the end {last}", m)
    asked = [v for v in got.views if any(q["outcome"] == "waiting" for t in v["view"]["turns"]
                                         for q in t["private"]["oracle"])]
    check(asked and all(v["script"]["asks"] for v in asked), "no request to the Oracle was seen", m)
    check(got.views[-1]["script"]["asks"] is None, "the Oracle is still asked at the end", m)
    return m


REAL_NOT_READY = server.not_ready


@contextlib.contextmanager
def unchecked(find_problems):
    """The server as it starts: nothing checked, and this in place of the real check."""
    names = ("find_problems", "not_ready", "_ready", "_checking")
    kept = [getattr(server, n) for n in names]
    for name, value in zip(names, (find_problems, REAL_NOT_READY, False, None)):
        setattr(server, name, value)
    try:
        yield
    finally:
        for name, value in zip(names, kept):
            setattr(server, name, value)


@contextlib.asynccontextmanager
async def serving():
    """The app on a free local port in this loop, on the fakes, its traces in a temporary folder."""
    with tempfile.TemporaryDirectory() as tmp:
        terms = Path(tmp) / "terms.txt"  # never the real terms
        terms.write_text(f"{probe.IDENTITY_TERM}\n", encoding="utf-8")
        root = Path(tmp) / "traces"
        root.mkdir()
        restore = probe.install_fakes()
        kept = (llm._client, server.TRACES_DIR, server.not_ready, RunTrace.__init__.__defaults__,
                os.environ.get("AGENT_CHOIR_IDENTITY_TERMS"))

        async def ready():
            return []
        create = type("Responses", (), {"with_raw_response": CLIENT})()
        llm._client = type("OpenAI", (), {"responses": create})()
        server.TRACES_DIR, server.not_ready = root, ready
        RunTrace.__init__.__defaults__ = (root,)  # relay builds its trace at the default root
        os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
        web = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=0, lifespan="off",
                                            log_level="critical"))
        task = asyncio.create_task(web.serve())
        try:
            while not web.started:
                await asyncio.sleep(0.01)
            port = web.servers[0].sockets[0].getsockname()[1]
            async with httpx2.AsyncClient(base_url=f"http://127.0.0.1:{port}",
                                          timeout=30) as client:
                yield client
        finally:
            web.should_exit = True
            await task
            llm._client, server.TRACES_DIR, server.not_ready = kept[:3]
            RunTrace.__init__.__defaults__ = kept[3]
            if kept[4] is None:
                os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
            else:
                os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = kept[4]
            restore()


async def offline() -> int:
    rows = []

    async def run(labels, coro):
        server._asking = False  # a case that leaks the place fails itself, not the next one
        try:
            result = await asyncio.wait_for(coro, 60)
        except Exception as error:  # a case that crashes is a failing case
            result = [f"raised {error!r}"] if len(labels) == 1 else [[f"raised {error!r}"]] * 3
        rows.extend((label, None, m) for label, m in
                    zip(labels, [result] if len(labels) == 1 else result))
    started = time.monotonic()
    async with serving() as http:
        await run(("1 doorbells to a complete run, nothing else in the stream",
                   "2 the file is never behind the bell",
                   "3 the last live view is the finished run's"), case_1_2_3(http))
        await run(("4 the three pauses over HTTP",), case_4(http))
        await run(("5 the asker's view reaches nothing",), case_5(http))
        await run(("6 a pause that times out",), case_6(http))
        await run(("7 the reader leaves",), case_7(http))
        await run(("8 refused before anything starts",), case_8(http))
        await run(("9 what is happening now",), case_9(http))
        await run(("10 a run that fails mid-way",), case_10(http))
        try:
            rows.append(("11 --check is as it was", *case_11()))
        except Exception as error:
            rows.append(("11 --check is as it was", None, [f"raised {error!r}"]))
        rows.append(("12 the page never reconnects", None, case_12()))
        await run(("13 readiness: a failure is never kept, a success is",), case_13(http))
        await run(("14 the check starts with the server, and only once",), case_14(http))
        await run(("15 now and progress, ring by ring",), case_15(http))
    for label, where, misses in rows:
        print(f"{verdict(where, misses)}  {label}"
              + (f"  ·  {where.reason}" if isinstance(where, Skip) else ""))
        for miss in misses[:5]:
            print(f"      {miss[:400]}")
    counts = tally(rows)
    problems = check_tally(rows, counts)
    for problem in problems:
        print(f"FAIL  tally: {problem}")
    print("\n" + closing(len(rows), counts, problems,
                         f"0 model calls · {time.monotonic() - started:.0f} s"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(asyncio.run(offline()))
