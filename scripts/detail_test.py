"""The answer's length, tested on frozen inputs: six runs' Editor inputs, each answered at all three levels.

    python -m scripts.detail_test --select [--file FILE]   # no model calls: pick the six, write FILE
    python -m scripts.detail_test --check  [--file FILE]   # no model calls: everything up to call 1
    python -m scripts.detail_test --live   [--file FILE]   # live, at most 36 calls or $1.00

--select applies a rule fixed before anyone looked (select, below) and prints run ids and counts, never a
question or an answer. When the rule cannot give six it prints what it found, writes nothing and stops. FILE (default _tmp/p10g-selection.json) holds the six run ids and input hashes. The rule was amended once, after it
fell short and before any call: where one topology cannot give three, the other fills its place (select).
When that was needed FILE says so, with what the rule gave before.

--live, for each input at each level, in a fixed order: one Editor call through scripts.editor_replay's
run body, the code a run uses; then one Detective model pass on the source run's own compiled input, its
`answer` block (what the Detective is given of the Editor's output) replaced by the new one and nothing
else. Neither is retried beyond the call's own retry rule. An invalid output is recorded, its Detective
pass skipped, and the rest go on. A budget stop ends the test, and so does a request the API refuses as
malformed (a 400): every other would be refused too. The source folders are only read: they are
hashed before and after.

Everything goes to traces/detail-test-<UTC time>/: one ordinary run folder per input and level,
results.json, table.md, and one blind packet per input (the old answer against the new one_paragraph one;
scripts.editor_blind --answer-only), the keys in a folder apart. The table's counts would name the arms,
so it is written and not printed: read the packets first.
"""

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable, NamedTuple

from choir.detective_input import insufficient_turns, serialise
from choir.detective_model import CLASSES, run_model_pass
from choir.editor import (DETAIL_LEVELS, EditorInvalid, editor_request, hub_check_facts,
                          measure_answer)
from choir.veneer import short
from core.config import CALLS, price_for, role_config
from core.llm import BudgetExhausted, estimate_cost
from core.runner import run_work
from core.trace import DETECTIVE_INPUT_FILE, EDITOR_INPUT_FILE, TRACES_DIR, RunTrace
from scripts import editor_blind, editor_replay
from scripts.run_report import finished_runs, liveness

ROOT = Path(__file__).resolve().parent.parent
SELECTION = ROOT / "_tmp" / "p10g-selection.json"
TOPOLOGIES = ("token_ring", "hub_and_spoke")
PER_TOPOLOGY = 3
# The two prompts every candidate was answered with: the ones the detail level replaced.
OLD_PROMPTS = {
    "hub_and_spoke": "82ceadcadb29a21a20d3ca591352bbddd1c19c77eb03935e51bd4f3b1d796cda",
    "token_ring": "f73b1ac20f3c9350c22b0eb6011c4566b5fc3771a15def7ba8a36c62328b3a5a"}
# Read while the new prompts were being written: these runs, and any run of the same question, are out.
READ_BEFORE = ("20261214T201242Z-34a8", "20261214T203542Z-2e72", "20261215T170029Z-9782")
AMENDED = ("The rule was amended after it fell short, before any call was made. It gave only the runs under "
           "`before`: one topology had fewer than three. Its free place now goes first to the newest thin run of "
           "the other topology if no thin run is in yet, otherwise to the other topology's next newest.")
MAX_CALLS = 36
MAX_USD = 1.00


# ---------------------------------------------------------------- --select


class Candidate(NamedTuple):
    run_id: str
    topology: str
    question: str  # never printed
    input_sha256: str
    thin: bool


class Selection(NamedTuple):
    chosen: list[Candidate]  # the chats before the rooms, newest first; six unless `short_of`
    counts: list[tuple[str, int, str]]  # (step, how many were left, of which topology)
    gone: list[str]  # runs of read_before not on this machine: their questions cannot be left out
    short_of: str | None  # why the rule does not give six
    before: list[Candidate] | None = None  # what it gave before a free place was filled


def events_of(run_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in
            (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_thin(events) -> bool:
    """A figure's last turn is insufficient_corpus_basis."""
    last = {}
    for e in events:
        said = e["payload"].get({"contribution": "contribution", "ring_turn": "turn"}
                                .get(e["type"], ""))
        if said:
            last[e["figure"]] = said["status"]
    return "insufficient_corpus_basis" in last.values()


def question_of(events) -> str | None:
    return next((e["payload"].get("canonical_question") for e in events
                 if e["type"] == "choir_input"), None)


def select(root: Path = TRACES_DIR, old_prompts=OLD_PROMPTS, read_before=READ_BEFORE,
           live: Callable[[Path], str] = liveness) -> Selection:
    counts: list[tuple[str, int, str]] = []

    def left(label, rows, topologies=None):
        each = topologies or [c.topology for c in rows if isinstance(c, Candidate)]
        counts.append((label, len(rows), ", ".join(
            f"{each.count(t)} {t}" for t in TOPOLOGIES) if each else ""))
        return rows

    def payloads(events, kind):
        return [e["payload"] for e in events if e["type"] == kind]
    runs = left("finished runs", finished_runs(root))
    runs = left("complete", [d for d in runs if json.loads(
        (d / "summary.json").read_text(encoding="utf-8")).get("status") == "complete"])
    runs = left("live", [d for d in runs if live(d) == "live"])
    rows = [(d, events_of(d)) for d in runs]
    rows = left("not an Editor replay", [r for r in rows if not payloads(r[1], "editor_replay")])
    rows = left("a valid Editor output", [r for r in rows if [
        p.get("valid") for p in payloads(r[1], "editor_output")] == [True]])
    kept = []
    for d, events in rows:
        bound, record = payloads(events, "editor_bound"), payloads(events, "host_decision_record")
        topology = ((record[-1].get("scoring") or {}).get("topology")) if record else None
        if topology in TOPOLOGIES and [b["prompt_sha256"] for b in bound] == [old_prompts[topology]]:
            kept.append((d, events, topology))
    left("answered with the old prompt for its topology", kept, [t for *_, t in kept])
    found = []
    for d, events, topology in kept:
        recorded, file = [p["sha256"] for p in payloads(events, "editor_input")], d / EDITOR_INPUT_FILE
        if file.is_file() and recorded == [sha256(file.read_bytes())]:
            found.append(Candidate(d.name, topology, question_of(events), recorded[0],
                                   is_thin(events)))
    left("its input file matches its recorded hash", found)
    gone = [r for r in read_before if not (root / r / "events.jsonl").is_file()]
    seen = {question_of(events_of(root / r)) for r in read_before if r not in gone}
    found = left("not read while the prompts were written, nor the same question",
                 [c for c in found if c.run_id not in read_before and c.question not in seen])
    newest: dict[str, Candidate] = {}
    for c in sorted(found, key=lambda c: c.run_id, reverse=True):
        newest.setdefault(c.question, c)
    pool = left("one per question, the newest", list(newest.values()))
    left("of them thin", [c for c in pool if c.thin])
    chosen = [c for t in TOPOLOGIES for c in [c for c in pool if c.topology == t][:PER_TOPOLOGY]]
    left("the newest three of each topology", chosen)
    before = None
    if len(chosen) < PER_TOPOLOGY * len(TOPOLOGIES):  # the amendment: the other topology fills it
        before = list(chosen)
        for t in TOPOLOGIES:
            spare = [c for c in pool if c.topology != t and c not in chosen]  # newest first
            while spare and len(chosen) < PER_TOPOLOGY * len(TOPOLOGIES):
                thin = [c for c in spare if c.thin] if not any(c.thin for c in chosen) else []
                chosen.append((thin or spare)[0])
                spare.remove(chosen[-1])
        chosen.sort(key=lambda c: c.run_id, reverse=True)
        chosen.sort(key=lambda c: TOPOLOGIES.index(c.topology))
        left("with a free place filled from the other topology", chosen)
    if len(chosen) != PER_TOPOLOGY * len(TOPOLOGIES):
        return Selection(chosen, counts, gone, f"{len(chosen)} found, not six", before)
    if not any(c.thin for c in chosen):
        oldest = min(chosen, key=lambda c: c.run_id)
        thin = [c for c in pool if c.thin]  # newest first
        instead = next((c for c in thin if c.topology == oldest.topology), next(iter(thin), None))
        if instead is None:
            return Selection(chosen, counts, gone, "none of the candidates is thin", before)
        chosen = [c for c in chosen if c is not oldest] + [instead]
        chosen.sort(key=lambda c: c.run_id, reverse=True)
        chosen.sort(key=lambda c: TOPOLOGIES.index(c.topology))
        left("after a thin run took the place of the oldest", chosen)
    return Selection(chosen, counts, gone, None, before)


def write_selection(chosen: list[Candidate], path: Path, before: list[Candidate] | None = None) -> str:
    """The six run ids and input hashes, and the amendment if it was used; returns the file's SHA-256."""
    def rows(candidates):
        return [{"run_id": c.run_id, "input_sha256": c.input_sha256} for c in candidates]
    said = {} if before is None else {"amended": AMENDED, "before": rows(before)}
    data = (json.dumps({**said, "inputs": rows(chosen)}, indent=2) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha256(data)


def run_select(path: Path) -> int:
    chosen, counts, gone, short_of, before = select()
    for label, n, each in counts:
        print(f"{n:>5}  {label}{f' ({each})' if each else ''}")
    if gone:
        print(f"NOTE  not on this machine, so a run of the same question could not be left out: "
              f"{', '.join(gone)}")
    for c in chosen:
        print(f"{c.run_id}  {c.topology:<14} {'thin' if c.thin else 'not thin':<9} "
              f"input {c.input_sha256}")
    if short_of:
        print(f"STOPPED  the rule does not give six: {short_of}. Nothing written")
        return 1
    print(f"written {path.name} · sha256 {write_selection(chosen, path, before)}")
    return 0


# ---------------------------------------------------------------- --check


class Source(NamedTuple):
    """One selected run, loaded and verified: what its three Editor calls and Detective passes read."""
    loaded: dict[str, Any]  # scripts.editor_replay.load_source, with the configured Editor
    document: dict[str, Any]  # its own compiled Detective input
    insufficient: set[tuple[str, int]]
    names: dict[str, str]  # each figure's short name, as an answer would write it
    old: dict[str, Any]  # its own answer, measured, and its Groundedness
    tokens: dict[str, tuple[int, int]]  # role → (input, output) of its own calls


def load(run_id: str, input_sha: str, root: Path) -> Source:
    """Raises ValueError naming what does not hold."""
    folder = root / run_id
    loaded = editor_replay.load_source(folder)
    if loaded is None or loaded["sha256"] != input_sha:
        raise ValueError(f"{run_id}: its input is not the selected one")
    events = events_of(folder)
    recorded = [e["payload"] for e in events if e["type"] == "detective_input"]
    data = (folder / DETECTIVE_INPUT_FILE).read_bytes()
    if [p["sha256"] for p in recorded] != [sha256(data)]:
        raise ValueError(f"{run_id}: {DETECTIVE_INPUT_FILE} does not match its event")
    document = json.loads(data)
    if serialise(document) != data or not document.get("answer"):
        raise ValueError(f"{run_id}: its Detective input cannot be rebuilt, or holds no answer")
    report = json.loads((folder / "detective.json").read_text(encoding="utf-8"))
    words, paragraphs = measure_answer(document["answer"]["answer"])
    tokens = {}
    for role in ("editor", "detective"):
        trips = [e["payload"] for e in events if e["type"] == "round_trip" and e["role"] == role]
        tokens[role] = (sum(t["input_tokens"] for t in trips), sum(t["output_tokens"] for t in trips))
    return Source(
        {**loaded, "config": None, "used": role_config("editor")}, document,
        insufficient_turns(folder, recorded[0]["events_upto_seq"]),
        {f["figure_id"]: short(f["figure_id"], f["name"]) for f in document["figures"]},
        {"words": words, "paragraphs": paragraphs,
         "groundedness": ((report.get("model_pass") or {}).get("groundedness") or {}).get("ratio")},
        tokens)


def load_all(path: Path, root: Path) -> list[Source]:
    rows = json.loads(path.read_text(encoding="utf-8"))["inputs"]
    if len({r["run_id"] for r in rows}) != len(rows) or len(rows) * len(DETAIL_LEVELS) * 2 > MAX_CALLS:
        raise ValueError(f"{path.name} does not hold up to six different runs")
    return [load(r["run_id"], r["input_sha256"], root) for r in rows]


def request_of(source: Source, level: str) -> dict[str, Any]:
    """What differs from call to call in the Editor's request: its input items and its format."""
    loaded = source.loaded
    facts = loaded["facts"] or hub_check_facts(loaded["baseline"], loaded["fact_ids"])
    return editor_request(loaded["spec"], loaded["text"], level, facts)


def estimate(source: Source) -> float:
    """One Editor call and one Detective call at list price, nothing cached, the tokens the source's
    own calls took."""
    return sum(estimate_cost(price_for(role_config(role).model), given, 0, 0, written)
               for role, (given, written) in source.tokens.items())


def run_check(path: Path, root: Path | None = None) -> int:
    """Everything up to the first call, for every input at every level."""
    try:
        sources = load_all(path, root or TRACES_DIR)
    except (OSError, ValueError, KeyError) as error:
        print(f"FAIL  {error}\ncheck: FAILED")
        return 1
    print(f"selection           {path.name} · sha256 {sha256(path.read_bytes())}")
    for s in sources:
        requests = [request_of(s, level) for level in DETAIL_LEVELS]
        listed = requests[0]["text_format"]["schema"].get("$defs", {}).get(
            "cited_passage", {}).get("enum", [])
        print(f"{s.loaded['run_id']}  {s.loaded['topology']:<14} input {s.loaded['sha256'][:12]}… · "
              f"{len(listed)} passages to choose from · "
              + " · ".join(r["input_items"][1]["content"] for r in requests))
    each = [estimate(s) for s in sources]
    print(f"calls               {len(sources) * len(DETAIL_LEVELS) * 2} "
          f"({len(sources)} inputs × {len(DETAIL_LEVELS)} levels × the Editor and the Detective)")
    print(f"estimated cost      ${sum(each) * len(DETAIL_LEVELS):.4f} at list price with nothing cached, "
          f"from the source runs' own token counts (limit ${MAX_USD:.2f})")
    print("check: ok")
    return 0


# ---------------------------------------------------------------- --live


def with_answer(document: dict[str, Any], synthesis: dict[str, Any]) -> bytes:
    """The source's compiled Detective input, its answer block's fields taken from the new synthesis."""
    return serialise({**document, "answer": {k: synthesis[k] for k in document["answer"]}})


def folder_sha256(folder: Path) -> str:
    """One hash over every file's path and bytes."""
    whole = hashlib.sha256()
    for file in sorted(p for p in folder.rglob("*") if p.is_file()):
        whole.update(f"{file.relative_to(folder).as_posix()}\0{sha256(file.read_bytes())}\n".encode())
    return whole.hexdigest()


def named(answer: str, names: dict[str, str]) -> list[str]:
    """The figures the answer names, in cast order."""
    return [f for f, name in names.items() if re.search(rf"\b{re.escape(name)}\b", answer)]


async def one(source: Source, level: str, root: Path, left_usd: float) -> dict[str, Any]:
    """One input at one level, as a run of its own under `root`. Raises BudgetExhausted alone."""
    trace = RunTrace(root)
    trace.set_run_cap(min(CALLS.run_cap_usd, left_usd), "cli")
    row: dict[str, Any] = {"source_run_id": source.loaded["run_id"], "detail": level,
                           "topology": source.loaded["topology"], "run_id": trace.run_id,
                           "valid": False, "pass": None, "stopped": False, "refused": False}

    async def body(trace: RunTrace) -> dict[str, Any]:
        done = await editor_replay.replay(trace, {**source.loaded, "detail": level})
        synthesis = json.loads((trace.dir / "editor_output.json").read_text(
            encoding="utf-8"))["parsed"]["synthesis"]
        row.update(valid=True, named=named(synthesis["answer"], source.names),
                   shortfall=bool((synthesis["shortfall"] or "").strip()))
        data = with_answer(source.document, synthesis)
        name, sha = trace.write_detective_input(data)
        trace.emit("detective_input", "detective", {"file": name, "sha256": sha,
                                                    "source_run_id": source.loaded["run_id"]})
        section = await run_model_pass(trace, data, source.insufficient,
                                       ledger_version=2)  # as when this test was run
        row["pass"] = section["status"]
        row["stopped"] = section.get("class") == "budget_exhausted"
        if section["status"] == "ok":
            g = section["groundedness"]
            row.update(ledger={c: g[c] for c in CLASSES}, groundedness=g["ratio"])
        return done
    try:
        await run_work(trace, body, f"detail test: {source.loaded['run_id']} at {level}")
    except BudgetExhausted:
        row["stopped"] = True
    except EditorInvalid:
        pass  # recorded in its trace and as not valid here; its Detective pass is skipped
    except Exception as error:  # noqa: BLE001 — recorded, and the rest go on
        row["error"] = type(error).__name__
    events = events_of(trace.dir)
    trips = [(e["role"], e["payload"]) for e in events if e["type"] == "round_trip"]
    output = next((e["payload"] for e in events if e["type"] == "editor_output"), {})
    row["refused"] = any(e["type"] == "round_trip_failed" and e["payload"].get("status") == 400
                         for e in events)
    row.update(words=output.get("answer_words"), paragraphs=output.get("answer_paragraphs"),
               calls=sum(e["type"] in ("editor_bound", "detective_bound") for e in events),
               editor_s=round(sum(p["latency_s"] for r, p in trips if r == "editor"), 1),
               seconds=round(sum(p["latency_s"] for _, p in trips), 1),
               cost_usd=round(trace.spent_usd, 8))
    return row


def table(sources: list[Source], rows: list[dict[str, Any]]) -> str:
    """Per input: the source run's own answer, then each level's."""
    def shown(x):
        return "–" if x is None else f"{x:.2f}" if isinstance(x, float) else str(x)
    head = ["input", "topology", "answer", "valid", "words", "paragraphs", "figures named",
            "shortfall", *CLASSES, "Groundedness", "Editor s", "both s", "cost $"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in sources:
        old = [s.loaded["run_id"], s.loaded["topology"], "its own, before", "yes", s.old["words"],
               s.old["paragraphs"], None, None, *[None] * len(CLASSES), s.old["groundedness"],
               None, None, None]
        out.append("| " + " | ".join(map(shown, old)) + " |")
        for r in (r for r in rows if r["source_run_id"] == s.loaded["run_id"]):
            ledger = r.get("ledger") or {}
            out.append("| " + " | ".join(map(shown, [
                "", "", r["detail"], "yes" if r["valid"] else "no", r["words"], r["paragraphs"],
                len(r["named"]) if r["valid"] else None,
                ("yes" if r["shortfall"] else "none") if r["valid"] else None,
                *[ledger.get(c) for c in CLASSES], r.get("groundedness"), r["editor_s"],
                r["seconds"], f"{r['cost_usd']:.4f}"])) + " |")
    return "\n".join(out) + "\n"


async def run_live(path: Path, root: Path | None = None) -> int:
    root = root or TRACES_DIR
    if run_check(path, root) != 0:
        print("nothing started (0 model calls)")
        return 1
    sources = load_all(path, root)
    folders = [root / s.loaded["run_id"] for s in sources]
    before = [folder_sha256(f) for f in folders]
    out = root / f"detail-test-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out.mkdir()
    rows: list[dict[str, Any]] = []
    stopped = None
    for source in sources:
        for level in DETAIL_LEVELS:
            calls, spent = sum(r["calls"] for r in rows), sum(r["cost_usd"] for r in rows)
            if calls + 2 > MAX_CALLS or spent >= MAX_USD:
                stopped = f"{calls} calls, ${spent:.4f}: the limit"
            if stopped:
                break
            rows.append(await one(source, level, out, MAX_USD - spent))
            r = rows[-1]  # kept as it goes: a crash loses nothing. No count of words is printed
            (out / "results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
            print(f"{r['source_run_id']}  {level:<17} {'valid' if r['valid'] else 'INVALID':<8} "
                  f"Detective {r['pass'] or 'skipped'} · {r['seconds']} s · ${r['cost_usd']:.4f}",
                  flush=True)
            stopped = ("the API refused a request as malformed (400)" if r["refused"] else
                       "a call stopped on its budget" if r["stopped"] else None)
            if stopped:
                break
        if stopped:
            break
    (out / "table.md").write_text(table(sources, rows), encoding="utf-8")
    if stopped:
        print(f"STOPPED  {stopped}")
    after = [folder_sha256(f) for f in folders]
    changed = [f.name for f, was, now in zip(folders, before, after) if now != was]
    for f, was, now in zip(folders, before, after):
        print(f"{f.name}  before {was} · after {now}")
    print(f"source folders      {'CHANGED ' + ', '.join(changed) if changed else 'unchanged'}")
    print(f"calls               {sum(r['calls'] for r in rows)} · "
          f"${sum(r['cost_usd'] for r in rows):.4f}")
    for source, folder in zip(sources, folders):
        new = next((r for r in rows if r["source_run_id"] == source.loaded["run_id"]
                    and r["detail"] == DETAIL_LEVELS[0] and r["valid"]), None)
        if new is None:
            print(f"no packet for {source.loaded['run_id']}: no valid {DETAIL_LEVELS[0]} answer")
            continue
        try:
            packet, seal = editor_blind.write_packet([folder, out / new["run_id"]], answer_only=True,
                                                     out_root=out / "packets", key_root=out / "keys")
        except editor_blind.Refused as error:
            print(f"no packet for {source.loaded['run_id']}: {error}")
            continue
        print(f"packet              {packet.relative_to(root)} · key sealed, sha256 {seal}")
    print(f"table               {out.name}/table.md (its counts name the arms: read the packets first)")
    return 1 if stopped or changed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--select", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--file", type=Path, default=SELECTION)
    args = parser.parse_args()
    if args.select:
        return run_select(args.file)
    return run_check(args.file) if args.check else asyncio.run(run_live(args.file))


if __name__ == "__main__":
    sys.exit(main())
