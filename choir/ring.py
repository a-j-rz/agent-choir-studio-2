"""Token-ring's rules as pure functions over turn records (Decisions L1–L3).

No runner, no prompts, no events, no model: 6b wires these in. A turn record is
(round, seat, figure_id, turn), where turn is a Contribution (round 1), a RingTurn (round 2 on)
or FAILED; records are applied in (round, seat) order.

    seat_order(cast, round)         who speaks in which seat
    said_fields(turn) / said_text   what a figure said: the only text an anchor may match (L1)
    anchor_valid(quote, fields)     a 3–40 word verbatim quote within one said field
    RingRegistry                    what code registers from declarations (L2): register, don't
                                    repair or fail; every refusal is a notice
    stop_check(registry, round)     the stop record (L3), with the failed-figure guard (§12)
"""

from dataclasses import dataclass
import re
from typing import NamedTuple

from choir.contribution import Contribution
from choir.ring_turn import (CONTRIBUTION, MOVEMENT, RingTurn, declaration_breaches,
                             question_breach)

FAILED = "failed"
QUESTION_LIMIT = 1   # outstanding questions per figure (§11)
CHALLENGE_LIMIT = 2  # unresolved challenges per figure (§11)
LAST_ROUND = 3  # 4 until P10-J; a run's own limit is in its round_complete events
QUOTE_MIN_WORDS = 3  # a quote anchor's length, in words (L2); figure_ring.md is filled from these
QUOTE_MAX_WORDS = 40


class TurnRecord(NamedTuple):
    round: int
    seat: int
    figure_id: str
    turn: Contribution | RingTurn | str  # str only as FAILED


def seat_order(cast: list[str], round: int) -> list[str]:
    """The cast rotated left by round - 1: R1 ABCD, R2 BCDA, R3 CDAB (§10)."""
    if not 1 <= round <= LAST_ROUND:
        raise ValueError(f"round {round} is outside 1–{LAST_ROUND}")
    shift = (round - 1) % len(cast)
    return list(cast[shift:]) + list(cast[:shift])


def said_fields(turn: Contribution | RingTurn) -> list[str]:
    """Each piece of text the figure said, one per field item. Never passage text, never a
    citation's passage id or fact id (6b adds locators, 7b.2 fact ids, to the transcript
    separately)."""
    fields = [turn.position, turn.reasoning, *turn.extrapolation]
    # V2.1: what it would say to a document's author; the document's own words, quoted beside it, are not its.
    fields += [p.point for p in getattr(turn, "points", ())]
    if turn.insufficiency is not None:
        fields += [turn.insufficiency.looked_for, turn.insufficiency.not_found]
    fields += [c.supports for c in turn.citations]
    fields += [c.supports for c in turn.fact_citations]  # 7b.2: after the passages' supports
    if isinstance(turn, RingTurn):
        if turn.answer is not None:
            fields.append(turn.answer.text)
        if turn.question is not None:
            fields.append(turn.question.text)
        fields += [c.claim for c in turn.challenges]
    return [f for f in fields if f.strip()]


def said_text(turn: Contribution | RingTurn) -> str:
    """The one string 6b puts in the transcript for this turn."""
    return "\n".join(said_fields(turn))


_QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'",
                         "“": '"', "”": '"', "„": '"', "‟": '"'})


def normalise(text: str) -> str:
    """Curly quotes and apostrophes to straight, runs of whitespace to one space; case kept."""
    return re.sub(r"\s+", " ", text.translate(_QUOTES)).strip()


def anchor_valid(quote: str, fields: list[str]) -> bool:
    """QUOTE_MIN_WORDS–QUOTE_MAX_WORDS words, and a substring of one field (never across two),
    after normalise()."""
    quote = normalise(quote)
    if not QUOTE_MIN_WORDS <= len(quote.split()) <= QUOTE_MAX_WORDS:
        return False
    return any(quote in normalise(field) for field in fields)


def notice(kind: str, figure: str, ref: str | None, reason: str) -> dict:
    return {"kind": kind, "figure": figure, "ref": ref, "reason": reason}


@dataclass
class _Question:
    id: str
    asker: str
    to: str
    text: str
    at: tuple[int, int]  # (round, seat) it was asked
    state: str = "outstanding"  # → answered | void_target_failed
    from_challenge: str | None = None


@dataclass
class _Challenge:
    id: str
    raiser: str
    to: str
    claim: str
    at: tuple[int, int]  # (round, seat) it was raised
    state: str = "open"  # → closed | escalated | target_failed
    responded: bool = False


class RingRegistry:
    """One run's registered obligations. apply() each turn record, in order."""

    def __init__(self, cast: list[str]):
        self.cast = list(cast)
        self.records: list[TurnRecord] = []
        self.failed: dict[str, int] = {}  # figure → round it failed
        self.questions: dict[str, _Question] = {}
        self.challenges: dict[str, _Challenge] = {}
        self.inconsistent: set[tuple[int, str]] = set()  # (round, figure) with a declaration breach

    # --- reading the records

    def turn(self, figure: str, round: int) -> Contribution | RingTurn | str | None:
        return next((r.turn for r in self.records
                     if r.figure_id == figure and r.round == round), None)

    def last_spoke(self, figure: str) -> tuple[int, int] | None:
        """(round, seat) of the figure's latest turn that was not a failure."""
        spoken = [(r.round, r.seat) for r in self.records
                  if r.figure_id == figure and r.turn != FAILED]
        return max(spoken) if spoken else None

    def _said_before(self, figure: str, round: int, seat: int) -> list[str]:
        """The said fields of the figure's turns earlier than (round, seat)."""
        return [field for r in self.records
                if r.figure_id == figure and r.turn != FAILED and (r.round, r.seat) < (round, seat)
                for field in said_fields(r.turn)]

    def _outstanding_from(self, figure: str) -> list[_Question]:
        return [q for q in self.questions.values()
                if q.asker == figure and q.state == "outstanding"]

    def _unresolved_from(self, figure: str) -> list[_Challenge]:
        return [c for c in self.challenges.values() if c.raiser == figure and c.state == "open"]

    def _target_problem(self, figure: str, to: str) -> tuple[str, str] | None:
        if to not in self.cast or to == figure:
            return "bad_target", f"{to!r} is not another figure in the cast"
        if to in self.failed:
            return "target_failed", f"{to} failed in round {self.failed[to]}"
        return None

    # --- applying a turn

    def apply(self, record: TurnRecord) -> list[dict]:
        """Process one turn record, in order. Returns notices; never raises for bookkeeping."""
        round, seat, figure, turn = record
        assert figure in self.cast, f"{figure} is not in the cast"
        assert figure not in self.failed, f"{figure} failed in round {self.failed[figure]}"
        assert not self.records or (round, seat) > (self.records[-1].round, self.records[-1].seat)
        self.records.append(record)
        if turn == FAILED:
            return self.mark_failed(figure, round)
        if isinstance(turn, Contribution):
            assert round == 1, "a Contribution is a round 1 turn"
            return []
        assert isinstance(turn, RingTurn) and round >= 2, "a RingTurn is a turn of round 2 or later"

        at = (round, seat)
        notices: list[dict] = []
        owed = [q for q in self.questions.values() if q.to == figure and q.state == "outstanding"]

        # 0. Declarations (L9): a breach is a notice and an `other` vote; the turn still counts.
        for breach in declaration_breaches(turn):
            notices.append(notice("declaration_inconsistent", figure, "declarations", breach))
            self.inconsistent.add((round, figure))

        # 1. The answer (first, as in the schema).
        if turn.answer is not None:
            q = self.questions.get(turn.answer.question_id)
            if q is not None and q.state == "outstanding" and q.to == figure:
                q.state = "answered"
            else:
                notices.append(notice("answer_unmatched", figure, turn.answer.question_id,
                                      "no outstanding question with this id is addressed to "
                                      f"{figure}"))

        # 2. Withdrawals: anchored in the figure's own earlier turns.
        own = self._said_before(figure, round, seat)
        for i, w in enumerate(turn.withdrawals, 1):
            if not anchor_valid(w.quote, own):
                notices.append(notice("anchor_not_found", figure, f"withdrawals[{i}]",
                                      f"not in {figure}'s own earlier said text"))

        # 3. Stances: anchored in the named figure's earlier turns.
        for i, s in enumerate(turn.stances, 1):
            if s.to not in self.cast or s.to == figure:
                notices.append(notice("bad_target", figure, f"stances[{i}]",
                                      f"{s.to!r} is not another figure in the cast"))
            elif not anchor_valid(s.quote, self._said_before(s.to, round, seat)):
                notices.append(notice("anchor_not_found", figure, f"stances[{i}]",
                                      f"not in {s.to}'s earlier said text"))

        # 4. Moves, before new challenges: closing frees a slot in the same turn.
        for m in turn.challenge_moves:
            c = self.challenges.get(m.challenge_id)
            if c is None or c.state != "open":
                notices.append(notice("bad_move", figure, m.challenge_id,
                                      "no open challenge with this id"))
            elif m.move == "respond" and figure != c.to:
                notices.append(notice("bad_move", figure, c.id, f"only {c.to}, the target, "
                                      "may respond"))
            elif m.move == "close" and figure != c.raiser:
                notices.append(notice("bad_move", figure, c.id, f"only {c.raiser}, the raiser, "
                                      "may close"))
            elif m.move == "respond":
                c.responded = True
            else:
                c.state = "closed"

        # 5. The question.
        if turn.question is not None:
            qd, qid = turn.question, f"q{round}.{seat}"
            bad = question_breach(turn)
            problem = ("bad_question", bad) if bad else self._target_problem(figure, qd.to)
            escalates = self.challenges.get(qd.from_challenge) if qd.from_challenge else None
            if problem is None and len(self._outstanding_from(figure)) >= QUESTION_LIMIT:
                problem = ("limit_exceeded", f"{figure} already has an outstanding question: "
                           f"{self._outstanding_from(figure)[0].id}")
            if problem is None and not anchor_valid(qd.quote, self._said_before(qd.to, round, seat)):
                problem = ("anchor_not_found", f"not in {qd.to}'s earlier said text")
            if problem is None and qd.from_challenge is not None and not (
                    escalates is not None and escalates.raiser == figure
                    and escalates.state == "open" and escalates.to == qd.to):
                problem = ("bad_escalation", f"{qd.from_challenge} is not {figure}'s own open "
                           f"challenge against {qd.to}")
            if problem is None:
                self.questions[qid] = _Question(qid, figure, qd.to, qd.text, at,
                                                from_challenge=qd.from_challenge)
                if escalates is not None:
                    escalates.state = "escalated"
            else:
                notices.append(notice(problem[0], figure, qid, problem[1]))

        # 6. Challenges.
        for n, cd in enumerate(turn.challenges, 1):
            cid = f"c{round}.{seat}.{n}"
            problem = self._target_problem(figure, cd.to)
            if problem is None and len(self._unresolved_from(figure)) >= CHALLENGE_LIMIT:
                problem = ("limit_exceeded", f"{figure} already has {CHALLENGE_LIMIT} unresolved "
                           "challenges")
            if problem is None and not anchor_valid(cd.quote, self._said_before(cd.to, round, seat)):
                problem = ("anchor_not_found", f"not in {cd.to}'s earlier said text")
            if problem is None:
                self.challenges[cid] = _Challenge(cid, figure, cd.to, cd.claim, at)
            else:
                notices.append(notice(problem[0], figure, cid, problem[1]))

        # 7. A question owed and not answered stays outstanding.
        for q in owed:
            if q.state == "outstanding":
                notices.append(notice("answer_missing", figure, q.id,
                                      f"{q.asker}'s question was not answered"))
        return notices

    def mark_failed(self, figure: str, round: int) -> list[dict]:
        """Permanent for the run. A second failed figure is the runner's hard fail (§14, 6b)."""
        assert not self.failed or figure in self.failed, (
            f"a second figure failed ({figure} after {list(self.failed)}): the run hard-fails")
        assert figure not in self.failed, f"{figure} already failed"
        self.failed[figure] = round
        notices = []
        for q in self.questions.values():
            if q.to == figure and q.state == "outstanding":
                q.state = "void_target_failed"
                notices.append(notice("void_target_failed", q.asker, q.id,
                                      f"{figure} failed in round {round}"))
        for c in self.challenges.values():
            if c.to == figure and c.state == "open" and not c.responded:
                c.state = "target_failed"
                notices.append(notice("target_failed", c.raiser, c.id,
                                      f"{figure} failed in round {round}"))
        return notices

    # --- reading the registry

    def obligations_for(self, figure: str) -> dict:
        """What 6b states in the figure's input."""
        mine = self._unresolved_from(figure)
        own = self._outstanding_from(figure)
        return {
            "must_answer": [{"id": q.id, "from": q.asker, "text": q.text}
                            for q in self.questions.values()
                            if q.to == figure and q.state == "outstanding"],
            "own_question": ({"id": own[0].id, "to": own[0].to, "text": own[0].text}
                             if own else None),
            "challenges_raised": {"unresolved": len(mine), "limit": CHALLENGE_LIMIT,
                                  "ids": [c.id for c in mine]},
            "challenges_against": [{"id": c.id, "from": c.raiser, "claim": c.claim,
                                    "responded": c.responded}
                                   for c in self.challenges.values()
                                   if c.to == figure and c.state == "open"],
        }

    def no_turn_left(self, to: str, at: tuple[int, int]) -> bool:
        """The figure finished no turn after `at`: whatever was put to it then, it could not answer."""
        spoke = self.last_spoke(to)
        return spoke is None or spoke <= at

    def challenge_end_states(self) -> dict[str, str]:
        """Read from moves, never inferred (L2). `ignored` only where the target had a turn to respond in;
        an open challenge that came after its last one is `no_turn_left` (P10-J)."""
        states = {}
        for c in self.challenges.values():
            if c.state == "closed":
                states[c.id] = "resolved"
            elif c.state in ("escalated", "target_failed"):
                states[c.id] = c.state
            else:
                states[c.id] = ("addressed_unresolved" if c.responded else
                                "no_turn_left" if self.no_turn_left(c.to, c.at) else "ignored")
        return states

    def question_end_states(self) -> dict[str, str]:
        """As the Editor is told them (P10-J): the registry's own state, but for an outstanding question
        that came after its target's last turn."""
        return {q.id: "no_turn_left" if q.state == "outstanding" and self.no_turn_left(q.to, q.at)
                else q.state for q in self.questions.values()}

    def blockers(self) -> list[dict]:
        """Every outstanding question; every open challenge whose target has not spoken since."""
        found = [{"kind": "question", "id": q.id, "from": q.asker, "to": q.to}
                 for q in self.questions.values() if q.state == "outstanding"]
        for c in self.challenges.values():
            if c.state != "open" or c.to in self.failed:
                continue
            if self.no_turn_left(c.to, c.at):
                found.append({"kind": "challenge", "id": c.id, "from": c.raiser, "to": c.to})
        return found


def _vote(turn, inconsistent: bool = False) -> str:
    """failed · other (any declaration breach) · no_material_change (the only stop vote) ·
    unchanged_with_new_material (beside new_argument / new_evidence) · movement (position:
    changed, refined, or a withdrawal) · other (L9)."""
    if turn is None or turn == FAILED:
        return "failed"
    if isinstance(turn, RingTurn):
        if inconsistent:
            return "other"
        declared = set(turn.declarations)
        if "no_material_change" in declared:
            return ("unchanged_with_new_material" if declared & set(CONTRIBUTION)
                    else "no_material_change")
        if declared & set(MOVEMENT) or turn.withdrawals:
            return "movement"
    return "other"


def _insufficient(turn) -> bool:
    return turn not in (None, FAILED) and turn.status == "insufficient_corpus_basis"


def stop_check(registry: RingRegistry, round: int) -> dict:
    """The stop record at the end of `round` (L3). JSON-serialisable."""
    cast = registry.cast
    votes = {f: ("failed" if f in registry.failed
                 else _vote(registry.turn(f, round), (round, f) in registry.inconsistent))
             for f in cast}
    positions = {}
    for f in cast:
        this, last = registry.turn(f, round), registry.turn(f, round - 1)
        positions[f] = {"this_round": None if this in (None, FAILED) else this.position,
                        "last_round": None if last in (None, FAILED) else last.position}
    record = {"round": round, "decision": "continue", "reason": None, "signals": [],
              "votes": votes, "blockers": registry.blockers(), "failed": dict(registry.failed),
              "positions": positions}
    if round == 1:
        record["reason"] = "round_1_blind"
        return record

    blocked = bool(record["blockers"])
    live = [f for f in cast if f not in registry.failed]
    holds = []
    # The strong pattern: a failed figure votes "failed", never no_material_change (§12 guard);
    # unchanged_with_new_material is no stop vote: §12 asks for no new evidence (L9).
    if not blocked and all(v == "no_material_change" for v in votes.values()):
        holds.append("all_no_material_change")
    if not blocked and live and all(_insufficient(registry.turn(f, round))
                                    and _insufficient(registry.turn(f, round - 1)) for f in live):
        holds.append("persistent_insufficient_basis")
    record["signals"] = holds + [f"strong_pattern_unavailable: {f}" for f in registry.failed]

    if round >= LAST_ROUND:
        record.update(decision="stop", reason="round_cap")
    elif holds:
        record.update(decision="stop", reason=holds[0])
    else:
        record["reason"] = "blocked" if blocked else "no_stop_signal"
    return record
