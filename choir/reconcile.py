"""Horizon reconciliation after a figure turn: deterministic, no model (Decisions K19).

List A: post-horizon terms the figure actually used (find_breaches over its contribution).
List B: the sanctioned channels that could account for each — the question; from 7b.2 the fact
pack's view text as its own channel, `pack`, right after the question (in 7b.1 it shared the
question's channel); from V2.1, the document the question came with, as `document`, after
`question`; from 7c, for a turn after the token-ring intervention only, the appended facts' view as `appended`, after `pack`; an Oracle answer the figure received, or a passage it
opened; under token-ring (Decisions L5(2)) also each transcript turn the figure was shown
(`turn:{round}.{seat}:{figure}`) and its own bridges from earlier rounds
(`oracle:{round}.{number}`), so a second-hand term chains to the turn it came from, whose own
reconciliation chains to a bridge. A term in A with no channel in B is a candidate hard breach:
`unbridged`. These are signals, not verdicts.

The text reconciled is ring.said_text, for every turn in both topologies: exactly what the
transcript shows, so anything a seat is shown was reconciled where it was written (6b, owner).
"""

from choir.ring import said_text
from epistemic.horizon import find_breaches, term_stems
from retrieval.bm25 import analyse

METHOD = ("Term matching by stem, on mapped lineages only. Markers (old words in new senses) "
          "are not checked. Absence of unbridged hits is not evidence of clean reasoning.")
ANSWERED = ("bridged", "cannot_bridge")


def figure_text(turn) -> str:
    """Everything the figure said: ring.said_text, what the transcript shows (6b). Before 6b it
    left out the insufficiency fields."""
    return said_text(turn)


def _stems(text):
    return [stem for _, stem in analyse(text)]


def _occurs(seq, stems):
    n = len(seq)
    return n > 0 and any(stems[i:i + n] == seq for i in range(len(stems) - n + 1))


def reconcile(turn, question, oracle_requests, opened_passages, compiled, transcript=(),
              prior_bridges=(), fact_pack_view=None, appended_view=None, document_text=None) -> dict:
    """oracle_requests: the Oracle binding's state(); opened_passages: [(passage_id, text)];
    transcript: [(key, said text)] of the turns shown; prior_bridges: the figure's own earlier
    request records, each with its `round`. Both default empty: hub-and-spoke is unchanged.
    fact_pack_view: the frozen pack's view text, or None: then exactly as before 7b.1. With a
    pack, its own channel `pack`, after `question` (7b.2). appended_view (7c): the appended
    facts' view, only for a turn after the intervention; its own channel `appended`. document_text
    (V2.1): the document as every figure was given it; its own channel `document`."""
    text = figure_text(turn)
    text_stems = _stems(text)
    answered = [r for r in oracle_requests if r.get("outcome") in ANSWERED]

    channels = [("question", _stems(question))]
    if document_text is not None:
        channels.append(("document", _stems(document_text)))
    if fact_pack_view is not None:
        channels.append(("pack", _stems(fact_pack_view)))
    if appended_view is not None:
        channels.append(("appended", _stems(appended_view)))
    for r in answered:
        channels.append((f"oracle:{r['number']}",
                         _stems(r["answer"]["explanation"]), _stems(r["concept"])))
    for passage_id, passage_text in opened_passages:
        channels.append((f"passage:{passage_id}", _stems(passage_text)))
    for key, said in transcript:
        channels.append((key, _stems(said)))
    for r in prior_bridges:
        if r.get("outcome") in ANSWERED:
            channels.append((f"oracle:{r['round']}.{r['number']}",
                             _stems(r["answer"]["explanation"]), _stems(r["concept"])))

    hits = []
    for hit in find_breaches(text, compiled):
        found = [name for name, *sources in channels
                 if any(_occurs(hit["stems"], s) for s in sources)]
        hits.append({**hit, "channels": found})

    uptake = {str(r["number"]): [h["matched_surface"] for h in hits
                                 if f"oracle:{r['number']}" in h["channels"]]
              for r in answered}
    return {
        "hits": hits,
        "unbridged": [h for h in hits if not h["channels"]],
        "bridges_unused": [{"number": r["number"], "concept": r["concept"]} for r in answered
                           if not _occurs(list(term_stems(r["concept"])), text_stems)],
        "uptake": uptake,
        "horizon_gaps": [{"number": r["number"], "concept": r["concept"]}
                         for r in oracle_requests
                         if r.get("outcome") != "refused" and r["lookup"]["kind"] == "unmapped"],
        "method": METHOD,
    }
