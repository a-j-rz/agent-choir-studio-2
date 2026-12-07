"""Concept normalisation probe: the held-out pool, its sample, shortlists, the key packet, the run
and the score.

    python -m scripts.normalise_probe --collect      # no calls: traces/normalise/pool.json
    python -m scripts.normalise_probe --sample       # no calls: traces/normalise/sample.json
    python -m scripts.normalise_probe --shortlists   # no calls, the local embedding model
    python -m scripts.normalise_probe --packet       # no calls: traces/normalise/key_packet.md
    python -m scripts.normalise_probe --run --sample-sha S --shortlists-sha T   # stage 2 only
    python -m scripts.normalise_probe --score KEY CHOICES                       # no calls
    python -m scripts.normalise_probe --collect --bank   # stage 3: the round 2 bank only
    python -m scripts.normalise_probe --sample --bank    # (also --shortlists, --packet, --score)
    python -m scripts.normalise_probe --run --bank --sample-sha S --shortlists-sha T   # stage 3
    python -m scripts.normalise_probe --selftest     # offline: toy tree, fake embedder

Offline tooling beside the stem matcher, never inside a run. Every mode but --run makes no model
call. Nothing here prints a term, a concept or packet content: counts and hashes only. Every
file it writes is under the gitignored traces/normalise/.

The pool is held out: it takes only the allowlisted coverage runs below and the Oracle's recorded
unmapped lookups in live runs (oracle_replay's selection). Every run the tree was grown from is
refused, with the reason printed.
"""

import argparse
import asyncio
from functools import partial
import hashlib
import json
from pathlib import Path
import random
import re
import sys
import tempfile

from core.config import EMBEDDING, NORMALISE
from core.llm import call_model
from core.runner import relay
from core.trace import TRACES_DIR
from epistemic import horizon
from epistemic import normalise as nz
from scripts import horizon_coverage_probe as hcp
from scripts.oracle_replay import classify_run, events_of, horizon_context

OUT_DIR = TRACES_DIR / "normalise"
BANK_DIR = OUT_DIR / "bank"  # stage 3: the bank's pool, sample, shortlists, packet and run
ROUND2_RESULTS = hcp.QUESTIONS_DIR / "registers" / "round2_results.json"
BANK_MAX_CALLS = 240  # stage 3: a chooser call per item, and a confirmer call per pick
# The held-out coverage runs, an allowlist: nothing else is read as a coverage source.
COVERAGE_RUNS = {
    "20261205T163025Z-58c5": "sun_tzu",
    "20261205T193441Z-9745": "william_shakespeare",
    "20261206T201207Z-40bc": "carl_jung",
    "20261207T144401Z-3fb0": "aristotle",
}
REFUSED_CLASS = "class round: the tree was grown from it"
REFUSED_PROBE = "earlier figure probe (Marcus, Darwin, Plato, Douglass): the tree was grown from it"
STRATA = ("mapped", "near", "unmapped")
RUN_CAP_USD = 0.10
DIRECTION = ("For each item, choose the one sense in the full list below whose concept the item "
             "names, or none")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def write(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha256_bytes(data)


# ---- the pool ----------------------------------------------------------------------------------

def _raw_kinds(run_dir: Path):
    raw = run_dir / "raw"
    if not raw.is_dir():
        return False, False
    return (any(raw.glob("*-class-coverage-*.json")),
            any(p for p in raw.glob("*-coverage-q*.json") if "class-coverage" not in p.name))


def _stem(text, index):
    got = hcp.classify_tree(text, index)
    hits = got.get("matched", []) or got.get("candidates", [])
    return got["status"], sorted({h["sense_id"] for h in hits})


def collect(traces_root: Path, horizons_root: Path, allowlist=COVERAGE_RUNS):
    """(items, refused). Items from the allowlisted coverage runs, then the live Oracle requests
    recorded unmapped; duplicates within a figure (horizon.norm_term) kept once."""
    traces_root = Path(traces_root)
    _, lineages, _ = horizon.load_tree(horizons_root)
    index = hcp.tree_index(lineages)
    refused = []
    for run_dir in sorted(p for p in traces_root.iterdir() if p.is_dir()):
        if run_dir.name in allowlist:
            continue
        has_class, has_probe = _raw_kinds(run_dir)
        if has_class:
            refused.append({"run_id": run_dir.name, "reason": REFUSED_CLASS})
        elif has_probe:
            refused.append({"run_id": run_dir.name, "reason": REFUSED_PROBE})

    items, seen, counters = [], set(), {}

    def add(source, owner, figure, text, gloss):
        key = (figure, horizon.norm_term(text))
        if not key[1] or key in seen:
            return
        seen.add(key)
        counters[(source, owner)] = counters.get((source, owner), 0) + 1
        status, senses = _stem(text, index)
        items.append({"item_id": f"{source}:{owner}:{counters[(source, owner)]:03d}",
                      "source": source, "figure": figure, "text": text, "gloss": gloss,
                      "stem_status": status, "stem_senses": senses})

    for run_id, figure in allowlist.items():
        run_dir = traces_root / run_id
        if not (run_dir / "raw").is_dir():
            raise nz.NormaliseError(f"allowlisted run {run_id} is not in {traces_root.name}/")
        for path in sorted((run_dir / "raw").glob("*coverage-*.json")):
            for row in json.loads(path.read_text(encoding="utf-8"))["items"]:
                add("coverage", run_id, figure, row["term"], row["concept"])

    contexts = {}
    for run_dir in sorted(p for p in traces_root.iterdir() if p.is_dir()):
        if classify_run(run_dir)[0] != "live":
            continue
        for event in events_of(run_dir, ("oracle_request",)):
            figure = event.get("figure")
            if event["payload"]["lookup"]["kind"] != "unmapped" or not figure:
                continue
            if figure not in contexts:
                contexts[figure] = horizon_context(horizons_root, figure)
            if contexts[figure] is None:  # oracle_replay replays only a current Horizon
                continue
            add("oracle", figure, figure, event["payload"]["concept"], None)
    return items, refused


def collect_bank(results_path: Path, horizons_root: Path):
    """Stage 3's pool: every term extracted from the bank questions' answers in class round 2
    (registers/round2_results.json, its bank set only). The grow set, round 1, the earlier probes
    and the Oracle lookups are never read. Duplicates (horizon.norm_term) kept once. Refuses if the
    file or its bank section is missing."""
    path = Path(results_path)
    if not path.is_file():
        raise nz.NormaliseError(f"{path.name} does not exist: class round 2 has not run")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("bank"), dict) or "by_stratum" not in data["bank"]:
        raise nz.NormaliseError(f"{path.name} has no bank section")
    _, lineages, _ = horizon.load_tree(horizons_root)
    index = hcp.tree_index(lineages)
    items, seen, counters = [], set(), {}
    for stratum, questions in data["bank"]["by_stratum"].items():
        for question in questions:
            for row in question["items"]:
                key = horizon.norm_term(row["term"])
                if not key or key in seen:
                    continue
                seen.add(key)
                counters[stratum] = counters.get(stratum, 0) + 1
                status, senses = _stem(row["term"], index)
                items.append({"item_id": f"bank:{stratum}:{counters[stratum]:03d}",
                              "source": "bank", "figure": None, "text": row["term"],
                              "gloss": row["concept"], "stem_status": status,
                              "stem_senses": senses})
    return items


def tally(items, key):
    out = {}
    for item in items:
        out[item[key]] = out.get(item[key], 0) + 1
    return dict(sorted(out.items()))


# ---- the sample --------------------------------------------------------------------------------

def seed_for(prompt_sha256: str) -> int:
    """From the frozen prompt's hash, so the seed cannot be chosen after seeing the pool."""
    return int(prompt_sha256[:8], 16)


def bank_seed_sha(chooser_prompt: bytes, confirm_prompt: bytes) -> str:
    """Stage 3's seed hash: SHA-256 of the chooser prompt's bytes, then the confirmer's. Fixed by
    the frozen design before the bank exists; draw() takes it as its prompt hash."""
    return sha256_bytes(chooser_prompt + confirm_prompt)


def draw(items, prompt_sha256, size=NORMALISE.sample_size, cap=NORMALISE.stratum_cap):
    """Seeded order over the pool (by item_id, then shuffled); up to `cap` from each stem-status
    stratum; filled to `size` from the remainder in seeded order, whatever its stratum."""
    order = sorted(items, key=lambda i: i["item_id"])
    random.Random(seed_for(prompt_sha256)).shuffle(order)
    chosen = set()
    for stratum in STRATA:
        chosen |= set([i["item_id"] for i in order if i["stem_status"] == stratum][:cap])
    for item in order:
        if len(chosen) >= size:
            break
        chosen.add(item["item_id"])
    return [i for i in order if i["item_id"] in chosen]


# ---- the key packet ----------------------------------------------------------------------------

def matching_rule(prompt: str) -> str:
    """The prompt's matching rule, verbatim: from "Choose the candidate" up to the output line."""
    start = prompt.index("Choose the candidate")
    end = prompt.index("Write your reason first")
    return prompt[start:end].rstrip("\n")


def build_packet(sample_doc, shortlists_doc, records, prompt) -> str:
    """The labelling packet: the comparison and its direction, the matching rule, the items (by
    number, text, gloss), then every sense. No shortlist, stem status, figure, source or date.
    The shortlists must be for this very sample, so the key and the run line up."""
    if shortlists_doc["sample_sha256"] != sample_doc["sha256"]:
        raise nz.NormaliseError("shortlists.json was built for a different sample")
    out = ["# Concept normalisation: answer key packet", "",
           "What is compared: each item below (a phrase someone used, with a gloss naming the "
           "concept they meant when there is one) against every sense in the full list at the "
           "end. A sense is one understanding of a concept at one point in its history.", "",
           f"Direction: {DIRECTION}.", "",
           "Answer as a JSON object from item number to a sense id, or \"none\".", "",
           "The matching rule, verbatim:", ""]
    out += [f"> {line}" if line else ">" for line in matching_rule(prompt).split("\n")]
    out += ["", "## Items", ""]
    for number, item in enumerate(sample_doc["items"], 1):
        out += [f"### Item {number}", f"text: {item['text']}",
                f"gloss: {item['gloss'] if item['gloss'] else '(none)'}", ""]
    out += ["## Senses", ""]
    for r in records:
        out += [f"- {r['sense_id']}: {r['label']}. {r['summary']}"]
    return "\n".join(out) + "\n"


# ---- the run (stage 2) -------------------------------------------------------------------------

def check_run_inputs(sample_path: Path, shortlists_path: Path, sample_sha, shortlists_sha):
    """Refuses unless both files exist and match the hashes given. Before any call."""
    for path, want in ((sample_path, sample_sha), (shortlists_path, shortlists_sha)):
        if not Path(path).is_file():
            raise nz.NormaliseError(f"{Path(path).name} does not exist")
        got = sha256_bytes(Path(path).read_bytes())
        if got != want:
            raise nz.NormaliseError(f"{Path(path).name}: sha256 {got} is not the {want} given")


async def run_body(trace, sample_doc, shortlists_doc, shortlists_sha, records, prompt, out_path,
                   call=call_model):
    trace.set_run_cap(RUN_CAP_USD, "cli")
    choices, calls = {}, 0
    for number, item in enumerate(sample_doc["items"], 1):
        if calls >= NORMALISE.sample_size:
            raise nz.NormaliseError(f"{calls} calls reached the cap of {NORMALISE.sample_size}")
        short = shortlists_doc["shortlists"][item["item_id"]]
        sent = nz.chooser_input(item, short, records)
        result = await call(role="normaliser", instructions=prompt, input_items=[sent],
                            tools=[], handlers={}, trace=trace, max_round_trips=1,
                            text_format=nz.text_format(short))
        calls += result.round_trips
        checked = nz.check_choice(result.message_texts, short)
        raw_file = trace.write_raw(f"normalise-{number:03d}", {
            "item_id": item["item_id"], "input_item": sent, "shortlist": short,
            "message_texts": result.message_texts, "check": checked})
        trace.emit("normalise_choice", "normaliser", {
            "item_id": item["item_id"], "status": checked["status"],
            "sense_id": checked["sense_id"], "raw_file": raw_file})
        choices[item["item_id"]] = checked
    doc = {"run_id": trace.run_id, "sample_sha256": sample_doc["sha256"],
           "shortlists_sha256": shortlists_sha,
           "prompt_sha256": nz.PROMPT_SHA256, "calls": calls, "choices": choices}
    file_sha = write(out_path, dump(doc))
    return {"calls": calls, "choices_sha256": file_sha,
            "statuses": tally(list(choices.values()), "status")}


async def run(sample_sha, shortlists_sha, out_dir=OUT_DIR, call=call_model):
    sample_path, shortlists_path = out_dir / "sample.json", out_dir / "shortlists.json"
    check_run_inputs(sample_path, shortlists_path, sample_sha, shortlists_sha)
    prompt = nz.load_prompt()
    sample_doc = {**json.loads(sample_path.read_text(encoding="utf-8")), "sha256": sample_sha}
    shortlists_doc = json.loads(shortlists_path.read_text(encoding="utf-8"))
    records = nz.sense_records(horizon.load_tree(horizon.HORIZONS_DIR)[1])
    last = None
    async for event in relay(partial(run_body, sample_doc=sample_doc,
                                     shortlists_doc=shortlists_doc,
                                     shortlists_sha=shortlists_sha, records=records,
                                     prompt=prompt, out_path=out_dir / "choices.json", call=call),
                             "normalise probe: run", render=lambda e: e):
        last = event
        print(f"#{event.seq:<4} {event.type:<20} "
              f"{event.payload.get('status', '') if event.type == 'normalise_choice' else ''}")
    return last


async def run_bank_body(trace, sample_doc, shortlists_doc, shortlists_sha, records, prompt,
                        confirm_prompt, out_path, call=call_model):
    """Stage 3: per item, the chooser; on a pick, the confirmer with that one sense alone. Each
    call traced; at most BANK_MAX_CALLS calls; the run's cap RUN_CAP_USD."""
    trace.set_run_cap(RUN_CAP_USD, "cli")
    by_id = {r["sense_id"]: r for r in records}
    choices, calls = {}, 0

    def room():
        if calls >= BANK_MAX_CALLS:
            raise nz.NormaliseError(f"{calls} calls reached the cap of {BANK_MAX_CALLS}")

    for number, item in enumerate(sample_doc["items"], 1):
        short = shortlists_doc["shortlists"][item["item_id"]]
        room()
        sent = nz.chooser_input(item, short, records)
        result = await call(role="normaliser", instructions=prompt, input_items=[sent],
                            tools=[], handlers={}, trace=trace, max_round_trips=1,
                            text_format=nz.text_format(short))
        calls += result.round_trips
        chooser = nz.check_choice(result.message_texts, short)
        confirm, confirm_sent, confirm_texts = None, None, None
        if chooser["status"] == "chose":  # the confirmer is called on a pick, and only then
            room()
            confirm_sent = nz.confirm_input(item, by_id[chooser["sense_id"]])
            answer = await call(role="normaliser_confirm", instructions=confirm_prompt,
                                input_items=[confirm_sent], tools=[], handlers={}, trace=trace,
                                max_round_trips=1, text_format=nz.confirm_format())
            calls += answer.round_trips
            confirm_texts = answer.message_texts
            confirm = nz.check_confirm(confirm_texts)
        final = nz.decide(chooser, confirm)
        raw_file = trace.write_raw(f"normalise-bank-{number:03d}", {
            "item_id": item["item_id"], "input_item": sent, "shortlist": short,
            "message_texts": result.message_texts, "chooser": chooser,
            "confirm_input_item": confirm_sent, "confirm_message_texts": confirm_texts,
            "confirm": confirm, "final": final})
        trace.emit("normalise_choice", "normaliser", {
            "item_id": item["item_id"], "chooser": chooser["status"],
            "confirm": None if confirm is None else confirm["status"],
            "status": final["status"], "raw_file": raw_file})
        choices[item["item_id"]] = {**final, "chooser": chooser, "confirm": confirm}
    doc = {"run_id": trace.run_id, "sample_sha256": sample_doc["sha256"],
           "shortlists_sha256": shortlists_sha, "prompt_sha256": nz.PROMPT_SHA256,
           "confirm_prompt_sha256": nz.CONFIRM_PROMPT_SHA256, "calls": calls,
           "choices": choices}
    file_sha = write(out_path, dump(doc))
    return {"calls": calls, "choices_sha256": file_sha,
            "statuses": tally(list(choices.values()), "status")}


async def run_bank(sample_sha, shortlists_sha, out_dir=BANK_DIR, call=call_model):
    sample_path, shortlists_path = out_dir / "sample.json", out_dir / "shortlists.json"
    check_run_inputs(sample_path, shortlists_path, sample_sha, shortlists_sha)
    prompt, confirm_prompt = nz.load_prompt(), nz.load_confirm_prompt()
    sample_doc = {**json.loads(sample_path.read_text(encoding="utf-8")), "sha256": sample_sha}
    shortlists_doc = json.loads(shortlists_path.read_text(encoding="utf-8"))
    records = nz.sense_records(horizon.load_tree(horizon.HORIZONS_DIR)[1])
    last = None
    async for event in relay(partial(run_bank_body, sample_doc=sample_doc,
                                     shortlists_doc=shortlists_doc,
                                     shortlists_sha=shortlists_sha, records=records,
                                     prompt=prompt, confirm_prompt=confirm_prompt,
                                     out_path=out_dir / "choices.json", call=call),
                             "normalise probe: bank run", render=lambda e: e):
        last = event
        print(f"#{event.seq:<4} {event.type:<20} "
              f"{event.payload.get('status', '') if event.type == 'normalise_choice' else ''}")
    return last


# ---- the score ---------------------------------------------------------------------------------

def placement_agreement(key, choices, sample_items, compiled_by_figure) -> dict:
    """Stage 3, beside the rule: over every (item, figure) pair where the key or the accepted
    choice names a sense, the share where place() gives the same answer for both. A none (or an
    invalid output) against a sense disagrees."""
    agree = pairs = 0
    for item in sample_items:
        want = key[item["item_id"]]
        want = None if want == nz.NONE else want
        got = choices.get(item["item_id"], {"status": "invalid", "sense_id": None})
        got = got["sense_id"] if got["status"] == "chose" else None
        if want is None and got is None:
            continue
        for compiled in compiled_by_figure.values():
            pairs += 1
            agree += nz.place(want, compiled) == nz.place(got, compiled)
    return {"placement_agreement": _share(agree, pairs), "placement_counts": [agree, pairs]}

def _share(hits, total):
    return None if total == 0 else hits / total


def pass_rule(precision, none_rate) -> bool:
    """Fixed now: both values at or above their minimums. A missing value fails."""
    return (precision is not None and none_rate is not None
            and precision >= NORMALISE.precision_min and none_rate >= NORMALISE.none_min)


def resolve_key(key, sample_items):
    """The key by item_id. The packet numbers items; a numbered key is translated here."""
    by_number = {str(n): i["item_id"] for n, i in enumerate(sample_items, 1)}
    out = {by_number.get(str(k), k): v for k, v in key.items()}
    missing = [i["item_id"] for i in sample_items if i["item_id"] not in out]
    if missing:
        raise nz.NormaliseError(f"the key has no answer for {len(missing)} sample item(s)")
    return out


def score(key, choices, sample_items, shortlists, compiled_by_figure) -> dict:
    """Each value separately, never summed. An invalid output is a wrong pick for precision and
    not a none for the none rate."""
    def lineage(sense_id):
        return None if sense_id in (None, nz.NONE) else sense_id.rsplit(".", 1)[0]

    rows = []
    for item in sample_items:
        got = choices.get(item["item_id"], {"status": "invalid", "sense_id": None})
        want = key[item["item_id"]]
        listed = [s["sense_id"] for s in shortlists[item["item_id"]]]
        rows.append((item, got["status"], got["sense_id"], want, listed))
    picks = [r for r in rows if r[1] in ("chose", "invalid")]
    right = [r for r in picks if r[1] == "chose" and r[2] == r[3]]
    key_none = [r for r in rows if r[3] == nz.NONE]
    key_sense = [r for r in rows if r[3] != nz.NONE]
    uncovered = [r for r in key_sense if r[0]["stem_status"] == "unmapped"]
    result = {
        "precision": _share(len(right), len(picks)),
        "precision_counts": [len(right), len(picks)],
        "none_rate": _share(sum(r[1] == "none" for r in key_none), len(key_none)),
        "none_counts": [sum(r[1] == "none" for r in key_none), len(key_none)],
        "coverage": _share(sum(r[1] == "chose" and r[2] == r[3] for r in uncovered),
                           len(uncovered)),
        "shortlist_recall": _share(sum(r[3] in r[4] for r in key_sense), len(key_sense)),
        "lineage_agreement": _share(sum(r[1] == "chose" and lineage(r[2]) == lineage(r[3])
                                        for r in picks), len(picks)),
        "stems_disagree": [f"{r[0]['item_id']}: chose {r[2]}, stems {r[0]['stem_senses']}"
                           for r in rows if r[0]["stem_status"] == "mapped" and r[1] == "chose"
                           and r[2] not in r[0]["stem_senses"]],
        "invalid": sum(r[1] == "invalid" for r in rows),
        "placements": [{"item_id": r[0]["item_id"], "figure": r[0]["figure"], "sense_id": r[2],
                        "place": nz.place(r[2], compiled_by_figure[r[0]["figure"]])}
                       for r in rows if r[1] == "chose" and r[0].get("figure")
                       and r[0]["figure"] in compiled_by_figure],
    }
    result["pass"] = pass_rule(result["precision"], result["none_rate"])
    return result


def render_score(s) -> str:
    def f(v):
        return "n/a" if v is None else f"{v:.3f}"
    out = [f"precision of picks   {f(s['precision'])}  ({s['precision_counts'][0]}/"
           f"{s['precision_counts'][1]})",
           f"none rate            {f(s['none_rate'])}  ({s['none_counts'][0]}/"
           f"{s['none_counts'][1]})",
           f"coverage             {f(s['coverage'])}",
           f"shortlist recall     {f(s['shortlist_recall'])}",
           f"lineage agreement    {f(s['lineage_agreement'])}  (beside the rule, not in it)",
           f"invalid              {s['invalid']}",
           "agreement with stems: mapped by stems, chooser picked elsewhere:"]
    out += [f"  {line}" for line in s["stems_disagree"]] or ["  none"]
    out += ["placements:"]
    out += [f"  {p['item_id']}  {p['figure']}  {p['sense_id']}  {p['place']}"
            for p in s["placements"]] or ["  none"]
    out.append(f"{'PASS' if s['pass'] else 'FAIL'}  precision {f(s['precision'])} and none rate "
               f"{f(s['none_rate'])}; rule: precision >= {NORMALISE.precision_min} and none rate "
               f">= {NORMALISE.none_min}")
    return "\n".join(out)


# ---- the modes ---------------------------------------------------------------------------------

def mode_collect(out_dir=OUT_DIR):
    items, refused = collect(TRACES_DIR, horizon.HORIZONS_DIR)
    sha = write(out_dir / "pool.json", dump({"items": items, "refused": refused}))
    print("refused, by design:")
    for reason in sorted({r["reason"] for r in refused}):
        runs = [r["run_id"] for r in refused if r["reason"] == reason]
        print(f"  {len(runs):>3} run(s)  {reason}: {', '.join(runs)}")
    print(f"pool: {len(items)} items · by source {tally(items, 'source')} · by stem status "
          f"{tally(items, 'stem_status')}")
    print(f"pool.json sha256 {sha}")
    return 0


def mode_collect_bank(out_dir=BANK_DIR, results_path=ROUND2_RESULTS):
    try:
        items = collect_bank(results_path, horizon.HORIZONS_DIR)
    except nz.NormaliseError as error:
        print(f"REFUSED: {error}")
        return 1
    sha = write(out_dir / "pool.json", dump({"items": items, "source": "round2_results.json, "
                                             "bank set only"}))
    print(f"bank pool: {len(items)} items · by stem status {tally(items, 'stem_status')}")
    print(f"bank/pool.json sha256 {sha}")
    return 0


def mode_sample(out_dir=OUT_DIR, bank=False):
    prompt = nz.load_prompt()
    pool = json.loads((out_dir / "pool.json").read_text(encoding="utf-8"))
    if bank:  # stage 3's seed: both frozen prompts, asserted at load
        seed_sha = bank_seed_sha(prompt.encode("utf-8"), nz.load_confirm_prompt().encode("utf-8"))
    else:
        seed_sha = sha256_bytes(prompt.encode("utf-8"))
    items = draw(pool["items"], seed_sha)
    doc = {"prompt_sha256": nz.PROMPT_SHA256, "seed": seed_for(seed_sha),
           "pool_sha256": sha256_bytes((out_dir / "pool.json").read_bytes()), "items": items}
    if bank:
        doc = {"confirm_prompt_sha256": nz.CONFIRM_PROMPT_SHA256, "seed_sha256": seed_sha, **doc}
    sha = write(out_dir / "sample.json", dump(doc))
    print(f"sample: {len(items)} items · by stem status {tally(items, 'stem_status')} · "
          f"by source {tally(items, 'source')}")
    print(f"sample.json sha256 {sha}")
    return 0


def mode_shortlists(out_dir=OUT_DIR):
    from retrieval.vectors import get_model
    sample_bytes = (out_dir / "sample.json").read_bytes()
    sample_doc = json.loads(sample_bytes)
    records = nz.sense_records(horizon.load_tree(horizon.HORIZONS_DIR)[1])
    model = get_model()
    index = nz.build_index(model, records)
    shortlists = {i["item_id"]: nz.shortlist(index, model, nz.query_text(i),
                                             NORMALISE.shortlist_k)
                  for i in sample_doc["items"]}
    write(out_dir / "shortlists.json", dump({
        "index_sha256": index["index_sha256"], "sample_sha256": sha256_bytes(sample_bytes),
        "k": NORMALISE.shortlist_k, "model_id": EMBEDDING.model_id,
        "revision": EMBEDDING.revision, "shortlists": shortlists}))
    print(f"senses indexed: {len(records)} · items shortlisted: {len(shortlists)} · "
          f"k {NORMALISE.shortlist_k}")
    print(f"index_sha256 {index['index_sha256']}")
    return 0


def mode_packet(out_dir=OUT_DIR):
    prompt = nz.load_prompt()
    sample_bytes = (out_dir / "sample.json").read_bytes()
    sample_doc = {**json.loads(sample_bytes), "sha256": sha256_bytes(sample_bytes)}
    shortlists_doc = json.loads((out_dir / "shortlists.json").read_text(encoding="utf-8"))
    records = nz.sense_records(horizon.load_tree(horizon.HORIZONS_DIR)[1])
    text = build_packet(sample_doc, shortlists_doc, records, prompt)
    sha = write(out_dir / "key_packet.md", text.encode("utf-8"))
    print(f"packet: {len(sample_doc['items'])} items · {len(records)} senses")
    print(f"key_packet.md sha256 {sha}")
    return 0


def mode_score(key_path, choices_path, out_dir=OUT_DIR, bank=False):
    sample_items = json.loads((out_dir / "sample.json").read_text(encoding="utf-8"))["items"]
    shortlists = json.loads((out_dir / "shortlists.json").read_text(encoding="utf-8"))
    choices = json.loads(Path(choices_path).read_text(encoding="utf-8"))["choices"]
    key = resolve_key(json.loads(Path(key_path).read_text(encoding="utf-8")), sample_items)
    if bank:  # stage 3: bank items carry no figure; placement is over every compiled figure
        figures = sorted(p.stem for p in (horizon.HORIZONS_DIR / "profiles").glob("*.json"))
    else:
        figures = sorted({i["figure"] for i in sample_items if i.get("figure")})
    compiled = {f: hcp.load_compiled(f) for f in figures}
    result = score(key, choices, sample_items, shortlists["shortlists"], compiled)
    print(render_score(result))
    if any("chooser" in c for c in choices.values()):  # stage 3: reported beside, never in the rule
        chooser = score(key, {k: c["chooser"] for k, c in choices.items()}, sample_items,
                        shortlists["shortlists"], {})

        def f(v):
            return "n/a" if v is None else f"{v:.3f}"
        print(f"beside the rule: chooser alone, before the confirmer: precision "
              f"{f(chooser['precision'])} ({chooser['precision_counts'][0]}/"
              f"{chooser['precision_counts'][1]}) · none rate {f(chooser['none_rate'])} "
              f"({chooser['none_counts'][0]}/{chooser['none_counts'][1]})")
        agreement = placement_agreement(key, choices, sample_items, compiled)
        print(f"beside the rule: placement agreement {f(agreement['placement_agreement'])} "
              f"({agreement['placement_counts'][0]}/{agreement['placement_counts'][1]} "
              f"item-figure pairs, {len(compiled)} figures)")
    return 0 if result["pass"] else 1


# ---- selftest ----------------------------------------------------------------------------------

class FakeModel:
    """Deterministic vectors: a text's own vector if given, else one from its hash. Each encode's
    prompt (the query instruction, or None for passages) is recorded."""

    def __init__(self, table=None, dims=8):
        self.table, self.dims, self.prompts = dict(table or {}), dims, []

    def tokenizer(self, texts, **_):
        return {"input_ids": [[0] * 4 for _ in texts]}

    def _vector(self, text):
        if text in self.table:
            v = self.table[text]
        else:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            v = [b - 127.5 for b in digest[:self.dims]]
        v = [float(x) for x in v]
        norm = sum(x * x for x in v) ** 0.5
        return [x / norm for x in v]

    def encode(self, texts, prompt=None, **_):
        import numpy as np
        self.prompts.append(prompt)  # like sentence-transformers, the prompt is prefixed here
        return np.array([self._vector((prompt or "") + t) for t in texts], dtype=np.float32)


def _case(label, ok, detail=""):
    print(f"  {label:<70} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def _toy_tree(root: Path):
    from scripts.compile_horizon import toy_files, write_tree
    write_tree(root, toy_files())
    horizon.compiled_path(root, "toy").parent.mkdir(parents=True, exist_ok=True)
    horizon.compiled_path(root, "toy").write_text(horizon.build(root, "toy"), encoding="utf-8")
    return json.loads(horizon.compiled_path(root, "toy").read_text(encoding="utf-8"))


# The brief's four held-out runs, written out here rather than read from COVERAGE_RUNS, so the
# selftest checks the allowlist instead of trusting it.
HELD_OUT = ("20261205T163025Z-58c5", "20261205T193441Z-9745", "20261206T201207Z-40bc",
            "20261207T144401Z-3fb0")


def _toy_traces(root: Path):
    """Each allowlisted run (one coverage record each), a toy class round 1, a toy earlier probe,
    and one live run with Oracle requests."""
    def run(name, raws, events=(), live=False):
        d = root / name
        (d / "raw").mkdir(parents=True)
        for file, body in raws.items():
            (d / "raw" / file).write_text(json.dumps(body), encoding="utf-8")
        lines = [json.dumps({"type": t, "figure": f, "payload": p}) for t, f, p in events]
        if live:
            (d / "raw" / "rt1.json").write_text(json.dumps(
                {"response": {"object": "response", "id": "resp_toy"}}), encoding="utf-8")
            lines.insert(0, json.dumps({"type": "round_trip", "figure": None,
                                        "payload": {"raw_file": "rt1.json"}}))
        (d / "events.jsonl").write_text("".join(x + "\n" for x in lines), encoding="utf-8")
        (d / "summary.json").write_text(json.dumps({"started_at": "2026-01-01T00:00:00.000Z"}),
                                        encoding="utf-8")

    def record(*terms):
        return {"items": [{"term": t, "concept": f"{t} concept"} for t in terms]}

    for n, run_id in enumerate(HELD_OUT, 1):
        run(run_id, {"0004-coverage-q1s1.json": record(f"allowedterm{n}", "alpha")})
    run("20261205T090919Z-0127", {"0004-class-coverage-B-q1.json": record("roundoneterm")})
    run("20261125T155425Z-fb40", {"0004-coverage-q1s1.json": record("earlyprobeterm")})

    def ask(concept, kind, figure="toy"):
        return ("oracle_request", figure, {"concept": concept, "lookup": {"kind": kind}})
    run("20261201T000000Z-live", {}, [ask("oracleterm", "unmapped"), ask("Oracleterm ", "unmapped"),
                                      ask("beyondterm", "beyond"), ask("nofigure", "unmapped", None)],
        live=True)
    run("20261201T000001Z-offl", {}, [ask("offlineterm", "unmapped")])


def selftest():
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        compiled = _toy_tree(tmp / "horizons")
        _toy_traces(tmp / "traces")
        _, lineages, _ = horizon.load_tree(tmp / "horizons")
        records = nz.sense_records(lineages)

        # 1. the pool
        items, refused = collect(tmp / "traces", tmp / "horizons")
        texts = sorted(i["text"] for i in items)
        reasons = {r["run_id"]: r["reason"] for r in refused}
        # "alpha" is in every allowlisted run, each a different figure: kept once per figure.
        want = sorted([f"allowedterm{n}" for n in range(1, 5)] + ["alpha"] * 4 + ["oracleterm"])
        ok = (texts == want and tuple(COVERAGE_RUNS) == HELD_OUT
              and reasons.get("20261205T090919Z-0127") == REFUSED_CLASS
              and reasons.get("20261125T155425Z-fb40") == REFUSED_PROBE)
        failures += _case("1 pool: allowlisted runs and live unmapped lookups; round 1 and an "
                          "earlier probe refused", ok, f"{len(items)} items, refused {reasons}")
        for r in refused:
            print(f"      refused {r['run_id']}: {r['reason']}")

        # 2 and 3. the sample
        pool = [{"item_id": f"t:{s}:{n:03d}", "stem_status": s, "source": "t", "figure": "toy",
                 "text": f"{s}{n}", "gloss": None, "stem_senses": []}
                for s, count in (("mapped", 100), ("near", 10), ("unmapped", 60))
                for n in range(count)]
        a, b = sha256_bytes(b"prompt one"), sha256_bytes(b"prompt two")
        one, again, other = draw(pool, a), draw(pool, a), draw(pool, b)
        failures += _case("2 sample identical across two draws; changes with the prompt",
                          one == again and [i["item_id"] for i in one]
                          != [i["item_id"] for i in other])
        counts = tally(one, "stem_status")
        ok = (len(one) == 120 and counts.get("near") == 10 and counts.get("mapped", 0) >= 40
              and counts.get("unmapped", 0) >= 40
              and all(len([i for i in draw(pool, a, size=0, cap=40)
                           if i["stem_status"] == s]) <= 40 for s in STRATA))
        failures += _case("3 strata capped at 40, then filled to 120 from the remainder", ok,
                          str(counts))

        # 4. the shortlist
        e = [1.0, 0, 0, 0]
        table = {records[0]["text"]: [0, 1, 0, 0], records[1]["text"]: [1, 1, 0, 0],
                 records[2]["text"]: [1, 0.2, 0, 0], records[3]["text"]: [1, 1, 0, 0],
                 records[4]["text"]: [0, 0, 1, 0]}
        table.update({r["text"]: [0, 0, 0, 1] for r in records[5:]})
        table[EMBEDDING.query_instruction + "query"] = e
        model = FakeModel(table, dims=4)
        index = nz.build_index(model, records)
        short = nz.shortlist(index, model, "query", 3)
        ids = [s["sense_id"] for s in short]
        want = [records[2]["sense_id"], records[1]["sense_id"], records[3]["sense_id"]]
        failures += _case("4 shortlist: top k by cosine, ties by record order",
                          ids == want and [s["rank"] for s in short] == [1, 2, 3]
                          and model.prompts == [None, EMBEDDING.query_instruction], str(ids))

        # 5 and 6. the chooser input and the schema
        item = {"text": "query", "gloss": None}
        sent = nz.chooser_input(item, short, records)["content"]
        cands = [c["sense_id"] for c in json.loads(sent)["candidates"]]
        floats = [repr(s["cosine"])[:6] for s in short]
        ok = (cands == sorted(ids) and cands != ids and "cosine" not in sent
              and "rank" not in sent and not any(f in sent for f in floats))
        failures += _case("5 chooser input: candidates by sense_id; no cosine or rank", ok,
                          str(cands))
        enum = nz.text_format(short)["schema"]["properties"]["choice"]["enum"]
        failures += _case("6 schema enum is exactly the shortlist plus none",
                          enum == sorted(ids) + ["none"]
                          and list(nz.text_format(short)["schema"]["properties"])
                          == ["reason", "choice"], str(enum))

        # 7. check_choice
        outside = records[4]["sense_id"]
        good = json.dumps({"reason": "r", "choice": ids[0]})
        got = [nz.check_choice([json.dumps({"reason": "r", "choice": outside})], short),
               nz.check_choice(["not json"], short), nz.check_choice([good, good], short),
               nz.check_choice([good], short), nz.check_choice(
                   [json.dumps({"reason": "r", "choice": "none"})], short)]
        ok = ([g["status"] for g in got] == ["invalid", "invalid", "invalid", "chose", "none"]
              and got[0]["sense_id"] is None and got[1]["raw"] == ["not json"]
              and got[3]["sense_id"] == ids[0])
        failures += _case("7 outside the shortlist, unparseable, two messages: invalid, raw "
                          "kept, never repaired", ok, str([g["status"] for g in got]))

        # 8. place
        got = [nz.place(s, compiled) for s in ("L1.s3", "L1.s4", "L1.s2", None)]
        failures += _case("8 place: his, beyond, unreached; None in, None out",
                          got == ["his", "beyond", "unreached", None], str(got))

        # 9 and 10. the score and the pass rule
        failures += _score_cases()

        # 11. the packet
        sample_items = [{"item_id": "coverage:20261205T163025Z-58c5:001", "source": "coverage",
                         "figure": "toyfigure", "text": "query", "gloss": "a gloss",
                         "stem_status": "unmapped", "stem_senses": []}]
        sample_doc = {"items": sample_items, "sha256": "s" * 64}
        shortlists_doc = {"sample_sha256": "s" * 64,
                          "shortlists": {sample_items[0]["item_id"]: short}}
        prompt = nz.load_prompt()
        packet = build_packet(sample_doc, shortlists_doc, records, prompt)
        items_part = packet.split("## Senses")[0]
        bad = [w for w in ("toyfigure", "coverage", "unmapped", "20261205", "cosine", "rank",
                           "stem")
               if w in packet] + [r["sense_id"] for r in records if r["sense_id"] in items_part]
        top = packet[:packet.index("## Items")]
        ok = (not bad and DIRECTION in top and matching_rule(prompt).split("\n")[0] in top
              and all(r["sense_id"] in packet for r in records))
        failures += _case("11 packet: no shortlist, stem status, figure, source or date; the "
                          "direction on top", ok, f"found {bad}" if bad else "")

        # 12. --run refuses on a hash mismatch, before any call
        calls = []

        async def scripted(**kwargs):
            calls.append(kwargs)
            raise AssertionError("no call may be made")
        out = tmp / "out"
        write(out / "sample.json", b"{}\n")
        write(out / "shortlists.json", b"{}\n")
        right = sha256_bytes(b"{}\n")
        refusals = []
        for s_sha, t_sha in ((right, "0" * 64), ("0" * 64, right)):
            try:
                asyncio.run(run(s_sha, t_sha, out_dir=out, call=scripted))
                refusals.append(False)
            except nz.NormaliseError:
                refusals.append(True)
        failures += _case("12 --run refuses a sample or shortlist hash mismatch, before any "
                          "call", all(refusals) and not calls, f"{refusals}, calls {len(calls)}")

        # 13. the prompt's hash
        changed = tmp / "normaliser.md"
        changed.write_bytes(prompt.encode("utf-8") + b" ")
        try:
            nz.load_prompt(changed)
            ok = False
        except nz.NormaliseError:
            ok = nz.load_prompt() == prompt
        failures += _case("13 the prompt's hash is asserted at load; a changed prompt fails", ok)

    failures += _stage3_cases()
    print("\nSELFTEST", "PASSED (21 cases)" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


class _StandInTrace:
    """Just enough of a RunTrace for a scripted run body: cap, raw files and events, in memory."""

    run_id = "selftest"

    def __init__(self):
        self.events, self.raw, self.cap = [], {}, None

    def set_run_cap(self, usd, source):
        self.cap = usd

    def write_raw(self, stem, data):
        self.raw[stem] = data
        return f"{stem}.json"

    def emit(self, type, role, payload=None):
        self.events.append((type, role, payload or {}))


def _scripted_bank(picks, confirms, seen):
    """A call_model stand-in for the bank run: the chooser's answer per item (a sense id or
    "none") in order, the confirmer's ("yes", "no" or "bad") in order."""
    from core.llm import LLMResult
    picks, confirms = list(picks), list(confirms)

    async def call(*, role, instructions, input_items, tools, handlers, trace, max_round_trips,
                   text_format):
        seen.append({"role": role, "input": input_items[0]["content"]})
        if role == "normaliser":
            text = json.dumps({"reason": "r", "choice": picks.pop(0)})
        else:
            answer = confirms.pop(0)
            text = "not json" if answer == "bad" else json.dumps({"reason": "r", "same": answer})
        return LLMResult(text=text, stop_reason="answered", round_trips=1, input_tokens=0,
                         cached_input_tokens=0, cache_write_tokens=0, output_tokens=0,
                         reasoning_tokens=0, cost_usd=0.0, message_texts=[text])
    return call


def _stage3_cases():
    """Stage 3 (cases 15-21): the confirmer, the bank's seed and collector, placement agreement."""
    failures = 0
    records = [{"sense_id": "lin_a.first", "lineage_id": "lin_a", "label": "First label",
                "summary": "First summary.", "text": "x"},
               {"sense_id": "lin_b.second", "lineage_id": "lin_b", "label": "Second label",
                "summary": "Second summary.", "text": "y"}]
    item = {"text": "a phrase", "gloss": "a gloss"}

    # 15. the confirmer's input
    sent = nz.confirm_input(item, records[0])["content"]
    body = json.loads(sent)
    ok = (body == {"item": {"text": "a phrase", "gloss": "a gloss"},
                   "sense": {"label": "First label", "summary": "First summary."}}
          and "lin_a" not in sent and "Second" not in sent and "candidates" not in sent)
    failures += _case("15 the confirmer sees one sense's label and summary; no id, no other "
                      "candidate", ok)

    # 16. no makes a pick none; yes keeps it; an invalid confirmer output is invalid
    pick = {"status": "chose", "sense_id": "lin_a.first"}
    got = [nz.decide(pick, nz.check_confirm([json.dumps({"reason": "r", "same": s})]))
           for s in ("yes", "no")]
    got.append(nz.decide(pick, nz.check_confirm(["not json"])))
    got.append(nz.decide(pick, nz.check_confirm([json.dumps({"reason": "r", "same": "maybe"})])))
    want = [{"status": "chose", "sense_id": "lin_a.first"}, {"status": "none", "sense_id": None},
            {"status": "invalid", "sense_id": None}, {"status": "invalid", "sense_id": None}]
    failures += _case("16 confirmer: yes keeps the pick, no makes it none, invalid is invalid",
                      got == want, str([g["status"] for g in got]))

    # 17. the confirmer is never called when the chooser says none
    sample_doc = {"sha256": "s" * 64, "items": [
        {"item_id": f"bank:T:{n:03d}", "text": f"phrase {n}", "gloss": None} for n in (1, 2, 3)]}
    short = [{"sense_id": "lin_a.first", "cosine": 0.9, "rank": 1},
             {"sense_id": "lin_b.second", "cosine": 0.8, "rank": 2}]
    shortlists_doc = {"shortlists": {i["item_id"]: short for i in sample_doc["items"]}}
    seen = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "choices.json"
        asyncio.run(run_bank_body(_StandInTrace(), sample_doc, shortlists_doc, "t" * 64, records,
                                  "chooser prompt", "confirm prompt", out,
                                  call=_scripted_bank(["none", "lin_b.second", "lin_a.first"],
                                                      ["no", "yes"], seen)))
        choices = json.loads(out.read_text(encoding="utf-8"))["choices"]
    roles = [s["role"] for s in seen]
    ok = (roles == ["normaliser", "normaliser", "normaliser_confirm", "normaliser",
                    "normaliser_confirm"]
          and [choices[i["item_id"]]["chooser"]["status"] for i in sample_doc["items"]]
          == ["none", "chose", "chose"]
          and choices["bank:T:001"]["confirm"] is None
          and all(choices[i]["confirm"] is not None for i in ("bank:T:002", "bank:T:003")))
    failures += _case("17 the confirmer is called on a pick only, never after a none", ok,
                      f"{roles.count('normaliser_confirm')} confirmer calls for 2 picks")

    # 18. the bank seed
    a, b = b"chooser prompt bytes", b"confirm prompt bytes"
    ok = (bank_seed_sha(a, b) == hashlib.sha256(a + b).hexdigest()
          and bank_seed_sha(a + b"!", b) != bank_seed_sha(a, b)
          and bank_seed_sha(a, b + b"!") != bank_seed_sha(a, b)
          and draw(_toy_pool(), bank_seed_sha(a, b)) != draw(_toy_pool(), bank_seed_sha(a, b + b"!")))
    failures += _case("18 the bank seed is SHA-256(chooser + confirmer prompt); either moves it",
                      ok)

    # 19. --collect --bank: bank items only; refuses without the file or its bank section
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        _toy_tree(tmp / "horizons")

        def q(*terms):
            return {"question_number": 1, "question": "?", "extra_message_items": 0,
                    "items": [{"term": t, "concept": f"{t} concept"} for t in terms]}
        results = {"grow": {"by_stratum": {"S-1": [q("growterm")]}},
                   "bank": {"by_stratum": {"S-1": [q("bankterm", "alpha")],
                                           "S-2": [q("otherbank", "Alpha ")]}}}
        path = tmp / "round2_results.json"
        path.write_text(json.dumps(results), encoding="utf-8")
        items = collect_bank(path, tmp / "horizons")
        texts = sorted(i["text"] for i in items)
        refusals = []
        for bad in (tmp / "missing.json", tmp / "no_bank.json"):
            if bad.name == "no_bank.json":
                bad.write_text(json.dumps({"grow": results["grow"]}), encoding="utf-8")
            try:
                collect_bank(bad, tmp / "horizons")
                refusals.append(False)
            except nz.NormaliseError:
                refusals.append(True)
        ok = (texts == ["alpha", "bankterm", "otherbank"] and all(refusals)
              and all(i["source"] == "bank" and i["figure"] is None for i in items))
        failures += _case("19 --collect --bank: bank items only, kept once; refuses without "
                          "the file", ok, f"{len(items)} items, refusals {refusals}")

        # 20. placement agreement against two toy compiled Horizons, by hand:
        #   toy (horizon 350): L1.s3 his, L1.s4 beyond, L1.s2 unreached
        #   toy2 (horizon 600, no exception): L1.s3 his, L1.s4 his, L1.s2 unreached
        #   i1 key s4, chose s4   -> agree, agree
        #   i2 key s3, chose s4   -> disagree (his/beyond), agree (his/his)
        #   i3 key none, chose s2 -> disagree, disagree
        #   i4 key s2, chose none -> disagree, disagree
        #   i5 key none, none     -> no pair
        #   3 of 8 pairs agree
        from scripts.compile_horizon import toy_files, write_tree
        files = toy_files()
        files["profiles/toy2.json"] = {**files["profiles/toy.json"], "figure_id": "toy2",
                                       "horizon_year": 600, "exceptions": []}
        write_tree(tmp / "two", files)
        compiled = {f: json.loads(horizon.build(tmp / "two", f)) for f in ("toy", "toy2")}
        key = {"i1": "L1.s4", "i2": "L1.s3", "i3": "none", "i4": "L1.s2", "i5": "none"}
        picked = {"i1": ("chose", "L1.s4"), "i2": ("chose", "L1.s4"), "i3": ("chose", "L1.s2"),
                  "i4": ("none", None), "i5": ("none", None)}
        choices = {k: {"status": s, "sense_id": v} for k, (s, v) in picked.items()}
        got = placement_agreement(key, choices, [{"item_id": k} for k in key], compiled)
        failures += _case("20 placement agreement on two toy Horizons equals the hand count",
                          got["placement_counts"] == [3, 8], str(got["placement_counts"]))

        # 21. the confirmer prompt's hash: the real file loads; a changed copy is refused
        stored = (nz.REPO_ROOT / NORMALISE.confirm_prompt_path).read_bytes()
        try:
            real_ok = nz.load_confirm_prompt() == stored.decode("utf-8")
        except nz.NormaliseError:
            real_ok = False
        changed = tmp / "normaliser_confirm.md"
        changed.write_bytes(stored + b" ")
        try:
            nz.load_confirm_prompt(changed)
            refused = False
        except nz.NormaliseError:
            refused = True
        failures += _case("21 the confirmer prompt's hash is asserted at load", real_ok and refused,
                          "" if real_ok else "the stored prompt does not match its pinned hash")
    return failures


def _toy_pool():
    return [{"item_id": f"t:{s}:{n:03d}", "stem_status": s} for s, count in
            (("mapped", 50), ("near", 50), ("unmapped", 80)) for n in range(count)]


def _score_cases():
    """A toy key and choices, hand-computed outside the code:
      precision: picks are chose + invalid = i1 i2 i3 i4 i6 i7 i10 (7); right i1 i3 i10 (3) → 3/7
      none rate: key none i5 i6 i7 i9 (4); chooser none i5 i9 (2) → 2/4
      coverage:  stem unmapped with a key sense i1 i3 i8 i10 (4); right i1 i3 i10 → 3/4
      recall:    key sense i1 i2 i3 i4 i8 i10 (6); key sense in shortlist all but i4 i8 → 4/6"""
    failures = 0
    key = {"i1": "L.a", "i2": "L.a", "i3": "L.b", "i4": "L.b", "i5": "none", "i6": "none",
           "i7": "none", "i8": "L.c", "i9": "none", "i10": "L.d"}
    choice = {"i1": ("chose", "L.a"), "i2": ("chose", "L.b"), "i3": ("chose", "L.b"),
              "i4": ("invalid", None), "i5": ("none", None), "i6": ("chose", "L.a"),
              "i7": ("invalid", None), "i8": ("none", None), "i9": ("none", None),
              "i10": ("chose", "L.d")}
    choices = {k: {"status": s, "sense_id": v} for k, (s, v) in choice.items()}
    unmapped = {"i1", "i3", "i8", "i10"}
    items = [{"item_id": k, "figure": None, "stem_status": "unmapped" if k in unmapped else "near",
              "stem_senses": []} for k in key]
    listed = {k: [{"sense_id": "L.a"}, {"sense_id": "L.b"}, {"sense_id": "L.d"}] for k in key}
    listed["i4"] = [{"sense_id": "L.a"}]
    s = score(key, choices, items, listed, {})
    got = (s["precision"], s["none_rate"], s["coverage"], s["shortlist_recall"])
    ok = got == (3 / 7, 2 / 4, 3 / 4, 4 / 6) and s["invalid"] == 2 and not s["pass"]
    failures += _case("9 score: precision, none rate, coverage, recall; invalid counts against "
                      "both", ok, str(tuple(round(v, 3) for v in got)))
    at, under = 9 / 10, 0.9 - 1e-9
    ok = (pass_rule(at, 0.95) and pass_rule(0.95, at) and not pass_rule(under, 0.95)
          and not pass_rule(0.95, under) and not pass_rule(None, 1.0))
    failures += _case("10 pass rule: just at 0.9 passes, just under fails, on each value", ok)
    sample = [{"item_id": f"coverage:run:{n:03d}"} for n in (7, 3, 5)]  # packet order, not id order
    try:
        got = resolve_key({"1": "L.a", "2": "none", "3": "L.b"}, sample)
    except nz.NormaliseError as error:
        got = {"error": str(error)}
    want = {"coverage:run:007": "L.a", "coverage:run:003": "none", "coverage:run:005": "L.b"}
    failures += _case("14 a key by packet number translates through the sample order",
                      got == want, "" if got == want else str(got))
    return failures


# ---- main --------------------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--collect", "--sample", "--shortlists", "--packet", "--run", "--selftest"):
        group.add_argument(flag, action="store_true")
    group.add_argument("--score", nargs=2, metavar=("KEY", "CHOICES"))
    parser.add_argument("--bank", action="store_true",
                        help="stage 3: the class round 2 bank, in traces/normalise/bank/")
    parser.add_argument("--sample-sha")
    parser.add_argument("--shortlists-sha")
    args = parser.parse_args()
    out_dir = BANK_DIR if args.bank else OUT_DIR
    if args.selftest:
        sys.exit(selftest())
    if args.collect:
        sys.exit(mode_collect_bank() if args.bank else mode_collect())
    if args.sample:
        sys.exit(mode_sample(out_dir, bank=args.bank))
    if args.shortlists:
        sys.exit(mode_shortlists(out_dir))
    if args.packet:
        sys.exit(mode_packet(out_dir))
    if args.score:
        sys.exit(mode_score(*args.score, out_dir=out_dir, bank=args.bank))
    if args.run:
        if not (args.sample_sha and args.shortlists_sha):
            parser.error("--run needs --sample-sha and --shortlists-sha")
        try:
            runner = run_bank if args.bank else run
            last = asyncio.run(runner(args.sample_sha, args.shortlists_sha))
        except nz.NormaliseError as error:
            print(f"REFUSED: {error}")
            sys.exit(1)
        sys.exit(0 if last is not None and last.type == "run_complete" else 1)
