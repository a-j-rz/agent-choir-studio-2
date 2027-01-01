"""The deliberation record (6f.5c; Decisions L14, K8): what the run said, read from its folder.

    build_record(run_dir, events) -> dict

The record is plain data. Every string in it is a field value from the trace: from events.jsonl,
ring.json, editor_input.json or editor_output.json. Labels are the renderer's, fixed in code.
Nothing is paraphrased, summarised or joined, and a field that is missing stays missing (None).

    host      the question as asked; each pause (a clarification, the correction, and the view,
              as "answered" or "skipped" only: K8 keeps its text in events.jsonl); triage; the
              canonical question; each dimension's points and rationale; the total and the rule;
              every candidate's assessment, the selection and would_reject; the alternates and which
              of the two fours was asked (P10-J)
    choir     per round (hub-and-spoke: one group, no rounds), one turn per seat: what the
              figure said, field by field; each declared object with its registry outcome (the
              notice that names it, or "registered"); its citations, each with the passage text
              from editor_input.json; (7b.2) the supplied facts it cited, by id; passages opened
              but not cited, by locator; its Oracle exchanges, private to it; then the round's
              stop check
    editor    the Editor's audit as it was written, every field
    research  (7b.1) the Researcher's work from events.jsonl: gaps and statuses, accepted claims
              (tier, date, URL), rejected claims with reasons, queries, fetches, cost; the
              provisional and final scores and score_change from the decision record; the view;
              the ChoirInput's schema_version (7b.2: "2" is a 7b.1 run, whose Editor and
              Detective did not receive the pack). Pre-panel events only: from 7c the
              intervention's Researcher events carry `stage` and are read under `intervention`
    intervention (7c) every Host check after a ring round (round, status, decision, reason, gap);
              and, if the substrate changed, after which round, the gap, the Host's reason, the
              appended view and fact ids, the id mapping and the intervention's Researcher cost;
              if it failed, the reasons. None when no check ran
    document  (V2.1) only for a run with one: what each figure said about which place (document_record)
    oracle_unshown  (Phase 13) each request to the Oracle that used words nobody had shown the figure
              (choir.oracle_origin.unshown); the exchange in its turn then holds `unshown`, those words

Never read: corpora/, the view's answer text. Of raw/, only what `oracle_unshown` needs: the requests in
which a figure asked the Oracle.
"""

import json
from pathlib import Path
from typing import Any

from choir.detective import segment_turns, topology_of, load_ring, cast_of
from choir.oracle_origin import unshown
from choir.points import described_at, in_order, stands, where

RING_OBJECTS = ("stances", "withdrawals", "challenges", "challenge_moves")


def _first(events, kind):
    return next((e for e in events if e["type"] == kind), None)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def host_record(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    rec = (_first(events, "host_decision_record") or {}).get("payload")
    if rec is None:
        return None
    pauses = []
    for i, e in enumerate(events):
        if e["type"] != "awaiting_user":
            continue
        kind = e["payload"].get("kind")
        reply = next((x["payload"] for x in events[i + 1:] if x["type"] == "user_response"
                      and x["payload"].get("kind") == kind), None)
        if kind == "view":  # K8: the text stays in events.jsonl
            answer = None if reply is None else ("answered" if str(reply.get("answer", "")).strip()
                                                 else "skipped")
            pauses.append({"kind": "view", "asked": e["payload"]["asked"].get("question"),
                           "answer": answer, "via": (reply or {}).get("via")})
        elif kind == "correction":
            answer = (reply or {}).get("answer") or {}
            pauses.append({"kind": "correction",
                           "asked": e["payload"]["asked"].get("canonical_question"),
                           "answer": "accepted" if answer.get("accept") else None,
                           "correction": answer.get("correction"),
                           "via": (reply or {}).get("via")})
        else:
            pauses.append({"kind": kind, "asked": e["payload"]["asked"].get("question"),
                           "answer": (reply or {}).get("answer"),
                           "via": (reply or {}).get("via")})
    triage = rec.get("triage") or {}
    scoring = rec.get("scoring") or {}
    units = (rec.get("classification") or {}).get("units") or []
    unit = units[scoring.get("governing_unit", 0)] if units else {}
    dims = [{"dimension": k, "points": v.get("score"), "rationale": v.get("rationale")}
            for k, v in unit.items() if isinstance(v, dict) and "score" in v]
    cast = rec.get("cast") or {}
    out = cast.get("output") or {}
    return {
        "asked": rec.get("original_question"), "pauses": pauses,
        "triage": {"outcome": triage.get("outcome"), "reason": triage.get("reason")},
        "canonical_question": triage.get("canonical_question"),
        "answer_criterion": triage.get("answer_criterion"),
        "dimensions": dims, "governing_total": scoring.get("governing_total"),
        "topology": scoring.get("topology"), "rule": scoring.get("rule"),
        "candidates": out.get("candidate_assessments"), "selected": out.get("selected"),
        "panel": {k: out.get(k) for k in ("panel_diversity", "panel_redundancy", "panel_tension")
                  if k in out},
        "would_reject": cast.get("would_reject"),
        # P10-J: the second four, why one could not be offered, and which four sat
        "alternates": cast.get("alternates") or [], "alternates_fault": cast.get("alternates_fault"),
        "cast_asked": rec.get("cast_asked"),
    }


def _passages(run_dir: Path) -> dict[tuple[str, str], dict[str, Any]]:
    data = _json(run_dir / "editor_input.json") or {}
    return {(f["figure_id"], p["passage_id"]): {"locator": p.get("locator"), "text": p.get("text")}
            for f in data.get("figures", []) for p in [*f.get("cited_passages", []), *f.get("point_passages", [])]}


def _outcome(notices: list[dict[str, Any]], ref: str) -> str | dict[str, Any]:
    found = [n for n in notices if n.get("ref") == ref]
    return found[0] if found else "registered"


def turn_models(events: list[dict[str, Any]]) -> dict[tuple[str, int], str]:
    """(figure, round) → the model that turn's own calls ran on, as its round trips record it (its
    Oracle's left out). Empty for a run from before they did (P10-I). Hub-and-spoke: round 1."""
    out: dict[tuple[str, int], str] = {}
    bound: dict[str, int] = {}
    for e in events:
        fid = e.get("figure")
        if e["type"] == "figure_bound" and fid:
            bound[fid] = e.get("round") or 1
        elif e["type"] == "round_trip" and e["role"] == "figure" and e["payload"].get("model"):
            out.setdefault((fid, bound.get(fid, 1)), e["payload"]["model"])
    return out


def _described(quote: str | None, found_in: str | None) -> dict[str, str]:
    """{"from": …} for a quote that a picture's description holds, and not the author's own text; else nothing."""
    from document.read import is_picture
    return {"from": described_at(found_in)} if quote and found_in and is_picture(found_in) else {}


def turn_record(turn: dict[str, Any], names, passages, notices, models, checked=None, labels=None) -> dict[str, Any]:
    fid, events = turn["figure"], turn["events"]
    said = next((e["payload"] for e in events if e["type"] in ("contribution", "ring_turn")), None)
    failed = next((e["payload"] for e in events if e["type"] in ("figure_failed",
                                                                  "figure_cancelled")), None)
    body = None if said is None else (said.get("contribution") or said.get("turn"))
    out: dict[str, Any] = {"figure_id": fid, "name": names.get(fid, fid), "round": turn["round"],
                           "seat": turn["seat"], "contributed": body is not None,
                           "failure": failed}
    if models.get((fid, turn["round"] or 1)):  # P10-I: absent when the trace does not say
        out["model"] = models[fid, turn["round"] or 1]
    if body is None:
        return out
    rnd, seat = turn["round"] or 1, turn["seat"]
    answer = body.get("answer")
    out.update({
        "status": body.get("status"),
        "answer": None if answer is None else {
            "question_id": answer.get("question_id"), "text": answer.get("text"),
            "outcome": _outcome(notices, answer.get("question_id"))},
        "position": body.get("position"), "reasoning": body.get("reasoning"),
        "extrapolation": body.get("extrapolation"), "insufficiency": body.get("insufficiency"),
        "declarations": body.get("declarations"),
        "declaration_notices": [n for n in notices if n.get("ref") == "declarations"],
        "change_reasons": body.get("change_reasons"),
    })
    if "points" in body:  # V2.1: with a document
        checks = (checked or {}).get((fid, rnd)) or [{}] * len(body["points"])
        out["points"] = [{**p, **_described(p["quote"], c.get("found_in")),
                          **({"elsewhere": True} if c.get("quote") == "elsewhere" else {}),
                          **({"called": labels[part]} if (part := p["place"].split(".")[0]) in (labels or {}) else {})} for p, c in zip(body["points"], checks)]
    for key in RING_OBJECTS:
        if key not in body:
            continue
        items = []
        for i, obj in enumerate(body[key], 1):
            ref = (f"c{rnd}.{seat}.{i}" if key == "challenges"
                   else obj.get("challenge_id") if key == "challenge_moves" else f"{key}[{i}]")
            items.append({**obj, "outcome": _outcome(notices, ref)})
        out[key] = items
    if "question" in body:
        q = body["question"]
        out["question"] = None if q is None else {**q, "outcome": _outcome(notices, f"q{rnd}.{seat}")}
    cited = list(dict.fromkeys(c["passage_id"] for c in body.get("citations", [])))
    out["citations"] = [{"passage_id": c["passage_id"], "supports": c.get("supports"),
                         **passages.get((fid, c["passage_id"]), {"locator": None, "text": None})}
                        for c in body.get("citations", [])]
    # 7b.2: the facts it cited, by id; a turn recorded before fact citations has none to show.
    out["fact_citations"] = (None if "fact_citations" not in body
                             else [c["fact_id"] for c in body["fact_citations"]])
    opened = []
    for e in events:
        if e["type"] == "passage_opened" and e["payload"]["passage_id"] not in cited:
            pid = e["payload"]["passage_id"]
            if pid not in [o["passage_id"] for o in opened]:
                opened.append({"passage_id": pid, "locator": e["payload"].get("locator")})
    out["opened_not_cited"] = opened
    oracle = {}
    for e in events:
        p = e["payload"]
        if e["type"] == "oracle_request":
            oracle[p["number"]] = {"number": p["number"], "concept": p.get("concept"),
                                   "where_encountered": p.get("where_encountered"),
                                   "repeat_of": p.get("repeat_of")}
        elif e["type"] == "oracle_bridge":
            answer = p.get("answer") or {}
            oracle.setdefault(p["number"], {"number": p["number"]}).update(
                status=answer.get("status"), explanation=answer.get("explanation"),
                anchors=answer.get("anchors"), left_out=answer.get("left_out"))
        elif e["type"] == "oracle_request_refused":
            oracle[p["number"]] = {"number": p["number"], "concept": p.get("concept"),
                                   "refused": p.get("reason")}
        elif e["type"] == "oracle_failed":
            oracle.setdefault(p["number"], {"number": p["number"]}).update(failed=p.get("error"))
    out["oracle"] = [oracle[k] for k in sorted(oracle)]
    # 8b (D3): concepts this turn's Oracle could not resolve, recorded by code, in order.
    out["oracle_unresolved"] = [e["payload"].get("concept") for e in events
                                if e["type"] == "oracle_failed"]
    out["other_notices"] = [n for n in notices if n.get("ref") is None]
    return out


def choir_record(run_dir: Path, events: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not _first(events, "choir_input"):
        return None
    ring = load_ring(run_dir)
    topology = topology_of(events, ring)
    cast = cast_of(events, ring)
    names = (ring or {}).get("names") or {}
    if not names:
        data = _json(run_dir / "editor_input.json") or {}
        names = {f["figure_id"]: f.get("name") for f in data.get("figures", [])}
    passages = _passages(run_dir)
    notices: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for e in events:
        if e["type"] == "ring_notice":
            notices.setdefault((e["figure"], e.get("round") or 1), []).append(e["payload"])
    stops = {e["payload"]["round"]: e["payload"].get("stop") for e in events
             if e["type"] == "round_complete"}
    turns, models = segment_turns(events, topology), turn_models(events)
    checked = {(e["figure"], e.get("round") or 1): e["payload"]["points"] for e in events if e["type"] == "points_check"}
    read = _first(events, "document_read")
    labels = {}
    if read is not None:  # V2.1: a slide with no title, by its largest words
        from document.read import Document, labelled
        labels = labelled(Document.model_validate(read["payload"]))
    if topology == "token_ring":
        rounds = []
        for rnd in sorted({t["round"] for t in turns}):
            here = sorted((t for t in turns if t["round"] == rnd), key=lambda t: t["seat"] or 0)
            rounds.append({"round": rnd,
                           "turns": [turn_record(t, names, passages, notices.get((t["figure"], rnd),
                                                                                 []), models, checked, labels)
                                     for t in here],
                           "stop": stops.get(rnd)})
        return {"topology": topology, "rounds": rounds}
    order = {fid: i for i, fid in enumerate(cast)}
    here = sorted(turns, key=lambda t: order.get(t["figure"], len(order)))
    return {"topology": topology,
            "contributions": [turn_record(t, names, passages, [], models, checked, labels) for t in here]}


def turns_of(choir: dict[str, Any] | None) -> list[dict[str, Any]]:
    if choir is None:
        return []
    return [t for r in choir["rounds"] for t in r["turns"]] if "rounds" in choir else choir["contributions"]


def editor_record(run_dir: Path, events: list[dict[str, Any]]) -> dict[str, Any] | None:
    out = _first(events, "editor_output")
    data = _json(run_dir / "editor_output.json")
    if out is None or data is None or data.get("parsed") is None:
        return None
    return {"valid": out["payload"].get("valid"), "audit": data["parsed"].get("audit")}


def research_record(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The Researcher's part of a run (7b.1), or None when it did not run."""
    rec = (_first(events, "host_decision_record") or {}).get("payload") or {}
    failed = _first(events, "researcher_failed")
    # "not_built" is what pre-7b.1 runs recorded when a gap needed research: nothing ran.
    if rec.get("researcher_status") not in ("ran", "failed") and failed is None:
        return None
    from core.config import EXA_PRICE_PER_REQUEST_USD
    mine = [e for e in events if e["role"] == "researcher" and "stage" not in e["payload"]]
    results = {e["payload"]["query_id"]: e["payload"] for e in mine
               if e["type"] == "research_results"}
    queries = [{"query_id": e["payload"]["query_id"], "gap_id": e["payload"]["gap_id"],
                "query": e["payload"]["query"],
                "results": len(results.get(e["payload"]["query_id"], {}).get("results", []))}
               for e in mine if e["type"] == "research_query"]
    refusals = [{"tool": e["payload"]["tool"], "reason": e["payload"]["reason"],
                 "arguments": e["payload"]["arguments"]}
                for e in mine if e["type"] == "research_refused"]
    fetches = [{k: e["payload"].get(k) for k in ("charged_to", "url", "status", "error_class",
                                                  "challenge_marker", "byte_count")}
               for e in mine if e["type"] == "research_fetch"]
    pack = (_first(mine, "fact_pack") or {}).get("payload", {}).get("pack")
    view = (_first(mine, "fact_pack_choir_view") or {}).get("payload")
    trips = [e["payload"] for e in mine if e["type"] == "round_trip"]
    gaps = None
    if pack is not None:
        gaps = [{"gap_id": g["gap_id"], "text": g["text"], "status": g["status"],
                 "accepted": [{"id": c["id"], "tier": c["source_type"],
                               "date": c.get("date_iso") or c.get("date"), "url": c["url"],
                               "claim": c["claim"], "matched_on": c.get("matched_on"),
                               "contestation": c.get("contestation"),
                               "references_dropped": c.get("references_dropped")}
                              for c in g["accepted"]],
                 "rejected": [{"id": r["claim"]["id"], "reasons": r["reasons"],
                               "claim": r["claim"]["claim"]} for r in g["rejected"]]}
                for g in pack["gaps"]]
    return {
        "status": rec.get("researcher_status") or "failed",
        "failure": None if failed is None else failed["payload"],
        "invalid": [e["payload"] for e in mine if e["type"] == "research_invalid"],
        "gaps": gaps, "queries": queries, "refusals": refusals, "fetches": fetches,
        "view": view,
        "choir_input_schema_version": ((_first(events, "choir_input") or {}).get("payload")
                                       or {}).get("schema_version"),
        "cost": {"round_trips": len(trips),
                 "openai_usd": round(sum(t["est_cost_usd"] for t in trips), 8),
                 "searches": len(queries),
                 "exa_usd_est": round(len(queries) * EXA_PRICE_PER_REQUEST_USD, 6)},
        "scoring_provisional": rec.get("scoring_provisional"), "scoring": rec.get("scoring"),
        "score_change": rec.get("score_change"),
    }


def intervention_record(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The Host's checks and the one intervention (7c), or None when no check ran."""
    checks = [e["payload"] for e in events if e["type"] == "intervention_check"]
    if not checks:
        return None
    rows = [{"round": c["round"], "status": c["status"],
             "intervene": (c.get("output") or {}).get("intervene"),
             "reason": (c.get("output") or {}).get("reason"),
             "gap": (c.get("output") or {}).get("gap"),
             "error": c.get("error") or c.get("rule")} for c in checks]
    started = _first(events, "intervention_started")
    changed = _first(events, "substrate_changed")
    failed = _first(events, "intervention_failed")
    approving = next((c for c in rows if c["status"] == "ok" and c["intervene"]), None)
    staged = [e for e in events if e["role"] == "researcher"
              and e["payload"].get("stage") == "intervention"]
    trips = [e["payload"] for e in staged if e["type"] == "round_trip"]
    searches = sum(e["type"] == "research_query" for e in staged)
    from core.config import EXA_PRICE_PER_REQUEST_USD
    out: dict[str, Any] = {"checks": rows, "started": None if started is None
                           else started["payload"], "failed": None if failed is None
                           else failed["payload"], "changed": None}
    if changed is not None:
        c = changed["payload"]
        a = c["appended_facts"]
        out["changed"] = {"after_round": c["after_round"], "gap_id": a["gap_id"],
                          "gap": (started or {}).get("payload", {}).get("gap"),
                          "reason": (approving or {}).get("reason"),
                          "view_text": a["view_text"], "fact_ids": a["fact_ids"],
                          "id_mapping": c["id_mapping"]}
    out["cost"] = {"round_trips": len(trips),
                   "openai_usd": round(sum(t["est_cost_usd"] for t in trips), 8),
                   "searches": searches,
                   "exa_usd_est": round(searches * EXA_PRICE_PER_REQUEST_USD, 6)}
    return out


def document_record(run_dir: Path, events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What the figures said about the question's document (V2.1), or None without one: the notes in the
    document's order, as document_notes has them, or every point alone where the Editor gave none; `points`
    None when the run ended before the points were counted. A note has an id, C1 on, in that order, and `pictured`
    where a quote is from a picture's description: the quote → the words that say so. Each point with
    what code found of it, and its passages' text from editor_input.json with the Editor's verdict on each for that
    figure, None where its audit has none. Then what couldn't be read, and what research was left undone."""
    read = _first(events, "document_read")
    if read is None:
        return None
    from document.carry import given_in
    from document.read import Document, is_picture, labelled, places
    from host.cast import load_roster
    document = given_in(events)
    own, names = places(document.text), {f.figure_id: f.name for f in load_roster()}
    called = own | labelled(Document.model_validate(read["payload"]))  # a slide with no title, by its largest words
    counted = _first(events, "document_points")
    points = counted["payload"]["points"] if counted else []
    grouped = _first(events, "document_notes")
    groups = grouped["payload"]["notes"] if grouped else in_order([[p["id"]] for p in points], points, document.ids)
    texts, by_id = _passages(run_dir), {p["id"]: p for p in points}
    audit = ((editor_record(run_dir, events) or {}).get("audit") or {}).get("figures") or []
    verdicts = {(f["figure_id"], x["passage_id"]): x["verdict"] for f in audit for x in f["evidence"]}

    def drawn(p):
        fid = p["figure_id"]
        return {**p, "name": names[fid], "checks": {**p["checks"], "passages": [
            {**x, "text": texts.get((fid, x["passage_id"]), {}).get("text"),
             "verdict": verdicts.get((fid, x["passage_id"]))} for x in p["checks"]["passages"]]}}
    notes = []
    for n, group in enumerate(groups, 1):
        mine = [by_id[i] for i in group]
        found = [(p["quote"], stands(p)) for p in mine if p["checks"]["quote"] == "found"]
        # a quote that a picture's description holds, and no point of the note found in the author's own text
        pictured = {q: described_at(i) for q, i in found if is_picture(i)
                    and not any(q == other and not is_picture(j) for other, j in found)}
        notes.append({"id": f"C{n}", "where": where(mine, called),
                      "quotes": list(dict.fromkeys(p["quote"] for p in mine if p["checks"]["quote"] == "found")),
                      "points": [drawn(p) for p in mine], **({"pictured": pictured} if pictured else {})})
    skipped = [e["payload"] for e in events if e["type"] == "research_skipped"]
    return {"counted": counted is not None, "notes": notes, "places": own,
            "fell_back": bool(grouped and grouped["payload"]["fell_back"]),
            "not_read": list(document.not_read),
            "counts": {"points": len(points),
                       "with_passage": sum(any(x["opened"] for x in p["checks"]["passages"]) for p in points),
                       "quotes_not_found": sum(p["checks"]["quote"] in ("elsewhere", "not_found") for p in points)},
            "research_gaps": list(dict.fromkeys(g for s in skipped for g in s["gaps"])),
            "checks_skipped": sum(s["stage"] == "after_round" for s in skipped)}


def build_record(run_dir: Path, events: list[dict[str, Any]]) -> dict[str, Any]:
    run_dir = Path(run_dir)
    choir, asked = choir_record(run_dir, events), unshown(events, run_dir)
    missing = {(r["figure"], r["number"]): r["missing"] for r in asked}
    for t in turns_of(choir):
        for o in t.get("oracle") or []:
            if (t["figure_id"], o["number"]) in missing and "refused" not in o:
                o["unshown"] = missing[t["figure_id"], o["number"]]
    document = document_record(run_dir, events)
    return {"host": host_record(events), "choir": choir, "oracle_unshown": asked,
            "editor": editor_record(run_dir, events), "research": research_record(events),
            "intervention": intervention_record(events), **({} if document is None else {"document": document})}
