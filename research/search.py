"""Search backends (7a): one method, `await backend.search(query) -> dict`.

    ExaSearch      live HTTP to Exa's /search. Links only: page contents are never requested.
    StubSearch     answers from fixture responses (no network)
    ReplaySearch   answers from a finished run folder's events, so a run can be re-run identically

Every backend returns the same shape:

    {"http_status": int | None, "results": [ {…as the backend gave them…}, … ],
     "rate_limit": {header: value}, "request": {…what was sent, never its headers…},
     "error": str | None}

The handler (research.researcher) keeps only rank, url, title, publishedDate and score from each
result, and records which other fields it dropped. The API key is read from the environment at
call time, sent in the header, and never returned: `request` is built without headers.
"""

import json
import os
from pathlib import Path
from typing import Any, Mapping

import httpx2
from dotenv import load_dotenv

from core.config import (EXA_NUM_RESULTS, EXA_PRICE_PER_REQUEST_USD, EXA_SEARCH_TYPE,
                         EXA_SEARCH_URL, RESEARCH_FETCH_TIMEOUT_S)

USER_AGENT = "agent-choir-research/0.1 (personal research tool)"
RATE_LIMIT_PREFIXES = ("x-ratelimit", "ratelimit", "retry-after")


def exa_body(query: str) -> dict[str, Any]:
    """The request body. No `contents` key: Exa returns links, not page text."""
    return {"query": query, "type": EXA_SEARCH_TYPE, "numResults": EXA_NUM_RESULTS}


def _rate_limit(headers: Mapping[str, str]) -> dict[str, str]:
    return {k.lower(): v for k, v in headers.items() if k.lower().startswith(RATE_LIMIT_PREFIXES)}


class ExaSearch:
    name = "exa"
    price_per_request_usd = EXA_PRICE_PER_REQUEST_USD

    def __init__(self, url: str = EXA_SEARCH_URL, timeout_s: float = RESEARCH_FETCH_TIMEOUT_S):
        self.url = url  # the probe points this at a stand-in on 127.0.0.1
        self.timeout_s = timeout_s

    async def search(self, query: str) -> dict[str, Any]:
        body = exa_body(query)
        load_dotenv()  # does not override a variable already set in the environment
        key = os.environ.get("EXA_API_KEY")
        sent = {"backend": self.name, "url": self.url, "body": body,
                "headers": {"x-api-key": key, "content-type": "application/json",
                            "user-agent": USER_AGENT}}
        request = {k: v for k, v in sent.items() if k != "headers"}  # the key never leaves here
        if not key:
            return {"http_status": None, "results": [], "rate_limit": {}, "request": request,
                    "error": "EXA_API_KEY is not set; no request was sent"}
        try:
            # trust_env (the default): the same proxy and TLS behaviour as the OpenAI client.
            async with httpx2.AsyncClient(timeout=self.timeout_s) as client:
                response = await client.post(self.url, json=sent["body"], headers=sent["headers"])
        except httpx2.HTTPError as error:
            return {"http_status": None, "results": [], "rate_limit": {}, "request": request,
                    "error": f"search failed: {type(error).__name__}"}
        limits = _rate_limit(response.headers)
        if response.status_code != 200:
            return {"http_status": response.status_code, "results": [], "rate_limit": limits,
                    "request": request,
                    "error": f"search failed: HTTP {response.status_code}"}
        try:
            results = response.json().get("results") or []
        except (ValueError, AttributeError):
            return {"http_status": 200, "results": [], "rate_limit": limits, "request": request,
                    "error": "search failed: the response was not JSON"}
        return {"http_status": 200, "results": results, "rate_limit": limits, "request": request,
                "error": None}


class StubSearch:
    """Fixture responses by query. An unknown query returns no results."""

    name = "stub"
    price_per_request_usd = 0.0

    def __init__(self, responses: Mapping[str, Mapping[str, Any]]):
        self.responses = responses

    async def search(self, query: str) -> dict[str, Any]:
        found = self.responses.get(query, {"results": []})
        return {"http_status": 200, "results": list(found.get("results", [])), "rate_limit": {},
                "request": {"backend": self.name, "body": exa_body(query)}, "error": None}


class ReplaySearch:
    """The results a recorded run got, query by query, in the order it asked them."""

    name = "replay"
    price_per_request_usd = 0.0

    def __init__(self, run_dir: Path):
        events = [json.loads(line) for line in
                  (Path(run_dir) / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        queries = {e["payload"]["query_id"]: e["payload"]["query"] for e in events
                   if e["type"] == "research_query"}
        self.recorded: dict[str, list[dict[str, Any]]] = {}
        for e in events:
            p = e["payload"]
            if e["type"] == "research_results":
                answer = {"http_status": 200, "results": p["results"],
                          "rate_limit": p["rate_limit"], "error": None}
            elif e["type"] == "research_refused" and p.get("query_id") in queries:
                answer = {"http_status": p.get("http_status"), "results": [],
                          "rate_limit": p.get("rate_limit") or {}, "error": p["detail"]}
            else:
                continue
            self.recorded.setdefault(queries[p["query_id"]], []).append(
                {**answer, "request": {"backend": self.name, "replays": p["query_id"]}})

    async def search(self, query: str) -> dict[str, Any]:
        queue = self.recorded.get(query)
        if not queue:
            return {"http_status": None, "results": [], "rate_limit": {},
                    "request": {"backend": self.name}, "error": "not in the recorded run"}
        return queue.pop(0)
