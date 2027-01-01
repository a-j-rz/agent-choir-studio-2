# How it works

*One question, from the moment you ask it to the moment the Detective signs off. For a picture of the parts, see [How it is built](https://a-j-rz.github.io/agent-choir-studio-2/built/). For why any of this exists, see [Why](WHY.md). For a question about a file of your own, see [Give it a document](GIVE_IT_A_DOCUMENT.md).*

## The rule underneath

**AI models judge, and software enforces.** A model is asked only for what needs judgement. Everything that can be counted, compared or looked up is done by code, which gives the same result every time.

The two meet at every step. A model says it would like to search; code decides whether it may, does the searching, and hands back the result. A model scores how hard a question is; code adds up the score and picks the route. No model is ever told that its scores are added up.

## The route

```mermaid
flowchart TD
    Q(["Your question"]) --> T{"Host<br/>reads it"}
    T -->|"one right answer"| A(["Answers it"])
    T -->|"can't be answered as asked"| X(["Says why"])
    T -->|"a fact is missing,<br/>and only you have it"| C["Asks you, once"] --> T
    T -->|"worth arguing about"| F{"Needs present-day<br/>facts?"}
    F -->|"yes"| R["Researcher finds and quotes them,<br/>and the Host scores again"] --> S
    F -->|"no"| S["Host scores it,<br/>code adds it up"]
    S --> P["Host picks four,<br/>and a second four"]
    P --> B{"You check<br/>the question"}
    B -->|"not quite"| T
    B -->|"0 to 4"| L["Four answer alone"]
    B -->|"5 to 10"| D["A debate,<br/>up to three rounds"]
    L --> E["Editor<br/>writes the answer"]
    D --> E
    E --> Z["Detective<br/>looks for leaks"]
```

## 1. The Host reads the question

The Host never answers a question worth debating. It decides what should happen to it: answer it on the spot, ask you for a missing fact, say why it can't be answered as put, or send it to the panel.

That first decision is the cheapest one in the system and may be the most valuable. A question that doesn't need four philosophers shouldn't get them.

If it goes ahead, the Host restates the question as one neutral sentence. A question about the panel's own lives or beliefs is asked of "each thinker", so they answer for themselves. That sentence is what the figures see. If the question is about a document, they see the whole document too. They never see your own words, your opinion, the score, or why they were picked. If they did, you couldn't tell whether they were reasoning or just agreeing with you.

## 2. The Researcher finds facts, if any are missing

Some questions turn on how things stand today. The Researcher gets three searches and six pages each time it's sent out, and it must copy out the words that support each fact.

Then code opens the page itself and looks for those words. If they aren't there, or the fact contains a number the quotation doesn't, the fact is dropped. What code can't check is whether a fact says slightly more than its quotation does, so that's a known weak spot.

The figures get the fact, its date, how good the source is, and a note if it's disputed. They don't get the link.

**With a document, the Researcher is switched off,** before the debate and during it. A search could carry your document outside. What it would have looked for is recorded.

## 3. The score picks the route

The Host marks the question from 0 to 2 on five things. If there's a document, it reads that first, and scores what judging this one takes:

- **Value conflict:** do people who disagree want different things?
- **Interpretive ambiguity:** do the key words mean different things to different people?
- **Cross-domain interaction:** does the answer depend on how several fields affect each other?
- **Challenge value:** would an argument test the answer, or only decorate it?
- **Consequence:** what rides on it?

Code adds them up. A question with several parts is scored part by part, and the hardest part decides. **0 to 4, and the four answer alone. 5 to 10, and they debate.** Nobody can overrule it, the Host included. If it routes a question badly, that's evidence the scoring needs work, and it stays visible.

## 4. The Host picks four

Code searches every figure's books for the question and shows the Host the opening of the three best passages from each. The Host then assesses every figure, one by one, on whether the question falls in their field, whether it suits them, and whether their books have anything to say about it. It picks four, with the document in front of it if there is one. Then it picks a second four from those left over.

You see both, and the restated question. You can correct the question once, and the Host starts again. You can ask either four, usually: the second is missing if the Host got it wrong, and after you correct the question it's the first four again. You can't name a figure, because how well the Host chooses is one of the things being studied, and it's judged on its first four.

## 5. A figure takes its turn

A figure can't open its own books. It asks, and code answers:

```mermaid
sequenceDiagram
    participant F as Figure (model)
    participant C as Code
    participant B as Its own books
    F->>C: search "duty to family"
    C->>B: by word, and by meaning
    B-->>C: two lists
    C-->>F: the best 8, 200 characters of each
    F->>C: open this passage
    C-->>F: the full text
    F->>C: my answer, citing it
    C->>C: was every passage cited really opened?
```

- **Four searches and eight passages a turn.** A fifth search gets a refusal, not a crash.
- **Every search runs two ways.** One finds the same words, the other finds the same meaning in different words. Code merges the two lists by position, so neither can shout the other down.
- **The figure sees no scores.** It has to choose what to read by reading.
- **It can only reach its own shelf.** Each figure has a separate index, so there's no filter to get wrong.

If it meets something modern it can ask the **Oracle**, up to three times a turn. The Oracle explains what the thing is, in terms someone of that era could follow, and gives no opinion. It's told the era and never the name. Code strips out the figures' names, and refuses anything that's a question or longer than six words. Nothing yet checks where the figure met the idea, which is [a known gap](FINDING_LEAKS.md).

If its books don't settle the matter, a figure can say so. That counts as an answer.

With a document, a figure also gives up to five points about it. Each names a place, and the passages behind it, if any.

## 6. Alone, or in a debate

**Alone:** each of the four takes one turn and never learns who else was asked.

**In a debate,** round one is the same: blind. That gives every debate a starting point to be compared with. From round two, each figure sees everything said so far, and the order shifts by one so nobody always goes first.

| | First | Second | Third | Last |
|---|---|---|---|---|
| Round 1 | A | B | C | D |
| Round 2 | B | C | D | A |
| Round 3 | C | D | A | B |

In round one the four prepare at the same time and whoever is ready first speaks first, so the table's first row is the seating, not the speaking order.

A figure may agree, disagree, build on a point, ask one question or raise a challenge, and it has to quote the exact words it's answering. Each turn it must say whether its position changed. In the default, collegiate debate nobody is told to disagree, and when they all agree, that's a finding, and the report says so. If you choose an adversarial debate, figures are asked from round 2 on to contest what their own books give grounds to contest, and to concede when another's passage beats theirs. The Editor and the Detective aren't told which you chose.

**The debate ends after three rounds,** or sooner if everyone says nothing has changed and nobody has brought anything new, or if for two rounds running nobody's books settle it. It can't end early while somebody is owed a reply. A figure that has failed never counts as agreeing.

After each round but the last, the Host checks whether the argument has come to hang on a present-day fact nobody has. If so, it can send the Researcher out, once in a debate.

## 7. The Editor writes the answer

The Editor gets the whole debate, with every passage anyone cited. It audits first, figure by figure: did they answer, and do their passages support them? Then it writes, in its own voice, saying who said what. You choose the length: a paragraph, three, or a short essay. With a document it's always one paragraph, and the figures' points follow it as recommendations.

It isn't a fifth voice. It can't search, can't add an argument nobody made, and can't say a figure changed its mind unless the figure said so. It must always say what would change the answer, and it never gives a percentage.

## 8. The Detective goes last

The Detective reads everything and changes nothing. It's separate from the Editor for an obvious reason: whoever wrote the answer is the wrong one to certify it clean. [Finding leaks](FINDING_LEAKS.md) explains how it works and what it misses.

## When something breaks

| What fails | What happens |
|---|---|
| A busy server | Tried again up to three times, and every retry is recorded |
| A dropped or timed-out connection | Tried again once |
| One figure | The run goes on, marked as incomplete, and the Editor says who's missing |
| Two figures | The run stops, with no answer |
| The Host, the Editor, or the research before the debate | The run stops |
| Research during the debate | The debate goes on without the new fact |
| The Oracle | The figure carries on without the explanation, and the gap is recorded |
| The Detective's reading | The answer stands, without it. The word check and the report still run |
| Spending reaches 50 cents | The run stops |
| One picture can't be described | The others are, and you're told which wasn't |
| You close the page, or leave a question unanswered for 15 minutes | The run is abandoned |

**A poor answer is never retried.** Asking again until it looks right would hide exactly what this is meant to show.

## Nothing carries over

Every run starts from nothing. No run can see another, and nothing learned in one changes the next. That's what makes two runs comparable: if they differ, it's because something in them did.

## Which models

Every part of a run starts on the cheapest model, with more or less thinking time depending on the job. It moves to a stronger one only when a test on the same input shows it earns it.

One has. When a figure answered a colleague who'd made a planted mistake, the cheap model, as it was set up, never objected, and with other wording or more thinking time it managed 10 turns of 16. The next one up objected in 14. So rounds two and three use that one, and they're most of what a debate costs.

Two more work beside a run and never in one: the one that describes a document's pictures, and the Writer, which asks you for the facts it lacks and then drafts new wording. Both use the cheapest.

## What leaves your machine

The books, the indexes and all the searching stay on your machine. What goes to the model is the question, the instructions, the openings of a few passages from every figure for the Host to choose by, and whatever a figure asked to see: the first 200 characters of each search result, and the passages it opened. Research questions also go to a web search service, and the pages it returns go to the Researcher.

If you ask about a document, the whole of its text goes to the model as well, and nothing goes to a search. Its pictures go only if you press for them to be read. [What is sent, and when](GIVE_IT_A_DOCUMENT.md#what-leaves-your-machine-and-when).
