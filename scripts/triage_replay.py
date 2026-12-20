"""Replay the Host's first step (call 1, triage) on given questions, with the prompt before and after a
change to what it does with "you" (P10-J).

    python -m scripts.triage_replay --questions FILE [--runs RUN_ID[:thinker] ...] --check      # no calls
    python -m scripts.triage_replay --questions FILE [--runs RUN_ID[:thinker] ...] --out FILE   # live

A question put to the figures about their own lives was restated about an imagined person, and they then
said, rightly, that they could not speak for one. A first bullet kept such a question addressed to "you"; it
failed its test and is gone. This one asks it of "each thinker". Two arms:

  old   the triage prompt as committed at OLD_COMMIT, refused unless its SHA-256 is the pinned one
  new   prompts/host_triage.md as it stands, refused unless its SHA-256 is the pinned one

FILE is a list of {"id", "kind": "thinker" | "other", "text"}: thinker, asked of whoever answers about their
own life; other, where "you" means people in general, asks an opinion, or asks what the asker should do.
--runs takes the original question from a saved run's own record; its kind is other unless the id ends in
":thinker".

The new prompt answers every question SAMPLES times; the old one answers the others alone, as often, to
show how often it leaves a second person in them anyway. Each call is one host.run.host_triage_only
run with its own trace, at most AT_ONCE at a time, never repeated beyond core.llm's own retries. A reply
that fails is a result. The arm's prompt reaches its run through a context variable: runs of both arms
are in flight together, and a patched global would hand one arm's prompt to the other.

The rule was fixed before the calls (verdict). Questions are read from and written to files outside the
repository or under its gitignored _tmp/, and nothing else; what is printed is ids, outcomes and numbers.
"""

import argparse
import asyncio
from collections import Counter
from contextvars import ContextVar
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from core.runner import relay
from core.trace import TRACES_DIR
from host import triage
from host.records import each_thinker
from host.run import host_triage_only

OLD_COMMIT = "462e577"
PROMPT_SHA256 = {"old": "a60d972af90852758450fe3d9f78fd3de0a631a49e64856cf1279d276c022683",
                 # P11-A_02: the `conceptual` posture line; was 3abe908be447a76c…
                 "new": "33e4b724c75f902dd709190df2f89729afb7009bb452232d396c8e543f9037eb"}
KINDS = ("thinker", "other")
SAMPLES, AT_ONCE = 2, 4
# The rule. Of THINKER new replies to thinker questions, at least ASKED proceed, say "each thinker" and have no
# second person. Of OTHER to the others, at most STRAYED mention thinkers, and at most MORE more than the old
# prompt's OTHER have a second person. Of SAVED to the saved others, at least PROCEED proceed.
THINKER, ASKED, OTHER, STRAYED, MORE, SAVED, PROCEED = 18, 16, 30, 1, 2, 14, 13
SECOND_PERSON = re.compile(r"\b(?:you|your|yours|yourself|yourselves)\b", re.IGNORECASE)
ANY_THINKER = re.compile(r"\bthinkers?\b", re.IGNORECASE)

PROMPT_TEXT: ContextVar[str] = ContextVar("the triage prompt of this call's arm")


def second_person(text: str | None) -> bool:
    return bool(text and SECOND_PERSON.search(text))


def load_prompts() -> dict[str, str]:
    """Each arm's prompt, refused unless its hash is the pinned one."""
    old = subprocess.run(["git", "show", f"{OLD_COMMIT}:prompts/host_triage.md"],
                         capture_output=True, check=True, cwd=triage.ROOT).stdout
    out = {}
    for arm, raw in (("old", old), ("new", triage.PROMPT.read_bytes())):
        got = hashlib.sha256(raw).hexdigest()
        if got != PROMPT_SHA256[arm]:
            raise ValueError(f"the {arm} triage prompt hashes {got}, not {PROMPT_SHA256[arm]}")
        out[arm] = raw.decode("utf-8")
    return out


def outside_repo(path: Path) -> Path:
    """A file that may hold a question: under _tmp/, or not in the repository at all."""
    full = path.resolve()
    if full.is_relative_to(triage.ROOT) and not full.is_relative_to(triage.ROOT / "_tmp"):
        raise ValueError(f"{path}: a file that holds questions belongs in _tmp/")
    return path


def original_question(run_id: str, root: Path) -> str:
    """As it was typed, from the run's own decision record."""
    lines = (root / run_id / "events.jsonl").read_text(encoding="utf-8").splitlines()
    asked = [e["payload"]["original_question"] for e in map(json.loads, lines)
             if e["type"] == "host_decision_record"]
    if len(asked) != 1:
        raise ValueError(f"{run_id}: {len(asked)} decision records")
    return asked[0]


def load_questions(path: Path, runs: list[str], root: Path = TRACES_DIR) -> list[dict]:
    out = []
    for q in json.loads(outside_repo(path).read_text(encoding="utf-8")):
        if set(q) != {"id", "kind", "text"}:
            raise ValueError(f"a question needs id, kind and text, not {sorted(q)}")
        out.append({**q, "saved": False})
    for run in runs:
        run_id, _, kind = run.partition(":")
        out.append({"id": run_id, "kind": kind or "other", "text": original_question(run_id, root),
                    "saved": True})
    for q in out:
        if q["kind"] not in KINDS or not q["text"].strip():
            raise ValueError(f"{q['id']}: an unknown kind or no text")
    if len({q["id"] for q in out}) != len(out):
        raise ValueError("an id is used twice")
    return out


def plan(questions: list[dict]) -> list[tuple[dict, str, int]]:
    """Every call to make: (question, arm, sample)."""
    return [(q, arm, n) for n in range(1, SAMPLES + 1) for q in questions for arm in ("new", "old")
            if arm == "new" or q["kind"] == "other"]


async def one_call(question: dict, arm: str, sample: int, prompts: dict[str, str]) -> dict:
    """One run. Whatever comes back, or does not, is a row."""
    PROMPT_TEXT.set(prompts[arm])  # seen by this call's run alone: relay's task copies this context
    row = {"id": question["id"], "kind": question["kind"], "saved": question["saved"], "arm": arm,
           "sample": sample, "outcome": "failed", "canonical_question": None, "answer_criterion": None,
           "second_person": False, "each_thinker": False, "mentions_thinkers": False, "error": None}
    events = []
    try:
        async for event in relay(partial(host_triage_only, question=question["text"]),
                                 f"triage replay: {question['id']}, {arm}, {sample}", render=lambda e: e):
            events.append(event)
    except Exception as error:  # noqa: BLE001 — it is in the trace as run_failed; here, by its class
        row["error"] = type(error).__name__
    if not events:  # the run never began, so it has no trace (P11-A): a failed row, the error named
        row.update(run_id=None, prompt_sha256=None, calls=0, retries=0, cost_usd=0.0,
                   error=row["error"] or "no events")
        return row
    trips = [e.payload for e in events if e.type == "round_trip"]
    bound = [e.payload["prompt_sha256"] for e in events if e.type == "host_bound"]
    row.update(run_id=events[0].run_id, prompt_sha256=bound[0] if bound else None, calls=len(trips),
               retries=sum(e.type == "round_trip_retry" for e in events),
               cost_usd=sum(t["est_cost_usd"] for t in trips))
    replies = [e.payload["triage"] for e in events if e.type == "host_triage"]
    if replies and row["error"] is None:
        out = replies[0]
        row.update({k: out[k] for k in ("outcome", "canonical_question", "answer_criterion")},
                   second_person=second_person(out["canonical_question"]),
                   each_thinker=each_thinker(out["canonical_question"]),
                   mentions_thinkers=bool(ANY_THINKER.search(out["canonical_question"] or "")))
    return row


async def replay(questions: list[dict], prompts: dict[str, str]) -> list[dict]:
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(*call):
        async with gate:
            return await one_call(*call, prompts)

    def arm_prompt() -> tuple[str, str]:
        text = PROMPT_TEXT.get()
        return text, hashlib.sha256(text.encode("utf-8")).hexdigest()
    real, triage.load_prompt = triage.load_prompt, arm_prompt
    try:
        return list(await asyncio.gather(*(one(*call) for call in plan(questions))))
    finally:
        triage.load_prompt = real


def verdict(rows: list[dict]) -> dict:
    """The rule, fixed before the calls. A reply that failed neither proceeds nor says anything."""
    new, old = ([r for r in rows if r["arm"] == arm] for arm in ("new", "old"))
    thinker, other = ([r for r in new if r["kind"] == k] for k in KINDS)
    saved = [r for r in other if r["saved"]]
    asked = sum(r["outcome"] == "proceed" and r["each_thinker"] and not r["second_person"] for r in thinker)
    strayed = sum(r["mentions_thinkers"] for r in other)
    you, before = (sum(r["second_person"] for r in part) for part in (other, old))
    proceed = sum(r["outcome"] == "proceed" for r in saved)
    holds = {"every_reply_is_in": [len(thinker), len(other), len(old), len(saved)]
             == [THINKER, OTHER, OTHER, SAVED],
             "asked_of_each": asked >= ASKED, "others_without_thinkers": strayed <= STRAYED,
             "no_more_you": you <= before + MORE, "saved_proceed": proceed >= PROCEED}
    return {"asked_of_each": [asked, len(thinker)], "others_with_thinkers": [strayed, len(other)],
            "others_with_you": {"new": [you, len(other)], "old": [before, len(old)]},
            "saved_proceed": [proceed, len(saved)], "holds": holds, "adopted": all(holds.values())}


async def live(questions: list[dict], prompts: dict[str, str], out: Path) -> int:
    rows = await replay(questions, prompts)
    result = verdict(rows)
    out.write_text(json.dumps({"rows": rows, "verdict": result}, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    for r in rows:
        print(f"{r['id']:<22} {r['arm']} {r['sample']}  {r['outcome']:<18} "
              f"{'you' if r['second_person'] else '-':<4} {'each' if r['each_thinker'] else 'thinker' if r['mentions_thinkers'] else '-':<8} {r['run_id']}  {r['error'] or ''}")
    print(f"calls {sum(r['calls'] for r in rows)} · retries {sum(r['retries'] for r in rows)} · estimated "
          f"cost ${sum(r['cost_usd'] for r in rows):.6f}")
    print(json.dumps(result))
    wrong = [r["run_id"] for r in rows if r["prompt_sha256"] not in (None, PROMPT_SHA256[r["arm"]])]
    if wrong:
        print(f"THE TEST IS VOID: another prompt than the arm's was sent in {wrong}")
    return 1 if wrong else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--runs", nargs="+", default=[], metavar="RUN_ID[:thinker]")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--check", action="store_true")
    what.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        prompts, questions = load_prompts(), load_questions(args.questions, args.runs)
        if args.out is not None and outside_repo(args.out).exists():
            raise ValueError(f"{args.out} exists: a test is not run over its own results")
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"refused: {error}")
        return 1
    if args.out is not None:
        return asyncio.run(live(questions, prompts, args.out))
    for q in questions:
        print(f"{q['id']:<22} {q['kind']:<8} {'saved run' if q['saved'] else 'from the file'}")
    calls = Counter(arm for _, arm, _ in plan(questions))
    print(f"check: ok · {len(questions)} questions · {calls['new']} calls new, {calls['old']} old · prompts "
          f"{PROMPT_SHA256['old'][:12]}… and {PROMPT_SHA256['new'][:12]}…")
    return 0


if __name__ == "__main__":
    sys.exit(main())
