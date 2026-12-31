"""The describer (V2.1): what is in each picture of a document, in words, before the question is asked and only where
the asker wants it. No figure ever sees a picture: what one saw could not be told afterwards. A description can be read,
corrected, cited and found wrong.

    chosen(found, wanted)             which pictures to describe, or DescriberRefused
    describer_run(trace, found, asked)  a run body, with its own trace: pictures_found, then one call a picture, up to
                                      four at once, each ending in picture_described or picture_unread
    configured(trace)                 this run's own cap, before it begins
    described(run_dir)                what a run has described so far, as the page draws it
    taken_back(found, run_dir, texts) the event document_pictures, from what the asker sent back with the question
    likely_usd(pictures)              the page's estimate, from their sizes

What it is sent: prompts/document_picture.md, and one picture as document.pictures.clean makes it. Never the document,
the slide's title or the file's name, so it can't write what it expects to see. Code puts its four fields together as
one plain text. One picture that fails doesn't stop the others.

The trace holds no picture. raw/ has its SHA-256, size and type where its data was (core.redact), and `key` says which
picture of the file it is: what is stored, and what of it is shown.
"""

import asyncio
import base64
import hashlib
import math
from pathlib import Path
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.detective import load_events
from core.config import (DESCRIBER_AT_ONCE, DESCRIBER_MAX_PICTURES, DESCRIBER_OTHER_TOKENS, DESCRIBER_RUN_CAP_USD, IMAGE_DETAIL,
                         IMAGE_PATCH_PX, IMAGE_TOKENS_PER_PATCH, price_for, role_config)
from core.llm import BudgetExhausted, call_model
from core.trace import RunTrace
from document.carry import frozen

ROLE = "describer"
PROMPT = "document_picture.md"


class DescriberRefused(ValueError):
    """These pictures can't be described, or taken back: the message is a sentence for the asker."""


class Description(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str
    words: str
    shows: str
    estimates: list[str]


_S = {"type": "string"}
FORMAT = {"type": "json_schema", "name": "picture_description", "strict": True, "schema": {
    "type": "object", "properties": {"kind": _S, "words": _S, "shows": _S, "estimates": {"type": "array", "items": _S}},
    "required": ["kind", "words", "shows", "estimates"], "additionalProperties": False}}


def plain(text: str) -> str:
    """Text and nothing else: one kind of line end, no control characters, no space at the end of a line."""
    lines = (re.sub(r"[\x00-\x08\x0e-\x1f\x7f]", "", line.replace("\t", " ")).rstrip() for line in text.splitlines())
    return "\n".join(lines).strip()


def together(d: Description) -> str:
    printed, estimates = plain(d.words), [e for e in map(plain, d.estimates) if e]
    kind = plain(d.kind).rstrip(".")
    return plain("\n".join([
        (kind[:1].upper() + kind[1:] or "Of no stated kind") + ".",
        f"Printed on it:\n{printed}" if printed else "Nothing is printed on it.",
        f"What it shows: {plain(d.shows)}",
        *(["Read off it by eye, so only estimates:", *estimates] if estimates else [])]))


# ---------------------------------------------------------------- which, and what it may cost

def chosen(found, wanted: list[str] | None = None) -> list[tuple[Any, tuple[str, ...]]]:
    """(a picture, its places) for each call. Without `wanted`, each that isn't probably a logo or decoration. The same
    picture in several places is described once."""
    from document.pictures import different
    if wanted is None:
        asked = [(p, ids) for p, ids in different(found) if not p.clutter]
    else:
        if unknown := set(wanted) - {p.id for p in found if not p.why}:
            raise DescriberRefused(f"{len(unknown)} of these pictures can't be described, or are not in this file. Add the file again.")
        asked = [(p, kept) for p, ids in different(found) if (kept := tuple(i for i in ids if i in wanted))]
    if not asked:
        raise DescriberRefused("There is no picture in this document to describe.")
    return asked[:DESCRIBER_MAX_PICTURES]


def likely_usd(picture) -> float:
    price = price_for(role_config(ROLE).model)
    patches = math.ceil(picture.width / IMAGE_PATCH_PX) * math.ceil(picture.height / IMAGE_PATCH_PX)
    other, out = DESCRIBER_OTHER_TOKENS
    return ((math.ceil(patches * IMAGE_TOKENS_PER_PATCH) + other) * price.input + out * price.output) / 1e6


# ---------------------------------------------------------------- the run

def configured(trace: RunTrace) -> None:
    trace.set_run_cap(DESCRIBER_RUN_CAP_USD, ROLE)


async def describer_run(trace: RunTrace, found, asked: list[tuple[Any, tuple[str, ...]]]) -> dict[str, Any]:
    cfg = role_config(ROLE)
    prompt, sha = frozen(PROMPT)
    trace.annotate("describes_pictures", True)
    trace.annotate(ROLE, {**cfg.model_dump(), "usd_per_1m_tokens": price_for(cfg.model).model_dump()})
    trace.emit("pictures_found", ROLE, {
        "document_prompt": {f"prompts/{PROMPT}": sha}, "instructions": prompt, "image_detail": IMAGE_DETAIL,
        "asked": [{"ids": list(ids), "key": p.key} for p, ids in asked],
        "not_asked": [{"id": p.id or None, "parts": list(p.parts), "count": p.count, "why": p.why or ("clutter" if p.clutter else "too_many")}
                      for p in found if not any(p.id in ids for _, ids in asked)]})
    turns, spent = asyncio.Semaphore(DESCRIBER_AT_ONCE), []

    async def one(picture, ids) -> bool:
        async with turns:
            if spent:  # the cap was reached meanwhile: nothing more is sent
                return _unread(trace, picture, ids, "RunBudgetExhausted")
            try:
                await _describe(trace, prompt, picture, ids)
                return True
            except BudgetExhausted as error:
                spent.append(error)
                return _unread(trace, picture, ids, type(error).__name__)
            except Exception as error:  # noqa: BLE001 — this picture's alone, and the others go on
                return _unread(trace, picture, ids, type(error).__name__)
    done = await asyncio.gather(*(one(*a) for a in asked))
    if spent:
        raise spent[0]
    return {"described": sum(done), "unread": len(done) - sum(done)}


def _unread(trace: RunTrace, picture, ids, error: str) -> bool:
    trace.emit("picture_unread", ROLE, {"ids": list(ids), "key": picture.key, "error": error})
    return False


async def _describe(trace: RunTrace, prompt: str, picture, ids: tuple[str, ...]) -> None:
    from document.pictures import clean
    image = await asyncio.to_thread(clean, picture)
    result = await call_model(role=ROLE, instructions=prompt, input_items=[{"role": "user", "content": [
        {"type": "input_image", "image_url": f"data:image/png;base64,{base64.b64encode(image).decode()}", "detail": IMAGE_DETAIL}]}],
        tools=[], handlers={}, trace=trace, max_round_trips=1, text_format=FORMAT)
    try:
        output = Description.model_validate_json(result.text)
    except ValidationError:  # its message repeats the answer
        raise ValueError("the description could not be read") from None
    text = together(output)
    trace.emit("picture_described", ROLE, {
        "ids": list(ids), "key": picture.key, "image_sha256": hashlib.sha256(image).hexdigest(), "image_bytes": len(image),
        "image_type": "image/png", "width": picture.width, "height": picture.height, "output": output.model_dump(),
        "text": text, "text_sha256": _sha(text), "est_cost_usd": result.cost_usd})


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- what came of it

def _of(run_dir: Path) -> list[dict[str, Any]]:
    events = load_events(run_dir)
    if not any(e["type"] == "pictures_found" for e in events):
        raise DescriberRefused("There are no such descriptions. Read the pictures again.")
    return events


def described(run_dir: Path) -> dict[str, Any]:
    events = _of(run_dir)
    return {"run_id": run_dir.name,
            "described": [{"ids": e["payload"]["ids"], "text": e["payload"]["text"]} for e in events if e["type"] == "picture_described"],
            "unread": [e["payload"]["ids"] for e in events if e["type"] == "picture_unread"]}


def taken_back(found, run_dir: Path, texts: dict[str, str]) -> dict[str, Any]:
    """texts: a picture's id → what the asker sent back for it. Each must be a picture of this file, and one that run
    described. A text that isn't the run's own is the asker's correction. `left`: every other picture, and why."""
    events = _of(run_dir)
    was = {i: e["payload"] for e in events if e["type"] == "picture_described" for i in e["payload"]["ids"]}
    failed = {i for e in events if e["type"] == "picture_unread" for i in e["payload"]["ids"]}
    by = {p.id: p for p in found if p.id}
    if not texts or any(i not in by or i not in was or was[i]["key"] != by[i].key for i in texts):
        raise DescriberRefused("These descriptions are of another file's pictures. Read the pictures again.")
    said = {i: plain(t) for i, t in texts.items()}
    if not all(said.values()):
        raise DescriberRefused("One of the descriptions is empty. Leave that picture out instead.")
    return {
        "describer_run_id": run_dir.name,
        "pictures": [{"id": i, "key": p.key, "image_sha256": was[i]["image_sha256"], "text": said[i], "text_sha256": _sha(said[i]),
                      "corrected": said[i] != was[i]["text"]} for i, p in by.items() if i in said],
        "left": [{"id": p.id or None, "parts": list(p.parts), "count": p.count, "why": p.why or (
            "left_out" if p.id in was else "failed" if p.id in failed else "clutter" if p.clutter else "too_many")}
            for p in found if p.id not in said]}
