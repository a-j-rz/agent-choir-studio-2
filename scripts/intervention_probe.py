"""Prove the token-ring intervention offline (7c stage 1, section E). Scripted fakes, no network.

    python -m scripts.intervention_probe --offline [--only N ...]

The Host's checks are scripted per round (choir_probe's Scenario.intervention), the Researcher is
replayed from its recorded run (choir_probe's RESEARCH_RUN; an intervention replays the same work
aimed at its own gap), and ring turns are scripted as ring_run_probe scripts them.

    1  eligibility: no check after the last round, a stop, a hard fail, in hub-and-spoke, or
       after an approval; yes after rounds 1 and 2 makes exactly one intervention
    2  order: round_complete(r) → intervention_bound → intervention_check →
       intervention_started → the Researcher's staged events → substrate_changed → the first
       round r+1 figure_bound
    3  visibility: every later turn's message ends with the appended block and its figure_bound
       carries the view hash; every earlier message is as without an intervention; all the same
    4  renumbering: no collision, references remapped, raw output unchanged, a mapping applied
       twice or skipped is caught
    5  question_message with appended=None is byte-identical to 3357a42's (the fixture)
    6  failure (D3): a Researcher that raises gives intervention_failed, an unchanged ChoirInput,
       no further checks and a complete run; an invalid or failed check is a "no" for its round
       and the next eligible round still checks
    7  citation_check: an appended id cited before the intervention is unknown, after it is not
    8  Editor and Detective: the appended block in both inputs; check 13 accepts an appended id a
       figure cited and refuses one no figure cited; classify traces an item an appended fact
       carries
    9  stage marking: pre-panel research events as without an intervention, no stage key; the
       readers pick the pre-panel pack in a trace that has both
    10 schema compatibility: the 7b.2 trace 0239 compiles to its previous-schema compile plus
       "appended": null (and facts_version 1 per turn), for the Detective and the ring Editor
    11 'Here "each thinker" means you' (P10-J): which questions get the line; where it stands; any other
       question's message is question_message's, byte for byte; no word of it is a breach term
    12 the same in whole runs, from every request sent: each figure, every round, with a pack and
       appended facts, and alone in hub-and-spoke; no other seat's request, nor any saved input, has
       it; figure_bound says so, and says not for an ordinary question
"""

import argparse
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import core.llm as llm
from epistemic.horizon import find_breaches
from choir import detective_input, editor as editor_mod
from choir.detective_model import LedgerItem, check_detective_output
from choir.record import intervention_record, research_record
from core.trace import TRACES_DIR
from host import intervention as iv
from host.records import (APPENDED_TEMPLATE, AppendedFacts, ChoirInput, FactPackForChoir,
                          HostDecisionRecord, figure_message, question_message)
from research.factpack import FactPack
import scripts.choir_probe as probe
import scripts.ring_run_probe as rrp
from scripts import offline_traces
from scripts.skip import Skip, check_tally, closing, tally, verdict  # 8a: case 10 SKIPs

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "scripts" / "fixtures" / "question_message_3357a42.json"
REAL_CHUNKS = detective_input._chunks  # case 10 reads a real trace: the real corpora
OLD_RUN = TRACES_DIR / "20261203T130009Z-0239"  # 7b.2 stage 3: token-ring, a pack, live
CAST = probe.CAST
A, B, C, D = CAST  # marcus_aurelius, plato, frederick_douglass, charles_darwin
RING, HUB = (2, 1, 1, 1, 1), (1, 0, 1, 0, 1)
YES = {"reason": "probe: the figures disagree on a present-day figure nobody supplied",
       "intervene": True, "gap": "The current rate of the thing the question turns on."}
check = probe.check
RUNS: dict[str, tuple] = {}




def moving(extra=None):
    """Ring turns that keep the ring going to round 3; extra: {(round, fid): fields}."""
    out = {}
    for r in (2, 3):
        for f in CAST:
            fields = (extra or {}).get((r, f), {})
            out[(r, f)] = [[probe.message(rrp.turn(f, r, ("new_argument",), **fields))]]
    return out


def cite(*ids):
    return [{"fact_id": x, "supports": f"what {x} supports"} for x in ids]


async def scenario_run(name, ring=None, round1_cites=None, **scenario):
    """One scripted run, cached by name. round1_cites: {fid: [fact ids]} for round 1."""
    if name in RUNS:
        return RUNS[name]
    real_script = probe.figure_script

    def script(n, fid, trip):
        out = real_script(n, fid, trip)
        ids = (round1_cites or {}).get(fid)
        if ids and out and out[0]["type"] == "message":
            body = json.loads(out[0]["content"][0]["text"])
            if isinstance(body, dict) and "fact_citations" in body:
                return [probe.message({**body, "fact_citations": cite(*ids)})]
        return out

    probe.figure_script = script
    rrp.SCRIPT.reset(ring)
    try:
        sc = probe.Scenario(**{"research": True, "scores": RING, "scores_final": RING, **scenario})
        _, error, run_dir, summary = await probe.run_case(sc)
    finally:
        probe.figure_script = real_script
    events = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]
    RUNS[name] = (events, error, run_dir, summary)
    return RUNS[name]


async def yes12():
    return await scenario_run("yes12", moving({(2, A): {"fact_citations": cite("F3")}}),
                              round1_cites={A: ["F3"]}, intervention={1: YES, 2: YES})


async def no_run():
    return await scenario_run("no", moving())


def of(events, kind):
    return [e for e in events if e["type"] == kind]


def check_rounds(events):
    return [(e["payload"]["round"], e["payload"]["status"])
            for e in of(events, "intervention_check")]


def choir_input_of(events):
    payload = of(events, "choir_input")[0]["payload"]
    return ChoirInput.model_validate({k: v for k, v in payload.items()
                                      if k != "pack_block_sha256"})


def appended_of(events):
    changed = of(events, "substrate_changed")
    if not changed:
        return None
    return AppendedFacts.model_validate(changed[0]["payload"]["appended_facts"])


# ---------------------------------------------------------------- 1–3

async def case_1():
    misses = []
    stop, go = {"decision": "stop"}, {"decision": "continue"}
    table = {"after round 1": iv.eligible("token_ring", 1, False, go, False),
             "after the last round": iv.eligible("token_ring", 3, False, go, False),
             "after a stop": iv.eligible("token_ring", 2, False, stop, False),
             "after a hard fail": iv.eligible("token_ring", 2, True, None, False),
             "hub-and-spoke": iv.eligible("hub_and_spoke", 1, False, go, False),
             "after an approval": iv.eligible("token_ring", 2, False, go, True)}
    check(table == {"after round 1": True, "after the last round": False, "after a stop": False,
                    "after a hard fail": False, "hub-and-spoke": False,
                    "after an approval": False}, f"eligible {table}", misses)
    ev_yes, _, d_yes, _ = await yes12()
    check(check_rounds(ev_yes) == [(1, "ok")] and len(of(ev_yes, "intervention_started")) == 1
          and len(of(ev_yes, "substrate_changed")) == 1,
          f"yes after 1 and 2: checks {check_rounds(ev_yes)}", misses)
    ev_no, _, _, _ = await no_run()
    rounds = [e["payload"]["round"] for e in of(ev_no, "round_complete")]
    check(rounds == [1, 2, 3] and check_rounds(ev_no) == [(1, "ok"), (2, "ok")],
          f"all no: rounds {rounds} checks {check_rounds(ev_no)}", misses)
    ev_stop, _, _, _ = await scenario_run("stop")  # no_material_change: the ring stops at 2
    stops = [(e["payload"]["round"], (e["payload"]["stop"] or {}).get("decision"))
             for e in of(ev_stop, "round_complete")]
    check(stops[-1] == (2, "stop") and check_rounds(ev_stop) == [(1, "ok")],
          f"a stop: {stops} checks {check_rounds(ev_stop)}", misses)
    ev_hard, _, _, s_hard = await scenario_run("hard", figure={A: "invalid", B: "invalid"})
    check(s_hard["status"] == "failed" and not [e for e in ev_hard
                                                 if e["type"].startswith("intervention")],
          f"a hard fail: {s_hard['status']} {check_rounds(ev_hard)}", misses)
    ev_hub, _, _, _ = await scenario_run("hub", scores=HUB, scores_final=HUB)
    check(not of(ev_hub, "round_complete") and not [e for e in ev_hub
                                                     if e["type"].startswith("intervention")],
          "hub-and-spoke checked", misses)
    return d_yes.name, misses


async def case_2():
    misses = []
    events, _, run_dir, _ = await yes12()
    idx = {i: e for i, e in enumerate(events)}

    def first(kind, **match):
        return next(i for i, e in idx.items() if e["type"] == kind
                    and all(e.get(k) == v for k, v in match.items()))

    rc1 = next(i for i, e in idx.items() if e["type"] == "round_complete"
               and e["payload"]["round"] == 1)
    seq = [rc1, first("intervention_bound"), first("intervention_check"),
           first("intervention_started")]
    staged = [i for i, e in idx.items() if "stage" in e["payload"]]
    sc, fb2 = first("substrate_changed"), first("figure_bound", round=2)
    check(seq == sorted(seq) and staged and seq[-1] < min(staged) and max(staged) < sc < fb2,
          f"order {seq} staged {staged[:1]}…{staged[-1:]} substrate {sc} figure_bound {fb2}",
          misses)
    check(all(idx[i]["role"] == "researcher" and idx[i]["payload"]["stage"] == "intervention"
              for i in staged), "a staged event that is not the Researcher's", misses)
    check({idx[i]["type"] for i in staged} >= {"research_input", "round_trip", "fact_pack",
                                              "fact_pack_choir_view"},
          f"staged types {sorted({idx[i]['type'] for i in staged})}", misses)
    return run_dir.name, misses


def round1_messages(run_dir, events):
    """Each figure's round 1 question message, from its first round trip's raw request."""
    out = {}
    for e in events:
        if e["type"] == "round_trip" and e["role"] == "figure" and e.get("round") is None \
                and e["figure"] not in out:
            raw = json.loads((run_dir / "raw" / e["payload"]["raw_file"]).read_text())
            out[e["figure"]] = raw["request"]["input"][0]["content"]
    return out


def ring_messages(run_dir, events):
    """(round, fid) → the question message of each ring turn, from its turn_view input."""
    out = {}
    for e in of(events, "turn_view"):
        composed = json.loads((run_dir / "raw" / e["payload"]["input_file"]).read_text())
        out[(e["payload"]["round"], e["figure"])] = composed["input"][0]["content"]
    return out


async def case_3():
    misses = []
    events, _, run_dir, _ = await yes12()
    ci, appended = choir_input_of(events), appended_of(events)
    q, pack = ci.canonical_question, ci.fact_pack
    plain = question_message(q, pack)
    block = APPENDED_TEMPLATE.format(after_round=appended.after_round, view_text=appended.view_text)
    later = ring_messages(run_dir, events)
    check(later and all(m == question_message(q, pack, appended) and m.endswith("\n\n" + block)
                        for m in later.values()), "a later turn without the appended block",
          misses)
    check(len(set(later.values())) == 1, "the figures saw different appended blocks", misses)
    bound = {(e.get("round") or 1, e["figure"]): e["payload"]["appended_view_sha256"]
             for e in of(events, "figure_bound")}
    sha = hashlib.sha256(appended.view_text.encode("utf-8")).hexdigest()
    check(all(v == (sha if r > 1 else None) for (r, _), v in bound.items()),
          f"appended_view_sha256 by turn {bound}", misses)
    early = round1_messages(run_dir, events)
    ev_no, _, d_no, _ = await no_run()
    check(len(early) == 4 and all(m == plain for m in early.values())
          and early == round1_messages(d_no, ev_no),
          "a round 1 message differs from the run without an intervention", misses)
    return f"{len(later)} later turns, one block · round 1 = no-intervention run", misses


# ---------------------------------------------------------------- 4–5

def claim(cid, text, **over):
    return {"id": cid, "claim": text, "url": f"https://example.org/{cid}", "extract": "e " * 9,
            "source_type": 2, "tier_reason": "r", "date": None, "corroborated_by": [],
            "contestation": None, **over}


def pack_of(gaps):
    return FactPack.model_validate({
        "input": {"canonical_question": "q?", "gaps": [{"gap_id": g, "text": "t"}
                                                       for g, _, _ in gaps]},
        "gaps": [{"gap_id": g, "text": "t", "status": "found" if acc else "claims_rejected",
                  "accepted": acc, "rejected": rej} for g, acc, rej in gaps]})


async def case_4():
    misses = []
    with_rejected = pack_of([("G1", [claim("F1", "one")],
                              [{"claim": claim("F5", "five"), "reasons": ["extract_length"]}])])
    check(iv.highest_fact_number(with_rejected) == 5, "m ignores a rejected claim", misses)
    # m = 2 and four intervention claims: the mapping's keys and values overlap (F3, F4), the case
    # where a mapping applied twice or skipped does harm, so the case the guard must catch.
    pre = pack_of([("G1", [claim("F1", "one"), claim("F2", "two")], [])])
    m = iv.highest_fact_number(pre)
    raw = pack_of([("G2", [claim("F1", "As F2 shows, one.", corroborated_by=["F2"],
                                 contestation="F3 disputes this",
                                 references_dropped=["F3: rejected (contestation)"]),
                           claim("F2", "two"), claim("F4", "four")],
                    [{"claim": claim("F3", "three", corroborated_by=["F1"]),
                      "reasons": ["extract_length"]}])])
    before = raw.model_dump_json()
    new, mapping, unmapped = iv.renumber(raw, m)
    check(m == 2 and mapping == {"F1": "F3", "F2": "F4", "F4": "F5", "F3": "F6"} and not unmapped,
          f"m {m} mapping {mapping} unmapped {unmapped}", misses)
    iv.check_namespace(new, mapping, iv.pack_ids(pre))
    c1 = new.gaps[0].accepted[0]
    check(c1.id == "F3" and c1.claim == "As F4 shows, one." and c1.corroborated_by == ["F4"]
          and c1.contestation == "F6 disputes this"
          and c1.references_dropped == ["F6: rejected (contestation)"]
          and new.gaps[0].rejected[0].claim.corroborated_by == ["F3"],
          f"remapped {c1}", misses)
    check(raw.model_dump_json() == before, "the raw pack changed", misses)
    check(not set(iv.pack_ids(new)) & set(iv.pack_ids(pre)), "an id collides", misses)
    for label, bad in (("skipped", raw), ("applied twice", iv.apply_mapping(new, mapping)[0])):
        try:
            iv.check_namespace(bad, mapping, iv.pack_ids(pre))
            misses.append(f"a mapping {label} was not caught")
        except ValueError:
            pass
    # the run: the fixture's pack is F1, F2; the intervention's too
    events, _, run_dir, _ = await yes12()
    sc = of(events, "substrate_changed")[0]["payload"]
    staged = [e["payload"]["pack"] for e in of(events, "fact_pack") if "stage" in e["payload"]]
    raw_ids = [c["id"] for g in staged[0]["gaps"] for c in g["accepted"]]
    check(sc["id_mapping"] == {"F1": "F3", "F2": "F4"} and sc["fact_ids_added"] == ["F3", "F4"]
          and raw_ids == ["F1", "F2"],
          f"run mapping {sc['id_mapping']} added {sc['fact_ids_added']} raw {raw_ids}", misses)
    return f"unit mapping {mapping} · run mapping {sc['id_mapping']}", misses


async def case_5():
    misses = []
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for c in fx["cases"]:
        pack = FactPackForChoir(**c["fact_pack"]) if c["fact_pack"] else None
        got = question_message(c["question"], pack)
        check(got == c["output"] and got == question_message(c["question"], pack, None),
              f"differs from 3357a42: {c['question'][:30]!r}", misses)
    return f"{len(fx['cases'])} cases byte-identical to {fx['recorded_from']}", misses


# ---------------------------------------------------------------- 6–7

async def case_6():
    misses = []
    ev, _, run_dir, summary = await scenario_run("fail", moving(), intervention={1: YES},
                                                 intervention_researcher="invalid")
    failed = of(ev, "intervention_failed")
    bound_later = [e["payload"]["appended_view_sha256"] for e in of(ev, "figure_bound")
                   if (e.get("round") or 1) > 1]
    ring_done = of(ev, "ring_complete")
    check(len(failed) == 1 and "unparseable" in failed[0]["payload"]["reasons"]
          and not of(ev, "substrate_changed") and check_rounds(ev) == [(1, "ok")]
          and bound_later and all(v is None for v in bound_later)
          and summary["status"] == "complete" and ring_done
          and ring_done[0]["payload"]["outcome"] == "complete",
          f"failure: {[f['payload']['reasons'] for f in failed]} checks {check_rounds(ev)} "
          f"status {summary['status']}", misses)
    early = ring_messages(run_dir, ev)
    plain = question_message(choir_input_of(ev).canonical_question, choir_input_of(ev).fact_pack)
    check(all(m == plain for m in early.values()), "a turn saw appended facts after a failure",
          misses)
    ev2, _, _, _ = await scenario_run("invalid_check", moving(),
                                      intervention={1: "this is not a check", 2: YES})
    check(check_rounds(ev2) == [(1, "invalid"), (2, "ok")]
          and [e["payload"]["after_round"] for e in of(ev2, "substrate_changed")] == [2],
          f"invalid check: {check_rounds(ev2)}", misses)
    ev3, _, _, _ = await scenario_run(
        "failed_check", moving(), intervention={2: YES},
        errors={("host_intervention", 1): [RuntimeError("probe: the check's call failed")]})
    check(check_rounds(ev3) == [(1, "failed"), (2, "ok")]
          and [e["payload"]["after_round"] for e in of(ev3, "substrate_changed")] == [2],
          f"failed check: {check_rounds(ev3)}", misses)
    return run_dir.name, misses


async def case_7():
    misses = []
    events, _, run_dir, _ = await yes12()
    checks = {(e.get("round") or 1, e["figure"]): e["payload"]
              for e in of(events, "citation_check")}
    before, after = checks.get((1, A), {}), checks.get((2, A), {})
    check(before.get("fact_citations") == ["F3"] and before.get("fact_citations_unknown") == ["F3"]
          and after.get("fact_citations") == ["F3"] and after.get("fact_citations_unknown") == [],
          f"round 1 {before.get('fact_citations_unknown')} round 2 "
          f"{after.get('fact_citations_unknown')}", misses)
    return f"F3 unknown in round 1, known in round 2 ({run_dir.name})", misses


# ---------------------------------------------------------------- 8–9

async def case_8():
    misses = []
    events, _, run_dir, _ = await yes12()
    appended = appended_of(events)
    want = {"after_round": 1, "view_text": appended.view_text, "fact_ids": ["F3", "F4"]}
    sent = json.loads((run_dir / "editor_input.json").read_text(encoding="utf-8"))
    check(sent["schema_version"] == 3 and sent["facts"]["appended"] == want,
          f"Editor facts {sent['facts']}", misses)
    ids = [*sent["facts"]["fact_ids"], *sent["facts"]["appended"]["fact_ids"]]
    facts = editor_mod.ring_check_facts(json.loads((run_dir / "ring.json").read_text()), ids)
    parsed = json.loads((run_dir / "editor_output.json").read_text())["parsed"]
    record = next(e["payload"] for e in events if e["type"] == "host_decision_record")
    wr = record["cast"]["would_reject"]

    def check13(refs):
        out = copy.deepcopy(parsed)
        out["synthesis"]["fact_references"] = [{"figure_id": f, "fact_id": x, "used_for": "p"}
                                               for f, x in refs]
        return [v for v in editor_mod.check_ring_editor_output(
            editor_mod.RingEditorOutput.model_validate(out), facts, wr) if v.startswith("check 13")]

    cited_ok, uncited = check13([(A, "F3")]), check13([(B, "F4")])
    check(cited_ok == [] and uncited == [f"check 13: fact reference {B}/F4 is not a fact that "
                                         "figure cited"],
          f"check 13: cited {cited_ok} uncited {uncited}", misses)
    doc = json.loads(detective_input.compile_detective_input(run_dir))
    versions = {(t["round"], t["figure_id"]): t["facts_version"] for t in doc["turns"]}
    check(doc["facts"]["appended"] == want
          and all(v == (1 if r == 1 else 2) for (r, _), v in versions.items()),
          f"Detective facts {doc['facts'].get('appended')} versions {versions}", misses)
    doc["answer"]["answer"] = "Marcus rests his case on the added rate."
    item = LedgerItem(quote="rests his case on the added rate", figure_id=A, passages=[],
                      facts=["F3"], reason="r", status="traced")
    out = SimpleNamespace(findings=[], bridges=[], ledger=[item])
    ledger = check_detective_output(out, doc, set())["ledger"]
    check([x["class"] for x in ledger] == ["traced"], f"classify {ledger}", misses)
    shown = sorted(set(versions.values()))
    return f"check 13 cited ok, uncited refused · facts_version {shown}", misses


VOLATILE = ("latency_s", "started_at", "duration_s")  # timings: never the same twice


def researcher_payloads(events, before=None):
    """Pre-panel researcher events: (type, payload) with timings dropped (they vary by run)."""
    out = []
    for i, e in enumerate(events):
        if before is not None and i >= before:
            break
        if e["role"] == "researcher" and "stage" not in e["payload"]:
            p = {k: v for k, v in e["payload"].items() if k not in VOLATILE}
            out.append((e["type"], p))
    return out


async def case_9():
    misses = []
    events, _, run_dir, _ = await yes12()
    ev_no, _, _, _ = await no_run()
    started = next(i for i, e in enumerate(events) if e["type"] == "intervention_started")
    pre_yes, pre_no = researcher_payloads(events, started), researcher_payloads(ev_no)
    check(pre_yes and pre_yes == pre_no and not any("stage" in p for _, p in pre_yes),
          "pre-panel researcher events differ from the run without an intervention", misses)
    check(all(e["payload"].get("stage") == "intervention" for e in events[started:]
              if e["role"] == "researcher"), "an intervention researcher event without stage",
          misses)
    ci = choir_input_of(events)
    rec, ivr = research_record(events), intervention_record(events)
    check(rec["view"]["sha256"] == ci.fact_pack.view_sha256
          and len(rec["queries"]) == len(research_record(ev_no)["queries"])
          and detective_input.trace_facts(events)["fact_ids"] == ["F1", "F2"]
          and detective_input.trace_appended(events)["fact_ids"] == ["F3", "F4"]
          and ivr["changed"]["fact_ids"] == ["F3", "F4"]
          and ivr["changed"]["reason"] == YES["reason"]
          and iv.pre_panel_pack(run_dir, ci) is not None,
          f"readers: view {rec['view']['sha256'][:12]} queries {len(rec['queries'])} "
          f"intervention {ivr and ivr['changed']}", misses)
    from scripts.run_report import render_run
    page = render_run(run_dir)
    check("Added after round 1" in page and "The facts changed here" in page
          and YES["reason"] in page, "the report does not show the intervention", misses)
    return run_dir.name, misses


# ---------------------------------------------------------------- 10

def results_from(editor_input, ring):
    """(round, figure) → the in-memory fields compile_ring_editor_input reads, rebuilt from the
    stored editor_input.json (search queries by round, cited passages on the first round,
    answered explanations as answered requests)."""
    results = {}
    for f in editor_input["figures"]:
        fid = f["figure_id"]
        rounds = [t["round"] for rnd in ring["rounds"] for t in rnd["turns"]
                  if t["figure_id"] == fid and t["outcome"] == "contributed"]
        queries = {q["round"]: q["queries"] for q in f.get("search_queries", [])}
        for r in rounds:
            results[(r, fid)] = {
                "search_queries": queries.get(r, []),
                "editor_passages": [{"passage_id": p["passage_id"], "locator": p["locator"],
                                     "text": p["text"], "neighbours": p["context_neighbours"]}
                                    for p in f.get("cited_passages", [])] if r == rounds[0] else [],
                "oracle_requests": [{"number": x["number"], "concept": x["concept"],
                                     "returned": x["returned"],
                                     "outcome": x["returned"].get("status", "bridged")}
                                    for x in f.get("modern_explanations", []) if x["round"] == r]}
    return results


async def case_10():
    misses = []
    run_dir = OLD_RUN  # read at call time: failure_probe case 16 points it at an empty folder
    if not (run_dir / "events.jsonl").exists():  # 8a: a historical run, absent: SKIP, never PASS
        return Skip(f"{run_dir.name} not in traces/"), []
    stored = (run_dir / "detective_input.json").read_bytes()
    upto = json.loads(stored)["provenance"].get("upto_seq")
    faked, detective_input._chunks = detective_input._chunks, REAL_CHUNKS
    try:
        v2 = detective_input.compile_detective_input(run_dir, upto, schema=2)
        d3 = json.loads(detective_input.compile_detective_input(run_dir, upto, schema=3))
    finally:
        detective_input._chunks = faked
    check(v2 == stored, "schema 2 compile differs from the stored detective_input.json", misses)
    want = json.loads(stored)  # the stored schema 2 input, plus what schema 3 adds
    want["facts"] = {**want["facts"], "appended": None}
    want["turns"] = [dict([*list(t.items())[:list(t).index("cited_facts") + 1],
                           ("facts_version", 1),
                           *list(t.items())[list(t).index("cited_facts") + 1:]])
                     for t in want["turns"]]
    want["provenance"]["schema_version"] = 3
    check(d3 == want, "the schema 3 Detective compile is not the stored input plus appended "
                      "null and facts_version 1", misses)

    events = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]
    payload = of(events, "choir_input")[0]["payload"]
    ci = ChoirInput.model_validate({"schema_version": "4",
                                    "canonical_question": payload["canonical_question"],
                                    "fact_pack": payload["fact_pack"]})
    record = HostDecisionRecord.model_validate(of(events, "host_decision_record")[0]["payload"])
    ring = json.loads((run_dir / "ring.json").read_text())
    old = json.loads((run_dir / "editor_input.json").read_text(encoding="utf-8"))
    names = {f["figure_id"]: f["name"] for f in old["figures"]}
    new = editor_mod.compile_ring_editor_input(ci, record, ring, results_from(old, ring), names)
    expect = {**old, "schema_version": 3, "facts": {**old["facts"], "appended": None}}
    check(new == expect, "the ring Editor compile is not the stored input plus appended null",
          misses)
    return (f"{run_dir.name}: Detective schema 2 = stored bytes; schema 3 = stored + appended "
            f"null + facts_version 1; Editor = stored + appended null"), misses


# ---------------------------------------------------------------- 11–12 (P10-J)

# Written out: what is sent is what is tested.
LINE = 'Here "each thinker" means you. Answer for yourself alone, from your own writings. Nobody else needs naming or answering for.'
EACH = "What would each thinker keep of their own work?"
LINE_JSON = json.dumps(LINE, ensure_ascii=False)[1:-1]  # as it stands inside a request or a saved file, quotes escaped
LINE_TAIL = LINE.rsplit('" ', 1)[1]  # no quotation marks: found however deep a seat's JSON nests it


async def case_11():
    misses = []
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    pack = next(FactPackForChoir(**c["fact_pack"]) for c in fx["cases"] if c["fact_pack"])
    appended = AppendedFacts(after_round=1, view_text="F9 a fact", view_sha256="0" * 64,
                             fact_ids=["F9"], pack_sha256="0" * 64, gap_id="G9")
    block = APPENDED_TEMPLATE.format(after_round=1, view_text="F9 a fact")
    for q in (EACH, "What was every thinker wrong about?", "What would each of the thinkers burn?",
              "What do the thinkers regret?"):
        check(figure_message(q, None) == f"{q}\n\n{LINE}", f"alone: {figure_message(q, None)!r}", misses)
        check(figure_message(q, pack, appended) == f"{q}\n\n{LINE}\n\nFacts supplied with this question, "
              f"from current sources:\n{pack.view_text}\n\n{block}", f"with facts: {q}", misses)
    for q in ("What would the thinker say?", "What is each person owed?", "Who was a thinker?",
              *(c["question"] for c in fx["cases"])):
        for p, a in ((None, None), (pack, None), (pack, appended), (None, appended)):
            check(figure_message(q, p, a) == question_message(q, p, a), f"an ordinary question: {q}", misses)
    compiled = sorted((ROOT / "horizons" / "compiled").glob("*.json"))
    hits = [f.stem for f in compiled if find_breaches(LINE, json.loads(f.read_text(encoding="utf-8")))]
    check(compiled and not hits, f"the line holds a breach term for {hits}", misses)
    return f"4 questions with it, {3 + len(fx['cases'])} without · {len(compiled)} horizons", misses


async def thinker_runs():
    """One ring with a pack and an intervention, and one hub-and-spoke, both asked of each thinker."""
    real = probe.TRIAGE["canonical_question"]
    for triage in (probe.TRIAGE, probe.TRIAGE_RESEARCH):
        triage["canonical_question"] = EACH
    try:
        return (await scenario_run("thinkers ring", moving(), intervention={1: YES}),
                await scenario_run("thinkers hub", research=False, scores=HUB))
    finally:
        for triage in (probe.TRIAGE, probe.TRIAGE_RESEARCH):
            triage["canonical_question"] = real


def requests_of(run_dir, events):
    """(role, figure, round of the turn, the whole request as text, its first message) of every call made."""
    rounds, out = {}, []
    for e in events:
        if e["type"] == "figure_bound":
            rounds[e["figure"]] = e.get("round") or 1
        elif e["type"] == "round_trip":
            request = json.loads((run_dir / "raw" / e["payload"]["raw_file"]).read_text())["request"]
            first = request["input"][0]["content"] if isinstance(request["input"], list) else request["input"]
            out.append((e["role"], e.get("figure"), rounds.get(e.get("figure")),
                        json.dumps(request, ensure_ascii=False), first))
    return out


async def case_12():
    misses, seen = [], set()
    ring, hub = await thinker_runs()
    for name, (events, error, run_dir, summary) in (("ring", ring), ("hub", hub)):
        check(summary["status"] == "complete", f"{name}: {summary['status']} {error}", misses)
        pack, appended = choir_input_of(events).fact_pack, appended_of(events)
        check((pack is not None, appended is not None) == ((name == "ring"),) * 2, f"{name}: its facts", misses)
        rounds = set()
        for role, fid, rnd, text, first in requests_of(run_dir, events):
            seen.add(role)
            if role != "figure":
                check(LINE_TAIL not in text, f"{name}: the {role} was sent the line", misses)
                continue
            rounds.add(rnd)
            check(text.count(LINE_JSON) == 1 and first.startswith(f"{EACH}\n\n{LINE}"),
                  f"{name}: {fid} round {rnd}: {first[:170]!r}", misses)
            check(first == figure_message(EACH, pack, appended if rnd > 1 else None),
                  f"{name}: {fid} round {rnd}: not the one composer's", misses)
        check(rounds == ({1, 2, 3} if name == "ring" else {1}), f"{name}: rounds {rounds}", misses)
        held = [f.name for f in run_dir.glob("*_input.json") if LINE_TAIL in f.read_text(encoding="utf-8")]
        check(not held and len(list(run_dir.glob("*_input.json"))) == 2, f"{name}: the line is in {held}", misses)
        others = [e["type"] for e in events if e["type"] in ("choir_input", "host_triage", "host_decision_record")
                  and LINE_TAIL in json.dumps(e, ensure_ascii=False)]
        check(not others, f"{name}: the line is in {others}", misses)
        said = [e["payload"]["thinker_line"] for e in of(events, "figure_bound")]
        check(said and all(x is True for x in said), f"{name}: figure_bound {said}", misses)
    check(seen >= {"host", "figure", "oracle", "researcher", "editor", "detective"}, f"seats {seen}", misses)
    ev, _, run_dir, _ = await yes12()
    check(not [r for r in requests_of(run_dir, ev) if LINE_TAIL in r[3]]
          and {e["payload"]["thinker_line"] for e in of(ev, "figure_bound")} == {False},
          "an ordinary question's run has the line", misses)
    return f"{ring[2].name}, {hub[2].name}", misses


CASES = {1: ("eligibility; one intervention", case_1), 2: ("event order", case_2),
         3: ("visibility of the appended block", case_3), 4: ("renumbering", case_4),
         5: ("question_message = 3357a42", case_5), 6: ("failure is never the run's", case_6),
         7: ("citation_check by substrate", case_7), 8: ("Editor and Detective", case_8),
         9: ("stage marking and readers", case_9), 10: ("0239 compiles", case_10),
         11: ("the thinkers' line: where it stands", case_11),
         12: ("the thinkers' line: who is sent it", case_12)}


async def offline(only) -> int:
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # never the real terms
    terms.write_text(f"# probe only\n{probe.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    restore = probe.install_fakes()
    saved_client = llm._client
    llm._client = rrp.CLIENT  # ring turns scripted; everything else to choir_probe's fakes
    rows = []
    try:
        for n, (label, fn) in CASES.items():
            if only and n not in only:
                continue
            try:
                where, misses = await fn()
            except Exception as error:  # a case that crashes is a failing case
                where, misses = None, [f"case raised {error!r}"]
            rows.append((n, label, where, misses))
    finally:
        llm._client = saved_client
        restore()
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    for n, label, where, misses in rows:
        shown = where.reason if isinstance(where, Skip) else where or "-"
        print(f"{verdict(where, misses)}  {n:<3}{label:<36}{shown}")
        for m in misses:
            print(f"      {m}")
    counts = tally(rows)
    problems = check_tally(rows, counts)
    for problem in problems:
        print(f"FAIL  tally: {problem}")
    print("\n" + closing(len(rows), counts, problems, "0 model calls"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--only", type=int, nargs="*")
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    sys.exit(offline_traces.offline(lambda: offline(set(args.only or [])), args.keep))
