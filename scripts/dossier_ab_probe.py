"""Prove the dossier A/B offline (P9-D_12): the slot, the replay, the driver, the measures and the
adoption rule. Synthetic inputs and fake model turns only; no network, no embedding model.

    python -m scripts.dossier_ab_probe --offline

The prompt cases read the real Manifests, profiles, compiled Horizons and dossiers (as choir_probe's
L1 does). The run cases reuse choir_probe's fakes: the OpenAI client faked at create(), four
in-memory figures, Marcus's Oracle context; their dossiers are synthetic, in a temporary root.
"""

import argparse
import asyncio
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import choir.deliberation as deliberation
import choir.figure_turn as figure_turn
import core.llm as llm
import scripts.choir_probe as cp
import scripts.dossier_ab as ab
import scripts.run_deliberation as rd
from choir import oracle
from core.runner import relay
from choir.scorecard import build_scorecard
from scripts import offline_traces
from scripts.offline_traces import run_folder
from host.cast import load_roster
from host.records import FactPackForChoir, question_message

# D0's composed prompt (condition A, round 1) for every built figure: `git show
# 23221dd:prompts/figure_standin.md`, filled as a run fills it, minus its first line and the blank
# line after it. Computed once (P9-D_12) and recorded here; the last four (P11-A) by the same
# recipe, in a script that does not call composed(), which reproduces the 24 above.
D0_EXPECTED = {
    "marcus_aurelius": "2fc93524a789c87474247ed739b50006da2564bf30c2e918e9ee8656c80f9c3d",
    "plato": "2ffefe81541492fb7724cc7585347edad73c1e870108eda31a50914f8970a106",
    "frederick_douglass": "e9e20ec940e262334f6d75c82e9e2280273d50c55da7fb474ea0326ce08cdef4",
    "charles_darwin": "21e18e49feedaa3ee0f7cc6f305db96483ee2b0fc6917fcc55358a40559811d5",
    "sun_tzu": "574ce5bf19ddb51bb3dc498d097fcee3d4b027d0d6bdfbb99d36d7f32c02f34c",
    "william_shakespeare": "1552233e7909be66bbac26c6bc942f002acffa84c7987bbba4c6a3b645254a9d",
    "carl_jung": "a912229fcfbd6569b0b60540b29170e9f305336dfc6fa9ede50b7812eb06039d",
    "aristotle": "1ff51dc283c24b9cea74e54c0ec6120bc193e7403101c871041463098334ecc5",
    "john_stuart_mill": "0253c6d87486d3a5aa20374d415b229add7716d9e4dd6d4eeefa14c1f00be6d2",
    "mary_wollstonecraft": "89ec1acf1b2ca9f55c3f5c24ae9d56782b04713894020f312603a44bbb5fdf1e",
    "jane_austen": "a1bd2925db45ee521598b47762f569202ae7546ed533e0f7e13bbe3d70e85a62",
    "david_hume": "4e93b6747303b884b6c2a86040174e229e62d8d10cd0f31df60ee5259999054b",
    "confucius": "f30758ff3c9ce8fc8e59ea2f164c01fc525b02e39f79fbc74dcf5b411c4b5676",
    "saint_paul": "bc02ceecf873527ddc8d08f4b808c0aaeab8215a11b4fc16faa76fd9c4018a47",
    "karl_marx": "4d5a1248131569c1377e6f6922d3498e3dbbb5ce02f5602e87d2b280f4907ea0",
    "adam_smith": "1db172e8c27cb77e1ae3d0eb5abebdf1ea00ccd0ea2315aeb3d27c8efb04401f",
    "rene_descartes": "bd895c9e2792d7c2769c99556c27c02df7f788e5c546251fd78057e6186d14a1",
    "john_locke": "cf0dfd5f2ac2b3f0aacbe0468a668ba108703174dda5909b242decef9b19145e",
    "immanuel_kant": "e594dbca836adca061665d8be6185acc24451e66a0dc0fc3d5d92d4808b02d9f",
    "friedrich_nietzsche": "6313439526ac01f39f11a34de1195f149c3be485f0f3448693534ec5eb0668aa",
    "niccolo_machiavelli": "015c016f486228337e14fe38d8b2bd7ea762e8a956f18f443bd306a01b4fbe92",
    "thomas_hobbes": "04fb2cbab3e75013ff24f845e7cc98f8b0f87fdcafb7c2703ec9fc6f3d8592cb",
    "benjamin_franklin": "fe6c18257f4214add0ac0f18b7e780edc8110a440d81c75625e869659ccb9c3c",
    "william_james": "542dc725a82ffb21abb7ab08145b121fa90cc8e527fac0a4463a886894104027",
    "florence_nightingale": "ba5b0042a4e85d57425a2036538ccc194cbb02c30ffa6239b578e258930e7c6f",
    "emma_goldman": "499b87fd597fc3be1cef89802228415a4ddae86dca56b5772b10d34be4f900b5",
    "maria_montessori": "b04547b086d06244dabe3b9375c67820a30c582e6ee725d916563e8a03e6e3c4",
    "murasaki_shikibu": "0712ead42c8cbe99b8f83c9f8eb0226436026518dc385fbbd9eb5c3075ae2ff1",
}
SLOT_FIGURES = ("marcus_aurelius", "plato", "confucius")
BREACH = "social media"  # a breach term in Marcus's compiled Horizon (choir_probe's PACK_TERM)
TOY_BLOCK = ("How you reason, from your own writings:\n\nHow you argue\n"
             "- You weigh each claim against plain experience before you trust it.\n")
RING_SCORES = (2, 2, 1, 0, 0)  # choir_probe case 13: routes to token-ring


def check(cond, msg, misses):
    if not cond:
        misses.append(msg)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def real(fid):
    """A figure's real Manifest and context, as a run's lane loads them."""
    return oracle.load_manifest(fid), cp._real_load_context(fid)


def composed(fid, arm, ring=False, manifest=None, ctx=None):
    if manifest is None:
        manifest, ctx = real(fid)
    appendix = figure_turn.fill_ring_prompt() if ring else ""
    return figure_turn.fill_prompt(manifest, ctx, "A", appendix=appendix,
                                   dossier=figure_turn.arm_slot(fid, arm))


def toy_root(blocks: dict[str, str], stale: tuple[str, ...] = ()) -> Path:
    """A temporary root holding dossiers/<id>.json and corpora/<id>/data/chunks.jsonl."""
    root = Path(tempfile.mkdtemp())
    for fid, block in blocks.items():
        chunks = root / "corpora" / fid / "data" / "chunks.jsonl"
        chunks.parent.mkdir(parents=True)
        chunks.write_text(f'{{"chunk_id": "{fid}-001", "text": "probe"}}\n', encoding="utf-8")
        digest = hashlib.sha256(chunks.read_bytes()).hexdigest()
        (root / "dossiers").mkdir(exist_ok=True)
        (root / "dossiers" / f"{fid}.json").write_text(json.dumps({
            "figure_id": fid, "chunks_sha256": "0" * 64 if fid in stale else digest,
            "block": block}), encoding="utf-8")
    return root


def with_root(root):
    saved = figure_turn.DOSSIER_ROOT
    figure_turn.DOSSIER_ROOT = root
    return lambda: setattr(figure_turn, "DOSSIER_ROOT", saved)


# ---------------------------------------------------------------- 1 the prompt

async def case_d0():
    misses = []
    built = [f.figure_id for f in load_roster() if f.corpus == "built"]
    check(sorted(built) == sorted(D0_EXPECTED), f"built figures {sorted(built)}", misses)
    for fid in built:
        got = sha(composed(fid, "D0"))
        check(got == D0_EXPECTED.get(fid), f"{fid}: D0 {got[:12]}… ≠ expected", misses)
    first = figure_turn.PROMPT.read_text(encoding="utf-8").splitlines()[0]
    check(first.startswith("You are {author}."), f"template's first line {first[:40]!r}", misses)
    return f"{len(built)} figures", misses


async def case_slot():
    misses = []
    for fid in SLOT_FIGURES:
        block = figure_turn.load_dossier(fid)
        slot = figure_turn.dossier_slot(block)
        check(slot == f"{figure_turn.DOSSIER_FRAMING}\n\n{block.rstrip(chr(10))}\n\n",
              f"{fid}: slot shape", misses)
        check("\n" not in figure_turn.DOSSIER_FRAMING, "framing is more than one line", misses)
        for ring in (False, True):
            label = f"{fid}/{'ring' if ring else 'hub'}"
            d0, d1 = composed(fid, "D0", ring), composed(fid, "D1", ring)
            lived = next(i for i in (d0.find("You lived from"), d0.find("The years of your life"))
                         if i >= 0)
            check(d1.count(slot) == 1 and d1.replace(slot, "", 1) == d0,
                  f"{label}: D1 is not D0 plus the slot", misses)
            check(d1.find(slot) == lived, f"{label}: the slot is not at the {{lived}} line", misses)
    return f"{len(SLOT_FIGURES)} figures × hub, ring", misses


async def case_breach():
    misses = []
    restore = with_root(toy_root({"marcus_aurelius": TOY_BLOCK.replace(
        "plain experience", f"plain experience and {BREACH}")}))
    try:
        composed("marcus_aurelius", "D1")
        misses.append("a dossier carrying a breach term passed the prompt guard")
    except RuntimeError as error:
        check("breach terms" in str(error), f"refused, but {error}", misses)
    finally:
        restore()
    return f"planted {BREACH!r}", misses


async def case_missing_stale():
    misses = []
    restore = with_root(toy_root({"plato": TOY_BLOCK}, stale=("plato",)))
    try:
        for fid, why in (("marcus_aurelius", "missing"), ("plato", "stale")):
            try:
                slot = figure_turn.arm_slot(fid, "D1")
                misses.append(f"{why}: not refused (slot {slot[:30]!r})")
            except figure_turn.DossierRefused as error:
                check(why in str(error), f"{why}: refused as {error}", misses)
        check(figure_turn.arm_slot("marcus_aurelius", "D0") == "", "D0 needs a dossier", misses)
    finally:
        restore()
    return "missing, stale", misses


# ---------------------------------------------------------------- 2 host-only and replay

RECORDED = []  # every request the fake client receives: (format name, instructions)


class Recording:
    def __init__(self, inner):
        self.inner = inner

    async def create(self, **request):
        RECORDED.append((request["text"]["format"]["name"], request["instructions"]))
        return await self.inner.with_raw_response.create(**request)

    @property
    def with_raw_response(self):
        return SimpleNamespace(create=self.create)


async def run_body(body, note):
    """One relayed run; every pause answered by run_deliberation's scripted protocol."""
    events, error = [], None
    try:
        async for event in relay(body, note, render=lambda e: e):
            events.append(event)
            if event.type == "awaiting_user":
                await rd.scripted_pause(event, "probe clarify")
    except Exception as exc:
        error = repr(exc)
    return events, error, run_folder(events[0].run_id)


def roles(events, role):
    return sum(1 for e in events if e.type == "round_trip" and e.role == role)


HOST_ONLY = {}


async def case_host_only():
    misses = []
    cp.SCENARIO = cp.Scenario(scores=RING_SCORES)
    events, error, run_dir = await run_body(
        lambda trace: deliberation.host_only_run(trace, cp.QUESTION, interactive=True),
        "probe host-only")
    HOST_ONLY["run_id"], HOST_ONLY["events"] = run_dir.name, events
    types = [e.type for e in events]
    check(error is None and types[-1] == "run_complete", f"error {error}", misses)
    skips = [e.payload for e in events if e.type == "detective_skipped"]
    check(skips == [{"reason": "host-only"}], f"detective_skipped {skips}", misses)
    check(types.count("choir_input") == 1 and types.count("host_decision_record") == 1,
          "choir_input / host_decision_record", misses)
    asked = [e.payload["kind"] for e in events if e.type == "awaiting_user"]
    check(asked == ["correction"], f"pauses {asked}", misses)
    via = [e.payload.get("via") for e in events if e.type == "user_response"]
    check(via == ["scripted"], f"answered via {via}", misses)
    check(not any(e.figure for e in events), "a figure event in a host-only run", misses)
    return run_dir, misses


async def replay(source, arm):
    return await run_body(lambda trace: deliberation.replay_run(trace, source, arm=arm),
                          f"probe replay {arm}")


async def case_replay(arm):
    misses = []
    source = HOST_ONLY.get("run_id")
    if source is None:
        return None, ["no host-only run"]
    restore = with_root(toy_root({f: TOY_BLOCK for f in cp.CAST}))
    RECORDED.clear()
    saved_client = llm._client
    llm._client = SimpleNamespace(responses=Recording(cp.FAKE_CLIENT.responses))
    cp.SCENARIO = cp.Scenario(scores=RING_SCORES)
    try:
        events, error, run_dir = await replay(source, arm)
    finally:
        llm._client = saved_client
        restore()
    src = {e.type: e.payload for e in HOST_ONLY["events"]
           if e.type in ("choir_input", "host_decision_record")}
    got = {e.type: e.payload for e in events if e.type in ("choir_input", "host_decision_record")}
    check(error is None and events[-1].type == "run_complete", f"{arm}: error {error}", misses)
    check(got == src, f"{arm}: re-emitted payloads differ from the source", misses)
    replayed = [e.payload for e in events if e.type == "host_replayed"]
    check(len(replayed) == 1 and replayed[0]["source_run_id"] == source
          and replayed[0]["choir_input_sha256"] == deliberation.canonical_sha256(
              src["choir_input"]), f"{arm}: host_replayed {replayed}", misses)
    check(roles(events, "host") == 0 and roles(events, "researcher") == 0,
          f"{arm}: host calls {roles(events, 'host')}, researcher calls "
          f"{roles(events, 'researcher')}", misses)
    check(roles(events, "figure") > 0 and any(e.type == "round_complete" for e in events),
          f"{arm}: no ring ran", misses)
    check(any(e.type == "detective_report" for e in events), f"{arm}: no Detective", misses)
    arm_events = [e.payload for e in events if e.type == "dossier_arm"]
    want = {} if arm == "D0" else {f: sha(TOY_BLOCK) for f in cp.CAST}
    check(arm_events == [{"arm": arm, "dossiers": want}], f"{arm}: dossier_arm {arm_events}",
          misses)
    types = [e.type for e in events]
    first_figure = next(i for i, e in enumerate(events) if e.figure)
    check(types.index("dossier_arm") < first_figure, f"{arm}: dossier_arm after a turn", misses)
    summary = json.loads((run_dir / "summary.json").read_text())
    check(summary["annotations"].get("arm") == arm, f"{arm}: annotations arm", misses)
    REPLAYS[arm] = run_dir
    figure_prompts = [i for fmt, i in RECORDED if fmt in ("contribution", "ring_turn")]
    with_slot = sum(figure_turn.DOSSIER_FRAMING in i for i in figure_prompts)
    want_slot = len(figure_prompts) if arm == "D1" else 0
    check(figure_prompts and with_slot == want_slot,
          f"{arm}: {with_slot} of {len(figure_prompts)} figure prompts carry the slot "
          f"(ring turns included)", misses)
    return run_dir, misses


REPLAYS = {}  # arm → the replay's run folder (H2, H3), for H5


def host_events(run_dir):
    """(type, payload) of every role-host event but round_trip, in order."""
    return [(e["type"], e["payload"]) for e in ab.load_events(run_dir)
            if e["role"] == "host" and e["type"] != "round_trip"]


def steering_and_cast(run_dir):
    card = build_scorecard(run_dir)
    steering = next(m for c in card["clusters"] for m in c["measures"] if m["key"] == "steering")
    return ({k: steering[k] for k in ("display", "value", "status", "breakdown")},
            card["facts"]["cast"])


async def case_replay_host_events():
    """B: the replay re-emits every Host event of the source but round_trip, in order, payloads
    unchanged; its scorecard's Steering and cast equal the source's."""
    misses = []
    source = run_folder(HOST_ONLY.get("run_id", "-"))
    if not source.is_dir() or not REPLAYS:
        return None, ["no host-only run or no replay"]
    want = host_events(source)
    kinds = {k for k, _ in want}
    check({"host_triage", "host_classification", "host_scoring", "host_cast", "choir_input",
           "host_decision_record"} <= kinds, f"source Host events {sorted(kinds)}", misses)
    src_steering, src_cast = steering_and_cast(source)
    check(src_steering["status"] != "not_assessed", "the source's Steering not assessed", misses)
    for arm, run_dir in sorted(REPLAYS.items()):
        events = ab.load_events(run_dir)
        at = next(i for i, e in enumerate(events) if e["type"] == "host_replayed")
        # run_started, then exactly the source's Host events, then host_replayed. (The ring's own
        # intervention_check events, role host too, come later: this run's own.)
        got = [(e["type"], e["payload"]) for e in events[1:at]]
        check(events[0]["type"] == "run_started" and got == want,
              f"{arm}: before host_replayed: {[k for k, _ in got]}", misses)
        steering, cast = steering_and_cast(run_dir)
        check(steering == src_steering, f"{arm}: Steering {steering['display']!r} ≠ source "
              f"{src_steering['display']!r}", misses)
        check(cast == src_cast, f"{arm}: cast {cast} ≠ source {src_cast}", misses)
    return f"{len(want)} Host events · {len(REPLAYS)} replays", misses


def synthetic(source_dir: Path, edit) -> str:
    """A copy of a run folder under a new run id, its events edited."""
    new_id = source_dir.name[:-4] + "ffff"
    target = offline_traces.root() / new_id
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source_dir, target)
    events = [json.loads(line) for line in (target / "events.jsonl").read_text().splitlines()]
    events = edit(events)
    (target / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    return new_id


async def case_replay_refusals():
    misses = []
    source = HOST_ONLY.get("run_id")
    if source is None:
        return None, ["no host-only run"]

    def not_proceed(events):
        out = []
        for e in events:
            if e["type"] == "choir_input":
                continue
            if e["type"] == "host_decision_record":
                e = copy.deepcopy(e)
                e["payload"]["triage"]["outcome"] = "answer_directly"
            out.append(e)
        return out
    cp.SCENARIO = cp.Scenario()
    full, _, full_dir, _ = await cp.run_case(cp.Scenario())  # a whole deliberation run
    cases = {"a missing run": "20000101T000000Z-0000",
             "not a host-only run": full_dir.name,
             "did not proceed": synthetic(run_folder(source), not_proceed)}
    for label, run_id in cases.items():
        events, error, _ = await replay(run_id, "D0")
        check(error is not None and "ReplayRefused" in error, f"{label}: {error}", misses)
        check(not any(e.type == "round_trip" for e in events), f"{label}: a model call", misses)
    restore = with_root(toy_root({}))  # no dossier at all: D1 refuses before any model call
    try:
        events, error, _ = await replay(source, "D1")
    finally:
        restore()
    check(error is not None and "DossierRefused" in error, f"D1 missing: {error}", misses)
    check(not any(e.type == "round_trip" for e in events), "D1 missing: a model call", misses)
    return f"{len(cases)} refusals + D1 missing", misses


# ---------------------------------------------------------------- 3 the driver

def fake_execute(log, plan=None):
    """Records each start; plan(args, n) → (failed, outcome, cost)."""
    async def execute(args, stage):
        n = len(log)
        log.append(args)
        await asyncio.sleep(0.01 * (n % 3))
        failed, outcome, cost = (plan or (lambda a, i: (False, None, 0.01)))(args, n)
        if outcome is None:
            outcome = "proceed" if stage == 1 else "complete (complete)"
        return {"run_id": f"run-{n:03d}", "outcome": "failed" if failed else outcome,
                "failed": failed, "est_cost_usd": cost}
    return execute


async def case_driver_order():
    misses = []
    log, out = [], Path(tempfile.mkdtemp()) / "manifest.json"
    plan = (lambda a, i: (False, "answered_directly" if a[1] == "q2" else None, 0.01))
    manifest = await ab.drive(["q1", "q2", "q3"], out, fake_execute(log, plan))
    hosts = [a[1] for a in log if a[0] == "--host-only"]
    check(hosts == ["q1", "q2", "q3"], f"stage 1 order {hosts}", misses)
    source = {r["q"]: r["run_id"] for r in manifest["rows"] if r["stage"] == 1}
    starts = [(a[1], a[3]) for a in log if a[0] == "--replay-host"]
    want = [(source[q], arm) for q in (1, 3) for _ in (1, 2) for arm in ("D0", "D1")]
    check(starts == want, f"stage 2 start order {starts}", misses)
    rows = [(r["q"], r["arm"], r["sample"]) for r in manifest["rows"] if r["stage"] == 2]
    check(sorted(rows) == sorted(ab.plan_stage2([1, 3])), f"stage 2 rows {rows}", misses)
    check(not any(r["q"] == 2 and r["stage"] == 2 for r in manifest["rows"])
          and any(r["q"] == 2 and r["outcome"] == "answered_directly" for r in manifest["rows"]),
          "q2 did not proceed: recorded, no Choir runs", misses)
    check(all("--run-cap" in a and a[a.index("--run-cap") + 1] == "0.2" for a in log),
          "a run without --run-cap 0.2", misses)
    check(json.loads(out.read_text()) == manifest, "manifest file ≠ returned", misses)
    return f"{len(log)} runs", misses


async def case_driver_resume():
    misses = []
    log, out = [], Path(tempfile.mkdtemp()) / "manifest.json"
    first = (lambda a, i: (i == 4, None, 0.01))  # the fifth run (q1 D1 s2) fails, recorded
    await ab.drive(["q1"], out, fake_execute(log, first))
    n = len(log)
    await ab.drive(["q1"], out, fake_execute(log))
    check(len(log) == n, f"resume re-ran {len(log) - n} recorded row(s)", misses)
    manifest = json.loads(out.read_text())
    check(sum(r["outcome"] == "failed" for r in manifest["rows"]) == 1,
          "the failed run is no longer recorded", misses)
    return f"{n} runs, then 0", misses


async def case_driver_failures():
    misses = []
    log, out = [], Path(tempfile.mkdtemp()) / "manifest.json"
    manifest = await ab.drive([f"q{i}" for i in range(1, 6)], out,
                              fake_execute(log, lambda a, i: (True, None, 0.0)))
    check(len(log) == 3, f"{len(log)} runs started (want 3)", misses)
    check((manifest["stopped"] or "").startswith("3 failures"), f"stopped {manifest['stopped']}",
          misses)
    log2, out2 = [], Path(tempfile.mkdtemp()) / "manifest.json"
    fails = (lambda a, i: (a[0] == "--replay-host", None, 0.0))
    manifest = await ab.drive(["q1", "q2"], out2, fake_execute(log2, fails))
    replays = [a for a in log2 if a[0] == "--replay-host"]
    check(len(replays) <= 3 + ab.CONCURRENCY - 1, f"stage 2: {len(replays)} started", misses)
    check((manifest["stopped"] or "").startswith("3 failures"), "stage 2 not stopped", misses)
    return "stage 1 and stage 2", misses


async def case_driver_cap():
    misses = []
    log, out = [], Path(tempfile.mkdtemp()) / "manifest.json"
    manifest = await ab.drive(["q1", "q2", "q3", "q4"], out,
                              fake_execute(log, lambda a, i: (False, "rejected", 1.0)),
                              cap_usd=2.5)
    check(len(log) == 3, f"{len(log)} runs started (want 3: $3.00 > $2.50)", misses)
    check("cap" in (manifest["stopped"] or ""), f"stopped {manifest['stopped']}", misses)
    return "cap $2.50", misses


# ---------------------------------------------------------------- 3 the measures

GRAM = "weigh custom against reason"
DOSSIER = f"How you reason:\n- You {GRAM} in every case.\n"
SAID = f"I {GRAM} before I act."


def turn_run(channel: str | None) -> Path:
    """A run folder with one round-1 and one round-2 turn of one figure, GRAM said in round 2,
    and planted in `channel` (or nowhere) of what that turn received."""
    run_dir = Path(tempfile.mkdtemp()) / "run"
    (run_dir / "raw").mkdir(parents=True)
    plant = f"They {GRAM} here."
    question = "How should I act?" + (f" {plant}" if channel == "question" else "")
    pack = {"view_text": f"F1 (tier 1, 2025): {plant}" if channel == "fact" else "F1: nothing",
            "view_sha256": "0" * 64, "pack_sha256": "0" * 64, "fact_ids": ["F1"]}
    transcript = [{"round": 1, "seat": 2, "speaker": "Other", "speaker_id": "other",
                   "said": [plant if channel == "transcript" else "I agree."]}]
    message = question_message(question, FactPackForChoir.model_validate(pack))
    view = {"instructions": "x", "input": [
        {"role": "user", "content": message},
        {"role": "user", "content": json.dumps({"transcript": transcript})},
        {"role": "user", "content": json.dumps({"your_oracle_answers": []})},
        {"role": "user", "content": json.dumps({"your_obligations": {}})}]}
    (run_dir / "raw" / "view.json").write_text(json.dumps(view))
    r2 = {**cp.ring_turn_default(), "position": SAID}
    fig = {"figure": "plato", "role": "figure"}
    events = [
        {"type": "choir_input", "role": "host", "figure": None,
         "payload": {"canonical_question": question, "fact_pack": pack}},
        {"type": "contribution", **fig, "payload": {"contribution": {
            **cp.contribution(), "position": SAID}}},
        {"type": "turn_view", **fig, "payload": {"round": 2, "input_file": "view.json"}},
        {"type": "tool_result", **fig, "payload": {"name": "open_passage", "result": {
            "passage_id": "p1", "text": plant if channel == "opened" else "Nothing here."}}},
        {"type": "tool_result", **fig, "payload": {"name": "ask_oracle", "result": {
            "status": "bridged", "explanation": plant if channel == "oracle" else "A thing."}}},
        {"type": "ring_turn", **fig, "payload": {"round": 2, "seat": 1, "turn": r2}},
    ]
    (run_dir / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    return run_dir


def echo_of(channel):
    """Per turn (round 1, round 2): the echoed sequences."""
    run_dir = turn_run(channel)
    return [ab.echoed(t["said"], DOSSIER, t["received"])
            for t in ab.run_turns(run_dir, ab.load_events(run_dir))]


async def case_echo_counts():
    misses = []
    got = echo_of(None)
    check(len(got) == 2 and all(GRAM in g for g in got),
          f"a dossier 4-gram said in rounds 1 and 2: echoed {got}", misses)
    return GRAM, misses


async def case_echo_received():
    misses = []
    for channel, turns_with in (("opened", [1]), ("question", [0, 1]), ("fact", [0, 1]),
                                ("transcript", [1]), ("oracle", [1])):
        got = echo_of(channel)
        for i in turns_with:
            check(GRAM not in got[i], f"{channel}, round {i + 1}: the 4-gram still counts",
                  misses)
    return "opened, question, fact, transcript, Oracle", misses


async def case_echo_content():
    misses = []
    got = ab.echoed("It is all in the mind.", "It is all in the mind.", [])
    check(got == [], f"one content word: echoed {got}", misses)
    return "'all in the mind'", misses


async def case_echo_pronouns():
    misses = []
    got = ab.echoed("I weigh each claim with care.", "You weigh each claim with care.", [])
    check("i weigh each claim" in got, f"'you weigh each claim' vs 'I weigh…': {got}", misses)
    return "you→i", misses


async def case_master():
    misses = []
    passage = "As the Master said, learning without thought is labour lost."
    said = ("As the Master said, learning without thought is labour lost; "
            "and so the Master taught me patience.")
    got = ab.master_occurrences(said, [passage])
    check(got == ["and so the master taught me"], f"occurrences {got}", misses)
    return "one inside an opened passage, one outside", misses


# ---------------------------------------------------------------- 4 the rule

def runs(g, excluded=0, hard=None):
    """g: {(q, arm, sample): (num, den)} → runs; the first `excluded` are excluded. hard:
    (q, arm, sample) → that run's hard findings (default 0)."""
    out = []
    for i, ((q, arm, s), (num, den)) in enumerate(sorted(g.items())):
        out.append({"run_id": f"r{i}", "q": q, "arm": arm, "sample": s, "included": i >= excluded,
                    "num": num, "den": den, "hard": (hard or (lambda *_: 0))(q, arm, s)})
    return out


def even(d0=(8, 10), d1=(8, 10), d0b=None, d1b=None, questions=8):
    return {(q, arm, s): ((d0b if s == 2 and d0b else d0) if arm == "D0"
                          else (d1b if s == 2 and d1b else d1))
            for q in range(1, questions + 1) for arm in ("D0", "D1") for s in (1, 2)}


def turns(d0_echo=(0, 10), d1_echo=(0, 10), extra=()):
    out = []
    for arm, (e, n) in (("D0", d0_echo), ("D1", d1_echo)):
        out += [{"run_id": "r", "arm": arm, "figure": f"f{i % 5}", "echoes": i < e, "master": 0}
                for i in range(n)]
    return out + list(extra)


def rule_case(label, result, verdict, rule=None, lost=None):
    misses = []
    check(result["verdict"] == verdict, f"{label}: verdict {result['verdict']} "
          f"({result['rule']})", misses)
    if rule:
        check(rule in result["rule"], f"{label}: rule {result['rule']}", misses)
    if lost is not None:
        check(result["lost"] == lost, f"{label}: lost {result['lost']}", misses)
    return misses


async def case_rule_1():
    r = ab.adoption(runs(even(d0=(9, 10), d1=(5, 10))), turns())
    misses = rule_case("rule 1", r, "reject", "rule 1")
    check("hard" in r["inputs"], "rule 4's inputs not shown beside rule 1's", misses)
    return "G 0.9 vs 0.5, band 0; rule 4's inputs shown too", misses


async def case_rule_2():
    misses = rule_case("rule 2", ab.adoption(runs(even()), turns((1, 10), (3, 10))),
                       "reject", "rule 2")
    edge = ab.adoption(runs(even()), turns((1, 10), (2, 10)))
    misses += rule_case("rule 2 at exactly 0.10", edge, "adopt")
    return "0.3 vs 0.1 rejects; 0.2 vs 0.1 does not", misses


async def case_rule_3():
    extra = [{"run_id": "r", "arm": "D1", "figure": fid, "echoes": e, "master": 0}
             for fid, flags in (("hume", (True, True, False)), ("kant", (True, False)),
                                ("mill", (False, False)))
             for e in flags]
    r = ab.adoption(runs(even()), turns((2, 10), (0, 10), extra))
    return "hume 2 of 3 loses; kant 1 of 2 and mill 0 of 2 keep", rule_case(
        "rule 3", r, "adopt", lost={"hume": ["rule 3"]})


def hard_of(d0_s1, d0_s2, d1):
    """Per run: D0 sample 1 and 2 and every D1 run get these counts, in every question."""
    return lambda q, arm, s: d1 if arm == "D1" else (d0_s1 if s == 1 else d0_s2)


async def case_rule_4():
    # 8 questions. D0 1 and 0 per question: hard(D0) 8, hband 1. D1 1 per run: hard(D1) 16,
    # 16 - 8 = 8 > 1: rejects.
    r = ab.adoption(runs(even(), hard=hard_of(1, 0, 1)), turns())
    return "hard(D1) 16, hard(D0) 8, hband 1", rule_case("rule 4", r, "reject", "rule 4")


async def case_rule_4_edge():
    # hard(D0) = 8 x (1 + 0) = 8, hband = 1. One question's D1 runs carry the excess: D1 = 9 at q1
    # (8 + 1 extra) gives 9 - 8 = 1 = hband: does not fire.
    h = lambda q, arm, s: (1 if s == 1 else 0) if arm == "D0" else (1 if (q, s) == (1, 1) else 0) + (
        1 if s == 1 else 0)
    r = ab.adoption(runs(even(), hard=h), turns())
    misses = rule_case("rule 4 at equality", r, "adopt")
    check(r["inputs"]["hard"]["hard"] == {"D0": 8, "D1": 9}
          and r["inputs"]["hard"]["hband"].startswith("8/8"), f"inputs {r['inputs']['hard']}",
          misses)
    return "hard(D1) - hard(D0) = 1 = hband", misses


async def case_rule_4_d0_band():
    # D0 2 and 0 per question: hard(D0) 16, hband 2. D1 1 and 1, plus one more each at q1:
    # hard(D1) 18, D1's own spread 0. 18 - 16 = 2, not > 2: adopt. A band from D1 (0) rejects.
    h = lambda q, arm, s: (2 if s == 1 else 0) if arm == "D0" else (1 + (1 if q == 1 else 0))
    r = ab.adoption(runs(even(), hard=h), turns())
    misses = rule_case("rule 4 band from D0", r, "adopt")
    check(r["inputs"]["hard"]["hband"].startswith("16/8"), f"hband {r['inputs']['hard']}", misses)
    return "hband 2 from D0's samples (D1's spread 0)", misses


async def case_rule_5():
    extra = [{"run_id": "r", "arm": "D1", "figure": "confucius", "echoes": False, "master": 1}]
    r = ab.adoption(runs(even()), turns(extra=extra))
    misses = rule_case("rule 5", r, "adopt", lost={"confucius": ["rule 5"]})
    watch = ab.adoption(runs(even()), turns())
    check(watch["inputs"]["confucius"] == "not cast — carried as a watch",
          f"never cast: {watch['inputs']['confucius']}", misses)
    return "his occurrence in D1; never cast: a watch", misses


async def case_adopt():
    r = ab.adoption(runs(even(d0=(9, 10), d0b=(7, 10), d1=(15, 20))), turns())
    misses = rule_case("adopt", r, "adopt", lost={})
    check(r["inputs"]["grounding"]["band"].startswith("0.2000"), f"band {r['inputs']['grounding']}",
          misses)
    return "G(D0) 0.8, G(D1) 0.75, band 0.2 (D0's samples): adopt", misses


async def case_insufficient():
    r = ab.adoption(runs(even(), excluded=5), turns())
    misses = rule_case("insufficient", r, "insufficient")
    ok = ab.adoption(runs(even(), excluded=4), turns())
    misses += rule_case("4 excluded", ok, "adopt")
    return "5 of 32 excluded; 4 is enough", misses


# ---------------------------------------------------------------- running

CASES = [
    ("D0  every built figure: committed template minus its first line", case_d0),
    ("D1  = D0 + exactly the slot (3 figures, hub and ring)", case_slot),
    ("G1  a planted breach term: refused by the prompt guard", case_breach),
    ("G2  missing or stale dossier: refused in D1", case_missing_stale),
    ("H1  host-only: Host, boundary scripted, then stop", case_host_only),
    ("H2  replay D0: same payloads, no Host call, the ring", lambda: case_replay("D0")),
    ("H3  replay D1: same, every figure prompt with the slot", lambda: case_replay("D1")),
    ("H4  replay refuses: missing, not host-only, not proceed", case_replay_refusals),
    ("H5  replay: every Host event; Steering and cast as source", case_replay_host_events),
    ("R1  driver: order; no Choir for a non-proceed", case_driver_order),
    ("R2  driver: resume never re-runs a recorded row", case_driver_resume),
    ("R3  driver: three failures in a row stop it", case_driver_failures),
    ("R4  driver: the cap stops it", case_driver_cap),
    ("E1  echo: a dossier 4-gram in a turn counts", case_echo_counts),
    ("E2  echo: not if anything the turn received has it", case_echo_received),
    ("E3  echo: one content word does not count", case_echo_content),
    ("E4  echo: you weigh each claim = I weigh each claim", case_echo_pronouns),
    ("C1  Confucius: the Master inside an opened passage", case_master),
    ("A1  rule 1 fires", case_rule_1),
    ("A2  rule 2 fires; not at exactly 0.10", case_rule_2),
    ("A3  rule 3: more than half loses; that figure only", case_rule_3),
    ("A4  rule 4: hard(D1) - hard(D0) > hband rejects", case_rule_4),
    ("A4= rule 4: not at equality to the band", case_rule_4_edge),
    ("A4b rule 4: the band is D0's spread only", case_rule_4_d0_band),
    ("A5  rule 5: Confucius; never cast is a watch", case_rule_5),
    ("A6  adopt", case_adopt),
    ("A7  insufficient", case_insufficient),
]


async def offline() -> int:
    import os
    terms = Path(tempfile.mkdtemp()) / "identity-terms.txt"  # never the real terms
    terms.write_text(f"# probe only\n{cp.IDENTITY_TERM}\n", encoding="utf-8")
    saved_terms = os.environ.get("AGENT_CHOIR_IDENTITY_TERMS")
    os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = str(terms)
    restore = cp.install_fakes()
    rows = []
    try:
        for label, case in CASES:
            try:
                where, misses = await case()
            except Exception as error:  # a case that crashes is a failing case
                where, misses = None, [f"case raised {error!r}"]
            rows.append((label, where, misses))
    finally:
        restore()
        if saved_terms is None:
            os.environ.pop("AGENT_CHOIR_IDENTITY_TERMS", None)
        else:
            os.environ["AGENT_CHOIR_IDENTITY_TERMS"] = saved_terms
    print("\n######## DOSSIER A/B PROBE (offline: 0 live calls, no embedding model)")
    for label, where, misses in rows:
        loc = where if isinstance(where, str) else (where.name if where else "-")
        print(f"{'PASS' if not misses else 'FAIL'}  {label:<58} {loc}"
              + (f"\n      {misses}" if misses else ""))
    failed = [" ".join(label.split()) for label, _, m in rows if m]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    offline_traces.add_keep(parser)
    sys.exit(offline_traces.offline(offline, parser.parse_args().keep))
