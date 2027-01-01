"""The failure a run ended on, named for summary.json (8a; schema 8).

    describe_failure(exc, trace) -> {"stage", "role", "figure", "class", "error", "figures", "where"}

core.runner.run_work records it as the `failure` annotation on every failed run, before
run_failed. It is pure: it reads nothing but the run's own events.jsonl and the exception's
traceback, and it never raises. What it cannot place is stage "unknown". It changes no outcome:
the run has already failed. `where` is set on every annotation, so the shape is fixed: null except
for our own crash (below).

    exception                                stage          role        class
    RuntimeError from horizon_preflight      preflight      system      horizon_preflight
    ReplayRefused (choir.deliberation: the   preflight      system      replay_refused
    source is not a completed host-only
    run that proceeded; R10)
    HostTriageInvalid / HostGuardTripped     host_triage    host        invalid / guard_tripped
    HostScoreInvalid                         host_score     host        invalid
    HostCastInvalid                          host_cast      host        invalid
    ResearcherFailed                         researcher     researcher  researcher_failed
    ChoirHardFail                            choir          figure      hard_fail (+ figures)
    EditorInvalid                            editor         editor      invalid, or
                                                                        transient_exhausted /
                                                                        non_transient (call error)
    WriterInvalid (V2.1; a run of its own)   writer         writer      invalid
    TransientExhausted or an openai error    host_triage / host_score / host_cast, from the last
    from a Host call                         host_bound / host_score_bound / host_cast_bound
                                                            host        transient_exhausted /
                                                                        non_transient
    an exception that is not a model call's  from its       the role its stage names (below);
    error (our own crash; O38, P11-A)        traceback      for choir and unknown, the last
                                             (below)        round_trip_failed's role, else system;
                                                            class internal_error, with where
    a model call's error from no Host call   unknown        the last round_trip_failed's role,
                                                            else system; class other

A refused replay (R10, P11-A_07) is named by its class, before any model call: until summary schema
16 it fell through to our own crash (internal_error, stage choir, where set).

Our own crash (O38): an exception no mapping above names and that is not a model call's error is
class internal_error (the lanes' name for our bugs, D2). `where` is the innermost traceback frame
inside this repository, "path:line in function", the path repo-relative (never absolute, never the
virtualenv). The stage is read from the traceback, innermost frame outward, by module; the first
frame listed decides:

    host/triage.py → host_triage     host/score.py → host_score     host/cast.py → host_cast
    host/intervention.py → intervention                             research/ → researcher
    choir/editor* → editor           choir/detective* → detective   choir/writer* → writer
    choir/describer* → describer
    any other choir/ → choir

Frames anywhere else (core/, retrieval/, epistemic/, scripts/, host/run.py, …) are passed over;
when no frame is listed the stage is unknown. The role follows a stage that names one: host_triage,
host_score, host_cast and intervention → host; researcher, editor, detective, writer and describer → themselves. For
choir and unknown it is the last round_trip_failed's role, else system.

Exceptions are recognised by class name and module, so core imports nothing from host/ or
choir/. A Host call's error is recognised by the last round_trip_failed event: role host.

8b, first of all: BudgetExhausted (D1: the run's cap, source run_cap; the account's quota, source
account_quota) is class budget_exhausted, its stage the one that was running when it fired (from
the last budget_exhausted event: a figure or the Oracle → choir; the Host → its last *_bound;
host_intervention → intervention; the Researcher → researcher, or intervention when staged so;
the Editor → editor; the Detective, the Writer and the describer → themselves), with source, spent_usd (the run's final spend), cap_usd and overshoot_usd
(spend beyond the cap: up to four lanes can be in flight when it is crossed). Then
FigureInternalError (D2: a bug in our own code inside a lane): stage choir, internal_error, the
figure named, and `where` read by the same frame rule from the wrapped exception's own traceback
(its __cause__: the lane's error, raised where our code broke).
"""

import json
import traceback
from pathlib import Path
from typing import Any

import openai

ROOT = Path(__file__).resolve().parent.parent
HOST_STAGES = {"host_bound": "host_triage", "host_score_bound": "host_score",
               "host_cast_bound": "host_cast"}
# Our own crash (O38): a traceback frame's repo-relative path → its stage, the first prefix that
# matches. Order matters: the two choir/ modules before the rest of choir/.
FRAME_STAGES = (("host/triage.py", "host_triage"), ("host/score.py", "host_score"),
                ("host/cast.py", "host_cast"), ("host/intervention.py", "intervention"),
                ("research/", "researcher"), ("choir/editor", "editor"),
                ("choir/detective", "detective"), ("choir/writer", "writer"), ("choir/describer", "describer"), ("choir/", "choir"))
_BY_CLASS = {  # (module, class name) → (stage, role, class)
    # R10 (P11-A_07): a refused replay is a refusal, not our own crash in the Choir; where stays null
    ("choir.deliberation", "ReplayRefused"): ("preflight", "system", "replay_refused"),
    ("host.triage", "HostTriageInvalid"): ("host_triage", "host", "invalid"),
    ("host.triage", "HostGuardTripped"): ("host_triage", "host", "guard_tripped"),
    ("host.score", "HostScoreInvalid"): ("host_score", "host", "invalid"),
    ("host.cast", "HostCastInvalid"): ("host_cast", "host", "invalid"),
    ("host.run", "ResearcherFailed"): ("researcher", "researcher", "researcher_failed"),
    ("choir.hub_and_spoke", "ChoirHardFail"): ("choir", "figure", "hard_fail"),
    ("choir.editor", "EditorInvalid"): ("editor", "editor", "invalid"),
    ("choir.writer", "WriterInvalid"): ("writer", "writer", "invalid"),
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


def _repo_frames(exc: BaseException) -> list[tuple[str, int, str]]:
    """(repo-relative path, line, function) of each traceback frame inside this repository,
    innermost first. A frame of the virtualenv, the standard library or no file is left out."""
    frames = []
    for frame in reversed(traceback.extract_tb(exc.__traceback__)):
        path = Path(frame.filename)
        if not path.is_absolute() or not path.is_file():
            continue
        try:
            rel = path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            continue
        if not rel.startswith(".venv/"):
            frames.append((rel, frame.lineno, frame.name))
    return frames


# The role a mapped stage names (P11-A); choir and unknown name none.
STAGE_ROLES = {"host_triage": "host", "host_score": "host", "host_cast": "host",
               "intervention": "host", "researcher": "researcher", "editor": "editor",
               "detective": "detective", "writer": "writer", "describer": "describer"}


def _where(frames: list[tuple[str, int, str]]) -> str | None:
    """The innermost repo frame as "path:line in function", or None."""
    return f"{frames[0][0]}:{frames[0][1]} in {frames[0][2]}" if frames else None


def _stage_of(frames: list[tuple[str, int, str]]) -> str:
    """The stage of the innermost frame FRAME_STAGES lists; unknown when none is listed."""
    for rel, _, _ in frames:
        for prefix, stage in FRAME_STAGES:
            if rel.startswith(prefix):
                return stage
    return "unknown"


BUDGET_STAGES = {"figure": "choir", "oracle": "choir", "host_intervention": "intervention",
                 "researcher": "researcher", "editor": "editor", "detective": "detective",
                 "writer": "writer", "describer": "describer"}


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
           "error": repr(exc), "figures": None, "where": None}
    if _is(exc, "core.llm", "BudgetExhausted"):  # 8b (D1): first, before every other mapping
        return _budget(exc, trace, out)
    if _is(exc, "choir.hub_and_spoke", "FigureInternalError"):  # 8b (D2)
        return {**out, "stage": "choir", "role": "figure",
                "figure": getattr(exc, "figure_id", None), "class": "internal_error",
                "where": _where(_repo_frames(exc.__cause__)) if exc.__cause__ else None}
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
    if call is None:  # O38: not a model call's error, and nothing above names it: our own crash
        frames = _repo_frames(exc)
        stage = _stage_of(frames)
        out.update(stage=stage, **{"class": "internal_error"}, where=_where(frames))
        if stage in STAGE_ROLES:  # the role follows a mapped stage; choir and unknown keep the rule
            out["role"] = STAGE_ROLES[stage]
    return out


def describe_failure(exc: BaseException, trace) -> dict[str, Any]:
    """The failure annotation. Never raises: anything that goes wrong here is stage unknown."""
    try:
        return _describe(exc, trace)
    except Exception as error:  # noqa: BLE001 — a record must never fail the recording
        return {"stage": "unknown", "role": "system", "figure": None, "class": "other",
                "error": f"{exc!r} (describe_failure: {error!r})", "figures": None, "where": None}
