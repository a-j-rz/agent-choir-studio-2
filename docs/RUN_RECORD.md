# What a run records

*The answer is the by-product. The record is the point. Anyone should be able to open one folder, with no other explanation, and see what was asked, who argued what, on what evidence, what it cost, and what went wrong.*

## One folder for each run

Every run gets its own folder in `traces/`, on your machine only. Nothing the run wrote is changed afterwards. The report is added later, the first time it's opened.

| File | What it holds |
|---|---|
| `events.jsonl` | Everything that happened, in order, as it happened |
| `raw/` | Exactly what was sent to each model and exactly what came back |
| `summary.json` | How it ended, and every setting it ran with |
| `baseline.json` | The four opening answers, given blind |
| `ring.json` | The debate: every turn, question and challenge, and why it stopped |
| `editor_input.json`, `editor_output.json` | The one document the Editor read, and what it wrote |
| `editor_audit_output.json` | In a debate, the Editor's check of each figure, made before it writes |
| `detective_input.json`, `detective.json` | The same for the Detective |
| `convergence.json` | How alike the figures sounded, at the start and at the end |
| `report.html` | The report, once it's been opened |

A run that ends early has fewer. One where the figures answer alone has no `ring.json`.

**Both the raw reply and the tidy version are kept.** Tidying always loses something, and the only way to know what is to keep the original.

## The live page shows the same thing

```mermaid
flowchart LR
    R["The run"] -->|"writes first"| E[("events.jsonl")]
    E -->|"then shows"| P["The page"]
    E --> D["The Detective"]
    E --> S["The report"]
```

Each event is written to the file before it's sent to your screen. So the page can't show something the record doesn't have. Opening an old run replays the same events through the same page.

If you close the page, the run stops, so it doesn't go on spending.

## What gets recorded

| | Events |
|---|---|
| **The question** | What you typed, what it became, your correction or answer to a question, and how long you took |
| **The Host** | Its decision, all five scores with reasons, its assessment of every figure, both fours, and which you asked |
| **Research** | Each search, each page opened, each fact kept, and each one dropped and why |
| **Each turn** | What the figure was shown, every search with both result lists, every passage opened, every Oracle exchange, and the answer |
| **The checks** | Cited against opened, later words against who supplied them, and quotations against what was really said |
| **The debate** | Questions, challenges, changes of position as the figures declared them, each round's vote and the reason it stopped |
| **The Editor and Detective** | Their input, their full output, and which checks it passed |
| **The machinery** | Every model call with its tokens, time and cost, and every retry, refusal and failure |

For each search, both lists are kept as well as the merged one. That shows where a good passage got lost: never found, found and crowded out, shown and not opened, or opened and not used.

The calls of the Host, the Editor and the Detective also record which instructions they were given, by fingerprint, so if two runs differ you can tell whether those instructions did. A figure's instructions are rebuilt from the record, not fingerprinted.

## The report

The report turns the record into something you'd want to read. Code writes it, choosing from fixed wordings. No model is involved, so it can't flatter.

It opens on **what to look at in this run**, then goes measure by measure:

| | What it tells you | Coloured? |
|---|---|---|
| **Groundedness** | How much of the answer stands on something a figure said and cited | Green from 80%, if every claim can be traced to someone. Red below 50% |
| **Citations** | Whether every passage cited was really opened | Yes |
| **Detective** | Possible leaks | Amber or red, never green |
| **Cost** | What it cost | Green to 20 cents, red above 30 |
| **Figures** | Whether all four contributed | Yes |
| **Challenges, stop votes, how alike they sound, the Host's routing, time** | What happened | No. There's no right amount |

**There is no overall score, on purpose.** Adding these up would give one number that feels like certainty. The measures disagree with each other for good reasons, and that disagreement is worth seeing.

## Limits

- **An abandoned run's cost is a minimum.** A call cut off halfway may still be charged for.
- **Costs are estimates,** worked out from list prices.
- **"Nobody changed position" is the figures' own word for it.** Code records what they declare and doesn't argue.
- **Comparing runs happens outside.** A question you ask never reads another run's folder (a replay, used only in tests, does), and comparing finished runs is the job of `scripts/compare_traces.py`, which reads run folders from the outside and never feeds anything back.
