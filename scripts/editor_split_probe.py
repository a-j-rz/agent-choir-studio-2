"""Prove the split Editor offline (6e; Decisions L11). Scripted fake responses, no network.

    python -m scripts.editor_split_probe --offline

One token-ring deliberation runs first on ring_run_probe's fakes; its trace is the frozen source
(arm A: its own one-call Editor output). Every split arm then runs as stage 2 will, through
scripts.editor_replay (check_split, then replay) and choir.editor.call_ring_editor_split, with a
fake client that answers the audit and the synthesis formats from the input it was sent.

    1  a split assembles: audit, then synthesis; one valid editor_output; all twelve checks pass;
       its own bound events, never editor_bound; both calls at the Editor's 600 s
    2  an invalid audit raises, and no synthesis request is made
    3  an invalid synthesis raises; the audit output is still in the trace, matching its hash
    4  the synthesis request's first part hashes to the frozen input's SHA-256 (an input stored
       in non-canonical bytes, so a re-serialised part would differ), its second part to the
       audit's serialisation; the audit request is the input exactly as sent
    5  audit_from: a reuse copies the audit byte for byte and makes one call; tampered audit
       bytes → refused; a source on a different input SHA-256 → refused; a refusal makes no call
    6  a check-violating synthesis (a historical citation the figure never cited) fails the
       assembled output
    7  prompt provenance: every line of each split prompt is a line of the 6e editor_ring.md, in
       order, or one of an allow-list of exactly the changed lines. From 7b.2 the live
       editor_ring.md has changed, so the 6e text is read from scripts/fixtures/editor_ring_6e.md,
       verified by its SHA-256 (EDITOR_RING_6E)
    8  a --synthesis-only packet holds no audit field names, model names, run ids or hashes; a
       ring packet without it is refused; the key records shape, each call and audit_from
    9  editor_compare on A, B and C: no synthesis text; C's own cost and its full cost
"""

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace

import core.llm as llm
import scripts.choir_probe as probe
import scripts.ring_run_probe as rrp
from choir import editor as editor_mod
from core.config import ROLES
from core.runner import relay
from scripts import offline_traces
from scripts.offline_traces import run_folder
from scripts import editor_blind, editor_compare, editor_replay

check = probe.check
A_FIG = probe.CAST[0]

# Exactly the lines the split prompts change (L11): the two titles, the intro lines, the three
# section headers. Every other line must be a line of editor_ring.md, in the same order.
# The 6e editor_ring.md the split was cut from (7b.2 changed the live one), pinned by hash.
EDITOR_RING_6E = Path(__file__).resolve().parent / "fixtures" / "editor_ring_6e.md"
EDITOR_RING_6E_SHA256 = "470589fac4da7074d9202fc6dc7502574b7a4184a895af64cbed5e39a46456f1"
ALLOWED = {
    "editor_ring_audit.md": [
        "# Editor: token-ring audit",
        "that deliberation. You audit it; the answer is written separately, from your audit.",
        "## The audit",
    ],
    "editor_ring_synthesis.md": [
        "# Editor: token-ring synthesis",
        "that deliberation, and a second document, the audit of it, written before you. You write the",
        "answer.",
        "## The audit: already written; what its fields record",
        "## The synthesis: write it from the audit",
    ],
}
MARKER = "synthesis-marker-text"  # in every fake synthesis's prose, never in an audit


# ---------------------------------------------------------------- the fake Editor halves

class SplitFake:
    """Answers editor_ring_audit and editor_ring_synthesis; records every request."""

    def __init__(self):
        self.reset()

    def reset(self, audit="valid", synthesis="valid"):
        self.audit, self.synthesis = audit, synthesis
        self.requests: list[dict] = []

    async def create(self, **request):
        fmt = request["text"]["format"]["name"]
        self.requests.append(request)
        content = request["input"][0]["content"]
        if fmt == "editor_ring_audit":
            full = probe.ring_editor_output(content)
            body = full["audit"] if self.audit == "valid" else "not an audit"
        elif fmt == "editor_ring_synthesis":
            full = probe.ring_editor_output(content[0]["text"])
            synth = dict(full["synthesis"], rationale=MARKER, answer=f"{MARKER} answer")
            del synth["fact_references"], synth["shortfall"]  # the split's synthesis is schema 1
            if self.synthesis == "bad_citation":
                synth["historical_citations"] = synth["historical_citations"] + [
                    {"figure_id": A_FIG, "passage_id": "mar-999", "supports": "never cited"}]
            body = synth if self.synthesis != "invalid" else {"rationale": "missing fields"}
        else:
            raise AssertionError(f"the split probe got a {fmt!r} request")
        await asyncio.sleep(0.005)
        return probe.FakeRaw({"output": [probe.message(body)]}, request)

    def formats(self):
        return [r["text"]["format"]["name"] for r in self.requests]


FAKE = SplitFake()
CLIENT = SimpleNamespace(responses=SimpleNamespace(with_raw_response=SimpleNamespace(
    create=FAKE.create)))


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        value = fn(*args)
    return value, out.getvalue()


async def split_run(source: Path, audit_from: Path | None = None, loaded: dict | None = None,
                    audit="valid", synthesis="valid"):
    """One split replay as stage 2 runs it. Returns (events, error, run_dir, printed)."""
    FAKE.reset(audit, synthesis)
    printed = ""
    if loaded is None:
        loaded, printed = quiet(editor_replay.check_split, source, (None, None), (None, None),
                                audit_from)
        if loaded is None:
            return [], "check refused", None, printed
    events, error = [], None
    try:
        async for event in relay(lambda trace: editor_replay.replay(trace, loaded),
                                 "editor_split_probe (6e)", render=lambda e: e):
            events.append(event)
    except Exception as exc:
        error = repr(exc)
    run_dir = run_folder(events[0].run_id) if events else None
    return events, error, run_dir, printed


def of(events, kind):
    return [e.payload for e in events if e.type == kind]


def sha(data) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- cases

STATE: dict = {}


async def case_1():
    misses = []
    events, error, run_dir, _ = await split_run(STATE["source"])
    STATE["B"] = run_dir
    check(error is None, f"error {error}", misses)
    check(FAKE.formats() == ["editor_ring_audit", "editor_ring_synthesis"],
          f"requests {FAKE.formats()}", misses)
    check(not of(events, "editor_bound"), "an editor_bound event in a split", misses)
    split = of(events, "editor_split")
    check(len(split) == 1 and split[0]["audit_from"] is None
          and split[0]["audit"]["model"] and split[0]["synthesis"]["model"],
          f"editor_split {split}", misses)
    ab, sb = of(events, "editor_audit_bound"), of(events, "editor_synthesis_bound")
    check([b["prompt_file"] for b in ab + sb]
          == ["prompts/editor_ring_audit.md", "prompts/editor_ring_synthesis.md"],
          f"bound {ab} {sb}", misses)
    outputs = of(events, "editor_output")
    check([o["valid"] for o in outputs] == [True], f"editor_output {outputs}", misses)
    if run_dir:
        parsed = json.loads((run_dir / "editor_output.json").read_text())["parsed"]
        out = editor_mod.RingEditorOutputV1.model_validate(parsed)  # the split stays schema 1
        sent = json.loads((STATE["source"] / "editor_input.json").read_text())
        facts = editor_mod.ring_check_facts(json.loads((STATE["source"] / "ring.json").read_text()),
                                            (sent.get("facts") or {}).get("fact_ids", []))
        check(editor_mod.check_ring_editor_output(out, facts, STATE["would_reject"]) == [],
              "the assembled output fails a check", misses)
    check(of(events, "editor_audit") and of(events, "editor_synthesis"), "no audit/synthesis event",
          misses)
    timeouts = [p["timeout_s"] for e in events if e.type == "round_trip" and e.role == "editor"
                for p in [e.payload]]
    check(timeouts == [600, 600], f"Editor timeouts {timeouts}", misses)
    check(events and events[-1].type == "run_complete", f"last event {events[-1].type}", misses)
    return run_dir, misses


async def case_2():
    misses = []
    events, error, run_dir, _ = await split_run(STATE["source"], audit="invalid")
    check(error is not None, "an invalid audit did not raise", misses)
    check(FAKE.formats() == ["editor_ring_audit"],
          f"requests after an invalid audit: {FAKE.formats()}", misses)
    check(not of(events, "editor_synthesis_bound"), "a synthesis was bound", misses)
    inv = of(events, "editor_invalid")
    check(len(inv) == 1 and inv[0]["stage"] == "audit", f"editor_invalid {inv}", misses)
    check([o["valid"] for o in of(events, "editor_audit_output")] == [False],
          f"audit output {of(events, 'editor_audit_output')}", misses)
    check(not of(events, "editor_output"), "an editor_output after a failed audit", misses)
    return run_dir, misses


async def case_3():
    misses = []
    events, error, run_dir, _ = await split_run(STATE["source"], synthesis="invalid")
    check(error is not None, "an invalid synthesis did not raise", misses)
    check(FAKE.formats() == ["editor_ring_audit", "editor_ring_synthesis"],
          f"requests {FAKE.formats()}", misses)
    ao = of(events, "editor_audit_output")
    check(len(ao) == 1 and ao[0]["valid"], f"audit output {ao}", misses)
    if ao and run_dir:
        data = (run_dir / ao[0]["file"]).read_bytes()
        check(sha(data) == ao[0]["sha256"] and json.loads(data)["parsed"] is not None,
              "the audit output is not in the trace as recorded", misses)
    inv = of(events, "editor_invalid")
    check(len(inv) == 1 and inv[0]["stage"] == "synthesis", f"editor_invalid {inv}", misses)
    check([o["valid"] for o in of(events, "editor_output")] == [False],
          f"editor_output {of(events, 'editor_output')}", misses)
    return run_dir, misses


async def case_4():
    misses = []
    # A copy of the source whose input is stored compactly: valid, recorded, not canonical.
    compact_src = STATE["tmp"] / "compact" / STATE["source"].name
    shutil.copytree(STATE["source"], compact_src)
    text = json.dumps(json.loads((compact_src / "editor_input.json").read_text()),
                      ensure_ascii=False)
    (compact_src / "editor_input.json").write_text(text, encoding="utf-8")
    lines = []
    for line in (compact_src / "events.jsonl").read_text().splitlines():
        e = json.loads(line)
        if e["type"] == "editor_input":
            e["payload"]["sha256"] = sha(text)
        lines.append(json.dumps(e))
    (compact_src / "events.jsonl").write_text("\n".join(lines) + "\n")
    check(editor_mod.serialise(json.loads(text)) != text, "the compact input is canonical", misses)

    events, error, run_dir, _ = await split_run(compact_src)
    STATE["compact_B"] = run_dir
    check(error is None, f"error {error}", misses)
    if len(FAKE.requests) != 2:
        return run_dir, misses + [f"requests {FAKE.formats()}"]
    audit_req, synth_req = FAKE.requests
    check(audit_req["input"][0]["content"] == text, "the audit request is not the input as sent",
          misses)
    parts = synth_req["input"][0]["content"]
    check([p["type"] for p in parts] == ["input_text", "input_text"], f"parts {parts}", misses)
    check(sha(parts[0]["text"]) == sha(text), "part 1 does not hash to the frozen input", misses)
    audit = json.loads((run_dir / "editor_audit_output.json").read_text())["parsed"]
    want = sha(editor_mod.serialise(editor_mod.RingAudit.model_validate(audit).model_dump()))
    check(sha(parts[1]["text"]) == want, "part 2 does not hash to the audit's serialisation",
          misses)
    sb = of(events, "editor_synthesis_bound")
    check(sb and sb[0]["input_sha256"] == sha(text) and sb[0]["parts_sha256"] == [sha(text), want],
          f"synthesis bound {sb}", misses)
    return run_dir, misses


async def case_5():
    misses = []
    b = STATE["B"]
    events, error, run_dir, printed = await split_run(STATE["source"], audit_from=b)
    STATE["C"] = run_dir
    check(error is None, f"error {error}", misses)
    check(FAKE.formats() == ["editor_ring_synthesis"], f"requests {FAKE.formats()}", misses)
    check("calls               1" in printed and f"reused from {b.name}" in printed,
          f"--check printed {printed!r}", misses)
    if run_dir:
        check((run_dir / "editor_audit_output.json").read_bytes()
              == (b / "editor_audit_output.json").read_bytes(), "the audit was not copied as is",
              misses)
    split = of(events, "editor_split")
    b_events = [json.loads(l) for l in (b / "events.jsonl").read_text().splitlines()]
    b_split = next(e["payload"] for e in b_events if e["type"] == "editor_split")
    b_parts = next(e["payload"]["parts_sha256"] for e in b_events
                   if e["type"] == "editor_synthesis_bound")
    check(split and split[0]["audit_from"] == b.name and split[0]["audit"] == b_split["audit"],
          f"editor_split {split}", misses)
    check(of(events, "editor_audit_output")[0]["reused_from"] == b.name, "reuse not recorded",
          misses)
    sb = of(events, "editor_synthesis_bound")
    check(sb and sb[0]["parts_sha256"] == b_parts, "C's parts differ from B's", misses)
    check([o["valid"] for o in of(events, "editor_output")] == [True], "C not valid", misses)

    # Tampered bytes.
    tampered = STATE["tmp"] / "tampered" / b.name
    shutil.copytree(b, tampered)
    with (tampered / "editor_audit_output.json").open("a") as f:
        f.write(" ")
    loaded, printed = quiet(editor_replay.check_split, STATE["source"], (None, None),
                            (None, None), tampered)
    check(loaded is None and "refused" in printed and "SHA-256" in printed,
          f"tampered audit not refused: {printed!r}", misses)
    # A source on another input (case 4's, on the compact input).
    loaded, printed = quiet(editor_replay.check_split, STATE["source"], (None, None),
                            (None, None), STATE["compact_B"])
    check(loaded is None and "read input" in printed,
          f"a source on another input was not refused: {printed!r}", misses)
    # The function's own refusal, past the script's check: raises, no request.
    base, _ = quiet(editor_replay.check_split, STATE["source"], (None, None), (None, None), None)
    for bad in (tampered, STATE["compact_B"]):
        events, error, _, _ = await split_run(STATE["source"], loaded=dict(
            base, audit_from=bad, audit_from_run_id=bad.name))
        check(error and "AuditSourceRefused" in error and FAKE.requests == [],
              f"call_ring_editor_split accepted {bad.parent.name}: {error} {FAKE.formats()}",
              misses)
    return run_dir, misses


async def case_6():
    misses = []
    events, error, run_dir, _ = await split_run(STATE["source"], synthesis="bad_citation")
    check(error is not None, "a check-violating synthesis did not fail the run", misses)
    inv = of(events, "editor_invalid")
    check(inv and any(v.startswith("check 6:") for v in inv[0]["violations"]),
          f"check 6 did not fire: {inv}", misses)
    check([o["valid"] for o in of(events, "editor_output")] == [False],
          f"editor_output {of(events, 'editor_output')}", misses)
    return run_dir, misses


async def case_7():
    misses = []
    raw = EDITOR_RING_6E.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EDITOR_RING_6E_SHA256:
        return "-", [f"{EDITOR_RING_6E.name} SHA-256 {hashlib.sha256(raw).hexdigest()} is not "
                     f"{EDITOR_RING_6E_SHA256}"]
    frozen = raw.decode("utf-8").splitlines()
    for name, allowed in ALLOWED.items():
        lines = (editor_mod.ROOT / "prompts" / name).read_text(encoding="utf-8").splitlines()
        for a in allowed:
            check(a in lines, f"{name}: allow-listed line not used: {a!r}", misses)
        kept = [l for l in lines if l not in allowed]
        for l in kept:
            check(l in frozen, f"{name}: line not in editor_ring.md: {l!r}", misses)
        it = iter(frozen)  # kept lines appear in editor_ring.md's order
        check(all(l in it for l in kept), f"{name}: kept lines out of editor_ring.md's order",
              misses)
    return "-", misses


async def case_8():
    misses = []
    arms = [STATE["source"], STATE["B"], STATE["C"]]
    try:
        editor_blind.write_packet(arms, synthesis_only=False, out_root=STATE["tmp"])
        misses.append("a ring packet without --synthesis-only was written")
    except editor_blind.Refused as error:
        check("--synthesis-only" in str(error), f"refused for {error}", misses)
    path, seal = editor_blind.write_packet(arms, synthesis_only=True, out_root=STATE["tmp"])
    text = path.read_text(encoding="utf-8")
    audit_only = sorted(set(field_names(editor_mod.RingAudit))
                        - set(field_names(editor_mod.Synthesis)))
    found = [n for n in audit_only if f"**{n}:**" in text]
    check(not found and "### Audit" not in text, f"audit fields in the packet: {found}", misses)
    models = {cfg.model for cfg in ROLES.values()} | {"gpt-6.1-terra", "gpt-6.2-sol"}
    check(not [m for m in models if m in text], "a model name in the packet", misses)
    check(not [a.name for a in arms if a.name in text], "a run id in the packet", misses)
    check(not re.search(r"[0-9a-f]{12,}", text), "a hash in the packet", misses)
    check(text.count("## Editor ") == 3 and text.count(f"{MARKER} answer") == 2
          and text.count("**answer:** probe answer") == 1,  # A is the one-call fake's
          "not every label's synthesis is shown", misses)
    key = json.loads((path.parent / "key.json").read_text())
    check(sha((path.parent / "key.json").read_bytes()) == seal, "the seal is not the key's hash",
          misses)
    by_run = {v["run_id"]: v for v in key.values()}
    a, b, c = (by_run.get(x.name) for x in arms)
    check(a and a["shape"] == "one_call" and [x["call"] for x in a["calls"]] == ["editor"]
          and b and b["shape"] == "split" and [x["call"] for x in b["calls"]]
          == ["audit", "synthesis"] and b["audit_from"] is None
          and c and c["audit_from"] == STATE["B"].name and c["calls"][0]["model"],
          f"key {key}", misses)
    return path.parent, misses


def field_names(model) -> list[str]:
    names = []
    for name, f in model.model_fields.items():
        names.append(name)
        for inner in getattr(f.annotation, "__args__", (f.annotation,)):
            if isinstance(inner, type) and issubclass(inner, editor_mod.BaseModel):
                names += field_names(inner)
            for deeper in getattr(inner, "__args__", ()):
                if isinstance(deeper, type) and issubclass(deeper, editor_mod.BaseModel):
                    names += field_names(deeper)
    return names


async def case_9():
    misses = []
    code, printed = quiet(editor_compare.compare, [STATE["source"], STATE["B"], STATE["C"]])
    check(code == 0, f"exit {code}: {printed}", misses)
    check(MARKER not in printed, "synthesis text in the comparison", misses)
    check("all arms agree on" in printed and "topology.value" in printed
          and "declaration_fit" in printed, "fields missing", misses)
    check(re.search(r"arm C  own   1 call", printed) and re.search(r"arm C  full  2 call", printed),
          f"C's costs: {printed}", misses)
    check(re.search(r"arm B  own   2 call", printed) and "arm B  full" not in printed,
          "B's cost", misses)
    return "-", misses


CASES = [("1  a split assembles, all checks, one editor_output", case_1),
         ("2  invalid audit: raises, no synthesis request", case_2),
         ("3  invalid synthesis: raises, audit kept", case_3),
         ("4  part 1 = frozen input bytes, part 2 = audit", case_4),
         ("5  audit_from: reuse; tampered and other input refused", case_5),
         ("6  check-violating synthesis fails the assembly", case_6),
         ("7  split prompts held to editor_ring.md", case_7),
         ("8  synthesis-only packet: nothing that names an arm", case_8),
         ("9  editor_compare: no synthesis text; C's full cost", case_9)]


async def offline() -> int:
    restore = probe.install_fakes()
    saved = llm._client
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        STATE["tmp"] = Path(tmp)
        try:
            llm._client = rrp.CLIENT  # the source: a token-ring run with the one-call Editor
            events, error, run_dir, summary = await rrp.run()
            STATE["source"] = run_dir
            inp = json.loads((run_dir / "editor_input.json").read_text())
            STATE["would_reject"] = [f["figure_id"] for f in inp["host"]["figures"]
                                     if f["would_reject"]]
            ok = summary["status"] == "complete" and inp["host"]["scoring"]["topology"] == "token_ring"
            rows.append(("0  source: a token-ring run, one-call Editor", run_dir,
                         [] if ok else [f"source {summary['status']} {error}"]))
            llm._client = CLIENT
            for label, case in CASES:
                try:
                    where, misses = await case()
                except Exception as error:  # a case that crashes is a failing case
                    where, misses = None, [f"case raised {error!r}"]
                rows.append((label, where, misses))
        finally:
            llm._client = saved
            restore()
    for label, where, misses in rows:
        shown = where.name if hasattr(where, "name") and "blind" not in where.name \
            else ("(temporary)" if hasattr(where, "name") else where or "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<56} {shown}")
        for miss in misses:
            print(f"      {miss}")
    failed = [" ".join(label.split()) for label, _, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 live model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
