# How to add a figure

*Two jobs. Give them a bookshelf, then work out where their world ends. Most of it is mechanical. Two parts aren't, and they decide whether the figure is any good.*

```mermaid
flowchart LR
    subgraph A["Part one: the books"]
        direction TB
        A1["Fetch and survey"] --> A2["Choose the editions<br/><b>judgement</b>"] --> A3["Strip and cut<br/>into passages"] --> A4["Someone else<br/>checks it, and it<br/>joins the roster"]
    end
    subgraph B["Part two: their world"]
        direction TB
        B1["Dates and milieu"] --> B2["Fill in the<br/>concept tree<br/><b>judgement</b>"] --> B3["Work out the horizon"] --> B4["Test it against<br/>their own words"]
    end
    A --> B --> C["Dossier"] --> D(["Ready"])
```

## Part one: the books

**1. Fetch and survey.** Download each candidate text once, by hand, and pin it by its fingerprint. A script then lists everything that might not be the author's: notes, brackets, headings, tables.

**2. Choose the editions.** This is the decision that matters most. Which works, and whose translation? Everything comes from Project Gutenberg, and only what the person wrote. If a book holds dialogue, irony, other people's opinions or views the author later dropped, write a reading rule for it.

**3. Strip and cut.** A recipe takes out what the editor added and cuts the rest along natural breaks: an aphorism, a speech, a section. No passage may be longer than the search model can read, and a passage that's too long stops the build. It's never trimmed silently.

**4. Have it checked by something that didn't build it.** It rebuilds from scratch and must get identical passages. It also breaks the recipe's safety checks on purpose, to see that they notice.

The text stays on your machine. The recipe goes in the repository.

## Part two: their world

**5. Dates and milieu.** When they died, and which world they lived in. Their world is what an educated person around them would have known, not only what they wrote about.

**6. Fill in the concept tree.** For each of the 163 concepts, what had reached their world by then? Either give it a date and a source, or record that someone looked and found nothing. A blank isn't allowed, because a blank looks exactly like "they'd never heard of it".

**7. Work out the horizon.** A script does this from the tree and the dates.

**8. Test it against their own words.** If the word check would accuse someone of a leak for a word in their own book, either the tree is wrong or the word is an exception, written down with its reason. There are 39 of those so far, across 11 figures.

**9. Ask ordinary questions and see what's missing.** This measures the gaps. It doesn't fill them one figure at a time, or the tree would depend on the order people were added in.

## Last, the dossier

A model drafts a short portrait of how they argue, without being told whose passages it's reading. Every line must point to passages, a second model checks each one, and lines that fail are cut.

## What tends to go wrong

- **A name that's also a word.** Mill's name matched "mill" in the tree, which would have broken every Oracle request he made.
- **Words that only look alike.** "Statist" in Shakespeare means a statesman.
- **A table nobody noticed,** left in as if it were prose.
- **A check that learns the answer from the thing it's checking.** It passes every time and proves nothing. The expected result has to come from somewhere else.
- **Two figures built at once** in the same folder, each breaking the other's tests.

## The commands

| Step | Run |
|---|---|
| Fetch | `sh corpora/<figure>/fetch.sh` |
| Survey | `python -m scripts.corpus_survey <figure>` |
| Strip, then cut | `python corpora/<figure>/acquire.py`, then `chunk.py` |
| Work out the horizon and test it | `python -m scripts.runbook <figure> build` |
| The word test on its own | `python -m scripts.horizon_gate --all` |

Every rule here was earned by something going wrong. The [builder's notes](AGENT_CHOIR_V2_NEW_FIGURE.md) have the detail: read them before building one.
