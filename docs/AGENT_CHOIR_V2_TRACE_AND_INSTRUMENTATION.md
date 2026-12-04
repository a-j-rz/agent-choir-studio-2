# Agent Choir Studio V2 — Trace & Instrumentation

*The trace is the product. This document specifies what every run captures, how it is stored,
where each of the seven observables physically lives, and how the live UI separates the causal
chain from the noisy diagnostics. If the code and this document ever disagree once the build
exists, the code wins for behaviour — but this is the intent the trace must serve.*

---

## 1. The principle

For most multi-agent systems the trace is a footnote to the answer. Here it is inverted: **the
trace is the measurement instrument, and the answer is almost a by-product.** Do not hide the ugly
bits — failures, retries, thin retrievals, leakage flags are the curriculum, not blemishes to
smooth over. Everything that follows serves one goal: a completed run should be fully legible,
cold, from its trace alone.

---

## 2. Raw and normalized, always both

Every run persists **both**:

1. **raw model outputs exactly as returned** — the unedited responses and tool payloads;
2. **normalized application objects** — the structured, schema-versioned objects the app reasons
   over.

Every normalized object carries a **`schema_version`.** Raw exists so nothing is lost to
normalization; normalized exists so runs are comparable. The pair is non-negotiable — a
normalized-only trace hides where the model actually said something the app tidied away.

```mermaid
flowchart LR
    M["Model / tool<br/>returns"] --> RAW[("raw/<br/>exactly as returned")]
    M --> NORM["Pydantic normalizes"]
    NORM --> SUM[("summary.json<br/>schema_version stamped")]
    RAW -.->|"audit: did tidying<br/>lose anything?"| SUM
```

---

## 3. Storage shape — one directory per run

```text
traces/<run_id>/
  events.jsonl     # the live causal event stream, one JSON object per event, append-only
  raw/             # raw model + tool payloads (prompts, responses, tool I/O)
  summary.json     # the normalized run summary (schema_version stamped)
  detective.json   # the standalone leakage verdict (see Leakage & Detective)
```

A per-run **directory**, not V1's single flat `runs.jsonl`, because a V2 run contains far more
sub-events — every corpus search with its candidate lists, every passage open, every Oracle call,
every round and seat rotation. A flat file would drown; the directory keeps raw payloads
separable and lets the leakage report be read and compared in isolation. `detective.json` is a
separate file (not a block in `summary.json`) so a future cross-run utility can diff leakage
reports alone. Adopt SQLite only if cross-run querying later becomes genuinely useful — not
pre-emptively.

`traces/` is gitignored.

```mermaid
flowchart TD
    R["traces / run_id"] --> E["events.jsonl<br/>live causal stream, append-only<br/><i>what happened, in order</i>"]
    R --> W["raw/<br/>prompts, responses, tool I/O<br/><i>what was actually said</i>"]
    R --> S["summary.json<br/>normalized, schema-versioned<br/><i>what can be compared</i>"]
    R --> D["detective.json<br/>standalone leakage verdict<br/><i>diffable on its own across runs</i>"]
```

---

## 4. The event model

One shared event schema across everything, so the live stream and the trace are the same
substance. Each event minimally carries an event type, the role/actor, a payload (the full
structured output on "spoke"/"produced" events — this doubles as the trace record, not just a UI
string), a round number where relevant, and a timestamp. The frontend animates strictly off
**real** events as they arrive — never simulated timing. It reads the stream with `fetch()`,
which never auto-reconnects, and still closes the connection explicitly when a run ends, so a
reconnect can never silently re-trigger a billed run (a concrete V1 lesson). If the client
disconnects mid-run, the server cancels the run's work so it stops making paid calls, and the run
is recorded as `aborted`.

Events should cover at least: run lifecycle; Host interpretation / clarification / triage /
score / cast / topology; Researcher intervention and fact pack; each figure's turn start and
contribution; corpus search and retrieval activity; Oracle requests; round transitions and seat
rotation; direct question/challenge state changes; stop decision; Editor audit and synthesis;
Detective verdict; errors and retries.

A run's event spine, at the level the live UI shows it (each beat expands into finer events —
every search, every Oracle call, every round trip):

```mermaid
sequenceDiagram
    participant UI as Browser
    participant H as Host
    participant C as Choir
    participant E as Editor
    participant D as Detective
    UI->>H: start run
    H-->>UI: interpretation · triage · score · cast · topology
    loop each turn, each round
        C-->>UI: turn started · searches · Oracle · contribution
    end
    C-->>UI: stop decision + reason
    E-->>UI: audit · synthesis
    D-->>UI: leakage verdict
    UI->>UI: run_complete → close the stream explicitly
```

### Events built so far (Phases 1–4)

| Event | Emitted by | Carries |
|---|---|---|
| `run_started` · `run_complete` · `run_failed` · `run_aborted` | the runner | lifecycle; exactly one ending per run, written in a `finally` |
| `round_trip` | `call_model` | per model call: tokens (input, cached, cache-write, output, reasoning), latency, estimated cost, the tool calls requested, and the name of its raw file |
| `round_trip_cap_reached` | `call_model` | the cap, and the tool calls left unexecuted |
| `budget_exhausted` · `tool_failed` | `call_model`, the Researcher | the spend cap or the account's quota reached (role, figure, spend, cap, source), the run then stopping; or a tool call that failed (tool, class, error), the figure then failing (Phase 8) |
| `tool_result` | `call_model` | **what the model was given**: tool name, arguments, the exact result, duration |
| `figure_bound` | figure turn | which figure's index the turn's tools were bound to |
| `corpus_search` | search tool | **how retrieval worked**: the query and the exact embedded text, depth, how many chunks BM25 matched in all, the merged 8 with each one's lexical rank, semantic rank, source (`both` / `lexical_only` / `semantic_only`) and RRF score, and the raw file holding both full candidate lists |
| `passage_opened` | open tools | passage, `via` (`open_passage` / `open_context`), whether a search had surfaced it, opens used |
| `corpus_search_refused` · `passage_open_refused` | tools | the reason; the model receives an error and the turn continues |
| `contribution` | figure turn | the parsed contribution and the stop reason |
| `citation_check` | figure turn | cited vs opened vs surfaced, unknown ids, the source of each citation, and how many extra message items arrived |
| `contribution_invalid` | figure turn | every message text and why each failed validation; the run then fails |
| `oracle_request` | Oracle tool | concept, the figure's own words, whether truncated, the Horizon lookup (beyond / unreached / his / unmapped, senses, distance), identity flag and redaction, repeat, budget used, and the raw file holding the exact composed input |
| `oracle_bridge` · `oracle_failed` · `oracle_request_refused` | Oracle tool | the parsed answer (status, explanation, anchors, left out) and cost; or the error, the turn continuing; or the budget refusal |
| `horizon_reconciliation` | figure turn | breach hits in the figure's text with their sanctioning channels, unbridged uses, uptake per bridge, unused bridges, Horizon gaps, and the method statement |
| `host_bound` · `host_score_bound` · `host_cast_bound` | Host calls 1–3 | prompt file, SHA-256, role config, round-trip cap; call 3 also the exact roster input |
| `host_triage` · `host_triage_invalid` | Host call 1 | the validated output and the consistency verdict; or the rule broken, the run then failing |
| `host_guard_tripped` | Host call 1 | the Host phrases the canonical question introduced; the run then fails |
| `host_classification` · `host_score_invalid` | Host call 2 | decomposition, archetypes, every unit's five scores with rationales; or the rule broken |
| `host_scoring` | code | unit totals, governing unit and total, topology, the rule string, score status |
| `host_cast` · `host_cast_invalid` | Host call 3 | every assessment, the selection, the panel fields, `would_reject`, `gate_unassessable`, `gate_not_applied` (with or without an available alternative, O2), the near-miss note, `no_viable_panel`; or the rule broken |
| `research_input` · `research_invalid` | Researcher | the gaps it was given, the machine label, any source run; or why it did not start or its output failed (a live Researcher with no identity-terms file does not start) |
| `research_query` · `research_results` · `research_refused` | Researcher tool | the gap and query sent; per result only rank, URL, title, date and score, never the vendor's raw response (Decisions M1); or the refusal and its reason (budget, unknown gap, an identity term: such a query is sent nowhere and recorded only by its hash) |
| `research_fetch` | Researcher tool | URL, status (`ok`, `fetch_challenged`, `fetch_empty`, `fetch_blocked`, `fetch_failed` with an `error_class`), size, the search it was charged to; the page text stays in `raw/`, never the repository |
| `fact_pack` · `fact_pack_choir_view` | Researcher | the checked pack (every claim with its extract, checks, `matched_on`, tier, and the rejected ones with reasons); then the view a figure is given, and its hash |
| `choir_input` | Host | the exact object that will cross to the Choir: canonical question and fact pack, nothing else |
| `fact_pack_shown` | Host | the hash of the pack's view, marking it shown before deliberation |
| `intervention_bound` · `intervention_check` | Host, after a ring round | the check prompt's hash, its input's hash and role config; then the round, the decision, the reason and any gap (token-ring only; Decisions M8) |
| `intervention_started` · `intervention_failed` · `substrate_changed` | Host | the gap researched mid-run; or why the intervention failed, the substrate unchanged; or the substrate version, the round, both packs' hashes, the added ids and the id mapping |
| `host_decision_record` | Host | everything the Host decided and why (schema 5: with the Researcher's status, the provisional scoring and the score change), emitted once at the end |

Two layers are kept deliberately apart: `tool_result` records **what the model saw**;
`corpus_search` and its raw file record **how retrieval chose it**. Raw files are named
`raw/<seq>-<stem>.json`, where `<seq>` is the sequence number of the event that names the file;
nothing that awaits may run between writing the file and emitting its event.

`summary.json` is at schema **9**: its config snapshot nests `roles`, `embedding`, `retrieval`,
`oracle`, `research`, `intervention`, `calls` and `pause`, so every run records the model, effort,
embedding model and revision, every retrieval, Oracle and research setting it ran with (Exa's
settings and the Researcher's budgets since schema 8, closing M9's gap), and its spend cap.
`annotations` records run inputs such as the 3c prompt condition, and the Host's outcome, topology
and each prompt's hash. Since Phase 8 it also records `failure` on every failed run (stage, role,
figure, class, the error, a hard fail's failed figures, and for a budget stop the source, spend,
cap and overshoot), `degraded_classes` beside `degraded`, `run_cap_usd` and its source, and
`fault_injection` for any fault flag used (Decisions N2, N5). The Oracle's own model calls appear
as `round_trip` events labelled `oracle`, nested inside the figure's turn.
*A gap found in Phase 8's live stage:* in a token-ring, `round_trip`, `oracle_failed` and
`budget_exhausted` events carry no round, so it must be read from neighbouring events (Decisions
N8).

---

## 5. Where the seven observables physically live

Each observable must be readable off the trace — this table is the contract between the
measurement frame and the instrumentation.

| Observable | Kind | Where it lives in the trace |
|---|---|---|
| **Cost** | quantitative | token usage → estimated cost, per model round trip / per turn / per round / per run, in `summary.json`; raw usage in `raw/`. For an **aborted** run the recorded cost is a lower bound: a call cancelled in flight returns no usage but may still be billed. |
| **Speed** | quantitative | latency per model round trip / per turn / per round / total, in `summary.json`. |
| **Quality of outcome** | qualitative | the Editor synthesis + audit; read by human. Topology-value *deltas* (not a score) derived from the Round-1 baseline. |
| **Steering** | qualitative | Host archetypes, per-dimension complexity score + rationale, chosen topology, cast rationale + near-misses. Topology steering readable from run one; **cast steering only meaningful once the roster forces a choice** (Phase 9 checkpoint). |
| **Question refinement** | qualitative | original / clarified / canonical question kept separate; triage outcome; research-need decision; provisional-vs-final score with reason for change. |
| **Leakage** | qualitative | `detective.json` — hard/soft breaches, Oracle cross-check, self-limitation clause. Also streamed as a live event. |
| **Retrieval quality** | qualitative | per-turn search query, lexical candidates, semantic candidates, merged/ranked results, passages opened vs cited, whether fresh retrieval occurred. |

Topology value is present as **baseline deltas only** — material position changes after Round 1,
refinements, new arguments/evidence, interaction-triggered searches, direct-question/challenge
activity, unresolved disagreements, rounds completed, stop reason, context growth, latency/cost by
round — and is **never** collapsed into a scalar.

---

## 6. The live UI split — causal chain vs expandable diagnostics

The live UI shows the **main causal chain** without drowning the user:

- Host interpretation, triage and clarification;
- Researcher intervention and distilled fact pack;
- archetypes and complexity score;
- cast and rationale;
- selected topology;
- Choir turns as they happen;
- direct questions / challenges;
- Oracle and corpus activity at a useful summary level;
- round transitions and seat rotation;
- stop reason;
- Editor disposition and synthesis;
- Detective verdict.

**Noisy diagnostics are expandable, not front-and-centre:** raw prompts; raw tool payloads; full
retrieval candidate lists; token detail; retries; exact normalized JSON. The full Editor audit
lives in an expandable panel — the main user-facing answer stays clean. The Detective's leakage
report lives in the same instrumentation surface; the user gets the clean synthesis by default and
the contamination verdict one click away.

---

## 7. Minimum per-run capture

At minimum, a run captures:

- run ID; timestamp; schema versions; model **and reasoning effort** per role (Decisions H1);
- original / clarified / canonical question; initial user position if captured;
- decomposition; archetypes; provisional and final complexity scores + per-dimension rationale;
- cast + near-misses + cast rationale; selected topology + rationale;
- Researcher queries / results / distilled fact pack; any mid-run factual-substrate change;
- all Oracle requests and responses;
- all corpus search queries with lexical candidates, semantic candidates, merged/ranked
  retrievals; passages opened; passages cited; whether fresh retrieval occurred per turn;
- every historical turn's output and structured state; token-ring seat order per round; direct
  question/challenge state;
- termination reason;
- Editor audit; final synthesis;
- Detective leakage verdict (`detective.json`);
- latency and token usage **per model round trip within a turn**, then per turn / round / total;
  estimated cost. *(Phase 0 finding: context compounds inside a single turn — 89 → 165 input
  tokens across two round trips — so per-turn totals alone would hide where growth starts.)*
- errors and retries;
- raw prompts and raw model/tool payloads.

---

## 8. What "done" means for instrumentation

The instrument's trace is complete when a cold reader can, from `traces/<run_id>/` alone,
reconstruct: what was asked and how it was framed; whether it was even worth deliberating; who was
selected and why (and who wasn't); which topology and why; what each figure retrieved, cited, and
argued; how the deliberation moved (or didn't) past its Round 1 baseline; why it stopped; what the
Editor concluded and on what evidence; and where — and how confidently — knowledge leaked past the
epistemic bounds. If any of those cannot be read off the trace, the instrumentation is not done,
regardless of whether the code runs.
