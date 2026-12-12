"""Verify Locke's three pinned sources and strip only authorised apparatus, from repository root.

pg7370  Second Treatise of Government (the 1764 text): kept are Locke's Preface to the Two
        Treatises and Chapters I-XIX, through Sect. 243.
pg10615 An Essay concerning Human Understanding, vol. 1: the Epistle Dedicatory, the Epistle to
        the Reader, Books I-II.
pg10616 An Essay concerning Human Understanding, vol. 2: Books III-IV.

Every span is located by an audited literal context (`unique` within a stated region), or found
by shape and pinned by count; never by line number. Book and chapter headings are stripped and
carried in unit titles and locators; the Essay's run-in section titles and the Treatise's
`Sect. n.` markers stay in the text as printed (owner, 2026-12-12). Every note is stripped,
Locke's own included (owner's standing rule).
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

BASE = Path('corpora/john_locke')
TR, E1, E2 = 7370, 10615, 10616
SHA = {TR: '720196308ba75205761d1a763f6e42d3fb4bec8f8457a77c181f9df3bcf75eb8',
       E1: 'a12707722f72598adffbe3a211403ff9351b3c24db44d009c5debefb10cbc5e2',
       E2: '9e09d5e7cca51d722bae88caeaf8d5ec0eb353d47d7a878ea1c0d8f6c31960dd'}
BYTES = {TR: 338996, E1: 869788, E2: 737964}
NAME = {TR: 'treatise', E1: 'essay1', E2: 'essay2'}
ORDER = (E1, E2, TR)  # the Manifest's provenance order: the Essay, then the Treatise

WORK_ESSAY = 'An Essay concerning Human Understanding'
WORK_TREATISE = 'Second Treatise of Government'
WORK_TWO = 'Two Treatises of Government'
LOC_ESSAY = 'Essay concerning Human Understanding (1690)'
LOC_TREATISE = 'Second Treatise of Government (1690)'
LOC_TWO = 'Two Treatises of Government (1690)'

ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50}


def roman(r):
    v = 0
    for i, c in enumerate(r):
        x = ROMAN[c]
        v += -x if i + 1 < len(r) and ROMAN[r[i + 1]] > x else x
    return v


def to_roman(k):
    out = ''
    for v, r in ((40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while k >= v:
            out, k = out + r, k - v
    return out


# ───────────────────────── Dates (manifest chronology: first publication) ─────────────────────────
BASIS = {
    'dedication': 'Dated 24 May 1689; first published with the Essay, imprint 1690.',
    'epistle': 'First published 1690; this text adds paragraphs from later editions.',
    'essay': 'First published 1690; this text based on the second edition (1694) with later additions in brackets.',
    'essay-1694': 'First published in the second edition (1694).',
    'essay-1700': 'First published in the fourth edition (1700).',
    'treatise': 'Published anonymously, imprint 1690; this text the 1764 edition (title page 1763).',
}
ESSAY_DATE = {'jl-essay-b2-c27': ('1694', 'essay-1694'), 'jl-essay-b2-c33': ('1700', 'essay-1700')}


def unit_meta(uid):
    """(title, work, genre, date, basis key, locator) for one unit."""
    if uid == 'jl-essay-dedication':
        return ('Essay, The Epistle Dedicatory (to Thomas, Earl of Pembroke)', WORK_ESSAY, 'Philosophy of mind and knowledge', '1690', 'dedication',
                f'{LOC_ESSAY}, The Epistle Dedicatory')
    if uid == 'jl-essay-epistle':
        return ('Essay, The Epistle to the Reader', WORK_ESSAY, 'Philosophy of mind and knowledge', '1690', 'epistle',
                f'{LOC_ESSAY}, The Epistle to the Reader')
    if uid == 'jl-treatise-preface':
        return ('Two Treatises of Government, Preface', WORK_TWO, 'Political philosophy', '1690', 'treatise',
                f'{LOC_TWO}, Preface')
    m = re.fullmatch(r'jl-essay-b(\d)-c(\d\d)', uid)
    if m:
        part = f'Bk. {to_roman(int(m[1]))}, Ch. {to_roman(int(m[2]))}'
        date, basis = ESSAY_DATE.get(uid, ('1690', 'essay'))
        return f'Essay, {part}', WORK_ESSAY, 'Philosophy of mind and knowledge', date, basis, f'{LOC_ESSAY}, {part}'
    m = re.fullmatch(r'jl-treatise-c(\d\d)', uid)
    part = f'Ch. {to_roman(int(m[1]))}'
    return f'{WORK_TREATISE}, {part}', WORK_TREATISE, 'Political philosophy', '1690', 'treatise', f'{LOC_TREATISE}, {part}'


# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal): the span runs from the start literal's first character
# to the end literal's last; both are unique within the envelope (the end searched from the start).
# The end may be (literal, k): the span then ends k characters into that literal.
STRIPS = {
    TR: [
        # The Gutenberg title and by-line, then the digitiser's note (it names the 1980 Hackett
        # edition the text was recovered from, none of whose apparatus is included).
        ('title_matter', 'SECOND TREATISE OF GOVERNMENT\n\n', 'by JOHN LOCKE'),
        ('producer_note', 'Digitized by', 'The 1690 edition text is free of copyright.'),
        ('rule', '*       *       *       *       *', '*       *       *       *       *'),
        # The 1764 title page: title, author, motto, first imprint, the reprint line (1763) and the
        # long title of the Two Treatises.
        ('title_matter', 'TWO TREATISES OF GOVERNMENT\n\n\nBY IOHN LOCKE', 'AND END OF CIVIL GOVERNMENT.'),
        ('editors_note', '1764 EDITOR’S NOTE', 'now lodged in Christ College, Cambridge.'),
        ('terminal_matter', '\nFINIS.\n', ('\nFINIS.\n', 7)),
    ],
    E1: [
        ('title_matter', 'An Essay Concerning Humane Understanding\n\nIN FOUR BOOKS', '[image]'),
        ('epigraph', '_Quam bellum est velle', 'Cic. de Natur. Deor. _l_. 1.'),
        ('title_matter', 'LONDON:\n\nPrinted by Eliz. Holt', 'MDCXC'),
        ('contents', 'CONTENTS\n', ' CHAPTER XXXIII. OF THE ASSOCIATION OF IDEAS.'),
        # Posthumous (the sixth edition is of 1710): the sentence only, with the space after it;
        # the rest of its paragraph is kept.
        ('posthumous_sentence', 'In the Sixth Edition there is very little added or altered. ',
         'In the Sixth Edition there is very little added or altered. '),
        ('terminal_matter', '\nEND OF VOLUME I\n', ('\nEND OF VOLUME I\n', 16)),
    ],
    E2: [
        ('title_matter', 'AN ESSAY CONCERNING HUMAN UNDERSTANDING\n\nBY\n\nJOHN LOCKE', 'JOHN LOCKE'),
        ('edition_note', '[Based on the 2d Edition]', '[Based on the 2d Edition]'),
        ('contents', 'CONTENTS OF THE SECOND VOLUME', 'XXI.   OF THE DIVISION OF THE SCIENCES'),
        # The editor's synopsis of Book IV, in the third person ("Locke's review…").
        ('synopsis', 'SYNOPSIS OF THE FOURTH BOOK.', 'ideas and words (logica).'),
        ('terminal_matter', '\nThe End\n', ('\nThe End\n', 8)),
    ],
}
# Literal strips that open with a newline start one character in (the newline is kept).
LEADING_NEWLINE = {'terminal_matter'}

# ───────────────────────── Headings ─────────────────────────
# Found by shape and pinned by count. The Treatise: `PREFACE`, the `Book II` label, and 19
# `CHAPTER. n.` lines, each with its title paragraph. The Essay: the Epistle's heading, the work
# title before Book I, `BOOK n` lines with their titles, and `CHAPTER n.` lines with a title on
# the same line or in the next paragraph. A chapter whose only content is "[not in early
# editions]" is an empty division: no unit.
BOOK_TITLES = {'I': 'NEITHER PRINCIPLES NOR IDEAS ARE INNATE', 'II': 'OF IDEAS', 'III': 'OF WORDS',
               'IV': 'OF KNOWLEDGE AND PROBABILITY'}
CHAPTERS = {'I': 4, 'II': 33, 'III': 11, 'IV': 21}
EMPTY_CHAPTERS = {('IV', 19)}
EMPTY_SECTIONS = {('II', 8, 10), ('II', 21, 43), ('II', 21, 57)}
TREATISE_CHAPTERS = 19

# ───────────────────────── Notes (the Treatise) ─────────────────────────
# Every note body, by its first literal; each runs to its balancing ")" (two close after a blank
# line). Nine quote Hooker (Locke's own notes); the §172 note is the editor's variant reading.
NOTE_BODIES = ['(*It is no improbable opinion', '(*The public power of all society', '(*To take away all such mutual',
               '(*At the first, when some certain kind', '(**Civil law being the act', '(*At first, when some certain kind',
               '(*The lawful power of making laws', '(*Two foundations there are', '(*Human laws are measures']
VARIANT_NOTE = '(*Another copy corrected by Mr. Locke'
# (literal context, the anchor within it)
NOTE_MARKERS = [('prince of it;* he', '*'), ('ought to obey;*\n', '*'), ('state of* nature', '*'),
                ('preservation of* property', '*'), ('dependents.** No man', '**'), ('future ages* would', '*'),
                ('being a law,* the', '*'), ('subjects.* The obligations', '*'), ('authorized judges:* for', '*'),
                ('security*. And thus', '*')]
QUOTE_MARK = re.compile(r'(?m)^(?:/#|#/|/\*\[4\]|\*/)$')
HTML_TAG = re.compile(r'</?i>')
SECT = re.compile(r'(?m)^Sec(?:t)?[.,] ?(\d+)\.')
TREATISE_CHAPTER = re.compile(r'(?m)^CHAPTER\. ([IVX]+)\.$')
ESSAY_BOOK = re.compile(r'(?m)^BOOK ([IVX]+)$')
ESSAY_CHAPTER = re.compile(r'(?m)^CHAPTER ([IVXL]+)\.(?: (.+))?$')
SECTION_LINE = re.compile(r'(?m)^(\d+)\.(?=\s)')
NONSPACE = re.compile(r'\S')

# ───────────────────────── The Essay's editor's layer in Bk. IV, Ch. VII, §11 ─────────────────────────
EDITOR_FOOTNOTES = ['[Footnote: This is the order in time', '[Footnote: This is the philosophic']
BRACE = re.compile(r'\{[^{}]*\}')
EMPTY_SECTION = re.compile(r'(?m)^(\d+)\. \[(?:not in early editions|\* missing)\]$')

# ───────────────────────── PENDING: kept as printed, recorded ─────────────────────────
# The producer's gap placeholders, by shape and pinned by count per file.
PLACEHOLDER = re.compile(r'\*?\[(?:\*\s?dropped (?:word|line)|dropped line\*|\* words missing|lost line\?\?|'
                         r'words? in Greek(?:: \w+)?|Hebrew)\]')
PLACEHOLDERS = {E1: 11, E2: 13, TR: 0}
# Source defects, recorded and never edited: (file, exact literal, what it is).
PENDING_NOTES = [
    (TR, 'Sect, 10. Besides', 'malformed section marker: a comma for the full stop after "Sect"'),
    (TR, 'Sec. 219.There', 'malformed section marker: "Sec." and no space after "219."'),
    (TR, 'lure Divino', 'OCR slip for "Jure Divino"'),
    (TR, 'thisconjunction', 'OCR slip: "this conjunction" run together'),
    (TR, 'propperties', 'OCR slip for "properties"'),
    (TR, 'wellordered', 'OCR slip for "well-ordered"'),
    (E2, '16. This makes Errors lasting.', 'Bk. III, Ch. X: section 15 is missing from the sequence (14 → 16)'),
]

DEDICATION_ADDRESS = ('TO THE RIGHT HONOURABLE THOMAS, EARL OF PEMBROKE', 'AND OF SOUTH WALES.')

# ───────────────────────── Run-in titles (the Essay) ─────────────────────────
# Each section's run-in title, or bare marker ("11."), stays "as the first line of its section"
# (owner, 2026-12-12): it is joined to the section's first paragraph by a single line break, so
# title and body are one paragraph; words unchanged. A title is, by shape, a kept paragraph that
# opens with a section number and is followed in its unit by a paragraph that does not; plus the
# two unnumbered titles below. Each is at most TITLE_MAX_WORDS long, and the count is pinned per
# file. The numbered lists inside Bk. II, Ch. XXI (§59, §68) are kept as printed, not joined.
# Unnumbered: every short paragraph (at most SHORT_WORDS words, not numbered, followed by another in
# its chapter) is listed once, as a subhead or list label that heads the paragraph after it with no
# body of its own (SUBHEADS: joined as titles), or as text kept as printed (SHORT_KEPT: an
# enumeration item that is a sentence with its own content, a sentence completing or introducing
# its neighbours, a quotation, or a row of Bk. II, Ch. XVI's numeral table). An unlisted short
# paragraph, or a stale entry, stops the recipe (owner, 2026-12-12).
TITLE = re.compile(r'^\d+\.(?: |$)')
TITLE_MAX_WORDS = 45
SHORT_WORDS = 15
UNNUMBERED_TITLES = [('jl-essay-b2-c05', 'Ideas received both by seeing and touching.'),
                     ('jl-essay-b2-c06', 'Simple Ideas are the Operations of Mind about its other Ideas.')]
SUBHEADS = UNNUMBERED_TITLES + [
    ('jl-essay-b2-c03', 'Ideas of one Sense.'),
    ('jl-essay-b2-c06', 'The Idea of Perception, and Idea of Willing, we have from Reflection.'),
    ('jl-essay-b2-c29', 'First, complex ideas made up of too few simple ones.'),
    ('jl-essay-b3-c03', 'Real essences.'),
    ('jl-essay-b3-c03', 'Nominal Essences.'),
    ('jl-essay-b3-c04', 'Simple modes.'),
    ('jl-essay-b3-c09', 'I. Civil.'),
    ('jl-essay-b3-c09', 'I. Because the Ideas they stand for are so complex.'),
    ('jl-essay-b3-c10', 'I. Some words introduced without clear ideas annexed to them, even in their first original.'),
    ('jl-essay-b3-c11', 'First Remedy: To use no Word without an Idea annexed to it.'),
    ('jl-essay-b4-c03', 'First, it extends no further than we have Ideas.'),
    ('jl-essay-b4-c03', 'Morality capable of Demonstration'),
    ('jl-essay-b4-c07', '(3) Nor as helps in the discovery of yet unknown truths.'),
    ('jl-essay-b4-c17', 'First Cause to doubt this.'),
    ('jl-essay-b4-c17', 'Men can reason well who cannot make a Syllogism.'),
    ('jl-essay-b4-c17', 'First, In cases when we have no Ideas.'),
    ('jl-essay-b4-c17', 'First, through Reasonings that are Demonstrative.'),
    ('jl-essay-b4-c17', 'First, Argumentum ad verecundiam.'),
]
SHORT_KEPT = [
    ('jl-essay-b2-c03', 'FIRST, then, There are some which come into our minds BY ONE SENSE ONLY.'),
    ('jl-essay-b2-c03', 'SECONDLY, There are others that convey themselves into the mind BY MORE SENSES THAN ONE.'),
    ('jl-essay-b2-c03', 'THIRDLY, Others that are had from REFLECTION ONLY.'),
    ('jl-essay-b2-c03', 'We shall consider them apart under these several heads.'),
    ('jl-essay-b2-c06', 'PERCEPTION, or THINKING; and VOLITION, or WILLING.'),
    ('jl-essay-b2-c12', 'Of these several kinds we shall treat in their order.'),
    ('jl-essay-b2-c16', 'Nonillions. 857324'),
    ('jl-essay-b2-c16', 'Octillions. 162486'),
    ('jl-essay-b2-c16', 'Septillions. 345896'),
    ('jl-essay-b2-c16', 'Sextillions. 437918'),
    ('jl-essay-b2-c16', 'Quintrillions. 423147'),
    ('jl-essay-b2-c16', 'Quartrillions. 248106'),
    ('jl-essay-b2-c16', 'Trillions. 235421'),
    ('jl-essay-b2-c16', 'Billions. 261734'),
    ('jl-essay-b2-c16', 'Millions. 368149'),
    ('jl-essay-b2-c16', 'Units. 623137'),
    ('jl-essay-b2-c17', '‘Rusticus expectat dum defluat amnis, at ille Labitur, et labetur in omne volubilis ævum.’'),
    ('jl-essay-b2-c21', 'First, THAT WHICH IS PROPERLY GOOD OR BAD, IS NOTHING BUT BARELY PLEASURE OR PAIN.'),
    ('jl-essay-b2-c27', 'Secondly, or the same animal, without any regard to an immaterial soul.'),
    ('jl-essay-b2-c27', 'Thirdly, or the same immaterial spirit united to the same animal.'),
    ('jl-essay-b2-c29', 'The first is, that some are CLEAR and others OBSCURE; some DISTINCT and others CONFUSED.'),
    ('jl-essay-b3-c01', 'First, TO WHAT IT IS THAT NAMES, IN THE USE OF LANGUAGE, ARE IMMEDIATELY APPLIED.'),
    ('jl-essay-b3-c07', "Thirdly,'You pray; but it is not that God would bring you to the true religion.'"),
    ('jl-essay-b3-c09', 'First, One for the recording of our own thoughts.'),
    ('jl-essay-b3-c09', 'Secondly, The other for the communicating of our thoughts to others.'),
    ('jl-essay-b3-c09', 'Si non vis intelligi, debes negligi.'),
    ('jl-essay-b4-c01', 'I. IDENTITY, or DIVERSITY. II. RELATION. III. CO-EXISTENCE, or NECESSARY CONNEXION. IV. REAL EXISTENCE.'),
    ('jl-essay-b4-c03', 'First, Want of ideas. Its causes.'),
    ('jl-essay-b4-c03', 'Secondly, Want of a discoverable connexion between the ideas we have.'),
    ('jl-essay-b4-c03', 'Thirdly, Want of tracing and examining our ideas.'),
    ('jl-essay-b4-c15', 'First, The conformity of anything with our own knowledge, observation, and experience.'),
    ('jl-essay-b4-c20', 'I. WANT OF PROOFS.'),
    ('jl-essay-b4-c20', 'II. WANT OF ABILITY TO USE THEM.'),
    ('jl-essay-b4-c20', 'III. WANT OF WILL TO SEE THEM.'),
    ('jl-essay-b4-c20', 'IV. WRONG MEASURES OF PROBABILITY.'),
    ('jl-essay-b4-c20', 'II. RECEIVED HYPOTHESES.'),
    ('jl-essay-b4-c20', 'III. PREDOMINANT PASSIONS OR INCLINATIONS.'),
    ('jl-essay-b4-c20', 'IV. AUTHORITY.'),
]
LIST_ITEMS = ['1. From bodily pain.', '2. From wrong Desires arising from wrong Judgments.',
              '1. When we judge that so much evil does not really depend on them',
              '2. When we judge that, though the consequence be of that moment']
JOIN_TITLES = True
TITLES = {E1: 610, E2: 492, TR: 0}
# SHORT_KEPT's entries plus the two short list labels ("1. From bodily pain.", "2. From wrong Desires…").
SHORT_PARAGRAPHS_KEPT = {E1: 23, E2: 17, TR: 0}
# The protected short paragraphs (owner, 2026-12-12): the 20 joined subheads, the 38 kept as printed and
# the two short list labels of Bk. II, Ch. XXI, 60 in all; counted in the final clean text.
PROTECTED_SHORT = {E1: 28, E2: 32, TR: 0}

# ───────────────────────── Regions; guards G1 and G2 (Descartes's precedent) ─────────────────────────
# Every stripped kind is found a second time, as a region, by its own literal or shape, independent of
# the ledger: the literal strips by their literals; headings by their lines (a chapter's title on its
# line or in the next paragraph, a book's title by literal, the Dedication's address by literal); the
# Treatise's notes from each paragraph opening "(*" to its balancing ")"; the Essay's footnotes from
# "[Footnote:" to the balancing "]"; braces, empty divisions, quotation marks, HTML tags and note anchors
# by shape; the envelope by the kit. G1 also takes two landmarks: the posthumous sentence, and the
# Book IV synopsis to the next "CHAPTER I.".
# Leak guard (G1): no 8-word shingle of any region (lower-case, punctuation and underscores removed) may
# occur in the kept text unless it also occurs in Locke's own raw text: the units' raw ranges minus
# every region.
# Strip-site exactness (G2): every ledger span but the envelope pairs, in order and by kind, with a
# region that it overlaps; a mark's span is exactly its mark; and the raw words on each side of the
# region's own ends (never the ledger span's ends; 3 each side, other strips skipped) survive adjacent
# in the clean text.
SHINGLE = 8
LANDMARKS = {E1: [('In the Sixth Edition there is very little added or altered. ',
                   'In the Sixth Edition there is very little added or altered. ')],
             E2: [('SYNOPSIS OF THE FOURTH BOOK.', '\nCHAPTER I.\n')]}
NOTE_OPEN = re.compile(r'\n\n(\(\*)')
FOOTNOTE_OPEN = re.compile(r'\[Footnote:')
ANCHOR = re.compile(r'\*{1,2}')
HEADING_LINE = re.compile(r'(?m)^(?:PREFACE|Book II|THE EPISTLE TO THE READER|ESSAY CONCERNING HUMANE UNDERSTANDING\.)$')
HEADING_CHAPTER = re.compile(r'(?m)^CHAPTER\.? ([IVXL]+)\.(?: (.+))?$')
PARAGRAPH_END = re.compile(r'\n[ \t]*\n')
SPACE = re.compile(r'\s*')
TOKEN = re.compile(r'\S+')
NORMALISE = re.compile(r'[^\w\s]|_')
SIDE_WORDS = 3
GUARD_NOTES = {}  # per file, printed by main(); kept out of strip_report.json
POSTHUMOUS = 'In the Sixth Edition there is very little added or altered. '
SITE_SHAPES = {'note_marker': re.compile(r'\*{1,2}'), 'quote_mark': re.compile(r'/#|#/|/\*\[4\]|\*/'),
               'html_tag': re.compile(r'</?i>'), 'posthumous_sentence': re.compile(re.escape(POSTHUMOUS)),
               'empty_division': re.compile(r'(?:\d+\. |CHAPTER XIX\. )\[(?:not in early editions|\* missing)\]')}

# The join rule at strip sites (see complement in strip_source); the guard there checks it.
WORD = re.compile(r'\w')
JOIN_SPACE = True

# Numeric-paragraph guard (O59): a kept paragraph of at least 3 whitespace tokens, at least 60% of
# which contain a digit or are a currency, fraction or measure mark, is a table row or list that a
# strip missed. Any such paragraph stops the recipe unless NUMERIC_KEPT lists it: (unit id, the
# paragraph flattened, reason). Empty by default; an entry that matches nothing also stops it.
NUMERIC_MIN_TOKENS = 3
NUMERIC_SHARE = 0.6
NUMERIC_MARKS = {'£', 's.', 'd.', 'l.', '½', '¼', '¾', '⅓', '⅔', '⅛', '⅜', '⅝', '⅞',
                 'qr.', 'qrs.', 'oz.', 'dwt.', 'gr.', 'lb.', 'lbs.', 'cwt.'}
NUMERIC_KEPT = []

EXPECTED_LEDGER = {
    TR: {'envelope': 2, 'title_matter': 2, 'producer_note': 1, 'rule': 1, 'editors_note': 1, 'terminal_matter': 1,
         'heading': 21, 'note_body': 9, 'variant_note': 1, 'note_marker': 10, 'quote_mark': 14, 'html_tag': 14},
    E1: {'envelope': 2, 'title_matter': 2, 'epigraph': 1, 'contents': 1, 'posthumous_sentence': 1,
         'terminal_matter': 1, 'heading': 42, 'empty_division': 3},
    E2: {'envelope': 2, 'title_matter': 1, 'edition_note': 1, 'contents': 1, 'synopsis': 1, 'terminal_matter': 1,
         'heading': 33, 'empty_division': 1, 'editor_footnote': 2, 'editor_subhead': 4},
}
TOTAL_UNITS = {TR: 20, E1: 39, E2: 31}
# Terms that must not survive in the kept text (per file, plus every stripped heading).
CONTAMINATION = {
    TR: ['Project Gutenberg', 'Digitized', 'McPherson', 'Hackett', 'Etext', 'IOHN', 'SALUS POPULI', 'MDCC',
         'MDCLXXXVIII', 'REPRINTED', 'EDITOR', 'Christ College', 'FINIS', 'Book II', 'CHAPTER', '/#', '#/', '/*',
         '*/', '*', '<i>', '</i>', 'Another copy corrected', 'archphilosopher', 'Two foundations there are',
         'Civil law being the act'],
    E1: ['Project Gutenberg', 'IN FOUR BOOKS', '[image]', 'Quam bellum', 'Natur. Deor', 'Eliz. Holt', 'Basset',
         'MDCXC', 'CONTENTS', 'Sixth Edition', 'END OF VOLUME', 'not in early editions', '[* missing]', 'CHAPTER'],
    E2: ['Project Gutenberg', 'Based on the 2d', 'CONTENTS', 'AND SYLLOGISM', 'OF ENTHUSIASM', 'SYNOPSIS',
         "Locke's review", 'Footnote', '{', '}', 'not in early editions', 'CHAPTER',
         'UNCONCIOUSLY', 'Maxims came to be so much in vogue'],
}
# Terminal lines, checked as whole paragraphs ("The End" is a substring of Locke's "The Ends of Language").
TERMINAL_PARAGRAPHS = {'FINIS.', 'END OF VOLUME I', 'The End'}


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
    """(x, y) from the unique `first` to the end of the next unique `last`, inside s[lo:hi].
    `last` may be (literal, k): the span then ends k characters into that literal."""
    last, k = last if isinstance(last, tuple) else (last, len(last))
    x = unique(s, first, lo, hi)
    y = unique(s, last, x, hi) + k
    return x, y


def line_at(s, x):
    """The text of the line holding offset x, and that line's start offset."""
    a = s.rfind('\n', 0, x) + 1
    b = s.find('\n', x)
    return s[a:b], a


def next_paragraph(s, p, hi):
    """(x, y) of the first paragraph after offset p (blank lines skipped), its lines up to a blank line."""
    m = NONSPACE.search(s, p, hi)
    require(m is not None, 'No paragraph after heading')
    x = m.start()
    end = s.find('\n\n', x, hi)
    return x, (end if end >= 0 else hi)


def numeric_paragraph(p):
    tokens = p.split()
    hits = sum(1 for k in tokens if any(c.isdigit() for c in k) or k in NUMERIC_MARKS)
    return len(tokens) >= NUMERIC_MIN_TOKENS and hits >= NUMERIC_SHARE * len(tokens)


def paragraph_imbalance(text):
    """Every bracket or parenthesis unmatched within its own paragraph of `text`."""
    out = []
    for k, p in enumerate(text.split('\n\n')):
        for left, right in (('(', ')'), ('[', ']')):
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


def shingles(t):
    """Every run of SHINGLE words, lower-cased, punctuation and underscores removed."""
    w = NORMALISE.sub('', t.lower()).split()
    return {' '.join(w[i:i + SHINGLE]) for i in range(len(w) - SHINGLE + 1)}


def regions(n, s, start, end):
    """[(x, y, kind)]: every stripped kind found again by its literal or shape, independent of the
    ledger; kinds are the ledger's categories. Shapes inside a literal strip (the contents) are not regions."""
    literal = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for category, first, last in STRIPS[n]:
        x, y = span(s, first, last, start, end)
        literal.append((x + (category in LEADING_NEWLINE), y, category))
    shaped = []
    if n == TR:
        notes = [(m.start(1), balanced(s, m.start(1), '(', ')', end)) for m in NOTE_OPEN.finditer(s, start, end)]
        shaped += [(x, y, 'variant_note' if s.startswith(VARIANT_NOTE, x) else 'note_body') for x, y in notes]
        shaped += [(m.start(), m.end(), 'quote_mark') for m in QUOTE_MARK.finditer(s, start, end)]
        shaped += [(m.start(), m.end(), 'html_tag') for m in HTML_TAG.finditer(s, start, end)]
        taken = [(x, y) for x, y, _ in shaped]
        shaped += [(m.start(), m.end(), 'note_marker') for m in ANCHOR.finditer(s, start, end)
                   if not any(a <= m.start() < b for a, b in taken)]
    else:
        shaped += [(m.start(), m.end(), 'empty_division') for m in EMPTY_SECTION.finditer(s, start, end)]
        for m in ESSAY_BOOK.finditer(s, start, end):
            tx = SPACE.match(s, m.end()).end()
            require(s.startswith(BOOK_TITLES[m[1]], tx), f'Book {m[1]}: title (regions)')
            shaped.append((m.start(), tx + len(BOOK_TITLES[m[1]]), 'heading'))
    if n == E1:
        x, y = span(s, DEDICATION_ADDRESS[0], DEDICATION_ADDRESS[1], start, end)
        shaped.append((x, y, 'heading'))
    if n == E2:
        shaped += [(m.start(), balanced(s, m.start(), '[', ']', end), 'editor_footnote')
                   for m in FOOTNOTE_OPEN.finditer(s, start, end)]
        shaped += [(m.start(), m.end(), 'editor_subhead') for m in BRACE.finditer(s, start, end)]
    shaped += [(m.start(), m.end(), 'heading') for m in HEADING_LINE.finditer(s, start, end)]
    for m in HEADING_CHAPTER.finditer(s, start, end):
        if m[2] == '[not in early editions]':
            shaped.append((m.start(), m.end(), 'empty_division'))
        elif m[2]:
            shaped.append((m.start(), m.end(), 'heading'))
        else:
            tx = SPACE.match(s, m.end()).end()
            shaped.append((m.start(), PARAGRAPH_END.search(s, tx, end).start(), 'heading'))
    shaped = [r for r in shaped if not any(a <= r[0] < b for a, b, _ in literal)]
    return sorted(literal + shaped)


def leak_guard(n, s, units, bodies, regs):
    """G1. Raises naming the first leaked shingles; returns the regions by kind and counts."""
    cuts = sorted((x, y) for x, y, _ in regs)
    for x0, y0 in LANDMARKS.get(n, []):
        x = unique(s, x0, units[0]['start'], units[-1]['end'])
        y = unique(s, y0, x, units[-1]['end']) + (len(y0) if y0 == x0 else 0)
        regs = regs + [(x, y, 'landmark')]
        cuts.append((x, y))
    cuts.sort()
    pieces = []
    for u in units:
        cursor = u['start']
        for x, y in cuts:
            if y <= cursor or x >= u['end']:
                continue
            pieces.append(s[cursor:max(cursor, x)])
            cursor = max(cursor, y)
        pieces.append(s[cursor:u['end']])
    own = set().union(*(shingles(p) for p in pieces))
    kept = set().union(*(shingles(b) for b in bodies))
    leaks, aside, total = [], set(), 0
    for x, y, kind in regs:
        found = shingles(s[x:y])
        total += len(found)
        aside |= found & kept & own
        leaks += [(kind, s.count('\n', 0, x) + 1, k) for k in sorted(found & kept - own)]
    require(not leaks, f'pg{n}: stripped text leaks into the kept text ({len(leaks)} shingles), e.g. {leaks[:3]}')
    return dict(regions=dict(sorted(Counter(k for _, _, k in regs).items())), stripped_shingles=total,
                set_aside=len(aside))


def site_guard(n, s, ledger, regs, body):
    """G2. Each strip pairs with its region; a mark's strip is exactly its mark; the raw words on each
    side of the region's own ends survive adjacent in the clean text."""
    clean = compact(body)
    spans = [(x, y, r['category']) for x, y, r in ledger]
    kept, cursor = [], 0  # the raw text no strip covers, as (start, end)
    for x, y, _ in sorted(spans):
        if x > cursor:
            kept.append((cursor, x))
        cursor = max(cursor, y)
    kept.append((cursor, len(s)))
    counts = Counter()
    for cat in dict.fromkeys(c for _, _, c in spans if c != 'envelope'):
        mine = sorted((x, y) for x, y, c in spans if c == cat)
        own = sorted((x, y) for x, y, k in regs if k == cat)
        require(len(mine) == len(own), f'pg{n}: {cat}: {len(mine)} strips, {len(own)} regions')
        for (lx, ly), (ox, oy) in zip(mine, own):
            require(lx < oy and ox < ly, f'{cat} strip at LF {ledger.line(lx)} is not at its region (LF {ledger.line(ox)})')
            if cat in SITE_SHAPES:
                require(SITE_SHAPES[cat].fullmatch(s[lx:ly]) is not None,
                        f'{cat} strip is not exactly its mark at LF {ledger.line(lx)}: {s[lx:ly]!r}')
            # Left: the kept raw text before the region's start, with any of this strip's own span
            # between; right: likewise after the region's end. Other strips are skipped.
            left = [s[a:min(b, ox)] for a, b in kept if b <= lx and a < ox] + ([s[lx:ox]] if lx < ox else [])
            right = ([s[oy:ly]] if oy < ly else []) + [s[max(a, oy):b] for a, b in kept if a >= ly and b > oy]
            lw, rw = [], []
            for p in reversed(left):
                lw = TOKEN.findall(p) + lw
                if len(lw) >= SIDE_WORDS:
                    break
            for p in right:
                rw += TOKEN.findall(p)
                if len(rw) >= SIDE_WORDS:
                    break
            lw, rw = lw[-SIDE_WORDS:], rw[:SIDE_WORDS]
            window = compact(''.join(lw)) + compact(''.join(rw))
            require(window in clean, f'{cat} at LF {ledger.line(lx)}: the words beside it did not survive '
                    f'adjacent ({" ".join(lw)!r} | {" ".join(rw)!r})')
            counts[cat] += 1
    expected = {k: v for k, v in EXPECTED_LEDGER[n].items() if k != 'envelope'}
    require(dict(counts) == expected, f'pg{n}: strip sites checked {dict(counts)}')
    return dict(counts)


def find_units(n, s, start, end, ledger):
    """The file's units in order, each dict(unit_id, start, headings); every heading and empty
    division added to the ledger. Headings found by shape and pinned by count."""
    units = []

    def heading(x, y):
        ledger.add(x, y, 'heading')
        return s[x:y]

    def alone(literal):
        """The offset of `literal` as a whole line, unique in the envelope."""
        found = [m.start() for m in re.finditer(rf'(?m)^{re.escape(literal)}$', s[start:end])]
        require(len(found) == 1, f'pg{n}: heading line not unique ({len(found)}): {literal!r}')
        return start + found[0]

    if n == TR:
        x = alone('PREFACE')
        units.append(dict(unit_id='jl-treatise-preface', start=x, headings=[heading(x, x + len('PREFACE'))]))
        book = alone('Book II')
        opening = [heading(book, book + len('Book II'))]
        chapters = list(TREATISE_CHAPTER.finditer(s, start, end))
        require([roman(m[1]) for m in chapters] == list(range(1, TREATISE_CHAPTERS + 1)), 'Treatise chapter sequence')
        for m in chapters:
            x, y = m.start(), m.end()
            tx, ty = next_paragraph(s, y, end)
            title = s[tx:ty]
            require(title == title.upper() and not re.match(r'Sect', title), f'Treatise chapter {m[1]}: title {title[:40]!r}')
            k = roman(m[1])
            units.append(dict(unit_id=f'jl-treatise-c{k:02d}', start=book if k == 1 else x,
                              headings=(opening if k == 1 else []) + [heading(x, ty)]))
        return units

    if n == E1:
        # The Dedication's address is its heading (owner, 2026-12-12): stripped, carried in the unit title.
        x, y = span(s, DEDICATION_ADDRESS[0], DEDICATION_ADDRESS[1], start, end)
        require(s[x - 2:x] == '\n\n' and s[y:y + 2] == '\n\n', 'Dedication address is not a paragraph run')
        units.append(dict(unit_id='jl-essay-dedication', start=x, headings=[heading(x, y)]))
        x = alone('THE EPISTLE TO THE READER')
        units.append(dict(unit_id='jl-essay-epistle', start=x, headings=[heading(x, x + len('THE EPISTLE TO THE READER'))]))
        x = alone('ESSAY CONCERNING HUMANE UNDERSTANDING.')
        pending_open = [(x, heading(x, x + len('ESSAY CONCERNING HUMANE UNDERSTANDING.')))]
    else:
        pending_open = []

    # Books and chapters, in file order.
    marks = sorted([(m.start(), 'book', m) for m in ESSAY_BOOK.finditer(s, start, end)] +
                   [(m.start(), 'chapter', m) for m in ESSAY_CHAPTER.finditer(s, start, end)],
                   key=lambda v: v[0])
    book, seen = None, Counter()
    for x, kind, m in marks:
        if kind == 'book':
            book = m[1]
            title = BOOK_TITLES[book]
            tx = NONSPACE.search(s, m.end(), end).start()
            require(s.startswith(title, tx) and not s[m.end():tx].strip(), f'Book {book}: title')
            pending_open.append((x, heading(x, tx + len(title))))
            continue
        k = roman(m[1])
        rest = m[2]
        if rest == '[not in early editions]':
            require((book, k) in EMPTY_CHAPTERS, f'Unexpected empty chapter {book}.{k}')
            ledger.add(x, m.end(), 'empty_division')
            seen[book] += 1
            continue
        if rest:
            require(rest == rest.upper(), f'Chapter {book}.{k}: title {rest!r}')
            y = m.end()
        else:
            # vol. 1 prints the title on the line after the heading, vol. 2 after a blank line:
            # either way the title is the next run of non-blank lines.
            tx, y = next_paragraph(s, m.end(), end)
            require(not re.match(r'\d', s[tx:y]), f'Chapter {book}.{k}: no title paragraph')
            require(s[tx:y] == s[tx:y].upper(), f'Chapter {book}.{k}: title not upper case {s[tx:y][:40]!r}')
        seen[book] += 1
        require(k == seen[book], f'Chapter sequence {book}: {k} after {seen[book] - 1}')
        heads = [h for _, h in pending_open] + [heading(x, y)]
        units.append(dict(unit_id=f'jl-essay-b{roman(book)}-c{k:02d}', start=min([x] + [p for p, _ in pending_open]),
                          headings=heads))
        pending_open = []
    require(not pending_open, 'Heading with no chapter after it')
    for b, total in CHAPTERS.items():
        if b in seen:
            require(seen[b] == total, f'Book {b}: {seen[b]} chapters, expected {total}')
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

    # Literal strips.
    for category, first, last in STRIPS[n]:
        x, y = span(s, first, last, start, end)
        if category in LEADING_NEWLINE:
            x += 1
        ledger.add(x, y, category)

    # Units and their headings.
    units = find_units(n, s, start, end, ledger)
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: units out of order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
        title, work, genre, date, basis, locator = unit_meta(u['unit_id'])
        u.update(title=title, work=work, genre=genre, date=date, basis=basis, locator=locator)
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u for u in units if u['start'] <= x < u['end']), None)

    def section_of(x):
        """The Essay section number in force at offset x (the last 'n.' line at or before it in its unit)."""
        u = owner(x)
        found = [int(m[1]) for m in SECTION_LINE.finditer(s, u['start'], x + 1)]
        return u, (found[-1] if found else None)

    if n == TR:
        for first in NOTE_BODIES + [VARIANT_NOTE]:
            x = unique(s, first, start, end)
            require(s[x - 2:x] == '\n\n', f'Note does not open a paragraph: {first!r}')
            ledger.add(x, balanced(s, x, '(', ')', end), 'variant_note' if first == VARIANT_NOTE else 'note_body')
        for context, marker in NOTE_MARKERS:
            x = unique(s, context, start, end) + context.index(marker)
            ledger.add(x, x + len(marker), 'note_marker')
        openers = sum(len(re.match(r'\(\**', f)[0]) - 1 for f in NOTE_BODIES + [VARIANT_NOTE])
        require(s[start:end].count('*') == 5 + sum(len(mk) for _, mk in NOTE_MARKERS) + openers + 2,
                'Asterisk inventory (the asterism, the anchors, the note openers, /* and */)')
        marks = list(QUOTE_MARK.finditer(s, start, end))
        require(len(marks) == 14 and [m.group()[0] for m in marks] == ['/', '#'] * 6 + ['/', '*'],
                f'Quotation markers: {[m.group() for m in marks]}')
        for m in marks:
            ledger.add(m.start(), m.end(), 'quote_mark')
        tags = list(HTML_TAG.finditer(s, start, end))
        require(len(tags) == 14 and len(re.findall(r'<[^>\n]+>', s[start:end])) == 14, 'HTML tag inventory')
        for m in tags:
            ledger.add(m.start(), m.end(), 'html_tag')
    else:
        for m in EMPTY_SECTION.finditer(s, start, end):
            u, _ = section_of(m.start())
            b, c = re.fullmatch(r'jl-essay-b(\d)-c(\d\d)', u['unit_id']).groups()
            require((to_roman(int(b)), int(c), int(m[1])) in EMPTY_SECTIONS, f'Unexpected empty section {m.group()!r}')
            ledger.add(m.start(), m.end(), 'empty_division')
        if n == E2:
            for first in EDITOR_FOOTNOTES:
                x = unique(s, first, start, end)
                a = x
                while s[a - 1] in ' \t':
                    a -= 1
                ledger.add(a, balanced(s, x, '[', ']', end), 'editor_footnote')
            braces = list(BRACE.finditer(s, start, end))
            require(len(braces) == 4 and s[start:end].count('{') == 4 and s[start:end].count('}') == 4, 'Brace inventory')
            for m in braces:
                require(owner(m.start())['unit_id'] == 'jl-essay-b4-c07', 'Brace outside Bk. IV, Ch. VII')
                ledger.add(m.start(), m.end(), 'editor_subhead')
    ledger.check_overlap()

    # Assemble each unit's kept text from the complement of the ledger. Every strip site (one span,
    # or adjacent spans) is a seam between two kept pieces. Join rule: where a word character would
    # meet a word character across the seam, exactly one space goes in; nowhere else is anything
    # added, so no doubled space and no space before punctuation.
    # Guard (O59), separate from the rule: after assembly no seam may have word characters on both sides.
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
    clean, bodies, unit_report = [], [], []
    joins, numeric, run_in_titles, short_seen, short_kept = [], [], [], [], []
    for u in units:
        unit_joins = []
        retained = complement(u['start'], u['end'], unit_joins)
        joins.extend(dict(unit_id=u['unit_id'], locator=u['locator'], **j) for j in unit_joins)
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{u["unit_id"]}: rendering changed text')
        unit_titles = []
        if n != TR and u['unit_id'] not in ('jl-essay-dedication', 'jl-essay-epistle'):
            paras = text.split('\n\n')
            for i, q in enumerate(paras[:-1]):
                if q.startswith(tuple(LIST_ITEMS)):
                    continue
                key = (u['unit_id'], q)
                body_of_title = i > 0 and (u['unit_id'], paras[i - 1]) in SUBHEADS or (
                    i > 0 and TITLE.match(paras[i - 1]) and not paras[i - 1].startswith(tuple(LIST_ITEMS)))
                if not TITLE.match(q) and len(q.split()) <= SHORT_WORDS and not body_of_title:
                    require(key in SUBHEADS or key in SHORT_KEPT, f'{u["unit_id"]}: short paragraph not classified: {q[:60]!r}')
                    short_seen.append(key)
                if (TITLE.match(q) and not TITLE.match(paras[i + 1])) or key in SUBHEADS:
                    require(len(q.split()) <= TITLE_MAX_WORDS, f'{u["unit_id"]}: run-in title over {TITLE_MAX_WORDS} words: {q[:60]!r}')
                    unit_titles.append(q)
            if JOIN_TITLES:
                for q in unit_titles:
                    require(text.count(q + '\n\n') == 1, f'{u["unit_id"]}: title not unique: {q[:60]!r}')
                    text = text.replace(q + '\n\n', q + '\n', 1)
                # Position: each title, bare number and joined subhead opens its paragraph (a paragraph
                # break or the unit's start before it) with its body on the next line.
                for q in unit_titles:
                    require(len(re.findall(rf'(?:^|\n\n){re.escape(q)}\n(?!\n)', text)) == 1,
                            f'{u["unit_id"]}: title does not open its paragraph with its body on the next line: {q[:60]!r}')
            require(compact(text) == compact(retained), f'{u["unit_id"]}: title join changed text')
            # The classified short paragraphs kept as printed (and the short list labels of Bk. II,
            # Ch. XXI), on which chunk.py lets no chunk end.
            unit_short = [q for q in text.split('\n\n') if (u['unit_id'], q) in SHORT_KEPT or
                          (q.startswith(tuple(LIST_ITEMS)) and len(q.split()) <= SHORT_WORDS)]
        else:
            unit_short = []
        short_kept.extend(unit_short)
        run_in_titles.extend(unit_titles)
        cursor = u['start']
        for raw in (q for q in re.split(r'\n[ \t]*\n', retained) if q.strip()):
            first = raw.strip().split('\n')[0].strip()
            at = s.find(first, cursor, u['end'])
            cursor = at + len(first) if at >= 0 else cursor
            if numeric_paragraph(raw):
                numeric.append(dict(unit_id=u['unit_id'], lf_line=ledger.line(at) if at >= 0 else None,
                                    paragraph=flat(raw)))
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        bodies.append(text)
        unit_report.append(dict(unit_id=u['unit_id'], title=u['title'], work=u['work'], genre=u['genre'],
                                locator=u['locator'], date=u['date'], basis=BASIS[u['basis']],
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], run_in_titles=unit_titles, short_paragraphs_kept=unit_short,
                                word_count=len(text.split())))
    body = '\n\n'.join(bodies)
    require(len(run_in_titles) == TITLES[n], f'pg{n}: {len(run_in_titles)} run-in titles')
    require(len(short_kept) == SHORT_PARAGRAPHS_KEPT[n], f'pg{n}: {len(short_kept)} short paragraphs kept')
    unit_ids_here = {u['unit_id'] for u in units}
    listed = [k for k in SUBHEADS + SHORT_KEPT if k[0] in unit_ids_here]
    require(sorted(short_seen) == sorted(listed), f'pg{n}: stale or repeated short-paragraph entries '
            f'{sorted(set(listed) ^ set(short_seen))[:3]}')
    # Position, in the final clean text: each protected short paragraph stands as its own paragraph, a
    # paragraph break (or its unit's start) before it and its end at a line end: a subhead with its body
    # on the next line, a kept paragraph or label with a paragraph break (or its unit's end) after it.
    # Found from the settled lists, not from the record above, and counted here.
    labels = [q for q in LIST_ITEMS if len(q.split()) <= SHORT_WORDS and q.endswith('.')]
    protected, kept_final = 0, []
    for u, text in zip(units, bodies):
        uid = u['unit_id']
        for q in [q for k, q in SUBHEADS if k == uid]:
            after = r'\n(?!\n)' if JOIN_TITLES else r'(?=\n\n|$)'  # joined: body on the next line
            require(len(re.findall(rf'(?:^|\n\n){re.escape(q)}{after}', text)) == 1,
                    f'{uid}: subhead not its own paragraph opening, body on the next line: {q[:60]!r}')
            protected += 1
        for q in [q for k, q in SHORT_KEPT if k == uid] + (labels if uid == 'jl-essay-b2-c21' else []):
            require(len(re.findall(rf'(?:^|\n\n){re.escape(q)}(?=\n\n|$)', text)) == 1,
                    f'{uid}: short paragraph not its own paragraph in the clean text: {q[:60]!r}')
            protected += 1
            kept_final.append(q)
    require(protected == PROTECTED_SHORT[n], f'pg{n}: {protected} protected short paragraphs in the clean text')
    require(sorted(kept_final) == sorted(short_kept), f'pg{n}: short paragraphs recorded differ from the clean text')
    for item in LIST_ITEMS if n == E1 else []:
        require(sum(p.startswith(item) for p in body.split('\n\n')) == 1, f'List item not found once: {item!r}')
    kept_list = {(uid, para) for uid, para, _ in NUMERIC_KEPT}
    unlisted = [q for q in numeric if (q['unit_id'], q['paragraph']) not in kept_list]
    require(not unlisted, 'Numeric paragraph(s) kept: ' + '; '.join(
        f"{q['unit_id']} LF {q['lf_line']}: {q['paragraph'][:80]!r}" for q in unlisted))
    unit_ids = {u['unit_id'] for u in units}
    unused = {k for k in kept_list if k[0] in unit_ids} - {(q['unit_id'], q['paragraph']) for q in numeric}
    require(not unused, f'NUMERIC_KEPT entries that match no kept paragraph: {sorted(unused)}')
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(0, len(s))), 'Whole-source complement mismatch')

    # Ledger counts and conservation.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER[n], f'pg{n} ledger counts {dict(counts)}')
    chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside = nc(s[start:end])
    stripped = sum(v for k, v in chars.items() if k != 'envelope')
    kept_chars = nc(body)
    require(inside - kept_chars - stripped == 0, 'Conservation inside the envelope')
    require(nc(s) - kept_chars - sum(chars.values()) == 0, 'Whole-source conservation')
    structural = nc(payload) - kept_chars
    require(structural == sum(nc(c) for c in clean[::2]), 'Structural conservation')

    # Guards G1 and G2.
    regs = regions(n, s, start, end)
    GUARD_NOTES[n] = dict(leak=leak_guard(n, s, units, bodies, regs), sites=site_guard(n, s, ledger, regs, body))

    # Contamination: the fixed terms, then every stripped heading (and each of its lines) as an exact term.
    bad = contamination(body, CONTAMINATION[n])
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] == 'heading':
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in re.split(r'\n[ \t]*\n', h) if p.strip())
    flat_paragraphs = {flat(p) for p in body.split('\n\n')}
    heading_hits = sorted(t for t in heading_terms if t in flat_paragraphs or (len(t) > 25 and t in body))
    terminal_hits = sorted(TERMINAL_PARAGRAPHS & flat_paragraphs)
    require(not bad and not heading_hits and not terminal_hits, f'pg{n} contamination {bad} {heading_hits} {terminal_hits}')

    # The Treatise's section markers: 1-243 in order, the two malformed ones PENDING.
    sections = None
    if n == TR:
        nums = [int(m[1]) for m in SECT.finditer(body)]
        require(nums == list(range(1, 244)), f'Treatise section markers: {len(nums)}')
        # Each marker opens its paragraph (no single line break in the Treatise's kept text, so a line
        # start is a paragraph start) with its section's text on the same line.
        require(re.search(r'(?<!\n)\n(?!\n)', body) is None, 'Treatise: a line break inside a paragraph')
        require(all(re.match(r' ?\S', body[m.end():m.end() + 2]) for m in SECT.finditer(body)),
                'Treatise: a section marker with no text after it on its line')
        sections = dict(count=len(nums), first=nums[0], last=nums[-1])

    # PENDING: placeholders by shape (pinned), and the exact-marker source defects.
    pending = []
    places = list(PLACEHOLDER.finditer(s, start, end))
    require(len(places) == PLACEHOLDERS[n], f'pg{n}: {len(places)} placeholders')
    for m in places:
        require(covered(m.start(), m.end()) is None, f'Placeholder inside a strip: {m.group()}')
        u, sec = section_of(m.start())
        pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(m.start()), kind='producer placeholder, kept as printed',
                            marker=m.group(), unit=u['unit_id'], locator=u['locator'], section=sec))
    for f, literal, kind in PENDING_NOTES:
        if f != n:
            continue
        x = unique(s, literal, start, end)
        require(covered(x, x + len(literal)) is None, f'PENDING literal stripped: {literal!r}')
        u = owner(x)
        pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), kind=kind, marker=literal,
                            unit=u['unit_id'], locator=u['locator'], section=None))
    pending.sort(key=lambda p: p['lf_line'])

    remaining = {c: body.count(c) for c in '()[]{}'}
    imbalance = [dict(kind=kind, preview=flat(p)[:60]) for k, kind, p in paragraph_imbalance(body)]
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars),
        bracket_inventory=dict(remaining=remaining, paragraph_imbalance=imbalance),
        kept_marks=dict(underscore_spans=len(re.findall(r'_[^_]+?_', body)), double_hyphens=body.count('--')),
        treatise_sections=sections,
        space_before_punctuation=gaps,
        word_join_spaces_inserted=joins,
        numeric_paragraphs=dict(min_tokens=NUMERIC_MIN_TOKENS, share=NUMERIC_SHARE, flagged=numeric,
                                kept=[dict(unit_id=uid, paragraph=para, reason=why)
                                      for uid, para, why in NUMERIC_KEPT if uid in unit_ids]),
        pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        run_in_titles=dict(count=len(run_in_titles), joined=JOIN_TITLES),
        retained_character_sequence_passed=True,
        contamination=dict(passed=True, terms=CONTAMINATION[n], heading_terms=len(heading_terms)),
        word_count=len(body.split()), clean_sha256=sha(payload.encode('utf-8')))


def main():
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    require(manifest['figure_id'] == 'john_locke', 'Manifest figure mismatch')
    require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] == [(n, SHA[n]) for n in ORDER],
            'Manifest pins differ from recipe')
    results = {}
    for n in ORDER:
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        results[NAME[n]] = strip_source(n, s)
    expected = [f'{name}: {cat}: {k} spans' for name, (_, r) in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(u['unit_id'], u['date']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c['date']) for c in manifest['chronology']['units']] == chronology, 'Manifest chronology differs')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode('utf-8'))
        print(f'{name}: raw {r["source_sha256"][:12]}…; units {len(r["units"])}; words {r["word_count"]}; '
              f'ledger {r["ledger_counts"]}; conservation diff {r["conservation"]["difference"]}/'
              f'{r["conservation"]["whole_source_difference"]}; PENDING {len(r["pending"])}; '
              f'joins {len(r["word_join_spaces_inserted"])}; clean {r["clean_sha256"]}')
    for n in ORDER:
        g = GUARD_NOTES[n]
        print(f'pg{n} guards: G1 regions {g["leak"]["regions"]}; stripped shingles {g["leak"]["stripped_shingles"]}, '
              f'set aside as Locke\'s own {g["leak"]["set_aside"]}; G2 strip sites exact {g["sites"]}')
    (BASE / 'data/strip_report.json').write_bytes(
        (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


if __name__ == '__main__':
    main()
