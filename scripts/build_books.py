"""Build every figure's books on this machine, in one command. Run by a person; it fetches.

    python -m scripts.build_books                        # every built figure, in roster order
    python -m scripts.build_books --figures plato,kant   # some only, by figure id
    python -m scripts.build_books --plan                 # says what it would do, and does nothing
    python -m scripts.build_books --selftest             # offline, on toy books in a temporary folder

The texts are not in the repository, only the recipe for each. For each figure this runs the recipe's
own steps, in order, and re-implements none of them:

    corpora/<figure>/fetch.sh     the pinned sources, by rsync from Project Gutenberg's own host
    corpora/<figure>/acquire.py   checks each against its pin and strips what the edition added
    corpora/<figure>/chunk.py     cuts the rest into passages
    pinned                        the passages' SHA-256 against the one dossiers/<figure>.json names

Then, once the books are there: the embedding model, if it isn't on this machine (scripts.vector_probe
--download); each figure's vector cache (run_deliberation.prepare); and, when every figure is built, the
check a run makes first (run_deliberation.check). No model is called and no key is needed.

A figure whose passages already match is skipped, so it can be run again after a stop. It stops at the
first failure, naming the figure and the step. The sources are fetched one at a time, never again when
present.

The fetch belongs to a person (Decisions K14): the kit still holds no network code, each fetch is the
figure's own fetch.sh, and nothing in the app, the probes or the runbook may name this module. The
selftest reads them all and says if one does.
"""

import argparse
import ast
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Callable

REPO = Path(__file__).resolve().parent.parent
STEPS = ("fetch.sh", "acquire.py", "chunk.py")
TAIL = 12  # lines of a failed step's own output to show


class Stopped(Exception):
    """One step failed: the message names the figure and the step."""


def roster(root: Path = REPO) -> list[str]:
    """Every built figure, in roster order."""
    figures = json.loads((root / "host" / "roster.json").read_text(encoding="utf-8"))["figures"]
    return [f["figure_id"] for f in figures if f["corpus"] == "built"]


def pinned(figure: str, root: Path = REPO) -> str:
    """The SHA-256 its passages must have: the one its dossier was built on."""
    return json.loads((root / "dossiers" / f"{figure}.json").read_text(encoding="utf-8"))["chunks_sha256"]


def passages_hash(figure: str, root: Path = REPO) -> str | None:
    path = root / "corpora" / figure / "data" / "chunks.jsonl"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def is_built(figure: str, root: Path = REPO) -> bool:
    return passages_hash(figure, root) == pinned(figure, root)


def build_one(figure: str, root: Path = REPO) -> None:
    """The figure's own three steps, then its hash. Raises Stopped at the first that fails."""
    for step in STEPS:
        path = f"corpora/{figure}/{step}"
        command = ["sh", path] if step.endswith(".sh") else [sys.executable, path]
        try:
            done = subprocess.run(command, cwd=root, capture_output=True, text=True, errors="replace")
        except OSError as error:
            raise Stopped(f"{figure}: {step}: {error}") from error
        if done.returncode != 0:
            said = "\n".join((done.stdout + done.stderr).strip().splitlines()[-TAIL:])
            raise Stopped(f"{figure}: {step} failed (exit {done.returncode})\n{said}")
    got, want = passages_hash(figure, root), pinned(figure, root)
    if got != want:
        raise Stopped(f"{figure}: hash: its passages are not the pinned ones (SHA-256 {str(got)[:12]}…, pinned "
                      f"{want[:12]}…)")


def books(figures: list[str], root: Path = REPO, say=print) -> None:
    for n, figure in enumerate(figures, 1):
        place = f"{n:>2} of {len(figures)}  {figure:<22}"
        if is_built(figure, root):
            say(f"{place} already built, its passages match: skipped")
            continue
        started = time.perf_counter()
        build_one(figure, root)
        say(f"{place} built, its passages match · {time.perf_counter() - started:.1f} s")


# ---------------------------------------------------------------- what comes after the books

def model_here() -> bool:
    from retrieval import vectors
    try:
        vectors.load_model(local_files_only=True)
    except Exception:  # noqa: BLE001 — whatever is wrong with the copy here, the download settles it
        return False
    return True


def download_model(figure: str) -> None:
    done = subprocess.run([sys.executable, "-m", "scripts.vector_probe", "--download", "--lengths", "--chunks",
                           f"corpora/{figure}/data/chunks.jsonl"], cwd=REPO, capture_output=True, text=True)
    if done.returncode != 0:
        said = "\n".join((done.stdout + done.stderr).strip().splitlines()[-TAIL:])
        raise Stopped(f"the embedding model: vector_probe --download failed (exit {done.returncode})\n{said}")


def prepare(figures: list[str]) -> int:
    from scripts import run_deliberation
    return run_deliberation.prepare(figures)


def check() -> int:
    from scripts import run_deliberation
    return run_deliberation.check()


def after(figures: list[str], everyone: list[str], root: Path = REPO, say=print,
          here: Callable = model_here, download: Callable = download_model, prepare: Callable = prepare,
          check: Callable = check) -> None:
    """The embedding model, the vector caches, and the check a run makes, when all the books are there."""
    started = time.perf_counter()
    if here():
        say("the embedding model is here already")
    else:
        download(figures[0])
        say(f"the embedding model was downloaded · {time.perf_counter() - started:.1f} s")
    started = time.perf_counter()
    if prepare(figures) != 0:
        raise Stopped("the vector caches: run_deliberation --prepare failed")
    say(f"the vector caches are ready · {time.perf_counter() - started:.1f} s")
    missing = [f for f in everyone if not is_built(f, root)]
    if missing:
        say(f"{len(missing)} of {len(everyone)} figures are still to build, so a run can't start yet. "
            "Next: python -m scripts.build_books")
        return
    if set(figures) != set(everyone) and prepare(everyone) != 0:  # built earlier, caches perhaps not
        raise Stopped("the vector caches: run_deliberation --prepare failed")
    if check() != 0:
        raise Stopped("the check a run makes: run_deliberation --check failed")
    say(f"All {len(everyone)} figures are ready. Next: put your OpenAI key in .env, as .env.example shows; then "
        "uvicorn app:app, and open http://127.0.0.1:8000")


def plan(figures: list[str], root: Path = REPO, say=print) -> None:
    for figure in figures:
        say(f"{figure:<22} " + ("already built: skip" if is_built(figure, root) else
                                "sh fetch.sh · acquire.py · chunk.py · compare the hash"))
    say("then: the embedding model if it isn't here · the vector caches · run_deliberation --check once every "
        "figure is built")
    say("plan only: nothing was run or fetched")


def run(figures: list[str] | None = None, planned: bool = False, root: Path = REPO, say=print,
        finish: Callable = after) -> int:
    everyone = roster(root)
    unknown = [f for f in figures or [] if f not in everyone]
    if unknown:
        say(f"refused: not a built figure in the roster: {', '.join(unknown)}")
        return 2
    chosen = [f for f in everyone if figures is None or f in figures]  # roster order, whatever was typed
    if planned:
        plan(chosen, root, say)
        return 0
    to_build = [f for f in chosen if not is_built(f, root)]
    if to_build and shutil.which("rsync") is None:
        say("refused before starting: rsync is not installed, and each figure's fetch.sh needs it")
        return 2
    try:
        books(chosen, root, say)
        finish(chosen, everyone, root, say)
    except Stopped as stopped:
        say(f"STOPPED: {stopped}")
        say("Nothing after it was run. Put it right, then run the same command again: what is built is skipped.")
        return 1
    return 0


# ---------------------------------------------------------------- who may start a fetch

MINE = "build_books"
# What runs by itself, or is run by another: everything but the recipes, this file and the kit's own selftest,
# which runs each fetch.sh against a stand-in rsync.
AUTOMATIC = ("app.py", "core", "host", "choir", "retrieval", "research", "epistemic", "corpus_kit", "scripts")
MAY_NAME_FETCH = {"scripts/build_books.py", "corpus_kit/selftest.py"}


def fetchers(root: Path = REPO) -> list[str]:
    """Every file of the app, the probes, the runbook and the tools that could start a book's fetch: one that
    imports this module, or whose code (not its docstrings) runs it, or a process with a fetch.sh in it."""
    files = [p for name in AUTOMATIC for p in ([root / name] if name.endswith(".py")
                                               else sorted((root / name).rglob("*.py")))]
    out = []
    for path in files:
        where = path.relative_to(root).as_posix()
        if where in MAY_NAME_FETCH or not path.is_file():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr)}
        for n in ast.walk(tree):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                names = [getattr(n, "module", None) or "", *(a.name for a in n.names)]
                if any(MINE in name.split(".") for name in names):
                    out.append(f"{where}:{n.lineno} imports {MINE}")
            elif isinstance(n, ast.Call):
                held = [x.value for x in ast.walk(n) if isinstance(x, ast.Constant) and isinstance(x.value, str)
                        and id(x) not in docs]
                does = ast.unparse(n.func)
                starts = any(w in does for w in ("subprocess", "Popen", "system", "exec", "spawn", "run",
                                                 "import_module", "run_module", "run_path", "__import__"))
                if starts and any("fetch.sh" in s or s.endswith(MINE) or f"scripts.{MINE}" in s for s in held):
                    out.append(f"{where}:{n.lineno} could start a fetch ({does})")
    return out


# ---------------------------------------------------------------- selftest

CHUNK = "import pathlib\np = pathlib.Path('corpora/{f}/data')\n(p / 'chunks.jsonl').write_text({text!r})\n"


def toy(root: Path, figures: list[str]) -> Path:
    """A repository of toy books: each step writes its name to a log, and passages whose hash is pinned."""
    (root / "host").mkdir(parents=True)
    (root / "dossiers").mkdir()
    (root / "host" / "roster.json").write_text(json.dumps(
        {"figures": [{"figure_id": f, "corpus": "built"} for f in figures]
         + [{"figure_id": "unbuilt", "corpus": "not_built"}]}))
    for f in figures:
        (root / "corpora" / f / "data").mkdir(parents=True)
        (root / "corpora" / f / "fetch.sh").write_text(f"echo '{f} fetch.sh' >> log\n")
        (root / "corpora" / f / "acquire.py").write_text(f"open('log', 'a').write('{f} acquire.py\\n')\n")
        (root / "corpora" / f / "chunk.py").write_text(
            f"open('log', 'a').write('{f} chunk.py\\n')\n" + CHUNK.format(f=f, text=f"passages of {f}"))
        sha = hashlib.sha256(f"passages of {f}".encode()).hexdigest()
        (root / "dossiers" / f"{f}.json").write_text(json.dumps({"chunks_sha256": sha}))
    return root


def selftest() -> int:
    failures = 0

    def case(label, ok, lines=()):
        nonlocal failures
        failures += not ok
        print(f"  {label:<78} {'PASS' if ok else 'FAIL'}")
        for line in lines if not ok else ():
            print(f"      | {line}")

    def go(root, figures=None, finish=None, **kw):
        lines, finished = [], []
        code = run(figures, root=root, say=lines.append,
                   finish=finish or (lambda *a: finished.append(a[0])), **kw)
        log = (root / "log").read_text().splitlines() if (root / "log").is_file() else []
        return code, lines, log, finished
    names = ["anna", "bert", "cleo"]
    steps = [f"{f} {s}" for f in names for s in STEPS]
    real_which = shutil.which
    shutil.which = lambda name, *a, **k: "/usr/bin/rsync" if name == "rsync" else real_which(name, *a, **k)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = toy(Path(tmp) / "a", names)
            code, lines, log, finished = go(root, planned=True)
            case("(a) --plan runs nothing and writes nothing", code == 0 and not log and not finished
                 and "nothing was run" in lines[-1] and passages_hash("anna", root) is None, lines)
            code, lines, log, finished = go(root)
            case("(b) every figure, in roster order, its three steps in order", code == 0 and log == steps
                 and finished == [names] and [ln.split()[3] for ln in lines] == names
                 and all(" s" in ln and "match" in ln for ln in lines), lines + log)
            code, lines, log, finished = go(root)
            case("(c) run again: every figure skipped, and said so", code == 0 and log == steps
                 and finished == [names] and all("skipped" in ln for ln in lines), lines)
        with tempfile.TemporaryDirectory() as tmp:
            root = toy(Path(tmp) / "a", names)
            code, lines, log, _ = go(root, ["cleo", "anna"])
            case("(d) --figures: those alone, in roster order", code == 0
                 and log == [f"{f} {s}" for f in ("anna", "cleo") for s in STEPS], log)
            code, lines, log, _ = go(root, ["bert", "nobody"])
            case("(d) … and a name that isn't a built figure is refused before anything",
                 code == 2 and "nobody" in lines[0] and "bert fetch.sh" not in log, lines)
        for step in STEPS:
            with tempfile.TemporaryDirectory() as tmp:
                root = toy(Path(tmp) / "a", names)
                (root / "corpora" / "bert" / step).write_text(
                    "echo broken here; exit 3\n" if step.endswith(".sh") else "raise SystemExit('broken here')\n")
                code, lines, log, finished = go(root)
                said = "\n".join(lines)
                case(f"(e) {step} fails for the second: named, and nothing goes on after it", code == 1
                     and f"STOPPED: bert: {step} failed" in said and "broken here" in said and not finished
                     and not any(ln.startswith("cleo") for ln in log)
                     and len([ln for ln in log if ln.startswith("bert")]) == STEPS.index(step), lines + log)
        with tempfile.TemporaryDirectory() as tmp:
            root = toy(Path(tmp) / "a", names)
            (root / "dossiers" / "bert.json").write_text(json.dumps({"chunks_sha256": "0" * 64}))
            code, lines, log, finished = go(root)
            case("(f) passages that don't match the pin: never called built, and it stops", code == 1
                 and any(ln.startswith("STOPPED: bert: hash") for ln in lines) and not finished
                 and not any("bert" in ln and "built" in ln for ln in lines)
                 and not any(ln.startswith("cleo") for ln in log), lines)
            code, lines, log, _ = go(root)
            case("(f) … nor skipped as built the next time", code == 1 and log.count("bert chunk.py") == 2
                 and not any("bert" in ln and "skipped" in ln for ln in lines), lines)
            shutil.which = lambda name, *a, **k: None
            code, lines, log_2, _ = go(root)
            case("(g) with no rsync it says so before starting", code == 2 and "rsync" in lines[0]
                 and len(lines) == 1 and log_2 == log, lines)
    finally:
        shutil.which = real_which

    def finish(figures, everyone, root, **how):
        lines, did = [], []
        use = {"here": lambda: True, "download": lambda f: did.append(f"download {f}"),
               "prepare": lambda f: did.append(f"prepare {len(f)}") or 0, "check": lambda: did.append("check") or 0}
        try:
            after(figures, everyone, root, lines.append, **{**use, **how})
        except Stopped as stopped:
            lines.append(f"STOPPED: {stopped}")
        return lines, did
    with tempfile.TemporaryDirectory() as tmp:
        root = toy(Path(tmp) / "a", names)
        build_one("anna", root)
        lines, did = finish(["anna"], names, root)
        case("(h) some figures still to build: caches for these, no check, and it says what is next",
             did == ["prepare 1"] and "2 of 3 figures are still to build" in lines[-1]
             and lines[-1].endswith("python -m scripts.build_books"), lines + did)
        build_one("bert", root)
        build_one("cleo", root)
        lines, did = finish(names, names, root, here=lambda: False)
        case("(h) all built, no model here: downloaded, then caches, then the check",
             did == ["download anna", "prepare 3", "check"] and "ready" in lines[-1] and "Next:" in lines[-1],
             lines + did)
        lines, did = finish(["cleo"], names, root)
        case("(h) the last few by name: every cache before the check", did == ["prepare 1", "prepare 3", "check"], did)
        for what in ("prepare", "check"):
            lines, did = finish(names, names, root, **{what: lambda *a: 1})
            case(f"(h) {what} fails: it stops and says which", lines[-1].startswith("STOPPED")
                 and f"--{what}" in lines[-1] and not any("Next:" in ln for ln in lines), lines)
    found = fetchers()
    case("(i) nothing in the app, the probes, the runbook or the tools can start a fetch", not found, found)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "scripts").mkdir()
        caught = []
        for text in ("from scripts import build_books\n", "from scripts.build_books import run\n",
                     "import subprocess\nsubprocess.run(['python', '-m', 'scripts.build_books'])\n",
                     "import os\nos.system('sh corpora/plato/fetch.sh')\n",
                     "run('build_books', '--figures', 'plato')\n",
                     "import importlib\nimportlib.import_module('scripts.build_books')\n"):
            (root / "app.py").write_text(text)
            caught.append(len(fetchers(root)))
        (root / "app.py").write_text('"""Run scripts.build_books, or fetch.sh, by hand."""\nprint("sh fetch.sh")\n')
        case("(i) … and each way of starting one is seen; a sentence about it is not", caught == [1] * 6
             and not fetchers(root), [str(caught), *fetchers(root)])
    with contextlib.redirect_stderr(io.StringIO()):
        done = subprocess.run([sys.executable, "-c", "import scripts.build_books"], cwd=REPO, capture_output=True,
                              env={**os.environ, "PATH": ""}, text=True)
    case("(j) importing it does nothing", done.returncode == 0 and not done.stdout, [done.stderr])
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--figures", metavar="A,B", help="these figures only, by id")
    parser.add_argument("--plan", action="store_true", help="say what it would do, and do nothing")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    sys.stdout.reconfigure(line_buffering=True)
    figures = [f.strip() for f in args.figures.split(",") if f.strip()] if args.figures is not None else None
    if figures == []:
        parser.error("--figures names none")
    return run(figures, args.plan)


if __name__ == "__main__":
    sys.exit(main())
