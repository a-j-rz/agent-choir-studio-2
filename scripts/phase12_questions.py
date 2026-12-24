"""Choosing Phase 12's hundred questions (P12-A_01b, S5): filter a question file, draw the set by a
seed nobody chooses, deal it into ten tranches, and write heldout/phase12_set.json.

    python -m scripts.phase12_questions FILE [--show]                draw the set from FILE
    python -m scripts.phase12_questions --strike CODE --reason TEXT [--show]
                                                                     replace one drawn question
    python -m scripts.phase12_questions --selftest                   synthetic files only

FILE holds lines `code | question`: codes A1-01 to A8-16 (eight A subjects, sixteen each) and B1-01 to
B5-08 (five B kinds, eight each). A blank line, or one beginning with `#`, is skipped.

Removed, each with its reason (in file order; a question is judged once, by the first rule it breaks):

    malformed        not `code | question`, a code outside the ranges, or a code given twice
    length           a question outside 6 to 45 words (whitespace-separated)
    names_figure     a capitalised whole word whose stem is one of the 28 figures' name stems
                     (scripts.dossier.name_stems, the rule its guard 1 uses); the same stem in a
                     lower-case word ("smith") is listed for the owner, not removed
    near_duplicate   embedding cosine 0.90 or more with a question kept earlier in the file, or with
                     any question already in the repository (every string ending in "?" in a JSON
                     file, every line ending in "?" in a text file, under horizons/probe_questions/
                     and heldout/, this script's own outputs excepted). The pinned local embedding
                     model (core.config.EMBEDDING), with no query prefix.

Listed for the owner's read, never removed: lower-case words with a name stem, and capitalised words
that do not start a sentence (the pronoun I excepted).

The draw. Its seed is SHA-256 of (the question file's SHA-256, then the commit HEAD is at), both as hex,
joined by a newline. It refuses a tree that is not clean (`git status --porcelain`), and records the
commit, so the draw can be made again by anyone and chosen by no one. Every random choice is an order
by SHA-256 of (seed, a label, a code): a keyed hash, the same on every machine and Python. From each A
subject the first 10 of that order are drawn, from each B kind the first 4; the rest of each group is
its reserve, in the same order. A group with fewer kept than it needs stops the draw.

The deal: tranche t (1 to 10) gets the t-th drawn question of every A subject, and two B questions of
different kinds: the B kinds in a drawn order, their questions laid end to end (20), tranche t taking
places t and t + 10, which always differ in kind. Also drawn, per question: which stance runs first
and which solo model runs first; and one order over all 100 for the repeats (the runner takes the first
20 in it that went to a ring).

The strike (`--strike CODE --reason TEXT`) replaces one drawn question by the first of its group's
reserve, in its place in its tranche, and records it. Refused once heldout/phase12_freeze.json exists
(the seal: scripts.phase12 freeze).

Output: heldout/phase12_set.json (sorted keys, two-space indent, UTF-8), and its SHA-256 printed. The
terminal shows counts and reasons, never a question, except under --show.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
SET_FILE = ROOT / "heldout" / "phase12_set.json"
FREEZE_FILE = ROOT / "heldout" / "phase12_freeze.json"
OWN_OUTPUTS = {"phase12_set.json", "phase12_freeze.json"}
REPO_QUESTION_DIRS = (ROOT / "horizons" / "probe_questions", ROOT / "heldout")
SCHEMA_VERSION = 1

A_SUBJECTS, A_PER, A_DRAW = 8, 16, 10
B_KINDS, B_PER, B_DRAW = 5, 8, 4
TRANCHES = 10
MIN_WORDS, MAX_WORDS = 6, 45
NEAR = 0.90
STANCES = ("collegiate", "adversarial")
SOLOS = ("terra", "astra")
LINE = re.compile(r"^\s*(?P<code>[AB]\d-\d\d)\s*\|\s*(?P<q>.*\S)\s*$")
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019\u2018][^\W\d_]+)*")
Embed = Callable[[list[str]], list[list[float]]]


def groups() -> dict[str, list[str]]:
    """Every group's codes, in code order: A1 … A8 (16 each), B1 … B5 (8 each)."""
    out = {f"A{s}": [f"A{s}-{n:02d}" for n in range(1, A_PER + 1)] for s in range(1, A_SUBJECTS + 1)}
    out |= {f"B{k}": [f"B{k}-{n:02d}" for n in range(1, B_PER + 1)] for k in range(1, B_KINDS + 1)}
    return out


CODES = {c for cs in groups().values() for c in cs}


def quota(group: str) -> int:
    return A_DRAW if group.startswith("A") else B_DRAW


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def keyed(seed: str, label: str, items: list[str]) -> list[str]:
    """The items ordered by SHA-256 of (seed, label, item): the draw's one source of chance."""
    return sorted(items, key=lambda i: sha(f"{seed}\n{label}\n{i}"))


# ---------------------------------------------------------------- reading and filtering

def parse(text: str) -> tuple[list[tuple[str, str]], list[dict[str, Any]]]:
    """(the well-formed (code, question) pairs in file order, the malformed lines as removals)."""
    kept, removed, seen = [], [], set()
    for n, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = LINE.match(raw)
        if not m:
            removed.append({"line": n, "code": None, "reason": "malformed",
                            "detail": "not `code | question`"})
            continue
        code = m["code"]
        if code not in CODES:
            removed.append({"line": n, "code": code, "reason": "malformed",
                            "detail": "code outside A1-01..A8-16, B1-01..B5-08"})
        elif code in seen:
            removed.append({"line": n, "code": code, "reason": "malformed",
                            "detail": "code given twice"})
        else:
            seen.add(code)
            kept.append((code, m["q"]))
    return kept, removed


def _stems(word: str) -> set[str]:
    from scripts.dossier import _word_stems
    return _word_stems(word)


def name_words(question: str, stems: set[str]) -> tuple[list[str], list[str]]:
    """(capitalised whole words with a name stem, lower-case words with one)."""
    caps, lower = [], []
    for w in _WORD.findall(question):
        if _stems(w) & stems:
            (caps if w[:1].isupper() else lower).append(w)
    return caps, lower


def mid_sentence_capitals(question: str) -> list[str]:
    """Capitalised words that do not begin the question or a sentence in it; the pronoun I excepted."""
    out = []
    for m in _WORD.finditer(question):
        w = m.group()
        if not w[:1].isupper() or w == "I" or w.startswith(("I'", "I\u2019")):
            continue
        before = question[:m.start()].rstrip()
        if before and before[-1] not in ".?!:\"\u201c(":
            out.append(w)
    return out


def repo_questions(dirs=REPO_QUESTION_DIRS) -> list[str]:
    """Every question already in the repository, once each, in path order (see the docstring)."""
    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)
        elif isinstance(o, str):
            yield o
    out: dict[str, None] = {}
    for d in dirs:
        for p in sorted(Path(d).rglob("*")):
            if p.name in OWN_OUTPUTS or not p.is_file():
                continue
            if p.suffix == ".json":
                found = [s.strip() for s in walk(json.loads(p.read_text(encoding="utf-8")))]
            elif p.suffix in (".txt", ".md"):
                found = [re.sub(r"^\s*(?:[*\-]|\d+[.)])\s*", "", line).strip()
                         for line in p.read_text(encoding="utf-8").splitlines()]
            else:
                continue
            for s in found:
                if s.endswith("?") and len(s.split()) >= 3:
                    out.setdefault(s)
    return list(out)


def local_embedder() -> Embed:
    """The pinned local model, each text embedded with no query prefix; vectors are normalised."""
    from retrieval import vectors
    model = vectors.get_model()

    def embed(texts):
        return [list(map(float, vectors.embed_query(model, t, instruction=False))) for t in texts]
    return embed


def cosine(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))  # both normalised


def judge(pairs: list[tuple[str, str]], embed: Embed, stems: set[str],
          existing: list[str]) -> tuple[list[tuple[str, str]], list[dict], list[dict]]:
    """(kept pairs in file order, removals, listings). One rule per question, in the docstring's order."""
    kept, removed, listed = [], [], []
    old = embed(existing) if existing else []
    kept_vecs: list[tuple[str, list[float]]] = []
    for code, q in pairs:
        n = len(q.split())
        caps, lower = name_words(q, stems)
        for w in lower:
            listed.append({"code": code, "kind": "lower_case_name_stem", "word": w})
        if not MIN_WORDS <= n <= MAX_WORDS:
            removed.append({"code": code, "reason": "length", "detail": f"{n} words"})
            continue
        if caps:
            removed.append({"code": code, "reason": "names_figure",
                            "detail": f"{len(caps)} word(s) with a figure's name stem"})
            continue
        v = embed([q])[0]
        near_old = max((cosine(v, o) for o in old), default=0.0)
        near_kept = max(((cosine(v, kv), kc) for kc, kv in kept_vecs), default=(0.0, None))
        if near_kept[0] >= NEAR:
            removed.append({"code": code, "reason": "near_duplicate",
                            "detail": f"cosine {near_kept[0]:.3f} with {near_kept[1]}"})
            continue
        if near_old >= NEAR:
            removed.append({"code": code, "reason": "near_duplicate",
                            "detail": f"cosine {near_old:.3f} with a question in the repository"})
            continue
        for w in mid_sentence_capitals(q):
            listed.append({"code": code, "kind": "capitalised_mid_sentence", "word": w})
        kept.append((code, q))
        kept_vecs.append((code, v))
    return kept, removed, listed


# ---------------------------------------------------------------- the draw and the deal

class DrawStopped(RuntimeError):
    """The draw cannot be made: a dirty tree, or a group with fewer kept than it needs."""


def git_head(root: Path = ROOT) -> str:
    """The commit HEAD is at, refusing a tree that is not clean."""
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root, check=True,
                           capture_output=True, text=True).stdout
    if dirty.strip():
        raise DrawStopped(f"the tree is not clean ({len(dirty.splitlines())} path(s)): commit first")
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True,
                          text=True).stdout.strip()


def seed_of(file_sha256: str, commit: str) -> str:
    return sha(f"{file_sha256}\n{commit}")


def draw(file_bytes: bytes, commit: str, embed: Embed, stems: set[str],
         existing: list[str]) -> dict[str, Any]:
    """The whole set as a dict: pure given its inputs."""
    file_sha = hashlib.sha256(file_bytes).hexdigest()
    seed = seed_of(file_sha, commit)
    pairs, malformed = parse(file_bytes.decode("utf-8"))
    kept, removed, listed = judge(pairs, embed, stems, existing)
    text = dict(kept)
    by_group = {g: [c for c in cs if c in text] for g, cs in groups().items()}
    short = {g: (len(cs), quota(g)) for g, cs in by_group.items() if len(cs) < quota(g)}
    if short:
        raise DrawStopped("fewer kept than needed: " + ", ".join(
            f"{g} {n} of {q}" for g, (n, q) in short.items()))
    drawn, reserve = {}, {}
    for g, cs in by_group.items():
        order = keyed(seed, f"group {g}", cs)
        drawn[g], reserve[g] = order[:quota(g)], order[quota(g):]
    kinds = keyed(seed, "B kinds", [g for g in drawn if g.startswith("B")])
    b_line = [c for k in kinds for c in drawn[k]]
    tranches = []
    for t in range(TRANCHES):
        codes = [drawn[f"A{s}"][t] for s in range(1, A_SUBJECTS + 1)] + [b_line[t], b_line[t + 10]]
        tranches.append({"tranche": t + 1, "codes": codes})
    every = [c for t in tranches for c in t["codes"]]
    order = {c: per_question(seed, c) for c in every}
    return {
        "schema_version": SCHEMA_VERSION,
        "source": {"file_sha256": file_sha, "commit": commit, "seed": seed,
                   "rule": "seed = sha256(file_sha256 + '\\n' + commit); every order by "
                           "sha256(seed + '\\n' + label + '\\n' + code)"},
        "counts": {"lines": len(pairs) + len(malformed), "kept": len(kept),
                   "removed": len(malformed) + len(removed), "drawn": len(every)},
        "removed": malformed + removed,
        "listed": listed,
        "groups": {g: {"drawn": drawn[g], "reserve": reserve[g]} for g in groups()},
        "questions": {c: text[c] for g in groups() for c in drawn[g] + reserve[g]},
        "tranches": tranches,
        "order": order,
        "repeat_order": keyed(seed, "repeats", every),
        "strikes": [],
    }


def per_question(seed: str, code: str) -> dict[str, str]:
    return {"stance_first": keyed(seed, f"stance {code}", list(STANCES))[0],
            "solo_first": keyed(seed, f"solo {code}", list(SOLOS))[0]}


def strike(the_set: dict[str, Any], code: str, reason: str) -> dict[str, Any]:
    """A new set with `code` replaced by the first of its group's reserve, in its place."""
    if not reason.strip():
        raise DrawStopped("--reason needs a reason")
    group = code.split("-")[0]
    g = the_set["groups"].get(group)
    if g is None or code not in g["drawn"]:
        raise DrawStopped(f"{code} is not a drawn question")
    if not g["reserve"]:
        raise DrawStopped(f"{group}'s reserve is empty")
    new = json.loads(json.dumps(the_set))
    g = new["groups"][group]
    by = g["reserve"].pop(0)
    g["drawn"][g["drawn"].index(code)] = by
    g.setdefault("struck", []).append(code)
    for t in new["tranches"]:
        t["codes"] = [by if c == code else c for c in t["codes"]]
    new["order"] = {(by if c == code else c): (per_question(new["source"]["seed"], by)
                                               if c == code else v)
                    for c, v in new["order"].items()}
    new["repeat_order"] = [by if c == code else c for c in new["repeat_order"]]
    new["strikes"].append({"code": code, "reason": reason, "replaced_by": by})
    return new


def to_bytes(the_set: dict[str, Any]) -> bytes:
    return (json.dumps(the_set, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def report(the_set: dict[str, Any], show: bool, say=print) -> None:
    """Counts and reasons; a question only under --show."""
    c = the_set["counts"]
    say(f"lines {c['lines']} · kept {c['kept']} · removed {c['removed']} · drawn {c['drawn']}")
    reasons: dict[str, int] = {}
    for r in the_set["removed"]:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    for reason, n in sorted(reasons.items()):
        say(f"  removed  {reason:<16} {n}")
    for r in the_set["removed"]:
        say(f"           {r.get('code') or 'line ' + str(r.get('line'))}: {r['reason']} ({r['detail']})")
    kinds: dict[str, int] = {}
    for item in the_set["listed"]:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    for kind, n in sorted(kinds.items()):
        say(f"  listed   {kind:<26} {n} (for your read; see the set's `listed`)")
    for s in the_set["strikes"]:
        say(f"  struck   {s['code']} → {s['replaced_by']}")
    for g, v in the_set["groups"].items():
        say(f"  {g}  drawn {len(v['drawn'])} · reserve {len(v['reserve'])}")
    if show:
        for t in the_set["tranches"]:
            for code in t["codes"]:
                say(f"  tranche {t['tranche']:>2}  {code}  {the_set['questions'][code]}")


def write(the_set: dict[str, Any], path: Path = SET_FILE, say=print) -> str:
    data = to_bytes(the_set)
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    say(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name} · "
        f"sha256 {digest}")
    return digest


# ---------------------------------------------------------------- the self-test

def synthetic(drop: dict[str, int] | None = None, extra: list[str] = ()) -> str:
    """A full synthetic question file: every code, each with a made-up question of its own words (made
    from the code's hash, so no two are near). `drop` removes that many lines from a group's end."""
    def word(code, i):
        return "".join(chr(97 + int(ch, 16) % 26) for ch in sha(f"{code}:{i}")[:7])
    lines = []
    for g, codes in groups().items():
        cut = (drop or {}).get(g, 0)
        for code in codes[:len(codes) - cut]:
            w = [word(code, i) for i in range(6)]
            lines.append(f"{code} | Should the {w[0]} {w[1]} keep its {w[2]} when the {w[3]} "
                         f"{w[4]} asks for {w[5]}?")
    return "\n".join([*lines, *extra]) + "\n"


class _Fixed:
    """A stand-in embedder for the self-test: a text's vector is its lower-cased word set's indicator,
    normalised, over a vocabulary that grows across calls (a shorter, older vector is zero beyond its
    end, so zip's dot product is still right). Two texts' cosine is their word overlap."""

    def __init__(self):
        self.dims: dict[str, int] = {}

    def __call__(self, texts):
        rows = []
        for t in texts:
            ws = sorted(set(re.findall(r"[a-z0-9]+", t.lower())))
            for w in ws:
                self.dims.setdefault(w, len(self.dims))
            rows.append(ws)
        out = []
        for ws in rows:
            v = [0.0] * len(self.dims)
            for w in ws:
                v[self.dims[w]] = 1 / (len(ws) ** 0.5)
            out.append(v)
        return out


def selftest() -> int:
    fails: list[str] = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)
            print(f"FAIL  {msg}")

    stems = {"plato", "smith", "marx"}
    commit = "0" * 40
    base = synthetic().encode()
    # 1. The same inputs give the same bytes twice; the seed takes the commit.
    one, two = to_bytes(draw(base, commit, _Fixed(), stems, [])), \
        to_bytes(draw(base, commit, _Fixed(), stems, []))
    check(one == two, "the same inputs gave different bytes")
    other = to_bytes(draw(base, "1" * 40, _Fixed(), stems, []))
    check(json.loads(other)["groups"] != json.loads(one)["groups"],
          "another commit drew the same set: the seed ignores the commit")
    s = json.loads(one)
    check(s["source"]["seed"] == seed_of(hashlib.sha256(base).hexdigest(), commit),
          "the seed is not sha256(file sha + commit)")
    # 2. Every quota holds.
    brief = {"A": 10, "B": 4}  # the brief's quotas, written here, never read from the module
    check(sorted(s["groups"]) == [f"A{i}" for i in range(1, 9)] + [f"B{i}" for i in range(1, 6)],
          f"groups {sorted(s['groups'])}")
    for g, v in s["groups"].items():
        check(len(v["drawn"]) == brief[g[0]], f"{g}: {len(v['drawn'])} drawn, {brief[g[0]]} wanted")
        check(len(v["drawn"]) + len(v["reserve"]) == len(groups()[g]),
              f"{g}: drawn + reserve is not the group")
        order = keyed(s["source"]["seed"], f"group {g}", groups()[g])
        check(v["drawn"] + v["reserve"] == order, f"{g}: the reserve is out of order")
    check(len(s["tranches"]) == TRANCHES, "not ten tranches")
    every = [c for t in s["tranches"] for c in t["codes"]]
    check(len(every) == 100 and len(set(every)) == 100, "the tranches do not hold 100 codes once")
    for t in s["tranches"]:
        subjects = sorted(c.split("-")[0] for c in t["codes"] if c.startswith("A"))
        kinds = [c.split("-")[0] for c in t["codes"] if c.startswith("B")]
        check(subjects == [f"A{i}" for i in range(1, 9)],
              f"tranche {t['tranche']}: A subjects {subjects}")
        check(len(kinds) == 2 and kinds[0] != kinds[1], f"tranche {t['tranche']}: B {kinds}")
    check(sorted(s["repeat_order"]) == sorted(every), "the repeat order is not over the 100")
    check(set(s["order"]) == set(every) and all(
        v["stance_first"] in STANCES and v["solo_first"] in SOLOS for v in s["order"].values()),
        "a per-question order is missing")
    firsts = {v["stance_first"] for v in s["order"].values()}
    check(firsts == set(STANCES), f"stance first is always {firsts}")
    # 3. Planted breaches, each caught with its reason.
    plants = synthetic(extra=[
        "A1-01 | a second line for a code given twice, which is a malformed line here",
        "no bar on this line at all",
        "C9-01 | a code outside the ranges, with enough words to pass the length rule",
    ])
    lines = plants.splitlines()
    planted = {
        "A2-03": "Too short here?",
        "A2-04": "word " * 46 + "?",
        "A2-05": "What would Plato say about a careful neighbour and the harbour lantern?",
        "A2-06": "Should a blacksmith or a smith be paid more for the same careful labour?",
        "A2-07": None,  # set below: an exact copy of A2-02, kept earlier in the file
        "A2-09": "Is the London harbour lantern a public good or a private one, in the end?",
    }
    a202 = next(l for l in lines if l.startswith("A2-02 |")).split("|", 1)[1].strip()
    planted["A2-07"] = a202  # an exact copy of an earlier kept question: cosine 1
    new_lines = []
    for l in lines:
        code = l.split("|", 1)[0].strip()
        new_lines.append(f"{code} | {planted[code]}" if code in planted else l)
    repo_q = next(l for l in lines if l.startswith("A3-05 |")).split("|", 1)[1].strip()
    got = draw("\n".join(new_lines).encode(), commit, _Fixed(), stems, [repo_q])
    why = {r.get("code") or f"line {r['line']}": r["reason"] for r in got["removed"]}
    want = {"A2-03": "length", "A2-04": "length", "A2-05": "names_figure",
            "A2-07": "near_duplicate", "A3-05": "near_duplicate"}
    for code, reason in want.items():
        check(why.get(code) == reason, f"{code}: {why.get(code)} (want {reason})")
    malformed = [r for r in got["removed"] if r["reason"] == "malformed"]
    check(len(malformed) == 3, f"{len(malformed)} malformed lines caught, 3 planted")
    check("A2-06" not in why, "a lower-case 'smith' was removed")
    listed = {(i["code"], i["kind"], i["word"]) for i in got["listed"]}
    check(("A2-06", "lower_case_name_stem", "smith") in listed, "'smith' not listed")
    check(("A2-09", "capitalised_mid_sentence", "London") in listed, "'London' not listed")
    check(not [i for i in got["listed"] if i["word"] == "I"], "the pronoun I was listed")
    check(all(c in got["questions"] for v in got["groups"].values() for c in v["drawn"]),
          "a drawn question without its text")
    # 4. Too few kept: the draw stops.
    try:
        draw(synthetic(drop={"B3": 5}).encode(), commit, _Fixed(), stems, [])
        check(False, "a group with 3 of 4 did not stop the draw")
    except DrawStopped as error:
        check("B3 3 of 4" in str(error), f"the stop says {error}")
    # 5. The strike: the first of the reserve, in place; recorded; reserve shortened.
    g = s["groups"]["A4"]
    victim, nxt = g["drawn"][3], g["reserve"][0]
    struck = strike(s, victim, "probe")
    tr = next(t for t in s["tranches"] if victim in t["codes"])
    tr2 = next(t for t in struck["tranches"] if t["tranche"] == tr["tranche"])
    check(tr2["codes"][tr["codes"].index(victim)] == nxt, "the strike's replacement is misplaced")
    check(struck["groups"]["A4"]["reserve"] == g["reserve"][1:], "the reserve was not taken in order")
    check(struck["strikes"] == [{"code": victim, "reason": "probe", "replaced_by": nxt}],
          "the strike is not recorded")
    check(victim not in struck["repeat_order"] and nxt in struck["repeat_order"],
          "the repeat order still holds the struck question")
    # 6. The tree must be clean: a temporary repository.
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *a: subprocess.run(["git", "-c", "user.name=probe", "-c",  # noqa: E731
                                         "user.email=probe@example.invalid", *a], cwd=tmp,
                                        check=True, capture_output=True)
        run("init", "-q")
        (Path(tmp) / "f").write_text("x")
        run("add", "f")
        run("commit", "-qm", "probe")
        head = git_head(Path(tmp))
        check(len(head) == 40, "no commit read from a clean tree")
        (Path(tmp) / "f").write_text("y")
        try:
            git_head(Path(tmp))
            check(False, "a dirty tree was not refused")
        except DrawStopped:
            pass
    # 7. The terminal shows no question without --show.
    said: list[str] = []
    report(s, show=False, say=said.append)
    check(not any(q in line for line in said for q in s["questions"].values()),
          "a question reached the terminal without --show")
    shown: list[str] = []
    report(s, show=True, say=shown.append)
    check(any(s["questions"][every[0]] in line for line in shown), "--show shows nothing")
    # 8. The real model, once: a paraphrase is near, an unrelated question is not; no query prefix.
    try:
        embed = local_embedder()
    except Exception as error:  # noqa: BLE001
        print(f"FAIL  the local embedding model: {error!r}")
        return 1
    a, b, c = embed(["How should a person govern their own mind?",
                     "How should a person govern their own mind",
                     "What is the best way to store grain through a wet winter?"])
    check(cosine(a, b) >= NEAR > cosine(a, c), f"real model: near {cosine(a, b):.3f}, "
                                              f"far {cosine(a, c):.3f}")
    qs = repo_questions()
    check(len(qs) > 300 and "Is honesty always the best policy?" in qs,
          f"repository questions: {len(qs)}")
    print("SELFTEST PASSED" if not fails else f"SELFTEST FAILED ({len(fails)})")
    return 0 if not fails else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--strike", metavar="CODE")
    parser.add_argument("--reason")
    parser.add_argument("--show", action="store_true", help="print the questions themselves")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if (args.file is None) == (args.strike is None):
        parser.error("give a question file, or --strike CODE --reason TEXT")
    if (args.strike is None) != (args.reason is None):
        parser.error("--strike and --reason go together")
    try:
        if args.strike:
            if FREEZE_FILE.exists():
                raise DrawStopped("the set is sealed (heldout/phase12_freeze.json): no strike")
            the_set = strike(json.loads(SET_FILE.read_text(encoding="utf-8")), args.strike,
                             args.reason)
        else:
            from scripts.dossier import name_stems
            commit = git_head()
            the_set = draw(args.file.read_bytes(), commit, local_embedder(), name_stems(),
                           repo_questions())
    except DrawStopped as error:
        print(f"stopped: {error}")
        return 1
    report(the_set, args.show)
    write(the_set)
    return 0


if __name__ == "__main__":
    sys.exit(main())
