"""Key fragments never reach a trace (Decisions N8 (2)): one pure function, applied where a trace is
written, never at the places an error is described.

    redact_secrets(obj) -> obj    str, dict and list, recursively; anything else returned as it is

A provider's error text can hold a masked fragment of the key that was sent ("Incorrect API key
provided: sk-proj-abc1****wxyz"), and that text is copied into round_trip_failed, figure_failed,
the failure annotation and elsewhere. RunTrace.emit applies this to every payload before the Event
is built, so the live view and events.jsonl agree, and RunTrace.annotate to every value, so
summary.json holds none either. Raw files (RunTrace.write_raw) are left alone: they hold request
and response bodies, which carry no key.

    sk-<four or more of A-Z a-z 0-9 _ * ->   →  sk-[redacted]    (a word boundary before the s, so
                                                                "risk-averse" and "task-based" stay)
    Bearer <anything up to whitespace>      →  Bearer [redacted]

One "sk-" is left alone, the one inside a passage id, "cd-o-sk-00-p1" (S14): straight after a letter
or digit and a hyphen, and followed by the id's tail and nothing more: two digits, then perhaps "-p"
and one to three digits. Anything longer is masked, so "key-sk-proj-…" and "key-sk-00-p1abcdef" are.

Dict keys are not changed: they are our own names, never provider text.
"""

import re
from typing import Any

ID_TAIL = r"(?<=[^\W_]-)sk-[0-9]{2}(?:-p[0-9]{1,3})?(?![\w*\-])"
KEY = re.compile(rf"\b(?!{ID_TAIL})sk-[A-Za-z0-9_*\-]{{4,}}")
BEARER = re.compile(r"Bearer\s+\S+")


def redact_secrets(obj: Any) -> Any:
    """obj with every key fragment and bearer token in its strings replaced. Pure."""
    if isinstance(obj, str):
        return BEARER.sub("Bearer [redacted]", KEY.sub("sk-[redacted]", obj))
    if isinstance(obj, dict):
        return {k: redact_secrets(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_secrets(v) for v in obj]
    return obj
