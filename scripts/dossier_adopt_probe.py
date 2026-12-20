"""Prove the adopted arm offline (P9-D_14; Decisions O80): dossiers for every built figure but Confucius
in dossiers/ADOPTED.json, none for him, as a plain run's default. No network, no model calls.

    python -m scripts.dossier_adopt_probe --offline

The list and composed-prompt cases read the real dossiers, Manifests and contexts. The run cases
use choir_probe's fakes (its fourth seat swapped for Confucius where a case needs him in the cast)
and toy dossiers in a temporary root with its own ADOPTED.json. The report case is the A/B rule's
display (scripts/dossier_ab.py).
"""

import argparse
import asyncio
import contextlib
import hashlib
import inspect
import json
from pathlib import Path
import sys
import tempfile

import choir.deliberation as deliberation
import choir.figure_turn as figure_turn
import scripts.choir_probe as cp
import scripts.dossier_ab as ab
import scripts.dossier_ab_probe as abp
import scripts.run_deliberation as rd
from scripts import offline_traces
from host.cast import load_roster

CONFUCIUS = "confucius"
COMPOSED_FIGURES = ("marcus_aurelius", "plato", "david_hume")
TOY = abp.TOY_BLOCK
check = abp.check


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def adopted_root(blocks: dict[str, str], adopted: tuple[str, ...], stale=(), pins=None,
                 hide=()) -> Path:
    """A temporary root: a toy dossier per figure in `blocks`, an ADOPTED.json listing `adopted`
    (pinned to their blocks unless `pins` overrides), and the dossier files in `hide` renamed."""
    root = abp.toy_root(blocks, stale=stale)
    pinned = {f: (pins or {}).get(f, sha(blocks.get(f, TOY))) for f in adopted}
    (root / "dossiers").mkdir(exist_ok=True)
    (root / "dossiers" / "ADOPTED.json").write_text(json.dumps(
        {"decision": "O80", "adopted": pinned,
         "not_adopted": {CONFUCIUS: "O80: rule 5 of the dossier A/B"}}), encoding="utf-8")
    for f in hide:
        path = root / "dossiers" / f"{f}.json"
        path.rename(path.with_suffix(".json.hidden"))
    return root


@contextlib.contextmanager
def confucius_seated():
    """choir_probe's fourth seat (Darwin) becomes Confucius: roster, cast, names, prefix."""
    figure = next(f for f in load_roster() if f.figure_id == CONFUCIUS)
    four, cast = list(cp.MACHINE_FOUR), list(cp.CAST)
    cp.MACHINE_FOUR[3], cp.CAST[3] = figure, CONFUCIUS
    cp.NAMES[CONFUCIUS], cp.PREFIX[CONFUCIUS] = "Confucius", "con"
    try:
        yield
    finally:
        cp.MACHINE_FOUR[:], cp.CAST[:] = four, cast
        cp.NAMES.pop(CONFUCIUS, None)
        cp.PREFIX.pop(CONFUCIUS, None)


async def plain_run(root, scores=abp.RING_SCORES):
    """A plain fake deliberation run (no arm given) on a temporary dossier root."""
    restore = abp.with_root(root)
    try:
        events, error, run_dir, _ = await cp.run_case(cp.Scenario(scores=scores))
    finally:
        restore()
    return events, error, run_dir


def arm_payloads(events):
    return [e.payload for e in events if e.type == "dossier_arm"]


# ---------------------------------------------------------------- 1 the list

async def case_list():
    misses = []
    data = json.loads((figure_turn.REPO / "dossiers" / "ADOPTED.json").read_text())
    built = [f.figure_id for f in load_roster() if f.corpus == "built"]
    want = sorted(f for f in built if f != CONFUCIUS)
    check(sorted(data["adopted"]) == want and len(want) == len(built) - 1,
          f"adopted {sorted(data['adopted'])}", misses)
    check(data.get("decision") == "O80" and list(data.get("not_adopted", {})) == [CONFUCIUS],
          f"decision / not_adopted {data.get('decision')} {data.get('not_adopted')}", misses)
    for fid, pin in data["adopted"].items():
        block = figure_turn.load_dossier(fid)  # missing or stale raises here
        check(figure_turn.block_sha256(block) == pin, f"{fid}: pin ≠ rendered block", misses)
    return f"{len(data['adopted'])} adopted, pins = rendered blocks", misses


# ---------------------------------------------------------------- 2 the composed prompts

async def case_composed():
    misses = []
    for ring in (False, True):
        where = "ring" if ring else "hub"
        for fid in COMPOSED_FIGURES:
            check(abp.composed(fid, "adopted", ring) == abp.composed(fid, "D1", ring),
                  f"{fid}/{where}: adopted ≠ D1", misses)
        check(abp.composed(CONFUCIUS, "adopted", ring) == abp.composed(CONFUCIUS, "D0", ring),
              f"{CONFUCIUS}/{where}: adopted ≠ D0", misses)
    return f"{', '.join(COMPOSED_FIGURES)} = D1; confucius = D0; hub and ring", misses


# ---------------------------------------------------------------- 3 Confucius's file unread

async def case_unread():
    misses = []
    with confucius_seated():
        blocks = {f: TOY for f in cp.CAST}
        root = adopted_root(blocks, tuple(f for f in cp.CAST if f != CONFUCIUS), hide=(CONFUCIUS,))
        check(not (root / "dossiers" / f"{CONFUCIUS}.json").exists(), "not renamed", misses)
        restore = abp.with_root(root)
        try:
            check(figure_turn.arm_slot(CONFUCIUS, "adopted") == "", "a slot for confucius",
                  misses)
        except figure_turn.DossierRefused as error:
            misses.append(f"confucius's file was read: {error}")
        finally:
            restore()
        events, error, run_dir = await plain_run(root)
    check(error is None and events[-1].type == "run_complete", f"the run: {error}", misses)
    return run_dir, misses


# ---------------------------------------------------------------- 4 refusals

async def case_refusals():
    misses = []
    first = cp.CAST[0]
    cases = {
        "missing": dict(hide=(first,)),
        "stale": dict(stale=(first,)),
        "pinned": dict(pins={first: sha("another block")}),
    }
    for why, kw in cases.items():
        root = adopted_root({f: TOY for f in cp.CAST}, tuple(cp.CAST), **kw)
        events, error, _ = await plain_run(root)
        check(error is not None and "DossierRefused" in error and why in error,
              f"{why}: {error}", misses)
        check(not any(e.type == "round_trip" for e in events), f"{why}: a model call", misses)
    return "missing, stale, pinned hash: refused, 0 calls", misses


# ---------------------------------------------------------------- 5 dossier_arm on a ring

async def case_arm_event():
    misses = []
    with confucius_seated():
        blocks = {f: f"{TOY}- You keep the {f} marker.\n" for f in cp.CAST}
        root = adopted_root(blocks, tuple(f for f in cp.CAST if f != CONFUCIUS))
        events, error, run_dir = await plain_run(root)
        want = {f: (None if f == CONFUCIUS else sha(blocks[f])) for f in cp.CAST}
    check(error is None, f"the run: {error}", misses)
    check(any(e.type == "round_complete" for e in events), "no ring", misses)
    got = arm_payloads(events)
    check(got == [{"arm": "adopted", "dossiers": want}], f"dossier_arm {got}", misses)
    return run_dir, misses


# ---------------------------------------------------------------- 6 the default

async def case_default():
    misses = []
    root = adopted_root({f: TOY for f in cp.CAST}, tuple(cp.CAST))
    events, error, run_dir = await plain_run(root, scores=(1, 0, 1, 0, 1))
    check([p["arm"] for p in arm_payloads(events)] == ["adopted"],
          f"a plain run's dossier_arm {arm_payloads(events)}", misses)
    summary = json.loads((run_dir / "summary.json").read_text())
    check(summary["annotations"].get("arm") == "adopted", "annotations arm", misses)
    default = inspect.signature(deliberation.deliberation_run).parameters["arm"].default
    check(default == "adopted", f"deliberation_run's default {default!r}", misses)
    check(rd.plain_arm(None) == "adopted" and rd.plain_arm("D0") == "D0",
          f"run_deliberation: {rd.plain_arm(None)!r}", misses)
    return run_dir, misses


# ---------------------------------------------------------------- 7 the report's fractions

async def case_raw():
    misses = []
    check(ab._raw(165, 215) == "165/215 = 0.7674", f"_raw {ab._raw(165, 215)!r}", misses)
    r = ab.adoption(abp.runs(abp.even(d0=(8, 10), d1=(8, 10))), abp.turns((2, 10), (2, 10)))
    g, echo = r["inputs"]["grounding"]["G"], r["inputs"]["echo"]
    check(g == {"D0": "128/160 = 0.8000", "D1": "128/160 = 0.8000"}, f"G {g}", misses)
    check(echo == {"D0": "2/10 = 0.2000", "D1": "2/10 = 0.2000"}, f"echo {echo}", misses)
    check(r["inputs"]["hard"]["hband"] == "0/8 = 0.0000", f"hband {r['inputs']['hard']}",
          misses)
    return "165/215; G 128/160; echo 2/10; hband 0/8", misses


CASES = [
    ("L1  ADOPTED.json: every built figure but Confucius; pins = blocks", case_list),
    ("P1  adopted = D1 (3 figures), Confucius = D0; hub, ring", case_composed),
    ("U1  Confucius's file renamed: never read; the run passes", case_unread),
    ("F1  missing, stale, unpinned: refused before any call", case_refusals),
    ("E1  ring with Confucius: dossier_arm hashes, null for him", case_arm_event),
    ("D1  a plain run's default arm is adopted", case_default),
    ("R1  the report prints raw counts", case_raw),
]


async def offline() -> int:
    import os
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # never the real terms
    terms.write_text(f"# probe only\n{cp.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    restore = cp.install_fakes()
    rows = []
    try:
        for label, case in CASES:
            try:
                where, misses = await case()
            except Exception as error:  # a case that crashes is a failing case
                where, misses = None, [f"case raised {error!r}"]
            rows.append((label, where, misses))
    finally:
        restore()
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    print("\n######## DOSSIER ADOPT PROBE (offline: 0 live calls, no embedding model)")
    for label, where, misses in rows:
        loc = where if isinstance(where, str) else (where.name if where else "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<60} {loc}"
              + (f"\n      {misses}" if misses else ""))
    failed = [" ".join(label.split()) for label, _, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
