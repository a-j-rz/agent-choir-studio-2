"""Where an offline probe's runs go, and how long it waits before a retry: one place for both.

    sys.exit(offline(main, keep=args.keep))     # main() returns the probe's exit code
    run_folder(run_id)                          # a run made just now, else one kept in traces/
    may_open(folders)                           # real folders of traces/, without those that may hold a document

Runs made inside offline() are written to a temporary folder, never to traces/, which then holds
only real runs. The folder is removed when every case passes. When one fails it is kept and its path
printed, because the trace is the point; --keep keeps it anyway. Live modes never come through here.

The same wrapper sets core.llm's waits before a retry to nothing. The trace still records the wait a
real run would have made, and config and its snapshot are untouched.
"""

import argparse
import asyncio
import contextlib
import inspect
from pathlib import Path
import re
import shutil
import tempfile

import choir.deliberation
import core.llm
from core.trace import TRACES_DIR, RunTrace
import scripts.run_deliberation

# The modules that read back a run the probe has just made. Both are imported here, above, so that
# none can be imported later and find the folder already changed.
READERS = (choir.deliberation, scripts.run_deliberation)


def root() -> Path:
    """Where a new run is written now: traces/, or the folder into() has set."""
    return RunTrace.__init__.__defaults__[0]


def run_folder(run_id: str) -> Path:
    """The folder of a run made just now, or of one kept in traces/."""
    made = root() / run_id
    return made if made.is_dir() else TRACES_DIR / run_id


# A run with a document holds somebody's own text (V2.1). Which runs have one can't be told without opening them, so
# every folder from when a run could first take one is left out, by the time in its name, but for the one whose
# document is invented.
DOCUMENTS_FROM, INVENTED = "20261229T155600Z", {"20261229T163203Z-9ebe85c0"}


def may_open(folders) -> list[Path]:
    """These folders of traces/ without the ones left out, unopened; says how many those were."""
    folders = list(folders)
    begun = {d: re.search(r"\d{8}T\d{6}", d.name) for d in folders}
    kept = [d for d in folders if d.name in INVENTED or not begun[d] or begun[d][0] < DOCUMENTS_FROM[:15]]
    print(f"traces/: {len(folders) - len(kept)} folder(s) from when a run could take a document, left out unopened")
    return kept


async def no_wait(_seconds: float) -> None:
    await asyncio.sleep(0)


@contextlib.contextmanager
def into(folder: Path):
    """Every run begun inside is written to `folder`, and no retry is waited for."""
    kept = RunTrace.__init__.__defaults__, [m.TRACES_DIR for m in READERS], core.llm.pause_for
    RunTrace.__init__.__defaults__ = (folder,)  # its default was bound when the class was made
    for module in READERS:
        module.TRACES_DIR = folder
    core.llm.pause_for = no_wait
    try:
        yield folder
    finally:
        RunTrace.__init__.__defaults__, core.llm.pause_for = kept[0], kept[2]
        for module, was in zip(READERS, kept[1]):
            module.TRACES_DIR = was


def offline(main, keep: bool = False) -> int:
    """Run main() (plain or async) with its runs in a temporary folder; its exit code."""
    folder = Path(tempfile.mkdtemp(prefix="choir-probe-")) / "traces"
    folder.mkdir()
    passed = False
    try:
        with into(folder):
            code = main()
            if inspect.isawaitable(code):
                code = asyncio.run(code)
        passed = not code
        return code or 0
    finally:  # a crash keeps the folder too
        made = sum(1 for d in folder.iterdir() if d.is_dir())
        if passed and not keep:
            shutil.rmtree(folder.parent)
        elif made:
            print(f"{made} run(s) kept in {folder}")
        else:
            shutil.rmtree(folder.parent)


def add_keep(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--keep", action="store_true",
                        help="keep the temporary folder of offline runs even when every case passes")
