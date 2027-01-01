"""The offline proof of a document from the page, and of the Writer (V2.1). The app itself over a local socket, on
scripts.document_run_probe's fake model and its invented documents; the page's own code in a JavaScript engine.

    source guard.sh; python -m scripts.writer_probe --offline [PART ...]     # free to run side by side

    plain     /ask without a document: the request, the run, its view and its report, against the code of BASE
    routes    a document in, the record the command line makes; refusals; stopped while reading; nothing kept or logged
    facts     numbers and names that came from nowhere, both ways
    gaps      brackets that ask, that only state, and that the old piece had: counted, checked and drawn, both ways
    checks    each other check on the Writer's answer, both ways
    input     what the Writer is sent, and the source run's files afterwards
    failed    a call that fails, is stopped or can't be read; one at a time; what may not be asked
    tab       the box and the recommendations, drawn by the page's own code: the button that leads there, the length
              held, everything escaped, each failed check beside its recommendation

`--plain-ask` and `--draw` are what the first part runs in each of the two trees.
"""

import argparse
import asyncio
import base64
import contextlib
import gc
import hashlib
from html import unescape
import io
import json
import logging
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile

import scripts.choir_probe as probe
import scripts.document_run_probe as drp
from scripts import offline_traces

REPO = Path(__file__).resolve().parent.parent
BASE = "f09463b"  # the last commit before the page could take a document
PAGE = REPO / "frontend" / "view.html"
RESULTS, check, MARK = drp.RESULTS, drp.check, drp.MARK
VIEW = "zebra-quartz-view: I think it will do."
ANSWERS = {"correction": {"accept": True}, "view": VIEW}
FILE_NAME = "vexillum-private-draft.docx"


# ---------------------------------------------------------------- the app, on the fakes

class Model(drp.Model):
    """The deliberation's fakes, and a Writer. writer(message) → its answer, an error to raise, or a wait. asker(message)
    the same, for the call before the draft: unless told otherwise everything is to rewrite, and nothing is asked."""

    def __init__(self, *args, writer=None, asker=None, **more):
        super().__init__(*args, **more)
        self.writer, self.asker = writer, asker or sorts()

    async def create(self, *, timeout=None, **request):
        if drp.seat(request) not in ("writer_output", "writer_asking"):
            return await super().create(timeout=timeout, **request)
        self.sent.append(json.loads(json.dumps(request)))
        got = (self.writer if drp.seat(request) == "writer_output" else self.asker)(json.loads(request["input"][0]["content"]))
        if asyncio.iscoroutine(got):
            got = await got
        if isinstance(got, Exception):
            raise got
        return probe.FakeRaw({"output": [probe.message(got)]}, request)


def sorts(kinds=None, questions=(), to_do=()):
    """An asker: each comment `rewrite`, or what kinds says of it."""
    return lambda sent: {"sorted": [{"id": c["id"], "kind": (kinds or {}).get(c["id"], "rewrite")} for c in sent["comments"]],
                         "questions": list(questions), "to_do": list(to_do)}


async def drafted(http, run_id, notes, answers=(), until=None):
    """Asking, then the draft, as the page does it: what `follow` gives of the draft, or of the asking where it is refused."""
    status, rings, detail = await follow(http, f"/view/runs/{run_id}/asking", {"notes": notes})
    if status != 200 or rings[-1]["type"] != "run_complete":
        return status, rings, detail
    return await follow(http, f"/view/runs/{run_id}/write", {"asking": rings[0]["run_id"], "answers": list(answers)}, until)


@contextlib.asynccontextmanager
async def serving(model):
    import httpx2
    import uvicorn
    import app as server
    kept = server.TRACES_DIR, server.not_ready, server._asking

    async def ready():
        return []
    with drp.faked(model):
        server.TRACES_DIR, server.not_ready, server._asking = offline_traces.root(), ready, False
        server._listed.clear()
        web = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=0, lifespan="off", log_level="critical"))
        task = asyncio.create_task(web.serve())
        try:
            while not web.started:
                await asyncio.sleep(0.01)
            port = web.servers[0].sockets[0].getsockname()[1]
            async with httpx2.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=60) as client:
                yield server, client
        finally:
            web.should_exit = True
            await task
            server.TRACES_DIR, server.not_ready, server._asking = kept


async def follow(http, url, body, until=None):
    """(status, rings, the refusal's detail). Answers each pause; until: leave at the first ring it is true of."""
    rings, held = [], ""
    async with http.stream("POST", url, json=body) as reply:
        if reply.status_code != 200:
            await reply.aread()
            return reply.status_code, [], reply.json().get("detail")
        async for chunk in reply.aiter_text():
            *whole, held = (held + chunk).split("\n\n")
            for r in (json.loads(x.removeprefix("data: ")) for x in whole):
                rings.append(r)
                if r["type"] == "awaiting_user":
                    view = (await http.get(f"/view/runs/{r['run_id']}")).json()["view"]
                    kind = next((p["kind"] for p in view["pauses"] if p["open"]), None)
                    if kind:
                        await http.post(f"/run/{r['run_id']}/respond", json={"kind": kind, "answer": ANSWERS[kind]})
                if until and until(r):
                    return 200, rings, None
    return 200, rings, None


async def ended(run_id) -> dict:
    path = offline_traces.root() / run_id / "summary.json"
    for _ in range(300):
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        await asyncio.sleep(0.02)
    return {"status": "never finished"}


def events_of(run_id) -> list[dict]:
    return [json.loads(x) for x in (offline_traces.root() / run_id / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def payload(events, kind):
    return next((e["payload"] for e in events if e["type"] == kind), None)


def folders() -> set[str]:
    return {d.name for d in offline_traces.root().iterdir()}


def hashes(run_id) -> dict[str, str]:
    folder = offline_traces.root() / run_id
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


# ---------------------------------------------------------------- a source run to write for

def named_points(text):
    """One figure says another's name, and its own; one gives a name and a number the document hasn't."""
    good, money = drp.good_points(text), drp.place_of(text, "One gift pays")
    first, second = probe.CAST[:2]
    a, b = probe.NAMES[first], probe.NAMES[second]

    def make(fid, round, opened):
        out = good(fid, round, opened)
        if fid == first:
            out[1]["point"] = f"I, {a}, hold with {b} that Periander would ask for ninety crowns. <img src=x onerror=alert(1)>"
        return out
    return make


async def source_run(server, http, model, data=None) -> str:
    status, rings, detail = await follow(http, "/ask", {"question": drp.QUESTION, "document": b64(data or drp.village())})
    if status != 200 or (await ended(rings[0]["run_id"]))["status"] != "complete":
        raise RuntimeError(f"no source run: {status} {detail}")
    return rings[0]["run_id"]


def writes(change=None, not_changed=(), text=None):
    """A Writer that answers every note in one change to the gift's piece, unless told otherwise."""
    def answer(sent):
        place = drp.place_of(sent["document"], "One gift pays")
        return {"changes": [{"place": place, "kind": "replace", "comments": [c["id"] for c in sent["comments"] if c["id"] not in
                                                                              {n["comment"] for n in not_changed}],
                             "text": text or f"One gift pays for the first winter of the {MARK} room. The second needs [how much?].",
                             "why": "The second winter had no money.", **(change or {})}], "not_changed": list(not_changed)}
    return answer


# ---------------------------------------------------------------- the first rule

async def plain_ask(out: Path) -> None:
    """One question of each topology over HTTP, without a document, as this tree's code runs it."""
    result = {}
    with offline_traces.into(out.parent):
        for name, scores in (("hub", drp.HUB), ("ring", drp.RING)):
            model = drp.Model(scores, triage=probe.TRIAGE, rounds=3)
            async with serving(model) as (_, http):
                status, rings, _ = await follow(http, "/ask", {"question": drp.QUESTION, "detail": "one_paragraph", "stance": "collegiate"})
                run_id = rings[0]["run_id"]
                summary = await ended(run_id)
                refused = [(await http.post("/ask", **k)).status_code for k in (
                    {"json": {"question": ""}}, {"json": {"question": "q", "detail": "x"}}, {"json": {"question": "q"}, "headers": {"sec-fetch-site": "cross-site"}})]
            grouped: dict[str, list] = {}
            for e in events_of(run_id):  # lanes run at once: each one's own order is what is fixed
                grouped.setdefault(f"{e['role']} {e['figure']}", []).append({"type": e["type"], "round": e["round"], "payload": drp.settled(
                    {k: v for k, v in e["payload"].items() if k != "sha256" or e["type"] not in drp.OF_FILES})})
            folder = out.parent / run_id
            result[name] = {"status": [status, summary["status"]], "refused": refused, "run": run_id, "events": grouped,
                            "summary": drp.settled(summary), "rings": sorted(r["type"] for r in rings), "ring keys": sorted(rings[0]),
                            "requests": sorted((drp.settled(r) for r in model.sent), key=lambda r: json.dumps(r, sort_keys=True)),
                            "files": sorted(p.name for p in folder.iterdir())}
    out.write_text(json.dumps(result), encoding="utf-8")


def draw(folder: Path, out: Path) -> None:
    """The view and the report of one saved run, by this tree's code."""
    from choir.scorecard import build_scorecard
    from choir.view import load_view
    from scripts.run_report import render, render_run
    out.write_text(json.dumps([load_view(folder), render_run(folder), render(build_scorecard(folder), embedded=True)], ensure_ascii=False), encoding="utf-8")


def part_plain() -> None:
    from unittest import mock
    with tempfile.TemporaryDirectory(prefix="writer-plain-") as d, mock.patch.object(drp, "BASE", BASE):
        d = Path(d).resolve()
        trees = {"base": drp.base_tree(d), "now": REPO}
        (trees["base"] / "scripts" / Path(__file__).name).write_text(Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")

        def begin(tree, *args):
            return subprocess.Popen([sys.executable, "-m", "scripts.writer_probe", "--offline", *map(str, args)], cwd=trees[tree],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for name in trees:
            (d / f"runs-{name}").mkdir()
        going = {name: begin(name, "--plain-ask", d / f"runs-{name}" / "out.json") for name in trees}
        for name, p in going.items():
            said = p.communicate()[0]
            check(p.returncode == 0, f"plain: {name}: both questions were asked over HTTP", said[-600:])
        if any(p.returncode for p in going.values()):
            return
        base, now = (json.loads((d / f"runs-{n}" / "out.json").read_text()) for n in ("base", "now"))
        for name in base:
            b, n = base[name], now[name]
            check(n["status"] == [200, "complete"], f"plain, {name}: it ran to the end", n["status"])
            for key in ("requests", "events", "summary", "files", "rings", "ring keys", "refused"):
                check(not drp.differences(b[key], n[key]), f"plain, {name}: the same {key}", drp.differences(b[key], n[key])[:6])
            drawn = {t: begin(t, "--draw", d / "runs-now" / n["run"], d / f"{name}-{t}.json") for t in trees}
            said = {t: p.communicate()[0][-300:] for t, p in drawn.items()}
            check(all(p.returncode == 0 for p in drawn.values()) and (d / f"{name}-base.json").read_bytes() == (d / f"{name}-now.json").read_bytes(),
                  f"plain, {name}: its view and its report, byte for byte", said)


# ---------------------------------------------------------------- the routes

async def counted(server, path: str, chunk: bytes, most: int, headers=()):
    """(status, chunks taken) of a body sent bit by bit straight into the app, `most` chunks long."""
    taken, status = 0, []

    async def receive():
        nonlocal taken
        taken += 1
        return {"type": "http.request", "body": chunk, "more_body": taken < most}

    async def send(message):
        if message["type"] == "http.response.start":
            status.append(message["status"])
    await server.app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "path": path, "raw_path": path.encode(),
                      "root_path": "", "scheme": "http", "query_string": b"", "headers": [(b"content-type", b"application/json"), *headers],
                      "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 1)}, receive, send)
    return status[0], taken


async def part_routes() -> None:
    from document.carry import load
    from document.read import title_of
    data, held = drp.village(), drp.held()
    model = Model(drp.HUB, drp.good_points(held.given.text), drp.alone)
    logged = io.StringIO()
    handler, root = logging.StreamHandler(logged), logging.getLogger()
    root.addHandler(handler)
    level, _ = root.level, root.setLevel(logging.DEBUG)
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            async with serving(model) as (server, http):
                before = folders()
                gc.collect()
                had = sum(type(o).__name__ in ("Held", "Document", "RunDocument") for o in gc.get_objects())
                reply = await http.post("/document/read", content=data)
                got = reply.json()
                bad = await http.post("/document/read", content=b"not a document " + MARK.encode())
                gc.collect()
                kept = sum(type(o).__name__ in ("Held", "Document", "RunDocument") for o in gc.get_objects())
                nothing = folders() == before and not model.sent
                other = [(await http.post(u, content=c, headers={"sec-fetch-site": s})).status_code for s in ("cross-site", "same-site", "none")
                         for u, c in (("/document/read", data), ("/ask", json.dumps({"question": "q", "document": b64(data)})), ("/view/runs/x/write", "{}"))]
                own = (await http.post("/document/read", content=data, headers={"sec-fetch-site": "same-origin"})).status_code
                meg = b"x" * (1 << 20)
                big = [await counted(server, "/document/read", meg, 400), await counted(server, "/ask", meg, 400)]
                stopped = await counted(server, "/document/read", meg, 400, ((b"sec-fetch-site", b"cross-site"),))
                asks = [(await http.post("/ask", json={"question": "q", "document": x})) for x in ("not base64!", b64(b"not a document"))]
                free = server._asking is False and folders() == before and not model.sent
                run_id = await source_run(server, http, model, data)
                extra = (await http.post("/ask", content=json.dumps({"question": "q" * 4001, "document": b64(data)}))).status_code
    finally:
        root.removeHandler(handler)
        root.setLevel(level)
    parts = [{"id": p.id, "title": title_of(p), "depth": len(p.under)} for p in held.record.parts]
    check(reply.status_code == 200 and [{k: p[k] for k in ("id", "title", "depth")} for p in got["parts"]] == parts and got["words"] == held.record.words
          and got["not_read"] == list(held.given.not_read) and sum(p["words"] for p in got["parts"]) == got["words"],
          "routes: /document/read gives the parts, their words and what couldn't be read", got)
    check(bad.status_code == 422 and isinstance(bad.json()["detail"], str) and MARK not in bad.text, "routes: a refusal is the reader's own sentence", bad.text)
    check(nothing and kept == had, "routes: it keeps nothing: no folder, no call, no document in memory", (kept, had))
    check(other == [403] * 9 and own == 200,
          "routes: another site is refused at each route, and this page isn't", (other, own))
    check([s for s, _ in big] == [413, 413] and big[0][1] == 21 and 27 <= big[1][1] <= 29, "routes: too big is stopped while reading, not after", big)
    check(stopped == (403, 0), "routes: another site's body isn't read at all", stopped)
    check([r.status_code for r in asks] == [422, 422] and all(isinstance(r.json()["detail"], str) for r in asks) and free,
          "routes: /ask refuses a file that can't be read, before anything starts, and frees the place", [r.text for r in asks])
    check(extra == 422, "routes: and a question that is too long, as ever")
    words = logged.getvalue() + printed.getvalue()
    check(MARK not in words and "forty crowns" not in words, "routes: nothing of the document is logged or printed", words[:300])
    # the same file from the command line's own way in
    cli = Model(drp.HUB, drp.good_points(held.given.text), drp.alone)
    with drp.faked(cli):
        events, _, error = await drp.run(cli, document=load(data))
    web = events_of(run_id)
    for kind in ("document_read", "choir_input", "document_points", "document_notes", "research_skipped"):
        mine, theirs = (json.loads(json.dumps(x)) for x in (payload(web, kind), next(e.payload for e in events if e.type == kind)))
        check(error is None and drp.settled(mine) == drp.settled(theirs), f"routes: the page's run and the command line's have the same {kind}",
              drp.differences(drp.settled(mine), drp.settled(theirs))[:5])
    sent = [sorted((drp.settled(r) for r in m.sent), key=lambda r: json.dumps(r, sort_keys=True)) for m in (model, cli)]
    check(sent[0] == sent[1], f"routes: and all {len(sent[0])} requests are the same", drp.differences(*sent)[:5])
    check(VIEW in json.dumps(web) and VIEW not in json.dumps(model.sent), "routes: the Host's pauses work as they did")


# ---------------------------------------------------------------- the checks, both ways

def part_facts() -> None:
    from document.facts import gaps, invented
    held = ["The room has 40 chairs and a mill. Two thousand books came from Hester Vane. The third year costs £1,300."]

    def found(text, *typed):
        return [(f["kind"], f["text"]) for f in invented(text, [*held, *typed])]
    for text, want, what in (
            ("There are forty chairs.", [], "“forty” where the document says “40” isn't flagged"),
            ("There are 2,000 books, for 3 years.", [], "“2,000” for “two thousand”, and “3” for “third”"),
            ("There are fifty chairs.", [("number", "fifty")], "a new number in words is"),
            ("There are 41 chairs, or 1,301.", [("number", "41"), ("number", "1,301")], "a new number in digits is, each of them"),
            ("Ask Hester Vane about it.", [], "a name the document has isn't"),
            ("Ask Periander about it.", [("name", "Periander")], "a new name is"),
            ("Ask John Mill about it.", [("name", "John Mill")], "a person's Mill where the document has a mill is"),
            ("Chairs will be lent. Nobody pays.", [], "a word that only starts a sentence isn't"),
            ("It costs [how much, 700 or Lydia?] a year.", [], "the words of a gap that asks aren't"),
            ("It costs [how much?] and 700.", [("number", "700")], "and what stands after a gap is")):
        check(found(text) == want, f"facts: {what}", found(text))
    for text, typed, want, what in (
            ("It shuts in October, on Mondays and Friday.", ["cos it shuts in october on friday"], ["Mondays"], "a month and a day typed in small letters are sources"),
            ("It shuts in October.", ["It shuts in OCTOBER."], [], "and so in capitals"),
            ("It shuts in October.", [], ["October"], "a month that is nowhere is flagged"),
            ("It shuts in October.", ["It shuts in november."], ["October"], "and so beside another month"),
            ("Ask Periander, at the Mill.", ["ask periander"], ["Periander", "Mill"], "every other name is still compared with its capitals")):
        check([t for _, t in found(text, *typed)] == want, f"facts: {what}", found(text, *typed))
    check([f["text"] for f in invented("It shuts in October.", ["The room shuts each October."])] == [], "facts: a month that the document has isn't flagged")
    check(found("Ask Periander for 90.", "Periander has 90") == [] and found("Ask Periander for 90.") == [("name", "Periander"), ("number", "90")],
          "facts: a name and a number the author typed aren't flagged, and without them they are")
    check(gaps("a [how much?] b [who pays]") == [(2, 13), (16, 26)] and not gaps("a (how much?) b [ ]"), "facts: a gap is words in square brackets")


def part_gaps() -> None:
    from choir.writer import Source, WriterOutput, _drawn, check as judged
    from document.read import places
    given = drp.nested_document()
    kept = "[note 3, see\u00a0Hester]"
    text = given.text.replace("Outer opening words are here.", f"Outer opening words {kept} are here [how many?].")
    outer = drp.place_of(text, "Outer opening")
    source = Source("r", text, {"C1": {"where": [{"id": outer.split(".")[0], "pieces": []}]}}, {})

    def got(new, kind="replace"):
        """(gaps, flagged facts, the count recorded, each marked piece as it is drawn, the drawn box)"""
        out = WriterOutput.model_validate({"changes": [{"place": outer, "kind": kind, "text": new, "comments": ["C1"], "why": "x"}], "not_changed": []})
        found = judged(out, source, {"C1": None})
        change = found["changes"][0]
        drawn = _drawn(out.changes[0].model_dump(), change, places(text), ["C1"])
        html = ran(f"return wording({json.dumps(drawn)}, 0);", *WORDS)
        return ([new[a:b] for a, b in change["gaps"]], [f["text"] for f in change["facts"]], found["counts"]["gaps"],
                [(c, unescape(t)) for c, t in re.findall(r'<mark class="([^"]*)"[^>]*>(.*?)</mark>', html)], shown(html))
    asks = got("Words [who pays, Lydia or 700?] here.")
    check(asks[:4] == (["[who pays, Lydia or 700?]"], [], 1, [("gap", "[who pays, Lydia or 700?]")]), "gaps: one that asks is counted and marked, and its words aren't checked", asks)
    outside = got("Words by Lydia for 700 [who pays?] here.")
    check(outside[:3] == (["[who pays?]"], ["Lydia", "700"], 1), "gaps: the same words outside it are", outside)
    states = got("Words [who will pay for it] here.")
    check(states[:4] == (["[who will pay for it]"], [], 1, [("gap", "[who will pay for it]")]), "gaps: one without a question mark is counted and marked too", states)
    fact = got("Words [ask Lydia for 700 crowns] here.")
    check(fact[:4] == (["[ask Lydia for 700 crowns]"], ["Lydia", "700"], 1, [("gap", "[ask "), ("gap inv", "Lydia"), ("gap", " for "), ("gap inv", "700"), ("gap", " crowns]")])
          and all(f"“{w}”: This isn’t in your document. Check it before you use it." in fact[4] for w in ("Lydia", "700")),
          "gaps: and a name and a number inside it are flagged, still inside the gap", fact)
    check(got("Words (who will pay for it) here.")[:4] == ([], [], 0, []), "gaps: words in round brackets are no gap")
    had = got("Outer opening words [note 3, see Hester] were here [how many?].")
    check(had[:4] == ([], [], 0, []), "gaps: brackets the old piece had, with or without a question mark, are ordinary text", had)
    both = got("Words [note 3, see Hester] and [note 4] here.")
    check(both[:3] == (["[note 4]"], ["4"], 1), "gaps: a new one beside an old one is a gap", both)
    beside = got("Words [note 3, see Hester] here.", "insert_after")
    check(beside[:3] == (["[note 3, see Hester]"], [], 1), "gaps: a new piece has no old one, so its brackets are gaps", beside)


def part_checks() -> None:
    from choir.writer import Source, WriterOutput, check as judged, compared
    given = drp.nested_document()
    inner, outer, beside = (drp.place_of(given.text, w) for w in ("Innermost words", "Outer opening", "Beside them"))
    a = outer.split(".")[0]
    source = Source("r", given.text, {"C1": {"where": [{"id": a, "pieces": []}]}, "C2": {"where": [{"id": beside.split(".")[0], "pieces": [beside]}]},
                                      "C3": {"where": []}}, {})
    asked = {"C1": None, "C2": "Lydia, 12"}

    def got(*changes, kept=()):
        return judged(WriterOutput.model_validate({"changes": [{"kind": "replace", "text": "Words.", "why": "x", **c} for c in changes],
                                                   "not_changed": [{"comment": k, "why": "y"} for k in kept]}), source, asked)
    fine = got({"place": outer, "comments": ["C1"]}, {"place": beside, "comments": ["C2"]})
    check(fine["lost"] == [] and fine["not_ticked"] == [] and not any(c[k] for c in fine["changes"] for k in ("twice", "outside", "facts"))
          and all(c["place_exists"] for c in fine["changes"]), "checks: a good answer has no fault", fine)
    check(not got({"place": "D9.b9", "comments": ["C1"]}, kept=["C2"])["changes"][0]["place_exists"], "checks: a place that doesn't exist")
    twice = got({"place": outer, "comments": ["C1"]}, {"place": outer, "comments": ["C1"]}, kept=["C2"])
    check([c["twice"] for c in twice["changes"]] == [True, True], "checks: a place changed twice")
    check([c["outside"] for c in got({"place": beside, "comments": ["C1"]}, {"place": inner, "comments": ["C1"]}, kept=["C2"])["changes"]] == [True, False],
          "checks: a place outside the comment's part is, one in a part inside it isn't")
    check(got({"place": outer, "comments": ["C1"]})["lost"] == ["C2"] and got({"place": outer, "comments": ["C1"]}, kept=["C2"])["lost"] == [],
          "checks: a ticked comment that is nowhere is lost; one not changed isn't")
    check(got({"place": outer, "comments": ["C1", "C3"]}, kept=["C2", "C8"])["not_ticked"] == ["C3", "C8"], "checks: a comment that wasn't ticked, in either list")
    facts = got({"place": beside, "comments": ["C2"], "text": "Lydia gave 12 of 77."}, kept=["C1"])["changes"][0]["facts"]
    check([f["text"] for f in facts] == ["77"], "checks: what the author typed is a source", facts)
    cut, added = compared("one two three", "one four three")
    check("".join(c for c, x in zip("one two three", cut) if x) == "two" and "".join(c for c, x in zip("one four three", added) if x) == "four",
          "checks: what was cut and what was added, by whole words")


# ---------------------------------------------------------------- the Writer's run

async def part_input() -> None:
    held = drp.held()
    model = Model(drp.HUB, named_points(held.given.text), drp.alone)
    async with serving(model) as (server, http):
        run_id = await source_run(server, http, model)
        report = (await http.get(f"/view/runs/{run_id}/report")).text
        first = (await http.get(f"/view/runs/{run_id}/comments")).json()
        listed = (await http.get("/view/runs")).json()["runs"]
        was, notes = hashes(run_id), first["notes"]
        a = probe.NAMES[probe.CAST[0]]
        named = next(n for n in notes if a in n["points"][0]["point"])
        ticked = [named["id"], notes[-1]["id"]]
        model.writer = writes(text=f"Forty crowns pay for the {MARK} room, says Periander, and ninety for the next [who gives it?].")
        model.sent.clear()
        status, rings, detail = await drafted(http, run_id, [{"id": i, "adds": x} for i, x in zip(ticked, ("ask Lydia, 12", None))])
        check(status == 200, "input: the Writer's run begins", detail)
        if status != 200:
            return
        new, summary = rings[0]["run_id"], await ended(rings[0]["run_id"])
        events = events_of(new)
        sent, told = model.sent[-1], payload(events, "writer_input")
        message = json.loads(sent["input"][0]["content"])
        check([drp.seat(r) for r in model.sent] == ["writer_asking", "writer_output"] and new != run_id and summary["status"] == "complete" and summary["annotations"]["writes_for"] == run_id,
              "input: one call to ask and one to draft, each in a run of its own, and its summary names the source", summary)
        check((sent["instructions"], sent["input"][0]["content"]) == (told["instructions"], told["message"])
              and sent["instructions"] == (REPO / "prompts" / "document_writer.md").read_text(encoding="utf-8"), "input: writer_input is exactly what was sent")
        from core.config import role_config
        check(summary["annotations"]["run_cap_usd"] == 0.10 and (role_config("writer").model, role_config("writer").reasoning_effort) == (sent["model"], "medium")
              and sent["reasoning"]["effort"] == "medium", "input: its cap and its effort", summary["annotations"])
        check(message["document"] == held.given.text and [c["id"] for c in message["comments"]] == ticked and [c["author_adds"] for c in message["comments"]] == ["ask Lydia, 12", None],
              "input: the document as the panel had it, the ticked comments, and what was typed", message["comments"])
        def plain(point):  # without the names, which are not sent
            return re.sub("|".join(map(re.escape, [*probe.NAMES.values(), *probe.CAST, "this reader", "another reader"])), "", point)
        mine = [plain(p["point"]) for i in ticked for n in notes if n["id"] == i for p in n["points"]]
        others = [p for n in notes if n["id"] not in ticked for p in n["points"]]
        check(others and [plain(p["point"]) for c in message["comments"] for p in c["points"]] == mine, "input: no comment that wasn't ticked")
        everyone = {x for f in probe.CAST for x in (probe.NAMES[f], f, probe.NAMES[f].split()[-1])}
        in_doc = {x for x in everyone if x in held.given.text}
        there = [x for x in everyone - in_doc if x in sent["input"][0]["content"]]
        check(not there and "this reader" in sent["input"][0]["content"] and "another reader" in sent["input"][0]["content"], "input: no figure's name", there)
        check(hashes(run_id) == was, "input: the source run's files are the same, by hash")
        after = (await http.get(f"/view/runs/{run_id}/comments")).json()
        draft = after["draft"]
        flagged = [(p["text"], p["mark"]) for p in draft["changes"][0]["new"] if p["mark"]]
        check(flagged == [("Periander", "name"), ("ninety", "number"), ("[who gives it?]", "gap")],
              "input: a name and a number from a comment are flagged; “Forty” where a table says forty isn't; the gap is marked", flagged)
        check({k: v for k, v in after.items() if k not in ("draft", "asking")} == {k: v for k, v in first.items() if k not in ("draft", "asking")} and first["draft"] is None and first["asking"] is None,
              "input: the comments are as they were")
        check((await http.get(f"/view/runs/{run_id}/report")).text == report, "input: the panel's report doesn't change")
        rows = (await http.get("/view/runs")).json()["runs"]
        check([r["run_id"] for r in rows] == [r["run_id"] for r in listed] and new not in json.dumps(rows), "input: it isn't listed among the deliberations")
        model.writer = writes(text="Another try.")
        _, again, _ = await drafted(http, run_id, [{"id": ticked[0]}])
        await ended(again[0]["run_id"])
        latest = (await http.get(f"/view/runs/{run_id}/comments")).json()["draft"]
        check(latest["run_id"] == again[0]["run_id"] and (offline_traces.root() / new / "events.jsonl").is_file(), "input: drafting again shows the latest, and replaces none")
        check(b64(b"x") is not None and MARK not in json.dumps([rings, again]), "input: the stream holds nothing of the document")


async def part_failed() -> None:
    import openai
    held = drp.held()
    model = Model(drp.HUB, named_points(held.given.text), drp.alone, writer=writes())
    async with serving(model) as (server, http):
        run_id = await source_run(server, http, model)
        url = f"/view/runs/{run_id}/asking"
        first = (await http.get(f"/view/runs/{run_id}/comments")).json()
        ids = [n["id"] for n in first["notes"]]
        await drafted(http, run_id, [{"id": ids[0]}])
        good = (await http.get(f"/view/runs/{run_id}/comments")).json()
        still = lambda x: json.dumps({**x, "asking": {**x["asking"], "left_s": 0}})  # noqa: E731  only its clock goes on
        was = hashes(run_id)

        async def forever(_=None):
            await asyncio.sleep(60)
        for name, writer, until, want in (
                ("a call that fails", lambda m: openai.APIConnectionError(message="x", request=probe.REQUEST), None, "failed"),
                ("an answer that can't be read", lambda m: {"changes": "none"}, None, "failed"),
                ("a call that is stopped", lambda m: forever(), lambda r: r["type"] == "writer_input", "aborted")):
            model.writer = writer
            status, rings, _ = await drafted(http, run_id, [{"id": i} for i in ids], until=until)
            summary = await ended(rings[0]["run_id"])
            for _ in range(100):
                if not server._asking:
                    break
                await asyncio.sleep(0.02)
            now = (await http.get(f"/view/runs/{run_id}/comments")).json()
            check(status == 200 and summary["status"] == want and rings[-1]["type"] != "run_complete" and not server._asking, f"failed: {name}: the run says so, and the place is free",
                  (summary["status"], rings[-1]))
            check(still(now) == still(good) and hashes(run_id) == was, f"failed: {name}: the comments and the earlier draft are as they were")
        # one at a time, both ways
        gate = asyncio.Event()

        async def waits(m):
            await gate.wait()
            return writes()(m)
        model.writer = lambda m: waits(m)
        n = len(model.sent)
        going = asyncio.create_task(drafted(http, run_id, [{"id": ids[0]}]))
        while len(model.sent) < n + 2:  # its own request, not the one before
            await asyncio.sleep(0.01)
        n = len(model.sent)
        busy = [(await follow(http, u, b))[0] for u, b in ((url, {"notes": [{"id": ids[0]}]}), ("/ask", {"question": "q"}))]
        gate.set()
        check((await going)[1][-1]["type"] == "run_complete" and busy == [409, 409] and len(model.sent) == n, "failed: one at a time, and no question meanwhile", busy)
        server._asking = True
        during = (await follow(http, url, {"notes": [{"id": ids[0]}]}))[0]
        server._asking = False
        check(during == 409, "failed: nor while a question's run is going", during)
        n = len(model.sent)
        for name, body in (("nothing ticked", {"notes": []}), ("an unknown comment", {"notes": [{"id": "C99"}]}), ("one ticked twice", {"notes": [{"id": ids[0]}, {"id": ids[0]}]}),
                           ("two lines typed", {"notes": [{"id": ids[0], "adds": "a\nb"}]}), ("too much typed", {"notes": [{"id": ids[0], "adds": "a" * 501}]})):
            check((await follow(http, url, body))[0] == 422 and not server._asking and len(model.sent) == n, f"failed: refused: {name}")
        plain = Model(drp.HUB, triage=probe.TRIAGE)
        with drp.faked(plain):
            _, other, _ = await drp.run(plain)
        check([(await http.get(f"/view/runs/{other.name}/comments")).status_code, (await drafted(http, other.name, [{"id": "C1"}]))[0],
               (await http.get("/view/runs/20260101T000007Z-0000/comments")).status_code] == [404, 422, 404], "failed: a run without a document has neither")


# ---------------------------------------------------------------- the page's own code

def js(*names) -> str:
    """The page's own definitions of these: a one-line const, an object, or a function to its own }."""
    source, out = PAGE.read_text(encoding="utf-8"), []
    for n in names:
        found = (re.search(rf"^const {re.escape(n)} = (?:\{{.*\n(?:  .*\n)+\}};|.*;)(?=.*$)", source, re.M)
                 or re.search(rf"^(?:async )?function {n}\((?:.*\}}$|(?s:.*?)^\}})", source, re.M))
        out.append(found.group(0))
    return "\n".join(out)


DOM = """
const els = {}, $ = id => els[id] ??= {id, value: '', innerHTML: '', textContent: '', classList: {toggle(){}, remove(){}}, disabled: false, focus(){}, setAttribute(k, v) { this[k] = v; }, addEventListener(){}, contains: () => false, querySelectorAll: () => []};
const window = {}, document = {activeElement: null, hidden: false, querySelector: q => $(q === '#length .cap' ? 'cap' : 'q1'), querySelectorAll: () => []};
const setTimeout = f => { f(); }, clearInterval = () => {};
let V = null, S = {cast: {}}, models = null, live = null, run = 'r', tab = null, screen = 'home', ready = true, part = 'recs', getting = false;
let doc = null, notes = null, drafting = null; const ticks = {}, toldOf = {}, posed = {}, didIt = {}, gone = {}, opens = {}, unfolded = {}, recsAt = {}, calls = [], files = {}, leftOut = {}, given = {}, AV = {person: () => '<svg></svg>'}, BIO = {}, SC = {editor: () => '<svg class="scene"></svg>'};
class AbortController { constructor() { this.signal = 's'; } abort() {} }
class Blob { constructor(p) { this.p = p; } }
class FileReader { readAsDataURL(b) { this.result = 'data:;base64,QUJD'; this.onload(); } }
const said = (status, data) => ({ok: status < 400, status, json: async () => data});
let answers = []; const fetch = async (url, more) => { calls.push([url, more ?? null]); const a = answers.shift(); if (!a) throw new Error('dropped'); return a; };
let rung = []; async function eachRing(reply, heard) { rung.forEach(type => heard({type, run_id: 'w'})); }
const pane = () => {}, recs = () => {}, refocus = () => {}, bars = () => {}, side = () => {}, checkReady = () => {}, hungUp = async () => {}, grow = () => {}, problems = () => {}, ring = () => {};
let left = null, picked = 'one_paragraph', isOver = true;
const level = () => picked, setLevel = to => { picked = to; }, debate = () => 'collegiate';
const REFUSED = {403: '403', 409: '409', 422: '422'}, patch = (el, html) => { el.innerHTML = el.drawn = html; };
"""
WORDS = ("h", "nameIds", "hn", "count", "dots", "over", "RESEARCH_OFF", "VERDICT", "MISQUOTED", "redraw", "sendable", "sentence", "whereIs", "ticked", "commentPoint", "note", "wording", "placed", "called", "doubted", "faulty", "folded", "fold", "sayings", "face", "col", "list", "recsPage", "recsBar", "NUMBER", "COSTS", "goesIn", "toDos",
         "because", "leftover", "aboutPlaces", "toDo", "keeps", "asking", "newFile", "unfit", "toCheck", "alsoAt", "headed", "NOT_IN", "whyNot", "noFile", "atWork", "atPlaces", "list2")


def ran(code: str, *names):
    """What `code`, an async body over the page's own pieces, returns."""
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "probe.js"
        file.write_text(f"{DOM}\n{js(*names)}\n(async () => {{ {code} }})().then(x => print(JSON.stringify(x)), e => print(JSON.stringify('FAILED ' + e + e.stack)));", encoding="utf-8")
        from scripts.view_probe import JSC
        done = subprocess.run([JSC, str(file)], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError((done.stdout + done.stderr)[-900:])
    got = json.loads(done.stdout)
    if isinstance(got, str) and got.startswith("FAILED"):
        raise RuntimeError(got[:900])
    return got


FLOW = ("sentence", "ticked", "getNotes", "heard", "draft", "atWriter", "rested", "atWriting", "unask", "tooLate", "write", "answered")


def none_asked(ids) -> str:
    """The server's asking where everything is to rewrite and there is nothing to ask, as JavaScript."""
    return json.dumps({"run_id": "a", "sorted": dict.fromkeys(ids, "rewrite"), "questions": [], "to_do": [], "unsaid": [], "faults": [], "adds": {}, "left_s": 1800})


def comments_js() -> str:
    """The recommendations as they are drawn: the column, then the bar at its foot."""
    return "const PANE = {comments: () => recsPage() + recsBar()};"


def tab_html(data, ticks=None, told="", unfold=False) -> str:
    more = f"unfolded.r = {json.dumps({n['id']: True for n in data['notes']})};" if unfold else ""
    return ran(f"{comments_js()} {more} V = {{cast: [], run: {{document: true, status: 'complete'}}}}; notes = {{run: 'r', data: {json.dumps(data)}}}; ticks.r = {json.dumps(ticks or {})}; "
               f"toldOf.r = {json.dumps(told)}; return PANE.comments();", *WORDS)


def shown(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


async def part_tab() -> None:
    from scripts.view_probe import JSC
    check(Path(JSC).is_file(), "tab: there is a JavaScript engine")
    held, evil = drp.held(), "<img src=x onerror=alert(1)>"
    good, money = named_points(held.given.text), drp.place_of(held.given.text, "One gift pays")
    bad = probe.CAST[1]

    def points(fid, round, opened):
        return good(fid, round, opened) if fid != bad else [
            drp.point("D9.b9", None, "Looks at nowhere."), drp.point(money, "words that are nowhere in it", "Quotes what isn't there."),
            drp.point(money, "opens on two evenings each week", "Quotes another place."), drp.point(money, None, "Never opened it.", opened[1:2])]
    model = Model(drp.HUB, points, drp.alone)
    async with serving(model) as (server, http):
        run_id = await source_run(server, http, model)
        plain = (await http.get(f"/view/runs/{run_id}/comments")).json()
        view = (await http.get(f"/view/runs/{run_id}")).json()["view"]
        ids = [n["id"] for n in plain["notes"]]
        n = len(model.sent)
        other = [(await http.post("/ask", json={"question": "Why?", "document": b64(drp.village()), "detail": d})) for d in ("three_paragraphs", "short_essay")]
        check(all(r.status_code == 422 and "With a document the answer is one paragraph, and then the recommendations." in r.text for r in other)
              and len(model.sent) == n and not server._asking, "tab: /ask refuses a document with another length, before anything starts", [r.text[:80] for r in other])
        model.writer = writes({"why": f"Because {ids[2]} {evil}"}, [{"comment": ids[1], "why": f"No {evil}"}],
                              f"<script>alert('{MARK}')</script> {evil} Periander gives [how <b>much</b>?] now.")
        await drafted(http, run_id, [{"id": i} for i in ids])
        data = (await http.get(f"/view/runs/{run_id}/comments")).json()
    check(view["run"].get("document") is True, "tab: the view says that this run had a document")
    first = tab_html(plain, unfold=True)
    html = tab_html(data, {ids[0]: {"on": True, "adds": f'"{evil}'}}, f"It failed {evil}", True)
    page = shown(first)
    check(re.match(r"\w+ recommendations, in your document’s order\. Choose the ones you agree with\. You’ll get new wording for them\.", page), "tab: its top lines say how many, and what to do", page[:130])
    sections = [shown(s) for s in first.split('<section class="note"')[1:]]
    order = [[s.find(re.sub(r"\s+", " ", w)) for w in (n["where"][0]["id"], *(f"“{q}”" for q in n["quotes"]), *(p["point"] for p in n["points"]))] for n, s in zip(plain["notes"], sections)]
    check(len(sections) == len(ids) and all(-1 not in x and x[0] == min(x) for x in order), "tab: every recommendation, in full, with its place and what it is about, in the document's order", order)
    parts_ = {s.split("</section>")[0] for s in first.split('<section class="note"')[1:]}
    for said_, fault in (("Looks at nowhere.", "That place doesn’t exist: D9.b9."), ("Quotes what isn't there.", "These words aren’t in the document."),
                         ("Quotes another place.", "They are elsewhere in the document."), ("Never opened it.", "They never opened this passage")):
        mine = [s for s in map(shown, parts_) if fault in s]
        check(len(mine) == 1 and said_ in mine[0], f"tab: “{fault}” stands beside its recommendation, and beside no other", mine)
    check(all(x in page for x in ("What couldn’t be read", held.given.not_read[0], "Nothing in their books for this.")) and "doesn’t hold this passage" not in page, "tab: what couldn't be read is said; a passage opens to its text")
    ours = re.compile(r"\b[PC]\d+\b|\b(?:notes?|points?|comments?)\b|Writer", re.I)
    check(not ours.search(page + shown(html)), "tab: none of our own words or ids, on the tab or in a draft", ours.findall(page + shown(html)))
    check(first.count('<span>Use<span class="vh"> this one: ') == len(ids) and shown(first).endswith(f"Choose all 0 of {len(ids)} chosen Redraft"), "tab: the box to tick says so, and the button why it waits", shown(first)[-120:])
    check(f"Why: Because {shown(re.search('<h3>(.*?)</h3>', first.split('<section class=')[3]).group(1))}" in shown(html), "tab: an id in the draft's reasons is shown as its place")
    check("The Editor: this " in shown(first) and first.count("not against one recommendation alone") == first.count("The Editor: this "), "tab: the Editor's verdict beside a passage, and with it what it weighed")
    check(first.count('type="checkbox"') == len(ids) and " checked" not in first and 'data-adds' not in first and re.search(r'id="draft"[^>]* disabled', first),
          "tab: nothing is ticked at the start, and then nothing can be drafted")
    check(html.count(" checked") == 1 and html.count("Anything to add? A number, a name.") == 1 and f"1 of {len(ids)} chosen" in shown(html), "tab: a ticked comment has its line to type in, and is counted")
    tags = set(re.findall(r"<(\w+)", html))
    check(not tags & {"img", "script", "b" * 9} and "onerror=alert(1)&#62;" in html and re.search(r'value="&#34;&#60;img', html) and html.count("&#60;img") >= 6,
          "tab: HTML in the document, in a point, in a typed line, in a draft and in its reasons shows as text", (tags, html.count("&#60;img")))
    new = html[html.index('class="new1"'):]
    check("<ins>" in new and "<del>" in new and re.search(r'<mark class="gap">\[how &#60;b&#62;much', new) and re.search(r'<mark class="inv" title="This isn’t in your document[^"]*">Periander</mark>', new)
          and "“Periander”: This isn’t in your document. Check it before you use it." in new and "data-copy" in new, "tab: cut, added, a gap and a flagged name are each marked in place", new[:700])
    check(html.index('class="new1"') > html.index(plain["notes"][0]["points"][0]["name"]) and html.rindex('class="new1"') < html.index("What wasn’t changed, and why") < html.index("What couldn’t be read")
          and "It failed &#60;img" in html, "tab: the draft stands under its comment, and what wasn't changed comes last")
    lost = json.loads(json.dumps(data))
    lost["draft"].update(lost=[ids[2]], not_ticked=[ids[3]])
    lost["draft"]["changes"][0]["checks"] = {"place_exists": False, "twice": True, "outside": True}
    words = shown(tab_html(lost))
    check(all(x in words for x in ("This one was left out, and no reason was given", "recommendations you didn’t choose", "This place isn’t in your document", "Two changes were drafted")), "tab: each fault is said")

    # the box, and what the page sends
    name, flow = FILE_NAME, ("h", "count", "redraw", "brief", "sendable", "sentence", "drawDoc", "addDoc", "send", "unasked", "MOST", "base64", "drawPics", "picsHtml", "picsBack", "dropDoc", "chips", "picChip", "inIt", "lostSome", "toRead", "cents", "ic", "ICON")
    outline = {"format": "docx", "words": 7, "not_read": [f"A picture {evil}"], "parts": [{"id": "D1", "title": evil, "depth": 0, "words": 7}]}
    file = f"{{name: '{name}', size: 9, arrayBuffer: async () => 'BYTES'}}"
    got = ran(f"""answers = [said(200, {json.dumps(outline)}), said(200, {{}})];
        await addDoc({file}); doc.open = 'doc'; drawDoc(); const held = $('doc').innerHTML + $('aboutdoc').innerHTML, open = $('send').disabled; $('question').value = 'Why?'; sendable(); const ok = $('send').disabled;
        await send(); return {{held, open, ok, calls, state: doc && doc.state}};""", *flow)
    check(got["calls"][0][0] == "/document/read" and got["calls"][0][1]["body"] == "BYTES" and json.loads(got["calls"][1][1]["body"]) == {
        "question": "Why?", "detail": "one_paragraph", "stance": "collegiate", "document": "QUJD"}, "tab: the page sends the bytes to be read, then again with the question", got["calls"])
    check(name in got["held"] and name not in json.dumps(got["calls"]), "tab: the file's name is shown, and never sent")
    check("1 section" in got["held"] and "7 words" in got["held"] and "The text goes to OpenAI when you ask." in PAGE.read_text(encoding="utf-8") and "<img" not in got["held"] and "Take it out" in got["held"]
          and got["open"] and not got["ok"], "tab: the box shows its parts, words and what wasn't read, escaped", got["held"])
    got = ran("answers = [said(200, {})]; $('question').value = 'Why?'; await send(); return calls;", *flow)
    check([c[1]["body"] for c in got] == ['{"question":"Why?","detail":"one_paragraph","stance":"collegiate"}'], "tab: without a document the request is as it was, byte for byte", got)
    got = ran(f"""answers = [said(422, {{detail: 'This file can’t be read. {evil}'}})]; $('question').value = 'Why?'; await addDoc({file}); const a = [$('doc').innerHTML, $('send').disabled];
        await addDoc({{name: 'x', size: MOST + 1}}); const b = [$('doc').innerHTML, calls.length]; answers = [said(200, {json.dumps(outline)}), said(422, {{detail: 'Own words.'}})]; await addDoc({file}); await send();
        return {{a, b, kept: doc.state, said: $('askstat').textContent, live}};""", *flow, )
    check("This file can’t be read. &#60;img" in got["a"][0] and got["a"][1], "tab: a refusal shows its own sentence, and Ask waits", got["a"])
    check("This file is over 20 MB" in got["b"][0] and got["b"][1] == 1, "tab: one too big is never sent", got["b"])
    check((got["kept"], got["said"], got["live"]) == ("held", "Own words.", None), "tab: a refused question keeps its document", got)

    # the length: held with a document, and given back as it was left
    got = ran(f"""const now = () => [picked, $('length').disabled, $('length').hidden, !$('goes').hidden, $('stance').disabled]; const out = [];
        setLevel('short_essay'); sendable(); out.push(now()); answers = [said(200, {json.dumps(outline)})]; await addDoc({file}); out.push(now()); sendable(); out.push(now());
        doc = null; sendable(); out.push(now()); setLevel('three_paragraphs'); answers = [said(422, {{detail: 'No.'}})]; await addDoc({file}); out.push(now()); return out;""", *flow)
    free, kept_ = ["short_essay", False, False, False, False], ["one_paragraph", True, True, True, False]
    check(got[:3] == [free, kept_, kept_], "tab: with a document the length can't be chosen, what comes is said, and it is one paragraph; the style is untouched", got)
    check(re.search(r'id="goes"[^>]*>You’ll get a short answer, then recommendations\.', PAGE.read_text(encoding="utf-8")), "tab: and that is what is said")
    check(got[3] == free, "tab: taking the document out gives the length back as it was left", got)
    check(got[4] == ["three_paragraphs", False, False, False, False], "tab: and a file that was refused holds nothing", got)

    # the button that leads there
    button = lambda run_: ran(f"V = {{run: {json.dumps(run_)}}}; return toRecs();", "h", "over", "toRecs")  # noqa: E731
    check(button({"status": "complete", "document": True, "recommendations": 7}) == '<button class="recs" data-open="recs">See the recommendations (7)</button>', "button: a finished run with a document has it, with how many")
    check([button(r) for r in ({"status": "running", "document": True, "recommendations": 7}, {"status": "complete", "document": True}, {"status": "failed", "document": True},
                               {"status": "complete", "document": True, "recommendations": 0})] == [""] * 4, "button: none before the end, nor where nothing was counted")
    check(button({"status": "complete"}) == "", "button: none on a run without a document")
    check(view["run"].get("recommendations") == len(ids), "button: the view says how many", view["run"].get("recommendations"))

    # a draft that comes to nothing
    draft = FLOW
    for what, setup, words in (("fails", "answers = [said(200, {})]; rung = ['run_started', 'run_failed'];", "The draft failed, so there is no new wording. The recommendations and your ticks are as they were."),
                               ("is cut off", "answers = [];", "The draft failed, so there is no new wording. The recommendations and your ticks are as they were."),
                               ("is stopped", "answers = [said(200, {})]; rung = ['run_started']; const p = eachRing; eachRing = async (...a) => { drafting.stopped = true; await p(...a); };", "Stopped, so there is no new wording. The recommendations and your ticks are as they were."),
                               ("is refused", "answers = [said(409, {})];", "Another run is going. Only one can run at a time. The recommendations and your ticks are as they were.")):
        for stage in ("asking", "write"):  # each of the two calls
            asked_ = "" if stage == "asking" else f"const real = eachRing; let n = 0; eachRing = async (r, heard) => {{ if (!n++) heard({{type: 'run_complete', run_id: 'a'}}); else await later(r, heard); }}; let later = real;"
            setup_ = setup if stage == "asking" else setup.replace("answers = [", f"answers = [said(200, {{}}), said(200, {none_asked(['C1'])}), ").replace("const p = eachRing; eachRing = async", "const p = real; later = async")
            got = ran(f"""globalThis.sendable = () => {{}}; notes = {{run: 'r', data: {{notes: []}}}}; ticks.r = {{C1: {{on: true, adds: ' 12 '}}, C2: {{on: false, adds: 'x'}}}}; const was = JSON.stringify([notes, ticks]);
                {asked_} {setup_} await draft(); return {{same: was === JSON.stringify([notes, ticks]), told: toldOf.r, drafting, sent: calls[0][1].body}};""", *draft)
            check(got["same"] and got["told"] == words and got["drafting"] is None and json.loads(got["sent"]) == {"notes": [{"id": "C1", "adds": "12"}]},
                  f"tab: {stage}: a draft that {what} leaves the comments and ticks, and says so", got)
    got = ran("""globalThis.sendable = () => {}; ticks.r = {C1: {on: true, adds: ''}}; answers = [said(200, {}), said(200, ASKED), said(200, {}), said(409, {}), said(200, {notes: [], draft: 1})]; rung = ['run_complete']; await draft(); return [notes.data, toldOf.r, calls.map(c => c[0])];""".replace("ASKED", none_asked(["C1"])), *draft)
    check(got == [{"notes": [], "draft": 1}, "", ["/view/runs/r/asking", "/view/runs/r/asking/w", "/view/runs/r/write", "/view/runs/r/comments", "/view/runs/r/comments"]], "tab: one that is made is fetched and shown", got)
    source = PAGE.read_text(encoding="utf-8")
    check('<div class="acts">${toRecs()}<button class="link" data-tab="answer">' in source and "if (E.state !== 'answered' && toRecs()) o +=" in source and source.count("${toRecs()}") == 2,
          "button: once, after the Editor's answer, or where the answer would be")
    check("else if (d.open === 'recs') turnTo('recs');" in source and "'Recommendations'" in source, "button: it opens the recommendations")
    check(source.count("V.run.document ? 'Off, because of your document'") == 1 and source.count("${RESEARCH_OFF}") == 2 and "hasRecs() ?" in source,
          "tab: where the page would show research it says that it is off, and why; the recommendations are there only with a document")


PARTS = {"plain": part_plain, "routes": part_routes, "facts": part_facts, "gaps": part_gaps, "checks": part_checks, "input": part_input, "failed": part_failed, "tab": part_tab}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--plain-ask", type=Path)
    parser.add_argument("--draw", type=Path, nargs=2)
    parser.add_argument("parts", nargs="*", metavar="PART", help=", ".join(PARTS))
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    if os.environ.get("OPENAI_BASE_URL") != "http://127.0.0.1:9":
        print("run it under guard.sh")
        return 2
    if args.draw:
        draw(*args.draw)
        return 0
    real_connect = socket.socket.connect

    def connect(self, address):
        if self.family != socket.AF_UNIX and address[0] != "127.0.0.1":
            raise OSError("no network here")
        return real_connect(self, address)
    socket.socket.connect = connect
    if args.plain_ask:
        asyncio.run(plain_ask(args.plain_ask))
        return 0

    async def go() -> int:
        for name in args.parts or PARTS:
            print(f"-- {name}", flush=True)
            before = len(RESULTS)
            try:
                made = PARTS[name]()
                if made is not None:
                    await asyncio.wait_for(made, 300)
            except Exception:  # noqa: BLE001 — a part that breaks is a failed check, and the others still run
                import traceback
                check(False, f"{name}: ran to its end", traceback.format_exc()[-350:])
            if len(RESULTS) == before:
                check(False, f"{name}: made no check")
        print(f"writer_probe: {sum(RESULTS)} of {len(RESULTS)} passed")
        return 0 if all(RESULTS) else 1
    return offline_traces.offline(go, keep=args.keep)


if __name__ == "__main__":
    sys.exit(main())
