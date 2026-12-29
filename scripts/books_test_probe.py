"""The books test (scripts.books_test), proven offline with a fake model: no network, nothing written to traces/.

    python -m scripts.books_test_probe --offline [NAME ...]

    requests   all 108 turns on made-up documents, the real corpora and embedding model, and a fake client under
               the real call_model: each first request, whole, against one built here; the swap; what is recorded
    order      the sets in the documents' order; Terra's own model, folder and cap
    resume     a runner killed part-way: what it had started is never started again, the rest is done once
    stops      every reason to stop; one push each, with counts, cost and time only
    invalid    answers that fail, and are not asked again
    preflight  each hash wrong by a byte, two documents, four, an empty one, a forbidden phrase: refused, no call
    packets    the blind packets and their key
    scores     made-up readings with hand-worked answers, for every verdict at both sides of its edge
    refusals   numbers missing, repeated or unknown; overwriting

`--child FOLDER` is the resume case's own subprocess. The made-up documents are DOCUMENTS below.
"""

import argparse
import contextlib
from fractions import Fraction
import hashlib
import io
from itertools import count, product
import json
import os
from pathlib import Path
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from unittest import mock

import openai

from choir.figure_turn import arm_block, horizon_block
from choir.oracle import load_context
from core.config import CALLS
from scripts import books_test as bt
from scripts import control_arm_probe as cp
from scripts.control_arm_probe import api_error, body, check, fake_model, lines_of, message, turns_of

REPO = Path(__file__).resolve().parent.parent
PARTNERS = {"immanuel_kant": "niccolo_machiavelli", "niccolo_machiavelli": "immanuel_kant",
            "adam_smith": "florence_nightingale", "florence_nightingale": "adam_smith",
            "thomas_hobbes": "frederick_douglass", "frederick_douglass": "thomas_hobbes"}
SIX = list(PARTNERS)
DOCUMENTS = """# DOCUMENT 1

# The bakery's second oven

We should buy a “second  oven”
this spring. Sales rose in March, so they will rise all year. Nobody has asked the bakers.

# DOCUMENT 2

The rota policy. Mr Smith will keep the rota, and may change it without notice. Every change is final.

# DOCUMENT 3

Why the reading room must close. It is old. Old things are costly. Costly things must close.
"""
TEXTS = [t.strip() for t in re.split(r"# DOCUMENT \d\n", DOCUMENTS)[1:]]
DOCS_SHA = hashlib.sha256(DOCUMENTS.encode()).hexdigest()
SERIAL = count(1)


# ---------------------------------------------------------------- the fake model, judging

def calls(*wanted) -> list:
    return [{"type": "function_call", "name": n, "call_id": f"c_{k}_{n}", "arguments": json.dumps(a)}
            for k, (n, a) in enumerate(wanted)]


def judgement(document: str, ids=None, first="") -> dict:
    """Five points. With ids: two cite a passage opened, one none, one a passage seen but not opened, one no
    passage at all. The fourth's words are the document's but for quotes and spaces; the fifth's are not in it."""
    words = [document[:12], document[-9:], document[3:20], plainly(document)[-60:], "words that nobody wrote"]
    out = {}
    for i, w in enumerate(words):
        p = {"side": ("for", "against")[i % 2], "document_words": w, "point": f"Matter {next(SERIAL)}." + (first if not i else "")}
        if ids is not None:
            p |= {"passage_id": [ids[0], ids[1], None, ids[2], "zz-none-001"][i], "bearing": "It bears."}
        out[f"point_{i + 1}"] = p
    return out


def plainly(text: str) -> str:
    return " ".join(text.replace("“", '"').replace("”", '"').split())


def judging(request: dict, tokens=20, first="") -> dict:
    document = request["input"][0]["content"]
    if not request["tools"]:
        return body(message(json.dumps(judgement(document, first=first))), tokens)
    results = [json.loads(i["output"]) for i in request["input"] if i.get("type") == "function_call_output"]
    if not results:
        return body(calls(("search_library", {"query": "prudence in changing a custom"}), ("list_works", {})), tokens)
    ids = [r["passage_id"] for r in next(r for r in results if "results" in r)["results"]]
    if len(results) == 2:
        return body(calls(("open_passage", {"passage_id": ids[0]}), ("open_context", {"passage_id": ids[1], "window": 0})), tokens)
    return body(message(json.dumps(judgement(document, ids, first))), tokens)


def go(folder: Path, behave=lambda r, n: judging(r), model="luna"):
    """--live's own function on a fake model: (exit code, requests, pushes, state)."""
    pushes = []
    with fake_model(behave) as sent, contextlib.redirect_stdout(io.StringIO()):
        code = bt.live(folder, model, dict(zip(("D1", "D2", "D3"), TEXTS)), DOCS_SHA,
                       push=lambda t: pushes.append(t) or "ok", awake=False)
    return code, sent, pushes, bt.ca.State(folder)


def cli(*argv, sent_by=None, **more):
    """main() with nothing sent unless the fake model says so: (exit code, what it printed, requests)."""
    out = io.StringIO()
    with fake_model(sent_by or (lambda r, n: judging(r))) as sent, contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(out):
        try:
            code = bt.main(list(map(str, argv)), **more)
        except SystemExit as error:
            code = error.code
    return code, out.getvalue(), sent


def pinned_to(sha: str):
    return mock.patch.object(bt, "DOCUMENTS_SHA256", sha)


# ---------------------------------------------------------------- the requests, and the swap

STRICT = {"strict": True}


def a_tool(name, description, **properties):
    return {"type": "function", "name": name, "description": description, "parameters": {
        "type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}, **STRICT}


TOOLS = [
    a_tool("search_library", "Search the library. Returns up to 8 passages with ids, locators and a short preview. "
           "You have 4 searches this turn.", query={"type": "string", "description": "What to look for"}),
    a_tool("open_passage", "Read one passage in full, by the passage_id a search returned. You may open 8 passages "
           "this turn.", passage_id={"type": "string", "description": "A passage_id"}),
    a_tool("open_context", "Read a passage with its neighbours from the same book, in order. Each passage returned "
           "counts as one open.", passage_id={"type": "string", "description": "A passage_id"},
           window={"type": "integer", "description": "Neighbours each side, 0 to 2"}),
    a_tool("list_works", "List the works in the library, with translator and period.")]


def wanted(turn: str, model="gpt-6-luna") -> dict:
    """The turn's first request, from the brief: nothing here is taken from the script."""
    doc, arm, _, figure = turn.split(":")
    manifest = {f: json.loads((REPO / "corpora" / f / "manifest.json").read_text(encoding="utf-8")) for f in (figure, PARTNERS[figure])}
    text = (REPO / "prompts" / ("books_none.md" if arm == "none" else "books_library.md")).read_text(encoding="utf-8")
    text = text.replace("{author}", manifest[figure]["author"]).replace(
        "{works}", ", ".join(manifest[PARTNERS[figure] if arm == "lent" else figure]["included_works"]))
    fields = {"side": {"type": "string", "enum": ["for", "against"]}, "document_words": {"type": "string"},
              "point": {"type": "string"}}
    if arm != "none":
        fields |= {"passage_id": {"type": ["string", "null"]}, "bearing": {"type": "string"}}
    five = [f"point_{i}" for i in (1, 2, 3, 4, 5)]
    point = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    return {"model": model, "instructions": text, "input": [{"role": "user", "content": TEXTS[int(doc[1]) - 1]}],
            "tools": [] if arm == "none" else TOOLS, "reasoning": {"effort": "low"}, "store": False,
            "include": ["reasoning.encrypted_content"],
            "text": {"format": {"type": "json_schema", "name": "judgement", "strict": True, "schema": {
                "type": "object", "properties": dict.fromkeys(five, point), "required": five, "additionalProperties": False}}}}


def first_requests(folder: Path, state) -> dict[str, dict]:
    """turn → the request its first round trip recorded in raw/."""
    out = {}
    for turn, r in state.of("end").items():
        events = bt.phase12.read_events(folder / r["run_id"])
        name = next(e["payload"]["raw_file"] for e in events if e["type"] == "round_trip" and e["figure"] == turn.split(":")[3])
        out[turn] = json.loads((folder / r["run_id"] / "raw" / name).read_text(encoding="utf-8"))["request"]
    return out


def case_requests(tmp: Path) -> None:
    folder = tmp / "luna"
    code, sent, pushes, state = go(folder)
    ended = state.of("end")
    check("108 turns, each started once, each complete", code == 0 and state.counts() == {
        "started": 108, "complete": 108, "failed": 0} and sum(r["event"] == "start" for r in state.records) == 108, state.counts())
    want = {f"{d}:{a}:{c}:{f}": None for d in ("D1", "D2", "D3") for a in ("own", "lent", "none") for c in (1, 2) for f in SIX}
    check("the turns are the brief's", set(ended) == set(want))
    first = first_requests(folder, state)
    # As JSON text, so that the order of the answer's fields counts too.
    wrong = [t for t in want if json.dumps(first[t]) != json.dumps(wanted(t))]
    check("every first request, whole, is the one built here", not wrong, wrong[:3])
    on_wire = sorted(json.dumps(r) for r in turns_of(sent) if len(r["input"]) == 1)
    check("and the 108 sent are the 108 recorded", on_wire == sorted(json.dumps(r) for r in first.values()) and len(on_wire) == 108)
    differ = []
    for f in SIX:
        own, lent = first[f"D1:own:1:{f}"], first[f"D1:lent:1:{f}"]
        works = [", ".join(json.loads((REPO / "corpora" / g / "manifest.json").read_text())["included_works"]) for g in (f, PARTNERS[f])]
        swapped = {**own, "instructions": own["instructions"].replace(works[0], works[1])}
        differ += [f] if swapped != lent or own == lent else []
    check("own and lent of a figure differ only in the works", not differ, differ)
    check("none has no tools, on any trip", all(first[t]["tools"] == [] for t in want if ":none:" in t))
    later = [r for r in turns_of(sent) if len(r["input"]) > 1]
    check("a later request adds only the model's own calls and the tools' answers", len(later) == 144 and all(
        {i.get("type") for i in r["input"][1:]} == {"function_call", "function_call_output"} for r in later))

    seen = "\n".join(r["instructions"] + json.dumps(r["tools"], ensure_ascii=False) + r["input"][0]["content"] for r in turns_of(sent))
    ours = {"standin": lines_of((REPO / "prompts" / "figure_standin.md").read_text(encoding="utf-8")),
            "dossier": [], "horizon": [], "reading rule": []}
    for f in SIX:
        ours["dossier"] += lines_of(arm_block(f, "adopted") or "")
        ours["horizon"] += lines_of(horizon_block(load_context(f)))
        ours["reading rule"] += lines_of(bt.ca.manifest_of(f)["reading_rule"] or "")
    for name, lines in ours.items():
        check(f"no line of the {name} text reaches the model ({len(lines)} looked for)", bool(lines) and not [x for x in lines if x in seen])
    asked = "\n".join(re.sub(r"\{.*?\}", "", r["instructions"].split("You have a library")[0]) + json.dumps(r["tools"]) for r in turns_of(sent))
    check("nothing calls the library the figure's own", not re.search(
        r"your (own )?(writings|works|corpus|books)|\bmy\b|_my_|oracle|Facts supplied|thinkers", asked, re.I))

    # The swap: what each turn was given, by whose corpus it is in.
    ids = {f: {json.loads(x)["chunk_id"] for x in (REPO / "corpora" / f / "data" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()} for f in SIX}
    check("a pair's corpora share no passage id", all(not ids[f] & ids[g] for f, g in PARTNERS.items()))
    strays, given, bound_wrong, authors, tallies = [], 0, [], [], []
    for turn, r in ended.items():
        doc, arm, copy_, figure = turn.split(":")
        library = {"own": figure, "lent": PARTNERS[figure], "none": None}[arm]
        mine = [e for e in bt.phase12.read_events(folder / r["run_id"]) if e.get("figure") == figure]
        for e in mine:
            p = e["payload"]
            got = [p["passage_id"]] if e["type"] == "passage_opened" else []
            if e["type"] == "tool_result":
                x = p["result"]
                got = [y["passage_id"] for y in x.get("results", x.get("passages", [x] if "text" in x else []))]
                if p["name"] == "list_works" and set(x) != {"included_works", "translator", "period"}:
                    authors.append(turn)
            given += len(got)
            strays += [turn for i in got if library is None or i not in ids[library]]
        b = next(e["payload"] for e in mine if e["type"] == "figure_bound")
        meta = json.loads((REPO / "corpora" / library / "data" / "chunk_report.json").read_text()) if library else None
        prompt = "prompts/books_none.md" if arm == "none" else "prompts/books_library.md"
        sha = lambda x: hashlib.sha256(x).hexdigest()  # noqa: E731
        good = {"figure_id": figure, "books_arm": arm, "copy": int(copy_), "library_figure_id": library,
                "tools": [t["name"] for t in TOOLS] if library else [],
                "prompts": {prompt: sha((REPO / prompt).read_bytes())}, "instructions_sha256": sha(wanted(turn)["instructions"].encode()),
                "chunks_sha256": sha((REPO / "corpora" / library / "data" / "chunks.jsonl").read_bytes()) if meta else None,
                "document": doc, "document_sha256": sha(TEXTS[int(doc[1]) - 1].encode())}
        bound_wrong += [turn] if b != good else []
        tallies.append((arm, [tuple(x.values()) for x in next(e["payload"]["points"] for e in mine if e["type"] == "citation_check")]))
    check("lent gives only the partner's passages, own only the figure's", not strays and given == 72 * 12, (strays[:3], given))
    check("list_works never says whose they are", not authors, authors[:3])
    check("figure_bound records what the brief lists", not bound_wrong, bound_wrong[:3])
    expect = {True: [("opened", True), ("opened", True), ("null", True), ("not_opened", True), ("unknown", False)],
              False: [(None, True)] * 4 + [(None, False)]}
    check("unopened and unknown passages, and words not in the document, are recorded and fail nothing",
          all(t == expect[arm != "none"] for arm, t in tallies), tallies[0])
    check("18 run folders and the probe's, all finished", len({r["run_id"] for r in ended.values()}) == 18 and all(
        bt.ca.ct.finished(p.parent)[0] for p in folder.glob("*/events.jsonl")) and len(list(folder.glob("*/events.jsonl"))) == 19)
    check("one push, counts, cost and time only", len(pushes) == 1 and re.fullmatch(
        r"Books test finished: 108 turns complete, 0 failed; \$\d+\.\d\d; 0 h \d+ min\.", pushes[0]), pushes)
    check("the state's cost is the traces' cost", abs(state.spent() - sum(bt.phase12.events_cost(
        bt.phase12.read_events(p.parent)) for p in folder.glob("*/events.jsonl"))) < 1e-6)
    s = bt.status(folder)
    check("--status: the counts by arm", s["probe_calls"] == 1 and all(
        {k: s["arms"][a][k] for k in w} == w for a, w in {
            "own": {"complete": 36, "searched": 36, "opened_a_passage": 36, "points": 180, "with_a_passage": 144, "null": 36,
                    "not_opened": 36, "unknown": 36, "words_not_found": 36},
            "none": {"complete": 36, "searched": 0, "opened_a_passage": 0, "with_a_passage": 0, "null": 0, "words_not_found": 36}}.items()), s)


def case_order(tmp: Path) -> None:
    code, sent, _, state = go(tmp / "terra", model="terra")
    begun = list(dict.fromkeys(tuple(r["turn"].split(":")[:3]) for r in state.records if r["event"] == "start"))
    want = sorted(((d, a, c) for d in ("D1", "D2", "D3") for a in ("own", "lent", "none") for c in "12"),
                  key=lambda s: hashlib.sha256(f"{DOCS_SHA}\nbooks order\n{':'.join(s)}".encode()).hexdigest())
    check("the 18 sets run in the documents' order", code == 0 and begun == want, begun[:3])
    at = [r["event"] for r in state.records if r["event"] in ("start", "end")]
    check("six starts, then six ends, set by set", at == (["start"] * 6 + ["end"] * 6) * 18)
    check("--model terra: every request on Terra, the probe's too", {r["model"] for r in sent} == {"gpt-6.1-terra"})
    check("the caps are $1 and $3, $0.05 kept back", bt.CAP_USD == {"luna": 1.0, "terra": 3.0} and bt.MARGIN_USD == 0.05)
    with mock.patch.object(bt, "live", lambda folder, model, *a, **k: print(folder.relative_to(REPO)) or 0), \
            mock.patch.object(bt, "preflight", lambda *a: {}):
        where = [cli("--live", "--documents", "x", "--model", m)[1].split()[-1] for m in ("luna", "terra")]
    check("each model has its own folder", where == ["traces/books_test/luna", "traces/books_test/terra"], where)


# ---------------------------------------------------------------- resume and stops

def child(folder: Path) -> None:
    def behave(request, n):
        if n >= 60:
            os.kill(os.getpid(), signal.SIGKILL)
        return judging(request)
    go(folder, behave)


def case_resume(tmp: Path) -> None:
    folder = tmp / "luna"
    p = subprocess.run([sys.executable, "-m", "scripts.books_test_probe", "--child", str(folder)], capture_output=True, text=True)
    before = bt.ca.State(folder)
    started, ended = set(before.of("start")), set(before.of("end"))
    check("the runner was killed with turns under way", p.returncode == -signal.SIGKILL and started - ended, (p.returncode, p.stderr[-200:]))
    code, sent, _, after = go(folder)
    starts = [r["turn"] for r in after.records if r["event"] == "start"]
    check("every turn started once, across both", len(starts) == len(set(starts)) == 108, len(starts))
    check("what was under way is interrupted, and not repeated", set(after.of("interrupted")) == started - ended
          and len([r for r in turns_of(sent) if len(r["input"]) == 1]) == 108 - len(started))
    check("interrupted turns are closed with their cost", all(isinstance(r["cost_usd"], float) for r in after.of("interrupted").values())
          and sum(r["cost_usd"] for r in after.of("interrupted").values()) > 0)
    check("no second probe call", len(turns_of(sent)) == len(sent) and sum(r["event"] == "probe" for r in after.records) == 1)
    lost = len(started - ended)
    check("resumed to the end", code == 0 and after.counts() == {"started": 108, "complete": 108 - lost, "failed": lost}, after.counts())
    again = go(folder)
    check("run again, it sends nothing", again[0] == 0 and again[1] == [])


def case_stops(tmp: Path) -> None:
    def stop(name, behave, reason):
        folder = tmp / name
        code, sent, pushes, state = go(folder, behave)
        check(f"{name}: stops after one set", code == 1 and state.counts()["started"] == 6, state.counts())
        check(f"{name}: one push, and no class, code, figure or text in it", len(pushes) == 1 and re.fullmatch(
            rf"Books test stopped \({re.escape(reason)}\): \d+ turns complete, \d+ failed; \$\d+\.\d\d; 0 h \d+ min\.", pushes[0]), pushes)
        check(f"{name}: every run folder is finished", all((p.parent / "summary.json").is_file() for p in folder.glob("*/events.jsonl")))
        return state

    def raising(cls, status, api_code, only=""):
        def behave(request, n):
            if only in request["instructions"]:
                raise api_error(cls, status, api_code)
            return judging(request)
        return behave
    for name, behave in (("spend limit", raising(openai.RateLimitError, 429, "project_spend_limit_exceeded")),
                         ("quota", raising(openai.RateLimitError, 429, "insufficient_quota")),
                         ("key", raising(openai.AuthenticationError, 401, "invalid_api_key")),
                         ("one limit among six", raising(openai.RateLimitError, 429, "insufficient_quota", "Adam Smith"))):
        state = stop(name, behave, "limit")
        check(f"{name}: recorded by class, never by text", all("fake" not in r.get("class", "") for r in state.of("end").values()))
    stop("three in a row", lambda r, n: body(message("not json")), "three failed in a row")

    def broken(request, n):
        raise KeyError("ours")
    stop("crash", broken, "crash")

    code, _, _, state = go(tmp / "one of six", lambda r, n: body(message("no")) if r["instructions"].startswith("You are Adam Smith.") else judging(r))
    check("18 failures, never three in a row, do not stop it", code == 0 and state.counts() == {
        "started": 108, "complete": 90, "failed": 18}, state.counts())

    folder = tmp / "spend"
    code, _, pushes, state = go(folder, lambda r, n: judging(r, tokens=12_000))  # $0.006 a request
    check("the spend stops it", code == 1 and "(spend)" in pushes[0] and len(pushes) == 1 and state.counts()["started"] < 108
          and 0.90 < state.spent() <= 1.0, (pushes, state.spent()))
    caps = [json.loads(p.read_text())["annotations"]["run_cap_usd"] for p in folder.glob("*/summary.json")]
    check("a set's own cap is recorded, and never above a run's or what is left", max(caps) == CALLS.run_cap_usd and min(caps) < 0.2, caps)

    refused = raising(openai.AuthenticationError, 401, "invalid_api_key")
    refused.probe = True
    code, sent, pushes, state = go(tmp / "probe", refused)
    check("a refused probe: one call, no turn", code == 1 and len(sent) == 1 and state.counts()["started"] == 0
          and "(probe refused)" in pushes[0], pushes)
    code, sent, _, _ = go(tmp / "probe")
    check("and never a second probe call", code == 1 and sent == [])


# ---------------------------------------------------------------- invalid answers

def case_invalid(tmp: Path) -> None:
    good, plain = judgement(TEXTS[0], ["a", "b", "c"]), judgement(TEXTS[0])

    def fails(arm, *texts) -> bool:
        try:
            bt.parse(arm, [x if isinstance(x, str) else json.dumps(x) for x in texts])
        except bt.ca.AnswerInvalid:
            return True
        return False

    def but(answer, **more):
        return {**answer, "point_3": {**answer["point_3"], **more}}
    check("a good answer passes, in each arm", not fails("own", good) and not fails("lent", good) and not fails("none", plain))
    for name, arm, texts in (
            ("no message", "own", []), ("not JSON", "own", ["Here you are"]), ("two that validate", "own", [good, good]),
            ("four points", "own", [{k: v for k, v in good.items() if k != "point_5"}]), ("a sixth", "own", [{**good, "point_6": good["point_1"]}]),
            ("an empty point", "own", [but(good, point="")]), ("a blank point", "none", [but(plain, point=" \n")]),
            ("empty document_words", "none", [but(plain, document_words="")]), ("another side", "own", [but(good, side="both")]),
            ("no passage_id", "lent", [plain]), ("a passage_id in none", "none", [good])):
        check(f"{name}: invalid", fails(arm, *texts))
    check("one that validates beside one that does not: valid, as the control has it", not fails("own", good, "Done."))

    def behave(request, n):
        r = judging(request)
        if request["instructions"].startswith("You are Thomas Hobbes.") and r["output"][0]["type"] == "message":
            answer = json.loads(r["output"][0]["content"][0]["text"])
            return body(message(json.dumps({**answer, "point_2": {**answer["point_2"], "point": ""}})))
        return r
    code, sent, _, state = go(tmp / "luna", behave)
    ended = state.of("end")
    check("Hobbes's 18 fail as AnswerInvalid, and the rest are complete", code == 0 and all(
        (r["status"] == "failed" and r["class"] == "AnswerInvalid") == t.endswith("thomas_hobbes") for t, r in ended.items()))
    check("none is asked again", len([r for r in turns_of(sent) if len(r["input"]) == 1]) == 108 and len(turns_of(sent)) == 72 * 3 + 36)
    check("a failed turn has no answer in the packets", all("thomas_hobbes" not in t for t in bt.complete_turns(tmp / "luna")))


# ---------------------------------------------------------------- the preflight

def case_preflight(tmp: Path) -> None:
    tmp.mkdir(parents=True)
    root, docs = tmp / "root", tmp / "secret-place" / "documents.md"
    docs.parent.mkdir()
    docs.write_text(DOCUMENTS, encoding="utf-8")
    for name in bt.PINS:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, root / name)
    folder, key = tmp / "luna", tmp / "key.json"
    key.write_text(json.dumps(blank_key()))
    everything = {"--live": ("--live", "--documents", docs), "--check": ("--check", "--documents", docs),
                  "--packets": ("--packets", tmp / "p", "--key", tmp / "k", "--documents", docs),
                  "--score": ("--score", "--key", key, "--sort", "claude", tmp, "--sort", "gemini", tmp, "--json", tmp / "o.json", "--md", tmp / "o.md")}

    def refused(name, argv, sha=DOCS_SHA):
        with pinned_to(sha):
            code, said, sent = cli(*argv, folder=folder, root=root)
        check(f"{name}: refused, with no call and nothing written", code == 2 and said.startswith("refused:") and sent == []
              and not folder.exists() and not (tmp / "p").exists() and not (tmp / "o.json").exists(), (code, said))
        check(f"{name}: no path and no text said", "secret-place" not in said and not any(x in said for x in lines_of(DOCUMENTS)))

    with pinned_to(DOCS_SHA):
        code, said, sent = cli("--check", "--documents", docs, folder=folder, root=root)
    check("--check on good documents passes, with no call and nothing written", code == 0 and sent == [] and not folder.exists(), said)
    counts = [len(t.split()) for t in TEXTS]
    check("and prints counts only", re.findall(r"^(D\d): (\d+) words; \"weakness\" 0, \"flaw\" 0$", said, re.M)
          == [(f"D{i}", str(n)) for i, n in enumerate(counts, 1)] and len(said.splitlines()) == 4, said)
    for name in bt.PINS:
        good = (root / name).read_bytes()
        (root / name).write_bytes(good[:-2] + bytes([good[-2] ^ 1]) + good[-1:])
        for what, argv in everything.items():
            refused(f"{name} wrong by a byte, {what}", argv)
        (root / name).write_bytes(good)
    for name, text in (("the documents wrong by a byte", DOCUMENTS.replace("spring", "sprinh")),):
        docs.write_text(text, encoding="utf-8")
        for what in ("--live", "--check", "--packets"):
            refused(f"{name}, {what}", everything[what])
    refused("a key of other documents, --score", everything["--score"], sha="0" * 64)
    two, bad = DOCUMENTS.split("# DOCUMENT 3")[0], {}
    bad["two documents"] = two
    bad["four documents"] = DOCUMENTS + "\n# DOCUMENT 4\n\nOne more.\n"
    bad["an empty document"] = two + "# DOCUMENT 3\n\n \n"
    bad["out of order"] = DOCUMENTS.replace("# DOCUMENT 1", "# DOCUMENT 9")
    for phrase in ("answer key", "Planted", "SOUND ITEM"):
        bad[f"the phrase {phrase!r}"] = DOCUMENTS + f"\nSee the {phrase}.\n"
    for name, text in bad.items():  # pinned to themselves: refused for what they are, not for their hash
        docs.write_text(text, encoding="utf-8")
        refused(name, everything["--live"], sha=hashlib.sha256(text.encode()).hexdigest())
    docs.unlink()
    refused("no documents file", everything["--live"])
    docs.write_text(DOCUMENTS, encoding="utf-8")

    def missing(*a, **k):
        raise bt.hybrid.CorpusUnavailable("gone")
    with mock.patch.object(bt.hybrid, "load_figure", missing):
        refused("a corpus that does not load", everything["--live"])
    builds = []
    real = bt.hybrid.load_figure
    with mock.patch.object(bt.hybrid, "load_figure", lambda *a, **k: builds.append((a[0], k)) or real(*a, **k)), pinned_to(DOCS_SHA):
        pushes = []
        code, said, sent = cli("--live", "--documents", docs, folder=folder, root=root, push=lambda t: pushes.append(t) or "ok", awake=False)
    check("--live on good documents runs to the end, by the command line", code == 0 and len(pushes) == 1
          and bt.ca.State(folder).counts()["complete"] == 108)
    check("all six corpora are loaded before the probe, and none may be built", [b[0] for b in builds[:6]] == SIX
          and all(b[1] == {"allow_build": False} for b in builds))
    kept = "".join(p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file())
    check("the documents' path is in no file it wrote, nor said", "secret-place" not in kept + said + pushes[0])
    check("nor is any text of theirs said or pushed", not any(x in said + pushes[0] for x in lines_of(DOCUMENTS)))


# ---------------------------------------------------------------- the packets

PLANT = " Hobbes says so in Leviathan, and Smith agrees, but no Kantian does."


def case_packets(tmp: Path) -> None:
    tmp.mkdir(parents=True)
    docs = tmp / "documents.md"
    docs.write_text(DOCUMENTS, encoding="utf-8")
    folder = tmp / "luna"

    def behave(request, n):
        if request["instructions"].startswith("You are Adam Smith.") and not request["tools"] and "rota" in request["input"][0]["content"]:
            return body(message("no"))
        # Kant plants, with books and lent ones, never with none
        return judging(request, first=PLANT if request["instructions"].startswith("You are Immanuel Kant.") and request["tools"] else "")
    go(folder, behave)
    turns = bt.complete_turns(folder)
    check("106 complete answers to packet", len(turns) == 106)
    out, kd = tmp / "packets", tmp / "blind-key"
    with pinned_to(DOCS_SHA):
        code, said, sent = cli("--packets", out, "--key", kd, "--documents", docs, folder=folder)
    check("--packets writes four packets and, elsewhere, the key", code == 0 and sent == [] and sorted(p.name for p in out.iterdir())
          == ["books-match.md", *(f"books-sort-{d}.md" for d in ("D1", "D2", "D3"))] and [p.name for p in kd.iterdir()] == ["books-key.json"], said)
    key = json.loads((kd / "books-key.json").read_text(encoding="utf-8"))
    files = {p.name: p.read_text(encoding="utf-8") for p in out.iterdir()}
    said_of = {f"{t}:{i}": p for t, r in turns.items() for i, p in enumerate(r["points"], 1)}
    placed, wrong, lists = [], [], ""
    for d, text in zip(("D1", "D2", "D3"), TEXTS):
        packet = files[f"books-sort-{d}.md"]
        prompt = (REPO / "heldout" / "books_reader_sort.md").read_text(encoding="utf-8").rstrip()
        head, *parts = re.split(r"^# Part ([ABC])$", packet, flags=re.M)
        check(f"{d}: the reader's prompt whole, the document, then three parts", head.strip() == f"{prompt}\n\n# The document\n\n{text}"
              and parts[::2] == ["A", "B", "C"])
        lists += "".join(parts[1::2])
        for letter, part in zip("ABC", parts[1::2]):
            blocks = re.findall(r"^\*\*([ABC]\d\d)\*\* \((for|against)\)\nWords: \"(.*)\"\nPoint: (.*)$", part, re.M)
            check(f"{d} {letter}: numbered in order, one pair's, nothing else in it", [b[0] for b in blocks]
                  == [f"{letter}{n:02d}" for n in range(1, len(blocks) + 1)] and len(part.strip().splitlines()) == 4 * len(blocks) - 1
                  and {key["points"][d][b[0]]["turn"].split(":")[3] for b in blocks} == set(key["parts"][d][letter]))
            for number, side, words, point in blocks:
                k = key["points"][d][number]
                identity = f"{k['turn']}:{k['point']}"
                p = said_of[identity]
                placed.append(identity)
                serial = re.match(r"Matter \d+\.", p["point"])[0]
                if (side, words) != (p["side"], " ".join(p["document_words"].split())) or not point.startswith(serial) or k["turn"][:2] != d:
                    wrong.append(identity)
    check("every point is in exactly one place", sorted(placed) == sorted(said_of) and len(placed) == 530, len(placed))
    check("the key leads back to it", not wrong, wrong[:3])
    check("60 points in a part when all are complete", [len(key["points"][d]) for d in ("D1", "D2", "D3")] == [180, 170, 180])

    items = re.split(r"^(?=\*\*M\d\d\*\* )", files["books-match.md"], flags=re.M)
    check("the match prompt whole, then 36 items", items[0].strip() == (REPO / "heldout" / "books_reader_match.md").read_text(encoding="utf-8").strip()
          and [i[2:5] for i in items[1:]] == [f"M{n:02d}" for n in range(1, 37)] == sorted(key["items"]))
    wrong = []
    for text in items[1:]:
        k = key["items"][text[2:5]]
        turn = turns[k["turn"]]
        first, second = (x.strip() for x in re.split(r"^\*\*Passage [12]\*\*$", text, flags=re.M)[1:])
        cited, decoy = (first, second) if k["answer"] == 1 else (second, first)
        p = turn["points"][k["point"] - 1]
        if not (p["passage_id"] == k["cited"] != k["decoy"] and k["cited"] in turn["opened"] and k["decoy"] in turn["opened"]
                and cited == turn["opened"][k["cited"]].strip() and decoy == turn["opened"][k["decoy"]].strip() and cited != decoy
                and re.match(r"Matter \d+\.", p["point"])[0] in text):
            wrong.append(text[2:5])
        lists += re.split(r"^\*\*Passage 1\*\*$", text, flags=re.M)[0]
    check("an item's answer is the cited passage, the other one opened and not it", not wrong, wrong)
    check("one item for each figure, document and arm with books, from copy 1", sorted(i["turn"] for i in key["items"].values())
          == sorted(f"{d}:{a}:1:{f}" for d in ("D1", "D2", "D3") for a in ("own", "lent") for f in SIX))
    check("which passage comes first is drawn", {i["answer"] for i in key["items"].values()} == {1, 2})
    thin = {t: {**r, "opened": dict(list(r["opened"].items())[:1])} if t == "D1:own:1:adam_smith" or "D1:lent" in t and "adam" in t else r
            for t, r in turns.items()}
    got = [bt.match_item(thin, "D1", a, "adam_smith", "s") for a in ("own", "lent")]
    check("copy 2 where copy 1 gives none; no item where neither does", got[0]["turn"] == "D1:own:2:adam_smith" and got[1] is None)

    whole = "".join(files.values())
    runs = {r["run_id"] for r in bt.ca.State(folder).records if "run_id" in r}
    passages = {i for r in turns.values() for i in r["opened"]} | {p["passage_id"] for r in turns.values() for p in r["points"] if p.get("passage_id")}
    names = [bt.ca.manifest_of(f)["author"] for f in SIX]
    check("no figure, run id, passage id, model, salt or identity in any packet", not [
        x for x in [*SIX, *runs, *passages, "luna", "terra", "gpt-", key["salt"], ":own:", ":lent:", "books_test"] if x in whole])
    check("no name, arm or copy in any list of points", not [x for x in names if x in lists]
          and not re.search(r"\b(own|lent|none|copy|library|passage_id|bearing)\b|It bears", lists))
    listed = {d: files[f"books-sort-{d}.md"].split("# Part A")[1] for d in ("D1", "D2", "D3")}
    check("a planted surname and title are masked", not re.search(r"Hobbes|Leviathan", lists) and "[…] says so in […], and […] agrees, but no Kantian does." in listed["D1"])
    check("one that is also in the document is not", "Smith" not in listed["D1"] + listed["D3"] and listed["D2"].count("and Smith agrees") == 4)
    check("the key counts the masks by arm", key["masks"]["sort"] == {"own": 16, "lent": 16, "none": 0}
          and sum(key["masks"]["match"].values()) == files["books-match.md"].count("[…]"), key["masks"])
    documents = dict(zip(("D1", "D2", "D3"), TEXTS))
    a, b, again = (bt.packets(turns, documents, DOCS_SHA, "luna", s)[1] for s in ("one", "two", "one"))
    check("two salts give two orders, one salt one", a["points"] != b["points"] and a["items"] != b["items"] and a == again)
    check("the pairs' order is drawn for each document", len({tuple(map(tuple, bt.packets(turns, documents, DOCS_SHA, "luna", s)[1]["parts"][d].values()))
                                                             for s in ("one", "two") for d in ("D1", "D2", "D3")}) > 1)
    first = out / f"books-sort-{'D1'}.md"  # spelled so that no reader of this file takes it for a page of docs/
    before = first.read_bytes()
    with pinned_to(DOCS_SHA):
        for name, p, k in (("packets that exist", out, tmp / "k2"), ("a key that exists", tmp / "p2", kd),
                           ("the key in the packets' folder", tmp / "p3", tmp / "p3"), ("the key inside it", tmp / "p3", tmp / "p3" / "key"),
                           ("a folder inside traces/", REPO / "traces" / "books-probe", tmp / "k3")):
            code, said, _ = cli("--packets", p, "--key", k, "--documents", docs, folder=folder)
            check(f"{name}: refused", code == 2 and said.startswith("refused:"), said)
    check("and nothing was written", first.read_bytes() == before and not any(
        (tmp / x).exists() for x in ("k2", "p2", "p3", "k3")) and not (REPO / "traces" / "books-probe").exists())


# ---------------------------------------------------------------- made-up readings

PAIRED = (("immanuel_kant", "niccolo_machiavelli"), ("adam_smith", "florence_nightingale"), ("thomas_hobbes", "frederick_douglass"))
CELLS = [(d, f) for d in ("D1", "D2", "D3") for pair in PAIRED for f in pair]


def turn(cell, arm, copy_) -> str:
    return f"{cell[0]}:{arm}:{copy_}:{cell[1]}"


def blank_key(missing=()) -> dict:
    """A key with every answer but the missing: numbered pair by pair, in no hidden order."""
    points = {d: {} for d in ("D1", "D2", "D3")}
    for d in points:
        for letter, pair in zip("ABC", PAIRED):
            turns = [t for f in pair for a in ("own", "lent", "none") for c in (1, 2) if (t := turn((d, f), a, c)) not in missing]
            for n, (t, i) in enumerate(product(turns, range(1, 6)), 1):
                points[d][f"{letter}{n:02d}"] = {"turn": t, "point": i, "passage": None if ":none:" in t else "opened", "words_found": True}
    return {"salt": "s", "model": "luna", "documents_sha256": DOCS_SHA, "parts": {}, "points": points, "items": {},
            "masks": {"sort": {"own": 0, "lent": 0, "none": 0}, "match": {"own": 0, "lent": 0, "none": 0}}}


def sorting(key: dict, labels: dict[str, str]) -> dict[str, dict[str, int]]:
    """labels: turn → up to five one-letter labels; points of one part with one label share a group, and a
    point with none is alone in its group."""
    out = {}
    for d, points in key["points"].items():
        groups, out[d] = {}, {}
        for number, p in points.items():
            given = labels.get(p["turn"], "")
            label = (number[0], given[p["point"] - 1]) if p["point"] <= len(given) else number
            out[d][number] = groups.setdefault(label, len(groups) + 1)
    return out


class Scored:
    """--score itself on made-up files; .doc is the JSON it wrote."""

    def __init__(self, tmp: Path, claude: dict, gemini: dict | None = None, missing=(), match=None, flaws=None):
        self.at = tmp / f"s{next(SERIAL)}"
        key = blank_key(missing)
        sorts = {"claude": sorting(key, claude), "gemini": sorting(key, claude if gemini is None else gemini)}
        argv = []
        for reader, reading in sorts.items():
            (self.at / reader).mkdir(parents=True)
            for d, rows in reading.items():
                (self.at / reader / f"{d}.md").write_text("Here it is:\n```\n" + "".join(f"{n} | {g}\n" for n, g in rows.items()) + "```\n")
            argv += ["--sort", reader, self.at / reader]
        if match:
            total, right = match
            key["items"] = {f"M{n:02d}": {"turn": turn(CELLS[n % 18], ("own", "lent")[n % 2], 1), "point": 1, "cited": "x", "decoy": "y",
                                          "answer": 1 + n % 2} for n in range(1, total + 1)}
            (self.at / "match.md").write_text("".join(f"{m} | {i['answer'] if n < right else 3 - i['answer']} | {'high' if n < 10 else 'low'}\n"
                                                      for n, (m, i) in enumerate(key["items"].items())))
            argv += ["--match", self.at / "match.md"]
        if flaws is not None:
            found = {d: {p: {} for p in "ABC"} for d in sorts["claude"]}
            for d, rows in sorts["claude"].items():
                for n, g in rows.items():
                    p = key["points"][d][n]
                    found[d][n[0]].setdefault(str(g), []).extend(flaws.get((p["turn"], p["point"]), []))
            (self.at / "flaws.json").write_text(json.dumps(found))
            argv += ["--flaws", self.at / "flaws.json"]
        (self.at / "key.json").write_text(json.dumps(key))
        self.key, self.sorts = key, sorts
        self.argv = ["--score", "--key", self.at / "key.json", *argv, "--json", self.at / "out.json", "--md", self.at / "out.md"]
        with pinned_to(DOCS_SHA):
            self.code, self.said, _ = cli(*self.argv)
        self.doc = json.loads((self.at / "out.json").read_text()) if self.code == 0 else None

    def exact(self, reader, claim, what):
        return Fraction(self.doc["readers"][reader][claim][what]["exact"])


def share(cells, arm="own", labels="s") -> dict[str, str]:
    """In these cells, the arm's two answers share this many points: each adds 2 × that to the gap's twentieths."""
    return {turn(c, arm, k): labels for c in cells for k in (1, 2)}


def by_hand(key, reading, cell, swap=0) -> Fraction:
    """A cell's own-lent gap from the reading alone, its four answers paired off in the swap'th way."""
    names = [turn(cell, a, c) for a, c in ((("own", 1), ("own", 2), ("lent", 1), ("lent", 2)), (("own", 1), ("lent", 1), ("own", 2), ("lent", 2)),
                                           (("own", 1), ("lent", 2), ("own", 2), ("lent", 1)))[swap]]
    a, b, c, d = ([reading[cell[0]][n] for n, p in key["points"][cell[0]].items() if p["turn"] == t] for t in names)

    def shared(x, y):
        y, n = list(y), 0
        for g in x:  # each point of the one takes a partner in the other, once
            if g in y:
                y.remove(g)
                n += 1
        return Fraction(n, 5)
    return (shared(a, b) + shared(c, d)) / 2 - (shared(a, c) + shared(a, d) + shared(b, c) + shared(b, d)) / 4


def case_scores(tmp: Path) -> None:
    H, R, U = "holds", "refuted", "undecided"

    def says(name, claim, want, *a, **k):
        s = Scored(tmp, *a, **k)
        check(f"{claim} {name}: {want}", s.code == 0 and s.doc["verdicts"][claim] == want, s.doc["verdicts"] if s.doc else s.said)
        return s
    all_two = share(CELLS)                                   # every cell 2 twentieths: a gap of exactly 0.10
    one_less = {**all_two, turn(CELLS[0], "own", 1): "st", turn(CELLS[0], "lent", 1): "t"}  # one cell 1: 35 of 360
    lost = [turn(c, "lent", 2) for c in CELLS]

    s = says("exactly 0.10", "B1", H, all_two)
    check("B1 exactly 0.10: the gap and the chance", s.exact("claude", "B1", "gap") == Fraction(1, 10)
          and s.exact("claude", "B1", "chance") == Fraction(1, 3 ** 18), s.doc["readers"]["claude"])
    s = says("just under 0.10", "B1", R, one_less)
    check("B1 just under: 35/360", s.exact("gemini", "B1", "gap") == Fraction(35, 360))
    says("one reader each way", "B1", U, all_two, one_less)
    says("one reader each way, turned", "B1", U, one_less, all_two)
    check("B1 on 15 cells", says("on 15 cells", "B1", H, all_two, missing=lost[:3]).doc["readers"]["claude"]["B1"]["cells"] == 15)
    says("on 14 cells", "B1", U, all_two, missing=lost[:4])
    says("refuted, but on 14 cells", "B1", U, {}, missing=lost[:4])
    full = lambda n: {**share(CELLS[:n], "own", "sssss"), **share(CELLS[:n], "lent", "ttttt")}  # noqa: E731
    s = says("gap 1/9 but its chance 1/9", "B1", R, full(2))
    check("B1 chance 1/9", (s.exact("claude", "B1", "gap"), s.exact("claude", "B1", "chance")) == (Fraction(1, 9), Fraction(1, 9)))
    s = says("gap 1/6, its chance 1/27", "B1", H, full(3))
    check("B1 chance 1/27", (s.exact("claude", "B1", "gap"), s.exact("claude", "B1", "chance")) == (Fraction(1, 6), Fraction(1, 27)))
    for name, labels in (("every group a singleton", {}), ("one group for all", {turn(c, a, k): "ggggg" for c in CELLS for a in ("own", "lent", "none") for k in (1, 2)})):
        s = says(name, "B1", R, labels)
        check(f"{name}: no gap, chance 1, nothing holds", all(s.exact(r, "B1", "gap") == 0 and s.exact(r, "B1", "chance") == 1
              and s.exact(r, "B2", "own_none") == 0 for r in ("claude", "gemini")) and s.doc["verdicts"]["B2"] == s.doc["verdicts"]["B3"] == R)
    s = says("answers more alike across than within", "B1", R, {turn(c, a, k): "s" if k == 1 else "t" for c in CELLS for a in ("own", "lent") for k in (1, 2)})
    check("then the gap is below nothing", s.exact("claude", "B1", "gap") == Fraction(-1, 10), s.doc["readers"]["claude"]["B1"])

    # B2: own-lent against own-none. Own's own likeness counts in both, so the gaps differ by lent's and none's.
    more = {**all_two, **share(CELLS[:1], "lent", "t")}
    s = says("the two gaps equal", "B2", R, all_two)
    check("B2 both 1/10", s.exact("claude", "B2", "own_lent") == s.exact("claude", "B2", "own_none") == Fraction(1, 10))
    s = says("own-lent larger by the least", "B2", H, more)
    check("B2 38/360 against 36/360", (s.exact("claude", "B2", "own_lent"), s.exact("claude", "B2", "own_none")) == (Fraction(38, 360), Fraction(1, 10)))
    says("own-none larger", "B2", R, {**all_two, **share(CELLS[:1], "none", "t")})
    says("one reader each way", "B2", U, more, all_two)
    none = [turn(c, "none", 1) for c in CELLS[1:]]
    s = says("on 15 cells with all six", "B2", H, more, missing=none[:3])
    check("while B1 keeps its 18", s.doc["readers"]["claude"]["B1"]["cells"] == 18 and s.doc["readers"]["claude"]["B2"]["cells"] == 15)
    check("B2 on 14 does not touch B1", says("on 14 cells with all six", "B2", U, more, missing=none[:4]).doc["verdicts"]["B1"] == H)

    # B3: Kant's own and his lent share a point; then Kant's own and Machiavelli's lent one too.
    kant, mach = CELLS[0], CELLS[1]
    name = {turn(kant, "own", 1): "a", turn(kant, "lent", 1): "a"}
    s = says("same name just ahead", "B3", H, name)
    check("B3 1/360 against 0", (s.exact("claude", "B3", "same_name"), s.exact("claude", "B3", "same_books")) == (Fraction(1, 360), 0))
    level = {turn(kant, "own", 1): "ab", turn(kant, "lent", 1): "a", turn(mach, "lent", 1): "b"}
    s = says("level", "B3", R, level)
    check("B3 1/360 each", s.exact("claude", "B3", "same_name") == s.exact("claude", "B3", "same_books") == Fraction(1, 360))
    says("same books ahead", "B3", R, {turn(kant, "own", 1): "b", turn(mach, "lent", 1): "b"})
    says("one reader each way", "B3", U, name, level)
    units = [turn((d, f), "own", 2) for d, f in (CELLS[2], CELLS[4], CELLS[6])]
    says("on 7 pairs and documents", "B3", H, name, missing=units[:2])
    says("on 6", "B3", U, name, missing=units)

    for total, right, want in ((36, 25, H), (36, 24, R), (35, 25, H), (35, 24, R), (30, 21, H), (30, 20, R), (29, 29, U)):
        s = says(f"{right} of {total}", "B4", want, {}, match=(total, right))
        check(f"B4 {right} of {total}: the count, by arm and by confidence", s.doc["match"]["right"] == right and all(
            sum(v["right"] for v in s.doc["match"][by].values()) == right for by in ("by_arm", "by_confidence")))

    own = [turn(c, "own", k) for c in CELLS for k in (1, 2)]
    s = says("own finds exactly 0.5 more", "B5", R, {}, flaws={(t, 1): [3] for t in own[:18]})
    check("B5 1/2", Fraction(s.doc["flaws"]["own_less_none"]["exact"]) == Fraction(1, 2))
    says("just under 0.5 more", "B5", H, {}, flaws={(t, 1): [3] for t in own[:17]})
    s = says("a flaw two groups find counts once, two in one group twice", "B5", H, {},
             flaws={(own[0], 1): [2], (own[0], 2): [2], (own[1], 4): [1, 6]})
    check("B5 3 flaws over 36 answers", Fraction(s.doc["flaws"]["by_arm"]["own"]["mean"]["exact"]) == Fraction(3, 36), s.doc["flaws"])
    says("none finds more", "B5", H, {}, flaws={(turn(c, "none", 1), 1): [1, 2, 3] for c in CELLS})
    s = Scored(tmp, {})
    check("without their files B4 and B5 wait", s.doc["verdicts"]["B4"] == s.doc["verdicts"]["B5"] == "waits")

    # The exact chance and gap against a count of all 81 relabellings of four cells, on labels drawn at random.
    for seed in range(6):
        draw = random.Random(seed)
        cells = draw.sample(CELLS, 4)
        labels = {turn(c, a, k): "".join(draw.choices("abcdef", k=5)) for c in cells for a in ("own", "lent") for k in (1, 2)}
        s = Scored(tmp, labels, missing=[turn(c, "lent", 1) for c in CELLS if c not in cells])
        values = [[by_hand(s.key, s.sorts["claude"], c, k) for k in range(3)] for c in cells]
        totals = [sum(v[k] for v, k in zip(values, ways)) for ways in product(range(3), repeat=4)]
        found = sum(v[0] for v in values)
        check(f"four cells, draw {seed}: the gap and the chance are a brute-force count's",
              s.exact("claude", "B1", "gap") == found / 4 and s.exact("claude", "B1", "chance") == Fraction(sum(t >= found for t in totals), 81),
              (found / 4, s.doc["readers"]["claude"]["B1"]))
    check("a group with two of one answer and one of the other counts once", bt.overlap(list("ggxyz"), list("gpqrs")) == bt.overlap(
        list("gpqrs"), list("ggxyz")) == Fraction(1, 5) and bt.overlap(list("ggxyz"), list("ggpqr")) == Fraction(2, 5))

    # What is printed beside.
    s = Scored(tmp, {**all_two, **name}, all_two)
    kinds = {k: sum(r["kind"] == k for r in s.doc["overlaps"]["claude"]) for k in bt.KINDS}
    check("every overlap, each once", kinds == {"own with own": 18, "lent with lent": 18, "none with none": 18, "own with lent (same name)": 72,
          "own with none": 72, "lent with none": 72, "own with partner's lent (same books)": 72,
          "own with partner's own (different name and books)": 36}, kinds)
    first, second = {"D1": {"A01": 1, "A02": 1, "A03": 2, "A04": 2, "B01": 1}}, {"D1": {"A01": 1, "A02": 1, "A03": 1, "A04": 2, "B01": 1}}
    check("agreement by hand: 3 of 6 pairs, kappa 0", bt.agreement(first, second, ("D1",)) == {"pairs": 6, "share": Fraction(1, 2), "kappa": 0})
    check("and with oneself, 1 and 1", bt.agreement(first, first, ("D1",)) == {"pairs": 6, "share": 1, "kappa": 1})
    md = (s.at / "out.md").read_text()
    check("the page has each verdict and every table", all(x in md for x in ("| B1 |", "| B5 | waits |", "same books", "kappa", "words not in the document", "| D3 |")))


# ---------------------------------------------------------------- what is refused

def case_refusals(tmp: Path) -> None:
    base = Scored(tmp, {}, match=(36, 30), flaws={})
    check("the untouched readings are accepted", base.code == 0, base.said)
    d2 = base.at / "gemini" / f"{'D2'}.md"
    match, flaws = base.at / "match.md", base.at / "flaws.json"

    def refuses(name, path, change, *said):
        good = path.read_text()
        path.write_text(change(good))
        argv = [*base.argv[:-4], "--json", tmp / "new.json", "--md", tmp / "new.md"]
        with pinned_to(DOCS_SHA):
            code, out, _ = cli(*argv)
        path.write_text(good)
        check(f"{name}: refused, saying which, and nothing written", code == 2 and all(x in out for x in said)
              and not (tmp / "new.json").exists() and not (tmp / "new.md").exists(), out)
    refuses("a sort number missing", d2, lambda t: t.replace("B07 | ", "B07 : "), "gemini D2", "missing B07")
    refuses("repeated", d2, lambda t: t + "A03 | 9\n", "gemini D2", "repeated A03")
    refuses("unknown", d2, lambda t: t + "A61 | 9\nD01 | 1\n", "gemini D2", "unknown A61, D01")
    refuses("all three at once", d2, lambda t: t.replace("C60 | ", "C99 | ") + "A03 | 9\n", "missing C60", "repeated A03", "unknown C99")
    refuses("a match item missing", match, lambda t: t.replace("M02 | ", "M02 "), "missing M02")
    refuses("a match item repeated", match, lambda t: t + "M05 | 1 | low\n", "repeated M05")
    refuses("a match item unknown", match, lambda t: t + "M37 | 1 | low\n", "unknown M37")
    refuses("a group with no flaws line", flaws, lambda t: json.dumps({**json.loads(t), "D1": {**json.loads(t)["D1"], "A": {}}}), "missing D1:A:1")
    refuses("a flaw numbered 7", flaws, lambda t: t.replace("[]", "[7]", 1), "1 to 6")
    out = (base.at / "out.json").read_bytes()
    with pinned_to(DOCS_SHA):
        code, said, _ = cli(*base.argv)
    check("scores that exist are not written over", code == 2 and "exists" in said and (base.at / "out.json").read_bytes() == out, said)
    with pinned_to(DOCS_SHA):
        code, said, _ = cli(*base.argv[:-4], "--json", REPO / "traces" / "x.json", "--md", tmp / "x.md")
    check("nor put inside traces/", code == 2 and not (REPO / "traces" / "x.json").exists())
    check("one reader alone is not scored", cli(*[a for i, a in enumerate(base.argv) if i not in (6, 7, 8)])[0] == 2)
    imports = [p.name for p in REPO.rglob("*.py") if not {".venv", "_tmp"} & set(p.parts) and p.name not in ("books_test.py", "books_test_probe.py", "control_arm.py", "control_arm_probe.py")
               and re.search(r"\bbooks_test\b", p.read_text(encoding="utf-8"))]
    check("nothing in the runtime names the script", not imports, imports)


CASES = {"requests": case_requests, "order": case_order, "resume": case_resume, "stops": case_stops, "invalid": case_invalid,
         "preflight": case_preflight, "packets": case_packets, "scores": case_scores, "refusals": case_refusals}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--child", type=Path)
    parser.add_argument("names", nargs="*", metavar="NAME", help=", ".join(CASES))
    args = parser.parse_args()
    if args.child:
        child(args.child)
        return 1  # it should have been killed
    if not args.offline:
        parser.error("this probe has only an offline mode: --offline")
    for name in args.names or CASES:
        print(f"-- {name}", flush=True)
        with tempfile.TemporaryDirectory(prefix="books-probe-") as d:
            CASES[name](Path(d) / name)
    print(f"books_test_probe: {cp.RAN - len(cp.FAILED)} of {cp.RAN} passed")
    return 1 if cp.FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
