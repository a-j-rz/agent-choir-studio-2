"""The deliberation view's acceptance tests (Phase 10a), offline. No model calls.

    python -m scripts.view_probe --offline [--no-history]

Every case but 14 runs on synthetic events built in this file, so it runs on a fresh clone. Case 14 reads
this machine's finished live runs; finding them reads every trace (minutes), so --no-history
skips it, as absent runs do: a SKIP is never a pass.

     1  the same events give byte-identical JSON
     2  every string in the fold of the first N events, read from disk as the page's request reads
        it, is a string value inside those N events, a roster name or one of the module's codes
     3  round 1 finishing out of order still gives cast order, and the page's cells in private rooms, and a
        chat's arrivals, follow it
     4  K8: the asker's view is "answered" or "skipped"; its text is nowhere in the view
     5  error text is nowhere in the view: figure_failed, oracle_failed, run_failed
     6  a citation's text comes from that figure's opening in an earlier round; null when none
     7  the Oracle's five outcomes, each exchange only in its own figure's turn
     8  a notice lands on the third of three stances, and on a question and a challenge by id
     9  a second figure_bound is not an arrival
    10  every way a run ends builds, with the right status
    11  every stop-check reason passes through unchanged
    12  HTTP: 200, 404 and 422; no path is built from a bad id; only live runs are listed
    13  the page reaches no other host, and every roster figure has a picture
    15  the list's index: a second start judges nothing already judged; a missing, corrupt or
        other-version index is rebuilt; an unfinished run is not indexed; a deleted one is dropped
    16  the list holds deliberations only: a live run that reached the Host, failed there or not
    17  quoted_turn: the latest earlier turn that holds the quote; null for one capital letter's
        difference, and for words said only in a later turn

10b: the script, the places, the report
    18  every row of the script's tables: the right line, voice and place
    19  the same trace gives the same script; every variant is reached as the seq moves
    20  no template holds a title
    21  for every addressee on the roster the template is the same: only the name differs
    22  a contradictory declaration gets no line and keeps its notice
    23  a last word in the last round only; an early stop gives "rest their cases" and no last word
    24  the script of a prefix uses nothing after it
    25  a quote's place: every field, curly quotes, a line break, an astral character before it
    26  unbridged terms: marked from the reconciliation on, across a line break; none is []
    27  the report route: 200, 404, 409, a mismatch; nothing written; the standalone bytes as they were
    28  no module but app.py, choir/view.py and scripts/ imports choir.veneer
    30  a stance, question or challenge the registry refused as a bad target has no line
    31  a turn's stop waits for its own records: its notice and its unbridged term show there, and
        a contradictory declaration has no line at any stop
    32  no kind of line twice running; a prefix gives each turn it holds the lines of the whole

10c.2: how far it has got, the first screen, the pictures
    33  progress at every prefix of a run with research: null until its event, reset by a new host_bound
    34  two searches at once: each result count and site on its own; nothing from a refusal or an error
    35  no research, none needed; a failed pass says failed and not why
    36  a pass after the panel began replaces the earlier one, and says so
    37  a listed run carries its cast; an index of the version before is rebuilt
    38  a bio for each of the roster's figures; no code and no prompt reads them
    39  the drawings reach no other host, and are served

10-F: the About screen
    43  every /about/ route has its type and the policy header, the README's pictures among them; anything else is 404
    44  the served maps hold the skin once and no other host in a link, script or img; docs/ unchanged
    46  a map with no place for the skin, or two, is refused and not served
    47  every figure in both maps' data is on the roster, with a portrait and a bio
    49  the libraries are the bytes recorded beside them

10-G: the answer's length (50, 52 and 53 need a JavaScript engine: without one, a SKIP)
    50  the question box: four stops, the first three the server's levels and the fourth disabled and
        "Not available"; the server refuses it; the first screen starts at One paragraph
    51  the chosen level is what is posted, and the stops are disabled while a run is live
    52  the Answer pane: the length, the words and the shortfall when the trace holds them; nothing when
        it does not, and then the view has no new key
    53  a busy server and one that did not answer are told apart, in the view and in the words
    54  the page is called Agent Choir

P10-H: a figure's own printed words (choir/phrases.json). Cases 18, 19, 21 and 23 test our own lines,
so they run with no phrases
    55  the file: its hash, the roster's figures, the 14 kinds, and `shown` no more than a raised first letter
        and an end mark away from `printed`, or in ordinary case where that is all capitals
    56  every phrase stands in the passage it names, in this machine's corpora; without them, a SKIP
    57  the first line of a kind is the phrase and the next is ours, for every figure and kind, in both
        topologies; every other line is the one the run has with no phrases, and so is the first where another
        figure has just said the same words (104)
    58  a prefix reads as the whole at every event. A turn whose own notices are still being written is
        left out until its stop, as the page leaves it: a refusal is recorded after the turn it refuses
    59  the addressee never chooses the phrase, and is never in it
    60  no phrase holds a roster name or a title
    61  a refused target and a contradictory declaration have no line, and leave the phrase for later
    62  no module but the view and the app reaches the veneer, and nothing else reads the file
    63  the page: the phrase in quotation marks, its source always under it, our words apart (needs a
        JavaScript engine: without one, a SKIP)

P10-J (64 to 66 and 68 to 71 need a JavaScript engine: without one, a SKIP)
    64  the last words, the line before them and "rest their cases" follow the run's own limit: three now,
        four for a run whose trace states none; known at every event from round 1's end; what the page says
    65  a failed Detective report is said to have failed, in the view, the page, the progress bar and the
        report; a convergence error alone is not one
    66  an id in a model's words is drawn as its short name, whole words of this cast only; the view's text
        is as it was said, and the marks land on the right words after it
    67  / leads to /view; the old page and its three routes are gone, and respond and health are not
    68  the box's order; no sentence under the slider; Return asks, Shift+Return does not, nor does one that
        confirms an input method's word; an empty box asks nothing
    69  the Host's steps: a tick when done, the spinner when at it again, the score beside a tick only; the
        searches in a list of their own; the words for who is at work
    70  the progress bar at every stage: a tick where it worked, none where it failed, was not needed, or is
        at it again
    71  "has arrived" for every figure; under it its printed words, else a scripted greeting, else nothing
    72  the side pane's heading row stays at its top
    73  each roster figure has exactly one greeting, printed or scripted; the scripted ones as approved, never as
        printed words (planted_probe 18: in no request)
    74  progress.cast at every event: searching, assessing, done; a retry counts from 0 again; a run whose
        reply was read whole has no counts; a progress event is not a step
    75  `now` is casting from the score that stands, never after a first one; the line at each stage
    76  the card: four steps from the first, each with its mark; the count; the roster in time order (P11-A_02), and
        which of them are lit, also where the Host wrote in another order. One size throughout
    77  the call, on the page's own code with a clock of the probe's: who shows when, live and in a replay; never
        twice; a failure and a skip. Only once the four are final (P10-J): not while the Host's card waits for
        a yes, and after "Not quite" the final four alone; for a reader who was away, when they come back, unless
        a figure has finished speaking or they went elsewhere. A question that opens during it is held, with
        every sign of it, until the fourth has had their turn or a skip; not for a reader who is elsewhere, nor
        with reduced motion; and never for good, with the call broken on purpose. (76, 77: a SKIP without an engine)
    78  the Host's two fours (P10-J): side by side on its card, each with its button; who sits follows the
        answer; nobody is known before it; a finished run says which was asked; with one cast, the card, the
        record and the tab as they were

    79  a run's id ends in eight characters, or four for a run from before P10-J (P10-J): both are listed, in
        order, opened, stepped through, reported on and looked up for a replay; no other length is
    82  P11-A_02: the stance's two stops under the length (P11-A_16), posted; any other refused by
        the server, each known one passed to the run; the view shows it beside the length, an older run's not
        (needs a JavaScript engine: without one, a SKIP)
    83  P11-A_02: the faces in time order (birth, else the horizon year; ties by id) on the home screen, the casting
        picture, the pane's gallery and the About strip, from /view/roster's sort_year in the roster's order; the
        guess of who is assessed still reads the roster's order; the columns n/4 and n/2 from the roster's length
        (needs a JavaScript engine: without one, a SKIP)
    84  P11-A_12: every page's script parses as a whole: each page under frontend/ and docs/ with an inline
        script, its inline scripts joined in document order, and every .js under frontend/; parsed, never run,
        by node --check, else JavaScriptCore's checkSyntax, named in the case's line; a name declared twice
        must fail it too (needs a JavaScript engine: without one, a SKIP)
    85  P11-A_15: a generated token-ring turn with an answer, a withdrawal, a stance, a question, a challenge and
        a challenge move, as the page draws it: the position comes first, then each move in that order, as one
        block, never one inside another
    86  P11-A_15: in each block the label and whom, the figure's line, the quote, then the reply; the block
        ruled on its left in its addressee's colour, 22px in, 3px, square
    87  P11-A_15: the challenge move reads "Answers the challenge from Carl Jung (round 2)", its claim quoted, and
        no ring id is shown; an id no turn holds is shown as it is
    88  P11-A_15b: a move's label names its addressee only when the figure's line for it does not: a printed line
        with its "to", a scripted line with {to}, or a line whose words hold the short name, each takes the
        label alone; a line naming nobody, or naming another, and no line keep the name; a close names whom it
        challenged (case 87)
        (85 to 88 need a JavaScript engine: without one, a SKIP)
    89  P11-A_16: the ask screen's title, in words, and on two lines only from 600px wide
    90  P11-A_16: each choice's caption under its track, and the same words as its group's name
    91  P11-A_16: for every stop that can be chosen, the page's own CSS shows the one icon of that choice, coloured
        like its track: the length's the wall's, the style's green for Collegiate and red for Adversarial; Full
        essay stays disabled and greyed as before (needs a JavaScript engine: without one, a SKIP)
    92  P11-A_16: no two-way switch is left, and nothing draws a border or a box round a stance's stop
    80  the docs hold together (P10-J): every relative link in the README and docs/*.md leads to a file that
        exists, and to a heading there when it names one; no code names a page that doesn't exist
    81  the run page is gone (P10-K): the folder docs/run does not exist, and no tracked .html, .py, .md or .js file
        outside docs/AGENT_CHOIR_V2_* links to it, at run/ after a / or a ../

P11-A_18: round 1 of a chat reads as a chat (96 to 99 need a JavaScript engine: without one, a SKIP)
    96  a finished chat whose round 1 finished out of seat order: the day, the opening line, the four arrivals in
        seat order, the four openings in the order finished, each labelled, then the end line and Round 2; no grid.
        A figure that failed in round 1 is where it failed, by the same order
    97  live, two of four openings in: the day, the line and all four arrivals, then those two alone, in the order
        finished
    98  no round-1 opening in a chat holds an arrival or a greeting
    99  private rooms as before: the day line, then the grid, each cell with its arrival and no label
   100  the veneer: a chat's opening line from the moment its cast is fixed, before any turn, at every event; none
        in private rooms, at any; round 1's end line
   101  P12-A_01b: a solo run and an openings run, though the Host routed both to a token-ring, are drawn by the
        page's own chat() as their own day line over the grid, never as a chat: no round, no opening line, no
        "Round 1"; the view says which (run.topology) and its turns have no round
   102  P13-A: under an Oracle request, the words nobody had shown the figure; nothing under any other
   103  P13-A: a run's "solo" is there from its solo_arm event on, and in no run without one
   104  P13-A: two figures who share a phrase never say it twice running; the second has our line, and the
        phrase at its next

    29  historical: every live run's script builds at every step; every place slices to its quote;
        cases 30 to 32 hold on every live run, and case 57's rule

    14  historical: every finished live run builds at its last event and at each of its steps, and
        a quote has no quoted_turn exactly when the registry gave a notice of it
"""

import argparse
import ast
import asyncio
import contextlib
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import httpx2

from choir import veneer
from choir.deliberation import RUN_ID, ReplayRefused, load_host_only
from choir.editor import DEFAULT_DETAIL, DETAIL_LEVELS
from choir.ring import normalise
from choir.scorecard import build_scorecard
from choir.view import CODES, STATUS, build_view, load_names, load_view, sort_years, steps
from core.trace import TRACES_DIR, new_run_id
from scripts import offline_traces
from scripts.run_report import finished_runs, liveness, render
from scripts.skip import Skip, absent, check_tally, closing, tally, verdict

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "frontend" / "view.html"
AVATARS = ROOT / "frontend" / "avatars.js"
SCENES = ROOT / "frontend" / "scenes.js"
MANIFEST = ROOT / "heldout" / "dossier_ab_manifest.json"
INVALID_REPLAY = "20261214T214233Z-4f5d"  # the replay whose Editor failed
NAMES = load_names()
ROSTER_SIZE = len(json.loads((ROOT / "host" / "roster.json").read_text(encoding="utf-8"))["figures"])
A, B, C, D = CAST = ["marcus_aurelius", "carl_jung", "saint_paul", "sun_tzu"]
SECRET = "sk-zebra-quartz-error-token"
VIEW_ANSWER = "zebra-quartz-view-token: they should take it."
REASONS = ("all_no_material_change", "persistent_insufficient_basis", "round_cap", "blocked",
           "round_1_blind", "no_stop_signal")


# ---------------------------------------------------------------- synthetic events


class Run:
    """Events in the trace's shape (core.events), emitted in order."""

    def __init__(self, run_id="20260101T000000Z-aaaa"):
        self.run_id, self.events = run_id, []

    def emit(self, kind, role, payload=None, figure=None, round=None):
        n = len(self.events) + 1
        self.events.append({"schema_version": "2", "run_id": self.run_id, "seq": n,
                            "ts": f"2026-01-01T00:{n // 60:02d}:{n % 60:02d}.000Z", "type": kind,
                            "role": role, "figure": figure, "round": round,
                            "payload": payload or {}})
        return n

    def host(self, topology="token_ring", outcome="proceed", pack=True, **words):
        self.emit("run_started", "system", {"note": "probe"})
        self.emit("host_bound", "host", {"prompt_sha256": "hash"})
        unit = {d: {"score": 1, "rationale": f"rationale of {d}"} for d in (
            "value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
            "challenge_value", "consequence_stakes")}
        go = outcome == "proceed"
        self.emit("host_decision_record", "host", {
            "original_question": "the question as asked",
            "triage": {"outcome": outcome, "reason": "the triage reason",
                       "canonical_question": "the canonical question" if go else None,
                       "answer_criterion": "the criterion" if go else None, **words},
            "classification": {"units": [{"text": "unit", **unit}]} if go else None,
            "scoring": {"governing_unit": 0, "governing_total": 5, "topology": topology,
                        "rule": "the rule"} if go else None,
            "cast": {"output": {
                "selected": CAST, "panel_tension": "the tension",
                "candidate_assessments": [{"figure_id": f, "question_fit": {
                    "reason": f"why {f}", "rating": "strong"}} for f in CAST],
                "near_misses": [{"figure_id": "plato", "reason": "why not plato"}]}}
            if go else None})
        if go:
            self.emit("choir_input", "host", {"canonical_question": "the canonical question",
                      "fact_pack": {"view_text": "F1 a fact", "fact_ids": ["F1"]} if pack else None})
            self.emit("dossier_arm", "system", {"arm": "adopted", "dossiers": {}})
        return self

    def bind(self, fid, round=None, seat=None):
        self.emit("figure_bound", "figure", {"figure_id": fid}, fid, round)
        if round:
            self.emit("turn_view", "figure", {"round": round, "seat": seat}, fid, round)

    def open(self, fid, pid, text):
        self.emit("tool_result", "figure", {"name": "open_passage", "result": {
            "passage_id": pid, "locator": f"locator of {pid}", "text": text}}, fid)
        self.emit("passage_opened", "figure", {"passage_id": pid, "locator": f"locator of {pid}"},
                  fid)

    def speak(self, fid, round=None, seat=None, cites=(), **more):
        body = {"status": "grounded", "position": f"{fid} position {round}",
                "reasoning": f"{fid} reasoning {round}", "extrapolation": [],
                "insufficiency": None, "fact_citations": [{"fact_id": "F1", "supports": "s"}],
                "citations": [{"passage_id": p, "supports": f"supports {p}"} for p in cites], **more}
        if round is None:
            return self.emit("contribution", "figure", {"contribution": body}, fid)
        body = {"answer": None, "question": None, "declarations": ["new_argument"],
                "change_reasons": [], "withdrawals": [], "stances": [], "challenges": [],
                "challenge_moves": [], **body}
        return self.emit("ring_turn", "figure", {"round": round, "seat": seat, "turn": body}, fid,
                         round)

    def notice(self, fid, round, kind, ref):
        self.emit("ring_notice", "system", {"kind": kind, "figure": fid, "ref": ref,
                                            "reason": f"reason for {ref}"}, fid, round)

    def ask(self, fid, number):
        self.emit("oracle_request", "oracle", {"number": number, "concept": f"{fid} concept {number}",
                  "where_encountered": f"{fid} where {number}", "repeat_of": None}, fid)

    def bridge(self, fid, number, status="bridged"):
        self.emit("oracle_bridge", "oracle", {"number": number, "answer": {
            "status": status, "explanation": f"{fid} explanation {number}",
            "anchors": [f"{fid} anchor {number}"], "left_out": []}}, fid)

    def round_end(self, n, order, reason="no_stop_signal", hard=False, last=3, decision="continue"):
        """last: the limit the event states; None as before P10-J, when none did and it was four."""
        self.emit("round_complete", "system", {
            "round": n, **({"last_round": last} if last else {}), "seat_order": order, "hard_fail": hard,
            "stop": None if hard else {
                "decision": decision, "reason": reason, "votes": {f: "other" for f in order}}},
            round=n)

    def answer(self):
        self.emit("editor_bound", "editor", {"prompt_sha256": "hash"})
        self.emit("editor_synthesis", "editor", {"disposition": "balanced_split",
                  "answer": "the answer", "convergence": [], "unresolved": [],
                  "what_would_change": ["a change"]})
        self.emit("detective_report", "detective", {"hard": 1, "soft": 2, "model_pass": "ok"})
        return self.end()

    def end(self, kind="run_complete", **payload):
        self.emit(kind, "system", payload)
        return self

    def four(self, skip=()):
        for f in CAST:
            self.bind(f)
        for f in CAST:
            if f not in skip:
                self.speak(f)
        return self


def ring_run() -> Run:
    """Two rounds and a third turn, with everything the view reads."""
    r = Run()
    r.emit("awaiting_user", "system", {"kind": "view", "asked": {"question": "what do you think?"}})
    r.emit("user_response", "system", {"kind": "view", "answer": VIEW_ANSWER, "via": "terminal"})
    r.host()
    for f in (C, A, D, B):  # arrival is not cast order
        r.bind(f)
    r.emit("corpus_search", "figure", {"query": "a search"}, A)
    r.open(A, "a-001", "the text of a-001")
    r.ask(A, 1)
    r.ask(B, 1)  # two figures wait at once, each on its own request 1
    r.bridge(A, 1)
    r.emit("oracle_failed", "oracle", {"number": 1, "concept": f"{B} concept 1", "error": SECRET}, B)
    r.ask(A, 2)
    r.bridge(A, 2, "cannot_bridge")
    r.emit("oracle_request_refused", "oracle", {"number": 3, "concept": "why is it?",
                                                "reason": "not_a_concept"}, A)
    r.emit("round_trip", "figure", {"est_cost_usd": 0.25}, A)
    for f in (D, B, A, C):  # nor is finishing
        r.speak(f, cites=["a-001"] if f in (A, B) else [])
    r.round_end(1, CAST, "round_1_blind")
    r.emit("intervention_check", "host", {"round": 1, "status": "ok", "output": {
        "intervene": True, "reason": "a fact is missing", "gap": "g"}})
    r.emit("substrate_changed", "host", {"after_round": 1, "appended_facts": {
        "view_text": "F2 an added fact", "fact_ids": ["F2"]}})
    stance = [{"to": t, "relation": "builds_on", "quote": f"a quote of {t}"} for t in (A, C, D)]
    r.bind(B, 2, 1)
    r.speak(B, 2, 1, stances=stance, challenges=[
        {"to": A, "claim": "claim one", "quote": "quote one"},
        {"to": C, "claim": "claim two", "quote": "quote two"}],
        question={"to": D, "text": "a question?", "quote": "quote three", "from_challenge": None})
    r.notice(B, 2, "anchor_not_found", "stances[3]")
    r.notice(B, 2, "anchor_not_found", "c2.1.2")
    r.bind(D, 2, 3)
    r.emit("figure_failed", "figure", {"failure_class": "tool_error", "error": SECRET}, D)
    r.notice(B, 2, "void_target_failed", "q2.1")
    r.bind(A, 2, 4)
    r.speak(A, 2, 4, cites=["a-001", "a-999"], withdrawals=[{"quote": "my own words"}],
            challenge_moves=[{"challenge_id": "c2.1.1", "move": "close"}])
    r.notice(A, 2, "bad_move", "c2.1.1")
    r.round_end(2, [B, C, D, A])
    return r.answer()


def ends() -> dict[str, tuple[Run, str, str]]:
    """Every way a run ends: name → (events, status, what the figures' states must hold)."""
    hub = "hub_and_spoke"
    one = Run().host(hub).four(skip=[D])
    one.emit("figure_failed", "figure", {"failure_class": "tool_error", "error": SECRET}, D)
    hard = Run().host().four(skip=[B, C, D])
    for f in (B, C):
        hard.emit("figure_failed", "figure", {"failure_class": "tool_error", "error": SECRET}, f)
    hard.emit("figure_cancelled", "figure", {"reason": "cancelled_by_hard_fail"}, D)
    hard.round_end(1, CAST, hard=True)
    invalid = Run().host(hub).four()
    invalid.emit("editor_bound", "editor")
    invalid.emit("editor_invalid", "editor", {"errors": [SECRET], "violations": []})
    at_host = Run().host(outcome="answer_directly", direct_answer="the Host's own answer")
    only = Run().host()
    only.emit("detective_skipped", "detective", {"reason": "host-only"})
    aborted = Run().host(hub)
    aborted.bind(A)
    return {
        "complete": (Run().host(hub).four().answer(), "complete", "done"),
        "one failed": (one.answer(), "complete", "failed"),
        "hard fail": (hard.end("run_failed", error=SECRET), "failed", "cancelled"),
        "editor invalid": (invalid.end("run_failed", error=SECRET), "failed", "done"),
        "aborted": (aborted.end("run_aborted", reason="client disconnected"), "aborted", "working"),
        "ended at the Host": (at_host.end(), "complete", ""),
        "host-only": (only.end(), "complete", "not_arrived")}


# ---------------------------------------------------------------- helpers


def strings(obj) -> set[str]:
    """Every string value in a JSON value (never a key)."""
    if isinstance(obj, str):
        return {obj}
    if isinstance(obj, dict):
        obj = obj.values()
    return set().union(*map(strings, obj)) if isinstance(obj, (list, type({}.values()))) else set()


def invented(view, prefix) -> set[str]:
    """Strings with no source: not a value in the events, a roster name or a code, nor the one thing
    the view derives, the hostname of an address the Researcher opened. An Oracle request's `unshown` words
    are its own concept's. The run's "solo" is its solo_arm event's, and only there."""
    if view["run"].get("topology") == "solo" and any(e["type"] == "solo_arm" for e in prefix):
        view = {**view, "run": {k: v for k, v in view["run"].items() if k != "topology"}}
    opened = {urlsplit(e["payload"]["url"]).hostname.removeprefix("www.") for e in prefix
              if e["type"] == "research_fetch"}
    asked = {w for t in view["turns"] for o in t["private"]["oracle"] for w in o.get("unshown", []) if w in o["concept"]}
    return strings(view) - strings(prefix) - set(NAMES.values()) - CODES - opened - asked


def write(root: Path, run: Run, finished=True, body=None) -> Path:
    d = root / run.run_id
    (d / "raw").mkdir(parents=True)
    (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in run.events),
                                    encoding="utf-8")
    if finished:
        (d / "summary.json").write_text("{}", encoding="utf-8")
    if body is not None:
        (d / "raw" / "0001.json").write_text(json.dumps({"response": body}), encoding="utf-8")
    return d


def turn(view, fid, round):
    return next(t for t in view["turns"] if t["figure_id"] == fid and t["round"] == round)


# ---------------------------------------------------------------- cases


def check(ok, miss, misses):
    if not ok:
        misses.append(miss)


def case_1(m):
    run = ring_run().events
    one, two = (json.dumps([build_view(json.loads(json.dumps(run)), NAMES), steps(run)])
                for _ in range(2))
    check(one == two, "two folds of the same events differ", m)


def case_2(m):
    runs = {"ring": ring_run(), "researched": researched(),
            **{k: v[0] for k, v in ends().items()}}
    with tempfile.TemporaryDirectory() as tmp:
        for name, run in runs.items():
            d = write(Path(tmp) / name, run)
            for n in range(1, len(run.events) + 1):
                prefix = run.events[:n]
                view = load_view(d, upto=prefix[-1]["seq"])["view"]
                extra = invented(view, prefix)
                check(not extra, f"{name}, first {n}: {sorted(extra)[:3]}", m)


def case_3(m):
    run = ring_run().events
    start = next(e["seq"] for e in run if e["type"] == "host_decision_record")
    for n in range(start, len(run) + 1):
        got = [c["figure_id"] for c in build_view(run[:n], NAMES)["cast"]]
        check(got == CAST, f"first {n}: cast {got}", m)
    seats = {t["figure_id"]: t["seat"] for t in build_view(run, NAMES)["turns"] if t["round"] == 1}
    check(seats == {f: i for i, f in enumerate(CAST, 1)}, f"round 1 seats {seats}", m)
    # Read from the source, not run: the page builds the private rooms' grid from the cast, one cell each, and a
    # chat's arrivals from the cast, one each (P11-A_18; case 96 runs it)
    check('<div class="rooms">${V.cast.map(cell).join' in PAGE.read_text(encoding="utf-8"),
          "the page's grid is not drawn from view.cast", m)
    check("V.cast.map(comes)" in page_fn("roundOne"), "a chat's arrivals are not drawn from view.cast", m)


def case_4(m):
    run = ring_run().events
    for n in range(1, len(run) + 1):
        check("zebra-quartz-view" not in json.dumps(build_view(run[:n], NAMES)),
              f"first {n}: the view answer is in the view", m)
    check(build_view(run, NAMES)["pauses"][0]["answer"] == "answered", "not shown as answered", m)
    check(build_view(run[:1], NAMES)["pauses"][0]["answer"] is None, "answered before the reply", m)
    run[1]["payload"]["answer"] = " "
    check(build_view(run, NAMES)["pauses"][0]["answer"] == "skipped", "empty is not skipped", m)


def case_5(m):
    runs = {"ring": ring_run(), **{k: v[0] for k, v in ends().items()}}
    held = " ".join(json.dumps(r.events) for r in runs.values())
    check(held.count(SECRET) >= 5, "the probe's own runs hold no error text", m)
    for name, run in runs.items():
        for n in range(1, len(run.events) + 1):
            check(SECRET not in json.dumps(build_view(run.events[:n], NAMES)),
                  f"{name}, first {n}: error text in the view", m)


def case_6(m):
    view = build_view(ring_run().events, NAMES)
    later = {c["passage_id"]: c for c in turn(view, A, 2)["citations"]}
    check(later["a-001"]["text"] == "the text of a-001"
          and later["a-001"]["locator"] == "locator of a-001",
          f"round 2's citation of round 1's opening: {later['a-001']}", m)
    check(later["a-999"]["text"] is None, "a passage never opened has text", m)
    check(turn(view, B, 1)["citations"][0]["text"] is None,
          "a passage only another figure opened has text", m)


def case_7(m):
    run = ring_run().events
    view = build_view(run, NAMES)
    got = {f: [(o["number"], o["outcome"]) for o in turn(view, f, 1)["private"]["oracle"]]
           for f in CAST}
    want = {A: [(1, "bridged"), (2, "cannot_bridge"), (3, "refused")], B: [(1, "failed")], C: [],
            D: []}
    check(got == want, f"round 1 exchanges {got}", m)
    for t in view["turns"]:
        mine = strings([o for o in t["private"]["oracle"]]) & {
            f"{f} {w} {n}" for f in CAST for w in ("concept", "explanation", "anchor")
            for n in (1, 2)}
        check(all(s.startswith(t["figure_id"]) for s in mine),
              f"{t['figure_id']} round {t['round']} holds another figure's exchange: {mine}", m)
    asked = next(i for i, e in enumerate(run, 1) if e["type"] == "oracle_request")
    waiting = turn(build_view(run[:asked], NAMES), A, 1)["private"]["oracle"]
    check([o["outcome"] for o in waiting] == ["waiting"], f"before the answer: {waiting}", m)


def case_8(m):
    run = ring_run().events
    said = turn(build_view(run, NAMES), B, 2)["said"]
    kinds = [s["notice"] and s["notice"]["kind"] for s in said["stances"]]
    check(kinds == [None, None, "anchor_not_found"], f"stance notices {kinds}", m)
    kinds = [c["notice"] and c["notice"]["kind"] for c in said["challenges"]]
    check(kinds == [None, "anchor_not_found"], f"challenge notices {kinds}", m)
    check((said["question"]["notice"] or {}).get("kind") == "void_target_failed",
          f"question notice {said['question']['notice']}", m)
    move = turn(build_view(run, NAMES), A, 2)["said"]["challenge_moves"][0]
    check((move["notice"] or {}).get("kind") == "bad_move", f"move notice {move['notice']}", m)
    spoke = next(i for i, e in enumerate(run, 1) if e["type"] == "ring_turn")
    before = turn(build_view(run[:spoke], NAMES), B, 2)["said"]["stances"]
    check(all(s["notice"] is None for s in before), "a notice shows before it was made", m)


def case_9(m):
    run = ring_run().events
    got = [s["figure_id"] for s in steps(run) if s["kind"] == "arrives"]
    check(got == [C, A, D, B], f"arrivals {got}", m)
    failed = [(s["figure_id"], s["round"]) for s in steps(run) if s["kind"] == "figure_failed"]
    check(failed == [(D, 2)], f"the failure's round: {failed}", m)


def case_10(m):
    for name, (run, status, state) in ends().items():
        view = build_view(run.events, NAMES)
        states = [c["state"] for c in view["cast"]]
        check(view["run"]["status"] == status, f"{name}: status {view['run']['status']}", m)
        check(state in states if state else not states, f"{name}: states {states}", m)
        check(steps(run.events)[-1]["kind"] in STATUS, f"{name}: the last stop is not the end", m)
        before = build_view(run.events[:-1], NAMES)["run"]["status"]
        check(before == "running", f"{name}: {before} before its last event", m)
    check(build_view(ends()["editor invalid"][0].events, NAMES)["editor"]["state"] == "invalid",
          "the invalid Editor output is not shown as invalid", m)
    host = build_view(ends()["ended at the Host"][0].events, NAMES)["host"]
    check(host["triage"]["direct_answer"] == "the Host's own answer", "the Host's words are lost", m)


def case_11(m):
    for reason in REASONS:
        run = Run().host().four()
        run.round_end(1, CAST, reason)
        got = build_view(run.events, NAMES)["rounds"][0]["stop"]["reason"]
        check(got == reason, f"{reason} → {got}", m)


ENVELOPE = {"object": "response", "id": "resp_probe"}  # what liveness takes for the API's own


def called(n: int) -> Run:
    """A whole run whose one round trip names raw/0001.json."""
    run = Run(f"20260101T00000{n}Z-aaaa").host("hub_and_spoke")
    run.emit("round_trip", "host", {"est_cost_usd": 0.1, "raw_file": "0001.json"})
    return run.four().answer()


@contextlib.asynccontextmanager
async def serving():
    """(the app's module, a client, an empty traces folder it reads), with the list forgotten."""
    import app as server
    kept = server.TRACES_DIR, dict(server._listed), server.liveness
    transport = httpx2.ASGITransport(app=server.app, raise_app_exceptions=False)
    with tempfile.TemporaryDirectory() as tmp:
        server._listed.clear()
        server.TRACES_DIR = Path(tmp)
        try:
            async with httpx2.AsyncClient(transport=transport, base_url="http://probe") as client:
                yield server, client, Path(tmp)
        finally:
            server.TRACES_DIR, server.liveness = kept[0], kept[2]
            server._listed.clear()
            server._listed.update(kept[1])


async def case_12(m):
    live, scripted, unfinished = (called(i) for i in range(3))
    planted = Run("not-a-run-id").host().end()
    touched = []

    class Root:  # records every path built from the traces folder
        def __truediv__(self, name):
            touched.append(name)
            return root / name

    async with serving() as (server, client, root):
        write(root, live, body=ENVELOPE)
        write(root, scripted, body={"output": []})
        write(root, unfinished, finished=False, body=ENVELOPE)
        write(root, planted)

        async def status(url):
            return (await client.get(url)).status_code

        for _ in range(2):  # the second from the cache
            reply = (await client.get("/view/runs")).json()
            rows = reply["runs"]
            check([r["run_id"] for r in rows] == [live.run_id], f"listed {rows}", m)
            check({f["figure_id"]: f["name"] for f in reply["roster"]} == NAMES,
                  "the list does not carry the roster", m)
        one = f"/view/runs/{live.run_id}"
        reply = (await client.get(f"{one}?upto=3")).json()
        check(reply["view"]["run"]["upto_seq"] == 3 and len(reply["steps"]) > 3,
              "upto=3 does not give the fold of three events and every step", m)
        for url in ("/view", "/view/avatars.js", one):
            check(await status(url) == 200, f"{url}: {await status(url)}", m)
        for upto in ("abc", "99999", "-1", "1.5"):
            got = await status(f"{one}?upto={upto}")
            check(got == 422, f"upto={upto}: {got}", m)
        got = await status("/view/runs/20000101T000000Z-0000")
        check(got == 404, f"unknown id: {got}", m)
        server.TRACES_DIR = Root()
        for bad in ("../", "..%2f", "%2e%2e", "..%2f..%2fapp.py", "not-a-run-id",
                    f"{live.run_id}%0a"):
            got = await status(f"/view/runs/{bad}")
            check(got in (404, 307), f"{bad}: {got}", m)
        check(not touched, f"a path was built from {touched}", m)


def case_13(m):
    for path in (PAGE, AVATARS):
        urls = [u for u in re.findall(r"https?://[^\s\"'`<>)]*", path.read_text(encoding="utf-8"))
                if u != "http://www.w3.org/2000/svg"]
        check(not urls, f"{path.name}: {urls}", m)
    pictures = AVATARS.read_text(encoding="utf-8").split("const PIC={", 1)[-1]
    missing = [f for f in NAMES if not re.search(rf"^{f}:\(\)=>", pictures, re.M)]
    check(not missing, f"no picture for {missing}", m)


async def case_15(m):
    live, scripted, unfinished = (called(i) for i in range(3))
    async with serving() as (server, client, root):
        write(root, live, body=ENVELOPE)
        write(root, scripted, body={"output": []})
        late = write(root, unfinished, finished=False, body=ENVELOPE)
        judged, real = [], server.liveness

        def counted(run_dir):
            judged.append(run_dir.name)
            return real(run_dir)

        async def start():
            """The list as a fresh server gives it: (ids listed, ids judged)."""
            server._listed.clear()
            judged.clear()
            reply = await client.get("/view/runs")
            check(reply.status_code == 200, f"the list: {reply.status_code}", m)
            return [r["run_id"] for r in reply.json()["runs"]], sorted(judged)

        def same(label, got, listed, judged_now):
            check(got == (listed, judged_now), f"{label}: listed {got[0]}, judged {got[1]}", m)

        server.liveness = counted
        index, both = root / server.INDEX_FILE, [live.run_id, scripted.run_id]
        same("first start", await start(), [live.run_id], both)
        check(unfinished.run_id not in index.read_text(), "an unfinished run is indexed", m)
        same("second start", await start(), [live.run_id], [])
        whole = json.loads(index.read_text())
        for label, text in (("corrupt", "{not json"), ("not an object", "[]"),
                            ("other version", json.dumps({**whole, "version": 0})),
                            ("a row with other fields", json.dumps({**whole, "listed": [{}]}))):
            index.write_text(text)
            same(label, await start(), [live.run_id], both)
            check(json.loads(index.read_text()) == whole, f"{label}: the index is not rebuilt", m)
        index.unlink()
        same("missing", await start(), [live.run_id], both)
        (late / "summary.json").write_text("{}")  # it finishes: only it is judged
        same("a run finished since", await start(), [unfinished.run_id, live.run_id],
             [unfinished.run_id])
        (late / "summary.json").unlink()
        (late / "events.jsonl").unlink()
        same("a run gone", await start(), [live.run_id], [])
        check(unfinished.run_id not in index.read_text(), "a run that is gone stays indexed", m)
        check(not list(root.glob("*.tmp")), "a temporary file is left", m)


async def case_16(m):
    whole, job, at_host = called(0), Run("20260101T000001Z-aaaa"), Run("20260101T000002Z-aaaa")
    job.emit("coverage_answer", "builder", {"question_number": 1})
    at_host.emit("host_bound", "host", {"prompt_sha256": "hash"})
    for run in (job, at_host):
        run.emit("round_trip", "host", {"est_cost_usd": 0.1, "raw_file": "0001.json"})
    job.end()
    at_host.end("run_failed", error=SECRET)
    async with serving() as (_, client, root):
        for run in (whole, job, at_host):
            write(root, run, body=ENVELOPE)
        got = [(r["run_id"], r["status"]) for r in (await client.get("/view/runs")).json()["runs"]]
        check(got == [(at_host.run_id, "failed"), (whole.run_id, "complete")], f"listed {got}", m)


def case_17(m):
    r = Run().host()
    for f in CAST:
        r.bind(f)
    for f in CAST:
        r.speak(f, position=f"The shared words of {f} stand here.")
    r.bind(B, 2, 1)
    r.speak(B, 2, 1, position="Nothing of note.", stances=[
        {"to": A, "relation": "agrees", "quote": q} for q in (
            "shared words of marcus_aurelius", "Shared words of marcus_aurelius",
            "only the later turn says this")],
        challenges=[{"to": C, "claim": "c", "quote": "shared  words of saint_paul"}],
        question={"to": D, "text": "a?", "quote": "words nobody said", "from_challenge": None})
    r.bind(A, 2, 4)
    r.speak(A, 2, 4, position="Again the shared words of marcus_aurelius; only the later turn "
                              "says this.")
    r.bind(C, 3, 2)
    r.speak(C, 3, 2, stances=[{"to": A, "relation": "agrees",
                               "quote": "shared words of marcus_aurelius"}])
    view = build_view(r.events, NAMES)
    said = turn(view, B, 2)["said"]
    got = [s["quoted_turn"] for s in said["stances"]]
    def source(q):
        return (q or {}).get("round"), (q or {}).get("figure_id")
    check(source(got[0]) == (1, A), f"an earlier turn's words: {got[0]}", m)
    check(got[1] is None, f"one capital letter's difference: {got[1]}", m)
    check(got[2] is None, f"words said only later: {got[2]}", m)
    check(source(said["challenges"][0]["quoted_turn"]) == (1, C),
          "the registry's normalisation of spaces is not used", m)
    check(said["question"]["quoted_turn"] is None, "a question's quote nobody said", m)
    latest = turn(view, C, 3)["said"]["stances"][0]["quoted_turn"]
    check(source(latest) == (2, A), f"not the latest earlier turn: {latest}", m)


# ---------------------------------------------------------------- 10b

# The brief's own words, written out again: what the script must say, variant by variant.
MARCUS = "Marcus"
SAYS = [  # (place, what the figure's turn holds, its variants)
    ("stances", {"stances": [{"to": A, "relation": "agrees", "quote": "q"}]},
     ("Marcus, I agree with you here.", "On this I agree with Marcus.",
      "Marcus is right about this.")),
    ("stances", {"stances": [{"to": A, "relation": "disagrees", "quote": "q"}]},
     ("Marcus, I disagree with you here.", "On this I part from Marcus.",
      "I cannot agree with Marcus on this.")),
    ("stances", {"stances": [{"to": A, "relation": "builds_on", "quote": "q"}]},
     ("Marcus, let me build on this.", "I would add to what Marcus says.",
      "Let me take Marcus’s point further.")),
    ("question", {"question": {"to": A, "text": "a?", "quote": "q", "from_challenge": None}},
     ("Marcus, I have a question for you.", "Let me ask Marcus this.")),
    ("challenges", {"challenges": [{"to": A, "claim": "c", "quote": "q"}]},
     ("Marcus, I challenge this.", "I put this to Marcus.")),
    ("answer", {"answer": {"question_id": "q2.1", "text": "t"}},
     ("To answer the question put to me:", "My answer to the question:")),
    ("withdrawals", {"withdrawals": [{"quote": "q"}]}, ("I take this back.", "I withdraw this.")),
    *(("declares", {"declarations": declared}, variants) for declared, variants in (
        (["changed_position"], ("I have changed my mind.", "My position has changed.")),
        (["refined_position", "new_evidence"],
         ("Let me put that more exactly.", "I would refine what I said.",
          "I have refined my position.")),
        (["no_material_change", "new_evidence"],
         ("My position stands, and I have more to bring to it.",
          "I have not moved, but I bring more.", "I hold to what I said, with something to add.",
          "I am where I was, but there is more to say.", "I keep my position and add to it.",
          "My view is unchanged, though I have more to bring.")),
        (["no_material_change", "new_argument"],
         ("My position stands, and I have more to bring to it.",
          "I have not moved, but I bring more.", "I hold to what I said, with something to add.",
          "I am where I was, but there is more to say.", "I keep my position and add to it.",
          "My view is unchanged, though I have more to bring.")),
        (["no_material_change"],
         ("I hold to my position.", "I rest on what I have said.",
          "My position stands as it was.")),
        (["new_argument"], ("I have something to add.", "I bring something new.")),
        (["new_evidence", "direct_challenge_remains"],
         ("I have something to add. My challenge stands.",
          "I bring something new. My challenge stands.")))),
    ("declares", {"declarations": ["insufficient_corpus_basis"],
                  "status": "insufficient_corpus_basis"},
     ("My writings don’t reach this question.", "I find nothing in my writings that settles this.",
      "I cannot answer this from what I wrote.")),
]
LAST_WORDS = ("That is my final position on the matter.", "There I rest my case.",
              "That is where I stand.")
ENDINGS = {"round_1_blind": "Round 1 ends. Everyone has been heard, and the debate begins.",
           "no_stop_signal": "Round 2 ends. No reason to stop yet, so it goes on.",
           "blocked": "Round 2 ends. Someone is still owed a reply, so it goes on.",
           "all_no_material_change": "Round 2 ends. Nobody moved and nobody brought anything new, "
                                     "so it stops here.",
           "persistent_insufficient_basis": "Round 2 ends. Their writings cannot settle it, so it "
                                            "stops here.",
           "round_cap": "Round 2 ends. That is the limit."}
TITLES = ("Mr", "Mrs", "Miss", "Ms", "Dr", "Sir", "Lord", "Lady", "Saint", "St", "Master",
          "Professor")


def text(line) -> str | None:
    return line and "".join(p.get("text") or p["name"] for p in line["parts"])


def one(value):
    return value[0] if isinstance(value, list) else value


@contextlib.contextmanager
def unphrased():
    """Our own lines alone: every figure as one with no printed words."""
    kept, veneer.phrases = veneer.phrases, {}
    try:
        yield
    finally:
        veneer.phrases = kept


def plainly(case):
    def run(m):
        with unphrased():
            case(m)
    return run


def spoken(round=2, pad=0, last=3, **more):
    """(script of Jung's turn, its seq): one turn in this round, after `pad` other events, in a chat
    whose limit is `last` (round_end)."""
    r = Run().host()
    for f in (A, C, D, B) if round > 1 else (A, C, D):
        r.bind(f)
        r.speak(f)
    if round > 1:
        r.round_end(1, CAST, "round_1_blind", last=last)
    r.bind(B, round if round > 1 else None, 1)
    for _ in range(pad):
        r.emit("corpus_search", "figure", {"query": "q"}, B)
    seq = r.speak(B, round if round > 1 else None, 1, **more)
    return veneer.script(build_view(r.events, NAMES))["turns"][-1], seq


@plainly
def case_18(m):
    for place, said, variants in SAYS:
        for pad in range(len(variants)):
            got, seq = spoken(pad=pad, **said)
            line, want = one(got[place]), variants[seq % len(variants)]
            check(text(line) == want and (line or {}).get("voice") == "figure",
                  f"{place} {list(said.values())[0]} at seq {seq}: {text(line)!r}, not {want!r}", m)
    got, seq = spoken(stances=[{"to": t, "relation": "agrees", "quote": "q"} for t in (A, A)])
    want = [SAYS[0][2][(seq + i) % 3] for i in range(2)]
    check([text(s) for s in got["stances"]] == want, "the second stance takes the next variant", m)
    got, seq = spoken(round=1, status="insufficient_corpus_basis")
    check(text(got["declares"]) == SAYS[-1][2][seq % 3], f"round 1's status: {text(got['declares'])}", m)
    got, _ = spoken(round=3, declarations=["no_material_change"])
    check(text(got["declares"]) == "I stand by what I have said.", f"round 3: {text(got['declares'])}", m)
    run = ring_run().events
    view = build_view(run, NAMES)
    got = veneer.script(view)
    asked = [(o["seq"], text(line)) for t, s in zip(view["turns"], got["turns"])
             for o, line in zip(t["private"]["oracle"], s["oracle"])]
    check(len(asked) == 4 and all(line in veneer.ORACLE for _, line in asked), f"Oracle {asked}", m)
    narrator = [got["cast"][D]["arrives"], *got["failures"], got["rounds"][1]["opens"],
                got["rounds"][0]["ends"], got["editor"]]
    want = ["Sun Tzu has arrived.", "Sun Tzu has dropped out.",
            "Round 2. Jung speaks first. Each now hears everyone who has spoken.",
            ENDINGS["round_1_blind"], "The Editor weighs what they said."]
    check([text(x) for x in narrator] == want, f"narrator {[text(x) for x in narrator]}", m)
    check(all(x["voice"] == "narrator" for x in narrator), "a narrator's line in another voice", m)
    check(got["rounds"][0]["opens"] is None, "round 1 has an opening line", m)
    for reason, want in ENDINGS.items():
        r = Run().host().four()
        n = 1 if reason == "round_1_blind" else 2
        if n == 2:
            r.bind(B, 2, 1)
            r.speak(B, 2, 1)
        r.round_end(n, CAST, reason)
        line = veneer.script(build_view(r.events, NAMES))["rounds"][-1]["ends"]
        check(text(line) == want, f"{reason}: {text(line)}", m)
    r = Run().host().four()
    r.bind(B, 3, 4)
    r.round_end(3, CAST, "a reason nobody wrote a line for")
    got = veneer.script(build_view(r.events, NAMES))["rounds"][-1]
    check((text(got["opens"]), got["ends"]) == ("Round 3. Jung speaks first.", None), f"{got}", m)
    hard = veneer.script(build_view(ends()["hard fail"][0].events, NAMES))["rounds"][0]["ends"]
    check(text(hard) == "Round 1 ends. Two figures have failed, so the run stops.", text(hard), m)


@plainly
def case_19(m):
    run = ring_run().events
    a, b = (json.dumps(veneer.script(build_view(run, NAMES))) for _ in range(2))
    check(a == b, "two scripts of the same events differ", m)
    for place, said, variants in [*SAYS, ("last", {}, LAST_WORDS)]:
        got = {text(one(spoken(round=3 if place == "last" else 2, pad=pad, **said)[0][place]))
               for pad in range(len(variants))}
        check(len(got) == len(variants), f"{place} {said}: only {sorted(map(str, got))}", m)


def templates() -> list[str]:
    """Every written line in choir.veneer."""
    def walk(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (tuple, dict)):
            for v in value.values() if isinstance(value, dict) else value:
                yield from walk(v)
    return [t for k, v in vars(veneer).items() if k.isupper() and k != "FULL" for t in walk(v)]  # names


def case_20(m):
    written = templates()
    check(len(written) > 40, f"only {len(written)} templates read", m)
    for t in written:
        found = [w for w in TITLES if re.search(rf"\b{w}\b", t)]
        check(not found, f"{t!r}: {found}", m)


@plainly
def case_21(m):
    for place, said, _ in SAYS[:5]:
        shapes = set()
        for to in NAMES:
            obj = one(said[place])
            obj = {**obj, "to": to}
            line = one(spoken(**{place: [obj] if isinstance(said[place], list) else obj})[0][place])
            people = [p for p in line["parts"] if "name" in p]
            check([p["figure_id"] for p in people] == [to], f"{place} to {to}: {people}", m)
            shapes.add("|".join(p.get("text", "{to}") for p in line["parts"]))
        check(len(shapes) == 1, f"{place}: {len(shapes)} templates over the roster: {shapes}", m)


def case_22(m):
    r = Run().host()
    r.bind(B, 2, 1)
    r.speak(B, 2, 1, declarations=["no_material_change", "changed_position"])
    r.notice(B, 2, "declaration_inconsistent", "declarations")
    view = build_view(r.events, NAMES)
    check(veneer.script(view)["turns"][0]["declares"] is None, "a contradiction is given a line", m)
    said = turn(view, B, 2)["said"]
    check(len(said["declaration_notices"]) == 1 and len(said["declarations"]) == 2,
          "the declaration or its notice is lost", m)


@plainly
def case_23(m):
    for limit, rounds in ((3, (1, 2, 3)), (None, (1, 2, 3, 4))):  # today's, and a run saved before it
        for rnd in rounds:
            got, seq = spoken(round=rnd, last=limit)
            want = LAST_WORDS[seq % 3] if rnd == (limit or 4) else None
            check(text(got["last"]) == want, f"limit {limit}, round {rnd}: last word {text(got['last'])}", m)
    got, _ = spoken(round=3, status="insufficient_corpus_basis",
                    declarations=["insufficient_corpus_basis"])
    check(got["last"] is None, "a last word after texts that do not reach", m)
    r = Run().host().four()
    for i, f in enumerate((B, C, D, A), 1):
        r.bind(f, 2, i)
        if f == C:
            r.emit("figure_failed", "figure", {"failure_class": "tool_error", "error": SECRET}, f)
        else:
            r.speak(f, 2, i, declarations=["no_material_change"])
    r.emit("round_complete", "system", {"round": 2, "seat_order": CAST, "hard_fail": False, "stop": {
        "decision": "stop", "reason": "all_no_material_change", "votes": {}}}, round=2)
    got = veneer.script(build_view(r.events, NAMES))
    check(text(got["rounds"][-1]["rests"]) == "Marcus, Jung and Sun Tzu rest their cases.",
          f"rests {text(got['rounds'][-1]['rests'])}", m)
    check(not any(t["last"] for t in got["turns"]), "a last word at an early stop", m)
    check(got["rounds"][0]["rests"] is None, "round 1 rests", m)


def case_24(m):
    for name, run in {"ring": ring_run(), **{k: v[0] for k, v in ends().items()}}.items():
        for n in range(1, len(run.events) + 1):
            prefix = run.events[:n]
            got = veneer.script(build_view(prefix, NAMES))

            def having(kind, key=lambda e: e["figure"]):
                return {key(e) for e in prefix if e["type"] == kind}
            facts = {
                "arrivals": ({f for f, c in got["cast"].items() if c["arrives"]},
                             having("figure_bound")),
                "greetings": ({f for f, c in got["cast"].items() if c["greets"]},
                              having("figure_bound")),
                "failures": ({line["parts"][0]["figure_id"] for line in got["failures"]},
                             having("figure_failed")),
                "rounds ended": ({r["round"] for r in got["rounds"] if r["ends"]},
                                 having("round_complete", lambda e: e["round"])),
                "rounds opened": ({r["round"] for r in got["rounds"] if r["opens"]},
                                  having("figure_bound", lambda e: e["round"]) - {None}),
                "editor": (got["editor"] is not None, bool(having("editor_bound")))}
            for what, (shown, held) in facts.items():
                check(shown == held, f"{name}, first {n}: {what} {shown}, the events hold {held}", m)
            people = {p["figure_id"] for p in parts(got)}
            check(people <= strings(prefix), f"{name}, first {n}: names {people}", m)


def parts(obj):
    """Every name part anywhere in a script."""
    if isinstance(obj, dict):
        if "name" in obj:
            yield obj
        obj = list(obj.values())
    for v in obj if isinstance(obj, list) else []:
        yield from parts(v)


def case_25(m):
    def words(field):  # an astral character, curly quotes, a line break and a no-break space
        return f"\U0001d49c lead. He’d say the “{field}”\n   words\u00a0stand here. And a tail."

    def quote(field):
        return f"He'd say the \"{field}\" words stand here."

    held = {
        "position": words("position"), "reasoning": "  " + words("reasoning"),
        "extrapolation": ["nothing", words("extrapolation")], "status": "insufficient_corpus_basis",
        "insufficiency": {"looked_for": words("looked"), "not_found": words("missing")},
        "citations": [{"passage_id": "p", "supports": "x"},
                      {"passage_id": "p", "supports": words("citations")}],
        "fact_citations": [{"fact_id": "F1", "supports": words("facts")}],
        "answer": {"question_id": "q1", "text": words("answer")},
        "question": {"to": C, "text": words("question"), "quote": "q", "from_challenge": None},
        "challenges": [{"to": C, "claim": words("challenges"), "quote": "q"}]}
    wanted = {"position": ("position", None), "reasoning": ("reasoning", None),
              "extrapolation": ("extrapolation", 1), "looked": ("insufficiency.looked_for", None),
              "missing": ("insufficiency.not_found", None), "citations": ("citations", 1),
              "answer": ("answer", None), "question": ("question", None),
              "challenges": ("challenges", 0), "facts": None}
    r = Run().host()
    r.bind(A, 2, 1)
    r.speak(A, 2, 1, **held)
    r.bind(B, 3, 1)
    r.speak(B, 3, 1, stances=[{"to": A, "relation": "agrees", "quote": quote(w)} for w in wanted])
    view = build_view(r.events, NAMES)
    for (word, want), s in zip(wanted.items(), turn(view, B, 3)["said"]["stances"]):
        check(s["quoted_turn"] is not None, f"{word}: the quote was not found", m)
        place = (s["quoted_turn"] or {}).get("place")
        check((place and (place["field"], place["index"])) == want, f"{word}: place {place}", m)
        if place:
            got = sliced(view, s["quoted_turn"])
            check(normalise(got) == normalise(s["quote"]), f"{word}: the place holds {got!r}", m)


def sliced(view, source) -> str:
    """The words at a place, as the page slices them: by code point, from the view as sent."""
    place, t = source["place"], turn(view, source["figure_id"], source["round"])
    field, _, inner = place["field"].partition(".")
    value = t["citations"] if field == "citations" else t["said"][field]
    if place["index"] is not None:
        value = value[place["index"]]
    if not isinstance(value, str):
        value = value[inner or {"citations": "supports", "challenges": "claim"}.get(field, "text")]
    return value[place["start"]:place["end"]]


def case_26(m):
    r = Run().host()
    r.bind(A)
    r.speak(A, position="\U0001d49c My Personal\nBoundaries; impersonal boundaries.",
            reasoning="A telephone, and personal, boundaries.")
    before = len(r.events)
    hits = [{"matched_surface": s, "channels": c} for s, c in (
        ("personal boundaries", []), ("telephone", ["question"]), ("words nowhere said", []))]
    r.emit("horizon_reconciliation", "figure", {
        "hits": hits, "unbridged": [h for h in hits if not h["channels"]]}, A)
    check(build_view(r.events[:before], NAMES)["turns"][0]["unbridged"] == [],
          "marked before the reconciliation", m)
    view = build_view(r.events, NAMES)
    got = {u["surface"]: [sliced(view, {"figure_id": A, "round": 1, "place": p})
                          for p in u["places"]] for u in view["turns"][0]["unbridged"]}
    check(got == {"personal boundaries": ["Personal\nBoundaries", "personal, boundaries"],
                  "words nowhere said": []}, f"marked {got}", m)


# The standalone report of reported()'s run, from scripts/run_report.py as it was before 10b. A
# change meant to alter the standalone report replaces this: P10-J, the report that says what it found
# (choir.findings), and the cast read from the Host's record; last P11-A_15b, a turn's moves in order (here only
# their CSS: this run has no moves).
STANDALONE_SHA256 = "3488da009bb3a57a3903d5500541fe9e1c6d0c7a1ced4f1c90e7ae3aa2663998"


def reported(root: Path, n=0, kind="run_complete", **payload) -> Path:
    """A finished run with what the scorecard reads."""
    run = Run(f"20260101T00001{n}Z-aaaa").host("hub_and_spoke").four()
    d = write(root, run.end(kind, **payload))
    (d / "summary.json").write_text(json.dumps({
        "run_id": run.run_id, "started_at": "2026-01-01T00:00:10.000Z",
        "ended_at": "2026-01-01T00:00:40.000Z", "duration_s": 30.0, "annotations": {},
        "status": STATUS[kind]}), encoding="utf-8")
    return d


async def case_27(m):
    async with serving() as (_, client, root):
        whole = reported(root)
        failed = reported(root, 1, "run_failed", error=SECRET)
        other = reported(root, 2)
        (other / "detective.json").write_text(json.dumps({"run": {"run_id": "another run"}}))
        open_run = write(root, Run("20260101T000013Z-aaaa").host(), finished=False)

        def held():
            return {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}

        async def get(name):
            return await client.get(f"/view/runs/{name}/report")
        before, page = held(), await get(whole.name)
        check(page.status_code == 200, f"a finished run: {page.status_code}", m)
        for gone in ("<header>", 'class="answer"', "Read the deliberation"):
            check(gone not in page.text, f"the embedded report holds {gone}", m)
        for kept in ('class="top"', 'class="rings"', 'class="legend"', 'id="panel-cost"', "<footer>",
                     "light-dark("):
            check(kept in page.text, f"the embedded report lacks {kept}", m)
        policy = page.headers.get("content-security-policy", "")
        check("default-src 'none'" in policy and "frame-ancestors 'self'" in policy, policy, m)
        page = await get(failed.name)
        check(page.status_code == 200 and SECRET not in page.text and "Failed" in page.text,
              "a failed run's report: no page, or its error text", m)
        page = await get(other.name)
        check(page.status_code == 200 and "cannot be drawn" in page.text,
              f"a mismatch: {page.status_code}", m)
        for name, want in ((open_run.name, 409), ("20000101T000000Z-0000", 404), ("bad", 404)):
            page = await get(name)
            check(page.status_code == want, f"{name}: {page.status_code}, not {want}", m)
        check(held() == before, "a file was written", m)
        got = hashlib.sha256(render(build_scorecard(whole)).encode("utf-8")).hexdigest()
        check(got == STANDALONE_SHA256, f"the standalone report's bytes changed: {got}", m)


def case_28(m):
    allowed = {"app.py", "choir/view.py", "choir/findings.py"}  # P10-J: the report's words, read by nobody else
    read = 0
    for top in ("app.py", "choir", "core", "corpus_kit", "demo", "epistemic", "host", "research",
                "retrieval"):
        for path in [ROOT / top] if top.endswith(".py") else (ROOT / top).rglob("*.py"):
            name, read = path.relative_to(ROOT).as_posix(), read + 1
            source = path.read_text(encoding="utf-8")
            found = re.search(r"^\s*(from choir\.veneer|import choir\.veneer|from choir import .*veneer)",
                              source, re.M)
            check(not found or name in allowed, f"{name} imports choir.veneer", m)
    check(read > 40, f"only {read} modules read", m)


def case_30(m):
    r = Run().host()
    r.bind(B, 2, 1)
    r.speak(B, 2, 1, stances=[{"to": t, "relation": "agrees", "quote": "q"} for t in (B, A)],
            question={"to": B, "text": "a?", "quote": "q", "from_challenge": None},
            challenges=[{"to": B, "claim": "c", "quote": "q"}])
    for ref in ("stances[1]", "q2.1", "c2.1.1"):
        r.notice(B, 2, "bad_target", ref)
    got = veneer.script(build_view(r.events, NAMES))["turns"][0]
    check([s is None for s in got["stances"]] == [True, False], f"stances {got['stances']}", m)
    check(got["question"] is None and got["challenges"] == [None], "a bad target has a line", m)


def case_31(m):
    r = Run().host().four()
    r.round_end(1, CAST, "round_1_blind")
    r.bind(B, 2, 1)
    r.speak(B, 2, 1, position="A telephone.", declarations=["no_material_change",
                                                            "changed_position"],
            stances=[{"to": A, "relation": "agrees", "quote": "q"}])
    r.emit("citation_check", "figure", {"cited": []}, B, 2)
    hit = {"matched_surface": "telephone", "channels": []}
    r.emit("horizon_reconciliation", "figure", {"hits": [hit], "unbridged": [hit]}, B, 2)
    r.notice(B, 2, "declaration_inconsistent", "declarations")
    r.notice(B, 2, "anchor_not_found", "stances[1]")
    settled = r.events[-1]["seq"]
    r.bind(C, 2, 2)
    bare = r.speak(C, 2, 2)
    r.emit("round_trip", "figure", {"est_cost_usd": 0.1}, C)
    r.round_end(2, [B, C])
    stops = steps(r.events)
    at = {(s["figure_id"], s["round"]): s["seq"] for s in stops if s["kind"] == "speaks"}
    check(at[B, 2] == settled, f"the turn's stop is {at[B, 2]}, its last record {settled}", m)
    check(at[C, 2] == bare, f"a turn with no records: {at[C, 2]}, not its own {bare}", m)
    seqs = [s["seq"] for s in stops]
    check(seqs == sorted(set(seqs)), f"stops out of order or repeated: {seqs}", m)
    shown = turn(build_view(r.events[:at[B, 2]], NAMES), B, 2)
    check(shown["said"]["stances"][0]["notice"] is not None and shown["unbridged"] != [],
          "its notice or its unbridged term is missing at its own stop", m)
    for s in stops:
        view = build_view(r.events[:s["seq"]], NAMES)
        for t, lines in zip(view["turns"], veneer.script(view)["turns"]):
            check((t["figure_id"], t["round"]) != (B, 2) or lines["declares"] is None,
                  f"a contradiction has a line at stop {s['seq']}", m)


# kind → the lines of ours its phrase stands in for, written out from the brief's table.
OURS = {"agrees": [veneer.RELATIONS["agrees"]], "disagrees": [veneer.RELATIONS["disagrees"]],
        "builds_on": [veneer.RELATIONS["builds_on"]], "asks": [veneer.QUESTION],
        "challenges": [veneer.CHALLENGE], "answers": [veneer.ANSWER], "asks_oracle": [veneer.ORACLE],
        "holds": [veneer.HELD, veneer.HELD_AT_THE_END], "holds_with_more": [veneer.HELD_WITH_MORE],
        "refines": [veneer.REFINED], "changes": [veneer.CHANGED], "falls_short": [veneer.INSUFFICIENT],
        "rests": [veneer.LAST], "arrives": [(veneer.ARRIVES,)]}
ADDRESSED = ("agrees", "disagrees", "builds_on", "asks", "challenges")  # our line names someone
OWN = "\0"


def kind_of(line) -> str | None:
    """The kind of one of our lines, read from its words alone."""
    shape = "".join(p.get("text", "{to}") for p in line["parts"])
    if line["voice"] == "narrator":
        return "arrives" if shape == veneer.ARRIVES.replace("{name}", "{to}") else None
    shape = shape.removesuffix(" " + veneer.CHALLENGE_STANDS)
    return next((k for k, groups in OURS.items() for g in groups if shape in g), None)


def kinds(view, script):
    """(kind, seq, place in the turn, the line as a template) of every line with variants."""
    def shape(line):
        if line and line.get("own"):
            return next(f"{OWN}{kind}|{p['shown']}" for mine in veneer.phrases.values()
                        for kind, p in mine.items() if p["passage_id"] == line["own"]["passage_id"]
                        and p["shown"] == line["own"]["shown"])
        return line and "".join(p.get("text", "{to}") for p in line["parts"])
    groups = (*veneer.RELATIONS.values(), veneer.QUESTION, veneer.CHALLENGE, veneer.ANSWER,
              veneer.WITHDRAWAL, veneer.ORACLE, veneer.INSUFFICIENT, veneer.CHANGED,
              veneer.REFINED, veneer.HELD_WITH_MORE, veneer.HELD, veneer.MORE, veneer.LAST)
    for t, lines in zip(view["turns"], script["turns"]):
        found = [(o["seq"], i, shape(x)) for i, (o, x) in
                 enumerate(zip(t["private"]["oracle"], lines["oracle"]))]
        for key, value in lines.items():
            if key != "oracle":
                found += [(t["seq"], i, shape(x)) for i, x in
                          enumerate(value if isinstance(value, list) else [value]) if x]
        for seq, i, words in found:
            if words.startswith(OWN):
                kind, words = words.removeprefix(OWN).split("|", 1)
                yield OURS[kind][0], seq, i, words
                continue
            words = words.removesuffix(" " + veneer.CHALLENGE_STANDS)
            for group in groups:
                if words in group:
                    yield group, seq, i, words


def steady(events, name) -> list[str]:
    """Rule 4 on one run: no kind twice running, and every stop agrees with the whole run."""
    misses: list[str] = []
    view = build_view(events, NAMES)
    whole = veneer.script(view)
    last: dict[tuple, str] = {}
    for group, seq, _, words in sorted(kinds(view, whole), key=lambda k: k[1:3]):
        check(last.get(group) != words, f"{name}: {words!r} twice running, at {seq}", misses)
        last[group] = words
    at = {e["seq"]: i for i, e in enumerate(events, 1)}
    for s in steps(events):
        part = build_view(events[:at[s["seq"]]], NAMES)
        for t, mine, full in zip(part["turns"], veneer.script(part)["turns"], whole["turns"]):
            full = {**full, "oracle": full["oracle"][:len(mine["oracle"])]}
            same = mine == full if t["said"] else mine["oracle"] == full["oracle"]
            check(same, f"{name}: {t['figure_id']} round {t['round']} reads otherwise at stop "
                        f"{s['seq']}", misses)
    return misses


def case_32(m):
    r = Run().host()
    for f in CAST:
        r.bind(f)
    r.ask(C, 1)
    r.ask(A, 1)
    lacking = {"status": "insufficient_corpus_basis"}
    for pad, f in enumerate((D, B, A, C)):  # spoken in another order than begun, one kind of line
        for _ in range(2 if pad else 0):    # every turn's seq chooses the same variant
            r.emit("corpus_search", "figure", {"query": "q"}, f)
        r.speak(f, **lacking)
    for n, order in ((2, (B, C, D, A)), (3, (C, D, A, B))):
        for i, f in enumerate(order, 1):
            r.bind(f, n, i)
            for _ in range(3):  # bind, view, three searches and the turn: six events, six variants
                r.emit("corpus_search", "figure", {"query": "q"}, f)
            r.speak(f, n, i, declarations=["no_material_change", "new_evidence"], stances=[
                {"to": t, "relation": "agrees", "quote": "q"} for t in CAST if t != f])
    chosen = [t["seq"] % 6 for t in build_view(r.events, NAMES)["turns"] if t["round"] > 1]
    check(len(set(chosen)) == 1, f"the probe's seqs do not all choose one variant: {chosen}", m)
    m += steady(r.events, "synthetic")
    m += steady(ring_run().events, "ring")


def case_103(m):
    """The "solo" of a run is its solo_arm event's: from that event on, and in no run without one."""
    def run(solo):
        r = Run().host("hub_and_spoke")
        if solo:
            r.emit("solo_arm", "system", {"name": "astra", "model": "a model"})
        for f in CAST:
            r.bind(f)
        r.speak(A)
        return r.end("run_failed", error="x").events
    for solo in (True, False):
        events = run(solo)
        for n in range(1, len(events) + 1):
            view, there = build_view(events[:n], NAMES), any(e["type"] == "solo_arm" for e in events[:n])
            check(view["run"].get("topology") == ("solo" if there else None),
                  f"solo_arm {there}, first {n}: {view['run'].get('topology')!r}", m)
            check(not invented(view, events[:n]), f"first {n}: {sorted(invented(view, events[:n]))[:3]}", m)
        labelled = {**view, "run": {**view["run"], "topology": "solo"}}
        check(invented(labelled, events) == (set() if solo else {"solo"}), "a label with no event passes", m)
        check("solo" in invented({**labelled, "elsewhere": "solo"}, events), "a \"solo\" elsewhere passes", m)


def case_104(m):
    """Two figures with one phrase, "I would fain know.": never twice running; the second has our line, and
    its phrase at its next."""
    shared = {f: veneer.phrases[f]["asks"]["shown"] for f in ("john_locke", "thomas_hobbes")}
    check(len(set(shared.values())) == 1, f"the probe's two no longer share a phrase: {shared}", m)

    def asked(*rounds):
        r = Run().host()
        for f in CAST:
            r.bind(f)
        for f in CAST:
            r.speak(f)
        for n, order in enumerate(rounds, 2):
            for i, f in enumerate(order, 1):
                r.bind(f, n, i)
                r.speak(f, n, i, question={"to": D, "text": "q"})
        events = json.loads(json.dumps(r.events).replace(B, "john_locke").replace(C, "thomas_hobbes"))
        view = build_view(events, NAMES)
        m.extend(steady(events, "one phrase"))
        replaced(view, "one phrase", m)
        return [(t["figure_id"], (x["question"].get("own") or {}).get("shown")) for t, x in
                zip(view["turns"], veneer.script(view)["turns"]) if x["question"]]
    words = shared["john_locke"]
    locke, hobbes = ("john_locke", words), ("thomas_hobbes", words)
    got = asked((B, C), (C,), (C,))
    check(got == [locke, ("thomas_hobbes", None), hobbes, ("thomas_hobbes", None)], f"running: {got}", m)
    got = asked((B, A, C))
    check(got[0] == locke and got[2] == hobbes, f"with a line between them: {got}", m)


def history_10b(run_dir: Path) -> tuple[list[str], int]:
    """(misses, scripted lines at the last event): the script at every step, every place checked."""
    misses: list[str] = []
    try:
        loaded = load_view(run_dir)
        events = [json.loads(line) for line in
                  (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if line]
        at = {e["seq"]: i for i, e in enumerate(events, 1)}
        for s in loaded["steps"]:
            json.dumps(veneer.script(build_view(events[:at[s["seq"]]], NAMES)))
        misses += steady(events, run_dir.name)
        replaced(loaded["view"], run_dir.name, misses)
        for t, q in quotes(loaded["view"]):
            if (q["quoted_turn"] or {}).get("place"):
                got = sliced(loaded["view"], q["quoted_turn"])
                check(normalise(got) == normalise(q["quote"]),
                      f"{run_dir.name}: {t['figure_id']} round {t['round']}: {got!r}", misses)
        for t in loaded["view"]["turns"]:
            for u in t["unbridged"]:
                for p in u["places"]:
                    got = sliced(loaded["view"], {**t, "place": p}).lower()
                    check(re.findall(r"\w+", got) == re.findall(r"\w+", u["surface"]),
                          f"{run_dir.name}: {u['surface']!r} marked at {got!r}", misses)
        return misses, json.dumps(loaded["script"]).count('"voice"')
    except Exception as error:
        return [*misses, f"{run_dir.name}: {error!r}"], 0


# ---------------------------------------------------------------- 10c.2

WHY = "zebra-quartz-why-it-failed"  # planted in every text that must not be shown


def triaged(run, outcome="proceed", gaps=("needs_research",)):
    run.emit("host_bound", "host", {"prompt_sha256": "hash"})
    run.emit("host_triage", "host", {"triage": {
        "outcome": outcome, "reason": "r", "factual_gaps": [{"gap": "g", "kind": k} for k in gaps]}})


def scored(run, total, status="final"):
    run.emit("host_score_bound", "host", {"prompt_sha256": "hash"})
    run.emit("host_scoring", "host", {"governing_total": total, "score_status": status})


def research_pass(run, facts=2, stage=None, fails=False):
    """Two searches, their results and pages interleaved, with a refusal and a fetch that failed."""
    def emit(kind, **payload):
        run.emit(kind, "researcher", {**payload, **({"stage": stage} if stage else {})})
    emit("research_input", input={"gaps": []})
    emit("research_query", query_id="Q1", gap_id="G1", query=f"first search {stage}")
    emit("research_query", query_id="Q2", gap_id="G1", query=f"second search {stage}")
    emit("research_refused", tool="search", reason="identity_term", detail=WHY,
         arguments={"gap_id": "G1", "query_sha256": WHY})
    emit("research_results", query_id="Q1", results=[{"url": "u"}] * 3)
    emit("research_fetch", query_id="Q2", url="https://www.second.test/a?b=1", status="ok", error=None)
    emit("research_results", query_id="Q2", results=[])
    emit("research_fetch", query_id="Q1", url="https://first.test/x", status="fetch_failed",
         error=WHY, error_class=WHY)
    if fails:
        emit("research_invalid", reasons=[WHY], detail=WHY)
    else:
        emit("fact_pack", pack={"gaps": [{"gap_id": "G1", "accepted": [{"id": f"F{i}"} for i in
                                                                       range(facts)]}]})


def researched() -> Run:
    """Researched, then corrected into a question that needs none, then researched mid-run."""
    run = Run("20260101T000020Z-aaaa")
    run.emit("run_started", "system", {"note": "probe"})
    triaged(run, gaps=("user_can_supply", "needs_research"))
    scored(run, 3, "provisional")
    research_pass(run)
    scored(run, 6)
    triaged(run, gaps=("user_can_supply",))
    scored(run, 5)
    run.bind(A)
    run.speak(A)
    research_pass(run, facts=1, stage="intervention")
    run.bind(B)
    run.speak(B)
    return run.answer()


def case_33(m):
    run = researched().events
    at = {}
    for n in range(1, len(run) + 1):
        e, p = run[n - 1], build_view(run[:n], NAMES)["progress"]
        since = run[max((i for i, x in enumerate(run[:n]) if x["type"] == "host_bound"), default=0):n]
        kinds = [x["type"] for x in since]
        check((p["outcome"] is not None) == ("host_triage" in kinds), f"first {n}: outcome {p}", m)
        check((p["research_needed"] is None) == ("host_triage" not in kinds), f"first {n}: needed", m)
        check((p["governing_total"] is not None) == ("host_scoring" in kinds), f"first {n}: {p}", m)
        check((p["research"] is not None) == ("research_input" in kinds), f"first {n}: research", m)
        at.setdefault(e["type"], []).append(p)
    check(at["host_triage"][0]["research_needed"] is True, "a needs_research gap is not seen", m)
    check([p["governing_total"] for p in at["host_scoring"]] == [3, 6, 5], "the totals", m)
    blank = {"outcome": None, "research_needed": None, "governing_total": None, "research": None,
             "cast": None}
    check(at["host_bound"] == [blank] * 2, f"at each host_bound: {at['host_bound']}", m)
    states = [(p["research"]["state"], p["research"]["facts"]) for p in at["fact_pack"]]
    check(states == [("done", 2), ("done", 1)], f"at the packs: {states}", m)
    working = at["research_query"][0]["research"]
    check((working["state"], working["facts"]) == ("working", None), f"while working: {working}", m)


def case_34(m):
    run = Run()
    triaged(run)
    research_pass(run)
    want = [{"query": "first search None", "results": 3,
             "opened": [{"host": "first.test", "status": "fetch_failed"}]},
            {"query": "second search None", "results": 0,
             "opened": [{"host": "second.test", "status": "ok"}]}]
    got = build_view(run.events, NAMES)["progress"]["research"]["searches"]
    check(got == want, f"searches {got}", m)
    both = next(i for i, e in enumerate(run.events, 1) if e["type"] == "research_refused")
    got = build_view(run.events[:both], NAMES)["progress"]["research"]["searches"]
    check([(s["results"], s["opened"]) for s in got] == [(None, []), (None, [])], f"{got}", m)
    failed = Run()
    triaged(failed)
    research_pass(failed, fails=True)
    for label, r in (("done", run), ("failed", failed), ("researched", researched())):
        check(WHY in json.dumps(r.events), f"{label}: the probe planted nothing", m)
        for n in range(1, len(r.events) + 1):
            check(WHY not in json.dumps(build_view(r.events[:n], NAMES)),
                  f"{label}, first {n}: text from a refusal or an error", m)


def case_35(m):
    for label, outcome, gaps in (("other gaps", "proceed", ("user_can_supply",)),
                                 ("no gaps", "proceed", ()),
                                 ("not going ahead", "clarify", ("needs_research",))):
        run = Run()
        triaged(run, outcome, gaps)
        p = build_view(run.events, NAMES)["progress"]
        check((p["research_needed"], p["research"]) == (False, None), f"{label}: {p}", m)
    run = Run()
    triaged(run)
    research_pass(run, fails=True)
    run.emit("researcher_failed", "host", {"error": WHY, "reasons": [WHY]})
    got = build_view(run.events, NAMES)["progress"]["research"]
    check((got["state"], got["facts"]) == ("failed", None), f"research_invalid: {got}", m)
    for kind, stage in (("researcher_failed", None), ("intervention_failed", "intervention")):
        run = Run()
        triaged(run)
        run.emit("research_input", "researcher", {"stage": stage} if stage else {})
        run.emit(kind, "host", {"error": WHY, "reasons": [WHY]})
        view = build_view(run.events, NAMES)
        check(view["progress"]["research"]["state"] == "failed", f"{kind}: {view['progress']}", m)
        check(WHY not in json.dumps(view), f"{kind}: says why", m)


def case_36(m):
    run = researched().events
    got = [build_view(run[:i], NAMES)["progress"]["research"]
           for i, e in enumerate(run, 1) if e["type"] == "research_input"]
    check([g["stage"] for g in got] == ["pre_panel", "intervention"], f"stages {got}", m)
    check(got[1] == {"stage": "intervention", "state": "working", "searches": [], "facts": None},
          f"the second pass begins with the first one's: {got[1]}", m)
    end = build_view(run, NAMES)["progress"]
    check(end["research"]["stage"] == "intervention" and end["research"]["facts"] == 1
          and [s["query"] for s in end["research"]["searches"]] == ["first search intervention",
                                                                    "second search intervention"],
          f"at the end {end['research']}", m)
    check(end["research_needed"] is False and end["governing_total"] == 5, f"the Host's {end}", m)


async def case_37(m):
    whole, at_host = called(0), Run("20260101T000002Z-aaaa")
    at_host.host(outcome="answer_directly", direct_answer="yes")
    at_host.emit("round_trip", "host", {"est_cost_usd": 0.1, "raw_file": "0001.json"})
    at_host.end()
    async with serving() as (server, client, root):
        for run in (whole, at_host):
            write(root, run, body=ENVELOPE)
        # What a server before this change saved: no cast in its rows, and its version beside them.
        old = [{"run_id": whole.run_id, "question": "an old row", "topology": None,
                "status": "complete", "arm": None, "outcome": "proceed"}]
        with_cast = [{**old[0], "cast": []}]
        for label, rows in (("as it was saved", old), ("with a cast it never judged", with_cast)):
            (root / server.INDEX_FILE).write_text(json.dumps(
                {"version": 1, "listed": rows, "not_listed": [at_host.run_id]}))
            server._listed.clear()
            reply = await client.get("/view/runs")
            check(reply.status_code == 200, f"an old index, {label}: {reply.status_code}", m)
            got = {r["run_id"]: (r["question"], r["cast"]) for r in reply.json()["runs"]}
            want = {whole.run_id: ("the question as asked", CAST),
                    at_host.run_id: ("the question as asked", [])}
            check(got == want, f"{label}: {got}", m)
            saved = json.loads((root / server.INDEX_FILE).read_text())
            check(saved["version"] > 1 and len(saved["listed"]) == 2, f"{label}: not rebuilt", m)
        check((await client.get("/view/roster")).json() == (await client.get("/view/runs")).json()
              ["roster"], "the roster alone differs from the list's", m)


def case_38(m):
    bios = dict(re.findall(r'^  (\w+): "(.*)",$', SCENES.read_text(encoding="utf-8").split(
        "const BIO = {", 1)[1].split("};", 1)[0], re.M))
    check(set(bios) == set(NAMES), f"not the roster: {set(bios) ^ set(NAMES)}", m)
    check(all(b.strip() for b in bios.values()), "an empty bio", m)
    serves = {"app.py", "scripts/view_probe.py", "scripts/ask_probe.py"}  # the route, and the probes
    read = 0
    for top in ("app.py", "choir", "core", "corpus_kit", "demo", "dossiers", "epistemic", "host",
                "prompts", "research", "retrieval", "scripts"):
        for path in [ROOT / top] if top.endswith(".py") else (ROOT / top).rglob("*"):
            if not path.is_file() or path.suffix not in (".py", ".md", ".json", ".txt"):
                continue
            name, read = path.relative_to(ROOT).as_posix(), read + 1
            if name in serves:
                continue
            source = path.read_text(encoding="utf-8", errors="ignore")
            check("scenes.js" not in source, f"{name} names scenes.js", m)
            check(not any(b in source for b in bios.values()), f"{name} holds a bio", m)
    check(read > 100, f"only {read} files read", m)


async def case_39(m):
    source = SCENES.read_text(encoding="utf-8")
    urls = [u for u in re.findall(r"(?:https?:)?//[\w.-]+\.\w+", source)]
    check(not urls, f"scenes.js names {urls}", m)
    check(not re.search(r"\b(fetch|XMLHttpRequest|import|WebSocket|sendBeacon)\b", source),
          "scenes.js can ask for something", m)
    async with serving() as (_, client, _root):
        reply = await client.get("/view/scenes.js")
        check(reply.status_code == 200 and reply.text == source, f"served: {reply.status_code}", m)
        check("javascript" in reply.headers["content-type"], reply.headers["content-type"], m)


# ---------------------------------------------------------------- 10d


def case_40(m):
    run = Run().host()
    for f in CAST:
        run.bind(f)

    def retry(role, fid, attempt, of=3, wait=5):
        run.emit("round_trip_retry", role, {"trip": 1, "error_class": WHY, "status": 503,
                 "code": WHY, "wait_s": wait, "wait_source": "config", "attempt": attempt, "of": of}, fid)

    def now():
        view = build_view(run.events, NAMES)
        check(WHY not in json.dumps(view), f"after event {len(run.events)}: an error's text", m)
        got = view["retrying"]
        return got and [(r["role"], r["figure_id"], r["attempt"], r["of"], r["wait_s"]) for r in got]

    def expect(want, label):
        got = now()
        check(got == want, f"{label}: {got}", m)
    expect(None, "nobody waits")
    retry("figure", A, 1)
    expect([("figure", A, 1, 3, 5)], "one waits")
    retry("figure", B, 1)
    retry("oracle", C, 1, 1, 2)
    expect([("figure", A, 1, 3, 5), ("figure", B, 1, 3, 5), ("oracle", C, 1, 1, 2)], "three at once")
    retry("figure", A, 2, wait=15)
    expect([("figure", B, 1, 3, 5), ("oracle", C, 1, 1, 2), ("figure", A, 2, 3, 15)], "a second try")
    run.emit("round_trip", "figure", {"est_cost_usd": 0.1}, A)
    expect([("figure", B, 1, 3, 5), ("oracle", C, 1, 1, 2)], "the answer clears it")
    run.emit("round_trip", "figure", {"est_cost_usd": 0.1}, C)
    expect([("figure", B, 1, 3, 5), ("oracle", C, 1, 1, 2)], "another seat's answer does not")
    run.emit("round_trip_failed", "figure", {"error": WHY, "attempts": 4}, B)
    run.emit("figure_failed", "figure", {"failure_class": "transient_exhausted", "error": WHY}, B)
    run.emit("figure_cancelled", "figure", {"reason": "cancelled_by_hard_fail"}, C)
    expect(None, "a lost lane and a cancelled one")
    run.emit("editor_bound", "editor")
    retry("editor", None, 1)
    expect([("editor", None, 1, 3, 5)], "the Editor")
    run.emit("budget_exhausted", "editor", {"spent_usd": 1, "cap_usd": 1})
    expect(None, "the budget stopped it")
    retry("editor", None, 2)
    run.end("run_aborted", reason="client disconnected")
    expect(None, "the run is over")
    old = Run().host()
    old.bind(A)
    old.emit("round_trip_retry", "figure", {"trip": 1, "wait_s": 2}, A)  # before 10d: no number
    got = build_view(old.events, NAMES)["retrying"]
    check(got == [{"role": "figure", "figure_id": A, "attempt": None, "of": None, "wait_s": 2,
                   "kind": "busy"}],
          f"an older event: {got}", m)


def case_41(m):
    """A grounded turn that says what its texts do not settle reads as grounded everywhere."""
    words = {"looked_for": "a rule for pensions", "not_found": "any such rule"}
    for status in ("grounded", "insufficient_corpus_basis"):
        run = Run().host("hub_and_spoke")
        run.bind(A)
        run.speak(A, status=status, insufficiency=words)
        view = build_view(run.events, NAMES)
        said = view["turns"][0]["said"]
        check((said["status"], said["insufficiency"]) == (status, words), f"{status}: {said}", m)
        line = json.dumps(veneer.script(view)["turns"][0]["declares"])
        plain = Run().host("hub_and_spoke")
        plain.bind(A)
        plain.speak(A)
        same = line == json.dumps(veneer.script(build_view(plain.events, NAMES))["turns"][0]["declares"])
        check(same == (status == "grounded"), f"{status}: the line {line}", m)
    page = PAGE.read_text(encoding="utf-8")
    for text in ("Grounded, and says what its texts do not settle", "What its texts do not settle",
                 "The model’s server is busy. Trying again"):
        check(text in page, f"the page never says {text!r}", m)


# ---------------------------------------------------------------- 10-F: the About screen

DOCS, ABOUT = ROOT / "docs", ROOT / "frontend" / "about"
MAPS = ("senses", "works", "built")
POLICY = ("default-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'")
SKIN_FILES = ("/about/skin.css", "/view/avatars.js", "/view/scenes.js", "/about/skin.js")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"


async def case_43(m):
    types = {"senses/": "text/html",
             "senses/data.json": "application/json", "works/": "text/html",
             "works/data.json": "application/json", "built/": "text/html",
             "built/data.json": "application/json", "built/built.svg": "image/svg+xml", "readme": "text/html",
             "docs/images/debate.png": "image/png", "docs/built/built.svg": "image/svg+xml",
             "docs/images/report.png": "image/png",
             "README.md": "text/markdown", "skin.css": "text/css", "skin.js": "text/javascript",
             "lib/marked.min.js": "text/javascript", "lib/mermaid.min.js": "text/javascript",
             "lib/LICENSE-marked.txt": "text/plain", "lib/LICENSE-mermaid.txt": "text/plain"}
    async with serving() as (server, client, _):
        check(set(server.ABOUT) == set(types), f"routes {set(server.ABOUT) ^ set(types)}", m)
        # The README's pictures, by the links it has, resolve from /about/readme to a route here.
        pictures = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", (ROOT / "README.md").read_text(encoding="utf-8"))
        check(len(pictures) == 3 and all(p in server.ABOUT for p in pictures), f"README pictures {pictures}", m)
        for path, kind in types.items():
            reply = await client.get(f"/about/{path}")
            got = reply.status_code, reply.headers.get("content-type", "").split(";")[0]
            check(got == (200, kind), f"{path}: {got}", m)
            check(reply.headers.get("content-security-policy") == POLICY, f"{path}: no policy", m)
            check((await client.post(f"/about/{path}")).status_code == 405, f"{path}: takes a POST", m)
        for path in ("senses", "works", "built"):
            reply = await client.get(f"/about/{path}?run=x")
            got = reply.status_code, reply.headers.get("location")
            check(got == (307, f"/about/{path}/?run=x"), f"{path}: {got}", m)
            check(reply.headers.get("content-security-policy") == POLICY, f"{path}: no policy", m)
        # The first three name files that exist, from frontend/about/ or from the root.
        for path in ("lib/README.md", "%2e%2e/view.html", "%2e%2e/%2e%2e/app.py", "..%2fview.html",
                     "run/%2e%2e/%2e%2e/%2e%2e/app.py", "run/index.html", "senses/index.html",
                     "readme.html", "", "nothing", "skin.css/", "%2fetc%2fhosts", "lib/", "docs/images/",
                     "docs/LICENSE", "built/components.json", "docs/built/index.html"):
            reply = await client.get(f"/about/{path}")
            check(reply.status_code == 404, f"/about/{path}: {reply.status_code}", m)


async def case_44(m):
    files = [p for p in DOCS.rglob("*") if p.is_file()]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    async with serving() as (_, client, _root):
        for name in MAPS:
            page = (await client.get(f"/about/{name}/")).text
            tags = re.findall(r"<(?:link|script|img)\b[^>]*>", page)
            away = [t for t in tags if re.search(r"""(?:href|src)=["']?(?:https?:)?//""", t)]
            check(not away, f"{name}: {away}", m)
            source = (DOCS / name / "index.html").read_text(encoding="utf-8")
            for file in SKIN_FILES:
                check(page.count(f'"{file}"') == 1, f"{name}: {file} {page.count(file)} times", m)
                check(file not in source, f"{name}: the file in docs/ holds {file}", m)
            check(page.rstrip().endswith("</body>\n</html>"), f"{name}: the page's end is gone", m)
            check((await client.get(f"/about/{name}/data.json")).content
                  == (DOCS / name / "data.json").read_bytes(), f"{name}: other data", m)
    after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    check(before == after, "serving changed a file in docs/", m)


async def case_46(m):
    async with serving() as (server, client, root):
        kept = dict(server.ABOUT)
        try:
            for name in MAPS:
                whole = (DOCS / name / "index.html").read_text(encoding="utf-8")
                for label, text in (("no </body>", whole.replace("</body>", "")),
                                    ("two", whole.replace("</body>", "</body></body>"))):
                    (root / "page.html").write_text(text, encoding="utf-8")
                    server.ABOUT[f"{name}/"] = root / "page.html"
                    reply = await client.get(f"/about/{name}/")
                    check(reply.status_code == 500, f"{name}, {label}: {reply.status_code}", m)
                    check("<html" not in reply.text, f"{name}, {label}: the page is served", m)
        finally:
            server.ABOUT.clear()
            server.ABOUT.update(kept)


def case_47(m):
    bios = SCENES.read_text(encoding="utf-8").split("const BIO = {", 1)[1].split("};", 1)[0]
    pictures = AVATARS.read_text(encoding="utf-8").split("const PIC={", 1)[-1]
    for name, key in (("senses", "F"), ("works", "R")):
        data = json.loads((DOCS / name / "data.json").read_text(encoding="utf-8"))
        ids = [f["id"] for f in data[key]]
        check(ids and set(ids) == set(NAMES), f"{name}: not the roster: {set(ids) ^ set(NAMES)}", m)
        for f in ids:
            check(re.search(rf"^{f}:\(\)=>", pictures, re.M), f"{name}: no portrait for {f}", m)
            check(re.search(rf'^  {f}: ".+",$', bios, re.M), f"{name}: no bio for {f}", m)
    skin = (ABOUT / "skin.js").read_text(encoding="utf-8")
    check("AV.person(f)" in skin and "BIO[b.dataset.face]" in skin,
          "the skin draws its portraits or bios from somewhere else", m)


def run_js(code: str):
    """What `code` leaves in OUT, or a Skip without an engine."""
    engine = shutil.which("node") or shutil.which("jsc") or (JSC if Path(JSC).is_file() else None)
    if engine is None:
        return Skip("no JavaScript engine here")
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "probe.js"
        file.write_text(f"{code}\n(typeof print=='function'?print:console.log)(JSON.stringify(OUT))",
                        encoding="utf-8")
        done = subprocess.run([engine, str(file)], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError((done.stdout + done.stderr)[-900:])
    return json.loads(done.stdout)


def case_49(m):
    lib = ABOUT / "lib"
    recorded = dict(re.findall(r"^\| `([\w.]+)` .*`([0-9a-f]{64})` \|$",
                               (lib / "README.md").read_text(encoding="utf-8"), re.M))
    check(set(recorded) == {p.name for p in lib.glob("*.js")}, f"recorded: {sorted(recorded)}", m)
    for name, sha in recorded.items():
        got = hashlib.sha256((lib / name).read_bytes()).hexdigest()
        check(got == sha, f"{name}: {got}", m)


# ---------------------------------------------------------------- P10-J: the docs hold together

LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
PAGE_NAME = re.compile(r"(?:docs/[\w./-]+\.md|\b[A-Z][A-Z0-9_]+\.md)\b")


def slugs(text: str) -> set[str]:
    """GitHub's heading anchors: lower case, punctuation out but - and _, spaces to -, repeats numbered."""
    seen: dict[str, int] = {}
    out, fenced = set(), False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        heading = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if fenced or not heading:
            continue
        words = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.group(1))
        words = re.sub(r"<[^>]+>", "", words).replace("`", "").replace("*", "")
        slug = re.sub(r"[^\w\- ]", "", words.lower()).replace(" ", "-")
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        out.add(slug if n == 0 else f"{slug}-{n}")
    return out


def case_80(m):
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    links = 0
    for page in pages:
        text = page.read_text(encoding="utf-8")
        bare = re.sub(r"(?ms)^```.*?^```", "", text)
        for target in LINK.findall(bare):
            if re.match(r"[a-z][a-z0-9+.-]*:", target):
                continue  # another site, or mail
            links += 1
            path, _, anchor = target.partition("#")
            file = (page.parent / path).resolve() if path else page
            where = f"{page.relative_to(ROOT)} → {target}"
            if not file.exists() or ROOT not in file.parents:  # a folder is a page on GitHub too
                m.append(f"{where}: no such file")
            elif anchor and file.suffix == ".md" and anchor not in slugs(file.read_text(encoding="utf-8")):
                m.append(f"{where}: no such heading")
    homes = [ROOT, ROOT / "docs", ROOT / ".claude", ROOT / "frontend" / "about" / "lib"]
    code = [f for f in ROOT.rglob("*") if f.is_file() and f.suffix in (".py", ".js", ".html", ".sh", ".css")
            and not {"spikes", ".venv", "_tmp", "traces", "data", ".git", "node_modules"} & set(f.relative_to(ROOT).parts)]
    code += [*(ROOT / "prompts").glob("*.md"), ROOT / ".claude" / "CLAUDE.md"]
    named = 0
    for f in code:
        for name in PAGE_NAME.findall(f.read_text(encoding="utf-8", errors="replace")):
            named += 1
            ok = (ROOT / name).is_file() if "/" in name else any((h / name).is_file() for h in homes)
            check(ok, f"{f.relative_to(ROOT)} names {name}, which doesn't exist", m)
    check(links > 30 and named > 10, f"only {links} links and {named} names: the reader is broken", m)
    return f"{links} links in {len(pages)} pages · {named} page names in {len(code)} files"


# A link to the run page: run/ after a / or a ../, where a link ends or names one of its two files. Not the
# app's /run/<id>/respond, which is a route of its own.
RUN_PAGE = re.compile(r"(?:\.\./|/)run/(?=[\"'`)\s#?]|index\.html|avatars\.js|$)", re.M)


def case_81(m):
    check(not (ROOT / "docs" / "run").exists(), "the folder docs/run exists", m)
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    files = [f for f in tracked.decode().split("\0") if f.endswith((".html", ".py", ".md", ".js"))
             and not f.startswith("docs/AGENT_CHOIR_V2_") and (ROOT / f).is_file()]
    for f in files:
        for n, row in enumerate((ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if RUN_PAGE.search(row):
                m.append(f"{f}:{n} links to the run page")
    check(len(files) > 100, f"only {len(files)} files: the list is broken", m)
    return None


# ---------------------------------------------------------------- P11-A_12: every page's script parses


# The parser: node's --check when node is here, else JavaScriptCore's own checkSyntax. Each parses a whole file as
# a script and runs none of it. Chosen once, so the case's line can say which ran.
NODE = shutil.which("node")
JSC_HERE = shutil.which("jsc") or (JSC if Path(JSC).is_file() else None)
JS_PARSER = "node --check" if NODE else "jsc checkSyntax" if JSC_HERE else None
SCRIPT = re.compile(r"<script(\s[^>]*)?>(.*?)</script>", re.S | re.I)  # to the first </script>, as a browser reads
CANARY = "(a name declared twice)"


def parse(sources: dict[str, str]) -> dict[str, tuple[str, int | None]]:
    """The error of each source that does not parse, and its line, by JS_PARSER: parsed whole, none of it run."""
    with tempfile.TemporaryDirectory() as tmp:
        files = {name: Path(tmp) / f"{i}.js" for i, name in enumerate(sources)}
        for name, file in files.items():
            file.write_text(sources[name], encoding="utf-8")
        if NODE:
            errors = {}
            for name, file in files.items():
                done = subprocess.run([NODE, "--check", str(file)], capture_output=True, text=True, timeout=60)
                if done.returncode:
                    line = re.search(rf"{re.escape(str(file))}:(\d+)", done.stderr)
                    said = re.search(r"^\w*Error: .*$", done.stderr, re.M)
                    errors[name] = (said.group(0) if said else done.stderr.strip()[-300:],
                                    int(line.group(1)) if line else None)
            return errors
        driver = Path(tmp) / "driver.js"
        driver.write_text(f"const F={json.dumps({n: str(f) for n, f in files.items()})},OUT={{}};\n"
                          "for(const n in F)try{checkSyntax(F[n])}catch(e){OUT[n]=[String(e),e.line??null]}\n"
                          "print(JSON.stringify(OUT))", encoding="utf-8")
        done = subprocess.run([JSC_HERE, str(driver)], capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise RuntimeError((done.stdout + done.stderr)[-900:])
    return {name: tuple(error) for name, error in json.loads(done.stdout).items()}


def case_84(m):
    if JS_PARSER is None:
        return Skip("no JavaScript engine here")
    sources = {}
    for page in sorted([*(ROOT / "frontend").rglob("*.html"), *DOCS.rglob("*.html")]):
        name = str(page.relative_to(ROOT))
        inline = [(attrs.strip(), body) for attrs, body in SCRIPT.findall(page.read_text(encoding="utf-8"))
                  if not re.search(r"\bsrc\s*=", attrs)]
        for attrs, _ in inline:
            check(not attrs, f"{name}: an inline <script {attrs}>, which this case cannot parse as a plain script", m)
        if inline:  # one realm sees a page's scripts one after another; a ; between keeps two from joining
            sources[name] = "\n;\n".join(body for _, body in inline)
    sources |= {str(f.relative_to(ROOT)): f.read_text(encoding="utf-8") for f in sorted((ROOT / "frontend").rglob("*.js"))}
    sources[CANARY] = "let twice = 1;\nlet twice = 2;\n"
    errors = parse(sources)
    check(CANARY in errors, f"{JS_PARSER} passed a name declared twice: it is not parsing", m)
    for name, (said, line) in errors.items():
        if name != CANARY:
            text = sources[name].splitlines()[line - 1].strip()[:90] if line else "?"
            m.append(f"{name}: {said} (line {line} of its scripts: {text})")
    check(len(sources) >= 11 and "frontend/view.html" in sources, f"only {sorted(sources)}: the list is broken", m)
    return None


# ---------------------------------------------------------------- P11-A_15: a debate turn reads in order


POSITIONS = {A: "Duty is owed to the city before the self.", B: "The self must be known before any duty.",
             C: "Love is the fulfilling of the law.", D: "Every battle is won before it is fought."}
MARCUS = "Duty comes first, and it is learned."
JUNG_CLAIM = "Duty without self-knowledge is only obedience."
# Marcus's moves in the order the page draws them: the label, whom it answers, and the words a reply follows, if any
MOVES = [("Answers the question from", B, "He owes it to the cosmos, the greater city."), ("Withdraws", A, None),
         ("Agrees with", C, None), ("Asks", D, "Is a war won by duty?"),
         ("Challenges", B, "Self-knowledge needs a city to be known in."), ("Answers the challenge from", B, None)]


def debate_turn():
    """The page's msg() of a token-ring turn with every kind of move. Jung (round 2, seat 1) asks Marcus a question
    and challenges him; Marcus (seat 2) answers, withdraws, agrees with Paul, asks Sun Tzu, challenges Jung and
    responds to Jung's challenge. And moved() of a challenge id that no turn holds."""
    r = Run().host()
    for f in CAST:
        r.bind(f)
    for f in CAST:
        r.speak(f, position=POSITIONS[f])
    r.round_end(1, CAST, "round_1_blind")
    r.bind(B, 2, 1)
    r.speak(B, 2, 1, position="Jung holds.", challenges=[{"to": A, "claim": JUNG_CLAIM, "quote": "before the self"}],
            question={"to": A, "text": "What does one owe who has no city?", "quote": "owed to the city",
                      "from_challenge": None})
    r.bind(A, 2, 2)
    r.speak(A, 2, 2, position=MARCUS, answer={"question_id": "q2.1", "text": MOVES[0][2]},
            withdrawals=[{"quote": "before the self"}],
            stances=[{"to": C, "relation": "agrees", "quote": "the fulfilling of the law"}],
            question={"to": D, "text": MOVES[3][2], "quote": "won before it is fought", "from_challenge": None},
            challenges=[{"to": B, "claim": MOVES[4][2], "quote": "known before any duty"}],
            challenge_moves=[{"challenge_id": "c2.1.1", "move": "respond"}])
    view = build_view(r.events, NAMES)
    return view, drawn(
        f"V={json.dumps(view)};S={json.dumps(veneer.script(view))};"
        "const age=()=>0,entry=(c,a,s)=>`class=\"${c}\" style=\"${s}\"`,disc=()=>'';"
        "const OUT={turn:msg(V.turns.at(-1),false),lost:moved({challenge_id:'c9.9.9',move:'close',notice:null}),"
        "closed:moved({challenge_id:'c2.1.1',move:'close',notice:null}),"  # Jung closing his own challenge
        "lines:S.turns.at(-1)};const x=V.turns.at(-1).said.stances[0],L=t=>({voice:'figure',parts:[{text:t}],own:null});"
        "OUT.hand={words:quoted(x,L('Well said, '+short(x.to)+'.'),'Agrees with'),other:quoted(x,L('As Jung said.'),'Agrees with'),"
        "printed:quoted(x,{voice:'figure',parts:[],own:{shown:'Thou sayest well.',source:'s',to:null}},'Agrees with')};",
        *NAMING, "flag", "lab", "own", "parts", "say", "lines", "settles", "lacking", "declared", "block", "voiceNames", "toWhom",
        "RELATION", "MOVE", "MOVED", "DECLARED",
        functions=("words", "raised", "quoted", "answers", "moved", "ended", "msg"))


def moves(html) -> list[str]:
    """A turn's move blocks, each from its <div class="mv" to the next (the last to the turn's end)."""
    return html.split('<div class="mv"')[1:]


def case_85(m):
    view, got = debate_turn()
    if isinstance(got, Skip):
        return got
    html = got["turn"]
    first = html.find('<div class="mv"')
    check(0 <= html.find(MARCUS) < first, f"the position is not before the first move: {plain_text(html)[:160]}", m)
    labels = [re.sub(r"<[^>]*>", "", re.search(r'<p class="lab">(.*?)</p>', b).group(1)) for b in moves(html)]
    want = [label for label, _, _ in MOVES]
    check([x.split(" ")[0] for x in labels] == [x.split(" ")[0] for x in want] and
          all(x.startswith(w) for x, w in zip(labels, want)), f"the moves' order: {labels}", m)
    depth, nested = 0, []
    for tag in re.findall(r'<div class="mv"|<div\b|</div>', html):  # a block never inside another
        if tag == '<div class="mv"':
            nested += [depth] if depth else []
            depth = 1
        elif depth:
            depth += 1 if tag == "<div" else -1
    check(not nested, f"a move block inside another, {len(nested)} times", m)
    return None


def case_86(m):
    view, got = debate_turn()
    if isinstance(got, Skip):
        return got
    blocks, seats = moves(got["turn"]), [c["figure_id"] for c in view["cast"]]
    check(len(blocks) == len(MOVES), f"{len(blocks)} move blocks, not {len(MOVES)}", m)
    for b, (label, to, reply) in zip(blocks, MOVES):
        colour = re.match(r' style="([^"]*)"', b)
        check(colour and colour.group(1) == f"--c:var(--s{seats.index(to) % 4})",
              f"{label}: the rule's colour {colour and colour.group(1)}, not {to}'s", m)
        at = [b.find('<p class="lab">'), b.find('<div class="lead">'), b.find('class="ref"'),
              b.find(f">{reply}<") if reply else len(b)]
        lead = label != MOVES[-1][0]  # the script has a line for every move but a challenge move
        check(at[0] == b.find(">") + 1 and (at[0] < at[1] < at[2] if lead else at[1] == -1) and 0 < at[2] < at[3],
              f"{label}: label, line, quote, reply at {at}", m)
    css = re.search(r"\.mv\{([^}]*)\}", PAGE.read_text(encoding="utf-8"))
    rule = css.group(1) if css else ""
    check(all(x in rule for x in ("22px", "border-left:3px solid var(--c", "border-radius:0")),
          f"the block's rule: {rule}", m)
    return None


def case_87(m):
    view, got = debate_turn()
    if isinstance(got, Skip):
        return got
    last, plain = moves(got["turn"])[-1], plain_text(got["turn"])
    check(f"Answers the challenge from {NAMES[B]} (round 2)" in plain_text(last) and
          f"<q>{JUNG_CLAIM}</q>" in last, f"the challenge move: {plain_text(last)[:160]}", m)
    check(not re.search(r"\b[cq]\d+\.\d", plain), f"an id in the turn: {re.findall(r'[cq]\d+[.\d]+', plain)}", m)
    check(plain_text(got["lost"]).startswith("Closes challenge c9.9.9"), f"an id no turn holds: {got['lost']}", m)
    seats = [c["figure_id"] for c in view["cast"]]  # P11-A_15b: a close names the figure challenged, in its colour
    check(plain_text(got["closed"]).startswith(f"Closes its challenge to {NAMES[A]} (round 2)")
          and got["closed"].startswith(f'<div class="mv" style="--c:var(--s{seats.index(A) % 4})">')
          and f"<q>{JUNG_CLAIM}</q>" in got["closed"], f"a close: {got['closed']}", m)
    return None


def case_88(m):
    view, got = debate_turn()
    if isinstance(got, Skip):
        return got
    heads = [plain_text(re.search(r'<p class="lab">(.*?)</p>', b).group(1)) for b in moves(got["turn"])]
    want = [f"Answers the question from {NAMES[B]}", "Withdraws", "Agrees with", "Asks", "Challenges",
            f"Answers the challenge from {NAMES[B]} (round 2)"]
    check(heads == want, f"the labels: {heads}", m)
    lines = got["lines"]  # the kinds this turn holds, so that each is met
    kinds = {"a printed line with its to": (lines["stances"][0] or {}).get("own", {}).get("to", {}).get("figure_id") == C,
             "a scripted line with {to}": any(p.get("figure_id") == D for p in (lines["question"] or {}).get("parts", [])),
             "a line that names nobody": B not in json.dumps(lines["answer"]) and "Jung" not in json.dumps(lines["answer"])}
    check(all(kinds.values()), f"the turn lacks a kind: {kinds}", m)
    hand = {k: plain_text(re.search(r'<p class="lab">(.*?)</p>', v).group(1)) for k, v in got["hand"].items()}
    check(hand == {"words": "Agrees with", "other": f"Agrees with {NAMES[C]}", "printed": f"Agrees with {NAMES[C]}"},
          f"a line in words, another's name, a printed line with no to: {hand}", m)
    check(all(f"--c:var(--s" in b[:40] for b in moves(got["turn"])), "a block without its addressee's colour", m)
    return None


# ---------------------------------------------------------------- P11-A_16: the ask box


TITLE = "What would you ask a panel of history’s brightest?"
CAPTIONS = {"length": "Answer length", "stance": "Debating style"}
# Each choice's picture, as the owner approved it; and the colour of each track's choice
PICTURES = {"one_paragraph": "paragraph", "three_paragraphs": "page", "short_essay": "book",
            "collegiate": "handshake", "adversarial": "swords"}
TRACK = {("length", "one_paragraph"): "wall", ("length", "three_paragraphs"): "wall", ("length", "short_essay"): "wall",
         ("stance", "collegiate"): "ok", ("stance", "adversarial"): "hot"}


def css_rules(source) -> list[tuple[list[str], dict[str, str]]]:
    """The page's style sheet as (selectors, declarations), in order. A rule inside @media is read as one outside it,
    which is all these cases need: the one @media rule they mean is matched as text."""
    sheet = re.sub(r"/\*.*?\*/", "", source[source.index("<style>") + 7:source.index("</style>")], flags=re.S)
    out = []
    for head, body in re.findall(r"([^{}]+)\{([^{}]*)\}", sheet):
        decls = dict(d.split(":", 1) for d in (x.strip() for x in body.split(";")) if ":" in d)
        out.append((selector_list(head), {k.strip(): v.strip() for k, v in decls.items()}))
    return out


def selector_list(head) -> list[str]:
    """A selector list split at its commas outside brackets: :has(…), :not(…) and :is(…) hold their own."""
    selectors, depth, part = [], 0, ""
    for ch in head.strip():
        depth += (ch in "([") - (ch in ")]")
        if ch == "," and depth == 0:
            selectors.append(part.strip())
            part = ""
        else:
            part += ch
    selectors.append(part.strip())
    return [s for s in selectors if s]


def specificity(selector) -> tuple[int, int, int]:
    """Enough for the selectors these cases weigh: ids; classes, attributes and pseudo-classes; elements. As in
    Selectors 4, :not(), :is() and :has() count as their most specific argument, and :where() as nothing (16b)."""
    total, rest = (0, 0, 0), selector
    while found := re.search(r":(not|is|has|where)\(", rest):
        depth, end = 1, found.end()
        while depth:
            depth += (rest[end] == "(") - (rest[end] == ")")
            end += 1
        if found.group(1) != "where":
            best = max(specificity(a) for a in selector_list(rest[found.end():end - 1]))
            total = tuple(x + y for x, y in zip(total, best))
        rest = rest[:found.start()] + rest[end:]
    plain = rest.replace("::", " ")
    return (total[0] + plain.count("#"), total[1] + plain.count(".") + plain.count("[") + plain.count(":"),
            total[2] + len(re.findall(r"(?:^|[\s>~+(])([a-z]+)", plain)))


def case_89(m):
    source = PAGE.read_text(encoding="utf-8")
    home = source[source.index('<section id="home"'):]
    h1 = re.search(r"<h1>(.*?)</h1>", home).group(1)
    words = re.sub(r"\s+", " ", re.sub(r"<br>", " ", h1)).strip()
    check(words == TITLE, f"the title: {words!r}", m)
    check(h1 == "What would you ask a panel<br> of history’s brightest?", f"not broken after panel: {h1!r}", m)
    check(re.search(r"@media\(max-width:599px\)\{[^{}]*?#home h1 br\{display:none\}", source),
          "the break is not hidden below 600px", m)
    home_h1 = [d for sels, d in css_rules(source) if "#home h1" in sels]
    check(any(d.get("font-style") == "italic" and d.get("text-align") == "center"
              and d.get("font-size") == "clamp(32px,4.6vw,50px)" for d in home_h1), f"centred, italic, its size: {home_h1}", m)


def case_90(m):
    source = PAGE.read_text(encoding="utf-8")
    box = source[source.index('<div class="box">'):source.index('<div id="askstat"')]
    for fid, caption in CAPTIONS.items():
        group = re.search(rf'<fieldset id="{fid}" ([^>]*)>(.*?)</fieldset>', box)
        check(group, f"no fieldset {fid}", m)
        if not group:
            continue
        named = re.search(r'aria-label="([^"]*)"', group.group(1))
        check(named and named.group(1) == caption, f"{fid}: its name {named and named.group(1)!r}", m)
        check(re.fullmatch(rf'<div class="stops"></div><span class="mark"></span><span class="cap" aria-hidden="true">'
                           rf'{caption}</span>',
                           group.group(2)), f"{fid}: the track, its icon, then its caption: {group.group(2)!r}", m)
    for gone_ in ("Length of the answer", "How the panel debates"):
        check(gone_ not in source, f"still there: {gone_}", m)
    cap = [d for sels, d in css_rules(source) if ".cap" in sels]
    check(cap and cap[0].get("border-top") == "1px solid var(--line)" and cap[0].get("font-size") == "11px"
          and cap[0].get("margin-top") == "4px" and cap[0].get("padding-top") == "2px"
          and cap[0].get("color") == "var(--soft)" and cap[0].get("text-align") == "center", f"the caption: {cap}", m)
    pick = [d for sels, d in css_rules(source) if ".pick" in sels]  # the caption under the track, as wide as it
    check(pick and pick[0].get("grid-template-columns") == "auto auto", f"the caption's column: {pick}", m)


def case_91(m):
    """The icon follows the checked radio in CSS (:has), so whatever checks it (a click, setLevel, setStance or
    openAsk's defaults) shows the right one. For each choosable stop, the rules keyed on it are read off the page."""
    source = PAGE.read_text(encoding="utf-8")
    made = {f: re.search(rf"querySelector\('#{f} \.stops'\)\.innerHTML = (.*?(?:\n  \+ .*?)?);\n", source).group(1)
            for f in CAPTIONS}
    got = run_js(page_js("LENGTH", "STANCE", "MARK", "ICON", "marks") + "\nconst OUT={stops:{length:" + made["length"]
                 + ",stance:" + made["stance"] + "},marks:{length:marks(LENGTH),stance:marks(STANCE)},ICON,MARK};")
    if isinstance(got, Skip):
        return got
    check(re.search(r"document\.querySelector\('#length \.mark'\)\.innerHTML = marks\(LENGTH\);", source)
          and re.search(r"document\.querySelector\('#stance \.mark'\)\.innerHTML = marks\(STANCE\);", source),
          "the icons are not put beside the tracks", m)
    rules = css_rules(source)
    hidden = [d for sels, d in rules if ".pick .mark svg" in sels]
    check(hidden and hidden[0].get("display") == "none" and hidden[0].get("color") == "var(--tc)"
          and hidden[0].get("width") == hidden[0].get("height") == "22px", f"the icons: {hidden}", m)
    tc_uses = {sel: d for sels, d in rules for sel in sels if "var(--tc)" in " ".join(d.values())}
    for sel, prop in ((".stops label::after", "background"), (".stops input", "border"),
                      (".stops input:checked", "background")):
        check("var(--tc)" in tc_uses.get(sel, {}).get(prop, ""), f"{sel} does not take the track's colour", m)
    count = 0
    for f in CAPTIONS:
        stops, svgs = got["stops"][f], dict(re.findall(r'<svg data-for="(\w+)"[^>]*>(.*?)</svg>', got["marks"][f]))
        check(all('aria-hidden="true"' in x for x in re.findall(r"<svg[^>]*>", got["marks"][f])),
              f"{f}: an icon screen readers would read", m)
        choosable = [v for v, off in re.findall(r'value="(\w+)"( disabled)?', stops) if not off]
        for v in choosable:
            count += 1
            here = {f"#{f}", ".pick"}  # what the fieldset is: its id, its class
            shown = {x for sels, d in rules if d.get("display") == "block" for sel in sels
                     for (on, val, x) in re.findall(r"^(#\w+|\.pick):has\(\[value=(\w+)\]:checked\) \[data-for=(\w+)\]$", sel)
                     if on in here and val == v and x in svgs}
            check(shown == {v}, f"{f} at {v}: the icons shown {sorted(shown)}", m)
            check(v in PICTURES and svgs.get(v) == got["ICON"].get(PICTURES[v]), f"{f} at {v}: not the "
                                                                                 f"{PICTURES.get(v, 'picture of any choice')}", m)
            colour = [(specificity(sel), i, d["--tc"]) for i, (sels, d) in enumerate(rules) if "--tc" in d
                      for sel in sels if sel in here | {f"{x}:has([value={v}]:checked)" for x in here}]
            want = TRACK.get((f, v), "(no choice of the brief's)")
            check(colour and max(colour)[2] == f"var(--{want})", f"{f} at {v}: the track is {colour and max(colour)[2]}, "
                                                                 f"not var(--{want})", m)
    check(count == len(TRACK), f"{count} choosable stops, not {len(TRACK)}", m)
    last = got["stops"]["length"][got["stops"]["length"].rindex("<label"):]
    check('<label class="off" title="Not available"><input type="radio" name="detail" value="full_essay" disabled>' in last,
          f"Full essay is not disabled: {last}", m)
    check(".stops .off span{opacity:.75}.stops .off input{border-color:var(--line);background:var(--tint)}" in source,
          "Full essay is not greyed as before", m)
    return None


def case_92(m):
    source = PAGE.read_text(encoding="utf-8")
    check(not re.search(r"\.two\b|class=\"[^\"]*\btwo\b", source), "the two-way switch is still there", m)
    # every rule that could reach a stance's stop: a label in the track, the track, either fieldset or the two of them.
    # A pseudo-element draws the track itself, and the focus outline stays
    boxed = []
    for sels, d in css_rules(source):
        for sel in sels:
            last = re.split(r"[\s>~+]+", sel.strip())[-1]
            reaches = not re.search(r"::|:focus", last) and (
                re.match(r"label\b", last) and re.search(r"#stance|\.stops|\.pick|^label", sel)
                or re.match(r"(#stance|#length|\.picks?|\.stops)(?![\w-])", last))
            if reaches:
                for prop, value in d.items():
                    if prop.startswith("border") and value not in ("0", "none") or prop in ("background", "box-shadow"):
                        boxed.append(f"{sel} {{{prop}:{value}}}")
    check(not boxed, f"a border or box: {boxed}", m)
    pick = [d for sels, d in css_rules(source) if ".pick" in sels]
    check(pick and pick[0].get("border") == "0", "a fieldset with a border", m)


def case_93(m):
    """The question first (16b): a tall question, and the choices one low row under it, with Ask at its right."""
    source = PAGE.read_text(encoding="utf-8")
    style = source[source.index("<style>"):source.index("</style>") + 8]
    narrow = re.search(r"@media\(max-width:599px\)\{((?:[^{}]*\{[^{}]*\})*)\}", style)
    wide = css_rules(style.replace(narrow.group(0), "") if narrow else style)  # the rules at 600px and wider
    small = css_rules(f"<style>{narrow.group(1)}</style>") if narrow else []
    one = lambda rules, sel: {k: v for sels, d in rules if sel in sels for k, v in d.items()}  # later rules win
    tall = re.fullmatch(r"(\d+)px", one(wide, ".box textarea").get("min-height", ""))
    check(tall and int(tall.group(1)) >= 250, f"the question's min-height: {one(wide, '.box textarea').get('min-height')}", m)
    check(re.search(r'<div class="ask"><div class="picks"><fieldset id="length" [^>]*>.*?</fieldset>'
                    r'<fieldset id="stance" [^>]*>.*?</fieldset></div><button id="send" class="go"', source),
          "not the length, then the stance, then Ask", m)
    for sel in (".ask", ".picks"):  # a row: flex, not turned to a column, centred
        d = one(wide, sel)
        check(d.get("display") == "flex" and d.get("flex-direction", "row") == "row" and d.get("align-items") == "center",
              f"{sel} is not a centred row at 600px and wider: {d}", m)
    check(one(wide, ".picks").get("gap") == "22px", f"the choices are not 22px apart: {one(wide, '.picks')}", m)
    check(one(wide, ".box .go").get("margin-left") == "auto", f"Ask is not pushed to the right: {one(wide, '.box .go')}", m)
    check(narrow, "no rule below 600px", m)
    check(one(small, ".box .go").get("width") == "100%", f"Ask is not full width below 600px: {one(small, '.box .go')}", m)
    check(one(small, ".ask").get("display") == "grid" and "grid-template-columns" not in one(small, ".ask")
          and one(small, ".picks").get("flex-direction") == "column", "below 600px, not the choices stacked over Ask", m)
    for fid, caption in CAPTIONS.items():
        group = re.search(rf'<fieldset id="{fid}" [^>]*aria-label="([^"]*)"[^>]*>.*?<span class="cap"([^>]*)>([^<]*)</span>',
                          source)
        check(group and group.group(1) == group.group(3) == caption, f"{fid}: the caption is not its name", m)
        check(group and group.group(2) == ' aria-hidden="true"', f"{fid}: a caption screen readers would read twice", m)


# the shown icon's ancestors, from its span up: (element, its id and classes)
ICON_UP = [("span", {".mark"}), ("fieldset", {"#length", "#stance", ".pick"}), ("div", {".picks"}), ("div", {".ask"}),
           ("div", {".box"}), ("div", set()), ("section", {"#home"}), ("main", {"#mid"}), ("div", {"#app"}),
           ("body", set()), ("html", set())]


def case_94(m):
    """The icon's size (16b): the rule that sizes the shown icon gives 22px, and every other rule that could reach it
    and sizes it is strictly less specific. 16's `.mark svg` tied the page's `svg:not(…)`, and won on order alone."""
    source = PAGE.read_text(encoding="utf-8")

    def compound(part, tag, names):  # the part's element and its ids and classes, its :…(…) and […] set aside
        bare = re.sub(r"\[[^\]]*\]", "", re.sub(r":[\w-]+(\((?:[^()]|\([^()]*\))*\))?", "", part))
        element = re.match(r"[a-z]*", bare).group(0)
        return (not element or element == tag) and set(re.findall(r"[#.][\w-]+", bare)) <= names

    def reaches(sel):  # descendant or child, both read as descendant: more rules are weighed, never fewer
        hollow = re.sub(r"\((?:[^()]|\([^()]*\))*\)", "()", sel)  # what is inside :not(…) or :has(…) is no step up
        parts = [x for x in re.split(r"\s*[\s>~+]\s*", hollow) if x]
        if "::" in parts[-1] or not compound(parts[-1], "svg", set()):
            return False
        up = iter(ICON_UP)
        return all(any(compound(p, tag, names) for tag, names in up) for p in reversed(parts[:-1]))

    sizing = [(specificity(sel), sel, d) for sels, d in css_rules(source) for sel in sels
              if reaches(sel) and ({"width", "height"} & d.keys())]
    check(not [s for _, s, d in sizing if "!important" in d.get("width", "") + d.get("height", "")],
          "an !important size on the icon", m)
    shown = [x for x in sizing if x[2].get("display") == "none" and x[2].get("color") == "var(--tc)"]  # the icon rule
    check(len(shown) == 1, f"the icon's own rule: {[x[1] for x in shown]}", m)
    if not shown:
        return None
    spec, sel, d = shown[0]
    check(d.get("width") == d.get("height") == "22px", f"{sel} sizes the icon at {d.get('width')} × {d.get('height')}", m)
    rivals = [f"{s} {sp}" for sp, s, _ in sizing if s != sel and sp >= spec]
    check(not rivals, f"as specific as {sel} {spec}, or more: {rivals}", m)
    check(re.search(r'const marks = .*<svg data-for="\$\{v\}" viewBox="2 2 20 20" aria-hidden="true">', source),
          "the icons are not framed on their drawings", m)
    return None


def case_95(m):
    """The README's pictures fit the About page (P11-A 17): marked draws them as <img> at natural size, 2400px wide
    for debate.png, unless the page's sheet says otherwise. One `img` rule reaches every picture, the linked map too."""
    rules = css_rules((ABOUT / "readme.html").read_text(encoding="utf-8"))
    sizing = [d for sels, d in rules if "img" in sels]
    check(len(sizing) == 1 and sizing[0].get("max-width") == "100%" and sizing[0].get("height") == "auto",
          f"the img rules: {sizing}", m)
    others = [s for sels, d in rules for s in sels
              if s != "img" and re.search(r"(?:^|[\s>~+])img\b", s) and {"max-width", "width", "height"} & d.keys()]
    check(not others, f"another rule sizes a picture: {others}", m)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")  # the map is a picture inside a link, and keeps it
    check(re.search(r"^\[!\[[^\]]*\]\(docs/built/built\.svg\)\]\(https://[^)]*/built/\)$", readme, re.M),
          "the README's map is no longer a linked picture", m)


# ---------------------------------------------------------------- P11-A_18: round 1 as a chat


OPENS_1 = ("Round 1. Each has prepared an opening argument alone, without hearing the others. Whoever is ready first "
           "speaks first. The debate begins once everyone has been heard.")
ENDS_1 = "Round 1 ends. Everyone has been heard, and the debate begins."


def chatted(events):
    """The page's own chat() of these events, as the server would send them: the view, its script and the steps."""
    view = build_view(events, NAMES)
    return drawn(
        f"V={json.dumps(view)};S={json.dumps(veneer.script(view))};let steps={json.dumps(steps(events))},room=null;"
        "const AV={role:()=>''},age=()=>null,entry=(c,a,s)=>`class=\"${c}\" style=\"${s}\"`,disc=()=>'',bot=()=>'',isNew=()=>null,"
        "hostCard=()=>'',pauseCard=()=>'',pauses=()=>[],verdict=()=>'';const OUT=chat();",
        *NAMING, "flag", "lab", "own", "parts", "say", "arrival", "lines", "settles", "lacking", "declared", "block",
        "voiceNames", "toWhom", "chatRun", "over", "watching", "retries", "busy", "nar", "card", "comes", "doneAt", "seatOf",
        "RELATION", "MOVE", "MOVED", "DECLARED", "FAILURE", "WHY", "DISP", "ENDED",
        functions=("words", "raised", "quoted", "answers", "moved", "ended", "msg", "cell", "roundOne", "roundEnd", "chat"))


def pieces(html) -> list[tuple[str, str, str]]:
    """The chat as it reads: (kind, who or words, the piece's html). A day, a narrator's line, an arrival (a message
    with no turn: its name) or a turn's message (its key)."""
    out = []
    for piece in re.split(r'(?=<article |<p class="day">|<p class="sc nar">|<p class="nar">)', html):
        if piece.startswith("<article "):
            key = re.search(r'data-key="([^"]*)"', piece.split(">", 1)[0])
            out.append(("turn", key.group(1), piece) if key else
                       ("arrival", re.search(r"<b>([^<]*)</b>", piece).group(1), piece))
        elif piece.startswith("<p"):
            out.append(("day" if 'class="day"' in piece[:20] else "nar", plain_text(piece.split("</p>", 1)[0]), piece))
    return out


def round_one(html) -> list[tuple[str, str]]:
    """The pieces from round 1's day to the next day, as (kind, who or words)."""
    got = [(k, w) for k, w, _ in pieces(html)]
    start = got.index(("day", "Round 1")) if ("day", "Round 1") in got else len(got)
    end = next((i for i in range(start + 1, len(got)) if got[i][0] == "day"), len(got))
    return got[start:end + 1]


def name_of(f) -> str:
    return NAMES[f]


def case_96(m):
    run = ring_run().events  # bound C, A, D, B; finished D, B, A, C; seats A, B, C, D
    got = chatted(run)
    if isinstance(got, Skip):
        return got
    want = [("day", "Round 1"), ("nar", OPENS_1), *[("arrival", name_of(f)) for f in CAST],
            *[("turn", f"{f}/1") for f in (D, B, A, C)], ("nar", ENDS_1)]
    seen = round_one(got)
    check(seen[:len(want)] == want, f"round 1 reads {seen}", m)
    check(seen[-1] == ("day", "Round 2") and all(k == "nar" for k, _ in seen[len(want):-1]),
          f"after the end line: {seen[len(want):]}", m)
    openings = [x for k, w, x in pieces(got) if k == "turn" and w.endswith("/1")]
    check(len(openings) == 4 and all('<p class="lab">Opening argument</p>' in x for x in openings),
          "an opening without its label", m)
    check('class="rooms"' not in got, "a chat still draws the grid", m)
    r = Run().host()  # a figure that fails in round 1 is where it failed: second, between two openings
    for f in CAST:
        r.bind(f)
    r.speak(D)
    r.emit("figure_failed", "figure", {"failure_class": "tool_error", "error": SECRET}, C)
    r.speak(A)
    r.speak(B)
    r.round_end(1, CAST, "round_1_blind")
    seen = round_one(chatted(r.events))
    want = [("day", "Round 1"), ("nar", OPENS_1), *[("arrival", name_of(f)) for f in CAST], ("turn", f"{D}/1"),
            ("turn", f"{C}/1"), ("nar", "Paul has dropped out."), ("turn", f"{A}/1"), ("turn", f"{B}/1"), ("nar", ENDS_1)]
    check(seen == want, f"with a failure, round 1 reads {seen}", m)
    return None


def case_97(m):
    r = Run().host()
    for f in (C, A, D, B):
        r.bind(f)
    r.speak(D)  # seat 4 finishes first, then seat 2; seats 1 and 3 are still at work
    r.emit("corpus_search", "figure", {"query": "a search"}, A)
    r.speak(B)
    r.emit("corpus_search", "figure", {"query": "another"}, C)
    got = chatted(r.events)
    if isinstance(got, Skip):
        return got
    want = [("day", "Round 1"), ("nar", OPENS_1), *[("arrival", name_of(f)) for f in CAST],
            ("turn", f"{D}/1"), ("turn", f"{B}/1")]
    check(round_one(got) == want, f"mid-round reads {round_one(got)}", m)
    check(not any(x in got for x in ("Not here yet", "Considering", "Reading about", 'class="rooms"')),
          "a figure still at work shows something", m)
    return None


def case_98(m):
    run = ring_run()
    seen = 0
    for events in (run.events, spoken_by_all()):
        got = chatted(events)
        if isinstance(got, Skip):
            return got
        for kind, who, html in pieces(got):
            if kind == "turn" and who.endswith("/1"):
                seen += 1
                check(not any(x in html for x in ('class="arr"', 'class="greet"', "has arrived")),
                      f"{who}: an arrival inside the opening: {plain_text(html)[:120]}", m)
    check(seen == 8, f"{seen} openings looked at, not 8", m)
    return None


def spoken_by_all():
    """A chat's round 1 where every figure has a greeting: printed words where phrases.json has them."""
    r = Run().host()
    for f in CAST:
        r.bind(f)
    for f in CAST:
        r.speak(f)
    return r.events


def case_99(m):
    alone = Run()  # one figure and no Host, as in Phase 2
    alone.emit("run_started", "system", {"note": "probe"})
    alone.bind(A)
    alone.speak(A)
    for n, run in ((4, Run().host("hub_and_spoke").four()), (1, alone)):
        got = chatted(run.events)
        if isinstance(got, Skip):
            return got
        day = "Four private rooms" if n == 4 else "One private room"
        check(f'<p class="day">{day}</p><div class="rooms">' in got, f"{n}: no grid under its day line", m)
        cells = got.split('<div class="rooms">', 1)[-1].split("<article ")[1:]
        check(len(cells) == n and all('data-key="' in c and '<p class="arr">' in c for c in cells),
              f"{n}: {len(cells)} cells, or a cell without its arrival", m)
        check(not any(x in got for x in ("Opening argument", OPENS_1, '<p class="day">Round 1')),
              f"{n}: the chat's round 1 in private rooms", m)
    return None


def case_101(m):
    for kind, event, day in (("solo", "solo_arm", "Four figures alone"),
                             ("openings", "openings_replayed", "The openings of a debate, written up")):
        r = Run().host("token_ring")
        r.emit(event, "system", {})
        r.four()
        view = build_view(r.events, NAMES)
        check(view["run"].get("topology") == kind and all(t["round"] is None for t in view["turns"])
              and veneer.script(view)["opens_round_1"] is None,
              f"{kind}: the view says {view['run'].get('topology')}, turn rounds "
              f"{sorted({str(t['round']) for t in view['turns']})}", m)
        got = chatted(r.events)
        if isinstance(got, Skip):
            return got
        check(f'<p class="day">{day}</p><div class="rooms">' in got, f"{kind}: not its own day line over the grid", m)
        check(not any(x in got for x in ("Opening argument", OPENS_1, '<p class="day">Round 1', "Four private rooms")),
              f"{kind}: drawn as a chat or as a hub run", m)
    plain = Run().host("token_ring").four()
    check("topology" not in build_view(plain.events, NAMES)["run"], "a plain run's view gained run.topology", m)
    return None


def case_102(m):
    """S13: under a request in words nobody had shown the figure, those words; under any other, nothing."""
    r = Run().host()
    for f in CAST:
        r.bind(f)
    asked = {n: {"request": {"instructions": "Be brief.", "input": [{"role": "user", "content": told}]}}
             for n, told in ((1, "the employer paid"), (2, "a question"), (3, "a visa"))}
    for number, concept in ((1, "Employer Visa <b>"), (2, "a question"), (3, "Visa")):
        r.emit("round_trip", "figure", {"est_cost_usd": 0, "raw_file": f"asked-{number}.json",
                                        "tool_calls_requested": [{"name": "ask_oracle"}]}, A)
        r.emit("oracle_request", "oracle", {"number": number, "concept": concept, "where_encountered": "w",
                                            "repeat_of": None}, A)
        r.bridge(A, number) if number > 1 else r.emit("oracle_bridge", "oracle", {"number": 1, "answer": {
            "status": "bridged", "explanation": "a visa", "anchors": [], "left_out": []}}, A)
    r.emit("oracle_request_refused", "oracle", {"number": 4, "concept": "passport", "reason": "x"}, A)
    r.speak(A)
    want = {1: ["Visa"], 2: None, 3: None, 4: None}
    with tempfile.TemporaryDirectory() as tmp:
        d = write(Path(tmp), r)
        for number, body in asked.items():
            (d / "raw" / f"asked-{number}.json").write_text(json.dumps(body), encoding="utf-8")
        for n in range(1, len(r.events) + 1):  # at every step: as soon as it asks, and the same from then on
            view = load_view(d, upto=n)["view"]
            for o in (o for t in view["turns"] for o in t["private"]["oracle"]):
                check(o.get("unshown") == want[o["number"]] and ("unshown" in o) == (want[o["number"]] is not None),
                      f"after {n}: request {o['number']} says {o.get('unshown')}", m)
            check(not invented(view, r.events[:n]), f"after {n}: {invented(view, r.events[:n])}", m)
        (d / "raw" / "asked-1.json").unlink()  # it cannot be told: nothing, and no error
        lost = load_view(d)["view"]
        check(not any("unshown" in o for t in lost["turns"] for o in t["private"]["oracle"]), "told without the file", m)
    got = drawn(f"V={json.dumps(view)};S={json.dumps(veneer.script(view))};const bot=()=>'';const OUT=oracle(V.turns[0]);",
                *NAMING, "parts", "say", "lines", "ORACLE", "oracle")
    if isinstance(got, Skip):
        return got
    each = got.split('<div class="orc">')[1:]
    check([("Nobody had shown it: “Visa”." in plain_text(x)) for x in each] == [True, False, False, False]
          and got.count("Nobody had shown it") == 1, f"the thread: {plain_text(got)}", m)
    return None


def case_100(m):
    for topology, line in (("token_ring", OPENS_1), ("hub_and_spoke", None)):
        r = Run().host(topology)
        for f in (C, A, D, B):
            r.bind(f, None)
        for f in (D, B, A, C):
            r.speak(f)
        if topology == "token_ring":
            r.round_end(1, CAST, "round_1_blind")
        events = r.end().events
        fixed = next(n for n, e in enumerate(events, 1) if e["type"] == "host_decision_record")
        for n in range(1, len(events) + 1):
            view = build_view(events[:n], NAMES)
            got = veneer.script(view)["opens_round_1"]
            want = line if n >= fixed else None
            check(text(got) == want and (got is None or got["voice"] == "narrator"),
                  f"{topology}, first {n}: {got}", m)
            if n == fixed:
                check(not view["turns"], f"{topology}: a turn before the cast is fixed", m)
    r = Run().host().four()
    r.round_end(1, CAST, "round_1_blind")
    check(text(veneer.script(build_view(r.events, NAMES))["rounds"][0]["ends"]) == ENDS_1, "round 1's end line", m)
    return None


# ---------------------------------------------------------------- 10-G: the answer's length


def page_js(*names) -> str:
    """The page's own definitions of these, as its source has them."""
    source = PAGE.read_text(encoding="utf-8")
    return "\n".join(re.search(rf"^const {re.escape(n)} = (?:\{{.*\n(?:  .*\n)+\}};|.*;)(?=.*$)", source,
                               re.M).group(0) for n in names)


async def case_50(m):
    source = PAGE.read_text(encoding="utf-8")
    made = re.search(r"querySelector\('#length \.stops'\)\.innerHTML = (.*\n  \+ .*);\n", source).group(1)
    stops = run_js(f"{page_js('LENGTH')}\nconst OUT={made};")
    if isinstance(stops, Skip):
        return stops
    got = [(re.search(r'value="(\w+)"', x).group(1), " disabled" in x) for x in
           re.findall(r"<label.*?</label>", stops)]
    check(got == [*((level, False) for level in DETAIL_LEVELS), ("full_essay", True)], f"stops {got}", m)
    check(stops.count('type="radio" name="detail"') == 4, "not four radio buttons of one group", m)
    last = stops[stops.rindex("<label"):]
    check('title="Not available"' in last and '<span class="vh">. Not available</span>' in last,
          f"the last stop does not say so: {last}", m)
    check('<fieldset id="length" class="pick" role="radiogroup" aria-label="Answer length">' in source,
          "the group has no name", m)
    lines = run_js(f"{page_js('LENGTH')}\nconst OUT=LENGTH;")
    check(list(lines) == list(DETAIL_LEVELS) and lines == {
        "one_paragraph": "One paragraph", "three_paragraphs": "Three paragraphs",
        "short_essay": "Short essay"}, f"the names {lines}", m)
    check(DEFAULT_DETAIL == "one_paragraph" and "bare('home'); setLevel('one_paragraph');" in source,
          "the first screen does not start at One paragraph", m)
    async with serving() as (server, client, _root):
        reply = await client.post("/ask", json={"question": "q", "detail": "full_essay"})
        check(reply.status_code == 422 and not server._asking, f"the server: {reply.status_code}", m)
    return None


def case_51(m):
    source = PAGE.read_text(encoding="utf-8")
    check("const level = () => document.querySelector('#length :checked').value;" in source
          and "  const detail = level();\n" in source
          and "body: JSON.stringify({question, detail, stance, ...file})" in source, "the level is not posted", m)
    check("$('length').disabled = live !== null || on;" in source and "const sendable = () => { brief();" in source, "not disabled while a run is live", m)


async def case_82(m):
    """P11-A_02 (S3 e): the stance's two stops, under the length at the start (P11-A_16), are posted; the
    server refuses any other; the view shows the stance a ring turn was composed under, beside the
    length, and an older run's view is what it was."""
    from choir.figure_turn import DEFAULT_STANCE, STANCES
    source = PAGE.read_text(encoding="utf-8")
    box = source[source.index('<div class="box">'):source.index('<div id="askstat"')]
    order = [box.find(x) for x in ('<fieldset id="length"', '<fieldset id="stance"', '<button id="send"')]
    check(-1 not in order and order == sorted(order), f"the box: {order}", m)
    check('<fieldset id="stance" class="pick" role="radiogroup" aria-label="Debating style"><div class="stops">'
          '</div>' in box, "the control", m)
    # owner, 2026-12-21: no explainer line; collegiate green and adversarial red when chosen (the track's, case 91)
    check("#stance:has([value=collegiate]:checked){--tc:var(--ok)}" in source
          and "#stance:has([value=adversarial]:checked){--tc:var(--hot)}" in source
          and "--hot:light-dark(" in source, "each stance's colour when chosen", m)
    made = re.search(r"querySelector\('#stance \.stops'\)\.innerHTML = (.*);\n", source).group(1)
    labels = run_js(f"{page_js('STANCE')}\nconst OUT={made};")
    if isinstance(labels, Skip):
        return labels
    got = re.findall(r'<label><input type="radio" name="stance" value="(\w+)"><span>([^<]+)</span></label>',
                     labels)
    check(got == [("collegiate", "Collegiate"), ("adversarial", "Adversarial")]
          and tuple(v for v, _ in got) == STANCES, f"the two: {got}", m)
    check(DEFAULT_STANCE == "collegiate" and "setLevel('one_paragraph'); setStance('collegiate');" in source,
          "the first screen does not start at Collegiate", m)
    check("const debate = () => document.querySelector('#stance :checked').value;" in source
          and "  const stance = debate();\n" in source
          and "body: JSON.stringify({question, detail, stance, ...file})" in source, "the stance is not posted", m)
    check("$('stance').disabled = live !== null;" in source, "not disabled while a run is live", m)
    async with serving() as (server, client, _root):
        reply = await client.post("/ask", json={"question": "q", "stance": "contrarian"})
        check(reply.status_code == 422 and not server._asking, f"contrarian: {reply.status_code}", m)
        seen, kept = [], (server._rings, server.not_ready)

        async def rings(question, detail, stance="(none passed)", document=None):
            seen.append((question, detail, stance))
            yield "data: {}\n\n"

        async def ready():
            return []
        server._rings, server.not_ready = rings, ready
        try:
            for body in ({"stance": "adversarial"}, {"stance": "collegiate"}, {}):
                reply = await client.post("/ask", json={"question": "q", **body})
                check(reply.status_code == 200, f"{body}: {reply.status_code}", m)
        finally:
            server._rings, server.not_ready = kept
        check(seen == [("q", "one_paragraph", "adversarial"), ("q", "one_paragraph", "collegiate"),
                       ("q", "one_paragraph", "collegiate")], f"the runs were given {seen}", m)

    def run(stance):
        r = Run().host().four()
        r.round_end(1, CAST)
        r.emit("figure_bound", "figure", {"figure_id": A}, A, 2)
        r.emit("turn_view", "figure", {"round": 2, "seat": 1, **({"stance": stance} if stance else {})},
               A, 2)
        r.speak(A, 2, 1)
        r.emit("editor_bound", "editor", {"prompt_sha256": "hash"})
        r.emit("editor_output", "editor", {"file": "f", "valid": True, "parsed": True,
                                           "detail": "one_paragraph", "answer_words": 120})
        r.emit("editor_synthesis", "editor", {"disposition": "balanced_split", "answer": "One.",
               "convergence": [], "unresolved": [], "what_would_change": ["a change"]})
        return build_view(r.end().events, NAMES)
    views = {"adversarial": run("adversarial"), "collegiate": run("collegiate"), "older": run(None)}
    for name, view in views.items():
        check(view["run"].get("stance", "(absent)") == ("(absent)" if name == "older" else name),
              f"{name}: the view's stance {view['run'].get('stance', '(absent)')}", m)
    pane = source[source.index("  answer() {\n"):source.index("  route() {\n")]
    got = run_js("let V;const S={cast:{}},pend=()=>'',names=()=>'';\n"
                 + page_js("h", "word", "DISP", "LENGTH", "STANCE", "count", "short", "ids", "nameIds", "hn", "toRecs", "pdfs", "toPdf")
                 + f"\nconst PANE={{{pane}}},VIEWS={json.dumps(views)},OUT={{}};"
                   "for(const k in VIEWS){V=VIEWS[k];OUT[k]=PANE.answer()}")
    for name, words in (("adversarial", "One paragraph, 120 words · Adversarial</p>"),
                        ("collegiate", "One paragraph, 120 words · Collegiate</p>"),
                        ("older", "One paragraph, 120 words</p>")):
        check(words in got[name], f"{name}: {got[name]}", m)
    return None


def answered(output=None, **synthesis) -> dict:
    run = Run().host("hub_and_spoke").four()
    run.emit("editor_bound", "editor", {"prompt_sha256": "hash"})
    if output is not None:
        run.emit("editor_output", "editor", output)
    run.emit("editor_synthesis", "editor", {"disposition": "balanced_split", "answer": "One.\n\nTwo.",
             "convergence": [], "unresolved": [], "what_would_change": ["a change"], **synthesis})
    return build_view(run.end().events, NAMES)


def case_52(m):
    essay = {"file": "f", "valid": True, "parsed": True, "detail": "short_essay", "answer_words": 612}
    lack = "Nobody put <b>the case</b> against it."
    views = {"new": answered(essay, shortfall=lack), "whole": answered(essay, shortfall=None),
             "blank": answered(essay, shortfall=" "), "one word": answered({**essay, "answer_words": 1}),
             "old": answered({"file": "f", "valid": True, "parsed": True}), "older": answered()}
    check(views["new"]["editor"]["length"] == {"detail": "short_essay", "words": 612}, "no length", m)
    for name in ("old", "older"):
        check(set(views[name]["editor"]) == {"state", "synthesis"}, f"{name}: {views[name]['editor']}", m)
    check("short_essay" in strings(views["new"]) and "answer_paragraphs" not in json.dumps(views), "", m)
    source = PAGE.read_text(encoding="utf-8")
    pane = source[source.index("  answer() {\n"):source.index("  route() {\n")]
    got = run_js("let V;const S={cast:{}},pend=()=>'',names=()=>'';\n"
                 + page_js("h", "word", "DISP", "LENGTH", "count", "short", "ids", "nameIds", "hn", "toRecs", "pdfs", "toPdf")
                 + f"\nconst PANE={{{pane}}},VIEWS={json.dumps(views)},OUT={{}};"
                   "for(const k in VIEWS){V=VIEWS[k];OUT[k]=PANE.answer()}")
    if isinstance(got, Skip):
        return got
    title = "What this length asked for and the debate did not give"
    for name, html in got.items():
        check(("Short essay, 612 words" in html) == (name in ("new", "whole", "blank")), f"{name}: {html}", m)
        check((title in html) == (name == "new"), f"{name}: the shortfall: {html}", m)
        check('<p class="v pre">One.\n\nTwo.</p>' in html, f"{name}: its paragraphs are lost: {html}", m)
        check(not re.search(r"undefined|null|NaN", html), f"{name}: {html}", m)
    check("Short essay, 1 word<" in got["one word"], got["one word"], m)
    check("<b>the case" not in got["new"] and "the case" in got["new"], "model text as markup", m)
    check(re.search(r"^\.v,.*\.pre\{white-space:pre-line\}", source, re.M), "pre keeps no line breaks", m)
    check('<p class="v pre">${hn(A.answer)}</p><div class="acts">' in source, "the chat's answer", m)
    return None


def case_53(m):
    kinds = {}
    for label, met, want in (
            ("a timeout", {"error_class": "APITimeoutError", "status": None, "code": None}, "no_answer"),
            ("a lost connection", {"error_class": "APIConnectionError", "status": None}, "no_answer"),
            ("a busy server", {"error_class": "InternalServerError", "status": 503}, "busy"),
            ("a rate limit", {"error_class": "RateLimitError", "status": 429}, "busy"),
            ("an event that says neither", {}, "busy")):
        run = Run().host("hub_and_spoke")
        run.bind(A)
        run.emit("round_trip_retry", "figure", {"trip": 1, **met, "wait_s": 2, "attempt": 1, "of": 3}, A)
        view = build_view(run.events, NAMES)
        kinds[label] = view["retrying"]
        check([r["kind"] for r in kinds[label]] == [want], f"{label}: {kinds[label]}", m)
        check("APITimeoutError" not in json.dumps(view), "an error's class in the view", m)
    got = run_js(page_js("h", "dots", "busy") + f"\nconst R={json.dumps(kinds)},OUT={{none:busy([])}};"
                 "for(const k in R)OUT[k]=busy(R[k]);")
    if isinstance(got, Skip):
        return got
    for label, html in got.items():
        said = re.sub(r"<[^>]*>", "", html).strip()
        want = ("" if label == "none" else "The model’s server didn’t answer. Trying again…"
                if label in ("a timeout", "a lost connection")
                else "The model’s server is busy. Trying again, 1 of 3.")
        check(said == want, f"{label}: {said}", m)
    return None


def case_54(m):
    source = PAGE.read_text(encoding="utf-8")
    check("<title>Agent Choir</title>" in source and '<h1 id="q">Agent Choir</h1>' in source
          and "${open ? '● ' : ''}Agent Choir`" in source and "document.title = 'Agent Choir'" in source
          and "eliberation view" not in source, "the page is called something else", m)


PHRASES = ROOT / "choir" / "phrases.json"
PHRASES_SHA256 = "b40041ef96f153c86755a884062a498fd16eba33ce6e21e75e7e74b08c7f36b5"


def said_by(view, script):
    """(figure, line) of every line a phrase may replace, each figure's in the order it said them; and the
    narrator's line of its arrival, under which its phrase is shown."""
    for c in view["cast"]:
        if script["cast"][c["figure_id"]]["arrives"]:
            yield c["figure_id"], script["cast"][c["figure_id"]]["arrives"]
    pairs = list(zip(view["turns"], script["turns"]))
    asked = [(o["seq"], i, n) for i, (t, _) in enumerate(pairs)
             for n, o in enumerate(t["private"]["oracle"])]
    for _, i, n in sorted(asked):
        t, line = pairs[i][0], pairs[i][1]["oracle"][n]
        yield t["figure_id"], line
    for t, s in sorted((p for p in pairs if p[0]["said"]), key=lambda p: p[0]["seq"]):
        for key in ("answer", "stances", "declares", "last", "question", "challenges"):
            for line in s[key] if isinstance(s[key], list) else [s[key]]:
                yield t["figure_id"], line


def replaced(view, name, m) -> list[tuple[str, str]]:
    """Section 2's rule on one view, against the same view's script with no phrases: the (figure, kind)
    of every phrase shown, and a miss for any other difference. A phrase whose words are those of the last line
    of its kind is not shown, and must not be: ours stands there, and the phrase is still that figure's to use."""
    with unphrased():
        ours = veneer.script(view)
    got, shown, last = veneer.script(view), [], {}  # last: kind → the phrase shown last; None: ours was
    was, now = list(said_by(view, ours)), list(said_by(view, got))
    check(len(was) == len(now), f"{name}: {len(was)} lines, now {len(now)}", m)
    for (fid, old), (_, new) in zip(was, now):
        kind = old and kind_of(old)
        mine = veneer.phrases.get(fid, {}).get(kind)
        if kind == "arrives":  # the narrator's line stays, and the phrase comes under it
            check(new == old, f"{name}: {fid} arrives: {new}", m)
            new = got["cast"][fid]["greets"]
            if mine is None:  # ours, or none: the same with no phrases
                check(new == ours["cast"][fid]["greets"], f"{name}: {fid} greets: {new}", m)
                continue
        elif not mine or (fid, kind) in shown or mine["shown"] == last.get(kind):
            check(new == old, f"{name}: {fid}: {new}, not {old}", m)
            last[kind] = None
            continue
        shown.append((fid, kind))
        last[kind] = mine["shown"]
        to = next((p for p in old["parts"] if "name" in p), None) if kind in ADDRESSED else None
        more = [{"text": veneer.CHALLENGE_STANDS}] if text(old).endswith(
            " " + veneer.CHALLENGE_STANDS) else []
        check(new == {"voice": "figure", "parts": more, "own": {
            "shown": mine["shown"], "source": mine["source"], "passage_id": mine["passage_id"],
            "to": to}}, f"{name}: {fid} {kind}: {new}", m)

    def rest(script):  # all that no phrase may touch
        return {**script, "cast": {f: c["short"] for f, c in script["cast"].items()},
                "turns": [t["withdrawals"] for t in script["turns"]]}
    check(rest(got) == rest(ours), f"{name}: a line outside the table changed", m)
    return shown


def as_figure(run: Run, fid) -> list[dict]:
    """The run's events with this figure in Jung's seat, and Jung in its own if it had one."""
    other = {B: fid, fid: B}
    return json.loads(re.sub(rf'"({B}|{fid})"', lambda x: f'"{other[x.group(1)]}"',
                             json.dumps(run.events)))


def ordinary(printed, shown) -> bool:
    """`shown` is `printed` with an end mark and its first letter raised, and no more; but words printed wholly
    in capitals, as a heading is, may be in ordinary case."""
    raised = printed[0].upper() + printed[1:]
    if shown[-1:] not in tuple(".?!"):
        return False
    if printed.isupper():  # every letter of it
        return shown[:-1].casefold() == raised.casefold() and shown[0] == raised[0]
    return shown[:-1] == raised


def case_55(m):
    data = PHRASES.read_bytes()
    check(hashlib.sha256(data).hexdigest() == PHRASES_SHA256, "the file is not the one the owner read", m)
    held = json.loads(data)
    figures = held["figures"]
    check(set(figures) == set(NAMES) and len(figures) == ROSTER_SIZE, f"figures {sorted(figures)}", m)
    check(set(held["kinds"]) == set(OURS) and len(held["kinds"]) == 14, f"kinds {held['kinds']}", m)
    check(sum(map(len, figures.values())) == 200, "not 200 phrases", m)
    for fid, mine in figures.items():
        check(set(mine) <= set(OURS), f"{fid}: {sorted(set(mine) - set(OURS))}", m)
        for kind, p in mine.items():
            check(set(p) == {"printed", "shown", "passage_id", "source"} and all(p.values()),
                  f"{fid} {kind}: {p}", m)
            check(ordinary(p["printed"], p["shown"]), f"{fid} {kind}: {p['shown']!r}", m)
    for printed, shown, want in (
            ("FELLOW-CITIZENS ALL", "Fellow-citizens all.", True), ("FELLOW-CITIZENS ALL", "FELLOW-CITIZENS ALL.", True),
            ("FELLOW-CITIZENS ALL", "fellow-citizens all.", False), ("FELLOW-CITIZENS ALL", "Fellow-citizens.", False),
            ("Friends and Countrymen", "Friends and countrymen.", False), ("let us begin", "Let Us Begin.", False),
            ("let us begin", "Let us begin.", True), ("let us begin", "Let us begin", False)):
        check(ordinary(printed, shown) == want, f"{printed!r} shown as {shown!r}: {not want}", m)
    check(veneer.phrases == figures, "the veneer holds something else", m)


def case_56(m):
    def flat(words):  # as the mining compared them: any run of white space is one space
        return re.sub(r"\s+", " ", words).strip()
    figures = json.loads(PHRASES.read_text(encoding="utf-8"))["figures"]
    files = {f: ROOT / "corpora" / f / "data" / "chunks.jsonl" for f in figures}
    gone = [f for f, path in files.items() if not path.is_file()]
    for fid in figures.keys() - set(gone):
        texts = {c["chunk_id"]: c["text"] for c in map(json.loads, files[fid].open(encoding="utf-8"))}
        for kind, p in figures[fid].items():
            check(re.search(rf"(?<!\w){re.escape(flat(p['printed']))}(?!\w)",
                            flat(texts.get(p["passage_id"], ""))),
                  f"{fid} {kind}: {p['printed']!r} is not in {p['passage_id']}", m)
    return Skip(f"no corpus here for {len(gone)} of {len(figures)} figures") if gone else None


def usage() -> dict[str, Run]:
    """Runs in which Jung needs every kind of line, twice where a run allows it."""
    lacking = {"status": "insufficient_corpus_basis", "declarations": ["insufficient_corpus_basis"]}
    said = {"changes": {"declarations": ["changed_position", "direct_challenge_remains"]},
            "refines": {"declarations": ["refined_position"]},
            "holds": {"declarations": ["no_material_change"]},
            "holds_with_more": {"declarations": ["no_material_change", "new_argument"]},
            "falls_short": lacking}
    runs = {}
    for kind, more in said.items():
        r = Run().host()
        for f in CAST:
            r.bind(f)
        for n in (1, 2):
            r.ask(B, n)
            r.bridge(B, n)
        for f in (C, B, A, D):
            r.speak(f)
        r.round_end(1, CAST, "round_1_blind")
        for n in (2, 3):  # holds: once within the rounds, then in the last
            r.bind(B, n, 1)
            r.speak(B, n, 1, **more, answer={"question_id": "q1", "text": "t"}, stances=[
                {"to": t, "relation": x, "quote": "q"} for t in (A, C)
                for x in ("agrees", "disagrees", "builds_on")], withdrawals=[{"quote": "q"}],
                question={"to": D, "text": "a?", "quote": "q", "from_challenge": None},
                challenges=[{"to": t, "claim": "c", "quote": "q"} for t in (A, D)])
        runs[f"token_ring, {kind}"] = r.answer()
    last = Run().host()
    last.round_end(1, CAST, "round_1_blind")
    last.bind(B, 3, 1)
    last.speak(B, 3, 1, declarations=["no_material_change"])
    runs["token_ring, holds in the last round only"] = last
    hub = Run().host("hub_and_spoke")
    hub.bind(B)
    for n in (1, 2):
        hub.ask(B, n)
        hub.bridge(B, n)
    hub.speak(B, status="insufficient_corpus_basis")
    runs["hub_and_spoke"] = hub
    return runs


def case_57(m):
    runs, whole = usage(), []
    for fid, mine in veneer.phrases.items():
        seen = {"token_ring": set(), "hub_and_spoke": set()}
        for name, run in runs.items():
            view = build_view(as_figure(run, fid), NAMES)
            shown = replaced(view, f"{fid}, {name}", m)
            seen[name.split(",")[0]] |= {k for f, k in shown if f == fid}
            with unphrased():
                asked = [kind_of(x) for f, x in said_by(view, veneer.script(view)) if f == fid and x]
            once = {k for k in asked if k and asked.count(k) < 2}
            whole += [(k, name) for k in asked if k]
            check("last round only" in name or once <= {"arrives", "rests", "falls_short"},
                  f"{name}: used once only: {once}", m)
        check(seen["token_ring"] == set(mine), f"{fid}: shown {sorted(seen['token_ring'])}", m)
        check(seen["hub_and_spoke"] == set(mine) & {"arrives", "asks_oracle", "falls_short"},
              f"{fid}, hub-and-spoke: {sorted(seen['hub_and_spoke'])}", m)
    check({k for k, _ in whole} == set(OURS), "the probe's runs do not need every kind", m)
    own = veneer._Own()  # a figure arrives once in a run, and has one last word: asked twice here
    for fid, mine in veneer.phrases.items():
        for kind in OURS:
            got = [own.line(fid, kind) is not None for _ in range(2)]
            check(got == [kind in mine, False], f"{fid} {kind}: {got}", m)


def prefixes(events, name, m) -> int:
    """Every event of a run: each line there is the whole run's. How many lines were held back until
    their turn's own records were in."""
    whole_view = build_view(events, NAMES)
    whole, early = veneer.script(whole_view), 0
    stop = {(s["figure_id"], s["round"]): s["seq"] for s in steps(events) if s["kind"] == "speaks"}
    for n in range(1, len(events) + 1):
        view = build_view(events[:n], NAMES)
        got = veneer.script(view)
        for fid, c in got["cast"].items():
            check((c["arrives"], c["greets"]) in ((None, None), (whole["cast"][fid]["arrives"],
                                                                  whole["cast"][fid]["greets"])),
                  f"{name}, event {n}: {fid} arrives otherwise", m)
        for t, mine in zip(view["turns"], got["turns"]):
            full = whole["turns"][next(i for i, w in enumerate(whole_view["turns"]) if (
                w["figure_id"], w["round"]) == (t["figure_id"], t["round"]))]
            asked = mine["oracle"] == full["oracle"][:len(mine["oracle"])]
            same = {**mine, "oracle": 0} == {**full, "oracle": 0}
            if t["said"] and not same and events[n - 1]["seq"] < stop.get((t["figure_id"], t["round"]), 0):
                early, same = early + 1, True
            check(asked and (same or not t["said"]),
                  f"{name}, event {n}: {t['figure_id']} round {t['round']} reads otherwise", m)
    return early


def refusals() -> Run:
    """Jung's first agreement, question and challenge are refused and its first declaration is
    contradictory; the same four are good a round later."""
    r = Run().host()
    for f in CAST:
        r.bind(f)
    for f in (D, B, A, C):
        r.speak(f)
    for n, to in ((2, B), (3, A)):
        r.bind(B, n, 1)
        r.speak(B, n, 1, stances=[{"to": to, "relation": "agrees", "quote": "q"}],
                question={"to": to, "text": "a?", "quote": "q", "from_challenge": None},
                challenges=[{"to": to, "claim": "c", "quote": "q"}], declarations=[
                    "no_material_change", "changed_position"] if n == 2 else ["changed_position"])
        if n == 2:
            for ref in ("stances[1]", "q2.1", "c2.1.1"):
                r.notice(B, 2, "bad_target", ref)
            r.notice(B, 2, "declaration_inconsistent", "declarations")
    return r.answer()


def case_58(m):
    runs = {**usage(), "ring": ring_run(), "refusals": refusals()}
    for fid in ("plato", "william_james", B, "sun_tzu"):  # the most phrases, and the fewest
        for name, run in runs.items():
            early = prefixes(as_figure(run, fid), f"{fid}, {name}", m)
            check(not early or name == "refusals", f"{name}: {early} lines before their records", m)


def case_59(m):
    for place, said, _ in SAYS[:5]:
        for fid in ("plato", B, "william_james", "john_locke", A):
            got = set()
            for to in NAMES:
                obj = {**one(said[place]), "to": "someone"}  # put in after the speaker is
                r = Run().host()
                r.bind(B, 2, 1)
                r.speak(B, 2, 1, **{place: [obj] if isinstance(said[place], list) else obj})
                events = json.loads(json.dumps(as_figure(r, fid)).replace('"someone"', f'"{to}"'))
                line = one(veneer.script(build_view(events, NAMES))["turns"][0][place])
                kind = {"question": "asks"}.get(place, place)
                kind = obj.get("relation", kind)
                check(("own" in line) == (kind in veneer.phrases[fid]), f"{fid} {kind} to {to}: {line}", m)
                if "own" in line:
                    check(line["own"]["to"] == {"figure_id": to, "name": veneer.short(to, NAMES[to])}
                          and line["parts"] == [], f"{fid} {kind} to {to}: {line}", m)
                    got.add(json.dumps({**line["own"], "to": None}))
            check(len(got) <= 1, f"{fid} {place}: {len(got)} phrases over the roster", m)


def case_60(m):
    names = {w for f, name in NAMES.items() for w in (*name.split(), veneer.short(f, name))}
    check(len(names) > 30, f"only {len(names)} names read", m)
    for fid, mine in veneer.phrases.items():
        for kind, p in mine.items():
            found = [w for w in (*names, *TITLES) if re.search(rf"\b{re.escape(w)}\b", p["shown"], re.I)]
            check(not found, f"{fid} {kind}: {p['shown']!r}: {found}", m)


def case_61(m):
    for fid in ("plato", "william_james", B):
        mine = veneer.phrases[fid]
        view = build_view(as_figure(refusals(), fid), NAMES)
        first, then = [s for t, s in zip(view["turns"], veneer.script(view)["turns"])
                       if t["figure_id"] == fid and t["round"] > 1]
        check((first["stances"], first["question"], first["challenges"], first["declares"])
              == ([None], None, [None], None), f"{fid}: a withheld line is shown: {first}", m)
        for place, kind in (("stances", "agrees"), ("question", "asks"), ("challenges", "challenges"),
                            ("declares", "changes")):
            got = (one(then[place]).get("own") or {}).get("shown")
            check(got == mine.get(kind, {}).get("shown"), f"{fid} {kind}, the next time: {got}", m)


def imports(path: Path) -> set[str]:
    """Every module a file names in an import, wherever in the file it stands."""
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out |= {node.module, *(f"{node.module}.{a.name}" for a in node.names)}
    return out


def case_62(m):
    tops = ("choir", "core", "corpus_kit", "demo", "epistemic", "host", "research", "retrieval")
    files = {p.relative_to(ROOT).as_posix(): p for top in tops for p in (ROOT / top).rglob("*.py")}
    files["app.py"] = ROOT / "app.py"
    names = {name.removesuffix(".py").replace("/", ".").removesuffix(".__init__"): name for name in files}
    needs = {name: {names[i] for i in imports(p) if i in names} for name, p in files.items()}
    check(len(files) > 40 and sum(map(len, needs.values())) > 60, f"only {len(files)} modules read", m)
    reach = {"choir/veneer.py"}
    while more := {n for n, uses in needs.items() if uses & reach} - reach:
        reach |= more
    check(reach == {"choir/veneer.py", "choir/view.py", "choir/findings.py", "app.py"}, f"the veneer is reached by {reach}", m)
    for name in ("choir/editor.py", "choir/figure_turn.py", "choir/detective_input.py", "core/llm.py"):
        check(name in files and name not in reach, f"{name} is not here, or reaches the veneer", m)
    readers = {p.relative_to(ROOT).as_posix() for top in (*tops, "prompts", "frontend", "scripts")
               for p in (ROOT / top).rglob("*") if p.suffix in (".py", ".md", ".html", ".js", ".json")
               and "phrases.json" in p.read_text(encoding="utf-8")}
    readers |= {"app.py"} if "phrases.json" in files["app.py"].read_text(encoding="utf-8") else set()
    check(readers == {"choir/veneer.py", "scripts/view_probe.py"}, f"the file is named by {readers}", m)


def case_63(m):
    with unphrased():
        ours = spoken(stances=[{"to": A, "relation": "agrees", "quote": "q"}])[0]["stances"][0]
    phrase = {"shown": "I <b>agree</b>.", "source": "Mrs <i>Elton</i>, in Emma (1815)", "passage_id": "x"}
    to = {"figure_id": A, "name": "Mar<cus"}
    lines = {"ours": ours, "alone": {"voice": "figure", "parts": [], "own": {**phrase, "to": None}},
             "to": {"voice": "figure", "parts": [], "own": {**phrase, "to": to}},
             "follows": {"voice": "figure", "parts": [{"text": "My challenge stands."}],
                         "own": {**phrase, "to": None}}}
    got = run_js(f"const col=f=>'--c:'+f;\n{page_js('h', 'own', 'parts', 'say')}\nconst LINES={json.dumps(lines)},"
                 "OUT={};for(const k in LINES)OUT[k]=say(LINES[k]);")
    if isinstance(got, Skip):
        return got
    got = {k: x.replace("&#60;", "&lt;").replace("&#62;", "&gt;") for k, x in got.items()}
    source = '<p class="src">Mrs &lt;i&gt;Elton&lt;/i&gt;, in Emma (1815)</p>'
    shown = '<span class="shown">“I &lt;b&gt;agree&lt;/b&gt;.”</span>'
    to = f' <span class="to">to <b style="--c:{A}">Mar&lt;cus</b></span>'
    check(got["alone"] == f'<div class="own"><p>{shown}</p>{source}</div>', f"alone: {got['alone']}", m)
    check(got["to"] == f'<div class="own"><p>{shown}{to}</p>{source}</div>', f"to: {got['to']}", m)
    check(got["follows"] == got["alone"] + '<p class="sc">My challenge stands.</p>',
          f"with ours after it: {got['follows']}", m)
    check(got["ours"].startswith('<p class="sc">') and "“" not in got["ours"], f"ours: {got['ours']}", m)
    page = PAGE.read_text(encoding="utf-8")
    styles = {x: re.search(rf"\.{x}\{{([^}}]*)\}}", page).group(1) for x in ("own .shown", "own .src", "sc")}
    check("italic" not in styles["own .shown"] and "var(--serif)" in styles["own .shown"]
          and "italic" in styles["sc"], f"the two are drawn alike: {styles}", m)
    check(not re.search(r"display:none|visibility|opacity", styles["own .src"])
          and ".own:hover" not in page, "the source is not always there", m)
    # The caption and the step list read narrator's lines and their own labels: never a phrase.
    caption = re.search(r"redraw\(\$\('caption'\), \((.*?)\)\?\.parts", page).group(1)
    check(caption == "w.caption ?? S.now" and set(re.findall(r"caption: (S\.\w+)", page))
          == {"S.asks", "S.editor"}, f"the caption shows {caption}", m)
    label = page[page.index("function stepLabel(s) {"):page.index("function draw(mode) {")]
    check("S." not in label and "own" not in label, "a step's label reads the script", m)
    key = re.search(r'<details id="key"><summary>How to read this</summary><p>(.*?)</p>', page).group(1)
    check(key == "Italic lines are scripted by code. Upright text is the model’s. Bold lines with a source are the "
          "figure’s own printed words. A greeting without a source is ours.", f"the key: {key}", m)
    check("lind mode" not in page, "the page still speaks of a blind mode", m)
    return None


# ---------------------------------------------------------------- P10-J


def page_fn(*names) -> str:
    """The page's own functions of these names, as its source has them: on one line, or to a } of its own."""
    source = PAGE.read_text(encoding="utf-8")
    return "\n".join(re.search(rf"^function {n}\((?:.*\}}$|(?s:.*?)^\}})", source, re.M).group(0) for n in names)


def drawn(code: str, *names, functions=()):
    """run_js over the page's own pieces, with the little of a browser that they touch."""
    return run_js("let V=null,S={cast:{}},models=null,limit=null,live=null,run='r',found=null;const gone={};\n"
                  + page_js(*names) + "\n" + (page_fn(*functions) if functions else "") + "\n" + code)


NAMING = ("h", "word", "count", "list", "person", "short", "col", "ids", "nameIds", "hn", "keyOf", "dots", "toRecs", "pdfs", "toPdf")


def plain_text(html) -> str:
    return re.sub(r"<[^>]*>", "", html).replace("&#39;", "'").strip()


def limited(last, rounds, reason="round_cap") -> Run:
    """A chat that speaks in every round up to `rounds`, where it stops."""
    r = Run().host().four()
    r.round_end(1, CAST, "round_1_blind", last=last)
    for n in range(2, rounds + 1):
        for i, f in enumerate(CAST, 1):
            r.bind(f, n, i)
            r.speak(f, n, i, declarations=["no_material_change"])
        r.round_end(n, CAST, reason if n == rounds else "no_stop_signal", last=last,
                    decision="stop" if n == rounds else "continue")
    return r


def case_64(m):
    from choir.ring import LAST_ROUND
    check(LAST_ROUND == 3, f"a chat has {LAST_ROUND} rounds", m)
    for name, last, limit in (("new", 3, 3), ("saved before", None, 4)):
        r = limited(last, limit)
        view = build_view(r.events, NAMES)
        with unphrased():
            script = veneer.script(view)
        check(view["last_round"] == limit, f"{name}: the view's limit is {view['last_round']}", m)
        ends = {t["round"] for t, s in zip(view["turns"], script["turns"]) if s["last"]}
        check(ends == {limit}, f"{name}: last words in rounds {ends}", m)
        before = {t["round"] for t, s in zip(view["turns"], script["turns"])
                  if text(s["declares"]) == "I stand by what I have said."}
        check(before == {limit}, f"{name}: the line before them in rounds {before}", m)
        check(not any(x["rests"] for x in script["rounds"]), f"{name}: they rest their cases at the cap", m)
        with unphrased():
            early = veneer.script(build_view(limited(last, limit - 1, "all_no_material_change").events, NAMES))
        check(early["rounds"][-1]["rests"] and not any(t["last"] for t in early["turns"]),
              f"{name}: a stop in round {limit - 1} reads as the last", m)
        ended = next(i for i, e in enumerate(r.events, 1) if e["type"] == "round_complete")
        for n in range(1, len(r.events) + 1):
            got = build_view(r.events[:n], NAMES)["last_round"]
            check(got == (limit if n >= ended else None), f"{name}, first {n}: the limit is {got}", m)
        prefixes(r.events, name, m)
    check(build_view(Run().host("hub_and_spoke").four().answer().events, NAMES)["last_round"] is None,
          "private rooms have a limit", m)
    source = PAGE.read_text(encoding="utf-8")
    views = {str(n): {"last_round": n, "cast": [], "turns": [], "checks": [], "facts": None} for n in (3, 4)}
    got = drawn(f"const VIEWS={json.dumps(views)},OUT={{}};S={{rounds:[],cast:{{}}}};const nar=s=>s,say=()=>'';"
                "for(const k in VIEWS){V=VIEWS[k];OUT[k]=roundEnd({round:+k,stop:{reason:'round_cap'}})}",
                "h", "word", "short", "ids", "nameIds", "hn", "WHY", functions=("roundEnd",))
    if not isinstance(got, Skip):
        check("stops, three-round limit" in got["3"] and "stops, four-round limit" in got["4"],
              f"the page's stop reason: {got}", m)
    check("figure_ring: 'Figures, later rounds'" in source and "of up to ${V.last_round ?? limit}" in source
          and "rounds 2 to 4" not in source and "up to 4" not in source and "four-round" not in source,
          "the page states a limit of its own", m)
    return got if isinstance(got, Skip) else None


WORDS_FAILED = "The Detective’s report failed. Nothing was checked."


def undetected(*stages, report=False) -> Run:
    run = Run().host("hub_and_spoke").four()
    run.emit("editor_bound", "editor", {"prompt_sha256": "hash"})
    run.emit("editor_synthesis", "editor", {"disposition": "balanced_split", "answer": "One.",
             "convergence": [], "unresolved": [], "what_would_change": []})
    run.emit("detective_output", "detective", {"classes": {"traced": 1, "declared": 0, "synthesis": 0, "debate": 0}})
    if report:
        run.emit("detective_report", "detective", {"hard": 0, "soft": 0, "model_pass": "ok"})
    for stage in stages:
        run.emit("detective_error", "detective", {"stage": stage, "error": SECRET})
    return run.end()


def case_65(m):
    failed = {"hard": None, "soft": None, "model_pass": None, "skipped": None, "failed": True}
    runs = {"report": (undetected("report"), True), "step": (undetected("step"), True),
            "both": (undetected("report", "convergence"), True),
            "convergence": (undetected("convergence"), False),
            "a report, then convergence": (undetected("convergence", report=True), False)}
    views = {k: build_view(r.events, NAMES) for k, (r, _) in runs.items()}
    for k, (_, says) in runs.items():
        got = views[k]["detective"]
        check((got == failed) == says and SECRET not in json.dumps(views[k]), f"{k}: {got}", m)
    check(views["convergence"]["detective"] is None and "failed" not in
          views["a report, then convergence"]["detective"], "a convergence error is a failed report", m)
    with tempfile.TemporaryDirectory() as tmp:
        for i, (k, (run, says)) in enumerate(runs.items()):
            run.run_id = f"20260101T00003{i}Z-aaaa"
            for e in run.events:
                e["run_id"] = run.run_id
            d = write(Path(tmp), run)
            (d / "summary.json").write_text(json.dumps({
                "run_id": run.run_id, "started_at": "2026-01-01T00:00:10.000Z", "status": "complete",
                "ended_at": "2026-01-01T00:00:40.000Z", "duration_s": 30.0, "annotations": {}}))
            card = build_scorecard(d)
            for embedded in (False, True):
                page = render(card, embedded)
                said = page.count("The Detective’s report failed. Nothing was checked.")
                check((said >= 2) == says and (says or said == 0), f"{k}: the report says it {said} times", m)
                check(("so nobody looked for leaks" in page) == says, f"{k}: what to look at", m)
    got = drawn(f"const VIEWS={json.dumps(views)},OUT={{}};const SC={{detective:()=>''}};"
                "for(const k in VIEWS){V=VIEWS[k];OUT[k]=V.detective?[verdict(),detective(),stations().map(s=>s.note)]:null}",
                *NAMING, "over", "tally", "claims", "unread", "counts", "detective", "glass", "size", "SEATS", "ON", functions=("found1", "verdict", "stations"))
    if isinstance(got, Skip):
        return got
    for k, (_, says) in runs.items():
        if says:
            check(all(plain_text(x).startswith(WORDS_FAILED) for x in got[k][:2]) and got[k][2][4] == "Failed",
                  f"{k}: the page says {got[k]}", m)
    check(got["convergence"] is None and WORDS_FAILED not in json.dumps(got["a report, then convergence"]),
          "the page calls a convergence error a failed report", m)
    return None


def marks(html, tag) -> list[str]:
    return [re.sub(r"<[^>]*>", "", x).replace("&#39;", "'") for x in re.findall(rf"<{tag}(?: [^>]*)?>(.*?)</{tag}>", html)]


def case_66(m):
    said = ("\U0001d49c As carl_jung and sun_tzu's men say, a telephone is no use; carl_jung's telephone, "
            "not CARL_JUNG, my_carl_jung, carl_jungs or plato. I agree with saint_paul entirely.")
    r = Run().host()
    r.bind(A)
    r.speak(A, position=said, reasoning="plato and carl_jung")
    hit = {"matched_surface": "telephone", "channels": []}
    r.emit("horizon_reconciliation", "figure", {"hits": [hit], "unbridged": [hit]}, A)
    r.bind(B, 2, 1)
    quotes_ = ["use; carl_jung's telephone", "agree with saint_paul entirely"]
    r.speak(B, 2, 1, stances=[{"to": A, "relation": "agrees", "quote": q} for q in quotes_])
    view = build_view(r.events, NAMES)
    check(view["turns"][0]["said"]["position"] == said, "the view's text is not as it was said", m)
    stances = view["turns"][1]["said"]["stances"]
    got = drawn(f"V={json.dumps(view)};S={json.dumps(veneer.script(view))};const t=V.turns[0],OUT={{}};"
                "const at=p=>{found=p&&{key:keyOf(t),place:p};return words(t,'position',null,t.said.position)};"
                f"OUT.plain=at(null);OUT.found={json.dumps([s['quoted_turn']['place'] for s in stances])}.map(at);"
                "OUT.other=words(t,'reasoning',null,t.said.reasoning);"
                "OUT.quote=quoted(V.turns[1].said.stances[1],null,'Agrees with');"
                # a mark that begins inside an id takes in the whole name, and one round it stays as it is
                "t.unbridged=[];const c=t.said.position.indexOf('carl_jung');"
                "const cp=Array.from(t.said.position.slice(0,c)).length;"
                "OUT.inside=at({field:'position',index:null,start:cp+5,end:cp+13});"
                "V={...V,cast:[]};OUT.nobody=hn('carl_jung & plato');",
                *NAMING, "flag", "lab", "block", "voiceNames", "toWhom", functions=("words", "quoted"))
    if isinstance(got, Skip):
        return got
    want = ("\U0001d49c As Jung and Sun Tzu's men say, a telephone is no use; Jung's telephone, not CARL_JUNG, "
            "my_carl_jung, carl_jungs or plato. I agree with Paul entirely.")
    check(plain_text(got["plain"]) == want, f"drawn: {plain_text(got['plain'])}", m)
    check(marks(got["plain"], "u") == ["telephone", "telephone"], f"the term's marks: {marks(got['plain'], 'u')}", m)
    found = ["".join(marks(x, "mark")) for x in got["found"]]
    check(found == ["use; Jung's telephone", "agree with Paul entirely"], f"the quotes' marks: {found}", m)
    check(all(plain_text(x) == want for x in got["found"]), "a mark changes the words", m)
    check(marks(got["inside"], "mark") == ["Jung and"], f"a mark from inside an id: {marks(got['inside'], 'mark')}", m)
    check(plain_text(got["other"]) == "plato and Jung", f"no figure of the cast: {got['other']}", m)
    check("agree with Paul entirely" in plain_text(got["quote"]) and "saint_paul</" not in got["quote"],
          f"a quote: {got['quote']}", m)
    check(got["nobody"] == "carl_jung &#38; plato", f"with no cast: {got['nobody']}", m)
    source = PAGE.read_text(encoding="utf-8")  # every place that prints a model's words draws names
    raw = re.findall(r"\$\{h\(((?:\w+\.)*(?:quote|point|detail|reason|rationale|explanation|concept|answer|"
                     r"shortfall|missing_perspective|panel_tension|canonical_question|answer_criterion|"
                     r"where_encountered))\)\}", source)
    check(raw == ["q.canonical_question", "q.answer_criterion"],  # the proposal: no cast to name yet
          f"printed as it was written: {raw}", m)
    with tempfile.TemporaryDirectory() as tmp:
        d = reported(Path(tmp))
        card = build_scorecard(d)
        card["facts"]["cast"] = [{"figure_id": f, "name": NAMES[f]} for f in CAST]
        card["clusters"][1]["measures"][0]["items"] = [{
            "quote": "carl_jung says so, in carl_jungs", "class": "traced", "reason": None, "figures": ["carl_jung"],
            "own": [], "passages": [], "facts": []}]
        kept = json.dumps(card, default=str)
        for embedded in (True, False):
            page = render(card, embedded)
            check("<td>Jung says so, in carl_jungs</td>" in page and '<span class="under">Jung</span>' in page,
                  f"embedded={embedded}: an id in a claim", m)
        check(json.dumps(card, default=str) == kept, "the card changed", m)
    return None


async def case_67(m):
    async with serving() as (server, client, _root):
        reply = await client.get("/", follow_redirects=False)
        check(reply.status_code in (302, 303, 307) and reply.headers["location"] == "/view",
              f"/: {reply.status_code} {reply.headers.get('location')}", m)
        for path in ("/stream", "/stream/live", "/run/host"):
            for send in (client.get, client.post):
                reply = await send(path)
                check(reply.status_code == 404, f"{path}: {reply.status_code}", m)
        reply = await client.post("/run/20260101T000000Z-aaaa/respond", json={"kind": "view", "answer": ""})
        check(reply.status_code == 404 and "detail" in reply.json() and reply.json()["detail"] != "Not Found",
              f"respond: {reply.status_code} {reply.text}", m)
        check((await client.get("/health")).json() == {"status": "ok"}, "/health", m)
        check(not any(hasattr(server, x) for x in ("fake_body", "HostRequest", "editor_demo", "host_run")),
              "what only those routes used is still there", m)
    check(not (ROOT / "frontend" / "index.html").exists(), "the old page is still there", m)


def case_68(m):
    source = PAGE.read_text(encoding="utf-8")
    box = source[source.index('<div class="box">'):source.index('<p id="goes"')]
    order = [box.index(x) for x in ("<textarea", "<hr>", '<fieldset id="length"', '<button id="send"')]
    check(order == sorted(order) and "<p" not in box, f"the box: {order}", m)
    check(re.search(r"#home h1\{[^}]*font-style:italic", source), "the heading is not in italic", m)
    for gone_ in ("lengthsays", "A few minutes, a few cents", "Closing the tab stops it", "main caveat"):
        check(gone_ not in source, f"still there: {gone_}", m)
    check("window.onbeforeunload = e => { e.preventDefault(); return ''; };" in source,
          "the browser's own warning is gone", m)
    check(re.search(r"^textarea\{[^}]*resize:none;max-height:40vh", source, re.M)
          and "if ($('reply')) grow($('reply'))" in source, "a long text does not grow the box", m)
    handler = re.search(r"document\.addEventListener\('keydown', (e => \{\n  if \(!sends\(e\).*?\n\})\);", source,
                        re.S).group(1)
    keys = {"Return": {}, "Shift": {"shiftKey": True}, "Ctrl": {"ctrlKey": True}, "Cmd": {"metaKey": True},
            "composing": {"isComposing": True}, "composing, Safari": {"keyCode": 229}, "a letter": {"key": "a"}}
    got = run_js("let did=[];const send=()=>did.push('send'),reply=x=>did.push('reply '+x);\n" + page_js("sends")
                 + f"\nconst on={handler};const OUT={{}};for(const [k,x] of Object.entries({json.dumps(keys)}))"
                   "for(const id of ['question','reply','find'])for(const value of ['words',' ']){did=[];"
                   "on({key:'Enter',keyCode:13,...x,target:{id,value},preventDefault(){did.push('kept')}});"
                   "OUT[[k,id,value].join('/')]=did.join(' ')}")
    if isinstance(got, Skip):
        return got
    for k in keys:
        sends = k in ("Return", "Ctrl", "Cmd")
        want = {"question/words": "kept send", "reply/words": "kept reply text", "question/ ": "kept",
                "reply/ ": "kept"} if sends else {}
        for where in ("question/words", "question/ ", "reply/words", "reply/ ", "find/words", "find/ "):
            check(got[f"{k}/{where}"] == want.get(where, ""), f"{k} in {where}: {got[f'{k}/{where}']!r}", m)
    check("if ($('send').disabled || !question) return;" in source, "Return asks while Ask is disabled", m)
    return None


def at_each(events):
    """type → the views right after each event of it."""
    out: dict[str, list] = {}
    for n, e in enumerate(events, 1):
        out.setdefault(e["type"], []).append(build_view(events[:n], NAMES))
    return out


def asked_and_researched() -> Run:
    """Vague; answered; read again; scored, researched, scored again; the chat; a fact looked up; a report."""
    run = Run("20260101T000021Z-aaaa")
    run.emit("run_started", "system", {"note": "probe"})
    triaged(run, "clarify", gaps=())
    run.emit("awaiting_user", "system", {"kind": "clarify", "asked": {"question": "which?"}})
    run.emit("user_response", "system", {"kind": "clarify", "answer": "that", "via": "http"})
    triaged(run)
    scored(run, 3, "provisional")
    research_pass(run)
    scored(run, 6)
    run.emit("cast_corpus_search", "host", {})
    for e in Run().host().events[2:]:
        run.emit(e["type"], e["role"], e["payload"])
    for f in CAST:
        run.bind(f)
    for f in CAST:
        run.speak(f)
    run.round_end(1, CAST, "round_1_blind")
    research_pass(run, facts=1, stage="intervention")
    run.bind(B, 2, 1)
    run.speak(B, 2, 1)
    run.round_end(2, [B], "all_no_material_change", decision="stop")
    run.emit("editor_bound", "editor", {"prompt_sha256": "hash"})
    run.emit("editor_synthesis", "editor", {"disposition": "balanced_split", "answer": "One."})
    run.emit("detective_bound", "detective", {})
    run.emit("detective_report", "detective", {"hard": 0, "soft": 0, "model_pass": "ok"})
    return run.end()


def case_69(m):
    at = at_each(asked_and_researched().events)
    views = {"reading": at["host_bound"][0], "reading, after the answer": at["host_bound"][1],
             "the answer is in": at["user_response"][0], "scoring": at["host_score_bound"][0],
             "scoring again": at["host_score_bound"][1], "casting": at["cast_corpus_search"][0]}
    got = drawn(f"const VIEWS={json.dumps(views)},ROSTER=[],OUT={{}};for(const k in VIEWS){{V=VIEWS[k];OUT[k]=hostList()}}",
                "h", "count", "facts", "list2", functions=("hostList",))
    if isinstance(got, Skip):
        return got
    rows = {k: [(c, plain_text(x)) for c, x in re.findall(r'<li class="(\w*)">(.*?)</li>', v)]
            for k, v in got.items()}
    read, hard = "Reading the question", "Weighing how hard it is"
    want = {"reading": [("now", f"{read}, working"), ("", hard)],
            "reading, after the answer": [("now", f"{read}, working"), ("", hard)],
            "the answer is in": [("now", f"{read}, working"), ("", hard)],
            "scoring": [("ok", f"{read}, done"), ("now", f"{hard}, working")],
            "scoring again": [("ok", f"{read}, done"), ("now", f"{hard}, working")],
            "casting": [("ok", f"{read}, done"), ("ok", f"{hard}: 6 of 10, done")]}
    for k in want:  # the third and fourth steps: case 76
        check(rows[k][:2] == want[k] and len(rows[k]) == 4, f"{k}: {rows[k]}", m)
    source = PAGE.read_text(encoding="utf-8")
    ok = re.search(r"#words li\.ok::before\{([^}]*)\}", source).group(1)
    check("var(--ok)" in ok and "rotate:45deg" in ok and re.search(r"--ok:light-dark\(#\w+,#\w+\)", source),
          f"a finished step's mark: {ok}", m)
    views = {"first": at["research_query"][0], "third": at["research_results"][1], "second pass":
             at["research_query"][2]}
    work = re.search(r"  researching\(\) \{\n.*?\n  \},\n", source, re.S).group(0)
    got = drawn(f"const VIEWS={json.dumps(views)},OUT={{}},SC={{}},WORK={{{work}}};"
                "for(const k in VIEWS){V=VIEWS[k];OUT[k]=WORK.researching().words}", *NAMING)
    lists = {k: re.search(r'<div class="hits" data-list="(\w+)" tabindex="0" role="region" aria-label="[^"]+">',
                          v) for k, v in got.items()}
    check(all(lists.values()) and [lists[k].group(1) for k in views] == ["pre_panel", "pre_panel", "intervention"],
          f"the searches' own scrolling list: {got}", m)
    check(got["first"].count('class="hit"') == 1 and got["third"].count('class="hit"') == 2
          and got["first"].index("Using Exa") < got["first"].index('class="hits"'), f"its searches: {got}", m)
    css = {x: re.search(rf"{re.escape(x)}\{{([^}}]*)\}}", source).group(1) for x in
           ("#card24.fixed", "#card24.fixed #words", ".hits")}
    check(re.search(r"(?:^|;)height:\d+px;grid-template-rows:minmax\(0,1fr\)", css["#card24.fixed"]) and "overflow-y:auto" in css[".hits"]
          and css["#card24.fixed #words"].startswith("grid-template-rows:auto auto minmax(0,1fr)")
          and "classList.toggle('fixed', w?.key === 'researcher')" in source, f"the card grows: {css}", m)
    check("if (follows) o.scrollTop = o.scrollHeight;" in page_fn("patch"), "the newest is not kept in view", m)
    one_turn = Run().host()
    one_turn.bind(A)
    before = build_view(one_turn.events, NAMES)
    one_turn.emit("corpus_search", "figure", {"query": "what carl_jung said"}, A)
    got = drawn(f"const OUT=[{json.dumps(before)},{json.dumps(build_view(one_turn.events, NAMES))}].map(v=>{{V=v;"
                f"S={json.dumps(veneer.script(before))};return ended(V.turns[0])}});",
                *NAMING, "FAILURE", "over", "retries", "busy", functions=("ended",))
    check([plain_text(x) for x in got] == ["Considering", "Reading about what Jung said"], f"at work: {got}", m)
    check("${dots}Writing</p>" in source and "Searched for <q>" in source
          and not re.search(r"\$\{dots\}Working|'Working'|Searching for", source), "the words at work", m)
    return None


def case_70(m):
    run = asked_and_researched()
    at = at_each(run.events)
    failed = Run()
    triaged(failed)
    scored(failed, 3, "provisional")
    research_pass(failed, fails=True)
    failed.emit("host_decision_record", "host", {"original_question": "q", "triage": {"outcome": "proceed"},
                "classification": None, "scoring": None, "cast": None})
    hard, invalid = ends()["hard fail"][0], ends()["editor invalid"][0]
    H, R, F, E, D = range(5)
    views = {  # name → (the view, the stops with a tick, the one at work, the notes)
        "reading": (at["host_bound"][0], [], H, {}),
        "waiting": (at["awaiting_user"][0], [], H, {H: "Waiting for you", R: "Not needed"}),
        "reading again": (at["host_bound"][1], [], H, {}),
        "researching": (at["research_input"][0], [H], R, {}),
        "scoring again": (at["host_score_bound"][1], [R], H, {}),
        "casting": (at["cast_corpus_search"][0], [R], H, {}),
        "deliberating": (at["figure_bound"][0], [H, R], F, {}),
        "researching again": (at["research_input"][1], [H], R, {}),
        "a second round": (at["figure_bound"][4], [H, R], F, {}),
        "writing": (at["editor_bound"][0], [H, R, F], E, {}),
        "written": (at["editor_synthesis"][0], [H, R, F, E], None, {}),
        "inspecting": (at["detective_bound"][0], [H, R, F, E], D, {}),
        "reported": (at["detective_report"][0], [H, R, F, E, D], None, {}),
        "over": (at["run_complete"][0], [H, R, F, E, D], None, {}),
        "the research failed": (build_view(failed.end("run_failed").events, NAMES), [], None, {R: "Failed"}),
        "two figures failed": (build_view(hard.events, NAMES), [H], None, {}),
        "the Editor failed": (build_view(invalid.events, NAMES), [H, F], None, {E: "Failed"}),
        "the report failed": (build_view(undetected("report").events, NAMES), [H, F, E], None, {D: "Failed"}),
        "no report": (build_view(undetected("report").events[:-1], NAMES), [H, F, E], None, {D: "Failed"})}
    asks_view = Run().host()  # its decision is made, so it has a record, and it is at work again
    asks_view.emit("awaiting_user", "system", {"kind": "view", "asked": {"question": "what do you think?"}})
    views["gathering the four"] = (at["host_decision_record"][0], [R], H, {})
    views["asking for a view"] = (build_view(asks_view.events, NAMES), [], H, {H: "Waiting for you"})
    none_needed = Run()
    triaged(none_needed, gaps=())
    scored(none_needed, 3)
    views["no research"] = (build_view(none_needed.events, NAMES), [], H, {R: "Not needed"})
    got = drawn(f"const VIEWS={json.dumps({k: v[0] for k, v in views.items()})},OUT={{}},held=()=>false;"
                "for(const k in VIEWS){V=VIEWS[k];OUT[k]=stations()}", "SEATS", "ON", functions=("stations",))
    if isinstance(got, Skip):
        return got
    for k, (_, ticks, on, notes) in views.items():
        state = [x["state"] for x in got[k]]
        check([i for i, x in enumerate(state) if x == "done"] == ticks, f"{k}: ticks {state}, not {ticks}", m)
        check([i for i, x in enumerate(state) if x == "on"] == ([] if on is None else [on]), f"{k}: at work {state}", m)
        check({i: x["note"] for i, x in enumerate(got[k]) if x["note"]} == notes, f"{k}: {got[k]}", m)
    source = PAGE.read_text(encoding="utf-8")
    tick = re.search(r"^const TICK = '(.*)';$", source, re.M).group(1)
    check("<path d=" in tick and source.count("${TICK}") == 1, "the tick is not a shape, once a stop", m)
    check(".seat.done .tick{display:block}" in source and re.search(r"\.pic \.tick\{display:none", source)
          and ".pic .tick circle{fill:var(--ok)}" in source, "when the tick shows", m)
    check("state === 'done' ? ', done' : ''" in page_fn("relay"), "the hidden text does not say it", m)
    return None


def case_71(m):
    quiet = next(f for f in CAST if "arrives" not in veneer.phrases[f])
    printed = next((f for f in NAMES if "arrives" in veneer.phrases[f]), None)
    kept, veneer.GREETINGS = veneer.GREETINGS, {quiet: "Hail <all>.", printed: "never shown"}
    try:
        r = Run().host()
        r.bind(quiet)
        script = veneer.script(build_view(r.events, NAMES))
        mine = veneer.script(build_view(as_figure_of(printed), NAMES))["cast"][printed]
        veneer.GREETINGS = {}
        without = veneer.script(build_view(r.events, NAMES))["cast"][quiet]
    finally:
        veneer.GREETINGS = kept
    ours = script["cast"][quiet]
    check(ours["greets"] == {"voice": "figure", "parts": [{"text": "Hail <all>."}]}, f"ours: {ours['greets']}", m)
    for who, c in ((quiet, ours), (printed, mine)):
        check(text(c["arrives"]) == f"{veneer.short(who, NAMES[who])} has arrived."
              and c["arrives"]["voice"] == "narrator", f"{who}: {c['arrives']}", m)
    check((mine["greets"].get("own") or {}).get("shown") == veneer.phrases[printed]["arrives"]["shown"],
          f"its own printed words come first: {mine['greets']}", m)
    check(all(c["arrives"] is None and c["greets"] is None for f, c in script["cast"].items() if f != quiet),
          "a figure not yet here", m)
    check(without["arrives"] and without["greets"] is None, f"with no greeting: {without}", m)
    casts = {"ours": ours, "printed": mine, "none": without, "not here": {"arrives": None, "greets": None}}
    got = run_js("const col=f=>'';\n" + page_js("h", "parts", "arrival")
                 + f"\nconst C={json.dumps(casts)},OUT={{}};for(const k in C)OUT[k]=arrival(C[k]);")
    if isinstance(got, Skip):
        return got

    def line(who):
        return f'<p class="arr"><b style="">{veneer.short(who, NAMES[who])}</b> has arrived.</p>'
    phrase = {k: "".join(f"&#{ord(c)};" if c in "&<>\"'" else c for c in v)
              for k, v in veneer.phrases[printed]["arrives"].items() if k in ("shown", "source")}
    check(got["ours"] == line(quiet) + '<p class="greet">Hail &#60;all&#62;.</p>', f"ours: {got['ours']}", m)
    check(got["printed"] == f'{line(printed)}<p class="greet">{phrase["shown"]}</p><p class="src">{phrase["source"]}</p>',
          f"printed: {got['printed']}", m)
    check((got["none"], got["not here"]) == (line(quiet), ""), f"none: {got}", m)
    source = PAGE.read_text(encoding="utf-8")
    check("p.push(!chatRun() ? arrival(S.cast[t.figure_id]) :" in source and "${arrival(S.cast[c.figure_id])}" in source
          and "gloss" not in source, "how the page draws them", m)  # P11-A_18: in a chat, a message of its own
    greet, arr = (re.search(rf"\.{x}\{{([^}}]*)\}}", source).group(1) for x in ("greet", "arr"))
    check(greet == "font:600 18px/1.35 var(--serif)" and "italic" in arr and "center" not in arr
          and ".nar{text-align:center" in source, f"their looks: {greet} / {arr}", m)
    return None


# SHA-256 of veneer.GREETINGS as JSON: the words the owner approved, without the glosses they then dropped.
GREETINGS_SHA256 = "c6af0b2a032b827a652db23909bb75d5644606a3d0b934def7f7f49dd35938c8"


def case_73(m):
    held = json.dumps(veneer.GREETINGS, ensure_ascii=False, sort_keys=True)
    check(hashlib.sha256(held.encode()).hexdigest() == GREETINGS_SHA256, "not the lines the owner approved", m)
    for fid in NAMES:
        printed, ours = veneer.phrases[fid].get("arrives"), veneer.GREETINGS.get(fid)
        check((printed is None) != (ours is None), f"{fid}: printed {printed}, scripted {ours}", m)
        line = veneer.script(build_view(as_figure_of(fid), NAMES))["cast"][fid]["greets"]
        if printed:
            check((line.get("own") or {}).get("shown") == printed["shown"], f"{fid}: {line}", m)
        elif ours:
            check(line == {"voice": "figure", "parts": [{"text": ours}]},
                  f"{fid}: drawn as printed words, or not as approved: {line}", m)
    check(len(NAMES) == ROSTER_SIZE and set(veneer.GREETINGS) <= set(NAMES), "not the roster", m)
    said = set(veneer.GREETINGS.values())
    for path in (ROOT / "prompts").glob("*.md"):
        check(not any(x in path.read_text(encoding="utf-8") for x in said), f"{path.name} holds a greeting", m)


def as_figure_of(fid) -> list[dict]:
    r = Run().host()
    r.bind(B)
    return as_figure(r, fid)


def case_72(m):
    source = PAGE.read_text(encoding="utf-8")
    pane, head = (re.search(rf"{re.escape(x)}\{{([^}}]*)\}}", source).group(1) for x in
                  ("\n#pane", "#pane>header"))
    check("position:sticky;top:0" in head and "background:var(--bg)" in head and "z-index:1" in head,
          f"its heading row scrolls away, or is seen through: {head}", m)
    check("padding:0 20px 40px" in pane and "overflow-y:auto" in pane, f"a gap above the heading: {pane}", m)
    check(source.count('<button id="close"') == 1 and "const paneHtml = () => `<header>" in source
          and "redraw(P, paneHtml())" in source, "not in every view of it", m)


def choosing(order=None, retry=False, streamed=True, first_score=False, ask=False) -> Run:
    """The Host alone, to its record. order: whom it writes of, in turn; retry: the first reply is lost."""
    order = list(NAMES) if order is None else order
    run = Run("20260101T000022Z-aaaa")
    run.emit("run_started", "system", {"note": "probe"})
    triaged(run, gaps=("needs_research",) if first_score else ())
    if first_score:
        scored(run, 3, "provisional")
        research_pass(run)
    scored(run, 5)
    run.emit("cast_corpus_search", "host", {})
    run.emit("host_cast_bound", "host", {"figure_id_enum": list(NAMES), **({"streamed": True} if streamed else {})})

    def write(attempt, names):
        for n, f in enumerate(names):
            run.emit("host_cast_progress", "host", {"attempt": attempt, "written": n, "of": ROSTER_SIZE, "writing": f})
    if streamed and retry:
        write(1, order[:9])
        run.emit("round_trip_retry", "host", {"attempt": 1, "of": 1, "status": None})
    if streamed:
        write(1 + retry, order)
        run.emit("host_cast_progress", "host", {"attempt": 1 + retry, "written": len(order), "of": ROSTER_SIZE,
                                                "writing": None})
    run.emit("round_trip", "host", {})
    run.emit("host_cast", "host", {})
    if ask:
        run.emit("awaiting_user", "system", {"kind": "correction", "timeout_s": 900, "asked": {
            "canonical_question": "q", "answer_criterion": "c", "topology": "token_ring", "cast": CAST}})
        run.emit("user_response", "system", {"kind": "correction", "answer": {"accept": True}, "via": "http"})
    for e in Run().host().events[2:]:
        run.emit(e["type"], e["role"], e["payload"])
    return run


def case_74(m):
    for name, run in {"as it goes": choosing(), "a retry": choosing(retry=True), "read whole": choosing(streamed=False),
                      "researched": choosing(first_score=True)}.items():
        streamed, seen, kinds = name != "read whole", [], []
        for n, e in enumerate(run.events, 1):
            kinds.append(e["type"])
            got = build_view(run.events[:n], NAMES)["progress"]["cast"]
            stands = any(x["type"] == "host_scoring" and x["payload"]["score_status"] == "final" for x in run.events[:n])
            state = (None if not stands else "done" if "host_cast" in kinds else
                     "assessing" if "cast_corpus_search" in kinds else "searching")
            check((got or {}).get("state") == state, f"{name}, first {n}: {got}, not {state}", m)
            counts = {k: v for k, v in (got or {}).items() if k != "state"}
            if not streamed or "host_cast_bound" not in kinds:
                check(not any(v is not None for v in counts.values()), f"{name}, first {n}: counts {counts}", m)
            elif e["type"] == "host_cast_progress":
                check(counts == e["payload"], f"{name}, first {n}: {counts}", m)
                seen.append((counts["attempt"], counts["written"]))
            elif e["type"] in ("host_cast_bound", "round_trip_retry"):
                check(counts == {"attempt": 1 + (e["type"] == "round_trip_retry"), "written": 0, "of": ROSTER_SIZE,
                                 "writing": None}, f"{name}, first {n}: {counts}", m)
        check(seen == ([(1, n) for n in range(9)] if name == "a retry" else [])
              + ([(1 + (name == "a retry"), n) for n in range(ROSTER_SIZE + 1)] if streamed else []), f"{name}: {seen}", m)
        check([s["kind"] for s in steps(run.events)] == ["host"], f"{name}: steps {steps(run.events)}", m)
    again = choosing().events
    again = again + [{**e, "seq": e["seq"] + len(again)} for e in choosing().events[1:4]]
    check(build_view(again, NAMES)["progress"]["cast"] is None, "a new reading of the question keeps the old count", m)


def case_75(m):
    def said(events):
        view = build_view(events, NAMES)
        line = veneer.script(view)["now"]
        return view["now"], "".join(p.get("text") or p["name"] for p in line["parts"]) if line else None
    look, reads = "The Host looks for four who can speak to it.", "The Host reads what came back."
    for name, run in {"as it goes": choosing(), "a retry": choosing(retry=True)}.items():
        for n, e in enumerate(run.events, 1):
            now, line = said(run.events[:n])
            want = {"host_scoring": look, "cast_corpus_search": look, "host_cast_bound": reads,
                    "round_trip_retry": reads, "host_cast": "The Host names its four."}.get(e["type"])
            if e["type"] == "host_cast_progress":
                who = e["payload"]["writing"]
                want = f"The Host is considering {NAMES[who]}." if who else "The Host names its four."
            if want:
                check((now, line) == ("casting", want), f"{name}, first {n}: {now}, {line}", m)
    whole = choosing(streamed=False).events
    got = [said(whole[:n]) for n in range(1, len(whole) + 1)]
    check({x for x in got if x[0] == "casting"} == {("casting", look)}, f"read whole: {set(got)}", m)
    events = choosing(first_score=True).events
    stages = [said(events[:n])[0] for n in range(1, len(events) + 1)]
    check(list(dict.fromkeys(stages)) == ["triage", "scoring", "researching", "casting", "gathering"]
          and stages.index("casting") > max(i for i, s in enumerate(stages) if s == "researching"),
          f"with research: {stages}", m)
    first = next(n for n, e in enumerate(events, 1) if e["type"] == "host_scoring")
    check(said(events[:first])[0] == "scoring", "a first score begins the choosing", m)


def case_76(m):
    other = [*list(NAMES)[1:], next(iter(NAMES))]  # no one in their roster place, whatever the count
    runs = {"order": choosing().events, "retry": choosing(retry=True).events, "whole": choosing(streamed=False).events,
            "other": choosing(order=other).events}
    views = {k: [build_view(e[:n], NAMES) for n in range(1, len(e) + 1)] for k, e in runs.items()}
    years = sort_years()  # P11-A_02: the roster as /view/roster gives it, and the wall drawn first, as stage() does
    roster = [{"figure_id": f, "name": n, "sort_year": years[f]} for f, n in NAMES.items()]
    got = drawn(f"const VIEWS={json.dumps(views)},ROSTER={json.dumps(roster)},AV={{ids:['x']}},OUT={{}},face=f=>f;let wrote={{key:'',ids:[]}};"
                "OUT.wall=all24();"
                "for(const k in VIEWS){run=k;OUT[k]=VIEWS[k].map(v=>{V=v;return [hostList(),counted(),judged()]})}",
                "h", "count", "facts", "list2", "order", "byTime", "faceOrder", "fullName", "all24",
                functions=("hostList", "counted", "judged"))
    if isinstance(got, Skip):
        return got
    in_time = "".join(sorted(NAMES, key=lambda f: (years[f], f)))  # P11-A_02: the wall in time order
    check(got["wall"] == f'<div class="grid24" style="--cols:{-(-ROSTER_SIZE // 4)}">{in_time}</div>',
          f"the wall's order: {got['wall']}", m)
    names = ["Reading the question", "Weighing how hard it is", f"Searching all {ROSTER_SIZE} libraries",
             "Assessing who fits"]
    for k, events in runs.items():
        for e, (html, counted, judged) in zip(events, got[k]):
            rows = [(c, plain_text(x)) for c, x in re.findall(r'<li class="(\w*)">(.*?)</li>', html)]
            check([t.split(",")[0].split(":")[0] for _, t in rows] == names, f"{k}, {e['type']}: {rows}", m)
            marks = [c for c, _ in rows]
            want = {"host_bound": ["now", "", "", ""], "host_score_bound": ["ok", "now", "", ""],
                    "host_scoring": ["ok", "ok", "now", ""], "cast_corpus_search": ["ok", "ok", "ok", "now"],
                    "host_cast_bound": ["ok", "ok", "ok", "now"], "host_cast_progress": ["ok", "ok", "ok", "now"],
                    "host_cast": ["ok"] * 4, "host_decision_record": ["ok"] * 4}.get(e["type"])
            check(want is None or marks == want, f"{k}, {e['type']}: {marks}", m)
            p = e["payload"]
            if e["type"] == "round_trip":  # all are written, and the choice is not checked yet
                check(counted == ("" if k == "whole" else f": {ROSTER_SIZE} of {ROSTER_SIZE}"),
                      f"{k}, at the end: {counted}", m)
                continue
            if e["type"] != "host_cast_progress":
                check(counted == "", f"{k}, {e['type']}: counts {counted}", m)
                continue
            check(counted == f": {p['written']} of {ROSTER_SIZE}", f"{k}: {counted} at {p}", m)
            order = other if k == "other" else list(NAMES)
            check(sorted(judged) == sorted(order[:p["written"]]), f"{k}: lit {judged} at {p}", m)
    check(all(not judged for _, _, judged in got["whole"]), "lights with no count", m)
    source = PAGE.read_text(encoding="utf-8")
    check("passing" not in source and "setInterval(pass" not in source, "the lights in passing are still there", m)
    check("#card24.host{height:330px" in source and "#card24.host{height:366px" in source
          and "classList.toggle('host', w?.key === 'host' || w?.key === 'all24')" in source, "the card's size", m)
    work = re.search(r"^const WORK = \{\n(.*?)^\};", source, re.M | re.S).group(1)
    check("key: 'host', picture: SC.host" in work and "scoring: () => WORK.triage()" in work
          and "gathering: () => wall(V.cast)" in work and work.count("hostList()") == 2, "which cards have the list", m)
    check('<p id="caption"></p>' in source and '<p id="told" class="vh" aria-live="polite"></p>' in source
          and "told: 'The Host is choosing four'" in source, "a screen reader hears every figure", m)
    return None


async def case_83(m):
    """P11-A_02 (S4): wherever the page shows the whole roster the faces run in time order (birth, else
    the horizon year; ties by id), from /view/roster's sort_year, which keeps the roster's order; the
    Host-order guess still reads the roster's order; the columns come from the roster's length."""
    years = sort_years()
    for f in NAMES:
        profile = json.loads((ROOT / "horizons" / "profiles" / f"{f}.json").read_text(encoding="utf-8"))
        born = profile["lived"]["born"]
        check(years[f] == (born if born is not None else profile["horizon_year"]), f"{f}: {years[f]}", m)
    want = sorted(NAMES, key=lambda f: (years[f], f))
    unborn = [f for f in want if json.loads((ROOT / "horizons" / "profiles" / f"{f}.json").read_text(
        encoding="utf-8"))["lived"]["born"] is None]
    check(len(want) == ROSTER_SIZE and unborn == ["sun_tzu", "saint_paul", "murasaki_shikibu"],
          f"by the horizon year: {unborn}", m)
    roster = [{"figure_id": f, "name": n, "sort_year": years[f]} for f, n in NAMES.items()]
    async with serving() as (_server, client, _root):
        got_roster = (await client.get("/view/roster")).json()
    check(got_roster == roster, "/view/roster is not the roster's order with each sort_year", m)
    writing = next(n for n in range(1, ROSTER_SIZE) if want[n] != list(NAMES)[n])  # a place the orders differ
    fresh = choosing()  # a reader who opens the page mid-cast: told of no earlier writing
    at = next(n for n, e in enumerate(fresh.events, 1)
              if e["type"] == "host_cast_progress" and e["payload"]["written"] == writing)
    view = build_view(fresh.events[:at], NAMES)
    small = [{"figure_id": f"f{n:02d}", "name": f"F{n}", "sort_year": 2000 - n} for n in range(24)]
    code = ("let wrote={key:'',ids:[]};const OUT={},W={style:{}},$=()=>W,redraw=(e,x)=>{e.html=x},face=f=>`[${f}]`,"
            "AV={ids:['x']};let ROSTER;"
            "for(const [k,r] of Object.entries(ROSTERS)){ROSTER=r;wrote={key:'',ids:[]};const wall=all24();waits();"
            "V=VIEW;OUT[k]={wall,home:[W.style.cssText,W.html],shown:faceOrder(),order:order(),lit:judged()}}")
    got = drawn(f"const VIEW={json.dumps(view)},ROSTERS={json.dumps({'all': roster, 'small': small})};" + code,
                "h", "order", "byTime", "faceOrder", "fullName", "all24", "waits", functions=("judged",))
    if isinstance(got, Skip):
        return got
    a, s = got["all"], got["small"]
    check(a["shown"] == want, f"the display order: {a['shown'][:8]}…", m)
    check(a["order"] == list(NAMES), "the page's own roster order was changed", m)
    check(a["wall"] == f'<div class="grid24" style="--cols:{-(-ROSTER_SIZE // 4)}">'
          + "".join(f"[{f}]" for f in want) + "</div>", f"the casting picture: {a['wall'][:90]}…", m)
    check(a["home"] == [f"--half:{-(-ROSTER_SIZE // 2)};--quarter:{-(-ROSTER_SIZE // 4)}",
                        "".join(f"[{f}]" for f in want)], f"the home screen: {a['home'][0]}", m)
    check(sorted(a["lit"]) == sorted(list(NAMES)[:writing]), f"lit at {writing} written: {a['lit']}", m)
    check(s["shown"] == [f"f{n:02d}" for n in reversed(range(24))] and 'style="--cols:6"' in s["wall"]
          and s["home"][0] == "--half:12;--quarter:6", f"24 figures: {s['home'][0]} {s['wall'][:40]}", m)
    source = PAGE.read_text(encoding="utf-8")
    for css in (".grid24{position:absolute;inset:0;display:grid;grid-template-columns:repeat(var(--cols,6),",
                ".grid24{grid-template-columns:repeat(var(--cols,8),",
                ".wait{display:grid;grid-template-columns:repeat(var(--half,12),",
                "@media(max-width:760px){.wait{grid-template-columns:repeat(var(--quarter,8),"):
        check(css in source, f"the columns are not the roster's: {css}", m)
    check(not re.search(r"repeat\((?:7|14),", source), "a column count written as 7 or 14", m)
    check('<div class="gal">${byTime(ROSTER).map((f, i) =>' in source, "the pane's gallery is not in time order", m)
    skin = (ABOUT / "skin.js").read_text(encoding="utf-8")
    comparator = re.search(r"^ const byTime=(Y=>.*?);$", skin, re.M).group(1)
    options = [{"value": f} for f in NAMES]
    strip = run_js(f"const Y={json.dumps(years)},O={json.dumps(options)};const OUT=[...O].sort(({comparator})(Y)).map(o=>o.value);")
    check(strip == want, f"the About strip's order: {strip[:6]}…", m)
    check("fetch('/view/roster')" in skin and ".slice(1).sort(byTime(Y)).map(o=>" in skin,
          "the About strip is not drawn in that order", m)
    return None


def two_casts(asked="alternates", over=True) -> tuple[Run, list[str]]:
    """A Host that names a second four, at its card; with `over`, answered for `asked`, its record written."""
    others = [f for f in NAMES if f not in CAST][:4]
    run = choosing(ask=True)
    end = next(n for n, e in enumerate(run.events, 1) if e["type"] == "awaiting_user")
    later, run.events = run.events[end:], run.events[:end]
    run.events[-1]["payload"]["asked"]["alternates"] = others
    if over:
        for e in copy.deepcopy(later):
            if e["type"] == "user_response":
                e["payload"]["answer"] = {"accept": True, "cast": asked}
            if e["type"] == "host_decision_record":
                e["payload"]["cast"].update(alternates=others, alternates_fault=None)
                e["payload"]["cast"]["output"]["candidate_assessments"] += [
                    {"figure_id": f, "question_fit": {"reason": f"why {f}", "rating": "strong"}} for f in others]
                e["payload"]["cast_asked"] = asked
            run.emit(e["type"], e["role"], e["payload"])
    return run, others


def case_78(m):
    card, others = two_casts(over=False)
    plain = choosing(ask=True)
    plain.events = plain.events[:next(n for n, e in enumerate(plain.events, 1) if e["type"] == "awaiting_user")]
    runs = {"two": card, "one": plain, "first": two_casts("first")[0], "alternates": two_casts()[0],
            "before": choosing()}
    views = {k: build_view(r.events, NAMES) for k, r in runs.items()}
    scripts = {k: veneer.script(v) for k, v in views.items()}
    check([c["figure_id"] for c in views["alternates"]["cast"]] == others
          and [c["figure_id"] for c in views["first"]["cast"]] == CAST, "who sits", m)
    for k, v in views.items():
        check(bool(scripts[k]["two_casts"]) == (k in ("two", "first", "alternates")), f"{k}: the two casts' names", m)
    for n in range(1, len(card.events) + 1):
        check(build_view(card.events[:n], NAMES)["cast"] == [], f"first {n}: the cast is known before the choice", m)
    got = drawn(f"const VIEWS={json.dumps(views)},SCRIPTS={json.dumps(scripts)},ROSTER=[],OUT={{}};"
                "const drafts={clarify:'',correction:'',view:''},card=(r,n,b)=>b,bot=r=>r,isNew=()=>null,"
                "face=(f)=>`[${f}]`,watching=()=>true,over=()=>false,pend=()=>'';const AV={role:r=>r};"
                "for(const k in VIEWS){V=VIEWS[k];S=SCRIPTS[k];const p=V.pauses.find(p=>p.open);"
                "OUT[k]=p?pauseCard(p):hostCard();OUT[k+'/tab']=PANE.cast()}",
                *NAMING, "EXITS", "lab", "who", "disc", "OWN_WORDS", "PANE", "asked2", functions=("casts", "pauseCard", "hostCard"),
                )
    if isinstance(got, Skip):
        return got
    two = got["two"]
    halves = re.findall(r'<section class="cast2.*?</section>', two, re.S)
    check(len(halves) == 2, f"{len(halves)} casts on the card", m)
    if len(halves) == 2:
        for half, four, title, line, button, code in (
                (halves[0], CAST, "The Host’s first choice", "The strongest match for your question.",
                 "Ask these four", "first"),
                (halves[1], others, "The alternates", "The Host’s next best four.", "Ask the alternates", "alternates")):
            check(re.findall(r"\[(\w+)\]", half) == four, f"{title}: {re.findall(r'.(.w+).', half)[:4]}", m)
            names = [plain_text(x) for x in re.findall(r"<b>(.*?)</b><span class=\"small\">.*?</span>", half)]
            check(names == [veneer.short(f, NAMES[f]) for f in four], f"{title}: {names}", m)
            check(all(veneer.HANDLES[f] in half for f in four) and title in half and line in half, f"{title}: words", m)
            check(re.findall(r'data-reply="(\w+)">([^<]*)<', half) == [(code, button)], f"{title}: its button", m)
    check("Yes, go ahead" not in two and 'id="notquite"' in two and "the canonical question" not in two, "its line", m)
    one = got["one"]
    check('data-reply="accept">Yes, go ahead<' in one and "cast2" not in one and one.count("<span>[") == 4
          and "The Host chooses who speaks and how." in one, "the card with one cast changed", m)
    for k, asked in (("first", 0), ("alternates", 1)):
        halves = re.findall(r'<section class="cast2.*?</section>', got[k], re.S)
        check([("These four were asked." in x, "Not asked." in x, 'cast2 asked"' in x) for x in halves]
              == [(n == asked, n != asked, n == asked) for n in (0, 1)], f"{k}: which was asked", m)
        check("<button class" not in "".join(halves), f"{k}: a button on a finished run", m)
        tab = got[f"{k}/tab"]
        check(all(f"why {f}" in plain_text(tab) or f in tab for f in (*CAST, *others))
              and tab.count(". Asked</h3>") == 1, f"{k}: the Cast tab", m)
    check("cast2" not in got["before"] and "Cast: " in got["before"] and "The alternates" not in got["before/tab"],
          "a run from before reads otherwise", m)
    source = PAGE.read_text(encoding="utf-8")
    check("how === 'first' || how === 'alternates' ? {accept: true, cast: how}" in source, "what a button sends", m)
    return None


def case_77(m):
    whole, question = choosing(), choosing(ask=True)
    question.emit("awaiting_user", "system", {"kind": "view", "timeout_s": 900, "asked": {"question": "v"}})
    question.emit("user_response", "system", {"kind": "view", "answer": "", "via": "http"})
    others = [f for f in NAMES if f not in CAST][:4]
    refused = choosing(ask=True)  # "Not quite": other four were proposed, and the Host reads the question again
    refused.events = refused.events[:next(n for n, e in enumerate(refused.events, 1) if e["type"] == "user_response")]
    refused.events[-2]["payload"]["asked"]["cast"] = others
    refused.events[-1]["payload"]["answer"] = {"correction": "x"}
    for e in choosing().events[1:]:
        refused.emit(e["type"], e["role"], e["payload"])

    def views(run):
        return [build_view(run.events[:n], NAMES) for n in range(1, len(run.events) + 1)]
    failed = choosing()
    failed.events = failed.events[:next(n for n, e in enumerate(failed.events, 1) if e["type"] == "host_cast")]
    failed.end("run_failed", error="x")
    second, _ = two_casts()
    late = choosing().four()
    alone = choosing()  # the Host alone: complete the moment the four are known
    alone.emit("detective_skipped", "detective", {"reason": "host-only"})
    alone.end()
    code = f"const ALL={json.dumps({'whole': views(whole), 'refused': views(refused), 'others': others, 'question': views(question), 'failed': views(failed), 'second': views(second), 'late': views(late), 'alone': views(alone), 'four': CAST})};" + """
const OUT={};let calling=null,hold=null,at_=0,queue=[],steps=[],k=0,room=null,screen='run',tab=null,shown=null,playing=false;
let seen=[],signs=[],chatted='',focused=0,inview=0,away=false;const ROSTER=[{figure_id:'x'}],innerWidth=1280;
const setTimeout=(f,ms)=>{const t={f,at:at_+ms};queue.push(t);return t},clearTimeout=t=>{queue=queue.filter(x=>x!==t)};
const still={matches:false},document={title:'',get hidden(){return away},hasFocus:()=>!away},performance={now:()=>at_};
const SC={},AV={ids:[]},face=f=>f,nar=x=>x,day=x=>x,say=()=>'',hostCard=()=>'',cell=()=>'',roundOne=()=>'',msg=()=>'',roundEnd=()=>'',side=()=>{},clock=()=>{};
const pauseCard=p=>p.open?'ASKS':'asked',dom={stage:{},card24:{scrollIntoView(){inview++}}},card={focus(){focused++},scrollIntoView(){}};
const $=i=>i==='card'?(chatted.includes('ASKS')?card:null):dom[i]??=({});
const picture=()=>{const w=V&&!room?work():null;$('stage').hidden=!w;return !w?null:calling&&calling.at<4?calling.cast[calling.at].figure_id:w.four?'wall':w.key};
function stage(){if(!V&&calling)hush();const p=picture();if(seen.at(-1)?.[1]!==p)seen.push([at_,p])}
// every sign of the question at once: the card, the tab's mark, the bar's note, what the pane and the left column read
function look(){const x=[chatted.includes('ASKS'),document.title.startsWith('●'),stations()[0].note==='Waiting for you',pauses().some(p=>p.open),Boolean(live?.pause)];
  if(JSON.stringify(signs.at(-1)?.slice(1))!==JSON.stringify(x))signs.push([at_,...x])}
function draw(){chatted=chat();stage();inView();look()}
const pass=ms=>{const end=at_+ms;for(;;){queue.sort((a,b)=>a.at-b.at);if(!queue.length||queue[0].at>end)break;const t=queue.shift();at_=t.at;try{t.f()}catch(e){broken++}}at_=end};
let broken=0,oops=0;
const begin=id=>{at_=0;queue=[];seen=[];signs=[];chatted='';oops+=broken;focused=inview=broken=0;away=false;run=id;live={id,data:null,born:{}};V=null;calling=null;hold=null;document.title=''};
const feed=view=>{live.data={view,steps:[],models:null,script:{rounds:[],cast:{}}};try{arrived()}catch(e){broken++}};  // as refresh() does
const asks=kind=>ALL.question.findIndex(v=>v.pauses.some(p=>p.kind===kind&&p.open)),card1=asks('correction'),asking=asks('view');
const toCard=()=>ALL.question.slice(0,card1+1).forEach(feed),yes=()=>{feed(ALL.question[card1+1]);focused=0;signs=[];seen=[]},toAsk=()=>{toCard();yes();ALL.question.slice(card1+2,asking+1).forEach(feed)};
const called=()=>seen.map(x=>x[1]).filter(x=>ALL.four.includes(x)||ALL.others.includes(x));
// the Host's card is there and nobody has said yes: nobody is called, and the card is not held
begin('y');toCard();OUT.card=signs.at(-1);pass(9000);OUT.unsaid=[called(),signs.at(-1)];yes();ALL.question.slice(card1+2,asking).forEach(feed);pass(9000);OUT.said=called();
OUT.lit=begin('s')||ALL.second.slice(0,ALL.second.findIndex(v=>v.host)).map(v=>{feed(v);const w=work();return w?.four??[]}).flat();
ALL.second.slice(ALL.second.findIndex(v=>v.host)).forEach(feed);pass(5000);OUT.secondcalled=called();pass(2000);OUT.secondwall=work()?.four;
begin('n');ALL.refused.forEach(feed);pass(9000);OUT.refused=called();
// a run with no question, watched throughout; then opened again, then seen again as it goes on
begin('a');ALL.whole.forEach(feed);pass(20000);OUT.whole=seen;seen=[];feed(ALL.whole.at(-1));pass(9000);OUT.again=seen;
// the question arrives at the same moment as the yes: held until the fourth has had their turn; then answered, and the run goes on
begin('b');toAsk();OUT.held=[signs.at(-1),focused,inview,V.now];pass(5999);OUT.before=[signs.length,focused,inview];pass(20000);
OUT.question=[[...seen],signs.at(-1),focused];ALL.question.slice(asking+1).forEach(feed);OUT.answered=[signs.at(-1),picture()];
// it opens later, during the third; then skipped
begin('b2');toCard();yes();ALL.question.slice(card1+2,asking).forEach(feed);pass(3100);feed(ALL.question[asking]);OUT.midway=signs.at(-1);skip();OUT.skip=[signs.at(-1),focused,picture()];pass(20000);OUT.skiplater=focused;
// nobody at the page when it comes; and one who leaves during the call for another run
begin('b3');away=true;toAsk();OUT.away=[signs.at(-1),called()];pass(9000);away=false;back();OUT.backasks=[held(),signs.at(-1)];pass(5999);OUT.back=[called(),signs.at(-1)];pass(9000);seen=[];back();pass(9000);OUT.backtwice=called();
// away until a figure has finished speaking; away, then gone to another run
begin('b31');away=true;ALL.late.forEach(feed);away=false;back();pass(9000);OUT.toolate=called();
begin('b32');away=true;ALL.whole.forEach(feed);run='other';away=false;back();run='b32';back();pass(9000);OUT.gone=called();
begin('b4');toAsk();pass(1000);run='other';release();OUT.left=[document.title.startsWith('●'),Boolean(live.pause)];
// reduced motion: no call, nothing held
still.matches=true;begin('b5');toAsk();OUT.stillasks=[signs.at(-1),focused];still.matches=false;
// the run ends while the question is held: nothing is held any more, and nothing is asked
begin('b6');toAsk();pass(1000);feed(ALL.failed.at(-1));OUT.ended=[held(),picture(),signs.at(-1)];pass(9000);OUT.endedlater=focused;
// the call broken on purpose: its drawing fails, at once or at the second; its own clock is lost
{OUT.oops=oops+broken;const real=stage;stage=()=>{if(calling)throw Error('broken');real()};begin('b7');toAsk();pass(5999);const was=focused;pass(2);OUT.broken=[was,signs.at(-1),focused,broken>0];
begin('b8');stage=()=>{if(calling?.at===1)throw Error('broken');real()};toAsk();pass(6001);OUT.broken2=[signs.at(-1),focused,broken>0];stage=real}
begin('b9');toAsk();clearTimeout(calling.timer);pass(5999);OUT.lost=[focused];pass(2);OUT.lost.push(signs.at(-1),focused,picture());
// skipped in the second; a skip on the wall does nothing
begin('c');ALL.whole.forEach(feed);pass(2000);OUT.shouting=shouting();skip();OUT.after=shouting();pass(9000);OUT.skipped=seen;
// the run fails as the four are known, and during the call
begin('d');ALL.failed.forEach(feed);pass(9000);OUT.failed=seen;
begin('e');ALL.whole.forEach(feed);pass(1600);feed(ALL.failed.at(-1));pass(9000);OUT.fails=seen;
// a figure has spoken during the call: the view is the newest, and the call ends by itself
begin('f');for(const v of ALL.late){feed(v)}OUT.spoken=V.turns.filter(t=>t.said).length;pass(20000);OUT.late=seen;
// the run is complete at once, and its stream is over: told only of the end, the page still calls them
begin('j');ALL.alone.filter(v=>v.now).slice(0,-2).forEach(feed);feed(ALL.alone.at(-1));live=null;pass(20000);OUT.alone=seen;
// elsewhere when they were chosen, back afterwards
begin('g');run='other';ALL.whole.forEach(feed);run='g';feed(ALL.whole.at(-1));pass(9000);OUT.elsewhere=seen;
// reduced motion
still.matches=true;begin('h');ALL.whole.forEach(feed);pass(9000);OUT.still=seen;still.matches=false;
// a finished run: opened at its last step; stepped to the choice by hand; played, twice
live=null;steps=[{kind:'host'},{kind:'arrives'}];const at=ALL.whole.at(-1);
at_=0;seen=[];run='i';V=ALL.late.at(-1);k=1;stage();OUT.opened=seen;seen=[];V=at;k=0;stage();pass(9000);OUT.hand=seen;
seen=[];at_=0;let went=null;call(V.cast,()=>{went=at_});pass(20000);OUT.played=[seen,went];OUT.twice=call(V.cast,()=>{});
"""
    got = drawn("const VIEWS=0;" + code, *NAMING, "over", "watching", "pauses", "held", "here", "chatRun", "stepId",
                "SEATS", "ON", "ENDED", "retries", "busy", "facts", "list2", "order",
                "fullName", "all24", "WORK", "waiting", "size", "shouting", "broke", "CALL_MS",
                "onscreen", "back",
                functions=("hostList", "wall", "call", "onward", "hush", "chosen", "work", "inView", "release", "skip", "arrived", "question",
                           "present", "take", "chat", "stations"))
    if isinstance(got, Skip):
        return got
    four = [[1500 * i, f] for i, f in enumerate(CAST)]
    run = [["host"], ["all24"], *[[f] for f in CAST], ["wall"]]
    check([x[1:] for x in got["whole"]] == run and got["whole"][2:] == [*four, [6000, "wall"]], f"{got['whole']}", m)
    check([p for _, p in got["again"]] == ["wall"], f"shown again: {got['again']}", m)
    check(got["oops"] == 0, f"{got['oops']} errors where nothing was broken", m)
    no, yes = [False] * 5, [True] * 5
    check(got["held"][0][1:] == no and got["held"][1] == 0 and got["held"][2] > 0 and got["held"][3] == "waiting",
          f"the question shows during the call: {got['held']}", m)
    check(got["before"][0] == 1 and got["before"][1] == 0 and got["before"][2] >= 4, f"before the end: {got['before']}", m)
    check(got["card"][1:] == yes and got["unsaid"][0] == [] and got["unsaid"][1][1:] == yes,
          f"before the yes: {got['card']} {got['unsaid']}", m)
    check(got["said"] == CAST, f"after it: {got['said']}", m)
    check(got["refused"] == CAST, f"after Not quite: {got['refused']}", m)
    check(got["lit"] == [], f"lit before the choice: {got['lit']}", m)
    check(got["secondcalled"] == others == got["secondwall"],
          f"the alternates asked: {got['secondcalled']} called, {got['secondwall']} on the wall", m)
    check([x for x in got["question"][0] if x[1] in CAST or x[0]] == [*four, [6000, None]]
          and got["question"][1:] == [[6000, *yes], 1],
          f"the question after the fourth: {got['question']}", m)
    check(got["answered"][0][1:] == no and got["answered"][1] == "wall", f"answered: {got['answered']}", m)
    check(got["midway"][1:] == no and got["skip"] == [[3100, *yes], 1, None] and got["skiplater"] == 1,
          f"a skip: {got['midway']} {got['skip']}", m)
    check(got["away"] == [[0, *yes], []], f"nobody at the page: {got['away']}", m)
    check(got["backasks"][0] is False and got["backasks"][1][1:] == yes and got["back"][0] == CAST
          and got["back"][1][1:] == yes and got["backtwice"] == [],
          f"back at it: {got['backasks']} {got['back']} {got['backtwice']}", m)
    check(got["toolate"] == [] and got["gone"] == [], f"too late: {got['toolate']} {got['gone']}", m)
    check(got["left"] == [True, True], f"gone to another run: {got['left']}", m)
    check(got["stillasks"] == [[0, *yes], 1], f"reduced motion: {got['stillasks']}", m)
    check(got["ended"][:2] == [False, None] and got["ended"][2][1:] == no and got["endedlater"] == 0,
          f"the run ends: {got['ended']}", m)
    check(got["broken"] == [0, [6000, *yes], 1, True], f"a call that cannot be drawn: {got['broken']}", m)
    check(got["broken2"] == [[6000, *yes], 1, True], f"one that fails at the second: {got['broken2']}", m)
    check(got["lost"] == [0, [6000, *yes], 1, None], f"one whose clock is lost: {got['lost']}", m)
    check([got["shouting"], got["after"]] == [True, False] and got["skipped"][2:] == [*four[:2], [2000, "wall"]],
          f"skipped: {got['skipped']}", m)
    check(got["failed"][-1][1] is None and not {p for _, p in got["failed"]} & set(CAST), f"failed: {got['failed']}", m)
    check(got["fails"][2:] == [*four[:2], [1600, None]], f"fails during it: {got['fails']}", m)
    check(got["spoken"] == 4 and got["late"][2:] == [*four, [6000, "wall"], [8000, None]], f"moved on: {got['late']}", m)
    check([p for _, p in got["alone"]][-6:] == [*CAST, "wall", None], f"complete at once: {got['alone']}", m)
    check([p for _, p in got["elsewhere"]] == ["wall"], f"elsewhere: {got['elsewhere']}", m)
    check([p for _, p in got["still"]] == ["host", "all24", "wall"], f"reduced motion: {got['still']}", m)
    check(got["opened"] == [[0, None]] and [p for _, p in got["hand"]] == ["wall"], f"{got['opened']} {got['hand']}", m)
    check(got["played"] == [[*four, [6000, "wall"]], 8000] and got["twice"] is False, f"played: {got['played']}", m)
    source = PAGE.read_text(encoding="utf-8")
    check("if (s.kind === 'host' && call(V.cast, next)) return;" in source
          and "if (calling) return;  // the next step waits for it" in source, "what begins it", m)
    check('<div id="call" aria-hidden="true" hidden></div></div><p id="caption">' in source
          and "told: `Chosen: ${names}`" in source, "what a screen reader hears", m)
    check("if (shout) redraw($('caption'), '');" in source, "the caption names the four before they are called", m)
    check(not re.search(r"fetch|reply\(", "".join(page_fn(x) for x in ("call", "onward", "release", "skip", "question"))), "it reaches the run", m)
    return None


def quotes(view):
    """Every stance, question and challenge in a view, with its turn."""
    for t in view["turns"]:
        s = t["said"] or {}
        for q in (*s.get("stances", []), *s.get("challenges", []), s.get("question")):
            if q:
                yield t, q


def history(run_dir: Path) -> list[str]:
    """One recorded run: it builds at each step, and case 2's rule holds at its last event."""
    misses: list[str] = []
    try:
        events = [json.loads(line) for line in
                  (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if line]
        loaded = load_view(run_dir)
        extra = invented(loaded["view"], events)
        check(not extra, f"{run_dir.name}: not in the trace: {sorted(extra)[:3]}", misses)
        for t, q in quotes(loaded["view"]):
            kind = (q["notice"] or {}).get("kind")
            check(kind is not None if q["quoted_turn"] is None else kind != "anchor_not_found",
                  f"{run_dir.name}: {t['figure_id']} round {t['round']}: quoted_turn "
                  f"{q['quoted_turn']} with notice {kind}", misses)
        at = {e["seq"]: i for i, e in enumerate(events, 1)}
        for s in loaded["steps"]:
            json.dumps(build_view(events[:at[s["seq"]]], NAMES))
    except Exception as error:  # every failure is listed, none hidden
        misses.append(f"{run_dir.name}: {error!r}")
    return misses


async def case_79(m):
    now = datetime.now(timezone.utc)
    made = [new_run_id(now) for _ in range(500)]
    check(all(re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{8}", i) for i in made), f"a new id: {made[0]}", m)
    check(len(set(made)) == 500, "two new ids of one second are the same", m)
    ids = ["20260101T000001Z-aaaa", "20260101T000002Z-0badcafe", "20260101T000003Z-ffff",
           "20260101T000004Z-00000000"]
    async with serving() as (server, client, root):
        for i in ids:
            run = called(0)
            run.run_id = i
            for e in run.events:
                e["run_id"] = i
            write(root, run, body=ENVELOPE)
        report = reported(root, 5)  # a whole run, which the report can be drawn from
        for again in ("first", "from the index"):
            server._listed.clear()
            rows = (await client.get("/view/runs")).json()["runs"]
            got = [r["run_id"] for r in rows if r["run_id"] in ids]
            check(got == ids[::-1], f"the list, {again}: {got}", m)
        for i in ids:
            for url in (f"/view/runs/{i}", f"/view/runs/{i}?upto=3"):
                check((await client.get(url)).status_code == 200, f"{url} does not open", m)
            try:
                load_host_only(i, root)
                check(False, f"{i}: replayed, though it is no host-only run", m)
            except ReplayRefused as error:  # told by what the run is, never by its id
                check("is not a run id" not in str(error), str(error), m)
        for end in ("aaaa", "0badcafe"):
            name = f"20260101T000006Z-{end}"
            shutil.copytree(report, root / name)
            for file in ("events.jsonl", "summary.json"):
                path = root / name / file
                path.write_text(path.read_text(encoding="utf-8").replace(report.name, name), encoding="utf-8")
            page = await client.get(f"/view/runs/{name}/report")
            check(page.status_code == 200 and 'class="top"' in page.text, f"no report for {name}", m)
        for end in ("", "aaa", "aaaaa", "aaaaaa", "aaaaaaa", "aaaaaaaaa", "AAAA", "0BADCAFE", "0badcafg"):
            name = f"20260101T000007Z-{end}"
            got = (await client.get(f"/view/runs/{name}")).status_code
            check(got == 404 and not RUN_ID.fullmatch(name), f"{name}: {got}", m)


def case_14(no_history: bool):
    """[(label, where, misses)]: the live runs, then the A/B's replays by name."""
    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))["rows"]
    replays = [TRACES_DIR / r["run_id"] for r in rows if r.get("arm")]
    label, label_ab = "14 every finished live run builds", "14 the dossier A/B's 32 replays build"
    label_10b = "29 every live run's script builds, every place holds its words"
    if no_history:
        why = Skip("--no-history")
        return [(label, why, []), (label_ab, why, []), (label_10b, why, [])]
    live = [d for d in offline_traces.may_open(finished_runs(TRACES_DIR) if TRACES_DIR.is_dir() else [])
            if liveness(d) == "live"]
    out = [(f"{label}: {len(live)}", None, [x for d in live for x in history(d)]) if live
           else (label, Skip("no finished live run in traces/"), [])]
    done = [history_10b(d) for d in live]
    out.append((f"{label_10b}: {sum(n for _, n in done)} lines", None, [x for ms, _ in done for x in ms])
               if live else (label_10b, Skip("no finished live run in traces/"), []))
    gone = absent(*replays)
    if gone:
        return [*out, (label_ab, gone, [])]
    misses = [x for d in replays for x in history(d)]
    check(len(replays) == 32, f"the manifest names {len(replays)} replays", misses)
    failed = load_view(TRACES_DIR / INVALID_REPLAY)["view"]
    check(INVALID_REPLAY in [d.name for d in replays] and failed["editor"]["state"] == "invalid"
          and failed["run"]["status"] == "failed", f"{INVALID_REPLAY}: {failed['editor']}", misses)
    return [*out, (label_ab, None, misses)]


CASES = [
    ("1 the same events give byte-identical JSON", case_1),
    ("2 every string is from the prefix, the roster or the codes", case_2),
    ("3 round 1 in cast order, whatever the order of arrival", case_3),
    ("4 K8: the asker's view stays out", case_4),
    ("5 error text stays out", case_5),
    ("6 a citation's text, from an earlier round or null", case_6),
    ("7 the Oracle's five outcomes, in their own figure's turn", case_7),
    ("8 a notice lands on its own object", case_8),
    ("9 a second figure_bound is not an arrival", case_9),
    ("10 every way a run ends", case_10),
    ("11 every stop-check reason passes through", case_11),
    ("12 HTTP: 200, 404, 422, and live runs only", case_12),
    ("13 no other host; every figure has a picture", case_13),
    ("15 the list's index", case_15),
    ("16 deliberations only", case_16),
    ("17 a quote's source turn", case_17),
    ("18 every line of the script's tables", case_18),
    ("19 the same script each time; every variant reached", case_19),
    ("20 no title", case_20),
    ("21 the addressee never chooses the line", case_21),
    ("22 a contradictory declaration is not smoothed", case_22),
    ("23 a last word in the last round only", case_23),
    ("24 the script uses nothing after the prefix", case_24),
    ("25 a quote's place", case_25),
    ("26 unbridged terms where they stand", case_26),
    ("27 the report route", case_27),
    ("28 no model's code sees a line", case_28),
    ("30 a bad target has no line", case_30),
    ("31 a turn's stop waits for its own records", case_31),
    ("32 no line twice running, and no line changes later", case_32),
    ("33 progress, event by event", case_33),
    ("34 each search has its own results and sites", case_34),
    ("35 research not needed, or failed", case_35),
    ("36 a pass after the panel began replaces the earlier", case_36),
    ("37 a listed run's cast; an old index is rebuilt", case_37),
    ("38 the bios are the roster's, and display only", case_38),
    ("39 the drawings are served, and reach nowhere", case_39),
    ("40 who is waiting to try again", case_40),
    ("41 grounded, and says what its texts do not settle", case_41),
    ("43 the About routes, and nothing else there", case_43),
    ("44 the maps in the app's look; docs/ unchanged", case_44),
    ("46 a map is never served half dressed", case_46),
    ("47 every figure on the maps has a portrait and a bio", case_47),
    ("49 the libraries as recorded", case_49),
    ("50 four stops, and the last is not available", case_50),
    ("51 the chosen length is posted", case_51),
    ("52 the length and the shortfall in the pane, or nothing", case_52),
    ("53 busy, or no answer", case_53),
    ("54 the name", case_54),
    ("55 the phrases are the ones the owner read", case_55),
    ("56 every phrase stands in its passage", case_56),
    ("57 the first time the phrase, then ours", case_57),
    ("58 a prefix reads as the whole, at every event", case_58),
    ("59 the addressee never chooses the phrase", case_59),
    ("60 no name and no title in a phrase", case_60),
    ("61 a withheld line uses nothing up", case_61),
    ("62 no model's input can hold a phrase", case_62),
    ("63 the phrase and its source on the page", case_63),
    ("64 a run's own limit: the last words, and what the page says", case_64),
    ("65 a Detective whose report failed says so", case_65),
    ("66 names, not ids, and the marks still land", case_66),
    ("67 the front door", case_67),
    ("68 the question box, and Return", case_68),
    ("69 the Host's steps, the searches, the words at work", case_69),
    ("70 a tick on each stop that worked", case_70),
    ("71 an arrival and its greeting", case_71),
    ("72 the pane's heading row stays", case_72),
    ("73 one greeting each, printed or scripted", case_73),
    ("74 how far the choosing has got", case_74),
    ("75 casting from the score that stands, and its lines", case_75),
    ("76 the four steps, the count and the wall", case_76),
    ("77 the call: once, in order, and then the question", case_77),
    ("78 the two casts", case_78),
    ("79 a run's id, old and new", case_79),
    ("80 every link in the docs leads somewhere", case_80),
    ("81 the run page is gone, and nothing links to it", case_81),
    ("82 the stance: posted, refused, shown beside the length", case_82),
    ("83 the faces in time order, in even rows", case_83),
    (f"84 every page's script parses as a whole · {JS_PARSER or 'no engine'}", case_84),
    ("85 a debate turn: its position, then each move beneath it", case_85),
    ("86 a move: to whom, its line, the quote, then the reply, ruled in the addressee's colour", case_86),
    ("87 a challenge move in words: whose, which round, its claim", case_87),
    ("88 the addressee named once: not again when the move's line names them", case_88),
    ("89 the ask screen's title", case_89),
    ("90 each choice's caption, and its group's name", case_90),
    ("91 each choice's icon and colour; Full essay still not available", case_91),
    ("92 no switch, and no box round a stance", case_92),
    ("93 the question first: a tall box, then the choices and Ask in one row", case_93),
    ("94 the icon's size: one rule gives 22px, and none as specific overrides it", case_94),
    ("95 the README's pictures fit the About page, the linked map too", case_95),
    ("96 a chat's round 1: the line, the arrivals in seat order, the openings as finished, the end", case_96),
    ("97 live, mid-round: every arrival, and only the openings finished, in that order", case_97),
    ("98 no arrival inside a chat's opening", case_98),
    ("99 private rooms as before: the day line and the grid", case_99),
    ("100 the veneer: a chat's opening line from the fixed cast on, none in private rooms; the end line", case_100),
    ("101 solo and openings: their own day line over the grid, never a chat", case_101),
    ("102 the Oracle's thread: the words nobody had shown the figure, and nothing under any other", case_102),
    ("103 a run's \"solo\" is its solo_arm event's, and no run without one has it", case_103),
    ("104 two figures with one phrase: never twice running", case_104),
]


def offline(no_history: bool) -> int:
    rows = []
    for label, case in CASES:
        misses: list[str] = []
        result = None
        try:
            result = case(misses)
            if asyncio.iscoroutine(result):
                result = asyncio.run(result)
        except Exception as error:
            misses.append(f"raised {error!r}")
        rows.append((label, result if isinstance(result, Skip) else None, misses))
    rows += case_14(no_history)
    for label, where, misses in rows:
        print(f"{verdict(where, misses)}  {label}"
              + (f"  ·  {where.reason}" if isinstance(where, Skip) else ""))
        for miss in misses[:5]:
            print(f"      {miss}")
        if len(misses) > 5:
            print(f"      … and {len(misses) - 5} more")
    counts = tally(rows)
    problems = check_tally(rows, counts)  # 8a: a SKIP counted as anything else fails the run
    for problem in problems:
        print(f"FAIL  tally: {problem}")
    print("\n" + closing(len(rows), counts, problems, "0 model calls"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    sys.exit(offline(args.no_history))
