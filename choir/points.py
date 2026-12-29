"""What each figure said about which place in a document (V2.1; Decisions S21). Pure: no model, no trace.

    check_points(points, document, opened, corpus)   what code found of each point; nothing is repaired
    numbered(cast, last)                             the points that count: P1… in seat order
    check_notes(groups, points)                      the Editor's groups, or every point alone, and why
    in_order(groups, points, ids)                    the groups by their place in the document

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

    quote: "none" (there is no quote), "found" (in that place's own words), "elsewhere" (only in another
    place), "not_found", or "length" (not of 3 to 40 words)."""
    from document.read import places
    own = places(document.text)
    out = []
    for point in points:
        quote, there = "none", [own[point.place]] if point.place in own else []
        if point.quote is not None:
            words = len(normalise(point.quote).split())
            quote = ("length" if not QUOTE_MIN_WORDS <= words <= QUOTE_MAX_WORDS
                     else "found" if anchor_valid(point.quote, there)
                     else "elsewhere" if anchor_valid(point.quote, list(own.values())) else "not_found")
        out.append({"place_exists": point.place in own, "quote": quote, "passages": [
            {"passage_id": p, "opened": p in opened, "work": corpus.get(p, {}).get("work"),
             "locator": corpus.get(p, {}).get("locator")} for p in dict.fromkeys(point.passages)]})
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

    def where(i: str) -> tuple[int, int]:
        return rank.get(by_id[i]["place"], len(ids)), number[i]
    return sorted((sorted(g, key=where) for g in groups), key=lambda g: where(g[0]))
