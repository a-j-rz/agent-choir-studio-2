"""Self-collision gate: no breach term may match a figure's own corpus text. Offline; no model calls.

    python -m scripts.horizon_gate <figure_id>   # gate one figure
    python -m scripts.horizon_gate --all         # every figure host/roster.json marks corpus "built"
    python -m scripts.horizon_gate --selftest    # live state, injected collisions, a missing file

Lineages are shared, so a term added for one figure can collide with another figure's own words.
For each chunk in corpora/<figure_id>/data/chunks.jsonl, epistemic.horizon.find_breaches runs
against the committed compiled Horizon — the same matcher figure turns use, not a second one. The
compiled file must be current (horizon.check) first: a gate on a stale compile proves nothing. A
missing compiled file or chunks file fails, so a skipped gate never looks like a pass. Exit 1 on
any hit or failure.

The own-era block (Phase 9): condition B hands the figure a block built from its compiled Horizon
(figure_turn.horizon_block). The gate builds it exactly as fill_prompt does (oracle.load_context,
then horizon_block) and runs the same matcher on it; a hit there is a `block` hit, reported apart
from the chunk hits, with the sense whose label or summary carries it. Without this, a bad label
is found only when a condition-B turn refuses to start.

Exceptions (figure 12, owner 2026-12-10 (Decisions O54)): horizons/gate_exceptions.json lists known
self-collisions the author's text cannot lose, such as a transcriber's error never edited out. Each
entry names one figure, one chunk, one matched surface (compared case-insensitively), the hit's
terms and a reason; the hit it names is reported as `excepted`, not counted. Nothing else is hidden:
the term stays a breach term for every figure, block hits are never excepted, and an entry that
matches no hit (stale) or more than one (ambiguous) fails its figure, as does, under --all, an entry
for a figure that is not built. An absent file means no exceptions; a malformed one, or one with
two entries for the same hit (a duplicate), fails the gate.
"""

import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

from choir import figure_turn, oracle
from epistemic import horizon
from host.cast import load_roster

ROOT = horizon.HORIZONS_DIR.parent
EXCEPTIONS = horizon.HORIZONS_DIR / "gate_exceptions.json"
EXCEPTION_KEYS = {"figure_id", "chunk_id", "matched_surface", "terms", "reason", "decided"}


# The label that slipped past every build-time check (Phase 9): "programmable" shared the stem
# programm with "programmer", a term of the later computing.stored_program. Since Mill's build
# (9a92f09) "programmer" is a spelled term (O18), matched by spelling, so it no longer collides.
OLD_ENGINE_LABEL = "A programmable calculating engine"

# A label that still collides (class round 4), chosen once from Darwin's compiled breach_stems by
# this rule: entries with no `spellings`, one stem, one term, that term one word; sorted by term;
# the first whose plural (term + "s") is a different surface with the same horizon.term_stems.
# It chose "agroforestry" (stem agroforestri, lineage agricultural_science): plural "agroforestrys".
INJECTED_LABEL = "A agroforestrys calculating engine"

# The read-only dry run before his step 8 (Phase 9): French "ai" (Henry V), Macbeth's
# "invisible hand", Hamlet's "statists". Spelled terms and a re-term cleared them (O18).
SHAKESPEARE_BEFORE = [("ws-hamlet-020-002", "statists"), ("ws-king_henry_v-013-002", "ai"),
                      ("ws-macbeth-013-002", "invisible hand")]


# Hume's one excepted hit (Decisions O54): a transcriber's "deflation" for "definition".
HUME_DEFLATION = "dh-treatise-b1-p2-s04-017"


class GateError(Exception):
    pass


def chunks_path(figure_id) -> Path:
    return ROOT / "corpora" / figure_id / "data" / "chunks.jsonl"


def load_compiled(figure_id) -> dict:
    path = horizon.compiled_path(horizon.HORIZONS_DIR, figure_id)
    if not path.is_file():
        raise GateError(f"no compiled Horizon at horizons/compiled/{figure_id}.json")
    stale = horizon.check(horizon.HORIZONS_DIR, figure_id)
    if stale:
        raise GateError(f"compiled Horizon is stale (differs in {', '.join(stale)}); recompile first")
    return json.loads(path.read_text(encoding="utf-8"))


def load_chunks(path: Path) -> list[dict]:
    if not path.is_file():
        raise GateError(f"no chunks file at {path.name} for this figure; build the corpus first")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def find_hits(chunks, compiled) -> list[dict]:
    """Every breach found in every chunk, sorted by chunk_id then position."""
    terms = {tuple(e["stems"]): e["terms"] for e in compiled["breach_stems"]}
    hits = []
    for chunk in chunks:
        for hit in horizon.find_breaches(chunk["text"], compiled):
            hits.append({"chunk_id": chunk["chunk_id"], "start_token": hit["start_token"],
                         "terms": terms[tuple(hit["stems"])], "stems": hit["stems"],
                         "lineages": hit["lineages"], "matched_surface": hit["matched_surface"]})
    return sorted(hits, key=lambda h: (h["chunk_id"], h["start_token"]))


def load_exceptions(path: Path = EXCEPTIONS) -> list[dict]:
    """The committed gate exceptions, validated; [] if the file is absent."""
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise GateError(f"{path.name} is not valid JSON: {error}")
    if not isinstance(data, dict) or data.get("schema_version") != "1" \
            or not isinstance(data.get("exceptions"), list):
        raise GateError(f"{path.name} needs schema_version \"1\" and an exceptions list")
    roster = {f.figure_id for f in load_roster()}
    for i, entry in enumerate(data["exceptions"]):
        keys = set(entry) if isinstance(entry, dict) else set()
        if keys != EXCEPTION_KEYS:
            raise GateError(f"{path.name} entry {i}: keys must be exactly {sorted(EXCEPTION_KEYS)}, "
                            f"got {sorted(keys)}")
        if entry["figure_id"] not in roster:
            raise GateError(f"{path.name} entry {i}: {entry['figure_id']!r} is not a roster figure")
    # Two identical entries would each except the same hit, so one hit would count as 2 excepted.
    seen = {}
    for i, entry in enumerate(data["exceptions"]):
        key = (entry["figure_id"], entry["chunk_id"], entry["matched_surface"].lower(),
               json.dumps(entry["terms"]))
        if key in seen:
            raise GateError(f"{path.name} entries {seen[key]} and {i} are a duplicate: same "
                            f"figure_id, chunk_id, matched_surface and terms")
        seen[key] = i
    return data["exceptions"]


def partition(figure_id, hits, exceptions) -> tuple[list, list, list]:
    """(hits, excepted, problems): each of the figure's entries must except exactly one hit, the
    one with its chunk_id, its surface (case-insensitively) and its terms."""
    excepted, problems = [], []
    for entry in (e for e in exceptions if e["figure_id"] == figure_id):
        matched = [h for h in hits if h["chunk_id"] == entry["chunk_id"]
                   and h["matched_surface"].lower() == entry["matched_surface"].lower()
                   and h["terms"] == entry["terms"]]
        if len(matched) == 1:
            excepted.append((matched[0], entry))
        else:
            kind = "stale: it matches no hit" if not matched else f"ambiguous: it matches {len(matched)} hits"
            problems.append(f"gate exception {entry['chunk_id']} {entry['matched_surface']!r} is {kind}")
    rest = [h for h in hits if not any(h is m for m, _ in excepted)]
    return rest, excepted, problems


def find_block_hits(figure_id, compiled) -> list[dict]:
    """Every breach in the figure's condition-B block, built as fill_prompt builds it. Each hit
    names the available senses whose label or summary carries its stems on its own
    (`carried_by`: [(sense_id, "label" | "summary")]; empty if it spans two lines)."""
    ctx = {**oracle.load_context(figure_id), "compiled": compiled}
    block = figure_turn.horizon_block(ctx)
    terms = {tuple(e["stems"]): e["terms"] for e in compiled["breach_stems"]}
    available = [r["available_sense"] for r in compiled["lineages"] if r["available_sense"]]
    hits = []
    for hit in horizon.find_breaches(block, compiled):
        carried = [(a["sense_id"], field)
                   for a in available
                   for field, text in (("label", a["label"]),
                                       ("summary", ctx["senses"][a["sense_id"]].summary))
                   if any(h["stems"] == hit["stems"] for h in horizon.find_breaches(text, compiled))]
        hits.append({"terms": terms[tuple(hit["stems"])], "stems": hit["stems"],
                     "lineages": hit["lineages"], "matched_surface": hit["matched_surface"],
                     "carried_by": sorted(carried)})
    return hits


def gate(figure_id, compiled=None, path=None) -> dict:
    """One figure's result. compiled and path override the committed files (selftest only)."""
    compiled = load_compiled(figure_id) if compiled is None else compiled
    chunks = load_chunks(chunks_path(figure_id) if path is None else path)
    return {"figure_id": figure_id, "chunks": len(chunks),
            "breach_sequences": len(compiled["breach_stems"]),
            "hits": find_hits(chunks, compiled),
            "block_hits": find_block_hits(figure_id, compiled)}


def run(figure_ids, paths=None, exceptions=None, every=False) -> int:
    """Gate each figure in sorted order and print the result; 1 if any figure failed or hit.
    exceptions overrides the committed file (selftest only); every is --all: then an entry for a
    figure that is not built fails too."""
    try:
        exceptions = load_exceptions() if exceptions is None else exceptions
    except GateError as error:
        print(f"gate_exceptions: FAILED — {error}")
        return 1
    failed = False
    if every:
        for entry in exceptions:
            if entry["figure_id"] not in figure_ids:
                print(f"{entry['figure_id']}: FAILED — gate exception {entry['chunk_id']} "
                      f"{entry['matched_surface']!r} names a figure that is not built")
                failed = True
    for figure_id in sorted(figure_ids):
        try:
            result = gate(figure_id, path=(paths or {}).get(figure_id))
        except GateError as error:
            print(f"{figure_id}: FAILED — {error}")
            failed = True
            continue
        hits, excepted, problems = partition(figure_id, result["hits"], exceptions)
        print(f"{figure_id}: {result['chunks']} chunks, {result['breach_sequences']} breach stem "
              f"sequences, {len(hits)} hits, {len(result['block_hits'])} block hits, "
              f"{len(excepted)} excepted")
        for h in hits:
            print(f"  {h['chunk_id']}  {h['matched_surface']!r}  stems {'+'.join(h['stems'])}  "
                  f"terms {h['terms']}  lineages {h['lineages']}")
        for h, entry in excepted:
            print(f"  excepted  {h['chunk_id']}  {h['matched_surface']!r}  terms {h['terms']}  "
                  f"— {entry['reason']}")
        for problem in problems:
            print(f"  FAILED — {problem}")
        for h in result["block_hits"]:
            carried = ", ".join(f"{s} ({f})" for s, f in h["carried_by"]) or "spans two lines"
            print(f"  block  {h['matched_surface']!r}  stems {'+'.join(h['stems'])}  "
                  f"terms {h['terms']}  lineages {h['lineages']}  in {carried}")
        failed = failed or bool(hits) or bool(result["block_hits"]) or bool(problems)
    return 1 if failed else 0


def built_figures() -> list[str]:
    return [f.figure_id for f in load_roster() if f.corpus == "built"]


def selftest() -> int:
    failures = []

    def check(label, ok, detail=""):
        print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"  — {detail}" if detail else ""))
        if not ok:
            failures.append(label)

    print("\n1 · live state")
    for figure_id in ("charles_darwin", "marcus_aurelius"):
        result = gate(figure_id)
        check(f"{figure_id}: 0 hits", result["hits"] == [],
              f"{result['chunks']} chunks, {result['breach_sequences']} breach sequences, "
              f"{len(result['hits'])} hits")
    darwin_chunks = gate("charles_darwin")["chunks"]
    check("charles_darwin: 1,874 chunks", darwin_chunks == 1874, f"{darwin_chunks}")
    report = json.loads((ROOT / "corpora/marcus_aurelius/data/chunk_report.json")
                        .read_text(encoding="utf-8"))
    marcus_chunks = gate("marcus_aurelius")["chunks"]
    if marcus_chunks != report["total_chunks"]:
        print(f"STOP: marcus_aurelius has {marcus_chunks} chunks; his chunk report says "
              f"{report['total_chunks']}")
        return 1
    check("marcus_aurelius: chunk count equals his chunk report", True,
          f"{marcus_chunks} = {report['total_chunks']}")

    print("\n2 · Darwin's historical collision: bare 'productivity'")
    stems = horizon.term_stems("productivity")
    if stems != ("product",):
        print(f"STOP: term_stems('productivity') is {stems}, not ('product',)")
        return 1
    check("term_stems('productivity') is ('product',)", True)
    darwin = load_compiled("charles_darwin")
    injected = copy.deepcopy(darwin)
    injected["breach_stems"].append({"stems": ["product"], "terms": ["productivity"],
                                     "lineages": ["test"]})
    hits = gate("charles_darwin", compiled=injected)["hits"]
    if len(hits) != 150:
        print(f"STOP: the gate found {len(hits)} hits, not 150. First 10:")
        for h in hits[:10]:
            print(f"      {h['chunk_id']}  {h['matched_surface']!r}")
        return 1
    surfaces = {}
    for h in hits:
        surfaces[h["matched_surface"].lower()] = surfaces.get(h["matched_surface"].lower(), 0) + 1
    check("150 hits", True, f"surfaces {dict(sorted(surfaces.items()))}")

    print("\n3 · a term that does not collide: 'smartphone'")
    injected = copy.deepcopy(darwin)
    injected["breach_stems"].append({"stems": list(horizon.term_stems("smartphone")),
                                     "terms": ["smartphone"], "lineages": ["test"]})
    hits = gate("charles_darwin", compiled=injected)["hits"]
    check("0 hits for Darwin", hits == [], f"{len(hits)} hits")

    print("\n4 · a missing chunks file")
    missing = ROOT / "corpora" / "charles_darwin" / "data" / "no_such_chunks.jsonl"
    code = run(["charles_darwin"], paths={"charles_darwin": missing})
    check("the gate fails with exit 1, not a pass", code == 1, f"exit {code}")

    print("\n5 · the own-era block (condition B), built as fill_prompt builds it")
    for figure_id in ("frederick_douglass", "charles_darwin"):
        got = gate(figure_id)["block_hits"]
        check(f"{figure_id}: 0 block hits", got == [],
              ", ".join(f"{h['matched_surface']!r} in {h['carried_by']}" for h in got))
    def with_label(label):
        injected = copy.deepcopy(darwin)
        record = next(r for r in injected["lineages"] if r["lineage_id"] == "machine_intelligence")
        record["available_sense"]["label"] = label
        return record["available_sense"]["sense_id"], gate("charles_darwin", compiled=injected)["block_hits"]

    def shown(got):
        return ", ".join(f"{h['matched_surface']!r} terms {h['terms']} in {h['carried_by']}" for h in got)

    _, got = with_label(OLD_ENGINE_LABEL)
    check(f"Darwin with the old label {OLD_ENGINE_LABEL!r}: 0 block hits — spelled 'programmer' "
          f"no longer catches 'programmable' (O18, 9a92f09)", got == [], shown(got))
    # The hit sits in whichever sense is Darwin's edge in this lineage: analytical_engine until
    # round 3 added the imagined mechanical_consciousness (1872), which now carries the label.
    sense_id, got = with_label(INJECTED_LABEL)
    want = [("agroforestrys", [(sense_id, "label")])]
    check(f"Darwin with the label {INJECTED_LABEL!r}: one block hit, on 'agroforestrys', in that label",
          [(h["matched_surface"].lower(), h["carried_by"]) for h in got] == want, shown(got))

    print("\n6 · Shakespeare's three collisions (Decisions O18), on his own chunks")
    shakespeare = load_compiled("william_shakespeare")
    before = copy.deepcopy(shakespeare)  # the tree as it was: AI and statistics by stems
    for entry in before["breach_stems"]:
        if entry["stems"] in (["ai"], ["statist"]):
            entry.pop("spellings")
    before["breach_stems"].append({"stems": ["invis", "hand"], "terms": ["invisible hand"],
                                   "lineages": ["price_and_value"]})
    got = [(h["chunk_id"], h["matched_surface"])
           for h in gate("william_shakespeare", compiled=before)["hits"]]
    check("as before: three hits, the dry run's", got == SHAKESPEARE_BEFORE, f"{got}")
    got = gate("william_shakespeare")["hits"]
    check("as committed: 0 hits", got == [], f"{len(got)} hits")

    print("\n7 · gate exceptions (Decisions O54), on synthetic overrides of the committed file")
    hume = load_compiled("david_hume")
    raw = gate("david_hume", compiled=hume)["hits"]
    committed = load_exceptions()
    hits, excepted, problems = partition("david_hume", raw, committed)
    check("(a) david_hume as committed: 0 hits, 1 excepted, the deflation entry",
          hits == [] and problems == [] and [(h["chunk_id"], h["matched_surface"]) for h, _ in excepted]
          == [(HUME_DEFLATION, "deflation")], f"{len(hits)} hits, {len(excepted)} excepted, {problems}")
    check("(a) run exits 0", run(["david_hume"]) == 0)
    hits, excepted, _ = partition("david_hume", raw, [])
    check("(b) with no exceptions: exactly one hit, the deflation one",
          [(h["chunk_id"], h["matched_surface"]) for h in hits] == [(HUME_DEFLATION, "deflation")],
          f"{[(h['chunk_id'], h['matched_surface']) for h in hits]}")
    check("(b) run exits 1", run(["david_hume"], exceptions=[]) == 1)
    stale = [dict(committed[0], chunk_id="dh-treatise-b1-p2-s04-016")]
    hits, excepted, problems = partition("david_hume", raw, stale)
    check("(c) a wrong chunk_id: stale, and the real hit counts",
          len(problems) == 1 and "stale" in problems[0] and excepted == []
          and [h["chunk_id"] for h in hits] == [HUME_DEFLATION], f"{problems}")
    check("(c) run exits 1", run(["david_hume"], exceptions=stale) == 1)
    # (d) Inject a breach term 'right line', which the deflation chunk prints more than once, and
    # an entry for it in that chunk: one entry, several hits, so ambiguous.
    injected = copy.deepcopy(hume)
    injected["breach_stems"].append({"stems": list(horizon.term_stems("right line")),
                                     "terms": ["right line"], "lineages": ["test"]})
    raw_d = gate("david_hume", compiled=injected)["hits"]
    in_chunk = [h for h in raw_d if h["chunk_id"] == HUME_DEFLATION and h["terms"] == ["right line"]]
    entry = dict(committed[0], matched_surface="right line", terms=["right line"])
    _, excepted, problems = partition("david_hume", raw_d, [entry])
    check("(d) a term with several hits in one chunk: ambiguous",
          len(in_chunk) >= 2 and len(problems) == 1 and "ambiguous" in problems[0] and excepted == [],
          f"{len(in_chunk)} hits of 'right line' in {HUME_DEFLATION}; {problems}")
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "gate_exceptions.json"
        bad.write_text(json.dumps({"schema_version": "1",
                                   "exceptions": [dict(committed[0], note="extra")]}), encoding="utf-8")
        try:
            load_exceptions(bad)
            error = None
        except GateError as e:
            error = str(e)
        check("(e) an entry with an extra key fails validation", error is not None and "keys" in error,
              f"{error}")
        bad.write_text(json.dumps({"schema_version": "1",
                                   "exceptions": [committed[0], dict(committed[0])]}), encoding="utf-8")
        try:
            load_exceptions(bad)
            error = None
        except GateError as e:
            error = str(e)
        check("(f) the committed entry twice fails validation as a duplicate",
              error is not None and "duplicate" in error, f"{error}")
        bad.write_text(json.dumps({"schema_version": "1", "exceptions": [
            committed[0], dict(committed[0], matched_surface="Deflation")]}), encoding="utf-8")
        try:
            load_exceptions(bad)
            error = None
        except GateError as e:
            error = str(e)
        check("(g) a copy differing only in the surface's case fails validation as a duplicate",
              error is not None and "duplicate" in error, f"{error}")

    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({len(failures)})")
    return 0 if not failures else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("figure_id", nargs="?")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.all:
        sys.exit(run(built_figures(), every=True))
    if not args.figure_id:
        parser.error("give a figure_id, --all or --selftest")
    sys.exit(run([args.figure_id]))


if __name__ == "__main__":
    main()
