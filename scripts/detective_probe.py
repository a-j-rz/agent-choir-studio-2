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
"""

import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile

from choir import detective as det
from choir.reconcile import METHOD
from core.trace import TRACES_DIR
from scripts import detective as replay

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
