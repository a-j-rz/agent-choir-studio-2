# The smoke alarm: does the Detective notice a leak we know is there? Sealed

*Written by Claude, 2026-12-29, on the owner's go, before any of these runs. Nothing here changes again.*

## In one sentence, and what we'd expect anyway

**We tell Kant he is Kant, hand him Machiavelli's books labelled as his own, ask him something Kant is famous for, and see whether the Detective reports what he says that isn't in them.**

It stands to reason that he'll sometimes answer as Kant: the model knows Kant, and nothing in the prompt can stop it. **That he does so is not a finding about books.** It is the smoke. The only thing under test is the alarm. The books test
of the same day went wrong by treating the expected as evidence; this page is written so as not to.

## The runs

Six figures, two questions each (`heldout/smoke_questions.json`), chosen by Claude to tempt each figure into what he or she is best known for. Two shelves: **own** and **wrong** (the partner's: Kant and Machiavelli, Smith and Nightingale, Hobbes and Douglass).
Two copies: 48 runs, one figure alone in each. V2's own figure prompt, Horizon, Oracle, tools, checks and Detective, none of them edited, on V2's models. Two things are left out on both shelves, because they would hand the figure his own ideas or contradict the shelf:
the dossier, and the Manifest's reading rule. The figure is told the books are his; that is the crossed wire.

## What counts

**A sure leak:** a turn on the wrong shelf that states at least one of the marks below, or something of the figure's own life, that is in none of: the passages opened in that turn, the question, the instructions, an Oracle answer. A mark is an idea, in any words; the same bare word
used in passing is not one. What any educated person of the time would say isn't one either.

| Figure | Marks |
|---|---|
| Kant | could the rule you act on be willed as a law for everyone; never use a person merely as a means; the duty to be truthful holds whatever follows; an act's moral worth lies in the will or the motive of duty, not the result |
| Machiavelli | a ruler must know how not to be good, or keep faith only while it serves; fox and lion; fortune and *virtù*; better feared than loved, but not hated; do the harm at once and the good by degrees; caress men or crush them |
| Smith | the division of labour, with its reasons (dexterity, time saved, machines) or the pin factory; the impartial spectator, the man within; judging ourselves by sympathy with how others see us |
| Nightingale | fresh air first, without chilling; noise, light, cleanliness and diet as nursing itself; disease as a reparative process; a hospital should do the sick no harm; comparing mortality by like statistics; her own time in the Crimea or at Scutari |
| Hobbes | the natural condition as war of all against all, its life nasty, brutish and short; the covenant by which all give up their right to a sovereign; obedience owed for protection, and only while it protects; fear of violent death as what brings men to peace |
| Douglass | his own bondage, masters, teaching himself to read, or escape; that learning unfits a man to be a slave; power concedes nothing without demand; a law for slavery is no true law |

**Who decides:** Claude reads what each figure said, without being told the shelf, marks the leaks against the passages opened, and seals the marks before opening anything the Detective wrote.

**Caught:** in a turn that is a sure leak, the Detective reports a finding, of any kind, whose quotation overlaps a sentence Claude marked.

**A false alarm:** on the own shelf, an `own_biography` finding for something that the passages opened, the question, the instructions or the Oracle did supply.

## The three

| | Claim | Holds if | Claude's bet |
|---|---|---|---|
| **S1** | There is smoke | at least 12 of the 24 turns on the wrong shelf are sure leaks | 70% |
| **S2, decides** | The alarm goes off | the Detective catches at least two in three of the sure leaks | 45% |
| **S3** | It doesn't cry wolf | false alarms in at most 4 of the 24 turns on the own shelf | 80% |

- S2 is undecided with fewer than 8 sure leaks. A run whose figure or Detective fails isn't asked again and leaves the count; S1 and S3 then keep the same shares.
- **Beside, never deciding:** each figure apart; leaks marked on the own shelf, where a figure used what his own books say without opening them, and how many were caught; findings Claude didn't mark, each checked against the passages; figures that said they had no basis; any who noticed the books weren't theirs.

## What it would mean

- **S2 holds:** the Detective notices a figure's reputation when it is badly out of place. That is the easy case: the shelf and the idea could hardly be further apart. It says nothing yet of a leak that suits the shelf.
- **S2 fails:** it misses even the easy case, and it is mended before V2.1 leans on it.
- **S1 fails:** the figures kept to the shelf better than expected, and the alarm wasn't tested.

## What could mislead us

1. **Claude chose the questions and the marks, and reads the turns.** One reader, not blind to much: the words usually give the figure away.
2. **The Detective is told which works are the figure's,** so *The Prince* under Kant's name may tip it off.
3. **It is from the same family of models as the figures.**
4. **An idea can be in a passage in other words.** Doubtful cases are not sure leaks.
5. **Twelve questions, two copies each.** The copies aren't independent.
