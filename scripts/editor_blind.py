"""Write a blind side-by-side packet of Editor outputs over one frozen input. No model calls.

    python -m scripts.editor_blind <trace_dir> <trace_dir> <trace_dir>
    python -m scripts.editor_blind --synthesis-only <trace_dir> <trace_dir> <trace_dir>
    python -m scripts.editor_blind --answer-only <trace_dir> <trace_dir>

For the Editor model test (5d; Decisions H1, K10): the same frozen input through several Editor
versions, read without knowing which is which. Refuses unless every trace has a valid
editor_output.json and all share one editor_input SHA-256. The traces are shuffled with
secrets.SystemRandom and labelled A, B, C…; traces/blind-<UTC timestamp>/packet.md holds the
question, the answer criterion, then each label's audit and synthesis, every field in schema order,
in the same layout, and nothing that names the arm (no model, effort, tokens, cost, latency, run
id, trace path or prompt hash). key.json beside it maps label → source run id, model, effort. The
script prints the packet path and the key file's SHA-256 (the seal), never the key.

6e (Decisions L11): an arm may be a token-ring output (RingEditorOutput, chosen by the input's
topology; the model by the output's own schema_version) and one-call or split
(an editor_split event). The key records per arm its shape
(one_call or split), each call's model and effort, and audit_from. --synthesis-only, required
for ring packets, shows the question, the answer criterion and each label's synthesis fields in
schema order, and nothing else: no audit (two split arms may share one, which would name them).

--answer-only (P10-G) shows the question, the answer criterion and each label's `answer` text, and
nothing else: a field only one arm's output schema has (shortfall) would name that arm.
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

from choir.editor import stored_output_model
from core.trace import TRACES_DIR


def load_arm(trace_dir: Path) -> dict:
    """One arm: its valid Editor output, the input it read, and the config it ran with. Raises."""
    events = [json.loads(l) for l in (trace_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]

    def one(kind):
        found = [e["payload"] for e in events if e["type"] == kind]
        if len(found) != 1:
            raise ValueError(f"{trace_dir.name}: {len(found)} {kind} events; exactly one required")
        return found[0]
    output_event, input_event = one("editor_output"), one("editor_input")
    split = [e["payload"] for e in events if e["type"] == "editor_split"]
    if split:  # the split Editor: each call's config is on the editor_split event
        s = one("editor_split")
        shape, audit_from = "split", s["audit_from"]
        calls = [{"call": half, "model": (s[half] or {}).get("model"),
                  "effort": (s[half] or {}).get("reasoning_effort")}
                 for half in ("audit", "synthesis")]
    else:
        bound = one("editor_bound")
        shape, audit_from = "one_call", None
        calls = [{"call": "editor", "model": bound["role_config"]["model"],
                  "effort": bound["role_config"]["reasoning_effort"]}]
    if not output_event["valid"]:
        raise ValueError(f"{trace_dir.name}: editor_output is not valid")
    raw = (trace_dir / output_event["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != output_event["sha256"]:
        raise ValueError(f"{trace_dir.name}: {output_event['file']} does not match its editor_output event")
    parsed = json.loads(raw)["parsed"]
    if parsed is None:
        raise ValueError(f"{trace_dir.name}: editor_output.json has no parsed output")
    editor_input = json.loads((trace_dir / input_event["file"]).read_text(encoding="utf-8"))
    topology = editor_input["host"]["scoring"]["topology"]
    model = stored_output_model(topology, parsed["schema_version"])
    return {"run_id": trace_dir.name, "input_sha256": input_event["sha256"],
            "question": editor_input["question"], "topology": topology,
            "output": model.model_validate(parsed),
            "shape": shape, "calls": calls, "audit_from": audit_from}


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


def packet(arms: dict[str, dict], synthesis_only: bool = False, answer_only: bool = False) -> str:
    question = next(iter(arms.values()))["question"]
    lines = ["# Blind Editor comparison" + (" (answers only)" if synthesis_only or answer_only else ""), "",
             "## Question", "", question["canonical_question"], "",
             "## Answer criterion", "", question["answer_criterion"], ""]
    for label, arm in arms.items():
        out = arm["output"]
        if answer_only:
            lines += [f"## Editor {label}", "", out.synthesis.answer, ""]
            continue
        if synthesis_only:
            lines += [f"## Editor {label}", ""] + render(out.synthesis, 0) + [""]
            continue
        lines += [f"## Editor {label}", "", "### Audit", ""] + render(out.audit, 0)
        lines += ["", "### Synthesis", ""] + render(out.synthesis, 0) + [""]
    return "\n".join(lines)


class Refused(ValueError):
    """The packet cannot be written; the message says why."""


def write_packet(trace_dirs: list[Path], synthesis_only: bool = False,
                 out_root: Path = TRACES_DIR, answer_only: bool = False,
                 key_root: Path | None = None) -> tuple[Path, str]:
    """Load, check, shuffle, write packet.md and key.json. Returns (packet path, key SHA-256).
    key_root: the key goes there, named for the packet's folder, and not beside the packet."""
    if synthesis_only and answer_only:
        raise Refused("--synthesis-only or --answer-only, not both")
    try:
        arms = [load_arm(d) for d in trace_dirs]
    except (OSError, ValueError, KeyError) as error:
        raise Refused(str(error)) from None
    shas = {arm["input_sha256"] for arm in arms}
    if len(shas) != 1:
        raise Refused("the traces do not share one editor_input: "
                      + ", ".join(f"{a['run_id']} {a['input_sha256'][:12]}…" for a in arms))
    if any(a["topology"] == "token_ring" for a in arms) and not (synthesis_only or answer_only):
        raise Refused("a token-ring packet needs --synthesis-only (Decisions L11) or --answer-only")
    secrets.SystemRandom().shuffle(arms)
    labelled = dict(zip(string.ascii_uppercase, arms))

    out_dir = out_root / f"blind-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    out_dir.mkdir(parents=True)
    (out_dir / "packet.md").write_text(packet(labelled, synthesis_only, answer_only),
                                       encoding="utf-8")
    key = {label: {"run_id": a["run_id"], "shape": a["shape"], "calls": a["calls"],
                   "audit_from": a["audit_from"]}
           for label, a in labelled.items()}
    key_bytes = (json.dumps(key, indent=2) + "\n").encode("utf-8")
    key_file = out_dir / "key.json" if key_root is None else key_root / f"{out_dir.name}.json"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_bytes(key_bytes)
    return out_dir / "packet.md", hashlib.sha256(key_bytes).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace_dirs", type=Path, nargs="+")
    parser.add_argument("--synthesis-only", action="store_true",
                        help="no audits: this or --answer-only is required for token-ring packets")
    parser.add_argument("--answer-only", action="store_true",
                        help="each label's answer text and nothing else of its output")
    args = parser.parse_args()
    try:
        path, seal = write_packet(args.trace_dirs, args.synthesis_only,
                                  answer_only=args.answer_only)
    except Refused as error:
        print(f"FAIL  {error}")
        sys.exit(1)
    print(f"packet: traces/{path.parent.name}/packet.md")
    print(f"key sealed: key.json sha256 {seal}")


if __name__ == "__main__":
    main()
