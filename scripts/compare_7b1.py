"""7b.1 stage 2: old run against new run, per question, computed from run folders only.

    python -m scripts.compare_7b1                    # the pairs in traces/pack_7b1/batch.json
    python -m scripts.compare_7b1 OLD_RUN NEW_RUN    # one pair

No model call. Every measure is computed identically for the old and the new run:
  topology; provisional and final totals; per figure, every turn's status and whether it ever
  declared insufficient_corpus_basis; Oracle requests (oracle_request events) and how many name
  the question: at least half of the canonical question's content words (BM25's analyse(),
  lower-cased, scikit-learn's fixed ENGLISH_STOP_WORDS removed, compared as stems) appear in the
  request's concept + where_encountered; pack uptake (crude, deterministic): per contribution, the
  accepted claims it echoes, by any number from the claim (research.factpack.numbers) or a run of
  6+ consecutive words of the claim, after normalisation; cost and wall time.
"""

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from core.config import EXA_PRICE_PER_REQUEST_USD
from core.trace import TRACES_DIR
from research.factpack import normalise, numbers
from retrieval.bm25 import analyse

DECLINE = "insufficient_corpus_basis"
RUN_WORDS = 6


def events_of(run_id):
    return [json.loads(x) for x in
            (TRACES_DIR / run_id / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def _first(events, kind):
    return next((e["payload"] for e in events if e["type"] == kind), None)


def content_stems(text) -> set[str]:
    return {stem for surface, stem in analyse(text) if surface not in ENGLISH_STOP_WORDS}


def names_question(request, question_stems) -> bool:
    got = content_stems(f"{request.get('concept', '')} {request.get('where_encountered', '')}")
    return bool(question_stems) and len(question_stems & got) >= math.ceil(len(question_stems) / 2)


def said(body) -> str:
    """What a turn said, field by field, as ring.said_fields does, from the recorded dict."""
    fields = [body.get("position", ""), body.get("reasoning", ""), *body.get("extrapolation", [])]
    if body.get("insufficiency"):
        fields += [body["insufficiency"]["looked_for"], body["insufficiency"]["not_found"]]
    fields += [c["supports"] for c in body.get("citations", [])]
    for key in ("answer", "question"):
        if body.get(key):
            fields.append(body[key]["text"])
    fields += [c["claim"] for c in body.get("challenges", [])]
    return "\n".join(f for f in fields if f and f.strip())


def _words(text) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*%?", normalise(text).lower())


def echoes(claim: str, text: str) -> bool:
    if set(numbers(claim)) & set(numbers(text)):
        return True
    cw, joined = _words(claim), " " + " ".join(_words(text)) + " "
    return any(" " + " ".join(cw[i:i + RUN_WORDS]) + " " in joined
               for i in range(len(cw) - RUN_WORDS + 1))


def measure(run_id) -> dict:
    events = events_of(run_id)
    summary = json.loads((TRACES_DIR / run_id / "summary.json").read_text())
    rec = _first(events, "host_decision_record") or {}
    triage = rec.get("triage") or {}
    question = triage.get("canonical_question") or ""
    q_stems = content_stems(question)
    pack = (_first(events, "fact_pack") or {}).get("pack")
    claims = [c for g in (pack or {}).get("gaps", []) for c in g["accepted"]]
    figures: dict[str, dict] = {}
    for e in events:
        if e["type"] not in ("contribution", "ring_turn"):
            continue
        body = e["payload"].get("contribution") or e["payload"].get("turn")
        f = figures.setdefault(e["figure"], {"statuses": [], "declined": False, "uptake": []})
        f["statuses"].append(body["status"])
        f["declined"] |= body["status"] == DECLINE
        f["uptake"].append(sorted(c["id"] for c in claims if echoes(c["claim"], said(body))))
    for e in events:
        if e["type"] == "figure_failed":
            figures.setdefault(e["figure"], {"statuses": [], "declined": False, "uptake": []})[
                "statuses"].append(f"failed:{e['payload'].get('failure_class')}")
    requests = [e["payload"] for e in events if e["type"] == "oracle_request"]
    scoring, provisional = rec.get("scoring") or {}, rec.get("scoring_provisional") or {}
    trips = [e["payload"] for e in events if e["type"] == "round_trip"]
    searches = sum(e["type"] == "research_query" for e in events)
    turns = [s for f in figures.values() for s in f["statuses"] if not s.startswith("failed")]
    return {
        "run": run_id, "status": summary["status"],
        "outcome": summary["annotations"].get("host_outcome"),
        "question": question, "topology": scoring.get("topology"),
        "provisional_total": provisional.get("governing_total"),
        "final_total": scoring.get("governing_total"), "score_change": rec.get("score_change"),
        "needs_research": [g["gap"] for g in triage.get("factual_gaps", [])
                           if g["kind"] == "needs_research"],
        "pack": (_first(events, "choir_input") or {}).get("fact_pack"),
        "claims": len(claims), "figures": figures,
        "turns": len(turns), "declines": sum(s == DECLINE for s in turns),
        "oracle_requests": len(requests),
        "oracle_naming": sum(names_question(r, q_stems) for r in requests),
        "openai_usd": round(sum(t["est_cost_usd"] for t in trips), 6),
        "round_trips": len(trips), "searches": searches,
        "fetches": Counter(e["payload"]["status"] for e in events if e["type"] == "research_fetch"),
        "exa_usd": round(searches * EXA_PRICE_PER_REQUEST_USD, 3),
        "wall_s": summary.get("duration_s"),
    }


def report(pairs) -> str:
    out, totals = [], Counter()
    for old_id, new_id in pairs:
        old, new = measure(old_id), measure(new_id)
        out += [f"\n=== {old_id} → {new_id}", f"question (new canonical): {new['question']}"]
        if not new["needs_research"]:
            out.append("NO PACK: triage flagged no needs_research gap (not a test of the pack)")
        if new["pack"]:
            out += ["pack:"] + [f"  | {x}" for x in new["pack"]["view_text"].splitlines()]
        sc = new["score_change"]
        out.append(f"score: provisional {new['provisional_total']} → final {new['final_total']} "
                   f"({new['topology']})" + (f" · score_change {json.dumps(sc)}" if sc else ""))
        out.append(f"{'':<26}{'old':<34}new")
        for label, key in (("status", "status"), ("outcome", "outcome"), ("topology", "topology"),
                           ("final total", "final_total"), ("figure turns", "turns"),
                           ("declines", "declines"), ("Oracle requests", "oracle_requests"),
                           ("…naming the question", "oracle_naming"),
                           ("accepted claims in pack", "claims"), ("OpenAI $", "openai_usd"),
                           ("round trips", "round_trips"), ("Exa searches", "searches"),
                           ("wall s", "wall_s")):
            out.append(f"  {label:<24}{str(old[key]):<34}{new[key]}")
        for fid in sorted(set(old["figures"]) | set(new["figures"])):
            o, n = old["figures"].get(fid), new["figures"].get(fid)
            fmt = lambda f: ("-" if f is None else  # noqa: E731
                             f"{','.join(f['statuses'])}{' DECLINED' if f['declined'] else ''}")
            out.append(f"  {fid:<24}{fmt(o):<33} {fmt(n)}"
                       + (f" · uptake per turn {n['uptake']}" if n and new["pack"] else ""))
        for side, m in (("old", old), ("new", new)):
            totals[f"{side}_turns"] += m["turns"]
            totals[f"{side}_declines"] += m["declines"]
            totals[f"{side}_oracle"] += m["oracle_requests"]
            totals[f"{side}_naming"] += m["oracle_naming"]
            totals[f"{side}_usd"] += m["openai_usd"]
        totals["new_exa"] += new["exa_usd"]
        totals["new_trips"] += new["round_trips"]
        totals["new_searches"] += new["searches"]
        totals.update({f"fetch_{k}": v for k, v in new["fetches"].items()})
    out += ["\n=== totals (old → new)",
            f"declines / figure turns: {totals['old_declines']} of {totals['old_turns']} → "
            f"{totals['new_declines']} of {totals['new_turns']}",
            f"Oracle requests naming the question: {totals['old_naming']} of {totals['old_oracle']}"
            f" → {totals['new_naming']} of {totals['new_oracle']}",
            f"OpenAI $ {totals['old_usd']:.4f} → {totals['new_usd']:.4f} · new: "
            f"{totals['new_trips']} round trips, {totals['new_searches']} Exa searches "
            f"(${totals['new_exa']:.3f}), fetches "
            f"{ {k[6:]: v for k, v in totals.items() if k.startswith('fetch_')} }"]
    return "\n".join(out)


def main(argv) -> int:
    if len(argv) == 2:
        pairs = [tuple(argv)]
    else:
        batch = json.loads((TRACES_DIR / "pack_7b1" / "batch.json").read_text())
        pairs = [(b["source"], b["run"]) for b in batch if b["run"]]
    print(report(pairs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
