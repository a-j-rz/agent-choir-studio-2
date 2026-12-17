# Agent Choir Studio V2 — New Figure

> **Builder's notes.** For the short version, read [How to add a figure](ADD_A_FIGURE.md).

*How a figure goes from chosen to `built`: the procedure, in order, the standard every corpus
recipe meets, and the working protocol every step runs under (§3). What may enter a corpus is §4; the
decisions behind the tools are Decisions K11.*

---

## 1. The procedure

**Twelve steps, in order. Each says who does it and what kind of input the figure supplies.**
The kinds name a figure's *true delta*, what only that figure can supply:

- **judgement:** the texts and the voice;
- **sourced fact:** the profile and the dates;
- **confirmation:** structure, defects and the window;
- **mechanical:** everything else.

The true-delta principle was applied in C2 (Plato) and C3 (Douglass).
**Step 2 is where the texts and the voice are decided.**

| # | Step | Who | Kind |
|---:|---|---|---|
| 1 | Acquire and survey: `sh corpora/<figure_id>/fetch.sh`, then `python -m scripts.corpus_survey <figure_id>` | owner fetches by hand (K14); Tab BUILD runs the survey and an apparatus inventory on the owner's machine; design chat reads them | mechanical |
| 2 | Design session | design chat with the owner | judgement: texts and voice (edition, translation, `prompt_edition`, `reading_rule`) |
| 3 | Recipe on the kit (`corpus_kit/`) | Tab BUILD on the owner's machine, from one design-chat brief (O51) | mechanical |
| 4 | Verify | Tab VERIFY, which did not build the recipe: rebuild from clean, every hash, the recipe read against the brief (O51); across machines, the portability phase's rebuild | confirmation: structure and defects |
| 5 | Chunk | the recipe; verified as step 4 | mechanical |
| 6 | Token gate, then the corpus commit: recipe, `fetch.sh`, `chunking.json`, Manifest, and the roster flip to `built` | Claude Code runs the gate and flips the roster; owner commits | mechanical |
| 7 | Profile (horizon at death, K15; with no death year, the text's date, O13) | design chat drafts from sources; owner agrees | sourced fact |
| 8 | Columns: research the figure's traditions in every lineage (a sense, or researched and empty) | design chat designs; Claude Code applies | sourced fact (dates) |
| 9 | Compile: `python -m scripts.compile_horizon <figure_id>`, then regenerate the senses map: `python -m scripts.senses_map` | Claude Code | mechanical |
| 10 | Gate: `python -m scripts.horizon_gate --all` (each figure's chunks and its own-era block, O15) | Claude Code | mechanical |
| 11 | Window confirmation: `python -m scripts.compile_horizon <figure_id> --window` | design chat with the owner | confirmation: window |
| 12 | Probe (a measurement): one blind question per heading from the figure's own LCSH domains (O50), then the coverage probe | Tab LIVE, with the tree quiet; live calls only on the owner's go | mechanical |

```mermaid
flowchart TD
    S1["1 · Acquire and survey<br/>owner fetches; Claude Code surveys<br/><i>mechanical</i>"]
    S2["2 · Design session<br/>design chat with the owner<br/><i>judgement: texts and voice</i>"]
    S3["3 · Recipe<br/>Claude Code, one design-chat brief<br/><i>mechanical</i>"]
    S4["4 · Verify<br/>a second Claude Code tab<br/><i>confirmation: structure, defects</i>"]
    S5["5 · Chunk<br/>the recipe; verified as 4<br/><i>mechanical</i>"]
    S6["6 · Token gate, then the corpus commit<br/>with the roster flip<br/>Claude Code; owner commits<br/><i>mechanical</i>"]
    S7["7 · Profile<br/>design chat drafts; owner agrees<br/><i>sourced fact</i>"]
    S8["8 · Columns<br/>design chat designs; Claude Code applies<br/><i>sourced fact: dates</i>"]
    S9["9 · Compile<br/>Claude Code<br/><i>mechanical</i>"]
    S10["10 · Gate --all<br/>Claude Code<br/><i>mechanical</i>"]
    S11["11 · Window confirmation<br/>design chat with the owner<br/><i>confirmation: window</i>"]
    S12(["12 · Probe, a measurement<br/>Claude Code; live calls on the owner's go<br/><i>mechanical</i>"])
    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
    S7 --> S8 --> S9 --> S10 --> S11 --> S12
```

**Detail.**

- **The kit never fetches** (K14). The design chat writes `fetch.sh` for the candidate texts; the
  owner runs it by hand from the repository root. It is committed with the recipe in the corpus
  commit (step 6), once the Manifest exists, because the kit selftest checks its numbers against
  the Manifest's. So a text fetched and surveyed but not chosen leaves `fetch.sh` before the
  commit (Aristotle's Butcher *Poetics*, Decisions O27).
- **`fetch.sh` reaches the owner as a terminal heredoc,** pasted at the repository root, so it
  lands at `corpora/<figure_id>/fetch.sh` with exactly the bytes intended; pin the owner's file,
  not the attachment. An attachment differed by six bytes from the owner's file (Jung), and a
  saved one landed inside `data/` (Aristotle).
- **Never send an overlay to unzip at the repository root.** macOS Finder makes "corpora 2"
  beside an existing folder instead of merging (2026-12-07). Send files flat with a `mv` or `cp`
  into place, or a terminal `unzip -o`; the step-0 hashes catch a misplacement.
- **The survey reports; it never decides** (K11). Its candidates go to the design session, which
  decides what the recipe strips.
- **Search bracket contents by shape, not by one known example.** The survey counts balanced
  brackets, and a marker system balances: the Politics' 161 Bekker page markers (`[1252b]`)
  surfaced only during the recipe's stage 1 (Decisions O27).
- **Two guards every recipe carries** (Decisions O59, from Smith's verification): a strip never
  joins two words (where word characters would meet, one space is left, and a separate check
  asserts it); and no kept paragraph is mostly numbers (at least 3 tokens, 60% with a digit or a
  currency, fraction or measure mark), so a table that ends one row early cannot pass. Conservation
  cannot see either: it proves every character is accounted for, not that the right spans went.
- **Guards from pair 3** (Decisions O63, O64; each found by a verifier's mutation that passed every
  earlier check): a leak guard (no 8-word shingle of stripped text not the author's may occur in the
  kept text, unless it also occurs in the author's own text, built as the units' raw ranges minus every
  stripped region, so nothing stripped can vouch for itself; shingles normalised); strip-site exactness
  (every strip is exactly its mark or span, and the raw words beside it, taken from the strip's own ends,
  survive); locator correctness where a locator is finer than the unit; and, where run-in titles or short
  labels are kept in the text, position checks (each opens its paragraph; each protected text is found
  in its unit exactly once) and no split inside or right after one. O65 moves these into the kit for new
  recipes.
- **A verifier states, first, that it did not write what it checks** (O65). In pair 3 an instruction
  pasted into the wrong tab made a verifier check its own fix; it said so, and a fresh one re-checked.
- **A guard's expectations come from a statement the build does not read** (O66, O67). In pair 4,
  `chunk.py` protected what the strip report listed, so a recipe that stopped recording a label built
  silently; checked against the recipe's own pinned lists instead, a label moved from one list to
  another still built, because both stages read those lists. Kant's and Nietzsche's `chunk.py` carry a
  third statement, as literals taken from the verified build: per-unit counts of each protected kind,
  shape tests of its own over every paragraph, and the printed heading's words for every unit title.
  New recipes carry one from their first build, and every verifier aims at least one mutation at an
  input a guard takes from an earlier stage (O68). The eighteen earlier recipes are not retrofitted.
- **A verifier can always aim one input further back; the stop rule ends the loop** (O73). In the final
  four no figure passed a verification round, the third statement notwithstanding: each fresh verifier
  found a guard whose expectation the build also read, one stage earlier than the last. The three-round
  stop, with the owner ruling a fix proved by mutation, is what closed every part A; a figure closed that
  way says so in its Manifest when its last fixes changed kept text (Franklin).
- **The gate runs over every built figure** (`--all`, from the roster), because lineages are shared
  and a term added for one figure can collide with another figure's own words.
- **The window report reads the sources,** not the compiled file, and shows the figure's boundary
  for a human to confirm. It shows; it does not judge.
- **Probe questions are generated blind,** written once and never curated (Decisions E1). The
  request is the same for every figure, so the sets repeat one another (one question verbatim in
  three figures' sets; Decisions O29). The eight figures before Mill used that repeated request;
  Mill onwards draw one question per heading from their own LCSH domains (Decisions O50).
- **A figure fills columns, never rows** (Decisions O6, O10). New lineages come only from a class
  round. Step 8 researches each of the figure's traditions in every lineage: either a sense
  (new, or an existing sense's `available_in` extended) or the tradition added to `researched`
  as empty. A figure's traditions include the ones they inherit (Decisions O21), and each of
  those needs its own cell researched. Compile refuses while any cell is unresearched, naming each. The step-12 probe
  measures; its gaps are recorded in the lineages README, not seeded.
- **A dry run of the gate comes before step 8** (Decisions O14): compile in a temporary copy with
  the figure's traditions marked researched, and run the gate over the figure's own text. Its
  hits show where the figure's text names a concept the tree lacks for that figure (a sense) and where a
  term collides with a word in another sense (a re-term). Where the term is one word the
  Detective needs and the collision is a different word that shares its stem or differs only in
  case, spell it rather than remove it (Decisions O18): Shakespeare's "statists" and French "ai".
  Make the copy without `traces/`, which alone can be gigabytes (Marx's, 2026-12-11).
- **A Horizon change moves two kinds of pin** (Decisions O32): the pack-cite fixture's
  `horizon_sources_sha256` and `choir_probe`'s filled-prompt pins (`FILLED_BEFORE_SLOT`; the B
  prompts carry the own-era block). Re-pin both in the same patch; a B prompt that gains edges
  should only gain lines. A new figure also adds its name stems to `choir_probe`'s
  `IDENTITY_STEMS` (Decisions O54): the L3 check fails a built figure that has none.
- **Prove each gate fix by mutation in a temporary copy,** through the gate's own `compiled=`
  override (Decisions O33, O36): undo the fix there, recompile, and the hits must return; the
  repository is hashed before and after.
- **A self-collision the author's text cannot lose goes in the gate's exceptions** (Decisions
  O54), never into an edit of the text: `horizons/gate_exceptions.json` names one figure, chunk,
  matched surface, the hit's terms and the reason. The gate reports the hit as `excepted`; the
  term stays a breach term for every figure; block hits are never excepted; a stale or ambiguous
  entry fails the gate. Hume's "deflation", a transcriber's error for "definition", is the first.
  A multi-word phrase that collides (Marx's "minimum wage", "language barriers") is excepted, so
  the term stays for the Detective; re-terms are for common single words (O58). Spelled terms must
  be single words.
- **New lineages get the same dry run** (Decisions O36): a class round's terms are gated over every
  built figure's text, read-only, before the patch; a stem as common as `repair` or `well` fires
  in every corpus.
- **The gate reads our own text too** (Decisions O15): the own-era block, built from labels and
  summaries written in the design chat, must carry no breach term of the figure it is shown to.
- **Nothing compiled is committed until the gate passes** (Decisions K12): the pre-flight guard
  checks that a Horizon is current, not that it is free of collisions with the figure's own text.
- **The roster flip goes with the corpus commit** (Decisions K18). `load_roster` requires, for
  every figure on the roster, its manifest to exist exactly when the roster says `built`, so a
  commit carrying one without the other leaves the repository failing. A manifest committed before
  its figure joins the roster passes the check (Austen's, in figure 10's commit; O52). C1 and C2 flipped in the corpus commit; C3
  followed this table's earlier order, which put the flip last, and flipped one commit late.
- **Every recipe brief opens with rule 0:** design is closed, and the brief overrides the docs.
  In C3 ChatGPT, then the recipe writer, reopened design from a lagging copy of the pack
  (Decisions K5); from C10 Claude Code writes the recipe (O51). A brief settles every keep-or-strip
  it can foresee, and the builder stops only for words that may be the figure's own. Stop 1
  asks the reading-rule question for any figure whose texts hold dialogue, reported opinion or
  an early work the author disowned, not only fiction and drama (Hume's *Dialogues* and his
  1777 Advertisement; O54). A brief that calls a bracket or mark a defect to keep says what it
  closes: Hume's stray "]" closed six words of a note.
- **Profile and lineage content reach the repo as values in a brief.** The design chat writes the
  values into a brief, and Claude Code writes the files; the owner never moves a file by hand
  (owner, 2026-11-29).
- Steps 9–12 run through `scripts/runbook.py` (O48): it recompiles every built figure, checks
  the senses map (item 6), the bibliography (6b) and the works map (6c), gates, checks the pins,
  and stops for the window; step 12's live calls stay on the owner's go.
- **A figure's name must not be a word in the tree's own text** (O49). The Oracle's guard raises
  if any cast figure's name stem survives in what it is sent, and sense labels and summaries are
  sent unredacted. Mill's surname stems to `mill`, which two sense texts carried (a watermill),
  so every Oracle request with Mill in the cast would have failed; both were reworded. The
  runbook's name-stem item (5) checks every built figure's stems against every label, summary,
  `prompts/oracle.md` and `oracle_epoch`, and stops naming the figure, the stem and the place.
- **Parallel figures share one working tree** (O51, O52). The kit selftest reads every
  `corpora/*/fetch.sh`, so a figure whose folder is half-built fails it for every other figure
  building beside it: a brief names that one failure as expected. A live probe reads compiled
  Horizons that another tab may be changing: while a live stage runs, no other tab changes
  tracked files. A git worktree was rejected: it holds no `.env` and none of the uncommitted
  strata and question files the live stage reads and writes.
- **A brief orders anything that reads compiled Horizons after the recompile** (O51). Figure 10's
  brief put the stems probe before the build, and the probe met Horizons the redating had made
  stale.
- **The token gate sets the ceiling** (O52; Shakespeare's precedent). Over 512 tokens, `max_words`
  is swept down in tens and the largest value with no chunk over is taken: Austen's at 310, for
  one 314-word speech of 39 dashes.
- **Clause 4's form and genre headings are filled per figure** (O52). Step 12's strata drop the
  form or genre of the figure's own books only when `FORM_HEADINGS` lists it; list a new figure's
  forms when its strata are first built, before any question exists (Austen's "Love stories").
  Clause 9 (O57) does the same for a uniform title of the figure's own work (`OWN_WORK_HEADINGS`):
  Paul's headings were all his letters' titles, so he has no strata and his probe was not run.
  Clause 10 (O58), from figure 15: a heading naming a roster figure (an eponym, "Marxian
  economics") is dropped when listed in `EPONYM_HEADINGS`; an unlisted main-term word that begins
  with a roster name word refuses the build until it is listed there or in `NOT_EPONYM`.

---

## 2. The recipe standard

**Every recipe meets the same mechanical requirements.** The kit (`corpus_kit/`) provides the
mechanics; what stays in the recipe is the figure's judgement. What may enter a corpus at all is
§4; this
part covers recipe mechanics only.

| Requirement | The kit provides | Stays figure judgement |
|---|---|---|
| A pinned source from Project Gutenberg | `source.load_pinned`: local bytes only, no network (K14); SHA-256 verified; a missing file names the figure's `fetch.sh`; CRLF to LF | Which edition, and its pinned hash (in the Manifest) |
| Acquisition by hand | The `fetch.sh` pattern: rsync from gutenberg.pglaf.org, never overwriting; the selftest runs it against a stand-in `rsync` and checks its numbers against the Manifest | The Gutenberg numbers, in `corpora/<figure_id>/fetch.sh` |
| The envelope found exactly once | `source.envelope` | — |
| Markers located exactly once | `spans.unique` | The marker strings and the regions they bound |
| Balanced-bracket scanning | `spans.balanced` | Which brackets delimit which spans |
| A categorised ledger | `spans.Ledger`: rejects an empty span; rejects overlapping spans | The categories |
| Non-whitespace character conservation | `spans.nc` | The conserved region and its arithmetic |
| Per-category contamination terms | `spans.contamination` | The terms |
| Source defects only as exact-marker exceptions | `spans.unique` locates each marker | The exception list, one entry per defect |
| Per-figure `max_words`, set against the token gate | `chunker.split_section`, with optional abbreviation and initials exclusions; `chunker.end_check`; `chunker.word_stats`; `chunker.serialise` | `max_words` and the exclusions, in `chunking.json` |

**Recipes import the kit through one `sys.path` line,** so they keep their documented commands
(`python corpora/<figure_id>/acquire.py`).

**One exception: Marcus.** His recipe predates the ledger and the conservation check and was not
retrofitted, because doing so would be a corpus change. He uses the kit for the source and the
chunker only, with no exclusions.

---

## 3. The working protocol

**How work moves between the design chat, the owner and Claude Code** (Decisions O53). Figures
10 and 11 were fast, but most of their stops came from shared tabs, loose files and unclear
instructions.

**Tabs.** Three named Claude Code tabs and the owner's terminal, each with one job:

| Tab | Job | May write |
|---|---|---|
| **BUILD** | a figure's survey and inventory, its recipe (brief part A), then its Horizon (part B) | that figure's files; scratch in `_tmp/` |
| **VERIFY** | independent checks, never by the tab that built what it checks | nothing tracked; gitignored `data/` and `_tmp/` only |
| **LIVE** | live calls only | its own outputs only |
| **Terminal** (the owner's) | fetching, moving files, commits | as each block says |

- **While Tab LIVE runs, no other tab changes tracked files.** A recipe (part A, its own
  `corpora/<figure_id>/` only) may run beside it; Horizon steps wait.
- **Rejected: a git worktree for LIVE.** A worktree holds only committed files, so it has no
  `.env` and none of the uncommitted strata or question files the live stage reads and writes.
- A second figure in parallel gets its own BUILD tab and runs only part A beside the first.

**Temporary files.** Every temporary file lives in `_tmp/` at the repository root, which is
gitignored, and nowhere else: briefs, delivered files, Claude Code's helper scripts, backups and
logs. Claude Code can't read `~/Downloads`, so every prompt names `_tmp/` for its scratch work.
A file delivered from the design chat is named by its tag (below), e.g.
`_tmp/BRIEF_BUILD_P9-F12_06-recipe_part-a.md`; Claude Code's own scratch files are
`_tmp/<figure>-<purpose>.<ext>`, e.g. `_tmp/f12-inventory.py`; work with no figure uses its item
instead, e.g. `_tmp/r4-apply.txt` for class round 4. Every closing commit script
clears it after the push: `rm -rf _tmp && mkdir _tmp`.

**Commits.** Never `git add -A`. Every commit is a script from the design chat that:

- runs inside `( … )`: a bare `set -e` pasted into an interactive shell closes the terminal at
  the first error;
- refuses to start unless the git identity is the noreply address and nothing is staged;
- stages an explicit list of paths and prints what is staged;
- refuses to commit if anything outside the list is staged, or anything under `_tmp/` or named
  like a brief.

A heredoc's terminator must stand alone at the start of its line: the stray "EOF" at the end of
`abb3ded`'s message came from one that didn't register.

**Instructions.** Each block is one action, followed by what to paste back; nothing important is
left only in the prose around the blocks. Every block carries a tag, one string used as its
heading, as its first line inside (a `#` comment in a command; the first line of a prompt or a
brief) and, for a file, as its name:

`KIND_TARGET_PHASE_STAGE_notes`

Fields are joined by `_` and words inside a field by `-`; only letters, digits, `_` and `-`, so
the tag is a valid filename as it stands, and a file adds `.md` or its own extension.

| Field | Values |
|---|---|
| `KIND` | `CMD`, shell run in the owner's terminal · `BRIEF`, a file saved into `_tmp/` and read by a tab · `INSTR`, a prompt pasted into a Claude Code tab |
| `TARGET` | `TERMINAL` · `BUILD` · `VERIFY` · `LIVE`; a brief's target is the tab that reads it |
| `PHASE` | the phase and the work item: `P9-F12` (figure 12), `P9-R4` (class round 4) |
| `STAGE` | a two-digit number, unique within the work item and never reused, then the stage: `setup`, `fetch`, `survey`, `recipe`, `verify`, `horizon`, `window`, `probe`, `close`, `docs`, `fix` |
| `notes` | a few lowercase words: what it does, or what to paste back |

Examples: `CMD_TERMINAL_P9-F12_03-fetch_six-texts-rdf`; `INSTR_BUILD_P9-F12_04-survey_paste-report`.

**Long blocks come as scripts** (owner, 2026-12-10: long pastes break). Anything longer than a few
lines is a file named by its tag, with its SHA-256; the inline block moves it into `_tmp/`, checks
the hash and runs it (`bash _tmp/<tag>.sh`); a script starts with
`cd "$(git rev-parse --show-toplevel)"`. A block that depends on another tab's step names that
step and says to wait for it: figure 12's split was written while Tab VERIFY ran (Decisions O54).

---

## 4. The corpus standard

Runtime corpora contain **primary authored material only** — books, essays, letters,
notebooks, speeches, sermons/epistles, plays, poems, fiction, scientific papers, treatises.
Authored-but-unpublished material counts (Marcus's notes, Paul's letters). Secondary
scholarship may assist curation and builder understanding but **never enters the runtime
corpus.** If a work is not in a figure's Corpus Manifest, the runtime figure may not use it.
Use one approved public-domain English translation per non-English work, recording translator
and edition.

**Corpus texts and built indexes are NOT committed to the public repository** — only the
Manifests, chunking config and build/acquisition scripts are (a reproducible recipe; see
Decisions). This keeps the repo the source of truth for *behaviour* without making it a
redistribution of translations that may not be cleared everywhere.
