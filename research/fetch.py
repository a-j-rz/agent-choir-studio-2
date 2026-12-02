"""Fetch backends (7a): one method, `await backend.fetch(url) -> dict`. Page text is ours.

    LiveFetch      HTTP GET, at most 5 redirects, a byte cap and a timeout
    StubFetch      answers from fixture pages (no network)
    ReplayFetch    answers from a finished run folder's raw files: the same bytes, so the same text

Every backend returns the same shape, built by page_result():

    {"status", "url", "final_url", "http_status", "content_type", "data": bytes | None,
     "text": str | None, "truncated": bool, "error": str | None, "error_class": str | None,
     "challenge_marker": str | None}

status is one of: ok · fetch_challenged (a bot challenge, not the page: see below) ·
fetch_empty (fewer than 200 characters of text) · fetch_blocked (HTTP 401,
403 or 451, or a proxy refusal) · fetch_failed (timeout, DNS, other 4xx/5xx, too many redirects) ·
fetch_unsupported (not HTML, plain text or PDF) · fetch_too_large (over the byte cap).
A fetch_failed also carries error_class: connect_timeout · connection_refused · dns · read_timeout ·
http_status (the code is in http_status) · other. Every other status has error_class None.

Text is a pure function of (content type, bytes): HTML keeps visible text only (script, style,
noscript and template dropped; whitespace collapsed); PDF is pypdf's text, pages joined with a
blank line. It is then cut at RESEARCH_PAGE_TEXT_MAX_CHARS with a marker line.

Bot challenges (7a.5): a page whose text is shorter than RESEARCH_CHALLENGE_MAX_CHARS and contains
one of RESEARCH_CHALLENGE_MARKERS (case-insensitive) is fetch_challenged, checked before
fetch_empty; the first marker found, in list order, is recorded. Getting past a challenge is out
of scope: no headless browser, no cookie handling, no site-specific API. Known cost: NCBI, PMC and
PubMed pages, a main tier-1 source for health evidence, are often challenged (all five
challenges in 7a stage 2 came from them).
"""

import base64
import io
import json
import socket
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Mapping

import httpx2
from pypdf import PdfReader

from core.config import (RESEARCH_CHALLENGE_MARKERS, RESEARCH_CHALLENGE_MAX_CHARS,
                         RESEARCH_FETCH_MAX_BYTES, RESEARCH_FETCH_TIMEOUT_S,
                         RESEARCH_PAGE_TEXT_MAX_CHARS)
from research.search import USER_AGENT

MAX_REDIRECTS = 5
EMPTY_BELOW_CHARS = 200
BLOCKED_HTTP = (401, 403, 451)
HTML_TYPES = ("text/html", "application/xhtml+xml")
CUT_MARKER = "[… page text cut at {n} characters]"


# ---- bytes to text --------------------------------------------------------------------------

class _VisibleText(HTMLParser):
    SKIP = {"script", "style", "noscript", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        self.parts.append(" ")  # a tag boundary separates words: <p>a</p><p>b</p> is "a b"

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skipping:
            self.skipping -= 1
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split())


def pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages)


def media_type(content_type: str | None) -> str:
    return (content_type or "").split(";")[0].strip().lower()


def _charset(content_type: str | None) -> str:
    for part in (content_type or "").split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            return value.strip('"').strip()
    return "utf-8"


def to_text(content_type: str | None, data: bytes) -> str | None:
    """The page's text, or None when the content type is not one we read."""
    kind = media_type(content_type)
    try:
        decoded = data.decode(_charset(content_type), errors="replace")
    except LookupError:  # an unknown charset name
        decoded = data.decode("utf-8", errors="replace")
    if kind in HTML_TYPES:
        return html_to_text(decoded)
    if kind == "text/plain":
        return decoded
    if kind == "application/pdf":
        return pdf_to_text(data)
    return None


def cut(text: str) -> tuple[str, bool]:
    if len(text) <= RESEARCH_PAGE_TEXT_MAX_CHARS:
        return text, False
    marker = CUT_MARKER.format(n=RESEARCH_PAGE_TEXT_MAX_CHARS)
    return text[:RESEARCH_PAGE_TEXT_MAX_CHARS] + "\n" + marker, True


def error_class(error: BaseException) -> str:
    """Why a request failed, from the exception and its causes: never from its message text."""
    if isinstance(error, httpx2.ConnectTimeout):
        return "connect_timeout"
    if isinstance(error, httpx2.ReadTimeout):
        return "read_timeout"
    seen, cause = set(), error
    while cause is not None and id(cause) not in seen:  # httpx2 → httpcore2 → OSError
        seen.add(id(cause))
        if isinstance(cause, socket.gaierror):
            return "dns"
        if isinstance(cause, ConnectionRefusedError):
            return "connection_refused"
        cause = cause.__cause__ or cause.__context__
    return "other"


def challenge_marker(text: str) -> str | None:
    """The first challenge marker in a short page's text, or None."""
    if len(text) >= RESEARCH_CHALLENGE_MAX_CHARS:
        return None
    lowered = text.lower()
    return next((m for m in RESEARCH_CHALLENGE_MARKERS if m in lowered), None)


def page_result(url: str, final_url: str | None, http_status: int | None,
                content_type: str | None, data: bytes | None, status: str | None = None,
                error: str | None = None, error_class: str | None = None) -> dict[str, Any]:
    """The one place a fetch's status and text are decided, for every backend."""
    out = {"status": status, "url": url, "final_url": final_url, "http_status": http_status,
           "content_type": content_type, "data": data, "text": None, "truncated": False,
           "error": error, "error_class": error_class, "challenge_marker": None}
    if status is not None:
        return out
    if http_status in BLOCKED_HTTP:
        return {**out, "status": "fetch_blocked"}
    if http_status is None:
        return {**out, "status": "fetch_failed", "error_class": "other"}
    if http_status >= 400:
        return {**out, "status": "fetch_failed", "error_class": "http_status"}
    if data is not None and len(data) > RESEARCH_FETCH_MAX_BYTES:
        return {**out, "status": "fetch_too_large", "data": None}
    try:
        text = to_text(content_type, data or b"")
    except Exception as error:  # a broken PDF, say: the page could not be read
        return {**out, "status": "fetch_failed", "error": f"text: {type(error).__name__}",
                "error_class": "other"}
    if text is None:
        return {**out, "status": "fetch_unsupported"}
    text, truncated = cut(text)
    marker = challenge_marker(text)
    if marker is not None:  # before fetch_empty: a challenge is usually short
        return {**out, "status": "fetch_challenged", "text": text, "truncated": truncated,
                "challenge_marker": marker}
    status = "fetch_empty" if len(text.strip()) < EMPTY_BELOW_CHARS else "ok"
    return {**out, "status": status, "text": text, "truncated": truncated}


# ---- backends -------------------------------------------------------------------------------

class LiveFetch:
    name = "live"

    def __init__(self, timeout_s: float = RESEARCH_FETCH_TIMEOUT_S,
                 max_bytes: int = RESEARCH_FETCH_MAX_BYTES):
        self.timeout_s = timeout_s
        self.max_bytes = max_bytes

    async def fetch(self, url: str) -> dict[str, Any]:
        try:
            # trust_env (the default): the same proxy and TLS behaviour as the OpenAI client.
            async with httpx2.AsyncClient(timeout=self.timeout_s, follow_redirects=True,
                                          max_redirects=MAX_REDIRECTS,
                                          headers={"user-agent": USER_AGENT}) as client:
                async with client.stream("GET", url) as response:
                    final_url = str(response.url)
                    status, kind = response.status_code, response.headers.get("content-type")
                    if status >= 400 or to_text_kind(kind) is None:
                        return page_result(url, final_url, status, kind, None,
                                           status=None if status >= 400 else "fetch_unsupported")
                    declared = response.headers.get("content-length")
                    if declared and declared.isdigit() and int(declared) > self.max_bytes:
                        return page_result(url, final_url, status, kind, None,
                                           status="fetch_too_large")
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data += chunk
                        if len(data) > self.max_bytes:
                            return page_result(url, final_url, status, kind, None,
                                               status="fetch_too_large")
        except httpx2.ProxyError as error:
            return page_result(url, None, None, None, None, status="fetch_blocked",
                               error=type(error).__name__)
        except httpx2.HTTPError as error:  # timeout, DNS, refused connection, too many redirects
            return page_result(url, None, None, None, None, status="fetch_failed",
                               error=type(error).__name__, error_class=error_class(error))
        return page_result(url, final_url, status, kind, bytes(data))


def to_text_kind(content_type: str | None) -> str | None:
    """'html', 'text' or 'pdf' for a type we read; None for anything else."""
    kind = media_type(content_type)
    return ("html" if kind in HTML_TYPES else "text" if kind == "text/plain"
            else "pdf" if kind == "application/pdf" else None)


class StubFetch:
    """Fixture pages: url → (content type, bytes). An unknown URL is fetch_failed (HTTP 404)."""

    name = "stub"

    def __init__(self, pages: Mapping[str, tuple[str, bytes]]):
        self.pages = pages

    async def fetch(self, url: str) -> dict[str, Any]:
        if url not in self.pages:
            return page_result(url, url, 404, None, None)
        kind, data = self.pages[url]
        return page_result(url, url, 200, kind, data)


class ReplayFetch:
    """The pages a recorded run fetched, URL by URL in order: the same bytes from raw/."""

    name = "replay"

    def __init__(self, run_dir: Path):
        run_dir = Path(run_dir)
        self.recorded: dict[str, list[dict[str, Any]]] = {}
        for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            if e["type"] != "research_fetch":
                continue
            p = e["payload"]
            data = None
            if p.get("raw_file"):
                raw = json.loads((run_dir / "raw" / p["raw_file"]).read_text(encoding="utf-8"))
                data = base64.b64decode(raw["bytes_b64"])
            self.recorded.setdefault(p["url"], []).append({**p, "data": data})

    async def fetch(self, url: str) -> dict[str, Any]:
        queue = self.recorded.get(url)
        if not queue:
            return page_result(url, None, None, None, None, status="fetch_failed",
                               error="not in the recorded run", error_class="other")
        p = queue.pop(0)
        if p["data"] is None:  # nothing was read: the recorded status stands
            return page_result(url, p["final_url"], p["http_status"], p["content_type"], None,
                               status=p["status"], error=p.get("error"),
                               error_class=p.get("error_class"))
        return page_result(url, p["final_url"], p["http_status"], p["content_type"], p["data"])
