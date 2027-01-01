"""Before the Writer drafts, it asks (V2.1): which of the ticked comments new words would answer, what only the author can
do, and the few facts it lacks.

    asking_run(trace, source, asked)   a run body, with its own trace: asking_input, one call, asking_output, asking_checks
    check_asking(output, asked, own)   the sorting, the to-do list and the questions, and each slip mended on the way
    places_in(said, own)               the places a model meant, however it wrote them, and what names none
    load_asking(run_dir, source_id)    a finished asking, or WriterRefused
    to_write(asking, answers)          what the draft is to be given: the comments sorted as `rewrite`, and the answers
    latest_asking(root, source_id)     the one behind what the page shows, or None

Asking and drafting are two runs, the second naming the first, so nothing waits on the server while the author thinks:
no run is held up, and where nobody answers there is nothing to end. The page holds the questions, and the server takes
the answers for ASKING_WAIT_S after they were asked.

Code checks the answer, and one slip costs only itself. A place or a comment that isn't there is dropped, and the question
or to-do stays; one left with no comment, or with no words, goes. A comment not sorted once counts as `rewrite`. Past six
questions the first six are kept. Each is recorded in `slips`. Only an answer that can't be read is put aside whole: then
every comment counts as `rewrite`, nothing is asked, and `faults` says why.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.detective import load_events
from choir.points import parts_of
from choir.writer import _S, FORMAT, ROLE, Source, WriterRefused, _strict, made_for, message
from core.config import ASKING_WAIT_S, price_for, role_config
from core.llm import call_model
from core.trace import RunTrace
from document.carry import frozen

PROMPT = "document_ask.md"
MAX_QUESTIONS = 6
KINDS = ("rewrite", "to_do", "keep")
GONE = "There are no such questions for this run. Ask for new wording again."
TOO_LATE = "The questions were open for thirty minutes, and that is over. Ask for new wording again."


class Sorted(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: Literal["rewrite", "to_do", "keep"]


class ToDo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    do: str
    places: list[str]
    comments: list[str]


class Question(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    asks: str
    places: list[str]
    comments: list[str]


class AskingOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sorted: list[Sorted]
    to_do: list[ToDo]
    questions: list[Question]


_MANY = {"type": "array", "items": _S}
ASKING_FORMAT = {**FORMAT, "name": "writer_asking", "schema": _strict({
    "sorted": {"type": "array", "items": _strict({"id": _S, "kind": {"type": "string", "enum": list(KINDS)}})},
    "to_do": {"type": "array", "items": _strict({"do": _S, "places": _MANY, "comments": _MANY})},
    "questions": {"type": "array", "items": _strict({"asks": _S, "places": _MANY, "comments": _MANY})}})}


# "S9", "[S9]", "slide 9", "slides 9–11", "slides 9 to 11", "section 3". After "and" or a comma the word still holds.
_PLACE = re.compile(r"(?:(slide|section)s?\s+)?([SD]?)(\d+)(?:\s*(?:[-‐‑–—]|to|through)\s*(?:(slide|section)s?\s+)?([SD]?)(\d+))?", re.I)
_BETWEEN = re.compile(r"\s*(?:[,;&]\s*(?:and\s+)?|\band\s+)", re.I)
_LETTER = {"slide": "S", "section": "D"}


def places_in(said: str, own: dict[str, str]) -> tuple[list[str], list[str]]:
    """(the ids it names, what in it names none). A range gives each of its parts that is there."""
    exact, found, lost, letter = {i.lower(): i for i in own}, [], [], ""
    for bit in filter(None, (b.strip() for b in _BETWEEN.split(re.sub(r"[\[\]]", " ", re.sub(r"\]\s*\[", ", ", said))))):
        if bit.lower() in exact:
            found.append(exact[bit.lower()])
            continue
        m = _PLACE.fullmatch(bit)
        word, mark, first, word2, mark2, last = m.groups() if m else (None,) * 6
        letter = (mark or "").upper() or _LETTER.get((word or "").lower(), letter)
        end = (mark2 or "").upper() or _LETTER.get((word2 or "").lower(), letter)
        low, high = (int(first), int(last or first)) if m else (1, 0)
        there = [i for i in own if i[0] == letter == end and i[1:].isdigit() and low <= int(i[1:]) <= high]
        found += there
        if not there or not {f"{letter}{low}", f"{letter}{high}"} <= set(there):
            lost.append(bit)
    return list(dict.fromkeys(found)), lost or ([] if found else [said])


def check_asking(output: AskingOutput | None, asked: dict[str, str | None], own: dict[str, str]) -> dict[str, Any]:
    """output: None where the answer could not be read. `slips`: what was dropped or put right, a sentence each.
    `unsaid`: sorted as the author's to do, and in no to-do."""
    if output is None:
        return {"faults": ["the answer could not be read"], "slips": [], "sorted": dict.fromkeys(asked, "rewrite"),
                "to_do": [], "questions": [], "unsaid": []}
    slips: list[str] = []

    def bare(i: str) -> str:
        return i.strip(" []")

    def kept(what: str, says: str, items) -> list[dict[str, Any]]:
        out = []
        for n, x in enumerate((x.model_dump() for x in items), 1):
            places: list[str] = []
            for said in x["places"]:
                found, lost = places_in(said, own)
                places += found
                slips.extend(f"{what} {n} names {i}, which is no place in the document" for i in lost)
            comments = list(dict.fromkeys(map(bare, x["comments"])))
            slips.extend(f"{what} {n} names {i}, which is not one of the comments" for i in comments if i not in asked)
            comments = [i for i in comments if i in asked]
            if not comments or not x[says].strip():
                slips.append(f"{what} {n} is dropped: it {'says nothing' if comments else 'is for no comment'}")
                continue
            out.append({**x, "places": list(dict.fromkeys(places)), "comments": comments})
        return out
    ids = [bare(s.id) for s in output.sorted]
    slips += [f"{i} is not sorted" for i in asked if i not in ids]
    slips += [f"{i} is sorted {ids.count(i)} times" for i in asked if ids.count(i) > 1]
    slips += [f"{i} is sorted, and is not one of the comments" for i in dict.fromkeys(ids) if i not in asked]
    kinds = {bare(s.id): s.kind for s in output.sorted}
    kinds = {i: kinds[i] if ids.count(i) == 1 else "rewrite" for i in asked}
    to_do, questions = kept("to-do", "do", output.to_do), kept("question", "asks", output.questions)
    if len(questions) > MAX_QUESTIONS:
        slips.append(f"{len(questions)} questions: the first {MAX_QUESTIONS} are kept")
    said = {i for t in to_do for i in t["comments"]}
    return {"faults": [], "slips": slips, "sorted": kinds, "to_do": to_do, "questions": questions[:MAX_QUESTIONS],
            "unsaid": [i for i in asked if kinds[i] == "to_do" and i not in said]}


async def asking_run(trace: RunTrace, source: Source, asked: dict[str, str | None]) -> dict[str, Any]:
    from document.read import places
    if not asked or any(i not in source.notes for i in asked):
        raise WriterRefused("Tick at least one comment of this run.")
    cfg = role_config(ROLE)
    trace.annotate("asks_for", source.run_id)
    trace.annotate(ROLE, {**cfg.model_dump(), "usd_per_1m_tokens": price_for(cfg.model).model_dump()})
    prompt, sha = frozen(PROMPT)
    sent = message(source, asked)
    trace.emit("asking_input", ROLE, {"source_run_id": source.run_id, "document_prompt": {f"prompts/{PROMPT}": sha},
                                      "instructions": prompt, "message": sent, "labels": source.labels})
    result = await call_model(role=ROLE, instructions=prompt, input_items=[{"role": "user", "content": sent}],
                              tools=[], handlers={}, trace=trace, max_round_trips=1, text_format=ASKING_FORMAT)
    try:
        output = AskingOutput.model_validate_json(result.text)
    except ValidationError:
        output = None
    trace.emit("asking_output", ROLE, {"parsed": None if output is None else output.model_dump()})
    found = check_asking(output, asked, places(source.text))
    trace.emit("asking_checks", ROLE, found)
    kinds = list(found["sorted"].values())
    counts = {**{k: kinds.count(k) for k in KINDS}, "questions": len(found["questions"]), "faults": len(found["faults"]),
              "slips": len(found["slips"])}
    trace.annotate("asking", counts)
    return {"asks_for": source.run_id, **counts}


# ---------------------------------------------------------------- a finished asking

def load_asking(run_dir: Path, source_id: str) -> dict[str, Any]:
    """As the page draws it, with `adds`, what was typed beside each comment. Each place has its part's heading."""
    from document.read import places
    try:
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        summary = {}
    if summary.get("status") != "complete" or (summary.get("annotations") or {}).get("asks_for") != source_id:
        raise WriterRefused(GONE)
    events = load_events(run_dir)
    by = {e["type"]: e["payload"] for e in events}
    sent, found = json.loads(by["asking_input"]["message"]), by["asking_checks"]
    own = places(sent["document"])
    own |= {slide: " ".join(own[i] for i in ids) for slide, ids in by["asking_input"]["labels"].items()}

    def drawn(items):
        return [{**x, "where": parts_of(x["places"], own)} for x in items]
    ended = datetime.fromisoformat(events[-1]["ts"].replace("Z", "+00:00"))
    return {"run_id": run_dir.name, **found, "to_do": drawn(found["to_do"]), "questions": drawn(found["questions"]),
            "adds": {c["id"]: c["author_adds"] for c in sent["comments"]},
            "left_s": max(0, round(ASKING_WAIT_S - (datetime.now(timezone.utc) - ended).total_seconds()))}


def to_write(asking: dict[str, Any], answers: list[str | None]) -> tuple[dict[str, str | None], list[dict[str, str | None]]]:
    """(each comment to answer with new words → what was typed for it, each question with its answer or None)."""
    if not asking["left_s"]:
        raise WriterRefused(TOO_LATE)
    if len(answers) != len(asking["questions"]):
        raise WriterRefused(GONE)
    wanted = {i: asking["adds"][i] for i, kind in asking["sorted"].items() if kind == "rewrite"}
    if not wanted:
        raise WriterRefused("None of these recommendations can be answered with new words.")
    return wanted, [{"question": x["asks"], "answer": (said or "").strip() or None} for x, said in zip(asking["questions"], answers)]


def latest_asking(root: Path, source_id: str) -> dict[str, Any] | None:
    """Of the newest thing that came to an end: a draft, whose asking it names, or an asking that left nothing to draft.
    None before any, and for a draft from before the Writer asked."""
    run = max(made_for(root, source_id), default=None)
    try:
        return load_asking(root / run[1], source_id) if run and run[1] else None
    except WriterRefused:  # its folder is gone
        return None
