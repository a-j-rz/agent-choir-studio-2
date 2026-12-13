# Concept lineages

One file per lineage: `<lineage_id>.json`, shared by every figure (Decisions E1).

A lineage is one concept through time — an ordered list of era-specific senses, oldest first.
Each sense id starts with `<lineage_id>.`. Schema: `Lineage` in `epistemic/horizon.py`
(`schema_version` `"1"`): `lineage_id`, `label`, `lcc_class` (one Library of Congress main
class letter), `wikidata` (`Q…` or null), and `senses`, each with `available_in` (tradition,
`from` year — BCE negative, no year 0 — and precision), `prerequisites`, `terms`, `markers`,
`hazards`, `sources` and `confidence`.

Seeded only for the questions in hand; grown on trace evidence. After any edit, recompile
the affected figures: `python -m scripts.compile_horizon <figure_id>`, then regenerate the
senses map: `python -m scripts.senses_map`.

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
Migration administration was seeded by class round 2 as `migration_control` (Decisions O36).

**Tea's date:** `stimulant_drinks.tea` is dated 1658 (an English source) in
`european-early-modern`, and listed before coffee (1650). To be fixed against a source in a
lineage pass. *Closed in class round 4 (O55):* 1658 kept, the first English advertisement; the
verifier's c. 1610 (Dutch imports) is the earlier reader's date, and the later is kept. The order
beside coffee is file order only.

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

## Sun Tzu's column: `chinese`, through 400 BCE (Phase 9, step 8)

**Scope.** The `chinese` column is researched through 400 BCE only, enough for both Chinese
figures on the roster (Sun Tzu, horizon −400; Confucius, died 479 BCE). A cell marked
researched with no Chinese sense means "none found by 400 BCE". A Chinese figure with a later
horizon reopens the column.

**Source rule.** A sense dated by 400 BCE rests on a source securely dated by then: oracle bones,
Western Zhou and Spring and Autumn bronzes, the Shijing (by c. 600 BCE), the Western Zhou chapters
of the Shangshu, the Chunqiu, and the Sunzi (−400, Decisions O13). The Zuo zhuan, Guoyu,
Analects, Mozi and later texts count as after 400 BCE.

**Method (Decisions O12).** Claude decided every cell, sealed (salted SHA-256 `c3ddce72…`); a
blind verifier decided the same 55. Agreement on sense against empty: 42 of 54 cells, habit then
open. The verifier found 20 Chinese senses, Claude 12. Where both found one, the cautious rule
kept the narrower content and the later date: every "extend a Greek sense" became a new Chinese
sense. The gate dry run on Sun Tzu's own text then reopened two cells where his text shows the
concept (shi as "energy"; truce, the verifier's covenants sense) and closed habit as empty.

**Disputed, kept empty** (verifier: a sense): agricultural_science (a farming calendar, −600);
algorithmic_decisions (divination as a decision procedure, −1200); attention (reverent vigilance,
jing, −1000); constitutional_government (the Mandate of Heaven, −1000); historical_method
(records as a mirror, −1000); nation (all under Heaven, −1000); public_education (royal schools,
−950); public_opinion_and_media (heeding the people's talk, −1000); scientific_disciplines
(eclipse records, −720); welfare_state (gleanings for widows, −600). Claude: computing (counting
rods, Sunzi I, −400).

**Disputed dates, the later kept:** colonialism.enfeoffment −1000 (Claude −1040);
identity.hua_yi −650 (verifier −1000); price_and_value.cowries_and_metal −400 (verifier −900);
recorded_media.inscribed_records −1000 (Claude −1200); stimulant_drinks.jiu −1000 (Claude −1040);
messages_at_distance.envoys_and_signals −400 (Claude −700). war_and_security carries both
readings: the verifier's covenants (reopened by the gate) and Claude's calculated war.

**Re-terms from the gate dry run** (70 hits on Sun Tzu's text): terms that did not name their
sense were removed: `allotment` (lot), `vigiles`, `activity` (energeia), `practice` and
`disposition` (hexis), `inquiry`, `distress` (humoral), `informer`, `craft` (techne), `company`
(tax farming). Terms that did name a concept he had were given to his senses: `energy`, `price`,
`money`, `spies`, `truce`. The verifier's bronze and Chunqiu citations are from its own
knowledge; their wording is unconfirmed.

**Sun Tzu's probe (step 12; Decisions O16): recorded, not seeded.** Unmapped (24 of 42 terms):
career (twice), autonomy, calendar, flexibility, manager expectations, caregiving, reinvention,
fit, working culture, data disclosure, transparent and accountable institutions, standards,
systemic problems, responsible design, human dignity, test a promising policy, measure its effects, and revise it,
weatherizing homes, transit line, emissions data, misinformation, institutional power, bus
service, pilot programs. They feed the next class round, by register (O11).

## Shakespeare's Horizon (Phase 9; Decisions O18–O20)

**No new column.** His traditions (`european-early-modern`, `greco-roman`, `latin-medieval`)
were researched in every lineage by the coverage backfill.

**Gate dry run on his text** (3 hits in 1,455 chunks), none a concept he had. `price_and_value.smithian`:
"invisible hand" (Macbeth's night) re-termed to "the invisible hand", "an invisible hand" and
"Smith's invisible hand". `machine_intelligence.thinking_machines`: "AI" and "AIs" spelled (French
"ai", Henry V). `statistical_evidence.statistics`: "statistic" and "statistically" added, and all
four forms spelled (Hamlet's "statists"). The own-era block gate caught "investor" in
`business_duties.commenda`, reworded "sleeping partner".

**Spelled terms can bring back words kept out for stem collisions** (O18): "productivity"
(Darwin's "product"), "digitization", "sustainability", "imperialism", "nationalism",
"intersectionality", "emissions" and "efficiency" are one-word candidates. Banked, not done;
each needs the gate over every figure. Multi-word ones ("climate change", "public opinion") are
not covered.

**Shakespeare's probe (step 12; Decisions O20): recorded, not seeded.** Unmapped (23 of 41 terms),
mostly from the climate-displacement question: humanitarian visas, family reunification, planned
relocation, complementary protection, early-warning services and labor mobility, the migration
administration Douglass's probe also showed; and ordinary words the extractor dated just after
1616 ("harassment", "unproductive", "firsthand knowledge"). They feed the next class round, by
register (O11).

## Jung's probe (step 12; Decisions O26): recorded, not seeded

Unmapped (18 of 34 terms): everyday digital life (voice notes, group chats, online and offline
life), the gap that a horizon at 1961 did not widen; displacement in plain words ("displaced
people", "relocation"), which the terms of `internal_displacement` and
`environmental_displacement` do not cover; and clauses returned as terms ("those most responsible
and most able to act"). They feed the next class round, by register (O11).

## Aristotle's Horizon (Phase 9; Decisions O27–O29)

**No new column.** `greco-roman` was researched in every lineage.

**Gate dry run on his text** (4 hits on three terms in 1,449 chunks, all in Ellis's Politics):
"quantity of money" dropped from `rising_prices.quantity_theory`; "night watch" dropped from
`fire_and_watch.vigiles`; "sedative" spelled in `drugs_for_the_mind.galenic` (Ellis's "sedate").

**Recorded misfits, banked for the tree pass:** `just_war` has no `greco-roman` sense;
`infrastructure.public_works` (312 BCE, Roman works) makes "aqueduct" a breach term for Plato and
Aristotle, though Greek aqueducts are older.

**Aristotle's probe (step 12; Decisions O29): recorded, not seeded.** Unmapped (39 of 59 terms),
32 of the 59 terms from the climate-displacement question: migration administration for the
third figure (humanitarian visas, resettlement, temporary protection, family unity, relocation);
non-refoulement only as a concept label, its term in plain words. Near through his own old words
("worth", "shares", "asylum", "interest", "climate"). The generator's questions repeat across
figures (O29), so this gap partly recurs because the question does. They feed the next class
round, by register (O11).

## The tree pass: misfits and spelled terms (Decisions O32, O33)

**B1, the four misfits** (`e658cc4`; Claude by O12, blind verifier, windows confirmed by the
owner). `talking_cures`: cognitive therapy split into `cognitive_therapy`, a coexisting school, with
no prerequisite across the cut. `habit.reinforcement` re-dated 1957 (Ferster and Skinner's
schedules); Claude read it as superseding, the verifier as coexisting, so it stays chained (O22:
split only where both say coexists). `just_war`: a greco-roman sense, Cicero (De officiis
I.34–38, −44), carries "just war"; both readers found one, Claude at −330 (Aristotle, Politics I.8),
and the rule took the later date and the narrower content, so Aristotle's misfit stays and Marcus
gains the sense. `infrastructure.public_works`: c. −530 (Herodotus III.60, Eupalinos's tunnel and
the Samos mole), "Aqueducts and harbours", roads dropped; Plato and Aristotle lose "aqueduct" as a
breach term and gain an edge.

**B2, spelled-term recovery** (`301c3e6`): eleven spelled terms for five senses, each matching only
as written: nationalism; sustainability; intersectionality; digitization, digitisation; six
tranquilliser spellings. Left out, the same word in an older sense: productivity, emissions,
efficiency, inflation, elasticity, reinforcement; imperialism (a concept Darwin had).

## Coexisting kinds split (K16/K17 slice; Decisions O21–O22)

**Inheritance.** `traditions.json` declares each tradition's parents (O21); a figure's traditions
include the ones they inherit, and each needs its own cell researched.

**26 lineages split, 55 → 98,** where both readers of a blind audit judged a later sense a
coexisting kind. `stimulant_drinks` is retired: `wine_and_liquor` (wine; jiu), `tea`, `coffee`,
`caffeine`, `energy_drink`. Others split off: `decision_by_lot`; `multitasking`,
`attention_economy`; `global_warming`, `climate_policy` (`climate` keeps the climate of a region);
`digital_data`; `deliberative_democracy`; `fire_and_watch`, `crisis_line`, `disaster_management`
(`emergency_help` keeps the ambulance and the emergency number); `energy_supply` (utility, grid);
`identity_politics`; `central_banking`; `automata`; `telegraph`, `telephone` (with mobile phone
and smartphone), `video_call`, `internet`, `email` (`messages_at_distance`, relabelled "Letters,
couriers and signals", keeps couriers and envoys); `mutual_aid_politics`; `peoples`;
`psychological_self`; `university`; `recorded_sound_and_image`; `environmental_displacement`,
`internal_displacement`; `aerial_photography`, `radar_and_satellites`; `price_controls`;
`stress_management`; `diving_bell`, `underwater_robots`; `panopticism`, `electronic_surveillance`;
`confession`; `speculative_bubbles`; `just_war`, `war_by_calculation`, `national_security`.
Prerequisites re-pointed within a line: compulsory schooling ← paideia; quantity theory ← Roman
debasement; modern markets ← joint-stock; the law of nations ← customs of war.

**Research cells.** Each split lineage keeps its source's researched traditions; global-modern
only where the source listed it, since no global-modern column has been researched.

**Disputed, kept chained by the rule:** lending → usury as sin (so Darwin's and Douglass's
interest-on-loans edge is the prohibition); the just price → quantity against vent and → the
Smithian market. The audit's items and both readers' verdicts are in the design chat's workspace,
not the repository.

## Class round 2 (tree pass; Decisions O34, O36)

**31 lineages** from the register round's grow set (`registers/round2_results.json`, triage settled
2026-12-07 by O9 with a blind verifier): addiction, career, childcare, commuting, criminal_justice,
cycling, digital_divide, drug_control, employee_benefits, employment, flexible_work, heritage,
hiring, hospitality, housing, insurance, language_access, mental_health_care, migration_control,
motor_vehicles, nutrition, occupational_safety, retirement, saving, social_care, tourism,
urban_planning, voluntary_associations, waste, water, wellness. Each is researched in the six
traditions the built figures carry (chinese through 400 BCE on secure sources; global-modern fully
through 1961). **New senses:** `internet.platforms` (1995), `accessibility_and_inclusion.independent_living`
(1972), `energy_supply.clean_efficient` (1975). **Near terms:** climate resilience, climate-resilient
(`climate_policy.policy`); right to explanation, human review (`algorithmic_decisions.automated`);
barrier-free, step-free (`disability_rights`); public transport, public transportation
(`infrastructure.railway`, 1825: the concept is Darwin's and Douglass's).

**Method (O12).** Claude's research sealed (salted SHA-256 `5f6d0952…`, matched on reveal); one
blind verifier over the same work. Agreement on sense against empty: 159 of 186 cells (74 both
empty, 85 both a sense); the 27 one-sided cells (verifier 24, Claude 3) left empty. Where both
found a sense: the later date, the narrower content, confidence the lower, terms the overlap of
both readers' (the IGA column's precedent). 103 senses kept.

**Disputed, not kept (one reader only; a one-sided cell is left empty):** verifier: drink as the ruin of rulers (chinese,
addiction); Levinstein's drug addiction (1877); statutory apprenticeship (1563); qualification by
examination (1815); the daily commute (1960); trial by inquest (1215); Beccaria's proportionate
punishment (1764); AI literacy (2020); paid leave (1936); bound servants (1349); the standard job
(1938); job strain (1979); heirlooms (chinese) and Roman protection of monuments (458); vagrancy
(1494); fire and life insurance (1680); preaching in the vernacular (813); mental hygiene (1909);
Roman wheeled traffic barred by day (−45) and hackney coaches (1654); the corrody (1200); thrift
(−700); charitable home visiting (1617); pilgrimage (384); tourism as an industry (1963); divining
a capital (chinese) and rebuilding by regulation (1667); lay confraternities (852) and voluntary
societies (1691); flood taming (chinese), the water board (1255), piped supply (1613); self-tracking
(2007). Claude: drug addiction defined by WHO (1957); probation (1907); working for hire (Plato);
world heritage (1972); Plato's wine laws; interpreters (−440) and sworn court interpreters (1563);
mental health crisis response (1988); road locomotives and speed limits (1865).

**Rule outcomes worth knowing.** `migration_control.immigration_law` is dated 1882 and reaches
Darwin, who died that April: dates are whole years. `occupational_safety` takes Ramazzini (1700)
over Agricola (1556), so Shakespeare has no early-modern edge there. "public transport" sits at
1825.

**The gate, dry run** (read-only, all eight corpora, with step 2's IGA terms): 44 hits on six
terms, every one an older meaning. Spelled (O18): "repairability" (`repair`: 37 hits across six
figures), "homelessness" (Plato's and Douglass's "homeless"), "policing" (Plato's "regulations of
markets, police"); "wellness" and "volunteering" spelled before the run (`well`, `volunt`, found
by the own-era block check). Dropped: "council housing" and "council houses" (Shakespeare's
"council house"), "public housing" (Douglass's "public house"), "child-care" (Douglass's "child
cared for"), "community organisations" (Jung's own "communities organise").

## The islamic-golden-age column, level 1 (Decisions O37)

Every lineage (130) is researched in `islamic-golden-age` (Arabic-language scholarship, c. 750–1300;
inherits greco-roman). The 99 lineages that predate class round 2 were settled on 2026-12-07 by O12
(Claude sealed `6fed1397…`, one blind verifier, given only the lineage files and the traditions;
agreement on sense against empty 93 of 99; one-sided cells left empty). **Nine new senses:**
`business_duties.mudaraba` (795), `cyber_security.frequency_analysis` (870),
`government_accountability.mazalim` (1050), `health_care_systems.bimaristan` (982),
`historical_method.isnad` (875), `interest_on_loans.riba` (795), `just_war.jihad` (805),
`price_controls.tasir` (1050), `privacy.tajassus` (1100); **one extension:** `computing.algorism`
gains an islamic-golden-age entry (953, al-Uqlidisi). The 31 lineages of class round 2 had their
cell researched in the same blind pass as their other traditions: **two senses**,
`drug_control.intoxicant_ban` (846, every intoxicant forbidden by analogy with wine; the verifier's
content, its later date) and `mental_health_care.bimaristan_wards` (1184, Ibn Jubayr); one-sided and
left empty: the ijaza as a qualification (verifier), the shurta as police and the foreigner's aman
(Claude). Each sense is placed in date order; prerequisites stay within the lineage.

**No built figure carries this tradition**, so no edge moves; its terms become breach terms
(unreached) for all eight, twelve each: bimaristan, maristan, frequency analysis, isnad, jihad,
mazalim, mudaraba, mudarabah, qirad, riba, tajassus, tas'ir. Gated with class round 2's dry run over
all eight corpora: no hits. `tas'ir` stems with its apostrophe; the spelling `tasir` would not
match it (a gap, left by the overlap rule).

**Level 2, decided (owner, 2026-12-07):** no `latin-medieval ← islamic-golden-age` inheritance.
Whole-tradition inheritance would have moved 18 edges across Shakespeare, Darwin, Douglass and Jung,
at least 13 of them to senses those figures never held. Real transmissions are carried sense by
sense as latin-medieval entries dated by their Latin reception (the algorism pattern); today that
changes nothing, since algorism (1202) and the commenda (1073) are already latin-medieval senses.

## Class round 3 and the religion addendum (Decisions O43–O45)

**16 lineages** from round 3's grow set by figure domain (`domains/round3_results.json`) and its
religion addendum (`religions/round3r_results.json`), triage settled 2026-12-08 by O9 with a blind
verifier: abolition_and_civil_rights, prejudice_and_discrimination, evolution, genetics,
endocrinology, gender, aesthetics, rhetoric, science_fiction; christianity, islam, buddhism,
hinduism, secularism, religious_pluralism, lgbtq_rights. Each is researched in all seven
traditions. **New senses:** `psychological_self.boundaries` (1986), `stress.resilience` (1982),
`algorithmic_decisions.recommender_systems` (1992), `environmental_protection.conservation_biology`
(1980) and `.light_and_noise_pollution` (1973), `internet.content_moderation` (1996),
`public_opinion_and_media.public_sphere` (1962), and the imagined
`machine_intelligence.mechanical_consciousness` (Butler, *Erewhon*, 1872). **Term fixes:**
"AI-assisted" out of `machine_intelligence.large_language_models`; "volunteering" out of
`voluntary_associations.volunteering`.

**Imagined senses** carry "(imagined)" in their label: science fiction's fantastic voyage (Lucian,
c. 160), scientific dream (Kepler, 1634), scientific romance (1886), and Butler's machines. They
reach a figure's window like any sense; the label tells the Oracle and the reader they were never
realised.

**Method (O12, O36's rule, one extension).** Claude's research sealed (salted `fb756257…`); one
blind verifier, given the concept list and the fields only. Matched senses take the later date, the
lower confidence and the overlap of terms; senses and cells one reader alone proposed are left out.
The overlap dropped 79 terms, mostly by phrasing (the packet asked for multi-word terms); a second
blind reviewer judged each against its sense's label and summary, Claude sealed first
(`779918c8…`): 52 returned on both-yes, 27 stay out (O45).

**Left out (one reader only):** Claude: racism named (1938), stereotype (1922), sexual selection
(1871), the genome (2001), Christendom, mindfulness (1979). Verifier: human rights (1948), the
barbarian and the civilised, religious anti-Judaism, prejudice as an error of judgement, eugenics
(1883), humoral regulation, de Beauvoir's womanhood (1949), gender performativity, the sublime, the
medieval arts of letter-writing and preaching, automata, Frankenstein (1818), robots (1920), creedal
orthodoxy, missionary and ecumenical Christianity, Islamic jurisprudence, Sufism, Buddhist
modernism, Hindu reform, religious scepticism, religious freedom as a right (1786), same-sex love,
sodomy laws.

**Rule outcomes worth knowing.** Mimesis is dated −335 (the *Poetics*), the later of the two
readers' dates, so Plato (−348) lacks it. Darwin's and Douglass's `machine_intelligence` edge is
Butler's imagined sense, not the analytical engine (one edge per lineage). Christianity is dated
50, Islam's islamic-golden-age entry 750 (the tradition's start). Bare "racism", "gendered" and
"Islamism" are not terms: each collided with a figure's own-era block ("Scientific racism";
"gender"; "Islam").

**The gate** (all eight corpora, on the owner's machine): 6 hits. Spelled (O18): "genetics"
(Darwin's "genetic", three hits), "Protestant" and "Protestants" (Plato's "protest"). Dropped:
"sense of beauty" (Plato's "sense of the beautiful"; *Othello*). Dropped on reading, before the
gate: "time travel" (*As You Like It*), "Civil Rights Act" (the Acts of 1866 and 1875), "equal
opportunities", bare ethos, pathos and logos, "set boundaries". Then 0 hits and 0 block hits.

## Mill's probe (step 12; Decisions O50): recorded, not seeded

The first probe drawn from the figure's own domains (`traces/20261209T173919Z-a1e7`;
questions `traces/20261209T173853Z-249f`): three questions, one per heading (Philosophers --
England, Socialism, Women's rights), 43 terms: 33 unmapped, 6 near, 2 mapped beyond, 2 his. The
design chat's reading, for the next class round:

- **A missing lineage, reproductive health and rights:** contraception, reproductive healthcare
  and freedom, bodily autonomy, prenatal and postpartum care, fertility care, miscarriage
  management, sex education (the women's-rights question, both samples). Weaker candidates for
  the same round: violence against women ("domestic and sexual violence"); patient rights
  (medical informed consent, which only grazed `free, prior and informed consent`;
  conscientious objection; confidentiality; respectful care).
- **Terms missing on existing senses** (re-term candidates): transgender, nonbinary
  (`gender.gender_identity`); universal access to healthcare, universal health systems
  (`health_care_systems.national_health`); medical privacy, sensitive health data
  (`privacy.data_protection`); pregnancy discrimination
  (`prejudice_and_discrimination.anti_discrimination_law`); housing support (`housing.public`);
  income protection (`welfare_state.social_insurance`); competition policy
  (`price_and_value.imperfect_competition`); disability accommodations
  (`accessibility_and_inclusion.disability_rights`, whose "reasonable accommodation" stems
  differently).
- **Noise:** emergency care, preventive services, underserved communities, culturally safe care,
  non-directive, "women across ages, races, disabilities, and life stages".

The breach scan caught "childcare" (twice) and "health systems", which the extractor did not
list: the two mechanisms cover each other. The Locke question measured one term: the biography
heading's cost, amended for later figures (O50).

## Wollstonecraft's gate (figure 10)

The runbook gate found 4 hits and 1 block hit in her text; each settled by the O14/O18 precedents:

- "superannuation" spelled on `retirement.occupational_pension` (her "superannuated").
- "commuter" and "commuters" spelled on `commuting.commuter` (her "commutation").
- "common school" removed from `public_education.public_system`: an eighteenth-century phrase
  she uses, not distinctive of the 1840 sense.
- `algorithmic_decisions.actuarial` relabelled "Decisions by actuarial table": its label's
  "statistical" is a breach term in her own-era block.

## Austen's gate (figure 11)

The runbook gate found 1 hit in her text, settled by the re-term precedent (Shakespeare's
"invisible hand"):

- "portfolio" in Emma, Vol. I, Ch. VI (Emma's folder of drawings): an eighteenth-century word,
  not distinctive of the 1920 sense. `trading_shares.modern_markets` re-termed "investment
  portfolio", "share portfolio", "stock portfolio".

## Wollstonecraft's window and probe (figure 10; Decisions O51): recorded, not seeded

**Window misfits** (the owner confirmed the window with these recorded): five senses dated after
something she lived through. `evolution.transmutation` 1809 (Lamarck), though Erasmus Darwin's
*Zoonomia* (1794) came from her own publisher; `abolition_and_civil_rights.emancipation` 1833,
though France abolished colonial slavery in 1794; `democratic_representation.suffrage` 1848,
though the 1792 Convention was elected by universal male suffrage;
`constitutional_government.written` 1803, which bundles the written constitution (US 1787,
France 1791) with judicial review (Marbury); `addiction.disease` 1804 (Trotter), though Rush
argued it in 1784.

**Probe** (`traces/20261209T212948Z-ce88`; questions `traces/20261209T212925Z-879e`): headings
Scandinavia -- Description and travel, Women -- Education -- Great Britain, Women -- History;
73 terms: 46 unmapped, 18 near, 9 mapped beyond, none her own.

- **A missing lineage, women's rights:** about twenty unmapped terms are one subject (gender
  stereotypes, gender inequality, sexual harassment, sexual violence, underrepresentation, care
  work, domestic labour, bodily autonomy). With Mill's reproductive-rights gap, the strongest
  lineage candidate for the next class round. The tree has only `gender`.
- **Re-term candidates:** "care work" and "caring responsibilities" (`social_care.carers`);
  "permafrost" and "carbon offsets" (`climate_policy.policy`).
- **Near matches that are only stems:** "Industrialization" to the hospitality industry;
  "climate change" to `climate.regional`.

## Austen's window and probe (figure 11; Decisions O52): recorded, not seeded

**Window misfits**, more of the publication-not-circulation class (Mill's Mendel, O49): the
bicycle 1817 (Drais rode in June; she died in July); Hinduism as a named religion 1816
(Rammohun Roy, Calcutta); transmutation 1809; energy as a physical quantity 1807 (Young); synthetic
drugs 1805 (morphine). Wollstonecraft's misfits ran the other way, senses dated too late: together
they bracket the "circulated from" candidate.

**Probe** (`traces/20261209T221524Z-e332`; questions `traces/20261209T221505Z-b98f`): headings
First loves, Rejection (Psychology), Social classes; 34 terms: 26 unmapped, 4 near, 4 mapped
beyond, none her own.

- **A missing lineage, social class:** the tree has none, and it is one of her own domains. The
  class question's unmapped terms are that subject: class and socioeconomic background, legacy
  admissions, need-based and financial aid, unpaid internships and placements, skills-based
  hiring, professional networks.
- **Re-term candidates:** exposure, graded exposure, avoidance, prediction testing
  (`cognitive_therapy.cognitive`); structured and transparent hiring criteria
  (`hiring.fair_recruitment`).
- **A thin question:** "First loves" gave one or two terms a sample. A timeless heading yields a
  question with no period vocabulary to catch: a cost of the method, as the Locke question was of
  Mill's biography heading.
- **A near match that is only a stem:** "professionalism" to continuing professional development.

## Hume's gate (figure 12; Decisions O54)

The runbook gate found 4 hits in his text, each settled by the owner (2026-12-10):

- "Omnibus" in the *Dialogues*, Pt. 5: Latin ("for all") in a quotation of Lucretius. "omnibus"
  removed from `infrastructure.railway`, which keeps "railway(s)" and "public transport(ation)".
- "electricity" in the *Dialogues*, Pt. 8 (Philo): the physical phenomenon, a word of the 1640s.
  `energy_supply.utility` (electricity as a supplied commodity, 1882) re-termed "electricity
  supply", "mains electricity"; its spelling of "electricity" dropped.
- "voluntary association" in "Of the Original Contract" (1748): the social contract ("mutual
  agreement or voluntary association"). `voluntary_associations.civil_associations` (Tocqueville,
  1840) re-termed "voluntary organisations", "voluntary organizations", "civic associations".
- "deflation" in the *Treatise*, Bk. I, Pt. II, Sect. IV: a transcriber's error for "definition"
  ("than a just deflation of it"; the file prints "definition" elsewhere). The author's text is
  never edited, so the hit is listed in `horizons/gate_exceptions.json`: the gate reports it as
  excepted, the term stays a breach term for every figure, and a stale or ambiguous entry fails
  the gate.

## Hume's window and probe (figure 12; Decisions O54): recorded, not seeded

**Window** (confirmed by the owner with these recorded, for class round 4; the dates below are
the design chat's, to be researched in the round):

- **A missing sense:** `interest_on_loans` has none in `european-early-modern`. Lending at a
  lawful rate (England from 1571; Locke, 1692; his own "Of Interest", 1752, in his corpus) is
  absent, so for every `european-early-modern` and `european-modern` figure the edge is "Usury as
  sin" (`latin-medieval`).
- **Four senses dated after something he lived through:** `automation.factory` 1811, though
  Arkwright's Cromford mill opened in 1771; `hospitality.restaurant_hotel` 1782, though Paris
  restaurants date from the mid-1760s, when he lived there; `mutual_aid.friendly_society` 1793,
  though friendly societies long predate that year's Act; `abolition_and_civil_rights.antislavery`
  1787, though Quaker campaigning dates from the 1750s and the Somerset case from 1772.

**Probe** (`traces/20261210T161552Z-5bff`; questions `traces/20261210T161526Z-7089`): headings
Conduct of life; Knowledge, Theory of; Political science; 45 terms: 24 unmapped, 14 near, 7
mapped beyond, none his own.

- **A missing lineage in his own domain, the testing of knowledge:** both answers to the
  theory-of-knowledge question had no breach hit and every term unmapped (falsifiability, risky
  prediction, confirmation bias). The tree has `statistical_evidence` and `historical_method`
  but nothing for induction, falsification or cognitive bias. With social class (Austen) and
  women's rights (Wollstonecraft), a lineage candidate for class round 4.
- **Electoral and civic machinery:** the democracy question's unmapped terms (proportional
  electoral systems, independent districting, voter suppression, public campaign finance, voter
  registration, public consultation, devolution, advocacy organisations, independent complaint
  and oversight bodies) sit beside `democratic_representation` and `deliberative_democracy`
  with no sense for them. (Corrected in class round 4: the extracted surface was "proportional
  electoral systems"; the concept was mapped, in the 1848 suffrage sense.)
- **Re-term candidates:** "privacy settings" (`privacy.data_protection`); "meaningful human
  appeal" (`algorithmic_decisions.automated`); "disability access"
  (`accessibility_and_inclusion.disability_rights`); "healthcare"
  (`health_care_systems.national_health`); "marginalized groups" and "economic insecurity" have
  no home.
- **A near match that is only a stem:** "public-interest groups" to a term of one of his
  available senses ("interest").

## Confucius's gate (figure 13)

The runbook gate found 54 hits in Legge's Analects, each settled by the design chat (2026-12-10)
by one of four rules: give the word to a sense he has; spell a term (O18); remove a term where
Legge's ordinary English means something else (O14's re-term); split a sense on a securely dated
source (round 4's split, O14's source rule).

- **The split:** `price_and_value.cowries` ("Prices in cowries", `chinese`, −900 circa), on the
  Qiu Wei he inscription (King Gong, year 3; c. 920 BCE): jade insignia valued at eighty strings
  of cowries, exchanged for ten fields. Two readers agreed, the design chat and a blind verifier.
  Payment in metal by weight (Hu ding, c. 900 BCE) is disputed and left to
  `price_and_value.cowries_and_metal` (−400, the Sunzi), which keeps the scarcity marker and
  metal. Sun Tzu's edge for prices stays the −400 sense. (2 `price` hits.)
- **Words given to senses he has:** "wine" to `wine_and_liquor.jiu` (Legge's word for jiu; 4
  hits); "messenger" to `war_and_security.covenants` (the envoys of its label; 5 hits).
- **Spelled terms:** "letter" in `messages_at_distance.courier_and_signal` ("letters" here means
  learning; 2 hits); "shares" in `trading_shares.tax_farming` (2 hits); "assembly" in
  `democratic_representation.assembly` (1 hit, "assembled").
- **Re-terms** (Legge's ordinary English): "worth" and "market" out of
  `price_and_value.classical` (merit; a marketplace; 9 hits); "habit" and "character" out of
  `habit.hexis`, which now has no terms (13 hits); "anxiety" out of `mental_disorder.humoral`
  (worry; 7 hits); "vigour" out of `energy.energeia` (2 hits; "energy" stays); "soul" out of
  `psychology.psyche` (2 hits); "passions" out of `talking_cures.speech_as_drug` (1 hit);
  "husbandry" out of `agricultural_science.husbandry` (farming; 3 hits; "fallow" stays).
- **The one exception:** "energy" in Analects XI.21 (`cf-b11-005`, "Yu has more than his own
  share of energy"): a person's vigour, not the force of position (shi) or Aristotle's energeia.
  "energy" stays a breach term for the Detective (an old word in a new sense), so this one hit is
  listed in `horizons/gate_exceptions.json` (O54's rule).

The Detective no longer flags character, habit, worth, market, anxiety, soul, passions, vigour or
husbandry for the two Chinese figures; they were ordinary English in every period. Confucius's
breach terms fall by 12 (price as well), Sun Tzu's by 11; every other figure's are unchanged.

Found in method: the design chat's first summary for the split ('valued … value') used a term of
the Greek sense and failed Confucius's own-era block gate (2 block hits); reworded with the
sense's own term. O15's lesson: our own text is gated too.

Window confirmed (owner, 2026-12-10). Recorded misfits, the rule's outcome: public_education.paideia (450 BCE; Analects XV.38), criminal_justice.correction (390 BCE; II.3) and habit.hexis (400 BCE; XVII.2) are his own doctrines but beyond him, because their only source is the Analects, which O14 dates after 400 BCE. Rejected: the Analects as a dating source (the compilers' later layers would date senses to him).

## Confucius's probe (figure 13; Decisions O56): recorded, not seeded

**Probe** (`traces/20261210T213335Z-e61f`; questions `traces/20261210T213317Z-0f93`): headings
Ethics -- China; Philosophy, Chinese (two strata: a shortfall of one); 32 terms: 20 unmapped,
10 near, 2 mapped beyond ("ethnicity", the 1950 sense), none his own.

- **Modern state forms, unmapped:** the communist party, the modern state and its agencies,
  citizenship in a nation-state, liberal, representative and participatory democracy, democratic
  accountability, paternalism as a doctrine, diaspora, the modern company and macroeconomic
  growth. Several are one gap under two names.
- **A heading that names a country asked about the country:** "Ethics -- China" produced a
  question about modern China, not his domain. Recorded for the strata rule.
- **"value" and "valuing"** matched the term of the Greek theory of value in modern prose: the
  term doing its job broadly, not a stemming error.

## Saint Paul's gate and window (figure 14; Decisions O57)

**Gate:** 0 hits and 0 own-era block hits on his 130 chunks (the seven letters, KJV). His
tradition, `greco-roman`, holds the senses whose terms tripped Legge's English for Confucius.
Shown able to fire: with his horizon set to 40 in a temporary copy, `christianity.the_way`
(c. 50, dated by his letters) falls beyond him and the gate reports hits on "gospel".

**Window** (confirmed by the owner, 2026-12-10): 81 senses available in 78 lineages, all via
`greco-roman`; the edge in `christianity` is `the_way`, dated by his own letters; just beyond
57 are Galenic remedies (c. 60) and Nero's debasement (64). No misfit in his own words.

- **A note for a future Jewish column, not a misfit:** `interest_on_loans.prohibition` ("Usury
  as sin") is dated 325 (Nicaea), though the Torah forbade interest between Israelites centuries
  earlier. His letters do not raise it. The tree has no Jewish tradition; his Jewish inheritance
  is in his profile's milieu and basis (owner, 2026-12-10).

## Karl Marx's gate, window and probe (figure 16; Decisions O58)

**Gate:** 4 hits on his 537 chunks, 0 own-era block hits, each settled by a gate exception (the
terms stay for the Detective): "carefully worked" → `care work`; "stepped free" → `step-free`;
"language barriers" (money crossing national barriers, Critique II §3c) → `language barrier(s)`;
"minimum wage" (the classical subsistence minimum, Manifesto II) → the 1894 legal sense's only term.
Rule: multi-word phrase collisions are excepted; re-terms are for common single words.

**Window** (confirmed by the owner, 2026-12-11): 277 senses available, 125 edges, via his tradition,
`european-modern`, and the columns it inherits; his own edge is `social_class.class_struggle`
(1848). No misfit in his own words.

- **Missing lineages, for class round 5:** capitalism, socialism, communism, surplus value,
  exploitation, alienation, historical materialism, base and superstructure, commodity
  fetishism. The probe cannot measure these, since they lie within his horizon; they matter for
  figures who died before them.

**Probe** (`traces/20261211T155848Z-f16e`; questions `traces/20261211T155817Z-49e5`): strata
Communism; France -- Politics and government; Socialism; 42 terms: 29 unmapped, 5 near, 7 mapped
beyond, 1 own ("social insurance", 1883).

- **The modern welfare state, unmapped:** social programs and protections, income support, in-work
  benefits, social and affordable housing, pension arrangements, adult retraining, job security,
  equal-pay rules, tax expenditures, the mixed economy (two answers), central planning.
- **Also unmapped:** externalities, antitrust enforcement, dispersed knowledge (Hayek), trade-offs,
  independent media, nonprofits, professional management, sunset clauses, open records.

## Adam Smith's gate, window and probe (figure 15; Decisions O59)

**Gate:** 12 hits on his 2,413 chunks, 0 own-era block hits.
- "paper currency" (9, *WN* II.ii and V.iii): a split. `rising_prices.paper_depreciation` ("Paper
  money falls below coin", 1776, *WN* II.ii) takes the term; `currency_inflation` keeps 1838 and
  its "inflation" terms.
- "secular" (1): "secularism" and "secularization" spelled (O18).
- "reasonable accommodations" (*TMS* VI.ii.2) and "national security" (*WN* V.iii): gate
  exceptions; the terms stay for the Detective.

**Window** (confirmed by the owner, 2026-12-11): 192 senses available, 108 edges, via his
tradition, `european-modern`, and the columns it inherits; his own edges, all 1776, are
`paper_depreciation`, `price_and_value.smithian`, `productivity.labour` and
`social_class.income_classes`. No misfit. Hume, Wollstonecraft and Austen gain
`paper_depreciation` as their `rising_prices` edge.

**Probe** (`traces/20261211T175633Z-dddd`; questions `traces/20261211T175616Z-3e72`): strata
Economics; Ethics (a shortfall of one); 42 terms: 17 unmapped (14 distinct), 13 near, 12 mapped
beyond, none his own. The ethics question left nothing unmapped ("boundaries" came back near in both
samples).

- **The modern welfare state, unmapped again** (Marx's probe measured it too): affordable housing,
  retraining, job placement, income support, labor protections, job quality.
- **Environmental policy, unmapped:** pollution standards and exposure, harmful subsidies,
  carbon-intensive industries, low-waste manufacturing.
- **Also unmapped:** economic growth as a policy objective, progressive taxation, and
  "productivity gains", though a `productivity` lineage exists: check its terms in the next class
  round.

## René Descartes's gate, window and probe (figure 18; Decisions O63)

**Gate:** 1 hit on his 340 chunks, 0 own-era block hits: Veitch's "self acting" (Principles I.37), his
automata, not the self-acting factory: a gate exception; the term stays for the Detective.

**Window** (confirmed by the owner, 2026-12-12): 143 senses available, 97 edges, via `european-early-modern`
and the columns it inherits. **Misfit, a rule outcome:** `coffee.coffee` (1650) is available at exactly his
horizon year, though he died in Stockholm that February. No sense is dated by his own doctrines.

**Probe** (`traces/20261212T150658Z-1ca5`; questions `traces/20261212T150637Z-76ca`): strata God -- Proof,
Ontological; Metaphysics; Methodology; 64 terms: 46 unmapped, 16 near, 2 mapped beyond, none his own.

- **Empirical research method, unmapped** (28 of the 46, from one question): sampling, recruitment,
  underrepresentation, missing data, qualitative and quantitative methods, triangulation.
- **Personal identity, unmapped:** psychological continuity, the ongoing story of a life.
- **Consciousness** near only; **subjective experience** unmapped.
- **Cosmology, unmapped:** fine-tuning, physical constants, multiverse hypotheses.

## John Locke's gate, window and probe (figure 17; Decisions O64)

**Gate:** 2 hits on his 2,133 chunks, 0 own-era block hits, both "association of ideas" (*Essay* II.xxxiii,
and the Epistle's note announcing the chapter): a split. `habit.association` ("The association of ideas",
1700, *Essay* II.xxxiii) takes the term; `habit.custom` keeps 1739 and is chained after it.

**Window** (confirmed by the owner, 2026-12-12): 164 senses available, 102 edges, via
`european-early-modern` and the columns it inherits; his own edges are `religious_pluralism.toleration`
and `rights.natural_rights` (1689), `price_and_value.quantity_and_vent` (1691) and `habit.association`
(1700). No misfit.

**Probe** (`traces/20261212T170216Z-6058`; questions `traces/20261212T170154Z-321f`): strata Knowledge,
Theory of; Liberty; Political science; 25 terms: 12 unmapped, 10 near, 3 mapped beyond, none his own.

- **Democratic institutions and accountability, unmapped:** independent oversight, independent media,
  transparent decisions, public agencies, equal citizenship, "legitimate losses" (the loser's consent).
- **"Constitutional rights", unmapped,** though a `rights` lineage exists: check its terms in the next
  class round.
- **Also unmapped:** emotional support; "a boundary" ("boundaries" came back near).

## Immanuel Kant's gate, window and probe (figure 19; Decisions O66)

**Gate:** 9 hits on his 2,117 chunks and 1 own-era block hit. Eight are gate exceptions (rule 17), each a
multi-word collision in his ordinary words: "evidently based" (evidence-based), "primary sources" ×2,
"systematic review", "self determination" ×2 (the will determining itself), "public relations" ×2 (relations
under public right). The ninth, "archaeologist" (*Critique of Judgement*, Methodology), collides only by stem:
"archaeology" is spelled on `historical_method.source_criticism` (O18). The block hit was "morphine" in the
`addiction.disease` summary (1804), a term of `drugs_for_the_mind.synthetic` (1805); the summary now reads
"Habitual intoxication is a disease of body and will, to be treated by physicians."

**Window** (confirmed by the design chat under O65's delegation, 2026-12-13): 205 senses available, 112
edges, via `european-modern` and the columns it inherits. **Misfits, for the next class round:**
`addiction.disease` (1804) is an edge in the year of his death (12 February), dated at year precision;
Achenwall's *Statistik* (1749), the descriptive science of states, has no sense before Quetelet's statistics
(1835); `identity.race_science` (1853) postdates his own essays on the human races (1775, 1785), which are
not in his corpus. **Gaps:** his federation of free states (1795) and his essay on copyright (1785) have no
lineage.

**Probe** (`traces/20261213T115525Z-4661`; questions `traces/20261213T115505Z-6e4d`): strata Causation;
Metaphysics; Reason. 19 terms: 16 unmapped, 2 near, 1 mapped beyond, none his own.

- **Causal inference, unmapped** (from one question, on a public-health crisis): counterfactual, natural experiments,
  interrupted time series, difference-in-differences, confounders, causal pathways, correlation.
- **Also unmapped:** compatibilism; manipulation; empathy; worldview; "being objective".

## Friedrich Nietzsche's gate, window and probe (figure 20; Decisions O67)

**Gate:** 5 hits on his 2,514 chunks, 0 own-era block hits. Four are gate exceptions: "secularisation" ×3
(*The Birth of Tragedy*: an old word in an older sense, O54's rule) and "self determining" (*The Joyful
Wisdom*, Book V). The fifth, "ethnic" (*Genealogy*, Second Essay), collides only by stem: "ethnicity" is
spelled on `identity.social_identity` (O18).

**Window** (confirmed by the design chat under O65's delegation, 2026-12-13): 282 senses available, 126
edges, via `european-modern` and the columns it inherits. **Misfit:** `genetics.mendelian` (1866) is dated
by publication; the paper went unread until 1900. **Gaps:** his own coinages (the will to power, eternal
recurrence) have no lineage, and none is expected.

**Probe** (`traces/20261213T115649Z-3dce`; questions `traces/20261213T115637Z-fb6b`): strata Ethics;
Philosophy; Tragedy. 45 terms: 24 unmapped, 15 near, 6 mapped beyond, none his own. Two of the three generated
questions are on climate ethics and one on personal grief.

- **Climate action and the low-carbon household, unmapped:** home efficiency, efficient buildings,
  low-carbon options and travel, avoidable emissions, a fair transition, intergenerational fairness,
  community adaptation, vulnerable communities.
- **Grief support, unmapped:** grief counselor, support group, the therapeutic "container".

## Niccolò Machiavelli's gate, window and probe (figure 21; Decisions O69)

**Gate:** 12 hits on his 2,138 chunks and 1 own-era block hit. "Law of nations" (*Discourses* II.28, III.1;
×3) is his own concept, so the lineage splits (rule 19): `war_and_security.envoys`, `european-early-modern`,
c. 1517, dated by the *Discourses*, takes the term; `law_of_nations` (Grotius, 1625) follows it. Nine are
gate exceptions (rule 17), his translators' ordinary words: "refugees" ×3, "citizens assembled" ×3, "sovereign
state", "civil liberty", and the crusaders' "red cross". The block hit was "dividends" in the
`trading_shares.mill_shares` summary; it now reads "… sell them freely, and divide its profits among themselves."

**Window** (confirmed by the design chat under O65's delegation): 122 senses available, 91 edges, via
`european-early-modern`. **Misfit:** `drugs_for_the_mind.chemical` (1527) falls in the year of his death.
**Gap:** Roman *ius gentium* has no `greco-roman` sense.

**Probe** (`traces/20261213T191835Z-08fe`; questions `traces/20261213T191820Z-f0c6`): strata Florence (Italy)
-- History; Livy. Ab urbe condita; Rome -- Historiography. 17 terms: 12 unmapped, 1 near, 4 mapped beyond, none
his own.

- **Emergency powers and their limits, unmapped:** proportionality (×2), oversight, "blank cheque", political
  culture.
- **The modern state, unmapped:** modern states (×2), mass electorates.
- **Also unmapped:** Renaissance (as a period name), public memory, historical scholarship, mentor.

## Thomas Hobbes's gate, window and probe (figure 22; Decisions O70)

**Gate:** 6 hits on his 2,554 chunks, 0 own-era block hits. "Liberty of conscience" (×5, from the 1647 preface
to *De Cive* on) is his concept, so the lineage splits (rule 19): `rights.liberty_of_conscience`,
`european-early-modern`, 1647, takes the term; `natural_rights` (Locke, 1689) keeps its place. One exception:
"civil liberty" (*De Cive* IX), the subject's freedom under law.

**Window** (confirmed): 153 senses available, 101 edges. **Misfit:** `tourism.grand_tour` (1670), though he
made the tour from 1610.

**Probe** (`traces/20261213T192032Z-39a9`; question `traces/20261213T192024Z-4949`): one stratum,
Philosophy, English, a shortfall of 2; one question, on career and personal fulfilment. 10 terms: 8 unmapped,
1 near, 1 mapped beyond (caregiving), none his own. Unmapped: career success, career change, personal
fulfilment, work–life boundaries, trade-offs, agency, "maximize".

## Benjamin Franklin's gate, window and probe (figure 23; Decisions O71)

**Gate:** 6 hits on his 1,678 chunks, 0 own-era block hits, all gate exceptions (rule 17): "friendly visit(s)"
×2, "public library" ×2 (his subscription library; the sense is the free national library of 1793),
"reasonable accommodations" (terms between parties), "wall of separation" (fresh and salt water in a river).

**Window** (confirmed): 195 senses available, 108 edges, via `european-modern`. **Gap:** a subscription or
public library before 1793.

**Probe** (`traces/20261213T192119Z-311f`; questions `traces/20261213T192108Z-379a`): strata Conduct of life;
Physics; United States -- History. 66 terms: 42 unmapped, 14 near, 8 mapped beyond, 2 mapped his own.

- **"Energy" mapped his own twice,** by stem to `energy.energeia` (activity, after Aristotle); the answers meant
  the physical quantity, whose sense (`energy.physical`, 1807) holds only multi-word terms. A match across
  senses, not his concept.
- **No sense for electricity as natural philosophy,** his own subject; the tree has only the supply (1882),
  the grid and the telegraph.
- **The electricity system and clean energy, unmapped:** solar cells, wind turbines, heat pumps, batteries,
  grids, storage, outages, nuclear power, life-cycle assessment, a just transition, rooftop solar.
- **Immigration control, unmapped:** quotas, detention, assimilation; also Indigenous peoples, solidarity.

## William James's gate, window and probe (figure 24; Decisions O72)

**Gate:** 6 hits on his 2,555 chunks and 1 own-era block hit. "Stock market" (*Briefer Course* XVI) moves the
term from `trading_shares.modern_markets` (1920) to `joint_stock` (1602) (rule 19). "Broadcast" (×2) and
"environmental" collide only by stem: "broadcasting" and "environmentalism" are spelled
(O18); the first also clears the block hit, "broadcast" in the `recorded_culture` summary. Two exceptions:
"careful work", and the Latin "visa" (*audita et visa*).

**Window** (confirmed): 301 senses available, 127 edges, via `global-modern`. **Misfits:** his edges
`attention.psychological` and `habit.nervous` are dated by the *Principles* (1890), which is not in his
corpus; `recorded_sound_and_image.recorded_culture` (1895) runs from cinema to "podcast" and "playlist" under
the label "Recorded and digital media": a sense to split.

**Probe** (`traces/20261213T192319Z-7d50`; questions `traces/20261213T192307Z-161a`): strata Pragmatism;
Reality; Truth. 11 terms: 9 unmapped, 2 near ("shared reality", by stem on "shares"), none beyond,
none his own. Unmapped: reconstructive memory (×2; Bartlett, 1932), the "view from nowhere" (1986),
trade-offs, principled pragmatism.

## Class round 4 (Decisions O55)

Five lineages for the missing subjects the probes of figures 9–12 measured (`testing_claims`,
`cognitive_bias`, `womens_rights`, `social_class`, `reproductive_health`), and `electoral_machinery`,
each researched in all seven traditions, blind-verified and settled by rule; the misfits of the
windows of figures 10–12 as splits or re-dates inside existing lineages; re-terms. The hotel sense
stays at 1782 on the corpus gate's evidence (Austen and Wollstonecraft name hotels).

**Recorded, not seeded** (one reader only, or no home):

- Rome's written ballot (139 BCE) as the sense for "secret ballot": the phrase stays on the 1856
  sense, so it remains a breach term for the greco-roman figures; not seen in Marcus's text.
- Terms later than their sense's date: "self-acting", "machinery question" (`automation.factory`);
  "hospitality industry", "hospitality sector", "accommodation providers" (the 1782 hotel sense);
  "anti-slavery society" (1787 sense); "Emancipation Proclamation" (1833 sense); "dipsomania" (1804
  sense; coined 1819); "risky prediction" (a 1963 phrase on a 1934 sense); "campaign finance" (a
  20th-century phrase on an 1883 sense). Ordinary-word risk: "inebriety".
- One-sided senses: Mill's methods of experimental inquiry (1843) and Whewell's consilience (1840);
  Thucydides on wishful belief; Averroes on women's capacities; Harrington's balance of property;
  the condom; the medieval election procedures (the conclave, Llull's method); poll books; suffragettes
  (1906), feminism (1882), sexual harassment (1975), domestic labour (1972); significance tests, the
  randomised trial.
- Probe terms that stay out on the restoration rule: "bodily autonomy", "socioeconomic background",
  "underrepresentation of women" (their concepts entered; these phrasings did not).
- No home yet: legacy admissions, need-based aid, unpaid internships, skills-based hiring,
  "marginalized groups", "economic insecurity"; violence against women and patient rights (waiting).
