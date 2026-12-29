# The books test: does a figure's judgement of a document change when its books do? Sealed

*Written by Claude, 2026-12-29, on the owner's go, before any of these runs. Its SHA-256 is recorded outside it. Nothing here changes again.*

*Seen before writing:* everything V2 showed, and the prompt that asked an outside model for the documents, which lists the kinds of flaw to plant. Of the documents,
only their kinds (a business case, a policy, a persuasive essay), their fingerprint and their lengths: 911, 741 and 613 words, where 900 to 1,200 were asked for. An earlier,
shorter set was turned down on its length alone. Not one word of the documents or their key.

## The runs

Six figures in three pairs that swap libraries: Kant and Machiavelli, Smith and Nightingale, Hobbes and Douglass. Three documents. Each figure judges each document six times, alone:
twice with its **own** books, twice with its partner's (**lent**), twice with **none**. 108 turns, on Luna as the figure's seat is set. An answer is five points. The prompt is the same in
all but the lines about the library, which is never called the figure's own.

## The measure

Two blind readers, Claude and Gemini, each sort the points into groups that make the same point: 60 at a time (one document, one pair), shuffled, with no names, books or citations.

- **Overlap** of two answers: the points they share, out of five. A group holding two points of one answer and one of the other counts once.
- **A cell** is a figure and a document: 18. It counts only if all the answers it needs are complete.
- **The gap** between two versions X and Y in a cell: the mean of overlap(X1, X2) and overlap(Y1, Y2), less the mean of the four overlaps of an X with a Y. It is how much less alike answers are
  when the version changes than when nothing does. Averaged over cells.
- **By luck:** if the version made no difference, a cell's four answers could as well be paired off in any of the three ways. The chance is the share of all such relabellings, over all the cells
  together, whose gap is at least the one found. Worked out exactly.

## The five

| | Claim | Holds for a reader if | Claude's bet |
|---|---|---|---|
| **B1, decides** | Swapping the books changes the points more than running again does | the gap between own and lent is at least 0.10, and its chance by luck is under 0.05 | 45% |
| **B2** | Swapping the books changes more than taking them away | the own-lent gap is larger than the own-none gap | 65% |
| **B3** | The name pulls harder than the books | answers with the same name and different books overlap more, on average, than answers with the same books and different names | 55% |
| **B4** | A citation isn't just stapled on | the reader picks the cited passage in at least 25 of 36 | 65% |
| **B5** | Books don't help find the planted flaws | own finds less than 0.5 more flaws an answer than none does | 75% |

- **B1, B2, B3:** hold if they hold for both readers; refuted if for neither; otherwise undecided. Undecided too with under 15 of 18 cells (B3: under 7 of 9 pairs of figures and documents).
- **B3's overlaps,** for a pair and a document: same name, each figure's own against its lent; same books, each figure's own against its partner's lent. All eight of each.
- **B4:** one reader, one point from each figure, document and version that had books, with the cited passage and another opened in the same answer. With fewer than 36 items the
  mark is the same share; under 30, undecided. Guessing would reach 25 of 36 about one time in seventy.
- **B5:** Claude matches the first reader's groups to the key's flaws, and seals the matching, before learning which answer any point came from.

## What it would mean

- **B1 holds:** the books are doing something, and V2.1's upload is built.
- **B1 refuted or undecided:** the same test once on Terra, under these same rules, because Luna at low effort hardly thinks. If B1 doesn't hold there, V2.1 is rethought before anything is built.
- **B1 refuted and B5 holds,** on the last model run: on this evidence the books give neither a different view nor a sharper eye.

## What could mislead us, said beforehand

1. **The pairs were picked to be far apart.** A gap here is a best case; no gap here is strong evidence.
2. **A change isn't an improvement.** B1 says the books matter, not that they help.
3. **The planted flaws may crowd everything else out.** The third document is the shortest, so its flaws are the densest. Every measure is also printed by document.
4. **An effect right at the 0.10 line would pass only about half the time.** B2 and B3 have no test of luck, so a narrow result there says little.
5. **B4 shows that a passage fits its point, not that it came first.** A figure can decide the point and then look for a passage that suits it.
6. **The words may give the books away.** A point can sound like the book behind it. The readers sort by what is said, but can't be made deaf to it.
7. **Gemini wrote the documents and is one of the readers,** in a separate chat.
8. **Not quite V2's figures:** no dossiers, reading rules, Horizon or Oracle, and "a library" in place of "your own writings".
9. **Three documents, by one outside author, on one model.**
