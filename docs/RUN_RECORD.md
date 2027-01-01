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

A document adds no file of its own: its text is in `events.jsonl`, and in `raw/` and the inputs wherever a model was given it. Your file, its name and its pictures are never kept.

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
| **A document** | Its text in numbered pieces and what couldn't be read, each picture's description and whether you corrected it, every point with its place and quotation, and how the points were grouped |
| **Research** | Each search, each page opened, each fact kept, and each one dropped and why. With a document, what it would have looked for and didn't |
| **Each turn** | What the figure was shown, every search with both result lists, every passage opened, every Oracle exchange, and the answer |
| **The checks** | Cited against opened, later words against who supplied them, quotations against what was really said, and each point's place and quotation against the document |
| **The debate** | Questions, challenges, changes of position as the figures declared them, each round's vote and the reason it stopped |
| **The Editor and Detective** | Their input, their full output, and which checks it passed |
| **The machinery** | Every model call with its tokens, time and cost, and every retry, refusal and failure |

For each search, both lists are kept as well as the merged one. That shows where a good passage got lost: never found, found and crowded out, shown and not opened, or opened and not used.

The calls of the Host, the Editor and the Detective also record which instructions they were given, by fingerprint, so if two runs differ you can tell whether those instructions did. A figure's instructions are rebuilt from the record, not fingerprinted.

## Runs of their own

Three jobs for a document are done outside its run, each with a folder of its own. Each holds only `events.jsonl`, `raw/` and `summary.json`, and stops at 10 cents.

| | When | What it records |
|---|---|---|
| **The describer** | Before you ask, if you press to have pictures read | Which pictures were sent and which weren't and why, each description, and any that failed. In `raw/`, a picture is replaced by its fingerprint, size and type |
| **The Writer's questions** | After a run, if you ask for new wording | The recommendations you ticked, what you added, how each was sorted, the questions, the to-do list, and every slip code dropped or put right, such as a place that isn't there. Only an answer that can't be read is put aside: then nothing is asked, and every recommendation goes on to the draft |
| **The Writer's draft** | Once you've answered or skipped the questions | Which questions it follows, your answers, the new wording, and what code marked in it |

The Writer reads the run about the document and never writes to it. While you think about the questions, nothing is running. If you never answer, the record holds the questions and no draft.

## The record on the page

A finished run opens on **Answer**: the debate, as it went, and the Editor's answer after it. **Behind it** is a menu with the rest: **Routing**, **Cast**, **Texts** and **Report**. **Replay** steps through the run again. A run about a document also has **Recommendations**, with each point under its place and its quotation, and its passages to open. The Writer's questions, the new wording, your to-do list and your new file appear there too.

**Download PDF**, in the same menu, gives you a short version made for paper. Code makes it on your machine, each time from the record, and it isn't kept in the run's folder.

## The report

The report turns the record into something you'd want to read. Code writes it, choosing from fixed wordings. No model is involved, so it can't flatter.

It opens on **what to look at in this run**, then goes measure by measure:

| | What it tells you | Coloured? |
|---|---|---|
| **Groundedness** | How much of the answer stands on something a figure said and cited. With a document, a true statement of what the document says counts too | Green from 80%, if every claim can be traced to someone. Red below 50% |
| **Citations** | Whether every passage cited was really opened. With a document, it also lists each quotation and place that isn't in it, without changing the colour | Yes |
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
