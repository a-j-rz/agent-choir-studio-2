"""A deliberation run: the Host, then the Choir in the topology the Host's score chose (K1, K9).

    host_decide → not proceed: the Host's outcome, as host_run returns it
                → token_ring: the ring (rounds, the stop), then the token-ring Editor (6c;
                  Decisions L8) on a complete or degraded ring, never after a hard fail
                → hub_and_spoke: four lanes over the cast, then the independent baseline,
                  then the Editor (K10): it runs on a complete or degraded Choir, never after
                  a Choir hard fail (which has already raised) or an unbuilt topology

Interactive (5e; Decisions K8, J7), the run pauses for the asker: a clarifying question, the
correction boundary (always, before any figure turn; unattended it is recorded auto_accepted),
and, when call 1's posture is normative or mixed and the Choir is about to run, "Before we go on,
what do you think?". The view is recorded in the trace only: no seat reads it in Phase 5 (K8).

The fact pack (7b.1): when the Host's ChoirInput carries one, fact_pack_shown (its view hash) is
emitted immediately before the first figure turn, after any pause; from then the pack is frozen.

The Detective (6f.5; C4, L13) is the last step of every run that reaches a valid Editor output,
in both topologies: choir.detective_step. A run with nothing to audit (it ended at the Host, the
Choir hard-failed, the Editor's output was invalid, or anything else failed first) gets one
detective_skipped event with the reason, and fails or returns exactly as before.
"""

from pathlib import Path
from typing import Any

from choir.detective_step import detective_step, skip
from choir.editor import EditorInvalid, run_editor, run_ring_editor
from choir.hub_and_spoke import ChoirHardFail
from choir.hub_and_spoke import hub_and_spoke
from choir.token_ring import token_ring
from core import pause
from core.llm import BudgetExhausted
from core.pause import ask_user
from core.trace import RunTrace
from epistemic import horizon
from host.cast import load_roster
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


async def deliberation_run(trace: RunTrace, question: str, condition: str = "A",
                           interactive: bool = False) -> dict[str, Any]:
    try:
        returned, audit = await _deliberate(trace, question, condition, interactive)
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


async def _deliberate(trace: RunTrace, question: str, condition: str,
                      interactive: bool) -> tuple[dict[str, Any], bool]:
    """The run as before 6f.5. Returns (what run_complete carries, whether there is a valid
    Editor output to audit)."""
    horizon_preflight()
    ask = (lambda kind, payload: ask_user(trace, kind, payload)) if interactive else None
    decision = await host_decide(trace, question, ask=ask, boundary=True)
    if decision.choir_input is None:
        return decision.returned, False
    scoring = decision.scored.scoring
    cast = list(decision.cast.record.output.selected)
    if ask is not None and decision.triaged.output.factual_posture in ("normative", "mixed"):
        await ask("view", {"question": VIEW_QUESTION})  # recorded in the trace; no seat reads it
    names = {f.figure_id: f.name for f in load_roster()}
    pack = decision.choir_input.fact_pack
    if pack is not None:  # the last event before the first figure turn: the pack is frozen
        trace.emit("fact_pack_shown", "host", {"view_sha256": pack.view_sha256})
    if scoring.topology == "token_ring":
        ring = await token_ring(trace, decision.choir_input, cast, condition)
        # 7c: the ChoirInput the ring ended with, appended facts included if it intervened.
        editor = await run_ring_editor(trace, ring.choir_input, decision.record, ring, names)
        return {**decision.returned, "choir": ring.summary, "editor": editor}, True
    choir = await hub_and_spoke(trace, decision.choir_input, cast, condition)
    editor = await run_editor(trace, decision.choir_input, decision.record, choir, names,
                              degraded=choir.summary["run_outcome"] == "degraded")
    return {**decision.returned, "choir": choir.summary, "editor": editor}, True
