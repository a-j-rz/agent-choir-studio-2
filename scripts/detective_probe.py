"""Prove the deterministic Detective offline on synthetic traces (6f.1). No model calls.

    python -m scripts.detective_probe --offline

Each case builds a trace directory in a temporary folder: events.jsonl only, holding the records
the Detective reads (figure_bound, oracle and passage events, turn_view, contribution or
ring_turn, citation_check, horizon_reconciliation, ring_notice, round_complete, failures).

    1  an unbridged hit is graded hard, naming the channels checked; a bridged one is not
    2  a second-hand chain resolves through a transcript turn to its bridge (one hop and two),
       and to an origin unbridged hit, which carries the hard finding; listed under both turns
    3  the four statements appear, verbatim, in a report with zero events of interest
    4  not_a_concept refusals are listed with their concept and the K22 label; budget refusals by
       reason
    5  the replay refuses an --out inside the source trace (nothing written there), records the
       source hash, and refuses when the recorded hash does not match the source
    6  two builds are byte-identical, and two replays write identical bytes
    7  a hub-and-spoke trace reports with no rounds and no seats
    8  a failed figure gets no invented findings, and no turns after its failure
    9  soft is never 0: "not assessed (6f.3)" in every report built here
   10  facts added mid-debate (P10-J): a turn bound with them has the channel `appended`, after the pack;
       a term that came in through them and was picked up second-hand later ends at `appended`; no turn
       before them has the channel
   11  the trace that first failed for want of it (1ade) builds, with one hard finding; its folder is as it
       was. SKIP where that run is not in traces/
   12  where an Oracle request came from (Phase 13): named, partly and unnamed, from the saved request it was made
       in; a word carried only where every channel is an unnamed request of the figure's own, in that turn or a
       later one; every other part of the report as it was; the stop words the comparison tool's
   13  origins that cannot be computed: the report is written, says so, and is otherwise the same
   14  a saved request that is missing, broken or another call's: `unavailable`, nothing missing, nothing carried,
       nothing for a reader; every other request and the rest of the report as they were
   15  a word sent in one place alone: each place another could tell it is `named`; each way the figure's own
       words can come back to it, a tool's description, and what is said after it asked, are not
"""

import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile

from choir import detective as det, oracle_origin as oo, scorecard as sc
from choir.reconcile import METHOD
from core.trace import TRACES_DIR
from scripts import compare_traces, detective as replay

CAST = ["alpha", "beta", "gamma", "delta"]
FAILED_RUN = "20261216T160407Z-1ade"


class Trace:
    """A synthetic trace: events appended in order, seq numbered from 1."""

    def __init__(self, root: Path, name: str):
        self.dir = root / name
        self.dir.mkdir(parents=True)
        self.events: list[dict] = []

    def emit(self, type, payload, figure=None, round=None, role="figure"):
        self.events.append({"seq": len(self.events) + 1, "ts": "2026-12-01T00:00:00Z",
                            "run_id": self.dir.name, "schema_version": 1, "type": type,
                            "role": role, "figure": figure, "round": round, "payload": payload})

    def start(self, cast=CAST):
        self.emit("run_started", {}, role="system")
        self.emit("host_cast", {"cast": {"output": {"selected": cast}}}, role="host")
        self.emit("choir_input", {"canonical_question": "How should one live?"}, role="host")

    def turn(self, fid, round=None, seat=None, hits=(), opened=(), bridges=(), refused=(),
             view=None, check=None, ring=False, pack=False, appended=False):
        """One contributed turn. hits: [(term, channels)]; bridges: [number]; refused:
        [(number, concept, reason)]; view: (transcript_turns, carried numbers)."""
        r = round if ring and round != 1 else None
        self.emit("figure_bound", {"figure_id": fid, **({"fact_pack_view_sha256": "p"} if pack else {}),
                                   **({"appended_view_sha256": "a"} if appended else {})}, fid, r)
        if view is not None:
            self.emit("turn_view", {"round": round, "seat": seat, "transcript_turns": view[0],
                                    "oracle_requests_carried": view[1]}, fid, round)
        for number, concept, reason in refused:
            self.emit("oracle_request_refused", {"number": number, "concept": concept,
                                                 "reason": reason}, fid, None, "oracle")
        for number in bridges:
            self.emit("oracle_request", {"number": number, "concept": f"concept {number}"},
                      fid, None, "oracle")
            self.emit("oracle_bridge", {"number": number, "answer": {
                "status": "bridged", "explanation": "x"}}, fid, None, "oracle")
        for pid in opened:
            self.emit("passage_opened", {"passage_id": pid}, fid)
        said = {"status": "grounded", "position": "p", "reasoning": "r", "citations": [],
                "extrapolation": [], "insufficiency": None}
        if ring and round != 1:
            self.emit("ring_turn", {"round": round, "seat": seat, "turn": said}, fid, round)
        else:
            self.emit("contribution", {"contribution": said}, fid)
        self.emit("citation_check", {
            "cited": [], "cited_not_opened": [], "opened_not_surfaced": [],
            "cited_unknown_ids": [], "cited_semantic_only": [],
            "declared_without_search": False, "grounded_without_citations": False,
            **(check or {})}, fid, r)
        hit_list = [{"stems": term.split(), "matched_surface": term, "lineages": ["lin"],
                     "start_token": i, "channels": list(ch)} for i, (term, ch) in enumerate(hits)]
        self.emit("horizon_reconciliation", {
            "condition": "A", "hits": hit_list,
            "unbridged": [h for h in hit_list if not h["channels"]], "bridges_unused": [],
            "uptake": {str(n): [] for n in bridges}, "horizon_gaps": [], "method": METHOD},
            fid, r)

    def failed(self, fid, round, seat):
        self.emit("figure_bound", {"figure_id": fid}, fid, round)
        self.emit("turn_view", {"round": round, "seat": seat, "transcript_turns": [],
                                "oracle_requests_carried": []}, fid, round)
        self.emit("ring_turn_invalid", {"round": round, "seat": seat}, fid, round)
        self.emit("figure_failed", {"failure_class": "ring_turn_invalid"}, fid)

    def round_complete(self, round, order, statuses):
        self.emit("round_complete", {"round": round, "seat_order": order, "turns": [
            {"seat": i + 1, "figure": f, "status": s} for i, (f, s) in
            enumerate(zip(order, statuses))]}, round=round, role="system")

    def write(self, end="run_complete", topology="hub_and_spoke", outcome="complete"):
        if end == "run_complete":
            self.emit(end, {"topology": topology, "choir": {"run_outcome": outcome}},
                      role="system")
        else:
            self.emit(end, {"error": "x"}, role="system")
        (self.dir / "events.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in self.events), encoding="utf-8")
        return self.dir


def hub(root, name, **turns):
    t = Trace(root, name)
    t.start()
    for fid in CAST:
        t.turn(fid, **turns.get(fid, {}))
    return t.write()


def chain_ring(root, name):
    """Round 1: alpha says 'telegraph' unbridged and 'railway' from its bridge oracle:1.
    Round 2: beta (seat 1) has both only from turn:1.1:alpha. Round 3: gamma (seat 1) has
    'railway' only from turn:2.1:beta: two hops back to alpha's bridge."""
    t = Trace(root, name)
    t.start()
    t.turn("alpha", 1, 1, ring=True, bridges=[1],
           hits=[("telegraph", []), ("railway", ["oracle:1"])])
    for seat, fid in enumerate(CAST[1:], 2):
        t.turn(fid, 1, seat, ring=True)
    t.round_complete(1, CAST, ["grounded"] * 4)
    order2 = CAST[1:] + CAST[:1]
    r1 = [[1, s] for s in range(1, 5)]
    t.turn("beta", 2, 1, ring=True, view=(r1, []),
           hits=[("telegraph", ["turn:1.1:alpha"]), ("railway", ["turn:1.1:alpha"])])
    for seat, fid in enumerate(order2[1:], 2):
        t.turn(fid, 2, seat, ring=True, view=(r1 + [[2, s] for s in range(1, seat)],
                                              [1] if fid == "alpha" else []))
    t.round_complete(2, order2, ["grounded"] * 4)
    order3 = CAST[2:] + CAST[:2]
    t.turn("gamma", 3, 1, ring=True, view=(r1 + [[2, s] for s in range(1, 5)], []),
           hits=[("railway", ["turn:2.1:beta"])])
    t.round_complete(3, order3, ["grounded"])
    return t.write(topology="token_ring")


def user(doc):
    """One user message, as choir.figure_turn sends it: the question is text, the rest is JSON."""
    return {"role": "user", "content": doc if isinstance(doc, str) else json.dumps(doc)}


def spoke(fid, rnd, seat, said=("I speak.",), locator="Ch. I"):
    """A turn as the transcript shows it (choir.token_ring.transcript_entry)."""
    return {"round": rnd, "seat": seat, "speaker": fid.title(), "speaker_id": fid, "said": list(said),
            "citations": [{"passage_id": "p-9", "locator": locator}], "fact_citations": [], "consulted_oracle": False}


def looked(name, arguments, output, call_id):
    """A figure's own tool call and the result it was sent."""
    return [{"type": "function_call", "name": name, "call_id": call_id, "arguments": json.dumps(arguments)},
            {"type": "function_call_output", "call_id": call_id, "output": json.dumps(output)}]


def sends(t, fid, inputs, instructions="Be brief.", calls=("ask_oracle",), body=None):
    """One model call of a figure: its saved request, and the event that names it. body: other bytes for the file."""
    raw = t.dir / "raw"
    raw.mkdir(exist_ok=True)
    name = f"{len(t.events) + 1:04d}-{fid}-figure-rt1.json"
    (raw / name).write_text(json.dumps({"request": {
        "instructions": instructions, "input": inputs, "tools": [{"name": "ask_oracle", "description": "a zeppelin"}]},
        "response": {}}) if body is None else body, encoding="utf-8")
    t.emit("round_trip", {"raw_file": name, "tool_calls_requested": [{"name": c} for c in calls]}, fid)
    return raw / name


def asking(root, name):
    """A ring of two rounds. alpha is shown a passage with "employer" in it, then asks after an employer visa
    (partly) and of what the question holds (named), and says "visa", "employer" and "live"; in round 2 it
    asks after a passport (unnamed) and still says "visa". beta says "visa" from alpha's turn."""
    t = Trace(root, name)
    t.start()
    question = user("How should one live?")

    def turn(fid, rnd, seat, asks=(), hits=(), view=None, sent=(), opened=()):
        r = rnd if rnd > 1 else None
        t.emit("figure_bound", {"figure_id": fid}, fid, r)
        if view:
            t.emit("turn_view", {"round": rnd, "seat": seat, "transcript_turns": view[0],
                                 "oracle_requests_carried": view[1]}, fid, rnd)
        for pid in opened:
            t.emit("passage_opened", {"passage_id": pid}, fid)
        if asks:
            sends(t, fid, [question, *sent])
        for number, concept in asks:
            t.emit("oracle_request", {"number": number, "concept": concept}, fid, None, "oracle")
            t.emit("oracle_bridge", {"number": number, "answer": {
                "status": "bridged", "explanation": f"It is {concept}."}}, fid, None, "oracle")
        said = {"status": "grounded", "position": f"{fid} speaks", "reasoning": "r", "citations": [],
                "extrapolation": [], "insufficiency": None}
        t.emit(*(("contribution", {"contribution": said}) if rnd == 1 else
                 ("ring_turn", {"round": rnd, "seat": seat, "turn": said})), fid, r)
        listed = [{"stems": [w], "matched_surface": w, "lineages": ["lin"], "start_token": i, "channels": ch}
                  for i, (w, ch) in enumerate(hits)]
        t.emit("horizon_reconciliation", {
            "hits": listed, "unbridged": [h for h in listed if not h["channels"]], "bridges_unused": [],
            "uptake": {}, "horizon_gaps": [], "method": METHOD}, fid, r)
    turn("alpha", 1, 1, [(1, "Employer Visa"), (2, "how to live"), (3, "telegraph")], opened=["p-1"], sent=[
        *looked("search_my_corpus", {"query": "wages"}, {"results": [{"passage_id": "p-2", "preview": "a telegraph"}]}, "c1"),
        *looked("open_passage", {"passage_id": "p-1"}, {"passage_id": "p-1", "text": "The employer paid."}, "c2")], hits=[
        ("visa", ["oracle:1"]), ("employer", ["oracle:1", "passage:p-1"]), ("live", ["question", "oracle:1"]),
        ("wire", ["oracle:1", "oracle:2"]), ("steam", [])])
    for seat, fid in enumerate(CAST[1:], 2):
        turn(fid, 1, seat)
    t.round_complete(1, CAST, ["grounded"] * 4)
    r1 = [[1, s] for s in range(1, 5)]
    turn("alpha", 2, 1, [(4, "passport"), (5, "visa")], view=(r1, [1, 2, 3]), sent=[
        user({"transcript": [spoke(f, 1, s) for s, f in enumerate(CAST, 1)]}),
        user({"your_oracle_answers": [{"round": 1, "number": 1, "concept": "Employer Visa", "returned": {
            "status": "bridged", "explanation": "It is Employer Visa."}}]})], hits=[
        ("visa", ["oracle:1.1"]), ("passport", ["oracle:4", "oracle:1.1"])])
    turn("beta", 2, 2, view=(r1 + [[2, 1]], []), hits=[("visa", ["turn:1.1:alpha"])], asks=[(1, "alpha speaks")],
         sent=[user({"transcript": [spoke("alpha", 2, 1, ["alpha speaks"])]})])
    for seat, fid in enumerate(CAST[2:], 3):
        turn(fid, 2, seat, view=(r1, []))
    t.round_complete(2, CAST, ["grounded"] * 4)
    return t.write(topology="token_ring")


def met(root, name, concept="zeppelin", sent=(), later=(), **trip):
    """alpha's request in round 2, in a run where it was sent `sent` beside a plain question, transcript and
    obligations: its class. later: what beta says after it, in the same round."""
    t = Trace(root, name)
    t.start()
    t.emit("figure_bound", {"figure_id": "alpha"}, "alpha", 2)
    t.emit("turn_view", {"round": 2, "seat": 1, "transcript_turns": [[1, 1], [1, 2]],
                         "oracle_requests_carried": []}, "alpha", 2)
    sends(t, "alpha", [user("How should one live?"), *sent], **trip)
    t.emit("oracle_request", {"number": 1, "concept": concept}, "alpha", None, "oracle")
    for word in later:
        said = {"position": word, "reasoning": word, "extrapolation": [word]}
        t.emit("figure_bound", {"figure_id": "beta"}, "beta", 2)
        t.emit("ring_turn", {"round": 2, "seat": 2, "turn": said}, "beta", 2)
        sends(t, "beta", [user({"transcript": [spoke("beta", 2, 2, [word])]})])
        sends(t, "alpha", [user({"transcript": [spoke("beta", 2, 2, [word])]})])  # alpha's next call, after it asked
    return [x["class"] for x in oo.read_requests(t.events, "token_ring", t.dir)]


def turns_of(report, fid):
    return report["figures"][fid]


def offline() -> int:
    rows = []

    def case(label, cond, detail=""):
        rows.append((label, bool(cond), detail))

    reports = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1
        d = hub(root, "hard", alpha={"hits": [("telegraph", [])]},
                beta={"bridges": [1], "hits": [("railway", ["oracle:1"])],
                      "opened": ["b-1"]})
        r = det.build_report(d)
        reports.append(r)
        a, b = turns_of(r, "alpha")[0], turns_of(r, "beta")[0]
        case("1  unbridged → hard; bridged → not",
             len(a["hard"]) == 1 and a["hard"][0]["grade"] == "hard"
             and a["hard"][0]["surface"] == "telegraph"
             and a["hard"][0]["lineages"] == ["lin"]
             and a["hard"][0]["channels_checked_not_carrying"] == ["question"]
             and b["hard"] == [] and b["channels_checked"] == ["question", "oracle:1", "passage:b-1"]
             and r["run_level"]["hard_findings"] == 1
             and r["run_level"]["figures_with_hard"] == ["alpha"],
             f"alpha {a.get('hard')} beta {b.get('hard')} level {r['run_level']}")

        # 2
        d = chain_ring(root, "chain")
        r = det.build_report(d)
        reports.append(r)
        alpha1 = turns_of(r, "alpha")[0]
        beta2 = turns_of(r, "beta")[1]
        gamma3 = turns_of(r, "gamma")[2]
        ends = {c["term"]: [(p["hops"], p["end"], p["channels"]) for p in c["paths"]]
                for c in beta2["chains"]}
        g_ends = [(p["hops"], p["end"], p["channels"]) for c in gamma3["chains"]
                  for p in c["paths"]]
        case("2  chains: to a bridge (1 and 2 hops), to an origin unbridged hit (hard there)",
             ends.get("railway") == [(["turn:1.1:alpha"], "bridge", ["oracle:1"])]
             and ends.get("telegraph") == [(["turn:1.1:alpha"], "unbridged", [])]
             and g_ends == [(["turn:2.1:beta", "turn:1.1:alpha"], "bridge", ["oracle:1"])]
             and beta2["hard"] == [] and gamma3["hard"] == []
             and [h["surface"] for h in alpha1["hard"]] == ["telegraph"]
             and len(alpha1["chains"]) == 3  # beta's two and gamma's one end at alpha
             and "turn:1.1:alpha" in beta2["channels_checked"]
             and r["run_level"]["second_hand_chains"] == {
                 "count": 3, "ends": {"bridge": 2, "unbridged": 1}},
             f"beta {ends} gamma {g_ends} alpha chains {len(alpha1['chains'])} "
             f"level {r['run_level']['second_hand_chains']}")

        # 3
        d = hub(root, "quiet")
        r = det.build_report(d)
        reports.append(r)
        s = r["statements"]
        case("3  four statements verbatim with zero events of interest",
             r["run_level"]["hard_findings"] == 0 and r["run_level"]["signals"] == {}
             and s["self_limitation"] == ("Soft-breach detection is performed by a model "
                                          "carrying the same contamination it hunts. Absence of "
                                          "flagged soft breaches is not evidence of clean "
                                          "reasoning.")
             and s["coverage"] == "The vocabulary check covers mapped lineages only."
             and s["method"] == {"reconciliation": [METHOD], "report": (
                 "Deterministic aggregation of the trace's reconciliation, citation, registry "
                 "and Oracle records. No model was called.")}
             and s["not_yet"] == ("Ideas carried without their vocabulary, imported biography "
                                  "and knowledge of the panel are not checked here (6f.3)."),
             json.dumps(s))

        # 4
        q = "a person who cannot change a painful truth about their condition"
        d = hub(root, "refused", alpha={"refused": [(1, q, "not_a_concept")]},
                beta={"refused": [(4, "steam", "oracle budget exhausted (3/3)")]})
        r = det.build_report(d)
        reports.append(r)
        qa = turns_of(r, "alpha")[0]["questions_sent_to_oracle"]
        case("4  not_a_concept listed with concept and K22 label; budget by reason",
             qa == {"label": "the question sent to the Oracle (K22)",
                    "items": [{"number": 1, "concept": q}]}
             and turns_of(r, "beta")[0]["oracle_refusals"] == {
                 "oracle budget exhausted": [{"number": 4, "concept": "steam"}]}
             and r["run_level"]["signals"] == {"oracle_refused:not_a_concept": 1,
                                               "oracle_refused:oracle budget exhausted": 1},
             f"{qa} {r['run_level']['signals']}")

        # 5
        src = hub(root, "source")
        before = sorted(p.name for p in src.rglob("*"))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = replay.main([str(src), "--out", str(src / "replay")])
        refused_inside = code == 2 and "REFUSED" in out.getvalue() \
            and sorted(p.name for p in src.rglob("*")) == before
        good = root / "out5"
        with contextlib.redirect_stdout(io.StringIO()):
            code_ok = replay.main([str(src), "--out", str(good)])
        written = json.loads((good / "source.detective.json").read_text())
        recorded = written["run"]["events_sha256"] == det.sha256_file(src / "events.jsonl")
        forged = det.build_report(src)
        forged["run"]["events_sha256"] = "0" * 64
        try:
            replay.write_replay(root / "out5b", src, "detective", forged, det.serialise(forged))
            verified = False
        except replay.ReplayRefused:
            verified = True
        case("5  --out inside source refused; source hash recorded and verified",
             refused_inside and code_ok == 0 and recorded and verified,
             f"inside {refused_inside} ok {code_ok} recorded {recorded} verified {verified}")

        # 6
        d = root / "chain"
        one, two = det.serialise(det.build_report(d)), det.serialise(det.build_report(d))
        o1, o2 = root / "out6a", root / "out6b"
        with contextlib.redirect_stdout(io.StringIO()):
            replay.main([str(d), "--out", str(o1)])
            replay.main([str(d), "--out", str(o2)])
        case("6  two builds byte-identical; two replays identical",
             one == two and (o1 / "chain.detective.json").read_bytes()
             == (o2 / "chain.detective.json").read_bytes() == one)

        # 7
        r = det.build_report(root / "hard")
        all_turns = [t for ts in r["figures"].values() for t in ts]
        case("7  hub-and-spoke: no rounds, no seats",
             r["run"]["topology"] == "hub_and_spoke" and len(all_turns) == 4
             and all(t["round"] is None and t["seat"] is None and t["key"] is None
                     for t in all_turns))

        # 8
        t = Trace(root, "failed")
        t.start()
        for seat, fid in enumerate(CAST, 1):
            t.turn(fid, 1, seat, ring=True)
        t.round_complete(1, CAST, ["grounded"] * 4)
        order2 = CAST[1:] + CAST[:1]
        r1 = [[1, s] for s in range(1, 5)]
        t.failed("beta", 2, 1)
        for seat, fid in enumerate(order2[1:], 2):
            t.turn(fid, 2, seat, ring=True, view=(r1 + [[2, s] for s in range(1, seat)], []))
        t.round_complete(2, order2, ["failed", "grounded", "grounded", "grounded"])
        d = t.write(topology="token_ring", outcome="degraded")
        r = det.build_report(d)
        reports.append(r)
        beta = turns_of(r, "beta")
        gamma2 = turns_of(r, "gamma")[1]
        case("8  failed figure: no invented findings, no later turns",
             len(beta) == 2 and beta[1]["status"] == "failed"
             and beta[1]["reconciled"] is False
             and not any(k in beta[1] for k in ("hits", "hard", "signals", "chains"))
             and r["run_level"]["not_taken"] == [{"figure": "beta", "round": 2, "seat": 1,
                                                  "status": "failed",
                                                  "failure_class": "ring_turn_invalid"}]
             and "turn:2.1:beta" not in gamma2["channels_checked"]
             and "turn:1.2:beta" in gamma2["channels_checked"],
             f"beta {beta} not_taken {r['run_level']['not_taken']}")

        # 9
        case("9  soft is never 0",
             all(rep["run_level"]["soft"] == "not assessed (6f.3)"
                 and rep["run_level"]["soft"] != 0 for rep in reports),
             str([rep["run_level"]["soft"] for rep in reports]))

        # 10
        t = Trace(root, "appended")
        t.start()
        for seat, fid in enumerate(CAST, 1):
            t.turn(fid, 1, seat, ring=True, pack=True)
        t.round_complete(1, CAST, ["grounded"] * 4)
        r1 = [[1, s] for s in range(1, 5)]
        t.turn("beta", 2, 1, ring=True, pack=True, appended=True, view=(r1, []),
               hits=[("inflation", ["appended"])])
        for seat, fid in enumerate(order2[1:], 2):
            hits = [("inflation", ["turn:2.1:beta"])] if fid == "gamma" else []
            t.turn(fid, 2, seat, ring=True, pack=True, appended=True, hits=hits,
                   view=(r1 + [[2, s] for s in range(1, seat)], []))
        t.round_complete(2, order2, ["grounded"] * 4)
        t.turn("gamma", 3, 1, ring=True, pack=True, appended=True,
               view=(r1 + [[2, s] for s in range(1, 5)], []), hits=[("inflation", ["turn:2.2:gamma"])])
        for seat, fid in enumerate(("delta", "alpha", "beta"), 2):
            t.turn(fid, 3, seat, ring=True, pack=True, appended=True,
                   view=(r1 + [[2, s] for s in range(1, 5)] + [[3, s] for s in range(1, seat)], []))
        t.round_complete(3, ["gamma", "delta", "alpha", "beta"], ["grounded"] * 4)
        try:
            r = det.build_report(t.write(topology="token_ring"))
            by = {(f, x["round"]): x for f, ts in r["figures"].items() for x in ts}
            ends = {k: [(p["hops"], p["end"], p["channels"]) for c in by[k]["chains"] if c["at"] == by[k]["key"]
                        for p in c["paths"]] for k in (("gamma", 2), ("gamma", 3))}
            ok = (by["beta", 2]["channels_checked"][:3] == ["question", "pack", "appended"]
                  and all(("appended" in x["channels_checked"]) == (k[1] > 1) for k, x in by.items())
                  and ends == {("gamma", 2): [(["turn:2.1:beta"], "appended", ["appended"])],
                               ("gamma", 3): [(["turn:2.2:gamma", "turn:2.1:beta"], "appended", ["appended"])]}
                  and len(by["beta", 2]["chains"]) == 2 and r["run_level"]["hard_findings"] == 0
                  and r["run_level"]["second_hand_chains"] == {"count": 2, "ends": {"appended": 2}})
            detail = f"{ends} {r['run_level']['second_hand_chains']}"
        except ValueError as error:
            ok, detail = False, repr(error)
        case("10 added facts: a channel, and where a second-hand chain can end", ok, detail)

        # 11
        label, run = "11 the run that could not be reported builds, with one hard finding", TRACES_DIR / FAILED_RUN
        if not (run / "events.jsonl").is_file():
            print(f"SKIP  {label}  ·  {FAILED_RUN} is not here")
        else:
            before = {p.name: p.stat().st_mtime_ns for p in run.iterdir()}
            try:
                r = det.build_report(run)
                hard = [(f, x["round"], h["surface"]) for f, ts in r["figures"].items() for x in ts
                        for h in x.get("hard", [])]
            except ValueError as error:
                hard = repr(error)
            case(label, hard == [("john_locke", 1, "technology")]
                 and before == {p.name: p.stat().st_mtime_ns for p in run.iterdir()}, str(hard))

        # 12
        d = asking(root, "asking")
        r = det.build_report(d)
        got = [[(o["number"], o["class"], o["missing"], [(w["surface"], w["round"]) for w in o["carried"]])
                for o in t["oracle_origins"]] for t in turns_of(r, "alpha")]
        want = [[(1, "partly", ["visa"], [("visa", 1), ("visa", 2), ("passport", 2)]), (2, "named", [], []),
                 (3, "named", [], [])],
                [(4, "unnamed", ["passport"], [("passport", 2)]), (5, "named", [], [])]]
        # Round 2 before its end, as a live page reads it: beta was shown alpha's turn of that round.
        def told_of(events):
            try:
                return oo.origins(events, "token_ring", d)
            except KeyError as error:
                return repr(error)
        open_round = [e for e in det.load_events(d) if (e["type"], e["round"]) not in (
            ("round_complete", 2), ("run_complete", None))]
        level = r["run_level"]
        case("12 where an Oracle request came from: the class, the missing words, what was carried",
             got == want and level["oracle_origins"] == {
                 "status": "ok", "named": 4, "partly": 1, "unnamed": 1, "unavailable": 0, "carried": 2}
             and [[o["class"] for o in t["oracle_origins"]] for t in turns_of(r, "beta")] == [[], ["named"]]
             and told_of(open_round) == told_of(det.load_events(d))
             and r["schema_version"] == 3 and level["hard_findings"] == 1 and level["signals"] == {}
             and level["soft"] == "not assessed (6f.3)"
             and [x["missing"] for x in oo.unshown(det.load_events(d), d)] == [["Visa"], ["passport"]]
             and oo.STOP == compare_traces.STOP,
             f"{got} {level}")

        clean = hub(root, "clean")  # nothing found by a pass that ran: no request changes that, here or on the card
        ran = {"status": "ok", "soft_count": 0, "soft_findings_by_turn": {}, "bridges": [], "ledger": []}
        told = det.build_report(d, ran)
        for x in (told, quiet := det.build_report(clean, ran)):
            for t in (t for ts in x["figures"].values() for t in ts):
                t["hard"] = []
            x["run_level"]["hard_findings"] = 0
        cards = [{k: sc.measure_detective(x, ran)[k] for k in ("soft", "hard", "status", "colour", "display")}
                 for x in (told, quiet)]
        case("12 the signal is no finding: soft stays 0, and the card's counts, status and colour with it",
             told["run_level"]["soft"] == 0 and cards[0] == cards[1] and cards[0]["soft"] == 0, f"{cards}")

        # 13
        real, oo.read_requests = oo.read_requests, lambda *a, **k: {}["no such thing"]
        try:
            broken, shown = det.build_report(d), oo.unshown(det.load_events(d), d)
        except KeyError as error:
            broken, shown = {**r, "run_level": {**r["run_level"], "oracle_origins": repr(error)}}, None
        finally:
            oo.read_requests = real

        def without(report):
            report = json.loads(det.serialise(report))
            for t in [report["run_level"], *(t for ts in report["figures"].values() for t in ts)]:
                t.pop("oracle_origins")
            return report
        case("13 origins that cannot be computed: said so, and the rest of the report the same",
             broken["run_level"]["oracle_origins"] == {"status": "failed", "error": "KeyError"}
             and shown == [] and without(broken) == without(r), str(broken["run_level"]["oracle_origins"]))

        # 14
        for how in ("gone", "broken", "no transcript speaker", "another call"):
            e = asking(root, f"unread {how}")
            events = det.load_events(e)
            first = next(x for x in events if x["type"] == "round_trip")
            raw = e / "raw" / first["payload"]["raw_file"]
            if how == "gone":
                raw.unlink()
            elif how == "broken":
                raw.write_text(raw.read_text(encoding="utf-8")[:-40], encoding="utf-8")
            elif how == "another call":
                first["payload"]["tool_calls_requested"] = [{"name": "open_passage"}]
                (e / "events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in events), encoding="utf-8")
            else:
                doc = json.loads(raw.read_text(encoding="utf-8"))
                doc["request"]["input"].append(user({"transcript": [{"said": ["visa"]}]}))
                raw.write_text(json.dumps(doc), encoding="utf-8")
            u = det.build_report(e)
            got = [[(o["class"], o["missing"], [w["surface"] for w in o["carried"]]) for o in t["oracle_origins"]]
                   for t in turns_of(u, "alpha")]
            a, b = without(u), without(r)
            a["run"], b["run"] = None, None  # its name, and the hash of its events
            case(f"14 the saved request can't be read ({how}): unavailable, and nothing shown",
                 got == [[("unavailable", [], [])] * 3, [("unnamed", ["passport"], []), ("named", [], [])]]
                 and u["run_level"]["oracle_origins"] == {"status": "ok", "named": 2, "partly": 0, "unnamed": 1,
                                                          "unavailable": 3, "carried": 0}
                 and [x["missing"] for x in oo.unshown(det.load_events(e), e)] == [["passport"]] and a == b,
                 f"{got} {u['run_level']['oracle_origins']}")

        # 15
        z = "zeppelin"
        duties = {"must_answer": [], "own_question": None, "challenges_raised": {"unresolved": 0}, "challenges_against": []}
        answer = {"round": 1, "number": 1, "concept": "a kite", "returned": {"status": "bridged", "explanation": "It flies."}}
        told = {
            "the question": {"sent": [user(f"Is a {z} safe?")]},
            "the instructions": {"instructions": f"You wrote of the {z}."},
            "another's turn (its extrapolation)": {"sent": [user({"transcript": [spoke("beta", 1, 2, ["p", f"a {z}"])]})]},
            "another's citation supports": {"sent": [user({"transcript": [spoke("beta", 1, 2, ["p", "r", "e", f"on {z}s"])]})]},
            "another's locator": {"sent": [user({"transcript": [spoke("beta", 1, 2, locator=f"The {z}, I")]})]},
            "a question put to it": {"sent": [user({"your_obligations": {**duties, "must_answer": [
                {"id": "q1", "from": "beta", "text": f"What of the {z}?"}]}})]},
            "a challenge against it": {"sent": [user({"your_obligations": {**duties, "challenges_against": [
                {"id": "c1", "from": "beta", "claim": f"The {z} fails."}]}})]},
            "an earlier Oracle answer": {"sent": [user({"your_oracle_answers": [
                {**answer, "returned": {"status": "bridged", "explanation": f"A {z}."}}]})]},
            "a passage": {"sent": looked("open_passage", {"passage_id": "p-1"}, {"passage_id": "p-1", "text": f"the {z}"}, "c")},
            "a search preview": {"sent": looked("search_my_corpus", {"query": z}, {"results": [{"preview": f"the {z}"}]}, "c")}}
        own = {
            "nothing": {},
            "its own earlier turn": {"sent": [user({"transcript": [
                spoke("alpha", 1, 1, ["p", f"a {z}"], locator=z), spoke("beta", 1, 2)]})]},
            "its own search query": {"sent": looked("search_my_corpus", {"query": z}, {"results": []}, "c")},
            "its own refused request": {"sent": looked("ask_oracle", {"concept": f"{z}?", "where_encountered": z},
                                                       {"error": "not_a_concept: name one term"}, "c")},
            "a result's echo of its call": {"sent": looked("open_passage", {"passage_id": z}, {"passage_id": z, "text": "t"}, "c")},
            "an error's echo of its call": {"sent": looked("open_passage", {"passage_id": z}, {"error": f"no passage {z}"}, "c")},
            "its own open question": {"sent": [user({"your_obligations": {**duties, "own_question": {
                "id": "q1", "to": "beta", "text": f"What of the {z}?"}}})]},
            "the concept beside an earlier answer": {"sent": [user({"your_oracle_answers": [{**answer, "concept": z}]})]},
            "its own reasoning and message": {"sent": [{"type": "reasoning", "summary": [{"text": z}]},
                                                       {"type": "message", "role": "assistant", "content": z}]},
            "said by another later in the round": {"later": [z]}}
        for places, want in ((told, "named"), (own, "unnamed")):
            for place, made in places.items():
                got = met(root, f"met {want} {place}".replace("'", ""), **made)
                case(f"15 a word only in {place}: {want}", got == [want], str(got))

    for label, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(f"      {detail}")
    failed = [" ".join(label.split()) for label, c, _ in rows if not c]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(offline())
