"""The scripted veneer (Phase 10b; Decisions K23): the short lines around the model's words.

    script(view) -> dict     pure and deterministic; reads choir.view.build_view's output only

The one place that holds written lines. Display only: no model's input ever carries one. A line
says only what a field says and never reads the prose. Among a field's variants the event's seq
chooses, so a trace always reads the same, and the addressee never does: they give a name and
nothing else. No title, only the bare name. No line of a kind is used twice running: the next
variant is taken instead, which depends on what was said earlier and never on what comes later.

A line is {"voice": "figure" | "narrator", "parts": [{"text"} | {"figure_id", "name"}]}. Where the
fields give no line, it is None and the page shows its plain label.
"""

import re
from typing import Any

from choir.ring import LAST_ROUND

SHORT = {"marcus_aurelius": "Marcus", "sun_tzu": "Sun Tzu", "saint_paul": "Paul"}

# ---- The figure's voice. {to} is the addressee's short name.
RELATIONS = {
    "agrees": ("{to}, I agree with you here.", "On this I agree with {to}.",
               "{to} is right about this."),
    "disagrees": ("{to}, I disagree with you here.", "On this I part from {to}.",
                  "I cannot agree with {to} on this."),
    "builds_on": ("{to}, let me build on this.", "I would add to what {to} says.",
                  "Let me take {to}’s point further."),
}
QUESTION = ("{to}, I have a question for you.", "Let me ask {to} this.")
CHALLENGE = ("{to}, I challenge this.", "I put this to {to}.")
ANSWER = ("To answer the question put to me:", "My answer to the question:")
WITHDRAWAL = ("I take this back.", "I withdraw this.")
ORACLE = ("Oracle, explain this to me.", "Oracle, what is this?")
INSUFFICIENT = ("My writings don’t reach this question.",
                "I find nothing in my writings that settles this.",
                "I cannot answer this from what I wrote.")
CHANGED = ("I have changed my mind.", "My position has changed.")
REFINED = ("Let me put that more exactly.", "I would refine what I said.",
           "I have refined my position.")
HELD_WITH_MORE = ("My position stands, and I have more to bring to it.",
                  "I have not moved, but I bring more.",
                  "I hold to what I said, with something to add.",
                  "I am where I was, but there is more to say.",
                  "I keep my position and add to it.",
                  "My view is unchanged, though I have more to bring.")
HELD = ("I have nothing to add. My case rests.", "I rest on what I have said.",
        "My position stands as it was.")
HELD_AT_THE_END = ("I have nothing to add.",)  # `last` follows it
MORE = ("I have something to add.", "I bring something new.")
CHALLENGE_STANDS = "My challenge stands."
LAST = ("That is my final position on the matter.", "There I rest my case.",
        "That is where I stand.")

# ---- The narrator's voice.
ARRIVES = "{name} has arrived."
FAILED = "{name} has dropped out."
OPENS = "Round {n}. {first} speaks first."
OPENS_ROUND_2 = OPENS + " Each now hears everyone who has spoken."
ENDS = {
    "round_1_blind": "Round 1 ends. The walls come down.",
    "no_stop_signal": "Round {n} ends. No reason to stop yet, so it goes on.",
    "blocked": "Round {n} ends. Someone is still owed a reply, so it goes on.",
    "all_no_material_change": "Round {n} ends. Nobody moved and nobody brought anything new, so "
                              "it stops here.",
    "persistent_insufficient_basis": "Round {n} ends. Their writings cannot settle it, so it "
                                     "stops here.",
    "round_cap": "Round {n} ends. That is the limit.",
}
ENDS_HARD_FAIL = "Round {n} ends. Two figures have failed, so the run stops."
RESTS = "{names} rest their cases."
EDITOR = "The Editor weighs what they said."
# What is happening now, while a run is live. The other codes need no line: the pause's card, the
# figures or the Editor's own line shows them.
NOW = {
    "triage": "The Host reads the question.",
    "scoring": "The Host weighs how hard it is.",
    "researching": "The Researcher looks for the facts it needs.",
    "casting": "The Host looks for four who can speak to it.",
    "gathering": "The four are on their way.",
    "detecting": "The Detective goes over every turn.",
}
ASKS_ORACLE = "{name} turns to the Oracle."  # while a request waits; the latest, if several do

_SLOT = re.compile(r"(\{\w+\})")


def short(figure_id: str, name: str | None) -> str:
    return SHORT.get(figure_id) or str(name or figure_id).split(" ")[-1]


def script(view: dict[str, Any]) -> dict[str, Any]:
    people = {c["figure_id"]: short(c["figure_id"], c["name"]) for c in view["cast"]}
    turns = _turns(view["turns"], people)
    return {
        "cast": {c["figure_id"]: {
            "short": people[c["figure_id"]],
            "arrives": None if c["state"] == "not_arrived" else
            _narrator(ARRIVES, name=[_person(people, c["figure_id"])])} for c in view["cast"]},
        "turns": turns,
        "rounds": _rounds(view, people),
        "failures": [_narrator(FAILED, name=[_person(people, t["figure_id"])])
                     for t in view["turns"] if t["state"] == "failed"],
        "editor": None if view["editor"]["state"] == "waiting" else _narrator(EDITOR),
        "now": _narrator(NOW[view["now"]]) if view["now"] in NOW else None,
        "asks": _asks(view["turns"], people)}


def _asks(turns, people) -> dict[str, Any] | None:
    waiting = [(o["seq"], t["figure_id"]) for t in turns for o in t["private"]["oracle"]
               if o["outcome"] == "waiting"]
    return _narrator(ASKS_ORACLE, name=[_person(people, max(waiting)[1])]) if waiting else None


# ---------------------------------------------------------------- lines


def _person(people, figure_id, name=None) -> dict[str, str]:
    return {"figure_id": figure_id, "name": people.get(figure_id) or short(figure_id, name)}


def _line(voice: str, template: str, **slots) -> dict[str, Any]:
    """The template with each {slot} filled: a list of parts, or a plain value as text."""
    parts: list[dict[str, str]] = []
    for piece in filter(None, _SLOT.split(template)):
        value = slots[piece[1:-1]] if _SLOT.fullmatch(piece) else piece
        for part in value if isinstance(value, list) else [{"text": str(value)}]:
            if "text" in part and parts and "text" in parts[-1]:
                parts[-1] = {"text": parts[-1]["text"] + part["text"]}
            else:
                parts.append(part)
    return {"voice": voice, "parts": parts}


def _narrator(template: str, **slots) -> dict[str, Any]:
    return _line("narrator", template, **slots)


class _Variants:
    """Chooses among a kind's variants by event seq, never the same one twice running. Asked in
    the order things were said, so a prefix of a run is given the same lines as the whole."""

    def __init__(self):
        self.used: dict[tuple[str, ...], int] = {}  # a kind of line → the variant last used

    def pick(self, variants: tuple[str, ...], seq: int | None, index: int = 0) -> str:
        chosen = ((seq or 0) + index) % len(variants)
        if self.used.get(variants) == chosen:
            chosen = (chosen + 1) % len(variants)
        self.used[variants] = chosen
        return variants[chosen]


def _names(people: list[dict[str, str]]) -> list[dict[str, str]]:
    """Name parts as a list in prose: A, B and C."""
    out: list[dict[str, str]] = []
    for i, person in enumerate(people):
        if i:
            out.append({"text": " and " if i == len(people) - 1 else ", "})
        out.append(person)
    return out


# ---------------------------------------------------------------- the turns


def _turns(turns: list[dict[str, Any]], people: dict[str, str]) -> list[dict[str, Any]]:
    """One per turn, in the view's order; chosen in the order spoken. Round 1's lanes finish in any
    order, and an earlier line may not depend on a later one."""
    out = [{"oracle": [], "answer": None, "withdrawals": [], "stances": [], "declares": None,
            "question": None, "challenges": [], "last": None} for _ in turns]
    variants = _Variants()
    asked = sorted((o["seq"], i, n) for i, t in enumerate(turns)
                   for n, o in enumerate(t["private"]["oracle"]))
    for seq, i, n in asked:
        out[i]["oracle"].append(_line("figure", variants.pick(ORACLE, seq, n)))
    spoken = sorted((t["seq"], i) for i, t in enumerate(turns) if t["said"] is not None)
    for _, i in spoken:
        out[i].update(_spoken(turns[i], people, variants.pick))
    return out


def _spoken(turn: dict[str, Any], people: dict[str, str], pick) -> dict[str, Any]:
    said, seq = turn["said"], turn["seq"]
    out: dict[str, Any] = {}

    def to(variants, obj, index=0):
        """None, so the page's plain label, for a target the registry refused: a figure naming
        itself, or nobody in the cast."""
        if not variants or (obj.get("notice") or {}).get("kind") == "bad_target":
            return None
        return _line("figure", pick(variants, seq, index),
                     to=[_person(people, obj["to"], obj.get("to_name"))])

    if said["answer"]:
        out["answer"] = _line("figure", pick(ANSWER, seq))
    out["withdrawals"] = [_line("figure", pick(WITHDRAWAL, seq, i))
                          for i in range(len(said["withdrawals"]))]
    out["stances"] = [to(RELATIONS.get(s.get("relation")), s, i)
                      for i, s in enumerate(said["stances"])]
    if said["question"]:
        out["question"] = to(QUESTION, said["question"])
    out["challenges"] = [to(CHALLENGE, c, i) for i, c in enumerate(said["challenges"])]
    out["declares"] = _declares(turn, pick)
    if turn["round"] == LAST_ROUND and not _insufficient(said):
        out["last"] = _line("figure", pick(LAST, seq))
    return out


def _insufficient(said) -> bool:
    return (said["status"] == "insufficient_corpus_basis"
            or "insufficient_corpus_basis" in said["declarations"])


def _declares(turn, pick) -> dict[str, Any] | None:
    """The figure's own declarations in one line. None when the registry found them
    contradictory: the page then shows them as declared, with the notice, never smoothed."""
    said = turn["said"]
    declared = set(said["declarations"])
    if said["declaration_notices"]:
        return None
    more = declared & {"new_evidence", "new_argument"}
    if _insufficient(said):
        variants = INSUFFICIENT
    elif "changed_position" in declared:
        variants = CHANGED
    elif "refined_position" in declared:
        variants = REFINED
    elif "no_material_change" in declared:
        variants = (HELD_WITH_MORE if more else
                    HELD_AT_THE_END if turn["round"] == LAST_ROUND else HELD)
    else:
        variants = MORE if more else ()
    words = [pick(variants, turn["seq"])] if variants else []
    if "direct_challenge_remains" in declared:
        words.append(CHALLENGE_STANDS)
    return _line("figure", " ".join(words)) if words else None


# ---------------------------------------------------------------- the rounds


def _rounds(view, people) -> list[dict[str, Any]]:
    """One per round with a turn in the view. Hub-and-spoke has none."""
    ended = {r["round"]: r for r in view["rounds"]}
    live = [_person(people, c["figure_id"]) for c in view["cast"]
            if c["state"] not in ("failed", "cancelled")]
    out = []
    for n in sorted({t["round"] for t in view["turns"] if t["round"] is not None}):
        first = next(t["figure_id"] for t in view["turns"] if t["round"] == n)
        end = ended.get(n)
        stop = (end or {}).get("stop") or {}
        template = (None if end is None else ENDS_HARD_FAIL if end["hard_fail"]
                    else ENDS.get(stop.get("reason")))
        out.append({
            "round": n,
            "opens": None if n == 1 else _narrator(OPENS_ROUND_2 if n == 2 else OPENS, n=n,
                                                   first=[_person(people, first)]),
            "ends": template and _narrator(template, n=n),
            "rests": _narrator(RESTS, names=_names(live))
            if stop.get("decision") == "stop" and n < LAST_ROUND else None})
    return out
