"""A static guard (8a): nothing awaits or yields inside a `finally`.

    python -m scripts.finally_guard [--root DIR]

Phase 1's rule: on a cancelled path, nothing that awaits may run in a `finally` (the client may
be gone and the task cancelled; only synchronous writes). This parses, with ast, every .py under
core/, choir/, host/, research/, retrieval/ and epistemic/, plus app.py, and fails naming file and
line for any `finally` body (of a Try or a TryStar) that contains an Await, AsyncFor, AsyncWith,
Yield or YieldFrom, at any depth. Exit 0: none. Exit 1: each one found, listed.
"""

import argparse
import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("core", "choir", "host", "research", "retrieval", "epistemic")
FILES = ("app.py",)
FORBIDDEN = (ast.Await, ast.AsyncFor, ast.AsyncWith, ast.Yield, ast.YieldFrom)
TRIES = tuple(t for t in (ast.Try, getattr(ast, "TryStar", None)) if t is not None)


def sources(root: Path) -> list[Path]:
    out = [p for pkg in PACKAGES for p in sorted((root / pkg).rglob("*.py"))]
    return out + [root / f for f in FILES if (root / f).is_file()]


def violations(root: Path = ROOT) -> list[tuple[str, int, str]]:
    """(file relative to root, line, node name) for each forbidden node in a finally body."""
    found = []
    for path in sources(root):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, TRIES):
                continue
            for stmt in node.finalbody:
                for inner in ast.walk(stmt):
                    if isinstance(inner, FORBIDDEN):
                        found.append((str(path.relative_to(root)), inner.lineno,
                                      type(inner).__name__))
    return sorted(set(found))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    found = violations(args.root)
    for file, line, name in found:
        print(f"{file}:{line}: {name} inside a finally")
    print(f"finally guard: {len(sources(args.root))} files · "
          f"{'clean' if not found else f'{len(found)} violation(s)'}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
