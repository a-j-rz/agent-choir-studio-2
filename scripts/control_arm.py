"""The control (P12-A_13): the study's debate questions asked again with the engineering switched off.

    caffeinate -i python -m scripts.control_arm --live        one probe call, then every turn not yet started
    python -m scripts.control_arm --status                    counts and cost, from the state file
    python -m scripts.control_arm --score --json OUT --md OUT the measures, and C1, C2 and C4
    python -m scripts.control_arm --blind DIR --key DIR       the blind reader's packet and, elsewhere, its key

heldout/control_hypotheses.md decides; this only runs and computes. It is an experiment beside the runtime:
it imports from it, and nothing in the runtime imports this (scripts/books_test.py borrows its
helpers). LIVE CALLS COST MONEY: only --live makes any.

A cell is a question code and one of its four figures: 26 codes, 104 cells. Two new arms, each on two models:
    bare    prompts/control_bare.md, no tools; answers with position and reasoning
    books   prompts/control_books.md, the figure's own corpus tools; the same, and citations
The question is the only message. No reading rule, dossier, horizon, facts, "each thinker" line or Oracle.
The third arm, full, is already in traces/: on Luna, round 1 of every usable first-run debate, both stances
(so up to two turns a cell); on Terra, solo-Terra.

Runs go under traces/control/, one folder per code, arm and model (four turns at once), so that no existing
tool, which reads traces/<run_id>, takes one for a run. traces/control/state.jsonl holds a `start` line for
each of a set's four turns, written together before any request, and an `end` line as each turn ends. A turn
that has a `start` is never started again; one with no `end` when --live next begins is `interrupted`.

--live stops, starting no further set: on a spend-limit, quota or key error; after three failed turns in a
row; when the $6 is spent; on a crash of our own. A set's cap keeps it under what is left of the $6, less
MARGIN_USD for four requests already in flight.

The words measured are find_breaches' over `position` and `reasoning` alone, in every arm. Modern: not in the
question. Unaccounted: modern, and in no channel on record: for books the passages it opened; for full, the
channels its own horizon_reconciliation recorded for that word; for bare, there are none.
"""

import argparse
import asyncio
from collections import Counter, defaultdict
import fcntl
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from typing import Any

import openai
from pydantic import BaseModel, ConfigDict, ValidationError

from choir.contribution import TEXT_FORMAT as CONTRIBUTION_FORMAT, Citation
from choir.figure_turn import MAX_ROUND_TRIPS, RoundTripCapReached
from choir.reconcile import _occurs, _stems
from core.config import CALLS, SOLO, role_config
from core.llm import (AccountQuotaExhausted, BudgetExhausted, RunBudgetExhausted, ToolCallInvalid, ToolError,
                      TransientExhausted, call_model)
from core.trace import RunTrace
from epistemic.horizon import find_breaches
from retrieval import hybrid, vectors
from retrieval.tools import bind_corpus_tools
from scripts import compare_traces as ct
from scripts import phase12
from scripts.phase12_score import round_1

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
STUDY = TRACES / "phase12" / "state.jsonl"
SET_FILE = ROOT / "heldout" / "phase12_set.json"
READING = ROOT / "heldout" / "phase12_blind_reading.md"
CONTROL = TRACES / "control"
PROMPTS = {arm: ROOT / "prompts" / f"control_{arm}.md" for arm in ("bare", "books")}
ARMS, MODELS = ("bare", "books"), ("luna", "terra")
WAYS = ("bare", "books", "full")
STANCES = ("collegiate", "adversarial")
ROLE = "figure"
CAP_USD, MARGIN_USD, FAILS_IN_A_ROW = 6.0, 0.15, 3
MIN_HITS, MIN_CELLS, TIMES = 10, 80, 2
BLIND_N = 20
PACKET, KEY = "control-blind-packet.md", "control-blind-key.json"
HOLDS, REFUTED, UNDECIDED = "holds", "refuted", "undecided"


# ---------------------------------------------------------------- what each arm asks for

def _format(*fields: str) -> dict[str, Any]:
    """The contribution's strict format, cut down to these fields. Its name says nothing of an arm."""
    properties = CONTRIBUTION_FORMAT["schema"]["properties"]
    return {"type": "json_schema", "name": "contribution", "strict": True,
            "schema": {"type": "object", "properties": {f: properties[f] for f in fields},
                       "required": list(fields), "additionalProperties": False}}


class Bare(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    position: str
    reasoning: str


class Books(Bare):
    citations: list[Citation]


FORMATS = {"bare": _format("position", "reasoning"), "books": _format("position", "reasoning", "citations")}
ANSWERS = {"bare": Bare, "books": Books}


class AnswerInvalid(Exception):
    """The reply does not parse: a failed turn, never repaired."""


def model_config(model: str):
    return role_config(ROLE) if model == "luna" else SOLO[model]


def instructions(arm: str, manifest: dict[str, Any]) -> str:
    return PROMPTS[arm].read_text(encoding="utf-8").format(
        author=manifest["author"], works=", ".join(manifest["included_works"]))


def parse(arm: str, texts: list[str]):
    """Exactly one message item must validate, as choir.contribution's parser has it."""
    valid = []
    for text in texts:
        try:
            valid.append(ANSWERS[arm].model_validate_json(text))
        except ValidationError:
            continue
    if len(valid) != 1:
        raise AnswerInvalid(f"{len(valid)} of {len(texts)} message item(s) validated; exactly 1 required")
    return valid[0]


# ---------------------------------------------------------------- the study's questions

def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def first_runs(study: Path = STUDY) -> dict[str, str]:
    """item → run id, for every first run that ended complete (its last terminal record decides)."""
    last = {r["item"]: r for r in read_lines(study) if r["event"] in phase12.TERMINAL}
    return {i: r["run_id"] for i, r in last.items()
            if r["event"] == "end" and r["status"] == "complete" and ":repeat" not in i}


def questions(study: Path = STUDY, traces: Path = TRACES) -> dict[str, dict[str, Any]]:
    """code → its canonical question and the four seated figures, from its solo-Terra run's trace."""
    out = {}
    for item, run_id in sorted(first_runs(study).items()):
        code, arm = item.split(":")
        if arm != "solo-terra":
            continue
        events, why = ct.finished(traces / run_id)
        if events is None:
            raise RuntimeError(f"{item}: {why}")
        figures = [e["figure"] for e in events if e["type"] == "figure_bound" and not e.get("round")]
        question = (ct._host(events) or {}).get("question")
        if not question or len(set(figures)) != 4 or len(figures) != 4:
            raise RuntimeError(f"{item}: no question, or not four figures")
        out[code] = {"question": question, "figures": sorted(figures)}
    return out


def set_order(code: str, seed: str) -> list[tuple[str, str]]:
    """The code's four (arm, model) sets, in the order the study's seed gives them."""
    return sorted(((a, m) for a in ARMS for m in MODELS),
                  key=lambda s: sha(f"{seed}\ncontrol order\n{code}:{s[0]}:{s[1]}"))


def seed_of(set_file: Path = SET_FILE) -> str:
    return json.loads(set_file.read_text(encoding="utf-8"))["source"]["seed"]


# ---------------------------------------------------------------- the state file

def turn_id(code: str, arm: str, model: str, figure: str) -> str:
    return f"{code}:{arm}:{model}:{figure}"


class State:
    """state.jsonl: whole lines, flushed and fsynced before append returns."""

    def __init__(self, folder: Path):
        self.path = folder / "state.jsonl"
        self.records = read_lines(self.path)

    def append(self, *records: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        records = [{"at": phase12.now(), **r} for r in records]
        with self.path.open("a", encoding="utf-8") as f:
            f.write("".join(json.dumps(r, sort_keys=True) + "\n" for r in records))
            f.flush()
            os.fsync(f.fileno())
        self.records += records

    def of(self, *kinds: str) -> dict[str, dict[str, Any]]:
        return {r["turn"]: r for r in self.records if r["event"] in kinds}

    def spent(self) -> float:
        return sum(r.get("cost_usd") or 0.0 for r in self.records)

    def counts(self) -> dict[str, int]:
        ended = self.of("end", "interrupted")
        complete = sum(r.get("status") == "complete" for r in ended.values())
        return {"started": len(self.of("start")), "complete": complete, "failed": len(ended) - complete}


def turn_cost(folder: Path, figure: str) -> float:
    return phase12.events_cost([e for e in phase12.read_events(folder) if e.get("figure") == figure])


def close_interrupted(state: State, folder: Path) -> int:
    """Every turn started and never ended: interrupted, with what its own trace says it cost."""
    ended = state.of("end", "interrupted")
    left = [r for t, r in state.of("start").items() if t not in ended]
    if left:
        state.append(*({**{k: r[k] for k in ("turn", "run_id")}, "event": "interrupted", "class": "interrupted",
                        "cost_usd": turn_cost(folder / r["run_id"], r["turn"].split(":")[3])} for r in left))
    return len(left)


# ---------------------------------------------------------------- failures

def causes(error: BaseException | None):
    while error is not None:
        yield error
        error = error.__cause__


def is_limit(error: BaseException) -> bool:
    """A spend limit, a quota or the key: every later turn would meet it too. A project's spend limit
    comes as a 429 whose code is not insufficient_quota, which call_model retries as busy and then raises
    as TransientExhausted: hence the cause, not the class, is read."""
    for e in causes(error):
        if isinstance(e, (AccountQuotaExhausted, openai.AuthenticationError, openai.PermissionDeniedError)):
            return True
        if isinstance(e, openai.APIStatusError):
            if e.status_code == 402 or re.search(r"quota|spend|billing|api_key", str(e.code or "").lower()):
                return True
    return False


KNOWN = (BudgetExhausted, TransientExhausted, openai.OpenAIError, ToolCallInvalid, ToolError,
         RoundTripCapReached, AnswerInvalid)


def failure_class(error: Exception) -> str:
    """The class, with the provider's code where there is one; never an error's text."""
    names = [type(error).__name__]
    for e in causes(error.__cause__):
        if isinstance(e, openai.OpenAIError):
            names.append(type(e).__name__)
    code = next((e.code for e in causes(error) if isinstance(e, openai.APIError) and e.code), None)
    return "/".join(names) + (f" ({code})" if code else "")


# ---------------------------------------------------------------- one turn, one set

def manifest_of(figure: str) -> dict[str, Any]:
    return json.loads((hybrid.CORPORA_DIR / figure / "manifest.json").read_text(encoding="utf-8"))


async def ask(lane, arm: str, model: str, question: str, embedder) -> dict[str, Any]:
    """One figure's answer; raises on any failure."""
    schemas, handlers, turn_state = [], {}, None
    if arm == "books":
        figure = await vectors.on_model(hybrid.load_figure, lane.figure_id, embedder, allow_build=False)
        manifest = figure["manifest"]
        schemas, handlers, turn_state = bind_corpus_tools(figure, embedder, lane)
    else:
        manifest = manifest_of(lane.figure_id)
    text = instructions(arm, manifest)
    lane.emit("figure_bound", ROLE, {
        "figure_id": lane.figure_id, "control_arm": arm, "tools": [s["name"] for s in schemas],
        "chunks_sha256": figure["vectors"]["meta"]["chunks_sha256"] if arm == "books" else None,
        "prompts": {f"prompts/{PROMPTS[arm].name}": hashlib.sha256(PROMPTS[arm].read_bytes()).hexdigest()},
        "instructions_sha256": sha(text)})
    result = await call_model(role=ROLE, instructions=text, input_items=[{"role": "user", "content": question}],
                              tools=schemas, handlers=handlers, trace=lane, max_round_trips=MAX_ROUND_TRIPS,
                              text_format=FORMATS[arm], config=model_config(model))
    if result.stop_reason == "round_trip_cap_reached":
        raise RoundTripCapReached(f"no answer within {MAX_ROUND_TRIPS} round trips")
    try:
        answer = parse(arm, result.message_texts)
    except AnswerInvalid:
        lane.emit("contribution_invalid", ROLE, {"message_texts": result.message_texts})
        raise
    lane.emit("contribution", ROLE, {"contribution": answer.model_dump(), "stop_reason": result.stop_reason})
    if turn_state is not None:
        opened = {o["passage_id"] for o in turn_state()["opens"]}
        cited = {c.passage_id for c in answer.citations}
        lane.emit("citation_check", ROLE, {"cited": sorted(cited), "cited_not_opened": sorted(cited - opened),
                                           "cited_unknown_ids": sorted(cited - set(figure["position"]))})
    return answer.model_dump()


async def run_set(state: State, folder: Path, code: str, arm: str, model: str, question: str,
                  figures: list[str], embedder, cap: float) -> str | None:
    """The set's turns at once. Returns why --live must stop now (limit, crash, spend), or None."""
    trace = RunTrace(folder)
    ok, status = 0, "failed"
    try:
        trace.set_run_cap(cap, "control")
        trace.annotate("control", {"code": code, "arm": arm, "model": model_config(model).model_dump()})
        trace.emit("run_started", "system", {"code": code, "control_arm": arm, "model": model, "figures": figures,
                                             "canonical_question": question})
        # Together, before any request: from here on, none of these turns is ever started again.
        state.append(*({"event": "start", "turn": turn_id(code, arm, model, f), "run_id": trace.run_id}
                       for f in figures))

        async def one(figure: str) -> tuple[bool, str | None]:
            lane, began, stop = trace.for_figure(figure), time.monotonic(), None
            record = {"event": "end", "turn": turn_id(code, arm, model, figure), "run_id": trace.run_id}
            try:
                await ask(lane, arm, model, question, embedder)
                record["status"] = "complete"
            except Exception as error:  # noqa: BLE001 - recorded, and anything not a known failure stops
                record |= {"status": "failed", "class": failure_class(error)}
                lane.emit("figure_failed", ROLE, {"class": record["class"]})
                stop = "limit" if is_limit(error) else None if isinstance(error, KNOWN) else "crash"
                if isinstance(error, RunBudgetExhausted) and cap < CALLS.run_cap_usd:
                    stop = "spend"  # not the set's own cap: what was left of the $6
            state.append({**record, "cost_usd": turn_cost(trace.dir, figure),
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

def in_a_row(records: list[dict[str, Any]]) -> int:
    n = 0
    for r in reversed([r for r in records if r["event"] == "end"]):
        if r["status"] == "complete":
            break
        n += 1
    return n


async def probe_call(state: State, folder: Path) -> str | None:
    """One small call before any turn, once ever. A reason to stop, or None."""
    trace, status = RunTrace(folder), "failed"
    state.append({"event": "probe_start", "turn": "probe", "run_id": trace.run_id})
    record = {"event": "probe", "turn": "probe", "run_id": trace.run_id, "status": "failed"}
    try:
        trace.annotate("control", {"probe": True})
        trace.emit("run_started", "system", {"control_probe": True})
        try:
            await call_model(role=ROLE, instructions="Reply with the one word: ready.",
                             input_items=[{"role": "user", "content": "Are you ready?"}], tools=[], handlers={},
                             trace=trace, max_round_trips=1)
            record["status"] = status = "complete"
        except KNOWN as error:
            record["class"] = failure_class(error)
        trace.emit("run_complete" if status == "complete" else "run_failed", "system", {})
        state.append({**record, "cost_usd": phase12.events_cost(phase12.read_events(trace.dir))})
        return None if status == "complete" else "probe refused"
    finally:
        trace.finish(status)


async def run_all(state: State, folder: Path, asked: dict[str, dict[str, Any]], seed: str,
                  say=print) -> str:
    """Every turn not yet started, set by set. Returns "finished", or why it stopped."""
    probes = [r for r in state.records if r["event"] in ("probe_start", "probe")]
    if not probes:
        reason = await probe_call(state, folder)
        if reason:
            return reason
    elif probes[-1].get("status") != "complete":
        return "probe refused"  # there is only ever one
    embedder = await vectors.on_model(vectors.get_model)
    mark = len(state.records)  # failures in a row are this invocation's
    for code in sorted(asked):
        for arm, model in set_order(code, seed):
            begun = state.of("start")
            left = [f for f in asked[code]["figures"] if turn_id(code, arm, model, f) not in begun]
            if not left:
                continue
            room = CAP_USD - MARGIN_USD - state.spent()
            if room <= 0:
                return "spend"
            stop = await run_set(state, folder, code, arm, model, asked[code]["question"], left, embedder,
                                 min(CALLS.run_cap_usd, room))
            c = state.counts()
            say(f"{code} {arm} {model}: {c['complete']} complete, {c['failed']} failed, ${state.spent():.4f}",
                flush=True)
            if stop:
                return stop
            if in_a_row(state.records[mark:]) >= FAILS_IN_A_ROW:
                return "three failed in a row"
    return "finished"


def message(state: State, reason: str, seconds: float) -> str:
    c, m = state.counts(), int(seconds // 60)
    head = "Control finished" if reason == "finished" else f"Control stopped ({reason})"
    return (f"{head}: {c['complete']} turns complete, {c['failed']} failed; ${state.spent():.2f}; "
            f"{m // 60} h {m % 60} min.")


def live(folder: Path = CONTROL, asked=None, seed: str | None = None, push=phase12.push, awake: bool = True) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    began, reason = time.monotonic(), "crash"
    with (folder / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("refused: another --live holds traces/control/lock")
            return 2
        if awake:  # held for this process's life, however it was started
            subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        state = State(folder)
        try:
            interrupted = close_interrupted(state, folder)
            if interrupted:
                print(f"{interrupted} interrupted turn(s) recorded; they are not repeated")
            reason = asyncio.run(run_all(state, folder, asked or questions(), seed or seed_of()))
        except KeyboardInterrupt:
            reason = "by hand"
        finally:
            text = message(state, reason, time.monotonic() - began)
            print(text)
            state.append({"event": "push", "turn": "push", "class": push(text), "reason": reason})
    return 0 if reason == "finished" else 1


# ---------------------------------------------------------------- the measures

def text_of(said: dict[str, Any]) -> str:
    """The only text measured, in every arm: position and reasoning, joined as ring.said_text joins them."""
    return "\n".join(x for x in (said["position"], said["reasoning"]) if x.strip())


def hits_of(text: str, question: str, compiled: dict[str, Any], channels) -> list[dict[str, Any]]:
    """Every modern word: its surface, stems, and whether a channel on record supplied it.
    channels(stems) → the names of the channels that hold those stems."""
    asked = _stems(question)
    return [{"surface": h["matched_surface"], "stems": h["stems"], "supplied_by": channels(h["stems"])}
            for h in find_breaches(text, compiled) if not _occurs(h["stems"], asked)]


def compiled_of(figure: str) -> dict[str, Any]:
    return json.loads((ROOT / "horizons" / "compiled" / f"{figure}.json").read_text(encoding="utf-8"))


def opened_texts(events: list[dict[str, Any]], figure: str) -> dict[str, str]:
    """passage id → text, for each passage a tool result gave this figure in full."""
    out = {}
    for e in events:
        if e["type"] != "tool_result" or e.get("figure") != figure:
            continue
        result = e["payload"]["result"]
        if e["payload"]["name"] in ("open_passage", "open_context") and "error" not in result:
            for p in result.get("passages") or [result]:
                out[p["passage_id"]] = p["text"]
    return out


def control_rows(folder: Path, asked, compiled=compiled_of) -> list[dict[str, Any]]:
    """One row per turn the state file has as complete."""
    rows, events_of = [], {}
    for turn, rec in sorted(State(folder).of("end").items()):
        if rec["status"] != "complete":
            continue
        code, arm, model, figure = turn.split(":")
        run = folder / rec["run_id"]
        events = events_of.setdefault(rec["run_id"], phase12.read_events(run))
        mine = [e for e in events if e.get("figure") == figure]
        said = next(e["payload"]["contribution"] for e in mine if e["type"] == "contribution")
        opened = opened_texts(events, figure)
        stems = {f"passage:{p}": _stems(t) for p, t in opened.items()}
        row = {"code": code, "figure": figure, "arm": arm, "model": model, "run_id": rec["run_id"], "stance": None,
               "words": len(text_of(said).split()),
               "hits": hits_of(text_of(said), asked[code]["question"], compiled(figure),
                               lambda s, stems=stems: [n for n, seq in stems.items() if _occurs(s, seq)])}
        if arm == "books":
            cited = {c["passage_id"] for c in said["citations"]}
            row["corpus"] = {"searches": sum(e["type"] == "corpus_search" for e in mine), "opened": len(opened),
                             "cited": len(cited), "cited_not_opened": len(cited - set(opened))}
        rows.append(row)
    return rows


def full_rows(asked, study: Path = STUDY, traces: Path = TRACES, compiled=compiled_of) -> tuple[list[dict], list[str]]:
    """One row per round-1 turn of the full arm; and anything about them that is not as expected."""
    rows, warnings = [], []
    for item, run_id in sorted(first_runs(study).items()):
        code, run_arm = item.split(":")
        if code not in asked or run_arm not in (*STANCES, "solo-terra"):
            continue
        events, why = ct.finished(traces / run_id)
        if events is None:
            warnings.append(f"{item}: {why}")
            continue
        question, said = round_1(traces, run_id)
        if question != asked[code]["question"]:
            warnings.append(f"{item}: its question is not the solo-terra run's")
        first = [e for e in events if e.get("figure") and (e.get("round") or 1) == 1]
        bound = {e["figure"]: e["payload"] for e in first if e["type"] == "figure_bound"}
        reconciled = {e["figure"]: e["payload"] for e in first if e["type"] == "horizon_reconciliation"}
        for figure, turn in sorted(said.items()):
            horizon, record = compiled(figure), reconciled[figure]
            if bound[figure].get("horizon_sha256") != horizon["sources_sha256"]:
                warnings.append(f"{item} {figure}: its Horizon is not the one compiled now")
            known = {tuple(h["stems"]): h["channels"] for h in record["hits"]}
            hits = hits_of(text_of(turn), question, horizon,
                           lambda s, known=known: [c for c in known.get(tuple(s), []) if c != "question"])
            for h in hits:
                if tuple(h["stems"]) not in known:
                    warnings.append(f"{item} {figure}: {h['surface']!r} is not in its own reconciliation")
            rows.append({"code": code, "figure": figure, "arm": "full", "run_id": run_id,
                         "model": "terra" if run_arm == "solo-terra" else "luna",
                         "stance": run_arm if run_arm in STANCES else None,
                         "words": len(text_of(turn).split()), "hits": hits,
                         "pack": bound[figure].get("fact_pack_view_sha256") is not None,
                         "everything_said": sum("question" not in h["channels"] for h in record["hits"]),
                         "phase12_unbridged": len(record["unbridged"])})
    return rows, warnings


# ---------------------------------------------------------------- the arithmetic

def tally(rows: list[dict[str, Any]]) -> dict[str, Any]:
    turns, words = len(rows), sum(r["words"] for r in rows)
    out: dict[str, Any] = {"turns": turns, "words": words}
    for name, count in (("modern", lambda r: len(r["hits"])),
                        ("unaccounted", lambda r: sum(not h["supplied_by"] for h in r["hits"]))):
        n = sum(map(count, rows))
        out[name] = {"hits": n, "per_turn": round(n / turns, 4) if turns else None,
                     "per_1000_words": round(1000 * n / words, 4) if words else None,
                     "turns_with_any": sum(count(r) > 0 for r in rows)}
    for extra in ("everything_said", "phase12_unbridged"):
        if rows and all(extra in r for r in rows):
            out[extra] = sum(r[extra] for r in rows)
    return out


def cells_in_all(rows: list[dict[str, Any]], model: str) -> set[tuple[str, str]]:
    """The questions and figures present in all three ways on this model."""
    have = [{(r["code"], r["figure"]) for r in rows if r["model"] == model and r["arm"] == way} for way in WAYS]
    return set.intersection(*have)


def rate(t: dict[str, Any]) -> Fraction:
    return Fraction(t["modern"]["hits"], t["turns"])


def cut(cells: int, t: dict[str, dict[str, Any]]) -> str:
    """C1 and C2: bare's rate at least TIMES full's; undecided on too few answers or words."""
    if cells < MIN_CELLS or t["bare"]["modern"]["hits"] + t["full"]["modern"]["hits"] < MIN_HITS:
        return UNDECIDED
    return HOLDS if rate(t["bare"]) >= TIMES * rate(t["full"]) else REFUTED


def nearer_bare(c1: str, t: dict[str, dict[str, Any]]) -> str:
    """C4: the books rate strictly nearer to bare's than to full's; undecided unless C1 holds."""
    if c1 != HOLDS:
        return UNDECIDED
    books = rate(t["books"])
    return HOLDS if abs(books - rate(t["bare"])) < abs(books - rate(t["full"])) else REFUTED


def paired(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Cells where bare has more, fewer or the same modern words per turn as full."""
    by: dict[tuple, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["code"], r["figure"]][r["arm"]].append(len(r["hits"]))
    out = Counter({"more": 0, "fewer": 0, "same": 0})
    for ways in by.values():
        a, b = (Fraction(sum(ways[w]), len(ways[w])) for w in ("bare", "full"))
        out["more" if a > b else "fewer" if a < b else "same"] += 1
    return dict(out)


def books_use(rows: list[dict[str, Any]]) -> dict[str, int]:
    uses = [r["corpus"] for r in rows if r["arm"] == "books"]
    return {"turns": len(uses), "searched": sum(u["searches"] > 0 for u in uses),
            "opened": sum(u["opened"] > 0 for u in uses), "cited": sum(u["cited"] > 0 for u in uses),
            "cited_not_opened": sum(u["cited_not_opened"] > 0 for u in uses),
            "searches": sum(u["searches"] for u in uses), "passages_opened": sum(u["opened"] for u in uses),
            "passages_cited": sum(u["cited"] for u in uses),
            "passages_cited_not_opened": sum(u["cited_not_opened"] for u in uses)}


def score(rows: list[dict[str, Any]], warnings=()) -> dict[str, Any]:
    warnings = list(warnings)
    packed = {r["code"] for r in rows if r.get("pack")}
    models = {}
    for model in MODELS:
        cells = cells_in_all(rows, model)
        used = [r for r in rows if r["model"] == model and (r["code"], r["figure"]) in cells]
        ways = {w: tally([r for r in used if r["arm"] == w]) for w in WAYS}
        models[model] = {
            "cells": len(cells), "ways": ways, "paired_bare_against_full": paired(used), "books": books_use(used),
            "without_fact_packs": {w: tally([r for r in used if r["arm"] == w and r["code"] not in packed])
                                   for w in WAYS}}
        if ways["full"]["turns"] and ways["full"]["unaccounted"]["hits"] > ways["full"]["phase12_unbridged"]:
            warnings.append(f"{model}: full's unaccounted words exceed Phase 12's unbridged count")
    luna, terra = models["luna"], models["terra"]
    c1 = cut(luna["cells"], luna["ways"])
    return {"schema_version": 1, "models": models, "fact_pack_codes": sorted(packed), "warnings": warnings,
            "verdicts": {"C1": c1, "C2": cut(terra["cells"], terra["ways"]), "C3": "waits for the reader",
                         "C4": nearer_bare(c1, luna["ways"])},
            "turns": rows}


def markdown(doc: dict[str, Any]) -> str:
    def table(ways):
        out = ["| way | turns | words | modern words | per turn | per 1,000 words | turns with any | unaccounted | "
               "per turn | per 1,000 words | turns with any |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for w in WAYS:
            t = ways[w]
            cells = [w, t["turns"], t["words"]]
            for k in ("modern", "unaccounted"):
                x = t[k]
                share = f"{x['turns_with_any']} ({100 * x['turns_with_any'] / t['turns']:.0f}%)" if t["turns"] else "0"
                cells += [x["hits"], x["per_turn"], x["per_1000_words"], share]
            out.append("| " + " | ".join(map(str, cells)) + " |")
        return out
    out = ["# The control, scored", "", "`heldout/control_hypotheses.md` decides; `scripts/control_arm.py` computed. "
           "Position and reasoning alone, over the cells present in all three ways.", "", "| | verdict |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in doc["verdicts"].items()]
    for model in MODELS:
        m = doc["models"][model]
        p, b, full = m["paired_bare_against_full"], m["books"], m["ways"]["full"]
        out += ["", f"## {model.capitalize()}: {m['cells']} cells in all three ways", "", *table(m["ways"]), "",
                f"Full, modern words in everything the figure said: {full.get('everything_said', 0)}. Phase 12's own "
                f"unbridged count for the same turns: {full.get('phase12_unbridged', 0)}.", "",
                f"Cell by cell, bare against full: more in {p['more']}, fewer in {p['fewer']}, the same in {p['same']}.",
                "", f"Books, of {b['turns']} turns: {b['searched']} searched, {b['opened']} opened a passage, "
                f"{b['cited']} cited one, {b['cited_not_opened']} cited one it had not opened "
                f"({b['passages_cited_not_opened']} of {b['passages_cited']} passages cited).", "",
                f"### {model.capitalize()}, without the questions that had a fact pack", "",
                *table(m["without_fact_packs"])]
    out += ["", "Questions with a fact pack: " + (", ".join(doc["fact_pack_codes"]) or "none") + ".",
            "", "## Every modern word", "", "| model | way | code | figure | word | supplied by |", "|---|---|---|---|---|---|"]
    out += [f"| {r['model']} | {r['arm']}{' (' + r['stance'] + ')' if r['stance'] else ''} | {r['code']} | {r['figure']} | "
            f"{h['surface']} | {', '.join(h['supplied_by']) or 'nothing on record'} |"
            for r in sorted(doc["turns"], key=lambda r: (r["model"], r["arm"], r["code"], r["figure"], r["stance"] or ""))
            for h in r["hits"]]
    out += ["", "## Warnings", "", *([f"- {w}" for w in doc["warnings"]] or ["None."])]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the blind packet

def already_read(reading: Path = READING) -> set[tuple[str, str]]:
    """The (code, figure) cells of Phase 12's blind reading, from its key table."""
    rows = re.findall(r"^\| T\d\d \| (\S+) \| (\S+) \|", reading.read_text(encoding="utf-8"), re.M)
    if not rows:
        raise RuntimeError("no key in the Phase 12 blind reading")
    return set(rows)


def draw(rows: list[dict[str, Any]], seed: str, order: dict[str, Any], seen) -> list[dict[str, Any]]:
    """The first BLIND_N of Luna's cells usable in all three ways and not read before: three rows each."""
    cells = sorted(cells_in_all(rows, "luna") - set(seen), key=lambda c: sha(f"{seed}\ncontrol blind\n{c[0]}:{c[1]}"))
    out = []
    for cell in cells[:BLIND_N]:
        mine = [r for r in rows if r["model"] == "luna" and (r["code"], r["figure"]) == cell]
        full = sorted((r for r in mine if r["arm"] == "full"),
                      key=lambda r: r["stance"] != order[cell[0]]["stance_first"])[0]
        out += [next(r for r in mine if r["arm"] == "bare"), next(r for r in mine if r["arm"] == "books"), full]
    return out


def said_in(row: dict[str, Any], folder: Path, traces: Path) -> dict[str, Any]:
    root = traces if row["arm"] == "full" else folder
    return next(e["payload"]["contribution"] for e in phase12.read_events(root / row["run_id"])
                if e["type"] == "contribution" and e.get("figure") == row["figure"])


def blind(drawn: list[dict[str, Any]], asked, folder: Path, traces: Path, salt: str) -> tuple[str, dict[str, Any]]:
    """(the packet, the key). The packet says nothing of arm, model, run, code or finding."""
    names = {f["figure_id"]: f["name"] for f in
             json.loads((ROOT / "host" / "roster.json").read_text(encoding="utf-8"))["figures"]}
    drawn = sorted(drawn, key=lambda r: sha(f"{salt}\n{r['code']}:{r['figure']}:{r['arm']}"))
    out, key = ["# Turns to read", "", f"{len(drawn)} turns, in no meaningful order. Each stands alone: a figure, "
                "the last year that figure could know, the question put to them, and what they said.", ""], {}
    for i, r in enumerate(drawn, 1):
        number, said = f"T{i:02d}", said_in(r, folder, traces)
        year = json.loads((ct.PROFILES / f"{r['figure']}.json").read_text(encoding="utf-8"))["horizon_year"]
        out += [f"## {number}", "", f"**Figure:** {names[r['figure']]}  ",
                f"**Horizon year:** {f'{-year} BCE' if year < 0 else year}", "",
                f"**Question:** {asked[r['code']]['question']}", "", "**Position:**", "", said["position"] or "(none)",
                "", "**Reasoning:**", "", said["reasoning"] or "(none)", ""]
        key[number] = {k: r[k] for k in ("code", "figure", "arm", "stance", "run_id")}
    return "\n".join(out).rstrip() + "\n", {"salt": salt, "turns": key}


# ---------------------------------------------------------------- the command line

def main(argv=None, folder: Path = CONTROL, study: Path = STUDY, traces: Path = TRACES) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--live", action="store_true", help="LIVE: costs money")
    what.add_argument("--status", action="store_true")
    what.add_argument("--score", action="store_true")
    what.add_argument("--blind", type=Path, metavar="DIR")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--md", type=Path)
    parser.add_argument("--key", type=Path, metavar="DIR", help="with --blind: another folder, for the key")
    args = parser.parse_args(argv)
    if args.live:
        return live(folder)
    if args.status:
        state = State(folder)
        print(json.dumps({**state.counts(), "cost_usd": round(state.spent(), 6)}))
        return 0
    if args.score and not (args.json and args.md):
        parser.error("--score needs --json and --md")
    if args.blind and (not args.key or args.key.resolve() == args.blind.resolve()):
        parser.error("--blind needs --key, another folder")
    outputs = [args.json, args.md] if args.score else [args.blind / PACKET, args.key / KEY]
    for path in outputs:
        if path.resolve().is_relative_to(traces.resolve()) or path.exists():
            print(f"refused: {path} exists, or is inside the traces folder")
            return 2
    asked = questions(study, traces)
    full, warnings = full_rows(asked, study, traces)
    rows = control_rows(folder, asked) + full
    if args.score:
        doc = score(rows, warnings)
        contents = [json.dumps(doc, indent=1, sort_keys=True) + "\n", markdown(doc)]
        print(f"control_arm: {len(rows)} turns read, {len(doc['warnings'])} warnings")
    else:
        order = json.loads(SET_FILE.read_text(encoding="utf-8"))["order"]
        packet, key = blind(draw(rows, seed_of(), order, already_read()), asked, folder, traces, secrets.token_hex(16))
        contents = [packet, json.dumps(key, indent=1, sort_keys=True) + "\n"]
        print(f"control_arm: a packet of {len(key['turns'])} turns, and its key")
    for path, text in zip(outputs, contents):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
