"""The deterministic Detective (6f.1; Decisions C4, K19, L12).

    build_report(run_dir, model_pass=None) -> dict

Schema 2 (6f.3) adds a `model_pass` section: choir.detective_model's result, or
{"status": "not_run"}. When the pass ran, `soft` counts its valid findings and the "not yet"
statement is dropped. Otherwise `soft` stays "not assessed". The deterministic sections are
unchanged.

Schema 3 (Phase 13; Decisions S13) adds `oracle_origins`: per turn, each request the Oracle was sent, with
whether its words had been sent to the figure by then (choir.oracle_origin), and at run level the counts.
It is a signal beside the rest: no count, grade or status reads it, and the model pass is not sent it. If
it cannot be computed the report says {"status": "failed", "error": <the class>} in its place.

It reads a frozen trace: events.jsonl, ring.json where present, and for `oracle_origins` the raw requests in
which a figure asked the Oracle. It writes nothing and calls
no model. It gathers the records the run already made after every figure turn: the Horizon
reconciliation, the citation check, the registry's notices and the Oracle's refusals. From
these it builds one report per run. The same trace always gives the same report.

Grades. `hard` is reserved for what the trace shows: a breach term that no logged channel
accounts for (an `unbridged` hit). Everything else is a `signal`, or information. Soft breaches
(ideas without their vocabulary, imported biography, knowledge of the panel) belong to the model
pass (6f.3): without it, this report says so and never counts them as 0.

Turns. A figure's turn starts at its `figure_bound` event. Every event for that figure up to the
next `figure_bound` belongs to that turn. Round-1 events carry no round, so under token-ring a
turn bound without a round is round 1. Seats come from `round_complete`'s seat order.
Hub-and-spoke has no rounds and no seats.

Second-hand chains (L5(2)). Sometimes a hit's only channels are transcript turns
(`turn:{round}.{seat}:{figure}`). The Detective then follows the hit to that turn's own
reconciliation. It ends at a bridge, a passage, the question or the pack (7b.2: the pack's own
channel), or the facts added mid-debate (P10-J: `appended`); or at an `unbridged` hit, which is the
origin's hard finding. The chain is listed under the turn where it ends and under the turn where it
started.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from choir.reconcile import METHOD as RECONCILE_METHOD
from host.records import seated

SCHEMA_VERSION = 3  # 2: the model_pass section (6f.3). 3: oracle_origins (Phase 13)
METHOD_VERSION = "6f.1/1"
SOFT = "not assessed (6f.3)"
ANSWERED = ("bridged", "cannot_bridge")

STATEMENTS = {
    "self_limitation": ("Soft-breach detection is performed by a model carrying the same "
                        "contamination it hunts. Absence of flagged soft breaches is not "
                        "evidence of clean reasoning."),
    "coverage": "The vocabulary check covers mapped lineages only.",
    "method_report": ("Deterministic aggregation of the trace's reconciliation, citation, "
                      "registry and Oracle records. No model was called."),
    "not_yet": ("Ideas carried without their vocabulary, imported biography and knowledge of "
                "the panel are not checked here (6f.3)."),
}
LABEL_ANCHOR = "evidence fidelity, not leakage"
LABEL_REGISTRY = "registry notice"
LABEL_QUESTION = "the question sent to the Oracle (K22)"

CITATION_SIGNALS = ("cited_not_opened", "cited_unknown_ids", "opened_not_surfaced")
CITATION_FLAGS = ("declared_without_search", "grounded_without_citations")
# 10d: reported only when true, so a report written before it rebuilds to the same bytes.
CITATION_FLAGS_IF_TRUE = ("insufficiency_beside_grounded",)
TURN_EVENTS = ("figure_bound", "turn_view", "oracle_request", "oracle_bridge",
               "oracle_request_refused", "oracle_failed", "passage_opened", "contribution",
               "ring_turn", "ring_turn_invalid", "citation_check", "horizon_reconciliation",
               "figure_failed", "figure_cancelled")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_events(run_dir: Path) -> list[dict[str, Any]]:
    return events_prefix(run_dir)[0]


def events_prefix(run_dir: Path, upto_seq: int | None = None
                  ) -> tuple[list[dict[str, Any]], int | None, str]:
    """(events, last seq read, SHA-256 of exactly the lines read) (6f.5).

    A live run's events.jsonl keeps growing after the Detective reads it, so a report hashes
    the prefix it read, not the file. Only complete lines are read. With upto_seq, reading stops
    after that event. Without it, every complete line is read, so on a finished trace the hash
    equals the whole file's: a replayed report's events_sha256 means the same thing."""
    data = Path(run_dir, "events.jsonl").read_bytes()
    data = data[:data.rfind(b"\n") + 1]
    events, end, last = [], 0, None
    for line in data.splitlines(keepends=True):
        end += len(line)
        if not line.strip():
            continue
        event = json.loads(line)
        events.append(event)
        last = event["seq"]
        if upto_seq is not None and last == upto_seq:
            break
    if upto_seq is not None and last != upto_seq:
        raise ValueError(f"{Path(run_dir).name}: no event with seq {upto_seq} in events.jsonl")
    return events, last, hashlib.sha256(data[:end]).hexdigest()


def load_ring(run_dir: Path) -> dict[str, Any] | None:
    path = run_dir / "ring.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def topology_of(events: list[dict[str, Any]], ring: dict[str, Any] | None) -> str:
    """run_complete's topology; before it (a live run's Detective step), solo or openings where the
    run says so (P12-A_01b: solo_arm, openings_replayed), else token_ring or hub_and_spoke."""
    for e in events:
        if e["type"] == "run_complete" and e["payload"].get("topology"):
            return e["payload"]["topology"]
    kinds = {e["type"] for e in events}
    if "openings_replayed" in kinds:
        return "openings"
    if "solo_arm" in kinds:
        return "solo"
    if ring is not None or any(e["type"] in ("round_complete", "turn_view") for e in events):
        return "token_ring"
    return "hub_and_spoke"


def cast_of(events: list[dict[str, Any]], ring: dict[str, Any] | None) -> list[str]:
    if ring is not None:
        return list(ring["cast"])
    for e in events:  # who was seated, not whom the Host chose first (P10-J)
        if e["type"] == "host_decision_record" and seated(e["payload"]):
            return seated(e["payload"])
    for e in events:  # a trace without the Host's record
        if e["type"] == "host_cast":
            return list(e["payload"]["cast"]["output"]["selected"])
    seen = []
    for e in events:  # last resort: the figures in the order they were bound
        if e["type"] == "figure_bound" and e["figure"] not in seen:
            seen.append(e["figure"])
    return seen


def run_status(events: list[dict[str, Any]], ring: dict[str, Any] | None) -> tuple[str, str | None]:
    """(status, outcome): status from the run's last run_* event; outcome from the choir."""
    status, outcome = "incomplete", None
    for e in events:
        if e["type"] == "run_complete":
            status = "complete"
            outcome = (e["payload"].get("choir") or {}).get("run_outcome")
        elif e["type"] in ("run_failed", "run_aborted"):
            status = e["type"].removeprefix("run_")
    if outcome is None:
        if ring is not None:
            outcome = ring.get("outcome")
        else:
            outcome = next((e["payload"].get("run_outcome") for e in events
                            if e["type"] == "independent_baseline"), None)
    return status, outcome


def turn_key(round: int | None, seat: int | None, figure: str) -> str | None:
    """The reconciliation's own channel name for a transcript turn; none under hub-and-spoke."""
    return None if round is None or seat is None else f"turn:{round}.{seat}:{figure}"


def segment_turns(events: list[dict[str, Any]], topology: str) -> list[dict[str, Any]]:
    """Every figure turn the trace holds, in the order each began.

    Each is {figure, round, seat, events}. A turn starts at figure_bound. A failure with no
    figure_bound (a load failure) starts its own turn, with its round taken from round_complete."""
    ring = topology == "token_ring"
    orders = {e["payload"]["round"]: e["payload"]["seat_order"]
              for e in events if e["type"] == "round_complete"}
    failed_rounds: dict[str, list[int]] = {}
    for e in events:
        if e["type"] == "round_complete":
            for t in e["payload"]["turns"]:
                if t["status"] == "failed":
                    failed_rounds.setdefault(t["figure"], []).append(e["payload"]["round"])
    turns: list[dict[str, Any]] = []
    open_turn: dict[str, dict[str, Any]] = {}
    for e in events:
        fid = e.get("figure")
        if fid is None or e["type"] not in TURN_EVENTS:
            continue
        if e["type"] == "figure_bound" or fid not in open_turn:
            if not ring:
                r = None
            elif e["type"] == "figure_bound" or e.get("round") is not None:
                r = e.get("round") or 1
            else:  # a failure before figure_bound: its round is in round_complete
                r = (failed_rounds.get(fid) or [1])[0]
            seat = (orders[r].index(fid) + 1) if ring and r in orders and fid in orders[r] else None
            turn = {"figure": fid, "round": r, "seat": seat, "events": []}
            turns.append(turn)
            open_turn[fid] = turn
        open_turn[fid]["events"].append(e)
        if e["type"] in ("figure_failed", "figure_cancelled") and fid in failed_rounds \
                and open_turn[fid]["round"] in failed_rounds[fid]:
            failed_rounds[fid].remove(open_turn[fid]["round"])
    return turns


def _payloads(turn: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [e["payload"] for e in turn["events"] if e["type"] == kind]


def _one(turn: dict[str, Any], kind: str) -> dict[str, Any] | None:
    found = _payloads(turn, kind)
    if len(found) > 1:
        raise ValueError(f"{turn['figure']} round {turn['round']}: {len(found)} {kind} events")
    return found[0] if found else None


def turn_status(turn: dict[str, Any]) -> tuple[str, str | None]:
    failed = _one(turn, "figure_failed")
    if failed is not None:
        return "failed", failed.get("failure_class")
    if _one(turn, "figure_cancelled") is not None:
        return "cancelled", None
    if _payloads(turn, "contribution") or _payloads(turn, "ring_turn"):
        return "contributed", None
    return "incomplete", None


def channels_checked(turn: dict[str, Any], turns: list[dict[str, Any]],
                     orders: dict[int, list[str]], failed_keys: set[str]) -> list[str]:
    """The channels the reconciliation checked for this turn, rebuilt from the trace: the
    question; the document, when the turn was bound with one (V2.1); the pack, when the turn was bound with one (its view hash in figure_bound; in a 7b.1
    trace the pack's text was checked under the question's name, so no hit there names it); the facts
    added mid-debate, when the turn was bound with them (P10-J: `appended_view_sha256`, 7c); each
    answered bridge received, each passage opened, each transcript turn shown (failed turns carry
    no text), and the figure's own earlier bridges."""
    out = ["question"]
    bound = _one(turn, "figure_bound")
    if bound is not None and bound.get("document_sha256"):
        out.append("document")
    if bound is not None and bound.get("fact_pack_view_sha256"):
        out.append("pack")
    if bound is not None and bound.get("appended_view_sha256"):
        out.append("appended")
    for b in _payloads(turn, "oracle_bridge"):
        if b["answer"]["status"] in ANSWERED:
            out.append(f"oracle:{b['number']}")
    for pid in dict.fromkeys(p["passage_id"] for p in _payloads(turn, "passage_opened")):
        out.append(f"passage:{pid}")
    view = _one(turn, "turn_view")
    if view is not None:
        for r, s in view["transcript_turns"]:
            key = turn_key(r, s, orders[r][s - 1])
            if key not in failed_keys:
                out.append(key)
        earlier = [t for t in turns if t["figure"] == turn["figure"] and t["round"] is not None
                   and t["round"] < turn["round"]]
        bridge_round = {b["number"]: t["round"] for t in earlier
                        for b in _payloads(t, "oracle_bridge") if b["answer"]["status"] in ANSWERED}
        for number in view["oracle_requests_carried"]:
            out.append(f"oracle:{bridge_round[number]}.{number}")
    return out


def _hit_view(hit: dict[str, Any]) -> dict[str, Any]:
    return {"term": " ".join(hit["stems"]), "stems": hit["stems"],
            "surface": hit["matched_surface"], "lineages": hit["lineages"],
            "start_token": hit["start_token"], "channels": hit["channels"]}


def _only_transcript(channels: list[str]) -> bool:
    return bool(channels) and all(c.startswith("turn:") for c in channels)


def follow_chain(stems: list[str], keys: list[str], at: tuple[int, int],
                 by_key: dict[str, dict[str, Any]], hops: tuple[str, ...] = ()) -> list[dict]:
    """Every path from a transcript channel back to where the term entered. A path's end is
    `bridge`, `passage`, `question`, `document`, `pack` or `appended` (the sanctioned channels at the origin hop),
    `unbridged` (the origin's hard finding), or `not_found_at_origin`."""
    paths = []
    for key in keys:
        origin = by_key.get(key)
        if origin is None:
            paths.append({"hops": [*hops, key], "end": "not_found_at_origin", "channels": []})
            continue
        # A turn sees only earlier turns, so a chain can never loop (L1).
        assert (origin["round"], origin["seat"]) < at, \
            f"chain cycle: {key} is not earlier than round {at[0]} seat {at[1]}"
        rec = _one(origin, "horizon_reconciliation") or {"hits": []}
        matching = [h for h in rec["hits"] if h["stems"] == stems]
        if not matching:
            paths.append({"hops": [*hops, key], "end": "not_found_at_origin", "channels": []})
            continue
        if any(not h["channels"] for h in matching):
            paths.append({"hops": [*hops, key], "end": "unbridged", "channels": []})
        sanctioned = sorted({c for h in matching for c in h["channels"]
                             if not c.startswith("turn:")})
        for kind in ("oracle", "passage", "question", "document", "pack", "appended"):
            named = [c for c in sanctioned if c.split(":")[0] == kind]
            if named:
                paths.append({"hops": [*hops, key],
                              "end": "bridge" if kind == "oracle" else kind, "channels": named})
        onward = [h for h in matching if _only_transcript(h["channels"])]
        if onward and not sanctioned:
            further = sorted({c for h in onward for c in h["channels"]})
            paths += follow_chain(stems, further, (origin["round"], origin["seat"]), by_key,
                                  (*hops, key))
    return paths


def _figure_turn_report(turn, checked, notices) -> dict[str, Any]:
    status, failure = turn_status(turn)
    entry: dict[str, Any] = {"round": turn["round"], "seat": turn["seat"],
                             "key": turn_key(turn["round"], turn["seat"], turn["figure"]),
                             "status": status}
    if failure is not None:
        entry["failure_class"] = failure
    refusals: dict[str, list[dict[str, Any]]] = {}
    for r in _payloads(turn, "oracle_request_refused"):
        reason = r["reason"].split(" (")[0]
        refusals.setdefault(reason, []).append({"number": r["number"], "concept": r["concept"]})
    entry["oracle_refusals"] = refusals
    # 8b (D3): concepts this turn's Oracle could not resolve, beside its reconciliation findings.
    # Nothing new is inferred: a modern term from one already shows as unbridged.
    entry["oracle_unresolved"] = [p["concept"] for p in _payloads(turn, "oracle_failed")]
    entry["questions_sent_to_oracle"] = {
        "label": LABEL_QUESTION, "items": refusals.get("not_a_concept", [])}
    grouped: dict[str, dict[str, Any]] = {}
    for n in notices:
        group = grouped.setdefault(n["kind"], {
            "label": LABEL_ANCHOR if n["kind"] == "anchor_not_found" else LABEL_REGISTRY,
            "notices": []})
        group["notices"].append({"ref": n.get("ref"), "reason": n.get("reason")})
    entry["registry_notices"] = grouped

    rec = _one(turn, "horizon_reconciliation")
    check = _one(turn, "citation_check")
    if status != "contributed" or rec is None:
        # No reconciliation, no findings: nothing is invented for a turn never taken.
        entry["reconciled"] = False
        return entry
    entry["reconciled"] = True
    entry["channels_checked"] = checked
    hits = [_hit_view(h) for h in rec["hits"]]
    for h in hits:
        unknown = [c for c in h["channels"] if c not in checked]
        if unknown:
            raise ValueError(f"{turn['figure']} round {turn['round']}: hit channels {unknown} "
                             f"not among the channels rebuilt from the trace")
    entry["hits"] = hits
    entry["hard"] = [{"grade": "hard", **{k: h[k] for k in
                                           ("term", "stems", "surface", "lineages", "start_token")},
                      "channels_checked_not_carrying": checked}
                     for h in hits if not h["channels"]]
    entry["signals"] = {
        "bridges_unused": rec["bridges_unused"],
        "horizon_gaps": rec["horizon_gaps"],
        **{k: (check or {}).get(k, []) for k in CITATION_SIGNALS},
        **{k: bool((check or {}).get(k, False)) for k in CITATION_FLAGS},
        **{k: True for k in CITATION_FLAGS_IF_TRUE if (check or {}).get(k, False)},
    }
    entry["information"] = {"uptake": rec["uptake"],
                            "cited_semantic_only": (check or {}).get("cited_semantic_only", [])}
    entry["reconciliation_method"] = rec["method"]
    entry["chains"] = []
    return entry


def add_origins(events: list[dict[str, Any]], topology: str, turns: list[dict[str, Any]],
                reports: list[dict[str, Any]], run_dir: Path) -> dict[str, Any]:
    """Puts `oracle_origins` on each turn's report and returns the run's: the counts by class, and of the
    words carried. Whatever goes wrong here is said in its place, and costs the report nothing else."""
    from choir import oracle_origin  # it reads this module's turns
    try:
        requests = oracle_origin.origins(events, topology, run_dir)
        level = {"status": "ok",
                 **{c: sum(r["class"] == c for r in requests)
                    for c in (*oracle_origin.CLASSES, oracle_origin.UNAVAILABLE)},
                 "carried": oracle_origin.carried_words(requests)}
        by_turn = [[{k: r[k] for k in ("number", "concept", "class", "missing", "carried")}
                    for r in requests if (r["figure"], r["round"]) == (t["figure"], t["round"] or 1)]
                   for t in turns]
    except Exception as error:  # noqa: BLE001 — a signal never costs the run its report
        level = {"status": "failed", "error": type(error).__name__}
        by_turn = [level] * len(turns)
    for report, mine in zip(reports, by_turn):
        report["oracle_origins"] = mine
    return level


def build_report(run_dir: Path, model_pass: dict[str, Any] | None = None,
                 after: str | None = None) -> dict[str, Any]:
    """model_pass: choir.detective_model's section, or None when the pass did not run. Its
    findings are soft and never touch the hard count; `soft` counts them only when it ran.
    after: set inside a live run (6f.5), the stage audited, e.g. "editor_output". The run has
    no status yet, so none is stated; the events read are named by seq and hashed."""
    run_dir = Path(run_dir)
    ran = model_pass is not None and model_pass.get("status") == "ok"
    events, upto_seq, events_sha = events_prefix(run_dir)
    ring = load_ring(run_dir)
    topology = topology_of(events, ring)
    cast = cast_of(events, ring)
    status, outcome = run_status(events, ring)
    turns = segment_turns(events, topology)
    orders = {e["payload"]["round"]: e["payload"]["seat_order"]
              for e in events if e["type"] == "round_complete"}
    failed_keys = {turn_key(t["round"], t["seat"], t["figure"]) for t in turns
                   if turn_status(t)[0] != "contributed"}
    notices: dict[tuple[str, int | None], list[dict[str, Any]]] = {}
    for e in events:
        if e["type"] == "ring_notice":
            notices.setdefault((e["figure"], e.get("round")), []).append(e["payload"])

    reports = []
    for t in turns:
        checked = channels_checked(t, turns, orders, failed_keys)
        reports.append(_figure_turn_report(t, checked, notices.pop((t["figure"], t["round"]), [])))
    origin_counts = add_origins(events, topology, turns, reports, run_dir)
    by_key = {r["key"]: (t, r) for t, r in zip(turns, reports) if r["key"]}

    # Second-hand chains: listed where they start and where they end.
    chains_total: list[dict[str, Any]] = []
    for t, r in zip(turns, reports):
        for h in r.get("hits", []):
            if not _only_transcript(h["channels"]):
                continue
            paths = follow_chain(h["stems"], h["channels"], (t["round"], t["seat"]),
                                 {k: v[0] for k, v in by_key.items()})
            chain = {"term": h["term"], "surface": h["surface"], "at": r["key"], "paths": paths}
            r["chains"].append(chain)
            for origin in dict.fromkeys(p["hops"][-1] for p in paths):
                if origin in by_key and origin != r["key"]:
                    by_key[origin][1]["chains"].append(chain)
            chains_total.append(chain)

    figures: dict[str, list[dict[str, Any]]] = {fid: [] for fid in cast}
    for t, r in zip(turns, reports):
        figures.setdefault(t["figure"], []).append(r)
    orphan_notices = [{"figure": f, "round": rnd, "notices": ns}
                      for (f, rnd), ns in sorted(notices.items(), key=str)]

    signal_counts: dict[str, int] = {}

    def count(kind: str, n: int) -> None:
        if n:
            signal_counts[kind] = signal_counts.get(kind, 0) + n

    for r in reports:
        for kind, value in r.get("signals", {}).items():
            count(kind, int(value) if isinstance(value, bool) else len(value))
        for kind, group in r["registry_notices"].items():
            count(f"registry_notice:{kind}", len(group["notices"]))
        for reason, items in r["oracle_refusals"].items():
            count(f"oracle_refused:{reason}", len(items))
    ends: dict[str, int] = {}
    for c in chains_total:
        for p in c["paths"]:
            ends[p["end"]] = ends.get(p["end"], 0) + 1
    hard = sum(len(r.get("hard", [])) for r in reports)
    methods = sorted({r["reconciliation_method"] for r in reports if "reconciliation_method" in r})

    return {
        "schema_version": SCHEMA_VERSION,
        "run": {"run_id": events[0]["run_id"] if events else run_dir.name,
                "topology": topology, "cast": cast, "status": status, "outcome": outcome,
                "events_sha256": events_sha, "events_upto_seq": upto_seq,
                "ring_sha256": sha256_file(run_dir / "ring.json") if ring is not None else None,
                "method_version": METHOD_VERSION,
                **({"status": None, "audited_after": after} if after else {})},
        "figures": figures,
        "unassigned_registry_notices": orphan_notices,
        "run_level": {
            "hard_findings": hard,
            "figures_with_hard": [fid for fid, rs in figures.items()
                                  if any(r.get("hard") for r in rs)],
            "signals": dict(sorted(signal_counts.items())),
            "second_hand_chains": {"count": len(chains_total), "ends": dict(sorted(ends.items()))},
            "soft": model_pass["soft_count"] if ran else SOFT,
            "oracle_origins": origin_counts,
            "not_taken": [{"figure": t["figure"], "round": t["round"], "seat": t["seat"],
                           "status": r["status"], "failure_class": r.get("failure_class")}
                          for t, r in zip(turns, reports) if r["status"] != "contributed"],
        },
        "statements": {
            "self_limitation": STATEMENTS["self_limitation"],
            "coverage": STATEMENTS["coverage"],
            "method": {"reconciliation": methods or [RECONCILE_METHOD],
                       "report": STATEMENTS["method_report"]},
            **({} if ran else {"not_yet": STATEMENTS["not_yet"]}),
        },
        "model_pass": model_pass if model_pass is not None else {"status": "not_run"},
    }


def report_failed(events: list[dict[str, Any]]) -> bool:
    """The run tried for its own report and never made one (P10-J): a detective_error at the report or
    the whole step, and no detective_report. A convergence error alone is not this."""
    return (not any(e["type"] == "detective_report" for e in events)
            and any(e["type"] == "detective_error" and e["payload"].get("stage") in ("report", "step")
                    for e in events))


def serialise(report: dict[str, Any]) -> bytes:
    """The report's bytes: sorted keys, two-space indent, UTF-8, one trailing newline."""
    return (json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
