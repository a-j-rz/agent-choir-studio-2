"""What each figure said about which place in a document (V2.1; Decisions S21). Pure: no model, no trace.

    check_points(points, document, opened, corpus)   what code found of each point; nothing is repaired
    runs_on(quote, own)                              the neighbouring pieces a quote runs over
    numbered(cast, last)                             the points that count: P1… in seat order
    check_notes(groups, points)                      the Editor's groups, or every point alone, and why
    in_order(groups, points, ids)                    the groups by their place in the document
    stands(point)                                    the piece it is about: where its quote was found, else its place
    described_at(id)                                 what is said beside a quote from a picture's description
    where(group, own)                                a note's parts, each with its heading and the pieces named in it
    parts_of(ids, own)                               the same for any places

A figure gives its whole list in every turn, so the points that count are those of its last completed turn.
"""

from typing import Any

from choir.ring import QUOTE_MAX_WORDS, QUOTE_MIN_WORDS, anchor_valid, normalise
from document.carry import RunDocument

MAX_POINTS = 5


def check_points(points, document: RunDocument, opened: set[str],
                 corpus: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """One record a point, in its order. `opened`: the passages this figure opened, in this turn or before.
    `corpus`: its passages by id.

    quote: "none" (there is no quote), "found" (in that place's own words or, where the place is a part, in
    anything under it: `found_in` is then the piece that holds it), "elsewhere" (only outside the place named),
    "not_found", or "length" (not of 3 to 40 words). A quote may run on from one piece to the next: `found_in` is then
    the first, and it is "found" where any piece it runs over is in the place named."""
    from document.read import places, under
    own, parts = places(document.text), under(document.text)
    out = []
    for point in points:
        quote, found_in = "none", None
        if point.quote is not None:
            words = len(normalise(point.quote).split())
            there = parts.get(point.place, (point.place,) if point.place in own else ())
            found_in = next((i for i in there if anchor_valid(point.quote, [own[i]])), None)
            fits = QUOTE_MIN_WORDS <= words <= QUOTE_MAX_WORDS
            across = runs_on(point.quote, own) if fits and not found_in else []
            found_in = found_in or next((run[0] for run in across if set(run) & set(there)), None)
            quote = ("length" if not fits else "found" if found_in
                     else "elsewhere" if across or anchor_valid(point.quote, list(own.values())) else "not_found")
        out.append({"place_exists": point.place in own, "quote": quote, "found_in": found_in, "passages": [
            {"passage_id": p, "opened": p in opened, "work": corpus.get(p, {}).get("work"),
             "locator": corpus.get(p, {}).get("locator")} for p in dict.fromkeys(point.passages)]})
    return out


def runs_on(quote: str, own: dict[str, str]) -> list[tuple[str, ...]]:
    """Each run of neighbouring pieces that holds the quote only together. Neighbours are in one part and follow each other
    there: its heading and its pieces, or its notes of one kind. A picture's description is nobody's neighbour."""
    lines: dict[tuple[str, str], list[str]] = {}
    for i, text in own.items():
        part, _, piece = i.partition(".")
        kind = piece[:1] if piece[:1].isalpha() else ""
        if kind != "p" and text.strip():
            lines.setdefault((part, kind), []).append(i)
    wanted, out = normalise(quote), []
    for ids in lines.values():
        for first in range(len(ids) - 1):
            held = normalise(own[ids[first]])
            for last in range(first + 1, len(ids)):
                after = normalise(" ".join(own[i] for i in ids[first + 1:last + 1]))
                if wanted in f"{held} {after}":
                    if wanted not in after and wanted not in normalise(" ".join(own[i] for i in ids[first:last])):
                        out.append(tuple(ids[first:last + 1]))
                    break
                if len(after) > len(wanted):
                    break
    return out


def numbered(cast: list[str], last: dict[str, tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    """last: figure → (round, its last completed turn's result). A figure that completed none has no points."""
    out: list[dict[str, Any]] = []
    for fid in cast:
        if fid not in last:
            continue
        round, result = last[fid]
        turn = result.get("turn") or result["contribution"]
        for point, checks in zip(turn["points"], result["points_check"]):
            out.append({"id": f"P{len(out) + 1}", "figure_id": fid, "round": round, **point, "checks": checks})
    return out


def check_notes(groups: list[list[str]], points: list[dict[str, Any]]) -> tuple[list[list[str]], list[str]]:
    """(the groups, the faults). Every point must be in exactly one group; with any fault, each stands alone."""
    ids = [p["id"] for p in points]
    named = [i for group in groups for i in group]
    faults = [f"{i} is in no group" for i in ids if i not in named]
    faults += [f"{i} is in {named.count(i)} places" for i in ids if named.count(i) > 1]
    faults += [f"{i} is not a point" for i in dict.fromkeys(named) if i not in ids]
    return ([[i] for i in ids] if faults else [list(g) for g in groups if g]), faults


def in_order(groups: list[list[str]], points: list[dict[str, Any]], ids: tuple[str, ...]) -> list[list[str]]:
    """By the first place in the document that a group is about, then by its points' numbers. A place that does
    not exist comes last."""
    rank = {i: n for n, i in enumerate(ids)}
    by_id = {p["id"]: p for p in points}
    number = {p["id"]: n for n, p in enumerate(points)}

    def at(i: str) -> tuple[int, int]:
        return rank.get(stands(by_id[i]), len(ids)), number[i]
    return sorted((sorted(g, key=at) for g in groups), key=lambda g: at(g[0]))


def stands(point: dict[str, Any]) -> str:
    """A run from before `found_in` has only the place."""
    return point["checks"].get("found_in") or point["place"]


def described_at(id: str) -> str:
    """S10.p1 → "from a description of the picture on slide 10"."""
    part = id.partition(".")[0]
    return "from a description of the picture " + (f"on slide {part[1:]}" if part[0] == "S" else f"in section {part}")


def where(group: list[dict[str, Any]], own: dict[str, str]) -> list[dict[str, Any]]:
    """[{"id": "D6", "heading": "Money", "pieces": ["D6.3", "D6.4"]}]: each place once, in the points' order. A part
    named for itself has no piece for it."""
    return parts_of([stands(p) for p in group], own)


def parts_of(ids, own: dict[str, str]) -> list[dict[str, Any]]:
    out: dict[str, list[str]] = {}
    for place in dict.fromkeys(ids):
        part, _, piece = place.partition(".") if place.split(".")[0] in own else (place, "", "")
        out.setdefault(part, [])
        if piece:
            out[part].append(place)
    return [{"id": i, "heading": own.get(i) or None, "pieces": pieces} for i, pieces in out.items()]
