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
                    its round_trip events (calls this run never made), and among them, where they
                    fell, the source's pre-panel fact_pack events, then host_replayed; the
                    Choir as _deliberate runs it, then the Detective. No Host call 1, 2 or 3 and no
                    Researcher call; the ring's intervention check runs as it always does.

The pack a replay carries (P12-A_02). An approved intervention numbers its facts after the pre-panel
pack's, which it finds by the choir_input's pack_sha256 among the run's own fact_pack events without
`stage` (host.intervention.pre_panel_pack). So every run on a frozen Host decision (replay_run,
solo_run, openings_run) re-emits the source's fact_pack events without `stage`, in source order and
payloads unchanged, with role host: they came with the Host's decision, and no Researcher worked in
this run, so no reader that reads the Researcher's events (role researcher: its record, its passes,
its cost) counts them. No other Researcher event is copied, nor a pack the intervention staged. A
source whose choir_input names a pack that none of those events hashes to is refused (ReplayRefused).

Two more (P12-A_01b), each on a frozen Host decision, and each recorded so that no reader takes it for
a debate or a hub run: run_complete's topology and the `topology` annotation are `solo` or `openings`,
and one event says which before the Detective reads the trace (choir.detective.topology_of).

    solo_run        S2: a host-only run that proceeded to a token-ring (replay_run's refusals, and
                    any other topology refused), its Host events re-emitted as replay_run does; then
                    the four seated figures at once, each in its own lane, exactly as a token-ring's
                    round 1 runs them (run_lanes: the same prompt, input, tools and budgets, the same
                    oracle_cast, the same dossier arm), the only difference the model of the figures'
                    own calls (core.config.SOLO; their Oracle stays on its role's); the baseline, as a
                    ring's round 1 writes it, its topology solo; then the Detective, with no answer to
                    read. No Editor, no round 2. One failed figure degrades the run, two hard-fail it.
                    Event solo_arm {name, model, reasoning_effort}; annotation solo {model,
                    reasoning_effort}; the run cap from core.config.SOLO_RUN_CAP_USD, source solo; the
                    stance annotation not applied, reason solo.
    openings_run    S3: a completed token-ring run with a valid Editor output, whose four figures all
                    contributed in round 1 and whose figures' chunks are today's (each figure_bound's
                    chunks_sha256); anything else is refused (a host-only, hub, solo or openings run
                    included). A new run: the source's Host events, its pre-panel fact_pack events
                    and its round-1 figure and Oracle events re-emitted in order, payloads unchanged,
                    without round_trip events (calls this run never made), with its host_replayed and
                    dossier_arm; its baseline copied
                    byte for byte; then the hub Editor (run_editor) over that baseline at the default
                    detail, its cited passages rebuilt from the local corpora (editor_passages) and
                    checked equal to the round-1 passages of the source's own ring Editor input; then
                    the Detective. No figure call. Event openings_replayed {source_run_id,
                    baseline_sha256}; annotation openings_of; the stance annotation not applied,
                    reason openings. The Host block the Editor reads goes in unchanged, so it still
                    says the Host scored the question as a token-ring. Only round 1's substrate goes
                    in: the ChoirInput is the source's choir_input event, the pack as the figures saw
                    it in round 1; facts appended mid-debate (substrate_changed) never do, nor any
                    Host event after round 1 began (the intervention checks).
"""

import hashlib
import json
from pathlib import Path
import re
from typing import Any

from choir.contribution import Contribution
from choir.detective_step import AFTER, detective_step, skip
from choir.editor import (DEFAULT_DETAIL, DetailLevel, DocumentPoints, EditorInvalid, _passage_block, check_detail,
                          run_editor, run_ring_editor)
from choir.figure_turn import (DEFAULT_STANCE, Arm, Stance, arm_block, block_sha256, check_stance,
                               editor_passages, stance_appendix_sha256)
from choir.hub_and_spoke import ChoirHardFail, ChoirResult, _baseline, run_lanes
from choir.hub_and_spoke import hub_and_spoke
from choir.points import numbered
from choir.ring_turn import load_stored_turn
from choir.token_ring import token_ring
from core import pause
from core.config import SOLO, SOLO_RUN_CAP_USD, RoleConfig
from core.llm import BudgetExhausted
from core.pause import ask_user
from core.trace import BASELINE_FILE, TRACES_DIR, RunTrace
from document.carry import Held, check_frozen
from epistemic import horizon
from host.cast import load_roster
from host.records import ChoirInput, HostDecisionRecord, seated
from host.run import host_decide
from research.factpack import FactPack
from retrieval import hybrid, vectors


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
    """--replay-host cannot start: the source is not a proceeded host-only run (no model call). Also
    the solo arm's and the openings run's own refusals (P12-A_01b): one failure class, replay_refused."""


class UnknownSolo(ValueError):
    """A solo name that is not one of core.config.SOLO's: refused before the trace is touched."""


def check_solo(name: str) -> RoleConfig:
    if name not in SOLO:
        raise UnknownSolo(f"unknown solo model {name!r}; one of {', '.join(SOLO)}")
    return SOLO[name]


SOLO_AFTER = "independent_baseline"  # the stage a solo run's Detective audits: it has no Editor


def _not_applied(reason: str) -> dict[str, Any]:
    """The stance annotation of a run with no debate to apply one to (solo, openings): none chosen."""
    return {"chosen": None, "applied": False, "reason": reason, "appendix_sha256": None}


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
                           stance: Stance = DEFAULT_STANCE,
                           document: Held | None = None) -> dict[str, Any]:
    """document (V2.1; Decisions S21): one read by document.carry.load, for the panel to judge. Its
    frozen prompts are checked before the trace is touched."""
    check_detail(detail)
    if document is not None:
        check_frozen()
    run = _StanceRun(check_stance(stance))
    try:
        return await _audited(trace, lambda: _deliberate(trace, question, condition, interactive, arm,
                                                         detail, run, document))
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


async def _audited(trace: RunTrace, work, after: str = AFTER) -> dict[str, Any]:
    """Run `work()` → (what run_complete carries, whether there is an Editor output to audit — for
    a solo run, its figures' turns); then the Detective step, or one detective_skipped with the
    reason. after: the stage the Detective audits."""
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
        await detective_step(trace, after=after)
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
    ReplayRefused. The Host events are every role-host event in source order but round_trip, and
    the pre-panel fact_pack events where they fell (_pre_panel_packs)."""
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
    packs = _pre_panel_packs(run_id, events, inputs[0])
    host_events = [e for e in events if (e["role"] == "host" and e["type"] != "round_trip")
                   or any(e is p for p in packs)]
    return inputs[0], records[0], summary.get("annotations") or {}, host_events


def _pre_panel_packs(source: str, events: list[dict], choir_payload: dict) -> list[dict]:
    """The source's fact_pack events without `stage`, in source order (P12-A_02); ReplayRefused when
    its choir_input names a pack that none of them hashes to, as an intervention would look it up."""
    packs = [e for e in events if e["type"] == "fact_pack" and "stage" not in e["payload"]]
    want = (choir_payload.get("fact_pack") or {}).get("pack_sha256")
    shas = [hashlib.sha256(FactPack.model_validate(e["payload"]["pack"]).model_dump_json()
                           .encode("utf-8")).hexdigest() for e in packs]
    if want is not None and want not in shas:
        raise ReplayRefused(f"{source}: no pre-panel fact_pack hashes to the choir_input's pack "
                            f"{want[:12]}… ({len(packs)} recorded)")
    return packs


def _as_json(obj: Any) -> Any:
    return json.loads(json.dumps(obj, ensure_ascii=False))


def _rebuilt(source: str, choir_payload: dict, record_payload: dict) -> tuple[ChoirInput,
                                                                               HostDecisionRecord]:
    """The source's ChoirInput and Host record, rebuilt; refused when either differs from its event, or when
    its question came with a document (V2.1), which only a deliberation run takes."""
    if choir_payload.get("document") is not None:
        raise ReplayRefused(f"{source}: its question came with a document")
    # The payload carries pack_block_sha256 beside the ChoirInput's own fields (host.run._finish).
    fields = {k: v for k, v in choir_payload.items() if k != "pack_block_sha256"}
    choir_input = ChoirInput.model_validate(fields)
    record = HostDecisionRecord.model_validate(record_payload)
    if _as_json(choir_input.model_dump()) != fields or _as_json(record.model_dump()) != record_payload:
        raise ReplayRefused(f"{source}: a rebuilt payload differs from the source's")
    return choir_input, record


def _replay_host(trace: RunTrace, source: str, choir_payload: dict, record_payload: dict,
                 host_events: list[dict]) -> None:
    # choir_input, host_decision_record and the pre-panel fact_pack among them, payloads unchanged
    for e in host_events:
        trace.emit(e["type"], "host", e["payload"])
    trace.emit("host_replayed", "system", {
        "source_run_id": source, "choir_input_sha256": canonical_sha256(choir_payload),
        "record_sha256": canonical_sha256(record_payload)})


async def _replay(trace: RunTrace, source: str, arm: Arm, condition: str,
                  detail: DetailLevel, stance: _StanceRun) -> tuple[dict[str, Any], bool]:
    """The source's frozen Host decisions, then the Choir exactly as _deliberate runs it."""
    horizon_preflight()
    choir_payload, record_payload, notes, host_events = load_host_only(source)
    choir_input, record = _rebuilt(source, choir_payload, record_payload)
    _replay_host(trace, source, choir_payload, record_payload, host_events)
    topology = record.scoring.topology
    trace.annotate("topology", topology)
    returned = {"host_outcome": notes.get("host_outcome"), "topology": topology}
    return await _choir(trace, choir_input, record, seated(record), topology,
                        condition, arm, detail, returned, stance)


async def _deliberate(trace: RunTrace, question: str, condition: str, interactive: bool, arm: Arm,
                      detail: DetailLevel, stance: _StanceRun,
                      document: Held | None = None) -> tuple[dict[str, Any], bool]:
    """The run as before 6f.5. Returns (what run_complete carries, whether there is a valid
    Editor output to audit)."""
    horizon_preflight()
    if arm != "D0":  # refuse before any model call, whichever figures the Host casts
        dossier_preflight([f.figure_id for f in load_roster() if f.corpus == "built"], arm)
    ask = (lambda kind, payload: ask_user(trace, kind, payload)) if interactive else None
    if document is not None:
        trace.emit("document_read", "system", document.record.model_dump(mode="json"))
        if document.pictures is not None:  # the descriptions the asker sent back, as every seat gets them
            trace.emit("document_pictures", "system", document.pictures)
    decision = await host_decide(trace, question, ask=ask, boundary=True,
                                 document=document.given if document else None)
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
        last = {fid: (r, result) for (r, fid), result in sorted(ring.results.items())}
        editor = await run_ring_editor(trace, ring.choir_input, record, ring, names, detail,
                                       _points(trace, choir_input, cast, last))
        return {**returned, "choir": ring.summary, "editor": editor}, True
    stance.reached = "hub_and_spoke"  # one round, in parallel: the stance never applies
    choir = await hub_and_spoke(trace, choir_input, cast, condition, arm=arm)
    editor = await run_editor(trace, choir_input, record, choir, names,
                              degraded=choir.summary["run_outcome"] == "degraded", detail=detail,
                              points=_points(trace, choir_input, cast,
                                             {fid: (1, r) for fid, r in choir.results.items()}))
    return {**returned, "choir": choir.summary, "editor": editor}, True


def _points(trace: RunTrace, choir_input: ChoirInput, cast: list[str], last: dict[str, tuple[int, dict]]
            ) -> DocumentPoints | None:
    """With a document (V2.1), the points that count, numbered and recorded; without one, None."""
    if choir_input.document is None:
        return None
    points = numbered(cast, last)
    trace.emit("document_points", "system", {"points": points})
    return DocumentPoints(choir_input.document, points,
                          {fid: result["point_passages"] for fid, (_, result) in last.items()})


# ---------------------------------------------------------------- P12-A_01b: the solo arm (S2)

async def solo_run(trace: RunTrace, source_run_id: str, solo: str, arm: Arm = DEFAULT_ARM,
                   condition: str = "A") -> dict[str, Any]:
    cfg = check_solo(solo)  # before the trace is touched
    try:
        return await _audited(trace, lambda: _solo(trace, source_run_id, solo, cfg, arm, condition),
                              after=SOLO_AFTER)
    finally:  # synchronous, and once: a solo run never applies a stance
        trace.annotate("stance", _not_applied("solo"))


async def _solo(trace: RunTrace, source: str, solo: str, cfg: RoleConfig, arm: Arm,
                condition: str) -> tuple[dict[str, Any], bool]:
    """The source's frozen Host decisions, then a token-ring's round 1 alone, on the solo model."""
    trace.set_run_cap(SOLO_RUN_CAP_USD[solo], "solo")
    trace.annotate("solo", {"model": cfg.model, "reasoning_effort": cfg.reasoning_effort})
    horizon_preflight()
    choir_payload, record_payload, notes, host_events = load_host_only(source)
    choir_input, record = _rebuilt(source, choir_payload, record_payload)
    if record.scoring.topology != "token_ring":
        raise ReplayRefused(f"{source}: the Host chose {record.scoring.topology}, not a token-ring: "
                            "no solo arm")
    _replay_host(trace, source, choir_payload, record_payload, host_events)
    trace.annotate("topology", "solo")
    trace.emit("solo_arm", "system", {"name": solo, "model": cfg.model,
                                      "reasoning_effort": cfg.reasoning_effort})
    cast = seated(record)
    dossiers = dossier_preflight(cast, arm)
    trace.annotate("arm", arm)
    trace.emit("dossier_arm", "system", {"arm": arm, "dossiers": dossiers})
    pack = choir_input.fact_pack
    if pack is not None:  # the last event before the first figure turn, as in every run
        trace.emit("fact_pack_shown", "host", {"view_sha256": pack.view_sha256})
    trace.annotate("condition", condition)
    model = await vectors.on_model(vectors.get_model)
    # Exactly a token-ring's round 1 (choir.token_ring): the cast as oracle_cast, the arm, and here
    # the solo model for the figures' own calls.
    lanes = await run_lanes(trace, choir_input, cast, condition, model, oracle_cast=cast, arm=arm,
                            config=cfg)
    failed = [fid for fid in cast if lanes[fid]["outcome"] == "failed"]
    run_outcome = "complete" if not failed else "degraded" if len(failed) == 1 else "hard_fail"
    baseline = _baseline(trace, choir_input, cast, lanes, run_outcome, topology="solo")
    name, sha = trace.write_baseline(baseline)
    trace.emit("independent_baseline", "system", {
        "file": name, "sha256": sha,
        "figures": {fid: lanes[fid]["outcome"] for fid in cast}, "run_outcome": run_outcome})
    if len(failed) >= 2:
        raise ChoirHardFail(f"{len(failed)} figures failed: " + ", ".join(
            f"{fid} ({lanes[fid]['failure_class']})" for fid in failed),
            figures={fid: lanes[fid]["failure_class"] for fid in failed})
    if failed:
        trace.annotate("degraded", failed)
        trace.annotate("degraded_classes", {fid: lanes[fid]["failure_class"] for fid in failed})
    summary = {"topology": "solo", "run_outcome": run_outcome,
               "figures": {fid: lanes[fid]["outcome"] for fid in cast}, "baseline_sha256": sha}
    return {"host_outcome": notes.get("host_outcome"), "topology": "solo", "choir": summary}, True


# ---------------------------------------------------------------- P12-A_01b: the openings write-up (S3)

def _events_of(run_dir: Path) -> list[dict[str, Any]]:
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_openings_source(run_id: str, root: Path | None = None) -> dict[str, Any]:
    """Everything an openings run takes from its source, or ReplayRefused: a completed token-ring
    run (not host-only, hub, solo or openings) with a valid Editor output and every figure
    contributing in round 1. The figures' chunks are checked against today's in _openings."""
    if not RUN_ID.match(run_id or ""):
        raise ReplayRefused(f"{run_id!r} is not a run id")
    run_dir = (root or TRACES_DIR) / run_id
    if not (run_dir / "events.jsonl").is_file() or not (run_dir / "summary.json").is_file():
        raise ReplayRefused(f"{run_id}: no such run")
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    events = _events_of(run_dir)
    notes = summary.get("annotations") or {}
    if summary.get("status") != "complete":
        raise ReplayRefused(f"{run_id}: the run did not complete ({summary.get('status')})")
    done = next((e["payload"] for e in events if e["type"] == "run_complete"), {})
    if done.get("topology") != "token_ring" or notes.get("topology") != "token_ring" \
            or not (run_dir / "ring.json").is_file():
        raise ReplayRefused(f"{run_id}: not a token-ring run (topology "
                            f"{done.get('topology') or notes.get('topology')})")
    outputs = [e["payload"] for e in events if e["type"] == "editor_output"]
    if len(outputs) != 1 or not outputs[0].get("valid") or not (run_dir / "editor_input.json").is_file():
        raise ReplayRefused(f"{run_id}: no valid Editor output")
    baseline_bytes = (run_dir / BASELINE_FILE).read_bytes()
    baseline = json.loads(baseline_bytes)
    lost = [f["figure_id"] for f in baseline["figures"] if f["outcome"] != "contributed"]
    if lost:
        raise ReplayRefused(f"{run_id}: {', '.join(lost)} did not contribute in round 1")
    first = next(i for i, e in enumerate(events) if e.get("figure"))  # round 1 begins
    pre = [e for e in events[:first]
           if (e["role"] == "host" and e["type"] != "round_trip")
           or e["type"] in ("host_replayed", "dossier_arm")
           or (e["type"] == "fact_pack" and "stage" not in e["payload"])]  # P12-A_02
    round_1 = [e for e in events if e.get("figure") and e["role"] in ("figure", "oracle")
               and e.get("round") is None and e["type"] != "round_trip"]
    bound = {e["figure"]: e["payload"]["chunks_sha256"] for e in round_1 if e["type"] == "figure_bound"}
    contributions = {e["figure"]: e["payload"]["contribution"] for e in round_1
                     if e["type"] == "contribution"}
    choir = [e["payload"] for e in pre if e["type"] == "choir_input"]
    records = [e["payload"] for e in pre if e["type"] == "host_decision_record"]
    if len(choir) != 1 or len(records) != 1:
        raise ReplayRefused(f"{run_id}: {len(choir)} choir_input and {len(records)} "
                            "host_decision_record events before round 1")
    _pre_panel_packs(run_id, pre, choir[0])  # refused unless the pack the figures saw is recorded
    if set(bound) != set(baseline["cast"]) or set(contributions) != set(baseline["cast"]):
        raise ReplayRefused(f"{run_id}: round 1's figure events do not match its baseline")
    baseline_event = next(e["payload"] for e in events if e["type"] == "independent_baseline")
    return {"run_id": run_id, "dir": run_dir, "notes": notes, "pre": pre, "round_1": round_1,
            "bound": bound, "contributions": contributions, "choir_payload": choir[0],
            "record_payload": records[0], "baseline": baseline, "baseline_bytes": baseline_bytes,
            "baseline_event": baseline_event,
            "ring_editor_input": json.loads((run_dir / "editor_input.json").read_text(encoding="utf-8"))}


async def openings_run(trace: RunTrace, source_run_id: str) -> dict[str, Any]:
    """The Editor writes at the default detail: the openings run takes no other."""
    try:
        return await _audited(trace, lambda: _openings(trace, source_run_id))
    finally:  # synchronous, and once: an openings run never applies a stance
        trace.annotate("stance", _not_applied("openings"))


async def _openings(trace: RunTrace, source: str) -> tuple[dict[str, Any], bool]:
    """A debate's round 1, written up by the hub Editor: every check first, then the events."""
    horizon_preflight()
    src = load_openings_source(source)
    choir_input, record = _rebuilt(source, src["choir_payload"], src["record_payload"])
    cast = list(src["baseline"]["cast"])
    # The cited passages in full, rebuilt from the local corpora: each figure as a lane loads it,
    # its chunks first checked against the ones the source's round 1 read.
    model = await vectors.on_model(vectors.get_model)
    ring_cited = {f["figure_id"]: f.get("cited_passages") or []
                  for f in src["ring_editor_input"]["figures"]}
    passages = {}
    for fid in cast:
        figure = await vectors.on_model(hybrid.load_figure, fid, model, allow_build=False)
        now = figure["vectors"]["meta"]["chunks_sha256"]
        if now != src["bound"][fid]:
            raise ReplayRefused(f"{source}: {fid}'s chunks have changed since the run "
                                f"({src['bound'][fid][:12]}… then, {now[:12]}… now)")
        turn = load_stored_turn("contribution", src["contributions"][fid])
        assert isinstance(turn, Contribution)
        passages[fid] = editor_passages(turn, figure)
        mine = [_passage_block(p) for p in passages[fid]]
        if ring_cited.get(fid, [])[:len(mine)] != mine:
            raise ReplayRefused(f"{source}: {fid}'s rebuilt round 1 passages are not the ones its "
                                "ring Editor read")
    data = src["baseline_bytes"]
    baseline_sha = hashlib.sha256(data).hexdigest()
    # Only now does the new run record anything.
    trace.annotate("openings_of", source)
    trace.annotate("topology", "openings")
    # The Host's events and the pre-panel pack (role host, as a replay records it), then host_replayed
    # and dossier_arm, in source order.
    for e in src["pre"]:
        if e["type"] == "dossier_arm":
            trace.emit("openings_replayed", "system", {"source_run_id": source,
                                                      "baseline_sha256": baseline_sha})
            trace.annotate("arm", e["payload"]["arm"])
        trace.emit(e["type"], "host" if e["type"] == "fact_pack" else e["role"], e["payload"])
    for e in src["round_1"]:  # round 1's figure and Oracle events, payloads unchanged
        trace.emit(e["type"], e["role"], e["payload"], figure=e["figure"])
    name, sha = trace.write_baseline(src["baseline"])
    if sha != baseline_sha:  # json.dumps is deterministic: the copy is the source's bytes
        raise ReplayRefused(f"{source}: the baseline did not copy byte for byte")
    trace.emit("independent_baseline", "system", src["baseline_event"])
    names = {f.figure_id: f.name for f in load_roster()}
    summary = {"topology": "openings", "run_outcome": src["baseline"]["run_outcome"],
               "figures": {fid: "contributed" for fid in cast}, "baseline_sha256": sha}
    editor = await run_editor(trace, choir_input, record,
                              ChoirResult(summary, src["baseline"], passages), names,
                              degraded=False)
    return {"host_outcome": src["notes"].get("host_outcome"), "topology": "openings",
            "choir": summary, "editor": editor}, True
