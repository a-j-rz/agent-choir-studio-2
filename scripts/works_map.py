"""The works map's data: docs/works/data.json, generated from the roster, profiles and Manifests.

    python -m scripts.works_map              # writes docs/works/data.json
    python -m scripts.works_map --check      # writes nothing; exit 1 (reason named) if stale
    python -m scripts.works_map --selftest   # writes nothing; structure checks on the real tree

Deterministic: no timestamp, no commit hash, nothing machine-dependent. docs/works/index.html
fetches the file and draws one row per built figure on a shared time axis. Zero model calls;
no corpus text is read.

The honesty rule: the file carries only what the repository records. A figure is dated when its
Manifest's chronology has units with a `date`; each date's year is its leading signed integer
("1855-07-02" → 1855), and a date that does not parse stops the build (never skipped). Per-work
years exist only where a unit names its `work` (Jung); unit ids are never parsed. Works and
sources are two lists, never paired.

Shape (compact JSON):
  R  one row per built figure, by horizon year then figure_id:
     {id, n: roster name, h: horizon_year, b: born or null, d: died or null, t: tradition ids,
      p: the Manifest's period, o: its work_order or book_order text or null,
      w: included_works verbatim, s: sources [{g: Gutenberg number, e: edition or null,
      tr: translator or null, sha: sha256's first 12}],
      dated: bool, u: units dated, y: [[year, units], ...] by year (empty when undated),
      lo, hi: min and max year or null, late: units dated after h,
      wy: {work: [min, max]} from units that name their work (else {})}
  sources_sha256  over every input: repo-relative path, NUL, bytes, NUL, in sorted path order

TEST-ONLY switch, read by --selftest alone: WORKS_MAP_HIDE_MANIFEST=<figure_id> makes that
figure's Manifest invisible to the selftest (mutation W4), without touching the file.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from scripts.bibliography import Refused, corpus

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "docs" / "works" / "data.json"
YEAR = re.compile(r"(-?\d+)(?:-\d{2}(?:-\d{2})?)?")


class Unparsed(Exception):
    """A unit date that does not parse: the message names the figure and the unit."""


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def rel(path: Path, root: Path = REPO) -> str:
    return path.relative_to(root).as_posix()


def built(root: Path = REPO) -> list[dict]:
    return [f for f in load(root / "host" / "roster.json")["figures"] if f["corpus"] == "built"]


def inputs(root: Path = REPO) -> list[Path]:
    """The roster, and each built figure's profile and Manifest, sorted by repo-relative path."""
    paths = [root / "host" / "roster.json"]
    for f in built(root):
        paths += [root / "horizons" / "profiles" / f"{f['figure_id']}.json",
                  root / "corpora" / f["figure_id"] / "manifest.json"]
    return sorted(paths, key=lambda p: rel(p, root))


def sources_sha256(paths, root: Path = REPO) -> str:
    h = hashlib.sha256()
    for path in paths:
        h.update(rel(path, root).encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def year_of(date, figure_id: str, unit_id: str) -> int:
    """The leading signed integer of a unit's date; anything else stops the build."""
    m = YEAR.fullmatch(date) if isinstance(date, str) else None
    if not m:
        raise Unparsed(f"{figure_id}: unit {unit_id!r} date {date!r} does not parse")
    return int(m.group(1))


def row(figure: dict, root: Path = REPO) -> dict:
    fid = figure["figure_id"]
    profile = load(root / "horizons" / "profiles" / f"{fid}.json")
    manifest = load(root / "corpora" / fid / "manifest.json")
    c = corpus(root, figure)
    chron = manifest.get("chronology") or {}
    units = [u for u in chron.get("units", []) if "date" in u]
    years, by_work = {}, {}
    for u in units:
        y = year_of(u["date"], fid, u.get("unit_id"))
        years[y] = years.get(y, 0) + 1
        if isinstance(u.get("work"), str):
            lo, hi = by_work.get(u["work"], (y, y))
            by_work[u["work"]] = [min(lo, y), max(hi, y)]
    h = profile["horizon_year"]
    lived = profile.get("lived") or {}
    order = chron.get("work_order") or chron.get("book_order")
    return {"id": fid, "n": figure["name"], "h": h, "b": lived.get("born"), "d": lived.get("died"),
            "t": [t["tradition"] for t in profile["traditions"]],
            "p": manifest.get("period"), "o": order if isinstance(order, str) else None,
            "w": c["works"],
            "s": [{"g": s["number"], "e": s["edition"], "tr": s["translator"],
                   "sha": s["sha256"][:12]} for s in c["sources"]],
            "dated": bool(units), "u": len(units), "y": [[y, years[y]] for y in sorted(years)],
            "lo": min(years) if years else None, "hi": max(years) if years else None,
            "late": sum(n for y, n in years.items() if y > h),
            "wy": {w: by_work[w] for w in sorted(by_work)}}


def build(root: Path = REPO) -> dict:
    rows = [row(f, root) for f in built(root)]
    rows.sort(key=lambda r: (r["h"], r["id"]))
    return {"R": rows, "sources_sha256": sources_sha256(inputs(root), root)}


def render(data: dict) -> bytes:
    return (json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def check(out: Path = OUT, root: Path = REPO) -> str | None:
    """None if the file on disk is what would be written, else the reason."""
    if not out.is_file():
        return f"{rel(out, root)} does not exist"
    fresh = build(root)
    on_disk = out.read_bytes()
    if on_disk == render(fresh):
        return None
    try:
        old = json.loads(on_disk)
    except ValueError:
        return f"{rel(out, root)} is not valid JSON"
    if old.get("sources_sha256") != fresh["sources_sha256"]:
        return "an input (roster, profile or Manifest) changed (sources_sha256 differs)"
    return "content differs with the same inputs"


def _case(label, ok, detail=""):
    print(f"  {label:<70} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def selftest(root: Path = REPO) -> int:
    """Structure only, never fixed counts (the roster grows under other work). Writes nothing."""
    hidden = os.environ.get("WORKS_MAP_HIDE_MANIFEST")
    if hidden:
        print(f"!!! TEST-ONLY SWITCH SET: WORKS_MAP_HIDE_MANIFEST={hidden}", flush=True)
    figures = built(root)
    failures = 0
    missing = []
    for f in figures:
        fid = f["figure_id"]
        if not (root / "horizons" / "profiles" / f"{fid}.json").is_file():
            missing.append(f"{fid}: no profile")
        if fid == hidden or not (root / "corpora" / fid / "manifest.json").is_file():
            missing.append(f"{fid}: no manifest")
    failures += _case("(a) every built roster figure has a profile and a Manifest", not missing,
                      "; ".join(missing))
    present = [f for f in figures if f"{f['figure_id']}: no manifest" not in missing
               and f"{f['figure_id']}: no profile" not in missing]
    bad = []
    for f in present:
        m = load(root / "corpora" / f["figure_id"] / "manifest.json")
        for u in (m.get("chronology") or {}).get("units", []):
            if "date" in u:
                try:
                    year_of(u["date"], f["figure_id"], u.get("unit_id"))
                except Unparsed as error:
                    bad.append(str(error))
    failures += _case("(b) every unit date parses to a year", not bad, "; ".join(bad[:5]))
    if bad or missing:
        print("\nSELFTEST", f"FAILED ({failures})")
        return 1
    try:
        data = build(root)
    except Refused as error:
        failures += _case("(c) every Manifest has a foreseen shape", False, str(error))
        print("\nSELFTEST", f"FAILED ({failures})")
        return 1
    R = data["R"]
    print(f"read: {len(R)} rows · {sum(r['u'] for r in R)} dated units · "
          f"{sum(len(r['s']) for r in R)} sources")
    failures += _case("(c) one row per built figure",
                      sorted(r["id"] for r in R) == sorted(f["figure_id"] for f in figures))
    order = [(r["h"], r["id"]) for r in R]
    failures += _case("(d) rows by horizon year, then figure_id", order == sorted(order))
    off = [r["id"] for r in R if r["dated"] and not (r["lo"] <= r["hi"]
                                                     and r["u"] == sum(n for _, n in r["y"]))]
    off += [r["id"] for r in R if not r["dated"] and (r["y"] or r["lo"] is not None)]
    failures += _case("(e) dated rows: min ≤ max, unit counts add up; undated: no years",
                      not off, f"{off}" if off else "")
    nosrc = [r["id"] for r in R if not r["s"] or any(
        not isinstance(s["g"], int) or not re.fullmatch(r"[0-9a-f]{12}", s["sha"]) for s in r["s"])]
    failures += _case("(f) every source has a gutenberg_number and a sha256", not nosrc,
                      f"{nosrc}" if nosrc else "")
    nowork = [r["id"] for r in R if not r["w"]]
    failures += _case("(g) every row has at least one work", not nowork, f"{nowork}" if nowork else "")
    failures += _case("(h) two builds give identical bytes", render(data) == render(build(root)))
    page = (root / "docs" / "works" / "index.html").read_text(encoding="utf-8")
    script = page[page.find("<script>"):]
    failures += _case("(i) the page writes text by textContent only (no innerHTML)",
                      "innerHTML" not in script and "insertAdjacentHTML" not in script
                      and "outerHTML" not in script)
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
    try:
        if args.check:
            reason = check()
            print(f"STALE: {reason}" if reason else f"current: {rel(OUT)}")
            sys.exit(1 if reason else 0)
        data = build()
    except (Unparsed, Refused) as error:
        print(f"REFUSED: {error}")
        sys.exit(1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(render(data))
    print(f"wrote {rel(OUT)} · {OUT.stat().st_size} bytes · {len(data['R'])} rows · sha256 "
          f"{hashlib.sha256(OUT.read_bytes()).hexdigest()} · sources_sha256 "
          f"{data['sources_sha256']}")
