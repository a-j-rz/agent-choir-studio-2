"""The Detective as every deliberation run's last step (6f.5; Decisions C4, L12, L13).

    await detective_step(trace)      # after a valid Editor output, in both topologies
    skip(trace, reason)              # one detective_skipped event when there is nothing to audit

The step is terminal and read-only. It reads the run's own folder and changes nothing in it
except the three files it writes once: detective_input.json, detective.json, convergence.json.
In order:

    1  compile the Detective input from the events written so far (named by events_upto_seq)
    2  the model pass on that input, through the run's own trace (role detective)
    3  the deterministic report with the model-pass section, built "after editor_output": the
       run has no status yet, so the report states none
    4  voice convergence, on the embedding model's one owner thread (K9)

A Detective failure never fails the run (L13). A failed or invalid model pass is recorded in
detective.json (model_pass failed or invalid, soft not assessed, the "not yet" statement kept).
If the deterministic report itself raises, a detective_error event records it and the run goes
on. Convergence failing is recorded the same way. An abort (CancelledError) is not caught: it
stays an abort, and no detective.json is written, so there is never a partial report.

Nothing here reaches any model: it is the last step, and its files are written after every other
seat has finished.
"""

import json
from typing import Any

from choir import convergence
from choir.detective import build_report, events_prefix, serialise
from choir.detective_input import insufficient_turns
from choir.detective_model import ledger_input, run_model_pass, with_comparison
from core.trace import RunTrace
from retrieval import vectors

ROLE = "detective"
AFTER = "editor_output"


def skip(trace: RunTrace, reason: str) -> None:
    """One detective_skipped event: there is nothing for the Detective to audit."""
    trace.emit("detective_skipped", ROLE, {"reason": reason})


async def detective_step(trace: RunTrace, after: str = AFTER) -> dict[str, Any]:
    """Returns a short record of what was written (for the caller's use, never a model's). after: the
    stage audited, as the report names it; a solo run, which has no Editor, gives its own."""
    run_dir = trace.dir
    _, upto_seq, _ = events_prefix(run_dir)

    # 1–2: the input, then the model pass. Neither failure stops the report.
    try:
        data = ledger_input(run_dir, upto_seq)
    except Exception as error:  # recorded below as a failed pass
        section: dict[str, Any] = {"status": "failed",
                                   "error": f"the input could not be compiled: {error!r}"}
    else:
        name, sha = trace.write_detective_input(data)
        trace.emit("detective_input", ROLE, {"file": name, "sha256": sha,
                                             "events_upto_seq": upto_seq})
        try:
            section = await run_model_pass(trace, data, insufficient_turns(run_dir, upto_seq))
            section = with_comparison(section, json.loads(data), run_dir)
        except Exception as error:  # run_model_pass records model failures; this is anything else
            section = {"status": "failed", "input_sha256": sha, "error": repr(error)}
        section = {**section, "input_events_upto_seq": upto_seq}

    # 3: the deterministic report. If even this raises, the run still goes on.
    record: dict[str, Any] = {"model_pass": section.get("status")}
    try:
        report = build_report(run_dir, section, after=after)
        name, sha = trace.write_detective(serialise(report))
    except Exception as error:
        trace.emit("detective_error", ROLE, {"stage": "report", "error": repr(error)})
        record["report"] = None
    else:
        level = report["run_level"]
        trace.emit("detective_report", ROLE, {
            "file": name, "sha256": sha, "model_pass": section.get("status"),
            "hard": level["hard_findings"], "soft": level["soft"],
            "events_upto_seq": report["run"]["events_upto_seq"]})
        record["report"] = sha

    # 4: convergence, every use of the embedding model on its one owner (K9).
    try:
        model = await vectors.on_model(vectors.get_model)
        measured = await vectors.on_model(convergence.measure, run_dir,
                                          convergence.passages_embedder(model),
                                          convergence.embedder_name())
        name, sha = trace.write_convergence(serialise(measured))
    except Exception as error:
        trace.emit("detective_error", ROLE, {"stage": "convergence", "error": repr(error)})
        record["convergence"] = None
    else:
        trace.emit("convergence_report", ROLE, {
            "file": name, "sha256": sha,
            "events_upto_seq": measured["run"]["events_upto_seq"]})
        record["convergence"] = sha
    return record
