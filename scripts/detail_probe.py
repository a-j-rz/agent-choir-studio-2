"""The answer's length (P10-G), offline: the level, output schema 3, the passage list. No model calls.

    python -m scripts.detail_probe --offline [--keep]

On scripts.choir_probe's fakes, every request kept as it was sent, in a temporary folder
(scripts.offline_traces).

     1  both topologies at all three levels: two input items, the first the saved file's bytes, the second
        the level's own line; nothing else in the request differs between levels; what is recorded
     2  an unknown level is refused at every door: POST /ask 422, both command lines exit 2,
        deliberation_run and replay_run raise; no folder, no request. The flag's own refusals
     3  no level given: one_paragraph at every door
     4  the level is in no other seat's request, nor in the Detective's input
     5  a shortfall is kept, shown, never fails a run and never reaches the Detective; null or blank
        shows nothing
     6  the passage list is the run's cited passages, in both places and both topologies; with none cited,
        a plain string; a listed id under the wrong figure still fails checks 3 and 6
     7  stored outputs of schema 1, 2 and 3 all read; the split's formats are the bytes they were
     8  words and paragraphs, on given texts
     9  a grounded turn that says what it did not find reaches the Editor's input whole
    10  scripts.detail_test: the rule that picks the six, its free place filled; a 400 ends --live; --check and --live on the fakes; the blind packets
    11  the figure list is the run's cast in cast order, in all seven places and both topologies, defined
        once; a figure outside it, sent all the same, still fails its check in each place
    12  ids_in_answer: the ids of this run an answer prints, on given texts and in the trace; not in the view
"""

import argparse
import asyncio
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import httpx2
import openai

from choir import deliberation, editor
from choir.scorecard import build_scorecard
from choir.view import load_view
import core.llm as llm
from scripts import ask_probe, detail_test, editor_replay, offline_traces
import scripts.choir_probe as probe
import scripts.run_deliberation as cli
from scripts.run_report import SHORTFALL, render

LEVELS = ("one_paragraph", "three_paragraphs", "short_essay")  # written out: the enum is what is tested
HUB, RING = (1, 0, 1, 0, 1), (1, 1, 1, 1, 1)
TOPOLOGIES = {"hub_and_spoke": HUB, "token_ring": RING}
MISSING = "zebra-quartz-shortfall: no figure named a case against it."
QUESTION = "zebra-quartz-question"
# SHA-256 of json.dumps of each, at 3207fbd: the split Editor (6e) stays as it was.
SPLIT_FORMATS = {
    "EDITOR_RING_AUDIT_FORMAT": "b228ead0ecaac7281bb71dec8a8cab3366c9417ac93a048dcd5d3dcb806a3100",
    "EDITOR_RING_SYNTHESIS_FORMAT": "24eea54d533ac103a2f0ed2d54b04f04094281a7ebea32b64e92d417aac14511"}
REQUESTS: list[dict] = []
CHANGE = {"editor": None}  # (output, request) → None: changes the fake Editor's output in place


def check(ok, miss, misses):
    if not ok:
        misses.append(miss)


class Client:
    """The probe's fakes, with every request kept as it was sent, and the Editor's output changeable."""

    async def create(self, **request):
        REQUESTS.append(json.loads(json.dumps({k: v for k, v in request.items() if k != "timeout"})))
        raw = await probe.FAKE_CLIENT.responses.with_raw_response.create(**request)
        if CHANGE["editor"] and request["text"]["format"]["name"] in ("editor_output",
                                                                      "editor_ring_output"):
            body = json.loads(raw.text)
            part = next(i for i in body["output"] if i["type"] == "message")["content"][0]
            out = json.loads(part["text"])
            CHANGE["editor"](out, request)
            part["text"] = json.dumps(out)
            return probe.FakeRaw(body, request)
        return raw


CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=Client()))


def name_of(request) -> str:
    return request["text"]["format"]["name"]


def editors(requests=None) -> list[dict]:
    return [r for r in (REQUESTS if requests is None else requests)
            if name_of(r) in ("editor_output", "editor_ring_output")]


async def relayed(body):
    """(events, error, run folder, the requests it sent)."""
    REQUESTS.clear()
    events, error = [], None
    try:
        async for event in cli.relay(body, "detail probe", render=lambda e: e):
            events.append(event)
            if event.type == "awaiting_user":
                cli.pause.respond(event.run_id, event.payload["kind"], cli.scripted_answer(
                    event.payload["kind"], "more of it"), via="scripted")
    except Exception as exc:
        error = repr(exc)
    return events, error, offline_traces.run_folder(events[0].run_id), list(REQUESTS)


async def deliberate(topology, change=None, figure=None, **more):
    probe.SCENARIO = probe.Scenario(scores=TOPOLOGIES[topology], figure=figure)
    CHANGE["editor"] = change
    try:
        return await relayed(lambda t: deliberation.deliberation_run(t, probe.QUESTION, **more))
    finally:
        CHANGE["editor"] = None


def of(events, kind):
    return [e.payload for e in events if e.type == kind]


def folders() -> int:
    return sum(d.is_dir() for d in offline_traces.root().iterdir())


def item(level) -> dict:
    return {"role": "user", "content": f"Detail level: {level}"}


# ---------------------------------------------------------------- the level


async def case_1(m):
    for topology in TOPOLOGIES:
        replays = {}
        events, error, source, requests = await deliberate(topology, detail="short_essay")
        check(error is None and events[-1].type == "run_complete", f"{topology}: {error}", m)
        held = (source / "editor_input.json").read_bytes()
        runs = {"a run": (events, source, editors(requests), "short_essay")}
        for level in LEVELS:  # the one saved input, at every level, through the code a run uses
            with contextlib.redirect_stdout(io.StringIO()):
                loaded = editor_replay.check(source, detail=level)
            got = await relayed(lambda t: editor_replay.replay(t, loaded))
            check(got[1] is None, f"{topology}, {level}: {got[1]}", m)
            runs[f"a replay at {level}"] = got[0], got[2], editors(got[3]), level
            replays[level] = editors(got[3])[0]
        for label, (events, folder, sent, level) in runs.items():
            label = f"{topology}, {label}"
            check(len(sent) == 1 and len(sent[0]["input"]) == 2, f"{label}: not two input items", m)
            check((folder / "editor_input.json").read_bytes() == held, f"{label}: another input", m)
            check(sent[0]["input"][0] == {"role": "user", "content": held.decode("utf-8")},
                  f"{label}: the first item is not the saved file", m)
            check(sent[0]["input"][1] == item(level), f"{label}: second item {sent[0]['input'][1]}", m)
            bound, output = of(events, "editor_bound")[0], of(events, "editor_output")[0]
            got = bound["detail"], output["detail"], output["answer_words"], output["answer_paragraphs"]
            check(got == (level, level, 2, 1), f"{label}: recorded {got}", m)
        check(b"short_essay" not in held and b"Detail level" not in held,
              f"{topology}: the level is in the saved input", m)
        rest = {json.dumps({**r, "input": r["input"][:1]}, sort_keys=True) for r in replays.values()}
        check(len(rest) == 1 and len(replays) == 3, f"{topology}: more than the level differs", m)
    events, *_ = await deliberate("hub_and_spoke", change=lambda out, _: out.pop("audit"))
    got = {k: of(events, "editor_output")[0][k] for k in ("parsed", "detail", "answer_words",
                                                          "answer_paragraphs")}
    check(got == {"parsed": False, "detail": "one_paragraph", "answer_words": None,
                  "answer_paragraphs": None}, f"nothing parsed: {got}", m)


class Untouched:
    """A trace nothing may touch."""

    def __getattr__(self, name):
        raise AssertionError(f"the trace was used: {name}")


def left_with(main, *argv) -> int | None:
    """The exit code of a command line's own main()."""
    kept, sys.argv = sys.argv, ["probe", *map(str, argv)]
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            main()
    except SystemExit as stop:
        return stop.code
    finally:
        sys.argv = kept
    return None


async def case_2(m):
    *_, source, _ = await deliberate("hub_and_spoke")
    REQUESTS.clear()
    before = folders()
    for label, work in (
            ("deliberation_run", lambda x: deliberation.deliberation_run(Untouched(), "q", detail=x)),
            ("replay_run", lambda x: deliberation.replay_run(Untouched(), source.name, detail=x))):
        for bad in ("full_essay", "", "One paragraph", None):
            try:
                await work(bad)
                m.append(f"{label} accepted {bad!r}")
            except editor.UnknownDetail:
                pass
            except Exception as error:
                m.append(f"{label}, {bad!r}: {error!r}")
    run, replay = cli.main, editor_replay.main
    ID = "20260101T000000Z-aaaa"
    for label, main, argv in (
            ("a question", run, ("q", "--detail", "full_essay")),
            ("--replay-host", run, ("--replay-host", ID, "--arm", "D0", "--detail", "full_essay")),
            ("--host-only with a level", run, ("q", "--host-only", "--scripted-answers", "x",
                                               "--detail", "short_essay")),
            ("--check with a level", run, ("--check", "--detail", "short_essay")),
            ("editor_replay", replay, (source, "--detail", "full_essay")),
            ("editor_replay --split with a level", replay, (source, "--split", "--detail",
                                                            "short_essay"))):
        code = left_with(main, *argv)
        check(code == 2, f"{label}: exit {code}", m)
    async with ask_probe.serving() as http:
        ask_probe.script()
        for bad in ("full_essay", "", 3, None):
            reply = await http.post("/ask", json={"question": "q", "detail": bad})
            check(reply.status_code == 422, f"POST /ask {bad!r}: {reply.status_code}", m)
        check(not ask_probe.CLIENT.requests, "POST /ask sent a request", m)
        check(not ask_probe.server._asking, "POST /ask kept the one place for a run", m)
    check(folders() == before, f"{folders() - before} folder(s) made", m)
    check(not REQUESTS, f"{len(REQUESTS)} request(s) sent", m)


async def case_3(m):
    plain, want = editor.DEFAULT_DETAIL, item("one_paragraph")
    check(plain == "one_paragraph" and editor.DETAIL_LEVELS == LEVELS, f"the enum {plain}", m)
    *_, requests = await deliberate("token_ring")
    check([r["input"][1] for r in editors(requests)] == [want], "deliberation_run", m)
    probe.SCENARIO = probe.Scenario()
    *_, source, _ = await relayed(lambda t: deliberation.host_only_run(t, "q", interactive=True))
    for level, more in ((None, {}), ("three_paragraphs", {"detail": "three_paragraphs"})):
        probe.SCENARIO = probe.Scenario()
        events, error, _, requests = await relayed(
            lambda t: deliberation.replay_run(t, source.name, arm="D0", **more))
        check(error is None and [r["input"][1] for r in editors(requests)]
              == [item(level or "one_paragraph")], f"replay_run at {level}: {error}", m)
    asked = []

    async def live(question, **kwargs):  # what the command line hands on; nothing is run
        asked.append(kwargs["body"].keywords["detail"] if kwargs.get("body") else kwargs["detail"])
        return 0
    kept, cli.live = cli.live, live
    try:  # asyncio.run inside main needs a loop of its own
        for argv in (("q",), ("q", "--detail", "short_essay"),
                     ("--replay-host", source.name, "--arm", "D0"),
                     ("--replay-host", source.name, "--arm", "D0", "--detail", "short_essay")):
            code = await asyncio.to_thread(left_with, cli.main, *argv)
            check(code == 0, f"{argv}: exit {code}", m)
    finally:
        cli.live = kept
    check(asked == ["one_paragraph", "short_essay"] * 2, f"run_deliberation asks for {asked}", m)
    seen = []
    kept = editor_replay.check
    editor_replay.check = lambda *args: seen.append(args[-1]) or {"ok": True}
    try:
        for more in ((), ("--detail", "short_essay")):
            left_with(editor_replay.main, source, "--check", *more)
    finally:
        editor_replay.check = kept
    check(seen == ["one_paragraph", "short_essay"], f"editor_replay asks for {seen}", m)
    async with ask_probe.serving() as http:
        for level, more in (("one_paragraph", {}), ("short_essay", {"detail": "short_essay"})):
            ask_probe.script()
            got = await ask_probe.ask(http, ask_probe.ALL, **more)
            await ask_probe.finished(got)
            sent = [r["input"][1] for r in editors(ask_probe.CLIENT.requests)]
            check(got.status == 200 and sent == [item(level)], f"POST /ask with {more}: {sent}", m)


async def case_4(m):
    for topology in TOPOLOGIES:
        *_, folder, requests = await deliberate(topology, detail="short_essay",
                                                change=lambda out, _: None)
        others = [r for r in requests if r not in editors(requests)]
        seats = {name_of(r) for r in others}
        check({"host_triage", "host_cast", "contribution", "oracle_answer", "detective_output"} <= seats,
              f"{topology}: only {seats} were asked", m)
        for r in others:
            for word in ("short_essay", "Detail level", "detail level"):
                check(word not in json.dumps(r), f"{topology}: {name_of(r)} is told {word!r}", m)
        text = (folder / "detective_input.json").read_text(encoding="utf-8")
        check("short_essay" not in text and "etail level" not in text and '"detail"' not in text,
              f"{topology}: the level is in the Detective's input", m)


# ---------------------------------------------------------------- output schema 3


def short_by(words):
    def change(out, _request):
        out["synthesis"]["shortfall"] = words
    return change


async def case_5(m):
    for topology in TOPOLOGIES:
        for words in (MISSING, "", "  ", None, "x" * 5000):
            events, error, folder, requests = await deliberate(topology, change=short_by(words),
                                                               detail="short_essay")
            label = f"{topology}, {str(words)[:20]!r}"
            check(error is None and events[-1].type == "run_complete"
                  and of(events, "editor_output")[0]["valid"] is True, f"{label}: {error}", m)
            stored = json.loads((folder / "editor_output.json").read_text(encoding="utf-8"))["parsed"]
            view = load_view(folder)["view"]["editor"]
            check(stored["schema_version"] == 3 and stored["synthesis"]["shortfall"] == words
                  and view["synthesis"]["shortfall"] == words, f"{label}: not kept", m)
            check(view["length"] == {"detail": "short_essay", "words": 2}, f"{label}: {view}", m)
            page = render(build_scorecard(folder))
            shown = bool(words and words.strip())
            check((SHORTFALL in page) == shown and (not shown or words in page),
                  f"{label}: the report {'hides' if shown else 'shows'} it", m)
            check("Short essay, 2 words" in page, f"{label}: the report has no length", m)
            data = (folder / "detective_input.json").read_text(encoding="utf-8")
            sent = [json.dumps(r) for r in requests if name_of(r) == "detective_output"]
            check("shortfall" not in data and MISSING not in data
                  and sent and not any(MISSING in s or '\\"shortfall' in s for s in sent),
                  f"{label}: the Detective is given the shortfall", m)


def spots(fmt) -> list[dict]:
    audit, synthesis = (fmt["schema"]["properties"][p]["properties"] for p in ("audit", "synthesis"))
    return [x["items"]["properties"]["passage_id"] for x in (
        audit["figures"]["items"]["properties"]["evidence"], synthesis["historical_citations"])]


ONE = ("figures", "historical_citations", "modern_references", "fact_references")  # figure_id
SEVERAL = ("disagreements", "convergence", "unresolved")  # figures: a list of ids


def figure_spots(fmt) -> dict[str, dict]:
    """Where the format names a figure by id: {place: that string's schema}."""
    places = {k: v["items"]["properties"] for part in ("audit", "synthesis")
              for k, v in fmt["schema"]["properties"][part]["properties"].items()
              if v.get("type") == "array" and "properties" in v["items"]}
    return {**{k: places[k]["figure_id"] for k in ONE},
            **{k: places[k]["figures"]["items"] for k in SEVERAL}}


def misplace(out, _request):
    """Two figures' passages change places: every id is listed, none is under its own figure."""
    a, b = [f for f in out["audit"]["figures"] if f["evidence"]][:2]
    a["evidence"], b["evidence"] = b["evidence"], a["evidence"]
    first, second = out["synthesis"]["historical_citations"][:2]
    first["passage_id"], second["passage_id"] = second["passage_id"], first["passage_id"]


async def case_6(m):
    for topology in TOPOLOGIES:
        events, error, folder, requests = await deliberate(topology)
        check(error is None, f"{topology}: {error}", m)
        cited = {c["passage_id"] for kind, key in (("contribution", "contribution"), ("ring_turn", "turn"))
                 for p in of(events, kind) for c in p[key]["citations"]}
        fmt = editors(requests)[0]["text"]["format"]
        listed = fmt["schema"].get("$defs", {}).get("cited_passage", {}).get("enum", [])
        check(len(listed) == len(cited) >= 4 and set(listed) == cited,
              f"{topology}: lists {listed}, cited {sorted(cited)}", m)
        check(spots(fmt) == [{"$ref": "#/$defs/cited_passage"}] * 2, f"{topology}: {spots(fmt)}", m)
        again = editors((await deliberate(topology))[3])[0]["text"]["format"]
        check(again == fmt and json.dumps(again) == json.dumps(fmt), f"{topology}: another order", m)
        bare = copy.deepcopy(fmt)
        del bare["schema"]["$defs"]
        for spot in [*spots(bare), *figure_spots(bare).values()]:
            spot.clear()
            spot["type"] = "string"
        spec = editor.RING_SPEC if topology == "token_ring" else editor.HUB_SPEC
        check(bare == spec.text_format, f"{topology}: more than the two lists differs", m)
        none = dict.fromkeys(probe.CAST, "insufficient_no_search")
        events, error, _, requests = await deliberate(topology, figure=none)
        fmt = editors(requests)[0]["text"]["format"]
        check(error is None and spots(fmt) == [{"type": "string"}] * 2
              and list(fmt["schema"]["$defs"]) == ["cast_figure"],
              f"{topology}, nothing cited: {error} {spots(fmt)}", m)
        events, error, *_ = await deliberate(topology, change=misplace)
        broken = [v for p in of(events, "editor_invalid") for v in p["violations"]]
        for n in (3, 6):
            check(sum(v.startswith(f"check {n}:") for v in broken) == 2,
                  f"{topology}: check {n} on a misplaced passage: {broken}", m)


async def case_7(m):
    for topology in TOPOLOGIES:
        *_, folder, _ = await deliberate(topology, change=short_by(MISSING))
        three = json.loads((folder / "editor_output.json").read_text(encoding="utf-8"))["parsed"]
        two, one = copy.deepcopy(three), copy.deepcopy(three)
        del two["synthesis"]["shortfall"], one["synthesis"]["shortfall"]
        del one["synthesis"]["fact_references"]
        for version, stored in ((1, one), (2, two), (3, three)):
            stored["schema_version"] = version
            model = editor.stored_output_model(topology, version)
            check(model.model_validate(stored).model_dump() == stored, f"{topology} {version}: changed", m)
            for other in {1, 2, 3} - {version}:
                try:
                    editor.stored_output_model(topology, other).model_validate(
                        {**stored, "schema_version": other})
                    m.append(f"{topology}: an output of schema {version} reads as {other}")
                except ValueError:
                    pass
    for name, want in SPLIT_FORMATS.items():
        got = hashlib.sha256(json.dumps(getattr(editor, name)).encode()).hexdigest()
        check(got == want, f"{name}: {got}", m)


def case_8(m):
    for text, want in (("One answer, in five words.", (5, 1)), ("", (0, 0)), ("  \n \n ", (0, 0)),
                       ("a b\n\nc d e\n\nf", (6, 3)), ("a\n  \t\nb", (2, 2)), ("a\nb c", (3, 1)),
                       ("\n\na\n\n\n\nb\n", (2, 2)), ("a\r\n\r\nb", (2, 2)), ("Plato’s “view”—so", (2, 1))):
        got = editor.measure_answer(text)
        check(got == want, f"{text!r}: {got}, not {want}", m)


async def case_9(m):
    lost = probe.GROUNDED["insufficiency"]
    check(probe.GROUNDED["status"] == "grounded" and lost, "the fixture is not such a turn", m)
    fid = probe.CAST[0]
    for topology in TOPOLOGIES:
        events, error, folder, requests = await deliberate(
            topology, figure={fid: "grounded_with_insufficiency"})
        check(error is None, f"{topology}: {error}", m)
        sent = json.loads(editors(requests)[0]["input"][0]["content"])
        if topology == "hub_and_spoke":
            said = next(f for f in sent["figures"] if f["figure_id"] == fid)["contribution"]
        else:
            said = next(t for t in sent["ring"]["rounds"][0]["turns"] if t["figure_id"] == fid)["turn"]
        for key in ("status", "insufficiency", "position", "reasoning"):
            check(said[key] == probe.GROUNDED[key], f"{topology}: {key} {said[key]!r}", m)


# ---------------------------------------------------------------- the live test's script


def refusal(status: int) -> openai.APIStatusError:
    response = httpx2.Response(status, request=probe.REQUEST, json={"error": {"message": "bad schema"}})
    return openai.BadRequestError("bad schema", response=response, body=None)


def planted(root: Path, n: int, topology="token_ring", question=None, thin=False, replay=False,
            valid=True, prompt=None, tamper=False, status="complete") -> str:
    """A finished run's folder, with no more than the rule reads. A later n is a newer run."""
    run_id = f"20260101T{n:06d}Z-{n:04x}"
    folder, text = root / run_id, json.dumps({"n": n})
    folder.mkdir()
    (folder / "editor_input.json").write_text(text + (" " if tamper else ""), encoding="utf-8")
    events = [("choir_input", "host", {"canonical_question": question or f"{QUESTION} {n}"}),
              ("host_decision_record", "host", {"scoring": {"topology": topology}})]
    events += [("editor_replay", "system", {})] if replay else []
    # An early insufficient turn is not a thin run: only the last one counts.
    events += [("contribution", "figure", {"contribution": {"status": "insufficient_corpus_basis"}}),
               ("ring_turn", "figure", {"turn": {"status": "insufficient_corpus_basis" if thin
                                                 else "grounded"}}),
               ("editor_input", "editor", {"sha256": hashlib.sha256(text.encode()).hexdigest()}),
               ("editor_bound", "editor", {"prompt_sha256": prompt or
                                           detail_test.OLD_PROMPTS[topology]}),
               ("editor_output", "editor", {"valid": valid})]
    (folder / "events.jsonl").write_text("".join(json.dumps(
        {"type": t, "role": r, "figure": "plato" if r == "figure" else None, "payload": p}) + "\n"
        for t, r, p in events), encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps({"status": status}), encoding="utf-8")
    return run_id


def rule(m):
    hub = "hub_and_spoke"

    def picked(*plants, read=()):
        """Plant each (n, options); (the chosen n's, the Selection)."""
        with tempfile.TemporaryDirectory() as tmp:
            ids = {planted(Path(tmp), n, **more): n for n, more in plants}
            got = detail_test.select(Path(tmp), read_before=[i for i, n in ids.items() if n in read],
                                     live=lambda d: "scripted" if ids[d.name] == 99 else "live")
            return [ids[c.run_id] for c in got.chosen], got
    chats = [(n, {}) for n in (1, 2, 3, 4)]
    rooms = [(n, {"topology": hub}) for n in (11, 12, 13, 14)]
    odd = [(90, {"replay": True}), (91, {"valid": False}), (92, {"prompt": "new"}),
           (93, {"tamper": True}), (94, {"status": "failed"}), (99, {})]
    got, s = picked(*chats, *rooms, (5, {"thin": True}), *odd)
    check((got, s.short_of) == ([5, 4, 3, 14, 13, 12], None), f"the plain case: {got} {s.short_of}", m)
    got, _ = picked(*chats, *rooms, (5, {"thin": True, "question": "same"}), (6, {"question": "same"}),
                    (0, {"thin": True}))
    check(got == [6, 4, 0, 14, 13, 12], f"the newest per question; a thin one for the oldest: {got}", m)
    got, _ = picked(*chats, *rooms, (10, {"topology": hub, "thin": True}), (9, {"thin": True}),
                    (20, {}), (21, {}), (22, {}))
    check(got == [22, 21, 20, 14, 13, 10], f"the thin run is of the oldest's own topology: {got}", m)
    got, _ = picked((20, {}), (21, {}), (22, {}), *rooms, (9, {"thin": True}))
    check(got == [22, 21, 20, 9, 14, 13], f"a thin run of the other topology: {got}", m)
    got, s = picked(*chats, *rooms, (5, {"question": "read"}), (6, {"question": "read"}),
                    (7, {"thin": True}), read=(5,))
    check(5 not in got and 6 not in got and s.gone == [], f"a question already read: {got}", m)
    # Amended: a topology that cannot give three leaves its place to the other.
    ids = lambda cs: [int(c.run_id[9:15]) for c in cs or []]
    for label, plants, want, before in (
            ("to the newest thin run", [*chats, (5, {}), *rooms[:2], (0, {"thin": True}), (6, {})],
             [6, 5, 4, 0, 12, 11], [6, 5, 4, 12, 11]),
            ("a thin run is in: to the next newest", [*chats, *rooms[:2], (5, {"thin": True}), (0, {"thin": True})],
             [5, 4, 3, 2, 12, 11], [5, 4, 3, 12, 11]),
            ("two places", [*chats, rooms[0], (5, {}), (0, {"thin": True})], [5, 4, 3, 2, 0, 11], [5, 4, 3, 11]),
            ("a chat's place", [(1, {}), (2, {}), *rooms, (10, {"topology": hub, "thin": True})],
             [2, 1, 14, 13, 12, 10], [2, 1, 14, 13, 12])):
        got, s = picked(*plants)
        check((got, ids(s.before), s.short_of) == (want, before, None),
              f"a free place, {label}: {got} {ids(s.before)} {s.short_of}", m)
    got, s = picked(*chats[:3], *rooms[:2])
    check(len(got) == 5 and s.short_of, f"five and no more: {got} {s.short_of}", m)
    got, s = picked(*chats, *rooms)
    check(s.short_of and "thin" in s.short_of, f"no thin run anywhere: {s.short_of}", m)
    with tempfile.TemporaryDirectory() as tmp:
        root, file, out = Path(tmp) / "traces", Path(tmp) / "six.json", io.StringIO()
        root.mkdir()
        for n, more in (*chats[:3], *rooms[:2]):
            planted(root, n, **more)
        kept = detail_test.select
        detail_test.select = lambda: kept(root, live=lambda d: "live")
        try:
            with contextlib.redirect_stdout(out):
                short = detail_test.run_select(file)
                wrote = file.exists()
                planted(root, 0, thin=True)
                full = detail_test.run_select(file)
                held = json.loads(file.read_text())
        finally:
            detail_test.select = kept
        said = out.getvalue()
        check((short, wrote, full) == (1, False, 0), f"exit {short} and {full}, wrote {wrote}", m)
        check(len(held["inputs"]) == 6 and len(held["before"]) == 5 and "amended" in held["amended"],
              f"the file does not say the rule was amended: {held}", m)
        check("STOPPED" in said and hashlib.sha256(file.read_bytes()).hexdigest() in said,
              "no stop, or no seal", m)
        check(QUESTION not in said and QUESTION not in file.read_text(), "a question is printed", m)
        check(all(r in said for r in detail_test.READ_BEFORE), "the runs not here are not named", m)


async def case_10(m):
    rule(m)
    made = {}
    for topology in TOPOLOGIES:
        events, error, folder, _ = await deliberate(topology)
        check(error is None and of(events, "detective_report"), f"{topology}: no source: {error}", m)
        made[topology] = folder
    root = offline_traces.root()
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "two.json"
        file.write_text(json.dumps({"inputs": [{"run_id": d.name, "input_sha256": hashlib.sha256(
            (d / "editor_input.json").read_bytes()).hexdigest()} for d in made.values()]}))
        before = {d: detail_test.folder_sha256(d) for d in made.values()}

        async def said(work):
            out, REQUESTS[:] = io.StringIO(), []
            with contextlib.redirect_stdout(out):
                code = work()
                code = await code if asyncio.iscoroutine(code) else code
            return code, out.getvalue(), list(REQUESTS)
        code, text, sent = await said(lambda: detail_test.run_check(file, root))
        check(code == 0 and not sent and "12 (2 inputs × 3 levels" in text, f"--check: {text}", m)

        def change(out, request):  # the fourth answer is invalid; every one is a text of its own
            level = request["input"][1]["content"].split()[-1]
            ring = request["text"]["format"]["name"] == "editor_ring_output"
            out["synthesis"].update(answer=f"new answer, {level}", shortfall=MISSING)
            if ring and level == "one_paragraph":
                out["synthesis"]["what_would_change"] = []
        CHANGE["editor"] = change
        try:
            code, text, sent = await said(lambda: detail_test.run_live(file, root))
        finally:
            CHANGE["editor"] = None
        check(code == 0, f"--live: exit {code}: {text}", m)
        check(len(sent) == 11 and len(editors(sent)) == 6, f"{len(sent)} calls, not 6 and 5", m)
        check([r["input"][1] for r in editors(sent)] == [item(x) for x in LEVELS] * 2, "the order", m)
        check({d: detail_test.folder_sha256(d) for d in before} == before, "a source changed", m)
        out, = root.glob("detail-test-*")
        rows = json.loads((out / "results.json").read_text())
        check([r["valid"] for r in rows] == [True] * 3 + [False] + [True] * 2
              and [r["pass"] for r in rows] == ["ok"] * 3 + [None] + ["ok"] * 2, f"rows {rows}", m)
        for r, request in zip([r for r in rows if r["valid"]],
                              [r for r in sent if name_of(r) == "detective_output"]):
            was = json.loads((root / r["source_run_id"] / "detective_input.json").read_text())
            new = json.loads(request["input"][0]["content"])
            check(new["answer"]["answer"] == f"new answer, {r['detail']}", f"{r['detail']}: its answer", m)
            check(list(new) == list(was) and list(new["answer"]) == list(was["answer"])
                  and {**new, "answer": 0} == {**was, "answer": 0}, f"{r['detail']}: more changed", m)
            check((r["words"], r["paragraphs"], r["shortfall"]) == (3, 1, True), f"measured {r}", m)
        table = (out / "table.md").read_text()
        check(table.count("\n") == 2 + 2 + 6 and "its own, before" in table, f"the table: {table}", m)
        packets, keys = sorted(out.glob("packets/*/*")), sorted(out.glob("keys/*"))
        check([p.name for p in packets] == ["packet.md"] and len(keys) == 1,
              f"one packet, its key apart: {packets} {keys}", m)
        packet, key = packets[0].read_text(), json.loads(keys[0].read_text())
        check(packet.count("## Editor ") == 2 and "probe answer" in packet
              and "new answer, one_paragraph" in packet, f"the packet: {packet}", m)
        for word in ("shortfall", MISSING, "**", "rationale", *(d.name for d in before),
                     *(r["run_id"] for r in rows)):
            check(word not in packet, f"the packet shows {word!r}", m)
        check(hashlib.sha256(keys[0].read_bytes()).hexdigest() in text, "the seal is not printed", m)
        check({v["run_id"] for v in key.values()} == {made["hub_and_spoke"].name, rows[0]["run_id"]}
              and not any(r["run_id"] in text for r in rows), "the key, or a key printed", m)
        # A 400: the format is refused, so nothing more is sent, whichever call met it.
        for seat, most in (("editor", 1), ("detective", 2)):
            probe.SCENARIO = probe.Scenario(errors={(seat, 1): [refusal(400)]})
            kept_now, detail_test.datetime = detail_test.datetime, SimpleNamespace(
                now=lambda tz: SimpleNamespace(strftime=lambda _: f"refused-{seat}"))
            try:
                code, text, sent = await said(lambda: detail_test.run_live(file, root))
            finally:
                detail_test.datetime = kept_now
            check(code == 1 and "refused a request as malformed" in text and len(sent) == most,
                  f"a 400 at the {seat}: {len(sent)} calls: {text}", m)
        probe.SCENARIO = probe.Scenario()
        for limit, value in (("MAX_USD", 0.0), ("MAX_CALLS", 3)):
            kept = getattr(detail_test, limit), detail_test.load_all
            setattr(detail_test, limit, value)
            if limit == "MAX_CALLS":  # the file is refused at such a limit; here the loop must stop
                sources = [detail_test.load(r["run_id"], r["input_sha256"], root)
                           for r in json.loads(file.read_text())["inputs"]]
                detail_test.load_all = lambda *_: sources
            kept_now, detail_test.datetime = detail_test.datetime, SimpleNamespace(now=lambda tz: SimpleNamespace(
                strftime=lambda _: limit))  # two tests in one second would share a folder
            try:
                code, text, sent = await said(lambda: detail_test.run_live(file, root))
            finally:
                setattr(detail_test, limit, kept[0])
                detail_test.load_all, detail_test.datetime = kept[1], kept_now
            most = 0 if limit == "MAX_USD" else 2
            check(code == 1 and "STOPPED" in text and len(sent) == most, f"{limit}: {len(sent)} {text}", m)


def outsider(place, who):
    """Put a figure outside the cast in one place, as a model held to no list might."""
    def change(out, _request):
        audit, synthesis, fid = out["audit"], out["synthesis"], probe.CAST[0]
        if place == "figures":
            audit["figures"][0]["figure_id"] = who
        elif place == "historical_citations":
            synthesis[place][0]["figure_id"] = who
        elif place == "modern_references":
            synthesis[place] = [{"figure_id": who, "bridge_number": 1, "used_for": "x"}]
        elif place == "fact_references":
            synthesis[place] = [{"figure_id": who, "fact_id": "F1", "used_for": "x"}]
        elif place == "convergence":
            synthesis[place] = [{"point": "x", "figures": [fid, who]}]
        elif place == "unresolved":
            synthesis[place] = [{"point": "x", "figures": [fid, who], "kind": "mixed"}]
        else:
            audit[place] = [{"about": "x", "figures": [fid, who], "kind": "mixed"}]
    return change


async def case_11(m):
    checks = {"figures": 1, "disagreements": 5, "convergence": 5, "unresolved": 5,
              "historical_citations": 6, "modern_references": 7, "fact_references": 13}
    for topology in TOPOLOGIES:
        events, error, folder, requests = await deliberate(topology)
        fmt = editors(requests)[0]["text"]["format"]
        cast = [f["figure_id"] for f in json.loads(
            (folder / "editor_input.json").read_text(encoding="utf-8"))["figures"]]
        check(error is None and cast == list(probe.CAST), f"{topology}: {error} {cast}", m)
        check(fmt["schema"]["$defs"].get("cast_figure") == {"type": "string", "enum": cast},
              f"{topology}: the list is {fmt['schema']['$defs'].get('cast_figure')}", m)
        for place, spot in figure_spots(fmt).items():
            check(spot == {"$ref": "#/$defs/cast_figure"}, f"{topology}, {place}: {spot}", m)
        text = json.dumps(fmt)
        check(text.count("cast_figure") == 8 and text.count(json.dumps(cast)) == 1,
              f"{topology}: not one list and seven uses", m)
        # Nowhere else is a figure named: no other key says so.
        check(text.count('"figure_id": {') == 4 and text.count('"figures": {') == 4,
              f"{topology}: another place names a figure", m)
        for place, n in checks.items():
            events, error, *_ = await deliberate(topology, change=outsider(place, "fdrederick_douglass"))
            broken = [v for p in of(events, "editor_invalid") for v in p["violations"]]
            check(error and any(v.startswith(f"check {n}:") and "fdrederick_douglass" in v
                                for v in broken), f"{topology}, {place}: {error} {broken}", m)


async def case_12(m):
    facts = {"cast": ["a", "b"], "fact_ids": ["F1", "F2", "F10"],
             "cited": {"a": {"cj-cp-15-05-006", "cj-cp-15"}, "b": {"fre-001", "F1-fre-002"}}}
    for text, want in (
            ("Jung says the dream speaks for itself.", []), ("", []),
            ("He says so (cj-cp-15-05-006).", ["cj-cp-15-05-006"]),
            ("One study (F1) says so.", ["F1"]), ("_F1_, **F2**; F1.", ["F1", "F2"]),
            ("Only F10 says so.", ["F10"]), ("F100, AF1, F1a and f1", []),
            ("F10, then F1, then F10", ["F10", "F1"]), ("F1-F2 and F1–F10", ["F1", "F2", "F10"]),
            ("[fre-001], F2, cj-cp-15", ["fre-001", "F2", "cj-cp-15"]),
            ("F1-fre-002", ["F1-fre-002"]),
            # Another run's: a passage nobody here cited, one that holds an id of this run, a fact.
            ("cj-cp-14-01-012", []), ("cj-cp-15-05-0061, cj-cp-15-07 and xx-fre-001", []), ("F7", [])):
        got = editor.ids_in_answer(text, facts)
        check(got == want, f"{text!r}: {got}, not {want}", m)
    check(editor.ids_in_answer("F1, fre-001", {"cast": [], "cited": {}, "fact_ids": []}) == [],
          "a run with no ids", m)
    check(editor.ids_in_answer("F10", {"cast": [], "cited": {}, "fact_ids": ["F1"]}) == [],
          "F1 found inside an F10 this run does not have", m)
    for topology in TOPOLOGIES:
        said = {}

        def change(out, _request):  # an id of this run, in a valid output
            said["id"] = out["synthesis"]["historical_citations"][0]["passage_id"]
            out["synthesis"]["answer"] = f"So it says ({said['id']}), and fre-999-x."
        events, error, folder, _ = await deliberate(topology, change=change)
        output = of(events, "editor_output")[0]
        check(error is None and output["valid"] and output["ids_in_answer"] == [said["id"]],
              f"{topology}: {error} {output}", m)
        kept = json.loads((folder / "editor_output.json").read_text(encoding="utf-8"))["parsed"]
        check(said["id"] in kept["synthesis"]["answer"], f"{topology}: taken out of the text", m)
        check("ids_in_answer" not in json.dumps(load_view(folder)["view"])
              and "ids_in_answer" not in render(build_scorecard(folder)), f"{topology}: it is shown", m)
        check(of((await deliberate(topology))[0], "editor_output")[0]["ids_in_answer"] == [],
              f"{topology}: none is not an empty list", m)
        events, *_ = await deliberate(topology, change=lambda out, _: out.pop("audit"))
        output = of(events, "editor_output")[0]
        check(output["parsed"] is False and "ids_in_answer" in output
              and output["ids_in_answer"] is None, f"{topology}, nothing parsed: {output}", m)


CASES = [("1 the level beside the saved input, and nothing else different", case_1),
         ("2 an unknown level refused at every door", case_2),
         ("3 no level given: one_paragraph", case_3),
         ("4 no other seat is told the level", case_4),
         ("5 a shortfall is kept, shown and harmless", case_5),
         ("6 the passages to choose from", case_6),
         ("7 schemas 1, 2 and 3 read; the split as it was", case_7),
         ("8 words and paragraphs", case_8),
         ("9 a grounded turn's insufficiency reaches the Editor", case_9),
         ("10 the live test's script and the blind packets", case_10),
         ("11 the figures to choose from", case_11),
         ("12 the ids an answer prints", case_12)]


async def offline() -> int:
    restore, kept, rows = probe.install_fakes(), llm._client, []
    llm._client = CLIENT
    try:
        for label, case in CASES:
            misses: list[str] = []
            try:
                result = case(misses)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as error:  # a case that crashes is a failing case
                misses.append(f"raised {error!r}")
            rows.append((label, misses))
    finally:
        llm._client = kept
        restore()
    for label, misses in rows:
        print(f"{'FAIL' if misses else 'PASS'}  {label}")
        for miss in misses[:5]:
            print(f"      {miss[:400]}")
    failed = sum(bool(x) for _, x in rows)
    print(f"\n{len(rows)} cases · {len(rows) - failed} passed · {failed} failed · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
