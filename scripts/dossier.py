"""Persona Dossiers (Decisions O75): sample a figure's own passages, compose the writer's input,
check the writer's claims, and render the verified claims into one block.

    python -m scripts.dossier sample <figure_id>            # offline: corpora/<id>/data/dossier_sample.json
    python -m scripts.dossier compose <figure_id> [--show]  # offline: guard 1; --show writes _tmp/dossier-<id>-input.txt
    python -m scripts.dossier write <figure_id>             # LIVE (stage 2 only): one dossier_writer call
    python -m scripts.dossier check <figure_id> [file]      # offline: rules 1-8 on the writer's claims
    python -m scripts.dossier packet <figure_id>            # offline: _tmp/dossier-<id>-packet.md, for the blind verifier
    python -m scripts.dossier render <figure_id> <verdicts.json>   # offline: dossiers/<id>.json
    python -m scripts.dossier --selftest                    # offline, toy data in a temp directory

A dossier is built from claims about the figure's own passages. The writer sees a fixed sample with
names and multi-word titles redacted; every claim cites the passages that show it; code checks every
claim (check); a blind verifier cuts what its passages do not support; the kept claims are rendered
into one block. Sample and raw files hold corpus text, so they live in corpora/<id>/data/
(gitignored). A committed dossier holds claims and chunk ids, never passage text.

What a chunk's unit is: its `unit` field where it has one (Jung), else its `book`. Where the
Manifest records units (chronology.units), that value is a Manifest unit id and its date is the
unit's; where it records none, the unit id is "<work>/<book>" and the passage is undated.

Every guard recomputes the roster's name stems and the figure's titles from the roster and the
Manifest; none trusts the lists a sample file records (O68).
"""

import argparse
import asyncio
from functools import partial
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unicodedata

from choir.oracle import identity_stems, load_manifest
from epistemic import horizon
from host.cast import load_roster
from retrieval.bm25 import analyse

REPO = Path(__file__).resolve().parent.parent
PROMPT = REPO / "prompts" / "dossier_writer.md"

RULE = (
    "Dossier sample rule (Decisions O75; amended 2026-12-14). Eligible: a figure's chunks of at "
    "least 40 words. N = min(60, eligible). A chunk's work is its `work` field; its unit is its "
    "`unit` field where present, else its `book`; where the Manifest records no units, the unit "
    "id is <work>/<book>. A unit's date is its Manifest date; units sort by date (year, then the "
    "date as written; undated units last), then by unit id. N is shared across works in "
    "proportion to each work's eligible chunks, by largest remainder (ties by work name). When N "
    "is at least the number of works, every work gets at least 1: a work given 0 takes 1 from the "
    "work with the largest share (ties by work name); otherwise the N largest works get 1 each "
    "(ties by work name). Within a work its units are in date order; if the work's share n is at "
    "most its number of units U, the units at positions floor(i * U / n), i = 0..n-1, give one "
    "passage each; otherwise passages are taken round-robin over the work's units, one per unit "
    "per pass. Within a unit the order is SHA-256(seed + chunk_id), where seed = SHA-256 of this "
    "rule's text and the figure id. The passages are then ordered by date, then by work (in "
    "corpus order), then by position in the corpus, and numbered P001 to P0NN in that order."
)
RULE_SHA256 = hashlib.sha256(RULE.encode("utf-8")).hexdigest()
MIN_WORDS, MAX_N = 40, 60
NAME, WORK = "[name]", "[work]"
READING_HEADER = "How to read these passages:"
SECTIONS = ("logos", "ethos", "pathos", "development", "tensions")
COUNTS = {"logos": (0, 5), "ethos": (0, 5), "pathos": (0, 5), "development": (0, 3),
          "tensions": (0, 3)}
MIN_CLAIMS = 6  # in all (Fix 2): an empty section is an honest answer
HEADINGS = {"logos": "How you argue", "ethos": "When you are challenged",
            "pathos": "How you speak", "development": "How you changed",
            "tensions": "Where you pull against yourself"}
BLOCK_HEADING = "How you reason, from your own writings:"
MAX_CLAIM_WORDS, MAX_BLOCK_WORDS = 40, 600
VERDICTS = ("supported", "partial", "unsupported")
COST_CAP_USD = 0.50
# The same word shape as the Oracle's redaction (choir/oracle.py _WORD).
_WORD = re.compile(r"[^\W\d_]+(?:['’‘][^\W\d_]+)*")
_YEAR = re.compile(r"\b\d{4}\b|\bBCE\b|\bCE\b")
_DATE_YEAR = re.compile(r"(-?\d+)(?:-\d{2}(?:-\d{2})?)?")
# A sentence break inside a claim: a terminator, optional closing marks, space, then more text.
_SENTENCE_BREAK = re.compile(r"[.!?][\"'’”)\]]*\s+\S")

TEXT_FORMAT = {
    "type": "json_schema", "name": "dossier_claims", "strict": True,
    "schema": {
        "type": "object",
        "properties": {"claims": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "string"},
                           "section": {"type": "string", "enum": list(SECTIONS)},
                           "text": {"type": "string"},
                           "passages": {"type": "array", "items": {"type": "string"}}},
            "required": ["id", "section", "text", "passages"],
            "additionalProperties": False}}},
        "required": ["claims"], "additionalProperties": False,
    },
}


class DossierError(Exception):
    """A refusal or a failed rule; the message names what failed."""


# ---- shared ------------------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def dump(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def paths(root: Path, figure_id: str) -> dict:
    data = root / "corpora" / figure_id / "data"
    return {"manifest": root / "corpora" / figure_id / "manifest.json",
            "chunks": data / "chunks.jsonl", "sample": data / "dossier_sample.json",
            "raw": data / "dossier_raw.json",
            "compiled": horizon.compiled_path(root / "horizons", figure_id),
            "input": root / "_tmp" / f"dossier-{figure_id}-input.txt",
            "packet": root / "_tmp" / f"dossier-{figure_id}-packet.md",
            "dossier": root / "dossiers" / f"{figure_id}.json"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def name_stems() -> set[str]:
    """Every roster figure's name stems (choir.oracle.identity_stems), recomputed each call from
    the real roster and Manifests, never read from a sample file."""
    stems = set().union(*(identity_stems(load_manifest(f.figure_id), f.figure_id)
                          for f in load_roster() if f.corpus == "built"))
    return stems | {fold(stem) for stem in stems}  # "niccolò" also as "niccolo" (Fix 3)


def title_lists(manifest: dict) -> tuple[list[str], list[str]]:
    """(multi-word title phrases, single-word titles) from included_works: each entry split at
    its first parenthesis or comma. Phrases longest first, so a longer title wins an overlap."""
    phrases, singles = [], []
    for entry in manifest["included_works"]:
        title = re.split(r"[(,]", entry, maxsplit=1)[0].strip()
        bucket = phrases if len(title.split()) >= 2 else singles
        if title and title not in bucket:
            bucket.append(title)
    return sorted(phrases, key=lambda t: (-len(t), t)), singles


def _phrase(title: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(title) + r"(?!\w)")


def fold(word: str) -> str:
    """The word's letters without combining marks (NFKD, combining characters dropped): "Tzŭ"
    becomes "Tzu", so its stem meets the roster's `tzu` (Fix 3). Used only to test a word; the
    text itself is never folded."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", word) if not unicodedata.combining(ch))


def _word_stems(word: str) -> set[str]:
    return {stem for _, stem in analyse(fold(word))}


def redact(text: str, stems: set[str], phrases: list[str], log: list | None = None) -> str:
    """Titles first (a title may hold a name), then every capitalised word whose stem is a name
    stem. Lowercase words are never touched ("the sun", "a lock", "the mill" survive). `log`, if
    given, gets one (kind, surface, stem or title) per replacement."""
    for title in phrases:
        pattern = _phrase(title)
        if log is not None:
            log += [("work", title, title)] * len(pattern.findall(text))
        text = pattern.sub(WORK, text)

    def swap(match):
        word = match.group()
        if not word[:1].isupper():
            return word
        hit = sorted(_word_stems(word) & stems)
        if not hit:
            return word
        if log is not None:
            log.append(("name", word, hit[0]))
        return NAME
    return _WORD.sub(swap, text)


def leaks(text: str, stems: set[str], phrases: list[str]) -> list[str]:
    """Guard 1's rule: every capitalised word with a name stem, and every title phrase, in text."""
    hits = [f"name {w!r} (stem {sorted(_word_stems(w) & stems)[0]})"
            for w in _WORD.findall(text) if w[:1].isupper() and _word_stems(w) & stems]
    hits += [f"title {t!r}" for t in phrases if _phrase(t).search(text)]
    return hits


def year_of(date) -> int | None:
    if date is None:
        return None
    m = _DATE_YEAR.fullmatch(str(date))
    if not m:
        raise DossierError(f"unit date {date!r} does not parse")
    return int(m.group(1))


# ---- sample ------------------------------------------------------------------------------------

def units_of(manifest: dict, chunks: list[dict]) -> tuple[dict, dict]:
    """(chunk_id -> unit id, unit id -> Manifest date or None)."""
    units = (manifest.get("chronology") or {}).get("units") or []
    by_id = {u["unit_id"]: u for u in units}
    unit_of, dates = {}, {}
    for c in chunks:
        value = c["unit"] if "unit" in c else c["book"]
        if by_id:
            if value not in by_id:
                raise DossierError(f"chunk {c['chunk_id']}: unit {value!r} is not a Manifest unit")
            uid = value
            dates[uid] = by_id[uid].get("date")
        else:
            uid = f"{c['work']}/{value}"
            dates[uid] = None
        unit_of[c["chunk_id"]] = uid
    return unit_of, dates


def unit_key(uid: str, dates: dict) -> tuple:
    """Date (year, then as written), undated last, then unit id."""
    date = dates[uid]
    return (0, year_of(date), str(date), uid) if date is not None else (1, 0, "", uid)


def allocate(counts: dict[str, int], n: int) -> dict[str, int]:
    """N shared across works by largest remainder (ties by work name); at least 1 each when
    n >= the number of works, else the n largest works get 1 each (ties by work name)."""
    works = sorted(counts)
    if n < len(works):
        top = sorted(works, key=lambda w: (-counts[w], w))[:n]
        return {w: int(w in top) for w in works}
    total = sum(counts.values())
    share = {w: n * counts[w] // total for w in works}
    rest = sorted(works, key=lambda w: (-((n * counts[w]) % total), w))
    for w in rest[:n - sum(share.values())]:
        share[w] += 1
    for w in works:
        if share[w] == 0:
            donor = sorted(works, key=lambda x: (-share[x], x))[0]
            share[donor] -= 1
            share[w] = 1
    return share


def pick_in_work(units: list[str], queues: dict[str, list], n: int) -> list[dict]:
    """n passages from one work: evenly spaced units when n <= units, else round-robin."""
    queues = {u: list(queues[u]) for u in units}
    if n <= len(units):
        return [queues[units[(i * len(units)) // n]][0] for i in range(n)]
    taken = []
    while len(taken) < n:
        for u in units:
            if queues[u] and len(taken) < n:
                taken.append(queues[u].pop(0))
    return taken


def select(chunks, eligible, unit_of, dates, seed, n) -> list[dict]:
    """The sample, by work (Fix 1), in passage order: date, work (corpus order), corpus position."""
    position = {c["chunk_id"]: i for i, c in enumerate(chunks)}
    work_rank = {}
    for c in chunks:
        work_rank.setdefault(c["work"], len(work_rank))
    queues, work_units = {}, {}
    for c in eligible:
        uid = unit_of[c["chunk_id"]]
        queues.setdefault(uid, []).append(c)
        work_units.setdefault(c["work"], set()).add(uid)
    for q in queues.values():
        q.sort(key=lambda c: sha256_bytes((seed + c["chunk_id"]).encode("utf-8")))
    counts = {w: sum(len(queues[u]) for u in us) for w, us in work_units.items()}
    taken = []
    for work, k in allocate(counts, n).items():
        if k:
            units = sorted(work_units[work], key=lambda u: unit_key(u, dates))
            taken += pick_in_work(units, queues, k)

    def order(c):
        return (unit_key(unit_of[c["chunk_id"]], dates)[:3], work_rank[c["work"]],
                position[c["chunk_id"]])
    return sorted(taken, key=order)


def build_sample(root: Path, figure_id: str) -> tuple[dict, dict]:
    """(the sample file's data, a report of the redaction). Deterministic: no randomness."""
    p = paths(root, figure_id)
    manifest = read_json(p["manifest"])
    chunks = [json.loads(line) for line in p["chunks"].read_text(encoding="utf-8").splitlines() if line]
    unit_of, dates = units_of(manifest, chunks)
    eligible = [c for c in chunks if len(c["text"].split()) >= MIN_WORDS]
    n = min(MAX_N, len(eligible))
    seed = sha256_bytes((RULE + figure_id).encode("utf-8"))
    taken = select(chunks, eligible, unit_of, dates, seed, n)
    works = {c["work"] for c in eligible}
    covered = {c["work"] for c in taken}
    if n >= len(works) and covered != works:
        raise DossierError(f"sample: N {n} >= {len(works)} works, but works not represented: "
                           f"{sorted(works - covered)}")

    stems = name_stems()
    phrases, singles = title_lists(manifest)
    log = []
    passages = []
    for i, c in enumerate(taken, 1):
        width = max(3, len(str(n)))
        entry_log = []
        text = redact(c["text"], stems, phrases, entry_log)
        log += [(f"P{i:0{width}d}", *e) for e in entry_log]
        uid = unit_of[c["chunk_id"]]
        passages.append({"p_id": f"P{i:0{width}d}", "chunk_id": c["chunk_id"], "work": c["work"],
                         "unit_id": uid, "year": year_of(dates[uid]), "text": text})
    rule_log = []
    reading_rule = manifest.get("reading_rule")
    if reading_rule:
        reading_rule = redact(reading_rule, stems, phrases, rule_log)
    data = {"figure_id": figure_id, "chunks_sha256": sha256_file(p["chunks"]),
            "rule_sha256": RULE_SHA256,
            "redaction": {"name_stems": sorted(stems), "titles": phrases,
                          "single_word_titles_kept": singles},
            "n": n, "reading_rule": reading_rule, "passages": passages}
    single_counts = {t: sum(len(_phrase(t).findall(x["text"])) for x in passages) for t in singles}
    report = {"log": log, "rule_log": rule_log, "single_counts": single_counts,
              "eligible": len(eligible), "units": len({x["unit_id"] for x in passages}),
              "works_eligible": len({c["work"] for c in eligible}),
              "per_work": {w: sum(x["work"] == w for x in passages)
                           for w in dict.fromkeys(x["work"] for x in passages)},
              "years": sorted({x["year"] for x in passages if x["year"] is not None}),
              "undated": sum(x["year"] is None for x in passages)}
    return data, report


def sample(root: Path, figure_id: str) -> dict:
    data, report = build_sample(root, figure_id)
    path = paths(root, figure_id)["sample"]
    path.write_text(dump(data), encoding="utf-8")
    names, works = {}, {}
    for _, kind, surface, key in report["log"] + [("rule", *e) for e in report["rule_log"]]:
        (names if kind == "name" else works)[key] = (names if kind == "name" else works).get(key, 0) + 1
    years = report["years"]
    print(f"{figure_id}: wrote {path.relative_to(root).as_posix()} · sha256 {sha256_file(path)}")
    print(f"  N {data['n']} of {report['eligible']} eligible · units {report['units']} · years "
          f"{(str(years[0]) + '–' + str(years[-1])) if years else 'none'} · undated {report['undated']}")
    print(f"  works {len(report['per_work'])} of {report['works_eligible']} eligible · per work "
          f"{report['per_work']}")
    print(f"  title phrases {data['redaction']['titles']} · fired {works}")
    print(f"  single-word titles kept, occurrences in the sample: {report['single_counts']}")
    print(f"  [name] {sum(names.values())} · by stem {dict(sorted(names.items()))}")
    return report


# ---- compose -----------------------------------------------------------------------------------

def compose_input(sample_data: dict) -> str:
    parts = []
    if sample_data.get("reading_rule"):
        parts.append(f"{READING_HEADER}\n{sample_data['reading_rule']}")
    for x in sample_data["passages"]:
        label = "undated" if x["year"] is None else str(x["year"])
        parts.append(f"{x['p_id']} ({label})\n{x['text']}")
    return "\n\n".join(parts) + "\n"


def compose(root: Path, figure_id: str, show: bool = False) -> tuple[str, str]:
    """(instructions, input). Guard 1: stems and titles recomputed, never read from the sample."""
    p = paths(root, figure_id)
    text = compose_input(read_json(p["sample"]))
    phrases, _ = title_lists(read_json(p["manifest"]))
    hits = leaks(text, name_stems(), phrases)
    if hits:
        raise DossierError(f"compose guard 1: the input leaks {len(hits)}: " + "; ".join(hits))
    instructions = PROMPT.read_text(encoding="utf-8")
    print(f"{figure_id}: composed input {len(text.split())} words · sha256 "
          f"{sha256_bytes(text.encode('utf-8'))} · guard 1 passed")
    if show:
        p["input"].parent.mkdir(parents=True, exist_ok=True)
        p["input"].write_text(text, encoding="utf-8")
        print(f"  wrote {p['input'].relative_to(root).as_posix()}")
    return instructions, text


# ---- write (LIVE, stage 2 only) ----------------------------------------------------------------

async def _write_body(trace, root, figure_id, instructions, text):
    """The run: one call, the cap, then dossier_raw.json written with this trace's id."""
    from core.config import role_config
    from core.llm import call_model
    result = await call_model(role="dossier_writer", instructions=instructions,
                              input_items=[{"role": "user", "content": text}], tools=[],
                              handlers={}, trace=trace, max_round_trips=1, text_format=TEXT_FORMAT)
    if result.cost_usd > COST_CAP_USD:
        trace.emit("dossier_stopped", "dossier_writer",
                   {"reason": "cost cap", "spent_usd": result.cost_usd, "cap_usd": COST_CAP_USD})
        raise DossierError(f"cost ${result.cost_usd:.6f} passed the ${COST_CAP_USD} cap")
    if len(result.message_texts) != 1:
        raise DossierError(f"{len(result.message_texts)} message items; exactly 1 required")
    raw = {"figure_id": figure_id, "model": role_config("dossier_writer").model,
           "trace_id": trace.run_id, "prompt_sha256": sha256_file(PROMPT),
           "input_sha256": sha256_bytes(text.encode("utf-8")),
           "cost_usd": round(result.cost_usd, 8), "result": json.loads(result.message_texts[0])}
    path = paths(root, figure_id)["raw"]
    path.write_text(dump(raw), encoding="utf-8")
    trace.emit("dossier_written", "dossier_writer",
               {"file": path.relative_to(root).as_posix(), "sha256": sha256_file(path),
                "cost_usd": raw["cost_usd"]})
    return {"figure_id": figure_id}


async def write(root: Path, figure_id: str) -> int:
    """LIVE, stage 2 only. One dossier_writer call, one round trip, through a RunTrace; refused
    unless compose's guard passes; then check runs on what was written."""
    from core.runner import relay
    instructions, text = compose(root, figure_id)
    last = None
    try:
        async for event in relay(partial(_write_body, root=root, figure_id=figure_id,
                                         instructions=instructions, text=text),
                                 f"dossier writer: {figure_id}", render=lambda e: e):
            last = event
            print(f"{event.type}", flush=True)
    except Exception as error:
        print(f"RUN FAILED: {error!r}")
        return 1
    print(f"trace: traces/{last.run_id}" if last else "no events")
    if last is None or last.type != "run_complete":
        return 1
    check(root, figure_id)
    return 0


# ---- check -------------------------------------------------------------------------------------

def load_claims(path: Path) -> tuple[list[dict], dict]:
    data = read_json(path)
    result = data.get("result", data) if isinstance(data, dict) else data
    return result["claims"], data


def breach_cut(claims: list[dict], compiled: dict) -> tuple[list[dict], list[dict]]:
    """Rule 4 (P9-D_09): (remaining, cut). Every claim carrying a breach term is cut, recorded
    with its id, section, text and the matched surfaces; the others go on, in writer order."""
    kept, cut = [], []
    for c in claims:
        found = horizon.find_breaches(c["text"].strip(), compiled)
        if found:
            cut.append({"id": c["id"], "section": c["section"], "text": c["text"],
                        "breach": [b["matched_surface"] for b in found]})
        else:
            kept.append(c)
    return kept, cut


def failures(root: Path, figure_id: str, claims: list[dict]) -> list[str]:
    """Rules 1-3 and 5-8 (rule 4 is breach_cut); every failure named. Stems and titles
    recomputed, not read from the sample."""
    p = paths(root, figure_id)
    sample_data = read_json(p["sample"])
    unit_of = {x["p_id"]: x["unit_id"] for x in sample_data["passages"]}
    stems = name_stems()
    phrases, _ = title_lists(read_json(p["manifest"]))
    out = []
    for c in claims:
        cited = c["passages"]
        missing = [x for x in cited if x not in unit_of]
        if missing:
            out.append(f"rule 1: {c['id']} cites ids not in the sample: {missing}")
        if len(set(cited)) < 2:
            out.append(f"rule 1: {c['id']} cites {len(set(cited))} distinct passage(s), needs 2")
    ids = [c["id"] for c in claims]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        out.append(f"rule 2: claim ids repeated: {dupes}")
    for c in claims:
        if c["section"] not in SECTIONS:
            out.append(f"rule 2: {c['id']} has unknown section {c['section']!r}")
    for section, (lo, hi) in COUNTS.items():
        n = sum(c["section"] == section for c in claims)
        if not lo <= n <= hi:
            out.append(f"rule 2: {section} has {n} claims, needs {lo} to {hi}")
    if len(claims) < MIN_CLAIMS:
        out.append(f"rule 2: {len(claims)} claims in all, needs at least {MIN_CLAIMS}")
    for c in claims:
        text = c["text"].strip()
        words = len(text.split())
        if words > MAX_CLAIM_WORDS:
            out.append(f"rule 3: {c['id']} has {words} words, at most {MAX_CLAIM_WORDS}")
        if _SENTENCE_BREAK.search(text) or not re.search(r"[.!?][\"'’”)\]]*$", text):
            out.append(f"rule 3: {c['id']} is not one sentence")
        hits = leaks(text, stems, phrases)
        if hits:
            out.append(f"rule 5: {c['id']} names: {hits}")
        if c["section"] != "development" and _YEAR.search(text):
            out.append(f"rule 6: {c['id']} ({c['section']}) carries a year "
                       f"{_YEAR.findall(text)}")
    sample_units = len(set(unit_of.values()))
    cited_units = {unit_of[x] for c in claims for x in c["passages"] if x in unit_of}
    need = min(4, sample_units)
    if len(cited_units) < need:
        out.append(f"rule 7: claims cite {len(cited_units)} distinct unit(s), need {need}")
    current = sha256_file(p["chunks"])
    if sample_data["chunks_sha256"] != current:
        out.append(f"rule 8: sample recorded chunks {sample_data['chunks_sha256'][:12]}…, "
                   f"chunks.jsonl is now {current[:12]}… (stale sample)")
    return out


def check(root: Path, figure_id: str, file: Path | None = None) -> tuple[list[dict], list[dict]]:
    """(remaining, breach-cut). Rule 4 cuts its claims first; rules 1-3 and 5-8 are judged on
    the claims that remain, and any failure refuses the whole output."""
    p = paths(root, figure_id)
    claims, _ = load_claims(file or p["raw"])
    claims, breached = breach_cut(claims, read_json(p["compiled"]))
    cut_ids = f"breach-cut {len(breached)} ({', '.join(c['id'] for c in breached)})"
    out = failures(root, figure_id, claims)
    if out:
        raise DossierError(f"check failed ({len(out)}):\n  " + "\n  ".join(out)
                           + (f"\n  (after {cut_ids})" if breached else ""))
    print(f"{figure_id}: check passed · {len(claims)} claims" + (f" · {cut_ids}" if breached else ""))
    return claims, breached


# ---- packet ------------------------------------------------------------------------------------

def packet(root: Path, figure_id: str, file: Path | None = None) -> Path:
    """The blind verifier's packet: claim text and the unredacted passages it cites; no section
    labels; claims shuffled by SHA-256(seed + claim id)."""
    p = paths(root, figure_id)
    claims, _ = check(root, figure_id, file)  # the breach-cut never reach the verifier
    sample_data = read_json(p["sample"])
    by_p = {x["p_id"]: x for x in sample_data["passages"]}
    chunks = {c["chunk_id"]: c for c in (json.loads(line) for line in
              p["chunks"].read_text(encoding="utf-8").splitlines() if line)}
    seed = sha256_bytes((RULE + figure_id).encode("utf-8"))
    order = sorted(claims, key=lambda c: sha256_bytes((seed + c["id"]).encode("utf-8")))
    lines = [f"# Dossier packet: {figure_id}", "",
             "For each claim: is it supported by the passages it cites? Answer supported, partial "
             "or unsupported per claim id.", ""]
    for c in order:
        lines += [f"## {c['id']}", "", c["text"], ""]
        for pid in c["passages"]:
            x = by_p[pid]
            year = "undated" if x["year"] is None else x["year"]
            lines += [f"**{pid}** · {x['chunk_id']} · {year}", "", chunks[x["chunk_id"]]["text"], ""]
    p["packet"].parent.mkdir(parents=True, exist_ok=True)
    p["packet"].write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {p['packet'].relative_to(root).as_posix()} · {len(order)} claims")
    return p["packet"]


# ---- render ------------------------------------------------------------------------------------

def render_block(kept: list[dict]) -> str:
    lines = [BLOCK_HEADING]
    for section in SECTIONS:
        items = [c for c in kept if c["section"] == section]
        if items:
            lines += ["", HEADINGS[section]] + [f"- {c['text']}" for c in items]
    return "\n".join(lines) + "\n"


def trim(kept: list[dict]) -> tuple[list[dict], list[dict]]:
    """(still kept, trimmed in removal order). While the block is over MAX_BLOCK_WORDS, remove one
    claim (P9-D_06): from the section with the most kept claims (a tie goes to the section earliest
    in SECTIONS); within it, the claim citing the fewest distinct passages; then the one with more
    words; then the one later in the writer's list. Exactly at the cap nothing is trimmed."""
    position = {id(c): i for i, c in enumerate(kept)}
    kept, trimmed = list(kept), []
    while len(render_block(kept).split()) > MAX_BLOCK_WORDS:
        counts = {s: sum(c["section"] == s for c in kept) for s in SECTIONS}
        section = max(SECTIONS, key=lambda s: (counts[s], -SECTIONS.index(s)))
        victim = min((c for c in kept if c["section"] == section),
                     key=lambda c: (len(set(c["passages"])), -len(c["text"].split()),
                                    -position[id(c)]))
        kept = [c for c in kept if c is not victim]
        trimmed.append(victim)
    return kept, trimmed


def guard_block(block: str, cut: list[dict], stems: set[str], phrases: list[str]) -> None:
    """Guard 2 (no cut claim's text), guard 1's name check, and the 600-word limit."""
    words = len(block.split())
    if words > MAX_BLOCK_WORDS:
        raise DossierError(f"render: the block has {words} words, at most {MAX_BLOCK_WORDS}")
    inside = [c["id"] for c in cut if c["text"].strip() in block]
    if inside:
        raise DossierError(f"render guard 2: cut claim(s) in the block: {inside}")
    hits = leaks(block, stems, phrases)
    if hits:
        raise DossierError(f"render guard 1: the block leaks: {hits}")


def render(root: Path, figure_id: str, verdicts_path: Path, file: Path | None = None) -> Path:
    p = paths(root, figure_id)
    raw_path = file or p["raw"]
    claims, breached = check(root, figure_id, raw_path)
    _, raw = load_claims(raw_path)
    verdicts = read_json(verdicts_path)
    ids = {c["id"] for c in claims}
    if set(verdicts) != ids or any(v not in VERDICTS for v in verdicts.values()):
        raise DossierError(f"render: verdicts must give one of {VERDICTS} for exactly the claim "
                           f"ids {sorted(ids)}; got {verdicts}")
    unit = {x["p_id"]: x["chunk_id"] for x in read_json(p["sample"])["passages"]}
    kept, capped = trim([c for c in claims if verdicts[c["id"]] == "supported"])
    by_verdict = [c for c in claims if verdicts[c["id"]] != "supported"]
    cut = by_verdict + capped  # verdict-cut in writer order, then trimmed in removal order
    block = render_block(kept)
    guard_block(block, breached + cut, name_stems(), title_lists(read_json(p["manifest"]))[0])
    dossier = {"figure_id": figure_id, "chunks_sha256": sha256_file(p["chunks"]),
               "prompt_sha256": raw.get("prompt_sha256"), "model": raw.get("model"),
               "trace_id": raw.get("trace_id"),
               "kept": [{"id": c["id"], "section": c["section"], "text": c["text"],
                         "chunks": [unit[x] for x in c["passages"]]} for c in kept],
               "cut": [{"id": c["id"], "section": c["section"], "text": c["text"],
                        "reason": "breach", "verdict": None, "breach": c["breach"]}
                       for c in breached]  # first, in writer order (P9-D_09)
                      + [{"id": c["id"], "section": c["section"], "text": c["text"],
                          "reason": "verdict" if c in by_verdict else "cap",
                          "verdict": verdicts[c["id"]]} for c in cut],
               "block": block}
    p["dossier"].parent.mkdir(parents=True, exist_ok=True)
    p["dossier"].write_text(dump(dossier), encoding="utf-8")
    print(f"wrote {p['dossier'].relative_to(root).as_posix()} · kept {len(kept)} · cut "
          f"{len(breached) + len(cut)} (breach {len(breached)}, verdict {len(by_verdict)}, "
          f"cap {len(capped)}) · block {len(block.split())} words")
    return p["dossier"]


# ---- selftest ----------------------------------------------------------------------------------

TOY = "toy_figure"
TOY_UNITS = [("toy-a", "1690"), ("toy-b", "1690-05-01"), ("toy-c", "1700")]


def _toy_text(unit, i):
    # 45 words, ordinary; "the sun" and "a lock" are lowercase stem words that must survive.
    return (f"In the {unit} passage number {i} the writer weighs the sun and a lock and the mill "
            "against what plain experience teaches, and asks whether custom or reason ought to "
            "guide a careful person who must choose between two goods that cannot both be had "
            "at once today.")


def _toy_tree(tmp: Path) -> Path:
    root = tmp / "root"
    data = root / "corpora" / TOY / "data"
    data.mkdir(parents=True)
    manifest = {"figure_id": TOY, "author": "Toy Author",
                "included_works": ["An Essay on Toys (1690)", "Fragments, 1700"],
                "reading_rule": "Read the Essay on Toys as you would Locke: An Essay on Toys "
                                "is the main work.",
                "chronology": {"rule": "toy", "units": [
                    {"unit_id": u, "date": d} for u, d in TOY_UNITS]}}
    (root / "corpora" / TOY / "manifest.json").write_text(dump(manifest), encoding="utf-8")
    rows = []
    for u, _ in TOY_UNITS:
        for i in range(1, 5):
            text = _toy_text(u, i)
            if u == "toy-a" and i == 1:
                text += " Locke said so."  # a roster name, redacted by the sampler
            if u == "toy-b" and i == 2:
                text += " As Sun Tzŭ said."  # a name with a diacritic (Fix 3)
            rows.append({"chunk_id": f"{u}-{i:03d}", "work": "An Essay on Toys", "book": u,
                         "text": text})
    (data / "chunks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    compiled = root / "horizons" / "compiled"
    compiled.mkdir(parents=True)
    shutil.copy(REPO / "horizons" / "compiled" / "john_locke.json", compiled / f"{TOY}.json")
    return root


WORKS_TOY = "toy_works"


def _toy_works_tree(root: Path) -> None:
    """A second toy figure: a first work with 61 units, more than N, and a later work of one unit.
    Plain date round-robin would take 60 units of the first work and none of the second."""
    data = root / "corpora" / WORKS_TOY / "data"
    data.mkdir(parents=True)
    units = [(f"long-{i:02d}", str(1700 + i), "Long Work") for i in range(61)]
    units.append(("short-01", "1800", "Short Work"))
    manifest = {"figure_id": WORKS_TOY, "author": "Works Toy", "reading_rule": None,
                "included_works": ["Long Work", "Short Work"],
                "chronology": {"rule": "toy", "units": [{"unit_id": u, "date": d}
                                                        for u, d, _ in units]}}
    (root / "corpora" / WORKS_TOY / "manifest.json").write_text(dump(manifest), encoding="utf-8")
    rows = [{"chunk_id": f"{u}-001", "work": w, "book": u, "text": _toy_text(u, 1)}
            for u, _, w in units]
    (data / "chunks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows),
                                       encoding="utf-8")


def _toy_claims() -> dict:
    claims, n = [], 0
    spec = [("logos", 3), ("ethos", 3), ("pathos", 3), ("development", 1), ("tensions", 1)]
    # P001-P004 are toy-a, P005-P008 toy-b, P009-P012 toy-c (passages in date order, Fix 1)
    pairs = [("P001", "P005"), ("P005", "P009"), ("P009", "P002"), ("P002", "P006")]
    for section, k in spec:
        for _ in range(k):
            n += 1
            a, b = pairs[n % 4]
            text = (f"You weigh custom against reason in case {n}, testing each against "
                    "plain experience." if section != "development" else
                    "You lean on experience more in 1700 than in 1690, when custom carried weight.")
            claims.append({"id": f"C{n}", "section": section, "text": text, "passages": [a, b]})
    return {"claims": claims}


def selftest() -> int:
    results = []

    def case(label, ok, detail=""):
        results.append(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"  — {detail}" if detail else ""))

    def refused(fn, needle):
        try:
            fn()
        except DossierError as error:
            return needle in str(error), str(error).splitlines()[0][:150] + (
                (" | " + next((l.strip() for l in str(error).splitlines() if needle in l), "")[:110])
                if needle.startswith("rule") else "")
        return False, "not refused"

    with tempfile.TemporaryDirectory() as tmp:
        root = _toy_tree(Path(tmp))
        p = paths(root, TOY)
        quiet = open("/dev/null", "w")
        stdout, sys.stdout = sys.stdout, quiet
        try:
            sample(root, TOY)
            first = p["sample"].read_bytes()
            sample(root, TOY)
            second = p["sample"].read_bytes()
        finally:
            sys.stdout = stdout
        good = read_json(p["sample"])
        raw = root / "claims.json"

        def put_sample(data):
            p["sample"].write_text(dump(data), encoding="utf-8")

        def put_claims(data):
            raw.write_text(dump(data), encoding="utf-8")

        def silent(fn, *a):
            stdout, sys.stdout = sys.stdout, quiet
            try:
                return fn(*a)
            finally:
                sys.stdout = stdout

        # 14: deterministic sampler
        case("14 the sampler run twice: byte-identical", first == second and len(first) > 0,
             f"sha256 {sha256_bytes(first)[:16]}…")
        # baseline: compose and check pass on the clean toy
        ok = True
        try:
            silent(compose, root, TOY)
        except DossierError as e:
            ok = False
        case("baseline: compose guard 1 passes on the clean toy", ok)
        put_claims(_toy_claims())
        ok = True
        try:
            silent(check, root, TOY, raw)
        except DossierError as e:
            ok, err = False, e
        case("baseline: check passes on the clean toy output", ok, "" if ok else str(err)[:300])
        # 15: lowercase stem words survive
        text = good["passages"][0]["text"]
        case("15 lowercase stem words survive redaction ('the sun', 'a lock', 'the mill')",
             all(w in text for w in ("the sun", "a lock", "the mill")) and NAME in
             " ".join(x["text"] for x in good["passages"]),
             f"P001: …{text[40:110]}…")
        lowered = redact("the sun rose over the mill; Sun and Locke and Mill",
                         name_stems(), [])
        case("15 redact(): only capitalised name-stem words go",
             lowered == f"the sun rose over the mill; {NAME} and {NAME} and {NAME}", lowered)
        stems_now = name_stems()
        case("15 the stems that make the trap are roster stems",
             {"sun", "lock", "mill"} <= stems_now, str(sorted({"sun", "lock", "mill", "saint",
                                                               "smith", "john"} & stems_now)))

        # Fix 3: a name with a diacritic ("Tzŭ") is redacted, and guard 1 sees it
        tzu = next((x for x in good["passages"] if x["chunk_id"] == "toy-b-002"), None)
        case("F3 'Sun Tzŭ' in a passage is redacted (diacritics folded before stemming)",
             tzu is not None and f"As {NAME} {NAME} said." in tzu["text"] and "Tzŭ" not in tzu["text"],
             f"{tzu['p_id']}: …{tzu['text'][-28:]}" if tzu else "toy-b-002 not sampled")
        hits = leaks("As Sun Tzŭ said.", stems_now, [])
        case("F3 guard 1 names 'Tzŭ' when it is left in", any("Tzŭ" in h for h in hits), str(hits))

        # Fix 1: by work; every work represented when N >= works
        _toy_works_tree(root)
        try:
            silent(sample, root, WORKS_TOY)
            wdata = read_json(paths(root, WORKS_TOY)["sample"])
            per = {w: sum(x["work"] == w for x in wdata["passages"]) for w in ("Long Work", "Short Work")}
            ok, d = per == {"Long Work": 59, "Short Work": 1}, f"N {wdata['n']}, per work {per}"
        except DossierError as e:
            ok, d = False, str(e)
        case("F1 a first work with 61 units (> N) and a second work: both represented", ok, d)
        years = [x["year"] for x in wdata["passages"]] if ok else []
        case("F1 passages in date order; the long work's units evenly spaced",
             ok and years == [1700 + (i * 61) // 59 for i in range(59)] + [1800],
             f"years {years[:3]} … {years[-3:]}: units at floor(i * 61 / 59), then 1800")
        alloc = allocate({"A": 100, "B": 1, "C": 1}, 3)
        case("F1 allocate: a work given 0 takes 1 from the largest share", alloc == {"A": 1, "B": 1, "C": 1},
             str(alloc))
        alloc = allocate({"A": 5, "B": 3, "C": 3}, 2)
        case("F1 allocate: N below the number of works -> the N largest, ties by name",
             alloc == {"A": 1, "B": 1, "C": 0}, str(alloc))

        # 1: a roster name left unredacted in a passage
        bad = json.loads(json.dumps(good))
        bad["passages"][2]["text"] += " Hume agreed."
        put_sample(bad)
        ok, d = refused(lambda: silent(compose, root, TOY), "guard 1")
        case("1 a roster name left in a passage -> compose guard 1", ok and "Hume" in d, d)
        put_sample(good)
        # 2: a work title left in the reading rule
        bad = json.loads(json.dumps(good))
        bad["reading_rule"] += " An Essay on Toys again."
        put_sample(bad)
        ok, d = refused(lambda: silent(compose, root, TOY), "guard 1")
        case("2 a work title left in the reading rule -> compose guard 1",
             ok and "An Essay on Toys" in d, d)
        put_sample(good)
        ok = True
        try:
            silent(compose, root, TOY)
        except DossierError:
            ok = False
        case("1-2 restored: compose passes", ok)

        def mutated(edit, needle, label):
            data = _toy_claims()
            edit(data["claims"])
            put_claims(data)
            ok, d = refused(lambda: silent(check, root, TOY, raw), needle)
            case(label, ok, d)

        mutated(lambda c: c[0].update(passages=["P001", "P999"]), "rule 1",
                "3 a claim citing an id not in the sample -> check 1")
        mutated(lambda c: c[0].update(passages=["P001", "P001"]), "rule 1",
                "4 a claim citing one passage -> check 1")
        mutated(lambda c: c.extend({"id": f"T{i}", "section": "tensions", "text":
                                    "You pull two ways at once here.", "passages": ["P001", "P002"]}
                                   for i in range(3)), "rule 2",
                "5 four tensions claims -> check 2")
        mutated(lambda c: c.__delitem__(slice(5, None)), "rule 2",
                "F2 five claims in all -> check 2")
        data = _toy_claims()
        data["claims"] = [c for c in data["claims"] if c["section"] in ("logos", "pathos")]
        put_claims(data)
        ok, d = True, f"{len(data['claims'])} claims: logos 3, pathos 3, ethos 0"
        try:
            silent(check, root, TOY, raw)
        except DossierError as e:
            ok, d = False, str(e)[:200]
        case("F2 ethos empty and 6 claims elsewhere -> accepted", ok, d)
        put_claims(_toy_claims())
        mutated(lambda c: c[0].update(text="You " + " ".join(["weigh"] * 40) + "."), "rule 3",
                "6 a 41-word claim -> check 3")
        # P9-D_09: rule 4 cuts the claim, not the whole output; the other rules judge what remains
        breach = "artificial intelligence"

        def breached(claims_data):
            claims_data["claims"][0]["text"] = f"You speak of {breach} as a tool."
            return claims_data
        put_claims(breached(_toy_claims()))
        buf = io.StringIO()
        stdout, sys.stdout = sys.stdout, buf
        try:
            kept7, cut7 = check(root, TOY, raw)
            line7 = buf.getvalue().strip()
            ok = ([c["id"] for c in cut7] == ["C1"] and len(kept7) == 10 and bool(cut7[0]["breach"])
                  and line7 == f"{TOY}: check passed · 10 claims · breach-cut 1 (C1)")
            d = f"{line7!r} · surfaces {cut7[0]['breach']}"
        except DossierError as e:
            ok, d = False, str(e).replace("\n", " ")[:200]
        finally:
            sys.stdout = stdout
        case(f"7 a claim carrying a breach term ({breach!r}) -> cut by check 4, the rest pass",
             ok, d)
        data = breached(_toy_claims())
        data["claims"] = [c for c in data["claims"] if c["section"] in ("logos", "pathos")]
        put_claims(data)
        ok, d = refused(lambda: silent(check, root, TOY, raw), "rule 2")
        case("7 the cut leaves 5 of 6 claims -> check 2 still refuses the whole output", ok, d)
        put_claims(_toy_claims())
        mutated(lambda c: c[0].update(text="You argue as Hume does."), "rule 5",
                "8 a claim naming a roster figure -> check 5")
        mutated(lambda c: c[0].update(text="You argue from experience, as in 1690."), "rule 6",
                "9 a year in a logos claim -> check 6")
        same_unit = [x["p_id"] for x in good["passages"] if x["unit_id"] == "toy-a"]
        mutated(lambda c: [x.update(passages=same_unit[:2]) for x in c], "rule 7",
                f"10 all claims citing one unit ({same_unit[:2]}) -> check 7")
        put_claims(_toy_claims())
        bad = json.loads(json.dumps(good))
        bad["chunks_sha256"] = "0" * 64
        put_sample(bad)
        ok, d = refused(lambda: silent(check, root, TOY, raw), "rule 8")
        case("11 a changed chunks hash -> check 8", ok, d)
        put_sample(good)
        ok = True
        try:
            silent(check, root, TOY, raw)
        except DossierError:
            ok = False
        case("3-11 restored: check passes", ok)

        # O68: aimed at inputs a guard takes from an earlier stage
        bad = json.loads(json.dumps(good))
        bad["redaction"]["name_stems"] = [s for s in bad["redaction"]["name_stems"] if s != "hume"]
        bad["redaction"]["titles"] = []
        put_sample(bad)
        mutated(lambda c: c[0].update(text="You argue as Hume does."), "rule 5",
                "O68a check 5 with 'hume' dropped from the sample's recorded stems -> still refused")
        bad["passages"][2]["text"] += " Hume agreed."
        put_sample(bad)
        ok, d = refused(lambda: silent(compose, root, TOY), "guard 1")
        case("O68b compose guard 1 with the sample's recorded stems edited -> still refused",
             ok, d)
        bad = json.loads(json.dumps(good))
        bad["redaction"]["titles"] = []
        bad["reading_rule"] += " An Essay on Toys again."
        put_sample(bad)
        ok, d = refused(lambda: silent(compose, root, TOY), "guard 1")
        case("O68c compose guard 1 with the sample's recorded titles emptied -> still refused",
             ok, d)
        put_sample(good)
        put_claims(_toy_claims())

        # packet: every claim, no section labels, unredacted passages, a shuffled order
        named = next(x["p_id"] for x in good["passages"] if x["chunk_id"] == "toy-a-001")
        other = next(x["p_id"] for x in good["passages"] if x["unit_id"] != "toy-a")
        data = _toy_claims()
        data["claims"][0]["passages"] = [named, other]  # cite the passage whose name was redacted
        put_claims(data)
        claims = data["claims"]
        try:
            text = silent(packet, root, TOY, raw).read_text(encoding="utf-8")
        except DossierError as e:
            text = f"packet refused: {e}"
        order = re.findall(r"^## (C\d+)$", text, re.MULTILINE)
        case("packet: every claim once, no section labels, a shuffled order, passages unredacted",
             sorted(order) == sorted(c["id"] for c in claims)
             and order != [c["id"] for c in claims]
             and not any(s in text for s in SECTIONS)
             and "Locke said so." in text and NAME not in text,
             f"{named} cited; its text unredacted in the packet; order {order}")
        put_claims(breached(_toy_claims()))
        try:
            text = silent(packet, root, TOY, raw).read_text(encoding="utf-8")
        except DossierError as e:
            text = f"packet refused: {e}"
        order = re.findall(r"^## (C\d+)$", text, re.MULTILINE)
        case("packet: the breach-cut claim (C1) never reaches the verifier; the other 10 do",
             sorted(order) == sorted(f"C{i}" for i in range(2, 12)) and breach not in text,
             f"order {order}")
        put_claims(_toy_claims())
        claims = _toy_claims()["claims"]

        # render: 12, 13, and a clean render
        verdicts = root / "verdicts.json"
        v = {c["id"]: "supported" for c in claims}
        v["C2"] = "partial"
        v["C5"] = "unsupported"
        verdicts.write_text(dump(v), encoding="utf-8")
        ok = True
        try:
            silent(render, root, TOY, verdicts, raw)
            d = read_json(p["dossier"])
            ok = (len(d["kept"]) == len(claims) - 2 and {c["id"] for c in d["cut"]} == {"C2", "C5"}
                  and "P0" not in json.dumps(d["kept"]) and d["block"].startswith(BLOCK_HEADING))
        except DossierError as e:
            ok, d = False, str(e)
        case("render: partial and unsupported cut, chunk ids not P-ids, fixed heading", ok)
        put_claims(breached(_toy_claims()))
        vb = {c["id"]: v[c["id"]] for c in claims if c["id"] != "C1"}
        verdicts.write_text(dump(vb), encoding="utf-8")
        try:
            silent(render, root, TOY, verdicts, raw)
            db = read_json(p["dossier"])
            got = [(c["id"], c["reason"], c["verdict"]) for c in db["cut"]]
            ok = (got == [("C1", "breach", None), ("C2", "verdict", "partial"),
                          ("C5", "verdict", "unsupported")]
                  and bool(db["cut"][0].get("breach")) and db["cut"][0]["text"] not in db["block"]
                  and breach not in db["block"] and len(db["kept"]) == 8)
            d = f"cut {got}; C1 breach {db['cut'][0].get('breach')}"
        except DossierError as e:
            ok, d = False, str(e).replace("\n", " ")[:200]
        case("render: the breach-cut claim first in cut (reason 'breach', verdict null, its "
             "surfaces), not in the block", ok, d)
        put_claims(_toy_claims())
        verdicts.write_text(dump(v), encoding="utf-8")
        kept = [c for c in claims if v[c["id"]] == "supported"]
        cut = [c for c in claims if v[c["id"]] != "supported"]
        block = render_block(kept)
        ok, d = refused(lambda: guard_block(block + f"- {cut[0]['text']}\n", cut, stems_now, []),
                        "guard 2")
        case("12 a cut claim's text in the rendered block -> guard 2", ok, d)
        ok = True
        try:
            guard_block(block, cut, stems_now, [])
        except DossierError:
            ok = False
        case("12 restored: guard 2 passes", ok)
        long_claims = []
        for section, (lo, hi) in COUNTS.items():
            for i in range(max(hi, 1)):
                long_claims.append({"id": f"L{section}{i}", "section": section, "text":
                                    "You " + " ".join(["weigh"] * 37) + " slowly."})
        big = render_block(long_claims)
        ok, d = refused(lambda: guard_block(big, [], stems_now, []), "at most 600")
        case(f"13 a rendered block over 600 words ({len(big.split())}) -> render", ok, d)
        # P9-D_06: render trims an over-600 toy to the cap by the fixed rule. 21 claims of 39
        # words (block 865); E21 cut by verdict (825); then, from the rule by hand: sections tie at
        # 5, 5, 5 -> logos, ethos, pathos in turn, each losing its latest claim (all cite 2
        # passages, all 39 words): E5, E10, E15 (705), E4, E9, E14 (585 <= 600).
        e_claims, k = [], 0
        for section, (lo, hi) in COUNTS.items():
            for i in range(hi):
                k += 1
                tail = ["in", "1700."] if section == "development" else ["slowly."]
                words = ["You", "weigh", "case", str(k)] + ["weigh"] * (35 - len(tail)) + tail
                e_claims.append({"id": f"E{k}", "section": section, "text": " ".join(words),
                                 "passages": ["P001", "P005"] if k % 2 else ["P002", "P009"]})
        put_claims({"claims": e_claims})
        ev = {c["id"]: "supported" for c in e_claims}
        ev["E21"] = "partial"
        verdicts.write_text(dump(ev), encoding="utf-8")
        hand = ["E5", "E10", "E15", "E4", "E9", "E14"]
        try:
            silent(render, root, TOY, verdicts, raw)
            d = read_json(p["dossier"])
            capped = [c["id"] for c in d["cut"] if c.get("reason") == "cap"]
            words = len(d["block"].split())
            ok = words <= MAX_BLOCK_WORDS and capped == hand
            detail = f"block {words} words; trimmed {capped}; by hand {hand}"
        except DossierError as e:
            d, ok, detail = None, False, str(e)[:160]
        case("13 end to end: render trims an over-600 toy to at most 600, by the rule", ok, detail)
        reasons = [(c["id"], c.get("reason"), c["verdict"]) for c in d["cut"]] if d else []
        case("trim: reason 'verdict' on verdict-cut, 'cap' (verdict supported) on trimmed, in order",
             reasons == [("E21", "verdict", "partial")] + [(i, "cap", "supported") for i in hand],
             str(reasons))

        # trim() directly, on hand-built claims (block = 7 heading words + section headings +
        # 1 + words per bullet)
        def mk(cid, section, n, passages=("P001", "P002")):
            return {"id": cid, "section": section, "text": " ".join(["word"] * n),
                    "passages": list(passages)}

        def trimmed(claims):
            return [c["id"] for c in trim(claims)[1]]
        got = trimmed([mk("A1", "ethos", 120), mk("A2", "logos", 120), mk("A3", "logos", 120),
                       mk("A4", "logos", 120),
                       mk("A5", "ethos", 120)])
        case("trim: the largest section loses first (logos 3 vs ethos 2)", got == ["A4"], str(got))
        got = trimmed([mk("B1", "ethos", 150), mk("B2", "logos", 150), mk("B3", "ethos", 150),
                       mk("B4", "logos", 150)])
        case("trim: a section tie goes to the earlier section in SECTIONS (logos before ethos)",
             got == ["B4"], str(got))
        got = trimmed([mk("C1", "logos", 200, ("P001", "P001", "P002")),
                       mk("C2", "logos", 200, ("P003", "P004", "P005")),
                       mk("C3", "logos", 200, ("P001", "P002", "P003", "P004"))])
        case("trim: fewest distinct passages first (the same passage twice counts once)",
             got == ["C1"], str(got))
        got = trimmed([mk("D1", "logos", 205), mk("D2", "logos", 200), mk("D3", "logos", 200)])
        case("trim: then the claim with more words", got == ["D1"], str(got))
        got = trimmed([mk("F1", "logos", 200), mk("F2", "logos", 200), mk("F3", "logos", 200)])
        case("trim: then the claim later in the writer's list", got == ["F3"], str(got))
        at = [mk("G1", "logos", 196), mk("G2", "logos", 196), mk("G3", "logos", 195)]
        over = [mk("G1", "logos", 196), mk("G2", "logos", 196), mk("G3", "logos", 196)]
        n_at, n_over = len(render_block(at).split()), len(render_block(over).split())
        case("trim: a block of exactly 600 words trims nothing",
             n_at == 600 and trimmed(at) == [], f"{n_at} words -> trimmed {trimmed(at)}")
        case("trim: 601 words trims exactly one claim",
             n_over == 601 and len(trimmed(over)) == 1, f"{n_over} words -> trimmed {trimmed(over)}")
        ok, d = refused(lambda: guard_block(f"{BLOCK_HEADING}\n- You argue as Locke did.\n", [],
                                            stems_now, []), "guard 1")
        case("render guard 1 runs over the block", ok, d)
        quiet.close()

    passed = sum(results)
    print(f"\nSELFTEST {'PASSED' if all(results) else 'FAILED'} ({passed} of {len(results)} checks)")
    return 0 if all(results) else 1


# ---- main --------------------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", nargs="?",
                        choices=["sample", "compose", "write", "check", "packet", "render"])
    parser.add_argument("figure_id", nargs="?")
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not (args.command and args.figure_id):
        parser.error("give a command and a figure_id, or --selftest")
    try:
        if args.command == "sample":
            sample(REPO, args.figure_id)
        elif args.command == "compose":
            compose(REPO, args.figure_id, show=args.show)
        elif args.command == "write":
            return asyncio.run(write(REPO, args.figure_id))
        elif args.command == "check":
            check(REPO, args.figure_id, args.file)
        elif args.command == "packet":
            packet(REPO, args.figure_id, args.file)
        elif args.command == "render":
            if not args.file:
                parser.error("render needs <verdicts.json>")
            render(REPO, args.figure_id, args.file)
    except DossierError as error:
        print(f"REFUSED: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
