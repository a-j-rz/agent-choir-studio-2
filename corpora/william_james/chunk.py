"""Chunk the verified clean James texts. Run from the repository root, after acquire.py:

    python corpora/william_james/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes data/chunks.jsonl and
data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter: no split point lies in a run-in line (rule 3: the Briefer
Course's run-in headings, the section numerals and subheads stay the first line of their section), and none falls
inside or at the end of a protected short (each of the two column titles of Pragmatism's Lecture I, with the
opening words of the paragraph it heads). The kit's title_check then verifies every unit independently. Locators
name the work, the unit's year and the division; none is finer than the unit.

What is protected comes to this file from the strip report, which acquire.py writes. It is checked against two
statements that never pass through that report: the recipe's pinned SECTION_LINES and LABELS, found in each unit's
clean text by this file's own code, and the third statement below (O68), literals written here from the verified
build: per-unit counts of each protected kind, shape tests of this file's own over every paragraph, and the printed
heading's words for every unit title.
"""
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import (Protected, abbreviation_candidate, end_check, serialise, split_section,  # noqa: E402
                                title_check, word_stats, words)

BASE = Path('corpora/william_james')
# (Gutenberg number, clean file), in Manifest order.
SOURCES = ((55262, 'psychology_briefer_course'), (26659, 'will_to_believe'), (621, 'varieties_of_religious_experience'),
           (5116, 'pragmatism'), (11984, 'pluralistic_universe'), (5117, 'meaning_of_truth'))
# Independent of configuration: Smith's list, and the hazards audited in James's kept text (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect'))
# ───── The third statement (O68): literals, written from the verified build ─────
# Neither acquire.py nor the strip report is read for these. Unit id: date, in clean-file order.
UNITS = {
    'wj-pbc-preface': '1892', **{f'wj-pbc-c{i:02d}': '1892' for i in range(1, 27)}, 'wj-pbc-epilogue': '1892',
    'wj-wtb-preface': '1897', 'wj-wtb-e01': '1896', 'wj-wtb-e02': '1895', 'wj-wtb-e03': '1882', 'wj-wtb-e04': '1881',
    'wj-wtb-e05': '1884', 'wj-wtb-e06': '1891', 'wj-wtb-e07': '1880', 'wj-wtb-e08': '1897', 'wj-wtb-e09': '1882',
    'wj-wtb-e10': '1896',
    **{f'wj-vre-{k}': '1902' for k in ('preface', 'l01', 'l02', 'l03', 'l04-05', 'l06-07', 'l08', 'l09', 'l10', 'l11-13',
                                       'l14-15', 'l16-17', 'l18', 'l19', 'l20', 'postscript')},
    **{f'wj-prag-{k}': '1907' for k in ('preface', 'l01', 'l02', 'l03', 'l04', 'l05', 'l06', 'l07', 'l08')},
    **{f'wj-pu-l{i:02d}': '1909' for i in range(1, 9)}, 'wj-pu-appa': '1905', 'wj-pu-appb': '1905', 'wj-pu-appc': '1909',
    'wj-mt-preface': '1909', 'wj-mt-c01': '1885', 'wj-mt-c02': '1895', 'wj-mt-c03': '1904', 'wj-mt-c04': '1904',
    'wj-mt-c05': '1905', 'wj-mt-c06': '1907', 'wj-mt-c07': '1909', 'wj-mt-c08': '1908', 'wj-mt-c09': '1909',
    'wj-mt-c10': '1909', 'wj-mt-c11': '1906', 'wj-mt-c12': '1908', 'wj-mt-c13': '1909', 'wj-mt-c14': '1909',
    'wj-mt-c15': '1909',
}
TOTAL_UNITS = 91
# Unit id: (run-in lines, labels). Units not listed have none.
PROTECTED_COUNTS = {
    'wj-pbc-c01': (6, 0), 'wj-pbc-c02': (14, 0), 'wj-pbc-c03': (16, 0), 'wj-pbc-c04': (13, 0), 'wj-pbc-c05': (9, 0),
    'wj-pbc-c06': (2, 0), 'wj-pbc-c07': (2, 0), 'wj-pbc-c08': (13, 0), 'wj-pbc-c09': (8, 0), 'wj-pbc-c10': (6, 0),
    'wj-pbc-c11': (11, 0), 'wj-pbc-c12': (21, 0), 'wj-pbc-c13': (11, 0), 'wj-pbc-c14': (3, 0), 'wj-pbc-c15': (8, 0),
    'wj-pbc-c16': (15, 0), 'wj-pbc-c17': (4, 0), 'wj-pbc-c18': (12, 0), 'wj-pbc-c19': (7, 0), 'wj-pbc-c20': (12, 0),
    'wj-pbc-c21': (11, 0), 'wj-pbc-c22': (8, 0), 'wj-pbc-c23': (1, 0), 'wj-pbc-c24': (11, 0), 'wj-pbc-c25': (6, 0),
    'wj-pbc-c26': (19, 0), 'wj-pbc-epilogue': (6, 0), 'wj-wtb-e01': (10, 0), 'wj-wtb-e02': (4, 0),
    'wj-wtb-e03': (1, 0), 'wj-wtb-e06': (5, 0), 'wj-vre-l16-17': (3, 0), 'wj-prag-l01': (0, 2), 'wj-pu-appa': (6, 0),
    'wj-mt-c05': (3, 0), 'wj-mt-c06': (1, 0), 'wj-mt-c07': (2, 0), 'wj-mt-c08': (8, 0),
}
# A label's shape: the column titles printed in capitals over a list.
LABEL_SHAPE = re.compile(r'THE [A-Z]+-MINDED')
# A heading's shape, tested on every single-line paragraph: three or more letters and no lower-case letter; a bare
# numeral (Roman, or Arabic with a full stop); one to three capitalised words with no closing punctuation
# ("Appendix"); or a bare parenthesised page reference ("(See note to p. 121.)"). None may stand alone: each is a
# run-in line's or a label.
TITLE_SHAPE = re.compile(r"[^a-z]*[A-Z]{3}[^a-z]*|[IVXL]+\.?|\d+\.|[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}"
                         r"|\((?:See|Cf\.|Compare) [^()]*\)\.?")
TITLE_SHAPE_WORDS = 14
# A run-in line's own shape: "--" only at its end, and the body after it opening with a letter, digit, underscore,
# bracket or quotation mark (never "--" or a comma), so a heading line that loses or takes words cannot pass.
RUNIN_DASH = re.compile(r'--.')
RUNIN_BODY_SHAPE = re.compile(r'''[A-Za-z0-9_(\['"‘“]''')
# Per work: the SHA-256 of its run-in lines, read by shape, in order, joined by line breaks (the verified build's).
RUNIN_SHA = {
    'psychology_briefer_course': 'd40c72758e0ef06db05a4d636c8a40574ce66059aba1e2e8d2ac205a201c129c',
    'will_to_believe': '948588ff50372aa63f59b051ee4fba3b44248fa64bee97a3fbcd4339966b6f5e',
    'varieties_of_religious_experience': 'a9eac03d5c0a52e57d956daeedac70c66c55d6f1cb7426159c06d6ced27e07e3',
    'pragmatism': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'pluralistic_universe': '19b47a3db24a544b23b1adde3fda9c0e3242d3f2e2197771aff9cd589f1d51bb',
    'meaning_of_truth': '770ca888110929e9582cd5ff459f54be364c3e00bf8231176a3dcf403fcb7f27',
}
# Unit id: the distinctive words of its printed heading, each of which its title, its locator and the strip report's
# printed headings must contain (case and underscores ignored, note markers removed, whole words).
HEADING_WORDS = {
    'wj-pbc-preface': ('PREFACE',),
    'wj-pbc-c01': ('INTRODUCTORY',),
    'wj-pbc-c02': ('SENSATION IN GENERAL',),
    'wj-pbc-c03': ('SIGHT',),
    'wj-pbc-c04': ('HEARING',),
    'wj-pbc-c05': ('TOUCH, THE TEMPERATURE SENSE, THE MUSCULAR SENSE, AND PAIN',),
    'wj-pbc-c06': ('SENSATIONS OF MOTION',),
    'wj-pbc-c07': ('THE STRUCTURE OF THE BRAIN',),
    'wj-pbc-c08': ('THE FUNCTIONS OF THE BRAIN',),
    'wj-pbc-c09': ('SOME GENERAL CONDITIONS OF NEURAL ACTIVITY',),
    'wj-pbc-c10': ('HABIT',),
    'wj-pbc-c11': ('THE STREAM OF CONSCIOUSNESS',),
    'wj-pbc-c12': ('THE SELF',),
    'wj-pbc-c13': ('ATTENTION',),
    'wj-pbc-c14': ('CONCEPTION',),
    'wj-pbc-c15': ('DISCRIMINATION',),
    'wj-pbc-c16': ('ASSOCIATION',),
    'wj-pbc-c17': ('THE SENSE OF TIME',),
    'wj-pbc-c18': ('MEMORY',),
    'wj-pbc-c19': ('IMAGINATION',),
    'wj-pbc-c20': ('PERCEPTION',),
    'wj-pbc-c21': ('THE PERCEPTION OF SPACE',),
    'wj-pbc-c22': ('REASONING',),
    'wj-pbc-c23': ('CONSCIOUSNESS AND MOVEMENT',),
    'wj-pbc-c24': ('EMOTION',),
    'wj-pbc-c25': ('INSTINCT',),
    'wj-pbc-c26': ('WILL',),
    'wj-pbc-epilogue': ('EPILOGUE', 'PSYCHOLOGY AND PHILOSOPHY'),
    'wj-wtb-preface': ('PREFACE',),
    'wj-wtb-e01': ('THE WILL TO BELIEVE',),
    'wj-wtb-e02': ('IS LIFE WORTH LIVING?',),
    'wj-wtb-e03': ('THE SENTIMENT OF RATIONALITY',),
    'wj-wtb-e04': ('REFLEX ACTION AND THEISM',),
    'wj-wtb-e05': ('THE DILEMMA OF DETERMINISM',),
    'wj-wtb-e06': ('THE MORAL PHILOSOPHER AND THE MORAL LIFE',),
    'wj-wtb-e07': ('GREAT MEN AND THEIR ENVIRONMENT',),
    'wj-wtb-e08': ('THE IMPORTANCE OF INDIVIDUALS',),
    'wj-wtb-e09': ('ON SOME HEGELISMS',),
    'wj-wtb-e10': ('WHAT PSYCHICAL RESEARCH HAS ACCOMPLISHED',),
    'wj-vre-preface': ('PREFACE',),
    'wj-vre-l01': ('LECTURE I', 'RELIGION AND NEUROLOGY'),
    'wj-vre-l02': ('LECTURE II', 'CIRCUMSCRIPTION OF THE TOPIC'),
    'wj-vre-l03': ('LECTURE III', 'THE REALITY OF THE UNSEEN'),
    'wj-vre-l04-05': ('LECTURES IV AND V', 'THE RELIGION OF HEALTHY-MINDEDNESS'),
    'wj-vre-l06-07': ('LECTURES VI AND VII', 'THE SICK SOUL'),
    'wj-vre-l08': ('LECTURE VIII', 'THE DIVIDED SELF, AND THE PROCESS OF ITS UNIFICATION'),
    'wj-vre-l09': ('LECTURE IX', 'CONVERSION'),
    'wj-vre-l10': ('LECTURE X', 'CONVERSION—CONCLUDED'),
    'wj-vre-l11-13': ('LECTURES XI, XII, AND XIII', 'SAINTLINESS'),
    'wj-vre-l14-15': ('LECTURES XIV AND XV', 'THE VALUE OF SAINTLINESS'),
    'wj-vre-l16-17': ('LECTURES XVI AND XVII', 'MYSTICISM'),
    'wj-vre-l18': ('LECTURE XVIII', 'PHILOSOPHY'),
    'wj-vre-l19': ('LECTURE XIX', 'OTHER CHARACTERISTICS'),
    'wj-vre-l20': ('LECTURE XX', 'CONCLUSIONS'),
    'wj-vre-postscript': ('POSTSCRIPT',),
    'wj-prag-preface': ('PREFACE',),
    'wj-prag-l01': ('LECTURE I', 'THE PRESENT DILEMMA IN PHILOSOPHY'),
    'wj-prag-l02': ('LECTURE II', 'WHAT PRAGMATISM MEANS'),
    'wj-prag-l03': ('LECTURE III', 'SOME METAPHYSICAL PROBLEMS PRAGMATICALLY CONSIDERED'),
    'wj-prag-l04': ('LECTURE IV', 'THE ONE AND THE MANY'),
    'wj-prag-l05': ('LECTURE V', 'PRAGMATISM AND COMMON SENSE'),
    'wj-prag-l06': ('LECTURE VI', "PRAGMATISM'S CONCEPTION OF TRUTH"),
    'wj-prag-l07': ('LECTURE VII', 'PRAGMATISM AND HUMANISM'),
    'wj-prag-l08': ('LECTURE VIII', 'PRAGMATISM AND RELIGION'),
    'wj-pu-l01': ('LECTURE I', 'THE TYPES OF PHILOSOPHIC THINKING'),
    'wj-pu-l02': ('LECTURE II', 'MONISTIC IDEALISM'),
    'wj-pu-l03': ('LECTURE III', 'HEGEL AND HIS METHOD'),
    'wj-pu-l04': ('LECTURE IV', 'CONCERNING FECHNER'),
    'wj-pu-l05': ('LECTURE V', 'THE COMPOUNDING OF CONSCIOUSNESS'),
    'wj-pu-l06': ('LECTURE VI', 'BERGSON AND HIS CRITIQUE OF INTELLECTUALISM'),
    'wj-pu-l07': ('LECTURE VII', 'THE CONTINUITY OF EXPERIENCE'),
    'wj-pu-l08': ('LECTURE VIII', 'CONCLUSIONS'),
    'wj-pu-appa': ('APPENDIX A', 'THE THING AND ITS RELATIONS'),
    'wj-pu-appb': ('APPENDIX B', 'THE EXPERIENCE OF ACTIVITY'),
    'wj-pu-appc': ('APPENDIX C', 'ON THE NOTION OF REALITY AS CHANGING'),
    'wj-mt-preface': ('PREFACE',),
    'wj-mt-c01': ('THE FUNCTION OF COGNITION',),
    'wj-mt-c02': ('THE TIGERS IN INDIA',),
    'wj-mt-c03': ('HUMANISM AND TRUTH',),
    'wj-mt-c04': ('THE RELATION BETWEEN KNOWER AND KNOWN',),
    'wj-mt-c05': ('THE ESSENCE OF HUMANISM',),
    'wj-mt-c06': ('A WORD MORE ABOUT TRUTH',),
    'wj-mt-c07': ('PROFESSOR PRATT ON TRUTH',),
    'wj-mt-c08': ('THE PRAGMATIST ACCOUNT OF TRUTH AND ITS MISUNDERSTANDERS',),
    'wj-mt-c09': ('THE MEANING OF THE WORD TRUTH',),
    'wj-mt-c10': ('THE EXISTENCE OF JULIUS CAESAR',),
    'wj-mt-c11': ('THE ABSOLUTE AND THE STRENUOUS LIFE',),
    'wj-mt-c12': ('PROFESSOR HEBERT ON PRAGMATISM',),
    'wj-mt-c13': ("ABSTRACTIONISM AND 'RELATIVISMUS'",),
    'wj-mt-c14': ('TWO ENGLISH CRITICS',),
    'wj-mt-c15': ('A DIALOGUE',),
}
# The recipe's pinned lists (acquire.py's SECTION_LINES and LABELS), loaded as data: never the strip report.
_spec = importlib.util.spec_from_file_location('james_acquire_pinned', BASE / 'acquire.py')
PINNED = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PINNED)
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def parse_units(clean):
    require(clean.endswith('\n') and not clean.endswith('\n\n'), 'Clean file ending')
    markers = list(MARKER.finditer(clean))
    require(markers and markers[0].start() == 0, 'Missing first unit')
    for i, m in enumerate(markers):
        b = markers[i + 1].start() if i + 1 < len(markers) else len(clean)
        suffix = '\n\n' if i + 1 < len(markers) else '\n'
        region = clean[m.end():b]
        require(region.endswith(suffix), 'Missing unit boundary')
        text = region[:-len(suffix)]
        require(text and '[[' not in text, 'Unexpected structure')
        yield m[1], m[2], text


def runin_by_shape(text):
    """The run-in lines of a unit, by this file's own reading: the first line of every paragraph that has more than
    one line (rendering flattens every printed paragraph to one line; only a run-in join adds a line break)."""
    return [p.split('\n', 1)[0] for p in text.split('\n\n') if '\n' in p]


def pinned_protection(uid, text):
    """What must be protected in one unit, from the recipe's pinned lists alone, found in its clean text by this
    file's own code. Returns {kind: [(entry, start, end)]}: the protected text and the span a chunk may not end inside
    or at the end of. Raises, naming the unit, kind and entry, when a pinned entry is not found as pinned.

    section_lines: each pinned line, in order, opening a paragraph (alone, or followed on its line by the run-in
            heading printed after it), its body on the next line; the span is the whole line.
    labels: each pinned label, a whole paragraph, as often as pinned; its entry carries as many opening words of the
            next paragraph as make it unique in the unit."""
    lines, labels = [], []
    for line in PINNED.SECTION_LINES.get(uid, []):
        hits = [m for m in re.finditer(r'(?:^|(?<=\n\n))' + re.escape(line) + r'(?: [^\n]*)?\n(?=\S)', text)]
        require(len(hits) == 1, f'{uid}: section_lines: pinned line found {len(hits)} times opening a paragraph: {line!r}')
        lines.append((hits[0].group()[:-1], hits[0].start(), hits[0].end() - 1))
    for label in PINNED.LABELS.get(uid, []):
        hits = [m.start() for m in re.finditer(r'(?:^|(?<=\n\n))' + re.escape(label) + r'\n\n', text)]
        require(len(hits) == 1, f'{uid}: labels: pinned label found {len(hits)} times as a paragraph: {label!r}')
        end = hits[0] + len(label)
        for m in re.finditer(r'\S+', text[end + 2:]):
            entry = text[hits[0]:end + 2 + m.end()]
            if len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1:
                break
        else:
            raise ValueError(f'{uid}: labels: no unique entry for {label!r}')
        labels.append((entry, hits[0], hits[0] + len(entry)))
    return dict(section_lines=lines, labels=labels)


def protection_check(uid, text, record, protected, ends):
    """(b) the protected sets equal what the pinned lists and this file's shape reading give, entry for entry, per
    kind; (c) no chunk ends (at `ends`, the offsets where a chunk other than the last ends) on or inside a run-in line
    or a label."""
    pinned = pinned_protection(uid, text)
    by_shape = Counter(runin_by_shape(text))
    require(Counter(record['run_in_titles']) == by_shape, f'{uid}: run_in_titles: the strip report differs from the '
            f'run-in lines read by shape: missing {sorted(by_shape - Counter(record["run_in_titles"]))[:3]}, extra '
            f'{sorted(Counter(record["run_in_titles"]) - by_shape)[:3]}')
    require(Counter(protected.lines) == by_shape, f'{uid}: run_in_titles: protected lines differ from the shape reading')
    for line, _, _ in pinned['section_lines']:
        require(by_shape[line] == 1, f'{uid}: section_lines: a pinned line is not a run-in line once: {line!r}')
    require(Counter(record['labels']) == Counter(PINNED.LABELS.get(uid, [])), f'{uid}: labels: the strip report differs '
            f'from the pinned list')
    require(Counter(protected.shorts) == Counter(e for e, _, _ in pinned['labels']),
            f'{uid}: labels: protected shorts differ from the pinned labels found in the text')
    spans = [(a, b, e) for kind in pinned.values() for e, a, b in kind]
    spans += [(m.start(), m.start() + len(p.split('\n', 1)[0]), p.split('\n', 1)[0])
              for m in re.finditer(r'(?:^|(?<=\n\n))[^\n]+\n(?=\S)', text) for p in [m.group()]]
    for e in ends:
        for a, b, entry in spans:
            require(not a < e <= b, f'{uid}: a chunk ends at offset {e}, on or inside {entry[:60]!r}')


def _heading_form(s):
    return ' '.join(re.sub(r'\[\d+\]', '', s.replace('_', ' ')).upper().replace('‐', '-').split())


def third_statement_check(uid, text, record, pinned):
    """The literals above, which the build never reads: per-unit counts, shapes over every paragraph, heading words."""
    want = dict(zip(('run_in_titles', 'labels'), PROTECTED_COUNTS.get(uid, (0, 0))))
    found = {'run_in_titles': {'shape': len(runin_by_shape(text)), 'strip report': len(record['run_in_titles'])},
             'labels': {'pinned': len(pinned['labels']), 'strip report': len(record['labels'])}}
    for kind, n in want.items():
        for where, k in found[kind].items():
            require(k == n, f'{uid}: {kind}: {k} in the {where}, not the {n} the third statement pins')
    labels_at = {a for _, a, _ in pinned['labels']}
    p = 0
    for para in text.split('\n\n'):
        if LABEL_SHAPE.fullmatch(para):
            require(p in labels_at, f'{uid}: labels: a label-shaped paragraph that is not a protected label: {para!r}')
        line = para.strip()
        if '\n' not in para and len(line.split()) <= TITLE_SHAPE_WORDS and p not in labels_at and TITLE_SHAPE.fullmatch(line):
            raise ValueError(f'{uid}: run_in_titles: a title-shaped line standing alone, cut from any body: {line[:100]!r}')
        p += len(para) + 2
    for para in text.split('\n\n'):
        if '\n' in para:
            line, body = para.split('\n', 1)
            require(not RUNIN_DASH.search(line) and RUNIN_BODY_SHAPE.match(body),
                    f'{uid}: run_in_titles: a run-in line out of shape: {para[:80]!r}')
    for label in record['labels']:
        require(LABEL_SHAPE.fullmatch(label), f'{uid}: labels: a protected label without a label\'s shape: {label!r}')
    for phrase in HEADING_WORDS[uid]:
        pat = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        for where, s in (('title', record['title']), ('locator', record['locator']),
                         ('printed headings', ' '.join(record['headings']))):
            require(pat.search(_heading_form(s)), f'{uid}: heading words: {phrase!r} not in its {where}: {s!r}')


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'william_james', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, _ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations, protected_counts = {}, {}, [], Counter()
    runin_digests = {}
    for (n, name), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        units = list(parse_units(raw.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in sr['units']] == [k for k in UNITS if k in meta],
                f'{name}: unit order or count')
        lines_by_shape = [line for _, _, text in units for line in runin_by_shape(text)]
        runin_digests[name] = sha('\n'.join(lines_by_shape).encode('utf-8'))
        require(runin_digests[name] == RUNIN_SHA[name], f'{name}: run-in lines differ from the verified build '
                f'({len(lines_by_shape)} lines, SHA-256 {runin_digests[name]})')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and label.startswith(u['work'] + ', '), f'{uid}: unit label')
            require(u['date'] == dating['date'] == UNITS[uid] == LOCATOR_YEAR.search(u['locator'])[1]
                    and dating['date_precision'] == 'year' and dating['date_label'] == UNITS[uid]
                    and dating['basis'] == u['basis'],
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            require(locator.startswith(f'{work} ({UNITS[uid]}), '), f'{uid}: locator shape')
            protected = Protected(lines=frozenset(u['run_in_titles']), shorts=frozenset(u['protected_shorts']))
            require(len(protected.lines) == len(u['run_in_titles']) and len(protected.shorts) == len(u['protected_shorts']),
                    f'{uid}: a protected text listed twice')
            require(len(u['protected_shorts']) == len(u['labels']), f'{uid}: protected shorts count')
            protected_counts['run_in_titles'] += len(protected.lines)
            protected_counts['labels'] += len(u['labels'])
            pieces = split_section(text, maximum, abbreviations, initials=True, protected=protected)
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            ends, at = [], 0
            for piece in pieces[:-1]:
                at = text.index(piece, at) + len(piece)
                ends.append(at)
            protection_check(uid, text, u, protected, ends)
            third_statement_check(uid, text, u, pinned_protection(uid, text))
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            if len(pieces) > 1:
                split_units.append(dict(unit_id=uid, parts=len(pieces)))
            offset = 0
            for i, piece in enumerate(pieces):
                cid = f'{uid}-{i + 1:03d}'
                require(text.startswith(piece, offset), f'{cid}: source offset mismatch')
                offset += len(piece)
                if i + 1 < len(pieces):
                    gap = re.match(r'\s+', text[offset:])
                    require(gap is not None, f'{cid}: missing split whitespace')
                    gap = gap[0]
                    if '\n\n' not in gap:
                        require(piece[-1] in '.!?;', f'{cid}: invalid split')
                        cuts.append(dict(chunk_id=cid, unit_id=uid, kind='semicolon' if piece[-1] == ';' else 'sentence',
                                         left=piece.split()[-12:], right=pieces[i + 1].split()[:12]))
                        end_check([(cid, piece), ('next', pieces[i + 1])], END_ABBREVIATIONS, initials=True)
                    elif abbreviation_candidate(piece.split()[-1]) in END_ABBREVIATIONS:
                        paragraph_end_abbreviations.append(dict(chunk_id=cid, last_token=piece.split()[-1]))
                    offset += len(gap)
                count = words(piece)
                require(0 < count <= maximum, f'{cid}: word count {count}')
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work,
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=locator, text=piece, word_count=count, title=label,
                                   date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=None, source=n, source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == list(UNITS) and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    for work in dict.fromkeys(c['work'] for c in chunks):
        subset = [c for c in chunks if c['work'] == work]
        per_work[work] = dict(chunk_count=len(subset), units=len({c['book'] for c in subset}),
                              words=sum(c['word_count'] for c in subset), word_counts=word_stats(subset))
    # No chunk may be a heading on its own: every stripped heading, and each of its lines.
    headings = {' '.join(p.split()) for r in strip.values() for u in r['units'] for h in u['headings']
                for p in [h, *h.split('\n')] if p.strip()}
    heading_only = [c['chunk_id'] for c in chunks if ' '.join(c['text'].split()) in headings]
    require(not heading_only, f'Heading-only chunks: {heading_only}')

    payload, digest = serialise(chunks)
    stats = word_stats(chunks)
    kinds = Counter(c['kind'] for c in cuts)
    report = dict(schema_version=1, total_chunks=len(chunks), unit_count=len(seen), word_counts=stats,
                  p90_method='nearest rank', split_units=split_units, chunks_sha256=digest, clean_sha256=clean_hashes,
                  config_sha256=sha(config_bytes), manifest_sha256=sha(manifest_bytes), per_work=per_work,
                  per_unit=dict(Counter(c['book'] for c in chunks)), protected=dict(protected_counts),
                  title_check_passed=True, nonparagraph_splits=cuts,
                  split_counts={'sentence': kinds['sentence'], 'semicolon': kinds['semicolon']},
                  end_check_passed=True, paragraph_end_abbreviations=paragraph_end_abbreviations,
                  heading_only_chunks=heading_only,
                  largest_chunks=[dict(chunk_id=c['chunk_id'], locator=c['locator'], word_count=c['word_count'])
                                  for c in sorted(chunks, key=lambda c: (-c['word_count'], c['chunk_id']))[:10]])
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; units {len(seen)}; words min/median/p90/max: '
          f'{stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per work: { {w: (v["units"], v["chunk_count"], v["words"]) for w, v in per_work.items()} }')
    print(f'Protected: {dict(protected_counts)}; nonparagraph splits: {report["split_counts"]}; '
          f'paragraph ends on an abbreviation: {len(paragraph_end_abbreviations)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
