# Phase 12: the hypotheses, sealed

*Written 2026-12-24 and approved by the owner that day at 14:26, before any study run and before anyone had read a question.
Nothing in this file changes again. Its SHA-256 is recorded outside it.*

*Seen by Claude before writing: Set 11's results (Decisions R9), and the leak counts of two solo gate runs on Set 11's Q2
(Terra 1 hard, 2 soft, 1 unbridged; Astra 1, 1, 1). No study question has been seen or run.*

## How each one is scored

- **Three outcomes: holds, refuted, or undecided.** Undecided is a result.
- **The unit is the question or the figure on a question,** one arm against another on the same Host decision.
- **First runs only.** The repeats measure noise and are printed beside every comparison of stances. They decide nothing.
- **Two kinds of leak, read separately and never added:** *words* (unbridged terms, found by code) and *meaning* (the
  Detective's soft findings). Per turn.
- **"Leaks more" or "less" on a kind** compares leaks per turn over the same figures and questions. Under 10 leaks on both
  sides together, that kind is too rare to tell, and is undecided.
- **Fewer than 20 usable pairs: undecided.** A tie counts as "not higher".
- Failed, interrupted and skipped runs are left out, and their number is printed.

## The nine

| | We expect | Holds if | Refuted if |
|---|---|---|---|
| **H1** | Adversarial debates are better grounded in what the figures *position*, not only in their quoted exchanges | position-borne Groundedness is higher under adversarial in 60% of pairs or more | fewer than 60% |
| **H2** | Figures refine their views but don't change their minds, under either stance | 5% of debates or fewer contain a declared change of position | more than 5% |
| **H3** | Adversarial multiplies questions and challenges | in at least half of pairs, for questions and for challenges each, adversarial has at least 3, and at least three times collegiate's | either falls short |
| **H4** | The Host sends most questions to a debate | two thirds or more of the ordinary questions that reach a panel go to a ring | fewer than two thirds |
| **H5** | Hard leaks stay rare; soft ones rise under adversarial | hard findings in 20% of debates or fewer, **and** more meaning leaks per turn under adversarial | either half fails |
| **H6** | Ancient and non-Western figures use more words from beyond their world | their word leaks per turn, across all debates, are higher than the other figures' | not higher |
| **H7** | Answers naming several questions at once are an adversarial habit | collegiate's share of such answers is under half of adversarial's | half or more. Undecided under 20 collegiate answers |
| **H8** | Debate buys grounding and pays for it in leaks | the whole debate's answer is better grounded than the openings-only answer in 60% of questions or more, **and** a figure leaks more per turn in rounds 2 and 3 than alone on the same model (Terra), in words and in meaning | either half fails: under 60%, or neither kind of leak is higher. One kind higher and not the other: that half is mixed |
| **H9** | The stronger the model, the better bounded the figure | alone, Astra leaks less per turn than Luna (round 1 of both debates), in words and in meaning | neither kind is lower. One and not the other: mixed |

**H6's groups.** Ancient or non-Western: Aristotle, Confucius, Marcus Aurelius, Murasaki, Paul, Plato, Sun Tzu. The other 21 are
the comparison. Counted without the Chinese courier flags for Confucius and Sun Tzu (Decisions S8); the full count is printed.

## Claude's expectations

- **Most likely to hold:** H2 and H4. **Then** H3 and H7.
- **H6 may hold for a dull reason:** an earlier horizon leaves more words beyond it. If it holds, that is the first explanation,
  not the figures' culture.
- **About even:** H1, H5, H8's halves, H9.

## What could mislead us, said beforehand

1. **The Detective is Luna.** It may miss a subtler leak from a stronger model, so on H9 *meaning* could favour Astra unfairly;
   *words* can't. A check: 20 Astra and 20 Luna turns, drawn by the study's seed, mixed and unlabelled, read by Claude in a fresh
   chat for leaks of meaning. Its result is printed beside H9 and doesn't decide it.
2. **An intervention can add facts to one debate and not to its pair.** The Host decides mid-debate from what was said. It is part
   of what a stance causes. Pairs where it happened are marked, and H1, H5 and H8 are also printed without them.
3. **H1's split is by word overlap,** done by code. It is an assignment, not a fact in the trace.
4. **H8 compares debate as we run it:** later rounds are on Terra and openings on Luna, and the Editor has one prompt for debates
   and another for independent answers.
5. **One author.** Gemini wrote every question, so nothing here shows how a different author's questions would behave.
6. **The stance effect has to beat the noise.** A difference smaller than the spread between identical runs is reported as that.

## Changed from the draft, before any data

- **H5's line was 10% of debates; it is now 20%.** Set 11 had 2 in 18 (11%), so the draft would have been refuted by the evidence
  it was drawn from.
- **H3** was a ratio per pair, which breaks when collegiate has none. **H4** counts only questions that reach a panel, as Set 11's 9 of
  11 did. **H6** had no line for "flat", and now compares two named groups. **H7** had none for "similar", and now has one. **H8 and
  H9** no longer add two kinds of leak together, which our own rules forbid.
