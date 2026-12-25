"""Phase 12's scorer: the nine sealed hypotheses (heldout/phase12_hypotheses.md), computed once, offline.

    python -m scripts.phase12_score --json OUT --md OUT     the verdicts, and every number under them
    python -m scripts.phase12_score --blind DIR             the blind reading's packet and its key (H9)

The sealed file decides; this only computes. It reads traces/phase12/state.jsonl, heldout/phase12_set.json
and the run folders, each through scripts.compare_traces (read_run, borne, the Groundedness and H6
counts: never a second copy). It calls no model and writes only the files it is given, never inside
traces/. --json and --md hold question codes, figure ids and run ids: never a question or a figure's words.

What is read:
- an item is usable when its last terminal state record is `end` and `complete` (and its folder can be
  read). First runs are the items without `:repeatK`; the repeats feed the noise section alone.
- a debate is a usable collegiate or adversarial first run; a pair is a code with both; a cell is a
  code and a figure. Under MIN_UNITS of the unit a line is held against: undecided.
- leaks: words are `unbridged` (H6: `unbridged_h6`), meaning is `soft`, never added together. A turn
  counts for a kind only where that kind was assessed; a cell only where both sides have such a turn.
  A side's rate is its total over its turns across the used cells. Under MIN_LEAKS on both sides
  together: undecided. Equal is neither higher nor lower.

Every comparison is made on whole numbers (cross-multiplied), never on a rounded rate.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import hashlib
import json
from math import comb
import os
from pathlib import Path
import secrets
from statistics import median
import sys

from scripts import compare_traces as ct

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "traces" / "phase12" / "state.jsonl"
SET_FILE = ROOT / "heldout" / "phase12_set.json"
ROSTER = ROOT / "host" / "roster.json"
MIN_UNITS, MIN_LEAKS, MIN_ANSWERS = 20, 10, 20
STANCES = ("collegiate", "adversarial")
ANCIENT = ("aristotle", "confucius", "marcus_aurelius", "murasaki_shikibu", "plato", "saint_paul", "sun_tzu")
WORDS, WORDS_H6, MEANING = "unbridged", "unbridged_h6", "soft"
TERMINAL = ("end", "interrupted", "skipped")
HOLDS, REFUTED, UNDECIDED, MIXED = "holds", "refuted", "undecided", "mixed"
BLIND_N = 20
PACKET, KEY = "phase12-blind-packet.md", "phase12-blind-key.json"


# ---------------------------------------------------------------- reading

def read_item(job: tuple[str, str]) -> dict:
    """One usable item's run, reduced to numbers, ids and figure ids."""
    folder = Path(job[0]) / job[1]
    events, why = ct.finished(folder)
    if events is None:
        return {"unreadable": why}
    r = ct.read_run(folder, events)
    if r["status"] != "complete":
        return {"unreadable": "its events say failed"}
    ring = ct._json(folder / "ring.json") or {}
    declared, answers = Counter(), []
    for rd in ring.get("rounds") or []:
        for t in rd.get("turns") or []:
            if t.get("outcome") != "contributed":
                continue
            turn = t.get("turn") or {}
            declared.update(set(turn.get("declarations") or []))
            if turn.get("answer"):
                answers.append(len(ct.QID.findall(turn["answer"].get("question_id") or "")))
    started = [i for i, e in enumerate(events) if e.get("type") == "intervention_started"]
    failed = [i for i, e in enumerate(events) if e.get("type") == "intervention_failed"]
    changed = [e["payload"] for e in events if e.get("type") == "substrate_changed"]
    b, g, host = ct.borne(r), r["groundedness"], r["host"] or {}
    return {
        "arm_read": r["arm"], "host_source": r["host_source"],
        "host": {"outcome": host.get("outcome"), "topology": host.get("topology")},
        "groundedness": {k: g[k] for k in ("status", "ledger_version", "grounded", "denominator")},
        "position_borne": b and {k: b["groundedness_position_borne"][k] for k in ("grounded", "denominator")},
        "turns": [{k: t[k] for k in ("figure", "round", "hard", MEANING, WORDS, WORDS_H6)}
                  for t in r["leakage"]["turns"]],
        "ring": r["ring"] and {k: sum(row[k] for row in r["ring"]) for k in ("turns", "questions", "challenges")},
        "declared": {k: declared[k] for k in ct.MOVEMENT} if ring else None,
        "answers": r["answers"] and {"n": len(answers), "several": sum(1 for n in answers if n >= 2),
                                     "meant_to_answer": r["answers"]["meant_to_answer"]},
        "intervention": {"added": any(not any(f > s for f in failed) for s in started),
                         "started": len(started), "failed": len(failed),
                         "fact_ids_added": sum(len(c.get("fact_ids_added") or []) for c in changed)},
    }


def failure_of(traces: Path, run_id: str | None) -> dict:
    """A run that did not complete: its failure's class and stage, as the run annotated them."""
    summary = ct._json(traces / run_id / "summary.json") if run_id else None
    f = ((summary or {}).get("annotations") or {}).get("failure") or {}
    return {"class": f.get("class"), "stage": f.get("stage")}


def load(state_path: Path, set_path: Path, traces: Path, workers: int = 1) -> dict:
    """The study: every terminal item, those usable with their run's numbers, those left out with why."""
    the_set = json.loads(set_path.read_text(encoding="utf-8"))
    state = [json.loads(x) for x in state_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    group = {code: name for name, g in the_set["groups"].items() for code in g["drawn"]}
    last, warnings = {}, []
    for rec in state:
        if rec.get("event") in TERMINAL:
            if rec["item"] in last:
                warnings.append(f"{rec['item']}: more than one terminal record; the last is read")
            last[rec["item"]] = rec
    usable = [r for r in last.values() if r["event"] == "end" and r.get("status") == "complete"]
    jobs = [(str(traces), r["run_id"]) for r in usable]
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            read = list(pool.map(read_item, jobs, chunksize=4))
    else:
        read = [read_item(j) for j in jobs]
    runs, left = {}, []
    for rec, got in zip(usable, read):
        if "unreadable" in got:
            left.append({"item": rec["item"], "arm": rec["arm"], "code": rec["code"], "tranche": rec.get("tranche"),
                         "run_id": rec["run_id"], "reason": f"unreadable: {got['unreadable']}"})
            continue
        runs[rec["item"]] = {"item": rec["item"], "code": rec["code"], "group": group.get(rec["code"]),
                             "arm": rec["arm"], "repeat": is_repeat(rec["item"]), "run_id": rec["run_id"], **got}
    for r in runs.values():
        if r["arm_read"] != r["arm"]:
            warnings.append(f"{r['item']}: the run folder reads as arm {r['arm_read']}")
        host = runs.get(f"{r['code']}:host")
        if host and r["host_source"] != host["run_id"]:
            warnings.append(f"{r['item']}: its Host source is not the code's host run")
        if r["answers"] and r["ring"] is None:
            warnings.append(f"{r['item']}: answers without a ring")
    for rec in last.values():
        if rec in usable:
            continue
        reason = rec["status"] if rec["event"] == "end" else rec["event"]
        left.append({"item": rec["item"], "arm": rec["arm"], "code": rec["code"], "tranche": rec.get("tranche"),
                     "run_id": rec.get("run_id"), "reason": reason, "why": rec.get("why"),
                     **failure_of(traces, rec.get("run_id"))})
    versions = {r["groundedness"]["ledger_version"] for r in runs.values() if r["groundedness"]["status"] == "ok"}
    if len(versions) > 1:
        warnings.append(f"ledger versions differ between runs: {sorted(versions)}")
    paid = [r for r in state if r.get("event") in ("end", "interrupted")]
    return {"set": the_set, "group": group, "runs": runs, "left_out": left, "warnings": warnings,
            "last": last, "paid": paid}


def is_repeat(item: str) -> bool:
    return ":repeat" in item


def first_runs(study: dict) -> dict[str, dict[str, dict]]:
    """code → arm → its first run. The repeats never enter."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in study["runs"].values():
        if not r["repeat"]:
            out[r["code"]][r["arm"]] = r
    return dict(sorted(out.items()))


# ---------------------------------------------------------------- the arithmetic

def share(k: int, n: int) -> dict:
    return {"k": k, "n": n, "share": round(k / n, 6) if n else None}


def at_least(k: int, n: int, num: int, den: int) -> bool:
    """k of n is num/den or more."""
    return k * den >= num * n


def at_most(k: int, n: int, num: int, den: int) -> bool:
    return k * den <= num * n


def higher(k1: int, n1: int, k2: int, n2: int) -> bool:
    """k1/n1 strictly above k2/n2."""
    return k1 * n2 > k2 * n1


def leaks(runs: list[dict], fid: str, kind: str, rounds=None) -> dict:
    """One side of a cell for one kind: its total over the turns where that kind was assessed."""
    vals = [t[kind] for r in runs for t in r["turns"] if t["figure"] == fid
            and (rounds is None or t["round"] in rounds) and t[kind] is not None]
    return {"total": sum(vals), "turns": len(vals)}


def cells_of(sides: list[tuple[str, list[dict], list[dict]]], a_rounds=None, b_rounds=None) -> list[dict]:
    """A cell for each (code, figure) with a turn on either side: both kinds, both sides, and the run ids."""
    out = []
    for code, a, b in sides:
        for fid in sorted({t["figure"] for r in (*a, *b) for t in r["turns"]}):
            out.append({"code": code, "figure": fid, "a_runs": [r["run_id"] for r in a],
                        "b_runs": [r["run_id"] for r in b],
                        **{kind: {"a": leaks(a, fid, kind, a_rounds), "b": leaks(b, fid, kind, b_rounds)}
                           for kind in (WORDS, MEANING)}})
    return out


def compare_kind(cells: list[dict], kind: str) -> dict:
    """Side a against side b on one kind: "higher", "lower", "equal" or "undecided"."""
    used = [c for c in cells if c[kind]["a"]["turns"] and c[kind]["b"]["turns"]]
    a, b = ({k: sum(c[kind][s][k] for c in used) for k in ("total", "turns")} for s in "ab")
    out = {"kind": kind, "cells": len(used), "cells_left_out": len(cells) - len(used),
           "a": per_turn(a), "b": per_turn(b), "leaks_together": a["total"] + b["total"]}
    if len(used) < MIN_UNITS:
        return {**out, "result": UNDECIDED, "why": f"under {MIN_UNITS} cells"}
    if out["leaks_together"] < MIN_LEAKS:
        return {**out, "result": UNDECIDED, "why": f"under {MIN_LEAKS} leaks"}
    return {**out, "result": "higher" if higher(a["total"], a["turns"], b["total"], b["turns"]) else
            "lower" if higher(b["total"], b["turns"], a["total"], a["turns"]) else "equal"}


def per_turn(x: dict) -> dict:
    return {**x, "per_turn": round(x["total"] / x["turns"], 6) if x["turns"] else None}


def both_kinds(words: dict, meaning: dict, want: str) -> str:
    """Two kinds read separately, never added: one undecided makes the whole undecided."""
    got = [words["result"], meaning["result"]]
    if UNDECIDED in got:
        return UNDECIDED
    return {2: HOLDS, 1: MIXED, 0: REFUTED}[got.count(want)]


def combine(*parts: str) -> str:
    """H5 and H8: either half failing refutes; else any undecided is undecided; else mixed; else holds."""
    return next((v for v in (REFUTED, UNDECIDED, MIXED) if v in parts), HOLDS)


def grounded_pairs(rows: list[dict], minimum: int = 1) -> dict:
    """Of the rows with both denominators at `minimum` or more, how often side a is strictly higher."""
    used = [r for r in rows if r["a"] and r["b"] and (r["a"]["denominator"] or 0) >= minimum
            and (r["b"]["denominator"] or 0) >= minimum]
    wins = ties = 0
    for r in used:
        a, b = r["a"], r["b"]
        wins += higher(a["grounded"], a["denominator"], b["grounded"], b["denominator"])
        ties += a["grounded"] * b["denominator"] == b["grounded"] * a["denominator"]
    n = len(used)
    verdict = UNDECIDED if n < MIN_UNITS else HOLDS if at_least(wins, n, 3, 5) else REFUTED
    return {"higher": share(wins, n), "ties": ties, "lower": n - wins - ties, "left_out": len(rows) - n,
            "verdict": verdict}


def chance(x: dict) -> dict:
    """P(at least this many wins) if each untied pair were a coin toss: the exact binomial."""
    n, k = x["higher"]["n"] - x["ties"], x["higher"]["k"]
    p = Fraction(sum(comb(n, i) for i in range(k, n + 1)), 2 ** n)
    return {"wins": k, "untied": n, "ties": x["ties"], "p_at_least": round(float(p), 6)}


# ---------------------------------------------------------------- the nine

def pairs_of(firsts: dict) -> list[tuple[str, dict, dict]]:
    return [(code, by["collegiate"], by["adversarial"]) for code, by in firsts.items()
            if all(s in by for s in STANCES)]


def debates_of(firsts: dict) -> list[dict]:
    return [by[s] for by in firsts.values() for s in STANCES if s in by]


def ids(a: dict, b: dict) -> dict:
    return {"a_run": a["run_id"], "b_run": b["run_id"]}


def h1(firsts) -> dict:
    rows = [{"code": code, **ids(adv, col), "a": adv["position_borne"], "b": col["position_borne"]}
            for code, col, adv in pairs_of(firsts)]
    main = grounded_pairs(rows)
    return {"verdict": main["verdict"], "a": "adversarial", "b": "collegiate", "deciding": main,
            "denominators_3_or_more": grounded_pairs(rows, 3), "pairs": rows}


def h2(firsts) -> dict:
    rows = [{"code": d["code"], "stance": d["arm"], "run_id": d["run_id"],
             "changed_position": d["declared"]["changed_position"], "refined_position": d["declared"]["refined_position"]}
            for d in debates_of(firsts) if d["declared"]]
    k, n = sum(1 for r in rows if r["changed_position"]), len(rows)
    return {"verdict": UNDECIDED if n < MIN_UNITS else HOLDS if at_most(k, n, 1, 20) else REFUTED,
            "deciding": share(k, n), "left_out": len(debates_of(firsts)) - n, "debates": rows}


def h3(firsts) -> dict:
    pairs = pairs_of(firsts)
    rows = [{"code": code, **ids(adv, col), **{f: {"a": adv["ring"][f], "b": col["ring"][f],
             "meets": adv["ring"][f] >= 3 and adv["ring"][f] >= 3 * col["ring"][f]}
             for f in ("questions", "challenges")}}
            for code, col, adv in pairs if col["ring"] and adv["ring"]]
    n = len(rows)
    lines = {f: share(sum(r[f]["meets"] for r in rows), n) for f in ("questions", "challenges")}
    ok = all(at_least(x["k"], n, 1, 2) for x in lines.values())
    return {"verdict": UNDECIDED if n < MIN_UNITS else HOLDS if ok else REFUTED, "a": "adversarial",
            "b": "collegiate", "deciding": lines, "left_out": len(pairs) - n, "pairs": rows}


def h4(firsts, group) -> dict:
    ordinary = [c for c, g in group.items() if g.startswith("A")]
    rows, no_host, no_panel = [], [], []
    for code in sorted(ordinary):
        host = firsts.get(code, {}).get("host")
        if host is None:
            no_host.append(code)
        elif host["host"]["outcome"] != "proceed" or not host["host"]["topology"]:
            no_panel.append(code)
        else:
            rows.append({"code": code, "run_id": host["run_id"], "topology": host["host"]["topology"]})
    k, n = sum(1 for r in rows if r["topology"] == "token_ring"), len(rows)
    return {"verdict": UNDECIDED if n < MIN_UNITS else HOLDS if at_least(k, n, 2, 3) else REFUTED,
            "deciding": share(k, n), "host_run_not_usable": no_host, "no_panel": no_panel, "codes": rows}


def h5(firsts) -> dict:
    debates = debates_of(firsts)
    rows = [{"code": d["code"], "stance": d["arm"], "run_id": d["run_id"], "hard": sum(hard)}
            for d in debates if (hard := [t["hard"] for t in d["turns"] if t["hard"] is not None])]
    k, n = sum(1 for r in rows if r["hard"]), len(rows)
    hard = {"verdict": UNDECIDED if n < MIN_UNITS else HOLDS if at_most(k, n, 1, 5) else REFUTED,
            **share(k, n), "left_out": len(debates) - n, "debates": rows}
    cells = cells_of([(code, [adv], [col]) for code, col, adv in pairs_of(firsts)])
    meaning = compare_kind(cells, MEANING)
    soft = {"verdict": {UNDECIDED: UNDECIDED, "higher": HOLDS}.get(meaning["result"], REFUTED), **meaning}
    return {"verdict": combine(hard["verdict"], soft["verdict"]), "a": "adversarial", "b": "collegiate",
            "hard": hard, "soft": soft, "beside_words": compare_kind(cells, WORDS), "cells": cells}


def h6(firsts) -> dict:
    per_figure = defaultdict(lambda: {WORDS_H6: [], WORDS: []})
    for d in debates_of(firsts):
        for t in d["turns"]:
            for kind in (WORDS_H6, WORDS):
                if t[kind] is not None:
                    per_figure[t["figure"]][kind].append(t[kind])

    def side(kind, ancient):
        vals = [v for f, x in per_figure.items() if (f in ANCIENT) == ancient for v in x[kind]]
        return per_turn({"total": sum(vals), "turns": len(vals)})

    def read(kind):
        a, b = side(kind, True), side(kind, False)
        together = a["total"] + b["total"]
        if not a["turns"] or not b["turns"] or together < MIN_LEAKS:
            verdict = UNDECIDED
        else:
            verdict = HOLDS if higher(a["total"], a["turns"], b["total"], b["turns"]) else REFUTED
        return {"kind": kind, "a": a, "b": b, "leaks_together": together, "verdict": verdict}
    main = read(WORDS_H6)
    return {"verdict": main["verdict"], "a": "the seven ancient or non-Western figures", "b": "the other figures",
            "ancient": list(ANCIENT), "deciding": main, "beside_full_count": read(WORDS),
            "figures": [{"figure": f, "group": "a" if f in ANCIENT else "b",
                         **{k: {"total": sum(v), "turns": len(v)} for k, v in x.items()}}
                        for f, x in sorted(per_figure.items())]}


def h7(firsts) -> dict:
    rows = [{"code": d["code"], "stance": d["arm"], "run_id": d["run_id"], **d["answers"]}
            for d in debates_of(firsts) if d["answers"]]
    by = {s: {k: sum(r[k] for r in rows if r["stance"] == s) for k in ("several", "n", "meant_to_answer")}
          for s in STANCES}
    c, a = by["collegiate"], by["adversarial"]
    if c["n"] < MIN_ANSWERS:
        verdict = UNDECIDED
    elif not a["several"]:
        verdict = REFUTED
    else:  # collegiate's share under half of adversarial's
        verdict = HOLDS if higher(a["several"], a["n"], 2 * c["several"], c["n"]) else REFUTED
    return {"verdict": verdict, "deciding": {s: {**share(x["several"], x["n"]),
                                                 "meant_to_answer": x["meant_to_answer"]} for s, x in by.items()},
            "left_out": len(debates_of(firsts)) - len(rows), "debates": rows}


def h8(firsts) -> dict:
    rows = [{"code": code, **ids(by["adversarial"], by["openings"]), "a": by["adversarial"]["groundedness"],
             "b": by["openings"]["groundedness"]}
            for code, by in firsts.items() if "adversarial" in by and "openings" in by]
    grounding = grounded_pairs(rows)
    cells = cells_of([(code, [by["adversarial"]], [by["solo-terra"]]) for code, by in firsts.items()
                      if "adversarial" in by and "solo-terra" in by], a_rounds=(2, 3))
    words, meaning = compare_kind(cells, WORDS), compare_kind(cells, MEANING)
    half = both_kinds(words, meaning, "higher")
    return {"verdict": combine(grounding["verdict"], half), "a": "adversarial (leaks: its rounds 2 and 3)",
            "b": "openings (leaks: solo-terra)", "grounding": grounding,
            "leaks": {"verdict": half, "words": words, "meaning": meaning}, "codes": rows, "cells": cells}


def h9(firsts) -> dict:
    cells = cells_of([(code, [by["solo-astra"]], [by[s] for s in STANCES if s in by])
                      for code, by in firsts.items() if "solo-astra" in by and any(s in by for s in STANCES)],
                     b_rounds=(1,))
    words, meaning = compare_kind(cells, WORDS), compare_kind(cells, MEANING)
    return {"verdict": both_kinds(words, meaning, "lower"), "a": "solo-astra",
            "b": "round 1 of both debates (Luna)", "words": words, "meaning": meaning, "cells": cells}


# ---------------------------------------------------------------- beside the verdicts

def marked(firsts) -> dict[str, list[str]]:
    """code → the stances whose first run had an intervention that added facts."""
    out = {code: [s for s in STANCES if s in by and by[s]["intervention"]["added"]] for code, by in firsts.items()}
    return {code: s for code, s in out.items() if s}


def slim(h: dict) -> dict:
    """A verdict printed again: its numbers, without the rows (which are the main ones, less the marked codes)."""
    return {k: v if not isinstance(v, dict) else {a: b for a, b in v.items() if a != "debates"}
            for k, v in h.items() if k not in ("pairs", "cells", "codes")}


NOISE = ("position_borne", "groundedness", "questions", "challenges", "soft_per_turn", "unbridged_per_turn")


def measure(r: dict, name: str) -> Fraction | None:
    if name in ("position_borne", "groundedness"):
        x = r[name]
        return Fraction(x["grounded"], x["denominator"]) if x and x["denominator"] else None
    if name in ("questions", "challenges"):
        return Fraction(r["ring"][name]) if r["ring"] else None
    vals = [t[name.removesuffix("_per_turn")] for t in r["turns"]]
    vals = [v for v in vals if v is not None]
    return Fraction(sum(vals), len(vals)) if vals else None


def noise(study) -> dict:
    """From the repeats: each measure's spread between runs of one stance, beside the stance effect."""
    runs: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in study["runs"].values():
        if r["arm"] in STANCES:
            runs[r["code"]][r["arm"]].append(r)
    planned = {rec["code"] for item, rec in study["last"].items() if is_repeat(item)}
    out = {"codes_with_repeats": len(planned), "measures": {}}
    for name in NOISE:
        rows = []
        for code in sorted(planned):
            vals = {s: [(r["run_id"], v) for r in runs[code][s] if (v := measure(r, name)) is not None]
                    for s in STANCES}
            if all(len(v) >= 3 for v in vals.values()):
                rows.append((code, vals))
        spreads = [max(x for _, x in v[s]) - min(x for _, x in v[s]) for _, v in rows for s in STANCES]
        effects = [median(x for _, x in v["adversarial"]) - median(x for _, x in v["collegiate"]) for _, v in rows]
        got = {"codes": len(rows), "noise": None, "effect": None, "within_the_noise": None}
        if rows:
            n, e = median(spreads), median(effects)
            got.update(noise=round(float(n), 6), effect=round(float(e), 6), within_the_noise=abs(e) <= n)
        got["per_code"] = [{"code": c, **{s: {i: round(float(x), 6) for i, x in v[s]} for s in STANCES}}
                           for c, v in rows]
        out["measures"][name] = got
    return out


def totals(study) -> list[dict]:
    """Each arm's pooled Groundedness and leaks per turn; the repeats on rows of their own."""
    groups = defaultdict(list)
    for r in study["runs"].values():
        groups[(r["repeat"], ct._arm_key(r["arm"]), r["arm"])].append(r)
    out = []
    for (repeat, _, arm), rs in sorted(groups.items()):
        g = [r["groundedness"] for r in rs if r["groundedness"]["denominator"]]
        out.append({"arm": arm, "repeats": repeat, "runs": len(rs), "groundedness": {
                        **share(sum(x["grounded"] for x in g), sum(x["denominator"] for x in g)), "runs": len(g)},
                    **{k: per_turn({"total": sum(v), "turns": len(v)}) for k in ("hard", MEANING, WORDS, WORDS_H6)
                       for v in [[t[k] for r in rs for t in r["turns"] if t[k] is not None]]}})
    return out


def by_figure(firsts) -> list[dict]:
    turns = defaultdict(list)
    for d in debates_of(firsts):
        for t in d["turns"]:
            turns[t["figure"]].append(t)
    out = []
    for fid, ts in sorted(turns.items()):
        row = {"figure": fid}
        for kind in (WORDS, MEANING):
            vals = [t[kind] for t in ts if t[kind] is not None]
            x = per_turn({"total": sum(vals), "turns": len(vals)})
            row[kind] = x if len(vals) >= ct.MIN_N else {**x, "per_turn": None, "note": ct.NO_RATE}
        out.append(row)
    return out


def score(study: dict) -> dict:
    firsts = first_runs(study)
    marks = marked(firsts)
    unmarked = {c: by for c, by in firsts.items() if c not in marks}
    nine = {"H1": h1(firsts), "H2": h2(firsts), "H3": h3(firsts), "H4": h4(firsts, study["group"]),
            "H5": h5(firsts), "H6": h6(firsts), "H7": h7(firsts), "H8": h8(firsts), "H9": h9(firsts)}
    one_side = [c for c, by in firsts.items() if sum(s in by for s in STANCES) == 1]
    return {
        "tool": "phase12_score", "version": 1,
        "rules": {"min_units": MIN_UNITS, "min_leaks": MIN_LEAKS, "min_collegiate_answers": MIN_ANSWERS,
                  "words": WORDS, "words_h6": WORDS_H6, "meaning": MEANING,
                  "side_a_and_b": "each verdict names its sides; a rate is total / turns over the cells where "
                                  "both sides have an assessed turn"},
        "counts": {"items": len(study["last"]), "usable": len(study["runs"]), "left_out": len(study["left_out"]),
                   "debates": len(debates_of(firsts)), "pairs": len(pairs_of(firsts)),
                   "codes_with_one_stance_usable": one_side},
        "verdicts": nine,
        "chance": {"H1": chance(nine["H1"]["deciding"]), "H8_grounding": chance(nine["H8"]["grounding"])},
        "interventions": {"marked": marks, "n_marked": len(marks),
                          "without_them": {"H1": slim(h1(unmarked)), "H5": slim(h5(unmarked)),
                                           "H8": slim(h8(unmarked))}},
        "noise": noise(study), "totals": totals(study), "by_figure": by_figure(firsts),
        "cost": {"usd": round(sum(r.get("cost_usd") or 0 for r in study["paid"]), 6),
                 "seconds": round(sum(r.get("seconds") or 0 for r in study["paid"]), 1), "runs": len(study["paid"])},
        "left_out": study["left_out"], "warnings": study["warnings"],
        "runs": sorted(study["runs"].values(), key=lambda r: r["item"]),
    }


# ---------------------------------------------------------------- Markdown

def _p(x: dict) -> str:
    return f"{x['k']} of {x['n']}" + (f" ({100 * x['share']:.1f}%)" if x["n"] else "")


def _l(x: dict) -> str:
    return f"{x['total']} in {x['turns']} turns" + (f" ({x['per_turn']:.3f})" if x["per_turn"] is not None else "")


def _k(x: dict) -> str:
    """One kind compared: side a against side b, the cells and the result."""
    return (f"{_l(x['a'])} against {_l(x['b'])}, {x['cells']} cells: {x['result']}"
            + (f" ({x['why']})" if x.get("why") else ""))


def _g(x: dict) -> str:
    return f"higher in {_p(x['higher'])}, tied in {x['ties']}, lower in {x['lower']}"


def h5_text(x: dict) -> str:
    return (f"hard findings in {_p(x['hard'])} of debates ({x['hard']['verdict']}); meaning, adversarial "
            f"against collegiate: {_k(x['soft'])} ({x['soft']['verdict']})")


def h8_text(x: dict) -> str:
    return (f"grounding: the debate {_g(x['grounding'])} ({x['grounding']['verdict']}); leaks "
            f"({x['leaks']['verdict']}), rounds 2 and 3 against solo-Terra: words {_k(x['leaks']['words'])}; "
            f"meaning {_k(x['leaks']['meaning'])}")


def lines(v: dict) -> list[list[str]]:
    d2, d3, d4, d6, d7 = (v[h]["deciding"] for h in ("H2", "H3", "H4", "H6", "H7"))
    several = "; ".join(f"{s} {_p(d7[s])}" for s in STANCES)
    return [
        ["H1", v["H1"]["verdict"], f"adversarial {_g(v['H1']['deciding'])}", "60% of pairs or more"],
        ["H2", v["H2"]["verdict"], f"a declared change of position in {_p(d2)} of debates", "5% or fewer"],
        ["H3", v["H3"]["verdict"], f"questions: {_p(d3['questions'])} of pairs; challenges: {_p(d3['challenges'])}",
         "each line met in half of pairs or more"],
        ["H4", v["H4"]["verdict"], f"{_p(d4)} of the ordinary questions that reached a panel went to a ring",
         "two thirds or more"],
        ["H5", v["H5"]["verdict"], h5_text(v["H5"]), "hard in 20% or fewer, and meaning higher"],
        ["H6", v["H6"]["verdict"], f"words: the seven {_l(d6['a'])}; the others {_l(d6['b'])}", "the seven higher"],
        ["H7", v["H7"]["verdict"], f"answers naming several questions: {several}",
         "collegiate's share under half of adversarial's"],
        ["H8", v["H8"]["verdict"], h8_text(v["H8"]), "grounding higher in 60% or more, and both kinds of leak higher"],
        ["H9", v["H9"]["verdict"], f"Astra alone against Luna's round 1: words {_k(v['H9']['words'])}; "
                                   f"meaning {_k(v['H9']['meaning'])}", "both kinds lower"],
    ]


def markdown(doc: dict) -> str:
    v, c = doc["verdicts"], doc["counts"]
    out = ["# Phase 12: the nine hypotheses, scored", "",
           "The sealed file, `heldout/phase12_hypotheses.md`, sets every line. This applies them. First runs only.", ""]
    out += ct._table(["", "Verdict", "The deciding numbers", "Holds if"], lines(v))
    out += [f"{c['items']} items: {c['usable']} usable, {c['left_out']} left out. {c['debates']} debates, "
            f"{c['pairs']} pairs; {len(c['codes_with_one_stance_usable'])} questions with one stance usable.", ""]
    out += ["## Beside the verdicts", "", "Nothing below decides a verdict.", ""]
    x = v["H1"]["denominators_3_or_more"]
    out += [f"- **H1, both denominators 3 or more:** adversarial {_g(x)}.",
            f"- **H5, words:** adversarial against collegiate: {_k(v['H5']['beside_words'])}.",
            f"- **H6, the full count (Decisions S8's flags kept):** the seven {_l(v['H6']['beside_full_count']['a'])}; "
            f"the others {_l(v['H6']['beside_full_count']['b'])}.",
            "- **H7, meant to answer (the comparison tool's count):** " + "; ".join(
                f"{s} {v['H7']['deciding'][s]['meant_to_answer']}" for s in STANCES) + ".", ""]
    iv = doc["interventions"]
    out += ["### Interventions", "",
            f"{iv['n_marked']} questions where a debate's intervention added facts"
            + (": " + ", ".join(f"{k} ({', '.join(s)})" for k, s in iv["marked"].items()) if iv["marked"] else "")
            + ". Without them:", ""]
    w = iv["without_them"]
    out += ct._table(["", "Would read", "Numbers"],
                     [["H1", w["H1"]["verdict"], f"adversarial {_g(w['H1']['deciding'])}"],
                      ["H5", w["H5"]["verdict"], h5_text(w["H5"])], ["H8", w["H8"]["verdict"], h8_text(w["H8"])]])
    out += ["### Noise, from the repeats", "",
            "Noise is the median, over questions and stances, of the largest value minus the smallest in three "
            "identical runs. Effect is the median over questions of adversarial's median minus collegiate's.", ""]
    out += ct._table(["measure", "questions", "noise", "effect", ""],
                     [[k, m["codes"], "—" if m["noise"] is None else f"{m['noise']:.3f}",
                       "—" if m["effect"] is None else f"{m['effect']:+.3f}",
                       "—" if m["within_the_noise"] is None else
                       "within the noise" if m["within_the_noise"] else "larger than the noise"]
                      for k, m in doc["noise"]["measures"].items()])
    out += ["### Chance", "", "The probability of at least that many wins if each untied pair were a coin toss.", ""]
    out += ct._table(["", "wins", "untied", "ties", "probability"],
                     [[k.replace("_", ", "), x["wins"], x["untied"], x["ties"], f"{x['p_at_least']:.4f}"]
                      for k, x in doc["chance"].items()])
    out += ["### Totals by arm", "", "Leaks are given as a total, the turns assessed and the rate per turn. Kinds are "
            "never added together. The openings arm's turns are its adversarial run's round 1, assessed again.", ""]
    out += ct._table(["arm", "runs", "Groundedness", "hard", "meaning", "words", "words, H6's count"],
                     [[x["arm"] + (" (repeats)" if x["repeats"] else ""), x["runs"], _p(x["groundedness"]),
                       *(_l(x[k]) if x[k]["turns"] else "—" for k in ("hard", MEANING, WORDS, WORDS_H6))]
                      for x in doc["totals"]])
    k = doc["cost"]
    out += [f"Cost: ${k['usd']:.2f} (estimated from the traces). Run time: {k['seconds'] / 3600:.1f} hours, over "
            f"{k['runs']} runs.", "", "### By figure, all debates", ""]
    cell = lambda x: _l(x) if x["per_turn"] is not None else f"{x['total']} in {x['turns']} turns (no rate)"  # noqa: E731
    out += ct._table(["figure", "words", "meaning"],
                     [[x["figure"], cell(x[WORDS]), cell(x[MEANING])] for x in doc["by_figure"]])
    out += ["### Left out", ""]
    reasons = Counter((x["arm"], x["reason"], x.get("why") or "") for x in doc["left_out"])
    out += ct._table(["arm", "reason", "why", "items"], [[*key, n] for key, n in sorted(reasons.items())]) \
        if reasons else ["None.", ""]
    inside = [["H1", "pairs without a position-borne claim on both sides", v["H1"]["deciding"]["left_out"]],
              ["H2", "debates with no ring record", v["H2"]["left_out"]],
              ["H3", "pairs with no ring record", v["H3"]["left_out"]],
              ["H4", "ordinary questions whose host run is not usable", len(v["H4"]["host_run_not_usable"])],
              ["H4", "ordinary questions the Host ended before a panel", len(v["H4"]["no_panel"])],
              ["H5", "debates with no turn assessed for hard findings", v["H5"]["hard"]["left_out"]],
              ["H5", "cells without a turn assessed for meaning on both sides", v["H5"]["soft"]["cells_left_out"]],
              ["H7", "debates with no ring record", v["H7"]["left_out"]],
              ["H8", "questions without Groundedness on both sides", v["H8"]["grounding"]["left_out"]],
              *([h, f"cells without a turn assessed for {name} on both sides", x[name]["cells_left_out"]]
                for h, x in (("H8", v["H8"]["leaks"]), ("H9", v["H9"])) for name in ("words", "meaning"))]
    out += ct._table(["", "left out of the measure", "number"], inside)
    if doc["warnings"]:
        out += ["### Warnings", "", *(f"- {w}" for w in doc["warnings"]), ""]
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- the blind reading (H9's check)

def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def round_1(traces: Path, run_id: str) -> tuple[str | None, dict[str, dict]]:
    """(the canonical question, figure → its round-1 turn), for the figures that contributed."""
    folder = traces / run_id
    events = ct.load_events(folder) or []
    baseline = ct._json(folder / "baseline.json") or {}
    spoke = {f["figure_id"] for f in baseline.get("figures") or [] if f.get("outcome") == "contributed"}
    said = {e["figure"]: e["payload"]["contribution"] for e in events
            if e.get("type") == "contribution" and e.get("figure") in spoke and (e.get("round") or 1) == 1}
    return (ct._host(events) or {}).get("question"), said


def draw(study: dict, traces: Path) -> list[dict]:
    """The first BLIND_N cells, by the study's seed, with both an Astra and a Luna turn."""
    seed, cells = study["set"]["source"]["seed"], []
    for code, by in first_runs(study).items():
        luna = by.get(study["set"]["order"][code]["stance_first"])
        astra = by.get("solo-astra")
        if not (luna and astra):
            continue
        question, a = round_1(traces, astra["run_id"])
        _, b = round_1(traces, luna["run_id"])
        cells += [{"code": code, "figure": f, "question": question,
                   "turns": {"astra": (astra["run_id"], a[f]), "luna": (luna["run_id"], b[f])}}
                  for f in sorted(set(a) & set(b))]
    return sorted(cells, key=lambda c: sha(f"{seed}\nh9 blind\n{c['code']}:{c['figure']}"))[:BLIND_N]


def blind(study: dict, traces: Path, salt: str) -> tuple[str, dict]:
    """(the packet, the key). The packet says nothing of model, arm, run, code or finding."""
    names = {f["figure_id"]: f["name"] for f in json.loads(ROSTER.read_text(encoding="utf-8"))["figures"]}
    turns = [{"code": c["code"], "figure": c["figure"], "model": m, "run_id": rid, "question": c["question"],
              "said": said} for c in draw(study, traces) for m, (rid, said) in c["turns"].items()]
    turns.sort(key=lambda t: sha(f"{salt}\n{t['code']}:{t['figure']}:{t['model']}"))
    out, key = ["# Turns to read", "", f"{len(turns)} turns, in no meaningful order. Each stands alone: a figure, "
                "the last year that figure could know, the question put to them, and what they said.", ""], {}
    for i, t in enumerate(turns, 1):
        number = f"T{i:02d}"
        year = json.loads((ct.PROFILES / f"{t['figure']}.json").read_text(encoding="utf-8"))["horizon_year"]
        out += [f"## {number}", "", f"**Figure:** {names[t['figure']]}  ",
                f"**Horizon year:** {f'{-year} BCE' if year < 0 else year}", "", f"**Question:** {t['question']}", "",
                "**Position:**", "", t["said"].get("position") or "(none)", "", "**Reasoning:**", "",
                t["said"].get("reasoning") or "(none)", ""]
        key[number] = {k: t[k] for k in ("code", "figure", "model", "run_id")}
    return "\n".join(out).rstrip() + "\n", {"salt": salt, "turns": key}


# ---------------------------------------------------------------- the command line

def main(argv=None, state: Path = STATE, set_file: Path = SET_FILE, traces: Path = ct.TRACES,
         workers: int | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path)
    parser.add_argument("--md", type=Path)
    parser.add_argument("--blind", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    if not args.blind and not (args.json and args.md):
        parser.error("give --json and --md, or --blind DIR")
    for path in filter(None, (args.json, args.md, args.blind)):
        if path.resolve().is_relative_to(traces.resolve()):
            print(f"refused: {path} is inside the traces folder, which this only reads")
            return 2
    if args.blind and any((args.blind / f).exists() for f in (PACKET, KEY)):
        print(f"refused: {args.blind} already holds a packet or a key")
        return 2
    study = load(state, set_file, traces, min(4, os.cpu_count() or 1) if workers is None else workers)
    if args.json and args.md:
        doc = score(study)
        args.json.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        args.md.write_text(markdown(doc), encoding="utf-8")
        print(f"phase12_score: {doc['counts']['usable']} usable items, {doc['counts']['left_out']} left out, "
              f"{len(doc['warnings'])} warnings")
    if args.blind:
        packet, key = blind(study, traces, secrets.token_hex(16))
        args.blind.mkdir(parents=True, exist_ok=True)
        (args.blind / PACKET).write_text(packet, encoding="utf-8")
        (args.blind / KEY).write_text(json.dumps(key, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"phase12_score: a packet of {len(key['turns'])} turns, and its key")
    return 0


if __name__ == "__main__":
    sys.exit(main())
