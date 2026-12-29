"""The Writer (V2.1): new wording for the places an author's chosen comments are about. It works after a run, never
in one, and only where the author asks.

    load_source(run_dir)            the document, the notes and the cast of a finished run, or WriterRefused
    writer_run(trace, source, asked)  a run body, with its own trace: writer_input, one call, writer_output,
                                    writer_checks. The source run is read, and never written to.
    configured(trace)               this run's own cap and time limit, before it begins
    latest_draft(root, source_id)   the newest finished draft for a run, as the page draws it, or None

What it is sent: prompts/document_writer.md, then one JSON message: the document as the panel had it, and each ticked
note with its points and what the author typed. A point goes without its figure's name; where a point's own words
name someone of the cast, "another reader" stands there instead (or "this reader", for who says it), unless the
document has that name too.

Code checks the answer, records what it finds and repairs nothing:
    place_exists    the place is one of the document's
    twice           another change names the same place
    outside         the place is in none of the parts that the change's ticked notes are about
    facts           numbers and names that neither the document nor the author holds (document.facts)
    lost            ticked notes that are in neither `changes` nor `not_changed`
    not_ticked      ids in either that were not ticked
"""

import difflib
import json
from pathlib import Path
import re
from typing import Any, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.deliberation import RUN_ID
from choir.detective import load_events
from choir.points import stands
from choir.record import document_record
from core.config import WRITER_RUN_CAP_USD, WRITER_TIMEOUT_S, price_for, role_config
from core.llm import call_model
from core.trace import RunTrace
from document.carry import given, frozen
from document.facts import gaps, invented
from host.cast import load_roster
from host.records import seated

ROLE = "writer"
PROMPT = "document_writer.md"
ALSO = {"marcus_aurelius": "Marcus", "murasaki_shikibu": "Murasaki"}  # called by the first name, not only the last


class WriterRefused(ValueError):
    """There is nothing here for the Writer: the message is a sentence for the asker."""


class WriterInvalid(RuntimeError):
    """The Writer's answer could not be read."""


class Change(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    place: str
    kind: Literal["replace", "insert_after"]
    text: str
    comments: list[str]
    why: str


class NotChanged(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    comment: str
    why: str


class WriterOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    changes: list[Change]
    not_changed: list[NotChanged]


def _strict(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


_S = {"type": "string"}
# Places and comments are plain strings: whether they exist is for code to check, and to show.
FORMAT = {"type": "json_schema", "name": "writer_output", "strict": True, "schema": _strict({
    "changes": {"type": "array", "items": _strict({
        "place": _S, "kind": {"type": "string", "enum": ["replace", "insert_after"]}, "text": _S,
        "comments": {"type": "array", "items": _S}, "why": _S})},
    "not_changed": {"type": "array", "items": _strict({"comment": _S, "why": _S})}})}


# ---------------------------------------------------------------- the run it works from

class Source(NamedTuple):
    run_id: str
    text: str  # the document, as the panel had it
    notes: dict[str, dict[str, Any]]  # by id, in order: choir.record.document_record's
    cast: dict[str, str]  # figure → name


def load_source(run_dir: Path) -> Source:
    from document.read import Document
    if not (run_dir / "summary.json").is_file():
        raise WriterRefused("This run has not finished.")
    events = load_events(run_dir)
    read = next((e["payload"] for e in events if e["type"] == "document_read"), None)
    if read is None:
        raise WriterRefused("This run had no document.")
    record = next((e["payload"] for e in events if e["type"] == "host_decision_record"), None)
    known = {f.figure_id: f.name for f in load_roster()}
    return Source(run_dir.name, given(Document.model_validate(read)).text,
                  {n["id"]: n for n in document_record(run_dir, events)["notes"]},
                  {f: known.get(f, f) for f in seated(record)})


# ---------------------------------------------------------------- what it is sent

def _unnamed(said: str, speaker: str, source: Source) -> str:
    """A point without the names of the cast. A name the document has too is the document's, and stays."""
    who = {name: figure for figure, full in source.cast.items()
           for name in (full, full.split()[-1], ALSO.get(figure, full), figure)}
    who = {name: figure for name, figure in who.items() if not re.search(rf"\b{re.escape(name)}\b", source.text)}
    if not who:
        return said
    any_ = "|".join(re.escape(n) for n in sorted(who, key=len, reverse=True))
    return re.sub(rf"\b(?:{any_})\b", lambda m: "this reader" if who[m[0]] == speaker else "another reader", said)


def message(source: Source, asked: dict[str, str | None]) -> str:
    """asked: each ticked note's id → what the author typed for it, or None. A quote goes only where the document
    has it, and a place only where it exists."""
    def point(p):
        checks = p["checks"]
        return {"place": stands(p) if checks["place_exists"] or checks.get("found_in") else None,
                "quote": p["quote"] if checks["quote"] in ("found", "elsewhere") else None,
                "point": _unnamed(p["point"], p["figure_id"], source)}
    comments = [{"id": i, "points": [point(p) for p in source.notes[i]["points"]], "author_adds": asked[i]}
                for i in source.notes if i in asked]
    return json.dumps({"document": source.text, "comments": comments}, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- the run

def configured(trace: RunTrace) -> None:
    trace.set_run_cap(WRITER_RUN_CAP_USD, ROLE)
    trace.set_role_timeout(ROLE, WRITER_TIMEOUT_S)


async def writer_run(trace: RunTrace, source: Source, asked: dict[str, str | None]) -> dict[str, Any]:
    unknown = [i for i in asked if i not in source.notes]
    if unknown or not asked:
        raise WriterRefused("Tick at least one comment of this run.")
    cfg = role_config(ROLE)
    trace.annotate("writes_for", source.run_id)
    trace.annotate(ROLE, {**cfg.model_dump(), "usd_per_1m_tokens": price_for(cfg.model).model_dump()})
    prompt, sha = frozen(PROMPT)
    sent = message(source, asked)
    trace.emit("writer_input", ROLE, {"source_run_id": source.run_id, "document_prompt": {f"prompts/{PROMPT}": sha},
                                      "instructions": prompt, "message": sent})
    result = await call_model(role=ROLE, instructions=prompt, input_items=[{"role": "user", "content": sent}],
                              tools=[], handlers={}, trace=trace, max_round_trips=1, text_format=FORMAT)
    try:
        output = WriterOutput.model_validate_json(result.text)
    except ValidationError as error:
        raise WriterInvalid(f"the Writer's answer could not be read: {error.error_count()} fault(s)") from None
    trace.emit("writer_output", ROLE, output.model_dump())
    found = check(output, source, asked)
    trace.emit("writer_checks", ROLE, found)
    return {"writes_for": source.run_id, **found["counts"]}


def check(output: WriterOutput, source: Source, asked: dict[str, str | None]) -> dict[str, Any]:
    from document.read import places, under
    own, parts = places(source.text), under(source.text)
    held = [*own.values(), *(typed for typed in asked.values() if typed)]
    named = [c.place for c in output.changes]
    changes = []
    for c in output.changes:
        about = {i for n in c.comments if n in asked for w in source.notes[n]["where"] for i in parts.get(w["id"], ())}
        old = own.get(c.place, "") if c.kind == "replace" else ""  # a new piece has no old one
        changes.append({"place_exists": c.place in own, "twice": named.count(c.place) > 1,
                        "outside": c.place not in about, "facts": invented(c.text, held, old),
                        "gaps": gaps(c.text, old)})
    answered = list(dict.fromkeys([*(i for c in output.changes for i in c.comments),
                                   *(n.comment for n in output.not_changed)]))
    lost, not_ticked = [i for i in asked if i not in answered], [i for i in answered if i not in asked]
    flagged = [f["kind"] for c in changes for f in c["facts"]]
    return {"changes": changes, "lost": lost, "not_ticked": not_ticked, "counts": {
        "changes": len(changes), "gaps": sum(len(c["gaps"]) for c in changes), "not_changed": len(output.not_changed),
        "numbers_flagged": flagged.count("number"), "names_flagged": flagged.count("name"),
        **{k: sum(c[k] for c in changes) for k in ("twice", "outside")},
        "no_such_place": sum(not c["place_exists"] for c in changes), "lost": len(lost), "not_ticked": len(not_ticked)}}


# ---------------------------------------------------------------- a draft, as the page draws it

def compared(old: str, new: str) -> tuple[list[bool], list[bool]]:
    """For each character: cut from the old, added in the new. Whole words are compared, and a space that stays between
    two that change goes with them."""
    a, b = (re.findall(r"\s+|\w+|[^\w\s]", t) for t in (old, new))
    cut, added = [], []
    steps = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    for n, (what, i, i2, j, j2) in enumerate(steps):
        changed = what != "equal" or 0 < n < len(steps) - 1 and "".join(a[i:i2]).isspace()
        cut += [changed] * sum(map(len, a[i:i2]))
        added += [changed] * sum(map(len, b[j:j2]))
    return cut, added


def _runs(text: str, marks: list[Any]) -> list[tuple[str, Any]]:
    """The text in pieces, each with the one mark all of its characters have."""
    out: list[tuple[str, Any]] = []
    for ch, mark in zip(text, marks):
        if out and out[-1][1] == mark:
            out[-1] = (out[-1][0] + ch, mark)
        else:
            out.append((ch, mark))
    return out


def _drawn(change: dict[str, Any], found: dict[str, Any], own: dict[str, str], asked: list[str]) -> dict[str, Any]:
    text, inserted = change["text"], change["kind"] == "insert_after"
    old = None if inserted else own.get(change["place"])
    cut, added = compared(old, text) if old is not None else ([], [False] * len(text))
    marks: list[Any] = [None] * len(text)
    for start, end in found["gaps"]:
        marks[start:end] = ["gap"] * (end - start)
        added[start:end] = [old is not None] * (end - start)  # one box: the old piece may share a word or a bracket
    for f in found["facts"]:  # one inside a gap has both marks
        marks[f["start"]:f["end"]] = [f'gap {f["kind"]}' if m else f["kind"] for m in marks[f["start"]:f["end"]]]
    return {**change, "checks": {k: found[k] for k in ("place_exists", "twice", "outside")},
            "under": next((i for i in asked if i in change["comments"]), None),
            "old": None if old is None else [{"text": t, "cut": m} for t, m in _runs(old, cut)],
            "new": [{"text": t, "added": m[0], "mark": m[1]} for t, m in _runs(text, list(zip(added, marks)))],
            "flagged": list(dict.fromkeys(f["text"] for f in found["facts"]))}


def load_draft(run_dir: Path) -> dict[str, Any]:
    """From the Writer's own trace alone. A change stands under the first ticked note it answers."""
    from document.read import places
    by = {e["type"]: e["payload"] for e in load_events(run_dir)}
    sent, out, found = json.loads(by["writer_input"]["message"]), by["writer_output"], by["writer_checks"]
    own, asked = places(sent["document"]), [c["id"] for c in sent["comments"]]
    return {"run_id": run_dir.name, "ticked": asked, "not_changed": out["not_changed"],
            "changes": [_drawn(c, f, own, asked) for c, f in zip(out["changes"], found["changes"])],
            "lost": found["lost"], "not_ticked": found["not_ticked"], "counts": found["counts"]}


_writes_for: dict[Path, tuple[str, str] | None] = {}  # a finished run's folder → (its source, when it began)


def latest_draft(root: Path, source_id: str) -> dict[str, Any] | None:
    """A failed or stopped one hides no earlier one. A finished run never changes, so each summary is read once."""
    found = []
    for run_dir in root.iterdir():
        if run_dir.name[:16] < source_id[:16] or not RUN_ID.fullmatch(run_dir.name):  # begun before its source
            continue
        if run_dir not in _writes_for:
            try:
                summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):  # not finished
                continue
            source = (summary.get("annotations") or {}).get("writes_for")
            _writes_for[run_dir] = ((source, summary["started_at"]) if source and summary["status"] == "complete"
                                    else None)
        about = _writes_for[run_dir]
        if about is not None and about[0] == source_id:
            found.append((about[1], run_dir))
    return load_draft(max(found)[1]) if found else None
