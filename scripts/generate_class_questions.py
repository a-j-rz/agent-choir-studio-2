"""Generate class probe questions blind: one `builder` call per Library of Congress main class.

    python -m scripts.generate_class_questions <letter>     # 1 live call (E–F is the class EF)
    python -m scripts.generate_class_questions --all        # 19 live calls, at most
    python -m scripts.generate_class_questions --selftest   # offline cases; no calls

The prompt is generate_probe_questions.PROMPT, word for word, with one clause inserted that names
the class by the Library of Congress's own title (horizons/probe_questions/classes/
lcc_outline.json, copied from LC's outline page). It names no figure, year or project and gives
no example. The answer is the same strict structured output, exactly three strings, written
verbatim to horizons/probe_questions/classes/<letter>.json. The file's source records the label,
the call's UTC time and the filled prompt's SHA-256. Write-once: an existing file is refused, and
--all refuses before any call if any of its files exists.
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
from scripts.generate_probe_questions import (ORDER, PROMPT, TEXT_FORMAT, GeneratorRefused,
                                              refuse_existing)
from scripts.horizon_coverage_probe import QUESTIONS_DIR, QuestionsFile

CLASSES_DIR = QUESTIONS_DIR / "classes"
OUTLINE = CLASSES_DIR / "lcc_outline.json"
CLAUSE = ', concerning "{label}"'
TEMPLATE = ("List three questions an adult today might bring to a panel of thoughtful people, "
            'about their own life or about the world, concerning "{label}". Each is one '
            "sentence ending in a question mark. Vary the subjects.")
CLASS_LETTERS = ("B", "C", "D", "EF", "G", "H", "J", "K", "L", "M", "N", "P", "Q", "R", "S",
                 "T", "U", "V", "Z")
MAX_CALLS = 19


def load_outline(path=OUTLINE) -> dict[str, str]:
    """{class letter: LC's title}, in outline order; refuses anything but the 19 classes."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    outline = {c["class"]: c["label"] for c in data["classes"]}
    if tuple(outline) != CLASS_LETTERS or not all(outline.values()):
        raise GeneratorRefused(f"{Path(path).name}: expected the 19 classes "
                               f"{' '.join(CLASS_LETTERS)}, got {' '.join(outline)}")
    return outline


def filled(label: str) -> str:
    return TEMPLATE.format(label=label)


def prompt_sha256(label: str) -> str:
    return hashlib.sha256(filled(label).encode("utf-8")).hexdigest()


def request(label: str) -> dict:
    """Everything the call sends besides model and effort: the filled prompt, nothing else."""
    return {"instructions": "", "input_items": [{"role": "user", "content": filled(label)}],
            "text_format": TEXT_FORMAT}


def source_text(letter: str, label: str, when: str) -> str:
    return (f"generate_class_questions.py, one blind builder call, class {letter}, "
            f"label {json.dumps(label, ensure_ascii=False)}, {when}, "
            f"prompt sha256 {prompt_sha256(label)}")


def class_path(root, letter) -> Path:
    return Path(root) / f"{letter}.json"


def refuse_any_existing(letters, root):
    existing = [class_path(root, x).name for x in letters if class_path(root, x).exists()]
    if existing:
        raise GeneratorRefused(f"{', '.join(existing)} already exist(s); class question files "
                               "are write-once")


def write_class_file(root, letter, questions, source) -> tuple[str, str]:
    """Validate and write one class file, refusing an existing one. (text, sha256)."""
    path = class_path(root, letter)
    data = QuestionsFile(schema_version="1", questions=questions, source=source).model_dump()
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    refuse_existing(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


async def body(trace, letters, outline, root):
    if len(letters) > MAX_CALLS:
        raise GeneratorRefused(f"{len(letters)} classes; at most {MAX_CALLS} calls")
    refuse_any_existing(letters, root)
    written = []
    for letter in letters:
        label = outline[letter]
        when = utc_iso()
        result = await call_model(role="builder", tools=[], handlers={}, trace=trace,
                                  max_round_trips=1, **request(label))
        if len(result.message_texts) != 1:
            raise GeneratorRefused(f"{letter}: {len(result.message_texts)} message items; "
                                   "exactly 1 required")
        answer = json.loads(result.message_texts[0])
        questions = [answer[k] for k in ORDER]
        _, file_sha = write_class_file(root, letter, questions, source_text(letter, label, when))
        trace.emit("class_questions_written", "builder", {
            "class": letter, "file": f"horizons/probe_questions/classes/{letter}.json",
            "sha256": file_sha, "prompt_sha256": prompt_sha256(label), "questions": questions,
            "calls": result.round_trips, "cost_usd": result.cost_usd})
        written.append(letter)
    return {"written": written}


async def main(letters, root=CLASSES_DIR):
    try:
        outline = load_outline()
        refuse_any_existing(letters, root)
    except GeneratorRefused as error:
        print(f"REFUSED: {error}")
        return 1
    last = None
    try:
        async for event in relay(partial(body, letters=letters, outline=outline, root=root),
                                 f"generate class questions: {' '.join(letters)}",
                                 render=lambda e: e):
            last = event
            if event.type == "class_questions_written":
                p = event.payload
                print(f"[{p['class']}]", *p["questions"], sep="\n  ")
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
    """Offline cases: the prompt is the frozen one plus one clause; the outline holds the 19
    classes; no filled prompt carries a digit or a roster name; files are write-once."""
    failures = 0
    removed = TEMPLATE.replace(CLAUSE, "", 1)
    failures += _case("(a) template minus the clause is PROMPT, byte for byte",
                      CLAUSE in TEMPLATE and removed.encode("utf-8") == PROMPT.encode("utf-8"))
    outline = load_outline()
    failures += _case("(b) the outline holds the 19 classes, EF as one, A dropped",
                      tuple(outline) == CLASS_LETTERS and "A" not in outline,
                      " ".join(outline))
    names = sorted({w for f in load_roster() for w in re.findall(r"[a-z]+", f.name.lower())}
                   | {f.figure_id for f in load_roster()})
    found = []
    for letter, label in outline.items():
        sent = json.dumps(request(label), ensure_ascii=False).lower()
        words = set(re.findall(r"[a-z]+", sent))
        found += [f"{letter}:{n}" for n in names if n in words or n in sent.replace(" ", "_")]
        found += [f"{letter}:{d}" for d in re.findall(r"\d", filled(label))]
    failures += _case("(c) no filled prompt has a digit or a roster figure's name", not found,
                      f"found {found}" if found else f"{len(outline)} prompts, {len(names)} names")
    exact = all(filled(label).count(label) == 1 and request(label)["instructions"] == ""
                and len(request(label)["input_items"]) == 1 for label in outline.values())
    failures += _case("(d) each prompt carries its label once and nothing else", exact)
    unquoted = [letter for letter, label in outline.items()
                if f'concerning "{label}". Each' not in filled(label)]
    failures += _case("(d2) each prompt holds its label verbatim between straight quotes",
                      not unquoted, f"not quoted: {unquoted}" if unquoted else "")
    with tempfile.TemporaryDirectory() as tmp:
        first, _ = write_class_file(tmp, "B", ["a?", "b?", "c?"], "toy")
        try:
            write_class_file(tmp, "B", ["x?", "y?", "z?"], "toy 2")
            refused = False
        except GeneratorRefused:
            refused = True
        kept = class_path(tmp, "B").read_text(encoding="utf-8") == first
        failures += _case("(e) a second write is refused and the file is unchanged",
                          refused and kept, "" if refused else "NOT REFUSED")
        try:
            refuse_any_existing(CLASS_LETTERS, tmp)
            failures += _case("(f) --all refuses before any call if one file exists", False,
                              "NOT REFUSED")
        except GeneratorRefused as error:
            failures += _case("(f) --all refuses before any call if one file exists", True,
                              str(error))
    label = outline["B"]
    source = source_text("B", label, "2026-01-01T00:00:00.000Z")
    sent_sha = hashlib.sha256(request(label)["input_items"][0]["content"].encode("utf-8"))
    failures += _case("(g) source records the label, the UTC time and the sent prompt's SHA",
                      json.dumps(label) in source and "2026-01-01T00:00:00.000Z" in source
                      and sent_sha.hexdigest() in source)
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("letter", nargs="?", choices=CLASS_LETTERS)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if bool(args.letter) == args.all:
        parser.error("give one class letter or --all")
    sys.exit(asyncio.run(main(list(CLASS_LETTERS) if args.all else [args.letter])))
