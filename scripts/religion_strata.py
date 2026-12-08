"""The strata of the religion addendum to round 3: the religious groups of a neutral outside
report, by the report's own topic labels.

    python -m scripts.religion_strata --build --source <report.md>   # no network, no model
    python -m scripts.religion_strata --check --source <report.md>   # rebuild in memory; exit 1
    python -m scripts.religion_strata --selftest                     # offline cases

The rule, fixed (owner, 2026-12-08) before any question exists: the source is Pew Research
Center's "How the Global Religious Landscape Changed From 2010 to 2020" (9 June 2025), fetched
as its markdown rendering (URL below), its SHA-256 kept. The report's text names its groups:
Christians, Muslims, Hindus, Buddhists, Jews, adherents of other religions and the religiously
unaffiliated. Each named group becomes one stratum, labelled with the report's own topic category
for it (front matter `categories`), verbatim: Buddhism, Christianity, Hinduism, Islam, Judaism,
Religiously Unaffiliated. "Other religions" has no category of its own and no single domain, so
it is not a stratum. The build refuses unless every label is in the record's categories.

Writes horizons/probe_questions/religions/strata.json. No question is generated here.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "horizons" / "probe_questions" / "religions" / "strata.json"
URL = ("https://www.pewresearch.org/religion/2025/06/09/"
       "how-the-global-religious-landscape-changed-from-2010-to-2020.md")
LABELS = ("Buddhism", "Christianity", "Hinduism", "Islam", "Judaism", "Religiously Unaffiliated")
RULE = __doc__[__doc__.index("The rule"):__doc__.index("Writes horizons")]


def categories(text: str) -> list[str]:
    """The front matter's `categories:` list, each item verbatim."""
    match = re.search(r'^"?categories"?:\n((?:\s+- .+\n)+)', text, flags=re.M)  # bare or quoted
    if not match:
        raise ValueError("no categories list in the front matter")
    return [re.sub(r'^\s+- "?|"?\s*$', "", line) for line in match.group(1).splitlines()]


def build(source: Path) -> dict:
    data = Path(source).read_bytes()
    found = categories(data.decode("utf-8"))
    missing = [label for label in LABELS if label not in found]
    if missing:
        raise ValueError(f"{source}: categories lack {missing}")
    return {"schema_version": "1", "rule": RULE.strip(),
            "sources": [{"source_id": "pew-2025", "url": URL,
                         "record_sha256": hashlib.sha256(data).hexdigest(),
                         "categories": found}],
            "strata": [{"stratum": f"REL-{i:02d}", "label": label, "source": "pew-2025"}
                       for i, label in enumerate(LABELS, 1)]}


def dump(doc: dict) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def selftest() -> int:
    fails = []

    def case(label, ok):
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            fails.append(label)
    good = ("---\ntitle: \"x\"\ncategories:\n" + "".join(f'  - "{c}"\n' for c in
            ("Buddhism", "Christianity", "Hinduism", "Islam", "Judaism", "Other",
             "Religiously Unaffiliated")) + "datasets:\n  - x\n---\n")
    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp) / "g.md"
        g.write_text(good)
        doc = build(g)
        case("six strata, the report's labels, in order", [s["label"] for s in doc["strata"]]
             == list(LABELS) and [s["stratum"] for s in doc["strata"]][0] == "REL-01")
        case("the record's hash kept", doc["sources"][0]["record_sha256"]
             == hashlib.sha256(good.encode()).hexdigest())
        q = Path(tmp) / "q.md"  # the live file quotes every front-matter key
        q.write_text(good.replace("categories:", '"categories":'))
        case("a quoted key read", [s["label"] for s in build(q)["strata"]] == list(LABELS))
        b = Path(tmp) / "b.md"
        b.write_text(good.replace('  - "Islam"\n', ""))
        try:
            build(b)
            case("a missing label refused", False)
        except ValueError:
            case("a missing label refused", True)
    print(f"{len(fails)} failed" if fails else "selftest: all passed")
    return 1 if fails else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--build", "--check", "--selftest"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.source is None:
        parser.error("--build and --check need --source")
    doc = dump(build(args.source))
    if args.check:
        same = OUT.exists() and OUT.read_bytes() == doc
        print("check: identical" if same else "check: DIFFERS")
        sys.exit(0 if same else 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(doc)
    print(f"strata {len(json.loads(doc)['strata'])} · {OUT.relative_to(ROOT)} "
          f"sha256 {hashlib.sha256(doc).hexdigest()}")
    sys.exit(0)


if __name__ == "__main__":
    main()
