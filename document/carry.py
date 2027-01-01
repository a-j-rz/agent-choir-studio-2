"""A document on its way through a run (V2.1; Decisions S21): what of it the run holds, and the frozen
prompts that go with it: six in the run, the Writer's two, after it, and the one that describes a picture, before
it. A run without a document never reads a prompt here, nor opens a document library.

    held = load(data)                      the parsed record, and what the panel is given of it
    with_pictures(held, described)         the same, with the descriptions the asker sent back in their places
    given_in(events)                       what the panel was given, from a run's own events
    with_document(message, document)       the message, then one plain line, then the document
    frozen(name)                           a prompt's text and its SHA-256, or DocumentPromptRefused
"""

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from document.read import Document

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
PINS = {
    "document_triage.md": "e3cd30efc0446b2171ba559dc7a62872124abbd09de6b972cb9e16b521d0c22f",
    "document_score.md": "eb564e6b537ddd3c3c2289f3c9529c881ffb9851f26130dfd6b1f5eb6e452718",
    "document_cast.md": "120a43f860d2f43fd8c69467ce5076dfc32886c3056cced3b763c14cf9a4cb97",
    "document_figure.md": "323a51f4a13064bb08a3ecd9012d93ade111574a30c45ffbddbdf48c04054fb2",
    "document_editor.md": "dbbe59198248f6f4adfefd5d6bb0333672af33cf44c28de0887508404d5703a8",
    "document_detective.md": "cbc22b665c187ca4142a2eac14b5dc2d70fd71e5f342dac7c647d7baa80b9941",
    "document_picture.md": "683407c32214ba2ad311fdf5a1ca6822065efdf35b69e264e35a34708a050b7b",
    "document_ask.md": "0771e2e97d7a29a9b4115e58de304c4c6dd989f6c94bd5ef23681ddac2180247",
    "document_writer.md": "1a1431d77068488b5c74ae5b50428e074ce6d8a57302a5bda690a02c23d2f4e2",
}
MAX_WORDS = 12_000
DETAIL = "one_paragraph"  # a run with one gives a short answer, then its recommendations
OTHER_LENGTH = "With a document the answer is one paragraph, and then the recommendations."
LINE = "The document that comes with this question:"


class DocumentPromptRefused(RuntimeError):
    """A frozen prompt is missing or is not the pinned one: no call is made."""


class RunDocument(BaseModel):
    """What the panel is given of a document, and what it is told of the rest. Never the file or its name."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str  # document.read.render, as every seat that gets the document gets it
    sha256: str  # of `text`
    text_sha256: str  # the parsed record's own
    ids: tuple[str, ...]  # every place in it, in its order
    not_read: tuple[str, ...]  # a sentence for each thing left out, and where


class Held(NamedTuple):
    record: "Document"  # the whole parsed record, for the event document_read
    given: RunDocument
    pictures: dict[str, Any] | None = None  # the event document_pictures, where the asker had any described


def load(data: bytes) -> Held:
    """Raises document.read.DocumentRefused, with a sentence for the asker."""
    from document.read import DocumentRefused, read_document
    record = read_document(data)
    if record.words > MAX_WORDS:
        raise DocumentRefused(f"This document has {record.words:,} words, and a run takes at most {MAX_WORDS:,}. "
                              "Give it a shorter one, or a part of this one.")
    return Held(record, given(record))


def with_pictures(held: Held, described: dict[str, Any]) -> Held:
    """described: choir.describer.taken_back's. Its words count as the document's do."""
    from document.read import DocumentRefused, count_words
    words = sum(count_words(p["text"]) for p in described["pictures"])
    if held.record.words + words > MAX_WORDS:
        raise DocumentRefused(f"With its descriptions of pictures this document has {held.record.words + words:,} words, and a run "
                              f"takes at most {MAX_WORDS:,}. Leave some of the pictures out, or shorten what is said of them.")
    return Held(held.record, given(held.record, described), described)


def given_in(events: list[dict[str, Any]]) -> RunDocument | None:
    from document.read import Document
    by = {e["type"]: e["payload"] for e in events if e["type"] in ("document_read", "document_pictures")}
    return given(Document.model_validate(by["document_read"]), by.get("document_pictures")) if "document_read" in by else None


def given(record: "Document", described: dict[str, Any] | None = None) -> RunDocument:
    from document.read import places, printed, render
    text = render(record, described["pictures"] if described else ())
    left = [(n.kind, n.sentence, n.parts) for n in printed(record)]
    if described:  # only what nobody described is still unread, and now it is said why
        from document.pictures import unread
        left = [(kind, *unread(described["left"])) if kind == "pictures" else (kind, sentence, parts)
                for kind, sentence, parts in left if kind != "pictures" or described["left"]]
    return RunDocument(
        text=text, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), text_sha256=record.text_sha256,
        ids=tuple(places(text)),
        not_read=tuple(sentence + (f" In {', '.join(parts)}." if parts else "") for _, sentence, parts in left))


def frozen(name: str) -> tuple[str, str]:
    path = PROMPTS / name
    data = path.read_bytes() if path.is_file() else b""
    sha = hashlib.sha256(data).hexdigest()
    if sha != PINS[name]:
        raise DocumentPromptRefused(f"prompts/{name} is not the frozen one (sha256 {sha[:12]}…, pinned "
                                    f"{PINS[name][:12]}…)")
    return data.decode("utf-8"), sha


def check_frozen() -> None:
    for name in PINS:
        frozen(name)


def after(prompt: str, name: str) -> tuple[str, dict[str, str]]:
    """The prompt with a frozen one after it, and that one's path and hash, for the event that records it."""
    text, sha = frozen(name)
    return f"{prompt.rstrip()}\n\n{text}", {f"prompts/{name}": sha}


def with_document(message: str, document: RunDocument | None) -> str:
    return message if document is None else f"{message}\n\n{LINE}\n\n{document.text}"
