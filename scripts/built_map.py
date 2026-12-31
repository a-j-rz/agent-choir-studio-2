"""The architecture page's data and its still picture, from the parts' own file, the code and two saved runs.

    python -m scripts.built_map              # writes docs/built/data.json and docs/built/built.svg
    python -m scripts.built_map --check      # writes nothing; exit 1, naming every reason
    python -m scripts.built_map --selftest   # writes nothing: each fault, made on purpose, is named

docs/built/components.json holds the words, written by hand, one entry for each part; docs/built/index.html
fetches data.json and draws it. The rule: a number in those words is never typed. It is {name}, filled here
from the code (facts) or from an example run's counts; {name:word} and {name:Word} spell it. So a limit
changed in the config makes data.json stale, and --check says so. What may be typed: "one", "first" and
"second", which are as often no number at all, and the names in NOT_NUMBERS.

--check also fails where a part names a file, a line or a config key that isn't there, and where a role in
core/config.py that takes part in a run has no part on the page. A new role takes part unless it is added
to OFFLINE_ROLES.

Example runs. Only whole-number counts are read from a trace, and no words (counts): the page carries a run's
id, its label from components.json, and those. Where the traces are here, the page is also searched for
anything the run's question, figures or answer said (spoken). traces/ is not in the repository: where a
run's folder is missing, the counts already in data.json stand, and the script says so.

Deterministic: no timestamp, no commit hash. Zero model calls; no corpus text is read. The cards' lines of
text are broken here, so the page and the picture draw the same thing.
"""

import argparse
import copy
import hashlib
import html
import json
from pathlib import Path
import re
import sys
import tempfile

from choir import ring
from core import config
from core.trace import TRACES_DIR
from host import cast, score
from host.records import DIMENSIONS, DimensionScore

REPO = Path(__file__).resolve().parent.parent
BUILT = REPO / "docs" / "built"
PARTS, DATA, PICTURE = BUILT / "components.json", BUILT / "data.json", BUILT / "built.svg"
PICTURE_MAX_BYTES = 150_000
WIDTH, HEIGHT = 1140, 632
KINDS = ("model", "code", "function")
WORDS = ("name", "small", "what", "given", "never", "holds", "ran", "ran_alone")  # what a person reads
FIELDS = {"id", "name", "small", "kind", "box", "stack", "what", "given", "never", "holds", "files", "says",
          "config"}
OPTIONAL = {"prebuilt", "ran", "ran_alone", "quiet_if"}
# Offline tooling, never part of a run (core/config.py says so of each). Two have a part all the same.
OFFLINE_ROLES = {"builder", "normaliser", "normaliser_confirm", "dossier_writer",
                 "writer", "describer"}  # V2.1: beside a run, when the asker wants it, and never in one
NOT_NUMBERS = ("BM25",)  # a name with a digit in it
SPELLED = ("nought one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
           "sixteen seventeen eighteen nineteen twenty").split()
TYPED = re.compile(r"\d|\b(?:" + "|".join(SPELLED[2:]) + r"|thirty|forty|fifty|sixty|seventy|eighty|ninety|"
                   r"hundred|thousand|twice|thrice|dozen)\b", re.IGNORECASE)
PLACE = re.compile(r"\{(\w+)(?::(word|Word))?\}")


class Refused(Exception):
    """The page cannot be built: the message is every reason, one a line."""


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- numbers, from the code

def facts(root: Path = REPO) -> dict[str, int | str]:
    """Every number, and the two model names, that a part's words may use."""
    c = config
    senses = [load(p)["senses"] for p in sorted((root / "horizons" / "lineages").glob("*.json"))]
    roster = load(root / "host" / "roster.json")["figures"]
    top = max(DimensionScore.model_fields["score"].annotation.__args__)
    return {
        "roster": sum(f["corpus"] == "built" for f in roster),
        "dossiers": len(load(root / "dossiers" / "ADOPTED.json")["adopted"]),
        "concepts": len(senses), "senses": sum(map(len, senses)),
        "dimensions": c.EMBEDDING.dimensions, "depth": c.RETRIEVAL.candidate_depth,
        "results": c.RETRIEVAL.results_per_search, "searches_max": c.RETRIEVAL.searches_per_turn,
        "opens_max": c.RETRIEVAL.opens_per_turn, "cast": cast.CAST_SIZE, "cast_passages": cast.SEARCH_PASSAGES,
        "dimensions_scored": len(DIMENSIONS), "score_top": top, "score_max": top * len(DIMENSIONS),
        "debate_from": score.TOKEN_RING_FROM, "alone_to": score.TOKEN_RING_FROM - 1,
        "rounds_max": ring.LAST_ROUND, "oracle_max": c.ORACLE.requests_per_turn,
        "concept_words": c.ORACLE.concept_max_words, "research_searches": c.RESEARCH_MAX_QUERIES,
        "research_pages": c.RESEARCH_MAX_FETCHES, "cap": f"${c.CALLS.run_cap_usd:.2f}",
        "busy_retries": len(c.CALLS.busy_retry_waits_s),
        "model_first": c.ROLES["figure"].model, "model_later": c.ROLES["figure_ring"].model,
    }


def config_value(key: str):
    """What core.config holds at a dotted key; LookupError where it holds nothing."""
    name, *rest = key.split(".")
    if not name.isupper() or not hasattr(config, name):
        raise LookupError(key)
    value = getattr(config, name)
    for step in rest:
        if hasattr(value, "keys") and step in value:
            value = value[step]
        elif not hasattr(value, "keys") and step in getattr(type(value), "model_fields", {}):
            value = getattr(value, step)
        else:
            raise LookupError(key)
    if isinstance(value, config.RoleConfig):
        return f"{value.model}, {value.reasoning_effort} effort"
    if isinstance(value, dict):
        return ", ".join(f"{k} {v:g}" for k, v in value.items())
    if isinstance(value, tuple):
        return ", ".join(f"{v:g}" for v in value)
    return value if isinstance(value, str) else f"{value:g}"


# ---------------------------------------------------------------- counts, from a saved run

def events_of(folder: Path) -> list[dict]:
    with (folder / "events.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def counts(events: list[dict]) -> dict[str, int]:
    """One run in whole numbers. Nothing else of a trace ever reaches the page."""
    def of(kind):
        return [e for e in events if e["type"] == kind]
    trips = of("round_trip")

    def calls(*roles):
        return sum(e["role"] in roles for e in trips)
    later, first_calls, later_calls = set(), 0, 0
    for e in events:  # a figure's calls belong to the turn it was last bound for
        if e["type"] == "figure_bound" and (e.get("round") or 1) > 1:
            later.add(e["figure"])
        elif e["type"] == "round_trip" and e["role"] == "figure":
            later_calls += e["figure"] in later
            first_calls += e["figure"] not in later
    checks = [e["payload"] for e in of("citation_check")]
    report = of("detective_report")[-1]["payload"]
    packs = [e["payload"]["pack"] for e in of("fact_pack")]
    return {
        "events": len(events), "calls": len(trips), "retries": len(of("round_trip_retry")),
        "host_calls": calls("host"), "check_calls": calls("host_intervention"),
        "research_calls": calls("researcher"),
        "facts": sum(len(g["claims"]) for p in packs for g in p["gaps"]),
        "figure_calls": calls("figure"), "first_calls": first_calls, "later_calls": later_calls,
        "oracle_calls": calls("oracle"), "oracle_refused": len(of("oracle_request_refused")),
        "oracle_asked": len(of("oracle_request")) + len(of("oracle_request_refused")),
        "editor_calls": calls("editor"), "detective_calls": calls("detective"),
        "turns": len(of("figure_bound")), "rounds": len(of("round_complete")),
        "seats": len({e["figure"] for e in of("figure_bound")}),
        "dossiers_given": sum(x is not None for x in of("dossier_arm")[-1]["payload"]["dossiers"].values()),
        "searches": len(of("corpus_search")), "opens": len(of("passage_opened")),
        "shelves": len(of("cast_corpus_search")[-1]["payload"]["figures"]),
        "embedded": len(of("corpus_search")) + len(of("cast_corpus_search")[-1]["payload"]["figures"]),
        "cited": sum(len(c["cited"]) for c in checks),
        "cited_not_opened": sum(len(c["cited_not_opened"]) for c in checks),
        "score": of("host_scoring")[-1]["payload"]["governing_total"],
        "hard": report["hard"], "soft": report["soft"],
    }


def spoken(events: list[dict]) -> list[str]:
    """Everything the run's question, figures and answer said: what may not be on the page."""
    def strings(x):
        if isinstance(x, str):
            yield x
        elif isinstance(x, dict):
            for v in x.values():
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)
    kinds = ("host_triage", "host_decision_record", "choir_input", "contribution", "ring_turn",
             "editor_synthesis", "user_response", "host_classification", "run_started")
    return [s for e in events if e["type"] in kinds for s in strings(e["payload"])]


def runs_of(text: str, n: int) -> set[tuple[str, ...]]:
    words = re.findall(r"[^\W_]+", text.lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


SAID_WORDS = 6  # this many words together, the same in both, is something that was said


# ---------------------------------------------------------------- the words

def spell(value, how: str | None) -> str:
    if how is None:
        return str(value)
    if not isinstance(value, int) or not 0 <= value < len(SPELLED):
        raise LookupError(f"{value!r} cannot be spelled")
    return SPELLED[value] if how == "word" else SPELLED[value].capitalize()


def fill(text: str, values: dict) -> str:
    return PLACE.sub(lambda m: spell(values[m.group(1)], m.group(2)), text)


def words_of(entry: dict, fields) -> list[tuple[str, str]]:
    return [(f, t) for f in fields for t in (entry[f] if isinstance(entry.get(f), list) else [entry.get(f)]) if t]


def problems(source: dict, values: dict, root: Path = REPO) -> list[str]:
    """Everything wrong with components.json, each named. Empty: it can be built."""
    out, ids = [], [p.get("id") for p in source["parts"]]
    count_names = set(COUNT_NAMES)

    def typed(where, field, text, allowed):
        bare = PLACE.sub("", text)
        for name in NOT_NUMBERS:
            bare = bare.replace(name, "")
        found = TYPED.search(bare)
        if found:
            out.append(f"{where}: {field} has a number typed by hand ({found.group()!r} in {text[:60]!r})")
        for m in PLACE.finditer(text):
            if m.group(1) not in allowed:
                out.append(f"{where}: {field} asks for {{{m.group(1)}}}, which the code does not give")
        if "{" in bare or "}" in bare:
            out.append(f"{where}: {field} has a brace that fills nothing ({text[:60]!r})")

    if len(set(ids)) != len(ids):
        out.append("two parts have one id")
    for p in source["parts"]:
        where = f"part {p.get('id')}"
        if not FIELDS <= set(p) <= FIELDS | OPTIONAL or p["kind"] not in KINDS:
            out.append(f"{where}: its fields or its kind are not the ones a part has "
                       f"({sorted(FIELDS - set(p)) + sorted(set(p) - FIELDS - OPTIONAL)})")
            continue
        for field, text in words_of(p, WORDS):
            typed(where, field, text, set(values) | (count_names if field.startswith("ran") else set()))
        for file in p["files"]:
            if not (root / file).exists():
                out.append(f"{where}: {file} does not exist")
        for place in p["says"]:
            file, _, line = place.partition("::")
            if not (root / file).is_file():
                out.append(f"{where}: {file} does not exist")
            elif not line or line not in (root / file).read_text(encoding="utf-8"):
                out.append(f"{where}: {file} does not say {line!r}")
        for key in p["config"]:
            try:
                config_value(key)
            except LookupError:
                out.append(f"{where}: core/config.py has no {key}")
        if p.get("quiet_if") not in {None, *count_names}:
            out.append(f"{where}: quiet_if names no count ({p['quiet_if']})")
    shown = {key.removeprefix("ROLES.") for p in source["parts"] for key in p.get("config", [])
             if key.startswith("ROLES.")}
    out += [f"role {role} in core/config.py takes part in a run and has no part on the page"
            for role in config.ROLES if role not in OFFLINE_ROLES | shown]
    for s in source["stages"]:
        for field in ("name", "words"):
            typed(f"stage {s['name']}", field, s[field], set(values))
        out += [f"stage {s['name']}: no part {i}" for i in s["parts"] if i not in ids]
    out += [f"a crossing names no part ({pair})" for pair in source["crossings"] if not set(pair) <= set(ids)]
    # The page says the first round's model is the cheapest and the later one stronger.
    price = {name: p.output for name, p in config.PRICES.items()}
    first, later = values["model_first"], values["model_later"]
    if price[first] != min(price.values()) or price[later] <= price[first]:
        out.append(f"the page calls {first} the cheapest model and {later} a stronger one; the prices don't")
    return out


# ---------------------------------------------------------------- the picture

def wide(text: str, size: float, bold: bool = False) -> float:
    """About how wide Inter or Arial sets it: for breaking a line, with some room to spare."""
    narrow = sum(ch in "iljtfrI.,:'’ " for ch in text)
    return size * (.31 * narrow + .56 * (len(text) - narrow)) * (1.06 if bold else 1)


def broken(text: str, room: float, size: float, bold: bool = False) -> list[str]:
    """One line if it fits; else as few as fit, each break where the longest line is shortest."""
    words = text.split()
    if wide(text, size, bold) <= room or len(words) == 1:
        return [text]
    best = min(range(1, len(words)), key=lambda i: max(wide(" ".join(words[:i]), size, bold),
                                                       wide(" ".join(words[i:]), size, bold)))
    halves = [" ".join(words[:best]), " ".join(words[best:])]
    if max(wide(h, size, bold) for h in halves) <= room or len(words) == 2:
        return halves
    lines, line = [], ""
    for w in words:
        if line and wide(f"{line} {w}", size, bold) > room:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return [*lines, line]


def lines_of(name: str, small: str, box: list[int]) -> list[list]:
    """A card's lines: [words, 1 for the name or 0 for the small line, y]. The page and the picture draw these."""
    x, y, w, h = box
    rows = ([(t, 1) for t in broken(name, w - 12, 16, True)] + [(t, 0) for t in broken(small, w - 8, 13.6)])
    top = y + h / 2 - (len(rows) - 1) * 9 + 5
    return [[t, bold, top + i * 18] for i, (t, bold) in enumerate(rows)]


INK, MUTED, RULE, BLUE, ORANGE, PALE = "#14110f", "#6b6660", "#bdb7ae", "#1d2bd8", "#c24a1f", "#fbe9dc"


def picture(data: dict) -> bytes:
    """The whole picture, nothing chosen, as a still image: its own white ground, so it reads on any page, and
    only fonts a machine already has."""
    e = html.escape
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-14 -10 {WIDTH + 28} {HEIGHT + 20}" width="{WIDTH + 28}" '
           f'height="{HEIGHT + 20}" role="img" aria-labelledby="t d" font-family="Inter,Helvetica,Arial,sans-serif">',
           '<title id="t">How Agent Choir Studio is built</title>',
           '<desc id="d">AI models are above a line and software is below it. At the left is what is prebuilt; at the '
           'right, what happens in a run. Arrows cross the line between each model and the code it works with. '
           + e("; ".join(f"{p['name']}: {p['small']}" for p in data["parts"])) + ".</desc>",
           f'<rect x="-14" y="-10" width="{WIDTH + 28}" height="{HEIGHT + 20}" fill="#fff"/>',
           f'<rect width="{WIDTH}" height="206" fill="{PALE}" opacity=".4"/>']

    def label(x, y, text, size, fill, weight=600):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}">{e(text)}</text>')
    label(16, 30, "Prebuilt", 18, INK)
    label(268, 30, "In a run", 18, INK)
    label(16, 174, "AI models", 18, ORANGE)
    label(16, 194, "Language-driven. Probabilistic.", 14, MUTED)
    label(16, 230, "Software", 18, BLUE)
    label(16, 249, "Code-driven. Deterministic.", 14, MUTED)
    out.append(f'<path d="M0 206H{WIDTH}" stroke="{INK}" stroke-width="2.5"/>'
               f'<path d="M251 10V{HEIGHT - 10}" stroke="{RULE}" stroke-width="1.5" stroke-dasharray="3 6"/>'
               f'<path d="{"".join(data["links"])}" stroke="{RULE}" stroke-width="1.5" fill="none"/>')
    for c in data["crossings"]:
        out.append(f'<path d="{c["line"]}{c["heads"]}" stroke="{ORANGE}" stroke-width="2" fill="none"/>')
    for p in data["parts"]:
        x, y, w, h = p["box"]
        paint = (PALE, ORANGE) if p["kind"] == "model" else ("#fff", RULE)
        for i in range(p["stack"] - 1, -1, -1):
            out.append(f'<rect x="{x + i * 4}" y="{y - i * 4}" width="{w}" height="{h}" fill="{paint[0]}" '
                       f'stroke="{paint[1]}" stroke-width="1.5"/>')
        for text, bold, at in p["lines"]:
            out.append(f'<text x="{x + w / 2:g}" y="{at:g}" text-anchor="middle" '
                       + (f'font-size="15.5" font-weight="600" fill="{INK}"' if bold
                          else f'font-size="13" fill="{MUTED}"') + f'>{e(text)}</text>')
    return ("\n".join(out) + "\n</svg>\n").encode("utf-8")


# ---------------------------------------------------------------- the page's data

def crossing(pair: list[str], parts: dict[str, dict]) -> dict:
    """Down from the model to its code, and back up: between the two cards, at the model's middle."""
    (x, y, w, h), below = parts[pair[0]]["box"], parts[pair[1]]["box"][1]
    mid, foot = x + w // 2, y + h
    return {"parts": pair, "line": f"M{mid - 12} {below}V{foot}M{mid + 12} {foot}V{below}",
            "heads": f"M{mid - 17} {foot + 13}l5 -11 5 11M{mid + 7} {below - 13}l5 11 5 -11"}


def example(entry: dict, n: dict[str, int], source: dict, values: dict) -> dict:
    """One example run: its counts, and for each part its line, or that it took no part."""
    alone, parts = n["rounds"] == 0, {}
    for p in source["parts"]:
        template = (alone and p.get("ran_alone")) or p.get("ran")
        if p.get("quiet_if") and n[p["quiet_if"]] == 0:
            parts[p["id"]] = {"quiet": True, "ran": "It took no part.",
                              "lines": lines_of(fill(p["name"], values), "took no part", p["box"])}
        elif template:
            parts[p["id"]] = {"ran": fill(template, {**values, **n})}
    return {"id": entry["id"], "label": entry["label"], "short": entry["short"], "counts": n, "parts": parts}


COUNT_NAMES = ("events calls retries host_calls check_calls research_calls facts figure_calls first_calls "
               "later_calls oracle_calls oracle_refused oracle_asked editor_calls detective_calls turns rounds "
               "seats dossiers_given searches opens shelves embedded cited cited_not_opened score hard soft").split()


def build(source: dict | None = None, root: Path = REPO, traces: Path = TRACES_DIR) -> tuple[dict, list[str]]:
    """(the page's data, the runs whose counts were kept because their traces are not here)."""
    source = source or load(root / "docs" / "built" / "components.json")
    values = facts(root)
    wrong = problems(source, values, root)
    if wrong:
        raise Refused("\n".join(wrong))
    saved = {}
    if (root / "docs" / "built" / "data.json").is_file():
        saved = {r["id"]: r["counts"] for r in load(root / "docs" / "built" / "data.json")["runs"]}
    parts = []
    for p in source["parts"]:
        name, small = fill(p["name"], values), fill(p["small"], values)
        parts.append({"id": p["id"], "name": name, "small": small, "kind": p["kind"],
                      "prebuilt": bool(p.get("prebuilt")), "box": p["box"], "stack": p["stack"],
                      "lines": lines_of(name, small, p["box"]), "what": fill(p["what"], values),
                      "given": [fill(t, values) for t in p["given"]],
                      "never": [fill(t, values) for t in p["never"]], "holds": fill(p["holds"], values),
                      "files": p["files"], "says": [s.split("::", 1) for s in p["says"]],
                      "config": [[key, config_value(key)] for key in p["config"]]})
    kept, runs, said = [], [], []
    for entry in source["runs"]:
        folder = traces / entry["id"]
        if (folder / "events.jsonl").is_file():
            events = events_of(folder)
            n = counts(events)
            said.append((entry["id"], spoken(events)))
        elif entry["id"] in saved:
            n = saved[entry["id"]]
            kept.append(entry["id"])
        else:
            raise Refused(f"run {entry['id']}: no trace here, and no counts saved in data.json")
        runs.append(example(entry, n, source, values))
    data = {"parts": parts, "links": source["links"],
            "crossings": [crossing(pair, {p["id"]: p for p in parts}) for pair in source["crossings"]],
            "stages": [{"name": fill(s["name"], values), "parts": s["parts"], "words": fill(s["words"], values)}
                       for s in source["stages"]], "runs": runs}
    private(data, said)
    return data, kept


def private(data: dict, said: list[tuple[str, list[str]]]) -> None:
    """Refused unless each run is its counts and our own words, and nothing that was said in it."""
    wrong = []
    for r in data["runs"]:
        if (set(r) != {"id", "label", "short", "counts", "parts"} or set(r["counts"]) != set(COUNT_NAMES)
                or not all(type(v) is int for v in r["counts"].values())):
            wrong.append(f"run {r['id']}: it holds something other than its counts")
    page = runs_of(json.dumps(data, ensure_ascii=False), SAID_WORDS)
    for run_id, texts in said:
        if any(runs_of(t, SAID_WORDS) & page for t in texts):
            wrong.append(f"run {run_id}: the page holds something that was said in it")
    if wrong:
        raise Refused("\n".join(wrong))


def render(data: dict) -> bytes:
    return (json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def outputs(source: dict | None = None, root: Path = REPO, traces: Path = TRACES_DIR):
    data, kept = build(source, root, traces)
    still = picture(data)
    if len(still) >= PICTURE_MAX_BYTES:
        raise Refused(f"built.svg would be {len(still)} bytes, not under {PICTURE_MAX_BYTES}")
    return {"data.json": render(data), "built.svg": still}, kept


def check(source: dict | None = None, root: Path = REPO, traces: Path = TRACES_DIR) -> list[str]:
    """Every reason the files on disk are not what would be written. Writes nothing."""
    try:
        fresh, _ = outputs(source, root, traces)
    except Refused as error:
        return str(error).splitlines()
    out = []
    for name, want in fresh.items():
        path = root / "docs" / "built" / name
        if not path.is_file():
            out.append(f"docs/built/{name} does not exist")
        elif path.read_bytes() != want:
            out.append(f"docs/built/{name} is stale: the parts, the code or a run's counts have changed")
    return out


# ---------------------------------------------------------------- selftest

def _case(label, ok, detail="") -> bool:
    print(f"  {label:<74} {'PASS' if ok else 'FAIL'}{'  ' + str(detail) if detail and not ok else ''}")
    return not ok


def selftest() -> int:
    """Each fault made on purpose, on a copy in memory, and named by check(). Writes nothing here."""
    source, failures = load(PARTS), 0

    def changed(fn):
        s = copy.deepcopy(source)
        fn({p["id"]: p for p in s["parts"]}, s)
        return check(s)

    def names(label, found, *wanted):
        return _case(label, any(all(w in line for w in wanted) for line in found), found[:3])
    failures += _case("(a) as it stands, nothing is wrong", not check(), check()[:3])
    failures += names("(b) a file that doesn't exist",
                      changed(lambda p, s: p["idx"]["files"].append("retrieval/nowhere.py")),
                      "part idx", "retrieval/nowhere.py does not exist")
    failures += names("(c) a line its file doesn't have",
                      changed(lambda p, s: p["h2"]["says"].append("host/score.py::OVERRIDE =")),
                      "part h2", "does not say 'OVERRIDE ='")
    for key in ("ORACLE.nothing", "NOTHING.at_all", "ROLES.nobody"):
        failures += names(f"(d) a config key that isn't there: {key}",
                          changed(lambda p, s: p["o2"]["config"].append(key)), "part o2", f"no {key}")
    shelves = len(load(REPO / "host" / "roster.json")["figures"])  # the true count, typed by hand, is still refused
    for field, text in (("what", f"It reads {shelves} shelves."), ("small", "four at a time"), ("holds", "Twice at most."),
                        ("name", "Twenty shelves"), ("ran", "51 calls.")):
        failures += names(f"(e) a number typed by hand in {field}: {text}",
                          changed(lambda p, s: p["f1"].update({field: text})), "part f1", "typed by hand")
    failures += names("(e) … in a list", changed(lambda p, s: p["h1"]["given"].append("3 passages")),
                      "part h1", "typed by hand")
    failures += names("(e) … in a stage", changed(lambda p, s: s["stages"][5].update(name="Choose four")),
                      "stage Choose four", "typed by hand")
    failures += names("(f) a place that nothing fills", changed(lambda p, s: p["f1"].update(what="{cats} cats")),
                      "part f1", "{cats}")

    real = config.ROLES
    config.ROLES = {**real, "umpire": real["host"]}
    try:
        found = check()
    finally:
        config.ROLES = real
    failures += names("(g) a role that takes part in a run, with no part", found, "role umpire", "no part")
    failures += names("(g) … and one whose part stopped naming it",
                      changed(lambda p, s: p["h1"].update(config=["ROLES.host"])), "role host_intervention")

    for name, limit, value in (("ORACLE", "requests_per_turn", 2), ("RETRIEVAL", "searches_per_turn", 5),
                               ("CALLS", "run_cap_usd", 0.75)):
        was = getattr(config, name)
        setattr(config, name, was.model_copy(update={limit: value}))
        try:
            found = check()
        finally:
            setattr(config, name, was)
        failures += names(f"(h) {name}.{limit} changed, data.json not written again", found, "data.json is stale")
    swap = config.ROLES
    config.ROLES = {**swap, "figure": swap["figure_ring"]}
    try:
        found = check()
    finally:
        config.ROLES = swap
    failures += names("(h) round one no longer on the cheapest model", found, "cheapest")

    here = [r for r in source["runs"] if (TRACES_DIR / r["id"] / "events.jsonl").is_file()]
    if len(here) < len(source["runs"]):
        print("  (i)-(j) the example runs' traces are not here: made runs only")
    for r in here:
        events = events_of(TRACES_DIR / r["id"])
        question = next(e["payload"]["canonical_question"] for e in events if e["type"] == "choir_input")
        said = next(e["payload"]["contribution"]["position"] for e in events if e["type"] == "contribution")
        for what, text in (("question", question), ("figure's words", said)):
            failures += names(f"(i) the {what} of {r['id'][-4:]} on the page",
                              changed(lambda p, s: next(x for x in s["runs"] if x["id"] == r["id"])
                                      .update(label=text)), r["id"], "said in it")
    data, _ = build(source)
    bad = copy.deepcopy(data)
    bad["runs"][0]["counts"]["events"] = "a word"
    try:
        private(bad, [])
        found = []
    except Refused as error:
        found = str(error).splitlines()
    failures += names("(i) a count that is not a whole number", found, "other than its counts")
    made = [("a made run", ["What is the use of a very quiet question?"])]
    bad = copy.deepcopy(data)
    bad["stages"][0]["words"] += " what is the use of a very quiet question"
    try:
        private(bad, made)
        found = []
    except Refused as error:
        found = str(error).splitlines()
    failures += names("(i) a made run's question on the page", found, "a made run", "said in it")

    with tempfile.TemporaryDirectory() as tmp:
        kept = build(source, traces=Path(tmp))
        failures += _case("(j) with no traces here, the saved counts stand, and it says which",
                          kept[0] == data and kept[1] == [r["id"] for r in source["runs"]], kept[1])
    quiet = {r["id"]: sorted(i for i, p in r["parts"].items() if p.get("quiet")) for r in data["runs"]}
    failures += _case("(k) a part is quiet in a run exactly where its count is nought",
                      all((data_run["counts"][p["quiet_if"]] == 0) == (p["id"] in quiet[data_run["id"]])
                          for data_run in data["runs"] for p in source["parts"] if p.get("quiet_if")), quiet)
    fresh, _ = outputs(source)
    failures += _case("(l) two builds give the same bytes", fresh == outputs(source)[0])
    still = fresh["built.svg"].decode("utf-8")
    failures += _case("(m) the picture: under its limit, no address, no font to fetch, every part named",
                      len(fresh["built.svg"]) < PICTURE_MAX_BYTES and "url(" not in still and "href" not in still
                      and still.count("http") == 1 and "@font-face" not in still
                      and all(html.escape(p["name"]) in still for p in data["parts"]))
    page = (BUILT / "index.html").read_text(encoding="utf-8")
    script = page[page.find("<script>"):]
    failures += _case("(n) the page writes text by textContent only, and fetches only its own data",
                      not any(w in script for w in ("innerHTML", "insertAdjacentHTML", "outerHTML"))
                      and re.findall(r"fetch\(([^)]*)\)", script) == ["'data.json'"])
    print("\nSELFTEST", "PASSED" if not failures else f"FAILED ({failures})")
    return 0 if not failures else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.check:
        found = check()
        for reason in found:
            print(f"FAIL  {reason}")
        print("check: FAILED" if found else "current: docs/built/data.json and docs/built/built.svg")
        return 1 if found else 0
    try:
        files, kept = outputs()
    except Refused as error:
        print(f"REFUSED: {error}")
        return 1
    for name, data in files.items():
        (BUILT / name).write_bytes(data)
        print(f"wrote docs/built/{name} · {len(data)} bytes · sha256 {hashlib.sha256(data).hexdigest()}")
    for run_id in kept:
        print(f"{run_id}: its trace is not here, so its counts are the ones already saved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
