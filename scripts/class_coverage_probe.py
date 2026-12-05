"""Class coverage: which post-500-BCE concepts would the class questions draw on, anywhere in the tree?

    python -m scripts.class_coverage_probe <letter>       # 6 live calls for a 3-question class
    python -m scripts.class_coverage_probe --all          # at most 114 live calls (57 × 2)
    python -m scripts.class_coverage_probe --from-trace traces/<run_id>   # no calls
    python -m scripts.class_coverage_probe --selftest     # offline, scripted relay; no calls

Offline build tooling (Decisions D3, D4 sort 1). The questions come from
horizons/probe_questions/classes/<letter>.json. For each question, once: a `builder` call answers
it as a well-informed person today, and a second lists the concepts in that answer that did not
exist anywhere before 500 BCE — horizon_coverage_probe's own answer and extraction code. Then,
with no model, each term is classified against every term of every sense in the tree, whatever
its tradition (horizon_coverage_probe.classify_tree). Changes no Horizon file. --from-trace
re-classifies an earlier run against the current tree: no calls, and nothing is written.

The model only proposes candidates; whether a gap matters is a human call.
"""

import argparse
import asyncio
from functools import partial
import json
from pathlib import Path
import sys
import tempfile

from core.llm import LLMResult
from core.runner import relay
from epistemic import horizon
from scripts import horizon_coverage_probe as hcp
from scripts.generate_class_questions import CLASS_LETTERS, CLASSES_DIR

EXTRACT_YEAR = -500
MAX_CALLS = 114  # 19 classes × 3 questions × (answer + extraction)
STATUSES = ("mapped", "near", "unmapped")


def plan(letters, root=CLASSES_DIR):
    """[(letter, question_number, question)]; refuses a missing file or more than MAX_CALLS."""
    items = []
    for letter in letters:
        if not (Path(root) / f"{letter}.json").is_file():
            raise hcp.ProbeStopped(f"no class questions for {letter}: {letter}.json does not "
                                   f"exist (python -m scripts.generate_class_questions {letter})")
        questions = hcp.load_questions(letter, root=root)
        items += [(letter, n, q) for n, q in enumerate(questions, 1)]
    if 2 * len(items) > MAX_CALLS:
        raise hcp.ProbeStopped(f"{len(items)} questions need {2 * len(items)} calls; "
                               f"the cap is {MAX_CALLS}")
    return items


def classified(items, index):
    return [{**{k: item[k] for k in (*hcp.FIELDS, hcp.why_field(EXTRACT_YEAR))},
             **hcp.classify_tree(item["term"], index)} for item in items]


async def body(trace, items, lineages):
    index = hcp.tree_index(lineages)
    call = hcp.BuilderCalls(trace, max_calls=MAX_CALLS)
    records = []
    for letter, number, question in items:
        answer, extraction, extra = await hcp.answer_and_extract(call, trace, question, 1,
                                                                 EXTRACT_YEAR)
        rows = classified([i.model_dump() for i in extraction.items], index)
        record = {"class": letter, "question_number": number, "question": question,
                  "answer": answer, "extra_message_items": extra, "items": rows}
        raw_file = trace.write_raw(f"class-coverage-{letter}-q{number}", record)
        trace.emit("class_coverage_answer", "builder", {
            "class": letter, "question_number": number, "raw_file": raw_file,
            "extracted": len(rows),
            "statuses": {s: sum(r["status"] == s for r in rows) for s in STATUSES}})
        records.append(record)
    report = build_report(records, call.calls, call.spent)
    trace.emit("class_coverage_report", "builder", report)
    return {"calls": call.calls, "cost_usd": round(call.spent, 8), "counts": report["counts"]}


def build_report(records, calls, spent):
    by_class = {}
    for record in records:
        for row in record["items"]:
            entry = {"question_number": record["question_number"], "term": row["term"],
                     "concept": row["concept"], "emerged": row["emerged"],
                     "status": row["status"], "stems": row["stems"]}
            if row["status"] == "mapped":
                entry["matched"] = row["matched"]
            elif row["status"] == "near":
                entry["candidates"] = row["candidates"]
            by_class.setdefault(record["class"], []).append(entry)
    rows = [r for record in records for r in record["items"]]
    counts = {"extracted": len(rows), **{s: sum(r["status"] == s for r in rows) for s in STATUSES}}
    return {"answers": len(records), "counts": counts, "by_class": by_class,
            "calls": calls, "cost_usd": round(spent, 8)}


def where(m):
    return f"{m['sense_id']}:{m['term']}"


def render(report):
    out = []
    for letter, rows in report["by_class"].items():
        out += ["", f"=== class {letter}", f"{'q':<3}{'term':<32}{'concept':<30}{'emerged':<16}status"]
        for r in rows:
            detail = ""
            if r["status"] == "mapped":
                detail = "  -> " + "; ".join(where(m) for m in r["matched"])
            elif r["status"] == "near":
                detail = "  ~ " + "; ".join(where(m) for m in r["candidates"])
            out.append(f"{r['question_number']:<3}{r['term'][:31]:<32}{r['concept'][:29]:<30}"
                       f"{r['emerged'][:15]:<16}{r['status']}{detail}")
    c = report["counts"]
    out += ["", f"counts: extracted {c['extracted']} · mapped {c['mapped']} · near {c['near']} · "
            f"unmapped {c['unmapped']}",
            f"calls: {report['calls']} · estimated cost: ${report['cost_usd']:.8f}"]
    return "\n".join(out)


def read_records(trace_dir):
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(Path(trace_dir).glob("raw/*-class-coverage-*.json"))]


def tree_lineages(root=horizon.HORIZONS_DIR):
    return horizon.load_tree(root)[1]


def run_report(trace_dir):
    """The run's own class_coverage_report payload (calls, cost, counts), or None."""
    path = Path(trace_dir) / "events.jsonl"
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as f:
        for text in f:
            if '"class_coverage_report"' in text:
                event = json.loads(text)
                if event["type"] == "class_coverage_report":
                    return event["payload"]
    return None


def results(trace_dir, records, report):
    """The results file: per class, per question, every term and its tree-wide status. The
    questions are kept; the answer texts are not (they stay in the trace)."""
    run = run_report(trace_dir)
    by_class = {}
    for r in records:
        by_class.setdefault(r["class"], []).append(
            {"question_number": r["question_number"], "question": r["question"],
             "extra_message_items": r["extra_message_items"], "items": r["items"]})
    return {"schema_version": "1", "trace_id": Path(trace_dir).name,
            "run": None if run is None else {k: run[k] for k in ("calls", "cost_usd", "counts")},
            "classified": "re-classified from the trace against the tree at write time "
                          "(class_coverage_probe --from-trace --results)",
            "extract_year": EXTRACT_YEAR, "counts": report["counts"], "by_class": by_class}


def from_trace(trace_dir, lineages=None, out=print, results_path=None):
    """Re-classify an earlier run's extractions against the current tree. No calls. Writes
    nothing unless results_path is given, then only that file."""
    index = hcp.tree_index(tree_lineages() if lineages is None else lineages)
    records = [{**r, "items": classified(r["items"], index)} for r in read_records(trace_dir)]
    if not records:
        out(f"no class coverage answers under {trace_dir}/raw")
        return None
    report = build_report(records, calls=0, spent=0.0)
    out(f"re-classified {len(records)} answers from {trace_dir} against the current tree; 0 calls")
    out(render(report))
    if results_path is not None:
        Path(results_path).write_text(json.dumps(results(trace_dir, records, report), indent=2,
                                                 ensure_ascii=False) + "\n", encoding="utf-8")
        out(f"wrote {results_path}")
    return report


def line(event):
    p = event.payload
    if event.type == "class_coverage_answer":
        detail = f"{p['class']} q{p['question_number']} · {p['extracted']} items · {p['statuses']}"
    elif event.type == "class_coverage_report":
        detail = "(below)"
    else:
        detail = json.dumps(p, ensure_ascii=False)[:300]
    return f"#{event.seq:<3} {event.type:<28} {event.role:<8} {detail}"


async def run(items, lineages, out=print):
    events = []
    async for event in relay(partial(body, items=items, lineages=lineages),
                             "class coverage probe", render=lambda e: e):
        out(line(event))
        events.append(event)
    return events


async def main(letters):
    try:
        items = plan(letters)
    except hcp.ProbeStopped as error:
        print(f"REFUSED: {error}")
        return 1
    events = []
    try:
        events = await run(items, tree_lineages())
    except Exception as error:
        print(f"RUN FAILED: {error!r}")
    if not events:
        return 1
    print(f"\ntrace: traces/{events[-1].run_id}")
    report = next((e.payload for e in events if e.type == "class_coverage_report"), None)
    if report:
        print(render(report))
    return 0 if events[-1].type == "run_complete" else 1


# ---- selftest: synthetic tree, scripted relay, no calls ----

def _sense(lineage_id, name, tradition, year, terms):
    return {"sense_id": f"{lineage_id}.{name}", "label": name, "summary": name,
            "available_in": [{"tradition": tradition, "from": year, "precision": "century"}],
            "prerequisites": [], "terms": terms, "markers": [], "hazards": [],
            "sources": [{"citation": "selftest", "note": "synthetic"}], "confidence": "low"}


def toy_lineages():
    raw = [{"schema_version": "1", "lineage_id": "toy_habit", "label": "toy", "lcc_class": "B",
            "wikidata": None, "senses": [
                _sense("toy_habit", "old", "greco-roman", -400, ["habit"]),
                _sense("toy_habit", "new", "global-modern", 1990, ["habit stacking"])]},
           {"schema_version": "1", "lineage_id": "toy_qi", "label": "toy", "lcc_class": "R",
            "wikidata": None, "senses": [
                _sense("toy_qi", "han", "han-chinese", -100, ["meridian flow"])]}]
    return [horizon.Lineage.model_validate(r) for r in raw]


TOY_ITEMS = [("meridian flow", "mapped"), ("habit loop", "near"), ("smartphone", "unmapped")]


def scripted(seen):
    """A call_model stand-in: answers in plain text, extractions in the strict schema."""
    async def call_model(*, role, instructions, input_items, tools, handlers, trace,
                         max_round_trips=8, text_format=None):
        seen.append({"role": role, "instructions": instructions, "text_format": text_format})
        if text_format is None:
            texts = ["A scripted answer."]
        else:
            why = hcp.why_field(EXTRACT_YEAR)
            texts = [json.dumps({"items": [{"term": t, "concept": t, "emerged": "1900s",
                                            why: "scripted"} for t, _ in TOY_ITEMS]})]
        return LLMResult(text="".join(texts), stop_reason="answered", round_trips=1,
                         input_tokens=0, cached_input_tokens=0, cache_write_tokens=0,
                         output_tokens=0, reasoning_tokens=0, cost_usd=0.0, message_texts=texts)
    return call_model


def _case(label, ok, detail=""):
    print(f"  {label:<66} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def selftest():
    failures = 0
    lineages = toy_lineages()
    index = hcp.tree_index(lineages)
    han = hcp.classify_tree("meridian flows", index)
    failures += _case("(a) a term found only in a han-chinese sense maps, with its sense",
                      han["status"] == "mapped"
                      and [m["sense_id"] for m in han["matched"]] == ["toy_qi.han"],
                      f"{han['status']} {han.get('matched', han.get('candidates'))}")
    near = hcp.classify_tree("habit loop", index)
    failures += _case("(b) a term containing a tree term is near, candidates recorded",
                      near["status"] == "near"
                      and [m["sense_id"] for m in near["candidates"]] == ["toy_habit.old"],
                      str(near.get("candidates")))
    none = hcp.classify_tree("smartphone", index)
    failures += _case("(c) a term in no sense is unmapped", none["status"] == "unmapped")

    instructions = hcp.extract_instructions(EXTRACT_YEAR)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "B.json").write_text(json.dumps({
            "schema_version": "1", "source": "selftest",
            "questions": ["First toy question?", "Second toy question?"]}), encoding="utf-8")
        items = plan(["B"], root=tmp)
        seen, original = [], hcp.call_model
        hcp.call_model = scripted(seen)
        try:
            events = asyncio.run(run(items, lineages, out=lambda _: None))
        finally:
            hcp.call_model = original
        extracts = [s for s in seen if s["text_format"] is not None]
        failures += _case('(d) every extraction prompt reads "before 500 BCE"',
                          len(extracts) == 2 and "before 500 BCE" in instructions
                          and all("before 500 BCE" in s["instructions"] for s in extracts)
                          and all(s["text_format"]["name"] == "post_500bce_concepts"
                                  for s in extracts),
                          f"{len(extracts)} extraction calls")
        report = next((e.payload for e in events if e.type == "class_coverage_report"), None)
        expected = {"extracted": 6, "mapped": 2, "near": 2, "unmapped": 2}
        ok = (events[-1].type == "run_complete" and len(seen) == 4 and report is not None
              and report["counts"] == expected and report["calls"] == 4
              and all(s["role"] == "builder" for s in seen))
        failures += _case("(e) scripted run: 2 questions, 4 scripted calls, statuses as expected",
                          ok, f"{len(seen)} calls, {report and report['counts']}")
        trace_dir = horizon.HORIZONS_DIR.parent / "traces" / events[-1].run_id
        again = from_trace(trace_dir, lineages, out=lambda _: None)
        failures += _case("(f) --from-trace re-classifies the run identically, 0 calls",
                          again is not None and again["by_class"] == report["by_class"]
                          and again["calls"] == 0 and len(seen) == 4)
        out_path = Path(tmp) / "results.json"
        from_trace(trace_dir, lineages, out=lambda _: None, results_path=out_path)
        written = out_path.is_file()
        text = out_path.read_text(encoding="utf-8") if written else ""
        data = json.loads(text) if written else {}
        terms = [i for qs in data.get("by_class", {}).values() for q in qs for i in q["items"]]
        tally = {"extracted": len(terms),
                 **{s: sum(i["status"] == s for i in terms) for s in STATUSES}}
        failures += _case("(i) --results writes the file, no answer text, counts match",
                          written and "A scripted answer." not in text
                          and not any("answer" in q for qs in data["by_class"].values()
                                      for q in qs)
                          and tally == report["counts"] == data["counts"]
                          and data["run"]["calls"] == 4, f"{tally}")
        for letter in CLASS_LETTERS:
            (Path(tmp) / f"{letter}.json").write_text(json.dumps({
                "schema_version": "1", "source": "selftest",
                "questions": ["One?", "Two?", "Three?", "Four?"]}), encoding="utf-8")
        try:
            plan(CLASS_LETTERS, root=tmp)
            failures += _case("(g) a plan over 114 calls is refused before any call", False,
                              "NOT REFUSED")
        except hcp.ProbeStopped as error:
            failures += _case("(g) a plan over 114 calls is refused before any call", True,
                              str(error))
        try:
            plan(["Z"], root=Path(tmp) / "empty")
            failures += _case("(h) a class with no questions file is refused", False,
                              "NOT REFUSED")
        except hcp.ProbeStopped as error:
            failures += _case("(h) a class with no questions file is refused", True, str(error))
    print(f"\ntrace (scripted): traces/{events[-1].run_id}")
    print("SELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("letter", nargs="?", choices=CLASS_LETTERS)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--from-trace", type=Path, metavar="RUN_DIR")
    parser.add_argument("--results", type=Path, metavar="PATH",
                        help="with --from-trace: write the results JSON (no answer texts)")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.results and not args.from_trace:
        parser.error("--results needs --from-trace")
    if args.from_trace:
        sys.exit(0 if from_trace(args.from_trace, results_path=args.results) is not None else 1)
    if bool(args.letter) == args.all:
        parser.error("give one class letter, --all, --from-trace or --selftest")
    sys.exit(asyncio.run(main(list(CLASS_LETTERS) if args.all else [args.letter])))
