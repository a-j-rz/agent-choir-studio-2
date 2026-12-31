"""Run one deliberation from the command line: the Host, then the Choir, then the Editor.

    python -m scripts.run_deliberation --prepare          # no model calls: build missing vector caches
    python -m scripts.run_deliberation --check            # no model calls: would a run load every figure?
    python -m scripts.run_deliberation "<question>"       # live: --check, then one deliberation run
    python -m scripts.run_deliberation --auto "<question>"   # live, unattended: no pause
    python -m scripts.run_deliberation --scripted-answers "<text>" "<question>"
                                                          # live, every pause answered by a fixed protocol
    python -m scripts.run_deliberation --host-only "<question>" --scripted-answers "<text>"
                                                          # live: the Host alone, then the run ends
    python -m scripts.run_deliberation --replay-host RUN_ID --arm D0|D1|adopted
                                                          # live: the Choir on a host-only run's decisions
    … [--detail one_paragraph|three_paragraphs|short_essay] # P10-G: the answer's length
    … [--stance collegiate|adversarial]                     # P11-A_02: the debate's stance
    … [--run-cap USD] [--role-timeout ROLE=SECONDS …]       # 8b: run-scoped fault flags
    python -m scripts.run_deliberation --replay-host RUN_ID --arm adopted --solo terra|astra
                                                          # live: the four alone, blind (P12-A_01b)
    python -m scripts.run_deliberation --openings-of RUN_ID
                                                          # live: a debate's round 1, written up
    … "<question>" --document FILE                          # V2.1: live, with a .docx or .pptx for the panel to judge
    … --document FILE --describe-pictures                  # its pictures described first, shown here, and used if you say so
    … --checked                                            # P12-A_06: the caller ran --check; this run skips it

P9-D_12 (the dossier A/B): --host-only runs choir.deliberation.host_only_run (the Host, the
correction boundary answered by the script, no Choir); --replay-host runs replay_run on that run's
frozen Host events (every role-host event but round_trip, re-emitted unchanged), in arm D0 (no
dossier) or D1 (the figures' dossiers), asking no pause. A plain run's arm is `adopted` (P9-D_14,
Decisions O80: the dossiers in dossiers/ADOPTED.json), or the one --arm names.

P10-G: --detail is how much of the deliberation the Editor's answer carries (choir.editor.DetailLevel;
one_paragraph when not given), for a plain run or a replay; --host-only has no Editor and refuses it.
P11-A_02: --stance is the debate's stance (choir.figure_turn.Stance; collegiate when not given), for a
plain run or a replay, so a set's arms can replay one frozen Host decision; --host-only refuses it.

P12-A_01b: --solo (with --replay-host and --arm) runs choir.deliberation.solo_run: the four seated
figures alone and blind on a host-only run that proceeded to a token-ring, on core.config.SOLO's model;
it refuses --stance and --detail (there is no debate and no Editor) and --run-cap (its cap is the solo
model's own). --openings-of runs choir.deliberation.openings_run: a completed token-ring run's round 1,
written up by the hub Editor; it takes no --arm, --stance, --detail or --solo. parse_args(argv) is the
command line's whole check, and scripts.phase12 proves its own command lines against it.

P12-A_06: --checked says the caller ran --check, so this run skips it and prints `check: skipped (the
caller ran it)`. It goes only with --host-only, --replay-host or --openings-of, never with a plain run
or --check. Everything the run itself checks stays: the Horizon pre-flight, the dossier pins, and each
lane's load with allow_build=False, so a missing or stale cache still fails the run and is never built.

8b (§4): --run-cap sets this run's spend cap (D1) and --role-timeout one role's request timeout,
both on the run's own trace (global config is never changed). Every flag used is recorded in the
run's `fault_injection` annotation; a run with no flags has none.

It adds no run logic: a live run is choir.deliberation.deliberation_run (condition A) through
core.runner.relay, as host_probe runs host_run. A run that reaches a valid Editor output ends
with the Detective (6f.5). After the relay ends, the run report is rendered from the run folder
alone to traces/<run_id>/report.html, and its path printed. --prepare and --check make no model calls and
write no trace; they need the embedding model in the local Hugging Face cache (vector_probe
--download). --check is the guard before any paid call: the Horizon pre-flight, then, for every
built figure, the exact load a run's lane makes (allow_build=False). A live run is one run,
never retried, whatever happens.

A live run is interactive (5e; Decisions K8): when it pauses (a clarifying question, the
correction boundary, "Before we go on, what do you think?") the question is shown here and the
answer typed here. At the boundary, Enter accepts the Host's first four, 2 its second where it named
one (P10-J), and any other text is a correction; for the view, Enter
skips. --auto runs unattended: the boundary is recorded auto_accepted, a clarify ends the run.
"""

import argparse
import asyncio
from functools import partial
import json
from pathlib import Path
import sys
import time
from typing import Any

from choir.deliberation import (DEFAULT_ARM, deliberation_run, horizon_preflight, host_only_run,
                                openings_run, replay_run, solo_run)
from choir.editor import DEFAULT_DETAIL, DETAIL_LEVELS
from choir.figure_turn import DEFAULT_STANCE, STANCES
from core import pause
from core.events import Event
from core.config import SOLO
from core.runner import relay
from core.trace import TRACES_DIR
from document.carry import DETAIL, OTHER_LENGTH, DocumentPromptRefused, Held, check_frozen, load, with_pictures
from host.cast import SEARCH_PASSAGES, load_roster, roster_input
from host.cast import _search_all as cast_search_all
from host.records import cast_text_format, seated
from retrieval import hybrid, vectors
from retrieval.tools import my_works


def line(event: Event, document: bool = False) -> str:
    """document (V2.1): the run has one, so nothing that may hold its words is printed."""
    p = event.payload
    if event.type == "round_trip":
        d = (f"{p['latency_s']}s · in {p['input_tokens']} / out {p['output_tokens']} "
             f"(reasoning {p['reasoning_tokens']}) · ${p['est_cost_usd']:.6f}"
             + (" · OFFLINE CANNED" if p.get("offline_canned") else ""))
    elif event.type in ("host_bound", "host_score_bound", "host_cast_bound"):
        d = f"{p['prompt_file']} sha256 {p['prompt_sha256'][:12]}… · {p['role_config']}"
    elif event.type == "host_scoring":
        d = f"totals {p['unit_totals']} · governing unit {p['governing_unit']} · {p['rule']} · {p['score_status']}"
    elif event.type == "intervention_check":  # 7c: the Host's check after a ring round
        out = p.get("output") or {}
        d = (f"round {p['round']} · {'yes' if out.get('intervene') else 'no'}"
             if p["status"] == "ok" else f"round {p['round']} · {p['status']} (counts as no)")
    elif event.type == "substrate_changed":
        added = ", ".join(p["fact_ids_added"]) or "none"
        d = f"after round {p['after_round']} · facts added {added} · ids {p['id_mapping']}"
    elif event.type == "intervention_failed":
        d = f"round {p['round']} · {', '.join(p['reasons'])} · the facts did not change"
    else:
        d = "" if document else json.dumps(p, ensure_ascii=False)[:200]
    return f"#{event.seq:<3} {event.type:<22} {event.role:<7} {d}"


PAGE = "http://127.0.0.1:8000/view"  # where the page is, once uvicorn runs as the README has it
CHECK_QUERY = "What makes a life go well?"  # --check's corpus search; any question will do


def built_figures() -> list[str]:
    return [f.figure_id for f in load_roster() if f.corpus == "built"]


def local_model(say=print):
    """The embedding model from the local cache, or None after saying why."""
    try:
        return vectors.get_model()
    except Exception as error:  # noqa: BLE001 — any load failure means no run can embed
        say(f"embedding model unavailable locally: {error!r}\n"
            "fetch it once with: python -m scripts.vector_probe --download")
        return None


def prepare(figures: list[str] | None = None) -> int:
    """Build any missing or stale vector cache for every built figure, or for those named
    (scripts.build_books). No model calls."""
    model = local_model()
    if model is None:
        return 1
    for figure_id in built_figures() if figures is None else figures:
        started = time.perf_counter()
        figure = hybrid.load_figure(figure_id, model, allow_build=True)
        cache = figure["cache"]
        status = "already present" if cache["status"] == "hit" else f"built now ({cache['reason']})"
        print(f"{figure_id:<20} {len(figure['chunks']):>5} chunks · cache {status} · "
              f"chunks_sha256 {figure['vectors']['meta']['chunks_sha256']} · "
              f"{time.perf_counter() - started:.1f} s")
    return 0


def find_problems(say) -> list[str] | None:
    """Would a run load every figure? The Horizon pre-flight, each lane's load, what list_my_works
    reads from each Manifest, and the cast call's roster input, schema and corpus search. No
    model calls. `say` gets each progress line as it comes. Returns what would stop a run, or
    None when there is no embedding model to check with (`say` has then been told why)."""
    problems = []
    try:
        horizon_preflight()
    except RuntimeError as error:
        problems.append(str(error))
    model = local_model(say)
    if model is None:
        return None
    for figure_id in built_figures():
        try:
            figure = hybrid.load_figure(figure_id, model, allow_build=False)
        except Exception as error:  # noqa: BLE001 — every failure is reported, then the check fails
            problems.append(f"{figure_id}: {type(error).__name__}: {error}")
            continue
        try:
            my_works(figure["manifest"])  # what list_my_works reads, in every figure turn
        except Exception as error:  # noqa: BLE001
            problems.append(f"{figure_id}: list_my_works: {type(error).__name__}: {error}")
        say(f"{figure_id:<20} {len(figure['chunks']):>5} chunks · cache {figure['cache']['status']}")
    try:
        roster = load_roster()
        roster_input(roster)  # what the Host's cast call (call 3) is given about the roster
        cast_text_format([f.figure_id for f in roster])  # and the schema it must answer in
        # and the corpus search it makes first (Phase 9 step 4), on the real corpora
        found = cast_search_all(CHECK_QUERY, [f.figure_id for f in roster if f.corpus == "built"])
        for fid, r in found.items():  # O40: each figure named, with what is wrong
            n = len(r["passages"])
            if n != SEARCH_PASSAGES:
                problems.append(f"cast corpus search: {fid}: {n} passages found, "
                                f"{SEARCH_PASSAGES} expected")
            blank = sum(1 for p in r["passages"] if not p["preview"])
            if blank:
                problems.append(f"cast corpus search: {fid}: {blank} of {n} passages have an "
                                "empty preview")
    except Exception as error:  # noqa: BLE001
        problems.append(f"cast input: {type(error).__name__}: {error}")
    return problems


def check() -> int:
    """find_problems for the terminal (the page asks it through app.py's /ask/ready)."""
    problems = find_problems(print)
    if problems is None:
        return 1
    for problem in problems:
        print(f"FAIL  {problem}")
    print("check: ok" if not problems else f"check: FAILED ({len(problems)})")
    return 0 if not problems else 1


def show(asked: dict, kind: str) -> str:
    """What the asker sees at a pause, and the prompt for their answer."""
    bar = "=" * 72
    lines = [bar]
    if kind == "clarify":
        lines += ["THE HOST ASKS (answer, then Enter):", "", f"  {asked['question']}"]
        prompt = "your answer> "
    elif kind == "correction":
        lines += ["THE CORRECTION BOUNDARY: is this the question you meant?", "",
                  f"  question   {asked['canonical_question']}",
                  f"  answered   {asked['answer_criterion']}",
                  f"  topology   {asked['topology']} · {asked['rule']}",
                  f"  cast       {', '.join(asked['cast'])}"]
        if asked.get("alternates"):  # P10-J: the Host's second four
            lines += [f"  2          {', '.join(asked['alternates'])}", "",
                      "Enter asks the first four; 2 asks the second; or type a correction, then Enter."]
        else:
            lines += ["", "Enter accepts; or type a correction, then Enter."]
        prompt = "accept or correct> "
    else:
        lines += [asked["question"], "(recorded in the trace only; no figure reads it. Enter skips.)"]
        prompt = "your view> "
    print("\n".join(lines + [bar]), flush=True)
    return prompt


async def read_answer(kind: str, asked: dict) -> object:
    """The asker's answer, read without blocking the event loop. At the boundary, typed text is
    shown back and sent as a correction only on "y" or "yes"; anything else returns to the
    boundary prompt, where Enter still accepts."""
    prompt = show(asked, kind)
    while True:
        text = (await asyncio.to_thread(input, prompt)).strip()
        if kind == "clarify":
            if text:
                return text
            print("an answer is needed (the run waits)")
        elif kind == "view":
            return text
        elif not text:
            return {"accept": True}
        elif text == "2" and asked.get("alternates"):
            return {"accept": True, "cast": "alternates"}
        else:
            print(f'  your correction: "{text}"')
            confirm = (await asyncio.to_thread(input, "Correct the question with this? [y/N] "))
            if confirm.strip().lower() in ("y", "yes"):
                return {"correction": text}
            print("  not sent. Enter accepts the question; or type a correction.")


def scripted_answer(kind: str, clarify_text: str) -> object:
    """The fixed protocol --scripted-answers stands in for: a clarify gets `clarify_text`, the
    correction boundary is accepted, the view question is skipped. Never a correction."""
    if kind == "clarify":
        return clarify_text
    if kind == "correction":
        return {"accept": True}
    if kind == "view":
        return ""
    raise ValueError(f"unknown pause kind {kind!r}")


async def scripted_pause(event: Event, clarify_text: str) -> None:
    """Answer a pause by the fixed protocol, show it as the terminal would, and record it
    via="scripted", so the trace never presents a scripted answer as a person's."""
    kind = event.payload["kind"]
    show(event.payload["asked"], kind)
    answer = scripted_answer(kind, clarify_text)
    print(f"scripted answer: {json.dumps(answer, ensure_ascii=False)}", flush=True)
    pause.respond(event.run_id, kind, answer, via="scripted")


async def answer_pause(event: Event) -> None:
    """Read the asker's answer from the terminal, then respond(via="terminal")."""
    answer = await read_answer(event.payload["kind"], event.payload["asked"])
    pause.respond(event.run_id, event.payload["kind"], answer, via="terminal")


def fault_configure(run_cap: float | None = None,
                    role_timeouts: dict[str, float] | None = None):
    """8b (§4): the run-scoped settings the flags ask for, as relay's `configure`, or None when
    no flag was given (and then no fault_injection annotation)."""
    flags: dict[str, Any] = {}
    if run_cap is not None:
        flags["--run-cap"] = run_cap
    if role_timeouts:
        flags["--role-timeout"] = dict(role_timeouts)
    if not flags:
        return None

    def configure(trace) -> None:
        if run_cap is not None:
            trace.set_run_cap(run_cap, "cli")
        for role, seconds in (role_timeouts or {}).items():
            trace.set_role_timeout(role, seconds)
        trace.annotate("fault_injection", flags)
    return configure


def parse_role_timeouts(values: list[str] | None) -> dict[str, float]:
    """ROLE=SECONDS, repeatable; an unknown role, figure_ring (which no call is made as) or a
    non-positive time is refused."""
    from core.config import ROLES
    out = {}
    for value in values or []:
        role, sep, seconds = value.partition("=")
        if not sep or role not in ROLES:
            raise ValueError(f"--role-timeout {value!r}: want ROLE=SECONDS, ROLE one of "
                             f"{', '.join(r for r in ROLES if r != 'figure_ring')}")
        if role == "figure_ring":  # a config role only: every figure turn is called as "figure"
            raise ValueError(f"--role-timeout {value!r}: use figure, which covers every round")
        out[role] = float(seconds)
        if out[role] <= 0:
            raise ValueError(f"--role-timeout {value!r}: seconds must be positive")
    return out


def plain_arm(arm: str | None) -> str:
    """A plain run's arm: the one --arm names, else the default (adopted)."""
    return arm or DEFAULT_ARM


async def live(question: str | None, interactive: bool = True, configure=None,
               scripted: str | None = None, body=None, note: str | None = None,
               arm: str | None = None, detail: str = DEFAULT_DETAIL,
               stance: str = DEFAULT_STANCE, checked: bool = False, document: Held | None = None) -> int:
    """--check, then exactly one run: a deliberation run, or `body` (host-only, replay). Never a
    retry. `scripted`: the clarify text for --scripted-answers (every pause answered by
    scripted_answer), or None (the terminal). `checked`: the caller ran --check (P12-A_06).
    `document`: what --document read; then the console shows no words that may be its own."""
    if checked:
        print("check: skipped (the caller ran it)", flush=True)
    elif check() != 0:
        print("no run started: --check failed (0 model calls)")
        return 1
    if body is None:
        body = partial(deliberation_run, question=question, condition="A", interactive=interactive,
                       arm=plain_arm(arm), detail=detail, stance=stance,
                       **({} if document is None else {"document": document}))
        note = "deliberation run" + ("" if interactive else " (--auto)") + (" with a document" if document else "")
    events, error = [], None
    try:
        async for event in relay(body, note, render=lambda e: e, configure=configure):
            print(line(event, document is not None), flush=True)
            if not events:  # P12-A_04: the id while the run runs, for a runner reading this output
                print(f"trace: traces/{event.run_id}", flush=True)
            events.append(event)
            if event.type == "awaiting_user":
                if scripted is not None:
                    await scripted_pause(event, scripted)
                else:
                    await answer_pause(event)
    except Exception as exc:  # the run failed; it is in the trace as run_failed
        error = repr(exc) if document is None else type(exc).__name__
    if not events:
        print(f"RUN FAILED before any event: {error}")
        return 1
    if error:
        print(f"RUN FAILED: {error}")
    run_id = events[-1].run_id
    summary = json.loads((TRACES_DIR / run_id / "summary.json").read_text(encoding="utf-8"))
    notes = summary.get("annotations", {})

    record = next((e.payload for e in events if e.type == "host_decision_record"), None)
    baseline = next((e.payload for e in events if e.type == "independent_baseline"), None)
    failures = {e.figure: e.payload.get("failure_class") for e in events if e.type == "figure_failed"}
    trips = [e.payload for e in events if e.type == "round_trip"]

    print("\n--- run")
    print(f"outcome      {notes.get('outcome') or notes.get('host_outcome')}")
    scoring = (record or {}).get("scoring")
    print(f"topology     {scoring['topology']} · {scoring['rule']}" if scoring else "topology     -")
    cast = (record or {}).get("cast")
    print(f"cast         {', '.join(seated(record))}"
          + (" (the Host's alternates)" if record.get("cast_asked") == "alternates" else "")
          if cast else "cast         -")
    if baseline:
        for figure_id, status in baseline["figures"].items():
            extra = f" ({failures[figure_id]})" if figure_id in failures else ""
            print(f"  {figure_id:<20} {status}{extra}")
        print(f"choir        {baseline['run_outcome']}")
    for e in events:
        if e.type == "user_response":
            p = e.payload
            print(f"pause        {p['kind']} · via {p['via']} · {json.dumps(p['answer'], ensure_ascii=False)}"
                  + (f" · {p['correction']}" if "correction" in p else ""))
        elif e.type == "decision_delta" and document is None:
            print(f"delta        before {json.dumps(e.payload['before'], ensure_ascii=False)}")
            print(f"             after  {json.dumps(e.payload['after'], ensure_ascii=False)}")
    editor_invalid = any(e.type == "editor_invalid" for e in events)
    print(f"editor       {notes.get('disposition') or ('invalid' if editor_invalid else 'did not run')}")
    print(f"calls        {len(trips)} · estimated cost ${sum(t['est_cost_usd'] for t in trips):.6f}")
    for e in events:
        if e.type == "detective_report":
            print(f"detective    model_pass {e.payload['model_pass']} · hard {e.payload['hard']} · "
                  f"soft {e.payload['soft']} · {e.payload['file']}")
        elif e.type in ("detective_skipped", "detective_error", "convergence_report"):
            print(f"detective    {e.type}" + ("" if document else " · " + json.dumps(
                e.payload, ensure_ascii=False)[:160]))
    print(f"last event   {events[-1].type}")
    print(f"trace: traces/{run_id}", flush=True)
    page = f" · the page {PAGE}#{run_id}" if document is not None else ""  # its recommendations are only there
    print(f"report       {render_report(run_id, document is not None)}{page}")
    return 0 if events[-1].type == "run_complete" else 1


def render_report(run_id: str, document: bool = False) -> str:
    """The run report, rendered after the relay has ended: finish() has written summary.json,
    so the trace is final (6f.5). From the run folder alone, with no flags. Returns the report's
    path relative to the repo, or why it was not rendered."""
    from scripts.run_report import render_run
    run_dir = TRACES_DIR / run_id
    try:
        (run_dir / "report.html").write_text(render_run(run_dir), encoding="utf-8")
    except Exception as error:  # noqa: BLE001 — a report failure never changes the run
        return f"not rendered: {type(error).__name__ if document else repr(error)}"
    return f"traces/{run_id}/report.html"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """The command line, every pairing checked; a bad one exits through parser.error (status 2)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--auto", action="store_true", help="unattended: no pause (Decisions K8)")
    parser.add_argument("--scripted-answers", metavar="CLARIFY_TEXT",
                        help="answer every pause by a fixed protocol: a clarify with CLARIFY_TEXT, "
                             "the boundary accepted, the view skipped; recorded via 'scripted'")
    parser.add_argument("--run-cap", type=float, metavar="USD",
                        help="8b: this run's spend cap (default: core.config CALLS.run_cap_usd)")
    parser.add_argument("--role-timeout", action="append", metavar="ROLE=SECONDS",
                        help="8b: one role's request timeout for this run (repeatable)")
    parser.add_argument("--host-only", action="store_true",
                        help="P9-D_12: the Host alone (with --scripted-answers); no Choir")
    parser.add_argument("--replay-host", metavar="RUN_ID",
                        help="P9-D_12: the Choir on a host-only run's frozen decisions")
    parser.add_argument("--arm", choices=["D0", "D1", "adopted"],
                        help="D0 no dossier, D1 every dossier, adopted those in "
                             "dossiers/ADOPTED.json (a plain run's default); --replay-host needs it")
    parser.add_argument("--detail", choices=DETAIL_LEVELS,
                        help=f"how much of the deliberation the answer carries (default "
                             f"{DEFAULT_DETAIL}); with a question or --replay-host")
    parser.add_argument("--stance", choices=STANCES,
                        help=f"P11-A_02: the debate's stance in a token-ring (default "
                             f"{DEFAULT_STANCE}); with a question or --replay-host")
    parser.add_argument("--solo", choices=list(SOLO),
                        help="P12-A_01b: the four alone and blind on this model; with --replay-host "
                             "and --arm")
    parser.add_argument("--openings-of", metavar="RUN_ID",
                        help="P12-A_01b: a completed token-ring run's round 1, written up by the "
                             "hub Editor")
    parser.add_argument("--document", metavar="FILE", type=Path,
                        help="V2.1: a .docx or .pptx the question is about; with a question alone")
    parser.add_argument("--describe-pictures", action="store_true",
                        help="V2.1: have the document's pictures described first, one model call each; the run goes on "
                             "only when you say so, or with --auto")
    parser.add_argument("--checked", action="store_true",
                        help="P12-A_06: the caller ran --check, so this run skips it; with "
                             "--host-only, --replay-host or --openings-of")
    args = parser.parse_args(argv)
    try:
        args.role_timeouts = parse_role_timeouts(args.role_timeout)
    except ValueError as error:
        parser.error(str(error))
    if args.run_cap is not None and args.run_cap <= 0:
        parser.error("--run-cap must be positive")
    if sum((args.prepare, args.check, args.question is not None,
            args.replay_host is not None, args.openings_of is not None)) != 1:
        parser.error("give exactly one of --prepare, --check, a question, --replay-host or "
                     "--openings-of")
    if args.document is not None and (args.question is None or args.host_only):
        parser.error("--document goes with a question, and not with --host-only")
    if args.describe_pictures and (args.document is None or args.scripted_answers is not None):
        parser.error("--describe-pictures goes with --document, and not with --scripted-answers: someone checks what it says")
    if args.openings_of is not None and (args.arm or args.stance or args.detail or args.solo
                                         or args.auto or args.host_only
                                         or args.scripted_answers is not None):
        parser.error("--openings-of takes no --arm, --stance, --detail, --solo, --auto, --host-only "
                     "or --scripted-answers")
    if args.solo is not None:
        if args.replay_host is None:
            parser.error("--solo goes with --replay-host")
        if args.stance is not None or args.detail is not None:
            parser.error("--solo has no debate and no Editor: not with --stance or --detail")
        if args.run_cap is not None:
            parser.error("--solo sets its own run cap (core.config.SOLO_RUN_CAP_USD): not with "
                         "--run-cap")
    if args.replay_host is not None and args.arm is None:
        parser.error("--replay-host needs --arm")
    if args.arm is not None and args.replay_host is None and (args.question is None
                                                              or args.host_only):
        parser.error("--arm goes with a question (not --host-only) or with --replay-host")
    if args.detail is not None and (args.host_only or (args.question is None
                                                       and args.replay_host is None)):
        parser.error("--detail goes with a question (not --host-only, which has no Editor) or with "
                     "--replay-host")
    if args.stance is not None and (args.host_only or (args.question is None
                                                       and args.replay_host is None)):
        parser.error("--stance goes with a question (not --host-only, which has no Choir) or with "
                     "--replay-host")
    if args.replay_host is not None and (args.auto or args.host_only
                                         or args.scripted_answers is not None):
        parser.error("--replay-host asks no pause: not with --auto, --host-only or "
                     "--scripted-answers")
    if args.document is not None and args.detail not in (None, DETAIL):
        parser.error(f"--detail with --document: {OTHER_LENGTH}")
    if args.checked and not (args.host_only or args.replay_host is not None
                             or args.openings_of is not None):
        parser.error("--checked goes with --host-only, --replay-host or --openings-of")
    if args.host_only and (args.question is None or args.scripted_answers is None):
        parser.error("--host-only goes with a question and --scripted-answers")
    if not (args.prepare or args.check):
        if args.auto and args.question is None:
            parser.error("--auto goes with a question")
        if args.scripted_answers is not None:
            if args.auto or args.question is None:
                parser.error("--scripted-answers goes with a question, and not with --auto")
            if not args.scripted_answers.strip():
                parser.error("--scripted-answers needs a non-empty clarify answer")
    return args


def read_document_file(path: Path) -> Held | None:
    """The document, read and its prompts checked before anything else; or None after saying why not."""
    from document.read import DocumentRefused
    try:
        held = load(path.read_bytes())
        check_frozen()
        return held
    except OSError:
        print("The file couldn't be opened.")
    except (DocumentRefused, DocumentPromptRefused) as refused:
        print(refused)
    return None


async def describe_pictures(path: Path, held: Held, ask: bool) -> Held | None:
    """The document with its pictures described, or None: refused, nothing described, or the asker said no. The
    descriptions are shown here and nowhere else."""
    from choir.describer import DescriberRefused, chosen, configured, described, describer_run, likely_usd, taken_back
    from document.pictures import find
    from document.read import DocumentRefused
    try:
        found = find(path.read_bytes())
        asked = chosen(found)
        print(f"pictures     {len(asked)} to describe · likely cost ${sum(likely_usd(p) for p, _ in asked):.4f}, an estimate", flush=True)
        run_id = None
        try:
            async for event in relay(partial(describer_run, found=found, asked=asked), "a document's pictures", render=lambda e: e,
                                     configure=configured):
                run_id = event.run_id
                print(line(event, True), flush=True)
        except Exception as error:  # noqa: BLE001 — in its trace; what was described before it still counts
            print(f"not all were described: {type(error).__name__}")
        got = described(TRACES_DIR / run_id)
        texts = {i: d["text"] for d in got["described"] for i in d["ids"]}
        for d in got["described"]:
            print(f"\n[{', '.join(d['ids'])}]\n{d['text']}")
        for ids in got["unread"]:
            print(f"\n[{', '.join(ids)}] could not be described")
        if not texts:
            print("No picture was described, so no run was started.")
            return None
        held = with_pictures(held, taken_back(found, TRACES_DIR / run_id, texts))
    except OSError:
        print("The file couldn't be opened.")
        return None
    except (DescriberRefused, DocumentRefused) as refused:
        print(refused)
        return None
    if ask:
        print("\nThe panel can't see the pictures, only these descriptions. To correct one, use the page.")
        if (await asyncio.to_thread(input, "Go on with them? [y/N] ")).strip().lower() not in ("y", "yes"):
            print("No run was started.")
            return None
    return held


def main():
    args = parse_args()
    detail = args.detail or DEFAULT_DETAIL
    stance = args.stance or DEFAULT_STANCE
    if args.prepare:
        sys.exit(prepare())
    if args.check:
        sys.exit(check())
    document = None
    if args.document is not None:
        document = read_document_file(args.document)
        if document is None:
            sys.exit(1)
    if args.describe_pictures:
        if check() != 0:  # before anything is paid for
            print("nothing was described: --check failed (0 model calls)")
            sys.exit(1)
    configure = fault_configure(args.run_cap, args.role_timeouts)
    if args.openings_of is not None:
        body = partial(openings_run, source_run_id=args.openings_of)
        sys.exit(asyncio.run(live(None, interactive=False, configure=configure, body=body,
                                  note=f"openings of {args.openings_of}", checked=args.checked)))
    if args.solo is not None:
        body = partial(solo_run, source_run_id=args.replay_host, solo=args.solo, arm=args.arm)
        sys.exit(asyncio.run(live(None, interactive=False, configure=configure, body=body,
                                  note=f"solo ({args.solo}) on {args.replay_host} ({args.arm})",
                                  checked=args.checked)))
    if args.replay_host is not None:
        body = partial(replay_run, source_run_id=args.replay_host, arm=args.arm,
                       detail=detail, stance=stance)
        sys.exit(asyncio.run(live(None, interactive=False, configure=configure, body=body,
                                  note=f"replay of {args.replay_host} ({args.arm})",
                                  checked=args.checked)))
    if args.host_only:
        body = partial(host_only_run, question=args.question, interactive=True)
        sys.exit(asyncio.run(live(args.question, configure=configure, body=body,
                                  note="host-only run", scripted=args.scripted_answers,
                                  checked=args.checked)))

    async def asked() -> int:  # one event loop for both runs: the model's client belongs to the first it is used in
        held = document
        if args.describe_pictures:
            held = await describe_pictures(args.document, document, ask=not args.auto)
            if held is None:
                return 1
        return await live(args.question, interactive=not args.auto, configure=configure,
                          scripted=args.scripted_answers, arm=args.arm, detail=detail,
                          stance=stance, document=held, checked=args.describe_pictures)
    sys.exit(asyncio.run(asked()))


if __name__ == "__main__":
    main()
