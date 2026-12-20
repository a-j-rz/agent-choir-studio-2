"""Prove the in-run pause offline (5e; Decisions K8, J7). No network, no model calls.

    python -m scripts.pause_probe --offline

Each case is a traced deliberation run through choir.deliberation.deliberation_run, on
scripts.choir_probe's fakes (figures, Oracle, Editor, embedding model). A thin client in front of
the probe's fake client serves call 1 and call 2 from queued canned outputs, so a case can script
clarify → proceed, or a correction that changes the score. Pauses are answered as the terminal
does (core.pause.respond), or over HTTP through the app itself (case 8).

    1  clarify answered → proceed: call 1's second input holds the exchange; so does the record
    2  clarify twice → clarification_unresolved, complete, no call 2
    3  boundary accepted → awaiting_user → user_response → figure lanes
    4  boundary corrected → calls 1–3 again, decision_delta, no second boundary
    5  the view: in no model request and no editor_input; asked for normative/mixed only
    6  timeout → aborted, pause_timeout: correction
    7  --auto → via auto, auto_accepted; a clarify ends the run; no view
    8  the endpoint: 404, 409 wrong kind, 409 answered twice, a valid answer resumes the run
    9  the registry is empty after every case (checked after each, reported once)
   10  the J4 tripwire: the asker's answer's words pass; a Host phrase absent from them trips
   11  the terminal boundary: typed text is a correction only after "y"; Enter still accepts
   13  P11-A_02: a conceptual posture is accepted and asks the view; quantitative still does not
"""

import argparse
import asyncio
from collections import deque
import contextlib
import io
from functools import partial
import json
import sys
from types import SimpleNamespace

import httpx2

import core.llm as llm
import scripts.choir_probe as probe
from choir.deliberation import VIEW_QUESTION, deliberation_run
from core import pause
from core.config import PauseConfig
from core.runner import relay
from scripts import offline_traces
from scripts.offline_traces import run_folder

QUESTION = "Should I take the job?"
CLARIFYING = "How old are you, and what is the job's salary and location?"
ANSWER = "I am 40; it pays 50,000 a year, in another city."
CANONICAL = "Should a person of 40 take a job paying 50,000 a year in another city?"
CORRECTED = "Should a person of 40 take a job paying 50,000 a year that is fully remote?"
CORRECTION = "The job is fully remote, not in another city."
VIEW = "zebra-quartz-view-token: I think they should take it."
HUB, HUB_4, RING = (1, 0, 1, 0, 1), (1, 1, 1, 0, 1), (1, 1, 1, 1, 1)  # totals 3, 4, 5


def triage(outcome="proceed", canonical=CANONICAL, posture="normative", clarifying=CLARIFYING):
    out = dict(probe.TRIAGE, outcome=outcome)
    if outcome == "clarify":
        out.update(clarifying_question=clarifying, canonical_question=None,
                   answer_criterion=None, factual_posture=None)
    else:
        out.update(canonical_question=canonical, factual_posture=posture)
    return out


class Queued:
    """Call 1 and call 2 from queues; everything else from the probe's fake client."""

    def __init__(self):
        self.triage, self.scores = deque(), deque()

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        if fmt == "host_triage":
            return probe.FakeRaw({"output": [probe.message(self.triage.popleft())]}, request)
        if fmt == "host_classification":
            return probe.FakeRaw({"output": [probe.message(probe.score(self.scores.popleft()))]},
                                 request)
        return await probe.FAKE_CLIENT.responses.with_raw_response.create(**request)


QUEUED = Queued()
CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=SimpleNamespace(
    create=QUEUED.create)))


async def run(triages, scores=(HUB,), answers=None, interactive=True, on_pause=None):
    """One deliberation run. answers: kind -> answer (a kind absent is never answered).
    Returns (events, error, run_dir, summary)."""
    probe.SCENARIO = probe.Scenario()
    QUEUED.triage, QUEUED.scores = deque(triages), deque(scores)
    events, error = [], None
    try:
        async for event in relay(partial(deliberation_run, question=QUESTION,
                                         interactive=interactive), "pause probe (5e)",
                                 render=lambda e: e):
            events.append(event)
            if event.type == "awaiting_user":
                if on_pause is not None:
                    await on_pause(event)
                elif answers is not None and event.payload["kind"] in answers:
                    pause.respond(event.run_id, event.payload["kind"],
                                  answers[event.payload["kind"]], via="terminal")
    except Exception as exc:
        error = repr(exc)
    run_dir = run_folder(events[0].run_id)
    summary = json.loads((run_dir / "summary.json").read_text())
    return events, error, run_dir, summary


def requests(run_dir, fmt=None):
    """Every model request recorded in raw/, in order; optionally one text format only. Files
    without a request (tool results) are skipped: what they hold reaches the model only inside a
    later request, which is scanned."""
    out = []
    for path in sorted((run_dir / "raw").glob("*.json")):
        data = json.loads(path.read_text())
        if "request" not in data:
            continue
        request = data["request"]
        if fmt is None or request.get("text", {}).get("format", {}).get("name") == fmt:
            out.append(request)
    return out


def of(events, kind):
    return [e for e in events if e.type == kind]


def record(events):
    found = of(events, "host_decision_record")
    return found[0].payload if found else None


check = probe.check
REGISTRY = []  # case 9: (case, open runs after it)


def registry_after(label):
    REGISTRY.append((label, pause.open_runs()))


# ---------------------------------------------------------------- cases

async def case_1():
    events, error, run_dir, summary = await run(
        [triage("clarify"), triage()], answers={"clarify": ANSWER, "correction": {"accept": True},
                                                "view": ""})
    misses = []
    calls1 = requests(run_dir, "host_triage")
    exchange = f"{QUESTION}\n\nThe asker was asked: {CLARIFYING}\nThey answered: {ANSWER}"
    check(len(calls1) == 2, f"{len(calls1)} call-1 requests", misses)
    check(len(calls1) == 2 and calls1[1]["input"][0]["content"] == exchange,
          "second call 1's input is not the original plus the exchange", misses)
    rec = record(events) or {}
    want = {"question": CLARIFYING, "answer": ANSWER, "correction": None}
    check(rec.get("clarification") == want, f"record clarification {rec.get('clarification')}", misses)
    editor_input = json.loads((run_dir / "editor_input.json").read_text())
    check(editor_input["question"]["read_only"]["clarification"] == want,
          "editor_input read_only.clarification differs", misses)
    check(summary["status"] == "complete" and not error, f"status {summary['status']} {error}", misses)
    return run_dir, misses


async def case_2():
    events, error, run_dir, summary = await run(
        [triage("clarify"), triage("clarify", clarifying="Which job do you mean?")],
        answers={"clarify": ANSWER})
    misses = []
    check(summary["annotations"].get("host_outcome") == "clarification_unresolved",
          f"host_outcome {summary['annotations'].get('host_outcome')}", misses)
    check(summary["status"] == "complete", f"status {summary['status']}", misses)
    check(not requests(run_dir, "host_classification"), "call 2 was made", misses)
    check(len(of(events, "awaiting_user")) == 1, "more than one pause", misses)
    return run_dir, misses


async def case_3():
    events, error, run_dir, summary = await run(
        [triage()], answers={"correction": {"accept": True}, "view": ""})
    misses = []
    types = [e.type for e in events]
    boundary = next((i for i, e in enumerate(events) if e.type == "awaiting_user"
                     and e.payload["kind"] == "correction"), None)
    response = next((i for i, e in enumerate(events) if e.type == "user_response"
                     and e.payload["kind"] == "correction"), None)
    first_lane = next((i for i, e in enumerate(events) if e.figure is not None), None)
    check(None not in (boundary, response, first_lane) and boundary < response < first_lane,
          f"order: boundary {boundary}, response {response}, first lane {first_lane}", misses)
    asked = events[boundary].payload["asked"] if boundary is not None else {}
    check(set(asked) == {"canonical_question", "answer_criterion", "topology", "rule", "cast",
                         "alternates"} and asked["alternates"] == [],
          f"boundary shows {sorted(asked)}", misses)
    check("independent_baseline" in types and summary["status"] == "complete",
          f"status {summary['status']}, {error}", misses)
    return run_dir, misses


async def case_4():
    events, error, run_dir, summary = await run(
        [triage(), triage(canonical=CORRECTED)], scores=(HUB, HUB_4),
        answers={"correction": {"correction": CORRECTION}, "view": ""})
    misses = []
    calls1 = requests(run_dir, "host_triage")
    check([len(calls1), len(requests(run_dir, "host_classification")),
           len(requests(run_dir, "host_cast"))] == [2, 2, 2], "calls 1–3 not each run twice", misses)
    appended = (f'\n\nAfter reading the restated question "{CANONICAL}", the asker corrected it: '
                f"{CORRECTION}")
    check(len(calls1) == 2 and calls1[1]["input"][0]["content"] == QUESTION + appended,
          "second call 1's input is not the original plus the correction", misses)
    delta = of(events, "decision_delta")
    check(len(delta) == 1, f"{len(delta)} decision_delta events", misses)
    if delta:
        before, after = delta[0].payload["before"], delta[0].payload["after"]
        check(before["canonical_question"] == CANONICAL and after["canonical_question"] == CORRECTED,
              "delta canonical questions", misses)
        check((before["governing_total"], after["governing_total"]) == (3, 4),
              f"delta totals {before['governing_total']} → {after['governing_total']}", misses)
        check(set(before) == set(after) == {"canonical_question", "governing_total", "topology",
                                            "cast"}, "delta fields", misses)
    boundaries = [e for e in of(events, "awaiting_user") if e.payload["kind"] == "correction"]
    check(len(boundaries) == 1, f"{len(boundaries)} boundaries (no second one allowed)", misses)  # †
    rec = record(events) or {}
    check((rec.get("clarification") or {}).get("correction") == CORRECTION,
          "record clarification.correction", misses)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    return run_dir, misses


async def case_5():
    misses = []
    events, error, run_dir, summary = await run(
        [triage(posture="normative")], answers={"correction": {"accept": True}, "view": VIEW})
    views = [e for e in of(events, "user_response") if e.payload["kind"] == "view"]
    check(len(views) == 1 and views[0].payload["answer"] == VIEW, "view not recorded", misses)
    asked = [e.payload["asked"] for e in of(events, "awaiting_user") if e.payload["kind"] == "view"]
    check(asked == [{"question": VIEW_QUESTION}], f"view asked {asked}", misses)
    token = "zebra-quartz-view-token"
    leaked = [r.get("text", {}).get("format", {}).get("name") for r in requests(run_dir)
              if token in json.dumps(r)]
    check(not leaked, f"the view reached model requests: {leaked}", misses)  # †
    check(token not in (run_dir / "editor_input.json").read_text(), "the view is in editor_input",
          misses)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    for posture, wanted in (("mixed", True), ("quantitative", False)):  # † the posture rule
        ev, err, rd, sm = await run([triage(posture=posture)],
                                    answers={"correction": {"accept": True}, "view": ""})
        got = any(e.payload["kind"] == "view" for e in of(ev, "awaiting_user"))
        check(got == wanted, f"{posture}: view asked {got}, expected {wanted}", misses)
        registry_after(f"5 ({posture})")
    return run_dir, misses


async def case_6():
    saved = pause.PAUSE
    pause.PAUSE = PauseConfig(timeout_s=0.2)
    try:
        events, error, run_dir, summary = await run([triage()], answers={})  # never answered
    finally:
        pause.PAUSE = saved
    misses = []
    aborted = of(events, "run_aborted")
    check(summary["status"] == "aborted", f"status {summary['status']}", misses)  # †
    check(len(aborted) == 1 and aborted[0].payload["reason"] == "pause_timeout: correction",
          f"abort reason {[a.payload for a in aborted]}", misses)
    check(not any(e.figure for e in events), "a figure turn ran after the timeout", misses)
    check(pause.open_runs() == {}, f"slot left open: {pause.open_runs()}", misses)
    return run_dir, misses


async def case_7():
    misses = []
    events, error, run_dir, summary = await run([triage()], interactive=False)
    responses = of(events, "user_response")
    check(len(responses) == 1 and responses[0].payload == {
        "kind": "correction", "answer": {"accept": True}, "via": "auto",
        "correction": "auto_accepted"}, f"auto boundary {[r.payload for r in responses]}", misses)
    check(not of(events, "awaiting_user"), "an --auto run paused", misses)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    ev, err, rd, sm = await run([triage("clarify")], interactive=False)
    registry_after("7 (clarify)")
    check(sm["annotations"].get("host_outcome") == "awaiting_clarification"
          and sm["status"] == "complete", f"auto clarify: {sm['annotations'].get('host_outcome')}",
          misses)
    check(len(requests(rd, "host_triage")) == 1 and not of(ev, "awaiting_user"),
          "auto clarify paused or called call 1 again", misses)
    return run_dir, misses


async def case_8():
    from app import app  # the real app; its lifespan (model loading) is not run by ASGITransport
    misses, statuses = [], {}
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://probe") as client:
        async def on_pause(event):
            url = f"/run/{event.run_id}/respond"
            if event.payload["kind"] == "correction":
                statuses["unknown"] = (await client.post("/run/20000101T000000Z-0000/respond",
                                                         json={"kind": "correction",
                                                               "answer": {"accept": True}})).status_code
                statuses["wrong kind"] = (await client.post(
                    url, json={"kind": "view", "answer": "x"})).status_code
                statuses["valid"] = (await client.post(
                    url, json={"kind": "correction", "answer": {"accept": True}})).status_code
                statuses["twice"] = (await client.post(
                    url, json={"kind": "correction", "answer": {"accept": True}})).status_code
            else:
                pause.respond(event.run_id, event.payload["kind"], "", via="terminal")
        events, error, run_dir, summary = await run([triage()], on_pause=on_pause)
    want = {"unknown": 404, "wrong kind": 409, "valid": 200, "twice": 409}
    check(statuses == want, f"statuses {statuses}", misses)
    vias = [e.payload["via"] for e in of(events, "user_response") if e.payload["kind"] == "correction"]
    check(vias == ["http"], f"correction answered via {vias}", misses)
    check(summary["status"] == "complete" and "independent_baseline" in [e.type for e in events],
          f"run did not resume to completion: {summary['status']} {error}", misses)
    return run_dir, misses


async def case_10():
    misses = []
    # The asker's answer uses a tripwire phrase; the canonical question carries it: allowed.
    answer = "There is a value conflict between pay and family."
    canonical = "Should a person facing a value conflict between pay and family take the job?"
    events, error, run_dir, summary = await run(
        [triage("clarify"), triage(canonical=canonical)],
        answers={"clarify": answer, "correction": {"accept": True}, "view": ""})
    check(not of(events, "host_guard_tripped") and summary["status"] == "complete",
          f"asker's own phrase tripped: {error}", misses)
    # A Host phrase absent from all the asker's text, though present in the Host's own question.
    host_phrase = "Which complexity score applies to your job?"
    ev, err, rd, sm = await run(
        [triage("clarify", clarifying=host_phrase),
         triage(canonical="Should a person take a job with a high complexity score?")],
        answers={"clarify": "It is a teaching job."})
    registry_after("10 (trip)")
    tripped = of(ev, "host_guard_tripped")
    check(len(tripped) == 1 and tripped[0].payload["phrases"] == ["complexity score"]
          and sm["status"] == "failed", f"Host phrase did not trip: {[t.payload for t in tripped]}",
          misses)
    return run_dir, misses


async def case_11():
    """The terminal boundary (scripts.run_deliberation.read_answer), with input() stubbed."""
    import scripts.run_deliberation as cli
    asked = {"canonical_question": CANONICAL, "answer_criterion": "A direct answer.",
             "topology": "hub_and_spoke", "rule": "governing total 3 ≤ 4 → hub_and_spoke",
             "cast": ["marcus_aurelius"]}
    misses = []
    for inputs, want in ((["that's the question, yes", "n", ""], {"accept": True}),
                         (["add that I'm 40", "y"], {"correction": "add that I'm 40"})):
        queue = list(inputs)
        cli.input = lambda prompt="": queue.pop(0)  # shadows the builtin in that module only
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                got = await cli.read_answer("correction", asked)
        except IndexError:
            got = "ran out of input"
        finally:
            del cli.input
        check(got == want and not queue, f"{inputs} → {got!r}, expected {want!r}"
              + (f"; unread {queue}" if queue else ""), misses)
    return None, misses


async def case_12():
    """--scripted-answers (Phase 9 step 4): every pause answered by the fixed protocol through
    scripts.run_deliberation.scripted_pause, recorded via "scripted"; never a correction."""
    import scripts.run_deliberation as cli
    text = "it's hypothetical, answer the general case"
    with contextlib.redirect_stdout(io.StringIO()):
        events, error, run_dir, summary = await run(
            [triage("clarify"), triage()], on_pause=partial(cli.scripted_pause, clarify_text=text))
    misses = []
    responses = {e.payload["kind"]: e.payload for e in of(events, "user_response")}
    want = {"clarify": text, "correction": {"accept": True}, "view": ""}
    check("clarify" in responses and "correction" in responses,
          f"responses {sorted(responses)}", misses)
    for kind, payload in responses.items():
        check(payload["answer"] == want[kind], f"{kind} answered {payload['answer']!r}", misses)
        check(payload["via"] == "scripted", f"{kind} via {payload['via']!r}", misses)
    check(not of(events, "decision_delta"), "a correction was made", misses)
    check(summary["status"] == "complete" and not error, f"status {summary['status']} {error}", misses)
    return run_dir, misses


async def case_13():
    """P11-A_02 (S2): call 1's conceptual posture is accepted (the run goes on to its figures) and
    asks the view, as normative and mixed do; quantitative still does not."""
    misses, where = [], None
    for posture, wanted in (("conceptual", True), ("quantitative", False)):
        events, error, run_dir, summary = await run(
            [triage(posture=posture)], answers={"correction": {"accept": True}, "view": ""})
        where = where or run_dir
        records = [e.payload for e in events if e.type == "host_decision_record"]
        got = records[0]["triage"]["factual_posture"] if records else None
        check(got == posture, f"{posture}: the record holds {got!r}", misses)
        check(summary["status"] == "complete" and any(e.figure for e in events),
              f"{posture}: status {summary['status']} {error}", misses)
        asked = [e.payload["asked"] for e in of(events, "awaiting_user")
                 if e.payload["kind"] == "view"]
        check(bool(asked) == wanted, f"{posture}: view asked {asked}, expected {wanted}", misses)
        registry_after(f"13 ({posture})")
    return where, misses


CASES = [("1  clarify answered → proceed", case_1),
         ("2  clarify twice → clarification_unresolved †", case_2),
         ("3  boundary accepted → lanes", case_3),
         ("4  boundary corrected → delta, no second boundary †", case_4),
         ("5  the view reaches no model; normative/mixed only †", case_5),
         ("6  timeout → aborted, pause_timeout: correction †", case_6),
         ("7  --auto: auto_accepted; clarify ends; no view", case_7),
         ("8  endpoint: 404, 409, 409, resumes", case_8),
         ("10 J4 tripwire: asker's words pass, Host phrase trips", case_10),
         ("11 terminal boundary: correction only after y", case_11),
         ("12 --scripted-answers: the protocol, via scripted", case_12),
         ("13 conceptual: accepted, view asked; quantitative not", case_13)]


async def offline() -> int:
    restore = probe.install_fakes()
    saved_client = llm._client
    llm._client = CLIENT
    rows = []
    try:
        for label, case in CASES:
            try:
                run_dir, misses = await case()
            except Exception as error:  # a case that crashes is a failing case
                run_dir, misses = None, [f"case raised {error!r}"]
            registry_after(label.split()[0])
            rows.append((label, run_dir, misses))
    finally:
        llm._client = saved_client
        restore()
    left = [(label, runs) for label, runs in REGISTRY if runs]
    rows.append(("9  the registry is empty after every case †", None,  # † close_run at finish
                 [f"after case {label}: {runs}" for label, runs in left]))
    for label, run_dir, misses in rows:
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<56} "
              + (run_dir.name if run_dir else
                 f"{len(REGISTRY)} checks" if label.startswith("9 ") else "-"))
        for miss in misses:
            print(f"      {miss}")
    failed = [" ".join(label.split()) for label, _, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed"))
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
