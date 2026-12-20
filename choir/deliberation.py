"""A deliberation run: the Host, then the Choir in the topology the Host's score chose (K1, K9).

    host_decide → not proceed: the Host's outcome, as host_run returns it
                → token_ring: the ring (rounds, the stop), then the token-ring Editor (6c;
                  Decisions L8) on a complete or degraded ring, never after a hard fail
                → hub_and_spoke: four lanes over the cast, then the independent baseline,
                  then the Editor (K10): it runs on a complete or degraded Choir, never after
                  a Choir hard fail (which has already raised) or an unbuilt topology

Interactive (5e; Decisions K8, J7), the run pauses for the asker: a clarifying question, the
correction boundary (always, before any figure turn; unattended it is recorded auto_accepted),
and, when call 1's posture is normative, mixed or conceptual (P11-A) and the Choir is about to run,
"Before we go on, what do you think?". The view is recorded in the trace only: no seat reads it in
Phase 5 (K8).

The fact pack (7b.1): when the Host's ChoirInput carries one, fact_pack_shown (its view hash) is
emitted immediately before the first figure turn, after any pause; from then the pack is frozen.

The Detective (6f.5; C4, L13) is the last step of every run that reaches a valid Editor output,
in both topologies: choir.detective_step. A run with nothing to audit (it ended at the Host, the
Choir hard-failed, the Editor's output was invalid, or anything else failed first) gets one
detective_skipped event with the reason, and fails or returns exactly as before.

The detail level (P10-G): how much of the deliberation the answer carries. It goes down to the Editor
alone; an unknown one raises before the trace is touched.

The stance (P11-A_02): collegiate (the default) or adversarial, validated as the detail level is. It
goes down to the ring turns of rounds 2 on alone (figure_turn.ring_appendix), never to round 1,
hub-and-spoke, the Oracle, the Editor, the Detective or the Host. The `stance` annotation, set once
however the run ends, says what became of it: {chosen, applied, reason, appendix_sha256}; applied
only in a token-ring that reached round 2, else a reason: ended_at_host, hub_and_spoke,
ended_in_round_1, or (a replay whose source is not a completed host-only run that proceeded: a
ReplayRefused, failure class replay_refused; R10) replay_refused.

The dossier arm (P9-D_12, P9-D_14). `arm` reaches every figure turn: D0 no dossier; D1 each
figure's dossier (the A/B's arms, kept for its replays); `adopted`, the default (Decisions O80),
the dossier of each figure in dossiers/ADOPTED.json and none for the others. Before the first figure
turn, one dossier_arm event records the arm and each cast figure's rendered-block hash (null in
adopted for a figure not adopted; an empty map in D0); `arm` is annotated. In D1 and adopted a
missing, stale or (adopted) unpinned dossier refuses the run before any model call. Two more run
bodies:

    host_only_run   the Host with the correction boundary, then the run ends: no view question,
                    no Choir, one detective_skipped with the reason "host-only"
    replay_run      a new run on a host-only run's frozen decisions: every Host event of the
                    source (role host, in source order, payloads unchanged) re-emitted except
                    its round_trip events (calls this run never made), then host_replayed; the
                    Choir as _deliberate runs it, then the Detective. No Host call 1, 2 or 3 and no
                    Researcher call; the ring's intervention check runs as it always does.
"""

import hashlib
import json
from pathlib import Path
import re
from typing import Any

from choir.detective_step import detective_step, skip
from choir.editor import (DEFAULT_DETAIL, DetailLevel, EditorInvalid, check_detail, run_editor,
                          run_ring_editor)
from choir.figure_turn import (DEFAULT_STANCE, Arm, Stance, arm_block, block_sha256, check_stance,
                               stance_appendix_sha256)
from choir.hub_and_spoke import ChoirHardFail
from choir.hub_and_spoke import hub_and_spoke
from choir.token_ring import token_ring
from core import pause
from core.llm import BudgetExhausted
from core.pause import ask_user
from core.trace import TRACES_DIR, RunTrace
from epistemic import horizon
from host.cast import load_roster
from host.records import ChoirInput, HostDecisionRecord, seated
from host.run import host_decide


def horizon_preflight(root: Path = horizon.HORIZONS_DIR) -> None:
    """Refuse a deliberation run before any model call if a built figure's compiled Horizon is
    missing or stale, which would otherwise surface as a lane failure after the Host's paid calls,
    recorded as a degraded run (Decisions K12). Reads the roster and horizons; writes nothing.
    `root` exists for the offline probe (case 18); production calls use the default."""
    problems = []
    for figure in load_roster():
        if figure.corpus != "built":
            continue
        found = horizon.check(root, figure.figure_id)
        if not found:
            continue
        if found[0].startswith("no compiled file"):
            problems.append(f"{figure.figure_id} — {found[0]}")
        else:
            problems.append(f"{figure.figure_id} — compiled file is stale "
                            f"(differs in {', '.join(found)})")
    if problems:
        raise RuntimeError("horizon preflight: " + "; ".join(problems)
                           + "; compile its Horizon before a deliberation run")


VIEW_QUESTION = "Before we go on, what do you think?"
HOST_ONLY = "host-only"  # the detective_skipped reason that marks a host-only run
RUN_ID = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{4}(?:[0-9a-f]{4})?$")  # four characters until P10-J, now eight


DEFAULT_ARM: Arm = "adopted"  # a plain deliberation run's arm (P9-D_14, Decisions O80)


class _StanceRun:
    """P11-A_02 (S3): the stance asked for, and how far the run got with it. Until the Choir it
    ended at the Host; hub-and-spoke never applies it; a ring applies it once round 2 begins."""

    def __init__(self, chosen: Stance):
        self.chosen, self.reached = chosen, "ended_at_host"
        self.appendix_sha256 = stance_appendix_sha256(chosen)  # read before the run, not after

    def applied(self) -> None:
        self.reached = None

    def record(self) -> dict[str, Any]:
        return {"chosen": self.chosen, "applied": self.reached is None, "reason": self.reached,
                "appendix_sha256": self.appendix_sha256}


class ReplayRefused(RuntimeError):
    """--replay-host cannot start: the source is not a proceeded host-only run (no model call)."""


def dossier_preflight(figure_ids: list[str], arm: Arm) -> dict[str, str | None]:
    """Every named figure's dossier for this arm loads (a refusal raises DossierRefused); returns
    {figure_id: SHA-256 of its rendered block, or None when the arm gives it none}. D0: {}."""
    if arm == "D0":
        return {}
    out = {}
    for fid in figure_ids:
        block = arm_block(fid, arm)
        out[fid] = None if block is None else block_sha256(block)
    return out


def canonical_sha256(obj: Any) -> str:
    """SHA-256 of canonical JSON: sorted keys, compact separators, UTF-8."""
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def deliberation_run(trace: RunTrace, question: str, condition: str = "A",
                           interactive: bool = False, arm: Arm = DEFAULT_ARM,
                           detail: DetailLevel = DEFAULT_DETAIL,
                           stance: Stance = DEFAULT_STANCE) -> dict[str, Any]:
    check_detail(detail)
    run = _StanceRun(check_stance(stance))
    try:
        return await _audited(trace, lambda: _deliberate(trace, question, condition, interactive, arm,
                                                         detail, run))
    finally:  # synchronous, and once: however the run ends, it says what became of the stance
        trace.annotate("stance", run.record())


async def replay_run(trace: RunTrace, source_run_id: str, arm: Arm = "D0",
                     condition: str = "A",
                     detail: DetailLevel = DEFAULT_DETAIL,
                     stance: Stance = DEFAULT_STANCE) -> dict[str, Any]:
    check_detail(detail)
    run = _StanceRun(check_stance(stance))
    try:
        return await _audited(trace, lambda: _replay(trace, source_run_id, arm, condition, detail,
                                                     run))
    except ReplayRefused:  # R10 (P11-A_07): refused, not ended at a Host that never ran here
        run.reached = "replay_refused"
        raise
    finally:
        trace.annotate("stance", run.record())


async def _audited(trace: RunTrace, work) -> dict[str, Any]:
    """Run `work()` → (what run_complete carries, whether there is an Editor output to audit);
    then the Detective step, or one detective_skipped with the reason."""
    try:
        returned, audit = await work()
    except pause.RunAborted:  # an abort stays an abort: no Detective step and no skip
        raise
    except BudgetExhausted:  # 8b (D1): the run stopped on its budget; nothing to audit
        skip(trace, "budget_exhausted")
        raise
    except Exception as error:  # nothing to audit; the run fails as it always did
        skip(trace, _skip_reason(error))
        raise
    if not audit:
        skip(trace, f"the run ended at the Host (outcome {returned.get('host_outcome')})")
        return returned
    try:  # after the Editor; a Detective failure never fails the run (L13)
        await detective_step(trace)
    except pause.RunAborted:
        raise
    except Exception as error:  # the step guards its own parts; this is anything they missed
        trace.emit("detective_error", "detective", {"stage": "step", "error": repr(error)})
    return returned


def _skip_reason(error: Exception) -> str:
    if isinstance(error, EditorInvalid):
        return "the Editor's output is invalid"
    if isinstance(error, ChoirHardFail):
        return "the Choir hard-failed"
    return f"the run failed before a valid Editor output ({type(error).__name__})"


async def host_only_run(trace: RunTrace, question: str,
                        interactive: bool = False) -> dict[str, Any]:
    """The Host with the correction boundary (answered through `ask`), and nothing after it."""
    ask = (lambda kind, payload: ask_user(trace, kind, payload)) if interactive else None
    try:
        decision = await host_decide(trace, question, ask=ask, boundary=True)
    except pause.RunAborted:
        raise
    except BudgetExhausted:
        skip(trace, "budget_exhausted")
        raise
    except Exception as error:
        skip(trace, _skip_reason(error))
        raise
    skip(trace, HOST_ONLY)
    return decision.returned


def load_host_only(run_id: str, root: Path | None = None) -> tuple[dict, dict, dict, list]:
    """(choir_input payload, host_decision_record payload, the source's annotations, its Host
    events to re-emit) of a host-only run that completed and proceeded; anything else is
    ReplayRefused. The Host events are every role-host event in source order but round_trip."""
    if not RUN_ID.match(run_id or ""):
        raise ReplayRefused(f"{run_id!r} is not a run id")
    run_dir = (root or TRACES_DIR) / run_id
    if not (run_dir / "events.jsonl").is_file() or not (run_dir / "summary.json").is_file():
        raise ReplayRefused(f"{run_id}: no such run")
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        events = [json.loads(line) for line in f if line.strip()]
    if summary.get("status") != "complete":
        raise ReplayRefused(f"{run_id}: the run did not complete ({summary.get('status')})")
    if not any(e["type"] == "detective_skipped" and e["payload"].get("reason") == HOST_ONLY
               for e in events):
        raise ReplayRefused(f"{run_id}: not a host-only run")
    records = [e["payload"] for e in events if e["type"] == "host_decision_record"]
    inputs = [e["payload"] for e in events if e["type"] == "choir_input"]
    if len(records) != 1:
        raise ReplayRefused(f"{run_id}: {len(records)} host_decision_record events")
    outcome = (records[0].get("triage") or {}).get("outcome")
    if outcome != "proceed":
        raise ReplayRefused(f"{run_id}: the Host did not proceed (triage outcome {outcome})")
    if len(inputs) != 1:
        raise ReplayRefused(f"{run_id}: {len(inputs)} choir_input events")
    host_events = [e for e in events if e["role"] == "host" and e["type"] != "round_trip"]
    return inputs[0], records[0], summary.get("annotations") or {}, host_events


def _as_json(obj: Any) -> Any:
    return json.loads(json.dumps(obj, ensure_ascii=False))


async def _replay(trace: RunTrace, source: str, arm: Arm, condition: str,
                  detail: DetailLevel, stance: _StanceRun) -> tuple[dict[str, Any], bool]:
    """The source's frozen Host decisions, then the Choir exactly as _deliberate runs it."""
    horizon_preflight()
    choir_payload, record_payload, notes, host_events = load_host_only(source)
    # The payload carries pack_block_sha256 beside the ChoirInput's own fields (host.run._finish).
    fields = {k: v for k, v in choir_payload.items() if k != "pack_block_sha256"}
    choir_input = ChoirInput.model_validate(fields)
    record = HostDecisionRecord.model_validate(record_payload)
    if _as_json(choir_input.model_dump()) != fields or _as_json(record.model_dump()) != record_payload:
        raise ReplayRefused(f"{source}: a rebuilt payload differs from the source's")
    for e in host_events:  # choir_input and host_decision_record among them, unchanged
        trace.emit(e["type"], "host", e["payload"])
    trace.emit("host_replayed", "system", {
        "source_run_id": source, "choir_input_sha256": canonical_sha256(choir_payload),
        "record_sha256": canonical_sha256(record_payload)})
    topology = record.scoring.topology
    trace.annotate("topology", topology)
    returned = {"host_outcome": notes.get("host_outcome"), "topology": topology}
    return await _choir(trace, choir_input, record, seated(record), topology,
                        condition, arm, detail, returned, stance)


async def _deliberate(trace: RunTrace, question: str, condition: str, interactive: bool, arm: Arm,
                      detail: DetailLevel, stance: _StanceRun) -> tuple[dict[str, Any], bool]:
    """The run as before 6f.5. Returns (what run_complete carries, whether there is a valid
    Editor output to audit)."""
    horizon_preflight()
    if arm != "D0":  # refuse before any model call, whichever figures the Host casts
        dossier_preflight([f.figure_id for f in load_roster() if f.corpus == "built"], arm)
    ask = (lambda kind, payload: ask_user(trace, kind, payload)) if interactive else None
    decision = await host_decide(trace, question, ask=ask, boundary=True)
    if decision.choir_input is None:
        return decision.returned, False
    scoring = decision.scored.scoring
    cast = seated(decision.record)
    if ask is not None and decision.triaged.output.factual_posture in ("normative", "mixed", "conceptual"):
        await ask("view", {"question": VIEW_QUESTION})  # recorded in the trace; no seat reads it
    return await _choir(trace, decision.choir_input, decision.record, cast, scoring.topology,
                        condition, arm, detail, decision.returned, stance)


async def _choir(trace: RunTrace, choir_input: ChoirInput, record: HostDecisionRecord,
                 cast: list[str], topology: str, condition: str, arm: Arm, detail: DetailLevel,
                 returned: dict[str, Any], stance: _StanceRun) -> tuple[dict[str, Any], bool]:
    """The Choir once the Host has decided: the arm recorded, fact_pack_shown, the ring or the
    lanes, the Editor. Shared by a deliberation run and a replay."""
    names = {f.figure_id: f.name for f in load_roster()}
    dossiers = dossier_preflight(cast, arm)  # refused here, before any figure turn
    trace.annotate("arm", arm)
    trace.emit("dossier_arm", "system", {"arm": arm, "dossiers": dossiers})
    pack = choir_input.fact_pack
    if pack is not None:  # the last event before the first figure turn: the pack is frozen
        trace.emit("fact_pack_shown", "host", {"view_sha256": pack.view_sha256})
    if topology == "token_ring":
        stance.reached = "ended_in_round_1"  # until round 2 begins (P11-A_02)
        ring = await token_ring(trace, choir_input, cast, condition, arm=arm, stance=stance.chosen,
                                reached_round_2=stance.applied)
        # 7c: the ChoirInput the ring ended with, appended facts included if it intervened.
        editor = await run_ring_editor(trace, ring.choir_input, record, ring, names, detail)
        return {**returned, "choir": ring.summary, "editor": editor}, True
    stance.reached = "hub_and_spoke"  # one round, in parallel: the stance never applies
    choir = await hub_and_spoke(trace, choir_input, cast, condition, arm=arm)
    editor = await run_editor(trace, choir_input, record, choir, names,
                              degraded=choir.summary["run_outcome"] == "degraded", detail=detail)
    return {**returned, "choir": choir.summary, "editor": editor}, True
