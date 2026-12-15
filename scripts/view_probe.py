"""The deliberation view's acceptance tests (Phase 10a), offline. No model calls.

    python -m scripts.view_probe --offline [--no-history]

Every case but 14 runs on synthetic events built in this file, so it runs on a fresh clone. Case 14 reads
this machine's finished live runs; finding them reads every trace (minutes), so --no-history
skips it, as absent runs do: a SKIP is never a pass.

     1  the same events give byte-identical JSON
     2  every string in the fold of the first N events, read from disk as the page's request reads
        it, is a string value inside those N events, a roster name or one of the module's codes
     3  round 1 finishing out of order still gives cast order, and the page's cells follow it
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
    14  historical: every finished live run builds at its last event and at each of its steps, and
        a quote has no quoted_turn exactly when the registry gave a notice of it
"""

import argparse
import asyncio
import contextlib
import json
from pathlib import Path
import re
import sys
import tempfile

import httpx2

from choir.view import CODES, STATUS, build_view, load_names, load_view, steps
from core.trace import TRACES_DIR
from scripts.run_report import finished_runs, liveness
from scripts.skip import Skip, absent, check_tally, closing, tally, verdict

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "frontend" / "view.html"
AVATARS = ROOT / "frontend" / "avatars.js"
MANIFEST = ROOT / "heldout" / "dossier_ab_manifest.json"
INVALID_REPLAY = "20261214T214233Z-4f5d"  # the replay whose Editor failed
NAMES = load_names()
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

    def round_end(self, n, order, reason="no_stop_signal", hard=False):
        self.emit("round_complete", "system", {
            "round": n, "seat_order": order, "hard_fail": hard, "stop": None if hard else {
                "decision": "continue", "reason": reason, "votes": {f: "other" for f in order}}},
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
    return strings(view) - strings(prefix) - set(NAMES.values()) - CODES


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
    runs = {"ring": ring_run(), **{k: v[0] for k, v in ends().items()}}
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
    # Read from the source, not run: the page builds the walled grid from the cast, one cell each.
    check('<div class="rooms">${V.cast.map(cell).join' in PAGE.read_text(encoding="utf-8"),
          "the page's grid is not drawn from view.cast", m)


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
    check(got[0] == {"round": 1, "figure_id": A}, f"an earlier turn's words: {got[0]}", m)
    check(got[1] is None, f"one capital letter's difference: {got[1]}", m)
    check(got[2] is None, f"words said only later: {got[2]}", m)
    check(said["challenges"][0]["quoted_turn"] == {"round": 1, "figure_id": C},
          "the registry's normalisation of spaces is not used", m)
    check(said["question"]["quoted_turn"] is None, "a question's quote nobody said", m)
    latest = turn(view, C, 3)["said"]["stances"][0]["quoted_turn"]
    check(latest == {"round": 2, "figure_id": A}, f"not the latest earlier turn: {latest}", m)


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


def case_14(no_history: bool):
    """[(label, where, misses)]: the live runs, then the A/B's replays by name."""
    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))["rows"]
    replays = [TRACES_DIR / r["run_id"] for r in rows if r.get("arm")]
    label, label_ab = "14 every finished live run builds", "14 the dossier A/B's 32 replays build"
    if no_history:
        why = Skip("--no-history")
        return [(label, why, []), (label_ab, why, [])]
    live = [d for d in (finished_runs(TRACES_DIR) if TRACES_DIR.is_dir() else [])
            if liveness(d) == "live"]
    out = [(f"{label}: {len(live)}", None, [x for d in live for x in history(d)]) if live
           else (label, Skip("no finished live run in traces/"), [])]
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
]


def offline(no_history: bool) -> int:
    rows = []
    for label, case in CASES:
        misses: list[str] = []
        try:
            result = case(misses)
            if asyncio.iscoroutine(result):
                asyncio.run(result)
        except Exception as error:
            misses.append(f"raised {error!r}")
        rows.append((label, None, misses))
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
