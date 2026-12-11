"""Verify Marx's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/karl_marx/acquire.py

Reads data/raw/pg{61,1346,46423}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt
and data/strip_report.json. Every span is located by an audited literal context, never by a line
number; the note markers and bodies are located by shape inside an audited region, and their labels
are checked against the printed series.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique

BASE = Path('corpora/karl_marx')
RULE = '-' * 70

MANIFESTO = 'Manifesto of the Communist Party'
BRUMAIRE = 'The Eighteenth Brumaire of Louis Bonaparte'
CRITIQUE = 'A Contribution to the Critique of Political Economy'
INTRODUCTION = 'Introduction to the Critique of Political Economy'
M_LOC = 'Manifesto of the Communist Party (1848, with Engels)'
B_LOC = 'The Eighteenth Brumaire of Louis Bonaparte (1852)'
C_LOC = 'A Contribution to the Critique of Political Economy (1859)'
I_LOC = 'Introduction to the Critique of Political Economy (1857; unpublished in his life)'

# Units: (code, work, title, locator, date, headings, context).
#   headings: the printed headings that open the unit, in order, separated only by whitespace (or a
#     note marker, which is stripped as such); each is stripped as chapter_heading.
#   context: a literal that occurs once in the file and begins where the unit begins.
# Strips: (category, start literal, end literal); the span runs from the start of the first to the
# end of the second, each occurring once in the file.
SOURCES = {
    61: dict(
        name='manifesto', bytes=94315,
        sha256='ba4623f09e411351ad4f34488289c70eceda8fb9d7977c1db64f0f01ed80cb59',
        translator='Samuel Moore, revised by Friedrich Engels (1888)',
        strips=[
            ('front_matter', 'The Communist Manifesto\n\nby Karl Marx and Friedrich Engels',
             'IV. POSITION OF THE COMMUNISTS IN RELATION TO THE VARIOUS EXISTING OPPOSITION PARTIES'),
        ],
        units=[
            ('preamble', MANIFESTO, 'Preamble', f'{M_LOC}, Preamble', '1848', (),
             'A spectre is haunting Europe'),
            ('s1', MANIFESTO, 'Sect. I', f'{M_LOC}, Sect. I', '1848',
             ('I.\nBOURGEOIS AND PROLETARIANS',), None),
            ('s2', MANIFESTO, 'Sect. II', f'{M_LOC}, Sect. II', '1848',
             ('II.\nPROLETARIANS AND COMMUNISTS',), None),
            ('s3-1a', MANIFESTO, 'Sect. III, 1. A.', f'{M_LOC}, Sect. III, 1. A.', '1848',
             ('III.\nSOCIALIST AND COMMUNIST LITERATURE', '1. REACTIONARY SOCIALISM',
              '_A. Feudal Socialism_'), None),
            ('s3-1b', MANIFESTO, 'Sect. III, 1. B.', f'{M_LOC}, Sect. III, 1. B.', '1848',
             ('_B. Petty-Bourgeois Socialism_',), None),
            ('s3-1c', MANIFESTO, 'Sect. III, 1. C.', f'{M_LOC}, Sect. III, 1. C.', '1848',
             ('_C. German, or “True,” Socialism_',), None),
            ('s3-2', MANIFESTO, 'Sect. III, 2.', f'{M_LOC}, Sect. III, 2.', '1848',
             ('2. CONSERVATIVE, OR BOURGEOIS, SOCIALISM',), None),
            ('s3-3', MANIFESTO, 'Sect. III, 3.', f'{M_LOC}, Sect. III, 3.', '1848',
             ('3. CRITICAL-UTOPIAN SOCIALISM AND COMMUNISM',), None),
            ('s4', MANIFESTO, 'Sect. IV', f'{M_LOC}, Sect. IV', '1848',
             ('IV.\nPOSITION OF THE COMMUNISTS IN RELATION TO THE VARIOUS EXISTING\nOPPOSITION PARTIES',),
             None),
        ],
        notes=None,
    ),
    1346: dict(
        name='brumaire', bytes=276779,
        sha256='af5e849d9eb157bf437ca46808357492f837709af3a44a93cba8e64fed310f95',
        translator='Daniel De Leon (1897)',
        strips=[
            ('front_matter', 'THE EIGHTEENTH\n', 'CHARLES H. KERR & COMPANY\n\n' + RULE),
            ('publisher_note', 'PUBLISHER’S NOTE TO THIRD EDITION', '    C. H. K.\n    March, 1913.'),
            ('translator_preface', 'TRANSLATOR’S PREFACE', '    D. D. L.\n    New York, Sept. 12, 1897.'),
            ('front_matter', 'THE EIGHTEENTH BRUMAIRE\n', 'OF\n' + ' ' * 27 + 'LOUIS BONAPARTE'),
            ('notes_heading', 'column.[36]\n\n' + RULE, 'Endnotes'),
        ],
        units=[
            (f's{i}', BRUMAIRE, f'Sect. {r}', f'{B_LOC}, Sect. {r}', '1852', (f'{r}.',), f'{r}.\n\n{first}')
            for i, (r, first) in enumerate([
                ('I', 'Hegel says somewhere'), ('II', 'Let us resume the thread'),
                ('III', 'On May 29, 1849, the legislative'), ('IV', 'The National Assembly reconvened'),
                ('V', 'The strife immediately broke out'), ('VI', 'The coalition with the Mountain'),
                ('VII', 'The _Social Republic_ appeared')], start=1)
        ],
        # Notes: bodies follow the notes heading to the envelope's end; markers sit in the units.
        notes=dict(body=r'(?m)^\[(\d+)\]: ', labels=range(1, 37), block_after='Endnotes',
                   covered={}),
    ),
    46423: dict(
        name='critique', bytes=541130,
        sha256='d01f83d5c8d1d726406fa583d282b709402aae156c1940252e370ca856fade9c',
        translator='N. I. Stone (1904)',
        strips=[
            ('transcriber_note', '------------------------------------------------\n  Transcriber’s Note:',
             'two upright\n  lines.\n  ------------------------------------------------'),
            ('front_matter', 'A CONTRIBUTION TO\n  THE CRITIQUE OF',
             'By the International Library Publishing Co.'),
            ('translator_preface', 'TRANSLATOR’S PREFACE.', 'New York, October, 1903.'),
            ('front_matter', 'CONTENTS.\n',
             'Index                                                             313'),
            ('duplicate', '+4. Produktion, Produktions-mittel', 'Stämme, Rassen etc.‖'),
            ('editor_closing', '(End of Manuscript.)', '(End of Manuscript.)'),
            ('notes_heading', 'FOOTNOTES:', 'FOOTNOTES:'),
            ('index', 'AUTHORS QUOTED IN ZUR KRITIK', '  Young, 231.'),
        ],
        units=[
            ('preface', CRITIQUE, 'Preface', f'{C_LOC}, Preface', '1859', ('AUTHOR’S PREFACE.',), None),
            ('ch1', CRITIQUE, 'Ch. I', f'{C_LOC}, Ch. I', '1859',
             ('CAPITAL IN GENERAL.', 'BOOK I.', 'CHAPTER I.', 'COMMODITIES.'), 'CAPITAL IN GENERAL.\n\n\n\n\nBOOK I.'),
            ('ch1-a', CRITIQUE, 'Ch. I, §A', f'{C_LOC}, Ch. I, §A', '1859',
             ('NOTES ON THE HISTORY OF THE THEORY OF COMMODITIES.',), None),
            ('ch2', CRITIQUE, 'Ch. II', f'{C_LOC}, Ch. II', '1859',
             ('CHAPTER II.', 'MONEY OR SIMPLE CIRCULATION.'), None),
            ('ch2-1', CRITIQUE, 'Ch. II, §1', f'{C_LOC}, Ch. II, §1', '1859',
             ('1. THE MEASURE OF VALUE.',), None),
            ('ch2-b', CRITIQUE, 'Ch. II, §B', f'{C_LOC}, Ch. II, §B', '1859',
             ('B. THEORIES OF THE UNIT OF MEASURE OF MONEY.',), None),
            ('ch2-2', CRITIQUE, 'Ch. II, §2', f'{C_LOC}, Ch. II, §2', '1859',
             ('2. THE MEDIUM OF CIRCULATION.',), None),
            ('ch2-2a', CRITIQUE, 'Ch. II, §2a', f'{C_LOC}, Ch. II, §2a', '1859',
             ('a. THE METAMORPHOSIS OF COMMODITIES.',), None),
            ('ch2-2b', CRITIQUE, 'Ch. II, §2b', f'{C_LOC}, Ch. II, §2b', '1859',
             ('b. THE CIRCULATION OF MONEY.',), None),
            ('ch2-2c', CRITIQUE, 'Ch. II, §2c', f'{C_LOC}, Ch. II, §2c', '1859',
             ('C. COIN AND SYMBOLS OF VALUE.',), None),
            ('ch2-3', CRITIQUE, 'Ch. II, §3', f'{C_LOC}, Ch. II, §3', '1859', ('3. MONEY.',), None),
            ('ch2-3a', CRITIQUE, 'Ch. II, §3a', f'{C_LOC}, Ch. II, §3a', '1859', ('a. HOARDING.',), None),
            ('ch2-3b', CRITIQUE, 'Ch. II, §3b', f'{C_LOC}, Ch. II, §3b', '1859',
             ('b. MEANS OF PAYMENT.',), None),
            ('ch2-3c', CRITIQUE, 'Ch. II, §3c', f'{C_LOC}, Ch. II, §3c', '1859', ('c. WORLD MONEY.',), None),
            ('ch2-4', CRITIQUE, 'Ch. II, §4', f'{C_LOC}, Ch. II, §4', '1859',
             ('4. THE PRECIOUS METALS.',), None),
            ('ch2-c', CRITIQUE, 'Ch. II, §C', f'{C_LOC}, Ch. II, §C', '1859',
             ('C. THEORIES OF THE MEDIUM OF CIRCULATION AND OF MONEY.',), None),
            ('intro-1', INTRODUCTION, '§1', f'{I_LOC}, §1', '1857',
             ('Introduction\n\nto the\n\nCritique of Political Economy.', '1. PRODUCTION IN GENERAL.'),
             'Introduction\n\nto the\n\nCritique'),
            ('intro-2', INTRODUCTION, '§2', f'{I_LOC}, §2', '1857',
             ('2. THE GENERAL RELATION OF PRODUCTION TO DISTRIBUTION, EXCHANGE, AND\n       CONSUMPTION.',),
             None),
            ('intro-3', INTRODUCTION, '§3', f'{I_LOC}, §3', '1857',
             ('3. THE METHOD OF POLITICAL ECONOMY.',), None),
            # Part 4's printed heading carries note marker [165] and a stray "(1)"; both go with it.
            ('intro-4', INTRODUCTION, '§4', f'{I_LOC}, §4', '1857',
             ('4. PRODUCTION, MEANS OF PRODUCTION, AND CONDITIONS OF PRODUCTION,\n       THE RELATIONS '
              'OF PRODUCTION AND DISTRIBUTION.[165] THE CONNECTION\n       BETWEEN FORM OF STATE AND '
              'PROPERTY ON THE ONE HAND AND RELATIONS\n       OF PRODUCTION AND DISTRIBUTION(1) ON THE '
              'OTHER. LEGAL RELATIONS.\n       FAMILY RELATIONS.',), None),
        ],
        # Markers covered by a larger stripped span, not stripped on their own.
        notes=dict(body=r'(?m)^\[(\d+)\] ', labels=range(1, 170), block_after='FOOTNOTES:',
                   covered={1: 'translator_preface', 165: 'chapter_heading', 167: 'duplicate',
                            168: 'duplicate'}),
    ),
}

EXPECTED_LEDGER = {
    61: {'envelope': 2, 'front_matter': 1, 'chapter_heading': 10},
    1346: {'envelope': 2, 'front_matter': 2, 'publisher_note': 1, 'translator_preface': 1,
           'notes_heading': 1, 'chapter_heading': 7, 'note_marker': 36, 'note_body': 36},
    46423: {'envelope': 2, 'transcriber_note': 1, 'front_matter': 2, 'translator_preface': 1,
            'duplicate': 1, 'editor_closing': 1, 'notes_heading': 1, 'index': 1,
            'chapter_heading': 25, 'note_marker': 165, 'note_body': 169},
}

# Word brackets kept as printed, in order (owner, 2026-12-11): three inside quotations in Ch. I-II,
# then Kautsky's 27 insertions in the English Introduction ([consumption] after its marker goes).
KEPT_BRACKETS = {
    61: [], 1346: [],
    46423: ['[of the substance]', '[of commodities]', '[namely proportions of abstract value as such.]',
            '[corresponded]', '[he was regarded]', '[We must thus distinguish between]',
            '[discussion of]', '[a part]', '[consumption]', '[according to the economists]',
            '[they are accused]', '[It is]', '[result]', '[creates]', '[the one]', '[form of]',
            '[forms of]', '[in political economy]', '[relations]', '[marks still further progress]',
            '[to define it]', '[political economy]', '[society]', '[method]', '[is to be treated]',
            '[is to be found]', '[art]', '[also]', '[there had to be]', '[could Greek art originate]'],
}
# Kautsky's "(?)" marks kept as printed: 13 printed (the inventory's "14" was a miscount), one of
# them inside the stripped German block.
KEPT_QUERY_MARKS = {61: 0, 1346: 0, 46423: 12}
# Every parenthesis pair kept, by file. pg46423: Preface 2, Ch. I 2, Ch. II 20, Introduction 38 (the
# inventory's 45 outer spans, less the German block's 6, the heading's "(1)" and "(End of Manuscript.)",
# plus the "(?)" nested at 6439).
KEPT_PARENS = {61: 7, 1346: 13, 46423: 62}

# Words the edition emended, kept as printed; the stripped note named the manuscript's reading.
EMENDATIONS = {
    46423: [('in [consumption] things are embodied', 157, 'The original reads “person.”'),
            ('First, furnishes consumption with its material', 158, 'The manuscript reads “production.”'),
            ('distribution would not appear as wages', 159, 'The manuscript reads “production.”'),
            ('instinctively regard the forms of distribution', 160,
             'The German text reads “instruktiv,” which I take to be a misprint of “instinktiv.” Translator.')],
}

# Heading candidates: a line that is a roman numeral; or, after an optional "a. " to "d. ", has no
# lower-case letter and at least four capitals; or an italic lettered line. Every candidate outside
# other stripped apparatus must lie in a chapter_heading span, unless listed here as kept text.
CANDIDATE = re.compile(r'(?m)^[ \t]*([IVX]+\.|(?:[a-d]\. )?[^a-z\n]*[A-Z][^a-z\n]*|_[A-Z]\. [^\n_]+_)[ \t]*$')


def candidates(s, a, b):
    """(offset, text) of every heading candidate line starting in s[a:b]."""
    out = []
    for m in CANDIDATE.finditer(s, a, b):
        t = m[1].strip()
        if re.fullmatch(r'[IVX]+\.', t) or t.startswith('_') or sum(c.isupper() for c in t) >= 4:
            out.append((m.start(1), t))
    return out


KEPT_CAPS = {61: ['WORKING MEN OF ALL COUNTRIES, UNITE!'], 1346: [], 46423: ['C―M―C M―C―M.']}

CONTAMINATION = [
    'Project Gutenberg', 'Transcriber', 'Publisher', 'De Leon', 'D. D. L.', 'C. H. K.', 'Kerr',
    'N. I. Stone', 'Translator', 'Transl.', 'K. K.', 'Kautsky', 'Endnotes', 'FOOTNOTES',
    'AUTHORS QUOTED', 'End of Manuscript', '‖', 'edited by Friedrich Engels',
    '*** START OF', '*** END OF', 'CONTENTS', 'Contents', 'Produktion', '+4.', 'Im Original',
]

# Source defects, recorded and never edited: (file, exact literal, what it is).
PENDING_NOTES = [
    (61, '10. Free education for all children in public schools.     Abolition of',
     'list item 10 prints its three clauses with runs of five spaces; rendering flattens them to one'),
    (46423, 'become(s) redundant',
     'the "(s)" inside a quotation is printed as an editorial insertion; kept as printed'),
    (46423, 'C. COIN AND SYMBOLS OF VALUE.',
     'printed "C." where the contents list "c." (Ch. II, 2c); the locator follows the contents'),
    (46423, 'NOTES ON THE HISTORY OF THE THEORY OF COMMODITIES.',
     'the contents call this "A. Notes on the History of the Theory of Value"; locator Ch. I, §A'),
]

TOTAL_UNITS = 36


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(t):
    return ''.join(c for c in t if not c.isspace())


def flat(t):
    return ' '.join(t.split())


def render(t):
    """Paragraphs in order, each flattened to one line, separated by one blank line."""
    return '\n\n'.join(flat(p) for p in re.split(r'\n[ \t]*\n', t) if p.strip())


def strip_source(n, s):
    spec = SOURCES[n]
    start, end = envelope(s)
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger = Ledger(s)
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')

    # 1. Apparatus located by audited literal contexts.
    for category, first, last in spec['strips']:
        x = unique(s, first)
        y = unique(s, last) + len(last)
        if category == 'notes_heading' and first.startswith('column.'):
            x += len('column.[36]')  # the context runs from the last kept word; the span starts after it
        require(start <= x < y <= end, f'pg{n} {category}: reversed or outside the envelope')
        ledger.add(x, y, category)

    # 2. Units and their printed headings.
    units = []
    for code, work, title, locator, date, headings, context in spec['units']:
        x = unique(s, context if context else headings[0])
        require(x == 0 or s[x - 1] in '\n ', f'{code}: unit does not begin a line')
        p = x
        for h in headings:
            m = re.compile(r'(?:\[\d+\])?\s*').match(s, p) if p != x else None
            if m:
                p = m.end()
            require(s.startswith(h, p), f'{code}: heading mismatch {h!r}')
            require(s[p + len(h)] == '\n' or (s[p + len(h)] == '[' and re.match(r'\[\d+\]\n', s[p + len(h):])),
                    f'{code}: heading does not end its line {h!r}')
            ledger.add(p, p + len(h), 'chapter_heading')
            p += len(h)
        units.append(dict(code=code, unit_id=f'{spec["name"]}-{code}', work=work, title=title,
                          locator=locator, date=date, start=x, headings=list(headings)))
    require([u['start'] for u in units] == sorted({u['start'] for u in units}), f'pg{n} unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    def covering(x):
        return next((r['category'] for a, b, r in ledger if a <= x < b), None)

    # 3. Notes: bodies by shape after the notes heading; markers by shape everywhere else.
    notes = spec['notes']
    marker_report = {}
    if notes:
        block = unique(s, notes['block_after']) + len(notes['block_after'])
        starts = [(m.start(), int(m[1])) for m in re.finditer(notes['body'], s[block:end])]
        starts = [(block + a, lab) for a, lab in starts]
        require([lab for _, lab in starts] == list(notes['labels']), f'pg{n} note body labels')
        for i, (a, lab) in enumerate(starts):
            stop = starts[i + 1][0] if i + 1 < len(starts) else (
                unique(s, 'AUTHORS QUOTED IN ZUR KRITIK') if n == 46423 else end)
            b = a + len(s[a:stop].rstrip())
            ledger.add(a, b, 'note_body')
        found = {}
        for m in re.finditer(r'\[(\d{1,3})\]', s[start:block]):
            x = start + m.start()
            found.setdefault(int(m[1]), []).append(x)
        require(sorted(found) == list(notes['labels']) and all(len(v) == 1 for v in found.values()),
                f'pg{n} markers: each label exactly once outside the notes block')
        for lab, (x,) in sorted(found.items()):
            y = x + len(f'[{lab}]')
            cat = covering(x)
            if lab in notes['covered']:
                require(cat == notes['covered'][lab], f'pg{n} marker [{lab}] should be inside {notes["covered"][lab]}')
                marker_report[lab] = dict(unit=owner(x), stripped_with=cat, lf_line=ledger.line(x))
                continue
            require(cat is None, f'pg{n} marker [{lab}] inside {cat}')
            # Never join words: a marker between two letters or digits would glue them together.
            require(not (s[x - 1].isalnum() and s[y].isalnum()), f'pg{n} marker [{lab}] joins words')
            ledger.add(x, y, 'note_marker')
            marker_report[lab] = dict(unit=owner(x), stripped_with='note_marker', lf_line=ledger.line(x),
                                      before=s[x - 1], after=s[y])
    ledger.check_overlap()

    # 4. Independent heading detection.
    stray = []
    for x, t in candidates(s, start, end):
        if covering(x) is not None or t in KEPT_CAPS[n]:
            continue
        stray.append((ledger.line(x), t))
    require(not stray, f'pg{n} heading candidates in kept text: {stray}')
    for a, b, r in ledger:
        if r['category'] == 'chapter_heading':
            require(any(a <= x < b for x, _ in candidates(s, s.rfind('\n', 0, a) + 1, b))
                    or s[a:b].startswith('Introduction'),
                    f'pg{n} heading span not detected: {s[a:b]!r}')

    # 5. The kept text: each unit's complement of the ledger, rendered.
    def complement(a, b):
        out, cursor = [], a
        for x, y, r in ledger:
            if y <= a or x >= b:
                continue
            require(a <= x < y <= b, f'pg{n} strip crosses a unit boundary at LF {ledger.line(x)}')
            out.append(s[cursor:x])
            cursor = y
        out.append(s[cursor:b])
        return ''.join(out)

    clean, texts, unit_report = [], [], []
    for u in units:
        retained = complement(u['start'], u['end'])
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{u["unit_id"]}: rendering changed text')
        for h in u['headings']:
            require(not flat(text).startswith(flat(h)), f'{u["unit_id"]}: heading survives')
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        texts.append(text)
        unit_report.append(dict(unit_id=u['unit_id'], work=u['work'], title=u['title'], date=u['date'],
                                locator=u['locator'], headings=u['headings'],
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                word_count=len(text.split())))
    body = '\n\n'.join(texts)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(0, len(s))), f'pg{n} whole-source complement')

    # 6. Ledger counts and conservation of non-whitespace characters.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER[n], f'pg{n} ledger counts {dict(counts)}')
    chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside, kept = nc(s[start:end]), nc(body)
    stripped_inside = sum(v for k, v in chars.items() if k != 'envelope')
    require(inside - kept - stripped_inside == 0, f'pg{n} conservation inside the envelope')
    require(nc(s) - kept - sum(chars.values()) == 0, f'pg{n} conservation over the whole source')
    structural = nc(payload) - kept
    require(structural == sum(nc(c) for c in clean[::2]), f'pg{n} structural conservation')

    # 7. Contamination: listed terms, every stripped heading, every stripped span's exact text.
    bad = {'terms': contamination(body, CONTAMINATION)}
    paragraphs = {flat(p) for p in body.split('\n\n')}
    heads = [flat(s[a:b]) for a, b, r in ledger if r['category'] == 'chapter_heading']
    bad['headings_as_paragraphs'] = sorted(set(heads) & paragraphs)
    bad['headings_in_text'] = sorted(h for h in set(heads) if len(h.split()) >= 3 and h in flat(body))
    bad['stripped_spans'] = [r['category'] + ': ' + flat(s[a:b])[:60] for a, b, r in ledger
                             if r['category'] in ('front_matter', 'publisher_note', 'translator_preface',
                                                  'transcriber_note', 'note_body', 'duplicate', 'index')
                             and len(flat(s[a:b])) > 12 and flat(s[a:b]) in flat(body)]
    bad['digit_markers'] = re.findall(r'\[\d+\]', body)
    require(not any(bad.values()), f'pg{n} contamination {bad}')

    # 8. Brackets and marks in the kept text: an exact inventory.
    kept_brackets = re.findall(r'\[[^\[\]]*\]', body)
    require(kept_brackets == KEPT_BRACKETS[n], f'pg{n} kept brackets {kept_brackets}')
    require(body.count('[') == body.count(']') == len(kept_brackets), f'pg{n} bracket count')
    require(body.count('(?)') == KEPT_QUERY_MARKS[n], f'pg{n} (?) count {body.count("(?)")}')
    depth, pairs = 0, 0
    for c in body:
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            pairs += 1
            require(depth >= 0, f'pg{n} unmatched ) in kept text')
    require(depth == 0 and pairs == KEPT_PARENS[n], f'pg{n} kept parentheses {pairs}')
    require(not re.search(r'[{}*†‡]', body), f'pg{n} braces or note marks in kept text')
    require(not re.search(r'(?<![\w=])=[^\s\d=][^=\n]*?\S=(?![\w=])', body), f'pg{n} =gesperrt= markup kept')
    # Every [ ... ] in the whole source, by what covers it.
    bracket_inventory = Counter()
    stack = []
    for i, c in enumerate(s):
        if c == '[':
            stack.append(i)
        elif c == ']':
            require(stack, f'pg{n} unmatched ] at LF {ledger.line(i)}')
            x = stack.pop()
            bracket_inventory[covering(x) or 'kept'] += 1
    require(not stack, f'pg{n} unclosed [')
    require(bracket_inventory['kept'] == len(KEPT_BRACKETS[n]), f'pg{n} kept bracket total')

    emendations = []
    for literal, label, note in EMENDATIONS.get(n, []):
        require(literal in flat(body), f'pg{n} emendation context missing: {literal}')
        require(note in flat(s[start:end]), f'pg{n} emendation note [{label}] changed')
        emendations.append(dict(kept_context=literal, note=label, note_text=note))

    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f != n:
            continue
        x = unique(s, literal)
        pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), kind=kind,
                            covered_by=covering(x) or 'kept', preview=flat(s[x:x + 60])[:60]))
    pending.sort(key=lambda p: p['lf_line'])

    return payload, dict(
        source_sha256=spec['sha256'], raw_bytes=spec['bytes'], translator=spec['translator'],
        units=unit_report, stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars),
        headings=[dict(unit_id=owner(a), text=s[a:b], lf_line_range=[ledger.line(a), ledger.line(b - 1)])
                  for a, b, r in ledger if r['category'] == 'chapter_heading'],
        notes=dict(markers=len(marker_report), bodies=counts.get('note_body', 0), marker_detail=marker_report),
        kept_brackets=kept_brackets, kept_query_marks=body.count('(?)'), kept_parentheses=pairs,
        bracket_inventory=dict(bracket_inventory), emendations=emendations, pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept, inside_stripped_non_whitespace_chars=stripped_inside,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept - stripped_inside,
                          whole_source_difference=nc(s) - kept - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        contamination=dict(passed=True, matches=bad), clean_sha256=sha(payload.encode()))


def main():
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    require(manifest['figure_id'] == 'karl_marx', 'Manifest figure mismatch')
    require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] ==
            [(n, spec['sha256']) for n, spec in SOURCES.items()], 'Manifest pins differ from recipe')
    results = {}
    for n, spec in SOURCES.items():
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, spec['sha256'], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == spec['bytes'] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s,
                f'pg{n} bytes or CRLF')
        results[spec['name']] = strip_source(n, s)
    require(sum(len(r['units']) for _, r in results.values()) == TOTAL_UNITS, 'Total units')
    expected = [f'{name}: {cat}: {count} spans' for name, (_, r) in results.items()
                for cat, count in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    require([u['unit_id'] for u in manifest['chronology']['units']] ==
            [u['unit_id'] for _, r in results.values() for u in r['units']], 'Manifest chronology units')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode())
        report[name] = r
        print(f'{name}: units {len(r["units"])}; ledger {r["ledger_counts"]}; conservation difference '
              f'{r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; '
              f'kept brackets {len(r["kept_brackets"])}, (?) {r["kept_query_marks"]}, parentheses '
              f'{r["kept_parentheses"]}; PENDING {len(r["pending"])}; clean SHA-256 {r["clean_sha256"]}')
    out = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {TOTAL_UNITS}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
