"""Generate domain probe questions blind: one `builder` call per stratum of the third class round.

    python -m scripts.generate_domain_questions <stratum>      # 1 live call (e.g. SF-01)
    python -m scripts.generate_domain_questions --all          # one live call per stratum
    python -m scripts.generate_domain_questions --split        # no calls: writes split.json
    python -m scripts.generate_domain_questions --split --check   # no calls; exit 1 on a difference
    python -m scripts.generate_domain_questions --selftest     # offline cases; no calls
    Add --set religions to any of these for the religion addendum (horizons/probe_questions/
    religions/, strata from scripts/religion_strata.py); the default set is domains.
    --set figures --figure <id> works on one figure's step-12 strata (horizons/probe_questions/
    figures/<id>/, from scripts/domain_strata.py --build --figure; Decisions O50), and adds:
    python -m scripts.generate_domain_questions --set figures --figure <id> --assemble
        # no calls: from each stratum the question the split names, in stratum order, written
        # once to horizons/probe_questions/<id>.json, the file the coverage probe reads

The second class round's machinery (scripts/generate_register_questions.py) on the third round's
strata (horizons/probe_questions/domains/strata.json, built by scripts/domain_strata.py): round 1's
prompt unchanged, filled with each stratum's label; three questions per stratum, written verbatim
and write-once to domains/<stratum>.json; one question per stratum held out for the bank by the
same seeded rule, fixed before any question exists (O34).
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
from scripts.generate_register_questions import (SPLIT_RULE, TEMPLATE_SHA256, bank_number,
                                                 render_split, split_seed)
from scripts.horizon_coverage_probe import QUESTIONS_DIR, QuestionsFile

DOMAINS_DIR = QUESTIONS_DIR / "domains"
STRATA = DOMAINS_DIR / "strata.json"
SPLIT = DOMAINS_DIR / "split.json"
# The religion addendum (owner, 2026-12-08): the same machinery, its own strata, split and files.
SETS = {"domains": DOMAINS_DIR, "religions": QUESTIONS_DIR / "religions",
        "figures": QUESTIONS_DIR / "figures"}  # figures: one directory per figure (O50)
ASSEMBLE_RULE = ("one question per stratum: the question whose number split.json's bank names "
                 "for that stratum (the seeded split rule), in stratum order, verbatim (O50)")
MAX_CALLS = 30


def load_strata(path=STRATA) -> dict[str, str]:
    """{stratum id: label}, in file order; refuses duplicates, empty labels, digits, or more than
    MAX_CALLS strata."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    pairs = [(s["stratum"], s["label"]) for s in data["strata"]]
    ids = [p[0] for p in pairs]
    if not pairs or len(pairs) > MAX_CALLS or len(set(ids)) != len(ids):
        raise GeneratorRefused(f"{Path(path).name}: {len(pairs)} strata, ids unique "
                               f"{len(set(ids)) == len(ids)}")
    for stratum, label in pairs:
        if not label.strip() or re.search(r"\d", label):  # no year reaches a question (E1)
            raise GeneratorRefused(f"{stratum}: label {label!r} is empty or holds a digit")
    return dict(pairs)


def compute_split(strata_path=STRATA) -> dict:
    data = Path(strata_path).read_bytes()
    seed = split_seed(data)
    return {"schema_version": "1", "seed": seed, "rule": SPLIT_RULE,
            "strata_sha256": hashlib.sha256(data).hexdigest(),
            "template_sha256": hashlib.sha256(TEMPLATE.encode("utf-8")).hexdigest(),
            "bank": {s: bank_number(seed, s) for s in load_strata(strata_path)}}


def write_split(strata_path=STRATA, split_path=SPLIT) -> str:
    if Path(split_path).exists():
        raise GeneratorRefused(f"{Path(split_path).name} already exists; the split is fixed once")
    text = render_split(compute_split(strata_path))
    Path(split_path).write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_split(strata_path=STRATA, split_path=SPLIT) -> list[str]:
    if not Path(split_path).is_file():
        return [f"no {Path(split_path).name}"]
    committed = json.loads(Path(split_path).read_text(encoding="utf-8"))
    fresh = compute_split(strata_path)
    differ = [k for k in sorted(set(fresh) | set(committed)) if fresh.get(k) != committed.get(k)]
    if not differ and Path(split_path).read_text(encoding="utf-8") != render_split(fresh):
        differ = ["formatting"]
    return differ


def paths(set_name: str, figure: str | None = None) -> tuple[Path, Path, Path]:
    root = SETS[set_name] / figure if set_name == "figures" else SETS[set_name]
    return root, root / "strata.json", root / "split.json"


def assemble(root, out) -> str:
    """No calls. From each stratum file the question split.json's bank names, in stratum order,
    verbatim, written once to `out` as a QuestionsFile. Refuses an existing `out`, a missing
    stratum file, or a split that does not check. Returns the written file's SHA-256."""
    root, out = Path(root), Path(out)
    if out.exists():
        raise GeneratorRefused(f"{out.name} already exists; probe questions are written once (E1)")
    strata_path, split_path = root / "strata.json", root / "split.json"
    strata = load_strata(strata_path)
    missing = [f"{sid}.json" for sid in strata if not (root / f"{sid}.json").is_file()]
    if missing:
        raise GeneratorRefused(f"missing stratum file(s): {', '.join(missing)}")
    differ = check_split(strata_path, split_path)
    if differ:
        raise GeneratorRefused(f"split.json missing or stale: {differ}")
    bank = json.loads(split_path.read_text(encoding="utf-8"))["bank"]
    questions, named = [], []
    for sid in strata:
        data = (root / f"{sid}.json").read_bytes()
        stratum_questions = QuestionsFile.model_validate_json(data).questions
        if len(stratum_questions) != 3:
            raise GeneratorRefused(f"{sid}.json holds {len(stratum_questions)} questions, not 3")
        questions.append(stratum_questions[bank[sid] - 1])
        named.append(f"{sid}.json sha256 {hashlib.sha256(data).hexdigest()}")
    split_sha = hashlib.sha256(split_path.read_bytes()).hexdigest()
    source = (f"generate_domain_questions.py --assemble, no calls; {ASSEMBLE_RULE}; "
              f"{'; '.join(named)}; split.json sha256 {split_sha}")
    text = json.dumps(QuestionsFile(schema_version="1", source=source,
                                    questions=questions).model_dump(),
                      indent=2, ensure_ascii=False) + "\n"
    out.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def shown_path(root, stratum: str) -> str:
    """The stratum file's path as written, from the repository root when it lies inside it."""
    path = Path(root).resolve() / f"{stratum}.json"
    root_dir = Path(__file__).resolve().parent.parent
    return path.relative_to(root_dir).as_posix() if path.is_relative_to(root_dir) else str(path)


def written_payload(root, stratum: str, label: str, file_sha: str, result) -> dict:
    """The domain_questions_written event; main prints its "file", the path written."""
    return {"stratum": stratum, "file": shown_path(root, stratum),
            "sha256": file_sha, "prompt_sha256": prompt_sha256(label),
            "calls": result.round_trips, "cost_usd": result.cost_usd}


def source_text(stratum: str, label: str, when: str) -> str:
    return (f"generate_domain_questions.py, one blind builder call, stratum {stratum}, "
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
        _, file_sha = write_class_file(root, stratum, [answer[k] for k in ORDER],
                                       source_text(stratum, label, when))
        trace.emit("domain_questions_written", "builder",
                   written_payload(root, stratum, label, file_sha, result))
        written.append(stratum)
    return {"written": written}


async def main(strata_ids, root=DOMAINS_DIR):
    """Live calls. Prints file hashes and counts, never a question."""
    strata_path, split_path = Path(root) / "strata.json", Path(root) / "split.json"
    try:
        strata = load_strata(strata_path)
        refuse_any_existing(strata_ids, root)
        if check_split(strata_path, split_path):
            raise GeneratorRefused("split.json missing or stale: run --split first")
    except GeneratorRefused as error:
        print(f"REFUSED: {error}")
        return 1
    last = None
    try:
        async for event in relay(partial(body, strata_ids=strata_ids, strata=strata, root=root),
                                 f"generate domain questions: {len(strata_ids)} strata",
                                 render=lambda e: e):
            last = event
            if event.type == "domain_questions_written":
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


def selftest(STRATA=STRATA, SPLIT=SPLIT):
    """Offline: round 1's prompt; the strata file; the split; the request; write-once."""
    from scripts import generate_class_questions as gcq
    failures = 0
    strata = load_strata(STRATA)
    same = all(filled(label) == gcq.filled(label) for label in strata.values())
    template_sha = hashlib.sha256(TEMPLATE.encode("utf-8")).hexdigest()
    failures += _case("1 each filled prompt is round 1's; TEMPLATE's SHA-256 is round 1's",
                      same and template_sha == TEMPLATE_SHA256, template_sha[:16] + "…")
    # The rule dedupes within a figure only (O43): a label may repeat across figures, as round 3's
    # "Political science" does (Plato, Aristotle), never within one figure's strata or the SF
    # stratum. The group is the stratum id without its trailing number (O50).
    ids = [s["stratum"] for s in json.loads(Path(STRATA).read_text(encoding="utf-8"))["strata"]]
    groups = {}
    for stratum, label in strata.items():
        groups.setdefault(re.sub(r"-\d+$", "", stratum), []).append(label)
    repeated = {g: sorted({x for x in ls if ls.count(x) > 1}) for g, ls in groups.items()
                if len(set(ls)) != len(ls)}
    digits = [label for label in strata.values() if re.search(r"\d", label)]
    failures += _case("2 the strata file: ids unique; labels unique within each figure; no digits",
                      len(set(ids)) == len(ids) and not repeated and not digits,
                      f"repeated within {repeated}" if repeated else f"{len(ids)} strata")
    differ = check_split(STRATA, SPLIT)
    banks = json.loads(SPLIT.read_text(encoding="utf-8"))["bank"] if SPLIT.is_file() else {}
    failures += _case("3 the split recomputes to the committed file; each bank is 1, 2 or 3",
                      not differ and set(banks) == set(strata)
                      and all(v in (1, 2, 3) for v in banks.values()),
                      f"differs: {differ}" if differ else "")
    names = sorted({w for f in load_roster() for w in re.findall(r"[a-z]+", f.name.lower())}
                   | {f.figure_id for f in load_roster()})
    bad = []
    for stratum, label in strata.items():
        sent = request(label)
        text = json.dumps(sent, ensure_ascii=False).lower()
        words = set(re.findall(r"[a-z]+", text))
        if (sent["instructions"] != "" or sent["input_items"] != [{"role": "user",
                                                                   "content": filled(label)}]
                or sent["text_format"] != TEXT_FORMAT):
            bad.append(f"{stratum}: shape")
        bad += [f"{stratum}: name {n}" for n in names if n in words]
        bad += [f"{stratum}: project" for w in ("choir", "agent", "horizon", "figure", "example")
                if w in words]
    failures += _case("4 the request carries the filled prompt and nothing else; no roster name",
                      not bad, f"{bad[:5]}" if bad else f"{len(strata)} requests")
    with tempfile.TemporaryDirectory() as tmp:
        sid = next(iter(strata))
        first, _ = write_class_file(tmp, sid, ["a?", "b?", "c?"], "toy")
        try:
            write_class_file(tmp, sid, ["x?", "y?", "z?"], "toy 2")
            refused = False
        except GeneratorRefused:
            refused = True
        kept = (Path(tmp) / f"{sid}.json").read_text(encoding="utf-8") == first
        try:
            write_split(STRATA, Path(tmp) / f"{sid}.json")
            split_refused = False
        except GeneratorRefused:
            split_refused = True
    failures += _case("5 write-once: a question file and the split each refuse an existing file",
                      refused and kept and split_refused)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "figures" / "toy"
        root.mkdir(parents=True)
        labels = ["Liberty", "Ethics", "Revenge"]
        (root / "strata.json").write_text(json.dumps({"strata": [
            {"stratum": f"FIG-toy-{i}", "label": lab} for i, lab in enumerate(labels, 1)]}),
            encoding="utf-8")
        write_split(root / "strata.json", root / "split.json")
        bank = json.loads((root / "split.json").read_text(encoding="utf-8"))["bank"]
        for sid in bank:
            write_class_file(root, sid, [f"{sid} q{n}?" for n in (1, 2, 3)], "toy")
        out = Path(tmp) / "toy.json"
        assemble(root, out)
        got = json.loads(out.read_text(encoding="utf-8"))["questions"]
        want = [f"{sid} q{bank[sid]}?" for sid in bank]
        failures += _case("6 --assemble picks exactly the split's numbers, in stratum order",
                          got == want and any(v != 1 for v in bank.values()), f"bank {bank}")
        before = out.read_bytes()
        try:
            assemble(root, out)
            again = False
        except GeneratorRefused:
            again = True
        failures += _case("7 --assemble refuses an existing target", again
                          and out.read_bytes() == before)
        (root / "FIG-toy-2.json").unlink()
        try:
            assemble(root, Path(tmp) / "toy2.json")
            gap = False
        except GeneratorRefused as error:
            gap = "FIG-toy-2.json" in str(error) and not (Path(tmp) / "toy2.json").exists()
        failures += _case("8 --assemble refuses a missing stratum file", gap)
    fake = type("R", (), {"round_trips": 1, "cost_usd": 0.0})()
    shown = written_payload(SETS["figures"] / "toy", "FIG-toy-1", "Liberty", "0", fake)["file"]
    with tempfile.TemporaryDirectory() as tmp:
        write_class_file(tmp, "FIG-toy-1", ["a?", "b?", "c?"], "toy")
        written = Path(written_payload(tmp, "FIG-toy-1", "Liberty", "0", fake)["file"]).is_file()
    failures += _case("9 the printed path is the written path (figures/<id>/ included)",
                      shown == "horizons/probe_questions/figures/toy/FIG-toy-1.json" and written,
                      shown)
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("stratum", nargs="?")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--split", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--set", choices=sorted(SETS), default="domains")
    parser.add_argument("--figure", help="with --set figures: the figure whose strata to use")
    parser.add_argument("--assemble", action="store_true")
    args = parser.parse_args()
    if (args.set == "figures") != bool(args.figure):
        parser.error("--set figures needs --figure <id>, and --figure only goes with it")
    if args.assemble and args.set != "figures":
        parser.error("--assemble goes with --set figures --figure <id>")
    root, strata_path, split_path = paths(args.set, args.figure)
    if args.selftest:
        sys.exit(selftest(strata_path, split_path))
    if args.assemble:
        out = QUESTIONS_DIR / f"{args.figure}.json"
        try:
            sha = assemble(root, out)
        except GeneratorRefused as error:
            print(f"REFUSED: {error}")
            sys.exit(1)
        print(f"wrote horizons/probe_questions/{out.name} · sha256 {sha}")
        sys.exit(0)
    if args.split:
        if args.check:
            differ = check_split(strata_path, split_path)
            print(f"STALE: split.json differs in {differ}" if differ else "current: split.json")
            sys.exit(1 if differ else 0)
        try:
            sha = write_split(strata_path, split_path)
        except GeneratorRefused as error:
            print(f"REFUSED: {error}")
            sys.exit(1)
        print(f"wrote split.json · sha256 {sha}")
        sys.exit(0)
    if bool(args.stratum) == args.all:
        parser.error("give one stratum, --all, --split or --selftest")
    strata = load_strata(strata_path)
    ids = list(strata) if args.all else [args.stratum]
    if not args.all and args.stratum not in strata:
        parser.error(f"unknown stratum {args.stratum}")
    sys.exit(asyncio.run(main(ids, root=root)))
