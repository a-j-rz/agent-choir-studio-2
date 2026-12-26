"""The scripted veneer (Phase 10b; Decisions K23): the short lines around the model's words.

    script(view) -> dict     pure and deterministic; reads choir.view.build_view's output, and
                             the roster for a full name

The one place that holds written lines. Display only: no model's input ever carries one. A line
says only what a field says and never reads the prose. Among a field's variants the event's seq
chooses, so a trace always reads the same, and the addressee never does: they give a name and
nothing else. No title, only the bare name. No line of a kind is used twice running: the next
variant is taken instead, which depends on what was said earlier and never on what comes later.

A line is {"voice": "figure" | "narrator", "parts": [{"text"} | {"figure_id", "name"}]}. Where the
fields give no line, it is None and the page shows its plain label.

An arrival (P10-J) is two things: the narrator's line, `arrives`, always; and under it `greets`, the
figure's greeting: its own printed words where phrases.json has them, else a line of GREETINGS, else
None. Only the first carries `own`.

Round 1 of a chat (P11-A_18) has a line of its own, `opens_round_1`, given from the moment the cast is
fixed and before any turn: `rounds` holds only rounds that have a turn, and the page draws this one first.
Nobody hears anybody in round 1, and it says so. A run in private rooms has none.

The last words, the line before them and "rest their cases" wait for the last round, which is the run's
own (view["last_round"]), never today's.

A figure's own printed words (P10-H; choir/phrases.json, read once, at import). The first time in a
run that a figure needs a line of a kind it has a phrase for, the line carries `own`: {"shown",
"source", "passage_id", "to"}, `to` the addressee where our line names one, else None. `parts` then
holds only words of ours that follow, or nothing: the two never share a string, and no name goes
inside the printed words. After that, and for every other kind, the line is ours. Two figures can share
a phrase: where its words are those of the last line shown of that kind, the line is ours this time, and
the phrase waits for that figure's next. The speaker, the kind, what that speaker has used and the last
line of the kind decide it; the addressee never does.
"""

import json
from pathlib import Path
import re
from typing import Any

SHORT = {"marcus_aurelius": "Marcus", "sun_tzu": "Sun Tzu", "saint_paul": "Paul",
         "murasaki_shikibu": "Murasaki"}  # Shikibu was a court title, not her name

# figure → kind → {printed, shown, passage_id, source}. Lower case: these are not lines we wrote.
phrases = json.loads(Path(__file__).with_name("phrases.json").read_text(encoding="utf-8"))["figures"]

# The roster: full names, for the one line about a figure who is in no cast yet; handles, for the two casts.
_ROSTER = json.loads((Path(__file__).resolve().parent.parent / "host" / "roster.json").read_text(
    encoding="utf-8"))["figures"]
FULL = {f["figure_id"]: f["name"] for f in _ROSTER}
HANDLES = {f["figure_id"]: f["handle"] for f in _ROSTER}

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
HELD = ("I hold to my position.", "I rest on what I have said.",
        "My position stands as it was.")
HELD_AT_THE_END = ("I stand by what I have said.",)  # `last` follows it
MORE = ("I have something to add.", "I bring something new.")
CHALLENGE_STANDS = "My challenge stands."
LAST = ("That is my final position on the matter.", "There I rest my case.",
        "That is where I stand.")
# figure id → a greeting for a figure with no printed one, in its voice. Approved by the owner, line by
# line (P10-J).
GREETINGS = {
    "aristotle": "Χαίρετε.",
    "sun_tzu": "諸君。",
    "niccolo_machiavelli": "Buongiorno. I come in peace.",
    "rene_descartes": "Bonjour. I think.",
    "thomas_hobbes": "Good morrow. I shall be brief.",
    "john_locke": "Good day. I come with no preconceptions.",
    "adam_smith": "Guid day tae ye.",
    "immanuel_kant": "Guten Tag. I am punctual, as ever.",
    "karl_marx": "Guten Tag, comrades.",
    "charles_darwin": "How do you do? I came by slow degrees.",
    "maria_montessori": "Buongiorno. Don't mind me; I'm only observing.",
}

# ---- The narrator's voice.
ARRIVES = "{name} has arrived."
FAILED = "{name} has dropped out."
OPENS_ROUND_1 = ("Round 1. Each has prepared an opening argument alone, without hearing the others. "
                 "Whoever is ready first speaks first. The debate begins once everyone has been heard.")
OPENS = "Round {n}. {first} speaks first."
OPENS_ROUND_2 = OPENS + " Each now hears everyone who has spoken."
ENDS = {
    "round_1_blind": "Round 1 ends. Everyone has been heard, and the debate begins.",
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
# While the Host chooses and its reply is read as it is written (P10-J); until then, NOW's line.
READS = "The Host reads what came back."
CONSIDERS = "The Host is considering {name}."  # the full name: nobody is in the room yet
NAMES_FOUR = "The Host names its four."
ASKS_ORACLE = "{name} turns to the Oracle."  # while a request waits; the latest, if several do

_SLOT = re.compile(r"(\{\w+\})")


def short(figure_id: str, name: str | None) -> str:
    return SHORT.get(figure_id) or str(name or figure_id).split(" ")[-1]


def script(view: dict[str, Any]) -> dict[str, Any]:
    people = {c["figure_id"]: short(c["figure_id"], c["name"]) for c in view["cast"]}
    own = _Own()
    turns = _turns(view["turns"], people, own, view["last_round"])
    return {
        "cast": {c["figure_id"]: {"short": people[c["figure_id"]], **_arrival(c, people, own)}
                 for c in view["cast"]},
        "two_casts": _two_casts(view),
        "turns": turns,
        "opens_round_1": _opens_round_1(view),
        "rounds": _rounds(view, people),
        "failures": [_narrator(FAILED, name=[_person(people, t["figure_id"])])
                     for t in view["turns"] if t["state"] == "failed"],
        "editor": None if view["editor"]["state"] == "waiting" else _narrator(EDITOR),
        "now": _now(view),
        "asks": _asks(view["turns"], people)}


def _two_casts(view) -> dict[str, dict[str, str]]:
    """Everyone in either of the Host's two fours, as their cards call them: {figure id: {short, handle}}.
    Empty where there were no alternates (P10-J)."""
    fours = [p["proposal"] for p in view["pauses"] if p["proposal"] and p["proposal"]["alternates"]]
    people = [c for p in fours for c in (*p["cast"], *p["alternates"])]
    if view["host"] and view["host"]["alternates"]:
        people += [*view["host"]["chosen"], *view["host"]["alternates"]]
    return {c["figure_id"]: {"short": short(c["figure_id"], c["name"]),
                             "handle": HANDLES.get(c["figure_id"], "")} for c in people}


def _arrival(member, people, own: "_Own") -> dict[str, Any]:
    figure_id = member["figure_id"]
    if member["state"] == "not_arrived":
        return {"arrives": None, "greets": None}
    ours = GREETINGS.get(figure_id)
    greeting = _line("figure", ours) if ours else None
    return {"arrives": _narrator(ARRIVES, name=[_person(people, figure_id)]),
            "greets": own.line(figure_id, "arrives") or greeting}


def _now(view) -> dict[str, Any] | None:
    if view["now"] not in NOW:
        return None
    choosing = view["progress"]["cast"] if view["now"] == "casting" else None
    if choosing is None or choosing["written"] is None:  # still searching, or the reply is read whole
        return _narrator(NOW[view["now"]])
    if choosing["writing"]:
        return _narrator(CONSIDERS, name=[{
            "figure_id": choosing["writing"], "name": FULL.get(choosing["writing"], choosing["writing"])}])
    return _narrator(NAMES_FOUR if choosing["written"] else READS)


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


class _Own:
    """A figure's own printed words, each kind once in a run and never the words just shown. Asked in
    the order things were said, like _Variants; a line that is withheld never asks."""

    def __init__(self):
        self.used: set[tuple[str, str]] = set()
        self.last: dict[str, str | None] = {}  # kind → the printed words last shown; None: ours were

    def line(self, figure_id: str, kind: str, to: dict[str, str] | None = None,
             follows: str = "") -> dict[str, Any] | None:
        """The line in the figure's own words, `follows` ours after them; None: the line is ours."""
        phrase = phrases.get(figure_id, {}).get(kind)
        if (phrase is None or (figure_id, kind) in self.used
                or phrase["shown"] == self.last.get(kind)):
            self.last[kind] = None
            return None
        self.used.add((figure_id, kind))
        self.last[kind] = phrase["shown"]
        return {"voice": "figure", "parts": [{"text": follows}] if follows else [],
                "own": {"shown": phrase["shown"], "source": phrase["source"],
                        "passage_id": phrase["passage_id"], "to": to}}


def _names(people: list[dict[str, str]]) -> list[dict[str, str]]:
    """Name parts as a list in prose: A, B and C."""
    out: list[dict[str, str]] = []
    for i, person in enumerate(people):
        if i:
            out.append({"text": " and " if i == len(people) - 1 else ", "})
        out.append(person)
    return out


# ---------------------------------------------------------------- the turns


def _turns(turns: list[dict[str, Any]], people: dict[str, str], own: _Own,
           last_round: int | None) -> list[dict[str, Any]]:
    """One per turn, in the view's order; chosen in the order spoken. Round 1's lanes finish in any
    order, and an earlier line may not depend on a later one."""
    out = [{"oracle": [], "answer": None, "withdrawals": [], "stances": [], "declares": None,
            "question": None, "challenges": [], "last": None} for _ in turns]
    variants = _Variants()
    asked = sorted((o["seq"], i, n) for i, t in enumerate(turns)
                   for n, o in enumerate(t["private"]["oracle"]))
    for seq, i, n in asked:
        ours = _line("figure", variants.pick(ORACLE, seq, n))
        out[i]["oracle"].append(own.line(turns[i]["figure_id"], "asks_oracle") or ours)
    spoken = sorted((t["seq"], i) for i, t in enumerate(turns) if t["said"] is not None)
    for _, i in spoken:
        out[i].update(_spoken(turns[i], people, variants.pick, own, last_round))
    return out


def _spoken(turn: dict[str, Any], people: dict[str, str], pick, own: _Own,
            last_round: int | None) -> dict[str, Any]:
    """Our line is picked even where the figure's own words replace it, so that every other line of
    the run is the one it would have been."""
    said, seq, speaker = turn["said"], turn["seq"], turn["figure_id"]
    at_the_end = turn["round"] is not None and turn["round"] == last_round
    out: dict[str, Any] = {}

    def to(kind, variants, obj, index=0):
        """None, so the page's plain label, for a target the registry refused: a figure naming
        itself, or nobody in the cast."""
        if not variants or (obj.get("notice") or {}).get("kind") == "bad_target":
            return None
        person = _person(people, obj["to"], obj.get("to_name"))
        ours = _line("figure", pick(variants, seq, index), to=[person])
        return own.line(speaker, kind, to=person) or ours

    if said["answer"]:
        ours = _line("figure", pick(ANSWER, seq))
        out["answer"] = own.line(speaker, "answers") or ours
    out["withdrawals"] = [_line("figure", pick(WITHDRAWAL, seq, i))
                          for i in range(len(said["withdrawals"]))]
    out["stances"] = [to(s.get("relation"), RELATIONS.get(s.get("relation")), s, i)
                      for i, s in enumerate(said["stances"])]
    if said["question"]:
        out["question"] = to("asks", QUESTION, said["question"])
    out["challenges"] = [to("challenges", CHALLENGE, c, i) for i, c in enumerate(said["challenges"])]
    out["declares"] = _declares(turn, pick, own, at_the_end)
    if at_the_end and not _insufficient(said):
        ours = _line("figure", pick(LAST, seq))
        out["last"] = own.line(speaker, "rests") or ours
    return out


def _insufficient(said) -> bool:
    return (said["status"] == "insufficient_corpus_basis"
            or "insufficient_corpus_basis" in said["declarations"])


def _declares(turn, pick, own: _Own, at_the_end: bool) -> dict[str, Any] | None:
    """The figure's own declarations in one line. None when the registry found them
    contradictory: the page then shows them as declared, with the notice, never smoothed."""
    said = turn["said"]
    declared = set(said["declarations"])
    if said["declaration_notices"]:
        return None
    more = declared & {"new_evidence", "new_argument"}
    if _insufficient(said):
        kind, variants = "falls_short", INSUFFICIENT
    elif "changed_position" in declared:
        kind, variants = "changes", CHANGED
    elif "refined_position" in declared:
        kind, variants = "refines", REFINED
    elif "no_material_change" in declared:
        kind, variants = (("holds_with_more", HELD_WITH_MORE) if more else
                          ("holds", HELD_AT_THE_END if at_the_end else HELD))
    else:
        kind, variants = None, MORE if more else ()  # no printed words for this one
    words = [pick(variants, turn["seq"])] if variants else []
    follows = CHALLENGE_STANDS if "direct_challenge_remains" in declared else ""
    if follows:
        words.append(follows)
    ours = _line("figure", " ".join(words)) if words else None
    return kind and own.line(turn["figure_id"], kind, follows=follows) or ours


# ---------------------------------------------------------------- the rounds


def _opens_round_1(view) -> dict[str, Any] | None:
    """A chat's, once its cast is fixed; None in private rooms. A chat as the page knows one: the Host
    routed it so, or the trace has a later round."""
    chat = not view["run"].get("topology") and (  # P12-A_01b: a solo or openings run is no chat
        (view["host"] or {}).get("topology") == "token_ring" or bool(view["rounds"])
        or any((t["round"] or 0) > 1 for t in view["turns"]))
    return _narrator(OPENS_ROUND_1) if chat and view["cast"] else None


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
            if stop.get("decision") == "stop" and n < view["last_round"] else None})
    return out
