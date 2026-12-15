"""The deliberation view (Phase 10a): a prefix of events.jsonl folded into what the page draws.

    build_view(events, names) -> dict       the run as it stood after the last of these events
    steps(events) -> list[dict]             the stops for Back, Next and the slider
    load_view(run_dir, upto=None) -> dict   {"view": the fold of the prefix, "steps": over all of it}

Stepping back is the same fold over fewer events, so the page can never show something before it
happened. The page joins nothing: every join (a citation to its passage, a notice to its stance, an
Oracle answer to its request) is made here.

Every string in the view is a value from an event in the prefix, a roster name, or a code from
CODES. No prose is written here, and a field an earlier phase did not record is None.

Never in the view: the asker's answer to the view question (Decisions K8: only whether there was
one), any `error` text (N8: a provider's error can carry part of a key), raw file names, prompts,
hashes.
"""

from datetime import datetime
import json
from pathlib import Path
from typing import Any

from choir.detective import events_prefix
from choir.ring import anchor_valid, said_fields
from choir.ring_turn import load_stored_turn

ROSTER = Path(__file__).resolve().parent.parent / "host" / "roster.json"

STATUS = {"run_complete": "complete", "run_failed": "failed", "run_aborted": "aborted"}
FIGURE_STATES = ("not_arrived", "working", "done", "failed", "cancelled")
ORACLE_OUTCOMES = ("waiting", "bridged", "cannot_bridge", "refused", "failed")
EDITOR_STATES = ("waiting", "working", "answered", "invalid")
PAUSE_ANSWERS = ("answered", "skipped", "accepted")
DIMENSIONS = ("value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
              "challenge_value", "consequence_stakes")
# An event that is itself a stop, under its own type.
STOPS = ("figure_failed", "round_complete", "editor_synthesis", "editor_invalid",
         "detective_report", "detective_skipped", *STATUS)
STEP_KINDS = ("host", "arrives", "speaks", *STOPS)
CODES = frozenset(("running", *STATUS.values(), *FIGURE_STATES, *ORACLE_OUTCOMES, *EDITOR_STATES,
                   *PAUSE_ANSWERS, *DIMENSIONS, *STEP_KINDS))

OPENING_TOOLS = ("open_passage", "open_context")
SAID = ("contribution", "ring_turn")
# How a lane ends without a turn. The last two stop the run (8b); the event's type is the class.
LANE_FAILURES = ("figure_failed", "internal_error", "budget_exhausted")
# Notices about an answer or a challenge move: their ref is an id another object also carries.
ANSWER_NOTICES = ("answer_unmatched", "answer_missing")
MOVE_NOTICES = ("bad_move",)


def load_names() -> dict[str, str]:
    roster = json.loads(ROSTER.read_text(encoding="utf-8"))
    return {f["figure_id"]: f["name"] for f in roster["figures"]}


def load_view(run_dir: Path, upto: int | None = None) -> dict[str, Any]:
    """Raises ValueError when no complete line has seq `upto`."""
    events = events_prefix(run_dir)[0]
    prefix = events if upto is None else events_prefix(run_dir, upto)[0]
    return {"view": build_view(prefix, load_names()), "steps": steps(events)}


def build_view(events: list[dict[str, Any]], names: dict[str, str]) -> dict[str, Any]:
    turns = _turns(events, names)
    return {"run": _run(events), "host": _host(events, names), "pauses": _pauses(events),
            "facts": _facts(events), "cast": _cast(events, turns, names), "turns": turns,
            "rounds": _rounds(events), "checks": _checks(events), "editor": _editor(events),
            "detective": _detective(events)}


def steps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unbound = _unbound_round(_topology(events))
    out: list[dict[str, Any]] = []
    bound: dict[str, int | None] = {}  # figure → the round of its latest turn
    for e, fid in _with_figure(events):
        kind = None
        if e["type"] == "host_decision_record":
            kind = "host"
        elif e["type"] == "figure_bound":
            if fid not in bound:  # bound again every later round: not an arrival
                kind = "arrives"
            bound[fid] = unbound if e.get("round") is None else e["round"]
        elif e["type"] in SAID:
            kind = "speaks"
        elif e["type"] in STOPS:
            kind = e["type"]
        if kind is None:
            continue
        # A figure's event is in the round it was bound in: figure_failed carries none itself.
        out.append({"seq": e["seq"], "kind": kind, "figure_id": fid,
                    "round": bound.get(fid) if fid else e.get("round")})
    return out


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


def _topology(events) -> str | None:
    record = _last(events, "host_decision_record") or {}
    return (record.get("scoring") or {}).get("topology")


def _unbound_round(topology) -> int | None:
    """The round of a turn bound with none: round 1, or none at all under hub-and-spoke."""
    return None if topology == "hub_and_spoke" else 1


def _selected(events) -> list[str]:
    """The cast in seat order of round 1; without a Host, the figures in the order bound."""
    record = _last(events, "host_decision_record") or {}
    selected = ((record.get("cast") or {}).get("output") or {}).get("selected")
    if selected:
        return list(selected)
    return list(dict.fromkeys(fid for e, fid in _with_figure(events)
                              if e["type"] == "figure_bound"))


# ---------------------------------------------------------------- the run, the Host, the pauses


def _run(events) -> dict[str, Any]:
    status = next((STATUS[e["type"]] for e in reversed(events) if e["type"] in STATUS), "running")
    elapsed = None
    if events:
        first, last = (datetime.fromisoformat(e["ts"]) for e in (events[0], events[-1]))
        elapsed = round((last - first).total_seconds(), 3)
    return {
        "run_id": events[0]["run_id"] if events else None, "status": status,
        "upto_seq": events[-1]["seq"] if events else None,
        "replayed_from": (_last(events, "host_replayed") or {}).get("source_run_id"),
        "arm": (_last(events, "dossier_arm") or {}).get("arm"), "elapsed_s": elapsed,
        "cost_usd": round(sum(e["payload"].get("est_cost_usd") or 0 for e in events
                              if e["type"] == "round_trip"), 8)}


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
        "near_misses": [{"figure_id": n["figure_id"], "name": names.get(n["figure_id"],
                                                                        n["figure_id"]),
                         "reason": n.get("reason")} for n in out.get("near_misses") or []],
        "panel_tension": out.get("panel_tension")}


def _pauses(events) -> list[dict[str, Any]]:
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
        out.append({"kind": kind, "asked": asked.get("question") or asked.get("canonical_question"),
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
                    "state": "working", "failure_class": None, "said": None, "citations": [],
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
        if kind == "turn_view":
            turn["seat"] = p.get("seat")
        elif kind == "corpus_search":
            turn["private"]["searches"].append(p.get("query"))
        elif kind == "passage_opened":
            turn["private"]["opened"].add(p.get("passage_id"))
        elif kind == "tool_result" and p.get("name") in OPENING_TOOLS:
            for found in _opened_texts(p.get("result")):
                passages[turn["figure_id"], found["passage_id"]] = found
        elif kind in ("oracle_request", "oracle_request_refused"):
            entry = {"number": p["number"], "concept": p.get("concept"),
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
            turn["state"] = "done"
            bodies.append((turn, p.get("contribution") or p.get("turn") or {}, kind))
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
            return {"round": turn["round"], "figure_id": to}
    return None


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
    return {"state": state, "synthesis": synthesis}


def _detective(events) -> dict[str, Any] | None:
    report, skipped = _last(events, "detective_report"), _last(events, "detective_skipped")
    if report is None and skipped is None:
        return None
    report = report or {}
    return {"hard": report.get("hard"), "soft": report.get("soft"),
            "model_pass": report.get("model_pass"), "skipped": (skipped or {}).get("reason")}
