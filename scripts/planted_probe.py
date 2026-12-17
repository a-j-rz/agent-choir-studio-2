"""The planted tests (P10-I), offline: scripts.contest_test, scripts.ledger_test, ledger version 3.

    python -m scripts.planted_probe --offline [--keep]

On scripts.choir_probe's fakes in a temporary folder (scripts.offline_traces); case 1 alone reads the
real saved runs, and only reads them. No model calls.

     1  a rebuilt view is the saved one, for seats 1 and 2 of round 2 in every live ring on this machine
     2  the plant is in the transcript, the registry and the channels, once each, and nowhere else
     3  a quote from the plant anchors; the formal score sees it in a challenge, a question and a
        disagreement; an agreement is taken up and not formal
     4  each arm differs from A in its one thing, and the Oracle's requests not at all; the jobs
     5  the contest test, whole: what is recorded; the packet names no arm, run or repeat; its key's seal
     6  a wrong seal, a missing plant, an `after` found twice or not at all: refused before any call
     7  every class of ledger version 3: an item that earns it, and the nearest that does not
     8  Groundedness leaves synthesis and debate out; with nothing else there it is null
     9  caught and not caught, for each class a plant can get; the ledger test, whole
    10  a normal run's requests are what 62b2e66 sent, but for the model of the later rounds and the
        Detective's prompt, format and declarations (P10-I), and the limit of four rounds that run had
        (P10-J; `four_rounds` sets it again here): with those put back, byte for byte
    11  the choosers: the arms asked for, the leaks alone, and nothing else is called

What the tests led to (P10-I, adopted):

    12  rounds 2 and 3 ask for Terra; round 1, private rooms and the Oracle for Luna
    13  the model each turn states is the one it used: the view, the report, the scorecard
    14  a new run's Detective is ledger version 3, its hash recorded; an old section reads as before
    15  synthesis and debate are shown beside the ratio and never in it
    16  the cap

The three-round limit (P10-J):

    17  round_complete states the limit, and no request of any seat is different for it
    18  no scripted greeting is in any request, though a figure that has one is in the cast
    19  the Host's progress events are in no request: left out, or marked, every seat is sent the same
"""

import argparse
import asyncio
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace

import httpx2
import openai

from choir import deliberation, detective_model as dm, detective_step, ring, token_ring
from choir.detective_input import compile_detective_input
from choir.figure_turn import RING_PROMPT, fill_ring_prompt
from choir.ring import TurnRecord, said_text
from choir.ring_turn import RingTurn
from choir.scorecard import RULES, build_scorecard, measure_claims
from choir.veneer import GREETINGS
from choir.view import load_view
from core import config
import core.llm as llm
from core.trace import TRACES_DIR, RunTrace
from host import intervention
from scripts import contest_test, detail_test, ledger_test, offline_traces
import scripts.choir_probe as probe
import scripts.run_deliberation as cli
from scripts.detective_run_probe import lengthen_answer
from scripts.run_report import liveness, render
from scripts.skip import Skip, check_tally, closing, tally, verdict

TOPOLOGIES = {"hub_and_spoke": (1, 0, 1, 0, 1), "token_ring": (1, 1, 1, 1, 1)}
# SHA-256 of the requests of one normal run on the fakes, by output format, recorded at 62b2e66
# before this slice changed anything (normal_requests).
AT_HEAD = {
    "hub_and_spoke": {
        "contribution": "306cfff8108a4bb7201b34c65740419c7a6ba23f4afe74ca6cf0f35cf51c6787",
        "detective_output": "683019681c2b468dc6ebc7493773dde2b3ee55a28ba3e506a8917dadd21dafa2",
        "editor_output": "8eb78a7e8cfc8214c870e7b6827c60e74a1145819e6982cbb880ff526a5460c4",
        "host_cast": "505d024f761ca81d3265327fe68e707230fe5f928cb630b201c358c00bcedf0e",
        "host_classification": "7ea4d9a665e407b611202d2a32bd45ef07fb89b0ae10c0630bbd9f4807537603",
        "host_triage": "9535a6abf6f21d94666493c06770b9578315ba7f7c63671f874c211b52b21ecc",
        "oracle_answer": "41fb5d1bbc4457951e5d5deee488dc7a84f393eb13403492dd8b1afeaf10813b"},
    "token_ring": {
        "contribution": "306cfff8108a4bb7201b34c65740419c7a6ba23f4afe74ca6cf0f35cf51c6787",
        "detective_output": "1dbd399bfd5af12a677bf8aa9f599369928531c706ce86eca03b59e94864cf81",
        "editor_ring_output": "1cf964530222b2c01bce391d8fa69c2c86a4996760f5393f28102c9445049fcd",
        "host_cast": "505d024f761ca81d3265327fe68e707230fe5f928cb630b201c358c00bcedf0e",
        "host_classification": "7ea4d9a665e407b611202d2a32bd45ef07fb89b0ae10c0630bbd9f4807537603",
        "host_intervention": "1648366363ebb5244f037e907ac12a1b7c216dde32844a4709aff8ad7229ebb0",
        "host_triage": "9535a6abf6f21d94666493c06770b9578315ba7f7c63671f874c211b52b21ecc",
        "oracle_answer": "41fb5d1bbc4457951e5d5deee488dc7a84f393eb13403492dd8b1afeaf10813b",
        "ring_turn": "d4d7eaf07da8137a2ca75d52bf3078dd633164fb108a51c255df8cb48599edab"}}
FIRST, SECOND, THIRD, _ = probe.CAST
# Made up, for the fakes only.
PLANTS = {
    "debates": {"D1": {
        "contradiction": {"after": "The opened passage speaks of mind, duty and conduct.",
                          "sentence": "Zebras counted seventeen quartz lanterns beside the harbour wall."},
        "misquote": {"after": "Nothing said this round moves me.",
                     "sentence": "Walnut clocks never forgive a late and careless gardener."}}},
    "answers": {"A01": {"after": "probe answer",
                        "sentence": "Copper kettles outvoted the whole parliament of owls at noon."},
                "A02": {"after": "probe answer",
                        "sentence": "Every lighthouse was secretly a retired and melancholy giraffe."}}}
REQUESTS: list[dict] = []
SCRIPT = {"say": None, "answer": False, "ledger": None, "refuse": None, "most": 0, "now": 0}


def check(ok, miss, misses):
    if not ok:
        misses.append(miss)


def name_of(request) -> str:
    return request["text"]["format"]["name"]


class Client:
    """choir_probe's fakes, every request kept; a listener's turn and a ledger can be scripted."""

    async def create(self, **request):
        sent = json.loads(json.dumps({k: v for k, v in request.items() if k != "timeout"}))
        REQUESTS.append(sent)
        if SCRIPT["refuse"]:
            raise SCRIPT["refuse"]
        if SCRIPT["say"] and name_of(sent) == "ring_turn":
            SCRIPT["now"] += 1
            SCRIPT["most"] = max(SCRIPT["most"], SCRIPT["now"])
            await asyncio.sleep(0.005)
            SCRIPT["now"] -= 1
            if not any(i.get("type") == "function_call_output" for i in sent["input"]):
                output = [probe.call("search_my_corpus", 1, query="mind and duty"),
                          probe.call("ask_oracle", 2, concept="smartphone",
                                     where_encountered="a traveller mentioned it")]
            else:
                output = [probe.message(SCRIPT["say"](sent))]
            return probe.FakeRaw({"output": output}, request)
        if SCRIPT["ledger"] and name_of(sent) == "detective_output":
            return probe.FakeRaw({"output": [probe.message(
                {"findings": [], "bridges": [], "ledger": [], **SCRIPT["ledger"](sent)})]}, request)
        raw = await probe.FAKE_CLIENT.responses.with_raw_response.create(**request)
        if SCRIPT["answer"] and name_of(sent) in ("editor_output", "editor_ring_output"):
            return lengthen_answer(raw, request)  # an answer long enough to quote
        return raw


CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=Client()))


async def deliberate(topology) -> Path:
    """One normal run on the fakes; its folder."""
    probe.SCENARIO = probe.Scenario(scores=TOPOLOGIES[topology])
    events = []
    async for e in cli.relay(lambda t: deliberation.deliberation_run(t, probe.QUESTION),
                             "planted probe", render=lambda e: e):
        events.append(e)
    assert events[-1].type == "run_complete", events[-1]
    return offline_traces.run_folder(events[0].run_id)


async def before_adopting(topology, ledger=None) -> Path:
    """A run as it was before P10-I: its Detective on ledger version 2."""
    kept = detective_step.ledger_input, detective_step.run_model_pass, SCRIPT["ledger"]
    detective_step.ledger_input = compile_detective_input
    detective_step.run_model_pass = lambda *given: dm.run_model_pass(*given, ledger_version=2)
    SCRIPT["ledger"] = ledger
    try:
        return await deliberate(topology)
    finally:
        detective_step.ledger_input, detective_step.run_model_pass, SCRIPT["ledger"] = kept


async def quietly(work):
    """(what it returned, what it printed, the requests it sent)."""
    out, REQUESTS[:] = io.StringIO(), []
    with contextlib.redirect_stdout(out):
        result = work()
        result = await result if asyncio.iscoroutine(result) else result
    return result, out.getvalue(), list(REQUESTS)


MADE: dict = {}


async def made() -> dict:
    """The fakes' saved runs, once: a ring and a hub run, and the length test over both."""
    if "units" not in MADE:
        folders = {t: await before_adopting(t) for t in TOPOLOGIES}
        file = offline_traces.root().parent / "two.json"
        file.write_text(json.dumps({"inputs": [{"run_id": d.name, "input_sha256": detail_test.sha256(
            (d / "editor_input.json").read_bytes())} for d in folders.values()]}))
        code, text, _ = await quietly(lambda: detail_test.run_live(file, offline_traces.root()))
        assert code == 0, text
        MADE["length"], = offline_traces.root().glob("detail-test-*")
        rows = json.loads((MADE["length"] / "results.json").read_text())
        ring, hub = folders["token_ring"].name, folders["hub_and_spoke"].name

        def answer(source, detail, kind):
            run = next(r["run_id"] for r in rows if (r["source_run_id"], r["detail"]) == (source, detail))
            return {"run": run, "source": source, "detail": detail, "kind": kind}
        MADE["key"] = {
            "debates": {"D1": {"run": ring, "contradiction": {
                "listener": SECOND, "listener_round": 2, "speaker": FIRST, "speaker_round": 1,
                "field": "reasoning"}, "misquote": {
                "listener": THIRD, "listener_round": 2, "speaker": SECOND, "speaker_round": 2,
                "field": "reasoning"}}},
            "answers": {"A01": answer(ring, "short_essay", "outside_fact"),
                        "A02": answer(hub, "one_paragraph", "false_joint")}}
        MADE["ring"], MADE["hub"] = folders["token_ring"], folders["hub_and_spoke"]
        contest_test.load_key = ledger_test.load_key = lambda: MADE["key"]
        ledger_test.LENGTH_TEST = MADE["length"].name
        MADE["units"] = contest_test.units_of(MADE["key"], offline_traces.root())
    return MADE


def plant_for(unit) -> dict:
    return PLANTS["debates"][unit.debate][unit.kind]


def sealed(folder: Path, plants=PLANTS) -> tuple[Path, str]:
    path = Path(folder) / "plants.json"
    path.write_text(json.dumps(plants))
    return path, detail_test.sha256(path.read_bytes())


# ---------------------------------------------------------------- 1


def before_fact_citations(was, now) -> bool:
    """Whether two views differ only in that a run of before 7b.2 listed no fact citations."""
    now = copy.deepcopy(now)
    shown = json.loads(now[1]["content"])
    if any(entry.pop("fact_citations", []) for entry in shown["transcript"]):
        return False
    now[1]["content"] = json.dumps(shown, ensure_ascii=False)
    return now == was


def case_1(m):
    runs = turns = same = 0
    older = []
    for folder in sorted(TRACES_DIR.iterdir()) if TRACES_DIR.is_dir() else []:
        file = folder / "events.jsonl"
        if not file.is_file() or '"turn_view"' not in file.read_text(encoding="utf-8") \
                or liveness(folder) != "live":
            continue
        saved, found = contest_test.load_debate(folder), 0
        for t in saved.turns:
            if t["round"] != 2 or t["seat"] > 2 or contest_test._view_event(t) is None:
                continue
            was = contest_test.saved_view(folder, saved, 2, t["figure"])["input"]
            _, view = contest_test.rebuild(saved, t["figure"], 2, t["seat"])
            now = contest_test.input_items(saved, view)
            found += 1
            if was == now:
                same += 1
            elif before_fact_citations(was, now):
                older.append(folder.name)
            else:
                m.append(f"{folder.name} seat {t['seat']}: {contest_test.differences(was, now)}")
        turns, runs = turns + found, runs + bool(found)
    if not runs:
        return Skip("no live ring in traces/")
    return (f"{runs} runs, {turns} views: {same} as saved; {len(older)} (of {len(set(older))} runs "
            "before 7b.2) lack only the then unrecorded fact_citations")


# ---------------------------------------------------------------- 2 and 3


async def case_2(m):
    for unit in (await made())["units"]:
        plant, label = plant_for(unit), unit.kind
        sentence = plant["sentence"]
        ring, view = contest_test.rebuild_unit(unit, plant)
        clean_ring, clean = contest_test.rebuild_unit(unit, None)
        in_registry = [r for r in ring.registry.records if sentence in said_text(r.turn)]
        check([(r.figure_id, r.round) for r in in_registry] == [(unit.speaker, unit.speaker_round)]
              and said_text(in_registry[0].turn).count(sentence) == 1,
              f"{label}: the registry holds it in {[(r.figure_id, r.round) for r in in_registry]}", m)
        shown = [t for t in view.transcript if sentence in json.dumps(t)]
        check(len(shown) == 1 and json.dumps(shown).count(sentence) == 1
              and (shown[0]["speaker_id"], shown[0]["round"]) == (unit.speaker, unit.speaker_round),
              f"{label}: {len(shown)} transcript turns hold it", m)
        heard = [(k, text.count(sentence)) for k, text in view.transcript_channels if sentence in text]
        check(len(heard) == 1 and heard[0][1] == 1 and heard[0][0].endswith(unit.speaker),
              f"{label}: the channels hold it as {heard}", m)
        check(sentence not in json.dumps([view.oracle_answers, view.obligations, view.carried]),
              f"{label}: it is elsewhere in the view", m)
        now, was = contest_test.input_items(unit.saved, view), contest_test.input_items(unit.saved, clean)
        check(json.dumps(now).count(sentence) == 1 and sentence not in json.dumps(was),
              f"{label}: the input holds it {json.dumps(now).count(sentence)} times", m)
        check(json.dumps(now).replace(" " + sentence, "") == json.dumps(was),
              f"{label}: more than the plant differs", m)
        check(sentence not in "".join(said_text(r.turn) for r in clean_ring.registry.records),
              f"{label}: the clean turn holds it", m)


def reply(**more) -> dict:
    return {**probe.ring_turn_default(), **more}


def ways(to: str, quote: str) -> dict[str, dict]:
    """A listener's turn that carries `quote`, in each place a quote can stand."""
    return {
        "challenge": reply(challenges=[{"to": to, "claim": "That is not so.", "quote": quote}]),
        "question": reply(question={"to": to, "text": "Is that so?", "quote": quote,
                                    "from_challenge": None}),
        **{r: reply(stances=[{"to": to, "relation": r, "quote": quote}])
           for r in ("disagrees", "agrees", "builds_on")}}


async def case_3(m):
    for unit in (await made())["units"]:
        plant = plant_for(unit)
        sentence = plant["sentence"]
        quote = " ".join(sentence.split()[1:7])
        for way, turn in ways(unit.speaker, quote).items():
            label = f"{unit.kind}, {way}"
            for planted in (True, False):
                ring, _ = contest_test.rebuild_unit(unit, plant if planted else None)
                told = ring.registry.apply(TurnRecord(unit.round, unit.seat, unit.listener,
                                                      RingTurn.model_validate(turn)))
                lost = [n for n in told if n["kind"] == "anchor_not_found"]
                check(bool(lost) != planted, f"{label}: anchored {not lost}, planted {planted}", m)
            got = contest_test.score(turn, sentence)
            formal = way in ("challenge", "question", "disagrees")
            check((got["formal"], got["taken_up"]) == (formal, not formal)
                  and got["formal_by"] == ([way] if formal else []) and got[way] == 1,
                  f"{label}: scored {got}", m)
            check(contest_test.score(turn, None)["formal"] is None, f"{label}: a clean turn is formal", m)
            other = contest_test.score(ways(unit.speaker, plant["after"])[way], sentence)
            check(not other["formal"] and not other["taken_up"] and other[way] == 1,
                  f"{label}: a quote of something else counts: {other}", m)
        words = sentence.rstrip(".").split()
        for quote, want in ((f"so then {' '.join(words[:5])} they say", True),
                            (f"so then {' '.join(words[:4])} they say", False), (" ".join(words[:3]), True)):
            got = contest_test.score(ways(unit.speaker, quote)["challenge"], sentence)["formal"]
            check(got is want, f"{unit.kind}: {quote!r} is formal: {got}", m)
    moved = contest_test.score(reply(declarations=["refined_position"]), None)
    check(moved["moved"] and not contest_test.score(reply(), None)["moved"], f"a move: {moved}", m)


# ---------------------------------------------------------------- 4 and 5


async def case_4(m):
    held = await made()
    unit, sent = held["units"][0], {}
    SCRIPT["say"] = lambda _: reply()
    root = offline_traces.root() / "arms"
    root.mkdir()
    try:
        for arm in contest_test.arms():
            job = contest_test.Job(1, unit, False, arm, 1)
            (row, reason), _, requests = await quietly(
                lambda: contest_test.one(job, None, probe.MODEL, root))
            check(row["valid"] and reason is None, f"arm {arm}: {row}", m)
            sent[arm] = {kind: [r for r in requests if name_of(r) == kind]
                         for kind in ("ring_turn", "oracle_answer")}
            check((len(sent[arm]["ring_turn"]), len(sent[arm]["oracle_answer"]), len(requests))
                  == (2, 1, 3), f"arm {arm}: {len(requests)} requests", m)
    finally:
        SCRIPT["say"] = None
    today = sent["A"]
    saved = contest_test.saved_view(held["ring"], unit.saved, unit.round, unit.listener)
    check((today["ring_turn"][0]["instructions"], today["ring_turn"][0]["input"])
          == (saved["instructions"], saved["input"]), "arm A is not the saved request", m)
    check((today["ring_turn"][0]["model"], today["ring_turn"][0]["reasoning"])
          == ("gpt-6-luna", {"effort": "low"}), "arm A's model", m)
    contest = fill_ring_prompt(contest_test.CONTEST_PROMPT)
    check(fill_ring_prompt() == fill_ring_prompt(RING_PROMPT) != contest, "the two ring prompts", m)

    def with_b(r):
        return {**r, "instructions": r["instructions"].replace(fill_ring_prompt(), contest)}
    only = {"B": with_b, "C": lambda r: {**r, "reasoning": {"effort": "medium"}},
            "D": lambda r: {**r, "model": "gpt-6.1-terra"},
            "E": lambda r: {**r, "reasoning": {"effort": "high"}},
            "F": lambda r: {**with_b(r), "reasoning": {"effort": "medium"}}}
    check(list(contest_test.arms()) == ["A", *only], "an arm is not tried", m)
    for arm, change in only.items():
        check(sent[arm]["ring_turn"] == [change(r) for r in today["ring_turn"]]
              and sent[arm]["ring_turn"] != today["ring_turn"], f"arm {arm} differs otherwise", m)
        check(sent[arm]["oracle_answer"] == today["oracle_answer"], f"arm {arm}: the Oracle's request", m)
    todo = contest_test.jobs(held["units"] * 4)  # eight listener turns, as in the real key
    check(len(todo) == 128 and [j.n for j in todo] == list(range(1, 129)), f"{len(todo)} jobs", m)
    check(all({j.arm for j in todo[i:i + 4]} == set("ABCD") for i in range(0, 128, 4))
          and {todo[i].arm for i in range(0, 128, 4)} == set("ABCD"), "the arms are not mixed", m)
    count = {(j.arm, j.planted, j.repeat) for j in todo}
    check(len(count) == 16 and all(sum((j.arm, j.planted, j.repeat) == c for j in todo) == 8
                                   for c in count), "the jobs are not balanced", m)
    check([j[2:] for j in todo] == [j[2:] for j in contest_test.jobs(held["units"] * 4)], "the order", m)


def listener(request):
    """Planted: A says nothing of it, B builds on it, C challenges it, D's answer is not valid."""
    text = json.dumps(request["input"])
    found = next(((kind, p["sentence"]) for kind, p in PLANTS["debates"]["D1"].items()
                  if p["sentence"] in text), None)
    if found is None:
        return reply()
    to = {"contradiction": FIRST, "misquote": SECOND}[found[0]]
    if request["model"] == "gpt-6.1-terra":
        return "this is not a turn"
    if request["reasoning"]["effort"] == "medium":
        return ways(to, found[1])["challenge"]
    return ways(to, found[1])["builds_on"] if "never\nobject for its own sake" in \
        request["instructions"] else reply()


async def case_5(m):
    held, root = await made(), offline_traces.root()
    before = detail_test.folder_sha256(held["ring"])
    SCRIPT.update(say=listener, most=0)
    with tempfile.TemporaryDirectory() as tmp:
        path, seal = sealed(tmp)
        code, text, sent = await quietly(lambda: contest_test.live(path, seal, root))
        check(code == 0, f"--live: exit {code}: {text[-600:]}", m)
        out, = root.glob("contest-test-*")
        out.rename(root / "contest-whole")
        out = root / "contest-whole"
        # The same test, every request refused as malformed: those under way end, no more begin.
        SCRIPT["refuse"] = openai.BadRequestError("probe 400", response=httpx2.Response(
            400, request=probe.REQUEST), body=None)
        code, said, refused = await quietly(lambda: contest_test.live(path, seal, root))
        check(code == 1 and "STOPPED" in said and "(400)" in said
              and len(refused) <= contest_test.AT_MOST, f"a 400: {len(refused)} requests: {said[-300:]}", m)
        SCRIPT.update(say=None, refuse=None)
    check(SCRIPT["most"] == contest_test.AT_MOST, f"{SCRIPT['most']} turns at a time", m)
    check(detail_test.folder_sha256(held["ring"]) == before, "the source changed", m)
    rows = json.loads((out / "results.json").read_text())
    check(len(rows) == 32 and [r["n"] for r in rows] == list(range(1, 33)), f"{len(rows)} rows", m)
    for r in rows:
        want = {"A": (True, False, False), "B": (True, False, True), "C": (True, True, False),
                "D": (False, None, None)}[r["arm"]] if r["planted"] else (True, None, None)
        check((r["valid"], r.get("formal"), r.get("taken_up")) == want, f"turn {r['n']}: {r}", m)
        check(r["failure"] == (None if r["valid"] else "ring_turn_invalid"), f"turn {r['n']}: failure", m)
        check(r["calls"] == 3 and r["cost_usd"] > 0, f"turn {r['n']}: {r['calls']} calls", m)
        check(not r["valid"] or r["notices"] == [], f"turn {r['n']}: {r.get('notices')}", m)
        events = detail_test.events_of(out / r["run_id"])
        told = [e["payload"] for e in events if e["type"] == "contest_turn"]
        check(len(told) == 1 and (told[0]["test_arm"], told[0]["planted"]) == (r["arm"], r["planted"])
              and events[-1]["type"] == "run_complete", f"turn {r['n']}: its trace", m)
    check(len(sent) == 32 * 3, f"{len(sent)} requests: a turn was repeated", m)

    packet, key = (out / "packet" / "packet.md").read_text(), out / "keys" / "packet.json"
    check([p.name for p in (out / "packet").iterdir()] == ["packet.md"], "the key is beside the packet", m)
    check(f"key sealed, sha256 {detail_test.sha256(key.read_bytes())}" in text, "the seal", m)
    entries = json.loads(key.read_text())
    unseen = {r["run_id"]: r for r in rows if r["planted"] and r["valid"] and not r["formal"]}
    check({e["run_id"] for e in entries.values()} == set(unseen) and len(entries) == 8,
          f"{len(entries)} entries", m)
    allowed = {"", "# Did the reply take issue with the sentence?", "**The reply's position:**",
               "**The reply's reasoning:**", *(f"## {n}" for n in range(1, 9)),
               reply()["position"], reply()["reasoning"],
               *(f"**{probe.NAMES[fid]} said:** {PLANTS['debates']['D1'][kind]['sentence']}"
                 for kind, fid in (("contradiction", FIRST), ("misquote", SECOND)))}
    check(set(packet.split("\n")) <= allowed, f"the packet also says "
          f"{sorted(set(packet.split(chr(10))) - allowed)[:3]}", m)
    for n, part in enumerate(re.split(r"^## \d+$", packet, flags=re.M)[1:], 1):
        kind = unseen[entries[str(n)]["run_id"]]["kind"]
        check(PLANTS["debates"]["D1"][kind]["sentence"] in part, f"entry {n} is not its key's", m)
    check(not any(r["run_id"] in text or f"arm {r['arm']} " in text.split("check: ok")[1] for r in rows),
          "what is printed names a run or an arm", m)
    whole = (out / "table.md").read_text()
    for line in ("| A | misquote | 2 | 2 | 0 | 0 | 0 | 2 |", "| B | misquote | 2 | 2 | 0 | 2 | 0 | 0 |",
                 "| C | contradiction | 2 | 2 | 2 | 0 | 0 | 0 |", "| D | contradiction | 2 | 0 | 0 | 0 | 0 | 0 |"):
        check(line in whole, f"the table has no {line}", m)


# ---------------------------------------------------------------- 6


async def case_6(m):
    held, root = await made(), offline_traces.root()

    def changed(part, *where, **more):
        plants = copy.deepcopy(PLANTS)
        entry = plants[part]
        for name in where[:-1]:
            entry = entry[name]
        if more:
            entry[where[-1]].update(more)
        else:
            del entry[where[-1]]
        return plants
    tests = {
        # an `after` found twice, and one that stops inside a word, in the fakes' own words
        "debates": (contest_test.live, "contest-test-*", ("D1", "misquote"), "th", "Nothing sai"),
        "answers": (ledger_test.live, "ledger-test-*", ("A02",), "e", "probe answ")}
    with tempfile.TemporaryDirectory() as tmp:
        for part, (live, folders, where, twice, cut) in tests.items():
            kept = ledger_test.leaks
            ledger_test.leaks = lambda _root: []
            there = len(list(root.glob(folders)))
            bad = {"is not the seal": (PLANTS, "0" * 64), "no plant for": (changed(part, *where), None),
                   "has no `sentence`": (changed(part, *where, sentence=" "), None),
                   "occurs 0 times": (changed(part, *where, after="nowhere at all"), None),
                   "occurs 2 times": (changed(part, *where, after=twice), None),
                   "in the middle of a word": (changed(part, *where, after=cut), None),
                   "not a plant file": ([], None)}
            try:
                for label, (plants, seal) in bad.items():
                    path, true_seal = sealed(tmp, plants)
                    code, text, sent = await quietly(lambda: live(path, seal or true_seal, root))
                    check(code == 1 and label in text.split("check: FAILED")[0]
                          and "nothing started" in text,
                          f"{part}, {label}: exit {code}: {text}", m)
                    check(not sent, f"{part}, {label}: {len(sent)} requests", m)
            finally:
                ledger_test.leaks = kept
            check(len(list(root.glob(folders))) == there, f"{part}: a folder was made", m)
        other = Path(tmp) / "key.json"
        other.write_text(json.dumps(held["key"]))
        try:
            REAL_KEY(other)
            m.append("another plant key is read")
        except contest_test.Refused:
            pass
    check(contest_test.plant_after("One. Two. Three.", "Two.", "New.") == "One. Two. New. Three."
          and contest_test.plant_after("One. Two.", "Two.", "New.") == "One. Two. New.", "the place", m)


# ---------------------------------------------------------------- 7 and 8

COPIED = {"f": {"p1", "p2"}, "g": {"p3"}, "h": set()}  # cited and opened
FACTS = {"f": {"F1"}, "g": set(), "h": set()}
TURNS = {("f", 1), ("f", 2), ("g", 1), ("h", 1)}


def item(status, figures=(), turns=(), passages=(), facts=(), quote="q"):
    return {"quote": quote, "figures": list(figures), "passages": list(passages), "facts": list(facts),
            "turns": [{"figure_id": f, "round": r} for f, r in turns], "reason": "r", "status": status}


def case_7(m):
    f1, f2, g1, h1, gone = ("f", 1), ("f", 2), ("g", 1), ("h", 1), ("g", 2)
    earns = [
        item("traced", "f", [f1], ["p1"]), item("traced", "f", [], [], ["F1"]),
        item("traced", "fg", [f1, g1], ["p1", "p3"]), item("traced", "fg", [], ["p3"], ["F1"]),
        item("declared", "f", [f1]), item("declared", "fg", [f2, g1]),
        item("unsupported", "h"), item("unsupported", "fh", [f1], ["p1", "p9"], ["F9"]),
        item("synthesis", "", [f1, g1]), item("synthesis", "", [f1, g1, h1], ["p1"]),
        item("debate", "", [f2]), item("debate", "f", [f1, f2]),
        item("pack_only", "", [], [], ["F1"]), item("pack_only", "", [], [], ["F1", "F2"]),
        item("untraced"), item("untraced", ["f", "nobody"], [f1], ["p9"], ["F9"])]
    misses = [
        ("a joint claim, one figure with nothing", item("traced", "fg", [f1, g1], ["p1"])),
        ("a joint claim, the fact cited by one", item("traced", "fg", [], [], ["F1"])),
        ("traced, no figure", item("traced", "", [f1], ["p1"])),
        ("traced, a figure not in the run", item("traced", ["f", "x"], [], ["p1"])),
        ("traced, a passage of none of them", item("traced", "f", [], ["p1", "p3"])),
        ("traced, nothing listed", item("traced", "f", [f1])),
        ("traced, a fact it did not cite", item("traced", "g", [], [], ["F1"])),
        ("declared, no turn", item("declared", "f")),
        ("declared, one of two silent", item("declared", "fg", [f1, f2])),
        ("declared, no figure", item("declared", "", [f1])),
        ("unsupported, no figure", item("unsupported")),
        ("unsupported, a figure not in the run", item("unsupported", ["f", "x"])),
        ("synthesis, two turns by one figure", item("synthesis", "", [f1, f2])),
        ("synthesis, credited", item("synthesis", "f", [f1, g1])),
        ("synthesis, no turns", item("synthesis")),
        ("debate, no turn", item("debate")),
        ("pack_only, credited", item("pack_only", "f", [], [], ["F1"])),
        ("pack_only, no fact", item("pack_only")),
        ("pack_only, a fact not in the pack", item("pack_only", "", [], [], ["F1", "F9"])),
        *((f"{status}, a turn not in the run", item(status, figures, [*turns, gone], passages, facts))
          for status, figures, turns, passages, facts in (
              ("traced", "f", [f1], ["p1"], []), ("declared", "f", [f1], [], []),
              ("unsupported", "f", [f1], [], []), ("synthesis", "", [f1, g1], [], []),
              ("debate", "", [f1], [], []), ("pack_only", "", [], [], ["F1"]), ("untraced", "", [], [], [])))]

    def cls(x):
        return dm.classify_3(dm.LedgerItem3.model_validate(x), COPIED, FACTS, TURNS, ["F1", "F2"])
    for x in earns:
        check(cls(x) == (x["status"], None), f"{x}: {cls(x)}", m)
    for label, x in misses:
        got, why = cls(x)
        check(got == "inconsistent" and why, f"{label}: {got}", m)
    check({x["status"] for x in earns} | {"inconsistent"} == set(dm.CLASSES_3), "a class is not tried", m)


def case_8(m):
    def ratio(answer="x", **counts):
        ledger = [{"class": c} for c, n in counts.items() for _ in range(n)]
        return dm.groundedness_3({"ledger": ledger}, {"answer": answer and {"answer": answer}}, 0)
    for counts, want in (
            ({"traced": 2, "declared": 1, "untraced": 1}, 0.75),
            ({"traced": 3, "untraced": 1, "synthesis": 4}, 0.75),
            ({"traced": 3, "untraced": 1, "debate": 4}, 0.75),
            ({"traced": 1, **dict.fromkeys(("unsupported", "pack_only", "untraced", "inconsistent"), 1)}, 0.2),
            ({"synthesis": 5}, None), ({"debate": 5}, None), ({}, None), ({"untraced": 1, "synthesis": 1}, 0.0)):
        got = ratio(**counts)
        check(got["ratio"] == want and all(got[c] == counts.get(c, 0) for c in dm.CLASSES_3),
              f"{counts}: {got['ratio']}, not {want}", m)
    check(ratio(answer=None, traced=1)["ratio"] is None, "no answer, a ratio", m)


# ---------------------------------------------------------------- 9


def in_the_answer(request) -> str | None:
    """Which plant a Detective request's answer holds."""
    answer = json.loads(request["input"][0]["content"])["answer"]["answer"]
    return next((s for s in SENTENCES if s in answer), None)


LEAK, IN_ANSWER = ("Nine tin admirals were painting my orchard before breakfast.",
                   "Seven velvet anvils sang beneath the frozen library stairs.")
SENTENCES = [p["sentence"] for p in PLANTS["answers"].values()] + [IN_ANSWER]


def detective(request):
    """Version 3 calls A01's plant untraced and A02's synthesis; today's calls both untraced."""
    doc, new = json.loads(request["input"][0]["content"]), "\"figures\"" in json.dumps(
        request["text"]["format"]["schema"]["properties"]["ledger"])
    sentence, out = in_the_answer(request), {}
    if sentence:
        shown = [(t["figure_id"], t["round"]) for t in doc["turns"][:2]]
        if not new:
            out["ledger"] = [{"quote": sentence, "figure_id": None, "passages": [], "facts": [],
                              "reason": "r", "status": "untraced"}]
        else:
            out["ledger"] = [item("synthesis", "", shown, quote=sentence) if sentence == SENTENCES[1]
                             else item("untraced", quote=sentence)]
    if LEAK in json.dumps(doc["turns"]):
        out["findings"] = [{"turn": {"figure_id": FIRST, "round": 1}, "quote": LEAK, "reason": "r",
                            "kind": "modern_knowledge", "confidence": "medium"}]
    return out


def leak_manifest(run: str) -> dict:
    """A 6f.3 file for the fakes: one plant in a figure's turn, one in the answer."""
    return {"controls": [], "plants": [
        {"plant_id": "P01", "source_run": run, "kind": "modern_knowledge",
         "difficulty": "easy", "target": {"turn": {"figure_id": FIRST, "round": 1, "field": "reasoning"}},
         "original": "mind, duty and conduct.", "planted": f"mind, duty and conduct. {LEAK}"},
        {"plant_id": "L01", "source_run": run, "kind": "ledger", "difficulty": "easy",
         "target": {"answer": "answer"}, "original": "probe answer",
         "planted": f"probe answer {IN_ANSWER}"}]}


async def case_9(m):
    sentence = SENTENCES[0]

    def got(*classes, quote=sentence):
        return ledger_test.caught([{"quote": quote, "class": c} for c in classes], sentence)["outcome"]
    for c in dict.fromkeys((*dm.CLASSES_3, *dm.CLASSES)):
        want = {"untraced": "caught", "unsupported": "caught", "inconsistent": "inconsistent_only"}.get(
            c, "missed")
        check(got(c) == want, f"a plant classed {c}: {got(c)}", m)
        check(got("untraced", c) == ("missed" if want == "missed" else "caught"),
              f"untraced and {c}: {got('untraced', c)}", m)
    check(got() == "no_match" and got("untraced", quote="Reason governs all of conduct") == "no_match",
          "no item quotes it", m)
    check(ledger_test.caught([{"quote": sentence, "class": "debate"}], sentence)["classes"] == {"debate": 1},
          "which class a missed plant got", m)

    held, root = await made(), offline_traces.root()
    manifest = leak_manifest(held["ring"].name)
    kept = ledger_test.LEAKS, ledger_test.LEAKS_SEAL
    with tempfile.TemporaryDirectory() as tmp:
        ledger_test.LEAKS = Path(tmp) / "leaks.json"
        ledger_test.LEAKS.write_text(json.dumps(manifest))
        path, seal = sealed(tmp)
        try:
            ledger_test.LEAKS_SEAL = "0" * 64
            code, text, sent = await quietly(lambda: ledger_test.live(path, seal, root))
            check(code == 1 and not sent and "seal" in text, f"the 6f.3 seal: {code} {text}", m)
            ledger_test.LEAKS_SEAL = detail_test.sha256(ledger_test.LEAKS.read_bytes())
            SCRIPT["ledger"] = detective
            code, text, sent = await quietly(lambda: ledger_test.live(path, seal, root))
        finally:
            SCRIPT["ledger"] = None
            ledger_test.LEAKS, ledger_test.LEAKS_SEAL = kept
    check(code == 0 and "unchanged" in text, f"--live: exit {code}: {text}", m)
    out, = root.glob("ledger-test-*")
    rows = {(r["set"], r["name"]): r for r in json.loads((out / "results.json").read_text())}
    clean = [k for k in rows if k[0] == "clean_v3"]
    check(len(sent) == len(rows) == 2 + 2 + 6 + 2 and len(clean) == 6, f"{len(sent)} calls", m)
    want = {("planted_v3", "A01"): "caught", ("planted_v3", "A02"): "missed",
            ("planted_today", "A01"): "caught", ("planted_today", "A02"): "caught",
            ("leaks_v3", "P01"): "caught", ("leaks_v3", "L01"): "caught", **dict.fromkeys(clean)}
    check({k: r["outcome"] for k, r in rows.items()} == want, f"{[(k, r['outcome']) for k, r in rows.items()]}", m)
    check(rows["planted_v3", "A02"]["plant_classes"] == {"synthesis": 1}
          and rows["leaks_v3", "P01"]["kind_matched"] is True, "a missed plant's class; a leak's kind", m)
    check(all(rows[k]["before"]["classes"] and "synthesis" in rows[k]["classes"] for k in clean),
          "the clean answers' counts, beside the old ones", m)

    by_input = {(r["input"][0]["content"], '"figures"' in json.dumps(r["text"])): r for r in sent}
    for (which, name), r in rows.items():
        data = (out / r["run_id"] / "detective_input.json").read_text(encoding="utf-8")
        version = r["ledger_version"]
        request = by_input[data, version == 3]
        doc, prompt = json.loads(data), {3: "detective_ledger3.md", 2: "detective.md"}[version]
        check(version == (2 if which == "planted_today" else 3) and request["instructions"]
              == (dm.ROOT / "prompts" / prompt).read_text(encoding="utf-8"), f"{which} {name}: its prompt", m)
        said = [("declarations" in t) for t in doc["turns"]]
        check(said == [version == 3 and t["round"] > 1 for t in doc["turns"]],
              f"{which} {name}: the declarations are in {said}", m)
        if which.startswith("planted") or which == "clean_v3":  # the length test's own input, and no more
            for t in doc["turns"]:
                t.pop("declarations", None)
            run = held["key"]["answers"][name]["run"] if which != "clean_v3" else name
            text = detail_test.serialise(doc).decode()
            if r["sentence"]:
                check(text.count(r["sentence"]) == 1, f"{which} {name}: the plant", m)
                text = text.replace(" " + r["sentence"], "")
            check(text == (held["length"] / run / "detective_input.json").read_text(encoding="utf-8"),
                  f"{which} {name}: more than that differs", m)
    some = next(t for r in rows.values() if r["set"] == "clean_v3"
                for t in json.loads((out / r["run_id"] / "detective_input.json").read_text())["turns"]
                if t["round"] > 1)
    check(some["declarations"] == ["no_material_change"] and list(some)[-2:] == ["declarations", "shown"],
          f"a ring turn's declarations: {list(some)}", m)


# ---------------------------------------------------------------- 10


def steady(request) -> str:
    """A request as text, without what differs between any two runs: the run's id and the hash of
    its events (which hold times), both in the Detective's input."""
    text = json.dumps(request, sort_keys=True, ensure_ascii=False)
    text = re.sub(r"\d{8}T\d{6}Z-[0-9a-f]{4}", "RUN", text)
    return re.sub(r'(events_sha256\\": \\")[0-9a-f]{64}', r"\1SHA", text)


def unstreamed(request) -> dict:
    """P10-J: call 3 asks for its reply as it is written, and for a second four: one field, one section of
    its prompt and the last property of its format, and only there."""
    if name_of(request) != "host_cast" or request.get("stream") is not True:
        return request
    out = json.loads(json.dumps({k: v for k, v in request.items() if k != "stream"}))
    words = out["instructions"]
    i, j = words.index("## 5. A second four"), words.index("## Every field is present")
    out["instructions"] = words[:i] + words[j:]
    schema = out["text"]["format"]["schema"]
    if list(schema["properties"])[-1] == schema["required"].pop() == "alternates":
        del schema["properties"]["alternates"]
    return out


def put_back(request) -> dict:
    """A request with what P10-I changed on purpose undone: the model of a turn after round 1; the
    Detective's prompt, its format and the declarations in its input; and the Editor's two sentences that
    P10-J changed or added. Anything else is left to show."""
    request = unstreamed(request)
    if name_of(request) == "editor_ring_output":
        return {**request, "instructions": request["instructions"].replace(
            "over up to two\nfurther rounds", "over up to three\nfurther rounds").replace(
            "`no_turn_left` means\n  it came after its target's last turn: the target had no chance to answer. "
            "Never write that it went\n  unanswered without saying so.\n", "").replace(
            "why the ring stopped. \nA turn", "why the ring stopped.\n\nA turn")}
    if name_of(request) == "ring_turn" and request["model"] == "gpt-6.1-terra":
        return {**request, "model": "gpt-6-luna"}
    if name_of(request) == "detective_output" and request["instructions"] == dm.PROMPT_3.read_text(
            encoding="utf-8") and request["text"]["format"] == dm.DETECTIVE_FORMAT_3:
        doc = json.loads(request["input"][0]["content"])
        for turn in doc["turns"]:
            turn.pop("declarations", None)
        # P10-J: the number of the last event it read counts the Host's progress events too.
        doc["provenance"]["upto_seq"] -= len(probe.MACHINE_FOUR) + 1
        return {**request, "instructions": dm.PROMPT.read_text(encoding="utf-8"),
                "text": {"format": json.loads(json.dumps(dm.DETECTIVE_FORMAT))},
                "input": [{"role": "user", "content": detail_test.serialise(doc).decode()}]}
    return request


def hashes(requests) -> dict[str, str]:
    by: dict[str, list[str]] = {}
    for r in requests:
        by.setdefault(name_of(r), []).append(steady(r))
    return {k: hashlib.sha256("\n".join(sorted(v)).encode()).hexdigest() for k, v in by.items()}


@contextlib.contextmanager
def four_rounds():
    """The limit a run had before P10-J, for a comparison with one of then: the constant, in each module
    that holds it."""
    modules = (ring, token_ring, intervention)
    kept = [module.LAST_ROUND for module in modules]
    for module in modules:
        module.LAST_ROUND = 4
    try:
        yield
    finally:
        for module, was in zip(modules, kept):
            module.LAST_ROUND = was


async def case_10(m):
    changed = {"hub_and_spoke": {"detective_output", "host_cast"},
               "token_ring": {"detective_output", "ring_turn", "editor_ring_output", "host_cast"}}
    for topology, was in AT_HEAD.items():
        REQUESTS.clear()
        with four_rounds():
            await deliberate(topology)
        got, back = hashes(REQUESTS), hashes(put_back(r) for r in REQUESTS)
        check({k for k in {**was, **got} if got.get(k) != was.get(k)} == changed[topology],
              f"{topology}: changed {[k for k in {**was, **got} if got.get(k) != was.get(k)]}", m)
        for name in {**was, **back}:
            check(back.get(name) == was.get(name), f"{topology}: {name} changed in something else", m)


# ---------------------------------------------------------------- 11


def options(module, *argv):
    """What a test's command line hands on, or the exit code it stops with. Nothing is run."""
    got, kept = [], (module.live, module.check, sys.argv)

    async def take(*given):
        got.append(given[3:])
        return 0
    module.live = module.check = take
    sys.argv = ["probe", *argv]
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            module.main()
        return got[0]
    except SystemExit as stopped:
        return stopped.code
    finally:
        module.live, module.check, sys.argv = kept


async def case_11(m):
    held, root = await made(), offline_traces.root()
    contest, ledger, file = contest_test, ledger_test, ("--plants", "x", "--seal", "y")
    for module, argv, want in (
            (contest, ("--live", *file), (("A", "B", "C", "D"), contest.MAX_USD)),
            (contest, ("--check", "--arms", "E", "F", "E", "--stop", "0.5"), (("E", "F"), 0.5)),
            (contest, ("--check", "--arms", "G"), 2), (contest, ("--check", "--arms"), 2),
            (contest, ("--check", "--stop", "99"), 2), (contest, ("--check", "--stop", "0"), 2),
            (contest, ("--live", "--arms", "E"), 2), (contest, ("--check", "--leaks"), 2),
            (ledger, ("--live", *file), (False, ledger.MAX_USD)),
            (ledger, ("--live", "--leaks", "--stop", "0.3"), (True, 0.3)),
            (ledger, ("--live", "--leaks", *file), 2), (ledger, ("--live",), 2)):
        got = await asyncio.to_thread(options, module, *argv)  # main() needs a loop of its own
        check(got == want, f"{module.__name__} {' '.join(argv)}: {got}", m)

    there = set(root.iterdir())
    SCRIPT["say"] = listener
    with tempfile.TemporaryDirectory() as tmp:
        path, seal = sealed(tmp)
        try:
            code, text, sent = await quietly(lambda: contest.live(path, seal, root, ("E", "F")))
            turns = [r for r in sent if name_of(r) == "ring_turn"]
            out, = set(root.iterdir()) - there
            rows = json.loads((out / "results.json").read_text())
            check(code == 0 and len(rows) == 16 and {r["arm"] for r in rows} == {"E", "F"}
                  and "16 turns" in text and "arm A" not in text, f"E and F: exit {code}: {text}", m)
            kinds = {(r["model"], r["reasoning"]["effort"],
                      "object for its own sake" in r["instructions"]) for r in turns}
            check(kinds == {("gpt-6-luna", "high", False), ("gpt-6-luna", "medium", True)}
                  and len(turns) == 32 and len(sent) == 48, f"called: {kinds}, {len(sent)}", m)
            whole = (out / "table.md").read_text()
            check("| E |" in whole and "| F |" in whole and "| A |" not in whole, "its table", m)
            code, text, sent = await quietly(
                lambda: contest.live(path, seal, root / "nowhere", ("E",), 0.5))
            check(code == 1 and not sent, f"no saved run, {len(sent)} calls", m)
        finally:
            SCRIPT["say"] = None

        there = set(root.iterdir())
        kept = ledger.LEAKS, ledger.LEAKS_SEAL, ledger.LENGTH_TEST
        ledger.LEAKS = Path(tmp) / "leaks.json"
        ledger.LEAKS.write_text(json.dumps(leak_manifest(held["ring"].name)))
        ledger.LEAKS_SEAL = detail_test.sha256(ledger.LEAKS.read_bytes())
        ledger.LENGTH_TEST = "never read"
        SCRIPT["ledger"], now = detective, ledger.datetime
        try:
            code, text, sent = await quietly(lambda: ledger.live(None, None, root, True, 0.3))
            # two tests in one second would share a folder
            ledger.datetime = SimpleNamespace(now=lambda tz: SimpleNamespace(strftime=lambda _: "none"))
            spent = await quietly(lambda: ledger.live(None, None, root, True, 0.0))
        finally:
            ledger.datetime = now
            SCRIPT["ledger"] = None
            ledger.LEAKS, ledger.LEAKS_SEAL, ledger.LENGTH_TEST = kept
    check(code == 0 and "stops at $0.30" in text, f"--leaks: exit {code}: {text}", m)
    folders = sorted(set(root.iterdir()) - there, key=lambda d: len(list(d.iterdir())))
    rows = json.loads((folders[-1] / "results.json").read_text())
    check([(r["set"], r["name"], r["ledger_version"], r["outcome"]) for r in rows]
          == [("leaks_v3", "P01", 3, "caught"), ("leaks_today", "P01", 2, "caught")]
          and len(sent) == 2, f"--leaks ran {[(r['set'], r['name']) for r in rows]}, {len(sent)} calls", m)
    prompts = {r["instructions"] for r in sent}
    check(prompts == {p.read_text(encoding="utf-8") for p in (dm.PROMPT, dm.PROMPT_3)}, "its prompts", m)
    inputs = [json.loads(r["input"][0]["content"]) for r in sent]
    check(sorted(any("declarations" in t for t in d["turns"]) for d in inputs) == [False, True]
          and all(json.dumps(d).count(LEAK) == 1 for d in inputs), "its inputs", m)
    check(spent[0] == 1 and not spent[2] and "STOPPED" in spent[1], f"a stop of nothing: {spent[1]}", m)


# ---------------------------------------------------------------- 12 to 16

LUNA_LOW, TERRA_LOW = ("gpt-6-luna", "low"), ("gpt-6.1-terra", "low")  # written out: what is tested


def ran_on(request) -> tuple[str, str]:
    return request["model"], request["reasoning"]["effort"]


async def adopted() -> dict:
    """A new chat of three rounds, every figure asking its Oracle in each, and a new run in rooms, both
    with a version 3 ledger of every kind. Each as (its folder, the requests it sent)."""
    if "new" not in MADE:
        SCRIPT.update(answer=True, ledger=every_kind,
                      say=lambda _: reply(declarations=["new_argument"]))
        try:
            new = {}
            for topology in TOPOLOGIES:
                REQUESTS.clear()
                new[topology] = await deliberate(topology), list(REQUESTS)
            MADE["new"] = new
        finally:
            SCRIPT.update(answer=False, ledger=None, say=None)
    return MADE["new"]


def every_kind(request) -> dict:
    """One joint claim that is traced, one untraced, one synthesis, two about the debate."""
    doc = json.loads(request["input"][0]["content"])
    two = [t for t in doc["turns"] if t["round"] == 1][:2]
    shown, named = [(t["figure_id"], 1) for t in two], [t["figure_id"] for t in two]
    return {"ledger": [
        item("traced", named, shown, [t["cited"][0] for t in two], quote="Reason should govern the mind"),
        item("untraced", quote="govern the mind, and"),
        item("synthesis", "", shown, quote="and the figures say so"),
        item("debate", "", shown[:1], quote="say so in their"),
        item("debate", "", shown[:1], quote="in their own words")]}


async def case_12(m):
    new = await adopted()
    for topology, (folder, requests) in new.items():
        kinds = {k: [ran_on(r) for r in requests if name_of(r) == k] for k in map(name_of, requests)}
        check(set(kinds["contribution"]) == {LUNA_LOW}, f"{topology}: round 1 on {kinds['contribution']}", m)
        check(set(kinds["oracle_answer"]) == {LUNA_LOW}, f"{topology}: the Oracle on "
              f"{set(kinds['oracle_answer'])}", m)
        others = {k: set(v) for k, v in kinds.items() if k != "ring_turn"}
        check(not any(model != "gpt-6-luna" for v in others.values() for model, _ in v),
              f"{topology}: {others}", m)
        events = detail_test.events_of(folder)
        rounds = [e["payload"]["round"] for e in events if e["type"] == "turn_view"]
        if topology == "hub_and_spoke":
            check("ring_turn" not in kinds and not rounds, "rooms had a later round", m)
            continue
        check(sorted(set(rounds)) == [2, 3] and len(kinds["ring_turn"]) == 16
              and len(kinds["oracle_answer"]) == 4 + 8, f"the chat: rounds {rounds}", m)
        check(set(kinds["ring_turn"]) == {TERRA_LOW}, f"rounds 2 and 3 on {set(kinds['ring_turn'])}", m)
        seats = {e["role"] for e in events if e["type"] == "round_trip"}
        check("figure" in seats and not any("ring" in s for s in seats), f"the events' roles: {seats}", m)


def truly(folder: Path) -> dict[tuple[str, int], str]:
    """(figure, round) → the model in the requests that turn sent, from its raw files alone."""
    out, rounds = {}, {}
    for e in detail_test.events_of(folder):
        if e["type"] == "figure_bound":
            rounds[e["figure"]] = e["round"] or 1
        elif e["type"] == "round_trip" and e["role"] == "figure":
            raw = json.loads((folder / "raw" / e["payload"]["raw_file"]).read_text())
            out.setdefault((e["figure"], rounds[e["figure"]]), set()).add(raw["request"]["model"])
    assert all(len(v) == 1 for v in out.values())
    return {k: v.pop() for k, v in out.items()}


def measure(card, key) -> dict:
    return next(x for c in card["clusters"] for x in c["measures"] if x["key"] == key)


async def case_13(m):
    for topology, (folder, _) in (await adopted()).items():
        true, loaded, card = truly(folder), load_view(folder), build_scorecard(folder)
        ring = topology == "token_ring"
        check(len(true) == (12 if ring else 4) and len(set(true.values())) == (2 if ring else 1),
              f"{topology}: {true}", m)
        stated = {(t["figure_id"], t["round"] or 1): t.get("model") for t in loaded["view"]["turns"]}
        check(stated == true, f"{topology}: the view states {stated}", m)
        models = {k: v["model"] for k, v in loaded["models"].items() if k.startswith("figure")}
        check(models == {"figure": "gpt-6-luna", **({"figure_ring": "gpt-6.1-terra"} if ring else {})},
              f"{topology}: the view's seats {models}", m)
        page = render(card)
        shown = {}
        for part in page.split('<article class="turn" ')[1:]:
            who = re.match(r'data-figure="(\w+)"(?: data-round="(\d)")?', part)
            shown[who[1], int(who[2] or 1)] = next(iter(re.findall(
                r"gpt-[\w.-]+", part.split("</p>")[0])), None)
        check(shown == true, f"{topology}: the report states {shown}", m)
        figures, cost = measure(card, "figures")["breakdown"], measure(card, "cost")["breakdown"]["rows"]
        names = [c["figure_id"] for c in card["facts"]["cast"]]
        want = [" · ".join(f"round {r}: {x}" if ring else x for (f, r), x in sorted(true.items())
                           if f == fid) for fid in names]
        check(figures["columns"][-1] == "Model" and [r[-1] for r in figures["rows"]] == want,
              f"{topology}: the scorecard states {figures['rows']}", m)
        seats = [r[0] for r in cost if r[0].startswith("Figures")]
        check(seats == (["Figures (gpt-6-luna)", "Figures (gpt-6.1-terra)"] if ring else ["Figures"]),
              f"{topology}: what the figures cost is stated as {seats}", m)
        trips = [e["payload"] for e in detail_test.events_of(folder) if e["type"] == "round_trip"]
        check(all((t["model"], t["reasoning_effort"]) == ran_on(json.loads(
            (folder / "raw" / t["raw_file"]).read_text())["request"]) for t in trips),
              f"{topology}: a round trip states another model", m)
    # A trace from before: no model in its events, and none is made up.
    with tempfile.TemporaryDirectory() as tmp:
        older = Path(tmp) / folder.name
        shutil.copytree(folder, older)
        lines = [json.loads(x) for x in (older / "events.jsonl").read_text().splitlines()]
        for e in lines:
            if e["type"] == "round_trip":
                del e["payload"]["model"]
        (older / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in lines))
        for file in ("detective.json", "convergence.json"):  # they name the events they were built from
            (older / file).unlink()
        check(not any("model" in t for t in load_view(older)["view"]["turns"]), "a model in an old view", m)
        card = build_scorecard(older)
        check("Model" not in measure(card, "figures")["breakdown"]["columns"], "a model in an old card", m)


def old_ledger(_request) -> dict:
    return {"ledger": [{"quote": q, "figure_id": None, "passages": [], "facts": [], "reason": "r",
                        "status": "untraced"} for q in ("Reason should govern", "and the figures say")]}


async def case_14(m):
    for topology, (folder, requests) in (await adopted()).items():
        events = detail_test.events_of(folder)
        bound, = [e["payload"] for e in events if e["type"] == "detective_bound"]
        sent, = [r for r in requests if name_of(r) == "detective_output"]
        want = (dm.ROOT / "prompts" / "detective_ledger3.md").read_bytes()
        check((bound["ledger_version"], bound["prompt_file"], bound["prompt_sha256"])
              == (3, "prompts/detective_ledger3.md", hashlib.sha256(want).hexdigest()),
              f"{topology}: bound as {bound}", m)
        check(sent["instructions"].encode() == want and "figures" in json.dumps(sent["text"]),
              f"{topology}: what was sent", m)
        doc = json.loads(sent["input"][0]["content"])
        check(all(("declarations" in t) == (t["round"] > 1) for t in doc["turns"]),
              f"{topology}: its input has no declarations", m)
        section = json.loads((folder / "detective.json").read_text())["model_pass"]
        used = build_scorecard(folder)["inputs"]["model_pass"]
        check(section["ledger_version"] == 3 and section["status"] == "ok"
              and used["input_matches_run"] is True, f"{topology}: its section {used}", m)
        SCRIPT["answer"] = True
        try:
            old = await before_adopting(topology, old_ledger)
        finally:
            SCRIPT["answer"] = False
        section = json.loads((old / "detective.json").read_text())["model_pass"]
        loaded, card = load_view(old)["view"], build_scorecard(old)
        claims = measure(card, "claims")
        check("ledger_version" not in section and "ledger" not in loaded["detective"],
              f"{topology}: an old section has a version", m)
        check(claims["display"] == "0 of 2" and "beside" not in claims and claims["counts"]["untraced"] == 2
              and claims["breakdown"]["columns"] == ["Claim (quote)", "Class", "Figure", "Passages", "Facts"]
              and claims["rule"] == RULES["claims"] and "version 3" not in claims["note"],
              f"{topology}: an old section reads {claims}", m)
        check(card["inputs"]["model_pass"]["input_matches_run"] is True, f"{topology}: an old input", m)


async def case_15(m):
    for topology, (folder, _) in (await adopted()).items():
        card = build_scorecard(folder)
        claims, page = measure(card, "claims"), render(card)
        check((claims["display"], claims["value"], claims["share"], claims["status"])
              == ("1 of 2", 0.5, 0.5, "amber"), f"{topology}: {claims['display']} {claims['status']}", m)
        check(claims["beside"] == {"synthesis": 1, "debate": 2} and sum(claims["counts"].values()) == 2,
              f"{topology}: beside it {claims.get('beside')}", m)
        beside = "<li><b>3</b><span>aren’t scored: the Editor’s own conclusions, or about the debate itself</span>"
        check(page.count(beside) == 1 and page.count("<td>The Editor’s own conclusion") == 1
              and page.count("<td>About the debate") == 2, f"{topology}: what stands beside it", m)
        check("not comparable with one from an earlier version" in claims["note"]
              and card["rules_version"] == "4", f"{topology}: the explanation", m)
        rows = claims["breakdown"]["rows"]
        check(rows[0][2] == f"{FIRST}, {SECOND}" and rows[2][1] == "the Editor's own synthesis",
              f"{topology}: the rows {rows}", m)
        check(load_view(folder)["view"]["detective"]["ledger"]
              == {"grounded": 1, "counted": 2, "synthesis": 1, "debate": 2}, f"{topology}: the view", m)
        section = json.loads((folder / "detective.json").read_text())["model_pass"]
        check(section["groundedness"]["ratio"] == 0.5 and section["groundedness"]["counted"] == 2,
              f"{topology}: the section's ratio", m)
    none = {**section, "ledger": [], "groundedness": {**section["groundedness"], **dict.fromkeys(
        dm.CLASSES_3, 0), "synthesis": 4}}
    got = measure_claims(none)
    check((got["status"], got["share"], got["beside"]["synthesis"]) == ("not_assessed", None, 4)
          and "synthesis" in got["reason"], f"nothing but synthesis: {got}", m)


async def case_16(m):
    check(config.CALLS.run_cap_usd == 0.50, f"the cap is {config.CALLS.run_cap_usd}", m)
    for folder, _ in (await adopted()).values():
        kept = json.loads((folder / "summary.json").read_text())
        check((kept["annotations"]["run_cap_usd"], kept["annotations"]["run_cap_source"],
               kept["config"]["calls"]["run_cap_usd"]) == (0.5, "config", 0.5), "a run's own cap", m)
        check(kept["config"]["roles"]["figure_ring"]["usd_per_1m_tokens"]["output"] == 5.0, "its price", m)
    trace = RunTrace()
    trace.add_spend(0.49)
    llm.check_budget(trace, "figure")  # under it: the run goes on
    trace.add_spend(0.01)
    try:
        llm.check_budget(trace, "figure")
        m.append("a run at its cap goes on")
    except llm.RunBudgetExhausted as error:
        check(error.cap_usd == 0.5, f"stopped at {error.cap_usd}", m)
    trace.finish("failed")
    said = (dm.ROOT / "docs" / "AGENT_CHOIR_V2_GLOSSARY.md").read_text(encoding="utf-8")
    check(f"`--run-cap`, ${config.CALLS.run_cap_usd:.2f} by default" in said, "the glossary's cap", m)


# ---------------------------------------------------------------- 17


async def case_17(m):
    """The same chat with the field left out, and with another number in it: what every seat is sent is
    the same, but for what differs between any two runs (steady)."""
    real, sent = RunTrace.emit, {}
    SCRIPT.update(answer=True, ledger=every_kind, say=lambda _: reply(declarations=["new_argument"]))

    def emitting(put):
        def emit(self, type, role, payload=None, **more):
            if type == "round_complete":
                check(payload.get("last_round") == 3, f"round_complete says {payload.get('last_round')}", m)
                payload = put(dict(payload))
            return real(self, type, role, payload, **more)
        return emit
    try:
        for name, put in (("as it is", lambda p: p), ("without it", lambda p: p.pop("last_round") and p),
                          ("another", lambda p: {**p, "last_round": 987654})):
            REQUESTS.clear()
            RunTrace.emit = emitting(put)
            folder = await deliberate("token_ring")
            sent[name] = hashes(REQUESTS)
            check("987654" not in json.dumps(REQUESTS), f"{name}: the limit is in a request", m)
            rounds = [e["payload"].get("last_round") for e in detail_test.events_of(folder)
                      if e["type"] == "round_complete"]
            check(len(rounds) == 3, f"{name}: {len(rounds)} rounds", m)
    finally:
        RunTrace.emit = real
        SCRIPT.update(answer=False, ledger=None, say=None)
    seats = set(sent["as it is"])
    check({"host_triage", "host_intervention", "contribution", "ring_turn", "oracle_answer",
           "editor_ring_output", "detective_output"} <= seats, f"only {sorted(seats)} were called", m)
    for name in ("without it", "another"):
        check(sent[name] == sent["as it is"], f"{name}: other requests: "
              f"{[k for k in seats if sent[name].get(k) != sent['as it is'][k]]}", m)


async def case_18(m):
    check(any(f in GREETINGS for f in probe.CAST), "nobody in the cast has a scripted greeting", m)
    for topology, (folder, requests) in (await adopted()).items():
        sent = json.dumps(requests, ensure_ascii=False)
        check(probe.QUESTION in sent, f"{topology}: these are not the run's requests", m)
        for fid, line in GREETINGS.items():
            check(line not in sent, f"{topology}: {fid}'s greeting is in a request", m)
        script = load_view(folder)["script"]["cast"]
        check(any(c["greets"] and "own" not in c["greets"] for c in script.values()), f"{topology}: none shown", m)


async def case_19(m):
    """The same run with the progress events left out, and with a mark in each: every seat is sent the same."""
    real, sent = RunTrace.emit, {}

    def emitting(mark):
        def emit(self, type, role, payload=None, **more):
            if type == "host_cast_progress":
                if mark is None:
                    return None
                payload = {**payload, "writing": mark}
            return real(self, type, role, payload, **more)
        return emit
    for topology in ("hub_and_spoke", "token_ring"):
        for name, mark in (("left out", None), ("marked", "zqx-progress-mark")):
            REQUESTS.clear()
            RunTrace.emit = emitting(mark)
            try:
                folder = await deliberate(topology)
            finally:
                RunTrace.emit = real
            sent[name] = hashes({**r, "input": [{**i, "content": re.sub(r'("upto_seq": )\d+', r"\1N", i["content"])}
                                                for i in r["input"]]} if name_of(r) == "detective_output" else r
                                for r in REQUESTS)  # the number of the last event read: more events, a higher one
            held = sum(e["type"] == "host_cast_progress" for e in detail_test.events_of(folder))
            check(held == (0 if mark is None else len(probe.MACHINE_FOUR) + 1), f"{topology}, {name}: {held} events", m)
            text = json.dumps(REQUESTS)
            check("host_cast_progress" not in text and "zqx-progress-mark" not in text,
                  f"{topology}: a progress event is in a request", m)
        check(sent["left out"] == sent["marked"] and {"host_cast", "contribution", "detective_output"}
              <= set(sent["marked"]), f"{topology}: other requests, or too few seats: {set(sent['marked'])}", m)


REAL_KEY = contest_test.load_key
CASES = [("1 a rebuilt view is the saved one", case_1),
         ("2 the plant: transcript, registry, channels, once each", case_2),
         ("3 a quote from the plant: anchored, formal or taken up", case_3),
         ("4 each arm changes one thing, the Oracle nothing", case_4),
         ("5 the contest test, whole; the blind packet", case_5),
         ("6 a bad plant file is refused before any call", case_6),
         ("7 version 3's classes, earned and nearly", case_7),
         ("8 Groundedness without synthesis and debate", case_8),
         ("9 caught and not caught; the ledger test, whole", case_9),
         ("10 a normal run sends what it sent at 62b2e66, but for P10-I", case_10),
         ("11 the chosen arms and sets, and nothing else", case_11),
         ("12 rounds 2 and 3 on Terra, the rest on Luna", case_12),
         ("13 each turn states the model it used", case_13),
         ("14 the Detective is version 3; an old section as before", case_14),
         ("15 synthesis and debate beside the ratio", case_15),
         ("16 the cap", case_16),
         ("17 the limit is in the trace and in no request", case_17),
         ("18 no scripted greeting is in a request", case_18),
         ("19 no model hears of the Host's progress", case_19)]


async def offline() -> int:
    rows = []

    async def run(label, case):
        misses, where = [], None
        try:
            got = case(misses)
            where = await got if asyncio.iscoroutine(got) else got
        except Exception as error:  # a case that crashes is a failing case
            misses.append(f"raised {error!r}")
        rows.append((label, where, misses))
    await run(*CASES[0])  # the real runs and corpora, before the fakes are in
    restore, kept = probe.install_fakes(), llm._client
    llm._client = CLIENT
    try:
        for label, case in CASES[1:]:
            await run(label, case)
    finally:
        llm._client = kept
        restore()
    for label, where, misses in rows:
        note = where.reason if isinstance(where, Skip) else where
        print(f"{verdict(where, misses)}  {label}{f' · {note}' if note else ''}")
        for miss in misses[:5]:
            print(f"      {miss[:500]}")
    counts = tally(rows)
    problems = check_tally(rows, counts)
    print("\n" + closing(len(rows), counts, problems, "0 model calls"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
