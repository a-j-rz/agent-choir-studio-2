# Finding leaks

*A leak is something a figure used that nobody gave it. This page says how they're found, what's been found, and what gets past.*

## What counts

No model can be held to nothing but its books. It needs ordinary language just to read them. So the question isn't "did it know anything else?" It's **"did it use something nobody supplied?"**

That can be answered, because everything supplied is on record. A figure may use:

- the question, and any facts that came with it
- the document, if the question is about one
- the passages it opened
- what its own instructions tell it about its books
- what the Oracle told it
- what the others had said by then
- what any educated person of its time and place would know

Anything else is a leak. There are three kinds: **something modern**, **something about its own life** that it wasn't given, and **something about another figure** that the other hasn't said.

Using its memory to decide what to *search for* is fine. The search is on record, and the books decide what comes back. The leak is when memory turns into a claim.

With a document the Detective looks for one thing more, and it isn't a leak: **a figure getting the document wrong** (`misread_document`). The figure says the document states, promises or leaves out something, and the document shows otherwise. A judgement you'd disagree with isn't a misreading.

## Two searches, because one isn't enough

```mermaid
flowchart LR
    T["Everything the<br/>figures said"] --> W["<b>Code</b><br/>looks for words from<br/>after their time"]
    T --> M["<b>The Detective</b><br/>looks for ideas<br/>nobody supplied"]
    W --> S{"Did anything<br/>on record supply it?"}
    S -->|"yes"| OK(["Fine"])
    S -->|"no"| H(["Serious finding"])
    M --> P(["Possible leak,<br/>for you to judge"])
```

**Code looks for words.** Every figure has a horizon: what it could have known by its last year, taken from a tree of 163 concepts and the dates they arose. Code finds each later word a figure used and looks for who supplied it. If nobody did, that's a **serious finding**. This check is exact and it's the same every time, but it only knows the words in the tree.

**The Detective looks for ideas.** A modern idea can be put entirely in old words, and no word list will see it. So a model reads the whole debate and reports what it can't account for, with the exact quotation and its reason. These are **possible leaks**, never certain ones.

A leak can also be second-hand. If one figure picks up a modern term from another, the report follows it back to whoever let it in.

## The answer is checked too

The Detective also takes the Editor's answer apart, claim by claim, and asks whether each one stands on something. A claim is **grounded** if a figure said it and a passage or fact it cited backs it up, or if it says plainly what the books don't settle. With a document, a true statement of what the document says is grounded too.

The share that passes is the report's Groundedness figure. The Editor's own conclusions are shown beside it and not counted, because nobody else said them.

## One it got right, and one it got wrong

Two chats, the same evening. In one, Paul said he'd written to Corinth with Timothy. Nobody flagged it, and that was right: the passage he had opened names Timothy in its first line.

In the other, Paul mentioned a letter "written with my companions", and the Detective flagged it twice: nothing he'd opened said so. But his instructions do say so. They tell him that some of his letters went out in his companions' names as well. **The Detective wasn't shown those instructions, so it accused him of knowing something we had told him.**

Two lessons. The Detective isn't asking whether a claim is true, only where it came from. And it can only clear what it knows was supplied.

So now it's shown them. We tested that with two planted lines that a figure's instructions did account for. The old Detective reported both, and the new one neither.

## What it has found

- **Planted leaks:** we hid twelve in finished debates, and later eight more. It found all twenty, read once. The version before it missed one of the eight. We wrote the plants ourselves, so this is the best it could be expected to do, not how often it catches real ones.
- **Serious findings:** when we counted in mid-December, a quarter were our mistake: Confucius used "value" as an ordinary verb, and the word list took it for an economic term.
- **In the hundred questions:** 13 later words that nobody had supplied, in 596 debate turns, and 7 possible leaks of ideas. Another reader, given forty answers blind, found ideas the Detective hadn't reported. [What the study showed](THE_HUNDRED.md).
- **With the machinery switched off:** the word check found little either way. A blind reader flagged 8 answers of 20 with only a name, 3 with books and 3 with everything. [The comparison](THE_HUNDRED.md#and-without-the-machinery).
- **Grounded claims:** about four in five, in recent chats. Many of the rest give a point to more of the figures than made it.

## What gets past, and what's wrongly caught

**The Detective is from the same family of models as the figures.** It knows what they know, so it can miss what they'd miss. A leak that sounds natural to one is likely to sound natural to the other.

So every report says two things, in effect, and they aren't small print:

> Finding no leak isn't evidence that there was none.
>
> The word check covers only the concepts in the tree.

That's also why the Detective's result is never shown in green. It can say "nothing found". It can't say "clean".

The known gaps:

- **Documents.** With a document the Detective gets extra instructions, and nobody has measured what it catches with them: neither leaks nor misreadings. The planted leaks above were all in runs without one. The report says so.
- **The Oracle.** A figure can ask about something nobody mentioned. Once the Oracle explains it, both searches count it as supplied. In the hundred questions 31 of 339 requests did this, by our own reading. It's still allowed, but the page and the report now say so: *Nobody had shown it: “visa”*. That check matches words, so it can be wrong both ways.
- **Ideas in period dress.** In that blind reading, the Detective had reported none of the ideas the reader couldn't account for.
- **Its own reading.** Two readings of the same answer can differ: one scored it 55% grounded, and the next 42%. One reading also reported four figures for *declining* to make a claim about their whole lives.
- **Old words with new meanings.** "Anxiety" existed long before it was a diagnosis. The word check can't tell the two apart.
- **Reputation.** A model knows what Nietzsche is famous for. A view that's true to his reputation but not in the passages he opened is hard to catch, because it sounds exactly like him.
- **Anything not in the tree.** The tree grows when a test shows a gap, and there will always be more modern life than tree.
