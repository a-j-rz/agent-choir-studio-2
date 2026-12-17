"""Two casts: the Host's four, or its alternates (P10-J), offline. No network, no model calls.

    python -m scripts.two_casts_probe --offline

Runs go through choir.deliberation on scripts.choir_probe's fakes, with a roster of eight and a cast call
whose reply each case writes. What the page draws of it is view_probe's cases 78 and 79.

     1  the format: `alternates` comes last, its ids an enum; the format for one four is the one before
     2  every fault in the second four: no alternates to offer, the rule named, and the run goes on
     3  the progress events end where the first four begin, whatever follows
     4  the boundary: both fours shown; each way to accept; alternates never offered are refused (422)
        and the pause stays open
     5  the alternates asked, in both topologies: they sit, speak and are read everywhere as the cast;
        the Host is still judged on its first four
     6  no model is told: with the alternates asked, every request but the cast call's is what it would
        have been had the Host chosen those four; with the first asked, as if it had named no second
     7  unattended and scripted runs ask the first
     8  after "Not quite" the new first four are asked, and nobody is asked again
     9  a saved record without the new fields reads and writes byte for byte; a Host-only run replays
        whoever was asked
    10  the terminal: both fours shown, Enter the first, 2 the second
    11  the test of section 8: the frozen input unchanged, each prompt with its format, at most four at
        once, ids and numbers only; the rule's arithmetic
    12  the report says which four were asked, and by whom
"""

import argparse
import asyncio
from collections import deque
import contextlib
from functools import partial
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace

import httpx2

import core.llm as llm
import host.cast as host_cast
import scripts.choir_probe as probe
import scripts.pause_probe as pp
from choir import deliberation, detective
from choir.deliberation import deliberation_run, host_only_run, replay_run
from choir.findings import findings
from choir.scorecard import build_scorecard
from choir.view import load_view
from core import pause
from core.runner import relay
from host.records import CastRecord, HostDecisionRecord, cast_text_format, seated
from scripts import cast_replay, offline_traces
from scripts.offline_traces import run_folder

EIGHT = [f for f in host_cast.load_roster() if f.corpus == "built"][:8]
IDS = [f.figure_id for f in EIGHT]
FIRST, SECOND = IDS[:4], IDS[4:]
# The format sent with the old prompt (9e8a911), for these eight.
ONE_FOUR_FORMAT = "109f9d316128fab5"
check = probe.check


def reply(selected=FIRST, alternates=SECOND, weak=(), **more) -> dict:
    """A cast reply. alternates "absent": as the old prompt answers."""
    rated = [probe.assess(f) for f in IDS]
    for a in rated:
        if a["figure_id"] in weak:
            a["corpus_suitability"]["rating"] = "weak"
    near = next(f for f in IDS if f not in selected)
    out = {"candidate_assessments": rated, "selected": list(selected), "panel_diversity": "probe",
           "panel_redundancy": "probe", "panel_tension": "probe",
           "near_misses": [{"figure_id": near, "reason": "probe"}], "alternates": alternates, **more}
    if alternates == "absent":
        del out["alternates"]
    return out


CASTS: deque = deque()
IN_FLIGHT = {"now": 0, "most": 0}


async def create(**request):
    if request["text"]["format"]["name"] == "host_cast":
        IN_FLIGHT["now"] += 1
        IN_FLIGHT["most"] = max(IN_FLIGHT["most"], IN_FLIGHT["now"])
        await asyncio.sleep(0.02)
        IN_FLIGHT["now"] -= 1
        return probe.FakeRaw({"output": [probe.message(CASTS.popleft())]}, request)
    return await pp.QUEUED.create(**request)


CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=SimpleNamespace(create=create)))


async def run(casts, answers=None, scores=(pp.HUB,), triages=None, interactive=True, on_pause=None,
              body=None):
    """One run. Returns (events, error, run_dir)."""
    probe.SCENARIO = probe.Scenario()
    pp.QUEUED.triage = deque(triages or [pp.triage()])
    pp.QUEUED.scores = deque(scores)
    CASTS.clear()
    CASTS.extend(casts)
    events, error = [], None
    work = body or partial(deliberation_run, question=pp.QUESTION, interactive=interactive,
                           arm="D0")  # no dossiers: the fakes give every figure one Horizon
    try:
        async for e in relay(work, "two casts probe", render=lambda e: e):
            events.append(e)
            if e.type == "awaiting_user":
                if on_pause:
                    await on_pause(e)
                elif answers and e.payload["kind"] in answers:
                    pause.respond(e.run_id, e.payload["kind"], answers[e.payload["kind"]], via="terminal")
    except Exception as exc:  # noqa: BLE001 — returned, for the case to judge
        error = repr(exc)
    return events, error, run_folder(events[0].run_id)


ASK_SECOND = {"correction": {"accept": True, "cast": "alternates"}, "view": ""}
ASK_FIRST = {"correction": {"accept": True}, "view": ""}


def spoke(events) -> list[str]:
    return sorted({e.figure for e in events if e.type in ("contribution", "ring_turn")})


async def case_1(m):
    fmt = cast_text_format(IDS)["schema"]
    check(list(fmt["properties"])[-2:] == ["near_misses", "alternates"] == fmt["required"][-2:]
          and list(fmt["properties"]).index("selected") < list(fmt["properties"]).index("alternates"),
          f"the order: {list(fmt['properties'])}", m)
    check(fmt["properties"]["alternates"]["items"] == fmt["properties"]["selected"]["items"]
          and fmt["properties"]["alternates"]["items"]["enum"] == IDS, "its ids", m)
    old = json.dumps(cast_text_format(IDS, second_four=False))
    got = hashlib.sha256(old.encode()).hexdigest()
    check(got.startswith(ONE_FOUR_FORMAT) and "alternates" not in old, f"the old format hashes {got[:6]}", m)
    prompt = host_cast.PROMPT.read_text(encoding="utf-8")
    kept = cast_replay.committed_prompt(cast_replay.ONE_FOUR_COMMIT, cast_replay.ONE_FOUR_SHA256)
    i, j = prompt.index("## 5. A second four"), prompt.index("## Every field is present")
    check(prompt[:i] + prompt[j:] == kept, "the prompt changed outside its new section", m)


FAULTS = {
    "three": (SECOND[:3], "none or exactly 4 alternates required, got 3"),
    "one twice": ([*SECOND[:3], SECOND[0]], f"alternates must be distinct: {SECOND[0]} repeated"),
    "unknown": ([*SECOND[:3], "socrates"], "unknown alternate socrates"),
    "also in the first": ([*SECOND[:3], FIRST[0]], f"alternate {FIRST[0]} is in selected"),
    "a weak one": (SECOND, f"alternate {SECOND[0]}: corpus_suitability is weak"),
    "not a list": ("nobody", "unknown alternate nobody"), "null": (None, "unknown alternate None"),
    "numbers": ([1, 2, 3, 4], "unknown alternate 1")}


async def case_2(m):
    for name, (four, rule) in FAULTS.items():
        events, error, _ = await run([reply(alternates=four, weak=SECOND[:1] if name == "a weak one" else ())],
                                     ASK_FIRST)
        record = pp.record(events)
        check(error is None and record is not None, f"{name}: the run ended, {error}", m)
        if record is None:
            continue
        cast = record["cast"]
        asked = pp.of(events, "awaiting_user")[0].payload["asked"]
        check(cast["alternates"] == [] == asked["alternates"] and rule in (cast["alternates_fault"] or ""),
              f"{name}: {cast['alternates']} {cast['alternates_fault']}", m)
        check(spoke(events) == sorted(FIRST), f"{name}: {spoke(events)} spoke", m)
    for name, four in (("none", []), ("absent", "absent")):
        events, error, _ = await run([reply(alternates=four)], ASK_FIRST)
        cast = pp.record(events)["cast"]
        check((cast["alternates"], cast["alternates_fault"]) == ([], None), f"{name}: {cast['alternates_fault']}", m)
    events, *_ = await run([reply()], ASK_FIRST)
    cast = pp.record(events)["cast"]
    check((cast["alternates"], cast["alternates_fault"]) == (SECOND, None), "a good four", m)


async def case_3(m):
    got = []
    reader = host_cast.AssessmentReader(IDS, got.append)
    text = json.dumps(reply())
    for n in range(0, len(text) + 7, 7):
        reader(text[:n], 1)
    check([g["writing"] for g in got] == [*IDS, None] and got[-1]["written"] == 8, f"{got}", m)
    count = []
    reader = host_cast.AssessmentReader(IDS, count.append)
    reader(text[:text.index('"selected"') + 10], 1)
    check(len(count) == 9, "the last event is not where the first four begin", m)


async def case_4(m):
    from app import app
    said = {}
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://probe") as client:
        def answering(*answers):
            async def on_pause(e):
                if e.payload["kind"] != "correction":
                    return pause.respond(e.run_id, e.payload["kind"], "", via="terminal")
                said["asked"], said["status"] = e.payload["asked"], []
                for a in answers:
                    r = await client.post(f"/run/{e.run_id}/respond", json={"kind": "correction", "answer": a})
                    said["status"].append(r.status_code)
                    said["open"] = pause.open_runs().get(e.run_id)
            return on_pause
        second = {"accept": True, "cast": "alternates"}
        for alternates, answers, want, sits in (
                (SECOND, [{"accept": True, "cast": "the others"}, {"accept": True, "cast": SECOND}, second],
                 [422, 422, 200], SECOND),
                (SECOND, [{"accept": True, "cast": "first"}], [200], FIRST),
                (SECOND, [{"accept": True}], [200], FIRST),
                ([], [second, {"accept": True}], [422, 200], FIRST),
                (SECOND[:2], [second, {"accept": True}], [422, 200], FIRST)):
            events, error, _ = await run([reply(alternates=alternates)], on_pause=answering(*answers))
            check(said["status"] == want and error is None, f"{answers}: {said['status']}, {error}", m)
            check(said["asked"]["cast"] == FIRST and said["asked"]["alternates"] == (
                SECOND if alternates == SECOND else []), f"shown: {said['asked']}", m)
            check(spoke(events) == sorted(sits), f"{answers}: {spoke(events)} spoke", m)


async def case_5(m):
    for name, scores in (("hub_and_spoke", pp.HUB), ("token_ring", pp.RING)):
        events, error, folder = await run([reply(weak=FIRST[:1])], ASK_SECOND, scores=[scores])
        check(error is None and spoke(events) == sorted(SECOND), f"{name}: {spoke(events)} spoke, {error}", m)
        record = pp.record(events)
        stored = [json.loads(x) for x in (folder / "events.jsonl").read_text().splitlines()]
        ring = detective.load_ring(folder)
        view, card = load_view(folder)["view"], build_scorecard(folder)
        check(record["cast_asked"] == "alternates" and seated(record) == SECOND
              and record["cast"]["output"]["selected"] == FIRST, f"{name}: the record", m)
        for what, got in (("the Detective", detective.cast_of(stored, ring)),
                          ("the Detective, from the Host's record", detective.cast_of(stored, None)),
                          ("the view", [c["figure_id"] for c in view["cast"]]),
                          ("the scorecard", [c["figure_id"] for c in card["facts"]["cast"]])):
            check(got == SECOND, f"{name}: {what} has {got}", m)
        check(record["cast"]["would_reject"] == FIRST[:1] == card["record"]["host"]["would_reject"]
              and [c["figure_id"] for c in view["host"]["chosen"]] == FIRST
              and record["cast"]["gate_not_applied"] == host_cast.GATE_OVERRIDDEN,
              f"{name}: judged on {record['cast']['would_reject']}", m)
        sent = json.loads((folder / "editor_input.json").read_text())
        check([f["figure_id"] for f in sent["host"]["figures"]] == SECOND
              and not any(f["would_reject"] for f in sent["host"]["figures"]), f"{name}: the Editor's host block", m)


def told(folder: Path) -> list[str]:
    """Every request of the run but the cast call's, without what names the run itself."""
    out = []
    for r in pp.requests(folder):
        if r["text"]["format"]["name"] != "host_cast":
            text = json.dumps(r, sort_keys=True).replace(folder.name, "RUN")
            text = re.sub(r"[0-9a-f]{64}", "SHA", text)
            out.append(re.sub(r'(upto_seq\\+": )\d+', r"\1N", text))
    return sorted(out)


async def case_6(m):
    for name, scores in (("hub_and_spoke", pp.HUB), ("token_ring", pp.RING)):
        for casts, answers, plain, others in (
                (reply(), ASK_SECOND, reply(selected=SECOND, alternates=[]), FIRST),
                (reply(), ASK_FIRST, reply(alternates=[]), SECOND)):
            _, e1, two = await run([casts], answers, scores=[scores])
            _, e2, one = await run([plain], ASK_FIRST, scores=[scores])
            a, b = told(two), told(one)
            seats = {json.loads(x)["text"]["format"]["name"] for x in a}
            check(e1 is None and e2 is None and len(seats) >= (7 if name == "token_ring" else 6),
                  f"{name}: {sorted(seats)} {e1} {e2}", m)
            check(a == b, f"{name}: {sum(x != y for x, y in zip(a, b))} requests of {len(a)} and {len(b)} tell "
                          "that there were two casts", m)
            names = [next(f.name for f in EIGHT if f.figure_id == o) for o in others]
            leaked = [w for w in (*others, *names, "alternates", "cast_asked", "second four", "first choice")
                      if any(w in json.dumps(json.loads(x)["input"]) for x in a)]  # a prompt may name Plato
            check(not leaked, f"{name}: a request's input holds {leaked}", m)


async def case_7(m):
    events, error, _ = await run([reply()], interactive=False)
    check(error is None and pp.record(events)["cast_asked"] == "first" and spoke(events) == sorted(FIRST),
          f"unattended: {pp.record(events)['cast_asked']}", m)
    import scripts.run_deliberation as cli
    with contextlib.redirect_stdout(io.StringIO()):
        events, error, _ = await run([reply()], on_pause=partial(cli.scripted_pause, clarify_text="x"))
    check(error is None and pp.record(events)["cast_asked"] == "first", f"scripted: {error}", m)


async def case_8(m):
    again = [FIRST[0], *SECOND[:3]]
    rest = [f for f in IDS if f not in again]
    events, error, _ = await run(
        [reply(), reply(selected=again, alternates=rest)], {"correction": {"correction": pp.CORRECTION}, "view": ""},
        scores=[pp.HUB, pp.HUB], triages=[pp.triage(), pp.triage(canonical=pp.CORRECTED)])
    asked = [e for e in pp.of(events, "awaiting_user") if e.payload["kind"] == "correction"]
    record = pp.record(events)
    check(error is None and len(asked) == 1, f"{len(asked)} boundaries, {error}", m)
    check(record["cast_asked"] == "first" and spoke(events) == sorted(again) == sorted(seated(record)),
          f"asked {spoke(events)}", m)


async def case_9(m):
    body = partial(host_only_run, question=pp.QUESTION, interactive=True)
    for answers, sits in ((ASK_SECOND, SECOND), (ASK_FIRST, FIRST)):
        events, error, source = await run([reply()], answers, body=body)
        check(error is None, f"host-only: {error}", m)
        stored = pp.record(events)
        back = HostDecisionRecord.model_validate(json.loads(json.dumps(stored)))
        check(json.dumps(back.model_dump()) == json.dumps(stored), "a new record changes as it is read", m)
        events, error, _ = await run([], body=partial(replay_run, source_run_id=source.name))
        check(error is None and spoke(events) == sorted(sits), f"replayed: {spoke(events)}, {error}", m)
    old = json.loads(json.dumps(stored))
    del old["cast_asked"], old["cast"]["alternates"], old["cast"]["alternates_fault"], old["cast"]["output"]["alternates"]
    try:
        back = HostDecisionRecord.model_validate(old)
        check(json.dumps(back.model_dump()) == json.dumps(old) and seated(back) == FIRST == seated(old),
              "a record from before changes as it is read", m)
        CastRecord.model_validate(old["cast"])
    except Exception as error:  # noqa: BLE001 — pydantic's refusal
        m.append(f"a record from before is refused: {type(error).__name__}")
        return
    lines = (source / "events.jsonl").read_text().splitlines()
    (source / "events.jsonl").write_text("\n".join(
        json.dumps({**e, "payload": old}) if e["type"] == "host_decision_record" else json.dumps(e)
        for e in map(json.loads, lines)) + "\n")
    events, error, _ = await run([], body=partial(replay_run, source_run_id=source.name))
    check(error is None and spoke(events) == sorted(FIRST)
          and pp.record(events) == old, f"a Host-only run from before, replayed: {error}", m)


async def case_10(m):
    import scripts.run_deliberation as cli
    asked = {"canonical_question": "q?", "answer_criterion": "c", "topology": "hub_and_spoke", "rule": "r",
             "cast": FIRST, "alternates": SECOND}
    for alternates, typed, want in ((SECOND, ["2"], {"accept": True, "cast": "alternates"}),
                                    (SECOND, [""], {"accept": True}),
                                    (SECOND, ["two, please", "y"], {"correction": "two, please"}),
                                    ([], ["2", "y"], {"correction": "2"})):
        queue, shown = list(typed), io.StringIO()
        cli.input = lambda prompt="": queue.pop(0)
        try:
            with contextlib.redirect_stdout(shown):
                got = await cli.read_answer("correction", {**asked, "alternates": alternates})
        finally:
            del cli.input
        check(got == want, f"{typed}: {got}", m)
        check(FIRST[0] in shown.getvalue() and (SECOND[0] in shown.getvalue()) == bool(alternates),
              f"{typed}: not both shown", m)


def row(source, arm, selected, valid=True, offered=SECOND, fault=None, left=4):
    return {"source": source, "arm": arm, "valid": valid, "selected": selected, "fault": fault,
            "offered": offered, "left_to_choose": left}


async def case_11(m):
    sources = [{"run_id": "a", "selected": FIRST}]
    swap = [*FIRST[:3], SECOND[0]]
    rows = [row("a", "old", FIRST), row("a", "old", swap), row("a", "new", FIRST), row("a", "new", swap)]
    v = cast_replay.verdict(sources, rows)
    check(v["by_question"]["a"] == {"A": [4, 3, 3], "B": [4, 3, 4, 3, 3, 4]} and abs(v["A"] - 10 / 3) < 1e-9
          and abs(v["B"] - 3.5) < 1e-9 and v["adopted"], f"the arithmetic: {v}", m)
    far = [row("a", "old", FIRST), row("a", "old", FIRST), row("a", "new", swap), row("a", "new", swap)]
    check(cast_replay.verdict(sources, far)["first_four_holds"] is False, "one figure off in every pair", m)
    half = [*far[:2], row("a", "new", FIRST), row("a", "new", swap)]
    check(cast_replay.verdict(sources, half)["first_four_holds"] is True, "exactly half a figure off", m)
    many = [{"run_id": str(n), "selected": FIRST} for n in range(8)]
    for bad, holds in ((2, True), (3, False)):
        rows = [row(s["run_id"], "new", FIRST, fault="x" if i * 2 + k < bad else None)
                for i, s in enumerate(many) for k in (0, 1)]
        check(cast_replay.verdict(many, rows)["second_four_holds"] is holds, f"{bad} of 16 faulty", m)
    check([cast_replay.fine(row("a", "new", FIRST, **k)) for k in (
        {}, {"offered": []}, {"offered": [], "left": 3}, {"valid": False}, {"fault": "x"})]
          == [True, False, True, False, False], "which replies are fine", m)
    # A whole run of it, on a frozen source made here.
    events, *_, folder = await run([reply(alternates="absent")], interactive=False)
    lines = [json.loads(x) for x in (folder / "events.jsonl").read_text().splitlines()]
    for e in lines:
        if e["type"] == "host_cast_bound":
            e["payload"]["prompt_sha256"] = cast_replay.ONE_FOUR_SHA256
            frozen = e["payload"]["input_items"]
    (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in lines))
    with contextlib.redirect_stdout(io.StringIO()):
        sources = cast_replay.check_second([folder, folder])
    check(sources is not None and [s["selected"] for s in sources] == [FIRST] * 2, "the frozen source", m)
    CASTS.clear()
    CASTS.extend([reply(alternates="absent") if n % 2 == 0 else reply() for n in range(8)])
    IN_FLIGHT["most"] = 0
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        out = Path(tmp) / "results.json"
        code = await cast_replay.live_second(sources, out)
        text = out.read_text()
    got = json.loads(text)
    check(code == 0 and len(got["rows"]) == 8 and all(r["valid"] for r in got["rows"]), f"the run: {got['rows'][:1]}", m)
    check(2 <= IN_FLIGHT["most"] <= cast_replay.AT_ONCE, f"{IN_FLIGHT['most']} at once", m)
    check(not any(w in text for w in (pp.CANONICAL, '"probe"', "reason\"")), "the results hold a question or a reason", m)
    trail = run_folder(got["trace"])
    for r in pp.requests(trail):
        new = "alternates" in r["text"]["format"]["schema"]["properties"]
        check(r["input"] == frozen and ("## 5. A second four" in r["instructions"]) == new,
              "a prompt without its own format, or another input", m)


async def case_12(m):
    for answers, want in ((ASK_SECOND, "All four contributed. You asked the alternates."),
                          (ASK_FIRST, "All four contributed. You asked the Host’s first choice.")):
        _, _, folder = await run([reply()], answers)
        r = next(r for g in findings(build_scorecard(folder))["groups"] for r in g["rows"] if r["key"] == "figures")
        check(r["finding"] == want, f"{r['finding']}", m)
        check([s["title"] for s in r["sections"]] == ["The Host’s first choice", "The alternates"]
              and "Marcus" in r["sections"][0]["lines"][0], f"the panel: {r['sections']}", m)
    _, _, folder = await run([reply()], interactive=False)
    r = next(r for g in findings(build_scorecard(folder))["groups"] for r in g["rows"] if r["key"] == "figures")
    check(r["finding"] == "All four contributed. The Host’s first choice was asked.", r["finding"], m)
    _, _, folder = await run([reply(alternates=[])], ASK_FIRST)
    r = next(r for g in findings(build_scorecard(folder))["groups"] for r in g["rows"] if r["key"] == "figures")
    check(r["finding"] == "All four contributed." and r["sections"] == [], "one cast", m)


CASES = [(f"{n:<2} {what}", globals()[f"case_{n}"]) for n, what in enumerate((
    "the format and the prompt", "a fault in the second four", "the progress events", "the boundary",
    "the alternates asked, read everywhere", "no model is told", "unattended runs", "after Not quite",
    "saved records, and replays", "the terminal", "the test script", "the report"), 1)]


async def offline() -> int:
    restore = probe.install_fakes()
    kept = [(llm, "_client"), (host_cast, "load_roster"), (deliberation, "load_roster"), (probe, "NAMES"),
            (probe, "PREFIX")]
    saved = [(o, n, getattr(o, n)) for o, n in kept]
    for o, n, value in ((llm, "_client", CLIENT), (host_cast, "load_roster", lambda *_, **__: list(EIGHT)),
                        (deliberation, "load_roster", lambda *_, **__: list(EIGHT)),
                        (probe, "NAMES", {f.figure_id: f.name for f in EIGHT}),
                        (probe, "PREFIX", {f.figure_id: f"p{i}x" for i, f in enumerate(EIGHT)})):
        setattr(o, n, value)
    failed = 0
    try:
        for label, case in CASES:
            misses: list[str] = []
            try:
                await case(misses)
            except Exception as error:  # noqa: BLE001 — a case that crashes is a failing case
                misses.append(f"case raised {error!r}")
            failed += bool(misses)
            print(f"{'FAIL' if misses else 'PASS'}  {label}")
            for x in misses[:8]:
                print(f"      {x}")
    finally:
        for o, n, value in saved:
            setattr(o, n, value)
        restore()
    print(f"\n{len(CASES)} cases · {len(CASES) - failed} passed · {failed} failed · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
