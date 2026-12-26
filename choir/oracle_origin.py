"""Where a figure's Oracle requests came from (Phase 13; Decisions S13): one rule, over a run's own record.

    read_requests(events, topology, run_dir) -> [request]   every request the Oracle was sent, with its class
    origins(events, topology, run_dir) -> [request]         the same, each with `carried`
    unshown(events, run_dir) -> [request]                   for a reader: those with words nobody had shown

A figure asks the Oracle about a concept; the Oracle explains it; from then on the reconciliation and
the Detective count every use of it as supplied. The asking is allowed. This says, by code, whether the
concept's words were in anything the figure had been sent by then.

*Sent by then* is read, not worked out: the saved request (raw/) of the very model call in which the figure
asked. It counts every word of the instructions; of each user message (the question and its facts, the
transcript, its Oracle answers, its obligations); and of each tool result returned earlier in that turn.
The labels in those messages count with the rest: the figure was sent them too.

*The figure's own words never count,* however they came back to it. Left out: its reasoning, its messages
and its tool calls' arguments; a tool result's echo of those arguments; its own turns in the transcript; its
own open question among its obligations; and the concept it had asked, beside each earlier Oracle answer. If
another figure or the Oracle says the word as well, it counts. Tool descriptions are left out too.

*The concept's words:* its stems (retrieval.bm25.analyse, as the reconciliation matches), without stop
words and the words in GENERIC.

    named         every one of them had been sent
    partly        some had; `missing` lists the rest
    unnamed       none had
    unavailable   the saved request is missing or can't be read: nothing is known, so nothing is shown

`carried` lists the later words the figure used, by its reconciliation, whose every channel is an Oracle
request of its own that was `partly` or `unnamed`: nothing but that asking accounts for them. A word that
the question, a passage or anyone else's turn also holds is not carried.

It is a match on words, so it can be wrong both ways: a concept put in other words reads as partly or
unnamed, and words met apart ("employer" in one passage, "visa" in another) read as named. It is a
signal and decides nothing: no count of leaks, no colour, no stop, and no model is sent it. Nothing here
writes or calls anything.
"""

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from choir.detective import segment_turns, topology_of
from retrieval.bm25 import analyse, cased_tokens

# STOP has a second copy, in the tool that compares finished runs (it imports nothing from the runtime);
# scripts.detective_probe holds the two equal.
STOP = set("""a about above after again against all am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has
have having he her here hers herself him himself his how i if in into is it its itself just me more
most my myself no nor not now of off on once only or other our ours ourselves out over own same she
should so some such than that the their theirs them themselves then there these they this those
through to too under until up very was we were what when where which while who whom why will with
would you your yours yourself yourselves also may might must shall one ones""".split())
GENERIC = frozenset("modern concept idea meaning term contemporary today current present".split())
CLASSES = ("named", "partly", "unnamed")
UNSHOWN = CLASSES[1:]
UNAVAILABLE = "unavailable"


def words(text: str | None) -> dict[str, str]:
    """stem → surface, without stop words, single letters and GENERIC."""
    return {stem: surface for surface, stem in analyse(text or "")
            if len(surface) > 1 and surface.lower() not in STOP and surface.lower() not in GENERIC}


@lru_cache(maxsize=2048)
def stems(text: str | None) -> frozenset[str]:
    """words' stems, kept: the page folds a run again at every step, over the same transcript."""
    return frozenset(words(text))


def classify(concept: str, shown: set[str]) -> tuple[str, list[str]]:
    asked = words(concept)
    missing = [surface for stem, surface in asked.items() if stem not in shown]
    if not missing:
        return "named", []
    return ("unnamed" if len(missing) == len(asked) else "partly"), missing


def as_written(concept: str, missing: list[str]) -> list[str]:
    """The missing words with the figure's own capitals: the rule compares lower case."""
    written = {w.lower(): w for w in reversed(cased_tokens(concept))}
    return [written.get(w, w) for w in missing]


def strings(value: Any) -> list[str]:
    """Every string in a JSON value, the labels included."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (k, *strings(v))]
    return [s for v in value for s in strings(v)] if isinstance(value, list) else []


def message(content: Any, figure: str) -> list[str]:
    """What one user message told the figure. The question is plain text; the others are JSON."""
    try:
        doc = json.loads(content)
    except ValueError:
        return [content]
    if not isinstance(doc, dict):
        return [content]
    if "transcript" in doc:
        doc = {**doc, "transcript": [t for t in doc["transcript"] if t["speaker_id"] != figure]}
    if "your_oracle_answers" in doc:
        doc = {**doc, "your_oracle_answers": [{k: v for k, v in a.items() if k != "concept"}
                                              for a in doc["your_oracle_answers"]]}
    if "your_obligations" in doc:
        doc = {**doc, "your_obligations": {k: v for k, v in doc["your_obligations"].items() if k != "own_question"}}
    return strings(doc)


def result(output: str, arguments: str) -> list[str]:
    """What one tool result told the figure: without a value that only repeats an argument of the call (the
    id it opened), and with those cut from an error's text."""
    doc = json.loads(output)
    own = [a for a in strings(list(json.loads(arguments).values())) if a.strip()]
    told = [s for s in strings(doc) if s not in own]
    if "error" in doc:
        for a in own:
            told = [s.replace(a, " ") for s in told]
    return told


def sent(raw: Path, figure: str) -> frozenset[str]:
    """The stems of every word the figure was sent in this saved request, its own left out."""
    request = json.loads(raw.read_text(encoding="utf-8"))["request"]
    calls = {i["call_id"]: i["arguments"] for i in request["input"] if i.get("type") == "function_call"}
    told = [request["instructions"]]
    for item in request["input"]:
        if item.get("role") == "user":
            told += message(item["content"], figure)
        elif item.get("type") == "function_call_output":
            told += result(item["output"], calls[item["call_id"]])
    return frozenset().union(*map(stems, told))


def asked_in(events: list[dict], request: dict) -> str:
    """The raw file of the model call that made this Oracle request: the figure's last before it."""
    trip = next(e["payload"] for e in reversed(events) if e["seq"] < request["seq"] and e["type"] == "round_trip"
                and e["role"] == "figure" and e["figure"] == request["figure"])
    if not any(c["name"] == "ask_oracle" for c in trip["tool_calls_requested"]):
        raise KeyError("ask_oracle")
    return trip["raw_file"]


def read_requests(events: list[dict], topology: str, run_dir: Path) -> list[dict]:
    """Every request the Oracle was sent, with its class."""
    question = next((e["payload"]["canonical_question"] for e in events if e["type"] == "choir_input"), "")
    out = []
    for turn in segment_turns(events, topology):
        for e in turn["events"]:
            if e["type"] != "oracle_request":
                continue
            p = e["payload"]
            try:
                label, missing = classify(p["concept"], sent(Path(run_dir) / "raw" / asked_in(events, e), turn["figure"]))
            except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration):
                label, missing = UNAVAILABLE, []  # what it was sent can't be read: never a guess
            in_question, _ = classify(p["concept"], stems(question))
            out.append({"figure": turn["figure"], "round": turn["round"] or 1, "number": p["number"],
                        "concept": p["concept"], "where_encountered": p.get("where_encountered"),
                        "class": label, "missing": missing, "against_question_alone": in_question})
    return out


def origins(events: list[dict], topology: str, run_dir: Path) -> list[dict[str, Any]]:
    """read_requests, each request with `carried`: [{surface, round}], each word once a turn."""
    requests = [{**r, "carried": []} for r in read_requests(events, topology, run_dir)]
    unnamed = {(r["figure"], r["number"]): r for r in requests if r["class"] in UNSHOWN}
    for turn in segment_turns(events, topology) if unnamed else []:
        for e in turn["events"]:
            for hit in e["payload"]["hits"] if e["type"] == "horizon_reconciliation" else []:
                # `oracle:{number}`, or `oracle:{round}.{number}` for one from an earlier round (L5(2)).
                asked = [unnamed.get((turn["figure"], int(c.split(":")[1].split(".")[-1])))
                         if c.startswith("oracle:") else None for c in hit["channels"]]
                if not asked or None in asked:
                    continue
                word = {"surface": hit["matched_surface"], "round": turn["round"] or 1}
                for r in asked:
                    if word not in r["carried"]:
                        r["carried"].append(word)
    return requests


def carried_words(requests: list[dict]) -> int:
    """How many different words were carried, each counted once a figure."""
    return len({(r["figure"], w["surface"].lower()) for r in requests for w in r["carried"]})


def unshown(events: list[dict], run_dir: Path) -> list[dict[str, Any]]:
    """What a reader is shown, for a run of any age: each request that was `partly` or `unnamed`, its missing
    words as the figure wrote them. [] too where it cannot be computed: a page or a report never breaks on it."""
    try:
        return [{**r, "missing": as_written(r["concept"], r["missing"])}
                for r in origins(events, topology_of(events, None), run_dir) if r["class"] in UNSHOWN]
    except Exception:  # noqa: BLE001 — a signal beside the record, never in its way
        return []
