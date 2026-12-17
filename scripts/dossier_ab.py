"""The dossier A/B (P9-D_12): does a figure's Persona Dossier make its answers more or less
grounded? The Host runs once per question; the Choir runs per arm on the Host's frozen decisions.
D0 is the stand-in alone, D1 the stand-in plus the figure's dossier. The measures and the adoption
rule are fixed here, in code, before any test question exists.

    python -m scripts.dossier_ab run QUESTIONS_FILE --out MANIFEST [--cap-usd 3.00]   # LIVE
    python -m scripts.dossier_ab report MANIFEST                                        # offline

run    Stage 1: one host-only run per question, in file order
       (run_deliberation --host-only, every pause answered by --scripted-answers CLARIFY).
       Stage 2: for each question that proceeded, D0 and D1, two samples each, in the order
       q1 D0 s1, q1 D1 s1, q1 D0 s2, q1 D1 s2, q2 …, two subprocesses at a time, each a replay of
       its question's host-only run (--replay-host RUN_ID --arm ARM). Every run gets --run-cap 0.20.
       The manifest is rewritten after every run. A row with a run id is never run again (resume);
       a failed run stays recorded. Before each start the driver stops if three runs in a row (in
       completion order, this invocation) have failed, or if the manifest's summed estimated cost
       is over --cap-usd. Questions that did not proceed are recorded and get no Choir runs.

report Reads only the run folders the manifest names, prints each measure with where in the trace
       it came from, then the adoption rule's inputs and its verdict.

The questions file holds one question per line, each starting "* " (the heldout/ format).
"""

import argparse
import asyncio
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Awaitable, Callable

REPO = Path(__file__).resolve().parent.parent
TRACES = REPO / "traces"
ARMS = ("D0", "D1")
SAMPLES = (1, 2)
RUN_CAP_USD = 0.20  # every run's own cap (--run-cap)
CAP_USD = 3.00  # the manifest's summed estimated cost, checked before each start
FAILURES_IN_A_ROW = 3
CONCURRENCY = 2
# The clarify answer --scripted-answers gives (the boundary is accepted, the view skipped).
CLARIFY = "Please answer the question as I asked it; I have nothing to add."

# The adoption rule's fixed numbers (§4).
MAX_EXCLUDED = 4  # more runs without a Detective output than this: insufficient
ECHO_MARGIN = Fraction(1, 10)  # rule 2: D1's echoing share may exceed D0's by at most this
CONFUCIUS = "confucius"


# ---------------------------------------------------------------- tokens (§3.2)

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'"})
_TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?")
PRONOUNS = {"you": "i", "your": "my", "yours": "mine", "yourself": "myself"}
STOPWORDS = frozenset("""
a about above after again against all am an and any are aren't as at be because been before being
below between both but by can can't cannot could couldn't did didn't do does doesn't doing don't
down during each few for from further had hadn't has hasn't have haven't having he he'd he'll he's
her here here's hers herself him himself his how how's i i'd i'll i'm i've if in into is isn't it
it's its itself let's me more most mustn't my myself no nor not of off on once only or other ought
our ours ourselves out over own same shan't she she'd she'll she's should shouldn't so some such
than that that's the their theirs them themselves then there there's these they they'd they'll
they're they've this those through to too under until up very was wasn't we we'd we'll we're we've
were weren't what what's when when's where where's which while who who's whom why why's with won't
would wouldn't you you'd you'll you're you've your yours yourself yourselves thee thou thy thine
upon shall may might must will one also yet whether every even either neither nothing
""".split())


def tokens(text: str) -> list[str]:
    """Lowercase words, [a-z]+(?:'[a-z]+)?, curly apostrophes folded first."""
    return _TOKEN.findall(text.translate(_APOSTROPHES).lower())


def mapped(toks: list[str]) -> list[str]:
    """The dossier's tokens in the first person: you→i, your→my, yours→mine, yourself→myself."""
    return [PRONOUNS.get(t, t) for t in toks]


def grams(toks: list[str], n: int = 4) -> set[tuple[str, ...]]:
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def content_words(gram: tuple[str, ...]) -> int:
    return sum(1 for t in gram if t not in STOPWORDS)


def echoed(said: str, dossier: str, received: list[str]) -> list[str]:
    """Every echoed sequence of one turn, sorted: a 4-gram of the said text with at least two
    content words that is in the mapped dossier and in none of what the turn received."""
    seen = set()
    for text in received:
        seen |= grams(tokens(text))
    hits = {g for g in grams(tokens(said)) & grams(mapped(tokens(dossier)))
            if content_words(g) >= 2 and g not in seen}
    return sorted(" ".join(g) for g in hits)


def contains(toks: list[str], seq: list[str]) -> bool:
    n = len(seq)
    return n > 0 and any(toks[i:i + n] == seq for i in range(len(toks) - n + 1))


def master_occurrences(said: str, opened: list[str]) -> list[str]:
    """§3.3: each "the Master" in the said text whose 6-word window (two words before, the two,
    two after; fewer at an edge) is in no passage the turn opened. Returns the windows."""
    toks = tokens(said)
    passages = [tokens(p) for p in opened]
    out = []
    for i in range(len(toks) - 1):
        if toks[i:i + 2] == ["the", "master"]:
            window = toks[max(0, i - 2):i + 4]
            if not any(contains(p, window) for p in passages):
                out.append(" ".join(window))
    return out


def strings(obj: Any) -> list[str]:
    """Every string inside a JSON value, in order."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in strings(v)]
    return []


def item_texts(content: str) -> list[str]:
    """An input item's text: a JSON document's strings (the ring's transcript, Oracle answers,
    obligations), or the text itself (the question message)."""
    try:
        return strings(json.loads(content))
    except ValueError:
        return [content]


# ---------------------------------------------------------------- reading a run

def load_events(run_dir: Path) -> list[dict[str, Any]]:
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def run_turns(run_dir: Path, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every figure turn that produced a turn, in event order. For each: what it said
    (choir.ring.said_text of the contribution or ring_turn event), what it received (input items:
    round 1's question message, rebuilt from the run's choir_input event by
    host.records.figure_message; a ring turn's, from its turn_view raw file), every tool result
    in that turn (tool_result events in the figure's lane since its previous turn), and the text
    of the passages it opened (open_passage and open_context results)."""
    from choir.contribution import Contribution
    from choir.ring import said_text
    from choir.ring_turn import RingTurn
    from host.records import FactPackForChoir, figure_message, question_message

    choir_input = next((e["payload"] for e in events if e["type"] == "choir_input"), None)
    round_1 = []
    # What the run sent, not what one would send now: P10-J's line only where figure_bound says so.
    lined = any(e["type"] == "figure_bound" and e["payload"].get("thinker_line") for e in events)
    if choir_input is not None:
        pack = choir_input.get("fact_pack")
        compose = figure_message if lined else question_message
        round_1 = [compose(choir_input["canonical_question"],
                           FactPackForChoir.model_validate(pack) if pack else None)]
    state: dict[str, dict[str, Any]] = {}
    out = []
    for e in events:
        fid = e.get("figure")
        if fid is None or e.get("role") != "figure":
            continue
        s = state.setdefault(fid, {"tools": [], "opened": [], "view": None})
        if e["type"] == "turn_view":
            s["view"] = e["payload"]["input_file"]
        elif e["type"] == "tool_result":
            p = e["payload"]
            s["tools"] += strings(p.get("result"))
            result = p.get("result") or {}
            if p.get("name") == "open_passage" and isinstance(result.get("text"), str):
                s["opened"].append(result["text"])
            elif p.get("name") == "open_context":
                s["opened"] += [x["text"] for x in result.get("passages") or []
                                if isinstance(x, dict) and isinstance(x.get("text"), str)]
        elif e["type"] in ("contribution", "ring_turn"):
            if e["type"] == "contribution":
                rnd, turn = 1, Contribution.model_validate(e["payload"]["contribution"])
                received = list(round_1)
            else:
                rnd, turn = e["payload"]["round"], RingTurn.model_validate(e["payload"]["turn"])
                view = read_json(run_dir / "raw" / s["view"]) if s["view"] else None
                if view is None:
                    raise ValueError(f"{run_dir.name}: {fid} round {rnd}: no turn_view raw file")
                received = [t for item in view["input"] for t in item_texts(item["content"])]
            out.append({"figure": fid, "round": rnd, "said": said_text(turn),
                        "received": received + s["tools"], "opened": list(s["opened"])})
            state[fid] = {"tools": [], "opened": [], "view": None}
        elif e["type"] in ("figure_failed", "contribution_invalid", "ring_turn_invalid",
                           "figure_cancelled"):
            state[fid] = {"tools": [], "opened": [], "view": None}
    return out


def groundedness(detective: dict[str, Any] | None) -> tuple[int, int] | None:
    """(numerator, denominator) from detective.json's model_pass, as the scorecard's Claims
    measure computes it (traced + declared, over the six classes); None when the run has no
    Detective output to read (no detective.json, or its model pass not ok)."""
    from choir.scorecard import CLAIM_CLASSES
    mp = (detective or {}).get("model_pass") or {}
    if mp.get("status") != "ok":
        return None
    g = mp["groundedness"]
    counts = {k: g.get(k, 0) for k in CLAIM_CLASSES}
    return counts["traced"] + counts["declared"], sum(counts.values())


def hard_findings(detective: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Every hard finding in detective.json's figures, with its turn key."""
    out = []
    for fid, entries in ((detective or {}).get("figures") or {}).items():
        for entry in entries:
            for h in entry.get("hard") or []:
                out.append({"figure": fid, "key": entry.get("key"), "round": entry.get("round"),
                            "term": h.get("term"), "surface": h.get("surface")})
    return out


def round_1_convergence(convergence: dict[str, Any] | None) -> dict[str, Any] | None:
    snap = ((convergence or {}).get("snapshots") or {}).get("round_1")
    if not snap:
        return None
    return {"meaning_excess": (snap.get("meaning") or {}).get("excess"),
            "phrasing_excess": (snap.get("phrasing") or {}).get("excess")}


def dossier_block(figure_id: str) -> str | None:
    data = read_json(REPO / "dossiers" / f"{figure_id}.json")
    return data["block"] if data else None


# ---------------------------------------------------------------- the adoption rule (§4)

def _raw(num: int, den: int) -> str | None:
    """A ratio as its raw counts (P9-D_14): 165/215 = 0.7674, never reduced to 33/43."""
    return f"{num}/{den} = {num / den:.4f}" if den else None


def _g(runs: list[dict[str, Any]]) -> Fraction | None:
    den = sum(r["den"] for r in runs)
    return Fraction(sum(r["num"] for r in runs), den) if den else None


def adoption(runs: list[dict[str, Any]], turns: list[dict[str, Any]]) -> dict[str, Any]:
    """The rule, on its inputs only.

    runs:  every planned stage-2 run: {run_id, q, arm, sample, included, num, den, hard}; included
           is False for a run without a Detective output (or never run); hard counts the run's
           Detective hard findings.
    turns: every figure turn of the included runs: {run_id, arm, figure, echoes, master}, where
           echoes says the turn has at least one echoed sequence and master counts its §3.3
           occurrences.
    """
    inputs: dict[str, Any] = {}
    excluded = [r["run_id"] or f"q{r['q']} {r['arm']} s{r['sample']} (never run)"
                for r in runs if not r["included"]]
    inputs["excluded"] = excluded
    if len(excluded) > MAX_EXCLUDED:
        return {"verdict": "insufficient", "rule": f"{len(excluded)} of {len(runs)} runs have no "
                f"Detective output (more than {MAX_EXCLUDED})", "lost": {}, "inputs": inputs}
    kept = [r for r in runs if r["included"]]

    # Rule 1: grounding.
    by_arm = {arm: [r for r in kept if r["arm"] == arm] for arm in ARMS}
    g = {arm: _g(by_arm[arm]) for arm in ARMS}
    diffs, terms = [], []
    for q in sorted({r["q"] for r in kept}):
        s = {r["sample"]: r for r in by_arm["D0"] if r["q"] == q}
        if 1 in s and 2 in s and s[1]["den"] and s[2]["den"]:
            diffs.append(abs(Fraction(s[1]["num"], s[1]["den"]) - Fraction(s[2]["num"], s[2]["den"])))
            terms.append(f"q{q} |{s[1]['num']}/{s[1]['den']} - {s[2]['num']}/{s[2]['den']}|")
    band = sum(diffs, Fraction(0)) / len(diffs) if diffs else None
    inputs["grounding"] = {
        "G": {a: _raw(sum(r["num"] for r in by_arm[a]), sum(r["den"] for r in by_arm[a]))
              for a in ARMS},
        "band": None if band is None else f"{float(band):.4f}, the mean of {len(diffs)}: "
                                          + ", ".join(terms),
        "band_questions": len(diffs)}
    # Rule 4's inputs (owner, P9-D_12 follow-up), computed and shown with rule 1's; judged
    # after rule 2. Detective hard findings, against D0's own spread.
    hard = {arm: sum(r["hard"] for r in by_arm[arm]) for arm in ARMS}
    hdiffs = []
    for q in sorted({r["q"] for r in kept}):
        s = {r["sample"]: r for r in by_arm["D0"] if r["q"] == q}
        if 1 in s and 2 in s:
            hdiffs.append(abs(s[1]["hard"] - s[2]["hard"]))
    hband = Fraction(sum(hdiffs), len(hdiffs)) if hdiffs else None
    inputs["hard"] = {"hard": hard, "hband": _raw(sum(hdiffs), len(hdiffs)),
                      "hband_questions": len(hdiffs)}

    if g["D0"] is None or g["D1"] is None or band is None:
        return {"verdict": "insufficient", "rule": "rule 1 has no input (an arm with no claims, "
                "or no question with two D0 samples)", "lost": {}, "inputs": inputs}
    if g["D0"] - g["D1"] > band:
        return {"verdict": "reject", "rule": "rule 1: G(D0) - G(D1) > band", "lost": {},
                "inputs": inputs}

    # Rule 2: echo, overall.
    share, shown = {}, {}
    for arm in ARMS:
        arm_turns = [t for t in turns if t["arm"] == arm]
        echoing = sum(t["echoes"] for t in arm_turns)
        share[arm] = Fraction(echoing, len(arm_turns)) if arm_turns else None
        shown[arm] = _raw(echoing, len(arm_turns))
    inputs["echo"] = shown
    if share["D0"] is None or share["D1"] is None:
        return {"verdict": "insufficient", "rule": "rule 2 has no input (an arm with no turns)",
                "lost": {}, "inputs": inputs}
    if share["D1"] - share["D0"] > ECHO_MARGIN:
        return {"verdict": "reject", "rule": "rule 2: D1's echoing share exceeds D0's by more "
                "than 0.10", "lost": {}, "inputs": inputs}
    if hband is None:
        return {"verdict": "insufficient", "rule": "rule 4 has no input (no question with two "
                "D0 samples)", "lost": {}, "inputs": inputs}
    if hard["D1"] - hard["D0"] > hband:
        return {"verdict": "reject", "rule": "rule 4: hard(D1) - hard(D0) > hband", "lost": {},
                "inputs": inputs}

    # Rules 3-5: a figure loses its dossier.
    lost: dict[str, list[str]] = {}
    d1 = [t for t in turns if t["arm"] == "D1"]
    per_figure = {}
    for fid in sorted({t["figure"] for t in d1}):
        mine = [t for t in d1 if t["figure"] == fid]
        n, e = len(mine), sum(t["echoes"] for t in mine)
        per_figure[fid] = f"{e} of {n}"
        if n >= 2 and 2 * e > n:
            lost.setdefault(fid, []).append("rule 3")
    inputs["echo_per_figure_d1"] = per_figure
    confucius = [t for t in turns if t["figure"] == CONFUCIUS]
    occurrences = sum(t["master"] for t in confucius if t["arm"] == "D1")
    inputs["confucius"] = ("not cast — carried as a watch" if not confucius
                           else f"{occurrences} occurrence(s) in D1 turns")
    if occurrences:
        lost.setdefault(CONFUCIUS, []).append("rule 5")
    lost = {f: sorted(set(r)) for f, r in sorted(lost.items())}
    rule = ("no rule rejects; " + ("losses: " + "; ".join(f"{f} ({', '.join(r)})"
                                                         for f, r in lost.items())
                                   if lost else "no figure loses its dossier"))
    return {"verdict": "adopt", "rule": rule, "lost": lost, "inputs": inputs}


# ---------------------------------------------------------------- report

def measure_run(row: dict[str, Any]) -> dict[str, Any]:
    """Every measure of one stage-2 run, from its folder only."""
    run_dir = TRACES / row["run_id"]
    events = load_events(run_dir)
    detective = read_json(run_dir / "detective.json")
    g = groundedness(detective)
    turns = []
    for t in run_turns(run_dir, events):
        block = dossier_block(t["figure"]) or ""
        seqs = echoed(t["said"], block, t["received"])
        turns.append({"figure": t["figure"], "round": t["round"], "echoed": seqs,
                      "master": (master_occurrences(t["said"], t["opened"])
                                 if t["figure"] == CONFUCIUS else [])})
    findings = hard_findings(detective)
    arm_event = next((e["payload"] for e in events if e["type"] == "dossier_arm"), None)
    return {"row": row, "groundedness": g, "turns": turns, "hard": findings,
            "convergence": round_1_convergence(read_json(run_dir / "convergence.json")),
            "dossier_arm": arm_event}


def report(manifest_path: Path) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    planned = [r for r in manifest["rows"] if r["stage"] == 2]
    print(f"# Dossier A/B report · {manifest_path.name} · {len(planned)} stage-2 rows\n")
    print("Sources: Groundedness from detective.json model_pass.groundedness (the scorecard's "
          "Claims counts); turns from events.jsonl (contribution / ring_turn: said text; "
          "choir_input and raw/<turn_view input_file>: input items; tool_result: tool outputs; "
          "open_passage / open_context results: opened passages); dossiers from "
          "dossiers/<figure>.json block, checked against the D1 run's dossier_arm hash; hard "
          "findings from detective.json figures[*][*].hard; convergence from convergence.json "
          "snapshots.round_1.\n")
    runs, turns = [], []
    convergence: dict[str, list[dict[str, Any]]] = {arm: [] for arm in ARMS}
    for row in planned:
        if not row.get("run_id") or not (TRACES / row["run_id"]).is_dir():
            runs.append({**_ids(row), "included": False, "num": 0, "den": 0, "hard": 0})
            print(f"q{row['q']} {row['arm']} s{row['sample']}: never run ({row.get('outcome')})")
            continue
        m = measure_run(row)
        g = m["groundedness"]
        included = g is not None
        runs.append({**_ids(row), "included": included, "num": g[0] if g else 0,
                     "den": g[1] if g else 0, "hard": len(m["hard"])})
        if m["convergence"] is not None:
            convergence[row["arm"]].append(m["convergence"])
        print(f"q{row['q']} {row['arm']} s{row['sample']} {row['run_id']} · groundedness "
              + (f"{g[0]}/{g[1]}" if g else "— (no Detective output: excluded)")
              + f" · convergence r1 {m['convergence']}")
        if row["arm"] == "D1" and m["dossier_arm"]:
            for fid, sha in m["dossier_arm"]["dossiers"].items():
                block = dossier_block(fid) or ""
                if hashlib.sha256(block.encode("utf-8")).hexdigest() != sha:
                    print(f"  WARNING {fid}: dossiers/{fid}.json's block differs from the run's")
        for t in m["turns"]:
            print(f"  r{t['round']} {t['figure']}: "
                  + (f"echoes {t['echoed']}" if t["echoed"] else "no echo")
                  + (f" · the Master {t['master']}" if t["master"] else ""))
            if included:
                turns.append({"run_id": row["run_id"], "arm": row["arm"], "figure": t["figure"],
                              "echoes": bool(t["echoed"]), "master": len(t["master"])})
        per_figure: dict[str, int] = {}
        for f in m["hard"]:
            per_figure[f["figure"]] = per_figure.get(f["figure"], 0) + 1
        print(f"  hard findings: {len(m['hard'])} {per_figure or ''}")
        for f in m["hard"]:
            print(f"    {f['key']}: {f['surface']!r}")
    print("\n## Voice convergence, round 1 (reported, never a gate)\n")
    for arm in ARMS:
        for key in ("meaning_excess", "phrasing_excess"):
            values = [c[key] for c in convergence[arm] if c[key] is not None]
            mean = f"{sum(values) / len(values):.6f}" if values else "—"
            print(f"{arm} {key}: mean {mean} over {len(values)} run(s)")
    result = adoption(runs, turns)
    print("\n## The adoption rule\n")
    print(json.dumps(result["inputs"], indent=2, ensure_ascii=False))
    if result["inputs"].get("confucius", "").startswith("not cast"):
        print("confucius: not cast — carried as a watch")
    print(f"\nVERDICT: {result['verdict']} · {result['rule']}")
    return 0


def _ids(row: dict[str, Any]) -> dict[str, Any]:
    return {"run_id": row.get("run_id"), "q": row["q"], "arm": row["arm"],
            "sample": row["sample"]}


# ---------------------------------------------------------------- the driver

def read_questions(path: Path) -> list[str]:
    out = [m.group(1) for line in path.read_text(encoding="utf-8").splitlines()
           if (m := re.match(r"^\*\s+(.+?)\s*$", line))]
    if not out:
        raise ValueError(f"{path}: no question lines (each starts '* ')")
    return out


def plan_stage2(proceeded: list[int]) -> list[tuple[int, str, int]]:
    """(q, arm, sample) in the fixed order: q1 D0 s1, q1 D1 s1, q1 D0 s2, q1 D1 s2, q2 …"""
    return [(q, arm, s) for q in proceeded for s in SAMPLES for arm in ARMS]


def run_summary(run_id: str, stage: int) -> dict[str, Any]:
    """Outcome and estimated cost of a finished run, from its folder. Stage 1's outcome is
    "proceed" when the Host's triage proceeded and the run emitted choir_input; otherwise the
    Host's outcome; "failed" or "aborted" when the run did not complete."""
    run_dir = TRACES / run_id
    events = load_events(run_dir)
    summary = read_json(run_dir / "summary.json") or {}
    cost = round(sum(e["payload"].get("est_cost_usd", 0.0) for e in events
                     if e["type"] == "round_trip"), 8)
    status = summary.get("status")
    if status != "complete":
        return {"outcome": status or "incomplete", "failed": True, "est_cost_usd": cost}
    if stage == 2:
        done = next((e["payload"] for e in events if e["type"] == "run_complete"), {})
        return {"outcome": f"complete ({(done.get('choir') or {}).get('run_outcome')})",
                "failed": False, "est_cost_usd": cost}
    record = next((e["payload"] for e in events if e["type"] == "host_decision_record"), {})
    proceeded = (record.get("triage") or {}).get("outcome") == "proceed" and any(
        e["type"] == "choir_input" for e in events)
    return {"outcome": "proceed" if proceeded
            else (summary.get("annotations") or {}).get("host_outcome"),
            "failed": False, "est_cost_usd": cost}


async def subprocess_execute(args: list[str], stage: int) -> dict[str, Any]:
    """One run_deliberation subprocess; its run id from the "trace: traces/<id>" line."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "scripts.run_deliberation", *args, cwd=REPO,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await proc.communicate()
    found = re.findall(r"^trace: traces/(\S+)$", out.decode("utf-8", "replace"), re.MULTILINE)
    if not found:
        return {"run_id": None, "outcome": f"no run (exit {proc.returncode})", "failed": True,
                "est_cost_usd": 0.0}
    return {"run_id": found[-1], **run_summary(found[-1], stage)}


def host_only_args(question: str) -> list[str]:
    return ["--host-only", question, "--scripted-answers", CLARIFY, "--run-cap", str(RUN_CAP_USD)]


def replay_args(run_id: str, arm: str) -> list[str]:
    return ["--replay-host", run_id, "--arm", arm, "--run-cap", str(RUN_CAP_USD)]


Execute = Callable[[list[str], int], Awaitable[dict[str, Any]]]


async def drive(questions: list[str], manifest_path: Path, execute: Execute,
                cap_usd: float = CAP_USD, concurrency: int = CONCURRENCY) -> dict[str, Any]:
    """Both stages; returns the manifest. See the module docstring for the rules."""
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"questions": questions, "rows": [], "stopped": None}
    rows = manifest["rows"]
    streak = {"failures": 0}

    def find(q, stage, arm=None, sample=None):
        return next((r for r in rows if (r["q"], r["stage"], r["arm"], r["sample"])
                     == (q, stage, arm, sample)), None)

    def save():
        tmp = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
        tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(manifest_path)

    def stop_reason():
        spent = sum(r.get("est_cost_usd") or 0.0 for r in rows)
        if streak["failures"] >= FAILURES_IN_A_ROW:
            return f"{FAILURES_IN_A_ROW} failures in a row"
        if spent > cap_usd:
            return f"summed estimated cost ${spent:.6f} over the ${cap_usd:.2f} cap"
        return None

    def record(q, stage, arm, sample, result):
        old = find(q, stage, arm, sample)
        if old is not None:
            rows.remove(old)
        rows.append({"q": q, "stage": stage, "arm": arm, "sample": sample,
                     "run_id": result["run_id"], "outcome": result["outcome"],
                     "est_cost_usd": result["est_cost_usd"]})
        streak["failures"] = streak["failures"] + 1 if result["failed"] else 0
        save()

    manifest["stopped"] = None
    for q, question in enumerate(questions, 1):
        row = find(q, 1)
        if row is not None and row.get("run_id"):
            continue
        if (why := stop_reason()) is not None:
            manifest["stopped"] = why
            save()
            return manifest
        record(q, 1, None, None, await execute(host_only_args(question), 1))

    source = {r["q"]: r["run_id"] for r in rows if r["stage"] == 1 and r["outcome"] == "proceed"}
    pending = [p for p in plan_stage2(sorted(source))
               if not ((row := find(p[0], 2, p[1], p[2])) and row.get("run_id"))]
    lock = asyncio.Lock()

    async def one(q, arm, sample):
        result = await execute(replay_args(source[q], arm), 2)
        async with lock:
            record(q, 2, arm, sample, result)

    running: set[asyncio.Task] = set()
    while pending or running:
        while pending and len(running) < concurrency:
            if (why := stop_reason()) is not None:
                manifest["stopped"] = why
                pending = []
                break
            running.add(asyncio.create_task(one(*pending.pop(0))))
        if not running:
            break
        done, running = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    save()
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="LIVE: both stages")
    run.add_argument("questions", type=Path)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cap-usd", type=float, default=CAP_USD)
    rep = sub.add_parser("report", help="offline: the measures and the verdict")
    rep.add_argument("manifest", type=Path)
    args = parser.parse_args()
    if args.command == "report":
        return report(args.manifest)
    manifest = asyncio.run(drive(read_questions(args.questions), args.out, subprocess_execute,
                                 cap_usd=args.cap_usd))
    print(f"manifest {args.out} · {len(manifest['rows'])} rows"
          + (f" · STOPPED: {manifest['stopped']}" if manifest["stopped"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
