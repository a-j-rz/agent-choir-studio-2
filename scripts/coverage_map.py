"""The coverage map: lineages by Library of Congress main class, and lineage × tradition research.

    python -m scripts.coverage_map             # the map, as text
    python -m scripts.coverage_map --json      # the same, as JSON
    python -m scripts.coverage_map --selftest  # synthetic lineages; reads no file

Reads horizons/lineages, traditions.json and profiles; writes nothing. Each lineage × tradition
cell is in one of three states (horizon.cell_state, Decision D5):
  sense listed      a sense of the lineage lists the tradition in available_in, at any date
  researched, empty the tradition is in the lineage's `researched` and no sense lists it
  not researched    neither: nobody has looked
For each figure with a profile, its unresearched cells: its profile traditions, lineage by
lineage, that are not researched (horizon.unresearched). Same input, same bytes.
"""

import argparse
import json
import sys

from epistemic import horizon

STATES = ("sense_listed", "researched_empty", "not_researched")
SYMBOL = {"sense_listed": "S", "researched_empty": "r", "not_researched": "."}


def coverage(traditions, lineages, profiles) -> dict:
    ids = [t.tradition_id for t in traditions.traditions]
    ordered = sorted(lineages, key=lambda lin: lin.lineage_id)
    grid = [{"lineage_id": lin.lineage_id, "lcc_class": lin.lcc_class,
             "cells": {t: horizon.cell_state(lin, t) for t in ids}} for lin in ordered]
    totals = {s: sum(row["cells"][t] == s for row in grid for t in ids) for s in STATES}
    figures = []
    for profile in sorted(profiles, key=lambda p: p.figure_id):
        cells = horizon.unresearched(lineages, profile, traditions)
        figures.append({"figure_id": profile.figure_id,
                        "traditions": [t.tradition for t in profile.traditions],
                        "unresearched": len(cells), "cells": [list(c) for c in cells]})
    return {"lineages": len(grid), "traditions": ids,
            "by_class": {c: sum(lin.lcc_class == c for lin in lineages)
                         for c in sorted(horizon.LCC_CLASSES)},
            "grid": grid, "cells": len(grid) * len(ids), "totals": totals, "figures": figures}


def render(cmap: dict) -> str:
    ids = cmap["traditions"]
    out = [f"lineages: {cmap['lineages']} · traditions: {len(ids)} · cells: {cmap['cells']}",
           "", "lineages per LC main class:",
           "  " + "  ".join(f"{c} {n}" for c, n in cmap["by_class"].items()),
           "", "grid (S sense listed · r researched, empty · . not researched):"]
    out += [f"  {i + 1}  {t}" for i, t in enumerate(ids)]
    width = max([len(r["lineage_id"]) for r in cmap["grid"]] + [7])
    out.append(f"  {'lineage':<{width}}  LC  " + " ".join(str(i + 1) for i in range(len(ids))))
    for row in cmap["grid"]:
        out.append(f"  {row['lineage_id']:<{width}}  {row['lcc_class']:<2}  "
                   + " ".join(SYMBOL[row["cells"][t]] for t in ids))
    out += ["", "totals: " + " · ".join(f"{s} {n}" for s, n in cmap["totals"].items()), "",
            "unresearched cells, by figure with a profile:"]
    for f in cmap["figures"]:
        out.append(f"  {f['figure_id']} ({', '.join(f['traditions'])}): {f['unresearched']}")
        out += [f"    {lineage} × {tradition}" for lineage, tradition in f["cells"]]
    return "\n".join(out) + "\n"


def to_json(cmap: dict) -> str:
    return json.dumps(cmap, indent=2, ensure_ascii=False) + "\n"


# ---- selftest: synthetic tree ----

def _sense(lineage_id, name, tradition):
    return {"sense_id": f"{lineage_id}.{name}", "label": name, "summary": name,
            "available_in": [{"tradition": tradition, "from": 1900, "precision": "century"}],
            "prerequisites": [], "terms": [name], "markers": [], "hazards": [],
            "sources": [{"citation": "selftest", "note": "synthetic"}], "confidence": "low"}


def _lineage(lineage_id, lcc, senses, researched=None):
    data = {"schema_version": "1", "lineage_id": lineage_id, "label": lineage_id,
            "lcc_class": lcc, "wikidata": None,
            "senses": [_sense(lineage_id, n, t) for n, t in senses]}
    if researched is not None:
        data["researched"] = researched
    return horizon.Lineage.model_validate(data)


def _toy():
    traditions = horizon.TraditionList.model_validate({"schema_version": "1", "traditions": [
        {"tradition_id": t, "label": t} for t in ("west", "east", "south")]})
    lineages = [_lineage("alpha", "B", [("one", "west")], researched=["east"]),
                _lineage("beta", "Q", [("two", "east")])]
    profile = horizon.Profile.model_validate({
        "schema_version": "1", "figure_id": "toy", "lived": {"born": 1, "died": 2},
        "horizon_year": 2, "horizon_year_basis": "x", "milieu": "x",
        "traditions": [{"tradition": t, "basis": "x", "confidence": "low"}
                       for t in ("west", "south")],
        "exceptions": [], "oracle_epoch": "x"})
    return traditions, lineages, profile


def _case(label, ok, detail=""):
    print(f"  {label:<66} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def selftest():
    failures = 0
    traditions, lineages, profile = _toy()
    cmap = coverage(traditions, lineages, [profile])
    cells = {r["lineage_id"]: r["cells"] for r in cmap["grid"]}
    expected = {"alpha": {"west": "sense_listed", "east": "researched_empty",
                          "south": "not_researched"},
                "beta": {"west": "not_researched", "east": "sense_listed",
                         "south": "not_researched"}}
    failures += _case("(a) the three states, cell by cell", cells == expected, str(cells))
    failures += _case("(b) a tradition in no sense and not in researched is not researched",
                      horizon.cell_state(lineages[1], "south") == "not_researched")
    want = [["alpha", "south"], ["beta", "west"], ["beta", "south"]]
    got = cmap["figures"][0]["cells"]
    failures += _case("(c) the figure's unresearched cells, and only those",
                      got == want and cmap["figures"][0]["unresearched"] == 3, str(got))
    failures += _case("(d) all 21 class letters, zeros included",
                      list(cmap["by_class"]) == sorted(horizon.LCC_CLASSES)
                      and cmap["by_class"]["A"] == 0 and cmap["by_class"]["B"] == 1)
    unknown = [*lineages[:1], _lineage("gamma", "K", [("three", "west")], researched=["north"])]
    try:
        horizon.validate_set(traditions, unknown, None)
        failures += _case("(e) an unknown tradition in researched is refused", False,
                          "NOT REFUSED")
    except horizon.HorizonError as error:
        failures += _case("(e) an unknown tradition in researched is refused",
                          "north" in str(error), str(error))
    try:
        _lineage("delta", "K", [("four", "west")], researched=["east", "east"])
        failures += _case("(f) a duplicate in researched is refused", False, "NOT REFUSED")
    except Exception as error:
        failures += _case("(f) a duplicate in researched is refused",
                          "duplicate" in str(error), type(error).__name__)
    failures += _case("(g) researched defaults to empty",
                      lineages[1].researched == [])
    runs = [(render(coverage(*_toy()[:2], [_toy()[2]])), to_json(coverage(*_toy()[:2], [_toy()[2]])))
            for _ in range(2)]
    failures += _case("(h) two runs print identical bytes (text and JSON)",
                      runs[0] == runs[1])
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    cmap = coverage(*horizon.load_tree(horizon.HORIZONS_DIR))
    sys.stdout.write(to_json(cmap) if args.json else render(cmap))
