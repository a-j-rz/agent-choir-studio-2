"""Write a blind side-by-side packet of Editor outputs over one frozen input. No model calls.

    python -m scripts.editor_blind <trace_dir> <trace_dir> <trace_dir>

For the Editor model test (5d; Decisions H1, K10): the same frozen input through several Editor
versions, read without knowing which is which. Refuses unless every trace has a valid
editor_output.json and all share one editor_input SHA-256. The traces are shuffled with
secrets.SystemRandom and labelled A, B, C…; traces/blind-<UTC timestamp>/packet.md holds the
question, the answer criterion, then each label's audit and synthesis, every field in schema order,
in the same layout, and nothing that names the arm (no model, effort, tokens, cost, latency, run
id, trace path or prompt hash). key.json beside it maps label → source run id, model, effort. The
script prints the packet path and the key file's SHA-256 (the seal), never the key.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import string
import sys

from pydantic import BaseModel

from choir.editor import EditorOutput
from core.trace import TRACES_DIR


def load_arm(trace_dir: Path) -> dict:
    """One arm: its valid Editor output, the input it read, and the config it ran with. Raises."""
    events = [json.loads(l) for l in (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]

    def one(kind):
        found = [e["payload"] for e in events if e["type"] == kind]
        if len(found) != 1:
            raise ValueError(f"{trace_dir.name}: {len(found)} {kind} events; exactly one required")
        return found[0]
    output_event, input_event, bound = one("editor_output"), one("editor_input"), one("editor_bound")
    if not output_event["valid"]:
        raise ValueError(f"{trace_dir.name}: editor_output is not valid")
    raw = (trace_dir / output_event["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != output_event["sha256"]:
        raise ValueError(f"{trace_dir.name}: {output_event['file']} does not match its editor_output event")
    parsed = json.loads(raw)["parsed"]
    if parsed is None:
        raise ValueError(f"{trace_dir.name}: editor_output.json has no parsed output")
    editor_input = json.loads((trace_dir / input_event["file"]).read_text(encoding="utf-8"))
    return {"run_id": trace_dir.name, "input_sha256": input_event["sha256"],
            "question": editor_input["question"], "output": EditorOutput.model_validate(parsed),
            "model": bound["role_config"]["model"],
            "effort": bound["role_config"]["reasoning_effort"]}


def render(value, depth: int) -> list[str]:
    """Markdown for one value, walking models in their declared field order."""
    indent = "  " * depth
    if isinstance(value, BaseModel):
        lines = []
        for name in type(value).model_fields:
            if name == "schema_version":
                continue
            field = getattr(value, name)
            if isinstance(field, (BaseModel, list)):
                lines.append(f"{indent}- **{name}:**" + (" none" if field == [] else ""))
                lines += render(field, depth + 1)
            else:
                lines.append(f"{indent}- **{name}:** {'null' if field is None else field}")
        return lines
    if isinstance(value, list):
        lines = []
        for n, item in enumerate(value, 1):
            if isinstance(item, BaseModel):
                lines.append(f"{indent}- {n}.")
                lines += render(item, depth + 1)
            else:
                lines.append(f"{indent}- {item}")
        return lines
    return [f"{indent}- {value}"]


def packet(arms: dict[str, dict]) -> str:
    question = next(iter(arms.values()))["question"]
    lines = ["# Blind Editor comparison", "",
             "## Question", "", question["canonical_question"], "",
             "## Answer criterion", "", question["answer_criterion"], ""]
    for label, arm in arms.items():
        out = arm["output"]
        lines += [f"## Editor {label}", "", "### Audit", ""] + render(out.audit, 0)
        lines += ["", "### Synthesis", ""] + render(out.synthesis, 0) + [""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        arms = [load_arm(d) for d in args.trace_dirs]
    except (OSError, ValueError, KeyError) as error:
        print(f"FAIL  {error}")
        sys.exit(1)
    shas = {arm["input_sha256"] for arm in arms}
    if len(shas) != 1:
        print("FAIL  the traces do not share one editor_input: "
              + ", ".join(f"{a['run_id']} {a['input_sha256'][:12]}…" for a in arms))
        sys.exit(1)
    secrets.SystemRandom().shuffle(arms)
    labelled = dict(zip(string.ascii_uppercase, arms))

    out_dir = TRACES_DIR / f"blind-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out_dir.mkdir(parents=True)
    (out_dir / "packet.md").write_text(packet(labelled), encoding="utf-8")
    key = {label: {"run_id": a["run_id"], "model": a["model"], "effort": a["effort"]}
           for label, a in labelled.items()}
    key_bytes = (json.dumps(key, indent=2) + "\n").encode("utf-8")
    (out_dir / "key.json").write_bytes(key_bytes)
    print(f"packet: traces/{out_dir.name}/packet.md")
    print(f"key sealed: key.json sha256 {hashlib.sha256(key_bytes).hexdigest()}")


if __name__ == "__main__":
    main()
