# Give it a document

*Hand the panel a plan, a policy or a deck of your own, and ask a question about it. This page follows a document in, and a comment back out.*

**The document is what's judged. The books are what it's judged by.** Four figures read the whole of it, and each says what they'd tell its author, from their own shelf.

## The path

```mermaid
flowchart TD
    F(["Your Word or<br/>PowerPoint file"]) --> N["<b>Code</b> cuts it into<br/>numbered pieces"]
    N -.->|"only if you press"| P["<b>The describer</b> says what<br/>is in each picture,<br/>and you correct it"]
    P -.-> H
    N --> H["<b>The Host</b> reads it,<br/>scores the question,<br/>picks four"]
    H --> J["<b>Four figures</b> judge it<br/>from their own books"]
    J --> A["<b>The Editor</b> writes<br/>a short answer"]
    A --> R["Recommendations,<br/>in the document's order"]
    A --> D["<b>The Detective</b><br/>checks the run"]
    R -->|"you tick some"| Q["<b>The Writer</b> asks you<br/>for the facts it lacks"]
    Q -->|"you answer, or skip"| W["<b>The Writer</b> drafts<br/>new words for those places"]
    Q --> T["A list for you:<br/>what new words can't do"]
    W --> O(["Your own file,<br/>with the new words in it"])
```

**Pieces.** Code reads the file, and no model does. Each section, slide, paragraph and table gets a number: `D6` is the sixth section, and `D6.3` its third piece. Slides start with `S`. A slide with no title is shown to you under the largest words near its top, if any stand out. What code couldn't read is listed on the page before you ask. Where a picture or a chart went unread, the text the figures get says so.

**Pictures.** No figure ever sees one. If you press for it, a model describes each picture, literally, and you check the words before you ask. What goes to the panel is marked as a model's description, not the author's words.

**The panel.** The Host reads the document before it scores the question, so the score is about this document and not about documents in general. Each figure gives up to five points. A point names a place, quotes it or says what's missing there, and names the passages behind it, or none.

**The answer** is one paragraph. The points follow as **recommendations**, those that say the same thing side by side.

**Questions first.** Tick the recommendations you agree with, and add a fact if you have one. Before it drafts anything, the Writer sorts them three ways: those that new words could answer, those that only you can act on, and those that are praise. Then it asks for the facts it lacks, in six questions at most. Answer what you can in a line each, and skip the rest. You have thirty minutes. If it needs nothing, it goes straight on.

**Your to-do list.** "Take out the last three slides" isn't a job for new words. What you'd have to do yourself goes on a list after the recommendations, and in the PDF. You can copy it. The ticks on it last only while the page is open.

**New words.** The Writer drafts only for the recommendations that new words could answer. It's told to use only facts in the document or typed by you. Where one is missing, it's told to leave the piece as it is and say what it needs, or at most to leave one gap in square brackets. Code marks a piece with more than one gap, and a gap in a title. It also marks a headline that grew much longer, a line that no recommendation is about, and the same new words in two places. It shows these and repairs none. Then you get your own file back: Word with the changes tracked, or a clean copy. PowerPoint has no tracked changes, so a deck comes clean.

## Following one comment back

We invented a plan for a village library and asked where it was weakest. All four figures named the same place: the money for the second year. Here are two of them, from the record of that run.

**Franklin** pointed at piece `D6.3` and quoted it: "We have no promise of money for the second year." Code found those words in that piece. His point was that people's affection for the library isn't a fund, and that his own library began with promised sums. Behind it he named two passages. One, from his *Autobiography*, is on the subscription library he founded in Philadelphia, where each subscriber agreed to pay a sum down and "an annual contribution". The record shows the search that found it, and that he opened it. **The Editor judged that it supports the point.** The other, on keeping your promises to pay, it judged to support it only partly.

**Nightingale** said much the same about the same money. Her passage, from *Notes on Nursing*, is about being in charge: arranging things so that others can carry them on without you. She had opened it, and the words are hers. But it's about running a sickroom, not paying for a library. **The Editor judged that it supports her point only partly,** and the page says so beside it. Her advice may still be good. It just doesn't rest on her book as firmly as his does on that first passage.

That's the use of it. You don't have to ask whether a comment sounds wise. You can see what it stands on.

The run showed us two faults. The Host scored the question 1 of 10, because in that version it wasn't shown the document when it scored. Shown it, one new scoring gave 5. And Nightingale named the section, `D6`, for words that are in its third piece, so the check of that day marked a correct quote as wrong. It now looks in every piece under the place named.

## Who checks what

| | What is checked |
|---|---|
| **Code** | That the place exists. That the quoted words are there. That each passage named was opened. That no point is lost when they're grouped, and no recommendation when the Writer sorts them. That each change goes in where it should, and the rest of the file still reads as it did |
| **A model** | Whether a passage supports the point (the Editor). Whether a figure used something nobody supplied, or got the document wrong (the Detective) |
| **You** | Whether a picture's description is right. Which recommendations to take, and the facts the Writer asks for. The new wording, before you use it |
| **Nobody** | Whether the advice is good. Whether what your document says, or what you answer, is true. Whether the Writer sorted a recommendation rightly |

Code also marks any number or name in the new wording that is in neither the document nor what you typed. **It compares numbers and names, not meaning.** An overstatement in plain words passes. In one draft of the library plan the Writer had its authors say they "should tell" the donor what might happen to the gift. They had never said they would. Nothing was marked, because there was no new number or name in it.

## What leaves your machine, and when

- **When you add the file:** nothing. Code on your machine reads it.
- **When you press to have pictures read:** those pictures, to OpenAI. What was cropped away isn't sent, nor what a photograph says about where and when it was taken. If a picture's shape hides part of it, the corners of an oval or a rounded rectangle are cut off first. Any other shape waits until you choose to include it. Something laid over a picture doesn't hide it, and nor does the edge of the slide: a picture that hangs off it is sent whole.
- **When you ask:** the document's text, and your descriptions, to OpenAI. The Host, each figure, the Editor and the Detective are all given them.
- **When you ask for new wording:** the text again, with the recommendations you ticked and what you typed beside them. It goes once for the questions and once more for the draft, and your answers go with the second.
- **To a web search:** nothing. The Researcher is switched off, because a search could carry your document with it.

**What's kept:** the text and the descriptions, in the run's folder on your machine. The file itself is never kept, nor its name, nor any picture. So when you come back for a new copy, you're asked for the file again, and code checks that it's the same document.

## What it can't do

- **See a picture by itself.** A chart that's only a picture goes unread unless you have it described. PowerPoint's own charts are read from their numbers, and Word's aren't.
- **Number clauses that Word numbers itself.** The 3.2.1 beside a clause is drawn by Word and isn't in the text, so the panel doesn't see it.
- **Read other kinds of file.** Word (`.docx`) and PowerPoint (`.pptx`) only.
- **Take more than 12,000 words,** the descriptions included.

## What isn't known

- **No debate about a document has been seen live.** They've been run only with a stand-in for the model. Of the first four live runs about a document, none was a debate.
- **Whether it beats a plain chat hasn't been tested.** A good model, handed the same document, might say much the same.
- **Whether the books shape the advice is only partly known.** In one test, figures asked for a document's faults in plain words said much the same whoever's books they held. In another, asked ordinary questions, they argued from whatever books they were handed. Neither test used this path.
- **How often the Detective catches a misreading of a document** hasn't been measured.
- **The questions have worked live once, on one invented deck.** The Writer asked six, and four were answered. It then drafted four changes and left every headline as it was. It still gave one fact on two slides, and code marked it.
- **A new piece after a headline may not fit.** It goes into the headline's own box, in the headline's size. In that draft three of the four changes were new pieces of this kind, and at least one would run into the text below it. Nothing marks this, so look at each slide before you use the file.
- **Code can miss a slide's headline.** Where a slide has no title box, code takes its largest words near the top. On one slide of that deck it took a slogan instead, so a headline that grew there wouldn't be marked. Nor would it in a run from before code looked for them.
- **Descriptions have been tried on four invented, clean pictures,** one of them twice. Every printed word and number was right, and one description miscounted a table's columns. Real screenshots and photographs are untested.
- **The owner found one set of recommendations, on a document of his own, thought-provoking and apt.** That's one reader and one document.
