# Agent Choir Studio V2

**Can an AI model trained on everything be made to reason only from what you give it? And can you tell when it doesn't?**

Ask a question. A Host picks four historical figures from twenty-eight and has them argue it out, each from nothing but their own books. An Editor writes the answer. Then a Detective goes through everything that was said, looking for anything the figures shouldn't have known.

Or hand them a Word or PowerPoint file of your own. The four judge it from their books, and each comment can be traced to a place in your file and the passage behind it, if it has one. [Give it a document](docs/GIVE_IT_A_DOCUMENT.md) follows one all the way.

![A debate in the browser, in its second round](docs/images/debate.png)

*A debate in progress. Each figure can search only its own books, and every search is recorded.*

This is a learning instrument, not a product. You do get an answer, but the point is the record of how it was reached.

---

## The problem

> What makes language models powerful is that they're trained on everything.
> What makes them hard to trust inside an agentic system is the same thing: they bring in what they've read elsewhere, right or wrong.

Tell a model to answer only from the documents you hand it, and it mostly will. Then it fills a gap from memory, in exactly the same voice, and you can't see the join.

You can't make a model forget. You can only steer it towards your evidence, and measure how often it strays. Most systems do the first part. This one is built around the second.

## Why historical figures?

Because they make the leak visible.

Marcus Aurelius died in 180. If he starts talking about inflation targets, he didn't get that from the *Meditations*. Give a figure a fixed set of books and a date beyond which it can know nothing, and knowledge from anywhere else becomes much easier to spot.

So each of the twenty-eight has:

- **A bookshelf.** Public-domain editions of their own writing, with a search index nobody else can reach.
- **A horizon.** What they could have known by the end of their life, or of their writings, worked out from a tree of 163 concepts that dates when each idea arose, and where.
- **A dossier.** A short portrait of how they argue, drawn from their own passages. (Twenty-seven of the twenty-eight have one.)

When a figure meets something modern, it can ask the **Oracle** for a neutral explanation. That's allowed, because it's recorded. What the Detective hunts for is everything that isn't.

## What it has shown so far

Small numbers, one builder, one family of models. Each of these is something the records show, not a law.

- **Most of what we expected was wrong.** In [a study of a hundred questions](docs/THE_HUNDRED.md), two of nine sealed expectations held, four failed and three couldn't be settled. Debate didn't make answers better grounded, and neither did asking the figures to argue.
- **A model can be held close to its evidence, but not all the way.** In recent chats, about four in five of the scored sentences in the answers stood up: a figure said it, and a passage or fact it cited backed it. Many of the rest gave a point to more of the figures than had made it.
- **The detector needs watching too.** When we counted in mid-December, a quarter of the serious findings the word check had raised were one mistake of ours: Confucius using "value" as an ordinary verb.
- **It catches planted leaks, and that proves less than it sounds.** We hid twenty and it found them all. But we wrote the plants, so that's its best case. A clean report is never proof of a clean debate, and every report says so.
- **The books may matter more than the rules.** [With the machinery switched off](docs/THE_HUNDRED.md#and-without-the-machinery), a blind reader found later ideas in 8 answers of 20. With everything on it was 3, and with only the books it was also 3. Small numbers, one reader.
- **Put four great minds in a room and they mostly agree.** In fifteen debates, the figures took well over a hundred turns after their opening answers. They raised one challenge and asked a handful of questions. Several said their position was refined; none said it had changed. Whether that's harmony or good manners is still open.
- **Doing what it's told isn't the same as meaning it.** Asked to cite any supplied fact they relied on, figures in one test cited every fact, in every turn, 44 turns out of 44.
- **Stable isn't correct.** In the very first test, two runs gave the same answer and had both missed the same evidence.

## How a run works

```mermaid
flowchart LR
    Q(["Your question"]) --> H["Host<br/>reads it, scores it,<br/>picks the four"]
    H -->|"doesn't need a panel"| X(["Answers, or asks<br/>a better question"])
    H -->|"score 0 to 4"| A["Four private rooms<br/>each answers alone"]
    H -->|"score 5 to 10"| B["A debate<br/>up to three rounds"]
    A --> E["Editor<br/>writes the answer"]
    B --> E
    E --> D["Detective<br/>looks for leaks"]
    R["Researcher<br/>present-day facts"] -.-> H
    O["Oracle<br/>explains modern ideas"] -.-> A
    O -.-> B
```

The four never see your own words, only a neutral restatement. They aren't told why they were picked. And nothing from one run carries into the next.

The design rule underneath it all: **AI models judge, and software enforces.** A model scores how hard the question is, and code adds up the score and picks the route. A model asks to search, and code decides what it may see. [The architecture page](https://a-j-rz.github.io/agent-choir-studio-2/built/) shows every part, and which side of that line it sits on.

[![Every part of the system: AI models above a line, software below it](docs/built/built.svg)](https://a-j-rz.github.io/agent-choir-studio-2/built/)

![The top of a run report](docs/images/report.png)

*The report on a finished run. It starts with what deserves a second look.*

## Look around

| | |
|---|---|
| [How it is built](https://a-j-rz.github.io/agent-choir-studio-2/built/) | AI models above the line, wired to software below it |
| [Senses map](https://a-j-rz.github.io/agent-choir-studio-2/senses/) | Every concept through time, and what each figure could have known |
| [Works map](https://a-j-rz.github.io/agent-choir-studio-2/works/) | Every figure's life, books and horizon |
| [Bibliography](docs/AGENT_CHOIR_V2_BIBLIOGRAPHY.md) | Every source, with its edition |

**The twenty-eight:** Confucius, Sun Tzu, Plato, Aristotle, Saint Paul, Marcus Aurelius, Murasaki Shikibu, Niccolò Machiavelli, William Shakespeare, Thomas Hobbes, René Descartes, John Locke, David Hume, Benjamin Franklin, Adam Smith, Immanuel Kant, Mary Wollstonecraft, Jane Austen, John Stuart Mill, Charles Darwin, Karl Marx, Frederick Douglass, Friedrich Nietzsche, Florence Nightingale, William James, Emma Goldman, Maria Montessori and Carl Jung.

That's 22 men and 6 women, nearly all of them Western. It's a fault, not a principle, and the four women added last narrow it without undoing it. [The figures](docs/THE_FIGURES.md) says what it does to a debate.

## Try it

You need Python 3.12 and an OpenAI API key. Questions that need present-day facts also use an [Exa](https://exa.ai) key, and a local list of private terms the Researcher must never send out. Without that list, it refuses.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then add your keys
```

**The books aren't in this repository.** It holds the recipe for each one: where the text comes from, what to strip out, and how to cut it up. You build all twenty-eight once, on your own machine:

```bash
python -m scripts.build_books
```

It fetches each book from Project Gutenberg, cleans it, cuts it up, checks the result against a known fingerprint, and works out each passage's meaning for searching. If it stops, run it again and it carries on from there. It needs `rsync`.

Then start it, and open http://127.0.0.1:8000:

```bash
uvicorn app:app
```

**To ask about a document,** add it under the question: a `.docx` or a `.pptx`, up to 12,000 words. Its text goes to OpenAI when you ask, and its pictures only if you press for them to be read.

**What it costs:** recent debates took five to ten minutes and 10 to 16 cents. A simpler question, where each figure answers alone, took three to four and a half minutes and under 2 cents. A run stops itself at 50 cents. Reading a document's pictures, and drafting new wording for it, are runs of their own that stop at 10 cents each.

**What it leaves out on purpose:** agent frameworks, hosted vector databases and ready-made retrieval pipelines. Building those loops by hand is how you find out what they do.

## Where it's up to

| | |
|---|---|
| **Done** | All twenty-eight figures, both kinds of run, the Researcher, the Detective, the page you ask from, a fixed set of twelve questions, a study over a hundred, and [the handoff](docs/HANDOFF.md). Version two is closed, tagged `v2.0`. Version 2.1 adds [a document of your own](docs/GIVE_IT_A_DOCUMENT.md): comments on it, and new wording in your own file. Two debates about a document have been seen live, and in neither did a figure change its mind |
| **Next** | The cloud: the same thing, where the owner's laptop doesn't have to be |

How each phase went, and what it taught, is in the [history](docs/HISTORY.md).

## Read more

| If you want | Read |
|---|---|
| Why it exists, and what it hasn't shown | [Why](docs/WHY.md) |
| A question followed from start to finish | [How it works](docs/HOW_IT_WORKS.md) |
| What happens to a document of your own | [Give it a document](docs/GIVE_IT_A_DOCUMENT.md) |
| Who the figures are, and what's wrong with the line-up | [The figures](docs/THE_FIGURES.md) |
| How leaks are found, and what's missed | [Finding leaks](docs/FINDING_LEAKS.md) |
| What a hundred questions showed | [The hundred](docs/THE_HUNDRED.md) |
| What every run writes down | [What a run records](docs/RUN_RECORD.md) |
| How to add someone | [How to add a figure](docs/ADD_A_FIGURE.md) |
| What it showed, and what to take from it | [The handoff](docs/HANDOFF.md) |
| The decisions in force | [What stands](docs/WHAT_STANDS.md) |
| What comes next, and what's left out | [Roadmap](docs/ROADMAP.md) |
| The words, in plain ones | [Glossary](docs/GLOSSARY.md) |

Two more are kept as working notes, long and unedited: the [decisions log](docs/AGENT_CHOIR_V2_DECISIONS.md) and the [build plan](docs/AGENT_CHOIR_V2_BUILD_PLAN.md).

---

Copyright (c) 2026 a-j-rz. All rights reserved; see [`LICENSE`](LICENSE).
