"""Unit tests for the recipe kit, on synthetic strings and the committed fetch scripts and
Manifests only: no raw files, no network (the fetch scripts run against a stand-in rsync).

    python -m corpus_kit.selftest

Each check's work runs inside check(): an exception raised there is reported as a FAIL line with
its text, and the remaining checks still run.
"""

import ast
import hashlib
import inspect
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


def test_guards():
    print("\nguards (spans)")
    S = spans.shingles
    check("shingles: case, punctuation and underscores removed; a non-ASCII letter kept",
          lambda: (S("Alpha, BETA! café", 3) == {"alpha beta café"}, f"{S('Alpha, BETA! café', 3)}"))
    check("shingles: underscores removed (the underscore case)",
          lambda: (S("_alpha_ beta_ gamma", 3) == {"alpha beta gamma"}, f"{S('_alpha_ beta_ gamma', 3)}"))
    check("shingles: n respected (10 words, n=8 gives 3; 2 words, n=3 give none)",
          lambda: len(S(" ".join(f"w{i}" for i in range(10)))) == 3 and S("a b", 3) == set())

    own_a = " ".join(f"o{i}" for i in range(1, 11))
    own_b = " ".join(f"o{i}" for i in range(11, 21))
    run = " ".join(f"r{i}" for i in range(1, 11))
    eight = " ".join(f"r{i}" for i in range(1, 9))

    def leak_source(note_in_unit=True, extra_own=""):
        """ENV + unit: own_a [note] own_b extra + ENV; returns (s, units, regions)."""
        head, tail = "head of envelope words here\n", "\ntail of envelope words here"
        unit = f"{own_a} [{run}] {own_b}{extra_own}"
        s = head + unit + tail
        us, ue = len(head), len(head) + len(unit)
        nx = s.index("[")
        regions = [(0, us, "envelope"), (ue, len(s), "envelope"), (nx, s.index("]") + 1, "note")]
        return s, [(us, ue)], regions

    def clean_passes():
        s, units, regions = leak_source()
        got = spans.leak_guard(s, units, regions, [f"{own_a} {own_b}"])
        return got["leaks"] == [] and got["regions"] == {"envelope": 2, "note": 1}, f"{got}"
    check("leak_guard: a clean source passes", clean_passes)

    def short_run():
        s, units, regions = leak_source()  # 5 envelope words in a body: under 8, no shingle
        error = raises(spans.leak_guard, s, units, regions,
                       [f"{own_a} head of envelope words here {own_b}"])
        return error is None, f"{error}"
    check("leak_guard: fewer than 8 shared words is not a leak", short_run)

    def leak_raises():
        s, units, regions = leak_source()
        error = raises(spans.leak_guard, s, units, regions, [f"{own_a} {eight} {own_b}"])
        return error is not None and "note" in error, f"{error}"
    check("leak_guard: a region's 8-word run left in a body raises", leak_raises)

    def set_aside():
        s, units, regions = leak_source(extra_own=f" {eight}")
        got = spans.leak_guard(s, units, regions, [f"{own_a} {own_b} {eight}"])
        return got["leaks"] == [] and got["set_aside"] == 1, f"{got}"
    check("leak_guard: a run also in own text is set aside, not a leak", set_aside)

    def self_vouching():
        s, units, regions = leak_source()  # the note lies inside the unit's raw range
        got = spans.leak_guard(s, units, regions, [f"{own_a} {eight} {own_b}"], raise_on_leak=False)
        return len(got["leaks"]) == 1 and got["set_aside"] == 0, f"{got}"
    check("leak_guard: a region inside a unit never vouches for itself (the self-vouching case)", self_vouching)

    def underscore_leak():
        head = "_r1_ r2 r3 r4 r5 r6 r7 r8\n"
        s = head + f"{own_a} {own_b}"
        got = spans.leak_guard(s, [(len(head), len(s))], [(0, len(head), "envelope")],
                               [f"{own_a} r1 r2 r3 r4 r5 r6 r7 r8 {own_b}"], raise_on_leak=False)
        return len(got["leaks"]) == 1, f"{got}"
    check("leak_guard: an italic run is a leak when kept plain (the underscore case)", underscore_leak)

    star = re.compile(r"\*{1,2}")

    def site(s, strips, regions, shapes=None):
        ledger = spans.Ledger(s)
        ledger.add(0, 4, "envelope")
        for x, y, cat in strips:
            ledger.add(x, y, cat)
        ledger.check_overlap()
        clean = spans.complement(s, ledger, 0, len(s))[0]
        return spans.site_exact(s, ledger, regions, clean, shapes=shapes)

    s1 = "ENV one two three *four five six seven"
    x1 = s1.index("*")

    def exact():
        got = site(s1, [(x1, x1 + 1, "asterisk")], [(x1, x1 + 1, "asterisk")], {"asterisk": star})
        return got == {"asterisk": 1}, f"{got}"
    check("site_exact: an exact strip passes (envelope skipped)", exact)

    def too_long():
        error = raises(site, s1, [(x1, x1 + 2, "asterisk")], [(x1, x1 + 1, "asterisk")], {"asterisk": star})
        return (error is not None and "not exactly its region" in error
                and "did not survive" in error), f"{error}"
    check("site_exact: a strip one character too long raises, and its side words fail (the too-long case)",
          too_long)
    s2 = "ENV one two three **four five six"
    x2 = s2.index("*")

    def too_short():
        error = raises(site, s2, [(x2, x2 + 1, "asterisk")], [(x2, x2 + 2, "asterisk")], {"asterisk": star})
        return error is not None and "not exactly its region" in error, f"{error}"
    check("site_exact: a strip one character too short raises (the too-short case)", too_short)

    def count_differs():
        error = raises(site, s2, [(x2, x2 + 2, "asterisk")],
                       [(x2, x2 + 2, "asterisk"), (s2.index("five"), s2.index("five") + 4, "asterisk")])
        return error is not None and "1 strips, 2 regions" in error, f"{error}"
    check("site_exact: a strip count unequal to its regions raises", count_differs)

    def shape_fails():
        x = s1.index("four")
        error = raises(site, s1, [(x, x + 4, "asterisk")], [(x, x + 4, "asterisk")], {"asterisk": star})
        return error is not None and "does not match its shape" in error, f"{error}"
    check("site_exact: a mark that fails its shape raises", shape_fails)

    def join_through_complement():
        s = "alpha[X]beta gamma"
        ledger = spans.Ledger(s)
        ledger.add(5, 8, "mark")
        text, seams, joins = spans.complement(s, ledger, 0, len(s))
        spans.join_guard(text, seams, s)
        return text == "alpha beta gamma" and seams == [(6, 8)] and len(joins) == 1, f"{text!r} {seams} {joins}"
    check("complement: a strip between two words gets one space; join_guard passes it", join_through_complement)

    def nothing_added():
        s = "alpha [X] beta"
        ledger = spans.Ledger(s)
        ledger.add(6, 9, "mark")
        text, seams, joins = spans.complement(s, ledger, 0, len(s))
        return text == "alpha  beta" and joins == [], f"{text!r} {joins}"
    check("complement: nothing added where no word characters meet", nothing_added)

    def crossing():
        s = "alpha [X] beta"
        ledger = spans.Ledger(s)
        ledger.add(6, 9, "mark")
        return raises(spans.complement, s, ledger, 7, len(s)) is not None
    check("complement: a strip crossing the range raises", crossing)
    check("join_guard: a hand-built seam with word characters on both sides raises",
          lambda: "LF 1" in (raises(spans.join_guard, "alphabeta", [(5, 8)], "alpha[X]beta") or ""))
    check("join_guard: a seam with a space passes", lambda: raises(spans.join_guard, "alpha beta", [(6, 8)]) is None)

    def guard_independent():
        tree = ast.parse(inspect.getsource(spans.join_guard))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        return "complement" not in names, f"{sorted(names)}"
    check("join_guard: does not call complement", guard_independent)

    numeric = ("u1", 3, "1 2 3 4\nfive")
    plain = ("u1", 5, "plain words here only")
    check("numeric_guard: an unlisted numeric paragraph raises",
          lambda: "u1 LF 3" in (raises(spans.numeric_guard, [numeric, plain]) or ""))
    check("numeric_guard: a listed one passes, flattened",
          lambda: spans.numeric_guard([numeric, plain], [("u1", "1 2 3 4 five", "a table")]) == [numeric])
    check("numeric_guard: currency and measure marks count",
          lambda: len(spans.numeric_guard([("u2", 1, "£ 5 s. d. word")], [("u2", "£ 5 s. d. word", "x")])) == 1)
    check("numeric_guard: a stale entry raises (the stale case)",
          lambda: "match no numeric paragraph" in (raises(spans.numeric_guard, [plain],
                                                          [("u1", "9 9 9", "gone")]) or ""))
    check("numeric_guard: exactly `share` of the tokens is numeric, \"at least\" (the share boundary case)",
          lambda: "u3 LF 1" in (raises(spans.numeric_guard, [("u3", 1, "1 2 3 a b")]) or ""))

    def later_body_leak():
        s, units, regions = leak_source()
        half = len(s) // 2  # two units; the leak is kept in the second body only
        two = [(units[0][0], half), (half, units[0][1])]
        error = raises(spans.leak_guard, s, two, regions, [own_a, f"{own_b} {eight}"])
        return error is not None and "note" in error, f"{error}"
    check("leak_guard: a leak kept in a later unit's body raises (the later-body case)", later_body_leak)
    check("join_guard: a word join at a later seam raises (the later-seam case)",
          lambda: "raw offset 20" in (raises(spans.join_guard, "alpha beta gammadelta", [(6, 8), (16, 20)]) or ""))
    # VERIFY round 2's mutations W1, W2, W6, W8, W9: each case fails under that exact edit.
    def crossing_end():
        s = "alpha [X] beta"
        ledger = spans.Ledger(s)
        ledger.add(6, 9, "mark")
        return raises(spans.complement, s, ledger, 0, 7) is not None
    check("complement: a strip crossing the range end raises (the crossing-end case)", crossing_end)
    check("numeric_guard: exactly `min_tokens` tokens, all numeric, raises (the min-tokens boundary case)",
          lambda: "u4 LF 1" in (raises(spans.numeric_guard, [("u4", 1, "1 2 3")]) or ""))

    def joined_run():
        left, right = "o1 o2 o3 o4", "o5 o6 o7 o8"
        s = f"{left} [o1 o2 o3 o4 o5 o6 o7 o8] {right}"
        x, y = s.index("["), s.index("]") + 1
        got = spans.leak_guard(s, [(0, len(s))], [(x, y, "note")], [f"{left} {right}"], raise_on_leak=False)
        return len(got["leaks"]) == 1 and got["set_aside"] == 0, f"{got}"
    check("leak_guard: a run made only by joining own pieces across a region is not own (the joined-run case)",
          joined_run)

    def punctuation_join():
        s = "alpha[X], beta"
        ledger = spans.Ledger(s)
        ledger.add(5, 8, "mark")
        text, _, joins = spans.complement(s, ledger, 0, len(s))
        return text == "alpha, beta" and joins == [], f"{text!r} {joins}"
    check("complement: no space where a word meets punctuation (the punctuation-join case)", punctuation_join)

    def long_left():
        s = "ENV zero one two three *four five six seven"
        x = s.index("*")
        got = site(s, [(x, x + 1, "asterisk")], [(x, x + 1, "asterisk")], {"asterisk": star})
        return got == {"asterisk": 1}, f"{got}"
    check("site_exact: the left side words are the ones adjacent to the region (the long-left case)", long_left)
    check("numeric_guard: an entry for a unit not given is not stale",
          lambda: spans.numeric_guard([plain], [("u9", "9 9 9", "elsewhere")]) == [])


SECT = re.compile(r"Sect\. \d+\.")
TITLE = "Book One. Of Innate Notions in the Mind Generally."
TITLE_TEXT = f"{TITLE}\nAlpha beta gamma. Delta epsilon."
MARKER_TEXT = "Intro words one two three.\nSect. 4. Alpha beta gamma delta epsilon zeta eta theta iota. Kappa lambda."
LONG_TEXT = "Sect. 5. Alpha beta gamma delta; epsilon zeta eta theta; iota kappa lambda mu. Nu xi."
SHORT_TEXT = "Aaa note.\n\nP1 a b c d.\n\nOf Truth.\n\nP3 e f g h i j k."
SHORTS = frozenset({"Aaa note.", "Of Truth."})


def test_protected():
    print("\nchunker: protected zones")
    split, P = chunker.split_section, chunker.Protected
    titled = P(lines=frozenset({TITLE}))

    def title_case():
        pieces = split(TITLE_TEXT, 12, protected=titled)
        return pieces == [f"{TITLE}\nAlpha beta gamma.", "Delta epsilon."], f"{pieces}"
    check("protected line: no cut inside or after it (the protected-line case)", title_case)
    check("title_check: passes on the protected-line split",
          lambda: chunker.title_check("t1", TITLE_TEXT, split(TITLE_TEXT, 12, protected=titled), titled, 12) is None)
    marked = P(marker=SECT)

    def marker_case():
        pieces = split(MARKER_TEXT, 17, protected=marked)
        return pieces == ["Intro words one two three.", MARKER_TEXT.split("\n")[1]], f"{pieces}"
    check("marker: its first sentence is never cut", marker_case)

    def long_case():
        pieces = split(LONG_TEXT, 8, protected=marked)
        return pieces == ["Sect. 5. Alpha beta gamma delta;", "epsilon zeta eta theta; iota kappa lambda mu.",
                          "Nu xi."], f"{pieces}"
    check("marker: a long first sentence is cut only at its semicolons (the long-first-sentence case)", long_case)
    check("title_check: passes on the marker splits",
          lambda: chunker.title_check("m1", MARKER_TEXT, split(MARKER_TEXT, 17, protected=marked), marked, 17) is None
          and chunker.title_check("m2", LONG_TEXT, split(LONG_TEXT, 8, protected=marked), marked, 8) is None)
    shorted = P(shorts=SHORTS)

    def short_case():
        pieces = split(SHORT_TEXT, 10, protected=shorted)
        return pieces == ["Aaa note.\n\nP1 a b c d.", "Of Truth.\n\nP3 e f g h i j k."], f"{pieces}"
    check("short zone: no cut at its end (the short-zone case)", short_case)
    check("title_check: passes on the short-zone split",
          lambda: chunker.title_check("s1", SHORT_TEXT, split(SHORT_TEXT, 10, protected=shorted), shorted, 10) is None)

    def empty_equals_none():
        filler = " ".join(f"a{i}" for i in range(1, 10))
        tail = " ".join(f"b{i}" for i in range(1, 9)) + " b9. C1."
        cases = [("one two three", 5, {}), ("One two. Three four.\n\nFive six seven eight.", 5, {}),
                 ("One two three. Four five six.", 4, {}), ("one two three; four five six", 4, {}),
                 ("one two three four five", 2, {})]
        for token, options in (("Mr.", {}), ("Mr.", {"abbreviations": {"Mr"}}), ("E.", {}),
                               ("E.", {"initials": True}), ("driver—Mr.", {"abbreviations": {"Mr"}}),
                               ("“Mr.", {"abbreviations": {"Mr"}}), ("(Capt.", {"abbreviations": {"Capt"}}),
                               ("“L.", {"initials": True}), ("driver—Mr.", {})):
            cases.append((f"{filler} {token} Brown {tail}", 20, options))
        for text, maximum, options in cases:
            def run(protected):
                try:
                    return split(text, maximum, protected=protected, **options)
                except ValueError:
                    return "raised"
            if run(None) != run(P()):
                return False, f"differs on {text[:30]!r}: {run(None)} / {run(P())}"
        return True, f"{len(cases)} cases"
    check("Protected() gives the same pieces as None on every chunker case", empty_equals_none)

    def faults():
        tc = chunker.title_check
        out = {}
        out["once"] = raises(tc, "f1", SHORT_TEXT + "\n\nOf Truth.", [SHORT_TEXT + "\n\nOf Truth."], shorted, 99)
        out["reproduce"] = raises(tc, "f2", SHORT_TEXT, ["Aaa note.\n\nP1 a b c", "Of Truth.\n\nP3 e f g h i j k."],
                                  shorted, 10)
        out["short end"] = raises(tc, "f3", SHORT_TEXT, ["Aaa note.\n\nP1 a b c d.\n\nOf Truth.",
                                                         "P3 e f g h i j k."], shorted, 10)
        out["title end"] = raises(tc, "f4", TITLE_TEXT, [TITLE, "Alpha beta gamma. Delta epsilon."], titled, 12)
        out["title words"] = raises(tc, "f4", TITLE_TEXT, ["Book One.", TITLE_TEXT[10:]],
                                    P(lines=frozenset({TITLE})), 12)
        first, rest = MARKER_TEXT.split("\n")
        opened = f"{first}\n\n{rest}"  # the marker opens its paragraph, as step 5 reads it
        out["bare marker"] = raises(tc, "f5", opened, [f"{first}\n\nSect. 4.", rest[9:]], marked, 17)
        out["first sentence"] = raises(tc, "f5", opened, [f"{first}\n\nSect. 4. Alpha beta gamma",
                                                          rest[26:]], marked, 17)
        expected = {"once": "f1: chunk 0", "reproduce": "f2: chunk 2", "short end": "f3: chunk 1",
                    "title end": "f4: chunk 1", "title words": "f4: chunk 1", "bare marker": "f5: chunk 1",
                    "first sentence": "f5: chunk 1"}
        bad = {k: v for k, v in out.items() if v is None or not v.startswith(expected[k])}
        return not bad, f"{bad}" if bad else f"{len(out)} faults raised"
    check("title_check: raises on each fault built by hand (once, reproduce, short end, title end, marker)", faults)

    def mid_paragraph_marker():
        first, rest = MARKER_TEXT.split("\n")  # the marker opens a line inside a paragraph
        bare = raises(chunker.title_check, "f6", MARKER_TEXT, [f"{first}\nSect. 4.", rest[9:]], marked, 17)
        inside = raises(chunker.title_check, "f6", MARKER_TEXT, [f"{first}\nSect. 4. Alpha beta gamma",
                                                                 rest[26:]], marked, 17)
        ok = all(e is not None and e.startswith("f6: chunk 1") for e in (bare, inside))
        return ok, f"bare: {bare}; inside: {inside}"
    check("title_check: raises on a marker opening a line mid-paragraph, bare or cut inside its first "
          "sentence (the mid-paragraph marker case)", mid_paragraph_marker)

    # VERIFY round 1, F2: a marker's first sentence wrapped onto a second line of its paragraph.
    wrapped = P(marker=SECT, shorts=frozenset({"Short one."}))
    wrapped_text = "Short one.\n\nSect. 4. Alpha\nbeta; gamma delta."
    elsewhere = "Lead; more words here now\nSect. 4. Alpha\nbeta; gamma delta."

    def wrapped_splitter():
        verify = raises(split, wrapped_text, 6, protected=wrapped)  # its only cut lies in the zone
        pieces = split(elsewhere, 10, protected=marked)
        ok = verify is not None and pieces == ["Lead;", "more words here now\nSect. 4. Alpha\nbeta; gamma delta."]
        return ok, f"VERIFY's example: {verify}; elsewhere: {pieces}"
    check("wrapped marker zone: the splitter never cuts inside it (the wrapped case, splitter)", wrapped_splitter)
    check("wrapped marker zone: title_check raises on VERIFY's cut (the wrapped case, title_check)",
          lambda: (raises(chunker.title_check, "w3", wrapped_text, ["Short one.\n\nSect. 4. Alpha\nbeta;",
                                                                    "gamma delta."], wrapped, 6) or "").startswith(
              "w3: chunk 1"))

    # VERIFY round 1, F3: a title with irregular internal whitespace.
    spaced = P(lines=frozenset({"12. Of  Ideas."}))
    spaced_text = "Prior words here.\n\n12. Of  Ideas.\nBody one two. Body three."
    check("title_check: a piece ending on a title with a double space raises (the spaced-title case)",
          lambda: (raises(chunker.title_check, "t3", spaced_text, ["Prior words here.\n\n12. Of  Ideas.",
                                                                   "Body one two. Body three."], spaced, 99)
                   or "").startswith("t3: chunk 1"))

    # VERIFY round 2's mutations W3, W7.
    repeated = "T1.\nBody alpha.\nT1.\nmore body."  # opens its paragraph once; the second is mid-paragraph
    check("title_check: a protected line opening its paragraph once, repeated mid-paragraph, passes "
          "(the mid-paragraph repeat case)",
          lambda: raises(chunker.title_check, "r1", repeated, [repeated], P(lines=frozenset({"T1."})), 99) is None)
    check("title_check: a piece cut inside a word raises (the inside-word case)",
          lambda: (raises(chunker.title_check, "r2", "alpha beta", ["alp", "ha beta"], P(), 99) or "").startswith(
              "r2: chunk 1"))

    def independent():
        tree = ast.parse(inspect.getsource(chunker.title_check))
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
               {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        splitter = {"split_section", "_split_protected", "_protected_zone", "_first_sentence_end",
                    "_short_zones", "_in_short", "_abbreviation_boundary", "abbreviation_candidate",
                    "SENTENCE", "INITIALS", "CANDIDATE", "words", "TITLE_EXCLUSION", "MARKER_EXCLUSION",
                    "LONG_FIRST_SEMICOLONS", "SHORT_EXCLUSION"}
        return not used & splitter, f"uses {sorted(used & splitter)}"
    check("title_check: names nothing the protected splitter defines or uses for its zones (independence)",
          independent)


def main():
    test_spans()
    test_source()
    test_fetch_scripts()
    test_chunker()
    test_guards()
    test_protected()
    print("\nSELFTEST", f"PASSED ({total} checks)" if not failures
          else f"FAILED ({len(failures)} of {total} checks)")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
