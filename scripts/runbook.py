"""New Figure's steps 9–12 for one figure, in a fixed order; stops at the first failure, naming it.

    python -m scripts.runbook <figure_id> build     # steps 9–10, offline
    python -m scripts.runbook <figure_id> window    # step 11, offline: writes the window, then STOP
    python -m scripts.runbook <figure_id> probe     # step 12, the plan only: prints, calls nothing
    python -m scripts.runbook --selftest            # offline cases on temporary copies

It never fixes, never re-pins, never commits (Decisions O48). Each step calls an existing script
as a subprocess (`sys.executable -m scripts.<name>`) and reads that script's own output and exit
code; nothing they do is re-implemented here. `build` recompiles every built figure, not only
this one, because lineages are shared (O45), and checks the senses map, the bibliography, the
works map and the architecture page after the tree changes.
Its one check of its own, name stems (item 5), has no script: it calls the Oracle's
identity_stems and the BM25 analyser directly.

Exit code: 0 when a stage ends as designed (`window`'s STOP for the owner included), 1 on any
STOP or refusal.

TEST-ONLY switches, set only in the selftest's subprocess environment, never in a real run;
`build` prints a loud line if either is set:
    RUNBOOK_COMPILE_ONLY=<id>   item 3 compiles only <id> (shows why compile-all exists)
    RUNBOOK_SKIP_MAP=1          item 6 skips regenerating the senses map
    RUNBOOK_SKIP_BIB=1          item 6b skips regenerating the bibliography
    RUNBOOK_SKIP_WORKS=1        item 6c skips regenerating the works map
    RUNBOOK_SKIP_BUILT=1        item 6d skips regenerating the architecture page
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

from choir.oracle import identity_stems, load_manifest
from host.cast import load_roster
from retrieval.bm25 import analyse
from scripts.domain_strata import ebooks, rdf_path
from scripts.horizon_coverage_probe import COST_CAP_USD, SAMPLES

REPO = Path(__file__).resolve().parent.parent
HORIZONS = REPO / "horizons"
ROSTER = REPO / "host" / "roster.json"
CORPORA = REPO / "corpora"
GUARD = REPO / "guard.sh"
PACK_CITE_TRACE = "20261202T182944Z-9624"  # the one trace pack_cite_probe --offline reads
# horizon_coverage_probe makes two calls per sample (an answer, then its extraction), SAMPLES
# samples per question; it caps cost (COST_CAP_USD), not the number of calls.
COVERAGE_CALLS_PER_QUESTION = 2 * SAMPLES
GUARD_STOP = "offline stage needs the guard sourced: `source guard.sh`, then re-run"


class Stop(Exception):
    """An item's failure: its message is the STOP line."""


def guard_base_url() -> str:
    """The OPENAI_BASE_URL guard.sh exports, read from the file so the two cannot drift."""
    for line in GUARD.read_text(encoding="utf-8").splitlines():
        if line.startswith("export OPENAI_BASE_URL="):
            return line.split("=", 1)[1].strip()
    raise Stop("guard.sh exports no OPENAI_BASE_URL")


def run(module, *args):
    """One existing script as a subprocess (sys.executable -m scripts.<module>), output captured."""
    return subprocess.run([sys.executable, "-m", f"scripts.{module}", *args], cwd=REPO,
                          capture_output=True, text=True)


def output(proc) -> str:
    """A subprocess's output with torch's platform warning removed."""
    lines = (proc.stdout + proc.stderr).splitlines()
    return "\n".join(ln for ln in lines if "Redirects are currently not supported" not in ln)


def item(n, name, fn, *args):
    """Run one item, print 'n name: ok — detail' or 'n name: STOP: reason'."""
    try:
        detail = fn(*args)
    except Stop as stop:
        print(f"{n} {name}: STOP: {stop}", flush=True)
        raise
    print(f"{n} {name}: ok" + (f" — {detail}" if detail else ""), flush=True)
    return detail


# ---- build's items ----------------------------------------------------------------------------

def check_guard():
    """Item 1: OPENAI_BASE_URL is guard.sh's value and OPENAI_API_KEY is empty."""
    if os.environ.get("OPENAI_BASE_URL") != guard_base_url() or os.environ.get("OPENAI_API_KEY"):
        raise Stop(GUARD_STOP)
    return "OPENAI_BASE_URL is the guard's, OPENAI_API_KEY empty"


def built_figures() -> list[str]:
    """Every figure the roster marks built (load_roster's rule) whose profile exists, roster order."""
    return [f.figure_id for f in load_roster(ROSTER, CORPORA) if f.corpus == "built"
            and (HORIZONS / "profiles" / f"{f.figure_id}.json").is_file()]


def check_built(figure_id) -> str:
    """Item 2: the figure is built (load_roster's rule: roster and manifest agree) and has a
    profile."""
    try:
        roster = {f.figure_id: f for f in load_roster(ROSTER, CORPORA)}
    except ValueError as error:
        raise Stop(f"{error} — New Figure step 6 (corpus commit with the roster flip)")
    if figure_id not in roster or roster[figure_id].corpus != "built":
        raise Stop(f"{figure_id} is not built in host/roster.json — New Figure step 6 "
                   "(token gate, corpus commit, roster flip)")
    if not (HORIZONS / "profiles" / f"{figure_id}.json").is_file():
        raise Stop(f"horizons/profiles/{figure_id}.json does not exist — New Figure step 7 "
                   "(profile)")
    return f"{figure_id} built, manifest and profile present"


def compile_all(figures) -> str:
    """Item 3: compile_horizon for each figure, always in full; compile's refusal passed through."""
    only = os.environ.get("RUNBOOK_COMPILE_ONLY")
    for figure_id in ([only] if only else figures):
        proc = run("compile_horizon", figure_id)
        if proc.returncode != 0:
            raise Stop(f"compile_horizon {figure_id}: {output(proc)}")
    return f"{len([only] if only else figures)} compiled: {', '.join([only] if only else figures)}"


def check_current(figures) -> str:
    """Item 4: compile_horizon --check for each; names every stale figure."""
    stale = [output(proc) for proc in (run("compile_horizon", f, "--check") for f in figures)
             if proc.returncode != 0]
    if stale:
        raise Stop("; ".join(stale))
    return f"{len(figures)} current"


def name_texts():
    """(where, text) for everything the Oracle is sent unredacted: every sense label and summary
    in horizons/lineages/, prompts/oracle.md, and every profile's oracle_epoch."""
    for path in sorted((HORIZONS / "lineages").glob("*.json")):
        for sense in json.loads(path.read_text(encoding="utf-8"))["senses"]:
            yield f"{sense['sense_id']} label", sense["label"]
            yield f"{sense['sense_id']} summary", sense["summary"]
    yield "prompts/oracle.md", (REPO / "prompts" / "oracle.md").read_text(encoding="utf-8")
    for path in sorted((HORIZONS / "profiles").glob("*.json")):
        yield (f"horizons/profiles/{path.name} oracle_epoch",
               json.loads(path.read_text(encoding="utf-8"))["oracle_epoch"])


def check_name_stems() -> str:
    """Item 5: no built figure's name stem (choir.oracle.identity_stems, by the BM25 analyser)
    occurs in any text the Oracle is sent unredacted. oracle.prepare redacts the cast's names from
    what a figure writes, then raises if a name stem survives; sense text is not redacted, so a
    surname that is also a word would make every such request fail (O39's run 9fed; O49)."""
    built = [f.figure_id for f in load_roster(ROSTER, CORPORA) if f.corpus == "built"]
    stems = {fid: identity_stems(load_manifest(fid), fid) for fid in built}
    texts = [(where, {stem for _, stem in analyse(text)}) for where, text in name_texts()]
    hits = [f"{fid}: stem '{stem}' in {where}" for fid in built for where, found in texts
            for stem in sorted(stems[fid] & found)]
    if hits:
        raise Stop("a figure's name stem in text the Oracle is sent unredacted:\n"
                   + "\n".join(hits))
    return f"{len(built)} figures' name stems in none of {len(texts)} texts"


def senses_map() -> str:
    """Item 6: regenerate the senses map, then --check (current) and --selftest (PASSED)."""
    if not os.environ.get("RUNBOOK_SKIP_MAP"):
        proc = run("senses_map")
        if proc.returncode != 0:
            raise Stop(f"senses_map: {output(proc)}")
    proc = run("senses_map", "--check")
    if proc.returncode != 0:
        raise Stop(f"senses_map --check: {output(proc)}")
    proc = run("senses_map", "--selftest")
    if proc.returncode != 0 or "SELFTEST PASSED" not in proc.stdout:
        raise Stop(f"senses_map --selftest: {output(proc).splitlines()[-1]}")
    return "regenerated, current, selftest PASSED"


def bibliography() -> str:
    """Item 6b: regenerate the bibliography, then --check (current); a failure names the first
    differing line, as the senses map's does."""
    if not os.environ.get("RUNBOOK_SKIP_BIB"):
        proc = run("bibliography")
        if proc.returncode != 0:
            raise Stop(f"bibliography: {output(proc)}")
    proc = run("bibliography", "--check")
    if proc.returncode != 0:
        raise Stop(f"bibliography --check: {output(proc)}")
    return "regenerated, current"


def works_map() -> str:
    """Item 6c: regenerate the works map, then --check (current) and --selftest (PASSED)."""
    if not os.environ.get("RUNBOOK_SKIP_WORKS"):
        proc = run("works_map")
        if proc.returncode != 0:
            raise Stop(f"works_map: {output(proc)}")
    proc = run("works_map", "--check")
    if proc.returncode != 0:
        raise Stop(f"works_map --check: {output(proc)}")
    proc = run("works_map", "--selftest")
    if proc.returncode != 0 or "SELFTEST PASSED" not in proc.stdout:
        raise Stop(f"works_map --selftest: {output(proc).splitlines()[-1]}")
    return "regenerated, current, selftest PASSED"


def built_map() -> str:
    """Item 6d: regenerate the architecture page's data and picture, then --check (current) and
    --selftest (PASSED): its counts of figures, concepts and senses change with a new figure."""
    if not os.environ.get("RUNBOOK_SKIP_BUILT"):
        proc = run("built_map")
        if proc.returncode != 0:
            raise Stop(f"built_map: {output(proc)}")
    proc = run("built_map", "--check")
    if proc.returncode != 0:
        raise Stop(f"built_map --check: {output(proc)}")
    proc = run("built_map", "--selftest")
    if proc.returncode != 0 or "SELFTEST PASSED" not in proc.stdout:
        raise Stop(f"built_map --selftest: {output(proc).splitlines()[-1]}")
    return "regenerated, current, selftest PASSED"


def gate() -> str:
    """Item 7: horizon_gate --all, 0 hits and 0 block hits; hits printed as the gate gives them.
    Hits are design-chat work (a sense, a re-term, a spelling; O14, O18), never fixed here.
    The line also sums the gate's per-figure `, N excepted` counts (O54), so an exception shows."""
    proc = run("horizon_gate", "--all")
    if proc.returncode != 0:
        raise Stop("horizon_gate --all — design-chat work (O14, O18), never fixed here:\n"
                   + output(proc))
    figures = proc.stdout.count(" block hits")
    excepted = sum(int(n) for n in re.findall(r", (\d+) excepted$", proc.stdout, re.MULTILINE))
    return f"{figures} figures, 0 hits, 0 block hits, {excepted} excepted"


def pins() -> str:
    """Item 8: choir_probe --offline and pack_cite_probe --offline pass; a failure names O32."""
    for module in ("choir_probe", "pack_cite_probe"):
        proc = run(module, "--offline")
        if proc.returncode != 0:
            fails = [ln for ln in output(proc).splitlines() if ln.startswith("FAIL")]
            raise Stop(f"{module} --offline failed — re-pin in a brief, never here (O32):\n"
                       + "\n".join(fails or output(proc).splitlines()[-5:]))
    return "choir_probe and pack_cite_probe pass"


def compare_head(figure_id) -> str:
    """One compiled file against git HEAD: unchanged, sources_sha256 only, content, or new."""
    rel = f"horizons/compiled/{figure_id}.json"
    head = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=REPO, capture_output=True)
    if head.returncode != 0:
        return "new (not at HEAD)"
    now = (REPO / rel).read_bytes()
    if head.stdout == now:
        return "unchanged"
    old, new = json.loads(head.stdout), json.loads(now)
    keys = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
    return "sources_sha256 only" if keys == {"sources_sha256"} else "content"


def summary(figure_id, figures) -> str:
    """Item 9: each compiled file against git HEAD; the figure's lineages, edges, breach terms."""
    against = "".join(f"\n    {f}: {compare_head(f)}" for f in figures)
    compiled = json.loads((HORIZONS / "compiled" / f"{figure_id}.json").read_text(encoding="utf-8"))
    edges = sum(1 for rec in compiled["lineages"] if rec["available_sense"])
    return (f"{figure_id}: {len(compiled['lineages'])} lineages, {edges} edges, "
            f"{len(compiled['breach_terms'])} breach terms; against HEAD:{against}")


# ---- stages -----------------------------------------------------------------------------------

def build(figure_id) -> int:
    """Items 1–9 (steps 9–10), stopping at the first failure."""
    for switch in ("RUNBOOK_COMPILE_ONLY", "RUNBOOK_SKIP_MAP", "RUNBOOK_SKIP_BIB",
                   "RUNBOOK_SKIP_WORKS", "RUNBOOK_SKIP_BUILT"):
        if os.environ.get(switch):
            print(f"!!! TEST-ONLY SWITCH SET: {switch}={os.environ[switch]} — not a real build",
                  flush=True)
    try:
        item(1, "guard", check_guard)
        item(2, "built", check_built, figure_id)
        figures = built_figures()
        item(3, "compile all", compile_all, figures)
        item(4, "current", check_current, figures)
        item(5, "name stems", check_name_stems)
        item(6, "senses map", senses_map)
        item("6b", "bibliography", bibliography)
        item("6c", "works map", works_map)
        item("6d", "architecture page", built_map)
        item(7, "gate", gate)
        item(8, "pins", pins)
        item(9, "summary", summary, figure_id, figures)
    except Stop:
        return 1
    return 0


def window(figure_id) -> int:
    """Step 11: the guard, item 4's currency, then compile_horizon --window written to
    corpora/<id>/data/window.txt (gitignored); then STOP for the owner."""
    try:
        item(1, "guard", check_guard)
        item(2, "built", check_built, figure_id)
        item(4, "current", check_current, built_figures())
    except Stop:
        return 1
    proc = run("compile_horizon", figure_id, "--window")
    if proc.returncode != 0:
        print(f"STOP: compile_horizon --window: {output(proc)}")
        return 1
    path = CORPORA / figure_id / "data" / "window.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(proc.stdout, encoding="utf-8")
    print(f"wrote {path.relative_to(REPO).as_posix()} · sha256 "
          f"{hashlib.sha256(path.read_bytes()).hexdigest()}")
    print("STOP: window confirmation (step 11) — design chat with the owner")
    return 0


def probe(figure_id) -> int:
    """Step 12's plan, printed; calls nothing: questions from the figure's own LCSH domains (O50).
    Refuses if the figure's questions file exists (E1: generated once, never curated) or if
    OPENAI_API_KEY is set."""
    questions = HORIZONS / "probe_questions" / f"{figure_id}.json"
    refusals = []
    if questions.exists():
        refusals.append(f"{questions.relative_to(REPO).as_posix()} exists — questions are "
                        "generated once, never curated (E1)")
    if os.environ.get("OPENAI_API_KEY"):
        refusals.append("OPENAI_API_KEY is set — the plan must not sit in a live shell")
    if refusals:
        for reason in refusals:
            print(f"REFUSED: {reason}")
        return 1
    numbers = ebooks(figure_id)
    present = sum(rdf_path(figure_id, n).is_file() for n in numbers)
    own = HORIZONS / "probe_questions" / "figures" / figure_id
    gdq = f"python -m scripts.generate_domain_questions --set figures --figure {figure_id}"

    def offline(path):
        return "done" if path.is_file() else "absent: run it now"
    strata_path = own / "strata.json"
    print(f"plan for step 12, {figure_id}: questions from the figure's own domains (O50); "
          "nothing called\n"
          f"  catalogue records present: {present} of {len(numbers)}\n"
          f"  python -m scripts.domain_strata --build --figure {figure_id}   "
          f"# offline; {offline(strata_path)}")
    if not strata_path.is_file():
        n = None
    else:
        n = len(json.loads(strata_path.read_text(encoding="utf-8"))["strata"])
    if n == 0:
        print("  0 strata selected: the probe is not run (as Paul's, strata clause 9); "
              "no live calls")
        return 0
    generation = "?" if n is None else n
    coverage = "?" if n is None else n * COVERAGE_CALLS_PER_QUESTION
    print(f"  {gdq} --split   # offline; {offline(own / 'split.json')}\n"
          f"  {gdq} --all   # {generation} live calls, one per stratum\n"
          f"  {gdq} --assemble   # offline: one question per stratum\n"
          f"  python -m scripts.horizon_coverage_probe {figure_id}   # {coverage} live calls: "
          f"{SAMPLES} samples x 2 calls per question; capped at ${COST_CAP_USD}, not by count")
    if n is None:
        print("  strata not built: counts unknown until --build")
    else:
        print(f"  total live calls: {n + n * COVERAGE_CALLS_PER_QUESTION}")
    print("  run unguarded, in a fresh shell, on the owner's go")
    return 0


# ---- selftest ---------------------------------------------------------------------------------

def _copy(tmp) -> Path:
    """A temporary copy of the working tree, corpora/*/data/ included. Left out: .venv (the
    real interpreter runs the copy) and traces/, all but the one trace pack_cite_probe reads."""
    copy = Path(tmp) / "repo"
    shutil.copytree(REPO, copy, symlinks=True,
                    ignore=shutil.ignore_patterns(".venv", "traces", "__pycache__"))
    shutil.copytree(REPO / "traces" / PACK_CITE_TRACE, copy / "traces" / PACK_CITE_TRACE)
    return copy


def _stage(copy, args, env=None, until=None) -> tuple[int | None, list[str]]:
    """Run the runbook in a copy. With `until` (an item number), stop reading once that item's
    line appears and end the process; the return code is then None."""
    env = {**os.environ, **(env or {})}
    env = {k: v for k, v in env.items() if v is not None}
    proc = subprocess.Popen([sys.executable, "-m", "scripts.runbook", *args], cwd=copy, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            start_new_session=True)
    lines = []
    for line in proc.stdout:
        lines.append(line.rstrip("\n"))
        if until is not None and line.startswith(f"{until} "):
            os.killpg(proc.pid, signal.SIGKILL)  # the runbook and the script it is running
            proc.wait()
            return None, lines
    return proc.wait(), lines


def _tracked(copy) -> dict:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=copy, capture_output=True,
                           check=True).stdout.decode().split("\0")
    return {f: hashlib.sha256((copy / f).read_bytes()).hexdigest()
            for f in files if f and (copy / f).is_file()}


def _line(lines, n) -> str:
    return next((ln for ln in lines if ln.startswith(f"{n} ")), "")


def _loud(lines) -> str:
    return next((ln for ln in lines if ln.startswith("!!! TEST-ONLY SWITCH SET")), "")


def _case(label, ok, lines=()):
    print(f"  {label:<72} {'PASS' if ok else 'FAIL'}")
    for ln in lines:
        print(f"      | {ln}")
    return not ok


def _expected_excepted(copy) -> int:
    """The gate's excepted count for --all, derived rather than hard-coded: the committed
    exceptions whose figure is built in the copy's roster (each excepts exactly one hit, or the
    gate fails)."""
    roster = json.loads((copy / "host" / "roster.json").read_text(encoding="utf-8"))
    built = {f["figure_id"] for f in roster["figures"] if f["corpus"] == "built"}
    path = copy / "horizons" / "gate_exceptions.json"
    if not path.is_file():
        return 0
    entries = json.loads(path.read_text(encoding="utf-8"))["exceptions"]
    return sum(e["figure_id"] in built for e in entries)


def selftest() -> int:
    """Cases (a)–(h), (h2), (h3), (i), (j) and (k), each on its own temporary copy, never on the
    repository."""
    failures = 0
    unset = {"OPENAI_API_KEY": "", "RUNBOOK_COMPILE_ONLY": None, "RUNBOOK_SKIP_MAP": None,
             "RUNBOOK_SKIP_BIB": None, "RUNBOOK_SKIP_WORKS": None, "RUNBOOK_SKIP_BUILT": None}

    print("(a) build on an already-built figure (aristotle) in a clean copy", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        before = _tracked(copy)
        code, lines = _stage(copy, ["aristotle", "build"], unset)
        oks = [_line(lines, n) for n in (1, 2, 3, 4, 5, 6, "6b", "6c", "6d", 7, 8, 9)]
        failures += _case("every item ok", code == 0 and all(": ok" in ln for ln in oks), lines)
        excepted = _expected_excepted(copy)
        failures += _case(f"item 7 shows {excepted} excepted (gate_exceptions.json, O54)",
                          f" {excepted} excepted" in _line(lines, 7), [_line(lines, 7)])
        after = _tracked(copy)
        changed = sorted(f for f in before if before[f] != after.get(f))
        failures += _case("tracked files byte-identical afterwards (idempotent)", not changed,
                          changed[:5])

    print("(b) a term added to a lineage every figure shares", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        path = sorted((copy / "horizons" / "lineages").glob("*.json"))[0]
        lineage = json.loads(path.read_text(encoding="utf-8"))
        lineage["senses"][0]["terms"].append("runbook selftest term")
        path.write_text(json.dumps(lineage, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, lines = _stage(copy, ["aristotle", "build"],
                             {**unset, "RUNBOOK_COMPILE_ONLY": "aristotle"}, until=4)
        four = _line(lines, 4)
        failures += _case("compile-only (test switch, loud line): item 4 STOPs naming another "
                          "figure", bool(_loud(lines)) and "STOP" in four and "STALE: " in four
                          and "STALE: aristotle" not in four, [_loud(lines), four])
        code, lines = _stage(copy, ["aristotle", "build"], unset, until=4)
        failures += _case("compile-all: item 4 passes", ": ok" in _line(lines, 4),
                          [_line(lines, 3)[:160], _line(lines, 4)])

    print("(c) a profile's basis changed, the map not regenerated", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        path = copy / "horizons" / "profiles" / "plato.json"
        profile = json.loads(path.read_text(encoding="utf-8"))
        profile["traditions"][0]["basis"] += " (selftest)"
        path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, lines = _stage(copy, ["aristotle", "build"], {**unset, "RUNBOOK_SKIP_MAP": "1"},
                             until=6)
        six = _line(lines, 6)
        failures += _case("item 6 STOPs, --check STALE (test switch, loud line)",
                          bool(_loud(lines)) and "STOP" in six and "STALE" in six,
                          [_loud(lines), six])

    print("(d) OPENAI_BASE_URL unset", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        code, lines = _stage(copy, ["aristotle", "build"], {**unset, "OPENAI_BASE_URL": None})
        failures += _case("item 1 STOPs, saying to source guard.sh",
                          code == 1 and _line(lines, 1) == f"1 guard: STOP: {GUARD_STOP}", lines)

    print("(e) a figure not built", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        roster_path = copy / "host" / "roster.json"
        roster = json.loads(roster_path.read_text(encoding="utf-8"))
        roster["figures"].append({"figure_id": "selftest_unbuilt", "name": "Selftest",
                                  "handle": "Test", "primary_contribution": "test",
                                  "corpus": "not_built"})
        roster_path.write_text(json.dumps(roster, indent=2, ensure_ascii=False) + "\n",
                               encoding="utf-8")
        code, lines = _stage(copy, ["selftest_unbuilt", "build"], unset)
        two = _line(lines, 2)
        failures += _case("item 2 STOPs naming step 6",
                          code == 1 and "STOP" in two and "step 6" in two, lines)

    print("(f) probe with a questions file present", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        questions = copy / "horizons" / "probe_questions" / "aristotle.json"
        present = questions.is_file()
        code, lines = _stage(copy, ["aristotle", "probe"], unset)
        failures += _case("refuses, naming E1", present and code == 1
                          and any("REFUSED" in ln and "(E1)" in ln for ln in lines), lines)

    print("(g) the old water_mill label restored", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        path = copy / "horizons" / "lineages" / "automation.json"
        lineage = json.loads(path.read_text(encoding="utf-8"))
        sense = next(s for s in lineage["senses"] if s["sense_id"] == "automation.water_mill")
        sense["label"] = "The mill that frees the grinder"
        path.write_text(json.dumps(lineage, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, lines = _stage(copy, ["aristotle", "build"], unset)
        hit = "john_stuart_mill: stem 'mill' in automation.water_mill label"
        failures += _case("item 5 STOPs naming john_stuart_mill, mill, automation.water_mill",
                          "STOP" in _line(lines, 5) and hit in lines,
                          [ln for ln in lines if ln.startswith("5 ") or "stem '" in ln])

    print("(h) probe with no questions file: the plan", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        (copy / "horizons" / "probe_questions" / "aristotle.json").unlink()
        code, lines = _stage(copy, ["aristotle", "probe"], unset)
        commands = ("generate_domain_questions --set figures --figure aristotle --all",
                    "generate_domain_questions --set figures --figure aristotle --assemble",
                    "horizon_coverage_probe aristotle")
        failures += _case("no strata.json: counts unknown, and the three commands", code == 0
                          and "  strata not built: counts unknown until --build" in lines
                          and not any("total live calls" in ln for ln in lines)
                          and all(any(c in ln for ln in lines) for c in commands)
                          and not any("open: question source" in ln for ln in lines),
                          [ln for ln in lines if "Redirects" not in ln])

    for label, count, expect in (("(h2) a toy strata.json with 2 strata", 2,
                                  f"  total live calls: {2 + 2 * COVERAGE_CALLS_PER_QUESTION}"),
                                 ("(h3) a toy strata.json with 0 strata", 0, "not run")):
        print(label, flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            copy = _copy(tmp)
            (copy / "horizons" / "probe_questions" / "aristotle.json").unlink()
            own = copy / "horizons" / "probe_questions" / "figures" / "aristotle"
            own.mkdir(parents=True, exist_ok=True)
            (own / "strata.json").write_text(json.dumps({"strata": [
                {"stratum": f"FIG-aristotle-{i}", "label": f"Toy {i}"} for i in range(1, count + 1)]}))
            code, lines = _stage(copy, ["aristotle", "probe"], unset)
            shown = [ln for ln in lines if "Redirects" not in ln]
            if count:
                ok = (code == 0 and expect in lines
                      and f"--all   # {count} live calls, one per stratum" in "\n".join(lines))
            else:
                ok = (code == 0 and any(expect in ln for ln in lines)
                      and not any("total live calls" in ln or "--all" in ln for ln in lines))
            failures += _case(f"prints {expect.strip()}", ok, shown)

    print("(i) a citation changed, the bibliography not regenerated", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        path = copy / "horizons" / "lineages" / "rising_prices.json"
        lineage = json.loads(path.read_text(encoding="utf-8"))
        lineage["senses"][0]["sources"][0]["citation"] += " (selftest)"
        path.write_text(json.dumps(lineage, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, lines = _stage(copy, ["aristotle", "build"], {**unset, "RUNBOOK_SKIP_BIB": "1"},
                             until=7)
        six_b = _line(lines, "6b")
        failures += _case("item 6b STOPs, --check names the first differing line (test switch)",
                          bool(_loud(lines)) and "STOP" in six_b and "STALE" in six_b
                          and " line " in six_b and "differs" in six_b, [_loud(lines), six_b])

    print("(j) a Manifest's period changed, the works map not regenerated", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        path = copy / "corpora" / "plato" / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["period"] += " (selftest)"
        path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, lines = _stage(copy, ["aristotle", "build"], {**unset, "RUNBOOK_SKIP_WORKS": "1"},
                             until=7)
        six_c = _line(lines, "6c")
        failures += _case("item 6c STOPs, --check STALE (test switch, loud line)",
                          bool(_loud(lines)) and "STOP" in six_c and "STALE" in six_c,
                          [_loud(lines), six_c])

    print("(k) a figure's dossier no longer adopted, the architecture page not regenerated", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy = _copy(tmp)
        path = copy / "dossiers" / "ADOPTED.json"
        adopted = json.loads(path.read_text(encoding="utf-8"))
        del adopted["adopted"]["plato"]
        path.write_text(json.dumps(adopted, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, lines = _stage(copy, ["aristotle", "build"], {**unset, "RUNBOOK_SKIP_BUILT": "1"},
                             until=7)
        six_d = _line(lines, "6d")
        failures += _case("item 6d STOPs, --check says which file is stale (test switch, loud line)",
                          bool(_loud(lines)) and "STOP" in six_d and "data.json is stale" in "\n".join(lines),
                          [_loud(lines), six_d])

    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("figure_id", nargs="?")
    parser.add_argument("stage", nargs="?", choices=["build", "window", "probe"])
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if not (args.figure_id and args.stage):
        parser.error("give <figure_id> build|window|probe, or --selftest")
    sys.exit({"build": build, "window": window, "probe": probe}[args.stage](args.figure_id))


if __name__ == "__main__":
    main()
