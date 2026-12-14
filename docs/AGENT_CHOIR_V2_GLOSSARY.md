# Agent Choir Studio V2 — Conceptual Glossary

*The project's own vocabulary, for a reader who follows the ideas but wants the terms pinned
down. Pairs with the stack-literacy glossary
([`AGENT_CHOIR_V2_GLOSSARY_NON_TECHNICAL.md`](AGENT_CHOIR_V2_GLOSSARY_NON_TECHNICAL.md), beside
this file in `docs/`), which covers the plumbing underneath, with pictures. Definitions here are the project's meaning, not the general one.*

---

## The frame

**Instrumentation over answers.** The governing principle. The polished final answer a run
produces is useful but secondary; the real object of study is the *trace* — how the system framed,
routed, retrieved, deliberated, stopped, and where it leaked. The input is a trigger, not the
subject.

**The paradox.** The central idea of V2: *what makes LLMs powerful reasoning tools is that they
know everything; what makes them flawed components of a near-deterministic system is that they know
everything.* You cannot bound a general model to only-supplied information; you can only engineer
toward it and measure where it fails.

**The seven observables.** What each run makes observable. Two quantitative — **cost** (token
spend) and **speed** (latency). Five qualitative — **quality of outcome** (is the synthesis good),
**steering** (was the topology + cast routing apt), **question refinement** (was it framed/triaged
well), **leakage** (how bounded the figures stayed and how the bound broke), and **retrieval
quality** (did figures find and cite the right passages). Quality lives in human judgement, by
design.

**The iron triangle.** Speed / cost / quality-of-reasoning — pick the corner you are paying for.
Carried from V1. Topology is the coarse setting on the triangle; per-role model choice is the
fine-tuning. In V2, **leak-tolerance** is effectively a fourth dial on the same panel.

**The four-tier mitigation hierarchy.** The ways to bound a general LLM to supplied information,
cheapest and leakiest first: (1) prompt + audit *(what V2 does)*; (2) cross-checking LLMs *(named,
not built)*; (3) purpose-trained SLMs *(structural boundary, but trades away capability; not
attempted)*; (4) resource allocation — because none is perfect, the real act is choosing a point on
accuracy/speed/cost, **per use case and sometimes per question.**

**Deliberation triage.** The Host's decision *not to run* the machine when a question does not
warrant it (`4 × 9 = 36` needs an answer, not a four-figure deliberation). The cheapest,
highest-leverage act in the system — every question correctly deflected saves 100% of its cost and
latency.

**Counterfeit certainty.** Carried from V1: a set of agents agreeing *feels* like reliable ground
truth, but consistency measures agreement among agents, not accuracy against reality. Recurs in V2
one level up — a clean-looking leakage report feels like proof of boundedness and is not. And
*across runs*: two runs agreeing with each other measures stability, not correctness — the Phase 0
spike produced two identical answers that both missed the same evidence.

**Counterfeit completeness.** Retrieval's version of counterfeit certainty: an answer that looks
whole because the evidence it never saw leaves no trace in it. A figure cannot notice a passage its
search failed to surface, so a thin retrieval produces a confident, clean-looking answer. First seen
in the Phase 0 spike; the reason retrieval quality is an observable and both candidate lists are
kept in the trace.

---

## The roles

**Host.** The governed orchestrator. Frames, triages, researches-if-needed, classifies, scores,
selects the four figures and picks the topology. Does **not** answer the substantive question. In
effect, a per-question resource allocator.

**Choir.** The exactly four historical figures selected for a run. They do the substantive
reasoning, each bounded to its own corpus, dossier, horizon and sanctioned modern channels.

**Editor.** Audits the deliberation and writes the final synthesis in one two-phase call, in its
own voice, attributing reasoning to figures without impersonating them. Not a fifth worldview.

**Detective.** The fifth, terminal, read-only role. Reads the frozen trace and hunts for
**leakage** — knowledge a figure used that no sanctioned channel accounts for. Produces a standalone
report. Separated from the Editor because the agent that wrote the answer is the wrong one to
certify it clean.

**Researcher** *(utility)*. Supplies current, decision-relevant facts, claim-by-claim, preserving
disagreement. Not an essayist; never fabricates a missing quantitative premise.

**Oracle** *(utility)*. A neutral modern-concept bridge a figure may request when it hits something
beyond its lifetime. Knows the epoch, not the figure's identity (names are redacted from what it
is sent). Tells the figure what the modern world contains; the figure's corpus determines what it
thinks about it.

---

## The historical agents

**Corpus.** A figure's approved body of **primary authored material only** — the sole evidence it
may reason from at runtime.

**Corpus Manifest.** The frozen record of *what evidence exists* for a figure: works, translation,
chronology, provenance, rights, exclusions. If a work is not in the Manifest, the figure may not use
it.

**Persona Dossier.** The frozen, human-reviewed derivation of *how a figure reasons*, structured as
**Logos** (reasoning style), **Ethos** (deliberative temperament) and **Pathos** (rhetorical voice),
plus tensions and provenance. Supplied in full on every runtime call. Priority order: evidence
fidelity → deliberative integrity → temperament → voice.

**Epistemic Horizon.** The frozen record of *what a figure could plausibly know without a modern
bridge* — lifetime/epoch, available concepts, post-lifetime concepts, anachronism hazards. The
figure uses it to know when to call the Oracle.

**Machine-proving four.** Marcus Aurelius, Plato, Frederick Douglass, Charles Darwin — the subset
the whole machine is proved on before the roster is scaled toward twenty-four. Chosen for
corpus-shape spread, not fame. **Not** a provisional roster; the twenty-four stands.

---

## Leakage

**Leakage (contextual / epistemic).** A figure using *illegitimate* knowledge — modern facts not
supplied, its own biography from pretraining, post-lifetime concepts the Oracle didn't bridge, or
knowledge of the panel beyond the transcript. The boundary is *selective* (no illegitimate
knowledge), not absolute (a figure needs general competence to read its corpus).

**Hard breach.** Trace-verifiable, high-confidence leakage: a concept/fact used that no sanctioned
channel accounts for.

**Soft breach.** Flagged, low-confidence leakage: reasoning that *smells* post-epoch but can't be
pinned to an unsanctioned channel.

**Oracle cross-check.** The Detective's deterministic core: for every out-of-horizon concept a
figure used, was there a *logged Oracle bridge*? A modern concept with no matching Oracle call is a
near-certain hard breach — detectable from records, not judgement.

**Self-limitation clause.** The mandatory line in every Detective report: soft-breach detection is
done by a model carrying the same contamination it hunts, so *absence of flagged breaches is not
evidence of clean reasoning.* Without it, the report manufactures counterfeit certainty.

---

## Orchestration terms

**Archetype.** One of eight question types (Moral/Ethical, Strategic/Competitive,
Political/Institutional, Economic/Systemic, Psychological/Interpersonal, Scientific/Epistemic,
Personal/Existential, Social/Cultural). The Host assigns one primary + up to two secondary; they
influence cast selection but don't reserve seats.

**Complexity rubric.** Five dimensions (value conflict, interpretive ambiguity, cross-domain
interaction, challenge value, consequence/stakes), each scored 0–2, max 10.

**Topology threshold.** The locked routing rule: **0–4 → hub-and-spoke, 5–10 → token-ring.** No
qualitative override.

**Hub-and-spoke.** Topology where the four figures reason independently, once each, in parallel;
the Editor reconciles afterward. Fast; contradictions between figures surface only at the Editor.

**Token-ring.** Topology where figures deliberate in turn around a shared transcript for up to four
rounds, reacting to each other. Round 1 is blind. The only topology with genuine cross-examination;
the most exposed to counterfeit certainty.

**Blackboard.** A third topology from V1 (shared external store; a deliberate anti-pattern),
**removed in V2.**

**Round 1 baseline.** The figures' independent first-round positions, persisted so any value added
by interaction is legible as a *delta* from it. Topology value is observed from these deltas,
**never scored.**

**Seat rotation.** In token-ring, the deterministic per-round reassignment of figures to speaking
positions (R1 ABCD → R2 BCDA → …), to distribute first/last-speaker bias.

**Direct question** vs **direct challenge.** Two structured token-ring objects. A *question* is a
procedural obligation (max one outstanding per figure; must be answered first; blocks early
termination). A *challenge* is visible contention (max two unresolved per figure; no hard response
obligation; doesn't block termination).

**`insufficient_corpus_basis`** vs **`cannot_access_corpus`.** The first is a *valid epistemic
outcome* — retrieval worked but the corpus gives no defensible basis; the figure stays in the panel.
The second is a *figure failure* — retrieval broke technically; no pretrained fallback allowed.

**Degraded** vs **hard fail.** One failed figure degrades a run: it is marked, and the Editor names
the missing perspective. Two or more hard-fail it: no synthesis. A structural role's failure
(Host, required Researcher, Editor) also fails the run. Every failed run's `summary.json` names the
stage, role, figure and class in its `failure` annotation.

**`budget_exhausted`.** The run's spend cap (`--run-cap`, $0.20 by default) or the account's quota
was reached. The run stops; it is never counted as a figure's failure. Inside the Detective, the
stop is recorded and the run completes.

**`internal_error`.** An unexpected exception from our own code in a figure's turn. It fails the
run rather than degrading it, so a bug never reads as a figure's missing perspective.

**`oracle_unresolved`.** The concepts a figure asked the Oracle about whose requests failed
technically, recorded by code on the turn. The figure continues and is not failed.

**Disposition label.** The Editor's verdict shape, exactly one of `recommended_conclusion`,
`balanced_split`, `insufficient_basis`. No numerical confidence score.

**"What would change the answer?"** A mandatory element of every synthesis — what new evidence or
argument would move the conclusion.

**Model-tier steering** *(parked)*. Using the same complexity rubric that picks topology and cast to
also pick *which model* a question or seat gets — a third mapping from one score, needing no new
machinery. Named in Decisions A5; not built in V2.

**Canonical question.** The Host's precise restatement of the user's question: the asker's meaning,
wording resolved, nothing added. The one thing about the question the Choir ever sees.

**Answer criterion.** One sentence saying what a response must address to answer the canonical
question. Kept in the decision record; the Editor checks contributions against it; the Choir never
sees it.

**Governing unit.** For a compound or nested question, the subquestion with the highest total. Its
total decides the topology for the whole run.

**Would reject.** The cast gate's recorded prediction that a selected figure's corpus is weak for
the question. On a roster of four the gate cannot act, so it predicts; retrieval tests the
prediction.

---

## Horizon and Oracle terms, as built

**Lineage.** One concept through time, as an ordered list of senses — shared by every figure.

**Sense.** One era's meaning of a concept: Galen's circulation, Harvey's, the modern one. Records
when and where it appeared, its signalling terms, its revealing markers, and its sources.

**Available / beyond / unreached.** For one figure: the sense its world had; senses that came
after its horizon year (anywhere); senses that existed in its time but outside its world.

**Bridge distance.** How many steps beyond what a figure has a sense lies, counting the sense
itself. Diocletian's price edict is 1 step beyond Marcus; the smartphone is 6.

**Breach term.** A word that signals a sense beyond the figure — matched by stem, after removing
every word one of its own senses uses ("energy" is Aristotle's, so it is not one).

**Marker.** A claim that reveals a sense ("a pill can reduce anxiety by acting on the brain"). Catches old words in new
senses, which terms cannot.

**Anchors.** The things from the asker's own world an Oracle explanation is built on.

**Reconciliation.** The deterministic check after each turn: every breach term the figure used,
against the channels that could have sanctioned it.

**Unbridged use.** A breach term with no sanctioning channel — a candidate hard breach.

**Bridge uptake.** The breach terms in a figure's answer that a particular Oracle bridge
sanctioned — the trace's evidence of a bridge's effect on reasoning.

**Horizon gap.** An Oracle request for a concept the Horizon doesn't map — a gap the figure found
itself.

---

## Retrieval terms, as built

**Surfaced → opened → cited.** The three things that can happen to a passage in a turn. A search
*surfaces* it (in the 8 the figure is shown, as a preview); the figure *opens* it (reads the full
text); the figure *cites* it (uses it as evidence). Each is logged, and a catch can be lost at any
step.

**Preview.** The first ~200 characters of a surfaced passage: all the figure sees until it opens
one. Whether preview length changes which passages get opened is untested.

**Source of a result.** Which search path put a passage in the merged 8: `lexical_only` (keyword
search alone), `semantic_only` (meaning search alone), or `both`.

**Semantic-only catch.** A relevant passage only meaning search found, which the figure then
opened and cited: the Phase 0 failure, caught. First seen in Phase 2 (V.36).

**Citation check.** The set arithmetic run after every figure turn: cited but never opened,
opened but never surfaced, cited ids outside the corpus, and the source of each citation.
Signals, not verdicts.

**Bound tools.** A figure's corpus tools, created fresh each turn from its own index, with the
per-turn budgets held inside the binding: there is no route to another figure's corpus, and
nothing carries over between turns.

---

## Research terms, as built

**Fact pack.** What the Researcher returns, checked by code: per gap, accepted claims (each with
its source, tier, date and verbatim extract) or a line saying why there is none ("searched, not
found"; "claims did not pass checks"). Figures see a view of it without URLs or extracts; it is
frozen before deliberation (Decisions M3).

**Extract.** A passage the Researcher copies word for word from a page our code fetched, to back
a claim. Code checks it is on the page (`matched_on` says how exactly) and that every number in
the claim is in it; whether the claim says more than its extract is left to readers (M2, M7).

**Ritual citation.** Citing every supplied fact in every turn, whether relied on or not: a naming
rule satisfied without being met. Seen in all 44 turns of 7b.2's live stage (M7).

**Exceptional intervention.** The one mid-run Researcher run a token-ring may have, approved by
the Host's check after a round; its facts are appended for every figure from the next round, and
`substrate_changed` marks the change (M8).

---

## Discipline

**Stateless run boundary.** Each run is a closed island; nothing from a prior run enters a later
one. *Run = isolated execution; Trace = record of it; Experiment = external comparison across
completed traces.* A hard property, not a limitation.

**The load-bearing principle.** Concentrate model capability where it converts into quality (Editor,
Detective, Host), floor it where the role is narrow (figures, Oracle). Carried from V1 — and in V2
treated as a hypothesis to test seat by seat, not an assignment (see *promotion on evidence*).

**Effort is a ceiling, not a floor.** Reasoning effort sets how much a model *may* deliberate, not
how much it *will*. Found in Phase 1: the Editor at `high` reasoned for zero tokens on an easy
task. So raising effort is cheap — it costs only when used — but it can't force depth on a task
the model judges easy.

**Promotion on evidence.** Every role starts on one cheap model, with reasoning effort as the
per-role dial; a seat moves to a stronger model only when its own trace shows the cheap one costing
quality, proven by re-running the same frozen input on both and comparing side by side
(Decisions H1). The Editor is the likeliest first. Tier 4 of the mitigation hierarchy, applied to the
instrument itself.

**Repo-as-truth.** The git repository is the durable record of *behaviour*; the documents carry
*intent and reasoning*. No duplication between them.
