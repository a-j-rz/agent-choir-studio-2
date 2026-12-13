"""Verify Machiavelli's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/niccolo_machiavelli/acquire.py

Reads data/raw/pg{1232,10827,2464,15772}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt and
data/strip_report.json.

pg1232  The Prince with its dedication, the Description of the Methods adopted by the Duke Valentino, and the
        Life of Castruccio Castracani (W. K. Marriott); his title block, contents, biographical note,
        introduction, every note, and Dacre's English verse of the closing Petrarch stripped.
pg10827 Discourses on the First Decade of Titus Livius, with the dedication and the prefaces to Books I and II
        (Ninian Hill Thomson); the title block, his dedication to Villari, the contents, every note and
        "THE END." stripped.
pg2464  History of Florence and of the Affairs of Italy, Books I-VIII (anonymous, 1901); the title block, the
        preparer's note, Rennert's introduction, every chapter's summary line and the one body note stripped.
pg15772 The Art of War (Peter Whitehorne, 1560): the proheme, Books I-VII and Machiavelli's "To the Readers";
        Cust's volume apparatus, Whitehorne's title page, dedication, table and colophon, every sidenote, every
        folio reference, the key to the symbols, the five figures and Dacres's Prince stripped.

Every note is stripped, marker and body (rule 2). Every span is located by an audited literal context (`unique`
within the envelope), or found by shape and pinned by count; never by line number. Headings are stripped and
carried in unit titles and locators (rule 3). The kit's guards run on every file.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import (Ledger, balanced, complement, contamination, join_guard, leak_guard, nc,  # noqa: E402
                              numeric_guard, site_exact, unique)

BASE = Path('corpora/niccolo_machiavelli')
P, D, H, A = 1232, 10827, 2464, 15772
ORDER = (P, D, H, A)
SHA = {P: '33496a305f7a4b933784fb5aec95f920fbc3d4687794817e4cc444aa6578d2e4',
       D: '493418264546852a8e6eca715062769eb003020b2c24dad75baf949f869e901f',
       H: '9bab21d44264c668e44a9c51abfd4ab6e15a4544fe361f32672a821bc5c1fe5f',
       A: 'b4b62b0f12f533d650bed821356581a4b50d7fe2464538606c50345e0d0b87ba'}
BYTES = {P: 308019, D: 834413, H: 974527, A: 779614}
NAME = {P: 'prince', D: 'discourses', H: 'history_of_florence', A: 'art_of_war'}
TRANSLATOR = {P: 'W. K. Marriott', D: 'Ninian Hill Thomson', H: 'anonymous (Universal Classics Library, 1901)',
              A: 'Peter Whitehorne (1560)'}

W_PRINCE = 'The Prince'
W_VALENTINO = ('Description of the Methods Adopted by the Duke Valentino when Murdering Vitellozzo Vitelli, '
               'Oliverotto da Fermo, the Signor Pagolo, and the Duke di Gravina Orsini')
W_CASTRUCCIO = 'The Life of Castruccio Castracani of Lucca'
W_DISC = 'Discourses on the First Decade of Titus Livius'
W_HIST = 'History of Florence and of the Affairs of Italy'
W_AOW = 'The Art of War'
BASIS = {
    'prince': 'Written 1513, unpublished in his life (first printed 1532); dated as written (O58); tr. W. K. Marriott.',
    'valentino': 'Written 1503, unpublished in his life; dated as written (O58); tr. W. K. Marriott.',
    'castruccio': 'Written 1520, unpublished in his life; dated as written (O58); tr. W. K. Marriott.',
    'discourses': 'Written c. 1513-17, unpublished in his life (first printed 1531); dated 1517 as written (O58); '
                  'tr. Ninian Hill Thomson (1883).',
    'history': 'Presented to Pope Clement VII in 1525, unpublished in his life (first printed 1532); dated as '
               'presented (O58); tr. anonymous (Universal Classics Library, 1901).',
    'aow': 'First printed in his life, Florence, 1521; tr. Peter Whitehorne (1560).',
}
DATE = {'prince': '1513', 'valentino': '1503', 'castruccio': '1520', 'discourses': '1517', 'history': '1525',
        'aow': '1521'}

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start, end): start is a literal unique in the envelope, or (literal, after) where `after` is unique in
# the envelope and the literal unique from it onward. end is a literal unique from the start onward (its last
# character ends the strip), or (literal, context) where literal+context is unique and the strip ends at the
# literal's end, or ('BEFORE', literal): the strip runs to the last non-space before that literal, unique from the
# start onward; or None: to the last non-space before the envelope's end.
STRIPS = {
    P: [('title_page', 'The Prince\n\nby Nicolo Machiavelli', 'Translated by W. K. Marriott'),
        ('contents', 'Contents\n\n INTRODUCTION', ' THE LIFE OF CASTRUCCIO CASTRACANI OF LUCCA'),
        # Marriott's unheaded biographical note (the brief; rules 1, 7).
        ('biographical_note', '_ Nicolo Machiavelli, born at Florence', 'June 1527._'),
        # Marriott's INTRODUCTION with its four sub-sections, to its bibliography (the brief; rule 7).
        ('introduction', 'INTRODUCTION\n\n\nNicolo Machiavelli was born',
         'The Private Correspondence of Nicolo Machiavelli, 1929.'),
        # Dacre's English verse of the Petrarch closing ch. XXVI, with its credit: another translator's rendering of
        # kept text (rules 8, 12; the Italian is kept as his quotation, rule 7).
        ('verse_translation', 'Virtue against fury shall advance the fight,', 'Edward Dacre, 1640.')],
    D: [('title_page', 'Discourses on the First Decade of Titus Livius\n\nby Niccolo Machiavelli',
         'PATERNOSTER SQUARE 1883'),
        ('translators_dedication', 'TO PROFESSOR PASQUALE VILLARI.', 'FLORENCE, May 17, 1883.'),
        ('contents', 'BOOK I.\n\nPREFACE\n\nCHAPTER\n', ('received the surname of Maximus', '\n')),
        ('end_mark', 'THE END.', 'THE END.')],
    H: [('producer_line', 'Produced by John Bickers; Dagny; David Widger', 'Produced by John Bickers; Dagny; David Widger'),
        ('title_page', 'HISTORY OF FLORENCE AND OF THE AFFAIRS OF ITALY\n\nFROM THE EARLIEST',
         'Literature, University of Pennsylvania.'),
        ('preparers_note', "PREPARER'S NOTE", 'Niccolo Machiavelli from an engraving.'),
        # Rennert's introduction, signature, [*] marker and [*] note (the brief; rules 2, 7).
        ('introduction', 'INTRODUCTION\n\nNiccolo Machiavelli, the first great Italian historian',
         'Osgood & Co., Boston, 1882, 4 vols. 8vo.')],
    A: [('producer_line', 'E-text prepared by Ted Garvin', 'Online Distributed Proofreading Team'),
        ('title_page', 'MACHIAVELLI\n\nWITH AN INTRODUCTION BY', 'Printers to His Majesty'),
        ('editors_dedication', 'TO MY FRIEND\nCHARLES WHIBLEY', 'H.C.'),
        ('introduction', 'INTRODUCTION\n\n\n[Sidenote: The Life of a Day.]', 'HENRY CUST.'),
        ('contents', 'CONTENTS             PAGE', 'THE PRINCE            251'),
        ('whitehorne_title_page', 'THE ARTE OF WARRE\n\nWRITTEN FIRST IN ITALIAN BY', '_Menfss. Iulij_.'),
        ('translators_dedication', 'TO THE MOSTE\n\nHIGHE, AND EXCELLENT PRINCES,', 'PETER WHITEHORNE.'),
        # The Tudor table of contents with its page numbers (the brief; rules 5, 9).
        ('table', 'THE ARTE OF WARRE\n\nTHE TABLE\nOF CERTAIN PRINCIPALL THINGES', 'Generall rules of warre, 222'),
        ('separator', ('*       *       *       *       *', 'or loste it\nwithout shame.'),
         '*       *       *       *       *'),
        ('colophon', 'The ende of the seventh and laste booke of the arte of warre',
         'By Peter Whitehorne, felow of Graise Inne.'),
        # In "To the Readers": the key to the symbols (rule 5; owner, P9-F21_04).
        ('key', 'KNOW THERFORE THAT', 'A} {Artillerie or ordinance.'),
        # The five battle figures drawn in type, each with its captions (rule 5; owner, P9-F21_04).
        ('figure', 'THE FIRSTE FIGURE', ('BEFORE', 'THE SECONDE FIGURE')),
        ('figure', 'THE SECONDE FIGURE', ('BEFORE', 'THE THYRDE FIGURE')),
        ('figure', 'THE THYRDE FIGURE', ('BEFORE', 'THE FOURTH FIGURE')),
        ('figure', 'THE FOURTH FIGURE', ('BEFORE', 'THE FIFT FIGURE')),
        ('figure', 'THE FIFT FIGURE', ('BEFORE', "NICHOLAS MACHIAVEL'S\n\nPRINCE")),
        # Dacres's Prince with his dedication and epistle, to the envelope's end (rule 12; the brief).
        ('dacres_prince', "NICHOLAS MACHIAVEL'S\n\nPRINCE\n\nTRANSLATED", None)],
}

# ───────────────────────── Units ─────────────────────────
ROMAN = re.compile(r'[IVXLC]+')


def roman(r):
    v = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100}
    return sum(-v[c] if i + 1 < len(r) and v[c] < v[r[i + 1]] else v[c] for i, c in enumerate(r))


def to_roman(i):
    out = ''
    for v, r in ((50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while i >= v:
            out += r
            i -= v
    return out


SMALL = {'a', 'an', 'and', 'as', 'at', 'by', 'for', 'in', 'of', 'on', 'or', 'so', 'the', 'to'}


def titlecase(t):
    """A heading printed in capitals, in title case: each word capitalised but the small words after the first."""
    words = t.lower().split()
    return ' '.join(w if (i and w in SMALL) else w[:1].upper() + w[1:] for i, w in enumerate(words))


# Heading blocks: each a run of consecutive paragraphs equal to these literals, found exactly once in the envelope.
P_HEADS = {'dedication': ['DEDICATION', 'To the Magnificent Lorenzo Di Piero De’ Medici'],
           'prince': ['THE PRINCE'],
           'valentino': ['DESCRIPTION OF THE METHODS ADOPTED BY THE DUKE VALENTINO WHEN MURDERING\nVITELLOZZO VITELLI, '
                         'OLIVEROTTO DA FERMO, THE SIGNOR PAGOLO, AND THE\nDUKE DI GRAVINA ORSINI', 'BY NICOLO MACHIAVELLI'],
           # The dedication to Zanobi and Luigi is the author's (rule 6: to the unit title); the dates line is the
           # edition's label (rule 9).
           'castruccio': ['THE LIFE OF CASTRUCCIO CASTRACANI OF LUCCA', 'WRITTEN BY NICOLO MACHIAVELLI',
                          'And sent to his friends ZANOBI BUONDELMONTI And LUIGI ALAMANNI',
                          'CASTRUCCIO CASTRACANI 1284-1328']}
D_HEADS = {'dedication': ['NICCOLÒ MACHIAVELLI', 'TO', 'ZANOBI BUONDELMONTI AND COSIMO RUCELLAI', 'HEALTH.'],
           'preface1': ['DISCOURSES', 'ON THE FIRST DECADE OF', 'TITUS LIVIUS.', 'BOOK I.', 'PREFACE.'],
           'preface2': ['BOOK II.', 'PREFACE.'],
           'book3': ['BOOK III.']}
H_HEADS = {'history': ['THE FLORENTINE HISTORY OF NICCOLO MACHIAVELLI']}
A_HEADS = {'book1': ['THE FIRST BOOKE', 'OF THE ARTE OF WARRE OF', 'NICHOLAS MACHIAVEL, CITEZEIN',
                     'AND SECRETARIE OF FLORENCE,', 'UNTO', 'LAURENCE PHILIP STROZZE', 'ONE OF THE NOBILTIE',
                     'OF FLORENCE.', 'THE FIRST BOOKE'],
           'readers': ['NICHOLAS MACHIAVEL,', 'CITEZEIN AND SECRETARIE OF FLORENCE,', 'TO THE READERS']}
A_BOOKS = ['FIRST', 'SECOND', 'THIRDE', 'FOWERTH', 'FIVETH', 'SIXTHE', 'SEVENTH']
A_PROHEME = re.compile(r'THE PROHEME\nOF NICHOLAS MACHIAVELL,\nCitezein and Secretarie of Florence,\nupon his booke of '
                       r'the Arte of Warre, unto\nLaurence Philippe Strozze, one of the\nnobilitie of Florence\.')
# Chapter headings by shape, each pinned by count and numeral sequence.
P_CHAPTER = re.compile(r'CHAPTER ([IVXL]+)\.(?:\[\d+\])?\n([^\n]+(?:\n[^\n]+)*)')
D_CHAPTER = re.compile(r'(?i:chapter) ([IVXL]+)\.?—([\s\S]+)')
H_BOOK = re.compile(r'BOOK ([IVX]+)')
H_CHAPTER = re.compile(r'CHAPTER ([IVX]+)')
D_CHAPTERS = (60, 33, 49)
H_CHAPTERS = (7, 9, 7, 7, 7, 7, 6, 7)
TOTAL_UNITS = {P: 29, D: 145, H: 57, A: 9}

# ───────────────────────── Notes and sidenotes (rule 2; rule 9) ─────────────────────────
NOTE_MARK = re.compile(r'\[(?:\d+|\*)\]')
NOTE_PARA = re.compile(r'\[(?:\d+|\*)\] ')  # a note body: a paragraph opening with its marker
# Paragraphs that continue the note before them, though not indented as its own lines are (each pinned once).
NOTE_CONTINUATIONS = {P: ['Christopher Pitt.', 'Alexander never did what he said,\nCesare never said what he did.',
                          'Italian Proverb.'], D: [], H: [], A: []}
NOTES_EXPECTED = {P: (47, 48), D: (17, 17), H: (1, 1), A: (0, 0)}  # (markers, bodies), outside other strips
SIDENOTES_EXPECTED = {A: 95}
# Whitehorne's folio references in "To the Readers": "Fol. 87." after a sentence; ", fol. 88" inside one (rule 9).
FOLIO = re.compile(r'Fol\.\s+\d+\.|, fol\. \d+')
FOLIO_EXPECTED = {A: 8}
# Marriott's paragraph numbers in The Prince, ch. XX ("1. Some princes …" to "6. It has been …"): the edition's
# run-in labels, which the original lacks (rule 9; the sentence each opens is kept).
NUMBER_LABEL = re.compile(r'(\d)\.(?= [A-Z])')
NUMBER_LABEL_UNIT = {P: 'nm-prince-20'}
NUMBER_LABELS_EXPECTED = {P: 6}

# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# Kinds of text not his, each found by guard_regions() from its own landmarks or shapes, never from the ledger:
# - envelope: outside the kit's envelope;
# - the front and back pieces: from a start landmark to the next landmark (other literals than the ledger's
#   end literals), trailing space removed (LEAK_REGIONS);
# - end_mark, separator, sidenote, summary, folio, figure: their own shapes (below);
# - note: a line opening "[n] " or "[*] " after indentation, through the end of its paragraph, and on over the
#   paragraphs GUARD_NOTE_ENDS pins by their last words; note_marker: every other "[n]".
# G2 takes the same regions (the envelope skipped) and adds the headings, found by shape.
LEAK_REGIONS = {
    P: [('title_page', 'The Prince\n\nby', 'Contents\n'),
        ('contents', 'Contents\n', '_ Nicolo'),
        ('biographical_note', '_ Nicolo', 'INTRODUCTION\n\n\n'),
        ('introduction', 'INTRODUCTION\n\n\n', 'DEDICATION\n\n\n'),
        ('verse_translation', 'Virtue against fury', 'DESCRIPTION OF THE METHODS')],
    D: [('title_page', 'Discourses on the First Decade', 'TO PROFESSOR'),
        ('translators_dedication', 'TO PROFESSOR', 'BOOK I.\n\nPREFACE\n\nCHAPTER'),
        ('contents', 'BOOK I.\n\nPREFACE\n\nCHAPTER', 'NICCOLÒ MACHIAVELLI\n\nTO\n')],
    H: [('producer_line', 'Produced by', 'HISTORY OF FLORENCE AND OF THE AFFAIRS'),
        ('title_page', 'HISTORY OF FLORENCE AND OF THE AFFAIRS', "     PREPARER'S"),
        ('preparers_note', "PREPARER'S", 'INTRODUCTION\n\n'),
        ('introduction', 'INTRODUCTION\n\n', 'THE FLORENTINE HISTORY')],
    A: [('producer_line', 'E-text prepared by', 'MACHIAVELLI\n\nWITH'),
        ('title_page', 'MACHIAVELLI\n\nWITH', 'TO MY FRIEND'),
        ('editors_dedication', 'TO MY FRIEND', 'INTRODUCTION\n\n\n[Sidenote: The Life'),
        ('introduction', 'INTRODUCTION\n\n\n[Sidenote: The Life', 'CONTENTS  '),
        ('contents', 'CONTENTS  ', 'THE ARTE OF WARRE\n\nWRITTEN'),
        ('whitehorne_title_page', 'THE ARTE OF WARRE\n\nWRITTEN', 'TO THE MOSTE'),
        ('translators_dedication', 'TO THE MOSTE', 'THE PROHEME'),
        ('table', 'THE ARTE OF WARRE\n\nTHE TABLE', 'THE FIRST BOOKE\n\nOF THE ARTE'),
        ('colophon', 'The ende of the seventh', 'NICHOLAS MACHIAVEL,\n\nCITEZEIN'),
        ('key', 'KNOW THERFORE', 'In the first figure nexte'),
        ('dacres_prince', "NICHOLAS MACHIAVEL'S\n\nPRINCE", None)],
}
END_MARK_SHAPE = re.compile(r'THE END\.')
SEPARATOR_SHAPE = re.compile(r'\*(?:[ \t]+\*){4}')
FIGURE_HEAD = re.compile(r'(?m)^THE [A-Z]+ FIGURE$')
# A chapter summary of pg2464: a paragraph of five or more "--" (the author's running text has at most two).
SUMMARY_DASHES = 5
GUARD_NOTE_ENDS = {P: ['Christopher Pitt.', 'Italian Proverb.']}
GUARD_FOLIO = re.compile(r'[Ff]ol\.\s+(\d+)')
LEAK_EXPECTED = {
    P: {'envelope': 2, 'title_page': 1, 'contents': 1, 'biographical_note': 1, 'introduction': 1,
        'verse_translation': 1, 'note': 48, 'note_marker': 48, 'number_label': 6},
    D: {'envelope': 2, 'title_page': 1, 'translators_dedication': 1, 'contents': 1, 'end_mark': 1, 'note': 17,
        'note_marker': 17},
    H: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'preparers_note': 1, 'introduction': 1, 'summary': 57,
        'note': 1, 'note_marker': 1},
    A: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'editors_dedication': 1, 'introduction': 1, 'contents': 1,
        'whitehorne_title_page': 1, 'translators_dedication': 1, 'table': 1, 'separator': 1, 'colophon': 1, 'key': 1,
        'figure': 5, 'dacres_prince': 1, 'sidenote': 95, 'folio': 8},
}
# Headings for G2, by shape: every paragraph outside the regions with three or more letters and no lower-case
# letter, plus the mixed-case heading shapes and literals below, less the capitals kept in the text (pinned by count).
MIXED_HEADING_SHAPES = {P: [re.compile(r'To the Magnificent Lorenzo [^\n]+'),
                            re.compile(r'And sent to his friends [^\n]+')],
                        D: [re.compile(r'(?i:chapter) [IVXL]+\.?—[\s\S]+'), re.compile(r'TO')], H: [],
                        A: [re.compile(r'THE PROHEME\n[\s\S]+')]}
KEPT_CAPS = {P: {}, D: {}, H: {}, A: {}}
SITE_SHAPES = {'note_marker': re.compile(r'\[(?:\d+|\*)\]'),
               'note': re.compile(r'\[(?:\d+|\*)\] [\s\S]+'),
               'sidenote': re.compile(r'\[Sidenote: [^\[\]]+\]'),
               'folio': FOLIO, 'number_label': re.compile(r'\d\.'), 'end_mark': END_MARK_SHAPE, 'separator': SEPARATOR_SHAPE,
               'figure': re.compile(r'THE [A-Z]+ FIGURE\n[\s\S]+'),
               'summary': re.compile(r'[^\n][\s\S]*--[\s\S]*\.')}

EXPECTED_LEDGER = {
    P: {'envelope': 2, 'title_page': 1, 'contents': 1, 'biographical_note': 1, 'introduction': 1,
        'verse_translation': 1, 'heading': 36, 'note': 48, 'note_marker': 48, 'number_label': 6},
    D: {'envelope': 2, 'title_page': 1, 'translators_dedication': 1, 'contents': 1, 'end_mark': 1, 'heading': 154,
        'note': 17, 'note_marker': 17},
    H: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'preparers_note': 1, 'introduction': 1, 'heading': 66,
        'summary': 57, 'note': 1, 'note_marker': 1},
    A: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'editors_dedication': 1, 'introduction': 1, 'contents': 1,
        'whitehorne_title_page': 1, 'translators_dedication': 1, 'table': 1, 'separator': 1, 'colophon': 1, 'key': 1,
        'figure': 5, 'dacres_prince': 1, 'heading': 19, 'sidenote': 95, 'folio': 8},
}

# Numeric paragraphs kept on purpose: (unit id, flattened paragraph, reason). The kit fails a stale entry.
NUMERIC_KEPT = []

# Kept as printed, each checked present as a paragraph of the kept text: the author quoting (rule 7).
KEPT_PARAGRAPHS = {
    P: ['Virtu contro al Furore Prendera l’arme, e fia il combatter corto: Che l’antico valore Negli italici cuor non '
        'e ancor morto.',
        '“Res dura, et regni novitas me talia cogunt Moliri, et late fines custode tueri.”'],
    D: [],
    H: ['"Sopra il Monte Tarpejo canzon vedra, Un cavalier, ch\' Italia tutta onora, Pensoso piu d\'altrui, che di '
        'se stesso."'],
    A: [],
}
# Brackets kept in the clean text, exactly: none in any file.
KEPT_BRACKETS = {P: [], D: [], H: [], A: []}

# Source defects and printed variants kept as printed (PENDING, rule 10): (file, exact literal, what it is).
PENDING_NOTES = [
    (D, 'CHAPTER XXXV—_Why', 'Book I, chapter XXXV: its heading printed "CHAPTER XXXV—" without the full stop the '
     'others have; found by shape and kept out of the text with every heading'),
    (D, 'Chapter XXII.—_That the severity', 'Book III, chapter XXII: its heading printed "Chapter" in lower case; found '
     'by shape (case-insensitive) and kept out of the text with every heading'),
    (H, 'title of king\nof king of Naples', 'Book V, chapter II: "the title of king of king of Naples", a word pair printed '
     'twice; kept as printed'),
    (A, 'FABUICIO. You saie the truthe', 'The Art of War, Book I: the speaker FABRICIO printed "FABUICIO."; kept as '
     'printed'),
    (A, 'COSMO. In the chosen', 'The Art of War, Book I: the speaker COSIMO printed "COSMO."; kept as printed'),
    (A, 'FABRICIO. You pass into another matter', 'The Art of War: Whitehorne\'s Tudor spelling drifts toward modern '
     'spelling within Book I (its last speeches read "You pass into another matter"); kept as printed (the brief)'),
]

# Terms that must not survive in the kept text, by the category whose strip they guard (plus every stripped
# heading as an exact term).
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Sidenote', 'Footnote']
CONTAMINATION = {
    P: {'title_page': ['Translated by'], 'contents': ['Contents'],
        'biographical_note': ['held an official post'],
        'introduction': ['Æt.', 'Il Magnifico', 'Burd', 'Villari', 'Lettere familiari'],
        'verse_translation': ['Dacre', 'Virtue against fury', 'brests extinguished'],
        'note': ['Burd', 'Christopher Pitt', 'Italian Proverb', 'Pall Mall', 'Testina', 'born 1462'],
        'note_marker': ['[1]', '[2]', '[3]'], 'number_label': ['1. Some princes', '6. It has been']},
    D: {'title_page': ['NINIAN HILL THOMSON', 'KEGAN PAUL'], 'translators_dedication': ['VILLARI', 'Villari'],
        'contents': ['CHAPTER'], 'end_mark': ['THE END'],
        'note': ['Rade volta', 'Proclivius', 'Tacit.', 'Juv. Sat', 'Virg. Aen', 'heraldic Lion', 'Rappresentazione'],
        'note_marker': ['[1]', '[2]', '[17]']},
    H: {'producer_line': ['Produced by'], 'title_page': ['RENNERT', 'Rennert'], 'preparers_note': ["PREPARER'S NOTE",
                                                                                                   'Universal Classics'],
        'introduction': ['Rennert', 'Detmold', 'Mohl'],
        'summary': ['--Visigoths--', 'Irruption of Northern people'],
        'note': ['A lean peace is better'], 'note_marker': ['[*]']},
    A: {'producer_line': ['E-text prepared'], 'title_page': ['DAVID NUTT', 'CONSTABLE'],
        'editors_dedication': ['WHIBLEY'], 'introduction': ['Cust', 'CUST', 'Whibley'], 'contents': ['CONTENTS'],
        'whitehorne_title_page': ['STUDIENT AT GRAIES INNE', 'Menfss'],
        'translators_dedication': ['ELIZABETH', 'dailie oratour'], 'table': ['THE TABLE', 'IN THE FIRSTE BOOKE'],
        'separator': ['*       *'], 'colophon': ['Graise Inne', 'Peter Whitehorne'],
        'key': ['Signifieth', 'Targetmen', '} {'], 'figure': ['FIGURE', 'CCCC. men', 'cariages and the unarmed'],
        'dacres_prince': ['Dacres', 'DACRES', 'Lenox', 'EPISTLE', 'FINIS'],
        'sidenote': ['[Sidenote'], 'folio': ['Fol.', 'fol.']},
}

GUARD_NOTES = {}  # per file, printed by main(); kept out of strip_report.json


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


def paragraph_spans(s, a, b):
    """(x, y) of every blank-line-separated paragraph of s[a:b], leading and trailing space excluded."""
    out, pos = [], a
    for m in list(re.finditer(r'\n[ \t]*\n', s[a:b])) + [None]:
        y = a + m.start() if m else b
        t = s[pos:y]
        if t.strip():
            x0 = pos + len(t) - len(t.lstrip())
            out.append((x0, pos + len(t.rstrip())))
        pos = a + m.end() if m else b
    return out


def strip_spans(n, s, start, end):
    """The literal strips: [(category, x, y)]."""
    out = []
    for category, first, last in STRIPS[n]:
        if isinstance(first, tuple):
            x = unique(s, first[0], unique(s, first[1], start, end), end)
        else:
            x = unique(s, first, start, end)
        if last is None:
            y = start + len(s[start:end].rstrip())
        elif isinstance(last, tuple) and last[0] == 'BEFORE':
            stop = unique(s, last[1], x + 1, end)
            y = x + len(s[x:stop].rstrip())
        elif isinstance(last, tuple):
            y = unique(s, last[0] + last[1], x, end) + len(last[0])
        else:
            y = unique(s, last, x, end) + len(last)
        out.append((category, x, y))
    return out


def trimmed(s, a, b):
    """(a', b'): s[a:b] without its leading and trailing white space; None if nothing is left."""
    t = s[a:b]
    if not t.strip():
        return None
    return a + len(t) - len(t.lstrip()), a + len(t.rstrip())


# ───────────────────────── Units ─────────────────────────

def heading_block(paras, s, literals, lo=None):
    """The spans of the one run of consecutive paragraphs equal to `literals` (at or after offset lo)."""
    texts = [s[x:y] for x, y in paras]
    hits = [i for i in range(len(paras) - len(literals) + 1) if texts[i:i + len(literals)] == literals
            and (lo is None or paras[i][0] >= lo)]
    require(len(hits) == 1, f'Heading block found {len(hits)} times, not once: {literals[0][:50]!r}')
    return paras[hits[0]:hits[0] + len(literals)]


def unit_specs(n, s, paras):
    """[(unit id, work, division, basis key, heading paragraph spans, extra)] in printed order; division None means
    the work itself. extra carries summaries (pg2464)."""
    specs = []
    if n == P:
        specs.append(('nm-prince-dedication', W_PRINCE, 'Dedication to Lorenzo di Piero de’ Medici', 'prince',
                      heading_block(paras, s, P_HEADS['dedication']), None))
        chapters = [(x, y) for x, y in paras if P_CHAPTER.fullmatch(s[x:y])]
        require([roman(P_CHAPTER.fullmatch(s[x:y])[1]) for x, y in chapters] == list(range(1, 27)),
                f'pg{n}: The Prince chapter headings by shape: {len(chapters)}')
        prince_head = heading_block(paras, s, P_HEADS['prince'])
        for k, (x, y) in enumerate(chapters, 1):
            m = P_CHAPTER.fullmatch(s[x:y])
            heads = ([*prince_head] if k == 1 else []) + [(x, y)]
            specs.append((f'nm-prince-{k:02d}', W_PRINCE, f'Chapter {m[1]}: {titlecase(flat(m[2]))}', 'prince',
                          heads, None))
        specs.append(('nm-valentino', W_VALENTINO, None, 'valentino', heading_block(paras, s, P_HEADS['valentino']), None))
        specs.append(('nm-castruccio', W_CASTRUCCIO, 'Sent to Zanobi Buondelmonti and Luigi Alamanni', 'castruccio',
                      heading_block(paras, s, P_HEADS['castruccio']), None))
    elif n == D:
        specs.append(('nm-disc-dedication', W_DISC, 'Dedication to Zanobi Buondelmonti and Cosimo Rucellai',
                      'discourses', heading_block(paras, s, D_HEADS['dedication']), None))
        books = [heading_block(paras, s, D_HEADS[k]) for k in ('preface1', 'preface2', 'book3')]
        chapters = [(x, y) for x, y in paras if D_CHAPTER.fullmatch(s[x:y])]
        starts = [b[0][0] for b in books] + [len(s)]
        for i, book in enumerate(books, 1):
            mine = [(x, y) for x, y in chapters if starts[i - 1] < x < starts[i]]
            require([roman(D_CHAPTER.fullmatch(s[x:y])[1]) for x, y in mine] == list(range(1, D_CHAPTERS[i - 1] + 1)),
                    f'pg{n}: Book {i} chapter headings by shape: {len(mine)}')
            if i < 3:
                specs.append((f'nm-disc-{i}-preface', W_DISC, f'Book {to_roman(i)}, Preface', 'discourses', book, None))
            for k, (x, y) in enumerate(mine, 1):
                m = D_CHAPTER.fullmatch(s[x:y])
                title = flat(m[2].replace('_', '')).rstrip('.')
                heads = ([*book] if (i == 3 and k == 1) else []) + [(x, y)]
                specs.append((f'nm-disc-{i}-{k:02d}', W_DISC, f'Book {to_roman(i)}, Chapter {m[1]}: {title}',
                              'discourses', heads, None))
        require(len(chapters) == sum(D_CHAPTERS), f'pg{n}: chapter headings outside the books')
    elif n == H:
        lead = heading_block(paras, s, H_HEADS['history'])
        book_at = [i for i, (x, y) in enumerate(paras) if H_BOOK.fullmatch(s[x:y])]
        require([roman(H_BOOK.fullmatch(s[paras[i][0]:paras[i][1]])[1]) for i in book_at] == list(range(1, 9)),
                f'pg{n}: book headings by shape')
        chapter_at = [i for i, (x, y) in enumerate(paras) if H_CHAPTER.fullmatch(s[x:y])]
        bounds = book_at + [len(paras)]
        for b in range(8):
            mine = [i for i in chapter_at if bounds[b] < i < bounds[b + 1]]
            require([roman(H_CHAPTER.fullmatch(s[paras[i][0]:paras[i][1]])[1]) for i in mine] ==
                    list(range(1, H_CHAPTERS[b] + 1)), f'pg{n}: Book {b + 1} chapter headings by shape: {len(mine)}')
            for k, i in enumerate(mine, 1):
                heads = ([*lead] if (b == 0 and k == 1) else []) + ([paras[bounds[b]]] if k == 1 else []) + [paras[i]]
                # The edition's summary of the chapter: the paragraph after its heading (rule 9; the brief).
                specs.append((f'nm-hist-{b + 1}-{k:02d}', W_HIST, f'Book {to_roman(b + 1)}, Chapter {to_roman(k)}',
                              'history', heads, paras[i + 1]))
        require(len(chapter_at) == sum(H_CHAPTERS), f'pg{n}: chapter headings outside the books')
    elif n == A:
        proheme = [(x, y) for x, y in paras if A_PROHEME.fullmatch(s[x:y])]
        require(len(proheme) == 1, f'pg{n}: the proheme heading')
        specs.append(('nm-aow-proheme', W_AOW, 'Proheme to Lorenzo Strozzi', 'aow', proheme, None))
        lo = None
        for i, ordinal in enumerate(A_BOOKS, 1):
            literals = A_HEADS['book1'] if i == 1 else [f'THE {ordinal} BOOKE']
            heads = heading_block(paras, s, literals, lo)
            lo = heads[-1][1]
            specs.append((f'nm-aow-{i}', W_AOW, f'Book {to_roman(i)}', 'aow', heads, None))
        specs.append(('nm-aow-readers', W_AOW, 'To the Readers', 'aow', heading_block(paras, s, A_HEADS['readers']), None))
    require(len(specs) == TOTAL_UNITS[n], f'pg{n}: {len(specs)} units')
    return specs


# ───────────────────────── Notes: the ledger's way ─────────────────────────

def notes_to_ledger(n, s, start, end, ledger, covered):
    """Note bodies (a paragraph opening with its marker, with any pinned continuation paragraphs) and markers."""
    paras = paragraph_spans(s, start, end)
    allowed = set(NOTE_CONTINUATIONS[n])
    used, bodies, skipped = Counter(), 0, Counter()
    i = 0
    while i < len(paras):
        x, y = paras[i]
        if NOTE_PARA.match(s, x) and not covered(x, y):
            last, j = y, i + 1
            while j < len(paras) and s[paras[j][0]:paras[j][1]] in allowed and not covered(*paras[j]):
                used[s[paras[j][0]:paras[j][1]]] += 1
                last = paras[j][1]
                j += 1
            ledger.add(x, last, 'note')
            bodies += 1
            i = j
        else:
            if NOTE_PARA.match(s, x):
                skipped[covered(x, y)] += 1
            i += 1
    require(all(used[t] == 1 for t in allowed), f'pg{n}: note continuations used {dict(used)}')
    markers = 0
    for m in NOTE_MARK.finditer(s, start, end):
        cat = covered(m.start(), m.end())
        if cat:
            skipped[cat] += 1
            continue
        ledger.add(m.start(), m.end(), 'note_marker')
        markers += 1
    require((markers, bodies) == NOTES_EXPECTED[n], f'pg{n}: notes (markers, bodies) {(markers, bodies)}')
    return bodies, markers, dict(skipped)


# ───────────────────────── Guard regions: found apart from the ledger ─────────────────────────

def guard_regions(n, s, start, end):
    """G1 and G2 regions, from landmarks and shapes, never from the ledger: [(x, y, kind)], headings separate."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, nxt in LEAK_REGIONS[n]:
        x = unique(s, first, start, end)
        y = unique(s, nxt, x, end) if nxt else end
        regions.append((x, x + len(s[x:y].rstrip()), kind))

    def outside(x, y):
        return all(y <= a or x >= b for a, b, _ in regions)

    # Figures: from each figure heading line to the next, or to Dacres's title, trailing space removed.
    if n == A:
        heads = [m.start() for m in FIGURE_HEAD.finditer(s, start, end)]
        stop = s.find("NICHOLAS MACHIAVEL'S", heads[-1] if heads else start)
        for i, x in enumerate(heads):
            y = heads[i + 1] if i + 1 < len(heads) else stop
            regions.append((x, x + len(s[x:y].rstrip()), 'figure'))
    # Sidenotes: each "[Sidenote:" to its balanced "]".
    for m in re.finditer(r'\[Sidenote:', s[start:end]):
        x = start + m.start()
        if outside(x, x + 1):
            regions.append((x, balanced(s, x, '[', ']', end), 'sidenote'))
    paras = [(x, y) for x, y in paragraph_spans(s, start, end) if outside(x, y)]
    for x, y in paras:
        t = s[x:y]
        if END_MARK_SHAPE.fullmatch(t):
            regions.append((x, y, 'end_mark'))
        elif SEPARATOR_SHAPE.fullmatch(t):
            regions.append((x, y, 'separator'))
        elif t.count('--') >= SUMMARY_DASHES:
            regions.append((x, y, 'summary'))
    # Notes: a line opening (after indentation) with "[n] " or "[*] ", to the end of its paragraph, then on to a
    # pinned last line where the note runs on unindented.
    ends = GUARD_NOTE_ENDS.get(n, [])
    for m in re.finditer(r'(?m)^[ \t]*(\[(?:\d+|\*)\] )', s[start:end]):
        x = start + m.start(1)
        if not outside(x, x + 1):
            continue
        para_end = re.compile(r'\n[ \t]*\n').search(s, x)
        y = para_end.start() if para_end else end
        for last in ends:
            k = s.find(last, y, y + 200)
            if k >= 0 and not s[y:k].strip(' \t\n').startswith('['):
                between = s[y:k]
                if all(not ln.strip() or not re.match(r'[ \t]*\[', ln) for ln in between.split('\n')):
                    y = k + len(last)
                    break
        regions.append((x, y, 'note'))
    for m in re.finditer(r'\[(?:\d+|\*)\]', s[start:end]):
        x = start + m.start()
        if outside(x, x + len(m.group())):
            regions.append((x, x + len(m.group()), 'note_marker'))
    # Whitehorne's folio references: "Fol." or "fol." and a number; the comma before a lower-case one, inside a
    # sentence, goes with it; the full stop after a capitalised one, which follows a sentence, goes with it.
    for m in GUARD_FOLIO.finditer(s, start, end):
        x, y = m.start(), m.end()
        if not outside(x, y):
            continue
        if s[x] == 'f':
            require(s[x - 2:x] == ', ', f'pg{n}: a lower-case folio reference not after a comma')
            x -= 2
        else:
            require(s[y] == '.', f'pg{n}: a capitalised folio reference without its full stop')
            y += 1
        regions.append((x, y, 'folio'))
    # Paragraph numbers: a digit and a full stop opening a line, a space and a capital after them.
    for m in re.finditer(r'(?m)^[0-9]\.(?= [A-Z])', s[start:end]):
        x = start + m.start()
        if outside(x, x + 2):
            regions.append((x, x + 2, 'number_label'))
    found = Counter(k for _, _, k in regions)
    require(dict(found) == LEAK_EXPECTED[n], f'pg{n}: guard regions {dict(found)}')
    # Headings by shape (G2 only): split around any note marker they carry.
    heads, caps = [], Counter()
    marker_spans = [(x, y) for x, y, k in regions if k == 'note_marker']
    for x, y in paras:
        t = s[x:y]
        if any(x < b and a < y for a, b, k in regions if k != 'note_marker'):
            continue
        letters = sum(c.isalpha() for c in t)
        mixed = any(p.fullmatch(t) for p in MIXED_HEADING_SHAPES[n])
        if (letters >= 3 and not any(c.islower() for c in t)) or mixed:
            if t in KEPT_CAPS[n]:
                caps[t] += 1
                continue
            cursor = x
            for a, b in sorted(marker_spans):
                if x <= a < y:
                    piece = trimmed(s, cursor, a)
                    if piece:
                        heads.append((*piece, 'heading'))
                    cursor = b
            piece = trimmed(s, cursor, y)
            if piece:
                heads.append((*piece, 'heading'))
    require(dict(caps) == KEPT_CAPS[n], f'pg{n}: capitals kept in the text {dict(caps)}')
    return sorted(regions), heads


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
    for category, x, y in strip_spans(n, s, start, end):
        require(not covered(x, y), f'pg{n}: overlapping strip {category}')
        ledger.add(x, y, category)

    # 2. Units, their heading paragraphs (a note marker in a heading goes to the ledger as a marker), summaries.
    paras = [(x, y) for x, y in paragraph_spans(s, start, end) if not covered(x, y)]
    units = []
    for uid, work, division, basis, heads, summary in unit_specs(n, s, paras):
        printed = []
        for x, y in heads:
            cursor = x
            for m in NOTE_MARK.finditer(s, x, y):
                piece = trimmed(s, cursor, m.start())
                ledger.add(*piece, 'heading')
                ledger.add(m.start(), m.end(), 'note_marker')
                cursor = m.end()
            piece = trimmed(s, cursor, y)
            ledger.add(*piece, 'heading')
            printed.append(s[x:y])
        if summary is not None:
            ledger.add(*summary, 'summary')
        date = DATE[basis]
        title = work if division is None else f'{work}, {division}'
        locator = f'{work} ({date})' if division is None else f'{work} ({date}), {division}'
        units.append(dict(unit_id=uid, work=work, title=title, locator=locator, date=date, basis=basis,
                          start=heads[0][0], headings=printed))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. Notes (rule 2) and sidenotes (rule 9).
    bodies, markers, skipped = notes_to_ledger(n, s, start, end, ledger, covered)
    sidenotes = 0
    for m in re.finditer(r'\[Sidenote:', s[start:end]):
        x = start + m.start()
        y = balanced(s, x, '[', ']', end)
        if covered(x, y):
            skipped['sidenote in ' + covered(x, y)] = skipped.get('sidenote in ' + covered(x, y), 0) + 1
            continue
        require(not s[s.rfind('\n', 0, x) + 1:x].strip() and s[y:y + 1] in ('\n', ''),
                f'pg{n}: sidenote not a paragraph of its own at LF {ledger.line(x)}')
        ledger.add(x, y, 'sidenote')
        sidenotes += 1
    require(sidenotes == SIDENOTES_EXPECTED.get(n, 0), f'pg{n}: {sidenotes} sidenotes')

    # 4. Whitehorne's folio references, in "To the Readers" only (rule 9; owner, P9-F21_04).
    folios = [m for m in FOLIO.finditer(s, start, end) if not covered(m.start(), m.end())]
    for m in folios:
        require(owner(m.start()) == 'nm-aow-readers', f'pg{n}: a folio reference outside To the Readers')
        ledger.add(m.start(), m.end(), 'folio')
    require(len(folios) == FOLIO_EXPECTED.get(n, 0), f'pg{n}: {len(folios)} folio references')
    labels = []
    if n in NUMBER_LABEL_UNIT:
        u = next(u for u in units if u['unit_id'] == NUMBER_LABEL_UNIT[n])
        for x, y in paragraph_spans(s, u['start'], u['end']):
            m = NUMBER_LABEL.match(s, x)
            if m and not covered(m.start(), m.end()):
                labels.append(m[1])
                ledger.add(m.start(), m.end(), 'number_label')
    require(labels == [str(k) for k in range(1, NUMBER_LABELS_EXPECTED.get(n, 0) + 1)], f'pg{n}: number labels {labels}')
    ledger.check_overlap()

    # 5. Each unit's kept text: the kit's complement (the join rule and its guard inside it), the guard run again on
    # its seams, paragraphs flattened.
    require(not complement(s, ledger, start, units[0]['start'])[0].strip(), f'pg{n}: kept text before the first unit')
    clean, bodies_out, unit_report, joins, paragraphs = [], [], [], [], []
    for u in units:
        retained, seams, unit_joins = complement(s, ledger, u['start'], u['end'])
        join_guard(retained, seams, s)
        joins.extend(dict(unit_id=u['unit_id'], **j) for j in unit_joins)
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{u["unit_id"]}: rendering changed text')
        for h in u['headings']:
            require(flat(h) not in {flat(p) for p in text.split('\n\n')}, f'{u["unit_id"]}: heading survives')
        cursor = u['start']
        for para in text.split('\n\n'):
            head = para.split()[0]
            at = s.find(head, cursor, u['end'])
            cursor = at + len(head) if at >= 0 else cursor
            paragraphs.append((u['unit_id'], ledger.line(at) if at >= 0 else None, para))
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        bodies_out.append(text)
        unit_report.append(dict(unit_id=u['unit_id'], work=u['work'], title=u['title'], locator=u['locator'],
                                date=u['date'], basis=BASIS[u['basis']],
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], paragraphs=len(text.split('\n\n')),
                                word_count=len(text.split())))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 6. The kit's guards, over regions found apart from the ledger.
    regions, head_regions = guard_regions(n, s, start, end)
    # The kept text goes to G1 paragraph by paragraph: a shingle across a paragraph break is an artefact of the
    # joining, where a stripped paragraph (a sidenote, a note) sat between two of his. Cust quotes Book VII across one
    # such break ("…but verye well of a rude peece. Our Italian Princes…", sidenote between).
    leak = leak_guard(s, [(u['start'], u['end']) for u in units], regions,
                      [p for t in bodies_out for p in t.split('\n\n')])
    sites = site_exact(s, ledger, [r for r in regions if r[2] != 'envelope'] + head_regions, body, SITE_SHAPES)
    GUARD_NOTES[n] = dict(leak=leak, sites=sites)

    # 7. Ledger counts and conservation.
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

    # 8. Contamination: per-category terms, then every stripped heading (and each of its lines) as an exact term.
    terms = dict(CONTAMINATION[n], envelope=COMMON_TERMS)
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] == 'heading':
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraph_set = {flat(p) for p in body.split('\n\n')}
    heading_hits = sorted(t for t in heading_terms if t in paragraph_set or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS[n]:
        require(p in paragraph_set, f'pg{n}: kept paragraph missing {p!r}')

    # 9. Brackets kept: an exact inventory.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS[n] and body.count('[') == body.count(']') == len(kept_brackets),
            f'pg{n} kept brackets {kept_brackets}')
    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f == n:
            x = unique(s, literal, start, end)
            pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), unit=owner(x), kind=kind,
                                covered_by=covered(x, x + len(literal)) or 'kept', preview=flat(s[x:x + 60])[:60]))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], translator=TRANSLATOR[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars),
        notes=dict(bodies=bodies, markers=markers, sidenotes=sidenotes, folios=len(folios), inside_other_strips=skipped),
        kept_brackets=kept_brackets, space_before_punctuation=gaps, word_join_spaces_inserted=joins,
        numeric_paragraphs=dict(min_tokens=3, share=0.6, flagged=[dict(unit_id=u, lf_line=k, paragraph=flat(p))
                                                                   for u, k, p in numeric], kept=NUMERIC_KEPT),
        pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        contamination=dict(passed=True, terms=terms, heading_terms=len(heading_terms)),
        word_count=len(body.split()), clean_sha256=sha(payload.encode('utf-8')))


def main():
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    require(manifest['figure_id'] == 'niccolo_machiavelli', 'Manifest figure mismatch')
    require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] == [(n, SHA[n]) for n in ORDER],
            'Manifest pins differ from recipe')
    results = {}
    for n in ORDER:
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        results[NAME[n]] = strip_source(n, s)
    total = sum(len(r['units']) for _, r in results.values())
    require(total == sum(TOTAL_UNITS.values()), f'Total units {total}')
    expected = [f'{name}: {cat}: {k} spans' for name, (_, r) in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(u['unit_id'], u['date'], u['basis']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c['date'], c['basis']) for c in manifest['chronology']['units']] == chronology,
            'Manifest chronology differs')
    pending = [p['kind'] for _, r in results.values() for p in r['pending']]
    require(all(any(k in c for c in manifest['caveats']) for k in pending), 'A PENDING item missing from the caveats')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode('utf-8'))
        print(f'{name}: units {len(r["units"])}; words {r["word_count"]}; ledger {r["ledger_counts"]}; conservation '
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; PENDING '
              f'{len(r["pending"])}; clean {r["clean_sha256"]}')
    for n, g in GUARD_NOTES.items():
        print(f'pg{n} guards: leak regions by kind {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside '
              f'as his own {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {total}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
