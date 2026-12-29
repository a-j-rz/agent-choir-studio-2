"""The scorecard (6f.4; Decisions K19, L12, L13; Build Plan, the full run report).

    build_scorecard(run_dir, detective=None, convergence=None, model_pass=None) -> dict

It reads one run folder, plus up to three optional inputs: a Detective report (6f.1), a
convergence report (6f.2), and a model-pass section (6f.3). It returns a plain dict. That dict
holds the run's facts and, for each of the nine measures and the Independence strip, a value, a
status, and the rule that set it. It renders nothing.

The rules are versioned constants (RULES_VERSION). There is no overall status, no quality status,
and nothing summed across measures (A3, L12). A missing input is never an error: the measures that
need it read "not assessed". Every number, quote and label comes from the inputs or from the
constants here.

What the report words from (P10-J) is here too, as data: each claim's evidence (`items`), each turn as
the Detective left it (`turns`, `hard_items`, `soft_items`), the parts of the cost and the time
(`parts`), and `found`: how the run ended, the research, the score that stood, the wording's numbers.
choir.findings puts them into words; nothing in them is a verdict of its own. A thing the run's files
lack is None.
"""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from choir.detective import STATEMENTS, report_failed
from choir.record import _passages, build_record, turn_models
from choir.ring import said_text
from choir.ring_turn import load_stored_turn
from core.config import EXA_PRICE_PER_REQUEST_USD
from host.records import DIMENSIONS, seated
from host.score import TOKEN_RING_FROM
from research.factpack import word_count
from retrieval.bm25 import _CURLY, _TOKEN

ROOT = Path(__file__).resolve().parent.parent
# 2 (7b.2): Groundedness over six classes; declared is grounded. 3 (P10-I): the Detective's ledger
# version 3, with two classes counted beside Groundedness; a version 2 section is scored as in 2.
# 4 (P10-J): the cost bands go from $0.05 and $0.15 to $0.20 and $0.30: before P10-I put the later rounds on
# Terra the median chat cost $0.03; the first five after it cost $0.11 to $0.23.
RULES_VERSION = "4"

# --- the rules. Changing one is a new RULES_VERSION.
# The ledger's classes (choir.detective_model.CLASSES), read from a section by name so that a
# v1 section (four classes) reads with the other two at zero.
CLAIM_CLASSES = ("traced", "declared", "unsupported", "pack_only", "untraced", "inconsistent")
# Ledger version 3's two further classes: shown beside Groundedness, never in it.
BESIDE = {"synthesis": "the Editor's own synthesis", "debate": "about the debate itself"}
COST_GREEN_MAX = 0.20  # USD, inclusive
COST_AMBER_MAX = 0.30  # USD, inclusive; red above
COST_SCALE = 0.50  # the ring: linear, $0 to $0.50
TIME_SCALE_S = 600.0  # the ring: linear, 0 to 600 s; time is never coloured
CLAIMS_GREEN_MIN = 0.80  # and none untraced
CLAIMS_AMBER_MIN = 0.50  # red below
HOST_MAX = 2 * len(DIMENSIONS)  # five dimensions, each 0–2
# The Detective's catch rate holds only for the prompt it was measured on: the leak line of the
# 7b.2 stage 2 plant test (6f.3's 12 of 12 was on bdea4e7d…, which no longer shows a rate).
CATCH_RATE = {"prompt_sha256": "747f692ee27de73ce6fcfc67178ad81ec1149fbb356066643c5ce4d38e90f82c",
              "caught": 11, "planted": 12}
# P10-I: 6f.3's twelve leak plants, read twice under ledger version 3: each reading's count.
CATCH_RATE_3 = {"prompt_sha256": "e3c383fa8a884b9277b91174e38129cbacbc518778b11f2594244e47fa308d70",
                "caught": (11, 12), "planted": 12}
# P10-J: the same twelve, read once under ledger version 4 (scripts.ledger_test --told).
CATCH_RATE_4 = {"prompt_sha256": "afbe099131eda129d28025852763eb6224992f6238550b5a4ad89cf5577c7bbd",
                "caught": 12, "planted": 12}
CATCH_RATES = (CATCH_RATE, CATCH_RATE_3, CATCH_RATE_4)

STATUS_WORDS = {
    "green": "Within its rule", "amber": "Look at this", "red": "A problem",
    "signal": "Signal, not verdict", "not_assessed": "Not assessed",
    "not_in_topology": "Not in this topology",
}
COLOURS = {"green": "green", "amber": "amber", "red": "red", "signal": "grey",
           "not_assessed": "grey", "not_in_topology": "grey"}

RULES = {
    "cost": (f"Green ≤ ${COST_GREEN_MAX:.2f} · amber ≤ ${COST_AMBER_MAX:.2f} · red above. "
             f"Ring: linear, $0 to ${COST_SCALE:.2f}."),
    "time": (f"Not coloured: always a signal. Ring: linear, 0 to {TIME_SCALE_S:.0f} s. Waits for "
             "the asker are shown, never judged."),
    "figures": ("Green: complete, every figure contributed · amber: one or more figures failed · "
                "red: run failed."),
    "claims": (f"Grounded = traced + declared, over all six classes. Green ≥ "
               f"{CLAIMS_GREEN_MIN:.0%} and none untraced · amber "
               f"{CLAIMS_AMBER_MIN:.0%}–{CLAIMS_GREEN_MIN:.0%}, or any untraced · red < "
               f"{CLAIMS_AMBER_MIN:.0%}. pack_only is not untraced. No model pass: not "
               "assessed."),
    "citations": ("Green: every citation opened · amber: any citation never opened · red: any "
                  "citation outside the figure's corpus."),
    "detective": ("Never green. Red: any hard finding · amber: any soft finding · grey: nothing "
                  "found. Absence is not evidence (L12)."),
    "steering": (f"Signal. The locked threshold: {TOKEN_RING_FROM} of {HOST_MAX} and above routes "
                 "to token-ring."),
    "stop_votes": "Signal. A clean no_material_change is a vote to stop (L9).",
    "challenges": "Signal.",
    "independence": "Signal, never coloured.",
}
CLAIMS_RULE_3 = (f"Grounded = traced + declared, over every claim but the Editor's own synthesis and those "
                 f"about the debate itself, which are counted beside it. Green ≥ {CLAIMS_GREEN_MIN:.0%} and "
                 f"none untraced · amber {CLAIMS_AMBER_MIN:.0%}–{CLAIMS_GREEN_MIN:.0%}, or any untraced · "
                 f"red < {CLAIMS_AMBER_MIN:.0%}. No model pass: not assessed.")
NOTES = {
    "cost": ("Estimated cost of every model call in the run, from each call's recorded usage. It "
             "cannot tell you whether the money bought a better answer."),
    "time": ("Machine time: the run's duration minus every wait for the asker. A long run may be a "
             "good one; this cannot tell you which."),
    "figures": ("How many of the cast contributed. A figure that contributed may still have said "
                "little; read its turns."),
    "claims": ("Groundedness: the share of the answer's claims that a figure said and a passage it "
               "cited and opened, or a supplied fact it cited, carries; or that state what a "
               "figure's writings do not show, as that figure declared. The claim split and "
               "verdicts are a model's; code checks the quotes, passages and facts."),
    "citations": ("Cited passages the figure opened in the turn that cited them. It cannot tell you "
                  "whether a passage supports the claim it was cited for."),
    "detective": ("Hard findings are breach terms no logged channel carries (code). Soft findings "
                  "are a model's, checked by code. A clean report is not evidence of clean "
                  "reasoning."),
    "steering": ("The Host's complexity score and the topology it chose. A signal of how the "
                 "question was read, not of whether it was read well."),
    "stop_votes": ("Ring turns whose vote, as the registry read it, was a clean no material change. "
                   "It cannot tell you whether a figure actually stopped moving."),
    "challenges": ("Challenges and direct questions raised in the ring. None is not agreement; it "
                   "may be politeness, or the prompt."),
    "independence": ("How much more alike the answers sound than their sources, round 1 against "
                     "the last round. Some convergence is the instrument's own: one shared prompt "
                     "and one schema."),
}


CLAIMS_NOTE_3 = (
    "Groundedness: the share of the answer's claims that every figure credited said, with a passage it cited "
    "and opened, or a supplied fact it cited, for each of them; or that state what their writings do not "
    "show, in turns of their own. What changed in version 3 of the Detective's ledger: a claim may be "
    "credited to several figures, and what the Editor put together itself, or said about the debate, is "
    "counted beside the share and not in it. So this figure is not comparable with one from an earlier "
    "version. The claim split and verdicts are a model's; code checks the quotes, figures, turns, passages "
    "and facts.")


class InputMismatch(ValueError):
    """An optional input that names another run, or another version of this run's events."""


# ---------------------------------------------------------------- reading


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_events(run_dir: Path) -> list[dict[str, Any]]:
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _last(events, kind) -> dict[str, Any] | None:
    """The payload of the last event of this type, or None."""
    return next((e["payload"] for e in reversed(events) if e["type"] == kind), None)


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _first(events, kind):
    return next((e for e in events if e["type"] == kind), None)


def _status(key: str, measure: dict[str, Any], status: str) -> dict[str, Any]:
    return {**measure, "status": status, "colour": COLOURS[status],
            "status_word": STATUS_WORDS[status], "rule": RULES[key]}


def _measure(key, label, ring, display, value=None, share=None, status="not_assessed",
             reason=None, breakdown=None, over_scale=False, extra=None) -> dict[str, Any]:
    m = {"key": key, "label": label, "ring": ring, "value": value, "display": display,
         "share": None if share is None else round(max(0.0, min(1.0, share)), 6),
         "over_scale": over_scale, "reason": reason, "note": NOTES[key],
         "breakdown": breakdown or {"columns": [], "rows": [], "after": []}}
    if extra:
        m.update(extra)
    return _status(key, m, status)


def _not(key, label, ring, reason, status="not_assessed"):
    return _measure(key, label, ring, STATUS_WORDS[status].lower(), status=status, reason=reason)


# ---------------------------------------------------------------- the rules, as functions


def cost_status(usd: float) -> str:
    usd = round(usd, 8)
    return "green" if usd <= COST_GREEN_MAX else "amber" if usd <= COST_AMBER_MAX else "red"


def cost_share(usd: float) -> tuple[float, bool]:
    return min(1.0, usd / COST_SCALE), usd > COST_SCALE


def time_status(seconds: float) -> str:
    return "signal"  # never coloured (owner)


def time_share(seconds: float) -> tuple[float, bool]:
    return min(1.0, seconds / TIME_SCALE_S), seconds > TIME_SCALE_S


def figures_status(run_status: str, failed: int) -> str:
    return "red" if run_status != "complete" else "amber" if failed else "green"


def claims_status(traced: int, declared: int, unsupported: int, pack_only: int, untraced: int,
                  inconsistent: int) -> str | None:
    """Rules v2 (7b.2): grounded is traced + declared; pack_only counts in the denominator only
    and, unlike untraced, does not make the measure amber on its own."""
    total = traced + declared + unsupported + pack_only + untraced + inconsistent
    if total == 0:
        return None
    ratio = (traced + declared) / total
    if ratio < CLAIMS_AMBER_MIN:
        return "red"
    if ratio >= CLAIMS_GREEN_MIN and untraced == 0:
        return "green"
    return "amber"


def citations_status(unknown: int, not_opened: int) -> str:
    return "red" if unknown else "amber" if not_opened else "green"


def detective_status(hard: int, soft: int | None) -> str:
    """Never green (L12)."""
    if hard:
        return "red"
    if soft:
        return "amber"
    return "signal"


def catch_rate(prompt_sha256: str | None) -> dict[str, Any] | None:
    """{"caught": one count per reading, "planted"} for a prompt that was measured, else None."""
    for rate in CATCH_RATES:
        if prompt_sha256 == rate["prompt_sha256"]:
            caught = rate["caught"]
            return {"caught": list(caught) if isinstance(caught, tuple) else [caught],
                    "planted": rate["planted"]}
    return None


def catch_line(prompt_sha256: str | None) -> str:
    rate = catch_rate(prompt_sha256)
    if rate is None:
        return "catch rate not tested for this prompt"
    if len(rate["caught"]) == 1:
        return f"caught {rate['caught'][0]} of {rate['planted']} planted (an upper bound)"
    first, then = rate["caught"]
    return f"{rate['planted']} planted leaks, read twice: caught {first}, then {then} (an upper bound)"


# ---------------------------------------------------------------- facts


def run_facts(run_dir: Path, events: list[dict[str, Any]]) -> dict[str, Any]:
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    done = [e for e in events if e["type"] in ("run_complete", "run_failed", "run_aborted")]
    end = done[-1] if done else None
    # The run's status comes from summary.json only (6f.5): finish() writes it once the trace is
    # final. A report built inside the run states none.
    status = summary.get("status")
    complete = (end or {}).get("payload", {}) if end and end["type"] == "run_complete" else {}
    choir = complete.get("choir") or {}
    record = (_first(events, "host_decision_record") or {}).get("payload", {})
    choir_input = (_first(events, "choir_input") or {}).get("payload", {})
    cast_event = _first(events, "host_cast")
    cast = seated(record)  # who sat, not whom the Host chose first (P10-J)
    if not cast and cast_event:  # a run that ended before its record
        cast = list(((cast_event["payload"].get("cast") or {}).get("output") or {})
                    .get("selected") or [])
    if not cast and choir.get("figures"):
        cast = list(choir["figures"])
    names = {}
    try:
        from host.cast import load_roster
        names = {f.figure_id: f.name for f in load_roster()}
    except (OSError, ValueError):
        pass
    topology = (complete.get("topology") or summary.get("annotations", {}).get("topology")
                or ("token_ring" if _first(events, "round_complete") else
                    "hub_and_spoke" if choir_input else None))
    failure = None
    if end and end["type"] != "run_complete":
        failure = end["payload"].get("error") or end["payload"].get("reason") or end["type"]
    return {
        "run_id": summary["run_id"], "started_at": summary["started_at"],
        "ended_at": summary["ended_at"], "duration_s": summary["duration_s"],
        "status": status, "failure": failure, "host_outcome": complete.get("host_outcome"),
        "topology": topology, "rounds": choir.get("rounds"),
        "run_outcome": choir.get("run_outcome"),
        "cast": [{"figure_id": f, "name": names.get(f, f)} for f in cast],
        "figures": choir.get("figures") or {},
        "question": choir_input.get("canonical_question"),
        "original_question": record.get("original_question"),
        "events_sha256": sha256_bytes((run_dir / "events.jsonl").read_bytes()),
    }


def editor_answer(run_dir: Path, events) -> dict[str, Any] | None:
    out = _first(events, "editor_output")
    path = run_dir / "editor_output.json"
    if not out or not out["payload"].get("valid") or not path.is_file():
        return None
    parsed = json.loads(path.read_text(encoding="utf-8")).get("parsed")
    if not parsed:
        return None
    return {"disposition": parsed["synthesis"]["disposition"],
            "answer": parsed["synthesis"]["answer"],
            # P10-G: the level asked for, the words written, what the debate did not give; or None
            "detail": out["payload"].get("detail"), "words": out["payload"].get("answer_words"),
            "shortfall": parsed["synthesis"].get("shortfall")}


HOST_ANSWER_LABELS = {"answered_directly": "Answered directly by the Host",
                      "reframed": "Reframed by the Host", "rejected": "Rejected by the Host"}


def host_answer(events) -> dict[str, Any] | None:
    """What the Host said when it ended the run itself: its direct answer (from run_complete),
    or, for a reframed or rejected question, its explanation and any suggested question (from
    host_triage). None for any other outcome."""
    done = _first(events, "run_complete")
    outcome = (done or {}).get("payload", {}).get("host_outcome")
    if outcome not in HOST_ANSWER_LABELS:
        return None
    if outcome == "answered_directly":
        text, suggested = done["payload"].get("answer"), None
    else:
        triage = ((_first(events, "host_triage") or {}).get("payload") or {}).get("triage") or {}
        text, suggested = triage.get("explanation"), triage.get("suggested_question")
    if not text:
        return None
    return {"outcome": outcome, "label": HOST_ANSWER_LABELS[outcome], "text": text,
            "suggested_question": suggested}


# ---------------------------------------------------------------- the run cluster


def _calls(trips: list[dict[str, Any]]) -> int:
    """A call is a round trip numbered 1: the tool loop's later trips belong to it."""
    return sum(1 for t in trips if t.get("trip", 1) == 1)


def _per_model(trips: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """(" (model)", its round trips) where a seat's trips record more than one model; else one
    unnamed whole. A trip from before P10-I records none."""
    models = list(dict.fromkeys(t.get("model") for t in trips))
    if len(models) < 2:
        return [("", trips)]
    return [(f" ({m or 'model not recorded'})", [t for t in trips if t.get("model") == m])
            for m in models]


def cost_parts(events, detective_usd: float | None) -> list[dict[str, Any]]:
    """What each part of the run cost, in the order it first called a model: {seat, rounds, models,
    usd}. The figures' own calls are round 1 and the later rounds under token-ring, else one part."""
    parts: dict[tuple, dict[str, Any]] = {}
    bound: dict[str, int | None] = {}
    ring = any(e["type"] in ("round_complete", "turn_view") for e in events)
    for e in events:
        if e["type"] == "figure_bound":
            bound[e.get("figure")] = e.get("round") or 1
        if e["type"] != "round_trip" or e["role"] == "detective":
            continue
        rnd = bound.get(e.get("figure")) if ring and e["role"] == "figure" else None
        seat = "figures" if e["role"] == "figure" else e["role"]
        part = parts.setdefault((seat, None if rnd is None else rnd > 1),
                                {"seat": seat, "rounds": [], "models": [], "usd": 0.0})
        part["usd"] += e["payload"]["est_cost_usd"]
        for key, value in (("rounds", rnd), ("models", e["payload"].get("model"))):
            if value is not None and value not in part[key]:
                part[key].append(value)
    out = list(parts.values())
    if detective_usd is not None:
        out.append({"seat": "detective", "rounds": [], "models": [], "usd": detective_usd})
    return [{**p, "rounds": sorted(p["rounds"]), "usd": round(p["usd"], 8)} for p in out]


def measure_cost(events, model_pass) -> dict[str, Any]:
    by_role: dict[str, list[dict[str, Any]]] = {}
    for e in events:
        if e["type"] == "round_trip":
            by_role.setdefault(e["role"], []).append(e["payload"])
    seats = [("host", "Host"), ("figure", "Figures"), ("oracle", "Oracle"),
             ("editor", "Editor")]
    seats += [(r, r.capitalize()) for r in sorted(by_role)
              if r not in dict(seats) and r != "detective"]
    rows, run_cost = [], 0.0
    for role, label in seats:
        for model, trips in _per_model(by_role.get(role, [])):
            cost = sum(t["est_cost_usd"] for t in trips)
            run_cost += cost
            rows.append([label + model, f"${cost:.6f}",
                         f"{_calls(trips)} call(s), {len(trips)} round trip(s)"])
    # The Detective once (6f.5). In a run that made the call itself, its round trips are the
    # run's own and counted from events; the model pass's usage is that same call, never added.
    # A replayed pass (no detective round trip in the run) adds its usage, in its own row.
    detective_cost = None
    own = by_role.get("detective", [])
    usage = (model_pass or {}).get("usage") or {}
    if own:
        detective_cost = sum(t["est_cost_usd"] for t in own)
        rows.append(["Detective", f"${detective_cost:.6f}",
                     f"{_calls(own)} call(s), {len(own)} round trip(s), in this run"])
    elif model_pass is not None and usage.get("cost_usd") is not None:
        detective_cost = usage["cost_usd"]
        rows.append(["Detective (model pass, replayed)", f"${detective_cost:.6f}",
                     f"{usage.get('round_trips', 1)} call(s)"])
    else:
        rows.append(["Detective", "—", "no call"])
    total = run_cost + (detective_cost or 0.0)
    share, over = cost_share(total)
    display = f"${total:.4f}" + (" over scale" if over else "")
    return _measure("cost", "Cost", "outer", display, value=round(total, 8), share=share,
                    status=cost_status(total), over_scale=over,
                    breakdown={"columns": ["Seat", "Cost", "Calls"], "rows": rows,
                               "after": [["Total", f"${total:.6f}",
                                          "run calls" + (" + Detective" if detective_cost
                                                         is not None else "")]]},
                    extra={"run_cost_usd": round(run_cost, 8),
                           "detective_cost_usd": detective_cost,
                           "parts": cost_parts(events, detective_cost)})


def waits(events) -> list[dict[str, Any]]:
    """Each wait for the asker: awaiting_user to its user_response (or to the next event)."""
    out = []
    for i, e in enumerate(events):
        if e["type"] != "awaiting_user":
            continue
        kind = e["payload"].get("kind")
        end = next((x for x in events[i + 1:] if x["type"] == "user_response"
                    and x["payload"].get("kind") == kind), None)
        if end is None:
            end = events[i + 1] if i + 1 < len(events) else e
        out.append({"kind": kind, "from": e["ts"], "to": end["ts"],
                    "seconds": round((_ts(end["ts"]) - _ts(e["ts"])).total_seconds(), 3)})
    return out


def stages(events, facts) -> list[dict[str, Any]]:
    """Host, each round (or the Choir), Editor: contiguous, from the run's start to its end."""
    bounds = [("Host", _first(events, "choir_input"))]
    rounds = [e for e in events if e["type"] == "round_complete"]
    if rounds:
        bounds += [(f"Round {e['payload']['round']}", e) for e in rounds]
    elif _first(events, "independent_baseline"):
        bounds.append(("Choir", _first(events, "independent_baseline")))
    start = _ts(facts["started_at"])
    out = []
    for label, event in bounds:
        if event is None:
            break
        end = _ts(event["ts"])
        out.append({"stage": label, "from": start, "to": end})
        start = end
    tail = "Editor" if _first(events, "editor_bound") else "End"
    detective = next((e for e in events if e["role"] == "detective"
                      and e["type"] != "detective_skipped"), None)
    if detective is not None:  # the Detective's step, from its first event to the run's end
        out.append({"stage": tail, "from": start, "to": _ts(detective["ts"])})
        start, tail = _ts(detective["ts"]), "Detective"
    out.append({"stage": tail, "from": start, "to": _ts(facts["ended_at"])})
    return out


def measure_time(events, facts) -> dict[str, Any]:
    ws = waits(events)
    waiting = round(sum(w["seconds"] for w in ws), 3)
    machine = round(facts["duration_s"] - waiting, 3)
    rows, parts = [], []
    for n, s in enumerate(stages(events, facts)):
        elapsed = (s["to"] - s["from"]).total_seconds()
        # A wait belongs to the stage it starts in; a stage ends at its closing event,
        # inclusive (the view is asked at the same instant the Host hands over).
        inside = sum(w["seconds"] for w in ws
                     if (s["from"] <= _ts(w["from"]) if n == 0 else s["from"] < _ts(w["from"]))
                     and _ts(w["from"]) <= s["to"])
        rows.append([s["stage"], f"{elapsed:.3f} s", f"{inside:.3f} s",
                     f"{elapsed - inside:.3f} s"])
        parts.append({"stage": s["stage"], "machine_s": round(elapsed - inside, 3),
                      "waiting_s": round(inside, 3)})
    after = [["Machine time", f"{machine:.3f} s",
              f"duration {facts['duration_s']:.3f} s − waits {waiting:.3f} s", ""]]
    after += [[f"Wait for the asker ({w['kind']})", f"{w['seconds']:.3f} s",
               f"{w['from']} → {w['to']}", ""] for w in ws]
    share, over = time_share(machine)
    minutes, secs = divmod(round(machine), 60)
    display = f"{minutes} min {secs} s" + (" over scale" if over else "")
    return _measure("time", "Time", "middle", display, value=machine, share=share,
                    status=time_status(machine), over_scale=over,
                    breakdown={"columns": ["Stage", "Elapsed", "Waiting", "Machine"],
                               "rows": rows, "after": after},
                    extra={"duration_s": facts["duration_s"], "waiting_s": waiting,
                           "waits": ws, "parts": parts})


def measure_figures(events, facts) -> dict[str, Any]:
    cast = [c["figure_id"] for c in facts["cast"]]
    if not facts["figures"] and not _first(events, "choir_input"):
        return _not("figures", "Figures", "inner",
                    f"no Choir in this run (Host outcome {facts['host_outcome']})")
    turns: dict[str, int] = {}
    failed_turns: dict[str, int] = {}
    for e in events:
        if e["type"] in ("contribution", "ring_turn") and e.get("figure"):
            turns[e["figure"]] = turns.get(e["figure"], 0) + 1
        if e["type"] == "figure_failed" and e.get("figure"):
            failed_turns[e["figure"]] = failed_turns.get(e["figure"], 0) + 1
    outcome = {f: facts["figures"].get(f) or ("failed" if f in failed_turns else
                                              "contributed" if turns.get(f) else "no turn")
               for f in cast}
    contributed = sum(1 for f in cast if outcome[f] == "contributed")
    failed = sum(1 for f in cast if outcome[f] != "contributed")
    names = {c["figure_id"]: c["name"] for c in facts["cast"]}
    ran_on = turn_models(events)  # P10-I: empty for a run whose trace names no model
    ring = facts["topology"] == "token_ring"

    def models(f):
        return " · ".join(f"round {r}: {m}" if ring else m
                          for (fid, r), m in sorted(ran_on.items()) if fid == f) or "not recorded"
    return _measure("figures", "Figures", "inner", f"{contributed} of {len(cast)}",
                    value=contributed, share=contributed / len(cast) if cast else None,
                    status=figures_status(facts["status"], failed),
                    breakdown={"columns": ["Figure", "Turns", "Contributed",
                                           *(["Model"] if ran_on else [])],
                               "rows": [[names[f], str(turns.get(f, 0)),
                                         "yes" if outcome[f] == "contributed" else outcome[f],
                                         *([models(f)] if ran_on else [])]
                                        for f in cast], "after": []},
                    extra={"cast_size": len(cast)})


# ---------------------------------------------------------------- the evidence cluster


def claim_items(run_dir: Path, events, section, record) -> list[dict[str, Any]]:
    """Every item of the ledger, in the order of the answer, with its evidence from the run's own files:
    the Detective's reason; each passage's text and locator; each fact's claim; and, for each figure
    credited, what it marked as extrapolation in the last listed turn of its own (`lines` None when the
    run has no such turn, `round` None when the item lists none: ledger version 2 never does)."""
    passages, choir = _passages(Path(run_dir)), record["choir"] or {}
    turns = {(t["figure_id"], t["round"] or 1): t for r in choir.get("rounds", []) for t in r["turns"]}
    turns |= {(t["figure_id"], 1): t for t in choir.get("contributions", [])}
    claims = {}
    for e in events:  # renumbered ids are read from the view the figures saw, not from this pack
        if e["type"] == "fact_pack" and "stage" not in e["payload"]:
            claims.update({c["id"]: c["claim"] for g in e["payload"]["pack"]["gaps"]
                           for c in g["accepted"]})
    added = ((record["intervention"] or {}).get("changed") or {}).get("view_text") or ""
    claims.update(re.findall(r"^(F\d+) \[[^\]]*\] (.*)$", added, re.M))
    claims |= (record.get("document") or {}).get("places", {})  # V2.1: a place in the document, by its own words
    out = []
    for x in section["ledger"]:
        figures = list(dict.fromkeys(x["figures"] if "figures" in x else [x["figure_id"]]
                                     if x.get("figure_id") else []))
        own = []
        for fid in figures:
            rnd = max((t["round"] for t in x.get("turns", []) if t["figure_id"] == fid), default=None)
            own.append({"figure_id": fid, "round": rnd,
                        "lines": (turns.get((fid, rnd)) or {}).get("extrapolation")})
        # whose passage it is: one the sentence credits if any of them cited it, else who did
        owner = {p: next((f for f in [*figures, *(f for f, _ in passages)] if (f, p) in passages), None)
                 for p in x["passages"]}
        out.append({"quote": x["quote"], "class": x.get("class", x["status"]), "reason": x.get("reason"),
                    "figures": figures, "own": own,
                    "passages": [{"passage_id": p, "figure_id": owner[p],
                                  **{k: passages.get((owner[p], p), {}).get(k) for k in ("locator", "text")}}
                                 for p in x["passages"]],
                    "facts": [{"fact_id": f, "claim": claims.get(f)} for f in x.get("facts", [])]})
    return out


def measure_claims(model_pass) -> dict[str, Any]:
    if model_pass is None:
        return _not("claims", "Groundedness", "outer", "no model pass given")
    if model_pass.get("status") != "ok":
        return _not("claims", "Groundedness", "outer", f"model pass {model_pass.get('status')}")
    g = model_pass["groundedness"]
    if model_pass.get("ledger_version", 2) >= 3:  # 4 differs only in what the Detective was shown
        return _claims_3(model_pass, g)
    counts = {k: g.get(k, 0) for k in CLAIM_CLASSES}  # a v1 section: declared, pack_only 0
    total = sum(counts.values())
    status = claims_status(**counts)
    if status is None:
        return _not("claims", "Groundedness", "outer", "no anchored ledger item")
    grounded = counts["traced"] + counts["declared"]
    ratio = grounded / total
    rows = [[item["quote"], item.get("class", item["status"]), item["figure_id"] or "—",
             ", ".join(item["passages"]) or "—", ", ".join(item.get("facts", [])) or "—"]
            for item in model_pass["ledger"]]
    unanchored = g.get("unanchored", g.get("invalid", 0))
    after = [[f"{c}", str(n), "", "", ""] for c, n in counts.items()]
    after += [["anchored (the denominator)", str(total), "", "", ""],
              ["unanchored (not claims)", str(unanchored), "", "", ""],
              ["method", g["method"], "", "", ""]]
    return _measure("claims", "Groundedness", "outer", f"{grounded} of {total}",
                    value=round(ratio, 6), share=ratio, status=status,
                    breakdown={"columns": ["Claim (quote)", "Class", "Figure", "Passages", "Facts"],
                               "rows": rows, "after": after},
                    extra={"counts": counts, "unanchored": unanchored, "method": g["method"]})


def _claims_3(model_pass, g) -> dict[str, Any]:
    """The claims measure of a ledger version 3 section: the same six classes and bands, and the
    two others beside them."""
    counts = {k: g[k] for k in CLAIM_CLASSES}
    beside = {k: g[k] for k in BESIDE}
    total, grounded = sum(counts.values()), counts["traced"] + counts["declared"]
    status = claims_status(**counts)
    rows = [[x["quote"], BESIDE.get(x["class"], x["class"]), ", ".join(x["figures"]) or "—",
             ", ".join(f"{t['figure_id']} round {t['round']}" for t in x["turns"]) or "—",
             ", ".join(x["passages"]) or "—", ", ".join(x["facts"]) or "—"]
            for x in model_pass["ledger"]]
    after = [[label, str(n), "", "", "", ""] for label, n in (
        *counts.items(), ("the denominator", total),
        *((f"beside it: {BESIDE[k]}", n) for k, n in beside.items()),
        ("unanchored (not claims)", g["unanchored"]), ("method", g["method"]))]
    if status is None:
        status, display, ratio = "not_assessed", "not assessed", None
        reason = ("no claim but the Editor's own synthesis and those about the debate itself"
                  if any(beside.values()) else "no anchored ledger item")
    else:
        display, ratio, reason = f"{grounded} of {total}", grounded / total, None
    m = _measure("claims", "Groundedness", "outer", display,
                 value=None if ratio is None else round(ratio, 6), share=ratio, status=status,
                 reason=reason,
                 breakdown={"columns": ["Claim (quote)", "Class", "Figures", "Turns", "Passages",
                                        "Facts"], "rows": rows, "after": after},
                 extra={"counts": counts, "beside": beside, "unanchored": g["unanchored"],
                        "method": g["method"]})
    return {**m, "rule": CLAIMS_RULE_3, "note": CLAIMS_NOTE_3}


def _locators(run_dir: Path) -> dict[tuple[str, str], str]:
    path = run_dir / "editor_input.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {(f["figure_id"], p["passage_id"]): p.get("locator") or "—"
            for f in data.get("figures", []) for p in f.get("cited_passages", [])}


def measure_citations(run_dir, events, facts) -> dict[str, Any]:
    checks = [e for e in events if e["type"] == "citation_check" and e.get("figure")]
    if not checks:
        return _not("citations", "Citations", "middle", "no figure turn was checked")
    loc = _locators(run_dir)
    topo_ring = facts["topology"] == "token_ring"
    rows, seen, never, unknown = [], {}, set(), set()
    for e in checks:
        p = e["payload"]
        rnd = e.get("round") or (1 if topo_ring else None)
        for pid in p.get("cited", []):
            key = (e["figure"], pid)
            opened = pid not in p.get("cited_not_opened", [])
            outside = pid in p.get("cited_unknown_ids", [])
            seen.setdefault(key, True)
            if not opened:
                never.add(key)
            if outside:
                unknown.add(key)
            rows.append([e["figure"], "—" if rnd is None else str(rnd), pid,
                         loc.get(key, "—"), "outside the corpus" if outside else
                         "yes" if opened else "no"])
    failed = {}  # V2.1: a passage a recommendation rests on and its figure never opened is one cited and never opened
    for e in events:
        for point in e["payload"]["points"] if e["type"] == "document_points" else ():
            for x in point["checks"]["passages"]:
                if not x["opened"] and (point["figure_id"], x["passage_id"]) not in never | unknown:
                    failed.setdefault((point["figure_id"], x["passage_id"]), (point["round"], x))
    for (fid, pid), (rnd, x) in failed.items():
        outside = x["work"] is None  # its figure's own texts have no such passage
        seen.setdefault((fid, pid), True)
        (unknown if outside else never).add((fid, pid))
        rows.append([fid, str(rnd) if topo_ring else "—", pid, x["locator"] or "—", "outside the corpus" if outside else "no"])
    cited = len(seen)
    opened_n = cited - len(never | (failed.keys() & unknown))
    return _measure("citations", "Citations", "middle", f"{opened_n} of {cited}",
                    value=opened_n, share=opened_n / cited if cited else None,
                    status=citations_status(len(unknown), len(never)) if cited else "signal",
                    breakdown={"columns": ["Figure", "Round", "Passage", "Locator", "Opened"],
                               "rows": rows,
                               "after": [["distinct passages cited", str(cited), "", "", ""],
                                         ["opened every time cited", str(opened_n), "", "", ""]]},
                    extra={"cited": cited, "never_opened": len(never), "outside": len(unknown)})


def _sentence(body: dict[str, Any] | None, hit: dict[str, Any], kind: str) -> str | None:
    """The sentence of what a figure said that holds the matched words, found at the place the
    reconciliation recorded (start_token, in ring.said_text); None when it is not there."""
    try:
        text = said_text(load_stored_turn(kind, body))
    except (ValueError, TypeError, AttributeError, KeyError):
        return None
    at = list(_TOKEN.finditer(text.translate(_CURLY)))
    words = hit["surface"].split()
    here = at[hit["start_token"]:hit["start_token"] + len(words)]
    if [m.group(0).lower() for m in here] != words:
        return None
    start = max((m.end() for m in _SENTENCE_END.finditer(text, 0, here[0].start())), default=0)
    stop = _SENTENCE_END.search(text, here[-1].end())
    return text[start:stop.start() if stop else len(text)].strip()


# A line's end, or a full stop, question or exclamation mark (and any closing quote) before a space.
_SENTENCE_END = re.compile(r"\n|(?<=[.!?])\s+|(?<=[.!?][\"'”’)])\s+")


def detective_evidence(events, detective, model_pass) -> dict[str, Any]:
    """The Detective's findings with their evidence, and each turn as it left it."""
    ran = model_pass is not None and model_pass.get("status") == "ok"
    bodies: dict[tuple[str, int], tuple[str, dict[str, Any]]] = {}
    for e in events:
        if e["type"] in ("contribution", "ring_turn"):
            p = e["payload"]
            bodies[e.get("figure"), p.get("round") or 1] = (e["type"], p.get("turn") or p.get("contribution"))
    used = {(b["figure_id"], b["round"], b["number"]): b["used_as"]
            for b in (model_pass or {}).get("bridges") or []}
    soft_by = ((model_pass or {}).get("soft_findings_by_turn") or {}) if ran else {}
    hard, soft, turns = [], [], []
    for fid, ts in (detective or {}).get("figures", {}).items():
        for t in ts:
            rnd = t["round"] or 1
            kind, body = bodies.get((fid, rnd), ("contribution", None))
            for h in t.get("hard", []):
                hard.append({"figure_id": fid, "round": t["round"], "surface": h["surface"],
                             "lineages": h["lineages"], "sentence": _sentence(body, h, kind)})
            # The reading's own verdict on an explanation where there is one, else code's signal.
            unused = [b["concept"] for b in t.get("signals", {}).get("bridges_unused", [])
                      if used.get((fid, rnd, b["number"]), "not_used") == "not_used"]
            turns.append({"figure_id": fid, "round": t["round"], "seat": t["seat"],
                          "checked": bool(t.get("reconciled")),
                          "hard": [h["surface"] for h in t.get("hard", [])],
                          "soft": len(soft_by.get(f"{fid}:{rnd}", [])) if ran else None,
                          "refused": [q["concept"] for q in
                                      t.get("questions_sent_to_oracle", {}).get("items", [])],
                          "unused": unused,
                          "extra_opened": len(t.get("signals", {}).get("opened_not_surfaced", []))})
    for found in soft_by.values():
        soft += [{"figure_id": f["turn"]["figure_id"], "round": f["turn"]["round"],
                  **{k: f[k] for k in ("quote", "kind", "confidence", "reason")}} for f in found]
    return {"hard_items": hard, "soft_items": soft,
            "turns": sorted(turns, key=lambda t: (t["round"] or 1, t["seat"] or 0)),
            "pass_status": (model_pass or {}).get("status", "not_run"),
            "catch": catch_rate(model_pass.get("prompt_sha256")) if ran else None}


REPORT_FAILED = "The Detective's report failed. Nothing was checked."


def measure_detective(detective, model_pass, failed: bool = False) -> dict[str, Any]:
    """failed (P10-J): the run's own report was never made (choir.view's `detective.failed`)."""
    if detective is None and model_pass is None and failed:
        return _measure("detective", "Detective", "inner", REPORT_FAILED, reason=REPORT_FAILED)
    if detective is None and model_pass is None:
        return _not("detective", "Detective", "inner", "no Detective report and no model pass")
    turns = [t for ts in (detective or {}).get("figures", {}).values() for t in ts]
    audited = sum(1 for t in turns if t.get("reconciled"))
    hard = (detective or {}).get("run_level", {}).get("hard_findings", 0)
    ran = model_pass is not None and model_pass.get("status") == "ok"
    soft = model_pass["soft_count"] if ran else None
    soft_by = (model_pass or {}).get("soft_findings_by_turn", {}) if ran else {}
    status = detective_status(hard, soft)
    if status == "signal":
        display = ("nothing found; " + catch_line(model_pass.get("prompt_sha256")) if ran
                   else "no hard findings; soft not assessed")
    else:
        display = f"{hard} hard · {soft if soft is not None else 'not assessed'} soft"
    rows = []
    for t in turns:
        fid = next(k for k, ts in detective["figures"].items() if t in ts)
        key = f"{fid}:{t['round'] if t['round'] is not None else 1}"
        signals = {k: (len(v) if isinstance(v, list) else int(v))
                   for k, v in t.get("signals", {}).items() if v}
        rows.append(["—" if t["round"] is None else str(t["round"]),
                     "—" if t["seat"] is None else str(t["seat"]), fid,
                     str(len(t.get("hard", []))),
                     str(len(soft_by.get(key, []))) if ran else "not assessed",
                     ", ".join(f"{k} {v}" for k, v in signals.items()) or "—"])
    after = []
    for fid, ts in (detective or {}).get("figures", {}).items():
        for t in ts:
            for q in t.get("questions_sent_to_oracle", {}).get("items", []):
                after.append([f"the question sent to the Oracle (K22): {fid} round "
                              f"{t['round'] or 1}", q["concept"], "", "", "", ""])
    if ran:
        for fs in soft_by.values():
            for f in fs:
                after.append([f"soft finding ({f['kind']}, {f['confidence']}): "
                              f"{f['turn']['figure_id']} round {f['turn']['round']}",
                              f["quote"], "", "", "", ""])
        for b in model_pass.get("bridges", []):
            after.append([f"bridge {b['figure_id']} round {b['round']} #{b['number']}: "
                          f"{b['used_as']}", b["quote"] or "—", "", "", "", ""])
    elif model_pass is not None:
        after.append(["model pass", model_pass.get("status", "?"), "", "", "", ""])
    return _measure("detective", "Detective", "inner", display, value=hard,
                    share=(audited / len(turns)) if turns else (1.0 if ran else None),
                    status=status,
                    breakdown={"columns": ["Round", "Seat", "Figure", "Hard", "Soft", "Signals"],
                               "rows": rows, "after": after},
                    extra={"turns_audited": audited, "hard": hard, "soft": soft,
                           "catch_line": catch_line(model_pass.get("prompt_sha256"))
                           if ran else None})


# ---------------------------------------------------------------- the deliberation cluster


def measure_steering(events) -> dict[str, Any]:
    """The score that stood: the last one. With the Researcher the first was provisional, and after a
    correction it was another question's."""
    p = _last(events, "host_scoring")
    if p is None:
        return _not("steering", "Steering", "outer", "the Host did not score this question")
    total = p["governing_total"]
    rows = []
    cls = _last(events, "host_classification")
    if cls:
        units = cls["classification"]["units"]
        unit = units[p.get("governing_unit", 0)]
        rows = [[d.replace("_", " "), f"{unit[d]['score']} of 2", unit[d]["rationale"]]
                for d in DIMENSIONS if d in unit]
    return _measure("steering", "Steering", "outer",
                    f"{total} of {HOST_MAX} · {p['topology'].replace('_', '-')}",
                    value=total, share=total / HOST_MAX, status="signal",
                    breakdown={"columns": ["Dimension", "Score", "Rationale"], "rows": rows,
                               "after": [["threshold", f"{TOKEN_RING_FROM} of {HOST_MAX}",
                                          p.get("rule", "")]]},
                    extra={"threshold": TOKEN_RING_FROM, "threshold_share":
                           TOKEN_RING_FROM / HOST_MAX, "topology": p["topology"]})


def _ring_turns(events):
    return [e for e in events if e["type"] == "ring_turn"]


def measure_stop_votes(events, facts) -> dict[str, Any]:
    if facts["topology"] is None:
        return _not("stop_votes", "Stop votes", "middle", "no Choir in this run")
    if facts["topology"] != "token_ring":
        return _not("stop_votes", "Stop votes", "middle", "hub-and-spoke has no rounds",
                    status="not_in_topology")
    turns = _ring_turns(events)
    if not turns:
        return _not("stop_votes", "Stop votes", "middle", "no ring turn after round 1")
    votes = {}
    for e in events:
        if e["type"] == "round_complete" and e["payload"].get("stop"):
            for fid, v in e["payload"]["stop"].get("votes", {}).items():
                votes[(e["payload"]["round"], fid)] = v
    rows, yes = [], 0
    for e in turns:
        p = e["payload"]
        v = votes.get((p["round"], e["figure"]), "—")
        yes += v == "no_material_change"
        rows.append([str(p["round"]), str(p["seat"]), e["figure"],
                     ", ".join(p["turn"]["declarations"]) or "—", v])
    return _measure("stop_votes", "Stop votes", "middle", f"{yes} of {len(turns)}", value=yes,
                    share=yes / len(turns), status="signal",
                    breakdown={"columns": ["Round", "Seat", "Figure", "Declarations", "Vote"],
                               "rows": rows, "after": []},
                    extra={"ring_turns": len(turns)})


def measure_challenges(events, facts) -> dict[str, Any]:
    if facts["topology"] is None:
        return _not("challenges", "Challenges", "inner", "no Choir in this run")
    if facts["topology"] != "token_ring":
        return _not("challenges", "Challenges", "inner", "hub-and-spoke has no exchange",
                    status="not_in_topology")
    turns = _ring_turns(events)
    if not turns:
        return _not("challenges", "Challenges", "inner", "no ring turn after round 1")
    rows, challenges, questions, disagrees = [], 0, 0, 0
    for e in turns:
        t, rnd = e["payload"]["turn"], str(e["payload"]["round"])
        for s in t["stances"]:
            disagrees += s["relation"] == "disagrees"
            rows.append([rnd, e["figure"], f"stance: {s['relation']} → {s['to']}", s["quote"]])
        for c in t["challenges"]:
            challenges += 1
            rows.append([rnd, e["figure"], f"challenge → {c['to']}: {c['claim']}", c["quote"]])
        if t.get("question"):
            questions += 1
            q = t["question"]
            rows.append([rnd, e["figure"], f"question → {q['to']}: {q['text']}", q["quote"]])
    raised = challenges + questions
    return _measure("challenges", "Challenges", "inner",
                    "No contest" if raised == 0 else
                    f"{challenges} challenge(s) · {questions} question(s)",
                    value=raised, share=raised / len(turns), status="signal",
                    breakdown={"columns": ["Round", "Figure", "Object", "Quote"], "rows": rows,
                               "after": []},
                    extra={"challenges": challenges, "questions": questions,
                           "disagrees": disagrees})


def measure_independence(convergence) -> dict[str, Any]:
    if convergence is None:
        return _not("independence", "Independence", "strip", "no convergence report given")
    snaps = convergence["snapshots"]
    first, last = snaps.get("round_1"), snaps.get("last_round")

    def ex(s):
        return None if s is None else s["phrasing"]["excess"]

    def top(s):
        return (s["phrasing"]["top_shared"] or [None])[0] if s else None

    best = top(last) or top(first)
    if last is not None:
        display = f"phrasing beyond sources {ex(first)} → {ex(last)}"
    else:
        display = f"phrasing beyond sources {ex(first)} (round 1 only)"
    if best:
        display += f" · most shared: \"{best['trigram']}\" ({best['figures']} figures)"

    def stats(s, part, field):
        if s is None or s.get(part) is None:
            return "—"
        vals = [p[field] for p in s[part]["pairs"] if p[field] is not None]
        return "—" if not vals else f"mean {sum(vals) / len(vals):.6f} · max {max(vals):.6f}"

    rows = []
    for name, part, field in (("phrasing: answers", "phrasing", "answer"),
                              ("phrasing: sources", "phrasing", "source"),
                              ("meaning: positions", "meaning", "position"),
                              ("meaning: sources", "meaning", "source")):
        rows.append([name, stats(first, part, field), stats(last, part, field)])
    rows.append(["phrasing excess", str(ex(first)), str(ex(last))])
    def mex(s):
        return None if s is None or s.get("meaning") is None else s["meaning"]["excess"]

    rows.append(["meaning excess", str(mex(first)), str(mex(last))])
    after = []
    for name, s in (("round 1", first), ("last round", last)):
        for t in (s or {}).get("phrasing", {}).get("top_shared", []):
            after.append([f"shared, {name}", f"\"{t['trigram']}\"", f"{t['figures']} figures"])
    return _measure("independence", "Independence", "strip", display, value=ex(last or first),
                    share=None, status="signal",
                    breakdown={"columns": ["Measure", "Round 1", "Last round"], "rows": rows,
                               "after": after})


# ---------------------------------------------------------------- inputs and assembly


def read_input(path: Path | None) -> tuple[Any, dict[str, Any] | None]:
    if path is None or not Path(path).is_file():
        return None, None
    data = Path(path).read_bytes()
    # File name and SHA-256 only: a report never carries a directory, absolute or relative.
    return json.loads(data), {"file": Path(path).name, "sha256": sha256_bytes(data)}


def pick_model_pass(data: Any, run_id: str) -> tuple[dict[str, Any] | None, str | None]:
    """A model-pass section, a Detective report holding one, or a 6f.3 rescore.json (this run's
    unplanted control). Returns (section, which)."""
    if data is None:
        return None, None
    if "items" in data:
        hits = [i for i in data["items"] if i.get("kind") == "control" and i["name"] == run_id]
        if len(hits) != 1:
            raise InputMismatch(f"rescore.json has {len(hits)} control item(s) for {run_id}")
        return {**hits[0]["section"], "usage": hits[0].get("usage") or
                hits[0]["section"].get("usage")}, f"rescore.json control {run_id}"
    if "model_pass" in data:
        return data["model_pass"], "the Detective report's model_pass section"
    if "status" in data:
        return data, "a model-pass section"
    raise InputMismatch("--model-pass is neither a section, a Detective report nor a rescore.json")


def events_hash_upto(run_dir: Path, upto_seq: int | None) -> str:
    """The SHA-256 a report's events_sha256 must equal: of events.jsonl's lines up to and
    including seq upto_seq (6f.5), or of the whole file when a report names no seq (a 6f.1
    replay)."""
    from choir.detective import events_prefix
    if upto_seq is None:
        return sha256_bytes((Path(run_dir) / "events.jsonl").read_bytes())
    try:
        return events_prefix(run_dir, upto_seq)[2]
    except ValueError as error:
        raise InputMismatch(str(error)) from None


def _check_run(data: dict[str, Any] | None, facts: dict[str, Any], label: str,
               run_dir: Path) -> None:
    if data is None:
        return
    run = data.get("run", {})
    if run.get("run_id") not in (None, facts["run_id"]):
        raise InputMismatch(f"{label} is for {run.get('run_id')}, not {facts['run_id']}")
    if run.get("events_sha256") is None:
        return
    if run["events_sha256"] != events_hash_upto(run_dir, run.get("events_upto_seq")):
        upto = run.get("events_upto_seq")
        raise InputMismatch(f"{label} was built from another version of {facts['run_id']}'s "
                            "events.jsonl" + (f" (up to seq {upto})" if upto is not None else ""))


STAGE_SHORT = {"preflight": "before the start", "host_triage": "at the Host", "host_score": "at the Host",
               "host_cast": "at the Host", "researcher": "at the research", "intervention": "at the research",
               "choir": "at the figures", "editor": "at the Editor", "detective": "at the Detective",
               "unknown": "place unknown"}


def run_centre(facts, figures, ended) -> list[str]:
    """The centres: one short figure, and two or three small words under it, always inside the hole."""
    if ended:
        return ["Stopped" if ended["class"] == "stopped" else "Failed", STAGE_SHORT[ended["stage"]]]
    return [str(facts["status"] or "Unfinished").capitalize(),
            f"{figures['value']} of {figures['cast_size']} figures" if figures.get("cast_size")
            else "no figures"]


def evidence_centre(claims) -> list[str]:
    return ["–", "not assessed"] if claims["status"] == "not_assessed" else [claims["display"],
                                                                            "claims grounded"]


def deliberation_centre(challenges: dict[str, Any]) -> list[str]:
    """Every challenge, direct question and disagreeing stance, as one number; the list says which."""
    if challenges["status"] == "not_in_topology":
        return ["Alone", "no debate"]
    if challenges["status"] == "not_assessed":
        return ["–", "no debate"]
    n = challenges["challenges"] + challenges["questions"] + challenges["disagrees"]
    return [str(n), "contest raised" if n == 1 else "contests raised"]


# ---------------------------------------------------------------- what the report's words need (P10-J)

# A run from before the `failure` annotation (8a) names its failure only by the exception's class.
_STAGE_OF = {"HostTriageInvalid": ("host_triage", "invalid"), "HostScoreInvalid": ("host_score", "invalid"),
             "HostCastInvalid": ("host_cast", "invalid"), "EditorInvalid": ("editor", "invalid"),
             "ResearcherFailed": ("researcher", "researcher_failed"), "ChoirHardFail": ("choir", "hard_fail")}
# Where a run had got to: the latest of these events, for one that was stopped.
_STAGE_AT = {"host_bound": "host_triage", "host_score_bound": "host_score", "host_cast_bound": "host_cast",
             "research_input": "researcher", "intervention_bound": "intervention", "figure_bound": "choir",
             "editor_bound": "editor", "detective_bound": "detective"}


def how_it_ended(run_dir: Path, events, facts) -> dict[str, Any] | None:
    """{stage, class, figures, source (a budget stop's), reasons} of a run that failed or was stopped, else
    None. Codes only: an error's text is never in it (Decisions N8)."""
    if facts["status"] not in ("failed", "aborted"):
        return None
    if facts["status"] == "aborted":
        at = [_STAGE_AT[e["type"]] for e in events if e["type"] in _STAGE_AT]
        return {"stage": at[-1] if at else "unknown", "class": "stopped", "figures": {}, "reasons": []}
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    named = (summary.get("annotations") or {}).get("failure") or {}
    raised = re.match(r"\w*", str(facts["failure"] or "")).group(0)
    stage, cls = _STAGE_OF.get(raised, ("unknown", "other"))
    figures = named.get("figures")
    if figures is None and (named.get("class") or cls) == "hard_fail":
        figures = {e["figure"]: e["payload"].get("failure_class") for e in events
                   if e["type"] == "figure_failed" and e.get("figure")}
    return {"stage": named.get("stage") or stage, "class": named.get("class") or cls,
            "figures": figures or {}, "source": named.get("source"),
            "reasons": list((_first(events, "researcher_failed") or {}).get("payload", {})
                            .get("reasons") or [])}


def research_passes(events) -> list[dict[str, Any]]:
    """Each pass the Researcher made that the figures' facts came from: the last before the panel (a
    corrected question is researched again) and the one after a round. Sources, dates and quotes'
    lengths as the pack holds them; the gaps' texts from its input when it made no pack."""
    passes: list[dict[str, Any]] = []
    for e in (e for e in events if e["role"] == "researcher"):
        kind, p = e["type"], e["payload"]
        if kind == "research_input":
            passes.append({"stage": p.get("stage") or "pre_panel", "searches": [], "pages": [],
                           "refused": [], "usd": 0.0, "titles": {},
                           "gaps": [{"text": g["text"], "status": None, "accepted": [], "rejected": []}
                                    for g in p["input"]["gaps"]]})
        if not passes:
            continue
        now = passes[-1]
        if kind == "round_trip":
            now["usd"] += p["est_cost_usd"]
        elif kind == "research_query":
            now["searches"].append({"id": p["query_id"], "query": p["query"], "results": None})
            now["usd"] += EXA_PRICE_PER_REQUEST_USD
        elif kind == "research_results":
            for s in now["searches"]:
                if s["id"] == p["query_id"]:
                    s["results"] = len(p.get("results") or [])
            now["titles"].update({r["url"]: r.get("title") for r in p.get("results") or [] if "url" in r})
        elif kind == "research_refused":
            now["refused"].append(p["reason"])
        elif kind == "research_fetch":
            now["pages"].append({"url": p["url"], "title": now["titles"].get(p["url"]),
                                 "status": p["status"]})
        elif kind == "fact_pack":
            now["gaps"] = [{"text": g["text"], "status": g["status"],
                            "accepted": [_fact(c) for c in g["accepted"]],
                            "rejected": [{**_fact(r["claim"]), "reasons": r["reasons"]}
                                         for r in g["rejected"]]} for g in p["pack"]["gaps"]]
    before = [p for p in passes if p["stage"] == "pre_panel"][-1:]
    kept = before + [p for p in passes if p["stage"] != "pre_panel"]
    return [{**{k: v for k, v in p.items() if k != "titles"}, "usd": round(p["usd"], 8)} for p in kept]


def _fact(c) -> dict[str, Any]:
    return {"claim": c["claim"], "url": c["url"], "date": c.get("date"),
            "contestation": c.get("contestation"), "extract_words": word_count(c["extract"])}


def wording(convergence) -> dict[str, Any] | None:
    """{first, last}: each snapshot's shared wording as the means over the pairs, the gap between them,
    and the phrase most figures share; `last` None when there was one round."""
    if convergence is None:
        return None

    def snapshot(s):
        if s is None:
            return None

        def mean(field):
            values = [p[field] for p in s["phrasing"]["pairs"] if p[field] is not None]
            return sum(values) / len(values) if values else None
        best = (s["phrasing"]["top_shared"] or [None])[0]
        return {"answers": mean("answer"), "books": mean("source"), "gap": s["phrasing"]["excess"],
                "phrase": best and best["trigram"], "phrase_figures": best and best["figures"],
                "round": max((f["round"] for f in s["figures"].values() if f.get("round")), default=None)}
    return {k: snapshot(convergence["snapshots"].get(name))
            for k, name in (("first", "round_1"), ("last", "last_round"))}


def _people(figure_ids) -> list[dict[str, str]]:
    from host.cast import load_roster
    names = {f.figure_id: f.name for f in load_roster()}
    return [{"figure_id": f, "name": names.get(f, f)} for f in figure_ids]


def what_was_found(run_dir, events, facts, record, convergence) -> dict[str, Any]:
    """The run's facts that belong to no one measure. casts (P10-J): the Host's two fours and which was
    asked, or None where there were not two."""
    decided = (_first(events, "host_decision_record") or {}).get("payload") or {}
    scores = [e["payload"] for e in events if e["type"] == "host_scoring"]
    classified = [e["payload"]["classification"]["units"] for e in events
                  if e["type"] == "host_classification"]
    score = {"governing_total": scores[-1]["governing_total"], "topology": scores[-1]["topology"],
             "status": scores[-1].get("score_status")} if scores else None
    unit = classified[-1][scores[-1].get("governing_unit") or 0] if scores and classified else {}
    first = decided.get("scoring_provisional")
    triage = (_last(events, "host_triage") or {}).get("triage") or {}
    passes = research_passes(events)
    needed = None if triage.get("outcome") != "proceed" else any(
        g.get("kind") == "needs_research" for g in triage.get("factual_gaps") or [])
    seen = (record.get("research") or {})
    two = record["host"] and record["host"]["alternates"]
    said = [e["payload"] for e in events if e["type"] == "user_response"
            and e["payload"].get("kind") == "correction"]
    casts = {"asked": record["host"]["cast_asked"], "by_you": bool(said) and said[-1]["via"] in (
        "http", "terminal") and bool(said[-1]["answer"].get("accept")), "first": _people(record["host"]["selected"]),
             "alternates": _people(two)} if two else None
    return {"casts": casts, "ended": how_it_ended(run_dir, events, facts), "research": passes, "research_needed": needed,
            "search_usd": round(sum(len(p["searches"]) for p in passes) * EXA_PRICE_PER_REQUEST_USD, 6),
            "pack_unseen": bool(seen.get("view")) and seen.get("choir_input_schema_version") == "2",
            "stood": score, "provisional": first and {k: first[k] for k in ("governing_total", "topology")},
            "dimensions": [{"dimension": d, "points": unit[d]["score"], "rationale": unit[d]["rationale"]}
                           for d in DIMENSIONS if d in unit], "wording": wording(convergence)}


def build_scorecard(run_dir: Path, detective: Path | None = None,
                    convergence: Path | None = None,
                    model_pass: Path | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir)
    events = load_events(run_dir)
    facts = run_facts(run_dir, events)
    det, det_ref = read_input(detective if detective is not None
                              else run_dir / "detective.json")
    conv, conv_ref = read_input(convergence if convergence is not None
                                else run_dir / "convergence.json")
    _check_run(det, facts, "the Detective report", run_dir)
    _check_run(conv, facts, "the convergence report", run_dir)
    mp_data, mp_ref = read_input(model_pass)
    section, which = pick_model_pass(mp_data, facts["run_id"])
    if section is None and det is not None and \
            (det.get("model_pass") or {}).get("status", "not_run") != "not_run":
        section, which, mp_ref = det["model_pass"], "the Detective report's model_pass section", \
            det_ref
    if mp_ref is not None:
        mp_ref = {**mp_ref, "used": which}
    if section is not None and section.get("input_sha256"):
        # The pass must have read this run's own compiled input (6f.3), not a planted copy. A
        # pass from before 7b.2 read input schema 1, one from 7b.2 schema 2: both are still
        # compiled, byte for byte.
        from choir.detective_input import SCHEMA_VERSION as INPUT_SCHEMA
        from choir.detective_model import ledger_input
        version = section.get("ledger_version", 2)  # what else its input held (P10-I, P10-J)
        compiled, error = {}, None
        for schema in (INPUT_SCHEMA, 2, 1):
            try:
                compiled[schema] = sha256_bytes(ledger_input(
                    run_dir, section.get("input_events_upto_seq"), schema, version))  # a live pass's prefix
            except (OSError, KeyError, ValueError) as caught:
                error = error or caught
            if compiled.get(schema) == section["input_sha256"]:
                break
        matched = next((n for n, sha in compiled.items() if sha == section["input_sha256"]), None)
        if matched is None and not compiled:
            # Its input cannot be compiled again here (a corpus missing, say), so the pass cannot
            # be verified: it is not used, and the report says why.
            mp_ref = {**mp_ref, "input_matches_run": None,
                      "used": f"not used: its input could not be compiled again ({error!r})"}
            section = None
        elif matched is None:
            shown = compiled.get(INPUT_SCHEMA) or next(iter(compiled.values()))
            raise InputMismatch(f"the model pass read input {section['input_sha256'][:12]}…, "
                                f"not this run's compiled input {shown[:12]}…")
        else:
            mp_ref = {**mp_ref, "input_sha256": compiled[matched], "input_matches_run": True,
                      "input_schema": matched}

    run = [measure_cost(events, section), measure_time(events, facts),
           measure_figures(events, facts)]
    evidence = [measure_claims(section), measure_citations(run_dir, events, facts),
                measure_detective(det, section, report_failed(events))]
    deliberation = [measure_steering(events), measure_stop_votes(events, facts),
                    measure_challenges(events, facts)]
    figures = run[2]
    claims, challenges = evidence[0], deliberation[2]
    ran = section is not None and section.get("status") == "ok"
    statements = [STATEMENTS["coverage"], STATEMENTS["self_limitation"]]
    if not ran:
        statements.append(STATEMENTS["not_yet"])
    record = build_record(run_dir, events)  # what was said, for the reader (6f.5c)
    found = what_was_found(run_dir, events, facts, record, conv)
    if ran:
        claims["items"] = claim_items(run_dir, events, section, record)
        claims["ledger_version"] = section.get("ledger_version", 2)
    evidence[2].update(detective_evidence(events, det, section))
    if det is None and section is None and report_failed(events):
        evidence[2]["pass_status"] = "report_failed"
    return {
        "rules_version": RULES_VERSION,
        "facts": {**facts, "answer": editor_answer(run_dir, events),
                  "host_answer": host_answer(events)},
        "record": record, "found": found,
        "inputs": {"run": {"file": "events.jsonl", "run_id": facts["run_id"],
                           "sha256": facts["events_sha256"]},
                   "detective": det_ref, "convergence": conv_ref, "model_pass": mp_ref},
        "clusters": [
            {"key": "run", "title": "The run", "subtitle": "What it cost", "measures": run,
             "centre": run_centre(facts, figures, found["ended"]),
             "fills": ("Cost fills half a cent per 1% up to $0.50; time 6 s per 1% up to 600 s; "
                       "figures by the share that contributed.")},
            {"key": "evidence", "title": "The evidence",
             "subtitle": "What the answer stands on", "measures": evidence,
             "centre": evidence_centre(claims),
             "fills": ("Claims fill by the share grounded; citations by the share opened; the "
                       "Detective by the share of turns audited.")},
            {"key": "deliberation", "title": "The deliberation",
             "subtitle": "How they argued", "measures": deliberation,
             "centre": deliberation_centre(challenges),
             "fills": ("Steering fills by the Host's score out of 10, the tick at the threshold; "
                       "stop votes and challenges by their share of ring turns.")},
        ],
        "independence": measure_independence(conv),
        "statements": statements,
        "legend": [{"status": s, "word": STATUS_WORDS[s], "colour": COLOURS[s]}
                   for s in ("green", "amber", "red", "signal")],
    }
