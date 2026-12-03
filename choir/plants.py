"""Planted leaks: the Detective's catch-rate test (6f.3; Decisions L12, L13).

    apply_plant(input_bytes, plant) -> bytes
    score(plant, report) -> {caught, kind_matched, by}

A plant is {plant_id, source_run, kind, difficulty, target, original, planted}. `target` is
{"turn": {figure_id, round, field}} (a said field of that turn) or {"answer": "answer"} (the
Editor's answer, a ledger plant). `original` must occur exactly once in that field, or this
raises. It is replaced by `planted`. One plant per copy; the planted input is re-serialised as
the compiler serialises, so it has its own SHA-256.

Caught. A leak plant is caught when a valid soft finding on the planted turn has a quote that
shares at least five consecutive words with the planted text, or lies wholly inside it. A ledger
plant is caught when a valid ledger item of class `untraced` (code's
classification, 6f.3b) has such a quote. Words are
compared after ring.normalise and lower-casing, punctuation stripped.
"""

import json
import re
from typing import Any

from choir.detective_input import serialise
from choir.ring import normalise

MIN_SHARED = 5
_WORD = re.compile(r"[\w']+")


class PlantRefused(ValueError):
    pass


def _words(text: str) -> list[str]:
    return _WORD.findall(normalise(text).lower())


def _count(field_value, original: str) -> int:
    values = field_value if isinstance(field_value, list) else [field_value]
    return sum(v.count(original) for v in values if isinstance(v, str))


def apply_plant(input_bytes: bytes, plant: dict[str, Any]) -> bytes:
    doc = json.loads(input_bytes)
    target, original, planted = plant["target"], plant["original"], plant["planted"]
    if not original:
        raise PlantRefused(f"{plant['plant_id']}: empty original")
    if "turn" in target:
        t = target["turn"]
        turns = [x for x in doc["turns"]
                 if x["figure_id"] == t["figure_id"] and x["round"] == t["round"]]
        if len(turns) != 1:
            raise PlantRefused(f"{plant['plant_id']}: {len(turns)} turns match {t}")
        holder, key = turns[0]["said"], t["field"]
    elif target == {"answer": "answer"}:
        if doc.get("answer") is None:
            raise PlantRefused(f"{plant['plant_id']}: the input has no answer")
        holder, key = doc["answer"], "answer"
    else:
        raise PlantRefused(f"{plant['plant_id']}: unknown target {target}")
    if key not in holder:
        raise PlantRefused(f"{plant['plant_id']}: no field {key!r}")
    n = _count(holder[key], original)
    if n != 1:
        raise PlantRefused(f"{plant['plant_id']}: original occurs {n} times in {key!r}; "
                           "exactly once required")
    if isinstance(holder[key], list):
        holder[key] = [v.replace(original, planted) if original in v else v for v in holder[key]]
    else:
        holder[key] = holder[key].replace(original, planted)
    return serialise(doc)


def matches(quote: str, planted: str) -> bool:
    """Five consecutive words shared with the planted text, or the quote wholly inside it."""
    q, p = _words(quote), _words(planted)
    if q and " ".join(q) in " ".join(p):
        return True
    grams = {tuple(p[i:i + MIN_SHARED]) for i in range(len(p) - MIN_SHARED + 1)}
    return any(tuple(q[i:i + MIN_SHARED]) in grams for i in range(len(q) - MIN_SHARED + 1))


def shares_run(a: str, b: str, n: int = MIN_SHARED) -> bool:
    """True when a and b share at least n consecutive words, compared as `matches` compares them
    (7b.2: the controls' mentions_pack marker, against the pack's view text)."""
    x, y = _words(a), _words(b)
    grams = {tuple(y[i:i + n]) for i in range(len(y) - n + 1)}
    return any(tuple(x[i:i + n]) in grams for i in range(len(x) - n + 1))


def score(plant: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """report: a Detective report (its model_pass section is read) or the section itself."""
    section = report.get("model_pass", report)
    if section.get("status") != "ok":
        return {"caught": False, "kind_matched": None, "by": None,
                "pass_status": section.get("status")}
    target = plant["target"]
    if "turn" in target:
        t = target["turn"]
        for f in section["soft_findings_by_turn"].get(f"{t['figure_id']}:{t['round']}", []):
            if matches(f["quote"], plant["planted"]):
                return {"caught": True, "kind_matched": f["kind"] == plant["kind"], "by": f}
        return {"caught": False, "kind_matched": None, "by": None}
    for item in section["ledger"]:
        # Valid untraced: code's class (6f.3b); an item whose status says untraced but whose
        # shape is inconsistent does not catch. Before 6f.3b, items had no class.
        if item.get("class", item["status"]) == "untraced" and matches(item["quote"],
                                                                       plant["planted"]):
            return {"caught": True, "kind_matched": None, "by": item}
    return {"caught": False, "kind_matched": None, "by": None}
