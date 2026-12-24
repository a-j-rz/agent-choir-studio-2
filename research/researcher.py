"""The Researcher (Phase 7a; Decisions M2): two bound tools, one call, then verify().

    tools, handlers, state = bind_research(research_input, trace, search_backend, fetch_backend)
    pack = await research(research_input, trace, search_backend, fetch_backend)

Budgets live in the handlers, as in bind_oracle, and are counted per run:

    search(gap_id, query)   refused if gap_id is not an input gap, or RESEARCH_MAX_QUERIES have run.
                            Each result keeps rank, url, title, publishedDate, score; every other
                            field (text, highlights, summary, …) is dropped and named in the event.
    fetch(url)              refused if no search in this run returned the URL (exact string match),
                            or if RESEARCH_MAX_FETCHES have run. It is charged to the earliest
                            query that returned it and is under RESEARCH_MAX_FETCHES_PER_QUERY
                            (7a.5); only if every such query is at the cap is it refused.

A refusal is returned to the model as something it can read, and emitted as research_refused; it
never raises.

Identity terms (7b.1; Decisions G1): before a query is sent, it is checked against the terms the
identity scan uses (scripts/identity_scan.py's loader; the terms live outside the repository). A
match refuses the search (reason identity_term); the event records the query's sha256, never its
text, and nothing is sent. With no terms file a live Researcher (ExaSearch) refuses to start:
ResearchFailed identity_terms_missing. The model's own tool call still carries the query, so
core.llm's round-trip raw file and tool_result event hold it (the guard stops the send only). Fetched bytes and text go to raw/; search responses never do, only the kept fields.

research() composes the prompt and one input message, runs call_model, parses the output (H4:
exactly one message item must validate), runs verify(), and emits the pack and its Choir view. The
message begins with the UTC date the run began (P10-J: the trace's started_at; recorded as `today` in
research_input; given to no other seat).
research_input also names the prompt (P12-A_01b, S1): prompt_file, and prompt_sha256 of the bytes read
once for this call, before the event; compose is given that text. A trace from before has neither.
An output that cannot be read emits research_invalid and raises ResearchFailed: no repair, no guess.
Faults in the form of one that can (factpack.settle, P10-J) do not: each is settled towards giving the
figures less, and named in one research_faults event before fact_pack. With none there is no such event.

Stages (7c): research() runs before the panel (`pre_panel`, the default) and at most once more,
as the token-ring intervention (`intervention`). In a stage other than pre_panel every event it
emits, call_model's round trips included, carries `"stage"`; pre-panel events carry no stage key,
so their bytes are exactly as before. Readers find the pre-panel pack as the one without `stage`.

Never imports choir.oracle: the Oracle and the Researcher never invoke each other.
"""

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Sequence

from pydantic import ValidationError

from core.config import (RESEARCH_MAX_FETCHES, RESEARCH_MAX_FETCHES_PER_QUERY,
                         RESEARCH_MAX_QUERIES, RESEARCH_MAX_ROUND_TRIPS)
from core.llm import add_spend, call_model, check_budget
from research.factpack import (TEXT_FORMAT, FactPack, ResearchFailed, ResearcherOutput,
                               ResearchInput, choir_view, settle, verify)
from scripts.identity_scan import load_terms, terms_path

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "prompts" / "researcher.md"
ROLE = "researcher"
KEPT_FIELDS = ("url", "title", "publishedDate", "score")

SEARCH_TOOL = {
    "type": "function",
    "name": "search",
    "description": (f"Search the web for one gap. Returns titles, addresses and dates, no page "
                    f"text. At most {RESEARCH_MAX_QUERIES} searches in total."),
    "parameters": {
        "type": "object",
        "properties": {
            "gap_id": {"type": "string", "description": "The id of the gap this search serves"},
            "query": {"type": "string", "description": "The search query"},
        },
        "required": ["gap_id", "query"],
        "additionalProperties": False,
    },
    "strict": True,
}
FETCH_TOOL = {
    "type": "function",
    "name": "fetch",
    "description": (f"Return the text of one page a search returned. At most "
                    f"{RESEARCH_MAX_FETCHES_PER_QUERY} per search, {RESEARCH_MAX_FETCHES} in total."),
    "parameters": {
        "type": "object",
        "properties": {"url": {"type": "string", "description": "An address a search returned"}},
        "required": ["url"],
        "additionalProperties": False,
    },
    "strict": True,
}


def keep(results: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """(kept results, sorted names of every dropped field). Rank is the result's position."""
    kept, dropped = [], set()
    for rank, result in enumerate(results, 1):
        kept.append({"rank": rank, **{k: result[k] for k in KEPT_FIELDS if k in result}})
        dropped |= set(result) - set(KEPT_FIELDS) - {"rank"}
    return kept, sorted(dropped)


def identity_hit(query: str, terms: Sequence[str]) -> bool:
    """Case-insensitive substring, as the identity scan matches."""
    low = query.lower()
    return any(t.lower() in low for t in terms)


def bind_research(research_input: ResearchInput, trace, search_backend, fetch_backend,
                  identity_terms: Sequence[str] = ()):
    """(tools, handlers, state) for one Researcher run. state() is a copy of what happened."""
    gap_ids = [g.gap_id for g in research_input.gaps]
    queries: list[dict[str, Any]] = []  # {query_id, gap_id, query, urls}
    fetches: list[dict[str, Any]] = []  # {query_id, url, status}
    fetched_ok: dict[str, str] = {}  # url → text as returned to the model

    def refuse(tool: str, arguments: dict[str, Any], reason: str, detail: str,
               **extra: Any) -> dict[str, Any]:
        trace.emit("research_refused", ROLE, {"tool": tool, "arguments": arguments,
                                              "reason": reason, "detail": detail, **extra})
        return {"refused": reason, "detail": detail}

    async def search(gap_id: str, query: str) -> dict[str, Any]:
        args = {"gap_id": gap_id, "query": query}
        if gap_id not in gap_ids:
            return refuse("search", args, "unknown_gap",
                          f"{gap_id!r} is not a gap in this task; the gaps are {', '.join(gap_ids)}")
        if identity_hit(query, identity_terms):  # before the budget: nothing is sent or spent
            return refuse("search", {"gap_id": gap_id,
                                     "query_sha256": hashlib.sha256(query.encode()).hexdigest()},
                          "identity_term", "the query contains an identifying term and was not "
                          "sent; search without it")
        if len(queries) >= RESEARCH_MAX_QUERIES:
            return refuse("search", args, "query_budget_exhausted",
                          f"all {RESEARCH_MAX_QUERIES} searches have been used")
        check_budget(trace, ROLE)  # 8b (D1): the run's cap, before a search spends anything
        query_id = f"Q{len(queries) + 1}"
        record = {"query_id": query_id, "gap_id": gap_id, "query": query, "urls": []}
        queries.append(record)  # a sent search spends budget, whatever comes back
        response = await search_backend.search(query)
        # 8b (D1): counted on the run's spend once sent, whatever came back (Decisions M9: Exa
        # is most of a research run's cost, so a cap that ignored it would cap the cheap part).
        add_spend(trace, search_backend.price_per_request_usd)
        # After the request, because it records what the backend actually sent (never headers);
        # still before research_results, so the order the trace shows is query, then results.
        trace.emit("research_query", ROLE, {"query_id": query_id, "gap_id": gap_id,
                                            "query": query, "request": response["request"]})
        if response["error"]:
            return refuse("search", args, "search_failed", response["error"], query_id=query_id,
                          http_status=response["http_status"], rate_limit=response["rate_limit"])
        kept, dropped = keep(response["results"])
        record["urls"] = [r["url"] for r in kept if "url" in r]
        trace.emit("research_results", ROLE, {
            "query_id": query_id, "results": kept, "dropped_fields": dropped,
            "rate_limit": response["rate_limit"],
            "est_cost_usd": search_backend.price_per_request_usd})
        return {"query_id": query_id, "results": kept}

    def used(query_id: str) -> int:
        return sum(f["query_id"] == query_id for f in fetches)

    async def fetch(url: str) -> dict[str, Any]:
        args = {"url": url}
        returned_by = [q["query_id"] for q in queries if url in q["urls"]]
        if not returned_by:
            return refuse("fetch", args, "url_not_from_search",
                          "only an address a search returned in this task can be fetched")
        if len(fetches) >= RESEARCH_MAX_FETCHES:
            return refuse("fetch", args, "fetch_budget_exhausted",
                          f"all {RESEARCH_MAX_FETCHES} fetches have been used")
        # Charged to the earliest query that returned it and still has budget (7a.5).
        charged_to = next((q for q in returned_by if used(q) < RESEARCH_MAX_FETCHES_PER_QUERY),
                          None)
        if charged_to is None:
            return refuse("fetch", args, "query_fetch_budget_exhausted",
                          f"{', '.join(returned_by)} already "
                          f"{'has' if len(returned_by) == 1 else 'have'} "
                          f"{RESEARCH_MAX_FETCHES_PER_QUERY} fetches each",
                          returned_by=returned_by)
        fetches.append({"query_id": charged_to, "url": url, "status": None})
        page = await fetch_backend.fetch(url)
        fetches[-1]["status"] = page["status"]
        data, text = page["data"], page["text"]
        raw_file = None
        if data is not None:  # evidence first, then the event that names it; no await between
            raw_file = trace.write_raw(f"{ROLE}-fetch{len(fetches)}", {
                "url": url, "final_url": page["final_url"], "content_type": page["content_type"],
                "bytes_b64": base64.b64encode(data).decode("ascii"), "text": text})
        trace.emit("research_fetch", ROLE, {
            "query_id": charged_to, "charged_to": charged_to, "returned_by": returned_by,
            "url": url, "final_url": page["final_url"],
            "status": page["status"], "http_status": page["http_status"],
            "content_type": page["content_type"],
            "byte_count": None if data is None else len(data),
            "sha256": None if data is None else hashlib.sha256(data).hexdigest(),
            "text_sha256": None if text is None else hashlib.sha256(text.encode()).hexdigest(),
            "truncated": page["truncated"], "error": page["error"],
            "error_class": page["error_class"], "challenge_marker": page["challenge_marker"],
            "raw_file": raw_file})
        if page["status"] == "ok":
            fetched_ok[url] = text
        returned = {"status": page["status"], "url": url, "final_url": page["final_url"],
                    "content_type": page["content_type"],
                    "text": text if page["status"] == "ok" else None}
        if page["status"] == "fetch_challenged":
            returned["note"] = ("the address returned a bot challenge, not the page; "
                                "its text was not read")
        if page["status"] == "fetch_failed":
            returned["error_class"] = page["error_class"]
            if page["error_class"] == "http_status":
                returned["http_status"] = page["http_status"]
        return returned

    def state() -> dict[str, Any]:
        return copy.deepcopy({"queries": queries, "fetches": fetches, "fetched_ok": fetched_ok})

    return [SEARCH_TOOL, FETCH_TOOL], {"search": search, "fetch": fetch}, state


STAGES = ("pre_panel", "intervention")


class _Staged:
    """The trace as a non-pre-panel research() sees it (7c): every event emitted through it, its
    own and call_model's, gains `"stage"`. Everything else (raw files, the run id) passes
    through."""

    def __init__(self, trace, stage: str):
        self._trace, self._stage = trace, stage

    def emit(self, type: str, role: str, payload: dict[str, Any] | None = None, **kwargs):
        return self._trace.emit(type, role, {**(payload or {}), "stage": self._stage}, **kwargs)

    def __getattr__(self, name: str):
        return getattr(self._trace, name)


def load_prompt() -> tuple[str, str]:
    """(the prompt's text, decoded as Path.read_text decodes it; the SHA-256 of the bytes read)."""
    data = PROMPT.read_bytes()
    return (data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n"),
            hashlib.sha256(data).hexdigest())


def compose(research_input: ResearchInput, today: str,
            prompt: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    """(instructions, input items): the prompt, then one message: the date, the question as context,
    the gaps. today (P10-J): YYYY-MM-DD, given and never read from a clock here. prompt (S1): the
    text research() read and hashed; read here only when not given."""
    gaps = "\n".join(f"{g.gap_id}: {g.text}" for g in research_input.gaps)
    message = (f"Today's date: {today}\n\n"
               f"The question (context only; do not research it):\n"
               f"{research_input.canonical_question}\n\nThe gaps:\n{gaps}")
    return (prompt if prompt is not None else load_prompt()[0]), [{"role": "user", "content": message}]


def parse_output(message_texts: list[str]) -> ResearcherOutput:
    """H4: exactly one message item must validate."""
    valid = []
    for text in message_texts:
        try:
            valid.append(ResearcherOutput.model_validate_json(text))
        except ValidationError:
            pass
    if len(valid) != 1:
        raise ResearchFailed(["unparseable"], {
            "detail": f"{len(valid)} of {len(message_texts)} message item(s) validated; "
                      "exactly 1 required", "message_texts": message_texts})
    return valid[0]


async def research(research_input: ResearchInput, trace, search_backend,
                   fetch_backend, source_run_id: str | None = None,
                   stage: str = "pre_panel") -> FactPack:
    """source_run_id: the run whose triage supplied the gaps, when there is one (7a stage 2).
    stage (7c): "pre_panel", or "intervention", whose every event carries the stage."""
    if stage not in STAGES:
        raise ValueError(f"unknown research stage {stage!r}; stages: {', '.join(STAGES)}")
    if stage != "pre_panel":
        trace = _Staged(trace, stage)
    today = trace.started_at.date().isoformat()  # the UTC date the run began, in both stages
    prompt, prompt_sha = load_prompt()  # S1: read once; this call's instructions are these bytes
    trace.emit("research_input", ROLE, {"input": research_input.model_dump(), "today": today,
                                        "machine_label": os.environ.get("MACHINE_LABEL") or None,
                                        "source_run_id": source_run_id,
                                        "prompt_file": PROMPT.relative_to(ROOT).as_posix(),
                                        "prompt_sha256": prompt_sha})
    terms = load_terms(terms_path())
    if not terms and getattr(search_backend, "name", None) == "exa":
        failure = ResearchFailed(["identity_terms_missing"],
                                 "no identity terms file: a live Researcher does not start")
        trace.emit("research_invalid", ROLE, {"reasons": failure.reasons,
                                              "detail": failure.detail})
        raise failure
    tools, handlers, state = bind_research(research_input, trace, search_backend, fetch_backend,
                                           identity_terms=terms)
    instructions, items = compose(research_input, today, prompt=prompt)
    result = await call_model(role=ROLE, instructions=instructions, input_items=items,
                              tools=tools, handlers=handlers, trace=trace,
                              max_round_trips=RESEARCH_MAX_ROUND_TRIPS, text_format=TEXT_FORMAT)
    try:
        if result.stop_reason != "answered":
            raise ResearchFailed([result.stop_reason], {"message_texts": result.message_texts})
        output = parse_output(result.message_texts)
        faults = settle(output, research_input).faults
        pack = verify(output, research_input, state()["fetched_ok"])
    except ResearchFailed as failure:
        trace.emit("research_invalid", ROLE, {"reasons": failure.reasons,
                                              "detail": failure.detail})
        raise
    if faults:
        trace.emit("research_faults", ROLE, {"faults": faults})
    trace.emit("fact_pack", ROLE, {"pack": pack.model_dump()})
    view = choir_view(pack)
    trace.emit("fact_pack_choir_view", ROLE, {
        "text": view, "sha256": hashlib.sha256(view.encode("utf-8")).hexdigest()})
    return pack
