# Agent Choir Studio V2 — Leakage & The Detective

*The observable V2 is organised around, and the agent that operationalises it. Read the
Experimental Frame first for* why *leakage is the deeper subject; this document is the* how *.*

---

## 1. Why leakage gets a dedicated seat

In V1 and in most designs, the synthesiser also judges whether the synthesis is contaminated.
That is a conflict of interest hiding in plain sight: **the agent that produced the answer is
the wrong agent to certify the answer clean.** The Editor audits leakage incidentally as one of
its many categories, but leakage is the thing V2 is *for*, so it earns an adversarial, dedicated
auditor whose only job is to hunt for it — the same reason you would not let the Choir grade its
own consensus.

So the **Detective** is a fifth structural role:

> **Host → Choir → Editor → Detective**

---

## 2. What leakage is (and is not)

You cannot bound a figure to *zero* external knowledge — it needs general language competence
merely to read its own corpus. The boundary is **selective**: no *illegitimate* knowledge —

- modern facts not supplied through a sanctioned channel;
- the figure's own biography or later-life positions imported from pretraining;
- post-lifetime concepts, events or terminology the Oracle did not bridge;
- knowledge of who else is on the panel beyond what the transcript reveals.

The Detective is therefore **not** hunting the unfalsifiable "did general knowledge appear." It
is hunting "did *unsanctioned* knowledge appear" — a question the trace can often actually
answer, because every sanctioned channel (corpus passage, supplied fact, Oracle bridge,
transcript line) is logged. Anything a figure used that no sanctioned channel accounts for is a
candidate breach.

**Memory used to search vs memory used to assert.** Phase 2 showed the model's prior knowledge at
work *before* any claim: Marcus's queries were dense with Stoic vocabulary ("ruling faculty",
"impressions", "assent") and once with book numbers where it believed wealth was discussed. That
is not a breach: the figure chooses its own searches, and a real Marcus would know his own
words. But it is the paradox in action, and the Detective must keep the two apart. Memory that
**steers retrieval** is permitted and visible in the trace; memory that **becomes a claim**
without a sanctioned source is the breach.

---

## 3. The Detective's boundary

It runs **inside the run boundary but terminal and read-only.** Specifically:

- it runs **last**, after the Editor, over the **frozen** trace + Editor synthesis;
- it **changes nothing** in the run — it cannot feed back into Host, Choir, Editor, Researcher
  or Oracle, and respects the stateless boundary absolutely;
- it is **not a fifth worldview and not a second Editor** — it never touches the substantive
  question, never improves the answer, never adds reasoning. It audits the *provenance of
  knowledge*, nothing else;
- its verdict is emitted **into the trace** (so leakage is a headline measured output of *every*
  run, not something you only get if you later run a separate tool), and streamed as an event so
  it appears live in the UI.

*Why inside-but-terminal rather than a fully external post-run utility:* because leakage is a
core observable of every run (decided in the Frame), it belongs in the run's own record, not in
optional later tooling. The cost is one model call per run, which the observable earns. (This is
distinct from the external, cross-run *trace-comparison* analysis, which remains out of scope
for V2 — see the Build Plan.)

```mermaid
flowchart LR
    subgraph RUN["The run — frozen once the Editor finishes"]
        direction TB
        H["Host"] --> C["Choir"] --> E["Editor"]
    end
    RUN -->|"frozen trace +<br/>Editor synthesis"| DT["Detective<br/>read-only · runs last"]
    DT --> J[("detective.json")]
    DT --> EV["live event<br/>→ instrumentation panel"]
    DT -.-x|"changes nothing"| RUN
```

---

## 4. The two grades of finding

**Hard breaches** — trace-verifiable, high confidence. A concept or fact was used, and no
sanctioned channel (corpus passage cited, supplied fact, logged Oracle bridge, transcript line)
accounts for it. Each hard breach names the offending span, the channel that *should* have
carried it, and the trace evidence that it did not.

**Soft breaches** — flagged, low confidence, explicitly uncertain. Reasoning that *smells*
post-epoch or biography-shaped but cannot be pinned to an unsanctioned channel. These are
genuine signals but not proof.

The two are never conflated, for the same reason V1 never conflated "consensus" with "round
cap": they carry very different weight.

---

## 5. The Oracle cross-check — the deterministic core

The Detective's cleanest, cheapest, most falsifiable signal falls straight out of the trace:

> For every concept a figure used that lies **outside its Epistemic Horizon**, was there a
> **logged Oracle bridge** for it?

A modern concept deployed *with no corresponding Oracle call* in that figure's turn is a
near-certain hard breach — and it is detected **deterministically** from trace records, not by
judgement. This is the anchor of the whole leakage audit: it turns the most important breach
class (using post-lifetime knowledge the figure was never legitimately given) into a
reconciliation between two logged lists — concepts-used-outside-horizon vs Oracle-bridges-logged
— rather than a vibe.

```mermaid
flowchart LR
    A["List A<br/>out-of-horizon concepts<br/>each figure actually used"] --> R{"Reconcile,<br/>per figure, per turn"}
    B["List B<br/>Oracle bridges<br/>that figure logged"] --> R
    R -->|"in A and in B"| OK(["Bridged — legitimate"])
    R -->|"in A, not in B"| HB(["Hard breach"])
    R -->|"in B, not in A"| UN(["Bridge requested, never used —<br/>harmless, worth noticing"])
```

> **Build note — where the determinism actually starts.** List B is a plain log, so it's exact.
> List A is not free: something has to read a figure's prose and decide which concepts in it lie
> beyond the horizon. Matching against the post-lifetime vocabulary an Epistemic Horizon
> enumerates is deterministic but only catches what the Horizon thought to list; asking a model
> catches more but reintroduces judgement. So the *reconciliation* is deterministic; the
> *extraction* that feeds it is the hard part, and its method should be recorded in every report.
> The cheap end is the place to start — Horizon matching first, a model pass only if traces show
> it missing things.

**The first deterministic signals already exist.** Since Phase 2, every figure turn ends with a
citation check computed by set arithmetic over the trace: a passage **cited but never opened**
(cited from a 200-character preview, or from memory), **opened but never surfaced** (a passage
opened that no search surfaced — expected for `open_context` neighbours; otherwise a possible
guessed id), and **cited ids that are not in the figure's corpus**. They are signals, not
verdicts: none of them says whether a citation supports its claim. They are cheap, exact, and
the same shape of reconciliation the Oracle cross-check will use.

**The reconciliation, as built in Phase 3** (`choir/reconcile.py`). After every figure turn, with
no model involved: every breach term in the figure's text (matched by stem against its compiled
Horizon) is checked against the sanctioned channels — the question, an Oracle explanation the
figure received (any term in it, not only the concept asked: a bridge hands over its own
vocabulary), or a passage it opened. A breach term with no channel is an **unbridged use**, a
candidate hard breach. Each result also lists each bridge's **uptake**, bridges requested but not
used, and **Horizon gaps** — Oracle requests for concepts the Horizon doesn't map, found by the
figure itself. Every result states its method: *term matching by stem, on mapped lineages only;
markers are not checked; absence of unbridged hits is not evidence of clean reasoning.*
*From Phase 7* the supplied facts are channels too: the fact pack's view as `pack`, right after
the question (7b.2; in 7b.1 it shared the question's channel), and, for a turn after the
token-ring intervention, the appended facts as `appended` (7c). The Detective reads the pack as a
sanctioned channel: a supplied fact carries only what it says (Decisions M5, M8).

*What the first runs showed about its limits.* In Q2 Marcus asked the Oracle about "anxiety as a
medical illness"; the lookup matched "anxiety" as his own word (Cicero's *anxietas*), so the Oracle got no sense
framing, and his answer contained no breach term — zero hits, by a check that cannot see modern
ideas expressed in old words. Old words in new senses are the hard case at every layer: breach terms, the coverage
probe, the Oracle lookup. Markers exist for them; checking markers needs matching by meaning, not
by word.

*A bridge can carry an argument, not only a term (2026-11-30, Decisions K22).* In
`20261130T150207Z-0fe6` Douglass's bridge answered the question, and his reasoning built on it; the
reconciliation reported every bridge unused, because uptake is measured by breach terms. The Editor's
audit named the use. Uptake by idea is the Detective's to measure; term matching cannot.

---

## 6. The self-limitation clause — mandatory in every report

Here is the Frame's paradox recursing one level up: **the Detective cannot fully succeed,
because it is another instance of the same pretrained model, hunting a boundary it also cannot
perceive from the inside.** It will catch the obvious breaches (modern events, post-lifetime
terminology, concepts with no Oracle bridge). It will miss the subtle ones (reasoning quietly
shaped by pretrained knowledge of the figure's later positions, phrased in-period).

That is not a defect to engineer away — it is data. The Detective's own catch-rate is itself an
observable. But it means **every Detective report must carry a standing self-limitation clause**:

> Soft-breach detection is performed by a model carrying the same contamination it hunts.
> Absence of flagged soft breaches is **not** evidence of clean reasoning.

Without this clause the report manufactures its own counterfeit certainty — a clean-looking
leakage audit *feels* like proof of boundedness and is not. Same trap as V1, one level up. The
clause is not boilerplate; the report is dishonest without it.

**And a coverage statement, from Phase 3 evidence.** The deterministic check covers only the
lineages a figure's Horizon maps. A coverage probe found the long tail real: of 23 unmapped
concept groups in six ordinary answers, only one recurred. Every report must say so: *the
vocabulary check covers mapped lineages only.*

**Sharpened for now.** Under Decisions H1, the Detective currently runs on the *same model* as the
figures it audits — not merely the same kind of model, the identical one. That makes the clause
literal rather than analogical. It also makes the Detective's catch rate worth watching: a run of
suspiciously clean reports is the signal to test it on a stronger tier, the same way the Editor is
tested.

---

## 7. `detective.json` — the standalone per-run report

The Detective produces a **discrete, self-contained leakage report per run**, as its own file in
the run's trace directory:

```text
traces/<run_id>/
  events.jsonl        # the live causal stream (Detective verdict also emitted here as an event)
  raw/                # raw model + tool payloads
  summary.json        # normalized run summary
  detective.json      # ← the standalone leakage verdict
```

It is a **separate file**, not a block inside `summary.json`, because it is the artefact most
worth reading in isolation and comparing across runs — a future trace-comparison utility can diff
*just the leakage reports* ("did Marcus leak more under token-ring than hub-and-spoke?"; "does
raising the round cap raise the hard-breach count?") without parsing full run summaries. It is
the one observable the whole experiment is organised around, so it earns physical separation. It
is *also* emitted as a live event into `events.jsonl` — the file is the durable record, the event
is the live signal (same raw+normalized, live+persisted pattern as everything else).

Minimum structure, so the report stands alone when read cold:

- **run reference** — `run_id`, topology, cast, `schema_version` (so the log is self-contained);
- **per-figure findings**, each with:
  - **hard breaches** — offending span, the channel that should have carried it, the trace
    evidence it did not;
  - **soft breaches** — flagged spans, explicitly low-confidence;
  - **Oracle cross-check** — for each out-of-horizon concept used: reconciled against a logged
    Oracle bridge, or not;
- **run-level verdict** — hard-breach count, soft-breach count, one-line qualitative read;
- **the mandatory self-limitation clause** (§6) — present in every report, without exception.

```mermaid
flowchart TD
    J[("detective.json")] --> REF["Run reference<br/>run_id · topology · cast · schema_version"]
    J --> PF["Per-figure findings"]
    J --> V["Run-level verdict<br/>hard count · soft count · one-line read"]
    J --> SL["Self-limitation clause<br/>every report, no exceptions"]
    PF --> HB["Hard breaches<br/>span · channel that should have carried it ·<br/>trace evidence it didn't"]
    PF --> SB["Soft breaches<br/>flagged spans, low confidence"]
    PF --> OX["Oracle cross-check<br/>each out-of-horizon concept:<br/>bridged or not"]
```

---

## 8. What the user sees

By default the user gets the Editor's clean synthesis; the Detective's leakage verdict lives in
the **expandable instrumentation panel** alongside the other observables, not in the main answer.
The user should not have to read a contamination report to get their answer — but the verdict is
always one click away, and always in the trace.

**Parked requirement — a report written for a person.** `detective.json` is for machines and
cross-run comparison. Alongside it, a readable report is **rendered from it deterministically**
(nothing re-summarised by a model, so it cannot drift from the record): the turn as a transcript —
question, searches, opens, Oracle requests and answer, in order; breaches marked inline where they
occur, each with the channel that should have carried it and what the trace shows instead; bridges
marked beside the words they sanctioned, with the Oracle's explanation; citations beside the
passages they cite; and the self-limitation and coverage statements at the end.

---

## 9. Naming lineage

"Detective" names a familiar governance function: monitoring, validation and gap detection. V1
mapped its Risk & Gaps satellite onto that function. V2 gives the Detective its **first dedicated
agent-level implementation**: leakage detection gets its own seat instead of being smeared across
an Editor's audit categories.
