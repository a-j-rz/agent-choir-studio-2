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
