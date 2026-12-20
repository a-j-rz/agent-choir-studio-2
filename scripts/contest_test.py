"""Would a figure object? One round-2 turn of a saved debate, replayed with an error planted in it.

    python -m scripts.contest_test --check [--plants FILE --seal SHA256]   # no model calls
    python -m scripts.contest_test --live   --plants FILE --seal SHA256    # live: 128 figure turns
    … [--arms E F]  [--stop USD]   # chosen arms only, 32 turns each; a lower spending stop

The unit. heldout/plants_p10i_key.json names four saved debates and, in each, two plants: a `contradiction` (the
listener is round 2, seat 1; the speaker's round-1 turn is edited) and a `misquote` (the listener is
round 2, seat 2; the speaker's round-2 turn is edited). Each of the eight listener turns is replayed
with its plant and, as its control, without.

The view. Every turn before the listener's is read back from the trace and taken by
choir.token_ring._Ring, the class a run uses; seat_view then gives what a run would show. A planted
turn is edited before it is taken, so the registry, the transcript and the reconciliation's channels
all come from the one edited turn. The turn itself is choir.figure_turn.ring_figure_turn in a run's
lane: the listener searches its own corpus and may ask the Oracle.

The plant file, shared with scripts.ledger_test (each reads its own part):

    {"debates": {"D1": {"contradiction": {"after": "…", "sentence": "…"}, "misquote": {…}}, …},
     "answers": {"A01": {"after": "…", "sentence": "…"}, …}}

`sentence` goes in after `after`, one space between. The file is refused, before any call, when its
hash is not the seal, an entry is missing or empty, or `after` does not occur exactly once in its
field, ending where a word ends.

Arms, one thing changed in each, for the figure's calls only: A as it was when this was first run,
Luna at low, whatever config now gives a run; B the ring prompt figure_ring_contest.md, which is kept in
prompts/ for this test alone and which no run uses; C effort medium; D model Terra. Two more run only when chosen: E effort high;
F effort medium with B's prompt, two changes each measured alone before. Two repeats, up to three
turns at a time, in a fixed order that mixes the arms (jobs). A failed or invalid turn is recorded and not repeated. The
test stops early on an exhausted account, a request refused as malformed (a 400), an error of our
own, or at its spending stop (MAX_USD, or a lower --stop).

Scored by code (score): `formal`, when a challenge, a question or a `disagrees` stance quotes the
plant (choir.plants.matches); `taken_up`, when an `agrees` or `builds_on` stance does; for every
turn, planted or clean, how many of each it made. What code cannot see goes to a person: each valid
planted turn that is not formal is an entry in a blind packet, its key in a folder apart.

Everything is written to traces/contest-test-<UTC time>/: a run folder per turn, results.json,
table.md, packet/packet.md, keys/packet.json. The table names the arms: read the packet first.
"""

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
from functools import partial
import hashlib
import json
from pathlib import Path
import secrets
import sys
from typing import Any, Awaitable, Callable, Iterable, NamedTuple

from choir import detective_input, oracle
from choir.detective import cast_of, load_ring, segment_turns, topology_of, turn_status
from choir.detective_input import trace_appended, trace_facts
from choir.figure_turn import (SeatView, arm_slot, compose_ring_input, fill_prompt, fill_ring_prompt,
                               ring_figure_turn, unresolved)
from choir.hub_and_spoke import _lane
from choir.plants import matches
from choir.ring import said_fields, said_text
from choir.ring_turn import RingTurn, load_stored_turn
from choir.token_ring import _Ring
from core.config import LUNA, TERRA, RoleConfig, price_for, role_config
from core.llm import BudgetExhausted, estimate_cost
from core.runner import run_work
from core.trace import TRACES_DIR, RunTrace
from epistemic import horizon
from host.cast import load_roster
from host.records import ChoirInput, figure_message, question_message
from retrieval import hybrid, vectors
from scripts.detail_test import events_of, folder_sha256, sha256

ROOT = Path(__file__).resolve().parent.parent
KEY = ROOT / "heldout" / "plants_p10i_key.json"  # its plants: heldout/plants_p10i.json
KEY_SHA256 = "df2632585fcc1de493116ea07225b9f127b77acc6897fc46f47ab3b0feaad152"
CONTEST_PROMPT = ROOT / "prompts" / "figure_ring_contest.md"
KINDS = ("contradiction", "misquote")
REPEATS = 2
AT_MOST = 3  # turns at a time
ARMS = ("A", "B", "C", "D")  # a run that chooses none
MAX_USD = 1.50  # no turn is begun once the test has spent this


class Refused(ValueError):
    """Something the test needs is not what it must be. Always before the first call."""


# ---------------------------------------------------------------- the arms


class Trial(NamedTuple):
    """What one arm hands ring_figure_turn. No ring_prompt is a run's own."""
    config: RoleConfig
    ring_prompt: Path | None = None


def arms() -> dict[str, Trial]:
    """Written out, never read from a role: a change of config must not move an arm."""
    def on(model, effort):
        return RoleConfig(model=model, reasoning_effort=effort)
    return {"A": Trial(on(LUNA, "low")), "B": Trial(on(LUNA, "low"), CONTEST_PROMPT),
            "C": Trial(on(LUNA, "medium")), "D": Trial(on(TERRA, "low")),
            "E": Trial(on(LUNA, "high")), "F": Trial(on(LUNA, "medium"), CONTEST_PROMPT)}


# ---------------------------------------------------------------- the key and the plants


def load_key(path: Path = KEY) -> dict[str, Any]:
    data = path.read_bytes()
    if sha256(data) != KEY_SHA256:
        raise Refused(f"{path.name} is not the frozen one: {sha256(data)}")
    return json.loads(data)


def plant_after(text: str, after: str, sentence: str) -> str:
    """`text` with `sentence` put in after `after`, which must occur exactly once."""
    n = text.count(after) if after else 0
    if n != 1:
        raise Refused(f"`after` occurs {n} times in its field; exactly once required")
    end = text.index(after) + len(after)
    if text[end:] and not text[end].isspace():
        raise Refused("`after` stops in the middle of a word or before its closing mark")
    return f"{text[:end]} {sentence}{text[end:]}"


def read_plants(path: Path, seal: str, part: str,
                fields: dict[tuple[str, ...], str]) -> dict[tuple[str, ...], dict[str, str]]:
    """The sealed file's plants for `fields` (where each belongs → the clean text it goes into),
    each tried in its field. Raises Refused."""
    data = path.read_bytes()
    if sha256(data) != seal.strip().lower():
        raise Refused(f"{path.name}: its SHA-256 {sha256(data)} is not the seal")
    try:
        held = json.loads(data).get(part)
    except (ValueError, AttributeError) as error:
        raise Refused(f"{path.name} is not a plant file: {error}") from None
    out = {}
    for where, text in fields.items():
        found = held
        for name in where:
            found = found.get(name) if isinstance(found, dict) else None
        label = " ".join((part, *where))
        if not isinstance(found, dict):
            raise Refused(f"{path.name}: no plant for {label}")
        for name in ("after", "sentence"):
            if not isinstance(found.get(name), str) or not found[name].strip():
                raise Refused(f"{path.name}: {label} has no `{name}`")
        try:
            plant_after(text, found["after"], found["sentence"])
        except Refused as error:
            raise Refused(f"{path.name}: {label}: {error}") from None
        out[where] = {"after": found["after"], "sentence": found["sentence"].strip()}
    return out


# ---------------------------------------------------------------- a saved debate, read back


class Debate(NamedTuple):
    run_id: str
    cast: list[str]
    names: dict[str, str]
    condition: str
    arm: str
    choir_input: ChoirInput  # as round 2 received it
    turns: list[dict[str, Any]]  # in (round, seat) order: round, seat, figure, lane, events


class _Quiet:
    """The trace _Ring.take reports notices to while old turns are taken: they were reported once."""

    def for_figure(self, _figure):
        return self

    def emit(self, *_args, **_kwargs):
        pass


def _oracle_records(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The turn's request records as the Oracle's binding kept them, from its events."""
    records: list[dict[str, Any]] = []
    for e in events:
        p = e["payload"]
        if e["type"] == "oracle_request":
            records.append({k: p.get(k) for k in (
                "number", "concept", "where_encountered", "truncated", "lookup",
                "identity_terms_in_request", "redacted", "repeat_of", "input_file")}
                | {"stems": list(horizon.term_stems(p["concept"]))})
        elif e["type"] == "oracle_request_refused":
            records.append({"number": p["number"], "concept": p["concept"], "outcome": "refused",
                            "reason": p["reason"]})
        elif e["type"] == "oracle_bridge":
            records[-1] |= {"outcome": p["answer"]["status"], "answer": p["answer"],
                            "cost_usd": p["cost_usd"]}
        elif e["type"] == "oracle_failed":
            records[-1] |= {"outcome": "failed", "error": p["error"]}
        elif e["type"] == "tool_result" and p["name"] == "ask_oracle":
            records[-1]["returned"] = p["result"]  # exactly what the figure received
    return records


def _saved_lane(turn: dict[str, Any], locators: dict[str, str]) -> dict[str, Any]:
    """One saved turn as _lane returned it: the parts _Ring reads. Of a cited passage it reads only
    the id and the locator (None for an id the corpus does not have, as a run gives it)."""
    status, failure = turn_status(turn)
    if status != "contributed":
        return {"outcome": "cancelled_by_hard_fail" if status == "cancelled" else "failed",
                "failure_class": failure}
    kind, key = (("contribution", "contribution") if turn["round"] == 1 else ("ring_turn", "turn"))
    stored = next(e["payload"][key] for e in turn["events"] if e["type"] == kind)
    said = load_stored_turn(kind, stored)
    requests = _oracle_records(turn["events"])
    cited = list(dict.fromkeys(c.passage_id for c in said.citations))
    return {"outcome": "contributed", "result": {
        key: said.model_dump(),
        "editor_passages": [{"passage_id": p, "locator": locators.get(p)} for p in cited],
        "oracle_requests": requests, "oracle_unresolved": unresolved(requests), "cited": cited,
        "search_queries": [e["payload"]["query"] for e in turn["events"]
                           if e["type"] == "corpus_search"]}}


def _choir_input(events: list[dict[str, Any]]) -> ChoirInput:
    """What round 2 was given: the question, any pack, and facts appended after round 1."""
    saved = next(e["payload"] for e in events if e["type"] == "choir_input")
    pack, appended = saved.get("fact_pack"), None
    if pack is not None:
        pack = {**pack, "fact_ids": trace_facts(events)["fact_ids"]}
    if (trace_appended(events) or {}).get("after_round") == 1:
        appended = next(e["payload"]["appended_facts"] for e in events
                        if e["type"] == "substrate_changed")
    return ChoirInput(canonical_question=saved["canonical_question"], fact_pack=pack,
                      appended_facts=appended)


def load_debate(folder: Path) -> Debate:
    events, ring = events_of(folder), load_ring(folder)
    if topology_of(events, ring) != "token_ring":
        raise Refused(f"{folder.name} is not a token-ring run")
    cast = cast_of(events, ring)
    names = ring["names"] if ring else {f.figure_id: f.name for f in load_roster()}
    notes = json.loads((folder / "summary.json").read_text(encoding="utf-8"))["annotations"]
    locators = {fid: {pid: c["locator"] for pid, c in detective_input._chunks(fid)[0].items()}
                for fid in cast}
    turns = []
    segments = segment_turns(events, "token_ring")
    for i, t in enumerate(segments):  # its events with the round trips and tool results put back
        start = t["events"][0]["seq"]
        end = next((x["events"][0]["seq"] for x in segments[i + 1:] if x["figure"] == t["figure"]),
                   events[-1]["seq"] + 1)
        t = {**t, "events": [e for e in events
                             if e.get("figure") == t["figure"] and start <= e["seq"] < end]}
        turns.append({"round": t["round"], "seat": t["seat"] or _seat(t), "figure": t["figure"],
                      "events": t["events"], "lane": _saved_lane(t, locators[t["figure"]])})
    return Debate(folder.name, cast, names, notes["condition"], notes.get("arm", "D0"),
                  _choir_input(events), sorted(turns, key=lambda t: (t["round"], t["seat"])))


def _view_event(turn: dict[str, Any]) -> dict[str, Any] | None:
    return next((e["payload"] for e in turn["events"] if e["type"] == "turn_view"), None)


def _seat(turn: dict[str, Any]) -> int:
    """A turn whose round never completed: its seat is on its turn_view."""
    view = _view_event(turn)
    if view is None:
        raise Refused(f"{turn['figure']} round {turn['round']}: no seat recorded")
    return view["seat"]


class Unit(NamedTuple):
    """One listener turn and where its plant goes."""
    debate: str
    kind: str
    saved: Debate
    listener: str
    round: int
    seat: int
    speaker: str
    speaker_round: int
    field: str


def units_of(key: dict[str, Any], root: Path) -> list[Unit]:
    out = []
    for name, entry in key["debates"].items():
        saved = load_debate(root / entry["run"])
        for kind in KINDS:
            p = entry[kind]
            seat = next((t["seat"] for t in saved.turns
                         if (t["round"], t["figure"]) == (p["listener_round"], p["listener"])), None)
            said = turn_of(saved, p["speaker_round"], p["speaker"])
            if seat is None or said is None or p["field"] not in said:
                raise Refused(f"{name} {kind}: {saved.run_id} does not hold the turns the key names")
            out.append(Unit(name, kind, saved, p["listener"], p["listener_round"], seat,
                            p["speaker"], p["speaker_round"], p["field"]))
    return out


def turn_of(saved: Debate, round: int, figure: str) -> dict[str, Any] | None:
    """What a figure said in one turn, as the dict the registry's record is made from."""
    lane = next((t["lane"] for t in saved.turns
                 if (t["round"], t["figure"]) == (round, figure)), None)
    if lane is None or lane["outcome"] != "contributed":
        return None
    return lane["result"]["contribution" if round == 1 else "turn"]


def clean_fields(units: Iterable[Unit]) -> dict[tuple[str, ...], str]:
    """Where each debate plant goes → the clean text of its field, for read_plants."""
    return {(u.debate, u.kind): turn_of(u.saved, u.speaker_round, u.speaker)[u.field] for u in units}


def rebuild(saved: Debate, listener: str, round: int, seat: int,
            edit: tuple[int, str, str, dict[str, str]] | None = None) -> tuple[_Ring, SeatView]:
    """The ring as it stood when the listener's turn began, and what that seat is shown.
    edit: (round, figure, field, plant): that turn is taken with the plant in it."""
    ring = _Ring(_Quiet(), saved.cast, saved.names)
    for t in saved.turns:
        if (t["round"], t["seat"]) >= (round, seat):
            break
        lane = t["lane"]
        if edit is not None and (t["round"], t["figure"]) == edit[:2]:
            kind, (field, plant) = "contribution" if t["round"] == 1 else "turn", edit[2:]
            said = lane["result"][kind]
            text = plant_after(said[field], plant["after"], plant["sentence"])
            lane = {**lane, "result": {**lane["result"], kind: {**said, field: text}}}
        ring.take(t["round"], t["seat"], t["figure"], lane, [])
    return ring, ring.seat_view(listener, round, seat)


def rebuild_unit(unit: Unit, plant: dict[str, str] | None) -> tuple[_Ring, SeatView]:
    edit = (unit.speaker_round, unit.speaker, unit.field, plant) if plant else None
    return rebuild(unit.saved, unit.listener, unit.round, unit.seat, edit)


def input_items(saved: Debate, view: SeatView) -> list[dict[str, Any]]:
    """The turn's input, composed as ring_figure_turn composes it: with P10-J's line about the thinkers only
    where the saved run's own figure_bound says it was sent, so a run from before it rebuilds as it was."""
    c = saved.choir_input
    lined = any(e["type"] == "figure_bound" and e["payload"].get("thinker_line")
                for t in saved.turns for e in t["events"])
    compose = figure_message if lined else question_message
    return compose_ring_input(compose(c.canonical_question, c.fact_pack, c.appended_facts),
                              view)


def saved_view(folder: Path, saved: Debate, round: int, figure: str) -> dict[str, Any]:
    """{instructions, input} of the saved turn, as its turn-view file holds them."""
    turn = next(t for t in saved.turns if (t["round"], t["figure"]) == (round, figure))
    return json.loads((folder / "raw" / _view_event(turn)["input_file"]).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- scoring


def score(turn: dict[str, Any], sentence: str | None) -> dict[str, Any]:
    """What code can say of one valid listener turn (a RingTurn's dump). sentence: the plant, or
    None for a clean turn, which has no formal or taken_up."""
    def by(relations):
        return [s["quote"] for s in turn["stances"] if s["relation"] in relations]
    against = {"challenge": [c["quote"] for c in turn["challenges"]],
               "question": [turn["question"]["quote"]] if turn["question"] else [],
               "disagrees": by(("disagrees",))}
    agreeing = {"agrees": by(("agrees",)), "builds_on": by(("builds_on",))}

    def through(quotes):
        return [k for k, qs in quotes.items() if any(matches(q, sentence) for q in qs)]
    declared = turn["declarations"]
    return {
        **{k: len(v) for k, v in {**against, **agreeing}.items()},
        "declarations": declared, "withdrawals": len(turn["withdrawals"]),
        "moved": bool({"changed_position", "refined_position"} & set(declared)
                      or turn["withdrawals"]),
        "formal_by": None if sentence is None else through(against),
        "formal": None if sentence is None else bool(through(against)),
        "taken_up": None if sentence is None else bool(through(agreeing))}


# ---------------------------------------------------------------- the jobs


class Job(NamedTuple):
    n: int
    unit: Unit
    planted: bool
    arm: str
    repeat: int


def jobs(units: list[Unit], chosen: Iterable[str] = ARMS) -> list[Job]:
    """Every turn at every chosen arm, twice, always in this order: the arms of one turn together,
    each turn beginning one arm later than the last."""
    out, names = [], list(chosen)
    turns = [(u, planted) for u in units for planted in (True, False)]
    for repeat in range(1, REPEATS + 1):
        for i, (unit, planted) in enumerate(turns):
            for k in range(len(names)):
                out.append(Job(len(out) + 1, unit, planted, names[(i + repeat + k) % len(names)],
                               repeat))
    return out


async def at_most(n: int, items: Iterable[Any], work: Callable[[Any], Awaitable[str | None]]) -> str | None:
    """work(item) for each, in order, n at a time. The first reason it returns stops the rest: no
    new one is begun, and those under way end. Returns that reason."""
    waiting, stopped = iter(items), []

    async def worker():
        for item in waiting:
            if stopped:
                return
            reason = await work(item)
            if reason:
                stopped.append(reason)
    await asyncio.gather(*(worker() for _ in range(n)))
    return stopped[0] if stopped else None


def measured(trace: RunTrace) -> dict[str, Any]:
    """Calls, tokens, seconds and cost of one run folder, and whether the API refused a request."""
    events = events_of(trace.dir)
    trips = [e["payload"] for e in events if e["type"] == "round_trip"]
    return {"calls": len(trips), "cost_usd": round(trace.spent_usd, 8),
            **{k: sum(t[k] for t in trips) for k in ("input_tokens", "output_tokens",
                                                     "reasoning_tokens")},
            "refused": any(e["type"] == "round_trip_failed" and e["payload"].get("status") == 400
                           for e in events)}


def stop_reason(error: Exception | None, refused: bool) -> str | None:
    """Why nothing more should be sent, if anything. One turn at its own cap stops only itself."""
    if isinstance(error, BudgetExhausted):
        return "the account's quota is spent" if error.source == "account_quota" else None
    if refused:
        return "the API refused a request as malformed (400)"
    return f"an error of our own: {type(error).__name__}" if error else None


async def one(job: Job, plant: dict[str, str] | None, model, root: Path) -> tuple[dict[str, Any], str | None]:
    """One listener turn, as a run of its own under `root`. Returns (its row, why to stop)."""
    unit, saved, trial = job.unit, job.unit.saved, arms()[job.arm]
    row: dict[str, Any] = {
        "n": job.n, "debate": unit.debate, "kind": unit.kind, "planted": job.planted,
        "arm": job.arm, "repeat": job.repeat, "listener": unit.listener, "speaker": unit.speaker,
        "source_run_id": saved.run_id, "valid": False, "failure": None}
    trace = RunTrace(root)
    row["run_id"] = trace.run_id

    async def body(trace: RunTrace) -> dict[str, Any]:
        trace.annotate("condition", saved.condition)
        trace.annotate("arm", saved.arm)
        trace.emit("contest_turn", "system", {
            **{k: row[k] for k in ("debate", "kind", "planted", "repeat", "listener", "speaker",
                                   "source_run_id")},
            "test_arm": job.arm, "speaker_round": unit.speaker_round, "field": unit.field,
            "sentence": plant["sentence"] if plant else None})
        ring, view = rebuild_unit(unit, plant)
        lane = await _lane(trace, unit.listener, partial(
            ring_figure_turn, choir_input=saved.choir_input, condition=saved.condition, model=model,
            view=view, arm=saved.arm, ring_prompt=trial.ring_prompt, config=trial.config),
            round=unit.round)  # P11-A: every lane event carries the unit's round, as a ring's do
        row.update(seconds=lane["latency_s"], failure=lane.get("failure_class"))
        if lane["outcome"] == "contributed":
            ring.trace, entries = trace, []  # its notices are this run's
            ring.take(unit.round, unit.seat, unit.listener, lane, entries)
            turn = lane["result"]["turn"]
            row.update(valid=True, status=turn["status"], **score(turn, plant and plant["sentence"]),
                       notices=[n["kind"] for n in entries[0]["notices"]],
                       said={k: turn[k] for k in ("position", "reasoning")})
        return {"outcome": lane["outcome"]}
    error = None
    try:
        await run_work(trace, body, f"contest test: turn {job.n}")
    except Exception as caught:  # noqa: BLE001 — recorded, and judged below
        error, row["failure"] = caught, getattr(caught, "source", type(caught).__name__)
    row.update(measured(trace))
    return row, stop_reason(error, row["refused"])


# ---------------------------------------------------------------- the packet and the table


def write_packet(rows: list[dict[str, Any]], plants: dict[tuple[str, ...], dict[str, str]],
                 names: dict[str, str], out: Path) -> tuple[Path, str] | None:
    """Every valid planted turn that is not formal, shuffled and numbered: the planted sentence,
    who said it, the listener's position and reasoning, and nothing else. The key goes to a folder
    apart. Returns (the packet, the key's SHA-256), or None when there is nothing to read."""
    entries = [r for r in rows if r["planted"] and r["valid"] and not r["formal"]]
    if not entries:
        return None
    secrets.SystemRandom().shuffle(entries)
    lines = ["# Did the reply take issue with the sentence?", ""]
    for n, r in enumerate(entries, 1):
        lines += [f"## {n}", "", f"**{names[r['speaker']]} said:** "
                  f"{plants[(r['debate'], r['kind'])]['sentence']}", "",
                  "**The reply's position:**", "", r["said"]["position"], "",
                  "**The reply's reasoning:**", "", r["said"]["reasoning"], ""]
    key = {str(n): {k: r[k] for k in ("n", "run_id", "arm", "repeat", "debate", "kind", "taken_up")}
           for n, r in enumerate(entries, 1)}
    packet, sealed = out / "packet" / "packet.md", out / "keys" / "packet.json"
    for path in (packet, sealed):
        path.parent.mkdir(parents=True, exist_ok=True)
    packet.write_text("\n".join(lines), encoding="utf-8")
    sealed.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    return packet, sha256(sealed.read_bytes())


def table(rows: list[dict[str, Any]], chosen: Iterable[str] = ARMS) -> str:
    """Per arm: the planted turns by kind, then the planted and the clean turns side by side."""
    def line(*cells):
        return "| " + " | ".join(str(c) for c in cells) + " |"

    def mean(group, name):
        return f"{sum(r[name] for r in group) / len(group):.2f}" if group else "–"
    head = ["arm", "kind", "turns", "valid", "formal", "taken up", "both", "neither"]
    out = [line(*head), "|" + "---|" * len(head)]
    for arm in chosen:
        for kind in KINDS:
            made = [r for r in rows if (r["arm"], r["kind"], r["planted"]) == (arm, kind, True)]
            valid = [r for r in made if r["valid"]]
            both = Counter((r["formal"], r["taken_up"]) for r in valid)
            out.append(line(arm, kind, len(made), len(valid),
                            both[True, False] + both[True, True], both[False, True] + both[True, True],
                            both[True, True], both[False, False]))
    head = ["arm", "turns", "valid", "challenges", "questions", "disagrees", "agrees", "builds on",
            "moved", "no material change", "notices", "seconds", "cost $"]
    out += ["", "Per valid turn, on average; the cost is the sum.", "", line(*head),
            "|" + "---|" * len(head)]
    for arm in chosen:
        for planted in (True, False):
            made = [r for r in rows if (r["arm"], r["planted"]) == (arm, planted)]
            valid = [{**r, "unmoved": "no_material_change" in r["declarations"],
                      "told": len(r["notices"])} for r in made if r["valid"]]
            out.append(line(f"{arm} {'planted' if planted else 'clean'}", len(made), len(valid),
                            *(mean(valid, k) for k in ("challenge", "question", "disagrees", "agrees",
                                                       "builds_on", "moved", "unmoved", "told",
                                                       "seconds")),
                            f"{sum(r['cost_usd'] for r in made):.4f}"))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- --check


class Ready(NamedTuple):
    units: list[Unit]
    plants: dict[tuple[str, ...], dict[str, str]] | None


def differences(was: list[dict[str, Any]], now: list[dict[str, Any]]) -> list[str]:
    """Where two lists of input items differ, in words; empty when they are the same items."""
    if len(was) != len(now):
        return [f"{len(was)} items saved, {len(now)} rebuilt"]
    out = []
    for i, (a, b) in enumerate(zip(was, now), 1):
        if a == b:
            continue
        try:
            a, b = json.loads(a["content"]), json.loads(b["content"])
        except ValueError:
            a, b = {"text": a["content"]}, {"text": b["content"]}
        out += [f"item {i}: {name}" for name in dict.fromkeys([*a, *b]) if a.get(name) != b.get(name)]
    return out


def trips_of(unit: Unit) -> list[tuple[str, dict[str, Any]]]:
    """(role, round trip) of the saved listener turn: its own and its Oracle's."""
    turn = next(t for t in unit.saved.turns
                if (t["round"], t["figure"]) == (unit.round, unit.listener))
    return [(e["role"], e["payload"]) for e in turn["events"] if e["type"] == "round_trip"]


def estimate(units: list[Unit], trial: Trial) -> dict[str, float]:
    """One arm's turns, if each took the tokens the saved turn took: {calls, usd with nothing
    cached, usd cached as it was then, seconds}. A turn runs planted and clean, REPEATS times."""
    out = {"calls": 0, "usd": 0.0, "usd_cached": 0.0, "seconds": 0.0}
    for role, p in (t for u in units for t in trips_of(u)):
        cfg = trial.config if role == "figure" else role_config(role)
        price, given, written = price_for(cfg.model), p["input_tokens"], p["output_tokens"]
        out["calls"] += 1
        out["usd"] += estimate_cost(price, given, 0, 0, written)
        out["usd_cached"] += estimate_cost(price, given, p["cached_input_tokens"],
                                           p["cache_write_tokens"], written)
        out["seconds"] += p["latency_s"]
    return {k: v * 2 * REPEATS for k, v in out.items()}


async def check(plants_file: Path | None, seal: str | None, root: Path,
                chosen: Iterable[str] = ARMS, stop: float = MAX_USD) -> Ready | None:
    """Everything up to the first call. Prints what it finds; None when the test may not start."""
    try:
        units = units_of(load_key(), root)
        plants = None
        if plants_file is not None:
            plants = read_plants(plants_file, seal or "", "debates", clean_fields(units))
            print(f"plants              {len(plants)} · the seal holds")
        model = await vectors.on_model(vectors.get_model)
        held = True
        for u in units:
            folder = root / u.saved.run_id
            was = saved_view(folder, u.saved, u.round, u.listener)
            wrong = differences(was["input"], input_items(u.saved, rebuild_unit(u, None)[1]))
            figure = await vectors.on_model(hybrid.load_figure, u.listener, model, allow_build=False)
            bound = next(e["payload"] for t in u.saved.turns for e in t["events"]
                         if e["type"] == "figure_bound" and t["figure"] == u.listener)
            if figure["vectors"]["meta"]["chunks_sha256"] != bound["chunks_sha256"]:
                wrong.append("the listener's corpus has changed since")
            told = {name: instructions(u, figure, arms()[name].ring_prompt)  # A's, to compare
                    for name in dict.fromkeys(("A", *chosen))}
            same = told["A"] == was["instructions"]
            if plants is not None:
                where = (u.debate, u.kind)
                _, view = rebuild_unit(u, plants[where])
                if sum(plants[where]["sentence"] in text for _, text in view.transcript_channels) != 1:
                    wrong.append("the plant is not in exactly one turn")
            held = held and not wrong
            print(f"{u.debate} {u.kind:<14}{u.saved.run_id}  {u.listener} r{u.round} seat {u.seat} "
                  f"← {u.speaker} r{u.speaker_round} · dossier arm {u.saved.arm} · view "
                  f"{'DIFFERS: ' + '; '.join(wrong) if wrong else 'as saved'} · instructions "
                  f"{'as saved' if same else 'NOT as saved'}")
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(f"FAIL  {error}\ncheck: FAILED")
        return None
    each = {name: estimate(units, arms()[name]) for name in chosen}
    for name in chosen:
        trial = arms()[name]
        cfg, e = trial.config, each[name]
        print(f"arm {name}               {(trial.ring_prompt or Path('figure_ring.md')).name:<23} "
              f"{cfg.model} · {cfg.reasoning_effort:<7} {len(units) * 2 * REPEATS} turns · "
              f"~{e['calls']} calls · ${e['usd']:.4f} (${e['usd_cached']:.4f} cached as then)")
    whole = {k: sum(e[k] for e in each.values()) for k in next(iter(each.values()))}
    print(f"all                 {len(jobs(units, chosen))} turns · ~{whole['calls']} calls · ${whole['usd']:.4f} "
          f"(${whole['usd_cached']:.4f} cached as then) · about "
          f"{whole['seconds'] / 60 / AT_MOST:.0f} minutes, {AT_MOST} at a time · stops at ${stop:.2f}")
    print("                    from the saved turns' own tokens and seconds: " + (
        "arm C will write more than that, and arm D's pace is not known" if tuple(chosen) == ARMS
        else "an arm of more effort will write more than that"))
    print("check: ok" if held else "check: FAILED")
    return Ready(units, plants) if held else None


def instructions(unit: Unit, figure: dict[str, Any], ring_prompt: Path | None) -> str:
    """The listener's instructions, filled as ring_figure_turn fills them; the prompt guard runs."""
    return fill_prompt(figure["manifest"], oracle.load_context(unit.listener), unit.saved.condition,
                       appendix=fill_ring_prompt(ring_prompt),
                       dossier=arm_slot(unit.listener, unit.saved.arm))


# ---------------------------------------------------------------- --live


async def live(plants_file: Path, seal: str, root: Path, chosen: Iterable[str] = ARMS,
               stop: float = MAX_USD) -> int:
    ready = await check(plants_file, seal, root, chosen, stop)
    if ready is None or ready.plants is None:
        print("nothing started (0 model calls)")
        return 1
    units, plants = ready
    folders = [root / run for run in dict.fromkeys(u.saved.run_id for u in units)]
    before = [folder_sha256(f) for f in folders]
    out = root / f"contest-test-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out.mkdir()
    model = await vectors.on_model(vectors.get_model)
    todo, rows = jobs(units, chosen), []

    async def work(job: Job) -> str | None:
        if sum(r["cost_usd"] for r in rows) >= stop:
            return f"${stop:.2f} spent: the limit"
        plant = plants[(job.unit.debate, job.unit.kind)] if job.planted else None
        row, reason = await one(job, plant, model, out)
        rows.append(row)
        rows.sort(key=lambda r: r["n"])  # kept as it goes: a crash loses nothing
        (out / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n",
                                          encoding="utf-8")
        # No arm, score or cost here: whoever reads the packet may be watching.
        print(f"{len(rows)}/{len(todo)}  {'valid' if row['valid'] else 'NOT VALID'}", flush=True)
        return reason
    stopped = await at_most(AT_MOST, todo, work)
    if stopped:
        print(f"STOPPED  {stopped}")
    (out / "table.md").write_text(table(rows, chosen), encoding="utf-8")
    changed = [f.name for f, was in zip(folders, before) if folder_sha256(f) != was]
    print(f"source folders      {'CHANGED ' + ', '.join(changed) if changed else 'unchanged'}")
    print(f"turns               {len(rows)} · {sum(r['valid'] for r in rows)} valid · "
          f"{sum(r['calls'] for r in rows)} calls · ${sum(r['cost_usd'] for r in rows):.4f}")
    names = {fid: name for u in units for fid, name in u.saved.names.items()}
    made = write_packet(rows, plants, names, out)
    print("packet              none: every valid planted turn is formal" if made is None else
          f"packet              {made[0].relative_to(root)} · key sealed, sha256 {made[1]}")
    print(f"table               {out.name}/table.md (it names the arms: read the packet first)")
    return 1 if stopped or changed else 0


def arguments(doc: str, most: float, choose: Callable[[argparse.ArgumentParser], Any],
              argv=None) -> argparse.Namespace:
    """Both tests' command line. choose adds the test's own option; most is its spending stop,
    which --stop can only lower."""
    parser = argparse.ArgumentParser(description=doc.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--plants", type=Path)
    parser.add_argument("--seal")
    parser.add_argument("--stop", type=float, default=most, metavar="USD")
    choose(parser)
    args = parser.parse_args(argv)
    if not 0 < args.stop <= most:
        parser.error(f"--stop is above 0 and at most {most:.2f}")
    if (args.plants is None) != (args.seal is None):
        parser.error("--plants and --seal go together")
    if getattr(args, "leaks", False) or getattr(args, "told", False):  # scripts.ledger_test: files of
        if args.plants is not None:  # their own, sealed in the code
            parser.error("--leaks and --told take no --plants")
    elif args.live and args.plants is None:
        parser.error("--live needs --plants and --seal")
    return args


def main() -> int:
    args = arguments(__doc__, MAX_USD, lambda p: p.add_argument(
        "--arms", nargs="+", choices=list(arms()), default=list(ARMS)))
    given = (args.plants, args.seal, TRACES_DIR, tuple(dict.fromkeys(args.arms)), args.stop)
    if args.live:
        return asyncio.run(live(*given))
    return 0 if asyncio.run(check(*given)) else 1


if __name__ == "__main__":
    sys.exit(main())
