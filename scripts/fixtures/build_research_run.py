"""Build scripts/fixtures/research_run/: a synthetic recorded Researcher run (8a).

    python -m scripts.fixtures.build_research_run

The research-path probes replay a recorded Researcher run (choir_probe's RESEARCH_RUN): its
research_query / research_results / research_fetch events and raw/ files feed ReplaySearch and
ReplayFetch, and its researcher round trips feed recorded_researcher(). Until 8a that was a
gitignored local trace, so the proofs failed on a fresh clone. This builds one through the real
code path, research.researcher.research(), with:

    search   research.search.StubSearch: one query → three results on .test domains
    fetch    research.fetch.StubFetch: two invented HTML pages (a third result is never fetched)
    model    a scripted fake client: search, then two fetches, then the output

Everything is invented for the probes, in the style of scripts/fixtures/research/: invented
organisations on .test domains, invented figures. No real web content, no real URL.

The output has the shape the probes depend on: one gap, G1 (choir_probe's RESEARCH_GAP); two
accepted claims, F1 and F2, both passing verify(); and on the second fetched page the sentence
choir_probe's R10 adds as a third claim (PACK_TERM_SENTENCE, carrying "social media", a term
Marcus's Horizon maps). The trace is written to a temporary folder, then its events.jsonl and
raw/ are copied into scripts/fixtures/research_run/, replacing what is there.
"""

import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import core.llm as llm
from core.trace import RunTrace
from research.factpack import Gap, ResearchInput, match_extract
from research.fetch import StubFetch
from research.researcher import research
from research.search import StubSearch

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "scripts" / "fixtures" / "research_run"

CANONICAL = "Does reading fiction or nonfiction before bed make a difference to sleep?"
RESEARCH_GAP = "Evidence about whether reading fiction or nonfiction before bed affects sleep."
QUERY = "bedtime reading fiction nonfiction sleep onset study"
PAGE_A = "https://sleep-reading-lab.test/reports/bedtime-reading-pilot"
PAGE_B = "https://library-readers-survey.test/2025/evening-habits"
PAGE_C = "https://night-owl-digest.test/columns/books-before-bed"  # returned, never fetched
PACK_TERM_SENTENCE = ("Readers for the survey were recruited through social media groups run by "
                      "local libraries.")

PAGES = {
    PAGE_A: ("text/html; charset=utf-8", """<!doctype html>
<html><head><title>Bedtime Reading and Sleep: A Pilot Comparison</title></head><body>
<h1>Bedtime Reading and Sleep: A Pilot Comparison</h1>
<p>Sleep and Reading Laboratory (an invented institute), pilot report, March 2024.</p>
<p>In the pilot, 64 adults read for 20 minutes before bed for two weeks, half with novels and half
with nonfiction. Sleep onset was about 6 minutes earlier on nights with novels than on nights with
nonfiction, but the difference was not statistically significant.</p>
<p>The authors caution that the sample was small and that participants chose their own books.</p>
</body></html>
""".encode("utf-8")),
    PAGE_B: ("text/html; charset=utf-8", f"""<!doctype html>
<html><head><title>Evening Reading Habits Survey 2025</title></head><body>
<h1>Evening Reading Habits Survey 2025</h1>
<p>An invented library network asked its members how they read in the evening.</p>
<p>{PACK_TERM_SENTENCE} Most respondents said they read on paper rather than on a screen
before sleep.</p>
</body></html>
""".encode("utf-8")),
}

SEARCH = {QUERY: {"results": [
    {"url": PAGE_A, "title": "Bedtime Reading and Sleep: A Pilot Comparison",
     "publishedDate": "2024-03-12T00:00:00.000Z", "score": 0.91, "id": PAGE_A,
     "highlights": ["an invented highlight, dropped by the Researcher's keep()"]},
    {"url": PAGE_B, "title": "Evening Reading Habits Survey 2025",
     "publishedDate": "2025-06-02T00:00:00.000Z", "score": 0.84, "id": PAGE_B},
    {"url": PAGE_C, "title": "Books Before Bed", "publishedDate": None, "score": 0.52,
     "id": PAGE_C},
]}}

EXTRACT_1 = ("In the pilot, 64 adults read for 20 minutes before bed for two weeks, half with "
             "novels and half with nonfiction. Sleep onset was about 6 minutes earlier on nights "
             "with novels than on nights with nonfiction, but the difference was not "
             "statistically significant.")
EXTRACT_2 = ("The authors caution that the sample was small and that participants chose their "
             "own books.")
OUTPUT = {"gaps": [{"gap_id": "G1", "status": "found", "claims": [
    {"id": "F1", "claim": ("A pilot study of 64 adults found sleep onset about 6 minutes earlier "
                           "after reading novels than after reading nonfiction; the difference "
                           "was not statistically significant."),
     "url": PAGE_A, "extract": EXTRACT_1, "source_type": 2,
     "tier_reason": "The laboratory's own report of its pilot.", "date": "2024-03",
     "corroborated_by": [], "contestation": None},
    {"id": "F2", "claim": ("The pilot's authors caution that the sample was small and that "
                           "participants chose their own books."),
     "url": PAGE_A, "extract": EXTRACT_2, "source_type": 2,
     "tier_reason": "The laboratory's own report of its pilot.", "date": "2024-03",
     "corroborated_by": [], "contestation": None},
]}]}


def _call(name, n, **arguments):
    return {"type": "function_call", "name": name, "call_id": f"call-{name}-{n}",
            "arguments": json.dumps(arguments)}


SCRIPT = [
    [_call("search", 1, gap_id="G1", query=QUERY)],
    [_call("fetch", 2, url=PAGE_A), _call("fetch", 3, url=PAGE_B)],
    [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(OUTPUT)}]}],
]


class _Raw:
    """What core.llm reads from a raw response: the body as text, and a typed view."""

    def __init__(self, body, request):
        self.text = json.dumps(body)
        self._body, self._size = body, len(json.dumps(request["input"]))

    def parse(self):
        texts = ["".join(p["text"] for p in item["content"]) for item in self._body["output"]
                 if item["type"] == "message"]
        usage = SimpleNamespace(
            input_tokens=1200 + self._size // 4,
            input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0),
            output_tokens=300, output_tokens_details=SimpleNamespace(reasoning_tokens=120))
        return SimpleNamespace(usage=usage, output_text="".join(texts))


async def build() -> int:
    script = list(SCRIPT)

    async def create(**request):
        return _Raw({"output": script.pop(0)}, request)

    llm._client = SimpleNamespace(responses=SimpleNamespace(
        with_raw_response=SimpleNamespace(create=create)))
    with tempfile.TemporaryDirectory() as tmp:
        terms = Path(tmp) / "identity-terms.txt"  # never the real terms: a probe-only term
        terms.write_text("# fixture only\nzqxprobeidentityterm\n", encoding="utf-8")
        os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
        os.environ.pop("MACHINE_LABEL", None)  # research_input records it: none here
        trace = RunTrace(root=Path(tmp) / "traces")
        pack = await research(ResearchInput(canonical_question=CANONICAL,
                                            gaps=[Gap(gap_id="G1", text=RESEARCH_GAP)]),
                              trace, StubSearch(SEARCH), StubFetch(PAGES))
        trace.finish("complete")
        if script:
            raise SystemExit(f"{len(script)} scripted response(s) unused")
        accepted = [c.id for g in pack.gaps for c in g.accepted]
        rejected = [(r.claim.id, r.reasons) for g in pack.gaps for r in g.rejected]
        for g in pack.gaps:
            for c in g.accepted:
                print(f"  {g.gap_id} {c.id} accepted · matched_on {c.matched_on}")
            for r in g.rejected:
                print(f"  {g.gap_id} {r.claim.id} rejected · {r.reasons}")
        if accepted != ["F1", "F2"] or rejected:
            raise SystemExit(f"the fixture must accept exactly F1, F2: {accepted} {rejected}")
        events = [json.loads(x) for x in (trace.dir / "events.jsonl").read_text().splitlines()]
        page_b = next(json.loads((trace.dir / "raw" / e["payload"]["raw_file"]).read_text())["text"]
                      for e in events if e["type"] == "research_fetch"
                      and e["payload"]["url"] == PAGE_B)
        if match_extract(PACK_TERM_SENTENCE, page_b) != "exact":
            raise SystemExit("PACK_TERM_SENTENCE is not verbatim on the fetched page B")
        if OUT.exists():
            shutil.rmtree(OUT)
        (OUT / "raw").mkdir(parents=True)
        shutil.copy2(trace.dir / "events.jsonl", OUT / "events.jsonl")
        for f in sorted((trace.dir / "raw").iterdir()):
            shutil.copy2(f, OUT / "raw" / f.name)
    files = sorted(p.relative_to(ROOT) for p in OUT.rglob("*") if p.is_file())
    print(f"written {OUT.relative_to(ROOT)}: {len(files)} files · {len(PAGES)} pages fetched · "
          f"{len(accepted)} claims accepted")
    for f in files:
        print(f"  {f}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(build()))
