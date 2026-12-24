"""The senses map's data: docs/senses/data.json, generated from horizons/ only.

    python -m scripts.senses_map              # writes docs/senses/data.json
    python -m scripts.senses_map --check      # writes nothing; exit 1 (reason named) if stale
    python -m scripts.senses_map --selftest   # writes nothing; structure checks on the real tree

Deterministic: no timestamp, no commit hash, nothing machine-dependent, so two machines give
identical bytes. docs/senses/index.html fetches the file and draws every lineage, sense,
tradition and figure horizon from it. Zero model calls.

Shape (compact JSON):
  L  lineages in file-name order: {id, label, c: lcc_class, r: researched, s: senses}; each sense
     {id, l: label, u: summary, a: [[tradition, from, precision], ...], p: prerequisites,
     k: confidence}, all in stored order
  T  traditions.json's traditions list, unchanged
  F  one per profile, by horizon_year then figure_id: {id, n: display name, h: horizon_year,
     t: profile tradition ids, ti: traditions carried by inheritance (K16) that t does not name,
     in horizon.carried order, x: exceptions as stored, bt: len(breach_terms),
     lin: {lineage_id: [edge sense or null, edge via or null, {beyond id: bridge_distance},
     [unreached ids]]}}, from the compiled Horizon
  sources_sha256  over every input: repo-relative path, NUL, bytes, NUL, in sorted path order
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from epistemic import horizon

REPO = Path(__file__).resolve().parent.parent
HORIZONS = REPO / "horizons"
OUT = REPO / "docs" / "senses" / "data.json"


def inputs(horizons=HORIZONS):
    """Every input file, sorted by repo-relative POSIX path. Only .json files (READMEs excluded)."""
    paths = [horizons / "traditions.json", *(horizons / "lineages").glob("*.json"),
             *(horizons / "profiles").glob("*.json"), *(horizons / "compiled").glob("*.json")]
    return sorted(paths, key=lambda p: rel(p, horizons))


def rel(path, horizons=HORIZONS):
    return (Path("horizons") / path.relative_to(horizons)).as_posix()


def sources_sha256(paths, horizons=HORIZONS) -> str:
    h = hashlib.sha256()
    for path in paths:
        h.update(rel(path, horizons).encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def display_name(figure_id: str) -> str:
    return figure_id.replace("_", " ").title()


def _id(entry):
    return entry["sense_id"] if isinstance(entry, dict) else entry


def build(horizons=HORIZONS) -> dict:
    lineages = [load(p) for p in sorted((horizons / "lineages").glob("*.json"),
                                        key=lambda p: p.name)]
    L = [{"id": lin["lineage_id"], "label": lin["label"], "c": lin["lcc_class"],
          "r": lin.get("researched", []),
          "s": [{"id": s["sense_id"], "l": s["label"], "u": s["summary"],
                 "a": [[a["tradition"], a["from"], a["precision"]] for a in s["available_in"]],
                 "p": s["prerequisites"], "k": s["confidence"]} for s in lin["senses"]]}
         for lin in lineages]
    traditions = horizon.TraditionList.model_validate(load(horizons / "traditions.json"))
    F = []
    for path in sorted((horizons / "profiles").glob("*.json")):
        profile = load(path)
        own = [t["tradition"] for t in profile["traditions"]]
        carried = horizon.carried(traditions, horizon.Profile.model_validate(profile))
        compiled = load(horizons / "compiled" / f"{profile['figure_id']}.json")
        lin = {}
        for rec in compiled["lineages"]:
            edge = rec["available_sense"]
            lin[rec["lineage_id"]] = [
                edge["sense_id"] if edge else None, edge.get("via") if edge else None,
                {b["sense_id"]: b["bridge_distance"] for b in rec["beyond"]},
                [_id(u) for u in rec["unreached"]]]
        F.append({"id": profile["figure_id"], "n": display_name(profile["figure_id"]),
                  "h": profile["horizon_year"],
                  "t": own, "ti": [t for t in carried if t not in own],
                  "x": profile["exceptions"], "bt": len(compiled["breach_terms"]), "lin": lin})
    F.sort(key=lambda f: (f["h"], f["id"]))
    return {"L": L, "T": load(horizons / "traditions.json")["traditions"], "F": F,
            "sources_sha256": sources_sha256(inputs(horizons), horizons)}


def render(data: dict) -> bytes:
    return (json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def check(out=OUT, horizons=HORIZONS) -> str | None:
    """None if the file on disk is what would be written, else the reason."""
    if not out.is_file():
        return f"{rel_repo(out)} does not exist"
    fresh = build(horizons)
    on_disk = out.read_bytes()
    if on_disk == render(fresh):
        return None
    try:
        old = json.loads(on_disk)
    except ValueError:
        return f"{rel_repo(out)} is not valid JSON"
    if old.get("sources_sha256") != fresh["sources_sha256"]:
        return "an input under horizons/ changed (sources_sha256 differs)"
    differing = [k for k in ("L", "T", "F") if old.get(k) != fresh[k]]
    return f"content differs with the same inputs: {differing or 'formatting'}"


def rel_repo(path):
    return path.relative_to(REPO).as_posix()


def page_counts_free(page=OUT.parent / "index.html"):
    """The page's <h1> and meta description carry no digits: counts are drawn from data.json at
    load, so they cannot go stale when the tree grows. Returns (ok, detail)."""
    import re
    html = page.read_text(encoding="utf-8")
    spots = re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.S) + re.findall(
        r'<meta name="[^"]*search[^"]*" content="([^"]*)"', html)
    stale = [s for s in spots if re.search(r"\d", s)]
    return (bool(spots) and not stale,
            f"{len(spots)} spots read; {len(stale)} with digits" if stale or not spots else "")


MAP_PAGES = (OUT.parent / "index.html", REPO / "docs" / "works" / "index.html")


def tradition_styles(traditions_file, pages=MAP_PAGES):
    """P12-A_01b (S7): (every tradition in traditions.json has a colour (--id:) and a name ('id':) in
    both map pages, what is missing)."""
    ids = [t["tradition_id"] for t in json.loads(Path(traditions_file).read_text(encoding="utf-8"))
           ["traditions"]]
    missing = []
    for page in pages:
        text = Path(page).read_text(encoding="utf-8")
        names = re.search(r"const TN=\{(.*?)\};", text)
        for tid in ids:
            if not re.search(rf"--{re.escape(tid)}:", text):
                missing.append(f"{Path(page).parent.name}: no colour for {tid}")
            if not names or f"'{tid}':" not in names.group(1):
                missing.append(f"{Path(page).parent.name}: no name for {tid}")
    return not missing, f"{missing}" if missing else ""


def page_draws_inherited(page=OUT.parent / "index.html"):
    """A text check on the page, not a rendering check: the figure-table row and the figure
    summary each read f.ti, and the stylesheet defines the inherited swatch class. (ok, detail)"""
    import re
    html = page.read_text(encoding="utf-8")
    lines = html.splitlines()
    table = [ln for ln in lines if "$('#ftab tbody').innerHTML=" in ln]
    summary = [ln for ln in lines if "$('#figsum').innerHTML=" in ln]
    missing = [name for name, ok in (
        ("table reads f.ti", any("f.ti" in ln for ln in table)),
        ("summary reads f.ti", any("f.ti" in ln for ln in summary)),
        (".inh style", bool(re.search(r"\.inh\s*\{", html))))
        if not ok]
    return not missing, f"missing: {missing}" if missing else ""


def _case(label, ok, detail=""):
    print(f"  {label:<66} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def selftest(horizons=HORIZONS) -> int:
    """Structure only, never fixed counts (the tree grows under other work). Writes nothing."""
    data = build(horizons)
    senses = {s["id"]: lin["id"] for lin in data["L"] for s in lin["s"]}
    lineage_ids = [lin["id"] for lin in data["L"]]
    profiles = sorted(p.stem for p in (horizons / "profiles").glob("*.json"))
    print(f"read: {len(senses)} senses · {len(lineage_ids)} lineages · {len(data['F'])} figures "
          f"· {len(data['T'])} traditions")
    failures = 0
    bad = [(s["id"], p) for lin in data["L"] for s in lin["s"] for p in s["p"]
           if senses.get(p) != lin["id"]]
    failures += _case("(a) every prerequisite resolves to a sense in the same lineage", not bad,
                      f"{bad[:5]}" if bad else "")
    missing = []
    for f in data["F"]:
        for lineage_id, (edge, _, beyond, unreached) in f["lin"].items():
            for sid in ([edge] if edge else []) + list(beyond) + list(unreached):
                if sid not in senses:
                    missing.append((f["id"], lineage_id, sid))
    failures += _case("(b) every compiled edge, beyond and unreached id exists in L",
                      not missing, f"{missing[:5]}" if missing else "")
    wrong = [f["id"] for f in data["F"] if sorted(f["lin"]) != sorted(lineage_ids)]
    failures += _case("(c) every figure's lin has exactly the lineage ids in L", not wrong,
                      f"{wrong}" if wrong else "")
    ids = [f["id"] for f in data["F"]]
    failures += _case("(d) one F entry per profile", sorted(ids) == profiles
                      and len(ids) == len(set(ids)), f"{len(ids)} entries, {len(profiles)} profiles")
    order = [(f["h"], f["id"]) for f in data["F"]]
    names = [lin["id"] for lin in data["L"]]
    failures += _case("(e) F by horizon year then id; L in file-name order",
                      order == sorted(order) and names == [load(p)["lineage_id"] for p in sorted(
                          (horizons / "lineages").glob("*.json"), key=lambda p: p.name)])
    failures += _case("(f) two builds give identical bytes",
                      render(data) == render(build(horizons)))
    failures += _case("(g) the page hard-codes no count in its heading or description",
                      *page_counts_free())
    traditions = horizon.TraditionList.model_validate(load(horizons / "traditions.json"))
    known = {t["tradition_id"] for t in data["T"]}
    off = []
    for f in data["F"]:
        profile = horizon.Profile.model_validate(load(horizons / "profiles" / f"{f['id']}.json"))
        want = [t for t in horizon.carried(traditions, profile) if t not in f["t"]]
        if (f["ti"] != want or set(f["t"]) & set(f["ti"])
                or not set(f["t"]) | set(f["ti"]) <= known):
            off.append(f["id"])
    failures += _case("(h) ti is carried minus t, in carried order; t, ti disjoint, in T",
                      not off, f"{off}" if off else "")
    failures += _case("(i) the page reads f.ti in table and summary; defines .inh",
                      *page_draws_inherited())
    failures += _case("(j) every tradition has a colour and a name in both map pages",
                      *tradition_styles(horizons / "traditions.json"))
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.check:
        reason = check()
        print(f"STALE: {reason}" if reason else f"current: {rel_repo(OUT)}")
        sys.exit(1 if reason else 0)
    data = build()
    OUT.write_bytes(render(data))
    print(f"wrote {rel_repo(OUT)} · {OUT.stat().st_size} bytes · sha256 "
          f"{hashlib.sha256(OUT.read_bytes()).hexdigest()} · sources_sha256 "
          f"{data['sources_sha256']}")
