"""Does the Researcher find newer evidence once it is told the date? On saved gaps, the old prompt against the new.

    python -m scripts.researcher_test --choose     # no model calls: the three inputs, by run id alone
    python -m scripts.researcher_test --live       # live: six Researcher runs, at most $0.60, once ever
    python -m scripts.researcher_test --offline    # no model calls: the choosing, the arms, the stop, the rule

The Researcher alone, on the gaps a real run gave it. Two arms, and nothing else differs between them:

    old    prompts/researcher.md as it was at f23351b; its message has no date line
    new    the prompt of P10-J, and the message of today's code, told the date the test runs

--choose: the three newest finished live runs that hold a pre-panel `research_input`, leaving out every run
from CUT on (the owner's chats that led to the change) and any run whose question, as asked or as restated,
repeats one already chosen. Where a correction made a run research twice, its last input. Fewer than three:
it says so, and --live does not start.

--live: three inputs, two arms, once each, in a fixed order (old first, then new first, then old first). Each
is an ordinary run in its own trace, under traces/researcher-test-<UTC time>/. No run is repeated, whatever
comes of it: an invalid or failed run is a result. No run is begun once $0.60 is spent, and each may spend
only what is left. It also stops when the account is out of quota or the API refuses a request as malformed.
It refuses to start where such a folder already exists.

The rule, fixed before any run (verdict). The new prompt is adopted if, against the old: no run of it is
invalid; it finds no fewer gaps in total; on no input is its newest dated claim more than a year older; and
on at least one input it is newer. Otherwise the old prompt goes back. Where a run was never made, or a date
leaves it open, the doubt counts against adoption:

    a date of a year or a month alone is the whole of it: newer means newer on any day it could be, and
    "more than a year older" is met when it could be
    an input where the new prompt has no dated claim and the old has one counts as older
    an input where the old has none shows nothing newer
"""

import argparse
import asyncio
import calendar
from contextlib import contextmanager, redirect_stdout
from datetime import date, datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Callable, NamedTuple

from core.config import CALLS
from core.llm import BudgetExhausted, LLMResult, add_spend
from core.runner import run_work
from core.trace import TRACES_DIR, RunTrace
from host.run import research_backends
from research import researcher
from research.factpack import ResearchInput
from research.fetch import StubFetch
from research.search import StubSearch
from scripts import offline_traces
from scripts.detail_test import events_of
from scripts.identity_scan import load_terms, terms_path
from scripts.run_report import finished_runs, liveness

ROOT = Path(__file__).resolve().parent.parent
CUT = "20261216T160407Z"  # every run from here on is left out
INPUTS = 3
ARMS = ("old", "new")
MAX_USD = 0.60
OLD_COMMIT = "f23351b"
PROMPT_SHA256 = {"old": "dfa23ffe8b2b4407a415c74bc6b986602073d6bf7b94ea068f5be81e94c065c6",
                 "new": "c95e6414d4280df9119547d1a1ac0b39659c4f03ff3b4be1651aeab8d3566eda"}


class Refused(ValueError):
    """Something the test needs is not what it must be. Always before the first call."""


# ---------------------------------------------------------------- --choose


class Chosen(NamedTuple):
    run_id: str
    research_input: ResearchInput  # never printed


def choose(root: Path = TRACES_DIR, live: Callable[[Path], str] = liveness) -> list[Chosen]:
    chosen: list[Chosen] = []
    seen: set[str] = set()
    for folder in finished_runs(root):  # newest first
        if len(chosen) == INPUTS:
            break
        if folder.name >= CUT or live(folder) != "live":
            continue
        events = events_of(folder)
        inputs = [e["payload"]["input"] for e in events
                  if e["type"] == "research_input" and "stage" not in e["payload"]]
        if not inputs:
            continue
        asked = {inputs[-1]["canonical_question"], *(e["payload"].get("original_question") for e in events
                                                     if e["type"] == "host_decision_record")}
        questions = {" ".join(q.split()).casefold() for q in asked if q}
        if not questions & seen:
            seen |= questions
            chosen.append(Chosen(folder.name, ResearchInput.model_validate(inputs[-1])))
    return chosen


def run_choose(root: Path = TRACES_DIR, live: Callable[[Path], str] = liveness) -> int:
    chosen = choose(root, live)
    for c in chosen:
        print(c.run_id)
    if len(chosen) < INPUTS:
        print(f"FEWER THAN {INPUTS}: {len(chosen)} found")
    return 0 if len(chosen) == INPUTS else 1


# ---------------------------------------------------------------- the arms


def prompts() -> dict[str, str]:
    """Each arm's prompt, held to its hash."""
    old = subprocess.run(["git", "show", f"{OLD_COMMIT}:prompts/researcher.md"], capture_output=True, cwd=ROOT)
    texts = {"old": old.stdout, "new": researcher.PROMPT.read_bytes()}
    for arm, data in texts.items():
        if hashlib.sha256(data).hexdigest() != PROMPT_SHA256[arm]:
            raise Refused(f"the {arm} prompt is not the one this test is about")
    return {arm: data.decode("utf-8") for arm, data in texts.items()}


def date_line(today: str) -> str:
    return f"Today's date: {today}\n\n"


@contextmanager
def told(arm: str, texts: dict[str, str]):
    """Inside, the Researcher is the arm's. `new` is the code as it stands; `old` is that with the date line
    taken off its message and the old prompt in place of the new."""
    real = researcher.compose

    def compose(research_input, today, prompt=None):
        _, items = real(research_input, today, prompt)
        message = items[0]["content"]
        if not message.startswith(date_line(today)):
            raise Refused("the message does not begin with the date line")
        return texts["old"], [{**items[0], "content": message.removeprefix(date_line(today))}, *items[1:]]
    if arm == "old":
        researcher.compose = compose
    try:
        yield
    finally:
        researcher.compose = real


# ---------------------------------------------------------------- the rule


def days(iso: str) -> tuple[date, date]:
    """The first and the last day a date of this precision can be."""
    parts = [int(p) for p in iso.split("-")]
    year, month = parts[0], parts[1] if len(parts) > 1 else None
    if len(parts) == 3:
        return date(*parts), date(*parts)
    if month:
        return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    return date(year, 1, 1), date(year, 12, 31)


def a_year_after(day: date) -> date:
    return day.replace(year=day.year + 1, day=28 if (day.month, day.day) == (2, 29) else day.day)


def newest(dates: list[str | None]) -> str | None:
    held = [d for d in dates if d]
    return max(held, key=lambda d: (days(d)[0], days(d)[1])) if held else None


def verdict(inputs: list[str], rows: list[dict[str, Any]]) -> tuple[bool, list[tuple[str, bool, str]]]:
    """(adopted, each condition as (what it asks, whether it is met, what was found))."""
    by = {(r["input"], r["arm"]): r for r in rows}
    missing = [f"{i} {a}" for i in inputs for a in ARMS if (i, a) not in by]
    invalid = [i for i in inputs if (i, "new") in by and not by[i, "new"]["valid"]]
    found = {a: sum(by[i, a]["gaps_found"] for i in inputs if (i, a) in by) for a in ARMS}
    older, newer = [], []
    for i in inputs:
        was, now = (by.get((i, a), {}).get("newest") for a in ARMS)
        if was and (not now or a_year_after(days(now)[0]) < days(was)[1]):
            older.append(i)
        if was and now and days(now)[0] > days(was)[1]:
            newer.append(i)
    said = lambda ids: ", ".join(ids) or "none"
    conditions = [
        ("every run was made", len(inputs) == INPUTS and not missing, f"missing: {said(missing)}"),
        ("no run of the new prompt is invalid", not invalid, f"invalid: {said(invalid)}"),
        ("the new prompt finds no fewer gaps in total", found["new"] >= found["old"],
         f"old {found['old']}, new {found['new']}"),
        ("on no input is its newest dated claim more than a year older", not older, f"older: {said(older)}"),
        ("on at least one input it is newer", bool(newer), f"newer: {said(newer)}")]
    return all(met for _, met, _ in conditions), conditions


# ---------------------------------------------------------------- one run, and all six


def read_back(events: list[dict[str, Any]]) -> dict[str, Any]:
    """What one run's trace says of it."""
    pack = next((e["payload"]["pack"] for e in events if e["type"] == "fact_pack"), None)
    claims = [{"gap": g["gap_id"], "id": c["id"], "date": c["date_iso"]}
              for g in (pack or {"gaps": []})["gaps"] for c in g["accepted"]]
    pages = [e["payload"]["status"] for e in events if e["type"] == "research_fetch"]
    return {"gaps_found": sum(g["status"] == "found" for g in (pack or {"gaps": []})["gaps"]),
            "claims": claims, "newest": newest([c["date"] for c in claims]),
            "opened": sum(s == "ok" for s in pages), "not_opened": sum(s != "ok" for s in pages),
            "searches": sum(e["type"] == "research_query" for e in events)}


async def one(chosen: Chosen, arm: str, texts: dict[str, str], backends, root: Path,
              left_usd: float) -> tuple[dict[str, Any], str | None]:
    """One Researcher run. Returns (its row, why to stop the test, if anything)."""
    trace = RunTrace(root)
    trace.set_run_cap(min(CALLS.run_cap_usd, left_usd), "cli")
    trace.annotate("arm", arm)
    row: dict[str, Any] = {"input": chosen.run_id, "arm": arm, "run_id": trace.run_id, "valid": False,
                           "failure": None}

    async def body(trace: RunTrace) -> dict[str, Any]:
        trace.emit("researcher_test", "system", {"arm": arm, "source_run_id": chosen.run_id,
                                                 "prompt_sha256": PROMPT_SHA256[arm],
                                                 "told_the_date": arm == "new"})
        search, fetch = backends()
        await researcher.research(chosen.research_input, trace, search, fetch, source_run_id=chosen.run_id)
        return {"arm": arm}
    stop = None
    try:
        with told(arm, texts):
            await run_work(trace, body, f"researcher test: {chosen.run_id}, {arm}")
        row["valid"] = True
    except Exception as error:  # noqa: BLE001 — a result: recorded, never repeated
        row["failure"] = ", ".join(getattr(error, "reasons", None) or []) or type(error).__name__
        if isinstance(error, BudgetExhausted) and error.source == "account_quota":
            stop = "the account's quota is spent"
    events = events_of(trace.dir)
    if any(e["type"] == "round_trip_failed" and e["payload"].get("status") == 400 for e in events):
        stop = "the API refused a request as malformed (400)"
    row.update(read_back(events), cost_usd=round(trace.spent_usd, 6))
    return row, stop


def table(inputs: list[str], rows: list[dict[str, Any]]) -> str:
    """Each input, its two runs side by side."""
    by = {(r["input"], r["arm"]): r for r in rows}

    def dates(r):
        return " · ".join(f"{c['id']} {c['date'] or 'none'}" for c in r["claims"]) or "–"
    lines = (("valid", lambda r: "yes" if r["valid"] else f"NO ({r['failure']})"),
             ("gaps found", lambda r: r["gaps_found"]), ("claims accepted", lambda r: len(r["claims"])),
             ("each claim's date", dates), ("newest date", lambda r: r["newest"] or "none"),
             ("pages opened, not opened", lambda r: f"{r['opened']}, {r['not_opened']}"),
             ("searches", lambda r: r["searches"]), ("cost", lambda r: f"${r['cost_usd']:.4f}"),
             ("trace", lambda r: r["run_id"]))
    out = []
    for i in inputs:
        out += [f"\n### {i}\n", "| | old | new |", "|---|---|---|"]
        out += [f"| {label} | " + " | ".join(str(show(by[i, a])) if (i, a) in by else "not run"
                                             for a in ARMS) + " |" for label, show in lines]
    adopted, conditions = verdict(inputs, rows)
    out += ["\n### The rule\n", "| condition | met | found |", "|---|---|---|"]
    out += [f"| {asks} | {'yes' if met else 'NO'} | {what} |" for asks, met, what in conditions]
    out.append("\n" + ("ADOPTED: the new prompt stays." if adopted else
                       "NOT ADOPTED: the old prompt goes back, without the date line and the recorded date."))
    return "\n".join(out) + "\n"


async def run_live(root: Path = TRACES_DIR, live: Callable[[Path], str] = liveness,
                   backends=research_backends, limit: float = MAX_USD) -> int:
    try:
        texts, chosen = prompts(), choose(root, live)
        if len(chosen) < INPUTS:
            raise Refused(f"{len(chosen)} inputs found, not {INPUTS}")
        if done := sorted(d.name for d in root.glob("researcher-test-*")):
            raise Refused(f"this test was run before and is never repeated: {done[0]}")
        if not load_terms(terms_path()):
            raise Refused("no identity terms file: a live Researcher does not start without one")
    except Refused as error:
        print(f"REFUSED  {error}\nnothing started (0 model calls)")
        return 1
    out = root / f"researcher-test-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out.mkdir()
    inputs, rows, stopped = [c.run_id for c in chosen], [], None
    for n, c in enumerate(chosen):
        for arm in ARMS if n % 2 == 0 else ARMS[::-1]:
            spent = sum(r["cost_usd"] for r in rows)
            if stopped is None and spent >= limit:
                stopped = f"${spent:.4f} is spent: the limit is ${limit:.2f}"
            if stopped:
                continue
            row, stopped = await one(c, arm, texts, backends, out, limit - spent)
            rows.append(row)  # kept as it goes: a crash loses nothing
            (out / "results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
            print(f"{c.run_id}  {arm}  {'valid' if row['valid'] else 'INVALID'} · {row['gaps_found']} gaps · "
                  f"${row['cost_usd']:.4f}", flush=True)
    whole = table(inputs, rows)
    (out / "table.md").write_text(whole, encoding="utf-8")
    print(whole)
    if stopped:
        print(f"STOPPED  {stopped}")
    print(f"{len(rows)} of {INPUTS * len(ARMS)} runs · ${sum(r['cost_usd'] for r in rows):.4f} · {out.name}")
    return 1 if stopped else 0


# ---------------------------------------------------------------- --offline

URL = "https://page.test/a"
EXTRACT = "The harbour ferry carried more passengers this year than in any year before it"


def planted(root: Path, n: int, question: str | None = None, asked: str | None = None, stage: str | None = None,
            none: bool = False, gaps: int = 1, finished: bool = True, after_cut: bool = False) -> str:
    """A run's folder, with no more than the rule reads. A later n is a newer run."""
    run_id = f"{'20261216T16040' if after_cut else '20260101T00000'}{n}Z-{n:04x}"
    folder = root / run_id
    folder.mkdir()
    question = question or f"zebra question {n}"
    payload = {"input": {"canonical_question": question,
                         "gaps": [{"gap_id": f"G{g + 1}", "text": f"gap {g + 1} of {n}"} for g in range(gaps)]}}
    events = [("run_started", {})] if none else [("research_input", payload | ({"stage": stage} if stage else {}))]
    events.append(("host_decision_record", {"original_question": asked or f"zebra, asked {n}"}))
    (folder / "events.jsonl").write_text("".join(json.dumps(
        {"type": t, "role": "host", "payload": p}) + "\n" for t, p in events), encoding="utf-8")
    if finished:
        (folder / "summary.json").write_text("{}", encoding="utf-8")
    return run_id


def row(i: str, arm: str, found=1, newest_=None, valid=True) -> dict[str, Any]:
    return {"input": i, "arm": arm, "valid": valid, "gaps_found": found, "newest": newest_}


def case_choosing(m) -> None:
    def picked(*plants, scripted=()):
        with tempfile.TemporaryDirectory() as tmp:
            ids = {planted(Path(tmp), n, **more): n for n, more in plants}
            out = io.StringIO()
            with redirect_stdout(out):
                code = run_choose(Path(tmp), lambda d: "scripted" if ids[d.name] in scripted else "live")
            names = [x for x in out.getvalue().splitlines() if x in ids]
            if "zebra" in out.getvalue():
                m.append("a question is printed")
            return [ids[x] for x in names], code, out.getvalue()
    for label, plants, more, want in (
            ("the three newest", [(n, {}) for n in (1, 2, 3, 4)], {}, [4, 3, 2]),
            ("none from the cut on", [(1, {}), (2, {}), (3, {}), (7, {"after_cut": True}), (9, {"after_cut": True})],
             {}, [3, 2, 1]),
            ("no scripted run", [(n, {}) for n in (1, 2, 3, 4)], {"scripted": (4,)}, [3, 2, 1]),
            ("no unfinished run", [(1, {}), (2, {}), (3, {}), (4, {"finished": False})], {}, [3, 2, 1]),
            ("none without a pre-panel input", [(1, {}), (2, {}), (3, {}), (4, {"stage": "intervention"}),
                                                (5, {"none": True})], {}, [3, 2, 1]),
            ("no question twice, restated", [(1, {}), (2, {}), (3, {"question": "The  Same"}),
                                             (4, {"question": "the same"})], {}, [4, 2, 1]),
            ("no question twice, as asked", [(1, {}), (2, {}), (3, {"asked": "s"}), (4, {"asked": "S "})], {},
             [4, 2, 1])):
        got, code, _ = picked(*plants, **more)
        if (got, code) != (want, 0):
            m.append(f"{label}: {got}, exit {code}")
    got, code, text = picked((1, {}), (2, {}))
    if (got, code) != ([2, 1], 1) or "FEWER THAN 3: 2 found" not in text:
        m.append(f"two runs: {got}, exit {code}: {text}")


def case_rule(m) -> None:
    a, b, c = ids = ["a", "b", "c"]

    def rows(**new):
        """Old: one gap each, newest 2025-03-01. New: the same, but b is newer; then `new`'s changes."""
        out = [row(i, "old", 1, "2025-03-01") for i in ids]
        return out + [{**row(i, "new", 1, "2026-01-05" if i == b else "2025-03-01"), **new.get(i, {})} for i in ids]
    good = rows()
    tries = {  # what is tried → (the rows, the conditions not met)
        "all met": (good, []),
        "more gaps on one, fewer on another": (rows(a={"gaps_found": 2}, c={"gaps_found": 0}), []),
        "an invalid run": (rows(a={"valid": False}), [1]),
        "an invalid run of the old prompt": ([{**r, "valid": r["arm"] == "new"} for r in good], []),
        "a gap fewer in all": (rows(c={"gaps_found": 0}), [2]),
        "a year older": (rows(c={"newest": "2024-03-01"}), []),
        "a year and a day older": (rows(c={"newest": "2024-02-29"}), [3]),
        "older by a year that is not sure": (rows(c={"newest": "2024"}), [3]),
        "no dated claim where there was one": (rows(c={"newest": None}), [3]),
        "newer nowhere": (rows(b={"newest": "2025-03-01"}), [4]),
        "newer by a month that is not sure": (rows(b={"newest": "2025-03"}), [4]),
        "the year after": (rows(b={"newest": "2026"}), []),
        "newer than nothing": ([{**r, "newest": None} if r["arm"] == "old" else r for r in good], [4]),
        "a run never made": (good[:-1], [0, 2, 3]),
        "everything wrong": (rows(a={"valid": False, "gaps_found": 0}, b={"newest": "2020"}), [1, 2, 3, 4])}
    for label, (given, want) in tries.items():
        adopted, conditions = verdict(ids, given)
        failed = [n for n, (_, met, _) in enumerate(conditions) if not met]
        if failed != want or adopted != (not want):
            m.append(f"{label}: adopted {adopted}, not met {failed}, expected {want}")
    if newest(["2025", None, "2024-12-31", "2025-06"]) != "2025-06" or newest([None]) is not None:
        m.append("the newest of several dates")


class Fake:
    """call_model's stand-in: every request kept; one search, one page, one claim with the arm's date."""

    def __init__(self, cost: float, fails: tuple[int, ...] = ()):
        self.cost, self.fails, self.sent = cost, fails, []

    async def __call__(self, *, role, instructions, input_items, tools, handlers, trace, **more):
        self.sent.append({"role": role, "instructions": instructions, "input": input_items, "tools": tools, **more})
        add_spend(trace, self.cost)
        await handlers["search"](gap_id="G1", query="ferry passengers")
        await handlers["fetch"](url=URL)
        await handlers["fetch"](url=f"{URL}/gone")
        claim = {"id": "F1", "claim": "The harbour ferry carried more passengers.", "url": URL, "extract": EXTRACT,
                 "source_type": 1, "tier_reason": "r", "corroborated_by": [], "contestation": None,
                 "date": "2026-02-03" if "## Time" in instructions else "2024"}
        text = "no output" if len(self.sent) in self.fails else json.dumps(
            {"gaps": [{"gap_id": "G1", "status": "found", "claims": [claim]}]})
        return LLMResult(text=text, stop_reason="answered", round_trips=1, input_tokens=0, cached_input_tokens=0,
                         cache_write_tokens=0, output_tokens=0, reasoning_tokens=0, cost_usd=self.cost,
                         message_texts=[text])


def stub_backends():
    page = f"<html><body><p>{EXTRACT}. {'It sailed on time each morning. ' * 12}</p></body></html>"
    return (StubSearch({"ferry passengers": {"results": [{"url": URL, "title": "A"},
                                                         {"url": f"{URL}/gone", "title": "B"}]}}),
            StubFetch({URL: ("text/html", page.encode())}))


async def faked(fake: Fake, plants: int = 3, limit: float = MAX_USD, again: bool = False):
    """run_live on planted runs and the stand-ins: (exit code, what it printed, its rows, its folder's runs)."""
    kept, terms = researcher.call_model, researcher.load_terms
    here = sys.modules[__name__]
    mine, here.load_terms = here.load_terms, lambda _path: ["placeholder-term"]
    researcher.call_model, researcher.load_terms = fake, lambda _path: ["placeholder-term"]
    out = io.StringIO()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n in range(1, plants + 1):
                planted(root, n)
            with redirect_stdout(out):
                code = await run_live(root, lambda _d: "live", stub_backends, limit)
                if again:
                    code = await run_live(root, lambda _d: "live", stub_backends, limit)
            made = list(root.glob("researcher-test-*"))
            rows = json.loads((made[0] / "results.json").read_text()) if made else []
            traces = [events_of(made[0] / r["run_id"]) for r in rows]
            return code, out.getvalue(), rows, traces
    finally:
        researcher.call_model, researcher.load_terms, here.load_terms = kept, terms, mine


async def case_arms(m) -> None:
    fake = Fake(0.01)
    code, text, rows, traces = await faked(fake)
    if code or len(rows) != 6 or len(fake.sent) != 6:
        m.append(f"exit {code}, {len(rows)} rows, {len(fake.sent)} runs: {text[-300:]}")
        return
    if [(r["input"][-1], r["arm"]) for r in rows] != [("3", "old"), ("3", "new"), ("2", "new"), ("2", "old"),
                                                      ("1", "old"), ("1", "new")]:
        m.append(f"the order {[(r['input'], r['arm']) for r in rows]}")
    texts, today = prompts(), datetime.now(timezone.utc).date().isoformat()
    sent = {(r["input"], r["arm"]): s for r, s in zip(rows, fake.sent)}
    for i in {r["input"] for r in rows}:
        old, new = sent[i, "old"], sent[i, "new"]
        if [k for k in new if old[k] != new[k]] != ["instructions", "input"]:
            m.append(f"{i}: the arms differ in {[k for k in new if old[k] != new[k]]}")
        if (old["instructions"], new["instructions"]) != (texts["old"], texts["new"]):
            m.append(f"{i}: the prompts are not the arms' own")
        was, now = old["input"][0]["content"], new["input"][0]["content"]
        if len(old["input"]) != 1 or now != f"Today's date: {today}\n\n{was}" or "Today's date" in was:
            m.append(f"{i}: the messages differ in more than the date line")
        if not was.startswith("The question (context only; do not research it):\nzebra question"):
            m.append(f"{i}: the old message is not what it was: {was[:80]!r}")
    cut = texts["new"].index("## Time"), texts["new"].index("## Which sources to prefer")
    if texts["new"][:cut[0]] + texts["new"][cut[1]:] != texts["old"]:
        m.append("the prompts differ in more than the section on time")
    for r, events in zip(rows, traces):
        said = next(e["payload"] for e in events if e["type"] == "researcher_test")
        if (said["arm"], said["told_the_date"], said["source_run_id"]) != (r["arm"], r["arm"] == "new", r["input"]):
            m.append(f"the trace says {said}")
        if (r["gaps_found"], len(r["claims"]), r["newest"], r["opened"], r["not_opened"], r["searches"],
                r["cost_usd"]) != (1, 1, "2026-02-03" if r["arm"] == "new" else "2024", 1, 1, 1, 0.01):
            m.append(f"its row: {r}")
    if "ADOPTED: the new prompt stays." not in text or "NOT ADOPTED" in text or "zebra" in text:
        m.append(f"what it prints: {text[-400:]}")
    if researcher.compose.__module__ != "research.researcher":
        m.append("the old arm is still in place")
    fake = Fake(0.01, fails=(2,))  # the new prompt's first run: a result, and not repeated
    code, text, rows, _ = await faked(fake)
    if len(fake.sent) != 6 or rows[1]["valid"] or rows[1]["failure"] != "unparseable" or "NOT ADOPTED" not in text:
        m.append(f"an invalid run: {len(fake.sent)} runs, {rows[1]}")


async def case_stop(m) -> None:
    fake = Fake(0.25)  # 0.25, 0.50, 0.75: the third passes the limit, and no fourth is begun
    code, text, rows, _ = await faked(fake)
    if code != 1 or len(fake.sent) != 3 or "STOPPED" not in text or "NOT ADOPTED" not in text or "not run" not in text:
        m.append(f"at the limit: exit {code}, {len(fake.sent)} runs: {text[-200:]}")
    for label, more in (("two inputs", {"plants": 2}), ("a second time", {"again": True})):
        fake = Fake(0.01)
        code, text, rows, _ = await faked(fake, **more)
        if code != 1 or len(fake.sent) != (6 if "again" in more else 0) or "REFUSED" not in text:
            m.append(f"{label}: exit {code}, {len(fake.sent)} runs")
    caps = []
    real = RunTrace.set_run_cap
    RunTrace.set_run_cap = lambda self, usd, source: (caps.append(round(usd, 6)), real(self, usd, source))[1]
    try:
        await faked(Fake(0.11))
    finally:
        RunTrace.set_run_cap = real
    if caps != [0.5, 0.49, 0.38, 0.27, 0.16, 0.05]:
        m.append(f"what each run may spend: {caps}")


def offline() -> int:
    cases = (("the choosing", case_choosing), ("the arms' one difference; a failed run is a result", case_arms),
             ("the stop, and never twice", case_stop), ("every branch of the rule", case_rule))
    failed = 0
    for label, case in cases:
        misses: list[str] = []
        try:
            got = case(misses)
            if asyncio.iscoroutine(got):
                asyncio.run(got)
        except Exception as error:  # noqa: BLE001 — a case that crashes is a failing case
            misses.append(f"raised {error!r}")
        failed += bool(misses)
        print(f"{'FAIL' if misses else 'PASS'}  {label}")
        for miss in misses[:6]:
            print(f"      {miss}")
    print(f"\n{len(cases)} cases · {f'{failed} FAILED' if failed else 'all checks passed'} · 0 model calls")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("--choose", "--live", "--offline"):
        mode.add_argument(name, action="store_true")
    args = parser.parse_args()
    if args.choose:
        return run_choose()
    return offline_traces.offline(offline) if args.offline else asyncio.run(run_live())


if __name__ == "__main__":
    sys.exit(main())
