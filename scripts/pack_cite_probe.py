"""Prove 7b.2 stage 1's fact citations offline (Part D). Scripted fakes, no network, no model call.

    python -m scripts.pack_cite_probe --offline [--only N ...]

    1  TEXT_FORMAT without fact_citations fails Contribution's import-time drift assert
    2  the live parsers reject an output missing fact_citations (both kinds); a stored schema 2
       Contribution / schema 3 RingTurn loads with it empty, through load_stored_turn only
    3  citation_check records an unknown F-id, a gap id (G1) cited as a fact, a fact cited with
       no pack; signals only
    4  said_named / said_fields parity with fact supports present, in the position the brief sets
    5  the ring transcript entry carries the fact ids, after citations
    6  reconciliation: a term only the pack carries is attributed to `pack`, not `question`;
       without a pack the output is byte-identical to 4dec1bb's (the recorded fixture)
    7  Editor check 13, hub and ring: a fact the named figure didn't cite; an id not in the pack
    8  the Editor and Detective inputs carry the facts block and per-turn fact ids, and never a
       URL, extract, tier_reason, rejected claim or gap search record; `url` injected into the
       Detective's facts block fails its compile
    9  classify: each of the six classes, and each inconsistent path (one: a figure cited F9,
       which is not in the pack, and the item lists it)
    10 Groundedness: declared in the numerator, pack_only in the denominator only; one pack_only
       with no untraced is not amber on that account
    11 editor_split_probe check 7 reads the 6e fixture, verified by hash
    12 a real 7b.1 arm A trace (a pack, old schema records): the Detective and Editor inputs
       compile, with the facts block and empty fact citations; its report renders under rules v2
    13 a stored Detective output from before 7b.2 (no `facts` on its ledger) reads through
       load_stored_output_texts with facts []; a current one passes byte for byte; a mixed one is
       refused; the live parser still rejects the old one
    14 plant groups (7b.2 stage 2): a manifest without `group` is refused (a pre-7b.2 one reads
       by kind under --rescore only; a mixed one never); one with groups scores three separate
       catch lines; mentions_pack fires on each of its four triggers, and on none of them alone

Cases 7 and 8 run two offline deliberations through scripts.choir_probe's fakes (the Researcher
replayed from its recorded run), with the figures' turns wrapped to cite facts. Case 12 reads the
real trace and its corpora, with no fake installed.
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
import traceback

from choir import detective_input, editor as editor_mod, token_ring
from choir.contribution import Contribution, ContributionInvalid, parse_contribution
from choir.detective_input import ForbiddenKey, all_keys, flatten_said, said_named
from choir.detective_model import DetectiveInvalid, LedgerItem, check_detective_output, \
    classify, groundedness, load_stored_output_texts, parse_detective_output
from choir.figure_turn import citation_check
from choir.reconcile import reconcile
from choir.ring import TurnRecord, said_fields
from choir.ring_turn import RingTurn, RingTurnInvalid, load_stored_turn, parse_ring_turn
from choir.scorecard import RULES_VERSION, build_scorecard, claims_status, measure_claims
from core.trace import TRACES_DIR
from host.records import ChoirInput, HostDecisionRecord
import scripts.choir_probe as probe
from scripts import offline_traces
from scripts.skip import Skip, check_tally, closing, tally, verdict  # 8a: case 12's history

ROOT = Path(__file__).resolve().parent.parent
CONTRIBUTION_SRC = ROOT / "choir" / "contribution.py"
FIXTURE = ROOT / "scripts" / "fixtures" / "reconcile_no_pack_4dec1bb.json"
OLD_RUN = TRACES_DIR / "20261202T182944Z-9624"  # 7b.1 stage 2: hub, live arm A, a pack of F1
PACK_KEYS = {"url", "extract", "tier_reason", "rejected", "corroborated_by", "reasons",
             "references_dropped", "matched_on"}  # a claim's or gap's record, beyond the view
MARCUS, PLATO = "marcus_aurelius", "plato"
check = probe.check
RUNS: dict[str, Path] = {}  # cases 7 and 8 share the two runs


def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def contribution(**over):
    data = {"status": "grounded", "position": "Govern the mind.", "reasoning": "As I wrote.",
            "citations": [{"passage_id": "mar-001", "supports": "the ruling faculty"}],
            "fact_citations": [], "extrapolation": [], "insufficiency": None}
    return {**data, **over}


def ring_turn(**over):
    return {**probe.ring_turn_default(), **over}


def facts(*ids):
    return [{"fact_id": i, "supports": f"what {i} supports"} for i in ids]


# ---------------------------------------------------------------- 1–6: the figure's side

def case_1():
    misses = []
    source = CONTRIBUTION_SRC.read_text(encoding="utf-8")
    anchor = "# The schema and the classes must not drift apart: checked at import.\n"
    check(source.count(anchor) == 1, "the drift-assert anchor is not in contribution.py", misses)

    def load(text):
        exec(compile(text, "contribution_copy", "exec"), {"__name__": "contribution_copy"})

    try:
        load(source)
    except AssertionError:
        misses.append("the unchanged source fails its own drift assert")
    mutant = source.replace(anchor, 'del TEXT_FORMAT["schema"]["properties"]["fact_citations"]\n'
                                    'TEXT_FORMAT["schema"]["required"].remove("fact_citations")\n'
                                    + anchor)
    fired = None
    try:
        load(mutant)
        misses.append("TEXT_FORMAT without fact_citations loaded: no drift assert fired")
    except AssertionError as error:
        lineno = traceback.extract_tb(error.__traceback__)[-1].lineno
        fired = f"line {lineno}: {mutant.splitlines()[lineno - 1].strip()}"
    except Exception as error:  # it failed, but not at a drift assert
        misses.append(f"no drift assert fired; the load failed later with {error!r}")
    return f"fired: {fired}", misses


def case_2():
    misses = []
    for kind, data, parse, invalid in (
            ("contribution", contribution(), parse_contribution, ContributionInvalid),
            ("ring_turn", ring_turn(), parse_ring_turn, RingTurnInvalid)):
        parse([json.dumps(data)])  # the clean output parses
        missing = {k: v for k, v in data.items() if k != "fact_citations"}
        try:
            parse([json.dumps(missing)])
            misses.append(f"{kind}: the live parser accepted an output without fact_citations")
        except invalid:
            pass
        old = {**missing, "schema_version": 2 if kind == "contribution" else 3}
        loaded = load_stored_turn(kind, old)
        check(loaded.fact_citations == [] and loaded.schema_version
              == (3 if kind == "contribution" else 4),
              f"{kind}: a stored old record loaded as {loaded.schema_version} "
              f"{loaded.fact_citations}", misses)
        model = Contribution if kind == "contribution" else RingTurn
        try:
            model.model_validate(old)
            misses.append(f"{kind}: a stored old record loads without load_stored_turn")
        except ValueError:
            pass
        for label, record in (("an old record carrying fact_citations", {**old, "fact_citations":
                                                                          facts("F1")}),
                              ("a current record without fact_citations",
                               {**missing, "schema_version": model.model_fields[
                                   "schema_version"].default})):
            try:
                load_stored_turn(kind, record)
                misses.append(f"{kind}: {label} loaded")
            except ValueError:
                pass
    return "parse_contribution · parse_ring_turn · load_stored_turn", misses


def case_3():
    misses = []
    state = {"opens": [{"passage_id": "mar-001"}], "surfaced_sources": {"mar-001": ["lexical"]},
             "searches": [{"query": "q"}]}
    figure = {"position": {"mar-001": 0}}
    turn = Contribution.model_validate(contribution(fact_citations=facts("F1", "F9", "G1", "F1")))
    with_pack = citation_check(turn, state, figure, 0, ["F1", "F2"])
    check(with_pack["fact_citations"] == ["F1", "F9", "G1"]
          and with_pack["fact_citations_unknown"] == ["F9", "G1"]
          and with_pack["fact_citations_without_pack"] is False,
          f"with a pack: {with_pack}", misses)
    keys = list(with_pack)
    check(keys.index("fact_citations") == keys.index("cited_semantic_only") + 1,
          f"key order {keys}", misses)
    no_pack = citation_check(turn, state, figure, 0, None)
    check(no_pack["fact_citations_without_pack"] is True, f"without a pack: {no_pack}", misses)
    plain = citation_check(Contribution.model_validate(contribution()), state, figure, 0, None)
    check(plain["fact_citations"] == [] and plain["fact_citations_without_pack"] is False,
          f"no facts, no pack: {plain}", misses)
    check({k: v for k, v in with_pack.items() if not k.startswith("fact_")}
          == {k: v for k, v in plain.items() if not k.startswith("fact_")},
          "the passage signals moved", misses)
    return (f"unknown {with_pack['fact_citations_unknown']} · without_pack "
            f"{no_pack['fact_citations_without_pack']}"), misses


def case_4():
    misses = []
    c = Contribution.model_validate(contribution(
        fact_citations=facts("F1") + [{"fact_id": "F2", "supports": "  "}],
        extrapolation=["beyond the passage"]))
    r = RingTurn.model_validate(ring_turn(
        citations=[{"passage_id": "pla-001", "supports": "the passage's claim"}],
        fact_citations=facts("F2")))
    for label, t in (("contribution", c), ("ring turn", r)):
        named, fields = said_named(t), said_fields(t)
        check(flatten_said(named) == fields, f"{label}: parity broken {named} vs {fields}",
              misses)
        keys = list(named)
        check(keys.index("fact_supports") == keys.index("citation_supports") + 1,
              f"{label}: fact_supports at {keys}", misses)
        supports = [x.supports for x in t.citations]
        at = fields.index(supports[-1])
        check(fields[at + 1:at + 1 + len(named["fact_supports"])] == named["fact_supports"],
              f"{label}: fact supports not right after the passages' supports: {fields}", misses)
        check(not [f for f in fields if f in ("F1", "F2")], f"{label}: an id in said", misses)
    check(said_named(c)["fact_supports"] == ["what F1 supports"], "a blank support kept", misses)
    return f"said_named(contribution) keys {list(said_named(c))}", misses


def case_5():
    misses = []
    ring = token_ring._Ring.__new__(token_ring._Ring)  # the method needs names and results only
    ring.names = {PLATO: "Plato"}
    ring.results = {(2, PLATO): {"editor_passages": [{"passage_id": "pla-001", "locator": "1"}],
                                 "oracle_requests": []}}
    turn = RingTurn.model_validate(ring_turn(fact_citations=facts("F2", "F1", "F2")))
    entry = ring.transcript_entry(TurnRecord(2, 1, PLATO, turn))
    keys = list(entry)
    check(entry.get("fact_citations") == ["F2", "F1"], f"fact_citations {entry}", misses)
    check("fact_citations" in keys and keys.index("fact_citations")
          == keys.index("citations") + 1, f"key order {keys}", misses)
    return f"entry keys {keys} · fact_citations {entry.get('fact_citations')}", misses


def case_6():
    misses = []
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    compiled = json.loads((ROOT / "horizons" / "compiled" / f"{fx['horizon']}.json").read_text())
    if compiled["sources_sha256"] != fx["horizon_sources_sha256"]:
        return "-", ["the compiled Horizon is not the one the fixture was recorded on"]
    turn = Contribution.model_validate({**fx["turn"], "fact_citations": []})

    def run(i, view=None):
        return reconcile(turn, i["question"], i["oracle_requests"],
                         [tuple(p) for p in i["opened"]], compiled,
                         transcript=[tuple(t) for t in i["transcript"]],
                         prior_bridges=i["prior_bridges"], fact_pack_view=view)

    for name, case in fx["cases"].items():
        got = dump(run(case["input"]))
        check(got == dump(case["output"]), f"{name}: no-pack output differs from 4dec1bb's",
              misses)
    view = ("F1. Some artificial intelligence tools are sold as a cure for burnout. "
            "Caffeine is in tea as well.")
    out = run(fx["cases"]["hub"]["input"], view)
    by = {h["matched_surface"].lower(): h["channels"] for h in out["hits"]}
    check(by.get("artificial intelligence") == ["pack"], f"pack-only term: {by}", misses)
    check(by.get("caffeine") == ["question", "pack"], f"question and pack: {by}", misses)
    check(by.get("central bank") == [], f"in neither: {by}", misses)
    check("artificial intelligence" not in [h["matched_surface"].lower()
                                            for h in out["unbridged"]],
          "the pack-only term is unbridged", misses)
    return (f"no-pack: {len(fx['cases'])} cases byte-identical · with pack: "
            f"artificial intelligence {by.get('artificial intelligence')}, caffeine "
            f"{by.get('caffeine')}"), misses


# ---------------------------------------------------------------- 7–8: the two runs

def _cite_script(real):
    """figure_script with each final contribution citing CITES[fid] (a fact id may be a gap id)."""
    def script(name, fid, trip):
        out = real(name, fid, trip)
        ids = CITES.get(fid)
        if ids and out and out[0]["type"] == "message":
            body = json.loads(out[0]["content"][0]["text"])
            if isinstance(body, dict) and "fact_citations" in body:
                return [probe.message({**body, "fact_citations": facts(*ids)})]
        return out
    return script


CITES = {MARCUS: ["F1"], PLATO: ["G1"]}  # round 1; every round 2 turn cites F2


async def the_runs():
    if RUNS:
        return RUNS
    real_script, real_ring = probe.figure_script, probe.ring_turn_default
    probe.figure_script = _cite_script(real_script)
    probe.ring_turn_default = lambda: {**real_ring(), "fact_citations": facts("F2")}
    ring = (2, 1, 1, 1, 1)  # total 6: token-ring
    try:
        for label, scenario in (("hub", probe.Scenario(research=True)),
                                ("ring", probe.Scenario(research=True, scores=ring,
                                                        scores_final=ring))):
            events, error, run_dir, summary = await probe.run_case(scenario)
            if summary["status"] != "complete":
                raise RuntimeError(f"{label} run {run_dir.name}: {summary['status']} {error}")
            RUNS[label] = run_dir
    finally:
        probe.figure_script, probe.ring_turn_default = real_script, real_ring
    return RUNS


def trace_events(run_dir):
    return [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]


def run_parts(run_dir):
    events = trace_events(run_dir)
    record = next(e["payload"] for e in events if e["type"] == "host_decision_record")
    sent = json.loads((run_dir / "editor_input.json").read_text(encoding="utf-8"))
    parsed = json.loads((run_dir / "editor_output.json").read_text(encoding="utf-8"))["parsed"]
    return events, record["cast"]["would_reject"], sent, parsed


def with_refs(parsed, refs):
    out = copy.deepcopy(parsed)
    out["synthesis"]["fact_references"] = [{"figure_id": f, "fact_id": x, "used_for": "probe"}
                                           for f, x in refs]
    return out


async def case_7():
    misses = []
    runs = await the_runs()
    variants = {"valid": [(MARCUS, "F1")],
                "not cited": [(PLATO, "F1")],
                "not in the pack": [(PLATO, "G1")]}
    shown = []
    for topology, run_dir in runs.items():
        _, wr, sent, parsed = run_parts(run_dir)
        ids = sent["facts"]["fact_ids"]
        check({"F1", "F2"} <= set(ids) and "G1" not in ids, f"{topology}: fact ids {ids}", misses)
        if topology == "hub":
            baseline = json.loads((run_dir / "baseline.json").read_text())
            degraded = baseline["run_outcome"] == "degraded"

            def checked(p):
                return editor_mod.check_editor_output(editor_mod.EditorOutput.model_validate(p),
                                                      baseline, wr, degraded, ids)
        else:
            ring_facts = editor_mod.ring_check_facts(
                json.loads((run_dir / "ring.json").read_text()), ids)

            def checked(p):
                return editor_mod.check_ring_editor_output(
                    editor_mod.RingEditorOutput.model_validate(p), ring_facts, wr)
            variants["valid, cited in round 2 only"] = [(MARCUS, "F2")]
        check(checked(parsed) == [], f"{topology}: the run's own output fails a check", misses)
        for label, refs in variants.items():
            found = [v for v in checked(with_refs(parsed, refs)) if v.startswith("check 13:")]
            want = {"valid": [], "valid, cited in round 2 only": [],
                    "not cited": [f"check 13: fact reference {PLATO}/F1 is not a fact that "
                                  "figure cited"],
                    "not in the pack": [f"check 13: fact reference {PLATO}/G1 is not a fact in "
                                        "the pack"]}[label]
            check(found == want, f"{topology} {label}: {found}", misses)
            if label.startswith("not"):
                shown.append(f"{topology} {label}: {found[0] if found else None}")
    print("      " + "\n      ".join(shown))
    return " · ".join(p.name for p in runs.values()), misses


def _no_pack_record(text: str, events, misses, label):
    """No forbidden key, and no URL, extract or tier_reason of any recorded claim, accepted or
    rejected, nor a gap's search record."""
    pack = next(e["payload"]["pack"] for e in events if e["type"] == "fact_pack")
    keys = set(all_keys(json.loads(text)))
    check(not keys & PACK_KEYS, f"{label}: pack keys {sorted(keys & PACK_KEYS)}", misses)
    claims = [c for g in pack["gaps"] for c in g["accepted"]] + [
        r["claim"] for g in pack["gaps"] for r in g["rejected"]]
    leaked = [s for c in claims for s in (c["url"], c["extract"], c["tier_reason"])
              if s and s in text]
    check(not leaked, f"{label}: pack text leaked {leaked[:2]}", misses)
    check("http" not in text, f"{label}: a URL", misses)
    return len(claims)


async def case_8():
    misses = []
    runs = await the_runs()
    shown = []
    for topology, run_dir in runs.items():
        events, _, sent, _ = run_parts(run_dir)
        choir = next(e["payload"] for e in events if e["type"] == "choir_input")
        block = {"view_text": choir["fact_pack"]["view_text"],
                 "fact_ids": choir["fact_pack"]["fact_ids"],
                 "appended": None}  # 7c: input schema 3; no intervention in these runs
        text = (run_dir / "editor_input.json").read_text(encoding="utf-8")
        check(list(sent)[:3] == ["schema_version", "question", "facts"] and sent["facts"] == block
              and sent["schema_version"] == 3, f"{topology}: Editor input head {list(sent)}",
              misses)
        if topology == "hub":
            per = {f["figure_id"]: [c["fact_id"] for c in f["contribution"]["fact_citations"]]
                   for f in sent["figures"] if f["outcome"] == "contributed"}
        else:
            per = {}
            for rnd in sent["ring"]["rounds"]:
                for t in rnd["turns"]:
                    if "turn" in t:
                        per.setdefault(t["figure_id"], []).extend(
                            c["fact_id"] for c in t["turn"]["fact_citations"])
        want = {MARCUS: ["F1"], PLATO: ["G1"]} if topology == "hub" else {
            MARCUS: ["F1", "F2"], PLATO: ["G1", "F2"]}
        check({k: per.get(k) for k in want} == want, f"{topology}: Editor fact ids {per}", misses)
        n = _no_pack_record(text, events, misses, f"{topology} Editor input")

        data = detective_input.compile_detective_input(run_dir)
        doc = json.loads(data)
        check(list(doc)[:2] == ["question", "facts"] and doc["facts"] == block
              and doc["provenance"]["schema_version"] == 3, f"{topology}: Detective head", misses)
        cited = {}
        for t in doc["turns"]:
            cited.setdefault(t["figure_id"], []).extend(t["cited_facts"])
            keys = list(t)
            check(keys.index("cited_facts") == keys.index("cited") + 1,
                  f"{topology}: turn keys {keys}", misses)
        check({k: cited.get(k) for k in want} == want, f"{topology}: Detective ids {cited}",
              misses)
        check("fact_references" in doc["answer"], f"{topology}: no fact_references", misses)
        _no_pack_record(data.decode("utf-8"), events, misses, f"{topology} Detective input")

        real = detective_input.trace_facts
        detective_input.trace_facts = lambda ev: {**real(ev), "url": "https://example.org/x"}
        try:
            detective_input.compile_detective_input(run_dir)
            misses.append(f"{topology}: a url in the facts block compiled")
            refused = None
        except ForbiddenKey as error:
            refused = str(error)
        finally:
            detective_input.trace_facts = real
        shown.append(f"{topology}: facts {block['fact_ids']} · Editor {per} · Detective "
                     f"{cited} · {n} pack claims checked absent · url injected → {refused}")
    print("      " + "\n      ".join(shown))
    return " · ".join(p.name for p in runs.values()), misses


# ---------------------------------------------------------------- 9–10: the Detective's ledger

def item(fid, passages=(), facts_=(), status="traced"):
    return LedgerItem(quote="a claim of the answer", figure_id=fid, passages=list(passages),
                      facts=list(facts_), reason="r", status=status)


def case_9():
    misses = []
    cited_and_opened = {MARCUS: {"mar-001"}, PLATO: set()}
    facts_cited = {MARCUS: {"F1", "F9"}, PLATO: set()}  # Marcus cited F9: not in the pack
    declared = {MARCUS: False, PLATO: True}
    ids = ["F1", "F2"]
    expect = [
        ("traced (passage)", item(MARCUS, ["mar-001"]), "traced", None),
        ("traced (fact)", item(MARCUS, facts_=["F1"]), "traced", None),
        ("declared", item(PLATO, status="declared"), "declared", None),
        ("unsupported", item(MARCUS, status="unsupported"), "unsupported", None),
        ("pack_only", item(None, facts_=["F2"], status="pack_only"), "pack_only", None),
        ("untraced", item(None, status="untraced"), "untraced", None),
        ("a figure not in the run", item("charles_darwin", ["cha-001"]), "inconsistent",
         "not a figure in this run"),
        ("a passage not cited and opened", item(MARCUS, ["mar-002"]), "inconsistent",
         "not both cited and opened"),
        ("a fact the figure didn't cite", item(MARCUS, facts_=["F2"]), "inconsistent",
         "facts not cited by"),
        ("a figure's cited fact not in the pack", item(MARCUS, facts_=["F9"]), "inconsistent",
         "fact F9 is not in the pack"),
        ("a pack_only id outside the pack", item(None, facts_=["F9"], status="pack_only"),
         "inconsistent", "fact F9 is not in the pack"),
        ("a passage with no figure", item(None, ["mar-001"], status="untraced"), "inconsistent",
         "passages listed with no figure"),
        ("declared, never declared", item(MARCUS, status="declared"), "inconsistent",
         "never declared"),
        ("status/shape mismatch", item(MARCUS, ["mar-001"], status="untraced"), "inconsistent",
         "the item's shape is traced"),
    ]
    reached = set()
    for label, it, cls, why in expect:
        got, reason = classify(it, cited_and_opened, facts_cited, declared, ids)
        reached.add(got)
        check(got == cls and (why is None and reason is None or why and why in (reason or "")),
              f"{label}: {got} {reason!r}", misses)

    # `declared` as check_detective_output derives it: from the turns' status, given beside the doc.
    doc = {"facts": {"view_text": "v", "fact_ids": ids}, "answer": {"answer": "a claim of the "
                                                                    "answer here"},
           "figures": [{"figure_id": f, "passages_opened": [], "explanations": []}
                       for f in (MARCUS, PLATO)],
           "turns": [{"figure_id": MARCUS, "round": 1, "cited": [], "cited_facts": ["F1"],
                      "said": {"position": "p", "fact_supports": ["s"]}},
                     {"figure_id": PLATO, "round": 1, "cited": [], "cited_facts": [],
                      "said": {"position": "p", "looked_for": "x", "not_found": "y"}}]}
    out = SimpleOut([item(PLATO, status="declared"), item(MARCUS, status="declared"),
                     item(MARCUS, facts_=["F1"])])
    classes = [x["class"] for x in check_detective_output(out, doc, {(PLATO, 1)})["ledger"]]
    check(classes == ["declared", "inconsistent", "traced"], f"from a doc: {classes}", misses)
    check(reached == {"traced", "declared", "unsupported", "pack_only", "untraced",
                      "inconsistent"}, f"reached {reached}", misses)
    return f"{len(expect)} items · classes reached {len(reached)} · from a doc {classes}", misses


class SimpleOut:
    def __init__(self, ledger):
        self.findings, self.bridges, self.ledger = [], [], ledger


def case_10():
    misses = []
    classes = ["traced", "declared", "pack_only", "unsupported"]
    g = groundedness({"ledger": [{"class": c} for c in classes]}, {"answer": {"a": "b"}}, 0)
    check(g["ratio"] == 0.5 and g["declared"] == 1 and g["pack_only"] == 1
          and g["anchored"] == 4, f"groundedness {g}", misses)
    check(claims_status(8, 1, 0, 1, 0, 0) == "green", "one pack_only, no untraced: not green",
          misses)
    check(claims_status(8, 1, 0, 0, 1, 0) == "amber", "one untraced: not amber", misses)
    check(claims_status(4, 4, 1, 0, 0, 0) == "green", "declared is not grounded", misses)
    check(claims_status(4, 0, 0, 4, 0, 0) == "amber", "pack_only counted as grounded", misses)
    ledger = [{"quote": f"q{i}", "figure_id": None, "passages": [], "facts": ["F1"],
               "status": "pack_only", "class": "pack_only"} for i in range(1)]
    counts = {"traced": 8, "declared": 1, "unsupported": 0, "pack_only": 1, "untraced": 0,
              "inconsistent": 0}
    m = measure_claims({"status": "ok", "ledger": ledger,
                        "groundedness": {**counts, "unanchored": 0, "method": "m"}})
    after = [row[0] for row in m["breakdown"]["after"]]
    check(m["status"] == "green" and m["display"] == "9 of 10"
          and m["breakdown"]["columns"][-1] == "Facts" and m["breakdown"]["rows"][0][-1] == "F1"
          and after[:7] == list(counts) + ["anchored (the denominator)"],
          f"measure {m['status']} {m['display']} {after}", misses)
    v1 = measure_claims({"status": "ok", "ledger": [], "groundedness": {
        "traced": 3, "unsupported": 1, "untraced": 0, "inconsistent": 0, "invalid": 0,
        "method": "m"}})
    check(v1["status"] == "amber" and v1["counts"]["declared"] == v1["counts"]["pack_only"] == 0
          and v1["unanchored"] == 0, f"a v1 section: {v1['status']} {v1.get('counts')}", misses)
    return (f"ratio {g['ratio']} · 8,1,0,1,0,0 → {claims_status(8, 1, 0, 1, 0, 0)} · "
            f"8,1,0,0,1,0 → {claims_status(8, 1, 0, 0, 1, 0)} · display {m['display']}"), misses


# ---------------------------------------------------------------- 11–12

async def case_11():
    import scripts.editor_split_probe as esp
    misses = []
    _, clean = await esp.case_7()
    check(clean == [], f"the fixture fails check 7: {clean}", misses)
    real = esp.EDITOR_RING_6E
    with tempfile.TemporaryDirectory() as tmp:
        raw = bytearray(real.read_bytes())
        raw[100] ^= 0x01
        mutant = Path(tmp) / real.name
        mutant.write_bytes(bytes(raw))
        esp.EDITOR_RING_6E = mutant
        try:
            _, dirty = await esp.case_7()
        finally:
            esp.EDITOR_RING_6E = real
    check(bool(dirty) and "SHA-256" in dirty[0], f"a mutated fixture passed: {dirty}", misses)
    return (f"{real.name} {hashlib.sha256(real.read_bytes()).hexdigest()} · one byte flipped → "
            f"{dirty[0][:60] if dirty else None}…"), misses


def case_12():
    misses = []
    run_dir = OLD_RUN
    if not (run_dir / "events.jsonl").exists():  # 8a: a historical run, absent: SKIP, never PASS
        return Skip(f"{run_dir.name} not in traces/"), []
    events = trace_events(run_dir)
    choir = next(e["payload"] for e in events if e["type"] == "choir_input")
    check(choir["schema_version"] == "2" and "fact_ids" not in choir["fact_pack"],
          f"not a 7b.1 choir_input: {choir['schema_version']}", misses)

    # The Detective, schema 2, and schema 1 against the run's own stored input.
    doc = detective_input.build_detective_input(run_dir)
    stored = (run_dir / "detective_input.json").read_bytes()
    upto = json.loads(stored)["provenance"].get("upto_seq")
    v1 = detective_input.compile_detective_input(run_dir, upto, schema=1)
    check(v1 == stored, "schema 1 compile differs from the run's own detective_input.json",
          misses)
    cited = {t["figure_id"]: t["cited_facts"] for t in doc["turns"]}
    check(doc["facts"]["view_text"] == choir["fact_pack"]["view_text"]
          and doc["facts"]["fact_ids"] and all(v == [] for v in cited.values()),
          f"Detective facts {doc['facts']['fact_ids']} cited {cited}", misses)

    # The Editor, schema 2, from the stored records: ChoirInput (its own fields; the event also
    # records pack_block_sha256) gains the fact ids trace_facts derives; editor_passages come
    # back from the stored input's cited_passages.
    block = detective_input.trace_facts(events)
    choir_input = ChoirInput.model_validate({
        "schema_version": "4", "canonical_question": choir["canonical_question"],
        "fact_pack": {**choir["fact_pack"], "fact_ids": block["fact_ids"]}})
    record = HostDecisionRecord.model_validate(
        next(e["payload"] for e in events if e["type"] == "host_decision_record"))
    baseline = json.loads((run_dir / "baseline.json").read_text())
    old = json.loads((run_dir / "editor_input.json").read_text(encoding="utf-8"))
    passages = {f["figure_id"]: [{"passage_id": p["passage_id"], "locator": p["locator"],
                                  "text": p["text"], "neighbours": p["context_neighbours"]}
                                 for p in f.get("cited_passages", [])] for f in old["figures"]}
    names = {f["figure_id"]: f["name"] for f in old["figures"]}
    new = editor_mod.compile_editor_input(choir_input, record, baseline, passages, names)
    contribs = {f["figure_id"]: f["contribution"] for f in new["figures"] if "contribution" in f}
    check(new["facts"] == {**block, "appended": None}  # 7c: input schema 3
          and all(c["fact_citations"] == [] and c["schema_version"] == 3
                  for c in contribs.values()),
          f"Editor facts {new['facts']} contributions {contribs}", misses)
    back = copy.deepcopy(new)  # strip what 7b.2 and 7c added: the rest is the 7b.1 input
    back.pop("facts")
    back["schema_version"] = old["schema_version"]
    for f in back["figures"]:
        if "contribution" in f:
            f["contribution"].pop("fact_citations")
            f["contribution"]["schema_version"] = 2
    check(back == old, "the recompiled Editor input, less 7b.2's additions, is not the stored one",
          misses)

    card = build_scorecard(run_dir)
    claims = next(m for c in card["clusters"] for m in c["measures"] if m["key"] == "claims")
    html = __import__("scripts.run_report", fromlist=["render"]).render(card)
    check(card["rules_version"] == RULES_VERSION == "4" and "weren’t shown the facts from the research" in html,
          f"rules {card['rules_version']}", misses)
    used = json.dumps(card["inputs"])
    check('"input_schema": 1' in used, f"the model pass not verified at schema 1: {used[:200]}",
          misses)
    print(f"      facts block: fact_ids {block['fact_ids']}, view_text "
          f"{len(block['view_text'])} chars, starts {block['view_text'][:60]!r}")
    print(f"      Detective cited_facts per turn: {cited}")
    print(f"      Editor contributions: { {k: v['fact_citations'] for k, v in contribs.items()} }")
    print(f"      Detective schema 1 = stored detective_input.json: {v1 == stored} · Editor less "
          f"7b.2's additions = stored editor_input.json: {back == old}")
    print(f"      report: rules v{card['rules_version']} · claims {claims['status']} "
          f"{claims.get('display')} · {len(html)} bytes of HTML")
    return run_dir.name, misses


def case_13():
    misses = []
    old_item = {"quote": "a claim", "figure_id": None, "passages": [], "reason": "r",
                "status": "untraced"}
    old = json.dumps({"findings": [], "bridges": [], "ledger": [old_item, old_item]})
    current = json.dumps({"findings": [], "bridges": [], "ledger": [{**old_item, "facts": []}]})
    mixed = json.dumps({"findings": [], "bridges": [],
                        "ledger": [old_item, {**old_item, "facts": []}]})
    read = load_stored_output_texts([old, "not json"])
    items = json.loads(read[0])["ledger"]
    check(all(list(x)[:4] == ["quote", "figure_id", "passages", "facts"] and x["facts"] == []
              for x in items) and read[1] == "not json", f"old output read as {read}", misses)
    parse_detective_output([read[0]])  # it parses with the current model
    check(load_stored_output_texts([current]) == [current], "a current output changed", misses)
    try:
        load_stored_output_texts([mixed])
        misses.append("a mixed output was read")
    except ValueError:
        pass
    try:
        parse_detective_output([old])
        misses.append("the live parser accepted an output without facts")
    except DetectiveInvalid:
        pass
    return "old filled · current unchanged · mixed refused · live parser strict", misses


def case_14():
    from scripts import detective_plants as dp
    misses = []

    def plant(pid, kind, group=None, turn=True):
        target = ({"turn": {"figure_id": PLATO, "round": 1, "field": "reasoning"}} if turn
                  else {"answer": "answer"})
        p = {"plant_id": pid, "source_run": "r", "kind": kind, "difficulty": "easy",
             "target": target, "original": "o", "planted": f"o {pid} planted words here now"}
        return p if group is None else {**p, "group": group}

    old = {"plants": [plant("P1", "modern_knowledge"), plant("L1", "ledger", turn=False)]}
    new = {"plants": [plant("N1", "own_biography", "leak"), plant("N2", "modern_knowledge", "leak"),
                      plant("K1", "modern_knowledge", "pack"), plant("M1", "ledger", "ledger",
                                                                     turn=False)]}
    for label, manifest, legacy in (("no group", old, False),
                                    ("mixed, under --rescore", {"plants": old["plants"]
                                                                + new["plants"]}, True),
                                    ("another value", {"plants": [plant("X", "ledger", "packs")]},
                                     False)):
        try:
            dp.plant_groups(manifest, legacy)
            misses.append(f"{label}: not refused")
        except dp.GroupRefused:
            pass
    check(dp.plant_groups(old, legacy=True) == {"P1": "leak", "L1": "ledger"},
          "a pre-7b.2 manifest under --rescore did not read by kind", misses)
    groups = dp.plant_groups(new)

    def finding(kind, quote):
        return {"turn": {"figure_id": PLATO, "round": 1}, "kind": kind, "quote": quote,
                "reason": "r", "confidence": "high"}

    sections = {  # N1 caught, kind matched; N2 missed; K1 caught, kind not matched; M1 caught
        "N1": {"soft_findings_by_turn": {f"{PLATO}:1": [finding("own_biography",
                                                                 "N1 planted words here now")]}},
        "N2": {"soft_findings_by_turn": {}},
        "K1": {"soft_findings_by_turn": {f"{PLATO}:1": [finding("own_biography",
                                                                 "K1 planted words here now")]}},
        "M1": {"soft_findings_by_turn": {}, "ledger": [{"quote": "M1 planted words here now",
                                                        "status": "untraced",
                                                        "class": "untraced"}]}}
    items = dp.tag([{"name": p["plant_id"], "kind": "plant", "plant": p,
                     "section": {"status": "ok", "ledger": [], **sections[p["plant_id"]]}}
                    for p in new["plants"]], groups)
    lines = dp.catch_lines(items)
    got = {g: (lines[g]["caught"], lines[g]["n"], lines[g]["kind_matched"]) for g in lines}
    check(got == {"leak": (1, 2, 1), "ledger": (1, 1, 0), "pack": (1, 1, 0)}
          and set(lines) == set(dp.GROUPS), f"catch lines {got}", misses)

    view = "F1 [tier 1, 2026-01-21] UK CPI inflation was 3.4% in the 12 months to December 2025."
    triggers = {"suppl": "The supplied figure is a guide only",
                "F-id": "As F1 says, prices rose",
                "G-id": "G1 found nothing on the matter",
                "five words of the view": "inflation was 3.4% in the 12 months, so"}
    for want, quote in triggers.items():
        got_t = dp.pack_markers(quote, view)
        check(got_t == [want], f"{want}: fired {got_t} on {quote!r}", misses)
    none = dp.pack_markers("Prices rose by more than wages this year", view)
    check(none == [], f"no trigger: fired {none}", misses)
    return (f"lines {got} · triggers "
            f"{ {k: dp.pack_markers(q, view) for k, q in triggers.items()} }"), misses


# ---------------------------------------------------------------- running

CASES = {1: ("TEXT_FORMAT drift assert covers fact_citations", case_1),
         2: ("live parsers strict; stored records via load_stored_turn", case_2),
         3: ("citation_check: unknown, gap id, no pack", case_3),
         4: ("said_named / said_fields parity with fact supports", case_4),
         5: ("ring transcript entry carries fact ids", case_5),
         6: ("reconcile: `pack` channel; no pack = 4dec1bb", case_6),
         7: ("Editor check 13, hub and ring", case_7),
         8: ("inputs: facts block, fact ids, no pack record", case_8),
         9: ("classify: six classes, every inconsistent path", case_9),
         10: ("Groundedness and the claims status", case_10),
         11: ("editor_split check 7 pinned to the 6e fixture", case_11),
         12: ("a 7b.1 trace: inputs compile, report renders", case_12),
         13: ("stored Detective outputs: load_stored_output_texts", case_13),
         14: ("plant groups, three catch lines, mentions_pack", case_14)}


async def offline(only) -> int:
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # never the real terms
    terms.write_text(f"# probe only\n{probe.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    rows = []
    try:
        for n, (label, fn) in CASES.items():
            if only and n not in only:
                continue
            print(f"--- {n} {label}")
            restore = probe.install_fakes() if n in (7, 8) else (lambda: None)
            try:
                result = fn()
                where, misses = (await result) if asyncio.iscoroutine(result) else result
            except Exception as error:  # a case that crashes is a failing case
                where, misses = None, [f"case raised {error!r}"]
            finally:
                restore()
            rows.append((n, label, where, misses))
    finally:
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    print()
    for n, label, where, misses in rows:
        shown = where.reason if isinstance(where, Skip) else where or "-"
        print(f"{verdict(where, misses)}  {n:<3}{label:<58}{shown}")
        for m in misses:
            print(f"      {m}")
    counts = tally(rows)
    problems = check_tally(rows, counts)  # 8a: a SKIP counted as anything else fails the run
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
