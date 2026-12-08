"""The strata of the third class round (by figure domain): subject headings from Project
Gutenberg's own catalogue records of each built figure's pinned eBooks.

    From the repository root:
    python -m scripts.domain_strata --fetch         # rsync each catalogue record; never overwrites
    python -m scripts.domain_strata --build --sf <id.loc.gov JSON for sh85118629>
                                                    # no network, no model: writes strata.json
    python -m scripts.domain_strata --check --sf <same file>   # rebuild in memory; exit 1 on a diff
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

Writes horizons/probe_questions/domains/strata.json. Records are read from
corpora/<figure>/data/rdf/ (gitignored, like the texts). No question is generated here.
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
    "Classical literature": "the form of Plato's own books",
    "Comedy plays": "the genre of Shakespeare's own plays",
    "Dialogues, Greek": "the form of Plato's own books",
    "English poetry": "the form of Shakespeare's Sonnets",
    "Essays": "the form of Douglass's Collected Articles",
    "Historical drama": "the genre of Shakespeare's own plays",
    "Sonnets, English": "the form of Shakespeare's Sonnets",
    "Tragedies (Drama)": "the genre of Shakespeare's own plays",
    "Tragicomedy": "the genre of Shakespeare's own plays",
}
NS = {"rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#", "dcterms": "http://purl.org/dc/terms/",
      "dcam": "http://purl.org/dc/dcam/"}
LCSH = "http://purl.org/dc/terms/LCSH"
RULE = __doc__[__doc__.index("The rule"):__doc__.index("Writes horizons")]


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


def chronological(subdivision: str) -> bool:
    return bool(re.search(r"\d|\bcentury\b", subdivision, flags=re.I))


def strip_form(heading: str) -> str:
    parts = heading.split(" -- ")
    while len(parts) > 1 and (parts[-1] in FORM_SUBDIVISIONS or chronological(parts[-1])):
        parts.pop()
    return " -- ".join(parts)


def pick(figure_id: str, candidates: list[str]) -> tuple[list[str], str]:
    seed = hashlib.sha256((RULE + "\n" + "\n".join(candidates)).encode("utf-8")).hexdigest()
    if len(candidates) <= PER_FIGURE:
        return list(candidates), seed
    ranked = sorted(candidates, key=lambda h: hashlib.sha256(
        f"{seed}:{figure_id}:{h}".encode("utf-8")).hexdigest())
    return sorted(ranked[:PER_FIGURE]), seed


def figure_strata(figure_id: str, records: dict[int, bytes]) -> dict:
    raw, dropped, sources = [], [], []
    for n, data in records.items():
        sources.append({"ebook": n, "rdf_sha256": hashlib.sha256(data).hexdigest()})
        raw.extend(lcsh_subjects(data))
    candidates = []
    for heading in raw:
        reason = dropped_reason(heading)
        if reason:
            dropped.append({"heading": heading, "reason": reason})
            continue
        stripped = strip_form(heading)
        if stripped not in candidates:
            candidates.append(stripped)
    candidates.sort()
    chosen, seed = pick(figure_id, candidates)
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


def build(sf_json: Path, figures: list[str] | None = None) -> dict:
    figures = figures or [f.figure_id for f in load_roster() if f.corpus == "built"]
    per_figure, strata = [], []
    for figure_id in figures:
        records = {}
        for n in ebooks(figure_id):
            path = rdf_path(figure_id, n)
            if not path.exists():
                raise FileNotFoundError(f"{path}: run --fetch first")
            records[n] = path.read_bytes()
        result = figure_strata(figure_id, records)
        per_figure.append(result)
        for i, label in enumerate(result["selected"], 1):
            strata.append({"stratum": f"DOM-{figure_id}-{i}", "label": label,
                           "source": f"Project Gutenberg catalogue, LCSH, {figure_id}"})
    strata.append(sf_stratum(sf_json))
    return {"schema_version": "1", "rule": RULE.strip(), "per_figure": per_figure,
            "strata": strata}


def dump(doc: dict) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def fetch() -> int:
    for figure in [f.figure_id for f in load_roster() if f.corpus == "built"]:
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
    print(f"{len(fails)} failed" if fails else "selftest: all passed")
    return 1 if fails else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--fetch", "--build", "--check", "--selftest"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--sf", type=Path)
    args = parser.parse_args()
    if args.fetch:
        sys.exit(fetch())
    if args.selftest:
        sys.exit(selftest())
    if args.sf is None:
        parser.error("--build and --check need --sf")
    doc = dump(build(args.sf))
    if args.check:
        same = OUT.exists() and OUT.read_bytes() == doc
        print("check: identical" if same else "check: DIFFERS")
        sys.exit(0 if same else 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(doc)
    built = json.loads(doc)
    for f in built["per_figure"]:
        print(f"{f['figure']:<20} {len(f['lcsh'])} LCSH · {len(f['dropped'])} dropped · "
              f"{len(f['candidates'])} candidates · selected {f['selected']}"
              + (f" · shortfall {f['shortfall']}" if f["shortfall"] else ""))
        for d in f["dropped"]:
            print(f"    dropped {d['heading']!r}: {d['reason']}")
        print(f"    candidates {f['candidates']}")
    print(f"strata {len(built['strata'])} · {OUT.relative_to(ROOT)} "
          f"sha256 {hashlib.sha256(doc).hexdigest()}")
    sys.exit(0)


if __name__ == "__main__":
    main()
