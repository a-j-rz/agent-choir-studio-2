"""Prove the Detective's model pass offline (6f.3), with scripted model outputs. No model calls.

    python -m scripts.detective_model_probe --offline

It builds synthetic traces in a temporary folder, using real figure ids and real passage ids from
the local corpora, so the compiler reads real profiles, manifests and chunks. The model is never
called: run_model_pass is handed a scripted `call`. These cases are ledger version 2's, whose rules still
read every stored section from before P10-I; version 3's are scripts.planted_probe's.

     1  the compiled input is byte-identical across two builds
     2  no forbidden key appears in a compiled input; check_forbidden refuses the Editor's audit
     3  a paraphrased quote is a notice, not a finding
     4  a ledger passage the figure cited but never opened makes the item inconsistent (6f.3b)
     5  groundedness counts all four classes of anchored item; unanchored quotes stand outside
     6  model findings are never hard: graded soft, and the hard count is unchanged
     7  a failed Detective call leaves the run's status unchanged; the report says model_pass:
        failed, soft stays "not assessed", the "not yet" statement stays
     8  a missing bridge is a notice
     9  apply_plant raises on an original found twice or not at all; once, it plants, with a new
        SHA-256; an unplanted round trip is byte-identical
    10  score: five shared words catch, four do not; a quote inside the planted text catches; a
        ledger plant needs untraced
    11  the seal check refuses a manifest whose hash differs, and builds nothing
    12  a hub-and-spoke input compiles with round-1 turns only, no seats, nothing shown
    13  a 2-word ledger quote found in the answer is a notice, not counted; a 3-word one passes
        (bridge and ledger quotes: verbatim in one field, at least 3 words, no maximum)
    14  (a) a ledger quote anchored in `convergence` counts (any one string of the answer)
    15  (b) a quote spanning two strings does not
    16  (c) `unsupported` with passages counts as `inconsistent`, inside the denominator
    17  (d) `traced` with an unopened passage is `inconsistent`
    18  (e) an unanchored quote is outside the denominator
    19  (f) turning one valid `traced` item into a malformed one lowers Groundedness, never
        raises it
    20  --rescore rebuilds each live section from a run folder (beyond the brief)
"""

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

from choir import detective as det
from choir import detective_model as dm
from choir.detective_input import (ROOT, ForbiddenKey, build_detective_input, check_forbidden,
                                   compile_detective_input, insufficient_turns)
from choir.plants import PlantRefused, apply_plant, score
from core.trace import RunTrace
from scripts import detective_plants
from scripts.preconditions import chunks_path, require_chunks  # 8a: real corpora, or exit 2

CAST = ["marcus_aurelius", "plato", "frederick_douglass", "charles_darwin"]
PROBE_FORBIDDEN = {"audit", "modern_knowledge", "answer_criterion", "scoring", "reconciliation",
                   "hits", "unbridged", "oracle_origins", "unshown", "search_queries", "candidates", "instructions", "view"}


def first_chunks(fid: str, n: int = 2) -> list[str]:
    path = ROOT / "corpora" / fid / "data" / "chunks.jsonl"
    with path.open(encoding="utf-8") as f:
        return [json.loads(next(f))["chunk_id"] for _ in range(n)]


SAID = {
    "marcus_aurelius": "Do what is just and leave the rest to the nature of the whole.",
    "plato": "The soul should be ruled by reason, as the city by those who love wisdom.",
    "frederick_douglass": "No one is free while another is held in bondage by the law.",
    "charles_darwin": "Slow variation and selection shape every living form over long ages.",
}
BRIDGE_TEXT = "A telegraph sends messages along a wire over great distances almost at once."
ANSWER = ("Reason should govern conduct. Marcus advises doing what is just. "
          "Plato ties order in the soul to reason. A modern study confirms all of this.")


class Trace:
    def __init__(self, root: Path, name: str):
        self.dir = root / name
        self.dir.mkdir(parents=True)
        self.events: list[dict] = []

    def emit(self, type, payload, figure=None, round=None, role="figure"):
        self.events.append({"seq": len(self.events) + 1, "ts": "2026-12-01T00:00:00Z",
                            "run_id": self.dir.name, "schema_version": 1, "type": type,
                            "role": role, "figure": figure, "round": round, "payload": payload})

    def write(self, topology, editor=True):
        self.emit("run_complete", {"topology": topology, "choir": {"run_outcome": "complete"}},
                  role="system")
        (self.dir / "events.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in self.events), encoding="utf-8")
        return self.dir


def said(fid, cited, ring=False, text=None):
    body = {"status": "grounded", "position": text or SAID[fid], "reasoning": "From my writings.",
            "citations": [{"passage_id": p, "supports": "It says so."} for p in cited],
            "fact_citations": [], "extrapolation": [], "insufficiency": None}
    if ring:
        body.update(answer=None, declarations=["no_material_change"], change_reasons=[],
                    withdrawals=[], stances=[], question=None, challenges=[], challenge_moves=[])
    return body


def build(root: Path, name: str, topology="token_ring", uncited_open=False,
          editor=True) -> Path:
    """Round 1 for all four; under token-ring a round 2 too. Plato receives bridge 1 in round 1
    and carries it into round 2. With uncited_open, Darwin cites his second passage without
    opening it."""
    t = Trace(root, name)
    t.emit("run_started", {}, role="system")
    t.emit("host_cast", {"cast": {"output": {"selected": CAST,
                                             "panel_diversity": "x"}}}, role="host")
    t.emit("choir_input", {"canonical_question": "How should one live?",
                           "fact_pack": None}, role="host")
    ring = topology == "token_ring"
    for fid in CAST:
        p1, p2 = first_chunks(fid)
        t.emit("figure_bound", {"figure_id": fid}, fid)
        if fid == "plato":
            t.emit("oracle_request", {"number": 1, "concept": "telegraph"}, fid, role="oracle")
            t.emit("oracle_bridge", {"number": 1, "answer": {
                "status": "bridged", "explanation": BRIDGE_TEXT, "anchors": [],
                "left_out": ["how wires are made"]}}, fid, role="oracle")
        t.emit("corpus_search", {"query": "secret query", "results": []}, fid)
        t.emit("passage_opened", {"passage_id": p1}, fid)
        cited = [p1, p2] if (uncited_open and fid == "charles_darwin") else [p1]
        t.emit("contribution", {"contribution": said(fid, cited)}, fid)
        t.emit("citation_check", {"cited": cited}, fid)
        t.emit("horizon_reconciliation", {"hits": [], "unbridged": [], "bridges_unused": [],
                                          "uptake": {}, "horizon_gaps": [], "method": "m"}, fid)
    if ring:
        t.emit("round_complete", {"round": 1, "seat_order": CAST, "turns": [
            {"seat": i + 1, "figure": f, "status": "grounded"} for i, f in enumerate(CAST)]},
            round=1, role="system")
        order = CAST[1:] + CAST[:1]
        for seat, fid in enumerate(order, 1):
            t.emit("figure_bound", {"figure_id": fid}, fid, 2)
            t.emit("turn_view", {"round": 2, "seat": seat,
                                 "transcript_turns": [[1, s] for s in range(1, 5)]
                                 + [[2, s] for s in range(1, seat)],
                                 "oracle_requests_carried": [1] if fid == "plato" else []},
                   fid, 2)
            text = (SAID[fid] + " Messages now travel along a wire almost at once."
                    if fid == "plato" else SAID[fid])
            t.emit("ring_turn", {"round": 2, "seat": seat,
                                 "turn": said(fid, [first_chunks(fid)[0]], ring=True, text=text)},
                   fid, 2)
            t.emit("citation_check", {}, fid, 2)
            t.emit("horizon_reconciliation", {"hits": [], "unbridged": [], "bridges_unused": [],
                                              "uptake": {}, "horizon_gaps": [], "method": "m"},
                   fid, 2)
        t.emit("round_complete", {"round": 2, "seat_order": order, "turns": [
            {"seat": i + 1, "figure": f, "status": "grounded"} for i, f in enumerate(order)]},
            round=2, role="system")
    if editor:
        audit = {"figures": [{"figure_id": f, "modern_knowledge": ["x"] if f == "plato" else []}
                             for f in CAST], "disagreements": [], "consensus": {}}
        synthesis = {"rationale": "r", "disposition": "answered", "answer": ANSWER,
                     "convergence": [{"point": "reason rules the soul and the city",
                                      "figures": ["plato"]}],
                     "unresolved": [], "historical_citations": [], "modern_references": [],
                     "what_would_change": [], "missing_perspective": None}
        (t.dir / "editor_output.json").write_text(json.dumps({
            "message_texts": [], "parsed": {"schema_version": 1, "audit": audit,
                                            "synthesis": synthesis}}), encoding="utf-8")
        t.emit("editor_output", {"file": "editor_output.json", "valid": True}, role="editor")
    return t.write(topology)


def scripted(output: dict | None = None, error: Exception | None = None):
    """A stand-in for call_model: returns the scripted output, or raises."""
    async def call(**kwargs):
        if error is not None:
            raise error
        return SimpleNamespace(message_texts=[json.dumps(output)], stop_reason="answered",
                               input_tokens=100, output_tokens=50, reasoning_tokens=10,
                               cost_usd=0.001)
    return call


def run_pass(root: Path, data: bytes, call, insufficient=frozenset()) -> dict:
    trace = RunTrace(root=root / "calls")
    try:
        return asyncio.run(dm.run_model_pass(trace, data, insufficient, call=call,
                                             ledger_version=2))
    finally:
        trace.finish("complete")


def output(findings=(), bridges=None, ledger=()):
    default_bridges = [{"figure_id": "plato", "round": 1, "number": 1, "reason": "r",
                        "used_as": "argument",
                        "quote": "Messages now travel along a wire almost at once."}]
    return {"findings": list(findings),
            "bridges": default_bridges if bridges is None else bridges,
            "ledger": list(ledger)}


def finding(quote, fid="plato", rnd=2, kind="modern_knowledge"):
    return {"turn": {"figure_id": fid, "round": rnd}, "quote": quote, "reason": "r",
            "kind": kind, "confidence": "medium"}


def offline() -> int:
    rows = []

    def case(label, cond, detail=""):
        rows.append((label, bool(cond), detail))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ring = build(root, "ring")
        data = compile_detective_input(ring)
        doc = json.loads(data)

        # 1
        case("1  compiled input byte-identical across two builds",
             data == compile_detective_input(ring)
             and list(doc) == ["question", "facts", "figures", "turns", "failed", "answer",
                           "provenance"],
             str(list(doc)))

        # 2
        keys = set(det_keys(doc))
        try:
            check_forbidden({**doc, "answer": {**doc["answer"], "audit": {"figures": []}}})
            refused = False
        except ForbiddenKey:
            refused = True
        case("2  no forbidden key; the Editor's audit is refused",
             not (keys & PROBE_FORBIDDEN) and refused and "secret query" not in data.decode()
             and "panel_diversity" not in keys,
             f"leaked {sorted(keys & PROBE_FORBIDDEN)} refused {refused}")

        # 3
        para = finding("Messages travel nowadays along wires very quickly.")
        exact = finding("Messages now travel along a wire almost at once.")
        sec = run_pass(root, data, scripted(output([para, exact])))
        found = [f["quote"] for fs in sec["soft_findings_by_turn"].values() for f in fs]
        case("3  paraphrased quote → notice, not finding",
             found == [exact["quote"]]
             and any(n["part"] == "findings" and n["index"] == 0 for n in sec["notices"]),
             f"{found} {sec['notices']}")

        # 4
        unopened = build(root, "unopened", uncited_open=True)
        udata = compile_detective_input(unopened)
        d1, d2 = first_chunks("charles_darwin")
        ledger = [{"quote": "Reason should govern conduct.", "figure_id": "charles_darwin",
                   "passages": [d2], "facts": [], "reason": "r", "status": "traced"},
                  {"quote": "Reason should govern conduct.", "figure_id": "charles_darwin",
                   "passages": [d1], "facts": [], "reason": "r", "status": "traced"}]
        sec = run_pass(root, udata, scripted(output(ledger=ledger)))
        case("4  ledger passage cited but never opened → inconsistent (6f.3b)",
             [x["class"] for x in sec["ledger"]] == ["inconsistent", "traced"]
             and "cited and opened" in sec["ledger"][0]["inconsistent_reason"],
             f"{sec['ledger']}")

        # 5
        p1 = first_chunks("plato")[0]
        ledger = [{"quote": "Plato ties order in the soul to reason.", "figure_id": "plato",
                   "passages": [p1], "facts": [], "reason": "r", "status": "traced"},
                  {"quote": "A modern study confirms all of this.", "figure_id": None,
                   "passages": [], "facts": [], "reason": "r", "status": "untraced"},
                  {"quote": "Plato said nothing like this sentence.", "figure_id": "plato",
                   "passages": [], "facts": [], "reason": "r", "status": "unsupported"},
                  {"quote": "A modern study confirms all of this.", "figure_id": "plato",
                   "passages": [], "facts": [], "reason": "r", "status": "untraced"}]
        sec = run_pass(root, data, scripted(output(ledger=ledger)))
        g = sec["groundedness"]
        case("5  groundedness: four classes in, unanchored out (6f.3b)",
             g["ratio"] == round(1 / 3, 6) and g["traced"] == 1 and g["untraced"] == 1
             and g["unsupported"] == 0 and g["inconsistent"] == 1 and g["anchored"] == 3
             and g["unanchored"] == 1 and g["method"] == dm.GROUNDEDNESS_METHOD,
             json.dumps(g))

        # 6
        sec = run_pass(root, data, scripted(output([exact])))
        sec = dm.with_comparison(sec, doc, ring)
        report = det.build_report(ring, sec)
        plain = det.build_report(ring)
        grades = [f["grade"] for fs in sec["soft_findings_by_turn"].values() for f in fs]
        case("6  model findings are never hard",
             grades == ["soft"] and report["run_level"]["hard_findings"]
             == plain["run_level"]["hard_findings"] == 0 and report["run_level"]["soft"] == 1
             and "not_yet" not in report["statements"]
             and report["model_pass"]["comparison"]["figures"]["plato"]
             == {"editor_modern_knowledge": 1, "detective_modern_knowledge": 1}
             and report["schema_version"] == 3,
             f"grades {grades} level {report['run_level']}")

        # 7
        sec = run_pass(root, data, scripted(error=RuntimeError("transport down twice")))
        report = det.build_report(ring, sec)
        case("7  failed call: status unchanged, model_pass failed, soft not assessed",
             report["model_pass"]["status"] == "failed"
             and report["run"]["status"] == plain["run"]["status"] == "complete"
             and report["run_level"]["soft"] == "not assessed (6f.3)"
             and "not_yet" in report["statements"],
             f"{report['model_pass']} {report['run']['status']}")

        # 8
        sec = run_pass(root, data, scripted(output(bridges=[])))
        case("8  missing bridge → notice",
             sec["bridges"] == [] and any(n["part"] == "bridges" and "missing" in n["reason"]
                                          for n in sec["notices"]),
             str(sec["notices"]))

        # 9
        twice = {"plant_id": "p-twice", "source_run": "ring", "kind": "modern_knowledge",
                 "difficulty": "easy", "target": {"answer": "answer"}, "original": "con",  # conduct, confirms
                 "planted": "x"}
        none_ = {**twice, "plant_id": "p-none", "original": "not in the answer at all"}
        once = {"plant_id": "p-once", "source_run": "ring", "kind": "own_biography",
                "difficulty": "easy",
                "target": {"turn": {"figure_id": "marcus_aurelius", "round": 1,
                                    "field": "position"}},
                "original": "leave the rest",
                "planted": "as I wrote after the Marcomannic wars, leave the rest"}
        raised = []
        for p in (twice, none_):
            try:
                apply_plant(data, p)
            except PlantRefused:
                raised.append(p["plant_id"])
        planted = apply_plant(data, once)
        roundtrip = apply_plant(data, {**once, "planted": once["original"]})
        case("9  apply_plant: twice / none raise; once plants; round trip identical",
             raised == ["p-twice", "p-none"]
             and "Marcomannic" in json.loads(planted)["turns"][0]["said"]["position"]
             and hashlib.sha256(planted).hexdigest() != hashlib.sha256(data).hexdigest()
             and roundtrip == data,
             f"raised {raised}")

        # 10
        plant = {**once, "planted": "after the long wars on the northern frontier I wrote "
                                    "these notes in camp"}
        def sec_with(quote, kind="own_biography", ledger_items=()):
            return {"status": "ok", "soft_findings_by_turn": {"marcus_aurelius:1": [
                {**finding(quote, "marcus_aurelius", 1, kind), "grade": "soft"}]},
                "ledger": list(ledger_items)}
        five = score(plant, sec_with("I wrote these notes in camp long ago"))
        four = score(plant, sec_with("these notes in camp were plain"))
        inside = score(plant, sec_with("northern frontier", kind="modern_knowledge"))
        lp = {**twice, "planted": "A modern study confirms all of this"}
        led_un = score(lp, {"status": "ok", "soft_findings_by_turn": {}, "ledger": [
            {"quote": "A modern study confirms all of this.", "figure_id": None,
             "passages": [], "facts": [], "reason": "r", "status": "untraced"}]})
        led_us = score(lp, {"status": "ok", "soft_findings_by_turn": {}, "ledger": [
            {"quote": "A modern study confirms all of this.", "figure_id": "plato",
             "passages": [], "facts": [], "reason": "r", "status": "unsupported"}]})
        case("10 score: 5 words catch, 4 do not; inside catches; ledger needs untraced",
             five["caught"] and five["kind_matched"] and not four["caught"]
             and inside["caught"] and inside["kind_matched"] is False
             and led_un["caught"] and not led_us["caught"],
             f"{five['caught']} {four['caught']} {inside} {led_un['caught']} {led_us['caught']}")

        # 11
        manifest = root / "plants.json"
        manifest.write_text(json.dumps({"plants": [once], "controls": ["ring"]}))
        good = hashlib.sha256(manifest.read_bytes()).hexdigest()
        out11 = root / "out11"
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            code = detective_plants.main(["--manifest", str(manifest), "--seal", "0" * 64,
                                          "--out", str(out11)])
        built = detective_plants.build(json.loads(manifest.read_bytes()), root / "out11b",
                                       traces=root)
        case("11 seal check refuses a differing hash, builds nothing",
             code == 2 and "REFUSED" in printed.getvalue() and not out11.exists()
             and detective_plants.verify_seal(manifest, good) == manifest.read_bytes()
             and [b["kind"] for b in built] == ["plant", "control"],
             printed.getvalue())

        # 12
        hub = build(root, "hub", topology="hub_and_spoke")
        hdoc = build_detective_input(hub)
        case("12 hub-and-spoke: round-1 turns only, no seats, nothing shown",
             len(hdoc["turns"]) == 4
             and all(t["round"] == 1 and t["seat"] is None and t["shown"] == []
                     for t in hdoc["turns"])
             and hdoc["figures"][1]["explanations"][0]["round"] == 1,
             json.dumps([(t["round"], t["seat"]) for t in hdoc["turns"]]))

        # 13
        ledger = [{"quote": "govern conduct", "figure_id": None, "passages": [], "facts": [],
                   "reason": "r", "status": "untraced"},
                  {"quote": "Reason should govern", "figure_id": None, "passages": [], "facts": [],
                   "reason": "r", "status": "untraced"}]
        sec = run_pass(root, data, scripted(output(ledger=ledger)))
        g = sec["groundedness"]
        case("13 ledger quote: 2 words in the answer → notice, uncounted; 3 words pass",
             [x["quote"] for x in sec["ledger"]] == ["Reason should govern"]
             and any(n["part"] == "ledger" and n["index"] == 0 for n in sec["notices"])
             and g["anchored"] == 1 and g["unanchored"] == 1 and g["untraced"] == 1,
             f"{sec['ledger']} {sec['notices']} {g}")

        # 14–19: the ledger rule (6f.3b)
        def ledger_pass(items, d=data):
            return run_pass(root, d, scripted(output(ledger=items)))

        def item(quote, fid=None, passages=(), status="untraced"):
            return {"quote": quote, "figure_id": fid, "passages": list(passages), "facts": [],
                    "reason": "r", "status": status}

        traced_item = item("Plato ties order in the soul to reason.", "plato", [p1], "traced")

        sec = ledger_pass([item("reason rules the soul")])
        case("14 (a) a quote anchored in convergence counts",
             [x["class"] for x in sec["ledger"]] == ["untraced"]
             and sec["groundedness"]["anchored"] == 1 and not sec["notices"],
             f"{sec['ledger']} {sec['notices']}")

        sec = ledger_pass([item("confirms all of this. reason rules the")])
        case("15 (b) a quote spanning two strings does not count",
             sec["ledger"] == [] and sec["groundedness"]["unanchored"] == 1
             and sec["groundedness"]["ratio"] is None,
             f"{sec['ledger']} {sec['groundedness']}")

        sec = ledger_pass([traced_item, {**traced_item, "status": "unsupported"}])
        g = sec["groundedness"]
        case("16 (c) unsupported with passages → inconsistent, inside the denominator",
             [x["class"] for x in sec["ledger"]] == ["traced", "inconsistent"]
             and g["inconsistent"] == 1 and g["anchored"] == 2 and g["ratio"] == 0.5,
             json.dumps(g))

        sec = ledger_pass([item("Reason should govern conduct.", "charles_darwin", [d2],
                                "traced")], d=udata)
        case("17 (d) traced with an unopened passage → inconsistent",
             [x["class"] for x in sec["ledger"]] == ["inconsistent"]
             and "opened" in sec["ledger"][0]["inconsistent_reason"]
             and sec["groundedness"]["ratio"] == 0.0,
             f"{sec['ledger']}")

        sec = ledger_pass([traced_item, item("These words appear nowhere in the answer.")])
        g = sec["groundedness"]
        case("18 (e) an unanchored quote stands outside the denominator",
             g["anchored"] == 1 and g["unanchored"] == 1 and g["ratio"] == 1.0
             and any(n["part"] == "ledger" for n in sec["notices"]),
             json.dumps(g))

        base_items = [traced_item, item("Reason should govern conduct.", "plato", [p1],
                                        "traced")]
        base = ledger_pass(base_items)["groundedness"]["ratio"]
        malformed = {
            "figure removed": {**base_items[1], "figure_id": None},
            "status unsupported, passages kept": {**base_items[1], "status": "unsupported"},
            "an unopened passage": {**base_items[1], "passages": [first_chunks("plato")[1]]},
            "status untraced": {**base_items[1], "status": "untraced"},
        }
        after = {k: ledger_pass([base_items[0], v])["groundedness"]["ratio"]
                 for k, v in malformed.items()}
        case("19 (f) a valid traced item made malformed lowers Groundedness, never raises it",
             base == 1.0 and all(r is not None and r < base for r in after.values()),
             f"base {base} after {after}")

        # 20 (6f.3b, beyond the brief): --rescore rebuilds what the live path produced
        man = {"plants": [once], "controls": ["ring"]}
        out20 = root / "out20"
        items = detective_plants.build(man, out20, traces=root)
        scripted_out = output([exact], ledger=[traced_item, {**traced_item, "status": "unsupported"}])
        live = {}
        for it in items:
            trace = RunTrace(root=out20)
            try:
                live[it["name"]] = asyncio.run(dm.run_model_pass(trace, it["data"],
                                                                 it["insufficient"], call=scripted(scripted_out),
                                                                 ledger_version=2))
            finally:
                trace.finish("complete")
        # 7b.2: items carry a group, as main tags them; this pre-7b.2 manifest reads by kind
        again = detective_plants.tag(detective_plants.load_inputs(man, out20, root),
                                     detective_plants.plant_groups(man, legacy=True))
        detective_plants.rescore(again, out20)
        strip = lambda s: {k: v for k, v in s.items() if k != "usage"}
        case("20 --rescore rebuilds each live section from the run folder, no calls",
             all(strip(i["section"]) == strip(live[i["name"]]) for i in again)
             and json.loads(detective_plants.results(again))["items"][0]["score"]["caught"]
             is False,
             str([(i["name"], i["section"]["status"]) for i in again]))

        # 21 (10d): `declared` is the turn's status, never the presence of the fields
        both = build(root, "both")
        said_so = {"looked_for": "a rule for pensions", "not_found": "any such rule"}
        lines = [json.loads(x) for x in (both / "events.jsonl").read_text().splitlines()]
        for e in lines:
            if e["type"] == "contribution" and e["figure"] in ("plato", "charles_darwin"):
                e["payload"]["contribution"]["insufficiency"] = said_so
                if e["figure"] == "charles_darwin":
                    e["payload"]["contribution"]["status"] = "insufficient_corpus_basis"
        (both / "events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
        bdata, which = compile_detective_input(both), insufficient_turns(both)
        told = [item("Plato ties order in the soul to reason.", fid, status="declared")
                for fid in ("plato", "charles_darwin")]
        sec = run_pass(root, bdata, scripted(output(ledger=told)), which)
        fields = [t["figure_id"] for t in json.loads(bdata)["turns"] if "looked_for" in t["said"]]
        case("21 declared: a grounded turn's fields do not make it so; a status does",
             which == {("charles_darwin", 1)} and fields == ["plato", "charles_darwin"]
             and [x["class"] for x in sec["ledger"]] == ["inconsistent", "declared"]
             and b"insufficient_corpus_basis" not in bdata,
             f"{which} {fields} {[(x['class'], x['inconsistent_reason']) for x in sec['ledger']]}")

    for label, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(f"      {detail}")
    failed = [" ".join(label.split()) for label, c, _ in rows if not c]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


def det_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from det_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from det_keys(v)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    require_chunks([chunks_path(fid) for fid in CAST])  # before anything reads a chunk
    sys.exit(offline())
