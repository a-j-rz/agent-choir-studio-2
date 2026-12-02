"""7b.1 stage 2: re-run the five 7a stage-2 source questions as full deliberations, once each.

    python -m scripts.pack_batch_7b1      # live: five runs, --auto, each never re-run

Each run is scripts.run_deliberation's live run, unattended (--auto), on the source run's
original_question verbatim. Budget across the batch: OpenAI at most $5.00 and Exa at most $0.15
(estimated from the trace); crossing a ceiling stops the batch before the next run. An Exa 401
or 402 stops it. Nothing is retried. The pairs (source run → new run) are written to
traces/pack_7b1/batch.json for scripts.compare_7b1, which reads run folders only.
"""

import asyncio
import json
import sys

from core.config import EXA_PRICE_PER_REQUEST_USD
from core.trace import TRACES_DIR
from scripts.run_deliberation import check, live

SOURCES = ["20261130T150207Z-0fe6", "20261130T133204Z-61cb", "20261130T132027Z-6ad3",
           "20261130T121150Z-329f", "20261130T102223Z-b517"]
OPENAI_CEILING_USD = 5.00
EXA_CEILING_USD = 0.15
OUT = TRACES_DIR / "pack_7b1"


def events_of(run_dir):
    return [json.loads(x) for x in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def original_question(run_id: str) -> str:
    return next(e["payload"]["original_question"] for e in events_of(TRACES_DIR / run_id)
                if e["type"] == "host_decision_record")


def run_dirs() -> set[str]:
    return {d.name for d in TRACES_DIR.iterdir() if d.is_dir() and (d / "events.jsonl").is_file()}


async def main() -> int:
    if check() != 0:
        print("pre-flight failed: no run started (0 model calls)")
        return 1
    openai_usd = exa_usd = 0.0
    batch = []
    for n, source in enumerate(SOURCES, 1):
        if openai_usd > OPENAI_CEILING_USD or exa_usd > EXA_CEILING_USD:
            print(f"ceiling crossed (OpenAI ${openai_usd:.4f}, Exa ${exa_usd:.3f}): batch stopped")
            break
        question = original_question(source)
        before = run_dirs()
        code = await live(question, interactive=False)
        new = sorted(run_dirs() - before)
        if len(new) != 1:
            print(f"[{n}] expected one new run folder, found {new}: batch stopped")
            batch.append({"source": source, "run": None, "exit": code})
            break
        run_id = new[0]
        events = events_of(TRACES_DIR / run_id)
        openai_usd += sum(e["payload"]["est_cost_usd"] for e in events if e["type"] == "round_trip")
        exa_usd += sum(e["type"] == "research_query" for e in events) * EXA_PRICE_PER_REQUEST_USD
        codes = [e["payload"].get("http_status") for e in events if e["type"] == "research_refused"
                 and e["payload"]["reason"] == "search_failed"]
        batch.append({"source": source, "run": run_id, "exit": code})
        print(f"\n######## [{n}/5] {source} → traces/{run_id} · exit {code} · cumulative "
              f"OpenAI ${openai_usd:.4f} · Exa ${exa_usd:.3f}\n", flush=True)
        if any(c in (401, 402) for c in codes):
            print(f"Exa HTTP {codes}: key or credit; batch stopped")
            break
    OUT.mkdir(exist_ok=True)
    (OUT / "batch.json").write_text(json.dumps(batch, indent=2) + "\n", encoding="utf-8")
    print(f"batch: {len(batch)} run(s) · OpenAI ${openai_usd:.4f} · Exa ${exa_usd:.3f} · "
          f"traces/pack_7b1/batch.json")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
