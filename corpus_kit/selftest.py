"""Unit tests for the recipe kit, on synthetic strings and the committed fetch scripts and
Manifests only: no raw files, no network (the fetch scripts run against a stand-in rsync).

    python -m corpus_kit.selftest

Each check's work runs inside check(): an exception raised there is reported as a FAIL line with
its text, and the remaining checks still run.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from corpus_kit import chunker, source, spans

failures = []
total = 0


def check(label, body):
    """Run body() -> ok or (ok, detail); any exception it raises is a FAIL with its text."""
    global total
    total += 1
    try:
        result = body()
        ok, detail = result if isinstance(result, tuple) else (result, "")
    except Exception as error:  # noqa: BLE001 — a crash in a check is that check's failure
        ok, detail = False, f"raised {type(error).__name__}: {error}"
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"  — {detail}" if detail else ""))
    if not ok:
        failures.append(label)


def raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as error:
        return str(error)
    return None


def test_spans():
    print("\nspans")
    s = "xAyA"
    check("unique: found once", lambda: spans.unique("abc", "b") == 1)
    check("unique: absent raises", lambda: raises(spans.unique, "abc", "z") is not None)
    check("unique: found twice raises", lambda: raises(spans.unique, s, "A") is not None)
    check("unique: respects lo and hi",
          lambda: spans.unique(s, "A", 2) == 3 and spans.unique(s, "A", 0, 2) == 1)
    check("balanced: a nested span closes at the right offset",
          lambda: spans.balanced("(a(b)c)d", 0, "(", ")", 8) == 7)
    check("balanced: an unclosed span raises",
          lambda: raises(spans.balanced, "(a(b)c", 0, "(", ")", 6) is not None)
    check("balanced: limit is honoured",
          lambda: raises(spans.balanced, "(ab)", 0, "(", ")", 3) is not None)
    check("Ledger: rejects an empty span",
          lambda: raises(spans.Ledger("abcdef").add, 2, 2, "x") is not None)

    def overlapping():
        ledger = spans.Ledger("abcdef")
        ledger.add(0, 3, "a")
        ledger.add(2, 5, "b")
        return raises(ledger.check_overlap) is not None
    check("Ledger: rejects overlapping spans", overlapping)
    check("nc: ignores spaces, tabs and newlines", lambda: spans.nc("a b\tc\nd \n") == 4)


def test_source():
    print("\nsource")
    text = "head\n*** START OF X ***\nbody\n*** END OF X ***\ntail"
    check("envelope: found once",
          lambda: source.envelope(text) == (text.index(" ***\n") + 4, text.index("*** END")))
    check("envelope: missing raises", lambda: raises(source.envelope, "no envelope") is not None)
    check("envelope: duplicated raises",
          lambda: raises(source.envelope, text + "\n*** START OF Y ***\n") is not None)

    payload = b"line one\r\nline two\r\n"
    good = hashlib.sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pg1.txt"
        path.write_bytes(payload)
        check("load_pinned: a matching local file loads, CRLF converted",
              lambda: source.load_pinned(path, good, "corpora/x/fetch.sh") == "line one\nline two\n")

        def mismatch():
            error = raises(source.load_pinned, path, "0" * 64, "corpora/x/fetch.sh")
            return error is not None and good in error and "0" * 64 in error, f"{error}"
        check("load_pinned: a mismatched hash raises, naming both", mismatch)

        def missing_names_script():
            missing = Path(tmp) / "absent.txt"
            try:
                source.load_pinned(missing, good, "corpora/x/fetch.sh")
            except FileNotFoundError as error:
                return "sh corpora/x/fetch.sh" in str(error) and not missing.exists(), f"{error}"
            return False, "no FileNotFoundError"
        check("load_pinned: a missing file raises, naming the fetch script to run", missing_names_script)

    def no_network():
        text = Path(source.__file__).read_text()
        found = [word for word in ("urllib", "urlopen", "socket", "http", "requests") if word in text]
        return not found, f"found {found}"
    check("source: the kit has no network code (Decisions K14)", no_network)


FETCH_LINE = re.compile(r"(?m)^for n in ([0-9 ]+); do$")


def fetch_numbers(script):
    match = FETCH_LINE.findall(script.read_text())
    return [int(n) for n in match[0].split()] if len(match) == 1 else None


def test_fetch_scripts():
    print("\nfetch scripts")
    root = Path(__file__).resolve().parents[1]
    scripts = sorted(root.glob("corpora/*/fetch.sh"))
    check("fetch scripts: at least one found", lambda: (bool(scripts), f"{len(scripts)}"))
    for script in scripts:
        figure = script.parent.name
        manifest = root / "corpora" / figure / "manifest.json"

        def matches_manifest():
            provenance = json.loads(manifest.read_text())["source_provenance"]
            pinned = sorted(p["gutenberg_number"] for p in
                            (provenance if isinstance(provenance, list) else [provenance]))
            numbers = fetch_numbers(script)
            return numbers is not None and sorted(numbers) == pinned, f"script {numbers}, manifest {pinned}"
        check(f"{figure}: fetch.sh fetches exactly the Manifest's pinned numbers", matches_manifest)

        def runs_against_stand_in():
            numbers = fetch_numbers(script)
            if not numbers:
                return False, "no numbers"
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                copy = tmp / "corpora" / figure / "fetch.sh"
                copy.parent.mkdir(parents=True)
                copy.write_bytes(script.read_bytes())
                raw = copy.parent / "data" / "raw"
                raw.mkdir(parents=True)
                kept = raw / f"pg{numbers[0]}.txt"
                kept.write_text("kept")
                bin_dir = tmp / "bin"
                bin_dir.mkdir()
                log = tmp / "rsync.log"
                stand_in = bin_dir / "rsync"
                stand_in.write_text('#!/bin/sh\nfor a in "$@"; do last="$a"; done\n'
                                    f'echo "$@" >> "{log}"\necho fetched > "$last"\n')
                stand_in.chmod(0o755)
                env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
                result = subprocess.run(["sh", str(copy)], cwd=tmp, env=env,
                                        capture_output=True, text=True)
                calls = log.read_text().splitlines() if log.exists() else []
                expected = [f"-v gutenberg.pglaf.org::gutenberg-epub/{n}/pg{n}.txt "
                            f"{copy.parent}/data/raw/pg{n}.txt" for n in numbers[1:]]
                ok = (result.returncode == 0 and kept.read_text() == "kept" and calls == expected
                      and all((raw / f"pg{n}.txt").read_text() == "fetched\n" for n in numbers[1:]))
                return ok, f"exit {result.returncode}, calls {calls}, kept {kept.read_text()!r}"
        check(f"{figure}: fetch.sh skips a present file and rsyncs each absent one from pglaf",
              runs_against_stand_in)


def test_chunker():
    print("\nchunker")
    split = chunker.split_section
    check("under maximum: returned unchanged",
          lambda: split("one two three", 5) == ["one two three"])
    text = "One two. Three four.\n\nFive six seven eight."
    check("a paragraph boundary is preferred",
          lambda: (split(text, 5) == ["One two. Three four.", "Five six seven eight."],
                   f"{split(text, 5)}"))
    check("sentence fallback", lambda: split("One two three. Four five six.", 4)
          == ["One two three.", "Four five six."])
    check("semicolon fallback", lambda: split("one two three; four five six", 4)
          == ["one two three;", "four five six"])
    check("no boundary raises", lambda: raises(split, "one two three four five", 2) is not None)
    filler = " ".join(f"a{i}" for i in range(1, 10))
    tail = " ".join(f"b{i}" for i in range(1, 9)) + " b9. C1."
    mr = f"{filler} Mr. Brown {tail}"  # 21 words; the boundary after "Mr." is nearest midpoint
    check("defaults: a cut is allowed after 'Mr.'",
          lambda: (split(mr, 20)[0].endswith("Mr."), f"{split(mr, 20)}"))
    check("abbreviations={'Mr'}: no cut lands after 'Mr.'",
          lambda: (not any(p.endswith("Mr.") for p in split(mr, 20, abbreviations={"Mr"})[:-1]),
                   f"{split(mr, 20, abbreviations={'Mr'})}"))
    initial = f"{filler} E. Brown {tail}"
    check("defaults: a cut is allowed after 'E.'",
          lambda: (split(initial, 20)[0].endswith("E."), f"{split(initial, 20)}"))
    check("initials=True: no cut lands after 'E.'",
          lambda: (not any(p.endswith("E.") for p in split(initial, 20, initials=True)[:-1]),
                   f"{split(initial, 20, initials=True)}"))
    check("end_check: raises naming the chunk id",
          lambda: "c-p1" in (raises(chunker.end_check, [("c-p1", "ends Mr."), ("c-p2", "x")],
                                    frozenset({"Mr"}), True) or ""))

    # Abbreviations behind attached punctuation: the candidate is the trailing letter run.
    def no_cut_after(token, **options):
        text = f"{filler} {token} Brown {tail}"  # 21 words; the boundary after token is nearest midpoint
        pieces = split(text, 20, **options)
        return not any(p.endswith(token) for p in pieces[:-1]), f"{pieces}"
    check("abbreviations={'Mr'}: no cut lands after 'driver—Mr.'",
          lambda: no_cut_after("driver—Mr.", abbreviations={"Mr"}))
    check("abbreviations={'Mr'}: no cut lands after '“Mr.'",
          lambda: no_cut_after("“Mr.", abbreviations={"Mr"}))
    check("abbreviations={'Capt'}: no cut lands after '(Capt.'",
          lambda: no_cut_after("(Capt.", abbreviations={"Capt"}))
    check("initials=True: no cut lands after '“L.'",
          lambda: no_cut_after("“L.", initials=True))
    dash = f"{filler} driver—Mr. Brown {tail}"
    check("defaults: a cut is still allowed after 'driver—Mr.'",
          lambda: (split(dash, 20)[0].endswith("driver—Mr."), f"{split(dash, 20)}"))
    check("end_check: raises on a piece ending 'driver—Mr.' with {'Mr'}",
          lambda: "c-p1" in (raises(chunker.end_check, [("c-p1", "oxen and driver—Mr."),
                                                        ("c-p2", "x")], frozenset({"Mr"}), False) or ""))
    check("end_check: raises on a piece ending '(Capt.' with {'Capt'}",
          lambda: "c-p1" in (raises(chunker.end_check, [("c-p1", "troubling him (Capt."),
                                                        ("c-p2", "x")], frozenset({"Capt"}), False) or ""))
    check("end_check: no raise on a piece ending 'Mrs.' with {'Mr'}",
          lambda: raises(chunker.end_check, [("c-p1", "ends Mrs."), ("c-p2", "x")],
                         frozenset({"Mr"}), False) is None)

    def stats():
        got = chunker.word_stats([{"word_count": n} for n in (5, 1, 3, 2, 4, 10, 7, 6, 9, 8)])
        return got == {"min": 1, "median": 5.5, "p90": 9, "max": 10}, f"{got}"
    check("word_stats: 1..10 gives min 1, median 5.5, p90 9, max 10", stats)

    def serialised():
        payload, sha = chunker.serialise([{"a": "é"}])
        return (payload == '{"a": "é"}\n'
                and sha == hashlib.sha256(payload.encode("utf-8")).hexdigest())
    check("serialise: one JSON line, non-ASCII kept, SHA-256 of its UTF-8", serialised)


def main():
    test_spans()
    test_source()
    test_fetch_scripts()
    test_chunker()
    print("\nSELFTEST", f"PASSED ({total} checks)" if not failures
          else f"FAILED ({len(failures)} of {total} checks)")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
