"""The deliberation view (Phase 10a): a prefix of events.jsonl folded into what the page draws.

    build_view(events, names) -> dict       the run as it stood after the last of these events
    steps(events) -> list[dict]             the stops for Back, Next and the slider
    load_view(run_dir, upto=None) -> dict   {"view": the fold of the prefix, "steps": over all of it,
                                             "script": choir.veneer's lines for that view,
                                             "models": which model ran each seat}

Stepping back is the same fold over fewer events, so the page can never show something before it
happened. The page joins nothing: every join (a citation to its passage, a notice to its stance, an
Oracle answer to its request) is made here.

Every string in the view is a value from an event in the prefix, a roster name, a code from
CODES, or (in `progress`) the hostname of an address the Researcher opened. No prose is written here (choir.veneer holds the scripted lines), and a field an earlier
phase did not record is None. `editor.length` ({detail, words}, P10-G) alone is absent rather than
None when the trace has no level, so the view of an older run is what it was, byte for byte. So are
a turn's `model` (the one its own calls ran on) and `detective.ledger` (version 3's counts), both P10-I,
and `detective.failed`, true where its report was never made (P10-J), and `run.stance`, the stance
the latest ring turn was composed under (P11-A_02: from round 2 of a token-ring). So is `run.topology`
(P12-A_01b): `solo` or `openings` where the run is one (its solo_arm or openings_replayed event), and
then its turns have no round, as hub-and-spoke's have none: neither is a debate, whatever the Host
chose; absent from every other run. So is `run.document` (V2.1), true where the question came with a document:
the page then says that research is off, and has recommendations to open; `run.recommendations` is how many there
are, once they are counted. So is an Oracle request's `unshown` (Phase 13): the words of its
concept nobody had shown the figure by then, absent where there are none or it can't be told. load_view
adds it, from the run's raw files; build_view alone never has it.

`last_round` is the most rounds this chat may have, from its own round_complete events: known from the
end of round 1, None before it and in private rooms.

`progress.cast` (P10-J) is how far the choosing of the four has got: {"state", "attempt", "written",
"of", "writing"}. The last four are None where the reply was not read as it was written, and for a
run from before it could be. A host_cast_progress event is not a step.

A place is where words sit in what a figure said: {"field", "index", "start", "end"}, the field one
of FIELDS, the index an item's place in a list or None, and code-point offsets into the text as
sent.

Never in the view: the asker's answer to the view question (Decisions K8: only whether there was
one), any `error` text (N8: a provider's error can carry part of a key), raw file names, prompts,
hashes.
"""

from datetime import datetime
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from choir.detective import events_prefix, report_failed
from choir.oracle_origin import unshown
from choir.ring import anchor_valid, normalise, said_fields
from choir.ring_turn import load_stored_turn
from choir.veneer import script
from core.config import LUNA, PRICES, SOL, TERRA
from host.records import seated

ROSTER = Path(__file__).resolve().parent.parent / "host" / "roster.json"
PROFILES = ROSTER.parent.parent / "horizons" / "profiles"  # P11-A_02: sort_years reads them

STATUS = {"run_complete": "complete", "run_failed": "failed", "run_aborted": "aborted"}
FIGURE_STATES = ("not_arrived", "working", "done", "failed", "cancelled")
ORACLE_OUTCOMES = ("waiting", "bridged", "cannot_bridge", "refused", "failed")
EDITOR_STATES = ("waiting", "working", "answered", "invalid")
PAUSE_ANSWERS = ("answered", "skipped", "accepted")
CAST_STATES = ("searching", "assessing", "done")
RETRY_KINDS = ("busy", "no_answer")  # what a seat waiting to try again met
ASKED = ("first", "alternates")  # which of the Host's two fours sits
DIMENSIONS = ("value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
              "challenge_value", "consequence_stakes")
# An event that is itself a stop, under its own type.
STOPS = ("figure_failed", "round_complete", "editor_synthesis", "editor_invalid",
         "detective_report", "detective_skipped", *STATUS)
# What code records about a turn right after it: a "speaks" stop waits for these.
TURN_RECORDS = ("citation_check", "horizon_reconciliation", "ring_notice")
# What an unfinished run is doing: the event that marks each, the latest one holding.
NOW_MARKS = {"host_bound": "triage", "host_score_bound": "scoring", "cast_corpus_search": "casting",
             "host_cast_bound": "casting", "host_decision_record": "gathering",
             "figure_bound": "deliberating", "editor_bound": "editing",
             "detective_bound": "detecting"}
NOW = ("waiting", "researching", *dict.fromkeys(NOW_MARKS.values()))
RESEARCH_STAGES = ("pre_panel", "intervention")
# How a research pass ends: its own verdict, or the Host's record that it never reached one.
RESEARCH_ENDS = {"fact_pack": "done", "research_invalid": "failed", "researcher_failed": "failed",
                 "intervention_failed": "failed"}
# The roles a model call is made in, as its events name them.
CALLERS = ("host", "host_intervention", "figure", "oracle", "researcher", "editor", "detective")
STEP_KINDS = ("host", "arrives", "speaks", *STOPS)
# What a figure says, as `said` and `citations` name it; a list's index goes beside it.
FIELDS = ("position", "reasoning", "extrapolation", "insufficiency.looked_for",
          "insufficiency.not_found", "citations", "answer", "question", "challenges")
CODES = frozenset(("running", *STATUS.values(), *FIGURE_STATES, *ORACLE_OUTCOMES, *EDITOR_STATES,
                   *PAUSE_ANSWERS, *DIMENSIONS, *STEP_KINDS, *FIELDS, *NOW, *RESEARCH_STAGES,
                   *CALLERS, *RETRY_KINDS, *CAST_STATES, *ASKED))

OPENING_TOOLS = ("open_passage", "open_context")
SAID = ("contribution", "ring_turn")
LAST_ROUND_UNRECORDED = 4  # the limit of every run before P10-J, whose round_complete does not state one
# How a lane ends without a turn. The last two stop the run (8b); the event's type is the class.
LANE_FAILURES = ("figure_failed", "internal_error", "budget_exhausted")
# Notices about an answer or a challenge move: their ref is an id another object also carries.
ANSWER_NOTICES = ("answer_unmatched", "answer_missing")
MOVE_NOTICES = ("bad_move",)
SEATS = ("host", "figure", "figure_ring", "oracle", "researcher", "editor", "detective")
LEVELS = {LUNA: "Luna", TERRA: "Terra", SOL: "Sol"}


def load_names() -> dict[str, str]:
    roster = json.loads(ROSTER.read_text(encoding="utf-8"))
    return {f["figure_id"]: f["name"] for f in roster["figures"]}


def sort_years() -> dict[str, int | None]:
    """P11-A_02 (S4): each roster figure's year for showing the faces in time order: its birth where
    its profile records one, else its horizon year; None without a profile. Display only: the
    roster's own order, which the Host's cast call follows, is never changed."""
    out: dict[str, int | None] = {}
    for fid in load_names():
        path = PROFILES / f"{fid}.json"
        if not path.is_file():
            out[fid] = None
            continue
        profile = json.loads(path.read_text(encoding="utf-8"))
        born = (profile.get("lived") or {}).get("born")
        out[fid] = born if born is not None else profile.get("horizon_year")
    return out


def load_view(run_dir: Path, upto: int | None = None) -> dict[str, Any]:
    """Raises ValueError when no complete line has seq `upto`."""
    events = events_prefix(run_dir)[0]
    prefix = events if upto is None else events_prefix(run_dir, upto)[0]
    view = build_view(prefix, load_names())
    _add_unshown(view, prefix, run_dir)
    return {"view": view, "steps": steps(events), "script": script(view),
            "models": load_models(run_dir, any(e["type"] == "turn_view" for e in events))}


def _add_unshown(view, events, run_dir: Path) -> None:
    """Phase 13: on each Oracle request, the words of its concept nobody had shown the figure. Here and not in
    the fold: what a figure was sent is in the run's raw files, not in its events."""
    asked = {(t["figure_id"], o["number"]): o for t in view["turns"] for o in t["private"]["oracle"]}
    for r in unshown(events, run_dir) if asked else []:
        if (r["figure"], r["number"]) in asked:
            asked[r["figure"], r["number"]]["unshown"] = r["missing"]


def load_models(run_dir: Path, rounds: bool = True) -> dict[str, Any] | None:
    """Each seat's model, as this run's own config recorded it. None before the run finishes.
    figure_ring (P10-I), the figures after round 1, only where the run had such a round.
    price_multiple: the model's output price over Luna's; None for Luna or an unpriced model."""
    try:
        config = json.loads((Path(run_dir) / "summary.json").read_text(encoding="utf-8"))["config"]
        roles = config.get("roles") or config  # flat in the first summaries
        out = {}
        for seat in SEATS:
            role = roles.get(seat)
            if role and (rounds or seat != "figure_ring"):
                model, price = role["model"], PRICES.get(role["model"])
                out[seat] = {"model": model, "level": LEVELS.get(model),
                             "effort": role.get("reasoning_effort"),
                             "price_multiple": None if model == LUNA or price is None else
                             round(price.output / PRICES[LUNA].output, 2)}
        return out or None
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None


def build_view(events: list[dict[str, Any]], names: dict[str, str]) -> dict[str, Any]:
    turns = _turns(events, names)
    run, pauses = _run(events), _pauses(events, names)
    return {"run": run, "now": _now(events, run["status"], pauses), "progress": _progress(events),
            "retrying": _retrying(events, run["status"]),
            "host": _host(events, names), "pauses": pauses,
            "facts": _facts(events), "cast": _cast(events, turns, names), "turns": turns,
            "rounds": _rounds(events), "last_round": _last_round(events),
            "checks": _checks(events), "editor": _editor(events),
            "detective": _detective(events)}


def steps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unbound = _unbound_round(_topology(events))
    out: list[dict[str, Any]] = []
    bound: dict[str, int | None] = {}  # figure → the round of its latest turn
    stamped = list(_with_figure(events))
    for i, (e, fid) in enumerate(stamped):
        kind, seq = None, e["seq"]
        if e["type"] == "host_decision_record":
            kind = "host"
        elif e["type"] == "figure_bound":
            if fid not in bound:  # bound again every later round: not an arrival
                kind = "arrives"
            bound[fid] = unbound if e.get("round") is None else e["round"]
        elif e["type"] in SAID:
            kind, seq = "speaks", _settled(stamped, i)
        elif e["type"] in STOPS:
            kind = e["type"]
        if kind is None:
            continue
        # A figure's event is in the round it was bound in: figure_failed carries none itself.
        out.append({"seq": seq, "kind": kind, "figure_id": fid,
                    "round": bound.get(fid) if fid else e.get("round")})
    return sorted(out, key=lambda stop: stop["seq"])


def _settled(stamped, i) -> int:
    """The seq of the last record code made about the turn at i, or the turn's own: its notices and
    its unbridged terms are then there when it speaks, and nothing shown has to be taken back."""
    said, fid = stamped[i]
    seq = said["seq"]
    for e, other in stamped[i + 1:]:
        if e["type"] in ("figure_bound", "round_complete"):
            break
        if e["type"] in TURN_RECORDS and other == fid and e.get("round") == said.get("round"):
            seq = e["seq"]
    return seq


# ---------------------------------------------------------------- reading the events


def _last(events, kind) -> dict[str, Any] | None:
    """The payload of the last event of this type, or None."""
    return next((e["payload"] for e in reversed(events) if e["type"] == kind), None)


def _with_figure(events):
    """(event, figure id). Phase 2 and 3 runs held one figure and stamped no figure on its events:
    there, the figure last bound without a stamp."""
    solo = None
    for e in events:
        if e["type"] == "figure_bound" and not e.get("figure"):
            solo = e["payload"].get("figure_id")
        yield e, e.get("figure") or (solo if e["role"] in ("figure", "oracle", solo) else None)


def _own_topology(events) -> str | None:
    """P12-A_01b: `solo` or `openings` where the run says it is one; else None."""
    kinds = {e["type"] for e in events}
    return "openings" if "openings_replayed" in kinds else "solo" if "solo_arm" in kinds else None


def _topology(events) -> str | None:
    record = _last(events, "host_decision_record") or {}
    return _own_topology(events) or (record.get("scoring") or {}).get("topology")


def _unbound_round(topology) -> int | None:
    """The round of a turn bound with none: round 1, or none at all under hub-and-spoke, and in a
    solo or openings run (P12-A_01b), which have no rounds."""
    return None if topology in ("hub_and_spoke", "solo", "openings") else 1


def stance_of(events) -> str | None:
    """P11-A_02: the stance a ring turn was composed under; None where none says one."""
    return (_last(events, "turn_view") or {}).get("stance")


def _selected(events) -> list[str]:
    """Who sits, in seat order of round 1 (host.records.seated); without a Host, the figures in the order bound."""
    if seats := seated(_last(events, "host_decision_record")):
        return seats
    return list(dict.fromkeys(fid for e, fid in _with_figure(events)
                              if e["type"] == "figure_bound"))


# ---------------------------------------------------------------- the run, the Host, the pauses


def _run(events) -> dict[str, Any]:
    status = next((STATUS[e["type"]] for e in reversed(events) if e["type"] in STATUS), "running")
    elapsed = None
    if events:
        first, last = (datetime.fromisoformat(e["ts"]) for e in (events[0], events[-1]))
        elapsed = round((last - first).total_seconds(), 3)
    out = {
        "run_id": events[0]["run_id"] if events else None, "status": status,
        "upto_seq": events[-1]["seq"] if events else None,
        "replayed_from": (_last(events, "host_replayed") or {}).get("source_run_id"),
        "arm": (_last(events, "dossier_arm") or {}).get("arm"), "elapsed_s": elapsed,
        "cost_usd": round(sum(e["payload"].get("est_cost_usd") or 0 for e in events
                              if e["type"] == "round_trip"), 8)}
    stance = stance_of(events)
    if stance:  # absent where none says one
        out["stance"] = stance
    own = _own_topology(events)
    if own:  # P12-A_01b: a solo or openings run; absent from every other
        out["topology"] = own
    if any(e["type"] == "document_read" for e in events):  # V2.1: its question came with one; absent from every other
        out["document"] = True
        points, notes = (next((e["payload"][k] for e in events if e["type"] == kind), None)
                         for kind, k in (("document_points", "points"), ("document_notes", "notes")))
        if points is not None:  # how many the page shows: the Editor's groups, or each point alone
            out["recommendations"] = len(points if notes is None else notes)
    return out


def _host(events, names) -> dict[str, Any] | None:
    record = _last(events, "host_decision_record")
    if record is None:
        return None
    triage, scoring = record.get("triage") or {}, record.get("scoring") or {}
    units = (record.get("classification") or {}).get("units") or []
    unit = units[scoring.get("governing_unit") or 0] if units else {}
    out = (record.get("cast") or {}).get("output") or {}
    fit = {c["figure_id"]: (c.get("question_fit") or {}).get("reason")
           for c in out.get("candidate_assessments") or []}
    return {
        "asked": record.get("original_question"),
        "triage": {k: triage.get(k) for k in ("outcome", "reason", "direct_answer",
                                              "clarifying_question", "explanation",
                                              "suggested_question")},
        "canonical_question": triage.get("canonical_question"),
        "answer_criterion": triage.get("answer_criterion"),
        "topology": scoring.get("topology"), "governing_total": scoring.get("governing_total"),
        "rule": scoring.get("rule"),
        "dimensions": [{"dimension": d, "score": unit[d].get("score"),
                        "rationale": unit[d].get("rationale")} for d in DIMENSIONS if unit.get(d)],
        "chosen": [{"figure_id": f, "name": names.get(f, f), "reason": fit.get(f)}
                   for f in out.get("selected") or []],
        # P10-J: the Host's second four, where it named one to offer, and which of the two was asked
        "alternates": [{"figure_id": f, "name": names.get(f, f), "reason": fit.get(f)}
                       for f in (record.get("cast") or {}).get("alternates") or []],
        "cast_asked": record.get("cast_asked"),
        "near_misses": [{"figure_id": n["figure_id"], "name": names.get(n["figure_id"],
                                                                        n["figure_id"]),
                         "reason": n.get("reason")} for n in out.get("near_misses") or []],
        "panel_tension": out.get("panel_tension")}


def _now(events, status, pauses) -> str | None:
    """What is happening, or None once the run has ended. A pause that was answered marks nothing:
    the run is then doing what it did before it asked, until the next mark."""
    if status != "running":
        return None
    if any(p["open"] for p in pauses):
        return "waiting"
    for e in reversed(events):
        if e["role"] == "researcher":
            return "researching"
        if e["type"] == "host_decision_record" and not e["payload"].get("cast"):
            continue  # the run ends at the Host: nobody is on their way
        if _stands(e):
            return "casting"  # the libraries are searched next, and say so only when it is over
        if e["type"] in NOW_MARKS:
            return NOW_MARKS[e["type"]]
    return "triage"  # the first thing every run does


def _stands(e) -> bool:
    """The score the route is taken from: not a first one, which the Researcher's work will follow."""
    return e["type"] == "host_scoring" and e["payload"].get("score_status") != "provisional"


def _retrying(events, status) -> list[dict[str, Any]] | None:
    """Every seat now waiting to send its request again, in the order the waits began, or None. A
    seat is (role, figure): four figures, or a figure and another's Oracle, can wait at once. The
    wait is over at the seat's next model event, or when its lane or the run ends. What the error
    said stays in the trace (N8): `kind` says only whether the server answered that it is busy, or did
    not answer at all (a timeout or a lost connection: recorded with no HTTP status)."""
    if status != "running":
        return None
    waits: dict[tuple, dict[str, Any]] = {}
    for e, fid in _with_figure(events):
        seat, kind, p = (e["role"], fid), e["type"], e["payload"]
        if kind in ("round_trip", "round_trip_retry", "round_trip_failed", "budget_exhausted"):
            waits.pop(seat, None)
        if kind == "round_trip_retry":
            waits[seat] = {"role": e["role"], "figure_id": fid, "attempt": p.get("attempt"),
                           "of": p.get("of"), "wait_s": p.get("wait_s"),
                           "kind": "no_answer" if p.get("status", 0) is None else "busy"}
        elif kind in (*LANE_FAILURES, "figure_cancelled"):
            waits = {s: w for s, w in waits.items() if s[1] != fid or fid is None}
    return list(waits.values()) or None


def _progress(events) -> dict[str, Any]:
    """How far the stage in `now` has got. The Host starting again (a clarify answer, a correction)
    resets it; a research pass made after the panel began stands until another replaces it."""
    start = max((i for i, e in enumerate(events) if e["type"] == "host_bound"), default=0)
    since = events[start:]
    triage = (_last(since, "host_triage") or {}).get("triage") or {}
    outcome = triage.get("outcome")
    return {"outcome": outcome,
            # As host.triage decides it: only a question that goes ahead is researched.
            "research_needed": None if outcome is None else outcome == "proceed" and any(
                g.get("kind") == "needs_research" for g in triage.get("factual_gaps") or []),
            "governing_total": (_last(since, "host_scoring") or {}).get("governing_total"),
            "research": _research(events, start), "cast": _choosing(since)}


def _choosing(since) -> dict[str, Any] | None:
    """The choosing of the four, from the score that stands to host_cast. A request sent again starts
    a new reply, so what the lost one had written counts for nothing."""
    begun = next((i for i, e in enumerate(since) if _stands(e)), None)
    if begun is None:
        return None
    out = {"state": "searching", "attempt": None, "written": None, "of": None, "writing": None}
    for e in since[begun:]:
        kind, p = e["type"], e["payload"]
        if kind == "cast_corpus_search":
            out["state"] = "assessing"
        elif kind == "host_cast_bound":
            out["state"] = "assessing"
            if p.get("streamed"):
                out.update(attempt=1, written=0, of=len(p.get("figure_id_enum") or []))
        elif kind == "host_cast_progress":
            out.update({k: p.get(k) for k in ("attempt", "written", "of", "writing")})
        elif (kind == "round_trip_retry" and e["role"] == "host" and out["state"] == "assessing"
                and out["attempt"] is not None):
            out.update(attempt=p["attempt"] + 1, written=0, writing=None)
        elif kind == "host_cast":
            out["state"] = "done"
    return out


def _research(events, start) -> dict[str, Any] | None:
    """The latest research pass: the searches sent, each with its own results and the sites opened
    from it. A refused search, and why anything failed, are left out: they can carry text that was
    never meant to be shown."""
    begun = [i for i, e in enumerate(events) if e["type"] == "research_input"
             and (i >= start or e["payload"].get("stage") == "intervention")]
    if not begun:
        return None
    out = {"stage": events[begun[-1]]["payload"].get("stage") or "pre_panel", "state": "working",
           "searches": [], "facts": None}
    by_id: dict[str, dict[str, Any]] = {}  # query_id → its search: results and pages name theirs
    for e in events[begun[-1]:]:
        kind, p = e["type"], e["payload"]
        if kind == "research_query":
            by_id[p.get("query_id")] = {"query": p.get("query"), "results": None, "opened": []}
            out["searches"].append(by_id[p.get("query_id")])
        elif kind == "research_results" and p.get("query_id") in by_id:
            by_id[p["query_id"]]["results"] = len(p.get("results") or [])
        elif kind == "research_fetch" and p.get("query_id") in by_id:
            by_id[p["query_id"]]["opened"].append({"host": _hostname(p.get("url")),
                                                   "status": p.get("status")})
        elif kind in RESEARCH_ENDS and out["state"] == "working":
            out["state"] = RESEARCH_ENDS[kind]
            if kind == "fact_pack":  # the ids choir_view lists: one per accepted claim
                out["facts"] = sum(len(g.get("accepted") or [])
                                   for g in (p.get("pack") or {}).get("gaps") or [])
    return out


def _hostname(url) -> str | None:
    try:
        return (urlsplit(url or "").hostname or "").removeprefix("www.") or None
    except ValueError:
        return None


def _pauses(events, names) -> list[dict[str, Any]]:
    """Each question put to the asker, with its reply. proposal: what the correction boundary shows
    them, since the Host's record is written only after it."""
    ended = any(e["type"] in STATUS for e in events)
    out = []
    for i, e in enumerate(events):
        if e["type"] != "awaiting_user":
            continue
        kind, asked = e["payload"].get("kind"), e["payload"].get("asked") or {}
        reply = next((x["payload"] for x in events[i + 1:] if x["type"] == "user_response"
                      and x["payload"].get("kind") == kind), None)
        answer, correction = None if reply is None else reply.get("answer"), None
        if kind == "view" and reply is not None:  # K8: its text never leaves the trace
            answer = "answered" if str(answer or "").strip() else "skipped"
        elif kind == "correction":
            given = answer or {}
            answer = "accepted" if given.get("accept") else None
            correction = given.get("correction")
        proposal = None if kind != "correction" else {
            "canonical_question": asked.get("canonical_question"),
            "answer_criterion": asked.get("answer_criterion"), "topology": asked.get("topology"),
            **{four: [{"figure_id": f, "name": names.get(f, f)} for f in asked.get(four) or []]
               for four in ("cast", "alternates")}}
        out.append({"kind": kind, "asked": asked.get("question") or asked.get("canonical_question"),
                    "proposal": proposal, "open": reply is None and not ended,
                    "asked_at": e["ts"], "timeout_s": e["payload"].get("timeout_s"),
                    "answer": answer, "correction": correction, "via": (reply or {}).get("via")})
    return out


def _facts(events) -> dict[str, Any] | None:
    pack = (_last(events, "choir_input") or {}).get("fact_pack") or {}
    changed = _last(events, "substrate_changed")
    if not pack and changed is None:
        return None
    added = (changed or {}).get("appended_facts") or {}
    return {"view_text": pack.get("view_text"), "fact_ids": pack.get("fact_ids") or [],
            "appended": None if changed is None else {
                "view_text": added.get("view_text"), "fact_ids": added.get("fact_ids") or [],
                "after_round": changed.get("after_round")}}


# ---------------------------------------------------------------- the figures' turns


def _turns(events, names) -> list[dict[str, Any]]:
    """One per figure_bound, in order begun. Everything a figure's events say up to its next
    figure_bound belongs to that turn."""
    unbound, order = _unbound_round(_topology(events)), _selected(events)
    turns: list[dict[str, Any]] = []
    current: dict[str, dict[str, Any]] = {}  # figure → its latest turn
    bodies: list[tuple[dict[str, Any], dict[str, Any], str]] = []  # (turn, what it said, its event)
    passages: dict[tuple, dict[str, Any]] = {}  # by figure: a later turn may cite an earlier opening
    oracle: dict[tuple, dict[str, Any]] = {}  # by figure and number: each figure counts from 1
    notices: list[dict[str, Any]] = []
    for e, fid in _with_figure(events):
        kind, p = e["type"], e["payload"]
        if kind == "figure_bound":
            rnd = e.get("round")
            turn = {"figure_id": fid, "name": names.get(fid, fid),
                    "round": unbound if rnd is None else rnd,
                    "seat": order.index(fid) + 1 if rnd is None and fid in order else None,
                    "state": "working", "failure_class": None, "seq": None, "said": None,
                    "unbridged": [], "citations": [],
                    "fact_citations": [], "private": {"searches": [], "opened": set(), "oracle": []}}
            turns.append(turn)
            current[fid] = turn
            continue
        if kind == "ring_notice":
            notices.append({**p, "figure": fid, "round": e.get("round")})
            continue
        turn = current.get(fid)
        if turn is None:
            continue
        if kind == "round_trip" and e["role"] == "figure" and p.get("model"):
            turn["model"] = p["model"]
        elif kind == "turn_view":
            turn["seat"] = p.get("seat")
        elif kind == "corpus_search":
            turn["private"]["searches"].append(p.get("query"))
        elif kind == "passage_opened":
            turn["private"]["opened"].add(p.get("passage_id"))
        elif kind == "tool_result" and p.get("name") in OPENING_TOOLS:
            for found in _opened_texts(p.get("result")):
                passages[turn["figure_id"], found["passage_id"]] = found
        elif kind in ("oracle_request", "oracle_request_refused"):
            entry = {"seq": e["seq"], "number": p["number"], "concept": p.get("concept"),
                     "where_encountered": p.get("where_encountered"),
                     "repeat_of": p.get("repeat_of"),
                     "outcome": "waiting" if kind == "oracle_request" else "refused",
                     "explanation": None, "anchors": [], "left_out": []}
            oracle[fid, p["number"]] = entry
            turn["private"]["oracle"].append(entry)
        elif kind == "oracle_bridge" and (fid, p["number"]) in oracle:
            answer = p.get("answer") or {}
            oracle[fid, p["number"]].update(
                outcome=answer.get("status"), explanation=answer.get("explanation"),
                anchors=answer.get("anchors") or [], left_out=answer.get("left_out") or [])
        elif kind == "oracle_failed" and (fid, p["number"]) in oracle:
            oracle[fid, p["number"]]["outcome"] = "failed"
        elif kind in SAID:
            turn["seat"] = p.get("seat", turn["seat"])
            turn["state"], turn["seq"] = "done", e["seq"]
            bodies.append((turn, p.get("contribution") or p.get("turn") or {}, kind))
        elif kind == "horizon_reconciliation":
            turn["unbridged"] = [hit.get("matched_surface") for hit in p.get("unbridged") or []]
        elif kind in LANE_FAILURES:
            turn["state"] = "failed"
            turn["failure_class"] = p.get("failure_class") or kind
        elif kind == "figure_cancelled":
            turn["state"] = "cancelled"
    for i, (turn, body, _) in enumerate(bodies):
        turn["said"] = _said(turn, body, notices, names, bodies[:i])
        for c in body.get("citations") or []:
            found = passages.get((turn["figure_id"], c["passage_id"])) or {}
            turn["citations"].append({"passage_id": c["passage_id"], "supports": c.get("supports"),
                                      "locator": found.get("locator"), "text": found.get("text")})
        turn["fact_citations"] = [c["fact_id"] for c in body.get("fact_citations") or []]
        turn["unbridged"] = [{"surface": surface, "places": _places_of_term(surface, body)}
                             for surface in dict.fromkeys(turn["unbridged"])]
    for turn in turns:
        turn["private"]["opened"] = len(turn["private"]["opened"])
    return turns


def _opened_texts(result) -> list[dict[str, Any]]:
    """The passages an opening tool returned: open_passage one, open_context several."""
    if not isinstance(result, dict):
        return []
    return [p for p in result.get("passages") or [result] if p.get("passage_id") and p.get("text")]


def _quoted_turn(quote, to, speaker, earlier) -> dict[str, Any] | None:
    """The latest earlier turn of the named figure that holds the quote, by the registry's own test
    (choir.ring.anchor_valid over said_fields), or None: never a looser match. A turn whose lane
    then failed was never in the registry, so it cannot be quoted."""
    if to == speaker:  # the registry refuses it as a bad target
        return None
    for turn, body, kind in reversed(earlier):
        if turn["figure_id"] != to or turn["state"] != "done":
            continue
        try:
            fields = said_fields(load_stored_turn(kind, body))
        except ValueError:  # a record from before stored turns could be read back
            continue
        if anchor_valid(quote or "", fields):
            return {"round": turn["round"], "figure_id": to,
                    "place": _place_of_quote(quote, body, fields)}
    return None


def _texts(body) -> list[tuple[str | None, int | None, str]]:
    """(field, index, text) of everything the figure said, in choir.ring.said_fields' order. What a
    fact citation supports is said but not sent to the page, so it has no field; nor has a point about a
    document (V2.1)."""
    lacking, answer, question = (body.get(k) or {} for k in ("insufficiency", "answer", "question"))
    found = [("position", None, body.get("position")), ("reasoning", None, body.get("reasoning")),
             *(("extrapolation", i, t) for i, t in enumerate(body.get("extrapolation") or [])),
             *((None, i, p.get("point")) for i, p in enumerate(body.get("points") or [])),  # V2.1: as said_fields has it
             ("insufficiency.looked_for", None, lacking.get("looked_for")),
             ("insufficiency.not_found", None, lacking.get("not_found")),
             *(("citations", i, c.get("supports")) for i, c in enumerate(body.get("citations") or [])),
             *((None, i, c.get("supports"))
               for i, c in enumerate(body.get("fact_citations") or [])),
             ("answer", None, answer.get("text")), ("question", None, question.get("text")),
             *(("challenges", i, c.get("claim")) for i, c in enumerate(body.get("challenges") or []))]
    return [(field, i, text) for field, i, text in found if text and text.strip()]


def _place_of_quote(quote, body, fields) -> dict[str, Any] | None:
    """Where the quote sits in the first field that holds it, or None when it cannot be mapped."""
    texts = _texts(body)
    if [text for *_, text in texts] != fields:  # not the fields the registry read
        return None
    wanted = normalise(quote)
    for field, i, text in texts:
        if wanted not in normalise(text):
            continue
        span = _span(wanted, text)
        return None if field is None or span is None else {"field": field, "index": i,
                                                           "start": span[0], "end": span[1]}
    return None


def _span(wanted: str, text: str) -> tuple[int, int] | None:
    """The code points of `text` that normalise to `wanted`. choir.ring.normalise puts one space
    for a run of whitespace and one character for every other, so each character of the result
    has one origin; anything else it may come to do cannot be mapped, and gives None."""
    runs = [m.span() for m in re.finditer(r"\s+|\S", text)]
    if runs and text[runs[0][0]].isspace():
        runs = runs[1:]
    if runs and text[runs[-1][0]].isspace():
        runs = runs[:-1]
    plain = normalise(text)
    at = plain.find(wanted)
    if not wanted or at < 0 or len(plain) != len(runs):
        return None
    start, end = runs[at][0], runs[at + len(wanted) - 1][1]
    return (start, end) if normalise(text[start:end]) == wanted else None


_WORD = r"[^\W\d_]"  # a letter, as retrieval.bm25 reads one


def _places_of_term(surface, body) -> list[dict[str, Any]]:
    """Every place the term stands in what the figure said: its words in order, whatever their case
    and whatever that is not a letter lies between. None found is an empty list, never a guess."""
    words = [re.escape(w).replace("'", "['’‘]") for w in (surface or "").split()]
    if not words:
        return []
    # A whole word: neither a letter nor an apostrophe and a letter ("one" is not in "one's").
    pattern = re.compile(rf"(?<!{_WORD})(?<!{_WORD}['’‘])" + r"[\W\d_]+".join(words)
                         + rf"(?!['’‘]?{_WORD})", re.IGNORECASE)
    return [{"field": field, "index": i, "start": m.start(), "end": m.end()}
            for field, i, text in _texts(body) if field is not None
            for m in pattern.finditer(text)]


def _said(turn, body, notices, names, earlier) -> dict[str, Any]:
    """What the figure said, field by field, each declared object with the registry's notice about
    it or None. A notice comes after its turn, so a prefix can hold the one and not the other.

    Refs (choir.ring): `stances[3]` and `withdrawals[1]` count from 1; `c2.1.1`, `q2.1` and
    `declarations` are names. A question or challenge may draw its notice rounds later, when its
    target fails, so those are matched by id alone; every other ref within its own round."""
    fid, rnd, seat = turn["figure_id"], turn["round"], turn["seat"]
    mine = [n for n in notices if n["figure"] == fid]
    here = [n for n in mine if n["round"] == rnd]

    def shown(n):
        return {"kind": n.get("kind"), "reason": n.get("reason")}

    def notice(ref, among, kinds=None):
        for n in among:
            if n.get("ref") == ref and (
                    n["kind"] in kinds if kinds else
                    n["kind"] not in (*ANSWER_NOTICES, *MOVE_NOTICES)):
                return shown(n)
        return None

    def named(obj):
        to = obj.get("to")
        return {**obj, "to_name": names.get(to, to),
                "quoted_turn": _quoted_turn(obj.get("quote"), to, fid, earlier)}

    answer, question = body.get("answer"), body.get("question")
    said = {
        "status": body.get("status"), "position": body.get("position"),
        "reasoning": body.get("reasoning"), "extrapolation": body.get("extrapolation") or [],
        "insufficiency": body.get("insufficiency"),
        "declarations": body.get("declarations") or [],
        "declaration_notices": [shown(n) for n in here if n.get("ref") == "declarations"],
        "change_reasons": body.get("change_reasons") or [],
        "answer": answer and {**answer, "notice": notice(answer.get("question_id"), here,
                                                         ("answer_unmatched",))},
        "question": question and {**named(question),
                                  "notice": notice(f"q{rnd}.{seat}", mine)},
        "challenges": [{**named(c), "notice": notice(f"c{rnd}.{seat}.{i}", mine)}
                       for i, c in enumerate(body.get("challenges") or [], 1)],
        "challenge_moves": [{**m, "notice": notice(m.get("challenge_id"), here, MOVE_NOTICES)}
                            for m in body.get("challenge_moves") or []],
        "withdrawals": [{**w, "notice": notice(f"withdrawals[{i}]", here)}
                        for i, w in enumerate(body.get("withdrawals") or [], 1)],
        "stances": [{**named(s), "notice": notice(f"stances[{i}]", here)}
                    for i, s in enumerate(body.get("stances") or [], 1)],
    }
    # A notice of something the turn left out (a question owed and not answered) has no object.
    said["missing"] = [{"kind": n["kind"], "ref": n.get("ref"), "reason": n.get("reason")}
                       for n in here if n["kind"] == "answer_missing"]
    return said


def _cast(events, turns, names) -> list[dict[str, Any]]:
    """In seat order of round 1, never in order of arrival: it fixes each figure's place."""
    latest = {t["figure_id"]: t["state"] for t in turns}
    return [{"figure_id": f, "name": names.get(f, f), "state": latest.get(f, "not_arrived")}
            for f in _selected(events)]


# ---------------------------------------------------------------- after the turns


def _rounds(events) -> list[dict[str, Any]]:
    out = []
    for e in events:
        if e["type"] != "round_complete":
            continue
        p = e["payload"]
        stop = p.get("stop")
        out.append({"round": p.get("round"), "seat_order": p.get("seat_order") or [],
                    "hard_fail": p.get("hard_fail"),
                    "stop": stop and {"decision": stop.get("decision"), "reason": stop.get("reason"),
                                      "votes": [{"figure_id": f, "vote": v} for f, v in
                                                (stop.get("votes") or {}).items()]}})
    return out


def _last_round(events) -> int | None:
    ended = _last(events, "round_complete")
    return None if ended is None else ended.get("last_round", LAST_ROUND_UNRECORDED)


def _checks(events) -> list[dict[str, Any]]:
    return [{"round": e["payload"].get("round"), "status": e["payload"].get("status"),
             "intervene": (e["payload"].get("output") or {}).get("intervene"),
             "reason": (e["payload"].get("output") or {}).get("reason")}
            for e in events if e["type"] == "intervention_check"]


def _editor(events) -> dict[str, Any]:
    synthesis = _last(events, "editor_synthesis")
    kinds = {e["type"] for e in events}
    state = ("answered" if synthesis is not None else "invalid" if "editor_invalid" in kinds
             else "working" if "editor_bound" in kinds else "waiting")
    out = {"state": state, "synthesis": synthesis}
    written = _last(events, "editor_output") or {}
    if written.get("detail"):
        out["length"] = {"detail": written["detail"], "words": written.get("answer_words")}
    return out


def _detective(events) -> dict[str, Any] | None:
    report, skipped = _last(events, "detective_report"), _last(events, "detective_skipped")
    if report is None and skipped is None:
        # A failed report: whatever its model pass did, nothing it found is stated.
        return {"hard": None, "soft": None, "model_pass": None, "skipped": None,
                "failed": True} if report_failed(events) else None
    report = report or {}
    out = {"hard": report.get("hard"), "soft": report.get("soft"),
           "model_pass": report.get("model_pass"), "skipped": (skipped or {}).get("reason")}
    c = (_last(events, "detective_output") or {}).get("classes")
    if c:
        beside = {"synthesis": c["synthesis"], "debate": c["debate"]}
        out["ledger"] = {"grounded": c["traced"] + c["declared"],
                         "counted": sum(c.values()) - sum(beside.values()), **beside}
    return out
