"""The failure a run ended on, named for summary.json (8a; schema 8).

    describe_failure(exc, trace) -> {"stage", "role", "figure", "class", "error", "figures"}

core.runner.run_work records it as the `failure` annotation on every failed run, before
run_failed. It is pure: it reads nothing but the run's own events.jsonl, and it never raises.
What it cannot classify is stage "unknown". It changes no outcome: the run has already failed.

    exception                                stage          role        class
    RuntimeError from horizon_preflight      preflight      system      horizon_preflight
    HostTriageInvalid / HostGuardTripped     host_triage    host        invalid / guard_tripped
    HostScoreInvalid                         host_score     host        invalid
    HostCastInvalid                          host_cast      host        invalid
    ResearcherFailed                         researcher     researcher  researcher_failed
    ChoirHardFail                            choir          figure      hard_fail (+ figures)
    EditorInvalid                            editor         editor      invalid, or
                                                                        transient_exhausted /
                                                                        non_transient (call error)
    TransientExhausted or an openai error    host_triage / host_score / host_cast, from the last
    from a Host call                         host_bound / host_score_bound / host_cast_bound
                                                            host        transient_exhausted /
                                                                        non_transient
    anything else                            unknown        the last round_trip_failed's role,
                                                            else system; class other

Exceptions are recognised by class name and module, so core imports nothing from host/ or
choir/. A Host call's error is recognised by the last round_trip_failed event: role host.

8b, first of all: BudgetExhausted (D1: the run's cap, source run_cap; the account's quota, source
account_quota) is class budget_exhausted, its stage the one that was running when it fired (from
the last budget_exhausted event: a figure or the Oracle → choir; the Host → its last *_bound;
host_intervention → intervention; the Researcher → researcher, or intervention when staged so;
the Editor → editor), with source, spent_usd (the run's final spend), cap_usd and overshoot_usd
(spend beyond the cap: up to four lanes can be in flight when it is crossed). Then
FigureInternalError (D2: a bug in our own code inside a lane): stage choir, internal_error, the
figure named.
"""

import json
import traceback
from pathlib import Path
from typing import Any

import openai

HOST_STAGES = {"host_bound": "host_triage", "host_score_bound": "host_score",
               "host_cast_bound": "host_cast"}
_BY_CLASS = {  # (module, class name) → (stage, role, class)
    ("host.triage", "HostTriageInvalid"): ("host_triage", "host", "invalid"),
    ("host.triage", "HostGuardTripped"): ("host_triage", "host", "guard_tripped"),
    ("host.score", "HostScoreInvalid"): ("host_score", "host", "invalid"),
    ("host.cast", "HostCastInvalid"): ("host_cast", "host", "invalid"),
    ("host.run", "ResearcherFailed"): ("researcher", "researcher", "researcher_failed"),
    ("choir.hub_and_spoke", "ChoirHardFail"): ("choir", "figure", "hard_fail"),
    ("choir.editor", "EditorInvalid"): ("editor", "editor", "invalid"),
}


def _is(exc: BaseException, module: str, name: str) -> bool:
    return any(c.__module__ == module and c.__name__ == name for c in type(exc).__mro__)


def _events(trace) -> list[dict[str, Any]]:
    path = Path(trace.dir) / "events.jsonl"
    try:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()]
    except (OSError, ValueError):
        return []


def _call_class(error: BaseException | None) -> str | None:
    """transient_exhausted / non_transient for a model call's error; None if it is not one."""
    if error is None:
        return None
    if _is(error, "core.llm", "TransientExhausted"):
        return "transient_exhausted"
    if isinstance(error, openai.OpenAIError):
        return "non_transient"
    return None


def _from_preflight(exc: BaseException) -> bool:
    if not isinstance(exc, RuntimeError):
        return False
    frames = [f.name for f in traceback.extract_tb(exc.__traceback__)]
    return "horizon_preflight" in frames or str(exc).startswith("horizon preflight:")


BUDGET_STAGES = {"figure": "choir", "oracle": "choir", "host_intervention": "intervention",
                 "researcher": "researcher", "editor": "editor", "detective": "detective"}


def _budget(exc: BaseException, trace, out: dict[str, Any]) -> dict[str, Any]:
    events = _events(trace)
    stopped = [e for e in events if e.get("type") == "budget_exhausted"]
    last = stopped[-1] if stopped else {}
    role = getattr(exc, "role", None) or last.get("role") or "system"
    if role == "host":
        bound = [e["type"] for e in events if e.get("type") in HOST_STAGES]
        stage = HOST_STAGES[bound[-1]] if bound else "unknown"
    elif role == "researcher" and (last.get("payload") or {}).get("stage") == "intervention":
        stage = "intervention"
    else:
        stage = BUDGET_STAGES.get(role, "unknown")
    cap = getattr(exc, "cap_usd", None)
    spent = getattr(trace, "spent_usd", None)
    if spent is None:
        spent = getattr(exc, "spent_usd", None)
    overshoot = (round(max(0.0, spent - cap), 8) if spent is not None and cap is not None
                 else None)
    return {**out, "stage": stage, "role": role,
            "figure": getattr(exc, "figure", None) or last.get("figure"),
            "class": "budget_exhausted", "source": getattr(exc, "source", None),
            "spent_usd": None if spent is None else round(spent, 8), "cap_usd": cap,
            "overshoot_usd": overshoot}


def _describe(exc: BaseException, trace) -> dict[str, Any]:
    out = {"stage": "unknown", "role": "system", "figure": None, "class": "other",
           "error": repr(exc), "figures": None}
    if _is(exc, "core.llm", "BudgetExhausted"):  # 8b (D1): first, before every other mapping
        return _budget(exc, trace, out)
    if _is(exc, "choir.hub_and_spoke", "FigureInternalError"):  # 8b (D2)
        return {**out, "stage": "choir", "role": "figure",
                "figure": getattr(exc, "figure_id", None), "class": "internal_error"}
    if _from_preflight(exc):
        return {**out, "stage": "preflight", "class": "horizon_preflight"}
    for (module, name), (stage, role, cls) in _BY_CLASS.items():
        if _is(exc, module, name):
            out.update(stage=stage, role=role, **{"class": cls})
            if name == "ResearcherFailed":
                reasons = getattr(getattr(exc, "cause", None), "reasons", None)
                if reasons:
                    out["error"] = f"{exc!r} · reasons {list(reasons)}"
            elif name == "ChoirHardFail":
                out["figures"] = dict(getattr(exc, "figures", None) or {})
            elif name == "EditorInvalid":
                cause = _call_class(exc.__cause__)
                if cause:
                    out["class"] = cause
            return out
    events = _events(trace)
    failed = [e for e in events if e.get("type") == "round_trip_failed"]
    call = _call_class(exc)
    if call and failed and failed[-1].get("role") == "host":
        bound = [e["type"] for e in events if e.get("type") in HOST_STAGES]
        if bound:
            return {**out, "stage": HOST_STAGES[bound[-1]], "role": "host", "class": call}
    if failed:
        out.update(role=failed[-1].get("role") or "system", figure=failed[-1].get("figure"))
    return out


def describe_failure(exc: BaseException, trace) -> dict[str, Any]:
    """The failure annotation. Never raises: anything that goes wrong here is stage unknown."""
    try:
        return _describe(exc, trace)
    except Exception as error:  # noqa: BLE001 — a record must never fail the recording
        return {"stage": "unknown", "role": "system", "figure": None, "class": "other",
                "error": f"{exc!r} (describe_failure: {error!r})", "figures": None}
