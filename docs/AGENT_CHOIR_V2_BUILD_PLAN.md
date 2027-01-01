# Agent Choir Studio V2 — Build Plan

> **This is a notebook, not a guide.** It is the phase-by-phase record, plans and results together, and
> parts of it are out of date. For the short version read the [History](HISTORY.md); for what comes next,
> the [Roadmap](ROADMAP.md). It cites older design pages that are now only in the repository's history,
> last at `1ac5f95`.

*The phased, vertical-slice build. Started greenfield; **Phases 0–1 completed 2026-11-12; Phase 2, the keystone, completed
2026-11-21; Phase 3, the Oracle, completed 2026-11-25; Phase 4, the Host, completed 2026-11-26.** Build in
thin, observable slices — each proved by trace evidence before the next begins. This is guidance with
teeth, not a rigid contract; resist building an architecture for imagined future complexity.*

---

## The governing build principle

Start from nothing and build **vertically** — a thin slice through the whole stack — not
horizontally (all schemas, then all agents, then all UI). The machine and the content are
separable problems: the orchestration/retrieval/agent code must be correct **once**, then it
serves all 24 figures identically; the corpora, dossiers and horizons are the same curation act
repeated 24 times. So prove the machine on a handful of figures first, *then* scale content
against a spec that can no longer move under it.

> **The keystone is Phase 2.** V1 gives no cover for it: V1 had no tool-calling and no retrieval
> at all. Every V2 historical turn is an agentic tool-use loop over a real local index. Prove
> that on one figure before building anything on top of it.

```mermaid
flowchart TD
    P0["0 · Bootstrap + API spike"]:::done --> P1["1 · Substrate"]:::done
    P1 --> P2["2 · KEYSTONE<br/>one figure, one real corpus"]:::keydone
    P2 --> P3["3 · Oracle loop"]:::done
    P3 --> P4["4 · Host flow"]:::done
    P4 --> P5["5 · Hub-and-spoke + Editor<br/>+ Editor model test"]:::done
    P5 --> P6["6 · Token-ring<br/>+ Detective and scorecard"]:::done
    P6 --> P7["7 · Researcher + fact freezing<br/>+ the one intervention"]:::done
    P7 --> P8["8 · Failure hardening"]:::done
    P8 --> P9["9 · Scale toward 24<br/>cast-steering checkpoint"]:::donecheck
    P9 --> P10["10 · The deliberation view"]:::done
    P10 --> P11["11 · Regression set +<br/>external trace comparison"]:::done
    P11 --> P12["12 · Behaviour study<br/>a hundred questions"]:::done
    P12 --> P13["13 · V2 closed<br/>and handed on"]:::done
    P13 --> V21["V2.1 · A document<br/>for the panel"]:::done
    V21 --> CLOUD["Next · The cloud"]:::next

    subgraph Machine["Prove the machine — on four figures"]
        P1
        P2
        P3
        P4
        P5
        P6
        P7
        P8
    end

    classDef done fill:#d4edda,stroke:#2e7d32,color:#1b5e20
    classDef next fill:#fff3cd,stroke:#b8860b,color:#5d4200
    classDef key fill:#cfe2ff,stroke:#0b5ed7,color:#052c65,stroke-width:3px
    classDef keydone fill:#d4edda,stroke:#2e7d32,color:#1b5e20,stroke-width:3px
    classDef check fill:#f8d7da,stroke:#b02a37,color:#58151c
    classDef nextcheck fill:#fff3cd,stroke:#b02a37,color:#5d4200,stroke-width:3px
    classDef donecheck fill:#d4edda,stroke:#b02a37,color:#1b5e20,stroke-width:3px
```

Green is done (the thick green box is the keystone), amber is the next slice, and red marks the checkpoint
where cast steering first produces real data; Phase 9, done, keeps its red border. Phases 1–8 run on the machine-proving four;
content scaling waits until the machine can no longer move under it.

---

## Phases

Each phase names the slice and the **trace evidence** that proves it works — because
instrumentation is the product, "done" means the trace shows it, not that the code runs.

**Phase 0 — Bootstrap + API spike.** ✅ **Done 2026-11-12.**
Stand up the repo from commit one: FastAPI skeleton, vanilla frontend shell, `.gitignore`,
`.env.example`, README pointing at this pack, the pack itself (in `docs/`, with the non-technical
glossary at the repo root — Decisions I1, moved to `docs/` 2026-12-14), a minimal test/run path. Set the identity hygiene
(Decisions G) *before the first commit.* Then a **throwaway spike**: prove a tool-calling loop
works against the live API, and verify current model names / API surface / search & tool support
against official docs (Decisions H).
*Trace evidence:* a committed skeleton that runs; a spike log showing one real model→tool→model
round-trip.

*What landed:* identity layers set and tested before commit one (Decisions G, including a
deliberately rejected push); FastAPI app with `/`, `/health` and a test SSE `/stream`; a page
that consumes the stream and closes it explicitly, verified across two runs with no reconnect;
`spikes/tool_loop.py` and its captured `spikes/spike_log.txt`, running `gpt-6-luna` through the
Responses API against a three-passage fake corpus.

*Findings carried forward* — small run, real curriculum:

| Finding | What it means | Where it lands |
|---|---|---|
| The model wrote its own, better, expanded query | The figure chooses what to search; local code only executes | Phase 2 — confirms the tool design |
| A relevant passage sharing no words with the query was never retrieved, and the answer still looked complete | Lexical-only retrieval fails *silently* — thin evidence produces a clean-looking answer | Phase 2 — hybrid retrieval must be shown catching what lexical misses |
| Two runs: different queries, same retrieval, identical answers, both missing the same passage | Consistency across runs measures stability, not correctness | Phase 11 — cross-run comparison must not treat agreement as quality |
| Input tokens grew 89 → 165 within one two-step turn | Context compounds *inside* a figure's turn, not only across rounds | Phase 1 — log tokens per round trip within a turn |
| ~3–5 s per round trip at low effort, on tiny prompts | Up to 4 searches × 4 figures × 4 rounds compounds fast | Phases 1 and 6 — latency per round trip is a first-class trace field |

**Phase 1 — Substrate.**
Schemas, the SSE event model, the trace shape, per-role config (model **and** reasoning effort,
per Decisions H1), and the model-call wrapper built **around a tool-call loop** on the Responses
API (Decisions H2), not V1's single-shot call. The wrapper records tokens and latency for every
round trip *within* a turn, not just per turn — the spike showed that's where growth starts.
*Trace evidence:* a trivial end-to-end event stream writes a well-formed `events.jsonl` and a
`schema_version`-stamped `summary.json`.

✅ **Done 2026-11-12**, in five slices, each proven by its trace before the next began:

| Slice | What landed | Proven by |
|---|---|---|
| 1a | `Event` (trace record = SSE message); `RunTrace` writes each event *before* it's sent; `finish()` in a `finally`, so every run leaves a summary — `complete`, `failed` or `aborted` | A full run (seq 1–5, complete) and a hang-up (client saw 2 events; trace holds 3, ending `run_aborted`) |
| 1b | `core/config.py`: the one place for each role's model and effort; snapshotted into every summary at run start | Changing an effort shows in the next run's summary while earlier summaries are untouched |
| 1c | `call_model()`: async Responses-API tool loop; raw request/response per round trip, then a `round_trip` event; a loud round-trip cap | Live loop answered from a fake corpus; input tokens 89 → 167 (spike: 89 → 165); cap run stopped loudly |
| 1d | Work runs as a task that owns the lifecycle; the SSE generator only relays a live queue, and cancels the task if the client leaves | Events reach the page seconds apart, matching `events.jsonl` field for field; an abort mid-call leaves no round trip after the disconnect |
| 1e | Cache writes priced; client created at server start; one run pattern shared by browser and CLI | Cost maths checked by hand; first event's lag 381 ms → 10 ms |

*Findings carried forward:*

| Finding | What it means | Where it lands |
|---|---|---|
| A browser hang-up raises `CancelledError`/`GeneratorExit`, which bypass `except Exception` | Aborted and failed stay distinct for free — but nothing that awaits may run in a `finally` | Every run generator; checked in code since Phase 8 (`scripts/finally_guard.py`, Decisions N5) |
| Cancelling a stream doesn't cancel the work behind it | Without an explicit cancel, a closed tab keeps making paid calls | `core/runner.py`; Phase 6 especially |
| A cancelled call may still be billed | An aborted run's recorded cost is a **lower bound** | Trace & Instrumentation §5 |
| Code between two `await`s can't be interrupted | Keeps each raw file and its event on the same seq under concurrency — an `await` between them would silently break it | Phase 5 onwards (four figures writing at once) |
| Editor at `high` reasoned for 0 tokens on an easy task | **Effort is a ceiling, not a floor** (Decisions H1) | Phase 5: confirm reasoning-token pricing on a real Editor call |
| Client setup did ~270 ms of blocking work inside the first run | The blocking trap, in miniature; found by the trace | Fixed (lifespan); a pattern to watch for any one-off setup |
| Usage could report impossible token slices | Cost estimation raises rather than misprices | Phase 8: classed `internal_error`, the run failing (Decisions N3) |

**Phase 2 — KEYSTONE: one corpus, end to end.**
Take one machine-proving figure. Acquire → structure-aware chunk → build BM25 + vector + RRF
index → expose the retrieval tools → run **one figure doing a real corpus-grounded agentic turn**
with the full retrieval trace visible.
*Trace evidence:* for one turn, the trace shows the search query, lexical candidates, semantic
candidates, merged/ranked results, passages opened, passages cited — and a contribution grounded
in real cited passages. It should also include at least one case where the semantic list surfaces
a relevant passage the lexical list missed — the Phase 0 failure, now caught. If this feels right,
everything downstream is assembly.

✅ **Done 2026-11-21**, in six slices on Marcus Aurelius, each proven before the next began:

| Slice | What landed | Proven by |
|---|---|---|
| 2a + 2b | Gutenberg #15877 (Long), SHA-256 pinned; Long's apparatus stripped, including 127 footnotes matched by label; one chunk per numbered section | Deterministic chunks; no section-number gaps; zero contamination hits |
| 2c | Hand-written BM25: Snowball stemming, internal apostrophes kept, per-term breakdown (surface form, tf, IDF, contribution) | Hand arithmetic matched to 5 dp; "governing one's own mind" reaches I.1 via *government → govern* |
| 2d | B4 resolved: `bge-small-en-v1.5` via `sentence-transformers`, pinned revision, every setting asserted at load; `max_words` 380 plus a semicolon fallback; vector cache keyed on content and model | 0 of 504 chunks over 512 model tokens; self-match at cosine 1.0; a stale cache names the key that changed |
| 2e | RRF (k 60, depth 8); per-turn bound tools with budgets enforced in code; `corpus_search` events naming raw candidate lists; embedding and retrieval config in the run snapshot | RRF hand arithmetic to 6 dp; three refusals logged and the run still `complete`; no route to another figure's data |
| 2f | Structured contribution; stand-in prompt (not a dossier, E1); deterministic citation checks; three live turns | 9 calls, ~$0.0015 in total; every citation opened first; **V.36, surfaced only by the semantic list, opened and cited** |

*Owner judgements recorded* — the trace can show what was retrieved; only a reader can say what
is relevant:

- **IX.15 is relevant** to "governing one's own mind" (2d): no BM25 match, vector #5. With I.1 —
  BM25 #7, vector #319 — it is the first entry for the Phase 11 regression set.
- **Run 1's four citations each support their claims** (2f): the first human-verified grounded turn.
- **Run 2's `grounded` is fair** (2f): "I cannot prescribe a financial strategy from these writings"
  is the evidence boundary working, and the move into the nature of wealth is a legitimate extension.

*Findings carried forward:*

| Finding | What it means | Where it lands |
|---|---|---|
| The possessive remnant `s` (df 61) carried IDF ≈ 2.1 | Rarity weighting only suppresses junk that is *common*; tokeniser choices need probing on real text | Fixed in 2c; Phase 9 for every corpus |
| The library's recorded model revision only echoes the requested string | A check against an echoed value verifies nothing | Revision read from the commit-named cache folder; a pattern for every verification |
| One 420-word sentence (I.17) measured 523 tokens; restoring 380 words also split IX.9, X.8 and X.33 | Chunk limits come from the model, but the word rule stays model-independent, with a token gate at embed time | Phase 9 chunking per corpus |
| Archaic forms split into misleading pieces (*doth* → `dot` + `##h`) and never match modern forms lexically | Period English costs on both retrieval paths | Retrieval quality, Phase 9 |
| Dropping the query instruction moves ranks materially (IX.15 #5 → #1, X.2 #8 → #24) | A silent setting with real effects; kept as documented (B4) | Phase 11 regression set |
| The vector top 8 spans ~0.03 cosine; the 14-word I.1 ranks vector #319 | Cosines carry little meaning beyond rank; very short chunks embed weakly; each path misses what the other finds | Supports RRF on ranks; Phase 9 chunking |
| With 8 merged slots, RRF gives each list ~4 unless items appear in both; deeper lists crowd out single-path catches (2 → 1 → 0 at depths 8 / 15 / 30) | Depth 8 chosen on that evidence | `core/config.py`; re-test against the regression set |
| IX.15 surfaced twice (semantic-only, #7 and #5) and was never opened | A catch can be lost at every stage: retrieved → merged → previewed → opened → cited, and the trace shows which | The figure's open decision is unexplained at low effort (0 reasoning tokens); Phase 11 |
| The figure's queries come from prior knowledge (Stoic vocabulary; "Book 4 Book 6 Book 11") | Memory steers retrieval before any claim is made | Leakage & Detective: distinguish memory used to *search* from memory used to *assert* |
| One search, four opens, zero reasoning tokens in every run at `low` | **Effort is a ceiling** again: the figure stops at *enough*. Not yet evidence of struggling (H1) | Watch from Phase 5, when topology asks more of a figure |
| Runs 1 and 3 shared 7 of 8 merged results and 3 of 4 citations | Stability, not correctness (the Phase 0 warning) | Phase 11 |
| `insufficient_corpus_basis` has no definition: the figure self-assesses "not enough" | Statuses consumed downstream need a checkable criterion, not a qualitative call | **OPEN** — Phases 4–5 (Host framing, Editor disposition) |
| Run 2 answered a neighbouring question and the schema cannot say so | The frame belongs upstream, not in a third figure status | Phase 4 |

*Parked for later phases:* `call_model`'s events carry the role (`figure`) but not which figure —
needed before Phase 5 runs four at once; OpenAI's default response storage is on, and turning it
off changes how reasoning items pass between round trips — revisit before the Researcher
(Phase 7); figure and embedding loads are synchronous — move them off the event loop when the
server runs figures.

**Phase 3 — Oracle loop.**
Add the private Oracle to that one figure: horizon-triggered, budgeted, declared in turn state.
*Trace evidence:* a turn where the figure hits a post-horizon concept, requests a bridge, and the
Oracle call + its effect on reasoning appear in the trace with the corpus-search budget untouched.

✅ **Done 2026-11-25**, in four slices on Marcus Aurelius:

| Slice | What landed | Proven by |
|---|---|---|
| 3a-i | Horizon machinery: shared concept *lineages* of era-specific *senses*, a per-figure *profile*, a deterministic compiler (available / beyond by date / unreached), breach terms, source-hash staleness (Decisions E1) | Hand-computed toy values, including a later sense from another tradition landing in *beyond*; six rejections with clear messages |
| 3a-ii | Marcus's Horizon: 7 traditions, 15 lineages, 58 senses, each sourced; terms matched by stem through BM25's own `analyse()`; `find_breaches()`; an offline coverage probe (`builder` role) | v1 seed left 24 of 34 extracted modern concepts unmapped; after stem matching and evidence-driven content, fresh unseen answers left 11 of 44 |
| 3b | The Oracle as a bound tool: deterministic Horizon lookup, composed input (Decisions C5), name redaction, structured answer, 3-per-turn budget, failure that never fails the figure | 6 live bridges, $0.0014, all `bridged`; the budget refusal shown in the live run (refused before any call); redaction and `repeat_of` shown offline; the simulated failure in both |
| 3c | Oracle wired into the figure turn; prompt guard (Decisions E3); deterministic reconciliation; Horizon-in-prompt run as an A/B | 6 turns, 35 calls, $0.0053. Q1 A asked the Oracle about "phone" before searching; all 5 uses traced to the question and bridge 1; search budget untouched |

Phase 3 live calls in all: 65, about $0.018.

*Owner judgements and contributions recorded:*

- **The Horizon as a shared concept tree** — the owner's proposal, with epoch-grounded senses
  (Galen's circulation, not Harvey's) and access by milieu rather than by corpus. It replaced
  per-figure Horizon lists.
- **"Is it exhaustive enough?"** — the owner's challenge that produced the coverage probe; and the
  owner's catch that the first milieu foregrounded Galen only because the conversation had.
- **The six Oracle explanations are faithful and neutral.** In review, the SSRI bridge read as the
  weakest: it anchors on the humours and opium, not on Galen's own teaching about the nerves.
- **Phase 3 works as intended.** The Q2 answers were *not* read line by line against their bridge,
  so their zero unbridged hits are a method result, not a verified clean (finding below).

*Findings carried forward:*

| Finding | What it means | Where it lands |
|---|---|---|
| Splitting unavailable senses by tradition would make every modern sense "unreached" for a single-tradition figure | Split by date: *beyond* = after the horizon year, anywhere; *unreached* = existed, but not for this figure. Tea (Han China) is the first real unreached sense | `epistemic/horizon.py` |
| While drafting, before the first commit, the first compile flagged 18 ordinary words as modern — among them "nerves" (Galen), "engagement", "interest rates", "usurer", "division of labour" (removed before commit, so not in repo history) | A word modern in one sense is often ancient in another; breach terms must be checked word by word | Every figure's Horizon review, Phase 9 |
| A seed written from imagination left 24 of 34 extracted modern concepts unmapped; evidence-driven content brought fresh answers to 11 of 44 | Seed from evidence, not invention. Several remaining gaps are old words in new senses ("dependence", "alerts"); others are simply unmapped ("clinician", "windfall gains") | Coverage probe per figure, Phase 9 |
| Exact matching missed inflections ("apps", "SSRIs"); acronym plurals don't stem ("SSRIs" stays `ssris`); the tokeniser drops digits | Terms match by stem through BM25's own `analyse()`; acronym plurals are listed in content; terms with digits are rejected | `epistemic/horizon.py` |
| The identity flag catches names, not descriptions: "as one who has ruled Rome these many years" passes; before redaction, a flagged name would have been sent (the only named request ran against a patched call) | Names are redacted to "[name]" in what is sent; descriptions cannot be, so "epoch, not identity" stays a soft barrier | Decisions C5; System §7 |
| No answer came back `cannot_bridge`, not even quantum entanglement | The Oracle's honesty lives in `left_out` more than in refusing | Watch from Phase 5 |
| A bridge hands the figure further modern terms (the SSRI bridge introduced "serotonin", a breach term) | A bridge sanctions every term in the explanation received, not only the concept asked | `choir/reconcile.py` |
| The Horizon's own summary would have put "investors" into the figure's prompt; the guard, specified in the 3c brief, caught it before any run | Our instruments leak too; no figure prompt may contain a breach term | Decisions E3 |
| Q2's request about anxiety as a medical illness looked up as `his` (anxiety is Cicero's word): the Oracle got no sense block, and term matching found nothing in his answer | Old word, new sense, at the lookup layer. A request for a modern sense of one of his words is itself the signal | Parked: `his` lookups send his sense **and** the lineage's later senses |
| Two of condition B's three Oracle requests quote the B block back (Q2 "bodily melancholia"; Q3 debasement); B also searched more (8 searches against A's 4). One run per cell | The seed's wording visibly primes the figure; one run per cell cannot separate the rest from noise | **OPEN** — Decisions E1 |
| "Bridge unused" requires the whole concept phrase to recur: Q3 B's concept, "prices rising and profit from price changes", would need all seven stems in order | Measure uptake by reuse of the explanation's distinctive terms | Parked for the Detective |
| The $0.05 stop for the 3c runs failed silently: it lived in a shell loop | Spend caps belong in the runner, in code | Built in Phase 8: `--run-cap` (Decisions N2) |
| Marcus asked the Oracle before searching (Q1); every turn reasoned for 0 tokens at `low` | The prompt's ordering shapes the turn; effort is a ceiling, again | Watch from Phase 5 |

*Parked for later phases:* `his` lookups to carry the lineage's later senses; uptake measured by
explanation terms; spend caps in the runner (built in Phase 8); a **human-readable Detective report**
rendered from `detective.json` (Leakage & Detective §8); marker-level checking — a candidate is
cosine similarity between a figure's sentences and marker claims using the local embedding model,
to be tested when a trace shows a marker-level leak; the Q2 answers read line by line against
their bridge.

**Phase 4 — Host flow (no Choir yet).**
Framing → triage → archetype → complexity score → topology → cast selection, all rationale to
trace/UI. Cast selection runs degenerate on four figures (selects all four) but emits full
rationale and near-miss structure.
*Trace evidence:* a maths question triaged to `answer_directly`; a real question scored per
dimension with a topology chosen from the locked threshold, and the decision record visible.

✅ **Done 2026-11-26**, in three slices and a calibration. The Host is three structured-output calls
with code between them: **the model judges; code enforces** (Decisions J1). Each call sees only its
own inputs (J2).

| Slice | What landed | Proven by |
|---|---|---|
| 4a | Call 1, triage and framing: four outcomes, each filling only its own fields (code-checked); canonical question and answer criterion (J3); factual posture and gaps, with research need derived in code; `ChoirInput` as the only type that will cross to the Choir; a tripwire on Host vocabulary in the canonical question (J4) | 4 live calls, $0.00087: 17 × 23 → `answer_directly` (391); "How should a person govern their own mind?" → `proceed`; "Should I take the offer?" → `clarify`; "What will the FTSE 100 close at next Friday?" → `reframe_or_reject`. 12 offline cases |
| 4b | Call 2, on the canonical question only: decomposition (single / compound / nested, cycles rejected), one primary and up to two secondary archetypes, five dimensions per unit with the rationale before the score. Code sums, takes the highest unit, applies the threshold and writes the rule (`governing total 6 ≥ 5 → token_ring`); the model has no field for any of it | Boundary 4 → hub-and-spoke, 5 → token-ring, offline; a stability probe of 3 runs per question; one end-to-end run in the browser |
| 4b calibration | Rubric anchors drafted, then calibrated against two blind readers (owner and Claude, Claude's scores sealed before the owner scored); `host_score.md` v2 (J8) | v1: three of the owner's questions scored 5 / 5 / 2 by the owner and 9 / 9 / 7 by the model, every run. v2 on fresh questions: beauty matched the owner exactly on 2 of 3 runs; cross-domain inflation fell from 2 almost everywhere to mostly 0 or 1 |
| 4c | Call 3, on the canonical question, the archetypes and the roster only: every figure assessed before selection (archetype relevance, question fit, corpus suitability), exactly four selected, the panel described. Code records `would_reject`, `gate_unassessable` and `gate_not_applied` (J6) | 6 live calls, $0.0028: Marcus's corpus `strong` for self-governance and `weak` for aesthetic form → `would_reject: ["marcus_aurelius"]`; Darwin `weak` on relevance and fit for self-governance. 43 offline cases; call 3's real request is inspected on every run that makes it, and separate in-memory runs showed the inspection catches three injected leaks |

Phase 4 live calls in all: 53, about $0.024.

*Owner judgements and contributions recorded:*

- **The gate as a prediction, not a shrink.** The owner challenged "four, come what may": if the
  corpus doesn't fit, isn't that telling us something? Kept at exactly four (locked), but the gate's
  verdict is now recorded as `would_reject` and tested against retrieval in Phase 5 (J6).
- **Value conflict means the broad middle.** On the scope of government: "the man in the street with
  another man in the street finds common ground." Tradition-level clash goes to challenge value,
  which stops the same disagreement scoring twice (J8).
- **A domain is a field, not a topic.** The owner read "mental health" as one domain; Claude read
  fact and value as two. Neither reading discriminates; the anchor now counts fields of knowledge.
- **The author doesn't see their own ambiguity.** "Natural law" meant the laws of physics to its
  author; call 1 asked whether it meant moral law. Scoring is the Host's, on the canonical question.
- **Not the arbiter.** "I'm not a supremely qualified ultimate arbiter of this": calibration targets
  convergence between independent readers, and the real test of a routing is topology value in
  Phases 5–6 (A3).
- **Owner verdicts:** all four 4a outcomes right; the 4a answer criterion follows from its canonical
  question with no framing in plain words; 4c's `weak` ratings warranted.

*Findings carried forward:*

| Finding | What it means | Where it lands |
|---|---|---|
| Stable but miscalibrated: v1 scores were identical across runs and consistently above the owner's | Stability is not correctness, again (Phase 0) — now in the Host's own routing | Calibration (J8); the question-bank sweep, parked |
| A model satisfies a naming rule with something that isn't the answer: the cross-domain "name the reversal" test was met with a "mistaken intuition" and with a hypothetical | Rules a model can satisfy by naming are weak constraints | Watch in the sweep |
| Decomposition is not deterministic: "Are pornography and sex work immoral?" came out compound, single, compound | Totals and topology held; unit counts did not | Watch; unit wording is also unchecked ("Are pornography immoral?") |
| On moral questions the model reads "immoral" as ambiguous and challenge value as high; the owner does not | A genuine difference in reading, which two human readers also show; more wording won't settle it | Recorded, not tuned |
| Call 1 widened a question: the entropy question gained "why did the universe begin in a low-entropy state?" | Breaks "resolve wording, not substance", and in one of three scoring runs the added clause became the governing unit (topology unaffected): a triage drift can become a routing drift | Phase 5, with the clarify design |
| Clarify asked for the user's values ("what matters most to you"), and asked two things at once (twice) | A leak path: in Phase 5 a clarification shapes the canonical question, the one thing the Choir sees | Phase 5 clarify design: facts of the situation only; never the user's view |
| Triage deflects the modest questions: the chicken and the commodity question were both answered directly | The low end of the scoring rubric matters less than expected; the case that matters is the modest but deliberable question | Calibration scope |
| The hard triage reasoned more (476 reasoning tokens on the FTSE question against 19–51) | Effort is a ceiling, seen from the other side | Phase 4 evidence for H1 |
| Prompt caching appears only when the stable prefix is long enough: call 2 (~1,400 tokens) cached; call 1 (~830) never; call 3's stable prefix is short because the question precedes the roster | Cacheability depends on prefix length and order | Parked: put the roster before the question in call 3 |
| Archetype relevance can ride a broad label: Douglass `strong` for aesthetic form through Social / Cultural | A broad archetype carries a figure the question doesn't | Phase 9, when cast steering is real |
| No archetype for aesthetics: beauty was classified Scientific / Epistemic every time | A gap in the eight | Note for Phase 9 |
| The Host's model calls take 19–24 s before any deliberation (24 s on a two-call run whose call 2 took 17 s on a four-unit question; 19–21 s on the three-call 4c runs) | The slowest single step built so far | H1 evidence |

*Parked for later phases:* the in-run pause (built once in Phase 5 for the correction boundary, then
reused for clarify and "what do you think?", J7); call 3 caching order; `gate_not_applied` must
depend on whether an unselected figure was available (Phase 9); a `conceptual` value for factual
posture (metaphysics is forced into `normative`; Phase 7); first-person canonical questions ("Should
I…") for the Phase 5 canonical review; a live demo route still spent money on a GET (removed in P10-J); an offline
**question-bank sweep** — a naive generator ("if you could put any questions to a panel of historical
figures…"), the Host run over the bank, reporting topology distribution, stability and decomposition,
**never** used as a calibration reference and never fed back; the **deliberation view** (a chat-like
layout of our own design that never shows a figure seeing what it doesn't: hub-and-spoke as four
private rooms, token-ring round 1 sealed, the Oracle as a private thread, the Host in its own pane;
real cited passages as each figure's voice; no invented quotations; portraits or line drawings, open);
and a **full run report**, rendered by code from one trace with no model call, downloadable as one
self-contained HTML file — replacing the parked "human-readable Detective report".

**Phase 5 — Hub-and-spoke + Editor.**
Wire the four figures in parallel (each independent, private Oracle, no cross-talk), persist the
four as the independent baseline, then the Editor's audit + synthesis.
*Prerequisites, from Phase 4:* corpora, Manifests and compiled Horizons for Plato, Frederick
Douglass and Charles Darwin — Marcus's exist; all three are built (C1–C3, by 2026-11-29). *Moved
in from Phase 4:* the in-run pause, built
once, first for the user correction boundary (Topology & Steering §2), then reused for the clarify
loop and "Before we go on, what do you think?" (Decisions J7). Phase 5 may need to split.
*Trace evidence:* a full hub-and-spoke run; four independent contributions; an Editor synthesis
with disposition label, attribution, distinguished modern/historical citations, and "What would
change the answer?"; a genuine (unstaged) satellite failure handled per the degraded-run rule if
one occurs. Then the **Editor model test** (Decisions H1): the same frozen deliberation
re-synthesised on a stronger tier, the two syntheses compared side by side, and the promotion
decision recorded either way. Also confirm, on the first Editor call that reports
`reasoning_tokens > 0`, that its estimated cost counts reasoning inside output tokens and not on
top — left open in Phase 1, where the demo task was too easy to make the model reason.

✅ **Done 2026-11-30** (flagged by the owner, 2026-12-01). Carried: the Editor's shape to 6e (K20,
L11); a deliberate correction, still proven offline only; and K8's check that no model received
the view, scripted in 6e (`scripts/view_leak_check.py`).

*Plan, agreed 2026-11-26 (Decisions K1–K8). Status 2026-11-30: 5a–5e are committed, and the
content track is complete: C1, the toolkit slice T, C2 and C3, each figure with its corpus,
Horizon and coverage probe. All four corpora pass the token gate. The first live four-figure
runs are made, the first complete one among them; 5d is done, and 5e's pause is built (see
"First live runs" below). The Phase 5 checkpoint's decisions are recorded (below), and its one
live run is made; next is Phase 6.* Two tracks meet
at the first four-figure run.

```mermaid
flowchart LR
    subgraph Content["Content track — one figure at a time"]
        C1["C1 · Darwin"] --> TK["T · toolkit"] --> C2["C2 · Plato"] --> C3["C3 · Douglass"]
    end
    subgraph Machinery["Machinery track"]
        A["5a · four-figure substrate"] --> B["5b · call-1 revision"] --> E["5c · Editor"]
    end
    C3 --> RUN(["First live<br/>four-figure run"])
    E --> RUN
    RUN --> T["5d · Editor model test<br/>offline script"]
    RUN --> P["5e · the pause"]
    class C1,TK,C2,C3,A,B,E done
    class RUN done
    class T done
    class P done
    classDef done fill:#d4edda,stroke:#2e7d32,color:#1b5e20
    classDef next fill:#fff3cd,stroke:#b8860b,color:#5d4200
```

| Slice | What it adds | Decisions |
|---|---|---|
| C1–C3 | Darwin, Plato, Douglass: corpus recipe offloaded, verified, token-gated; profile, lineages, compiled Horizon, coverage probe; roster flips to `built` | K3–K5 |
| 5a | Per-figure event labels; loads off the event loop; `figure_turn` takes `ChoirInput`; `Contribution` schema 2; four concurrent, isolated turns with one logged retry and the degraded / hard-fail rule; the independent baseline persisted; `topology_not_built` for token-ring routings | K1, J10 |
| 5b | One call-1 prompt change: third-person canonical question with situation facts, no widening, one-fact clarify; single-`?` checks in code | K6 |
| 5c | The Editor: composed input, `audit` before `synthesis`, code checks; the first live hub-and-spoke runs | K7, C3 |
| 5d | The Editor model test (H1, H3): the same frozen Editor input on a stronger tier, scored blind side by side, the promotion decision recorded either way | H1 |
| 5e | The in-run pause: correction boundary, then clarify, then "what do you think?" | K8, J7 |

The figures run on the revised stand-in prompt with no own-era Horizon block (K2). The 5e pause
comes last only in order of building: nothing upstream depends on it, and it changes the run
lifecycle once that lifecycle holds four figures.

*Recorded during 5c design (2026-11-26), not yet scheduled:*

- **The Detective has no phase.** Its design is in Leakage & Detective; no phase of this plan builds
  it. It depends on the Editor and runs last in every run (C4), so its natural place is a slice
  straight after 5c/5d. To be settled at the Phase 5 checkpoint. *Settled 2026-11-30 (K19):* it
  closes Phase 6, built with the scorecard.
- **The full run report opens with the question and a scorecard** (owner's requirement): one tile
  per observable, each coloured red / amber / green by a rule in code from a fact in the trace —
  run status, cost and speed against a budget, retrieval discipline (citations never opened,
  declarations without a search), the Editor's evidence verdicts, the Detective's findings by
  grade, gate predictions and steering checks, counterfeit consensus — **with the rule that
  coloured it shown on the tile**. Qualitative observables show their signals coloured and
  labelled *signal, not verdict*; quality itself is shown uncoloured, as "read the synthesis",
  linked to the audit. **No overall run colour and no quality colour** (A3, Topology & Steering
  §13: a scalar quality score is counterfeit certainty one level up). Thresholds are decisions,
  recorded and versioned like rubric anchors. *Placed 2026-11-30 (K19):* built with the Detective
  at the end of Phase 6, its thresholds fixed constants set from runs in both topologies.

*C1 note (2026-11-27):* Darwin's corpus is done — recipe landed, rebuilt byte-identically, token
gate passed, roster flipped to `built` (Decisions K3).

*C1 note (2026-11-28):* Darwin's Horizon is done (Decisions K3, E1). Profile in four traditions;
three lineage fixes a second figure exposed; a blind coverage probe (3 generated questions; 12 live
calls, $0.0068; 45 terms extracted, 39 unmapped); new `climate` and `productivity` lineages, new
senses in `messages_at_distance` (video_call, internet) and `attention` (multitasking); a
self-collision gate that found 5 committed terms matching a figure's own text, now 0 for both
figures (148 and 102 breach sequences); the free re-probe took unmapped 39 → 16. Compiled, `--check`
current.

*C2 note (2026-11-28):* Plato's corpus is done: the recipe was built outside the repo on the kit,
byte-identical on two machines; the token gate passed at 320 words (max 447 tokens); the roster
flipped to `built` (Decisions K4).

*C2 note (2026-11-28, Horizon):* Plato's Horizon is compiled (Decisions K4): horizon year −348,
`greco-roman`. He is the first figure inside a century bracket: three −350 roots dated on Aristotle
re-anchored on earlier sources. The gate, run as evidence, found 554 hits on his own text across 17
terms; a lineage pass (re-date or split where the concept existed for him, re-term or drop where it
did not) took it to 0 for all three figures, with Marcus's and Darwin's breach sets unchanged. The
owner confirmed the window: 13 lineages available at their edges, 4 empty by design; 161 breach
terms. The pre-flight guard is refined and case 18 made figure-agnostic (K12).

*C2 note (2026-11-28, coverage probe):* the probe's extraction prompt now handles BCE horizons and
no longer excludes "antiquity" for any figure (Marcus's probe had been blind to 180–500 CE).
Plato's blind probe: 12 calls, $0.0071; 47 terms, 31 unmapped, most of them broad modern
vocabulary or extractor errors. One lineage grown, `machine_intelligence`; the rest recorded, not
seeded (Decisions K4). C2 is done. Since 2026-11-29 sources come by hand from Project Gutenberg's own rsync host and
the kit never fetches (K14). Douglass (C3) was next; then figures 5–8 (K13).

*C3 note (2026-11-29):* Douglass's corpus is done (Decisions K5): *My Bondage and My Freedom* with
its appendix, *Three Addresses* and two articles; 39 units, 724 chunks at 340 words; the token
gate passed on the owner's machine (max 448 tokens). Provenance decides what is stripped: his
letter inside the Editor's Preface is kept; other people's prefaces and introductions, and all
footnotes, are not; every unit is dated. Claude's verification found two bad cuts that every check
had passed, which led to a kit fix (`ff308fd`, K11); Marcus, Darwin and Plato rebuilt
byte-identical. The roster flip landed one commit late (K18); New Figure now puts it in the
corpus commit.

*C3 note (2026-11-29, Horizon):* horizon year 1895, at death (K15); the same four traditions as
Darwin. Greco-roman was first left out, reading a tradition as schooling, and 22 senses read
unreached. The owner confirmed the window. Blind probe: 13 calls, $0.0057; 41 terms, 23 unmapped.
One lineage grown, `refuge`; re-classified with no calls, unmapped 23 → 21. All four Horizons
recompiled; `horizon_gate --all` 0 hits. Known limit: "refugees" in its 1951 sense is his own word
and is not flagged, one more case for the parked `his`-lookup and marker-level items (Phase 3).
Two rules wait for their own slice before Jung (figure 7): tradition inheritance, and coexisting
kinds as separate lineages (K16, K17). C3 is done, and with it the content track.

*First live runs (2026-11-29 and 30):* `scripts/run_deliberation.py` (`0308198`) runs one
deliberation from the command line, after a no-call `--check` that every built figure loads as a
lane would. Six runs, each run once and none re-run (two more on 2026-11-30, one routed to
token-ring and one answered directly, are owner-reported and not tabled):

| Question, as asked | Host | Outcome | Calls · cost |
|---|---|---|---|
| A path to earning citizenship for immigrants | 8 → token-ring | `topology_not_built` | 3 · $0.0015 |
| A better-paid job, against being happy, marrying and buying a house | 6 → token-ring | `topology_not_built` | 3 · $0.0019 |
| Hours of television a day | clarify: asked for age | ends; clarify is terminal until 5e | 1 · $0.0003 |
| The same, "I am an adult" | 2 → hub-and-spoke | four contributed, all `insufficient_corpus_basis`; Editor invalid (check 4) | 24 · $0.0083 |
| Is 3% a good annual pay rise | 2 → hub-and-spoke | four contributed: Marcus, Plato and Douglass `grounded`, Darwin `insufficient_corpus_basis`; Editor invalid (check 4) | 24 · $0.0095 |
| A split for retirement investments between higher and lower risk | 4 → hub-and-spoke | four contributed, all `insufficient_corpus_basis`; Editor valid, `insufficient_basis` | 26 · $0.0091 |

Both Editor failures were one prompt gap, fixed in `editor_hub.md` v3 and tested by replaying each
run's frozen Editor input: both valid (Decisions K10). The retirement run
(`20261130T121733Z-8ec6`) is the first to complete end to end on v3 with a valid Editor: Phase 5's
main trace evidence, in one trace. Its reconciliation shows the first live breach-term hits:
"portfolio" in Marcus's and Plato's contributions, each accounted for by their own Oracle bridge.

- **Contested questions route to token-ring.** Both tabled ones scored 5 or more, and a third
  (owner-reported) did too; panel-worthy questions wait for Phase 6, and hub-and-spoke is reached
  by narrower ones.
- **Hub-and-spoke questions here asked for a number,** which no corpus supplies: 9 of the 12
  figure turns in the three hub-and-spoke runs declared `insufficient_corpus_basis`, and every
  valid audit judged them honest declines. Three samples.
- **The cast gate's first live tests (J6).** On the pay rise the Host predicted Marcus, Plato and
  Darwin weak: Marcus and Plato came back `grounded`, Darwin declared insufficiency.
- **Every figure asked the Oracle before searching,** in both hub-and-spoke runs (Phase 3's
  ordering pattern), and every figure turn reasoned for 0 tokens at `low`. "Television" has no
  lineage: recorded as a Horizon gap.

*5d (2026-11-30):* the Editor model test is done, and the Editor is not promoted (Decisions H1).
Luna at `max` timed out; Terra and Sol 6.2 were valid on the same frozen input; the owner, reading
blind, preferred Terra's answer; one sample each, to be revisited on token-ring runs.

*5e (2026-11-30, `b0464c6`):* the in-run pause is built (Decisions K8, K6): clarify, the correction
boundary and "what do you think?", answered in the terminal. Live, clarify and the boundary worked;
a deliberate correction, the view question and the figures after a boundary are proven offline only,
because every live question routed to token-ring or was answered directly. A fuller question scores
higher, so the clarify that v3 adds pushes questions towards token-ring.

*The Phase 5 checkpoint (2026-11-30):* five items, four decided and one to run.

- **The Detective and the scorecard** close Phase 6, built together (K19, owner): hub-and-spoke
  gives the Detective too little to read, and token-ring runs give it full test cycles. It is
  replayed over every Phase 6 trace once built, so Phase 6 must record what it will need (see
  Phase 6).
- **`insufficient_corpus_basis`** is defined and stays binary, with no partial form (J10). Of the
  12 figure turns in the hub-and-spoke runs, 9 declared it and every valid audit judged them
  honest, but no independent reader has read them; those questions asked for numbers, which no
  corpus supplies.
- **The Editor** enters Phase 6 as one call; the split is tested on frozen token-ring inputs
  (K20).
- **The sweep** of the owner's questions (K21) was dropped before it ran (owner): one narrow run
  replaced it, and the held-out questions are written on the day Phase 6's prompts are frozen.

*The checkpoint's run (2026-11-30, `20261130T150207Z-0fe6`):* "Should a 30-year-old read fiction or
non-fiction before bed?" scored 2 → hub-and-spoke; 26 calls, $0.011. The boundary was accepted with
Enter, then the view question was asked and answered, and four figure turns and a valid Editor ran
after it: two of 5e's three offline-only paths are now live. A deliberate correction is still
offline only, and that no model received the view is not yet verified (K8). Marcus and Plato
`grounded`, Darwin and Douglass `insufficient_corpus_basis`; the Editor classed Marcus and Plato
`under_declared`, judged the consensus counterfeit and returned `insufficient_basis`; the cast gate's
three predictions were all borne out. Triage flagged a research gap the unbuilt Researcher could not
fill, which broadens J10's finding from numbers to modern facts. The Oracle was asked to explain the
question itself, and one bridge answered it; the reconciliation called every bridge unused while the
Editor named two uses (K22). The Editor took 94.5 s on 12,133 input tokens, against a 180 s request
timeout that token-ring's larger inputs will press.

*Parked at C1 (2026-11-27; updated 2026-11-29):*

- **The gate's selftest** checks live state for Darwin and Marcus only; Plato and Douglass are
  gated by `--all` but absent from the selftest.
- **Lineage data:** `stimulant_drinks.tea` is dated 1658 (an English source) in
  `european-early-modern`, and listed before coffee (1650). To be fixed against a source in a
  lineage pass.

*Banked for later (owner, 2026-11-28):*

- **An architecture page, in Phase 13** (moved by the owner, 2026-11-30, from "after Phase 5": drawn
  earlier it would keep changing). A deterministic/probabilistic split: one-third
  probabilistic above a horizontal line, two-thirds deterministic below. Every role drawn as a
  column straddling the line; the embedding model below the line, labelled "a model, run as a
  function"; a build-time/run-time vertical divider; nested *n* stacks for corpora, indexes,
  profiles and model instances; built components solid, planned ones dashed; a stage stepper
  highlighting and captioning activity. Hand-built SVG in one HTML page, served by GitHub Pages
  from `docs/`, with a static picture and a link in the repo. *Every component inspectable*
  (owner, 2026-11-30), at two levels: what it is, the same for every run (probabilistic or
  deterministic; model and effort; inputs, outputs and what it is never given; its guards; its
  code and the Decisions that shaped it), and what it did in a chosen trace (its events, read
  from the trace: a view, adding nothing). The panels are rendered from a component file (id,
  kind, inputs, outputs, files, config keys, decisions) checked by a script against the code;
  values such as budgets and models are read from the config snapshot, never typed. The trace
  level is designed with the deliberation view, which it overlaps.
- **The deliberation view's seat strip and routing map** (owner, 2026-11-30). Each seat shows
  its model and effort from the trace, as levels (Luna → Terra → Sol, effort as pips); a badge
  marks a seat run above the default, with its price multiplier (Terra 10×, Sol 20×); a promotion
  is shown with the evidence that earned it (H1). The Host's routing is drawn with all its exits
  (answer directly, clarify, reframe or reject, hub-and-spoke, token-ring), the path taken lit and
  the dimension scores and rule beside it. Display only: per-question model choice stays parked
  (A5).
- **A question, not a plan:** how far a self-questioning loop can be automated before its verdicts
  stop agreeing with independent readers. Five seats: (1) an independent question asker, knowing
  nothing of the project; (2) the Choir, unaware it is tested; (3) an analyst proposing lineage
  diffs with sources; (4) an adversarial critic; (5) a judge. Four caveats: (1) prompts separate
  what each model is told, not what it knows, so independence needs different model families,
  which collides with H1; (2) a frozen held-out question set is needed to tell improvement from
  drift; (3) source verification cannot be an LLM, and cross-checking-LLM verification is out of
  scope; (4) the output must be versioned diffs a human merges, so runs stay stateless. See the
  out-of-scope "self-improving / compounding loop" bullet below, which stands: out of scope for V2.
- **A scripted veneer, designed 2026-11-30 (Decisions K23); built with the deliberation view,
  after token-ring traces exist.** Banked by the owner 2026-11-28. Scripted human framing around
  the moments the instrument measures. No model writes it; code fills templates from trace
  fields. Design only: nothing below is built.
  - *Display only:* rendered from the trace in the deliberation view; never enters any model's
    input, the Oracle's included.
  - *Field-driven:* a template says only what a field says; it never reads the prose. Variants
    per template are chosen deterministically by event seq, so a trace always renders the same.
    A template that wants a field nothing else needs is dropped; the field is not added.
  - *Visibly scripted:* styled apart from model text, so it is never mistaken for a figure's words.
    Lines rendered from a figure's own declarations (stance, change of position) are styled as
    declarations: where a declaration and the prose disagree, the veneer shows the contradiction
    and does not smooth it (an input to the Detective, not a defect of the veneer).
  - *Two voices.* **Figure-voiced** lines exist only for the two relations the trace carries: a
    figure asking the Oracle (`oracle_request`), and a figure addressing another figure (direct
    question, answer to a direct question, direct challenge, declared stance) plus the figure's
    own declarations (`changed_position`, withdrawal, `insufficient_corpus_basis`). Only the
    lead-in is scripted; what follows is the model's text, styled as such. Figures never address
    the Host or the Editor: no field carries it (J4). **Narrator** lines (round and seat order, a
    failed seat, the stop reason, the hand-off to the Editor) are neutral modern project
    vocabulary with no period register, because the Host, the Editor and the ring have no corpus.
  - *Sourced per figure, like the Horizon:* lead-in phrases attested in the figure's corpus
    edition (the edition `prompt_edition` names), mined by a deterministic script on the owner's
    machine (corpora never enter the repo), selected and reviewed in the design chat, frozen and
    hashed. Attested is not obligatory: courteous forms only. No phrase may contain the speaker's
    breach terms (`find_breaches`, reused). A fourteenth New Figure step, written when the
    phrase-sourcing slice is designed; the four built figures retrofitted. A slot with no attested
    phrase falls back to the narrator form, and the gap is recorded in the figure's phrase file.
  - *Register varies by speaker, never by addressee.* One set of lead-ins per figure, used for
    every addressee. The addressee contributes only a name form. No deference by rank, era, fame,
    race or sex: who yields to whom is an observable, and a scripted hierarchy would show the
    reader one the run did not produce. This subsumes the earlier exclusion of a gendered debate
    register (a blanket gendered register is unsourced and contradicted by the corpora: Douglass
    at Seneca Falls, *Republic* V; where sourced, as in *Descent*, it is condescension).
  - *Name forms are sourced facts, never computed.* Keyed by (speaker's convention, addressee):
    the speaker's corpus attests the convention (expected, unverified until the miner runs: Darwin
    titles his contemporaries; Plato and Marcus use bare names), and the addressee's profile holds attested name forms per convention.
    Forms stop at a plain social title; rank and reverence are excluded. There is no default
    title: with no sourced form, the bare name. Nothing is inferred from a first name, a pronoun or
    a sex field. (Why sourced: "Miss Austen" was Cassandra, the elder sister; Jane was "Miss Jane
    Austen". A gender rule names the wrong sister.)
  - *Guards, each proven by mutation and restored by hash:* no template contains a literal title
    (titles come only from the name-form table); no template branches on the addressee.
    Reverence in a candidate phrase is a judgement made at selection, not a guard.
  - *School selects register: deferred* until two built figures share a school. With one figure
    per school, the figure's own phrases already set the register. When it comes: sourced from the
    school's texts, in the script only, never in a prompt (a school label in a prompt is the
    general model's idea of the school: leakage); not called "archetype" (taken by the Host, §5).
  - *Needs from token-ring's turn state:* a declared stance toward a named figure (target;
    agrees / disagrees / builds on), justified by the consensus and counterfeit-consensus
    observables, not by the veneer; the direct-question and direct-challenge objects with asker
    and target; the link from an answer to the question it answers; seat order and failed seats
    per round; the stop reason.
  - *Narrator line added 2026-11-30 (owner; Decisions L7):* "X's case rests" on each figure's final
    turn, from the trace: no pronoun, the name form only.
  - *Rejected:* model-generated period phrasing (improv); handwritten pastiche (unsourced);
    persona in prompts (a designed variable, and leakage); building the renderer before
    token-ring (hub-and-spoke has no moments between figures, only the Oracle line); figures
    addressing a "chair" (no field carries it); borrowing the nearest courteous modern form for a
    missing phrase (pastiche by another name); a gender rule for titles.
- **A question, not a plan: the choir as peers** (owner, 2026-11-30). Working *with* the choir,
  not handing it a question: a human seat in the ring. Out of scope for V2 (see below), and V2 is
  its groundwork. Today the design does the opposite on purpose: K8's view question is built to keep
  the owner's view out of every model's input (not yet verified in 0fe6's trace), because the strongest pressure to defer in any room is
  the human in it. What a trustworthy peer needs, V2 supplies: a baseline (the choir without the
  human: token-ring's blind R1) and a measure of drift (the consensus and counterfeit-consensus
  observables, the Detective). Framed as an experiment: the same frozen question with and without
  the human seat; the first observable is movement toward the human's stated position, and
  whether the figure says why (moved by an argument is a peer; moved by presence is a holodeck).
  The larger step is memory: a colleague remembers last week, and V2 forbids cross-run state;
  what a figure may carry forward without becoming a new leak is a V3 design question.
  *Placed 2026-11-30 (owner):* this is V3, a distinct construct sharing V2's apparatus, not a V2
  extension; Phase 13 is the handoff (renumbered from 11 on 2026-12-02 and from 12 on 2026-12-11).
- **A coverage slice and a review model, before Phase 9** (owner, 2026-11-28). Breadth (which
  concepts have lineages) comes from questions, not from figures; figures correct the lineages that
  exist. Proposed: a coverage map of lineages by Library of Congress main class against tradition,
  and a blind probe stratified by class (one builder call per class, naming a domain but no figure,
  year or context; written once, never curated). That changes how E1 generates probes, so it needs
  its own design session. The runs' `unmapped` Oracle lookups are the check. With it, a review
  model that protects the owner's learning: one step at a time while a pattern is new; batched and
  independently verified once it is learned; every surprise surfaced singly.
  *Done 2026-12-05* (`4968f3c`, `adb3b69`, `dee7282`; Decisions O6–O12). The review model
  became O12, rewritten on the owner's input: Claude decides entries, a blind verifier checks
  them, and the owner gets forks and one debrief per slice.
- **Concept normalisation as a model step** (owner, 2026-12-05; coverage slice finding, O11). A
  closed-list classification maps the canonical question's and the figures' Oracle concepts onto
  lineage senses. It is recorded as annotation only: figures see what they saw before, and the
  stem guards stay as the floor. Each unmapped concept becomes evidence for the next class round.
  It needs its own blind checks. *To test:* a local-embedding shortlist, then a model choosing
  one sense or none (an LLM, or a local cross-encoder). A design session after the K16/K17 slice,
  before the first eight-figure live runs. *Rejected in conversation:* the Host neutralising the
  question (cleans the probe, not the figure; against K6).
  *Done 2026-12-07:* the first design failed its test (O31); the redesign, a confirmer behind the
  chooser, passed its one frozen run and is an offline annotation tool, not used in live runs (O35).
- **A second class round, by register** (O11): personal and practical questions as well as
  civic ones, since round 1 by LC class came back civic. Migration administration, unmapped in
  three figures' probes (Douglass, Shakespeare, Aristotle; O20, O29), is its strongest candidate.
  Placement: with the normalisation session.
  *Done 2026-12-08:* GOV.UK and COICOP strata (O34); 31 lineages and three senses, migration
  control among them (O36).
- **Spelled-term recovery** (owner, 2026-12-05; Decisions O18, O20): one-word terms kept out of
  the tree for stem collisions with a figure's own words ("productivity", "sustainability",
  "nationalism", "digitization", "imperialism", "intersectionality", "emissions", "efficiency") can
  return as spelled terms, each still naming its sense at its date and gated over every figure.
  Placement: with the normalisation session, one pass over the tree; the list is settled after
  the normalisation design. *Done 2026-12-07* (O33).
- **Coexisting schools within a lineage** (owner, 2026-12-06; Decisions O25). Jung's window
  showed `talking_cures` ending in cognitive and behavioural therapy (1955), as if it had
  superseded psychoanalysis; `habit.reinforcement` (1938) has the same shape. K17's split, applied
  to schools of thought: each is checked as a chain of supersession, and a school that coexisted
  gets its own lineage. Placement: the same pass, before the first eight-figure live runs.
  *Done 2026-12-07* (O32): `cognitive_therapy` split out; `habit.reinforcement` stays chained.
- **Aristotle's window misfits** (owner, 2026-12-07; Decisions O28). `just_war` has no
  `greco-roman` sense, though Aristotle (Politics I) and Cicero speak of a just war; and
  `infrastructure.public_works`, dated by Roman works (312 BCE), makes "aqueduct" a breach term for
  Plato and Aristotle, though Greek aqueducts are older. Placement: the same pass.
  *Done 2026-12-07* (O32): `infrastructure` resolved; `just_war`'s greco-roman sense is Cicero's,
  so Aristotle's misfit stays, a rule outcome.
- **A fix for the probe generator's repetition** (owner, 2026-12-07; Decisions O29). The step-12
  question generator sends one byte-identical request for every figure, so its sets repeat one
  another (one question verbatim in three figures' sets) and successive probes re-measure the same
  gaps. Step 12 stays a per-figure measurement, read as that; breadth stays with the
  class-stratified probe (O7), which names one domain per call. Placement: designed with the
  second class round, in the same pass.
  *Rejected:* varying step 12's prompt per figure (it brings back the imprinting E1's blind
  generation exists to prevent). *Designed 2026-12-07* (O34): the register round's bank, held out
  before generation, gives step 12 disjoint draws for figures not yet built, from the ninth.
- **The detail dial** (owner, 2026-12-07; agreed in principle). *A plan, not a result.* A
  three-position setting for how much of the deliberation the Editor's answer carries: one
  paragraph (today's behaviour, the default), three paragraphs, a short essay. Editor only: the
  figures, the Researcher and every budget unchanged (rejected: the dial reaching the figures,
  which would shift every measure with length). The levels are defined once in the Editor's
  prompt by what they include; the chosen level is sent as an input item (J9); code records the
  level and the answer's paragraphs and words, as a measure, never a check. A level is a ceiling,
  not a quota: where the deliberation gives less, the Editor writes what there is and declares the
  shortfall in its own field, recorded, never a failure (rejected: raising budgets on thin runs;
  padding). An out-of-enum level is refused before any call, proven by mutation. The browser shows
  a fourth position, "full essay", greyed out and not selectable; the enum stays three values and
  the CLI offers three. *Measures:* Groundedness per level; Claude's prediction (groundedness falls
  as detail rises, most on thin runs) to be sealed before the first runs, the Detective's untraced
  count the check. *Placement:* the next Editor prompt revision, with M9's carried items, before
  Phase 11 freezes its regression set; `--detail` in the CLI then, the slider with the
  deliberation view.
- **A third class round, by figure domain** (owner, 2026-12-08). *A plan, not a result.* Users
  will ask the panel what one roster figure is best placed to answer (Stoicism, evolution, human
  rights), and those are where the Host casts that figure and where modern descendants of the
  figure's own ideas are likeliest to leak (O16). Strata: three per roster figure, all 24, taken
  verbatim and in a fixed order from a register neutral to the project (the subject headings an
  outside catalogue, such as the Library of Congress, attaches to the figure's principal works),
  never written by the owner or Claude. Each question names the domain only: no figure, year or
  context (E1). Round 1's prompt, written once, never curated, a bank held out before generation
  (O34). It grows rows ahead of figures 9–24, so their builds mostly fill columns; and the
  unmapped share in-domain, against the register round's, shows whether the tree is thin
  generally or where the figures stand. *Recorded bias:* coverage is aimed where the roster
  stands, by design, so this round is not read as a sample of everyday questions; the register
  round stays that baseline. *Rejected:* topics written by us (imprinting); topics asked of the
  model or the figures (the probe would measure the model's picture of the figure).
  *Placement:* after the first eight-figure live runs, before figure 9. *Called:* those runs
  found the tree thin by O11's rule (O39). *Added (owner, 2026-12-08):* one stratum that is no
  figure's, "Science fiction", verbatim from the Library of Congress subject headings, for
  imagined precursors: early fiction can put a concept inside a figure's world as imagined
  (Butler's thinking machines, 1863 and 1872, reach Darwin and Douglass; Verne's moon voyage,
  1865; Wells's time machine, 1895). New lineages still enter only by a class round (O6); senses
  on existing lineages go into the same sealed, verified batch, one sourced and widely read work
  per sense, dated by publication, labelled as imagined so the Oracle never reads it as realised.
  *Also for that tree pass:* "AI-assisted" leaves the 2020 sense (O39).
  *Done 2026-12-08 (Decisions O43–O45; `8e5b335`),* with a religion addendum (O44) and Butler's
  imagined sense; Verne and Wells reached the tree as science fiction's own senses, dated by the
  blind settlement (scientific romance, 1886).
- **An `imagined` flag on senses** (owner, 2026-12-08; Decisions O45). The own-era block shows one
  edge per lineage, so an imagined sense can displace a realised one: Darwin's and Douglass's
  `machine_intelligence` edge is Butler's satire, not Babbage's engine. A flag would let the block
  prefer the latest realised sense and show the imagined one beside it. Today "imagined" lives in
  the label alone.
- **Round 3's one-sided senses** (Decisions O45), for the next class round: Claude only, racism
  named (1938), stereotype (1922), sexual selection (1871), the genome (2001), Christendom,
  mindfulness (1979); verifier only, among them human rights (1948), eugenics (1883), the sublime,
  robots (1920), Frankenstein (1818), Sufism, sodomy laws and religious freedom as a right (1786).
- **A late-horizon figure, as a boundary experiment** (owner, 2026-12-07), after the eight. Does a
  figure whose horizon sits inside the model's dense knowledge (death around 1970, say) leak what
  came just after it (the internet, 1969)? The hardest leakage test, because the model knows a
  great deal on both sides of the line. Not a living figure: a living figure has no horizon (K15),
  so the Detective would have nothing to find; and English public-domain texts on Gutenberg rule
  out anyone who wrote late. The shape is wrote early, died late (Bertrand Russell, d. 1970, is an
  example; his works on Gutenberg unchecked). *Why not now:* 34 of the tree's 265 senses are dated
  after 1961 (1962–2020; the smartphone 2007, large language models 2020), and finer dates past a
  figure's horizon change no gate or Detective result for the eight; the unmapped share is missing
  words (everyday digital life, O26), which is coverage work, not dating.
- **Portability, the build's closing phase(s)** (owner, 2026-12-05). First a Mac-to-Mac rebuild
  from the repo and the original texts, proven by identical chunk and Horizon hashes. Then the
  move to GCP, cloud native with no VMs (Axiontide org, Google sign-in). Placement in the phase
  map at the next planning pass.

*Toolkit slice T (done, 2026-11-28), before C2: commits `30e009c`, `3a17071` and `193b894`
(Decisions K11).*

- **T1 — `scripts/corpus_survey.py`** reports what is in a figure's raw texts and never decides:
  generic detectors, with no per-figure branch, region or threshold. Its `--selftest` joins the
  survey against the strip reports the committed recipes write: 22 *Descent* note runs, 1,184
  notes, with run 8 (Ch. VII) 1–80, because Huxley's note continues Darwin's numbering with 70–80,
  all inside the recipe's `huxley_note` span; the 5 unclosed notes and the 2 duplicate-plus-gap
  anomalies (Ch. IV, Ch. XIX); 57 `[Fig.` captions, 2 of them nested; all 221 heading spans
  (129 + 92), each on a heading candidate; *Origin*'s 3 bracketed notes; Marcus's 127 notes within
  his books (lines 2129–7178), with a further 38 note bodies before Book I, in the Biographical
  Sketch and the Philosophy essay, outside the recipe's region. The plan's "7 note defects, 2
  tables, 14 wrapped headings" became these joins: of the 2 tables, table 1 is found and table 2 is
  a known miss, because the survey misses tables whose rows wrap onto unspaced text lines. Three
  data mutations run in the selftest; four code mutations were shown failing; the output is
  deterministic. Run 8's key reads 1–80 where the recipe's report, which stops at the stripped
  `huxley_note`, reads 1–69; Marcus's key is windowed to his books. The keys are region-scoped; the
  survey is not.
- **T2 — `scripts/horizon_gate.py`** runs `horizon.find_breaches` over a figure's own chunk text;
  `--all` gates every figure the roster marks `built`; a stale compile, a missing compiled file or
  missing chunks fail with exit 1. Live state: Darwin 0 hits over 1,874 chunks and 102 breach
  sequences; Marcus 0 over 504 chunks and 148. Darwin's historical "productivity" collision is
  reproduced at 150 hits. **`compile_horizon --window`** reads the sources, not the compiled file,
  which holds no dates and lists only the edge sense. It shows available senses with their route
  (the tradition id, or exception) and date, the edge, beyond senses with bridge distance and years
  after the horizon (year 0 skipped across BCE/CE), and unreached senses with the traditions that
  have them; where several of the figure's traditions qualify, the earliest is the route and the
  others are listed. The availability logic is shared with the compiler; the compiled files are
  byte-identical, and `--check` reports both current.
- **T3 — `corpus_kit/`:** `source` (pinned fetch, www.gutenberg.org only, checked before anything
  else, until K14 removed fetching; SHA-256; CRLF to LF; the envelope), `spans` (`unique`, `balanced`, `Ledger`, `nc`,
  `contamination`) and `chunker` (`split_section` with optional abbreviation and initials
  exclusions, `end_check`, `word_stats`, `serialise`). Darwin migrated fully; Marcus for source and
  chunker only, with no exclusions, as before. All nine outputs are byte-identical before and
  after. Recipes keep their documented commands through one `sys.path` line. The kit selftest is
  28 checks on synthetic text; three mutations were shown failing. The pending re-fetch from
  gutenberg.org that was to clear K3's provisional provenance is superseded: K14 (2026-11-29) makes
  Project Gutenberg's own rsync host canonical, and the kit no longer fetches.
- **The two docs** (a new-figure procedure and a corpus-recipe standard) are one:
  [New Figure](AGENT_CHOIR_V2_NEW_FIGURE.md).

*Principle (planned, not yet applied):* each figure supplies only its true delta. Two judgement
items: the texts and the voice. Two sourced fact sets: the profile and the dates. Three
confirmations: structure, defects and the window. A figure card is a later shape, after C3.

**Phase 6 — Token-ring.** ✅ **Done 2026-12-02**, with a reasoned early stop and a blocking direct
question not seen live under the current rules (Decisions L16).
R1 blind baseline → later rounds seeing the transcript → direct-question/challenge objects →
deterministic seat rotation → deterministic stop logic **with the failed-figure guard** (a failed
figure is not a `no_material_change` vote).
*Trace evidence:* a run reaching reasoned early stop with an explicit stop reason; seat order
persisted per round; a direct question blocking termination until answered; per-round context
growth and cost visible.
*Set at the Phase 5 checkpoint (Decisions K19–K21):* the Editor enters as 5c's one call; the
split is tested on frozen token-ring Editor inputs (K20). The phase closes with **the Detective and
the run report's scorecard**, built together; the Detective is replayed over every Phase 6 trace
before its own live runs (K19). So the trace records, per round: what each figure was shown (the
transcript slice and seat order in its input, not only the round's outputs); the per-turn
reconciliation on every figure turn; latency and cost. The owner's held-out questions (K21) are
written on the day this phase's prompts are frozen. Design inputs from K22: what the Oracle may be
asked once figures can see a transcript, and the Editor's request timeout.
*Design inputs from K23 (the scripted veneer):* the turn state carries a declared stance toward a
named figure, the question and challenge objects with asker and target, the link from an answer
to its question, seat order and failed seats per round, and the stop reason. Also to settle: the
name "Oracle" reaches figures in their tool description, and to Plato an oracle carries divine
authority (a leakage question; the veneer itself never enters a model's input).
*Designed 2026-11-30 (Decisions L1–L5):* what a seat sees (L1), the ring turn (L2), the stop (L3),
the Oracle under token-ring (L4), and what the phase records with the Editor's timeout (L5). The
veneer's turn-state needs (K23) are met by L2, and the "Oracle" name question above stays open.
*Slices (agreed 2026-11-30; owner, on Claude's recommendation):*

| Slice | What | Model calls |
|---|---|---|
| 6a | The deterministic core: `RingTurn`, seat rotation, the obligation registry (questions, challenges, limits, quote anchors, voiding, end states), the stop with permanent failure. Pure functions over turn records; every guard proven by mutation | 0 |
| 6b | The ring runner: composing what each seat sees, sequential rounds, `turn_view` and `round_complete`, the new reconciliation channels, the three Oracle changes, per-role timeouts, `scripts/show_ring.py` (a plain terminal printout, so the owner reads rings before any view). End to end on scripted fake turns | 0 |
| 6c | Prompts: the figure ring-turn prompt and the token-ring Editor prompt, designed in the design chat, then frozen; the held-out questions written the same day (K21) | 0 |
| 6d | Live runs: a fixed number, each run once, read first in `show_ring` | live |
| 6e | The Editor split test on frozen token-ring inputs (K20) | live |
| 6f | The Detective and the scorecard (K19), replayed over every 6d trace before their own live runs | live |

6a stands apart from 6b so that the rules (stop, limits, end states) are checked as mechanics
before orchestration can hide them; a registry bug would otherwise surface as an odd transcript,
two layers from its cause. The veneer's renderer waits for the deliberation view (K23).

*6a (2026-11-30, `a9f1f94`):* the deterministic core is built, with zero model calls.
`choir/ring_turn.py` holds `RingTurn` (schema 3; schema 2's six fields taken from `Contribution`'s
`TEXT_FORMAT` by reference, so they cannot drift); `choir/ring.py` holds `seat_order`,
`said_fields` / `said_text`, quote anchors, `RingRegistry` and `stop_check`.
`scripts/ring_probe.py --offline` runs 15 cases. Claude Code's report: eight mutations (rotation,
the failed-figure vote, voiding, the challenge blocker, the question limit, anchors, persistent
insufficiency, the `no_material_change` exclusivity) each failed the cases expected and were
restored by hash; case 15 and its mutation (the challenge-slot rule) were added after that report.
Re-run in the design chat on a second machine: 15 of 15; three mutations applied there (the vote,
the blocker, the slot rule), each failing the expected cases and restored by hash; `choir_probe`
39, `pause_probe` 11, `host_probe` 46. Readings agreed with the owner
before the build (Decisions L2, L3): anchors match within one field; votes are
`no_material_change`, `movement`, `other` or `failed`; `target_failed` marks only challenges never
responded to, and frees the raiser's slot. *Carried to 6b:* `mark_failed` asserts at most one
failure, so the runner decides the hard fail before a second call; a `RingTurn` that breaks a
parse rule fails the turn, and under L3 that figure is failed for the run: 6c's prompt must make
the rules plain, and 6d's traces will show how often it happens.

*6b (2026-11-30, `c3d16b4`, fixed in `1d9dc32`):* the ring runs, with zero model calls. A
token-ring routing now asks the view question when posture is normative or mixed, runs round 1
blind and concurrent on hub-and-spoke's lane machinery (extracted, not copied), then rounds 2–4 in
sequence over 6a's registry, and ends `editor_not_built` (the token-ring Editor is 6c's).
`choir/token_ring.py` is the runner; `ring.json` is written once on completion or hard fail, never
on abort. Each ring turn's composed input is written to raw and named by SHA-256 in `turn_view`;
`round_complete` records each turn's tokens, latency and cost, the round's `wall_s` and
`turn_latency_sum_s` (round 1's lanes overlap, so its wall time is the smaller), and the stop
record. Reconciliation runs on `ring.said_text` in both topologies (`figure_text` delegates to it,
so hub-and-spoke now also reconciles a declined contribution's insufficiency fields; no probe
expectation changed), with transcript and prior-bridge channels in token-ring. The Oracle redacts
the whole cast in token-ring, refuses `not_a_concept` in both topologies, and carries a figure's
own bridges across rounds with numbering continued. Per-role timeouts: the Editor 600 s, others 180
s, and `timeout_s` on every `round_trip`. `scripts/show_ring.py` prints a ring from its trace, an
aborted one from `events.jsonl` alone. `prompts/figure_ring.md` is a placeholder for 6c. *Evidence
(Claude Code's reports):* `ring_run_probe` 15 cases; eight mutations (passage text in the
transcript, `consulted_oracle` read from text, another figure's bridge carried, asker-only
redaction, no concept check, no transcript channel, the hard-fail check after `mark_failed`, seats
in cast order) each failed the expected cases and were restored by hash, as were the wall-time
and cancelled-lane mutations. *Re-run in the design chat:* the stop-on-hard-fail mutation (calling
`stop_check` on a hard-failed round) failed cases 6 and 15 and was restored by hash; all five
offline probes pass (`ring_run_probe` 15, `ring_probe` 15, `choir_probe` 39, `pause_probe` 11,
`host_probe` 46). *Found on review, fixed in `1d9dc32`:* in a round-1 hard fail, a lane cancelled
by the hard fail was marked failed in the registry when it sat before the real failures in seat
order, so `ring.json` named the wrong figure (reproduced in the design chat: `failed:
{marcus_aurelius: 1}` where Plato and Darwin failed). Now a cancelled lane is recorded as
`cancelled_by_hard_fail`, the hard fail is decided from actual failures, and a hard-failed round
records no stop check (`stop: null`, `hard_fail: true`), since a stop record there answers a
question nobody asks and labels unplayed seats `failed`. Re-checked in the design chat against the
fixed code. *Not done, recorded:* events inside a ring turn (`round_trip`, `oracle_request`) carry
no `round`; `turn_view` brackets each turn, and per-turn costs are split at it.

*6c (designed 2026-11-30, Decisions L6–L8):* the Oracle keeps its name (L6); the figure's ring-turn
prompt (L7) and the token-ring Editor (L8) are written and read by the owner, with `speaker_id`
added to the transcript; both prompts freeze at 6c's commit, and the owner writes the held-out
questions that day (K21). The veneer gains a narrator line, "X's case rests", on each figure's
final turn (K23).

*6c committed 2026-11-30 (`5a4c713`), the freeze:* `figure_ring.md` `35be136f…`, `editor_ring.md`
`470589fa…`, `figure_standin.md` unchanged (`ce1baa3b…`). *Held-out questions:* five, in
`heldout/phase6.md` (`d34e948`, 2026-12-01), generated by Gemini with no project context
(owner-supplied account). *6d, first held-out run (2026-12-01, `20261201T104323Z-7310`, question 1):*
routed token-ring; Plato and Douglass declared refined positions with reasons tied to reopened
passages, the first real exchange in a ring; then Marcus (round 2) and Darwin (round 3) were
rejected for declaring `no_material_change` with `new_evidence`, and the run hard-failed before the
Editor ($0.011). All four round-1 positions opened on the same template ("I would not make … a
rule") and landed on "weigh both": convergence in both live rings so far. Fixed by Decisions L9
(slice 6c.1); the ring prompt re-frozen at `4213e0cb…`.

*6d, the held-out set (2026-12-01; questions 2–5 on `efa8ad7`, each run once, in file order):*
four complete rings, each routed token-ring by the Host (scores 6–9), each with a valid Editor.

| Question | Run | Rounds · stop | Cost · time | Editor | Disposition · topology |
|---|---|---|---|---|---|
| 1 Career vs loved ones | `20261201T104323Z-7310` | 3 · hard fail (6c.1) | $0.011 · — | did not run | — |
| 2 Lying to protect | `20261201T110546Z-8429` | 4 · `round_cap` | $0.027 · 339 s | 149 s, 30k in | `balanced_split` · `added_value` |
| 3 Privacy vs safety | `20261201T133231Z-7893` | 4 · `round_cap` | $0.032 · 431 s | 54 s, 31k in | `recommended_conclusion` · `little_added` |
| 4 Blame for a machine's lethal error | `20261201T134319Z-9ba4` | 4 · `round_cap` | $0.026 · 301 s | 61 s, 26k in | `insufficient_basis` · `little_added` |
| 5 Understanding the unobservable | `20261201T134840Z-30c4` | 4 · `round_cap` | $0.031 · 424 s | 89 s, 31k in | `recommended_conclusion` · `little_added` |

Five rings, about $0.13 in all. What held, live: the 6c.1 rules (no seat lost after the fix; one
`declaration_inconsistent` turn in question 5 was registered and counted); the concept check (10 of
the 11 Oracle consultations in questions 2–5 opened by sending the question itself, each refused
`not_a_concept` and each re-asked as a term and answered); quote anchors (5 paraphrased or
spliced quotes refused); the Editor's 600 s timeout (54–149 s). What the rings show, recorded as
findings (Decisions L10): **no ring stopped early** (every complete ring ran to the cap, because
figures keep declaring `new_evidence` beside `no_material_change`, which L9 made a non-stop vote);
**no figure raised a challenge or asked a question** in any of the five rings (stances: 67, of
which 1 `disagrees`); **the opening frame converges** (15 of the 20 round-1 positions open with
"I would not …" or "I cannot …", least on question 5); the Editor judged every declaration
`consistent` (16 of 16) and no consensus counterfeit, and its topology verdicts moved to
`little_added` for questions 3–5. Owner-reported: questions 1–5 came from Gemini with no project
context.

*6e (designed 2026-12-01, Decisions L11):* the Editor split test: three arms on the four complete
held-out rings (A the 6d one call, reused; B a Luna audit and a Luna synthesis; C B's audit and a
Terra synthesis), read blind on answers only, against a rule fixed before reading. Also in the
slice: `_turn_outcomes` asserts instead of reporting an `unknown` notice, and K8's view check.

*6e run (2026-12-01; built in `45d1f59`, Decisions L11): the Editor stays one call on Luna.* Twelve
live calls, each once, $0.226. Arm B (Luna audit, Luna synthesis) failed check 5 on questions 2–4,
naming figures by display name where ids are required, and was disqualified on validity before any
key was opened; arm C (the same audit, a Terra synthesis) and arm A passed every check. Read blind
on answers only: the owner preferred A on all four questions, Claude on two (C on the other two);
no clause of the rule is met. Two Luna audits of the same input agreed on 109 of 142 fields; with
one sample per arm, the split's effect and sampling noise cannot be separated. A full C arm costs
about six to twelve times the one call. *K8, offline:* no model received the view in `0fe6` (a
49-character answer; no file but `events.jsonl` holds it); 30c4's one-character answer had no hits
either, and the other four 6d rings skipped the view question, so token-ring's view path has not
yet carried a real answer.

*6f (designed 2026-12-01, Decisions K19, L12):* five slices. **6f.1** the deterministic Detective,
aggregating the trace's reconciliation, citation, registry and Oracle records into a per-run
report with hard findings, second-hand chains and signals, and the mandatory statements; **6f.2**
voice convergence, phrasing and meaning beyond the cited sources; both replayed over the Phase 5
and 6 traces, zero calls. **6f.3** the model pass and its claim ledger, frozen before twelve
sealed plants and six controls test its catch rate. **6f.4** the scorecard and run report, one
HTML file from a trace with no model call. **6f.5** the Detective as every run's last step, one
live ring end to end.

*6f.3 (designed 2026-12-01, Decisions L13):* the Detective's input, call, checks and report,
built offline with the plant machinery; the prompt frozen at this commit (`bdea4e7d…`); then
sixteen sealed plants and six controls, live.

*6f.3 run (2026-12-01; Decisions L13):* 22 calls, $0.110, all valid. Leak plants 12 of 12 and
ledger plants 4 of 4, kinds matched; no soft finding on the six controls; the Detective stays on
Luna. The plants were conspicuous, so the rate is an upper bound; a harder set is carried to Phase
10. The ledger checks were narrower than the prompt and dropped what they refused; fixed in 6f.3b
in the cautious direction and re-scored with no new calls: Groundedness 0.30 to 0.64 on the
controls, one sample each.

*6f.4 (2026-12-02; Decisions L14):* the scorecard and run report, built offline, zero calls.
`choir/scorecard.py` computes each measure's value, status and rule from a run folder, rules v1 as
constants; `scripts/run_report.py` renders one self-contained HTML file (rings by default, tiles
by toggle, a breakdown per measure), and `--all` writes `traces/reports.html`, a run picker over
live runs only. Fifteen offline acceptance tests, each shown failing under a mutation and
restored by hash. Rendered over the privacy ring (`7893`) with its 6f.1, 6f.2 and 6f.3b inputs:
cost $0.0385 (the Detective's replay included) green; machine time 4 min 16 s of 7 min 11 s (174 s
waiting at the correction boundary), uncoloured; 4 of 4 figures green; Groundedness 7 of 11 amber;
citations 15 of 15 green; Detective "nothing found; caught 12 of 12 planted (an upper bound)",
grey; steering 9 of 10, stop votes 1 of 12, no challenges, all signals. Of the local traces, 129
runs carry the API's own response envelope on every call and are listed; offline probe runs are
not. Next: 6f.5, the Detective as every run's last step, and one live ring end to end.

*6f.5 (2026-12-02; Decisions L15):* the Detective is every run's last step, built offline at
`df12bba` (8 tests in `detective_run_probe`, each guard shown failing by mutation). Live, two runs,
each once, on the owner's own questions: `20261202T135947Z-2298`, answered directly by the Host,
skipped the Detective with one `detective_skipped` and no `detective.json` ($0.0002);
`20261202T140713Z-5f55` routed token-ring (7 ≥ 5), ran four rounds to the cap with a valid Editor,
then the Detective between the Editor and `run_complete`: model pass `ok`, 0 hard, 0 soft,
Groundedness 6 of 14 (red), the prefix hash accepted; 60 calls, $0.0309, the Detective counted
once. Display fixes at `5f3d2aa`: a run the Host ended shows the Host's own text; the deliberation
centre counts disagreeing stances beside challenges.

*6f.5c (2026-12-02, `fc83d2f`):* a plain record of the run in the report, collapsed after the
answer: the Host's framing and scores, every turn as said, cited passages from the run's own
Editor input, each figure's Oracle exchanges labelled private, and the Editor's full audit. A
record, not the deliberation view (owner): no avatars or narrator lines; the view answer never
appears. 24 offline tests in `run_report_probe`; the 7893 and 5f55 reports grow to about 150 KB.

*Phase 6 closed (2026-12-02; Decisions L16).* Built and live: the ring, its stop and registry,
the token-ring Editor, the Detective with its model pass and Groundedness, and a scorecard and
record for every run. Not seen live under the current rules: an early stop (once, in the first
ring, before L9) and a direct question (never); both proven offline and carried to Phase 12.

*Carried to 6f (owner, 2026-12-01):* **voice convergence** as a deterministic signal beside the
Detective. A first probe on question 1's round 1: the four answers shared 10–20 times more
three-word phrases than the passages they cited, and what they shared was framing ("I would not",
"do not settle", "but the passages"), not content. Two measures: excess phrasing overlap (answers
against their cited sources, the question's own words excluded) and excess semantic similarity
(the local embedding model: positions against cited passages); and whether converging frames drag
converging positions (counterfeit consensus by style). Per run, a signal, not a verdict; across
runs, Phase 11. Some convergence is ours: one shared prompt and one schema shape every answer.

**Phase 7 — Researcher + factual freezing.** ✅ **Done 2026-12-03** (Decisions M1–M9). The
intervention fired once live, by Claude's reading for the wrong reason; its rate is a Phase 12
question.
Pre-panel research (≤3 gap-tied queries, source hierarchy, distilled fact pack), the frozen
substrate, and the one exceptional Host-approved token-ring intervention.
*Trace evidence:* a question that triggers research; the distilled fact pack shown before
deliberation; provisional-vs-final complexity score with the reason for any change.
*Settled before any code (2026-12-02):* search is app-mediated through Exa, search only, and our
code fetches every page (M1, resolving C1's open item). 7b is split so the pack arrives with no
prompt changed (7b.1), and the prompt revisions follow as one frozen set (7b.2).
*Slices, as built:*
- **7a, the Researcher, standalone** (`1fb7d3c` offline; `c50b89b` live; `d39420b`, 7a.5, four
  fixes from the live stage). The prompt frozen at `dfa23ffe…`; budgets of 3 searches, 6 fetches,
  3 claims per gap; every extract verbatim on a page our code fetched, every number in a claim
  found in its extract. Five live runs, $0.11. The blind reading of its claims was void (M2).
- **7b.1, the pack enters the run** (`d34546e` offline; `e8f7877` five live runs; `a873de3` and
  `88683f0`, the paired test). Provisional and final scores, the pack frozen and shown before
  deliberation, composed for every figure in every round. Three pairs: declines 7 of 20 turns
  with the pack, 17 of 24 without; question-naming Oracle requests 9 of 22 against 23 of 24
  (M3, M4). The first live early stop under the current rules (L16).
- **7b.2, the pack becomes citable** (`3357a42` prompts frozen; `6c59cec` the plant test; a live
  stage that changed no file). Figures cite facts by id; the Editor and the Detective read the
  pack; Groundedness over six classes (M5). The Detective caught 11 of 12 planted leaks, an upper
  bound (M6). Live: ritual citation in 44 of 44 turns; blind agreement 8 of 9 on the Researcher's
  claims (M7).
- **7c, the exceptional token-ring intervention** (`f30ef18` offline, the check prompt frozen at
  `ced3812d…`; one live question that changed no file). A Host check after each eligible round,
  one approval per run, one gap, the facts appended for every figure from the next round (M8).
*Trace evidence, as seen:* research triggered by triage's `needs_research` gaps; the pack in
`choir_input` and `fact_pack_shown` before the first figure turn; `score_change` computed from
the provisional and final scores, with the Host's reasons; `substrate_changed` and the appended
view's hash on every later turn (one run).
*Carried:* each frozen prompt's next revision (M9); the intervention's firing rate and precision,
and the direct question, to Phase 12. Two items parked for this phase were not done and are
carried, not yet placed: the provider's response storage, and a `conceptual` factual posture (M9).

**Phase 8 — Failure/degraded hardening.** ✅ **Done 2026-12-04** (Decisions N1–N8).
The full taxonomy: one-retry, 1-figure-degrades / 2+-hard-fails, structural-role hard-fails,
`cannot_access_corpus` vs `insufficient_corpus_basis`, Oracle-failure continuation.
*Trace evidence:* deliberately induced failures each producing the correct run outcome and a
legible trace.
*Settled before any code (2026-12-03):* the failure matrix, 28 rows of fault × role × topology
(N1), and three owner decisions: a spend cap or the account's quota stops the run as
`budget_exhausted`, never as a figure's failure (N2); an unexpected error in our own code fails
the run as `internal_error` (N3); an unresolved Oracle concept is recorded by code (N4).
*Slices, as built:*
- **8a, reproducible and legible, no behaviour change** (`54c8158`). A synthetic research run,
  built through the real Researcher, replaces a local trace for every mechanism case; a case about
  one historical run reports SKIP when its trace is absent; probes that need the corpora say
  `REQUIRES` and exit 2. `summary.json` names every failure (stage, role, figure, class) and
  records the research settings; an AST check keeps `await` out of `finally` (N5).
- **8b, the rules, and the matrix as a probe** (`ec94143`). The three decisions, named classes for
  tool faults, `--run-cap` and `--role-timeout`, summary schema 9; `failure_probe`, 69 cases keyed
  to the matrix, 20 named mutations, each restored by hash (N2–N4, N6).
- **8c, live** (four runs, each once; no file changed). A bad key, a figure timeout, an Oracle
  timeout and a spend cap, with Claude's predictions sealed before the runs: 40 of 41 held (N7).
*Trace evidence, as seen:* live, a real 401 at the Host's first call (`930a`); real timeouts
exhausting the figures' retries and a round-1 hard fail naming two figures, two lanes cancelled
(`8355`); four Oracle failures recorded as `oracle_unresolved`, the run complete and not degraded
(`f5da`); a spend cap stopping a ring in round 3 with one request's overshoot and no figure
counted failed (`9879`). Offline, every row of the matrix (Topology & Steering §14).
*Carried:* to Phase 11, below (N8).

**Phase 9 — Scale toward twenty-four.** ✅ **Done 2026-12-15** (Decisions O1–O80).
Corpora, Manifests, Persona Dossiers, Epistemic Horizons for the remaining figures. Content work,
parallelisable, the real long pole. **This is the cast-steering activation checkpoint:** the
moment the roster crosses ~8–10 figures, the Host must genuinely *choose and reject*, and cast
steering (observable 4's second half) produces real data for the first time. Mark and write up
the first runs where the Host rejects relevant figures and must justify it — this is a distinct
milestone, not blurred into "scaling the corpora."
*Trace evidence:* runs where the selected four differ by question, with near-miss rationale that
holds up.
*Progress:* slice S, cast steering for a roster larger than four (`ef2b5d0`; Decisions O2); Sun
Tzu's corpus, the fifth figure (C5; Decisions O3); Shakespeare's, the sixth (C6; Decisions O4);
the rulebook record for figures 5 and 6 (O5). The order of the opening slices is Decisions
O1. The coverage slice (`4968f3c`, `adb3b69`, `dee7282`; O6–O12): 19 → 55 lineages, a
compile guard against unresearched cells, and a replay that found the tree still blind to
everyday-life concepts (O11). Sun Tzu's Horizon (`d3d34a4`; O13–O17): horizon −400, the date
of his text; one Chinese tradition, researched through 400 BCE, with 12 new senses; a gate on
each figure's own-era block. Shakespeare's Horizon (`2f69ed8`; O18–O20): horizon 1616; his
three traditions already researched; spelled terms, after a gate dry run on his text found French
"ai" and Hamlet's "statists"; all six built figures compiled, so deliberation runs no longer
refuse. The K16/K17 slice (`8ba5089`, `071764b`; O21–O22): traditions inherit their parents;
coexisting kinds split into their own lineages after a blind audit of 246 links, 55 → 98
lineages, no breach term changed. The global-modern column through 1961 (`39dc823`; O23). Jung,
the seventh figure: his corpus (C7, `e6cace9`; O24), three early English translations, 1,784
chunks at 280 words, the ceiling set by the token gate; his Horizon (`667fa03`; O25): horizon
1961, five term fixes after a gate dry run found his profession's words ("psychiatry") among the
1980 sense's terms, and a recorded misfit in his window (`talking_cures`); his probe (`56241eb`;
O26). Aristotle, the eighth figure: his corpus (C8, `94b9948`; O27), four translations of
1776–1920, 1,449 chunks at 320 words, the Politics' Bekker markers kept as locators; his Horizon
(`5e3ae7b`; O28): horizon −322, `greco-roman` alone, three term fixes for Ellis's English, and two
recorded misfits (`just_war`, `infrastructure`); his probe (`5bb01b5`; O29), which also showed the
blind question generator repeating itself across all seven generated sets. Eight figures built,
each with a compiled Horizon. The senses map (`7bcf6dc`; O30), a generated view of the tree at
[docs/senses/](senses/). The tree pass (O31–O37): concept normalisation, first design not adopted
(`910a324`; O31), the redesign adopted as an offline annotator after one frozen test (`7449582`;
O35); the four misfits (`e658cc4`; O32); spelled-term recovery (`301c3e6`; O33); the second class
round by register, with a bank kept apart (`a119a22`, `6b3a6f1`, `875793e`; O34); its 31 lineages
and three senses (`8876274`; O36), 99 → 130 lineages; the islamic-golden-age column (`4714773`; O37).
The first eight-figure live runs (O39): six questions and a seventh run, after three faults in
our code each found, fixed and proven offline (`df0a8f5`, `7c725ac`, `9c92ce2`; O38); half the
roster sat out of every run, the cast following the Host's Manifest-based rating; the tree thin
by O11's rule. Cast steering with a search of each corpus (`72ca1eb`; O40), J6 amended, tested by
a replay on those questions.
The cast search live on eight fresh held-out questions (O41): Darwin cast three times on his
passages, 7 of 8 figures cast, strong- and adequate-rated figures grounding 31 of 32 round-1 turns.
The third class round, by figure domain, with a religion addendum (O42–O45): the normaliser
mapped none of the live misses, so the tree grows by class rounds (O42); 24 strata from the
Library of Congress headings of the figures' works and six from Pew's religion report; 16
lineages and 8 senses researched and blindly verified (`8e5b335`), 130 → 146 lineages, the corpus
gate clean on all eight figures.
The tradition convention (O47). The runbook skeleton for steps 9–12 (O48). Mill, the ninth
figure, the runbook's pilot (O49): six works, 1,360 chunks at 340 words, the corpus rebuilt
identically on three machines; horizon 1873; the gate clean on all nine after three term fixes;
two rewordings so his surname no longer appears in sense text the Oracle's guard reads, and a
name-stem check added to the runbook; L3 made to read the roster; the window confirmed, with the
date rule's publication-not-circulation misfits recorded. Mill's probe drawn from his own domains
(O50): one missing lineage (reproductive health and rights) and eight re-term candidates, recorded
for the next class round; biography headings dropped from figure 10 on.
Figures 10 and 11 through the runbook (O51, O52): Wollstonecraft (1,164 chunks; one sense redated
to 1792; the gate's five hits settled) and Austen (2,147 chunks at 310 words, the token gate's
ceiling; one re-term), each to its window and its probe; the probes measured two missing
lineages, women's rights and social class. Recipes now written by Claude Code and verified by a
second tab. The working protocol (O53): named tabs, one `_tmp/` folder, explicit-path commit
scripts and tagged instructions. Figure 12, David Hume, the first built under it (O54): 1,882
chunks; one sense redated to 1741 from his own essays, three re-terms and the first gate
exception; his probe found no lineage for the testing of knowledge, his own domain. Class round 4
(O55): five lineages for the probes' missing subjects (testing a claim, cognitive bias, women's
rights, social class, reproductive health), electoral machinery as its own lineage, lawful interest
and nine window misfits as splits, 146 → 152 lineages; the corpus gate's "hotel" hits kept that
sense at 1782. Figure 13, Confucius (O56): Legge's Analects, 124 chunks by book; horizon −479;
54 gate hits settled by rule, with one split (prices in cowries, −900) and one exception; three
of his own doctrines recorded as window misfits, because the Analects is dated after 400 BCE.
Figure 14, Saint Paul (O57): the seven undisputed letters in the King James Version, 130
chunks by letter; horizon 57, his last letter (O13); 0 gate hits; his probe not run, because his
catalogue headings are his letters' own titles (strata clause 9). Figure 16, Karl Marx (O58), built
before Smith: Gutenberg has no English *Capital*, so the *Manifesto*, the *Critique* with its 1857
Introduction and the *Eighteenth Brumaire*, 537 chunks; horizon 1883; 4 gate hits, each an
exception; strata clause 10 drops eponyms ("Marxian economics"); his probe found the modern welfare
state unmapped. Figure 15, Adam Smith (O59): *The Wealth of Nations* and the 1790 *Theory of Moral
Sentiments*, 2,413 chunks; two recipe guards added after VERIFY's findings (word joins, numeric
paragraphs); horizon 1790; one split, "paper money falls below coin" (1776), which Hume,
Wollstonecraft and Austen inherit; pair 2 complete. Pair 3, built in parallel and closed in one commit:
figure 18, René Descartes (O63): the *Discourse*, the *Meditations* with his answers to Hobbes (the
objections stripped) and Part I of the *Principles*, 340 chunks; three recipe guards added after VERIFY's
findings (leaks, strip sites, locators); horizon 1650; one gate exception. Figure 17, John Locke (O64):
the *Essay* in a hybrid text kept as printed and the *Second Treatise*, 2,133 chunks at 230 words;
run-in section titles kept in the text and never split from it; horizon 1704; one split, "the
association of ideas" (1700). The last six (O65): Kant and Nietzsche next, by a delegated method with
the guards in the kit; the final four together if that method is proven. Pair 4, by that method, closed
in one commit after the kit slice (`30c9d62`): figure 19, Immanuel Kant (O66): eight works in
translation, 2,117 chunks at 340 words; four verification rounds and a control, the last two finding
that the recipe's checks read the same lists the build sorts with, closed by a third statement in
`chunk.py`; horizon 1804; eight gate exceptions, one summary reworded, one term spelled. Figure 20,
Friedrich Nietzsche (O67): nine works, most in Oscar Levy's edition, 2,514 chunks at 310 words; horizon 1889, at his collapse (owner); four gate exceptions, one term spelled. O68: the
method's measures; the final four follow by it, with the independence check in every recipe. The final four, by the same method, completed the
roster in one commit: figure 21, Niccolò Machiavelli (O69): four prose works, 2,138 chunks at 290 words;
horizon 1527; one split, "law of nations" (c. 1517). Figure 22, Thomas Hobbes (O70): twelve works in
Molesworth's edition, 2,554 chunks at 320 words; horizon 1679; one split, "liberty of conscience" (1647).
Figure 23, Benjamin Franklin (O71): the *Autobiography* and the 1806 *Complete Works*, 1,678 chunks at 300
words; horizon 1790; closed after four failed verification rounds, with a Manifest caveat (owner). Figure 24,
William James (O72): six books, 2,555 chunks at 340 words; horizon 1910, `global-modern` (owner). No figure
passed a verification round; the stop rule closed each (O73). All twenty-four figures are built; Phase 9's
trace evidence, runs whose selected four differ by question, is shown by eight live runs on the full roster
(O74): 16 figures cast, no two casts alike, the near-miss rationales naming each figure's returned passages.
Phase 9 stays open for the Persona Dossiers, designed (O75); their tooling is built offline (O76) and piloted
on five figures, all accepted, with the render trimming to the cap (O77); the other nineteen are written,
verified and accepted, a breach term now cutting its claim rather than the figure (O78). The dossier A/B
is built offline, its rule fixed in code before its questions (O79). Live, the dossier changed nothing measured,
and it is adopted for twenty-three figures, Confucius's not (O80). Phase 9 is done.

**Phase 10 — The deliberation view** (owner, 2026-12-11). *The plan as written; what was built, and what it
changed, is in Decisions Q1 to Q20.* A browser view
of one run, rendered from its trace by code with no model call, built once the roster of
twenty-four is complete and before the regression set is frozen. It gathers what was parked for
it: the chat-like layout (Phase 4's parked item: hub-and-spoke as four private rooms, token-ring's
round 1 sealed, the Oracle as a private thread, the Host in its own pane; each figure's voice its
real cited passages, no invented quotation); the seat strip and routing map; the scripted veneer
(Decisions K23), with its per-figure phrase sourcing; the detail dial's slider; and the in-run
pauses in the browser. Display only: it never enters a model's input and changes nothing a later
phase measures. A blind mode, hiding identities and routing, is designed with it for Phase 12's
blind readers. *Placement (owner):* after Phase 9, because the veneer mines each figure's corpus
and the seat strip shows the cast. *Rejected:* building it now (it would compete with the eight
figures still to build); leaving it to the handoff (it is wanted before the study).
*Close item:* Redraft the README whole (owner, 2026-12-12): it has been patched phase by phase;
keep its good elements, make it a front door, move the phase-by-phase history out; a full
claim-checked docs pass.

**Tree enrichment, between Phases 10 and 11** (owner, 2026-12-14; Decisions O80). *A plan, not a result.*
The last growth of the lineage tree before Phase 11 freezes its set, since every new sense moves breach
terms and so what the Detective and reconciliation report. Inputs, in order: the unmapped Oracle lookups
of the dossier A/B's 40 runs (blind questions, extracted by code); the banked candidates (round 3's
one-sided senses, Mill's re-terms, the stem false positives "deflate" and "values"); then a fifth class
round on a register not yet sampled, sized by what the first input shows.

**Phase 11 — Regression set + external analysis.**
An 8–12 question internal benchmark (both topologies, archetype families, nested/compound,
clarification-required, quantitative dependency, likely anchoring, likely counterfeit consensus,
insufficient-basis, modern-concept-requiring-Oracle). Then — and only then — a **trace-comparison
utility that lives entirely outside runtime** (Host drift, cast/topology stability, retrieval
variation, leakage distributions across completed traces). It never feeds back into runtime.
*Carried from Phase 8 (Decisions N8), to do before the set is frozen:* the round on `round_trip`,
`oracle_failed` and `budget_exhausted` events in a token-ring; key fragments redacted from the
failure annotation's error text; `run_report_probe`'s twenty historical cases given reproducible
runs, and its case 13 freed from run order; `host_probe`'s `run_one` printing the exception it
swallows. *Recommended here, not yet decided:* switching off the provider's response storage, and
a `conceptual` factual posture (both carried since Phase 7, M9), since both change behaviour the
set would measure.
*Carried from Phase 9 (Decisions O38, O40):* a crash in our own code before the lanes named as
such, not class `other`, stage `unknown`; `host_probe`'s and `dossier_ab_probe`'s totals reading
"all checks FAILED" when one check failed; `oracle_probe` printing a
case count; `--check`'s "too few passages" also covering too many. O17's run-cap race, carried here,
was fixed with the dossier adoption (O80).
*Status, 2026-12-21:* done. The carried items landed in `ea80893` (Decisions R1, and R2's first half); storage off,
the `conceptual` posture and the debate's stance (owner's decisions R3, R4, R6) in `fed769e`; the
twelve-question set ran live on 2026-12-20, each question's Host decision once, every debate replayed
collegiate and adversarial (R9); the comparison utility is `scripts/compare_traces.py` (R11). No
one-model baseline (owner, R5).

**Phase 12 — Behaviour study: a hundred questions** (owner, 2026-12-02). ✅ **Done 2026-12-25** (Decisions S1 to S15).
*Result:* 362 runs in 13 tranches on the laptop, $30.27 estimated from the traces, 355 of 366 items usable. Two of nine
sealed hypotheses held, four were refuted, three undecided (S11). *Added after it:* a control with the engineering switched off, 416 turns, $0.97 (S15). *The plan
follows as written.*
Phase 11's regression set shows whether the machine breaks; this phase measures how it behaves.
It runs on the apparatus as tagged at the end of Phase 11, after Phase 11's comparison utility
exists, and its results feed the handoff's findings pack. The runs are stateless, so each is an
independent sample and order cannot matter.

*Amended 2026-12-23 (Decisions S1 to S5):* the laptop, in tranches, one run at a time; three runs,
not four, for the repeats; one outside author; solo and openings arms. The bullets below are the
original plan.

- **The set.** About 100 questions, written after every prompt is frozen and never shown to one.
  They cover the archetypes, both topology bands and controls (answer directly, reframe,
  insufficient basis, needs the Oracle). Authors: the owner, Claude, and at least one author who
  has not seen the pack. Each question is tagged with its author, and the set is sealed by SHA-256
  before the first run.
- **Question against noise.** Every question runs once; then about 20, chosen by a draw sealed
  before the batch, run three more times each.
- **The batch runner,** new apparatus, built offline and proven by mutation first:
  - it reads the sealed list and resumes; a question with a run folder is skipped, a started run
    is never re-run, and a failure stays recorded;
  - it runs two at a time;
  - stop rules in code: a spend ceiling, and three failures in a row;
  - every in-run pause gets the batch's fixed answer, decided when the runner is designed and
    recorded in the trace as the batch's, not the owner's;
  - a status file;
  - a machine label set in config, never a hostname.
- **Where.** The whole batch on one machine (the owner's Mac Mini), its corpora rebuilt from the
  recipe with chunk hashes identical to the laptop's, and one frozen retrieval probe compared
  across both machines before the batch. Its own API key, with a hard cap just above the batch
  budget, set from real per-run costs at the time, the Researcher included.
- **Reading it.** Code reads every trace through Phase 11's comparison utility: distributions,
  not averages. Leakage by figure and question type, routing, cast stability and refusals, the
  mix of dispositions, Groundedness, early stops and direct questions (carried from Phase 6), cost
  and latency tails. People read a random 15 to 20 blind, sealed as now. No model grader, no
  composite score.

*Trace evidence:* the sealed set and draw; one run folder per question run, none run twice; a batch
killed mid-run and resumed without repeating a question, shown offline and once live; the
distribution report, from code; the blind sample's sealed scores. *Out:* changing anything on the
results during the study; a prompt change mid-batch voids the batch.

**V2.1 — a document upload** (owner, 2026-12-03; placed after V2's close and before the cloud move,
2026-12-26, S18; go-ahead to build, Word and PowerPoint first, 2026-12-29, S21). ✅ **Done 2027-01-01** (Decisions S21 to
S27): a document reaches the panel, its comments are traced, a Writer drafts new wording into the asker's own file,
and its pictures are described if asked ([GIVE_IT_A_DOCUMENT.md](GIVE_IT_A_DOCUMENT.md)). Two debates about a
document have been seen live (S27). Not measured: the question at the end of the plan below. Next: the cloud. *The plan follows as written.* After Phase
12, on V2 as tagged: a user's document given to the Choir as the subject of a question, following
the fact pack's pattern. Text intake, split at the document's own headings, frozen and hashed,
given whole to every figure, cited by section id, with its own `proposal` reconciliation channel,
and read by the Editor and the Detective. It needs revised prompts, so it is its own frozen set
and its traces are not compared with V2's. What it would measure: whether a figure knew more
about the document's subject than the document told it, a question each figure's horizon year
makes answerable. *Rejected:* building it in Phases 8–11 (it would change the apparatus the
regression set and the study measure); leaving it to V3 only (that loses the one setting where a
document's influence can be told apart from the model's own knowledge).

**Phase 13 — Handoff to V3** (owner, 2026-11-30; Phase 11 until 2026-12-02, Phase 12 until
2026-12-11). ✅ **Done 2026-12-26,** in a shorter form than planned (Decisions S16 to S18): three last fixes, one page
([HANDOFF.md](HANDOFF.md)) and the tag `v2.0`. *The plan follows as written.* V2 is an instrument, stateless so that it can be
measured; V3, a choir to work with over time, is a tool, stateful so that it can be useful: a
distinct construct that shares V2's apparatus. The handoff, after Phase 12: (1) V2 frozen as the
reference instrument, a tagged release with the regression set and its traces, so V3's first runs
compare against it; (2) a lift inventory, per module (corpus kit, Horizons, retrieval, Oracle,
trace, the ring core, the Detective): its interface, what in it is V2-specific, whether it imports
as it stands (an audit, not a refactor); (3) a findings pack, what V2 showed with evidence: the
leakage channels and how far each was measured, which drift measures worked, which guards held,
where deterministic checks fell short; (4) V3's design brief as questions, not answers: memory as
a third source with provenance (corpus, session, the user) and its own reconciliation channel,
separate stores for knowledge and for the relationship, the human seat measured against a blind
baseline, the Detective as a standing guardrail; (5) the repository visibility call (G6).
The order (owner, 2026-11-30): first the component file and its check, then the inspectable
architecture page rendered from it (see "An architecture page", banked above), then the lift
inventory, which reads the same file. *Out:* any V3 code. *Done when* V3 could start cold from
the pack.

---

## Out of scope (do not build; do not let a helpful collaborator add)

Grouped by *why* each is out — the reason is what makes the exclusion stick.

**Would contaminate the experiment's cleanliness:**
- self-improving / compounding loop (named as a future build, deferred on purpose);
- cross-run state of any kind (no memory, no cast/topology carryover);
- user override of topology, or of the cast beyond choosing between the Host's two fours (its routing is
  the thing under study, and is judged on its first).

**Would hide the mechanism being learned:**
- agent frameworks (LangChain, OpenAI Agents SDK, CrewAI, …);
- MCP for corpus retrieval;
- hosted vector stores;
- black-box RAG pipelines.

**A different experiment or a later phase:**
- the full 24 corpora up front (machine-proving four first);
- the external trace-comparison utility *as part of runtime* (it is post-hoc, Phase 11, outside
  the run);
- purpose-trained SLMs (named in the mitigation hierarchy, not attempted);
- cross-checking-LLM verification passes (named as a mitigation tier, not built — V2 studies
  leakage via the Detective rather than suppressing it via redundant passes).
- a human seat in the ring (the choir as peers; banked above as a question, not a plan).

**Not what this instrument is:**
- production anything (no auth, rate-limiting, abuse-hardening, multi-user, "survives a stranger");
- real system integration (Workday/D365/ServiceNow/M365 — the Researcher *simulates* external
  retrieval; corpora are static local files);
- corpus texts in the public repo;
- any corporate identifier in contents, commit metadata, key comments or config.

---

## How to work through this (working method)

From the build posture, carried into how the pack itself was produced:

- explain the concept before the abstraction; show the mechanics before the code;
- make decisive recommendations; name the rejected alternative; do not offer a menu unless the
  fork genuinely belongs to the owner;
- surface gotchas rather than smoothing them over — when something fails interestingly, that is
  curriculum;
- keep code legible and local; avoid premature abstraction; do not dump huge finished files
  unless asked;
- one concept or vertical slice at a time;
- when behaviour changes, state what trace evidence will prove it works.

> **Instrumentation over answers.** The final answer is useful. The trace is why we are here.
