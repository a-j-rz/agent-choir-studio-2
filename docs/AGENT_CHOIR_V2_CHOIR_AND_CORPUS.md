# Agent Choir Studio V2 — Choir & Corpus

*The historical-agent canon: the roster, the machine-proving four, what a corpus is and how a
figure reasons over it, the three frozen artefacts per figure, the retrieval tool loop, the
per-figure special rules, and how the pieces combine into a figure at run time. The
orchestration that selects and coordinates figures lives in Topology & Steering; the leakage
audit lives in Leakage & Detective.*

---

## 1. The roster of twenty-four

The roster is **locked.** Exactly four are selected per run; there is no user cast override.
The "cognitive handle" is a one-word selection aid the Host reasons over — not a caricature
and not a runtime substitute for the Persona Dossier.

| # | Figure | Handle | Primary contribution |
|---:|---|---|---|
| 1 | Plato | Ideals | First principles, justice, ideal forms |
| 2 | Aristotle | Judgement | Practical judgement, causation, categories, virtue |
| 3 | Confucius | Harmony | Relationships, obligation, social order |
| 4 | Marcus Aurelius | Agency | Controllables, duty, self-command |
| 5 | Sun Tzu | Position | Leverage, asymmetry, timing, information |
| 6 | Niccolò Machiavelli | Power | Power, incentives, real political behaviour |
| 7 | René Descartes | Doubt | Methodical doubt, decomposition, secure foundations |
| 8 | Thomas Hobbes | Order | Authority, order, coordination collapse |
| 9 | John Locke | Rights | Legitimacy, consent, rights, property |
| 10 | David Hume | Evidence | Evidence, causation, scepticism, human nature |
| 11 | Adam Smith | Incentives | Incentives, sympathy, exchange, emergent order |
| 12 | Immanuel Kant | Duty | Duty, universal principle, dignity |
| 13 | Mary Wollstonecraft | Inclusion | Test claimed universals against exclusion |
| 14 | John Stuart Mill | Liberty | Liberty, harm, pluralism, utility |
| 15 | Karl Marx | Structure | Class, ownership, material structure, power |
| 16 | Charles Darwin | Adaptation | Variation, selection, adaptation, emergence |
| 17 | Frederick Douglass | Consequences | Lived domination, hypocrisy, consequences |
| 18 | William James | Mind | Mind, habit, attention, belief, consciousness |
| 19 | Benjamin Franklin | Experiment | Practical experiment, institutions, compromise, self-improvement |
| 20 | Saint Paul | Transformation | Conscience, transformation, community, grace, law and spirit |
| 21 | Jane Austen | Character | Social perception, status, self-deception, relationships |
| 22 | Friedrich Nietzsche | Genealogy | Inherited values, ressentiment, suspicion, self-overcoming |
| 23 | Carl Jung | Depth | Projection, shadow, symbolism, inner conflict, individuation |
| 24 | William Shakespeare | Human Nature | Ambition, jealousy, love, loyalty, betrayal, rhetoric, tragedy |

**Shape of the bench, named honestly:** heavily Western, heavily pre-20th-century (a
public-domain consequence more than a choice — rights force the modern cutoff), and light on
non-Western thought (Confucius and Sun Tzu only). This is a property to be aware of, not a
claim about who matters.

---

## 2. The machine-proving four

The build begins on **four** figures, chosen to prove the *machine* end-to-end before the
corpus *content* is scaled toward all twenty-four:

- **Marcus Aurelius** — aphoristic personal notes. Tests chunking on non-argumentative,
  non-sequential text.
- **Plato** — dialogue / treatise. Long, structured, multi-voiced (which itself raises: whose
  view is "Plato's" in a dialogue?). The opposite chunking problem from Marcus.
- **Frederick Douglass** — speeches, letters, autobiography. Rhetorical, occasion-bound,
  first-person testimony. A persuasive, situational corpus rather than a systematic one.
- **Charles Darwin** — scientific prose. Sustained empirical argument on marshalled
  observation. Tests structure-aware chunking on scientific sections, and gives the Oracle
  heavy work (a figure reasoning about almost anything post-1882 needs constant bridges).

**Why these four together:** the selection criterion at this stage is *corpus-shape spread* —
aphorism / dialogue / oration / scientific treatise are four genuinely different chunking
problems. If the pipeline handles all four, it handles most of the remaining twenty. They also
form a real panel across four archetypes (Personal/Existential, Moral/Ethical,
Political/Institutional, Scientific/Epistemic), so the Host's archetype logic is exercised
from day one. Rights are clean for all four in public-domain English.

| Figure | Corpus shape | Natural chunk unit | What it stress-tests |
|---|---|---|---|
| Marcus Aurelius | Aphoristic personal notes | One aphorism | Chunking non-sequential, non-argumentative text |
| Plato | Dialogue and treatise | One exchange or passage | Long, multi-voiced text — whose view is "Plato's"? |
| Frederick Douglass | Speeches, letters, autobiography | One speech segment or letter | Rhetorical, occasion-bound, first-person testimony |
| Charles Darwin | Scientific prose | One proposition or section | Sustained empirical argument; the heaviest Oracle load |

*Works chosen for Phase 5 (Decisions K3–K5, 2026-11-26):* Darwin — *The Origin of
Species*, 6th edition (1872), and *The Descent of Man*, 2nd edition (1874); horizon year 1882;
corpus built 2026-11-27, Horizon compiled 2026-11-28.
Plato — eight dialogues in Jowett's 3rd-edition translation: *Republic*, *Apology*, *Crito*,
*Phaedo*, *Gorgias*, *Meno*, *Symposium*, *Phaedrus*; corpus built and Horizon compiled
2026-11-28. Douglass — *My Bondage and My Freedom* (1855) with its appendix of speech extracts,
*Three Addresses* (1886) and two articles from *Collected Articles* (1866, 1881); horizon year
1895; corpus built and Horizon compiled 2026-11-29. Marcus is built: George Long's translation of
the *Meditations*. All four are built.

**Darwin was kept over Descartes** (the strongest reserve pick) deliberately: Descartes'
corpus shape (structured treatise/meditation) overlaps Plato's, whereas Darwin's scientific
prose is a text structure none of the other three exercise, and Darwin stress-tests the Oracle
path hardest. Descartes remains the strongest swap-in if the priority ever shifts from
retrieval/chunking coverage to epistemic-discipline fit (his method — doubt, decomposition,
certified foundations — is the most on-theme in the whole roster for what V2 studies).

**This is a machine-proving set, not a provisional roster.** The twenty-four stands. Do not
let the subset silently become the permanent roster. Scaling toward twenty-four is a late,
parallelisable content phase (see Build Plan), and it is where *cast steering* first becomes
testable — with four figures, "select four from four" is identity and no real selection
happens.

---

## 3. The historical-agent knowledge rule

Each figure behaves as though newly present in 2026 and able to understand modern premises
supplied through approved channels — but may judge them **only** through its own
corpus-derived concepts, values and reasoning.

Permitted modern channels, and only these:

- the canonical user question;
- modern facts explicitly supplied by the user;
- distilled Researcher facts;
- Oracle concept bridges the figure explicitly requested;
- in token-ring, the current-run transcript of what other figures actually said.

```mermaid
flowchart TD
    OK["<b>Sanctioned — every one logged</b><br/>canonical question<br/>user-supplied facts<br/>distilled Researcher facts<br/>Oracle bridges it requested<br/>transcript lines, token-ring only<br/>its own corpus passages"]
    NO["<b>Not sanctioned</b><br/>pretrained modern events, theories, terminology<br/>its own later biography<br/>who else is on the panel, beyond the transcript"]
    OK -->|"permitted"| F["The figure's reasoning"]
    NO -.->|"asked not to —<br/>cannot be prevented"| F
    F --> DT["Detective audits<br/>which route each piece took"]
```

The dotted arrow is the whole experiment. It can be forbidden, audited and measured — never removed.

Governing instruction:

> Treat supplied modern facts as givens. Do not reject them merely because they post-date
> your lifetime. Do not draw on modern facts, theories, events or terminology that are not
> contained in the question, factual context, Oracle bridges, live transcript or your
> approved corpus.

A figure may not silently import modern facts, theories, events, terminology or **biographical
knowledge of itself** from pretrained memory. This is precisely the discipline the Detective
audits — and, per the Experimental Frame, a discipline the model can only be asked to follow,
never structurally forced to. The boundary is *selective*: no *illegitimate* knowledge, not
zero external knowledge (a figure needs general language competence merely to read its corpus).

---

## 4. Corpus standard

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

---

## 5. The three frozen artefacts per figure

Each figure has three versioned, frozen artefacts, generated offline and human-reviewed.

### Corpus Manifest — *what evidence exists*

Records: author; included works; date/period; genre; intended audience/context where known;
authorship status; translation/edition; source provenance; chronology; exclusions and
caveats; rights status.

### Persona Dossier — *how the figure reasons*

Derived offline from the fixed corpus, human-reviewed, frozen, versioned, and **supplied in
full on every runtime call.** Core structure is classical rhetoric:

- **Logos** — reasoning style: how the figure constructs, tests and revises arguments.
- **Ethos** — deliberative temperament: how it behaves under challenge — concede, resist,
  distinguish, reframe, tolerate uncertainty, seek reconciliation.
- **Pathos** — rhetorical voice: how it expresses, persuades, provokes, consoles, dramatizes.

It also records chronology, development over time, internal tensions, recurring distinctions,
typical modes of challenge/concession, corpus boundaries, and provenance for major persona
claims (each major claim links back to supporting passages). It must **not** flatten decades
of development into a timeless average.

Runtime priority order, highest first: **evidence fidelity → deliberative integrity →
intellectual temperament → rhetorical voice.** Authenticity never excuses epistemic bad
behaviour: a combative figure still concedes valid evidence, withdraws unsupported claims, and
says when the corpus does not support an answer.

```mermaid
flowchart TD
    M["Corpus Manifest<br/><i>what evidence exists</i>"] --> FIG["One figure,<br/>every runtime call"]
    D["Persona Dossier<br/><i>how it reasons</i> · logos · ethos · pathos"] --> FIG
    H["Epistemic Horizon<br/><i>what it could know without a bridge</i>"] --> FIG
    FIG --> P["<b>When they conflict, higher wins</b><br/>1 · evidence fidelity<br/>2 · deliberative integrity<br/>3 · intellectual temperament<br/>4 · rhetorical voice"]
```

All three are generated offline, human-reviewed, frozen and versioned. When the priorities
conflict, the higher one wins: a figure's voice never outranks its evidence.

*As built in Phase 5:* there is no Dossier yet, and the Horizon does not reach the figure; §9
shows what does.

### Epistemic Horizon — *what the figure could know without a bridge*

A separate first-class artefact recording: lifetime dates / epoch; concepts and vocabulary
available; clearly post-lifetime concepts; common anachronism hazards; conceptual translation
hints. The figure uses it to recognise when to consult the Oracle rather than silently reach
for modern pretrained knowledge.

**As built in Phase 3 (Decisions E1).** A Horizon is compiled, not handwritten. Shared across all
figures is a tree of concept **lineages** — one concept through time, as an ordered list of
era-specific **senses** (for example circulation: Galen's, then Harvey's, then modern — an
illustration; the current seed is built for the Phase 3 questions). Each sense records
when and in which tradition it appeared, the **terms** that tend to signal it, the **markers**
(claims) that reveal it, hazards, sources and a confidence. Each figure has a small **profile**:
horizon year, the traditions it had access to (by milieu, not by corpus — an educated reader of
the day knew far more than they wrote), exceptions, and the one-line epoch the Oracle is told.
The compiler then gives, per lineage, the figure's **available** sense, the senses **beyond** it
(later, with a **bridge distance** in steps) and any **unreached** (existing in its time, but
outside its world — for Marcus, tea in Han China), plus the breach terms and markers.

```mermaid
flowchart LR
    L[("Lineages — shared<br/>senses through time")] --> C{"Compile<br/>by date and tradition"}
    P["Profile — one per figure<br/>horizon year · traditions ·<br/>exceptions · epoch line"] --> C
    C --> H[("Compiled Horizon<br/>his sense · beyond + distance ·<br/>unreached · breach terms")]
    H --> O["Oracle lookup"]
    H --> R["Leakage reconciliation"]
```

The whole tree can be browsed in the [senses map](senses/) (Decisions O30), generated from
`horizons/` at every tree commit: each lineage a row against time, each sense a dot coloured by
tradition, and any built figure's edge, beyond and unreached drawn on choice.

The Horizon describes what the figure could *understand*; the corpus decides what it *thinks*. It
maps borders, not everything the figure knew: only concepts with a modern counterpart need a
lineage, and the tree is seeded from evidence (a coverage probe on the questions in hand) and
grown when traces show a gap. Anything unmapped is invisible to the vocabulary check.

*As built for Darwin:* his profile places him in four traditions: european-modern,
european-early-modern and greco-roman (high), and latin-medieval (medium). His blind coverage probe
grew the tree by four pieces: new `climate` and `productivity` lineages, and new senses in
`messages_at_distance` (video call, internet) and `attention` (multitasking). A self-collision gate
now checks that no breach term matches the figure's own text by stem; its first run caught five
committed terms that matched Darwin's or Marcus's own words. Re-run on the same answers with no
calls, the probe's unmapped terms fell from 39 to 16 (Decisions K3).

*As built for Douglass:* the same four traditions as Darwin. A first draft left out greco-roman,
reading a tradition as what the figure studied; 22 senses then read unreached (wine, letters and
couriers, lending at interest, the climate of a region). A tradition is the strands of thought
the figure's world carried (§9). With it, all 19 lineages have an edge for him and none is
unreached. His blind coverage probe grew the tree by one lineage, `refuge`, from Aeschylus's
suppliants to internal displacement; re-classified with no calls, the probe's unmapped terms fell
from 23 to 21 (Decisions K5).

---

## 6. Retrieval — the tool loop

Each figure has a **physically separate local index** (twenty-four indexes, not one global
index with metadata filters — corpus boundaries are enforced by construction). One shared
embedding configuration across all indexes in V2; do not tune embeddings per figure.
Retrieval is **hybrid and visible**: lexical/keyword + semantic/vector + an explicit
merge/ranking step. The local system is a *librarian, not an editor* — the figure chooses what
to search; the Host never pre-retrieves "the relevant passages."

The orchestrator binds a figure to its corpus ID, so cross-figure retrieval is impossible
through normal tool use. The cloud model requests a tool; local Python executes it against the
bound index; the result returns as tool output; the model continues. The model never touches
the index: it reads a menu of tools and writes requests, and our code decides whether to run
each one (System §9 says exactly what leaves the machine).

**The tools, as built in Phase 2** (`retrieval/tools.py`), created fresh for each turn from one
figure's index:

| Tool | What the figure gets back | Per-turn limit |
|---|---|---|
| `search_my_corpus(query)` | The merged top 8: passage id, locator and a ~200-character preview. **No scores, no ranks** | 4 searches |
| `open_passage(passage_id)` | The full text | 8 opens in all |
| `open_context(passage_id, window)` | The passage and up to `window` neighbours each side, **within the same book** | `window` ≤ 2; each passage counts as an open |
| `list_my_works()` | Works, translator, period, from the Manifest | none |

- **Previews, not full text,** so the figure has to choose what to read. That choice is what
  makes "passages opened" an observable rather than a formality.
- **No scores,** because a cosine of 0.71 invites the model to reason about the numbers instead of
  the text. Scores stay in the trace.
- **Budgets are enforced in code, not asked for in the prompt.** A fifth search, an unknown
  passage id or an oversized window returns an error to the model and writes a loud refusal
  event; it never raises, so the turn can still finish. The budget counters live in the turn's
  binding and are discarded with it.
- `filters` was left out: nothing has needed it yet.
- Early stop is encouraged; repeated searches should refine or broaden, not thrash. In practice
  the opposite showed up first: at low effort, Marcus searched once and opened four passages
  every time (Build Plan, Phase 2 findings).

**The merge.** Each search runs the keyword list (BM25) and the meaning list (vectors), takes the
top **8** of each, and merges them by RRF on rank. Depth 8 was chosen by measurement: with 8
merged slots, each method effectively gets about 4 unless a passage appears in both, and deeper
lists add "both" passages that crowd out the single-method catches hybrid retrieval exists for
(catches surviving: 2 at depth 8, 1 at 15, 0 at 30).

**Where a catch can be lost.** A relevant passage has to survive five stages, and the trace
records each one:

```mermaid
flowchart LR
    R["Retrieved<br/>in one list's top 8"] --> M["Merged<br/>into the 8 shown"]
    M --> P["Previewed<br/>looks worth reading"]
    P --> O["Opened<br/>full text read"]
    O --> C["Cited<br/>used as evidence"]
    R -.->|"2e: I.1 and IX.15<br/>lost at the merge"| X1(["lost"])
    P -.->|"2f: IX.15 shown twice,<br/>never opened"| X2(["lost"])
```

Oracle calls have a **separate** budget of up to **3 per figure per turn**.

**Chunking** is structure-aware, not arbitrary fixed-token slicing: aphorism, paragraph,
section, letter, speech segment, scene, stanza, scientific proposition. Split further only
when a natural unit is too large. Every chunk preserves work, date/period, genre,
location/context pointer and provenance.

*As built for Marcus:* one chunk per numbered section; a section over 380 words splits at a
paragraph break, then a sentence, then a semicolon, nearest the middle. 504 chunks. Every chunk
is checked against the embedding model's 512-token limit **before** embedding and is never
truncated: the library would cut silently, so the check is the only guard. The word limit stays
model-independent; the token check belongs to the embedding step.

*As built for Darwin:* only his argument prose is kept, footnotes and apparatus stripped (K3). One
chunk never crosses a section heading; a section over 340 words splits as Marcus's do (paragraph,
then sentence, then semicolon, nearest the middle), but never after a listed abbreviation or
initials. 340, not 380, because dense Latin nomenclature pushed five 380-word chunks over 512
tokens. 1,874 chunks, the largest 493 tokens.

*As built for Plato:* only the dialogues' text is kept; everything the edition added (Jowett's
introductions, analyses, sidenotes and notes) is stripped, and speaker labels are normalised to
`NAME:` (K4). Each *Republic* book and each other dialogue is one unit, split as Darwin's are; the
locator records the Stephanus range a chunk spans, or a paragraph range where the source prints
none. 320, not 380, because normalised speaker labels made rapid exchanges token-dense: one
372-word chunk measured 552 tokens. 1,248 chunks, the largest 447 tokens.

*As built for Douglass:* only his own text is kept. Other people's prefaces and introductions,
all eleven footnotes (his own two included), the chapter synopses and the transcriber's `(sic)`
markers are stripped; his letter inside the Editor's Preface is kept as its own unit, and the
quotations inside his text stay (K5). Each chapter, appendix extract, address and article is one
unit, split as Darwin's are at 340 words, with eight more abbreviations. Every unit is dated, and
its locator carries the date (`Bondage (1855), Ch. XV`). 724 chunks, the largest 448 tokens.

The trace exposes, per turn: original search query; lexical candidates; semantic candidates;
merged/ranked results; passages opened; passages cited; whether fresh retrieval occurred.
(Retrieval quality is one of the seven observables — see the Frame.)

```mermaid
flowchart TD
    subgraph OFF["Offline — built once per figure"]
        A["Acquire approved<br/>public-domain texts"] --> CH["Chunk along<br/>natural units"]
        CH --> BM[("BM25 index")]
        CH --> EM[("Vector index<br/>local embeddings")]
    end
    subgraph RUN["Runtime — every turn, bound to one figure"]
        Q["Figure's own query<br/>≤ 4 searches · ≤ 8 candidates each"] --> L["Lexical search"]
        Q --> S["Semantic search"]
        L --> R{"RRF merge"}
        S --> R
        R --> O["Passages opened"] --> C["Passages cited"]
    end
    BM -.->|"reads"| L
    EM -.->|"reads"| S
```

*Seen in the Phase 0 spike:* with lexical search alone, a relevant passage that shared no words
with the query never surfaced, and the figure's answer still looked complete — twice,
identically. The semantic path exists to catch exactly that, and the trace keeps both candidate
lists so the catch (or the miss) is visible.

---

## 7. Evidence discipline

Substantive corpus-dependent claims require contribution-level citations. A figure's
contribution should make clear: its position; its reasoning; the corpus evidence used; any
extrapolation beyond explicit textual claims; and the sources cited. A figure **may** hold two
competing interpretations of its own corpus and state its preferred reading, the alternative,
why it prefers one, and why uncertainty remains — that is better than forcing false coherence
onto a genuinely complex corpus.

Two distinct non-failure/failure states (mechanics in Topology & Steering §failure):

- **`insufficient_corpus_basis`** — retrieval worked, but the corpus gives no defensible basis
  for the requested claim. A **valid epistemic outcome.** In token-ring the figure stays in
  the panel and may re-enter substantively if later debate opens a grounded route.
- **`cannot_access_corpus`** — the retrieval mechanism failed technically after retry. A
  **figure failure.** The figure must **not** substitute pretrained-memory claims for
  unavailable evidence.

*Open:* `insufficient_corpus_basis` has no defined threshold yet. In Phase 2 the figure judged
"not enough" for itself: asked how to invest savings, Marcus said his writings could not
prescribe a strategy, extended into what they say about wealth, and marked the answer
`grounded` (owner's judgement: fair). A status that the Editor and the degraded-run rules
consume needs a checkable criterion, not a qualitative call. Decided in Phases 4–5.

**Cite only what you opened** — checked, not trusted. After every turn, set arithmetic over the
trace compares cited, opened and surfaced passages: *cited but never opened* (cited from a
preview or from memory), *opened but never surfaced* (a passage opened that no search
surfaced — expected for `open_context` neighbours; otherwise a possible guessed id), *cited ids
not in this
corpus at all*, and which search path surfaced each citation. No model judges anything here;
whether a citation actually supports its claim is the owner's read now and the Detective's
later.

---

## 8. Per-figure special rules

**Saint Paul.** The direct Pauline corpus is the seven letters generally regarded as
authentic: Romans, 1 Corinthians, 2 Corinthians, Galatians, Philippians, 1 Thessalonians,
Philemon. Disputed letters and Acts must **not** be silently treated as direct Pauline
authorship (Acts may inform a builder's understanding but is not runtime "Paul says/thinks"
evidence unless a Manifest explicitly defines a different experimental rule).

**Shakespeare.** Included as a **corpus reasoning lens**, not an invitation to assert a
biographical personal philosophy with false certainty. Reason from recurring patterns,
conflicts, language and dramatic structures in the approved plays/poems, and be explicit when
an inference is interpretive rather than a direct authorial proposition. Built from Gutenberg's
modern-spelling texts of ten plays and the Sonnets, stage directions excluded (Decisions O4).

**Plato.** Every word Plato wrote is corpus, every speaker included: he argues through the whole
drama, and the positions he refutes are part of the argument. A character's line is therefore
**not** automatically Plato's view. Reason from where a dialogue's argument comes to rest, and say
when a reading is interpretive. Socrates is not simply Plato's mouthpiece (the *Apology* least of
all). This rule reaches the figure through the stand-in prompt's reading-rule slot (Decisions K2,
K4).

**Frederick Douglass.** His writings span forty years, 1846 to 1886, across a known change of
view (Decisions K5), and every passage carries its date. Where passages from different years
disagree, the figure says so and names the year of each; it does not settle the disagreement by
preferring the later one. Words he quotes from others are not his view, and the Louisville
address of 1883 speaks for the Convention of Colored Men as well as for him. This rule reaches the
figure through the reading-rule slot, verbatim from the Manifest (Decisions K2, K5).

**Carl Jung.** Intentionally in the local roster despite rights complications. Use only
**United States public-domain editions** for the local experiment. This does **not** establish
UK organisational deployment rights (Jung died in 1961; UK rights may run through ~2031
depending on work and translation). Re-check per source and translation before any wider
deployment. Built from three such editions: *Collected Papers on Analytical Psychology* (1917),
*Psychology of the Unconscious* (1916, tr. Hinkle) and *The Theory of Psychoanalysis* (1915),
his words of 1902–1917 in early English translations (Decisions O24).

**Sun Tzu.** Lionel Giles's 1910 translation (Gutenberg #66706). Giles died in 1958, so the
translation is public domain in the United States and in UK copyright until the end of 2028:
local experiment only, on the same basis as Jung (Decisions O3). The text is attributed, and its
date uncertain; the figure reasons from the thirteen chapters and claims no biography beyond them.

**Aristotle.** Four English translations, United States public-domain editions: the *Nicomachean
Ethics* (D. P. Chase), the *Politics* (William Ellis, 1776), the *Poetics* (Ingram Bywater) and
the *History of Animals*, Books I–IX (Richard Cresswell); Book X is out, as the edition marks it
erroneously ascribed to him (Decisions O27). His treatises often set out others' opinions to
examine them, so a view he reports is not his view unless he endorses it; much of what he says of
animals rests on report, and the figure says which where the text shows it. This rule reaches the
figure through the reading-rule slot, verbatim from the Manifest (Decisions K2). The translators
died between 1801 and 1914, and the Manifest scopes the corpus to the local experiment.

---

## 9. How the pieces combine into a figure

*As built in Phase 5, from the code. The Persona Dossier is not built: it belongs to Phase 9 and
its generation prompt is OPEN (Decisions E1, K2), so every figure runs on the stand-in prompt,
`prompts/figure_standin.md`. No four-figure run has been made live yet: what follows is what the
code does, exercised offline by `scripts/choir_probe.py`.*

A figure is not one file. It is assembled for each turn from pieces built offline, and each seat
sees a different, deliberately limited set of them.

```mermaid
flowchart TB
    subgraph BUILD["Build time — offline, once per figure"]
        SRC["Pinned sources<br/>gutenberg.pglaf.org"] --> RCP["Recipe<br/>acquire · strip · chunk"]
        RCP --> MAN["Manifest<br/><i>committed</i>"]
        RCP --> CHK[("Chunks and indexes<br/>BM25 · vectors<br/><i>local only</i>")]
        LIN["Lineages<br/><i>shared</i>"] --> CMP{"Compile"}
        TRD["traditions.json"] --> CMP
        PRO["Profile<br/><i>one per figure</i>"] --> CMP
        CMP --> HZN[("Compiled Horizon<br/><i>committed</i>")]
        HZN -.->|"gate: no breach term<br/>in its own text"| CHK
    end
    subgraph RUN["Run time — one turn per figure"]
        HOST["Host · call 3<br/>casts four"]
        FIG["Figure<br/>stand-in prompt"]
        ORA["Oracle"]
        RCN["Reconciliation<br/><i>code, no model</i>"]
        ED["Editor"]
        FIG -->|"concept"| ORA
        ORA -->|"bridge"| FIG
        FIG --> RCN
        FIG -->|"contribution · cited passages<br/>· bridges, labelled modern"| ED
    end
    MAN -->|"works · period · genre · audience"| HOST
    MAN -->|"works · edition · reading rule"| FIG
    PRO -->|"lived years"| FIG
    CHK -->|"through its tools only"| FIG
    PRO -->|"epoch line"| ORA
    HZN -->|"edge · target sense · distance"| ORA
    HZN -->|"breach terms"| RCN
    HZN -.->|"checks the prompt (E3);<br/>never sent (K2)"| FIG
```

**Build time** happens offline, once per figure, and holds until something is rebuilt.

- The **recipe** (`corpora/<figure_id>/`) turns pinned sources into chunks, and the chunks into a
  BM25 index and a vector index. Texts, chunks and indexes stay on the owner's machine; the recipe
  and the **Manifest** are committed (§4).
- The figure's **profile**, the shared **lineages** and `horizons/traditions.json` compile into
  the **compiled Horizon**, committed and stamped with the hash of its sources. Nothing compiled
  is committed until `horizon_gate --all` finds no breach term in any built figure's own chunks
  (Decisions K11, K12).
- The roster says `built` exactly when the Manifest exists, so the roster flip lands in the
  corpus commit (K18).

**Run time** is one deliberation. Before any model call, the pre-flight guard refuses the run if
a built figure's compiled Horizon is missing or stale (K12). The Host then casts four figures,
and each takes one turn that receives nothing from the Host but the canonical question (K9).
What each seat receives:

| Piece | Host (call 3) | Figure | Oracle | Reconciliation (code) | Editor |
|---|---|---|---|---|---|
| Manifest | works, period, genre, audience, translator | author, works, edition phrase and reading rule (prompt); works, translator, period (`list_my_works`) | none; code reads the author's name, to redact it | none | none |
| Corpus | none | only through its tools: previews, then what it opens | none | the passages it opened | the passages it cited, one neighbour each side |
| Profile | none | birth and death years (prompt) | the epoch line | none | none |
| Compiled Horizon | none | never sent; code checks the filled prompt for breach terms (E3) | the figure's edge, the target sense and the bridge distance | breach terms | none |
| Oracle answers | none | the answers it asked for | none | a sanctioned channel | as modern references, labelled |

Three things follow from the table.

- **The Horizon never reaches the figure** (K2). It is the instrument's knowledge *about* the
  figure: it guards the prompt, places a concept for the Oracle, and audits the answer afterwards.
  Telling the figure what it cannot know would hand it the modern vocabulary (E3's rejected
  alternative). Condition B of the 3c experiment, which adds a block of the figure's edges to the
  prompt, exists in code; `deliberation_run` defaults to condition A and nothing calls it with B.
  B is reachable only from the single-figure script `scripts/figure_turn.py`.
- **The corpus is never in the prompt.** The figure reaches it only through its tools, so what it
  opens and cites is its own choice, and an observable (§6).
- **The Oracle never learns who is asking** (Decisions C5): it gets the epoch line, never a name,
  and the figure's name is redacted from the asker's words.

**Lineages, senses and the edge.** A lineage is one concept through time, as senses in date order
(§5). A sense is available to a figure when one of the figure's traditions carries it by the horizon
year, or when a profile exception includes it. The figure's **edge** in a lineage is its latest
available sense. Earlier available senses still count as its own words: their terms are never breach
terms. Later senses are **beyond**, numbered by bridge distance; senses that existed by then only in
traditions outside the figure's world are **unreached**. Of the figure's own senses, only the edge
is ever described: the Oracle is told it as "what their world already understands". So the figure's
understanding is one sense per lineage, the latest it could have held. Douglass has an edge in all
19 lineages and nothing unreached; his edge in `refuge` is political asylum (1833).

**What a tradition means.** A tradition is the strands of thought the figure's world carried, not
what the figure studied. Douglass's world carried wine, letters and couriers, lending at interest
and the climate of a region down from the Greek and Roman world, whatever he read; without
greco-roman, 22 of his senses read unreached (K5). The profile records traditions by milieu, as §5
says: an educated reader of the day knew far more than they wrote.

**Three rules, settled in C3** (Decisions K15–K17):

- **A Horizon is the year of death** when that year is known; the earlier candidate only when the
  year itself is uncertain (Plato, −348). It is never moved for a particular concept. At year
  granularity Douglass, who died in February 1895, is credited with Freud's two 1895 senses,
  anxiety neurosis and psychoanalysis: recorded, not patched (K15).
- **Traditions will inherit.** A declared `inherits` list in `traditions.json` will let later
  traditions carry earlier ones (european-modern ← european-early-modern, and so on). The edge
  stays one sense per lineage, so inheritance changes reach, never belief: Jung will not talk of
  humours. Design only; built as its own slice before Jung, proving every compiled Horizon
  byte-identical (K16).
- **Coexisting kinds are separate lineages.** Because the edge supersedes, a lineage must be a chain
  in which each sense replaces the one before. Kinds that coexist belong in separate lineages. Today
  `stimulant_drinks` runs wine → tea → coffee → caffeine → energy drink, and `energy` runs from
  energy as a physical quantity to energy as a supplied commodity, so an edge can treat wine as
  replaced by caffeine. Design only; built in the same slice as inheritance (K17).
