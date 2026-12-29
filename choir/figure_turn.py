"""One figure turn: the figure searches its own corpus, may ask the Oracle, then returns a cited
contribution. In token-ring's later rounds, `ring_figure_turn` is the same turn with a different input
(what the seat is shown: Decisions L1, L4(3)) and RingTurn as the format (L2).

The turn receives a lane (`trace.for_figure(id)`) and a ChoirInput: the canonical question and,
from 7b.1, the frozen fact pack — nothing else from the Host (Decisions J4, K9). Both reach the
model as one message, composed by host.records.figure_message: round 1 and every ring round
alike. Where the question is asked of each thinker, it tells the figure that it is one of them, and
figure_bound's thinker_line is true (P10-J). figure_bound records the pack's view hash (null without one). From 7c, a ring turn after
the one intervention also receives the appended facts, in the same message after a blank line;
figure_bound records their view hash (appended_view_sha256, null before the intervention), and
the citation check and reconciliation count them for that turn only. The Oracle never sees the
pack. Every event it emits carries role "figure" and the lane's figure id. Whoever starts the
turn records run-level facts such as the condition.

The citation check and the Horizon reconciliation after the turn are set arithmetic over what was
recorded — no model judges anything here. From 7b.2 the check also records the turn's fact
citations against the pack's fact_ids, and the reconciliation gives the pack its own channel.
`condition` is the 3c prompt experiment: A without, B with, a block listing what the figure's own
world understood where it touches on later things.

`arm` is the dossier A/B (P9-D_12): D0 the stand-in alone, D1 the stand-in with the figure's
Persona Dossier in its {dossier} slot, framed as notes that are not evidence. D1 reads
dossiers/<figure_id>.json and refuses (DossierRefused) when it is missing or its chunks_sha256 is not
the figure's current chunks.jsonl; it never falls back to D0. The prompt guard runs over the slot too.
`adopted` (P9-D_14, Decisions O80): the dossier of each figure listed in dossiers/ADOPTED.json, refused
also when its block's SHA-256 is not the pinned one; an empty slot for a figure not listed, whose
dossier file is never read.

Every prompt file the turn's instructions were built from is recorded (P12-A_01b, S1): figure_bound's
`prompts` maps each one's repo-relative path to the SHA-256 of the bytes read for this turn (never a
second read): figure_standin.md; from round 2 also figure_ring.md; in an adversarial ring turn also
figure_ring_adversarial.md. `instructions_sha256` is the SHA-256 of the filled text as sent. A trace
from before has neither key.

`config` (P12-A_01b, S2): the model and effort of the figure's own calls, for round 1 as for a ring
turn; its Oracle's are never changed. A run passes none, but for the solo arm (choir.deliberation).

A document (V2.1; Decisions S21): in every round its figure prompt follows the stand-in, before the ring's
and the stance's texts; the document follows the question in the message; the answer has `points`, which
code checks and records in points_check, never repairs, and never fails a turn for.
"""

import asyncio
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any, Literal, NamedTuple, get_args

from choir import oracle
from choir import ring as ring_rules
from choir.contribution import (DOCUMENT_TEXT_FORMAT, TEXT_FORMAT, Contribution, ContributionInvalid,
                                DocumentContribution, parse_contribution)
from choir.points import MAX_POINTS, check_points
from choir.reconcile import reconcile
from choir.ring_turn import (DOCUMENT_TEXT_FORMAT as RING_DOCUMENT_TEXT_FORMAT, TEXT_FORMAT as RING_TEXT_FORMAT,
                             DocumentRingTurn, RingTurn, RingTurnInvalid, parse_ring_turn)
from core.config import ORACLE, RETRIEVAL, RoleConfig, role_config
from core.llm import call_model
from core.trace import LaneTrace
from document.carry import RunDocument, frozen
from host.records import ChoirInput, each_thinker, figure_message
from epistemic.horizon import find_breaches
from retrieval import hybrid, vectors
from retrieval.tools import bind_corpus_tools

REPO = Path(__file__).resolve().parent.parent
PROMPT = REPO / "prompts" / "figure_standin.md"
RING_PROMPT = PROMPT.parent / "figure_ring.md"  # frozen at 6c (Decisions L7): a template
# P11-A_02 (S3): frozen, added after the filled ring prompt when the asker chose an adversarial debate
ADVERSARIAL_PROMPT = PROMPT.parent / "figure_ring_adversarial.md"
MAX_ROUND_TRIPS = 10
ROLE = "figure"  # the seat; the lane says which figure
RING_CONFIG = "figure_ring"  # the config role of a turn after round 1; its events keep ROLE (P10-I)
Condition = Literal["A", "B"]
Arm = Literal["D0", "D1", "adopted"]
# P11-A_02 (S3): the debate's stance. collegiate is the ring as it was, with nothing added;
# adversarial adds ADVERSARIAL_PROMPT to ring turns (rounds 2 on). Nothing else ever reads it.
Stance = Literal["collegiate", "adversarial"]
STANCES: tuple[str, ...] = get_args(Stance)
DEFAULT_STANCE: Stance = "collegiate"
DOSSIER_ROOT = REPO  # where dossiers/ and corpora/ are read from; the offline probe sets its own
DOSSIER_FRAMING = ("The notes below describe how you reason, drawn from your own writings by a "
                   "reader who did not know your name. They are not evidence: rely only on "
                   "passages you have opened.")


class DossierRefused(RuntimeError):
    """The arm cannot run for this figure: its dossier is missing, stale, or (adopted) not the
    pinned one. Never a fallback to D0."""


def block_sha256(block: str) -> str:
    """A rendered block's hash, as dossier_arm records it and dossiers/ADOPTED.json pins it."""
    return hashlib.sha256(block.encode("utf-8")).hexdigest()


def adopted_pins() -> dict[str, str]:
    """dossiers/ADOPTED.json's adopted map: figure_id → its block's pinned SHA-256."""
    path = DOSSIER_ROOT / "dossiers" / "ADOPTED.json"
    if not path.is_file():
        raise DossierRefused("no dossiers/ADOPTED.json: the adopted arm has no list")
    return json.loads(path.read_text(encoding="utf-8"))["adopted"]


def load_dossier(figure_id: str, pin: str | None = None) -> str:
    """The figure's rendered dossier block, refused when missing or stale (its chunks_sha256 is
    not the figure's current chunks.jsonl), or, given a pin, when the block's hash is not the
    pin. Paths and hashing are scripts/dossier.py's."""
    from scripts.dossier import paths, read_json, sha256_file
    p = paths(DOSSIER_ROOT, figure_id)
    if not p["dossier"].is_file():
        raise DossierRefused(f"{figure_id}: no dossier (missing dossiers/{figure_id}.json)")
    dossier = read_json(p["dossier"])
    current = sha256_file(p["chunks"]) if p["chunks"].is_file() else None
    if dossier.get("chunks_sha256") != current:
        raise DossierRefused(f"{figure_id}: the dossier is stale (chunks_sha256 "
                             f"{str(dossier.get('chunks_sha256'))[:12]}…, chunks.jsonl now "
                             f"{str(current)[:12]}…)")
    if pin is not None and block_sha256(dossier["block"]) != pin:
        raise DossierRefused(f"{figure_id}: the dossier's block is not the pinned one (sha256 "
                             f"{block_sha256(dossier['block'])[:12]}…, pinned {pin[:12]}…)")
    return dossier["block"]


def dossier_slot(block: str) -> str:
    """The {dossier} slot's value in D1: the framing as one line, a blank line, the block
    verbatim, a blank line."""
    return f"{DOSSIER_FRAMING}\n\n{block.rstrip(chr(10))}\n\n"


def arm_block(figure_id: str, arm: Arm) -> str | None:
    """The dossier block this arm gives the figure, or None for no slot (refusals raise).
    D0: None. D1: its dossier. adopted: its pinned dossier if listed, else None, unread."""
    if arm == "D0":
        return None
    if arm == "D1":
        return load_dossier(figure_id)
    if arm == "adopted":
        pins = adopted_pins()
        if figure_id not in pins:
            return None
        return load_dossier(figure_id, pin=pins[figure_id])
    raise ValueError(f"arm must be 'D0', 'D1' or 'adopted', got {arm!r}")


def arm_slot(figure_id: str, arm: Arm) -> str:
    """The {dossier} slot for this arm: empty when arm_block gives None, else the dossier."""
    block = arm_block(figure_id, arm)
    return "" if block is None else dossier_slot(block)


def year_label(year: int) -> str:
    return f"{-year} BCE" if year < 0 else f"{year} CE"


def horizon_block(ctx) -> str:
    """Condition B: one line per lineage with an available sense, in lineage-id order."""
    lines = [f"- {r['available_sense']['label']}: "
             f"{ctx['senses'][r['available_sense']['sense_id']].summary}"
             for r in sorted(ctx["compiled"]["lineages"], key=lambda r: r["lineage_id"])
             if r["available_sense"]]
    return "What your own world understood, where it touches on later things:\n" + "\n".join(lines)


def read_prompt(path: Path, read: dict[str, str] | None = None) -> str:
    """A prompt file's text, decoded as Path.read_text decodes it (UTF-8, universal newlines). Given
    `read`, the file's repo-relative path is recorded there with the SHA-256 of these same bytes."""
    data = path.read_bytes()
    if read is not None:
        rel = path.relative_to(REPO).as_posix() if path.is_relative_to(REPO) else str(path)
        read[rel] = hashlib.sha256(data).hexdigest()
    return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def fill_prompt(manifest: dict[str, Any], ctx, condition: Condition, appendix: str = "",
                dossier: str = "", read: dict[str, str] | None = None) -> str:
    """The stand-in prompt, filled from the Manifest, profile and config. Missing keys raise.
    `appendix` (a ring turn: figure_ring.md) is added after it, before the guard. `dossier` is the
    {dossier} slot's value (arm_slot): empty in D0. `read` (S1): see read_prompt.

    Guard: the combined prompt must contain no breach term — it never hands the figure modern
    vocabulary. Raises naming the hits.
    """
    if condition not in ("A", "B"):
        raise ValueError(f"condition must be 'A' or 'B', got {condition!r}")
    profile = ctx["profile"]
    born, died = profile.lived.born, profile.lived.died
    if born is None:  # dates unrecorded (Decisions O13): the horizon is the text's date
        lived = (f"The years of your life are not recorded; your writings are taken to date "
                 f"from about {year_label(profile.horizon_year)}.")
    else:
        lived = f"You lived from {year_label(born)} to {year_label(died)}."
    text = read_prompt(PROMPT, read).format(
        author=manifest["author"],
        works=", ".join(manifest["included_works"]),
        edition=manifest["prompt_edition"],
        reading_rule=f"{manifest['reading_rule']}\n" if manifest["reading_rule"] else "",
        searches=RETRIEVAL.searches_per_turn,
        opens=RETRIEVAL.opens_per_turn,
        lived=lived,
        oracle_requests=ORACLE.requests_per_turn,
        horizon_block=horizon_block(ctx) if condition == "B" else "",
        dossier=dossier,
    )
    text = re.sub(r"\n{3,}", "\n\n", text)  # condition A: no empty block left behind
    if appendix:
        text = text.rstrip("\n") + "\n\n" + appendix
    hits = find_breaches(text, ctx["compiled"])
    if hits:
        raise RuntimeError(f"figure prompt carries breach terms: "
                           f"{[h['matched_surface'] for h in hits]}")
    return text


def fill_ring_prompt(prompt: Path | None = None, read: dict[str, str] | None = None) -> str:
    """figure_ring.md filled from choir.ring's constants, read at call time: never literals.
    prompt: another template in its place (scripts.contest_test only)."""
    return read_prompt(prompt or RING_PROMPT, read).format(
        last_round=ring_rules.LAST_ROUND,
        quote_min=ring_rules.QUOTE_MIN_WORDS,
        quote_max=ring_rules.QUOTE_MAX_WORDS,
        question_limit=ring_rules.QUESTION_LIMIT,
        challenge_limit=ring_rules.CHALLENGE_LIMIT,
    )


def document_appendix(document: RunDocument | None, rest: str = "", read: dict[str, str] | None = None) -> str:
    """What follows the stand-in: a document's figure prompt, where there is a document, then `rest`."""
    if document is None:
        return rest
    text, sha = frozen("document_figure.md")
    if read is not None:
        read["prompts/document_figure.md"] = sha
    return f"{text.rstrip()}\n\n{rest}" if rest else text


class UnknownStance(ValueError):
    """A stance that is not one of STANCES: refused before the trace is touched."""


def check_stance(stance: str) -> Stance:
    if stance not in STANCES:
        raise UnknownStance(f"unknown stance {stance!r}; one of {', '.join(STANCES)}")
    return stance


def fill_stance_appendix(read: dict[str, str] | None = None) -> str:
    """figure_ring_adversarial.md filled with the ring's last round, as the ring prompt is."""
    return read_prompt(ADVERSARIAL_PROMPT, read).format(last_round=ring_rules.LAST_ROUND)


def stance_appendix_sha256(stance: Stance) -> str | None:
    """The SHA-256 of the filled appendix a stance adds; None for collegiate, which adds none."""
    if check_stance(stance) == "collegiate":
        return None
    return hashlib.sha256(fill_stance_appendix().encode("utf-8")).hexdigest()


def ring_appendix(stance: Stance, ring_prompt: Path | None = None,
                  read: dict[str, str] | None = None) -> str:
    """What a ring turn adds after the stand-in: the filled ring prompt, then, for adversarial, its
    appendix after a blank line. Collegiate is the filled ring prompt alone, byte for byte."""
    ring = fill_ring_prompt(ring_prompt, read)
    if check_stance(stance) == "collegiate":
        return ring
    return ring.rstrip("\n") + "\n\n" + fill_stance_appendix(read)


def citation_check(contribution, state, figure, extra_items: int,
                   fact_ids: list[str] | None) -> dict[str, Any]:
    """What was cited vs opened vs surfaced. Lists in corpus order; unknown ids last.

    Three flags, recorded, never raised (J10, K9): an insufficiency declared with no search this
    turn; a grounded answer that cites nothing; and (10d) a grounded answer that also says what its
    texts do not settle. An event from before 10d has no such key: read it as false.

    Fact citations (7b.2), recorded signals like cited_not_opened, never a failure or a repair:
    the ids cited, in citation order; those not among fact_ids (a gap's id G1 is never one); and
    whether any fact was cited in a run with no pack (fact_ids None).
    """
    position = figure["position"]
    cited = list(dict.fromkeys(c.passage_id for c in contribution.citations))
    opened = list(dict.fromkeys(o["passage_id"] for o in state["opens"]))
    sources = state["surfaced_sources"]
    facts_cited = list(dict.fromkeys(c.fact_id for c in contribution.fact_citations))

    def ordered(ids):
        ids = set(ids)
        known = sorted((i for i in ids if i in position), key=position.__getitem__)
        return known + [i for i in cited if i in ids and i not in position]

    return {
        "cited": ordered(cited),
        "cited_not_opened": ordered(set(cited) - set(opened)),
        "opened_not_cited": ordered(set(opened) - set(cited)),
        "opened_not_surfaced": ordered(set(opened) - set(sources)),
        "cited_unknown_ids": [i for i in cited if i not in position],
        "cited_sources": {i: sources.get(i, []) for i in ordered(cited)},
        # Only the vector path ever surfaced it this turn: lexical search never did.
        "cited_semantic_only": ordered(i for i in cited if sources.get(i) == ["semantic_only"]),
        "fact_citations": facts_cited,
        "fact_citations_unknown": [i for i in facts_cited if i not in (fact_ids or [])],
        "fact_citations_without_pack": bool(facts_cited) and fact_ids is None,
        "extra_message_items": extra_items,
        "declared_without_search": (contribution.status == "insufficient_corpus_basis"
                                    and not state["searches"]),
        "grounded_without_citations": (contribution.status == "grounded"
                                       and not contribution.citations),
        "insufficiency_beside_grounded": (contribution.status == "grounded"
                                          and contribution.insufficiency is not None),
    }


def point_passages(turn, figure, opened: set[str]) -> list[dict[str, Any]]:
    """The passages a turn's points rest on, in full, each once: those it opened. For the Editor's input and the
    report, as editor_passages is."""
    named = dict.fromkeys(p for point in turn.points for p in point.passages)
    chunks = [figure["chunks"][figure["position"][p]] for p in named if p in opened and p in figure["position"]]
    return [{"passage_id": c["chunk_id"], "locator": c["locator"], "text": c["text"]} for c in chunks]


def editor_passages(contribution, figure) -> list[dict[str, Any]]:
    """Each cited passage, in citation order, in full, with one neighbour each side from the same
    book (open_context's rule at window 1), marked by side. For the Editor input only (K10):
    never written to baseline.json, which stays text-free. An unknown id keeps its place, empty."""
    chunks, position = figure["chunks"], figure["position"]
    out = []
    for pid in dict.fromkeys(c.passage_id for c in contribution.citations):
        if pid not in position:
            out.append({"passage_id": pid, "locator": None, "text": None, "neighbours": []})
            continue
        i = position[pid]
        chunk = chunks[i]
        neighbours = [{"passage_id": chunks[j]["chunk_id"], "locator": chunks[j]["locator"],
                       "text": chunks[j]["text"], "side": side}
                      for j, side in ((i - 1, "before"), (i + 1, "after"))
                      if 0 <= j < len(chunks) and chunks[j]["book"] == chunk["book"]]
        out.append({"passage_id": pid, "locator": chunk["locator"], "text": chunk["text"],
                    "neighbours": neighbours})
    return out


class RoundTripCapReached(Exception):
    """The turn hit its round-trip cap before answering. Checked before parsing."""


class SeatView(NamedTuple):
    """What the runner hands a ring turn (round 2 on): what the seat is shown, and its channels."""

    round: int
    seat: int
    transcript: list[dict[str, Any]]  # every earlier turn: said fields, locators, consulted_oracle
    oracle_answers: list[dict[str, Any]]  # its own, each {round, number, concept, returned}
    obligations: dict[str, Any]  # registry.obligations_for(figure)
    transcript_channels: list[tuple[str, str]]  # [(turn:{round}.{seat}:{figure}, said text)]
    carried: list[dict[str, Any]]  # its own earlier answered request records, each with round
    first_number: int  # its next Oracle request number; numbering continues across rounds
    cast: list[str]  # every cast member's name is redacted for the Oracle (L4(1))
    opened_before: tuple[str, ...] = ()  # the passages it opened in earlier rounds (V2.1: a point may rest on one)


def compose_ring_input(question: str, view: SeatView) -> list[dict[str, Any]]:
    """A ring turn's input items, in order: the question message (as round 1, pack included:
    figure_message), then three JSON documents (neutral structure; 6c owns the wording): the
    transcript, its own Oracle answers, its obligations."""
    def doc(obj):
        return {"role": "user", "content": json.dumps(obj, ensure_ascii=False)}
    return [{"role": "user", "content": question},
            doc({"transcript": view.transcript}),
            doc({"your_oracle_answers": view.oracle_answers}),
            doc({"your_obligations": view.obligations})]


def view_sha256(composed: dict[str, Any]) -> str:
    """SHA-256 of {instructions, input}, serialised deterministically (sorted keys, compact)."""
    text = json.dumps(composed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _load(lane: LaneTrace, model):
    """The figure's corpus and Oracle context, off the event loop (K9). Returns load_ms too."""
    started = time.perf_counter()
    # The figure load touches the embedding model (length check, cache read): its one owner.
    figure = await vectors.on_model(hybrid.load_figure, lane.figure_id, model, allow_build=False)
    ctx = await asyncio.to_thread(oracle.load_context, lane.figure_id)  # no model; stemmer per thread
    # Includes queueing for the model owner: it measures the lane's wait, not disk time.
    return figure, ctx, round((time.perf_counter() - started) * 1000, 1)


def _bind(lane, figure, model, ctx, condition, load_ms, pack, question, round=None, appended=None,
          prompts=None, instructions=None, document=None, **oracle_kwargs):
    corpus_schemas, corpus_handlers, turn_state = bind_corpus_tools(figure, model, lane)
    oracle_schema, ask_oracle, oracle_state = oracle.bind_oracle(lane.figure_id, lane, ctx=ctx,
                                                                 **oracle_kwargs)
    schemas = [*corpus_schemas, oracle_schema]
    handlers = {**corpus_handlers, "ask_oracle": ask_oracle}  # budgets stay independent
    lane.emit("figure_bound", ROLE, {
        "figure_id": lane.figure_id, "condition": condition, "chunks": len(figure["chunks"]),
        "chunks_sha256": figure["vectors"]["meta"]["chunks_sha256"],
        "vector_cache": figure["cache"]["status"], "load_ms": load_ms,
        "horizon_sha256": ctx["compiled"]["sources_sha256"],
        "tools": [s["name"] for s in schemas],
        "budgets": {"searches": RETRIEVAL.searches_per_turn, "opens": RETRIEVAL.opens_per_turn,
                    "oracle_requests": ORACLE.requests_per_turn},
        # The hash of the view this lane composes into its message, recomputed here: a lane that
        # composed anything else would show a different hash.
        "fact_pack_view_sha256": (hashlib.sha256(pack.view_text.encode("utf-8")).hexdigest()
                                  if pack else None),
        # 7c: the appended facts' view hash from the round after the intervention, else null: the
        # substrate version every turn ran on.
        "appended_view_sha256": (hashlib.sha256(appended.view_text.encode("utf-8")).hexdigest()
                                 if appended else None),
        "thinker_line": each_thinker(question),  # P10-J: as figure_message has it
        # P12-A_01b (S1): the prompt files these instructions were built from, by the bytes read
        "prompts": dict(sorted((prompts or {}).items())),
        "instructions_sha256": hashlib.sha256(instructions.encode("utf-8")).hexdigest(),
        **({} if document is None else {
            "document_sha256": hashlib.sha256(document.text.encode("utf-8")).hexdigest()})},
        round=round)
    return schemas, handlers, turn_state, oracle_state


def _settle(lane, turn, result, figure, ctx, question, condition, extra_items, turn_state,
            oracle_state, key, round=None, transcript=(), prior_bridges=(),
            pack=None, appended=None, document=None, opened_before=()) -> dict[str, Any]:
    """After a valid turn: the citation check, the reconciliation, and the result. The fact ids
    the check judges against are those available to this turn (7c): the pack's, plus the
    appended ones only after the intervention; None when the turn had neither."""
    available = (None if pack is None and appended is None
                 else [*(pack.fact_ids if pack else []), *(appended.fact_ids if appended else [])])
    check = citation_check(turn, turn_state(), figure, extra_items, available)
    lane.emit("citation_check", ROLE, check, round=round)

    state, requests = turn_state(), oracle_state()
    chunks = {c["chunk_id"]: c["text"] for c in figure["chunks"]}
    opened = [(pid, chunks[pid]) for pid in dict.fromkeys(o["passage_id"] for o in state["opens"])]
    pointed = {}
    if document is not None:
        ever = {*opened_before, *(pid for pid, _ in opened)}
        checks = check_points(turn.points, document, ever, {c["chunk_id"]: c for c in figure["chunks"]})
        lane.emit("points_check", ROLE, {"points": checks, "over_the_limit": max(0, len(checks) - MAX_POINTS)},
                  round=round)
        pointed = {"points_check": checks, "point_passages": point_passages(turn, figure, ever)}
    reconciliation = reconcile(turn, question, requests, opened, ctx["compiled"],
                               transcript=transcript, prior_bridges=prior_bridges,
                               document_text=document.text if document else None,
                               fact_pack_view=pack.view_text if pack else None,  # its own channel
                               appended_view=appended.view_text if appended else None)
    lane.emit("horizon_reconciliation", ROLE, {"condition": condition, **reconciliation},
              round=round)

    oracle_cost = round_8(sum(r.get("cost_usd", 0.0) for r in requests))
    return {
        "figure_id": lane.figure_id, "canonical_question": question, "condition": condition,
        "status": turn.status, "stop_reason": result.stop_reason,
        "round_trips": result.round_trips, "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens, "reasoning_tokens": result.reasoning_tokens,
        "searches_used": len(state["searches"]),
        "oracle_requests_used": sum(r["outcome"] != "refused" for r in requests),
        "figure_cost_usd": result.cost_usd, "oracle_cost_usd": oracle_cost,
        "cost_usd": round_8(result.cost_usd + oracle_cost),
        # For the independent baseline (K9): ids and query strings only, never passage text.
        key: turn.model_dump(),
        # The third only when true: what the Editor is shown is otherwise as it was before 10d.
        "check_flags": {k: check[k] for k in ("declared_without_search",
                                              "grounded_without_citations",
                                              "insufficiency_beside_grounded")
                        if check[k] or k != "insufficiency_beside_grounded"},
        "search_queries": [s["query"] for s in state["searches"]],
        "opened": list(dict.fromkeys(o["passage_id"] for o in state["opens"])),
        "cited": check["cited"],
        "oracle_bridges": [{"number": r["number"], "concept": r["concept"],
                            "returned": r["returned"]} for r in requests],
        # In memory: the Oracle binding's full records, for consulted_oracle and carried bridges.
        "oracle_requests": requests,
        # 8b (D3): the concepts this turn could not resolve (the Oracle failed), by code, in
        # order; for the baseline and ring.json. Never the Editor's input (K7).
        "oracle_unresolved": unresolved(requests),
        # For the Editor input only, never the baseline (K10): cited passages in full.
        "editor_passages": editor_passages(turn, figure),
        # In memory only: the Detective's (K7). Never in the baseline, ring.json or Editor input.
        "reconciliation": reconciliation,
        **pointed,  # V2.1: with a document only
    }


def unresolved(requests: list[dict[str, Any]]) -> list[str]:
    """8b (D3): the concepts of this turn's Oracle requests whose outcome is failed, in order."""
    return [r["concept"] for r in requests if r.get("outcome") == "failed"]


def round_8(value: float) -> float:
    return round(value, 8)


async def figure_turn(
    lane: LaneTrace,
    choir_input: ChoirInput,
    condition: Condition,
    model,
    max_round_trips: int = MAX_ROUND_TRIPS,
    oracle_cast: list[str] | None = None,
    arm: Arm = "D0",
    config: RoleConfig | None = None,
) -> dict[str, Any]:
    """Round 1 in both topologies (blind). oracle_cast: token-ring's cast, for redaction. config: the
    solo arm's model and effort for the figure's own calls (P12-A_01b); a run passes none."""
    figure_id = lane.figure_id
    question = choir_input.canonical_question  # with the pack, all that reaches here from the Host
    pack = choir_input.fact_pack  # frozen: the same object in every lane and every round
    document = choir_input.document  # V2.1: the same in every lane and every round
    figure, ctx, load_ms = await _load(lane, model)
    prompts: dict[str, str] = {}
    instructions = fill_prompt(figure["manifest"], ctx, condition,
                               appendix=document_appendix(document, read=prompts),
                               dossier=arm_slot(figure_id, arm), read=prompts)  # guard runs here
    schemas, handlers, turn_state, oracle_state = _bind(lane, figure, model, ctx, condition,
                                                        load_ms, pack, question, prompts=prompts,
                                                        instructions=instructions, cast=oracle_cast,
                                                        document=document)

    result = await call_model(
        role="figure",
        instructions=instructions,
        input_items=[{"role": "user", "content": figure_message(question, pack, document=document)}],
        tools=schemas,
        handlers=handlers,
        trace=lane,
        max_round_trips=max_round_trips,
        text_format=DOCUMENT_TEXT_FORMAT if document else TEXT_FORMAT,
        config=config,
    )
    if result.stop_reason == "round_trip_cap_reached":
        raise RoundTripCapReached(f"{figure_id}: no answer within {max_round_trips} round trips")

    try:
        contribution, extra_items = parse_contribution(
            result.message_texts, DocumentContribution if document else Contribution)
    except ContributionInvalid as error:
        lane.emit("contribution_invalid", ROLE, {
            "reason": error.reason, "stop_reason": result.stop_reason,
            "message_texts": result.message_texts, "errors": error.errors})
        raise
    lane.emit("contribution", ROLE, {
        "contribution": contribution.model_dump(), "stop_reason": result.stop_reason,
        "oracle_unresolved": unresolved(oracle_state())})  # 8b (D3)
    return _settle(lane, contribution, result, figure, ctx, question, condition, extra_items,
                   turn_state, oracle_state, "contribution", pack=pack, document=document)


async def ring_figure_turn(
    lane: LaneTrace,
    choir_input: ChoirInput,
    condition: Condition,
    model,
    view: SeatView,
    max_round_trips: int = MAX_ROUND_TRIPS,
    arm: Arm = "D0",
    ring_prompt: Path | None = None,
    config: RoleConfig | None = None,
    stance: Stance = DEFAULT_STANCE,
) -> dict[str, Any]:
    """A token-ring turn, round 2 on: round 1's turn with the seat's view as input and RingTurn
    as the format, on the model config gives the later rounds (RING_CONFIG). turn_view names the composed input, written to raw first (L5(1)).
    stance (P11-A_02): what follows the ring prompt (ring_appendix); turn_view records it.

    ring_prompt and config are scripts.contest_test's alone (P10-I): another ring prompt, another
    model or effort, for the figure's own calls and never its Oracle's. A run passes neither."""
    figure_id, r = lane.figure_id, view.round
    question = choir_input.canonical_question
    pack = choir_input.fact_pack  # frozen: the same object in every lane and every round
    appended = choir_input.appended_facts  # 7c: set only after the intervention
    document = choir_input.document  # V2.1: the same in every lane and every round
    figure, ctx, load_ms = await _load(lane, model)
    prompts: dict[str, str] = {}
    instructions = fill_prompt(figure["manifest"], ctx, condition,
                               appendix=document_appendix(
                                   document, ring_appendix(stance, ring_prompt, read=prompts), prompts),
                               dossier=arm_slot(figure_id, arm), read=prompts)  # the guard runs on all
    schemas, handlers, turn_state, oracle_state = _bind(
        lane, figure, model, ctx, condition, load_ms, pack, question, round=r, appended=appended,
        prompts=prompts, instructions=instructions, document=document,
        cast=view.cast, carried=view.carried, first_number=view.first_number)

    items = compose_ring_input(figure_message(question, pack, appended, document), view)
    composed = {"instructions": instructions, "input": items}
    # Evidence first, then the event that names it. No `await` between these two.
    input_file = lane.write_raw(f"turn-view-r{r}", composed)
    lane.emit("turn_view", ROLE, {
        "round": r, "seat": view.seat,
        "transcript_turns": [[t["round"], t["seat"]] for t in view.transcript],
        "oracle_requests_carried": [a["number"] for a in view.oracle_answers],
        "obligations": view.obligations, "input_sha256": view_sha256(composed),
        "input_file": input_file, "stance": stance}, round=r)

    result = await call_model(
        role="figure",
        instructions=instructions,
        input_items=items,
        tools=schemas,
        handlers=handlers,
        trace=lane,
        max_round_trips=max_round_trips,
        text_format=RING_DOCUMENT_TEXT_FORMAT if document else RING_TEXT_FORMAT,
        config=config or role_config(RING_CONFIG),
    )
    if result.stop_reason == "round_trip_cap_reached":
        raise RoundTripCapReached(f"{figure_id}: no answer within {max_round_trips} round trips")

    try:
        turn, extra_items = parse_ring_turn(result.message_texts, DocumentRingTurn if document else RingTurn)
    except RingTurnInvalid as error:
        lane.emit("ring_turn_invalid", ROLE, {
            "round": r, "seat": view.seat, "reason": error.reason,
            "stop_reason": result.stop_reason, "message_texts": result.message_texts,
            "errors": error.errors}, round=r)
        raise
    lane.emit("ring_turn", ROLE, {"round": r, "seat": view.seat, "turn": turn.model_dump(),
                                  "stop_reason": result.stop_reason,
                                  "oracle_unresolved": unresolved(oracle_state())},  # 8b (D3)
              round=r)
    return _settle(lane, turn, result, figure, ctx, question, condition, extra_items, turn_state,
                   oracle_state, "turn", round=r, transcript=view.transcript_channels,
                   prior_bridges=view.carried, pack=pack, appended=appended, document=document,
                   opened_before=view.opened_before)
