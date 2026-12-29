"""Exercise the Researcher (7a) offline: every guard, both local servers, a scripted run, replay.

    python -m scripts.researcher_probe --offline      # the only mode in 7a

No call reaches OpenAI, Exa or any outside host. Two local servers on 127.0.0.1 stand in for the
outside world: an Exa stand-in (POST /search, fixture JSON, and 401/402/429 on cue) and a page
server (HTML, plain text, a hand-made PDF, and every failure a fetch can meet). call_model is
replaced by a scripted fake that issues tool calls in order through the real handlers, then
returns a fixed ResearcherOutput. Fixtures: scripts/fixtures/research/ (synthetic).

One traced run per section; expect/got lines; a non-zero exit on any failure.
    1 handlers, guard by guard     2 fetch, against the page server     3 verify()
    4 scripted end-to-end          5 replay (servers stopped)           6 key never in the trace
    7 the Choir view               8 isolation (imports)
"""

import argparse
import ast
import asyncio
import hashlib
import json
import os
import sys
import threading
import time
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# --offline sets this before any search: the stand-in must receive the marker, never a real key.
MARKER = "probe-key-MARKER-7a-not-a-real-key"

import research.researcher as researcher  # noqa: E402
from core.config import RESEARCH_PAGE_TEXT_MAX_CHARS, RESEARCH_FETCH_MAX_BYTES  # noqa: E402
from core.llm import LLMResult  # noqa: E402
from core.runner import relay  # noqa: E402
from core.trace import TRACES_DIR  # noqa: E402
from scripts import offline_traces  # noqa: E402
from scripts.offline_traces import run_folder  # noqa: E402
from research.factpack import (ResearchFailed, ResearcherOutput, ResearchInput, choir_view,  # noqa: E402
                               normalise, numbers, verify)
from research.fetch import LiveFetch, ReplayFetch, StubFetch, error_class, to_text  # noqa: E402
from research.search import ExaSearch, ReplaySearch, StubSearch  # noqa: E402
import httpx2  # noqa: E402
import socket  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "scripts" / "fixtures" / "research"
PAGES = FIXTURES / "pages"
EXA = json.loads((FIXTURES / "exa_responses.json").read_text(encoding="utf-8"))

Q_FERRY = "Wrenmouth ferry passenger numbers 2025"
Q_COST = "ferry terminal construction cost comparison"
Q_POP = "Wrenmouth population projection 2035"
HARBOUR = "/wrenmouth-harbour.test/annual-statement-2025.html"
SURVEY = "/brackley-transport.test/coastal-survey-2025.pdf"
GAZETTE = "/wrenmouth-gazette.test/ferry-numbers.txt"
COSTS = "/harbour-engineering.test/terminal-costs-2024.html"
POPULATION = "/wrenmouth-council.test/population.html"
PDF_SENTENCE = ("The survey estimates that about 1,050,000 passengers used the Wrenmouth ferry "
                "in 2025.")

INPUT = ResearchInput(
    canonical_question="Should the town of Wrenmouth build a second ferry terminal?",
    gaps=[{"gap_id": "G1", "text": "How many passengers the Wrenmouth ferry carried in 2025"},
          {"gap_id": "G2", "text": "The construction cost of a comparable ferry terminal"},
          {"gap_id": "G3", "text": "The projected population of Wrenmouth in 2035"}])

FAILURES: list[str] = []


def check(label: str, expect, got) -> None:
    ok = expect == got
    print(f"  {'ok  ' if ok else 'FAIL'} {label}\n         expect {expect!r}\n         got    {got!r}"
          if not ok else f"  ok   {label}: {got!r}"[:220])
    if not ok:
        FAILURES.append(label)


# ---- the two local servers ------------------------------------------------------------------

class Servers:
    """The Exa stand-in and the page server, each on 127.0.0.1 on a free port."""

    def __init__(self):
        self.received_keys: list[str | None] = []
        self.hits = 0
        self.exa = self._serve(self._exa_handler())
        self.pages = self._serve(self._page_handler())
        self.exa_url = f"http://127.0.0.1:{self.exa.server_port}/search"
        self.base = f"http://127.0.0.1:{self.pages.server_port}"

    @staticmethod
    def _serve(handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def stop(self):
        for server in (self.exa, self.pages):
            server.shutdown()
            server.server_close()

    def _exa_handler(self):
        outer = self

        class Exa(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                outer.hits += 1
                outer.received_keys.append(self.headers.get("x-api-key"))
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                query = body.get("query", "")
                if query.startswith("status-"):
                    code = int(query.split("-")[1])
                    self.send_response(code)
                    self.send_header("content-type", "application/json")
                    if code == 429:
                        self.send_header("x-ratelimit-remaining", "0")
                        self.send_header("retry-after", "1")
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": f"stand-in {code}"}).encode())
                    return
                found = EXA.get(query, {"results": []})
                data = json.dumps(found).replace("{PAGES}", outer.base).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("x-ratelimit-limit", "10")
                self.send_header("x-ratelimit-remaining", "9")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Exa

    def _page_handler(self):
        outer = self
        types = {".html": "text/html; charset=utf-8", ".txt": "text/plain; charset=utf-8",
                 ".pdf": "application/pdf"}

        class Pages(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, code, kind, data, length=True):
                self.send_response(code)
                if kind:
                    self.send_header("content-type", kind)
                if length:
                    self.send_header("content-length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):
                outer.hits += 1
                path = self.path
                if path.startswith("/status/"):
                    return self.send(int(path.rsplit("/", 1)[1]), "text/html", b"<p>no</p>")
                if path.startswith("/redirect/"):
                    n = int(path.rsplit("/", 1)[1])
                    self.send_response(302)
                    self.send_header("location", f"/redirect/{n - 1}" if n > 1 else HARBOUR)
                    self.send_header("content-length", "0")
                    return self.end_headers()
                if path == "/slow":
                    time.sleep(3)
                    return self.send(200, "text/html", b"<p>late</p>")
                if path == "/image.png":
                    return self.send(200, "image/png", b"\x89PNG\r\n\x1a\n" + b"\0" * 400)
                if path == "/huge":  # no content-length: the cap must hold while streaming
                    return self.send(200, "text/plain", b"a" * (RESEARCH_FETCH_MAX_BYTES + 1),
                                     length=False)
                if path == "/huge-declared":
                    return self.send(200, "text/plain", b"a" * (RESEARCH_FETCH_MAX_BYTES + 1))
                if path == "/long-captcha.html":  # a real article that mentions captchas
                    para = ("<p>The Wrenmouth Archive studied how a captcha affects older readers "
                            "who use the library's online catalogue from home each week.</p>\n")
                    return self.send(200, "text/html", (para * 120).encode())
                if path == "/long.txt":
                    line = b"Synthetic filler line for the truncation test, written for the probe.\n"
                    return self.send(200, "text/plain", line * 2000)
                name = path.rsplit("/", 1)[-1]
                file = PAGES / name
                if file.is_file():
                    return self.send(200, types[file.suffix], file.read_bytes())
                return self.send(404, "text/html", b"<p>not found</p>")

        return Pages


def page_bytes(path: str) -> bytes:
    return (PAGES / path.rsplit("/", 1)[-1]).read_bytes()


def events_of(run_id: str) -> list[dict]:
    return [json.loads(x) for x in
            (run_folder(run_id) / "events.jsonl").read_text(encoding="utf-8").splitlines()]


async def traced(label: str, body) -> tuple[str | None, object]:
    """One traced run per section. Returns (run_id, the body's return value)."""
    print(f"\n######## {label}")
    holder, run_id = {}, None

    async def wrapped(trace):
        holder["value"] = await body(trace)
        return {"section": label}

    try:
        async for event in relay(wrapped, f"researcher probe (7a): {label}", render=lambda e: e):
            run_id = event.run_id
            if event.type == "run_failed":
                FAILURES.append(f"{label}: run_failed {event.payload['error']}")
                print(f"  FAIL run_failed: {event.payload['error']}")
    except Exception as error:  # the run failed; it is in the trace
        print(f"  FAIL {label}: {error!r}")
        FAILURES.append(label)
    print(f"  trace: {run_id}")
    return run_id, holder.get("value")


# ---- section 1: handlers, guard by guard ----------------------------------------------------

async def section1(servers: Servers):
    async def body(trace):
        urls = {servers.base + p for p in (HARBOUR, SURVEY, GAZETTE, COSTS, POPULATION)}
        stub = StubFetch({u: ("text/html", page_bytes(HARBOUR)) for u in urls})
        _, h, state = researcher.bind_research(INPUT, trace, ExaSearch(servers.exa_url), stub)
        r = await h["search"](gap_id="G9", query=Q_FERRY)
        check("unknown gap_id refused", "unknown_gap", r.get("refused"))
        check("unknown gap_id spends no budget", 0, len(state()["queries"]))
        r = await h["search"](gap_id="G2", query=Q_COST)
        check("content-field search answered", "Q1", r.get("query_id"))
        kept_keys = sorted({k for x in r["results"] for k in x})
        check("kept fields only", ["publishedDate", "rank", "score", "title", "url"], kept_keys)
        await h["search"](gap_id="G1", query=Q_FERRY)
        await h["search"](gap_id="G3", query=Q_POP)
        r = await h["search"](gap_id="G1", query="a fourth search")
        check("4th search refused", "query_budget_exhausted", r.get("refused"))
        r = await h["fetch"](url="http://not-returned.test/page")
        check("fetch of a URL no search returned refused", "url_not_from_search", r.get("refused"))
        r = await h["fetch"](url=servers.base + HARBOUR.replace(".html", ".htm"))
        check("near-miss URL refused (exact match)", "url_not_from_search", r.get("refused"))
        for p in (HARBOUR, SURVEY):  # both Q2's (the first query to return them)
            r = await h["fetch"](url=servers.base + p)
            check(f"fetch {p.rsplit('/', 1)[-1]} on Q2", "ok", r.get("status"))
        r = await h["fetch"](url=servers.base + GAZETTE)  # returned by Q1 first: charged to Q1
        check("URL returned by two queries charged to the first", "Q1",
              state()["fetches"][-1]["query_id"])
        r = await h["fetch"](url=servers.base + COSTS)
        r = await h["fetch"](url=servers.base + SURVEY)
        check("3rd fetch on one query (Q2) refused", "query_fetch_budget_exhausted", r.get("refused"))
        await h["fetch"](url=servers.base + POPULATION)
        await h["fetch"](url=servers.base + POPULATION)
        check("fetches so far", 6, len(state()["fetches"]))
        r = await h["fetch"](url=servers.base + HARBOUR)
        check("7th fetch overall refused", "fetch_budget_exhausted", r.get("refused"))

        # HTTP errors from the stand-in: a refusal the model can read, the status in the trace.
        _, h2, _ = researcher.bind_research(
            ResearchInput(canonical_question="x", gaps=[{"gap_id": "G1", "text": "y"}]),
            trace, ExaSearch(servers.exa_url), stub)
        for code in (401, 402, 429):
            r = await h2["search"](gap_id="G1", query=f"status-{code}")
            check(f"HTTP {code} becomes a readable refusal", "search_failed", r.get("refused"))
        return trace.run_id

    run_id, _ = await traced("1 handlers, guard by guard", body)
    events = events_of(run_id)
    results = [e["payload"] for e in events if e["type"] == "research_results"]
    check("dropped fields named in the event",
          ["highlightScores", "highlights", "id", "summary", "text"], results[0]["dropped_fields"])
    check("no content field text anywhere in events.jsonl", False,
          "CONTENT-FIELD-MUST-BE-DROPPED" in (run_folder(run_id) / "events.jsonl").read_text())
    check("rate-limit headers recorded", {"x-ratelimit-limit": "10", "x-ratelimit-remaining": "9"},
          results[0]["rate_limit"])
    refused = [e["payload"] for e in events if e["type"] == "research_refused"
               and e["payload"]["reason"] == "search_failed"]
    check("HTTP statuses in the trace", [401, 402, 429], [p["http_status"] for p in refused])
    check("429 rate-limit headers recorded", {"x-ratelimit-remaining": "0", "retry-after": "1"},
          refused[-1]["rate_limit"])
    reasons = [e["payload"]["reason"] for e in events if e["type"] == "research_refused"]
    check("every refusal emitted research_refused",
          ["unknown_gap", "query_budget_exhausted", "url_not_from_search", "url_not_from_search",
           "query_fetch_budget_exhausted", "fetch_budget_exhausted", "search_failed",
           "search_failed", "search_failed"], reasons)


# ---- section 2: fetch, against the page server ----------------------------------------------

async def section2(servers: Servers):
    async def body(trace):
        live, b = LiveFetch(), servers.base
        cases = [(HARBOUR, "ok"), (GAZETTE, "ok"), (SURVEY, "ok"), (POPULATION, "fetch_empty"),
                 ("/status/401", "fetch_blocked"), ("/status/403", "fetch_blocked"),
                 ("/status/451", "fetch_blocked"), ("/status/404", "fetch_failed"),
                 ("/status/500", "fetch_failed"), ("/image.png", "fetch_unsupported"),
                 ("/huge", "fetch_too_large"), ("/huge-declared", "fetch_too_large"),
                 ("/redirect/3", "ok"), ("/redirect/6", "fetch_failed")]
        got = {}
        for path, want in cases:
            r = await live.fetch(b + path)
            got[path] = r
            check(f"{path} → {want}", want, r["status"])
        r = await LiveFetch(timeout_s=1).fetch(b + "/slow")
        check("/slow past the timeout → fetch_failed", ("fetch_failed", "ReadTimeout"),
              (r["status"], r["error"]))
        closed = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        port = closed.server_port
        closed.server_close()
        r = await live.fetch(f"http://127.0.0.1:{port}/")
        check("connection refused → fetch_failed", ("fetch_failed", "ConnectError"),
              (r["status"], r["error"]))
        check("connection refused: error_class", "connection_refused", r["error_class"])
        for path, want in [("/status/404", ("http_status", 404)), ("/status/500", ("http_status", 500)),
                           ("/redirect/6", ("other", None))]:
            check(f"{path}: error_class", want,
                  (got[path]["error_class"], got[path]["http_status"]))
        check("ok and blocked carry no error_class", [None, None],
              [got[HARBOUR]["error_class"], got["/status/403"]["error_class"]])
        slow = await LiveFetch(timeout_s=1).fetch(b + "/slow")
        check("/slow: error_class", "read_timeout", slow["error_class"])
        # No local way to produce these two without leaving 127.0.0.1: the classifier, on the
        # exceptions httpx2 raises for them.
        dns = httpx2.ConnectError("[Errno 8] nodename nor servname provided")
        dns.__cause__ = socket.gaierror(8, "nodename nor servname provided")
        check("classifier: DNS failure → dns", "dns", error_class(dns))
        check("classifier: ConnectTimeout → connect_timeout", "connect_timeout",
              error_class(httpx2.ConnectTimeout("timed out")))
        # Through the handler: the event and the tool result both carry it.
        search = StubSearch({"q": {"results": [{"url": b + "/status/404"}]}})
        _, h, _ = researcher.bind_research(INPUT, trace, search, live)
        await h["search"](gap_id="G1", query="q")
        result = await h["fetch"](url=b + "/status/404")
        check("tool result carries error_class and code",
              ("fetch_failed", "http_status", 404),
              (result["status"], result.get("error_class"), result.get("http_status")))
        event = [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()
                 if '"research_fetch"' in x][-1]["payload"]
        check("research_fetch event carries error_class", ("http_status", 404),
              (event["error_class"], event["http_status"]))
        check("redirect chain: final URL recorded", b + HARBOUR, got["/redirect/3"]["final_url"])
        html = got[HARBOUR]["text"]
        check("HTML: no script/style/noscript/template text", [],
              [m for m in ("SCRIPT-MUST", "STYLE-MUST", "NOSCRIPT-MUST", "TEMPLATE-MUST")
               if m in html])
        check("HTML: visible text kept", True, "1,200,000 passengers" in html)
        check("PDF yields its known sentence", True,
              PDF_SENTENCE in normalise(got[SURVEY]["text"]))
        again = await live.fetch(b + HARBOUR)
        sha = lambda d: hashlib.sha256(d).hexdigest()  # noqa: E731
        check("same page twice: same bytes hash",
              sha(got[HARBOUR]["data"]), sha(again["data"]))
        check("same page twice: same text hash",
              sha(got[HARBOUR]["text"].encode()), sha(again["text"].encode()))
        for path in (HARBOUR, SURVEY):
            data = page_bytes(path)
            kind = "application/pdf" if path.endswith(".pdf") else "text/html"
            check(f"same bytes → same text ({path.rsplit('.', 1)[1]})",
                  to_text(kind, data), to_text(kind, data))
        r = await live.fetch(b + "/long.txt")
        marker = f"[… page text cut at {RESEARCH_PAGE_TEXT_MAX_CHARS} characters]"
        check("truncation: flag and marker line",
              (True, True), (r["truncated"], r["text"].endswith("\n" + marker)))
        check("truncation: cut at the cap", RESEARCH_PAGE_TEXT_MAX_CHARS,
              len(r["text"]) - len(marker) - 1)
        return trace.run_id

    await traced("2 fetch, against the page server", body)


# ---- section 3: verify() on hand-written outputs --------------------------------------------

V_URL_A, V_URL_B = "https://wrenmouth-harbour.test/a", "https://brackley-transport.test/b"
V_URL_C = "https://long-page.test/c"
V_PAGES = {V_URL_A: to_text("text/html", page_bytes(HARBOUR)),
           V_URL_B: to_text("application/pdf", page_bytes(SURVEY)),
           V_URL_C: " ".join(["filler"] * 80)}
V_INPUT = ResearchInput(canonical_question="Q?", gaps=[{"gap_id": "G1", "text": "passengers"},
                                                       {"gap_id": "G2", "text": "cost"}])
F1 = {"id": "F1", "claim": "The Wrenmouth ferry carried 1,200,000 passengers in 2025.",
      "url": V_URL_A,
      "extract": "In 2025 the Wrenmouth ferry carried 1,200,000 passengers, an increase of 12% "
                 "on the previous year",
      "source_type": 1, "tier_reason": "The operator's own statement.", "date": "2026-03-14",
      "corroborated_by": [], "contestation": None}
F2 = {"id": "F2", "claim": "A survey estimates about 1,050,000 passengers in 2025.",
      "url": V_URL_B,
      "extract": "The survey estimates that about 1,050,000 passengers used the Wrenmouth ferry "
                 "in 2025.",
      "source_type": 2, "tier_reason": "A regional transport board.", "date": None,
      "corroborated_by": [], "contestation": "F1, on the 2025 total: 1,050,000 against 1,200,000"}


def out(*gaps) -> ResearcherOutput:
    return ResearcherOutput.model_validate({"gaps": list(gaps)})


def g(gap_id, status, *claims):
    return {"gap_id": gap_id, "status": status, "claims": list(claims)}


BASE = (g("G1", "found", F1, F2), g("G2", "searched_not_found"))


def reasons_for(claim_changes: dict, gap2=BASE[1]) -> list[str]:
    pack = verify(out(g("G1", "found", {**F1, **claim_changes}, F2), gap2), V_INPUT, V_PAGES)
    changed = claim_changes.get("id", "F1")  # the claim under test; F2 may fail on its own
    return next((r.reasons for r in pack.gaps[0].rejected if r.claim.id == changed), [])


PLACEHOLDER_TERM = "zqxresearcherprobeterm"


class placeholder_terms:
    """8b (§5): research() reads the identity-terms file, and a live-named backend (exa) refuses
    to start without one. The probe never reads the owner's real file: around each research()
    call it points AGENT_CHOIR_IDENTITY_TERMS at a temporary file with one placeholder term, and
    restores whatever was there after (set or unset)."""

    def __enter__(self):
        import tempfile
        self.dir = tempfile.TemporaryDirectory()
        path = Path(self.dir.name) / "identity-terms.txt"
        path.write_text(f"# probe only\n{PLACEHOLDER_TERM}\n", encoding="utf-8")
        self.saved = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
        os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(path)
        return path

    def __exit__(self, *exc):
        if self.saved is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = self.saved
        self.dir.cleanup()


def _since(trace, seen: int) -> list[dict]:
    return [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()[seen:]]


async def settled_via_research(trace, output: ResearcherOutput):
    """Run research() with a model that returns `output`: ([(status, accepted ids, [(id, reasons)]) per
    gap], the faults its event names or None without one, the reasons it failed for or None)."""
    real = researcher.call_model
    researcher.call_model = scripted_model([], output.model_dump(exclude={"schema_version"}))
    stub = StubFetch({})
    seen = len((trace.dir / "events.jsonl").read_text().splitlines())
    real_bind = researcher.bind_research

    def opened(*args, **kwargs):  # as if the pages the claims quote had been read
        tools, handlers, state = real_bind(*args, **kwargs)
        return tools, handlers, lambda: {**state(), "fetched_ok": dict(V_PAGES)}
    researcher.bind_research = opened
    try:
        with placeholder_terms():  # 8b (§5): never the owner's real terms file
            await researcher.research(V_INPUT, trace, StubSearch({}), stub)
        why = None
    except ResearchFailed as failure:
        why = failure.reasons
    finally:
        researcher.call_model, researcher.bind_research = real, real_bind
    events = _since(trace, seen)
    pack = next((e["payload"]["pack"] for e in events if e["type"] == "fact_pack"), {"gaps": []})
    faults = [[f["fault"] for f in e["payload"]["faults"]] for e in events if e["type"] == "research_faults"]
    return ([(x["status"], [c["id"] for c in x["accepted"]],
              [(r["claim"]["id"], r["reasons"]) for r in x["rejected"]]) for x in pack["gaps"]],
            faults[0] if faults else None, why)


async def raised_via_research(trace, reply):
    """What research() raises when its model call gives `reply`, or raises it."""
    async def fake(**_):
        if isinstance(reply, Exception):
            raise reply
        return reply
    real, researcher.call_model = researcher.call_model, fake
    try:
        with placeholder_terms():
            await researcher.research(V_INPUT, trace, StubSearch({}), StubFetch({}))
        return "nothing", None
    except Exception as error:  # noqa: BLE001 — whatever it is, it is what is checked
        return type(error).__name__, getattr(error, "reasons", None)
    finally:
        researcher.call_model = real


async def section3():
    async def body(trace):
        pack = verify(out(*BASE), V_INPUT, V_PAGES)
        check("passing pack: G1 accepts F1, F2; nothing rejected",
              (["F1", "F2"], 0, "searched_not_found"),
              ([c.id for c in pack.gaps[0].accepted], len(pack.gaps[0].rejected), pack.gaps[1].status))
        check("url_not_fetched_ok", ["url_not_fetched_ok"],
              reasons_for({"url": "https://elsewhere.test/c"}))
        check("extract_not_verbatim", ["extract_not_verbatim"],
              reasons_for({"extract": F1["extract"].replace("carried", "moved")}))
        check("extract_not_verbatim is case-sensitive", ["extract_not_verbatim"],
              reasons_for({"extract": F1["extract"].replace("In 2025", "in 2025")}))
        check("curly quote and dash normalised: verbatim passes", [],
              reasons_for({"claim": "The board approved a review of terminal capacity.",
                           "extract": "The authority's board approved a review of terminal "
                                      "capacity in March 2025 - the first such review"}))
        check("extract_length (7 words)", ["extract_length"],
              reasons_for({"claim": "The authority publishes a statement.",
                           "extract": "The Wrenmouth Harbour Authority publishes this statement"}))
        check("extract_length (61 words, verbatim on its page)", ["extract_length"],
              reasons_for({"claim": "A long passage.", "url": V_URL_C,
                           "extract": " ".join(V_PAGES[V_URL_C].split()[:61])}))
        check("extract_length (60 words) passes", [],
              reasons_for({"claim": "A long passage.", "url": V_URL_C,
                           "extract": " ".join(V_PAGES[V_URL_C].split()[:60])}))
        check("number_not_in_extract", ["number_not_in_extract"],
              reasons_for({"claim": "The ferry carried 1,300,000 passengers in 2025."}))
        check("1,200 matches 1200 (numbers)", numbers("1200"), numbers("1,200"))
        check("1,200,000 in the extract matches 1200000 in the claim", [],
              reasons_for({"claim": "The ferry carried 1200000 passengers in 2025."}))
        check("12% does not match 0.12", ["number_not_in_extract"],
              reasons_for({"claim": "Passengers rose by 0.12 on the previous year."}))
        check("12% in a claim does not match a bare 12 in the extract", ["number_not_in_extract"],
              reasons_for({"claim": "12% of the berths are on the east quay.",
                           "extract": "The harbour operates 12 berths along the east quay and "
                                      "the west quay combined."}))
        check("bad_reference (corroborated_by)", ["bad_reference"],
              reasons_for({"corroborated_by": ["F9"]}))
        check("bad_reference (contestation)", ["bad_reference"],
              reasons_for({"contestation": "F7 disagrees on the total"}))
        check("contestation_number", ["contestation_number"],
              reasons_for({"contestation": "F2 gives 990,000 for 2025"}))
        # P10-J: a fault in the form is settled towards giving less, named, and never ends the chat.
        f3, f4 = {**F2, "id": "F3", "contestation": None}, {**F1, "id": "F4"}
        plain = {**F2, "contestation": None}
        none = ("searched_not_found", [], [])
        for label, gaps, want, faults in [
                ("claims under an unfound gap", (BASE[0], g("G2", "searched_not_found", f3)),
                 [("found", ["F1", "F2"], []),
                  ("searched_not_found", [], [("F3", ["claim_on_unfound_gap"])])], ["claims_on_unfound_gap"]),
                ("found with no claims", (BASE[0], g("G2", "found")),
                 [("found", ["F1", "F2"], []), none], ["found_without_claims"]),
                ("a gap left out", (BASE[0],),
                 [("found", ["F1", "F2"], []), ("not_searched", [], [])], ["gap_left_out"]),
                ("a gap not asked for", (*BASE, g("G9", "found", f3)),
                 [("found", ["F1", "F2"], []), none], ["gap_not_asked_for"]),
                ("a gap given twice", (g("G1", "found", F1), g("G1", "found", plain), BASE[1]),
                 [("claims_rejected", [], [("F1", ["duplicated"]), ("F2", ["duplicated"])]), none],
                 ["gap_given_twice"]),
                ("an empty gap given twice", (*BASE, g("G2", "not_searched")),
                 [("found", ["F1", "F2"], []), none], ["gap_given_twice"]),
                ("a claim id used twice", (g("G1", "found", F1, {**plain, "id": "F1"}, f3), BASE[1]),
                 [("found", ["F3"], [("F1", ["duplicated"]), ("F1", ["duplicated"])]), none],
                 ["claim_id_used_twice"]),
                ("more claims than allowed", (g("G1", "found", F1, plain, f3, f4), BASE[1]),
                 [("found", ["F1", "F2", "F3"], [("F4", ["over_the_limit"])]), none], ["over_the_limit"])]:
            got = await settled_via_research(trace, out(*gaps))
            check(f"settled through research(): {label}", (want, faults, None), got)
        lone = verify(out(g("G1", "found", {**plain, "corroborated_by": ["F1"]}),
                          g("G2", "searched_not_found", F1)), V_INPUT, V_PAGES)
        check("a claim rejected for its form supports no other", (["F2"], [], ["F1: rejected (corroborated_by)"]),
              ([c.id for c in lone.gaps[0].accepted], lone.gaps[0].accepted[0].corroborated_by,
               lone.gaps[0].accepted[0].references_dropped))
        check("no fault: no research_faults event, the pack as verify() makes it",
              ([("found", ["F1", "F2"], []), none], None, None), await settled_via_research(trace, out(*BASE)))
        from host.intervention import check_namespace, renumber  # the same holds for facts added mid-debate
        twice, mapping, _ = renumber(verify(out(g("G1", "found", F1, {**plain, "id": "F1"}, f3), BASE[1]),
                                            V_INPUT, V_PAGES), 5)
        check_namespace(twice, mapping, ["F1"])
        check("an id used twice is renumbered once", {"F3": "F6", "F1": "F7"}, mapping)
        for label, reply, want in (
                ("a reply that cannot be read", LLMResult(
                    text="no", stop_reason="answered", round_trips=1, input_tokens=0, cached_input_tokens=0,
                    cache_write_tokens=0, output_tokens=0, reasoning_tokens=0, cost_usd=0.0,
                    message_texts=["no"]), ("ResearchFailed", ["unparseable"])),
                ("a model call that stops short", LLMResult(
                    text="", stop_reason="round_trip_cap_reached", round_trips=1, input_tokens=0,
                    cached_input_tokens=0, cache_write_tokens=0, output_tokens=0, reasoning_tokens=0,
                    cost_usd=0.0, message_texts=[]), ("ResearchFailed", ["round_trip_cap_reached"])),
                ("a model call that fails", RuntimeError("the call"), ("RuntimeError", None))):
            check(f"still ends the chat: {label}", want, await raised_via_research(trace, reply))
        bad = verify(out(g("G1", "found", {**F1, "url": "https://elsewhere.test/c"},
                           {**F2, "extract": F2["extract"] + " extra"}), BASE[1]),
                     V_INPUT, V_PAGES)
        check("all claims rejected → claims_rejected",
              ("claims_rejected", 0, 2), (bad.gaps[0].status, len(bad.gaps[0].accepted),
                                          len(bad.gaps[0].rejected)))
        # Pass 2: references to a rejected claim. F1 fails (unfetched URL); F2 contests F1.
        pack = verify(out(g("G1", "found", {**F1, "url": "https://elsewhere.test/c"}, F2),
                          BASE[1]), V_INPUT, V_PAGES)
        f2 = next((c for c in pack.gaps[0].accepted if c.id == "F2"), None)
        check("contestation naming a rejected claim: F2 kept, contestation dropped, recorded",
              ("F2", None, ["F1: rejected (contestation)"]),
              (f2.id, f2.contestation, f2.references_dropped) if f2 else
              ("F2 rejected", [(r.claim.id, r.reasons) for r in pack.gaps[0].rejected]))
        check("…F1 rejected for its own reason only", [("F1", ["url_not_fetched_ok"])],
              [(r.claim.id, r.reasons) for r in pack.gaps[0].rejected])
        view = choir_view(pack)
        check("…not in the Choir view: no Disputed line, no F1, no 1,200,000 anywhere",
              (False, False, False, False),
              ("Disputed" in view, "F1" in view, "1,200,000" in view, "1200000" in view))
        print("         view: " + view.replace("\n", "\n               "))
        pack = verify(out(g("G1", "found", {**F1, "url": "https://elsewhere.test/c"},
                            {**F2, "contestation": None, "corroborated_by": ["F1"]}), BASE[1]),
                      V_INPUT, V_PAGES)
        f2 = next((c for c in pack.gaps[0].accepted if c.id == "F2"), None)
        check("corroborated_by naming a rejected claim: removed, recorded",
              ([], ["F1: rejected (corroborated_by)"]),
              (f2.corroborated_by, f2.references_dropped) if f2 else "F2 rejected")
        pack = verify(out(*BASE), V_INPUT, V_PAGES)
        check("references to accepted claims stay; nothing recorded",
              ("F1, on the 2025 total: 1,050,000 against 1,200,000", []),
              (pack.gaps[0].accepted[1].contestation, pack.gaps[0].accepted[1].references_dropped))
        check("bad_reference still fires for an id absent from the output", ["bad_reference"],
              reasons_for({"corroborated_by": ["F9"]}))
        return trace.run_id

    await traced("3 verify() on hand-written ResearcherOutputs", body)


# ---- section 4: scripted end-to-end ----------------------------------------------------------

def scenario(base: str) -> tuple[list[tuple[str, dict]], dict]:
    """The scripted tool calls, in order, and the output the fake model then returns."""
    steps = [("search", {"gap_id": "G1", "query": Q_FERRY}),
             ("fetch", {"url": base + HARBOUR}),
             ("fetch", {"url": base + SURVEY}),
             ("fetch", {"url": base + GAZETTE}),  # refused: Q1 already has 2 fetches
             ("search", {"gap_id": "G2", "query": Q_COST}),
             ("fetch", {"url": base + COSTS}),
             ("search", {"gap_id": "G3", "query": Q_POP}),
             ("fetch", {"url": base + POPULATION})]
    output = {"gaps": [
        g("G1", "found",
          {**F1, "url": base + HARBOUR},
          {**F2, "id": "F2", "url": base + SURVEY, "date": "2026-01-20"}),
        g("G2", "found",
          {"id": "F3", "claim": "The median construction cost of a two-berth ferry terminal, "
                                "across 9 sampled projects, was 48.5 million pounds.",
           "url": base + COSTS,
           "extract": "The median construction cost of a two-berth ferry terminal in the "
                      "bulletin's sample of 9 projects was 48.5 million pounds, excluding land.",
           "source_type": 3, "tier_reason": "A professional body's comparative bulletin.",
           "date": "2024-11-02", "corroborated_by": [], "contestation": None},
          {"id": "F4", "claim": "Terminal costs rose by 20% between 2019 and 2024.",
           "url": base + COSTS,
           "extract": "Costs varied widely with ground conditions, and the bulletin notes that "
                      "its sample is small.",
           "source_type": 3, "tier_reason": "REJECTED-TIER-REASON-MARKER",
           "date": "2024-11-02", "corroborated_by": [], "contestation": None}),
        g("G3", "searched_not_found")]}
    return steps, output


def scripted_model(steps, output):
    async def fake(*, role, instructions, input_items, tools, handlers, trace, max_round_trips,
                   text_format, **_):
        assert role == "researcher" and text_format["name"] == "researcher_output"
        for n, (name, args) in enumerate(steps, 1):
            started = time.monotonic()
            result = await handlers[name](**args)
            trace.emit("tool_result", role, {"name": name, "call_id": f"scripted-{n}",
                                             "arguments": args, "result": result,
                                             "duration_s": round(time.monotonic() - started, 3)})
        text = json.dumps(output)
        return LLMResult(text=text, stop_reason="answered", round_trips=len(steps) + 1,
                         input_tokens=0, cached_input_tokens=0, cache_write_tokens=0,
                         output_tokens=0, reasoning_tokens=0, cost_usd=0.0,
                         message_texts=[text])
    return fake


async def scripted_run(label, base, search_backend, fetch_backend):
    steps, output = scenario(base)
    real = researcher.call_model
    researcher.call_model = scripted_model(steps, output)

    async def body(trace):
        pack = await researcher.research(INPUT, trace, search_backend, fetch_backend)
        return pack

    try:
        with placeholder_terms():  # 8b (§5): never the owner's real terms file
            run_id, pack = await traced(label, body)
    finally:
        researcher.call_model = real
    return run_id, pack


ORDER = ["research_input", "research_query", "research_results", "research_fetch",
         "research_refused", "fact_pack", "fact_pack_choir_view"]


async def section4(servers: Servers):
    run_id, pack = await scripted_run("4 scripted end-to-end", servers.base,
                                      ExaSearch(servers.exa_url), LiveFetch())
    events = events_of(run_id)
    research = [e for e in events if e["role"] == "researcher"]
    first = list(dict.fromkeys(e["type"] for e in research if e["type"] in ORDER))
    check("§6 events, in order of first appearance", ORDER, first)
    check("no research_invalid", False, any(e["type"] == "research_invalid" for e in events))
    print("  event sequence:")
    for e in research:
        p = e["payload"]
        extra = {"research_query": lambda: f"{p['query_id']} {p['gap_id']} {p['query']!r}",
                 "research_results": lambda: f"{p['query_id']} {len(p['results'])} results · "
                                             f"dropped {p['dropped_fields']}",
                 "research_fetch": lambda: f"{p['query_id']} {p['status']} "
                                           f"{p['url'].rsplit('/', 1)[-1]} sha256 {str(p['sha256'])[:12]}… "
                                           f"text {str(p['text_sha256'])[:12]}… raw {p['raw_file']}",
                 "research_refused": lambda: f"{p['tool']} {p['reason']} {p['arguments']}",
                 }.get(e["type"], lambda: "")()
        print(f"    #{e['seq']:<3} {e['type']:<22} {extra}")
    # the chain, claim by claim: gap → query → result → fetched page → extract
    queries = {e["payload"]["query_id"]: e["payload"] for e in research
               if e["type"] == "research_query"}
    results = {e["payload"]["query_id"]: e["payload"] for e in research
               if e["type"] == "research_results"}
    fetched = {e["payload"]["url"]: e["payload"] for e in research
               if e["type"] == "research_fetch" and e["payload"]["status"] == "ok"}
    chains = []
    for gap in pack.gaps:
        for c in gap.accepted:
            f = fetched[c.url]
            q = queries[f["query_id"]]
            raw = json.loads((run_folder(run_id) / "raw" / f["raw_file"]).read_text())
            chains.append((gap.gap_id, q["gap_id"], c.url in [r["url"] for r in results[q["query_id"]]["results"]],
                           normalise(c.extract) in normalise(raw["text"])))
    check("chain per accepted claim: (gap, query's gap, url in its results, extract on page)",
          [("G1", "G1", True, True), ("G1", "G1", True, True), ("G2", "G2", True, True)], chains)
    check("pack statuses", ["found", "found", "searched_not_found"], [x.status for x in pack.gaps])
    check("F4 rejected for its number", [("F4", ["number_not_in_extract"])],
          [(r.claim.id, r.reasons) for r in pack.gaps[1].rejected])
    view = next(e["payload"] for e in research if e["type"] == "fact_pack_choir_view")
    print("  fact_pack_choir_view:\n" + "\n".join("    | " + x for x in view["text"].splitlines()))
    print(f"  sha256 {view['sha256']}")
    return run_id, pack, view


# ---- section 5: replay ----------------------------------------------------------------------

async def section5(servers: Servers, recorded_run: str, base: str, pack, view):
    servers.stop()
    hits = servers.hits
    run_id, replayed = await scripted_run("5 replay (both servers stopped)", base,
                                          ReplaySearch(run_folder(recorded_run)),
                                          ReplayFetch(run_folder(recorded_run)))
    events = events_of(run_id)
    v = next(e["payload"] for e in events if e["type"] == "fact_pack_choir_view")
    check("identical fact pack", pack.model_dump(), replayed.model_dump() if replayed else None)
    check("identical Choir-view hash", view["sha256"], v["sha256"])
    rec = [(e["payload"]["url"], e["payload"]["sha256"], e["payload"]["text_sha256"])
           for e in events_of(recorded_run) if e["type"] == "research_fetch"]
    rep = [(e["payload"]["url"], e["payload"]["sha256"], e["payload"]["text_sha256"])
           for e in events if e["type"] == "research_fetch"]
    check("same bytes and text hashes, fetch by fetch", rec, rep)
    check("no server contacted (hits unchanged; servers stopped)", hits, servers.hits)


# ---- section 6: the key is never in the trace ------------------------------------------------

async def section6():
    servers = Servers()
    before = len(servers.received_keys)
    run_id, _ = await scripted_run("6 key never in the trace", servers.base,
                                   ExaSearch(servers.exa_url), LiveFetch())
    servers.stop()
    sent = servers.received_keys[before:]
    check("the stand-in received the marker in x-api-key, every search", [MARKER] * 3, sent)
    hits = [str(p.relative_to(run_folder(run_id))) for p in sorted((run_folder(run_id)).rglob("*"))
            if p.is_file() and MARKER.encode() in p.read_bytes()]
    files = sum(1 for p in (run_folder(run_id)).rglob("*") if p.is_file())
    check(f"marker in no byte of the run folder ({files} files scanned)", [], hits)


# ---- section 7: the Choir view ---------------------------------------------------------------

async def section7(pack, view_text: str):
    async def body(trace):
        leaks = []
        if "http" in view_text or "127.0.0.1" in view_text:
            leaks.append("url")
        for gap in pack.gaps:
            for c in gap.accepted:
                if c.extract in view_text or normalise(c.extract) in normalise(view_text):
                    leaks.append(f"extract {c.id}")
                if c.tier_reason in view_text:
                    leaks.append(f"tier_reason {c.id}")
            for r in gap.rejected:
                if r.claim.claim in view_text or r.claim.id in view_text.split():
                    leaks.append(f"rejected {r.claim.id}")
        if pack.input.canonical_question in view_text:
            leaks.append("canonical question")
        check("nothing leaks into the view", [], leaks)
        lines = view_text.splitlines()
        check("disputed line under F2",
              "  Disputed: F1, on the 2025 total: 1,050,000 against 1,200,000",
              lines[lines.index(next(x for x in lines if x.startswith("F2 "))) + 1])
        check("claim line format", "F1 [tier 1, 2026-03-14] The Wrenmouth ferry carried "
              "1,200,000 passengers in 2025.", lines[0])
        check("not-found line", "G3 Searched, not found: The projected population of Wrenmouth "
              "in 2035", lines[-1])
        other = verify(out(g("G1", "not_searched"),
                           g("G2", "found", {**F1, "url": "https://elsewhere.test/c"})),
                       V_INPUT, V_PAGES)
        check("not_searched and claims_rejected lines",
              ["G1 Not searched: passengers", "G2 Claims did not pass checks: cost"],
              choir_view(other).splitlines())
        undated = verify(out(g("G1", "found", {**F1, "date": None}), BASE[1]), V_INPUT, V_PAGES)
        check("undated claim", True, choir_view(undated).startswith("F1 [tier 1, undated] "))
        return trace.run_id

    await traced("7 the Choir view", body)


# ---- section 8: isolation --------------------------------------------------------------------

def imported(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names |= {f"{node.module}.{a.name}" for a in node.names}
    return names


async def section8():
    async def body(trace):
        research_files = sorted((ROOT / "research").glob("*.py"))
        bad = [f"{p.name}: {m}" for p in research_files for m in imported(p)
               if m == "choir.oracle" or m.startswith("choir.oracle.") or m == "choir"]
        check(f"research/ ({len(research_files)} files) imports nothing from choir.oracle", [], bad)
        bad = [m for m in imported(ROOT / "choir" / "oracle.py")
               if m == "research" or m.startswith("research.")]
        check("choir/oracle.py imports nothing from research/", [], bad)
        return trace.run_id

    await traced("8 isolation", body)


# ---- 7a.5: section 9, bot challenges ---------------------------------------------------------

CHALLENGES = [("/wrenmouth-archive.test/challenge-browser.html", "checking your browser"),
              ("/wrenmouth-library.test/challenge-cookies.html", "cookies must be enabled"),
              ("/wrenmouth-forum.test/challenge-captcha.html", "captcha")]


async def section9(servers: Servers):
    async def body(trace):
        live, b = LiveFetch(), servers.base
        for path, marker in CHALLENGES:
            r = await live.fetch(b + path)
            check(f"{path.rsplit('/', 1)[1]} → fetch_challenged, marker",
                  ("fetch_challenged", marker), (r["status"], r["challenge_marker"]))
        r = await live.fetch(b + "/long-captcha.html")
        check("long article mentioning 'captcha' stays ok (text ≥ 10,000 chars)",
              ("ok", None, True), (r["status"], r["challenge_marker"], len(r["text"]) >= 10_000))
        r = await live.fetch(b + POPULATION)
        check("short page with no marker stays fetch_empty", "fetch_empty", r["status"])
        urls = [b + p for p, _ in CHALLENGES]
        search = StubSearch({"q": {"results": [{"url": u} for u in urls[:2]]}})
        _, h, state = researcher.bind_research(INPUT, trace, search, live)
        await h["search"](gap_id="G1", query="q")
        result = await h["fetch"](url=urls[0])
        check("tool result: challenged, a note, no text",
              ("fetch_challenged", True, None),
              (result["status"], "challenge" in result.get("note", ""), result["text"]))
        event = [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()
                 if '"research_fetch"' in x][-1]["payload"]
        check("research_fetch event records the marker", ("fetch_challenged", "checking your browser"),
              (event["status"], event["challenge_marker"]))
        check("a challenged page is not fetched ok (verify cannot use it)", {},
              state()["fetched_ok"])
        return trace.run_id

    await traced("9 bot challenges (7a.5)", body)


# ---- 7a.5: section 10, the verbatim check: control characters and hyphenation --------------

def one_claim(page: str, extract: str, claim: str = "A statement from the page."):
    """verify() on one claim over one page: (accepted?, reasons or matched_on)."""
    url = "https://wrenmouth-archive.test/p"
    single = ResearchInput(canonical_question="Q?", gaps=[{"gap_id": "G1", "text": "t"}])
    pack = verify(out(g("G1", "found", {**F1, "url": url, "extract": extract, "claim": claim,
                                        "contestation": None})), single, {url: page})
    gap = pack.gaps[0]
    return ("accepted", gap.accepted[0].matched_on) if gap.accepted else \
        ("rejected", gap.rejected[0].reasons)


async def section10():
    async def body(trace):
        cases = [
            ("control character \\x02 where a space belongs", "accepted", "exact",
             "Despite this, there is not yet enough evidence that it is safe for them-especially\x02 "
             "during adolescence, a particularly\x02 vulnerable period of brain development.",
             "them-especially during adolescence, a particularly vulnerable period of brain "
             "development."),
            ("a word split by a soft hyphen, quoted whole → exact", "accepted", "exact",
             "Every partici\u00adpant in the Wrenmouth trial read for twenty minutes each night.",
             "Every participant in the Wrenmouth trial read for twenty minutes each night."),
            ("compound split at a line break ('socio-\\neconomic'), quoted as written → "
             "rejoined_hyphen", "accepted", "rejoined_hyphen",
             "Effects differ with individual strengths and with cultural, historical, and socio-\n"
             "economic factors in each town.",
             "individual strengths and with cultural, historical, and socio-economic factors"),
            ("line-break hyphen ('ver-\\nsus') → dehyphenated", "accepted", "dehyphenated",
             "Since 1990 the deviation of bond returns was 13.2% ver-\nsus 23.0% for equities "
             "and 7.5% for bills in the sample.",
             "the deviation of bond returns was 13.2% versus 23.0% for equities and 7.5% for bills"),
            ("hyphen and one space ('ver- sus') → dehyphenated", "accepted", "dehyphenated",
             "Since 1990 the deviation of bond returns was 13.2% ver- sus 23.0% for equities "
             "and 7.5% for bills in the sample.",
             "the deviation of bond returns was 13.2% versus 23.0% for equities and 7.5% for bills"),
            ("genuine compound 'socio-economic' quoted as written → exact", "accepted", "exact",
             "Effects differ with individual strengths and with cultural, historical, and "
             "socio-economic factors in each town.",
             "individual strengths and with cultural, historical, and socio-economic factors"),
            ("genuine 'pre- and post-' quoted as written → exact", "accepted", "exact",
             "Both pre- and post-treatment scores were recorded for every participant in the trial.",
             "Both pre- and post-treatment scores were recorded for every participant"),
            ("PDF text with words run together → whitespace_insensitive", "accepted",
             "whitespace_insensitive",
             "The Wrenmouth trial found that readers slept longer.However,thegainwassmallin "
             "olderadults and the cost was modest.",
             "readers slept longer. However, the gain was small in older adults and the cost"),
            ("a token split by a space ('- .10') → whitespace_insensitive", "accepted",
             "whitespace_insensitive",
             "Frequency of reading was associated with sleep quality (β = - .10, p = .001) in "
             "the Wrenmouth sample.",
             "Frequency of reading was associated with sleep quality (β = -.10, p = .001)"),
            ("whitespace ignored, a changed word still fails", "rejected", ["extract_not_verbatim"],
             "The Wrenmouth trial found that readers slept longer.However,thegainwassmallin "
             "olderadults and the cost was modest.",
             "readers slept longer. However, the gain was large in older adults and the cost"),
            ("the extract is never de-hyphenated: 'ver- sus' over a page saying 'versus'",
             "rejected", ["extract_not_verbatim"],
             "Since 1990 the deviation of bond returns was 13.2% versus 23.0% for equities.",
             "the deviation of bond returns was 13.2% ver- sus 23.0% for equities"),
        ]
        for label, verdict, detail, page, extract in cases:
            claim = "Bond returns deviated 13.2% versus 23.0% for equities." if "13.2" in extract \
                else "A statement from the page."
            check(label, (verdict, detail), one_claim(page, extract, claim))
        return trace.run_id

    await traced("10 verbatim: control characters and hyphenation (7a.5)", body)


# ---- 7a.5: section 11, fetch charging --------------------------------------------------------

async def section11():
    async def body(trace):
        a, b_, c, d = (f"https://wrenmouth-{x}.test/p" for x in "abcd")
        search = StubSearch({"first": {"results": [{"url": a}, {"url": b_}, {"url": c}]},
                             "second": {"results": [{"url": b_}, {"url": c}, {"url": d}]}})
        fetch = StubFetch({u: ("text/html", page_bytes(HARBOUR)) for u in (a, b_, c, d)})
        _, h, state = researcher.bind_research(INPUT, trace, search, fetch)
        await h["search"](gap_id="G1", query="first")
        await h["search"](gap_id="G1", query="second")
        for u in (a, b_):
            await h["fetch"](url=u)
        await h["fetch"](url=c)  # Q1 full: C was returned by Q1 and Q2 → Q2
        events = [json.loads(x)["payload"] for x in (trace.dir / "events.jsonl").read_text()
                  .splitlines() if '"research_fetch"' in x]
        check("1d69's shape: a URL both queries returned, Q1 full → charged to Q2",
              ("Q2", ["Q1", "Q2"]), (events[-1]["charged_to"], events[-1]["returned_by"]))
        await h["fetch"](url=d)
        check("Q2's own URL then fills Q2", "Q2", state()["fetches"][-1]["query_id"])
        r = await h["fetch"](url=b_)
        check("every returning query full → refused", "query_fetch_budget_exhausted",
              r.get("refused"))
        check("fetch counts per query", {"Q1": 2, "Q2": 2},
              {q: sum(f["query_id"] == q for f in state()["fetches"]) for q in ("Q1", "Q2")})
        return trace.run_id

    await traced("11 fetch charging (7a.5)", body)


# ---- 7a.5: section 12, dates -----------------------------------------------------------------

DATE_CASES = [("2021-12-04", ("2021-12-04", "day")), ("2025", ("2025", "year")),
              ("July 31, 2024", ("2024-07-31", "day")), ("31 July 2024", ("2024-07-31", "day")),
              ("July 2024", ("2024-07", "month")), ("2024-07", ("2024-07", "month")),
              ("Sept. 3, 2023", ("2023-09-03", "day")),
              ("2026-03-14T00:00:00.000Z", ("2026-03-14", "day")),
              ("Spring 2024", (None, None)), ("2024-02-30", (None, None)), (None, (None, None))]


async def section12():
    async def body(trace):
        from research.factpack import parse_date
        for raw, want in DATE_CASES:
            check(f"parse_date({raw!r})", want, parse_date(raw))
        for raw, shown in [("July 31, 2024", "2024-07-31"), ("Spring 2024", "Spring 2024"),
                           (None, "undated")]:
            pack = verify(out(g("G1", "found", {**F1, "date": raw, "contestation": None}),
                              BASE[1]), V_INPUT, V_PAGES)
            c = pack.gaps[0].accepted[0]
            check(f"date {raw!r}: kept raw, view shows {shown!r}",
                  (raw, True), (c.date, choir_view(pack).startswith(f"F1 [tier 1, {shown}]")))
        return trace.run_id

    await traced("12 dates (7a.5)", body)


async def main() -> int:
    os.environ["EXA_API_KEY"] = MARKER  # before any search; offline only
    servers = Servers()
    await section1(servers)
    await section2(servers)
    await section3()
    run4, pack, view = await section4(servers)
    await section5(servers, run4, servers.base, pack, view)
    await section6()
    await section7(pack, view["text"])
    await section8()
    servers = Servers()
    await section9(servers)
    servers.stop()
    await section10()
    await section11()
    await section12()
    print(f"\n{'ALL SECTIONS PASS' if not FAILURES else f'FAILED: {len(FAILURES)}'}")
    for f in FAILURES:
        print(f"  - {f}")
    print("model calls: 0 (call_model scripted) · outside hosts contacted: 0 (127.0.0.1 only)")
    return 0 if not FAILURES else 1


# ==== 7a.5: proofs on the stage-2 run folders (local; offline; nothing regenerated) ==========

STAGE2_RUNS = ("20261202T162759Z-751d", "20261202T162831Z-7001", "20261202T162901Z-9957",
               "20261202T162920Z-1d69", "20261202T162946Z-bae8")
# 7b.1 stage 2's deliberation runs (the Researcher inside the run), for §2 (7b.1 stage 3, A1).
PACK_RUNS_7B1 = ("20261202T173454Z-1510", "20261202T173829Z-f4eb", "20261202T174430Z-5e33",
                 "20261202T175025Z-6b35")


def _stored_pages(run_dir: Path):
    """(research_fetch payload, stored bytes, stored text) for every fetch with a raw file."""
    import base64
    for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["type"] == "research_fetch" and e["payload"]["raw_file"]:
            raw = json.loads((run_dir / "raw" / e["payload"]["raw_file"]).read_text(encoding="utf-8"))
            yield e["payload"], base64.b64decode(raw["bytes_b64"]), raw["text"]


def _model_output(run_dir: Path) -> ResearcherOutput:
    """The model's output exactly as recorded: the last researcher round trip's message items."""
    trips = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()
             if '"round_trip"' in x]
    last = [e for e in trips if e["type"] == "round_trip" and e["role"] == "researcher"][-1]
    body = json.loads((run_dir / "raw" / last["payload"]["raw_file"]).read_text())["response"]
    texts = ["".join(c["text"] for c in item.get("content", []) if c.get("type") == "output_text")
             for item in body["output"] if item.get("type") == "message"]
    return researcher.parse_output(texts)


def stage2_proofs() -> int:
    from research.fetch import page_result
    missing = [r for r in STAGE2_RUNS if not (TRACES_DIR / r / "events.jsonl").is_file()]
    if missing:
        print(f"stage-2 run folders not present locally: {missing}")
        return 1

    print("\n######## §1 every stored page, reclassified from its raw bytes")
    print(f"  {'run':<5} {'page':<58} {'before':<12} {'after':<17} marker")
    changed = []
    for run in STAGE2_RUNS:
        for p, data, _ in _stored_pages(TRACES_DIR / run):
            after = page_result(p["url"], p["final_url"], p["http_status"], p["content_type"], data)
            if after["status"] != p["status"] or p["status"] == "fetch_empty":
                changed.append((p["status"], after["status"]))
            print(f"  {run[-4:]:<5} {_domain(p['url'], 56):<58} {p['status']:<12} "
                  f"{after['status']:<17} {after['challenge_marker'] or ''}")
    check("all five fetch_empty pages now fetch_challenged; nothing else changed",
          [("fetch_empty", "fetch_challenged")] * 5, changed)

    print("\n######## §2 verify() re-run on the recorded model outputs and stored page texts")
    print(f"  {'run':<5} {'claim':<5} {'before':<46} {'after':<46} matched_on")
    flips = []
    present_7b1 = [r for r in PACK_RUNS_7B1 if (TRACES_DIR / r / "events.jsonl").is_file()]
    for run in STAGE2_RUNS + tuple(present_7b1):
        run_dir = TRACES_DIR / run
        events = events_of(run)
        first = next(e["payload"] for e in events if e["type"] == "research_input")
        recorded = next(e["payload"]["pack"] for e in events if e["type"] == "fact_pack")
        before = {}
        for gap in recorded["gaps"]:
            before |= {c["id"]: "accepted" for c in gap["accepted"]}
            before |= {r["claim"]["id"]: f"rejected {r['reasons']}" for r in gap["rejected"]}
        fetched_ok = {p["url"]: text for p, _, text in _stored_pages(run_dir) if p["status"] == "ok"}
        pack = verify(_model_output(run_dir), ResearchInput.model_validate(first["input"]),
                      fetched_ok)
        for gap in pack.gaps:
            after = {c.id: ("accepted", c.matched_on) for c in gap.accepted}
            after |= {r.claim.id: (f"rejected {r.reasons}", "") for r in gap.rejected}
            for cid in sorted(after, key=lambda x: int(x[1:])):
                verdict, matched = after[cid]
                if verdict != before[cid]:
                    flips.append((run[-4:], cid, verdict, matched))
                print(f"  {run[-4:]:<5} {cid:<5} {before[cid]:<46} {verdict:<46} {matched}")
    # The brief expected two flips (7001 F2, 1d69 F3). Two more are ours too, verified on the
    # stored text: 7001 F3 (the page has "in-\nflation") and 1d69 F2 (\x02 in "a day\x02 on").
    # Stage 2's report had called those two model misquotes; that diagnosis was wrong.
    # 7b.1 stage 3: 6ad3 (f4eb) F1 and F2 were ours too: PDF text with words run together and
    # "- .10"; the whitespace-insensitive chance accepts them. 0fe6 (1510) F1 (one letter
    # capitalised) and b517 (6b35) F2 (a sentence left out) are the model's and stay rejected.
    expected = [("7001", "F2", "accepted", "dehyphenated"), ("7001", "F3", "accepted", "dehyphenated"),
                ("1d69", "F2", "accepted", "exact"), ("1d69", "F3", "accepted", "exact")]
    if len(present_7b1) == len(PACK_RUNS_7B1):
        expected += [("f4eb", "F1", "accepted", "whitespace_insensitive"),
                     ("f4eb", "F2", "accepted", "whitespace_insensitive")]
    check("verdicts that changed: every rejection that was ours, all now accepted", expected, flips)

    print("\n######## §3 1d69's recorded tool calls, replayed through the handlers (replay backends)")
    run = "20261202T162920Z-1d69"
    events = events_of(run)
    first = next(e["payload"] for e in events if e["type"] == "research_input")
    calls = [(c["name"], json.loads(c["arguments"])) for e in events
             if e["type"] == "round_trip" and e["role"] == "researcher"
             for c in e["payload"]["tool_calls_requested"]]
    before = []
    for e in events:
        p = e["payload"]
        if e["type"] == "research_fetch":
            before.append((p["url"], f"charged to {p['query_id']}"))
        elif e["type"] == "research_refused" and p["tool"] == "fetch":
            before.append((p["arguments"]["url"], f"refused {p['reason']}"))

    async def body(trace):
        _, h, _ = researcher.bind_research(ResearchInput.model_validate(first["input"]), trace,
                                           ReplaySearch(TRACES_DIR / run),
                                           ReplayFetch(TRACES_DIR / run))
        after = []
        for name, args in calls:
            r = await h[name](**args)
            if name == "fetch":
                p = [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()
                     if '"research_fetch"' in x or '"research_refused"' in x][-1]["payload"]
                after.append((args["url"], f"refused {r['refused']}" if "refused" in r else
                              f"charged to {p['charged_to']} (returned by {', '.join(p['returned_by'])})"))
        return after

    _, after = asyncio.run(traced("1d69 replay (no network)", body))
    print(f"  {'#':<2} {'url':<62} {'before':<40} after")
    for i, ((url, was), (_, now)) in enumerate(zip(before, after), 1):
        print(f"  {i:<2} {_domain(url, 60):<62} {was:<40} {now}")
    check("same fetch calls, same order", [u for u, _ in before], [u for u, _ in after])
    now_q2 = [u for (u, was), (_, now) in zip(before, after)
              if was.startswith("refused") and now.startswith("charged to Q2")]
    check("the two refused fetches: charged to Q2 now", 2, len(now_q2))
    print(f"\n{'ALL PROOFS PASS' if not FAILURES else f'FAILED: {len(FAILURES)}'}")
    print("model calls: 0 · Exa calls: 0 · page fetches: 0 (stored bytes and replay backends only)")
    return 0 if not FAILURES else 1


# ==== stage 2 (BRIEF_7A_STAGE2_LIVE): --list-gaps (no network) and --live ===================

LIVE_MAX_RUNS = 5
LIVE_MAX_SEARCHES = 15
LIVE_MAX_OPENAI_USD = 1.00
LIVE_MAX_EXA_USD = 0.15
BLIND_DIR = TRACES_DIR / "blind_7a"
PASSED_KIND = "needs_research"
EXCLUDED_KINDS = ("user_can_supply", "unknowable")


def host_record(run_dir: Path) -> dict | None:
    with (run_dir / "events.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if '"host_decision_record"' in line:
                event = json.loads(line)
                if event["type"] == "host_decision_record":
                    return event["payload"]
    return None


def select_sources(live_only: bool) -> list[dict]:
    """The fixed rule: finished runs with at least one needs_research gap, most recent first, at
    most LIVE_MAX_RUNS. live_only adds one mechanical filter: every round trip a live API body
    (scripts.run_report.liveness, the reports.html rule). Nothing here reads a gap's text."""
    from collections import Counter
    from research.factpack import Gap
    from scripts.run_report import finished_runs, liveness
    chosen = []
    for run_dir in offline_traces.may_open(finished_runs(TRACES_DIR)):
        record = host_record(run_dir)
        if record is None:
            continue
        triage = record.get("triage") or {}
        gaps = triage.get("factual_gaps") or []
        passed = [x for x in gaps if x["kind"] == PASSED_KIND]
        if not passed:
            continue
        kind = liveness(run_dir)
        if live_only and kind != "live":
            continue
        excluded = Counter(x["kind"] for x in gaps if x["kind"] != PASSED_KIND)
        assert all(x["kind"] == PASSED_KIND for x in passed)  # never another kind
        assert set(excluded) <= set(EXCLUDED_KINDS), excluded
        question = triage.get("canonical_question")
        chosen.append({
            "source_run": run_dir.name, "liveness": kind, "question": question,
            "excluded": {k: excluded.get(k, 0) for k in EXCLUDED_KINDS},
            "input": None if question is None else ResearchInput(
                canonical_question=question,
                gaps=[Gap(gap_id=f"G{i}", text=x["gap"]) for i, x in enumerate(passed, 1)])})
        if len(chosen) == LIVE_MAX_RUNS:
            break
    return chosen


def list_gaps() -> int:
    """Counts only: no gap text, no question. A tag marks runs whose canonical questions are
    identical (A, B, …), so repeats are visible without showing the text."""
    for live_only, label in ((False, "rule as written (every finished run)"),
                             (True, "live runs only (reports.html rule)")):
        chosen = select_sources(live_only)
        tags: dict[str, str] = {}
        print(f"\n{label}: {len(chosen)} selected")
        print(f"  {'source run':<24} {'liveness':<10} {'q':<2} {'passed':>6}  excluded "
              f"{' · '.join(EXCLUDED_KINDS)}")
        for c in chosen:
            tag = tags.setdefault(c["question"] or "", chr(ord("A") + len(tags)))
            n = 0 if c["input"] is None else len(c["input"].gaps)
            print(f"  {c['source_run']:<24} {c['liveness']:<10} {tag:<2} {n:>6}  "
                  f"{c['excluded']['user_can_supply']} · {c['excluded']['unknowable']}"
                  + ("  (no canonical question: not runnable)" if c["input"] is None else ""))
    print("\nnetwork calls: 0")
    return 0


async def live_batch(live_only: bool) -> int:
    from dotenv import load_dotenv
    from core.config import EXA_PRICE_PER_REQUEST_USD, RESEARCH_MAX_QUERIES
    load_dotenv()  # MACHINE_LABEL and the keys, into the environment; never printed
    if os.environ.get("EXA_API_KEY") == MARKER or not os.environ.get("EXA_API_KEY"):
        print("no Exa key in the environment: no run started")
        return 1
    sources = [s for s in select_sources(live_only) if s["input"] is not None]
    assert len(sources) <= LIVE_MAX_RUNS
    assert len(sources) * RESEARCH_MAX_QUERIES <= LIVE_MAX_SEARCHES
    openai_usd = exa_usd = 0.0
    searches = 0
    batch = []
    for n, src in enumerate(sources, 1):
        if openai_usd > LIVE_MAX_OPENAI_USD or exa_usd > LIVE_MAX_EXA_USD:
            print(f"ceiling crossed (OpenAI ${openai_usd:.4f}, Exa ${exa_usd:.4f}): batch stopped")
            break

        async def body(trace, src=src):
            pack = await researcher.research(src["input"], trace, ExaSearch(), LiveFetch(),
                                             source_run_id=src["source_run"])
            return {"gaps": [g.status for g in pack.gaps]}

        run_id, error = None, None
        try:
            async for event in relay(body, f"researcher live (7a stage 2) for {src['source_run']}",
                                     render=lambda e: e):
                run_id = event.run_id
                if event.type == "run_failed":
                    error = event.payload["error"]
        except Exception as exc:  # recorded; the batch moves on
            error = error or repr(exc)
        events = events_of(run_id) if run_id else []
        trips = [e["payload"] for e in events if e["type"] == "round_trip"]
        run_searches = sum(e["type"] == "research_query" for e in events)
        searches += run_searches
        assert searches <= LIVE_MAX_SEARCHES, searches
        openai_usd += sum(t["est_cost_usd"] for t in trips)
        exa_usd += run_searches * EXA_PRICE_PER_REQUEST_USD
        statuses = [e["payload"].get("http_status") for e in events
                    if e["type"] == "research_refused" and e["payload"]["reason"] == "search_failed"]
        fetches = sum(e["type"] == "research_fetch" for e in events)
        print(f"[{n}/{len(sources)}] {src['source_run']} → traces/{run_id} · "
              f"{'FAILED ' + error[:80] if error else 'complete'} · trips {len(trips)} · "
              f"searches {run_searches} · fetches {fetches} · OpenAI ${openai_usd:.4f} · "
              f"Exa ${exa_usd:.4f} (cumulative)", flush=True)
        batch.append({"source_run": src["source_run"], "run_id": run_id, "error": error})
        if any(code in (401, 402) for code in statuses):
            print(f"Exa HTTP {statuses}: key or credit; batch stopped")
            break
    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    (BLIND_DIR / "batch.json").write_text(json.dumps(batch, indent=2) + "\n", encoding="utf-8")
    print(live_report(batch))
    return 0


def _domain(url: str, keep: int = 70) -> str:
    from urllib.parse import urlparse
    parts = urlparse(url)
    rest = parts.path + (("?" + parts.query) if parts.query else "")
    return parts.netloc + (rest if len(parts.netloc + rest) <= keep else rest[:keep - len(parts.netloc)] + "…")


def live_report(batch: list[dict]) -> str:
    """Per-run blocks, the cross-run table and the blind packet (written to traces/blind_7a/)."""
    import random
    import secrets
    import statistics
    from collections import Counter
    out, packet_items, durations = [], [], []
    totals = Counter()
    fetch_status, rejected_by, gap_status = Counter(), Counter(), Counter()
    for b in batch:
        run_id = b["run_id"]
        if run_id is None:
            out.append(f"\n=== {b['source_run']}: no trace ({b['error']})")
            continue
        run_dir = run_folder(run_id)
        events = events_of(run_id)
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        durations.append(summary["duration_s"])
        first = next(e["payload"] for e in events if e["type"] == "research_input")
        out += [f"\n=== source run {first['source_run_id']} · traces/{run_id} · "
                f"machine label {'set' if first['machine_label'] else 'MISSING'}"
                f" ({first['machine_label']})",
                f"question: {first['input']['canonical_question']}"]
        out += [f"  {g['gap_id']}: {g['text']}" for g in first["input"]["gaps"]]
        results = {e["payload"]["query_id"]: e["payload"] for e in events
                   if e["type"] == "research_results"}
        for e in events:
            p = e["payload"]
            if e["type"] == "research_query":
                r = results.get(p["query_id"])
                out.append(f"  {p['query_id']} {p['gap_id']} {p['query']!r} · "
                           + (f"{len(r['results'])} results · dropped {r['dropped_fields']} · "
                              f"rate-limit {r['rate_limit']}" if r else "no results event"))
            elif e["type"] == "research_refused":
                out.append(f"    refused {p['tool']} {p['reason']}"
                           + (f" HTTP {p.get('http_status')}" if p.get("http_status") else "")
                           + f" {json.dumps(p['arguments'], ensure_ascii=False)[:120]}")
            elif e["type"] == "research_fetch":
                fetch_status[p["status"]] += 1
                out.append(f"    fetch {p['query_id']} {_domain(p['url'])} · {p['status']}"
                           + (f" ({p['error_class']}{' ' + str(p['http_status']) if p['error_class'] == 'http_status' else ''})"
                              if p.get("error_class") else "")
                           + f" · {p['byte_count']} bytes · truncated {p['truncated']}")
            elif e["type"] == "research_invalid":
                out.append(f"  RESEARCH INVALID: {p['reasons']} {json.dumps(p['detail'], ensure_ascii=False)[:300]}")
            elif e["type"] == "run_failed":
                out.append(f"  RUN FAILED: {p['error'][:300]}")
        pack = next((e["payload"]["pack"] for e in events if e["type"] == "fact_pack"), None)
        if pack:
            for gap in pack["gaps"]:
                gap_status[gap["status"]] += 1
                out.append(f"  {gap['gap_id']} {gap['status']}")
                for c in gap["accepted"]:
                    totals["accepted"] += 1
                    out.append(f"    ✓ {c['id']} tier {c['source_type']} · {c['date'] or 'undated'}"
                               f" · {c['claim']}"
                               + (f" · references_dropped {c['references_dropped']}"
                                  if c["references_dropped"] else ""))
                    packet_items.append({"claim": c["claim"], "extract": c["extract"],
                                         "_key": {"run": run_id, "source_run": first["source_run_id"],
                                                  "claim_id": c["id"]}})
                for r in gap["rejected"]:
                    totals["rejected"] += 1
                    rejected_by.update(r["reasons"])
                    out.append(f"    ✗ {r['claim']['id']} {r['reasons']}")
            view = next(e["payload"] for e in events if e["type"] == "fact_pack_choir_view")
            out += ["  choir view:"] + [f"    | {x}" for x in view["text"].splitlines()]
            out.append(f"    sha256 {view['sha256']}")
        trips = [e["payload"] for e in events if e["type"] == "round_trip"]
        n_search = sum(e["type"] == "research_query" for e in events)
        from core.config import EXA_PRICE_PER_REQUEST_USD
        cost = sum(t["est_cost_usd"] for t in trips)
        totals["openai"] += cost
        totals["exa"] += n_search * EXA_PRICE_PER_REQUEST_USD
        totals["searches"] += n_search
        totals["trips"] += len(trips)
        totals["runs"] += 1
        out.append(f"  tokens in {sum(t['input_tokens'] for t in trips)} (cached "
                   f"{sum(t['cached_input_tokens'] for t in trips)}) · out "
                   f"{sum(t['output_tokens'] for t in trips)} (reasoning "
                   f"{sum(t['reasoning_tokens'] for t in trips)}) · round trips {len(trips)} · "
                   f"${cost:.6f} · Exa {n_search} searches ${n_search * EXA_PRICE_PER_REQUEST_USD:.3f}"
                   f" · {summary['duration_s']} s · status {summary['status']}")
    out += ["\n=== across runs",
            f"runs {totals['runs']} · searches {totals['searches']} · OpenAI round trips "
            f"{totals['trips']} · fetches {sum(fetch_status.values())} {dict(fetch_status)}",
            f"claims accepted {totals['accepted']} · rejected {totals['rejected']} "
            f"by reason {dict(rejected_by)}",
            f"gaps by final status {dict(gap_status)}",
            f"cost OpenAI ${totals['openai']:.6f} · Exa ${totals['exa']:.3f}",
            f"run time median {statistics.median(durations) if durations else '-'} s · max "
            f"{max(durations) if durations else '-'} s"]
    seed = secrets.randbits(64)
    random.Random(seed).shuffle(packet_items)
    packet = [{"item": i, "claim": x["claim"], "extract": x["extract"]}
              for i, x in enumerate(packet_items, 1)]
    key = {"seed": seed, "items": {str(i): x["_key"] for i, x in enumerate(packet_items, 1)}}
    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    (BLIND_DIR / "packet.json").write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n",
                                           encoding="utf-8")
    (BLIND_DIR / "key.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    out += [f"\n=== blind packet (traces/blind_7a/packet.json, {len(packet)} items; key written "
            "separately, not shown)", json.dumps(packet, indent=2, ensure_ascii=False)]
    return "\n".join(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true", help="stage 1: every guard, no network")
    mode.add_argument("--list-gaps", action="store_true", help="stage 2: the selection, counts only")
    mode.add_argument("--stage2-proofs", action="store_true",
                      help="7a.5: the fixes on the stage-2 run folders, offline")
    mode.add_argument("--live", choices=("as-written", "live-only"),
                      help="stage 2: live Researcher runs on the selected sources")
    offline_traces.add_keep(parser)
    args = parser.parse_args()
    if args.list_gaps:
        sys.exit(list_gaps())
    if args.stage2_proofs:
        sys.exit(stage2_proofs())
    if args.live:
        sys.exit(asyncio.run(live_batch(live_only=args.live == "live-only")))
    sys.exit(offline_traces.offline(main, args.keep))
