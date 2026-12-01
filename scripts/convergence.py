"""Replay voice convergence over frozen traces (6f.2). No model calls (the embedder is local).

    python -m scripts.convergence <trace_dir> [<trace_dir> …] [--out DIR]

For each trace it measures convergence (choir.convergence.measure) with the local embedding
model: passages mode, with no query instruction. It writes <out>/<run_id>.convergence.json,
under the same rules as scripts.detective: --out may not be inside a source trace, each file is
written once, and the source's events.jsonl hash is checked again after writing. It then prints
round 1 and the last round: phrasing excess, meaning excess, and the top five shared trigrams.
"""

import argparse
from pathlib import Path
import sys

from choir import convergence, detective
from core.config import EMBEDDING
from retrieval import vectors
from scripts.detective import ReplayRefused, check_out, default_out, write_replay


def local_embedder():
    """The pinned model, every B4 setting asserted; texts embedded exactly as passages are."""
    model, _ = vectors.load_model()

    def embed(texts):
        chunks = [{"chunk_id": f"text-{i}", "locator": "-", "text": t} for i, t in enumerate(texts)]
        return vectors.embed_passages(model, chunks)

    return embed, f"{EMBEDDING.model_id}@{EMBEDDING.revision[:12]} (passages, no instruction)"


def summary(report: dict, path: Path) -> str:
    run = report["run"]
    lines = [f"trace {run['run_id']} · {run['topology']} · events {run['events_sha256'][:12]}…"]
    for name, snap in report["snapshots"].items():
        ph, me = snap["phrasing"], snap["meaning"]
        rounds = sorted({f["round"] for f in snap["figures"].values()})
        lines.append(f"  {name:<10} rounds {rounds} · phrasing answer {ph['answer_mean']} source "
                     f"{ph['source_mean']} ({ph['source_pairs_counted']} pairs) excess "
                     f"{ph['excess']}")
        if me is None:
            lines.append(f"             meaning null: {snap['meaning_null_reason']}")
        else:
            lines.append(f"             meaning position {me['position_mean']} source "
                         f"{me['source_mean']} ({me['source_pairs_counted']} pairs) excess "
                         f"{me['excess']}")
        top = ", ".join(f"\"{t['trigram']}\" {t['figures']}" for t in ph["top_shared"][:5])
        lines.append(f"             shared {top or '-'}")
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
    embed, name = local_embedder()
    status = 0
    for source in args.trace_dirs:
        try:
            report = convergence.measure(source, embed, name)
            path = write_replay(out, source, "convergence", report, detective.serialise(report))
        except (OSError, ValueError, KeyError) as error:
            print(f"FAIL  {source}: {error!r}")
            status = 1
            continue
        print(summary(report, path))
    return status


if __name__ == "__main__":
    sys.exit(main())
