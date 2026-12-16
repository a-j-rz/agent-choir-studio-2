"""Generate register probe questions blind: one `builder` call per stratum of the second class round.

    python -m scripts.generate_register_questions <stratum>      # 1 live call (e.g. GOVUK-01)
    python -m scripts.generate_register_questions --all          # 29 live calls, at most
    python -m scripts.generate_register_questions --split        # no calls: writes split.json
    python -m scripts.generate_register_questions --split --check   # no calls; exit 1 on a difference
    python -m scripts.generate_register_questions --selftest     # offline cases; no calls

Round 1's prompt, unchanged (generate_class_questions.TEMPLATE), filled with each stratum's label.
The strata are two outside lists, labels word for word: GOV.UK's sixteen top-level browse
categories and COICOP 2018's thirteen household divisions (horizons/probe_questions/registers/
strata.json). Three questions per stratum, written verbatim and write-once to
registers/<stratum>.json; the file's source records the stratum, the label, the call's UTC time
and the filled prompt's SHA-256.

The split is fixed before any question exists: one question per stratum is held out for the bank
(never grows the tree), by a rule seeded from the strata file and the template, so it cannot be
chosen after the questions are seen.
"""

import argparse
import asyncio
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

from core.events import utc_iso
from core.llm import call_model
from core.runner import relay
from host.cast import load_roster
from scripts.generate_class_questions import (TEMPLATE, filled, prompt_sha256, refuse_any_existing,
                                              request, write_class_file)
from scripts.generate_probe_questions import ORDER, TEXT_FORMAT, GeneratorRefused
from scripts.horizon_coverage_probe import QUESTIONS_DIR

REGISTERS_DIR = QUESTIONS_DIR / "registers"
STRATA = REGISTERS_DIR / "strata.json"
SPLIT = REGISTERS_DIR / "split.json"
# Round 1's template, pinned: this round asks exactly what round 1 asked.
TEMPLATE_SHA256 = "0376dfecb41cd3707a93d1db6a4375f0f621ff470085c4f4ea3d05d4a3bbc3a4"
STRATUM_IDS = tuple([f"GOVUK-{i:02d}" for i in range(1, 17)]
                    + [f"COICOP-{i:02d}" for i in range(1, 14)])
QUESTIONS_PER_STRATUM = 3
MAX_CALLS = 29
SPLIT_RULE = ("seed = SHA-256 of the strata file's bytes followed by TEMPLATE's UTF-8 bytes; for "
              "each stratum, bank = 1 + (int(SHA-256(f\"{seed}:{stratum}\"), 16) mod 3), the "
              "question number held out; the other two questions grow the tree")


def load_strata(path=STRATA) -> dict[str, str]:
    """{stratum id: label}, in file order; refuses anything but the 29 strata."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    strata = {s["stratum"]: s["label"] for s in data["strata"]}
    if tuple(strata) != STRATUM_IDS:
        raise GeneratorRefused(f"{Path(path).name}: expected the 29 strata, got {len(strata)}")
    return strata


def split_seed(strata_bytes: bytes) -> str:
    return hashlib.sha256(strata_bytes + TEMPLATE.encode("utf-8")).hexdigest()


def bank_number(seed: str, stratum: str) -> int:
    return 1 + int(hashlib.sha256(f"{seed}:{stratum}".encode("utf-8")).hexdigest(), 16) % 3


def compute_split(strata_path=STRATA) -> dict:
    data = Path(strata_path).read_bytes()
    seed = split_seed(data)
    return {"schema_version": "1", "seed": seed, "rule": SPLIT_RULE,
            "strata_sha256": hashlib.sha256(data).hexdigest(),
            "template_sha256": hashlib.sha256(TEMPLATE.encode("utf-8")).hexdigest(),
            "bank": {s: bank_number(seed, s) for s in load_strata(strata_path)}}


def render_split(split: dict) -> str:
    return json.dumps(split, indent=2, ensure_ascii=False) + "\n"


def write_split(strata_path=STRATA, split_path=SPLIT) -> str:
    """Write split.json from the strata file alone; refuses to overwrite. Returns its SHA-256."""
    if Path(split_path).exists():
        raise GeneratorRefused(f"{Path(split_path).name} already exists; the split is fixed once")
    text = render_split(compute_split(strata_path))
    Path(split_path).write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_split(strata_path=STRATA, split_path=SPLIT) -> list[str]:
    """Differences between the committed split and a recomputation; [] if equal."""
    if not Path(split_path).is_file():
        return [f"no {Path(split_path).name}"]
    committed = json.loads(Path(split_path).read_text(encoding="utf-8"))
    fresh = compute_split(strata_path)
    differ = [k for k in sorted(set(fresh) | set(committed)) if fresh.get(k) != committed.get(k)]
    if not differ and Path(split_path).read_text(encoding="utf-8") != render_split(fresh):
        differ = ["formatting"]
    return differ


def source_text(stratum: str, label: str, when: str) -> str:
    return (f"generate_register_questions.py, one blind builder call, stratum {stratum}, "
            f"label {json.dumps(label, ensure_ascii=False)}, {when}, "
            f"prompt sha256 {prompt_sha256(label)}")


async def body(trace, strata_ids, strata, root):
    if len(strata_ids) > MAX_CALLS:
        raise GeneratorRefused(f"{len(strata_ids)} strata; at most {MAX_CALLS} calls")
    refuse_any_existing(strata_ids, root)
    written = []
    for stratum in strata_ids:
        label = strata[stratum]
        when = utc_iso()
        result = await call_model(role="builder", tools=[], handlers={}, trace=trace,
                                  max_round_trips=1, **request(label))
        if len(result.message_texts) != 1:
            raise GeneratorRefused(f"{stratum}: {len(result.message_texts)} message items; "
                                   "exactly 1 required")
        answer = json.loads(result.message_texts[0])
        questions = [answer[k] for k in ORDER]
        _, file_sha = write_class_file(root, stratum, questions,
                                       source_text(stratum, label, when))
        trace.emit("register_questions_written", "builder", {
            "stratum": stratum, "file": f"horizons/probe_questions/registers/{stratum}.json",
            "sha256": file_sha, "prompt_sha256": prompt_sha256(label),
            "calls": result.round_trips, "cost_usd": result.cost_usd})
        written.append(stratum)
    return {"written": written}


async def main(strata_ids, root=REGISTERS_DIR):
    """Live calls. Prints file hashes and counts, never a question."""
    try:
        strata = load_strata()
        refuse_any_existing(strata_ids, root)
    except GeneratorRefused as error:
        print(f"REFUSED: {error}")
        return 1
    last = None
    try:
        async for event in relay(partial(body, strata_ids=strata_ids, strata=strata, root=root),
                                 f"generate register questions: {' '.join(strata_ids)}",
                                 render=lambda e: e):
            last = event
            if event.type == "register_questions_written":
                p = event.payload
                print(f"wrote {p['file']} · sha256 {p['sha256']} · calls {p['calls']} · "
                      f"estimated cost ${p['cost_usd']:.8f}")
    except Exception as error:
        print(f"RUN FAILED: {error!r}")
    if last is not None:
        print(f"trace: traces/{last.run_id}")
    return 0 if last is not None and last.type == "run_complete" else 1


def _case(label, ok, detail=""):
    print(f"  {label:<66} {'PASS' if ok else 'FAIL'}{'  ' + detail if detail else ''}")
    return not ok


def selftest():
    """Offline cases: round 1's prompt; the 29 strata; the split; the request; write-once."""
    from scripts import generate_class_questions as gcq
    failures = 0
    strata = load_strata()
    same = all(filled(label) == gcq.filled(label) for label in strata.values())
    template_sha = hashlib.sha256(TEMPLATE.encode("utf-8")).hexdigest()
    failures += _case("1 each filled prompt is round 1's; TEMPLATE's SHA-256 is round 1's",
                      same and template_sha == TEMPLATE_SHA256, template_sha[:16] + "…")

    data = json.loads(STRATA.read_text(encoding="utf-8"))
    recorded = {s["source_id"] for s in data["sources"]}
    labels = [s["label"] for s in data["strata"]]
    ok = (tuple(s["stratum"] for s in data["strata"]) == STRATUM_IDS
          and all(label.strip() for label in labels) and len(set(labels)) == len(labels)
          and all(s["source"] in recorded for s in data["strata"])
          and all({"url", "retrieved", "page_sha256", "transcription"} <= set(s)
                  for s in data["sources"]))
    failures += _case("2 the strata file: 29 strata, ids in order, labels unique, sources "
                      "recorded", ok, f"{len(labels)} strata, sources {sorted(recorded)}")

    differ = check_split()
    banks = json.loads(SPLIT.read_text(encoding="utf-8"))["bank"] if SPLIT.is_file() else {}
    ok = (not differ and set(banks) == set(STRATUM_IDS)
          and all(v in (1, 2, 3) for v in banks.values()))
    failures += _case("3 the split recomputes to the committed file; each bank is 1, 2 or 3", ok,
                      f"differs: {differ}" if differ else "")

    letters = r"[^\W\d_]+"  # "René" is one name: cut at its accent, its "ren" was found in "parenting"
    names = sorted({w for f in load_roster() for w in re.findall(letters, f.name.lower())}
                   | {f.figure_id for f in load_roster()})
    bad = []
    for stratum, label in strata.items():
        sent = request(label)
        text = json.dumps(sent, ensure_ascii=False).lower()
        words = set(re.findall(letters, text))
        if (sent["instructions"] != "" or sent["input_items"] != [{"role": "user",
                                                                   "content": filled(label)}]
                or sent["text_format"] != TEXT_FORMAT):
            bad.append(f"{stratum}: shape")
        bad += [f"{stratum}: name" for n in names if n in words or n in text.replace(" ", "_")]
        bad += [f"{stratum}: digit" for _ in re.findall(r"\d", filled(label))]
        bad += [f"{stratum}: project" for w in ("choir", "agent", "horizon", "figure", "example")
                if w in words]
    failures += _case("4 the request carries the filled prompt and nothing else", not bad,
                      f"{bad[:5]}" if bad else f"{len(strata)} requests")

    with tempfile.TemporaryDirectory() as tmp:
        first, _ = write_class_file(tmp, "GOVUK-01", ["a?", "b?", "c?"], "toy")
        try:
            write_class_file(tmp, "GOVUK-01", ["x?", "y?", "z?"], "toy 2")
            refused = False
        except GeneratorRefused:
            refused = True
        kept = (Path(tmp) / "GOVUK-01.json").read_text(encoding="utf-8") == first
        try:
            refuse_any_existing(STRATUM_IDS, tmp)
            all_refused = False
        except GeneratorRefused:
            all_refused = True
        try:
            write_split(STRATA, Path(tmp) / "GOVUK-01.json")
            split_refused = False
        except GeneratorRefused:
            split_refused = True
    failures += _case("5 write-once: a file, --all, and the split each refuse an existing file",
                      refused and kept and all_refused and split_refused)
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("stratum", nargs="?", choices=STRATUM_IDS)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--split", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.split:
        if args.check:
            differ = check_split()
            print(f"STALE: split.json differs in {differ}" if differ else "current: split.json")
            sys.exit(1 if differ else 0)
        try:
            sha = write_split()
        except GeneratorRefused as error:
            print(f"REFUSED: {error}")
            sys.exit(1)
        banks = compute_split()["bank"]
        print(f"wrote split.json · sha256 {sha} · held out: "
              + ", ".join(f"question {n} in {sum(v == n for v in banks.values())} strata"
                          for n in (1, 2, 3)))
        sys.exit(0)
    if bool(args.stratum) == args.all:
        parser.error("give one stratum, --all, --split or --selftest")
    sys.exit(asyncio.run(main(list(STRATUM_IDS) if args.all else [args.stratum])))
