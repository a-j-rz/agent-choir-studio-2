"""Streamed replies for the offline probes (P10-J): one place, for the fakes that stream.

    Stream(events)                       what a raw response's parse(to=AsyncStream[object]) gives
    of_body(body, usage, size=40)        the events the Responses API sends for a whole body
    async with sdk_client(serve) as c:   the real SDK over a local transport: no network
                                         serve(n, request) → an Answer for the n-th request, from 1;
                                         a request the API would refuse (store false, a reasoning
                                         item sent back without encrypted_content) gets its 400

`Stream` skips the SDK, for probes that are about something else. `sdk_client` does not: its answers are
bytes of server-sent events, with waits and breaks between them.
"""

import asyncio
import contextlib
import json
from typing import Any, NamedTuple

import httpx2
from openai import AsyncOpenAI


class Stream:
    def __init__(self, events: list[dict[str, Any]]):
        self._events = events

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def __aiter__(self):
        for event in self._events:
            yield event


def plain(usage) -> Any:
    """A fake's usage object as the JSON the API sends."""
    return {k: plain(v) for k, v in vars(usage).items()} if hasattr(usage, "__dict__") else usage


def delta(text: str) -> dict[str, Any]:
    return {"type": "response.output_text.delta", "item_id": "msg_1", "output_index": 0,
            "content_index": 0, "delta": text, "logprobs": []}


def final(body: dict[str, Any], kind: str = "response.completed") -> dict[str, Any]:
    return {"type": kind, "response": body}


def of_body(body: dict[str, Any], usage=None, size: int = 40) -> list[dict[str, Any]]:
    text = "".join(p["text"] for item in body["output"] if item["type"] == "message"
                   for p in item["content"])
    events = [{"type": "response.created", "response": {"status": "in_progress"}},
              *(delta(text[i:i + size]) for i in range(0, len(text), size)),
              final({**body, **({"usage": plain(usage)} if usage is not None else {})})]
    return [{**e, "sequence_number": n} for n, e in enumerate(events)]


def response(text: str, status: str = "completed", usage: Any = True, **more) -> dict[str, Any]:
    """A whole response, as the API sends it. usage None: it states none."""
    return {"id": "resp_1", "object": "response", "created_at": 1, "model": "probe", "status": status,
            "error": None, "incomplete_details": None, "parallel_tool_calls": True, "tools": [],
            "tool_choice": "auto", "output": [{
                "id": "msg_1", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}]}] if text else [],
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                      "input_tokens_details": {"cached_tokens": 10, "cache_write_tokens": 5},
                      "output_tokens_details": {"reasoning_tokens": 7}} if usage else None, **more}


def sent(event: dict[str, Any]) -> bytes:
    return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()


class Answer(NamedTuple):
    """parts: bytes to send, an event, a number of seconds to wait, or an exception: the wire breaks."""

    parts: list[Any]
    status: int = 200
    content_type: str = "text/event-stream"


class _Body(httpx2.AsyncByteStream):
    def __init__(self, parts):
        self._parts = parts

    async def __aiter__(self):
        for part in self._parts:
            if isinstance(part, Exception):
                raise part
            if isinstance(part, (int, float)):
                await asyncio.sleep(part)
            else:
                yield part if isinstance(part, bytes) else sent(part)


def _refused(body: dict[str, Any]) -> dict[str, Any] | None:
    """P11-A (S1): the API's 400 for a request with store false that sends back a reasoning item
    without its encrypted_content (the provider kept nothing to read it from); else None."""
    if body.get("store") is not False:
        return None
    for item in body.get("input", []):
        if isinstance(item, dict) and item.get("type") == "reasoning" \
                and not item.get("encrypted_content"):
            text = (f"Item with id '{item.get('id')}' not found. Items are not persisted when "
                    "`store` is set to false. Try again with `store` set to true, or remove this "
                    "item from your input.")
            return {"error": {"message": text, "type": "invalid_request_error", "param": "input",
                              "code": None}}
    return None


@contextlib.asynccontextmanager
async def sdk_client(serve):
    """(the client, the request bodies it was sent)."""
    bodies: list[dict[str, Any]] = []

    async def handle(request):
        bodies.append(json.loads(request.content))
        refused = _refused(bodies[-1])  # P11-A (S1): as the API refuses it, before serve sees it
        if refused is not None:
            return httpx2.Response(400, json=refused, request=request)
        answer = serve(len(bodies), bodies[-1])
        return httpx2.Response(answer.status, headers={"content-type": answer.content_type},
                               stream=_Body(answer.parts), request=request)
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handle)) as http:
        yield AsyncOpenAI(api_key="probe", base_url="http://probe.invalid", max_retries=0,
                          http_client=http), bodies
