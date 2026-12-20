"""The strata of the third class round (by figure domain): subject headings from Project
Gutenberg's own catalogue records of each built figure's pinned eBooks.

    From the repository root:
    python -m scripts.domain_strata --fetch         # rsync each catalogue record; never overwrites
    python -m scripts.domain_strata --build --sf <id.loc.gov JSON for sh85118629>
                                                    # no network, no model: writes strata.json
    python -m scripts.domain_strata --check --sf <same file>   # rebuild in memory; exit 1 on a diff
    python -m scripts.domain_strata --build --figure <id>   # one figure's own strata (O50);
                                                    # write-once, no SF stratum
    python -m scripts.domain_strata --check --figure <id>   # rebuild in memory; exit 1 on a diff
    python -m scripts.domain_strata --selftest      # offline cases on toy records

The rule, fixed (owner, 2026-12-08) before any record was fetched:
  1. Source: the catalogue record (pg<N>.rdf, gutenberg.pglaf.org, module gutenberg-epub) of every
     eBook number in a built figure's corpora/<figure>/fetch.sh; each record's SHA-256 is kept.
  2. Every subject the record marks as LCSH, verbatim.
  3. Drop a heading that names a person or a character: its main term (before the first " -- ")
     holds a date (a three- or four-digit number, or "B.C."), or a parenthetical "... character)",
     or is in NAME_HEADINGS, the remaining personal names, each listed with its reason after the
     records were read, by this clause and no other. A main term holding a date is dropped
     whatever it names (a period too): no question may carry a year (E1).
  4. Strip trailing form subdivisions (FORM_SUBDIVISIONS): they describe the book, not the domain.
     Amended (owner, 2026-12-08, after the first build, before any question): strip trailing
     chronological subdivisions too (a subdivision holding a digit, or naming a century), for
     the same reason and E1's; and drop a heading whose main term names the literary form or
     genre of the record's own book (FORM_HEADINGS, each listed with its reason).
  5. Remove duplicates; if a figure has more than three, pick three by a seeded hash (seed: the
     SHA-256 of this rule's text and the candidates), so no one chooses; fewer, take them all and
     record the shortfall.
  6. One stratum that is no figure's: the LCSH heading "Science fiction" (sh85118629), its label
     checked against the authority record given with --sf, whose SHA-256 is kept.

Writes horizons/probe_questions/domains/strata.json, for ROUND3_FIGURES only: round 3 was built
from those eight, so a figure built later never changes it. --figure applies the same rule to one
built figure and writes horizons/probe_questions/figures/<id>/strata.json, its step-12 probe
strata (Decisions O50), under BIOGRAPHY_AMENDMENT for every figure not in PRE_BIOGRAPHY_AMENDMENT
and DATE_AMENDMENT for every figure not in PRE_DATE_AMENDMENT, OWN_WORK_AMENDMENT for every
figure not in PRE_OWN_WORK_AMENDMENT, and EPONYM_AMENDMENT for every figure not in
PRE_EPONYM_AMENDMENT, each text appended to the rule its strata.json records.
Records are read from corpora/<figure>/data/rdf/ (gitignored, like the texts). No question is
generated here.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from host.cast import load_roster

ROOT = Path(__file__).resolve().parent.parent
CORPORA = ROOT / "corpora"
OUT = ROOT / "horizons" / "probe_questions" / "domains" / "strata.json"
FIGURES_DIR = ROOT / "horizons" / "probe_questions" / "figures"
# Round 3's figures, in its strata.json's order: its fetch, build and check read these, never the
# roster, so a ninth built figure cannot change round 3 (O50).
ROUND3_FIGURES = ("marcus_aurelius", "plato", "frederick_douglass", "charles_darwin", "sun_tzu",
                  "william_shakespeare", "carl_jung", "aristotle")
HOST = "gutenberg.pglaf.org::gutenberg-epub"
PER_FIGURE = 3
SF_ID, SF_LABEL = "sh85118629", "Science fiction"
FORM_SUBDIVISIONS = ("Early works to 1800", "Early works to 1900", "Drama", "Poetry", "Fiction",
                     "Juvenile literature", "Juvenile fiction", "Correspondence", "Biography",
                     "Translations into English", "Sources", "Quotations", "Anecdotes")
# Clause 3's personal names without dates, filled after the first build: main term -> reason.
NAME_HEADINGS: dict[str, str] = {
    "Caesar, Julius": "Julius Caesar (Shakespeare, Julius Caesar)",
    "Lysias": "the Athenian orator (Plato, Phaedrus)",
    "Macbeth, King of Scotland, active 11th century": "the Scottish king (Shakespeare, Macbeth)",
}
# Clause 4's form and genre headings, filled after the first build: main term -> reason.
FORM_HEADINGS: dict[str, str] = {
    "Bildungsromans": "the genre of Austen's own novels",
    "Classical literature": "the form of Plato's own books",
    "Comedy plays": "the genre of Shakespeare's own plays",
    "Dialogues, Greek": "the form of Plato's own books",
    "Domestic fiction": "the genre of Austen's own novels",
    "English poetry": "the form of Shakespeare's Sonnets",
    "Essays": "the form of Douglass's Collected Articles",
    "Gothic fiction": "the genre of Austen's own novels",
    "Historical drama": "the genre of Shakespeare's own plays",
    "Humorous stories": "the genre of Austen's own novels",
    "Japanese fiction": "the form of Murasaki's own tale (The Tale of Genji)",
    "Love stories": "the genre of Austen's own novels",
    "Psychological fiction": "the genre of Austen's own novels",
    "Regency fiction": "the genre of Austen's own novels",
    "Romance fiction": "the genre of Murasaki's own tale (The Tale of Genji)",
    "Satire": "the genre of Austen's own novels",
    "Sonnets, English": "the form of Shakespeare's Sonnets",
    "Tragedies (Drama)": "the genre of Shakespeare's own plays",
    "Tragicomedy": "the genre of Shakespeare's own plays",
}
# Clause 9's uniform titles of a figure's own work, filled per figure: main term -> reason.
OWN_WORK_HEADINGS: dict[str, str] = {
    "Bible. Romans": "Paul's own letter (Romans)",
    "Bible. Corinthians, 1st": "Paul's own letter (1 Corinthians)",
    "Bible. Corinthians, 2nd": "Paul's own letter (2 Corinthians)",
    "Bible. Galatians": "Paul's own letter (Galatians)",
    "Bible. Philippians": "Paul's own letter (Philippians)",
    "Bible. Thessalonians, 1st": "Paul's own letter (1 Thessalonians)",
    "Bible. Philemon": "Paul's own letter (Philemon)",
    "Bible. Epistles of Paul": "Paul's own letters, as a set",
}
NS = {"rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#", "dcterms": "http://purl.org/dc/terms/",
      "dcam": "http://purl.org/dc/dcam/"}
LCSH = "http://purl.org/dc/terms/LCSH"
RULE = __doc__[__doc__.index("The rule"):__doc__.index("Writes horizons")]
# The figures set only (O50): round 3 never reads these. Mill's strata were built before the
# amendment and keep the rule he was built under, so they --check identical.
BIOGRAPHY_REASON = "a biography: names the author, not a domain"
BIOGRAPHY_AMENDMENT = (
    "  7. Amended (owner, 2026-12-09), the figures set only, from figure 10 on: drop a heading\n"
    '     whose last subdivision, before form stripping, is "Biography" (a biography: names the\n'
    "     author, not a domain).")
PRE_BIOGRAPHY_AMENDMENT = ("john_stuart_mill",)
# The figures set only (O50): round 3 never reads these. The four figures with strata were built
# before the amendment and keep the rule they were built under, so they --check identical.
DATE_REASON = "a date in a subdivision (E1)"
DATE_AMENDMENT = (
    "  8. Amended (owner, 2026-12-10; Decisions O51's banked gap), the figures set only, from\n"
    "     figure 13 on: after form stripping, drop a heading that still holds a date in any\n"
    '     subdivision (a digit, a century, or "B.C."): no question may carry a year (E1).')
PRE_DATE_AMENDMENT = ("john_stuart_mill", "mary_wollstonecraft", "jane_austen", "david_hume")
# The figures set only (O50): round 3 never reads these. The five figures with strata were built
# before the amendment and keep the rule they were built under, so they --check identical.
OWN_WORK_AMENDMENT = (
    "  9. Amended (owner, 2026-12-10), the figures set only, from figure 14 on: drop a heading\n"
    "     whose main term is a uniform title of the figure's own work (OWN_WORK_HEADINGS, each\n"
    "     listed with its reason): a question on it would name the figure's work (E1).")
PRE_OWN_WORK_AMENDMENT = ("john_stuart_mill", "mary_wollstonecraft", "jane_austen", "david_hume",
                          "confucius")
# Clause 10's eponyms of roster figures, filled per figure: main term -> reason (dropped).
EPONYM_HEADINGS: dict[str, str] = {
    "Marxian economics": "names Karl Marx (Marxian): an eponymous doctrine",
    "Montessori method of education": "names Maria Montessori: an eponymous method",
}
# Clause 10's hits that are not eponyms, filled per figure: main term -> reason (kept).
# A FORM_HEADINGS reason written for one figure, reworded for another who shares the heading: the
# reason is recorded in a write-once file, so the first figure's own file keeps the original.
FORM_REASON_FOR: dict[str, dict[str, str]] = {
    "murasaki_shikibu": {"Psychological fiction": "the genre of Murasaki's own tale (The Tale of Genji)"},
}

NOT_EPONYM: dict[str, str] = {
    "Florence (Italy)": "the city (Machiavelli): Florence Nightingale was named after it, not it after her",
}
# The figures set only (O50): round 3 never reads these. The six figures with strata were built
# before the amendment and keep the rule they were built under, so they --check identical.
EPONYM_AMENDMENT = (
    "  10. Amended (owner, 2026-12-11), the figures set only, from figure 15 on: drop a heading\n"
    "     whose main term is an eponym of a roster figure (EPONYM_HEADINGS, each listed with its\n"
    "     reason): a question on it would name the figure (E1). A main-term word that begins with a\n"
    "     roster figure's name word of four letters or more, or equals a shorter one, must be listed\n"
    "     in EPONYM_HEADINGS (dropped) or NOT_EPONYM (kept, with its reason), or the build refuses.")
PRE_EPONYM_AMENDMENT = ("john_stuart_mill", "mary_wollstonecraft", "jane_austen", "david_hume",
                        "confucius", "saint_paul")


class Refused(Exception):
    pass


def ebooks(figure_id: str) -> list[int]:
    """The eBook numbers of the figure's fetch.sh `for n in ...` line, in that order."""
    text = (CORPORA / figure_id / "fetch.sh").read_text(encoding="utf-8")
    found = re.findall(r"^for n in ([0-9 ]+); do$", text, flags=re.M)
    if len(found) != 1:
        raise ValueError(f"{figure_id}: fetch.sh has {len(found)} 'for n in' lines")
    return [int(n) for n in found[0].split()]


def rdf_path(figure_id: str, n: int) -> Path:
    return CORPORA / figure_id / "data" / "rdf" / f"pg{n}.rdf"


def lcsh_subjects(data: bytes) -> list[str]:
    """Every dcterms:subject marked LCSH (dcam:memberOf), its rdf:value verbatim, in order."""
    root = ET.fromstring(data)
    out = []
    for subject in root.iter(f"{{{NS['dcterms']}}}subject"):
        for desc in subject.iter(f"{{{NS['rdf']}}}Description"):
            member = desc.find("dcam:memberOf", NS)
            value = desc.find("rdf:value", NS)
            if (member is not None and value is not None and value.text
                    and member.get(f"{{{NS['rdf']}}}resource") == LCSH):
                out.append(value.text.strip())
    return out


def dropped_reason(heading: str) -> str | None:
    main = heading.split(" -- ")[0]
    if re.search(r"\b\d{3,4}\b|B\.C\.", main):
        return "holds a date (a name with dates, or a period)"
    if re.search(r"character\)", main):
        return "a character"
    if main in NAME_HEADINGS:
        return f"a personal name: {NAME_HEADINGS[main]}"
    if main in FORM_HEADINGS:
        return f"a form or genre: {FORM_HEADINGS[main]}"
    return None


def biography(heading: str) -> bool:
    parts = heading.split(" -- ")
    return len(parts) > 1 and parts[-1] == "Biography"


def words(text: str) -> list[str]:
    """Lowercased words, split on anything that is not a letter; empty pieces dropped."""
    return [w for w in re.split(r"[^a-z]+", text.lower()) if w]


def roster_name_words() -> list[tuple[str, str, str]]:
    """(name word, figure id, display name) for every roster entry. Recorded, not fixed: these
    come from the roster entries present at build time, so a figure not yet on the roster is
    not detected."""
    return [(w, f.figure_id, f.name) for f in load_roster() for w in words(f.name)]


def eponym_hit(main: str, names: list[tuple[str, str, str]]) -> tuple[str, str, str] | None:
    """Clause 10: the first main-term word that starts with a name word of four letters or more,
    or equals a shorter one, as (word, figure id, display name); None if there is none."""
    for w in words(main):
        for name, figure_id, display in names:
            if (len(name) >= 4 and w.startswith(name)) or (len(name) < 4 and w == name):
                return w, figure_id, display
    return None


def figure_rule(figure_id: str) -> tuple[str, bool, bool, bool, bool]:
    """The rule a --figure build runs under, and whether the biography, date, own-work and
    eponym amendments apply."""
    rule = RULE
    biography_amended = figure_id not in PRE_BIOGRAPHY_AMENDMENT
    date_amended = figure_id not in PRE_DATE_AMENDMENT
    own_work_amended = figure_id not in PRE_OWN_WORK_AMENDMENT
    eponym_amended = figure_id not in PRE_EPONYM_AMENDMENT
    if biography_amended:
        rule = rule.rstrip() + "\n" + BIOGRAPHY_AMENDMENT + "\n"
    if date_amended:
        rule = rule.rstrip() + "\n" + DATE_AMENDMENT + "\n"
    if own_work_amended:
        rule = rule.rstrip() + "\n" + OWN_WORK_AMENDMENT + "\n"
    if eponym_amended:
        rule = rule.rstrip() + "\n" + EPONYM_AMENDMENT + "\n"
    return rule, biography_amended, date_amended, own_work_amended, eponym_amended


def chronological(subdivision: str) -> bool:
    return bool(re.search(r"\d|\bcentury\b", subdivision, flags=re.I))


def dated_subdivision(heading: str) -> bool:
    """Clause 8: a subdivision after the main term holds a date (chronological, or "B.C.")."""
    return any(chronological(s) or "B.C." in s for s in heading.split(" -- ")[1:])


def strip_form(heading: str) -> str:
    parts = heading.split(" -- ")
    while len(parts) > 1 and (parts[-1] in FORM_SUBDIVISIONS or chronological(parts[-1])):
        parts.pop()
    return " -- ".join(parts)


def pick(figure_id: str, candidates: list[str], rule: str = RULE) -> tuple[list[str], str]:
    seed = hashlib.sha256((rule + "\n" + "\n".join(candidates)).encode("utf-8")).hexdigest()
    if len(candidates) <= PER_FIGURE:
        return list(candidates), seed
    ranked = sorted(candidates, key=lambda h: hashlib.sha256(
        f"{seed}:{figure_id}:{h}".encode("utf-8")).hexdigest())
    return sorted(ranked[:PER_FIGURE]), seed


def figure_strata(figure_id: str, records: dict[int, bytes], rule: str = RULE,
                  drop_biography: bool = False, drop_dated: bool = False,
                  drop_own_work: bool = False, drop_eponym: bool = False) -> dict:
    raw, dropped, sources = [], [], []
    names = roster_name_words() if drop_eponym else []
    for n, data in records.items():
        sources.append({"ebook": n, "rdf_sha256": hashlib.sha256(data).hexdigest()})
        raw.extend(lcsh_subjects(data))
    candidates = []
    for heading in raw:
        reason = dropped_reason(heading)
        main = heading.split(" -- ")[0]
        if main in FORM_REASON_FOR.get(figure_id, {}) and reason == f"a form or genre: {FORM_HEADINGS[main]}":
            reason = f"a form or genre: {FORM_REASON_FOR[figure_id][main]}"
        if reason is None and drop_own_work and main in OWN_WORK_HEADINGS:
            reason = f"own work: {OWN_WORK_HEADINGS[main]}"
        if reason is None and drop_eponym:
            if main in EPONYM_HEADINGS:
                reason = f"eponym: {EPONYM_HEADINGS[main]}"
            elif main not in NOT_EPONYM:
                hit = eponym_hit(main, names)
                if hit is not None:
                    raise Refused(f"clause 10: heading {heading!r}: main-term word {hit[0]!r} matches "
                                  f"the name of {hit[1]} ({hit[2]}); list it in EPONYM_HEADINGS or "
                                  f"NOT_EPONYM, with its reason")
        if reason is None and drop_biography and biography(heading):
            reason = BIOGRAPHY_REASON
        if reason:
            dropped.append({"heading": heading, "reason": reason})
            continue
        stripped = strip_form(heading)
        if drop_dated and dated_subdivision(stripped):
            dropped.append({"heading": heading, "reason": DATE_REASON})
            continue
        if stripped not in candidates:
            candidates.append(stripped)
    candidates.sort()
    chosen, seed = pick(figure_id, candidates, rule)
    return {"figure": figure_id, "sources": sources, "lcsh": raw, "dropped": dropped,
            "candidates": candidates, "seed": seed, "selected": chosen,
            "shortfall": max(0, PER_FIGURE - len(chosen))}


def sf_stratum(sf_json: Path) -> dict:
    data = Path(sf_json).read_bytes()
    text = data.decode("utf-8")
    if f'"{SF_LABEL}"' not in text or SF_ID not in text:
        raise ValueError(f"{sf_json}: not the authority record of {SF_ID} labelled {SF_LABEL!r}")
    return {"stratum": "SF-01", "label": SF_LABEL, "source": f"LCSH {SF_ID}",
            "record_sha256": hashlib.sha256(data).hexdigest()}


def records_for(figure_id: str) -> dict[int, bytes]:
    """The figure's catalogue records, {eBook number: bytes}, in fetch.sh order."""
    records = {}
    for n in ebooks(figure_id):
        path = rdf_path(figure_id, n)
        if not path.exists():
            raise FileNotFoundError(f"{path}: fetch the catalogue record first (K14)")
        records[n] = path.read_bytes()
    return records


def build(sf_json: Path, figures: list[str] | None = None) -> dict:
    """Round 3's strata: ROUND3_FIGURES unless a list is given, never the roster."""
    figures = figures or list(ROUND3_FIGURES)
    per_figure, strata = [], []
    for figure_id in figures:
        result = figure_strata(figure_id, records_for(figure_id))
        per_figure.append(result)
        for i, label in enumerate(result["selected"], 1):
            strata.append({"stratum": f"DOM-{figure_id}-{i}", "label": label,
                           "source": f"Project Gutenberg catalogue, LCSH, {figure_id}"})
    strata.append(sf_stratum(sf_json))
    return {"schema_version": "1", "rule": RULE.strip(), "per_figure": per_figure,
            "strata": strata}


def figure_doc(figure_id: str, records: dict[int, bytes]) -> dict:
    """One figure's own strata (O50): figure_strata unchanged, stratum ids FIG-<id>-1..3, no SF
    stratum; round 3's shape. The rule is figure_rule's: amended unless PRE_BIOGRAPHY_AMENDMENT,
    again unless PRE_DATE_AMENDMENT, again unless PRE_OWN_WORK_AMENDMENT, and again unless
    PRE_EPONYM_AMENDMENT."""
    rule, biography_amended, date_amended, own_work_amended, eponym_amended = figure_rule(figure_id)
    result = figure_strata(figure_id, records, rule, biography_amended, date_amended,
                           own_work_amended, eponym_amended)
    strata = [{"stratum": f"FIG-{figure_id}-{i}", "label": label,
               "source": f"Project Gutenberg catalogue, LCSH, {figure_id}"}
              for i, label in enumerate(result["selected"], 1)]
    return {"schema_version": "1", "rule": rule.strip(), "per_figure": [result], "strata": strata}


def figure_out(figure_id: str, root: Path = FIGURES_DIR) -> Path:
    return Path(root) / figure_id / "strata.json"


def write_figure(doc: dict, path: Path) -> bytes:
    """Write once: refuse an existing file."""
    if Path(path).exists():
        raise Refused(f"{path.name} for {doc['per_figure'][0]['figure']} already exists; "
                      "figure strata are write-once (use --check)")
    data = dump(doc)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)
    return data


def built_figure(figure_id: str):
    if figure_id not in [f.figure_id for f in load_roster() if f.corpus == "built"]:
        raise Refused(f"{figure_id} is not a built figure in host/roster.json")


def no_own_strata(figure_id: str) -> str:
    """Why --check --figure has nothing to compare: not DIFFERS, which reads as a changed file."""
    if figure_id in ROUND3_FIGURES:
        return (f"{figure_id} is one of round 3's eight: its strata are in {OUT.name}, checked as a "
                "set with --check --sf <the SF authority record>, not with --figure")
    return f"{figure_id} has no strata of its own yet: build them with --build --figure {figure_id}"


def dump(doc: dict) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def fetch() -> int:
    for figure in ROUND3_FIGURES:
        for n in ebooks(figure):
            path = rdf_path(figure, n)
            if path.exists():
                print(f"{path.relative_to(ROOT)} present, not fetched")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["rsync", "-v", f"{HOST}/{n}/pg{n}.rdf", str(path)], check=True)
    return 0


def selftest() -> int:
    def record(*subjects):
        items = "".join(
            f'<dcterms:subject><rdf:Description><dcam:memberOf rdf:resource="{scheme}"/>'
            f"<rdf:value>{value}</rdf:value></rdf:Description></dcterms:subject>"
            for scheme, value in subjects)
        return (f'<rdf:RDF xmlns:rdf="{NS["rdf"]}" xmlns:dcterms="{NS["dcterms"]}" '
                f'xmlns:dcam="{NS["dcam"]}"><x>{items}</x></rdf:RDF>').encode()
    lcc = "http://purl.org/dc/terms/LCC"
    fails = []

    def case(label, ok):
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            fails.append(label)
    r = figure_strata("toy", {1: record((LCSH, "Ethics -- Early works to 1800"),
                                        (lcc, "BJ"),
                                        (LCSH, "Socrates, 469-399 B.C."),
                                        (LCSH, "Hamlet (Legendary character) -- Drama"),
                                        (LCSH, "Revenge -- Drama"))})
    case("LCSH only, verbatim", r["lcsh"] == [
        "Ethics -- Early works to 1800", "Socrates, 469-399 B.C.",
        "Hamlet (Legendary character) -- Drama", "Revenge -- Drama"])
    case("names and characters dropped", [d["heading"] for d in r["dropped"]] ==
         ["Socrates, 469-399 B.C.", "Hamlet (Legendary character) -- Drama"])
    case("form subdivisions stripped", r["candidates"] == ["Ethics", "Revenge"])
    case("a shortfall recorded", r["shortfall"] == 1 and r["selected"] == ["Ethics", "Revenge"])
    many = [f"Topic {c}" for c in "ABCDEFG"]
    a, _ = pick("toy", many)
    b, _ = pick("toy", list(reversed(many)))
    case("three picked, independent of input order", len(a) == 3 and a == pick("toy", sorted(many))[0])
    case("the pick depends on the candidates", pick("toy", many[:6])[1] != pick("toy", many)[1])
    case("form stripping stops at a topic", strip_form("War -- History -- Drama") == "War -- History")
    case("chronological subdivisions stripped",
         strip_form("Plantation life -- Maryland -- History -- 19th century")
         == "Plantation life -- Maryland -- History"
         and strip_form("Rome -- History -- Civil War, 43-31 B.C.") == "Rome -- History")
    case("a period with dates dropped", dropped_reason("Reconstruction (U.S. history, 1865-1877)")
         is not None)
    case("listed names and forms dropped", all(dropped_reason(h) for h in
         ("Caesar, Julius -- Assassination", "Lysias", "Dialogues, Greek", "Essays")))
    case("a topic kept", dropped_reason("Poetry") is None and dropped_reason("Revenge") is None)
    with tempfile.TemporaryDirectory() as tmp:
        good, bad = Path(tmp) / "g.json", Path(tmp) / "b.json"
        good.write_text(f'[{{"@id": "http://id.loc.gov/authorities/subjects/{SF_ID}", '
                        f'"prefLabel": "{SF_LABEL}"}}]')
        bad.write_text('{"prefLabel": "Fantasy fiction"}')
        case("the SF authority record checked", sf_stratum(good)["label"] == SF_LABEL)
        try:
            sf_stratum(bad)
            case("a wrong SF record refused", False)
        except ValueError:
            case("a wrong SF record refused", True)
    toy = {1: record((LCSH, "Ethics"), (LCSH, "Revenge"), (LCSH, "Justice"), (LCSH, "Courage"))}
    with tempfile.TemporaryDirectory() as tmp:
        doc = figure_doc("toy", toy)
        path = figure_out("toy", Path(tmp))
        write_figure(doc, path)
        written = json.loads(path.read_text(encoding="utf-8"))
        try:
            write_figure(figure_doc("toy", toy), path)
            refused = False
        except Refused:
            refused = True
        case("--figure: one figure's strata, FIG ids, no SF; a second write refused",
             [f["figure"] for f in written["per_figure"]] == ["toy"]
             and [s["stratum"] for s in written["strata"]] == ["FIG-toy-1", "FIG-toy-2", "FIG-toy-3"]
             and set(written) == {"schema_version", "rule", "per_figure", "strata"}
             and refused and path.read_bytes() == dump(doc))
        good = Path(tmp) / "sf.json"
        good.write_text(f'[{{"@id": "http://id.loc.gov/authorities/subjects/{SF_ID}", '
                        f'"prefLabel": "{SF_LABEL}"}}]')
        module = sys.modules[__name__]
        saved = module.load_roster, module.records_for
        ninth = [type("F", (), {"figure_id": f, "corpus": "built"})()
                 for f in (*ROUND3_FIGURES, "ninth_figure")]
        module.load_roster = lambda *_, **__: ninth
        module.records_for = lambda figure_id: toy
        try:
            got = [f["figure"] for f in build(good)["per_figure"]]
        finally:
            module.load_roster, module.records_for = saved
        case("round 3's build ignores a ninth built figure", got == list(ROUND3_FIGURES))
    bio = {1: record((LCSH, "X -- Biography"), (LCSH, "Y"))}
    after = figure_doc("toy", bio)["per_figure"][0]
    case("--figure drops a biography heading, keeps the rest; the amendment in its rule",
         after["dropped"] == [{"heading": "X -- Biography", "reason": BIOGRAPHY_REASON}]
         and after["candidates"] == ["Y"]
         and figure_doc("toy", bio)["rule"].endswith(BIOGRAPHY_AMENDMENT + "\n" + DATE_AMENDMENT
                                                     + "\n" + OWN_WORK_AMENDMENT + "\n"
                                                     + EPONYM_AMENDMENT))
    module = sys.modules[__name__]
    saved_pre = (module.PRE_BIOGRAPHY_AMENDMENT, module.PRE_DATE_AMENDMENT,
                 module.PRE_OWN_WORK_AMENDMENT, module.PRE_EPONYM_AMENDMENT)
    # Like Mill, a figure built before every amendment.
    module.PRE_BIOGRAPHY_AMENDMENT = (*saved_pre[0], "toy_pre")
    module.PRE_DATE_AMENDMENT = (*saved_pre[1], "toy_pre")
    module.PRE_OWN_WORK_AMENDMENT = (*saved_pre[2], "toy_pre")
    module.PRE_EPONYM_AMENDMENT = (*saved_pre[3], "toy_pre")
    try:
        pre = figure_doc("toy_pre", bio)
    finally:
        (module.PRE_BIOGRAPHY_AMENDMENT, module.PRE_DATE_AMENDMENT,
         module.PRE_OWN_WORK_AMENDMENT, module.PRE_EPONYM_AMENDMENT) = saved_pre
    case("a figure in PRE_BIOGRAPHY_AMENDMENT keeps X, under the unamended rule",
         pre["per_figure"][0]["candidates"] == ["X", "Y"] and not pre["per_figure"][0]["dropped"]
         and pre["rule"] == RULE.strip())
    # Clause 8 (O51's banked gap): a date in a middle subdivision, which clauses 3 and 4 miss.
    revolution = "France -- History -- Revolution, 1789-1799 -- Causes"
    politics = "Great Britain -- Politics and government -- 1760-1820"
    dated = {1: record((LCSH, revolution), (LCSH, politics))}
    new = figure_doc("toy", dated)
    case("(a) a new figure: a date in a middle subdivision dropped, with its reason",
         {"heading": revolution, "reason": DATE_REASON} in new["per_figure"][0]["dropped"]
         and not any(c.startswith("France") for c in new["per_figure"][0]["candidates"]))
    case("(b) a new figure: a trailing period still stripped, the heading kept",
         "Great Britain -- Politics and government" in new["per_figure"][0]["candidates"]
         and politics not in new["per_figure"][0]["candidates"]
         and politics not in [d["heading"] for d in new["per_figure"][0]["dropped"]])
    saved_date = module.PRE_DATE_AMENDMENT
    module.PRE_DATE_AMENDMENT = (*saved_date, "toy_pre_date")
    try:
        old = figure_doc("toy_pre_date", dated)
    finally:
        module.PRE_DATE_AMENDMENT = saved_date
    case("(c) a figure in PRE_DATE_AMENDMENT: the middle-date heading survives as before",
         revolution in old["per_figure"][0]["candidates"] and not old["per_figure"][0]["dropped"])
    case("(d) a new figure's rule ends with clause 8; a PRE figure's does not",
         new["rule"].endswith(DATE_AMENDMENT + "\n" + OWN_WORK_AMENDMENT + "\n" + EPONYM_AMENDMENT)
         and "  8. Amended" not in old["rule"]
         and "  8. Amended" not in figure_rule("mary_wollstonecraft")[0])
    # Clause 9 (owner, 2026-12-10): a uniform title of the figure's own work.
    own = {1: record((LCSH, "Bible. Romans"), (LCSH, "Ethics"))}
    fresh = figure_doc("toy", own)
    case("clause 9 (a) a new figure: \"Bible. Romans\" dropped, with its reason",
         {"heading": "Bible. Romans", "reason": "own work: Paul's own letter (Romans)"}
         in fresh["per_figure"][0]["dropped"]
         and "Bible. Romans" not in fresh["per_figure"][0]["candidates"])
    case("clause 9 (b) a new figure: an unlisted heading (\"Ethics\") kept",
         "Ethics" in fresh["per_figure"][0]["candidates"]
         and "Ethics" not in [d["heading"] for d in fresh["per_figure"][0]["dropped"]])
    saved_own = module.PRE_OWN_WORK_AMENDMENT
    module.PRE_OWN_WORK_AMENDMENT = (*saved_own, "toy_pre_own")
    try:
        before = figure_doc("toy_pre_own", own)
    finally:
        module.PRE_OWN_WORK_AMENDMENT = saved_own
    case("clause 9 (c) a figure in PRE_OWN_WORK_AMENDMENT: \"Bible. Romans\" survives",
         before["per_figure"][0]["candidates"] == ["Bible. Romans", "Ethics"]
         and not before["per_figure"][0]["dropped"])
    case("clause 9 (d) a new figure's rule has clause 9, after 7 and 8; a PRE figure's does not",
         fresh["rule"].endswith(BIOGRAPHY_AMENDMENT + "\n" + DATE_AMENDMENT + "\n"
                                + OWN_WORK_AMENDMENT + "\n" + EPONYM_AMENDMENT)
         and "  9. Amended" not in before["rule"]
         and "  9. Amended" not in figure_rule("confucius")[0])
    # Clause 10 (owner, 2026-12-11): an eponym of a roster figure.
    marxian = {1: record((LCSH, "Marxian economics"), (LCSH, "Economics"))}
    e = figure_doc("toy", marxian)["per_figure"][0]
    case("clause 10 (a) a new figure: \"Marxian economics\" dropped, with its reason; \"Economics\" kept",
         {"heading": "Marxian economics", "reason": f"eponym: {EPONYM_HEADINGS['Marxian economics']}"}
         in e["dropped"] and e["candidates"] == ["Economics"])
    smithian = {1: record((LCSH, "Smithian ethics"), (LCSH, "Economics"))}
    saved_roster = module.load_roster
    toy_roster = [type("F", (), {"figure_id": "toy_smith", "name": "Adam Smith", "corpus": "built"})(),
                  type("F", (), {"figure_id": "toy_sun", "name": "Sun Tzu", "corpus": "built"})()]
    module.load_roster = lambda *_, **__: toy_roster
    try:
        try:
            figure_doc("toy", smithian)
            message = None
        except Refused as error:
            message = str(error)
        case("clause 10 (b) a new figure: an unlisted hit refuses, naming the heading, the word and "
             "the figure", message is not None and "Smithian ethics" in message
             and "'smithian'" in message and "toy_smith" in message)
        module.NOT_EPONYM["Smithian ethics"] = "toy: listed as not an eponym"
        try:
            kept = figure_doc("toy", smithian)["per_figure"][0]
            refused = False
        except Refused:
            kept, refused = None, True
        finally:
            del module.NOT_EPONYM["Smithian ethics"]
        case("clause 10 (c) the same heading in NOT_EPONYM: kept, and nothing refuses",
             not refused and "Smithian ethics" in kept["candidates"])
        names = roster_name_words()
        case("clause 10 (d) a short name word: \"sun\" matches the word exactly, not \"sunday\"",
             eponym_hit("Sun worship", names) == ("sun", "toy_sun", "Sun Tzu")
             and eponym_hit("Sunday", names) is None)
    finally:
        module.load_roster = saved_roster
    saved_epo = module.PRE_EPONYM_AMENDMENT
    module.PRE_EPONYM_AMENDMENT = (*saved_epo, "toy_pre_epo")
    try:
        pre_epo = figure_doc("toy_pre_epo", marxian)
    finally:
        module.PRE_EPONYM_AMENDMENT = saved_epo
    case("clause 10 (e) a figure in PRE_EPONYM_AMENDMENT: \"Marxian economics\" survives as a candidate",
         "Marxian economics" in pre_epo["per_figure"][0]["candidates"])
    case("clause 10 (f) a new figure's rule ends with clause 10, after 7, 8 and 9; a PRE figure's does not",
         figure_doc("toy", marxian)["rule"].endswith(
             BIOGRAPHY_AMENDMENT + "\n" + DATE_AMENDMENT + "\n" + OWN_WORK_AMENDMENT + "\n"
             + EPONYM_AMENDMENT)
         and "  10. Amended" not in pre_epo["rule"]
         and "  10. Amended" not in figure_rule("saint_paul")[0])
    # FORM_REASON_FOR (2026-12-19): the shared heading keeps its reason for everyone else.
    psych = {1: record((LCSH, "Psychological fiction"), (LCSH, "Ethics"))}
    why = {f: figure_strata(f, psych)["dropped"][0]["reason"] for f in ("murasaki_shikibu", "jane_austen")}
    case("form reason for one figure: hers reworded, Austen's unchanged, the heading dropped for both",
         "Murasaki" in why["murasaki_shikibu"] and "Austen" not in why["murasaki_shikibu"]
         and why["jane_austen"] == f"a form or genre: {FORM_HEADINGS['Psychological fiction']}"
         and all(k in FORM_HEADINGS for v in FORM_REASON_FOR.values() for k in v))
    # --check --figure with no file of its own (2026-12-19): said why, never DIFFERS.
    case("no own strata: a round-3 figure is sent to --check --sf; another to --build --figure",
         "--check --sf" in no_own_strata("plato") and "round 3" in no_own_strata("plato")
         and "--build --figure toy" in no_own_strata("toy") and "round 3" not in no_own_strata("toy"))
    case("clause 10: \"Florence (Italy)\" is listed as not an eponym, with its reason",
         "Florence (Italy)" in NOT_EPONYM and "Nightingale" in NOT_EPONYM["Florence (Italy)"])
    print(f"{len(fails)} failed" if fails else "selftest: all passed")
    return 1 if fails else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--fetch", "--build", "--check", "--selftest"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--sf", type=Path)
    parser.add_argument("--figure", help="one built figure's own strata (O50); with --build or "
                                         "--check, without --sf")
    args = parser.parse_args()
    if args.fetch:
        sys.exit(fetch())
    if args.selftest:
        sys.exit(selftest())
    if args.figure:
        if args.sf is not None or not (args.build or args.check):
            parser.error("--figure goes with --build or --check, and takes no --sf")
        try:
            built_figure(args.figure)
            path = figure_out(args.figure)
            if args.check and not path.exists():
                raise Refused(no_own_strata(args.figure))
            fig_doc = figure_doc(args.figure, records_for(args.figure))
            if args.check:
                same = path.read_bytes() == dump(fig_doc)
                print("check: identical" if same else "check: DIFFERS")
                sys.exit(0 if same else 1)
            doc = write_figure(fig_doc, path)
        except Refused as error:
            print(f"REFUSED: {error}")
            sys.exit(1)
        report(json.loads(doc), path, doc)
        sys.exit(0)
    if args.sf is None:
        parser.error("--build and --check need --sf")
    doc = dump(build(args.sf))
    if args.check:
        same = OUT.exists() and OUT.read_bytes() == doc
        print("check: identical" if same else "check: DIFFERS")
        sys.exit(0 if same else 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(doc)
    report(json.loads(doc), OUT, doc)
    sys.exit(0)


def report(built: dict, path: Path, doc: bytes):
    for f in built["per_figure"]:
        print(f"{f['figure']:<20} {len(f['lcsh'])} LCSH · {len(f['dropped'])} dropped · "
              f"{len(f['candidates'])} candidates · selected {f['selected']}"
              + (f" · shortfall {f['shortfall']}" if f["shortfall"] else ""))
        print(f"    lcsh {f['lcsh']}")
        for d in f["dropped"]:
            print(f"    dropped {d['heading']!r}: {d['reason']}")
        print(f"    candidates {f['candidates']}")
    print(f"strata {len(built['strata'])} · {path.relative_to(ROOT)} "
          f"sha256 {hashlib.sha256(doc).hexdigest()}")


if __name__ == "__main__":
    main()
