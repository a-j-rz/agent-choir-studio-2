"""Replay the deterministic Detective over frozen traces (6f.1). No model calls.

    python -m scripts.detective <trace_dir> [<trace_dir> …] [--out DIR]

For each trace it builds the report (choir.detective.build_report) and writes it to
<out>/<run_id>.detective.json. It then prints a one-screen summary. The default <out> is
traces/detective-replay-<UTC timestamp with microseconds>/.

Read-only over the source. It refuses an --out inside any source trace, and it writes each file
once (it never overwrites). After writing, it hashes the source's events.jsonl again and refuses
if that hash differs from the one the report recorded. Writing detective.json into the run's own
directory is 6f.5, for live runs only.
"""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

from choir import detective
from core.trace import TRACES_DIR


class ReplayRefused(ValueError):
    pass


def default_out() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return TRACES_DIR / f"detective-replay-{stamp}"


def check_out(out: Path, sources: list[Path]) -> Path:
    """Refuse an output directory that is a source trace or inside one."""
    out = out.resolve()
    for source in sources:
        src = source.resolve()
        if out == src or src in out.parents:
            raise ReplayRefused(f"--out {out.name} is inside source trace {src.name}: "
                                "a replay never writes inside the trace it reads")
    return out


def write_replay(out: Path, source: Path, suffix: str, report: dict, data: bytes) -> Path:
    """Write <run_id>.<suffix>.json once, then verify the source's events.jsonl is unchanged."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{report['run']['run_id']}.{suffix}.json"
    with path.open("xb") as f:  # write once
        f.write(data)
    now = detective.sha256_file(source / "events.jsonl")
    if now != report["run"]["events_sha256"]:
        raise ReplayRefused(f"{source.name}: events.jsonl changed during the replay "
                            f"({report['run']['events_sha256'][:12]}… → {now[:12]}…)")
    return path


def summary(report: dict, path: Path) -> str:
    run, level = report["run"], report["run_level"]
    lines = [f"trace {run['run_id']} · {run['topology']} · {run['status']}"
             f" · outcome {run['outcome']} · events {run['events_sha256'][:12]}…",
             f"  hard      {level['hard_findings']}"
             + (f" ({', '.join(level['figures_with_hard'])})" if level["figures_with_hard"] else ""),
             f"  soft      {level['soft']}",
             f"  chains    {level['second_hand_chains']['count']}"
             + "".join(f" · {k} {v}" for k, v in level["second_hand_chains"]["ends"].items())]
    signals = level["signals"]
    lines.append("  signals   " + (" · ".join(f"{k} {v}" for k, v in signals.items()) or "none"))
    questions = [(fid, r["round"], q["concept"]) for fid, rs in report["figures"].items()
                 for r in rs for q in r["questions_sent_to_oracle"]["items"]]
    lines.append(f"  not_a_concept refusals ({detective.LABEL_QUESTION}): {len(questions)}")
    for fid, rnd, concept in questions:
        lines.append(f"    {fid} r{rnd}: {concept[:90]}")
    for t in level["not_taken"]:
        lines.append(f"  not taken {t['figure']} r{t['round']} seat {t['seat']}: {t['status']}"
                     + (f" ({t['failure_class']})" if t["failure_class"] else ""))
    lines.append(f"  written   {path}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        out = check_out(args.out or default_out(), args.trace_dirs)
    except ReplayRefused as error:
        print(f"REFUSED  {error}")
        return 2
    status = 0
    for source in args.trace_dirs:
        try:
            report = detective.build_report(source)
            path = write_replay(out, source, "detective", report, detective.serialise(report))
        except (OSError, ValueError, KeyError) as error:
            print(f"FAIL  {source}: {error!r}")
            status = 1
            continue
        print(summary(report, path))
    return status


if __name__ == "__main__":
    sys.exit(main())
