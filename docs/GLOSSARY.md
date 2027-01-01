# Glossary

*Plain words first. Where the code or the notes use a different name, it's in brackets.*

## Who does what

| Word | Meaning |
|---|---|
| **Host** | Reads your question, decides what should happen to it, scores it and picks the panel. Answers it only when there's one right answer |
| **Figure** | One historical person, as a model limited to that person's books |
| **Panel** (cast, Choir) | The four figures asked |
| **Alternates** | The Host's second choice of four |
| **Researcher** | Looks up present-day facts, when a question needs them |
| **Oracle** | Explains a modern idea to a figure, without saying what to think of it |
| **Editor** | Writes the answer from what the figures said |
| **Detective** | Looks for anything a figure used that nobody gave it |
| **Describer** | Says what is in a document's pictures, before the question is asked, if you press for it |
| **Writer** | After a run about a document, asks for the facts it lacks, then drafts new wording for the recommendations you tick |

## The question

| Word | Meaning |
|---|---|
| **Restated question** (canonical question) | Your question as one neutral sentence. The figures see it, never your own words |
| **Answer criterion** | One sentence saying what would count as an answer |
| **Score** (complexity) | 0 to 10, from five things marked 0 to 2. It decides the route |
| **Answering alone** (hub-and-spoke) | Each figure answers once, separately. For scores of 0 to 4 |
| **Debate** (token-ring) | Up to three rounds, taking turns. For scores of 5 to 10 |
| **Opening answers** (Round 1 baseline) | What each figure said before hearing anyone else |
| **Disposition** | The shape of the answer: a conclusion, an even split, or not enough to go on |

## A document

| Word | Meaning |
|---|---|
| **Place** | A numbered piece of your document: `D6.3` is the third piece of the sixth section, `S10` a slide, `S10.p1` the first picture on it |
| **Point** | One thing a figure would say to the document's author, about one place |
| **Recommendation** (note) | One point, or several that say the same thing, as the page shows them |
| **To-do list** | What the recommendations you ticked ask for that new wording can't do, such as taking out a slide |
| **Gap** | A question in square brackets where the Writer lacked a fact: *[how much?]*. At most one in a piece, and none in a title, or code marks it |

## The books

| Word | Meaning |
|---|---|
| **Corpus** | All of one figure's books |
| **Manifest** | The list of exactly which works and editions those are |
| **Recipe** | The scripts that fetch, clean and cut up the books |
| **Passage** (chunk) | One piece of a book, usually a section or a paragraph or two |
| **Index** | What makes the books searchable. Each figure has its own |
| **Searching by word** (BM25) | Finds passages with the same words. Rare words count for more |
| **Searching by meaning** (embeddings) | Turns each passage into 384 numbers, so that passages about the same thing end up close together |
| **Merging** (RRF) | Combines the two result lists using only each passage's position in them |
| **Reading rule** | A note telling a figure how to read its own books, such as "a character's line isn't your view" |
| **Dossier** | A short portrait of how a figure argues |

## What they could know

| Word | Meaning |
|---|---|
| **Horizon** | Where a figure's world ends: what it could have known by its last year |
| **Concept** (lineage) | One idea followed through time, such as evolution |
| **Step** (sense) | What that idea meant in one period, with its date and the part of the world that held it |
| **Beyond** | Known only after the figure's time |
| **Out of reach** (unreached) | Known at the time, but not in the figure's part of the world |

## Leaks

| Word | Meaning |
|---|---|
| **Leak** | A figure used something nobody supplied |
| **Serious finding** (hard) | Code found a word from beyond the figure's world, and nothing on record that supplied it |
| **Possible leak** (soft) | The Detective's judgement that something is unaccounted for. Never certain |
| **Grounded** | A claim that a figure made and its evidence backs, or one that says plainly what the books don't settle |
| **Planted leak** | One we hid on purpose, to see if it would be caught |
| **Books don't settle it** (insufficient corpus basis) | A figure's honest "I can't answer that from what I wrote" |

## The machinery

| Word | Meaning |
|---|---|
| **Model** | The AI itself. It reads text and writes text, and does nothing else |
| **Token** | The unit models are charged by: a word, or part of one |
| **Reasoning effort** | How long a model may think before answering |
| **Tool call** | A model asking code to do something. The code decides whether to |
| **Prompt** | The instructions a model is given. Each is fixed and fingerprinted |
| **Run** | One question, from start to finish |
| **Record** (trace) | The folder holding everything that happened in a run |
| **Fingerprint** (hash, SHA-256) | A short code worked out from a file. Change one letter and it changes |
| **Frozen** | Fixed, and not to be touched until a test is over |
| **Mutation** | Breaking something on purpose, to see that a check notices |
| **Blind** | Judging without knowing which version you're looking at |
