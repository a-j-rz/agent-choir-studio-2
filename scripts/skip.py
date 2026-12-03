"""SKIP for the probes' historical cases (8a): one sentinel, one tally, one self-check.

A case that verifies one local historical run, rather than a mechanism, returns Skip(reason)
when that run's files are absent (a fresh clone has no traces/). A SKIP is never a pass: rows
are counted passed, failed and skipped apart, and a probe's exit code depends only on failures.
A mechanism case never skips. check_tally() recounts the SKIPs from the rows themselves, so a
probe whose tally counted a SKIP as anything else fails its own run.
"""

from pathlib import Path


class Skip:
    """A case whose historical run is absent: never a pass."""

    def __init__(self, reason: str):
        self.reason = reason


def absent(*paths: Path) -> "Skip | None":
    """Skip naming every missing run (its folder name), or None when all are present."""
    missing = [p for p in paths if not Path(p).exists()]
    if not missing:
        return None
    names = list(dict.fromkeys(_run_name(p) for p in missing))
    return Skip(f"{', '.join(names)} not in traces/")


def _run_name(path: Path) -> str:
    """The traces/ folder a missing path belongs to: a file inside a run names its run."""
    parts = Path(path).parts
    return parts[parts.index("traces") + 1] if "traces" in parts else Path(path).name


def verdict(where, misses) -> str:
    """PASS, FAIL or SKIP for one case. A failure is a failure, whatever else is true."""
    if misses:
        return "FAIL"
    return "SKIP" if isinstance(where, Skip) else "PASS"


def tally(rows) -> dict[str, int]:
    """Passed, failed and skipped, counted apart. rows: (…, where, misses)."""
    words = [verdict(where, misses) for *_, where, misses in rows]
    return {"passed": words.count("PASS"), "failed": words.count("FAIL"),
            "skipped": words.count("SKIP")}


def check_tally(rows, counts: dict[str, int]) -> list[str]:
    """The tally against the rows themselves: every Skip with no miss counted skipped, every
    miss counted failed, the counts adding up. Empty when it holds."""
    skips = sum(1 for *_, where, misses in rows if isinstance(where, Skip) and not misses)
    fails = sum(1 for *_, _, misses in rows if misses)
    problems = []
    if counts.get("skipped") != skips:
        problems.append(f"the tally counts {counts.get('skipped')} skipped; the rows hold {skips}")
    if counts.get("failed") != fails:
        problems.append(f"the tally counts {counts.get('failed')} failed; the rows hold {fails}")
    if sum(counts.values()) != len(rows):
        problems.append(f"the tally adds to {sum(counts.values())}, not {len(rows)} rows")
    return problems


def closing(n: int, counts: dict[str, int], problems: list[str], tail: str) -> str:
    """The closing line. A tally problem counts as a failure."""
    failed = counts["failed"] + (1 if problems else 0)
    word = ("checks FAILED" if failed else "all checks passed" if not counts["skipped"]
            else "none failed")
    return (f"{n} cases · {counts['passed']} passed · {failed} failed · "
            f"{counts['skipped']} skipped · {word} · {tail}")
