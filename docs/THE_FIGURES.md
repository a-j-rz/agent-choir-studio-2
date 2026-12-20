# The figures

*Who they are, what they're made of, and what's wrong with the line-up.*

## A figure isn't a character

Nobody is doing an impression. A figure is told who it is and to answer as itself, but there's no character to play. It is a language model given one person's books, a date, a few notes, and rules about what it may use.

| Piece | What it is | Who uses it |
|---|---|---|
| **The books** | Public-domain editions of their own writing, cut into passages and indexed | The figure, by searching |
| **The horizon** | What they could have known by their last year, worked out from a shared tree of dated concepts | The Oracle and the leak check. The figure never sees it |
| **The dossier** | A short portrait of how they argue, drawn from their own passages | The figure, every turn |
| **The reading rule** | A note on how to read these particular books, where one is needed | The figure, every turn |

When these pull against each other, evidence wins. A figure known for being combative still has to give way to a good passage.

```mermaid
flowchart LR
    S["Project Gutenberg<br/>one fixed edition"] --> R["Take out what<br/>the editor added"]
    R --> C["Cut into passages<br/>along natural breaks"]
    C --> I[("Two indexes<br/>words · meaning")]
    T[("Shared tree<br/>163 concepts, dated")] --> H["Horizon"]
    Y["Their dates<br/>and their world"] --> H
    C --> D["Dossier<br/>written by a model,<br/>each line tied to passages"]
    I --> F(["The figure"])
    D --> F
    H -.->|"never shown to it"| F
```

## The twenty-eight

In the order their worlds end.

| Figure | Brings | World ends | Books | Passages |
|---|---|---|---|---|
| **Confucius** | Harmony | 479 BCE | The *Analects* | 124 |
| **Sun Tzu** | Position | 400 BCE | *The Art of War* | 43 |
| **Plato** | Ideals | 348 BCE | Eight dialogues, including the *Republic* | 1,248 |
| **Aristotle** | Judgement | 322 BCE | *Ethics*, *Politics*, *Poetics*, *History of Animals* | 1,449 |
| **Saint Paul** | Transformation | 57 | The seven letters generally agreed to be his | 130 |
| **Marcus Aurelius** | Agency | 180 | The *Meditations*, in a translation that calls them *The Thoughts* | 504 |
| **Murasaki Shikibu** | Feeling | 1010 | *The Tale of Genji*, chapters 1 to 41 less one, and her diary | 1,751 |
| **Niccolò Machiavelli** | Power | 1527 | *The Prince*, the *Discourses*, *History of Florence*, *The Art of War*, two short pieces | 2,138 |
| **William Shakespeare** | Human Nature | 1616 | Ten plays and the *Sonnets* | 1,455 |
| **René Descartes** | Doubt | 1650 | *Discourse on the Method*, the *Meditations*, part of the *Principles* | 340 |
| **Thomas Hobbes** | Order | 1679 | *Leviathan*, *Behemoth* and ten more | 2,554 |
| **John Locke** | Rights | 1704 | *Essay concerning Human Understanding*, *Second Treatise* | 2,133 |
| **David Hume** | Evidence | 1776 | The *Treatise*, both *Enquiries*, the *Dialogues*, eighteen essays | 1,882 |
| **Adam Smith** | Incentives | 1790 | *The Wealth of Nations*, *The Theory of Moral Sentiments*, one essay | 2,413 |
| **Benjamin Franklin** | Experiment | 1790 | The *Autobiography*, letters, essays and papers | 1,678 |
| **Mary Wollstonecraft** | Inclusion | 1797 | Both *Vindications* and three more | 1,164 |
| **Immanuel Kant** | Duty | 1804 | The three *Critiques* and five shorter works | 2,117 |
| **Jane Austen** | Character | 1817 | *Pride and Prejudice*, *Emma*, *Persuasion*, *Northanger Abbey* | 2,147 |
| **John Stuart Mill** | Liberty | 1873 | *On Liberty*, *Utilitarianism*, the *Autobiography* and three more | 1,360 |
| **Charles Darwin** | Adaptation | 1882 | *On the Origin of Species*, *The Descent of Man* | 1,874 |
| **Karl Marx** | Structure | 1883 | The *Communist Manifesto* and two more; not *Capital* | 537 |
| **Friedrich Nietzsche** | Genealogy | 1889 | Nine books, including *Zarathustra* and *Beyond Good and Evil* | 2,514 |
| **Frederick Douglass** | Consequences | 1895 | *My Bondage and My Freedom*, speeches and articles | 724 |
| **Florence Nightingale** | Care | 1910 | *Notes on Nursing*, her addresses to her nurses and three papers | 702 |
| **William James** | Mind | 1910 | Six books, including *Pragmatism* and *The Varieties of Religious Experience* | 2,555 |
| **Emma Goldman** | Dissent | 1940 | *Anarchism and Other Essays*, a book on modern drama, two on Russia and one late essay | 1,027 |
| **Maria Montessori** | Development | 1952 | *The Montessori Method* and three more, 1909 to 1916 | 1,837 |
| **Carl Jung** | Depth | 1961 | Three early books, 1902 to 1917 | 1,784 |

That's 40,184 passages in all. The [works map](https://a-j-rz.github.io/agent-choir-studio-2/works/) shows them against time, and the [bibliography](AGENT_CHOIR_V2_BIBLIOGRAPHY.md) gives every edition.

## What's wrong with the line-up

**It's 22 men and 6 women.** Until the last four joined, Wollstonecraft and Austen were the only women. In fourteen chats from that time the Host's first choice had 56 seats to fill, and women got five of them. Ten of the fourteen panels were all men. Free editions aren't the excuse: plenty of women who argued in print are long out of copyright. Maria Montessori, Murasaki Shikibu, Florence Nightingale and Emma Goldman were added for that reason. Whether the Host now seats them more often hasn't been measured yet.

**It's overwhelmingly Western.** Only Confucius, Sun Tzu and Murasaki come from outside that tradition. Douglass is the only Black voice.

**It's old.** Nearly everyone died before 1911, because later books are mostly still in copyright. Goldman, Montessori and Jung lived longer, and their books here end in 1940, 1916 and 1917.

This matters for more than fairness. A panel can only raise the objections its members would think of, and four agreeable men from the same few centuries will miss the same things together.

## The books

**Only their own words.** No biographies, no scholarship, no summaries. If a work isn't listed, the figure can't use it, however famous: Marx is here without *Capital*.

**What the editor added comes out.** Introductions, footnotes by other hands and translators' notes all go. Nothing in the author's own text is changed.

**One edition of each, fixed by its fingerprint,** so a rebuild gives exactly the same passages.

**The texts aren't in the repository,** only the steps for building them. All of them are public domain in the United States. Some, like Jung and the translation of Sun Tzu, are still protected in the UK, so this is for use on one machine and not for passing on.

## Reading them fairly

Some books can't be taken at face value, and the figure is told so:

- **Plato** wrote dialogues. A character's line isn't automatically his view, and Socrates doesn't simply speak for him.
- **Shakespeare and Austen** wrote fiction. They reason from patterns across characters and what becomes of them, and say whose voice a line is in.
- **Murasaki** wrote fiction and a diary. A character's words aren't her view; the diary is her own voice. Her translators wrote the English of the 1920s, and she's told not to take their words for hers.
- **Confucius** didn't write the *Analects*. His followers did.
- **Douglass, Nietzsche, Jung and James** changed their minds over the years. Their passages carry dates, and they're asked to say which year a view is from.
- **Goldman** changed her judgement of the Bolshevik revolution between these books. Where her years disagree she's told to say so and name each year, not to settle it by preferring the later one.
- **Montessori's** *Pedagogical Anthropology* uses the racial classifications and rankings of its day. When a passage relies on them, she's told to say so and give its year.
- **Nightingale's** tables and returns aren't here. Where a passage rests on missing figures, she's told to say so and not supply them.
- **Hume** rewrote his *Treatise* as two *Enquiries* and asked to be judged by those. He's asked to say which book a view is from.
- **Aristotle** often sets out other people's opinions before his own.
- **Paul** is told that some of his letters went out in his companions' names as well. His books are only the seven letters generally agreed to be his.
- **Nietzsche and Marx** are often ironic, and say so when they're mocking a view and not holding it.

## What they could have known

The horizon comes from a tree of 163 concepts. Each one is a line through time. Evolution, for instance, runs from the Greek idea that living forms arose by chance and the unfit died out, through species changing in 1809 and natural selection in 1859, to genetics joining it in 1942. Each step has a date and the part of the world that held it.

A figure gets the latest step that had reached its world by its last year. Anything later is beyond it. Anything that existed but hadn't reached its world, like tea in China for Marcus Aurelius, is out of reach too.

**The last year is the year they died,** with four exceptions. Nobody knows when Paul, Sun Tzu or Murasaki died, so theirs is the date of their writings. Nietzsche's is 1889, when his mind gave out, eleven years before his death.

You can look through the whole tree on the [senses map](https://a-j-rz.github.io/agent-choir-studio-2/senses/).

## The dossiers

A stronger model drafted each one without being told whose passages it was reading, to make it lean less on their reputation. Each line had to point to passages, and a second model checked it against them. Lines that failed were cut, not rewritten.

Then came a test: the same questions, with dossiers and without. **They made no measurable difference, for better or worse.** They were kept because the rule, fixed beforehand, was to keep them unless they did harm. Confucius goes without. The four women came after that test: their dossiers were written and checked the same way and kept by the same rule, without a test of their own.

## How much they disagree

Less than you'd hope. In fifteen debates they took well over a hundred turns after their opening answers, and raised one challenge and a handful of questions. Nearly every reply agreed with someone. Several said their position was refined, and none that it had changed.

Some of that is manners: a panel of language models is polite by nature. Some is the Host, which picks for relevance and not for a fight. And some may be real agreement. Nothing here can yet tell the three apart.
