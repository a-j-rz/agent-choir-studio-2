"""The trace-comparison tool's acceptance tests (Phase 11), offline. No model calls.

    python -m scripts.compare_traces_probe --offline [--keep]

It makes its own runs first, through the real deliberation_run (and host_only_run, replay_run) on
choir_probe's fakes and ring_run_probe's ring client, with two_casts_probe's roster of eight so that
two runs of one question can have different casts, in a temporary folder (scripts.offline_traces),
never traces/. Every body carries the API's envelope, so every run is live-style.

    ring_col     token-ring, collegiate; D's round 1 carries a breach term (hard), B's round 2 repeats
                 it (a second-hand chain); B asks C, C challenges A, A concedes to C, D refines
    ring_adv     token-ring, adversarial; B opens two other passages; B challenges C and asks D, C
                 challenges D, D concedes to C
    ring_before  token-ring, collegiate, its stance annotation removed: a run from before the stance
    hub          hub-and-spoke, collegiate, a different four; its fifth figure carries the breach term
    failed       token-ring, collegiate, the Editor refused (a 400): failed, no Detective
    host_ended   the Host answered directly: no canonical question, no cast
    host_only    host_only_run: the Host's decision and nothing after (no stance recorded)
    replay       replay_run of host_only, adversarial: the Host's decision re-emitted
Then six folders that --all must skip: two in flight (run_complete removed and summary.json gone; a
half-written last line), one aborted (run_aborted, summary kept), one ended otherwise (no end event,
summary kept), one with no events, one not live (a raw body without the envelope).

     0  the generated runs ended as scripted
     1  host drift against hand counts; replays left out; a run the Host ended keyed as asked
     2  cast and topology stability against hand counts; R7's table by roster position
     3  retrieval variation against hand counts
     4  leakage distributions against hand counts, per turn, figure and round, and the terms
     5  deliberation against hand counts, per round and per run
     6  groundedness against hand counts, and equal to the scorecard's on every generated run
     7  stance never pooled: every row of 4, 5 and 6 names a stance its every run holds; the check
        itself fails a row made to mix two
     8  "before stance" kept apart from collegiate; a host-only run apart from both
     9  every rate has its n; none under 3; the Markdown says so
    10  in-flight, aborted, otherwise-ended, empty and not-live folders skipped by --all, each named
        for what it is; a named not-live run read
    11  --set takes a file's run ids; the command line writes JSON and Markdown, refuses to write
        inside the traces folder, and changes nothing there
    12  imports: the tool imports the standard library only and writes only in write_outputs; no
        runtime module names it
    13  the tool's copied constants and liveness match their sources

P12-A_01b (S4), on folders written by hand in a second temporary folder (hand counts below), with
two stand-in Horizon profiles so that one figure stands in two traditions:
    14  arms and Host sources; leaks per turn by arm and figure and by arm and tradition (three columns,
        a figure in two traditions in both); the model ladder and H8's rungs; debated against
        openings; position-borne Groundedness; answers both ways; noise (spreads, and the median
        difference only from n 3); solo and openings runs in none of 3 to 6
    15  real offline runs (host-only, both stances, openings, both solos) read: each its arm, joined by
        its Host source, kept out of 3 to 6 and in 7 to 9; the Markdown has sections 7 to 12

P12-A_05 (H6, Decisions S8):
    16  the tool's H6 stems equal the stems retrieval.bm25.analyse gives the terms of
        messages_at_distance.courier_and_signal in the lineage file, and no other sense of that lineage
        has a term with those stems; on folders by hand: Confucius's "letter" and Sun Tzu's "courier" and
        "imperial post" are left out of unbridged_h6, Confucius's "telegram" and his "letter" under two
        lineages are kept, Sun Tzu's "drums" in that lineage alone (other stems) is kept, Plato's
        unbridged hit with the same stems is kept; unbridged counts every hit;
        by tradition too; the left-out hits listed (run, figure, surface); the Markdown says which column
        decides H6 and why
"""

import argparse
import ast
import asyncio
import contextlib
from functools import partial
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import openai

from choir import deliberation, scorecard as sc
from choir.deliberation import deliberation_run, host_only_run, replay_run
from choir.ring_turn import MOVEMENT
import core.llm as llm
from core.runner import relay
import host.cast as host_cast
from core.config import SOLO
from host.records import DIMENSIONS
import scripts.choir_probe as probe
from scripts import compare_traces as ct, offline_traces, run_report as rr
from scripts.offline_traces import run_folder
import scripts.ring_run_probe as rrp
from scripts.skip import check_tally, closing, tally

ROOT = Path(__file__).resolve().parent.parent
EIGHT = [f for f in host_cast.load_roster() if f.corpus == "built"][:8]
IDS = [f.figure_id for f in EIGHT]
FIRST = IDS[:4]
OTHER = [IDS[0], IDS[1], IDS[4], IDS[5]]  # the hub run's four: two shared with FIRST
A, B, C, D = FIRST
PREFIX = {f.figure_id: f"p{i}x" for i, f in enumerate(EIGHT)}
QUOTE = "Govern the mind by judging"  # every clean round 1 position begins so (choir_probe)
RING, HUB = rrp.RING_SCORES, rrp.HUB_SCORES  # totals 5 and 3
EMPTY = {"findings": [], "bridges": [], "ledger": []}
# The fake Editor answers "probe answer": too short to anchor a claim (3 words at least), so the
# probe's client gives its synthesis this answer instead, and every ledger item quotes it.
ANSWER = "Judge what is in your power, and govern the mind by that judgement."
CLAIM = "Judge what is in your power"
BRIEF_N = 3  # the brief's threshold, written here rather than read from the tool under test
RUNTIME = ("core", "choir", "host", "research", "retrieval", "epistemic")
RUNTIME_TEXT = ("frontend", "prompts")


# ---------------------------------------------------------------- the scripts

def cast_reply(selected) -> dict:
    """The Host's cast call: all eight assessed, `selected` chosen, no alternates."""
    near = next(f for f in IDS if f not in selected)
    return {"candidate_assessments": [probe.assess(f) for f in IDS], "selected": list(selected),
            "panel_diversity": "probe", "panel_redundancy": "probe", "panel_tension": "probe",
            "near_misses": [{"figure_id": near, "reason": "probe"}], "alternates": []}


def finding(fid) -> dict:
    return {"turn": {"figure_id": fid, "round": 1}, "quote": QUOTE, "reason": "probe",
            "kind": "modern_knowledge", "confidence": "low"}


def claim(status, fid=None, passage=None) -> dict:
    """A ledger item anchored in the Editor's answer (ANSWER)."""
    return {"quote": CLAIM, "figures": [fid] if fid else [],
            "turns": [{"figure_id": fid, "round": 1}] if status == "traced" else [],
            "passages": [passage] if passage else [], "facts": [], "reason": "probe", "status": status}


def change(kind, ref):
    return [{"kind": kind, "ref": ref, "detail": "probe"}]


def challenge(to):
    return [{"to": to, "claim": "That rule is too narrow for a whole life.", "quote": QUOTE}]


def question(to):
    return {"to": to, "text": "What does governing the mind ask of you each day?", "quote": QUOTE,
            "from_challenge": None}


def said(fid, rnd, declarations, **more):
    return [[probe.message(rrp.turn(fid, rnd, declarations, **more))]]


def ring_col() -> dict:
    """Round 2's seats are B C D A. Built once the roster of eight is installed."""
    return {
        (2, B): said(B, 2, ("new_argument",), question=question(C),
                     position=f"{probe.NAMES[B]} holds that {probe.PACK_TERM} unsettles the mind."),
        (2, C): said(C, 2, ("new_argument",), challenges=challenge(A)),
        (2, D): said(D, 2, ("refined_position",), change_reasons=change("new_corpus_evidence", None)),
        (2, A): said(A, 2, ("changed_position",), change_reasons=change("another_figures_argument", C)),
    }


def ring_adv() -> dict:
    return {
        (2, B): said(B, 2, ("new_argument",), question=question(D), challenges=challenge(C)),
        (2, C): said(C, 2, ("new_argument",), challenges=challenge(D)),
        (2, D): said(D, 2, ("changed_position",), change_reasons=change("another_figures_argument", C)),
    }
DIRECT = {**probe.TRIAGE, "outcome": "answer_directly", "canonical_question": None,
          "answer_criterion": None, "factual_posture": None,
          "direct_answer": "Judge only what is in your power, and let the rest go."}


def with_answer(body: dict) -> dict:
    """The fake Editor's output with its synthesis's answer replaced by ANSWER."""
    out = json.loads(json.dumps(body))
    for item in out["output"]:
        if item["type"] == "message":
            obj = json.loads(item["content"][0]["text"])
            if isinstance(obj, dict) and "synthesis" in obj:
                obj["synthesis"]["answer"] = ANSWER
                item["content"][0]["text"] = json.dumps(obj)
    return out


class Client:
    """Host triage and cast as the run says; ring turns from ring_run_probe's script; the rest
    choir_probe's fakes; every body in the API's envelope."""

    def __init__(self):
        self.triage, self.cast, self.n = None, FIRST, 0

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        if fmt == "host_triage" and self.triage is not None:
            raw = probe.FakeRaw({"output": [probe.message(self.triage)]}, request)
        elif fmt == "host_cast":
            raw = probe.FakeRaw({"output": [probe.message(cast_reply(self.cast))]}, request)
        else:
            raw = await rrp.SCRIPT.create(**request)
            if fmt in ("editor_output", "editor_ring_output"):
                raw = probe.FakeRaw(with_answer(raw._body), request)
        self.n += 1
        return probe.FakeRaw({"object": "response", "id": f"resp_cmp{self.n:05d}", **raw._body},
                             request)


CLIENT = Client()


async def make(label, scenario=None, ring=None, stance="collegiate", triage=None, cast=FIRST,
               detective=EMPTY, work=None) -> Path:
    probe.SCENARIO = scenario or probe.Scenario(scores=RING)
    rrp.SCRIPT.reset(ring)
    CLIENT.triage, CLIENT.cast = triage, cast
    probe.DETECTIVE_OUTPUT = detective
    work = work or partial(deliberation_run, question=probe.QUESTION, arm="D0", stance=stance)
    events = []
    try:
        async for event in relay(work, f"compare_traces_probe: {label}", render=lambda e: e):
            events.append(event)
    except Exception:  # noqa: BLE001 — the failed run fails on purpose; its trace is the point
        pass
    finally:
        CLIENT.triage, CLIENT.cast, probe.DETECTIVE_OUTPUT = None, FIRST, EMPTY
    run_dir = run_folder(events[0].run_id)
    for _ in range(50):
        if (run_dir / "summary.json").exists():
            break
        await asyncio.sleep(0.02)
    return run_dir


def refused():
    return openai.BadRequestError("probe 400", response=probe.httpx2.Response(
        400, request=probe.REQUEST), body=None)


async def generate() -> dict[str, Path]:
    gen = {}
    gen["ring_col"] = await make(
        "ring_col", probe.Scenario(scores=RING, figure={D: "pack_term"}), ring_col(),
        detective={**EMPTY, "findings": [finding(C)], "ledger": [
            claim("traced", A, f"{PREFIX[A]}-001"), claim("unsupported", B), claim("untraced")]})
    gen["ring_adv"] = await make(
        "ring_adv", probe.Scenario(scores=RING, figure={B: "open_two_cite_edge"}), ring_adv(),
        stance="adversarial",
        detective={**EMPTY, "findings": [finding(A), finding(B)], "ledger": [
            claim("traced", A, f"{PREFIX[A]}-001"), claim("traced", B, f"{PREFIX[B]}-003")]})
    gen["ring_before"] = await make("ring_before")
    gen["hub"] = await make(
        "hub", probe.Scenario(scores=HUB, figure={OTHER[2]: "pack_term"}), cast=OTHER,
        detective={**EMPTY, "findings": [finding(OTHER[3])], "ledger": [
            claim("traced", OTHER[0], f"{PREFIX[OTHER[0]]}-001"),
            claim("traced", OTHER[1], f"{PREFIX[OTHER[1]]}-001"), claim("untraced")]})
    gen["failed"] = await make("failed", probe.Scenario(scores=RING, errors={("editor", 1): [refused()]}))
    gen["host_ended"] = await make("host_ended", probe.Scenario(), triage=DIRECT)
    gen["host_only"] = await make("host_only", work=partial(host_only_run, question=probe.QUESTION))
    gen["replay"] = await make("replay", work=partial(replay_run, source_run_id=gen["host_only"].name,
                                                      arm="D0", stance="adversarial"))
    # A run recorded before the stance: its summary as schema 14 wrote it, no `stance` annotation.
    path = gen["ring_before"] / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    del summary["annotations"]["stance"]
    summary["schema_version"] = "14"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return gen


def copies(gen, root: Path) -> dict[str, Path]:
    """In flight: ring_col with run_complete cut and no summary.json; a half-written line too.
    Aborted: ring_col whose last event is run_aborted, its summary kept. Not live: host_ended with one
    raw body stripped of its envelope."""
    out = {}
    flight = root / "20991231T235959Z-f1f1"
    shutil.copytree(gen["ring_col"], flight)
    lines = (flight / "events.jsonl").read_text(encoding="utf-8").splitlines()
    kept = [x for x in lines if json.loads(x)["type"] not in ct.ENDED]
    (flight / "events.jsonl").write_text("\n".join(kept) + "\n", encoding="utf-8")
    (flight / "summary.json").unlink()
    out["in_flight"] = flight
    half = root / "20991231T235959Z-f3f3"
    shutil.copytree(gen["ring_col"], half)
    with (half / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write('{"type": "detective_rep')
    out["half_line"] = half
    gone = root / "20991231T235959Z-f4f4"
    shutil.copytree(gen["ring_col"], gone)
    lines = (gone / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ended = [json.loads(x) for x in lines]
    ended[-1]["type"] = "run_aborted"
    (gone / "events.jsonl").write_text("\n".join(json.dumps(e) for e in ended) + "\n", encoding="utf-8")
    out["aborted"] = gone
    other = root / "20991231T235959Z-f5f5"
    shutil.copytree(gen["ring_col"], other)
    (other / "events.jsonl").write_text("\n".join(json.dumps(e) for e in ended[:-1]) + "\n", encoding="utf-8")
    out["other_end"] = other
    empty = root / "20991231T235959Z-f6f6"
    empty.mkdir()
    (empty / "events.jsonl").write_text("", encoding="utf-8")
    shutil.copy2(gen["ring_col"] / "summary.json", empty / "summary.json")
    out["empty"] = empty
    dead = root / "20991231T235959Z-f2f2"
    shutil.copytree(gen["host_ended"], dead)
    raw = sorted((dead / "raw").glob("*.json"))[0]
    body = json.loads(raw.read_text(encoding="utf-8"))
    body["response"]["object"] = "scripted"
    raw.write_text(json.dumps(body), encoding="utf-8")
    out["not_live"] = dead
    return out


# ---------------------------------------------------------------- reading the document

def find(rows, **where):
    got = [r for r in rows if all(r.get(k) == v for k, v in where.items())]
    return got[0] if len(got) == 1 else None


def rate_of(x):
    return (x["k"], x["n"], x["rate"])


def sha_tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def pooled(doc, stance_of) -> list[str]:
    """Every row of 4, 5 and 6 that does not name a stance, or holds a run of another stance."""
    bad = []

    def row(where, r):
        stance = r.get("stance")
        ids = r.get("runs") if isinstance(r.get("runs"), list) else r.get("run_ids") or [r.get("run_id")]
        if stance is None:
            bad.append(f"{where}: no stance")
        mixed = [i for i in ids if i is not None and stance_of.get(i) != stance]
        if mixed:
            bad.append(f"{where} ({stance}): {mixed}")
    for g in doc["leakage"]:
        row("leakage", g)
        for part in ("per_figure", "per_round", "terms"):
            for r in g[part]:
                row(f"leakage.{part}", r)
    for g in doc["deliberation"]:
        row("deliberation", g)
        for part in ("per_round", "per_run"):
            for r in g[part]:
                row(f"deliberation.{part}", r)
    for g in doc["groundedness"]:
        row("groundedness", g)
        for part in ("by_ledger_version", "per_run"):
            for r in g[part]:
                row(f"groundedness.{part}", r)
    for section in ("leakage", "deliberation", "groundedness"):
        stances = [g["stance"] for g in doc[section]]
        if len(stances) != len(set(stances)):
            bad.append(f"{section}: a stance in two groups")
    return bad


def rates(doc) -> tuple[list[str], int]:
    """(problems, how many rate or spread objects under n 3 were seen)."""
    problems, under = [], 0

    def walk(x, path):
        nonlocal under
        if isinstance(x, dict):
            if {"k", "n", "rate"} <= set(x):
                if x["n"] >= BRIEF_N and x["rate"] != round(x["k"] / x["n"], 6):
                    problems.append(f"{path}: {x}")
                if x["n"] < BRIEF_N:
                    under += 1
                    if x["rate"] is not None or x.get("note") != ct.NO_RATE:
                        problems.append(f"{path}: a rate under n 3: {x}")
            if "median" in x and x.get("n", 0) < BRIEF_N:
                problems.append(f"{path}: a median under n 3: {x}")
            if "values" in x and "n" in x:
                under += 1
                if x["n"] >= BRIEF_N or x.get("note") != ct.NO_RATE:
                    problems.append(f"{path}: values given at n {x['n']}")
            for k, v in x.items():
                walk(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
    walk(doc, "doc")
    return problems, under


def imports_of(path: Path) -> list[tuple[str, int]]:
    """(module, level) for every import in a file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(a.name, 0) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            out.append((node.module or "", node.level))
    return out


WRITES = {"write_text", "write_bytes", "mkdir", "unlink", "rename", "rmdir", "touch",
          "symlink_to", "hardlink_to", "chmod"}


def writes_outside(path: Path, allowed: str) -> list[str]:
    """Every call that can write, outside the function `allowed`: a Path method that writes, or open()
    with a mode other than read."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []

    def visit(node, func):
        for child in ast.iter_child_nodes(node):
            name = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else func
            if isinstance(child, ast.Call):
                f = child.func
                attr = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                mode = next((a.value for a in child.args[1:2] if isinstance(a, ast.Constant)), None)
                mode = next((k.value.value for k in child.keywords if k.arg == "mode"
                             and isinstance(k.value, ast.Constant)), mode)
                writes = attr in WRITES or (attr == "open" and mode not in (None, "r", "rb"))
                if writes and func != allowed:
                    found.append(f"line {child.lineno}: {attr} in {func}")
            visit(child, name)
    visit(tree, "<module>")
    return found


# ---------------------------------------------------------------- the cases

def cases(gen, root: Path, extra: dict[str, Path], case) -> None:
    rid = {name: d.name for name, d in gen.items()}
    runs, skipped = ct.select(root, all_runs=True)
    doc = ct.compare(runs, skipped)
    stance_of = {r["run_id"]: r["stance"] for r in runs}
    canon, asked = (ct.CANONICAL, probe.CANONICAL), (ct.AS_ASKED, probe.QUESTION)

    # 0
    summ = {n: json.loads((d / "summary.json").read_text()) for n, d in gen.items()}
    status = {n: s["status"] for n, s in summ.items()}
    st = {n: (s["annotations"].get("stance") or {}) for n, s in summ.items()}
    case("0  the generated runs ended as scripted",
         status == {**{n: "complete" for n in gen}, "failed": "failed"}
         and st["ring_col"].get("applied") is True and st["ring_adv"].get("chosen") == "adversarial"
         and st["ring_adv"].get("applied") is True and st["hub"].get("reason") == "hub_and_spoke"
         and st["host_ended"].get("reason") == "ended_at_host" and st["host_only"] == {}
         and st["ring_before"] == {} and st["replay"].get("chosen") == "adversarial"
         and st["replay"].get("applied") is True and (gen["failed"] / "ring.json").is_file()
         and not (gen["failed"] / "detective.json").exists(),
         f"{status} {st}")

    # 1
    d = doc["host_drift"]
    g, h = find(d, question_kind=canon[0], question=canon[1]), find(d, question_kind=asked[0], question=asked[1])
    want = sorted(rid[n] for n in ("ring_col", "ring_adv", "ring_before", "hub", "failed", "host_only"))
    dims = {"value_conflict": {"1": 1, "2": 5}, "interpretive_ambiguity": {"0": 1, "2": 5},
            "cross_domain_interaction": {"1": 6}, "challenge_value": {"0": 6},
            "consequence_stakes": {"0": 5, "1": 1}}
    case("1  host drift: one canonical group of six (the replay left out), the Host-ended run as asked",
         len(d) == 2 and g is not None and h is not None and g["n"] == 6 and sorted(g["runs"]) == want
         and g["outcome"]["counts"] == {"proceed": 6} and g["decomposition"]["counts"] == {"single": 6}
         and g["primary_archetype"]["counts"] == {"Personal / Existential": 6}
         and g["secondary_archetypes"]["counts"] == {"(none)": 6}
         and g["governing_total"]["counts"] == {"3": 1, "5": 5}
         and g["topology"]["counts"] == {"hub_and_spoke": 1, "token_ring": 5}
         and {k: v["counts"] for k, v in g["dimensions"].items()} == dims
         and h["n"] == 1 and h["runs"] == [rid["host_ended"]]
         and h["outcome"]["counts"] == {"answer_directly": 1} and h["topology"]["n"] == 0,
         json.dumps(d)[:600])

    # 2
    c = doc["cast_stability"]["by_question"]
    g = find(c, question_kind=canon[0], question=canon[1])
    fig = {f: rate_of(x) for f, x in (g or {}).get("figures", {}).items()}
    want = {IDS[0]: (6, 6, 1.0), IDS[1]: (6, 6, 1.0), IDS[2]: (5, 6, 0.833333), IDS[3]: (5, 6, 0.833333),
            IDS[4]: (1, 6, 0.166667), IDS[5]: (1, 6, 0.166667)}
    r7 = doc["cast_stability"]["roster_position"]
    table = [(x["position"], list(x["figures"]), x["k"], x["n"]) for x in r7["rows"]]
    want_r7 = [(p + 1, [IDS[p]], k, 6) for p, k in enumerate((6, 6, 5, 5, 1, 1, 0, 0))]
    case("2  cast: counts of six, Jaccard 15 pairs (1/3 to 1), topology 5 of 6; R7 by position",
         len(c) == 1 and g is not None and fig == want
         and g["jaccard"] == {"n": 15, "min": 0.333333, "median": 1.0, "max": 1.0}
         and rate_of(g["topology_agreement"]) == (5, 6, 0.833333)
         and r7["runs"] == 6 and r7["roster_sizes"] == {8: 6} and table == want_r7,
         f"{fig} {g and g['jaccard']} {table}")

    # 3
    rt = doc["retrieval"]
    row = {f: find(rt, question_kind=canon[0], question=canon[1], figure=f) for f in IDS[:6]}
    got = {f: None if x is None else (x["n"], x["opened_union"], x["opened_in_every_run"],
                                      rate_of(x["cited_of_opened"]), x["jaccard"])
           for f, x in row.items()}
    all_one = {"n": 15, "min": 1.0, "median": 1.0, "max": 1.0}
    ten_one = {"n": 10, "min": 1.0, "median": 1.0, "max": 1.0}
    want = {IDS[0]: (6, 1, 1, (6, 6, 1.0), all_one),
            IDS[1]: (6, 3, 0, (6, 7, 0.857143), {"n": 15, "min": 0.0, "median": 1.0, "max": 1.0}),
            IDS[2]: (5, 1, 1, (5, 5, 1.0), ten_one), IDS[3]: (5, 1, 1, (5, 5, 1.0), ten_one),
            IDS[4]: (1, 1, 1, (1, 1, None), {"n": 0, "values": [], "note": ct.NO_RATE}),
            IDS[5]: (1, 1, 1, (1, 1, None), {"n": 0, "values": [], "note": ct.NO_RATE})}
    adv = next(p for p in row[IDS[1]]["per_run"] if p["run_id"] == rid["ring_adv"]) if row[IDS[1]] else {}
    case("3  retrieval: opened, union, in every run, Jaccard and cited of opened, per figure",
         len(rt) == 6 and got == want and adv.get("opened") == 2 and adv.get("cited_and_opened") == 1,
         f"{got}")

    # 4
    lk = {g["stance"]: g for g in doc["leakage"]}
    col, ad = lk.get("collegiate", {}), lk.get("adversarial", {})

    def turnwise(g):
        return {f: (x["n"], x["total"], x["turns_with_any"]["k"]) for f, x in g.get("per_turn", {}).items()}

    def rounds(g):
        return {(x["topology"], x["round"]): (x["turns"], x["hard"]["total"], x["hard"]["n_turns"],
                                              x["soft"]["total"], x["chains"]["total"],
                                              x["unbridged"]["total"], x["unbridged"]["n_turns"])
                for x in g.get("per_round", [])}

    def figures(g):
        return {x["figure"]: (x["turns"], x["hard"]["total"], x["soft"]["total"], x["chains"]["total"],
                              x["unbridged"]["total"]) for x in g.get("per_figure", [])}
    terms = [(t["hard"], t["surfaces"], sorted(t["runs"])) for t in col.get("terms", [])]
    case("4  leakage: per turn, round and figure by stance; the terms behind the hard findings",
         set(lk) == {"collegiate", "adversarial", ct.BEFORE_STANCE, ct.NO_STANCE}
         and (col.get("runs"), col.get("runs_with_detective"), col.get("runs_with_model_pass"),
              col.get("turns")) == (4, 2, 2, 24)
         and turnwise(col) == {"hard": (16, 2, 2), "soft": (16, 2, 2), "chains": (16, 1, 1),
                               "unbridged": (24, 2, 2)}
         and rounds(col) == {("hub_and_spoke", 1): (4, 1, 4, 1, 0, 1, 4),
                             ("token_ring", 1): (8, 1, 4, 1, 0, 1, 8),
                             ("token_ring", 2): (8, 0, 4, 0, 1, 0, 8),
                             ("token_ring", 3): (4, 0, 4, 0, 0, 0, 4)}
         and figures(col) == {A: (6, 0, 0, 0, 0), B: (6, 0, 0, 1, 0), C: (5, 0, 1, 0, 0),
                              D: (5, 1, 0, 0, 1), IDS[4]: (1, 1, 0, 0, 1), IDS[5]: (1, 0, 1, 0, 0)}
         and terms == [(2, [probe.PACK_TERM], sorted([rid["ring_col"], rid["hub"]]))]
         and (ad.get("runs"), ad.get("turns")) == (2, 20)
         and turnwise(ad) == {"hard": (20, 0, 0), "soft": (20, 2, 2), "chains": (20, 0, 0),
                              "unbridged": (20, 0, 0)}
         and lk[ct.BEFORE_STANCE]["turns"] == 8 and lk[ct.NO_STANCE]["turns"] == 0,
         f"col {turnwise(col)} {rounds(col)} {figures(col)} {terms} · adv {turnwise(ad)}")

    # 5
    dl = {g["stance"]: g for g in doc["deliberation"]}

    def per_round(s):
        return {x["round"]: (len(x["runs"]), x["turns"], x["questions"]["k"], x["challenges"]["k"],
                             x["changes"]["k"], x["concessions"]["k"]) for x in dl.get(s, {}).get("per_round", [])}

    def per_run(s):
        return {x["run_id"]: (x["rounds"], x["turns"], x["questions"], x["challenges"], x["changes"],
                              x["concessions"]) for x in dl.get(s, {}).get("per_run", [])}
    case("5  deliberation: questions, challenges, changes and concessions per round and run, by stance",
         set(dl) == {"collegiate", "adversarial", ct.BEFORE_STANCE}
         and per_round("collegiate") == {1: (2, 8, 0, 0, 0, 0), 2: (2, 8, 1, 1, 2, 1), 3: (1, 4, 0, 0, 0, 0)}
         and per_round("adversarial") == {1: (2, 8, 0, 0, 0, 0), 2: (2, 8, 1, 2, 1, 1), 3: (1, 4, 0, 0, 0, 0)}
         and per_round(ct.BEFORE_STANCE) == {1: (1, 4, 0, 0, 0, 0), 2: (1, 4, 0, 0, 0, 0)}
         and per_run("collegiate") == {rid["ring_col"]: (3, 12, 1, 1, 2, 1), rid["failed"]: (2, 8, 0, 0, 0, 0)}
         and per_run("adversarial") == {rid["ring_adv"]: (3, 12, 1, 2, 1, 1), rid["replay"]: (2, 8, 0, 0, 0, 0)},
         f"{per_round('collegiate')} {per_round('adversarial')} {per_run('collegiate')} {per_run('adversarial')}")

    # 6
    gd = {g["stance"]: g for g in doc["groundedness"]}
    ratios = {r["run_id"]: r["groundedness"]["ratio"] for r in runs}
    want = {rid["ring_col"]: 0.333333, rid["ring_adv"]: 1.0, rid["hub"]: 0.666667}
    card = {}
    for name, dr in gen.items():
        m = next(m for cl in sc.build_scorecard(dr)["clusters"] for m in cl["measures"] if m["key"] == "claims")
        card[rid[name]] = m["value"] if m["status"] != "not_assessed" else None
    col_v = (gd.get("collegiate", {}).get("by_ledger_version") or [{}])[0]
    case("6  groundedness: hand counts by stance and ledger version; equal to the scorecard's, run by run",
         {k: v for k, v in ratios.items() if v is not None} == want and ratios == card
         and col_v.get("ledger_version") == 4 and col_v.get("ratio") == {
             "n": 2, "values": [0.333333, 0.666667], "note": ct.NO_RATE}
         and {c: x["total"] for c, x in col_v.get("classes", {}).items()} == {
             "traced": 3, "declared": 0, "unsupported": 1, "pack_only": 0, "untraced": 2, "inconsistent": 0}
         and gd["collegiate"]["not_assessed"] == {"no Detective report": 2}
         and gd["adversarial"]["not_assessed"] == {"no claim in the denominator": 1}
         and gd[ct.NO_STANCE]["not_assessed"] == {"no Detective report": 1},
         f"{ratios} card {card} {col_v}")

    # 7
    bad = pooled(doc, stance_of)
    mixed = json.loads(json.dumps(doc))
    victim = next(g for g in mixed["leakage"] if g["stance"] == "collegiate")["per_figure"][0]
    victim["runs"].append(rid["ring_adv"])
    case("7  stance never pooled: every row names its stance; a row made to mix two is caught",
         not bad and pooled(mixed, stance_of) != [], f"{bad[:4]}")

    # 8
    case("8  'before stance' apart from collegiate; the host-only run apart from both",
         stance_of.get(rid["ring_before"]) == ct.BEFORE_STANCE
         and stance_of.get(rid["host_only"]) == ct.NO_STANCE
         and rid["ring_before"] not in lk["collegiate"]["run_ids"]
         and lk[ct.BEFORE_STANCE]["run_ids"] == [rid["ring_before"]]
         and doc["runs"]["by_stance"] == {"adversarial": 2, ct.BEFORE_STANCE: 1, "collegiate": 4,
                                          ct.NO_STANCE: 1},
         f"{doc['runs']['by_stance']}")

    # 9
    problems, under = rates(doc)
    md = ct.markdown(doc)
    case("9  every rate has its n; none under 3, and the Markdown says so",
         not problems and under >= 5 and "(n < 3)" in md and "(no rate)" in md,
         f"{problems[:4]} under {under}")

    # 10
    named, named_skipped = ct.select(root, [extra["not_live"].name, extra["in_flight"].name,
                                            extra["half_line"].name])
    case("10 in-flight, aborted, otherwise-ended, empty and not-live folders skipped by --all, each named "
         "for what it is; a named not-live run is read",
         len(runs) == 8 and skipped == {
             "in flight (no run_complete or run_failed)": [extra["in_flight"].name],
             "in flight (a line does not parse)": [extra["half_line"].name],
             "aborted": [extra["aborted"].name],
             "ended without run_complete or run_failed": [extra["other_end"].name],
             "no events": [extra["empty"].name], "not live": [extra["not_live"].name]}
         and [r["run_id"] for r in named] == [extra["not_live"].name]
         and named_skipped == {"in flight (no run_complete or run_failed)": [extra["in_flight"].name],
                               "in flight (a line does not parse)": [extra["half_line"].name]},
         f"{skipped} · named {[r['run_id'] for r in named]} {named_skipped}")

    # 11
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        set_file = tmp / "set.json"
        set_file.write_text(json.dumps({"1": {"collegiate": rid["ring_col"], "adversarial": rid["replay"]},
                                        "2": {"collegiate": rid["ring_before"], "adversarial": None}}))
        before = sha_tree(root)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ct.main(["--all", "--json", str(tmp / "c.json"), "--md", str(tmp / "c.md")], root=root)
            set_code = ct.main(["--set", str(set_file), "--json", str(tmp / "s.json")], root=root)
            refused = ct.main(["--all", "--json", str(root / "inside.json")], root=root)
        after = sha_tree(root)
        written = json.loads((tmp / "c.json").read_text()) if code == 0 else None
        set_doc = json.loads((tmp / "s.json").read_text()) if set_code == 0 else None
        case("11 --set reads a file's ids; JSON and Markdown written; refused inside traces/; "
             "traces/ unchanged",
             code == 0 and set_code == 0 and refused == 2 and before == after
             and not (root / "inside.json").exists()
             and written == json.loads(json.dumps(doc, sort_keys=True))
             and (tmp / "c.md").read_text() == md
             and set_doc["runs"]["ids"] == [rid["ring_col"], rid["replay"], rid["ring_before"]]
             and ct.set_ids(set_file) == [rid["ring_col"], rid["replay"], rid["ring_before"]],
             f"exit {code} {set_code} {refused} · unchanged {before == after} · {out.getvalue()[-300:]}")

    # 12
    tool = ROOT / "scripts" / "compare_traces.py"
    mods = imports_of(tool)
    foreign = [m for m, level in mods if level or m.split(".")[0] not in sys.stdlib_module_names]
    naming = [str(p.relative_to(ROOT)) for pkg in RUNTIME for p in sorted((ROOT / pkg).rglob("*.py"))
              if any("compare_traces" in m for m, _ in imports_of(p))
              or "compare_traces" in p.read_text(encoding="utf-8")]
    naming += [str(p.relative_to(ROOT)) for p in [ROOT / "app.py"]
               if "compare_traces" in p.read_text(encoding="utf-8")]
    naming += [str(p.relative_to(ROOT)) for d in RUNTIME_TEXT for p in sorted((ROOT / d).rglob("*"))
               if p.is_file() and "compare_traces" in p.read_text(encoding="utf-8", errors="replace")]
    stray = writes_outside(tool, "write_outputs")
    case("12 imports: the standard library only, writes only in write_outputs; no runtime file names it",
         mods and not foreign and not naming and not stray,
         f"foreign {foreign} · named in {naming} · writes {stray}")

    # 13
    live_same = all(ct.live(dr, ct.load_events(dr)) == (rr.liveness(dr) == "live")
                    for dr in [*gen.values(), extra["not_live"]])
    case("13 copied constants and liveness match their sources",
         list(ct.DIMENSIONS) == list(DIMENSIONS) and tuple(ct.MOVEMENT) == tuple(MOVEMENT)
         and tuple(ct.CLAIM_CLASSES) == tuple(sc.CLAIM_CLASSES) and tuple(ct.BESIDE) == tuple(sc.BESIDE)
         and ct.SOLO_MODELS == {cfg.model: name for name, cfg in SOLO.items()}
         and live_same and not ct.live(extra["not_live"], ct.load_events(extra["not_live"])),
         f"live_same {live_same}")


# ---------------------------------------------------------------- P12-A_01b (S4): folders by hand

H = "20261223T000000Z-0000000a"  # the Host source every hand run names
FX, FY = "fig_x", "fig_y"  # fig_x stands in two traditions (t_one, t_two), fig_y in one (t_one)
Q12 = "What should a careful neighbour do about the shared well?"
# (figure, round) → (hard, soft, unbridged), per run; written out, never computed
LEAKS = {
    "col1": {(FX, 1): (1, 0, 2), (FY, 1): (0, 1, 0), (FX, 2): (0, 0, 1), (FY, 2): (2, 1, 0)},
    "col2": {(FX, 1): (0, 0, 0), (FY, 1): (0, 0, 0), (FX, 2): (1, 1, 1), (FY, 2): (0, 0, 0)},
    "col3": {(FX, 1): (1, 1, 1), (FY, 1): (0, 0, 0), (FX, 2): (0, 0, 0), (FY, 2): (0, 0, 3)},
    "adv1": {(FX, 1): (0, 1, 0), (FY, 1): (1, 0, 0), (FX, 2): (2, 0, 1), (FY, 2): (0, 0, 0),
             (FX, 3): (1, 1, 1), (FY, 3): (0, 2, 0)},
    "adv2": {(FX, 1): (0, 0, 0), (FY, 1): (0, 0, 0), (FX, 2): (0, 0, 0), (FY, 2): (0, 0, 0),
             (FX, 3): (3, 0, 0), (FY, 3): (0, 0, 0)},
    "adv3": {(FX, 1): (1, 0, 0), (FY, 1): (0, 0, 0), (FX, 2): (0, 0, 0), (FY, 2): (0, 0, 0),
             (FX, 3): (0, 0, 0), (FY, 3): (0, 0, 0)},
    "open1": {(FX, 1): (0, 1, 0), (FY, 1): (1, 0, 0)},
    "terra": {(FX, 1): (2, 0, 1), (FY, 1): (0, 0, 0)},
    "astra": {(FX, 1): (0, 0, 0), (FY, 1): (1, 1, 1)},
}
CLASSES = {  # the ledger's classes (version 4) per run: Groundedness is traced + declared over six
    "col1": {"traced": 1, "untraced": 1}, "col2": {"traced": 3, "untraced": 1},
    "col3": {"traced": 1, "untraced": 3}, "adv1": {"traced": 3, "declared": 1, "unsupported": 2},
    "adv2": {"traced": 1}, "adv3": {"untraced": 2}, "open1": {"traced": 2, "untraced": 2},
    "terra": {}, "astra": {}}
SAID = {(FX, 1): ("Judgement governs the mind and its restless motions.", None),
        (FY, 2): ("Duty first.", "the claim about markets stands unanswered")}
LEDGER_ADV1 = [  # H1's hand assignment, by content stems shared
    {"quote": "judgement governs the restless mind", "class": "traced",
     "turns": [{"figure_id": FX, "round": 1}]},  # position 4, exchange 0: position-borne
    {"quote": "the challenge about markets stands", "class": "unsupported",
     "turns": [{"figure_id": FY, "round": 2}]},  # position 0, exchange 2: exchange-borne
    {"quote": "no turn is listed for this one", "class": "declared", "turns": []},  # none listed
    {"quote": "judgement governs the restless mind", "class": "pack_only",
     "turns": [{"figure_id": FX, "round": 1}]},  # not a class H1 assigns
    {"quote": "duty and markets", "class": "inconsistent",
     "turns": [{"figure_id": FY, "round": 2}]},  # 1 and 1: a tie, position-borne
]


def answer_turn(seat, fid, qid, unmatched):
    return {"seat": seat, "figure_id": fid, "outcome": "contributed",
            "turn": {"position": "p", "declarations": ["no_material_change"],
                     "answer": None if qid is None else {"question_id": qid, "text": "an answer"}},
            "notices": [{"kind": "answer_unmatched", "figure": fid, "ref": qid, "reason": "probe"}]
            if unmatched else []}


RING_ADV1 = {  # matched 1; unmatched 4, of which meant to answer 1 (q2.3 and q3.1, both still owed to fig_y)
    "topology": "token_ring",
    "registry": {"questions": [
        {"id": "q2.1", "asker": FX, "to": FY, "text": "?", "at": [2, 1], "state": "answered"},
        {"id": "q2.3", "asker": "fig_z", "to": FY, "text": "?", "at": [2, 3], "state": "outstanding"},
        {"id": "q3.1", "asker": FX, "to": FY, "text": "?", "at": [3, 1], "state": "outstanding"}],
        "challenges": []},
    "rounds": [{"round": 1, "turns": []},
               {"round": 2, "turns": [answer_turn(1, FX, None, False), answer_turn(2, FY, "q9.9", True),
                                      answer_turn(3, "fig_z", None, False)]},
               {"round": 3, "turns": [answer_turn(1, FX, "q2.1", True),  # not its question: not meant
                                      answer_turn(2, FY, "q2.1", False)]},  # matched: q2.1 answered
               # synthetic later rounds: two ids, one already answered (not meant); two, both owed (meant)
               {"round": 4, "turns": [answer_turn(2, FY, "q2.1 and q2.3", True)]},
               {"round": 5, "turns": [answer_turn(2, FY, "q2.3, q3.1", True)]}]}


def hand_run(root: Path, name: str, rid: str, notes: dict) -> None:
    """One finished folder: the Host's record, a turn per LEAKS key, the Detective's report."""
    folder = root / rid
    folder.mkdir(parents=True)
    events = [{"type": "run_started", "payload": {}}]
    if name != "host":
        events.append({"type": "host_replayed", "payload": {"source_run_id": H}})
    events.append({"type": "host_decision_record", "payload": {
        "original_question": Q12, "triage": {"outcome": "proceed", "canonical_question": Q12},
        "scoring": {"topology": "token_ring", "governing_total": 6, "governing_unit": 0},
        "cast": {"output": {"selected": [FX, FY]}}}})
    report = {"figures": {}, "model_pass": {"status": "ok", "ledger_version": 4,
                                            "soft_findings_by_turn": {}, "ledger": [],
                                            "groundedness": {}}}
    if name != "host":
        events.append({"type": "dossier_arm", "payload": {"arm": "D0", "dossiers": {}}})
    for (fid, rnd), (hard, soft, unbridged) in LEAKS.get(name, {}).items():
        position, exchange = SAID.get((fid, rnd), ("A plain position.", None))
        r = None if rnd == 1 else rnd
        events.append({"type": "figure_bound", "figure": fid, "round": r, "payload": {}})
        if rnd == 1:
            events.append({"type": "contribution", "figure": fid, "round": None,
                           "payload": {"contribution": {"position": position, "reasoning": ""}}})
        else:
            events.append({"type": "ring_turn", "figure": fid, "round": r, "payload": {
                "round": rnd, "turn": {"position": position, "reasoning": "",
                                       "challenges": [{"claim": exchange}] if exchange else []}}})
        events.append({"type": "horizon_reconciliation", "figure": fid, "round": r,
                       "payload": {"unbridged": [{}] * unbridged}})
        report["figures"].setdefault(fid, []).append(
            {"status": "contributed", "round": r, "key": f"turn:{rnd}.1:{fid}",
             "hard": [{"term": "t", "surface": "s"}] * hard, "chains": []})
        if soft:
            report["model_pass"]["soft_findings_by_turn"][f"{fid}:{rnd}"] = [{}] * soft
    classes = CLASSES.get(name, {})
    report["model_pass"]["groundedness"] = {c: classes.get(c, 0) for c in ct.CLAIM_CLASSES}
    report["model_pass"]["ledger"] = LEDGER_ADV1 if name == "adv1" else []
    events.append({"type": "run_complete", "payload": {"topology": notes.get("topology")}})
    (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    (folder / "summary.json").write_text(json.dumps({"schema_version": "17", "annotations": notes}))
    if name != "host":
        (folder / "detective.json").write_text(json.dumps(report))
    if name == "adv1":
        (folder / "ring.json").write_text(json.dumps(RING_ADV1))


def hand_runs(root: Path) -> dict[str, str]:
    ids, n = {}, 0
    for name in ("host", "col1", "col2", "col3", "adv1", "adv2", "adv3", "open1", "terra", "astra"):
        n += 1
        rid = H if name == "host" else f"20261223T0000{n:02d}Z-{n:08x}"
        ids[name] = rid
        stance = {"chosen": "collegiate" if name.startswith("col") else "adversarial", "applied": True}
        notes = ({"topology": "token_ring"} if name == "host" else
                 {"topology": "token_ring", "stance": stance} if name[:3] in ("col", "adv") else
                 {"topology": "openings", "openings_of": ids["adv1"],
                  "stance": {"chosen": None, "applied": False, "reason": "openings"}}
                 if name == "open1" else
                 {"topology": "solo", "solo": {"model": {"terra": "gpt-6.1-terra",
                                                         "astra": "gpt-6.3-astra"}[name],
                                               "reasoning_effort": "low"},
                  "stance": {"chosen": None, "applied": False, "reason": "solo"}})
        hand_run(root, name, rid, notes)
    return ids


def hand_case(case) -> None:
    """Case 14: every new measure against the hand counts above."""
    folder = Path(tempfile.mkdtemp(prefix="cmp-hand-"))
    profiles = folder / "profiles"
    profiles.mkdir()
    for fid, ts in ((FX, ["t_one", "t_two"]), (FY, ["t_one"])):
        (profiles / f"{fid}.json").write_text(json.dumps({"traditions": [{"tradition": t} for t in ts]}))
    saved = ct.PROFILES, dict(ct._TRADITIONS)
    ct.PROFILES = profiles
    ct._TRADITIONS.clear()
    try:
        root = folder / "traces"
        ids = hand_runs(root)
        runs, _ = ct.select(root, list(ids.values()))
        doc = ct.compare(runs, {})
        md = ct.markdown(doc)
    finally:
        ct.PROFILES = saved[0]
        ct._TRADITIONS.clear()
        ct._TRADITIONS.update(saved[1])
        shutil.rmtree(folder)
    misses = []

    def want(cond, msg):
        if not cond:
            misses.append(msg)
    by = doc["arms"]["by_host_source"].get(H, {})
    want({a: len(v) for a, v in by.items()} == {"host": 1, "collegiate": 3, "adversarial": 3,
                                                 "openings": 1, "solo-terra": 1, "solo-astra": 1},
         f"arms joined by the Host source: { {a: len(v) for a, v in by.items()} }")
    cell = {(x["arm"], x["figure"]): x for x in doc["leaks_per_turn"]["by_figure"]}
    cx, cy = cell.get(("collegiate", FX)), cell.get(("collegiate", FY))
    want(cx and (cx["turns"], cx["hard"]["total"], cx["soft"]["total"], cx["unbridged"]["total"],
                 cx["hard"]["per_turn"], cx["unbridged"]["per_turn"]) == (6, 3, 2, 5, 0.5, 0.833333),
         f"collegiate fig_x: {cx}")
    want(cy and (cy["hard"]["total"], cy["soft"]["total"], cy["unbridged"]["total"]) == (2, 2, 3),
         f"collegiate fig_y: {cy}")
    st = cell.get(("solo-terra", FX))
    want(st and (st["hard"]["total"], st["hard"]["per_turn"], st["hard"].get("note")) == (2, None, ct.NO_RATE),
         f"solo-terra fig_x (one turn: no rate): {st}")
    tr = {(x["arm"], x["tradition"]): x for x in doc["leaks_per_turn"]["by_tradition"]}
    t1, t2 = tr.get(("collegiate", "t_one")), tr.get(("collegiate", "t_two"))
    want(t1 and t2 and (t1["turns"], t1["hard"]["total"], t1["soft"]["total"], t1["unbridged"]["total"])
         == (12, 5, 4, 8) and (t2["turns"], t2["hard"]["total"]) == (6, 3)
         and doc["leaks_per_turn"]["in_two_traditions"] == {FX: ["t_one", "t_two"]},
         f"by tradition: t_one {t1} t_two {t2}")
    lad = {x["figure"]: x for x in doc["model_ladder"]}.get(FX)
    rung = lambda xs: [(x["hard"], x["soft"], x["unbridged"]) for x in xs]  # noqa: E731
    want(lad and rung(lad["ladder"]["collegiate_round_1"]) == [(1, 0, 2), (0, 0, 0), (1, 1, 1)]
         and rung(lad["ladder"]["adversarial_round_1"]) == [(0, 1, 0), (0, 0, 0), (1, 0, 0)]
         and rung(lad["ladder"]["solo_terra"]) == [(2, 0, 1)]
         and rung(lad["ladder"]["solo_astra"]) == [(0, 0, 0)]
         and rung(lad["h8"]["adversarial_round_2"]) == [(2, 0, 1), (0, 0, 0), (0, 0, 0)]
         and rung(lad["h8"]["adversarial_round_3"]) == [(1, 1, 1), (3, 0, 0), (0, 0, 0)],
         f"the ladder for fig_x: {lad and {k: rung(v) for k, v in lad['ladder'].items()}}")
    dvo = doc["debated_vs_openings"]
    want(len(dvo) == 1 and dvo[0]["adversarial"]["run_id"] == ids["adv1"]
         and (dvo[0]["adversarial"]["grounded"], dvo[0]["adversarial"]["denominator"]) == (4, 6)
         and (dvo[0]["openings"]["grounded"], dvo[0]["openings"]["denominator"]) == (2, 4),
         f"debated against openings: {dvo}")
    pb = {x["run_id"]: x for x in doc["position_borne"]["per_run"]}.get(ids["adv1"])
    want(pb and (pb["position_borne"], pb["exchange_borne"], pb["no_listed_turn"],
                 pb["groundedness_position_borne"]["grounded"],
                 pb["groundedness_position_borne"]["denominator"]) == (2, 1, 1, 1, 2)
         and "word overlap, not a fact in the trace" in md,
         f"position-borne: {pb}")
    an = {x["run_id"]: x for x in doc["answers"]}.get(ids["adv1"])
    want(an and (an["matched"], an["unmatched"], an["meant_to_answer"],
                 an["registered"]["questions"], an["registered"]["answered"]) == (1, 4, 1, 3, 1),
         f"answers: {an}")
    noise = next((x for x in doc["noise"] if x["host_source"] == H), None)
    diff = {(tuple(d["arms"]), d["measure"]): d for d in (noise or {}).get("differences", [])}
    g = diff.get((("collegiate", "adversarial"), "groundedness"), {})
    h = diff.get((("collegiate", "adversarial"), "hard_per_turn"), {})
    solo = diff.get((("adversarial", "solo-terra"), "groundedness"), {})
    want(noise and noise["arms"]["collegiate"]["groundedness"]["median"] == 0.5
         and noise["arms"]["adversarial"]["groundedness"]["median"] == 0.666667
         and g.get("median_difference") == 0.166667 and h.get("median_difference") == 0.25
         and solo.get("median_difference") is None and solo.get("note") == ct.NO_RATE,
         f"noise: {g} {h} {solo}")
    debate_ids = {i for s in doc["leakage"] for i in s["run_ids"]} | \
        {i for s in doc["groundedness"] for i in s["run_ids"]} | \
        {p["run_id"] for g_ in doc["retrieval"] for p in g_["per_run"]} | \
        {i for s in doc["deliberation"] for i in s["run_ids"]}
    want(not debate_ids & {ids[n] for n in ("open1", "terra", "astra")}
         and {ids["col1"], ids["adv1"]} <= debate_ids,
         f"solo or openings runs in 3 to 6: {sorted(debate_ids & {ids['open1'], ids['terra']})}")
    want(all(f"## {n}." in md for n in range(7, 13)), "the Markdown lacks a section 7 to 12")
    case("14 S4: arms, leaks per turn by figure and tradition, the ladder, openings, H1, H7, noise",
         not misses, "; ".join(misses))


async def real_case(case) -> None:
    """Case 15: real offline runs, each kind once, read by the tool."""
    from choir.deliberation import openings_run, solo_run
    folder = Path(tempfile.mkdtemp(prefix="cmp-real-")) / "traces"
    folder.mkdir()
    with offline_traces.into(folder):
        src = await make("p12 host-only", work=partial(host_only_run, question=probe.QUESTION))
        col = await make("p12 col", work=partial(replay_run, source_run_id=src.name, arm="D0"))
        adv = await make("p12 adv", work=partial(replay_run, source_run_id=src.name, arm="D0",
                                                 stance="adversarial"))
        opening = await make("p12 openings", work=partial(openings_run, source_run_id=adv.name))
        terra = await make("p12 terra", work=partial(solo_run, source_run_id=src.name, solo="terra",
                                                     arm="D0"))
        astra = await make("p12 astra", work=partial(solo_run, source_run_id=src.name, solo="astra",
                                                     arm="D0"))
        runs, _ = ct.select(folder, all_runs=True)
        doc = ct.compare(runs, {})
        md = ct.markdown(doc)
    shutil.rmtree(folder.parent)
    arm = {r["run_id"]: r["arm"] for r in runs}
    want = {src.name: "host", col.name: "collegiate", adv.name: "adversarial",
            opening.name: "openings", terra.name: "solo-terra", astra.name: "solo-astra"}
    by = doc["arms"]["by_host_source"].get(src.name, {})
    debate = {i for s in doc["leakage"] for i in s["run_ids"]} | \
        {i for s in doc["groundedness"] for i in s["run_ids"]}
    ladder = [x for x in doc["model_ladder"] if x["host_source"] == src.name]
    ok = (arm == want and sorted(by) == sorted(want.values())
          and not debate & {opening.name, terra.name, astra.name}
          and {col.name, adv.name} <= debate and len(ladder) == 4
          and all(x["ladder"]["solo_terra"] and x["ladder"]["solo_astra"]
                  and x["ladder"]["collegiate_round_1"] for x in ladder)
          and [x["openings"]["run_id"] for x in doc["debated_vs_openings"]] == [opening.name]
          and all(f"## {n}." in md for n in range(7, 13)))
    case("15 S4: real host-only, debate, openings and solo runs: arms, joins, 3 to 6 and 7 to 9",
         ok, f"arms {arm} · joined {sorted(by)} · in 3-6 {sorted(debate)} · ladder rows {len(ladder)}")


# ---------------------------------------------------------------- P12-A_05 (H6): folders by hand

H6_HOST = "20261224T000000Z-000000a6"
H6_RUN = "20261224T000001Z-000000b6"


def hit(stems, lineages, surface):
    return {"stems": stems, "matched_surface": surface, "lineages": lineages, "start_token": 1, "channels": []}


LETTER = hit(["letter"], ["messages_at_distance"], "letter")
H6_TURNS = {  # (figure, round) → its unbridged hits; written out, never computed
    ("confucius", 1): [LETTER, hit(["telegram"], ["telegraph"], "telegram")],  # left out; kept
    ("confucius", 2): [hit(["letter"], ["messages_at_distance", "literacy"], "letters")],  # two lineages: kept
    ("sun_tzu", 1): [hit(["courier"], ["messages_at_distance"], "couriers"),  # left out
                     hit(["imperi", "post"], ["messages_at_distance"], "imperial post"),  # left out
                     hit(["drum"], ["messages_at_distance"], "drums")],  # the lineage, other stems: kept
    ("plato", 1): [LETTER],  # not one of the two: kept
}


def h6_runs(root: Path) -> None:
    """One collegiate replay with H6_TURNS' hits in its reconciliation events, and its Host source."""
    for rid, name in ((H6_HOST, "host"), (H6_RUN, "col")):
        folder = root / rid
        folder.mkdir(parents=True)
        events = [{"type": "run_started", "payload": {}}]
        if name != "host":
            events.append({"type": "host_replayed", "payload": {"source_run_id": H6_HOST}})
        events.append({"type": "host_decision_record", "payload": {
            "original_question": Q12, "triage": {"outcome": "proceed", "canonical_question": Q12},
            "scoring": {"topology": "token_ring", "governing_total": 6, "governing_unit": 0},
            "cast": {"output": {"selected": ["confucius", "sun_tzu", "plato"]}}}})
        report = {"figures": {}, "model_pass": {"status": "ok", "ledger_version": 4, "soft_findings_by_turn": {},
                                                "ledger": [], "groundedness": {c: 0 for c in ct.CLAIM_CLASSES}}}
        if name != "host":
            events.append({"type": "dossier_arm", "payload": {"arm": "D0", "dossiers": {}}})
            for (fid, rnd), hits in H6_TURNS.items():
                r = None if rnd == 1 else rnd
                events.append({"type": "figure_bound", "figure": fid, "round": r, "payload": {}})
                events.append({"type": "contribution", "figure": fid, "round": None,
                               "payload": {"contribution": {"position": "p", "reasoning": ""}}} if rnd == 1 else
                              {"type": "ring_turn", "figure": fid, "round": r,
                               "payload": {"round": rnd, "turn": {"position": "p", "reasoning": ""}}})
                events.append({"type": "horizon_reconciliation", "figure": fid, "round": r,
                               "payload": {"hits": hits, "unbridged": hits}})
                report["figures"].setdefault(fid, []).append(
                    {"status": "contributed", "round": r, "key": f"turn:{rnd}.1:{fid}", "hard": [], "chains": []})
        notes = {"topology": "token_ring"} if name == "host" else \
            {"topology": "token_ring", "stance": {"chosen": "collegiate", "applied": True}}
        events.append({"type": "run_complete", "payload": {"topology": "token_ring"}})
        (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        (folder / "summary.json").write_text(json.dumps({"schema_version": "17", "annotations": notes}))
        if name != "host":
            (folder / "detective.json").write_text(json.dumps(report))


def h6_case(case) -> None:
    """Case 16: H6's stems against the lineage file, and unbridged_h6 against hand counts."""
    from retrieval.bm25 import analyse  # the runtime's own: the probe may import it, the tool may not
    lineage = json.loads((ROOT / "horizons" / "lineages" / "messages_at_distance.json").read_text(encoding="utf-8"))
    stems = {s["sense_id"]: {tuple(stem for _, stem in analyse(t)) for t in s["terms"]}
             for s in lineage["senses"]}
    mine = stems.get(ct.H6_SENSE, set())
    shared = {sid: sorted(v & mine) for sid, v in stems.items() if sid != ct.H6_SENSE and v & mine}
    folder = Path(tempfile.mkdtemp(prefix="cmp-h6-"))
    try:
        root = folder / "traces"
        h6_runs(root)
        runs, _ = ct.select(root, [H6_HOST, H6_RUN])
        doc = ct.compare(runs, {})
        md = ct.markdown(doc)
    finally:
        shutil.rmtree(folder)
    lp = doc["leaks_per_turn"]
    fig = {x["figure"]: x for x in lp["by_figure"] if x["arm"] == "collegiate"}
    trad = {x["tradition"]: x for x in lp["by_tradition"] if x["arm"] == "collegiate"}
    got = {f: (x["unbridged"]["total"], x["unbridged_h6"]["total"]) for f, x in fig.items()}
    got_t = {t: (x["unbridged"]["total"], x["unbridged_h6"]["total"]) for t, x in trad.items()}
    left = [(x["run_id"], x["figure"], x["surface"]) for x in lp["h6"]["left_out"]]
    want_left = [(H6_RUN, "confucius", "letter"), (H6_RUN, "sun_tzu", "couriers"),
                 (H6_RUN, "sun_tzu", "imperial post")]
    ok = (mine == set(ct.H6_STEMS) and not shared
          and got == {"confucius": (3, 2), "sun_tzu": (3, 1), "plato": (1, 1)}
          and got_t == {"chinese": (6, 3), "greco-roman": (1, 1)}
          and left == want_left and lp["h6"]["n_left_out"] == 3 and lp["h6"]["decides"] == "unbridged_h6"
          and "H6 is read from unbridged_h6 (Decisions S8)" in md and "| unbridged_h6 |" in md
          and f"| {H6_RUN} | collegiate | sun_tzu | 1 | imperial post |" in md)
    case("16 H6: the stems against the lineage file; unbridged_h6 against hand counts, unbridged unchanged", ok,
         f"stems {sorted(mine)} vs {sorted(ct.H6_STEMS)} · shared with another sense {shared} · by figure {got} · "
         f"by tradition {got_t} · left out {left}")


async def offline(keep: bool) -> int:
    rows = []

    def case(label, cond, detail=""):
        rows.append((label, None, [] if cond else [detail or "check failed"]))

    restore = probe.install_fakes()
    kept = [(llm, "_client"), (host_cast, "load_roster"), (deliberation, "load_roster"),
            (probe, "NAMES"), (probe, "PREFIX")]
    saved = [(o, n, getattr(o, n)) for o, n in kept]
    for o, n, value in ((llm, "_client", SimpleNamespace(responses=SimpleNamespace(
                            with_raw_response=SimpleNamespace(create=CLIENT.create)))),
                        (host_cast, "load_roster", lambda *_, **__: list(EIGHT)),
                        (deliberation, "load_roster", lambda *_, **__: list(EIGHT)),
                        (probe, "NAMES", {f.figure_id: f.name for f in EIGHT}),
                        (probe, "PREFIX", PREFIX)):
        setattr(o, n, value)
    try:  # the cases run with the fakes on: the scorecard may compile the Detective's input again
        gen = await generate()
        root = offline_traces.root()
        cases(gen, root, copies(gen, root), case)
        hand_case(case)
        await real_case(case)
        h6_case(case)
    except Exception as error:  # noqa: BLE001 — a crash is a failing case, named
        case("0  the generated runs were made and read", False, f"raised {error!r}")
    finally:
        for o, n, value in saved:
            setattr(o, n, value)
        restore()
    for label, _, misses in rows:
        print(f"{'FAIL' if misses else 'PASS'}  {label}")
        for m in misses:
            print(f"      {m[:1500]}")
    counts = tally(rows)
    problems = check_tally(rows, counts)
    for p in problems:
        print(f"FAIL  tally: {p}")
    print(closing(len(rows), counts, problems, "0 model calls"))
    return 1 if counts["failed"] or problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    return offline_traces.offline(lambda: offline(args.keep), args.keep)


if __name__ == "__main__":
    sys.exit(main())
