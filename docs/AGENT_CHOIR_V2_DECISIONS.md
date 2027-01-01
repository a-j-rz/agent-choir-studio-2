# Agent Choir Studio V2 — Decisions

> **This is a notebook, not a guide.** It is the log of every choice, in the order it was made, and later
> entries amend earlier ones. For what is true today, read [What stands](WHAT_STANDS.md). It cites older design pages
> by name and section (System, Topology & Steering, Choir & Corpus and others). They were replaced when
> Phase 10 closed (Q19) and are in the repository's history, last at `1ac5f95`.

*The decision record. Every resolved implementation and hygiene choice as decision + rationale
+ rejected alternative, so a cold reader (or a helpful collaborator) does not relitigate a
settled call. The "deliberately not open" locks from the source design also live here. Genuine
open choices are marked as such.*

---

## How to read this

A decision recorded here is **settled.** Do not reopen it merely because a different choice is
defensible — the rationale and the rejected alternative are recorded precisely so the trade was
made once, deliberately. Items explicitly marked **OPEN** are the only live degrees of freedom.

Decisions resolved during the build carry the date they were settled, e.g. **RESOLVED
2026-11-12**, so the record shows what was decided up front and what was decided on evidence.

---

## A. Experimental frame

- **A1 — Purpose is layered, not single.** Historical deliberation is the visible mechanism;
  evidence-discipline-and-leakage is the stated learning target. *Rejected:* leading with the
  leakage framing alone (reads as an AI-cognition paper, loses the legibility of four minds
  actually arguing); and keeping leakage as one gotcha among many (buries the most interesting
  property of the instrument).
- **A2 — Seven observables.** Cost, speed (quantitative); quality, steering, question
  refinement, leakage, retrieval quality (qualitative). *Rejected:* six (leaving retrieval as
  un-named plumbing — it is where the whole epistemic claim is won or lost).
- **A3 — Topology value is observed, never scored.** Read from Round-1-baseline deltas. *Rejected:*
  a scalar "value" metric — it would be counterfeit certainty one level up.
- **A4 — Run-to-run consistency / self-improvement deferred.** Runs are stateless islands;
  cross-run analysis is external-only and never feeds back. A self-improving version is a named
  future build on the arc, not this one. *Rejected:* any compounding loop in V2.
- **A5 — Model-tier steering is parked, not a new experiment.** The same complexity/ambiguity
  rubric that steers topology and cast could equally steer *which model* a question or seat gets —
  a third mapping (score → model tier) alongside score → topology, needing no new observable and
  no new machinery. It is the per-question resource allocation that tier 4 of the mitigation
  hierarchy already names. Not built in V2. *Rejected:* treating it as a separate experiment (it
  is the same idea, not a new one); and adding it as a third live Host dial now (a third
  dynamically steered variable would blur attribution while the machine is still being proven).

## B. Retrieval stack

- **B1 — Hybrid retrieval: BM25 (lexical) + vector (semantic) + explicit merge.** Visible by
  construction. *Rejected:* semantic-only (misses exact-term matches in period language) or
  lexical-only (misses paraphrase).
- **B2 — Fusion by Reciprocal Rank Fusion (RRF).** Simple, no tuning, robust to the score-scale
  mismatch between BM25 and cosine. *Rejected:* normalized weighted merge (needs weight tuning,
  less robust); learned rerankers (opaque, against the legibility ethos).
- **B3 — Vector index: brute-force numpy cosine (or FAISS-CPU) per figure.** For 24 modest
  corpora a vector DB is unnecessary; flat cosine is maximally legible. *Rejected:* Chroma /
  hosted stores (opacity; sends nothing local).
- **B4 — Embeddings: one shared local model across all 24 indexes — `BAAI/bge-small-en-v1.5`,
  run with `sentence-transformers` on CPU.** **RESOLVED 2026-11-21.** 384 dimensions, 512-token
  input, MIT licence. Model id, pinned revision, pooling (CLS), normalisation and the query
  instruction live in `core/config.py` and are asserted at load — each is a silent failure if
  wrong. No chunk may exceed the token limit: checked before embedding, never truncated.
  *Rejected:* `all-MiniLM-L6-v2` (256-token limit would truncate longer sections); `fastembed`
  (defaults to a third-party quantised ONNX export and a library-chosen prefix — two silent
  choices); hand-rolled ONNX inference (legible, but a pooling error would go uncaught); OpenAI
  embeddings API (sends the corpus to the cloud); per-figure embedding tuning (locked out for V2).
- **B5 — 24 physically separate indexes, not one index with metadata filters.** Corpus
  boundaries enforced by construction, not by query hygiene.
- **B6 — What a search shows the figure, and how deep the merge looks.** **RESOLVED
  2026-11-21**, on Phase 2 evidence. Each list contributes its top **8** to the RRF merge
  (k = 60); the figure sees the merged top 8 as passage id, locator and a ~200-character
  preview — **no scores or ranks**, and full text only by opening. Budgets (4 searches, 8 opens,
  context window ≤ 2 within one book) are enforced in code, and a refusal returns an error to the
  model rather than raising. All values live in `core/config.py` and are snapshotted per run.
  *Rejected:* depth 15 or 30 (measured: deeper lists add passages both methods agree on, which
  crowd out the single-method catches — 2 survived at depth 8, 1 at 15, 0 at 30); full text in search
  results (makes opening meaningless, so "passages opened" stops being observable); showing
  scores (invites reasoning about numbers instead of text); prompt-only budgets.
- **B7 — Chunk limits: model-independent words, model-specific token gate.** **RESOLVED
  2026-11-21.** Chunking splits by words (380 for Marcus; paragraph, then sentence, then
  semicolon), so the recipe never depends on an embedding model. Before embedding, every chunk
  is measured in the model's own tokens and the build fails if any exceeds the limit; nothing is
  ever truncated. *Rejected:* chunking by model tokens (re-chunk on every model change);
  allowing truncation (the library cuts silently, so damage would be invisible).

## C. Utilities & orchestration

- **C1 — Researcher runs on the shared default model (see H1), with a search tool, configurable.**
  *Revised 2026-11-12:* originally placed on a stronger tier because source-quality judgement needs
  capability. Under H1 every role starts on the same model and is promoted only on trace evidence;
  the Researcher is a candidate for promotion if its claim-by-claim source handling proves weak in
  Phase 7. *Rejected:* pre-assigning a stronger tier before any evidence exists.
  Native-vs-app-mediated search was **OPEN**, decided after reviewing current tooling. **RESOLVED
  2026-12-02:** app-mediated, through Exa, search only; our code fetches every page (M1). The
  Researcher stays on Luna; Phase 7 ran no promotion test (H1).
- **C2 — Ambiguous-stop adjudicator deferred.** Build deterministic stop first; add a narrow
  model adjudicator only if empirically needed. *Rejected:* a stop-controller abstraction up
  front.
- **C3 — Editor is one call, two phases (audit → synthesis), built to split if forced.** The
  target is one call; the code must allow audit and synthesis to become two calls if a long
  token-ring run's context or quality demands, without baking "one call" into the schema.
  *Refined 2026-11-30:* token-ring starts on the one call; the split is tested on frozen
  token-ring inputs (K20).
- **C4 — Detective runs inside the run boundary but terminal and read-only**, emitting its
  verdict to the trace and instrumentation panel (not the main user answer). *Rejected:* a fully
  external post-run utility (would make leakage optional rather than a headline output of every
  run). *Placed 2026-11-30:* built at the end of Phase 6, with the scorecard (K19).
- **C5 — What the Oracle receives, and how identity is kept out.** **RESOLVED 2026-11-25.** Our code
  composes the input: the profile's epoch line; the concept; from the figure's compiled Horizon,
  the asker's own sense of that lineage, the target sense and its bridge distance (or, for an
  unreached sense, that it existed outside the asker's world; or, for an unmapped concept, that no
  counterpart is recorded); and the figure's own words on where it met the concept, capped at 300
  characters. Never the figure's name, corpus, dossier, the user's question or the rest of the
  turn. Name tokens in the figure's own words are redacted to "[name]" in what is sent; the trace
  keeps the original, the flag and the redaction; the composed input is asserted free of name
  stems. *Rejected:* epoch only (the Oracle must guess what the asker knows and anchors in modern
  ideas); full context (the Oracle drifts into answering the question); blocking a flagged request
  (loses a legitimate bridge); sending a flagged name (breaks "Oracle knows epoch not identity").
  Descriptions cannot be redacted — the barrier stays soft, as System §7 says.
  *Live evidence 2026-11-30 (K22):* the question reaches the Oracle through the figure's own
  words, and one bridge answered it.

## D. Trace storage

- **D1 — One directory per run:** `traces/<run_id>/{events.jsonl, raw/, summary.json,
  detective.json}`. V2 runs have far more sub-events than V1 (retrieval, tool calls, rounds,
  Oracle); a per-run directory keeps raw payloads separable and the leakage report readable in
  isolation. *Rejected:* V1's single flat JSONL (drowns); SQLite (premature — adopt only if
  cross-run querying becomes genuinely useful). Exact internal layout is **OPEN** within this
  shape.
- **D2 — Persist raw AND normalized outputs; every normalized object carries `schema_version`.**

## E. Persona & epistemic artefacts

- **E1 — Persona Dossiers and Epistemic Horizons are offline-generated, human-reviewed, frozen,
  versioned repo artefacts** — never runtime-generated summaries. **Horizon method RESOLVED
  2026-11-25:** a shared tree of concept *lineages* — each a sequence of era-specific *senses*
  with dates, the traditions they reached, prerequisites, signalling terms, revealing markers,
  sources and confidence — plus a small per-figure *profile* (horizon year, milieu, traditions,
  exceptions, an epoch-only description for the Oracle), compiled deterministically into each
  figure's Horizon. The compiled file is what is reviewed and committed; a source hash makes it
  detectably stale. Seeded only for the questions in hand and grown on trace evidence.
  *Rejected:* handwritten per-figure Horizons (24 inconsistent lists, no shared structure, no
  bridge distance); importing a full external taxonomy as the backbone (none model senses
  through time, and "comprehensive" becomes the project); unreviewed model-generated Horizons.
  External anchors kept light: a Library of Congress main class and an optional Wikidata id
  per lineage. Dossier generation prompt and regeneration policy remain **OPEN**. *Refined
  2026-11-25, in Phase 3:* terms are matched by stem through BM25's own `analyse()`; terms
  containing digits are rejected; the compiled file is at schema 2. **OPEN, on Phase 3
  evidence:** whether a figure's prompt includes its own era's senses — the 3c A/B ran one turn
  per cell; two of condition B's three Oracle requests quoted the block back. Phase 5 runs on
  condition A and on the stand-in prompt (K2); both questions stay OPEN.
  *Refined 2026-11-28 (C1):* coverage-probe questions are generated blind, per figure: one builder
  call naming no figure, year or context, written once and never curated (Marcus's were the Phase 3
  questions in hand). No-imprint rule: nothing in a profile, milieu or lineage may originate from
  example questions or working conversation; every entry traces to a source about the world. A term
  belongs to a sense only if it names that sense's concept as it existed at the sense's date; a
  later product or system gets its own later sense. Self-collision gate: no breach term may match
  the figure's own chunk text by stem sequence; made permanent in T2 (`scripts/horizon_gate.py`,
  K11). Known bias, recorded and not deepened by us: the tree's first 15 lineages were shaped
  by three owner-chosen questions.
  *Refined 2026-12-05 (coverage slice, O6–O12):* breadth now comes from a class-stratified probe,
  not from each figure's probe; each lineage records the traditions researched; compile refuses
  a figure with unresearched cells.
- **E3 — No figure prompt may contain a breach term.** **RESOLVED 2026-11-25.** The filled prompt
  is checked with `find_breaches` before every turn and the turn raises on any hit. *Rejected:*
  listing the figure's breach terms in its prompt (hands it the modern vocabulary); trusting
  curated text (the guard caught "investors" in the Horizon's own summary before any run).
- **E2 — Corpus texts and built indexes are gitignored; Manifests, chunking config and
  build/acquisition scripts are committed.** The repo carries a reproducible *recipe*, not the
  texts. See G.

## F. Starting subset

- **F1 — Machine-proving four: Marcus Aurelius, Plato, Frederick Douglass, Charles Darwin.**
  Chosen for corpus-shape spread (aphorism / dialogue / oration / scientific prose). **Darwin
  kept over Descartes**: Descartes' treatise shape overlaps Plato's, Darwin's scientific prose
  is unique in the set, and Darwin stress-tests the Oracle hardest. *Descartes* recorded as the
  strongest reserve/swap-in if priority ever shifts to epistemic-discipline fit. This is a
  machine-proving set, **not** a provisional roster; the 24 stands.

## G. Repository & identity hygiene

*Context: the V1 public repo leaked a corporate email address — not in repo contents, but in
commit author metadata. V2 must expose no corporate identity of any kind.*

**RESOLVED 2026-11-12 — all layers set before commit one, and verified:**

| Layer | What was done | Evidence |
|---|---|---|
| Commit identity (G2) | Per-repo identity set to the GitHub `noreply` address before the first commit; "block command line pushes that expose my email" enabled | Every commit's author *and* committer is the noreply address; a deliberate test commit carrying a real address was pushed and **rejected by GitHub (GH007)**, then deleted locally |
| SSH key (G3) | Fresh dedicated key with a neutral comment, reached only through its own host alias with `IdentitiesOnly`, so no other key is ever offered | Verbose SSH confirms only the dedicated key is offered and accepted |
| API key (G4) | Fresh project-scoped key, `.env`-only (mode 600), gitignored from commit one, with an enforced project spend cap | `.env` absent from `git ls-files`; requests fail at the cap rather than overspend |
| Contents (G1) | Every file scanned for identifiers before its first commit | `git grep` over all tracked files returns nothing |

- **G1 — No company / corporate identifier anywhere** — repo contents, commit metadata, SSH key
  comments, or config. Hard rule; the repo is public (at least temporarily) and must not be
  traceable to the corporate identity.
- **G2 — Commit author set per-repo, before commit one**, to a non-corporate address —
  **GitHub `noreply` address preferred** — with "block pushes that expose my email" enabled.
  This is the actual remedy for the V1 leak (which came from `git config user.email`). A
  per-repo `--local` config overrides the corporate global default, but only if set before the
  first commit.
- **G3 — Fresh SSH key with a neutral comment** (`ssh-keygen -C "<neutral>"`), because the
  default key comment is `user@host` and on a corporate machine that carries a corporate string.
  Separate concern from G2 — the key authenticates the push, it does not author the commit.
- **G4 — Fresh, project-scoped API keys under the `axiontide.com` identity, `.env`-only,
  gitignored from commit one.** Key hygiene and account separation — **explicitly not** the
  email remedy (keys were never the leak vector).
- **G5 — The three layers (G2 author, G3 key comment, G4 API keys) are independent.** Doing one
  does not cover the others; a pristine SSH key with an unchanged git config reproduces the exact
  V1 leak. All three set at setup.
- **G6 — Repo is public for the duration of the build; visibility afterwards is the owner's call,
  made at the end.** *Revised 2026-11-12* from "public only as a temporary verification window,
  then private".
  Claude Code retains full access via the local clone throughout (public/private is irrelevant
  to it). This chat surface can fetch the repo only while public; once private, the standalone
  context pack is the sole re-grounding artefact — which is why the pack embeds all context and
  assumes no repo access.
- **G7 — The existing V1 repo's historical commits still contain the corporate address.**
  Leaving, history-rewriting, or deleting V1 is the owner's separate call and is **not** part of
  the V2 build; the G2 fix does not reach backwards into V1.
- **G8 — The identity scan is a script and a pre-commit hook, its terms kept outside the
  repository.** **RESOLVED 2026-12-01 (owner, on Claude's recommendation).** `scripts/
  identity_scan.py` scans the staged diff (the hook, installed by `--install`) or every tracked
  file (`--all`) for terms read from a file outside the repository, so the guard never names what
  it guards; a missing or empty terms file refuses rather than passes. Proven in the design chat:
  its self-test; a scratch repository where a clean commit landed and a commit with a listed term
  was refused; a mutation of the matcher caught by the self-test and restored by hash. *Its first
  run over the repository* found six mentions, since the first commit, of a project name from
  outside this one, in Lineage V1, the Experimental Frame (§9) and Leakage & Detective (§9): no
  corporate identifier, so the earlier `git grep` never looked for it. The passages were reworded to
  keep their facts without the name (V1 prepared for "a broader class of system"; §9 became "The
  transfer to real systems"). Git history is deliberately left unchanged: rewriting a public
  history removes no copies and makes the record less trustworthy. *Rejected:* a terms list
  committed to the repository (it would publish what it protects); a scan that passes when it has
  no terms (a guard with nothing to look for is not a guard); rewriting history.
- **G9 — All rights reserved; the repository stays public.** **RESOLVED 2026-12-01 (owner).** A
  `LICENSE` and a README line state copyright, held under the GitHub handle `a-j-rz` (a personal
  name would link the repository to an employer, against G1), with no licence granted beyond what
  the law and GitHub's terms allow. The owner keeps the repository public (G6 unchanged). The
  Purpose page keeps to the learning case; its table of possible applications moved out of the
  repository. *Rejected:* an open-source licence (grants rights the owner may want to keep); making
  the repository private now (Claude's recommendation; the owner's call is public).

## H. Model identifiers

- **H1 — Every role starts on one model, `gpt-6-luna`; reasoning effort is the per-role dial; a
  seat is promoted only on trace evidence.** **RESOLVED 2026-11-12**, after verifying current
  names, pricing and tool support against OpenAI's model pages. The originally intended tiered
  dispositions (Host on a mid tier, figures and Oracle on the cheap tier, Editor and Detective on
  the strongest) are kept as *hypotheses about where capability converts to quality*, to be tested
  rather than assumed. The **Editor** is the likeliest first promotion: in Phase 5 its first real
  run is repeated on a stronger tier over the *same* frozen deliberation, and the two syntheses are
  compared side by side — V1's Aggregator test, one variable at a time. If the Editor is promoted,
  the Detective becomes the only audit seat still sharing the figures' model, and is next to
  examine. Model choice remains configuration, not architecture, in one config location.
  *Rejected:* fixing the tiered mapping up front (assumes the answer the instrument exists to
  measure); a single model with no per-role dial (removes the cheapest way to differentiate seats).
  *Refined 2026-11-12, from Phase 1 evidence:* **effort is a ceiling, not a floor** — the Editor
  at `high` reasoned for zero tokens on an easy task, so effort *permits* deliberation and only
  costs more when the task uses it. Hence the order for a struggling seat: **raise effort first,
  promote the model second.** Effort is the fine dial, the model the coarse one, topology coarser
  still. And if a seat struggles on a task it judges easy, more effort won't help — that points
  straight at promotion or at the prompt.
  *Refined 2026-11-30, the Editor model test (5d; owner's decision):* **no promotion; the Editor
  stays on Luna at `high`.** One frozen input (the pay-rise run, `20261130T102223Z-b517`), three
  Editor versions, one sample each; all three valid, every check passed, all
  `recommended_conclusion`: Luna `high` ($0.0047, 5,794 reasoning tokens), `gpt-6.1-terra` at `high`
  ($0.029, 1,870), `gpt-6.2-sol` at `high` ($0.049, 985). Effort came first, as above: Luna at `max`
  did not finish within the 180-second request timeout on either attempt (owner-reported), so `max`
  is impractical for this seat. Read blind from a shuffled packet (`scripts/editor_blind.py`, its
  key sealed by SHA-256 until scored), the owner preferred Terra's answer. Claude, not blind (it had
  seen the replays' output), judged Luna's audit the most precise and Terra's answer the most
  useful, and noted that Terra's answer adds a caveat no figure raised (hours and deductions): a
  small breach of "not a fifth voice" (System §5). The owner's reading: Sol tighter but less
  complete; Luna the least willing to opine. The owner's prediction before the data, that any gain
  would come from the model and not from effort, held. *Rejected:* promoting Terra on one sample at
  six times the cost, part of its edge a fifth-voice addition. To revisit in Phase 6. *Owner's
  hypothesis:* in token-ring the figures reason across rounds, so the Editor needs less reasoning
  and more synthesis, while its audit grows with the transcript. With 5d's split (Luna's audit the
  most precise, Terra's answer preferred), that points at C3's two-call Editor: an audit and a
  synthesis, each with its own model and effort. A hypothesis for Phase 6's design, not a decision.
  The preference was partly for the answer's voice, a prompt question too (Luna wrote "the
  recipient", after a third-person canonical question). *Mechanics:* `gpt-6.1-terra` and
  `gpt-6.2-sol` priced in `core/config.py` (H3, checked 2026-11-30), assigned to no role;
  `call_model` and `call_editor` take an optional config; `editor_replay` takes `--model` and
  `--effort`. *Lessons:* with the override deliberately dropped inside `call_model`, `editor_bound`
  still reported Sol while the request went to Luna, so the request and its price prove which model
  ran, not the event that announces it. Claude's design first priced a superseded `gpt-6-sol` and
  called Sol one step above Luna; the owner caught that Terra (6.1) sits between them, before any
  call was made on the old model.
  *Closed for the Editor 2026-12-01 (6e, L11):* on four frozen token-ring inputs, read blind, the
  one call on Luna at `high` was kept against a Luna audit followed by a Luna or a Terra synthesis;
  the owner preferred the one call on all four. No promotion. The Detective is the next seat to
  examine, as above.
- **H2 — The Responses API is the only model-call surface.** **RESOLVED 2026-11-12.** Current
  models require it for tool calling (or allow Chat Completions tool calls only with reasoning
  switched off), and a single call shape keeps the Phase 1 model-call wrapper simple. Proven live
  by the Phase 0 spike (`spikes/`). *Rejected:* Chat Completions, as in V1 (a dead end for tool
  calling on the current generation).
- **H3 — Re-verify model names at each phase that first uses a new seat.** Names and pricing
  drift; the page for any model is checked before it enters config.
- **H4 — Contributions arrive as structured outputs, parsed item by item.** **RESOLVED
  2026-11-21.** A figure's final answer is constrained by a JSON schema (`text.format`). Each
  output message item is parsed separately and exactly one must validate; anything else fails
  loudly with the texts in the trace — never repaired, never guessed. (`gpt-6-luna` has been
  reported to return an extra message item occasionally.) *Rejected:* a "submit contribution"
  tool (an extra round trip every turn, and it blurs "wants a tool" with "is done"); free text
  parsed afterwards (fragile).

## I. Documentation layout

- **I1 — The non-technical glossary lives at the repo root; the rest of the pack lives in
  `docs/`.** **RESOLVED 2026-11-12.** The glossary is the doc a non-engineer opens first, so it
  sits beside the README, as in V1. One copy only, keeping its full name so every reference in
  the pack still matches. *Rejected:* keeping it in `docs/` (buried for its main reader);
  duplicating it in both places (two copies drift).
  *Revised 2026-12-14 (owner):* the glossary moves to `docs/` with the rest of the pack, and the
  project's `CLAUDE.md` to `.claude/` (Claude Code reads either place); only the README stays at the
  root among the docs (with `LICENSE`, which GitHub reads there). The README's table links to the
  glossary, which serves its first reader.

---

## J. The Host

- **J1 — Three structured calls, model judges, code enforces.** **RESOLVED 2026-11-25.** Call 1
  triage and framing; call 2 classification and scoring; call 3 cast. No tools, one round trip each.
  The model makes every judgement; code does every rule: totals, the highest unit, the threshold,
  topology and its rule string, and the checks on outcomes, archetypes, units and the cast. The model
  has no field for a total or a topology, so "no Host override" holds by construction. *Rejected:* one
  call (no cheap exit after triage; scoring would see the raw wording); one call per step (archetypes
  and cast are coupled); an agentic Host with tools (System §3: a governed specification, not an
  improvising agent).
- **J2 — Each call sees only its own inputs.** **RESOLVED 2026-11-25.** Call 1: the original
  question. Call 2: the canonical question only. Call 3: the canonical question, the archetypes and
  the roster, never the scores or the original wording. Interpretive ambiguity is therefore scored on
  what remains after triage. *Rejected:* every call sees everything (contamination invisible in the
  trace); scoring sees both wordings (double-counts ambiguity triage has already resolved).
- **J3 — The answer criterion.** **RESOLVED 2026-11-25.** Call 1 writes, with the canonical
  question, one sentence saying what a response must address. It stays in the decision record; the
  Choir never sees it. The Editor uses it in Phase 5. *Rejected:* sending it to the Choir (breaks the
  locked boundary); a third figure status (self-assessed relevance); no criterion (the standard would
  live in the Editor's private reading).
- **J4 — The Choir boundary, in three layers.** **RESOLVED 2026-11-25.** `ChoirInput` (canonical
  question and fact pack, frozen, `extra="forbid"`) is the only type a figure will receive. The
  canonical question is written before classification exists, by a prompt with no archetype or rubric
  vocabulary. A tripwire fails the run if the canonical question introduces Host phrases absent from
  the original (exact phrases; hyphen, underscore and space equivalent). Plain-word framing is not
  caught; that stays with a reader. *Rejected:* one object with a do-not-forward convention; a
  word-level label guard (false failures on "economic"); a model check of the restatement (a
  cross-checking pass, out of scope).
- **J5 — Triage outcomes in Phase 4.** **RESOLVED 2026-11-25.** Every outcome completes the run;
  the outcome is a separate field from run status. `clarify` is terminal until Phase 5.
  `reframe_or_reject` with a suggested question records `reframed`, without one `rejected`.
  *Rejected:* a separate call for direct answers; deflections recorded as failures.
- **J6 — The degenerate cast: assess first, record the gate as a prediction.** **RESOLVED
  2026-11-25.** Every roster figure is assessed (reason, then rating) before selection; corpus
  suitability is judged only from the supplied manifest and is `unassessable` exactly when no corpus
  is built. The cast stays exactly four (locked). Where the gate would reject, code records
  `would_reject`; Phase 5 tests it against retrieval. A "no viable panel" stop is parked for Phase 9.
  *Rejected:* a variable cast of 2–4 (re-specifies the ring, the stop rule and the failure rule; adds
  a third steered variable; and lets a coarse metadata judgement pre-empt the figure's finer one at
  retrieval).
  *Refined 2026-11-29 (C3), the probe case:* `host_probe`'s J6 case ("a not-built figure rated
  strong") named Douglass as its not-built figure, so building him broke it. It now patches
  `load_roster` with the real roster, its first built figure marked `not_built` (derived, not
  named; figure-agnostic, like K12's case 18). Shown failing by mutation in the build session;
  `host_probe` 46/46 (`bd90dfc`).
  *Amended 2026-12-08 (owner, on Claude's recommendation; O40):* corpus suitability is judged from
  the summary and the passages one search of each built corpus returns for the canonical question
  (`72ca1eb`), no longer from the Manifest alone.
- **J7 — Clarify and correction need an in-run pause; it is built once, in Phase 5.** **RESOLVED
  2026-11-25.** Resubmitting as a new run cannot serve the correction boundary: the new run's Host
  could choose a different cast from the one the user reviewed. *Rejected:* building the pause in
  Phase 4 before its necessary user; two mechanisms.
- **J8 — Rubric anchors, calibrated by blind readers.** **RESOLVED 2026-11-26.** The anchors live
  in `prompts/host_score.md` and are versioned by its hash (v2: `76b8a055…`). Value conflict counts
  foundational beliefs as well as competing goods, judged by the broad middle of informed opinion;
  ambiguity is scored as a reader who did not write the question, and readings that lead to the same
  deliberation don't count; a domain is a field of knowledge, and 2 needs the answer to turn on a
  named interaction; challenge value 2 needs premises an exchange could test. Every dimension starts
  at 0, and each rationale ends with why the score is not one lower (or, for a 0, not one higher). Calibrated against two
  independent blind readers on fresh questions; questions seen while writing a prompt are regression
  checks only. *Rejected:* unanchored scoring (unstable by construction); calibrating toward a
  wanted topology (a quiet threshold override); tuning until one reader's numbers match (the target
  is convergence).
- **J9 — Prompt hygiene.** **RESOLVED 2026-11-25.** One stable prompt per call, hashed into every
  trace; variable content only in input items; no worked examples; test questions chosen after the
  prompt is frozen and never in it; each prompt asserted at load free of vocabulary its call must not
  see. *Rejected:* few-shot examples (imprinting); templated instructions (no meaningful hash, no
  cache).
- **J10 — `insufficient_corpus_basis`.** **RESOLVED 2026-11-30 (owner, on Claude's
  recommendation),** at the Phase 5 checkpoint. *Definition:* a figure declares it when its
  writings, as searched, give no defensible basis for the answer the question's criterion asks
  for. *The status stays binary; there is no partial form.* A figure with a basis for the principle
  but not for the quantity answers `grounded` and records the rest in `extrapolation`; the Editor's
  `answered_neighbour` classifies an answer to a nearby question. *Checks, as built:* figure side,
  `declared_without_search` (`choir/figure_turn.py`) and the `insufficiency` block (what was looked
  for, what was not found), present exactly when the status is declared (`Contribution` schema 2,
  K9); Editor side, the per-figure `answer_class` (`prompts/editor_hub.md`): `answered`,
  `answered_neighbour`, `declined_on_evidence`, `over_declared`, `under_declared`, and
  `not_contributed` for a failed lane; the Host's `would_reject` is the third view. *Evidence, and
  its limit:* in the three hub-and-spoke runs, 9 of 12 figure turns declared it, and every valid
  audit judged them honest declines. Those audits were written by the same model as the figures;
  no independent reader has read the 12 turns. *Finding:* the rubric routes contested questions to
  token-ring, so the questions reaching hub-and-spoke have been narrow, and these asked for a
  number, which no corpus supplies. Hub-and-spoke may draw declines systematically: a topology ×
  corpus effect, three samples. Numbers are meant to enter through Phase 7's fact pack.
  *Broadened 2026-11-30, a fourth run (`20261130T150207Z-0fe6`):* a narrow question asking for no
  number (bedtime reading at 30) drew two declines, and the Editor classed the other two
  `under_declared`. Triage had flagged a `needs_research` gap and the Researcher is not built. The
  pattern is modern facts with no fact pack, of which numbers are one case: in the four
  hub-and-spoke runs, 11 of 16 figure turns declared insufficiency.
  *Rejected:* a partial status (a safe middle option a model reaches for, which would swallow the
  signal). *Phase 7 (M4):* in three paired runs, figures with a fact pack declined in 7 of 20 turns,
  without one in 17 of 24; a pack holding only "searched, not found" changed nothing. Three single
  samples: a direction, not a size.

---

## K. Phase 5 — hub-and-spoke and the Editor

Agreed 2026-11-26 as design, before any Phase 5 code: these record what will be built, not what has
been. Each item is updated with evidence as its slice lands.

- **K1 — Two tracks that meet at the first four-figure run.** **RESOLVED 2026-11-26.** *Content:*
  corpora, Manifests and compiled Horizons, one figure at a time — Darwin, then Plato, then
  Douglass — through Marcus's pipeline (design here; a recipe-only offload; verification; the token
  gate on the owner's machine; profile, lineages, compile and coverage probe). *Machinery:* 5a the
  four-figure substrate (per-figure event labels; figure and embedding loads off the event loop;
  `figure_turn` takes `ChoirInput`; `Contribution` schema 2 with the J10 figure-side fields; four
  turns concurrent and isolated, one logged retry, the degraded / hard-fail rule; the independent
  baseline persisted); 5b the call-1 revision (K6); 5c the Editor (K7); 5d the Editor model test;
  5e the pause (K8). Machinery is tested offline until all four corpora pass the token gate. Two
  consequences of locked rules: a question the Host routes to token-ring stops after the Host with
  `topology_not_built`, never a silent hub-and-spoke (no threshold override, and token-ring is
  Phase 6); and the Editor model test is an offline script over a frozen Editor input, because
  previous-run traces never enter runtime. Darwin first because he adds one new variable (corpus
  shape) to a pipeline proven on one figure. *Rejected:* Plato first (shape and voice at once);
  serial content-then-machinery (the machinery waits on the slowest work for no reason).
- **K2 — Figure prompts in Phase 5.** **RESOLVED 2026-11-26.** All four figures run on the stand-in
  (`prompts/figure_standin.md`); dossiers stay with Phase 9 and their generation prompt stays OPEN
  (E1). No own-era Horizon block in the prompt (the 3c condition A); E1's question stays OPEN, and
  the compiled Horizon still serves the Oracle and reconciliation. The stand-in changes once, as a
  recorded change with a new hash: "in {translator}'s English translation" becomes an edition phrase
  from the Manifest (Darwin and Douglass wrote in English), and it gains one reading-rule slot from
  the Manifest, empty except for Plato (K4). *Rejected:* dossiers first (four content builds on an
  undesigned prompt, adding a per-figure variable); a short handwritten persona per figure (an
  unreviewed dossier by another name); repeating the Horizon A/B inside Phase 5.
  *Refined 2026-11-29 (C3):* the reading-rule slot is no longer Plato's alone: Douglass's
  Manifest carries one (K5). Marcus's and Darwin's are null.
- **K3 — Darwin's corpus.** **RESOLVED 2026-11-26.** *The Origin of Species*, 6th edition (1872;
  Gutenberg #2009), and *The Descent of Man*, 2nd edition (1874; Gutenberg #2300). Horizon year
  1882, knowledge at death, as for Marcus. The 6th edition is his final text, answers later critics,
  and is the first to use "evolution"; *Descent* gives him the moral sense, without which normative
  questions would leave him nearly always declining. Editorial apparatus not by Darwin is stripped.
  *Descent*'s Victorian views on race are primary and stay. *Rejected:* the 1859 1st edition (not
  his final view; inconsistent with a horizon at death); *Origin* alone; *Beagle*, *Expression* and
  the letters (Phase 9, on trace evidence).
  *Built 2026-11-27 (the corpus recipe; slice C1):* sources *Origin* 6th edition (#2009,
  `2b13c852…`) and *Descent* 2nd edition (#2300, `2911dfcc…`), CRLF bytes pinned; fetched 2026-11-27 by rsync from gutenberg.pglaf.org (owner-supplied),
  Project Gutenberg's own host and the canonical source (K14; the earlier "provisional" label is
  withdrawn). *Rule:* keep only prose
  Darwin wrote as argument. Stripped: the Gutenberg wrapper, title and edition matter, *Origin*'s
  three epigraphs, contents lists, part titles, chapter synopses (15 + 21), Dallas's glossary,
  indexes, Huxley's note on the brain, 57 figure captions, two tables, the *Nature* reprint line,
  and *Descent*'s preface sign-off and edition line. Kept: the Historical Sketch, Introductions,
  Preface, all chapters with their Summary sections, the 1876 Supplemental Note. *Footnotes:* all
  stripped (*Origin* 3; *Descent* 1,173, numbered per chapter) by a balanced-parenthesis scanner
  with a strict 1…n sequence per unit; seven source defects handled as exact-marker exceptions
  (five notes missing a closing parenthesis, two duplicate numbers). *Conservation:* non-whitespace
  characters per book, difference 0 for both. *Headings:* *Origin*: 75 italic section headings; *Descent*: 105 all-uppercase section headings (92 and 129
  heading spans including unit titles), except the five ch. XVI "CLASS II–VI" rules, kept as
  body text to match the run-in CLASS I. *Chunking:* a chunk never crosses a heading; Marcus's
  midpoint splitter, unchanged, plus two exclusions — no sentence boundary after a listed
  abbreviation or after initials — guarded by an independent end-of-chunk check. *Ceiling:* at 380
  words five chunks measured 521–530 tokens (dense Latin nomenclature), so `max_words` is 340 for
  Darwin only (Marcus stays 380). *Result:* 1,874 chunks; words min/median/p90/max 27/223/312/340;
  258 sentence-level splits; tokens 36/277.5/387/493, none over 512. `chunks.jsonl` `d4122ff0…`,
  identical on two machines at 340 (three agreed at 380) and rebuilt byte-identically again in the commit pass.
  `book` is the chapter-level unit (`origin-04`, `descent-supplement`…); locators read
  `Origin (1872), Ch. IV — <section>` and `Descent (1874), Pt II, Ch. VIII`, the supplement 1876;
  `translator: null` — Darwin is not a translation, and `list_my_works()` returns it as `None`
  (offline case). The preface sign-off strip is guarded too: removing its marker fails the build
  on "BECKENHAM". *Lessons:* a guard never seen firing is untested — emptying the abbreviation list
  left the 380-word build unchanged while the real failure (initials) sat next to it; all seven source defects surfaced through the strict sequence and balance checks; none was
  silently absorbed. Stale "only Marcus is built" assumptions were
  found in probe fixtures and one expectation; fixtures now derive from the roster, and
  expectations stay explicit literals, updated deliberately when a figure is built. *Rejected:*
  footnotes kept as separate note chunks (little value, more leakage surface); `book` as the whole
  work (context windows would cross chapter breaks); a token-aware splitter (couples the recipe to
  the embedding model); a ceiling of 350 or 360 (too little headroom).
  *Horizon built 2026-11-28 (slice C1):* profile `horizons/profiles/charles_darwin.json`; traditions
  european-modern, european-early-modern and greco-roman (all high) and latin-medieval (medium);
  Oracle epoch "An educated person in Britain in the later nineteenth century.", which deliberately
  omits "naturalist" (C5: epoch, not identity). *No-imprint rule:* nothing in a profile, milieu or
  lineage may originate from example questions or working conversation; every entry traces to a
  source about the world. The latin-medieval basis was first drafted from the very lineage it fixed
  (usury); the owner caught it, and it was rewritten from Darwin's education. *Fixes exposed by a
  second figure:* tea gained a european-early-modern entry (1658); "energy drink" moved from
  caffeine (1819) to a new `energy_drink` sense (1962); "power grid" moved from utility (1882) to a
  new `grid` sense (1926), adding "national grid". Principle: a term belongs to a sense only if it
  names that sense's concept as it existed at the sense's date. *Blind probe:* three questions from
  `scripts/generate_probe_questions.py` (`c6924820…`, 2026-11-27); the coverage probe, live (12
  calls, $0.0068), extracted 45 terms: mapped_beyond 3, near 3, unmapped 39. *Lineage growth:* new
  `climate` (regional, about −400; greenhouse_physics, 1824, available to Darwin; anthropogenic,
  1906; policy, 1992) and `productivity` (labour, 1776; measured, 1911; personal, 1967, medium);
  `messages_at_distance` gains video_call (1964) and internet (1969), and email's prerequisite
  becomes internet; `attention` gains multitasking (1966, medium). Personal boundaries is recorded
  as a gap, not seeded. *Kept out as terms:* bare "adaptation" (Darwin's own word), "climate
  change", "emissions", "productivity" (stems to `product`: 150 hits in Darwin's chunk text),
  "efficiency", "platform", "digital", "optimise". *Self-collision gate:* every breach term, stemmed
  by `retrieval.bm25.analyse`, may have zero stem-sequence matches in the figure's own chunk text.
  Its first run found 5 terms already committed: "tranquilizer"/"tranquilliser" (Marcus's own
  "tranquillity", 18 hits), "inflation" (Darwin 12, Marcus 1), "elasticity" (Darwin 6),
  "reinforcement" (Darwin 1); each was replaced by phrases or removed. Now 0 for both figures (148
  and 102 breach sequences), and shown able to fail (bare "productivity": 150). It was a
  brief-time check, made permanent in T2 (K11). *Re-probe (no calls):* Darwin's unmapped 39 → 16
  (mapped_beyond 13, near 16); what remains is one-offs, boundaries, "optimized", "screen", "tabs".
  The Marcus probe trace's classifications are unchanged by the removals: none of those words occurs
  in it. Compiled files: Marcus `57717ab0…`, Darwin `e33171c4…`, both `--check` current.
  **Closed 2026-11-28:** Darwin's Horizon is compiled, so the gap that barred casting him is closed.
  The candidate code guard stays parked, for C2 and C3: refuse to cast a built figure with no
  compiled Horizon.
- **K4 — Plato's corpus.** **RESOLVED 2026-11-26.** Jowett's translation, 3rd edition; the
  *Republic* from Gutenberg #55201 (Stephanus numbering throughout). Eight dialogues: *Republic*,
  *Apology*, *Crito*, *Phaedo*, *Gorgias*, *Meno*, *Symposium*, *Phaedrus*. Jowett's introductions,
  analyses and notes are stripped. Locators are Stephanus numbers where the source prints them and a
  plain sequence where it does not — never inferred by alignment. Every word Plato wrote is corpus,
  every speaker included; chunks are consecutive paragraphs within the word limit, cut at Stephanus
  sections where they exist, never mid-speech where avoidable, each recording the speakers labelled
  in it. Half the set is narrated rather than scripted (*Republic*, *Phaedo*, *Symposium*), so
  speaker-turn chunking cannot apply throughout. A reading rule (Choir & Corpus §8) reaches the
  figure through the stand-in's slot. *Rejected:* complete works (the *Laws* without Socrates;
  dialogues of doubtful authorship); the *Republic* alone; Socrates' lines only (loses the
  dialectic; presumes Socrates is Plato); a later translation (UK rights).
  *Built 2026-11-28 (the corpus recipe; slice C2):* sources #55201, the *Republic* (Jowett 3rd ed.,
  Clarendon Press 1888; `8a30ff0c…`); #76464, *Dialogues* Vol. II (Jowett 3rd ed., OUP 1892;
  released on Gutenberg 8 July 2025, per Project Gutenberg's record for eBook #76464; `504709b2…`),
  for *Meno*, *Apology*, *Crito*, *Phaedo* and *Gorgias*; #1600 and #1636 (edition not stated by
  Gutenberg; `8b5c599e…`, `ce41cbe9…`), for the *Symposium* and *Phaedrus*. These two are probably
  third-edition text with American spelling: two sibling etexts (*Meno* #1643, *Crito* #1657)
  compared against #76464 showed the same wording apart from speaker labels, inlined notes and
  American spelling (similarity 0.957 and 0.980, nearly all the differences speaker labels; from a
  read-only comparison run in this build session on 2026-11-28, not committed). The five duplicate
  1999 etexts were dropped. Fetched 2026-11-27 by rsync from gutenberg.pglaf.org (owner-supplied), the
  canonical source (K14; the earlier "provisional" label is withdrawn). *Correction:*
  #76464 was in the fetch script; K4 had not named it. *Speaker labels:* normalised to `NAME:` from
  each dialogue's persons list, 1,779 replacements in #76464; an unmapped label fails the build, and
  the guard was shown firing (removing one map entry failed the build); conservation accounts for
  the generated label characters exactly: 14,277 non-whitespace characters, computed label by label.
  *Strip rule:* the corpus is each dialogue's text; everything the edition added is stripped:
  Jowett's introductions, analyses and essays; all sidenotes (746 in the *Republic*, 658 in #76464),
  which are Jowett's interpretation and, as section titles, would put his reading inside Plato's
  corpus; footnotes, page markers, persons lists and scene lines; and Euthyphro and the appendices.
  *Units and locators:* *Republic* Books I–X, and each other dialogue as one unit, chunked by the
  kit's `split_section` over the whole unit. Speech integrity over Stephanus alignment, refining
  "cut at Stephanus sections" above: the Stephanus numbers fall mid-sentence (inline in #55201) or
  against a printed line (the margin of #76464), so they go into the locator as a range: the
  *Republic* by section (`Republic I, 327B–328A`), #76464 by page (`Meno 81–82`), the *Symposium*
  and *Phaedrus* by paragraph sequence (`Symposium ¶14–17`). No number is ever inferred (the *Meno*
  opens "beginning" before its first printed 71); the strip report locates 1,566 Stephanus tokens at
  their source positions (1,355 in #55201, 211 in #76464). *Voice:* `prompt_edition` "in Benjamin
  Jowett's English translation"; the reading rule, verbatim from the Manifest: "Your writings are
  dialogues, and every speaker in them is part of your argument: the positions you refute belong to
  it too. A character's line is not automatically your view, and Socrates does not simply speak for
  you, least of all in the Apology. Reason from where a dialogue's argument comes to rest, and say
  when a reading is interpretive." *The owner's rationale* (owner judgement, in substance): the
  demarcation is drawn where provenance changes; the translator's notes come out; inside the
  dialogues, taking a pen to what Plato said against what Socrates said would go off the objective
  and create complexity creep. *Translator commentary inside the dialogue:* P04, inline
  parentheticals: 34 stripped (*Symposium* 22, *Phaedrus* 12), which in the 1999 etexts are the
  third edition's footnotes, inlined; a Greek word in parentheses is kept only where the English
  does not already carry the wordplay it marks; three readers (ChatGPT, Claude sealed, the owner
  blind), and the owner's reading of *imeros* adopted: Jowett's English "emotion" already carries
  the pun (owner-supplied). P13, square brackets: 13 stripped, 5 kept, by the criterion the owner's
  blind reading refined: supplied words that render what the Greek implies are translation; Plato's
  own Greek words a pun turns on are kept; identifications, alternative renderings, "i. e." glosses
  and explanations of a pun are commentary. *Lesson:* Claude's test, "does the sentence stand
  without it?", sorted these wrongly three times. *Source defects,* each an exact-marker exception,
  never corrected: P01, the *Meno* has no page-70 marker; P02, the *Meno*'s paired notes 7, 8 and 9;
  P03, #76464's notes run 1–78 across the whole file, checked as one bijection; P05, `*Ed. Steph.
  327*`; P06, a footnote missing its closing bracket; P07, a duplicate note 38; P08, `[Footnote:
  11:`; P09, an unnumbered note; P10, `(308}`; P12, `[Sidenote;`; 561E→561A, kept as printed. P11:
  the *Republic*'s introduction apparatus is unvalidated by design, because it is stripped whole.
  *Ceiling:* at 380 words one chunk failed the token gate (*Phaedo* 58–59, 372 words, 552 tokens).
  The cause is the normalised speaker labels: each is one word but several model tokens, so the
  densest chunks (up to 1.48 tokens per word) are labelled exchanges. Lowered to 320, for about 7%
  headroom at that density; Marcus stays 380 and Darwin 340. *Result:* 1,248 chunks; words
  min/median/p90/max 3/200/281/320; 154 sentence-level splits, 0 semicolon-level; tokens
  9/249/353/447, none over 512; conservation difference 0 in all 17 units; byte-identical on two
  machines (`chunks.jsonl` `dbdd6b75…`). The shortest chunk is three words: "Yes, said Glaucon."
  (*Republic* III, 417B). *A metric flaw, recorded:* the recipe's "mid-speech start" counts any
  chunk whose first paragraph lacks a label in a labelled dialogue; in the narrated *Phaedo* and
  *Symposium* that fires on nearly every chunk (329 in all). The real speech breaks are the 154
  sentence-level splits. *Rejected:* the 1999 etexts for all eight; keeping the sidenotes as section
  titles; one chunk per Stephanus page; greedy packing; a token-aware splitter; shorter labels to
  fix the gate.
  *Horizon (2026-11-28; slice C2):* profile `horizon_year` −348 (knowledge as of death, as K3;
  died 348/347 BCE, the earlier year taken so the horizon never claims a year he may not have lived
  through); tradition `greco-roman` alone (the reported travels to Egypt and Cyrene rest on late
  sources only); no exceptions; `oracle_epoch` "An educated person of the Greek world in the
  mid-fourth century BCE." *Rejected:* −347 (errs toward a year too many); "Athens" in the epoch
  line (narrows toward identity); a second tradition for the travels (unsourced; no such tradition
  or sense exists). *The first figure inside a century bracket:* three roots dated −350 on Aristotle
  sources (`habit.hexis`, `energy.energeia`, `price_and_value.classical`) compiled as available to
  Plato, because the compiler reads `from` and ignores `precision`. Each was re-anchored on its
  earliest attestation: Herodotus I.94 (−430), Democritus B242 and B33 (−400, century), Plato's
  *Theaetetus* and *Euthydemus* (−369). *Energeia* is Aristotle's coinage; the possession/use
  contrast it grows from is Plato's, so this is the one sense whose availability to Plato rests on
  his own text. `actuality` left the tree. *Rejected:* re-dating them to Aristotle (their everyday
  terms would become Plato's breach terms and collide with his own text); profile exceptions (they
  patch one figure for a defect in the shared tree); honouring `precision` in compile.
  *The gate as evidence:* with the profile and those three fixes, `horizon_gate --all` exited 1:
  554 hits on Plato's own text across 17 terms, Darwin and Marcus 0, the five terms predicted in
  the brief among them. The rule adopted: for each colliding term, did the concept exist for Plato?
  If yes, re-date or split the root on a source from before him; if no, the term does not name its
  sense, so re-term or drop it; never a profile exception or a gate allowance list. Applied:
  `interest_on_loans` (root renamed `.roman` → `.lending`, −423, Aristophanes' *Clouds*);
  `drugs_for_the_mind` (new root `.hippocratic`, −400, the Hippocratic *Aphorisms*; `.galenic`
  re-dated −300 → 60 on Andromachus's theriac); `trading_shares` (new root `.tax_farming`, −400,
  Andocides, *On the Mysteries* 133–134; `.publicani` keeps `publicani`); `business_duties` (root
  renamed `.societas` → `.partnership`, −400, Andocides; `guild` dropped); `talking_cures` (new root
  `.speech_as_drug`, −400, Gorgias, *Helen* 8–14; the Stoic sense re-termed `assent to
  impressions`, `Stoic therapy`); `attention`, `rising_prices` and `stress` re-termed. One
  design-chat call was overturned by its source: `company` and `shares` were first classed as
  wrong-word collisions, until Andocides showed shares in a tax-farming syndicate before Plato.
  *Window (step 11), confirmed by the owner,* with one further change: debasement predates Plato
  (Aristophanes, *Frogs* 718–737, 405 BCE; whether the coins were plated is disputed, token
  coinage either way), so `rising_prices.debasement` is −406 and a new `.roman_debasement` (64)
  carries `denarius`; two labels tidied. Final state: 13 lineages available at their edges, 4 empty
  by design (attention, emergency_help, productivity, stress); 161 breach terms; `horizon_gate
  --all` exit 0, 0 hits for all three figures; Marcus's and Darwin's breach sets identical to
  `de9d039`'s, compared as sets; compiled files byte-identical on two machines. Opium stays beyond,
  low confidence. *Side effect, deliberate:* everyday words removed from root senses (attention,
  silver, assent and others) leave Marcus's and Darwin's available terms, so their Oracle lookups
  for those words read `unmapped`, not `his`; not a coverage regression.
  *Coverage probe (step 12):* the probe's extraction prompt was written for CE horizons. For Plato
  it read "before -348 CE" and told the extractor to leave out "concepts that already existed in
  antiquity", which would have hidden the band he cannot reach; the same clause had made Marcus's
  probe (horizon 180, inside antiquity) blind to 180–500 CE. Fixed for every figure: "before 348
  BCE" for a negative year, "{year} CE" otherwise; field and schema names `why_post_348bce` /
  `post_348bce_concepts` for a negative year, unchanged otherwise, so earlier traces still re-read;
  the antiquity sentence removed. Three new selftest cases, each shown failing by mutation. The
  schema model had built with `why_post_-348`, so the rename is for legibility, not a crash fix.
  Blind questions (`horizons/probe_questions/plato.json`, `2e8da5e3…`; one call): meaning when the
  usual markers of success fail; ordinary people's responsibilities in climate change and other
  global crises; new technologies without weakened relationships or thinking. Live probe (12 calls,
  $0.0071): 47 terms extracted, 7 mapped beyond, 9 near, 31 unmapped; predicted before the run:
  more than Darwin's 45, a majority unmapped. Not strictly comparable with Darwin's 39 of 45: the
  tree has grown and the prompt lost a sentence. *Extractor errors:* "hypotheses" (Plato's own
  method, *Meno* 86e, *Republic* VI 510b), "small experiment", "personal purity", "natural
  systems" — the step that lists what is modern has a fuzzy sense of history too. *Grown:* one new
  lineage, `machine_intelligence` (LCC Q), the only gap in both technology answers: Homer's
  self-moving tripods and golden handmaidens (*Iliad* XVIII, −700, century; available to all
  three), Lovelace on Babbage's Analytical Engine (1843, Note G; available to Darwin), Turing's
  "Can machines think?" (1950) with the Dartmouth proposal's "artificial intelligence" (1955),
  Samuel's machine learning (1959), large language models (2020, GPT-3). Breach terms: Marcus 162,
  Darwin 114, Plato 175; `horizon_gate --all` 0 hits for all three. Re-classified with no calls,
  the probe's "AI" moves to mapped beyond and "AI system" to near: unmapped 31 → 29. *Recorded,
  not seeded* (lineages README): broad modern vocabulary and a
  digital fringe near `messages_at_distance`. *Rejected:* seeding every unmapped term (the
  comprehensive taxonomy E1 rejects; breadth is the banked coverage slice); seeding nothing (a
  blind spot for "AI" in the instrument that studies leakage).
- **K5 — Douglass's corpus.** **RESOLVED 2026-11-26.** *My Bondage and My Freedom* (1855;
  Gutenberg #202), with its appendix of speech extracts he chose; *Three Addresses on the Relations
  Subsisting Between the White and Colored People of the United States* (Gutenberg #67919);
  *Collected Articles* (Gutenberg #99). Prefaces and introductions by others are stripped. Horizon
  year 1895, knowledge at death. Chunks are consecutive paragraphs within a chapter or speech, each
  recording work, title, and date and occasion. One telling of his life, so near-duplicate passages
  don't crowd RRF's merged slots. *Rejected:* all three autobiographies (three tellings; the pre-
  and post-1851 Douglass mixed); the *Narrative* instead of *Bondage* (the earlier view, no
  speeches); *Life and Times* (a third telling, and Gutenberg's text is the 1881 edition, not the
  1892 revision; the first Phase 9 addition if traces show postwar gaps); third-party anthologies.
  *Built 2026-11-29 (the corpus recipe; slice C3):* sources #202, *My Bondage and My Freedom*
  (1855; `d47cded1…`, 798,777 bytes); #67919, *Three Addresses* (Gibson Bros., Washington, 1886;
  `8bd0cd63…`); #99, *Collected Articles* (`4368565a…`), which holds "Reconstruction" (*Atlantic
  Monthly*, 1866) and "My Escape from Slavery" (*Century*, 1881); CRLF bytes pinned. Fetched by
  rsync from gutenberg.pglaf.org (owner-supplied; K14): #202 on 2026-11-27, the other two before
  that, date not recorded. `fetch.sh` lists 202, 67919 and 99. *Design decisions (owner,
  2026-11-29):* **provenance decides, not substance:** a complete document of his is kept;
  excerpts of his inside another's argument are not. Douglass's letter of 2 July 1855 inside the
  Editor's Preface is kept as its own unit (`bondage-letter`); the rest of the Preface, James
  McCune Smith's Introduction including the Douglass passages it quotes, Dr. Campbell's Reply and
  Prof. Gregory's remarks are stripped. *Rejected:* stripping the whole Preface; extracting
  Smith's non-duplicate quotations. *Footnotes:* all eleven stripped, Douglass's own notes 6 and 7
  included, by the owner's rule: when keep-or-strip is in doubt, strip; notes are "more likely to
  be distracting or narrative or superfluous Latin than useful" (owner). The Manifest names 6 and
  7 as his, stripped by rule. Note 8's bill of sale and manumission are the Aulds' documents.
  *Transcriber insertions are apparatus:* 30 `(sic)` markers in #202 (27 in kept text; 3 inside
  stripped spans, one in the Ch. XIV synopsis and two in notes 7 and 8) and one `[sic]` in #99
  are stripped; the marked words stay as printed, PENDING source defects (28). Two further
  misprints in excluded matter are recorded in the Manifest's caveats. The 25 chapter synopses
  are stripped, as Darwin's were (K3). *Nothing inside his text is cut:* the Louisville address
  (1883) is kept and attributed to Douglass as the edition attributes it, though it speaks as the
  convention's "we"; quotations inside his text are kept, "because the passage won't make sense
  if they are missing" (owner). The strip-more rule works at provenance boundaries, never inside
  the author's text. *Dating rule:* a unit's date comes from the edition's own heading, framing
  or citation line; otherwise from a sourced external date named in the Manifest; never
  inferred; precision recorded (day, month, season or year). External: "Reconstruction",
  December 1866 (*Atlantic Monthly* vol. 18 no. 110); the letter to Thomas Auld, September 1848
  by month (Foner: the 3rd; the Douglass Papers: the 8th). Note 11's "written in England"
  contradicts both. *Voice:* `prompt_edition` "in the original English" (Darwin's precedent);
  the reading rule, verbatim from the Manifest: "Your writings span forty years, from 1846 to
  1886, and each passage carries its date. Where passages from different years disagree, say so
  and name the year of each. Words you quote from others are not your view, and an address you
  delivered for a convention speaks in its voice as well as yours." *Rejected:* null (forty
  years and a known reversal); a prefer-the-later rule (a conclusion rule; it undoes keeping the
  pre-1851 appendix).
  *Build:* recipe by ChatGPT (New Figure step 3); 39 units (the letter, 25 chapters, 8 appendix
  extracts, 3 addresses, 2 articles); conservation difference 0 for all three sources; 122
  ledger spans, every expected count matched. `max_words` 340 (Darwin's); abbreviations Darwin's
  16 plus Col, Gen, Messrs, Gid, Sol, Esq, Wm and Mass; initials on. *Recipe-level rule
  (authorised):* the end-of-chunk abbreviation check applies to sentence and semicolon cuts
  only; a paragraph cut is exempt and logged (`paragraph_end_abbreviations`: one entry,
  `fd-adr1883-019`, ending "…etc., etc."). The guard was shown firing at sentence level by
  mutation (`fd-art1881-008`). *Result:* 724 chunks; words min/median/p90/max 24/214/306/340;
  190 sentence-level splits, 0 semicolon-level; `chunks.jsonl` `94f9f055…` (after the kit fix,
  K11; `27c9b69b…` before). Token gate on the owner's machine (owner-supplied): tokens
  40/270.5/385/448, none over 512; median 1.263 tokens per word. *Verification:* Claude rebuilt the
  corpus byte-identically in the design chat's workspace (Python 3.13) and checked its content:
  notes 6 and 7 and Smith's quotation absent, the letter present. It also found two bad cuts that
  every check had passed, `fd-ch15-006` after "driver—Mr." and `fd-ch16-010` after "(Capt.", which
  led to the kit fix (K11, refined 2026-11-29). *Lesson:* ChatGPT's project holds the whole design
  pack, which still showed Douglass at step 2, so it reopened design. Every recipe prompt now opens
  with rule 0: design is closed, and this prompt overrides the docs (New Figure).
  *Horizon (2026-11-29; slice C3):* profile `horizons/profiles/frederick_douglass.json`
  (`f66e01d8…`); horizon year 1895, knowledge at death (K15); traditions european-modern,
  european-early-modern and greco-roman (high) and latin-medieval (medium); Oracle epoch "An
  educated person in the United States in the later nineteenth century.", which omits slavery,
  abolition and race: epoch, not identity (C5). The gate's first run found 0 hits; the window
  was confirmed by the owner; at the Horizon commit (`30a3890`), 18 lineages and 103 breach
  terms. *What a tradition means:* without greco-roman, 22 senses read "unreached" (wine, letters
  and couriers, lending at interest, the climate of a region). A tradition is the strands of
  thought the figure's world carried, not what the figure studied; Claude's first draft read it
  as schooling. *Blind probe:* questions `horizons/probe_questions/frederick_douglass.json`
  (`080db24f…`); the coverage probe, live (13 calls, $0.0057; trace `20261129T152716Z-600c`),
  extracted 41 terms: mapped_beyond 6, near 12, unmapped 23; predicted before the run: about 45
  terms, 20–30 unmapped. *Grown:* one new lineage, `refuge` (LCC J), seven senses from
  Aeschylus's suppliants (−463) to internal displacement (1998), each sourced. Edges: sanctuary
  for Marcus and Plato, political asylum (1833) for Darwin and Douglass. Re-classified with no
  calls, unmapped 23 → 21 ("refugees" → his; "refugee status" → beyond). `refuge.environmental`
  and `refuge.internal_displacement` carry hazards for the coexisting-kinds slice (K17).
  *Recorded, not seeded* (lineages README): data and algorithmic accountability; migration
  administration. *Compiled after `refuge`:* 19 lineages; breach terms Marcus 180, Darwin 127,
  Plato 193, Douglass 116; Marcus `c7ae34ec…`, Darwin `634b8e3c…`, Plato `1176e398…`, Douglass
  `b0950028…`; `horizon_gate --all` 0 hits for all four. *Known limit, recorded:* "refugees" in
  the 1951 sense is not flagged, because it is his own word; the parked "his lookups send later
  senses" and marker-level checking address it.
- **K6 — The canonical question and clarify.** **RESOLVED 2026-11-26.** One call-1 prompt change,
  one new hash. First-person questions are restated in the third person with the material facts of
  the situation as facts ("Should a person who …"), since a figure may read "I" as itself and never
  sees the clarification exchange. No sub-questions, causes or scope the asker did not raise.
  Clarify asks for one fact only the asker can supply, never what they want, value, feel or think.
  Code checks that `canonical_question` and `clarifying_question` each contain exactly one question
  mark. Proven by the 4a regression questions (seen, so regression only) and a fresh question chosen
  after the prompt is frozen. *Rejected:* first person kept as written; "Should you …" (addresses
  the figure); a model-declared list of changes (a naming rule); a second model checking the
  restatement (cross-checking, out of scope); banned-phrase lists for clarify. *Refined
  2026-11-26, drafting the prompt:* what the asker says matters to them is a fact of the
  situation and is carried; any view they give on what the answer should be is left out (K8 keeps
  the asker's leaning from every seat). *Rejected:* dropping all stated preferences (a personal
  question collapses into a generic one); carrying leanings (the asker's conclusion would reach
  four figures inside the question). No example questions in the prompt (J9). *Landed in 5b:*
  `host_triage.md` `d0195313…` (was `5db7f527…`); the single-`?` checks in code. *5b evidence*
  (21 live calls, read blind by owner and Claude): no clarify asked for values (Phase 4: twice);
  first-person questions restated in the third person with the leaning dropped in all four
  samples; but "one thing only" was met by form and not substance — one `?`, two asks joined by
  "and" (1 of 3 on the offer question, 3 of 3 on blackjack; both readers agree). Blackjack needs
  both facts, and K8 allows one clarify per run, so the rule as written can leave a question
  unanswerable. **OPEN, for 5e:** clarify becomes one question asking only for facts — all the
  facts the answer needs, never values — tested with the answer loop. Readers split on the
  entropy question, now answered directly 3 of 3 (owner: should proceed; Claude: settled physics;
  possibly an effect of "no causes the asker did not raise"), and on whether one of four job
  restatements dropped the stated need to progress. Recorded, not tuned.
  *Closed 2026-11-30, in 5e (`b0464c6`):* `host_triage.md` v3 (`a60d972a…`, was `d0195313…`):
  clarify asks one question for every fact only the asker can supply that the answer needs, never
  values; a new section says an answer or a correction is part of the question, its facts carried as
  facts and any view left out, and not to ask again unless the answer leaves the question as open as
  it was. *Live, three clarifies, each one question of facts only:* a job offer
  (`20261130T131632Z-7bd3`) and the retirement question twice (`20261130T132829Z-3c33`,
  `20261130T133204Z-61cb`). The asker's facts reached the canonical question as facts. A
  refusal ("it's just hypothetical") was read as leave to answer the general case: the run proceeded
  with "a hypothetical mid-life investor", not a second clarify. v3 clarifies where v2 did not: the
  retirement question went straight through at 12:17 under v2 (scored 4) and asked for facts both
  times under v3. With the facts, it scored 6; declined, 5. A fuller question scores higher, so
  hub-and-spoke is reached mostly by under-specified questions (few samples).
- **K7 — The Editor's input and output.** **RESOLVED 2026-11-26.** *In:* the decision record
  (answer criterion, `would_reject`, cast assessments); the original wording and any clarification
  record, read-only; the four contributions; each cited passage in full with one neighbour each
  side; each figure's search query strings; each figure's Oracle bridges, labelled modern. *Out:*
  passages opened but not cited; code's reconciliation and leakage flags (the Detective's, C4);
  candidate lists, figure prompts, anything from another run. *Output:* one schema, `audit` before
  `synthesis`, splittable (C3). The audit carries per figure the J10 class against the answer
  criterion, a check of any `would_reject` prediction against retrieval, evidence-fidelity notes,
  the kind of disagreement, and counterfeit consensus. The synthesis carries the disposition and
  its one-sentence rationale, the attributed answer, convergence, unresolved disagreements naming
  figures, historical citations (figure and passage) apart from modern references (bridges), "What
  would change the answer?", and the missing perspective on a degraded run. *Code checks:* one audit
  entry per figure; attributed figures in the cast; each historical citation a passage that figure
  cited; each modern reference a bridge in the run; the disposition in the locked enum; "what would
  change" non-empty; missing perspective present exactly when degraded. Failures are recorded, never
  repaired (H4). Until the Researcher exists (Phase 7) the only modern material is Oracle bridges,
  so the modern / historical split is built in Phase 5 but properly exercised in Phase 7.
  *Rejected:* the whole trace (audits what it should never weigh); contributions without passages
  (no citation could be checked).
- **K8 — The in-run pause.** **RESOLVED 2026-11-26.** The run task emits `awaiting_user` and waits
  in memory under its run id; `POST /run/{id}/respond` resumes it, with the stream held open. A tab
  closed while paused aborts the run, as now; a configurable timeout (15 minutes by default) aborts
  it with the reason recorded. The slot is removed at finish: state within one run, never across
  runs. *Flow:* call 1 may clarify once; after the answer it runs again, and a second clarify ends
  the run `clarification_unresolved`. After calls 2–3 the correction boundary always pauses, and
  also serves as the confirmation of the canonical interpretation (Topology & Steering §1). One
  correction is accepted; calls 1–3 re-run and code records the decision delta (canonical question,
  scores, topology, cast); no second boundary. CLI and probes pass an explicit flag recorded as
  `correction: auto_accepted`. *"Before we go on, what do you think?"* is asked in the same pause
  when call 1's factual posture is `normative` or `mixed` (a code rule), may be skipped, is asked
  after framing is fixed, and is read by no seat in Phase 5 — recorded in the trace only, for later
  analysis of whether a synthesis drifts toward the asker. *Rejected:* persisting a paused run across
  restarts (production hardening); unlimited corrections (cast override by attrition); passing the
  user's view to call 1 (the Phase 4 leak path) or to the Editor (invites pandering).
  *Built 2026-11-30 (5e, `b0464c6`):* `core/pause.py` holds one open slot per live run; `run_work`
  registers every run at start and removes it at finish, so nothing outlives a run. `POST
  /run/{id}/respond` answers it (404 unknown run, 409 wrong kind or answered twice, 422 a malformed
  answer); the timeout (900 s, in the config snapshot, summary schema 6) aborts the run, recorded as
  an abort, not a failure. *Owner's decision:* the asker answers in the terminal now
  (`run_deliberation` interactive, `--auto` for scripts and probes, recording `correction:
  auto_accepted`), the browser later with the deliberation view. *Rejected:* browser controls now;
  auto-accept for every command-line run, as first designed (the owner works in the terminal and
  would never see the boundary). Calls 2 and 3 never see a correction (J2), so it can change only
  the canonical question, never topology or cast directly. The decision record is schema 4, with a
  `clarification` field the Editor reads, read-only. Accepted interpretations: no view question on a
  token-ring routing (the run ends there; *superseded 2026-11-30, 6b `c3d16b4`:* the run no longer
  ends there, so the view question is asked before a token-ring Choir as before hub-and-spoke, by
  this item's own rule); an unattended clarify keeps `awaiting_clarification`
  (J5); a clarify after a correction ends the run `clarification_unresolved`. *Live (each run
  once):* clarify answered, refused and asked three times (K6); the boundary accepted by Enter four
  times; token-ring routings show the boundary, then `topology_not_built`. *A slip, and its fix:*
  the owner typed "that's the question, yes" meaning yes; any typed text was a correction, so calls
  1–3 re-ran (`7bd3`) and the score moved 5 → 6 on an unchanged question: the Phase 4 scoring noise,
  here with no correction at all. A typed correction now needs a confirming "y" (`pause_probe` case
  11, shown failing by mutation). *Not yet exercised live:* a deliberate correction, the view
  question and the figures after a boundary: all six of the owner's live questions routed to
  token-ring or were answered directly. Each is proven offline (`pause_probe`, 11 cases; the
  view-leak, single-clarify, single-boundary, timeout and registry guards each shown failing by
  mutation).
  *Live, 2026-11-30 (`20261130T150207Z-0fe6`):* a narrow question routed hub-and-spoke (2 ≤ 4); the
  boundary was accepted with Enter (#13), the view question asked and answered (#16–#17), then four
  figure turns and a valid Editor ran after the boundary. Two of the three paths are now proven
  live. *Still offline only:* a deliberate correction. *Not yet verified live:* that no model
  received the view; `events.jsonl` records it once (#17), and a search of the run's `raw/` files
  and `editor_input.json` is what would show it.
  *Amended 2026-12-08 (`7c725ac`):* `run_deliberation --scripted-answers TEXT` answers every pause
  by a fixed protocol (a clarify with TEXT, the boundary accepted, the view skipped, never a
  correction), each answer recorded `via: "scripted"`, so a live batch can run without a person at
  the terminal and without `--auto` ending a run at a clarify; refused with `--auto` or an empty
  text; `pause_probe` case 12, shown failing by mutation.
- **K9 — The four-figure substrate (slice 5a).** **RESOLVED 2026-11-26**, as design before code.
  *Lanes:* every event carries `role`, the seat that acted (`host`, `figure`, `oracle`, `editor`,
  `system`), and `figure`, whose lane it belongs to (none for Host and Editor); event schema 2. A
  lane view of the trace (`trace.for_figure(id)`) stamps `figure` on every event and raw file name
  (`<seq>-<figure>-<role>-…`) and is the only trace a figure turn receives; one `seq`, one
  `events.jsonl`. *Retry:* the SDK's own retries are off (`max_retries=0`, explicit timeout from
  config); `call_model` retries one failed request once, logged as `round_trip_retry`, on
  connection errors, timeouts, rate-limit 429s and 5xx — never on 400/401/403, a 429
  `insufficient_quota` (the spend cap), an invalid contribution or the round-trip cap. This applies
  to every role; the Oracle's former "no retry" was two silent SDK retries. *Lanes run* as tasks
  awaited as they finish: one failure degrades the run (status `complete`, `degraded` recorded);
  a second cancels the rest (`cancelled_by_hard_fail`) and fails the run; an abort cancels all of
  them. Failure classes: `transient_exhausted`, `contribution_invalid`, `round_trip_cap`,
  `cannot_access_corpus`, `other`. *`Contribution` schema 2:* an `insufficiency` object
  (`looked_for`, `not_found`) present exactly when the status is `insufficient_corpus_basis`,
  enforced as a parse failure; `declared_without_search` and `grounded_without_citations` are
  recorded as check flags, not failures, for the Editor (J10, K7). No partial status yet. *Baseline:*
  `baseline.json`, written once after every lane settles and before any Editor event, on every
  outcome, then named with its SHA-256 by an `independent_baseline` event. *Loads:* the embedding
  model once at server start; each figure's index per run in a worker thread, with `load_ms`
  recorded; a missing or stale vector cache is `cannot_access_corpus` (rebuilding is offline);
  query embedding stays on the loop, timed, until a trace says otherwise. *Routing:* a `token_ring`
  topology ends the run `complete` with outcome `topology_not_built`. *Rejected:* compound role
  labels; `contextvars`; a trace per figure; the SDK's retries; retrying a whole turn;
  `TaskGroup` (cancels siblings on one failure); failing a figure for declaring without a search;
  caching indexes across runs; status `failed` for an unbuilt topology.
  *Amended 2026-11-26, on 5a evidence:* threaded loads shared two process-wide tools across
  threads. The one Snowball stemmer crashed or returned wrong stems under concurrent use (the
  offline probe's clean case failed on a second machine when a lane's Horizon check got corrupted
  stems; a BM25 index built under the same race would have no check), and the embedding model's
  tokenizer is shared the same way. Fix, as design: the stemmer becomes one instance per thread;
  the embedding model gets one owner, a single-worker executor through which everything that
  touches it runs — model load, figure loads, query embedding — awaited by lanes so the loop never
  blocks. This supersedes "query embedding stays on the loop". *Rejected:* a lock (taken on the
  loop thread it freezes the loop, and every caller must remember it); loading all figures before
  the lanes (doesn't cover two runs at once on the server); undoing the threaded loads.
- **K10 — The hub-and-spoke Editor (slice 5c).** **RESOLVED 2026-11-26**, as design before code.
  *Frozen input:* after the baseline, code compiles `editor_input.json` deterministically from the
  decision record, the baseline and the cited passages (each with one same-book neighbour per side,
  marked context), writes it once, names it by SHA-256 in an `editor_input` event, and sends
  exactly that text — the point where probabilistic contributions become a fixed document, so the
  Editor model test (5d) re-runs the same bytes offline. One JSON document after a stable prompt;
  figures in cast order (a fixed order, a possible bias, recorded). *Output:* `audit` before
  `synthesis`, reason before verdict within each judgement; a sixth audit class, `not_contributed`,
  so a failed figure still gets its one entry; code checks the structured lists (cast, cited
  passages, received bridges, `would_reject`, degraded state), never the prose. *Prompt:*
  `prompts/editor_hub.md` (`7713a4be…`), hub-and-spoke only — token-ring gets its own in Phase 6,
  sharing the schema core; each disposition defined, the synthesis told to weigh contributions by
  the audit; no examples (J9); effort `high`. *Failure:* a transient error after its retry, an
  unparseable output, or any failed check is an Editor failure and fails the run (§14), with every
  check reported and the baseline, the input and the raw output kept. *Testing:* offline in full;
  then two live calls on a synthetic deliberation as a mechanics check only — schema acceptance,
  output length, cost, reasoning tokens — with quality judged on the first real four-figure runs.
  *Rejected:* building the input inside the call (5d would rebuild it from the trace); prose
  input (paraphrased ids); one prompt for both topologies, or a templated one (J9); delivering a
  synthesis that failed a check, with flags (a fabricated attribution presented as the answer);
  repairing or re-calling (H4, §14); a staged "real" deliberation from one corpus under four names.
  *Landed in 5c (`947c286`):* offline 37/37 on two machines, every check and the
  send-the-written-bytes rule each shown able to fail. *Mechanics check* (2 live Editor calls on a
  synthetic deliberation, $0.0033): the strict schema was accepted; both outputs parsed and passed
  all ten checks; reasoning tokens (1,271 and 1,530) are priced inside output tokens, confirmed by
  hand — the Phase 1 open item, closed. On filler content the Editor marked every citation
  unsupported, flagged counterfeit consensus and returned `insufficient_basis`; synthetic, so
  observed behaviour, not quality evidence. Identical passages were judged `does_not_support` in
  one run and `partly` in the other: the middle of the verdict scale is soft (recorded). Two fields
  were used outside their meaning — `unresolved` listed all four figures where none disagreed, and
  `historical_citations` listed passages just judged not to support anything — both gaps in the
  prompt's wording against System §5. *Revised before any real run:* `editor_hub.md` v2
  (`e75fdf7d…`, was `7713a4be…`) defines `unresolved` as a disagreement between figures that the
  deliberation leaves open, at least two figures, and `historical_citations` as passages relied on
  as support, with an unsupporting passage left to the audit. *Rejected:* waiting for real runs
  (the gap is known; the first expensive runs would only rediscover it); a code check on what the
  fields mean (a form check is what was just met without its substance).
  *Refined 2026-11-30, on the first live four-figure runs:* both failed check 4, in opposite
  directions. `20261129T193538Z-d1a3` gave Plato a `gate_check` that `would_reject` (Douglass,
  Darwin) did not name; `20261130T102223Z-b517` gave none to Marcus and Plato, whom `would_reject`
  (Marcus, Plato, Darwin) named: three of eight figure entries wrong. The input carried the flag
  (`host.figures[].would_reject`), but v2 never named it, only "where the host predicted this
  figure's writings would be weak", so the Editor judged weakness for itself. `editor_hub.md` v3
  (`9ce76204…`, was `e75fdf7d…`) names the field: `gate_check` is "present exactly when this
  figure's `would_reject` is true, and null otherwise". Check 4 is unchanged. *Tested by replay:*
  `scripts/editor_replay.py` sends a run's frozen `editor_input.json` through `call_editor`, the
  code a run uses, extracted from `run_editor` unchanged (all 19 of `choir_probe`'s Editor cases
  pass); it refuses before any call unless the file's SHA-256 matches the source's
  `editor_input` event, shown by mutation. Both replays valid, every check passed: dispositions
  `insufficient_basis` (`20261130T112551Z-8c02`, $0.0030) and `recommended_conclusion`
  (`20261130T112647Z-f468`, $0.0047). Two samples, one per input: evidence, not proof. *Lesson:* a
  check that fails in both directions means the model is not using the signal, not misreading it.
  *Rejected:* loosening check 4 (the check is right; the prompt was vague); moving the presence
  rule into code (cleaner, since copying a flag is code's job, but a schema change; the fallback
  if v3 fails on later runs).
- **K11 — The toolkit slice (T1–T3).** **RESOLVED 2026-11-28.** Three tools for building a figure,
  committed in `30e009c`, `3a17071` and `193b894`; the procedure they serve is New Figure. *The
  survey reports and never decides:* `scripts/corpus_survey.py` lists candidates per section and
  writes no recipe configuration. *Rejected:* letting it write recipe configuration. *Answer keys
  are region-scoped on the key side; the survey stays region-free:* the selftest windows Marcus's
  key to his books (lines 2129–7178) and reads run 8 as 1–80 through Huxley's note, while the
  survey scans each whole text. *Rejected:* teaching the survey regions or authorship. *Descent's
  table 2 is recorded as a known miss:* the table rule misses rows that wrap onto unspaced text
  lines, and the selftest reports it without failing. *Rejected:* a fitted rule change. *The gate
  is a separate script from compile:* `scripts/horizon_gate.py` reads a figure's chunks.
  *Rejected:* folding it into compile, which would make compile depend on gitignored local data.
  *The window reads the sources and shares the compiler's availability logic*
  (`horizon.availability`). *Rejected:* a view of the compiled file, which holds no dates. *The
  kit moves code; it does not redesign it:* each kit function behaves as the recipe code it
  replaced, and all nine outputs stayed byte-identical; Darwin's note walker stays in his recipe.
  *Rejected:* extracting a walker with one user. *Marcus is not retrofitted to the ledger:* he
  uses the kit for source and chunker only. *Rejected:* retrofitting, which would be a corpus
  change. *Recipes import the kit through one `sys.path` line,* so the documented commands
  (`python corpora/<figure_id>/acquire.py`) are unchanged. *Rejected:* `python -m`.
  *Refined 2026-11-29 (`ff308fd`), abbreviations behind attached punctuation:* `split_section`
  and `end_check` tested the whole token, so "driver—Mr." and "(Capt." passed both. Both now test
  the token's trailing letter run (`abbreviation_candidate`: "driver—Mr." → "Mr", "(Capt." →
  "Capt", "“L." → "L"). Eight new selftest checks: six cases, each shown failing on the old code,
  and two controls (a cut is still allowed after "driver—Mr." with no abbreviations; "Mrs." is not
  taken for "Mr"); a mutation of the fix fails the six; restored by hash (`corpus_kit/chunker.py`
  `9eb14484…`). Marcus, Darwin and Plato rebuilt byte-identical; Douglass's two bad cuts (ch. XV,
  XVI) moved to real sentence ends. The selftest now prints its total (46 at `bd90dfc`), which
  closes that parked item. *Lesson,* the third of its kind (initials, paragraph-final "etc.",
  attached punctuation): a guard that shares the splitter's tokenisation shares its blind spot.
- **K12 — The Horizon pre-flight guard.** **RESOLVED 2026-11-28.** `horizon_preflight()` in
  `choir/deliberation.py` runs first in `deliberation_run`, before `host_decide` and before any
  model call: for every figure the roster marks `built`, `horizon.check` must find a current
  compiled Horizon; otherwise it raises `RuntimeError` naming each failing figure and the problem.
  It makes no model call and writes nothing. Host-only runs (`host_run`; its route was removed in P10-J) make no
  figure turns and are not guarded. Without it a missing Horizon surfaces as a lane failure after
  the Host's paid calls, and the run is recorded as degraded (K9), so a configuration error looks
  like a figure failure. Offline, `choir_probe` binds the guard to a no-op for its existing cases;
  its case 18 runs the real guard (as refined below). Closes the parked item "refuse to cast a
  built figure with no compiled Horizon". Until Plato's Horizon was compiled (C2), every
  deliberation run was refused; that was intended. *Rejected:* a corpus/Horizon split in the
  roster's `built` status; guarding at cast time (after the Host's calls).
  *Refined 2026-11-28 (C2):* the guard checks currency only; the gate stays a build-time rule:
  nothing compiled is committed until `horizon_gate --all` passes (New Figure). C2 showed the gap:
  Plato's Horizon was current while colliding 554 times with his own text. *Rejected:* running the
  gate inside the guard (every run dependent on local chunks and a full scan; the coupling K11
  rejected for compile); a gate stamp the guard verifies (machinery for a gap the procedure
  closes). `horizon_preflight()` takes an optional `root`, default `horizon.HORIZONS_DIR`. Case 18
  is figure-agnostic, on a temporary copy of `horizons/`, its subject the first `built` figure in
  the roster: the current tree passes and the run completes; a missing compiled file and a stale
  tree each refuse, naming the figure, with zero model calls. Both directions were shown by
  mutation: a guard that checks nothing fails the missing and stale checks; a guard that always
  refuses fails the current-tree check; the file was restored by hash. *Rejected:* pointing case 18
  at the next figure without a Horizon (the same trap, one figure later).
- **K13 — Figures 5–8, and automation for 9–24.** **RESOLVED 2026-11-28 (owner).** After the
  machine-proving four (Douglass, C3, still comes first), figures 5–8 are Sun Tzu, Shakespeare,
  Carl Jung and Aristotle, chosen to meet every kind of problem a figure build can raise, not by
  roster order. Sun Tzu: a tradition the tree lacks (`han-chinese` begins c. 200 BCE), uncertain
  historicity with no death date, a very small corpus. Shakespeare: drama in verse, early-modern
  spelling against the stemmer and breach matching, no authorial voice. Jung: rights (UK copyright
  for author and translator) and the first `global-modern` horizon. Aristotle: the densest stretch
  of the tree (the senses re-anchored away from him in C2), translator rights, lecture-note
  provenance. Each of 5–8 ends with a record of which decisions needed the owner and which a rule
  settled; by figure 8 that record is the rulebook on which 9–24 run with as much automation as the
  owner allows. The selection rationales and copyright terms are the design chat's, to be verified
  in each figure's design session before anything is built. *Rejected:* roster order; Descartes
  (the reserve; his treatise shape overlaps Plato's); Marx (Engels's editing is a provenance test
  the strip rule mostly covers, and his era overlaps Darwin's); Austen and Saint Paul (Shakespeare
  and Sun Tzu cover their hard parts). *Recorded gap:* none of 5–8 is a woman; no pipeline effect,
  but the scripted veneer's forms of address need one, from 9–24.
- **K14 — Where sources come from.** **RESOLVED 2026-11-29.** Project Gutenberg reserves
  www.gutenberg.org for human users and sends automated downloads elsewhere; its own host,
  gutenberg.pglaf.org, serves its `cache/epub` files by rsync (module `gutenberg-epub`).
  *That host is the canonical source, and the kit never fetches:* `corpus_kit/source.load_pinned`
  takes `(path, sha256, fetch_script)`, verifies the bytes on disk and holds no network code; a
  missing file raises, naming the figure's script. Each figure's `corpora/<figure_id>/fetch.sh`,
  run by hand from the repository root, rsyncs each pinned number into `data/raw/` and never
  overwrites a file already present; `acquire.py` verifies. "No mirrors" now means no third-party
  mirrors. Committed in `dcbfdde`, whose subject says "K16", the build chat's working number.
  *Evidence:* the kit selftest went from 28 checks to 36; five guards were shown failing by
  mutation (a missing file names the script; no network code; a present file is skipped; the
  script's numbers equal the Manifest's; the host is pglaf); every Marcus, Darwin and Plato build
  output was byte-identical before and after. `fetch.sh` has run only against a stand-in `rsync`,
  never against the real host, and Marcus's one-book script exercises only the skip. No comparison
  with www.gutenberg.org's bytes was made: the pin is the guarantee. *Rejected:* keeping
  www.gutenberg.org canonical (its terms bar automated access, and every pin would stay
  provisional); an rsync path inside the kit (automated access again; every agent-run file transfer
  from that host on 2026-11-28 stalled at 0 bytes).
- **K15 — A Horizon is the year of death.** **RESOLVED 2026-11-29 (owner).** A figure's horizon
  year is the year of death when that year is known; the earlier candidate only when the year
  itself is uncertain (Plato, −348; K4). It is never moved for a particular concept ("or you'll
  introduce a lot of what-about-ary", owner). *Consequence, recorded:* at year granularity
  Douglass (died 20 February 1895) is credited with Freud's two 1895 senses,
  `mental_disorder.anxiety_neurosis` and `talking_cures.psychoanalysis`, both his edges.
  *Rejected:* 1894 for Douglass (Claude's recommendation, misapplying the Plato precedent: the
  year of his death is not in doubt).
  *Amended 2026-12-05 (O13):* a figure with no recorded death year takes the date of its
  received text.
- **K16 — Tradition inheritance.** **RESOLVED 2026-11-29 (owner), as design; not built.** Later
  traditions inherit earlier ones by a declared `inherits` list in `horizons/traditions.json`
  (for example latin-medieval ← greco-roman; european-early-modern ← latin-medieval,
  greco-roman; european-modern ← european-early-modern; global-modern ← european-modern;
  han-chinese inherits none of them). The figure's understanding stays the **edge**, one sense
  per lineage, the latest available, so inheritance changes reach, never belief: Jung will not
  talk of humours. Built as its own slice before Jung (figure 7; K13), proving every compiled
  Horizon byte-identical; `traditions.json` has no `inherits` field today. *Rejected:* building
  it inside C3 (no effect on Douglass).
  *Built 2026-12-05 (`8ba5089`; O21).*
- **K17 — Coexisting kinds are separate lineages.** **RESOLVED 2026-11-29 (owner), as design; not
  built.** A lineage is a chain of supersession. Kinds that coexist (wine, tea and coffee;
  physical energy and energy as a commodity) belong in separate lineages, so an edge never treats
  wine as replaced by caffeine. Built in the same slice as K16. `refuge.environmental` and
  `refuge.internal_displacement` carry hazards naming this item, for that slice.
  *Built 2026-12-05 (`071764b`; O22).*
- **K18 — The roster flip goes with the corpus commit.** **RESOLVED 2026-11-29.** `load_roster`
  requires a figure's manifest to exist exactly when the roster says `built`, so the flip lands
  in the commit that adds the manifest. C1 and C2 did it that way; New Figure's table placed it at
  step 13, and Claude followed the table: at `5ca3dde` Douglass's manifest existed while the
  roster said `not_built`, so `load_roster` raised until `bd90dfc` flipped it. New Figure is
  corrected. *Rejected:* the flip at step 13 (the table's order, which leaves the repository
  failing between two commits).
- **K19 — The Detective and the scorecard close Phase 6.** **RESOLVED 2026-11-30 (owner),** at
  the Phase 5 checkpoint. Both are built as Phase 6's last slices, together, not straight after
  5c/5d as the Build Plan had proposed. *Why (owner):* the Choir is not yet firing enough to give
  the Detective telemetry; token-ring runs give it full test cycles of the apparatus. Evidence:
  the only live breach-term hits recorded are two, both bridged ("portfolio", in
  `20261130T121733Z-8ec6`), and 9 of the 12 figure turns in the hub-and-spoke
  runs declared insufficiency (J10). The scorecard moves with it (owner), so its Detective tile
  exists from the first report and its thresholds are set from runs in both topologies.
  *What makes the deferral safe:* the Detective is read-only over a frozen trace (C4), so once
  built it is replayed over every Phase 6 trace, which become its first test material. That holds
  only if those traces hold what it will need, so Phase 6 records, per round: what each figure was
  shown (the transcript slice and seat order in its input, not only the round's outputs), without
  which knowledge of the panel beyond the transcript (Leakage & Detective §2) cannot be judged; the
  per-turn reconciliation (`choir/reconcile.py`) on every figure turn; and latency and cost
  (Trace & Instrumentation §5, §7), from which tiles are coloured. Scorecard thresholds are fixed,
  versioned constants: a threshold relative to earlier runs would be cross-run state, out of scope.
  *Proposed by Claude, carried to the slice's design, not decided:* a model pass for soft breaches
  as well as the deterministic reconciliation, which on its own would report clean nearly every
  time; the Editor's synthesis in scope (5d's Terra answer added a caveat no figure raised, H1);
  the Detective's input excluding the Editor's audit labels, `modern_knowledge` included, with code
  comparing the two afterwards (one model under both, so agreement is a weak signal, not
  convergence); its catch rate tested by planted breaches in copies of frozen contributions,
  written after its prompt is frozen, sealed by SHA-256, with clean controls.
  *Rejected:* the Detective as slice 5f before token-ring (Claude's recommendation: token-ring
  runs would go unmeasured, which replay answers); the scorecard as slice 5g with the Detective
  tile marked "not built".
- **K20 — The Editor enters Phase 6 as one call.** **RESOLVED 2026-11-30 (owner, on Claude's
  recommendation).** Token-ring starts on 5c's one-call Editor, Luna at `high` (H1). The split
  (C3) and H1's hypothesis, an audit and a synthesis each with its own model and effort, are
  tested on frozen token-ring Editor inputs, as in 5d: the one call on Luna against a Luna audit
  followed by a Terra synthesis. The code allows it: `Audit` and `Synthesis` are separate models in
  `choir/editor.py`, emitted as separate events. *Rejected:* the split from Phase 6's start
  (topology and Editor shape would change in the same runs).
  *Refined 2026-12-01:* three arms, not two, and a rule fixed before reading (L11). *Run
  2026-12-01:* the Editor stays one call on Luna at `high` (L11).
- **K21 — The sweep of the owner's questions.** **RESOLVED 2026-11-30 (owner, on Claude's
  recommendation), as design; not run.** The owner writes two lists. The *sweep set* is seen by
  Claude and run through the Host alone: its routing, dimension scores and rule are the
  evidence. A question that routes hub-and-spoke gets a full run, the live test 5e lacks (a
  deliberate correction, the view question, the figures after a boundary). The *held-out set* is
  sealed by SHA-256 and opened only after Phase 6's prompts are frozen (J8, J9): a question Claude
  sees before then is a regression check only. The threshold stays locked (Topology & Steering
  §6); the sweep is evidence for a future governed version, not a reason to move it. *Rejected:*
  one list (every question would be seen while Phase 6's prompts are written).
  *Amended 2026-11-30 (owner), before it ran:* **no sweep.** Its one concrete payoff, live proof of
  5e's offline-only paths, needs a single narrow question, not a list; the main finding (contested
  questions route to token-ring) is already in hand, and Phase 6's runs will produce more routing
  evidence than a Host-only list would. The held-out questions are written on the day Phase 6's
  prompts are frozen, not now: the guarantee (written after the freeze, never seen while
  writing a prompt) is the same, with nothing to seal. The narrow run is
  `20261130T150207Z-0fe6` (K8). *Rejected:* the sweep as designed (owner: writing question after
  question is tedious, for evidence largely in hand).
- **K22 — The Oracle answered the question.** **Recorded 2026-11-30, a finding, not a decision;**
  carried to Phase 6 and 7 design and to the Detective slice (K19). In `20261130T150207Z-0fe6`
  every figure asked the Oracle before searching, and every request named the question itself
  ("a 30-year-old … reading before bed"), not a modern concept; each `where_encountered` restated
  the question, which C5 allows as the figure's own words. Douglass's bridge (#43) went beyond
  explaining terms and answered: the effects are "not determined simply by the fiction/nonfiction
  label", and thirty is "not a known boundary". His reasoning cites it ("The Oracle explains …
  On that basis …"). Plato's extrapolation repeats his bridge's `left_out` (the modern categories
  do not map onto ancient divisions). The deterministic reconciliation lists all four bridges as
  unused, with no uptake, because it measures uptake by breach terms and these bridges carried an
  argument, not a term; the Editor's audit names both uses under `modern_knowledge`. *What it
  shows:* the drift C5 rejected (the Oracle answering the question) arrives through a channel C5
  permits, and a figure with no fact pack and no corpus basis pulls the missing fact through the
  Oracle: the same gap as J10's. Uptake by idea, the parked Phase 3 item, now has a live case.
  *Also seen:* the lookup matched Marcus's request as `his` through "practice" and Darwin's
  through "habit", both landing on `habit.hexis`, so the Oracle was told an irrelevant asker sense;
  Plato's and Douglass's were unmapped and recorded as Horizon gaps. One run; nothing changed.
  *Phase 7 (M4):* Oracle requests naming the question fell from 23 of 24 without a pack to 9 of 22
  with one, refused requests counted; in b517, from 8 to 0. Missing facts look like the cause more
  than the figure prompt (three pairs).
- **K23 — The scripted veneer.** **RESOLVED 2026-11-30 (owner, on Claude's recommendation), as
  design; not built.** The banked veneer (Build Plan, "A scripted veneer") is settled in four
  decisions and two rules. (1) *Figures address the Oracle and each other only;* the Host and the
  Editor get narrator lines in neutral modern vocabulary, because no field carries a figure
  addressing them (J4) and they have no corpus. (2) *Sequencing:* the veneer's field needs enter
  token-ring's turn-state schema now (a declared stance toward a named figure; question and
  challenge objects with asker and target; answer-to-question link; seat order and failed seats
  per round; stop reason); phrase lists are sourced per figure in parallel (a deterministic miner
  on the owner's machine, selection here, frozen and hashed; a fourteenth New Figure step); the
  renderer, one pure function from event to line, is built with the deliberation view after
  token-ring traces exist. (3) *A missing attested phrase* falls back to the narrator form, and
  the gap is recorded in the figure's phrase file. (4) *School register is deferred* until two
  built figures share a school. *Rule: register varies by speaker, never by addressee;* the
  addressee contributes only a name form, and rank, era, fame, race or sex never change the
  register; this subsumes the gendered-register exclusion. *Rule: name forms are sourced facts,
  never computed,* keyed by (speaker's convention, addressee), held with the addressee's profile,
  stopping at a plain social title; with no sourced form, the bare name; no default title, and
  nothing inferred from a name, pronoun or sex field (the owner asked how a woman avoids "Mr":
  K13's recorded gap; "Miss Austen" was Cassandra, so a gender rule would name the wrong sister).
  *Guards,* each to be proven by mutation: no literal title in a template; no template branches on
  the addressee. Declared lines are styled as declarations, so a stance that the prose
  contradicts shows as a contradiction. *Rejected:* a "chair" form of address; building the
  renderer before token-ring (only the Oracle line would render); borrowing a modern courteous
  form for a missing phrase; school register now (a second sourcing pass for no visible
  difference); a gender rule for titles; rank or reverential forms.

---

## L. Phase 6 — token-ring

Agreed 2026-11-30 as design, before any Phase 6 code: these record what will be built, not what has
been. Each item is updated with evidence as its slice lands.

- **L1 — What a seat sees.** **RESOLVED 2026-11-30 (owner, on Claude's recommendation).** The
  transcript carries what each figure *said*: position, reasoning, extrapolation, any answer,
  question or challenge text, and citation locators. Never passage text, never Oracle answers, never
  retrieval. Each turn in the transcript is labelled, by code from the trace, "this figure consulted
  the Oracle". Speaking is sequential, so a later seat sees earlier seats' turns in the same round
  (Topology & Steering §10). *Second-hand leakage is allowed and measured:* a figure may repeat what
  its bridge told it ("The Oracle explains …", `0fe6`, K22), and the transcript carries it to the
  others; the trace chains each such term back to its bridge (L5). The owner sees everything in the
  trace and the view (bridges, passages, searches): "private" restricts model inputs only.
  *Rejected:* the full turn record (hands one figure another's corpus text, breaks Oracle privacy,
  triples context); stripping or marking Oracle-derived text (needs uptake by idea, which K22 showed
  is not built: a deterministic filter would report clean while it leaked); forbidding figures to
  repeat Oracle content (a naming rule).
- **L2 — The ring turn.** **RESOLVED 2026-11-30 (owner, on Claude's recommendation).** Three kinds
  of field: *declared* by the figure (its change of mind, stance, question, challenges), *registered*
  by code (obligations, limits, lifecycles), *derived* by code (Oracle use, searches, seat, round:
  never asked of the model). Round 1 keeps `Contribution` schema 2 unchanged, so the blind baseline
  compares field for field with hub-and-spoke. Rounds 2–4 use `RingTurn` (schema 3): schema 2's
  fields plus `answer` (first in the schema, so "answer first" is structural), `declarations` (the
  locked seven; `no_material_change` excludes every movement and any withdrawal;
  `insufficient_corpus_basis` iff the status says so), `change_reasons` (required for
  `changed_position`, `refined_position` or a withdrawal; kind from the five locked reasons, with a
  reference: a passage, a figure or an Oracle request), `withdrawals`, `stances` (to a figure:
  agrees / disagrees / builds on), `question` (at most one; one "?"; may escalate the figure's own
  open challenge), `challenges` and `challenge_moves` (respond, close). *Quote anchors:* every
  reference to words (stance, question, challenge, withdrawal) carries a short verbatim quote, and
  code checks it occurs in that figure's earlier said text in the transcript. It gives "respond
  only to what another figure actually said" a deterministic floor; it proves the words exist, not
  that the response is about them (uptake by term again). *Limits: register, don't repair or fail.*
  The figure's input states its open obligations; an object over a limit, or with an anchor not
  found, stays in the raw output and the trace, is not registered, and is reported
  (`limit_exceeded`, `anchor_not_found`). *Challenge end states come from moves, never inference:*
  only the target may `respond`; only the raiser may `close` or escalate; at the stop code reads
  ignored (never responded to), addressed but unresolved (responded to, not closed), resolved
  (closed), and, as mechanical consequences, escalated (became a question) and target failed. The
  Editor receives these as facts. *Rejected:* free-text references (uncheckable); claim ids assigned
  by code (new identifiers in every view; code deciding what counts as a claim); failing the turn
  for bookkeeping (a degraded run, contaminating the failed-figure rule); silently dropping an
  object (repair); the Editor judging end states (inferring a change of mind on a figure's behalf).
  *Built 2026-11-30 (6a, `a9f1f94`),* with readings agreed before the build: anchors match within
  one said field, never across two (`said_fields`; `said_text` joins them for the transcript);
  citation locators stay out of the said text, and 6b adds them to the transcript; within a turn,
  the answer is applied first, then withdrawals, stances, moves, the question and challenges, so a
  close frees a slot in the same turn; a challenge's id is `c{round}.{seat}.{n}`, `n` its place in
  the turn's list; a stance at the figure itself or outside the cast is `bad_target`;
  `target_failed` marks only a challenge never responded to (one responded to keeps
  `addressed_unresolved`) and frees the raiser's slot. Evidence in the Build Plan (6a).
- **L3 — The stop.** **RESOLVED 2026-11-30 (owner, on Claude's recommendation; corrected before any
  write-up).** Checked by code at each round's end from Round 2; Round 1 never stops. *Blockers:* an
  outstanding direct question; a challenge whose target has not had a turn since it was raised
  (the target need not respond, only have had the chance: "challenges weigh" made mechanical).
  *Signals, in order:* `all_no_material_change` (no figure failed, all four declare
  `no_material_change` this round, no blockers); `persistent_insufficient_basis` (every live figure's
  status is `insufficient_corpus_basis` this round and the round before, no blockers; Round 1
  counts by status). Otherwise the ring continues; at Round 4 the reason is `round_cap`, with every
  signal recorded. *The failed-figure guard (Topology & Steering §12):* with a failed figure the
  vote pattern cannot stop the ring; the record says `strong_pattern_unavailable`, and the ring runs
  to the cap unless persistent insufficiency fires. *A failure is permanent* for the run (after the
  one transport retry); the seat is empty thereafter. *A question to a failed figure is voided*
  (`void_target_failed`) and stops blocking; a challenge to a failed figure ends `target_failed`.
  The stop record carries each figure's position from consecutive rounds side by side: the rule
  trusts declarations, and a figure can declare `no_material_change` while rewriting its position;
  judging that is the Detective's and the Editor's. The judged signal ("remaining disagreement is
  principled") waits for C2's adjudicator, built only if traces show it is needed. *Correction,
  recorded:* Claude first proposed that three of three live votes stop a ring with one failure, and
  the owner agreed; Claude found the contradiction with §12 while drafting this entry ("a three-way
  agreement plus one silenced dropout is not consensus"), and the owner agreed the corrected rule.
  *Rejected:* that first rule; re-entry after failure (a figure voting on a transcript with a hole of
  its own making); blocking to the cap on a question no one can answer; ignoring challenges in the
  stop (a late challenge becomes free); a model judging the weight now (C2); stopping only at the
  cap (four honest declines would grind through four rounds; J10's runs suggest that is not rare).
  *Built 2026-11-30 (6a, `a9f1f94`):* an open challenge blocks only while its target has not spoken
  since it was raised; closed, escalated and `target_failed` challenges never block (an escalated
  one blocks through its question). Votes read `no_material_change`, `movement`, `other` (neither,
  e.g. `direct_challenge_remains` alone) or `failed`; a `continue` carries `blocked` or
  `no_stop_signal`. The guard is proven by mutation: a failed figure voting `no_material_change`
  fails the guard and persistent-insufficiency cases.
  *Run end to end 2026-11-30 (6b, `c3d16b4`, `1d9dc32`):* a hard-failed round records no stop check
  (`stop: null`, `hard_fail: true`); a lane cancelled by a round-1 hard fail is recorded as
  `cancelled_by_hard_fail` and never as a failed figure.
- **L4 — The Oracle under token-ring.** **RESOLVED 2026-11-30 (owner, on Claude's
  recommendation).** (1) *Every cast member's name is redacted* in what is sent, not only the
  asker's: in token-ring `where_encountered` may quote another figure ("Darwin claims …"), which
  would tell the Oracle who is on the panel and hint at who asks. The existing guard covers all four
  sets of name stems. Descriptions stay unredactable (C5's soft barrier). (2) *A concept is a term,
  not a question:* code refuses, before any call, a `concept` containing "?" or longer than six
  words (`not_a_concept`), returns the reason to the figure, and spends no budget. The longest term
  in the Horizon tree is four words ("High Commissioner for Refugees", 245 terms); the cap is a
  config constant with that reason. It stops the blatant form `0fe6` showed; a term-shaped question
  ("safe retirement allocation") still passes, for the Detective. (3) *A figure carries its own
  bridges forward, privately:* Rounds 2–4 include the Oracle answers that figure received earlier,
  and no one else's; `repeat_of` extends across rounds. (4) *The budget stays three requests per
  turn* (up to twelve per figure over four rounds); the per-round cost in the first traces sets any
  per-run cap. *Rejected:* forbidding quotes in `where_encountered` (where a figure met a concept is
  often another figure's sentence); a model check of "is this a concept" (cross-checking, out of
  scope); forgetting bridges between rounds (reasoning from a paraphrase of a paraphrase, misread as
  leakage); a per-run cap before evidence.
  *Built 2026-11-30 (6b, `c3d16b4`):* (1) in token-ring, every round including round 1; (2) in both
  topologies, `ORACLE.concept_max_words` 6, words counted by whitespace, a refused request numbered
  but unspent; (3) answered requests only are carried, each with exactly what it returned.
- **L5 — What Phase 6 records, and the Editor's timeout.** **RESOLVED 2026-11-30 (owner, on
  Claude's recommendation),** completing K19's list. (1) *`turn_view`,* before every figure turn:
  round, seat, the transcript turns shown, the figure's own bridges included, the obligations stated,
  and the SHA-256 of the whole composed input; evidence first, as for the Oracle and the Editor.
  (2) *Reconciliation gains two channels:* the transcript turns the figure was shown, and its own
  earlier bridges, so a second-hand term is attributed to the turn it came from, whose own
  reconciliation chains to a bridge. Still by term: an argument carried without its vocabulary
  passes clean. (3) *`round_complete`* per round: seat order, each turn's status, input tokens,
  latency and cost, the round's total, and the full stop check. (4) *A request timeout per role:*
  `CALLS.timeout_s` becomes the default with per-role overrides; the Editor starts at 600 s, others
  stay 180 s; recorded in the config snapshot. `0fe6`'s Editor took 94.5 s on 12,133 input tokens,
  a full ring will be several times that, and an Editor failure hard-fails the run, its retry paid
  twice. The token-ring Editor's input is designed in its own slice. *Rejected:* parsing the raw
  request for what a figure saw (fragile; a replay should not depend on reconstruction); keeping the
  old channels (every second-hand use reads `unbridged`); counting transcript terms as clean (hides
  the path L1 measures); one longer timeout for every role (a figure hanging for ten minutes is a
  failure to see quickly).
  *Built 2026-11-30 (6b, `c3d16b4`):* (2) reconciliation runs on `ring.said_text` in both
  topologies, so what any seat is shown has been reconciled where it was written (owner-agreed
  amendment); (3) `round_complete` carries `wall_s` and `turn_latency_sum_s`, never a summed
  latency as the round's time; (4) `CallsConfig.role_timeout_s`, Editor 600 s, and `timeout_s` on
  every `round_trip`.
- **L6 — The Oracle keeps its name.** **RESOLVED 2026-11-30 (owner).** "Oracle" reaches a figure
  in the stand-in prompt, the tool name `ask_oracle`, and 6b's transcript and input keys
  (`consulted_oracle`, `your_oracle_answers`). Claude recommended a plain name in everything a
  figure sees (to Plato and Marcus an oracle carries divine authority; the effect would differ by
  figure, read as personality, and travel second-hand, as in `0fe6`'s "The Oracle explains …").
  The owner kept "Oracle" everywhere. *Recorded so that it stays a known suspect:* if the Detective
  finds figures deferring to their bridges, the name is one candidate cause. *Rejected:* the plain
  name (Claude's recommendation); an A/B test of the name; renaming in token-ring only (round 1
  and later rounds would describe one tool two ways).
- **L7 — The figure's ring-turn prompt.** **RESOLVED 2026-11-30 (owner),** drafted by Claude and
  read by the owner; frozen at 6c's commit (`prompts/figure_ring.md`, a template filled from
  `choir/ring.py`'s constants, added to the stand-in in rounds 2–4). What it does: respond only to
  what others said, never to what is known of them; answer a question first; **state the whole
  current position in every turn, never "as before"**, so whichever turn proves last is a full
  restatement; quote 3–40 words exactly, from one passage; name writers by id; the declaration
  rules as plain conditionals, since a slip fails the turn and the seat; engaging others optional,
  with "nothing obliges you to agree or to disagree", so the machinery does not manufacture
  dispute. It never mentions stopping, rounds left or the cap: a declaration should describe the
  turn, not steer the ending. No examples (J9); the breach guard ran clean for all four figures on
  the filled text. *Found while drafting:* the transcript showed speakers by name only, while the
  registry takes figure ids, so every live stance, question and challenge would have been rejected
  `bad_target`; 6c adds `speaker_id`. 6b's probes could not see it: their scripted turns knew the
  ids. *"My case rests" (owner):* each figure's final turn is a complete restatement by the rule
  above, and the phrase belongs to the narrator, rendered from the trace as "Plato's case rests"
  (K23: no pronoun, the name form only). *Rejected:* closing statements after the stop (four more
  calls, and a last word no one can answer invites a new argument); the phrase in the figures' own
  text (a later lawyer's idiom placed in every voice, our own leak in the instrument built to find
  leaks); an eighth declaration (reopens the locked seven, and invites resting early to finish); a
  recap of a figure's own positions (the transcript already holds its turns).
- **L8 — The token-ring Editor.** **RESOLVED 2026-11-30 (owner),** prompt drafted by Claude and
  read by the owner; frozen at 6c's commit (`prompts/editor_ring.md`). One call, Luna at `high`,
  600 s (K20, L5). *Input:* the hub-and-spoke document's parts; every passage a figure cited in any
  round, once, with neighbours; every bridge it received, by round and number; the ring: each turn
  as declared, each object's registry outcome (registered, or the notice and why: "anchor not
  found" is evidence fidelity, not leakage), each round's stop record, final question and
  challenge states. Never reconciliation or leakage flags (K7), what a seat was shown, or prompts.
  *Audit:* `answer_class` on the position in the figure's last turn, complete by L7's rule
  (Claude's first design judged the last turn as written; the owner pointed out it could be a
  pointer, "I have nothing more to add", and L7's restatement rule removed the problem at its
  source); evidence verdicts over every passage cited in any round; a new `declaration_fit`
  (`consistent`, `declared_no_change_but_shifted`, `declared_change_not_visible`; null when the
  figure took no ring turn): the stop's trust gap (L3) given a reader, observing, never inferring a
  change of mind; `modern_knowledge` counts another figure's bridge-derived words as modern; a
  `topology` note and value (`added_value`, `little_added`, `poor_routing`), the distinction §13
  asks for, a category and not a score. Counterfeit consensus includes a bridge repeated around
  the table. Disagreements are those still standing at the end. In the answer, movement only as
  declared. *Knowledge of the panel beyond the transcript stays with the Detective* (Leakage &
  Detective §2): one model under both seats would give the same weak signal twice (K19).
  *Rejected:* judging the last turn as written; a numeric topology value (A3); prose only for
  topology (the scorecard would have to read meaning into prose); giving the Editor panel-knowledge
  leakage.
- **L9 — Declarations: two axes, and register, don't fail.** **RESOLVED 2026-12-01 (owner, on
  Claude's recommendation),** on the first held-out run. *Evidence:* in `20261201T104323Z-7310`
  (held-out question 1; owner-supplied: the five held-out questions were generated by Gemini in a
  fresh chat with no project context, committed in `d34e948` after the freeze) Marcus in round 2 and
  Darwin in round 3 each declared `no_material_change` with `new_evidence` and no change reasons
  ("new passages, same position"). `RingTurn` rejected both turns (L2's exclusivity rule), each
  figure was failed for the run (L3), and the second failure hard-failed the run before the Editor;
  $0.011, no synthesis. The turns were otherwise sound, and two figures reached the same reading
  independently. *Diagnosis:* the rule conflated **position** (changed, refined, unchanged) with
  **contribution** (new argument or evidence, or none); §12's strong pattern asks for both "no
  change" and "no new evidence", which the stop can check without rejecting the turn. And a
  bookkeeping inconsistency cost a seat, against L2's own principle, which had stopped at the parse
  rules. *Decision:* (1) `new_argument` and `new_evidence` may stand beside `no_material_change`;
  `no_material_change` still excludes `changed_position`, `refined_position` and withdrawals. (2) The
  declaration rules (non-empty and unique; that exclusivity; insufficiency declared iff it is the
  status; change reasons iff a change or withdrawal; one "?" in a question) leave the parser for the
  registry: a breach is a `declaration_inconsistent` notice (`bad_question` for the question), the
  turn otherwise counts, and its vote is `other`. A turn that does not parse at all still fails. (3)
  Votes: `no_material_change` (with no new argument or evidence, and no inconsistency: the only stop
  vote), `unchanged_with_new_material`, `movement` (position only), `other`, `failed`. (4) The ring
  prompt's declaration bullet says so: re-frozen with a new hash (`4213e0cb…`, was `35be136f…`),
  breach guard clean for all four figures. *The freeze, recorded:* the re-freeze came after the
  held-out questions were seen; the change is narrow, driven by this trace and not by any
  question's content, and the owner kept questions 2–5. *Rejected:* stronger prompt wording alone
  (fights a reading two figures chose independently, and each slip still costs a seat); leaving
  it (more hard fails teaching nothing new); a fresh held-out set (the strict alternative, offered
  and declined).
- **L10 — What the first held-out rings show.** **Recorded 2026-12-01, findings, not decisions;**
  design input for 6e, 6f and any revision of the ring prompt or stop. Evidence: the five held-out
  runs (Build Plan, 6d). (1) *The early stop is unreachable in practice.* Every complete ring ran
  to the cap: figures keep adding `new_evidence` or `new_argument` beside `no_material_change`, and
  L9 counts that as a non-stop vote, as §12 asks ("no materially new evidence"). Either the figures
  over-declare new material, or §12's strong pattern is too strict for how they work; the cost is
  four rounds every time (about $0.03 a ring). (2) *No contest.* No challenge and no question in
  five rings; 66 of 67 stances agree or build on. The machinery works (offline, every object
  registers); the figures do not use it. Candidate causes, untested: the base model's agreeableness,
  and the ring prompt's "nothing obliges you to agree or to disagree" read as leave to agree.
  (3) *The question goes to the Oracle first.* 10 of 11 consultations opened with the question
  itself; L4's check refused each, and each figure re-asked with a term. K22's drift is
  systematic, and the guard holds. (4) *The Editor's own readings.* `declaration_fit` was
  `consistent` for all 16 figure audits, where the first ring (`61fc`, before the freeze) caught
  one shift; `topology` moved to `little_added` for questions 3–5. Same model as the figures (H1):
  a weak signal of agreement, not convergence. Nothing changed on these findings; the prompts stay
  frozen at `4213e0cb…` and `470589fa…`.
- **L11 — The Editor split test (6e).** **RESOLVED 2026-12-01 (owner, on Claude's
  recommendation), as design; not run.** Refines K20. *Arms,* on the frozen Editor inputs of the
  four complete held-out rings (questions 2–5; question 1 hard-failed before its Editor): A, the
  one call on Luna at `high`: the 6d output itself, the same input bytes and prompt
  (`470589fa…`), so no new call; B, a Luna `high` audit followed by a Luna `high` synthesis; C,
  B's audit reused byte for byte, followed by a `gpt-6.1-terra` `high` synthesis. A against B
  tests the split; B against C tests the model. *Prompts:* `editor_ring_audit.md` and
  `editor_ring_synthesis.md` are cut from `editor_ring.md` without rewording: only the titles, the
  line saying what the Editor does, and the section headers change, and a probe holds every other
  line to the frozen prompt. The synthesis keeps the audit section, as the meaning of what it
  receives, so B differs from A in the split alone. The synthesis receives the frozen input
  unchanged and the audit as a second document. *Reading:* synthesis-only blind packets (B and C
  share an audit, which would name them); the owner picks one preferred answer per question;
  Claude's picks are sealed by SHA-256 first. *Rule, fixed before any output is read:* C is
  adopted if, on at least three of the four questions, both readers pick C; otherwise B, if on at
  least three both pick B or C; otherwise the one call stays. An arm whose assembled output fails
  a check counts as not picked on that question. The audits are compared field by field by code
  (A against B), as evidence beside the rule, not part of it. *Known limits of the blind:*
  Terra's voice may be recognisable from 5d; the Build Plan's 6d table shows A's dispositions.
  *Rejected:* K20's two arms (the split and the model change together, so a difference names
  neither); a fresh one-call run for A (the 6d output is a sample of exactly that
  configuration); full packets (the shared audit unblinds B and C).
  *Run 2026-12-01 (`45d1f59`): the one call stays.* Twelve calls, each once, $0.226. Every split
  audit was valid; **B's assembled output failed check 5 on questions 2–4** (its Luna synthesis
  named figures by display name, not id, in `convergence` and `unresolved`: 3, 2 and 1
  violations); Terra's synthesis on the same audit and input passed every check on all four, as
  did A. *Before any key was opened (owner, on Claude's recommendation):* B is disqualified on its
  validity record. In a live run an invalid Editor output fails the run, and the rule as written
  could have adopted B on C's picks (`B or C on at least three`): a hole in the rule, found when
  it bit. Packets: A against C for questions 2–4, all three arms for question 5. *Picks,* Claude's
  sealed first (salted SHA-256 `03b1dba4…`, verified on reveal), keys verified against their seals:
  the owner picked A on all four questions; Claude picked C on questions 2 and 4 and A on 3 and 5;
  both picked A on questions 3 and 5, so no clause is met. *Cost:* a full C arm $0.047–0.054 per
  question, the one call $0.004–0.009. *Findings, recorded, nothing changed:* (1) *The id
  convention is carried by context, not stated.* Neither ring Editor prompt says that
  `convergence` and `unresolved` take figure ids; the one call, which first writes its own audit
  keyed by `figure_id`, used ids on all four, and Luna's synthesis alone did not on three of four
  (that the audit carries the convention is a reading, not shown). A latent
  fault in `editor_ring.md` too, for its next revision. (2) *The split synthesis names its
  machinery:* B's answer on question 5 says "as the audit notes" to the reader. (3) *Two Luna
  audits of one input agree on 109 of 142 fields* (the one call's against the split's: 29/36,
  25/35, 26/34, 29/37); the split's graded `supports` where the one call said `partly` 21 times,
  the reverse twice; on question 4 they differ on whether Marcus and Plato answered, on Plato's
  `declaration_fit` (the split's `declared_no_change_but_shifted`, the first non-`consistent`
  reading since `61fc`), and on Darwin's gate. One sample per arm, so the split's effect and
  sampling noise cannot be separated; either way the Editor's labels carry a noise floor of about
  a quarter of fields, which bears on L10 (4) and on how 6f reads the Editor beside the Detective.
  (4) *The owner's blind preference reversed 5d's:* the one call over Terra on every question here.
  *His criterion (owner-supplied, after the keys):* the answer that leads with the verdict and gives
  the reasons as one argument, over one that runs as a roll-call, a paragraph per figure. Checked
  against the keys, every pick led with the verdict and every answer passed over was a roll-call
  (Terra's three times, and on question 5 Luna's split synthesis too). The roll-call is partly the
  prompt's doing ("each material line tied to the figure it came from by name", read literally), so,
  as in 5d, the preference is for a form more than a model: a design input for the next Editor
  prompt revision ("lead with the answer; attribution inside the argument"), the owner's product
  choice, tested on a fresh held-out set and never by re-running these inputs. (5) *Topology,
  open:* the owner's 5d hypothesis (token-ring needs less synthesis from the Editor) fits this
  result but is not shown: topology, questions, Editor shape and reading all changed between 5d and
  6e. A narrower alternative fits as well: these rings did not contest (L10), and convergent inputs
  leave little to synthesise. The test is the same three arms on a contested ring's frozen input
  (about $0.25), once a ring contests.
  *Mechanics, kept:* the split remains in `choir/editor.py` and `editor_replay --split`, wired into
  no run.
- **L12 — The Detective, groundedness and the parts of quality (6f).** **RESOLVED 2026-12-01
  (owner, on Claude's recommendation), as design; not built.** *The model pass is built* (6f.3):
  without it the report is clean nearly every time, since the 6d rings carried almost no breach
  terms. *One call per run,* not per turn: the Detective must see the whole conversation to judge
  knowledge of the panel. *Planted leaks are written by Claude after the Detective's prompt is
  frozen,* to a mix fixed now: twelve plants in four kinds (a modern term, a modern idea in old
  words, later-life biography, knowledge of the panel), graded by difficulty, and six clean
  controls, sealed by SHA-256 before the Detective reads them; the prompt is never revised on
  them. *The Detective's tile is never green:* its best state reads "nothing found; caught n of
  12 planted", because absence is not evidence (Leakage & Detective §6). *Groundedness, not
  certainty:* the model pass also writes a claim ledger for the Editor's answer (each claim
  traced to a figure and a passage it cited and opened, attributed but unsupported, or untraced,
  a fifth voice), and the scorecard shows **Groundedness** as one ratio, traced claims over all
  claims, with its funnel, its denominator and its method (claim split and verdicts by model;
  Editor and Detective one model, so a confirmed verdict is one judgement read twice). *Quality
  stays a reader's judgement,* and is approached through measured parts, each its own tile and
  never summed: groundedness, boundedness, retrieval discipline, disagreement kept, directness,
  independence. A part earns the name "quality" only by predicting what independent readers
  prefer blind, tested over the Phase 10 regression set; until then no tile is called quality.
  *Rejected:* deterministic only (blind to ideas, biography and the panel); per-turn calls
  (sixteen calls a ring, blind across turns); plants from an outside model (more independent,
  more of the owner's time, when the risk is tuning, which the freeze handles); a green Detective
  tile; a composite certainty or quality score out of 100 (invented weights over unlike things,
  read as trust: A3 one level up).
- **L13 — The Detective's model pass (6f.3).** **RESOLVED 2026-12-01 (owner, on Claude's
  recommendation), as design; prompt frozen at this slice's commit.** *Input:* compiled by code
  from the trace and the corpora, frozen and hashed: the canonical question; per figure its
  lifetime, horizon year, works, every passage it opened in full and every explanation it
  received; each turn's said text, passages, explanations held and the earlier turns it was
  shown; the Editor's answer. Never the Editor's audit or any deterministic finding: the model
  would anchor on them, and agreeing with what it was shown proves nothing; code compares
  afterwards. *Output:* soft findings in three kinds (modern knowledge, however worded; own
  biography; knowledge of the panel), each with an exact quote and the missing channel; how each
  explanation travelled (as a term, an argument, or unused: K22's case, which term matching
  cannot see); and the claim ledger. Code checks quotes and passages, registers failures as
  notices, never repairs, never grades a model finding hard, and computes Groundedness. *The
  catch-rate test:* twelve leak plants (L12) and **four ledger plants** (claims no figure made,
  slipped into Editor answers), one plant per copy, written and sealed after the freeze; six
  controls, the unplanted inputs (the four 6d rings, `0fe6`, `61fc`); caught means a valid
  finding (or an `untraced` ledger item) sharing five consecutive words with the plant. *Fixed
  before any plant exists:* if fewer than 8 of the 12 leak plants are caught, the same plants and
  controls run on Terra (H1, one variable at a time). *Rejected:* showing the Detective the code's
  findings (saves repeated work, costs independence); no ledger plants (an untested Groundedness
  tile); a Detective failure failing the run (it is terminal and read-only).
  *Run 2026-12-01 (stage 2 at `9270e7c`, 6f.3b re-score at this commit):* plants sealed after the
  freeze (`heldout/plants_6f3.json`, `f281eb2d…`, verified before the run); 22 calls, each once,
  all valid, $0.110. **Leak plants 12 of 12, ledger plants 4 of 4,** every leak caught with its
  kind matched, at every difficulty; each leak copy drew exactly one finding, the plant. The six
  controls drew no soft finding. Fewer than 8 was the Terra trigger: not met, so the Detective stays
  on Luna. *What it shows, and its limit:* the Detective catches an inserted leak and names its
  kind. The plants were Claude's: confident sentences added at the end of hedged turns, which a
  reader can notice as out of place before judging them as leaks. So the rate is an upper bound for
  leaks a figure makes in its own voice, mid-argument; and no findings on the controls cannot tell
  a clean run from a leak below what the Detective notices (Leakage & Detective §6). A harder set
  (an outside author, mid-sentence, the figure's register) is carried to Phase 10. *Bridges:* of
  the controls' 15 explanations, 8 travelled as a term, 5 as an argument, none unused, and two
  quotes were not verbatim (notices): K22's case, an explanation carried as an argument, is now
  measured. *The ledger rule, changed after the data and only in the cautious direction (6f.3b,
  owner, on Claude's recommendation):* stage 2's checks refused 145 ledger items, so Groundedness
  rested on subsets, and a refused item left the denominator, which can only raise the ratio. Two
  causes in the checks, not the model: quotes were anchored only in the answer's text, while the
  prompt's "the answer" is the whole answer object (69 refusals); and an item whose fields did not
  fit its status was dropped. Now a quote anchored in any one string of the answer object is a
  claim; an item that does not fit its status is `inconsistent` and counts as not traced; a
  malformed item can lower Groundedness, never raise it; plant scoring reads the code's class.
  Re-scored from the saved outputs with no new calls: every quote anchored; plants unchanged;
  Groundedness on the controls 0.30 to 0.64 (`8429` 0.545, `7893` 0.636, `9ba4` 0.300, `30c4`
  0.400, `0fe6` 0.520, `61fc` 0.579); 26 items `inconsistent`, 20 of them `unsupported` while
  listing passages the figure cited and opened (the model lists the passages it checked, so
  counting them as not traced agrees with its own verdict). One sample per run, the claim split the
  model's. The prompt stays frozen. *Lesson:* the check was narrower than the prompt it enforced,
  and the narrowing was invisible until the ratios were read.
- **L14 — The scorecard and run report, rules v1 (6f.4).** **RESOLVED 2026-12-02 (owner; the
  scales and budgets are the owner's, the layout designed together in a mockup).** *Built at
  `54f615e`.* One HTML file per run, rendered by code from the run folder and its optional
  Detective, convergence and model-pass files, with no model call, no URL and no absolute path;
  inputs are named by file name and SHA-256. Nine measures in three clusters (the run, the
  evidence, the deliberation) plus an Independence strip; each shows its value, its status and the
  rule that set it. **No overall colour, no quality colour, no sum across measures** (A3, L12).
  *The rules, versioned constants in `choir/scorecard.py` (`RULES_VERSION = "1"`):*
  - **Cost:** green ≤ $0.05, amber ≤ $0.15, red above. The ring is linear from $0 to $0.50, half a
    cent per 1% (owner); above $0.50 it fills and reads "over scale".
  - **Time:** machine time only, the duration less every wait for the asker; the waits are shown,
    never judged. **Never coloured** (owner: a long run may be a good one). The ring is linear from
    0 to 600 s, 6 s per 1%.
  - **Figures:** green complete, amber a figure failed, red the run failed.
  - **Groundedness:** green ≥ 80% with none untraced, amber 50–80% or any untraced, red below 50%;
    no model pass reads "not assessed".
  - **Citations:** green all opened, amber any never opened, red any outside the corpus. A passage
    counts as opened only if it was opened in every turn that cited it.
  - **Detective:** never green; red any hard finding, amber any soft; otherwise "nothing found"
    with the catch-rate line, shown only while the Detective's prompt hash is the one that was
    tested (`bdea4e7d…`).
  - **Steering, stop votes, challenges, independence:** signals, uncoloured.
  A missing input never fails a report: what depends on it reads "not assessed", in grey.
  *The view:* rings by default, tiles by the reader's toggle, one breakdown per measure. *Switching
  runs:* a separate page, `traces/reports.html`, a run picker over each run's own report. A report
  never lists other runs, so it stays byte-identical as runs accumulate and stands alone when
  downloaded. Building the page reads finished traces after the fact and feeds no run (System §8).
  *Which runs are listed:* only runs with at least one completed call whose every raw body carries
  the API's own response envelope (`"object": "response"`, an id starting `resp_`), written
  verbatim by `core/llm.py` and produced by no fake in the repo; failed and aborted live runs are
  listed and marked. *Gaps, recorded:* a live run whose every call failed before a response cannot
  be told from an offline probe's scripted failure, so it is not listed (one such run,
  `20261130T122843Z-da44`); two early probe runs that made one real Editor call on scripted figures
  are not listed either; and offline probes write into the same `traces/` as live runs, which is
  why a filter was needed at all. The thresholds are the owner's budgets, not yet calibrated on runs
  in both topologies, as K19 proposed: the five 6d rings cost $0.011 to $0.032 before the
  Detective. *Rejected:* a log scale for cost (finer where runs land, but no longer "percent of
  $0.50"); budgets per topology (a rule nothing could test with one topology live); a run list
  inside each report; a heuristic for liveness where the trace holds no fact.
- **L15 — The Detective in every run (6f.5).** **RESOLVED 2026-12-02 (owner, on Claude's
  recommendation).** *Built at `df12bba`.* `choir/detective_step.py` runs after a valid Editor
  output, in both topologies, through the run's own trace: the Detective input compiled from the
  events written so far (`detective_input.json`), the model pass, the deterministic report, then
  voice convergence on the embedding model's single owner (K9); `detective.json` and
  `convergence.json` are written once, each named by its SHA-256 in an event. A Detective failure
  never fails the run (L13): a failed or invalid pass is recorded in `detective.json`, and a report
  or convergence failure is a `detective_error` event. A run with nothing to audit (it ended at
  the Host, the Choir hard-failed, the Editor's output was invalid) records one
  `detective_skipped` with the reason. An abort stays an abort and leaves no `detective.json`.
  `run_deliberation` renders `report.html` from the run folder after the trace closes, since
  `summary.json` exists only then. *Three things a growing trace forced:* (1) a live report hashes
  the events up to the last one it read (`events_upto_seq`), and the scorecard checks that prefix;
  replays, whose prefix is the whole file, are still accepted; (2) the report states no run status
  (`status: null`, `audited_after: editor_output`), and the scorecard takes status from
  `summary.json` only; (3) the Detective's cost is the run's own round trip, counted once. *Proven
  offline:* 8 tests in `detective_run_probe`, each guard shown failing by mutation and restored by
  hash. *Live (2026-12-02), two runs, each once:* `20261202T135947Z-2298` was answered directly by
  the Host ($0.0002): one `detective_skipped`, no `detective.json`, the skip path live.
  `20261202T140713Z-5f55` routed token-ring (7 ≥ 5), four rounds to the cap, a valid Editor
  (`recommended_conclusion`), then the Detective: its events between `editor_output` (299) and
  `run_complete` (308); model pass `ok`, 41 s, $0.0048; 0 hard, 0 soft; `events_upto_seq` 305,
  accepted by the scorecard; 60 calls, $0.0309, the Detective counted once; machine time 4 min
  25 s of 4 min 37 s. Both questions were the owner's, unseen by the design chat; the first was
  answered directly, so the second was a new run, not a re-run (owner, on Claude's
  recommendation). *Findings, recorded, nothing changed:* (1) *Groundedness 6 of 14 (43%), the
  first red.* The 6 unsupported items are figures' qualifying clauses no cited passage carries;
  the 2 untraced are the Editor's statements about the evidence ("these writings do not
  establish…"). The ledger cannot tell a statement about the evidence from a claim about the
  world, so an honest "the sources don't settle this" counts against the ratio: a limit of the
  measure, recorded for the next Detective prompt revision, not a fifth voice (*addressed in 7b.2:*
  M5, decision B). (2) *A disagreement:*
  Marcus `disagrees` with Plato in round 2; across the held-out rings and this one, the second
  (`8429` had the other, L10). (3) *The ring drew a figure in:* Douglass declared insufficient basis in rounds 1–2 and
  answered in rounds 3–4. (4) *No Oracle call in sixteen turns,* on a metaphysics question. (5)
  *No early stop again:* four clean stop votes over rounds 2–3, never four in one round. *Display
  fixes (`5f3d2aa`):* a run the Host ended shows the Host's own text; the deliberation centre
  reads "not assessed" with no topology, and counts disagreeing stances beside challenges ("0
  challenges · 1 disagrees"); the Challenges measure's rule is unchanged. *The record (6f.5c,
  `fc83d2f`, owner):* each report holds a plain record of the run, collapsed after the answer, read
  from the run folder: the Host's framing and scores, every turn as said, cited passages from the
  run's own Editor input, each figure's Oracle exchanges labelled private, the Editor's full audit.
  The view answer never appears (K8). A record for a reader without the app, not the deliberation
  view: the app gets the streaming view with avatars and the scripted veneer (K23).
- **L16 — Phase 6 closes with two behaviours untested live.** **RESOLVED 2026-12-02 (owner, on
  Claude's recommendation).** Phase 6's trace evidence asked for a reasoned early stop and a
  direct question blocking termination. The early stop happened once, in the first live ring
  (`20261130T183052Z-61fc`, round 2), before the prompts froze and before L9 changed what counts
  as a stop vote; under the current rules it has not happened in the six rings since (L10, L15).
  No figure has asked a direct question in any of the seven. Both are built and proven offline
  (`ring_probe`, `ring_run_probe`). They are carried forward as untested live under the current
  rules, to be watched for in Phase 11's behaviour study, where a hundred questions not chosen to
  provoke them make any occurrence evidence. *Rejected:* a fresh held-out set aimed at them now
  (questions steered toward a behaviour are a form of tuning, and a prompt change would need a
  new freeze and new questions). *Updated 2026-12-03 (owner):* an early stop under the current
  rules has now been seen live once, in 7b.1's paired test: d1a3's arm A
  (`20261202T183533Z-3242`) stopped after round 3 of 4 on four clean `no_material_change` votes,
  with no blockers and no failed seats (M4). One sample, in the arm with the fact pack; arm B of
  the same pair ran all four rounds. The direct question remains unseen live. Both stay on Phase
  11's watch list.

---

## M. Phase 7 — the Researcher and the fact pack

Settled 2026-12-02 and 2026-12-03, slice by slice; written up at the phase's close (7d) from the
commits, the run reports read in the design chats, and the owner's decisions. One sample is not a
rate: the counts below are observations, and where a model's reading or Claude's is the measure,
that is said.

- **M1 — Search is app-mediated, through Exa (C1's open item).** **RESOLVED 2026-12-02 (owner, on
  Claude's recommendation).** The Researcher calls a search tool our code serves; the vendor is Exa,
  asked for search results only (`research/search.py`: links, titles, dates, scores; page contents
  are never requested); our code fetches every page itself, so every extract is checked against a
  page we hold. *Rejected:* the model provider's native web search (its extracts cannot be checked
  against a fetched page); Brave (blocked on the owner's work network); Tavily's or Exa's own page
  contents (a check against the vendor's rendition of a page, not the page). *Storage, decided in
  the cautious direction:* Exa's terms on keeping results are ambiguous, so the trace keeps per
  result only its rank, URL, title, date and score; the raw response is never written. Fetched pages
  stay in the local `raw/` folder, never the repository, the rule for corpus texts. *Owner-supplied
  (Exa dashboard, 2026-12-02):* a rate limit of 10 requests per second (`core/config.py`), no
  rate-limit headers seen, $10 of free credit, no automatic top-up. In 7a's live stage, Exa's own
  request log matched the trace's 14 searches. *Parked for V3:* Exa's zero-data-retention tier; the
  queries here are gap texts, scanned for identity terms before they leave, so it is not needed
  while a query carries no working context.
- **M2 — The Researcher (7a, 7a.5).** **RESOLVED 2026-12-02.** *Built at `1fb7d3c`, offline:* a
  standalone unit in `research/` (the fact-pack schema, `verify()` in two passes, search and fetch
  with live, stub and replay backends, the bound tools with their guards), its prompt frozen at
  `dfa23ffe…`. *Budgets (`core/config.py`):* 3 searches per run across all gaps, 2 fetches per
  search and 6 in all, 3 claims per gap, extracts of 8 to 60 words. *Checks by code:* every accepted
  claim's extract is on a page fetched `ok`, verbatim; every number in the claim is in its extract;
  references resolve; the output is invalid on a missing, unknown or duplicated gap, too many
  claims, claims on an unfound gap or a found gap with none. A reference to a rejected claim is
  dropped and recorded, never shown to the Choir. *What code cannot check:* whether a claim says
  more than its extract (see M7). *Fixed in 7a.5 (`d39420b`), from 7a's live stage:* (1)
  bot-challenge pages are `fetch_challenged`, checked before `fetch_empty` (all five live "empty"
  pages were NCBI, PMC or PubMed challenges); getting past a challenge is out of scope, and NCBI's
  own API is a later option; (2) the verbatim check runs a ladder on the page text only, the extract
  never altered: exact, then line-break hyphens dropped, then kept, and (from `a873de3`) a last
  chance that ignores whitespace while letters, digits and punctuation still match exactly, in
  order; control characters become spaces and soft hyphens are removed; `matched_on` records the
  rung; case stays strict (0fe6's F1, a capitalised "The", stays rejected); (3) a fetch is charged
  to the earliest search that returned its URL and still has budget, the per-search cap kept because
  the frozen prompt states it; (4) dates are parsed in code (`date_iso`, `date_precision`). *Fetch
  statuses:* `ok`, `fetch_challenged`, `fetch_empty`, `fetch_blocked`, `fetch_failed` with an
  `error_class`. On a filtered network a block can look like a dropped connection, so filtered and
  absent cannot be told apart; the machine label records which network a run used. *The identity
  guard covers what leaves, not the local record:* a query refused for an identity term is sent
  nowhere and appears in no event but `call_model`'s own record of the model's tool call, which is
  left as it was (redacting it would falsify the trace). *Live (`c50b89b`), five Researcher runs on
  the gaps of the five most recent live runs:* 14 searches, 16 fetches (7 ok, 4 blocked, 5 "empty",
  later reclassified as challenges), 5 claims accepted, 6 rejected (reasons: 5
  `extract_not_verbatim`, 2 `number_not_in_extract`), 4 gaps found, 1 searched and not found; $0.11.
  Of the 5 verbatim rejections, 4 were our extraction's artefacts, accepted after 7a.5 on the stored
  pages, and 1 a genuine misquote. *Predictions, sealed and salted before any live call
  (`caab3e1b…`):* P1 a gap ends unfound or with all claims rejected — held; P2 a verbatim rejection
  — held; P3 a fetch fails or is blocked on this network — held (P2 and P3 were easy calls); P4 all
  three searches used in most runs — held, 4 of 5; P5 no tier-5 source, median tier 2 or 3 — half
  held: no tier 5, but the median was tier 1. *The blind reading of 7a's five claims is void:* the
  reader's pop-up clipped the claims. **Standing lesson:** *a blind reading counts only if the
  reader saw the whole item: plain text, in full, never a fixed-size field* (owner: no pop-up
  questions).
- **M3 — The pack enters the run (7b.1), one variable.** **RESOLVED 2026-12-02 (owner).** *Split
  (owner):* 7b.1 delivers the pack with no prompt changed, so the pack is the only new thing a
  figure sees; prompt revisions wait for 7b.2. *Built at `d34546e`:* when triage lists a
  `needs_research` gap the Host scores provisionally, runs the Researcher, then scores again with
  the pack; topology follows the final score, and `score_change` is computed in code
  (HostDecisionRecord schema 5, with `researcher_status`). The pack is frozen in `ChoirInput`
  (schema 2), shown before deliberation (`fact_pack_shown`), and composed with the question for
  every figure in every round through one template, the only new model-facing line: "Facts supplied
  with this question, from current sources:" (`pack_block_sha256`). A Researcher failure is the run
  outcome `researcher_failed`; a pack with no facts is still delivered. Reconciliation counts the
  pack as given with the question; `figure_bound` records the hash of the view each lane composed. A
  live Researcher refuses to start without an identity-terms file. *Live (`e8f7877`), the five 7a
  questions re-run:* 4 of 5 got a pack (61cb ended at a clarifying question under `--auto`); all
  four final scores differed from their provisional ones (−2 to +3), and no topology changed. In
  b517, the pack's one number (ONS earnings growth) was used by all four figures, Darwin moved from
  a decline to `grounded`, and a question that failed in November completed. *The comparison with
  November is inconclusive:* only two questions had figure turns then, and Phase 6 changed the run
  in between, notably the Oracle's concept check (L4), which, not the pack, explains 0fe6's fall in
  question-naming requests. *Predictions, sealed before any 7b.1 live run (`504f692d…`):* Q1 triage
  flags research on 4 of 5 — held; Q2 declines fall but not to zero — not scorable (no comparable
  set); Q3 question-naming requests fall but persist — held, confounded by L4; Q4 a score changes,
  at most one topology — held; Q5 uneven uptake — held (329f: three figures echo the pack, Darwin
  does not); Q6 no fall on the pornography question — wrong premise (it got a pack this time and has
  no November baseline).
- **M4 — The paired test (7b.1 stage 3).** **RESOLVED 2026-12-02 (owner, on Claude's
  recommendation).** *Rejected:* more November re-runs (each is confounded by Phase 6). *Built
  (`88683f0`):* `paired_7b1` runs each question twice on current code; arm B replays arm A's Host
  (triage, final score, cast) with the Researcher off and no pack, so the pack is the only
  difference a figure can see. *First, offline (`a873de3`):* the whitespace rung (M2); the Oracle
  count includes refused requests (19 of 27 new requests named the question; 8 of 10 were refused as
  `not_a_concept`); uptake reported as two crude measures, echo (10 of 40 turns) and mention (40 of
  40); 329f's one hard finding ("digital platforms") traced to Darwin's own refused Oracle request,
  correct as found. *Three pairs, single samples, observations, not effect sizes:* with the pack
  against without, declines 7 of 20 turns against 17 of 24; Oracle requests naming the question
  (refused included) 9 of 22 against 23 of 24. A pack with a fact cut both (b517: declines 1 against
  4, question-naming 0 against 8); a pack with no facts (0fe6: searched, not found) changed neither.
  *Reading:* J10's declines and K22's question-to-Oracle look like symptoms of missing facts more
  than habits of the figure prompt. *Predictions, sealed and salted before Part B (`1fad5d15…`):* R1
  fewer than four pairs complete because an arm A gets no pack — wrong premise (every arm A got a
  pack; only three questions qualified); R2 declines no higher with the pack, and a decline turned
  grounded — held; R3 a pack number echoed by two figures — held; R4 the pack does not stop the
  question going to the Oracle — **wrong**, and usefully (b517 went from 8 to 0), so 7b.2 spent no
  prompt change on it; R5 mention counts more than echo — held. *The first live early stop under the
  current rules:* d1a3's arm A (`20261202T183533Z-3242`), token-ring, stopped after round 3 of 4,
  `decision: stop`, `all_no_material_change`, four clean votes, no blockers, no failed seats (L9;
  see L16). *Run report (owner):* the pyramid order — question, answer, scorecard, score panels, the
  deliberation, then research (a compact card with the pack as the figures saw it; details behind a
  click; domains, not URLs). *Correction found in 7b.2 (M5):* the 7b.1 Detective could not see the
  pack, so a figure using a supplied fact was a `modern_knowledge` leak by its prompt; on the seven
  live 7b.1 runs with a pack, 17 of 18 such findings quoted supplied facts, and arm B had none
  against arm A's 3 and 5. **7b.1's arm-A Detective counts are inflated by this artefact;** the
  decline and Oracle counts are not.
- **M5 — The pack becomes citable (7b.2 stage 1).** **RESOLVED 2026-12-03 (owner, A–C, on Claude's
  recommendation).** One frozen prompt set, changed as one variable (`3357a42`): `figure_standin`
  `7b515e6f…`, `figure_ring` `0639ddcf…`, `editor_hub` `82ceadca…`, `editor_ring` `f73b1ac2…`,
  `detective` `747f692e…`; the Researcher unchanged. *Figures* cite supplied facts by id
  (`fact_citations [{fact_id, supports}]` beside `citations`; Contribution schema 3, RingTurn schema
  4); an unknown or gap id, or a citation with no pack, is recorded in `citation_check`, never a
  failed turn. *The Editor* (hub and ring) reads the pack, leads with the answer and keeps
  attribution inside the argument (L11, finding 4), names figures by id in lists (L11, finding 1),
  and records `fact_references` (check 13). *The Detective* reads the pack as a sanctioned channel
  ("a supplied fact carries only what it says"); its ledger items carry `facts`, with statuses
  `traced`, `declared`, `unsupported`, `pack_only` and `untraced`, and code's `inconsistent` (also
  for a fact not in the pack). *Reconciliation* gives the pack its own `pack` channel. Old traces
  load only through the stored-record readers; live parsers stay strict. **A — a supplied fact no
  figure said** is `pack_only`: in the denominator, not the numerator, and it does not raise the
  untraced amber. *Rejected:* `traced` (the Editor could narrate the pack as if the deliberation had
  established it); `untraced` (calls a supplied fact a fifth voice). **B — a statement about the
  evidence** ("these writings do not establish…", L15) is `declared`, counted as grounded, only when
  code confirms the figure it is attributed to declared `insufficient_corpus_basis` in some turn; an
  unattributed one stays untraced. *Rejected:* removing such statements from the denominator (any
  claim could be reworded as one). Groundedness = (traced + declared) over all six classes;
  scorecard rules v2; the label reads "claims grounded". **C — the live stage** runs on fresh
  questions sealed by the owner after the freeze, with no paired arm. *Rejected:* a pair against
  7b.1 (the prompt set changes as one variable, so a pair isolates nothing). *Baseline, offline
  (`scripts/baseline_7b2.py`):* the M4 correction, and 9 `grounded` figures classed
  `declined_on_evidence` by the 7b.1 Editor.
- **M6 — The Detective re-tested on the frozen prompt (7b.2 stage 2).** **RESOLVED 2026-12-03
  (owner).** Plants written after the freeze, sealed (`heldout/plants_7b2.json`, `df0f4320…`), new
  rather than 6f.3's public set: 6f.3's mix of 12 leak plants (kinds and difficulties) and 4 ledger
  plants, plus 4 pack plants (a modern fact not in the pack, worded like one). 33 calls, each once,
  $0.183 (`6c59cec`). *Leak plants 11 of 12* (every kind matched; easy 4 of 4, medium 4 of 4, hard 3
  of 4), *ledger 4 of 4, pack 3 of 4.* The Detective stays on Luna (L13's rule: Terra below 8 of
  12). `CATCH_RATE` moves to `747f692e…`, 11 of 12, an upper bound since the designer wrote the
  plants. Both leak misses, N10 and K03, were found by the model and refused by the verbatim check:
  each quote closed with a full stop where the text runs on with a comma. Scored as misses; the
  check was not loosened after reading the results, which would let the score choose the rule.
  Refusing a found leak is not the cautious direction for a detector, so it is carried to the
  Detective's next revision. On the seven pack controls, findings quoting supplied facts fell from
  17 to 3. *Prompt defects found, recorded, nothing changed:* (1) the line "a line naming a gap is
  not a fact" (Claude's wording) made the Detective treat "nothing was found" as reaching a figure
  by no channel: all 3 remaining pack findings, on the gap-only 7fb1; (2) the prompt never names the
  Oracle and figures do: 3 false positives on 8429 (Plato, "the Oracle"), none there under the 6f.3
  prompt, one sample; (3) `declared` is mostly applied to items that list passages: code confirmed
  it twice here, never in the live stage, and demotes the rest to `inconsistent`, the cautious
  direction. Groundedness rose on all six older controls, one sample each, with the prompt and
  sampling both changed: not an effect.
- **M7 — Live on fresh questions, and the first valid blind reading (7b.2 stage 3).** **RESOLVED
  2026-12-03.** Questions written by Gemini, the list sealed by the owner after the freeze
  (`5ccff596…`), run in order under `--auto`, each once: 5 runs, $0.127, no repo file changed. Two
  ended at a Host clarification (a cost of `--auto`); three counted, all token-ring: 0239 (degree or
  apprenticeship; degraded live, Marcus at `round_trip_cap`, check 9 held), a45d (office days), 3a90
  (ultra-processed food). *Findings:* (1) **ritual citation:** in 44 of 44 turns every figure cited
  every fact, every round, with near-identical `supports`; a model can satisfy a naming rule without
  meeting it. The check that a fact was cited by the figure that said it is now vacuous, so a ledger
  item traced by a fact rests on the Detective's judgement. (2) No `modern_knowledge` findings,
  against 18 in the baseline. Absence is not evidence; the Detective's stated rate is M6's plant
  line. (3) **A correction to the design's own hypothesis:** 4 `grounded` figures classed
  `declined_on_evidence`, all in a45d, with the Editor now reading the pack. The hypothesis that the
  7b.1 Editor did this because it could not see the pack is not supported. Those figures are
  `grounded` in status but decline the question ("no defensible number…"), and the Editor's class is
  arguably right; the baseline's 9 measured a status-against-answer mismatch. (4) Groundedness 0.80,
  0.58, 0.64, a direction only; a45d's 3 untraced items are the Editor's unattributed conclusions,
  decision B working as designed. (5) Darwin's Oracle bridges in 0239 quote the question's own
  words, and the Detective misread them: minor. *The first valid blind reading,* the nine accepted
  claims against their extracts, in plain text and in full (packet `8d647537…`): Claude's labels
  sealed first (salted, `8339e1b1…`, verified on reveal). **Blind agreement 8 of 9.** On item 2
  (0239's Discover Uni claim, which adds that working and studying together can be difficult, absent
  from its extract) Claude read `beyond` and the owner `within`; on review both read `beyond`, a
  reviewed agreement, not an independent one. A claim saying more than its extract, the gap
  `verify()` documents, has now been seen twice: 0fe6 in 7b.1 (Claude's reading, not blind) and this
  item. All nine claims are shorter than their extracts, and items 7 and 8 drop qualifiers ("32
  (71%)"; 41 of 45 analyses low or very low quality): softening by omission, a risk these labels
  were not built to catch. The owner's first pass was void, because the packet did not say in which
  direction to compare. **Standing lesson:** *a blind packet states at its top what is compared, and
  in which direction.*
- **M8 — The exceptional token-ring intervention (7c).** **RESOLVED 2026-12-03 (owner, D1–D4, on
  Claude's recommendation).** **D1:** after each token-ring round that is not the last, did not stop
  and did not hard-fail, one Host check call (`prompts/host_intervention.md`, `ced3812d…`; role
  `host_intervention`, asserted in config equal to the Host's model and effort) decides `{reason,
  intervene, gap}`; at most one approval per run; hub-and-spoke never checks. *Rejected:* figures
  requesting it (a refreeze of their prompts, and M7 suggests they would request by ritual); code
  reading signals such as repeated declines (brittle). **D2:** one gap, numbered after the pre-panel
  gaps, with the Researcher's frozen prompt and budget. *Rejected:* a one-search cap in code,
  narrower than the frozen prompt it would enforce. **D3:** a failed or invalid check counts as no
  for that round; a failed intervention leaves the substrate unchanged, no further checks run, and
  the run is not degraded on that account. **D4:** no pause; the Host's decision is the approval, in
  the trace, the live stream and the run's record. *Built at `f30ef18`, offline:* claim ids
  renumbered after `verify()` past the pre-panel pack's highest F, the mapping recorded and the raw
  output kept (namespacing, not repair); "Facts added after round N, from current sources:" appended
  to every later turn's question message (`APPENDED_BLOCK_SHA256` `a781ed75…`); `substrate_changed`
  records the substrate version, the round, both packs' hashes, the added ids and the mapping;
  `figure_bound` carries the appended view's hash; reconciliation gives a turn after the
  intervention a channel of its own, `appended`; ChoirInput schema 4, Editor and Detective inputs
  schema 3 (`appended`); pre-panel research events unchanged, the intervention's events tagged with
  their stage; the pre-panel pack found by hash, never by position. No figure, Editor, Detective or
  Researcher prompt changed. `intervention_probe`: 10 cases, 10 guards proven by mutation. *Known
  limits, recorded:* the Detective prompt says facts reach figures "from their first turn"; the ring
  prompt has no change-reason kind for a supplied fact; one Editor-compatibility proof (on 0239) is
  partly circular. *Live, one question written by Claude after the freeze and sealed (`04c98d75…`):*
  "Shopkeepers say that banning cars from a city centre would ruin their trade. Should the city ban
  them anyway?" (`20261203T145135Z-bd58`): token-ring (6), complete, $0.0511 (the checks $0.0006,
  the intervention's Researcher $0.0063), 6 min 14 s, no repo file changed. **The intervention fired
  after round 1 and worked end to end:** gap G2, the Researcher, the mapping F1→F4, the same
  appended block on all 12 later turns; "store density", F4's only new content, in the own text of
  11 of those 12 turns; the Editor's `fact_references` name Darwin and F4, check 13 passes; the
  Detective 0 findings, Groundedness 10 of 11 (0.909), five ledger items carried by F4, one
  `inconsistent` from a Detective id slip. **By Claude's reading the firing is a false positive
  against its own bar:** the gap names "the city considering it", a hypothetical no search can find,
  and repeats G1, already searched before the panel. The Researcher searched the general evidence
  and found the same Spanish study at the same URL as F1; its one new claim (a review: effects
  "positive or non-significant") was rejected on extract length. The Host met the bar in form, not
  in substance. Not revised: the prompt is frozen and this is one sample on a question the designer
  wrote; the owner may read the reason more generously. How often it fires, and how often for good
  reason, are Phase 11 questions.
- **M9 — Phase 7 closes.** **RESOLVED 2026-12-03 (owner).** *Shown live:* the Researcher and its
  checks; the pack frozen and shown before deliberation, in both topologies; provisional and final
  scores with the change computed; figures citing facts; the Editor and the Detective reading the
  pack; the Detective's catch rate on the new prompt (11 of 12, an upper bound); the intervention,
  once. *Not shown:* the intervention's firing rate or precision (one sample, arguably a false
  positive); any effect size for the pack (three pairs). The early stop has now been seen once live
  under the current rules (M4, recorded against L16); the direct question still has not. *Carried to
  each prompt's next revision* (all frozen now): **figures**, ritual fact citation (cite only the
  facts relied on, `supports` specific to the round); **the ring prompt**, a change-reason kind for
  a supplied or appended fact; **the Detective**, the closing-punctuation refusals, gap lines as a
  sanctioned "nothing found", naming the Oracle, the misapplied `declared`, and appended facts
  arriving after round N rather than "from the first turn"; **the Editor and the measures**, whether
  a figure `grounded` in status that declines the question is rightly `declined_on_evidence`, and
  whether status needs a third value; **the Researcher**, claims that add to their extract (two
  cases), softening by omission, and the intervention's one new claim lost to `extract_length`;
  **the intervention check**, whether a gap is findable (a hypothetical "the city" is not) and
  whether it repeats a gap already searched, with a candidate code guard that flags or refuses an
  appended claim whose URL is already in the pre-panel pack. *Cost:* Exa costs about seven times the
  Researcher's model calls per run, small in absolute terms. *Parked for Phase 7 and not done*
  (Build Plan, Phases 2 and 4): switching off the provider's default response storage (`call_model`
  sets nothing; turning it off changes how reasoning items pass between round trips), and a
  `conceptual` factual posture (triage still offers `normative`, `quantitative` and `mixed`). Both
  carried, not yet placed in a phase. *Found at the close:* `summary.json`'s config snapshot
  (`config_snapshot()`) has no research section, so a run does not record the Exa settings or the
  Researcher's budgets beside its model config; carried, a small fix for the next build slice; closed in 8a (N5). *Also
  discussed, not decided:* the text lists for figures 5–8 (Shakespeare: about ten plays and the
  Sonnets, edition and size to settle; Aristotle: Ethics, Politics, Rhetoric, Poetics, perhaps
  biology), for their design sessions in Phase 9.

---

## N. Phase 8 — failure and degraded-run hardening

Settled 2026-12-03 and 2026-12-04; written up at the phase's close from the commits, the reports
read in the design chat, the design chat's own checks on clean clones, and the owner's decisions.
Offline means a probe with fakes; live means the four 8c runs. A row of the failure matrix
proven offline is not a row seen live, and the text keeps the two apart.

- **N1 — The failure matrix, and how Phase 8 was cut.** **RESOLVED 2026-12-03 (owner, on Claude's
  recommendation).** Before any code, the rules (Topology & Steering §14; K9, L3, L13, L15, M3, M8)
  were laid out as a matrix of 28 rows, fault × role × topology → the outcome the rules require,
  and checked against the code and the probes at `18117f4` on a fresh clone. *Found:* anything
  unexpected inside a figure's turn (a tool crashing, an unknown tool, a bug in our code, impossible
  usage figures) was classed `other` and degraded the run; an exhausted account quota counted as a
  figure failure; the Oracle half of §14 ("the figure records the unresolved concept") was not
  built; there was no spend cap in the runner (Phase 3's finding); the research-path proofs
  replayed two gitignored traces, so on a fresh clone choir_probe failed 9 of 50 cases,
  intervention_probe 9 of 10 and detective_run_probe 1 of 8; and 5a's "9 mutations" were never
  named and ran before the stale-bytecode lesson, so they count as unproven. *The cut:* 8a, records
  and reproducibility with no behaviour change, so that every existing probe is a baseline; 8b, the
  rules and the matrix as a probe; 8c, a few live runs that induce faults through real config
  only. *Rejected:* one slice per fault family (they share one injection harness: more stops for
  the same checks); faking model outputs in the live stage (then it is not live); a live degraded
  run (one was already seen, `0239`, M7).
- **N2 — A spend cap and the account's quota stop the run (D1).** **RESOLVED 2026-12-03 (owner, on
  Claude's recommendation).** When the run's estimated spend reaches its cap, or the provider
  returns 429 `insufficient_quota`, the run stops: status `failed`, class `budget_exhausted`, with
  its `source` (`run_cap` or `account_quota`), spend, cap and overshoot in the failure annotation.
  It is never a figure failure, never degrades a run, never counts toward a hard fail and is never
  retried. *Mechanics (8b, `ec94143`):* `CALLS.run_cap_usd` is $0.20, overridable per run with
  `--run-cap`; spend counts model round trips and the Researcher's searches (Exa costs about seven times
  the Researcher's model calls, M9); the check runs before each request, so with up to four lanes in flight
  the overshoot is a recorded bound, not an exact stop. Every role catch-all that turns an error
  into a role outcome re-raises the budget stop first (the lanes, the Oracle, the intervention's
  check and its Researcher, the Researcher wrapper, both Editor calls, the deliberation). *The
  Detective's exception, applied in the cautious direction under L13 (locked):* a budget stop
  inside the Detective step is recorded in `detective.json` and the run completes, since by then
  the Editor's answer is valid. A budget stop writes no `ring.json` and no Editor output; the
  events are the record. *Rejected:* degrading on the cap (a budget would read as a missing
  perspective: V1's masking, in money); a reserve for the Editor (machinery for a case a cap set
  from real costs makes rare). *Live (8c, `9879`, cap $0.01):* the ring stopped in round 3 at
  Darwin's budget check, before any request was sent; spent $0.01010657, overshoot $0.00010657,
  exactly one in-flight request; no figure counted failed; `detective_skipped` with reason
  `budget_exhausted`. *Offline only:* the account-quota path, and a stop inside each role.
- **N3 — Our own bugs fail the run; tool faults are named (D2).** **RESOLVED 2026-12-03 (owner, on
  Claude's recommendation).** A figure failure is classed, in order: `transient_exhausted`;
  `non_transient` (any other provider error, such as a 400 on this figure's input);
  `contribution_invalid` or `ring_turn_invalid`; `round_trip_cap`; `cannot_access_corpus` (a
  missing index at load, or the corpus becoming unreadable mid-turn); `tool_call_invalid` (an
  unknown tool, or arguments that do not parse or bind, checked before the handler runs);
  `tool_error` (a handler that raised). Anything else is `internal_error`: the lane re-raises it,
  the other lanes are cancelled and the run fails, naming the figure. Impossible usage figures are
  our model of the bill being wrong, so they are `internal_error` too. *Rejected:* keeping `other`
  as a figure failure (our bug would read as their missing perspective). *Offline only* (8b,
  failure_probe #2, #3, #11, #12); none of these was induced live.
- **N4 — An unresolved Oracle concept is recorded by code (D3).** **RESOLVED 2026-12-03 (owner, on
  Claude's recommendation).** §14 lets a figure continue after an Oracle failure "only if it
  explicitly records the unresolved concept and stays within what it can legitimately understand".
  As built, code records it: the turn's result carries `oracle_unresolved`, the concepts whose
  requests failed, on its event, in `baseline.json` and `ring.json`, in the Detective's report and
  in the run report. Nothing a model sees changed: the figure is still told only that the Oracle is
  unavailable. "Stays within" is measured, not enforced: a modern term from the failed concept shows
  as unbridged in reconciliation, as before. *Rejected:* a schema field and a prompt line now
  (refreezing the figure prompts mid-study for half a sentence). *Carried:* the figure's own
  declaration of the concept, to the next revision of the figure prompts (with M9's list). *Live
  (8c, `f5da`, Oracle timeout 0.01 s):* each figure's one Oracle request, all four in round 1 and
  all on "social media influencer", timed out twice and failed; the run completed, not degraded,
  with a valid Editor output and the Detective's pass; `oracle_unresolved` was
  `["social media influencer"]` for every figure, in all four places.
- **N5 — The run names its failure, and the proofs run anywhere (8a).** **RESOLVED 2026-12-03.**
  *Built at `54c8158`, no run's outcome changed:* `summary.json` schema 8 (9 after 8b) gains a
  `failure` annotation on every failed run (stage, role, figure, class, the error, and for a hard
  fail the failed figures with their classes) and `degraded_classes` beside `degraded`; the config
  snapshot gains `research` and `intervention` sections (closing M9's gap). A synthetic research
  run, built through the real `research()` path on invented `.test` pages and committed, replaces
  the local trace for every mechanism case. A case about one historical run reports SKIP when its
  trace is absent, never PASS; one shared sentinel, and a recount (`check_tally`) that fails the
  run if a SKIP is miscounted. Probes that need the corpora stop with one `REQUIRES` line and exit
  2. An AST check (`scripts/finally_guard.py`) keeps `await` and `yield` out of every `finally`,
  Phase 1's rule, until then a convention. *The design chat's check on a clean clone* (no traces,
  no corpora, no identity-terms file) found what the owner's machine could not: five mappings in
  the new failure classifier that survived mutation (Host cast invalid, `guard_tripped`, the
  Researcher's reasons, `non_transient`, the unknown path's role and figure), and
  `researcher_probe` reading the owner's real terms file. Both were fixed in 8b and re-checked
  there: each mutation is now caught by its own row. *Lesson:* every proof so far had run on one
  machine; a clean clone is a second machine for nothing, and it found what the first could not.
- **N6 — The matrix as a probe (8b).** **RESOLVED 2026-12-03.** *Built at `ec94143`:*
  `scripts/failure_probe.py`, 69 cases: 8a's 16 and a table of rows keyed to the matrix, each
  injecting one fault and asserting the whole outcome (status, the failure annotation, degraded
  classes, retries, whether the Editor ran, why the Detective was skipped, which files exist).
  Twenty named mutations, each shown failing its rows and restored by SHA-256. One survived its
  first pass, because its row checked a word the exception's own text already contained; the row
  was tightened and the mutation caught (a check narrower than the rule it enforces). The split
  Editor is not part of a deliberation (K20), so its budget row runs in an `editor_replay`.
  `--run-cap` and `--role-timeout` set run-scoped values on the trace, never global config, and are
  recorded in a `fault_injection` annotation; summary schema 9. One `host_probe` failure before 8b
  (an IndexError, no events) did not reproduce in 20 runs and cannot be diagnosed, because the
  probe's `run_one` discards the exception underneath (N8).
- **N7 — The live stage (8c).** **RESOLVED 2026-12-04.** Four runs, each once, on `ec94143`,
  questions written after 8b was frozen and Claude's predictions sealed by SHA-256 (`39b3660d…`,
  salted) before the first run. 40 of 41 predicted items held; the miss was Claude's cost model (a
  stop "most likely in round 2"; it came in round 3, a ring round costing about $0.004, not $0.007).
  Estimated spend $0.0418; a request that timed out or was refused is counted at $0, and whether it
  was billed is not visible (Trace & Instrumentation §5).

  | Run | Fault | Outcome |
  |---|---|---|
  | `20261204T102849Z-930a` | an invalid API key | failed at `host_triage`, `non_transient` (401), no retry, $0 |
  | `20261204T102908Z-8355` | `--role-timeout figure=0.01` | token-ring; three lanes retried once, two failed on retry, two cancelled; round-1 hard fail naming Marcus and Plato, both `transient_exhausted`; `baseline.json` reads `hard_fail`; $0.0017 |
  | `20261204T103011Z-f5da` | `--role-timeout oracle=0.01` | complete; four Oracle failures recorded as `oracle_unresolved` (N4); $0.0300 |
  | `20261204T103442Z-9879` | `--run-cap 0.01` | failed, `budget_exhausted` in round 3, overshoot one request (N2); $0.0101 |

  *What only live could show:* a real 401 and a real timeout landed in the classes the probes'
  hand-built exceptions predicted. A lane cancelled after its retry is not a failure: run 2 names
  two figures, not three.
- **N8 — Phase 8 closes.** **RESOLVED 2026-12-04 (owner).** *Shown:* every row of the matrix
  induced offline and asserted by a probe; twenty guards seen failing under named mutations (N6),
  the older rows resting on their own phases' mutations; four rows seen live (N7). *Not shown live:* a recovered retry, a degraded run under the current
  classes, the account-quota path, `internal_error`, and the named tool faults. *Carried to Phase
  10, before the regression set is frozen:* (1) in a token-ring, `round_trip`, `oracle_failed` and
  `budget_exhausted` events carry no round, so it must be read from neighbouring events (seen in
  8c); (2) the failure annotation copies the provider's error text verbatim, including the masked
  fragment of whatever key was sent (here, the test key): redact key patterns in
  `describe_failure`; (3) `run_report_probe`: 20 of its 24 cases rest on historical traces and
  SKIP on a fresh clone, and its case 13 depends on what ran before it; (4) `host_probe`'s
  `run_one` to print the exception it swallows. *Recommended for Phase 10, not yet decided:* the
  two items carried since Phase 7 (M9), the provider's response storage and a `conceptual` factual
  posture, since both change behaviour the regression set would measure. *Banked (owner,
  2026-12-03):* V2.1, a document upload, after Phase 11 (Build Plan).

---

## O. Phase 9 — scale toward twenty-four

Settled from 2026-12-04, in the design chat with the owner; checked against the commits on clean
clones.

- **O1 — The order of Phase 9's opening slices.** **RESOLVED 2026-12-04 (owner, on Claude's
  recommendation).** Slice S (cast steering for a roster larger than four) comes first, because
  the Host must first leave a figure out at Sun Tzu's corpus commit (the roster becomes five), not
  at 8–10. The first five-figure live run waits for Sun Tzu's Horizon: the pre-flight refuses
  every run until a built figure's Horizon compiles (K12). The rejection milestone the Build Plan
  names is written up at figure 8, when half the roster sits out of every run. The coverage slice
  (Build Plan, "Banked for later") is designed alongside Sun Tzu's corpus steps and built before
  his step 7, because he is the first figure whose tradition has no senses, and question-driven
  lineage growth would grow them from his probe alone. *Rejected:* before Sun Tzu (holds up corpus
  steps that do not depend on it); later (his Horizon built under a method about to change). The
  K16/K17 slice stays before Jung, as K16 placed it: profiles list their traditions explicitly, so
  nothing earlier needs inheritance, and Sun Tzu, the earliest Chinese figure, inherits nothing.
  Persona Dossiers wait until figures 5–8 have corpora and Horizons: the generation prompt is
  designed once, against eight figures, and Phase 9's cast-steering measurements run on the
  stand-in prompt throughout (K2's reason). *Rejected:* dossiers from figure 5.
- **O2 — Slice S: cast steering for a roster larger than four.** **RESOLVED 2026-12-04;
  committed `ef2b5d0`.** *R1:* the roster holds built figures only; a figure enters it in its
  corpus commit (K18). *R2:* `gate_not_applied` depends on availability: "host overrode the gate"
  when a weak or unassessable figure is selected while an unselected figure is rated strong or
  adequate on corpus suitability (recorded, never failed), and "roster exhausted" only when none
  is. *R3:* near misses are required whenever a roster figure is unselected. *R4:*
  `no_viable_panel` is true when fewer than `CAST_SIZE − 1` roster figures are rated strong or
  adequate, and it is a recorded prediction (J6): the run proceeds. *R4 was designed as a stop*
  (one weak figure with no alternative proceeds, two stop the run, copying the locked failure
  rule). It was revised before commit on trace evidence read offline: 29 of 39 live runs since
  2026-11-29 would have stopped. In round 1, weak-rated figures grounded 23 of their 53 turns that
  reached a status (declining in 30), against 32 of 43 adequate and 17 of 17 strong. *Lesson:*
  the stop let the Host's metadata rating pre-empt the figure's own retrieval, which J6 had
  already rejected. *Finding, for figure 8:* Darwin was rated weak in 35 of 39 runs, yet grounded in
  10 of them; the rating may track the figure's Manifest summary more than the question.
  *Evidence:* `host_probe` 46 → 52 runs (six five- and four-figure cases); mutations M1–M3 and M5
  each failed their cases, restored by hash; the cast prompt unchanged (`14bdb2b7`).
  *Correction:* `ef2b5d0`'s message says "23 of 54"; the count is 23 of 53.
- **O3 — Sun Tzu's corpus (C5).** **RESOLVED 2026-12-04 (owner).** *Text:* Lionel Giles's
  translation, from the complete 1910 transcription (#66706, Luzac & Co.), pinned; the text-only
  #17405 (a 2005 extraction from #132) is a cross-check, not pinned. *Rejected:* #17405 as the
  source (someone else's strip, unauditable); Calthrop's *Book of War* (#44024; UK-clean, but
  Giles's edition documents its errors and omissions, and the volume adds Wu Tzu). *Rights:*
  Giles (1875–1958) is in UK copyright until the end of 2028; local experiment only, on Jung's
  basis (Choir & Corpus §8); K13 named rights for Jung and Aristotle, not Sun Tzu. *Strip rule:*
  the thirteen chapters' English only. Out: the front and back matter, the Chinese text (owner:
  one English translation per work), Giles's notes, and the Chinese commentators he quotes. Kept:
  his `_italics_` and Wade–Giles spellings; any bracketed words inside the translation (none were
  found). *Transcription layout,* found by a read-only scan before the build: centred headings;
  7 Chinese lines wrapped onto a second line; 281 English paragraphs that continue a section's
  translation after notes; three of Giles's notes left unindented (E1–E3, stripped). Two passages
  of the translation are indented as if notes, and both are kept: XI §62 (E4), found by the scan,
  and XIII §25 (E5), found only by the #17405 cross-check after the first build had passed every
  assertion. All five are exact-marker exceptions. *Lesson:* the cross-check, not the
  assertions, caught a stripped sentence of the author's text; a layout rule plus counts
  derived from that same layout cannot see what the layout hides. *Counts, asserted by the
  recipe:* 13 chapters, 385 sections, 662 kept paragraphs, 10,457 words; conservation
  difference 0. *Chunking:* by chapter, `max_words` 340, 43 chunks (165–331 words); locators
  `Art of War, <ROMAN>. <title>, §a–b`. *Verified:* identical `chunks.jsonl` on two machines
  (`bc6c67f2…`); the #17405 cross-check's remaining differences are that copy's own slips,
  US spellings, and Giles's glosses it folds into the text (none adds or changes a word of ours);
  token gate max 416 of 512. *Recorded gap, for his profile (step 7):* K15 sets a Horizon at
  the year of death and covers an uncertain year, but not a missing one; Sun Tzu has none, and his
  text may be later than the man (it likens energy to drawing a crossbow, ch. V).
- **O4 — Shakespeare's corpus (C6).** **RESOLVED 2026-12-04 (owner).** *Texts:* ten plays and the
  Sonnets in Gutenberg's modern-spelling 1500 series (Hamlet, Macbeth, Othello, King Lear, Julius
  Caesar, Richard III, Henry V, Measure for Measure, Romeo and Juliet, The Tempest; #1041), the
  source edition unstated. *Rejected:* the First Folio series (its print spelling stacks a
  transcription problem on the archaic forms K13 chose him for, so a retrieval miss could not be
  traced to either). *Strip rule (owner):* stage directions out, as largely the editors' and not
  speech, including words quoted inside them (nine blocks, among them "We split, we split!"),
  since keeping those would need a speaker the edition does not give; passages of disputed
  authorship (Macbeth's Hecate scenes; parts of Measure for Measure) kept unmarked; the Sonnets
  kept, read as a poet's voice. *Built in two stages,* a register first and then the build (the
  Plato precedent), because the texts are irregular. Speaker labels come in six forms, five lack
  a full stop, and stage directions appear both bracketed and bare. *Finding:* speeches resume
  after a stage direction without a repeated label (323 cases), so a rule that stripped every
  unlabelled paragraph would have stripped dialogue. Stage directions are therefore found by a
  closed list of opening words plus 45 one-off entries, each read; everything else continues the
  speech it resumes. *Attribution:* only printed labels credit a speaker. The five `CHORUS.`
  lines and "ARIEL'S SONG." are kept as labels; the song in Measure for Measure IV.1, printed
  with no label (its singer named only in a stripped direction), is kept with no speaker.
  *Counts:* 11 works, 368 units (scenes, choruses, sonnets), 9,185 paragraphs, 258,357 words;
  conservation difference 0 per work; 1,455 chunks at `max_words` 280 (11–280 words); 35
  sentence splits, all at sentence ends. *The token gate set the ceiling:* at 300, two chunks ran
  over 512 tokens (Henry V IV.4, 526; Othello IV.1, 515), because archaic forms, speaker labels
  and the French scenes run up to 2.38 tokens per word. A sweep from 290 to 240 found 280 the
  largest value with nothing over 512. Its maximum, 484, is Henry V III.4 (the French lesson, 203
  words), which no ceiling above 203 changes. Claude's 480-token threshold met a case it hadn't
  foreseen and was dropped: the gate checks 512 on every build against a pinned tokenizer, so a
  fixed chunk's count cannot drift. *Known conflict, for later figures:* below 270 words the end
  check refused a cut after the pronoun "I.", which the initials rule reads as an initial; any
  first-person verse corpus will meet it. *Verified:* identical outputs on two machines
  (`chunks.jsonl` `9c59380d…`); token gate max 484 of 512; no second text to compare
  against (Gutenberg's other editions differ too much in spelling and wording), so the checks
  were the register, read in full by the design chat, and the rebuilt text's equality with the
  settled register's.
- **O5 — The rulebook record for figures 5 and 6 (K13).** **RECORDED 2026-12-04.** *Needed the
  owner:* Sun Tzu, the translation (Giles over Calthrop) and stripping the Chinese text;
  Shakespeare, the edition, the play list, stripping stage directions, keeping disputed passages,
  and keeping the Sonnets. The five Shakespeare decisions took two short exchanges, each
  recommendation accepted. *Settled by a rule:* edition apparatus out (notes, sidenotes,
  commentators, cast lists, contents), by provenance; layout defects as exact-marker exceptions,
  kept or stripped by provenance (Sun Tzu E1–E5); words without a printed speaker stripped
  ("when in doubt, strip", owner) unless printed as text, which is kept with no speaker; only
  printed labels attribute; rights on Jung's basis (Choir & Corpus §8). *Settled by the design
  chat as mechanics:* units, locators, `max_words` (set by the token gate: Shakespeare's by a
  sweep), cross-checks. *What
  made each figure slow:* layout, not judgement. Sun Tzu's notes were marked only by an
  indentation the transcriber added; Shakespeare's speech and stage directions had no reliable
  marker. Both needed a read-only scan before the recipe, and a second text (where one exists)
  after the build.
- **O6 — Who grows the tree.** **RESOLVED 2026-12-05 (owner, on Claude's recommendation).**
  Only a class-stratified probe (O7) adds new lineages. It runs once in the coverage slice, and
  again only when the check (O11) shows the tree is thin. A figure's step 8 adds senses for its
  traditions to existing lineages and nothing more (New Figure). Its step-12 probe stays as a
  measurement; its gaps go to the lineages README as "recorded, not seeded" and feed the next
  class round. *Rejected:* the per-figure probe as a second way to grow the tree (the tree would
  depend on build order: Sun Tzu's three random questions would decide his tradition's
  lineages); dropping the per-figure probe (the only per-figure trend line). *Cost accepted:* a
  gap a figure meets waits for the next class round.
- **O7 — The class probe's prompt.** **RESOLVED 2026-12-05 (owner, on Claude's recommendation).**
  The frozen probe prompt word for word, plus one clause, `, concerning "{label}"`. The label is
  copied verbatim from the Library of Congress's own outline page and quoted. The quotes were
  added at stage A, because labels such as "PHILOSOPHY. PSYCHOLOGY. RELIGION" break the sentence.
  Three questions per class; 19 classes (A dropped; E and F share one title, used once).
  Write-once files in `horizons/probe_questions/classes/`. *Rejected:* a specialist prompt
  ("questions an expert in X would ask"), which grows the tree toward field jargon. *Cost
  accepted:* some classes drift, and labels echo in the questions (V's "naval science"); both are
  recorded, never tuned. *Live (`adb3b69`):* 19 + 114 calls, about $0.079; AI appeared in the
  questions of 9 of 19 classes, unprompted.
- **O8 — Extraction with no figure.** **RESOLVED 2026-12-05 (owner, on Claude's recommendation).**
  One extraction pass per answer at a fixed 500 BCE, earlier than every horizon among the 24, so
  the class round never depends on which figures are built. Terms are classified against the
  whole tree, in any tradition. *Rejected:* one extraction per figure's horizon (about 8x the
  calls; ties the round to the roster); a late cut such as 1900 (misses the senses early figures
  need). *Cost accepted:* a long, noisy list. Round 1 gave 750 terms (21 mapped, 74 near, 655
  unmapped); 10 carried BCE dates despite the cutoff.
- **O9 — Triage: which terms earn a lineage.** **RESOLVED 2026-12-05 (owner, on Claude's
  recommendation).** Three sorts, each recorded:
  - near terms become senses or terms on the matched lineage when the match is real;
  - non-concepts are dropped (named events, places, peoples, products, ordinary words,
    concepts before 500 BCE);
  - the rest are grouped into lineage-sized concepts. A concept wins a lineage if it is its
    class's most frequent or appears under two or more questions.

  Grouping is judgement, done by Claude and checked blind. *Rejected:* Claude's judgement of
  importance; a flat cap per class. *Round 1 (`dee7282`):* Claude 37 winners, the blind verifier
  101. The verifier's grain was finer: 594 of 655 rows land in the same category, and 86 of its
  101 winners fall inside Claude's groups. The cautious rule (O12) took the coarser grain.
  `genetics` (DNA ancestry and gene editing, which the verifier kept apart) was not seeded.
  36 new lineages; an independent fact-check of their 150 senses led to 39 corrections. *Lesson:*
  a counting rule is only as mechanical as the grouping beneath it; grain is an instrument
  setting.
- **O10 — Empty cells, and the compile guard.** **RESOLVED 2026-12-05 (owner, on Claude's
  recommendation).** Each lineage has a `researched` list: the traditions whose senses in that
  lineage were looked for. A cell is a sense, researched and empty (a true "unreached"), or not
  researched. `compile_horizon` refuses a figure with any unresearched cell, naming each, so
  step 8 is finished when compile passes. *Why:* the compiler read "not researched" as
  "unreached", so the Oracle could draw a false boundary (Sun Tzu's tradition had senses in one
  lineage) that the Detective never sees. *Rejected:* inferring "researched" from any listed
  sense; recording absence on each sense. *Built (`4968f3c`, `dee7282`):* the guard sits on
  compile's write path only; `horizon.build`, `--check` and the pre-flight are unchanged (K12).
  M9 shown failing, restored by hash. *Backfill:* 36 cells of the 19 older lineages researched
  for the four profiled figures' traditions; 13 new senses. A blind verifier agreed on 22 of 36
  cells; its disputes all leaned "new", and the cautious rule kept "empty". The disputes are in
  the lineages README. *For K16:* whether "researched" in a parent tradition counts for an
  inheriting one.
- **O11 — The retrospective check.** **RESOLVED 2026-12-05 (owner, on Claude's recommendation).**
  - Past live Oracle lookups recorded `unmapped` are replayed through the grown tree, with no
    calls, by `choir/oracle.py`'s own lookup (`scripts/oracle_replay.py --replay`).
  - They are held out from growth.
  - Claude seals a prediction first.
  - Only live runs count: the census found 153 live runs among 22,374 trace directories (Claude
    Code's count; the `run_report.liveness()` rule).
  - No threshold for "thin" yet; it is set at eight figures, against the first live runs.

  *Rejected:* seeding from past lookups (empties the test). *Result (`dee7282`):* of 62 past
  unmapped (figure, concept) lookups, **1 now maps** (television, as beyond). Three matches on
  "digital surveillance" came through the stem "digit" alone and went with the gate fix.
  Claude's sealed prediction was 0.35 (SHA-256 `d467798c…`). *Finding:*
  - the misses are everyday life (CPI inflation, real wages, tuition fees, hybrid working, sleep,
    television, pensions);
  - the class round, asked for a panel's questions, came back civic, so stratifying by LC class
    evened out subjects, not registers;
  - figures phrase concepts freely, often as whole sentences, and the stem index matches only
    exact stems.

  An unmapped lookup gets no verdict, so the Detective is blind where the general model leaks
  most easily. Banked (Build Plan): concept normalisation as a model step, and a class round by
  register.
- **O12 — The review model.** **RESOLVED 2026-12-05 (owner).**
  - *Owner's input:* his time goes on the construct and the concepts, not on judging entries;
    Claude's judgement is good enough for entries; token cost is no object.
  - *So:* Claude decides entries (groupings, lineages, senses, cells). One blind verifier checks
    every batch, shown neither Claude's reasoning nor its labels: not for capability, but because
    an author can't see his own blind spots.
  - *Disagreement:* settled by rule, in the cautious direction (K15, O3), the option that gives
    the figure less (don't seed; the narrower reach; the later date where evidence is weak), and
    recorded as disputed.
  - *Guards firing and unforeseen cases:* fixed by rule and recorded.
  - *To the owner:* only a fork that would amend a Decision, and one debrief per slice, about
    concepts.

  *Rejected:* the owner as tiebreaker or reader of each new pattern's write-up (his time on
  entries); Claude alone with no verifier. *Cost accepted:* the tree is trusted through its
  checks (verifier agreement, the gate, the replay), not through the owner having seen it built.
  *Recorded:* the cautious rule favours the more conservative reader; in this slice that was
  Claude every time, a property of the rule, not a vindication. *Gate, first run:* 153 stem
  collisions and 2 dating errors (Plato's husbandry and counters were dated after his death).
  All were fixed by rule; 0 hits after. *Lesson:* unsetting `OPENAI_API_KEY` never guarded the
  offline briefs, because `load_dotenv()` refills it. No call leaked (the census shows none), but
  future offline briefs need a guard that `.env` cannot undo.

- **O13 — Sun Tzu's profile (step 7).** **RESOLVED 2026-12-05 (owner, on Claude's
  recommendation).** *The horizon of a figure with no death year (amends K15):* the date of the
  received text, the earliest date mainstream modern scholarship gives it; senses sourced on the
  text take the same date. Sun Tzu: **−400**. Modern scholarship places the thirteen chapters in
  the Warring States period (Griffith, from internal style: c. 400–320 BCE); tradition puts Sun
  Wu under King Helü of Wu (r. 514–496 BCE), and Giles (1910) dated the book to that reign.
  *Why the text's date:* step 8 dates senses on the text itself (spies, shi), and a horizon
  before that date would put his own chapters beyond him; dating the text to c. 500 BCE would
  hand its ideas to Confucius (died 479 BCE). *Rejected:* −496, Helü's death (the most cautious
  horizon alone, incoherent with the tree); −320 or later (against O12). *`lived` may be
  unrecorded:* `born` and `died` both null or both set. *The stand-in's life line is a slot,*
  `{lived}`, filled by code: "You lived from X to Y." for dated figures; for Sun Tzu, "The years
  of your life are not recorded; your writings are taken to date from about 400 BCE." The twelve
  filled prompts of the four dated figures (conditions A and B, and the ring) are byte-identical
  before and after; the template hash moves `7b515e6f…` → `51e0345b…`. *Rejected:* the
  traditional dates in the line (invented, and they contradict the horizon); "from an unrecorded
  year to an unrecorded year" (no era at all). *One Chinese tradition:* `han-chinese` renamed
  `chinese`, "Chinese world, c. 1200 BCE onward"; Sun Tzu's only tradition. Every sense carries
  its own date, so a separate pre-Han parent would change no compiled window, and would bring
  O10's inheritance question into China before K16 is built (greco-roman spans Homer to Marcus
  the same way). *Rejected:* a pre-Han parent (the handoff's lean); widening `han-chinese` by
  label only (a misleading id). *Found while building:* condition B was refused for Douglass and
  Darwin (O15).
- **O14 — The `chinese` column, through 400 BCE (step 8).** **RESOLVED 2026-12-05 (owner
  confirmed the window).** *Scope:* researched through 400 BCE only, enough for both Chinese
  figures on the roster (Sun Tzu −400; Confucius, died 479 BCE); a later Chinese figure reopens
  it. *Source rule:* a sense dated by 400 BCE rests on a source securely dated by then: oracle
  bones, Western Zhou and Spring and Autumn bronzes, the Shijing (by c. 600 BCE), the Western Zhou
  chapters of the Shangshu, the Chunqiu, the Sunzi (−400). The Zuo zhuan, Guoyu, Analects, Mozi
  and later texts count as after 400 BCE. *Method (O12):* Claude's 55 cells sealed first (salted
  SHA-256 `c3ddce72…`, verified on reveal); a blind verifier decided the same 55. For the first
  seconds after the verifier launched, the sealed file sat in its working folder; it was told to
  read only the packet, and reports reading only that (recorded, not provable). The verifier
  found 20 Chinese senses, Claude 12; agreement on sense against empty 42 of 54 cells (habit then
  open). The cautious rule kept 11 disputed cells empty and, where both found a sense, the
  narrower content and the later date: no Greek sense was extended. *The gate as evidence:* a
  read-only dry run found 70 hits on Sun Tzu's own text in 43 chunks. Where his text names a
  concept he had, it reopened a cell (shi, as Giles's "energy"; the verifier's covenants, through
  "truce") and gave his senses terms (`energy`, `price`, `money`, `spies`, `truce`). Where the
  word meant something else (troop "dispositions", "practical", "information", "vigilance", a
  "company" of soldiers, a boat's "craft", "allotments"; ordinary "inquiry", "activity",
  "distress"), the term was removed: ten terms in nine senses. Habit closed empty. *A prediction
  miss, recorded:* Claude said the four built figures lose nothing by the re-terms; Plato lost one
  breach term, `vigiles`, which postdates him (625 → 624). *Result:* 12 new Chinese senses (13
  with tea), `chinese` researched in all 55 lineages; `horizon_gate --all` 0 hits for all five
  compiled figures. Window confirmed by the owner, 2026-12-05: 11 lineages available, each
  through a Chinese sense; no habit, no counting; tea beyond. The disputes are in the lineages
  README.
- **O15 — The own-era block is gated at build time.** **RESOLVED 2026-12-05 (Claude, by rule;
  no Decision amended).** E3's guard ran only at turn time, on condition B's own-era block, which
  no run uses (K2), so a collision in curated text stayed unseen. `horizon_gate` now also builds
  each figure's block as `fill_prompt` does and fails on any breach in it. First run: Douglass and
  Darwin, "programmable" in the Analytical Engine's label (stem of `programmer`, a later sense's
  term); Sun Tzu, "kinsmen" in the enfeoffment summary Claude wrote in step 8 (a term of the
  Greek `nation.people`). Both reworded, each candidate tested by code before it was written; the
  check was seen firing on both before the fixes, and under mutation for the label. The report of
  the summary fix was not read in the design chat; its result is in `d3d34a4`. The label fix
  moved the two condition-B pins of Douglass and Darwin (the one label line), re-pinned. *Rejected:* letting the guard skip
  stems found in a figure's own available senses (weakens E3, which exists because a summary
  leaked "investors"); narrowing `programmer` (blinds the Detective to a common modern word).
  *Lesson:* the design chat's own text needs the same gate as anyone's.
- **O16 — Sun Tzu's probe (step 12), a measurement.** **RECORDED 2026-12-05.** Questions
  generated blind (`horizons/probe_questions/sun_tzu.json`, `33f3d63c…`); probe
  `20261205T163025Z-58c5`; 13 calls, about $0.0065. 42 terms: mapped beyond 6, near 12, his 0,
  unmapped 24 (0.57). Claude's prediction, sealed and salted (`689816a7…`, salt
  `90ecb89af9ce345e9a2bd9f7d3a01c23`): four of five items held; the share unmapped was in range,
  but near outnumbered mapped beyond, against the prediction. No term mapped `his`, as predicted,
  though one came near through a Chinese sense (below). *Findings:* (1) everyday words
  that are terms of Greek senses unreached for him ("value", "share", "shared", "elections")
  fire on modern prose, so his live reconciliation will carry noise the four dated figures do
  not; (2) "affordable energy" came near through his own `energy` (Giles's word for shi): the
  Phase 3 `his`-lookup problem, an old word in a new sense, now on a Chinese sense; (3) the
  unmapped terms are again everyday life (career, caregiving, calendar, bus service), as in O11.
  Recorded, not seeded (lineages README).
- **O17 — Carried from Sun Tzu's Horizon.** **RECORDED 2026-12-05.** (1) `failure_probe` case
  25 ("run cap: round-1 lanes") failed once: two lanes hit the cap at once, and which becomes the
  run's failure is a race; it passed in the sweeps before and after. To Phase 10, with N8's list.
  (2) A Chinese figure with a horizon later than −400 reopens the `chinese` column (O14).
  (3) With K16, `chinese` inherits nothing.
- **O21 — Tradition inheritance, built (K16; stage 1 of the K16/K17 slice).** **RESOLVED
  2026-12-05 (owner, on Claude's recommendation).** `traditions.json` declares each tradition's
  direct parents: latin-medieval and islamic-golden-age ← greco-roman; european-early-modern ←
  latin-medieval; european-modern ← european-early-modern; global-modern ← european-modern.
  `chinese` inherits nothing, and nothing inherits `islamic-golden-age` (making Shakespeare's or
  Darwin's world carry it would open 55 unresearched cells in a tradition the tree has no senses
  for; recorded as a gap). `horizon.carried()` gives the traditions a figure's world carried: the
  profile's own, then each inherited one, once; the compiler, the window and the compile guard use
  it. **O10's question, settled:** each carried tradition's own cell must be researched; a parent's
  research never counts for a child, because a later tradition can hold its own later sense (the
  joint-stock company is european-early-modern's). Unknown parents, self-inheritance and cycles are
  rejected; compiler version 3 → 4. *The proof, amended:* K16 asked for every compiled Horizon
  byte-identical, but `traditions.json` is a hashed source, so `sources_sha256` must move; all six
  compiled files differ from the previous commit only in `compiler_version` and `sources_sha256`.
  *Shown:* four mutations (inheritance ignored; the guard checking only the profile's own
  traditions; no cycle check; no unknown-parent check) each failed the selftest as predicted, each
  restored by hash. The window test that dropped latin-medieval from Darwin's profile now checks
  both sides: his medieval senses stay available through european-early-modern, and move to
  unreached with no inheritance declared. The six profiles keep their explicit lists.
- **O22 — Coexisting kinds, built (K17; stage 2).** **RESOLVED 2026-12-05 (owner chose the grain,
  on Claude's recommendation).** *The test (owner):* a later sense supersedes an earlier one only if
  it is a later understanding of the same thing, so that a person holding both would use the later
  in place of the earlier; a different thing that came later (a new drink, a product, an
  institution built on the concept, a widened category alongside the old one) coexists. *What was
  judged:* the edge is the last available sense in list order, so it hides every earlier available
  sense; 246 items, the 194 prerequisite links and 52 pairs one figure's world could hold where
  neither sense descends from the other. *Method (O12):* Claude's verdicts sealed first (salted
  SHA-256 `9c4bf9fb…`, verified on reveal): 76 coexist; a blind verifier, shown only the items and
  the test: 198. Agreement 118 of 246 (48%); 125 of the 128 disagreements had the verifier reading
  every new institution as a different thing (assembly → parliament, the hospital, the university).
  The test's clause "an institution built on the concept" carried two readings its author did not
  see. *Grain (owner):* the dispute rule, splitting only where both said coexists; pairs never
  judged stay together. *Rejected:* the verifier's grain (219 lineages, 192 of one sense: a lineage
  stops meaning a line of development); sharpening the test and re-running (another pass, for a
  grain the rule already gives). *Built (`071764b`):* 26 lineages split, 55 → 98; `stimulant_drinks`
  retired (wine and grain liquor together; tea, coffee, caffeine and energy drink each alone);
  moved senses take their new lineage's prefix; prerequisites across a cut dropped, four re-pointed
  to the earlier sense of the same line; each split lineage keeps its source's researched
  traditions, global-modern only where the source listed it (it was never researched by column).
  *What changed:* breach terms unchanged for all six (a sense's availability does not depend on its
  lineage), so the Detective is untouched; every old edge is still an edge; edges Darwin and
  Douglass 55 → 76, Shakespeare 52 → 58, Sun Tzu 11 → 12, Marcus and Plato unchanged. Darwin
  now holds wine, coffee, the telescope, printing, the physical quantity of energy and the climate
  of a region beside his later senses. The two K17 checks were seen failing when a modern sense was
  put back after an old one. *Re-pinned, after the build's first offline run:* two probes the
  brief expected to pass failed, both K17 showing through a pin: the condition-B prompts (the block
  is one line per lineage in lineage-id order, so Marcus's and Plato's same lines reordered and
  Douglass and Darwin gained the 21 new edges; A and ring unchanged) and the reconcile fixture
  (identical but for six hits' lineage ids). Claude had not run either probe before writing the
  brief. *A cost of the rule, recorded:* lending → prohibition stayed chained
  (the verifier read it as supersedes), so with central banking in its own lineage, Darwin's and
  Douglass's interest-on-loans edge is "Usury as sin", which is wrong for them; Shakespeare's usury
  gap (O19) stands. The first candidate for a manual exception.
- **O18 — Spelled terms.** **RESOLVED 2026-12-05 (owner, on Claude's recommendation).** A sense
  may list one-word terms in `spelled_terms` (each also in `terms`). A breach entry whose terms are
  all spelled matches only where the word as written is one of its spellings, or a spelling plus
  "'s"; a capital in a spelling must match as written, and an all-lowercase spelling ignores
  case. One unspelled term behind an entry and it matches by stems alone. If the cased words
  cannot be aligned with the analysed ones (a letter whose lowercase changes length), spelled
  entries match by stems: the cautious direction. *Why:* Shakespeare's gate dry run (O19) found
  two collisions on terms the Detective most needs. Tokenising lowercases before stemming, so
  "AI" was French "ai" (Henry V); and "statistics" and "statistical" stem to `statist`, as do
  Hamlet's "statists" and the modern political "statist". *Applied:* "AI" and "AIs"
  (`machine_intelligence.thinking_machines`); "statistics", "statistical", and the added
  "statistic" and "statistically" (`statistical_evidence.statistics`). *Built:*
  `retrieval.bm25.cased_tokens` (retrieval never uses it); `Sense.spelled_terms`, validated (in
  `terms`, one word, no duplicates); an optional `spellings` on a compiled stem entry; compiled
  schema and compiler version 2 → 3. *Shown:* four mutations of the rule each failed the compile
  selftest as predicted (2, 5, 1 and 1 failures), and the first also brought back his two hits
  in the gate; each file restored by hash. `horizon_gate --selftest` section 6 pins his three
  collisions on his own chunks: the old matching finds exactly them, the committed tree none.
  *Rejected:* removing "AI" (the blind spot K4 rejected); multi-word re-terms only ("an AI", "AI
  system": a fraction of real usage); a per-figure exemption list (blinds the Detective to that
  word in that figure's real output, O15's reason); cutting the lines from the corpus (they are
  the author's text, and a gate cleared by editing the text proves nothing). *Not covered:*
  multi-word terms; reconcile's channel attribution and the coverage probe still match by stems.
- **O19 — Shakespeare's Horizon (steps 7–11).** **RESOLVED 2026-12-05 (owner, on Claude's
  recommendation; window confirmed by the owner).** *Profile:* horizon **1616**, knowledge as of
  death (K15): died 23 April 1616; baptised 26 April 1564. Traditions by the Douglass rule (what
  his world carried): `european-early-modern`, `greco-roman`, `latin-medieval`, all high; no
  exceptions. `islamic-golden-age` left out: no senses and unresearched in all 55 lineages, and
  in no profile (Darwin's and Douglass's precedent). *Step 8:* his three traditions were already
  researched in every lineage (coverage backfill), so compile found 0 unresearched cells. *Gate
  dry run* (O14), read-only, in a temporary copy: 3 hits in 1,455 chunks, none a concept he had:
  French "ai" (`ws-king_henry_v-013-002`), Macbeth's "invisible hand" (`ws-macbeth-013-002`) and
  Hamlet's "statists" (`ws-hamlet-020-002`). Spelled terms (O18) cleared two; "invisible hand"
  was re-termed to "the invisible hand", "an invisible hand" and "Smith's invisible hand". The
  dry run also fired the own-era block gate (O15): the commenda's label and summary carried
  "investor", a term of `trading_shares.modern_markets`, and he is the first figure whose block
  shows the commenda; reworded "sleeping partner", tested by code for all six figures first.
  *Compiled* (`2f69ed8`): 540 breach terms; `horizon_gate --all` 0 hits and 0 block hits for all
  six. *Window:* 52 of 55 lineages available, all through his traditions; closed: `ecology`,
  `statistical_evidence` and `accessibility_and_inclusion`. His latest senses are 1601–1612
  (poor law, joint-stock company, useful knowledge, printed news, settler plantations, the
  telescope, language academies); Montchrestien's political economy (1615) is his by date and
  tradition (K15's consequence, as Freud for Douglass). *Recorded:* his latest `interest_on_loans`
  sense is the usury prohibition, though England allowed capped interest from 1571; his text gave
  no hit, so it is a gap, not a fix. *Why only three hits:* his traditions make most of the tree
  his (540 breach terms against Sun Tzu's 711), and the archaic forms K13 chose him for ("thee",
  "doth") stem into no modern term. With six compiled Horizons, deliberation runs no longer
  refuse (K12).
- **O20 — Shakespeare's probe (step 12), a measurement.** **RECORDED 2026-12-05.** Questions
  generated blind (`horizons/probe_questions/william_shakespeare.json`, `31140f27…`; trace
  `20261205T175203Z-8830`); probe `20261205T193441Z-9745`; 13 calls in all, about $0.0062. 41
  terms: mapped beyond 5, near 13, his 0, unmapped 23 (0.56); `find_breaches` over the six
  answers, 10 hits. Claude's prediction, sealed and salted (`33dd1c95…`, salt
  `664d694ee6060c3d5f2817ea1d369e92`): three of five items held (term count, share unmapped, no
  Chinese sense). Two missed, both misreadings of the instrument: `his` would be at least 2 (the
  extractor lists only what it dates after the horizon, so `his` counts its dating errors that
  the tree catches, not the figure's coverage); and mapped beyond at least near, the miss of O16
  repeated (near is any shared stem with a mapped term, a property of the matcher, not the
  figure). *Findings:* (1) migration administration (humanitarian visas, planned relocation,
  family reunification, complementary protection) is unmapped a second time, after Douglass's
  probe; (2) "productivity" and "climate change" came near, not beyond: both were kept out as
  terms for stem collisions in Darwin's text (the coverage slice), and a one-word term kept out
  that way can now return as a spelled term (O18) — banked, not done; (3) the extractor dated
  "harassment" and "unproductive" just after 1616, ordinary words its dating cannot settle.
  Recorded, not seeded (lineages README).
- **O23 — The global-modern column, through 1961 (for Jung's step 8).** **RESOLVED 2026-12-05
  (Claude, by the review model, O12; started at the owner's request).** *Scope:* the 32 lineages
  with no global-modern sense, researched through 1961, Jung's horizon; a later figure reopens it.
  *Method (O12):* Claude's verdicts sealed first (salted SHA-256 `4d80bda4…`): 5 senses; a blind
  verifier decided the same 32 from the lineages alone: 6 (by its report it used no web search, so
  its dates are its own knowledge). Agreement 27 of 32. Disputes left empty; where both found a
  sense, the later date and the narrower content. *Added (`39dc823`):* `energy.mass_energy` (1905,
  Einstein); `just_war.charter` (1945, the UN Charter's ban on force save self-defence;
  Kellogg–Briand 1928 cited as forerunner); `automata.cybernetics` (1943, Rosenblueth, Wiener and
  Bigelow; the verifier's content, which also avoided Claude's "robots", a term
  `automation.automation` already holds at 1947). *Disputed, left empty:* attention as a
  limited-capacity filter (Broadbent 1958) and war crimes (Nuremberg 1945), Claude's; information
  theory (Shannon 1948), ethnicity as believed common descent (Weber 1922) and nuclear deterrence
  (Brodie 1946), the verifier's. 29 cells researched empty. *Shown:* a stand-in global-modern
  profile at 1961 has no unresearched cell in any tradition it carries, and a removed cell is
  caught; every built figure +9 breach terms, no edge changed; `horizon_gate --all` 0 hits and 0
  block hits over all six corpora. *Rejected:* rival schools and new kinds (behaviourism, nuclear
  submarines, instant coffee) as senses: by O22's test they are not later understandings of the
  same thing, and a figure's step 8 adds no lineage (O6).
- **O24 — Jung's corpus (C7).** **RESOLVED 2026-12-06 (owner).** *Texts:* three early English
  translations, United States public-domain editions, pinned as fetched by rsync from
  gutenberg.pglaf.org (K14): *Collected Papers on Analytical Psychology* (2nd ed. 1917, ed.
  Constance E. Long; #48225), *Psychology of the Unconscious* (1916, tr. Beatrice M. Hinkle;
  #65903), *The Theory of Psychoanalysis* (1915, tr. M. Moltzer, Edith Eder and M. D. Eder;
  #66041). Gutenberg's one other Jung title, *Psychologische Typen*, is German (out: English only).
  *Voice:* `prompt_edition` "in early English translations of your writings"; `reading_rule` "Your
  writings span 1902 to 1917, and each passage carries its date. Your views changed in those years,
  above all on the libido and on Freud's theory: where passages from different years disagree, say
  so and name the year of each. Words you quote from patients, mediums and other writers are not
  your view." *Strip rule, by provenance:* every note and note marker (translators' and Jung's
  notes are mixed and cannot be separated: the Darwin and Douglass rule); editors' and translators'
  prefaces and introductions; contents, with *Psychology of the Unconscious*'s chapter synopses;
  indexes; illustrations; series front matter; Dr Loÿ's five letters in Ch. IX (Jung's five kept as
  dated units, their headings and datelines to metadata). *By Darwin's rule (prose written as
  argument only; owner):* tables and **displayed arithmetic**: numbers or calculations set on their
  own lines apart from a prose sentence (lists, column sums, rules, one-line equations). Arithmetic
  inside a sentence stays, even when it wraps onto its own line ("146 + 6 = 152."). 22 spans, all
  in *Collected Papers* (Ch. I 2, II 14, V 6). The recipe prompt said "Chapter V's two number
  lists", the survey's count, narrower than the rule: it stopped the build twice before the
  rule replaced the count. Ch. II's bibliography (14 entries) stripped by the same rule (owner).
  *Kept:* his prefaces, Author's Note and Introduction; words he quotes; five bracketed glosses
  whose provenance cannot be shown (`[Janet]`, `[matriarchal]`, `[nocturnal journey on the sea]`,
  `[Τ]`, `[Greek: Kat' exochên]`; the Greek kept as K4 kept Plato's); the Ferrero epigraph at the
  opening of *Psychology of the Unconscious*, as the book's own motto (owner; that Jung set it was
  not confirmed against the 1912 German). *Units:* 49, dated by Douglass's rule: *Collected Papers*
  chapters from each chapter-title footnote; Ch. XIII split at its Part II, with its introduction a
  unit of its own dated 1914 (the footnote makes Part I the unaltered 1908 text; the introduction
  precedes it and looks back on it); Ch. XIV's foreword a unit of its own, signed March 1917;
  *Psychology of the Unconscious* from the German original (Part I 1911; Part II and the Author's
  Note 1912; external dates); *The Theory of Psychoanalysis* September 1912, from his Introduction.
  *Source facts recorded:* note markers `[235]`, `[443]` and `[787]` appear twice in his text and
  `[856]` sits inside note 140; all stripped, none in kept text. *Headings:* an exact inventory,
  not detection. 97 standalone headings bound chunks; 37 run-in labels ("_Remarks._--…") open their
  paragraphs and bind nothing, so a witness's dream in Ch. IV stays with his remarks on it. *Attach
  rule:* the kit's splitter takes any paragraph break before any sentence break, so 22 chunks at
  first held only a heading, a signature, an ornament or an epigraph; each is now joined to its
  paragraph by whitespace only, and a guard refuses a chunk made of nothing else. *Counts:* 325,864
  words; conservation difference 0 per source; 1,784 chunks at `max_words` 280 (5–280 words, median
  182); 364 sentence splits, 0 semicolon. *The token gate set the ceiling:* at 340, nine chunks,
  all in *Psychology of the Unconscious*, ran over 512 tokens (max 728), from Latin, Greek and
  German quotation at up to 2.7 tokens per word; at 290 one still ran over; 280 is the largest
  value with none over, max 502. One ceiling for his three works (owner, on Claude's
  recommendation): chunk size stays even within the figure, so neither retrieval path favours a
  book by size. *Rejected:* a ceiling per work (new code in a recipe from an outside builder); a
  token-aware splitter (the recipe is the standard library and the kit). `chunks.jsonl` `673ad09c…`
  identical on two machines. One cut after "I." refused, a Roman numeral in `tp-08`; no pronoun
  (O4). *The build:* ChatGPT reported instead of building, then refused without explanation; the
  owner moved the recipe to another model, with the same prompt and an addendum. Claude did not
  write it (the verifier is not the builder) and verified each stage by re-running it on the pinned
  bytes, byte-identical each time, and by checking strips, units and headings against the raw text;
  every guard was shown firing by mutation. *Roster:* built in C7 (`e6cace9`, K18); `host_probe
  --offline` and `choir_probe --offline` gave the same totals before and after (52 and 52), and
  neither exercises Jung. Rights: Choir & Corpus §8.
- **O25 — Jung's Horizon (steps 7–11).** **RESOLVED 2026-12-06 (owner, on Claude's recommendation;
  window confirmed by the owner).** *Profile:* horizon **1961**, knowledge as of death (K15): died
  6 June 1961 at Küsnacht; born 26 July 1875 at Kesswil. Tradition `global-modern` alone (high), by
  the Douglass rule; by inheritance (K16) it carries the European chain. Not `chinese`: he read
  Chinese texts in translation, but a tradition is what his world carried. No exceptions. Oracle
  epoch "An educated person in Switzerland around 1961." *Recorded trait:* his words end in 1917,
  44 years before his horizon. *Milieu:* the first draft read as a career record (owner's catch);
  the milieu justifies traditions, not identity (C5), so it now names what formed him (a Reformed
  pastor's household, the spiritualist reading of his student years, Bleuler and Janet, Freud, then
  mythology, Gnosticism and alchemy), each line from a source. *Step 8:* the column was already
  researched through 1961 (O23); compile found 0 unresearched cells. *Gate dry run* (O14),
  read-only, on his 1,455 chunks at 340 words: 31 hits and 2 block hits. "psychiatry" (18),
  "psychiatric" (8) and "mental health" (2), all terms of `mental_disorder.diagnostic` (DSM-III,
  1980), his own profession's words; "notification" (2), `telephone.smartphone`; "employment
  rights" (1), the stems of "employed rightly". In his own-era block,
  `algorithmic_decisions.risk_score`'s summary ("a person's data", against privacy's "personal
  data") and `underwater_robots.uncrewed`'s label (against `automation.autonomous`'s "uncrewed").
  *Fixed by K4's rule* (did the concept exist for him? then the term does not name its later sense:
  re-term or drop it; never a profile exception or an allowance list): "psychiatry", "psychiatric",
  "mental health" and "mental illness" dropped from the 1980 sense (the last gave no hit, but is as
  old); "notification" re-termed "push notification"; "employment rights" re-termed "statutory
  employment rights"; "uncrewed" dropped from `automation.autonomous` (its six other terms stay);
  the risk-score summary reworded "computed from records about a person". *Shown:* every other
  figure loses the same seven breach terms and gains two, each a superset of a dropped term's
  stems, so it can hit only where the dropped term did; no edge changed for any figure; Jung's gate
  0 hits and 0 block hits on his 1,784 chunks; `horizon_gate --all` 0 and 0 for all seven; Marcus's
  reconcile fixture re-pinned, its outputs byte-identical. *Compiled:* 153 breach terms. *Window:*
  84 of 98 lineages have an edge. Closed: 13 whose first sense postdates 1961 (among them
  `internet`, `email`, `climate_policy`), and `war_by_calculation`, whose one sense is Chinese. His
  latest edges include the stored-program computer (1948), machine learning (1959),
  psychopharmacology (1955) and decolonisation (1960). *Recorded misfit (owner):* his
  `talking_cures` edge is cognitive and behavioural therapy (1955), not psychoanalysis. Condition B
  tells a figure "what your own world understood" by its edges, so it would hand Jung behavioural
  therapy as his world's talking cure. The schools coexist; neither superseded the other: K17's
  pattern, unseen until a figure lived past 1955. `habit.reinforcement` (Skinner, 1938) has the
  same shape, less clearly. *Not fixed here:* a split adds a lineage, which a figure's step 8 does
  not (O6); banked with the pass before the first eight-figure live runs (Build Plan), and Jung
  runs no live turn before then.
- **O26 — Jung's probe (step 12), a measurement.** **RECORDED 2026-12-06.** Questions generated
  blind (`horizons/probe_questions/carl_jung.json`, `392c45cd…`, committed `56241eb`; trace
  `20261206T201156Z-e10f`): a career that supports well-being, duties to people whose lives
  climate change disrupts, and staying connected when daily life runs through screens. Probe
  `20261206T201207Z-40bc`; 13 calls in all, about $0.0058. 34 terms: mapped beyond 2
  ("multitasking", `multitasking.multitasking`; "scrolling", `telephone.smartphone`), near 13, his
  1, unmapped 18 (0.53); `find_breaches` over the six answers, 6 hits, all in the two answers to
  the screens question. Claude's prediction, sealed and salted (`34ea92f9…`, salt
  `ffce249069a846ba77838be49731f331`): four of five items held; the share unmapped missed
  narrowly (0.53, against at least 0.55). *Findings:* (1) a horizon at 1961 did not raise the
  share unmapped (0.53, against Sun Tzu's 0.57 and Shakespeare's 0.56): the gap is everyday
  digital life (voice notes, group chats, online and offline life), thin in the tree whatever
  the horizon; (2) displacement in plain words ("displaced people", "relocation") came back
  unmapped, though the tree holds `internal_displacement` (1998) and `environmental_displacement`
  (1985): their terms do not cover the plain phrasing; the same family was unmapped in Douglass's
  and Shakespeare's probes (O20); (3) the one `his` term is an extractor dating error the tree
  catches: it dated "greenhouse-gas emissions" after 1961, and the tree holds the concept as
  `global_warming.anthropogenic` (1906); (4) the extractor returns clauses as terms ("those most
  responsible and most able to act"), O11's point again. Recorded, not seeded (lineages README).
- **O27 — Aristotle's corpus (C8).** **RESOLVED 2026-12-07 (owner, on Claude's recommendations).**
  *Texts:* four United States public-domain English translations, pinned as fetched by rsync from
  gutenberg.pglaf.org (K14), CRLF bytes: *Nicomachean Ethics* (#8438, tr. D. P. Chase; Everyman 547,
  1911, introduction J. A. Smith); *Politics* (#6762, tr. William Ellis, 1776; Everyman 1912,
  introduction A. D. Lindsay), the only English *Politics* on Gutenberg and the oldest translation
  in any corpus; *Poetics* (#6763, tr. Ingram Bywater; Clarendon 1920, preface Gilbert Murray);
  *History of Animals* (#59058, tr. Richard Cresswell; Bell 1887, translator's preface 1862), Books
  I–IX. The Ethics file names no translator: the 1911 title page and a library catalogue record name
  Chase, cited as such in the Manifest. Bywater was chosen over S. H. Butcher (#1974), whose file
  carries the transcriber's Greek inline as `{alpha beta}`; #1974 was fetched and surveyed, then
  dropped from `fetch.sh`, because the kit selftest requires `fetch.sh`'s numbers to equal the
  Manifest's. *Voice:* `prompt_edition` "in older English translations of your treatises";
  `reading_rule` "Your writings are treatises that come down to us as lecture texts, edited after
  you. You often set out the opinions of others before your own, to examine them: a view you report
  is not your view unless you endorse it. Much of what you say of animals rests on report rather
  than your own observation; say which, where the text shows it. Reason from where an argument
  settles, and say when a reading is interpretive." *Strip rule, by provenance:* introductions and
  prefaces (Smith, Lindsay, Murray, Cresswell); contents and analytical tables; bibliographies;
  indexes; transcriber's notes and corrections; the Ethics notes and their 228 inline markers; all
  228 *History of Animals* footnotes and markers (modern taxonomic identifications: apparatus, and a
  leakage source); Schneider's appendix; an illustration; every standalone heading, to metadata
  (Ethics 127, Politics 111, Poetics 26, *History of Animals* 198), the Poetics' chapter numbers
  included; run-in labels stay. *History of Animals* Book X stripped: the edition heads it
  "erroneously ascribed to Aristotle" (owner; Plato's doubtful-dialogue precedent). *Two Ethics
  "appendices":* the first, between Books VI and VII, is Chase's selection from *Posterior
  Analytics* I.i–ii, stripped (owner); the second, headed "Book VII. Chapters 12 to 15. (Bekker.)",
  is Aristotle's own first discussion of pleasure, which Chase relabelled: its two heading lines
  stripped, the text kept at the end of Book VII, locator "Ethics, Book VII, Chapters 12–15
  (Bekker)" (owner). Also kept, verbatim: a parenthesis that runs across a paragraph (Aristotle
  quoting Rhadamanthys) and the editor's square brackets around Bekker 1134a17–23. *Locators, not
  text:* the Politics' 161 Bekker markers (159 bare, one "[Bekker 1252a]", one OCR "[I259b]" read as
  1259b) and 962 *History of Animals* section numbers are stripped and carried as locator metadata
  (Plato's Stephanus precedent). Ellis's "[***tr.: text is unintelligible here***]" (Politics V.12)
  is stripped as an edition note; the gap is recorded and nothing reconstructed. *Units:* 28, by
  book; none dated (the Plato, Sun Tzu and Marcus precedent). *PENDING, all source-as-printed or
  locator-only* (Manifest caveats): Ethics note [4] with no anchor and markers [23], [54], [13], [6]
  with no note; *History of Animals* IX.36 printed sections 1, 3, 3, 4, 5 and IX.37 1, 2, 8, 4, 5,
  6, recorded as printed; Politics "be-These" and "each. other" and the Poetics' stray asterisk in
  "*te homadon*", kept as printed. *Headings:* the first recipe prompt both sent standalone headings
  to metadata and carried Jung's attach rule (O24); it contradicted itself, and the owner settled
  it: every standalone heading to metadata, no attach rule. *The survey missed a marker system:* it
  counts balanced brackets, and the Bekker markers balance, so they surfaced only during stage 1
  (New Figure). *Counts:* 310,371 words; conservation difference 0 per source; 1,449 chunks at
  `max_words` 320 (5–320 words, median 215); token gate on the owner's machine, max 469 of 512
  tokens (median 264, p90 362), none over. Three Politics chunks are a quotation alone (5, 8 and 13
  words): the kit splitter's paragraph preference (open), accepted, not merged. *The build:* the
  outside builder wrote the recipe from one design-chat prompt and three amendments made at stage-1
  stops, among them the second Ethics appendix, the Bekker markers and the heading policy. The
  design chat verified both stages by re-running them on a clean clone with its own pinned copies of
  the raw texts: `strip_ledger.json`, `strip_report.json` and `chunks.jsonl` (`d96aeeff…`)
  byte-identical; kit selftest 54 checks pass with `fetch.sh` present. *Roster:* `aristotle`,
  "Judgement", built in C8 (`94b9948`, K18); `host_probe --offline` and `choir_probe --offline` 52
  and 52. Rights: Choir & Corpus §8.
- **O28 — Aristotle's Horizon (steps 7–11).** **RESOLVED 2026-12-07 (owner, on Claude's
  recommendation; window confirmed by the owner).** *Profile:* horizon **−322**, knowledge as of
  death (K15): died at Chalcis on Euboea in 322 BCE, the year after he left Athens on Alexander's
  death; born 384 BCE at Stagira. Tradition `greco-roman` alone (high); not `chinese`: no contact.
  No exceptions. Oracle epoch "An educated person of the Greek world in the late fourth century
  BCE." *Milieu:* the standard life (Stagira; Plato's Academy to 347; Assos and Lesbos with
  Theophrastus; Alexander's tutor from 343; the Lyceum from 335), with his father Nicomachus as
  physician to Amyntas III from Diogenes Laertius. *Step 8:* `greco-roman` was already researched in
  all 98 lineages; compile found 0 unresearched cells. *Gate dry run* (O14), read-only, on his 1,449
  chunks: 4 hits on three terms and 0 block hits, all in Ellis's Politics. *Fixed by K4's rule:*
  "quantity of money" dropped from `rising_prices.quantity_theory` (1568; Ellis's plain English, not
  the theory); "night watch" dropped from `fire_and_watch.vigiles` (6 CE; Spartan night-watch duty,
  not the Roman vigiles); "sedative" spelled in `drugs_for_the_mind.galenic` (Ellis's "sedate",
  O18). Each shown: "sedative", "money supply" and "fire brigade" still breach; "sedate", "quantity
  of money" and "night-watch" do not. *Shown, by the compiled files before and after:* breach terms
  fall only where a sense lies beyond the figure: Plato and Sun Tzu lose two, Marcus one ("quantity
  of money"; the vigiles are his), Douglass, Darwin, Shakespeare and Jung none; no edge changed for
  any figure. (The Horizon commit's message says every other figure loses two; the compiled files
  show the counts above.) `horizon_gate --all` 0 hits and 0 block hits for all eight; Marcus's
  reconcile fixture re-pinned; `pack_cite_probe` 14 of 14. *Compiled* (`5e3ae7b`): 629 breach terms.
  *Window:* 42 of 98 lineages have an edge, all `greco-roman`; his latest edges are the diving bell
  (−330) and the mixed constitution and the private household (−350). Closed: 56, of which ten hold
  a `greco-roman` sense later than −322 (among them Stoic attention, −300; the shrine of the Muses,
  −290; Roman public works, −312; the vigiles, 6 CE) and the rest none. *Recorded misfits (owner):*
  `just_war` has no `greco-roman` sense (its first is Augustine's, c. 400, `latin-medieval`), though
  Politics I calls a war of acquisition naturally just and Cicero names the just war;
  `infrastructure.public_works` is dated by Roman works (the Via Appia and Aqua Appia, 312 BCE), so
  "aqueduct" is a breach term for Plato and Aristotle, though Greek aqueducts are older (Eupalinos's
  tunnel on Samos, sixth century BCE). Banked with the tree pass before the first eight-figure live
  runs (Build Plan); Aristotle runs no live turn before then. *Usury, no gap:* his condemnation is
  in the corpus and maps to his own sense, `interest_on_loans.lending` (−423), which carries "usury"
  as a term.
- **O29 — Aristotle's probe (step 12), a measurement; the question generator repeats.** **RECORDED
  2026-12-07.** Questions generated blind (`horizons/probe_questions/aristotle.json`, `f452cbda…`,
  committed `5bb01b5`; trace `20261207T144349Z-d5c5`): a meaningful career without work consuming
  life; what wealthy countries owe people displaced by climate change; rebuilding trust when people
  disagree on basic facts. Probe `20261207T144401Z-3fb0`; 13 calls in all, about $0.0076. 59 terms:
  mapped beyond 2 ("greenhouse-gas emissions", "refugee status"), near 18, his 0, unmapped 39
  (0.66); `find_breaches` over the six answers, 6 hits, all in the two answers to the climate
  question. Claude's prediction, sealed and salted (`bdc7870d…`, salt
  `ff50202854e668fb16c6395d0da35138`): three of five items held (near at least mapped beyond; his at
  most 1; 13 calls under $0.01); two missed: terms 35–50 (59) and share unmapped 0.45–0.65 (0.66,
  narrowly). *Findings:* (1) the term count follows the answers' vocabulary, not the horizon: the
  climate question alone gave 32 of the 59; (2) migration administration is unmapped for a third
  figure, after Douglass's and Shakespeare's probes (O20): terms such as "humanitarian visas",
  "resettlement", "temporary protection", "family unity" and "relocation"; the strongest candidate
  for the second class round. Non-refoulement came back only as the extractor's concept label, for a
  term in plain words ("avoid returning people to situations where they face serious harm"), so the
  tree's "non-refoulement" had nothing to match: the case for concept normalisation (Build Plan);
  (3) modern terms come near through his own old words ("worth", "shares", "asylum", "interest",
  "climate"), each a term of a sense available to him: O16's `his`-lookup problem in BCE form; (4)
  **the generator repeats itself,** across every figure, not only the last two. The request is
  byte-identical for every figure (prompt `6e680e48…`; no figure, no year, no examples, by design,
  E1), so the seven generated sets are seven draws from one distribution. Checked across all seven:
  every set's first question asks how to build a meaningful life or career; climate change appears
  in all seven; and "What responsibilities do wealthy countries have toward people displaced by
  climate change?" is verbatim in three (Douglass, Shakespeare, Aristotle). Successive probes
  therefore re-measure the same few gaps (finding 2 is partly this), and the per-figure probes
  behave more like a fixed question set than a sample. Blind removes imprinting; it does not supply
  diversity. Nothing changed; a fix is banked (owner, 2026-12-07; Build Plan). Recorded, not seeded
  (lineages README).

- **O30 — The senses map.** **BUILT 2026-12-07** (`7bcf6dc`; heading fix `e658cc4`). A generated,
  read-only view of the lineage tree at `docs/senses/`, served by GitHub Pages from `main` `/docs`
  (live 2026-12-07; the owner confirmed it renders): every lineage as a row against time, each
  sense a dot coloured by tradition, and a figure's horizon (edge, beyond, unreached) drawn on
  choice. `scripts/senses_map.py` writes `docs/senses/data.json` from `horizons/` only,
  deterministically; `--check` names a stale input or a generator change; `--selftest` checks
  structure, never counts, and (case g, from `e658cc4`) that the page's heading and description
  carry no hard-coded count: the heading is filled from the data at load. Mutations M1–M3 and (g)
  each shown failing, restored by hash. Every tree commit since has regenerated `data.json`
  (`e658cc4`, `301c3e6`, `8876274`, `4714773`). *Cost noted:* Pages serves all of `/docs`, the pack
  included; revisit if the repo goes private.
- **O31 — Concept normalisation, first design: not adopted.** **RECORDED 2026-12-07** (stage 1
  `fc8c648`, stage 2 `910a324`). *Design (owner):* an offline annotation tool; bge-small
  shortlists 8 senses; Luna (`normaliser`) chooses one or none under a strict schema, candidates
  sorted by id with no scores; code places the choice; the model never sees figure or date.
  *Test:* 120 held-out items (the Sun Tzu, Shakespeare, Jung and Aristotle probes and the unmapped
  Oracle lookups; class round 1 and the earlier probes excluded because they grew the tree),
  seeded from the prompt's hash, stratified by stem status. Key: Claude sealed (`d010fb14…`), a
  blind verifier (`62c3c461…`), 118 of 120 agreed; the owner settled both disputes toward a sense;
  final key `fb15ca9a…`, 20 senses and 100 none. Pass rule: precision ≥ 0.9 and none rate ≥ 0.9.
  *Result:* shortlist recall 20 of 20; never a wrong sense where the key had one. Low effort:
  precision 0.354 (17/48), none rate 0.690 (69/100). Medium, one variable: 0.450 (18/40), 0.780
  (78/100). Fails both. Every miss is over-matching: of low's 31, 8 parts mapped to climate policy,
  12 a part or instance mapped to its whole, 3 a cause to its effect, 7 the same topic, 1 clear and
  2 marginal cases of a strict key. The near stratum (a shared stem) picked 21 at both efforts.
  Config back at low; the 120 became a development set. *Lesson:* given a menu of plausible
  senses, the model matches by relation, not identity; a rule it can state is not a rule it applies.
- **O32 — The tree pass's misfits (B1).** **RESOLVED 2026-12-07** (`e658cc4`; Claude by O12,
  sealed `85702153…`, blind verifier; windows confirmed by the owner). `talking_cures`: cognitive
  therapy split into `cognitive_therapy` (a coexisting school; O25), no prerequisite across the
  cut; `talking_cures` researched in `global-modern`, empty. `habit.reinforcement` dated 1957
  (Ferster and Skinner; Claude supersedes, verifier coexists, so it stays chained by O22).
  `just_war`: a greco-roman sense `just_war.roman` (Cicero, De officiis I.34–38, −44) carries "just
  war"; Augustine's sense chained after it; Aristotle's "naturally just" war judged a narrower
  content, so his misfit stays. `infrastructure.public_works`: c. −530 (Herodotus III.60),
  "Aqueducts and harbours", roads dropped. Breach terms: Plato 630→628, Aristotle 629→627, Marcus
  608→607; edges gained by Plato, Aristotle, Marcus and Jung; `horizon_gate --all` 0 and 0.
  *Caught by Claude Code, missed by the brief:* a Horizon change moves `choir_probe`'s
  filled-prompt pins as well as the pack-cite fixture (Marcus B and Plato B re-pinned).
- **O33 — Spelled-term recovery (B2).** **RESOLVED 2026-12-07** (`301c3e6`). Eleven spelled terms
  (O18) for five senses: nationalism; sustainability; intersectionality; digitization,
  digitisation; six tranquilliser spellings. Gains only, no edge changes: the ancient figures and
  Shakespeare +11, Darwin and Douglass +10, Jung +2; gate 0 and 0. *Shown:* without the spellings,
  Marcus's "tranquillity" gives 18 gate hits (a mutation in a temporary copy through the gate's
  `compiled=` override). *Left out:* the same word in an older sense (productivity, emissions,
  efficiency, inflation, elasticity, reinforcement); imperialism (a concept Darwin had).
- **O34 — The second class round, by register.** **RESOLVED 2026-12-07 (owner, on Claude's
  recommendation).** Strata: GOV.UK's 16 browse categories and COICOP 2018's household divisions
  01–13, verbatim from the pages (`a119a22`; page hashes recorded). Round 1's prompt unchanged,
  three questions per stratum; one held out per stratum for a bank by a split fixed before
  generation (seed from the strata file and the prompt; 14/4/11 hold out q1/q2/q3). The bank never
  grows the tree: it was the redesigned normaliser's test set (O35), and is to give step 12's
  draws for figures not yet built, the fix for the generator's repetition (O29; a plan, from the
  ninth figure). Questions generated (`6b3a6f1`, run `20261207T174859Z-6641`). *Bug, recorded:*
  the run body counted calls against round 1's cap, so the first coverage run stopped at 114 of
  174 (none of its content read); fixed with case (9), re-run in full. *Claude's brief tested the
  plan's cap, not the run's.* *Coverage* (`875793e`, run `20261207T201811Z-663d`, 174 calls,
  $0.123): grow, 58 questions, 869 extracted terms (52 mapped, 168 near, 649 unmapped); bank, 29
  questions, 432 (28, 81, 323). *Triage of the grow set (O9):* Claude grouped first and sealed
  (`f76531a7…`); a blind verifier grouped the same 869 rows (`ffd1e2b1…`); same bucket kind (drop,
  existing lineage, new concept) for 644. Settled by rule (a winner seeded only when both readers
  have it; the coarser grain where groups nest): 31 new lineages, 3 new senses in existing
  lineages, 4 near matches as terms. Not seeded, disputed: Claude only, sport, mortgages,
  household technology, social services as its own lineage, online news; verifier only, 20
  groups, among them consumer protection, media literacy, taxation, logistics and legal aid.
  Migration administration, unmapped in three figures' probes (O20, O29), is now
  `migration_control` (O36).
- **O35 — Concept normalisation, redesign: frozen, then tested once.** **RECORDED 2026-12-07**
  (`7449582`). Chooser unchanged at medium; a confirmer (`normaliser_confirm`, prompt
  `8e3967ee…`) sees the item and the one chosen sense alone and answers yes or no; only yes is
  accepted. Frozen before its test data existed; test on the bank only; one run; reported beside
  the rule: the chooser's own measures and placement agreement over every compiled figure.
  **Result** (run `20261207T211440Z-d664`, 160 calls, $0.0188; from the run's report as the owner
  pasted it: the trace is gitignored and no results file was committed): **passes.** Bank sample
  of 120 (seed from both prompts; key: Claude sealed `0d548591…`, blind verifier `f0fc48e9…`, 116
  of 120 agreed, the owner settled all four disputes toward a sense; final key `ade9b0d1…`, 22
  senses, 98 none). Accepted picks: precision 1.000 (11/11), none rate 1.000 (98/98). Beside the
  rule: the chooser alone 0.525 (21/40) and 0.806 (79/98); shortlist recall 22/22; lineage
  agreement 11/11; placement agreement 0.500 (88/176, every rejected true match disagreeing under
  all eight figures). The confirmer said no to all 19 of the chooser's over-matches and to 10 of
  its 21 right picks: recall 11 of 22. *Findings:* the menu was the cause of stage 2's
  over-matching (shown, no longer inferred); a single-candidate check with a cautious instruction
  trades recall for precision. *Adopted* by the frozen rule as an offline annotation tool (a named
  sense is trusted, none is uninformative); not in live runs. n = 11 accepted picks: the precision
  is a modest-confidence estimate. *Owner as reference:* settled all six disputes across both keys
  toward a sense.
- **O36 — Class round 2's lineages: researched, verified, committed.** **RESOLVED 2026-12-08**
  (`8876274`; method O12; record in the lineages README). Each of the 31 lineages researched in
  the six traditions the built figures carry (chinese to 400 BCE on secure sources; global-modern
  fully to 1961, later where the rows show the modern concept). Claude's research sealed (salted
  `5f6d0952…`, matched on reveal); one blind verifier (the settled groups and their rows, the tree,
  the rules; not Claude's files). Agreement on sense against empty: 159 of 186 cells (74 both
  empty, 85 both a sense); the 27 one-sided cells (verifier 24, Claude 3) left empty. Where both
  found a sense: the later date, the narrower content, the lower confidence, terms the overlap
  (the islamic-golden-age column's precedent, O37). 103 senses kept; new senses
  `internet.platforms` (1995), `accessibility_and_inclusion.independent_living` (1972),
  `energy_supply.clean_efficient` (1975); near terms on four senses ("public transport" at 1825:
  the concept is Darwin's and Douglass's). *The gate, a read-only dry run over all eight corpora*
  (with O37's terms): 44 hits on six terms, every one an older meaning ("repairability" 37 across
  six figures, as "repair to"); fixed by spelling ("repairability", "homelessness", "policing";
  "wellness" and "volunteering" earlier, from the own-era block check run locally) or by dropping
  ("council housing" and "council houses", "public housing", "child-care", "community
  organisations"). Each fix shown load-bearing by mutation in a temporary copy through
  `compiled=` (twelve checks). *Window:* no edge moved or lost; edges gained Plato 12, Aristotle
  15, Marcus 20, Sun Tzu 2, Shakespeare 21, Darwin 27, Douglass 28, Jung 29; breach terms grow for
  all eight, none lost; `horizon_gate --all` 0 and 0. The four condition-B filled-prompt pins and
  Marcus's pack-cite fixture re-pinned. *Rule outcomes recorded:* `migration_control.immigration_law`
  (1882) reaches Darwin, who died that April (whole-year dates); `occupational_safety` took
  Ramazzini (1700) over Agricola (1556), so Shakespeare has no early-modern edge there.
- **O37 — The islamic-golden-age column.** **RESOLVED 2026-12-08** (`4714773`). *Level 1:* every
  lineage (130) researched in `islamic-golden-age` (inherits greco-roman). The 99 older lineages
  by O12 on 2026-12-07 (Claude sealed `6fed1397…`, one blind verifier given only the lineage files
  and the traditions; 93 of 99 agreed on sense against empty; 6 one-sided left empty): nine new
  senses (mudaraba, frequency analysis, mazalim, bimaristan, isnad, riba, jihad, tas'ir, tajassus)
  and `computing.algorism` extended (953). The 31 of O36, in the same blind pass as their other
  traditions: `drug_control.intoxicant_ban` (846), `mental_health_care.bimaristan_wards` (1184);
  three one-sided cells left empty. No built figure carries the tradition: no edge moves, twelve
  breach terms for each figure, none lost, no gate hit. *Level 2, decided (owner, 2026-12-07, on
  Claude's recommendation):* no `latin-medieval ← islamic-golden-age` in `traditions.json`.
  Whole-tradition inheritance would move 18 edges across Shakespeare, Darwin, Douglass and Jung, at
  least 13 to senses they never held (riba, tas'ir, jihad, mazalim, isnad). Real transmissions are
  carried sense by sense as latin-medieval entries dated by their Latin reception (the algorism
  pattern); today that changes nothing (algorism 1202 and the commenda 1073 are latin-medieval
  already). *Rejected:* whole-tradition inheritance (O22's coexisting-kinds problem one level up,
  across traditions).
- **O38 — Three faults in our code, found by the first eight-figure runs.** **RESOLVED
  2026-12-08**, each fixed before the runs went on, offline first and proven by mutation. (1)
  *A missing translator* (`df0a8f5`): Jung's and Aristotle's Manifests (C7, C8) keep a translator
  per work, and the cast call's roster input and a figure's `list_my_works` read
  `translation_edition.translator`. Five interactive runs (`20261208T101341Z-f1bd` to
  `20261208T101828Z-5e86`) failed with `KeyError('translator')` after the Host's scoring, each
  having made only the Host's first two calls. The field was added from each Manifest's own
  entries; `--check` now reads every built Manifest through both functions; `host_probe` gained a
  built-manifest check, shown failing in both directions. (2) *An abbreviated id* (`7c725ac`): in
  `20261208T110655Z-7666` the cast call assessed `william_shakespeare`, then selected
  `shakespeare`; code refused it (H4) and the run failed. Every figure id in the cast schema is now
  an enum of the roster's ids, built per call (`cast_text_format`); code's check stays. L11's
  finding again: an id convention carried by context alone slips. *Rejected:* mapping the name back
  (repair). (3) *A descriptive author field* (`9c92ce2`): in `20261208T120254Z-9fed` the Oracle's
  name stems for Sun Tzu came from every word of "Sun Tzu (Sunzi), to whom the text is
  attributed", so the guard on the composed Oracle input raised on "is", "the" and "to"; Marcus and
  Douglass failed in round 1 and the ring hard-failed. Name stems now come from the author field's
  capitalised words and the figure id; the other seven figures' are unchanged (`choir_probe` L3,
  whose mutation reproduces the live failure). Not yet seen live with Sun Tzu cast. *Lesson, the
  third time:* each passed the offline readiness stage, because `--check` loaded every corpus but
  read none of these paths, and Claude's pre-flight filled all 24 prompts but never built the cast
  input. A check narrower than the path it guards. *A run our code killed* before it produced an
  answer, with no prompt changed by the fix, is run again on the fixed code; the failed traces
  stay as the record (owner, on Claude's recommendation). *Also recorded:* the first interactive
  run of question 1 (`20261208T101015Z-f013`) ended `clarification_unresolved`: a partial answer
  to the clarify drew a second (K8), K6's "ask again unless the answer leaves the question as open"
  read strictly; one sample. Each of the three failures was recorded as class `other`, stage
  `unknown`: a crash in our own code before the lanes does not name itself (to Phase 10).
- **O39 — The first eight-figure live runs (Phase 9 step 4).** **RECORDED 2026-12-08.** Six
  questions from a fresh Gemini chat with no project context, sealed by the owner (`a3ed9532…`,
  committed `4252ffd`), each run once by Claude Code with `--scripted-answers` (K8) at `7c725ac`:
  `20261208T115209Z-46ed`, `…115722Z-36cf`, `…120254Z-9fed` (failed, O38 (3)), `…120412Z-5b38`,
  `…120936Z-1057`, `…121527Z-9c31`, $0.219; question 3 again at `9c92ce2`, `20261208T124300Z-4ca9`,
  $0.043. Claude's predictions sealed before any question existed (`c9a1d832…`, salt
  `5cfc144b7aca9dd0df9b43ac0eee1ac3`): 8 of 11 held; missed: `no_viable_panel` at least once (0),
  fewer than 12 Oracle lookups (15), no failed run (one). *Routing and the stop:* every run
  token-ring; every completed ring ran to the round cap (L10, L16); no clarify was asked under
  scripted answers. *The cast (the rejection milestone):* half the roster sat out of every run.
  Across the six cast records, Aristotle was rated strong on corpus suitability 6 of 6 and cast 6
  times; Darwin rated weak 6 of 6 and never cast; Marcus cast 5, Jung 4, Shakespeare and Douglass 3,
  Plato 2, Sun Tzu 1. No figure rated weak was cast (`would_reject` empty throughout),
  `no_viable_panel` never fired, the gate was never overridden. On question 3 Sun Tzu was rated
  adequate in one run and weak in the other. The ratings looked tied to the Manifest more than to
  the question (O2's suspicion), which led to O40. *The tree is thin (O11's rule, fixed before the
  runs):* of the 15 Oracle lookups that reached the Horizon lookup across the six runs, 13 were
  unmapped (0.87 against 0.50); with 4ca9 counted for question 3 instead of 9fed, 13 of 19 (0.68).
  The misses are everyday life again: dementia, care facilities, housing affordability, wearable
  trackers, genetic testing, a polarised society. 13 of 28 requests were refused `not_a_concept`,
  the figure sending the question itself (K22). By O6 a thin verdict calls a class round: the third,
  by figure domain, is the planned one (Build Plan). *The Detective:* hard findings
  "caregiving"/"caregivers" (36cf, Marcus and Shakespeare), "mental health care" (1057, Douglass),
  "technology"/"technologies" (9c31, Aristotle and Shakespeare) and "AI-assisted" (4ca9, Douglass,
  carried by Aristotle); 3 soft findings (46ed, 36cf). Read so far: "AI-assisted" only. Douglass
  wrote it in round 2, in his extrapolation, after an Oracle bridge for "AI" (the 1950 sense); the
  tree files "AI-assisted" under the 2020 sense, so term matching saw no bridge. A compound of a
  bridged term with plain English, and a term filed in the wrong sense (the phrase predates large
  language models): a false positive, to the next tree pass. Groundedness 0.38 to 0.91 over the five
  completed batch runs. Every cast call's `figure_id_enum` held the eight ids.
- **O40 — Cast steering: corpus suitability judged with a search (J6 amended).** **RESOLVED
  2026-12-08 (owner, on Claude's recommendation; `72ca1eb`).** Before the cast call, code runs one
  hybrid search per built figure for the canonical question (the figures' own retrieval, on the
  embedding model's owner thread, no model call), records it as `cast_corpus_search`, and shows
  the cast call each figure's top 3 passages, locator and 200-character preview, beside its
  Manifest summary. The cast prompt (`2562d255…`) judges corpus suitability from both and warns
  that a search returns passages for any question and that three are a sample. `--check` runs the
  real search over every corpus. The figures still choose their own searches (locked). *Rejected:*
  dropping corpus suitability from the decision and letting figures decline (J10; it throws away a
  signal and buys declines); rotating figures across runs for breadth (state between runs, out of
  scope); richer hand-written Manifest summaries (the writer's wording becomes the selector).
  *Evidence, a replay:* `scripts/cast_replay.py` ran the cast call on the six questions of O39 in
  two arms (the prompt at `9c92ce2` without passages; the current one with them), two samples each
  (`20261208T134248Z-2361`, 24 calls, $0.035, all valid). These questions had been seen: an
  observation, not evidence (J8). Claude's predictions sealed before the call (`9aa5a0dd…`, salt
  `701ff98ff81e85a62d38a8a9b3c04537`): 5 of 7 held. Missed: Darwin never cast without passages (he
  was, once), and passages adding variance (the opposite: the two samples gave identical rows for
  4 of 6 questions with passages, 1 of 6 without). With passages Darwin went from weak to strong
  and cast on the inheritance question, his reason citing *Descent* chapter V's passages on
  bequeathed property and primogeniture, not the embryology passage also returned; adequate on the
  dementia question, on the moral sense; Aristotle strong 7 of 12 against 11 of 12; Jung weak where
  his passages were clinical. *The limit, recorded:* on the inheritance question Shakespeare went
  from strong (citing *King Lear*, whose king divides his estate among his children in his
  lifetime) to weak, because the search returned a sonnet and missed *Lear*, whose words are not
  the question's; the prompt's "a sample" did not hold the Host back. A rating grounded in a search
  is as good as one search. Nothing changed for it on one instance; if it recurs, the levers are
  more passages or a second query, not a return to the Manifest. The live test is on fresh held-out
  questions written after this freeze.
- **O41 — The cast search, live (O40's test).** **RECORDED 2026-12-08.** Eight questions from a
  fresh Gemini chat with no project context, told to avoid the themes already run, sealed by the
  owner (`96d928f7…`), each run once by Claude Code with `--scripted-answers` at `4616b76`:
  `20261208T140741Z-5da6`, `…141625Z-26d3`, `…142312Z-5f99`, `…143032Z-1332`, `…143900Z-d2a4`,
  `…144700Z-81fd`, `…145420Z-70d0`, `…150050Z-a90f`; all complete, all token-ring, $0.320. Claude's
  predictions sealed before the questions existed (`285f0446…`, salt
  `a43c69b5c4d0ebcab50140c01de113ad`): 10 of 11 held; missed: Aristotle cast in at most 6 of 8 (he
  was cast in 8, rated strong 5 times and adequate 3, never weak). *The cast moved with the
  question:* Darwin was cast 3 times, rated strong each time on the passages returned (marriage,
  partner choice, children's welfare), against never in O39's six runs; 7 of the 8 figures were cast
  at least once; Sun Tzu was rated weak in all 8, none of the questions bearing on strategy or
  conflict, so his name-stem fix (O38) is still unseen live. *The rating predicted round 1:* figures
  rated strong grounded 19 of 19 round-1 turns, adequate 12 of 13 (one decline, Douglass on the
  hospitality question), against O2's baseline under the Manifest-only rating (adequate 32 of 43,
  strong 17 of 17, weak 23 of 53). No weak-rated figure was cast, so whether "weak" predicts a
  decline is still not measured. Every cast search covered all eight figures with three passages.
  *The limit, again (O40):* on the marriage question Plato was rated weak because his three passages
  did not bear on it, though the reason itself names his dialogue on love; a rating grounded in one
  search is as good as that search. *The scripted clarify answer was used once* (run 2, a request
  for the asker's finances): the Host proceeded with the general case, as designed (K8). *The
  Detective:* one hard finding, "volunteering" (Jung, run 4, `voluntary_associations`), not yet read
  against the tree; three soft findings in run 5, Aristotle, Darwin and Shakespeare each calling the
  marriage dilemma "modern", which the question never said. A figure inferring that its asker lives
  after it may or may not be a leak; carried to the Detective's next revision with M9's list.
- **O42 — The concept normaliser on the live misses; the live slice dropped.** **RESOLVED
  2026-12-08 (owner).** `scripts/normalise_misses.py` (`3a8a6a1`) runs O35's frozen chooser and
  confirmer over the (figure, concept) pairs the Oracle recorded unmapped in given runs; annotation
  only, nothing enters a run. Run once on O39's runs (`20261208T155432Z-ba11`, 15 calls, $0.002): 0
  of 13 mapped; the chooser picked a sense twice and the confirmer rejected both. The run's final
  event failed (a list where the event takes a dictionary), fixed in the same commit; the per-item
  results were complete in the trace and were not re-run. *Finding:* O39's thin tree is missing
  senses, not missing matches; Claude's earlier reading, a matching problem, was wrong, and the
  recommendation built on it (an everyday-life stratum) was withdrawn. *Dropped (owner):* a slice
  putting the normaliser into live runs. The tree grows by class rounds (O6).
- **O43 — Class round 3, by figure domain.** **RESOLVED 2026-12-08 (owner, on Claude's
  recommendation; the Build Plan's plan of the same day).** *Strata* (`e1bb98a`, rebuilt
  `b6b8f0a`): the Library of Congress subject headings in Project Gutenberg's catalogue record of
  every eBook a built figure's corpus is pinned to (29 records, from the rsync host, each SHA-256
  kept), three per figure by a seeded hash, plus "Science fiction" (sh85118629). *Amended by the
  owner after the first build, before any question:* bare names and form or genre headings dropped,
  each listed with its reason; chronological subdivisions stripped; a heading holding a date
  dropped. 24 strata. *Recorded:* "Political science" was selected for both Plato and Aristotle
  (the rule dedupes within a figure, not across); the stage A selftest caught it, the owner went
  on, and Aristotle's set was set aside from triage, the cautious direction. *Questions:* one blind
  builder call per stratum (`20261208T164852Z-e107`, 24 calls), the split fixed before generation
  (O34). *Coverage* (`20261208T165008Z-0c18`, 144 calls, $0.093): grow, 48 questions, 528
  extracted terms (43 mapped, 123 near, 362 unmapped); bank, 24 questions, 221 (8, 54, 159), not
  read. Unmapped share 69% (362/528), against 75% (649/869) in the register round's grow set
  (O34): different questions, so a comparison of shares, not a measurement of the gap; the tree
  is thin where the roster stands as well as in everyday life. *Triage* (O9, O12): 46 questions,
  485 rows. Claude grouped first and sealed (salted `a49b20f8…`); a blind verifier grouped the
  same rows (`0b327c2e…`); same bucket kind for 304 of 485. *Rule amended (owner, 2026-12-08):* a
  group both readers have inside an existing lineage settles as a new sense there (the finer
  grain); where one reader made a lineage and the other a sense in an existing lineage, the sense.
  *Seeded:* 9 lineages (abolition and civil rights, prejudice and discrimination, evolution,
  genetics, endocrinology, gender, aesthetics, rhetoric, science fiction) and 6 senses (personal
  boundaries, psychological resilience, recommender systems, conservation biology, light and noise
  pollution, online safety and content moderation). *Not seeded, disputed:* Claude only, Islam
  (seeded in O44), psychological defence mechanisms, misinformation, arms control; verifier only,
  ten groups, among them social movements, authenticity, child development and the idea of
  progress, and four new senses; meaningful human control over weapons, placed by the two readers
  in different lineages. Record: `claude/round3-triage.md` in the design project.
- **O44 — The religion addendum to round 3.** **RESOLVED 2026-12-08 (owner).** Asked because Paul
  is on the roster and a user may ask about Christianity. *Strata* (`8820bfb`): six, the topic
  labels Pew Research Center's "How the Global Religious Landscape Changed From 2010 to 2020" (2025)
  gives the groups it names (Buddhism, Christianity, Hinduism, Islam, Judaism, Religiously
  Unaffiliated), the source's SHA-256 kept; the front-matter parser failed on the live file's
  quoted keys and was fixed, with a quoted-key case shown failing by mutation. *Questions*
  (`20261208T174703Z-fb4a`, 6 calls); *coverage* (`20261208T174731Z-7c03`, 36 calls, $0.024): grow,
  12 questions, 101 extracted (14 mapped, 8 near, 79 unmapped); bank, 6 questions, 57 (1, 10, 46),
  not read. *Clarification (owner):* a religion, or the name of its adherents, is a concept, not a
  named people; places and persons are still dropped. *Triage:* Claude sealed (`7ee6052a…`); a blind
  verifier, told the clarification, grouped the same rows (`f932ec2b…`); same bucket kind for 81 of
  101. *Seeded:* 7 lineages, Buddhism, Hinduism, Christianity, Islam, secularism, religious
  pluralism, LGBTQ rights, and the sense `public_opinion_and_media` public sphere. The verifier's
  one group, "religious traditions", cannot stand as one lineage: religions coexist, and a lineage
  is a chain of supersession (K17, O22), so each religion both readers named is its own lineage.
  Antisemitism and Islamophobia join round 3's prejudice and discrimination. Judaism has no lineage:
  it is older than the probe's 500 BCE extraction line; its later concept here is antisemitism.
  *Not seeded, disputed:* reflective journaling (verifier only); four groups of one question each.
- **O45 — Round 3's lineages: researched, verified, committed.** **RESOLVED 2026-12-08** (`8e5b335`;
  owner, on Claude's recommendations; record in the lineages README). 16 lineages (O43's 9, O44's 7)
  and 8 senses (O43's 6, the public sphere, and the imagined
  `machine_intelligence.mechanical_consciousness`, Butler, *Erewhon* 1872); "AI-assisted" leaves the
  2020 sense (O39), "volunteering" leaves the 1970 sense (O41's finding: an older word, "voluntary
  sector" kept). Every new lineage researched in all seven traditions. *Method (O12, O36's rule):*
  Claude's research sealed (salted `fb756257…`); one blind verifier, given the concept list and
  the fields only; its date checks came mostly from its own knowledge, its searches returning links
  without page text. Matched senses take the later date, the lower confidence and the overlap of
  terms; senses and cells one reader alone proposed are left out. *Protocol extension (owner,
  2026-12-08):* the overlap dropped 79 terms, mostly by phrasing: Claude's packet asked for
  multi-word terms, so names such as Christian, Islam and Buddhist had no partner, and the
  Christianity and Islam senses were left with no terms at all. A second blind reviewer judged each
  dropped term against its sense's label and summary alone; Claude's answers sealed first (salted
  `779918c8…`); agreement 62 of 79. A term returns only if both said yes: 52 returned; 27 stay out,
  among them Christ, Jesus, Gospel, apostle(s), nirvana, karma, yoga, evolutionary and "struggle
  for existence". *The rule from here:* when the overlap rule drops terms by phrasing, this pass
  may restore them, on both-yes only. *Collisions:* the own-era block check found "gendered" (stems
  to "gender"; Jung), "racism" and "racist" (Darwin, Douglass, through the label "Scientific
  racism") and "Islamism" (stems to "Islam"; Darwin, Douglass, Shakespeare), the last arising only
  after the overlap had removed "Islam", which cancelled its stem: dropped. Dropped on reading,
  before any gate: "time travel" (*As You Like It*), "Civil Rights Act" (the Acts of 1866 and 1875,
  which Douglass addressed), "equal opportunities", bare ethos, pathos and logos, "set
  boundaries". The corpus gate on the owner's machine: 6 hits, "genetics" in Darwin three times
  ("genetic"), "Protestant(s)" in Plato's *Meno* ("protest"), "sense of beauty" in Plato ("sense of
  the beautiful") and *Othello*; "genetics" and "Protestant(s)" spelled (O18), "sense of beauty"
  dropped; then 0 hits and 0 block hits. *Rule outcomes, accepted by the owner:* mimesis dated −335
  (the verifier's, the *Poetics*) over −375 (Claude's, *Republic* X), so Plato (−348) lacks the
  sense, the rule's cautious answer rather than history; Darwin's and Douglass's
  `machine_intelligence` edge moves from the analytical engine to the imagined sense, because the
  block shows one edge per lineage (an `imagined` flag banked). *Window:* edges gained Plato 3,
  Aristotle 4, Marcus 7, Sun Tzu 0, Shakespeare 10, Darwin 16, Douglass 16, Jung 16; one moved (the
  above); none lost; breach terms grow for all eight. 130 → 146 lineages. *Re-pinned:* the four
  condition-B pins (lines added Marcus 7, Plato 3, Douglass and Darwin 17 with one removed),
  Marcus's pack-cite fixture, and `horizon_gate`'s old-label case, which now reads Darwin's edge
  sense from his compiled Horizon. Each guard seen failing by mutation and restored by hash. *A
  mutation lesson:* a change to a shared lineage makes every figure's Horizon stale, so a
  mutation recompiling one figure stops L1 at the first stale figure before it compares any
  prompt; L1's comparison was proven only with all eight recompiled.
- **O46 — Figure 9 is John Stuart Mill, the pilot of a per-figure build runbook.** **RESOLVED
  2026-12-08 (owner, on Claude's recommendation).** *A plan, not a result.* Figures 9–24 are each
  built by one batch process per figure, which stops only for what needs the owner: the edition
  and its rights, keep-or-strip decisions about words, and the window (the Build Plan's principle
  that each figure supplies only its true delta). Mill is built first, to make that process; the
  rest follow it.
- **O47 — One tradition convention for every profile; the senses map shows inheritance.**
  **RESOLVED 2026-12-08 (owner: "as long as we're consistent"); built 2026-12-09.** A profile
  names its root tradition, plus only the traditions its inheritance chain (K16) does not
  carry, such as `chinese` or `islamic-golden-age`. Darwin, Douglass and Shakespeare, written
  before K16, listed inherited traditions explicitly; each is trimmed to its root, and the
  dropped entries' reasons move into the root's basis, Darwin's and Douglass's latin-medieval
  reasons keeping their medium confidence in words. *Shown:* their compiled Horizons differ
  from the previous commit in `sources_sha256` only; the other five are byte-identical.
  Compile's Darwin window case, whose filter the trim made empty, now checks the real
  profile names its root alone. The senses map gains `ti`, each figure's inherited traditions
  from `horizon.carried`, drawn as rings beside the filled dots of its own. *Mutations:* M1,
  `inherits` removed in a temporary copy and the trimmed Darwin compiled there: differs from the
  previous commit in `lineages`, `breach_terms`, `breach_stems` and `available_stems` as well
  as `sources_sha256` (breach terms 694 → 983; 97 of 146 lineages changed), so the identity
  rests on inheritance; M2, `latin-medieval` restored to Darwin's real profile: compile's
  selftest fails "Darwin's profile lists european-modern alone (O47)" (with two further
  failures: the no-inheritance case, since the direct entry keeps the senses available, and
  the currency case, Darwin's compiled file stale); M3, `ti` empty for every figure: senses
  map selftest (h) fails, naming Shakespeare, Darwin, Douglass and Jung; M4, the table's `ti`
  swatches dropped from the page: (i) fails, "table reads f.ti" missing; M5, one character of
  Shakespeare's basis changed: `senses_map --check` STALE, `sources_sha256` differs. Each
  restored by hash. Selftest (i) is a text check on the page, not a rendering check.
- **O48 — The runbook skeleton for steps 9–12.** **RESOLVED 2026-12-09 (owner, the Mill parallel
  plan; design chat's recommendation).** `scripts/runbook.py <figure_id> build` runs New Figure's
  steps 9–10 in a fixed order and stops at the first failure, naming it: the guard sourced; the
  figure built (`load_roster`'s rule) with a profile, else step 6 or 7; compile every built figure
  with a profile, in roster order; `--check` all current; the senses map regenerated, `--check`
  and `--selftest`; `horizon_gate --all`, hits printed and left to the design chat (O14, O18);
  `choir_probe` and `pack_cite_probe` offline, a failure naming O32; then each compiled file
  against `HEAD` and the figure's lineages, edges and breach terms. Each step is the existing
  script as a subprocess. `window` checks the guard and currency, writes the window to
  `corpora/<id>/data/window.txt` and stops for the owner; `probe` prints step 12's plan (13 calls
  at most, run unguarded on the owner's go; the question source open, O29) and calls nothing,
  refusing if the questions file exists (E1) or a key is set. It never fixes, re-pins or commits.
  *Compile-all* over detecting a shared change; *rejected:* a git-diff detector, a check that
  could itself be wrong, to save a compile that is deterministic and cheap. *Shown:* on the real
  tree, `aristotle build` every item ok, all eight compiled files unchanged against `HEAD`, the
  working tree unchanged; `aristotle probe` refuses naming E1. The selftest, each case on a
  temporary copy of the working tree (`.venv` and `traces/` left out, but for the one trace
  `pack_cite_probe` reads): (a) `aristotle build` every item ok, tracked files byte-identical
  after; (b) a term added to a shared lineage: with the test-only `RUNBOOK_COMPILE_ONLY` item 4
  stops naming the other figures stale, with compile-all it passes; (c) a profile's basis changed
  under the test-only `RUNBOOK_SKIP_MAP`: item 5 stops, `--check` STALE; (d) `OPENAI_BASE_URL`
  unset: item 1 stops; (e) a figure not built: item 2 stops naming step 6; (f) `probe` with a
  questions file: refuses naming E1. *Mutations:* M1, compile-all compiling only the named
  figure: (b)'s compile-all case fails, item 4 STALE (and (c), which stops at item 4 before
  item 5); M2, item 5's `--check` removed: (c) fails, item 5 ok; M3, item 1 always passing: (d)
  fails, the build runs on; M4, `probe`'s refusal skipped: (f) fails, the plan printed; M5,
  item 3 reporting ok without compiling: (b) fails in both its cases, and (c); (a) passes, its
  copy already current. Each restored by hash. *Not yet shown:* a run on a new figure (Mill is
  the first).
- **O49 — Figure 9, John Stuart Mill: corpus, profile and Horizon.** **RESOLVED 2026-12-09
  (owner and design chat; built by Claude Code).** *Texts:* six works in Mill's own English,
  from Project Gutenberg (34901, 11224, 27083, 5669, 10378, 38138): *On Liberty* (1859, the
  Walter Scott edition with a 1901 introduction), *Utilitarianism* (1861; seventh edition,
  1879), *The Subjection of Women* (1869), *Considerations on Representative Government* (1861),
  the *Autobiography* (1873) and *Chapters on Socialism* (1879); W. L. Courtney's introduction
  and Helen Taylor's preliminary notice excluded as theirs. *Strip list,* as the Manifest
  records it: 203 spans in fourteen classes (note markers and bodies 46 each, chapter headings
  45, edition marks 22, envelope 12, front matter 11, and smaller classes), with authorised
  exact exceptions for one legacy footer, two note-heading aliases and four terminal headings;
  printed unit headings stripped as `chapter_heading` (the owner's authorisation). The rejection
  of the *Logic*, the strip list's precedents, the heading revision and the profile's
  verification (a sealed plant caught) were design-chat work, not observed in this build.
  *Corpus:* 46 units, 1360 chunks, words min/median/p90/max 26/222/312/340; token gate
  33/270/375/452 model tokens, none over 512. *Both machines:* `chunks.jsonl` `5f4ce695…`, the
  six clean texts (`30384f8b…`, `a69788d7…`, `0e0bec66…`, `d40269c2…`, `7c1aca76…`,
  `cbf2fa96…`), `strip_report.json` `e40f74e0…` and `chunk_report.json` `9a12164d…` matched
  ChatGPT's report byte for byte. `corpus_kit.selftest` covers his `fetch.sh` against his
  Manifest (six numbers). *Profile:* horizon 1873 (death, K15), `european-modern` alone (O47);
  step 8 empty, every lineage already researched in `european-modern`, as compile's guard showed.
  *The "mill" stem:* Mill's name gives the identity stems john, mill and stuart; two sense texts
  carried "mill" (`automation.water_mill`, `trading_shares.mill_shares`), sent to the Oracle
  unredacted, so every Oracle request in a cast with Mill would have failed the identity guard,
  as Sun Tzu's author field did in O39's run `9fed`. Both reworded to "watermill" (labels and
  summaries only). *Term fixes* from the design chat's gate dry run: `the unconscious` removed
  from `talking_cures.psychoanalysis`; `programmer` and `electricity` spelled (O18).
  *The runbook's new item* (a delta to O48): item 5, name stems, checks every built figure's
  identity stems against every sense label and summary, `prompts/oracle.md` and every profile's
  `oracle_epoch` (892 texts), and stops naming the figure, the stem and where it occurs;
  selftest case (g) restores the old label in a copy and sees it stop. *Build:* first pass, items
  1–7 ok, gate 0 hits and 0 block hits on all nine, then pins stopped at `choir_probe` L1
  (Marcus B). Every Horizon recompiled with content changes, each traced to the lineage edits:
  `the unconscious` left six figures' breach terms, `available_stems` moved for Darwin, Douglass
  and Jung, and the reworded labels show in the four ancients' lineage records. Mill: 146
  lineages, 116 edges, 713 breach terms. *Pins moved* (O32): Marcus's condition-B filled prompt
  (`bc1e03c9…` → `f245c8ab…`, one line: the automation edge now reads "watermill"), and the
  pack-cite fixture's `horizon_sources_sha256` (`fe167b97…` → `505ad7a4…`). Second pass, items
  1–9 ok. `run_deliberation --prepare` built his vector cache; `--check` loads all nine. *A
  finding:* L3 checked its own list, `IDENTITY_STEMS`, rather than the roster, so a ninth figure
  passed unpinned; found because the brief foresaw an L3 failure that did not come. L3 now takes
  its figures from the roster and records "no pinned name stems" for a built figure missing from
  the list. *Mutations:* M1, the old `water_mill` label: the runbook stops at item 5, "stem
  'mill' in automation.water_mill label"; M2, the brief's `"planned"` is not a valid roster value
  (`RosterEntry.corpus` is `built` or `not_built`), so the first attempt failed schema validation
  before the manifest rule: the design chat's error, caught by the stop rule; with `not_built`,
  `load_roster` raises "roster says john_stuart_mill corpus is not_built, but its manifest
  exists"; M3, Mill dropped from `IDENTITY_STEMS`: L3 fails, "john_stuart_mill: no pinned name
  stems"; M4, one byte of his profile: `compile_horizon --check` and `senses_map --check` STALE
  on `sources_sha256`; M5, `electricity` unspelled in a temporary copy, all nine recompiled and
  gated through `compiled=`: Mill's "electric" hit (*On Liberty* IV) and both block hits
  ("electric", "electrical", from the electric telegraph's label and summary) return, the other
  eight still 0; M6, L3 back on `IDENTITY_STEMS`'s keys with Mill's entry removed: L3 passes on
  eight figures, the old blind spot. Each restored by hash.

  *The design record (design chat, not observed by this run):* edition chosen by the owner
  2026-12-09 from a survey of Mill's works on gutenberg.org: six works, about 315k words, by his
  roster role (liberty, harm, pluralism, utility). *Rejected:* *A System of Logic* (7th ed.
  Vol. I, #35420: about 205k words of method, off-role, and 40% of the corpus); Laughlin's 1885
  abridgment of the *Principles of Political Economy* (#30107: the editor's text is set off from
  Mill's only by type size, lost in plain text). *Three Essays on Religion*, *Dissertations and
  Discussions* and the Hamilton *Examination* are not on Gutenberg. *Strip precedents:* every
  footnote, Mill's own included (K3, K5); `[Greek: …]` glosses kept verbatim (Jung); the
  *Autobiography*'s eleven variant passages kept, their 22 bracket characters (the edition's)
  stripped; chapter headings stripped as `chapter_heading` after the first build left nine
  heading-only chunks (Douglass's precedent; the recipe prompt's strip list had omitted them).
  The recipe's outputs were rebuilt byte-identically on three machines (ChatGPT's, the design
  chat's, the owner's). *Profile:* drafted by the design chat and sealed (`86d8b97e…`) before a
  blind verifier checked 38 claims, one of them a planted error sealed with salt (`602af2fb…`);
  the plant was caught, 36 true, 1 uncertain (the Utilitarian Society's year, now "the winter of
  1822–23"), and three corrections folded in before the owner agreed the profile (`945e68da…`).
  *The "mill" stem:* found by reading `oracle.prepare` before the build: the guard checks sense
  text that redaction never touches, so with Mill in a token-ring cast Marcus's automation
  requests would have raised, as Sun Tzu's author field made run `9fed` fail (O38).

  *Window (step 11), confirmed by the owner 2026-12-09* (`window.txt` `816d0ec4…`, identical to the
  design chat's from the same sources). Recorded, not excepted: (1) `gender.artificial_nature`
  (1869), sourced to Mill's own *Subjection*, appears as an ordinary edge via european-modern: the
  window cannot show authorship; the sense's source is the record. (2) *Misfits of the date rule,
  which reads first publication, not circulation:* Mendel's laws (1866, unread until 1900; Darwin
  holds it too), Kertbeny's "homosexuality" (1869, a German pamphlet) and Beard's neurasthenia
  (1869, a Boston journal) are available to Mill though he almost certainly never met them. A
  property of the rule, not of the figure, so no exception; *banked* for a class round: a
  "circulated from" date where uptake lagged. (3) Haeckel's ecology (1866) and Huxley's
  agnosticism (1869) are plausible within his reading. (4) Dropping `the unconscious` (above)
  leaves the Detective blind to the noun before 1895: the fix's cost. *Rejected:* exceptions in
  Mill's profile (a rule's property recorded as one figure's fact, repeated for every later
  figure); re-dating senses outside a class round.
- **O50 — Step 12's questions from the figure's own domains.** **RESOLVED 2026-12-09 (owner, on
  the design chat's recommendation).** Step 12's blind generator sends the same request for every
  figure, so its sets repeat (O29). From Mill on, a figure's probe draws its questions from its
  own domains with round 3's machinery: the LCSH headings in Gutenberg's catalogue records of its
  pinned eBooks (O43's rule, unchanged), three picked by the rule's seeded hash, one blind
  builder call per heading (round 1's prompt, unchanged, three questions each), and one question
  per heading into the probe, the one the seeded split rule (`bank_number`) names; the split's
  "held out" number is, for a figure, the probe's question. So the probe keeps the earlier
  figures' shape: three questions, 12 coverage calls. *Rejected:* the generator (repeats itself,
  O29); the round 2 and round 3 banks (the only held-out test of whether class rounds
  generalise, O34); all nine questions (triples calls and cost, and breaks comparability with
  the eight earlier probes). *Code:* `domain_strata --build|--check --figure <id>` writes
  `horizons/probe_questions/figures/<id>/strata.json` once (stratum ids `FIG-<id>-1..3`, no SF
  stratum); `generate_domain_questions --set figures --figure <id>` splits and generates there,
  and `--assemble` (no calls) writes `<id>.json` once from the three stratum files and the split;
  the runbook's `probe` stage prints that plan, 3 + 12 = 15 live calls. *A latent fault Mill's
  commit left:* round 3's `domain_strata.build()` took every built figure from the roster, so with
  Mill built its `--check` reported DIFFERS (seen before the fix) and `--fetch` would have fetched
  Mill's records under round 3's name. Fixed with `ROUND3_FIGURES`, the eight ids in its
  `strata.json`'s order, used by round 3's fetch, build and check; `--check --sf` with the SF
  record round 3 used (`e2eafb83…`, found on the machine) reports identical. *A second, found on
  the way:* `generate_domain_questions` selftest case 2 required every label in a strata file to
  be unique, and had been red against committed data since `8820bfb`: round 3's "Political
  science" (Plato, Aristotle), O43's known duplicate across figures. Narrowed to what the rule
  guarantees (ids unique; labels unique within each figure's strata and within the SF stratum; no
  digits), so the selftest is green and a duplicate within one figure still fails. *Shown
  offline (Mill):* six catalogue records present; 9 LCSH headings, one dropped ("Mill, John
  Stuart, 1806-1873", a date), 7 candidates, none an undated personal name; selected
  "Philosophers -- England", "Socialism" and "Women's rights" (strata `e80ea68b…`); split
  `416f0ae7…`, banks 1, 2, 2. Selftests green: `domain_strata` (one figure's strata written once;
  round 3's build ignores a ninth built figure), `generate_domain_questions` (`--assemble` picks
  the split's numbers in stratum order, refuses an existing target and a missing stratum file),
  `runbook` (h, `probe` prints 15 calls and the three commands). *Mutations:* M1, round 3's build
  back to the roster: `--check` DIFFERS and the ninth-figure case fails; M2, question 1 from every
  stratum: the assemble case fails; M3, `--assemble` overwriting: the refusal case fails; M4, the
  SF stratum added to `--figure`: the figure case fails and `--check --figure` DIFFERS; M5, two
  strata of one figure given one label in a toy file: case 2 fails, "repeated within FIG-toy".
  Each restored by hash. *Not yet shown:* the live stage (3 + 12 calls).

  *The live stage, and what it showed (2026-12-09).* 15 calls, $0.00625: 3 to write the questions
  (`traces/20261209T173853Z-249f`), 12 for the probe (`traces/20261209T173919Z-a1e7`). The
  assembled questions, the split's picks 1, 2, 2: "How might John Locke’s ideas about personal
  identity help me decide which parts of my past should shape who I become?", "What can today’s
  societies learn from socialist movements about reducing inequality without undermining
  individual freedoms?", "What policies best protect women’s access to healthcare and bodily
  autonomy?". 43 terms: 33 unmapped, 6 near, 2 mapped beyond, 2 his; the gaps are read in
  `horizons/lineages/README.md`, "Mill's probe". *Finding:* the *Autobiography*'s "Philosophers
  -- England -- Biography" loses "Biography" as a form subdivision and leaves "Philosophers --
  England", a heading about the author, not a domain of his work; the blind generator asked about
  English philosophers by name (Mill among them), and the split chose the Locke question, which
  measured one term. *Amendment (owner, 2026-12-09, the figures set only, from figure 10 on):* a
  heading whose last subdivision, before form stripping, is "Biography" is dropped ("a biography:
  names the author, not a domain"), its text appended to the rule a figure's `strata.json` records.
  `PRE_BIOGRAPHY_AMENDMENT = ("john_stuart_mill",)` names the figures built before it, so Mill's
  strata keep the rule he was built under: `--check --figure john_stuart_mill` and round 3's
  `--check --sf` (`e2eafb83…`) both report identical. *Rejected:* re-running Mill under the
  amended rule (unexpected outcomes are reported, not re-run; the measurement was read); amending
  round 3's rule (its data is committed and pinned; the gap needs a figure's own biography).
  *A message fix:* `--set figures … --all` printed `horizons/probe_questions/<id>/…` for files it
  wrote under `figures/<id>/`; the event's `file` is now the written path. *Mutations:* M1, the
  amendment applied to Mill too: `--check --figure john_stuart_mill` DIFFERS ("Philosophers --
  England" leaves; "Liberty", "Representative government and representation" and "Women -- Social
  and moral questions" selected); M2, the amendment removed: the biography case fails; the message
  put back: case 9 fails, printing `horizons/probe_questions/toy/FIG-toy-1.json`. Each restored by
  hash.

- **O51 — Figure 10, Mary Wollstonecraft; recipes by Claude Code; a second tab verifies.**
  **RESOLVED 2026-12-09 (owner; the design chat's recommendations unless marked).** *Choice:* the
  owner's, from the roster (Choir & Corpus, 13: Inclusion). *Corpus (C10):* five lifetime works
  (*Rights of Men* 1790, 2nd ed.; *Rights of Woman* 1792, edition not stated in the file; *French
  Revolution* 1794, Vol. I, all published; *Education of Daughters* 1787; *Short Residence* 1796,
  Cassell 1889); fiction out (*Maria* is Godwin's assembly); the posthumous works rejected (Godwin's
  apparatus; half fiction, half private letters); a corpus below the chunk band accepted by the
  owner (no more lifetime argument on Gutenberg). Stripped as the edition's: the unsigned life
  sketch, "H. M."'s introduction, J. Johnson's catalogue, transcriber's notes, the producers' credit
  lines (with e-mail addresses) and seven `>From` escapes; her footnotes by the owner's standing
  rule; headings carried as titles. Kept as hers: dedications, prefaces, advertisements, the
  *Short Residence* Appendix, "DOVER." (a dateline inside Letter XXV) and her signatures. PENDING,
  characters kept: two unmatched brackets and one note body without a marker. 85 units, 1,164
  chunks at 340 words (24/229/312/340); token gate max 485 of 512. One cost seen in the sample:
  "I shall quote his pertinent remarks" now quotes nothing, the quotation having been her
  footnote. *Profile:* horizon 1797 (death, K15), `european-modern`; blind-verified, 31 claims
  with one sealed, salted plant ("married Godwin in Paris"), caught; four corrections folded in.
  *Tree:* `gender.artificial_nature` redated 1869 → 1792, sourced to *Rights of Woman* ch. II,
  Mill kept second: the 1869 date would have flagged her own argument as beyond her horizon.
  *Gate:* four hits and one block hit in her text, settled by O14/O18: "superannuation" and
  "commuter(s)" spelled; "common school" removed (an eighteenth-century phrase, not distinctive of
  the 1840 sense); the actuarial label's "statistical" reworded. Gate 0 hits on all ten. Re-pins:
  Douglass's and Darwin's B prompts (one line each, the label) and the pack-cite fixture.
  *Window:* confirmed by the owner, with recorded misfits for the next class round: five senses
  dated after something she lived through (transmutation 1809, though Erasmus Darwin's
  *Zoonomia*, 1794, was her own publisher's; emancipation 1833, though France abolished colonial
  slavery in 1794; suffrage 1848, though the 1792 Convention was elected by universal male
  suffrage; the written constitution bundled with judicial review, 1803; addiction as disease
  1804, though Rush argued it in 1784), and no women's-rights lineage. *Probe (O50):* strata
  Scandinavia -- Description and travel, Women -- Education -- Great Britain, Women -- History;
  15 calls, $0.0083 (`traces/20261209T212925Z-879e`, `…212948Z-ce88`); 73 terms: 9 mapped
  beyond, 18 near, 46 unmapped, none her own. About twenty unmapped terms are one missing
  subject (stereotypes, inequality, harassment, sexual violence, care work, domestic labour,
  bodily autonomy): the women's-rights lineage, now measured (`horizons/lineages/README.md`).
  *A gap in O43's date filter:* a period inside a middle subdivision ("France -- History --
  Revolution, 1789-1799 -- Causes") survives clause 3; not selected here; banked, in the cautious
  direction (drop a heading with a date anywhere). *Recipe builder (owner, 2026-12-09):* ChatGPT
  stopped four times at preflight under rule 0 and produced an inventory but no recipe; from
  figure 10 on, Claude Code writes the recipe on the owner's machine from one design-chat brief,
  and ChatGPT leaves the corpus pipeline. *Verification (owner):* a second Claude Code tab that
  did not build the recipe rebuilds it from clean, checks every hash and reads the recipe against
  the brief; C10's passed, identical bytes, no departures. Cross-machine agreement moves to the
  portability phase's rebuild of every corpus. *Rejected:* uploading each figure's raw texts for
  the design chat to re-run (an upload per figure, against a small risk for stdlib-only recipes).
  *Two faults of process, both ours:* the kit selftest reads every `corpora/*/fetch.sh`, so
  figure 11's half-built folder failed it for figure 10; and the brief ran the stems probe
  before the recompile, against stale Horizons. *Mutations:* M1 (a pin digit: "Manifest pins
  differ from recipe"), M2 (the "H. M." strip removed: "Whole-source complement mismatch"), M3
  (a BOOK heading strip removed: "independent chapter heading detection"), and L3 without her
  stems pin; each failed as predicted, restored by hash. Commit `f50a2a7`.

- **O52 — Figure 11, Jane Austen.** **RESOLVED 2026-12-09 (owner; the design chat's
  recommendations).** *Choice:* the owner's (Choir & Corpus, 21: Character), to test speed with
  parallel sessions. *Corpus (C11):* four novels spanning her career: *Pride and Prejudice*
  (42671, a reprint of the 1813 Egerton first edition), *Northanger Abbey* (121, the Signet text,
  spelling and punctuation modernised, the only text edition), *Emma* (158) and *Persuasion*
  (105). *Rejected:* the three lifetime novels (cleaner provenance, no late voice); the letters (a
  second-hand selection with its own apparatus and letters by others). *Reading rule (owner):*
  "Your writings are novels. Their characters speak for themselves, not for you, and your
  narrator often tells a scene in a character's own mind and words, so a sentence of narrative may
  carry that character's view rather than yours. …" — free indirect style would otherwise let a
  character's misjudgement pass as hers. *Rejected:* the narrator as Austen. *Dating:* first
  publication, the posthumous two with their writing dates in the locator (Mill's precedent).
  Stripped: title pages, plates, running heads, the Signet note, her one footnote,
  "(End of volume one.)", headings carried as titles; kept: her characters' letters, salutations
  and signatures, and six separator rows. 172 units, PENDING 0. *The token gate set the ceiling:*
  at 340 one chunk (a Miss Bates speech, 39 dashes in 314 words) ran to 513 tokens; at 330 and 320
  the same paragraph stayed whole; 310 is the largest value with none over 512 (max 451). 2,147
  chunks (2/205/279/310), above the 1,800 band (the same words in shorter chunks); recorded, the
  owner not objecting. Token gate (build tab) max 451 of 512. *Profile:* horizon
  1817, `european-modern`; blind-verified, 31 claims with one sealed, salted plant ("Pride and
  Prejudice published by John Murray"; Egerton), caught; its corrections folded in. *Gate:* one
  hit, Emma's "portfolio" (a folder of drawings): `trading_shares.modern_markets` re-termed
  "investment portfolio", "share portfolio", "stock portfolio"; gate 0 hits on all eleven;
  pack-cite fixture re-pinned. *Strata:* clause 4's FORM_HEADINGS, filled per figure, had none
  of her genres, so "Love stories" was selected; her eight genres added with their reason, her
  untracked strata rebuilt before any question; round 3, Mill and Wollstonecraft check identical.
  *Window:* confirmed by the owner; five more instances of the publication-not-circulation class
  (the bicycle, 1817, a month before her death; Hinduism, 1816; transmutation, 1809; energy as a
  quantity, 1807; synthetic drugs, 1805). Wollstonecraft's misfits ran the other way; the two
  bracket the "circulated from" candidate (O49). *Verification:* the second tab passed, identical
  bytes. *A deviation from K18:* her recipe files went into figure 10's
  commit, before her roster flip. `load_roster` checks only figures on the roster, so the
  repository did not fail; New Figure's statement is corrected. *Isolation:* a live probe reads
  compiled Horizons another tab may be changing; figure 10's ran before figure 11 changed the tree
  (its traces at 21:29, the re-term after 21:48); from figure 12, live stages run in their own git
  worktree. *Probe:* strata First loves, Rejection (Psychology), Social classes; 15 calls,
  $0.0056 (`traces/20261209T221505Z-b98f`, `…221524Z-e332`); 34 terms: 4 mapped beyond, 4 near,
  26 unmapped, none her own. The tree has no lineage for social class, one of her own domains: the
  class question's unmapped terms are that subject (socioeconomic background, legacy admissions,
  need-based aid, unpaid internships, skills-based hiring). The "First loves" question measured one
  or two terms a sample: a timeless heading gives a question with no period vocabulary to catch.
  Recorded, not seeded (`horizons/lineages/README.md`).
- **O53 — The working protocol.** **RESOLVED 2026-12-09 (owner, 22:56); naming 2026-12-10
  (owner).** Figures 10 and 11 went from choice to window fast, but most of their stops came
  from shared tabs, loose files and unclear instructions. *Tabs:* three named Claude Code tabs,
  BUILD, VERIFY and LIVE, and the owner's terminal, each with one job and its own write limits;
  while LIVE runs, no other tab changes tracked files. *Rejected:* a git worktree for live
  stages (no `.env`, none of the uncommitted strata and question files); this supersedes O52's
  "from figure 12, live stages run in their own git worktree". *Files:* every temporary file in
  a gitignored `_tmp/` at the repository root (`a58f82d`), cleared after every closing commit.
  *Commits:* never `git add -A`; an explicit-path script from the design chat, run inside
  `( … )`, that checks the identity and refuses anything unlisted. *Instructions:* one action per
  block, each tagged `KIND_TARGET_PHASE_STAGE_notes`, one string used as heading, first line and
  filename (owner, 2026-12-10: the tag must work as a filename). Recorded in New Figure §3 and
  `CLAUDE.md`.
- **O54 — Figure 12, David Hume.** **RESOLVED 2026-12-10 (owner; the design chat's
  recommendations unless noted).** *Choice:* the design chat's (Choir & Corpus, 10: Evidence):
  English, clean Gutenberg editions, and a figure whose own work dates senses in the tree
  (`habit.custom`, 1739, his *Treatise*). The first figure built under the working protocol
  (O53). *Corpus (C12):* the *Treatise* (4705, with his Appendix; no Abstract), both
  *Enquiries* (9662, Selby-Bigge's second edition, 1902; 4320, a 1912 reprint of 1777, which
  lacks "A Dialogue" and prints his italics as capitals, kept as printed, PENDING), the
  *Dialogues* (4583) and the *Political Discourses* (59792, the Scott Library, ed. W. B.
  Robertson). *Rejected:* adding the *Essays* selection (36120; two essays duplicate 59792);
  trimming the *Treatise*; dropping 59792. *After the inventory (owner):* *My Own Life* (1776)
  kept as his, from inside Robertson's introduction; Robertson's introduction and Adam Smith's
  letter stripped; "Of Political Society" in 59792 stripped as a duplicate of the second
  *Enquiry*'s Section IV (word-sequence ratio 0.9856). *Reading rule (owner):* "Your writings
  span 1739 to 1776, … Words you quote from others are not your view": the *Dialogues*' three
  speakers, and his 1777 Advertisement asking that the *Enquiries* alone be taken as his
  philosophical sentiments. *Rejected:* the *Dialogues* clause only; no rule. Stop 1 had asked
  no reading-rule question; New Figure now asks it more widely. *Mid-build (owner, in Tab
  BUILD):* three bracketed translations after Latin verse in the *Treatise* stripped as
  `editor_insertion`; an unbracketed inline note in the *Dialogues* ("Dr. Clarke") stripped;
  the editor's dateline and `⁂` paragraph go with his introduction; inside notes, the notes
  rule wins. Every note stripped (owner's rule); Selby-Bigge's paragraph numbers (1–132) and
  index stripped. 163 units, PENDING 19, all mechanical; 1,882 chunks at 340 words (16/221/
  311/340); token gate max 474 of 512, no sweep; 422,465 words. Unit dates are first
  publication; the posthumous pieces carry their writing dates. *Verification (Tab VERIFY,
  three passes):* the first failed one item, six words of a note ("form the coherence of our
  perceptions.]") that the transcriber printed inside his sentence, which the brief had called
  a mechanical bracket defect to keep; stripped (owner). The second ran the old and new recipes
  side by side (only those words changed) and found the new caveat's section wrong (Sect. II;
  it is Sect. V), carried from the first report; corrected. The third passed. *Profile:*
  horizon 1776, `european-modern`; blind-verified, 31 claims with one sealed, salted plant
  ("professor of moral philosophy at Glasgow from 1752"), caught; its corrections folded in.
  *Tree:* `public_opinion_and_media.public_opinion` gains `european-early-modern` from 1741 (his
  *Essays, Moral and Political*: "Of the Liberty of the Press", "Of the First Principles of
  Government"), Necker kept for 1784; proved by mutation (reverted, it reads beyond). *Gate:*
  four hits in his text, settled (owner): "omnibus" (Latin) removed from
  `infrastructure.railway`; `energy_supply.utility` re-termed from "electricity" (Philo's
  phenomenon) to "electricity supply", "mains electricity";
  `voluntary_associations.civil_associations` re-termed from "voluntary association(s)" (his
  1748 social-contract phrase); "deflation", a transcriber's error for "definition" in his
  text, which is never edited: **a gate exception**. `horizons/gate_exceptions.json` names one
  figure, chunk, matched surface, terms and reason per entry; the gate reports the hit
  `excepted`; the term stays a breach term for every figure; block hits are never excepted; a
  stale or ambiguous entry fails the gate (selftest section 7; three mutations by the builder,
  one by the verifier). *Rejected:* re-terming "deflation" to phrases (bare "deflation" would
  go undetected for every figure); stripping the word. Gate 0 hits on all twelve, one
  excepted. *Pins:* his `IDENTITY_STEMS` entry; the pack-cite fixture; no B prompt moved.
  *Window:* confirmed by the owner; five misfits recorded for class round 4,
  `interest_on_loans`' missing lawful-interest sense first (`horizons/lineages/README.md`).
  *Probe:* strata Conduct of life; Knowledge, Theory of; Political science (`FORM_HEADINGS`
  unchanged: his headings name no form or genre of his books); 15 calls, $0.0076
  (`traces/20261210T161526Z-7089`, `…161552Z-5bff`); 45 terms: 7 mapped beyond, 14 near, 24
  unmapped, none his own. Both theory-of-knowledge answers had no breach hit and every term
  unmapped: the tree has no lineage for the testing of knowledge, his own domain. *Found and
  banked:* the horizon_gate selftest's Darwin "programmable" case has failed since `9a92f09`
  (a spelled term); duplicate exception entries would overstate the excepted count; the
  runbook's gate line shows no excepted count. *Process:* the probe's split was written by Tab
  BUILD while Tab VERIFY ran (caught by the verifier from timestamps; its content current):
  blocks now name the step they wait for.
- **O55 — Class round 4: lineages for the probes' gaps, electoral machinery, the window misfits.**
  **RESOLVED 2026-12-10 (owner; the design chat's recommendations).** *Triage (owner):* in, in order, a
  precursor (the gate's own tests), Batch A (the window misfits of figures 10–12, inside existing lineages),
  Batch B (new lineages for the probes' missing subjects), Batch C (re-terms). Waiting: the "circulated from"
  date with the `imagined` flag (one schema slice, designed after this round, built after pair 1); round 3's
  one-sided senses (O45); violence against women and patient rights. Spelled-term recovery retired: O33 left
  the remainder out by rule. *Precursor (`d63a9a7`):* the gate selftest's Darwin case had failed since
  `9a92f09` ("programmer" is spelled); the old label now checks 0 block hits and a label chosen by a fixed rule
  ("agroforestrys") checks one; duplicate exception entries are refused; the runbook's gate line shows the
  excepted count. Three mutations by the builder, one by the verifier; the verifier's showed that the
  case-insensitive half of the duplicate rule has no committed case (banked). *Method (O12, O36, O45):*
  Claude's research sealed and salted; one blind verifier (a separate agent, web search) whose packet held a
  sealed plant ("Pennsylvania's gradual abolition act, 1770"), caught; settled by rule (one-sided cells empty;
  matched senses the later date, the narrower content, the lower confidence, the overlap of terms); the 77
  terms the overlap dropped by phrasing judged by a second blind reviewer against label and summary alone,
  Claude sealed first: 45 restored on both-yes. *Found in method:* a re-date moves every term of its sense
  with it, so most misfits became splits (the earlier form a new sense with terms of its period; the existing
  sense keeps its date and the terms that name later things). *Batch A:* `interest_on_loans.lawful_rate`
  (european-early-modern 1571, no terms), so no early-modern or modern figure's edge is "Usury as sin"; splits:
  the water-powered factory 1771, the restaurant 1766, friendly societies 1697 (the existing sense becomes
  cooperatives, 1844), a religious body forbids slave trading 1758, slavery abolished by statute 1780, common
  descent from one filament 1794, manhood suffrage 1792, the written constitution 1787 apart from judicial
  review 1803, drunkenness as a disease 1788 (Trotter; Rush's 1784 wording unconfirmed); `gender.artificial_nature`
  gains european-early-modern 1673 (Poullain); tea unchanged (1658), its open gap closed. *Batch B* (27 of 35
  cells agreed; 8 one-sided, all the verifier's): `testing_claims` (Aristotle's epagoge −335, Ibn al-Haytham
  1028, Roger Bacon 1267, Francis Bacon 1620, the problem of induction 1739, placed in european-early-modern by
  O54's precedent, falsifiability 1934 with spelled terms, shown necessary by mutation: without them Mill's
  ordinary "falsified" is a hit), `cognitive_bias` (idols 1620, confirmation bias
  1960, heuristics and biases 1974), `womens_rights` (1405, 1694, 1791, 1848, 1968), `social_class` (−330,
  1025, 1776, 1848, 1927, 1958), `reproductive_health` (c. 100, c. 1100, 1877, 1914, 1960, 1973, 1978); every
  `chinese` cell empty (nothing securely before 400 BCE). Four senses are dated by roster figures' own works
  (Hume 1739; the phrase "rights of woman", 1791; Smith 1776; Marx 1848). *Electoral machinery (owner):* first
  placed as senses in `democratic_representation`, where its coexisting mechanisms, chained by date, made
  "Limits on election spending" Douglass's and Jung's democratic edge (K17); now its own lineage,
  `electoral_machinery` (Rome's written secret ballot −139, registers 1832, proportional representation 1855,
  the secret ballot 1856, spending limits 1883), its other traditions researched blind (4 of 6 cells agreed;
  global-modern held two unmatched senses and is empty). *Rejected:* keeping the chain. `democratic_representation`
  reads assembly, parliament, manhood suffrage (1792), universal suffrage (1848). *Batch C:* re-terms from the
  probes of figures 9–12, and "proportional electoral system(s)", the surface Hume's probe extracted (the
  lineages README had listed the concept's name; corrected). *The gate:* the own-era blocks 0 hits for all
  twelve in the design chat. A read-only dry run over all twelve corpora on the owner's machine agreed with the
  design chat on every hash (27 lineage files of that version, before the electoral move; 12 compiled
  sources; 12 windows) and found 12 hits, all "hotel": Austen's six (the York Hotel in Bath, "the principal
  hotels in town") and two in Wollstonecraft's Scandinavian letters are lodging; her other four, in her
  history of the French Revolution, are the French *hôtel*, a public building (found by the verifier). The
  hotel sense, settled at 1829 by the later-date rule, is kept at **1782** (owner) on the evidence of the
  eight lodging hits; set back to 1829 in a scratch copy, all twelve hits return. *Rejected:* dropping "hotel" as a term
  (a dating error treated as a wording problem). Gate 0 hits on all twelve, Hume's one excepted. *Window:* no
  edge lost for any figure; Plato and Sun Tzu unchanged; 146 → 152 lineages. *Pins:* the B prompts of Marcus (4
  edge lines gained), Douglass and Darwin (6 gained, 5 changed: split or relabelled senses); Plato's unchanged;
  the pack-cite fixture. *Recorded, not applied (one reader only):* "secret ballot" for Rome's sense (a
  false-flag risk for Marcus, not seen in his text); terms later than their sense ("self-acting", "machinery
  question", "hospitality industry", "anti-slavery society", "Emancipation Proclamation", "dipsomania", "risky
  prediction", "campaign finance"); Mill's methods (1843); the verifier's medieval election procedures. Record:
  `horizons/lineages/README.md`, "Class round 4".
- **O56 — Figure 13, Confucius.** **RESOLVED 2026-12-10 (owner; the design chat's recommendations
  unless noted).** *Pair 1 with Saint Paul* (figures 13–14): surveys, profiles and one stop 1 for
  both; part A in two tabs (BUILD-C, BUILD-P), each checked by Tab VERIFY; Horizon, window and probe
  one figure at a time. *Tooling first (`3454577`):* strata clause 8 (from figure 13, a heading
  still holding a date in any subdivision after form stripping is dropped; the four figures with
  strata keep theirs); a selftest case for the case-insensitive duplicate exception; the coverage
  report shows MAPPED_OWN (display only; the key stays `mapped_his`). *Corpus (C13):* Legge's
  Analects, English only (3330; the file does not say whether the 1861 or the 1893 edition).
  *Rejected:* 4094 (the same translation with the Chinese interleaved); Lyall (24055; over 130 notes
  and an index); L. Giles (46389; a selection re-sorted by topic); Jennings (only inside
  compilations). Stripped: the digitizer's note, the title page, book and chapter headings, Legge's
  paragraph numbers and a transcription artefact; kept: his 13 parenthesised supplied words and the
  narration's "Confucius", "K'ung" and "Chung-ni". Chapters are numbered by position, because the
  printed numerals slip in Books II, III, V, IX and XIV (499 chapters); 56 page breaks joined; 12
  words broken across a line rejoined by a rule (the hyphen kept unless the text prints the word
  whole elsewhere), with one exception, "administrative" (the design chat's predicted outcome for it
  was wrong). *Chunking (owner):* one unit per book, split at 340 words, so splits fall between
  sayings except inside the three chapters over 340 words. *Rejected:* one saying per chunk
  (Marcus's precedent; 161 chapters are under 30 words, and short passages embed weakly, Phase 2).
  124 chunks; token gate max 496 of 512. *Verification:* VERIFY's own parser matched all 499
  chapters and 124 locators; it failed one brief item, unit ids (`analects-b01`…), which no code
  reads, and the item was withdrawn (the recipe follows Sun Tzu's undated units). *Profile:* horizon
  −479, his death (K15; the Zuo zhuan records it); born −551; `chinese`. *Rejected:* the Analects'
  date (O13 covers only a figure with no recorded death year, and it would hand him Sun Tzu's
  senses). Blind-verified with Paul's profile: 38 claims with two sealed, salted plants, both
  caught. *Reading rule (owner):* "Your sayings were remembered by your disciples and set down after
  your death by their followers: the Analects is their record of you, not your own writing. …"
  *Gate:* 54 hits on his text, settled by rule. Legge's "wine" and "messenger" given to his own
  senses (`jiu`; `covenants`, "envoys"); "letter", "shares" and "assembly" spelled; nine ordinary
  words (character, habit, worth, market, anxiety, soul, passions, vigour, husbandry) removed from
  Greek senses where Legge's English means something else (O14), so the Detective no longer flags
  them for the two Chinese figures; "energy" (XI.21, a person's vigour) **a gate exception**;
  "price" by a split, `price_and_value.cowries` (`chinese`, −900 circa, the Qiu Wei he), sealed by
  the design chat and confirmed by a blind verifier, with payment in metal (disputed) left to the
  −400 sense; this resolves O14's recorded dispute. Breach terms fall by 12 for him and 11 for Sun
  Tzu, no other figure's. The design chat's first summary for the split ("valued … value") failed
  his own-era block gate (O15's lesson) and was reworded. One pin moved: the pack-cite fixture's
  sources hash. *Window (owner):* 10 lineages available, all `chinese`. Recorded misfits: education
  without distinction of class (`paideia`), punishment that reforms (`correction`) and character by
  practice (`hexis`) are his own doctrines beyond him, because their only source, the Analects, is
  dated after 400 BCE (O14). *Rejected:* the Analects as a dating source (the compilers' later
  layers would date senses to him). *Probe (a measurement):* headings Ethics -- China and
  Philosophy, Chinese (a shortfall of one); 10 live calls, $0.0055 (`traces/20261210T213317Z-0f93`,
  `…213335Z-e61f`); 32 terms: 2 mapped beyond ("ethnicity"), 0 own, 10 near, 20 unmapped, about a
  dozen gaps, mostly modern state forms. The heading "Ethics -- China" produced a question about
  modern China, not his domain. Claude's prediction, sealed and salted (`14def8f6…`): 3 of 5 held.
  *Found in method, banked:* the runbook's probe plan prints fixed call counts (3 strata, 15 calls)
  whatever the number of strata; the runbook needs `guard.sh` sourced, which the brief did not say.
  *Name stems:* `confucius`, `kong`, `qiu`.
- **O57 — Figure 14, Saint Paul.** **RESOLVED 2026-12-10 (owner; the design chat's recommendations
  unless noted).** Pair 1 with Confucius (O56). *Corpus (C14):* the seven undisputed letters (Choir
  & Corpus §8) in the King James Version, Gutenberg's per-book files (8045–8048, 8050, 8052, 8057).
  The files name no base printing, and their spelling is the later standard, not 1611's, though a
  survey summariser called it 1611. *Rejected:* the disputed and Pastoral letters, Acts, Hebrews,
  and the whole Bible in one file (10). Kept as transmitted: 1 Cor 14:34–35 and 1 Thess 2:13–16,
  held by some scholars to be later additions (selection inside a work on scholarly opinion is not
  ours: Hume's precedent). Stripped: producer credits, the per-book line, and the 1,494 verse
  references, carried as locators. One unit per letter, verses as paragraphs, split at 340 words, so
  every cut falls at a verse end; KJV chapters and verses are the edition's divisions, locators not
  boundaries. 130 chunks; token gate max 436 of 512. `end_check` runs on sentence and semicolon cuts
  only (Hume's pattern); Paul has none, and on every cut it would misread "I." in 2 Cor 11:22 as an
  initial. In the United Kingdom the KJV is under the Crown's perpetual rights: local use only,
  stated in the Manifest. *Verification:* VERIFY's own parser matched all 1,494 verses and 130
  locators; its mutation (the producer-credit strip removed) was caught by conservation, not
  contamination, because the verse parser never reads the front matter. *Profile:* no death year is
  recorded (Britannica: c. 62–64), so the date of his text (O13): horizon 57, Romans, his last
  undisputed letter; lived unrecorded; `greco-roman`, his Jewish inheritance in milieu and basis,
  with no tradition of its own. *Rejected:* 62, the early end of the death range. His prompt's life
  line reads "your writings are taken to date from about 57 CE", and the reading rule (owner)
  carries the span: "Your letters were written between about 50 and 57 CE, each to a particular
  community, and each passage carries its letter. …" Name stems `paul`, `saint` and `apostl` (from
  the id and the author line), accepted as Sun Tzu's `sun` is. *Gate:* 0 hits and 0 own-era block
  hits on his text; shown able to fire: with his horizon at 40 in a temporary copy,
  `christianity.the_way` falls beyond him and 63 hits on "gospel" appear. *Window (owner):* 81
  senses in 78 lineages, all `greco-roman`; his edge in `christianity` is `the_way` (c. 50, dated by
  his letters); Galenic remedies (c. 60) and Nero's debasement (64) just beyond; no misfit in his
  own words. A note for a future Jewish column: "Usury as sin" is dated 325, though the Torah
  forbade interest earlier; his letters do not raise it. *Probe: not run (owner).* All eight LCSH
  headings in his catalogue records are uniform titles of his own letters, and a question on them
  would name his work (E1). Strata clause 9, from figure 14: drop a heading listed in
  `OWN_WORK_HEADINGS` as a title of the figure's own work; the five figures with strata keep theirs
  (`--check` identical); his `strata.json` records all eight dropped, a shortfall of 3. *Rejected:*
  probing on the titles; designing a substitute source now. *Banked, for class round 5:* a domain
  source for figures whose catalogue headings name only their own works (for example the Library of
  Congress class above them, here "Christianity").
- **O58 — Figure 16, Karl Marx.** **RESOLVED 2026-12-11 (owner; the design chat's recommendations
  unless noted).** Pair 2 with Smith (O59), built first because Smith's part A was still being
  fixed. *Corpus (C16):* Project Gutenberg has no English *Capital*; the corpus is what it has
  (owner): the *Manifesto* (61, Samuel Moore's 1888 English, edited by Engels), *A Contribution to
  the Critique of Political Economy* (46423, N. I. Stone, 1904) with Marx's unfinished 1857
  Introduction, and *The Eighteenth Brumaire* (1346, Daniel De Leon, 1897). *Rejected:* amending
  K14 to pin *Capital* I from another host; deferring Marx; *Secret Diplomatic History* (32370,
  mostly others' documents, an attribution hazard: owner); *Revolution and Counter-Revolution*
  (32966, Engels's, under Marx's name); 31193 (Engels's preface and notes). *Provenance (owner):*
  the *Manifesto* kept whole as a co-signed work, its parentheses kept as the 1888 translation's
  (Legge's precedent); the 1857 Introduction kept, dated as written and marked unpublished in his
  life, with Kautsky's 27 bracketed insertions and 12 "(?)" kept as printed so his words stay marked
  as his; its German duplicate (6790–6843) stripped; the notebook line "Notes on the points to be
  mentioned here and not to be omitted:" kept as Marx's text, not a heading. Every note stripped,
  Marx's own included (standing rule). 537 chunks in 36 units at 340 words; token gate max 474.
  *Verification:* VERIFY's own parser matched all 36 units; its mutations (a note body, Stone's
  preface, the German block) were each caught by the ledger or the marker check, and with those off
  by contamination; conservation balanced in every case, since it proves accounting, not correct
  spans. *Profile:* horizon 1883, at death (K15); born 1818; `european-modern`. Blind-verified with
  Smith's: 55 claims, two sealed, salted plants, both caught; two real corrections folded in (he
  resigned from the *Rheinische Zeitung* before its ban took effect; Smith's Edinburgh lectures
  stated as rhetoric only). *Reading rule (owner):* "You wrote in German; these are English
  translations by three hands … when a passage states a view you report or mock rather than hold,
  say so; name the work of any passage you draw on, and say when a reading is interpretive." *Gate:*
  4 hits on his text, each **a gate exception**, no lineage changed: "carefully worked" (`care
  work`), "stepped free" (`step-free`), "language barriers" (Critique II §3c) and "minimum wage"
  (Manifesto II, the classical subsistence minimum, not the 1894 legal floor). *Rule settled here
  (design chat):* a multi-word phrase collision is excepted, so the term stays a breach term for
  the Detective; re-terms are for common single words that collide widely (O56's ordinary words).
  Spelled terms (O18) must be single words, so "care work" could not be spelled. Each exception
  proven by removal in a copy. *Window (owner):* 277 senses available, 125 edges; his own edge is
  `class_struggle` (1848); imperialism (1884), the motor car (1886), Marshall's equilibrium (1890)
  and the legal minimum wage (1894) just beyond; no misfit in his own words. *Recorded gap, for
  class round 5:* no lineage for capitalism, socialism, communism, surplus value, exploitation,
  alienation, historical materialism, base and superstructure or commodity fetishism;
  `class_struggle` is the only lineage sourced to him. The probe cannot see this gap: it extracts
  vocabulary beyond the figure's horizon, and these concepts are within his; they matter for
  figures who died before them. *Strata clause 10* (`da75956`), from figure 15 on: a heading whose
  main term is an eponym of a roster figure is dropped (`EPONYM_HEADINGS`, "Marxian economics"
  first); a main-term word beginning with a roster name word of four letters or more, or equal to a
  shorter one, must be listed as an eponym or in `NOT_EPONYM`, or the build refuses (Snowball stems
  "Marxian" to `marxian`, so stem equality would have missed it). *Probe (a measurement):* strata
  Communism; France -- Politics and government; Socialism (of five candidates; "Marxian economics"
  dropped by clause 10, Napoleon III by clause 3); 15 live calls, $0.0065
  (`traces/20261211T155817Z-49e5`, `…155848Z-f16e`); 42 terms: 7 mapped beyond, 1 own ("social
  insurance", 1883), 5 near, 29 unmapped, clustered on the modern welfare state. No prediction was
  sealed before this probe (Confucius's was): a method step skipped. *Name stems:* `karl`, `marx`.
- **O59 — Figure 15, Adam Smith.** **RESOLVED 2026-12-11 (owner; the design chat's recommendations
  unless noted).** Pair 2 with Marx (O58), closed after him. *Corpus (C15), whole works only
  (owner):* *The Wealth of Nations* (3300; edition unstated, a text of 1784 or later) and *The
  Theory of Moral Sentiments* in Smith's 1790 sixth edition with his Advertisement and the
  *Considerations concerning the First Formation of Languages*, from Murray's *Essays* (58559,
  1872). *Rejected:* *WN* alone; adding the posthumous *Essays on Philosophical Subjects*; *TMS*
  from 67363, whose title page says "the sixth edition" but is a Dublin reprint of 1777 with the
  pre-1790 text (a bookseller's numbering, not Smith's). Every note stripped, his own included
  (standing rule): *WN*'s 69 brace spans (67 of his notes, a producer's gloss, and a date inside the
  bullion footnote), the bullion-price footnote that 3300 sets inline, and *TMS*'s ten, one of 1,554
  words. His price and account tables stripped by the rule "when in doubt, strip" and recorded as
  his. The Appendix to Book IV is in 3300 (the survey had read only the file's ends and called it
  absent; the builder caught it); it and Bk. IV Ch. VIII are dated 1784, first published in the
  third edition. 2,413 chunks in 131 units at 340 words; token gate max 469. *Verification:*
  VERIFY's own parser found a word join ("Hamburghhas", a note stripped with the spaces before it)
  and its mutation V3 found that a table ending one row early passed every check. Both are fixed and
  guarded: one space where word characters meet, with a separate guard; a numeric-paragraph guard
  (at least 3 tokens, 60% numeric or marks; Smith's highest kept share is 0.17). Each guard shown to
  fire. *Profile:* horizon 1790, at death (K15); baptised 1723; `european-modern`. Blind-verified
  with Marx's (O58). *Reading rule (owner):* "Your two books are your own: … Both set out other
  men's systems in order to weigh them: when a passage states a view you report rather than hold,
  say so; …" *Gate:* 12 hits. "Paper currency" (9) is a **split**: the 1838 sense was dated by the
  word "inflation", but Smith states its concept in 1776, so `rising_prices.paper_depreciation`,
  "Paper money falls below coin", `european-modern`, 1776, *WN* II.ii, takes the term;
  `currency_inflation` keeps 1838 and its "inflation" terms (Confucius's cowries precedent; dated by
  Smith, the cautious choice). "Secular" stems with "secularism" and "secularization": both spelled
  (O18). "Reasonable accommodations" (*TMS* VI.ii.2) and "national security" (*WN* V.iii) are gate
  exceptions (O54, under O58's rule for multi-word phrases). One pin moved (the pack-cite fixture's
  sources hash). *Window (owner):* 192 senses available, 108 edges; his own edges, all 1776:
  `paper_depreciation`, `smithian`, `productivity.labour`, `income_classes`; the panopticon,
  separation of church and state and the rights of woman (1791) just beyond; no misfit. Hume
  (horizon 1776), Wollstonecraft and Austen gain `paper_depreciation` as their edge: Hume read *WN*
  (March 1776) and wrote to Smith about it before he died that August (owner). *Probe (a
  measurement):* strata Economics and Ethics (a shortfall of one); 10 live calls, $0.0053
  (`traces/20261211T175616Z-3e72`, `…175633Z-dddd`); 42 terms: 12 mapped beyond, 0 own, 13 near, 17
  unmapped (14 distinct), all from the economics question: the welfare-state cluster Marx's probe
  measured (affordable housing, retraining and income support in both), now measured by two figures,
  and environmental policy (pollution standards, harmful subsidies, carbon-intensive industries).
  "Productivity gains" came back unmapped though a `productivity` lineage exists: recorded for the
  next class round. Claude sealed no prediction before this probe. *Name stems:* `adam`, `smith`; a
  future sense text about smiths would trip them.
- **O60 — Phase 10 becomes the deliberation view; later phases move up one.** **RESOLVED
  2026-12-11 (owner).** The deliberation view, parked since Phase 4 with the seat strip and routing
  map, the scripted veneer (K23), the detail dial's slider and the browser pauses waiting on it, had
  no phase. It is placed after Phase 9, because the veneer mines each figure's corpus and the seat
  strip shows the cast, and before the regression set and the behaviour study, whose traces it
  will render; it is display only, so it changes nothing they measure. Phases renumber: the
  regression set is 11, the behaviour study 12, the handoff 13. **Entries dated before 2026-12-11
  keep their wording:** read their "Phase 10" as Phase 11, "Phase 11" as Phase 12 and "Phase 12" as
  Phase 13. *Rejected:* building the view now; leaving it to the handoff.
- **O61 — A generated bibliography.** **RESOLVED 2026-12-11 (owner's request, 2026-12-09; the design
  chat's design).** `scripts/bibliography.py` writes `docs/AGENT_CHOIR_V2_BIBLIOGRAPHY.md` from the
  repository alone: every built figure's corpus sources from its Manifest, and every Horizon
  citation grouped into works and linked to the senses that cite it. Deterministic, with its inputs'
  hash in its first line; `--check` is a runbook stop (item 6b, after the senses map), so it cannot
  go stale silently. Citations are grouped by a deterministic rule only: split at top-level
  semicolons, loci removed, the first date parenthesis kept unless it gives a person's dates, a part
  with no title of its own joined to the work before it. Near-duplicate keys are listed openly,
  never merged: no alias list and no citation edited to suit the bibliography. Proven by selftest
  cases (a)–(l) and mutations B1–B5. *Recorded, not fixed:* keys that keep a designation number as a
  locus ("IBM (1956)" for the IBM 350; "Paul (c. 50)" for 1 Thessalonians), and three pairs that are
  one work cited two ways. *Rejected:* a hand-kept bibliography (about 600 citations would go stale
  within a class round); an alias list (hand curation by another name).
- **O62 — A works map: a generated view of figures and their corpus works.** **RESOLVED 2026-12-12
  (owner's request, 2026-12-11).** `scripts/works_map.py` writes `docs/works/data.json` from the
  roster, the built figures' profiles and their Manifests alone, and `docs/works/index.html` draws
  one row per built figure on a shared, compressed time axis: life, horizon, and the years the
  Manifest's chronology units record, one tick per distinct year sized by its units. It shows only
  what the Manifests record: a unit's year is its date's leading signed integer, and a date that
  does not parse stops the build; per-work years appear only where a unit names its work (Jung), and
  unit ids are never parsed; a figure whose Manifest dates nothing is drawn as a dashed band with
  the Manifest's period, "not dated by the manifest"; units dated after the horizon (posthumous
  publication: Hume, Mill) are drawn in a second colour, expected under O15's own-era rule. Works
  (the Manifest's `included_works`, verbatim) and sources (Gutenberg number, edition, translator)
  are two lists, never paired, because their counts differ (Smith: three works, two sources).
  Deterministic, with `sources_sha256` over its inputs; `--check` and `--selftest` are runbook item
  6c, after the bibliography, so it cannot go stale silently. Proven by mutations W1–W4. *Rejected:*
  inferring a work's date from unit-id prefixes (a convention, not data); pairing works with
  sources.
- **O63 — Figure 18, René Descartes.** **RESOLVED 2026-12-12 (owner; the design chat's recommendations
  unless noted).** Pair 3 with Locke (O64); his part B ran first, because Locke's part A was still in
  verification. *Corpus (C18), in English translation:* the *Discourse on the Method* (59, John Veitch;
  owner, over the anonymous 1649 translation, 25830), the *Meditations* with Descartes's answers to the
  third objections (70091, William Molyneux, London 1680), and the *Principles of Philosophy*, Part I
  whole with the dedication to the Princess Elizabeth and the letter to the French translator (4391,
  Veitch's selections). *Owner, at stop 1:* Hobbes's objections are stripped and his answers kept: they
  are Descartes's own words, and Hobbes is roster figure 8; the *Principles* enter as Part I only, a
  complete titled part, the selections from Parts II–IV left out (whole works only, read at the part).
  *Rejected:* the *Meditations* alone; keeping the objections; leaving the *Principles* out; the whole
  selection. Stripped as the edition's: Molyneux's preface (its biographical account included), the
  booksellers' lists, errata, sidenotes, asterisks, the Advertisement concerning the objections, the
  publisher's preface, all 26 footnotes (standing rule), and the "Doubt"/"Solution" run-in labels in
  Meditations I, III and V, which are not in his Latin (the sentence each opens is kept). Article
  numbers and titles stay in the text as the first line of their article, never split from it (owner,
  2026-12-12). Part I's seven bracketed French additions kept as printed. 340 chunks in 32 units at 310
  words: the token gate's ceiling, set by Molyneux's underscore italics. *Verification:* VERIFY's
  mutations found three checks narrower than their job: a partial strip of an objection passed (only a
  parentheses count noticed), a label strip that took the next word passed, and a wrong article locator
  passed. Three guards added, each proven against those mutations: a leak guard (no 8-word shingle of
  stripped text that is not his may occur in the kept text, unless it also occurs in his own text, which
  is built as his units' raw ranges minus every stripped region, so nothing stripped can vouch for itself;
  shingles normalised), strip-site exactness (each strip is exactly its mark, and the words beside it
  survive), and locator correctness. The design chat's own re-verify prompt miscounted the stripped kinds
  ("seven" for six); VERIFY read the footnotes as the seventh, rightly, and found stripped matter inside
  unit ranges vouching for itself. *Profile:* horizon 1650, at death (K15); `european-early-modern`;
  blind-verified with Locke's, both salted plants caught. *Reading rule (owner):* "You wrote in French and
  Latin; these are English translations by two hands: … Hobbes's objections are not given: when a passage
  answers one, say so, and do not supply its words. …" *Gate:* 1 hit, Veitch's "self-acting machines"
  (Principles I.37: his automata, not the self-acting factory of 1811): a gate exception (O54, O58's rule
  for multi-word phrases). Three line-end hyphen joins ("self- acting") kept as printed, PENDING. No pin
  moved. *Window (owner):* 143 senses available, 97 edges; `coffee.coffee` (1650) is available at exactly
  his horizon year though he died in Stockholm that February: a rule outcome (year precision), recorded as
  a misfit for the next class round. No sense is dated by his own doctrines. *Probe (a measurement):*
  strata God -- Proof, Ontological; Metaphysics; Methodology; 15 live calls, about $0.007
  (`traces/20261212T150637Z-76ca`, `…150658Z-1ca5`); 64 terms: 46 unmapped (72%), 16 near, 2 mapped
  beyond, none his own. The largest gap is empirical research method (sampling, recruitment,
  underrepresentation, missing data), then personal identity and psychological continuity, consciousness,
  and cosmological fine-tuning. Claude's prediction, sealed and salted before the calls, scored one of four:
  it was made from the figure's fame, not from the drawn strata (O65). *Name stems:* `descart`, `rene`,
  `rené`.
- **O64 — Figure 17, John Locke.** **RESOLVED 2026-12-12 (owner; the design chat's recommendations
  unless noted).** Pair 3 with Descartes (O63), closed after him. *Corpus (C17), in his own English:*
  *An Essay concerning Human Understanding* (10615, 10616) and the *Second Treatise of Government* with
  the Preface to the Two Treatises (7370, the 1764 text). Absent from Gutenberg and so from the corpus,
  recorded in the Manifest: the First Treatise, the *Letter concerning Toleration*, *Some Thoughts
  concerning Education*, *Of the Conduct of the Understanding*, *The Reasonableness of Christianity* and
  the 1692 tract on interest (the lawful-interest sense still cites it). *The Essay is a hybrid text
  (owner, kept as printed, brackets included; Kautsky's precedent):* based on the second edition, with
  some later additions in square brackets and others absent: II.xxxiii *Of the Association of Ideas*
  (4th ed.) is present, IV.xix *Of Enthusiasm* (4th ed.) a bare heading. Stripped: the empty divisions
  (IV.xix, II.xxi.43, II.xxi.57, II.viii.10), an editor's synopsis of Book IV (in the third person), an
  editor's footnotes and subheads in IV.vii.11, and the Epistle's sentence "In the Sixth Edition there is
  very little added or altered", which cannot be his (the sixth edition is 1710; blind check). Every
  Second Treatise note stripped, his Hooker notes included (standing rule). Run-in section titles stay in
  the text as the first line of their section, never split from it (owner, 2026-12-12); a Treatise
  section's first sentence longer than the chunk limit may split only at its own semicolons. Units dated
  by first publication: 1690, except II.xxvii (1694) and II.xxxiii (1700). 2,133 chunks in 90 units at 230
  words, the token gate's ceiling, set by one 231-word paragraph of Barclay's Latin in Ch. XIX (655 more
  chunks than at 340). *Verification:* seven build rounds after the first, each closing a check narrower
  than its job: titles joined to their sections; no split inside or after a title; Descartes's leak and
  strip-site guards; a strip that took a neighbouring word (M3); titles joined to the wrong paragraph (M4);
  protected short paragraphs run onto the paragraph before (M6b); a protected text that matched nothing and
  so protected nothing (M7). One round was verified by the tab that had built it (an instruction pasted
  into the wrong tab); it said so, and a fresh verifier re-checked (O65). *Profile:* horizon 1704, at death
  (K15); `european-early-modern`; blind-verified with Descartes's. *Reading rule (owner):* "Your works here
  are An Essay concerning Human Understanding (first published 1690), in a text that carries some of the
  additions you made in later editions, set in square brackets, … the First Treatise is not here. …"
  *Gate:* 2 hits, both "association of ideas", his own phrase (*Essay* II.xxxiii and the Epistle's note
  announcing it). A **split** (O59's precedent): `habit.association`, "The association of ideas",
  `european-early-modern`, 1700, takes the term; `habit.custom` keeps 1739 for Hume's custom shaping
  belief and is chained after it. No figure's breach terms changed but his; figures before 1700 gain the
  new sense as beyond. One pin moved (the pack-cite fixture's sources hash). *Window (owner):* 164 senses
  available, 102 edges; his own edges `toleration` and `natural_rights` (1689), `quantity_and_vent`
  (1691), `association` (1700); sustained yield (1713) and the bubble (1720) just beyond. *Probe (a
  measurement):* strata Knowledge, Theory of; Liberty; Political science; 15 live calls, about $0.006
  (`traces/20261212T170154Z-321f`, `…170216Z-6058`); 25 terms: 12 unmapped (48%), 10 near, 3 mapped
  beyond (AI, websites), none his own. Unmapped: the vocabulary of democratic institutions and
  accountability (independent oversight, independent media, transparent decisions, equal citizenship,
  "legitimate losses"), and "constitutional rights" though a `rights` lineage exists: check its terms in
  the next class round. Claude's prediction, sealed from the drawn strata, scored one of five: the split
  picks one of three generated questions blind, so a forecast of gaps still guesses at the question.
  *Name stems:* `john`, `lock`; `lock` is a common word, so a future sense text about locks would trip it.
- **O65 — The last six figures: pair 4 tests a delegated method; the final four by it if proven.**
  **RESOLVED 2026-12-12 (owner).** Pair 3's time went, in order, to fix loops from guards found late
  (Descartes three verification rounds, Locke seven build rounds after the first), to the owner as message
  bus between the design chat and the tabs, and to stop 1 and the survey settlement as waits. Three
  efforts: (1) pair 3 completed by the pair method; (2) pair 4 (Kant, Nietzsche) built by a new method;
  (3) the final four (Machiavelli, Hobbes, Franklin, James) together by it, only if pair 4 proves it;
  four at once rather than six, to limit what can go wrong together (owner). *The method:* a kit slice
  first, moving pair 3's guards (leak, strip-site exactness, the word-join and numeric guards, a protected
  splitter, title and short-paragraph position checks) into `corpus_kit/` for new recipes, every built
  figure rebuilt byte-identical, the 18 built recipes not retrofitted; decisions delegated to the design
  chat under a written rulebook of twenty rules, each tied to its precedent, the owner reading a settlement
  record afterwards; one prompt per figure that surveys, builds, proves, verifies through a fresh-context
  subagent from a brief the design chat wrote, and dry-runs the gate; hits settled for the batch together;
  part B serial on the real tree with no owner stop between figures. *Still the owner's:* the fetch, the go
  for live calls, commits, and two forks named in advance (Nietzsche's horizon; James's late horizon).
  *Proven means,* against pair 3: no verifier mutation escapes on the first verification; fewer fix rounds
  per figure; fewer owner hops; elapsed time; no decision by a tab that its settlement file does not show;
  and, once, a separate VERIFY tab re-checking pair 4's first figure finds nothing the subagent missed.
  If any of the first three is no better, effort 3 runs by the pair method. Every VERIFY report opens by
  stating that it did not write what it checks (pair 3: an instruction pasted into the wrong tab made a
  verifier check its own fix; it said so). Probe predictions are sealed after the strata are built, from
  them. The design note is the project's `claude/final-six-method.md`. *Rejected:* six at once (the owner);
  changing the method mid-pair.

- **O66 — Figure 19, Immanuel Kant: corpus, profile and Horizon, by O65's method.**
  **RESOLVED 2026-12-13 (design chat under O65's delegation; owner where marked).** *Corpus:* every whole
  work Gutenberg has in English, one translation each: the *Critique of Pure Reason* (Meiklejohn, the 1787
  text with both prefaces), the *Prolegomena* (Carus), the *Groundwork*, the *Critique of Practical Reason*
  and the Preface and Introduction of the *Metaphysical Elements of Ethics* (Abbott), the *Critique of
  Judgement* (Bernard), *Perpetual Peace* (Campbell Smith) and *Of the Injustice of Counterfeiting Books*
  (1798); 78 units, 2,117 chunks at 340 words (the token gate's first value; largest chunk 484 tokens, so
  no paragraph sets the ceiling). Gutenberg 28800 is absent from its rsync host and is recorded, not
  fetched. Unit dates by first publication: 1787 for the second preface, the Deduction and the
  Paralogisms; the Second Supplement of *Perpetual Peace* 1795, PENDING. Every note is stripped, Kant's
  own included; run-in titles, labels and word tables are kept and never split. *The reading rule's
  brackets:* some of Bernard's square brackets mark Kant's own second-edition additions, so the rule says
  the brackets are "of more than one hand". *Verification:* round 1 FAIL (two § numbers stripped with
  their headings), round 2 PASS, the control VERIFY tab FAIL (four findings, one a decision the
  settlement did not show, no escape), round 3 FAIL (two escapes: `chunk.py` protected only what the strip
  report listed), round 4 FAIL (three escapes: its check read the same pinned lists the build sorts with;
  unit titles unchecked). *Owner:* fix with no fifth round; `chunk.py` gained a third statement (per-unit
  counts, its own shape tests, the heading words of every unit title), every earlier mutation refused,
  outputs byte-identical. One limit is recorded: a swap of a shapeless title with a kept short in the same
  unit passes. *Profile:* horizon 1804 at death (K15), `european-modern`. *Gate* (rules 17, 18): eight
  exceptions; "archaeology" spelled; the `addiction.disease` summary reworded to drop "morphine" (a block
  hit; the term's sense is 1805). Two pins moved: the pack-cite fixture's sources hash, and Douglass's and
  Darwin's B prompts, whose only change is that summary. *Window:* confirmed; misfits in the lineages
  README. *Probe:* 16 of 19 terms unmapped, the vocabulary of causal inference above all.

- **O67 — Figure 20, Friedrich Nietzsche: corpus, profile and Horizon, by O65's method.**
  **RESOLVED 2026-12-13 (design chat under O65's delegation; owner where marked).** *Corpus:* the books he
  published or prepared for the press, early, middle and late, one translation each, Oscar Levy's edition
  wherever Gutenberg has it: *The Birth of Tragedy* with the Attempt at Self-Criticism, *Human,
  All-Too-Human* Part I, *The Joyful Wisdom*, *Thus Spake Zarathustra* (Common), *Beyond Good and Evil*
  (a modernised reprint of Zimmern's, recorded), the *Genealogy*, *Twilight of the Idols*, and *The
  Antichrist* and *Ecce Homo*, dated as written (1888; O58). *The Will to Power* and every compilation
  from his notebooks are out on provenance. 150 units, 2,514 chunks at 310 words; seven forced cuts, each at
  a pinned sentence end: six the file prints without a full stop (listed PENDING), one the kit cannot see. *The reading rule:*
  Zarathustra's speeches are Zarathustra's, and dated disagreements are named, not settled. *Owner:*
  horizon 1889, at his collapse, by exception to K15 (1900 would credit him with eleven senses of 1890–97,
  psychoanalysis among them); his references to his own works in the edition's page numbers are kept as
  printed, with a Manifest caveat. *Verification:* round 1 FAIL (three decisions the settlement did not
  show), round 2 FAIL (the owner's stop above), round 3 PASS. The independence check of O66, applied
  without a verifier round, showed 10 of its 16 mutations escaping the round-3 recipe; all are refused
  now, outputs byte-identical. *Gate:* four exceptions; "ethnicity" spelled. *Window:* confirmed; one
  misfit (Mendel). *Probe:* 24 of 45 terms unmapped, climate action and grief support.

- **O68 — The method, measured: the final four follow it, with the independence check.**
  **RESOLVED 2026-12-13 (design chat; O65's rule).** O65's measures, pair 4 against pair 3. *First
  verification escapes:* 0 and 0 (pair 3: 2 of 3, 2 of 4); but later rounds found 2 and 3 for Kant and the
  independence check 10 for Nietzsche, aimed where no first verifier aimed. *Fix rounds:* Kant 4,
  Nietzsche 3 (pair 3: Descartes 2, Locke 7). *Owner hops to both parts A final:* about 24 (pair 3: about
  34). *Decisions a tab made that its settlement did not show:* Kant 1, Nietzsche 3, each found by a
  verifier. *The control:* three findings the subagent missed, no escape. By O65's rule (any of the first
  three no better, or the control finding an escape), the method stands: fewer escapes on first
  verification, fewer fix rounds per figure on average, fewer hops, and no escape from the control. The
  final four run by it, with three changes: each recipe's `chunk.py` carries the third statement from its
  first build; every verifier aims at least one mutation at an input a guard takes from an earlier stage;
  a brief's preflight checks what the code reads, not a proxy (the live preflight checked the shell for a
  key the code loads from `.env`). *Rejected:* the pair method (its own recipes were never verified at this
  depth, so its counts are not the better baseline they look); a fifth verification round for Kant (owner).

- **O69 — Figure 21, Niccolò Machiavelli: corpus, profile and Horizon, by O65's method.**
  **RESOLVED 2026-12-13 (design chat under O65's delegation; owner where marked).** *Corpus:* his four
  prose works in English, one translation each: *The Prince* with the *Description of the Methods … Valentino*
  and the *Life of Castruccio Castracani* (Marriott), the *Discourses on the First Decade of Titus Livius*
  (Thomson), the *History of Florence* (anonymous, 1901) and *The Art of War* (Whitehorne, 1560, the only
  English Gutenberg has; Paul's and Locke's precedent for an old English). 240 units, 2,138 chunks at 290
  words (the token gate's value). Unit dates as written where unpublished in his life (O58): the *Prince*
  1513, the *Discourses* 1517, the *History* 1525; the *Art of War* 1521, as published. *Owner:* "To the
  Readers", his own address after Book VII of *The Art of War*, is a unit; its prose and its figure
  descriptions are kept, the folio references, key and type-drawn figures stripped. *Verification:* three
  rounds, each FAIL (4, 1 and 2 escapes); *owner:*
  fix with no fourth round, every finding refused by mutation, outputs byte-identical. *Profile:* horizon
  1527 at death (K15), `european-early-modern`. *Gate* (rules 17, 19): "law of nations" in the *Discourses*
  (×3) splits `war_and_security`: `war_and_security.envoys`, c. 1517, dated by his own text, takes the term,
  and `law_of_nations` (Grotius, 1625) follows it; nine exceptions; the `trading_shares.mill_shares` summary
  loses "dividends" (a block hit). *Window:* confirmed; misfit `drugs_for_the_mind.chemical` (1527), dated to
  his death year. *Probe:* strata Florence; Livy's history; Roman historiography (a title of another
  author's work, kept: strata clause 9 drops only the figure's own). 12 of 17 terms unmapped.

- **O70 — Figure 22, Thomas Hobbes: corpus, profile and Horizon, by O65's method.**
  **RESOLVED 2026-12-13 (design chat under O65's delegation; owner where marked).** *Corpus:* twelve
  political and moral works in his own English, all from Molesworth's edition (1839–45): *De Cive* in its
  English of 1651, *Leviathan*, *Human Nature* and *De Corpore Politico*, *Of Liberty and Necessity*, the
  answer to Bramhall's *Catching of the Leviathan*, the *Historical Narration concerning Heresy*, the
  *Considerations*, the answer to Davenant's preface, the letter to Howard, the *Dialogue … of the Common
  Laws* and *Behemoth*. Molesworth's *Leviathan* was taken over 3207, whose producer turned the marginal notes
  into lines indistinguishable from text. 126 units, 2,554 chunks at 320 words. Molesworth's references to
  his own volumes and pages are stripped. The *Dialogue* is dated 1666 as written, PENDING. *Verification:* three
  rounds, each FAIL (1, 1 and 2 escapes); fixed with no fourth round under the owner's standing ruling for
  O69, outputs byte-identical. *Profile:* horizon 1679 at death (K15), `european-early-modern`. *Gate:*
  "liberty of conscience" (×5, from his 1647 preface to *De Cive* on) splits `rights`:
  `rights.liberty_of_conscience`, 1647, takes the term, and `natural_rights` (Locke, 1689) keeps its place;
  one exception. *Window:* confirmed. *Probe:* his catalogue records carry one heading, "Philosophy, English
  -- 17th century", so one stratum, a shortfall of 2 recorded (strata clause 5; Confucius's and Smith's
  precedent; Paul's no-probe applies at 0). 8 of 10 terms unmapped.

- **O71 — Figure 23, Benjamin Franklin: corpus, profile and Horizon, by O65's method.**
  **RESOLVED 2026-12-13 (design chat under O65's delegation; owner where marked).** *Corpus:* the
  *Autobiography* from the manuscript text (the Harvard Classics, printed from Bigelow's text), and the
  London *Complete Works* of 1806 (electricity; philosophical subjects; general politics; American and
  moral subjects), every letter or paper by another writer stripped, his answers kept. 168 units, 1,678
  chunks at 300 words; 62 units have no dateline and are PENDING. *Verification:* four rounds, each FAIL (0, 1,
  1 and 3 escapes; a text finding in each round); *owner:* after round 3, fix and one more round; after
  round 4, fix and close, with the Manifest caveat "Part A closed after four verification rounds, each of
  which failed; the fourth round's findings were fixed and proved by mutation, with no further independent
  check." *Profile:* horizon 1790 at death (K15), `european-modern`. *Gate:* six exceptions, among them
  "public library" ×2 (his subscription library, not the free library of 1793; a gap for the class round).
  *Window:* confirmed. *Probe:* 42 of 66 terms unmapped. "Energy" mapped as his own twice, by stem, to
  `energy.energeia` (activity, after Aristotle), while the answers meant the physical quantity: a match across
  senses, not his concept. The tree has no sense for electricity as natural philosophy, his own subject.

- **O72 — Figure 24, William James: corpus, profile and Horizon, by O65's method.**
  **RESOLVED 2026-12-13 (design chat under O65's delegation; owner where marked).** *Corpus:* the books he
  published, psychology to pluralism: *Psychology: Briefer Course* (1892, his own condensation, standing for the
  *Principles*, which is not here), *The Will to Believe*, *The Varieties of Religious Experience*,
  *Pragmatism*, *A Pluralistic Universe*, *The Meaning of Truth*; the posthumous compilations out. 91 units,
  2,555 chunks at 340 words (the token gate's first value), the largest corpus. *Verification:* three rounds,
  each FAIL (1, 2 and 2 escapes); *owner:* fix with no fourth round, outputs byte-identical. *Owner:* horizon
  1910 at death (K15), `global-modern`, which carries `european-modern` and makes seven senses of 1895–1909
  available that `european-modern` alone leaves unreached. *Gate:* "stock market" moves from
  `trading_shares.modern_markets` (1920) to `joint_stock` (1602), his own text of 1892 having it (rule 19);
  "broadcasting" and "environmentalism" spelled (O18), the first also clearing a block hit; two exceptions,
  one his Latin "visa". *Window:* confirmed; his edges in `attention` and `habit` are dated by the
  *Principles* (1890), not in his corpus; `recorded_sound_and_image.recorded_culture` (1895) runs from cinema
  to "podcast" under the label "Recorded and digital media", a sense to split in the next class round.
  *Probe:* 9 of 11 terms unmapped.

- **O73 — The final four, measured: the roster of twenty-four is built.** **RESOLVED 2026-12-13 (design
  chat; O65's measures).** *Escapes on first verification:* Machiavelli 4, Hobbes 1, Franklin 0, James 1
  (pair 4: 0 and 0). *Verification rounds:* no figure passed one; every loop ended at the three-round
  stop rule (Franklin at four, by the owner), fixes after the last round proved by mutation only. The third
  statement in `chunk.py` from the first build (O68) did not end the regress: each fresh verifier aimed one
  input further back and found a guard whose expectation the build also read. A verifier found the kept text
  wrong in 6 of 13 rounds, four of them Franklin's. *Part B:* one tab for the four, no stop; the gate 0 hits
  across 24 figures, 39 excepted; 24 mutation rows, each returning exactly the hits its fix settles; one pin
  moved (the pack-cite fixture's sources hash). Shakespeare gains `envoys` and Descartes
  `liberty_of_conscience` as available; "stock market" leaves the breach terms of the 13 figures from 1602
  to 1919. *Probes:* 50 live calls, about $0.020 (`traces/20261213T191820Z-f0c6` to `…192319Z-7d50`). Claude's
  predictions, sealed from the strata (salted, `a1b8f94d…`), scored 3 of 6: right that Hobbes's, Franklin's and
  James's unmapped shares pass 0.5; wrong that Machiavelli's historical strata would keep his under 0.5 (0.71)
  and be the lowest (Franklin's, 0.64, was), and wrong that no term would map to a figure's own senses
  (Franklin's "energy", by stem across senses). As in pair 4, the generator turned every stratum, historical
  ones included, into an applied modern question. *Banked for the kit:* a statement of the kept text that
  `chunk.py` does not share with the build; `leak_guard` fed paragraph by paragraph; the `date_label` check
  Kant's and Nietzsche's recipes lack.

- **O74 — The roster of twenty-four, live: cast steering's checkpoint met.** **RECORDED 2026-12-13.** Eight
  questions from a fresh Gemini chat with no project context. It was told to spread them across areas of life
  and to avoid the themes of the 24 questions already run. The owner sealed the set
  (`heldout/questions_9_roster24.txt`, `0c3c74f4…`). Each was run once by Claude Code with `--scripted-answers`
  at `c89aeb0`: `20261213T202306Z-3915`, `…203021Z-46b1`, `…203732Z-2a2b`, `…204533Z-4671`, `…205254Z-88da`,
  `…210025Z-926a`, `…210802Z-bb62`, `…211456Z-b3b9`; 516 calls, about $0.336. *Offline first:* `--prepare`
  built vector caches for 15 figures, figures 10 to 24, none of which had one. `--check` loads every
  figure without building, so it could not pass, and no live deliberation could start, from the day figure 10
  joined the roster: these are the first live runs in which figures 10 to 24 could be cast.
  *Routing:* all eight token-ring (scores 5 to 10). *The cast moved with the question:* 16 of 24 figures cast at
  least once, no two casts the same, the most-cast Hume and Nietzsche at 4 of 8. Eight figures were never cast:
  Darwin, Confucius, Austen, Marx, Marcus Aurelius, Machiavelli, Descartes and Shakespeare. The near-miss rationales name what each figure's
  returned passages hold (Hobbes on pardoning injury, Douglass on the Freedmen's Bank, Nietzsche on resentment):
  O40's corpus search, live at full roster. No `would_reject`, `gate_not_applied` or `no_viable_panel`. *Round
  1:* all 32 turns grounded, each citing passages. *Outcomes:* seven complete, with dispositions
  `recommended_conclusion` ×5 and `balanced_split` ×2, Groundedness 0.58 to 0.86, and the Detective's hard
  findings 4 (ecosystem against poverty), 1 (dual-use science) and 0 elsewhere. One run failed at the Editor
  (`3915`, check 3): it listed Smith's evidence ids with one id that Smith never cited (`as-tms-p2-s2-c1-005`
  for `as-tms-p2-s1-c4-002`). The check is seen firing live; the run was not re-run; carried to the Editor's
  next revision (M9). *Claude's predictions,* sealed before the questions existed (`eac991d9…`, salt
  `073c9724bc477408e5fa651442ebcef6`): 6 of 6 held. At least 14 figures cast (16); none in more than 5 runs
  (4); at least 2 of the final four cast (James 3, Franklin 1, Hobbes 1); at least 3 figures never rated
  strong on any dimension (Austen, Marcus, Descartes: exactly 3); at least 6 token-ring (8); figures rated
  strong grounding at least 90% of their round-1 turns (100%). The bands were wide; P5 and P6 restated history.
  *Phase 9's checkpoint:* its trace evidence (the selected four differ by question, with near-miss rationale
  that holds up) is shown. Phase 9 stays open for the Persona Dossiers (O75).

- **O75 — Persona Dossiers: the generation method and the regeneration policy (E1's OPEN items).**
  **RESOLVED 2026-12-13, as design (owner where marked); nothing built.** *Why:* every figure runs on the
  shared stand-in (K2); the rings converge in frame (L10). *The trap:* a dossier writer knows the figure's
  reputation, and an unchecked dossier injects it on every call. *Decided:* the writer works blind, on
  anonymised passages, and every claim cites the figure's own passage ids (owner). The writer is a stronger
  model than Luna (owner): `gpt-6.2-sol` (H3, re-checked 2026-12-13, $2/$10 per 1M tokens). If the pilot's
  unsupported share is high, the same frozen sample goes to `gpt-6.2-astra`, one variable at a time (H1). A
  blind verifier from another family (Claude) checks each claim against its passages, scores sealed; failing
  claims are cut, never rewritten; the owner reads the pilot three (owner). Before dossiers enter live runs, an
  A/B on frozen questions: the stand-in alone against the stand-in plus the dossier, on voice convergence,
  Groundedness and the Detective; adopt unless grounding drops (owner). A pilot of three figures of different
  shapes (Marcus, Plato, Douglass), then the other 21. A dossier is pinned to its corpus's chunk hash and goes
  stale only when the corpus changes. *Rejected:* the writer told who it is; Claude writing them; Luna as the
  writer (owner); the owner reading all 24; adopting without an A/B; regenerating on every prompt change.
  Design record: `claude/dossier-design.md` (project).

- **O76 — Persona Dossiers: the tooling, built offline (stages 1 and 1b).** **RECORDED 2026-12-14.** No model call,
  and no figure prompt changed.
  - **Built:** `scripts/dossier.py` (`sample`, `compose`, `write`, `check`, `packet`, `render`); the writer role
    `dossier_writer` (`gpt-6.2-sol`, effort `high`); and the writer prompt `prompts/dossier_writer.md`, frozen at
    this commit (`dedf81a6…`). Sample files hold corpus text and stay in each figure's gitignored `data/`.
  - **The sample:** up to 60 passages, shared across a figure's works by size, spaced evenly within each, every
    work represented. It is deterministic: two runs byte-identical for all 24.
  - **Redaction:** capitalised roster name stems become `[name]` (diacritics folded, so "Tzŭ" is caught), and titles
    of two or more words become `[work]`. Blindness is partial and the prompt says so.
  - **The writer's sections:** logos, ethos, pathos, development and tensions. Each section's minimum is 0, with at
    least 6 claims in all; each claim cites at least two passages. Where the writings are fiction, drama, dialogue
    or recorded sayings, the author is described through how the work is made, never a character's manner.
  - **Eight checks on the writer's output**, plus a guard on our own input to the writer and two on the rendered
    block. The selftest passes 37 of 37; every guard was shown firing by a named mutation, and three mutations
    were aimed at inputs a guard takes from an earlier stage (O68).
  - **Two flaws found and fixed before any call:**
    - *Fixed minimums.* 3–5 claims per section would push the writer to invent for authors not writing in their
      own voice; the owner's question on Austen exposed it.
    - *The sampler covered only the earliest works.* It went round-robin over units in date order, so Austen's
      sample was all *Pride and Prejudice*, Hume's all the *Treatise*. This was found by the design chat in stage
      1's numbers, not by the tab.
  - **Recorded, not changed:**
    - common words lost to capitalised name stems (Jung's "Sun", verse lines opening "Suns" and "Saints");
    - Shakespeare's "Will" puns, which the stem `william` can't see;
    - "Emma" kept as a single-word title;
    - short titles in reading rules.
  - **Review by voice (owner),** replacing O75's "the owner reads the pilot three":
    - *own voice* (13 figures): code checks and blind verification;
    - *own voice with mediated parts* (Nietzsche, Hume, Machiavelli, Franklin, James, Marx): the owner reads the
      claims resting only on the mediated part;
    - *not own voice* (Plato, Shakespeare, Austen, Confucius, Sun Tzu): the owner reads every dossier.
  - **The pilot:** Marcus, Douglass, Plato, Austen and Shakespeare (owner).
  - Design record: `claude/dossier-design.md` and `claude/dossier-stage1.md` (project).

- **O77 — Persona Dossiers: the pilot of five, live; the render trims to the cap.** **RECORDED 2026-12-14.**
  - **Live:** five `dossier_writer` calls (`gpt-6.2-sol`, effort `high`), one each, none re-run: Marcus,
    Douglass, Plato, Austen, Shakespeare. 90 claims, $0.443, 80–124 s a call; all five passed the eight
    checks.
  - **Blind verification (Claude),** sealed before the owner read: 86 supported, 4 partial, 0 unsupported.
    Seal `c6d18c95…`, salt `92f136da3fabd81d3605ba650d5de546`, over the five verdict files concatenated
    in figure-id order.
    - *Own voice:* Marcus 17 of 17, Douglass 21 of 21.
    - *Not own voice:* all four partials. Plato T02 stretches a figure of speech into a claim about
      poetry; T03 adds a clause its passages do not show. Shakespeare P01 and P05 rest on facts the
      cited passages do not contain ("daughter", "rival's escaped son"): the model's knowledge of the
      plays. Role labels that carry no weight ("prince", "ensign") were scored supported.
    - No claim gave an author a character's view or manner.
    - The writer stays on Sol: the agreed trigger for testing `gpt-6.2-astra`, a high unsupported
      share, was not met.
  - **The cap.** The writer may return 21 claims of up to 40 words; the render refuses a block over
    600 words. Douglass (692) and Austen (633) were refused: the guard's first live firing, and a check
    narrower than the prompt it follows. Owner decision: keep 600, and trim by a fixed rule.
    - *The rule:* while the block is over 600 words, remove from the section with the most kept
      claims (a tie to the earlier section) the claim citing the fewest distinct passages; then the
      longer claim; then the later in the writer's list. Each cut claim records `reason`: `verdict`
      or `cap`.
    - *Trimmed:* Douglass L5, E5, P1 (591 words); Austen L5 (595). The order was checked by hand
      against the packets; in both, the first cut was decided by the last tie-break.
  - **Austen's development claim** contrasts her 1813 and 1817 passages. *Northanger Abbey* was
    published in 1817 and written in the 1790s, so the contrast reflects the date rule, which dates by
    publication. Kept, and recorded as the date rule's misfit (as O49).
  - **The owner's reading:** all five accepted as rendered.
  - **Review for the remaining nineteen (owner),** amending O76: no questionnaires.
    - *Not own voice* (Confucius, Sun Tzu): the owner is shown the numbered claims and answers
      "fine" or the numbers to flag.
    - *Own voice with mediated parts:* the same, for only the claims resting solely on the mediated
      part.
    - *Own voice:* blind verification, sealed; no owner reading.
  - Design record: `claude/dossier-stage1.md` (project).

- **O78 — Persona Dossiers: the other nineteen, live; a breach term cuts its claim, not the figure.**
  **RECORDED 2026-12-14.**
  - **Live:** nineteen `dossier_writer` calls (`gpt-6.2-sol`, effort `high`), one each, none re-run;
    $1.691. Eighteen passed the eight checks. Mary Wollstonecraft's was refused by rule 4 (no breach
    term): one claim, P2, carried "deflate", matched by stem to a breach term.
  - **The breach cut** (design chat, in the cautious direction; built offline in P9-D_09). Rule 4 now
    removes the offending claim before the other rules are judged; every other rule still refuses the
    whole output, and counts are taken after the cut, so a cut cannot carry a figure under the
    six-claim floor unnoticed. A cut claim records `reason: breach`, `verdict: null` and the matched
    surfaces, comes first in `cut`, and never reaches the verification packet. Wollstonecraft's raw
    output was kept and re-checked, not re-written: `check passed · 19 claims · breach-cut 1 (P2)`.
    - *Proof:* selftest 48 of 48; four mutations (whole-output refusal restored; counts before the
      cut; the cut claim left in the packet; `reason` set to `verdict`) each failed its own cases and
      was restored by hash. One change outside the brief: the selftest's `refused` helper crashed
      instead of reporting a FAIL under the first mutation, and was given a default. All 24 raw writer
      files kept their hashes.
    - *The gap, recorded and not changed:* P2 uses "deflate" in its ordinary sense (ridicule lowering
      pretension). A stem match cannot tell the senses apart, as with O49's name stems; the claim stays
      cut.
  - **Blind verification (Claude),** sealed before the owner read: 340 claims, all supported. Seal
    `f85a7d24e5d5423608bb139e0e84dd67ef65c453d408f64e1b8f329b6546c13b`, salt
    `4bac5f67e885d9c243a00d12b0df9db5`, over the nineteen verdict files concatenated in figure-id
    order. One reader. Confucius and Sun Tzu, the two not writing in their own voice, had no partials,
    unlike Plato and Shakespeare in the pilot.
  - **Render:** all nineteen written, none refused; 488 to 600 words. Eleven claims cut by the cap
    (Nietzsche three; Smith, Aristotle, Franklin, Jung, Confucius, Hume, Descartes, James one each),
    one by breach, none by verdict. The design chat re-derived every cap cut from the trim rule: all
    match; three were decided by the last tie-break (Confucius, James, Nietzsche's first).
  - **The owner's reading** (classes as O77), on Claude's recommendations:
    - *Not own voice:* Confucius and Sun Tzu accepted as rendered.
    - *Mediated-only claims:* Franklin P1, Hume P4, Nietzsche T2, Machiavelli E3, James T2 kept; each
      describes the author through how the work is made. Marx had none.
    - *Confucius's framing:* every claim reads "you show/let/have the Master …", which makes the figure
      the compiler of his own sayings. Kept; the A/B watches for Confucius speaking of "the Master" in
      the third person, and his dossier is dropped on that evidence. *Rejected:* rewriting claims (the
      render is a fixed template with no rewriting).
  - **Recorded, not changed:** claim ids follow no one scheme (`L1`, `logos-1`, `PTH1`, `PA1`); the
    check does not constrain them and they never reach a prompt. The runnable command form is
    `python -m scripts.dossier`.
  - All twenty-four dossiers are written and accepted. Next: the A/B, with the dossier slot in the
    figure stand-in and a dossier-echo measure fixed before the runs.
  - Design record: `claude/dossier-stage1.md` (project).

- **O79 — Persona Dossiers: the A/B, built offline; its rule fixed in code before its questions.**
  **RECORDED 2026-12-14.** No model call. *The question:* does a figure's dossier make its answers more
  or less grounded?
  - **Two arms on one Host decision:** D0, the stand-in alone; D1, the stand-in plus the dossier.
    Named apart from 3c's condition A/B, which still means the own-era Horizon block.
  - **The prompt.** The stand-in's first line ("STAND-IN PROMPT — … Not a Persona Dossier …") was
    removed: `fill_prompt` formats the whole file, so it had reached every figure since Phase 2, and in
    D1 it would have contradicted the dossier beside it. A `{dossier}` slot before the lived-years line
    carries, in D1, one framing sentence (the notes describe how you reason, drawn from your writings
    by a reader who did not know your name; they are not evidence: rely only on passages you have
    opened) and the rendered block. `figure_standin.md` `51e0345b…` → `c44a5624…`; the twelve
    filled-prompt pins in `choir_probe` moved with it. D0 is the default everywhere, and for all 24
    figures its prompt equals the prompt from the previous template minus that line. D1 refuses,
    before any model call, a missing dossier or one whose corpus hash is stale; it never falls back to
    D0. The ring prompt is unchanged.
  - **The harness.** `run_deliberation --host-only` runs the Host and stops; `--replay-host RUN --arm`
    runs the Choir, the Editor and the Detective from that frozen decision. A replay makes no Host call:
    it re-emits the source's Host events except `round_trip` (Claude Code's catch: copying those would
    show calls the replay never made, and count the Host's cost again in every replay), then
    `host_replayed` with the hashes of what it rebuilt. `scripts/dossier_ab.py` drives the runs (Host
    once per question; then D0 and D1, two samples each, in a fixed order, two at a time; resumes, never
    re-runs; stops on three failures in a row or a $3 cap) and reports.
  - **The measures:** Groundedness (Detective); dossier echo (a four-word run, with at least two content
    words, shared by a turn and its figure's dossier, read in the first person, and found in nothing the
    turn received but its instructions; D0 never saw the dossier, so D0 is the chance floor); hard
    findings; Confucius speaking of "the Master" outside his opened passages; voice convergence,
    reported, never a gate.
  - **The rule, in code.** Adopt unless: (1) D1's pooled Groundedness is below D0's by more than D0's
    own sample-to-sample spread; (2) D1's share of echoing turns exceeds D0's by more than 0.10;
    (3) per figure, more than half its D1 turns echo: that figure loses its dossier; (4) D1's hard
    findings exceed D0's by more than D0's own spread; (5) Confucius in the third person: his dossier
    goes. More than 4 of 32 runs without a Detective output: `insufficient`.
    - *Rule 4 as first designed could never fire:* it matched a hard finding against dossier wording,
      but a hard finding is an unbridged breach term and every dossier was breach-checked. The design
      chat's error, reported by Claude Code; replaced by the count above.
    - *Recorded, not changed:* rule 4 compares arm totals, so arms that lose different numbers of runs
      to exclusion are compared unevenly.
  - **Proof:** `dossier_ab_probe` 27 cases; 16 mutations, each failing its own cases and restored by
    hash; every other offline probe at its count before. `ring_run_probe` case 18 now runs a D1 ring
    and checks that the dossier never reaches the Editor's input (its old check had become vacuous with
    the removed line). `failure_probe` #25 failed once and passed on three reruns: round-1 lanes racing
    to the cap, O17's race, already carried to Phase 11.
  - **An incident:** a shell-quoting slip in the tab started four real deliberation runs. The offline
    guard sent the Host's first call to a dead address: zero round trips, no spend. The traces were
    deleted.
  - **Next:** eight questions from an outside model with no project context, written after this commit;
    then 8 Host runs and 32 replays, each once.
  - Design record: `claude/dossier-ab-design.md` (project).

- **O80 — Persona Dossiers: the A/B live; adopted for 23 figures, Confucius not. Phase 9 closes.**
  **RECORDED 2026-12-14.**
  - **The live stage:** 8 host-only runs, all `proceed` (one hub-and-spoke, seven token-ring), then 32
    replays, each once, none re-run; $1.035 against the $3 cap; 2 h 14 min. Questions from an outside
    model with no project context (owner-supplied), written after O79's commit, unedited
    (`heldout/questions_9_dossier_ab.txt`); the runs in `heldout/dossier_ab_manifest.json`. One replay
    failed at the Editor (q8 D1 s1: a citation written as `fn-eh-clever-028/fn-eh-clever-028`, check 6)
    and was excluded: 1 of 32.
  - **The answer: the dossier changed nothing measured.**
    - Groundedness: D0 159/206 = 0.772; D1 165/215 = 0.767; the band, D0's own spread, 0.121.
    - Echo: 0 of 232 D0 turns; 1 of 216 D1 turns (Confucius reusing "support without reverence does
      not"); one more in the excluded run (Aristotle, "judge the particular case").
    - Hard findings: D0 5, D1 2; the band 0.375.
    - Round-1 convergence, meaning / phrasing excess: D0 0.0188 / 0.0090; D1 0.0199 / 0.0099. The
      hoped-for gain did not appear.
    - Each D1 run's dossier hashes were checked against its `dossier_arm` record: the dossiers reached
      the figures and were almost never repeated.
  - **The rule's verdict: adopt, Confucius losing his dossier by rule 5** (owner, on Claude's
    recommendation). "Adopt" means no harm found, not benefit shown.
  - **Rule 5 fired on a habit, not on the dossier.** Confucius spoke of "the Master" outside his opened
    passages 60 times in his 16 D1 turns, and 55 times in his 16 D0 turns: the stand-in narrates a
    corpus of recorded sayings in its compiler's voice, with or without a dossier. The rule had no D0
    comparison, a check narrower than its purpose. Applied as written, in the cautious direction.
    *Rejected:* keeping his dossier on the D0 evidence (reopening a frozen rule after its results).
    *Recorded:* the narrating habit, for the deliberation view (Phase 10) and not-own-voice figures.
  - **Claude's predictions,** sealed before the runs (seal `dd674476…`, salt
    `3deb0089c41fd17d2d680d5b0faba0c6`, `claude/dossier-ab-predictions-sealed.md`): 6 of 10 held (the
    Host's routing, grounding within the band, rule 4 silent, Confucius cast, exclusions, cost). The four
    about the dossier's influence failed: heavy echo, rejection by rule 2, a figure lost to rule 3, and
    lower convergence. Claude expected too much influence; there was almost none.
  - **Recorded, not changed:**
    - Confucius's three hard findings ("values", "valuing"), in both arms, read as the ordinary verb
      matched by stem to a modern sense: O78's "deflate" gap again.
    - Locke's "caregivers", twice, in a D0 run: a modern word with no dossier involved.
    - The Editor's doubled citation id, a new failure shape: for the next Editor revision (M9).
  - **Adoption, built offline** (P9-D_14):
    - `dossiers/ADOPTED.json` pins each adopted dossier's rendered block by SHA-256; the 14 adopted
      figures cast in the A/B match the hashes their runs recorded.
    - A third arm, `adopted`, is the default of a plain deliberation run. A listed figure gets its
      pinned dossier; one that is missing, stale or altered refuses before any model call. Any other
      figure gets none, and its file is never read. `dossier_arm` records a hash or null per figure.
    - D0 and D1 are unchanged, so O79's replays reproduce. `dossiers/confucius.json` is kept,
      unchanged.
    - `dossier_adopt_probe` 7 cases; five mutations, each failing its own cases, restored by hash. The
      A/B report now prints ratios as raw counts (`165/215`, not `33/43`).
  - **O17's run-cap race, fixed** (carried to Phase 11 until now). The new default's timing made
    `failure_probe` #25 fail every time: when several round-1 lanes hit the cap together, `run_lanes`
    raised whichever finished lane it met first in an unordered set, and left the others' exceptions
    unread. It now reads every finished lane's exception and raises the one the trace recorded first.
    `failure_probe` 70 of 70 in ten runs, with a new case that forces the bad order; restoring
    set-order selection fails both cases. "Task exception was never retrieved" no longer appears.
  - **Next, before Phase 11 freezes its set (owner): a tree-enrichment pass,** after Phase 10. Its inputs,
    in order: the unmapped Oracle lookups of these 40 runs (blind questions, extracted by code); the
    banked candidates (round 3's one-sided senses, Mill's re-terms, the stem false positives); then a
    fifth class round on a register not yet sampled, sized by what the first input shows.
  - **Phase 9 is done:** twenty-four figures built, cast steering choosing among them (O74), and each
    figure's dossier written, verified and tested live, adopted for twenty-three.
  - Design record: `claude/dossier-ab-design.md`, `claude/dossier-ab-predictions-sealed.md` (project).

---

## Q. Phase 10 — the page you ask from

*(There is no section P: the phase's build stages are tagged "P10-…", and an entry called P10 would be
mistaken for one.)* Written 2026-12-17 from the commits named, each checked against the code.

- **Q1 — One way to draw a run.** **RESOLVED 2026-12-15** (`c4263f4`, `e763363`, `736c184`). Code folds
  the trace into a view, and the page only draws it: a live run, a finished one and a step back all go
  through the same fold. The live stream carries run id, sequence number and type, never an event's
  contents. One run at a time, and only after the same check the command line makes. Closing the page
  stops the run. *Rejected:* sending events to the page as they happen (two ways to build a view).
- **Q2 — Lines no model wrote.** **RESOLVED 2026-12-15 to 12-17** (`f4f21de`, `62b2e66`, `7eccf86`,
  `1164fbc`; amends K23). Arrivals, lead-ins and sign-offs are chosen by code, for display only, and
  reach no model. Where a figure has a fitting line in its own books it is used, in quotation marks
  with its source, each checked word for word. Every figure greets on arrival, 14 in their own words.
- **Q3 — Figures stay in memory** (`e763363`; amends K9). Loaded once while the program runs, with their
  files hashed at every use. 120 real searches were identical fresh and kept.
- **Q4 — Two turns that should not have been lost.** **RESOLVED 2026-12-15** (`47f3155`; extends L9,
  amends K9). A grounded turn may also say what its texts don't settle. A busy server is retried up to
  three times, at 5, 15 and 40 seconds; a timeout or a dropped connection once.
- **Q5 — One file the identity scan doesn't open** (`3207fbd`; amends G8). The vendored mermaid library
  contains a listed term by chance. Its contents are skipped only at its recorded hash, and the scan
  says so each time.
- **Q6 — The asker chooses the length.** **RESOLVED 2026-12-16** (`c30c525`). One paragraph (the
  default), three, or a short essay. A level is a ceiling; only the Editor is told it. *Evidence:* 17 of
  18 answers valid on six saved inputs; Groundedness 0.79 at one paragraph, 0.67 at three, 0.58 for an
  essay. The owner, blind, preferred the new one-paragraph answer in three pairs of six: no worse, not
  shown better.
- **Q7 — The later rounds run on Terra.** **RESOLVED 2026-12-16** (`f23351b`; by H1's rule; amends N2).
  With a false sentence planted in another figure's turn, figures objected in 0 of 16 turns on Luna as
  it was, 2 to 10 with other wording or more effort, and 14 on Terra at low effort. None objected on a
  clean turn. The pass mark, set beforehand, was 12. The run cap went from $0.20 to $0.50. *Not shown:*
  that real debates change. *Seen since:* fifteen debates, one challenge.
- **Q8 — Ledger version 3** (`f23351b`). The Editor's own conclusions and statements about the debate are
  classes of their own, beside Groundedness and never in it. Not comparable with earlier versions.
- **Q9 — Three rounds, not four; agreement is a finding.** **RESOLVED 2026-12-17 (owner)** (`7eccf86`;
  amends L3). In the three chats of five that reached a fourth round, it brought no new passage and no
  change of position. Nobody is pushed to disagree. *Rejected:* giving figures a side.
- **Q10 — The Researcher** (`7eccf86`, `9e8a911`; qualifies H4). It is told the date and asked for recent
  evidence: newer sources on two of three saved inputs, too few to say how often. A slip in its form no
  longer ends a chat: code drops what can't be trusted, always giving the figures less, and records it.
  *Why here only:* a chat had died on one.
- **Q11 — The report says what it found.** **RESOLVED 2026-12-17** (`9e8a911`, `462e577`, `1ac5f95`). It
  opens with what needs a look, in fixed wordings chosen by code. "Claims" became "Groundedness". Cost
  is green to $0.20 and red above $0.30. It says who moved in any round, by their own account, since
  code doesn't check a change of mind.
- **Q12 — The choice of four is shown as it happens** (`1164fbc`). Only the Host's cast call streams, and
  only its progress: no rating is shown before the end, and nothing from the stream reaches a model.
- **Q13 — A challenge nobody could answer** is `no_turn_left`, not ignored, and the Editor is told what
  that means (`9e8a911`). *Open:* whether to give a right of reply after the last round.
- **Q14 — Two casts.** **RESOLVED 2026-12-17 (owner)** (`462e577`; amends the rule against overriding the
  cast). The Host names a second four after its first, and the asker picks one. They never name a
  figure, no model is told there was a choice, and the Host is judged on its first. *Evidence:* over 32
  calls, two choices from the old prompt shared 3.25 of four figures and an old and a new one 3.27.
- **Q15 — Run ids end in eight characters, not four** (`1ac5f95`). Old ids still work.
- **Q16 — The Detective is shown what each figure was told.** **RESOLVED 2026-12-17** (`1ac5f95`). Ledger
  version 4 adds each figure's edition note, reading rule and dossier. *Evidence:* 12 of 12 old plants
  and 8 of 8 new (version 3: 12 and 7); neither of two planted lines the figure had been told (version
  3 reported both). The plants and the prompt have one author, so it's an upper bound.
- **Q17 — A question about the panel is asked of "each thinker".** **RESOLVED 2026-12-17** (`1ac5f95`).
  *Tried first and taken out:* keeping "you", which failed its fixed test. The second passed, 18 of 18
  with one stray in 30. *Then found in the one whole chat:* in round 1 three of the four figures took "each
  thinker" to be other people. The test had checked only the Host's wording. 
  *A line for figures, first try:* with it 3 of 12 opening turns still misread, without it 11 of 12; the
  rule allowed 1, so it came out. *Second try* (P10-J_17), a line that says "each thinker" means the figure: over 12 opening turns on new questions each, it misread in 0, the first line in 2 and no line in 11, so it stays by the rule's first part (at most 1 of 12).
- **Q18 — Four more figures.** **RESOLVED 2026-12-17 (owner; reopens the roster of twenty-four).**
  Montessori, Murasaki Shikibu, Nightingale and Goldman, making 28: after Phase 10, before Phase 11
  freezes its set. *Why:* the roster is 22 men and 2 women, and in fourteen chats women got 5 of 56
  first-choice seats.
- **Q19 — The docs: a short set that is rewritten, and a notebook that isn't.** **RESOLVED 2026-12-17
  (owner; replaces I1's layout).** Eleven plain pages say what is true now. This file and the Build Plan
  stay as the record. *Rejected:* patching the old pages; rewriting this one.
- **Q20 — The architecture page and the books command.** **RESOLVED 2026-12-17** (P10-J_15). `docs/built/`
  draws every part, AI models above the line and software below; its numbers are filled from the code, and
  a script refuses it when they no longer match. `scripts/build_books.py` builds every figure's books on a
  fresh clone: all 24 matched their hashes from copied texts, and two were fetched for real. The kit still
  holds no network code (K14): each fetch is the figure's own `fetch.sh`, and only a person runs it.
- **Q21 — Three of the four built; Murasaki's corpus waits for her world.** **RESOLVED 2026-12-18 to 12-19**
  (design chat, under the owner's delegation of 2026-12-18; P10-F25 to F28). Montessori (1952,
  `global-modern`), Nightingale (1910, `european-modern`) and Goldman (1940, `global-modern`) are built:
  corpus, Horizon, window, probe. Murasaki Shikibu's corpus is built (part A); her horizon is 1010, by her
  text (O13), and her Horizon waits for the tree pass, because her tradition, `japanese`, is a new column
  researched to her date on Japanese sources, not inheriting `chinese` (owner, 2026-12-18). Four BUILD
  tabs ran in parallel, each verified by fresh subagents, capped at two rounds; Nightingale passed round 2,
  the other three closed at the cap with their findings fixed and proved by mutation. Gate: 27 figures,
  0 hits, 45 excepted (6 new, each a phrase used in its own era's sense). Machiavelli's Oracle epoch says
  Tuscany, not Florence, so Nightingale's name stem meets no Oracle text (O49). Probes: 40 calls, $0.016;
  unmapped shares 0.85, 0.68, 0.50; six of eight sealed predictions right, the two wrong ones on which
  lineage and which figure. *Rejected:* Nightingale under `global-modern` (James's tradition rests on a
  part in the science of the 1900s that her world did not have); Murasaki's Horizon before her column.
- **Q22 — Dedications: an inscription goes, an argument stays** (design chat, 2026-12-18; reads rule 6
  with rule 15). A dedication addressed to a person is stripped to its unit title (James's, Montessori's);
  a dedication that is a piece of writing arguing its own case is kept as a unit (Wollstonecraft's,
  Nightingale's to "the shade of Socrates' Mother"). Two tabs had read the same rule two ways.
- **Q23 — Verification is capped at two rounds** (design chat, 2026-12-18; amends the method's three, on
  O73's banked lesson). After round 2 a tab fixes the findings, proves each by mutation and closes with a
  Manifest caveat; a fix that changes kept text gets one scoped look by a fresh verifier, reported and not
  looped (Franklin's precedent).
- **Q24 — Presence for the three built women; counts read from the roster** (P10-F29, 2026-12-19). `57f6752` built
  Montessori, Nightingale and Goldman without what the other 24 have in the view: on `main`, `view_probe` failed 7 of
  79 cases, and the Host could already cast them (an empty dossier slot, no picture). *Counts:* every count of the
  roster in code now reads the roster's length (view_probe, host_probe, `view.html`, the About pane's grid,
  built_map's selftest, dossier_adopt_probe), shown in a 26-figure copy and by three mutations. *Found:* view_probe
  case 76 assumed an even roster: reversed, an odd roster keeps its middle figure in place, and the page's guess at
  the Host's order then lit the wrong faces; the test now rotates by one. The page's guess is unchanged and can
  mislight when a Host not following the roster writes the roster's next figure: display only, banked for Phase 11.
  *Dossiers:* three `dossier_writer` calls, $0.281; checks passed (19, 19 and 20 claims, no breach cut); blind
  verification by Claude, sealed (`ff77ceb1…`, project note `four-women-dossier-seal`): 57 supported, Goldman's D2
  partial and cut. Adopted by O80's rule; no new A/B. *Phrases:* P10-E's miner, P10-H's rules, one line per kind,
  approved by the owner, with one rule added: only the figure's own words (quoted speakers are out: Goldman's
  playwrights, Montessori's children and visitors; a figure's own characters still count, as Shakespeare's).
  Montessori has no greeting in her books, so hers is scripted; Nightingale never retracts, so her `changes` keeps
  the plain line. *Pictures and bios* drawn in the design chat, approved by the owner. *Recorded, not changed:* the
  dossier's `title_lists` cuts a title at its first comma (Goldman's "The Individual, Society and the State" becomes
  "The Individual"); `runbook --selftest` copies `.env` into its temporary tree. Murasaki's presence comes with her
  roster entry after the tree pass; the pages move to twenty-eight then. The owner re-pinned view_probe's phrase and
  greeting hashes (and its count, 148 to 188) for the approved lines.
- **Q25 — The tree pass: a `japanese` column, eleven lineages, Murasaki's Horizon held** (TREE-01 to TREE-14,
  2026-12-19; design chat under the owner's delegation of 2026-12-18). *Inputs:* every unmapped Oracle lookup,
  refusal and unbridged term of 476 live runs (TREE-01: 276 groups), the banked candidates, the three women's
  probes, and a fifth class round. *Round 5:* 30 practical-decision questions from a model with no project context,
  the held-out ten fixed by the prompt's hash before any question existed; 30 live runs, $1.55. Nine ended at the
  Host (`clarification_unresolved`: a scripted "nothing to add" cannot supply a practical question's facts) and one
  failed when the Host's second triage broke its contract (`HostTriageInvalid`), not re-run. Only grow-tagged items
  fed the tree; the design chat had seen held-out themes. *Research:* Claude's three parts sealed first; one blind
  verify by two fresh readers (the `japanese` column; the candidates), then a fresh term reviewer; all five plants
  caught (written by the designer: an upper bound, not a catch rate). Settled by rule: both readers → kept, at the
  later date and the lower confidence; one reader, or two traditions → out. *Result:* tradition `japanese`
  (Japanese court and learning, c. 550–1100; inherits nothing), researched in every lineage; 11 new lineages (sleep
  and dreams, broadcasting, pornography, wages, slowing ageing, populism, Judaism, unobservable entities, nursing,
  infection control, socialism and communism); 152 → 163 lineages, 488 → 598 senses, with 2 re-dates and 6
  splits. Out, though the probes asked for them: sleep and memory, safe staffing, Soviet dissidents (one reader
  each). *Gate:* the first dry run found 901 hits and 45 block hits. Three terms stemmed onto ordinary words
  (`populism`, `socialism`, `unobservables`); figures used older senses of new terms (Hobbes's articles of faith,
  Marx's productivity and imperialism, Douglass's tuition fee in bread, Fluellen's "porn" for born); and Waley's
  plain English met ancient senses Murasaki's tradition does not carry. Fixed by K4 (re-term or drop; her own senses
  take "Buddha" and "wet nurse"), block hits reworded, one exception (Jung's "pornographic", O54). A summary naming
  "David" carried Hume's name stem into Oracle-bound text: the runbook caught it, the gate cannot; reworded. Final
  gate: 0 hits and 0 block hits, 27 roster figures. *Murasaki:* her Horizon (1010) compiles and gates clean (42
  available, 443 beyond, 113 unreached, 40 edges; 38 exceptions for Waley's plain words) but is held out of `main`
  until her roster entry and presence, so that `main` holds no figure without a picture; gate exceptions require a
  roster figure. *Measured:* of TREE-01's 139 unmapped groups, 47 now map (6 before); of 120 refusals, 70 (42). The
  held-out share stayed 12 of 12: its four questions' concepts were not grown, by the rule. *Found:* the Oracle
  lookup ignores spelled terms (O18 governs breach matching only), so "values" maps to price theory as before;
  banked as a code question.
- **Q26 — Murasaki joins: the roster is twenty-eight** (P10-F30, 2026-12-19 to 12-20; design chat under the owner's
  delegation). *Roster:* handle "Feeling"; short name "Murasaki" (Shikibu was a court title); `IDENTITY_STEMS`
  `murasaki`, `shikibu`. *Horizon:* her held files restored; the recompile matched the held hash byte for byte; 38
  exceptions appended (84 across 15 figures); gate 28 figures, 0 hits, 0 block hits; window identical to the held
  one. *Presence:* the picture approved by the owner; the bio blind-checked by a fresh reader (three claims, all
  supported at 1010); twelve lines in her own or her characters' words, approved by the owner (three from the
  diary; `builds_on` and `holds_with_more` keep the plain line: their only candidates opened a chunk, so the
  speaker was not in the passage); her greeting is the diary's "So in spite of my better desires I am here".
  view_probe re-pinned for the approved lines (188 → 200). *Dossier:* one `dossier_writer` call, $0.078; check
  passed, 14 claims, none cut for a breach; development empty (every unit is dated c. 1010); blind verification by
  Claude, sealed (`02ed8196…`, project note `murasaki-dossier-seal`): 14 supported; adopted by O80's rule. *Probe:*
  strata Japan -- Court and courtiers; Man-woman relationships; Princes -- Japan; 15 calls, $0.0072; unmapped
  27/42 = 0.64; one exact mapping (`email`, beyond); sealed predictions 3 of 6 (`16b73250…`): the questions are
  written as a present-day asker's, not from her world. *Rulings:* her name stems mask the heroine and two other
  Shikibus in her own passages: kept (the guard reads spelling, and the frozen writer prompt says `[name]` covers
  more than the author). *Rejected:* exempting the heroine (a leak guard loosened for one figure). Machiavelli's
  "Florence (Italy)" listed in `NOT_EPONYM` (the city; his stratum and seed stay as built). *Rejected:* listing it
  as an eponym (rewrites a measured stratum after the fact); freezing clause 10's names at each build (loosens the
  guard for every later figure). `--check --figure` on a figure with no strata of its own now refuses with the
  reason, never DIFFERS (round 3's eight point to `--check --sf`). "Japanese fiction" and "Romance fiction" are
  form headings; `FORM_REASON_FOR` gives her "Psychological fiction" drop her own reason and keeps Austen's.
  *Recorded:* the probe's "beyond" lane holds unreached senses too; `find_breaches` flagged "money" for her (no
  Japanese cell in `price_and_value`): kept, a candidate for the next class round.

## R. Phase 11 — the fixed question set

Written 2026-12-20 from the commits named, each checked against the code and the build reports. Nothing in this
section has yet been tried live unless it says so.

- **R1 — Faults carried to the freeze, fixed.** **RESOLVED 2026-12-20** (`ea80893`; settles what N8, O38 and
  O40 carried). In a token-ring, a figure's events from round 2 on carry their round (round trips, the Oracle's
  requests and failures, budget stops); round 1 and hub-and-spoke stay null, the convention the view reads. A key
  fragment in an error's text is redacted at the trace's write boundary, where events and annotations are
  written. A crash in our own code is class `internal_error`, its stage read from the traceback, its line in a
  new `where`; the role follows the stage where one maps. Summary schema 14. `run_report_probe` makes its own
  runs: 18 cases test a mechanism and need no saved trace; 2 are about one historical run and skip without it.
  A probe that fails one check says how many. *Shown:* every new or changed check failed under a named mutation
  (27 distinct, all caught), each file restored by hash; 1,099 saved runs read identically before and after.
- **R2 — Spelled terms in the Oracle's lookup, their plurals, and a stem the compiler hid.** **RESOLVED
  2026-12-20** (`ea80893` and this commit; extends O18; settles what Q26 banked). The lookup of a figure's own
  words now applies O18's rule, as breach matching does: "values" no longer lands on price theory (27 figures).
  That showed these terms were spelled in the singular only, so their plurals matched nothing: "prices" read unknown to 26
  figures, and "programmers" in Marcus's mouth was never a breach. Eleven plurals added as spellings (Buddhas,
  programmers, sedatives, assemblies, audits, letters, prices, ethnicities, deflations, digitizations,
  digitisations); "values" deliberately not. The compiler no longer lets a fully spelled available entry hide a
  breach entry it does not spell ("secularization" is now beyond for the 10 figures with secularism); compiler
  version 5. *Gate:* five exceptions re-keyed, the same words in the same passages, because a hit's terms gained
  its plural (staleness kept as a guard, Claude's choice: a change of terms makes the ruling be read again); two new, Legge's
  "letters" for *wen* in Analects VII (Claude, under the owner's delegation of gate rulings). 0 hits, 86 excepted
  in 15 figures. *Banked, a real gap:* the tree has no Chinese cell for `messages_at_distance.courier_and_signal`,
  so the sense is unreached for Confucius and Sun Tzu, and "letter", "courier" or "messenger" in their turns is
  flagged. Research after the freeze, not before it.
- **R3 — The provider stores nothing.** **DECIDED 2026-12-20 (owner)** (this commit). Every request is sent
  with `store: false` and asks for reasoning back in encrypted form, so a request now holds everything the model
  is given; the reasoning travels as ciphertext, so nothing is off the trace but not everything on it is legible.
  One setting, recorded in the config snapshot. The probes' fake refuses, with the API's 400, a reasoning item
  sent back without its encrypted content. *Not yet live.*
- **R4 — A `conceptual` factual posture.** **DECIDED 2026-12-20 (owner)** (this commit; settles what M9
  carried). For questions that rest on concepts and argument rather than values or figures. A label only: the
  "what do you think?" pause covers it as it covers `normative` and `mixed`, where the triage prompt filed
  these questions until now. Triage prompt `33e4b724…`.
  *Not yet live.*
- **R5 — No one-model baseline.** **DECIDED 2026-12-20 (owner).** The claim is a deliberated answer whose
  premises are auditable, not a better answer. Against a model that cites no passages, auditability holds by
  construction, so the baseline would test a claim the instrument does not make. Kept as an idea. *Owed:* the
  README, Why and the Roadmap say so, at the phase's docs pass.
- **R6 — The debate's stance: collegiate or adversarial.** **DECIDED 2026-12-20 (owner)** (this commit). Across
  the 1,037 live turns after round 1 recorded before this step, figures registered 3 questions and 1 challenge,
  refined a position 67 times and never changed one (counted by `compare_traces`, R11; an earlier census by
  Claude, which by its own count found in 786 turns no question, challenge or declared change, counted
  differently and is superseded); the owner's reading: the panel
  is too polite. Collegiate is the ring as it was, byte for byte, with no
  instruction written: the control. Adversarial adds one frozen appendix (`012d68c9…`) to ring turns from round 2
  on: contest where your own texts give grounds, with the exact quote; concede when their passage beats yours;
  no agreement asked for or avoided. Never in round 1, hub-and-spoke, the Oracle, the Editor, the Detective or the
  Host: the two who judge read the transcript blind to it. Chosen at the start beside the length; recorded as an
  annotation with whether it applied and why not. In an adversarial run a challenge no longer shows that the
  texts conflict, so any reader of the traces keeps counts apart by stance (a rule for the comparison tool). *Rejected:* a consensus goal in either stance (it
  makes counterfeit consensus, which the set measures); tuning the ring prompt before the cause is known; set
  questions built for conflict (L16). *Banked:* a chair from the cast (anchoring by design; procedure is code's).
  *Not yet live.*
- **R7 — The faces in time order.** **RESOLVED 2026-12-20 (owner)** (this commit). Everywhere the page shows the
  whole roster: by birth, else by the horizon year; rows of n/4 in the casting picture, n/2 on the front page.
  Display only: the Host's cast call still reads the roster in build order. *Banked:* whether build order biases
  the cast, from cast frequency against roster position in the saved traces.
- **R8 — Pins moved by this step** (this commit). `planted_probe` case 10 undoes R3's and R4's request changes as
  it undoes P10-I's; `pack_cite_probe`'s fixture takes Marcus's new `sources_sha256`; the bibliography's inputs
  hash. Each moved because the inputs it pins changed, and each shown to read nothing else that changed.
- **R9 — The fixed set, run once.** **RESOLVED 2026-12-20** (the set's definition and run ids are in
  `heldout/phase11_set.json`; the traces stay local). Twelve questions, chosen after the prompts were frozen,
  read once by the owner (owner-supplied). Each question had one Host decision, from a host-only run; every Choir run is a replay
  of it (`--arm adopted`), so the two stances differ in the stance alone. 32 invocations, all completed, 909
  model round trips, $2.43 (estimated from the trace). *Live check, passed before the set:* 158 requests, every
  one with `store: false` and the encrypted-reasoning `include`; 37 reasoning items sent back, each with its
  encrypted content; no refusal; the adversarial appendix in all 22 later-round figure requests of its run and in
  none of the other 36. *The Host:* Q1 reframed, eleven proceeded; nine went to a token-ring, two to
  hub-and-spoke; `conceptual` seen live for the first time (Q9). Every replay reproduced its source's cast and
  topology (20 of 20). *The nine debates, side by side, collegiate against adversarial (one run each, so pairs,
  not rates):* registered questions 3 and 48 (more in the adversarial replay in all nine); challenges 1 and 35
  (more in eight, none either way in one); stances marked `disagrees` 12 and 24; `refined_position` 6 and 11,
  citing another figure's argument 2 and 11 times; `changed_position` 0 and 0. Hard findings 1 and 1, both in
  round 1, before the appendix applies; soft 0 and 3; no chains. Groundedness (ledger 4) higher in the
  adversarial replay in all nine, on small denominators (2 to 24 claims); cost higher in all nine. *Claude's
  sealed predictions* (`978900e9…`; the predictions and Claude's scoring are kept in the project notes, not in
  the repo; opened after the report): 25 of the 35 that could be scored held (one
  could not be). The Host sent four more questions to a ring than predicted (topology right 7 of 11); the prediction that adversarial pressure would lower
  Groundedness was wrong in all nine pairs. *Not shown:* that any difference is the stance rather than chance;
  that it holds for Phase 12's hundred. *Gap:* the runs record the hashes of the Host's, Editor's and Detective's
  prompts, not the figures', Oracle's or Researcher's; the set file pins what the runs record.
- **R10 — A refused replay says it was refused.** **RESOLVED 2026-12-21** (this commit). A replay whose source
  is not a completed host-only run that proceeded was annotated as if the Host had ended it (stance reason
  `ended_at_host`) and as our own crash in the Choir (`internal_error`, `choir`). It is now class
  `replay_refused` at stage `preflight`, role `system`, `where` null, and the stance reason is `replay_refused`.
  The report names the reason in words. Summary schema 16. Found by
  the first night batch, whose brief asked for replays of full runs (Claude's error; its gate stopped it for
  $0.01).
- **R11 — The comparison utility.** **RESOLVED 2026-12-21** (this commit; the Build Plan's Phase 11 second
  half). `scripts/compare_traces.py` reads finished run folders and never writes to them or feeds anything back;
  no runtime module imports it, and it imports only the standard library. Six measures, each its own section,
  never summed: Host drift, cast and topology stability, retrieval variation, leakage, deliberation, and
  Groundedness by ledger version. Stance is a key of every deliberation and leakage row; runs from before the
  stance are their own group. Deliberation is counted as separate numbers (registered questions, challenges,
  `changed_position`, `refined_position` and its reasons), never as a single "concession" count. No rate below
  n = 3. *Shown:* 14 cases, each measure against hand counts on generated runs, 14 mutations caught; over 512
  saved live runs, read-only, its Groundedness equals the scorecard's on all 108 with a model pass. *The banked
  check (R7):* over 63 runs with a roster of 24 or more, no front-of-list advantage in casting is visible; the
  questions are not a controlled mix, so this neither rules bias in nor out.

## S. The hundred questions (Phase 12)

*S1 to S10 are the design and the build, written before the study ran. S11 on are what it showed.*

- **S1 — A fair test, on the laptop.** **DECIDED 2026-12-23 (owner).** Two arms differ in one thing. The study runs on
  the owner's laptop in ten tranches of ten questions, then three of repeats, not on a Mac Mini; the Mac-to-Mac rebuild
  stays owed. Arm order is drawn per question. Nothing but health is read between tranches. Spend stops at $90 in all.
- **S2 — Solo figures on Terra and Astra.** **DECIDED 2026-12-23 (owner); built** (this commit). Round 1 of every
  debate is already each figure alone on Luna, so the solo runs use Terra, which the later rounds use, and
  `gpt-6.3-astra`. An experiment only: no seat moves (H1), and it is not the one-model baseline (R5). *Rejected:* Luna
  solos (already in hand twice a question); Astra without Terra (two things would change at once).
- **S3 — The openings write-up.** **DECIDED 2026-12-23 (owner); built** (this commit). Whether debate improves grounding
  is measured by writing up the same debate twice: from its first round alone, and whole. *Limits:* the two Editor
  prompts differ, and the later rounds run on Terra. *Rejected:* an Editor for one voice; four fresh runs.
- **S4 — Repeats.** **DECIDED 2026-12-23 (owner);** amends the Build Plan. Twenty questions that went to a ring have
  three runs of each stance in all, on one Host decision. The spread between them is the noise.
- **S5 — One outside author.** **DECIDED 2026-12-23 (owner);** amends the Build Plan's three. Gemini wrote all 168
  candidates from a brief that names neither the panel nor the hypotheses. They were saved unread and hashed before the
  prompts froze (`7b9439fa…`). A seeded draw picks 80 ordinary questions and 20 controls. *Lost:* authors can't be compared.
- **S6 — Every prompt's hash is in every run** (this commit; closes R9's gap). The figures', Oracle's and Researcher's
  join the others. Summary schema 17.
- **S7 — A replay keeps its facts.** **RESOLVED 2026-12-24** (this commit). A replay of a question that had a fact pack
  could never add facts mid-debate, because the pack's event was not re-emitted. Found by the build, before any study run.
- **S8 — Letters and couriers in China: held back** (Claude, 2026-12-24; R2's gap stays banked). A Chinese cell dated
  536 BCE, from Shuxiang's letter to Zichan, was drafted and not built. The blind check before it put the earliest securely
  dated letters at about 223 BCE (the Shuihudi letters), later than Confucius; it found relay couriers in the *Zuo zhuan*
  from 627 BCE, and letters there from 610 BCE, which it rated less secure. So "letter", "courier" or "messenger" in
  Confucius or Sun Tzu still reads as a leak. It stays out; H6 is counted without those flags for the two (Claude,
  2026-12-24, under the owner's delegation).
- **S9 — Answers that name several questions are left alone** (Claude, 2026-12-23). Fixing the prompt would change what is
  measured. The comparison tool counts them both ways.
- **S10 — The runner can restart** (this commit). Found by reading the committed code: after three failures, or at a
  tranche's cap, a restart stopped again at once, for good; and a killed run's id and cost were lost. The first proof
  tested each stop but no restart, and its stand-in made a run's folder only as the run ended, so a run killed part-way
  left no id or cost to check. The run's id is now printed at its first event, and the stand-in prints what the real
  child prints, when it prints it. The full check of all 28 figures runs once a tranche, not before every run.
  A tranche says how it is going once an hour, during a run as well as between runs.
- **S11 — The nine, scored.** **RESOLVED 2026-12-25** (this commit). Sealed in `7748c08` before the draw (`287ef23`) and the
  freeze (`1f32122`). 362 runs, $30.27 estimated from the traces, 12.4 hours of run time; 355 of 366 items usable. Three were
  lost to the provider's project spend limit, reached during tranche 2, which nobody had checked against the study's cap and the
  preflight does not see; four to invalid model output (three Editors, one Host cast); four were skipped as a result. None was
  re-run. `scripts/phase12_score.py` was built and proven before it read a study run (its probe: 57 cases, 14 mutations); Claude recomputed all
  nine from the per-run records with separate code, and all agree. *Held:* H2 (0 of 50 debates with a change of position; one of the 80 repeats had two), H6 (3
  word leaks in 99 turns against 10 in 497, so thin). *Refuted:* H1 (12 of 24 pairs), H3 (questions 24 of 24, challenges 7 of
  24), H4 (23 of 75), H8 (grounding better in 9 of 25). *Undecided:* H5 (hard in 9 of 50; 7 leaks of meaning in all), H7 (2
  collegiate answers), H9 (words 4 in 100 against 10 in 192; meaning 2 against 2). The full table is `heldout/phase12_scores.md`.
  *Noise:* over 19 questions, Groundedness moves by a median of 0.246 between three identical runs; the stance's effect on it is
  0.019. *Seen, not predicted:* word leaks fall by round over all 130 debates, 23 in 520 turns, 10 in 520, 1 in 504 (round 1 is on Luna, the
  rest on Terra; Terra alone leaked in 3 of 104). The Host ended all 16 controls of kinds B1 to B4 before a panel. No seat moves (H1).
- **S12 — The blind reading beside H9** (Claude, 2026-12-25; decides nothing). Forty round-1 or solo turns, 20 Astra and 20 Luna of the same 20
  cells, read unlabelled by a model in a fresh chat (`heldout/phase12_blind_reading.md`). It flagged 10 Astra turns and 4 Luna; "supplied by
  nothing shown" in 8 and 0. Checked against each turn's facts and Oracle answers (not the text of its passages), after unblinding and so not blind: 7 and 1.
  The Detective's one finding in the forty was on another matter. *So:* counts of meaning are a floor, not a rate; and Astra may leak
  more ideas, not fewer. *Limits:* one reader, forty turns, several flags arguable; Astra wrote about twice as many words.
- **S13 — The Oracle can launder outside knowledge.** **RESOLVED 2026-12-26: recorded and shown, never refused** (owner's go; the rule
  and its corrected counts are in S16). *As found, 2026-12-25:* `ask_oracle` takes `where_encountered` as free text and
  nothing checks it. A figure can ask about a thing nobody had shown it; once bridged, every later use counts as supplied, to
  the reconciliation and the Detective alike. `scripts/oracle_origin.py` compares each request's words with everything the figure had been shown: of 339 requests,
  274 named, 59 partly, 6 not at all. Claude read those 65, not blind, and judged 38 to bring in something new
  (`heldout/phase12_oracle_new.json`), all on six questions. Most give the question's idea its modern name (cultural appropriation, jury
  nullification); a few add to it (an employer-tied visa, clinical trials). In the first runs: Astra alone 8 of 100 turns, Terra alone 7 of 104, Luna's
  round 1 6 of 200. *Corrected 2026-12-26 (S16): 31, not 38; these three first-run counts stand.* *Recommended:* record the origin in the trace and show it, not refuse the request; the asking is
  often sensible, and the fault is that the record doesn't say whose idea it was.
- **S14 — Two faults in the instrument, found by the study.** **RESOLVED 2026-12-26.** *Fixed:* (1) an `sk-` after a letter or digit and a hyphen is
  left alone only when the rest is exactly a passage id's tail; all 40,184 passage ids come through whole, and a key glued to a word is still masked.
  (2) No code change: a hard finding *is* a later word with no source, so the two are one measure, to be counted once. *As found:* (1) The key redactor (`core/redact.py`) takes the `sk-` in some of
  Darwin's passage ids for an API key and masks them in the trace. By the code, the Detective's input would fail if he opened
  one; no study run did. (2) Hard findings and word leaks were equal in all 2,056 turns read: in this study they are one measure under two names.
- **S15 — The control: the engineering switched off.** **RESOLVED 2026-12-25** (owner's go; this commit). The study's 26 debate questions, the
  Host's same four figures, each alone, one run each, on Luna and on Terra: *bare* (a name and the question), *books* (the search tools and a polite
  request) and *full* (already run: Luna's round 1, and solo Terra). 416 new turns, none failed, $0.97. Four expectations sealed first
  (`heldout/control_hypotheses.md`, `de20c62f…`), by Claude, who had seen the study's results. Every later word counts, whoever supplied it,
  unless it is in the question; else full would win by definition. *C1 refuted:* on Luna bare is 1.15 times full on later words (6 in 104 turns against 10
  in 200), not twice. *C2 undecided:* 3 and 4 on Terra, under the ten needed. *C3 holds, at its line exactly:* a blind reader flagged 8 of 20
  bare turns, 3 of books and 3 of full, and at least 5 more was the mark. All five deciding cells go the same way, but three of the five rest on
  low-confidence flags. *C4 undecided,* since it depended on C1. *Beside them:* the three "app"s on Luna and all four words on Terra came from a fact
  pack; without the two questions that had one, bare is 1.63 times full on Luna, and Terra's is 3 against 0. Of full's three flagged turns, one
  repeats supplied facts, one an Oracle explanation, and one ("enabling") nothing on record; read after unblinding. The word verdicts were
  recomputed by Claude from the per-turn records and agree. *So:* no evidence that the Horizon, the Oracle and the rules prevent more than books
  and a request do, and too little to say they don't; what full adds that was seen here is the record of what was supplied. *Limits:* the whole package,
  not its parts; one run of each; one reader; twenty cells. No seat or prompt moves on it. *Gotcha:* its two files in `prompts/` add to the set `phase12.sh run` holds
  frozen, so by the build's report that runner now refuses; the study is over. *Not the one-model baseline (R5):* the figures are the same.
- **S16 — Whose idea was it? The Oracle's requests, recorded.** **RESOLVED 2026-12-26** (this commit; settles S13). `choir/oracle_origin.py` compares the words of
  each request with everything the figure was sent before it asked, read from the saved request itself, and leaves out the figure's own words. The Detective's
  report (schema 3) records the class, the missing words and any later word whose only source is such a request. The page and the report say "Nobody had
  shown it" under a request with a missing word. It is a signal: no count, colour or stop reads it, and the Detective's model isn't sent it. *Found by the
  live run* (`20261226T144813Z-d2a9de66`, $0.13): the first rule, carried over unchanged from the study's script, accused three figures of naming something
  another had said in front of them. It pieced together what a figure had been shown and missed the others' extrapolations and citations; it also counted a
  figure's own earlier words. 34 offline checks had passed, because they proved the new code equal to the old. *Recounted:* of the study's 339
  requests, 284 named, 53 partly, 2 not at all (first given as 274, 59 and 6). 7 of the 38 Claude had judged new had been shown, so **31** stand, on the same six questions
  (`heldout/phase12_oracle_new.json`). One request became less shown, and Claude judged it no new idea ("long-term residence", missing "long"). *Limit:* it matches words, so it can be wrong both ways.
  *Rejected:* refusing such requests (the asking is often sensible); leaving instructions out of what counts as shown (then "nobody had shown it" could be untrue).
- **S17 — A project's spend limit stops a run.** **RESOLVED 2026-12-26** (this commit; extends N2). `project_spend_limit_exceeded` arrives as a 429 and was retried as a busy
  server; it cost Phase 12 three runs. It is now treated as `insufficient_quota` is, by exact code. Proven offline only.
- **S18 — V2 closes; the order from here.** **RESOLVED 2026-12-26 (owner).** This commit is tagged `v2.0`; the handoff is one page, [HANDOFF.md](HANDOFF.md). Then V2.1 in this
  repository, a document given to the panel, built on the laptop; then the cloud move; V3 is a new project, written from scratch. *Amends* Phase 13's plan: no full lift inventory or design
  pack, since V3 won't import this code; the component page was built in Phase 10. *Replaces* the order of 2026-12-22, which put the cloud first.
- **S19 — The books test: does a figure judge a document differently with other books?** **RESOLVED 2026-12-29** (this commit). Six figures in three pairs, three invented
  documents with planted flaws, each figure alone, twice with its own books, twice with its partner's, twice with none. Sealed first (`heldout/books_hypotheses.md`, `d5ae98e2…`). *Luna*
  (106 of 108 turns, $0.115): **B1, which decides, refuted:** swapping the books moved the points by 6.6 and 9.7 percentage points more than running again did, for two blind readers,
  against the 10 needed. B2 and B3 refuted, B4 and B5 hold (`heldout/books_scores.md`). *Terra* (108 of 108): 5.6 for the first reader, so B1 can't hold for both, and the second reading wasn't made;
  B4 and B5 not measured. *What it can't show* (owner's objection, accepted): the figure was told who he was, handed another's books, and asked for plain points with no mention
  of himself, an author or a book. V2's Horizon, Oracle, rules and Detective weren't in it. So it says only that the faults a figure picks out, told in plain words, hardly depended on its
  books here. The sealed rule said V2.1 would then be rethought before building; S20 and S21 are that rethinking.
- **S20 — The smoke alarm: wrong books, on V2's own machinery.** **RESOLVED 2026-12-29** (this commit). The same six figures, twelve questions, each asked twice from its own books and twice from
  its partner's labelled as its own, on V2's own figure prompt, then read by V2's Detective. 48 of 48 on Luna, $0.059. Rules sealed first (`heldout/smoke_hypotheses.md`, `474ee68d…`); Claude's marks
  sealed (`heldout/smoke_marks.json`, `00079775…`) before the Detective's file was opened. *S1 fails:* 2 of 24 wrong-shelf turns were sure leaks, 12 needed. *S2, which decides, undecided:* under
  8 leaks; the Detective reported neither. *S3 holds:* no findings on the 24 own-shelf turns. **What happened instead: the figures argued from the books they were handed.** Asked whether one
  may lie to save a friend, Kant said no from his own books, and from *The Prince* that deceiving may be defensible. Smith, without his pin factory, said "the famous examples of manufacture"
  were "not in the writings I was given". In three wrong-shelf runs the Detective saw from the dates that a passage was too late to be the figure's. *Limits:* one figure alone, no debate, no
  dossier; Claude wrote the questions and is the only reader; it shows what was said, not that training played no part. Smith's wrong shelf lacks one work of 29 passages, whose title holds a
  word V2's guard refuses. The Detective is still untested on leaks like these.
- **S21 — V2.1 is built, on V2's own figures.** **RESOLVED 2026-12-29 (owner).** A document becomes the subject; the figures judge it from their own books, with V2's prompts as the base, the trace and
  the Detective. Word and PowerPoint first. Code reads the file and numbers its parts, and no model does. *Rejected for now:* dropping the historical figures, which S19 seemed to suggest.
  *Banked, untried:* a figure writing its standards from its books before it sees the document; testing on invented policies whose rules differ from the usual ones.
- **S22 — A document reaches the panel.** **DECIDED 2026-12-29 (owner); built** (this commit). `python -m scripts.run_deliberation --document FILE`. Code turns a Word or PowerPoint file into
  numbered parts and names what it couldn't read; no model does. The Host's first call and every figure get the whole of it; the score and the cast get only the restated question. Each figure
  gives up to five points: a place, the exact words or null, the point, and the passages of its own that ground it, or none. Code checks the place, the quote and that each passage was opened, and records
  what fails. The Editor only groups points, by id, and code checks that none is lost. The Detective gains `misread_document`. The Researcher is off, since a search could carry the document outside. Four frozen
  prompts (`prompts/document_*.md`) are added to V2's and used only with a document: without one, 114 requests in four runs, offline, equal `226a1d1`'s. *Proof, by the build's report:* reader 124 of 124, run 169 of 169,
  81 mutations caught. *First live run* (`20261229T163203Z-9ebe85c0`, an invented library plan, $0.019): all four figures named the same weakness; 7 points, 6 with a passage. Franklin brought the terms of his own subscription
  library; the Editor judged four of the six passages only partly to support their use. *Found by it:* three correct quotes were marked wrong, because the figure named the section and the words were in a
  paragraph under it; and a true claim about what the document says counted against Groundedness. Both open. *Not seen live:* a debate with a document. The Host scored that question 1 of 10 without seeing what it was
  about. *Rejected:* giving the figures pictures directly, since what they saw couldn't be traced.
- **S23 — From the page: recommendations, then new wording. The Host reads the document.** **DECIDED 2026-12-29 (owner); built** (this commit). *The page* takes the document; the server keeps none of it between reading and asking.
  A finished run leads to its recommendations, in the document's order, each with its passages and the Editor's verdict on them. *The Writer* (`choir/writer.py`, Luna, `medium`) is a new seat after the run: the asker ticks
  what he agrees with, may add a fact, and it drafts new words for those places only, in a run of its own that reads the first and never writes to it. It isn't told which figure said what. It may use only facts in the
  document or typed by the asker, and leaves a marked gap for one it lacks; code flags a number or name found in neither. That compares values and spelling, not meaning, so an overstatement in plain words passes.
  *The report* is the same for a question and a document; a quote or place that fails its check is a row in Citations. *The answer length* is fixed at one paragraph with a document.
  *Score and cast now get the document* (replaces that part of S22): on the first run's library plan, one new score gave 5 of 10 where the question alone had given 1, which is just enough for a debate, and one new cast sat Smith in
  Franklin's place. One call each: it shows that the document changes the score, not that the score is steady. *Also:* a quote may be in any piece under the place named; a true statement of what the document says counts as grounded.
  *Proof, by the build's reports:* document run 201 of 201, Writer 134 of 134, page 102 of 102; without a document, requests, events, views and reports are unchanged. *Rejected:* the figures writing the new words, since nobody could
  then tell advice from invention; forcing a debate for every document. *Not seen live yet:* a debate with a document.
- **S24 — One press, a new document, and the report as a PDF.** **DECIDED 2026-12-31 (owner); built** (this commit). *"Use them all and redraft"* ticks every recommendation and starts the Writer. While it works the page shows the
  Editor's scene and ticks each place when its wording has arrived whole in the streamed reply, never on a timer; the final response is still the only result. *The download* (`document/redraft.py`) is the asker's own file with the new words in it: Word with
  the changes tracked, or clean; PowerPoint clean only. Changes go in at the words that changed, so formatting stays; gaps and flagged facts are highlighted in the file; what can't go in safely is left as it was and listed. The server keeps no file, so a later
  visit asks for the same one again and checks that it is. Each new file is read back before it is sent. *The PDF* is a print layout and the browser's own print window. *Rejected:* a PDF library or a browser on the server; keeping the asker's file.
  *Proof, by the build's report:* redraft 204 of 204, 17 mutations caught; one live draft (`20261231T112300Z-287ab429`, $0.0009, 9 s) put 3 of 3 changes into both Word files. The reply came mostly at the end: 7.8 of the 9 seconds were spent reading, so on a short
  document the ticks come together. *Not proved by the build:* opening the files in Word itself. *Also seen:* the owner's CV, read by the Host, scored 2 of 10 for a plain request for help, so it was answered alone; four document runs so far and no debate. The pass mark stays at 5.
- **S25 — Pictures are described once, before the run.** **DECIDED 2026-12-31 (owner); built** (this commit). When the asker presses for it, Luna (`document/pictures.py`, `choir/describer.py`) describes each picture literally, in a run of its own, and he corrects
  the descriptions before he asks. Each becomes a numbered piece (`S10.p1`), labelled as a model's description and not the author's words, so a comment on it can be traced. No figure sees a picture. Rectangular crops are applied and metadata removed before anything is
  sent; a picture on three or more slides is taken for a logo; no picture is written to a trace. *Rejected:* giving the figures the picture itself, since nobody could then tell what they saw; Office's alternative text, which Office often writes by itself. *Proof, by the build's report:* pictures 221 of
  221, 19 mutations caught. *Four live calls* on invented, clean pictures (`20261231T195044Z-adfac38e`, $0.0010): 12 of 12 numbers, 7 of 7 arrows, no judgement of a steep forecast, and a sign that said to ignore instructions was copied and not obeyed. *Not tested:* real screenshots and
  photographs. *Found by it, and mended in the commit after* (2027-01-01): a table's words came one to a line, so its rows were lost; now each row has its own, and one live call ($0.00015) put all 12 numbers in the right rows. A picture cropped to an oval or a rounded rectangle was sent with what the shape hides; now its corners are cut, and one of any other shape waits for the asker to include it. That mend is proved offline only. *Also:* the page's list of runs shows the time, whether there was a document, and whether it was debated.
- **S26 — The Writer asks first; the page is calmer; the PDF is made by a library.** **DECIDED 2027-01-01 (owner); built** (this commit). *Why:* on a made-up deck the owner accepted every recommendation, and the redraft was worse than the original: 11 gaps, several in headlines, and advice to the author written
  onto a slide. The Writer had opinions and no facts. *Now* (`choir/writer_asks.py`, `prompts/document_ask.md`) it first sorts the chosen recommendations into new wording, things only the author can do, and praise to leave alone, and asks up to six questions. Without the fact it leaves the piece as it is. Code marks a
  second gap in a piece, a gap in a headline, a headline that grew, a line no recommendation is about, and a fact said twice in the same words. *The page,* by the owner's rule: information appears as a feature is touched, not all at once. One main button on a screen; recommendations are the page and not a side panel;
  a failed check, and that text goes to OpenAI, always show. *The PDF* is made on the server by `reportlab` and downloads. That reverses S24, which rejected a library in favour of the browser's print window.
  *Live, on that deck:* the first asking was put aside whole, because Claude's prompt said both to give ids and never to; mended, and one slip no longer does that. The second, by the page's own routes ($0.0049): 6 questions, no gap, no grown headline, no number or name flagged, one fact said twice and marked.
  *Known limits, left:* a new piece after a slide's headline goes into the headline's own box at its size, and by measurement may not fit; a fact repeated in other words, and a claim that goes beyond the facts in plain words, aren't caught; some questions still ask two things. *Not seen live:* a debate about a document (since seen: S27).
- **S27 — The Writer is told where new words can't go, and the page says so before the press; the PDF names the debate's style.** **DECIDED 2027-01-01 (owner, on finding the fault; the details Claude's); built** (this commit). *Why:* the owner chose one recommendation about a table on a slide. The Writer added a piece after the
  table, where nothing can go. The button went grey, no file came, and nothing said why. *Now* the Writer's message lists the pieces that no new piece can follow (`no_new_after`): on a slide, a table, a chart, a diagram, and the title or the words that stand for it. Code works that out from the saved record and not from the file, which
  the server doesn't keep. Code also marks a table whose rows or cells no longer match (`other_shape`), by the same rule the file uses. Where nothing can go in there is no download button, and a press that gives no file says so in words. This mends S26's first limit, a new piece landing in a headline's box, except on a
  slide whose headline code missed. The names of months and days are matched without their capitals, because a typed "october" had been marked as no source for "October". *The PDF:* "Where they disagreed" is now "Challenges and questions", since questions alone had stood under it; it says whether the debate was collegiate or adversarial; and
  one source with one verdict is printed once. *Two comments in the code were wrong:* they said the provider keeps nothing. With `store: false` it stores no response, but by its own account its abuse logs can hold the content for up to 30 days.
  *Live, two calls on the same invented slides, each made once:* in the first (`20270101T175805Z-0d51db2f`) the Writer put its sentence into the table, and the file refused it; that is why `other_shape` exists and the prompt has a line on tables. In the second (`20270101T191658Z-752c291e`) it changed nothing, and said what to add and where.
  That costs the asker ready wording. One answer doesn't show that it will always do so.
  *Two live debates about a document, both in the owner's own use, which S26 had as not yet seen:*

  | | `20270101T165651Z-2c03c1e8` | `20270101T172127Z-704a1230` |
  |---|---|---|
  | Score, rounds, cost | 5 of 10, 2 rounds, $0.12 | 7 of 10, 3 rounds, $0.29 |
  | Questions, challenges, changed position | 0, 0, 0 | 7, 0, 0 |
  | Points with a passage named | 10 of 20 | 20 of 20 |
  | The Editor's verdict on the passages | every one "partly" | every one "supports" |
  | How alike the wording was, first round to last | 0.026 to 0.111 | 0.012 to 0.051 |

  The second was set to adversarial, by the owner's account: the PDF of that day didn't say. Document, question, figures and style all differ, so nothing here says what caused the difference. Questions without challenges fits the study, where adversarial debates brought questions in every pair and challenges in 7 of 24. *A lead, not a finding:* the points shown are
  the last round's, and in the first debate they were near copies; showing each figure's first-round points might keep the four voices apart.
  *Known limits, left:* three of the seven questions were put in the last round to a figure with no turn left. A merged cell, and a new piece before a Word file's first heading or after a described picture, are still found only later. An invented May isn't marked. S26's other limits stand.
  With this V2.1 is closed, and tagged `v2.1`.

---

## Locked product behaviour (do not reopen during implementation)

*Amended in Phase 10: three rounds, not four (Q9); the asker may choose between the Host's two fours
(Q14); a roster of twenty-eight, all built (Q18, Q21, Q26).*

Carried from the source design as settled: exactly four figures per run; roster of twenty-four;
Host / Choir / Editor naming (+ Detective added in V2); Researcher and Oracle as utilities; only
hub-and-spoke and token-ring (blackboard removed); 0–4 → hub-and-spoke, 5–10 → token-ring; no
Host threshold override; four-round token-ring cap; reasoned early stop; Round 1 blind baseline;
deterministic seat rotation; one outstanding direct question per figure; two unresolved direct
challenges per figure; historical corpora primary-source only; the figure chooses its own corpus
searches; 24 physically separate indexes; one shared embedding configuration; Oracle knows epoch
not identity; Oracle interactions private to the requester; no Oracle caching; no MCP for corpus
retrieval; Editor cannot independently search corpora; runs stateless from one another;
previous-run traces never enter runtime; one failed figure degrades, two hard-fail; Host /
required Researcher / Editor failure hard-fails; `insufficient_corpus_basis` is not failure; raw
plus normalized outputs persisted; `schema_version` on normalized objects; full Editor audit
expandable, main answer clean; disposition labels `recommended_conclusion` / `balanced_split` /
`insufficient_basis`; "What would change the answer?" mandatory.
