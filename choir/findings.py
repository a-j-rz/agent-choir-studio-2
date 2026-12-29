"""What each measure of a run found, in plain words (P10-J).

    findings(card) -> {"top": …, "groups": [{"title", "subtitle", "rows": […]}]}

Pure: from choir.scorecard's dict to what the report shows. It calls no model and judges nothing
again: it chooses among the fixed wordings here by the counts and statuses the scorecard already
holds. scripts.run_report only draws the result. Nothing here is HTML, and nothing is escaped.

A row: group, key, name; finding (the line on the closed row); headline; value and colour (its
rule's); sections (lines shown at once: [{"title", "lines" | "facts"}]); items (what needs a look,
each with its evidence, and its own `read`); read (how to read it, or None); summary; tables; line
(one line under the tables, or None); how (how it is measured).

A table: title, heads, rows. A row's `mark` is None, "look" (something failed) or "glance" (nothing
failed, but it is worth knowing), and `note` says why. A cell is a string, or {"text", "under",
"url"}: a small second line, and the address a source is at.

Names. Figures go by their short names, and every code of the trace by the words in the tables
below. A code they lack is shown as it is, and scripts.findings_probe fails on it. What a model
wrote is quoted as it stands, but for a figure's id, which becomes the name.
"""

from collections import Counter
from datetime import date
import re
from typing import Any
from urllib.parse import urlsplit

from choir.detective import STATEMENTS
from choir.veneer import short
from choir.view import LEVELS
from core.config import (RESEARCH_EXTRACT_MAX_WORDS, RESEARCH_EXTRACT_MIN_WORDS,
                         RESEARCH_MAX_CLAIMS_PER_GAP)
from research.factpack import parse_date

LOOK, GLANCE = "look", "glance"
OLD_YEARS = 5  # a fact whose source is older than this, by the run's date, is worth a glance
HARDLY, SLIGHTLY = 0.001, 0.05  # wording only: no rule, and no colour

GROUPS = (("evidence", "The evidence", "What the answer stands on"),
          ("deliberation", "The deliberation", "How they argued"),
          ("run", "The run", "What it took"),
          ("behind", "Behind the report", ""))

# ---- The words for the trace's codes
CLASS_WORDS = {"traced": "Backed", "declared": "Says what the texts don’t settle",
               "unsupported": "Not in the text it points to",
               "unsupported_many": "Not in every text it points to",
               "untraced": "No figure said this",
               "untraced_named": "Credited to someone who didn’t say it", "inconsistent": "Couldn’t be checked",
               "pack_only": "From the research, not from a figure",
               "document": "What the document says",  # V2.1: traced, to the document and to no figure
               "synthesis": "The Editor’s own conclusion", "debate": "About the debate"}
FAILING = {  # (for one sentence, for several)
    "unsupported": ("One sentence isn’t in the text it points to.",
                    "{n} sentences aren’t in the text they point to."),
    "unsupported_many": ("One sentence isn’t in every text it points to.",
                         "{n} sentences aren’t in every text they point to."),
    "untraced": ("One sentence wasn’t said by any figure.",
                 "{n} sentences weren’t said by any figure."),
    "untraced_named": ("One sentence is credited to someone who didn’t say it.",
                       "{n} sentences are credited to someone who didn’t say them."),
    "inconsistent": ("One sentence couldn’t be checked.", "{n} sentences couldn’t be checked.")}
KIND_WORDS = {"modern_knowledge": "Knowing something modern that nobody supplied",
              "own_biography": "Knowing about the figure’s own later life",
              "panel_knowledge": "Knowing who else is in the room",
              "misread_document": "Getting the document wrong"}
SURE_WORDS = {"low": "Not very sure", "medium": "Fairly sure"}
VOTE_WORDS = {"no_material_change": "No change",
              "unchanged_with_new_material": "Same position, new material",
              "movement": "Moved", "other": "Unclear", "failed": "Failed", "—": "Not recorded"}
DECLARED_WORDS = {"changed_position": "changed the position",
                  "refined_position": "refined the position",
                  "new_argument": "brought a new argument", "new_evidence": "brought new evidence",
                  "direct_challenge_remains": "said a challenge still stands",
                  "no_material_change": "said nothing changed",
                  "insufficient_corpus_basis": "said the texts don’t settle it"}
STANCE_WORDS = {"agrees": "Agreed with {to}", "disagrees": "Disagreed with {to}",
                "builds_on": "Built on {to}"}
DIMENSION_WORDS = {"value_conflict": "Value conflict",
                   "interpretive_ambiguity": "Interpretive ambiguity",
                   "cross_domain_interaction": "Needs several fields",
                   "challenge_value": "Room to challenge", "consequence_stakes": "Stakes"}
SEAT_WORDS = {"host": "the Host", "oracle": "the Oracle", "researcher": "the Researcher",
              "editor": "the Editor", "detective": "the Detective",
              "host_intervention": "the Host’s check for new facts", "figures": "the figures",
              "builder": "the question writer", "dossier_writer": "the dossier writer",
              "normaliser": "the concept matcher", "normaliser_confirm": "the matcher’s second look",
              "End": "the rest", "Choir": "the figures’ answers"}
LEVEL_NOTES = {"Luna": "Luna", "Terra": "Terra, the stronger model", "Sol": "Sol, the strongest model"}
DROPPED_WORDS = {  # research.factpack.CLAIM_CHECKS and FORM_FAULTS
    "url_not_fetched_ok": "Its page was never read.",
    "extract_not_verbatim": "The quote backing it isn’t on the page.",
    "extract_length": "The quote backing it ran to {words}. The {edge} is {limit}.",
    "number_not_in_extract": "It gives a number that the quote backing it doesn’t have.",
    "bad_reference": "It leans on a fact that isn’t in the list.",
    "contestation_number": "The dispute it reports has a number that no quote has.",
    "claim_on_unfound_gap": "The Researcher listed it under something marked as not found.",
    "duplicated": "The Researcher gave it, or what it was listed under, twice.",
    "over_the_limit": f"It was one too many. The limit is {RESEARCH_MAX_CLAIMS_PER_GAP} facts for each "
                      "thing looked for."}
GAP_WORDS = {"found": None, "searched_not_found": "Looked for, and not found",
             "not_searched": "Not looked for",
             "claims_rejected": "Facts were found, and none passed the checks"}
PAGE_WORDS = {"ok": "Read", "fetch_blocked": "The site refused us",
              "fetch_challenged": "The site asked for proof of a person",
              "fetch_empty": "Nothing to read on it", "fetch_failed": "Couldn’t be opened",
              "fetch_unsupported": "Not a kind of page we can read",
              "fetch_too_large": "Too big to read"}
REFUSED_WORDS = {"unknown_gap": "It was for something not on the list.",
                 "identity_term": "It held a private name, so it wasn’t sent.",
                 "query_budget_exhausted": "All the searches allowed had been used.",
                 "search_failed": "The search service didn’t answer.",
                 "url_not_from_search": "No search had returned that page.",
                 "fetch_budget_exhausted": "All the pages allowed had been read.",
                 "query_fetch_budget_exhausted": "All the pages allowed for that search had been read."}
FIGURE_FAILURES = {"transient_exhausted": "The model didn’t answer, even when asked again.",
                   "non_transient": "The model turned the request down.",
                   "contribution_invalid": "The answer didn’t fit the form, so it couldn’t be used.",
                   "ring_turn_invalid": "The answer didn’t fit the form, so it couldn’t be used.",
                   "round_trip_cap": "It went on looking things up and never answered.",
                   "cannot_access_corpus": "Its books couldn’t be opened.",
                   "tool_call_invalid": "It asked for something its tools can’t do.",
                   "tool_error": "One of its tools broke.",
                   "internal_error": "Something broke in our own code."}
HOST_WORDS = {"answered_directly": "the Host answered the question itself",
              "reframed": "the Host suggested another question instead",
              "rejected": "the Host turned the question down",
              "awaiting_clarification": "the Host was waiting for a clearer question",
              "clarification_unresolved": "the question was still unclear after the Host asked about it"}
WHERE_WORDS = {"preflight": "before it began", "host_triage": "while the Host was reading the question",
               "host_score": "while the Host was scoring the question",
               "host_cast": "while the Host was choosing the four",
               "researcher": "while the Researcher was looking for facts",
               "intervention": "while new facts were being looked for after a round",
               "choir": "while the figures were answering", "editor": "while the Editor was writing",
               "detective": "while the Detective was reading the run",
               "unknown": "at a point it didn’t record"}
WHY_WORDS = {"horizon_preflight": "The check of what each figure could know didn’t pass.",
             "replay_refused": "The run it was asked to replay can’t be replayed: only a finished host-only run that went on to the panel can be.",
             "invalid": "{who} broke one of the rules for a reply, and a broken reply is never repaired.",
             "guard_tripped": "The question or the prompt held words it must not.",
             "researcher_failed": "The Researcher’s work couldn’t be used.",
             "hard_fail": "Two figures failed, and it can’t go on with two.",
             "transient_exhausted": "The model didn’t answer, even when asked again.",
             "non_transient": "The model turned the request down.",
             "budget_exhausted": "The spending limit was reached.",
             "internal_error": "Something broke in our own code.",
             "other": "The reason isn’t one we have words for.",
             "stopped": "It was stopped before it finished."}
# The provider's own refusal (core.llm.LIMIT_CODES), not the run's cap.
ACCOUNT_LIMIT = "The account’s or the project’s spending limit was reached. Nothing is wrong with the question."
RESEARCH_FAULT_WORDS = {  # why a Researcher's output could not be used: saved runs and new ones
    "claims_on_unfound": "The Researcher listed facts under something it had marked as not found.",
    "found_without_claims": "The Researcher marked something as found and listed no fact.",
    "gap_missing": "The Researcher left out something it had been asked for.",
    "gap_unknown": "The Researcher answered something it hadn’t been asked.",
    "gap_duplicated": "The Researcher answered the same thing twice.",
    "too_many_claims": "The Researcher listed more facts than allowed.",
    "duplicate_claim_id": "The Researcher gave two facts the same label.",
    "unparseable": "The Researcher’s reply couldn’t be read.",
    "identity_terms_missing": "The list of private names that the Researcher checks searches against was missing.",
    "round_trip_cap_reached": "The Researcher went on searching and never answered.",
    "incomplete": "The Researcher’s reply stopped short."}
STATEMENT_WORDS = {
    STATEMENTS["coverage"]: "The check for modern words only covers the concepts we’ve mapped.",
    STATEMENTS["self_limitation"]: "The Detective is a model, and it knows the same things it’s hunting "
                                   "for. If it finds nothing, that isn’t proof.",
    STATEMENTS["not_yet"]: "Code alone can’t spot a modern idea in old words, a figure who knows about "
                           "its own later life, or one who knows who else is in the room. That takes the "
                           "Detective’s reading, which this run doesn’t have."}
# The row that says most about where a run failed; else Figures.
ENDED_ROW = {"researcher": "research", "intervention": "research", "editor": "claims"}
JUDGEMENT = ("Code alone can’t spot a modern idea in old words, or a figure who knows about its own later "
             "life. That part is the Detective’s judgement.")
MISQUOTED = {"not_found": "These words aren’t in the document.",  # V2.1, as the Recommendations tab says them
             "elsewhere": "These words aren’t in that place. They are elsewhere in the document.",
             "length": "These words weren’t checked: a quote is 3 to 40 words."}
PACK_BLIND = ("The Editor and the Detective weren’t shown the facts from the research in this run, though "
              "the figures were. What they say about a sentence that rests on one of those facts means "
              "nothing. The check for modern words did know the facts.")
INPUT_WORDS = {"run": "The record of the run", "detective": "The Detective’s report",
               "convergence": "The comparison of wording", "model_pass": "The Detective’s reading"}
ALONE = "Each figure answered alone, so there was no debate."
# P12-A_01b: what a solo or openings run did instead of the debate the Host's score called for
OWN_RUNS = {"solo": "in this run the four answered alone, on one model, and no answer was written",
            "openings": "this run wrote up only the debate's openings, its first round"}


# ---------------------------------------------------------------- small words

def many(n: int, noun: str, plural: str | None = None) -> str:
    return f"{n} {noun if n == 1 else plural or noun + 's'}"


def One(n: int, noun: str, plural: str | None = None) -> str:
    """As many(), to open a sentence with: "One word", "2 words"."""
    return f"One {noun}" if n == 1 else many(n, noun, plural)


def every(n: int, noun: str, plural: str | None = None) -> str:
    """A full table's title: "All 16 sentences", "The one sentence"."""
    return f"The one {noun}" if n == 1 else f"All {n} {plural or noun + 's'}"


def times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def listed(words) -> str:
    words = list(words)
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}" if words else ""


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def say(words: dict[str, str], code) -> str:
    """The words for a code; a code without any is shown as it is."""
    return words.get(code, str(code))


def cents(usd: float) -> str:
    n = usd * 100
    if usd >= 1:
        return f"${usd:.2f}"
    if n and n < 0.05:
        return "less than 0.1 cents"
    shown = f"{n:.0f}" if n >= 9.95 else f"{n:.1f}".removesuffix(".0")
    return f"{shown} cent{'' if shown == '1' else 's'}"


def seconds(s: float) -> str:
    return many(round(s), "second")


def duration(s: float) -> str:
    if round(s) < 90:
        return seconds(s)
    halves = round(s / 30)
    if halves == 3:
        return "a minute and a half"
    return f"{halves // 2}{' and a half' if halves % 2 else ''} minutes"


def month(iso: str) -> str:
    year, *rest = iso.split("-")
    return f"{date(2000, int(rest[0]), 1):%B} {year}" if rest else year


def dated(raw: str | None, run_date: date) -> tuple[str, str | None]:
    """(when the source is from, why that is worth a glance or None). A year or a month stands for its
    last day, so nothing is called old on a guess."""
    iso, precision = parse_date(raw)
    if iso is None:
        return (raw, f"The source’s date, “{raw}”, couldn’t be read.") if (raw or "").strip() else (
            "no date", "The source gives no date.")
    parts = [int(x) for x in iso.split("-")]
    last = tuple(parts + [12, 31][len(parts) - 1:])  # compared as (year, month, day)
    years = run_date.year - last[0] - ((run_date.month, run_date.day) < last[1:])
    past = (last[0] + OLD_YEARS, *last[1:]) < (run_date.year, run_date.month, run_date.day)
    return month(iso), (f"The source is from {month(iso)}, more than {years} years before this run."
                        if past else None)


def site(url: str | None) -> str:
    try:
        return (urlsplit(url or "").hostname or "").removeprefix("www.") or "no address"
    except ValueError:
        return "no address"


def roster_names() -> dict[str, str]:
    """figure_id → display name, from host/roster.json; empty when it can't be read, as the scorecard's."""
    try:
        from host.cast import load_roster
        return {f.figure_id: f.name for f in load_roster()}
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- what every row reads

class _Run:
    """The scorecard, and the questions every row asks of it."""

    def __init__(self, card: dict[str, Any]):
        self.card, self.facts, self.record = card, card["facts"], card["record"]
        self.found = card["found"]
        self.m = {m["key"]: m for c in card["clusters"] for m in c["measures"]}
        self.m["independence"] = card["independence"]
        self.names = {c["figure_id"]: short(c["figure_id"], c["name"]) for c in self.facts["cast"]}
        choir = self.record["choir"] or {}
        self.rounds = choir.get("rounds")
        self.turns = [t for r in self.rounds for t in r["turns"]] if self.rounds is not None \
            else list(choir.get("contributions") or [])
        for t in self.turns:
            self.names.setdefault(t["figure_id"], short(t["figure_id"], t["name"]))
        if not self.facts["cast"] and self.facts["host_outcome"] is None:
            # A run with no Host step (P10-J: single turns made by a test) has no cast to name its figures:
            # each takes its name from the roster, as a run with a Host step's does. The page's words only.
            for figure_id, name in roster_names().items():
                self.names.setdefault(figure_id, short(figure_id, name))
        self._ids = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, self.names))})(?!\w)") \
            if self.names else None
        # P12-A_01b: a solo run and an openings run have no rounds either: neither is a debate
        self.alone = self.facts["topology"] in ("hub_and_spoke", "solo", "openings")
        # V2.1: what the question came with. The Researcher is then off, so a supplied fact is a place in it.
        self.document = self.record.get("document")
        self.given = "the document" if self.document else "the research"
        self.date = date.fromisoformat(self.facts["started_at"][:10])

    def name(self, figure_id) -> str:
        return self.names.get(figure_id, str(figure_id))

    def words(self, text) -> str | None:
        """A model's words with each figure's id as its name."""
        return text if not isinstance(text, str) or self._ids is None else \
            self._ids.sub(lambda m: self.names[m[0]], text)

    def turn(self, figure_id, round) -> str:
        return self.name(figure_id) if self.alone or round is None else \
            f"{self.name(figure_id)}, round {round}"

    def why(self) -> str:
        """Why a part of this run is not there, to follow "because"."""
        ended, outcome = self.found["ended"], self.facts["host_outcome"]
        if ended:
            return (f"the run {'was stopped' if ended['class'] == 'stopped' else 'failed'} "
                    f"{say(WHERE_WORDS, ended['stage'])}")
        return HOST_WORDS.get(outcome, "this run wasn’t a whole chat")


def _row(group, key, name, finding, headline=None, **more) -> dict[str, Any]:
    return {"group": group, "key": key, "name": name, "finding": finding,
            "headline": headline or finding, "value": "", "colour": "grey", "sections": [], "items": [],
            "read": None, "summary": [], "tables": [], "line": None, "how": None, **more}


def _table(title, heads, rows, wide=False) -> dict[str, Any]:
    return {"title": title, "heads": heads, "rows": rows, "wide": wide}


def _tr(*cells, mark=None, note=None) -> dict[str, Any]:
    return {"cells": list(cells), "mark": mark, "note": note}


def _missing(run, group, key, name, what, **more) -> dict[str, Any]:
    return _row(group, key, name, f"{what}, because {run.why()}.", value="None", **more)


# ---------------------------------------------------------------- the evidence

def _class_of(item) -> str:
    """The ledger's class, told apart by whom the sentence names: untraced says that one of those named
    did not say it, not that nobody did."""
    if item["class"] == "unsupported" and len(item["figures"]) > 1:
        return "unsupported_many"
    if item["class"] == "traced" and not item["figures"]:
        return "document"
    return "untraced_named" if item["class"] == "untraced" and item["figures"] else item["class"]


def _passages_part(run, item) -> dict[str, Any]:
    """The passages an item points to: open when it is one of one figure's, else under each figure's name."""
    def drawn(p):
        return {"text": p["text"] or "The run doesn’t hold this passage’s text.",
                "locator": p["locator"] or "Its place in the text isn’t recorded."}
    named, all_ = [run.name(f) for f in item["figures"]], item["passages"]
    title = "The passage" if len(all_) == 1 else "The passages"
    title += f" {listed(named)} pointed to" if named else " pointed to"
    if len(all_) == 1 and len(named) < 2:
        return {"title": title, "kind": "passages", "passages": [drawn(all_[0])]}
    owners = list(dict.fromkeys(p["figure_id"] for p in all_))
    owners.sort(key=lambda f: (f is None, item["figures"].index(f) if f in item["figures"] else 99))
    groups = []
    for owner in owners:
        theirs = [drawn(p) for p in all_ if p["figure_id"] == owner]
        groups.append({"title": f"{'No figure recorded' if owner is None else run.name(owner)}, "
                                f"{many(len(theirs), 'passage')}", "passages": theirs})
    return {"title": title, "kind": "groups", "groups": groups}


def _failing_item(run, item) -> dict[str, Any]:
    cls, names = _class_of(item), [run.name(f) for f in item["figures"]]
    quote = run.words(item["quote"]).rstrip(",;: ")  # often a clause: cut where the next one starts
    parts = [{"title": "The answer says", "kind": "quote", "lines": [quote]},
             {"title": "What the Detective said" if cls == "inconsistent"
              else "What’s wrong, in the Detective’s words", "kind": "text",
              "lines": [run.words(item["reason"]) or "The Detective gave no reason."]}]
    for own in item["own"]:
        who, rnd = run.name(own["figure_id"]), own["round"]
        if rnd is None:
            parts.append({"title": f"{who}’s own interpretation", "kind": "text", "lines": [
                f"The Detective named no turn of {who} for this sentence, so there is none to show."]})
            continue
        title = f"What {who} marked as interpretation" + ("" if run.alone else f" in round {rnd}")
        lines = own["lines"]
        parts.append({"title": title, "kind": "text", "lines": ["The run doesn’t hold this turn."]}
                     if lines is None else
                     {"title": title, "kind": "quotes", "lines": [run.words(x) for x in lines]}
                     if lines else {"title": title, "kind": "text", "lines": ["Nothing."]})
    who = listed(names)
    if item["passages"]:
        parts.append(_passages_part(run, item))
    elif names and not item["facts"]:
        parts.append({"title": "The passage pointed to", "kind": "text",
                      "lines": ["The Detective listed none."]})
    if item["facts"]:
        parts.append({"title": f"From {run.given}", "kind": "text", "lines": [
            f["claim"] or "The run doesn’t hold this fact’s text." for f in item["facts"]]})
    read = {"unsupported": f"Take this sentence as what our {who} argued in the room, not as something "
                           f"{who} wrote.",
            "unsupported_many": "Take this as what they argued in the room. Not all of them have a text "
                                "behind it.",
            "untraced": "Don’t credit this to any figure.",
            "untraced_named": f"Don’t rely on this as {who}’s view." if len(names) == 1 else
                              "Don’t rely on this as the view of everyone it names.",
            "inconsistent": "The check itself failed here, so judge this one yourself. It counts against "
                            "the score."}[cls]
    return {"title": quote, "mark": LOOK, "parts": parts, "read": read, "about": names}


def _groundedness(run) -> dict[str, Any]:
    m, at = run.m["claims"], ("evidence", "claims", "Groundedness")
    items = m.get("items") or []
    if not items:
        if not run.facts["answer"]:
            return _missing(run, *at, "No answer was written")
        why = {"failed": "The Detective’s reading failed, so no sentence was checked.",
               "invalid": "The Detective’s reading couldn’t be used, so no sentence was checked.",
               "report_failed": "The Detective’s report failed, so no sentence was checked.",
               "ok": "The Detective’s reading listed no sentence of the answer."}
        return _row(*at, why.get(run.m["detective"]["pass_status"],
                                 "The Detective didn’t read this run, so no sentence was checked."),
                    value="Not checked")
    failing = [x for x in items if x["class"] in ("unsupported", "untraced", "inconsistent")]
    kinds = {_class_of(x) for x in failing}
    n, pack = len(failing), sum(x["class"] == "pack_only" for x in items)
    if len(kinds) == 1:
        finding = FAILING[kinds.pop()][n > 1].format(n=n)
    elif kinds:
        finding = f"{n} sentences need care."
    elif m["status"] == "not_assessed":
        finding = "No sentence here is one to score."
    elif m["colour"] != "green" and pack:  # below the rule with nothing that failed
        finding = f"{One(pack, 'sentence')} {'comes' if pack == 1 else 'come'} from {run.given}, not " \
                  "from a figure."
    else:
        finding = "Every scored sentence holds up."
    rows = []
    for x in items:
        cls = _class_of(x)
        mark = LOOK if x in failing else GLANCE if cls == "pack_only" else None
        rows.append(_tr(run.words(x["quote"]), {"text": say(CLASS_WORDS, cls).replace("the research", run.given),
                                     "under": ", ".join(run.name(f) for f in x["figures"])}, mark=mark,
                        note=None if mark is None else f"It came with {run.given}. No figure said it."
                        if mark == GLANCE else run.words(x["reason"]) or "The Detective gave no reason."))
    count = {c: sum(x["class"] == c for x in items) for c in CLASS_WORDS}
    count["document"] = sum(_class_of(x) == "document" for x in items)
    count["traced"] -= count["document"]
    beside = count["synthesis"] + count["debate"]
    backing = "a place in the document" if run.document else "a fact"
    summary = [(k, words[k > 1]) for k, words in (
        (count["traced"], (f"is backed by a passage or {backing} that a figure cited",
                           f"are backed by a passage or {backing} that a figure cited")),
        (count["document"], ("says what the document says, which counts as grounded",
                             "say what the document says, which counts as grounded")),
        (count["declared"], ("says plainly what a figure’s texts don’t settle, which counts as grounded",
                             "say plainly what a figure’s texts don’t settle, which counts as grounded")),
        (n, ("is the one above", "are the ones above")),
        (pack, (f"comes from {run.given}, not from a figure", f"come from {run.given}, not from a figure")),
        (beside, ("isn’t scored: it’s the Editor’s own conclusion, or about the debate itself",
                  "aren’t scored: the Editor’s own conclusions, or about the debate itself"))) if k]
    lost = m.get("unanchored") or 0
    newer = m.get("ledger_version", 2) >= 3
    return _row(
        *at, finding, value=m["display"] if m["status"] != "not_assessed" else "Not scored",
        colour=m["colour"], items=[_failing_item(run, x) for x in failing], summary=summary,
        tables=[_table(every(len(rows), "sentence"), ["Sentence", "What it rests on", "What’s wrong"], rows)],
        line=None if not lost else "1 more wasn’t counted, because its wording couldn’t be matched to the "
        "answer." if lost == 1 else f"{lost} more weren’t counted, because their wording couldn’t be matched "
        "to the answer.",
        how="A model splits the answer into claims and judges each one. Code checks the quotes, the figures, "
            "the turns, the passages and the facts. Green means at least 80% are grounded and none came from "
            "nowhere. Below 50% is red, and anything between is amber. "
            + ("The Editor’s own conclusions and what’s about the debate stand beside the share, not in it."
               if newer else "This run was read with an earlier version of the check, so its share can’t be "
                             "compared with a newer run’s."))


def _misplaced(run) -> list[tuple[str, str, str, str, str, str]]:
    """(kind, figure, its turn, what it gave, what's wrong, mark) for each quote from the document and each place in it that
    failed its check (V2.1). None without a document."""
    out = []
    for p in (p for note in (run.document or {}).get("notes", ()) for p in note["points"]):
        who, checks = run.turn(p["figure_id"], p["round"]), p["checks"]
        if not checks["place_exists"]:
            out.append(("place", p["figure_id"], who, p["place"], "The document has no such place.", LOOK))
        if checks["quote"] in MISQUOTED:
            out.append(("length" if checks["quote"] == "length" else "quote", p["figure_id"], who, f"“{p['quote']}”",
                        MISQUOTED[checks["quote"]], GLANCE if checks["quote"] == "length" else LOOK))
    return out


def _citations(run) -> dict[str, Any]:
    m, at = run.m["citations"], ("evidence", "citations", "Citations")
    if "cited" not in m:
        return _missing(run, *at, "No figure finished an answer")
    cites = [{"figure_id": f, "round": None if r == "—" else r, "locator": None if loc == "—" else loc,
              "opened": opened} for f, r, _, loc, opened in m["breakdown"]["rows"]]
    misplaced = _misplaced(run)
    if not cites and not misplaced:
        return _row(*at, "No figure cited a passage.", value="None")
    outside = m["outside"]
    never = len({(f, p) for f, _, p, _, opened in m["breakdown"]["rows"] if opened == "no"})
    quotes, places = (sum(x[0] == kind for x in misplaced) for kind in ("quote", "place"))
    if sum(map(bool, (outside, never, quotes, places))) > 1:
        finding = f"{outside + never + quotes + places} citations need care."
    elif quotes:
        absent = all(x[4] == MISQUOTED["not_found"] for x in misplaced if x[0] == "quote")
        finding = f"{One(quotes, 'quote isn’t', 'quotes aren’t')} in the " + ("document." if absent else "place a figure named.")
    elif places:
        finding = f"{One(places, 'place', 'places')} that a figure named {'isn’t' if places == 1 else 'aren’t'} in the document."
    elif outside:
        finding = f"{One(outside, 'passage')} came from outside a figure’s own texts."
    elif never:
        finding = f"{One(never, 'passage was', 'passages were')} cited and never opened."
    else:
        finding = "Every passage cited was opened first."
    rows, items = [], []
    for c in cites:
        wrong = {"no": "It was cited and never opened.",
                 "outside the corpus": "It isn’t in this figure’s own texts."}.get(c["opened"])
        where = c["locator"] or ("Its place in the text isn’t recorded." if wrong else "Place not recorded")
        who = run.turn(c["figure_id"], c["round"])
        rows.append(_tr(who, where, mark=LOOK if wrong else None, note=wrong))
        if wrong:
            items.append({"title": who, "mark": LOOK, "read": None, "about": [run.name(c["figure_id"])],
                          "parts": [{"title": who, "kind": "text", "lines": [where, wrong]}]})
    some = len(rows) > m["cited"]
    for _, figure_id, who, given, wrong, mark in misplaced:
        rows.append(_tr(who, given, mark=mark, note=wrong))
        if mark == LOOK:
            items.append({"title": who, "mark": LOOK, "read": None, "about": [run.name(figure_id)],
                          "parts": [{"title": who, "kind": "text", "lines": [given, wrong]}]})
    return _row(*at, finding, value=m["display"], colour=m["colour"], items=items,
                read="This can’t tell you whether a passage supports the claim. Groundedness does that.",
                tables=[_table(every(len(rows), "citation"), ["Figure", "Passage", "What’s wrong"], rows)],
                how=f"Code compares what each figure cited with what it opened that turn. "
                    f"{many(m['cited'], 'different passage was', 'different passages were')} cited"
                    f"{', some more than once' if some else ''}. Green means all were opened. One never "
                    "opened is amber, and one from outside a figure’s own texts is red."
                    + (" Code also looks for each quote and place a figure gave from the document. One that isn’t "
                       "there is listed here, and doesn’t change the colour." if run.document else ""))


def _hard_item(run, x) -> dict[str, Any]:
    who, several = run.name(x["figure_id"]), " " in x["surface"]
    place = "" if run.alone or x["round"] is None else f" in round {x['round']}"
    return {"title": f"“{x['surface']}”, said by {who}{place}", "mark": LOOK, "about": [who],
            "parts": [{"title": f"{who} said{place}", "kind": "quote" if x["sentence"] else "text",
                       "lines": [run.words(x["sentence"]) or "The run doesn’t hold the sentence."]},
                      {"title": f"The {'words' if several else 'word'} “{x['surface']}”", "kind": "text",
                       "lines": [f"We checked everything {who} was given before this. None of it has the "
                                 f"{'words' if several else 'word'}."]}],
            "read": "Code matched the word, not its meaning. Read the sentence before you believe it."}


def _soft_item(run, x) -> dict[str, Any]:
    who = run.name(x["figure_id"])
    place = "" if run.alone or x["round"] is None else f" in round {x['round']}"
    return {"title": f"{say(KIND_WORDS, x['kind'])}: {who}{place}", "mark": LOOK, "about": [who],
            "read": None, "parts": [
                {"title": f"{who} said{place}", "kind": "quote", "lines": [run.words(x["quote"])]},
                {"title": "What it may be", "kind": "text", "lines": [say(KIND_WORDS, x["kind"]) + "."]},
                {"title": "How sure the Detective was", "kind": "text",
                 "lines": [say(SURE_WORDS, x["confidence"]) + "."]},
                {"title": "Why, in the Detective’s words", "kind": "text",
                 "lines": [run.words(x["reason"]) or "The Detective gave no reason."]}]}


def catch_words(rate: dict[str, Any] | None) -> str:
    """How many planted leaks the Detective's prompt caught, from choir.scorecard.catch_rate."""
    if not rate:
        return "We haven’t tested how many leaks the Detective catches with this run’s instructions."
    caught = [str(n) for n in rate["caught"]]
    return (f"We planted {rate['planted']} leaks and had it read them{' twice' if len(caught) == 2 else ''}. "
            f"It caught {', then '.join(caught)}. We wrote the plants, so treat that as its best case.")


def _origins(run) -> list[dict[str, Any]]:
    """Phase 13 (S13): the requests to the Oracle whose words nobody had shown the figure. Never a finding,
    a mark or a colour: a line, the requests, and how they were matched."""
    asked = run.record.get("oracle_unshown") or []
    if not asked:
        return []

    def one(r):
        said = f"Nobody had shown it: “{', '.join(r['missing'])}”."
        for rnd in dict.fromkeys(w["round"] for w in r["carried"]):
            used = listed(f"“{w['surface']}”" for w in r["carried"] if w["round"] == rnd)
            said += f" It then used {used}{'' if run.alone else f' in round {rnd}'}, with no other source."
        return {"text": f"{run.turn(r['figure'], r['round'])}: “{run.words(r['concept'])}”", "under": said,
                "url": None, "mark": None, "note": None, "disputed": None}
    return [{"title": "What it asked the Oracle" if len({r["figure"] for r in asked}) == 1 else
             "What they asked the Oracle", "lines": [
                 f"{many(len(asked), 'request')} to the Oracle used words nobody had shown the figure. The "
                 "Oracle’s answer makes them count as supplied, so check whose idea it was."]},
            {"title": None, "facts": [one(r) for r in asked]},
            {"title": None, "lines": [
                "Matched by words, so a thing asked about in other words can appear here too."]}]


HOW_GOOD = "How good is it at finding them?"


def _detective(run) -> dict[str, Any]:
    row = _detective_row(run)
    tested = []  # V2.1: said whatever it found, for no rate was measured on what this run asked of it
    if run.document and run.m["detective"]["pass_status"] == "ok":
        row["sections"] = [s for s in row["sections"] if s["title"] != HOW_GOOD]
        tested = [{"title": HOW_GOOD, "lines": [
            "With a document the Detective gets extra instructions, and nobody has measured how many leaks, or "
            "how many misreadings of a document, it catches with them."]}]
    return {**row, "sections": row["sections"] + tested + _origins(run)}


def _detective_row(run) -> dict[str, Any]:
    m, at = run.m["detective"], ("evidence", "detective", "Detective")
    status, turns = m["pass_status"], m.get("turns") or []
    if status == "report_failed":
        return _row(*at, "The Detective’s report failed. Nothing was checked.", value="Failed")
    if m["status"] == "not_assessed":
        if not run.turns:
            return _missing(run, *at, "There was no debate to inspect")
        if run.found["ended"]:
            return _missing(run, *at, "The Detective didn’t read it")
        return _row(*at, "The Detective didn’t read this run.", value="Not checked")
    hard, soft = m["hard_items"], m["soft_items"]
    words = list(dict.fromkeys(x["surface"].lower() for x in hard))
    sections = []
    misread = sum(x["kind"] == "misread_document" for x in soft)
    if misread:
        others = len(hard) + len(soft) - misread
        finding = ("One line may get the document wrong" if misread == 1 else
                   f"{misread} lines may get the document wrong") + (
            "." if not others else ", and one thing may be a leak." if others == 1 else
            f", and {others} things may be leaks.")
    elif hard and soft:
        finding = f"{len(hard) + len(soft)} things here may be leaks."
    elif hard:
        finding = (f"One word has no source we can find: “{words[0]}”." if len(words) == 1
                   else f"{len(words)} words have no source we can find.")
    elif soft:
        finding = "One line may be a leak." if len(soft) == 1 else f"{len(soft)} lines may be leaks."
    elif status == "ok":
        finding = "No leaks found."
        sections = [{"title": "What it looks for", "lines": [
            "The Detective looks for a figure knowing something nobody gave it: a modern word, a modern idea "
            "in old clothes, its own later life, or who else is in the room. It found none here."]},
            {"title": HOW_GOOD, "lines": [catch_words(m["catch"])]}]
    else:
        finding = "No modern word without a source. Nobody checked for ideas."
    rows = []
    for t in turns:
        said, n_hard, n_soft = [], len(t["hard"]), t["soft"] or 0
        leaks = [f"“{w}”" for w in dict.fromkeys(t["hard"])]
        for concept in t["refused"]:
            said.append(f"Sent the Oracle a question, not a concept: “{run.words(concept)}”. It was refused.")
        for concept in t["unused"]:
            said.append(f"Was given an explanation of “{run.words(concept)}” and didn’t use it.")
        mark = LOOK if n_hard or n_soft else GLANCE if said else None
        if n_hard:
            said.insert(0, f"No source for {listed(leaks)}.")
        if n_soft:
            said.insert(0, "The Detective flagged a line." if n_soft == 1 else
                        f"The Detective flagged {n_soft} lines.")
        rows.append(_tr(run.turn(t["figure_id"], t["round"]),
                        "Not checked, the turn failed" if not t["checked"] else
                        str(n_hard + n_soft) if n_hard + n_soft else
                        "None" if status == "ok" else "No modern word", mark=mark, note=" ".join(said)))
    extra = sum(t["extra_opened"] for t in turns)
    return _row(
        *at, finding, "No leaks found, which isn’t proof there were none."
        if not hard and not soft and status == "ok" else None,
        value="Never a clean bill" if not hard and not soft else many(len(hard) + len(soft), "finding"),
        colour=m["colour"], sections=sections,
        items=[_hard_item(run, x) for x in hard] + [_soft_item(run, x) for x in soft],
        tables=[_table(every(len(rows), "turn"), ["Turn", "Leaks", "What to know"], rows)] if rows else [],
        line=None if not extra else f"{many(extra, 'passage was', 'passages were')} opened that the turn’s "
        "own searches hadn’t brought up. That’s allowed, so it isn’t marked.",
        how="Code looks in each turn for modern words from the concepts we’ve mapped, and checks whether "
            "anything the figure was given has them. One with no source is red. A model reads for the rest, "
            "and code checks its quotes. What it flags is amber. Finding nothing is never green.")


def _fact(run, c) -> tuple[dict[str, Any], str | None]:
    when, odd = dated(c["date"], run.date)
    disputed = re.sub(r"\bF\d+\b", "another of these facts", c["contestation"]) if c["contestation"] else None
    return {"text": c["claim"], "under": f"{site(c['url'])}, {when}", "url": c["url"], "mark":
            GLANCE if odd else None, "note": odd, "disputed": disputed}, odd


def _dropped(c) -> str:
    def words(reason):
        if reason != "extract_length":
            return say(DROPPED_WORDS, reason)
        long = c["extract_words"] > RESEARCH_EXTRACT_MAX_WORDS
        return DROPPED_WORDS[reason].format(words=many(c["extract_words"], "word"),
                                            edge="limit" if long else "least",
                                            limit=RESEARCH_EXTRACT_MAX_WORDS if long
                                            else RESEARCH_EXTRACT_MIN_WORDS)
    return " ".join(words(r) for r in c["reasons"])


def _score_words(run) -> str | None:
    first, last = run.found["provisional"], run.found["stood"]
    if not first or not last or last["status"] == "provisional":  # it was not scored again
        return None
    a, b = first["governing_total"], last["governing_total"]
    routes = {"token_ring": "a debate", "hub_and_spoke": "separate answers"}
    moved = [f"{say(DIMENSION_WORDS, d['dimension']).lower()} from {d['score'][0]} to {d['score'][1]}"
             for d in ((run.record["research"] or {}).get("score_change") or {}).get("dimensions", [])]
    said = (f"The Host’s score went from {a} to {b}" if a != b else f"No. The Host’s score stayed at {a}" if
            not moved else f"The Host’s score stayed at {a}")
    said += f", because it changed {listed(moved)}." if moved else "."
    before, after = say(routes, first["topology"]), say(routes, last["topology"])
    return said + (f" It was heading for {after} either way." if before == after else
                   f" That turned {before} into {after}.")


def _research(run) -> dict[str, Any]:
    at, passes = ("evidence", "research", "Research"), run.found["research"]
    iv = run.record["intervention"] or {}
    if run.document:
        gaps, after = run.document["research_gaps"], run.document["checks_skipped"]
        sections = [{"title": "What it would have looked for", "facts": [
            {"text": capital(run.words(g)), "under": None, "url": None, "mark": None, "note": None, "disputed": None}
            for g in gaps]}] if gaps else []
        if after:
            sections.append({"title": "During the debate", "lines": [
                "The Host didn’t check for new facts after a round either."]})
        return _row(*at, "Switched off, because a search could carry your document outside.",
                    value="Switched off", sections=sections, read="Nothing here was looked up. What the figures "
                    "say about facts outside your document and their own books wasn’t checked.")
    if not passes:
        if run.found["research_needed"]:
            return _row(*at, "It was needed, but this run had no Researcher."
                        if not run.found["ended"] else
                        f"It was needed, but it didn’t happen, because {run.why()}.", value="Not run")
        if run.found["research_needed"] is None:
            return _row(*at, f"Nothing was looked up, because {run.why()}.", value="Not run")
        return _row(*at, "Not needed for this question.", value="Not run")
    before = [p for p in passes if p["stage"] == "pre_panel"]
    later = [p for p in passes if p["stage"] != "pre_panel"]
    given, added, dropped, odd, aged = [], [], [], [], []
    for p, into in [(p, given) for p in before] + [(p, added) for p in later]:
        for g in p["gaps"]:
            for c in g["accepted"]:
                fact, why = _fact(run, c)
                into.append(fact)
                if why:
                    odd.append(why)
                    aged.append(dated(c["date"], run.date)[0] if parse_date(c["date"])[0] else None)
            dropped += g["rejected"]
    changed, failed = iv.get("changed"), iv.get("failed")
    after = (changed or failed or {}).get("after_round") or (failed or {}).get("round")
    lost = run.record["research"] and run.record["research"]["failure"]
    if lost:
        finding = "The Researcher’s work couldn’t be used, so the run ended."
    elif not given and not added:
        finding = "The Researcher found no fact to give." if before else \
            "More facts were looked for during the debate, and none came of it."
    else:
        finding = (f"The figures got {many(len(given), 'fact')}" if given else "The figures got "
                   f"{many(len(added), 'fact')} after round {after}")
        finding += f", and {len(added)} more after round {after}." if given and added else "."
        n, only = len(odd), len(given) + len(added) == 1
        if n == 1:
            finding += f" {'It' if only else 'One of them'} " + (
                f"{'’s' if only else 'is'} from {aged[0].split(' ')[-1]}." if aged[0] else
                f"{'has' if only else 'has'} no date we can read.")
            finding = finding.replace("It ’s", "It’s")
        elif n:
            finding += f" {n} of them are old or have no date we can read."
    sections = []
    if lost:
        sections.append({"title": "What went wrong", "lines": [
            say(RESEARCH_FAULT_WORDS, r) for r in lost.get("reasons") or []] or
            ["The run doesn’t say in words we can show."]})
    if given:
        sections.append({"title": "What they were given", "facts": given})
    gaps = [{"text": capital(run.words(g["text"])), "under": say(GAP_WORDS, g["status"])
             if g["status"] else None, "url": None, "mark": None, "note": None, "disputed": None}
            for p in before for g in p["gaps"]]
    if gaps:
        sections.append({"title": "What it was looking for", "facts": gaps})
    score = _score_words(run)
    if score:
        sections.append({"title": "Did it change anything?", "lines": [score]})
    if changed:
        sections.append({"title": f"Added after round {after}", "lines": [
            run.words(changed["reason"]) and f"The Host’s reason: {run.words(changed['reason'])}"
            or "The Host gave no reason."]})
        if added:
            sections.append({"title": None, "facts": added})
        else:
            sections.append({"title": None, "lines": ["No fact was found to add."]})
    elif failed:
        sections.append({"title": f"Looked for after round {after}", "lines": [
            "The Host asked for a new fact, and the search for it failed. The figures kept the facts they "
            "had."]})
    rows = [_tr({"text": f["text"], "under": f["under"], "url": f["url"]},
                "Given to the figures" if f in given else f"Added after round {after}", mark=f["mark"],
                note=f["note"]) for f in given + added]
    rows += [_tr({"text": c["claim"], "under": site(c["url"]), "url": c["url"]}, "Dropped", mark=GLANCE,
                 note=_dropped(c)) for c in dropped]
    searches = [s for p in passes for s in p["searches"]]
    pages = [s for p in passes for s in p["pages"]]
    refused = [r for p in passes for r in p["refused"]]
    work = [_tr(s["query"], "Failed" if s["results"] is None else many(s["results"], "result"))
            for s in searches]
    work += [_tr({"text": p["title"] or site(p["url"]), "under": site(p["url"]) if p["title"] else None,
                  "url": p["url"]}, "Read" if p["status"] == "ok" else "Not read", "" if p["status"] == "ok"
                 else say(PAGE_WORDS, p["status"]) + ".") for p in pages]
    work += [_tr("A request we turned down", "Refused", say(REFUSED_WORDS, r)) for r in refused]
    tables = [_table(f"{every(len(rows), 'fact')} found", ["Fact", "Outcome", "What’s wrong"], rows)] \
        if rows else []
    if work:
        tables.append(_table(f"{many(len(searches), 'search', 'searches')} and {many(len(pages), 'page')}",
                             ["Search or page", "Result", "What’s wrong"], work))
    usd = sum(p["usd"] for p in passes)
    n = len(given) + len(added)
    return _row(*at, finding, value="Failed" if lost else many(n, "fact"), sections=sections, tables=tables,
                read="The figures took these as given. Code checked that each one quotes its page, not that "
                     "it’s right or up to date." if n else None,
                how="A model searches, reads pages and proposes facts. Code checks that each one quotes a page "
                    f"it opened. It cost about {cents(usd)}, the searches included.")


# ---------------------------------------------------------------- the deliberation

def _needs_debate(run, at) -> dict[str, Any] | None:
    """The row a run without a debate gets, or None where there was one."""
    if run.alone:
        return _row(*at, ALONE, value="None")
    if not any(t["round"] and t["round"] > 1 for t in run.turns):
        return _missing(run, *at, "There was no debate") if not run.rounds or run.found["ended"] else \
            _row(*at, "Nobody spoke after round 1, so there was no debate.", value="None")
    return None


def unanswered(run) -> list[tuple[str, dict[str, Any], str]]:
    """(kind, turn, target): each challenge or question whose target finished no turn after it."""
    spoke = {}
    for t in run.turns:
        if t["contributed"]:
            spoke[t["figure_id"]] = max(spoke.get(t["figure_id"], (0, 0)), (t["round"], t["seat"] or 0))
    out = []
    for t in run.turns:
        raised = [("challenge", c["to"]) for c in t.get("challenges") or []]
        raised += [("question", t["question"]["to"])] if t.get("question") else []
        out += [(kind, t, to) for kind, to in raised
                if to in spoke and to != t["figure_id"] and spoke[to] < (t["round"], t["seat"] or 0)]
    return out


def _late(run, kind, t, to) -> str:
    a, b = run.name(t["figure_id"]), run.name(to)
    did = f"{a} challenged {b}" if kind == "challenge" else f"{a} asked {b} a question"
    return f"{did} after {b}’s last turn, so {b} had no chance to reply."


def contested(run) -> list[tuple[str, str, str]]:
    """(kind, who, whom) of every challenge, question and disagreement, in the order they came."""
    out = []
    for t in run.turns:
        who = t["figure_id"]
        out += [("challenge", who, c["to"]) for c in t.get("challenges") or []]
        out += [("question", who, t["question"]["to"])] if t.get("question") else []
        out += [("disagreement", who, s["to"]) for s in t.get("stances") or []
                if s["relation"] == "disagrees"]
    return out


NAMED_MAX = 3  # with more contests than this, the counts


def told(run, contests, rest: bool = False) -> str:
    """The contests in words: who did what to whom while they are few, else the counts. rest: others were
    told already, so counts say that these are the rest."""
    count = Counter(kind for kind, _, _ in contests)
    if not contests or len(contests) > NAMED_MAX:
        words = contest_words(count["challenge"], count["question"], count["disagreement"])
        return f"Besides that, {words}" if rest else words
    left, said = list(contests), []
    for kind, a, b in contests:  # each against the other, once: one thing, not two
        if kind == "disagreement" and (kind, a, b) in left and (kind, b, a) in left and a != b:
            left.remove((kind, a, b))
            left.remove((kind, b, a))
            said.append(f"{run.name(a)} and {run.name(b)} disagreed with each other.")
    for who in dict.fromkeys(a for _, a, _ in left):
        acts = []
        for (kind, to), n in Counter((k, b) for k, a, b in left if a == who).items():
            act = {"challenge": "challenged {}", "question": "asked {} a question",
                   "disagreement": "disagreed with {}"}[kind].format(run.name(to))
            acts.append(act + (f" {times(n)}" if n > 1 else ""))
        said.append(f"{run.name(who)} {', '.join(acts[:-1]) + ', and ' if acts[1:] else ''}{acts[-1]}.")
    return " ".join(said)


def contest_words(challenges: int, questions: int, disagrees: int) -> str:
    raised = [many(n, w) for n, w in ((challenges, "challenge"), (questions, "question")) if n]
    if not raised and not disagrees:
        return "Nobody challenged anybody."
    if not raised:
        return f"{many(disagrees, 'disagreement')}, but no challenge and no question."
    return " and ".join(raised) + (f", and {many(disagrees, 'disagreement')}." if disagrees else ".")


def _challenges(run) -> dict[str, Any]:
    at = ("deliberation", "challenges", "Challenges")
    if none := _needs_debate(run, at):
        return none
    m, rows = run.m["challenges"], []
    late, contests = unanswered(run), contested(run)
    for t in run.turns:
        if not t["contributed"]:
            continue
        who = run.turn(t["figure_id"], t["round"])
        for s in t.get("stances") or []:
            against = s["relation"] == "disagrees"
            did = say(STANCE_WORDS, s["relation"]).format(to=run.name(s["to"]))
            rows.append(_tr(who, {"text": did, "under": None if against else f"“{run.words(s['quote'])}”"},
                            mark=GLANCE if against else None, note=f"“{run.words(s['quote'])}”" if against else None))
        for kind, did, objects in (("challenge", "Challenged", t.get("challenges") or []),
                                   ("question", "Asked", [t["question"]] if t.get("question") else [])):
            for x in objects:
                words = run.words(x["claim"] if kind == "challenge" else x["text"])
                missed = any(k == kind and u is t and to == x["to"] for k, u, to in late)
                rows.append(_tr(who, {"text": f"{did} {run.name(x['to'])}", "under": f"“{run.words(x['quote'])}”"},
                                mark=GLANCE, note=words + (f" {run.name(x['to'])} had no turn left to reply."
                                                           if missed else "")))
    finding = told(run, contests)
    n = m["challenges"] + m["questions"] + m["disagrees"]
    return _row(*at, finding, value=str(n) if n else "None",
                items=[{"title": _late(run, *x), "mark": GLANCE, "read": None, "about": [],
                        "parts": [{"title": _late(run, *x), "kind": "quotes", "lines": [
                            run.words(o["claim"] if x[0] == "challenge" else o["text"])
                            for o in (x[1]["challenges"] if x[0] == "challenge" else [x[1]["question"]])
                            if o["to"] == x[2]]}]} for x in late],
                read=None if n else "This isn’t proof that they agree. It may be politeness, or the way we "
                                    "prompt them.",
                tables=[_table(every(len(rows), "exchange"), ["Figure", "What they did", "What to know"],
                               rows, wide=True)] if rows else [],
                how="Code counts the challenges, the questions and the disagreements each figure declares "
                    "after round 1. Nothing here is coloured.")


def _moved(t) -> str:
    done = [say(DECLARED_WORDS, d) for d in t.get("declarations") or []]
    if t.get("withdrawals"):
        done.append("took back earlier words")
    return capital(listed(done)) + "." if done else "It declared nothing."


def moved_words(movers: list[str], took: int) -> str:
    """Who said that their position moved, of the `took` figures that had a turn after round 1."""
    if not movers:
        return "nobody moved"
    if 1 < len(movers) == took:
        return {2: "both", 3: "all three", 4: "all four"}.get(took, f"all {took}") + " moved"
    return f"{listed(movers)} moved"


def _stop_votes(run) -> dict[str, Any]:
    at = ("deliberation", "stop_votes", "Stop votes")
    if none := _needs_debate(run, at):
        return none
    m, rows, later, gone = run.m["stop_votes"], [], [], set()
    votes = {(r["round"], f): v for r in run.rounds for f, v in ((r["stop"] or {}).get("votes") or {}).items()}
    for t in run.turns:
        if t["round"] == 1:
            gone |= set() if t["contributed"] else {t["figure_id"]}
            continue
        vote = votes.get((t["round"], t["figure_id"]), "—") if t["contributed"] else "failed"
        later.append((t["figure_id"], vote))
        mark = LOOK if vote == "failed" else GLANCE if vote in ("movement", "other") else None
        note = ("The turn failed, so there was no vote." if vote == "failed" else _moved(t)
                if vote == "movement" else None if vote != "other" else
                "The declarations didn’t fit together." if t.get("declaration_notices") else
                f"It didn’t say whether the position changed. {_moved(t)}")
        rows.append(_tr(run.turn(t["figure_id"], t["round"]), say(VOTE_WORDS, vote), mark=mark, note=note))
    # Every round after the first, and each figure's own word for it: code checks no change of mind.
    movers = list(dict.fromkeys(run.name(f) for f, v in later if v == "movement"))
    unclear, lost = (sum(v == k for _, v in later) for k in ("other", "failed"))
    finding = f"By their own account, {moved_words(movers, len({f for f, _ in later}))}"
    if unclear:
        finding += f", and {many(unclear, 'vote was', 'votes were')} unclear"
    if lost:
        finding += f", and {many(lost, 'turn')} failed"
    items = [{"title": r["cells"][0], "mark": LOOK, "read": None, "about": [],
              "parts": [{"title": r["cells"][0], "kind": "text", "lines": [r["note"]]}]}
             for r in rows if r["mark"] == LOOK]
    return _row(*at, finding + ".", value=m["display"], items=items,
                read="It can’t tell you whether they’d really stopped thinking, only that they said so.",
                tables=[_table(every(len(rows), "vote"), ["Figure", "Vote", "What moved"], rows)],
                how="Each figure says at the end of a turn whether its position changed, and code reads that as "
                    "a vote. The share is the turns that said nothing had changed at all.")


def alike_words(change: float) -> tuple[str, bool]:
    """(how the wording moved, whether that is "much")."""
    if abs(change) < HARDLY:
        return "hardly changed", False
    much = abs(change) > SLIGHTLY
    return (f"grew {'much' if much else 'slightly'} {'more' if change > 0 else 'less'} alike", much)


def _independence(run) -> dict[str, Any]:
    at, gap = ("deliberation", "independence", "Independence"), run.found["wording"]
    if gap is None:
        return _needs_debate(run, at) or _row(*at, "The wording wasn’t compared in this run.",
                                              value="Not measured")
    first, last = gap["first"], gap["last"]

    def number(s, key):
        return "Not measured" if s is None or s.get(key) is None else f"{s[key]:.3f}"

    def phrase(s):
        if not s or not s["phrase"]:
            return "None"
        words = re.sub(r"\bi\b", "I", s["phrase"])  # the comparison lowers every word
        n, size = s["phrase_figures"], len(run.facts["cast"])
        return f"“{words}”, {f'all {n}' if n == size else f'{n} of {size}'}"
    much = False
    if last is None:
        finding, headline = (ALONE if run.alone else "There was no later round to compare."), None
        heads = ["Measure", "Their answers" if run.alone else "Round 1", ""]
        value = number(first, "gap")
    else:
        heads = ["Measure", "Round 1", f"Round {last['round']}" if last["round"] else "The last round"]
        value = f"{number(first, 'gap')} → {number(last, 'gap')}"
        if first is None or first["gap"] is None or last["gap"] is None:
            finding, headline = "The wording couldn’t be compared.", None
        else:
            words, much = alike_words(last["gap"] - first["gap"])
            finding, headline = f"Wording {words}.", f"The figures’ wording {words}."

    def line(label, draw, mark=None):
        row = _tr(label, draw(first), "" if last is None else draw(last), mark=mark)
        return {**row, "note": row["cells"][2] if mark else None}
    rows = [line("How alike their answers are", lambda s: number(s, "answers")),
            line("How alike their own books are", lambda s: number(s, "books")),
            line("The gap between the two", lambda s: number(s, "gap"), GLANCE if much else None),
            line("Most shared phrase", phrase)]
    return _row(*at, finding, headline, value=value, much=much,
                read="There’s no line for “too much” yet. Some of it is our own doing, because all four share "
                     "one prompt.", tables=[_table("The numbers", heads, rows)],
                how="Code compares three-word phrases. 0 means nothing in common. Nothing here is coloured.")


def _steering(run) -> dict[str, Any]:
    at, score = ("deliberation", "steering", "Steering"), run.found["stood"] or run.found["provisional"]
    m = run.m["steering"]
    if not score:
        return _row(*at, f"The question wasn’t scored, because {run.why()}.", value="None")
    total, debate = score["governing_total"], score["topology"] == "token_ring"
    own = OWN_RUNS.get(run.facts["topology"])
    if own and run.turns:  # P12-A_01b: the Host's score called for a debate; this run held none
        return _row(*at, f"Scored {total} of 10, which calls for a debate, but {own}.",
                    f"The Host scored the question {total} of 10, which calls for a debate, but {own}.",
                    value="Alone", read="It shows how the Host read the question, not whether it read it well.")
    if not run.turns:
        finding = f"Scored {total} of 10, which calls for {'a debate' if debate else 'separate answers'}."
        headline = f"The Host scored the question {total} of 10, which calls for " \
                   f"{'a debate' if debate else 'separate answers'}."
    else:
        finding = f"Scored {total} of 10, so {'they debated' if debate else 'each answered alone'}."
        headline = f"The Host scored the question {total} of 10, so " \
                   f"{'the four debated' if debate else 'each figure answered alone'}."
    rows = [_tr(say(DIMENSION_WORDS, d["dimension"]), f"{d['points']} of 2", run.words(d["rationale"]) or "")
            for d in run.found["dimensions"]]
    return _row(*at, finding, headline, value="Debate" if debate else "Alone",
                read="It shows how the Host read the question, not whether it read it well.",
                tables=[_table(every(len(rows), "score"), ["What it scored", "Score", "The Host’s reason"],
                               rows, wide=True)] if rows else [],
                how="The Host gives five scores of 0 to 2. Code adds them up, and "
                    f"{m.get('threshold', 5)} or more means a debate.")


# ---------------------------------------------------------------- the run

def _cost(run) -> dict[str, Any]:
    m = run.m["cost"]
    parts = [p for p in m["parts"] if p["usd"]]
    total = m["value"]

    def label(p):
        if p["seat"] != "figures" or not p["rounds"]:
            return say(SEAT_WORDS, p["seat"])
        rounds = [str(r) for r in p["rounds"]]
        return f"round{'s' if len(rounds) > 1 else ''} {listed(rounds)}"
    top = max(parts, key=lambda p: p["usd"], default=None)
    where = "" if top is None or len(parts) < 2 else (
        f" {'Most of it' if top['usd'] > total / 2 else 'The biggest part'} went on {label(top)}.")
    money = cents(total) if total else "nothing"
    rows = []
    for p in parts:
        levels = [LEVELS.get(x, x) for x in p["models"]] if p["seat"] == "figures" else []
        rows.append(_tr(capital(label(p).removeprefix("the ")), capital(cents(p["usd"])),
                        listed(say(LEVEL_NOTES, x) for x in levels)))
    searches = sum(len(p["searches"]) for p in run.found["research"])
    web = run.found["search_usd"]
    return _row("run", "cost", "Cost", f"{capital(money)}.{where}", f"It cost {money}.{where}",
                value=f"${total:.2f}", colour=m["colour"],
                tables=[_table("Where it went", ["Part", "Cost", "Note"], rows)] if rows else [],
                how="From the usage each model call reports. Up to 20 cents is green, up to 30 is amber, and "
                    "more is red." + (f" The {many(searches, 'web search', 'web searches')}, about {cents(web)} "
                                      f"more, {'isn’t' if searches == 1 else 'aren’t'} in it."
                                      if searches else ""))


def _time(run) -> dict[str, Any]:
    m = run.m["time"]
    parts, took = m["parts"], duration(m["value"])
    slowest = max(parts, key=lambda p: p["machine_s"], default=None)

    def label(stage):
        return say(SEAT_WORDS, stage if stage in SEAT_WORDS else stage.lower() if stage.lower() in SEAT_WORDS
                   else stage)
    slow = "" if slowest is None or len(parts) < 2 else f" {capital(label(slowest['stage']))} " \
        f"{'were' if slowest['stage'] == 'Choir' else 'was'} slowest."
    rows = [_tr(capital(label(p["stage"]).removeprefix("the ")), seconds(p["machine_s"]),
                f"Plus {seconds(p['waiting_s'])} waiting for you" if round(p["waiting_s"]) else "")
            for p in parts]
    return _row("run", "time", "Time", f"{capital(took)}.", f"It took {took}.{slow}", value=m["display"]
                .replace(" over scale", ""), tables=[_table("Where it went", ["Part", "Time", "Note"], rows)],
                how="Time spent waiting for you isn’t counted. Time is never coloured.")


def _figures(run) -> dict[str, Any]:
    m, at, ended = run.m["figures"], ("run", "figures", "Figures"), run.found["ended"]
    if "cast_size" not in m or not m["cast_size"]:
        return _missing(run, *at, "No figure spoke")
    size, n = m["cast_size"], m["value"]
    words = {2: "two", 3: "three", 4: "four"}.get(size, str(size))
    everyone = f"All {words}" if size > 1 else "The one figure"
    failures = {t["figure_id"]: t["failure"] for t in run.turns if not t["contributed"] and t["failure"]}
    rows, items, lost = [], [], []
    turns = {c["figure_id"]: r[1] for c, r in zip(run.facts["cast"], m["breakdown"]["rows"])}
    for c, r in zip(run.facts["cast"], m["breakdown"]["rows"]):
        fid, result = c["figure_id"], r[2]
        name, note = run.name(fid), many(int(turns[fid]), "turn")
        if result == "yes":
            rows.append(_tr(name, "Contributed", note))
            continue
        if result != "failed":  # it never finished a turn, and no failure of its own is recorded
            rows.append(_tr(name, "Didn’t speak", "It was stopped when the run failed."
                            if failures.get(fid) is not None else ""))
            continue
        code = (failures.get(fid) or {}).get("failure_class")
        lost.append(name)
        why = say(FIGURE_FAILURES, code) if code else "The run doesn’t say why."
        rows.append(_tr(name, "Failed", mark=LOOK, note=f"{why} {capital(note)} before that."
                        if int(turns[fid]) else why))
        items.append({"title": name, "mark": LOOK, "about": [name], "read": None,
                      "parts": [{"title": f"Why {name} failed", "kind": "text", "lines": [why]}]})
    if n == size:
        finding = f"{everyone} contributed."
        headline = f"All {words} figures contributed." if size > 1 else "The one figure contributed."
    else:
        finding = headline = (f"{n} of {size} contributed." if n or lost else f"None of the {words} spoke.") \
            + (f" {listed(lost)} failed." if lost else "")
    if ended:
        stop = "was stopped" if ended["class"] == "stopped" else "failed"
        finding = headline = (f"The run {stop} after all {words} had contributed." if n == size and size > 1
                              else f"The run {stop}. {finding}")
    sections, casts = [], run.found["casts"]
    if casts:  # P10-J: there were two fours
        which = "the alternates" if casts["asked"] == "alternates" else "the Host’s first choice"
        asked = f" You asked {which}." if casts["by_you"] else f" {capital(which)} " \
            f"{'were' if casts['asked'] == 'alternates' else 'was'} asked."
        finding, headline = finding + asked, headline + asked
        sections = [{"title": title, "lines": [f"{listed(short(c['figure_id'], c['name']) for c in four)}."]}
                    for title, four in (("The Host’s first choice", casts["first"]),
                                        ("The alternates", casts["alternates"]))]
    return _row(*at, finding, headline, value=m["display"], colour=m["colour"], items=items,
                sections=sections, read="Contributing isn’t the same as saying much. Read their turns for that.",
                tables=[_table(every(size, "figure"), ["Figure", "Result", "Note"], rows)],
                how="Code checks that every figure finished its turns. Green means all did. One that failed is "
                    "amber, and a run that failed is red.")


# ---------------------------------------------------------------- behind the report

def _limits(run) -> dict[str, Any]:
    lines = [say(STATEMENT_WORDS, s) for s in run.card["statements"]]
    if STATEMENTS["not_yet"] not in run.card["statements"]:
        lines.append(JUDGEMENT)
    if run.found["pack_unseen"]:
        lines.append(PACK_BLIND)
    if (run.document or {}).get("not_read"):
        lines.append(f"Some of the document couldn’t be read, so nobody judged it. {' '.join(run.document['not_read'])}")
    n = {2: "two", 3: "three", 4: "four"}.get(len(lines), str(len(lines)))
    return _row("behind", "limits", "What this report can’t see", f"{capital(n)} blind spots.",
                f"This report has {n} blind spots.", value="Read once", sections=[{"title": None, "facts": [
                    {"text": x, "under": None, "url": None, "mark": None, "note": None, "disputed": None}
                    for x in lines]}])


def _files(run) -> dict[str, Any]:
    rows, n = [], 0
    for key, ref in run.card["inputs"].items():
        if ref is None:
            rows.append(_tr(say(INPUT_WORDS, key), "Not given", ""))
            continue
        n += 1
        unused = str(ref.get("used") or "").startswith("not used")
        rows.append(_tr({"text": say(INPUT_WORDS, key), "under": ref["file"]}, ref["sha256"],
                        "Not used: what it read couldn’t be built again here." if unused else ""))
    return _row("behind", "files", "Files", "Which files this was built from.",
                "Built by code from the saved run, with no model call.", value=many(n, "file"),
                tables=[_table("The files and their fingerprints", ["File", "Fingerprint", "Note"], rows)],
                how=f"Each file has a fingerprint, so you can tell whether it changed since. The rules are "
                    f"version {run.card['rules_version']}.")


# ---------------------------------------------------------------- the whole

def ended_words(run) -> tuple[str, str] | None:
    """(where the run ended, why) for one that failed or was stopped, or None."""
    ended = run.found["ended"]
    if not ended:
        return None
    where = say(WHERE_WORDS, ended["stage"])
    if ended["class"] == "stopped":
        return f"This run was stopped {where}.", WHY_WORDS["stopped"]
    who = {"editor": "The Editor"}.get(ended["stage"], "The Host")
    why = say(WHY_WORDS, ended["class"]).format(who=who)
    if ended["class"] == "budget_exhausted" and ended.get("source") == "account_quota":
        why = ACCOUNT_LIMIT
    if ended["reasons"]:
        why = " ".join(say(RESEARCH_FAULT_WORDS, r) for r in ended["reasons"])
    if ended["figures"]:
        lost = [f"{run.name(f)}: {say(FIGURE_FAILURES, c)[0].lower()}{say(FIGURE_FAILURES, c)[1:]}"
                for f, c in ended["figures"].items()]
        why += f" {' '.join(lost)}"
    return f"This run failed {where}.", why


def _about(row) -> str:
    """The small line on a card: whom it is about, and what opening it shows."""
    who = list(dict.fromkeys(x for item in row["items"] for x in item["about"]))
    said = f"It’s about {listed(who)}. " if who and len(who) < 4 else ""
    return said + {"claims": "See the sentence, the passage, and what’s missing."
                   if len(row["items"]) == 1 else "See each sentence, its passages, and what’s missing.",
                   "detective": "See what was said, and why it stands out.",
                   "cost": "See where it went."}.get(row["key"], "See what happened.")


def _top(run, rows) -> dict[str, Any]:
    by = {r["key"]: r for r in rows}
    ended = ended_words(run)
    cards = [{"key": r["key"], "label": "Read with care" if r["group"] == "evidence" else "Look at this",
              "text": r["headline"], "about": _about(r)}
             for r in rows if (any(i["mark"] == LOOK for i in r["items"]) or r["colour"] in ("amber", "red"))
             and not (ended and r["key"] == "figures")]  # what ended it stands first
    lines = []
    debated = _needs_debate(run, ("", "", "")) is None
    if debated:
        late = unanswered(run)[:3]
        lines += [_late(run, *x) for x in late]
        left = contested(run)
        for kind, t, to in late:  # told once is enough
            left.remove((kind, t["figure_id"], to))
        said = told(run, left, rest=bool(late))
        agreed, built = (sum(s["relation"] == k for t in run.turns for s in t.get("stances") or [])
                         for k in ("agrees", "builds_on"))
        warm = [w for n, w in ((agreed, f"agreed {times(agreed)}"),
                               (built, f"built on each other {times(built)}")) if n]
        if by["challenges"]["read"] and warm:
            said += f" The figures {' and '.join(warm)}."
        lines += [said] if left or not late else []
        lines.append(by["stop_votes"]["finding"])
        if by["independence"].get("much"):
            lines.append(by["independence"]["headline"])
    elif run.alone and run.turns:
        lines.append(ALONE)
    elif not ended and run.facts["host_outcome"] in HOST_WORDS:
        lines.append(f"{capital(HOST_WORDS[run.facts['host_outcome']])}, so no figure spoke.")
    changed = (run.record["intervention"] or {}).get("changed")
    if changed:
        n = len(changed["fact_ids"])
        lines.append(f"{One(n, 'fact was', 'facts were')} added after round {changed['after_round']}." if n
                     else f"New facts were looked for after round {changed['after_round']}, and none was found.")
    m, rest = run.m, []
    detective = m["detective"]
    if detective["pass_status"] == "report_failed":
        rest.append("The Detective’s report failed, so nobody looked for leaks or checked the answer’s "
                    "sentences.")
    elif detective["status"] == "signal" and detective["pass_status"] == "ok":
        rest.append("The Detective found no leaks.")
    ruled = [m[k] for k in ("cost", "figures", "claims", "citations")]
    if not ended and all(x["colour"] == "green" for x in ruled) and detective["status"] == "signal" \
            and detective["pass_status"] == "ok":
        rest.append("Everything else is within its rule." if cards or rest
                    else "Everything is within its rule.")
    unchecked = bool(run.turns) and (m["claims"]["status"] == "not_assessed"
                                     or detective["status"] == "not_assessed")
    return {"title": "What to look at in this run",
            "ended": None if ended is None else {"text": ended[0], "why": ended[1], "key": ENDED_ROW.get(
                run.found["ended"]["stage"], "figures")},
            "cards": cards, "none": None if cards or ended else
            "Nothing that was checked needs care in this run." if unchecked
            else "Nothing needs care in this run.", "lines": lines[:3], "rest": " ".join(rest) or None}


def findings(card: dict[str, Any]) -> dict[str, Any]:
    run = _Run(card)
    rows = [make(run) for make in (_groundedness, _citations, _detective, _research, _challenges,
                                   _stop_votes, _independence, _steering, _cost, _time, _figures,
                                   _limits, _files)]
    for r in rows:
        r["marked"] = sum(row["mark"] is not None for t in r["tables"] for row in t["rows"])
    return {"top": _top(run, rows), "groups": [
        {"key": key, "title": title, "subtitle": sub, "rows": [r for r in rows if r["group"] == key]}
        for key, title, sub in GROUPS]}
