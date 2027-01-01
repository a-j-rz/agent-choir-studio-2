"""The Writer (V2.1): new wording for the places an author's chosen comments are about. It works after a run, never
in one, and only where the author asks. It asks first (choir.writer_asks), and this is the draft that follows.

    load_source(run_dir)            the document, the notes and the cast of a finished run, or WriterRefused
    writer_run(trace, source, asked, …)  a run body, with its own trace: writer_input, one call, writer_output,
                                    writer_checks. The source run is read, and never written to.
    configured(trace)               this run's own cap and time limit, before it begins
    ChangeReader                    which places have their whole change, in an answer still being written
    latest_draft(root, source_id)   the newest finished draft for a run, as the page draws it, or None
    to_put_in(run_dir, source_id)   a draft's changes as document.redraft takes them, and when it was made

What it is sent: prompts/document_writer.md, then one JSON message: the document as the panel had it, and each ticked
note that new words would answer, with its points and what the author typed; then each question with its answer, or null
where there was none. A point goes without its figure's name; where a point's own words
name someone of the cast, "another reader" stands there instead (or "this reader", for who says it), unless the
document has that name too. Last come the places that no new piece can be added after (document.read.no_new_after).

The answer is read as it is written (core.llm's on_text) only to say how far it is: writer_progress, once when the
first change begins and once as each is whole, with its place and none of its words. The final response is the result.

Code checks the answer, records what it finds and repairs nothing:
    place_exists    the place is one of the document's
    twice           another change names the same place
    outside         the place is in none of the parts that the change's ticked notes are about
    facts           numbers and names that neither the document nor the author holds (document.facts). What he answered
                    counts; the question's own words don't
    many_gaps       more than one gap in the piece
    gap_in_title    a gap in a heading, a slide's title, or the large words that stand for one
    grew            a heading, or a slide's title or the words that stand for one, more than half as long again as the old,
                    and by more than 15 characters
    unmentioned     a replaced piece that none of its ticked notes' points is about, by where each quote was found or else
                    the place named; a point about a whole part is about every piece in it
    no_room         a new piece after a place that can't have one after it: it can't go into the file by itself
    other_shape     new words for a table whose rows or cells aren't the old ones': it can't go in by itself either
    also            the other changes that share a run of five words with this one, which neither old piece has
    lost            ticked notes that are in neither `changes` nor `not_changed`
    not_ticked      ids in either that were not ticked
"""

import difflib
import json
from pathlib import Path
import re
from typing import Any, Callable, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.deliberation import RUN_ID
from choir.detective import load_events
from choir.points import stands
from choir.record import document_record
from core.config import WRITER_RUN_CAP_USD, WRITER_TIMEOUT_S, price_for, role_config
from core.llm import call_model
from core.trace import RunTrace
from document.carry import frozen, given_in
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
    labels: dict[str, list[str]] = {}  # a slide with no title → the pieces that stand for one
    no_new_after: list[str] = []  # the places that can't have a new piece after them
    tables: list[str] = []


def _fixed(events: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(the places that can't have a new piece after them, the tables) of the run's document, from its record alone."""
    from document.read import Document, no_new_after
    record = Document.model_validate(next(e["payload"] for e in events if e["type"] == "document_read"))
    return no_new_after(record), [b.id for p in record.parts for b in p.blocks if b.kind == "table"]


def _cannot(place: str, kind: str, text: str, old: str, shut: list[str], tables: list[str]) -> dict[str, bool]:
    """What the record alone shows can't go into the file by itself."""
    from document.read import other_shape, table_rows
    return {"no_room": kind == "insert_after" and place in shut,
            "other_shape": kind == "replace" and place in tables
            and other_shape([line.split("|") for line in old.split("\n")], table_rows(text))}


def load_source(run_dir: Path) -> Source:
    if not (run_dir / "summary.json").is_file():
        raise WriterRefused("This run has not finished.")
    events = load_events(run_dir)
    document = given_in(events)
    if document is None:
        raise WriterRefused("This run had no document.")
    record = next((e["payload"] for e in events if e["type"] == "host_decision_record"), None)
    known = {f.figure_id: f.name for f in load_roster()}
    labels = next(e["payload"] for e in events if e["type"] == "document_read").get("labels") or {}
    return Source(run_dir.name, document.text,
                  {n["id"]: n for n in document_record(run_dir, events)["notes"]},
                  {f: known.get(f, f) for f in seated(record)}, labels, *_fixed(events))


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


def message(source: Source, asked: dict[str, str | None], answers: list[dict[str, str | None]] | None = None) -> str:
    """asked: each ticked note's id → what the author typed for it, or None. A quote goes only where the document
    has it, and a place only where it exists. answers: None while the Writer is still to ask."""
    def point(p):
        checks = p["checks"]
        return {"place": stands(p) if checks["place_exists"] or checks.get("found_in") else None,
                "quote": p["quote"] if checks["quote"] in ("found", "elsewhere") else None,
                "point": _unnamed(p["point"], p["figure_id"], source)}
    comments = [{"id": i, "points": [point(p) for p in source.notes[i]["points"]], "author_adds": asked[i]}
                for i in source.notes if i in asked]
    drafting = {} if answers is None else {"answers": answers, "no_new_after": source.no_new_after}
    return json.dumps({"document": source.text, "comments": comments, **drafting}, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- the answer, as it is written

class ChangeReader:
    """Finds, in an answer still being written, each change that is whole: its closing bracket has come, and its place
    and its text before it. As host.cast.AssessmentReader, it reads JSON and keeps its place between pieces, so one may
    end anywhere, and a bracket or a quote inside a text is only text. A new attempt starts again. `tell` gets each
    writer_progress payload; place is None when the first change has only begun."""

    def __init__(self, tell: Callable[[dict[str, Any]], None]):
        self._tell, self._attempt = tell, None

    def __call__(self, text: str, attempt: int) -> None:
        if attempt != self._attempt:
            self._attempt, self._at = attempt, 0
            self._open: list[list] = []  # per open { or [: [which, the key now being given a value]
            self._string: list[str] | None = None  # the characters of a string not yet closed
            self._escaped = self._begun = False
            self._held: dict[str, str] = {}  # the open change's strings that are whole
        for character in text[self._at:]:
            self._read(character)
        self._at = len(text)

    def _in_change(self) -> bool:
        return [which for which, _ in self._open] == ["{", "[", "{"] and self._open[0][1] == "changes"

    def _read(self, c: str) -> None:
        if self._string is not None:
            if c == '"' and not self._escaped:
                word, self._string = json.loads(f'"{"".join(self._string)}"', strict=False), None
                self._word(word)
                return
            self._escaped = c == "\\" and not self._escaped
            self._string.append(c)
        elif c == '"':
            self._string = []
        elif c in "{[":
            self._open.append([c, None])
            if self._in_change():
                self._held = {}
                if not self._begun:
                    self._begun = True
                    self._say(None)
        elif c in "}]" and self._open:
            if self._in_change() and {"place", "text"} <= self._held.keys():
                self._say(self._held["place"])
            self._open.pop()
        elif c == "," and self._open:
            self._open[-1][1] = None  # what comes next in an object is a key

    def _word(self, word: str) -> None:
        if self._open and self._open[-1][0] == "{" and self._open[-1][1] is None:
            self._open[-1][1] = word
        elif self._in_change():
            self._held[self._open[-1][1]] = word

    def _say(self, place: str | None) -> None:
        self._tell({"attempt": self._attempt, "place": place})


# ---------------------------------------------------------------- the run

def configured(trace: RunTrace) -> None:
    trace.set_run_cap(WRITER_RUN_CAP_USD, ROLE)
    trace.set_role_timeout(ROLE, WRITER_TIMEOUT_S)


async def writer_run(trace: RunTrace, source: Source, asked: dict[str, str | None], answers: list[dict[str, str | None]] = (),
                     asking: str | None = None) -> dict[str, Any]:
    """asked and answers: choir.writer_asks.to_write's. asking: the run that asked."""
    unknown = [i for i in asked if i not in source.notes]
    if unknown or not asked:
        raise WriterRefused("Tick at least one comment of this run.")
    cfg = role_config(ROLE)
    trace.annotate("writes_for", source.run_id)
    trace.annotate("asking_run", asking)
    trace.annotate(ROLE, {**cfg.model_dump(), "usd_per_1m_tokens": price_for(cfg.model).model_dump()})
    prompt, sha = frozen(PROMPT)
    sent = message(source, asked, list(answers))
    trace.emit("writer_input", ROLE, {"source_run_id": source.run_id, "asking_run_id": asking, "document_prompt": {f"prompts/{PROMPT}": sha},
                                      "instructions": prompt, "message": sent})
    result = await call_model(role=ROLE, instructions=prompt, input_items=[{"role": "user", "content": sent}],
                              tools=[], handlers={}, trace=trace, max_round_trips=1, text_format=FORMAT,
                              on_text=ChangeReader(lambda how_far: trace.emit("writer_progress", ROLE, how_far)))
    try:
        output = WriterOutput.model_validate_json(result.text)
    except ValidationError as error:
        raise WriterInvalid(f"the Writer's answer could not be read: {error.error_count()} fault(s)") from None
    trace.emit("writer_output", ROLE, output.model_dump())
    found = check(output, source, asked, answers)
    trace.emit("writer_checks", ROLE, found)
    return {"writes_for": source.run_id, **found["counts"]}


HEADLINE_BY, HEADLINE_OVER = 1.5, 15  # a headline has grown where it is longer than both of these allow
SAME_WORDS = 5


def _grew(text: str, old: str) -> bool:
    new, was = len(text.strip()), len(old.strip())
    return bool(was) and new > HEADLINE_BY * was and new - was > HEADLINE_OVER


def _runs_of(text: str) -> set[tuple[str, ...]]:
    """Every run of SAME_WORDS words, whatever their capitals and what stands between them."""
    words = re.findall(r"\w+(?:['’]\w+)*", text.casefold().replace("’", "'"))
    return {tuple(words[n:n + SAME_WORDS]) for n in range(len(words) - SAME_WORDS + 1)}


def _said_again(changes: list[tuple[str, str]]) -> list[list[int]]:
    """For each (new text, old text): the other changes that say the same new thing."""
    fresh = [(_runs_of(new), _runs_of(old)) for new, old in changes]
    return [[j for j, (other, was) in enumerate(fresh) if j != i and (mine & other) - had - was]
            for i, (mine, had) in enumerate(fresh)]


def check(output: WriterOutput, source: Source, asked: dict[str, str | None],
          answers: list[dict[str, str | None]] = ()) -> dict[str, Any]:
    from document.read import places, under
    own, parts = places(source.text), under(source.text)
    headlines = {i for ids in source.labels.values() for i in ids}
    held = [*own.values(), *(typed for typed in (*asked.values(), *(a["answer"] for a in answers)) if typed)]
    named = [c.place for c in output.changes]
    olds = [own.get(c.place, "") if c.kind == "replace" else "" for c in output.changes]  # a new piece has no old one
    again = _said_again([(c.text, old) for c, old in zip(output.changes, olds)])
    changes = []
    for c, old, also in zip(output.changes, olds, again):
        about = {i for n in c.comments if n in asked for w in source.notes[n]["where"] for i in parts.get(w["id"], ())}
        pointed = {stands(p) for n in c.comments if n in asked for p in source.notes[n].get("points", ())}
        mentioned = {i for place in pointed for i in parts.get(place, (place,))}  # a whole part is all that is in it
        left = gaps(c.text, old)
        titled = c.kind == "replace" and c.place in own and ("." not in c.place or c.place in headlines)
        changes.append({"place_exists": c.place in own, "twice": named.count(c.place) > 1,
                        "outside": c.place not in about, "facts": invented(c.text, held, old),
                        "gaps": left, "many_gaps": len(left) > 1, "gap_in_title": bool(left) and titled,
                        "grew": titled and _grew(c.text, old), "also": also,
                        **_cannot(c.place, c.kind, c.text, old, source.no_new_after, source.tables),
                        "unmentioned": c.kind == "replace" and c.place in own and c.place not in mentioned})
    answered = list(dict.fromkeys([*(i for c in output.changes for i in c.comments),
                                   *(n.comment for n in output.not_changed)]))
    lost, not_ticked = [i for i in asked if i not in answered], [i for i in answered if i not in asked]
    flagged = [f["kind"] for c in changes for f in c["facts"]]
    return {"changes": changes, "lost": lost, "not_ticked": not_ticked, "counts": {
        "changes": len(changes), "gaps": sum(len(c["gaps"]) for c in changes), "not_changed": len(output.not_changed),
        "numbers_flagged": flagged.count("number"), "names_flagged": flagged.count("name"),
        **{k: sum(c[k] for c in changes) for k in ("twice", "outside", "many_gaps", "gap_in_title", "grew", "unmentioned", "no_room", "other_shape")},
        "said_again": sum(bool(c["also"]) for c in changes),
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
    return {**change, "checks": {**{k: found[k] for k in ("place_exists", "twice", "outside")},
                                 **{k: found.get(k, False) for k in ("many_gaps", "gap_in_title", "grew", "unmentioned", "no_room", "other_shape")},
                                 "also": found.get("also", [])},  # not in an older draft
            "under": next((i for i in asked if i in change["comments"]), None),
            "old": None if old is None else [{"text": t, "cut": m} for t, m in _runs(old, cut)],
            "new": [{"text": t, "added": m[0], "mark": m[1]} for t, m in _runs(text, list(zip(added, marks)))],
            "flagged": list(dict.fromkeys(f["text"] for f in found["facts"])),
            "gaps": len(found["gaps"]), "facts": len(found["facts"])}


def load_draft(run_dir: Path, source_dir: Path) -> dict[str, Any]:
    """From the Writer's own trace. A change stands under the first ticked note it answers. Where the draft is from before
    `no_room` or `other_shape`, it is worked out here from the source run's record; neither trace is written to."""
    from document.read import places
    by = {e["type"]: e["payload"] for e in load_events(run_dir)}
    sent, out, found = json.loads(by["writer_input"]["message"]), by["writer_output"], by["writer_checks"]
    own, asked = places(sent["document"]), [c["id"] for c in sent["comments"]]
    if any(not {"no_room", "other_shape"} <= f.keys() for f in found["changes"]):
        fixed = _fixed(load_events(source_dir))
        found = {**found, "changes": [{**_cannot(c["place"], c["kind"], c["text"], own.get(c["place"], ""), *fixed), **f}
                                      for c, f in zip(out["changes"], found["changes"])]}
    return {"run_id": run_dir.name, "ticked": asked, "not_changed": out["not_changed"],
            "changes": [_drawn(c, f, own, asked) for c, f in zip(out["changes"], found["changes"])],
            "lost": found["lost"], "not_ticked": found["not_ticked"], "counts": found["counts"]}


def to_put_in(run_dir: Path, source_id: str) -> tuple[list[dict[str, Any]], str]:
    """Each change, by its number in the draft, with the piece as the Writer was given it and every gap and flagged fact
    marked; and the time the draft was made. WriterRefused where this isn't a finished draft for that run."""
    from document.read import places
    try:
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        summary = {}
    if summary.get("status") != "complete" or (summary.get("annotations") or {}).get("writes_for") != source_id:
        raise WriterRefused("There is no such new wording for this run. Open the run again.")
    by = {e["type"]: e for e in load_events(run_dir)}
    own = places(json.loads(by["writer_input"]["payload"]["message"])["document"])
    return [{"place": c["place"], "kind": c["kind"], "text": c["text"], "old": own.get(c["place"], ""),
             "gaps": f["gaps"], "facts": [(x["start"], x["end"]) for x in f["facts"]],
             "marks": [*map(tuple, f["gaps"]), *((x["start"], x["end"]) for x in f["facts"])]}
            for c, f in zip(by["writer_output"]["payload"]["changes"], by["writer_checks"]["payload"]["changes"])], \
        by["writer_output"]["ts"][:19] + "Z"


_made_for: dict[Path, tuple[str, str, str | None, bool] | None] = {}
# a finished run's folder → (its source, when it began, the asking it rests on, whether it is a draft), or None: no end


def _ends(root: Path, source_id: str) -> list[tuple[str, str | None, Path | None]]:
    """(when it began, its asking's run, the draft's folder or None) of each draft, and of each asking that left nothing to
    draft. A failed or stopped one hides no earlier one. A finished run never changes, so each summary is read once."""
    found = []
    for run_dir in root.iterdir():
        if run_dir.name[:16] < source_id[:16] or not RUN_ID.fullmatch(run_dir.name):  # begun before its source
            continue
        if run_dir not in _made_for:
            try:
                summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):  # not finished
                continue
            notes, done = summary.get("annotations") or {}, summary["status"] == "complete"
            asked_all = notes.get("asks_for") and not (notes.get("asking") or {"rewrite": 1})["rewrite"]
            _made_for[run_dir] = ((notes["writes_for"], summary["started_at"], notes.get("asking_run"), True) if done and notes.get("writes_for")
                                  else (notes["asks_for"], summary["started_at"], run_dir.name, False) if done and asked_all else None)
        made = _made_for[run_dir]
        if made is not None and made[0] == source_id:
            found.append((made[1], made[2], run_dir if made[3] else None))
    return found


def made_for(root: Path, source_id: str) -> list[tuple[str, str]]:
    """(when it began, the asking it rests on, or nothing) of each."""
    return [(began, asking or "") for began, asking, _ in _ends(root, source_id)]


def latest_draft(root: Path, source_id: str) -> dict[str, Any] | None:
    drafts = [(began, folder) for began, _, folder in _ends(root, source_id) if folder is not None]
    return load_draft(max(drafts)[1], root / source_id) if drafts else None
