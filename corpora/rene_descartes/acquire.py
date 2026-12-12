"""Verify Descartes's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/rene_descartes/acquire.py

Reads data/raw/pg{59,70091,4391}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt and
data/strip_report.json.

pg59    Discourse on the Method (Veitch): the Prefatory Note and Parts I-VI.
pg70091 Meditations (Molyneux, 1680): Meditations I-VI and Descartes's sixteen answers to Hobbes;
        the translator's matter, the booksellers' lists, the Advertisement and every objection stripped.
pg4391  Selections from the Principles (Veitch): the letter to the French translator, the dedication
        and Part I; the publisher's preface, every footnote and Parts II-IV stripped.

Every span is located by an audited literal context (`unique` within a stated region), or found by
shape and pinned by count; never by line number. Headings are stripped and carried in unit titles and
locators; the Principles' article numbers and titles are kept in the text as printed (owner).
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique  # noqa: E402

BASE = Path('corpora/rene_descartes')
DM, MED, PR = 59, 70091, 4391
SHA = {DM: '7768ba8d3895be3d6f1492733ffab983d69875cc743edd23a1840e1530d02924',
       MED: '36c12eb71ec44d29b4695ed8095b1e8267814fe433568f9b902328844a340021',
       PR: '562a81e0587f5d1ca706c116b01e9e24da5f6b2d15dbf69322df0f7816a79b1c'}
BYTES = {DM: 150603, MED: 218555, PR: 200229}
NAME = {DM: 'discourse', MED: 'meditations', PR: 'principles'}
TRANSLATOR = {DM: 'John Veitch', MED: 'William Molyneux (1680)', PR: 'John Veitch'}

W_DM = 'Discourse on the Method'
W_MED = 'Meditations on First Philosophy'
W_ANS = "Answers to Hobbes's Objections"
W_PR = 'Principles of Philosophy'
BASIS = {'discourse': 'First published in French, Leiden, 1637; tr. John Veitch.',
         'meditations': 'First published in Latin, Paris, 1641; tr. William Molyneux, London, 1680.',
         'answers': 'The third objections and replies, first published with the Meditations, 1641; tr. Molyneux, 1680.',
         'letter': 'First published with the French translation of 1647; tr. Veitch.',
         'principles': 'First published in Latin, Amsterdam, 1644; tr. Veitch.'}
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV']

# ───────────────────────── Literal units (pg59, pg4391) ─────────────────────────
# (unit id, work, title, locator, date, basis key, [the heading paragraphs that open it, as printed]).
DM_UNITS = [('rd-discourse-note', W_DM, 'Discourse on the Method, Prefatory Note',
             'Discourse on the Method (1637), Prefatory Note', '1637', 'discourse', ['PREFATORY NOTE BY THE AUTHOR'])] + [
    (f'rd-discourse-p{i}', W_DM, f'Discourse on the Method, Pt. {r}', f'Discourse on the Method (1637), Pt. {r}',
     '1637', 'discourse', [f'PART {r}']) for i, r in enumerate(ROMAN[:6], start=1)]
PR_UNITS = [
    ('rd-principles-letter', W_PR, 'Principles of Philosophy, Letter to the French Translator',
     'Principles of Philosophy, Letter to the French Translator (1647)', '1647', 'letter',
     ['LETTER OF THE AUTHOR', 'TO THE FRENCH TRANSLATOR OF THE PRINCIPLES OF PHILOSOPHY SERVING FOR\nA PREFACE.']),
    ('rd-principles-dedication', W_PR, 'Principles of Philosophy, Dedication to the Princess Elizabeth',
     'Principles of Philosophy (1644), Dedication', '1644', 'principles',
     ['TO THE MOST SERENE PRINCESS,',
      'ELIZABETH, ELDEST DAUGHTER OF FREDERICK, KING OF BOHEMIA, COUNT\nPALATINE, AND ELECTOR OF THE SACRED ROMAN EMPIRE.']),
    ('rd-principles-p1', W_PR, 'Principles of Philosophy, Pt. I', 'Principles of Philosophy (1644), Pt. I', '1644',
     'principles', ['PART I.\nOF THE PRINCIPLES OF HUMAN KNOWLEDGE.']),
]

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal): the span runs from the start literal's first character to the
# end literal's last; the start is unique in the envelope, the end unique from the start onward.
STRIPS = {
    DM: [('title_block', 'DISCOURSE ON THE METHOD \nOF RIGHTLY CONDUCTING THE REASON,', 'by René Descartes'),
         ('contents', 'Contents\n\n PREFATORY NOTE\n PART I', ' PART VI')],
    MED: [('title_page', 'SIX\n                               METAPHYSICAL', 'Church-yard, 1680.'),
          ('booksellers_list', 'Some Books sold by _John Lawrence_', 'price Bound, 1_s._'),
          # The whole preface: its account of Descartes's life, Molyneux's signature and the Dublin date.
          ('translators_preface', 'THE TRANSLATORS PREFACE.\n\nTO THE READERS.', '_Dublin Feb. 19. 1679/80._'),
          ('contents', 'The Contents.\n', '_Objections and Answers._                                        p. 155.'),
          ('errata', 'ERRATA.\n', 'l. 6. r. _have no affinity_.'),
          ('transcriber_note', 'Transcriber’s Note: These errata', '_italic_ passages is marked ~like this~.'),
          ('title_block', 'THE\n\nMetaphysical Meditations\n\nOF', '_Renatus Des-Cartes_, &c.'),
          ('advertisement', 'ADVERTISEMENT CONCERNING THE OBJECTIONS.', 'Foundations it was Built.'),
          ('objections_title', 'OBJECTIONS\n\nMade against the Foregoing', '_DES-CARTES’S_\n\nANSWERS.'),
          ('booksellers_list', '_A Catalogue of some Books sold by ~Benjamin Took~',
           'General Directions how to live accordingly. in _octavo_.')],
    PR: [('title_block', 'SELECTIONS FROM THE PRINCIPLES OF PHILOSOPHY\nOF\nRENE DESCARTES',
          'LATE PROFESSOR OF LOGIC AND RHETORIC IN THE UNIVERSITY OF GLASGOW'),
         ('publisher_preface', "From the Publisher's Preface.", 'are also reproduced in\nthe present volume.'),
         ('title_block', 'SELECTIONS FROM THE PRINCIPLES OF PHILOSOPHY\nOF DESCARTES',
          'TRANSLATED FROM THE LATIN AND COLLATED WITH THE FRENCH'),
         # Parts II-IV with all their articles (stop 1: Part I whole only), to the last word of the file.
         ('parts_ii_iv', 'PART II.\nOF THE PRINCIPLES OF MATERIAL THINGS.',
          'judgment of the more sage; and I desire no one to believe anything I\n'
          'may have said, unless he is constrained to admit it by the force and\nevidence of reason.')],
}

# ───────────────────────── Shapes, pinned by count (pg70091, pg4391) ─────────────────────────
MED_HEAD = re.compile(r'(?m)^MEDITAT\. ([IVX]+)\.$')
ANSWER_HEAD = re.compile(r'(?m)^ANSWER\.$')
# OBJECT XIV. is printed without the period after OBJECT (exception below); the shape allows it.
OBJECT_HEAD = re.compile(r'(?m)^(?:OBJECT\.? ([IVX]+)\.|The Last Objection\.)$')
FINIS = re.compile(r'(?m)^_?FINIS\._?$')
SIDENOTE = '[Sidenote:'
FOOTNOTE = '[Footnote:'
# The edition's Doubt/Solution labels: run-in, at a paragraph's start, numbered in Med. I only.
LABEL = re.compile(r'(?m)^(?:(\d)\.? )?_(Doubt|Solution)(?:\._|_\.)(?= \S)')
# Independent net: any line that opens (after digits or marks) with the word Doubt or Solution.
LABEL_NET = re.compile(r'(?m)^[^A-Za-z0-9\n]*(?:\d+[^A-Za-z0-9\n]*)?(?:Doubt|Solution)')
LABELS_PER_MEDITATION = {'I': 6, 'III': 2, 'V': 6}
ARTICLE = re.compile(r'^([IVXLC]+)\. \S')
ARTICLES_PART_I = 76

# Strip-site exactness (G2): each such strip is exactly its mark, and the words beside it survive.
LABEL_EXACT = re.compile(r'(?:\d\.? )?_(?:Doubt|Solution)(?:\._|_\.)')
SITE_SHAPES = {'run_in_label': LABEL_EXACT, 'asterisk': re.compile(r'\*'),
               'sidenote': re.compile(r'\[Sidenote:[^\[\]]*\]')}
SITES_EXPECTED = {MED: {'run_in_label': 14, 'asterisk': 12, 'sidenote': 7}}

# Leak guard (G1): every stripped kind but the headings and the marks G2 polices (labels, asterisks),
# each region found from its own landmark or shape, never from the ledger: (kind, start literal, the
# next landmark, or None for the envelope's end). Objections run from each OBJECT heading to the next
# ANSWER; FINIS lines, sidenotes and footnotes are found by shape; the envelope is the text outside it.
# No 8-word shingle of any region may occur in the kept text unless it also occurs in Descartes's own
# raw text: the units' raw ranges minus every region, so no stripped span vouches for itself.
LEAK_REGIONS = {
    DM: [('title_block', 'DISCOURSE ON THE METHOD \nOF RIGHTLY CONDUCTING THE REASON,', 'Contents\n\n PREFATORY NOTE'),
         ('contents', 'Contents\n\n PREFATORY NOTE', 'PREFATORY NOTE BY THE AUTHOR')],
    MED: [('title_page', 'SIX\n                               METAPHYSICAL', 'Some Books sold by _John Lawrence_'),
          ('booksellers_list', 'Some Books sold by _John Lawrence_', 'THE TRANSLATORS PREFACE.\n'),
          ('translators_preface', 'THE TRANSLATORS PREFACE.\n\nTO THE READERS.', 'The Contents.\n'),
          ('contents', 'The Contents.\n', 'ERRATA.\n'),
          ('errata', 'ERRATA.\n', 'Transcriber’s Note: These errata'),
          ('transcriber_note', 'Transcriber’s Note: These errata', 'THE\n\nMetaphysical Meditations\n\nOF'),
          ('title_block', 'THE\n\nMetaphysical Meditations\n\nOF', 'MEDITAT. I.\n'),
          ('advertisement', 'ADVERTISEMENT CONCERNING THE OBJECTIONS.', 'OBJECTIONS\n\nMade against the Foregoing'),
          ('objections_title', 'OBJECTIONS\n\nMade against the Foregoing', 'OBJECT. I.\n'),
          ('booksellers_list', '_A Catalogue of some Books sold by', None)],
    PR: [('title_block', 'SELECTIONS FROM THE PRINCIPLES OF PHILOSOPHY\nOF\nRENE DESCARTES', "From the Publisher's Preface."),
         ('publisher_preface', "From the Publisher's Preface.", 'SELECTIONS FROM THE PRINCIPLES OF PHILOSOPHY\nOF DESCARTES'),
         ('title_block', 'SELECTIONS FROM THE PRINCIPLES OF PHILOSOPHY\nOF DESCARTES', 'LETTER OF THE AUTHOR'),
         ('parts_ii_iv', 'PART II.\nOF THE PRINCIPLES OF MATERIAL THINGS.', None)]}
LEAK_SHAPES = {MED: [('finis', FINIS), ('objection', OBJECT_HEAD)], PR: []}
LEAK_BRACKETS = {MED: [('sidenote', SIDENOTE)], PR: [('footnote', FOOTNOTE)]}
LEAK_EXPECTED = {
    DM: {'envelope': 2, 'title_block': 1, 'contents': 1},
    MED: {'envelope': 2, 'title_page': 1, 'booksellers_list': 2, 'translators_preface': 1, 'contents': 1, 'errata': 1,
          'transcriber_note': 1, 'title_block': 1, 'advertisement': 1, 'objections_title': 1, 'finis': 3,
          'objection': 16, 'sidenote': 8},
    PR: {'envelope': 2, 'title_block': 2, 'publisher_preface': 1, 'parts_ii_iv': 1, 'footnote': 26}}
SHINGLE = 8
GUARD_NOTES = {}  # per file, printed by main(); kept out of strip_report.json

# Exceptions to the shapes above, each an exact marker located once in its file.
EXCEPTIONS = [
    (MED, 'OBJECT XIV.', 'printed without the period after OBJECT; matched by the objection shape'),
    (MED, '3. _Doubt_.', 'the label printed with its period outside the italics; matched by the label shape'),
    (PR, 'disputes [Footnote: "to\nessay to comprehend the infinite."--FRENCH.] regarding',
     "a footnote inside article XXVI's heading line; stripped as footnote, the title kept"),
    (PR, 'simple [Footnote: "first."--\nFRENCH.] notions.',
     "a footnote inside article XLVII's heading line; stripped as footnote, the title kept"),
    (PR, 'perception; [Footnote: "reasonings."--FRENCH]. but',
     "a footnote inside article LXXVI's heading line; stripped as footnote, the title kept"),
]

# Kept as printed: the rope diagram of Med. VI; the dedication's closing; brackets of the French additions.
KEPT_PARAGRAPHS = {MED: ['A⸺B⸺C⸺D'],
                   PR: ['Of your most Serene Highness, The most devoted servant,', 'DESCARTES.']}
KEPT_BRACKETS = {DM: [], MED: [], PR: [
    '[but as born with us]', '[when the question related to metaphysical certainty]', '[from their infinity]',
    '[when we used it aright]', '[so that the omnipotence of God ought not to keep us from believing it]',
    '[to designate the different modes which cause it to be so named]',
    '[but only by our reason exercised upon sensible objects]']}
KEPT_PARENS = {DM: 24, MED: 159, PR: 21}

# Source defects kept as printed (PENDING): (file, exact literal, what it is).
PENDING_NOTES = [
    (PR, 'indeterminate} and', 'a stray "}" in Part I, art. XLI, printed where a ";" or "," belongs; kept as printed'),
    (PR, '(PERCIP IENDI)', 'the Latin "PERCIPIENDI" printed split by a space (Part I, art. XXXII); kept as printed'),
    (PR, '"reasonings."--FRENCH]. but',
     'the period after the stripped footnote in art. LXXVI\'s heading is printed outside its bracket; it stays, '
     'leaving "perception; . but"'),
]

# Join rule at strip sites; the guard after assembly checks it separately.
WORD = re.compile(r'\w')
JOIN_SPACE = True

# Numeric-paragraph guard (O59): a kept paragraph of at least 3 whitespace tokens, at least 60% of which
# contain a digit or are a currency, fraction or measure mark, is a table or list that a strip missed.
# Any such paragraph stops the recipe unless NUMERIC_KEPT lists it: (unit id, paragraph flattened, reason).
NUMERIC_MIN_TOKENS = 3
NUMERIC_SHARE = 0.6
NUMERIC_MARKS = {'£', 's.', 'd.', 'l.', '½', '¼', '¾', '⅓', '⅔', '⅛', '⅜', '⅝', '⅞',
                 'qr.', 'qrs.', 'oz.', 'dwt.', 'gr.', 'lb.', 'lbs.', 'cwt.', 'p.', 'pag.', 'Pag.', 'fol.'}
NUMERIC_KEPT = []

EXPECTED_LEDGER = {
    DM: {'envelope': 2, 'title_block': 1, 'contents': 1, 'heading': 7},
    MED: {'envelope': 2, 'title_page': 1, 'booksellers_list': 2, 'translators_preface': 1, 'contents': 1,
          'errata': 1, 'transcriber_note': 1, 'title_block': 1, 'advertisement': 1, 'objections_title': 1,
          'heading': 28, 'objection': 16, 'finis': 3, 'sidenote': 7, 'asterisk': 12, 'run_in_label': 14},
    PR: {'envelope': 2, 'title_block': 2, 'publisher_preface': 1, 'parts_ii_iv': 1, 'heading': 5, 'footnote': 19},
}
TOTAL_UNITS = {DM: 7, MED: 22, PR: 3}

# Terms that must not survive in the kept text, by the category whose strip they guard (plus every
# stripped heading as an exact term).
CONTAMINATION = {
    DM: {'envelope': ['Project Gutenberg', '*** START', '*** END'],
         'title_block': ['by René Descartes', 'RIGHTLY CONDUCTING'],
         'contents': ['Contents'], 'heading': ['PREFATORY NOTE']},
    MED: {'envelope': ['Project Gutenberg', '*** START', '*** END'],
          'title_page': ['MOLYNEUX', 'RENATUS', 'Wherein it is Proved'],
          'booksellers_list': ['Books sold', 'Catalogue', 'Lawrence', 'Took', 'octavo', 'Quarto'],
          'translators_preface': ['TRANSLATORS', 'READERS', 'Molyneux', 'Dublin', 'Des-Cartes', 'Renatus'],
          'contents': ['Contents', 'Pag.'], 'errata': ['ERRATA', 'dele'], 'transcriber_note': ['Transcriber'],
          'advertisement': ['ADVERTISEMENT', 'Parcels of Objections', 'Malmesbury', 'Hobbs', 'Hobbes'],
          'objections_title': ['OBJECTIONS', 'MALMESBURY'],
          'objection': ['OBJECT', 'Last Objection', 'Against the', 'D. Cartes', 'D.Cartes'],
          'heading': ['MEDITAT', 'ANSWER.'], 'finis': ['FINIS'], 'sidenote': ['Sidenote', '['],
          'asterisk': ['*', 'Asterisk', 'Asterick'], 'run_in_label': ['_Doubt._', '_Doubt_.', '_Solution._']},
    PR: {'envelope': ['Project Gutenberg', '*** START', '*** END'],
         'title_block': ['SELECTIONS FROM', 'VEITCH', 'GLASGOW', 'COLLATED'],
         'publisher_preface': ['Publisher', 'Guttler', 'Gamier', 'title-page'],
         'footnote': ['Footnote', 'FOOTNOTE', 'FRENCH', '--French', '-- French', '-French', '--T.', 'Regius',
                      'Baillet', 'NOT VISIBLE', '***'],
         'parts_ii_iv': ['PART II', 'MATERIAL THINGS', 'VISIBLE WORLD', 'OF THE EARTH', 'CLXXXVIII', 'CCVII',
                         'authority of the church'],
         'heading': ['LETTER OF THE AUTHOR', 'MOST SERENE PRINCESS', 'HUMAN KNOWLEDGE']},
}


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
    """Paragraph order kept; each paragraph's wraps and indentation flattened to single spaces."""
    return '\n\n'.join(flat(p) for p in re.split(r'\n[ \t]*\n', t) if p.strip())


def span(s, first, last, lo, hi):
    """(x, y) from the unique `first` to the end of the next unique `last`, inside s[lo:hi]."""
    x = unique(s, first, lo, hi)
    y = unique(s, last, x, hi) + len(last)
    return x, y


def alone(s, x, y):
    """True if s[x:y] is alone on its lines: only indentation before it, a newline after it."""
    line_start = s.rfind('\n', 0, x) + 1
    return not s[line_start:x].strip() and s[y] == '\n'


def paragraph_alone(s, x, y):
    """True if s[x:y] is a paragraph of its own: a blank line (or more) on each side."""
    return re.search(r'\n[ \t]*\n[ \t]*$', s[:x]) is not None and re.match(r'[ \t]*\n[ \t]*\n', s[y:]) is not None


def heading_at(s, text, lo, hi, covered):
    """The offset of heading paragraph `text`: its only occurrence in s[lo:hi] that is alone on its
    lines and outside apparatus already in the ledger (a contents list repeats headings)."""
    found, p = [], s.find(text, lo, hi)
    while p >= 0:
        if alone(s, p, p + len(text)) and not covered(p, p + len(text)):
            found.append(p)
        p = s.find(text, p + 1, hi)
    require(len(found) == 1, f'Heading not unique outside apparatus ({len(found)}): {text[:40]!r}')
    return found[0]


def next_paragraph(s, p, hi):
    """(x, y) of the paragraph that begins at the first non-space after p (it ends before a blank line)."""
    x = p + len(s[p:hi]) - len(s[p:hi].lstrip())
    m = re.compile(r'\n[ \t]*\n').search(s, x, hi)
    return x, (m.start() if m else hi)


def numeric_paragraph(p):
    tokens = p.split()
    hits = sum(1 for k in tokens if any(c.isdigit() for c in k) or k in NUMERIC_MARKS)
    return len(tokens) >= NUMERIC_MIN_TOKENS and hits >= NUMERIC_SHARE * len(tokens)


def paragraph_imbalance(text):
    """Every bracket, brace or parenthesis unmatched within its own paragraph of `text`."""
    out = []
    for k, p in enumerate(text.split('\n\n')):
        for left, right in (('(', ')'), ('[', ']'), ('{', '}')):
            depth = 0
            for i, c in enumerate(p):
                if c == left:
                    depth += 1
                elif c == right:
                    if depth:
                        depth -= 1
                    else:
                        out.append((k, f'unmatched {right}', p[max(0, i - 30):i + 30]))
            if depth:
                out.append((k, f'{depth} unmatched {left}', p[:60]))
    return out


def words_normalised(t):
    """Shingle tokens as VERIFY's parser makes them: lower case, letters and digits only, so italic
    underscores, punctuation and re-wrapping cannot hide a leak."""
    return [w for w in (re.sub(r'[^0-9a-z]', '', x.lower()) for x in t.split()) if w]


def shingles(t):
    """Every run of SHINGLE normalised words."""
    w = words_normalised(t)
    return {' '.join(w[i:i + SHINGLE]) for i in range(len(w) - SHINGLE + 1)}


def leak_regions(n, s, start, end):
    """G1's regions, each from its own landmark or shape, never from the ledger: [(kind, x, y)]."""
    regions = [('envelope', 0, start), ('envelope', end, len(s))]
    for kind, first, nxt in LEAK_REGIONS.get(n, []):
        x = unique(s, first, start, end)
        regions.append((kind, x, unique(s, nxt, x, end) if nxt else end))
    for kind, shape in LEAK_SHAPES.get(n, []):
        for m in shape.finditer(s, start, end):
            y = ANSWER_HEAD.search(s, m.end(), end).start() if kind == 'objection' else m.end()
            regions.append((kind, m.start(), y))
    for kind, mark in LEAK_BRACKETS.get(n, []):
        p = s.find(mark, start, end)
        while p >= 0:
            y = balanced(s, p, '[', ']', end)
            regions.append((kind, p, y))
            p = s.find(mark, y, end)
    found = Counter(k for k, _, _ in regions)
    require(dict(found) == LEAK_EXPECTED[n], f'pg{n}: leak regions {dict(found)}')
    return sorted(regions, key=lambda r: (r[1], -r[2]))


def leak_guard(n, s, start, end, units, bodies, line):
    """G1. Raises naming the first leaked shingles; returns the region counts by kind and the set-aside count."""
    regions = leak_regions(n, s, start, end)
    own = set()  # Descartes's own raw kept text: each unit's raw range minus the union of every region
    for u in units:
        cursor = u['start']
        for _, x, y in regions:
            if x < u['end'] and y > cursor:
                own |= shingles(s[cursor:max(cursor, x)])
                cursor = max(cursor, min(y, u['end']))
        own |= shingles(s[cursor:u['end']])
    kept = set().union(*(shingles(b) for b in bodies))
    leaks, aside, total = [], set(), 0
    for kind, x, y in regions:
        found = shingles(s[x:y])
        total += len(found)
        aside |= found & kept & own
        leaks += [(kind, line(x), k) for k in sorted(found & kept - own)]
    require(not leaks, f'pg{n}: text not Descartes\'s leaks into the kept text ({len(leaks)} shingles), '
            f'e.g. {leaks[:3]}')
    return dict(regions=dict(Counter(k for k, _, _ in regions)), shingles=total, set_aside=len(aside))


def raw_neighbours(s, x, y, start, end):
    """The raw words beside a strip at s[x:y], within its paragraph (sidenote paragraphs skipped):
    (words before, words after, whether it opens its paragraph)."""
    blank = re.compile(r'\n[ \t]*\n')
    a = max([m.end() for m in blank.finditer(s, start, x)] or [start])
    before = s[a:x].split()
    p = a
    while not before:  # the strip opens its paragraph: the previous kept paragraph's tail
        q = max([m.end() for m in blank.finditer(s, start, p - 1)] or [start])
        para = s[q:p].strip()
        before = [] if para.startswith(SIDENOTE) else para.split()
        p = q
        if q == start:
            break
    opens = not s[a:x].strip()
    after, q = s[y:end].split('\n\n', 1)[0].split(), y
    while not after or after[0].startswith(SIDENOTE):
        m = blank.search(s, q, end)
        q = m.end()
        nxt = blank.search(s, q, end)
        para = s[q:nxt.start() if nxt else end].strip()
        after = [] if para.startswith(SIDENOTE) else para.split()
    return before, after, opens


def site_guard(n, s, start, end, ledger, units, bodies, owner):
    """G2. Each label, asterisk and sidenote strip is exactly its mark, and the words beside it survive."""
    texts = {u['unit_id']: b for u, b in zip(units, bodies)}
    counts = Counter()
    for x, y, r in ledger:
        cat = r['category']
        if cat not in SITE_SHAPES:
            continue
        counts[cat] += 1
        t = s[x:y]
        require(SITE_SHAPES[cat].fullmatch(t) is not None, f'{cat} strip is not exactly its mark at LF {ledger.line(x)}: {t!r}')
        kept = texts[owner(x)]
        paras = kept.split('\n\n')
        # The mark's own end, found from its start and independent of the ledger span: an over-reaching
        # strip cannot move the words it is checked against.
        if cat == 'run_in_label':
            m = LABEL_EXACT.match(s, x)
            require(m is not None, f'run_in_label at LF {ledger.line(x)}: no label at its start')
            mark_end = m.end()
        elif cat == 'asterisk':
            mark_end = x + 1
        else:
            mark_end = balanced(s, x, '[', ']', end)
        before, after, opens = raw_neighbours(s, x, mark_end, start, end)
        if cat == 'run_in_label':
            # The raw word after the label must open the kept paragraph that follows.
            first = s[m.end():end].split()[0]
            rest = ' '.join(s[m.end():end].split()[1:7])
            hits = [p for p in paras if ' '.join(p.split()[1:7]) == rest]
            require(opens and len(hits) == 1 and hits[0].split()[0] == first,
                    f'run_in_label at LF {ledger.line(x)}: the kept paragraph does not open with {first!r}')
        elif cat == 'asterisk' and not opens:
            pair = f'{before[-1]} {after[0]}'
            require(pair in ' '.join(kept.split()), f'asterisk at LF {ledger.line(x)}: {pair!r} not kept')
        else:
            seam = f'{" ".join(before[-2:])}\n\n{" ".join(after[:2])}'
            require(seam in kept, f'{cat} at LF {ledger.line(x)}: the words beside it did not survive ({seam!r})')
    require(dict(counts) == SITES_EXPECTED.get(n, {}), f'pg{n}: strip sites checked {dict(counts)}')
    return dict(counts)


def meditations_units(s, start, end, ledger, covered):
    """Units, headings and the shape-found apparatus of pg70091."""
    units = []
    meds = list(MED_HEAD.finditer(s, start, end))
    require([m[1] for m in meds] == ROMAN[:6], f'Meditation headings {[m[1] for m in meds]}')
    for m in meds:
        require(not covered(m.start(), m.end()), f'Med. {m[1]}: heading inside apparatus')
        ledger.add(m.start(), m.end(), 'heading')
        x, y = next_paragraph(s, m.end(), end)
        sub = s[x:y]
        require(sub.startswith('_') and sub.endswith('_') and '\n\n' not in sub, f'Med. {m[1]}: subtitle {sub[:40]!r}')
        ledger.add(x, y, 'heading')
        units.append(dict(unit_id=f'rd-meditations-m{ROMAN.index(m[1]) + 1}', work=W_MED, title=f'Meditations, Med. {m[1]}',
                          locator=f'Meditations (1641), Med. {m[1]}', date='1641', basis='meditations',
                          start=m.start(), headings=[m[0], sub]))

    # Objections (stripped whole) and answers (kept), strictly alternating after the Meditations.
    objs = list(OBJECT_HEAD.finditer(s, start, end))
    answers = list(ANSWER_HEAD.finditer(s, start, end))
    require([m[1] for m in objs] == ROMAN + [None], f'Objection headings {[m[1] for m in objs]}')
    require(len(answers) == 16, f'ANSWER. headings {len(answers)}')
    events = sorted([(m.start(), 'O', m) for m in objs] + [(m.start(), 'A', m) for m in answers], key=lambda e: e[0])
    require([k for _, k, _ in events] == ['O', 'A'] * 16 and events[0][0] > meds[-1].start(), 'Objection/answer order')
    finis = list(FINIS.finditer(s, start, end))
    require(len(finis) == 3, f'FINIS lines {len(finis)}')
    for i in range(16):
        o, a = events[2 * i][2], events[2 * i + 1][2]
        body = s[o.start():a.start()]
        ledger.add(o.start(), o.start() + len(body.rstrip()), 'objection')
        ledger.add(a.start(), a.end(), 'heading')
        title = f'Answer to Obj. {o[1]}' if o[1] else 'Answer to the Last Objection'
        uid = f'rd-answers-o{ROMAN.index(o[1]) + 1:02d}' if o[1] else 'rd-answers-last'
        units.append(dict(unit_id=uid, work=W_ANS, title=f"Answers to Hobbes's Objections, {title}",
                          locator=f"Answers to Hobbes's Objections (1641), {title}", date='1641', basis='answers',
                          start=a.start(), headings=[a[0]]))
    # FINIS: after Med. VI (before the Advertisement), after the last answer, after the catalogue.
    require(finis[0].start() < objs[0].start() and finis[1].start() > answers[-1].start(), 'FINIS placement')
    for m in finis:
        ledger.add(m.start(), m.end(), 'finis')
    return units


def strip_source(n, s):
    start, end = envelope(s)
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger = Ledger(s)
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')

    def covered(x, y=None):
        y = x + 1 if y is None else y
        return next((r['category'] for a, b, r in ledger if a < y and x < b), None)

    # 1. Literal strips.
    for category, first, last in STRIPS[n]:
        x, y = span(s, first, last, start, end)
        ledger.add(x, y, category)
    if n == PR:
        tail = [y for x, y, r in ledger if r['category'] == 'parts_ii_iv'][0]
        require(not s[tail:end].strip(), 'Kept text after Parts II-IV')

    # 2. Units and their headings.
    if n == MED:
        units = meditations_units(s, start, end, ledger, covered)
    else:
        units, lo = [], start
        for uid, work, title, locator, date, basis, heads in (DM_UNITS if n == DM else PR_UNITS):
            offsets = []
            for h in heads:
                x = heading_at(s, h, lo, end, covered)
                ledger.add(x, x + len(h), 'heading')
                offsets.append(x)
                lo = x + len(h)
            require(offsets == sorted(offsets), f'{uid}: headings out of order')
            units.append(dict(unit_id=uid, work=work, title=title, locator=locator, date=date, basis=basis,
                              start=offsets[0], headings=list(heads)))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. Shape-found apparatus inside the units.
    shape_report = {}
    if n == MED:
        # Sidenotes: each a paragraph of its own; the one inside Objection II goes with it.
        notes = Counter()
        p = s.find(SIDENOTE, start, end)
        while p >= 0:
            y = balanced(s, p, '[', ']', end)
            cat = covered(p, y)
            if cat:
                require(cat == 'objection', f'Sidenote inside {cat}')
            else:
                require(paragraph_alone(s, p, y), f'Sidenote not a paragraph at LF {ledger.line(p)}')
                ledger.add(p, y, 'sidenote')
            notes[cat or 'sidenote'] += 1
            p = s.find(SIDENOTE, y, end)
        require(notes == {'sidenote': 7, 'objection': 1}, f'Sidenotes {dict(notes)}')
        # Asterisk markers: every '*' in the envelope; those in a sidenote or an objection go with it.
        stars = Counter()
        for m in re.finditer(r'\*', s[start:end]):
            x = start + m.start()
            cat = covered(x)
            if cat is None:
                ledger.add(x, x + 1, 'asterisk')
            stars[cat or 'asterisk'] += 1
        require(stars == {'asterisk': 12, 'sidenote': 1, 'objection': 16}, f'Asterisks {dict(stars)}')
        # The edition's Doubt/Solution labels: the label only; the sentence it opens is kept.
        labels = list(LABEL.finditer(s, start, end))
        net = [m.start() for m in LABEL_NET.finditer(s, start, end) if not covered(m.start())]
        require(net == [m.start() for m in labels], f'Doubt/Solution candidates that are not run-in labels: '
                f'{[ledger.line(x) for x in sorted(set(net) ^ {m.start() for m in labels})]}')
        per_med = Counter()
        for m in labels:
            uid = owner(m.start())
            med = next(u for u in units if u['unit_id'] == uid)['title'].rsplit(' ', 1)[1]
            require(covered(m.start(), m.end()) is None and uid.startswith('rd-meditations-'), f'Label in {uid}')
            require((m[1] is not None) == (med == 'I'), f'Label numbering in Med. {med}')
            per_med[med] += 1
            ledger.add(m.start(), m.end(), 'run_in_label')
        require(dict(per_med) == LABELS_PER_MEDITATION, f'Labels per Meditation {dict(per_med)}')
        kinds = [m[2] for m in labels]
        require(kinds == ['Doubt', 'Solution'] * 7, f'Label sequence {kinds}')
        require([m[1] for m in labels if m[1]] == ['1', '1', '2', '2', '3', '3'], 'Med. I label numbers')
        shape_report = dict(sidenotes=dict(notes), asterisks=dict(stars), run_in_labels_per_meditation=dict(per_med),
                            run_in_labels=[dict(lf_line=ledger.line(m.start()), label=m[0], unit=owner(m.start()))
                                           for m in labels])
    if n == PR:
        notes, where, in_headings = Counter(), Counter(), []
        p = s.find(FOOTNOTE, start, end)
        while p >= 0:
            y = balanced(s, p, '[', ']', end)
            cat = covered(p, y)
            if cat:
                require(cat == 'parts_ii_iv', f'Footnote inside {cat}')
            else:
                ledger.add(p, y, 'footnote')
                where[owner(p)] += 1
                para = s[s.rfind('\n\n', 0, p) + 2:p].strip()
                if ARTICLE.match(para):
                    in_headings.append(para.split('.')[0])
            notes[cat or 'footnote'] += 1
            p = s.find(FOOTNOTE, y, end)
        require(notes == {'footnote': 19, 'parts_ii_iv': 7}, f'Footnotes {dict(notes)}')
        require(dict(where) == {'rd-principles-letter': 1, 'rd-principles-p1': 18}, f'Footnotes by unit {dict(where)}')
        require(in_headings == ['XXVI', 'XLVII', 'LXXVI'], f'Footnotes inside article headings {in_headings}')
        shape_report = dict(footnotes=dict(notes), footnotes_by_unit=dict(where), footnotes_in_article_headings=in_headings,
                            placeholder_in_parts_ii_iv=s.count('*** FOOTNOTE NOT VISIBLE', start, end))
        require(shape_report['placeholder_in_parts_ii_iv'] == 1 and
                covered(unique(s, '*** FOOTNOTE NOT VISIBLE', start, end)) == 'parts_ii_iv', 'Footnote placeholder')
    ledger.check_overlap()

    exceptions = []
    for f, literal, why in EXCEPTIONS:
        if f == n:
            x = unique(s, literal, start, end)
            exceptions.append(dict(marker=literal, lf_line=ledger.line(x), unit=owner(x), what=why))

    # 4. Each unit's kept text, the complement of the ledger. Join rule: where a word character would
    # meet a word character across a strip site, exactly one space goes in; nowhere else is anything
    # added. Guard, separate from the rule: after assembly no seam has word characters on both sides.
    def complement(a, b, joins=None):
        pieces, cursor = [], a
        for x, y, r in ledger:
            if x >= b or y <= a:
                continue
            require(a <= x < y <= b, f'Strip crosses a unit boundary at LF {ledger.line(x)}')
            pieces += [(s[cursor:x], cursor), r['category']]
            cursor = y
        pieces.append((s[cursor:b], cursor))
        out, seams, site = '', [], []
        for piece in pieces:
            if isinstance(piece, str):
                site.append(piece)
                continue
            text, at = piece
            if not text:
                continue
            if out and site:
                if JOIN_SPACE and WORD.match(out[-1]) and WORD.match(text[0]):
                    if joins is not None:
                        joins.append(dict(lf_line=ledger.line(at), categories=site,
                                          context=flat(out[-30:]) + ' ' + flat(text[:30])))
                    out += ' '
                seams.append((len(out), at))
            out += text
            site = []
        for p, at in seams:
            require(not (WORD.match(out[p - 1]) and WORD.match(out[p])),
                    f'Word join at strip site LF {ledger.line(at)}: {flat(out[p - 30:p + 30])!r}')
        return out

    require(not complement(start, units[0]['start']).strip(), f'pg{n}: kept text before the first unit')
    clean, bodies, unit_report, joins, numeric = [], [], [], [], []
    for u in units:
        unit_joins = []
        retained = complement(u['start'], u['end'], unit_joins)
        joins.extend(dict(unit_id=u['unit_id'], **j) for j in unit_joins)
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{u["unit_id"]}: rendering changed text')
        for h in u['headings']:
            require(not flat(text).startswith(flat(h)), f'{u["unit_id"]}: heading survives')
        cursor = u['start']
        for raw in (q for q in re.split(r'\n[ \t]*\n', retained) if q.strip()):
            first = raw.strip().split('\n')[0].strip()
            at = s.find(first, cursor, u['end'])
            cursor = at + len(first) if at >= 0 else cursor
            if numeric_paragraph(raw):
                numeric.append(dict(unit_id=u['unit_id'], lf_line=ledger.line(at) if at >= 0 else None,
                                    paragraph=flat(raw)))
        articles = None
        if u['unit_id'] == 'rd-principles-p1':
            # Article numbers and titles kept as printed (owner, 2026-12-12), each the first line of its
            # article: the heading paragraph is joined to the article's first paragraph by one line break,
            # so no paragraph boundary falls between an article's title and its text.
            paras = text.split('\n\n')
            heads = [ARTICLE.match(p) for p in paras]
            nums = [m[1] for m in heads if m]
            require(heads[0] is not None and nums == [to_roman(i) for i in range(1, ARTICLES_PART_I + 1)],
                    f'Part I articles {nums[:3]}… ({len(nums)})')
            require(all(heads[i] and not heads[i + 1] for i in range(len(paras) - 1) if heads[i]) and not heads[-1],
                    'An article heading not followed by its text')
            joined, i = [], 0
            while i < len(paras):
                joined.append(paras[i] + '\n' + paras[i + 1] if heads[i] else paras[i])
                i += 2 if heads[i] else 1
            require(compact(''.join(joined)) == compact(text), 'Article join changed text')
            text = '\n\n'.join(joined)
            articles = len(nums)
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        bodies.append(text)
        unit_report.append(dict(unit_id=u['unit_id'], work=u['work'], title=u['title'], locator=u['locator'],
                                date=u['date'], basis=BASIS[u['basis']],
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()),
                                **({'articles_kept': articles} if articles else {})))
    body = '\n\n'.join(bodies)
    kept_list = {(uid, para) for uid, para, _ in NUMERIC_KEPT}
    unlisted = [q for q in numeric if (q['unit_id'], q['paragraph']) not in kept_list]
    require(not unlisted, 'Numeric paragraph(s) kept: ' + '; '.join(
        f"{q['unit_id']} LF {q['lf_line']}: {q['paragraph'][:80]!r}" for q in unlisted))
    unused = {(uid, para) for uid, para in kept_list if uid in {u['unit_id'] for u in units}} - \
        {(q['unit_id'], q['paragraph']) for q in numeric}
    require(not unused, f'NUMERIC_KEPT entries that match no kept paragraph: {sorted(unused)}')
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(0, len(s))), 'Whole-source complement mismatch')
    GUARD_NOTES[n] = dict(leak=leak_guard(n, s, start, end, units, bodies, ledger.line),
                          sites=site_guard(n, s, start, end, ledger, units, bodies, owner))

    # 5. Ledger counts and conservation.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER[n], f'pg{n} ledger counts {dict(counts)}')
    chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside, kept_chars = nc(s[start:end]), nc(body)
    stripped = sum(v for k, v in chars.items() if k != 'envelope')
    require(inside - kept_chars - stripped == 0, 'Conservation inside the envelope')
    require(nc(s) - kept_chars - sum(chars.values()) == 0, 'Whole-source conservation')
    structural = nc(payload) - kept_chars
    require(structural == sum(nc(c) for c in clean[::2]), 'Structural conservation')

    # 6. Contamination: per-category terms, then every stripped heading (and each of its lines) as an exact term.
    terms = CONTAMINATION[n]
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] == 'heading':
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraphs = {flat(p) for p in body.split('\n\n')}
    heading_hits = sorted(t for t in heading_terms if t in paragraphs or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS.get(n, []):
        require(p in paragraphs, f'pg{n}: kept paragraph missing {p!r}')

    # 7. Brackets kept: an exact inventory.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS[n] and body.count('[') == body.count(']') == len(kept_brackets),
            f'pg{n} kept brackets {kept_brackets}')
    depth, pairs = 0, 0
    for c in body:
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            pairs += 1
            require(depth >= 0, f'pg{n} unmatched ) in kept text')
    require(depth == 0 and pairs == KEPT_PARENS[n], f'pg{n} kept parentheses {pairs}')
    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f == n:
            x = unique(s, literal, start, end)
            pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), unit=owner(x), kind=kind,
                                covered_by=covered(x) or 'kept', preview=flat(s[x:x + 60])[:60]))
    for k, kind, p in paragraph_imbalance(body):
        if not (n == PR and '}' in kind):
            pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, kind=kind, covered_by='kept',
                                preview=flat(p)[:60]))
    italics = dict(underscores=body.count('_'), tildes=body.count('~'))
    if italics['underscores'] or italics['tildes']:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics["underscores"]} '
                                 f'underscores, {italics["tildes"]} tildes'))
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], translator=TRANSLATOR[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars), shapes=shape_report, exceptions=exceptions,
        kept_brackets=kept_brackets, kept_parentheses=pairs,
        space_before_punctuation=gaps, word_join_spaces_inserted=joins,
        numeric_paragraphs=dict(min_tokens=NUMERIC_MIN_TOKENS, share=NUMERIC_SHARE, flagged=numeric,
                                kept=[dict(unit_id=uid, paragraph=para, reason=why) for uid, para, why in NUMERIC_KEPT
                                      if uid in {u['unit_id'] for u in units}]),
        pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        contamination=dict(passed=True, terms=terms, heading_terms=len(heading_terms)),
        word_count=len(body.split()), clean_sha256=sha(payload.encode('utf-8')))


def to_roman(i):
    out = ''
    for v, r in ((100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while i >= v:
            out += r
            i -= v
    return out


def main():
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    require(manifest['figure_id'] == 'rene_descartes', 'Manifest figure mismatch')
    require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] == list(SHA.items()),
            'Manifest pins differ from recipe')
    results = {}
    for n in (DM, MED, PR):
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        results[NAME[n]] = strip_source(n, s)
    require(sum(len(r['units']) for _, r in results.values()) == 32, 'Total units')
    expected = [f'{name}: {cat}: {k} spans' for name, (_, r) in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(u['unit_id'], u['date'], u['basis']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c['date'], c['basis']) for c in manifest['chronology']['units']] == chronology,
            'Manifest chronology differs')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode('utf-8'))
        print(f'{name}: units {len(r["units"])}; words {r["word_count"]}; ledger {r["ledger_counts"]}; conservation '
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; kept brackets '
              f'{len(r["kept_brackets"])}, parentheses {r["kept_parentheses"]}; PENDING {len(r["pending"])}; '
              f'clean {r["clean_sha256"]}')
    for n, g in GUARD_NOTES.items():
        print(f'pg{n} guards: leak regions by kind {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside as '
              f'Descartes\'s own {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units 32; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
