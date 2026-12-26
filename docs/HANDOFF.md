# Version two, closed

*Frozen on 26 December 2026 and tagged `v2.0`. What it showed, what's worth taking from it, and what it leaves open. One page, for whoever starts the next thing cold.*

## What it was for

One question: can an AI model trained on everything be made to reason only from what you give it, and can you tell when it doesn't?

**Closely, but not fully. And only partly.** Given its books and a polite request, the cheapest model still brought a later idea into 3 answers of 20. The word check can find a modern word, because these authors have dates, but only if the word is in its tree. Nothing here finds modern *ideas* reliably.

## What it showed

Thirteen expectations were sealed before their results were seen. Three held, five were wrong and five couldn't be settled. All the numbers are small, from one family of models. [The study](THE_HUNDRED.md) has them.

- **The sources seem to do most of the work.** A blind reader found later ideas in 8 answers of 20 from a name alone, 3 with books, and 3 with everything.
- **What the rest adds is a record.** You can follow a claim back to a passage, a fact or an explanation, or see that you can't.
- **Debate brings questions, not better grounding.** Whether it brings better answers wasn't measured.
- **One reading of grounding says very little.** Run the same debate again and it typically moves by 25 points.
- **A dearer model showed no clear gain in leaks.** Contesting an error is different: planted ones were challenged in 14 of 16 turns on Terra and in none on Luna.
- **The Detective misses ideas.** In its last test it found all twenty leaks we'd planted. It reported none of the eight a blind reader first flagged in real answers.

## What to take

Judged by reading what each part depends on. None of it has been tried in another project.

| Part | Take it? |
|---|---|
| `corpus_kit/`, `retrieval/bm25.py` | As they are. They depend on nothing else here |
| The rest of `retrieval/` | With its settings, in `core/config.py` |
| `core/`: the record, the model calls, stopping and spending limits | As a set. It knows nothing about figures except in its settings |
| `epistemic/horizon.py` | The method, if your sources have dates. Company policies mostly won't |
| `choir/ring.py`: who speaks, what is owed, when to stop | Yes. It depends only on the shape of a turn |
| The Detective and the word check | The idea of tracing each claim, more than the code. The code is tied to these records and to dates |
| The Host, the Editor, the prompts, the page | As examples |

## What to do first next time

**Build the plain version first, and make everything else beat it.** Here that test came last. It cost 97 cents.

## What's still open

- How often the Detective misses an idea. Only a few independent readings exist.
- Which part of the machinery does anything that books and a request don't.
- Whether a panel helps anyone decide better, or only feels as if it does.
- An explanation from the Oracle still counts as supplied, whoever's idea it was. The report now says when nobody had shown it. The check matches words, so it can be wrong both ways.

## What comes after

- **Version 2.1,** here in this repository: give the panel a document, and see whether a figure's books change how it judges it. Its prompts will differ, so its runs aren't compared with these.
- **Then the move to the cloud.**
- **Version three** is a separate project, written from scratch: a panel to work with over time. Its first questions are what it may remember, how each memory says where it came from, and how to measure the pull of the person in the room.

The records of the runs aren't in the repository. They are on the owner's machine.
