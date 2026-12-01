"""Did any file a run wrote, other than its event log, carry the user's view? (K8's check; 6e)

    python -m scripts.view_leak_check <trace_dir> [<trace_dir> …] [--max-shown N]

K8: "Before we go on, what do you think?" is recorded in the trace and read by no seat. For each
trace: the user_response events of kind view (none → "not asked"; an empty answer → "skipped").
Otherwise every file in the trace except events.jsonl (raw requests and responses,
editor_input.json, ring.json, baseline.json, anything else) is searched for the answer,
case-insensitive, whitespace collapsed. A JSON file is searched in its decoded strings, keys
included, and a string that is itself JSON (a request's input) is decoded in turn, so an answer
escaped once or twice is still found. Prints the answer's length (never the answer itself), each
hit with its file and ±60 characters of context, and a warning that a hit is weak evidence when
the answer is under 20 characters. Exits 1 on any hit, 2 on a trace it cannot read.
--max-shown limits the hits printed per trace; every hit is still counted.
"""

import argparse
import json
from pathlib import Path
import sys

CONTEXT = 60
WEAK_BELOW = 20


def norm(text: str) -> str:
    return " ".join(text.split()).lower()


def strings(value):
    """Every string in a JSON value, keys included; a string holding JSON is decoded instead."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif isinstance(value, str):
        if value.lstrip()[:1] in ("{", "["):
            try:
                yield from strings(json.loads(value))
                return
            except ValueError:
                pass
        yield value


def texts_of(path: Path):
    """The searchable texts of one file."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".json":
        try:
            yield from strings(json.loads(raw))
            return
        except ValueError:
            pass
    if path.suffix == ".jsonl":
        try:
            for line in raw.splitlines():
                yield from strings(json.loads(line))
            return
        except ValueError:
            pass
    yield raw


def files_of(trace_dir: Path) -> list[Path]:
    """Every file in the trace except its event log."""
    return sorted(p for p in trace_dir.rglob("*")
                  if p.is_file() and p.relative_to(trace_dir) != Path("events.jsonl"))


def check_trace(trace_dir: Path) -> dict:
    """{asked, skipped, length, files, hits: [(file, context)]}. Raises OSError/ValueError."""
    events = [json.loads(l) for l in
              (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    views = [e["payload"]["answer"] for e in events
             if e["type"] == "user_response" and e["payload"].get("kind") == "view"]
    result = {"run_id": trace_dir.name, "asked": bool(views), "skipped": False, "length": None,
              "files": 0, "hits": []}
    if not views:
        return result
    needles = [norm(v) for v in views if norm(v)]
    result["length"] = max(len(v) for v in views)
    if not needles:
        result["skipped"] = True
        return result
    files = files_of(trace_dir)
    result["files"] = len(files)
    for path in files:
        name = str(path.relative_to(trace_dir))
        for text in texts_of(path):
            hay = norm(text)
            for needle in needles:
                start = hay.find(needle)
                while start != -1:
                    end = start + len(needle)
                    result["hits"].append(
                        (name, hay[max(0, start - CONTEXT):end + CONTEXT]))
                    start = hay.find(needle, end)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    parser.add_argument("--max-shown", type=int, default=None,
                        help="hits printed per trace (all are counted)")
    args = parser.parse_args(argv)
    rows, status = [], 0
    for trace_dir in args.trace_dirs:
        try:
            r = check_trace(trace_dir)
        except (OSError, ValueError, KeyError) as error:
            print(f"FAIL  {trace_dir}: {error}")
            status = 2
            continue
        rows.append(r)
        print(f"trace {r['run_id']}")
        if not r["asked"]:
            print("  view     not asked")
            continue
        if r["skipped"]:
            print("  view     skipped (empty answer)")
            continue
        print(f"  view     asked · answer {r['length']} characters · {r['files']} files searched "
              "(events.jsonl excluded)")
        print(f"  hits     {len(r['hits'])}")
        if r["hits"] and r["length"] < WEAK_BELOW:
            print(f"  WARNING  the answer is under {WEAK_BELOW} characters: a hit is weak evidence")
        shown = r["hits"] if args.max_shown is None else r["hits"][:args.max_shown]
        for name, context in shown:
            print(f"  HIT      {name}: …{context}…")
        if len(shown) < len(r["hits"]):
            print(f"  …        {len(r['hits']) - len(shown)} more not shown")
        if r["hits"]:
            status = max(status, 1)
    print(f"\n{'trace':<24} {'view':<10} {'length':>6} {'hits':>6}")
    for r in rows:
        view = "not asked" if not r["asked"] else "skipped" if r["skipped"] else "asked"
        length = "-" if r["length"] is None else r["length"]
        hits = "-" if view != "asked" else len(r["hits"])
        print(f"{r['run_id']:<24} {view:<10} {length:>6} {hits:>6}")
    return status


if __name__ == "__main__":
    sys.exit(main())
