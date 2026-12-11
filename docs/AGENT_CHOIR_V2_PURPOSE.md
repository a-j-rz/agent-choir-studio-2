# Agent Choir Studio V2 — Purpose

*What the endeavour is for: the problem, the bet, what the build has shown so far, and what it
has yet to show. V2 itself stays what the README says it is, a learning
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
   better-grounded answer than one, or only a more confident one. The voices need not be
   historical figures, and they can be set up to contest each other (owner, 2026-12-01): one
   making the commercial case for growth, another contesting it on risk, another holding the
   actual numbers and projections, another speaking from policy. Two kinds of voice, kept
   distinct: an **evidence-bound** voice argues only from its own body of evidence (the finance
   data, the policy library), so its disagreement means the evidence conflicts; a **mandated**
   voice is given a position to argue (the growth case, the challenge on risk), so its
   disagreement is by design, and the question is whether the case survives the evidence. V2
   uses only the first kind (a stance in a prompt would be a designed variable, Decisions K23),
   and its first held-out rings suggest why the second may be needed: voices that share only a
   question tend to agree politely (no challenge was raised in any of the first three live
   rings).
3. **How much machine a question deserves:** the Host's steering of topology and cast (and, parked,
   model and effort; Decisions A5), from arithmetic answered directly to a contested question
   argued over four rounds. A version of the iron triangle: answer quality against time and cost.
4. **How far the answer can be trusted,** told by a Detective and a scorecard, not by the answer's
   own tone.

Memory across sessions and document uploads belong to the next version (Build Plan, Phase 13).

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
- **Missing facts looked like bounded reasoning.** Figures declined, or asked the Oracle the
  question itself, when the answer needed a present-day fact no one had supplied. Given a
  checked fact pack, three paired runs declined in 7 of 20 turns against 17 of 24, and sent the
  question to the Oracle in 9 of 22 requests against 23 of 24; a pack that said only "searched,
  not found" changed neither. Three samples: a direction, not a size (Decisions M4).
- **A rule can be met in form only.** Asked to cite a supplied fact when their answer relied on
  it, figures cited every fact in every turn (Decisions M7); asked whether a mid-run search was
  needed, the Host said yes, by Claude's reading for a gap no search could answer (M8).
- **Not yet shown:** that the engine gives better answers than a single model. That is the
  experiment, not a result.

## What it has yet to show

- **It beats a single model on something measurable** (fewer unsupported claims, more honest
  declines, or disagreement a single model would have smoothed away), on a fixed question set
  (Build Plan, Phase 11).
- **The scorecard is credible:** the Detective's catch rate proven on planted leaks before any tile
  may look reassuring (Decisions K19).
- **New corpora are cheap to add.** Turning a body of texts into a bounded, dated corpus is today
  the slowest step (Build Plan, Phase 9).
- **Memory and uploads arrive with their guardrails,** since both open new leakage channels.

## What happens next

1. Failure hardening, scaling the roster, and the regression set against a single model (Phases
   8, 9 and 11). The Researcher and the frozen fact pack, for the modern facts no corpus supplies, are
   built (Phase 7).
2. A behaviour study: a hundred questions on the finished instrument, read as distributions
   (Phase 12).
3. The handoff to V3, a choir to work with over time (Phase 13).
