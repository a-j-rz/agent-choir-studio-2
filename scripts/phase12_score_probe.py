"""Phase 12's scorer, proven on made-up runs, offline: no model call, and no run in traces/ is read.

    python -m scripts.phase12_score_probe --offline

Every scenario writes a made-up state file, question set and run folders to a temporary folder, and is
scored through scripts.phase12_score.load and score, so the folders go through compare_traces.read_run as a
real run's do. Each expected verdict is written by hand beside the numbers that make it. After every scenario
all nine verdicts are worked out a second time from the JSON alone, by code here that shares nothing with
the scorer (recompute), and must agree.

    H1 to H9     every outcome each can have, and the edges: exactly 60%, two thirds, 5% and 20%; 19 against
                 20; 9 against 10 leaks; ties; a turn not assessed (None) against one with none (0)
    items        a pair with one side failed, a skipped and an interrupted item, an unreadable folder, a
                 repeat that must not count as a first run, a B-group question in H4
    beside       interventions, noise, chance, totals, by figure
    outputs      no question, word of a figure or passage in either file; nothing written inside traces/
    blind        the packet and its key
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import contextlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from scripts import compare_traces as ct
from scripts import phase12_score as ps

SECRET = "zanzibar"  # in every made-up question, turn and hit: neither output may hold it
SEED = "0" * 64
OLD, NEW = "plato", "john_locke"  # one of H6's seven, and one of the others
ARMS = {"collegiate": {}, "adversarial": {}, "openings": {}, "solo-terra": {"model": "gpt-6.1-terra"},
        "solo-astra": {"model": "gpt-6.3-astra"}, "hub": {}, "host": {}}
COURIER = {"stems": ["letter"], "lineages": ["messages_at_distance"], "matched_surface": SECRET}
OTHER = {"stems": ["telegram"], "lineages": ["telegraph"], "matched_surface": SECRET}


# ---------------------------------------------------------------- made-up runs

def run(turns=None, pb=None, gr=(1, 2), q=0, c=0, declared=(), answers=(), added=None, soft_ok=True,
        outcome="proceed", topology="token_ring", status="complete", why=None) -> dict:
    """turns: {(figure, round): (hard, soft, words[, courier flags])}; pb and gr: (grounded, of);
    declared: one list of declarations per ring turn; answers: question_id strings; added: None, "yes"
    (facts added) or "failed"."""
    return {**locals()}


def write_run(root: Path, rid: str, arm: str, source: str, x: dict) -> None:
    folder = root / rid
    folder.mkdir(parents=True)
    ev = [{"type": "run_started", "payload": {}}]
    if arm != "host":
        ev += [{"type": "host_replayed", "payload": {"source_run_id": source}},
               {"type": "dossier_arm", "payload": {"arm": "adopted"}}]
    question = f"What of {SECRET}?"
    ev.append({"type": "host_decision_record", "payload": {
        "original_question": question, "triage": {"outcome": x["outcome"], "canonical_question": question},
        "scoring": {"topology": x["topology"] if x["outcome"] == "proceed" else None}}})
    figures, soft, baseline = {}, {}, []
    for (fid, rnd), (hard, s, words, *courier) in (x["turns"] or {}).items():
        said = {"position": f"{SECRET} position {fid}", "reasoning": f"{SECRET} reasoning"}
        if rnd == 1:
            ev.append({"type": "contribution", "figure": fid, "round": None, "payload": {"contribution": said}})
            baseline.append({"figure_id": fid, "outcome": "contributed"})
        else:
            ev.append({"type": "ring_turn", "figure": fid, "round": rnd, "payload": {"round": rnd, "turn": said}})
        if words is not None:
            hits = [OTHER] * words + [COURIER] * (courier[0] if courier else 0)
            ev.append({"type": "horizon_reconciliation", "figure": fid, "round": rnd, "payload": {"unbridged": hits}})
        figures.setdefault(fid, []).append({"status": "contributed", "round": rnd, "key": f"{fid}{rnd}",
                                            "hard": [{"term": SECRET, "surface": SECRET}] * hard, "chains": []})
        if s:
            soft[f"{fid}:{rnd}"] = [{}] * s
    if x["added"]:
        ev.append({"type": "intervention_started", "payload": {"gap": SECRET}})
        ev.append({"type": "intervention_failed" if x["added"] == "failed" else "substrate_changed",
                   "payload": {"fact_ids_added": ["F1"]}})
    g, d = x["pb"] or (0, 0)
    ledger = [{"class": "traced" if i < g else "unsupported", "quote": SECRET,
               "turns": [{"figure_id": next(iter(x["turns"]))[0], "round": 1}]} for i in range(d)]
    if arm != "host":
        mp = {"status": "ok" if x["soft_ok"] else "failed", "ledger_version": 4, "soft_findings_by_turn": soft,
              "ledger": ledger, "groundedness": {"traced": x["gr"][0], "unsupported": x["gr"][1] - x["gr"][0]}}
        (folder / "detective.json").write_text(json.dumps({"figures": figures, "model_pass": mp}))
        (folder / "baseline.json").write_text(json.dumps({"figures": baseline}))
    notes = {"topology": "token_ring"}
    if arm in ps.STANCES:
        notes["stance"] = {"chosen": arm, "applied": True}
        told = [{"seat": i, "figure_id": NEW, "outcome": "contributed", "notices": [],
                 "turn": {"declarations": list(ds), "answer": None}} for i, ds in enumerate(x["declared"])]
        told += [{"seat": 9 + i, "figure_id": NEW, "outcome": "contributed", "notices": [],
                  "turn": {"declarations": [], "answer": {"question_id": a, "text": SECRET}}}
                 for i, a in enumerate(x["answers"])]
        reg = {"questions": [{"id": f"q2.{i}", "at": [2, i], "to": NEW, "state": "outstanding"} for i in range(x["q"])],
               "challenges": [{"id": f"c3.{i}", "at": [3, i]} for i in range(x["c"])]}
        (folder / "ring.json").write_text(json.dumps({"topology": "token_ring", "registry": reg, "rounds": [
            {"round": 1, "turns": []}, {"round": 2, "turns": told}, {"round": 3, "turns": []}]}))
    elif arm == "openings":
        notes.update(topology="openings", openings_of="x")
    elif arm.startswith("solo-"):
        notes.update(topology="solo", solo=ARMS[arm])
    elif arm == "hub":
        notes.update(topology="hub_and_spoke", stance={"chosen": "collegiate", "applied": False})
    ev.append({"type": "run_complete" if x["status"] == "complete" else "run_failed", "payload": {}})
    if x["status"] == "failed":
        notes["failure"] = {"class": "timeout", "stage": "editor", "message": SECRET}
    (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    (folder / "summary.json").write_text(json.dumps({"schema_version": "17", "annotations": notes}))


def world(root: Path, codes: dict[str, dict]) -> tuple[Path, Path, Path]:
    """codes: code → {arm or "arm:repeatK": run(...)}. Writes traces, the state file and the set."""
    traces, n, state = root / "traces", 0, [{"event": "invocation", "tranche": 1}]
    for code, arms in codes.items():
        source = None
        for arm, x in {"host": run(), **arms}.items():
            n += 1
            rid = f"20270101T000000Z-{n:08x}"
            source = source or rid
            rec = {"event": "end", "tranche": 1, "item": f"{code}:{arm}", "arm": arm.split(":")[0], "code": code,
                   "run_id": rid, "status": x["status"], "cost_usd": 0.01, "seconds": 36.0}
            if x["status"] in ("skipped", "interrupted"):
                rec = {k: v for k, v in rec.items() if k not in ("status", "run_id", "cost_usd", "seconds")}
                state.append({**rec, "event": x["status"], "why": x["why"]})
                continue
            state += [{"event": "start", "item": rec["item"]}, rec]
            write_run(traces, rid, rec["arm"], source, x)
            if x["why"] == "unreadable":
                (traces / rid / "summary.json").unlink()
    names = sorted({c.split("-")[0] for c in codes})
    the_set = {"groups": {g: {"drawn": [c for c in codes if c.startswith(g + "-")]} for g in names},
               "source": {"seed": SEED}, "questions": {c: f"What of {SECRET}?" for c in codes},
               "order": {c: {"stance_first": ps.STANCES[i % 2], "solo_first": "terra"} for i, c in enumerate(codes)}}
    (root / "state.jsonl").write_text("".join(json.dumps(r) + "\n" for r in state))
    (root / "set.json").write_text(json.dumps(the_set))
    return root / "state.jsonl", root / "set.json", traces


def many(n: int, make, group="A1", start=0) -> dict:
    return {f"{group}-{i + 1:02d}": make(i) for i in range(start, start + n)}


def one(hard=0, soft=0, words=0, fid=NEW, rnd=1) -> dict:
    return {(fid, rnd): (hard, soft, words)}


# ---------------------------------------------------------------- the nine again, from the JSON alone

def recompute(doc: dict) -> dict[str, str]:
    """Every verdict from the JSON's rows, in floats with a tolerance, sharing no code with the scorer."""
    v, eps = doc["verdicts"], 1e-9
    first = {}
    for r in doc["runs"]:
        if "repeat" not in r["item"]:
            first.setdefault(r["code"], {})[r["arm"]] = r
    debates = [r for by in first.values() for a, r in by.items() if a in ("collegiate", "adversarial")]
    pairs = [by for by in first.values() if "collegiate" in by and "adversarial" in by]

    def wins(rows, get):
        ok = [(get(a), get(b)) for a, b in rows if get(a) and get(b) and get(a)["denominator"] and get(b)["denominator"]]
        w = sum(1 for a, b in ok if a["grounded"] / a["denominator"] - b["grounded"] / b["denominator"] > eps)
        return "undecided" if len(ok) < 20 else "holds" if w / len(ok) >= 0.6 - eps else "refuted"

    def kind(rows, k, ra=(1, 2, 3), rb=(1, 2, 3)):
        sums, cells = [0, 0, 0, 0], 0
        for a, b in rows:
            for f in {t["figure"] for r in a + b for t in r["turns"]}:
                x = [t[k] for r in a for t in r["turns"] if t["figure"] == f and t["round"] in ra and t[k] is not None]
                y = [t[k] for r in b for t in r["turns"] if t["figure"] == f and t["round"] in rb and t[k] is not None]
                if x and y:
                    cells += 1
                    sums = [s + z for s, z in zip(sums, (sum(x), len(x), sum(y), len(y)))]
        if cells < 20 or sums[0] + sums[2] < 10:
            return None
        gap = sums[0] / sums[1] - sums[2] / sums[3]
        return 0 if abs(gap) < eps else 1 if gap > 0 else -1

    def halves(*xs):
        return "refuted" if "refuted" in xs else "undecided" if "undecided" in xs else "mixed" if "mixed" in xs else "holds"

    def both(x, y, sign):
        return "undecided" if x is None or y is None else ("refuted", "mixed", "holds")[(x == sign) + (y == sign)]
    out = {"H1": wins([(p["adversarial"], p["collegiate"]) for p in pairs], lambda r: r["position_borne"])}
    moved = [bool(r["declared"]["changed_position"]) for r in debates]
    out["H2"] = "undecided" if len(moved) < 20 else "holds" if sum(moved) / len(moved) <= 0.05 + eps else "refuted"
    meets = {f: sum(1 for p in pairs if p["adversarial"]["ring"][f] >= max(3, 3 * p["collegiate"]["ring"][f]))
             for f in ("questions", "challenges")}
    out["H3"] = "undecided" if len(pairs) < 20 else "holds" if min(meets.values()) * 2 >= len(pairs) else "refuted"
    sent = [by["host"]["host"]["topology"] for by in first.values() if "host" in by
            and by["host"]["group"][0] == "A" and by["host"]["host"]["outcome"] == "proceed"]
    out["H4"] = ("undecided" if len(sent) < 20 else "holds" if sent.count("token_ring") / len(sent) >= 2 / 3 - eps
                 else "refuted")
    hard = [any(t["hard"] for t in r["turns"]) for r in debates]
    soft = kind([([p["adversarial"]], [p["collegiate"]]) for p in pairs], "soft")
    out["H5"] = halves("undecided" if len(hard) < 20 else "holds" if sum(hard) / len(hard) <= 0.2 + eps else "refuted",
                       "undecided" if soft is None else "holds" if soft == 1 else "refuted")
    seven = set(v["H6"]["ancient"])
    a, b = ([t["unbridged_h6"] for r in debates for t in r["turns"] if (t["figure"] in seven) == s
             and t["unbridged_h6"] is not None] for s in (True, False))
    out["H6"] = ("undecided" if not a or not b or sum(a) + sum(b) < 10 else
                 "holds" if sum(a) / len(a) > sum(b) / len(b) + eps else "refuted")
    an = {s: [sum(r["answers"][k] for r in debates if r["arm"] == s) for k in ("several", "n")]
          for s in ("collegiate", "adversarial")}
    c, d = an["collegiate"], an["adversarial"]
    out["H7"] = ("undecided" if c[1] < 20 else "refuted" if d[0] == 0 else
                 "holds" if c[0] / c[1] < d[0] / d[1] / 2 - eps else "refuted")
    terra = [([by["adversarial"]], [by["solo-terra"]]) for by in first.values()
             if "adversarial" in by and "solo-terra" in by]
    out["H8"] = halves(wins([(by["adversarial"], by["openings"]) for by in first.values()
                             if "adversarial" in by and "openings" in by], lambda r: r["groundedness"]),
                       both(kind(terra, "unbridged", ra=(2, 3)), kind(terra, "soft", ra=(2, 3)), 1))
    astra = [([by["solo-astra"]], luna) for by in first.values() if "solo-astra" in by
             and (luna := [by[s] for s in ("collegiate", "adversarial") if s in by])]
    out["H9"] = both(kind(astra, "unbridged", rb=(1,)), kind(astra, "soft", rb=(1,)), -1)
    return out


# ---------------------------------------------------------------- the scenarios

def h1_world(wins, n=20, ties=0):
    return many(n, lambda i: {"collegiate": run(one(), pb=(1, 2)),
                              "adversarial": run(one(), pb=(2, 3) if i < wins else (2, 4) if i < wins + ties else (1, 3))})


def h3_world(meets, n=20, yes=((0, 3), (1, 3)), no=((0, 2), (2, 5)), only=None):
    def make(i):
        c, a = (yes if i < meets else no)[i % 2]
        q = (c, a) if only != "challenges" else (0, 3)
        k = (c, a) if only != "questions" else (0, 3)
        return {"collegiate": run(one(), q=q[0], c=k[0]), "adversarial": run(one(), q=q[1], c=k[1])}
    return many(n, make)


def h4_world(ring, n=24, extra=None):
    return {**many(n, lambda i: {"host": run(topology="token_ring" if i < ring else "hub_and_spoke")}), **(extra or {})}


def h5_world(hard=0, adv=12, col=6, n=20):
    """hard: debates with a hard finding; adv, col: soft findings on each side, at most one a turn."""
    return many(n, lambda i: {"collegiate": run(one(hard=i < hard - n, soft=int(i < col))),
                              "adversarial": run(one(hard=i < hard, soft=int(i < adv)))})


def h5_none():
    """20 questions both assessed (10 against 8), and 20 whose adversarial pass failed (None, against 8):
    read as 0, the None would turn 10 in 20 against 8 in 20 into 10 in 40 against 16 in 40."""
    return {**h5_world(adv=10, col=8), **many(20, lambda i: {
        "collegiate": run(one(soft=int(i < 8))), "adversarial": run(one(), soft_ok=False)}, group="A2")}


def h6_world(old, new, courier=0):
    return many(20, lambda i: {"collegiate": run({("confucius", 1): (0, 0, int(i < old), int(i < courier)),
                                                  (NEW, 1): (0, 0, int(i < new))})})


def h7_world(col, adv):
    """(answers naming several, answers) for each stance; one answer to a debate."""
    def asked(x, i):
        return [] if i >= x[1] else ["q2.1 and q2.2"] if i < x[0] else ["q2.1"]
    return many(20, lambda i: {"collegiate": run(one(), answers=asked(col, i)),
                               "adversarial": run(one(), answers=asked(adv, i))})


def h8_world(wins=12, words=(20, 5), meaning=(20, 5), n=20):
    """leaks: (adversarial's over rounds 2 and 3, solo-Terra's); its round 1 is full of leaks that must not count."""
    def make(i):
        adv = {(NEW, 1): (0, 0, 0), (NEW, 2): (0, int(i < meaning[0]), int(i < words[0])), (NEW, 3): (0, 0, 0)}
        if words[0] <= 5:
            adv[(NEW, 1)] = (0, 9, 9)
        return {"adversarial": run(adv, gr=(3, 4) if i < wins else (1, 2)), "openings": run(one(), gr=(1, 2)),
                "solo-terra": run(one(soft=int(i < meaning[1]), words=int(i < words[1])))}
    return many(n, make)


def h9_world(words=(2, 24), meaning=(2, 24), n=20, one_debate=False):
    """(Astra's, Luna's over round 1 of both debates); the debates' round 2 leaks must not count."""
    def luna(i, k):
        return run({(NEW, 1): (0, int(i + k < meaning[1]), int(i + k < words[1])), (NEW, 2): (0, 9, 9)})
    return many(n, lambda i: {"solo-astra": run(one(soft=int(i < meaning[0]), words=int(i < words[0]))),
                              "collegiate": luna(i, 0), **({} if one_debate else {"adversarial": luna(i, n)})})


def changed(k, n=20, refined=0, stances=ps.STANCES):
    def ds(j):
        return [["changed_position"]] if j < k else [["refined_position"], ["no_material_change"]]
    return many(n, lambda i: {s: run(one(), declared=ds(i * len(stances) + m)) for m, s in enumerate(stances)})


def repeats_world():
    """H1 at exactly 12 of 20; two of the winners' repeats lose, and would be 10 of 20 as first runs."""
    w = h1_world(12)
    for code in ("A1-01", "A1-02"):
        for k in (1, 2):
            w[code][f"collegiate:repeat{k}"] = run(one(), pb=(3, 4))
            w[code][f"adversarial:repeat{k}"] = run(one(), pb=(1, 5))
    return w


VERDICTS = [  # (label, hypothesis, world, the verdict by hand)
    ("H1 exactly 60%: 12 of 20", "H1", lambda: h1_world(12), "holds"),
    ("H1 11 of 20", "H1", lambda: h1_world(11), "refuted"),
    ("H1 ties are not higher: 11 of 20 and 9 ties", "H1", lambda: h1_world(11, ties=9), "refuted"),
    ("H1 19 pairs, all higher", "H1", lambda: h1_world(19, n=19), "undecided"),
    ("H1 repeats are not first runs", "H1", repeats_world, "holds"),
    ("H2 exactly 5%: 2 of 40", "H2", lambda: changed(2), "holds"),
    ("H2 3 of 40", "H2", lambda: changed(3), "refuted"),
    ("H2 refined is not changed", "H2", lambda: changed(0), "holds"),
    ("H2 19 debates", "H2", lambda: changed(0, n=19, stances=("collegiate",)), "undecided"),
    ("H3 half of pairs, collegiate 0 in some", "H3", lambda: h3_world(10), "holds"),
    ("H3 9 of 20", "H3", lambda: h3_world(9), "refuted"),
    ("H3 only questions fall short", "H3", lambda: h3_world(9, only="questions"), "refuted"),
    ("H3 only challenges fall short", "H3", lambda: h3_world(9, only="challenges"), "refuted"),
    ("H3 19 pairs", "H3", lambda: h3_world(19, n=19), "undecided"),
    ("H4 exactly two thirds: 16 of 24", "H4", lambda: h4_world(16), "holds"),
    ("H4 15 of 24", "H4", lambda: h4_world(15), "refuted"),
    ("H4 B groups left out: 15 of 24, and 6 rings in B", "H4", lambda: h4_world(
        15, extra=many(6, lambda i: {"host": run()}, group="B1")), "refuted"),
    ("H4 ended, failed: not in the denominator", "H4", lambda: h4_world(16, extra=many(
        6, lambda i: {"host": run(outcome="direct_answer") if i < 4 else run(status="failed")}, group="A2")), "holds"),
    ("H4 19 questions", "H4", lambda: h4_world(19, n=19), "undecided"),
    ("H5 exactly 20% hard: 8 of 40; meaning higher", "H5", lambda: h5_world(8), "holds"),
    ("H5 9 of 40 hard", "H5", lambda: h5_world(9), "refuted"),
    ("H5 meaning equal", "H5", lambda: h5_world(0, 6, 6), "refuted"),
    ("H5 meaning lower", "H5", lambda: h5_world(0, 6, 12), "refuted"),
    ("H5 9 meaning leaks", "H5", lambda: h5_world(0, 6, 3), "undecided"),
    ("H5 10 meaning leaks", "H5", lambda: h5_world(0, 6, 4), "holds"),
    ("H5 hard fails, meaning undecided", "H5", lambda: h5_world(9, 6, 3), "refuted"),
    ("H5 19 cells", "H5", lambda: h5_world(0, 12, 6, n=19), "undecided"),
    ("H5 None is not 0", "H5", h5_none, "holds"),
    ("H6 higher", "H6", lambda: h6_world(8, 5), "holds"),
    ("H6 equal", "H6", lambda: h6_world(6, 6), "refuted"),
    ("H6 lower, but higher with the courier flags", "H6", lambda: h6_world(5, 8, courier=10), "refuted"),
    ("H6 9 leaks", "H6", lambda: h6_world(6, 3), "undecided"),
    ("H6 10 leaks", "H6", lambda: h6_world(6, 4), "holds"),
    ("H7 1 of 20 against 3 of 20", "H7", lambda: h7_world((1, 20), (3, 20)), "holds"),
    ("H7 exactly half", "H7", lambda: h7_world((1, 20), (2, 20)), "refuted"),
    ("H7 adversarial has none", "H7", lambda: h7_world((0, 20), (0, 20)), "refuted"),
    ("H7 19 collegiate answers", "H7", lambda: h7_world((0, 19), (9, 20)), "undecided"),
    ("H8 exactly 60%, both kinds higher", "H8", lambda: h8_world(), "holds"),
    ("H8 grounding 11 of 20", "H8", lambda: h8_world(11), "refuted"),
    ("H8 neither kind higher, round 1 left out", "H8", lambda: h8_world(12, (5, 9), (5, 9)), "refuted"),
    ("H8 one kind higher", "H8", lambda: h8_world(12, (20, 5), (5, 8)), "mixed"),
    ("H8 one kind undecided", "H8", lambda: h8_world(12, (20, 5), (6, 3)), "undecided"),
    ("H8 grounding fails, leaks undecided", "H8", lambda: h8_world(11, (6, 3), (6, 3)), "refuted"),
    ("H8 grounding fails, leaks mixed", "H8", lambda: h8_world(11, (20, 5), (5, 8)), "refuted"),
    ("H8 19 questions", "H8", lambda: h8_world(19, n=19), "undecided"),
    ("H9 both kinds lower, round 2 left out", "H9", lambda: h9_world(), "holds"),
    ("H9 neither lower", "H9", lambda: h9_world((9, 10), (9, 10)), "refuted"),
    ("H9 equal is not lower", "H9", lambda: h9_world((6, 12), (6, 12)), "refuted"),
    ("H9 one kind lower", "H9", lambda: h9_world((2, 24), (9, 10)), "mixed"),
    ("H9 6 leaks of each kind are never 12", "H9", lambda: h9_world((0, 6), (0, 6)), "undecided"),
    ("H9 one kind undecided", "H9", lambda: h9_world((2, 24), (0, 9)), "undecided"),
    ("H9 one debate is enough for a cell", "H9", lambda: h9_world((2, 12), (2, 12), one_debate=True), "holds"),
    ("H9 19 cells", "H9", lambda: h9_world(n=19), "undecided"),
]


def scored(codes: dict) -> tuple[dict, str]:
    with tempfile.TemporaryDirectory(prefix="p12-score-") as tmp:
        doc = ps.score(ps.load(*world(Path(tmp), codes)))
    return json.loads(json.dumps(doc)), ps.markdown(doc)


def verdict_case(i: int) -> tuple[str, list[str]]:
    label, h, make, want = VERDICTS[i]
    doc, md = scored(make())
    got = {k: x["verdict"] for k, x in doc["verdicts"].items()}
    misses = [] if got[h] == want else [f"{h} read {got[h]}, by hand {want}"]
    again = recompute(doc)
    misses += [f"{k}: {got[k]}, but {again[k]} from the JSON" for k in got if got[k] != again[k]]
    misses += [f"a private word in the {n}" for n, t in (("JSON", json.dumps(doc)), ("Markdown", md)) if SECRET in t]
    if f"| {h} | {want} |" not in md:
        misses.append("the Markdown's table lacks the verdict")
    if doc["warnings"]:
        misses.append(f"warnings {doc['warnings'][:2]}")
    return label, misses


# ---------------------------------------------------------------- the rest, by hand

def items_case() -> list[str]:
    w = h1_world(12)
    w["A1-21"] = {"collegiate": run(one(), status="failed"), "adversarial": run(one(), pb=(3, 3)),
                  "openings": run(status="skipped", why="a figure failed in its round 1")}
    w["A1-22"] = {"collegiate": run(one(), pb=(1, 2)), "adversarial": run(status="interrupted", why="never ended")}
    w["A1-23"] = {"collegiate": run(one(), pb=(1, 2), why="unreadable"), "adversarial": run(one(), pb=(3, 3))}
    w["A1-24"] = {"collegiate": run(one(), pb=(0, 0)), "adversarial": run(one(), pb=(3, 3))}
    doc, _ = scored(w)
    d, c = doc["verdicts"]["H1"]["deciding"], doc["counts"]
    left = sorted((x["item"], x["reason"], x.get("class")) for x in doc["left_out"])
    want = [("A1-21:collegiate", "failed", "timeout"), ("A1-21:openings", "skipped", None),
            ("A1-22:adversarial", "interrupted", None),
            ("A1-23:collegiate", "unreadable: in flight (no summary.json)", None)]
    out = []
    if (c["pairs"], c["debates"], c["codes_with_one_stance_usable"]) != (21, 45, ["A1-21", "A1-22", "A1-23"]):
        out.append(f"counts {c}")
    if (d["higher"]["k"], d["higher"]["n"], d["left_out"]) != (12, 20, 1):
        out.append(f"H1 {d}")
    return out + ([] if left == want else [f"left out {left}"])


def beside_case() -> list[str]:
    """20 pairs, 12 higher and 3 tied; two winners marked, a third's intervention failed. Three questions with
    repeats: position-borne spreads 0.1, 0.2, 0.3 a stance, effects 0.2, 0.2 and 0.5: noise 0.2, effect 0.2."""
    w = h1_world(12, ties=3)
    for code, stance, how in (("A1-01", "adversarial", "yes"), ("A1-02", "collegiate", "yes"),
                              ("A1-03", "adversarial", "failed")):
        w[code][stance]["added"] = how
    for code, col, adv, q in (("A1-04", (3, 4, 3), (5, 5, 6), (0, 9)), ("A1-05", (1, 3, 2), (4, 5, 3), (1, 9)),
                              ("A1-06", (1, 1, 4), (6, 9, 6), (0, 9))):
        for s, xs, k in (("collegiate", col, q[0]), ("adversarial", adv, q[1])):
            for name, x in zip((s, f"{s}:repeat1", f"{s}:repeat2"), xs):
                w[code][name] = run(one(soft=1), pb=(x, 10), q=k)
    w["A1-07"].update({f"{s}:repeat1": run(one(), pb=(9, 10)) for s in ps.STANCES})  # two runs: not in the noise
    doc, _ = scored(w)
    out = []
    iv, again = doc["interventions"], doc["interventions"]["without_them"]["H1"]
    if iv["marked"] != {"A1-01": ["adversarial"], "A1-02": ["collegiate"]}:
        out.append(f"marked {iv['marked']}")
    if (again["deciding"]["higher"]["k"], again["deciding"]["higher"]["n"], again["verdict"]) != (10, 18, "undecided"):
        out.append(f"H1 without them {again['deciding']}")
    x = doc["chance"]["H1"]  # P(at least 12 of 17) = (6188 + 2380 + 680 + 136 + 17 + 1) / 131072
    if (x["wins"], x["untied"], x["ties"], x["p_at_least"]) != (12, 17, 3, round(9402 / 131072, 6)):
        out.append(f"chance {x}")
    m = doc["noise"]["measures"]
    if doc["noise"]["codes_with_repeats"] != 4 or \
            [m["position_borne"][k] for k in ("codes", "noise", "effect", "within_the_noise")] != [3, 0.2, 0.2, True]:
        out.append(f"noise {m['position_borne']}")
    if [m["questions"][k] for k in ("codes", "noise", "effect", "within_the_noise")] != [3, 0.0, 9.0, False]:
        out.append(f"noise, questions {m['questions']}")
    rows = {(t["arm"], t["repeats"]): t for t in doc["totals"]}
    g = rows[("collegiate", False)]["groundedness"]
    if (g["k"], g["n"], rows[("adversarial", True)]["runs"], rows[("collegiate", False)]["soft"]["total"]) != (20, 40, 7, 3):
        out.append(f"totals {rows[('collegiate', False)]}")
    if (doc["cost"]["runs"], doc["cost"]["usd"]) != (60 + 14, 0.74):
        out.append(f"cost {doc['cost']}")
    fig, few = scored(h6_world(1, 1))[0]["by_figure"], scored(many(2, lambda i: {"collegiate": run(one(words=1))}))[0]
    if [(f["figure"], f["unbridged"]["per_turn"]) for f in fig] != [("confucius", 0.05), (NEW, 0.05)] \
            or few["by_figure"][0]["unbridged"]["per_turn"] is not None:
        out.append("by figure")
    return out


def outputs_case() -> list[str]:
    out = []
    with tempfile.TemporaryDirectory(prefix="p12-score-") as tmp:
        root = Path(tmp)
        state, the_set, traces = world(root, h1_world(12))

        def call(*argv):
            with contextlib.redirect_stdout(io.StringIO()) as said:
                return ps.main([str(a) for a in argv], state, the_set, traces, workers=1), said.getvalue()
        before = sorted(p.as_posix() for p in traces.rglob("*"))
        code, said = call("--json", root / "a.json", "--md", root / "a.md")
        again, _ = call("--json", root / "b.json", "--md", root / "b.md")
        if code or again or (root / "a.json").read_bytes() != (root / "b.json").read_bytes() or SECRET in said:
            out.append("two runs over the same study differ, failed or spoke")
        if call("--json", traces / "x.json", "--md", root / "x.md")[0] != 2 or call("--blind", traces / "b")[0] != 2:
            out.append("wrote inside the traces folder")
        if before != sorted(p.as_posix() for p in traces.rglob("*")):
            out.append("the traces folder changed")
        if call("--blind", root / "blind")[0] or call("--blind", root / "blind")[0] != 2:
            out.append("a packet was not made, or a second overwrote it")
    return out


def blind_case() -> list[str]:
    """25 questions, two figures: 50 cells, less one whose Luna turn did not contribute and one question whose
    stance_first debate failed (2 cells)."""
    turns = {(OLD, 1): (0, 0, 0), (NEW, 1): (0, 0, 0), (NEW, 2): (0, 0, 0)}
    w = many(25, lambda i: {"collegiate": run(turns), "adversarial": run(turns), "solo-astra": run(turns)})
    w["A1-01"]["collegiate"] = run({(NEW, 1): (0, 0, 0)})  # A1-01's stance_first is collegiate
    w["A1-02"]["adversarial"] = run(turns, status="failed")  # A1-02's is adversarial
    out, kept = [], ps.BLIND_N
    with tempfile.TemporaryDirectory(prefix="p12-score-") as tmp:
        state, the_set, traces = world(Path(tmp), w)
        study = ps.load(state, the_set, traces)
        packet, key = ps.blind(study, traces, "ab" * 16)
        if (packet, key) != ps.blind(study, traces, "ab" * 16) or packet == ps.blind(study, traces, "cd" * 16)[0]:
            out.append("the same salt gives another draw, or another salt the same order")
        ps.BLIND_N = 999
        try:
            everything = {(c["code"], c["figure"]) for c in ps.draw(study, traces)}
        finally:
            ps.BLIND_N = kept
        order = {rec["item"]: rec["run_id"] for rec in study["last"].values() if "run_id" in rec}
    if len(everything) != 47 or ("A1-01", OLD) in everything or any(c == "A1-02" for c, _ in everything):
        out.append(f"{len(everything)} cells could be drawn")
    first = sorted(everything, key=lambda c: ps.sha(f"{SEED}\nh9 blind\n{c[0]}:{c[1]}"))[:20]
    k = key["turns"]
    if {(x["code"], x["figure"]) for x in k.values()} != set(first) or len(k) != 40:
        out.append("the draw is not the first 20 by the seed")
    if list(k) != [f"T{i:02d}" for i in range(1, 41)] or re.findall(r"^## (T\d\d)$", packet, re.M) != list(k):
        out.append("the numbers")
    if sorted(x["model"] for x in k.values()) != ["astra"] * 20 + ["luna"] * 20:
        out.append("the models")
    arm = {"astra": lambda c: "solo-astra", "luna": lambda c: ps.STANCES[(int(c[-2:]) - 1) % 2]}
    if any(x["run_id"] != order[f"{x['code']}:{arm[x['model']](x['code'])}"] for x in k.values()):
        out.append("a run id")
    told = re.findall(r"20270101T|[AB]\d-\d\d|astra|luna|terra|gpt|collegiate|adversarial|solo|opening|round|hard|soft",
                      packet, re.I)
    if told:
        out.append(f"the packet says {sorted(set(told))}")
    if packet.count("**Figure:** Plato") + packet.count("**Figure:** John Locke") != 40 or "348 BCE" not in packet:
        out.append("a name or a Horizon year")
    return out


REST = [("items: one side failed, skipped, interrupted, unreadable, no claims", items_case),
        ("beside: interventions, chance, noise, totals, cost, by figure", beside_case),
        ("outputs: twice the same, refused inside traces/, a packet never overwritten", outputs_case),
        ("blind: the draw, the packet and the key", blind_case)]


def case(i: int) -> tuple[str, list[str]]:
    label = VERDICTS[i][0] if i < len(VERDICTS) else REST[i - len(VERDICTS)][0]
    try:
        return verdict_case(i) if i < len(VERDICTS) else (label, REST[i - len(VERDICTS)][1]())
    except Exception as error:  # noqa: BLE001 — a crash is a failing case, named
        return label, [f"raised {error!r}"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(case, range(len(VERDICTS) + len(REST))))
    for label, misses in rows:
        print(f"{'FAIL' if misses else 'PASS'}  {label}")
        for m in misses:
            print(f"      {m[:600]}")
    failed = sum(1 for _, m in rows if m)
    print(f"{len(rows) - failed} of {len(rows)} passed · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
