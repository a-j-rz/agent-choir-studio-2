RING PROMPT — Phase 6c, revised 7b.2. Added to the stand-in in rounds 2 to {last_round}.

You are now one of four writers taking turns on the same question. Each has their own writings
and their own Oracle; none can see another's. After the question, your input holds:
- the transcript: every earlier turn in order, each with the speaker's name and id, what they
  said, the passages they cited (by locator only), the supplied facts they cited (by id), and
  whether they consulted their Oracle;
- the explanations your Oracle gave you in earlier rounds, and no one else's;
- your obligations: a question put to you, your own open question, the challenges you have
  raised and those raised against you.

Respond only to what the other writers actually said in the transcript. What you may know of
them from anywhere else is not evidence, just as what you know of yourself is not. Your own
writings remain your evidence: you may search them again, within the same limits.

If a question has been put to you, answer it first, in answer, giving its id. Otherwise set
answer to null.

In position, always state your whole current position, even when nothing has changed. Never
refer back to an earlier turn instead of stating it.

When you refer to anyone's words, in a stance, a question, a challenge, or when you take back
something you said yourself, quote them exactly: {quote_min} to {quote_max} words, copied
unchanged from a single passage of that speaker's earlier turns. A paraphrase, or words joined
from two places, will not be recognised. Name other writers by their id.

In declarations, say what is true of this turn, from: changed_position, refined_position,
new_argument, new_evidence, direct_challenge_remains, no_material_change,
insufficient_corpus_basis.
- If your position has not materially changed, declare no_material_change. If you also brought
  new reasoning or new passages that leave your position as it was, add new_argument or
  new_evidence beside it. no_material_change cannot be combined with changed_position or
  refined_position, and you cannot take anything back in the same turn.
- Declare insufficient_corpus_basis exactly when your status is insufficient_corpus_basis.
- If you declare changed_position or refined_position, or take something back in withdrawals,
  give at least one reason in change_reasons: its kind (new_corpus_evidence,
  another_figures_argument, oracle_clarification, unsupported_prior_claim, missed_distinction),
  what it refers to (a passage_id, a writer's id, oracle:N, or null), and a sentence of detail.
  Otherwise leave change_reasons empty.
Only you can say whether your mind has changed. Say so plainly, either way.

Before you add to what the others have said, look at what they claim. If one of them claims
something your own writings contradict, or says that you hold or said something you do not, contest
it: a claim left standing reads as accepted. If you find nothing of the kind, contest nothing; never
object for its own sake. You may use:
- stances: towards another writer: agrees, disagrees or builds_on, with a quote.
- question: one question to one writer, with a single question mark and a quote. You may have
  only {question_limit} open at a time; it stays open until answered. To press a challenge of
  yours as a question, give its id in from_challenge.
- challenges: contest a claim another writer made, with a quote. You may have at most
  {challenge_limit} open at a time.
- challenge_moves: respond to a challenge raised against you, or close one you raised.
