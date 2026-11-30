# Agent Choir Studio V2 — Purpose

*What the endeavour is for: the problem, the bet, what the build has shown so far, and where it
could matter beyond the instrument. V2 itself stays what the README says it is, a learning
instrument and not a product; this page says why the learning is worth having. The framing is the
owner's (2026-11-30); the evidence lines cite the runs, commits and decisions they rest on.*

---

## The point, in one paragraph

The aim is an AI answer you can **audit**: where it came from, what it was allowed to know, what
leaked in anyway, and how much machine it took to get there. That is worth more than a "more
certain" answer, because certainty is the one thing a language model can always fake. The
historical figures are the test rig. What carries beyond them is the instrumentation that lets a
reader trust, or rightly distrust, what comes out.

## The problem

Language models reason well because they have read almost everything. They are unreliable
components for the same reason: they cannot unknow any of it (the paradox at the head of the
Experimental Frame). Tell one to answer only from a given body of evidence and it mostly complies, then fills a
gap from memory in a voice indistinguishable from the rest.

A general model cannot be fully bounded to supplied evidence. It can only be engineered towards
it, with the leaks measured. Most applied AI does the engineering and skips the measuring.

## The bet

Combine two kinds of machinery and keep each to what it is good at:

- **Deterministic code** for everything that can be checked: retrieval, budgets, rules, routing
  thresholds, stop logic, citation checks, hashes, the trace. Certain, repeatable, auditable.
- **Probabilistic models** only where judgement is needed: framing a question, reasoning from
  passages, auditing evidence, synthesising an answer.

Then use the first to watch the second. The model judges; code enforces; the trace records both.

What the build is meant to teach, in the owner's terms:

1. **How far a model can be bounded** to a specific body of evidence, and how retrieval that
   combines exact words and meaning, over a canonical restatement of the question, narrows what
   reaches it.
2. **Whether deliberation helps:** whether several bounded voices, arguing in rounds, reach a
   better-grounded answer than one, or only a more confident one.
3. **How much machine a question deserves:** the Host's steering of topology and cast (and, parked,
   model and effort; Decisions A5), from arithmetic answered directly to a contested question
   argued over four rounds. A version of the iron triangle: answer quality against time and cost.
4. **How far the answer can be trusted,** told by a Detective and a scorecard, not by the answer's
   own tone.

Memory across sessions and document uploads belong to the next version (Build Plan, Phase 11).

## What the build has shown so far

- **The machinery runs, and cheaply.** The first live token-ring run
  (`20261130T183052Z-61fc`, 2026-11-30) cost about $0.017 in all (four figures over two rounds,
  the Host, the Editor) and took 197 s, the Editor 77 s of it.
- **Agreement is not evidence.** In that run all four figures declared `no_material_change` and
  the ring stopped; the Editor found one of them had shifted position while declaring it had not
  (`declared_no_change_but_shifted`). The stop rule trusted a declaration that did not hold
  (Decisions L3, L8).
- **Deterministic checks see words, not ideas.** In `20261130T150207Z-0fe6` a figure used an
  Oracle explanation to carry an argument rather than a term; the reconciliation reported every
  bridge unused, and the Editor named the use (Decisions K22).
- **Passing tests are not the same as correct code.** Two defects passed every probe and were
  found only by reading the code: a cancelled lane recorded as the failed figure (fixed in
  `1d9dc32`), and a transcript that named speakers in a form the registry would have rejected
  (fixed in 6c; Decisions L7).
- **Not yet shown:** that the engine gives better answers than a single model. That is the
  experiment, not a result.

## Where it could matter

The transferable pattern is bounded reasoning over a defined body of evidence, with provenance,
measured leakage, compute sized to the question, and a trust scorecard. Outside the instrument the
"figures" would be document sets (a rulebook, a policy library, a contract estate), never
role-played people.

| Use | The question it answers | Why this, not a chatbot | Readiness |
|---|---|---|---|
| AI assurance | Is an AI system answering from its documents, or from its memory? | Leakage is measured and traced, not assumed away | Closest: the instrumentation exists |
| Point-in-time answers | What did the rules require then, without hindsight? | Each source carries a dated horizon; later knowledge is flagged | Needs dated corpora |
| Evidence-bounded regulatory answers | Where do regulation, policy and precedent agree or conflict? | Each source argues only from its own text; conflict is surfaced, not blended | Needs faster corpus building |
| Compute governance | How much AI does this question deserve? | Triage by an inspectable rubric, with cost and time on every run | Pattern proven; needs packaging |
| Synthesis that keeps disagreement | What do the sources say, and where do they split? | Attributed answers; disagreement kept; false consensus flagged | Works on the built corpora |

## What has to be true first

- **It beats a single model on something measurable** (fewer unsupported claims, more honest
  declines, or disagreement a single model would have smoothed away), on a fixed question set
  (Build Plan, Phase 10).
- **The scorecard is credible:** the Detective's catch rate proven on planted leaks before any tile
  may look reassuring (Decisions K19).
- **New evidence sets are cheap to add.** Turning a document set into a bounded, dated corpus is
  today the slowest step (Build Plan, Phase 9).
- **Memory and uploads arrive with their guardrails,** since both open new leakage channels.

## What happens next

1. Live token-ring runs on held-out questions written after the prompts froze (6d).
2. The Editor split test (6e), then the Detective and the scorecard, tested on planted leaks (6f).
3. Failure hardening, scaling the roster, and the regression set against a single model (Phases
   7–10).
4. The handoff to V3, a choir to work with over time (Phase 11).
