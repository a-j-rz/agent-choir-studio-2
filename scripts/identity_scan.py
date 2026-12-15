"""Identity scan: refuse identifying strings before they enter the repository (Decisions G1).

The terms live OUTSIDE the repository, one per line, so the guard never names what it guards:
    ~/.config/agent-choir/identity-terms.txt   (or the path in AGENT_CHOIR_IDENTITY_TERMS)
Blank lines and lines starting with '#' are ignored. Matching is case-insensitive, on substrings.

    python3 scripts/identity_scan.py --staged    lines being added in the staged commit (the hook)
    python3 scripts/identity_scan.py --all       every tracked file as it stands
    python3 scripts/identity_scan.py --install   install the pre-commit hook in .git/hooks
    python3 scripts/identity_scan.py --selftest  prove the scan fires and stays quiet, on a temp list

A missing or empty terms file is a failure, never a silent pass: a guard with nothing to look for
is not a guard.

One vendored file is skipped, and only while it is byte for byte the published one (VENDORED): a term
occurs in it by chance, inside longer names. Its path is still scanned, the skip is always printed,
and one changed byte puts it back under the scan. Exit 0 = clean, 1 = a hit or no terms, 2 = usage.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_TERMS = Path.home() / ".config" / "agent-choir" / "identity-terms.txt"
# path -> SHA-256 of the publisher's own file (npm, mermaid 11.17.2, dist/mermaid.min.js)
VENDORED = {
    "frontend/about/lib/mermaid.min.js":
        "581ed7d74bd9048d0e3a91363927d72ef22942d7722546b27f7cc29e35390eb8",
}
HOOK = """#!/bin/sh
# Installed by scripts/identity_scan.py --install. Refuses identifying strings (Decisions G1).
exec python3 scripts/identity_scan.py --staged
"""


def terms_path() -> Path:
    return Path(os.environ.get("AGENT_CHOIR_IDENTITY_TERMS", str(DEFAULT_TERMS))).expanduser()


def load_terms(path: Path) -> list[str]:
    if not path.is_file():
        return []
    lines = (l.strip() for l in path.read_text(encoding="utf-8").splitlines())
    return [l for l in lines if l and not l.startswith("#")]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def hits_in(lines, terms):
    """Yield (location, term) for every term found in (location, text) pairs."""
    lowered = [(t, t.lower()) for t in terms]
    for where, text in lines:
        low = text.lower()
        for term, t in lowered:
            if t in low:
                yield where, term


def is_published(path: str, data: bytes) -> bool:
    """True only for a listed vendored file whose bytes are exactly the published ones."""
    return VENDORED.get(path) == hashlib.sha256(data).hexdigest()


def staged_lines():
    """Added lines in the staged diff, and the staged file names themselves."""
    skipped = []
    for path in git("diff", "--cached", "--name-only", "--diff-filter=d", "--no-renames").splitlines():
        if path in VENDORED:
            blob = subprocess.run(["git", "show", f":{path}"], check=True, capture_output=True).stdout
            if is_published(path, blob):
                print(f"identity scan: contents skipped, the published file: {path}")
                skipped.append(f":(top,exclude){path}")
                yield f"{path} (file name)", path
    current = None
    for line in git("diff", "--cached", "--unified=0", "--no-color", "--", ":/", *skipped).splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
            yield f"{current} (file name)", current
        elif line.startswith("+") and not line.startswith("+++"):
            yield f"{current}", line[1:]


def tracked_lines():
    for name in git("ls-files").splitlines():
        yield f"{name} (file name)", name
        try:
            data = Path(name).read_bytes()
            if is_published(name, data):
                print(f"identity scan: contents skipped, the published file: {name}")
                continue
            text = data.decode("utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            yield f"{name}:{n}", line


def scan(lines, terms) -> int:
    if not terms:
        print(f"identity scan: no terms at {terms_path()} — refusing (a guard with nothing to "
              "look for is not a guard)")
        return 1
    found = list(hits_in(lines, terms))
    for where, term in found:
        print(f"identity scan: '{term}' in {where}")
    if found:
        print(f"identity scan: {len(found)} hit(s) — commit refused")
        return 1
    print(f"identity scan: clean ({len(terms)} terms)")
    return 0


def install() -> int:
    hook = Path(git("rev-parse", "--git-path", "hooks").strip()) / "pre-commit"
    hook.write_text(HOOK, encoding="utf-8")
    hook.chmod(0o755)
    print(f"installed {hook}; terms read from {terms_path()}")
    return 0


def selftest() -> int:
    terms = ["Example Corp", "secretproject"]
    cases = [
        ("a clean line", [("f", "nothing to see here")], 0),
        ("a hit, any case", [("f", "built at EXAMPLE CORP in 2026")], 1),
        ("a hit in a file name", [("notes/secretproject.md (file name)", "notes/secretproject.md")], 1),
    ]
    failed = 0
    for label, lines, want in cases:
        got = 1 if list(hits_in(lines, terms)) else 0
        ok = got == want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
    path, real = next(iter(VENDORED)), VENDORED[next(iter(VENDORED))]
    VENDORED[path] = hashlib.sha256(b"published").hexdigest()
    for label, where, data, want in [
        ("the published file at its own path is skipped", path, b"published", True),
        ("one changed byte and it is scanned", path, b"publisheD", False),
        ("the same bytes at another path are scanned", "elsewhere.js", b"published", False)]:
        ok = is_published(where, data) is want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
    VENDORED[path] = real
    with tempfile.TemporaryDirectory() as d:
        empty = Path(d) / "terms.txt"
        empty.write_text("# only a comment\n\n", encoding="utf-8")
        ok = load_terms(empty) == [] and load_terms(Path(d) / "absent.txt") == []
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  empty or missing terms load as none (and scan refuses)")
    print(f"selftest: {'all passed' if not failed else f'{failed} failed'}")
    return 1 if failed else 0


def main(argv) -> int:
    if len(argv) != 2 or argv[1] not in ("--staged", "--all", "--install", "--selftest"):
        print(__doc__)
        return 2
    mode = argv[1]
    if mode == "--install":
        return install()
    if mode == "--selftest":
        return selftest()
    terms = load_terms(terms_path())
    return scan(staged_lines() if mode == "--staged" else tracked_lines(), terms)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
