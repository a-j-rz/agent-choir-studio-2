# Agent Choir Studio V2 — Index & Reading Map

*The front door to the V2 context pack. Start here.*

---

## What this pack is

This is the **complete, self-contained canon** for Agent Choir Studio V2 — an
open-question historical-deliberation learning instrument. It assumes **nothing
outside itself**: not the repository's code, not the earlier V2 draft documents, not
any prior conversation. Where earlier context is load-bearing, its substance is embedded
here directly.

If you are a fresh reader — a new Claude project, ChatGPT, Claude Code, or a human
picking this up cold — everything you need to understand *what we are building and
why* lives in these fourteen files. In the repository, all fourteen sit in `docs/`
(Decisions I1, revised 2026-12-14). The
**code** is the source of truth for *behaviour*; this pack is the source of truth for
*intent, reasoning and design constraints*.

Two governing principles inherited from the first experiment and unchanged:

1. **The code is sandbox; the repository is seed.** The code will never reach
   production. The judgement built by making it is the durable asset. When context
   needs re-grounding and the repo is reachable, the answer to "what does this
   actually do" is the code. This pack answers "what were we trying to do, and why."
2. **Instrumentation is the product, not the answer.** The polished final answer a
   run produces is useful but secondary. The real object of study is the *trace* —
   orchestration choices, retrieval paths, topology effects, anchoring, revisions,
   failures, latency, cost, and epistemic discipline.

---

## What V2 is, in one paragraph

A user asks essentially any question. A governed **Host** frames it, decides whether
it is even worth deliberating (a maths question gets answered, not convened),
researches current facts when needed, classifies and scores it, then deterministically
selects exactly four historical figures from a fixed roster of twenty-four and routes
the question to one of two coordination topologies. Those four figures — the **Choir** —
reason from fixed primary-source corpora, frozen corpus-derived persona dossiers and
explicit epistemic horizons, each able to search only its own local corpus and to
consult a bounded **Oracle** when a modern concept lies beyond its lifetime. An
**Editor** audits the deliberation and synthesises a final answer without becoming a
hidden fifth voice. Finally a **Detective** reads the frozen trace and hunts for
evidence that any figure breached its epistemic bounds — the leakage of knowledge it
was not sanctioned to have. Every run is stateless, and every causal step is streamed
and recorded.

The visible narrative is deliberately simple:

> **Host → Choir → Editor → Detective**

---

## Reading order

Read in this order for a cold start. Skip freely once oriented.

| # | File | What it gives you |
|---:|---|---|
| 1 | **AGENT_CHOIR_V2_INDEX.md** *(this file)* | Orientation and the map. |
| 2 | [**AGENT_CHOIR_V2_PURPOSE.md**](AGENT_CHOIR_V2_PURPOSE.md) | What the endeavour is for — the problem, the bet, what the build has shown so far, and what it has yet to show. The short read for a newcomer. |
| 3 | [**AGENT_CHOIR_LINEAGE_V1.md**](AGENT_CHOIR_LINEAGE_V1.md) | The first experiment: what it was, why, what it proved, what carried forward. Skippable if you already know V1. |
| 4 | [**AGENT_CHOIR_V2_EXPERIMENTAL_FRAME.md**](AGENT_CHOIR_V2_EXPERIMENTAL_FRAME.md) | The intellectual spine — the *why*. The layered purpose, the seven observables, the knowing-everything paradox, the mitigation hierarchy, deliberation triage. The anchor document. |
| 5 | [**AGENT_CHOIR_V2_SYSTEM.md**](AGENT_CHOIR_V2_SYSTEM.md) | The *what* — roles and their contracts (Host, Choir, Editor, Detective, Researcher, Oracle), the stateless run boundary, the technology posture. |
| 6 | [**AGENT_CHOIR_V2_CHOIR_AND_CORPUS.md**](AGENT_CHOIR_V2_CHOIR_AND_CORPUS.md) | The historical-agent canon — the roster of 24, the machine-proving four, corpus standard, Manifests / Persona Dossiers / Epistemic Horizons, the retrieval tool loop, per-figure rules. |
| 7 | [**AGENT_CHOIR_V2_NEW_FIGURE.md**](AGENT_CHOIR_V2_NEW_FIGURE.md) | How a figure goes from chosen to `built` — the twelve-step procedure, who does each step and what the figure supplies, the standard every corpus recipe meets, and the working protocol (tabs, `_tmp/`, commit scripts, block tags). |
| 8 | [**AGENT_CHOIR_V2_TOPOLOGY_AND_STEERING.md**](AGENT_CHOIR_V2_TOPOLOGY_AND_STEERING.md) | Orchestration mechanics — archetypes, complexity rubric, locked topology threshold, cast steering, hub-and-spoke, token-ring (rounds, seat rotation, direct questions/challenges, stop logic), Researcher steering. |
| 9 | [**AGENT_CHOIR_V2_LEAKAGE_AND_DETECTIVE.md**](AGENT_CHOIR_V2_LEAKAGE_AND_DETECTIVE.md) | The Detective's full spec, the hard/soft leakage taxonomy, the Oracle cross-check, `detective.json`, and the mandatory self-limitation clause. |
| 10 | [**AGENT_CHOIR_V2_DECISIONS.md**](AGENT_CHOIR_V2_DECISIONS.md) | The decision record (ADR) — every resolved implementation choice as decision + rationale + rejected alternative, plus repo-hygiene decisions. |
| 11 | [**AGENT_CHOIR_V2_BUILD_PLAN.md**](AGENT_CHOIR_V2_BUILD_PLAN.md) | The phased vertical-slice build plan, the keystone slice, trace-evidence per phase, the cast-steering activation checkpoint, and the explicit out-of-scope list. |
| 12 | [**AGENT_CHOIR_V2_TRACE_AND_INSTRUMENTATION.md**](AGENT_CHOIR_V2_TRACE_AND_INSTRUMENTATION.md) | What every run captures — raw + normalized, `schema_version`, the per-run trace directory, where each of the seven observables physically lives, the live-vs-expandable UI split. |
| 13 | [**AGENT_CHOIR_V2_GLOSSARY.md**](AGENT_CHOIR_V2_GLOSSARY.md) | Conceptual glossary — the project's own vocabulary. |
| 14 | [**AGENT_CHOIR_V2_GLOSSARY_NON_TECHNICAL.md**](AGENT_CHOIR_V2_GLOSSARY_NON_TECHNICAL.md) | Stack-literacy glossary — the plumbing, for a reader who follows the ideas but hasn't touched the machinery. |

---

The same fourteen, by the question each one answers (the diagram does not yet show Purpose).
Reference also holds three generated documents, dashed, not among the fourteen: the
[senses map](senses/), the [works map](works/) (generated by `scripts/works_map.py`) and the
[bibliography](AGENT_CHOIR_V2_BIBLIOGRAPHY.md), generated by `scripts/bibliography.py`; never
edited by hand.

```mermaid
flowchart TD
    I["INDEX<br/>start here"] --> WHY
    subgraph WHY["Why"]
        direction LR
        L["Lineage V1<br/>where this came from"]
        F["Experimental Frame<br/>the anchor"]
    end
    subgraph WHAT["What"]
        direction LR
        S["System<br/>roles + contracts"]
        C["Choir & Corpus<br/>figures + retrieval"]
        T["Topology & Steering<br/>routing + deliberation"]
        D["Leakage & Detective<br/>the interesting idea"]
    end
    subgraph HOW["How"]
        direction LR
        B["Build Plan<br/>phases + scope"]
        R["Trace & Instrumentation<br/>what every run records"]
        DE["Decisions<br/>what's settled"]
        NF["New Figure<br/>procedure + recipe standard"]
    end
    subgraph REF["Reference"]
        direction LR
        G["Glossary<br/>project vocabulary"]
        GN["Non-technical glossary<br/>the plumbing, with pictures"]
        SM["Senses map<br/>generated by scripts/senses_map.py"]:::generated
        WM["Works map<br/>generated by scripts/works_map.py"]:::generated
        BIB["Bibliography<br/>generated by scripts/bibliography.py;<br/>never edited by hand"]:::generated
    end
    WHY --> WHAT --> HOW
    HOW -.->|"look up terms anytime"| REF
    classDef generated stroke-dasharray: 5 5
```

## If you only read three

- **New to the whole thing** → 2 (Purpose), then 4 (Frame), then 5 (System).
- **About to build** → 11 (Build Plan), then 10 (Decisions), then 12 (Trace).
- **Here for the interesting idea** → 4 (Frame), then 9 (Leakage & Detective).

---

## Status

*As of 2026-12-15, after Phase 9.* V2 started greenfield. **Phase 0 is complete:** the repository
stands up with identity hygiene verified before commit one, a FastAPI skeleton streams
events to a vanilla page, and a live spike has proven the model → tool → model loop on
`gpt-6-luna` through the Responses API. Its findings are recorded in the Build Plan.
**Phase 1, the substrate, is complete too:** every event is traced write-first and streamed
live, and every model call goes through one async, traced wrapper. **Phase 2, the keystone, is
complete (2026-11-21):** Marcus Aurelius takes a live turn over his own corpus, searching with
hybrid retrieval, opening what he chooses and citing only what he opened, with every stage in
the trace. **Phase 3, the Oracle, is complete (2026-11-25):** each figure's Epistemic Horizon is
compiled from a shared tree of concept lineages (Decisions E1); Marcus asks a private Oracle about
concepts beyond his time, which explains them from what his world already knew (Decisions C5);
and every turn ends with a deterministic reconciliation of the modern vocabulary he used against
the channels that sanctioned it. **Phase 4, the Host, is complete (2026-11-26):** three structured calls triage the question, score it
and choose the cast, with code doing every count, threshold and check (Decisions J1–J10); the rubric's
anchors were calibrated against two blind readers. **Phase 5, hub-and-spoke and the Editor, is complete (2026-11-30):** four figures, each with its
own corpus and Epistemic Horizon (Marcus Aurelius, Plato, Frederick Douglass, Charles Darwin),
answer independently and in parallel; the Editor audits their contributions and writes the
answer; the run can pause for the user (clarify, the correction boundary, the view question).
**Phase 6, token-ring, is complete (2026-12-02):** figures deliberate in rounds over a shared
transcript, the Editor stays one call (tested blind), and the Detective runs last in every run that
reaches a valid Editor output, tested on planted leaks; every live run has a scorecard and a plain record, rendered by code. An
early stop and a direct question were not seen live under the current rules (Decisions L16).
**Phase 7, the Researcher and the fact pack, is complete (2026-12-03):** the Researcher searches
through Exa and every extract is checked against a page our code fetched; the pack is frozen and
shown before deliberation; figures cite its facts and the Editor and the Detective read it; a
token-ring may have one Host-approved intervention, seen once live (Decisions M1–M9). An early
stop has since been seen once live; the direct question has not.
**Phase 8, failure and degraded-run hardening, is complete (2026-12-04):** every failure the rules
name is induced offline and checked by a probe; a failed run names where it failed and why; a
spend cap stops a run without counting as a figure's failure; and four failures were induced live,
each ending as the rules require (Decisions N1–N8).
**Phase 9 is complete (2026-12-15):** cast steering handles a roster larger than four; Sun Tzu,
Shakespeare, Jung and Aristotle are the fifth to eighth figures built, each with a compiled
Horizon (Decisions O1–O29); one pass over the tree followed, which grew it from 98 to 130 lineages
(O30–O37). The tree can be browsed in the [senses map](senses/): every lineage against time, each
sense coloured by tradition, any figure's horizon drawn on choice. The first eight-figure live runs
found three faults in our code, each fixed, a cast that followed the Host's rating of each
figure's Manifest, and a tree still thin on everyday life (O38–O39); the cast call now sees what
one search of each corpus returns for the question (O40). A third class round, by the figures'
own domains, with a religion addendum, grew the tree to 146 lineages (O42–O45); figures 9 to 12
(Mill, Wollstonecraft, Austen and Hume) followed, through a per-figure runbook (O46–O54), and a
fourth class round grew the tree to 152 lineages (O55); Confucius and Saint Paul, the
thirteenth and fourteenth figures, followed (O56, O57), then Karl Marx and Adam Smith (O58, O59),
then René Descartes and John Locke (O63, O64); Immanuel Kant and Friedrich Nietzsche followed by
O65's delegated method (O66–O68), and Machiavelli, Hobbes, Franklin and William James completed the
roster of twenty-four by it (O69–O73). Each figure's Persona Dossier was written blind from its own
passages, verified claim by claim and tested live against no dossier; it changed nothing measured and
is adopted for twenty-three figures, Confucius's not (O75–O80).
The Build Plan carries the live status; this section is a pointer, not a second source of truth.

Every role currently runs on one model, with reasoning effort as the per-role dial and
promotion only on trace evidence (Decisions H1).

The roster of twenty-four is locked. The build begins on a **machine-proving four**
(Marcus Aurelius, Plato, Frederick Douglass, Charles Darwin) — enough to prove the
machine end-to-end before the corpus content is scaled toward all twenty-four. This
subset is a machine-proving set, **not** a provisional roster; the twenty-four stands.
