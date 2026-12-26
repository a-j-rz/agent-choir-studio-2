"""Prove the four-figure substrate offline (slice 5a; Decisions K9). No network, no embedding model.

    python -m scripts.choir_probe --offline

Each case is its own traced run through choir.deliberation.deliberation_run (Host, then lanes).
The OpenAI client is faked at the create() level, so the real call_model, its retry and its
labelling are under test; the Host's three calls get canned answers the same way. The four
roster figures are in-memory fakes (BM25 built in memory; passages embedded and length-checked
with the model the loader is given). The model is an OwnedEncoder: deterministic vectors, and it
raises if two threads are ever inside it at once (Decisions K9, amended). The Oracle context reuses Marcus's compiled Horizon with each fake figure's own name. Canned
figure turns make real search, open and ask_oracle tool calls, so tools, budgets and flags run.
"""

import argparse
import asyncio
import copy
from functools import partial
import hashlib
import json
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import httpx2
import numpy as np
import openai

import choir.deliberation as deliberation
import choir.detective_input as detective_input
import choir.editor as editor
import choir.oracle as oracle
import core.llm as llm
import host.cast as host_cast
import host.run as host_run_mod
from choir.deliberation import deliberation_run
from core.config import CALLS, EMBEDDING
from core.runner import relay
from core.trace import RunTrace
from scripts import fake_stream, offline_traces
from scripts.offline_traces import run_folder
from epistemic import horizon
from host.cast import load_roster
from retrieval import bm25, hybrid, vectors

# C5: the cases test a four-figure run, whatever the real roster's size. The cast is the first four
# built figures of the real roster, in roster order (derived); install_fakes makes it the roster.
MACHINE_FOUR = [f for f in load_roster() if f.corpus == "built"][:4]
CAST = [f.figure_id for f in MACHINE_FOUR]
NAMES = {"marcus_aurelius": "Marcus Aurelius", "plato": "Plato",
         "frederick_douglass": "Frederick Douglass", "charles_darwin": "Charles Darwin"}
PREFIX = {"marcus_aurelius": "mar", "plato": "pla", "frederick_douglass": "fre",
          "charles_darwin": "cha"}
QUESTION = "How should a person govern their own mind?"
CANONICAL = "How should a person govern their own mind?"


# ---------------------------------------------------------------- fake figures

IDS = {}  # (figure, i) → an id of its own for that fake passage


def chunk_id(fid, i):
    return IDS.get((fid, i), f"{PREFIX[fid]}-{i:03d}")


def passage_text(fid, i):
    """Unique marker words per figure, so a leak of another lane's text is detectable."""
    return f"Passage {i} by the {PREFIX[fid]}marker writer on mind, duty and conduct, line {i}."


class StandInEncoder:
    """Deterministic unit vectors from a hash of the text. Stands in for the embedding model."""

    def encode(self, texts, prompt=None, normalize_embeddings=False, convert_to_numpy=True,
               show_progress_bar=False):
        out = []
        for text in texts:
            seed = int.from_bytes(hashlib.sha256(((prompt or "") + text).encode()).digest()[:8],
                                  "big")
            v = np.random.default_rng(seed).standard_normal(EMBEDDING.dimensions)
            out.append(v / np.linalg.norm(v))
        return np.asarray(out, dtype=np.float32)


class OwnedEncoder(StandInEncoder):
    """The stand-in model, with a misuse detector: every entry records its thread, holds a
    non-blocking guard while it works, and raises if another call is already inside — as a
    shared Hugging Face tokenizer does ("Already borrowed")."""

    def __init__(self):
        self._guard = threading.Lock()
        self.calls: list[tuple[str, str]] = []  # (what, thread name)
        self.overlaps: list[tuple[str, str]] = []
        self.hold_s = 0.003

    def _enter(self, what):
        name = threading.current_thread().name
        self.calls.append((what, name))
        if not self._guard.acquire(blocking=False):
            self.overlaps.append((what, name))
            raise RuntimeError(f"Already borrowed: {what} entered from {name} while in use")
        time.sleep(self.hold_s)

    def encode(self, texts, **kwargs):
        self._enter("encode")
        try:
            return super().encode(texts, **kwargs)
        finally:
            self._guard.release()

    def tokenizer(self, texts, add_special_tokens=True, truncation=False, verbose=False):
        self._enter("tokenizer")
        try:
            return {"input_ids": [[0] * (len(t.split()) + 2) for t in texts]}
        finally:
            self._guard.release()


MODEL = OwnedEncoder()
LOADS: list[tuple[float, float]] = []  # (start, end) of each fake figure load, for case 12
STATE = {"load_delay": 0.0, "unbuilt": set()}
_real_load_context = oracle.load_context
_real_horizon_preflight = deliberation.horizon_preflight
_marcus_ctx = None


def fake_load_figure(figure_id, model, allow_build=True):
    if figure_id in STATE["unbuilt"]:
        raise vectors.CorpusUnavailable(f"vector cache for {figure_id} is unusable (no cache) "
                                        "and building is not allowed in a run")
    started = time.perf_counter()
    if STATE["load_delay"]:
        time.sleep(STATE["load_delay"])  # blocks its thread, as a real index load does
    # Two books (1–3, 4–6), so the Editor's same-book neighbour rule is actually exercised.
    chunks = [{"chunk_id": chunk_id(figure_id, i), "locator": f"{i}",
               "book": 1 if i <= 3 else 2,
               "text": passage_text(figure_id, i), "figure_id": figure_id} for i in range(1, 7)]
    lexical = bm25.build_from_analysed([{**c, "tokens": bm25.analyse(c["text"])} for c in chunks])
    vecs = vectors.embed_passages(model, chunks)  # length check + encode, with the given model
    LOADS.append((started, time.perf_counter()))
    manifest = {"figure_id": figure_id, "author": NAMES[figure_id],
                "included_works": [f"The Collected Notes of {NAMES[figure_id]}"],
                "prompt_edition": "in a plain English edition", "reading_rule": None,
                "translation_edition": {"translator": "a probe"}, "period": "probe period"}
    return {"figure_id": figure_id, "manifest": manifest, "chunks": chunks,
            "position": {c["chunk_id"]: i for i, c in enumerate(chunks)}, "bm25": lexical,
            "vectors": {"chunks": [{k: c[k] for k in ("chunk_id", "locator", "text")}
                                   for c in chunks], "vectors": vecs,
                        "meta": {"chunks_sha256": f"probe-{figure_id}"},
                        "cache": {"status": "hit"}},
            "cache": {"status": "hit"}}


def fake_chunks(figure_id):
    """The fake figure's chunks as the Detective's input compiler reads them (6f.5): the same
    ids and text fake_load_figure serves, and a stand-in file hash."""
    chunks = {chunk_id(figure_id, i): {"chunk_id": chunk_id(figure_id, i),
                                               "locator": f"{i}", "text": passage_text(figure_id, i)}
              for i in range(1, 7)}
    return chunks, f"probe-{figure_id}"


# The Detective's canned output (6f.5): valid, nothing found. Probes that need more script it.
DETECTIVE_OUTPUT = {"findings": [], "bridges": [], "ledger": []}


def fake_load_context(figure_id):
    global _marcus_ctx
    if _marcus_ctx is None:
        _marcus_ctx = _real_load_context("marcus_aurelius")
    return {**_marcus_ctx, "name_stems": oracle.identity_stems(
        {"author": NAMES[figure_id]}, figure_id)}


# ---------------------------------------------------------------- fake OpenAI client

REQUEST = httpx2.Request("POST", "https://api.openai.com/v1/responses")


def err_5xx(retry_after="0"):
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    return openai.InternalServerError("probe 503", response=httpx2.Response(
        503, request=REQUEST, headers=headers), body=None)


def err_connection():
    return openai.APIConnectionError(request=REQUEST)


def err_quota(code="insufficient_quota"):
    return openai.RateLimitError("probe quota", response=httpx2.Response(
        429, request=REQUEST), body={"code": code, "message": "quota"})


def message(obj):
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return {"type": "message", "content": [{"type": "output_text", "text": text}]}


def call(name, n, **args):
    return {"type": "function_call", "name": name, "call_id": f"call-{name}-{n}",
            "arguments": json.dumps(args)}


def contribution(status="grounded", cited=None, insufficiency=None):
    return {"status": status, "position": "Govern the mind by judging what is in your power.",
            "reasoning": "The opened passage speaks of mind, duty and conduct.",
            "citations": [{"passage_id": p, "supports": "mind and conduct"} for p in (cited or [])],
            "fact_citations": [], "extrapolation": [], "insufficiency": insufficiency}


TRIAGE = {"outcome": "proceed", "reason": "probe", "direct_answer": None,
          "clarifying_question": None, "explanation": None, "suggested_question": None,
          "canonical_question": CANONICAL, "answer_criterion": "A direct answer says how.",
          "factual_posture": "normative", "factual_gaps": []}


def score(scores, tag=None, units=1):
    """One classification. tag: a word put in every rationale (7b.1: provisional and final
    rationales differ); units=2 gives a compound question with the same scores twice."""
    dims = ["value_conflict", "interpretive_ambiguity", "cross_domain_interaction",
            "challenge_value", "consequence_stakes"]
    unit = {"text": CANONICAL, "depends_on": None, **{
        d: {"rationale": "probe" if tag is None else f"{tag} rationale for {d}", "score": s}
        for d, s in zip(dims, scores)}}
    return {"decomposition": "single" if units == 1 else "compound",
            "primary_archetype": "Personal / Existential",
            "secondary_archetypes": [], "units": [unit] * units}


# 7b.1: a triage with one needs_research gap (and one the asker could supply, never passed on).
RESEARCH_GAP = "Evidence about whether reading fiction or nonfiction before bed affects sleep."
TRIAGE_RESEARCH = {**TRIAGE, "factual_gaps": [
    {"gap": RESEARCH_GAP, "kind": "needs_research"},
    {"gap": "How long the asker usually reads", "kind": "user_can_supply"}]}
# The Researcher, scripted from a recorded run: its tool calls trip by trip and its final output,
# served through the fake client; its pages and results through the replay backends. From 8a the
# run is a committed synthetic fixture (scripts/fixtures/build_research_run.py builds it through
# research.researcher.research()), so these proofs pass on a fresh clone; it was a local trace.
RESEARCH_RUN = Path(__file__).resolve().parent / "fixtures" / "research_run"
IDENTITY_TERM = "zqxprobeidentityterm"  # in a temporary terms file; no real term is used
# R10: a sentence the fixture's second page carries verbatim, with a modern term Marcus's Horizon
# maps (the fixture builder checks it is on the fetched page).
PACK_TERM = "social media"
PACK_TERM_SENTENCE = ("Readers for the survey were recruited through social media groups run by "
                      "local libraries.")
PACK_TERM_URL = "https://library-readers-survey.test/2025/evening-habits"


def recorded_researcher():
    """[(calls of trip 1), …, final message text] from RESEARCH_RUN's researcher round trips."""
    events = [json.loads(x) for x in (RESEARCH_RUN / "events.jsonl").read_text().splitlines()]
    trips = [e["payload"] for e in events if e["type"] == "round_trip" and e["role"] == "researcher"]
    body = json.loads((RESEARCH_RUN / "raw" / trips[-1]["raw_file"]).read_text())["response"]
    final = next(item for item in body["output"] if item["type"] == "message")
    return [t["tool_calls_requested"] for t in trips[:-1]], final


def researcher_script(mode, outputs_seen, gap_id="G1"):
    """The researcher's response for the round trip after `outputs_seen` tool outputs. gap_id
    (7c): the gap the request names; the recorded run's G1 is re-aimed at it, so an
    intervention's G2 replays the same searches, pages and claims. "gap_only": searched, not
    found."""
    if mode == "invalid":
        return [message("this is not a researcher output")]
    if mode == "gap_only":
        return [message({"gaps": [{"gap_id": gap_id, "status": "searched_not_found",
                                   "claims": []}]})]
    if mode == "identity":
        if outputs_seen == 0:
            return [call("search", 1, gap_id="G1",
                         query=f"sleep and reading {IDENTITY_TERM} study")]
        return [message({"gaps": [{"gap_id": "G1", "status": "searched_not_found",
                                   "claims": []}]})]
    trips, final = recorded_researcher()
    if mode == "pack_term":  # the fixture's pack plus one verbatim claim with a modern term (R10)
        out = json.loads(final["content"][0]["text"])
        out["gaps"][0]["claims"].append({
            "id": "F3", "claim": PACK_TERM_SENTENCE, "url": PACK_TERM_URL,
            "extract": PACK_TERM_SENTENCE, "source_type": 1,
            "tier_reason": "The trial's own published report.", "date": None,
            "corroborated_by": [], "contestation": None})
        final = message(out)
    if gap_id != "G1":  # 7c: the same recorded work, aimed at this request's gap
        trips = [[{**c, "arguments": json.dumps({**json.loads(c["arguments"]), "gap_id": gap_id})
                   if "gap_id" in json.loads(c["arguments"]) else c["arguments"]} for c in calls]
                 for calls in trips]
        out = json.loads(final["content"][0]["text"])
        out["gaps"] = [{**g, "gap_id": gap_id} for g in out["gaps"]]
        final = message(out)
    done = 0
    for calls in trips:
        if done == outputs_seen:
            return [{"type": "function_call", "name": c["name"], "call_id": c["call_id"],
                     "arguments": c["arguments"]} for c in calls]
        done += len(calls)
    return [final]


# J6: a roster-consistent rating is "adequate" where the corpus is built, "unassessable" where not.
ROSTER_CORPUS = {f.figure_id: f.corpus for f in load_roster()}


def assess(fid):
    return {"figure_id": fid, "archetype_relevance": {"reason": "probe", "rating": "adequate"},
            "question_fit": {"reason": "probe", "rating": "adequate"},
            "corpus_suitability": {"reason": "probe", "rating": "adequate"
                                   if ROSTER_CORPUS[fid] == "built" else "unassessable"}}


def cast_out(marcus_weak=False):
    assessments = [assess(f) for f in CAST]
    if marcus_weak:  # the gate would reject Marcus: code records would_reject (J6)
        assessments[0]["corpus_suitability"]["rating"] = "weak"
    return {"candidate_assessments": assessments, "selected": CAST,
            "panel_diversity": "probe", "panel_redundancy": "probe", "panel_tension": "probe",
            "near_misses": []}
def ring_turn_default():
    """A ring turn (rounds 2–4, 6b) that declares no material change: the ring stops at round 2."""
    return {"answer": None, "status": "grounded", "position": "I hold my position.",
            "reasoning": "Nothing said this round moves me.", "citations": [],
            "fact_citations": [], "extrapolation": [], "insufficiency": None,
            "declarations": ["no_material_change"],
            "change_reasons": [], "withdrawals": [], "stances": [], "question": None,
            "challenges": [], "challenge_moves": []}


ORACLE_ANSWER = {"status": "bridged", "explanation": "A thing a traveller carries.",
                 "anchors": ["couriers"], "left_out": []}


class Scenario:
    """What the fake client does. figure: per-figure script name; errors: (fid, trip) -> list
    of exceptions, one per attempt; delay: per-figure seconds before each response."""

    def __init__(self, figure=None, errors=None, delay=None, scores=(1, 0, 1, 0, 1),
                 editor=(), marcus_weak=False, research=False, scores_final=None,
                 units_final=1, researcher="replay", ring_figure=None, intervention=None,
                 intervention_researcher="replay"):
        self.research = research  # 7b.1: triage lists a needs_research gap
        self.scores_final = scores_final  # the second (final) classification's scores
        self.units_final = units_final
        self.researcher = researcher  # "replay", "invalid", "identity" or "pack_term"
        self.ring_figure = ring_figure or {}  # per-figure ring-turn variant (R11: "pack_term")
        # 7c: the Host check's answer per round (a dict, or a string sent as is); default "no"
        self.intervention = intervention or {}
        self.intervention_researcher = intervention_researcher  # "replay", "invalid", "gap_only"
        self.research_tasks = 0  # researcher calls begun: the 2nd (or 1st without research) is 7c's
        self.score_calls = 0
        self.editor = list(editor)  # named violations applied to the valid canned Editor output
        self.marcus_weak = marcus_weak
        self.figure = figure or {}
        self.errors = errors or {}
        self.delay = delay or {}
        self.scores = scores
        self.attempts: dict = {}


SCENARIO = Scenario()


def usage(request):
    size = len(json.dumps(request["input"]))
    return SimpleNamespace(
        input_tokens=100 + size // 40,
        input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0),
        output_tokens=40 + size % 17,
        output_tokens_details=SimpleNamespace(reasoning_tokens=5 + size % 7))


ENCRYPTED = "reasoning.encrypted_content"


def refuse_unstored(request):
    """P11-A (S1): the API's rule, enforced by every fake that serves a request. With store false
    the provider keeps no reasoning item, so one sent back without its encrypted_content is refused
    with a 400, as the API refuses it."""
    if request.get("store") is not False:
        return
    for item in request.get("input", []):
        if isinstance(item, dict) and item.get("type") == "reasoning" \
                and not item.get("encrypted_content"):
            text = (f"Item with id '{item.get('id')}' not found. Items are not persisted when "
                    "`store` is set to false. Try again with `store` set to true, or remove this "
                    "item from your input.")
            raise openai.BadRequestError(text, response=httpx2.Response(400, request=REQUEST),
                                         body={"message": text, "type": "invalid_request_error",
                                               "param": "input", "code": None})


def with_reasoning(body, request):
    """P11-A (S1): the body with one reasoning item first, as a reasoning model's response has,
    unless it holds one already. It carries encrypted_content only when the request's include asks
    for it. The id and content are read from the request's input alone, so a run is as deterministic as
    before, and two requests that differ only in their instructions or model (planted_probe's contest arms)
    are given the same item (P11-A_02b)."""
    if any(item.get("type") == "reasoning" for item in body.get("output", [])):
        return body
    seed = hashlib.sha256(json.dumps(request.get("input"), sort_keys=True,
                                     default=str).encode()).hexdigest()[:16]
    item = {"id": f"rs_probe{seed}", "type": "reasoning", "summary": []}
    if ENCRYPTED in (request.get("include") or []):
        item["encrypted_content"] = f"probe-encrypted-{seed}"
    return {**body, "output": [item, *body.get("output", [])]}


class FakeRaw:
    def __init__(self, body, request):
        refuse_unstored(request)  # P11-A (S1): as the API does, before anything is served
        body = with_reasoning(body, request)
        self.text = json.dumps(body)
        self._body, self._request = body, request

    def parse(self, to=None):
        if self._request.get("stream"):  # P10-J: call 3 is read as it is written
            return fake_stream.Stream(fake_stream.of_body(self._body, usage(self._request)))
        texts = ["".join(p["text"] for p in item["content"]) for item in self._body["output"]
                 if item["type"] == "message"]
        return SimpleNamespace(usage=usage(self._request), output_text="".join(texts))


# 10d: a figure's real message (run d5ec, round 2): grounded, and says what its texts do not settle.
GROUNDED = json.loads((Path(__file__).resolve().parent / "fixtures"
                       / "grounded_with_insufficiency.json").read_text(encoding="utf-8"))


def figure_script(name, fid, trip):
    """The canned turn for one figure: trip 1 searches, trip 2 opens and asks the Oracle,
    trip 3 answers. Variants change the answer or skip steps."""
    first = chunk_id(fid, 1)
    if name == "pack_term" and trip >= 3:  # R10: the modern term from the pack, not the question
        return [message({**contribution("grounded", cited=[first]),
                         "position": f"Keep {PACK_TERM} away from the mind before sleep."})]
    if name == "insufficient_no_search":
        return [message(contribution("insufficient_corpus_basis", insufficiency={
            "looked_for": "governing the mind", "not_found": "any passage on it"}))]
    if trip == 1:
        return [call("search_my_corpus", 1, query=f"mind and duty {PREFIX[fid]}marker")]
    if name == "grounded_no_citations" and trip == 2:
        return [message(contribution("grounded", cited=[]))]
    if name == "open_two_cite_edge" and trip == 2:  # opens 003 and 005, will cite 003 only
        return [call("open_passage", 2, passage_id=f"{PREFIX[fid]}-003"),
                call("open_passage", 3, passage_id=f"{PREFIX[fid]}-005"),
                call("ask_oracle", 4, concept="smartphone",
                     where_encountered="a traveller mentioned it")]
    if name == "open_two_cite_edge":
        return [message(contribution("grounded", cited=[f"{PREFIX[fid]}-003"]))]
    if trip == 2:
        return [call("open_passage", 2, passage_id=first),
                call("ask_oracle", 3, concept="smartphone",
                     where_encountered="a traveller mentioned it")]
    if name == "invalid":
        return [message("this is not a contribution")]
    if name == "grounded_with_insufficiency":
        return [message({k: GROUNDED[k] for k in contribution()})]
    if name == "insufficient_null":
        return [message(contribution("insufficient_corpus_basis", cited=[]))]
    return [message(contribution("grounded", cited=[first]))]


def editor_output(editor_input_text, violations=()):
    """A valid Editor output built from the input the Editor actually received, then any named
    violations applied (c1–c9: one per code check; 'unparseable')."""
    if "unparseable" in violations:
        return "this is not an editor output"
    inp = json.loads(editor_input_text)
    figs = inp["figures"]
    would_reject = {h["figure_id"] for h in inp["host"]["figures"] if h["would_reject"]}
    contributed = [f for f in figs if f["outcome"] == "contributed"]
    c_ids = [f["figure_id"] for f in contributed]
    degraded = len(contributed) < len(figs)
    out = {
        "audit": {
            "figures": [{
                "figure_id": f["figure_id"], "reason": "probe",
                "answer_class": "answered" if f["outcome"] == "contributed" else "not_contributed",
                "evidence": [{"passage_id": p["passage_id"], "note": "probe", "verdict": "supports"}
                             for p in f.get("cited_passages", [])],
                "gate_check": ({"reason": "probe", "borne_out": False}
                               if f["figure_id"] in would_reject else None),
                "modern_knowledge": []} for f in figs],
            "disagreements": [{"about": "probe", "figures": c_ids[:2], "kind": "normative"}],
            "consensus": {"note": "probe", "counterfeit": False}},
        "synthesis": {
            "rationale": "probe", "disposition": "balanced_split", "answer": "probe answer",
            "shortfall": None,
            "convergence": [{"point": "probe", "figures": c_ids[:1]}],
            "unresolved": [{"point": "probe", "figures": c_ids[:2], "kind": "normative"}],
            "historical_citations": [{"figure_id": f["figure_id"],
                                      "passage_id": f["cited_passages"][0]["passage_id"],
                                      "supports": "probe"}
                                     for f in contributed if f["cited_passages"]],
            "modern_references": [{"figure_id": f["figure_id"], "bridge_number": e["number"],
                                   "used_for": "probe"}
                                  for f in contributed for e in f["modern_explanations"]
                                  if not e.get("unanswered")],
            "fact_references": [],
            "what_would_change": ["a probe fact"],
            "missing_perspective": "probe: one figure did not contribute" if degraded else None}}
    a, syn = out["audit"], out["synthesis"]
    first_c = next(f for f in a["figures"] if f["answer_class"] != "not_contributed")
    if "c1" in violations:
        a["figures"][0], a["figures"][1] = a["figures"][1], a["figures"][0]
    if "c2" in violations:
        first_c["answer_class"] = "not_contributed"
    if "c3" in violations:
        first_c["evidence"] = []
    if "c4" in violations:
        target = next(f for f in a["figures"] if f["figure_id"] not in would_reject)
        target["gate_check"] = {"reason": "probe", "borne_out": True}
    if "c5" in violations:
        a["disagreements"][0]["figures"] = c_ids[:1]
    if "c6" in violations:
        syn["historical_citations"].append({"figure_id": c_ids[0], "passage_id": "zzz-999",
                                            "supports": "probe"})
    if "c7" in violations:
        syn["modern_references"].append({"figure_id": c_ids[0], "bridge_number": 99,
                                         "used_for": "probe"})
    if "c8" in violations:
        syn["what_would_change"] = []
    if "c9" in violations:
        syn["missing_perspective"] = None if degraded else "probe: nobody was missing"
    return out


def ring_editor_output(editor_input_text, violations=()):
    """A valid token-ring Editor output (6c) built from the ring input the Editor received, then
    any named violations applied: c1–c9 as the hub fake's, c11 (declaration_fit), 'unparseable'."""
    if "unparseable" in violations:
        return "this is not an editor output"
    inp = json.loads(editor_input_text)
    figs = inp["figures"]
    would_reject = {h["figure_id"] for h in inp["host"]["figures"] if h["would_reject"]}
    took_ring_turn = {t["figure_id"] for r in inp["ring"]["rounds"] if r["round"] > 1
                      for t in r["turns"] if t["outcome"] == "contributed"}
    contributed = {t["figure_id"] for r in inp["ring"]["rounds"] for t in r["turns"]
                   if t["outcome"] == "contributed"}
    c_ids = [f["figure_id"] for f in figs if f["figure_id"] in contributed]
    degraded = any(f["outcome"] == "failed" for f in figs)
    out = {
        "audit": {
            "figures": [{
                "figure_id": f["figure_id"], "reason": "probe",
                "answer_class": "answered" if f["figure_id"] in contributed else "not_contributed",
                "evidence": [{"passage_id": p["passage_id"], "note": "probe", "verdict": "supports"}
                             for p in f["cited_passages"]],
                "gate_check": ({"reason": "probe", "borne_out": False}
                               if f["figure_id"] in would_reject else None),
                "modern_knowledge": [],
                "declaration_fit": ({"reason": "probe", "fit": "consistent"}
                                    if f["figure_id"] in took_ring_turn else None)} for f in figs],
            "disagreements": [{"about": "probe", "figures": c_ids[:2], "kind": "normative"}],
            "consensus": {"note": "probe", "counterfeit": False},
            "topology": {"note": "probe", "value": "little_added"}},
        "synthesis": {
            "rationale": "probe", "disposition": "balanced_split", "answer": "probe answer",
            "shortfall": None,
            "convergence": [{"point": "probe", "figures": c_ids[:1]}],
            "unresolved": [{"point": "probe", "figures": c_ids[:2], "kind": "normative"}],
            "historical_citations": [{"figure_id": f["figure_id"],
                                      "passage_id": f["cited_passages"][0]["passage_id"],
                                      "supports": "probe"}
                                     for f in figs if f["cited_passages"]],
            "modern_references": [{"figure_id": f["figure_id"], "bridge_number": e["number"],
                                   "used_for": "probe"}
                                  for f in figs for e in f["modern_explanations"]
                                  if e["returned"].get("status") == "bridged"],
            "fact_references": [],
            "what_would_change": ["a probe fact"],
            "missing_perspective": "probe: one figure failed" if degraded else None}}
    a, syn = out["audit"], out["synthesis"]
    first_c = next(f for f in a["figures"] if f["answer_class"] != "not_contributed")
    if "c1" in violations:
        a["figures"][0], a["figures"][1] = a["figures"][1], a["figures"][0]
    if "c2" in violations:
        first_c["answer_class"] = "not_contributed"
    if "c3" in violations:
        first_c["evidence"] = first_c["evidence"][:-1] or [
            {"passage_id": "zzz-999", "note": "probe", "verdict": "supports"}]
    if "c4" in violations:
        target = next(f for f in a["figures"] if f["figure_id"] not in would_reject)
        target["gate_check"] = {"reason": "probe", "borne_out": True}
    if "c5" in violations:
        a["disagreements"][0]["figures"] = c_ids[:1]
    if "c6" in violations:
        syn["historical_citations"].append({"figure_id": c_ids[0], "passage_id": "zzz-999",
                                            "supports": "probe"})
    if "c7" in violations:
        syn["modern_references"].append({"figure_id": c_ids[0], "bridge_number": 99,
                                         "used_for": "probe"})
    if "c8" in violations:
        syn["what_would_change"] = []
    if "c9" in violations:
        syn["missing_perspective"] = None if degraded else "probe: nobody was missing"
    if "c11" in violations:
        target = next(f for f in a["figures"] if f["figure_id"] in took_ring_turn)
        target["declaration_fit"] = None
    if "c11_extra" in violations:
        target = next(f for f in a["figures"] if f["figure_id"] not in took_ring_turn)
        target["declaration_fit"] = {"reason": "probe", "fit": "consistent"}
    if "c12" in violations:
        a["topology"]["value"] = "some_value"
    return out


EDITOR_LIVE = None  # editor_smoke --live: the real client's create, for the Editor call only


class FakeResponses:
    async def _create(self, **request):
        fmt = request["text"]["format"]["name"]
        fid = None
        if fmt in ("host_triage", "host_classification", "host_cast"):
            fid = fmt  # 8a: each Host call keyed by its format, so errors can target one call
        elif fmt in ("contribution", "ring_turn"):
            author = re.search(r"You are (.+?)\. You answer", request["instructions"]).group(1)
            fid = next(f for f, n in NAMES.items() if n == author)
        elif fmt == "oracle_answer":
            fid = "oracle"
        elif fmt == "detective_output":
            fid = "detective"  # so a case can script its errors and delay (6f.5)
        elif fmt in ("editor_output", "editor_ring_output"):
            fid = "editor"
            if EDITOR_LIVE is not None and fmt == "editor_output":
                return await EDITOR_LIVE(**request)
        elif fmt == "researcher_output":
            fid = "researcher"
        elif fmt == "host_intervention":
            fid = "host_intervention"  # 7c: so a case can script its errors
        outputs_seen = sum(1 for i in request["input"] if i.get("type") == "function_call_output")
        trip = 1 + outputs_seen
        key = (fid, trip)
        attempt = SCENARIO.attempts[key] = SCENARIO.attempts.get(key, 0) + 1
        await asyncio.sleep(SCENARIO.delay.get(fid, 0.01))
        planned = SCENARIO.errors.get(key, [])
        if attempt <= len(planned) and planned[attempt - 1] is not None:
            raise planned[attempt - 1]
        if fmt == "host_triage":
            output = [message(TRIAGE_RESEARCH if SCENARIO.research else TRIAGE)]
        elif fmt == "host_classification":
            SCENARIO.score_calls += 1
            if SCENARIO.score_calls == 1 or SCENARIO.scores_final is None:
                output = [message(score(SCENARIO.scores,
                                        tag="provisional" if SCENARIO.research else None))]
            else:
                output = [message(score(SCENARIO.scores_final, tag="final",
                                        units=SCENARIO.units_final))]
        elif fmt == "researcher_output":
            if outputs_seen == 0:
                SCENARIO.research_tasks += 1
            pre_panel = SCENARIO.research and SCENARIO.research_tasks == 1
            gap_id = re.search(r"The gaps:\n(G\d+):", request["input"][0]["content"]).group(1)
            output = researcher_script(SCENARIO.researcher if pre_panel
                                       else SCENARIO.intervention_researcher, outputs_seen, gap_id)
        elif fmt == "host_intervention":  # 7c: the Host's check after a ring round
            rnd = json.loads(request["input"][0]["content"])["round"]
            answer = SCENARIO.intervention.get(rnd, {"reason": "probe: no present-day gap",
                                                     "intervene": False, "gap": None})
            output = [message(answer)]
        elif fmt == "host_cast":
            output = [message(cast_out(SCENARIO.marcus_weak))]
        elif fmt == "oracle_answer":
            output = [message(ORACLE_ANSWER)]
        elif fmt == "editor_output":
            output = [message(editor_output(request["input"][0]["content"], SCENARIO.editor))]
        elif fmt == "ring_turn":
            turn = ring_turn_default()
            if SCENARIO.ring_figure.get(fid) == "pack_term":  # R11: the pack's term, round 2
                turn["position"] = f"I hold my position: keep {PACK_TERM} away from the mind."
            output = [message(turn)]
        elif fmt == "editor_ring_output":
            output = [message(ring_editor_output(request["input"][0]["content"],
                                                 SCENARIO.editor))]
        elif fmt == "detective_output":  # 6f.5: every run with a valid Editor ends with it
            output = [message(DETECTIVE_OUTPUT)]
        else:
            output = figure_script(SCENARIO.figure.get(fid, "clean"), fid, trip)
        return FakeRaw({"output": output}, request)

    @property
    def with_raw_response(self):
        return SimpleNamespace(create=self._create)


FAKE_CLIENT = SimpleNamespace(responses=FakeResponses())


# ---------------------------------------------------------------- running a case

async def run_case(scenario, on_event=None, configure=None, stance=None):
    """One traced deliberation run. Returns (events, error, run_dir, summary). configure (8b):
    relay's hook on the new trace (a run cap, a role timeout), as run_deliberation's flags use.
    stance (P11-A_02): passed to the run when given; else the run's default."""
    global SCENARIO
    SCENARIO = scenario
    events, error = [], None
    agen = relay(partial(deliberation_run, question=QUESTION,
                         **({} if stance is None else {"stance": stance})), "choir probe (5a)",
                 render=lambda e: e, configure=configure)
    try:
        async for event in agen:
            events.append(event)
            if on_event and on_event(event):
                await agen.aclose()
                break
    except Exception as exc:
        error = repr(exc)
    run_dir = run_folder(events[0].run_id)
    for _ in range(50):  # an aborted run's summary is written by its own finally
        if (run_dir / "summary.json").exists():
            break
        await asyncio.sleep(0.02)
    summary = json.loads((run_dir / "summary.json").read_text())
    return events, error, run_dir, summary


def lane_events(events, fid):
    return [e for e in events if e.figure == fid]


def baseline(run_dir):
    path = run_dir / "baseline.json"
    return json.loads(path.read_text()) if path.exists() else None


def outcomes(run_dir):
    b = baseline(run_dir)
    return {f["figure_id"]: f["outcome"] for f in b["figures"]} if b else None


def failed_class(events, fid):
    return next((e.payload["failure_class"] for e in events
                 if e.type == "figure_failed" and e.figure == fid), None)


def check(cond, msg, misses):
    if not cond:
        misses.append(msg)


# ---------------------------------------------------------------- cases

async def case_0():
    """The client is built with the SDK's retries off and the configured timeout."""
    misses, seen = [], {}

    class Recorder:
        def __init__(self, **kwargs):
            seen.update(kwargs)
            self.responses = None

    real = llm.AsyncOpenAI, llm.load_dotenv, llm._client
    llm.AsyncOpenAI, llm.load_dotenv, llm._client = Recorder, lambda *a, **k: None, None
    try:
        llm.get_client()
    finally:
        llm.AsyncOpenAI, llm.load_dotenv, llm._client = real
    check(seen.get("max_retries") == 0, f"max_retries {seen.get('max_retries')!r} != 0", misses)
    check(seen.get("timeout") == CALLS.timeout_s, f"timeout {seen.get('timeout')!r}", misses)
    return None, misses


async def case_1():
    events, error, run_dir, summary = await run_case(Scenario())
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    check(outcomes(run_dir) == {f: "contributed" for f in CAST}, f"outcomes {outcomes(run_dir)}",
          misses)
    check([e.seq for e in events] == list(range(1, len(events) + 1)), "seq has gaps", misses)
    for e in events:
        if e.role in ("figure", "oracle"):
            check(e.figure in CAST, f"#{e.seq} {e.type} role {e.role} has figure {e.figure!r}",
                  misses)
        else:
            check(e.figure is None, f"#{e.seq} {e.type} role {e.role} has figure {e.figure!r}",
                  misses)
    # The stamp is the right figure, not just present: each figure round trip's raw request
    # was written for that figure, and its file name carries the same lane.
    for e in events:
        if e.type == "round_trip" and e.figure:
            raw = e.payload["raw_file"]
            check(re.match(rf"^\d{{4}}-{e.figure}-{e.role}-rt\d+\.json$", raw) is not None,
                  f"raw file {raw} for lane {e.figure}", misses)
            if e.role == "figure":
                text = (run_dir / "raw" / raw).read_text()
                check(f"You are {NAMES[e.figure]}." in text, f"{raw}: not {e.figure}'s request",
                      misses)
    for name in sorted(p.name for p in (run_dir / "raw").iterdir()):
        lane = next((f for f in CAST if f"-{f}-" in name), None)
        if lane:
            check(re.match(rf"^\d{{4}}-{lane}-(figure|oracle)-", name) is not None,
                  f"raw name {name}", misses)
        else:
            # run-level seats: the Host, the Editor and (6f.5) the Detective
            check(re.match(r"^\d{4}-(host|editor|detective)-", name) is not None,
                  f"raw name {name}",
                  misses)
    labels = [e.figure for e in events if e.figure]
    switches = sum(1 for a, b in zip(labels, labels[1:]) if a != b)
    check(switches > len(CAST), f"lanes did not interleave ({switches} switches)", misses)
    # Baseline tokens and cost equal the lane's round_trip events, figure and Oracle, summed
    # here from the events as streamed (not from the file the orchestrator read back).
    b = baseline(run_dir)
    for f in (b["figures"] if b else []):
        trips = [e.payload for e in events if e.type == "round_trip" and e.figure == f["figure_id"]]
        want = {"round_trips": len(trips),
                **{k: sum(t[k] for t in trips) for k in ("input_tokens", "cached_input_tokens",
                                                         "output_tokens", "reasoning_tokens")},
                "est_cost_usd": round(sum(t["est_cost_usd"] for t in trips), 8)}
        roles = {e.role for e in events if e.type == "round_trip" and e.figure == f["figure_id"]}
        check(roles == {"figure", "oracle"}, f"{f['figure_id']} round-trip roles {roles}", misses)
        check(f["tokens_and_cost"] == want,
              f"{f['figure_id']} baseline {f['tokens_and_cost']} != events {want}", misses)
    return run_dir, misses


async def case_2():
    events, error, run_dir, summary = await run_case(Scenario())
    misses = []
    for fid in CAST:
        others = [f for f in CAST if f != fid]
        forbidden = [*others, *(f"{PREFIX[f]}-0" for f in others),
                     *(f"{PREFIX[f]}marker" for f in others), *(NAMES[f] for f in others)]
        files = [p for p in (run_dir / "raw").iterdir() if f"-{fid}-" in p.name]
        check(len(files) >= 5, f"{fid}: only {len(files)} raw files", misses)
        for p in files:
            text = p.read_text()
            hits = [w for w in forbidden if w in text]
            check(not hits, f"{p.name} contains {hits}", misses)
    return run_dir, misses


async def case_3():
    sc = Scenario(errors={("plato", 1): [err_5xx("0")]})
    events, error, run_dir, summary = await run_case(sc)
    misses = []
    retries = [e for e in events if e.type == "round_trip_retry"]
    check(len(retries) == 1 and retries[0].figure == "plato", f"retries {retries}", misses)
    # 10d: a Retry-After of 0 is shorter than the first step, so the step is used
    check(retries and (retries[0].payload["wait_source"], retries[0].payload["wait_s"])
          == ("config", CALLS.busy_retry_waits_s[0]), f"wait {retries}", misses)
    check(not [e for e in events if e.type == "round_trip_failed"], "a round_trip_failed", misses)
    check(outcomes(run_dir) == {f: "contributed" for f in CAST}, f"{outcomes(run_dir)}", misses)
    check("degraded" not in summary["annotations"], "degraded", misses)
    return run_dir, misses


async def case_4():
    sc = Scenario(errors={("plato", 1): [err_connection(), err_connection()]})
    events, error, run_dir, summary = await run_case(sc)
    misses = []
    retries = [e for e in events if e.type == "round_trip_retry"]
    failed = [e for e in events if e.type == "round_trip_failed"]
    check(len(retries) == 1 and retries[0].payload["wait_s"] == CALLS.retry_wait_s
          and retries[0].payload["wait_source"] == "config", f"retries {retries}", misses)
    check(len(failed) == 1 and failed[0].payload["transient"] is True
          and failed[0].payload["attempts"] == 2, f"failed {failed}", misses)
    check(failed_class(events, "plato") == "transient_exhausted",
          f"class {failed_class(events, 'plato')}", misses)
    check(summary["status"] == "complete" and summary["annotations"].get("degraded") == ["plato"],
          f"status {summary['status']} annotations {summary['annotations']}", misses)
    return run_dir, misses


async def case_5(code="insufficient_quota"):
    sc = Scenario(errors={("plato", 1): [err_quota(code)]})
    events, error, run_dir, summary = await run_case(sc)
    misses = []
    failed = [e for e in events if e.type == "round_trip_failed"]
    check(not [e for e in events if e.type == "round_trip_retry"], "retried the spend cap", misses)
    check(len(failed) == 1 and failed[0].payload["transient"] is False
          and failed[0].payload["code"] == code and failed[0].payload["attempts"] == 1
          and failed[0].payload["status"] == 429, f"failed {failed}", misses)
    # 8b (D1): the account's quota stops the run (budget_exhausted), never a degraded figure
    f = summary["annotations"].get("failure") or {}
    check(summary["status"] == "failed" and "degraded" not in summary["annotations"]
          and f.get("class") == "budget_exhausted" and f.get("source") == "account_quota",
          f"status {summary['status']} failure {f}", misses)
    return run_dir, misses


async def case_5_near():
    """A code that only holds the words is an ordinary 429: retried, and the run goes on."""
    misses = []
    for code in ("project_spend_limit_exceeded_soon", "rate_limit_exceeded", None):
        events, _, run_dir, summary = await run_case(Scenario(errors={("plato", 1): [err_quota(code)]}))
        waits = [e.payload["wait_s"] for e in events if e.type == "round_trip_retry"]
        check(waits == [CALLS.busy_retry_waits_s[0]] and summary["status"] == "complete"
              and "degraded" not in summary["annotations"], f"{code}: waits {waits}, {summary['status']}", misses)
    return run_dir, misses


async def case_sk():
    """S14: a turn that opens and cites a passage of Darwin's whose id holds "sk-". The id is whole in every
    event, the citation check finds it opened, the Detective reads its text, the report names its place."""
    from scripts.run_report import render_run
    from choir.scorecard import build_scorecard
    misses, fid, pid = [], "charles_darwin", "cd-o-sk-00-p1"
    IDS[fid, 1] = pid
    try:
        events, _, run_dir, summary = await run_case(Scenario())
        text = (run_dir / "events.jsonl").read_text(encoding="utf-8")
        opened = [e.payload["passage_id"] for e in lane_events(events, fid) if e.type == "passage_opened"]
        cites = next(e.payload for e in lane_events(events, fid) if e.type == "citation_check")
        check(summary["status"] == "complete" and opened == [pid] and "[redacted]" not in text,
              f"{summary['status']} opened {opened}, masked {text.count('[redacted]')}", misses)
        check(cites["cited"] == [pid] and not cites["cited_not_opened"] and not cites["cited_unknown_ids"],
              f"the citation check: {cites}", misses)
        read = (run_dir / "detective_input.json").read_text(encoding="utf-8")
        check(pid in read and passage_text(fid, 1) in read, "the Detective's input lacks the passage", misses)
        rows = [r for r in next(m for c in build_scorecard(run_dir)["clusters"] for m in c["measures"]
                                if m["key"] == "citations")["breakdown"]["rows"] if r[0] == fid]
        page = render_run(run_dir)
        check([r[2:] for r in rows] == [[pid, "1", "yes"]] and pid in page and "[redacted]" not in page,
              f"the report: {rows}", misses)
    finally:
        IDS.clear()
    return run_dir, misses


async def case_6():
    events, error, run_dir, summary = await run_case(Scenario(figure={"plato": "invalid"}))
    misses = []
    check([e.figure for e in events if e.type == "contribution_invalid"] == ["plato"],
          "no contribution_invalid for plato", misses)
    check(not [e for e in events if e.type == "round_trip_retry"], "retried an invalid answer",
          misses)
    check(failed_class(events, "plato") == "contribution_invalid", "class", misses)
    check(summary["annotations"].get("degraded") == ["plato"], "not degraded", misses)
    return run_dir, misses


async def case_7():
    """Insufficient with nothing missing fails; grounded that says what is missing counts (10d):
    the one flag, on the event, in the baseline, in the Editor input and the Detective's signals,
    and on nobody else's."""
    misses, dirs, flag = [], [], "insufficiency_beside_grounded"
    events, error, run_dir, summary = await run_case(Scenario(figure={"plato": "insufficient_null"}))
    dirs.append(run_dir.name)
    check(failed_class(events, "plato") == "contribution_invalid",
          f"insufficient_null: plato {failed_class(events, 'plato')}, outcomes {outcomes(run_dir)}",
          misses)
    events, error, run_dir, summary = await run_case(
        Scenario(figure={"plato": "grounded_with_insufficiency"}))
    dirs.append(run_dir.name)
    check(summary["status"] == "complete" and "degraded" not in summary["annotations"]
          and outcomes(run_dir) == {f: "contributed" for f in CAST},
          f"grounded: {summary['status']} {outcomes(run_dir)} {error}", misses)
    flags = {e.figure: e.payload.get(flag) for e in events if e.type == "citation_check"}
    check(flags == {f: f == "plato" for f in CAST}, f"citation_check {flags}", misses)
    stored = next((e.payload["contribution"] for e in events
                   if e.type == "contribution" and e.figure == "plato"), {})
    check(stored.get("status") == "grounded" and stored.get("insufficiency")
          == GROUNDED["insufficiency"], f"stored {stored}", misses)
    editor_input = json.loads((run_dir / "editor_input.json").read_text())
    for where, figures in (("baseline", baseline(run_dir)["figures"]),
                           ("Editor input", editor_input["figures"])):
        got = {f["figure_id"]: f["check_flags"].get(flag) for f in figures}
        check(got == {f: True if f == "plato" else None for f in CAST}, f"{where} {got}", misses)
    report = json.loads((run_dir / "detective.json").read_text())
    got = {f: turns[0]["signals"].get(flag) for f, turns in report["figures"].items()}
    check(got == {f: True if f == "plato" else None for f in CAST}
          and report["run_level"]["signals"].get(flag) == 1, f"Detective {got}", misses)
    return " · ".join(dirs), misses


async def case_8():
    sc = Scenario(figure={"plato": "insufficient_no_search",
                          "charles_darwin": "grounded_no_citations"})
    events, error, run_dir, summary = await run_case(sc)
    misses = []
    checks = {e.figure: e.payload for e in events if e.type == "citation_check"}
    want = {"plato": (True, False), "charles_darwin": (False, True),
            "marcus_aurelius": (False, False), "frederick_douglass": (False, False)}
    for fid, (dws, gwc) in want.items():
        got = (checks.get(fid, {}).get("declared_without_search"),
               checks.get(fid, {}).get("grounded_without_citations"))
        check(got == (dws, gwc), f"{fid} flags {got} != {(dws, gwc)}", misses)
    check(outcomes(run_dir) == {f: "contributed" for f in CAST}, "a flag failed a figure", misses)
    b = baseline(run_dir)
    check(b and next(f for f in b["figures"] if f["figure_id"] == "plato")["check_flags"]
          == {"declared_without_search": True, "grounded_without_citations": False},
          "baseline flags", misses)
    return run_dir, misses


async def case_9():
    sc = Scenario(figure={"plato": "invalid", "charles_darwin": "invalid"},
                  delay={"marcus_aurelius": 0.4, "frederick_douglass": 0.4})
    events, error, run_dir, summary = await run_case(sc)
    misses = []
    check(summary["status"] == "failed", f"status {summary['status']}", misses)
    check(error and "ChoirHardFail" in error, f"error {error}", misses)
    check(outcomes(run_dir) == {"marcus_aurelius": "cancelled_by_hard_fail", "plato": "failed",
                                "frederick_douglass": "cancelled_by_hard_fail",
                                "charles_darwin": "failed"}, f"outcomes {outcomes(run_dir)}",
          misses)
    cancelled = {e.figure: e.payload["reason"] for e in events if e.type == "figure_cancelled"}
    check(cancelled == {"marcus_aurelius": "cancelled_by_hard_fail",
                        "frederick_douglass": "cancelled_by_hard_fail"}, f"{cancelled}", misses)
    check(baseline(run_dir) and baseline(run_dir)["run_outcome"] == "hard_fail", "baseline",
          misses)
    return run_dir, misses


async def case_10(runs):
    """Baseline checks over the clean, degraded and hard-fail runs, then a direct double write."""
    misses = []
    for label, run_dir in runs.items():
        events = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]
        path = run_dir / "baseline.json"
        check(path.exists(), f"{label}: no baseline.json", misses)
        named = [e for e in events if e["type"] == "independent_baseline"]
        check(len(named) == 1, f"{label}: {len(named)} independent_baseline events", misses)
        if not (path.exists() and named):
            continue
        check(named[0]["payload"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest(),
              f"{label}: hash differs", misses)
        last_lane = max(e["seq"] for e in events if e.get("figure"))
        check(named[0]["seq"] > last_lane, f"{label}: baseline event before a lane event", misses)
        check(named[0]["role"] == "system" and named[0].get("figure") is None,
              f"{label}: baseline event labelled {named[0]['role']}/{named[0].get('figure')}",
              misses)
    trace = RunTrace()
    trace.write_baseline({"probe": 1})
    try:
        trace.write_baseline({"probe": 2})
        misses.append("a second write_baseline did not raise")
    except RuntimeError:
        pass
    trace.finish("complete")
    return f"{' · '.join(r.name for r in runs.values())} + {trace.run_id}", misses


async def case_11():
    sc = Scenario(delay={f: 0.3 for f in CAST})
    seen = {"n": 0}

    def stop(event):  # leave once the lanes are mid-call
        seen["n"] += event.type == "round_trip" and event.figure is not None
        return seen["n"] >= 2

    events, error, run_dir, summary = await run_case(sc, on_event=stop)
    await asyncio.sleep(0.15)
    misses = []
    check(summary["status"] == "aborted", f"status {summary['status']}", misses)
    file_events = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]
    types = [e["type"] for e in file_events]
    check("run_aborted" in types and "round_trip" not in types[types.index("run_aborted"):],
          "round_trip after run_aborted", misses)
    pending = [t.get_name() for t in asyncio.all_tasks()
               if t.get_name().startswith("lane:") and not t.done()]
    check(not pending, f"lane tasks still pending: {pending}", misses)
    for t in asyncio.all_tasks():  # keep later cases clean even when this one fails
        if t.get_name().startswith("lane:"):
            t.cancel()
    await asyncio.sleep(0.05)
    return run_dir, misses


async def case_12():
    STATE["load_delay"], LOADS[:] = 0.3, []
    ticks = []

    async def ticker():
        while True:
            ticks.append(time.perf_counter())
            await asyncio.sleep(0.05)

    tick_task = asyncio.create_task(ticker())
    try:
        events, error, run_dir, summary = await run_case(Scenario())
    finally:
        tick_task.cancel()
        STATE["load_delay"] = 0.0
    misses = []
    inside = sum(1 for t in ticks if any(s < t < e for s, e in LOADS))
    check(len(LOADS) == 4, f"{len(LOADS)} loads", misses)
    check(inside >= 3, f"only {inside} ticks during the loads", misses)
    bound = [e.payload["load_ms"] for e in events if e.type == "figure_bound"]
    check(len(bound) == 4 and all(ms >= 290 for ms in bound), f"load_ms {bound}", misses)
    return run_dir, misses


async def case_13():
    """A token-ring routing runs the ring, then the token-ring Editor (6c; was 6b's
    editor_not_built, and 5a's topology_not_built). The ring's own cases are ring_run_probe's."""
    events, error, run_dir, summary = await run_case(Scenario(scores=(2, 2, 1, 0, 0)))
    misses = []
    types = [e.type for e in events]
    check("topology_not_built" not in types, "topology_not_built on the live path", misses)
    check(summary["status"] == "complete", f"status {summary['status']}", misses)
    check("outcome" not in summary["annotations"],
          f"outcome {summary['annotations'].get('outcome')}", misses)
    bound = [e.payload for e in events if e.type == "editor_bound"]
    check(len(bound) == 1 and bound[0]["prompt_file"] == "prompts/editor_ring.md",
          f"editor_bound {bound}", misses)
    check(any(e.type == "editor_synthesis" for e in events), "no editor_synthesis", misses)
    check(summary["annotations"].get("topology") == "token_ring", "topology annotation", misses)
    check((baseline(run_dir) or {}).get("topology") == "token_ring", "baseline topology", misses)
    check((run_dir / "ring.json").exists(), "no ring.json", misses)
    rounds = [e.payload["round"] for e in events if e.type == "round_complete"]
    check(rounds == [1, 2], f"rounds {rounds}", misses)
    return run_dir, misses


async def case_14():
    STATE["unbuilt"] = {"plato"}
    try:
        events, error, run_dir, summary = await run_case(Scenario())
    finally:
        STATE["unbuilt"] = set()
    misses = []
    check(failed_class(events, "plato") == "cannot_access_corpus",
          f"plato {failed_class(events, 'plato')}", misses)
    check(summary["annotations"].get("degraded") == ["plato"], "not degraded", misses)
    return run_dir, misses


# ---------------------------------------------------------------- Editor cases (5c, K10)

EDITOR_FILES = ("baseline.json", "editor_input.json", "editor_output.json")
FORBIDDEN_KEYS = {"horizon_reconciliation", "reconciliation", "unbridged", "hits", "merged",
                  "lexical_rank", "semantic_rank", "rrf_score", "instructions", "opened",
                  "candidates", "raw_file"}


def editor_events(events):
    return [e for e in events if e.role == "editor"]


def all_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from all_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from all_keys(v)


def editor_failed(events, summary, run_dir, check_label, misses, error=None):
    """The shared expectation for an Editor failure."""
    inv = [e.payload for e in events if e.type == "editor_invalid"]
    text = json.dumps(inv, ensure_ascii=False)
    check(len(inv) == 1 and check_label in text, f"editor_invalid naming {check_label!r}: {text[:300]}",
          misses)
    check(summary["status"] == "failed", f"status {summary['status']}", misses)
    out = [e.payload for e in events if e.type == "editor_output"]
    check(len(out) == 1 and out[0]["valid"] is False, f"editor_output {out}", misses)
    for name in EDITOR_FILES:
        check((run_dir / name).exists(), f"{name} missing", misses)
    check(not [e for e in events if e.type in ("editor_audit", "editor_synthesis")],
          "audit/synthesis emitted on an invalid output", misses)


async def case_e1():
    events, error, run_dir, summary = await run_case(Scenario())
    misses = []
    ed = editor_events(events)
    check(ed and ed[0].type == "editor_input", f"first Editor event {ed[0].type if ed else None}",
          misses)
    text = (run_dir / "editor_input.json").read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    check(ed and ed[0].payload["sha256"] == sha, "editor_input hash differs from the file", misses)
    bound = next((e for e in ed if e.type == "editor_bound"), None)
    check(bound and bound.payload["input_sha256"] == sha, "editor_bound input hash", misses)
    trip = next((e for e in ed if e.type == "round_trip"), None)
    sent = json.loads((run_dir / "raw" / trip.payload["raw_file"]).read_text())["request"] if trip else None
    check(sent and sent["input"][0]["content"] == text, "the request did not carry the file's exact text",
          misses)
    check(sent and [i["content"] for i in sent["input"][1:]] == ["Detail level: one_paragraph"],
          "after the file, the request carries something other than the level's line", misses)
    order = [e.type for e in ed]
    check(order[:3] == ["editor_input", "editor_bound", "round_trip"], f"order {order}", misses)
    return run_dir, misses


CAPTURED = {}


async def case_e2():
    real = editor.compile_editor_input

    def capture(*args):
        CAPTURED["args"] = copy.deepcopy(args)
        return real(*args)
    editor.compile_editor_input = capture
    try:
        events, error, run_dir, summary = await run_case(Scenario())
    finally:
        editor.compile_editor_input = real
    misses = []
    first = editor.serialise(real(*copy.deepcopy(CAPTURED["args"])))
    second = editor.serialise(real(*copy.deepcopy(CAPTURED["args"])))
    check(first == second, "two compiles of the same inputs differ", misses)
    check(first.encode("utf-8") == (run_dir / "editor_input.json").read_bytes(),
          "a recompile differs from the written file", misses)
    return run_dir, misses


async def case_e3():
    sc = Scenario(figure={"plato": "open_two_cite_edge", "charles_darwin": "invalid"})
    events, error, run_dir, summary = await run_case(sc)
    misses = []
    text = (run_dir / "editor_input.json").read_text(encoding="utf-8")
    inp = json.loads(text)
    blocks = {f["figure_id"]: f for f in inp["figures"]}
    plato = blocks.get("plato", {})
    cited = plato.get("cited_passages", [])
    check([p["passage_id"] for p in cited] == ["pla-003"], f"plato cited {cited}", misses)
    neighbours = [(n["side"], n["passage_id"]) for p in cited for n in p["context_neighbours"]]
    check(neighbours == [("before", "pla-002")], f"neighbours {neighbours} (pla-004 is book 2)",
          misses)
    check("pla-005" not in text, "an opened-but-uncited passage reached the Editor input", misses)
    check(set(blocks.get("charles_darwin", {})) == {"figure_id", "name", "outcome", "failure_class"},
          f"failed block keys {sorted(blocks.get('charles_darwin', {}))}", misses)
    check(blocks.get("charles_darwin", {}).get("failure_class") == "contribution_invalid",
          "failure class", misses)
    leaked = sorted(set(all_keys(inp)) & FORBIDDEN_KEYS)
    check(not leaked, f"forbidden keys in the Editor input: {leaked}", misses)
    check([f["figure_id"] for f in inp["figures"]] == CAST, "figures not in cast order", misses)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    return run_dir, misses


async def case_e4():
    events, error, run_dir, summary = await run_case(Scenario())
    misses = []
    types = [e.type for e in editor_events(events)]
    check(types[-3:] == ["editor_output", "editor_audit", "editor_synthesis"], f"{types}", misses)
    out = next((e.payload for e in events if e.type == "editor_output"), {})
    check(out.get("valid") is True, f"editor_output {out}", misses)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    check(summary["annotations"].get("disposition") == "balanced_split", "disposition annotation",
          misses)
    check("editor" not in summary["annotations"], "editor: not_built still annotated", misses)
    return run_dir, misses


def editor_check_case(n, violation, **scenario):
    async def run():
        events, error, run_dir, summary = await run_case(Scenario(editor=[violation], **scenario))
        misses = []
        editor_failed(events, summary, run_dir, f"check {n}:", misses)
        return run_dir, misses
    return run


async def case_e8_positive():
    """would_reject names Marcus: a gate_check for him (and only him) passes check 4."""
    events, error, run_dir, summary = await run_case(Scenario(marcus_weak=True))
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    audit = next((e.payload for e in events if e.type == "editor_audit"), {})
    gates = {f["figure_id"]: f["gate_check"] is not None for f in audit.get("figures", [])}
    check(gates == {"marcus_aurelius": True, "plato": False, "frederick_douglass": False,
                    "charles_darwin": False}, f"gate checks {gates}", misses)
    return run_dir, misses


async def case_e14():
    events, error, run_dir, summary = await run_case(Scenario(editor=["c5", "c8", "c9"]))
    misses = []
    editor_failed(events, summary, run_dir, "check 5:", misses)
    inv = json.dumps([e.payload for e in events if e.type == "editor_invalid"])
    for label in ("check 5:", "check 8:", "check 9:"):
        check(label in inv, f"{label} not reported", misses)
    return run_dir, misses


async def case_e15():
    events, error, run_dir, summary = await run_case(Scenario(editor=["unparseable"]))
    misses = []
    editor_failed(events, summary, run_dir, "H4:", misses)
    check(not [e for e in events if e.type == "round_trip_retry"], "retried an unparseable output",
          misses)
    check(len([e for e in events if e.type == "round_trip" and e.role == "editor"]) == 1,
          "more than one Editor call", misses)
    return run_dir, misses


async def case_e16():
    events, error, run_dir, summary = await run_case(Scenario(errors={("editor", 1): [err_5xx("0")]}))
    misses = []
    retries = [e for e in events if e.type == "round_trip_retry"]
    check(len(retries) == 1 and retries[0].role == "editor", f"retries {retries}", misses)
    out = next((e.payload for e in events if e.type == "editor_output"), {})
    check(out.get("valid") is True and summary["status"] == "complete",
          f"editor_output {out} status {summary['status']}", misses)
    return run_dir, misses


async def case_e17():
    misses, dirs = [], []
    events, error, run_dir, summary = await run_case(Scenario(figure={"plato": "invalid"}))
    dirs.append(run_dir.name)
    synth = next((e.payload for e in events if e.type == "editor_synthesis"), {})
    check(summary["status"] == "complete" and summary["annotations"].get("degraded") == ["plato"],
          f"degraded run status {summary['status']} {error}", misses)
    check(bool(synth.get("missing_perspective")), "no missing_perspective on a degraded run", misses)
    audit = next((e.payload for e in events if e.type == "editor_audit"), {})
    plato = next((f for f in audit.get("figures", []) if f["figure_id"] == "plato"), {})
    check(plato.get("answer_class") == "not_contributed" and plato.get("evidence") == [],
          f"plato audit {plato}", misses)
    events, error, run_dir, summary = await run_case(Scenario(figure={"plato": "invalid"},
                                                              editor=["c9"]))
    dirs.append(run_dir.name)
    editor_failed(events, summary, run_dir, "check 9:", misses)
    return " · ".join(dirs), misses


async def case_e18():
    misses, dirs = [], []
    events, error, run_dir, summary = await run_case(
        Scenario(figure={"plato": "invalid", "charles_darwin": "invalid"},
                 delay={"marcus_aurelius": 0.4, "frederick_douglass": 0.4}))
    dirs.append(run_dir.name)
    check(summary["status"] == "failed" and not editor_events(events),
          f"hard fail: status {summary['status']}, Editor events {len(editor_events(events))}",
          misses)
    check(not (run_dir / "editor_input.json").exists(), "editor_input.json on a hard fail", misses)
    events, error, run_dir, summary = await run_case(Scenario(scores=(2, 2, 1, 0, 0)))
    dirs.append(run_dir.name)
    output = [e.payload for e in events if e.type == "editor_output"]
    check(summary["status"] == "complete" and len(output) == 1 and output[0]["valid"],
          f"token-ring: status {summary['status']}, editor_output {output}", misses)
    return " · ".join(dirs), misses


async def case_17():
    """Decisions K3 as built: Darwin is not a translation. His real Manifest's
    translation_edition.translator is null, and list_my_works() returns it as None."""
    from retrieval.tools import bind_corpus_tools
    manifest = json.loads((hybrid.CORPORA_DIR / "charles_darwin" / "manifest.json").read_text(encoding="utf-8"))
    misses = []
    check(manifest["translation_edition"]["translator"] is None,
          f"Darwin's Manifest translator is {manifest['translation_edition']['translator']!r}",
          misses)
    figure = {**fake_load_figure("charles_darwin", MODEL), "manifest": manifest}
    trace = RunTrace()
    try:
        _, handlers, _ = bind_corpus_tools(figure, MODEL, trace.for_figure("charles_darwin"))
        try:
            works = handlers["list_my_works"]()
        except Exception as error:
            works, misses = None, misses + [f"list_my_works raised {error!r}"]
        if works is not None:
            check(works["translator"] is None, f"translator {works['translator']!r}", misses)
            check(works["author"] == "Charles Darwin", f"author {works['author']!r}", misses)
    finally:
        trace.finish("complete")
    return trace.dir, misses


WORDS = ["governing", "government", "governs", "consciousness", "conscious", "happily",
         "happiness", "relational", "relations", "duties", "dutiful", "running", "generously",
         "generalization", "national", "nationalism", "hopefulness", "hoped", "philosophical",
         "philosophies", "reasonable", "reasoning", "adaptation", "adaptive", "selection",
         "selective", "justified", "justice", "dominating", "domination", "consequences",
         "consequential", "ideals", "idealistic", "agency", "agencies", "meaningfulness",
         "controlling", "controllables", "emergence", "emerging", "variations", "harmonious"]


async def case_18():
    """Decisions K12: the real Horizon pre-flight guard, on a temporary copy of horizons/.
    Figure-agnostic: the subject is the first built figure in the real roster. Three checks:
    the real tree passes; a missing compiled file refuses; a stale one refuses. Each refusal
    names the figure and records zero model calls."""
    import shutil
    import tempfile
    misses = []
    subject = next(f.figure_id for f in load_roster() if f.corpus == "built")
    run_dirs = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "horizons"
        shutil.copytree(horizon.HORIZONS_DIR, root)

        async def attempt(label):
            scenario = Scenario()
            deliberation.horizon_preflight = lambda: _real_horizon_preflight(root)
            try:
                events, error, run_dir, summary = await run_case(scenario)
            finally:
                deliberation.horizon_preflight = lambda: None
            run_dirs.append(run_dir)
            return error, sum(scenario.attempts.values()), summary

        error, calls, summary = await attempt("current")
        check(error is None and summary["status"] == "complete",
              f"current tree: expected a complete run, got {error} / {summary['status']}", misses)

        compiled = horizon.compiled_path(root, subject)
        saved = compiled.read_bytes()
        compiled.unlink()
        error, calls, summary = await attempt("missing")
        check(error is not None and "RuntimeError" in error and subject in error
              and "no compiled file" in error,
              f"missing: expected RuntimeError naming {subject}, got {error}", misses)
        check(calls == 0, f"missing: {calls} model calls recorded", misses)
        check(summary["status"] == "failed", f"missing: status {summary['status']}", misses)
        compiled.write_bytes(saved)

        lineage = sorted((root / "lineages").glob("*.json"))[0]
        data = json.loads(lineage.read_text(encoding="utf-8"))
        data["senses"][-1]["label"] += " (probe)"  # any source change makes it stale
        lineage.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        error, calls, summary = await attempt("stale")
        check(error is not None and "RuntimeError" in error and subject in error
              and "stale" in error,
              f"stale: expected RuntimeError naming {subject} as stale, got {error}", misses)
        check(calls == 0, f"stale: {calls} model calls recorded", misses)
        check(summary["status"] == "failed", f"stale: status {summary['status']}", misses)
    return " · ".join(d.name for d in run_dirs), misses


async def case_15():
    """The stemmer under threads: every result equals the single-threaded one."""
    import random
    rng = random.Random(5)
    texts = [" ".join(rng.choice(WORDS) for _ in range(rng.randint(3, 12))) for _ in range(200)]
    expected = [bm25.analyse(t) for t in texts]
    mismatches, errors = [0], []
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)  # switch threads as often as possible: provoke any race

    def worker(barrier, order):
        barrier.wait()
        for i in order:
            try:
                if bm25.analyse(texts[i]) != expected[i]:
                    mismatches[0] += 1
            except Exception as error:
                errors.append(repr(error))
    try:
        for trial in range(20):
            barrier = threading.Barrier(8)
            threads = [threading.Thread(target=worker, args=(barrier, rng.sample(range(200), 200)))
                       for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
    finally:
        sys.setswitchinterval(interval)
    misses = []
    check(mismatches[0] == 0, f"{mismatches[0]} stem mismatches", misses)
    check(not errors, f"{len(errors)} exceptions, e.g. {errors[:2]}", misses)
    return "8 threads × 200 texts × 20 trials", misses


async def case_16():
    """One model owner: loads and searches overlap in time, yet every model call runs on the
    owner thread and no call ever enters while another is inside."""
    STATE["load_delay"] = 0.15
    MODEL.calls, MODEL.overlaps, MODEL.hold_s = [], [], 0.02
    try:
        events, error, run_dir, summary = await run_case(Scenario())
    finally:
        STATE["load_delay"], MODEL.hold_s = 0.0, 0.003
    misses = []
    threads = {name for _, name in MODEL.calls}
    check(MODEL.calls and all(name.startswith("model_") for name in threads),
          f"model calls on threads {sorted(threads)}", misses)
    check(not MODEL.overlaps, f"{len(MODEL.overlaps)} overlapping entries {MODEL.overlaps[:3]}",
          misses)
    check(outcomes(run_dir) == {f: "contributed" for f in CAST}, f"outcomes {outcomes(run_dir)}",
          misses)
    kinds = {what for what, _ in MODEL.calls}
    check(kinds == {"encode", "tokenizer"}, f"model calls seen {kinds}", misses)
    return run_dir, misses


async def case_1_repeated(n=20):
    passed, failures = 0, []
    for _ in range(n):
        run_dir, misses = await case_1()
        if misses:
            failures.append(f"{run_dir.name}: {misses[:2]}")
        else:
            passed += 1
    return f"{passed} of {n} passed", ([] if passed == n else failures)


# ---------------------------------------------------------------- 7b.1: the fact pack in the run

PACK_RUNS = {}  # label → (events, run_dir), shared between the R cases


def payloads(events, kind):
    return [e.payload for e in events if e.type == kind]


def pack_view(events):
    ci = payloads(events, "choir_input")
    return ci[0]["fact_pack"]["view_text"] if ci and ci[0]["fact_pack"] else None


async def pack_run(label, scenario):
    if label not in PACK_RUNS:
        events, error, run_dir, summary = await run_case(scenario)
        PACK_RUNS[label] = (events, error, run_dir, summary)
    return PACK_RUNS[label]


async def case_r1():
    """Event order: provisional score → research → final score → cast → choir_input (with pack)
    → fact_pack_shown → the first figure turn."""
    events, error, run_dir, summary = await pack_run("hub", Scenario(
        research=True, scores=(1, 0, 1, 0, 1), scores_final=(1, 1, 1, 0, 1)))
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    seq = {}
    for e in events:
        key = (e.type, e.payload.get("score_status")) if e.type == "host_scoring" else e.type
        seq.setdefault(key, e.seq)
    research = [e.seq for e in events if e.role == "researcher"]
    first_figure = next(e.seq for e in events if e.role == "figure")
    order = [seq.get(("host_scoring", "provisional")), min(research), max(research),
             seq.get(("host_scoring", "final")), seq.get("host_cast"), seq.get("choir_input"),
             seq.get("fact_pack_shown"), first_figure]
    check(None not in order and order == sorted(order),
          f"order provisional, research, final, cast, choir_input, shown, figure: {order}", misses)
    check(first_figure == seq.get("fact_pack_shown", 0) + 1,
          "fact_pack_shown is not immediately before the first figure event", misses)
    check(pack_view(events) is not None, "choir_input carries no pack", misses)
    check(payloads(events, "choir_input")[0].get("pack_block_sha256") is not None,
          "choir_input has no pack_block_sha256", misses)
    research_in = payloads(events, "research_input")[0]["input"]
    check([g["text"] for g in research_in["gaps"]] == [RESEARCH_GAP],
          f"the Researcher got gaps {research_in['gaps']} (only needs_research may pass)", misses)
    return run_dir, misses


async def case_r2():
    """Topology from the final score: provisional hub → final ring, and the reverse."""
    misses, where = [], None
    for label, before, after, want in (("ring", (1, 0, 1, 0, 1), (2, 1, 1, 1, 1), "token_ring"),
                                       ("hub_from_ring", (2, 1, 1, 1, 1), (1, 0, 1, 0, 1),
                                        "hub_and_spoke")):
        events, error, run_dir, summary = await pack_run(label, Scenario(
            research=True, scores=before, scores_final=after))
        where = where or run_dir
        rec = payloads(events, "host_decision_record")[0]
        got = (rec["scoring_provisional"]["topology"], rec["scoring"]["topology"],
               summary["annotations"].get("topology"),
               "ring" if payloads(events, "round_complete") else "hub")
        expect = ("hub_and_spoke" if want == "token_ring" else "token_ring", want, want,
                  "ring" if want == "token_ring" else "hub")
        check(got == expect, f"{label}: (provisional, final, decided, ran) {got} != {expect}",
              misses)
        check(summary["status"] == "complete", f"{label}: status {summary['status']} {error}",
              misses)
    return where, misses


async def case_r3():
    """score_change: exactly the changed dimensions, both rationales; [] with "units changed"."""
    events, _, run_dir, _ = PACK_RUNS["hub"]
    misses = []
    change = payloads(events, "host_decision_record")[0]["score_change"]
    want = {"governing_total": [3, 4], "topology": ["hub_and_spoke", "hub_and_spoke"],
            "units": [1, 1], "note": None,
            "dimensions": [{"unit": 0, "dimension": "interpretive_ambiguity", "score": [0, 1],
                            "rationale": ["provisional rationale for interpretive_ambiguity",
                                          "final rationale for interpretive_ambiguity"]}]}
    check(change == want, f"score_change {change}", misses)
    events2, error2, run_dir2, _ = await run_case(Scenario(
        research=True, scores=(1, 0, 1, 0, 1), scores_final=(1, 0, 1, 0, 1), units_final=2))
    change2 = payloads(events2, "host_decision_record")[0]["score_change"]
    check((change2["units"], change2["dimensions"], change2["note"]) == ([1, 2], [], "units changed"),
          f"units changed: {change2} {error2}", misses)
    return run_dir2, misses


async def case_r4():
    """No research: one score (final), no Researcher, no pack, the message is the question alone."""
    events, error, run_dir, summary = await run_case(Scenario())
    misses = []
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    if not payloads(events, "host_decision_record") or not payloads(events, "choir_input"):
        return run_dir, misses + ["no decision record or choir_input: the run did not get there"]
    scorings = payloads(events, "host_scoring")
    check([s["score_status"] for s in scorings] == ["final"], f"scorings {scorings}", misses)
    check(not [e for e in events if e.role == "researcher" or e.type == "fact_pack_shown"],
          "Researcher or fact_pack_shown events without research", misses)
    rec = payloads(events, "host_decision_record")[0]
    check((rec["researcher_status"], rec["research"], rec["scoring_provisional"],
           rec["score_change"]) == (None, None, None, None), "record research fields set", misses)
    check(payloads(events, "choir_input")[0]["fact_pack"] is None, "choir_input has a pack", misses)
    sent = [json.loads((run_dir / "raw" / e.payload["raw_file"]).read_text())["request"]["input"][0]
            for e in events if e.type == "round_trip" and e.role == "figure" and e.payload["trip"] == 1]
    check(len(sent) == 4 and all(m == {"role": "user", "content": CANONICAL} for m in sent),
          "a figure's first message is not the canonical question alone, byte for byte", misses)
    check(all(e.payload["fact_pack_view_sha256"] is None for e in events
              if e.type == "figure_bound"), "figure_bound has a pack hash without a pack", misses)
    return run_dir, misses


async def case_r5():
    """Every lane, hub-and-spoke and every ring round: the same view hash; the message has the view."""
    misses, where = [], None
    for label in ("hub", "ring"):
        events, error, run_dir, summary = PACK_RUNS[label]
        where = where or run_dir
        view = pack_view(events)
        rec = payloads(events, "host_decision_record")[0]
        bound = [(e.figure, e.round, e.payload["fact_pack_view_sha256"]) for e in events
                 if e.type == "figure_bound"]
        hashes = {h for _, _, h in bound}
        check(hashes == {rec["research"]["choir_view_sha256"]},
              f"{label}: figure_bound hashes {hashes} vs record", misses)
        check(hashlib.sha256(view.encode()).hexdigest() == rec["research"]["choir_view_sha256"],
              f"{label}: the view text does not hash to the record's", misses)
        firsts = [(e.figure, e.round, json.loads((run_dir / "raw" / e.payload["raw_file"])
                                                .read_text())["request"]["input"][0]["content"])
                  for e in events if e.type == "round_trip" and e.role == "figure"
                  and e.payload["trip"] == 1]
        rounds = sorted({r or 1 for _, r, _ in bound})  # round_trip events carry no round
        check(len(firsts) == len(bound) and all(m.startswith(CANONICAL) and view in m
                                                for _, _, m in firsts),
              f"{label}: a figure message lacks the view ({len(firsts)} turns)", misses)
        if label == "ring":
            check(rounds == [1, 2], f"ring rounds covered {rounds}", misses)
            views = [json.loads((run_dir / "raw" / e.payload["input_file"]).read_text())
                     ["input"][0]["content"] for e in events if e.type == "turn_view"]
            check(views and all(view in v for v in views),
                  "a ring turn_view input lacks the view", misses)
    return where, misses


async def case_r6():
    """The Oracle's composed input never contains a line of the view text."""
    misses, n, where = [], 0, None
    for label in ("hub", "ring"):
        events, error, run_dir, summary = PACK_RUNS[label]
        where = where or run_dir
        lines = [x.strip() for x in pack_view(events).splitlines() if x.strip()]
        for e in events:
            if e.type == "oracle_request":
                n += 1
                composed = (run_dir / "raw" / e.payload["input_file"]).read_text()
                leaked = [x for x in lines if x in composed or json.dumps(x)[1:-1] in composed]
                check(not leaked, f"{label}: Oracle request {e.payload['number']} "
                                  f"({e.figure}) contains {leaked}", misses)
    check(n >= 4, f"only {n} Oracle requests inspected", misses)
    return where, misses


async def case_r7():
    """ResearchFailed → outcome researcher_failed; the Choir never starts."""
    events, error, run_dir, summary = await run_case(Scenario(research=True, researcher="invalid"))
    misses = []
    check(summary["status"] == "failed", f"status {summary['status']}", misses)
    check(summary["annotations"].get("host_outcome") == "researcher_failed",
          f"host_outcome {summary['annotations'].get('host_outcome')}", misses)
    failed = payloads(events, "researcher_failed")
    check(failed and failed[0]["reasons"] == ["unparseable"], f"researcher_failed {failed}", misses)
    rec = payloads(events, "host_decision_record")
    check(rec and rec[0]["researcher_status"] == "failed" and rec[0]["scoring"] is None
          and rec[0]["scoring_provisional"]["score_status"] == "provisional",
          f"record on failure {rec and {k: rec[0][k] for k in ('researcher_status', 'scoring')}}",
          misses)
    check(not [e for e in events if e.role == "figure" or e.type in ("choir_input",
                                                                     "fact_pack_shown")],
          "the Choir started after a Researcher failure", misses)
    return run_dir, misses


async def case_r8():
    """An identity term in a query: refused, never sent, its text in no Researcher event; and a
    live Researcher with no terms file refuses to start."""
    events, error, run_dir, summary = await run_case(Scenario(research=True, researcher="identity"))
    misses = []
    refused = payloads(events, "research_refused")
    check([r["reason"] for r in refused] == ["identity_term"], f"refusals {refused}", misses)
    check(refused and "query_sha256" in refused[0]["arguments"]
          and "query" not in refused[0]["arguments"], "the refusal records the query", misses)
    check(not payloads(events, "research_query"), "the query reached the search backend", misses)
    # The Researcher's own events and the Host's; call_model's round_trip and tool_result record
    # the model's tool call as it wrote it, and are counted separately below.
    own = [e for e in events if (e.role == "researcher" and e.type not in ("round_trip",
                                                                           "tool_result"))
           or e.type in ("choir_input", "host_decision_record")]
    check(not [e.type for e in own if IDENTITY_TERM in json.dumps(e.payload)],
          "the term appears in a Researcher or Host event", misses)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    elsewhere = sorted(str(f.relative_to(run_dir)) for f in run_dir.rglob("*")
                       if f.is_file() and IDENTITY_TERM.encode() in f.read_bytes())
    CAPTURED["identity_elsewhere"] = elsewhere
    holders = sorted({e.type for e in events if IDENTITY_TERM in json.dumps(e.payload)})
    CAPTURED["identity_event_types"] = holders
    check(set(holders) <= {"round_trip", "tool_result"},
          f"the term is in events other than call_model's own: {holders}", misses)

    import os
    from research.search import ExaSearch
    from research.fetch import ReplayFetch
    saved_env, saved_backends = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS"), host_run_mod.research_backends
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(run_dir / "no-such-terms-file.txt")
    host_run_mod.research_backends = lambda: (ExaSearch(url="http://127.0.0.1:9/never"),
                                              ReplayFetch(RESEARCH_RUN))
    try:
        events2, error2, run_dir2, summary2 = await run_case(Scenario(research=True))
    finally:
        os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_env
        host_run_mod.research_backends = saved_backends
    invalid = payloads(events2, "research_invalid")
    check(invalid and invalid[0]["reasons"] == ["identity_terms_missing"]
          and summary2["annotations"].get("host_outcome") == "researcher_failed",
          f"missing terms: {invalid} {summary2['annotations'].get('host_outcome')}", misses)
    check(not [e for e in events2 if e.role == "researcher" and e.type == "round_trip"],
          "a Researcher model call was made with no terms file", misses)
    return run_dir, misses


async def case_r10():
    """Reconciliation gives the pack's view its own channel, `pack` (7b.2): a modern term only
    the pack carries is no breach with the pack, and is a breach in the same contribution
    without it."""
    misses, where, got = [], None, {}
    for label, scenario in (
            ("with pack", Scenario(research=True, researcher="pack_term",
                                   figure={"plato": "pack_term"})),
            ("without pack", Scenario(figure={"plato": "pack_term"}))):
        events, error, run_dir, summary = await run_case(scenario)
        where = where or run_dir
        check(summary["status"] == "complete", f"{label}: status {summary['status']} {error}",
              misses)
        view = pack_view(events)
        if label == "with pack":
            check(view is not None and PACK_TERM in view, f"the pack lacks {PACK_TERM!r}", misses)
        check(PACK_TERM not in CANONICAL, "the term is in the question", misses)
        rec = next((e.payload for e in events if e.type == "horizon_reconciliation"
                    and e.figure == "plato"), None)
        hits = [h for h in (rec or {}).get("hits", []) if " ".join(h["stems"]) == "social media"
                or h["matched_surface"].lower() == PACK_TERM]
        got[label] = ([h["channels"] for h in hits],
                      [h["matched_surface"].lower() for h in (rec or {}).get("unbridged", [])])
    check(got.get("with pack") == ([["pack"]], []),
          f"with pack: (channels, unbridged) {got.get('with pack')}", misses)
    check(got.get("without pack") == ([[]], [PACK_TERM]),
          f"without pack: (channels, unbridged) {got.get('without pack')}", misses)
    CAPTURED["r10"] = got
    return where, misses


async def case_r11():
    """R10's ring counterpart: the pack-only modern term in a token-ring round 2 turn is no
    breach with the pack, and a breach in the same turn without it."""
    misses, where, got = [], None, {}
    ring = (2, 1, 1, 1, 1)  # total 6: token-ring, provisional and final alike
    for label, scenario in (
            ("with pack", Scenario(research=True, researcher="pack_term", scores=ring,
                                   scores_final=ring, ring_figure={"plato": "pack_term"})),
            ("without pack", Scenario(scores=ring, ring_figure={"plato": "pack_term"}))):
        events, error, run_dir, summary = await run_case(scenario)
        where = where or run_dir
        check(summary["status"] == "complete", f"{label}: status {summary['status']} {error}",
              misses)
        check(bool(payloads(events, "round_complete")), f"{label}: not a token-ring run", misses)
        rec = next((e.payload for e in events if e.type == "horizon_reconciliation"
                    and e.figure == "plato" and e.round == 2), None)
        r1 = next((e.payload for e in events if e.type == "horizon_reconciliation"
                   and e.figure == "plato" and (e.round or 1) == 1), None)
        check(r1 is not None and not [h for h in r1["hits"]
                                      if h["matched_surface"].lower() == PACK_TERM],
              f"{label}: the term already in round 1", misses)
        hits = [h for h in (rec or {}).get("hits", []) if h["matched_surface"].lower() == PACK_TERM]
        got[label] = ([h["channels"] for h in hits],
                      [h["matched_surface"].lower() for h in (rec or {}).get("unbridged", [])])
    check(got.get("with pack") == ([["pack"]], []),
          f"with pack: round 2 (channels, unbridged) {got.get('with pack')}", misses)
    check(got.get("without pack") == ([[]], [PACK_TERM]),
          f"without pack: round 2 (channels, unbridged) {got.get('without pack')}", misses)
    CAPTURED["r11"] = got
    return where, misses


async def case_r12():
    """P10-J: the Researcher's message begins with the UTC date the run began, in both stages, read from
    the trace and recorded as `today`; no other seat is sent it. The run is given a date nothing else
    holds, an hour at which other time zones have another day."""
    from datetime import datetime, timezone
    day, misses = "1987-06-05", []

    def begun(trace):
        trace.started_at = datetime(1987, 6, 5, 23, 30, tzinfo=timezone.utc)
    events, error, run_dir, summary = await run_case(Scenario(
        research=True, scores=(2, 1, 1, 1, 1), scores_final=(2, 1, 1, 1, 1), intervention={1: {
            "reason": "probe: a present-day figure nobody supplied", "intervene": True,
            "gap": "The current rate of the thing the question turns on."}}), configure=begun)
    check(summary["status"] == "complete", f"status {summary['status']} {error}", misses)
    inputs = payloads(events, "research_input")
    check([(i.get("stage", "pre_panel"), i.get("today")) for i in inputs]
          == [("pre_panel", day), ("intervention", day)], f"recorded: {[i.get('today') for i in inputs]}",
          misses)
    seats, told = set(), 0
    for e in (e for e in events if e.type == "round_trip"):
        request = json.loads((run_dir / "raw" / e.payload["raw_file"]).read_text())["request"]
        text = json.dumps(request, ensure_ascii=False)
        if e.role == "researcher":
            told += 1
            check(request["input"][0]["content"].startswith(
                f"Today's date: {day}\n\nThe question (context only; do not research it):\n"),
                f"the message begins {request['input'][0]['content'][:60]!r}", misses)
        else:
            seats.add(e.role)
            check(day not in text and "Today's date" not in text, f"{e.role} was sent the date", misses)
    check(told > 1 and seats >= {"host", "host_intervention", "figure", "oracle", "editor",
                                    "detective"},
          f"{told} Researcher requests; the others called: {sorted(seats)}", misses)
    for e in events:  # nor is it in what is compiled for a seat
        check(day not in json.dumps(e.payload) or e.role == "researcher", f"{e.type} holds the date", misses)
    return run_dir, misses


# 7b.2 stage 1 Part C: the five prompts that change, pinned byte for byte; and 7c stage 1's new
# Host intervention prompt, frozen at that stage's commit. figure_standin.md re-pinned at Phase 9
# step 7: its life line became the code-filled {lived} slot (was 7b515e6f…). Re-pinned at P9-D_12:
# its first line (the STAND-IN header) and the blank after it removed, a {dossier} slot added before
# {lived} (was 51e0345b…).
PROMPTS_7B2 = {
    "figure_standin.md": "c44a5624220adf736fd123232c877651a1553ca7fe9d5e0c0c4ae44590110887",
    "figure_ring.md": "0639ddcfacd31ca5646f75b690f15d7d4143ee8bfadde005aeade89d7d035288",
    # P10-G: the detail level, a grounded turn that says what it did not find, no ids in the answer. Were
    # 82ceadcadb29a21a20d3ca591352bbddd1c19c77eb03935e51bd4f3b1d796cda (hub) and
    # f73b1ac20f3c9350c22b0eb6011c4566b5fc3771a15def7ba8a36c62328b3a5a (ring).
    "editor_hub.md": "a7209938da69278660d9e4c6ae62c3fea3183c6c3e053338a2f72427f1bb6659",
    # P10-J: "up to three further rounds" is "up to two". Was
    # a8abf58ec58f645b581af4aad3baf803fe769594a143671bded91bc30bc3f609. Again P10-J: what no_turn_left
    # means. Was 544b73747f1ac8981e733e4d12822c3c45b36462ea7547f0be80be5b5752d950.
    "editor_ring.md": "20953cbe8bb1af5047d7c6fe864b4a53629759f91067303b97a53a47130959a9",
    "detective.md": "747f692ee27de73ce6fcfc67178ad81ec1149fbb356066643c5ce4d38e90f82c",
    "host_intervention.md": "ced3812d8d0dbbb6b9b091616057d9af7b19a6d8cfe27e14a01185e0920198ae",
    # Phase 9 step 4 (J6 amended): corpus suitability judged with one search's passages. P10-J: section 5,
    # a second four; was 2562d255ca7700476e544614dcf53a6b90cac62a633a25f1b5ec91fef9471f10.
    "host_cast.md": "1f7d4c63a938fefd3c3935dd3898e442c1a7b5c40f9b755b796ed385ea4ead69",
    # P10-J: the date, and newer evidence where the answer could have changed. Adopted only if its live test
    # passes (scripts.researcher_test); at f23351b it was
    # dfa23ffe8b2b4407a415c74bc6b986602073d6bf7b94ea068f5be81e94c065c6.
    "researcher.md": "c95e6414d4280df9119547d1a1ac0b39659c4f03ff3b4be1651aeab8d3566eda",
    # P10-J: a question about the answerer's own life is asked of "each thinker". Adopted by its
    # live test (scripts.triage_replay); at 462e577 it was
    # a60d972af90852758450fe3d9f78fd3de0a631a49e64856cf1279d276c022683. P11-A_02: a `conceptual` posture
    # (label only); was 3abe908be447a76c0025df0b269153ad9ea4a1bcbacfdf048f8177205d75e5bf.
    "host_triage.md": "33e4b724c75f902dd709190df2f89729afb7009bb452232d396c8e543f9037eb",
    # P10-J: new, and adopted. Version 3's prompt, and what each figure was told.
    "detective_ledger4.md": "afbe099131eda129d28025852763eb6224992f6238550b5a4ad89cf5577c7bbd",
    # P11-A_02: new, frozen. The adversarial stance's appendix to the ring prompt.
    "figure_ring_adversarial.md": "012d68c9f5c027a93e9ced4a071f2365e6cd6405903225c8523ca099b520c8b1",
}


async def case_r9():
    """No prompt file changed but those PROMPTS_7B2 pins: every other prompts/*.md hashes as at HEAD,
    and those hash as it says."""
    import subprocess
    misses, root = [], Path(__file__).resolve().parent.parent
    files = sorted((root / "prompts").glob("*.md"))
    for f in files:
        got = hashlib.sha256(f.read_bytes()).hexdigest()
        if f.name in PROMPTS_7B2:
            check(got == PROMPTS_7B2[f.name], f"prompts/{f.name} is not the pinned text", misses)
            continue
        head = subprocess.run(["git", "show", f"HEAD:prompts/{f.name}"], capture_output=True,
                              cwd=root).stdout
        check(hashlib.sha256(head).hexdigest() == got,
              f"prompts/{f.name} differs from HEAD", misses)
    return f"{len(files)} prompt files", misses


# Phase 9 step 7: the filled stand-in prompt of each dated figure, captured before the {lived}
# slot replaced the life line. The slot must change no byte for a figure with recorded dates.
# Douglass's and Darwin's B re-pinned when machine_intelligence.analytical_engine's label lost
# "programmable" (the own-era block gate): that one block line is the only change.
# All four B re-pinned for K17 (coexisting kinds split into their own lineages): the block is one
# line per lineage in lineage-id order, so moved senses reorder Marcus's and Plato's lines (the same
# 51 and 41 lines), and Douglass and Darwin gain the 21 edges the split made visible, losing none.
# Marcus's and Plato's B re-pinned for the tree pass's misfits (2026-12-07): both gain the
# "Aqueducts and harbours" edge line (public_works re-dated to c. 530 BCE; Marcus's replaces
# "Roads and aqueducts"), and Marcus gains "Just war in Roman thought"; no other line changes.
# All four B re-pinned for class round 2's 31 new lineages (2026-12-07): each gains one edge line per
# new lineage it reaches (Marcus 20, Plato 12, Douglass 28, Darwin 27); no line removed or changed.
# A and ring carry no block and are unchanged.
# Marcus's B re-pinned for Mill (O49): his automation edge line reads "watermill" for "mill".
# Douglass's and Darwin's B re-pinned for Wollstonecraft (figure 10): the actuarial label reads 'actuarial' for 'statistical'.
# Marcus's, Douglass's and Darwin's B re-pinned for class round 4 (O55): Marcus gains 4 edge lines;
# Douglass and Darwin gain 6 and change 5 (split or relabelled senses: the written constitution,
# suffrage, the hotel, lawful interest, cooperatives); Plato's B is unchanged.
# Douglass's and Darwin's B re-pinned for pair 4 (O66): the addiction.disease summary drops its later term.
# All twelve re-pinned for P9-D_12: the template's first line and the blank after it removed; each new
# text is the old one minus those two lines, checked byte for byte (D0: the {dossier} slot is empty).
# The four ring ones re-pinned for P10-J: "rounds 2 to 4" reads "rounds 2 to 3"; with the limit put back to
# 4 each is the text it was.
# The four B re-pinned for the tree pass (TREE-12/13): each text outside its own-era block is byte for
# byte the old one; inside, Marcus +13 -4 lines, Plato +8 -2, Douglass +18 -8, Darwin +19 -9 (new
# lineages and senses reach them; edges move to a later sense; rewritten summaries).
# Marcus's, Douglass's and Darwin's B re-pinned again (TREE-14, R2): one line, the messiah summary, reads
# "of the old royal line" for "of David's line" (no figure's name stem in Oracle-bound text).
FILLED_BEFORE_SLOT = {
    "marcus_aurelius/A": "2fc93524a789c87474247ed739b50006da2564bf30c2e918e9ee8656c80f9c3d",
    "marcus_aurelius/B": "f27c063d8951cf77677a718146bb489185d7a7376363ca5bc318d9087c284a05",
    "marcus_aurelius/ring": "23ea8401d75db364d09ea9dcd222a9c2e251295738d5795cfd524dc7f6a6202b",
    "plato/A": "2ffefe81541492fb7724cc7585347edad73c1e870108eda31a50914f8970a106",
    "plato/B": "0d34b74a75b2f15d6dcab5016d7c881e73570ebdef1afc26b06af975a560cc10",
    "plato/ring": "bce2fd54d7ec78e530eea961ecc1e781e068d3d6c2df42726602840dceca26e7",
    "frederick_douglass/A": "e9e20ec940e262334f6d75c82e9e2280273d50c55da7fb474ea0326ce08cdef4",
    "frederick_douglass/B": "03669e89ce1c1609fefffa7fa30618405f0157f42dc2c17169437ad6d7d95554",
    "frederick_douglass/ring": "bad107eda67e59520f227c24b4c964274e34a53282e52f4ebe64231f82bcd9a3",
    "charles_darwin/A": "21e18e49feedaa3ee0f7cc6f305db96483ee2b0fc6917fcc55358a40559811d5",
    "charles_darwin/B": "990d7f74d27ff81245cdd91aed8835f2cc0b0c59c8ab8dcf864013acb5cb1ab1",
    "charles_darwin/ring": "5b75d30f43dba5ee5f536f7bc8d89bbb4e976741e0ae605fd345075c08864b68",
}
UNDATED_LINE = ("The years of your life are not recorded; your writings are taken to date "
                "from about 400 BCE.")


def _filled(manifest, ctx, label):
    """fill_prompt as a run calls it (ring: with fill_ring_prompt), with the breach guard stubbed:
    these cases pin the text; the guard has its own cases (16 here, ring_run_probe 16)."""
    import choir.figure_turn as figure_turn
    appendix = figure_turn.fill_ring_prompt() if label == "ring" else ""
    saved = figure_turn.find_breaches
    figure_turn.find_breaches = lambda *_: []
    try:
        return figure_turn.fill_prompt(manifest, ctx, "A" if label == "ring" else label,
                                       appendix=appendix)
    finally:
        figure_turn.find_breaches = saved


async def case_l1():
    """The four dated figures' filled prompts (A, B, ring) are byte-identical to before the slot.
    Real compiled Horizons, profiles and manifests (the run's load_context, not the fake)."""
    misses = []
    for key, want in FILLED_BEFORE_SLOT.items():
        fid, label = key.split("/")
        text = _filled(oracle.load_manifest(fid), _real_load_context(fid), label)
        check(hashlib.sha256(text.encode("utf-8")).hexdigest() == want,
              f"{key}: filled prompt differs from before the slot", misses)
    return f"{len(FILLED_BEFORE_SLOT)} filled prompts", misses


async def case_l2():
    """An undated profile (Sun Tzu's: lived both null, horizon -400) fills the undated line with
    its horizon year, leaves no placeholder, and never says 'You lived from'. Sun Tzu has no
    compiled Horizon yet, so the profile is set into Marcus's context; condition A."""
    misses = []
    profile = horizon.Profile.model_validate_json(
        (horizon.HORIZONS_DIR / "profiles" / "sun_tzu.json").read_bytes())
    ctx = {**_real_load_context("marcus_aurelius"), "profile": profile}
    text = _filled(oracle.load_manifest("sun_tzu"), ctx, "A")
    check(UNDATED_LINE in text, "the undated line, with 400 BCE, is not in the prompt", misses)
    check("{" not in text and "}" not in text, "an unfilled placeholder remains", misses)
    check("You lived from" not in text, "the dated line appears for an undated figure", misses)
    return "sun_tzu, condition A", misses


# The name stems each built figure's real Manifest gives (Phase 9 step 4): Sun Tzu's from his
# names only; the other seven as before the change.
IDENTITY_STEMS = {
    "aristotle": {"aristotl"}, "carl_jung": {"carl", "jung"}, "charles_darwin": {"charl", "darwin"},
    "frederick_douglass": {"douglass", "frederick"}, "marcus_aurelius": {"aurelius", "marcus"},
    "plato": {"plato"}, "sun_tzu": {"sun", "sunzi", "tzu"},
    "william_shakespeare": {"shakespear", "william"},
    "john_stuart_mill": {"john", "mill", "stuart"},
    "mary_wollstonecraft": {"mari", "wollstonecraft"},
    "jane_austen": {"austen", "jane"},
    "david_hume": {"david", "hume"},
    "confucius": {"confucius", "kong", "qiu"},
    "saint_paul": {"apostl", "paul", "saint"},
    "karl_marx": {"karl", "marx"},
    "adam_smith": {"adam", "smith"},
    "rene_descartes": {"descart", "rene", "rené"},
    "john_locke": {"john", "lock"},
    "immanuel_kant": {"immanuel", "kant"},
    "friedrich_nietzsche": {"friedrich", "nietzsch"},
    "niccolo_machiavelli": {"machiavelli", "niccolo", "niccolò"},
    "thomas_hobbes": {"hobb", "thoma"},
    "benjamin_franklin": {"benjamin", "franklin"},
    "william_james": {"jame", "william"},
    "florence_nightingale": {"florenc", "nightingal"},
    "emma_goldman": {"emma", "goldman"},
    "maria_montessori": {"maria", "montessori"},
    "murasaki_shikibu": {"murasaki", "shikibu"},
}


async def case_l3():
    """Identity stems come from names only, and an Oracle request composed for a cast of every
    built figure passes the guard. The live failure (20261208T120254Z-9fed): Sun Tzu's author
    field put "the", "is" and "to" among the name stems, so the guard raised on every request.
    Real Manifests and Marcus's real context; no model call. The figures come from the roster,
    not from IDENTITY_STEMS, so a new built figure cannot pass unpinned."""
    misses = []
    built = sorted(f.figure_id for f in load_roster() if f.corpus == "built")
    for fid in built:
        if fid not in IDENTITY_STEMS:
            misses.append(f"{fid}: no pinned name stems")
            continue
        got = oracle.identity_stems(oracle.load_manifest(fid), fid)
        check(got == IDENTITY_STEMS[fid], f"{fid}: name stems {sorted(got)}", misses)
    ctx = {**_real_load_context("marcus_aurelius"), "name_stems": oracle.cast_name_stems(built)}
    try:
        prepared = oracle.prepare("artificial intelligence",
                                  "Douglass and Sun Tzu speak of the text of a machine that is "
                                  "said to think.", ctx)
        sent = prepared["composed"]["input"][0]["content"] + prepared["composed"]["instructions"]
        check("[name]" in sent, "the cast's names were not redacted", misses)
        check("the text" in sent, "an ordinary word was redacted as a name", misses)
    except RuntimeError as error:
        misses.append(f"the guard raised: {error}")
    return f"{len(built)} figures", misses


def replay_backends():
    """7b.1: search results and pages from RESEARCH_RUN, never the network."""
    from research.fetch import ReplayFetch
    from research.search import ReplaySearch
    return ReplaySearch(RESEARCH_RUN), ReplayFetch(RESEARCH_RUN)


async def fake_search_corpora(question, roster):
    """Phase 9 step 4: the cast call's corpus search, kept off the fake figures (whose loads
    other cases count). One deterministic passage set per built figure."""
    return {f.figure_id: {"ms": 0.0, "passages": [
        {"passage_id": f"{f.figure_id}-p{n}", "locator": f"probe locator {n}", "source": "both",
         "preview": f"probe passage {n}"} for n in range(1, host_cast.SEARCH_PASSAGES + 1)]}
        for f in roster if f.corpus == "built"}


def install_fakes():
    """Patch in the fake client, figures, Oracle context and model. Returns a restore function."""
    patches = [(llm, "_client", FAKE_CLIENT), (hybrid, "load_figure", fake_load_figure),
               (oracle, "load_context", fake_load_context),
               (deliberation, "horizon_preflight", lambda: None),
               (host_run_mod, "research_backends", replay_backends),
               (detective_input, "_chunks", fake_chunks),
               (vectors, "get_model", lambda: MODEL),
               # C5: call 3's checks and the Horizon pre-flight read the derived four
               (host_cast, "load_roster", lambda *_, **__: list(MACHINE_FOUR)),
               (host_cast, "search_corpora", fake_search_corpora),
               (deliberation, "load_roster", lambda *_, **__: list(MACHINE_FOUR))]
    saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
    for obj, name, value in patches:
        setattr(obj, name, value)

    def restore():
        for obj, name, value in saved:
            setattr(obj, name, value)
    return restore


async def offline() -> int:
    import os
    import tempfile
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # 7b.1: never the real terms
    terms.write_text(f"# probe only\n{IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    restore = install_fakes()
    rows = []

    async def run(label, coro):
        try:
            where, misses = await coro
        except Exception as error:  # a case that crashes is a failing case
            where, misses = None, [f"case raised {error!r}"]
        rows.append((label, where, misses))
        return where

    try:
        await run("0  client: SDK retries off, timeout set", case_0())
        r1 = await run("1  clean run, lanes stamped, baseline = events", case_1())
        await run("2  no cross-talk in lane raw files", case_2())
        await run("3  one transient error, recovered", case_3())
        r4 = await run("4  two transient errors → degraded", case_4())
        await run("5  insufficient_quota: final, no retry", case_5())
        await run("5b project_spend_limit_exceeded: final, no retry", case_5("project_spend_limit_exceeded"))
        await run("5c any other 429, a near miss of the code included: retried as busy", case_5_near())
        await run("6  invalid contribution, never retried", case_6())
        await run("7  insufficient needs a reason; grounded may give one", case_7())
        await run("8  check flags", case_8())
        r9 = await run("9  two failures → hard fail", case_9())
        runs = {k: v for k, v in (("clean", r1), ("degraded", r4), ("hard_fail", r9)) if v}
        await run("10 baseline once, hashed, after lanes", case_10(runs))
        await run("11 abort mid-lane", case_11())
        await run("12 loads off the loop", case_12())
        await run("13 token-ring → the ring, the ring Editor", case_13())
        await run("14 unbuilt corpus → cannot_access_corpus", case_14())
        await run("15 stemmer under threads", case_15())
        await run("17 null translator → list_my_works", case_17())
        await run("18 Horizon pre-flight: passes current, refuses missing/stale", case_18())
        await run("16 one model owner", case_16())
        await run("1×20 case 1 repeated", case_1_repeated())
        await run("E1 input written, hashed, sent verbatim", case_e1())
        await run("E2 compile twice → identical bytes", case_e2())
        await run("E3 input: neighbours, no uncited, no flags", case_e3())
        await run("E4 valid output → audit, synthesis", case_e4())
        await run("E5 check 1: audit ids are the cast", editor_check_case(1, "c1")())
        await run("E6 check 2: not_contributed ⇔ failed", editor_check_case(2, "c2")())
        await run("E7 check 3: evidence = cited", editor_check_case(3, "c3")())
        await run("E8 check 4: gate_check ⇔ would_reject", editor_check_case(4, "c4")())
        await run("E8+ would_reject: gate_check passes", case_e8_positive())
        await run("E9 check 5: ≥2 figures, in cast", editor_check_case(5, "c5")())
        await run("E10 check 6: citations were cited", editor_check_case(6, "c6")())
        await run("E11 check 7: references were bridged", editor_check_case(7, "c7")())
        await run("E12 check 8: what_would_change", editor_check_case(8, "c8")())
        await run("E13 check 9: missing_perspective", editor_check_case(9, "c9")())
        await run("E14 three violations, all reported", case_e14())
        await run("E15 unparseable → invalid, no retry", case_e15())
        await run("E16 one transient error, recovered", case_e16())
        await run("E17 degraded: Editor runs, perspective", case_e17())
        await run("E18 hard fail: no Editor; token-ring: ring Editor", case_e18())
        await run("R1 7b.1 order: score, research, rescore, shown", case_r1())
        await run("R2 topology from the final score (both ways)", case_r2())
        await run("R3 score_change: dimensions; units changed", case_r3())
        await run("R4 no research: one score, no pack, same msg", case_r4())
        await run("R5 one pack hash in every lane and round", case_r5())
        await run("R6 the Oracle never sees the pack", case_r6())
        await run("R7 ResearchFailed → researcher_failed", case_r7())
        await run("R8 identity term refused; terms missing", case_r8())
        await run("R9 prompts: HEAD, or the 7b.2 and 7c pins", case_r9())
        await run("R10 reconciliation: the pack is its own channel", case_r10())
        await run("R11 R10 on a token-ring round 2 turn", case_r11())
        await run("R12 the date: the Researcher's alone, from the trace", case_r12())
        await run("S14 a Darwin id with sk- in it: opened, cited, checked, read, reported", case_sk())
        await run("L1 dated figures: filled prompts as before the slot", case_l1())
        await run("L2 undated figure: the undated line, no placeholder", case_l2())
        await run("L3 name stems: names only; a full cast passes", case_l3())
    finally:
        restore()
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms

    print("\n######## CHOIR PROBE (offline: 0 live calls, no embedding model)")
    for label, where, misses in rows:
        loc = where if isinstance(where, str) else (where.name if where else "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<48} {loc}"
              + (f"\n      {misses}" if misses else ""))
    failed = [" ".join(label.split()) for label, _, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed"))
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
