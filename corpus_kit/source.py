"""Pinned sources: verify local bytes, normalise; and the Gutenberg envelope.

The kit never fetches (Decisions K14). Sources are acquired by hand with each figure's `fetch.sh`,
from Project Gutenberg's own rsync host; this module only checks the bytes against the pin.
"""

import hashlib
from pathlib import Path
import re


def load_pinned(path, sha256, fetch_script) -> str:
    """The pinned source as LF text, verified against its SHA-256.

    Guarantees: no network access. A missing file raises FileNotFoundError naming `fetch_script`,
    the figure's acquisition script to run by hand. The bytes must match `sha256` (the error names
    both hashes). Decoded as UTF-8, CRLF converted to LF.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path.name} is missing: acquire it with `sh {fetch_script}`, "
                                f"run from the repository root")
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest != sha256:
        raise ValueError(f"Raw SHA-256 mismatch for {path.name}: expected {sha256}, got {digest}")
    return payload.decode("utf-8").replace("\r\n", "\n")


def envelope(text) -> tuple[int, int]:
    """(start, end): start is the offset just after the text of the single `*** START OF` line
    (its newline is not consumed); end is the offset where the single `*** END OF` line begins.
    Raises unless each line appears exactly once."""
    start_match = list(re.finditer(r"(?m)^\*\*\* START OF .*$", text))
    end_match = list(re.finditer(r"(?m)^\*\*\* END OF .*$", text))
    if len(start_match) != 1 or len(end_match) != 1:
        raise ValueError("Gutenberg envelope")
    return start_match[0].end(), end_match[0].start()
