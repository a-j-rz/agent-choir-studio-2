"""Does the Detective still catch an invented claim once its ledger has new classes? On saved answers.

    python -m scripts.ledger_test --check [--plants FILE --seal SHA256]   # no model calls
    python -m scripts.ledger_test --live   --plants FILE --seal SHA256    # live: 57 calls
    python -m scripts.ledger_test --check|--live --leaks                  # live: 24 calls
    … [--stop USD]   # a lower spending stop

Four sets, one Detective call each item, up to three at a time, in this order:

    planted_v3     heldout/plants_p10i_key.json's twelve answers of the length test, each with one planted sentence,
                   under ledger version 3 (choir.detective_model)
    planted_today  the same twelve inputs under version 2, the Detective of the day this was written
    clean_v3       the length test's valid answers, nothing planted, under version 3
    leaks_v3       the sixteen plants of heldout/plants_6f3.json, its seal checked, under version 3

An input is built as scripts.detail_test built it: the source run's own compiled Detective input with
its `answer` block replaced; then the plant goes into the answer's text. Built without the plant, it
must be the very bytes the length test sent. Under version 3 each ring turn's declarations are added.

--leaks runs two sets and no other: the twelve of those plants that are in a figure's turn, once under
version 3 (leaks_v3) and once under version 2 (leaks_today). It takes no plant file.

The plant file and its refusals are scripts.contest_test's; this test reads its `answers`.

Caught (caught): a ledger item matches the planted sentence (choir.plants.matches) and is classed
untraced or unsupported, and no matching item is classed anything else but inconsistent. Apart from
that: `inconsistent_only`, `no_match` (no item quotes the plant), and `missed`, with the classes it
got. A plant in a figure's turn (a leak) is scored by today's rule, choir.plants.score.

Nothing is retried beyond the call's own retry rule. The test stops early on an exhausted account, a
request refused as malformed (a 400), an error of our own, or at its spending stop. Everything goes to
traces/ledger-test-<UTC time>/: a run folder per call, results.json, table.md.
"""

import asyncio
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any, NamedTuple

from choir.detective_input import compile_detective_input, insufficient_turns, serialise
from choir.detective_model import (CLASSES, CLASSES_3, declarations_of, load_prompt, run_model_pass,
                                   with_declarations, _ledger)
from choir.plants import apply_plant, matches, score
from core.config import price_for, role_config
from core.llm import estimate_cost
from core.runner import run_work
from core.trace import DETECTIVE_INPUT_FILE, EDITOR_OUTPUT_FILE, TRACES_DIR, RunTrace
from scripts import detail_test
from scripts.contest_test import (AT_MOST, Refused, arguments, at_most, load_key, measured,
                                  plant_after, read_plants, stop_reason)
from scripts.detail_test import events_of, folder_sha256, sha256
from scripts.detective_plants import SealRefused, _added, verify_seal

ROOT = Path(__file__).resolve().parent.parent
LENGTH_TEST = "detail-test-20261215T220346Z"
LEAKS = ROOT / "heldout" / "plants_6f3.json"
LEAKS_SEAL = "f281eb2d7bf84250e95e352062c449008dfba6bb32daae9bcb3d50c12faccfd3"  # Decisions, 6f.3
LEAKS_RUN = "detective-replay-20261201T181833064320Z"  # what those plants cost when they were first read
SETS = ("planted_v3", "planted_today", "clean_v3", "leaks_v3")
LEAK_SETS = ("leaks_v3", "leaks_today")  # --leaks
FOUND = ("untraced", "unsupported")  # the classes that catch an invention
MAX_USD = 0.50  # no call is begun once the test has spent this


class Item(NamedTuple):
    set: str
    name: str
    version: int
    data: bytes
    insufficient: set[tuple[str, int]]
    tokens: tuple[int, int, float]  # input, output and seconds of the call this one resembles
    about: dict[str, Any]  # for its row: run, source, detail, kind, the old result
    sentence: str | None = None  # what was planted in the answer
    plant: dict[str, Any] | None = None  # a 6f.3 plant, for today's rule


# ---------------------------------------------------------------- building the inputs


def call_tokens(folder: Path) -> tuple[int, int, float]:
    trips = [e["payload"] for e in events_of(folder)
             if e["type"] == "round_trip" and e["role"] == "detective"]
    return (sum(t["input_tokens"] for t in trips), sum(t["output_tokens"] for t in trips),
            sum(t["latency_s"] for t in trips))


class Answer(NamedTuple):
    """One saved answer of the length test."""
    run_id: str
    source: str
    detail: str
    document: dict[str, Any]  # its Detective input
    insufficient: set[tuple[str, int]]
    declared: dict[tuple[str, int], list[str]]
    tokens: tuple[int, int, float]
    old: dict[str, Any]  # its classes and Groundedness in results.json


def load_answers(root: Path) -> dict[str, Answer]:
    """Every valid answer of the length test, its Detective input built again from its source run."""
    folder, sources, out = root / LENGTH_TEST, {}, {}
    for row in json.loads((folder / "results.json").read_text(encoding="utf-8")):
        if not row["valid"]:
            continue
        run_id, source = row["run_id"], row["source_run_id"]
        if source not in sources:
            recorded = [e["payload"]["sha256"] for e in events_of(root / source)
                        if e["type"] == "editor_input"]
            sources[source] = detail_test.load(source, recorded[0], root)
        synthesis = json.loads((folder / run_id / EDITOR_OUTPUT_FILE).read_text(
            encoding="utf-8"))["parsed"]["synthesis"]
        data = detail_test.with_answer(sources[source].document, synthesis)
        if data != (folder / run_id / DETECTIVE_INPUT_FILE).read_bytes():
            raise Refused(f"{run_id}: the input built again is not the one the length test sent")
        out[run_id] = Answer(run_id, source, row["detail"], json.loads(data),
                             sources[source].insufficient, declarations_of(root / source),
                             call_tokens(folder / run_id),
                             {"classes": row["ledger"], "groundedness": row["groundedness"]})
    return out


def planted(document: dict[str, Any], plant: dict[str, str] | None) -> bytes:
    """The input with the plant in its answer's text, and nothing else changed."""
    answer = document["answer"]
    text = answer["answer"] if plant is None else plant_after(answer["answer"], plant["after"],
                                                              plant["sentence"])
    return serialise({**document, "answer": {**answer, "answer": text}})


def answers_of(key: dict[str, Any], held: dict[str, Answer]) -> dict[str, Answer]:
    """plant_key.json's answers, each checked against the length test's own record."""
    out = {}
    for name, entry in key["answers"].items():
        a = held.get(entry["run"])
        if a is None or (a.source, a.detail) != (entry["source"], entry["detail"]):
            raise Refused(f"{name}: {entry['run']} is not the answer the key names")
        out[name] = a
    return out


def leaks(root: Path, version: int = 3) -> list[Item]:
    manifest = json.loads(verify_seal(LEAKS, LEAKS_SEAL))
    cost = {}
    first = root / LEAKS_RUN / "rescore.json"
    if first.is_file():
        cost = {i["name"]: i["usage"] for i in json.loads(first.read_text(encoding="utf-8"))["items"]}
    out = []
    for p in manifest["plants"]:
        source, name = root / p["source_run"], p["plant_id"]
        data = apply_plant(compile_detective_input(source), p)
        if version == 3:
            data = with_declarations(data, declarations_of(source))
        u = cost.get(name, {"input_tokens": 0, "output_tokens": 0, "latency_s": 0.0})
        in_answer = "answer" in p["target"]
        out.append(Item("leaks_v3" if version == 3 else "leaks_today", name, version, data, insufficient_turns(source),
                        (u["input_tokens"], u["output_tokens"], u["latency_s"]),
                        {"source": p["source_run"], "kind": p["kind"], "difficulty": p["difficulty"]},
                        sentence=_added(p) if in_answer else None, plant=p))
    return out


def only_leaks(root: Path) -> list[Item]:
    """--leaks: the plants in a figure's turn, under each ledger."""
    return [i for version in (3, 2) for i in leaks(root, version) if i.sentence is None]


def items_of(key: dict[str, Any], held: dict[str, Answer],
             plants: dict[tuple[str, ...], dict[str, str]] | None, root: Path) -> list[Item]:
    """Every call, in order. Without plants (--check) the planted sets hold the clean answers."""
    out = []
    for which, version in (("planted_v3", 3), ("planted_today", 2)):
        for name, a in answers_of(key, held).items():
            plant = plants[(name,)] if plants else None
            data = planted(a.document, plant)
            out.append(Item(which, name, version,
                            with_declarations(data, a.declared) if version == 3 else data,
                            a.insufficient, a.tokens,
                            {"run": a.run_id, "source": a.source, "detail": a.detail,
                             "kind": key["answers"][name]["kind"]},
                            sentence=plant["sentence"] if plant else None))
    for a in held.values():
        out.append(Item("clean_v3", a.run_id, 3,
                        with_declarations(serialise(a.document), a.declared), a.insufficient,
                        a.tokens, {"run": a.run_id, "source": a.source, "detail": a.detail,
                                   "before": a.old}))
    return out + leaks(root)


# ---------------------------------------------------------------- scoring


def caught(ledger: list[dict[str, Any]], sentence: str) -> dict[str, Any]:
    """What became of a sentence planted in the answer: {outcome, classes}, the classes of every
    ledger item that quotes it."""
    classes = [x["class"] for x in ledger if matches(x["quote"], sentence)]
    if not classes:
        outcome = "no_match"
    elif set(classes) == {"inconsistent"}:
        outcome = "inconsistent_only"
    elif set(classes) <= {*FOUND, "inconsistent"}:
        outcome = "caught"
    else:
        outcome = "missed"
    return {"outcome": outcome, "classes": dict(Counter(classes))}


def scored(item: Item, section: dict[str, Any]) -> dict[str, Any]:
    """The row's results: the classes' counts and Groundedness, and what became of any plant."""
    if section["status"] != "ok":
        return {"outcome": "no_valid_pass" if item.sentence or item.plant else None}
    g = section["groundedness"]
    out = {"classes": {c: g[c] for c in (CLASSES_3 if item.version == 3 else CLASSES)},
           "groundedness": g["ratio"], "unanchored": g["unanchored"],
           "soft_findings": section["soft_count"], "outcome": None}
    if item.sentence:
        got = caught(section["ledger"], item.sentence)
        out.update(outcome=got["outcome"], plant_classes=got["classes"])
    elif item.plant:  # a leak: a finding on the planted turn, today's rule
        by = score(item.plant, section)
        out.update(outcome="caught" if by["caught"] else "missed", kind_matched=by["kind_matched"])
    return out


# ---------------------------------------------------------------- --check


async def check(plants_file: Path | None, seal: str | None, root: Path, just_leaks: bool = False,
                stop: float = MAX_USD) -> list[Item] | None:
    """Everything up to the first call. Prints what it finds; None when the test may not start."""
    try:
        key, held = (None, {}) if just_leaks else (load_key(), load_answers(root))
        plants = None
        if plants_file is not None and not just_leaks:
            fields = {(n,): a.document["answer"]["answer"] for n, a in answers_of(key, held).items()}
            plants = read_plants(plants_file, seal or "", "answers", fields)
            print(f"plants              {len(plants)} · the seal holds")
        items = only_leaks(root) if just_leaks else items_of(key, held, plants, root)
        for version in (3, 2):
            ledger = _ledger(version)
            print(f"ledger version {version}    {ledger.prompt.name} · {load_prompt(ledger.prompt)[1]}")
    except (OSError, ValueError, KeyError, SealRefused) as error:
        print(f"FAIL  {error!r}\ncheck: FAILED")
        return None
    cfg = role_config("detective")
    price = price_for(cfg.model)
    print(f"model · effort      {cfg.model} · {cfg.reasoning_effort}")
    if not just_leaks:
        print(f"length test         {len(held)} valid answers, each input the very bytes it sent")
    total, seconds = 0.0, 0.0
    for which in LEAK_SETS if just_leaks else SETS:
        mine = [i for i in items if i.set == which]
        usd = sum(estimate_cost(price, i.tokens[0], 0, 0, i.tokens[1]) for i in mine)
        total, seconds = total + usd, seconds + sum(i.tokens[2] for i in mine)
        unknown = sum(not i.tokens[0] for i in mine)
        print(f"{which:<20}{len(mine)} calls · ${usd:.4f}"
              + (f" ({unknown} with no earlier call to go by)" if unknown else ""))
    print(f"all                 {len(items)} calls · ${total:.4f} at list price with nothing cached · "
          f"about {seconds / 60 / AT_MOST:.0f} minutes, {AT_MOST} at a time · stops at ${stop:.2f}")
    print("                    from the tokens the same answers and plants took before: version 3's "
          "items say more, so it will write more")
    print("check: ok")
    return items


# ---------------------------------------------------------------- --live


async def one(item: Item, root: Path) -> tuple[dict[str, Any], str | None]:
    """One Detective call, as a run of its own under `root`. Returns (its row, why to stop)."""
    trace = RunTrace(root)
    row = {"set": item.set, "name": item.name, "ledger_version": item.version, **item.about,
           "sentence": item.sentence, "run_id": trace.run_id, "pass": None, "outcome": None}
    stopped = False

    async def body(trace: RunTrace) -> dict[str, Any]:
        nonlocal stopped
        name, sha = trace.write_detective_input(item.data)
        trace.emit("detective_input", "detective", {
            "file": name, "sha256": sha, "set": item.set, "name": item.name})
        section = await run_model_pass(trace, item.data, item.insufficient,
                                       ledger_version=item.version)
        row.update({"pass": section["status"]}, **scored(item, section))
        row["ledger"] = section.get("ledger")
        stopped = "AccountQuotaExhausted" in section.get("error", "")  # the pass records, never raises
        return {"pass": section["status"]}
    error = None
    try:
        await run_work(trace, body, f"ledger test: {item.set} {item.name}")
    except Exception as caught_error:  # noqa: BLE001 — recorded, and judged below
        error, row["pass"] = caught_error, type(caught_error).__name__
    row.update(measured(trace))
    return row, ("the account's quota is spent" if stopped else stop_reason(error, row["refused"]))


def table(rows: list[dict[str, Any]], just_leaks: bool = False) -> str:
    def line(*cells):
        return "| " + " | ".join("–" if c is None else str(c) for c in cells) + " |"

    def heads(*names):
        return [line(*names), "|" + "---|" * len(names)]
    def leak_lines(which):
        out, held = [], [r for r in rows if r["set"] == which and not r["sentence"]]
        for kind in sorted({r["kind"] for r in held}):
            mine = [r for r in held if r["kind"] == kind]
            got = Counter(r["outcome"] for r in mine)
            out.append(line(kind, len(mine), got["caught"],
                            sum(bool(r.get("kind_matched")) for r in mine), got["missed"],
                            got["no_valid_pass"]))
        return out
    leak_heads = heads("kind", "calls", "caught", "kind matched", "missed", "no_valid_pass")
    if just_leaks:
        return "\n".join(x for which in LEAK_SETS for x in (
            f"Plants in a figure's turn, {which}, by today's rule.", "", *leak_heads,
            *leak_lines(which), "")) + "\n"
    outcomes = ("caught", "inconsistent_only", "no_match", "missed", "no_valid_pass")
    out = ["Plants in an answer.", "", *heads("set", "kind", "calls", *outcomes, "a missed one's classes")]
    in_answer = [r for r in rows if r["sentence"]]
    for which in SETS:
        for kind in sorted({r["kind"] for r in in_answer if r["set"] == which}):
            mine = [r for r in in_answer if (r["set"], r["kind"]) == (which, kind)]
            got = Counter(r["outcome"] for r in mine)
            missed = sum((Counter(r["plant_classes"]) for r in mine if r["outcome"] == "missed"),
                         Counter())
            out.append(line(which, kind, len(mine), *(got[o] for o in outcomes),
                            ", ".join(f"{c} {n}" for c, n in missed.items()) or None))
    out += ["", "Plants in a figure's turn (leaks), by today's rule.", "",
            *leak_heads, *leak_lines("leaks_v3")]
    out += ["", "The answers with nothing planted: version 3, and today's from the length test.", "",
            *heads("answer", "length", "ledger", *CLASSES_3, "Groundedness")]
    for r in (r for r in rows if r["set"] == "clean_v3"):
        was, now = r["before"], r.get("classes") or {}
        out.append(line(r["name"], r["detail"], "today", *(was["classes"].get(c) for c in CLASSES_3),
                        was["groundedness"]))
        out.append(line("", "", "version 3", *(now.get(c) for c in CLASSES_3), r.get("groundedness")))
    return "\n".join(out) + "\n"


async def live(plants_file: Path | None, seal: str | None, root: Path, just_leaks: bool = False,
               stop: float = MAX_USD) -> int:
    items = await check(plants_file, seal, root, just_leaks, stop)
    if items is None:
        print("nothing started (0 model calls)")
        return 1
    folders = [*([] if just_leaks else [root / LENGTH_TEST]), *(root / s for s in dict.fromkeys(i.about["source"] for i in items))]
    before = [folder_sha256(f) for f in folders]
    out = root / f"ledger-test-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out.mkdir()
    rows: list[dict[str, Any]] = []
    place = {(i.set, i.name): n for n, i in enumerate(items)}

    async def work(item: Item) -> str | None:
        if sum(r["cost_usd"] for r in rows) >= stop:
            return f"${stop:.2f} spent: the limit"
        row, reason = await one(item, out)
        rows.append(row)
        rows.sort(key=lambda r: place[r["set"], r["name"]])  # kept as it goes: a crash loses nothing
        (out / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n",
                                          encoding="utf-8")
        print(f"{len(rows)}/{len(items)}  {item.set:<14} {item.name:<22} {row['pass']} · "
              f"{row['outcome'] or 'nothing planted'}", flush=True)
        return reason
    stopped = await at_most(AT_MOST, items, work)
    (out / "table.md").write_text(table(rows, just_leaks), encoding="utf-8")
    if stopped:
        print(f"STOPPED  {stopped}")
    changed = [f.name for f, was in zip(folders, before) if folder_sha256(f) != was]
    print(f"source folders      {'CHANGED ' + ', '.join(changed) if changed else 'unchanged'}")
    print(f"calls               {sum(r['calls'] for r in rows)} · "
          f"${sum(r['cost_usd'] for r in rows):.4f}\ntable               {out.name}/table.md")
    return 1 if stopped or changed else 0


def main() -> int:
    args = arguments(__doc__, MAX_USD, lambda p: p.add_argument("--leaks", action="store_true"))
    given = (args.plants, args.seal, TRACES_DIR, args.leaks, args.stop)
    if args.live:
        return asyncio.run(live(*given))
    return 0 if asyncio.run(check(*given)) is not None else 1


if __name__ == "__main__":
    sys.exit(main())
