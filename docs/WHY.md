# Why this exists

*The README says what Agent Choir is and what it has found. This page is about why it's worth building, what it's trying to learn, and what it hasn't shown.*

## An answer you can audit

Anyone can get a confident answer out of a language model. Confidence is the one thing it can always produce, whether or not it has earned it.

What's harder to get is an answer you can check: what it was based on, what it was allowed to know, what slipped in anyway, and how much work went into it. That's what this project is after. Not a surer answer, but one you can rightly trust or rightly doubt.

The historical figures are the test rig. The part that should outlast them is the machinery that watches them.

## The problem underneath

> What makes language models powerful reasoning tools is that they know everything. What makes them flawed parts of a system that has to be predictable is that they know everything.

Any serious use of AI inside an organisation runs into this. You give a model your policies, your figures, your case file, and ask it to reason from those. It mostly does. But it has also read nearly everything else, it can't set that aside, and when there's a gap it fills it without telling you.

There's no clean fix, only options that cost more as they work better:

| Option | What you get | What it costs |
|---|---|---|
| **Tell it, then check** | An instruction it mostly follows, and a record of where it didn't | Little. It leaks the most. |
| **Have a second model check the first** | Some leaks caught before anyone sees them | More time and money, and the checker knows everything too |
| **Train a small model on your material alone** | A boundary that's real, not requested | Most of the broad reasoning you wanted a large model for |

This project lives on the first row, on purpose. It's where most real systems are, usually without the checking.

The useful question isn't "how do we stop it leaking?" It's "how much is it worth spending to leak less, on *this* question?" Working out someone's eligibility and helping them think a problem through don't deserve the same answer.

## The approach

**AI models judge, and software enforces.** A model is used only where judgement is needed: reading a question, arguing from a passage, writing an answer. Everything that can be checked is done by code: searching, counting, routing, limits, whether a quote is really on the page it came from.

Then the second is used to watch the first, and everything is written down.

## What it's trying to find out

1. **How tightly can a model be held to a set of evidence?** And where does it slip: in a word, in an idea, or in knowing something about itself it was never told?
2. **Does arguing help?** Do four voices that have to answer each other reach a better-grounded answer than one, or just a more confident one?
3. **How much machine does a question deserve?** Some want one quick answer, and some want a debate. Deciding that well may be worth more than anything that happens afterwards, because the cheapest run is the one you don't need.
4. **Can you tell how far to trust the result** from the record, and not from how sure it sounds?

## What it deliberately doesn't do

**It doesn't give a single score for quality or trust.** It measures separate things and shows them separately. Adding them up would produce a number that feels like certainty and isn't, which is the very problem it's here to study.

**It doesn't learn from one run to the next.** Each run starts clean, so that two of them can be compared.

**It doesn't give anyone a side to argue.** Each figure speaks only from its own books. Left to the default, collegiate debate, they're very polite: when two of them disagree, it's because their evidence does. Choose an adversarial debate and they're asked to contest what their books give grounds to contest, and they do, far more often. The page shows which kind of debate it was.

## What it hasn't shown

**That its answers are better than one good model's.** That isn't the claim, and it hasn't been tested. The claim is narrower: an answer reached by deliberation, whose premises you can trace to passages someone actually opened.

**That debate makes an answer better grounded.** In [the hundred questions](THE_HUNDRED.md) it didn't: the whole debate was better grounded than its opening answers in 9 cases of 25, and worse in 14.

**That all of this machinery prevents leaks better than books and a polite request.** [Tested without it](THE_HUNDRED.md#and-without-the-machinery), the cheapest model brought in more later ideas, by a thin margin. Given only its books, it did as well as with everything. What the full version has that the others don't is a record of what each figure was told.

**That the figures change their minds.** Asked to contest, they question and challenge each other; left to the default, they rarely do. They refine their positions, sometimes because of another figure's argument. In the 130 debates of [the hundred questions](THE_HUNDRED.md), there was one in which figures, two of them, said their position had changed.

**That what holds for these figures holds for your documents.** Dead authors were chosen because their leaks are easy to spot. A policy library doesn't come with a date after which it can't know anything.

**That a clean report means a clean run.** The Detective is from the same family of models as the figures it's checking. It knows what they know, so it can miss what they'd miss.

## Where it came from

Agent Choir began as a smaller experiment. Version one kept a single question fixed and changed how the agents worked together, to see what each arrangement did to speed, cost and quality.

Its main lesson was uncomfortable. The arrangement that looked most thoughtful, agents taking turns to respond to each other, was also the best at talking itself into a confident mistake. Agreement between agents tells you they agree. It doesn't tell you they're right.

This version starts from there. The first one watched the debate. This one watches everything around it. ([The full story of version one](AGENT_CHOIR_LINEAGE_V1.md).)
