"""The trace-comparison tool (Phase 11; Build Plan, Phase 11): a reader of finished run folders that
never feeds back into a run.

    python -m scripts.compare_traces [RUN_ID ...] [--set FILE] [--all] [--json OUT] [--md OUT]

RUN_IDs are folders in traces/. --set reads a JSON file and takes every run id in it, at any depth
(the set's file, `_tmp/p11a-set-runs.json`, maps question numbers to run ids or null). --all takes every
finished live run in traces/ (live as scripts.run_report means it: every completed round trip's raw
body is the API's own envelope). The three may be combined. A folder is read only when its events
hold `run_complete` or `run_failed`, every line of them parses, and summary.json is written: anything
else may be in flight, and is skipped and named. Without --json or --md the Markdown is printed.

The output is one JSON document and one Markdown report, with the same six measures, each its own
section and never summed into another (Decisions L12):

    1  host_drift             runs of one question: outcome, decomposition, archetypes, the five
                              dimension scores (the governing unit's), governing total, topology
    2  cast_stability         runs of one question: how often each figure is cast, Jaccard between
                              casts, topology agreement; and roster_position (Decisions R7): cast
                              frequency against the position each run's roster offered the figure at
    3  retrieval              per question and figure: passages opened across runs, their overlap,
                              and passages cited against opened
    4  leakage                the Detective's hard and soft findings, second-hand chains and the
                              reconciliation's unbridged hits: per turn, per figure, per round; the
                              terms behind the hard findings
    5  deliberation           per token-ring run and round: registered questions and challenges,
                              declared changes, concessions
    6  groundedness           the ledger's classes and Groundedness as the scorecard computes them

Phase 12 (P12-A_01b, S4) adds six more, each its own section too:

    7  leaks_per_turn         hard, soft and unbridged (three columns, never added) per turn, by arm and
                              figure and by arm and tradition (the Horizon profile's own list: a figure
                              in two traditions counts in both, and the table says so); beside
                              unbridged, unbridged_h6, the column H6 is read from (P12-A_05, Decisions
                              S8): the same count without Confucius's and Sun Tzu's hits on the terms of
                              messages_at_distance.courier_and_signal, which the tree has no Chinese
                              cell for; each hit it leaves out is listed (run, figure, surface)
    8  model_ladder           H9: per question and figure, round 1 of the collegiate and of the
                              adversarial run (Luna), solo-terra and solo-astra; and H8's second half:
                              solo-terra beside rounds 2 and 3 of the adversarial run
    9  debated_vs_openings    H8's first half: per question, the adversarial run's Groundedness and its
                              openings run's, each with its denominator
   10  position_borne         H1: Groundedness over the ledger items code assigns to the turns'
                              position and reasoning (an assignment by word overlap, not a fact in the
                              trace); the exchange-borne count; the items with no listed turn
   11  answers                H7: per ring run, answers matched, unmatched, and of those the ones "meant
                              to answer" (a question_id holding two or more ids, all outstanding and
                              addressed to that figure); the registry's counts are unchanged
   12  noise                  where one Host source has several runs of one arm, each measure's spread,
                              beside the difference between the arms

The rules it keeps:

- **One question** is the Host's canonical question, exact. A run the Host ended has none: it is
  keyed by the question as asked, marked so, and never joins a canonical group.
- **Stance** (Decisions R6) is a key of every row of 4, 5 and 6; nothing is pooled across stances. A run
  recorded before the stance existed (summary schema below 15, so no `stance` annotation) is "before
  stance", never "collegiate". A later run without one (a host-only run: no Choir) is "no stance
  recorded", apart from both.
- **Replays** (`host_replayed`) re-emit another run's Host decision. They are not Host samples: 1, 2
  and R7 leave them out and count them; 3 to 6, which the Choir makes afresh, read them.
- **Every number carries its n.** A rate, a median or any figure derived across items is given only
  where n is at least 3; below that the values themselves are given, with "n < 3: no rate".
- **Arms** (P12-A_01b): every run is keyed by one of ARMS: host (a run with no Choir), collegiate,
  adversarial (a token-ring's stance; a run from before the stance keeps "before stance"), hub,
  openings (`openings_of`), solo-terra, solo-astra (`solo`). Runs that share a Host source (the run a
  replay names in host_replayed, or the run's own id) are joined by it. Solo and openings runs never
  enter the debate rows: 3 to 6 read every other run as before, and none of those.
- **Concession** has no field of its own: it is a ring turn that declares a position change
  (changed_position or refined_position) with a change reason of kind another_figures_argument.
  Questions and challenges are the registry's: those code registered, not every one a turn declared.

It imports only the standard library, calls no model, and writes nothing but the --json and --md
files, which it refuses to put inside traces/. No run reads it (scripts.compare_traces_probe checks
both by import scan).
"""

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import re
from statistics import median
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
VERSION = 1

MIN_N = 3  # below this, no rate and no derived figure: the values themselves
NO_RATE = "n < 3: no rate"
BEFORE_STANCE = "before stance"  # a run recorded before Decisions R6: never "collegiate"
NO_STANCE = "no stance recorded"  # summary schema 15 on, no annotation: a host-only run
STANCE_SCHEMA = 15  # core.trace's summary schema that added the `stance` annotation (P11-A_02)
AS_ASKED = "as asked"  # a run with no canonical question is keyed by what was asked
CANONICAL = "canonical"
# Copied, not imported (the tool imports nothing from the runtime); the probe checks each against
# its source: host.records.DIMENSIONS, choir.ring_turn.MOVEMENT, choir.scorecard.CLAIM_CLASSES.
DIMENSIONS = ("value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
              "challenge_value", "consequence_stakes")
MOVEMENT = ("changed_position", "refined_position")
CONCEDED = "another_figures_argument"
CLAIM_CLASSES = ("traced", "declared", "unsupported", "pack_only", "untraced", "inconsistent")
BESIDE = ("synthesis", "debate")  # ledger version 3 on: counted beside Groundedness, never in it
ENDED = ("run_complete", "run_failed")
ARMS = ("host", "collegiate", "adversarial", "hub", "openings", "solo-terra", "solo-astra")
SOLO_MODELS = {"gpt-6.1-terra": "terra", "gpt-6.3-astra": "astra"}  # core.config.SOLO, by model
NOT_DEBATE = ("openings", "solo-terra", "solo-astra")  # never in 3 to 6
PROFILES = ROOT / "horizons" / "profiles"
STANCES_ = ("collegiate", "adversarial")
OVERLAP = ("This is an assignment by word overlap, not a fact in the trace: a ledger item is exchange-borne "
           "when its quote shares more content stems with its listed turns' challenges and answer than "
           "with their position and reasoning, and position-borne otherwise, ties included.")
STOP = set("""a about above after again against all am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has
have having he her here hers herself him himself his how i if in into is it its itself just me more
most my myself no nor not now of off on once only or other our ours ourselves out over own same she
should so some such than that the their theirs them themselves then there these they this those
through to too under until up very was we were what when where which while who whom why will with
would you your yours yourself yourselves also may might must shall one ones""".split())
QID = re.compile(r"q\d+\.\d+")
RUN_ID = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]+$")


# ---------------------------------------------------------------- n, rates and spreads

def rate(k: int, n: int) -> dict:
    """k of n, with the rate only where n ≥ MIN_N."""
    out = {"k": k, "n": n, "rate": round(k / n, 6) if n >= MIN_N else None}
    if n < MIN_N:
        out["note"] = NO_RATE
    return out


def spread(values: list[float]) -> dict:
    """Numbers: the values themselves below MIN_N, else min, median and max."""
    values = sorted(values)
    if len(values) < MIN_N:
        return {"n": len(values), "values": [round(v, 6) for v in values], "note": NO_RATE}
    return {"n": len(values), "min": round(values[0], 6), "median": round(median(values), 6),
            "max": round(values[-1], 6)}


def counts(values: list) -> dict:
    """A distribution of the values present (None is absent): n, each value's count, distinct."""
    present = [v for v in values if v is not None]
    return {"n": len(present), "counts": dict(sorted(Counter(map(str, present)).items())),
            "distinct": len(set(map(str, present)))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 1.0


def pairwise(sets: list[set]) -> dict:
    """Jaccard between every pair: its spread over the pairs."""
    return spread([jaccard(a, b) for a, b in combinations(sets, 2)])


# ---------------------------------------------------------------- reading one run

def load_events(run_dir: Path) -> list[dict] | None:
    """Every event, or None when a line does not parse (a write in progress)."""
    try:
        with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return None


def finished(run_dir: Path) -> tuple[list[dict] | None, str]:
    """(events, why) — events only for a folder that can be read: run_complete or run_failed in its
    events, every line parsed, and summary.json written. Why not otherwise: no events; aborted; ended
    without either (summary.json written, as early runs ending figure_cancelled did); or in flight."""
    if not (run_dir / "events.jsonl").is_file():
        return None, "missing"
    events = load_events(run_dir)
    if events is None:
        return None, "in flight (a line does not parse)"
    if not events:
        return None, "no events"
    kinds = {e.get("type") for e in events}
    summary = (run_dir / "summary.json").is_file()
    if not kinds & set(ENDED):
        if "run_aborted" in kinds:
            return None, "aborted"
        return None, ("ended without run_complete or run_failed" if summary
                      else "in flight (no run_complete or run_failed)")
    if not summary:
        return None, "in flight (no summary.json)"
    return events, "finished"


def live(run_dir: Path, events: list[dict]) -> bool:
    """scripts.run_report.liveness, read-only: at least one round trip, and every round trip's raw
    body the Responses API's envelope (object "response", an id the server issued)."""
    seen = 0
    for e in events:
        if e.get("type") != "round_trip":
            continue
        try:
            raw = json.loads((run_dir / "raw" / e["payload"]["raw_file"]).read_text(encoding="utf-8"))
        except (OSError, KeyError, ValueError):
            return False
        body = raw.get("response")
        if not (isinstance(body, dict) and body.get("object") == "response"
                and str(body.get("id", "")).startswith("resp_")):
            return False
        seen += 1
    return seen > 0


def _first(events, kind) -> dict | None:
    return next((e["payload"] for e in events if e.get("type") == kind), None)


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _host(events) -> dict | None:
    """The Host's decision as the run recorded it; None when the Host left no triage."""
    record = _first(events, "host_decision_record") or {}
    triage = record.get("triage") or (_first(events, "host_triage") or {}).get("triage")
    if not triage:
        return None
    classification = record.get("classification") or (
        _first(events, "host_classification") or {}).get("classification") or {}
    scoring = record.get("scoring") or _first(events, "host_scoring") or {}
    unit_index = scoring.get("governing_unit")
    units = classification.get("units") or []
    unit = units[unit_index] if isinstance(unit_index, int) and unit_index < len(units) else {}
    canonical = triage.get("canonical_question") or (
        _first(events, "choir_input") or {}).get("canonical_question")
    asked = record.get("original_question")
    return {
        "question": canonical if canonical else asked,
        "question_kind": CANONICAL if canonical else AS_ASKED if asked else None,
        "outcome": triage.get("outcome"),
        "decomposition": classification.get("decomposition"),
        "primary_archetype": classification.get("primary_archetype"),
        "secondary_archetypes": (" + ".join(sorted(classification["secondary_archetypes"])) or "(none)"
                                 if classification.get("secondary_archetypes") is not None else None),
        "dimensions": {d: (unit.get(d) or {}).get("score") for d in DIMENSIONS},
        "governing_total": scoring.get("governing_total"),
        "topology": scoring.get("topology"),
    }


def _cast(events) -> dict:
    """The Host's first four (whom it chose, R7's subject), what was asked, and the roster as its
    cast call was offered it, in order."""
    record = _first(events, "host_decision_record") or {}
    cast = record.get("cast") or (_first(events, "host_cast") or {}).get("cast") or {}
    bound = _first(events, "host_cast_bound") or {}
    return {"selected": list((cast.get("output") or {}).get("selected") or []),
            "asked": record.get("cast_asked"),
            "offered": list(bound.get("figure_id_enum") or [])}


def _retrieval(events) -> dict[str, dict]:
    """Per figure: the passages it opened and those it cited, over every turn of the run."""
    out: dict[str, dict] = defaultdict(lambda: {"opened": set(), "cited": set()})
    for e in events:
        if e.get("type") == "passage_opened" and e.get("figure"):
            out[e["figure"]]["opened"].add(e["payload"]["passage_id"])
        elif e.get("type") == "citation_check" and e.get("figure"):
            out[e["figure"]]["cited"].update(e["payload"].get("cited") or [])
    return dict(out)


# H6 (P12-A_05; Decisions S8): the tree has no Chinese cell for this sense, so its terms in a turn by
# Confucius or Sun Tzu read as leaks. A hit is left out of unbridged_h6 when all three hold: the figure
# is one of these two, its lineages are exactly this one, and its stems are those of one of the sense's
# terms. The stems are copied here (the tool imports nothing from the runtime); its probe checks them
# against horizons/lineages/messages_at_distance.json through the runtime's own analyse.
H6_FIGURES = ("confucius", "sun_tzu")
H6_LINEAGES = ["messages_at_distance"]
H6_SENSE = "messages_at_distance.courier_and_signal"
H6_STEMS = frozenset({("courier",), ("messeng",), ("letter",), ("dispatch",), ("beacon",), ("imperi", "post")})
H6_WHY = ("H6 is read from unbridged_h6 (Decisions S8): the tree has no Chinese cell for "
          f"{H6_SENSE}, so letters, couriers and messengers in a turn by Confucius or Sun Tzu would read as "
          "leaks that are the tree's gap, not the figure's. unbridged keeps every hit.")


def h6_left_out(fid: str, hit: dict) -> bool:
    return (fid in H6_FIGURES and list(hit.get("lineages") or []) == H6_LINEAGES
            and tuple(hit.get("stems") or ()) in H6_STEMS)


def _leakage(events, detective) -> dict:
    """Each turn that spoke: (figure, round) → hard (count and terms), soft, chains (each counted at
    the turn where it is found), unbridged (the reconciliation event's), unbridged_h6 (the same without
    the hits h6_left_out names, each listed in h6_left_out). None where not assessed."""
    turns: dict[tuple[str, int], dict] = {}
    left_out: list[dict] = []

    def turn(fid, rnd):
        return turns.setdefault((fid, rnd), {"figure": fid, "round": rnd, "hard": None,
                                             "hard_terms": [], "soft": None, "chains": None,
                                             "unbridged": None, "unbridged_h6": None})
    for e in events:
        if e.get("type") == "horizon_reconciliation" and e.get("figure"):
            t = turn(e["figure"], e.get("round") or 1)
            hits = e["payload"].get("unbridged") or []
            t["unbridged"] = (t["unbridged"] or 0) + len(hits)
            out = [h for h in hits if h6_left_out(e["figure"], h)]
            t["unbridged_h6"] = (t["unbridged_h6"] or 0) + len(hits) - len(out)
            left_out += [{"figure": e["figure"], "round": t["round"], "surface": h.get("matched_surface")}
                         for h in out]
    if detective:
        mp = detective.get("model_pass") or {}
        soft_by = (mp.get("soft_findings_by_turn") or {}) if mp.get("status") == "ok" else None
        for fid, ts in (detective.get("figures") or {}).items():
            for r in ts:
                if r.get("status") != "contributed":
                    continue
                rnd = r.get("round") or 1
                t = turn(fid, rnd)
                hard = r.get("hard") or []
                t["hard"], t["hard_terms"] = len(hard), [(h["term"], h["surface"]) for h in hard]
                t["chains"] = sum(1 for c in r.get("chains") or [] if c.get("at") == r.get("key"))
                t["soft"] = None if soft_by is None else len(soft_by.get(f"{fid}:{rnd}", []))
    return {"turns": [turns[k] for k in sorted(turns, key=lambda k: (k[1], k[0]))],
            "h6_left_out": left_out,
            "detective": detective is not None,
            "model_pass": (detective or {}).get("model_pass", {}).get("status")
            if detective else None}


def _ring(ring) -> list[dict] | None:
    """Per round of a token-ring: turns that spoke, registered questions and challenges, declared
    changes and concessions."""
    if not ring or ring.get("topology") != "token_ring":
        return None
    registry = ring.get("registry") or {}
    rows = []
    for rd in ring.get("rounds") or []:
        r = rd["round"]
        spoke = [t for t in rd.get("turns") or [] if t.get("outcome") == "contributed"]
        changes = [t for t in spoke if set((t.get("turn") or {}).get("declarations") or []) & set(MOVEMENT)]
        conceded = [t for t in changes if any(c.get("kind") == CONCEDED
                                              for c in t["turn"].get("change_reasons") or [])]
        rows.append({"round": r, "turns": len(spoke),
                     "questions": sum(1 for q in registry.get("questions") or [] if q["at"][0] == r),
                     "challenges": sum(1 for c in registry.get("challenges") or [] if c["at"][0] == r),
                     "changes": len(changes), "concessions": len(conceded)})
    return rows


def _groundedness(detective) -> dict:
    """The claims measure as choir.scorecard computes it from the Detective report's model pass:
    (traced + declared) over the six classes; synthesis and debate beside it."""
    mp = (detective or {}).get("model_pass") or {}
    status = mp.get("status") if detective else "no Detective report"
    out = {"status": status, "ledger_version": None, "classes": None, "beside": None,
           "grounded": None, "denominator": None, "ratio": None}
    if status != "ok":
        return out
    g = mp.get("groundedness") or {}
    version = mp.get("ledger_version", 2)
    classes = {k: g.get(k, 0) for k in CLAIM_CLASSES}
    total, grounded = sum(classes.values()), classes["traced"] + classes["declared"]
    out.update(ledger_version=version, classes=classes, grounded=grounded, denominator=total,
               beside={k: g.get(k, 0) for k in BESIDE} if version >= 3 else None,
               ratio=round(grounded / total, 6) if total else None)
    return out


def _stance(summary: dict) -> str:
    """The stance chosen; else "before stance" for a summary older than the annotation, or "no
    stance recorded" for a newer one without it."""
    stance = (summary.get("annotations") or {}).get("stance")
    if isinstance(stance, dict) and stance.get("chosen"):
        return stance["chosen"]
    try:
        schema = int(summary.get("schema_version"))
    except (TypeError, ValueError):
        schema = 0
    return NO_STANCE if schema >= STANCE_SCHEMA else BEFORE_STANCE


def arm_of(notes: dict, events, stance_label: str, topology) -> str:
    """The run's arm (ARMS), from its own annotations and events."""
    if notes.get("openings_of"):
        return "openings"
    solo = notes.get("solo")
    if isinstance(solo, dict):
        return f"solo-{SOLO_MODELS.get(solo.get('model'), solo.get('model'))}"
    if not any(e.get("type") in ("dossier_arm", "figure_bound") for e in events):
        return "host"  # no Choir ran: a host-only run, or one the Host ended (its topology aside)
    if topology == "token_ring":
        return stance_label
    if topology == "hub_and_spoke":
        return "hub"
    return "host"


def _said(events) -> dict[str, dict]:
    """(figure:round) → the turn's said text by part: position and reasoning; challenges and answer."""
    out = {}
    for e in events:
        if e.get("type") not in ("contribution", "ring_turn") or not e.get("figure"):
            continue
        p = e["payload"]
        turn = p.get("contribution") if e["type"] == "contribution" else p.get("turn")
        turn = turn or {}
        rnd = p.get("round") or e.get("round") or 1
        answer = turn.get("answer") or {}
        out[f"{e['figure']}:{rnd}"] = {
            "position": " ".join(filter(None, [turn.get("position"), turn.get("reasoning")])),
            "exchange": " ".join(filter(None, [*(c.get("claim") for c in turn.get("challenges") or []),
                                                answer.get("text")]))}
    return out


def _answers(ring) -> dict | None:
    """H7, from ring.json alone: every ring turn's answer, matched or not by the registry (an
    answer_unmatched notice), and the unmatched ones "meant to answer": a question_id holding two or
    more question ids, each outstanding at that turn and addressed to the answering figure."""
    if not ring or ring.get("topology") != "token_ring":
        return None
    questions = (ring.get("registry") or {}).get("questions") or []
    answered_at: dict[str, tuple] = {}
    matched = unmatched = meant = 0
    for rd in ring.get("rounds") or []:
        for t in rd.get("turns") or []:
            answer = (t.get("turn") or {}).get("answer")
            if t.get("outcome") != "contributed" or not answer:
                continue
            at, fid, qid = (rd["round"], t["seat"]), t["figure_id"], answer.get("question_id") or ""
            if any(n.get("kind") == "answer_unmatched" for n in t.get("notices") or []):
                unmatched += 1
                ids = QID.findall(qid)
                owed = {q["id"] for q in questions if q.get("to") == fid and tuple(q["at"]) < at
                        and (q["id"] not in answered_at or answered_at[q["id"]] >= at)}
                if len(ids) >= 2 and all(i in owed for i in ids):
                    meant += 1
            else:
                matched += 1
                answered_at.setdefault(qid, at)
    return {"matched": matched, "unmatched": unmatched, "meant_to_answer": meant,
            "registered": {"questions": len(questions),
                           "answered": sum(1 for q in questions if q.get("state") == "answered")}}


def read_run(run_dir: Path, events: list[dict]) -> dict:
    """Everything the measures read from one finished run."""
    summary = _json(run_dir / "summary.json") or {}
    notes = summary.get("annotations") or {}
    stance = notes.get("stance")
    detective = _json(run_dir / "detective.json")
    replayed = _first(events, "host_replayed")
    host = _host(events)
    complete = _first(events, "run_complete") or {}
    topology = notes.get("topology") or complete.get("topology")
    ring = _json(run_dir / "ring.json")
    mp = (detective or {}).get("model_pass") or {}
    return {
        "run_id": run_dir.name,
        "status": "complete" if any(e.get("type") == "run_complete" for e in events) else "failed",
        "stance": _stance(summary),
        "stance_applied": stance.get("applied") if isinstance(stance, dict) else None,
        "replay_of": replayed.get("source_run_id") if replayed else None,
        "host": host,
        "question": (host or {}).get("question"),
        "question_kind": (host or {}).get("question_kind"),
        "topology": notes.get("topology") or complete.get("topology"),
        "host_prompts": "|".join(str(notes.get(k)) for k in (
            "host_prompt_sha256", "host_score_prompt_sha256", "host_cast_prompt_sha256")),
        "cast": _cast(events),
        "retrieval": _retrieval(events),
        "leakage": _leakage(events, detective),
        "ring": _ring(ring),
        "groundedness": _groundedness(detective),
        # P12-A_01b (S4)
        "arm": arm_of(notes, events, _stance(summary), topology),
        "host_source": replayed.get("source_run_id") if replayed else run_dir.name,
        "openings_of": notes.get("openings_of"),
        "said": _said(events),
        "ledger": (list(mp.get("ledger") or []) if mp.get("status") == "ok" else None),
        "ledger_version": mp.get("ledger_version", 2) if mp.get("status") == "ok" else None,
        "answers": _answers(ring),
    }


# ---------------------------------------------------------------- choosing runs

def set_ids(path: Path) -> list[str]:
    """Every run id in a JSON document, at any depth, in document order."""
    found = []

    def walk(x):
        if isinstance(x, str) and RUN_ID.match(x):
            found.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(json.loads(path.read_text(encoding="utf-8")))
    return found


def select(root: Path, run_ids=(), set_file: Path | None = None,
           all_runs: bool = False) -> tuple[list[dict], dict[str, list[str]]]:
    """(runs read, {reason: run ids skipped}). Named runs must be finished; --all's must be live
    too. A run named twice is read once."""
    named = list(run_ids) + (set_ids(set_file) if set_file else [])
    wanted = list(dict.fromkeys(named))
    if all_runs:
        wanted += sorted(d.name for d in root.iterdir()
                         if d.is_dir() and (d / "events.jsonl").is_file() and d.name not in wanted)
    runs, skipped = [], defaultdict(list)
    for rid in wanted:
        events, why = finished(root / rid)
        if events is None:
            skipped[why].append(rid)
        elif rid not in named and not live(root / rid, events):
            skipped["not live"].append(rid)
        else:
            runs.append(read_run(root / rid, events))
    return runs, dict(skipped)


# ---------------------------------------------------------------- 1 and 2: the Host's runs

def host_runs(runs) -> list[dict]:
    """The Host's own samples: runs that recorded a Host decision and are not replays."""
    return [r for r in runs if r["host"] is not None and r["replay_of"] is None]


def by_question(runs) -> list[tuple[tuple, list[dict]]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in runs:
        groups[(r["question_kind"], r["question"])].append(r)
    return sorted(groups.items(), key=lambda kv: (-len(kv[1]), str(kv[0][1])))


def host_drift(runs) -> list[dict]:
    out = []
    for (kind, question), rs in by_question(host_runs(runs)):
        hs = [r["host"] for r in rs]
        out.append({
            "question": question, "question_kind": kind, "n": len(rs),
            "runs": [r["run_id"] for r in rs],
            "host_prompts": counts([r["host_prompts"] for r in rs]),
            **{f: counts([h[f] for h in hs]) for f in (
                "outcome", "decomposition", "primary_archetype", "secondary_archetypes",
                "governing_total", "topology")},
            "dimensions": {d: counts([h["dimensions"][d] for h in hs]) for d in DIMENSIONS},
        })
    return out


def cast_stability(runs) -> list[dict]:
    out = []
    for (kind, question), rs in by_question([r for r in host_runs(runs) if r["cast"]["selected"]]):
        n = len(rs)
        cast_in = Counter(f for r in rs for f in r["cast"]["selected"])
        topologies = Counter(r["host"]["topology"] for r in rs if r["host"]["topology"])
        modal = topologies.most_common(1)[0][1] if topologies else 0
        out.append({
            "question": question, "question_kind": kind, "n": n, "runs": [r["run_id"] for r in rs],
            "figures": {f: rate(k, n) for f, k in sorted(cast_in.items(), key=lambda x: (-x[1], x[0]))},
            "jaccard": pairwise([set(r["cast"]["selected"]) for r in rs]),
            "topology": counts([r["host"]["topology"] for r in rs]),
            "topology_agreement": rate(modal, sum(topologies.values())),
            "alternates_asked": sum(1 for r in rs if r["cast"]["asked"] == "alternates"),
        })
    return out


def roster_position(runs) -> dict:
    """Decisions R7, banked: for each position in the roster the cast call was offered, how often
    the figure there was among the Host's four, over the runs that offered that position."""
    rs = [r for r in host_runs(runs) if r["cast"]["selected"] and r["cast"]["offered"]]
    width = max((len(r["cast"]["offered"]) for r in rs), default=0)
    rows = []
    for p in range(width):
        offering = [r for r in rs if len(r["cast"]["offered"]) > p]
        cast = sum(1 for r in offering if r["cast"]["offered"][p] in r["cast"]["selected"])
        rows.append({"position": p + 1,
                     "figures": dict(Counter(r["cast"]["offered"][p] for r in offering).most_common()),
                     **rate(cast, len(offering))})
    return {"runs": len(rs), "roster_sizes": dict(sorted(Counter(len(r["cast"]["offered"])
                                                                 for r in rs).items())),
            "rows": rows}


# ---------------------------------------------------------------- 3: retrieval

def retrieval(runs) -> list[dict]:
    groups: dict[tuple, list[tuple[dict, dict]]] = defaultdict(list)
    for r in runs:
        if r["question"] is None:
            continue
        for fid, got in r["retrieval"].items():
            groups[(r["question_kind"], r["question"], fid)].append((r, got))
    out = []
    for (kind, question, fid), items in sorted(groups.items(), key=lambda kv: (-len(kv[1]), str(kv[0]))):
        opened = [got["opened"] for _, got in items]
        both = sum(len(got["opened"] & got["cited"]) for _, got in items)
        total = sum(len(o) for o in opened)
        out.append({
            "question": question, "question_kind": kind, "figure": fid, "n": len(items),
            "per_run": [{"run_id": r["run_id"], "stance": r["stance"], "opened": len(got["opened"]),
                         "cited": len(got["cited"]),
                         "cited_and_opened": len(got["opened"] & got["cited"]),
                         "cited_not_opened": len(got["cited"] - got["opened"])}
                        for r, got in items],
            "opened_union": len(set().union(*opened)),
            "opened_in_every_run": len(set.intersection(*opened)) if opened else 0,
            "jaccard": pairwise(opened),
            "cited_of_opened": rate(both, total),
        })
    return out


# ---------------------------------------------------------------- 4, 5, 6: keyed by stance

def by_stance(runs) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in runs:
        groups[r["stance"]].append(r)
    return dict(sorted(groups.items()))


def _per_turn(turns, field) -> dict:
    """One field over the turns where it was assessed: n turns, a histogram, its total, and the
    share of turns with any."""
    vals = [t[field] for t in turns if t[field] is not None]
    return {"n": len(vals), "histogram": dict(sorted(Counter(vals).items())), "total": sum(vals),
            "turns_with_any": rate(sum(1 for v in vals if v), len(vals))}


def _tally(stance, rows_by_key, key_fields) -> list[dict]:
    out = []
    for key, items in sorted(rows_by_key.items(), key=lambda kv: str(kv[0])):
        def total(field):
            vals = [t[field] for _, t in items if t[field] is not None]
            return {"total": sum(vals), "n_turns": len(vals)}
        out.append({"stance": stance, **dict(zip(key_fields, key)),
                    "runs": sorted({r["run_id"] for r, _ in items}), "turns": len(items),
                    **{f: total(f) for f in ("hard", "soft", "chains", "unbridged")}})
    return out


def leakage(runs) -> list[dict]:
    out = []
    for stance, rs in by_stance(runs).items():
        pairs = [(r, t) for r in rs for t in r["leakage"]["turns"]]
        turns = [t for _, t in pairs]
        fig, rnd, terms = defaultdict(list), defaultdict(list), defaultdict(list)
        for r, t in pairs:
            fig[(t["figure"],)].append((r, t))
            rnd[(r["topology"], t["round"])].append((r, t))
            for term, surface in t["hard_terms"]:
                terms[term].append((r, surface))
        out.append({
            "stance": stance, "runs": len(rs), "run_ids": [r["run_id"] for r in rs],
            "runs_with_detective": sum(1 for r in rs if r["leakage"]["detective"]),
            "runs_with_model_pass": sum(1 for r in rs if r["leakage"]["model_pass"] == "ok"),
            "turns": len(turns),
            "per_turn": {f: _per_turn(turns, f) for f in ("hard", "soft", "chains", "unbridged")},
            "per_figure": _tally(stance, fig, ("figure",)),
            "per_round": _tally(stance, rnd, ("topology", "round")),
            "terms": [{"stance": stance, "term": term, "hard": len(hits),
                       "surfaces": sorted({s for _, s in hits}),
                       "runs": sorted({r["run_id"] for r, _ in hits})}
                      for term, hits in sorted(terms.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
        })
    return out


def deliberation(runs) -> list[dict]:
    out = []
    for stance, rs in by_stance([r for r in runs if r["ring"]]).items():
        rounds: dict[int, list[tuple[dict, dict]]] = defaultdict(list)
        for r in rs:
            for row in r["ring"]:
                rounds[row["round"]].append((r, row))
        per_round = []
        for rnd, items in sorted(rounds.items()):
            turns = sum(row["turns"] for _, row in items)
            per_round.append({"stance": stance, "round": rnd, "runs": [r["run_id"] for r, _ in items],
                              "turns": turns,
                              **{f: rate(sum(row[f] for _, row in items), turns) for f in (
                                  "questions", "challenges", "changes", "concessions")}})
        out.append({
            "stance": stance, "runs": len(rs), "run_ids": [r["run_id"] for r in rs],
            "per_round": per_round,
            "per_run": [{"stance": stance, "run_id": r["run_id"], "rounds": len(r["ring"]),
                         **{f: sum(row[f] for row in r["ring"]) for f in (
                             "turns", "questions", "challenges", "changes", "concessions")}}
                        for r in rs],
        })
    return out


def groundedness(runs) -> list[dict]:
    out = []
    for stance, rs in by_stance(runs).items():
        versions: dict = defaultdict(list)
        for r in rs:
            if r["groundedness"]["ratio"] is not None:
                versions[r["groundedness"]["ledger_version"]].append(r)
        out.append({
            "stance": stance, "runs": len(rs), "run_ids": [r["run_id"] for r in rs],
            "not_assessed": dict(sorted(Counter(
                str(r["groundedness"]["status"]) if r["groundedness"]["status"] != "ok"
                else "no claim in the denominator" for r in rs
                if r["groundedness"]["ratio"] is None).items())),
            # Ledger version 2's ratio and version 3's are not comparable (choir.detective_model).
            "by_ledger_version": [{
                "stance": stance, "ledger_version": v, "runs": [r["run_id"] for r in vs],
                "ratio": spread([r["groundedness"]["ratio"] for r in vs]),
                "classes": {c: {"total": sum(r["groundedness"]["classes"][c] for r in vs),
                                "n_runs": len(vs)} for c in CLAIM_CLASSES},
            } for v, vs in sorted(versions.items())],
            "per_run": [{"stance": stance, "run_id": r["run_id"], **r["groundedness"]} for r in rs],
        })
    return out


# ---------------------------------------------------------------- 7 to 12: Phase 12 (P12-A_01b, S4)

LEAK_FIELDS = ("hard", "soft", "unbridged")  # three columns, never added
BORNE = ("traced", "declared", "unsupported", "inconsistent")  # the classes H1 assigns
NOISE = ("groundedness", "hard_per_turn", "soft_per_turn", "unbridged_per_turn")
_TRADITIONS: dict[str, list[str]] = {}


def traditions(fid: str) -> list[str]:
    """The figure's traditions, as its Horizon profile lists them (a file read, not an import)."""
    if fid not in _TRADITIONS:
        profile = _json(PROFILES / f"{fid}.json") or {}
        _TRADITIONS[fid] = [t["tradition"] for t in profile.get("traditions") or []] or ["(no profile)"]
    return _TRADITIONS[fid]


def _arm_key(arm: str) -> int:
    return ARMS.index(arm) if arm in ARMS else len(ARMS)


def _sources(runs) -> dict[str, dict[str, list[dict]]]:
    groups: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in runs:
        groups[r["host_source"]][r["arm"]].append(r)
    return groups


def arms(runs) -> dict:
    """Every run's arm, and the runs joined by their Host source."""
    return {"arms": list(ARMS),
            "by_arm": dict(sorted(Counter(r["arm"] for r in runs).items(), key=lambda kv: _arm_key(kv[0]))),
            "by_host_source": {src: {a: [r["run_id"] for r in rs]
                                     for a, rs in sorted(by.items(), key=lambda kv: _arm_key(kv[0]))}
                               for src, by in sorted(_sources(runs).items())}}


def _cell(turns, field) -> dict:
    """One leak column over the turns where it was assessed: its total, n turns, and per turn from n 3."""
    vals = [t[field] for t in turns if t[field] is not None]
    n = len(vals)
    out = {"total": sum(vals), "n_turns": n, "per_turn": round(sum(vals) / n, 6) if n >= MIN_N else None}
    if n < MIN_N:
        out["note"] = NO_RATE
    return out


def leaks_per_turn(runs) -> dict:
    by_figure, by_tradition = defaultdict(list), defaultdict(list)
    for r in runs:
        for t in r["leakage"]["turns"]:
            by_figure[(r["arm"], t["figure"])].append((r, t))
            for tradition in traditions(t["figure"]):
                by_tradition[(r["arm"], tradition)].append((r, t))

    def rows(groups, key):
        return [{"arm": arm, key: k, "runs": len({r["run_id"] for r, _ in items}), "turns": len(items),
                 **{f: _cell([t for _, t in items], f) for f in (*LEAK_FIELDS, "unbridged_h6")}}
                for (arm, k), items in sorted(groups.items(), key=lambda kv: (_arm_key(kv[0][0]), str(kv[0])))]
    two = sorted({t["figure"] for r in runs for t in r["leakage"]["turns"] if len(traditions(t["figure"])) > 1})
    left = [{"run_id": r["run_id"], "arm": r["arm"], **x} for r in runs for x in r["leakage"]["h6_left_out"]]
    return {"by_figure": rows(by_figure, "figure"), "by_tradition": rows(by_tradition, "tradition"),
            "in_two_traditions": {f: traditions(f) for f in two},
            "note": "A figure in two traditions counts in both. Hard, soft and unbridged are never added.",
            "h6": {"decides": "unbridged_h6", "why": H6_WHY, "figures": list(H6_FIGURES), "sense": H6_SENSE,
                   "left_out": left, "n_left_out": len(left)}}


def _leaks(r: dict, fid: str, rounds: tuple[int, ...]) -> dict | None:
    """One run's turns of a figure in these rounds: each leak column summed, None where unassessed."""
    ts = [t for t in r["leakage"]["turns"] if t["figure"] == fid and t["round"] in rounds]
    if not ts:
        return None
    return {"run_id": r["run_id"], "turns": len(ts),
            **{f: None if any(t[f] is None for t in ts) else sum(t[f] for t in ts) for f in LEAK_FIELDS}}


def model_ladder(runs) -> list[dict]:
    """H9 per question and figure; H8's second half beside it. Every run of a rung is listed."""
    out = []
    for src, by in sorted(_sources(runs).items()):
        if not (by.get("solo-terra") or by.get("solo-astra")):
            continue
        rungs = {"collegiate_round_1": ("collegiate", (1,)), "adversarial_round_1": ("adversarial", (1,)),
                 "solo_terra": ("solo-terra", (1,)), "solo_astra": ("solo-astra", (1,))}
        h8 = {"solo_terra": ("solo-terra", (1,)), "adversarial_round_2": ("adversarial", (2,)),
              "adversarial_round_3": ("adversarial", (3,))}
        figures = sorted({t["figure"] for rs in by.values() for r in rs for t in r["leakage"]["turns"]})
        question = next((r["question"] for rs in by.values() for r in rs if r["question"]), None)
        for fid in figures:
            def cells(spec):
                return {name: [x for r in by.get(arm, []) if (x := _leaks(r, fid, rounds))]
                        for name, (arm, rounds) in spec.items()}
            out.append({"host_source": src, "question": question, "figure": fid,
                        "ladder": cells(rungs), "h8": cells(h8)})
    return out


def debated_vs_openings(runs) -> list[dict]:
    """H8's first half: each openings run beside the adversarial run it wrote up."""
    by_id = {r["run_id"]: r for r in runs}

    def g(r):
        return {"run_id": r["run_id"], **{k: r["groundedness"][k] for k in (
            "status", "ledger_version", "grounded", "denominator", "ratio")}}
    out = []
    for o in sorted((r for r in runs if r["arm"] == "openings"), key=lambda r: r["run_id"]):
        src = by_id.get(o["openings_of"])
        out.append({"host_source": o["host_source"], "question": o["question"],
                    "adversarial": g(src) if src else {"run_id": o["openings_of"], "status": "not read"},
                    "openings": g(o)})
    return out


def stems(text: str | None) -> set[str]:
    """Content stems: lower-case words of three letters or more, not stop words, with one common
    suffix taken off. Written here, as the tool imports nothing from the runtime."""
    out = set()
    for w in re.findall(r"[a-z]+", (text or "").lower()):
        if len(w) < 3 or w in STOP:
            continue
        for suffix in ("ingly", "edly", "ing", "ed", "es", "s", "ly"):
            if w.endswith(suffix) and len(w) - len(suffix) >= 3:
                w = w[:-len(suffix)]
                break
        out.add(w)
    return out


def borne(r: dict) -> dict | None:
    """H1 for one run whose model pass ran: each traced, declared, unsupported or inconsistent item
    with listed turns, assigned to position or exchange by its quote's stems shared with each part."""
    if r["ledger"] is None:
        return None
    position = exchange = none = grounded = 0
    for item in r["ledger"]:
        if item.get("class") not in BORNE:
            continue
        turns = item.get("turns") or []
        if not turns:
            none += 1
            continue
        said = [r["said"].get(f"{t['figure_id']}:{t['round']}") or {} for t in turns]
        quote = stems(item.get("quote"))
        p = len(quote & stems(" ".join(s.get("position", "") for s in said)))
        e = len(quote & stems(" ".join(s.get("exchange", "") for s in said)))
        if e > p:
            exchange += 1
        else:
            position += 1
            grounded += item["class"] in ("traced", "declared")
    return {"run_id": r["run_id"], "arm": r["arm"], "ledger_version": r["ledger_version"],
            "position_borne": position, "exchange_borne": exchange, "no_listed_turn": none,
            "groundedness_position_borne": {
                "grounded": grounded, "denominator": position,
                "ratio": round(grounded / position, 6) if position else None}}


def position_borne(runs) -> dict:
    return {"statement": OVERLAP,
            "per_run": [x for r in runs if (x := borne(r))]}


def answers(runs) -> list[dict]:
    return [{"run_id": r["run_id"], "arm": r["arm"], **r["answers"]} for r in runs if r["answers"]]


def _measures(r: dict) -> dict:
    out = {"groundedness": r["groundedness"]["ratio"]}
    for f in LEAK_FIELDS:
        vals = [t[f] for t in r["leakage"]["turns"] if t[f] is not None]
        out[f"{f}_per_turn"] = round(sum(vals) / len(vals), 6) if vals else None
    return out


def noise(runs) -> list[dict]:
    """Per Host source with several runs of one arm: each arm's spread of each measure, and the
    difference of medians between two arms where both have n ≥ 3."""
    out = []
    for src, by in sorted(_sources(runs).items()):
        by = {a: rs for a, rs in by.items() if a != "host"}
        if not any(len(rs) >= 2 for rs in by.values()):
            continue
        per_arm = {}
        for a, rs in sorted(by.items(), key=lambda kv: _arm_key(kv[0])):
            ms = [_measures(r) for r in rs]
            per_arm[a] = {"runs": [r["run_id"] for r in rs],
                          **{m: spread([x[m] for x in ms if x[m] is not None]) for m in NOISE}}
        diffs = []
        for a, b in combinations(per_arm, 2):
            for m in NOISE:
                x, y = per_arm[a][m], per_arm[b][m]
                both = x["n"] >= MIN_N and y["n"] >= MIN_N
                diffs.append({"arms": [a, b], "measure": m,
                              "median_difference": round(y["median"] - x["median"], 6) if both else None,
                              **({} if both else {"note": NO_RATE})})
        question = next((r["question"] for rs in by.values() for r in rs if r["question"]), None)
        out.append({"host_source": src, "question": question, "arms": per_arm, "differences": diffs})
    return out


# ---------------------------------------------------------------- the document

def compare(runs, skipped) -> dict:
    debate = [r for r in runs if r["arm"] not in NOT_DEBATE]
    return {
        "tool": "compare_traces", "version": VERSION,
        "rules": {"min_n_for_rate": MIN_N, "before_stance": BEFORE_STANCE, "no_stance": NO_STANCE,
                  "question": "canonical question, exact; else the question as asked, marked",
                  "replays": "left out of host_drift, cast_stability and roster_position",
                  "concession": f"a declared {' or '.join(MOVEMENT)} with a change reason {CONCEDED}"},
        "runs": {"read": len(runs), "ids": [r["run_id"] for r in runs],
                 "skipped": skipped,
                 "replays": [r["run_id"] for r in runs if r["replay_of"]],
                 "by_stance": {s: len(rs) for s, rs in by_stance(runs).items()},
                 "by_arm": dict(sorted(Counter(r["arm"] for r in runs).items())),
                 "by_status": dict(sorted(Counter(r["status"] for r in runs).items()))},
        "host_drift": host_drift(runs),
        "cast_stability": {"by_question": cast_stability(runs), "roster_position": roster_position(runs)},
        "retrieval": retrieval(debate),
        "leakage": leakage(debate),
        "deliberation": deliberation(debate),
        "groundedness": groundedness(debate),
        "arms": arms(runs),
        "leaks_per_turn": leaks_per_turn(runs),
        "model_ladder": model_ladder(runs),
        "debated_vs_openings": debated_vs_openings(runs),
        "position_borne": position_borne(runs),
        "answers": answers(runs),
        "noise": noise(runs),
    }


# ---------------------------------------------------------------- Markdown

def _r(x: dict) -> str:
    """A rate cell: "k of n (r)" or "k of n (n < 3)"."""
    return f"{x['k']} of {x['n']}" + (f" ({x['rate']:.2f})" if x["rate"] is not None else " (n < 3)")


def _s(x: dict) -> str:
    if x["n"] == 0:
        return "n 0"
    if "values" in x:
        return f"n {x['n']}: " + ", ".join(f"{v:.3f}" for v in x["values"]) + " (no rate)"
    return f"n {x['n']}: {x['min']:.3f} / {x['median']:.3f} / {x['max']:.3f}"


def _c(x: dict) -> str:
    return "; ".join(f"{k} ×{v}" for k, v in x["counts"].items()) or "—"


def _q(text, kind) -> str:
    text = str(text).replace("|", "\\|")
    return text + (" *(as asked)*" if kind == AS_ASKED else "")


def _table(head: list[str], rows: list[list]) -> list[str]:
    return (["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows] + [""])


def markdown(doc: dict, detail: bool | None = None) -> str:
    """The report. detail: per-run rows too (default: when 40 runs or fewer were read)."""
    runs = doc["runs"]
    detail = runs["read"] <= 40 if detail is None else detail
    out = ["# Trace comparison", "",
           f"Runs read: **{runs['read']}** · by stance: "
           + ", ".join(f"{s} {n}" for s, n in runs["by_stance"].items())
           + " · by status: " + ", ".join(f"{s} {n}" for s, n in runs["by_status"].items())
           + f" · replays {len(runs['replays'])} (left out of 1, 2 and R7).", ""]
    for why, ids in runs["skipped"].items():
        out.append(f"Skipped, {why}: {len(ids)}" + (f" ({', '.join(ids)})" if len(ids) <= 10 else ""))
    out += ["", "Each measure is its own section; nothing is summed across them. Every number carries its n; "
            "below n 3 no rate is given. Stance keys every row of 4, 5 and 6.", ""]

    drift = doc["host_drift"]
    many = [g for g in drift if g["n"] >= 2]
    out += ["## 1. Host drift", "",
            f"{len(drift)} questions; {len(many)} asked in more than one run (shown); "
            f"{len(drift) - len(many)} in one run only (in the JSON).", ""]
    for g in many:
        out += [f"**{_q(g['question'], g['question_kind'])}** · n {g['n']} · Host prompt sets "
                f"{g['host_prompts']['distinct']}", ""]
        rows = [[f, g[f]["n"], g[f]["distinct"], _c(g[f])] for f in (
            "outcome", "decomposition", "primary_archetype", "secondary_archetypes",
            "governing_total", "topology")]
        rows += [[d, g["dimensions"][d]["n"], g["dimensions"][d]["distinct"], _c(g["dimensions"][d])]
                 for d in DIMENSIONS]
        out += _table(["field", "n", "distinct", "values"], rows)

    cs = doc["cast_stability"]
    many = [g for g in cs["by_question"] if g["n"] >= 2]
    out += ["## 2. Cast and topology stability", "",
            f"{len(many)} questions cast in more than one run (shown).", ""]
    for g in many:
        out += [f"**{_q(g['question'], g['question_kind'])}** · n {g['n']} · Jaccard between casts "
                f"(min / median / max) {_s(g['jaccard'])} · topology {_c(g['topology'])}, modal "
                f"{_r(g['topology_agreement'])} · alternates asked {g['alternates_asked']}", ""]
        out += _table(["figure", "cast in"], [[f, _r(x)] for f, x in g["figures"].items()])
    rp = cs["roster_position"]
    out += ["### R7: cast frequency by roster position", "",
            f"Over {rp['runs']} Host runs with a cast (replays left out). Position is the place in the "
            f"roster the run's cast call was offered (build order). Roster sizes: "
            + ", ".join(f"{k} figures in {v} runs" for k, v in rp["roster_sizes"].items()) + ".", ""]
    out += _table(["position", "figure", "cast in (of runs offering it)"],
                  [[x["position"], ", ".join(x["figures"]), _r(x)] for x in rp["rows"]])

    ret = doc["retrieval"]
    many = [g for g in ret if g["n"] >= 2]
    out += ["## 3. Retrieval variation", "",
            f"{len(ret)} question-and-figure pairs; {len(many)} in more than one run (shown).", ""]
    out += _table(["question", "figure", "runs", "opened (per run)", "union", "in every run",
                   "Jaccard (min / median / max)", "cited of opened"],
                  [[_q(g["question"], g["question_kind"])[:70], g["figure"], g["n"],
                    ", ".join(str(p["opened"]) for p in g["per_run"]), g["opened_union"],
                    g["opened_in_every_run"], _s(g["jaccard"]), _r(g["cited_of_opened"])]
                   for g in many])

    out += ["## 4. Leakage distributions", "",
            "Hard: the Detective's (unbridged breach terms no channel accounts for). Soft: its model pass's "
            "valid findings, only where the pass ran. Chains: second-hand chains, counted at the turn "
            "where they are found. Unbridged: the reconciliation events' own count.", ""]
    for s in doc["leakage"]:
        out += [f"### Stance: {s['stance']}", "",
                f"{s['runs']} runs · {s['runs_with_detective']} with a Detective report · "
                f"{s['runs_with_model_pass']} with a model pass · {s['turns']} turns", ""]
        out += _table(["per turn", "n turns", "total", "turns with any", "histogram"],
                      [[f, x["n"], x["total"], _r(x["turns_with_any"]),
                        "; ".join(f"{k}: {v}" for k, v in x["histogram"].items()) or "—"]
                       for f, x in s["per_turn"].items()])
        cell = lambda x: f"{x['total']} (n {x['n_turns']})" if x["n_turns"] else "— (n 0)"  # noqa: E731
        out += _table(["topology", "round", "runs", "turns", "hard", "soft", "chains", "unbridged"],
                      [[x["topology"], x["round"], len(x["runs"]), x["turns"], cell(x["hard"]),
                        cell(x["soft"]), cell(x["chains"]), cell(x["unbridged"])]
                       for x in s["per_round"]])
        out += _table(["figure", "runs", "turns", "hard", "soft", "chains", "unbridged"],
                      [[x["figure"], len(x["runs"]), x["turns"], cell(x["hard"]), cell(x["soft"]),
                        cell(x["chains"]), cell(x["unbridged"])] for x in s["per_figure"]])
        if s["terms"]:
            out += _table(["term behind hard findings", "hard", "runs", "surfaces"],
                          [[t["term"], t["hard"], len(t["runs"]), ", ".join(t["surfaces"])]
                           for t in s["terms"][:25]])

    out += ["## 5. Deliberation (token-ring)", "",
            "Questions and challenges registered by code; changes declared; concessions as defined "
            "above. Each cell is k of n turns.", ""]
    for s in doc["deliberation"]:
        out += [f"### Stance: {s['stance']} · {s['runs']} token-ring runs", ""]
        out += _table(["round", "runs", "turns", "questions", "challenges", "changes", "concessions"],
                      [[x["round"], len(x["runs"]), x["turns"], _r(x["questions"]), _r(x["challenges"]),
                        _r(x["changes"]), _r(x["concessions"])] for x in s["per_round"]])
        if detail:
            out += _table(["run", "rounds", "turns", "questions", "challenges", "changes", "concessions"],
                          [[x["run_id"], x["rounds"], x["turns"], x["questions"], x["challenges"],
                            x["changes"], x["concessions"]] for x in s["per_run"]])

    out += ["## 6. Groundedness and the ledger's classes", "",
            "As the scorecard computes it: (traced + declared) over the six classes. Ledger versions are "
            "kept apart: version 2's ratio and version 3's are not comparable.", ""]
    for s in doc["groundedness"]:
        out += [f"### Stance: {s['stance']} · {s['runs']} runs", ""]
        if s["not_assessed"]:
            out += ["Not assessed: " + ", ".join(f"{k} {v}" for k, v in s["not_assessed"].items()), ""]
        out += _table(["ledger", "Groundedness (min / median / max)"] + list(CLAIM_CLASSES),
                      [[v["ledger_version"], _s(v["ratio"])]
                       + [f"{v['classes'][c]['total']} (n {v['classes'][c]['n_runs']})" for c in CLAIM_CLASSES]
                       for v in s["by_ledger_version"]])
        if detail:
            out += _table(["run", "model pass", "ledger", "grounded", "of", "ratio"],
                          [[x["run_id"], x["status"], x["ledger_version"] or "—",
                            "—" if x["grounded"] is None else x["grounded"],
                            "—" if x["denominator"] is None else x["denominator"],
                            "—" if x["ratio"] is None else f"{x['ratio']:.3f}"] for x in s["per_run"]])
    out += phase12_markdown(doc)
    return "\n".join(out).rstrip() + "\n"


def _leak_cell(x: dict) -> str:
    return (f"{x['total']} (n {x['n_turns']}" + (f", {x['per_turn']:.3f} per turn)" if x["per_turn"]
                                                 is not None else ", n < 3)")) if x["n_turns"] else "— (n 0)"


def _rung(items: list[dict]) -> str:
    if not items:
        return "—"
    return "; ".join(f"{x['run_id'][-8:]}: " + "/".join("—" if x[f] is None else str(x[f])
                                                      for f in LEAK_FIELDS) for x in items)


def _g(x: dict) -> str:
    if x.get("denominator") is None:
        return str(x.get("status"))
    return f"{x['grounded']} of {x['denominator']}" + ("" if x["ratio"] is None else f" ({x['ratio']:.3f})")


def phase12_markdown(doc: dict) -> list[str]:
    """Sections 7 to 12 (P12-A_01b). Only where the document has them: an older document has none."""
    if "leaks_per_turn" not in doc:
        return []
    out = ["## 7. Leaks per turn, by arm", "",
           "Hard, soft and unbridged are three columns, never added. " + doc["leaks_per_turn"]["note"].split(". ")[0]
           + " (figures in two: " + (", ".join(f"{f} ({' + '.join(t)})" for f, t in
                                      doc["leaks_per_turn"]["in_two_traditions"].items()) or "none") + ").", ""]
    lp = doc["leaks_per_turn"]
    h6 = lp["h6"]
    out += [h6["why"], ""]
    cols = (*LEAK_FIELDS, "unbridged_h6")
    out += _table(["arm", "figure", "runs", "turns", "hard", "soft", "unbridged", "unbridged_h6"],
                  [[x["arm"], x["figure"], x["runs"], x["turns"], *(_leak_cell(x[f]) for f in cols)]
                   for x in lp["by_figure"]])
    out += _table(["arm", "tradition", "runs", "turns", "hard", "soft", "unbridged", "unbridged_h6"],
                  [[x["arm"], x["tradition"], x["runs"], x["turns"], *(_leak_cell(x[f]) for f in cols)]
                   for x in lp["by_tradition"]])
    out += [f"Left out of unbridged_h6: {h6['n_left_out']} hit(s)" + (":" if h6["left_out"] else "."), ""]
    if h6["left_out"]:
        out += _table(["run", "arm", "figure", "round", "surface"],
                      [[x["run_id"], x["arm"], x["figure"], x["round"], x["surface"]] for x in h6["left_out"]])
    out += ["## 8. The model ladder (H9) and solo-terra beside the debate (H8)", "",
            "Each cell: per run, hard/soft/unbridged for that figure's turns (— where not assessed).", ""]
    out += _table(["question", "figure", "collegiate r1", "adversarial r1", "solo-terra", "solo-astra",
                   "adversarial r2", "adversarial r3"],
                  [[_q(x["question"], CANONICAL)[:50], x["figure"],
                    *(_rung(x["ladder"][k]) for k in ("collegiate_round_1", "adversarial_round_1",
                                                      "solo_terra", "solo_astra")),
                    _rung(x["h8"]["adversarial_round_2"]), _rung(x["h8"]["adversarial_round_3"])]
                   for x in doc["model_ladder"]])
    out += ["## 9. Debated against openings (H8)", "",
            "Groundedness of the adversarial run and of its openings run, each with its denominator.", ""]
    out += _table(["question", "adversarial", "Groundedness", "openings", "Groundedness"],
                  [[_q(x["question"], CANONICAL)[:60], x["adversarial"]["run_id"], _g(x["adversarial"]),
                    x["openings"]["run_id"], _g(x["openings"])] for x in doc["debated_vs_openings"]])
    pb = doc["position_borne"]
    out += ["## 10. Position-borne Groundedness (H1)", "", pb["statement"], ""]
    out += _table(["run", "arm", "Groundedness, position-borne", "exchange-borne", "no listed turn"],
                  [[x["run_id"], x["arm"], _g({**x["groundedness_position_borne"], "status": "—"}),
                    x["exchange_borne"], x["no_listed_turn"]] for x in pb["per_run"]])
    out += ["## 11. Answers, both ways (H7)", "",
            "Matched and unmatched by the registry; of the unmatched, those meant to answer (a question id "
            "naming two or more questions, all outstanding and addressed to that figure). The registry's "
            "own counts are unchanged.", ""]
    out += _table(["run", "arm", "matched", "unmatched", "meant to answer", "registered", "answered"],
                  [[x["run_id"], x["arm"], x["matched"], x["unmatched"], x["meant_to_answer"],
                    x["registered"]["questions"], x["registered"]["answered"]] for x in doc["answers"]])
    out += ["## 12. Noise", "",
            "Where one Host source has several runs of one arm: each arm's spread (min / median / max, or "
            "the values below n 3), beside the difference of medians between two arms (only where both "
            "have n 3 or more).", ""]
    for x in doc["noise"]:
        out += [f"**{_q(x['question'], CANONICAL)}** · Host source {x['host_source']}", ""]
        out += _table(["arm", "runs", *NOISE], [[a, len(v["runs"]), *(_s(v[m]) for m in NOISE)]
                                                for a, v in x["arms"].items()])
        out += _table(["arms", "measure", "median difference"],
                      [[" vs ".join(d["arms"]), d["measure"],
                        "n < 3" if d["median_difference"] is None else f"{d['median_difference']:+.3f}"]
                       for d in x["differences"]])
    return out


# ---------------------------------------------------------------- the command line

def write_outputs(doc: dict, root: Path, json_out: Path | None, md_out: Path | None) -> None:
    """The only writes the tool makes; never inside the traces folder."""
    for path in (json_out, md_out):
        if path is not None and path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"refused: {path} is inside the traces folder, which this tool only reads")
    if json_out:
        json_out.write_text(json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                            encoding="utf-8")
    if md_out:
        md_out.write_text(markdown(doc), encoding="utf-8")


def main(argv=None, root: Path = TRACES) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_ids", nargs="*", metavar="RUN_ID")
    parser.add_argument("--set", type=Path, dest="set_file")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--md", type=Path)
    args = parser.parse_args(argv)
    if not (args.run_ids or args.set_file or args.all):
        parser.error("name runs, --set FILE or --all")
    began = time.monotonic()
    runs, skipped = select(root, args.run_ids, args.set_file, args.all)
    doc = compare(runs, skipped)
    try:
        write_outputs(doc, root, args.json, args.md)
    except ValueError as error:
        print(error)
        return 2
    if not (args.json or args.md):
        print(markdown(doc), end="")
    took = time.monotonic() - began
    print(f"compare_traces: read {len(runs)} runs · skipped "
          + (", ".join(f"{len(v)} {k}" for k, v in skipped.items()) or "none")
          + f" · {took:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
