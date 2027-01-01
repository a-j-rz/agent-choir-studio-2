"""The one model-call wrapper: a traced tool-call loop on the Responses API (Decisions H2).

Every model call in the system goes through `call_model`. Per round trip it writes the raw
request/response to raw/, then emits a `round_trip` event naming that file; per tool execution it
emits a `tool_result` event. It never stops silently: the loop ends either `answered` or with a
`round_trip_cap_reached` event.

Retry (Decisions K9, amended in 10d): a request the server turned away
because it is busy (5xx, or a 429 whose code is not in LIMIT_CODES) is retried up to three times, after
the waits in config; a timeout or a connection error once. Each error is judged by its own kind, and
no request is sent more than four times. Every retry is logged as `round_trip_retry`, before its
wait; the last failure, or any final error, as `round_trip_failed`, and raised. The retry wraps only
the request: once a response has arrived, nothing is retried.

Reading as it is written (P10-J): given `on_text`, the request asks the API to stream, and
on_text(text_so_far, attempt) hears the reply grow; without it nothing here differs. The response the
API sends at the end is the only result: the text heard on the way is never used, and
`stream_text_differs` says when it was not the same. A stream that breaks, or ends with no final
response, is a connection error; the role's time limit covers the whole reply. on_text may not harm the
call: the first time it raises, `on_text_failed` says so and it is not called again.

Budget (8b, D1): the run's spend (est_cost_usd of every round trip, and the Researcher's searches)
is counted on the trace, and checked before every request, its retry included: at or over the run's
cap it emits budget_exhausted and raises RunBudgetExhausted. A 429 whose code is in LIMIT_CODES (the
account's quota, or the project's spend limit) emits the same
event (source account_quota) and raises AccountQuotaExhausted, never retried. Both are
BudgetExhausted, which every role-level catch-all lets through: a budget stop fails the run.

Storage (P11-A, S1): each request carries `store` from config (CALLS.store_responses, false: the
provider keeps no stored response, but by default its abuse-monitoring logs can hold the content for up
to 30 days) and, when not stored, `include: ["reasoning.encrypted_content"]`, so the
reasoning items that go back on the next trip (verbatim, with the rest of the model's output) carry
what the provider has not stored.

Tools (8b, D2): an unknown tool, or arguments that are not JSON or do not bind to the handler,
raise ToolCallInvalid; a handler's own exception is raised as ToolError, except BudgetExhausted
and FileNotFoundError, which pass through unwrapped. Each emits tool_failed first.
"""

import asyncio
import hashlib
import inspect
import json
import time
from typing import Any, Callable, Literal, Mapping

from dotenv import load_dotenv
import httpx2
import openai
from openai import AsyncOpenAI, AsyncStream
from openai.types.responses import Response
from pydantic import BaseModel

from core.config import CALLS, ModelPrice, RoleConfig, price_for, role_config, timeout_for
from core.events import utc_iso
from core.trace import RunTrace

StopReason = Literal["answered", "round_trip_cap_reached"]

# A tool handler takes the model's arguments as keywords and returns anything JSON-encodable.
# It may be sync or async (an Oracle handler will itself call a model).
ToolHandler = Callable[..., Any]
OnText = Callable[[str, int], None]  # (the reply's text so far, the attempt it belongs to)

_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    """The one shared client. The server creates it at startup (app.py's lifespan hook) so its
    blocking setup never lands inside a run; command-line use gets it here on first call.

    Importing this module needs no key. The key is read from the environment by the SDK and never
    touched here.
    """
    global _client
    if _client is None:
        load_dotenv()  # does not override variables already set in the environment
        # max_retries=0: the SDK's own retries would be invisible to the trace (§14: every retry
        # logged). call_model does every retry itself, and says so.
        client = AsyncOpenAI(max_retries=0, timeout=CALLS.timeout_s)
        client.responses  # the SDK loads this resource lazily, and synchronously: do it now
        _client = client
    return _client


class TransientExhausted(Exception):
    """A transient error on the request, and again until its retries were used up."""


class BudgetExhausted(Exception):
    """8b (D1): the run's budget is spent; it stops the run. Never a figure failure, never
    retried, and let through by every role-level catch-all (the Detective's alone records it)."""

    def __init__(self, message: str, *, source: str, role: str, figure: str | None,
                 spent_usd: float, cap_usd: float):
        super().__init__(message)
        self.source, self.role, self.figure = source, role, figure
        self.spent_usd, self.cap_usd = spent_usd, cap_usd


class RunBudgetExhausted(BudgetExhausted):
    """The run's spend reached its cap (source run_cap)."""


class AccountQuotaExhausted(BudgetExhausted):
    """The provider's 429 for the account's or the project's spending limit (source account_quota)."""


class ToolCallInvalid(Exception):
    """8b (D2): the model called a tool that does not exist, or with arguments that are not JSON
    or do not bind to the handler."""


class ToolError(Exception):
    """8b (D2): a tool handler raised. Its cause is the handler's own exception."""

    def __init__(self, tool: str):
        super().__init__(f"tool {tool!r} raised")
        self.tool = tool


# The codes, exactly, of a 429 that waiting cannot cure.
LIMIT_CODES = ("insufficient_quota", "project_spend_limit_exceeded")


def _spending_limit(error: Exception) -> bool:
    return isinstance(error, openai.RateLimitError) and error.code in LIMIT_CODES


class NoUsage(openai.OpenAIError):
    """A streamed call's final response states no usage: it cannot be priced, so it is no result."""

    def __init__(self, status: str | None, code: str | None):
        super().__init__(f"the final response (status {status!r}) holds no usage")
        self.code = code


def _budget_event(trace, role: str, source: str) -> dict[str, Any]:
    return {"role": role, "figure": getattr(trace, "figure_id", None),
            "spent_usd": round(getattr(trace, "spent_usd", 0.0), 8),
            "cap_usd": getattr(trace, "run_cap_usd", None), "source": source}


def check_budget(trace, role: str) -> None:
    """8b (D1): before spending: at or over the run's cap, emit budget_exhausted and raise
    RunBudgetExhausted. A trace with no cap (a probe's stand-in) is never stopped."""
    cap, spent = getattr(trace, "run_cap_usd", None), getattr(trace, "spent_usd", None)
    if cap is None or spent is None or spent < cap:
        return
    detail = _budget_event(trace, role, "run_cap")
    trace.emit("budget_exhausted", role, detail)
    raise RunBudgetExhausted(f"run cap ${cap} reached (spent ${detail['spent_usd']}) at {role}",
                             source="run_cap", role=role, figure=detail["figure"],
                             spent_usd=detail["spent_usd"], cap_usd=cap)


def add_spend(trace, usd: float) -> None:
    """8b (D1): count spend on the run's trace (a stand-in trace with no counter is skipped)."""
    adder = getattr(trace, "add_spend", None)
    if adder is not None:
        adder(usd)


# Before each retry. A name of its own so an offline probe can wait for nothing (or briefly) while
# the trace still records the wait it would have made: scripts.offline_traces sets it.
pause_for = asyncio.sleep


def _retry_rule(error: Exception) -> tuple[str, tuple[float, ...]]:
    """(kind, the wait before each retry that kind is given): none for a final error."""
    if isinstance(error, openai.APIConnectionError):  # timeouts included
        return "connection", (CALLS.retry_wait_s,)
    if isinstance(error, openai.InternalServerError) or (
            isinstance(error, openai.RateLimitError) and not _spending_limit(error)):
        return "busy", CALLS.busy_retry_waits_s
    return "final", ()


def _error_detail(error: Exception) -> dict[str, Any]:
    return {"error_class": type(error).__name__,
            "status": getattr(error, "status_code", None),
            "code": getattr(error, "code", None)}


def _retry_wait(error: Exception, step: float) -> tuple[float, str]:
    """Seconds before this retry: its step from config, or a longer Retry-After, capped."""
    response = getattr(error, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    try:
        asked = float(header) if header is not None else 0.0
    except ValueError:  # a date: not read
        asked = 0.0
    if asked > step:
        return min(asked, CALLS.max_retry_wait_s), "retry_after"
    return step, "config"


FINAL_EVENTS = ("response.completed", "response.failed", "response.incomplete")


class _Listener:
    """on_text, kept from harming the call it listens to: one exception and it is not called again."""

    def __init__(self, on_text: OnText, trace: RunTrace, role: str):
        self._on_text, self._trace, self._role = on_text, trace, role
        self.trip = self.attempt = 1

    def hear(self, text: str) -> None:
        if self._on_text is None:
            return
        try:
            self._on_text(text, self.attempt)
        except Exception as error:
            self._on_text = None
            self._trace.emit("on_text_failed", self._role, {
                "trip": self.trip, "attempt": self.attempt, "error": repr(error)})


class _Streamed:
    """A reply read as it was written. text and parse() are the final response's, as a raw response
    gives them; `gathered` is what the pieces added up to, which is only ever compared."""

    def __init__(self, body: dict[str, Any], gathered: str):
        self.text, self._body, self.gathered = json.dumps(body), body, gathered

    def parse(self) -> Response:
        return Response.construct(**self._body)


async def _read_stream(client, request: dict[str, Any], timeout: float,
                       listener: _Listener) -> _Streamed:
    """One streamed request, read to its final response. The SDK says nothing when a stream simply
    ends, and hands an `error` event over like any other: both are a broken connection here, as is an
    event that cannot be read. An HTTP error before the stream passes through as it is."""
    asked = httpx2.Request("POST", "/responses")  # the SDK's connection errors must name a request

    def broken(why: str) -> openai.APIConnectionError:
        return openai.APIConnectionError(message=f"stream broken: {why}", request=asked)
    gathered = ""
    try:
        async with asyncio.timeout(timeout):  # the whole reply; the client's own is per gap
            raw = await client.responses.with_raw_response.create(**request, timeout=timeout)
            # [object]: each event as the dict that was sent, so raw/ holds the response unchanged.
            async with raw.parse(to=AsyncStream[object]) as stream:
                async for event in stream:
                    kind = event["type"]
                    if kind == "response.output_text.delta":
                        gathered += event["delta"]
                        listener.hear(gathered)
                    elif kind == "error":
                        raise broken(f"error event, code {event.get('code')!r}")
                    elif kind in FINAL_EVENTS:
                        body = event["response"]
                        if body.get("usage") is None:
                            raise NoUsage(body.get("status"), (body.get("error") or {}).get("code"))
                        return _Streamed(body, gathered)
    except TimeoutError as error:
        raise openai.APITimeoutError(request=asked) from error
    except (openai.APIConnectionError, openai.APIStatusError):
        raise
    except openai.APIError as error:  # the SDK's reading of an event that carries an `error`
        raise broken(f"error event, code {error.code!r}") from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise broken(f"unreadable event ({type(error).__name__})") from error
    raise broken("it ended with no final response")


async def _create(client, request: dict[str, Any], trace: RunTrace, role: str, trip: int,
                  timeout: float, listener: _Listener | None = None):
    """The request, with its logged retries on a transient error. Raises after logging.
    `timeout` is the client's per-request option (the role's, Decisions L5(4)): not part of the
    request body, so raw/ records it on the round_trip event instead."""
    most = len(CALLS.busy_retry_waits_s)  # retries of one request, whatever mix of errors it meets
    used = {"connection": 0, "busy": 0, "final": 0}  # retries made after each kind of error
    for attempt in range(1, most + 2):
        check_budget(trace, role)  # 8b (D1): before every request, every retry included
        try:
            if listener is not None:
                listener.trip, listener.attempt = trip, attempt
                return await _read_stream(client, request, timeout, listener)
            return await client.responses.with_raw_response.create(**request, timeout=timeout)
        except Exception as error:
            kind, waits = _retry_rule(error)
            transient, made = kind != "final", used[kind]
            if made < len(waits) and attempt <= most:
                used[kind] += 1
                wait, source = _retry_wait(error, waits[made])
                trace.emit("round_trip_retry", role, {
                    "trip": trip, **_error_detail(error), "wait_s": wait, "wait_source": source,
                    # This retry's number, and the most there can be if this error keeps coming.
                    "attempt": attempt, "of": min(attempt - 1 + len(waits) - made, most)})
                await pause_for(wait)
                continue
            trace.emit("round_trip_failed", role, {
                "trip": trip, **_error_detail(error), "transient": transient,
                "attempts": attempt, "error": repr(error)})
            if transient:
                raise TransientExhausted(f"{role} trip {trip}: {error!r}") from error
            if _spending_limit(error):
                detail = _budget_event(trace, role, "account_quota")  # 8b (D1): stops the run
                trace.emit("budget_exhausted", role, detail)
                raise AccountQuotaExhausted(
                    f"the account's or the project's spending limit was reached at {role}; nothing is "
                    f"wrong with the question: {error!r}", source="account_quota",
                    role=role, figure=detail["figure"], spent_usd=detail["spent_usd"],
                    cap_usd=detail["cap_usd"]) from error
            raise
    raise AssertionError("unreachable: the last attempt always returns or raises")


class LLMResult(BaseModel):
    text: str
    stop_reason: StopReason
    round_trips: int
    input_tokens: int
    cached_input_tokens: int  # a slice of input_tokens
    cache_write_tokens: int  # a slice of input_tokens
    output_tokens: int  # includes reasoning tokens
    reasoning_tokens: int
    cost_usd: float
    # The text of each `message` item of the final response, separately. With structured
    # outputs a model may return more than one message item; the caller must see each.
    message_texts: list[str]


def estimate_cost(
    price: ModelPrice, input_tokens: int, cached: int, cache_write: int, output_tokens: int
) -> float:
    """USD at list price, unrounded. Per the SDK's usage schema, cached reads and cache writes are
    slices of input_tokens and reasoning is a slice of output_tokens, so each input token is
    priced exactly once, at the rate for its slice, and reasoning is not added on top.
    """
    plain = input_tokens - cached - cache_write
    if plain < 0:
        # A token is read from the cache or written to it, not both. If a response ever says
        # otherwise, our model of the bill is wrong: fail loudly rather than misprice quietly.
        raise ValueError(f"cached ({cached}) + cache_write ({cache_write}) exceeds input ({input_tokens})")
    return (
        plain * price.input
        + cached * price.cached_input
        + cache_write * price.cache_write
        + output_tokens * price.output
    ) / 1e6


async def call_model(
    *,
    role: str,
    instructions: str,
    input_items: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    handlers: Mapping[str, ToolHandler],
    trace: RunTrace,
    max_round_trips: int = 8,
    text_format: dict[str, Any] | None = None,
    config: RoleConfig | None = None,
    on_text: OnText | None = None,
) -> LLMResult:
    if max_round_trips < 1:
        raise ValueError(f"max_round_trips must be at least 1, got {max_round_trips}")
    cfg = config if config is not None else role_config(role)  # an override: model, effort, price
    price = price_for(cfg.model)
    timeout = timeout_for(role, getattr(trace, "role_timeouts", None))  # 8b: the run's own first
    client = get_client()
    items = list(input_items)  # our own copy: the caller's list is never mutated
    listener = None if on_text is None else _Listener(on_text, trace, role)
    totals = dict(input=0, cached=0, cache_write=0, output=0, reasoning=0)
    cost = 0.0

    for trip in range(1, max_round_trips + 1):
        request = {
            "model": cfg.model,
            "instructions": instructions,
            "input": list(items),  # a snapshot: later appends must not change what raw/ records
            "tools": tools,
            "reasoning": {"effort": cfg.reasoning_effort},
            # P11-A (S1): stored or not, from config alone. Not stored, a reasoning item can go back
            # only with its encrypted_content, so the request asks for it.
            "store": CALLS.store_responses,
        }
        if not CALLS.store_responses:
            request["include"] = ["reasoning.encrypted_content"]
        if text_format is not None:
            request["text"] = {"format": text_format}  # part of the request, so raw/ records it
        if listener is not None:
            request["stream"] = True
        started_at = utc_iso()
        t0 = time.monotonic()
        raw = await _create(client, request, trace, role, trip, timeout, listener)
        latency_s = round(time.monotonic() - t0, 3)
        body = json.loads(raw.text)  # the HTTP body exactly as returned
        response = raw.parse()  # the SDK's typed view of the same body

        usage = response.usage
        cached = usage.input_tokens_details.cached_tokens
        cache_write = usage.input_tokens_details.cache_write_tokens
        reasoning = usage.output_tokens_details.reasoning_tokens
        trip_cost = estimate_cost(price, usage.input_tokens, cached, cache_write, usage.output_tokens)
        totals["input"] += usage.input_tokens
        totals["cached"] += cached
        totals["cache_write"] += cache_write
        totals["output"] += usage.output_tokens
        totals["reasoning"] += reasoning
        cost += trip_cost
        add_spend(trace, trip_cost)  # 8b (D1): the run's spend, counted in one place

        # Function calls taken from the raw body, so they go back to the model exactly as sent.
        calls = [item for item in body["output"] if item.get("type") == "function_call"]
        requested = [{"name": c["name"], "call_id": c["call_id"], "arguments": c["arguments"]} for c in calls]

        # Evidence first, then the event that names it. No `await` between these two lines.
        raw_file = trace.write_raw(f"{role}-rt{trip}", {"request": request, "response": body})
        trace.emit(
            "round_trip",
            role,
            {
                "trip": trip,
                "model": cfg.model,  # P10-I: one role may run on two models in one run
                "reasoning_effort": cfg.reasoning_effort,
                "started_at": started_at,
                "latency_s": latency_s,
                "input_tokens": usage.input_tokens,
                "cached_input_tokens": cached,
                "cache_write_tokens": cache_write,
                "output_tokens": usage.output_tokens,
                "reasoning_tokens": reasoning,
                "tool_calls_requested": requested,
                "est_cost_usd": round(trip_cost, 8),  # 8 dp: hides float noise, keeps every real digit
                "timeout_s": timeout,
                "raw_file": raw_file,
            },
        )
        if listener is not None and raw.gathered != response.output_text:
            trace.emit("stream_text_differs", role, {"trip": trip, **{
                which: {"chars": len(text), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
                for which, text in (("gathered", raw.gathered), ("final", response.output_text))}})

        if not calls:
            return _result(response.output_text, body, "answered", trip, totals, cost)

        if trip == max_round_trips:
            # The model still wants tools, but there is no trip left to show it their results,
            # so they are not run. Say so loudly.
            trace.emit(
                "round_trip_cap_reached",
                role,
                {"max_round_trips": max_round_trips, "unexecuted_tool_calls": requested},
            )
            return _result(response.output_text, body, "round_trip_cap_reached", trip, totals, cost)

        items += body["output"]  # the model's own turn, including its reasoning and its calls
        for call in calls:
            args = _bound_call(trace, role, call, handlers)
            t1 = time.monotonic()
            try:
                result = handlers[call["name"]](**args)
                if inspect.isawaitable(result):
                    result = await result
            except (BudgetExhausted, FileNotFoundError):
                raise  # 8b: the run's budget and an unreadable corpus pass through unwrapped
            except Exception as error:
                trace.emit("tool_failed", role, {"tool": call["name"], "class": "tool_error",
                                                 "error": repr(error)})
                raise ToolError(call["name"]) from error
            duration_s = round(time.monotonic() - t1, 3)
            trace.emit(
                "tool_result",
                role,
                {
                    "name": call["name"],
                    "call_id": call["call_id"],
                    "arguments": args,
                    "result": result,
                    "duration_s": duration_s,
                },
            )
            output = result if isinstance(result, str) else json.dumps(result)
            items.append({"type": "function_call_output", "call_id": call["call_id"], "output": output})

    raise AssertionError("unreachable: the last trip always returns")


def _bound_call(trace, role: str, call: dict[str, Any],
                handlers: Mapping[str, ToolHandler]) -> dict[str, Any]:
    """8b (D2): the call's arguments, checked before the handler runs: a known tool, JSON
    arguments, and arguments that bind to its signature. Binding is checked here, so a TypeError
    raised inside a handler is never mistaken for bad arguments. Else ToolCallInvalid."""
    def invalid(reason: str):
        trace.emit("tool_failed", role, {"tool": call["name"], "class": "tool_call_invalid",
                                         "error": reason})
        return ToolCallInvalid(f"{call['name']}: {reason}")

    handler = handlers.get(call["name"])
    if handler is None:
        raise invalid(f"model called tool {call['name']!r}, which has no handler")
    try:
        args = json.loads(call["arguments"])
    except (TypeError, ValueError) as error:
        raise invalid(f"arguments are not JSON: {error}") from error
    if not isinstance(args, dict):
        raise invalid(f"arguments are not an object: {type(args).__name__}")
    try:
        inspect.signature(handler).bind(**args)
    except TypeError as error:
        raise invalid(f"arguments do not bind: {error}") from error
    return args


def _message_texts(body: dict[str, Any]) -> list[str]:
    """Each `message` output item's text, taken from the raw body, one string per item."""
    return [
        "".join(part["text"] for part in item.get("content", []) if part.get("type") == "output_text")
        for item in body["output"]
        if item.get("type") == "message"
    ]


def _result(
    text: str, body: dict[str, Any], stop: StopReason, trips: int, totals: dict[str, int], cost: float
) -> LLMResult:
    return LLMResult(
        text=text,
        stop_reason=stop,
        round_trips=trips,
        input_tokens=totals["input"],
        cached_input_tokens=totals["cached"],
        cache_write_tokens=totals["cache_write"],
        output_tokens=totals["output"],
        reasoning_tokens=totals["reasoning"],
        cost_usd=round(cost, 8),  # summed unrounded, rounded once here
        message_texts=_message_texts(body),
    )
