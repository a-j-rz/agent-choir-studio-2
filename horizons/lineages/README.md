# Concept lineages

One file per lineage: `<lineage_id>.json`, shared by every figure (Decisions E1).

A lineage is one concept through time — an ordered list of era-specific senses, oldest first.
Each sense id starts with `<lineage_id>.`. Schema: `Lineage` in `epistemic/horizon.py`
(`schema_version` `"1"`): `lineage_id`, `label`, `lcc_class` (one Library of Congress main
class letter), `wikidata` (`Q…` or null), and `senses`, each with `available_in` (tradition,
`from` year — BCE negative, no year 0 — and precision), `prerequisites`, `terms`, `markers`,
`hazards`, `sources` and `confidence`.

Seeded only for the questions in hand; grown on trace evidence. After any edit, recompile
the affected figures: `python -m scripts.compile_horizon <figure_id>`.

## Open gaps, recorded not seeded

**Personal boundaries:** appeared in 2 of 6 answers in Darwin's coverage probe
(`traces/20261127T162636Z-919b`), with no natural home in an existing lineage. It gets a
lineage when a real run's trace shows it again.

**From Plato's coverage probe** (`traces/20261128T174834Z-686e`), recorded, not seeded: broad
modern vocabulary (industries, infrastructure, public health, journalism, misinformation,
consumers, sustainable products and change, international relief, global crises, technology,
willpower) and a digital fringe that sits near `messages_at_distance` (search engine, screens,
likes, recommendation, alerts). Each gets a lineage only when a real run's trace shows it again.
Machine intelligence, the one gap in both technology answers, was seeded as
`machine_intelligence`.

**From Douglass's coverage probe** (`traces/20261129T152716Z-600c`), recorded, not seeded: data
and algorithmic accountability (bias checks, algorithmic bias, meaningful consent, secondary
uses, independent audits, automated systems, human accountability), and migration
administration (temporary and humanitarian visas, labour and family pathways, regional mobility
agreements, planned relocation). Several extracted terms are old words given modern senses by
the extractor (output, deployment, bias, privacy; privacy as "the right to be let alone" dates
from 1890). Refuge and displacement, the gap in the climate question, was seeded as `refuge`.

**Tea's date:** `stimulant_drinks.tea` is dated 1658 (an English source) in
`european-early-modern`, and listed before coffee (1650). To be fixed against a source in a
lineage pass.

## Backfill of the first 19 lineages (coverage slice, 2026-12-05)

Every cell for the four profiled figures' traditions (greco-roman, latin-medieval,
european-early-modern, european-modern) was researched: 36 open cells. 14 gained a sense (13 new
senses; `attention.intentio` arrives twice); 22 are "researched, empty". A blind verifier decided
the same 36 cells independently and agreed on 22. The 14 disputes were settled by the cautious
rule (the option that gives the figure less) and are recorded here so the replay and the live
runs can overturn them:

- **Verifier: new sense; kept empty.** business_duties × european-early-modern (the chartered
  company, 1600); emergency_help × latin-medieval (hue and cry, 1285) and × european-early-modern
  (insurance fire brigades, 1680); habit × latin-medieval (infused habitus, Aquinas); mental_disorder
  × latin-medieval (acedia as sin, Cassian) and × european-early-modern (Willis's nervous
  disorders, 1667); messages_at_distance × european-early-modern (public post, 1635); refuge ×
  latin-medieval (church sanctuary, 431); rising_prices × latin-medieval (Oresme: debasement as
  the prince's fraud); stimulant_drinks × latin-medieval (aqua vitae; and a coexisting kind, so for
  the K17 split); stress × european-early-modern (Descartes's passions as bodily motions, 1649);
  interest_on_loans × european-modern (Bentham's Defence of Usury, 1787).
- **Verifier: reach; kept empty.** productivity × european-early-modern (Petty, 1683, before the
  listed 1776); trading_shares × european-modern (Foreign & Colonial Trust, 1868).
- **Both new, content differs; the narrower kept.** habit × european-early-modern (Hume's custom,
  1739, kept; Descartes's brain traces, 1649); price_and_value × european-early-modern (Locke's
  quantity and vent, 1691, kept; Petty's labour value, 1662); rising_prices × european-modern
  (1838 kept; the Bullion Report's paper depreciation, 1810); trading_shares × latin-medieval
  (Bazacle, 1372, kept; Venetian Monte shares, 1262); attention (one sense arriving twice kept;
  two senses).

**Recorded, not changed: listed origins the verifier found too late.** `productivity.labour` 1776
(Petty 1683, Plato's division of labour now its own sense); `mental_disorder.neurosis` 1769
(Willis 1667); `habit.nervous` 1890 (Descartes 1649); `business_duties.corporation` 1855 (VOC
shareholders' limited liability in practice, 1602); `interest_on_loans.central_bank` dated by the
Bank of England's founding (1694), though bank rate as a policy tool is 19th-century.

## Class round 1 (coverage slice, 2026-12-05)

The 36 lineages added here come from the class round (`horizons/probe_questions/classes/`,
`round1_results.json`): 19 Library of Congress classes, 57 blind questions, 750 extracted terms.
Triage followed the slice's rule. Near matches became term additions on existing senses when
real; non-concepts were dropped (named events, places and peoples; products; ordinary words;
concepts established before 500 BCE). The rest were grouped into lineage-sized concepts, and a
concept won a lineage if it was its class's most frequent or appeared under two or more
questions.

**Two readers, one finding.** Claude grouped the 655 unmapped terms into 53 groups (37
winners). A blind verifier grouped the same rows into 156 groups (101 winners). The two
mostly agree on *what* is there: 594 of 655 rows land in the same category (new / existing /
drop). Of the verifier's 101 winners, 86 fall inside Claude's groups as finer splits, 14 inside
rows Claude assigned to existing lineages, and 1 inside a drop. They
disagree on *grain*: under a "two or more questions" rule, a finer grain makes more winners. The
cautious rule took the coarser grain (fewer lineages, each with more terms).

**Disputed, not seeded:**
- `genetics` (Claude's group across C3 and Q2; the verifier split DNA ancestry from gene editing,
  so neither won). It qualifies in a later round if it recurs. Worth knowing: Mendel's sense
  should be dated by reception (1900), not publication (1866).
- The verifier's winners that Claude placed in existing lineages:
  - social-media platforms, digital access, content moderation and the web went to
    `messages_at_distance`;
  - AI-generated works and human-AI collaboration went to `machine_intelligence`;
  - digital wellbeing went to `attention`;
  - emotion regulation went to `stress`;
  - disaster risk got a new sense in `emergency_help`;
  - labour market went to `the_economy`;
  - conflict of interest went to `government_accountability`.
- Also not seeded: public goods, insurance and bureaucracy.

**Recorded, not seeded (single-question groups):** immigration control, intellectual property,
maritime regulation, secularism.

**Terms left out on purpose:** bare words that occur in the built figures' own texts in older
senses ("canal" in Plato's Critias, "torpedo" for the fish in the Meno, "transparency",
"co-operative", "streaming" and others). Distinctive multi-word terms carry the senses instead.
The self-collision gate is the check.

**The gate, first run (153 hits).** Bare terms whose stems match old words in the figures' own
texts were replaced by distinctive phrases: framing (frame), intersectionality (intersected),
digitization (digit), climate change ("climatical changes"), drone(s) (the hive's drones),
sustainability (sustain), imperialism (imperious), nationalism (nations), hospital
(hospitality), guild ("the guild of Asclepius"), subjective rights ("subject rightly"), and
"public opinion" and "natural right", which Jowett's Plato uses. Two hits were dating errors,
not term errors: Plato practises husbandry and reckons with counters, so those senses were
redated (Hesiod; Herodotus II.36) and are now his. "Labor market" and "mutual aid" occur in
Douglass and Darwin in their own senses, so they are no longer terms of the modern senses.
