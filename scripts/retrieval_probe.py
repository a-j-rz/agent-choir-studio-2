"""Probe hybrid retrieval and the bound corpus tools. Offline; no model API calls.

    python -m scripts.retrieval_probe --selftest      # RRF arithmetic, ties, figure-id guards,
                                                      # figures kept in memory (made-up corpora)
    python -m scripts.retrieval_probe --memory        # the real corpora: the same results from a
                                                      # fresh load and from memory, and the times
    python -m scripts.retrieval_probe --depth-table   # merged top 8 at depths 8 / 15 / 30
    python -m scripts.retrieval_probe --trace         # a real run trace, handlers called directly

--trace calls the bound handlers as a model would and, after each, emits the same
`tool_result` event core.llm.call_model emits, so the trace reads like a real turn.
"""

import argparse
import contextlib
import hashlib
import inspect
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import time

from core.runner import run_work
from core.trace import RunTrace
from retrieval import hybrid, vectors
from retrieval.tools import bind_corpus_tools


FIGURE = "marcus_aurelius"
DEPTHS = (8, 15, 30)
TRACKED = {
    "governing one's own mind": [("IX.15", "ma-09-015"), ("I.1", "ma-01-001")],
    "mastering my thoughts": [("VII.68", "ma-07-068"), ("VI.53", "ma-06-053"),
                              ("IV.3-p2", "ma-04-003-p2"), ("X.38", "ma-10-038")],
}

# Hand-computed outside the code (see the 2e brief). Do not derive from hybrid.py.
RRF_EXPECTED = [("x", 0.032522), ("w", 0.016393), ("y", 0.016129), ("z", 0.015873)]


def selftest():
    failures = 0
    order = {item: i for i, item in enumerate(["w", "x", "y", "z"])}
    merged = hybrid.rrf(["x", "y", "z"], ["w", "x"], 60, order)
    print("RRF  A=[x, y, z]  B=[w, x]  k=60")
    print(f"{'pos':<5}{'expected':<18}{'actual':<18}ok")
    for pos, (want, got) in enumerate(zip(RRF_EXPECTED, merged), 1):
        ok = want[0] == got["id"] and round(got["rrf_score"], 6) == want[1]
        failures += not ok
        print(f"{pos:<5}{want[0]} {want[1]:.6f}{'':<8}{got['id']} {got['rrf_score']:.6f}"
              f"{'':<8}{'PASS' if ok else 'FAIL'}")
    if len(merged) != len(RRF_EXPECTED):
        failures += 1
        print(f"FAIL: {len(merged)} merged items, expected {len(RRF_EXPECTED)}")
    x = merged[0]
    print(f"x keeps both ranks: lexical #{x['lexical_rank']} ({x['lexical_contribution']:.6f})"
          f" + semantic #{x['semantic_rank']} ({x['semantic_contribution']:.6f})")

    # Ties: a/c both rank 1 of one list, b/d both rank 2. Corpus order d, c, b, a decides.
    tie_order = {"d": 0, "c": 1, "b": 2, "a": 3}
    ties = [e["id"] for e in hybrid.rrf(["a", "b"], ["c", "d"], 60, tie_order)]
    ok = ties == ["c", "a", "d", "b"]
    failures += not ok
    print(f"\nTIE  A=[a, b]  B=[c, d]  corpus order d, c, b, a")
    print(f"     expected c, a, d, b   actual {', '.join(ties)}   {'PASS' if ok else 'FAIL'}")

    print("\nFIGURE-ID GUARDS (load_figure must refuse before touching any other directory)")
    for bad in ("../marcus_aurelius", "marcus_aurelius/../x", "seneca", "/tmp"):
        try:
            hybrid.load_figure(bad, model=None)
            ok, outcome = False, "LOADED (bad)"
        except (ValueError, FileNotFoundError) as error:
            ok, outcome = True, f"{type(error).__name__}: {error}"
        failures += not ok
        print(f"     {bad!r:<26}{outcome}   {'PASS' if ok else 'FAIL'}")

    print("\nFIGURES IN MEMORY (made-up corpora, a stand-in model)")
    for label, case in MEMORY_CASES:
        try:
            misses = case()
        except Exception as error:  # a case that crashes is a failing case
            misses = [f"raised {error!r}"]
        failures += bool(misses)
        print(f"{'PASS' if not misses else 'FAIL'}  {label}")
        for miss in misses[:4]:
            print(f"      {miss[:300]}")
    print("SELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


# ---------------------------------------------------------------- figures in memory (10c)


def content_hash(figure) -> str:
    """SHA-256 of everything in a loaded figure, its vectors byte for byte."""
    vectors_of = figure["vectors"]["vectors"]
    rest = {**figure, "vectors": {**figure["vectors"], "vectors": None}}
    text = json.dumps(rest, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8") + vectors_of.tobytes()).hexdigest()


@contextlib.contextmanager
def made_up():
    """(corpora folder, the figures' ids, the stand-in model, a list of the loads made): four
    figures on disk with choir_probe's text, the memory empty, and everything put back after."""
    import scripts.choir_probe as probe
    kept = hybrid.CORPORA_DIR, hybrid._load, dict(hybrid._loaded)
    loads = []

    def counted(figure_id, model, allow_build):
        loads.append(figure_id)
        return kept[1](figure_id, model, allow_build=allow_build)
    with tempfile.TemporaryDirectory() as tmp:
        hybrid.CORPORA_DIR = Path(tmp)
        hybrid._loaded.clear()
        try:
            for fid in probe.CAST:
                fake = probe.fake_load_figure(fid, probe.MODEL)
                data = Path(tmp) / fid / "data"
                data.mkdir(parents=True)
                (data.parent / "manifest.json").write_text(json.dumps(fake["manifest"]))
                (data / "chunks.jsonl").write_text(
                    "".join(json.dumps(c) + "\n" for c in fake["chunks"]))
                hybrid.load_figure(fid, probe.MODEL, allow_build=True)  # writes the vector cache
            hybrid._load = counted
            yield Path(tmp), probe.CAST, probe.MODEL, loads
        finally:
            hybrid.CORPORA_DIR, hybrid._load = kept[:2]
            hybrid._loaded.clear()
            hybrid._loaded.update(kept[2])


def outcome(fid, model):
    """The figure, or the name of what loading it raised."""
    try:
        return hybrid.load_figure(fid, model, allow_build=False)
    except Exception as error:
        return type(error).__name__


def memory_1():
    misses = []
    with made_up() as (_, (fid, other, *_), model, loads):
        if hybrid._loaded:
            misses.append("allow_build=True filled the memory")
        first = hybrid.load_figure(fid, model, allow_build=False)
        again = hybrid.load_figure(fid, model, allow_build=False)
        if again is not first or loads != [fid]:
            misses.append(f"an unchanged figure was loaded {len(loads)} times")
        if hybrid.load_figure(fid, model, allow_build=True) is first or loads != [fid, fid]:
            misses.append("allow_build=True read the memory")
        if hybrid.load_figure(other, model, allow_build=False)["figure_id"] != other:
            misses.append("another figure's id returned this one")
        if hybrid.load_figure(fid, type(model)(), allow_build=False) is first:
            misses.append("another model returned the figure loaded with the first")
    return misses


def memory_2():
    """A changed byte in each file. What a fresh load then makes of it: a new figure, or, when the
    change leaves the vectors describing other text or other bytes, CorpusUnavailable."""
    misses = []
    with made_up() as (root, (fid, *_), model, loads):
        for name, change, want in (
                ("manifest.json", lambda b: b.replace(b"probe period", b"probe perioD"), "loaded"),
                ("data/vectors.json", lambda b: b[:-1] + b" ", "loaded"),
                ("data/chunks.jsonl", lambda b: b.replace(b"a", b"b", 1), None),
                ("data/vectors.npy", lambda b: b[:-1] + bytes([b[-1] ^ 1]), "CorpusUnavailable")):
            path = root / fid / name
            before, first = path.read_bytes(), hybrid.load_figure(fid, model, allow_build=False)
            changed = change(before)
            if changed == before or len(changed) != len(before):
                misses.append(f"{name}: the probe did not change one byte")
            path.write_bytes(changed)
            loads.clear()
            got = outcome(fid, model)
            if loads != [fid]:
                misses.append(f"{name}: changed, yet loaded {len(loads)} times")
            if got is first:
                misses.append(f"{name}: changed, yet the figure in memory was returned")
            if want and ("loaded" if isinstance(got, dict) else got) != want:
                misses.append(f"{name}: {got if isinstance(got, str) else 'loaded'}, not {want}")
            path.write_bytes(before)
            if not isinstance(outcome(fid, model), dict):
                misses.append(f"{name}: put back, it does not load")
    return misses


def memory_3():
    misses = []
    with made_up() as (root, (fid, *_), model, _):
        hybrid.load_figure(fid, model, allow_build=False)
        for label, spoil in (("missing", lambda p: p.unlink()),
                             ("stale", lambda p: p.write_bytes(b"not vectors"))):
            path = root / fid / "data" / "vectors.npy"
            before = path.read_bytes()
            spoil(path)
            got = [outcome(fid, model) for _ in range(2)]
            if got != ["CorpusUnavailable"] * 2:
                misses.append(f"a {label} vector cache: {got}")
            path.write_bytes(before)
            if not isinstance(outcome(fid, model), dict):
                misses.append(f"{label}, then put back: it does not load")
    return misses


def memory_4():
    """A load that fails for a passing reason, its files never changing, then one that does not."""
    misses = []
    with made_up() as (root, (fid, *_), model, _):
        build, calls = vectors.build, []

        def fails_once(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise OSError("too many open files")
            return build(*args, **kwargs)
        vectors.build = fails_once
        try:
            got = [outcome(fid, model) for _ in range(2)]
        finally:
            vectors.build = build
        if got[0] != "OSError" or not isinstance(got[1], dict):
            misses.append(f"failed, then tried again: {[g if isinstance(g, str) else 'loaded' for g in got]}")
        hybrid._loaded.clear()
        load, manifest = hybrid._load, root / fid / "manifest.json"

        def changed_meanwhile(*args, **kwargs):
            figure = load(*args, **kwargs)
            manifest.write_bytes(manifest.read_bytes() + b" ")
            return figure
        hybrid._load = changed_meanwhile
        hybrid.load_figure(fid, model, allow_build=False)
        hybrid._load = load
        if hybrid._loaded:
            misses.append("a figure whose file changed while it was read was kept")
    return misses


def memory_5():
    """Whole runs on the fakes, both topologies, through the real loader: the figures in memory
    are the same, byte for byte, after every turn has searched, opened and cited them."""
    import scripts.choir_probe as probe
    misses, real = [], hybrid.load_figure
    with made_up() as (root, cast, model, loads):
        before = {fid: content_hash(hybrid.load_figure(fid, model, allow_build=False))
                  for fid in cast}
        kept = probe.TRACES_DIR, RunTrace.__init__.__defaults__
        restore = probe.install_fakes()
        hybrid.load_figure = real
        traces = root / "traces"
        traces.mkdir()
        probe.TRACES_DIR, RunTrace.__init__.__defaults__ = traces, (traces,)
        try:
            for scores in ((1, 0, 1, 0, 1), (2, 1, 1, 1, 1)):
                events, error, _, summary = asyncio.run(probe.run_case(probe.Scenario(scores=scores)))
                turns = sum(e.type == "figure_bound" for e in events)
                opened = sum(e.type == "passage_opened" for e in events)
                if summary["status"] != "complete" or turns < 4 or opened < 4:
                    misses.append(f"{summary['status']}, {turns} turns, {opened} opened: {error}")
            trace = RunTrace()
            asyncio.run(run_work(trace, every_tool(cast[0], model), "every tool"))
        finally:
            restore()
            probe.TRACES_DIR, RunTrace.__init__.__defaults__ = kept
        if loads != list(cast):
            misses.append(f"the runs loaded figures again: {loads}")
        after = {fid: content_hash(hybrid.load_figure(fid, model, allow_build=False))
                 for fid in cast}
        changed = [fid for fid in cast if after[fid] != before[fid]]
        if changed or loads != list(cast):
            misses.append(f"changed by the runs: {changed}")
        if hybrid.load_figure(cast[0], model, allow_build=False)["vectors"]["vectors"].flags.writeable:
            misses.append("the vectors in memory can be written to")
    return misses


def every_tool(fid, model):
    """A run body that calls each bound tool once on the figure in memory."""
    async def body(trace):
        figure = await vectors.on_model(hybrid.load_figure, fid, model, allow_build=False)
        _, handlers, _ = bind_corpus_tools(figure, model, trace.for_figure(fid))
        first = figure["chunks"][0]["chunk_id"]
        for name, args in (("list_my_works", {}), ("search_my_corpus", {"query": "mind and duty"}),
                           ("open_passage", {"passage_id": first}),
                           ("open_context", {"passage_id": first, "window": 1})):
            result = handlers[name](**args)
            result = await result if inspect.isawaitable(result) else result
            assert "error" not in result, (name, result)
        return {}
    return body


MEMORY_CASES = [
    ("F1 kept while nothing changes; never for allow_build=True, another id or another model", memory_1),
    ("F2 a changed byte in any of the four files loads afresh", memory_2),
    ("F3 an unusable vector cache is CorpusUnavailable, kept figure or not", memory_3),
    ("F4 a failed load is never kept, nor a figure whose files changed meanwhile", memory_4),
    ("F5 whole runs leave the figures in memory as they were", memory_5),
]

QUERIES = ("What makes a life go well?", "governing one's own mind", "duty to parents and children",
           "wealth, work and wages", "the fear of death")


def memory_proof() -> int:
    """Every built figure on the real corpora, five queries each: hybrid.search on a fresh load and
    on the figure in memory, compared whole but for the time the query took to embed."""
    from scripts.preconditions import chunks_path, require_chunks
    from host.cast import load_roster
    figures = [f.figure_id for f in load_roster() if f.corpus == "built"]
    require_chunks([chunks_path(f) for f in figures])
    model, _ = vectors.load_model()
    hybrid._loaded.clear()

    def load_all():
        started = time.perf_counter()
        found = {f: hybrid.load_figure(f, model, allow_build=False) for f in figures}
        return found, time.perf_counter() - started

    def results(figure):
        found = [hybrid.search(figure, model, q) for q in QUERIES]
        for detail in found:
            detail.pop("query_embed_ms")
            detail["semantic"].pop("query_embed_ms")
        return json.dumps(found, sort_keys=True, ensure_ascii=False)

    first, first_s = load_all()
    hashes = {f: content_hash(figure) for f, figure in first.items()}
    second, second_s = load_all()
    print(f"load all {len(figures)}: first {first_s:.1f} s, second {second_s:.2f} s")
    differ = []
    for f in figures:
        if second[f] is not first[f]:
            differ.append(f"{f}: not from memory")
        if results(hybrid._load(f, model, allow_build=False)) != results(second[f]):
            differ.append(f"{f}: other results")
        if content_hash(second[f]) != hashes[f]:
            differ.append(f"{f}: changed by being searched")
    print(f"{len(figures)} figures × {len(QUERIES)} queries, a fresh load against memory: "
          + ("identical" if not differ else f"DIFFERENT {differ}"))
    return 1 if differ else 0


def depth_table(figure, model):
    lines = []
    for query, tracked in TRACKED.items():
        lines.append(f"=== {query!r} ===")
        for depth in DEPTHS:
            detail = hybrid.search(figure, model, query, depth=depth)
            merged = detail["merged"]
            both = sum(m["source"] == "both" for m in merged)
            lines.append(f"-- depth {depth}: both={both}  lexical_only="
                         f"{sum(m['source'] == 'lexical_only' for m in merged)}  semantic_only="
                         f"{sum(m['source'] == 'semantic_only' for m in merged)}  "
                         f"(BM25 matched {detail['lexical_matched_total']})")
            for m in merged:
                lex = f"#{m['lexical_rank']}" if m["lexical_rank"] else "-"
                sem = f"#{m['semantic_rank']}" if m["semantic_rank"] else "-"
                lines.append(f"   {m['rank']}. {m['locator']:<16}[{m['passage_id']}]  "
                             f"{m['source']:<14}lex {lex:<4}sem {sem:<4}rrf {m['rrf_score']:.6f}")
            ranks = {m["passage_id"]: m["rank"] for m in merged}
            tracked_text = "  ".join(f"{name} {'#' + str(ranks[cid]) if cid in ranks else 'out'}"
                                     for name, cid in tracked)
            lines.append(f"   tracked: {tracked_text}")
        lines.append("")
    return "\n".join(lines)


def make_trace_body(figure, model):
    async def body(trace):
        lane = trace.for_figure(FIGURE)
        _, handlers, _ = bind_corpus_tools(figure, model, lane)
        calls = [
            ("list_my_works", {}),
            ("search_my_corpus", {"query": "governing one's own mind"}),
            ("open_passage", {"passage_id": "ma-09-015"}),
            ("open_context", {"passage_id": "ma-01-001", "window": 1}),
            ("search_my_corpus", {"query": "mastering my thoughts"}),
            ("search_my_corpus", {"query": "death and dissolution"}),
            ("search_my_corpus", {"query": "anger at others"}),
            ("search_my_corpus", {"query": "the fifth search"}),          # must be refused
            ("open_passage", {"passage_id": "ma-99-999"}),                # must be refused
            ("open_context", {"passage_id": "ma-05-016", "window": 3}),   # must be refused
        ]
        for number, (name, args) in enumerate(calls, 1):
            started = time.monotonic()
            result = handlers[name](**args)
            if inspect.isawaitable(result):  # search awaits the model's owner thread (K9)
                result = await result
            # Same payload shape as core.llm.call_model's tool_result event.
            lane.emit("tool_result", "figure", {
                "name": name, "call_id": f"probe-{number}", "arguments": args,
                "result": result, "duration_s": round(time.monotonic() - started, 3)})
        return {"tool_calls": len(calls), "figure_id": figure["figure_id"]}
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selftest", action="store_true")
    mode.add_argument("--depth-table", action="store_true")
    mode.add_argument("--trace", action="store_true")
    mode.add_argument("--memory", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.memory:
        sys.exit(memory_proof())

    model, _ = vectors.load_model()
    figure = hybrid.load_figure(FIGURE, model)
    cache = figure["cache"]
    print(f"figure {figure['figure_id']}: {len(figure['chunks'])} chunks, "
          f"chunk figure_ids {sorted({c['figure_id'] for c in figure['chunks']})}, "
          f"vector cache {cache['status'].upper()}", file=sys.stderr)
    if args.depth_table:
        print(depth_table(figure, model))
        return
    trace = RunTrace()
    asyncio.run(run_work(trace, make_trace_body(figure, model), note="2e retrieval probe"))
    print(f"run directory: traces/{trace.run_id}")


if __name__ == "__main__":
    main()
