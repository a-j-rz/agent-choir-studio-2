"""Host call 3: cast assessment and selection (Decisions J1, J2, J6).

The model sees exactly three things: the canonical question, the archetypes from call 2, and the
roster metadata (with a manifest summary where a corpus is built, and the passages one search of
that corpus returned for the question: J6 amended, Phase 9 step 4). Never the scores, the topology,
the original wording or call 1's reasoning. It assesses every candidate before it selects.

    load prompt (forbidden terms) → load roster (built ⇔ manifest) → build input → call
    → parse (H4) → consistency → CastRecord: would_reject, gate_unassessable, gate_not_applied,
    near_miss_note, no_viable_panel

On the machine-proving four the choice is degenerate (four from four); the assessments are the
information. A would_reject entry is a recorded prediction, tested against retrieval in Phase 5.

9S, a roster larger than four: when a weak or unassessable figure is selected, gate_not_applied
says whether a better-rated figure sat out ("host overrode the gate": recorded, not failed) or
none did ("roster exhausted"); near misses are required whenever anyone is unselected; and
no_viable_panel is true when fewer than CAST_SIZE - 1 roster figures are rated strong or adequate
on corpus suitability (any panel of four would carry two or more weak or unassessable figures).
It is a prediction, recorded (J6): the run proceeds.

P10-J, a second four: after everything about the first, the Host writes `alternates`, the best other
panel. Code checks it apart from check_cast (check_alternates): a fault there leaves no second four to
offer and is recorded in alternates_fault; it never ends a run. The asker may ask either four, and
would_reject, the gate and the near misses stay about the first.

P10-J: the reply is read as it is written, for the page alone. `host_cast_progress` says whose
assessment is being written and how many are finished, never a rating, a reason or a choice: nothing
is known until the whole reply has passed parse_cast and check_cast.
"""

from collections import Counter
from pathlib import Path
import hashlib
import json
import time
from typing import Any, Callable, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError

from core.config import RETRIEVAL, role_config
from core.llm import call_model
from core.trace import RunTrace
from document.carry import RunDocument, after, with_document
from host.records import CastOutput, CastRecord, cast_text_format
from host.triage import DIMENSIONS, normalise
from retrieval import hybrid, vectors

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "prompts" / "host_cast.md"
ROSTER = ROOT / "host" / "roster.json"
CORPORA = ROOT / "corpora"
MAX_ROUND_TRIPS = 1
CAST_SIZE = 4  # locked (Decisions, locked product behaviour)
SECOND_FOUR = True  # the prompt asks for a second four, and the format has a place for it

# The selector must not see how the question was scored or routed.
FORBIDDEN = ["topology", "token-ring", "hub-and-spoke", "threshold", "score", *DIMENSIONS]

GATE_NOT_APPLIED = "roster exhausted"
GATE_OVERRIDDEN = "host overrode the gate"  # 9S (R2): a better-rated figure was available
VIABLE = ("strong", "adequate")  # corpus_suitability ratings that count toward a viable panel
NEAR_MISS_NOTE = "roster of four; none to miss"
MANIFEST_FIELDS = ["included_works", "period", "genre", "audience_context"]
# Phase 9 step 4 (J6 amended): the cast call sees, for each built figure, the top passages one
# search of its corpus returns for the canonical question: the figures' own retrieval, no model call.
SEARCH_PASSAGES = 3


class HostCastInvalid(Exception):
    """Call 3's output failed parsing (H4) or the consistency check."""


class RosterEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    figure_id: str
    name: str
    handle: str
    primary_contribution: str
    corpus: Literal["built", "not_built"]


class Cast(NamedTuple):
    record: CastRecord
    prompt_sha256: str


def load_prompt(path: Path = PROMPT) -> tuple[str, str]:
    """The prompt text and its SHA-256. Fails loudly, naming each forbidden term it contains."""
    text = path.read_text(encoding="utf-8")
    hits = [t for t in FORBIDDEN if normalise(t) in normalise(text)]
    if hits:
        raise HostCastInvalid(f"prompt {path.name} contains forbidden term(s): {hits}")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_roster(path: Path = ROSTER, corpora: Path = CORPORA) -> list[RosterEntry]:
    """The roster, in file order. A figure is built if and only if its manifest exists."""
    data = json.loads(path.read_text(encoding="utf-8"))
    roster = [RosterEntry.model_validate(f) for f in data["figures"]]
    ids = [f.figure_id for f in roster]
    if len(set(ids)) != len(ids):
        raise ValueError(f"roster has duplicate figure ids: {ids}")
    for f in roster:
        has_manifest = (corpora / f.figure_id / "manifest.json").exists()
        if has_manifest != (f.corpus == "built"):
            raise ValueError(f"roster says {f.figure_id} corpus is {f.corpus}, but its manifest "
                             f"{'exists' if has_manifest else 'does not exist'}")
    return roster


def roster_input(roster: list[RosterEntry], corpora: Path = CORPORA,
                 search: dict | None = None) -> list[dict]:
    """What the model is told about each figure: roster fields, plus a manifest summary if built,
    and, given `search` (search_corpora's result), the passages a search of its corpus returned
    for this question: locator and preview only, never an id or a rank."""
    out = []
    for f in roster:
        manifest = None
        if f.corpus == "built":
            m = json.loads((corpora / f.figure_id / "manifest.json").read_text(encoding="utf-8"))
            manifest = {k: m[k] for k in MANIFEST_FIELDS}
            manifest["translation_edition"] = {"translator": m["translation_edition"]["translator"]}
        entry = {**f.model_dump(), "manifest": manifest}
        if search is not None and f.corpus == "built":
            entry["passages_found_for_this_question"] = [
                {"locator": p["locator"], "preview": p["preview"]}
                for p in search[f.figure_id]["passages"]]
        out.append(entry)
    return out


def _search_all(question: str, figure_ids: list[str]) -> dict:
    """On the embedding model's owner thread (K9): load each figure as a lane would, and run one
    hybrid search for the question. The top SEARCH_PASSAGES merged passages, with previews."""
    model = vectors.get_model()
    out = {}
    for figure_id in figure_ids:
        started = time.perf_counter()
        figure = hybrid.load_figure(figure_id, model, allow_build=False)
        result = hybrid.search(figure, model, question)
        text = {c["chunk_id"]: c["text"] for c in figure["chunks"]}
        out[figure_id] = {
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "passages": [{"passage_id": m["passage_id"], "locator": m["locator"],
                          "source": m["source"],
                          "preview": text[m["passage_id"]][:RETRIEVAL.preview_chars]}
                         for m in result["merged"][:SEARCH_PASSAGES]]}
    return out


async def search_corpora(question: str, roster: list[RosterEntry]) -> dict:
    """One search per built figure for the canonical question, before call 3. No model call."""
    built = [f.figure_id for f in roster if f.corpus == "built"]
    return await vectors.on_model(_search_all, question, built)


def build_input(canonical_question: str, primary: str, secondaries: list[str],
                roster: list[dict]) -> list[dict]:
    """Two input items: the question and its archetypes; then the roster as JSON."""
    first = (f"Question: {canonical_question}\n"
             f"Primary archetype: {primary}\n"
             f"Secondary archetypes: {'; '.join(secondaries) if secondaries else 'none'}")
    return [{"role": "user", "content": first},
            {"role": "user", "content": json.dumps(roster, indent=2, ensure_ascii=False)}]


def parse_cast(message_texts: list[str]) -> tuple[CastOutput, int]:
    """H4: exactly one message item must validate. Returns (output, extra message items).

    On failure the exception carries (rule, per-item errors: the error, or None if it validated).
    """
    valid, errors = [], []
    for text in message_texts:
        try:
            valid.append(CastOutput.model_validate_json(text))
            errors.append(None)
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        raise HostCastInvalid(
            f"H4: {len(valid)} of {len(message_texts)} message item(s) validated; exactly 1 "
            "required", errors)
    return valid[0], len(message_texts) - 1


def check_cast(out: CastOutput, roster: list[RosterEntry]) -> list[str]:
    """Each rule broken, in words. Empty means consistent."""
    broken, corpus = [], {f.figure_id: f.corpus for f in roster}

    counts = Counter(a.figure_id for a in out.candidate_assessments)
    for fid, n in counts.items():
        if fid not in corpus:
            broken.append(f"unknown figure {fid} assessed")
        elif n > 1:
            broken.append(f"{fid} assessed {n} times; exactly once required")
    broken += [f"roster figure {fid} not assessed" for fid in corpus if fid not in counts]

    for a in out.candidate_assessments:
        if a.figure_id not in corpus:
            continue
        rating = a.corpus_suitability.rating
        if corpus[a.figure_id] == "not_built" and rating != "unassessable":
            broken.append(f"{a.figure_id}: corpus_suitability is {rating}, but its corpus is "
                          "not_built: must be unassessable")
        if corpus[a.figure_id] == "built" and rating == "unassessable":
            broken.append(f"{a.figure_id}: corpus_suitability is unassessable, but its corpus is "
                          "built")

    if len(out.selected) != CAST_SIZE:
        broken.append(f"exactly {CAST_SIZE} selected required, got {len(out.selected)}")
    broken += [f"selected must be distinct: {fid} repeated"
               for fid, n in Counter(out.selected).items() if n > 1]
    broken += [f"unknown figure {fid} selected" for fid in dict.fromkeys(out.selected)
               if fid not in corpus]

    near = [m.figure_id for m in out.near_misses]
    unselected = [fid for fid in corpus if fid not in out.selected]
    if unselected and not near:  # 9S (R3)
        broken.append(f"near_misses is empty, but {len(unselected)} roster figure(s) were not "
                      "selected")
    broken += [f"near_misses must be distinct: {fid} repeated" for fid, n in Counter(near).items()
               if n > 1]
    for fid in dict.fromkeys(near):
        if fid not in corpus:
            broken.append(f"unknown near miss {fid}")
        elif fid in out.selected:
            broken.append(f"near miss {fid} is in selected")

    for a in out.candidate_assessments:
        for criterion in ("archetype_relevance", "question_fit", "corpus_suitability"):
            if not getattr(a, criterion).reason.strip():
                broken.append(f"{a.figure_id}: {criterion} reason must be non-empty")
    broken += [f"near miss {m.figure_id}: reason must be non-empty"
               for m in out.near_misses if not m.reason.strip()]
    for field in ("panel_diversity", "panel_redundancy", "panel_tension"):
        if not getattr(out, field).strip():
            broken.append(f"{field} must be non-empty")
    return broken


def check_alternates(out: CastOutput, roster: list[RosterEntry]) -> list[str]:
    """Each rule the second four breaks, in words. Empty: it is four to offer, or the Host named none.
    Run after check_cast passed, so every roster figure has its assessment."""
    four = out.alternates
    if not four:
        return []
    corpus = {a.figure_id: a.corpus_suitability.rating for a in out.candidate_assessments}
    known = {f.figure_id for f in roster}
    broken = []
    if len(four) != CAST_SIZE:
        broken.append(f"none or exactly {CAST_SIZE} alternates required, got {len(four)}")
    broken += [f"alternates must be distinct: {fid} repeated" for fid, n in Counter(four).items()
               if n > 1]
    for fid in dict.fromkeys(four):
        if fid not in known:
            broken.append(f"unknown alternate {fid}")
        elif fid in out.selected:
            broken.append(f"alternate {fid} is in selected")
        elif corpus[fid] not in VIABLE:
            broken.append(f"alternate {fid}: corpus_suitability is {corpus[fid]}")
    return broken


def cast_record(out: CastOutput, roster: list[RosterEntry]) -> CastRecord:
    """What the gate would have done, and why it could not; and the second four, if it can be offered.
    Plain code."""
    corpus = {a.figure_id: a.corpus_suitability.rating for a in out.candidate_assessments}
    would_reject = [fid for fid in out.selected if corpus[fid] == "weak"]
    unassessable = [fid for fid in out.selected if corpus[fid] == "unassessable"]
    unselected = [f.figure_id for f in roster if f.figure_id not in out.selected]
    # 9S (R2): a better-rated figure sat out, or none was available.
    available = [fid for fid in unselected if corpus[fid] in VIABLE]
    gate = None
    if would_reject or unassessable:
        gate = GATE_OVERRIDDEN if available else GATE_NOT_APPLIED
    # 9S (R4): from the roster's assessments, not the selection.
    viable = [f.figure_id for f in roster if corpus[f.figure_id] in VIABLE]
    fault = check_alternates(out, roster)
    return CastRecord(
        alternates=[] if fault else list(out.alternates), alternates_fault="; ".join(fault) or None,
        output=out, would_reject=would_reject, gate_unassessable=unassessable,
        gate_not_applied=gate, near_miss_note=NEAR_MISS_NOTE if not unselected else None,
        no_viable_panel=len(viable) < CAST_SIZE - 1)


class AssessmentReader:
    """Finds, in a reply still being written, whose assessment has begun: call 3's on_text.

    A small reader of JSON that keeps its place between pieces, so a piece may end anywhere. It knows
    where it is (which key of which object), so the same words in a reason, or a near miss's
    figure_id, are nothing to it. A new attempt is a new reply and starts again. `tell` gets each
    host_cast_progress payload."""

    def __init__(self, figure_ids: list[str], tell: Callable[[dict[str, Any]], None]):
        self._ids, self._tell, self._attempt = figure_ids, tell, None

    def __call__(self, text: str, attempt: int) -> None:
        if attempt != self._attempt:
            self._attempt, self._at = attempt, 0
            self._open: list[list] = []  # per open { or [: [which, the key now being given a value]
            self._string: list[str] | None = None  # the characters of a string not yet closed
            self._escaped = self._over = False
            self._seen: set[str] = set()
            self._written, self._writing = 0, None
        for character in text[self._at:]:
            self._read(character)
        self._at = len(text)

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
        elif c in "}]" and self._open:
            if self._in_assessment() and self._writing is not None:
                self._written, self._writing = self._written + 1, None
            self._open.pop()
        elif c == "," and self._open:
            self._open[-1][1] = None  # what comes next in an object is a key

    def _in_assessment(self) -> bool:
        return ([which for which, _ in self._open] == ["{", "[", "{"]
                and self._open[0][1] == "candidate_assessments")

    def _word(self, word: str) -> None:
        if not self._open:
            return
        which, key = self._open[-1]
        if which == "{" and key is None:
            self._open[-1][1] = word
            if word == "selected" and len(self._open) == 1 and not self._over:
                self._over = True
                self._say(None)
        elif (key == "figure_id" and self._in_assessment() and word in self._ids
                and word not in self._seen and not self._over):
            self._seen.add(word)
            self._writing = word
            self._say(word)

    def _say(self, writing: str | None) -> None:
        self._tell({"attempt": self._attempt, "written": self._written, "of": len(self._ids),
                    "writing": writing})


async def select_cast(trace: RunTrace, canonical_question: str, primary_archetype: str,
                      secondary_archetypes: list[str], document: RunDocument | None = None) -> Cast:
    """Call 3. With a document (V2.1) its prompt follows the Host's own, and the document the rest of the
    input; the searches use the question alone. Raises (run failed) on invalid output."""
    prompt, sha = load_prompt()
    more = {}
    if document is not None:
        prompt, added = after(prompt, "document_cast.md")
        more = {"document_prompt": added}
    roster = load_roster()
    search = await search_corpora(canonical_question, roster)
    trace.emit("cast_corpus_search", "host", {
        "query": canonical_question, "passages_per_figure": SEARCH_PASSAGES, "figures": search})
    input_items = build_input(canonical_question, primary_archetype, secondary_archetypes,
                              roster_input(roster, search=search))
    input_items[-1]["content"] = with_document(input_items[-1]["content"], document)
    text_format = cast_text_format([f.figure_id for f in roster], SECOND_FOUR)
    trace.annotate("host_cast_prompt_sha256", sha)
    trace.emit("host_cast_bound", "host", {
        "prompt_file": str(PROMPT.relative_to(ROOT)), "prompt_sha256": sha,
        "role_config": role_config("host").model_dump(), "max_round_trips": MAX_ROUND_TRIPS,
        "input_items": input_items, "streamed": True,
        "figure_id_enum": text_format["schema"]["properties"]["selected"]["items"]["enum"], **more})

    result = await call_model(
        role="host",
        instructions=prompt,
        input_items=input_items,
        tools=[],
        handlers={},
        trace=trace,
        max_round_trips=MAX_ROUND_TRIPS,
        text_format=text_format,
        on_text=AssessmentReader([f.figure_id for f in roster],
                                 lambda progress: trace.emit("host_cast_progress", "host", progress)),
    )

    try:
        out, extra_items = parse_cast(result.message_texts)
    except HostCastInvalid as error:
        trace.emit("host_cast_invalid", "host", {
            "rule": error.args[0], "errors": error.args[1],
            "message_texts": result.message_texts, "stop_reason": result.stop_reason})
        raise

    broken = check_cast(out, roster)
    if broken:
        trace.emit("host_cast_invalid", "host", {
            "rule": "consistency", "broken": broken, "output": out.model_dump()})
        raise HostCastInvalid(f"inconsistent cast output: {broken}")

    record = cast_record(out, roster)
    trace.emit("host_cast", "host", {
        "cast": record.model_dump(), "consistency": {"consistent": True, "broken": []},
        "extra_message_items": extra_items, "stop_reason": result.stop_reason})
    return Cast(record, sha)
