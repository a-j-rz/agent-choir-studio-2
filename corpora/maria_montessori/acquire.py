"""Verify Maria Montessori's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/maria_montessori/acquire.py

Reads data/raw/pg{39863,46643,29635,24727}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt and
data/strip_report.json. No network access, no model calls.

pg39863 The Montessori Method (tr. Anne E. George, Stokes 1912): her Preface to the American Edition (signed, Rome,
        1912) and Chapters I-XXII; the producer's line, frontispiece, title page, dedication, the publishers'
        Acknowledgments, contents, list of illustrations, Henry W. Holmes's Introduction, the half-title, two chapter
        epigraphs and "THE END" stripped, with every figure and caption, note, table and list of numbers.
pg46643 Pedagogical Anthropology (tr. Frederic Taber Cooper, Stokes 1913): her Preface, the Introduction and Chapters
        I-X (Chapters I and II split at her own headings); the producer's line, title pages, dedication, contents,
        every "FOOTNOTES:" section and note marker, the translator's bracketed notes, the forms and pieces by others
        of Chapter IX, the appendix tables, the General Index and the transcriber's notes stripped, with every figure
        and caption, table, chart, list of numbers and multi-line calculation.
pg29635 Dr. Montessori's Own Handbook (Stokes 1914): her Note by the Author (with its signature), her Preface and the
        eleven sections; the producer's line, frontispiece, title page, dedication, contents, list of illustrations,
        "THE END" and the transcriber's notes and changes stripped, with every figure and caption, the asterisk lines
        and the two notes.
pg24727 Spontaneous Activity in Education (tr. Florence Simmonds, Stokes 1917): Chapters I-IX (Chapter IX split at
        her own heading "THE MORAL QUESTION"); the producer's line, title page, contents and half-title stripped,
        with every figure and caption, note, table, the asterisk lines and the producer's bold marks.

Not here: pg42869, The Montessori Elementary Material (1917), out by the BUILD brief (its English is an adaptation
by three translators; most of it exercises and drills): fetch.sh no longer fetches it.

Every note is stripped, marker and body (rule 2). Every span is located by an audited literal context (`unique`
within the envelope), or found by shape and pinned by count; never by line number. Headings that open a unit are
stripped and carried in unit titles and locators; her headings inside a unit, and her run-in titles (=...= and
italic _..._ where they open a paragraph), stay in the text as the first line of their section (rule 3). The kit's
guards run on every file.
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

BASE = Path('corpora/maria_montessori')
MET, PA, HB, SA = 39863, 46643, 29635, 24727
ORDER = (MET, PA, HB, SA)
SHA = {MET: '0427eeb7443e62b65a5a9e2c5364a9e94548fb3cc3bceef7952ddc20d2243261',
       PA: '3c45f5e708ba0e87aaabcc724167b34fdf32273548ded1143b46e53a118ddb64',
       HB: 'e84c99271f78b805a5271e8c8f5f8ac254b1daa14f12f5bb677ebc4d43cf4d02',
       SA: '488d60d45bad1ce4f9d0ad96b61f45785f27f9445f985d2b6ee83757aec8f415'}
BYTES = {MET: 736646, PA: 1289709, HB: 172946, SA: 655519}
NAME = {MET: 'montessori_method', PA: 'pedagogical_anthropology', HB: 'own_handbook',
        SA: 'spontaneous_activity'}
WORK = {MET: 'The Montessori Method', PA: 'Pedagogical Anthropology', HB: "Dr. Montessori's Own Handbook",
        SA: 'Spontaneous Activity in Education'}
TRANSLATOR = {MET: 'Anne E. George', PA: 'Frederic Taber Cooper', HB: None, SA: 'Florence Simmonds'}
EDITION = {MET: 'New York, Frederick A. Stokes Company, 1912 (title page MCMXII); translated from the Italian by Anne '
                'E. George, "with additions and revisions by the author"',
           PA: 'New York, Frederick A. Stokes Company, 1913 (title page MCMXIII; copyright July 1913); translated from '
               'the Italian by Frederic Taber Cooper',
           HB: 'New York, Frederick A. Stokes Company, 1914 (copyright 1914; "FASC May, 1914"); no translator named',
           SA: 'New York, Frederick A. Stokes Company, 1917 (copyright 1917); translated from the Italian by Florence '
               'Simmonds; series title "The Advanced Montessori Method"'}

# ───────────────────────── Unit dates (rule 13) ─────────────────────────
BASIS = {
    'met': 'First published in Italian as Il metodo della pedagogia scientifica applicato all\'educazione infantile '
           'nelle Case dei Bambini (1909); this text the English translation by Anne E. George (1912), "with additions '
           'and revisions by the author" that the text does not mark (caveat).',
    'met-preface': 'Her Preface to the American Edition, signed "Rome, 1912"; first published with the translation, 1912.',
    'met-american': 'Written for the American edition (1912), as the chapter itself says; first printed in English, tr. '
                    'Anne E. George, with Dorothy Canfield Fisher\'s share of the new work (the Acknowledgments).',
    'pa': 'First published in Italian as L\'antropologia pedagogica (1910); this text the English translation by '
          'Frederic Taber Cooper (1913).',
    'pa-preface': 'Her Preface; it carries no date line; dated 1910, the Italian book\'s year (PENDING).',
    'hb': 'First published in English, Dr. Montessori\'s Own Handbook (New York, Stokes, 1914); no translator named.',
    'sa': 'First published in Italian as L\'autoeducazione nelle scuole elementari (1916); this text the English '
          'translation by Florence Simmonds (1917).',
}

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal or None): from the start literal's first character to the end literal's
# last, or to the last non-space before the envelope's end; the start unique in the envelope, the end unique from
# the start onward. A strip of one literal names it twice.
STRIPS = {
    MET: [('producer_line', 'Produced by Alicia Williams, Brenda Lewis and the Online',
           'material from the Google Print project.)'),
          # The frontispiece is the first figure: it is stripped by shape with the rest.
          ('title_page', '  THE\n  MONTESSORI METHOD\n', 'languages, including the Scandinavian_'),
          ('acknowledgments', 'ACKNOWLEDGMENTS\n', 'THE PUBLISHERS.'),
          ('contents', 'CONTENTS\n\n\n', '"Children\'s Houses"                 376'),
          ('illustration_list', 'ILLUSTRATIONS\n\n\n  Dr. Montessori giving', 'School at Tarrytown, N. Y.                                       349'),
          # Henry W. Holmes's critical Introduction, signed and dated (rule 7; the brief).
          ('introduction', 'INTRODUCTION\n\n\nAn audience already', '  February 22, 1912.'),
          # Two chapter epigraphs, each with its attribution (rule 7; Darwin's, Kant's and Hobbes's precedent).
          ('epigraph', '"Let all thy words be counted."', '_Dante, Inf., canto_ X.'),
          ('epigraph', '"... To lead the child from the education of the senses to ideas."', '_Edward Seguin._'),
          ('end_mark', 'THE END', 'THE END'),
          ('producer_line', "End of Project Gutenberg's The Montessori Method", None)],
    PA: [('producer_line', 'Produced by Richard Tonsing, Alicia Williams, Brenda Lewis',
          'project.)'),
         ('title_page', 'PEDAGOGICAL ANTHROPOLOGY\n\n[Illustration: Maria Montessori]', 'THE.MAPLE.PRESS.YORK.PA.'),
         ('contents', 'CONTENTS\n\n\n  (_The figures in parenthesis', 'B. INDEX OF SUBJECTS(503).'),
         # Every note body, gathered at the end of the Introduction and of Chapters I, II, V, VI and X (rule 2).
         ('notes_section', 'FOOTNOTES:\n\n[1] From a work by E. MORSELLI', 'VALLARDI, 1906.'),
         ('notes_section', 'FOOTNOTES:\n\n[4] See further', '[35] LIVI: _Antropometria_.'),
         ('notes_section', 'FOOTNOTES:\n\n[36]', '(The Expression of\nThought).'),
         ('notes_section', 'FOOTNOTES:\n\n[47]', 'examples occur in favor of each of these views.'),
         ('notes_section', 'FOOTNOTES:\n\n[48]', 'conditions and to degeneration_.'),
         ('notes_section', 'FOOTNOTES:\n\n[49]', '[51] Limit, in the mathematical sense.'),
         # The translator's three bracketed notes, each closed by a note marker whose note reads "Translator's
         # note." (rules 1, 2).
         ('translator_note', '[and in this\nrespect English', 'scarcely more fortunate[7]]'),
         ('translator_note', '[and\nin English by the word _form_[8]]', '[and\nin English by the word _form_[8]]'),
         ('translator_note', '[victims of child-labour', 'mines below.[18]]'),
         # Two topic lists printed under section headings of Chapter I, as a chapter synopsis (rule 15; Darwin's
         # precedent: synopses stripped).
         # The source line naming an English translation under her Dante quotation (rule 1; verifier round 2, R1).
         ('translator_note', "(DANTE, _Longfellow's Translation_.)", "(DANTE, _Longfellow's Translation_.)"),
         ('synopsis', 'The Form.--Fundamental Cannons regarding the Form.', 'in relation to Race, Sex, and\n      Age.'),
         ('synopsis', 'Abnormal types of stature in their relation to moral', 'classes: Nanism and gigantism.'),
         # Chapter IX: forms and pieces by other hands, each a separate piece with its own heading and attribution
         # (rules 5, 7): Pastorello's chart; the New York Juvenile Asylum's form; Sante de Sanctis's questions;
         # Seguin's "Monographic Picture"; Sergi's chart; the Commune of Bologna's chart; the Bicetre history.
         ('other_author', '       INQUIRY INTO ANTECEDENTS IN PASTORELLO', 'FAMILY HABITS, ECCENTRICITIES AND VICES\n  ' + '.' * 70),
         ('other_author', 'NEW YORK JUVENILE ASYLUM', '  Special notes\n  -------------------------'),
         ('other_author', '   1. What is your name?', '  40. Do you know the meaning of rewards and punishments?'),
         ('other_author', 'MONOGRAPHIC PICTURE (_Seguin_)', 'time of examination.'),
         ('other_author', 'BIOGRAPHICAL CHART FOR SCHOOLS (SERGI)\n                   TABLE I.', '20. Unusual incidental occurrences.\n  ----------------------------------------------------------------------'),
         ('other_author', 'Biographic chart for elementary schools:', 'THE MASTER'),
         ('other_author', 'SUMMARY OF THE BIOGRAPHIC HISTORY OF AN IDIOT BOY', '|  5 |  5 |  6 |  6\n  -----------------------------------------------------------------------'),
         # The appendix: tables of mean proportions and for calculating the indices (the brief).
         ('appendix', 'TABLES SUMMARIZING\n', '|24 1|24 0|23 9|23 8|23 6|23 5|23 4\n  ' + '-' * 80),
         ('index', 'INDEX\n\n\n(_A.--Names_)', 'Wrinkles, anomalies of, 329\n    precocity of, 326, 329'),
         ('transcribers_note', "  Transcriber's Notes:\n\n\n  Simple spelling", None)],
    HB: [('producer_line', 'Produced by Alicia Williams, Dan Horwood and the Online',
          'material from the Google Print project.)'),
         ('title_page', "DR. MONTESSORI'S\n                 OWN HANDBOOK", 'FASC May, 1914'),
         ('contents', 'CONTENTS\n\n\n', 'MORAL FACTORS                                                     114'),
         ('illustration_list', 'ILLUSTRATIONS\n\n\n Dr. Maria Montessori', '42.  Arithmetic Frame                                             110'),
         # A caption heading over the group of Figs. 33-38 (the brief: every caption).
         ('caption', 'DIDACTIC MATERIAL FOR MUSICAL READING.', 'DIDACTIC MATERIAL FOR MUSICAL READING.'),
         # Her two notes, each between the producer's rules of hyphens (rule 2).
         ('note', '-----\n\n  [A] The single staff', 'utilized in the Perlasca method.\n\n-----'),
         ('note', '-----\n\n  [B] See the chapters', 'my larger works.\n\n-----'),
         # The source line naming an English translation under her Dante quotation (rule 1; verifier round 2, R1).
         ('translator_note', '(Dante, trans. Longfellow.)', '(Dante, trans. Longfellow.)'),
         ('end_mark', 'THE END', 'THE END'),
         ('transcribers_note', "Transcriber's Note:", None)],
    SA: [('producer_line', 'Produced by Alicia Williams, David T. Jones and the Online',
          'material from the Google Print project.)'),
         ('title_page', '_THE\nADVANCED MONTESSORI METHOD_', 'Printed in the U.S.A.'),
         ('contents', 'CONTENTS\n\n\nCHAPTER I', 'Some original observations by Dr. Montessori'),
         # Diagram titles printed over the figures of Chapter III (the brief: every caption; rule 15).
         ('caption', 'PRIMITIVE CURVE OF ORDERED WORK\n\nThis is', 'PRIMITIVE CURVE OF ORDERED WORK'),
         # "INDIVIDUAL DIFFERENCES" stands over this caption with no prose of its own beneath it: the diagram's title
         # (rules 5, 15; design chat, P10-F25_04).
         ('caption', 'INDIVIDUAL DIFFERENCES\n\nSTAGE PRECEDING THE EVOLUTION OF ORDER', 'STAGE PRECEDING THE EVOLUTION OF ORDER'),
         ('caption', 'CURVE OF WORK\n\nOF A VERY POOR CHILD', 'NEGLECTED BY ITS PARENTS, AND VERY\nTURBULENT')],
}

# ───────────────────────── Units ─────────────────────────
# Each unit: (unit id, division, date, basis key, heads, title note). heads: the heading paragraphs that open it,
# in order, each a literal alone on its lines, as 'literal' or (category, literal) for a dedication (rule 6).
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI', 'XVII',
         'XVIII', 'XIX', 'XX', 'XXI', 'XXII']
MET_CHAPTERS = [
    ('A CRITICAL CONSIDERATION OF THE NEW PEDAGOGY IN ITS RELATION TO MODERN\nSCIENCE',
     'A Critical Consideration of the New Pedagogy in Its Relation to Modern Science'),
    ('HISTORY OF METHODS', 'History of Methods'),
    ('INAGURAL ADDRESS DELIVERED ON THE OCCASION OF THE OPENING OF ONE OF THE\n"CHILDREN\'S HOUSES"',
     'Inagural Address Delivered on the Occasion of the Opening of One of the "Children\'s Houses"'),  # as printed
    ('PEDAGOGICAL METHODS USED IN THE "CHILDREN\'S HOUSES"', 'Pedagogical Methods Used in the "Children\'s Houses"'),
    ('DISCIPLINE', 'Discipline'), ('HOW THE LESSONS SHOULD BE GIVEN', 'How the Lessons Should Be Given'),
    ('EXERCISES OF PRACTICAL LIFE', 'Exercises of Practical Life'),
    ("REFECTION--THE CHILD'S DIET", "Refection: The Child's Diet"),
    ('MUSCULAR EDUCATION--GYMNASTICS', 'Muscular Education: Gymnastics'),
    ('NATURE IN EDUCATION--AGRICULTURAL LABOUR: CULTURE OF PLANTS AND ANIMALS',
     'Nature in Education: Agricultural Labour; Culture of Plants and Animals'),
    ("MANUAL LABOUR--THE POTTER'S ART AND BUILDING", "Manual Labour: The Potter's Art and Building"),
    ('EDUCATION OF THE SENSES', 'Education of the Senses'),
    ('EDUCATION OF THE SENSES AND ILLUSTRATIONS OF THE DIDACTIC MATERIAL:\nGENERAL SENSIBILITY; THE TACTILE, THERMIC, '
     'BARIC, AND STEREOGNOSTIC\nSENSES',
     'Education of the Senses and Illustrations of the Didactic Material: General Sensibility; the Tactile, Thermic, '
     'Baric, and Stereognostic Senses'),
    ('GENERAL NOTES ON THE EDUCATION OF THE SENSES', 'General Notes on the Education of the Senses'),
    ('INTELLECTUAL EDUCATION', 'Intellectual Education'),
    ('METHODS FOR THE TEACHING OF READING AND WRITING', 'Methods for the Teaching of Reading and Writing'),
    ('DESCRIPTION OF THE METHOD AND DIDACTIC MATERIAL USED', 'Description of the Method and Didactic Material Used'),
    ('LANGUAGE IN CHILDHOOD', 'Language in Childhood'),
    ('TEACHING OF NUMERATION; INTRODUCTION TO ARITHMETIC', 'Teaching of Numeration; Introduction to Arithmetic'),
    ('SEQUENCE OF EXERCISES', 'Sequence of Exercises'), ('GENERAL REVIEW OF DISCIPLINE', 'General Review of Discipline'),
    ('CONCLUSIONS AND IMPRESSIONS', 'Conclusions and Impressions')]
PA_CHAPTERS = [  # (chapter heading, title) for Chapters III-X; I and II are split below
    ('THE THORAX', 'The Thorax'), ('THE PELVIS', 'The Pelvis'), ('THE LIMBS', 'The Limbs'),
    ('THE SKIN AND THE PIGMENTS', 'The Skin and the Pigments'), ('TECHNICAL PART', 'Technical Part'),
    ('STATISTICAL METHODOLOGY', 'Statistical Methodology'),
    ('BIOGRAPHICAL HISTORY OF THE PUPIL AND HIS ANTECEDENTS', 'Biographical History of the Pupil and His Antecedents'),
    ('THE APPLICATION OF BIOMETRY TO ANTHROPOLOGY FOR THE PURPOSE OF\nDETERMINING THE MEDIAL MEN',
     'The Application of Biometry to Anthropology for the Purpose of Determining the Medial Men')]
HB_SECTIONS = [  # (heading, title): the contents' titles; the first section is headed by the half-title
    ("DR. MONTESSORI'S OWN HANDBOOK", 'Introductory Remarks'), ('A "CHILDREN\'S HOUSE"', 'A "Children\'s House"'),
    ('THE METHOD', 'The Method'), ('MOTOR EDUCATION', 'Motor Education'), ('SENSORY EDUCATION', 'Sensory Education'),
    ('LANGUAGE AND KNOWLEDGE OF THE WORLD', 'Language and Knowledge of the World'), ('FREEDOM', 'Freedom'),
    ('WRITING', 'Writing'), ('THE READING OF MUSIC', 'The Reading of Music'), ('ARITHMETIC', 'Arithmetic'),
    ('MORAL FACTORS', 'Moral Factors')]
SA_CHAPTERS = [("A SURVEY OF THE CHILD'S LIFE", "A Survey of the Child's Life"),
               ('A SURVEY OF MODERN EDUCATION', 'A Survey of Modern Education'),
               ('MY CONTRIBUTION TO EXPERIMENTAL SCIENCE', 'My Contribution to Experimental Science'),
               ('THE PREPARATION OF THE TEACHER', 'The Preparation of the Teacher'), ('ENVIRONMENT', 'Environment'),
               ('ATTENTION', 'Attention'), ('WILL', 'Will'), ('INTELLIGENCE', 'Intelligence')]

DEDICATION = {
    MET: ("_I place at the beginning of this volume, now appearing in the\n  United States, her fatherland, the dear name "
          "of_\n\n    _ALICE HALLGARTEN_\n\n  _of New York, who by her marriage to Baron Leopold Franchetti\n  became by "
          "choice our compatriot._\n\n  _Ever a firm believer in the principles underlying the Case dei\n  Bambini, she, "
          "with her husband, forwarded the publication of\n  this book in Italy, and, throughout the last years of her "
          "short\n  life, greatly desired the English translation which should\n  introduce to the land of her birth the "
          "work so near her heart._\n\n  _To her memory I dedicate this book, whose pages, like an\n  ever-living flower, "
          "perpetuate the recollection of her\n  beneficence._"),
    PA: ('TO\n                               MY MOTHER\n                           RENILDE STOPPANI\n'
         '                             AND MY FATHER\n                         ALESSANDRO MONTESSORI\n'
         '            ON THE OCCASION OF THE FORTY-FIFTH ANNIVERSARY\n               OF THEIR UNCLOUDED UNION, I '
         'DEDICATE THIS\n                 BOOK, FRUIT OF THE SPIRIT OF LOVE AND\n                      CONTENTMENT WITH '
         'WHICH THEY\n                           HAVE INSPIRED ME'),
    HB: ('TO MY DEAR FRIEND\n\n             DONNA MARIA MARAINI\n        MARCHIONESS GUERRIERI-GONZAGA\n\n'
         '                     WHO\n         DEVOTEDLY AND WITH SACRIFICE\n            HAS GENEROUSLY UPHELD\n'
         '  THIS WORK OF EDUCATION BROUGHT TO BIRTH IN\n             OUR BELOVED COUNTRY\n                 BUT OFFERED\n'
         '         TO THE CHILDREN OF HUMANITY'),
}
DEDICATION_NOTE = {
    MET: 'dedicated "To her memory", Alice Hallgarten (Baroness Franchetti)',
    PA: 'dedicated to her mother Renilde Stoppani and her father Alessandro Montessori',
    HB: 'dedicated "To my dear friend Donna Maria Maraini, Marchioness Guerrieri-Gonzaga"',
}


def build_units():
    units = {MET: [('mm-met-preface', 'Preface to the American Edition', '1912', 'met-preface',
                    [('dedication', DEDICATION[MET]), 'PREFACE TO THE AMERICAN EDITION'], DEDICATION_NOTE[MET])],
             PA: [], HB: [], SA: []}
    for i, (head, title) in enumerate(MET_CHAPTERS):
        heads = ([] if i else ['THE MONTESSORI METHOD']) + [f'CHAPTER {ROMAN[i]}' + ('.' if i == 4 else ''), head]
        # Ch. XX and XXI say they were written after the Italian edition: 1912 (rule 13; design chat, P10-F25_04).
        american = i + 1 in (20, 21)
        units[MET].append((f'mm-met-c{i + 1:02d}', f'Ch. {ROMAN[i]}, {title}', '1912' if american else '1909',
                           'met-american' if american else 'met', heads, None))
    units[PA] = [
        ('mm-pa-preface', 'Preface', '1910', 'pa-preface', [('dedication', DEDICATION[PA]), 'PREFACE'], DEDICATION_NOTE[PA]),
        ('mm-pa-intro', 'Introduction, The Modern Tendencies of Anthropology and the Relation That They Bear to Pedagogy',
         '1910', 'pa', ['INTRODUCTION', 'THE MODERN TENDENCIES OF ANTHROPOLOGY AND THE RELATION THAT THEY BEAR\nTO PEDAGOGY'],
         None),
        # Chapter I, split at the three divisions her contents and text name (the brief: by size, at her own breaks).
        ('mm-pa-c01a', 'Ch. I, Certain Principles of General Biology', '1910', 'pa',
         ['CHAPTER I', 'CERTAIN PRINCIPLES OF GENERAL BIOLOGY'], None),
        ('mm-pa-c01b', 'Ch. I, Certain Principles of General Biology: Form and Types of Stature', '1910', 'pa',
         ['FORM AND TYPES OF STATURE'], None),
        ('mm-pa-c01c', 'Ch. I, Certain Principles of General Biology: The Stature', '1910', 'pa', ['THE STATURE'], None),
        ('mm-pa-c01d', 'Ch. I, Certain Principles of General Biology: Weight', '1910', 'pa', ['=WEIGHT='], None),
        # Chapter II, split at her heading nearest its middle, where the cranium gives way to the face.
        ('mm-pa-c02a', 'Ch. II, Craniology', '1910', 'pa', ['CHAPTER II', 'CRANIOLOGY'], None),
        ('mm-pa-c02b', 'Ch. II, Craniology: Face and Visage', '1910', 'pa', ['FACE AND VISAGE'], None)]
    for i, (head, title) in enumerate(PA_CHAPTERS, 3):
        units[PA].append((f'mm-pa-c{i:02d}', f'Ch. {ROMAN[i - 1]}, {title}', '1910', 'pa',
                          [f'CHAPTER {ROMAN[i - 1]}', head], None))
    units[HB] = [('mm-hb-note', 'Note by the Author', '1914', 'hb', [('dedication', DEDICATION[HB]), 'NOTE BY THE AUTHOR'],
                  DEDICATION_NOTE[HB]),
                 ('mm-hb-preface', 'Preface', '1914', 'hb', ['PREFACE'], None)]
    for i, (head, title) in enumerate(HB_SECTIONS, 1):
        units[HB].append((f'mm-hb-s{i:02d}', title, '1914', 'hb', [head], None))
    for i, (head, title) in enumerate(SA_CHAPTERS):
        heads = (['SPONTANEOUS ACTIVITY\nIN EDUCATION'] if i == 0 else []) + [ROMAN[i], head]
        units[SA].append((f'mm-sa-c{i + 1:02d}', f'Ch. {ROMAN[i]}, {title}', '1916', 'sa', heads, None))
    # Chapter IX, split at her only heading inside it (the brief: by size, at her own breaks).
    units[SA] += [('mm-sa-c09a', 'Ch. IX, Imagination', '1916', 'sa', ['IX', 'IMAGINATION'], None),
                  ('mm-sa-c09b', 'Ch. IX, Imagination: The Moral Question', '1916', 'sa', ['THE MORAL QUESTION'], None)]
    return units


UNITS = build_units()
TOTAL_UNITS = {MET: 23, PA: 16, HB: 13, SA: 10}

# ───────────────────────── Tables and lists of numbers (rule 5) ─────────────────────────
# Each by (first literal, last literal), from its first character to its last: every table, chart, blank form, list of
# numbers and multi-line calculation, with the caption printed over it. One-line symbolic formulas in her prose stay
# (rule 1; James's precedent): they are not tables.
TABLES = {
    MET: [
        ('=======================================================', '|\n  ---------++----------+---------+----------+---------------'),
        ('======================================================\n            ', '-+----------+----------+----------+----------'),
        ('_Number_ ___', '_\n    _______________________________________________________________\n    _______________________________________________________________\n    _______________________________________________________________'),
        ('_o_  _e_  _a', 'i_       _u_'),
        ('o  o  o  o  o ', '                     X XX'),
        ('9 + 1 = 10\n ', '  6 + 4 = 10'),
        ('10 - 4 = 6\n ', '  10 - 1 = 9'),
        ('2 x 2 = 4   ', '   4 / 2 = 2'),
        ('2      4    ', '      |      |      |  X  X|X'),
        ('A        B\n ', '|\n  +----+   +----+'),
        ('+----+\n  | 10 |\n', '0 |\n  +----+'),
    ],
    PA: [
        ('pollen grains (', '  _R Y_\n                             "    "       green      "       _R g_\n                         angular  "       yellow     "       _a Y_\n                             "    "       green      "       _a g_'),
        ('_R Y - R Y =', '- a g = a g_'),
        ('_R Y | R Y_\n                 _R Y', ' _R g | a g_'),
        ('_R Y_    9 t', ' 16 =  6.25%'),
        ('Results of e', '       6.25%'),
        ('{ Exclusive.', 'termingling.'),
        ('---------------------------------------------------------------------\n  M', ')\n  ---------------------------------------------------------------------'),
        ('-------------------------------------------------------\n  S', '.7\n  ------------------------------------------------------------'),
        ('-------------------------------------------------------------------\n                |', '20\n  -------------------------------------------------------------------'),
        ('TYPES OF STATURE AC', '2\n  ---------+--+--+--+--+--+--+--+--+--+--+--+--+--+--+--+--+---'),
        ('RATIO OF SIT', '52\n  -------------------------------------------------------------'),
        ('PROPORTION B', ' --\n  -----------------------------------------------------------------'),
        ('SITTING STATURE\n', '     |   --\n  ---------------------------------------------------'),
        ('----------------------------------------------------------------------\n  Bio', '|                 |\n  ----------------------------------------------------------------------'),
        ('SYNOPTIC CHART\n\n  T', '\\ Gigantism.'),
        ('-------------------------------------------------------------------------\n          |', '-|--------------------------------------------------------'),
        ('STATURE OF I', '.\n  -----------------------+-------------------------+--------------------'),
        ('GROWTH IN LE', '1\n  --------------+-------------------+-----------------'),
        ("SANDLER'S FI", '9\n  -----------------------------------------------------------------------'),
        ('----------+---------------------\n   ', '6\n  ----------+----------+----------'),
        ('-----------------------------------------------------------------\n     S', '7\n  -----+----+----+----+----+----+----+----+----+----+----+----+----'),
        ('-----------------------------------------------------------------\n       A', '9 |\n  -----------------------------------------------------------------'),
        ('LIVI: 256,16', '.9\n  -------------------------------------------------'),
        ('---------------------------------------------------\n  Age in years ', '  7\n  ---------------------------------------------------'),
        ('Years       ', '  17   9   5'),
        ('--------------+-----------------+-------------------------\n  D', '0\n  --------------+-----------------+-------------------------'),
        ('----------+-------+-------------', '8\n  ----------+-------+--------+-------+---------+------+------+------'),
        ('MONTHLY AVER', '8\n  ---------+---------+----------+-----+------+------------'),
        ('-----------------------------\n     Age    |S', '53\n  -----------------------------'),
        ('---------------------------------------+', '.\n  -------------------+-------------------+------------------------------'),
        ('--------------------------------------------------\n       Age     |', '.4\n  --------------------------------------------------'),
        ('Varieties  {', '   {Rachitis'),
        ('-------------------------\n          S', '97\n  -------------------------'),
        ('------------------------------------------\n        W', '00\n  ------------------------------------'),
        ('---------------------------------------------------\n          I', ' --   |  --   |   --\n  ---------------------------------------------------'),
        ('BIO-PHYSIOLO', '.6\n  ------------------------------------------------------------------'),
        ('CEPHALIC INDEX.', '1 and above.'),
        ('BROCA:\n     ', 'abrachycephalics.'),
        ('75          ', 'cs     ultra'),
        ('Piedmont            ', '        77.5'),
        ('CEPHALIC INDEX ', '40\n  --------------------------------------------------------------------'),
        ('CEPHALIC INDEX\n\n  -', '-\n  ---------------------------------------------------'),
        ('WEIGHT OF THE BRAIN ', '60 |   1,250'),
        ("MASSINI'S FI", '  | 19 }  63'),
        ('RELATION BET', '40\n  -----------------------------------------------------------'),
        ('RHYTHM OF GR', '2\n  -------------------------------------------------------------------------'),
        ('THE GROWTH O', '90.8\n  --------------------------------------------------'),
        ('MEAN WEIGHT ', '326 |  1,203'),
        ('NORMAL EXTRE', '49\n  -----------------------------------------------------------'),
        ('Weight of the brain     Cranial capacity in\n        in grams             cubic centimetres\n\n         1,4', '       1,147'),
        ('MEAN AVERAGE', '8\n  -----------------------------------------------------------------------------'),
        ('INCREASE OF ', '|\n  ---------------------------------------------------------------------------'),
        ('FRONTAL INDE', '.7\n  ------------------------------------------'),
        ('INCREASE IN THE C', '27\n  -------------------------------------------------------------------------'),
        ('ANNUAL INCRE', '  1\n  ---------------------------------------------------------'),
        ('CRANIAL MEASUREMENTS A', '.0\n  --------------------------------------------------------------------------'),
        ('DEVELOPMENT OF THE STATURE AND OF THE CEPHALIC PERIMETER\n                 F', '62\n  ------------------------------------------------------------'),
        ('INDIVIDUAL VARIATIONS\n', '8).\n  --------------------------------------------------------------'),
        ('Europeans   ', ',350 cu. cm.'),
        ('Macrocephali', 'cm. downward'),
        ('CRANIAL MEASUREMENTS (', '1\n  ------------+-----------+--------+-------+-----------+--------+-------'),
        ('{ in the bes', '1488 cu. cm.'),
        ('CIRCUMFERENCE OF THE H', '4\n  -------------------+---------+---------------+---------'),
        ('Stature and weight o', '        52.6'),
        ('_Cranium:fac', '        1:20'),
        ('FACIAL MEASUREMENTS\n', '.\n  ------------------------+-----------+----------+-----------'),
        ('PROPORTION OF LENGTH OF NECK TO THE S', '0 10     10 10     10 10'),
        ('PROPORTION OF LENGTH OF NECK TO THE T', '5      35  34'),
        ('_Residual ai', '1670 cu. cm.'),
        ('--------------------------------------------------------------------\n                 P', ')\n  --------------------------------------------------------------------'),
        ('SYNOPTIC CHART\n\n   ', '     \\ cleft'),
        ('2--2      1--1     2--2\n', 's  premolars'),
        ('2--2      1--1     2--2     3--3\n', 'olar  molars'),
        ('2--2      1--1     2--2    2--2\n  -', 'molar molars'),
        ('INDIVIDUAL N', '        |\n  +---------+---------+--------+----------+---------+--------+----------+'),
        ('+---------+---------------------+-------------------+\n  |A', '3        |\n  +---------+---------------------+-------------------+'),
        ('FREQUENCY OF', '        37.5'),
        ('----------------------------------------------------------------------------\n  O', '   1  |   30'),
        ('TABLE OF THE', '.                      |\n  ---------------+---------------------------+--------------------------'),
        ('/ men              1.2', 'd below 1.05'),
        ('Arabs       ', 'ers    124.7'),
        ('Leptoprosopics        62', '66 and above'),
        ('Leptoprosopics        67', '71 and above'),
        ('9, 10, 11, 1', '0, 11, 12, 8'),
        ('(9+10+11+12+', '12+8)/5 = 10'),
        ('9 10 11 12 8', '          10'),
        ('(1+0+1+2+2)/', 'an average error'),
        ('MEAN STATURE', '.9\n  -------------------------------'),
        ('-----------------------------------------------\n    Stature in m', '10\n  ------------------------------------------------'),
        ('------------------------------------------------\n    S', '  1\n  ------------------------------------------------'),
        ('1          1', '           1         1'),
        ('(_a_+_b_)^{_', '     _b_^{n}'),
        ('(_a_+_b_)^{10} = _a_^{10}+10x_a_^{9}_b_+\n                       ', '   _b_^{10}.'),
        ('(_a_+_b_)^{10} = _a_^{10}+10x_a_^{9}_b_+\n                      (', '9}+_b_^{10}.'),
        ('10\n   45\n  1', '\n   45\n   10'),
        ('anamnesis:\n\n', 's schooling.'),
        ('FIRST DENTIT', '|          |\n  -------------------------------------------------------------'),
        ('YEAR 190....', '|\n  --------------------------------------------------------------------------'),
        ('_Grandfather', '\n  (obscene)'),
        ('Convicted of crimes against p', 'ties     135'),
        ('Nervous     ', 's                                 700'),
        ('Humiliating ', '                                           1\n  Spirit of contradiction                                             1'),
        ('Soiling the ', 's                               1'),
        ('ANTHROPOLOGICAL F', 'S..................................................................'),
    ],
    HB: [],
    SA: [
        ('Mathematics ', '          77'),
    ],
}

# ───────────────────────── Notes (rule 2) ─────────────────────────
# Markers: "[n]" (and pg46643's one "[A]", pg29635's "[A]" and "[B]"). Bodies: pg39863, indented paragraphs opening
# "[n]" ('line'); pg24727, "[Footnote n: ...]" to the balanced "]" ('footnote'); pg46643 and pg29635, in the literal
# strips above.
NOTE_MARK = {MET: re.compile(r'\[\d+\]'), PA: re.compile(r'\[(?:\d+|A)\]'), HB: re.compile(r'\[[AB]\]'),
             SA: re.compile(r'\[\d+\]')}
NOTE_STYLE = {MET: 'line', PA: None, HB: None, SA: 'footnote'}
NOTE_LINE = re.compile(r'(?m)^[ \t]*\[\d+\]')
FOOTNOTE = re.compile(r'\[Footnote')
# The markers found outside other strips, in order, as printed (a marker inside a stripped table or translator's note
# goes with it).
MARKER_SEQUENCE = {
    MET: [str(k) for k in range(1, 16) if k not in (8, 9)],
    PA: ['1', 'A'] + [str(k) for k in range(2, 52) if k not in (7, 8, 18, 39, 41)],  # 7, 8, 18: in the translator's
    # notes; 39 and 41: in stripped tables and their captions
    HB: ['B'],  # [A] is printed inside the caption of Fig. 32 and goes with the figure
    SA: [str(k) for k in range(1, 11)],
}
NOTES_EXPECTED = {MET: (13, 15), PA: (47, 0), HB: (1, 0), SA: (10, 10)}  # (markers, bodies outside literal strips)

# ───────────────────────── Shapes stripped wherever found ─────────────────────────
ASTERISKS = re.compile(r'(?m)^[ \t]*\*(?:[ \t]+\*){4}[ \t]*$')   # section breaks set as asterisks (rule 9)
# The producer's bold marks: an "=" against a word. " = " is an equals sign, and so is an "=" before a number, with or
# without a space ("Index at two years=63", "(= 1/250 inch)", "_AB'_= 184", pg46643): six of them, kept (verifier
# round 2, T1).
BOLD_MARK = re.compile(r'(?<!\s)=(?!\s?\d)|=(?![\s\d])')
ILLUSTRATION = re.compile(r'\[Illustrations?[:\]]')             # figures and their captions (brief)
SHAPE_FILES = {'asterisks': (PA, HB, SA), 'bold_mark': (PA, SA), 'illustration': (MET, PA, HB, SA)}
# pg24727: the source lines under her verse quotations that name an English translation ("(Carey's translation of
# Dante's _Inferno_, Canto V.)", Rossetti's once): the English edition's, not hers (rule 1; verifier round 1, T1).
# "(Guinizelli, 1300.)" names no translation and stays.
TRANSLATION_SOURCE = re.compile(r"\((?:Carey's|Rossetti's) translation[^()]*\)")
TRANSLATION_SOURCES = {SA: 8}

# ───────────────────────── Run-in titles kept in the text (rule 3) ─────────────────────────
# A run-in title opening a paragraph: the producer's bold (=...=, one span or several), with the punctuation printed
# after it; or her italic subhead (_..._, one span or several) closed by "--" or, after a full stop inside the marks,
# by a space before a capital. The bold marks are stripped (rule 9); the italic marks stay (rule 10). The title becomes
# the first line of its paragraph, its text on the next.
BOLD_RUNIN = re.compile(r"=[^=]+=(?:[ \t\n]*=[^=]+=)*(?:[.,;:!?]?-{2,}|[.,;:!?)]+(?=\s))?")
ITALIC_RUNIN = re.compile(r"_[^_]+_(?:[ \t\n]?_[^_]+_)*(?:[.:?!]?-{2,}|(?<=[.?!]_)(?= [A-Z\"]))")
# An italic label is a subhead only where it names one: a bare enumerator (_a._, _First._, _3._) stays inline, and so
# does a label printed more than once in its unit (_Didactic Material._, _Exercises._): a recurring label, not a
# title, which the kit's title check could not pin once. pg24727's italic labels all belong to the lessons she quotes
# in Chapter II (the candle lesson, the prize lesson and its dialogue): none is a subhead of hers, so none is taken.
ENUMERATOR = re.compile(r"_(?:[a-z]|[IVX]+|\d+|First|Second|Third|Fourth|Fifth|Sixth)\._(?:--)?")
ITALIC_FILES = (MET, PA, HB)

# ───────────────────────── Her headings inside a unit, kept as lines (rule 3) ─────────────────────────
# Per unit, in order: each heading paragraph of hers inside the unit, flattened, as it stands in the kept text. Each is
# joined to the paragraph after it by one line break (consecutive ones, and a run-in title opening that paragraph,
# share the line, separated by a space).
SECTION_LINES = {
    'mm-met-c03': ['RULES AND REGULATIONS OF THE "CHILDREN\'S HOUSES"'],
    'mm-met-c04': ['ANTHROPOLOGICAL CONSIDERATION', 'ENVIRONMENT: SCHOOLROOM FURNISHINGS'],
    'mm-met-c05': ['INDEPENDENCE', 'ABOLITION OF PRIZES AND OF EXTERNAL FORMS OF PUNISHMENT',
                   'THE BIOLOGICAL CONCEPT OF LIBERTY IN PEDAGOGY'],
    'mm-met-c06': ['CHARACTERISTICS OF THE INDIVIDUAL LESSONS:--CONCISENESS, SIMPLICITY, OBJECTIVITY'],
    'mm-met-c07': ['PROPOSED WINTER SCHEDULE OF HOURS IN THE "CHILDREN\'S HOUSES"'],
    'mm-met-c08': ['DISTRIBUTION OF THE MEALS'],
    'mm-met-c09': ['FREE GYMNASTICS', 'EDUCATIONAL GYMNASTICS', 'RESPIRATORY GYMNASTICS'],
    'mm-met-c13': ['EDUCATION OF THE STEREOGNOSTIC SENSE', 'EDUCATION OF THE SENSES OF TASTE AND SMELL',
                   'EDUCATION OF THE SENSE OF VISION', '_I. Differential Visual Perception of Dimensions_',
                   '_II. Differential Visual Perception of Form and Visual-tactile-muscular Perception_',
                   '_III. Differential Visual Perception of Colours:--Education of the Chromatic Sense_',
                   'EXERCISE FOR THE DISCRIMINATION OF SOUNDS', '_Musical Education_', '_Tests for Acuteness of Hearing_',
                   '_A Lesson in Silence_'],
    'mm-met-c15': ['GAMES OF THE BLIND',
                   'APPLICATION OF THE EDUCATION OF THE VISUAL SENSE TO THE OBSERVATION OF THE ENVIRONMENT',
                   '_Method of Using the Didactic Material_', '_Free Plastic Work_',
                   '_Geometric Analysis of Figures; Sides, Angles, Centre, Base_', '_Exercises in the Chromatic Sense_'],
    'mm-met-c17': ['FIRST PERIOD: EXERCISE TENDING TO DEVELOP THE MUSCULAR MECHANISM NECESSARY IN HOLDING AND USING THE '
                   'INSTRUMENT IN WRITING',
                   'SECOND PERIOD: EXERCISES TENDING TO ESTABLISH THE VISUAL-MUSCULAR IMAGE OF THE ALPHABETICAL SIGNS, AND '
                   'TO ESTABLISH THE MUSCULAR MEMORY OF THE MOVEMENTS NECESSARY TO WRITING',
                   'THIRD PERIOD: EXERCISES FOR THE COMPOSITION OF WORDS', 'READING'],
    'mm-met-c18': ['DEFECTS OF LANGUAGE DUE TO LACK OF EDUCATION'],
    'mm-met-c19': ['THE NUMBERS AS REPRESENTED BY THE GRAPHIC SIGNS', 'EXERCISES FOR THE MEMORY OF NUMBERS',
                   'ADDITION AND SUBTRACTION FROM ONE TO TWENTY: MULTIPLICATION AND DIVISION',
                   'LESSONS ON DECIMALS: ARITHMETICAL CALCULATIONS BEYOND TEN'],
    'mm-met-c20': ['SEQUENCE AND GRADES IN THE PRESENTATION OF MATERIAL AND IN THE EXERCISES', '_First Grade_',
                   '_Second Grade_', '_Third Grade_', '_Fourth Grade_', '_Fifth Grade_'],
    'mm-pa-intro': ['HUMAN HYGIENE', 'THE METHOD', 'THE METHOD TO BE FOLLOWED IN THESE LECTURES',
                    'THE LIMITS OF PEDAGOGICAL ANTHROPOLOGY'],
    'mm-pa-c01a': ['THE MATERIAL SUBSTRATUM OF LIFE THE SYNTHETIC CONCEPT OF THE INDIVIDUAL IN BIOLOGY',
                   'THE FORMATION OF MULTICELLULAR ORGANISMS'],
    'mm-pa-c01b': ['CANONS OF FORM', 'ABNORMAL TYPES OF STATURE AND GENERAL PRINCIPLES OF BIOLOGICAL ETHICS',
                   "ABNORMAL TYPES ACCORDING TO DE GIOVANNI'S THEORY", 'TYPES OF STATURE IN CRIMINALS',
                   'TYPES OF NON-VIOLENT CRIMINALS (_Parasites_)',
                   'TYPES OF VIOLENT CRIMINALS (_Assault_, _Mayhem_, _Homicide_)',
                   'EXTREME OR INFANTILE TYPES, NANISM AND GIGANTISM, EXTRA-SOCIAL TYPES', 'SUMMARY OF THE TYPES OF STATURE',
                   'SUMMARY OF THE SCIENTIFIC PRINCIPLES ILLUSTRATED IN THE COURSE OF OUR DISCUSSION'],
    'mm-pa-c01c': ['VARIATIONS IN STATURE THROUGH THE DIFFERENT AGES',
                   'VARIATIONS IN STATURE DUE TO MECHANICAL CAUSES OF ADAPTATION TO ENVIRONMENT',
                   'VARIATIONS DUE TO ADAPTATION IN CONNECTION WITH CAUSES OF VARIOUS KINDS--SOCIAL, PHYSIOLOGICAL, '
                   'PHYSICAL, PSYCHIC, PATHOLOGICAL, ETC.',
                   'PHYSICAL CONDITIONS--HEAT, LIGHT, ELECTRICITY', 'SUMMARY OF STATURE',
                   'SUMMARY OF THE SCIENTIFIC PRINCIPLES ILLUSTRATED IN THE COURSE OF THE EXPOSITION OF OUR SUBJECT'],
    'mm-pa-c02a': ['HEAD AND CRANIUM', 'NORMAL FORMS OF THE CRANIUM', 'THE CEPHALIC INDEX', 'THE VOLUME OF THE CRANIUM'],
    'mm-pa-c02b': ['THE NORMAL VISAGE', 'THE NECK'],
    'mm-pa-c05': ['THE HAND'],
    'mm-pa-c06': ['MORPHOLOGICAL ANALYSIS OF CERTAIN ORGANS (STIGMATA)', 'DISTRIBUTION OF MALFORMATIONS'],
    'mm-pa-c07': ['THE FORM', 'THE CRANIUM', '_Principal Linear Measurements:_', 'MEASUREMENTS OF THE THORAX'],
    'mm-pa-c09': ['_Scientific Pedagogical Advantages of Biographic Histories:_'],
    'mm-hb-s03': ['_Didactic Material for the Preparation for Writing and Arithmetic_'],
    'mm-hb-s08': ['_Exercises for the Management of the Instrument of Writing_', '(THE INDIVIDUAL PART)',
                  '_Exercises for the Writing of Alphabetical Signs_'],
    # The headings printed over two pieces she quotes in Chapter II, kept with them (rule 7): the candle lesson's
    # "OBJECT LESSON" and the dateline of Tolstoy's lesson.
    'mm-sa-c02': ['OBJECT LESSON', 'IASNAJA POLIANA, 1862.'],
    'mm-sa-c03': ['COURSE OF PROGRESS', 'ASPECTS OF THE TWO CHILDREN',
                  '_During the period they were retained as subjects for anthropological observation in the class-room '
                  'for teachers_'],
    # The heading of the passage she quotes from the specialists in "collective oral composition" (rule 7).
    'mm-sa-c09a': ['METHOD TO BE FOLLOWED IN THE MANNER OF INDICATING THE THEME'],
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


def alone(s, x, y):
    """True if s[x:y] is alone on its lines: only white space before it on its first line and after it on its last."""
    line_start = s.rfind('\n', 0, x) + 1
    line_end = s.find('\n', y)
    return not s[line_start:x].strip() and not s[y:line_end].strip()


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
        x = unique(s, first, start, end)
        x += len(first) - len(first.lstrip())
        y = start + len(s[start:end].rstrip()) if last is None else unique(s, last, x, end) + len(last)
        out.append((category, x, y))
    return out


def heading_at(s, text, lo, hi, covered):
    """The offset of heading paragraph `text`: its only occurrence in s[lo:hi] alone on its lines, outside the strips
    so far."""
    found, p = [], s.find(text, lo, hi)
    while p >= 0:
        y = p + len(text)
        if alone(s, p, y) and not covered(p, y):
            found.append(p)
        p = s.find(text, p + 1, hi)
    require(len(found) == 1, f'Heading not unique outside apparatus ({len(found)}): {text[:50]!r}')
    return found[0]


def number_check(labels, want, what):
    require(labels == want, f'{what}: {labels} differ from the pinned sequence {want}')


def notes_to_ledger(n, s, start, end, ledger, covered):
    """Note bodies and markers into the ledger. Returns (bodies, markers, skipped)."""
    style, bodies, skipped = NOTE_STYLE[n], 0, Counter()
    if style == 'line':
        for x, y in paragraph_spans(s, start, end):
            if NOTE_LINE.match(s, s.rfind('\n', 0, x) + 1) and not covered(x, y):
                ledger.add(x, y, 'note')
                bodies += 1
    elif style == 'footnote':
        for m in FOOTNOTE.finditer(s, start, end):
            y = balanced(s, m.start(), '[', ']', end)
            if covered(m.start(), y):
                skipped[covered(m.start(), y)] += 1
                continue
            ledger.add(m.start(), y, 'note')
            bodies += 1
    labels = []
    for m in NOTE_MARK[n].finditer(s, start, end):
        cat = covered(m.start(), m.end())
        if cat:
            skipped[cat] += 1
            continue
        ledger.add(m.start(), m.end(), 'note_marker')
        labels.append(m.group()[1:-1])
    number_check(labels, MARKER_SEQUENCE[n], f'pg{n}: note markers')
    require((len(labels), bodies) == NOTES_EXPECTED[n], f'pg{n}: notes (markers, bodies) {(len(labels), bodies)}')
    return bodies, len(labels), dict(skipped)


def shapes_to_ledger(n, s, start, end, ledger, covered):
    """Figures, asterisk lines, bold marks and tables, wherever found outside other strips."""
    found = Counter()
    for m in ILLUSTRATION.finditer(s, start, end):
        y = balanced(s, m.start(), '[', ']', end)
        if not covered(m.start(), y):
            ledger.add(m.start(), y, 'illustration')
            found['illustration'] += 1
    for first, last in TABLES[n]:
        x = unique(s, first, start, end)
        y = unique(s, last, x, end) + len(last)
        require(not covered(x, y), f'pg{n}: table overlaps a strip: {first[:30]!r}')
        ledger.add(x, y, 'table')
        found['table'] += 1
    for m in (TRANSLATION_SOURCE.finditer(s, start, end) if n in TRANSLATION_SOURCES else ()):
        require(not covered(m.start(), m.end()), f'pg{n}: a translation source line overlaps a strip')
        ledger.add(m.start(), m.end(), 'translator_note')
        found['translator_note'] += 1
    require(found['translator_note'] == TRANSLATION_SOURCES.get(n, 0), f'pg{n}: translation source lines '
            f'{found["translator_note"]}')
    for cat, shape in (('asterisks', ASTERISKS), ('bold_mark', BOLD_MARK)):
        if n not in SHAPE_FILES[cat]:
            continue
        for m in shape.finditer(s, start, end):
            x, y = m.start(), m.end()
            if cat == 'asterisks':
                x = x + len(m.group()) - len(m.group().lstrip())
                y = x + len(s[x:y].rstrip())
            if not covered(x, y):
                ledger.add(x, y, cat)
                found[cat] += 1
    return dict(found)


def bold_headings(s, a, b, covered):
    """The bold run-in titles opening the paragraphs of s[a:b], each as (paragraph start, flattened text without the
    marks)."""
    out = []
    for x, y in paragraph_spans(s, a, b):
        if covered(x, x + 1) not in (None, 'bold_mark'):
            continue
        m = BOLD_RUNIN.match(s, x, y)
        if m:
            out.append(flat(m.group().replace('=', '')))
    return out


def join_runins(uid, text, bold_lines, italic_on):
    """Her section lines (SECTION_LINES) and run-in titles made the first line of their paragraphs. Consecutive section
    lines, and a run-in title opening the paragraph after them, share one line, separated by a space. Only white space
    changes. Returns (text, run-in lines)."""
    paras = text.split('\n\n')
    expected = list(SECTION_LINES.get(uid, []))
    bold = list(bold_lines)
    out, lines, i = [], [], 0
    labels = Counter()
    for p in paras:
        m = ITALIC_RUNIN.match(p)
        if m and p[m.end():].strip():
            labels[m.group()] += 1
    italic = {k for k, v in labels.items() if v == 1 and not ENUMERATOR.fullmatch(k)} if italic_on else set()

    def runin(p):
        """(title, rest) for a paragraph opening with a run-in title, else None."""
        if bold and p.startswith(bold[0]):
            h = bold.pop(0)
            rest = p[len(h):].lstrip()
            m = ITALIC_RUNIN.match(rest)
            if m and m.group() in italic and rest[m.end():].strip():  # a bold title and an italic subhead together
                h, rest = h + ' ' + m.group(), rest[m.end():].lstrip()
            return h, rest
        m = ITALIC_RUNIN.match(p)
        if m and m.group() in italic and p[m.end():].strip():
            return m.group(), p[m.end():].lstrip()
        return None

    while i < len(paras):
        p = paras[i]
        if expected and p == expected[0]:
            head = [expected.pop(0)]
            i += 1
            while expected and i < len(paras) and paras[i] == expected[0]:
                head.append(expected.pop(0))
                i += 1
            require(i < len(paras), f'{uid}: section line {head[0]!r} has no text')
            r = runin(paras[i])
            line, body = (' '.join(head + [r[0]]), r[1]) if r else (' '.join(head), paras[i])
            if not body:  # a bold title standing whole after the section line: its text is the next paragraph
                i += 1
                body = paras[i]
            lines.append(line)
            out.append(line + '\n' + body)
            i += 1
            continue
        r = runin(p)
        if r:
            h, rest = r
            if not rest:  # a bold title standing whole: joined to the paragraph after it
                require(i + 1 < len(paras), f'{uid}: run-in title without its text: {h!r}')
                rest = paras[i + 1]
                i += 1
            lines.append(h)
            out.append(h + '\n' + rest)
            i += 1
            continue
        out.append(p)
        i += 1
    require(not expected and not bold, f'{uid}: run-in lines not found: {(expected + bold)[:2]}')
    joined = '\n\n'.join(out)
    require(compact(joined) == compact(text), f'{uid}: run-in join changed text')
    return joined, lines


# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# G1's regions: every kind of text not hers, each found by guard_regions() from its own landmarks or shapes, never
# from the ledger, each kind's count pinned (LEAK_EXPECTED):
# - envelope: the text outside the kit's envelope;
# - the literal strips' kinds: from a start landmark to the next landmark (LEAK_REGIONS: the words that follow the
#   strip, never the ledger's end literal), trailing space removed;
# - dedication: the literal;
# - illustration: from each "[Illustration" to its balanced "]";
# - note: 'line' files, each paragraph whose first line opens "[n]"; 'footnote' files, each "[Footnote" to its "]";
# - note_marker: a bracketed number or capital, by the guard's own wider shape (spaces allowed inside);
# - table: maximal runs of table-shaped paragraphs (GUARD_TABLE_LINE), with the centred captions over them, less the
#   kept one-line formulas (KEPT_DISPLAY) and plus the pinned paragraphs without a table's shape (GUARD_TABLE_EXTRA);
# - asterisks, bold_mark: by shape.
# G2 takes the same regions (the envelope skipped) and adds the unit headings, found by shape (heading_regions).
LEAK_REGIONS = {
    MET: [
        ('producer_line', 'Produced by Alicia Williams, Brenda Lewis and the Online', '[Illustration: DR. MONTESSORI G'),
        ('title_page', '  THE\n  MONTESSORI METHOD\n', '_I place at '),
        ('acknowledgments', 'ACKNOWLEDGMENTS\n', 'PREFACE TO T'),
        ('contents', 'CONTENTS\n\n\n', 'ILLUSTRATIONS\n'),
        ('illustration_list', 'ILLUSTRATIONS\n\n\n  Dr. Montessori giving', 'INTRODUCTION\n'),
        ('introduction', 'INTRODUCTION\n\n\nAn audience already', 'THE MONTESSO'),
        ('epigraph', '"Let all thy words be counted."', 'Given the fa'),
        ('epigraph', '"... To lead the child from the education of the senses to ideas."', 'The sense ex'),
        ('end_mark', 'THE END', 'End of Proje'),
        ('producer_line', "End of Project Gutenberg's The Montessori Method", None),
    ],
    PA: [
        ('producer_line', 'Produced by Richard Tonsing, Alicia Williams, Brenda Lewis', 'PEDAGOGICAL ANTHROPOLOGY\n\n['),
        ('title_page', 'PEDAGOGICAL ANTHROPOLOGY\n\n[Illustration: Maria Montessori]', 'TO\n         '),
        ('contents', 'CONTENTS\n\n\n  (_The figures in parenthesis', 'INTRODUCTION\n\n\n'),
        ('notes_section', 'FOOTNOTES:\n\n[1] From a work by E. MORSELLI', 'CHAPTER I\n\n\n'),
        ('notes_section', 'FOOTNOTES:\n\n[4] See further', 'CHAPTER II\n\n'),
        ('notes_section', 'FOOTNOTES:\n\n[36]', 'CHAPTER III\n'),
        ('notes_section', 'FOOTNOTES:\n\n[47]', 'CHAPTER VI\n\n'),
        ('notes_section', 'FOOTNOTES:\n\n[48]', 'CHAPTER VII\n'),
        ('notes_section', 'FOOTNOTES:\n\n[49]', 'TABLES SUMMA'),
        ('translator_note', '[and in this\nrespect English', '. The stature w'),
        ('translator_note', '[and\nin English by the word _form_[8]]', ', provided that w'),
        ('translator_note', '[victims of child-labour', 'in the Sicil'),
        ('translator_note', "(DANTE, _Longfellow's Translation_.)", 'The instinct'),
        ('synopsis', 'The Form.--Fundamental Cannons regarding the Form.', 'A few years '),
        ('synopsis', 'Abnormal types of stature in their relation to moral', 'Let us start'),
        ('other_author', '       INQUIRY INTO ANTECEDENTS IN PASTORELLO', 'Here, for in'),
        ('other_author', 'NEW YORK JUVENILE ASYLUM', 'This form ha'),
        ('other_author', '   1. What is your name?', 'Out of all t'),
        ('other_author', 'MONOGRAPHIC PICTURE (_Seguin_)', 'If we realis'),
        ('other_author', 'BIOGRAPHICAL CHART FOR SCHOOLS (SERGI)\n                   TABLE I.', 'The two othe'),
        ('other_author', 'Biographic chart for elementary schools:', 'The biographic chart o'),
        ('other_author', 'SUMMARY OF THE BIOGRAPHIC HISTORY OF AN IDIOT BOY', 'In the antec'),
        ('appendix', 'TABLES SUMMARIZING\n', 'INDEX\n\n\n(_A.--Names_)'),
        ('index', 'INDEX\n\n\n(_A.--Names_)', "Transcriber's Notes:\n\n\n  Simple spelling"),
        ('transcribers_note', "  Transcriber's Notes:\n\n\n  Simple spelling", None),
    ],
    HB: [
        ('producer_line', 'Produced by Alicia Williams, Dan Horwood and the Online', '[Illustration: D'),
        ('title_page', "DR. MONTESSORI'S\n                 OWN HANDBOOK", 'TO MY DEAR F'),
        ('contents', 'CONTENTS\n\n\n', 'ILLUSTRATION'),
        ('illustration_list', 'ILLUSTRATIONS\n\n\n Dr. Maria Montessori', 'DR. MONTESSO'),
        ('caption', 'DIDACTIC MATERIAL FOR MUSICAL READING.', '[Illustration: FIG. 33'),
        ('note', '-----\n\n  [A] The single staff', 'When the chi'),
        ('note', '-----\n\n  [B] See the chapters', 'As is well k'),
        ('translator_note', '(Dante, trans. Longfellow.)', 'The lesson o'),
        ('end_mark', 'THE END', "Transcriber's N"),
        ('transcribers_note', "Transcriber's Note:", None),
    ],
    SA: [
        ('producer_line', 'Produced by Alicia Williams, David T. Jones and the Online', '_THE\nADVANCE'),
        ('title_page', '_THE\nADVANCED MONTESSORI METHOD_', 'CONTENTS\n\n\nC'),
        ('contents', 'CONTENTS\n\n\nCHAPTER I', '*    *    *    *    *\n\n\n'),
        ('caption', 'PRIMITIVE CURVE OF ORDERED WORK\n\nThis is', 'This is the m'),
        ('caption', 'INDIVIDUAL DIFFERENCES\n\nSTAGE PRECEDING THE EVOLUTION OF ORDER', '[Illustration: _I'),
        ('caption', 'CURVE OF WORK\n\nOF A VERY POOR CHILD', '[Illustration: _P'),
    ],
}
LEAK_EXPECTED = {
    MET: {'envelope': 2, 'producer_line': 2, 'title_page': 1, 'acknowledgments': 1, 'contents': 1, 'illustration_list': 1, 'introduction': 1, 'epigraph': 2, 'end_mark': 1, 'dedication': 1, 'illustration': 29, 'note': 15, 'table': 11, 'note_marker': 13},
    PA: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'notes_section': 6, 'translator_note': 4, 'synopsis': 2, 'other_author': 7, 'appendix': 1, 'index': 1, 'transcribers_note': 1, 'dedication': 1, 'illustration': 155, 'table': 104, 'note_marker': 47, 'asterisks': 6, 'bold_mark': 66},
    HB: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'illustration_list': 1, 'caption': 1, 'note': 2, 'translator_note': 1, 'end_mark': 1, 'transcribers_note': 1, 'dedication': 1, 'illustration': 45, 'note_marker': 1, 'asterisks': 17},
    SA: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'caption': 3, 'illustration': 10, 'note': 10, 'table': 1, 'translator_note': 8, 'note_marker': 10, 'asterisks': 59, 'bold_mark': 56},
}
GUARD_TABLE_LINE = re.compile(r'\||\+-|-{4,}|={4,}|\S {3,}\S|\.{5,}|_{4,}|(?:^|\s)[{}/\\](?:\s|$)|\^\{|\[\*')
KEPT_DISPLAY = {MET: [], PA: ['_St_:[*cube root](_W_) = 100:_X_', '_Pi_ = 100([*cube root](_W_))/_S_', '_S_:[*cube root](_W_)::100:_x_ (where _x_ represents the ponderal index) hence _Pi_ = (100x[*cube root](_W_))/_S_'], HB: [], SA: []}
GUARD_TABLE_EXTRA = {MET: ['ANTHROPOLOGICAL NOTES', 'o o o o o o o o o o X XX XX XX XX XX XX '],
                     PA: ['anamnesis:', 'CEPHALIC INDEX.--_Nomenclature establish', 'BROCA: Dolichocephalics = 75 and below S', 'EXTREMES BETWEEN THE AGES OF 13 AND 22 Y', 'Binet Children in the elementary schools', 'Montessori Children in the elementary sc', '9, 10, 11, 12, 8', '(9+10+11+12+8)/5 = 10', '9 10 11 12 8 10', '(1+0+1+2+2)/5 = 6/5 = 1.2 = mean average', '(_a_+_b_)^{_n_} = _a_^{_n_}+ _na_^{(_n_-', '10 45 120 210 252 210 120 45 10'],
                     HB: [], SA: []}
GUARD_NOTE_MARK = re.compile(r'\[\s*(?:\d[\d\s]*|[A-Z])\s*\]')
HEADING_SHAPE = re.compile(r"[^a-z]*[A-Z]{2}[^a-z]*")
HEADING_WORDS = 20
EXPECTED_LEDGER = {
    PA: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'dedication': 1, 'heading': 27, 'contents': 1, 'bold_mark': 64, 'note_marker': 47, 'notes_section': 6, 'illustration': 155, 'table': 104, 'synopsis': 2, 'translator_note': 4, 'asterisks': 6, 'other_author': 7, 'appendix': 1, 'index': 1, 'transcribers_note': 1},
    MET: {'envelope': 2, 'producer_line': 2, 'illustration': 29, 'title_page': 1, 'dedication': 1, 'acknowledgments': 1, 'heading': 46, 'contents': 1, 'illustration_list': 1, 'introduction': 1, 'note_marker': 13, 'note': 15, 'table': 11, 'epigraph': 2, 'end_mark': 1},
    HB: {'envelope': 2, 'producer_line': 1, 'illustration': 45, 'title_page': 1, 'dedication': 1, 'heading': 13, 'contents': 1, 'illustration_list': 1, 'asterisks': 17, 'note': 2, 'caption': 1, 'translator_note': 1, 'note_marker': 1, 'end_mark': 1, 'transcribers_note': 1},
    SA: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'asterisks': 59, 'heading': 20, 'bold_mark': 56, 'note_marker': 10, 'note': 10, 'table': 1, 'translator_note': 8, 'caption': 3, 'illustration': 10},
}


def guard_regions(n, s, start, end):
    """G1 and G2 regions, from landmarks and shapes, never from the ledger: [(x, y, kind)]."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, nxt in LEAK_REGIONS[n]:
        x = unique(s, first, start, end)
        x += len(first) - len(first.lstrip())
        y = unique(s, nxt, x + 1, end) if nxt else end
        regions.append((x, x + len(s[x:y].rstrip()), kind))
    if n in DEDICATION:
        x = unique(s, DEDICATION[n], start, end)
        regions.append((x, x + len(DEDICATION[n]), 'dedication'))

    def outside(x, y):
        return all(y <= a or x >= b for a, b, _ in regions)

    for m in re.finditer(r'\[Illustrations?[:\]]', s[start:end]):
        x = start + m.start()
        if outside(x, x + 1):
            regions.append((x, balanced(s, x, '[', ']', end), 'illustration'))
    if NOTE_STYLE[n] == 'line':
        for m in re.finditer(r'(?m)^[ \t]*(\[\d+\])', s[start:end]):
            x = start + m.start(1)
            y = s.find('\n\n', x)
            if outside(x, x + 1):
                regions.append((x, y, 'note'))
    elif NOTE_STYLE[n] == 'footnote':
        for m in re.finditer(r'\[Footnote', s[start:end]):
            x = start + m.start()
            if outside(x, x + 1):
                regions.append((x, balanced(s, x, '[', ']', end), 'note'))
    # Tables: paragraphs, indented on every line, with a table-shaped line; the centred captions over them; less the
    # kept formulas; plus the pinned extras; runs separated by blank lines only merged.
    paras = paragraph_spans(s, start, end)
    flags = []
    for x, y in paras:
        block = s[s.rfind('\n', 0, x) + 1:y]
        lines = block.split('\n')
        flag = (outside(x, y) and all(ln[:1] in (' ', '\t') for ln in lines)
                and any(GUARD_TABLE_LINE.search(ln) for ln in lines) and not ASTERISKS.fullmatch(block)
                and flat(block) not in KEPT_DISPLAY[n])
        flags.append(flag or (outside(x, y) and any(flat(block).startswith(e) for e in GUARD_TABLE_EXTRA[n])))
    for i in range(len(paras) - 2, -1, -1):
        x, y = paras[i]
        lines = s[s.rfind('\n', 0, x) + 1:y].split('\n')
        if not flags[i] and flags[i + 1] and outside(x, y) and len(lines) <= 3 and all(re.match(r' {6,}\S', ln) for ln in lines):
            flags[i] = True
    i = 0
    while i < len(paras):
        if flags[i]:
            j = i
            while j + 1 < len(paras) and flags[j + 1]:
                j += 1
            regions.append((paras[i][0], paras[j][1], 'table'))
            i = j + 1
        else:
            i += 1
    if n == SA:  # the guard's own shape: a parenthesis opening with a name, "'s translation", to its close
        for m in re.finditer(r"\([A-Z][a-z]+'s translation[\s\S]*?\)", s[start:end]):
            if outside(start + m.start(), start + m.end()):
                regions.append((start + m.start(), start + m.end(), 'translator_note'))
    for m in GUARD_NOTE_MARK.finditer(s, start, end):
        if outside(m.start(), m.end()):
            regions.append((m.start(), m.end(), 'note_marker'))
    if n in SHAPE_FILES['asterisks']:
        for m in re.finditer(r'(?m)^[ \t]*\*[* \t]*$', s[start:end]):
            x = start + m.start() + len(m.group()) - len(m.group().lstrip())
            y = x + len(m.group().strip())
            if y > x and outside(x, y):
                regions.append((x, y, 'asterisks'))
    if n in SHAPE_FILES['bold_mark']:
        for m in re.finditer(r'=', s[start:end]):
            x = start + m.start()
            after = s[x + 1:x + 3].lstrip(' ')
            if (outside(x, x + 1) and not (s[x - 1].isspace() and s[x + 1].isspace())
                    and not after[:1].isdigit()):
                regions.append((x, x + 1, 'bold_mark'))
    found = Counter(k for _, _, k in regions)
    GUARD_NOTES.setdefault(n, {})['regions'] = dict(found)
    require(dict(found) == LEAK_EXPECTED.get(n), f'pg{n}: guard regions {dict(found)}')
    return sorted(regions)


def heading_regions(n, s, units, regions):
    """G2's unit headings, found by shape: from each unit's start, every paragraph outside the other regions while it
    is a heading's shape: one to three lines of at most HEADING_WORDS words, with no lower-case letter (marks aside),
    or a bare Roman numeral, until the first that is not."""
    heads = []
    for u in units:
        for x, y in paragraph_spans(s, u['start'], u['end']):
            if any(a <= x < b and k != 'bold_mark' for a, b, k in regions):
                continue
            t = s[x:y].replace('=', '')  # a heading set in the producer's bold (=WEIGHT=) is a heading whole
            if len(t.split()) > HEADING_WORDS or t.count('\n') > 2 or not (
                    HEADING_SHAPE.fullmatch(t.replace('_', '')) or re.fullmatch(r'[IVX]+', t)):
                break
            if flat(t) in SECTION_LINES.get(u['unit_id'], []):
                break
            heads.append((x, y, 'heading'))
    return heads


# ───────────────────────── Contamination, brackets, numeric paragraphs, PENDING ─────────────────────────
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Footnote', 'FOOTNOTE', '[Illustration', 'Transcriber',
                'Produced by', 'Distributed Proofreading', 'pgdp.net', 'Google Print']
CONTAMINATION = {
    MET: {'producer_line': ['Alicia Williams', "End of Project Gutenberg's"], 'title_page': ['FREDERICK A. STOKES', 'MCMXII'],
          'dedication': ['ALICE HALLGARTEN', 'Leopold Franchetti'], 'acknowledgments': ['Mrs. Guy Baring', 'THE PUBLISHERS'],
          'contents': ['Prizes and punishments, the bench of the soul'], 'illustration_list': ['FACING PAGE'],
          'introduction': ['HENRY W. HOLMES', 'An audience already thoroughly interested', 'Dottoressa'],
          'epigraph': ['Let all thy words be counted', 'Edward Seguin._'], 'end_mark': ['THE END'],
          'illustration': ['Carl R. Byoir', 'TARRYTOWN', 'GEOMETRIC INSETS OF WOOD'],
          'note': ['Trevisini, 1892', 'Ulrico Hoepli', 'A. E. G.'], 'note_marker': ['[1]', '[15]'],
          'table': ['Day of', 'Ponderal', '9 + 1 = 10', '| 10 |']},
    PA: {'producer_line': ['Richard Tonsing'], 'title_page': ['MAPLE.PRESS', 'FREDERIC TABER COOPER'],
         'dedication': ['RENILDE STOPPANI', 'UNCLOUDED UNION'], 'contents': ['The figures in parenthesis'],
         'notes_section': ['Translator\'s note', 'Antropometria Militare', 'Cesare Lombroso and Scientific\nPhilosophy'],
         'translator_note': ['scarcely more fortunate', 'victims of child-labour', "Longfellow's Translation"],
         'synopsis': ['Fundamental Cannons', 'parasites.--Extreme types'],
         'other_author': ['PASTORELLO', 'JUVENILE ASYLUM', 'What is your name?', 'MONOGRAPHIC PICTURE', 'OFFICE X.',
                          'IDIOT BOY', 'Bicetre doctor'],
         'appendix': ['TABLES SUMMARIZING', 'CALCULATIONS OF THE PONDERAL INDEX'], 'index': ['AGYBA', 'OLIGODACTYLIA'],
         'transcribers_note': ['Simple division equations'], 'illustration': ['FIG. 155', 'Spheroidal cranium lateral'],
         'note_marker': ['[A]', '[51]'], 'bold_mark': ['=WEIGHT', '.='], 'asterisks': ['*       *'],
         'table': ['SYNOPTIC CHART', 'Brachycephalia = from 80', 'MEAN STATURE IN ITALY', '256,166']},
    HB: {'producer_line': ['Dan Horwood'], 'title_page': ['FASC May', 'FORTY-THREE ILLUSTRATIONS'],
         'dedication': ['MARAINI', 'GUERRIERI-GONZAGA'], 'contents': ['INTRODUCTORY REMARKS'],
         'illustration_list': ['Frontispiece', 'Dumb Keyboard                                                102'],
         'caption': ['DIDACTIC MATERIAL FOR MUSICAL READING'], 'note': ['Conservatoire of Milan', 'in my larger works.\n'],
         'end_mark': ['THE END'], 'transcribers_note': ["Transcriber's Changes", 'anvles'], 'translator_note': ['trans. Longfellow'],
         'illustration': ['PAEDOMETER', 'HAWKER\'S SCHOOL', 'NUMERICAL RODS'], 'note_marker': ['[B]'],
         'asterisks': ['*       *']},
    SA: {'producer_line': ['David T. Jones'], 'title_page': ['ADVANCED MONTESSORI METHOD', 'Printed in the U.S.A.'],
         'contents': ['Some original observations by Dr. Montessori', 'Polarization of the internal personality'],
         'caption': ['PRIMITIVE CURVE', 'STAGE PRECEDING', 'ENTIRELY\nNEGLECTED', 'INDIVIDUAL DIFFERENCES'],
         'illustration': ['Whole Class at Work', 'RECAPITULATORY TABLE', 'company logo'],
         'note': ['I Diritti della Scuola_, Year xiv.]', 'F. Alengry, _Education', 'Escola Montessori'],
         'note_marker': ['[1]', '[10]'], 'asterisks': ['*    *'], 'bold_mark': ['health=', '=The'],
         'table': ['Mathematics               100'], 'translator_note': ["Carey's translation", "Rossetti's translation"]},
}
NUMERIC_KEPT = []
KEPT_PARAGRAPHS = {MET: ['MARIA MONTESSORI.', 'ROME, 1912.'], PA: ['MARIA MONTESSORI.'],
                   HB: ['[Signed: Maria Montessori]', 'MARIA MONTESSORI.'], SA: []}
# Equals signs printed against a word, kept (not bold marks), as their whitespace tokens in order.
KEPT_EQUALS = {PA: ['(=', 'years=63;', 'three=62;', 'seven=56.)', 'ten=1.28', "_AB'_="]}
KEPT_BRACKETS = {
    MET: [],
    PA: ['[*cube root]', '[*cube root]', '[*cube root]', '[*cube root]'],
    HB: ['[Signed: Maria Montessori]', '[sharp]', '[sharp]', '[sharp]', '[sharp]', '[sharp]'],
    SA: ['[how things are made]', '[This would be amply sufficient in itself, for these ideas are not grains to pick up one '
         'after the other, but sublime psychical facts of great complexity, and, consequently, very difficult to '
         'assimilate.]'],
}
PENDING_NOTES = [
    (MET, 'INAGURAL ADDRESS', 'the heading of Ch. III printed "INAGURAL"; the unit title keeps it as printed'),
    (MET, 'proceed from zero to nine, thus:', 'Ch. XIX: "the numbers to the right proceed from zero to nine, thus:" is '
     'followed by no display in the file (lost in the source); kept as printed'),
    (MET, 'chapters written for the American edition', 'the title page says the translation carries "additions and '
     'revisions by the author"; the two new chapters her preface names are Ch. XX and XXI, which say so and are '
     'dated 1912; the other additions and revisions are unmarked and cannot be dated apart: the other chapters are '
     'dated 1909'),
    (PA, 'Musolino[A]', 'a note marker printed "[A]" after "Musolino" (Introduction); the notes are stripped'),
    (PA, 'Modern Anthropology: _Cesare Lombroso', 'a run-in title printed without marks ("Modern Anthropology: Cesare '
     'Lombroso and Criminal Anthropology. The Anthropological Principles of Moral Hygiene.--", Introduction); kept '
     'inline as printed, not protected'),
    (PA, '_St_:[*cube root](_W_) = 100:_X_', 'the producer\'s notation "[*cube root]" in two kept formulas (Ch. I, Ch. '
     'VII); kept as printed'),
    (PA, 'Simple spelling, grammar, and typographical errors were corrected.', 'the transcriber says simple spelling, '
     'grammar and typographical errors were corrected and punctuation normalized, and that division equations were '
     'reformatted (a slash, parentheses added), without listing the changes; the text and the kept formulas are kept '
     'as the file has them'),
    (PA, 'diagram (see page 168)', 'cross-references to the English edition\'s pages ("see page 168", "facing page '
     '258", "Fig. 39, page 188" and the like) inside her sentences; kept as printed (rule 1: inside her text)'),
    (PA, 'this idea, [and in this', 'where a translator\'s bracketed note is stripped, the punctuation around it is '
     'kept and stands against a space ("this idea, . The stature", "_taglia_ , provided", Ch. I); kept as printed'),
    (HB, '[Signed: Maria Montessori]', 'the producer\'s rendering of her signature under the Note by the Author, '
     '"[Signed: Maria Montessori]"; kept as printed (rules 4, 6)'),
    (HB, 'doh [sharp], re', 'the producer\'s notation "[sharp]" for the sharp sign, five times (Language and Knowledge of '
     'the World); kept as printed'),
    (HB, 'Helen Keller is a marvelous example', 'the transcriber changed "marvellous" to "marvelous" (Preface), '
     '"anvles" to "angles" (Sensory Education) and added commas to "doh, _re_, doh, re, _mi_" (Language), as the '
     'transcriber\'s changes list; kept as the file has them'),
    (HB, '(Fig. 1.)', 'references to the edition\'s figures in her sentences ("(Fig. 1.)" and the like, 35); the '
     'figures are stripped, the references kept as printed (rule 1: inside her text)'),
    (PA, '(= 1/250 inch)', 'English measures beside her metric ones ("(= 1/250 inch)", "(nearly four inches)"), likely the '
     'translator\'s but not marked as his; kept as printed (rule 4\'s logic: of uncertain hand)'),
    (HB, 'missing item (j) as in the original', 'the list of didactic material for the education of the senses (The '
     'Method) has no item (j), as in the original, the transcriber says; kept as printed'),
]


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

    # 2. Units and their headings (a dedication is stripped to the unit title, rule 6).
    units, lo = [], start
    for uid, division, date, basis, heads, note in UNITS[n]:
        offsets, printed = [], []
        for h in heads:
            if isinstance(h, tuple):
                x = unique(s, h[1], lo, end)
                require(alone(s, x, x + len(h[1])), f'{uid}: {h[0]} not alone on its lines')
                ledger.add(x, x + len(h[1]), h[0])
                text = h[1]
            else:
                text = h
                x = heading_at(s, text, lo, end, covered)
                ledger.add(x, x + len(text), 'heading')
            offsets.append(x)
            printed.append(text)
            lo = x + len(text)
        require(offsets == sorted(offsets), f'{uid}: headings out of order')
        title = f'{WORK[n]}, {division}' + (f' ({note})' if note else '')
        units.append(dict(unit_id=uid, work=WORK[n], division=division, title=title,
                          locator=f'{WORK[n]} ({date}), {division}', date=date, basis=basis, start=offsets[0],
                          headings=printed))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. Shapes: figures, tables, asterisk lines, bold marks.
    shapes = shapes_to_ledger(n, s, start, end, ledger, covered)

    # 4. Notes, every one (rule 2): bodies and markers.
    bodies, markers, skipped = notes_to_ledger(n, s, start, end, ledger, covered)
    ledger.check_overlap()

    # 5. Each unit's kept text: the kit's complement (the join rule and its guard inside it), paragraphs flattened,
    # section lines and run-in titles joined.
    require(not complement(s, ledger, start, units[0]['start'])[0].strip(), f'pg{n}: kept text before the first unit')
    clean, bodies_out, unit_report, joins, paragraphs, kept_paragraphs = [], [], [], [], [], []
    for u in units:
        uid = u['unit_id']
        retained, seams, unit_joins = complement(s, ledger, u['start'], u['end'])
        join_guard(retained, seams, s)
        joins.extend(dict(unit_id=uid, **j) for j in unit_joins)
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{uid}: rendering changed text')
        for h in u['headings']:
            require(not flat(text).startswith(flat(h)), f'{uid}: heading survives')
        bold = bold_headings(s, u['start'], u['end'], covered) if n in SHAPE_FILES['bold_mark'] else []
        text, lines = join_runins(uid, text, bold, n in ITALIC_FILES)
        for line in lines:  # every run-in line opens its paragraph once, its text on the next line
            require(len(re.findall('(?:^|\n\n)' + re.escape(line) + '\n(?=\\S)', text)) == 1,
                    f'{uid}: run-in line not joined to its text once: {line[:40]!r}')
        cursor = u['start']
        for para in text.split('\n\n'):
            kept_paragraphs.append(para)
            head = para.split()[0] if para.split() else ''
            at = s.find(head, cursor, u['end'])
            cursor = at + len(head) if at >= 0 else cursor
            paragraphs.append((uid, ledger.line(at) if at >= 0 else None, para))
        clean.extend([f'[[unit {uid} | {u["title"]}]]', text])
        bodies_out.append(text)
        unit_report.append(dict(unit_id=uid, work=u['work'], title=u['title'], locator=u['locator'], date=u['date'],
                                basis=BASIS[u['basis']], lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()), run_in_titles=lines,
                                paragraphs=len(text.split('\n\n')), first_words=text.split()[:8],
                                last_words=text.split()[-8:]))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 6. The kit's guards, over regions found apart from the ledger. The leak guard is fed paragraph by paragraph.
    regions = guard_regions(n, s, start, end)
    head_regions = heading_regions(n, s, units, regions)
    leak = leak_guard(s, [(u['start'], u['end']) for u in units], regions, kept_paragraphs)
    site_shapes = {'note_marker': NOTE_MARK[n], 'bold_mark': re.compile('='), 'asterisks': ASTERISKS,
                   'illustration': re.compile(r'\[Illustrations?(?::[\s\S]*)?\]'),
                   'note': re.compile(r'\[\d+\][\s\S]*|\[Footnote[\s\S]*\]|-----\n\n  \[[AB]\][\s\S]*\n\n-----'),
                   'translator_note': re.compile(r'\[[\s\S]*\[\d+\]\]|\([^()]*(?:[Tt]ranslation|trans\.)[^()]*\)')}
    inside_heads = {(a, b) for a, b, k in regions if k == 'bold_mark' and any(x <= a < y for x, y, _ in head_regions)}
    sites = site_exact(s, ledger, [r for r in regions if r[2] != 'envelope' and (r[0], r[1]) not in inside_heads]
                       + head_regions, body, site_shapes)
    GUARD_NOTES[n].update(leak=leak, sites=sites)

    # 7. Ledger counts and conservation.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER.get(n), f'pg{n} ledger counts {dict(counts)}')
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
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip: {set(terms) - set(counts)}')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] in ('heading', 'dedication'):
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraph_set = {flat(p) for p in body.split('\n\n')} | {flat(ln) for p in body.split('\n\n') for ln in p.split('\n')}
    heading_hits = sorted(t for t in heading_terms if t in paragraph_set or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS[n]:
        require(p in paragraph_set, f'pg{n}: kept paragraph missing {p!r}')

    # 8b. None of the stripped marks' shapes survives in the kept text: a bracketed number or capital, an
    # "[Illustration", a line of asterisks, a bold mark against a word.
    left = GUARD_NOTE_MARK.findall(body)
    require(not left, f'pg{n}: note markers left in the kept text: {left[:5]}')
    left = [p for p in body.split('\n\n') if re.fullmatch(r'\*[* ]*', p)]
    require(not left, f'pg{n}: asterisk lines left in the kept text: {left[:3]}')
    left = [m.group() for m in re.finditer(r'\S*(?:(?<!\s)=|=(?!\s))\S*', body)]
    require(left == KEPT_EQUALS.get(n, []), f'pg{n}: bold marks left in the kept text: {left[:5]}')

    # 9. Brackets kept (rule 4): an exact inventory.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS.get(n) and body.count('[') == len(kept_brackets) and
            body.count(']') == len(kept_brackets), f'pg{n} kept brackets {kept_brackets}')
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
        source_sha256=SHA[n], raw_bytes=BYTES[n], edition=EDITION[n], translator=TRANSLATOR[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts), shapes=shapes,
        category_non_whitespace_chars=dict(chars),
        notes=dict(style=NOTE_STYLE[n], bodies=bodies, markers=markers, inside_other_strips=skipped),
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


EXCLUDED_WORK = ('pg42869 (The Montessori Elementary Material, tr. Arthur Livingston, 1917): not fetched; out by the '
                 'BUILD brief: its English is an adaptation (its translator\'s note says the grammar part was adapted '
                 'for English, and credits Parts III to V to two other translators; rules 1 and 12), and most of it is '
                 'exercises, word lists and arithmetic drills; its prose chapters alone would be fragments (rule 11).')


def main():
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    require(manifest['figure_id'] == 'maria_montessori' and manifest['author'] == 'Maria Montessori',
            'Manifest figure mismatch')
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
    require(manifest['exclusions'] == expected + [EXCLUDED_WORK], f'Manifest exclusions differ from ledger: {expected}')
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
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; kept brackets '
              f'{len(r["kept_brackets"])}; PENDING {len(r["pending"])}; clean {r["clean_sha256"]}')
    for n, g in GUARD_NOTES.items():
        print(f'pg{n} guards: leak regions by kind {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside '
              f'as her own {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {total}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
