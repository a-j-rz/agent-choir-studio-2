"""Epistemic Horizons: shared concept lineages + one figure profile -> a compiled Horizon (E1).

A *lineage* is one concept through time: an ordered list of era-specific *senses*, each with
the traditions it reached and from when. A *profile* says where one figure stood: a horizon
year, the traditions it stood in, and reviewed exceptions. Compiling is deterministic set
arithmetic — no model, no judgement:

  available   a sense with an available_in entry in one of the traditions the figure carries
              (its profile's, and every tradition they inherit, traditions.json; Decisions
              K16), dated at or before the horizon year — then exceptions override
              (include true / false)
  per lineage available_sense = the last available sense in list order (or null)
              each unavailable sense is split by date, not by tradition:
              beyond    = its earliest available_in year is after the horizon year — it did
                          not exist anywhere yet; list order, bridge_distance 1..n
              unreached = it already existed somewhere, but not for this figure; list order
              (Why by date: under a tradition-based split, a figure whose only tradition is
              greco-roman would see every modern sense as "unreached" — beyond would be empty
              and bridge distance would never be computed.)
  breach (global, by stems) = stem sequences of every beyond/unreached sense's terms minus
              stem sequences of every available sense's terms, where the available entry covers
              the candidate: it matches by stems, or it spells every one of the candidate's
              terms (P11-A_02; a fully spelled entry hides no word it does not spell). A term is matched as the
              sequence of stems retrieval.bm25.analyse gives it — the same tokeniser and
              stemmer as BM25 — so "habits" is cancelled by "habit". Acronym plurals do not
              stem to their singulars ("SSRIs" -> ssris), and digits are dropped ("DSM-5"
              -> dsm): those belong in the content, not in a matcher rule.
  spelled terms (Decisions O18): a sense may list some of its one-word terms in
              spelled_terms. A breach entry whose terms are all spelled matches only where the
              word as written is one of those spellings (or that spelling plus "'s"); a capital
              in a spelling must match as written, so "AI" is not French "ai" and "statistics"
              is not "statists". One unspelled term in the entry and it matches by stems alone.

find_breaches(text, compiled) reports every breach stem sequence found contiguously in a text.

The compiled file is what is reviewed and committed; sources_sha256 makes it detectably stale.
"""

import hashlib
import json
from pathlib import Path
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

from retrieval.bm25 import analyse, cased_tokens


SCHEMA_VERSION = "1"  # lineage, profile and traditions files
COMPILED_SCHEMA_VERSION = "3"  # 3: optional spellings on a stem entry (spelled terms)
COMPILER_VERSION = "5"  # 5: a fully spelled available entry hides only the candidates it spells (P11-A)
# 4: a figure carries its traditions' inherited traditions (K16)
HORIZONS_DIR = Path(__file__).resolve().parent.parent / "horizons"
LCC_CLASSES = frozenset("ABCDEFGHJKLMNPQRSTUVZ")  # Library of Congress main classes


class HorizonError(Exception):
    """A Horizon source file or set of files is invalid. The message lists every problem."""


def _not_zero(year: int) -> int:
    if year == 0:
        raise ValueError("year 0 does not exist; use -1 for 1 BCE and 1 for 1 CE")
    return year


Year = Annotated[int, AfterValidator(_not_zero)]  # BCE negative: -50 is 50 BCE
Confidence = Literal["high", "medium", "low"]


def term_stems(term: str) -> tuple[str, ...]:
    """The term as BM25 sees it: its sequence of stems. Matching is on these."""
    return tuple(stem for _, stem in analyse(term))


def norm_term(term: str) -> str:
    """Terms compare trimmed and case-insensitive; a multi-word term stays one term."""
    return term.strip().lower()


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Tradition(_Frozen):
    tradition_id: str
    label: str
    # Traditions this one carries (Decisions K16): direct parents only; carried() follows them.
    inherits: list[str] = Field(default_factory=list)


class TraditionList(_Frozen):
    schema_version: Literal["1"]
    traditions: list[Tradition]


class AvailableIn(_Frozen):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    tradition: str
    from_: Year = Field(alias="from")
    precision: Literal["exact", "circa", "decade", "century"]


class Source(_Frozen):
    citation: str
    note: str


class Sense(_Frozen):
    sense_id: str
    label: str
    summary: str
    available_in: list[AvailableIn] = Field(min_length=1)
    prerequisites: list[str]
    terms: list[str]
    # One-word terms matched by spelling, not stem (Decisions O18). Optional; each is in terms.
    spelled_terms: list[str] = Field(default_factory=list)
    markers: list[str]
    hazards: list[str]
    sources: list[Source] = Field(min_length=1)
    confidence: Confidence

    @model_validator(mode="after")
    def _no_duplicate_terms(self):
        seen, dupes = set(), []
        for term in self.terms:
            key = norm_term(term)
            if not key:
                raise ValueError(f"{self.sense_id}: empty term")
            if re.search(r"\d", term):
                raise ValueError(f"{self.sense_id}: term {term!r} contains a digit; the "
                                 "tokeniser drops digits, so it would match without them")
            if not term_stems(term):
                raise ValueError(f"{self.sense_id}: term {term!r} yields no stems, "
                                 "so it could never match")
            if key in seen:
                dupes.append(term)
            seen.add(key)
        if dupes:
            raise ValueError(f"{self.sense_id}: duplicate terms {dupes}")
        for term in self.spelled_terms:
            if term not in self.terms:
                raise ValueError(f"{self.sense_id}: spelled term {term!r} is not in terms")
            if len(cased_tokens(term)) != 1:
                raise ValueError(f"{self.sense_id}: spelled term {term!r} is not one word")
        if len(set(self.spelled_terms)) != len(self.spelled_terms):
            raise ValueError(f"{self.sense_id}: duplicate spelled terms")
        return self


class Lineage(_Frozen):
    schema_version: Literal["1"]
    lineage_id: str
    label: str
    lcc_class: str
    wikidata: str | None
    senses: list[Sense] = Field(min_length=1)
    # Traditions someone has looked in for this concept (Decisions D5). Ids are checked against
    # traditions.json in validate_set. A tradition a sense lists counts as researched anyway.
    researched: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self):
        dupes = sorted({t for t in self.researched if self.researched.count(t) > 1})
        if dupes:
            raise ValueError(f"researched: duplicate tradition(s) {dupes}")
        if self.lcc_class not in LCC_CLASSES:
            raise ValueError(f"lcc_class {self.lcc_class!r} is not a Library of Congress main "
                             f"class ({' '.join(sorted(LCC_CLASSES))})")
        if self.wikidata is not None and not re.fullmatch(r"Q\d+", self.wikidata):
            raise ValueError(f"wikidata {self.wikidata!r} is not a Q-id")
        bad = [s.sense_id for s in self.senses
               if not s.sense_id.startswith(f"{self.lineage_id}.")]
        if bad:
            raise ValueError(f"sense_id(s) {bad} do not start with '{self.lineage_id}.'")
        return self


class Lived(_Frozen):
    """Both null (dates unrecorded, Decisions O13) or both set; never one alone."""
    born: Year | None
    died: Year | None

    @model_validator(mode="after")
    def _order(self):
        if (self.born is None) != (self.died is None):
            null, other = ("born", "died") if self.born is None else ("died", "born")
            raise ValueError(f"lived.{null} is null but lived.{other} is "
                             f"{getattr(self, other)}: both null, or both set")
        if self.born is not None and self.born > self.died:
            raise ValueError(f"born {self.born} is after died {self.died}")
        return self


class ProfileTradition(_Frozen):
    tradition: str
    basis: str
    confidence: Confidence


class HorizonException(_Frozen):
    sense_id: str
    include: bool
    basis: str
    confidence: Confidence


class Profile(_Frozen):
    schema_version: Literal["1"]
    figure_id: str
    lived: Lived
    horizon_year: Year
    horizon_year_basis: str
    milieu: str
    traditions: list[ProfileTradition] = Field(min_length=1)
    exceptions: list[HorizonException]
    oracle_epoch: str = Field(min_length=1)


def _parse(model, path: Path, root: Path):
    try:
        return model.model_validate_json(path.read_bytes())
    except ValidationError as error:
        raise HorizonError(f"{path.relative_to(root).as_posix()}: {error}") from None


def source_paths(root: Path, figure_id: str) -> list[Path]:
    """Every file a compile reads, in sorted relative-path order."""
    paths = [root / "traditions.json", root / "profiles" / f"{figure_id}.json",
             *(root / "lineages").glob("*.json")]
    return sorted(paths, key=lambda p: p.relative_to(root).as_posix())


def sources_hash(root: Path, paths: list[Path]) -> str:
    """SHA-256 over 'sha256  relative/path' lines (sha256sum's format), sorted by path."""
    lines = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  "
                    f"{p.relative_to(root).as_posix()}\n" for p in paths)
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def load(root: Path, figure_id: str):
    """(traditions, lineages, profile, sources_sha256), parsed and cross-validated."""
    root = Path(root)
    profile_path = root / "profiles" / f"{figure_id}.json"
    for required in (root / "traditions.json", profile_path):
        if not required.is_file():
            raise HorizonError(f"missing {required.relative_to(root).as_posix()}")
    paths = source_paths(root, figure_id)
    traditions = _parse(TraditionList, root / "traditions.json", root)
    profile = _parse(Profile, profile_path, root)
    lineages = []
    for path in paths:
        if path.parent.name == "lineages":
            lineage = _parse(Lineage, path, root)
            if path.stem != lineage.lineage_id:
                raise HorizonError(f"{path.name}: file name must be {lineage.lineage_id}.json")
            lineages.append(lineage)
    if profile.figure_id != figure_id:
        raise HorizonError(f"profile figure_id {profile.figure_id!r} != file name {figure_id!r}")
    validate_set(traditions, lineages, profile)
    return traditions, lineages, profile, sources_hash(root, paths)


def load_tree(root: Path):
    """(traditions, lineages, profiles): every source file, parsed and cross-validated.
    The tree is checked once on its own, then with each profile."""
    root = Path(root)
    traditions = _parse(TraditionList, root / "traditions.json", root)
    lineages = []
    for path in sorted((root / "lineages").glob("*.json")):
        lineage = _parse(Lineage, path, root)
        if path.stem != lineage.lineage_id:
            raise HorizonError(f"{path.name}: file name must be {lineage.lineage_id}.json")
        lineages.append(lineage)
    validate_set(traditions, lineages, None)
    profiles = []
    for path in sorted((root / "profiles").glob("*.json")):
        profile = _parse(Profile, path, root)
        profiles.append(profile)
        if profile.figure_id != path.stem:
            raise HorizonError(f"profile figure_id {profile.figure_id!r} != file name "
                               f"{path.stem!r}")
        validate_set(traditions, lineages, profile)
    return traditions, lineages, profiles


def validate_set(traditions, lineages, profile) -> None:
    """Cross-file checks. Collects every problem, then raises once listing them all.
    profile may be None: the tree alone is checked."""
    problems = []
    tradition_ids = [t.tradition_id for t in traditions.traditions]
    known_traditions = set(tradition_ids)
    if len(known_traditions) != len(tradition_ids):
        problems.append("duplicate tradition_id in traditions.json")

    for t in traditions.traditions:
        for parent in t.inherits:
            if parent not in known_traditions:
                problems.append(f"tradition {t.tradition_id}: inherits unknown tradition {parent!r}")
            elif parent == t.tradition_id:
                problems.append(f"tradition {t.tradition_id}: inherits itself")
    parents = {t.tradition_id: t.inherits for t in traditions.traditions}
    for start in tradition_ids:  # a cycle: start reachable from its own parents
        seen, todo = set(), list(parents.get(start, []))
        while todo:
            nxt = todo.pop()
            if nxt == start:
                problems.append(f"tradition {start}: inheritance cycle")
                break
            if nxt not in seen:
                seen.add(nxt)
                todo += parents.get(nxt, [])

    lineage_ids = [lin.lineage_id for lin in lineages]
    for dup in sorted({i for i in lineage_ids if lineage_ids.count(i) > 1}):
        problems.append(f"duplicate lineage_id {dup!r}")
    sense_ids = [s.sense_id for lin in lineages for s in lin.senses]
    known_senses = set(sense_ids)
    for dup in sorted({i for i in sense_ids if sense_ids.count(i) > 1}):
        problems.append(f"duplicate sense_id {dup!r}")

    for lineage in lineages:
        for sense in lineage.senses:
            for prereq in sense.prerequisites:
                if prereq not in known_senses:
                    problems.append(f"{sense.sense_id}: prerequisite {prereq!r} does not exist")
            for entry in sense.available_in:
                if entry.tradition not in known_traditions:
                    problems.append(f"{sense.sense_id}: unknown tradition {entry.tradition!r}")
        for tradition in lineage.researched:
            if tradition not in known_traditions:
                problems.append(f"{lineage.lineage_id}: researched names unknown tradition "
                                f"{tradition!r}")

    if profile is None:
        if problems:
            raise HorizonError("; ".join(problems))
        return
    for entry in profile.traditions:
        if entry.tradition not in known_traditions:
            problems.append(f"profile {profile.figure_id}: unknown tradition {entry.tradition!r}")
    excepted = [e.sense_id for e in profile.exceptions]
    for exc in excepted:
        if exc not in known_senses:
            problems.append(f"profile {profile.figure_id}: exception names unknown sense {exc!r}")
    for dup in sorted({i for i in excepted if excepted.count(i) > 1}):
        problems.append(f"profile {profile.figure_id}: more than one exception for {dup!r}")

    if problems:
        raise HorizonError("; ".join(problems))


def carried(traditions, profile) -> list[str]:
    """The traditions a figure's world carried (Decisions K16): the profile's own, in order, then
    each inherited one, breadth first, once. Visits each tradition once, so it ends on any input."""
    parents = {t.tradition_id: t.inherits for t in traditions.traditions}
    out = [t.tradition for t in profile.traditions]
    i = 0
    while i < len(out):
        out += [p for p in parents.get(out[i], []) if p not in out]
        i += 1
    return out


def availability(sense, mine, horizon_year, exceptions):
    """(available, via) for one sense: via is 'tradition', 'exception', or None.

    `mine` is the profile's tradition ids; `exceptions` maps sense_id -> include. Shared by the
    compiler and the window report (scripts/compile_horizon.py --window), so both see one rule.
    """
    if sense.sense_id in exceptions:
        return exceptions[sense.sense_id], ("exception" if exceptions[sense.sense_id] else None)
    ok = any(a.tradition in mine and a.from_ <= horizon_year for a in sense.available_in)
    return ok, ("tradition" if ok else None)


def cell_state(lineage, tradition) -> str:
    """One lineage × tradition cell (Decisions D5): sense_listed | researched_empty |
    not_researched. A tradition any sense lists in available_in, at any date, counts as
    researched; one in neither the senses nor `researched` does not. Nothing else is inferred."""
    if any(a.tradition == tradition for s in lineage.senses for a in s.available_in):
        return "sense_listed"
    if tradition in lineage.researched:
        return "researched_empty"
    return "not_researched"


def unresearched(lineages, profile, traditions) -> list[tuple[str, str]]:
    """Every (lineage_id, tradition) cell not researched among the traditions the figure carries,
    inherited ones included: a parent's research never counts for a child (O10, settled with
    K16). By lineage_id, then in carried() order."""
    mine = carried(traditions, profile)
    return [(lin.lineage_id, t)
            for lin in sorted(lineages, key=lambda lin: lin.lineage_id)
            for t in mine if cell_state(lin, t) == "not_researched"]


def not_yet_anywhere(sense, horizon_year):
    """Beyond, not unreached: its earliest date anywhere is after the horizon year."""
    return min(a.from_ for a in sense.available_in) > horizon_year


def compile_horizon(traditions, lineages, profile, sources_sha256) -> dict:
    """The compiled Horizon as a plain dict. Deterministic: same inputs, same output."""
    mine = set(carried(traditions, profile))
    exceptions = {e.sense_id: e.include for e in profile.exceptions}

    records = []
    available, candidates = {}, {}  # stems -> {"terms", "lineages", "spellings": sets; "stemmed"}

    def add(index, sense, lineage_id):
        for term in sense.terms:
            entry = index.setdefault(term_stems(term), {"terms": set(), "lineages": set(),
                                                        "spellings": set(), "stemmed": False})
            entry["terms"].add(norm_term(term))
            entry["lineages"].add(lineage_id)
            if term in sense.spelled_terms:
                entry["spellings"].add(term)
            else:
                entry["stemmed"] = True

    for lineage in sorted(lineages, key=lambda lin: lin.lineage_id):
        status = [availability(s, mine, profile.horizon_year, exceptions)
                  for s in lineage.senses]
        last = max((i for i, (ok, _) in enumerate(status) if ok), default=-1)
        beyond, unreached, markers = [], [], []
        for sense, (ok, _) in zip(lineage.senses, status):
            if ok:
                add(available, sense, lineage.lineage_id)
                continue
            add(candidates, sense, lineage.lineage_id)
            markers += [m for m in sense.markers if m not in markers]
            item = {"sense_id": sense.sense_id, "label": sense.label,
                    "terms": list(sense.terms), "markers": list(sense.markers)}
            if not_yet_anywhere(sense, profile.horizon_year):
                beyond.append({**item, "bridge_distance": len(beyond) + 1})
            else:
                unreached.append(item)
        available_sense = None
        if last >= 0:
            sense = lineage.senses[last]
            available_sense = {"sense_id": sense.sense_id, "label": sense.label,
                               "via": status[last][1]}
        records.append({"lineage_id": lineage.lineage_id, "label": lineage.label,
                        "lcc_class": lineage.lcc_class, "wikidata": lineage.wikidata,
                        "available_sense": available_sense, "beyond": beyond,
                        "unreached": unreached, "breach_markers": markers})

    def entries(index, keys):
        out = []
        for k in sorted(keys):
            entry = {"stems": list(k), "terms": sorted(index[k]["terms"]),
                     "lineages": sorted(index[k]["lineages"])}
            if not index[k]["stemmed"]:  # every term behind it is spelled
                entry["spellings"] = sorted(index[k]["spellings"])
            out.append(entry)
        return out

    def hidden(k) -> bool:
        """P11-A_02: an available entry with the same stems hides a candidate only when it covers
        every word the candidate names: it matches by stems (one unspelled term), or it spells each
        of the candidate's terms. A fully spelled available entry no longer hides a candidate whose
        terms it does not spell: the candidate stays a breach entry, and a word as written matches
        whichever of the two its spelling selects (the cautious direction)."""
        own = available.get(k)
        return own is not None and (own["stemmed"] or candidates[k]["terms"]
                                    <= {norm_term(t) for t in own["spellings"]})

    breach = {k for k in candidates if not hidden(k)}
    return {"schema_version": COMPILED_SCHEMA_VERSION, "compiler_version": COMPILER_VERSION,
            "figure_id": profile.figure_id, "horizon_year": profile.horizon_year,
            "oracle_epoch": profile.oracle_epoch, "sources_sha256": sources_sha256,
            "lineages": records,
            "breach_terms": sorted({t for k in breach for t in candidates[k]["terms"]}),
            "breach_stems": entries(candidates, breach),
            "available_stems": entries(available, available)}


def occurrences(text: str, entries: list[dict]) -> list[tuple[int, int, dict]]:
    """(length, start_token, entry) for every place an entry's stem sequence occurs contiguously
    in the text, as BM25 tokenises it, under O18's rule. One rule, one place: find_breaches reads
    the breach entries through it, and the Oracle's lookup the figure's own (choir.oracle; P11-A).

    An entry with spellings (spelled terms) also needs the word as written to be one of them.
    If the cased words cannot be aligned with the analysed ones (a letter whose lowercase
    changes length), spelled entries match by stems: the cautious direction, more hits.
    """
    tokens = analyse(text)
    stems = [stem for _, stem in tokens]
    cased = cased_tokens(text)
    aligned = (len(cased) == len(tokens)
               and all(c.lower() == s for c, (s, _) in zip(cased, tokens)))
    found = []
    for entry in entries:
        seq, n = entry["stems"], len(entry["stems"])
        for start in range(len(stems) - n + 1):
            if stems[start:start + n] == seq:
                if "spellings" in entry and aligned and not spelled(cased[start],
                                                                    entry["spellings"]):
                    continue
                found.append((n, start, entry))
    return found


def find_breaches(text: str, compiled: dict) -> list[dict]:
    """Every breach stem sequence occurring contiguously in the text, as BM25 tokenises it, an
    entry with spellings only where the word as written is one of them (occurrences()).

    Where matches overlap, the longest wins, then the earliest ("mobile phone" is not also
    counted as "phone" at the same place). Output sorted by start_token. Deterministic.
    """
    tokens = analyse(text)
    found = occurrences(text, compiled["breach_stems"])
    taken, hits = set(), []
    for n, start, entry in sorted(found, key=lambda f: (-f[0], f[1], f[2]["stems"])):
        span = set(range(start, start + n))
        if span & taken:
            continue
        taken |= span
        hits.append({"stems": entry["stems"],
                     "matched_surface": " ".join(s for s, _ in tokens[start:start + n]),
                     "lineages": entry["lineages"], "start_token": start})
    return sorted(hits, key=lambda h: h["start_token"])


def spelled(written: str, spellings: list[str]) -> bool:
    """One word as written against a spelled entry's spellings: equal, or equal plus "'s".
    A spelling with a capital must match exactly; an all-lowercase one ignores case."""
    word = written[:-2] if written[-2:] in ("'s", "'S") else written
    return any(word == s if s != s.lower() else word.lower() == s for s in spellings)


def render(compiled: dict) -> str:
    return json.dumps(compiled, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def compiled_path(root: Path, figure_id: str) -> Path:
    return Path(root) / "compiled" / f"{figure_id}.json"


def build(root: Path, figure_id: str) -> str:
    """Load, validate and compile one figure; return the rendered file text."""
    return render(compile_horizon(*load(root, figure_id)))


def check(root: Path, figure_id: str) -> list[str]:
    """Differences between the committed compiled file and a fresh compile; [] if current."""
    path = compiled_path(root, figure_id)
    if not path.is_file():
        return [f"no compiled file at {path.relative_to(Path(root)).as_posix()}"]
    fresh_text = build(root, figure_id)
    committed_text = path.read_text(encoding="utf-8")
    if fresh_text == committed_text:
        return []
    fresh, committed = json.loads(fresh_text), json.loads(committed_text)
    keys = sorted(set(fresh) | set(committed), key=lambda k: (k != "sources_sha256", k))
    differing = [k for k in keys if fresh.get(k) != committed.get(k)]
    return differing or ["formatting differs (same content)"]
