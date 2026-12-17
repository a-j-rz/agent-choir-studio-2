"""The exceptional token-ring intervention (7c; Topology & Steering §8; owner decisions D1–D4).

    eligible(topology, round, hard_fail, stop, approved) -> bool
    check = await run_check(trace, choir_input, round, records)    # D1: one Host call
    choir_input = await intervene(trace, choir_input, round, gap)  # D2, D3: never raises

After a ring round the Host decides, in one call (role host_intervention, prompt
host_intervention.md), whether the deliberation now depends on a present-day fact nobody
supplied. Its decision is the approval (D4: no pause). A failed or invalid check is a "no" for
that round. Once a check says yes, no further check runs, whatever the intervention then does.

The intervention runs the Researcher once, on one gap, G{n+1} after the pre-panel gaps, with its
frozen prompt and budget and the run's own search and fetch backends, as stage "intervention"
(every event it emits carries the stage). The resulting FactPack is then renumbered, after
verify(): the Researcher numbers its claims F1, F2, …, which would collide with the pre-panel
ids, so every claim id, accepted and rejected, maps to F{m+1}, F{m+2}, … in pack order (each gap
in turn, its accepted claims then its rejected ones), where m is the highest F number in the
pre-panel pack. The one mapping is applied to every id token in `id`, `corroborated_by`,
`references_dropped`, `contestation` and `claim`; nothing else changes. This is namespacing, not
repair: no claim's content, check result or status changes, the Researcher's raw output stays in
the trace as returned, and the mapping is recorded in substrate_changed. A token that names no
claim in the pack is left as it is and recorded (unmapped_tokens).

The appended view is choir_view() of the renumbered pack, gap lines included: a gap-only result
is still appended. The run continues with a ChoirInput that carries it (appended_facts), seen by
every figure from the next round on. Any failure (D3) emits intervention_failed and leaves the
ChoirInput unchanged; the run continues and is not degraded on that account.
"""

import hashlib
import json
from pathlib import Path
import re
from typing import Any, NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError

from choir.editor import serialise
from choir.ring import FAILED, LAST_ROUND, TurnRecord, said_fields
from core.config import INTERVENTION_MAX_ROUND_TRIPS, INTERVENTION_SUBSTRATE_VERSION, role_config
from core.llm import BudgetExhausted, call_model
from host.records import APPENDED_BLOCK_SHA256, AppendedFacts, ChoirInput
from research.factpack import FactPack, Gap, ResearchInput, choir_view, fact_ids

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "prompts" / "host_intervention.md"
ROLE = "host_intervention"
# 8a: both live in core.config (recorded in config_snapshot); the names stay for readers here.
MAX_ROUND_TRIPS = INTERVENTION_MAX_ROUND_TRIPS  # no tools: one round trip (call_model's retry)
SUBSTRATE_VERSION = INTERVENTION_SUBSTRATE_VERSION  # pre-panel substrate 1; appended 2
_ID = re.compile(r"\bF(\d+)\b")


# ---------------------------------------------------------------- the check (D1)

class CheckOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: str
    intervene: bool
    gap: str | None


CHECK_FORMAT = {
    "type": "json_schema",
    "name": "host_intervention",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "reason": {"type": "string"},
            "intervene": {"type": "boolean"},
            "gap": {"type": ["string", "null"]},
        },
        "required": ["reason", "intervene", "gap"],
        "additionalProperties": False,
    },
}
assert list(CHECK_FORMAT["schema"]["properties"]) == CHECK_FORMAT["schema"]["required"] == list(
    CheckOutput.model_fields)


class Check(NamedTuple):
    status: str  # ok, invalid or failed
    output: CheckOutput | None
    approved: bool  # ok and intervene


def eligible(topology: str, round: int, hard_fail: bool, stop: dict[str, Any] | None,
             approved: bool) -> bool:
    """Section A: a check runs after round r only in token-ring, before the last round, after a
    round that did not hard-fail and did not stop, while no intervention has been approved."""
    return (topology == "token_ring" and round < LAST_ROUND and not hard_fail
            and (stop or {}).get("decision") != "stop" and not approved)


def load_prompt() -> tuple[str, str]:
    text = PROMPT.read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def compose_check_input(question: str, facts_view: str | None, round: int,
                        records: list[TurnRecord]) -> dict[str, Any]:
    """The check's one document: the question, the facts as the figures saw them, the round, and
    every applied turn in order (said fields only; a failed turn named, with no said). Nothing
    else: no scores, no cast reasoning, no original wording."""
    turns = []
    for rec in records:
        turn: dict[str, Any] = {"round": rec.round, "seat": rec.seat, "figure_id": rec.figure_id}
        if rec.turn == FAILED:
            turn["failed"] = True
        else:
            turn["said"] = said_fields(rec.turn)
        turns.append(turn)
    return {"question": question, "facts": facts_view, "round": round, "turns": turns}


def consistency(out: CheckOutput) -> list[str]:
    """`gap` is a non-empty string exactly when `intervene` is true."""
    filled = out.gap is not None and out.gap.strip() != ""
    if out.intervene and not filled:
        return ["intervene is true but gap is not a non-empty string"]
    if not out.intervene and out.gap is not None:
        return ["intervene is false but gap is not null"]
    return []


async def run_check(trace, choir_input: ChoirInput, round: int,
                    records: list[TurnRecord]) -> Check:
    """One Host check after `round`. Never raises: a failure is a "no" for this round (D3)."""
    prompt, prompt_sha = load_prompt()
    pack = choir_input.fact_pack  # checks run only before an approval: the pre-panel view
    text = serialise(compose_check_input(choir_input.canonical_question,
                                         pack.view_text if pack else None, round, records))
    trace.emit("intervention_bound", "host", {
        "round": round, "prompt_file": str(PROMPT.relative_to(ROOT)), "prompt_sha256": prompt_sha,
        "input_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "appended_block_sha256": APPENDED_BLOCK_SHA256,
        "role_config": role_config(ROLE).model_dump(), "max_round_trips": MAX_ROUND_TRIPS})

    def done(status, output=None, **detail) -> Check:
        trace.emit("intervention_check", "host", {
            "round": round, "status": status,
            "output": None if output is None else output.model_dump(), **detail})
        return Check(status, output, status == "ok" and output.intervene)

    try:
        result = await call_model(role=ROLE, instructions=prompt,
                                  input_items=[{"role": "user", "content": text}], tools=[],
                                  handlers={}, trace=trace, max_round_trips=MAX_ROUND_TRIPS,
                                  text_format=CHECK_FORMAT)
    except BudgetExhausted:
        raise  # 8b (D1): "a failure is a no" (M8 D3) does not cover the run's budget
    except Exception as error:  # transport exhausted, …: a "no" for this round
        return done("failed", error=repr(error))
    if result.stop_reason != "answered":
        return done("invalid", rule=f"stop_reason {result.stop_reason}",
                    message_texts=result.message_texts)
    valid, errors = [], []
    for item in result.message_texts:  # H4: exactly one item validates; never repaired
        try:
            valid.append(CheckOutput.model_validate_json(item))
            errors.append(None)
        except ValidationError as error:
            errors.append(str(error))
    if len(valid) != 1:
        return done("invalid", rule=f"H4: {len(valid)} of {len(result.message_texts)} message "
                                    "item(s) validated; exactly 1 required", errors=errors,
                    message_texts=result.message_texts)
    broken = consistency(valid[0])
    if broken:
        return done("invalid", valid[0], rule="consistency", broken=broken)
    return done("ok", valid[0])


# ---------------------------------------------------------------- the pre-panel pack

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pre_panel_pack(trace_dir: Path, choir_input: ChoirInput) -> FactPack | None:
    """The pre-panel FactPack: a fact_pack event without `stage` whose pack hashes to the
    ChoirInput's pack_sha256 (a correction can leave two pre-panel packs; position decides
    nothing). None when the ChoirInput has no pack."""
    if choir_input.fact_pack is None:
        return None
    want = choir_input.fact_pack.pack_sha256
    with (Path(trace_dir) / "events.jsonl").open(encoding="utf-8") as f:
        for line in f:
            event = json.loads(line)
            if event["type"] == "fact_pack" and "stage" not in event["payload"]:
                pack = FactPack.model_validate(event["payload"]["pack"])
                if _sha(pack.model_dump_json()) == want:
                    return pack
    raise ValueError(f"no pre-panel fact_pack in the trace hashes to {want}")


def _claims(pack: FactPack) -> list[dict[str, Any]]:
    """Every claim in pack order, as dicts: each gap's accepted, then its rejected."""
    out = []
    for gap in pack.gaps:
        out += [c.model_dump() for c in gap.accepted]
        out += [r.claim.model_dump() for r in gap.rejected]
    return out


def highest_fact_number(pack: FactPack | None) -> int:
    """m: the highest F number in a pack, accepted or rejected; 0 with no pack or no claim."""
    return max((int(_ID.fullmatch(c["id"]).group(1)) for c in _claims(pack)
                if _ID.fullmatch(c["id"])), default=0) if pack else 0


def pack_ids(pack: FactPack | None) -> list[str]:
    return [c["id"] for c in _claims(pack)] if pack else []


# ---------------------------------------------------------------- renumbering (namespacing)

def renumber(pack: FactPack, highest: int) -> tuple[FactPack, dict[str, str], list[str]]:
    """(renumbered pack, mapping, unmapped tokens). Every claim id, in pack order, maps to
    F{highest+1}, …; apply_mapping applies it once. Nothing else changes."""
    # An id the Researcher used twice (both claims rejected, P10-J) is one name: it maps once.
    mapping = {cid: f"F{highest + i}" for i, cid in enumerate(dict.fromkeys(pack_ids(pack)), 1)}
    renumbered, unmapped = apply_mapping(pack, mapping)
    return renumbered, mapping, unmapped


def apply_mapping(pack: FactPack, mapping: dict[str, str]) -> tuple[FactPack, list[str]]:
    """(the pack with the mapping applied to each id token in id, corroborated_by,
    references_dropped, contestation and claim, the tokens it does not map). One pass."""
    unmapped: list[str] = []

    def sub(text):
        if text is None:
            return None

        def one(m):
            token = m.group(0)
            if token not in mapping:
                unmapped.append(token)
                return token
            return mapping[token]
        return _ID.sub(one, text)

    def remap(claim: dict[str, Any]) -> dict[str, Any]:
        out = {**claim, "id": sub(claim["id"]), "claim": sub(claim["claim"]),
               "corroborated_by": [sub(x) for x in claim["corroborated_by"]],
               "contestation": sub(claim["contestation"])}
        if "references_dropped" in claim:
            out["references_dropped"] = [sub(x) for x in claim["references_dropped"]]
        return out

    data = pack.model_dump()
    for gap in data["gaps"]:
        gap["accepted"] = [remap(c) for c in gap["accepted"]]
        gap["rejected"] = [{**r, "claim": remap(r["claim"])} for r in gap["rejected"]]
    return FactPack.model_validate(data), list(dict.fromkeys(unmapped))


def check_namespace(pack: FactPack, mapping: dict[str, str], pre_ids: list[str]) -> None:
    """Raises unless the mapping was applied exactly once: the pack's ids are the mapping's values
    in order, none is a pre-panel id, and every reference an accepted claim makes names one of
    them. A skipped mapping leaves colliding ids; a doubled one leaves ids off the mapping."""
    ids = list(dict.fromkeys(pack_ids(pack)))
    if ids != list(mapping.values()):
        raise ValueError(f"renumbered ids {ids} are not the mapping's values "
                         f"{list(mapping.values())}: the mapping was skipped or applied twice")
    clash = sorted(set(ids) & set(pre_ids))
    if clash:
        raise ValueError(f"renumbered ids collide with pre-panel ids: {clash}")
    values = set(mapping.values())
    for gap in pack.gaps:
        for c in gap.accepted:
            texts = [*c.corroborated_by, c.contestation or "", *c.references_dropped]
            refs = [m.group(0) for text in texts for m in _ID.finditer(text)]
            stray = [r for r in refs if r not in values]
            if stray:
                raise ValueError(f"{c.id} names ids outside the renumbered pack: {stray}")


# ---------------------------------------------------------------- the intervention (D2, D3)

async def intervene(trace, choir_input: ChoirInput, round: int, gap: str) -> ChoirInput:
    """Run the Researcher once on `gap`, renumber, append. Returns the ChoirInput the run
    continues with: the new one, or on any failure the same one (D3). Never raises."""
    import host.run as host_run  # its backends, looked up now: the probes replace them

    pre_pack, gap_id = None, None
    try:
        pre_pack = pre_panel_pack(trace.dir, choir_input)
        gap_id = f"G{len(pre_pack.input.gaps) + 1 if pre_pack else 1}"
        lookup_error = None
    except Exception as error:  # the pre-panel pack cannot be found: nothing to number after
        lookup_error = error
    trace.emit("intervention_started", "host", {"round": round, "gap_id": gap_id, "gap": gap})
    try:
        if lookup_error is not None:
            raise lookup_error
        search, fetch = host_run.research_backends()
        research_input = ResearchInput(canonical_question=choir_input.canonical_question,
                                       gaps=[Gap(gap_id=gap_id, text=gap)])
        from research.researcher import research
        pack = await research(research_input, trace, search, fetch, stage="intervention")
        renumbered, mapping, unmapped = renumber(pack, highest_fact_number(pre_pack))
        check_namespace(renumbered, mapping, pack_ids(pre_pack))
    except BudgetExhausted:
        raise  # 8b (D1): an intervention failure leaves the substrate; the budget stops the run
    except Exception as error:  # D3: the substrate is left unchanged; the run goes on
        trace.emit("intervention_failed", "host", {
            "round": round, "gap_id": gap_id, "gap": gap,
            "reasons": list(getattr(error, "reasons", None) or [type(error).__name__]),
            "error": repr(error)})
        return choir_input
    view = choir_view(renumbered)
    appended = AppendedFacts(after_round=round, view_text=view, view_sha256=_sha(view),
                             fact_ids=fact_ids(renumbered),
                             pack_sha256=_sha(renumbered.model_dump_json()), gap_id=gap_id)
    pre = choir_input.fact_pack
    trace.emit("substrate_changed", "host", {
        "version": SUBSTRATE_VERSION, "after_round": round,
        "pre_panel": {"view_sha256": pre.view_sha256 if pre else None,
                      "pack_sha256": pre.pack_sha256 if pre else None},
        "appended": {"view_sha256": appended.view_sha256, "pack_sha256": appended.pack_sha256},
        "fact_ids_added": list(appended.fact_ids), "id_mapping": mapping,
        "unmapped_tokens": unmapped, "appended_block_sha256": APPENDED_BLOCK_SHA256,
        "appended_facts": appended.model_dump()})
    return ChoirInput.model_validate({**choir_input.model_dump(),
                                      "appended_facts": appended.model_dump()})
