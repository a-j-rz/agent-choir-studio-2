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
"""

from pathlib import Path
from typing import Any

from choir.editor import run_editor, run_ring_editor
from choir.hub_and_spoke import hub_and_spoke
from choir.token_ring import token_ring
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
    horizon_preflight()
    ask = (lambda kind, payload: ask_user(trace, kind, payload)) if interactive else None
    decision = await host_decide(trace, question, ask=ask, boundary=True)
    if decision.choir_input is None:
        return decision.returned
    scoring = decision.scored.scoring
    cast = list(decision.cast.record.output.selected)
    if ask is not None and decision.triaged.output.factual_posture in ("normative", "mixed"):
        await ask("view", {"question": VIEW_QUESTION})  # recorded in the trace; no seat reads it
    names = {f.figure_id: f.name for f in load_roster()}
    if scoring.topology == "token_ring":
        ring = await token_ring(trace, decision.choir_input, cast, condition)
        editor = await run_ring_editor(trace, decision.choir_input, decision.record, ring, names)
        return {**decision.returned, "choir": ring.summary, "editor": editor}
    choir = await hub_and_spoke(trace, decision.choir_input, cast, condition)
    editor = await run_editor(trace, decision.choir_input, decision.record, choir, names,
                              degraded=choir.summary["run_outcome"] == "degraded")
    return {**decision.returned, "choir": choir.summary, "editor": editor}
