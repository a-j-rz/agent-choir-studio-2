"""A probe's precondition on the built corpora (8a). Real chunks only: never a fake in their place.

    require_chunks([path, …])   # returns, or prints one line and exits 2

A probe that reads corpora/<figure_id>/data/chunks.jsonl calls this at start-up. If any file it
needs is missing (a fresh clone has no corpora data: the texts are never in the repository), it
prints exactly one line and exits with code 2: not 0 (nothing passed) and not 1 (nothing failed;
the probe could not run). With every file present it returns and the probe runs as before.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
LINE = ("REQUIRES built corpora: missing {paths}; build them from the recipe "
        "(corpora/<figure_id>/acquire.py, chunk.py)")


def chunks_path(figure_id: str) -> Path:
    return ROOT / "corpora" / figure_id / "data" / "chunks.jsonl"


def require_chunks(paths) -> None:
    missing = [Path(p) for p in paths if not Path(p).is_file()]
    if not missing:
        return
    shown = []
    for p in missing:
        try:
            shown.append(str(p.resolve().relative_to(ROOT)))
        except ValueError:
            shown.append(str(p))
    print(LINE.format(paths=", ".join(shown)), flush=True)
    sys.exit(2)
