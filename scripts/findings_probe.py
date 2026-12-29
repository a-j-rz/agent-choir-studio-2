"""What each measure found, in words: choir.findings' acceptance tests (P10-J), offline. No model calls.

    python -m scripts.findings_probe --offline

Cases 1 to 13, 17 and 18 run on cards made here, so they run on a fresh clone; 14 to 16 read saved runs by name, and
all the live ones, and SKIP where they are absent.

     1  Groundedness: every class alone, several of one, several classes; the mark and the words of each row
     2  a failing sentence's evidence: its own reason, what each figure marked, the passages; how to read it
     3  Groundedness with nothing to score, nothing checked, sentences that could not be matched
     4  Citations: all opened, never opened, from outside, both, none
     5  the Detective: a word, a line, both, neither, its report failed, no reading; what is marked in a turn;
        requests to the Oracle in words nobody had shown: a line and a list, never a finding or a card
     6  Research: not needed, given, old, undated, added after a round, nothing found, failed; every reason
        a fact is dropped for
     7  Challenges: every mix of counts; a challenge and a question that came too late to be answered
     8  Stop votes and Independence: every vote; the wording's bands at their edges
     9  Steering, Cost, Time, Figures; a run without a debate; one the Host ended; failed; stopped
    10  the top: a card for a sentence that fails though the measure is green; the lines' order, at most
        three; "everything else is within its rule" only where it is true
    11  every code a run can hold has words, read from the modules that make the codes
    12  the ring centres: every one the code can make, short enough, "contest raised" for 1
    13  nothing from a trace is drawn as markup, in the frame or alone
    14  nine saved runs say what they should
    15  no code name and no figure's id on the page of any saved live run, and every count fits its noun
    16  the sentence that holds a word with no source, from the run's own turn
    17  "value", the ordinary verb, is a word Confucius and Sun Tzu have: it stands with the cowries, and no
        other figure gains or loses it (compiled here from the sources; no corpus is read)
    18  who moved: every round after the first, by the figures' own account, the same in the row and at the
        top; unclear votes and failed turns over the same rounds
"""

import argparse
import copy
import inspect
import json
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from typing import get_args

from choir import detective_model, ring, ring_turn, scorecard as sc
from choir.detective import STATEMENTS
from choir.findings import (ACCOUNT_LIMIT, CLASS_WORDS, DECLARED_WORDS, DIMENSION_WORDS, DROPPED_WORDS, FIGURE_FAILURES,
                            GAP_WORDS, HOST_WORDS, KIND_WORDS, PAGE_WORDS, REFUSED_WORDS,
                            RESEARCH_FAULT_WORDS, SEAT_WORDS, STANCE_WORDS, STATEMENT_WORDS, SURE_WORDS,
                            VOTE_WORDS, WHERE_WORDS, WHY_WORDS, contest_words, findings)
from core.trace import TRACES_DIR
from host.records import DIMENSIONS
from research.factpack import CLAIM_CHECKS, FORM_FAULTS, CheckedStatus
from scripts import offline_traces
from scripts.run_report import finished_runs, liveness, render
from scripts.skip import Skip, absent, check_tally, closing, tally, verdict

ROOT = Path(__file__).resolve().parent.parent
CAST = ["plato", "david_hume", "jane_austen", "karl_marx"]
NAMES = {"plato": "Plato", "david_hume": "David Hume", "jane_austen": "Jane Austen", "karl_marx": "Karl Marx"}
BIG_MAX, SMALL_MAX = 10, 16  # characters in a ring's centre: measured in the browser at every width used
NOUNS = ("sentences|passages|citations|words|lines|turns|votes|facts|searches|pages|challenges|questions|"
         "disagreements|figures|scores|files|seconds|cents|exchanges|leaks|findings")


def check(ok, what, misses) -> None:
    if not ok:
        misses.append(what)


# ---------------------------------------------------------------- a made card

def turn(fid, rnd, seat, **more):
    return {"figure_id": fid, "name": NAMES[fid], "round": rnd, "seat": seat, "contributed": True,
            "failure": None, "extrapolation": [], "declarations": ["no_material_change"] if rnd > 1 else None,
            "declaration_notices": [], "withdrawals": [], "stances": [], "challenges": [], "question": None,
            **more}


def made(**claims):
    """A good token-ring run of three rounds."""
    rounds = [{"round": r, "stop": {"votes": {f: "other" if r == 1 else "no_material_change" for f in CAST}},
               "turns": [turn(f, r, i) for i, f in enumerate(CAST[r - 1:] + CAST[:r - 1], 1)]}
              for r in (1, 2, 3)]
    usd = [{"seat": "host", "rounds": [], "models": [], "usd": 0.01},
           {"seat": "figures", "rounds": [2, 3], "models": ["gpt-6.1-terra"], "usd": 0.04}]

    def m(key, display, colour="green", status=None, **more):
        return {"key": key, "label": key, "ring": "outer", "value": more.pop("value", None),
                "display": display, "share": 0.5, "colour": colour, "status": status or colour,
                "status_word": "", "reason": None, "note": "", "rule": "", "breakdown":
                more.pop("breakdown", {"columns": [], "rows": [], "after": []}), **more}
    measures = {
        "run": [m("cost", "$0.0500", value=0.05, parts=usd),
                m("time", "5 min 30 s", "grey", "signal", value=330.0, parts=[
                    {"stage": "Host", "machine_s": 100.0, "waiting_s": 4.0},
                    {"stage": "Editor", "machine_s": 230.0, "waiting_s": 0.0}]),
                m("figures", "4 of 4", value=4, cast_size=4, breakdown={
                    "columns": [], "after": [], "rows": [[NAMES[f], "3", "yes"] for f in CAST]})],
        "evidence": [m("claims", "1 of 1", items=[item("traced")], unanchored=0, ledger_version=3),
                     m("citations", "1 of 1", cited=1, outside=0, breakdown={
                         "columns": [], "after": [], "rows": [["plato", "1", "p-1", "Republic I", "yes"]]}),
                     m("detective", "", "grey", "signal", pass_status="ok", hard_items=[], soft_items=[],
                       catch={"planted": 12, "caught": [11, 12]}, turns=[
                           {"figure_id": f, "round": 1, "seat": 1, "checked": True, "hard": [], "soft": 0,
                            "refused": [], "unused": [], "extra_opened": 0} for f in CAST])],
        "deliberation": [m("steering", "", "grey", "signal", threshold=5),
                         m("stop_votes", "8 of 8", "grey", "signal"),
                         m("challenges", "", "grey", "signal", challenges=0, questions=0, disagrees=0)]}
    card = {"rules_version": "4", "statements": [STATEMENTS["coverage"], STATEMENTS["self_limitation"]],
            "legend": [{"word": "Within its rule", "colour": "green", "status": "green"}],
            "facts": {"run_id": "made", "started_at": "2026-12-17T10:00:00Z", "topology": "token_ring",
                      "rounds": 3, "host_outcome": "framed", "status": "complete", "failure": None,
                      "question": "q", "original_question": "q", "host_answer": None,
                      "cast": [{"figure_id": f, "name": NAMES[f]} for f in CAST],
                      "answer": {"disposition": "d", "answer": "An answer.", "detail": None, "words": 2,
                                 "shortfall": None}},
            "inputs": {"run": {"file": "events.jsonl", "sha256": "0" * 64}, "detective": None},
            "record": {"host": None, "choir": {"rounds": rounds}, "editor": None, "research": None,
                       "intervention": None},
            "found": {"casts": None, "ended": None, "research": [], "research_needed": False, "search_usd": 0.0,
                      "pack_unseen": False, "provisional": None, "dimensions": [
                          {"dimension": "value_conflict", "points": 2, "rationale": "because"}],
                      "stood": {"governing_total": 7, "topology": "token_ring", "status": "final"},
                      "wording": {"first": shared(0.010), "last": {**shared(0.012), "round": 3}}},
            "clusters": [{"key": k, "title": k, "measures": v, "centre": ["1", "x"]} for k, v in measures.items()],
            "independence": m("independence", "", "grey", "signal")}
    if claims:
        measure(card, "claims").update(claims)
    return card


def shared(gap):
    return {"answers": gap, "books": 0.0, "gap": gap, "phrase": "i would not", "phrase_figures": 4, "round": 1}


def item(cls, figures=(), quote="A sentence.", reason="Its reason.", passages=(), **more):
    figures = list(figures) or (["plato"] if cls in ("traced", "declared", "unsupported") else [])
    passages = [{"figure_id": figures[0] if figures else None, **p} for p in passages]
    return {"quote": quote, "class": cls, "reason": reason, "figures": figures, "facts": [],
            "passages": passages, "own": [{"figure_id": f, "round": 3, "lines": [f"{f}'s own"]}
                                                for f in figures], **more}


def measure(card, key):
    return next(m for c in card["clusters"] for m in c["measures"] if m["key"] == key)


def row(card, key):
    return next(r for g in findings(card)["groups"] for r in g["rows"] if r["key"] == key)


def texts(x):
    """Every string in what findings() returned."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k not in ("key", "colour", "group", "url", "mark", "kind"):
                yield from texts(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from texts(v)


# ---------------------------------------------------------------- the rows

def case_1(m):
    one = {"unsupported": "One sentence isn’t in the text it points to.",
           "untraced": "One sentence wasn’t said by any figure.",
           "inconsistent": "One sentence couldn’t be checked."}
    two = {"unsupported": "2 sentences aren’t in the text they point to.",
           "untraced": "2 sentences weren’t said by any figure.",
           "inconsistent": "2 sentences couldn’t be checked."}
    for cls in ("traced", "declared", "synthesis", "debate", "pack_only", *one):
        for n, words in ((1, one), (2, two)):
            r = row(made(items=[item(cls) for _ in range(n)]), "claims")
            check(r["finding"] == words.get(cls, "Every scored sentence holds up."), f"{cls} ×{n}: {r['finding']}", m)
            check(len(r["items"]) == (n if cls in one else 0), f"{cls} ×{n}: {len(r['items'])} items", m)
            t = r["tables"][0]
            want = "look" if cls in one else "glance" if cls == "pack_only" else None
            check([x["mark"] for x in t["rows"]] == [want] * n, f"{cls}: marks {[x['mark'] for x in t['rows']]}", m)
            check(t["rows"][0]["cells"][1]["text"] == CLASS_WORDS[cls], f"{cls}: {t['rows'][0]['cells']}", m)
            check(t["title"] == ("The one sentence" if n == 1 else "All 2 sentences"), t["title"], m)
            check(r["marked"] == (n if want else 0), f"{cls}: {r['marked']} marked", m)
    both = ["plato", "david_hume"]
    r = row(made(items=[item("unsupported", both)]), "claims")
    check(r["finding"] == "One sentence isn’t in every text it points to."
          and r["tables"][0]["rows"][0]["cells"][1] == {"text": "Not in every text it points to", "under":
                                                        "Plato, Hume"}, f"two figures: {r['finding']}", m)
    r = row(made(items=[item("unsupported", both), item("unsupported", both)]), "claims")
    check(r["finding"] == "2 sentences aren’t in every text they point to.", r["finding"], m)
    for names, read in ((["plato"], "Don’t rely on this as Plato’s view."),
                        (both, "Don’t rely on this as the view of everyone it names.")):
        for n, words in ((1, "One sentence is credited to someone who didn’t say it."),
                         (2, "2 sentences are credited to someone who didn’t say them.")):
            r = row(made(items=[item("untraced", names)] * n), "claims")
            check(r["finding"] == words and r["items"][0]["read"] == read
                  and r["tables"][0]["rows"][0]["cells"][1]["text"] == "Credited to someone who didn’t say it",
                  f"untraced, naming {names}: {r['finding']} {r['tables'][0]['rows'][0]['cells']}", m)
    r = row(made(items=[item("unsupported"), item("untraced"), item("inconsistent"), item("untraced")]), "claims")
    check(r["finding"] == "4 sentences need care.", r["finding"], m)
    r = row(made(items=[item("pack_only"), item("traced")], colour="amber", status="amber"), "claims")
    check(r["finding"] == "One sentence comes from the research, not from a figure.", r["finding"], m)


def case_2(m):
    given = [item("unsupported", ["plato"], "First,", "Reason one, says david_hume.",
                  [{"passage_id": "p-1", "locator": "Republic I", "text": "The passage."}]),
             item("traced", quote="Between."),
             item("unsupported", ["plato", "david_hume"], "Second.", "Reason two.",
                  [{"passage_id": "p-2", "locator": None, "text": None}]),
             item("untraced", quote="Third.", reason="Reason three."),
             item("inconsistent", ["jane_austen"], "Fourth.", "Reason four.",
                  own=[{"figure_id": "jane_austen", "round": None, "lines": None}])]
    r = row(made(items=given), "claims")
    got = [[p["title"] for p in i["parts"]] for i in r["items"]]
    check(got == [["The answer says", "What’s wrong, in the Detective’s words",
                   "What Plato marked as interpretation in round 3", "The passage Plato pointed to"],
                  ["The answer says", "What’s wrong, in the Detective’s words",
                   "What Plato marked as interpretation in round 3",
                   "What Hume marked as interpretation in round 3", "The passage Plato and Hume pointed to"],
                  ["The answer says", "What’s wrong, in the Detective’s words"],
                  ["The answer says", "What the Detective said", "Austen’s own interpretation",
                   "The passage pointed to"]], f"the parts: {got}", m)
    said = [(i["parts"][0]["lines"], i["parts"][1]["lines"]) for i in r["items"]]
    check(said == [(["First"], ["Reason one, says Hume."]), (["Second."], ["Reason two."]),
                   (["Third."], ["Reason three."]), (["Fourth."], ["Reason four."])], f"whose reason: {said}", m)
    notes = [x["note"] for x in r["tables"][0]["rows"]]
    check(notes == ["Reason one, says Hume.", None, "Reason two.", "Reason three.", "Reason four."],
          f"the table's reasons: {notes}", m)
    reads = [i["read"] for i in r["items"]]
    check(reads == ["Take this sentence as what our Plato argued in the room, not as something Plato wrote.",
                    "Take this as what they argued in the room. Not all of them have a text behind it.",
                    "Don’t credit this to any figure.",
                    "The check itself failed here, so judge this one yourself. It counts against the score."],
          f"how to read: {reads}", m)
    check(r["items"][0]["parts"][3]["passages"] == [{"text": "The passage.", "locator": "Republic I"}]
          and "doesn’t hold" in r["items"][1]["parts"][4]["groups"][0]["passages"][0]["text"], "the passages", m)
    texts_ = [{"passage_id": f"p{n}", "figure_id": f, "locator": f"L{n}", "text": f"T{n}"}
              for n, f in enumerate(("david_hume", "plato", "david_hume", None))]
    part = row(made(items=[item("unsupported", ["plato", "david_hume"], passages=texts_)]),
               "claims")["items"][0]["parts"][4]
    check([(g["title"], [p["text"] for p in g["passages"]]) for g in part["groups"]] == [
        ("Plato, 1 passage", ["T1"]), ("Hume, 2 passages", ["T0", "T2"]), ("No figure recorded, 1 passage", ["T3"])],
        f"whose passages: {part}", m)
    part = row(made(items=[item("unsupported", ["plato"], passages=texts_[1:2])]), "claims")["items"][0]["parts"][3]
    check(part["kind"] == "passages", "one passage of one figure folds", m)
    for own, want in (([], "Nothing."), (None, "The run doesn’t hold this turn.")):
        got = row(made(items=[item("unsupported", own=[{"figure_id": "plato", "round": 2, "lines": own}])]),
                  "claims")["items"][0]["parts"][2]["lines"]
        check(got == [want], f"{own}: {got}", m)


def case_3(m):
    for n, want in ((0, None), (1, "1 more wasn’t counted, because its wording couldn’t be matched to the answer."),
                    (3, "3 more weren’t counted, because their wording couldn’t be matched to the answer.")):
        check(row(made(unanchored=n), "claims")["line"] == want, f"{n} unmatched", m)
    r = row(made(items=[item("debate")], status="not_assessed", colour="grey"), "claims")
    check((r["finding"], r["value"]) == ("No sentence here is one to score.", "Not scored"), r["finding"], m)
    for status, want in (("report_failed", "The Detective’s report failed, so no sentence was checked."),
                         ("failed", "The Detective’s reading failed, so no sentence was checked."),
                         ("invalid", "The Detective’s reading couldn’t be used, so no sentence was checked."),
                         ("not_run", "The Detective didn’t read this run, so no sentence was checked.")):
        card = made(items=[])
        measure(card, "detective")["pass_status"] = status
        check(row(card, "claims")["finding"] == want, f"{status}: {row(card, 'claims')['finding']}", m)


def case_4(m):
    yes, no, out = (["plato", "1", f"p-{x}", "Republic I", x] for x in ("yes", "no", "outside the corpus"))
    for rows, outside, want, items in (
            ([yes], 0, "Every passage cited was opened first.", 0),
            ([yes, no], 0, "One passage was cited and never opened.", 1),
            ([no, [*no[:2], "p-4", "x", "no"]], 0, "2 passages were cited and never opened.", 2),
            ([out], 1, "One passage came from outside a figure’s own texts.", 1),
            ([no, out], 1, "2 citations need care.", 2), ([], 0, "No figure cited a passage.", 0)):
        card = made()
        measure(card, "citations").update(breakdown={"rows": rows}, outside=outside, cited=len(rows))
        r = row(card, "citations")
        check((r["finding"], len(r["items"])) == (want, items), f"{r['finding']}, {len(r['items'])} items", m)
        check(not rows or r["read"] == "This can’t tell you whether a passage supports the claim. Groundedness "
              "does that.", "how to read it", m)


def case_5(m):
    hard = {"figure_id": "plato", "round": 2, "surface": "value", "lineages": ["x"], "sentence": "I value it."}
    soft = {"figure_id": "david_hume", "round": 3, "quote": "Some words", "kind": "own_biography",
            "confidence": "medium", "reason": "Because of plato."}
    for h, s, want in (([], [], "No leaks found."),
                       ([hard], [], "One word has no source we can find: “value”."),
                       ([hard, hard], [], "One word has no source we can find: “value”."),
                       ([hard, {**hard, "surface": "dual use"}], [], "2 words have no source we can find."),
                       ([], [soft], "One line may be a leak."), ([], [soft, soft], "2 lines may be leaks."),
                       ([hard], [soft], "2 things here may be leaks.")):
        card = made()
        measure(card, "detective").update(hard_items=h, soft_items=s)
        r = row(card, "detective")
        check(r["finding"] == want and len(r["items"]) == len(h) + len(s), f"{want}: {r['finding']}", m)
        check(bool(r["sections"]) == (not h and not s), f"{want}: how good it is", m)
    card = made()
    measure(card, "detective").update(hard_items=[hard], soft_items=[soft])
    word, line = row(card, "detective")["items"]
    check(word["title"] == "“value”, said by Plato in round 2" and word["parts"][0]["lines"] == ["I value it."]
          and word["parts"][1]["lines"] == ["We checked everything Plato was given before this. None of it has the "
                                            "word."]
          and word["read"] == "Code matched the word, not its meaning. Read the sentence before you believe it.",
          f"a word: {word}", m)
    check([p["lines"] for p in line["parts"]] == [["Some words"], ["Knowing about the figure’s own later life."],
                                                  ["Fairly sure."], ["Because of Plato."]], f"a line: {line}", m)
    for rate, want in (({"planted": 12, "caught": [11]}, "had it read them. It caught 11."),
                       ({"planted": 12, "caught": [11, 12]}, "had it read them twice. It caught 11, then 12."),
                       (None, "We haven’t tested how many leaks")):
        card = made()
        measure(card, "detective")["catch"] = rate
        check(want in row(card, "detective")["sections"][1]["lines"][0], f"the catch line for {rate}", m)
    card = made()
    d = measure(card, "detective")
    d["turns"][0].update(extra_opened=21)
    d["turns"][1].update(refused=["a whole question"])
    d["turns"][2].update(unused=["a bank"])
    d["turns"][3].update(checked=False)
    r = row(card, "detective")
    check([x["mark"] for x in r["tables"][0]["rows"]] == [None, "glance", "glance", None],
          f"marks in the turns: {[x['mark'] for x in r['tables'][0]['rows']]}", m)
    check(r["line"].startswith("21 passages were opened"), r["line"], m)
    d["turns"][0].update(extra_opened=1)
    check(row(card, "detective")["line"].startswith("1 passage was opened"), "one passage", m)
    for status, colour, want in (("report_failed", "not_assessed", "The Detective’s report failed. Nothing was checked."),
                                 ("not_run", "not_assessed", "The Detective didn’t read this run."),
                                 ("not_run", "signal", "No modern word without a source. Nobody checked for ideas.")):
        card = made()
        measure(card, "detective").update(pass_status=status, status=colour)
        check(row(card, "detective")["finding"] == want, f"{status}: {row(card, 'detective')['finding']}", m)
    asked = {"figure": "plato", "round": 2, "number": 1, "concept": "Employer visa", "class": "partly",
             "missing": ["visa"], "carried": []}
    used = {**asked, "figure": "david_hume", "round": 1, "class": "unnamed", "missing": ["Employer", "visa"],
            "carried": [{"surface": "visa", "round": 1}, {"surface": "employer", "round": 1}, {"surface": "visa", "round": 3}]}
    for requests, count in (([asked], "1 request"), ([asked, used], "2 requests")):
        plain, card = made(), made()
        card["record"]["oracle_unshown"] = requests
        a, b = row(plain, "detective"), row(card, "detective")
        extra = b["sections"][len(a["sections"]):]
        check({**b, "sections": b["sections"][:len(a["sections"])]} == a and findings(card)["top"] == findings(plain)["top"],
              "the requests change the row, its marks or the top", m)
        check(extra[0]["lines"] == [f"{count} to the Oracle used words nobody had shown the figure. The Oracle’s answer "
                                    "makes them count as supplied, so check whose idea it was."]
              and extra[-1]["lines"] == ["Matched by words, so a thing asked about in other words can appear here too."],
              f"{extra}", m)
        lines = [(f["text"], f["under"]) for f in extra[1]["facts"]]
        check(lines == [("Plato, round 2: “Employer visa”", "Nobody had shown it: “visa”."),
                        ("Hume, round 1: “Employer visa”", "Nobody had shown it: “Employer, visa”. It then used “visa” and "
                         "“employer” in round 1, with no other source. It then used “visa” in round 3, with no other "
                         "source.")][:len(requests)], f"{lines}", m)


def fact(when="2026-01-05", **more):
    return {"claim": "A fact.", "url": "https://www.example.org/a", "date": when, "contestation": None,
            "extract_words": 20, **more}


def research(accepted=(), rejected=(), stage="pre_panel", status="found"):
    return {"stage": stage, "searches": [{"id": "Q1", "query": "a search", "results": 10}], "refused": [],
            "usd": 0.016, "pages": [{"url": "https://www.example.org/a", "title": None, "status": "ok"}],
            "gaps": [{"text": "what was asked", "status": status, "accepted": list(accepted),
                      "rejected": list(rejected)}]}


def researched(*passes, iv=None, failure=None):
    card = made()
    card["found"].update(research=list(passes), research_needed=True)
    card["record"]["research"] = {"failure": failure, "score_change": None}
    card["record"]["intervention"] = iv
    return card


def case_6(m):
    check(row(made(), "research")["finding"] == "Not needed for this question.", "not needed", m)
    for facts, want in (([fact()], "The figures got 1 fact."), ([fact(), fact()], "The figures got 2 facts."),
                        ([fact("2005-01-10"), fact()], "The figures got 2 facts. One of them is from 2005."),
                        ([fact("2005")], "The figures got 1 fact. It’s from 2005."),
                        ([fact(None)], "The figures got 1 fact. It has no date we can read."),
                        ([fact(None), fact()], "The figures got 2 facts. One of them has no date we can read."),
                        ([fact(None), fact("2005")], "The figures got 2 facts. 2 of them are old or have no date we "
                                                     "can read."),
                        ([], "The Researcher found no fact to give.")):
        check(row(researched(research(facts)), "research")["finding"] == want,
              f"{want}: {row(researched(research(facts)), 'research')['finding']}", m)
    # The run is of 17 December 2026: old is more than five years before it.
    for when, old in (("2020-12-16", True), ("2021-12-16", True), ("2021-12-17", False), ("2021-12", False),
                      ("2021-11", True), ("2021", False), ("2020", True), (None, True), ("last spring", True)):
        r = row(researched(research([fact(when)])), "research")
        check((r["tables"][0]["rows"][0]["mark"] == "glance") == old
              and (r["sections"][0]["facts"][0]["mark"] == "glance") == old, f"{when}: old is {not old}", m)
    r = row(researched(research([fact("2005-01-10")])), "research")
    check(r["tables"][0]["rows"][0]["note"] == "The source is from January 2005, more than 21 years before this run."
          and r["sections"][0]["facts"][0]["under"] == "example.org, January 2005", "an old one's words", m)
    for reason in (*CLAIM_CHECKS, *FORM_FAULTS):
        words = row(researched(research([fact()], [fact(reasons=[reason], extract_words=67)])),
                    "research")["tables"][0]["rows"][1]
        check(words["mark"] == "glance" and reason not in words["note"] and words["note"].endswith("."),
              f"dropped for {reason}: {words}", m)
    for n, want in ((67, "The quote backing it ran to 67 words. The limit is 60."),
                    (1, "The quote backing it ran to 1 word. The least is 8.")):
        got = row(researched(research([], [fact(reasons=["extract_length"], extract_words=n)],
                                      status="claims_rejected")), "research")
        check(got["tables"][0]["rows"][0]["note"] == want, f"{n} words: {got['tables'][0]['rows'][0]['note']}", m)
    changed = {"after_round": 1, "reason": "A fact is missing.", "fact_ids": ["F4"], "view_text": ""}
    later = research([fact()], stage="intervention")
    for passes, iv, want in (
            ((research([fact()]), later), {"changed": changed}, "The figures got 1 fact, and 1 more after round 1."),
            ((later,), {"changed": changed}, "The figures got 1 fact after round 1."),
            ((research([], stage="intervention"),), {"failed": {"round": 1}},
             "More facts were looked for during the debate, and none came of it.")):
        r = row(researched(*passes, iv=iv), "research")
        check(r["finding"] == want, f"{want}: {r['finding']}", m)
    check("The Host’s reason: A fact is missing." in list(texts(row(researched(later, iv={"changed": changed}),
                                                                    "research"))), "why it was added", m)
    r = row(researched(research(status=None), failure={"reasons": ["claims_on_unfound"]}), "research")
    check(r["finding"] == "The Researcher’s work couldn’t be used, so the run ended.", r["finding"], m)
    for a, b, want in ((5, 6, "The Host’s score went from 5 to 6. It was heading for a debate either way."),
                       (5, 5, "No. The Host’s score stayed at 5. It was heading for a debate either way."),
                       (4, 6, "The Host’s score went from 4 to 6. That turned separate answers into a debate.")):
        card = researched(research([fact()]))
        card["found"].update(provisional={"governing_total": a, "topology": "token_ring" if a > 4 else "hub_and_spoke"},
                             stood={"governing_total": b, "topology": "token_ring", "status": "final"})
        check(want in list(texts(row(card, "research"))), f"the score {a} to {b}", m)
    card["found"]["stood"]["status"] = "provisional"
    check(not any("The Host’s score" in x for x in texts(row(card, "research"))), "a score that was never given", m)


def stance(to, relation):
    return {"to": to, "relation": relation, "quote": "some words"}


def case_7(m):
    for counts, want in (((0, 0, 0), "Nobody challenged anybody."), ((1, 0, 0), "1 challenge."),
                         ((1, 1, 3), "1 challenge and 1 question, and 3 disagreements."),
                         ((2, 0, 1), "2 challenges, and 1 disagreement."), ((0, 2, 0), "2 questions."),
                         ((0, 0, 1), "1 disagreement, but no challenge and no question.")):
        check(contest_words(*counts) == want, f"{counts}: {contest_words(*counts)}", m)
    card = made()
    second, third = (card["record"]["choir"]["rounds"][n]["turns"] for n in (1, 2))
    second[0].update(stances=[stance("plato", "agrees"), stance("plato", "builds_on"), stance("plato", "disagrees")],
                     challenges=[{"to": "plato", "claim": "An early claim", "quote": "some words"}])
    third[3].update(challenges=[{"to": third[0]["figure_id"], "claim": "A late claim", "quote": "some words"}],
                    question={"to": third[1]["figure_id"], "text": "A late question?", "quote": "some words"})
    measure(card, "challenges").update(challenges=2, questions=1, disagrees=1)
    for acts, want in (
            ([(0, "question", 1), (0, "disagrees", 1)], "Hume asked Austen a question, and disagreed with Austen."),
            ([(0, "disagrees", 1), (1, "disagrees", 0)], "Hume and Austen disagreed with each other."),
            ([(0, "challenge", 1)], "Hume challenged Austen."),
            ([(0, "challenge", 1), (0, "challenge", 1)], "Hume challenged Austen twice."),
            ([(0, "disagrees", 1), (1, "disagrees", 0), (2, "question", 0)],
             "Hume and Austen disagreed with each other. Marx asked Hume a question."),
            ([(0, "disagrees", 1), (1, "disagrees", 0), (2, "question", 0), (3, "challenge", 0)],
             "1 challenge and 1 question, and 2 disagreements.")):
        few = made()
        said = few["record"]["choir"]["rounds"][1]["turns"]
        for who, act, whom in acts:
            to = said[whom]["figure_id"]
            if act == "disagrees":
                said[who]["stances"] = [*said[who]["stances"], stance(to, act)]
            elif act == "question":
                said[who]["question"] = {"to": to, "text": "t", "quote": "q"}
            else:
                said[who]["challenges"] = [*said[who]["challenges"], {"to": to, "claim": "c", "quote": "q"}]
        check(row(few, "challenges")["finding"] == want and findings(few)["top"]["lines"][0] == want,
              f"{want}: {row(few, 'challenges')['finding']}", m)
    r = row(card, "challenges")
    a, b, c = (findings(card) and {"plato": "Plato", "david_hume": "Hume", "jane_austen": "Austen",
                                   "karl_marx": "Marx"}[t["figure_id"]] for t in (third[3], third[0], third[1]))
    check([i["title"] for i in r["items"]] == [
        f"{a} challenged {b} after {b}’s last turn, so {b} had no chance to reply.",
        f"{a} asked {c} a question after {c}’s last turn, so {c} had no chance to reply."],
        f"too late: {[i['title'] for i in r['items']]}", m)
    check([x["mark"] for x in r["tables"][0]["rows"]] == [None, None] + ["glance"] * 4 and r["read"] is None,
          f"marks: {[x['mark'] for x in r['tables'][0]['rows']]}", m)
    check(all(i["mark"] == "glance" for i in r["items"]) and not any(
        x["key"] == "challenges" for x in findings(card)["top"]["cards"]), "it is a card", m)
    check("politeness" in row(made(), "challenges")["read"], "how to read none", m)


NOBODY = "By their own account, nobody moved"


def voted(*votes, gone=()):
    """A made run with these votes: (round, figure, vote). `gone` failed in round 1 and had no later turn."""
    card = made()
    rounds = card["record"]["choir"]["rounds"]
    for r in rounds[1:]:
        r["turns"] = [t for t in r["turns"] if t["figure_id"] not in gone]
    for rnd, fid, vote in [*votes, *((1, f, "failed") for f in gone)]:
        r = rounds[rnd - 1]
        i = next(i for i, t in enumerate(r["turns"]) if t["figure_id"] == fid)
        r["stop"]["votes"][fid] = vote
        if vote == "failed":
            r["turns"][i] = {"figure_id": fid, "name": NAMES[fid], "round": rnd, "seat": i + 1,
                             "contributed": False, "failure": {}}
    return card


def case_18(m):
    hume, austen, marx, plato = "david_hume", "jane_austen", "karl_marx", "plato"
    move = "movement"
    for label, card, want in (
            ("round 2 only", voted((2, marx, move)), "By their own account, Marx moved."),
            ("round 3 only", voted((3, marx, move)), "By their own account, Marx moved."),
            ("twice, told once", voted((2, marx, move), (3, marx, move)), "By their own account, Marx moved."),
            ("two, in different rounds", voted((2, hume, move), (3, marx, move)),
             "By their own account, Hume and Marx moved."),
            ("all four in round 2, one again", voted(*((2, f, move) for f in CAST), (3, marx, move)),
             "By their own account, all four moved."),
            ("all four over two rounds", voted((2, hume, move), (2, austen, move), (3, marx, move), (3, plato, move)),
             "By their own account, all four moved."),
            ("three of four", voted((2, hume, move), (2, austen, move), (2, marx, move)),
             "By their own account, Hume, Austen and Marx moved."),
            ("all who were left", voted((2, hume, move), (2, austen, move), (2, marx, move), gone=[plato]),
             "By their own account, all three moved."),
            ("both who were left", voted((2, hume, move), (3, austen, move), gone=[plato, marx]),
             "By their own account, both moved."),
            ("the one who was left", voted((2, hume, move), gone=[plato, marx, austen]),
             "By their own account, Hume moved."),
            ("a turn failed in round 2", voted((2, plato, "failed")), f"{NOBODY}, and 1 turn failed."),
            ("unclear in round 2, failed in round 3", voted((2, plato, "other"), (3, hume, "failed"), (2, marx, move)),
             "By their own account, Marx moved, and 1 vote was unclear, and 1 turn failed."),
            ("nobody", voted(), f"{NOBODY}.")):
        r, top = row(card, "stop_votes"), findings(card)["top"]["lines"]
        check(r["finding"] == want, f"{label}: {r['finding']}", m)
        check(want in top, f"{label}, at the top: {top}", m)
    r = row(voted((2, marx, move)), "stop_votes")
    check((r["value"], r["colour"], len(r["tables"][0]["rows"])) == ("8 of 8", "grey", 8), "the rest of the row", m)


def case_8(m):
    card = made()
    last = card["record"]["choir"]["rounds"][2]
    for vote, want, mark in (("no_material_change", f"{NOBODY}.", None),
                             ("unchanged_with_new_material", f"{NOBODY}.", None),
                             ("movement", "By their own account, {} moved.", "glance"),
                             ("other", f"{NOBODY}, and 1 vote was unclear.", "glance"),
                             ("failed", f"{NOBODY}, and 1 turn failed.", "look")):
        one = copy.deepcopy(card)
        t = one["record"]["choir"]["rounds"][2]
        fid = t["turns"][0]["figure_id"]
        t["stop"]["votes"][fid] = vote
        if vote == "failed":
            t["turns"][0] = {"figure_id": fid, "name": NAMES[fid], "round": 3, "seat": 1, "contributed": False,
                             "failure": {}}
        if vote == "movement":
            t["turns"][0]["declarations"] = ["refined_position", "new_evidence"]
        r = row(one, "stop_votes")
        shown = r["tables"][0]["rows"][4]
        check(r["finding"] == want.format(NAMES[fid].split()[-1]) and shown["mark"] == mark
              and shown["cells"][1] == VOTE_WORDS[vote], f"{vote}: {r['finding']} {shown}", m)
        if vote == "movement":
            check(shown["note"] == "Refined the position and brought new evidence.", shown["note"], m)
        check(any(c["key"] == "stop_votes" for c in findings(one)["top"]["cards"]) == (vote == "failed"),
              f"{vote}: a card", m)
    last["turns"][0]["declaration_notices"] = [{}]
    last["stop"]["votes"][last["turns"][0]["figure_id"]] = "other"
    check(row(card, "stop_votes")["tables"][0]["rows"][4]["note"] == "The declarations didn’t fit together.",
          "declarations that clash", m)
    for change, want, much in ((0.0009, "hardly changed", False), (0.002, "grew slightly more alike", False),
                               (0.05, "grew slightly more alike", False), (0.051, "grew much more alike", True),
                               (-0.002, "grew slightly less alike", False), (-0.06, "grew much less alike", True)):
        card = made()
        card["found"]["wording"] = {"first": shared(0.0), "last": {**shared(change), "round": 3}}
        r, top = row(card, "independence"), findings(card)["top"]["lines"]
        check(r["finding"] == f"Wording {want}." and (r["marked"] == 1) == much, f"{change}: {r['finding']}", m)
        check((f"The figures’ wording {want}." in top) == much, f"{change} at the top: {top}", m)
        check(r["colour"] == "grey", "a colour for wording", m)
    check("“I would not”, all 4" in list(texts(r)), "the phrase most shared", m)


def alone():
    card = made()
    card["facts"]["topology"] = "hub_and_spoke"
    card["record"]["choir"] = {"contributions": [turn(f, None, None) if False else {**turn(f, 1, None), "round": None}
                                                 for f in CAST]}
    card["found"]["wording"]["last"] = None
    card["found"]["stood"] = {"governing_total": 3, "topology": "hub_and_spoke", "status": "final"}
    for key in ("challenges", "stop_votes"):
        measure(card, key)["status"] = "not_in_topology"
    return card


def nothing(outcome=None, ended=None):
    """A run that ended before any figure spoke."""
    card = made(items=[])
    card["facts"].update(topology=None, host_outcome=outcome, answer=None, cast=[],
                         status="complete" if ended is None else "failed")
    card["record"]["choir"] = None
    card["found"].update(ended=ended, stood=None, wording=None, research_needed=None)
    for key in ("claims", "citations", "detective", "figures", "steering", "stop_votes", "challenges"):
        x = measure(card, key)
        for k in ("cited", "cast_size"):
            x.pop(k, None)
        x.update(status="not_assessed", colour="grey", **({"pass_status": "not_run"} if key == "detective" else {}))
    return card


def case_9(m):
    def scored(total, status):  # the Host's two events of one scoring
        unit = {d: {"score": 0, "rationale": status} for d in DIMENSIONS}
        return [{"type": "host_classification", "payload": {"classification": {"units": [unit]}}},
                {"type": "host_scoring", "payload": {"governing_total": total, "governing_unit": 0, "rule": "r",
                                                     "topology": "token_ring", "score_status": status}}]
    stood = sc.measure_steering([*scored(5, "provisional"), *scored(6, "final")])
    check((stood["value"], stood["share"]) == (6, 0.6) and all(
        r[2] == "final" for r in stood["breakdown"]["rows"]), f"the score that stood: {stood['display']}", m)
    card = made()
    check(row(card, "steering")["finding"] == "Scored 7 of 10, so they debated.", "steering", m)
    check(row(card, "cost")["headline"] == "It cost 5 cents. Most of it went on rounds 2 and 3.",
          row(card, "cost")["headline"], m)
    measure(card, "cost")["parts"] += [{"seat": "editor", "rounds": [], "models": [], "usd": 0.04}]
    measure(card, "cost")["value"] = 0.09
    check("The biggest part went on rounds 2 and 3." in row(card, "cost")["headline"], "no part over half", m)
    check(row(card, "time")["headline"] == "It took 5 and a half minutes. The Editor was slowest.",
          row(card, "time")["headline"], m)
    check(row(card, "figures")["headline"] == "All four figures contributed.", "figures", m)
    measure(card, "figures").update(value=3, colour="amber", status="amber")
    measure(card, "figures")["breakdown"]["rows"][1] = ["David Hume", "1", "failed"]
    card["record"]["choir"]["rounds"][1]["turns"][0] = {
        "figure_id": "david_hume", "name": "David Hume", "round": 2, "seat": 1, "contributed": False,
        "failure": {"failure_class": "tool_error", "error": "SECRET"}}
    r = row(card, "figures")
    check(r["finding"] == "3 of 4 contributed. Hume failed." and r["items"][0]["mark"] == "look"
          and not any("SECRET" in x for x in texts(findings(card))), f"one failed: {r['finding']}", m)
    for asked, by_you, want in (("alternates", True, "You asked the alternates."),
                                ("first", True, "You asked the Host’s first choice."),
                                ("first", False, "The Host’s first choice was asked.")):
        card = made()
        card["found"]["casts"] = {"asked": asked, "by_you": by_you, "first": [
            {"figure_id": "sun_tzu", "name": "Sun Tzu"}], "alternates": card["facts"]["cast"]}
        r = row(card, "figures")
        check(r["finding"] == f"All four contributed. {want}" and r["sections"][0]["lines"] == ["Sun Tzu."],
              f"two casts: {r['finding']}", m)
    card = alone()
    for key in ("challenges", "stop_votes", "independence"):
        check(row(card, key)["finding"] == "Each figure answered alone, so there was no debate.",
              f"alone, {key}: {row(card, key)['finding']}", m)
    check(row(card, "steering")["finding"] == "Scored 3 of 10, so each answered alone.", "alone, steering", m)
    for outcome, words in HOST_WORDS.items():
        card = nothing(outcome)
        for key in ("claims", "citations", "detective", "research", "challenges", "stop_votes", "steering", "figures"):
            check(row(card, key)["finding"].endswith(f", because {words}."), f"{outcome}, {key}: "
                  f"{row(card, key)['finding']}", m)
        check(findings(card)["top"]["lines"] == [f"{words[0].upper()}{words[1:]}, so no figure spoke."], outcome, m)
    for ended, where, why in (
            ({"stage": "researcher", "class": "researcher_failed", "figures": {}, "reasons": ["claims_on_unfound"]},
             "This run failed while the Researcher was looking for facts.",
             "The Researcher listed facts under something it had marked as not found."),
            ({"stage": "choir", "class": "hard_fail", "figures": {"plato": "tool_error"}, "reasons": []},
             "This run failed while the figures were answering.",
             "Two figures failed, and it can’t go on with two. plato: one of its tools broke."),
            ({"stage": "editor", "class": "stopped", "figures": {}, "reasons": []},
             "This run was stopped while the Editor was writing.", "It was stopped before it finished."),
            ({"stage": "choir", "class": "budget_exhausted", "source": "run_cap", "figures": {}, "reasons": []},
             "This run failed while the figures were answering.", "The spending limit was reached."),
            ({"stage": "choir", "class": "budget_exhausted", "source": "account_quota", "figures": {}, "reasons": []},
             "This run failed while the figures were answering.", ACCOUNT_LIMIT)):
        card = nothing("framed", ended)
        top = findings(card)["top"]
        check((top["ended"]["text"], top["ended"]["why"]) == (where, why) and top["none"] is None, f"{top}", m)
        check(" because the run " in row(card, "challenges")["finding"], row(card, "challenges")["finding"], m)


def case_10(m):
    top = findings(made())["top"]
    check(top["cards"] == [] and top["none"] == "Nothing needs care in this run.", f"a clean run: {top}", m)
    check(top["rest"] == "The Detective found no leaks. Everything else is within its rule.", top["rest"], m)
    top = findings(made(items=[item("unsupported"), item("traced")]))["top"]  # still green
    check([(c["key"], c["text"]) for c in top["cards"]] == [("claims", "One sentence isn’t in the text it points to.")]
          and top["none"] is None, f"green with a failing sentence: {top['cards']}", m)
    check("Plato" in top["cards"][0]["about"], "whom it is about", m)
    for key in ("cost", "citations", "claims", "figures"):
        for colour in ("amber", "red"):
            card = made()
            measure(card, key).update(colour=colour, status=colour)
            top = findings(card)["top"]
            check([c["key"] for c in top["cards"]] == [key] and "within its rule" not in (top["rest"] or ""),
                  f"{key} {colour}: {top}", m)
    card = made()
    measure(card, "detective").update(colour="red", status="red", hard_items=[
        {"figure_id": "plato", "round": 1, "surface": "x", "lineages": [], "sentence": None}])
    top = findings(card)["top"]
    check([c["key"] for c in top["cards"]] == ["detective"] and top["rest"] is None, f"a word: {top}", m)
    card = made(items=[], status="not_assessed", colour="grey")
    measure(card, "detective").update(pass_status="report_failed", status="not_assessed")
    top = findings(card)["top"]
    check(top["none"] == "Nothing that was checked needs care in this run." and "report failed" in top["rest"]
          and "within its rule" not in top["rest"], f"nothing was checked: {top}", m)
    card = made()
    third = card["record"]["choir"]["rounds"][2]["turns"]
    third[3]["challenges"] = [{"to": third[0]["figure_id"], "claim": "c", "quote": "q"}]
    measure(card, "challenges")["challenges"] = 1
    card["found"]["wording"]["last"]["gap"] = 0.2
    card["record"]["intervention"] = {"changed": {"after_round": 1, "fact_ids": ["F1"], "reason": "r"}}
    lines = findings(card)["top"]["lines"]
    check(len(lines) == 3 and "no chance to reply" in lines[0] and lines[1] == f"{NOBODY}."
          and lines[2] == "The figures’ wording grew much more alike.", f"one challenge told twice: {lines}", m)
    third[0]["stances"] = [stance(third[1]["figure_id"], "disagrees")]
    lines = findings(card)["top"]["lines"]
    check("no chance to reply" in lines[0] and lines[1].count("disagreed with") == 1 and "challenged" not in lines[1],
          f"the other contest: {lines}", m)
    third[0]["stances"] = []
    third[3]["challenges"] = []
    lines = findings(card)["top"]["lines"]
    check(len(lines) == 3 and lines[2] == "The figures’ wording grew much more alike.", f"the lines: {lines}", m)
    card["found"]["wording"]["last"]["gap"] = 0.011
    lines = findings(card)["top"]["lines"]
    check(lines[2] == "One fact was added after round 1.", f"the lines: {lines}", m)


def case_11(m):
    def named(path, pattern):
        return set(re.findall(pattern, (ROOT / path).read_text(encoding="utf-8")))
    failure = (ROOT / "core" / "failure.py").read_text(encoding="utf-8")
    stages = set(re.findall(r'\("\w+", "\w+"\): \("(\w+)"', failure)) | set(re.findall(r'_bound": "(\w+)"', failure)) \
        | {"preflight", "unknown", "intervention", "detective"}
    classes = set(re.findall(r'\("\w+", "\w+", "(\w+)"\)', failure)) | set(re.findall(r'"class": "(\w+)"', failure))
    for what, codes, words in (
            ("a class", set(detective_model.CLASSES_3) | set(sc.CLAIM_CLASSES), CLASS_WORDS),
            ("a kind of line", get_args(detective_model.Kind), KIND_WORDS),
            ("how sure", get_args(detective_model.Confidence), SURE_WORDS),
            ("a vote", set(re.findall(r'"(\w+)"', inspect.getsource(ring._vote).split('"""')[2]))
             - set(ring_turn.DECLARATIONS) | {"no_material_change"}, VOTE_WORDS),
            ("a declaration", ring_turn.DECLARATIONS, DECLARED_WORDS),
            ("a stance", get_args(ring_turn.Stance.model_fields["relation"].annotation), STANCE_WORDS),
            ("a score", DIMENSIONS, DIMENSION_WORDS), ("a dropped fact", (*CLAIM_CHECKS, *FORM_FAULTS), DROPPED_WORDS),
            ("what was looked for", get_args(CheckedStatus), GAP_WORDS),
            ("a page", named("research/fetch.py", r'"(fetch_\w+|ok)"'), PAGE_WORDS),
            ("a refusal", named("research/researcher.py", r'refuse\(\s*"\w+",\s*(?:args|\{[^}]*\}),\s*"(\w+)"'),
             REFUSED_WORDS),
            ("a figure's failure", named("choir/hub_and_spoke.py", r'return "(\w+)"'), FIGURE_FAILURES),
            ("the Host's end", set(sc.HOST_ANSWER_LABELS) | {"awaiting_clarification", "clarification_unresolved"},
             HOST_WORDS),
            ("where it failed", stages, WHERE_WORDS), ("where, in a ring", stages, sc.STAGE_SHORT),
            ("why it failed", classes | {"stopped", "other", "transient_exhausted", "non_transient"}, WHY_WORDS),
            ("a Researcher's fault", {"claims_on_unfound", "unparseable", "identity_terms_missing",
                                      "round_trip_cap_reached"}, RESEARCH_FAULT_WORDS),
            ("a seat", {"host", "oracle", "researcher", "editor", "detective", "host_intervention"}, SEAT_WORDS),
            ("a statement", {STATEMENTS[k] for k in ("coverage", "self_limitation", "not_yet")}, STATEMENT_WORDS)):
        check(codes, f"{what}: no code was read", m)
        check(not set(codes) - set(words), f"{what} without words: {sorted(set(codes) - set(words))}", m)


def case_12(m):
    centres = [sc.run_centre({"status": "complete"}, {"value": n, "cast_size": 4}, None) for n in range(5)]
    centres += [sc.run_centre({"status": s}, {}, None) for s in ("complete", None)]
    centres += [sc.run_centre({}, {}, {"stage": s, "class": c}) for s in sc.STAGE_SHORT for c in ("stopped", "other")]
    centres += [sc.evidence_centre({"status": "not_assessed"})]
    centres += [sc.evidence_centre({"status": "green", "display": f"{n} of {n}"}) for n in (1, 13, 99, 110)]
    centres += [sc.deliberation_centre({"status": s}) for s in ("not_in_topology", "not_assessed")]
    for c, q, d in ((0, 0, 0), (1, 0, 0), (0, 0, 1), (1, 1, 3), (40, 40, 40)):
        got = sc.deliberation_centre({"status": "signal", "challenges": c, "questions": q, "disagrees": d})
        check(got == [str(c + q + d), "contest raised" if c + q + d == 1 else "contests raised"], f"{(c, q, d)}: {got}", m)
        centres.append(got)
    for one, two in centres:
        check(0 < len(one) <= BIG_MAX and 0 < len(two) <= SMALL_MAX, f"too long for the ring: {one!r} over {two!r}", m)
    check(["Alone", "no debate"] in centres and ["–", "not assessed"] in centres, "the two without a number", m)


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, sorted(k for k, _ in attrs)))


def tags(page):
    parser = _Tags()
    parser.feed(page)
    return parser.tags


BAD = "<img src=x onerror=alert(1)>\"'&"


def case_13(m):
    def full(x):
        """A run with words from a trace in every place a report draws them."""
        card = researched(research([fact(contestation=f"F2 {x}", claim=x, url="https://e.org/" + x)],
                                   [fact(reasons=["bad_reference"], claim=x)]),
                          research([fact(claim=x)], stage="intervention"),
                          iv={"changed": {"after_round": 1, "reason": x, "fact_ids": ["F4"], "view_text": x}})
        card["found"]["research"][0].update(refused=[x], searches=[{"id": "1", "query": x, "results": 1}],
                                            pages=[{"url": "https://e.org/" + x, "title": x, "status": x}])
        card["found"]["research"][0]["gaps"][0].update(text=x)
        card["found"]["dimensions"][0].update(rationale=x, dimension=x)
        card["found"]["wording"]["last"]["phrase"] = x
        measure(card, "claims").update(display=x, items=[item(c, quote=x, reason=x, passages=[
            {"passage_id": x, "locator": x, "text": x}], facts=[{"fact_id": x, "claim": x}],
            own=[{"figure_id": "plato", "round": 3, "lines": [x]}]) for c in ("unsupported", "untraced", "traced")])
        measure(card, "citations").update(display=x, breakdown={"rows": [["plato", "1", x, x, "no"]]})
        measure(card, "detective").update(
            hard_items=[{"figure_id": "plato", "round": 1, "surface": x, "lineages": [], "sentence": x}],
            soft_items=[{"figure_id": "plato", "round": 1, "quote": x, "kind": x, "confidence": x, "reason": x}])
        measure(card, "detective")["turns"][0].update(refused=[x], unused=[x], hard=[x])
        turns = card["record"]["choir"]["rounds"]
        turns[1]["turns"][0].update(stances=[{"to": "plato", "relation": k, "quote": x} for k in
                                             ("agrees", "disagrees")], declarations=[x])
        turns[1]["stop"]["votes"][turns[1]["turns"][0]["figure_id"]] = "movement"
        turns[2]["turns"][3].update(challenges=[{"to": turns[2]["turns"][0]["figure_id"], "claim": x, "quote": x}],
                                    question={"to": turns[2]["turns"][0]["figure_id"], "text": x, "quote": x})
        card["facts"]["cast"][1]["name"] = x
        card["inputs"]["run"].update(file=x, sha256=x, used=x)
        card["record"]["choir"] = card["record"]["choir"]
        return card
    for embedded in (True, False):
        pages = []
        for x in ("plain words", BAD):
            card = full(x)
            if not embedded:  # its own record of the debate is run_report_probe's case 22
                card["record"] = {**card["record"], "choir": card["record"]["choir"]}
            page = render(card, embedded=True) if embedded else _alone(card)
            pages.append(page)
        check(tags(pages[0]) == tags(pages[1]), f"embedded={embedded}: words from a trace became markup", m)
        check("<img" not in pages[1] and pages[1].count("&lt;img") > 40, f"embedded={embedded}: they are not shown", m)
    check(" href=" not in render(full("x"), embedded=True), "a link out of the frame", m)


def _alone(card):
    from scripts.run_report import report_html
    return report_html(card, links=True)


# ---------------------------------------------------------------- saved runs

SAVED = {
    "20261216T161616Z-0ee0": {"claims": "One sentence isn’t in the text it points to.", "detective": "No leaks found.",
                              "research": "Not needed for this question.", "challenges": "Nobody challenged anybody.",
                              "stop_votes": "By their own account, Mill and Aristotle moved.",
                              "independence": "Wording grew slightly more alike.",
                              "steering": "Scored 7 of 10, so they debated.",
                              "cost": "11 cents. Most of it went on rounds 2 and 3.", "time": "5 and a half minutes.",
                              "figures": "All four contributed."},
    "20261216T171718Z-94c9": {"research": "The figures got 2 facts. One of them is from 2005.",
                              "steering": "Scored 6 of 10, so they debated."},  # 5 was the provisional score
    "20261216T160407Z-1ade": {"detective": "The Detective’s report failed. Nothing was checked.",
                              "claims": "The Detective’s report failed, so no sentence was checked."},
    "20261217T144315Z-fcaa": {"research": "The Researcher’s work couldn’t be used, so the run ended.",
                              "steering": "Scored 9 of 10, which calls for a debate.",
                              "challenges": "There was no debate, because the run failed while the Researcher was "
                                            "looking for facts."},
    "20261217T140752Z-857e": {"figures": "No figure spoke, because the Host suggested another question instead."},
    "20261217T150853Z-99e2": {"challenges": "Each figure answered alone, so there was no debate.",
                              "claims": "2 sentences aren’t in every text they point to."},
    "20261217T144441Z-abea": {"research": "The figures got 1 fact, and 1 more after round 1.",
                              "challenges": "Kant asked Mill a question, and disagreed with Mill."},
    "20261217T153940Z-e778": {"challenges": "Wollstonecraft challenged Nietzsche.", "claims": "3 sentences need care."},
    "20261217T143010Z-2f81": {"detective": "One word has no source we can find: “value”."}}
TOPS = {"0ee0": ["claims"], "94c9": ["cost"], "fcaa": [], "857e": [], "99e2": ["claims", "detective"],
        "e778": ["claims"], "2f81": ["claims", "detective"]}


def case_14(m):
    runs = [TRACES_DIR / r for r in SAVED]
    if gone := absent(*runs):
        return gone
    for run in runs:
        found = findings(sc.build_scorecard(run))
        rows = {r["key"]: r["finding"] for g in found["groups"] for r in g["rows"]}
        for key, want in SAVED[run.name].items():
            check(rows[key] == want, f"{run.name[-4:]} {key}: {rows[key]}", m)
        want = TOPS.get(run.name[-4:])
        check(want is None or [c["key"] for c in found["top"]["cards"]] == want,
              f"{run.name[-4:]}: cards {[c['key'] for c in found['top']['cards']]}", m)
        lines = found["top"]["lines"]
        if run.name.endswith("e778"):
            check(lines[0] == "Wollstonecraft challenged Nietzsche after Nietzsche’s last turn, so Nietzsche had no "
                  "chance to reply.", f"e778: {lines}", m)
        if run.name.endswith("fcaa"):
            check(found["top"]["ended"]["text"] == "This run failed while the Researcher was looking for facts.",
                  "fcaa: where it failed", m)
    return None


# Words of the code that no page may hold. "hard" and "soft" are words a figure may use: only the
# report's own phrases with them are looked for.
CODE = re.compile(r"\b(?:opened_not_surfaced|pack_only|not_a_concept|no_turn_left|unbridged|topology|"
                  r"hard findings?|soft findings?|hub-and-spoke|token-ring|[KLMN]\d{1,2}|[a-z]+_[a-z_]+)\b")


def visible(page: str) -> str:
    page = re.sub(r"<(style|script)\b.*?</\1>", " ", page, flags=re.S)
    labels = " ".join(re.findall(r'aria-label="([^"]*)"', page))
    return unescape(re.sub(r"<[^>]*>", " ", page) + " " + labels)


def case_15(m):
    live = [d for d in offline_traces.may_open(finished_runs(TRACES_DIR) if TRACES_DIR.is_dir() else []) if liveness(d) == "live"]
    if not live:
        return Skip("no finished live run in traces/")
    for d in live:
        card = sc.build_scorecard(d)
        page = visible(render(card, embedded=True))
        page = re.sub(r"\b(?:events|detective|convergence)\.json\w*", "", page)
        found = set(CODE.findall(page))
        said = str(card["record"])  # what a model or a page title itself wrote
        found = {x for x in found if x in ("topology",) or x not in said or x in (
            "pack_only", "opened_not_surfaced", "not_a_concept", "unbridged")} - {
                x for x in found if x == "topology" and "topology" in str(card["found"]["dimensions"])}
        ids = {c["figure_id"] for c in card["facts"]["cast"]} - {"plato", "aristotle", "confucius"}
        found |= {i for i in ids if re.search(rf"(?<!\w){i}(?!\w)", page)}
        check(not found, f"{d.name}: {sorted(found)}", m)
        mine = " ".join(x for r in (r for g in findings(card)["groups"] for r in g["rows"])
                        for x in (r["finding"], r["headline"], r["value"], r["line"] or "", r["how"] or "",
                                  *(t["title"] for t in r["tables"]), *(w for _, w in r["summary"])))
        wrong = re.findall(rf"(?<![\d.])(?:1|[Oo]ne) (?:{NOUNS})\b", mine)
        check(not wrong, f"{d.name}: {wrong}", m)
    return None


def case_16(m):
    runs = [TRACES_DIR / r for r in ("20261217T143010Z-2f81", "20261217T150853Z-99e2")]
    if gone := absent(*runs):
        return gone
    for run in runs:
        card = sc.build_scorecard(run)
        for x in measure(card, "detective")["hard_items"]:
            said = [t for r in (card["record"]["choir"].get("rounds") or [{"turns": card["record"]["choir"].get(
                "contributions")}]) for t in r["turns"] if t["figure_id"] == x["figure_id"]]
            check(x["sentence"] and x["surface"] in x["sentence"].lower() and any(
                x["sentence"] in str(v) for t in said for v in (t["position"], t["reasoning"], *t["extrapolation"])),
                f"{run.name}: {x}", m)
    return None


def case_17(m):
    from epistemic import horizon
    root = horizon.HORIZONS_DIR
    for fid in ("confucius", "sun_tzu", "plato"):
        compiled = json.loads(horizon.build(root, fid))
        check("value" not in compiled["breach_terms"]
              and not horizon.find_breaches("a reason to value the music, valued and of value", compiled),
              f"{fid}: value is still beyond reach", m)
    lineage = json.loads((root / "lineages" / "price_and_value.json").read_text(encoding="utf-8"))
    have = [s["sense_id"].split(".")[1] for s in lineage["senses"] if "value" in s["terms"]]
    check(have == ["classical", "cowries"], f"value stands in {have}", m)


CASES = [(f"{n} {what}", globals()[f"case_{n}"]) for n, what in enumerate((
    "Groundedness, every class", "a failing sentence's evidence", "nothing scored, nothing checked", "Citations",
    "the Detective", "Research", "Challenges", "Stop votes and Independence", "the rest, and runs without a debate",
    "the top", "every code has words", "the ring centres", "nothing from a trace is markup",
    "nine saved runs", "no code name on any live run's page", "the sentence that holds the word",
    "value, in cowries", "who moved, by their own account"), 1)]


def offline() -> int:
    rows = []
    for label, case in CASES:
        misses: list[str] = []
        try:
            where = case(misses)
        except Exception as error:  # every failure is listed, none hidden
            where, misses = None, [*misses, repr(error)]
        rows.append((label, where, misses))
        print(f"{verdict(where, misses)}  {label}" + (f"  ·  {where.reason}" if isinstance(where, Skip) else ""))
        for miss in misses[:12]:
            print(f"      {miss}")
    counts = tally(rows)
    problems = check_tally(rows, counts)
    for problem in problems:
        print(f"FAIL  tally: {problem}")
    print("\n" + closing(len(rows), counts, problems, "0 model calls"))
    return 1 if counts["failed"] or problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(offline())
