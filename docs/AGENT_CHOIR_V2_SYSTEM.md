# Agent Choir Studio V2 — System

*The architecture in prose: the roles, their contracts, the stateless run boundary and the
technology posture. This is the* what *. The* why *lives in the Experimental Frame; the
orchestration mechanics live in Topology & Steering; the historical-agent detail lives in
Choir & Corpus.*

---

## 1. The visible narrative

The user-facing sequence is deliberately simple:

> **Host → Choir → Editor → Detective**

Behind it sit two bounded utilities the user does not see as "voices":

- **Researcher** — current, decision-relevant facts, when the question needs them.
- **Oracle** — a neutral modern-concept bridge for a historical figure that hits a concept
  beyond its lifetime.

Five structural roles (Host, the four-figure Choir, Editor, Detective) plus two utilities
(Researcher, Oracle). The Detective is a fifth structural role added in V2; it runs last and
read-only, and is specified in full in `AGENT_CHOIR_V2_LEAKAGE_AND_DETECTIVE.md`.

---

## 2. The internal causal sequence

The simple narrative unpacks into this ordered internal flow. Nothing from a previous run
enters it (see §8).

1. original user question, preserved verbatim;
2. sufficiency / admissibility check — including **deliberation triage** (should this even
   be deliberated, or simply answered?);
3. optional single clarification;
4. optional "Before we go on, what do you think?" when the user's own view clarifies intent;
5. current-fact sufficiency check;
6. optional Researcher work;
7. canonical restatement of the question;
8. decomposition (single / compound / nested);
9. archetype assignment;
10. complexity scoring;
11. cast selection (exactly four figures);
12. topology selection (from the locked score threshold);
13. Choir deliberation;
14. Editor audit;
15. Editor synthesis;
16. Detective leakage audit over the frozen trace.

*As built (Phase 4):* topology is computed by code from the final score before the cast call, and
the cast call never sees it, so the order of steps 11 and 12 carries no information between them.

The same sequence, grouped by who owns each step. Note the early exits: most of the cost saving
in the whole system lives in steps 2–3.

```mermaid
flowchart TD
    subgraph HOST["Host — steps 1–12"]
        direction TB
        S1["1 · original question, verbatim"] --> S2{"2 · triage"}
        S2 -->|"clarify"| S3["3 · one clarification"] --> S2
        S2 -->|"proceed"| S4["4 · optional:<br/>'what do you think?'"]
        S4 --> S5{"5 · facts missing?"}
        S5 -->|"yes"| S6["6 · Researcher"] --> S7
        S5 -->|"no"| S7["7 · canonical question"]
        S7 --> S8["8 · decompose"] --> S9["9 · archetypes"] --> S10["10 · complexity score"]
        S10 --> S11["11 · cast of four"] --> S12["12 · topology from<br/>locked threshold"]
        S2 -->|"answer_directly"| OUT1(["Answer and stop"])
        S2 -->|"reframe_or_reject"| OUT2(["Explain and stop"])
    end
    S12 --> S13["13 · Choir deliberation"]
    S13 --> S14["14 · Editor audit"] --> S15["15 · Editor synthesis"]
    S15 --> ANS(["Answer to user"])
    S15 --> S16["16 · Detective audit<br/>over the frozen trace"]
    S16 --> DJ[("detective.json")]
```

---

## 3. Host

The Host **does not answer the substantive question.** It is a governed, versioned
specification, not a free-form agent that can improvise policy.

Its contract:

- preserve the original question verbatim;
- check sufficiency and admissibility, and **triage** — some questions should be answered
  directly (a maths fact), reframed, or rejected rather than deliberated;
- ask at most one targeted clarification at a time, and only when ambiguity would
  *materially* change interpretation, factual requirements, cast, topology or answerability
  (the clarification threshold is deliberately high);
- optionally ask the user for their own starting view when it materially clarifies intent —
  but this view is **never** passed to the Choir and **never** used to pick a sympathetic or
  adversarial panel;
- determine whether current facts are missing and invoke the Researcher if so;
- transparently restate the canonical question;
- decompose as single / compound / nested;
- assign one primary and up to two secondary archetypes;
- score deliberative complexity;
- select exactly four historical figures from the roster;
- select topology from the locked score threshold;
- expose all of its decisions and rationale to the user and trace;
- **not** send its classification, scoring rationale, cast rationale or near-miss candidates
  to the Choir.

Before the Choir begins, the user may correct the Host's interpretation, factual premises or
omitted context. The user may **not** override the selected cast or topology. A valid
correction causes framing, research decision, scoring, cast and topology to be recomputed,
and the decision delta is logged. (Full mechanics in Topology & Steering.)

*As built (Phase 4, Decisions J1–J9):* three structured-output calls — triage and framing,
classification and scoring, cast — each seeing only its own inputs, with code doing every count,
threshold and validity check. The decision record (schema 3) carries all three; `ChoirInput` carries
only the canonical question and, from Phase 7, the fact pack.

---

## 4. Choir

The Choir is the **exactly four historical figures** selected for this run. They do the
substantive reasoning. Each figure is bounded by, and may draw only on:

- its own primary-source corpus (searchable only by that figure);
- its own frozen Persona Dossier;
- its own frozen Epistemic Horizon;
- allowed modern facts from the user and the Researcher;
- Oracle bridges it explicitly requested;
- in token-ring, only what other figures actually said in the current transcript.

A figure may **not** silently rely on modern pretrained knowledge outside those channels —
this is the discipline the Detective later audits. Full corpus, retrieval, dossier and
per-figure rules are in `AGENT_CHOIR_V2_CHOIR_AND_CORPUS.md`.

---

## 5. Editor

The Editor performs **one model call with two explicit phases**: a critical audit, then a
final synthesis. It does not debate and does not become a fifth worldview.

It **may**: inspect the Host's framing and orchestration decisions; inspect the exact
historical passages the Choir cited and their bounded surrounding context; inspect
Researcher supporting extracts; audit evidence fidelity, modern-knowledge leakage, anchoring,
counterfeit consensus and topology value; distinguish ignored from addressed-but-unresolved
challenges; distinguish empirical, normative and mixed disagreement; reject or qualify a
modern factual premise the Researcher evidence does not support; preserve unresolved
disagreement; recommend a conclusion when justified; and state what would change the answer.

It **may not**: independently search any historical corpus; call the Researcher or Oracle;
invent substantive reasoning absent from the deliberation; or infer that a figure changed its
mind unless that figure explicitly declared it.

The final synthesis preserves the figures' **reasoning attribution, not their rhetorical
pastiche** — the Editor writes coherently in its own voice while keeping material lines of
reasoning visibly tied to their figures. It carries a disposition label
(`recommended_conclusion`, `balanced_split`, `insufficient_basis`), a one-sentence rationale,
points of convergence, unresolved disagreement, visually-distinguished modern vs historical
citations, and — mandatory in every run — **"What would change the answer?"** No numerical
confidence score.

*Design note:* "one call, two phases" is the target. For a long token-ring run the Editor's
input (full transcript + all cited passages + bounded context + Researcher extracts + Oracle
bridges + Host rationale) is large; the Editor should be built so audit and synthesis *can*
split into two calls if context or quality demands, without that assumption being baked into
the schema.

Note the deliberate separation of concerns: the Editor audits leakage *incidentally* as one
of its categories, but the **Detective** owns leakage as a dedicated, adversarial, terminal
audit — because the agent that produced the synthesis is the wrong agent to certify it clean.

---

## 6. Researcher (utility)

Supplies **current, decision-relevant facts** needed to frame the question responsibly. It is
not an essay writer and makes no policy conclusions. It works claim-by-claim, preserves
credible disagreement between sources rather than flattening it, and **never fabricates a
missing quantitative premise.** The Host controls when it runs. Only *distilled facts and
uncertainty* reach the Choir; full research material stays trace-visible. Full steering,
budget and source-hierarchy rules are in Topology & Steering.

*As built (Phase 7; Decisions M1–M8):* one tool-using call on the gaps triage marked
`needs_research`, searching through Exa and reading pages our code fetches. For each claim it
copies an extract from the page; code accepts the claim only if the extract is on a page fetched
`ok` and every number in the claim is in the extract. A figure sees the claim, its tier and date,
any dispute, and a line for each gap with no accepted claim: never the URL, the extract or the
reason for the tier. What code cannot check is whether a claim says more than its extract; two
readers found it in one of nine claims, agreeing only on review (M7). Figures cite supplied facts by id; the Editor and the Detective
read the pack. In token-ring, the Host may approve one further Researcher run mid-deliberation
(M8).

---

## 7. Oracle (utility)

A neutral contemporary concept bridge, triggered only by an explicit historical-agent
request. Its governing rule:

> **The Oracle may tell you what the modern world contains. Your corpus determines what you
> think about it.**

The Oracle knows the asker's **epoch / Epistemic Horizon**, not the figure's identity,
dossier, worldview or corpus. It explains an unfamiliar modern concept minimally and
neutrally; it does not argue, advise, interpret the corpus, or suggest what the figure should
conclude. It may legitimately return that a concept *cannot be faithfully bridged* into the
supplied horizon — a valid outcome. Full budget and per-turn rules are in Choir & Corpus.

*Honest caveat:* "knows the epoch, not the identity" is a soft barrier. An epistemic horizon
specific enough to be useful is often nearly identifying. This is acceptable because the
Oracle's job (neutral concept explanation) is low-sensitivity to that leakage — but the
separation should not be oversold as a real information barrier.

*As built in Phase 3 (Decisions C5):* the figure calls `ask_oracle(concept, where_encountered)`;
our code looks the concept up in the figure's compiled Horizon and composes the input — the epoch
line, the concept, the figure's own sense of that lineage and the later sense asked about (so the
explanation builds from what the asker has), and the figure's own words, with its name redacted.
The Oracle returns `bridged` or `cannot_bridge`, an explanation, the **anchors** from the asker's
world it built on, and what it **left out**. Three requests per turn, separate from searches; no
caching; a failure returns "unavailable" and the turn continues. In the first six bridges it built
from couriers and fire signals, debased coinage, account books and seals; none refused, and on
the owner's reading none advised or judged. The caveat above now has evidence: a name is caught and redacted, but "as one who
has ruled Rome these many years" passes untouched.

---

## 8. Stateless run boundary

Each run is a **closed, stateless execution.** No previous run, trace, critique, retrieval
path, cast, topology, score, historical answer, Editor synthesis or Detective verdict feeds
into a later run. This applies to every runtime role — Host, Researcher, Choir, Oracle,
Editor, Detective.

> **Run = isolated execution. Trace = record of that execution. Experiment = external
> comparison across completed traces.**

```mermaid
flowchart LR
    R1["Run 1"] --> T1[("Trace 1")]
    R2["Run 2"] --> T2[("Trace 2")]
    R3["Run 3"] --> T3[("Trace 3")]
    T1 --> X["Experiment<br/>external, after the fact"]
    T2 --> X
    T3 --> X
    X -.-x|"never flows into"| RN["Any later run"]
```

Arrows only ever point away from runtime. That one-way flow is the whole property.

Completed traces may be analysed externally, after the fact, observationally — and that
analysis never alters subsequent runs. This is a **hard property**, not a limitation V2
apologises for: statelessness at runtime is exactly what makes cross-run analysis
trustworthy. A self-improving outer loop that lets post-run analysis propose governed,
versioned, human-approved changes is named as a **future** possibility only; V2 does not
self-modify.

---

## 9. Technology posture

The deliberately simple stack, carried from V1:

```text
Language:     Python 3.12
Backend:      FastAPI
Live updates: Server-Sent Events (SSE)
Frontend:     Minimal vanilla HTML + JS (no framework, no build step)
Model API:    OpenAI Responses API (direct) — see Decisions H2
Concurrency:  asyncio
Schemas:      Pydantic
Retrieval:    hand-written BM25 (Snowball stemming), local embeddings (bge-small-en-v1.5 via
              sentence-transformers, CPU, pinned revision, cached per figure), RRF merge —
              Decisions B1–B7
Outputs:      structured outputs (JSON schema) for contributions — Decisions H4
Trace:        local structured artefacts (see Trace & Instrumentation)
Config:       .env / environment variables
SCM:          GitHub from commit one
```

Hard "do nots", each protecting the thing being learned:

- **No agent framework** (LangChain, OpenAI Agents SDK, CrewAI, …). The orchestration loop
  *is* the lesson; a framework abstracts exactly what must stay in the owner's hands.
- **No MCP for corpus retrieval.** Corpus access is local function/custom tools mediated by
  the FastAPI process, so retrieval mechanics stay visible.
- **No hosted vector stores** by default. Corpus and indexes stay local and inspectable.

**Per-role model disposition** (configuration, never architecture — one config location;
re-verify a model's official page before it enters config, per Decisions H3).

**Current: every role runs on `gpt-6-luna`**, with `reasoning.effort` (`none` → `max`) as the
per-role dial. A seat is promoted to a stronger model only when its trace shows it struggling
(Decisions H1). Starting effort values are set in the Phase 1 config and tuned on evidence.

| Role | Hypothesis: where capability converts to quality | Now | Promotion trigger |
|---|---|---|---|
| Editor | Highest — audit + synthesis over the whole run | `gpt-6-luna` | Tested twice, kept on Luna: 5d (Terra preferred blind on one sample, at six times the cost) and 6e (one call kept on all four rings; Decisions L11) |
| Detective | High — adversarial audit | `gpt-6-luna` | Tested on sealed plants, kept on Luna: 12 of 12 leaks against a Terra trigger below 8 (Decisions L13), then 11 of 12 on the prompt that reads the fact pack (M6); upper bounds |
| Host | Medium — framing, scoring, cast rationale | `gpt-6-luna` | Phase 4 traces: poor triage, unstable scores or weak cast rationale |
| Researcher | Medium — claim-by-claim source judgement | `gpt-6-luna` | Not tested in Phase 7; its known faults (claims adding to their extract, softening by omission) are recorded for its next prompt revision (Decisions M9) |
| Historical figures | Low — narrow, bounded role | `gpt-6-luna` | Unlikely; effort is the first lever |
| Oracle | Low — neutral concept explanation | `gpt-6-luna` | Unlikely |

```mermaid
flowchart LR
    A["Every seat on<br/>gpt-6-luna"] --> B["Tune reasoning effort<br/>per role"]
    B --> C{"Trace shows a seat<br/>struggling?"}
    C -->|"no"| A2(["Keep it cheap"])
    C -->|"yes"| D["Re-run the same frozen input<br/>on a stronger tier"]
    D --> E{"Clearly better,<br/>side by side?"}
    E -->|"yes"| F(["Promote that seat —<br/>record the evidence"])
    E -->|"no"| A2
```

The **load-bearing principle** (from V1) still governs the pattern: capability belongs where it
converts into quality, and is floored where the role is narrow. V2 now *tests* that principle
seat by seat rather than assuming it. Model choice is the fine-tuning within a topology's position
on the iron triangle; topology is the coarse setting.

### What leaves the machine

Every corpus tool is plain **function calling**: the model reads a menu of tools (names,
descriptions, parameter schemas) and replies with a *request* to use one. Our Python decides
whether to run it, runs it locally, and sends the result back in the next request. Every
connection goes from this machine to the model API; nothing connects in, and no tool is
reachable from outside.

```mermaid
flowchart LR
    subgraph LOCAL["This machine — the host"]
        H["Our Python<br/>runs the loop"]
        T["Tools + index<br/>all 504 chunks, BM25,<br/>vectors, RRF, budgets"]
        TR[("Trace")]
        H --> T
        H --> TR
    end
    subgraph API["Model API"]
        M["The model<br/>text in, text out"]
    end
    H -->|"prompt, question, tool menu,<br/>the turn so far — every round trip"| M
    M -->|"answer, or a request<br/>to use a tool"| H
```

| Stays local | Sent to the model, every round trip |
|---|---|
| The whole corpus, both indexes, the embedding model | The figure's prompt and the question |
| Scores, ranks, both candidate lists, the merge | The tool menu and the output schema |
| Budgets, refusals, the trace | Everything said so far this turn: the figure's queries, and what each tool returned to it |

So the only corpus text that leaves is what a tool returns: up to 8 previews per search and the
passages the figure opens. The API is used statelessly: each round trip re-sends the whole turn,
which is why input tokens grow within a turn.

**Why this isn't MCP, and why that matters.** MCP standardises the same idea: a *host* program
discovers tools from an MCP server, runs them when the model asks, and returns the results as
text. The model never touches a tool in either case. What differs is who the host is and what it
can reach. With a hosted remote MCP tool, the model provider's servers call the MCP server's
address, so the tools must be reachable from the internet. Here the host, the tools and the data
are one local process. MCP is left out for legibility, not only safety: the tool loop, budgets
and binding are the lesson, and a protocol layer would hide them.

*Noted, not acted on:* the Responses API stores response objects on the provider's side by
default, and `call_model` does not switch that off. Nothing here relies on the stored copy, but
turning storage off changes how reasoning items must be passed between round trips. Irrelevant
for public-domain corpora; revisit before the Researcher (Phase 7). *Not revisited in Phase 7;
carried (Decisions M9).*
