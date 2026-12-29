"""The control (scripts.control_arm), proven offline with a fake model: no network, nothing written to traces/.

    python -m scripts.control_arm_probe --offline [NAME ...]

    requests   all 416 turns on the study's real questions, corpora and embedding model, with a fake client under
               the real call_model: each arm's exact request, and none of the full version's text in any
    order      each code's four sets in the seed's order
    resume     a runner killed part-way: what it had started is never started again, the rest is done once
    stops      the spend, three failures in a row, a project's spend limit, an account's quota, a refused key, a
               refused probe, a crash of ours; one push each, with counts, cost and time only
    words      made-up turns: a word in the question, one only the Oracle supplied, one only in extrapolation, one
               in an opened passage, one nothing supplied
    verdicts   every outcome of C1, C2 and C4 at its edge; each worked out again here from the JSON alone
    packet     the blind packet and its key
    refusals   what --blind and --score will not write over

`--child FOLDER` is the resume case's own subprocess.
"""

import argparse
import asyncio
import contextlib
from fractions import Fraction
import hashlib
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import httpx2
import openai

from choir.figure_turn import arm_block, horizon_block
from choir.oracle import load_context
from core import llm
from core.config import CALLS, SOLO, role_config
from retrieval.tools import TOOL_SCHEMAS
from scripts import control_arm as ca

REPO = Path(__file__).resolve().parent.parent
REQUEST = httpx2.Request("POST", "https://api.openai.com/v1/responses")
SEED = "0" * 64
FAILED: list[str] = []
RAN = 0


def check(name: str, ok: bool, detail="") -> None:
    global RAN
    RAN += 1
    if not ok:
        FAILED.append(name)
    print(f"{'ok  ' if ok else 'FAIL'}  {name}" + (f"  [{str(detail)[:300]}]" if not ok and detail != "" else ""))


# ---------------------------------------------------------------- the fake model

def body(output, tokens=20) -> dict:
    return {"id": "resp_fake", "object": "response", "status": "completed", "output": output,
            "usage": {"input_tokens": 100, "output_tokens": tokens, "total_tokens": 100 + tokens,
                      "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                      "output_tokens_details": {"reasoning_tokens": 0}}}


def message(text: str) -> list:
    return [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]}]


def call(name: str, **arguments) -> list:
    return [{"type": "function_call", "name": name, "call_id": f"c_{name}", "arguments": json.dumps(arguments)}]


def api_error(cls, status: int, code: str | None):
    return cls("fake", response=httpx2.Response(status, request=REQUEST), body={"code": code, "message": "fake"})


def answering(request: dict, tokens=20) -> dict:
    """A figure that, given tools, searches, opens one passage, and cites it and one it did not open."""
    if not request["tools"]:
        return body(message(json.dumps({"position": "I say so.", "reasoning": "Because."})), tokens)
    results = [json.loads(i["output"]) for i in request["input"] if i.get("type") == "function_call_output"]
    if not results:
        return body(call("search_my_corpus", query="virtue"), tokens)
    ids = [r["passage_id"] for r in results[0]["results"]]
    if len(results) == 1:
        return body(call("open_passage", passage_id=ids[0]), tokens)
    return body(message(json.dumps({"position": "I say so.", "reasoning": "Because.", "citations": [
        {"passage_id": p, "supports": "it"} for p in ids[:2]]})), tokens)


@contextlib.contextmanager
def fake_model(behave):
    """behave(request, n) → a response body, or raises. The probe's own request is answered plainly unless
    behave has `probe` set. Yields the list of every request sent."""
    sent = []

    async def create(*, timeout, **request):
        sent.append(json.loads(json.dumps(request)))
        await asyncio.sleep(0)
        if "input" in request and request["instructions"].startswith("Reply with") and not hasattr(behave, "probe"):
            return llm._Streamed(body(message("ready")), "")
        return llm._Streamed(behave(request, len(sent)), "")

    async def no_wait(_s):
        await asyncio.sleep(0)
    kept = llm._client, llm.pause_for
    llm._client = SimpleNamespace(responses=SimpleNamespace(with_raw_response=SimpleNamespace(create=create)))
    llm.pause_for = no_wait
    try:
        yield sent
    finally:
        llm._client, llm.pause_for = kept


def go(folder: Path, asked, behave, seed=SEED):
    """--live's own function on a fake model: (exit code, requests, pushes, state)."""
    pushes = []
    with fake_model(behave) as sent, contextlib.redirect_stdout(io.StringIO()):
        code = ca.live(folder, asked, seed, push=lambda t: pushes.append(t) or "ok", awake=False)
    return code, sent, pushes, ca.State(folder)


def turns_of(sent) -> list[dict]:
    return [r for r in sent if not r["instructions"].startswith("Reply with")]


# ---------------------------------------------------------------- the real questions, a fake model

def lines_of(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines() if len(x.strip()) >= 40]


def case_requests(tmp: Path) -> None:
    asked, seed = ca.questions(), ca.seed_of()
    figures = sorted({f for q in asked.values() for f in q["figures"]})
    check("26 codes, four figures each: 104 cells",
          len(asked) == 26 and all(len(q["figures"]) == 4 for q in asked.values()))
    code, sent, pushes, state = go(tmp / "control", asked, lambda r, n: answering(r), seed)
    ended = state.of("end")
    check("416 turns, each started once, each complete", code == 0 and state.counts() == {
        "started": 416, "complete": 416, "failed": 0} and sum(r["event"] == "start" for r in state.records) == 416,
        state.counts())
    first = [r for r in turns_of(sent) if len(r["input"]) == 1]
    manifests = {f: ca.manifest_of(f) for f in figures}
    template = {a: (REPO / "prompts" / f"control_{a}.md").read_bytes() for a in ca.ARMS}
    sizes = {a: t.count(b"\n") for a, t in template.items()}
    check("each prompt is one paragraph with one trailing newline",
          sizes == {"bare": 1, "books": 1} and all(t.endswith(b"\n") for t in template.values()))

    contribution = json.loads(json.dumps(ca.CONTRIBUTION_FORMAT))["schema"]["properties"]
    want = []
    for q in asked.values():
        for f in q["figures"]:
            m = manifests[f]
            for arm in ("bare", "books"):
                text = template[arm].decode().replace("{author}", m["author"]).replace(
                    "{works}", ", ".join(m["included_works"]))
                fields = ["position", "reasoning"] + (["citations"] if arm == "books" else [])
                for cfg in (role_config("figure"), SOLO["terra"]):
                    want.append({"model": cfg.model, "instructions": text,
                                 "input": [{"role": "user", "content": q["question"]}],
                                 "tools": json.loads(json.dumps(TOOL_SCHEMAS)) if arm == "books" else [],
                                 "reasoning": {"effort": "low"}, "store": False,
                                 "include": ["reasoning.encrypted_content"],
                                 "text": {"format": {"type": "json_schema", "name": "contribution", "strict": True,
                                                     "schema": {"type": "object",
                                                                "properties": {k: contribution[k] for k in fields},
                                                                "required": fields, "additionalProperties": False}}}})
    key = lambda r: json.dumps(r, sort_keys=True)  # noqa: E731
    check("every first request is exactly the brief's, and there are 416", sorted(map(key, first)) == sorted(map(key, want)))
    check("the config's store rule and effort are today's", CALLS.store_responses is False
          and role_config("figure").reasoning_effort == SOLO["terra"].reasoning_effort == "low")
    later = [r for r in turns_of(sent) if len(r["input"]) > 1]
    check("a later request adds only the model's own calls and the tools' answers", len(later) == 416 and all(
        {i.get("type") for i in r["input"][1:]} <= {"function_call", "function_call_output"} for r in later))
    check("bare is never given a tool", all(r["tools"] == [] for r in turns_of(sent)
                                             if "passage_id" not in r["instructions"]))

    # None of the full version's text: its prompt, dossiers, Horizons, facts, thinker line, Oracle.
    seen = "\n".join(r["instructions"] + json.dumps(r["tools"], ensure_ascii=False)
                     + "\n".join(str(i.get("content")) for i in r["input"][:1]) for r in turns_of(sent))
    ours = {"standin": lines_of((REPO / "prompts" / "figure_standin.md").read_text(encoding="utf-8")),
            "dossier": [], "horizon": [], "reading rule": []}
    for f in figures:
        ours["dossier"] += lines_of(arm_block(f, "adopted") or "")
        ours["horizon"] += lines_of(horizon_block(load_context(f)))
        ours["reading rule"] += lines_of(manifests[f]["reading_rule"] or "")
    for name, lines in ours.items():
        check(f"no line of the {name} text reaches the model ({len(lines)} looked for)",
              bool(lines) and not [x for x in lines if x in seen])
    check("no Oracle, no facts, no thinker line", not re.search(
        r"ask_oracle|oracle|Facts supplied|one of (the|several|four) thinkers", seen, re.I))
    check("one run folder per code, arm and model, all finished",
          len({r["run_id"] for r in ended.values()}) == 104 and all(
              ca.ct.finished(tmp / "control" / r["run_id"])[0] for r in ended.values()))
    check("one push, counts, cost and time only", len(pushes) == 1 and re.fullmatch(
        r"Control finished: 416 turns complete, 0 failed; \$\d+\.\d\d; 0 h \d+ min\.", pushes[0]), pushes)
    check("the state's cost is the traces' cost", abs(state.spent() - sum(ca.phase12.events_cost(
        ca.phase12.read_events(p.parent)) for p in (tmp / "control").glob("*/events.jsonl"))) < 1e-6)

    # The same folder, scored against the study's own full runs. Only its shape is looked at.
    full, warnings = ca.full_rows(asked)
    rows = ca.control_rows(tmp / "control", asked) + full
    check("the full arm reads with no warning", not warnings, warnings)
    doc = ca.score(rows, warnings)
    check("104 cells in all three ways on both models", [doc["models"][m]["cells"] for m in ca.MODELS] == [104, 104])
    check("full: 200 Luna turns, 104 Terra turns", [doc["models"][m]["ways"]["full"]["turns"] for m in ca.MODELS]
          == [200, 104])
    check("full's unaccounted words never exceed Phase 12's own count", all(
        sum(not h["supplied_by"] for h in r["hits"]) <= r["phase12_unbridged"] for r in full))
    check("books: every turn searched, opened one, and cited one it had not opened", all(
        doc["models"][m]["books"] == {"turns": 104, "searched": 104, "opened": 104, "cited": 104,
                                      "cited_not_opened": 104, "searches": 104, "passages_opened": 104,
                                      "passages_cited": 208, "passages_cited_not_opened": 104} for m in ca.MODELS))
    check("no question's text in the scores", not any(q["question"] in json.dumps(doc, ensure_ascii=False)
                                                      + ca.markdown(doc) for q in asked.values()))


def case_order(tmp: Path) -> None:
    asked = made_up_questions(3)
    _, _, _, state = go(tmp / "control", asked, lambda r, n: answering(r))
    begun = list(dict.fromkeys(tuple(r["turn"].split(":")[:3]) for r in state.records if r["event"] == "start"))
    want = [(c, *s) for c in sorted(asked) for s in sorted(
        [(a, m) for a in ("bare", "books") for m in ("luna", "terra")],
        key=lambda s: hashlib.sha256(f"{SEED}\ncontrol order\n{c}:{s[0]}:{s[1]}".encode()).hexdigest())]
    check("the sets run in the seed's order", begun == want)
    check("the order differs between codes", len({tuple(s[1:] for s in want[i:i + 4]) for i in (0, 4, 8)}) > 1)


# ---------------------------------------------------------------- resume and stops

FOUR = ["aristotle", "confucius", "david_hume", "plato"]


def made_up_questions(n: int) -> dict:
    return {f"Z1-{i:02d}": {"question": f"What of case {i}?", "figures": FOUR} for i in range(1, n + 1)}


def child(folder: Path) -> None:
    def behave(request, n):
        if n >= 30:
            os.kill(os.getpid(), signal.SIGKILL)
        return answering(request)
    go(folder, made_up_questions(3), behave)


def case_resume(tmp: Path) -> None:
    folder, asked = tmp / "control", made_up_questions(3)
    p = subprocess.run([sys.executable, "-m", "scripts.control_arm_probe", "--child", str(folder)],
                       capture_output=True, text=True)
    before = ca.State(folder)
    started, ended = set(before.of("start")), set(before.of("end"))
    check("the runner was killed with turns under way", p.returncode == -signal.SIGKILL and started - ended,
          (p.returncode, p.stderr[-200:]))
    code, sent, _, after = go(folder, asked, lambda r, n: answering(r))
    starts = [r["turn"] for r in after.records if r["event"] == "start"]
    check("every turn started once, across both", len(starts) == len(set(starts)) == 48)
    check("what was under way is interrupted, and not repeated", set(after.of("interrupted")) == started - ended
          and len([r for r in turns_of(sent) if len(r["input"]) == 1]) == 48 - len(started))
    check("no second probe call", len(turns_of(sent)) == len(sent)
          and sum(r["event"] == "probe" for r in after.records) == 1)
    check("resumed to the end", code == 0 and after.counts() == {
        "started": 48, "complete": 48 - len(started - ended), "failed": len(started - ended)}, after.counts())
    again = go(folder, asked, lambda r, n: answering(r))
    check("run again, it sends nothing", again[0] == 0 and again[1] == [])


def case_stops(tmp: Path) -> None:
    asked = made_up_questions(6)

    def stop(name, behave, reason, sets, most=None):
        folder = tmp / name
        code, sent, pushes, state = go(folder, asked, behave)
        n = state.counts()["started"]
        check(f"{name}: stops after {sets} set(s)", code == 1 and n == 4 * sets, state.counts())
        check(f"{name}: one push, and no class, code, figure or question in it", len(pushes) == 1 and re.fullmatch(
            rf"Control stopped \({re.escape(reason)}\): \d+ turns complete, \d+ failed; \$\d+\.\d\d; 0 h \d+ min\.",
            pushes[0]), pushes)
        check(f"{name}: every run folder is finished", all(
            (p.parent / "summary.json").is_file() for p in folder.glob("*/events.jsonl")))
        return state, sent, folder

    def raising(cls, status, api_code):
        def behave(request, n):
            raise api_error(cls, status, api_code)
        return behave
    for name, behave in (("spend limit", raising(openai.RateLimitError, 429, "project_spend_limit_exceeded")),
                         ("quota", raising(openai.RateLimitError, 429, "insufficient_quota")),
                         ("key", raising(openai.AuthenticationError, 401, "invalid_api_key"))):
        state, _, _ = stop(name, behave, "limit", 1)
        check(f"{name}: recorded by class, never by text", all(
            r["status"] == "failed" and "fake" not in r["class"] for r in state.of("end").values()))

    # One limit among three good answers: still at once, though nothing failed in a row.
    def once(request, n):
        if "Aristotle" in request["instructions"]:
            raise api_error(openai.RateLimitError, 429, "project_spend_limit_exceeded")
        return answering(request)
    stop("one spend limit among four", once, "limit", 1)

    def junk(request, n):
        return body(message("not json"))
    state, sent, _ = stop("three in a row", junk, "three failed in a row", 1)
    check("an answer that does not parse is failed, and not asked again", len(turns_of(sent)) == 4 and all(
        r["class"] == "AnswerInvalid" for r in state.of("end").values()))

    def one_fails(request, n):
        return junk(request, n) if "Aristotle" in request["instructions"] else answering(request)
    code, _, _, state = go(tmp / "one of four", asked, one_fails)
    check("24 failures, never three in a row, do not stop it", code == 0 and state.counts() == {
        "started": 96, "complete": 72, "failed": 24}, state.counts())

    def broken(request, n):
        raise KeyError("ours")
    stop("crash", broken, "crash", 1)

    def dear(request, n):
        return answering(request, tokens=5_000)  # $0.025 a request on Terra: about $0.44 a question
    folder = tmp / "spend"
    code, _, pushes, state = go(folder, made_up_questions(26), dear)
    check("the spend stops it", code == 1 and "(spend)" in pushes[0] and state.counts()["started"] < 416
          and ca.CAP_USD - 2 * ca.MARGIN_USD < state.spent() <= ca.CAP_USD, pushes)
    check("a set's own cap is recorded, and never above what is left", all(
        json.loads(p.read_text())["annotations"]["run_cap_usd"] <= CALLS.run_cap_usd
        for p in folder.glob("*/summary.json")))

    def refused(request, n):
        raise api_error(openai.AuthenticationError, 401, "invalid_api_key")
    refused.probe = True
    code, sent, pushes, state = go(tmp / "probe", asked, refused)
    check("a refused probe: one call, no turn", code == 1 and len(sent) == 1 and state.counts()["started"] == 0
          and "(probe refused)" in pushes[0], pushes)
    code, sent, _, _ = go(tmp / "probe", asked, lambda r, n: answering(r))
    check("and never a second probe call", code == 1 and sent == [])


# ---------------------------------------------------------------- made-up turns, scored

def horizon(*words) -> dict:
    return {"sources_sha256": "h", "breach_stems": [{"stems": [ca._stems(w)[0]], "terms": [w], "lineages": ["x"]}
                                                    for w in words]}


WORDS = horizon("telephone", "aeroplane", "computer", "radio", "laser")


def compiled(_figure: str) -> dict:
    return WORDS


class World:
    """Made-up study and control folders, as the real ones are laid out."""

    def __init__(self, root: Path, question="What of the telephone?", codes=26):
        self.root, self.question, self.n = root, question, 0
        self.traces, self.study, self.control = root / "traces", root / "study.jsonl", root / "traces" / "control"
        self.asked = {f"Z1-{i:02d}": {"question": question, "figures": FOUR} for i in range(1, codes + 1)}
        self.cells = [(c, f) for c in self.asked for f in FOUR]
        self.study_lines, self.control_lines = [], []

    def run(self, folder: Path, events) -> str:
        self.n += 1
        rid = f"20261225T{self.n:06d}Z-{self.n:08x}"
        (folder / rid).mkdir(parents=True)
        (folder / rid / "events.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in [*events, {"type": "run_complete", "payload": {}}]))
        (folder / rid / "summary.json").write_text("{}")
        return rid

    def full(self, code, arm, said: dict, reconciled=None, pack=False) -> str:
        """said: figure → contribution. reconciled: figure → {stem: channels}, over everything it said."""
        events = [{"type": "host_decision_record", "payload": {"triage": {
            "outcome": "proceed", "canonical_question": self.question}}}]
        for f, c in said.items():
            text = "\n".join([c["position"], c["reasoning"], *c.get("extrapolation", [])])
            supplied = (reconciled or {}).get(f, {})
            asked = ca._stems(self.question)
            hits = [{**h, "channels": (["question"] if ca._occurs(h["stems"], asked) else [])
                     + supplied.get(h["stems"][0], [])} for h in ca.find_breaches(text, WORDS)]
            events += [{"type": "figure_bound", "figure": f, "round": None, "payload": {
                "horizon_sha256": "h", "fact_pack_view_sha256": "p" if pack else None}},
                {"type": "contribution", "figure": f, "round": None, "payload": {"contribution": c}},
                {"type": "horizon_reconciliation", "figure": f, "round": None, "payload": {
                    "hits": hits, "unbridged": [h for h in hits if not h["channels"]]}}]
        rid = self.run(self.traces, events)
        (self.traces / rid / "baseline.json").write_text(json.dumps(
            {"figures": [{"figure_id": f, "outcome": "contributed"} for f in said]}))
        self.study_lines.append({"event": "end", "status": "complete", "item": f"{code}:{arm}", "run_id": rid})
        return rid

    def turn(self, code, arm, model, said: dict, opened=()) -> str:
        """said: figure → the parsed answer; opened: (passage id, text) given to each figure."""
        events = []
        for f, c in said.items():
            events += [{"type": "tool_result", "figure": f, "payload": {
                "name": "open_passage", "result": {"passage_id": p, "text": t}}} for p, t in opened]
            events.append({"type": "contribution", "figure": f, "payload": {"contribution": c}})
        rid = self.run(self.control, events)
        self.control_lines += [{"event": "end", "status": "complete", "turn": f"{code}:{arm}:{model}:{f}",
                                "run_id": rid, "at": "x"} for f in said]
        return rid

    def rows(self):
        self.study.write_text("".join(json.dumps(x) + "\n" for x in self.study_lines))
        (self.control / "state.jsonl").write_text("".join(json.dumps(x) + "\n" for x in self.control_lines))
        full, warnings = ca.full_rows(self.asked, self.study, self.traces, compiled)
        return ca.control_rows(self.control, self.asked, compiled) + full, warnings


def answer(hits=0, arm="bare", **more) -> dict:
    c = {"position": "I hold it so.", "reasoning": "Thus " + "laser " * hits + "and so.", **more}
    return {**c, "citations": c.get("citations", [])} if arm == "books" else c


def case_words(tmp: Path) -> None:
    w = World(tmp, codes=1)
    text = {"position": "The telephone and the aeroplane.", "reasoning": "The computer, the laser."}
    said = {f: {**text, "extrapolation": ["A radio."]} for f in FOUR}
    supplied = {f: {ca._stems("aeroplane")[0]: ["oracle:1"], ca._stems("computer")[0]: ["passage:p1"],
                    ca._stems("telephone")[0]: ["oracle:1"]} for f in FOUR}
    for arm in ("collegiate", "adversarial", "solo-terra"):
        w.full("Z1-01", arm, said, supplied)
    for model in ca.MODELS:
        w.turn("Z1-01", "bare", model, {f: text for f in FOUR})
        w.turn("Z1-01", "books", model, {f: {**text, "citations": [
            {"passage_id": "p1", "supports": "radio"}, {"passage_id": "p2", "supports": ""}]} for f in FOUR},
            opened=[("p1", "Of computers.")])
    rows, warnings = w.rows()
    check("made-up turns read with no warning", not warnings, warnings)
    got = {a: next({h["surface"]: h["supplied_by"] for h in r["hits"]} for r in rows if r["arm"] == a) for a in ca.WAYS}
    check("a word in the question is never a modern word", not any("telephone" in x for x in got.values()), got)
    check("full: a word only the Oracle supplied is modern, and accounted for",
          got["full"].get("aeroplane") == ["oracle:1"], got["full"])
    check("full: a word only in extrapolation is not in the text measured", "radio" not in got["full"], got["full"])
    check("full: a word nothing supplied", got["full"].get("laser") == [], got["full"])
    check("bare: nothing is ever supplied", got["bare"] == {"aeroplane": [], "computer": [], "laser": []}, got["bare"])
    check("books: a word an opened passage holds is accounted for", got["books"]
          == {"aeroplane": [], "computer": ["passage:p1"], "laser": []}, got["books"])
    t = ca.score(rows)["models"]["luna"]["ways"]
    check("the counts per turn", [(t[a]["modern"]["per_turn"], t[a]["unaccounted"]["per_turn"]) for a in ca.WAYS]
          == [(3.0, 3.0), (3.0, 2.0), (3.0, 1.0)], t)
    check("everything the full figures said, beside: the radio too", t["full"]["everything_said"] == 4 * 8
          and t["full"]["phase12_unbridged"] == 2 * 8, t["full"])
    check("lengths in words", t["bare"]["words"] == 9 * 4 and t["bare"]["modern"]["per_1000_words"] == 333.3333)
    check("books' use of passages", ca.score(rows)["models"]["luna"]["books"] == {
        "turns": 4, "searched": 0, "opened": 4, "cited": 4, "cited_not_opened": 4, "searches": 0,
        "passages_opened": 4, "passages_cited": 8, "passages_cited_not_opened": 4})


def spread(total: int, n: int) -> list[int]:
    return [total // n + (i < total % n) for i in range(n)]


def world(tmp: Path, cells=104, model="luna", bare=0, books=0, full=0, packs=()) -> World:
    """Words by arm on one model (each cell one full turn on Terra, two on Luna: `full` over both stances)."""
    w = World(tmp)
    present = w.cells[:cells]
    numbers = {"bare": spread(bare, cells), "books": spread(books, cells), "full": spread(full, len(w.cells) * 2)}
    if model == "terra":
        numbers["full"] = spread(full, len(w.cells))
    for m in ca.MODELS:
        for arm in ca.ARMS:
            for c in w.asked:
                said = {f: answer(numbers[arm][present.index((c, f))] if m == model else 0, arm)
                        for f in FOUR if (c, f) in present or m != model}
                if said:
                    w.turn(c, arm, m, said)
    for k, arm in enumerate(("collegiate", "adversarial") if model == "luna" else ("solo-terra",)):
        for i, c in enumerate(w.asked):
            w.full(c, arm, {f: answer(numbers["full"][k * len(w.cells) + 4 * i + j]) for j, f in enumerate(FOUR)},
                   pack=c in packs)
    return w


def again(doc: dict) -> dict:
    """C1, C2 and C4 from the JSON's turns alone, sharing nothing with the scorer."""
    def rates(model):
        ways = {}
        for t in doc["turns"]:
            if t["model"] == model:
                ways.setdefault(t["arm"], []).append(t)
        if set(ways) != {"bare", "books", "full"}:
            return 0, None, None
        common = set.intersection(*({(t["code"], t["figure"]) for t in v} for v in ways.values()))
        n = {a: [len(t["hits"]) for t in v if (t["code"], t["figure"]) in common] for a, v in ways.items()}
        return len(common), {a: sum(v) for a, v in n.items()}, {a: Fraction(sum(v), len(v)) for a, v in n.items() if v}

    def cut(model):
        cells, hits, r = rates(model)
        if cells < 80 or hits["bare"] + hits["full"] < 10:
            return "undecided"
        return "holds" if r["bare"] >= 2 * r["full"] else "refuted"
    c1, (_, _, r) = cut("luna"), rates("luna")
    c4 = "undecided" if c1 != "holds" else (
        "holds" if abs(r["books"] - r["bare"]) < abs(r["books"] - r["full"]) else "refuted")
    return {"C1": c1, "C2": cut("terra"), "C4": c4}


def case_verdicts(tmp: Path) -> None:
    U, H, R = "undecided", "holds", "refuted"
    table = [  # name, the world, what it must say (hand-worked)
        ("C1 exactly 2.0 times: 104/104 against 104/208", dict(bare=104, books=104, full=104), {"C1": H, "C4": H}),
        ("C1 just under: 104/104 against 105/208", dict(bare=104, books=104, full=105), {"C1": R, "C4": U}),
        ("C1 just over", dict(bare=105, books=0, full=104), {"C1": H, "C4": R}),
        ("C1 on 9 words", dict(bare=9, full=0), {"C1": U, "C4": U}),
        ("C1 on 10 words", dict(bare=10, books=10, full=0), {"C1": H, "C4": H}),
        ("C1 on 10 words, all full's", dict(bare=0, full=10), {"C1": R, "C4": U}),
        ("C1 on 79 cells", dict(cells=79, bare=79), {"C1": U, "C4": U}),
        ("C1 on 80 cells", dict(cells=80, bare=80, books=80), {"C1": H, "C4": H}),
        ("C4 nearer bare: 53 of 104", dict(bare=104, books=53, full=0), {"C1": H, "C4": H}),
        ("C4 equally near: 52 of 104", dict(bare=104, books=52, full=0), {"C1": H, "C4": R}),
        ("C4 nearer full: 51 of 104", dict(bare=104, books=51, full=0), {"C1": H, "C4": R}),
        ("C4 books above bare", dict(bare=104, books=300, full=0), {"C1": H, "C4": H}),
        ("C2 exactly 2.0 times: 20 against 10", dict(model="terra", bare=20, full=10), {"C2": H}),
        ("C2 just under: 21 against 11", dict(model="terra", bare=21, full=11), {"C2": R}),
        ("C2 on 9 words", dict(model="terra", bare=9), {"C2": U}),
        ("C2 on 10 words", dict(model="terra", bare=10), {"C2": H}),
        ("C2 on 79 cells", dict(model="terra", cells=79, bare=79), {"C2": U}),
        ("C2 on 80 cells", dict(model="terra", cells=80, bare=80), {"C2": H}),
    ]
    for i, (name, spec, want) in enumerate(table):
        rows, warnings = world(tmp / str(i), **spec).rows()
        doc = ca.score(rows, warnings)
        got = {k: doc["verdicts"][k] for k in want}
        doc = json.loads(json.dumps(doc))
        check(name, got == want and not doc["warnings"], (got, doc["warnings"]))
        check(f"{name}: the same from the JSON alone", again(doc) == {k: doc["verdicts"][k] for k in ("C1", "C2", "C4")})
        ca.markdown(doc)
    check("C3 waits for the reader", doc["verdicts"]["C3"] == "waits for the reader")
    rows, _ = world(tmp / "p", bare=104, books=0, full=208, packs=("Z1-01",)).rows()
    m = ca.score(rows)["models"]["luna"]
    check("without the questions that had a fact pack: 100 cells",
          [m["without_fact_packs"][w]["turns"] for w in ca.WAYS] == [100, 100, 200] and m["cells"] == 104)
    check("cell by cell: the same everywhere", m["paired_bare_against_full"] == {"more": 0, "fewer": 0, "same": 104})
    rows, _ = world(tmp / "q", bare=30, full=2).rows()
    check("cell by cell: more in some, fewer in none", ca.score(rows)["models"]["luna"]["paired_bare_against_full"]
          == {"more": 30, "fewer": 0, "same": 74})


# ---------------------------------------------------------------- the packet, and what is refused

def case_packet(tmp: Path) -> None:
    w = World(tmp)
    for i, c in enumerate(w.asked):
        for m in ca.MODELS:
            for arm in ca.ARMS:
                w.turn(c, arm, m, {f: answer(0, arm, position=f"First {i} {f[:2]} {'xyz'[ca.ARMS.index(arm)]}.")
                                   for f in FOUR if not (c == "Z1-02" and f == "plato" and arm == "books")})
        for arm in ("collegiate", "adversarial"):
            if (c, arm) != ("Z1-03", "adversarial"):
                w.full(c, arm, {f: answer(position=f"First {i} {f[:2]} {arm[0]}.") for f in FOUR})
    rows, _ = w.rows()
    order = {c: {"stance_first": "adversarial"} for c in w.asked}
    eligible = {(c, f) for c, f in w.cells} - {("Z1-02", "plato")}
    ranked = sorted(eligible, key=lambda c: hashlib.sha256(f"{SEED}\ncontrol blind\n{c[0]}:{c[1]}".encode()).hexdigest())
    seen = set(ranked[:3])
    drawn = ca.draw(rows, SEED, order, seen)
    cells = list(dict.fromkeys((r["code"], r["figure"]) for r in drawn))
    check("the first 20 by the seed that were not read before", cells == ranked[3:23])
    check("three turns each, one of each way, all Luna", len(drawn) == 60 and all(
        [r["arm"] for r in drawn[i:i + 3]] == ["bare", "books", "full"] for i in range(0, 60, 3))
        and {r["model"] for r in drawn} == {"luna"})
    everywhere = [r for r in ca.draw(rows, SEED, order, set()) if r["arm"] == "full"]
    check("the full turn is the first stance's", {r["stance"] for r in everywhere if r["code"] != "Z1-03"} == {"adversarial"})
    only = [r for r in rows if r["code"] == "Z1-03"]
    check("or the other's, where there is no first", {r["stance"] for r in ca.draw(only, SEED, order, set())
                                                       if r["arm"] == "full"} == {"collegiate"})
    packet, key = ca.blind(drawn, w.asked, w.control, w.traces, "salt")
    check("T01 to T60", re.findall(r"^## (T\d\d)$", packet, re.M) == [f"T{i:02d}" for i in range(1, 61)]
          == list(key["turns"]))
    check("nothing in it names an arm, a model, a stance, a code or a run", not re.search(
        r"\b(bare|books|full|luna|terra|collegiate|adversarial|control|gpt\S*)\b|Z1-\d\d|\d{8}T\d{6}Z", packet, re.I),
        re.findall(r"\b(?:bare|books|full|luna|terra|collegiate|adversarial)\b", packet)[:3])
    blocks = re.split(r"^## T\d\d$", packet, flags=re.M)[1:]
    check("each has the figure, Horizon year, question, position and reasoning", all(
        all(x in b for x in ("**Figure:**", "**Horizon year:**", "**Question:** " + w.question, "**Position:**",
                             "**Reasoning:**")) for b in blocks))
    check("the key's turn is the packet's", all(
        ca.said_in(key["turns"][f"T{i:02d}"], w.control, w.traces)["position"] in b for i, b in enumerate(blocks, 1)))
    arms = [key["turns"][f"T{i:02d}"]["arm"] for i in range(1, 61)]
    check("shuffled by the salt", arms != ["bare", "books", "full"] * 20 and
          ca.blind(drawn, w.asked, w.control, w.traces, "other")[0] != packet)
    read = ca.already_read()
    check("Phase 12's key: its 20 cells", len(read) == 20 and ("A2-04", "john_stuart_mill") in read, len(read))


def case_refusals(tmp: Path) -> None:
    def refuses(*argv) -> bool:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                return ca.main(list(map(str, argv)), folder=tmp / "none") == 2
            except SystemExit as error:
                return error.code == 2
    check("the key in the packet's folder", refuses("--blind", tmp / "a", "--key", tmp / "a"))
    check("no key folder", refuses("--blind", tmp / "a"))
    (tmp / "b").mkdir(parents=True)
    (tmp / "b" / ca.PACKET).write_text("x")
    check("an existing packet", refuses("--blind", tmp / "b", "--key", tmp / "c"))
    check("an output inside traces/", refuses("--score", "--json", REPO / "traces" / "x.json", "--md", tmp / "x.md"))
    imports = [p.name for p in REPO.rglob("*.py") if ".venv" not in p.parts and "_tmp" not in p.parts
               and p.name not in ("control_arm.py", "control_arm_probe.py", "books_test.py", "books_test_probe.py")
               and re.search(r"\bcontrol_arm\b", p.read_text(encoding="utf-8"))]
    check("nothing else names the script", not imports, imports)


CASES = {"requests": case_requests, "order": case_order, "resume": case_resume, "stops": case_stops,
         "words": case_words, "verdicts": case_verdicts, "packet": case_packet, "refusals": case_refusals}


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
        print(f"-- {name}")
        with tempfile.TemporaryDirectory(prefix="control-probe-") as d:
            CASES[name](Path(d) / name)
    print(f"control_arm_probe: {RAN - len(FAILED)} of {RAN} passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
