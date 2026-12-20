"""Prove token-ring's deterministic core offline (6a; Decisions L1–L3). No network, no model calls.

    python -m scripts.ring_probe --offline

Turns are built by small helpers, never by a model, and applied to choir.ring's registry in seat
order. The cast is A, B, C, D, as in Topology & Steering §10.

    1  seat order for rounds 1–3 matches the §10 table; every figure in three different seats; no round 4
    2  structural parse failures reject (schema, schema 2's status rule, H4); declaration rules
       do not (6c.1, L9); drift asserts
    3  anchors: verbatim, curly and whitespace variants pass; a paraphrase, 2 and 41 words, a later
       seat, passage text and a quote spanning two fields fail; a withdrawal anchors in own words
    4  question limit: a second question while one is outstanding → limit_exceeded, unregistered
    5  answers: matched → answered; missing → answer_missing, still outstanding; wrong id
    6  challenge limit: a third unresolved → limit_exceeded; after a close, a new one registers
    7  moves: respond by a non-target, close by a non-raiser → bad_move; escalation
    8  end states: ignored, addressed_unresolved, resolved, escalated, target_failed
    9  stop, strong pattern: all four no_material_change in round 2, no blockers → stop
   10  stop, blockers: an outstanding question → continue; a seat-4 challenge to seat 1 → continue
   11  the guard: one figure failed, three no_material_change → continue … round_cap
   12  failure side effects: void_target_failed, target_failed, a responded challenge kept
   13  persistent insufficiency: rounds 1 and 2 → stop; round 2 only → continue; with a failure
   14  round 1 never stops, whatever is declared
   15  a target_failed challenge frees its raiser's slot: two open, one target fails, a new one
       registers

6c.1 (Decisions L9): declarations have two axes, and the registry registers, never fails
   16  each declaration rule breached → declaration_inconsistent (a question's "?" → bad_question,
       unregistered); the rest of the turn still applies; the turn record is untouched
   17  each vote label: no_material_change, unchanged_with_new_material, movement, other, failed;
       only no_material_change is a stop vote
   18  the 20261201T104323Z-7310 turn: ["new_evidence", "no_material_change"], no change_reasons,
       parses, applies with no notice, votes unchanged_with_new_material
"""

import argparse
import json
from pathlib import Path
import sys

from pydantic import ValidationError

from choir import ring as rules, ring_turn as rt
from choir.contribution import Contribution
from choir.ring import (FAILED, RingRegistry, TurnRecord, anchor_valid, said_fields, said_text,
                        seat_order, stop_check)
from choir.ring_turn import RingTurn, RingTurnInvalid, parse_ring_turn

CAST = ["A", "B", "C", "D"]
MILL = Path(__file__).resolve().parent / "fixtures" / "grounded_with_insufficiency.json"
PASSAGE = "Natural selection acts only by the preservation of profitable variations in each being."
FORTY_ONE = " ".join(f"word{i}" for i in range(41))


# --- builders

def position(fig, round):
    return f"In round {round} figure {fig} holds that patient observation outweighs bold conjecture."


def reasoning(fig, round):
    return f"Figure {fig} reasons in round {round} that every claim needs its own careful test."


def insufficiency():
    return {"looked_for": "a passage on the matter", "not_found": "any passage on the matter"}


def contribution(fig, status="grounded", **over):
    data = {"status": status, "position": position(fig, 1), "reasoning": reasoning(fig, 1),
            "citations": [{"passage_id": f"{fig}-0001", "supports": f"figure {fig}'s first claim"}],
            "fact_citations": [], "extrapolation": [],
            "insufficiency": insufficiency() if status == "insufficient_corpus_basis" else None}
    return Contribution.model_validate({**data, **over})


def turn_data(fig, round, declarations=("no_material_change",), status="grounded", **over):
    data = {"answer": None, "status": status, "position": position(fig, round),
            "reasoning": reasoning(fig, round), "citations": [], "fact_citations": [],
            "extrapolation": [],
            "insufficiency": insufficiency() if status == "insufficient_corpus_basis" else None,
            "declarations": list(declarations), "change_reasons": [], "withdrawals": [],
            "stances": [], "question": None, "challenges": [], "challenge_moves": []}
    return {**data, **over}


def ring_turn(fig, round, declarations=("no_material_change",), status="grounded", **over):
    return RingTurn.model_validate(turn_data(fig, round, declarations, status, **over))


def insufficient_turn(fig, round):
    return ring_turn(fig, round, ("insufficient_corpus_basis",), "insufficient_corpus_basis")


def quote(fig, round=1):
    """A valid anchor: a verbatim piece of the figure's position in that round."""
    return f"figure {fig} holds that patient observation"


def question(to, text="Which observation would change your view?", src_round=1, **over):
    return {"to": to, "text": text, "quote": quote(to, src_round), "from_challenge": None, **over}


def challenge(to, claim=None, src_round=1):
    return {"to": to, "claim": claim or f"{to} assumes what it should show.",
            "quote": quote(to, src_round)}


def play(registry, round, turns=None, default=None):
    """Apply one round in seat order. `turns`: figure → turn (or FAILED); others get `default`
    (round 1: a grounded contribution; later: no_material_change). Already-failed figures are
    skipped: their seat is empty. Returns every notice, in order."""
    turns = turns or {}
    notices = []
    for seat, fig in enumerate(seat_order(registry.cast, round), 1):
        if fig in registry.failed:
            continue
        turn = turns.get(fig)
        if turn is None:
            turn = default(fig, round) if default else (
                contribution(fig) if round == 1 else ring_turn(fig, round))
        notices += registry.apply(TurnRecord(round, seat, fig, turn))
    return notices


def kinds(notices, kind=None):
    return [(n["kind"], n["ref"]) for n in notices if kind is None or n["kind"] == kind]


def fresh(rounds=1):
    registry = RingRegistry(CAST)
    for r in range(1, rounds + 1):
        play(registry, r)
    return registry


def expect(misses, condition, text):
    if not condition:
        misses.append(text)


# --- cases

def case_1():
    misses = []
    table = {1: "ABCD", 2: "BCDA", 3: "CDAB"}
    expect(misses, rules.LAST_ROUND == 3, f"the last round is {rules.LAST_ROUND}")
    for r, row in table.items():
        got = "".join(seat_order(CAST, r))
        expect(misses, got == row, f"round {r}: {got}, expected {row}")
    for seat in range(4):
        column = [seat_order(CAST, r)[seat] for r in table]
        expect(misses, len(set(column)) == 3, f"seat {seat + 1} holds {column}: one figure twice")
    for fig in CAST:  # with three rounds nobody takes every seat: three of the four, none twice
        seats = [seat_order(CAST, r).index(fig) + 1 for r in table]
        expect(misses, len(set(seats)) == 3, f"{fig} sits in {seats}")
    try:
        seat_order(CAST, 4)
        misses.append("a fourth round has a seat order")
    except ValueError:
        pass
    return misses


def case_2():
    misses = []
    clean = turn_data("A", 2)
    parsed, extra = parse_ring_turn([json.dumps(clean)])
    expect(misses, parsed.schema_version == 4 and extra == 0,
           "a clean turn did not parse as v4")
    missing = {k: v for k, v in clean.items() if k != "stances"}
    structural = {
        "a declaration outside the vocabulary": turn_data("A", 2, ("moved_on",)),
        "a required field missing": missing,
        "schema_version from the model": {**clean, "schema_version": 2},
        "insufficient with no insufficiency": {**turn_data(
            "A", 2, ("insufficient_corpus_basis",), "insufficient_corpus_basis"),
            "insufficiency": None},
        "a challenge move outside its enum": turn_data("A", 2, challenge_moves=[
            {"challenge_id": "c2.1.1", "move": "withdraw"}]),
    }
    for label, data in structural.items():
        try:
            parse_ring_turn([json.dumps(data)])
            misses.append(f"parsed, should be rejected: {label}")
        except RingTurnInvalid:
            pass
    for label, texts in (("two valid items (H4)", [json.dumps(clean)] * 2),
                         ("not JSON", ["I hold my position."])):
        try:
            parse_ring_turn(texts)
            misses.append(f"parsed, should be rejected: {label}")
        except RingTurnInvalid:
            pass
    # Declaration rules are the registry's now (L9): every one of these parses.
    for label, data in DECLARATION_BREACHES.items():
        try:
            parse_ring_turn([json.dumps(data)])
        except RingTurnInvalid as error:
            misses.append(f"rejected at parse, should be the registry's: {label}: {error.errors}")
    props = rt.TEXT_FORMAT["schema"]["properties"]
    expect(misses, list(props)[0] == "answer", "answer is not first in TEXT_FORMAT")
    expect(misses, "schema_version" not in props, "schema_version is asked of the model")
    expect(misses, rt.DECLARATIONS == rt.Declaration.__args__, "declaration vocabularies drifted")
    expect(misses, rt.MOVEMENT == ("changed_position", "refined_position")
           and rt.CONTRIBUTION == ("new_argument", "new_evidence"), "the two axes drifted")
    return misses


REASON = [{"kind": "another_figures_argument", "ref": "B", "detail": "B's point"}]
WITHDRAW = {"withdrawals": [{"quote": "figure B holds that patient observation"}],
            "change_reasons": REASON}
# label → (turn data for B in round 2, the notice kind expected)
DECLARATION_BREACHES = {
    "no_material_change + changed_position": turn_data(
        "B", 2, ("no_material_change", "changed_position"), change_reasons=REASON),
    "no_material_change + a withdrawal": turn_data("B", 2, **WITHDRAW),
    "insufficient declared, status grounded": turn_data(
        "B", 2, ("insufficient_corpus_basis",), "grounded"),
    "grounded with an insufficiency (10d)": turn_data(
        "B", 2, ("new_argument",), insufficiency=insufficiency()),
    "status insufficient, not declared": turn_data(
        "B", 2, ("new_argument",), "insufficient_corpus_basis"),
    "changed_position without change_reasons": turn_data("B", 2, ("changed_position",)),
    "change_reasons with no change": turn_data("B", 2, ("new_argument",), change_reasons=REASON),
    "no declarations": turn_data("B", 2, ()),
    "duplicate declarations": turn_data("B", 2, ("new_argument", "new_argument")),
    "question with two '?'": turn_data("B", 2, question=question("A", "Why? And how?")),
    "question with no '?'": turn_data("B", 2, question=question("A", "Tell me why.")),
}


def case_3():
    misses = []
    registry = RingRegistry(CAST)
    # A's round 1: a 41-word extrapolation (so length alone fails it) and curly quotes.
    a_first = contribution("A", extrapolation=[
        FORTY_ONE, "A\u2019s view is that \u201csmall steps\u201d add up over time"])
    play(registry, 1, {"A": a_first})
    expect(misses, PASSAGE not in said_text(a_first), "passage text in said_text")
    expect(misses, "A-0001" not in said_text(a_first), "a passage id in said_text")
    expect(misses, said_text(a_first) == "\n".join(said_fields(a_first)), "said_text ≠ fields")
    stances = [  # (label, to, quote, should pass)
        ("verbatim", "A", "figure A holds that patient observation outweighs", True),
        ("whitespace variant", "A", "figure  A\u00a0holds that\n patient observation", True),
        ("straight quote, curly field", "A", "A's view is that \"small steps\"", True),
        ("paraphrase", "A", "figure A thinks that careful observation beats", False),
        ("2 words", "A", "patient observation", False),
        ("40 words", "A", " ".join(FORTY_ONE.split()[:40]), True),
        ("41 words", "A", FORTY_ONE, False),
        ("later seat (C, round 2)", "C", "In round 2 figure C holds", False),
        ("passage text", "A", PASSAGE[:60], False),
        ("across two fields", "A", "outweighs bold conjecture. Figure A reasons in round", False),
    ]
    stance_list = [{"to": to, "relation": "disagrees", "quote": q} for _, to, q, _ in stances]
    # Round 2: B C D A. B speaks first, so C's round 2 words are a later seat.
    # A speaks at seat 4, after C: the same round 2 quote is earlier for A, and passes.
    later_ok = {"to": "C", "relation": "agrees", "quote": "In round 2 figure C holds"}
    notices = play(registry, 2, {"B": ring_turn("B", 2, stances=stance_list),
                                 "A": ring_turn("A", 2, stances=[later_ok])})
    expect(misses, all(n["figure"] == "B" for n in notices),
           f"A's quote of C's round 2 (an earlier seat for A) failed: {notices}")
    failed = {n["ref"] for n in notices if n["kind"] == "anchor_not_found" and n["figure"] == "B"}
    for i, (label, _, _, should_pass) in enumerate(stances, 1):
        passed = f"stances[{i}]" not in failed
        expect(misses, passed == should_pass, f"{label}: anchor {'passed' if passed else 'failed'}")
    # Curly quotes and apostrophes in a quote match straight ones in the field.
    expect(misses, anchor_valid("\u201cso it\u2019s said\u201d here", ['"so it\'s said" here']),
           "curly quote/apostrophe in the quote did not match straight ones")
    # Withdrawals anchor in the figure's own earlier turns only.
    reason = [{"kind": "unsupported_prior_claim", "ref": None, "detail": "overstated"}]
    own = ring_turn("C", 3, ("refined_position",), change_reasons=reason,
                    withdrawals=[{"quote": quote("C", 2)}, {"quote": quote("A", 2)}])
    notices = play(registry, 3, {"C": own})
    expect(misses, kinds(notices, "anchor_not_found") == [("anchor_not_found", "withdrawals[2]")],
           f"withdrawals: {kinds(notices, 'anchor_not_found')}")
    return misses


def case_4():
    misses = []
    registry = fresh(1)
    play(registry, 2, {"B": ring_turn("B", 2, question=question("A"))})  # q2.1, A does not answer
    # Round 3: C D A B. A (seat 3) again does not answer; B (seat 4) asks again.
    notices = play(registry, 3, {"B": ring_turn("B", 3, question=question(
        "C", "What would you accept as evidence?"))})
    expect(misses, ("limit_exceeded", "q3.4") in kinds(notices), f"notices: {kinds(notices)}")
    expect(misses, "q3.4" not in registry.questions, "the second question was registered")
    expect(misses, registry.obligations_for("B")["own_question"]["id"] == "q2.1",
           "B's own outstanding question is not q2.1")
    return misses


def case_5():
    misses = []
    for label, answer, want_state, want in (
            ("matched", {"question_id": "q2.1", "text": "This one."}, "answered", []),
            ("missing", None, "outstanding", [("answer_missing", "q2.1")]),
            ("wrong id", {"question_id": "q9.9", "text": "This one."}, "outstanding",
             [("answer_unmatched", "q9.9"), ("answer_missing", "q2.1")])):
        registry = fresh(1)
        notices = play(registry, 2, {"B": ring_turn("B", 2, question=question("C")),
                                     "C": ring_turn("C", 2, answer=answer)})
        expect(misses, registry.questions["q2.1"].state == want_state,
               f"{label}: q2.1 is {registry.questions['q2.1'].state}")
        expect(misses, kinds(notices) == want, f"{label}: notices {kinds(notices)}")
        must = [q["id"] for q in registry.obligations_for("C")["must_answer"]]
        expect(misses, must == ([] if want_state == "answered" else ["q2.1"]),
               f"{label}: C must answer {must}")
    return misses


def case_6():
    misses = []
    registry = fresh(1)
    notices = play(registry, 2, {"B": ring_turn("B", 2, challenges=[
        challenge("A"), challenge("C", "C forgets the record."), challenge("D", "D overreaches.")])})
    expect(misses, kinds(notices) == [("limit_exceeded", "c2.1.3")], f"round 2: {kinds(notices)}")
    expect(misses, set(registry.challenges) == {"c2.1.1", "c2.1.2"},
           f"registered: {sorted(registry.challenges)}")
    # Round 3: C D A B. B (seat 4) closes c2.1.1, then raises a new one.
    notices = play(registry, 3, {"B": ring_turn(
        "B", 3, ("direct_challenge_remains",),
        challenge_moves=[{"challenge_id": "c2.1.1", "move": "close"}],
        challenges=[challenge("D", "D overreaches.", src_round=3)])})
    expect(misses, kinds(notices) == [], f"round 3: {kinds(notices)}")
    expect(misses, "c3.4.1" in registry.challenges, "the new challenge did not register")
    expect(misses, registry.obligations_for("B")["challenges_raised"]["unresolved"] == 2,
           f"B's unresolved: {registry.obligations_for('B')['challenges_raised']}")
    return misses


def case_7():
    misses = []
    registry = fresh(1)
    # Round 2: B C D A. B raises c2.1.1 against A; C responds to it; A closes it; A responds.
    notices = play(registry, 2, {
        "B": ring_turn("B", 2, challenges=[challenge("A")]),
        "C": ring_turn("C", 2, challenge_moves=[{"challenge_id": "c2.1.1", "move": "respond"}]),
        "A": ring_turn("A", 2, challenge_moves=[{"challenge_id": "c2.1.1", "move": "close"},
                                                {"challenge_id": "c2.1.1", "move": "respond"}])})
    expect(misses, kinds(notices) == [("bad_move", "c2.1.1"), ("bad_move", "c2.1.1")],
           f"round 2: {kinds(notices)}")
    expect(misses, registry.challenges["c2.1.1"].responded, "A's response was not registered")
    # Round 3: C D A B. D tries to escalate B's challenge; B escalates its own.
    notices = play(registry, 3, {
        "D": ring_turn("D", 3, question=question("A", from_challenge="c2.1.1")),
        "B": ring_turn("B", 3, question=question("A", from_challenge="c2.1.1"))})
    expect(misses, kinds(notices) == [("bad_escalation", "q3.2")], f"round 3: {kinds(notices)}")
    expect(misses, registry.challenges["c2.1.1"].state == "escalated", "c2.1.1 not escalated")
    expect(misses, registry.questions.get("q3.4") is not None
           and registry.questions["q3.4"].state == "outstanding", "q3.4 not outstanding")
    expect(misses, registry.obligations_for("B")["challenges_raised"]["unresolved"] == 0,
           "an escalated challenge still counts as unresolved")
    own = registry.obligations_for("B")["own_question"]
    expect(misses, own is not None and own["id"] == "q3.4", f"the escalation is not B's one question: {own}")
    return misses


def case_8():
    misses = []
    registry = fresh(1)
    respond = lambda cid: {"challenge_id": cid, "move": "respond"}
    # Round 2: B C D A.
    play(registry, 2, {
        "B": ring_turn("B", 2, challenges=[challenge("A"), challenge("C")]),   # c2.1.1, c2.1.2
        "C": ring_turn("C", 2, challenges=[challenge("B"), challenge("D")],    # c2.2.1, c2.2.2
                       challenge_moves=[respond("c2.1.2")]),
        "A": ring_turn("A", 2, challenges=[challenge("B")])})                  # c2.4.1
    # Round 3: C D A B. C closes c2.2.1; D fails; A escalates c2.4.1.
    play(registry, 3, {
        "C": ring_turn("C", 3, ("direct_challenge_remains",),
                       challenge_moves=[{"challenge_id": "c2.2.1", "move": "close"}]),
        "D": FAILED,
        "A": ring_turn("A", 3, question=question("B", from_challenge="c2.4.1"))})
    # A spoke after c2.1.1 and did not respond; nobody who spoke after their challenge is no_turn_left.
    want = {"c2.1.1": "ignored", "c2.1.2": "addressed_unresolved", "c2.2.1": "resolved",
            "c2.2.2": "target_failed", "c2.4.1": "escalated"}
    got = registry.challenge_end_states()
    expect(misses, got == want, f"end states: {got}")
    return misses


def case_9():
    misses = []
    registry = fresh(2)
    stop = stop_check(registry, 2)
    expect(misses, (stop["decision"], stop["reason"]) == ("stop", "all_no_material_change"),
           f"{stop['decision']} · {stop['reason']}")
    expect(misses, set(stop["votes"].values()) == {"no_material_change"}, f"votes {stop['votes']}")
    expect(misses, stop["positions"]["A"] == {"this_round": position("A", 2),
                                              "last_round": position("A", 1)},
           f"positions: {stop['positions']['A']}")
    json.dumps(stop)  # a plain, serialisable record
    return misses


def case_10():
    misses = []
    registry = fresh(1)
    play(registry, 2, {"B": ring_turn("B", 2, question=question("A"))})  # A (seat 4) won't answer
    stop = stop_check(registry, 2)
    expect(misses, (stop["decision"], stop["reason"]) == ("continue", "blocked")
           and [b["id"] for b in stop["blockers"]] == ["q2.1"],
           f"question: {stop['decision']} · {stop['reason']} · {stop['blockers']}")
    registry = fresh(1)
    play(registry, 2, {"A": ring_turn("A", 2, challenges=[challenge("B")])})  # seat 4 → seat 1
    stop = stop_check(registry, 2)
    expect(misses, (stop["decision"], stop["reason"]) == ("continue", "blocked")
           and [b["id"] for b in stop["blockers"]] == ["c2.4.1"],
           f"challenge: {stop['decision']} · {stop['reason']} · {stop['blockers']}")
    expect(misses, registry.challenge_end_states() == {"c2.4.1": "no_turn_left"},  # P10-J: so far
           f"before B's turn: {registry.challenge_end_states()}")
    play(registry, 3)  # B speaks (without responding): the challenge stops blocking
    stop = stop_check(registry, 3)
    expect(misses, (stop["decision"], stop["blockers"]) == ("stop", []),
           f"after B's turn: {stop['decision']} · {stop['blockers']}")
    expect(misses, registry.challenge_end_states() == {"c2.4.1": "ignored"},
           f"end states {registry.challenge_end_states()}")
    return misses


def case_11():
    misses = []
    registry = fresh(1)
    play(registry, 2, {"D": FAILED})
    stops = [stop_check(registry, 2)]
    play(registry, 3)
    stops.append(stop_check(registry, 3))
    expect(misses, stops[0]["decision"] == "continue", f"round 2: {stops[0]['decision']}")
    for r, stop in zip((2, 3), stops):
        expect(misses, "strong_pattern_unavailable: D" in stop["signals"],
               f"round {r} signals {stop['signals']}")
        expect(misses, stop["votes"]["D"] == "failed" and list(stop["votes"].values()).count(
            "no_material_change") == 3, f"round {r} votes {stop['votes']}")
    expect(misses, (stops[1]["decision"], stops[1]["reason"]) == ("stop", "round_cap"),
           f"round 3: {stops[1]['decision']} · {stops[1]['reason']}")
    expect(misses, stops[1]["failed"] == {"D": 2}, f"failed {stops[1]['failed']}")
    return misses


def case_12():
    misses = []
    registry = fresh(1)
    # Round 2: B C D A. B asks D; C challenges D; then D fails.
    notices = play(registry, 2, {"B": ring_turn("B", 2, question=question("D")),
                                 "C": ring_turn("C", 2, challenges=[challenge("D")]),
                                 "D": FAILED})
    expect(misses, kinds(notices) == [("void_target_failed", "q2.1"), ("target_failed", "c2.2.1")],
           f"notices {kinds(notices)}")
    stop = stop_check(registry, 2)
    expect(misses, stop["blockers"] == [], f"blockers {stop['blockers']}")
    # Round 3: C D A B, D's seat empty. A new question or challenge to D is refused.
    notices = play(registry, 3, {"C": ring_turn("C", 3, question=question("D")),
                                 "A": ring_turn("A", 3, challenges=[challenge("D")])})
    expect(misses, kinds(notices) == [("target_failed", "q3.1"), ("target_failed", "c3.3.1")],
           f"round 3 notices {kinds(notices)}")
    # A challenge D responded to before failing keeps addressed_unresolved; D's own question
    # stays outstanding for its target.
    registry = fresh(1)
    play(registry, 2, {"B": ring_turn("B", 2, challenges=[challenge("D")]),          # c2.1.1
                       "D": ring_turn("D", 2, question=question("A"),               # q2.3
                                      challenge_moves=[{"challenge_id": "c2.1.1",
                                                        "move": "respond"}])})
    play(registry, 3, {"C": ring_turn("C", 3, challenges=[challenge("D")]),          # c3.1.1
                       "D": FAILED})
    got = registry.challenge_end_states()
    expect(misses, got == {"c2.1.1": "addressed_unresolved", "c3.1.1": "target_failed"},
           f"end states {got}")
    expect(misses, registry.questions["q2.3"].state == "outstanding",
           f"D's own question is {registry.questions['q2.3'].state}")
    try:
        registry.mark_failed("A", 3)
        misses.append("a second failed figure did not assert")
    except AssertionError:
        pass
    return misses


def case_13():
    misses = []
    insufficient_r1 = lambda fig, r: contribution(fig, "insufficient_corpus_basis")
    for label, r1, r2_turns, want in (
            ("rounds 1 and 2", insufficient_r1, {}, ("stop", "persistent_insufficient_basis")),
            ("round 2 only", None, {}, ("continue", "no_stop_signal")),
            ("one failed, three twice", insufficient_r1, {"D": FAILED},
             ("stop", "persistent_insufficient_basis"))):
        registry = RingRegistry(CAST)
        play(registry, 1, default=r1)
        play(registry, 2, r2_turns, default=insufficient_turn)
        stop = stop_check(registry, 2)
        expect(misses, (stop["decision"], stop["reason"]) == want,
               f"{label}: {stop['decision']} · {stop['reason']}")
        expect(misses, all(v in ("other", "failed") for v in stop["votes"].values()),
               f"{label}: votes {stop['votes']}")
    return misses


def case_14():
    misses = []
    for label, status in (("grounded", "grounded"), ("insufficient", "insufficient_corpus_basis")):
        registry = RingRegistry(CAST)
        play(registry, 1, default=lambda fig, r: contribution(fig, status))
        stop = stop_check(registry, 1)
        expect(misses, (stop["decision"], stop["reason"]) == ("continue", "round_1_blind"),
               f"{label}: {stop['decision']} · {stop['reason']}")
    return misses


def case_15():
    misses = []
    registry = fresh(1)
    # Round 2: B C D A. B raises two challenges (A, D); D then fails at seat 3.
    notices = play(registry, 2, {"B": ring_turn("B", 2, challenges=[challenge("A"),
                                                                   challenge("D")]),
                                 "D": FAILED})
    expect(misses, kinds(notices) == [("target_failed", "c2.1.2")], f"round 2: {kinds(notices)}")
    expect(misses, registry.obligations_for("B")["challenges_raised"]["unresolved"] == 1,
           f"B after D failed: {registry.obligations_for('B')['challenges_raised']}")
    # Round 3: C D A B, D's seat empty. B (seat 4) raises a new challenge against C.
    notices = play(registry, 3, {"B": ring_turn("B", 3, ("direct_challenge_remains",),
                                                challenges=[challenge("C")])})
    expect(misses, kinds(notices) == [], f"round 3: {kinds(notices)}")
    expect(misses, "c3.4.1" in registry.challenges, "B's new challenge did not register")
    expect(misses, registry.challenge_end_states() == {
        "c2.1.1": "ignored", "c2.1.2": "target_failed", "c3.4.1": "no_turn_left"},
        f"end states {registry.challenge_end_states()}")
    # P10-J: the target spoke for the last time before it: no turn left. One it responded to is not.
    registry = fresh(1)
    play(registry, 2, {"B": ring_turn("B", 2, challenges=[challenge("A")]),       # c2.1.1
                       "A": ring_turn("A", 2, challenge_moves=[{"challenge_id": "c2.1.1",
                                                                "move": "respond"}])})
    play(registry, 3, {"C": ring_turn("C", 3, question=question("D")),            # q3.1: D is still to speak
                       "A": ring_turn("A", 3, question=question("C")),            # q3.3: C has spoken
                       "B": ring_turn("B", 3, ("direct_challenge_remains",), challenges=[challenge("C")])})
    expect(misses, registry.challenge_end_states() == {"c2.1.1": "addressed_unresolved",
                                                       "c3.4.1": "no_turn_left"},
           f"end states {registry.challenge_end_states()}")
    expect(misses, registry.question_end_states() == {"q3.1": "outstanding", "q3.3": "no_turn_left"}
           and {q.state for q in registry.questions.values()} == {"outstanding"},
           f"questions {registry.question_end_states()}")
    return misses


def case_16():
    misses = []
    for label, data in DECLARATION_BREACHES.items():
        registry = fresh(1)
        turn = RingTurn.model_validate({**data, "challenges": [challenge("A")]})
        # Round 2: B speaks first (seat 1).
        notices = registry.apply(TurnRecord(2, 1, "B", turn))
        kinds_ = [n["kind"] for n in notices]
        is_question = label.startswith("question")
        want = "bad_question" if is_question else "declaration_inconsistent"
        expect(misses, want in kinds_, f"{label}: notices {kinds_}")
        if is_question:
            expect(misses, "q2.1" not in registry.questions, f"{label}: the question registered")
            expect(misses, (2, "B") not in registry.inconsistent,
                   f"{label}: a question breach marked the declarations inconsistent")
        else:
            expect(misses, (2, "B") in registry.inconsistent, f"{label}: not marked inconsistent")
            reason = next(n["reason"] for n in notices if n["kind"] == want)
            about = "insufficiency" if "(10d)" in label else "declarations"  # what was inconsistent
            expect(misses, about in reason, f"{label}: reason {reason!r}")
        # The turn otherwise counts: its challenge registers; the record is what was written.
        expect(misses, "c2.1.1" in registry.challenges, f"{label}: the challenge did not register")
        expect(misses, registry.turn("B", 2) is turn and turn.model_dump() == RingTurn.model_validate(
            {**data, "challenges": [challenge("A")]}).model_dump(), f"{label}: the turn changed")
    return misses


def case_17():
    misses = []
    withdraw = dict(WITHDRAW)
    registry = fresh(1)
    play(registry, 2, {
        "B": ring_turn("B", 2),                                                   # no change
        "C": ring_turn("C", 2, ("no_material_change", "new_evidence")),           # new material
        "D": ring_turn("D", 2, ("changed_position",), change_reasons=REASON),     # movement
        "A": ring_turn("A", 2, ("no_material_change", "refined_position"),        # inconsistent
                       change_reasons=REASON)})
    votes = stop_check(registry, 2)["votes"]
    expect(misses, votes == {"A": "other", "B": "no_material_change",
                             "C": "unchanged_with_new_material", "D": "movement"},
           f"round 2 votes {votes}")
    registry = fresh(1)
    play(registry, 2, {"B": ring_turn("B", 2, ("new_argument",), **{
                           **withdraw, "withdrawals": [{"quote": quote("B")}]}),  # withdrawal
                       "C": ring_turn("C", 2, ("new_argument",)),                 # neither axis
                       "D": FAILED})
    votes = stop_check(registry, 2)["votes"]
    expect(misses, (votes["B"], votes["C"], votes["D"]) == ("movement", "other", "failed"),
           f"withdrawal / new_argument / failed votes {votes}")
    # Only no_material_change is a stop vote: four unchanged-with-new-material do not stop.
    registry = fresh(1)
    play(registry, 2, default=lambda f, r: ring_turn(f, r, ("no_material_change", "new_argument")))
    stop = stop_check(registry, 2)
    expect(misses, (stop["decision"], stop["reason"]) == ("continue", "no_stop_signal")
           and set(stop["votes"].values()) == {"unchanged_with_new_material"},
           f"four unchanged_with_new_material: {stop['decision']} · {stop['votes']}")
    return misses


def case_18():
    misses = []
    data = turn_data("B", 2, ("new_evidence", "no_material_change"))  # the 7310 combination
    try:
        turn, _ = parse_ring_turn([json.dumps(data)])
    except RingTurnInvalid as error:
        return [f"the 7310 turn did not parse: {error.errors}"]
    expect(misses, turn.change_reasons == [], "change_reasons not empty")
    registry = fresh(1)
    notices = play(registry, 2, {"B": turn})
    expect(misses, notices == [], f"notices {notices}")
    stop = stop_check(registry, 2)
    expect(misses, stop["votes"]["B"] == "unchanged_with_new_material", f"vote {stop['votes']}")
    expect(misses, stop["decision"] == "continue", "three no_material_change and B's new "
           "material stopped the ring", )
    return misses


def case_19():
    """d5ec round 2: a figure's real message, refused then, counted now (10d)."""
    misses = []
    text = MILL.read_text(encoding="utf-8")
    try:
        turn, _ = parse_ring_turn([text])
    except RingTurnInvalid as error:
        return [f"the d5ec turn did not parse: {error.errors}"]
    expect(misses, turn.model_dump() == {"schema_version": 4, **json.loads(text)}, "not as written")
    registry = fresh(1)
    notices = [n for n in play(registry, 2, {"B": turn}) if n["figure"] == "B"]
    expect(misses, [(n["kind"], n["ref"], n["reason"]) for n in notices] == [
        ("declaration_inconsistent", "declarations", "insufficiency is given only when the status "
         "is insufficient_corpus_basis (status grounded)")], f"notices {notices}")
    stop = stop_check(registry, 2)
    expect(misses, stop["votes"]["B"] == "other" and stop["decision"] == "continue",
           f"{stop['decision']} {stop['votes']}")
    expect(misses, registry.failed == {}, f"failed {registry.failed}")
    return misses


def case_20():
    """Two such turns, then four in two rounds running: never a failure, never either stop."""
    misses = []
    both = lambda f, r: ring_turn(f, r, insufficiency=insufficiency())
    registry = fresh(1)
    play(registry, 2, {"B": both("B", 2), "C": both("C", 2)})
    stop = stop_check(registry, 2)
    expect(misses, (stop["decision"], stop["reason"], stop["signals"], stop["failed"])
           == ("continue", "no_stop_signal", [], {}), f"two of them: {stop}")
    registry = RingRegistry(CAST)
    play(registry, 1, default=lambda f, r: contribution(f, insufficiency=insufficiency()))
    play(registry, 2, default=both)
    stop = stop_check(registry, 2)
    expect(misses, (stop["decision"], stop["signals"]) == ("continue", [])
           and set(stop["votes"].values()) == {"other"}, f"four, twice: {stop}")
    return misses


CASES = [("1  seat order matches §10; three seats each, none twice", case_1),
         ("2  structure rejects; declaration rules do not", case_2),
         ("3  anchors: verbatim/variants pass; the rest fail", case_3),
         ("4  question limit → limit_exceeded, unregistered", case_4),
         ("5  answers: matched, missing, wrong id", case_5),
         ("6  challenge limit; a close frees a slot", case_6),
         ("7  moves: bad_move; escalation counts as the question", case_7),
         ("8  end states: all five", case_8),
         ("9  stop: strong pattern in round 2", case_9),
         ("10 stop: question and seat-4 challenge block", case_10),
         ("11 the guard: failed ≠ vote; runs to round_cap", case_11),
         ("12 failure: voided, target_failed, responded kept", case_12),
         ("13 persistent insufficiency: twice, once, with a failure", case_13),
         ("14 round 1 never stops", case_14),
         ("15 target_failed frees the raiser's challenge slot", case_15),
         ("16 declaration breaches → notices; the turn counts", case_16),
         ("17 each vote label; only no_material_change stops", case_17),
         ("18 the 7310 turn: parses, applies, new material", case_18),
         ("19 the d5ec turn: as written, one notice, votes other", case_19),
         ("20 grounded with an insufficiency: no failure, no stop", case_20)]


def offline() -> int:
    rows = []
    for label, case in CASES:
        try:
            misses = case()
        except (AssertionError, ValidationError, Exception) as error:  # a crash is a failure
            misses = [f"case raised {error!r}"]
        rows.append((label, misses))
    for label, misses in rows:
        print(f"{'PASS' if not misses else 'FAIL'}  {label}")
        for miss in misses:
            print(f"      {miss}")
    failed = [" ".join(label.split()) for label, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(offline())
