"""Chunk the verified clean Kant texts. Run from the repository root, after acquire.py:

    python corpora/immanuel_kant/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes data/chunks.jsonl and
data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter: no split point lies in a run-in title line (Rule 3: a
title stays the first line of its section), and none falls inside or at the end of a protected short: each of
Kant's labels with the opening words of the paragraph it introduces, and each word table as printed. The kit's
title_check then verifies every unit independently. Where the edition numbers its sections with a leading '§'
(the Prolegomena, the Critique of Judgement), each chunk's locator names the sections it spans, and a separate
recomputation from the chunk's own text must agree (Descartes's G3).

What is protected comes to this file from the strip report, which render_unit writes. So it is checked against a
second statement that never passes through that report: the recipe's pinned TITLES, LABELS and TABLES, found in
each unit's clean text by this file's own code (pinned_protection). The protected sets must equal them entry for
entry, per kind, and no chunk may end on a label, on or inside a title line, or inside a table.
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

BASE = Path('corpora/immanuel_kant')
# (Gutenberg number, clean file, translator), in Manifest order.
SOURCES = ((4280, 'critique_of_pure_reason', 'J. M. D. Meiklejohn'), (52821, 'prolegomena', 'Paul Carus (revision)'),
           (5682, 'groundwork', 'T. K. Abbott'), (5683, 'critique_of_practical_reason', 'T. K. Abbott'),
           (5684, 'elements_of_ethics', 'T. K. Abbott'), (48433, 'critique_of_judgement', 'J. H. Bernard'),
           (50922, 'perpetual_peace', 'M. Campbell Smith'), (46060, 'counterfeiting', 'anonymous (1798)'))
# Independent of configuration: Smith's list, and the hazards audited in Kant's kept text (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect'))
# Unit id: date, in clean-file order. A third statement, apart from acquire.py and the Manifest: the strip report
# and the chronology are both checked against it.
UNITS = {
    'ik-cpr-preface-1': '1781', 'ik-cpr-preface-2': '1787', 'ik-cpr-introduction': '1781', 'ik-cpr-aesthetic': '1781',
    'ik-cpr-logic': '1781', 'ik-cpr-analytic': '1781', 'ik-cpr-analytic-b1': '1781', 'ik-cpr-analytic-b1c1': '1781',
    'ik-cpr-analytic-b1c2': '1787', 'ik-cpr-analytic-b2': '1781', 'ik-cpr-analytic-b2-intro': '1781',
    'ik-cpr-analytic-b2c1': '1781', 'ik-cpr-analytic-b2c2': '1781', 'ik-cpr-analytic-b2c3': '1781',
    'ik-cpr-amphiboly': '1781', 'ik-cpr-dialectic': '1781', 'ik-cpr-dialectic-b1': '1781', 'ik-cpr-dialectic-b2': '1781',
    'ik-cpr-dialectic-b2c1': '1787', 'ik-cpr-dialectic-b2c2': '1781', 'ik-cpr-dialectic-b2c3': '1781',
    'ik-cpr-dialectic-appendix': '1781', 'ik-cpr-method': '1781', 'ik-cpr-method-c1': '1781', 'ik-cpr-method-c2': '1781',
    'ik-cpr-method-c3': '1781', 'ik-cpr-method-c4': '1781',
    **{f'ik-pro-{k}': '1783' for k in ('introduction', 'preamble', 'part1', 'part2', 'part2-appendix', 'part3',
                                         'scholia', 'appendix')},
    **{f'ik-gw-{k}': '1785' for k in ('preface', 's1', 's2', 's3', 'concluding')},
    **{f'ik-cprr-{k}': '1788' for k in ('preface', 'introduction', 'p1b1c1', 'p1b1c2', 'p1b1c3', 'p1b2c1', 'p1b2c2',
                                          'p2', 'conclusion')},
    'ik-mee-preface': '1797', 'ik-mee-introduction': '1797',
    **{f'ik-cj-{k}': '1790' for k in ('preface', 'introduction', 'p1-m1', 'p1-m2', 'p1-m3', 'p1-m4', 'p1-remark1',
                                        'p1-b2', 'p1-b2a', 'p1-b2b', 'p1-remark2', 'p1-deduction', 'p1-d2',
                                        'p1-appendix', 'p2', 'p2-d1', 'p2-d2', 'p2-methodology', 'teleology-remark')},
    **{f'ik-pp-{k}': '1795' for k in ('opening', 's1', 's2', 'supplement1', 'supplement2', 'appendix1', 'appendix2')},
    'ik-cb': '1785',
}
TOTAL_UNITS = 78
# ───── The third statement (INSTR 14): literals, written from the build verified by four independent rounds ─────
# Neither acquire.py nor the strip report is read for these. Counts catch a move between the pinned lists; the
# shape tests below also catch a swap; the heading words catch a unit given another unit's title.
# Unit id: (run-in title lines, labels, word tables).
PROTECTED_COUNTS = {
    'ik-cpr-preface-1': (0, 0, 0), 'ik-cpr-preface-2': (0, 0, 0), 'ik-cpr-introduction': (7, 0, 0),
    'ik-cpr-aesthetic': (10, 0, 0), 'ik-cpr-logic': (4, 0, 0), 'ik-cpr-analytic': (1, 0, 0),
    'ik-cpr-analytic-b1': (1, 0, 0), 'ik-cpr-analytic-b1c1': (6, 0, 2), 'ik-cpr-analytic-b1c2': (16, 0, 0),
    'ik-cpr-analytic-b2': (0, 0, 0), 'ik-cpr-analytic-b2-intro': (0, 0, 0), 'ik-cpr-analytic-b2c1': (0, 0, 0),
    'ik-cpr-analytic-b2c2': (12, 9, 1), 'ik-cpr-analytic-b2c3': (0, 0, 0), 'ik-cpr-amphiboly': (1, 0, 1),
    'ik-cpr-dialectic': (4, 0, 0), 'ik-cpr-dialectic-b1': (3, 0, 0), 'ik-cpr-dialectic-b2': (0, 0, 0),
    'ik-cpr-dialectic-b2c1': (3, 0, 2), 'ik-cpr-dialectic-b2c2': (25, 16, 1), 'ik-cpr-dialectic-b2c3': (8, 0, 0),
    'ik-cpr-dialectic-appendix': (1, 0, 0), 'ik-cpr-method': (0, 0, 0), 'ik-cpr-method-c1': (5, 0, 0),
    'ik-cpr-method-c2': (3, 0, 0), 'ik-cpr-method-c3': (0, 0, 0), 'ik-cpr-method-c4': (0, 0, 0),
    'ik-pro-introduction': (0, 0, 0), 'ik-pro-preamble': (5, 0, 0), 'ik-pro-part1': (1, 3, 0),
    'ik-pro-part2': (2, 0, 3), 'ik-pro-part2-appendix': (1, 0, 0), 'ik-pro-part3': (7, 0, 1),
    'ik-pro-scholia': (0, 0, 0), 'ik-pro-appendix': (2, 0, 0), 'ik-gw-preface': (0, 0, 0), 'ik-gw-s1': (0, 0, 0),
    'ik-gw-s2': (3, 0, 0), 'ik-gw-s3': (5, 0, 0), 'ik-gw-concluding': (0, 0, 0), 'ik-cprr-preface': (0, 0, 0),
    'ik-cprr-introduction': (0, 0, 0), 'ik-cprr-p1b1c1': (10, 11, 1), 'ik-cprr-p1b1c2': (1, 0, 1),
    'ik-cprr-p1b1c3': (1, 0, 0), 'ik-cprr-p1b2c1': (0, 0, 0), 'ik-cprr-p1b2c2': (9, 0, 0), 'ik-cprr-p2': (0, 0, 0),
    'ik-cprr-conclusion': (0, 0, 0), 'ik-mee-preface': (0, 0, 0), 'ik-mee-introduction': (24, 3, 1),
    'ik-cj-preface': (0, 0, 0), 'ik-cj-introduction': (9, 0, 1), 'ik-cj-p1-m1': (6, 0, 0), 'ik-cj-p1-m2': (5, 0, 0),
    'ik-cj-p1-m3': (9, 0, 0), 'ik-cj-p1-m4': (6, 0, 0), 'ik-cj-p1-remark1': (0, 0, 0), 'ik-cj-p1-b2': (2, 0, 0),
    'ik-cj-p1-b2a': (3, 0, 0), 'ik-cj-p1-b2b': (2, 0, 0), 'ik-cj-p1-remark2': (0, 0, 0),
    'ik-cj-p1-deduction': (25, 1, 0), 'ik-cj-p1-d2': (5, 2, 0), 'ik-cj-p1-appendix': (1, 0, 0),
    'ik-cj-p2': (1, 0, 0), 'ik-cj-p2-d1': (7, 0, 0), 'ik-cj-p2-d2': (10, 0, 0), 'ik-cj-p2-methodology': (13, 2, 0),
    'ik-cj-teleology-remark': (0, 0, 0), 'ik-pp-opening': (0, 0, 0), 'ik-pp-s1': (6, 0, 0), 'ik-pp-s2': (3, 0, 0),
    'ik-pp-supplement1': (0, 0, 0), 'ik-pp-supplement2': (0, 0, 0), 'ik-pp-appendix1': (0, 0, 0),
    'ik-pp-appendix2': (0, 0, 0), 'ik-cb': (2, 5, 0),
}
# Kant's label forms, the full stop optional.
LABEL_SHAPE = re.compile(r'(?:PROOF|ANTITHESIS|ON THE ANTITHESIS|THEOREM|Explanation|REMARKS?(?: I{1,3})?|COROLLARY|'
                         r'Remark I{1,3}|_Remark(?: I{1,3}\.)?_|Proof of the (?:Major|Minor)|Universal Observation)\.?')
# A title-shaped line: opening with "§" and a number (Arabic or Roman), a Roman numeral with a full stop, or
# "Section"; or set wholly in capitals. Only a single-line paragraph of at most TITLE_SHAPE_WORDS words is tested:
# Carus prints the Prolegomena's "§ n." run into whole prose paragraphs (the shortest of them 47 words).
TITLE_SHAPE = re.compile(r'(?:§ ?(?:\d|[IVXLC]+\b)|[IVXLC]+\.(?: |$)|Section\b|SECTION\b)')
TITLE_SHAPE_WORDS = 40
# Title-shaped single-line paragraphs that are none of a table line, a label or a run-in title: unit id -> {text: count}.
TITLE_SHAPE_ALLOWED = {
    'ik-cpr-method-c2': {'1. WHAT CAN I KNOW? 2. WHAT OUGHT I TO DO? 3. WHAT MAY I HOPE?': 1},
}
# Unit id: the distinctive words of its printed heading, each of which its title, its locator and the strip report's
# printed headings must contain (case and underscores ignored, note markers like [12] removed, whole words).
HEADING_WORDS = {
    'ik-cpr-preface-1': ('FIRST EDITION',),
    'ik-cpr-preface-2': ('SECOND EDITION',),
    'ik-cpr-introduction': ('INTRODUCTION',),
    'ik-cpr-aesthetic': ('TRANSCENDENTAL ÆSTHETIC',),
    'ik-cpr-logic': ('TRANSCENDENTAL LOGIC',),
    'ik-cpr-analytic': ('TRANSCENDENTAL ANALYTIC',),
    'ik-cpr-analytic-b1': ('ANALYTIC OF CONCEPTIONS',),
    'ik-cpr-analytic-b1c1': ('OF THE TRANSCENDENTAL CLUE',),
    'ik-cpr-analytic-b1c2': ('OF THE DEDUCTION OF THE PURE CONCEPTIONS',),
    'ik-cpr-analytic-b2': ('ANALYTIC OF PRINCIPLES',),
    'ik-cpr-analytic-b2-intro': ('INTRODUCTION',),
    'ik-cpr-analytic-b2c1': ('OF THE SCHEMATISM',),
    'ik-cpr-analytic-b2c2': ('SYSTEM OF ALL PRINCIPLES',),
    'ik-cpr-analytic-b2c3': ('PHENOMENA AND NOUMENA',),
    'ik-cpr-amphiboly': ('AMPHIBOLY OF THE CONCEPTIONS OF REFLECTION',),
    'ik-cpr-dialectic': ('TRANSCENDENTAL DIALECTIC', 'INTRODUCTION'),
    'ik-cpr-dialectic-b1': ('OF THE CONCEPTIONS OF PURE REASON',),
    'ik-cpr-dialectic-b2': ('OF THE DIALECTICAL PROCEDURE OF PURE REASON',),
    'ik-cpr-dialectic-b2c1': ('OF THE PARALOGISMS OF PURE REASON',),
    'ik-cpr-dialectic-b2c2': ('THE ANTINOMY OF PURE REASON',),
    'ik-cpr-dialectic-b2c3': ('THE IDEAL OF PURE REASON',),
    'ik-cpr-dialectic-appendix': ('OF THE REGULATIVE EMPLOYMENT OF THE IDEAS',),
    'ik-cpr-method': ('TRANSCENDENTAL DOCTRINE OF METHOD',),
    'ik-cpr-method-c1': ('THE DISCIPLINE OF PURE REASON',),
    'ik-cpr-method-c2': ('THE CANON OF PURE REASON',),
    'ik-cpr-method-c3': ('THE ARCHITECTONIC OF PURE REASON',),
    'ik-cpr-method-c4': ('THE HISTORY OF PURE REASON',),
    'ik-pro-introduction': ('INTRODUCTION',),
    'ik-pro-preamble': ('PREAMBLE',),
    'ik-pro-part1': ('FIRST PART OF THE TRANSCENDENTAL PROBLEM',),
    'ik-pro-part2': ('SECOND PART OF THE TRANSCENDENTAL PROBLEM',),
    'ik-pro-part2-appendix': ('APPENDIX TO THE PURE SCIENCE OF NATURE',),
    'ik-pro-part3': ('THIRD PART OF THE MAIN TRANSCENDENTAL PROBLEM',),
    'ik-pro-scholia': ('SCHOLIA',),
    'ik-pro-appendix': ('APPENDIX',),
    'ik-gw-preface': ('PREFACE',),
    'ik-gw-s1': ('FIRST SECTION',),
    'ik-gw-s2': ('SECOND SECTION',),
    'ik-gw-s3': ('THIRD SECTION',),
    'ik-gw-concluding': ('CONCLUDING REMARK',),
    'ik-cprr-preface': ('PREFACE',),
    'ik-cprr-introduction': ('INTRODUCTION',),
    'ik-cprr-p1b1c1': ('OF THE PRINCIPLES OF PURE PRACTICAL REASON',),
    'ik-cprr-p1b1c2': ('OF THE CONCEPT OF AN OBJECT OF PURE PRACTICAL REASON',),
    'ik-cprr-p1b1c3': ('OF THE MOTIVES OF PURE PRACTICAL REASON',),
    'ik-cprr-p1b2c1': ('OF A DIALECTIC OF PURE PRACTICAL REASON GENERALLY',),
    'ik-cprr-p1b2c2': ('OF THE DIALECTIC OF PURE REASON IN DEFINING THE', 'SUMMUM BONUM'),
    'ik-cprr-p2': ('METHODOLOGY OF PURE PRACTICAL REASON',),
    'ik-cprr-conclusion': ('CONCLUSION',),
    'ik-mee-preface': ('PREFACE',),
    'ik-mee-introduction': ('INTRODUCTION',),
    'ik-cj-preface': ('PREFACE',),
    'ik-cj-introduction': ('INTRODUCTION',),
    'ik-cj-p1-m1': ('FIRST MOMENT',),
    'ik-cj-p1-m2': ('SECOND MOMENT',),
    'ik-cj-p1-m3': ('THIRD MOMENT',),
    'ik-cj-p1-m4': ('FOURTH MOMENT',),
    'ik-cj-p1-remark1': ('GENERAL REMARK ON THE FIRST SECTION OF THE ANALYTIC',),
    'ik-cj-p1-b2': ('ANALYTIC OF THE SUBLIME',),
    'ik-cj-p1-b2a': ('OF THE MATHEMATICALLY SUBLIME',),
    'ik-cj-p1-b2b': ('OF THE DYNAMICALLY SUBLIME IN NATURE',),
    'ik-cj-p1-remark2': ('GENERAL REMARK UPON THE EXPOSITION OF THE AESTHETICAL REFLECTIVE JUDGEMENT',),
    'ik-cj-p1-deduction': ('DEDUCTION OF', 'AESTHETICAL JUDGEMENTS'),
    'ik-cj-p1-d2': ('DIALECTIC OF THE AESTHETICAL JUDGEMENT',),
    'ik-cj-p1-appendix': ('APPENDIX',),
    'ik-cj-p2': ('CRITIQUE OF THE TELEOLOGICAL JUDGEMENT',),
    'ik-cj-p2-d1': ('ANALYTIC OF THE TELEOLOGICAL JUDGEMENT',),
    'ik-cj-p2-d2': ('DIALECTIC OF THE TELEOLOGICAL JUDGEMENT',),
    'ik-cj-p2-methodology': ('METHODOLOGY OF THE TELEOLOGICAL JUDGEMENT',),
    'ik-cj-teleology-remark': ('GENERAL REMARK ON TELEOLOGY',),
    'ik-pp-opening': ('PERPETUAL PEACE',),
    'ik-pp-s1': ('FIRST SECTION', 'PRELIMINARY ARTICLES'),
    'ik-pp-s2': ('SECOND SECTION', 'DEFINITIVE ARTICLES'),
    'ik-pp-supplement1': ('FIRST SUPPLEMENT', 'CONCERNING THE GUARANTEE OF PERPETUAL PEACE'),
    'ik-pp-supplement2': ('SECOND SUPPLEMENT', 'A SECRET ARTICLE FOR PERPETUAL PEACE'),
    'ik-pp-appendix1': ('APPENDIX I', 'ON THE DISAGREEMENT BETWEEN MORALS AND POLITICS'),
    'ik-pp-appendix2': ('APPENDIX II', 'CONCERNING THE HARMONY OF POLITICS WITH MORALS'),
    'ik-cb': ('COUNTERFEITING BOOKS',),
}
# The recipe's pinned lists (acquire.py's TITLES, LABELS and TABLES), loaded as data: never the strip report.
_spec = importlib.util.spec_from_file_location('kant_acquire_pinned', BASE / 'acquire.py')
PINNED = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PINNED)
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')
# The works whose sections the edition numbers with a leading '§': their chunk locators name the sections spanned.
SECTION_WORKS = ('Prolegomena to Any Future Metaphysics', 'Critique of Judgement')
SECTION = re.compile(r'(?m)^§ (\d+(?:[a-z]|\.[a-c])?)\.?(?= |$)')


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


def section_locator(locator, heads, a, b):
    """`locator, § X` or `locator, §§ X–Y`: X the section the chunk text[a:b] begins in (or, before the unit's first
    section, the first that begins inside it), Y the last whose number begins a line inside it; the bare locator
    for a chunk wholly before the unit's first section."""
    inside = [k for x, k in heads if x < b]
    if not inside:
        return locator
    first = [k for x, k in heads if x <= a][-1] if heads[0][0] <= a else inside[0]
    last = inside[-1]
    return f'{locator}, § {first}' if first == last else f'{locator}, §§ {first}–{last}'


def recomputed_sections(text, a, b):
    """G3, independent of section_locator: the sections of text[a:b], found line by line from the unit's start."""
    marks, pos = [], 0
    for line in text.split('\n'):
        m = re.match(r'§ (\d+[a-z]?(?:\.[a-c])?)\.?(?: |$)', line)
        if m:
            marks.append((pos, m[1]))
        pos += len(line) + 1
    before = [k for x, k in marks if x <= a]
    within = [k for x, k in marks if a < x < b]
    if not before and not within:
        return None
    first = before[-1] if before else within[0]
    last = within[-1] if within else first
    return first if first == last else f'{first}–{last}'


def _spaced(s):
    """A pinned line as a pattern that allows any whitespace between its words (tables are dedented when kept)."""
    return r'\s+'.join(map(re.escape, s.split()))


def _titles_of(line, titles):
    """The pinned titles that make up `line`, joined by single spaces (consecutive titles share one line), or None."""
    for t in sorted(titles, key=len, reverse=True):
        if line == t:
            return [t]
        if line.startswith(t + ' '):
            rest = _titles_of(line[len(t) + 1:], titles)
            if rest is not None:
                return [t] + rest
    return None


def pinned_protection(uid, text):
    """What must be protected in one unit, from the recipe's pinned lists alone, found in its clean text by this
    file's own code. Returns {kind: [(entry, start, end)]}: the protected text, and the span a chunk may not end
    inside or at the end of. Raises, naming the unit, kind and entry, when a pinned entry is not found as pinned.

    tables: each pinned (first, last) pair, found once across whitespace; its entry runs from its first character to
            its last, or, for a table that ends the unit, to the end of its second-to-last line.
    run_in_titles: the first line of a paragraph, with its body on the next line, that is made wholly of pinned
            titles; every pinned title must be used exactly as often as it is pinned.
    labels: a paragraph (after any title line) equal to a pinned label, as often as pinned; its entry carries as
            many opening words of the next paragraph as make it unique in the unit."""
    tables, labels, titles, used = [], [], [], []
    for first, last in PINNED.TABLES.get(uid, []):
        hits = list(re.finditer(_spaced(first), text))
        require(len(hits) == 1, f'{uid}: table: pinned first line found {len(hits)} times, not once: {first!r}')
        a = hits[0].start()
        m = re.compile(_spaced(last)).search(text, a)
        require(m is not None, f'{uid}: table: pinned last line not found after its first: {last!r}')
        entry = text[a:m.end()]
        if m.end() == len(text):
            entry = entry.rstrip()
            entry = entry[:entry.rfind('\n')].rstrip()
        tables.append((entry, a, m.end()))
    pinned_titles, pinned_labels = PINNED.TITLES.get(uid, []), PINNED.LABELS.get(uid, [])
    for p in [0] + [m.end() for m in re.finditer(r'\n\n', text)]:
        if any(text.rfind('\n', 0, a) + 1 <= p < b for _, a, b in tables):
            continue
        end = text.find('\n\n', p)
        end = len(text) if end < 0 else end
        eol, body = text.find('\n', p), p
        if 0 <= eol < end:
            parts = _titles_of(text[p:eol], set(pinned_titles))
            if parts:
                require(text[eol + 1:].split('\n', 1)[0].strip(), f'{uid}: run_in_titles: a title line without its body: {text[p:eol]!r}')
                titles.append((text[p:eol], p, eol))
                used += parts
                body = eol + 1
        if text[body:end] in pinned_labels:
            require(end < len(text), f'{uid}: labels: a label ends the unit: {text[body:end]!r}')
            for m in [None] + list(re.finditer(r'\S+', text[end + 2:])):
                entry = text[body:end] if m is None else text[body:end + 2 + m.end()]
                if len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1:
                    break
            else:
                raise ValueError(f'{uid}: labels: no unique entry for {text[body:end]!r}')
            labels.append((entry, body, body + len(entry)))
    for kind, want, got in (('run_in_titles', pinned_titles, used), ('labels', pinned_labels, [text[x:y].split('\n\n')[0] for _, x, y in labels])):
        missing, extra = Counter(want) - Counter(got), Counter(got) - Counter(want)
        require(not missing and not extra, f'{uid}: {kind}: pinned entries not found as pinned: missing '
                                           f'{sorted(missing)[:3]}, extra {sorted(extra)[:3]}')
    return dict(run_in_titles=titles, labels=labels, tables=tables)


def protection_check(uid, text, record, protected, ends):
    """(b) the protected sets equal the pinned ones, entry for entry, per kind; (c) no chunk ends (at `ends`, the
    offsets where a chunk other than the last ends) on a label, on or inside a title line, or inside a table."""
    pinned = pinned_protection(uid, text)
    shorts = Counter(protected.shorts)
    for kind, given in (('run_in_titles', Counter(record['run_in_titles'])), ('labels', Counter(record['labels']))):
        want = Counter(e for e, _, _ in pinned[kind]) if kind == 'run_in_titles' else Counter(
            text[x:y].split('\n\n')[0] for _, x, y in pinned[kind])
        require(given == want, f'{uid}: {kind}: the strip report differs from the pinned list: missing '
                               f'{sorted(want - given)[:3]}, extra {sorted(given - want)[:3]}')
    require(Counter(protected.lines) == Counter(e for e, _, _ in pinned['run_in_titles']),
            f'{uid}: run_in_titles: protected lines differ from the pinned titles: missing '
            f'{sorted(set(e for e, _, _ in pinned["run_in_titles"]) - protected.lines)[:3]}, '
            f'extra {sorted(protected.lines - set(e for e, _, _ in pinned["run_in_titles"]))[:3]}')
    for kind in ('labels', 'tables'):
        for entry, _, _ in pinned[kind]:
            require(shorts[entry] == 1, f'{uid}: {kind}: a pinned entry is not protected once: {entry[:80]!r}')
    extra = shorts - Counter(e for kind in ('labels', 'tables') for e, _, _ in pinned[kind])
    require(not extra, f'{uid}: a protected short that no pinned label or table accounts for: {sorted(extra)[:2]!r}')
    for e in ends:
        for kind, spans in pinned.items():
            for entry, a, b in spans:
                require(not a < e <= b, f'{uid}: {kind}: a chunk ends at offset {e}, on or inside {entry[:60]!r}')


def _heading_form(s):
    return ' '.join(re.sub(r'\[\d+\]', '', s.replace('_', ' ')).upper().split())


def third_statement_check(uid, text, record, pinned):
    """The literals above, which the build never reads: per-unit counts, shapes over every paragraph, heading words."""
    want = dict(zip(('run_in_titles', 'labels', 'tables'), PROTECTED_COUNTS[uid]))
    for kind, n in want.items():
        found = {'pinned': len(pinned[kind]), 'strip report': len(record[kind])}
        for where, k in found.items():
            require(k == n, f'{uid}: {kind}: {k} in the {where}, not the {n} the third statement pins')
    labels_at = {a for _, a, _ in pinned['labels']}
    tables = [(a, b) for _, a, b in pinned['tables']]
    allowed = Counter(TITLE_SHAPE_ALLOWED.get(uid, {}))
    seen, p = Counter(), 0
    for para in text.split('\n\n'):
        first, _, rest = para.partition('\n')
        body, q = (rest, p + len(first) + 1) if rest and first in record['run_in_titles'] else (para, p)
        start = q + len(body) - len(body.lstrip())
        in_table = any(a <= start < b for a, b in tables)
        if LABEL_SHAPE.fullmatch(body) and not in_table:
            require(q in labels_at, f'{uid}: labels: a label-shaped paragraph that is not a protected label: {body!r}')
        line = para.strip()
        if ('\n' not in para and len(line.split()) <= TITLE_SHAPE_WORDS and not in_table and p not in labels_at
                and (TITLE_SHAPE.match(line) or (re.search(r'[A-Za-zÀ-ÿ]', line) and line == line.upper()))):
            seen[line] += 1
            require(seen[line] <= allowed[line], f'{uid}: run_in_titles: a title-shaped line standing alone, cut from any '
                                                 f'body and in no allowance list: {line[:100]!r}')
        p += len(para) + 2
    require(seen == allowed, f'{uid}: run_in_titles: allowance list not met: {dict(allowed - seen)}')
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
    require(manifest['figure_id'] == 'immanuel_kant', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, *_ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations, protected_counts = {}, {}, [], Counter()
    for (n, name, translator), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        require(sr['translator'] == translator, f'{name}: translator differs from the strip report')
        units = list(parse_units(raw.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in sr['units']] == [k for k in UNITS if k in meta],
                f'{name}: unit order or count')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and (label == u['work'] or label.startswith(u['work'] + ', ')), f'{uid}: unit label')
            require(u['date'] == dating['date'] == UNITS[uid] == LOCATOR_YEAR.search(u['locator'])[1]
                    and dating['date_precision'] == 'year' and dating['basis'] == u['basis'],
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            protected = Protected(lines=frozenset(u['run_in_titles']), shorts=frozenset(u['protected_shorts']))
            require(len(protected.lines) == len(u['run_in_titles']) and len(protected.shorts) == len(u['protected_shorts']),
                    f'{uid}: a protected text listed twice')
            require(len(u['protected_shorts']) == len(u['labels']) + len(u['tables']), f'{uid}: protected shorts count')
            protected_counts['run_in_titles'] += len(protected.lines)
            protected_counts['labels'] += len(u['labels'])
            protected_counts['tables'] += len(u['tables'])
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
            heads = [(m.start(), m[1]) for m in SECTION.finditer(text)] if work in SECTION_WORKS else []
            offset = 0
            for i, piece in enumerate(pieces):
                cid = f'{uid}-{i + 1:03d}'
                require(text.startswith(piece, offset), f'{cid}: source offset mismatch')
                a = offset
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
                loc = section_locator(locator, heads, a, a + len(piece)) if heads else locator
                if work in SECTION_WORKS:
                    span = recomputed_sections(text, a, a + len(piece))
                    want = locator if span is None else (f'{locator}, § {span}' if '–' not in span else f'{locator}, §§ {span}')
                    require(loc == want, f'{cid}: locator {loc!r} differs from the sections it holds ({want!r})')
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work,
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=loc, text=piece, word_count=count, title=label,
                                   date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=translator, source=n,
                                   source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == list(UNITS) and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    # Every numbered section of a sectioned unit is named by some chunk's locator, in order, without a gap.
    for uid in dict.fromkeys(c['book'] for c in chunks if c['work'] in SECTION_WORKS):
        mine = [c for c in chunks if c['book'] == uid]
        text = '\n\n'.join(c['text'] for c in mine)
        order = [m[1] for m in SECTION.finditer(text)]
        named = []
        for c in mine:
            m = re.search(r'§§? ([0-9a-z.]+)(?:–([0-9a-z.]+))?$', c['locator'])
            if m:
                named.append((order.index(m[1]), order.index(m[2] or m[1])))
        if order:
            require(named and named[0][0] == 0 and named[-1][1] == len(order) - 1 and all(x <= y for x, y in named)
                    and all(nxt[0] in (prev[1], prev[1] + 1) for prev, nxt in zip(named, named[1:])),
                    f'{uid}: section locators do not cover its sections contiguously')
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
