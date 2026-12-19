"""Verify Murasaki Shikibu's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/murasaki_shikibu/acquire.py

Reads data/raw/pg{66057,67111,75852,77408,47151}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt
and data/strip_report.json.

pg66057 The Tale of Genji, part 1 (Arthur Waley, 1925): chapters 1-9. Title page, dedication, preface, contents,
        list of persons, genealogical tables, Appendices I and II, every note, the transcriber's notes and change
        list stripped.
pg67111 The Sacred Tree (Waley, 1926): chapters 10-18. Title page, dedication, imprint, preface, contents, list of
        persons, genealogical tables, summary of volume one, the introduction (Fiction in Japan, The Art of
        Murasaki, Note on the Text) with its notes, every note, the transcriber's notes and change list stripped.
pg75852 A Wreath of Cloud (Waley, 1927): chapters 19-28. The transcriber's notes, half-title, title page, imprint,
        dedication, preface, contents, list of persons, summary, the introduction with its Notes and notes, every
        note, the producer's correction marks (♦) and correction lines stripped.
pg77408 Blue Trousers (Waley, 1928): chapters 29-41, less 38. Half-title, By the same author, title page, imprint,
        dedication, contents, list of persons, the situation at the beginning of volume IV, every note, the
        asterisk separator and the transcriber's notes stripped.
pg47151 Diaries of Court Ladies of Old Japan (Omori and Doi, 1920): section II only, The Diary of Murasaki
        Shikibu. Everything else in the volume (Amy Lowell's introduction, the translators' note, the Sarashina
        and Izumi Shikibu diaries, the appendix) stripped; in section II, its heading and dateline, every
        illustration with its caption, every note and marker, every square-bracket insertion of the translators,
        their bracketed labels, and the two braces of a poem's layout.

Every note is stripped, marker and body (rule 2). Every span is located by an audited literal context (`unique`
within the envelope), or found by shape and pinned by count; never by line number. Headings are stripped and
carried in unit titles and locators (rule 3). The kit's guards run on every file, over regions found apart from
the ledger.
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

BASE = Path('corpora/murasaki_shikibu')
G1, G2, G3, G4, DY = 66057, 67111, 75852, 77408, 47151
ORDER = (G1, G2, G3, G4, DY)
GENJI = (G1, G2, G3, G4)
SHA = {G1: '5290fcd9644228c3f61eee6787533e2c9db7bc073677619facb10a127533e0a8',
       G2: 'bdc7a206fefff438f6e8b27ad6d1e7c5b5457ba513bae70f6942ab1f550efd5c',
       G3: '53a1e83b951a9313c2684a0f5026b1c025f28edb3f4af930daf1d954b7ca98f1',
       G4: '01a44b37a494bec818d42e8ce80421b5fe31b0fb08eac5614a34f8975b783b01',
       DY: 'bbd1f1d8aa478e3eb52722de169b897d3e6cb25e8926e02222b24f4fb2f1eff0'}
BYTES = {G1: 573407, G2: 573143, G3: 594744, G4: 640509, DY: 353307}
NAME = {G1: 'genji_1', G2: 'genji_2', G3: 'genji_3', G4: 'genji_4', DY: 'diary'}
TRANSLATOR = {G1: 'Arthur Waley', G2: 'Arthur Waley', G3: 'Arthur Waley', G4: 'Arthur Waley',
              DY: 'Annie Shepley Omori and Kochi Doi'}
VOLUME = {G1: 'The Tale of Genji, 1925', G2: 'The Sacred Tree, 1926', G3: 'A Wreath of Cloud, 1927',
          G4: 'Blue Trousers, 1928'}

W_GENJI = 'The Tale of Genji'
W_DIARY = 'The Diary of Murasaki Shikibu'
# Dates (O13; O58, dated as written): every unit 1010, labelled "c. 1010" (the brief). The tale's units are PENDING.
DATE, DATE_LABEL = '1010', 'c. 1010'
BASIS = ('Written by about 1010: the diary\'s entries run from 1008 into 1010, and it mentions the tale in 1008; '
         'the tale\'s composition is not dated more finely.')

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start, end): start is a literal unique in the envelope, or (literal, after) where `after` is unique in
# the envelope and the literal unique from it onward. end is a literal unique from the start onward (its last
# character ends the strip), or (literal, context) where literal+context is unique and the strip ends at the
# literal's end, or ('BEFORE', literal): the strip runs to the last non-space before that literal, unique from the
# start onward; or None: to the last non-space before the envelope's end. A start ('NEXT', after) begins at the first
# non-space after the literal `after`, unique in the envelope (None: the envelope's start); an end ('LINE',) ends with
# the start's line.
STRIPS = {
    G1: [('title_page', 'THE TALE OF GENJI\n\n                                 By', ('1925', '\n\n                                 To')),
         ('dedication', 'To\n                           BERYL DE ZOETE', 'BERYL DE ZOETE'),
         ('preface', 'PREFACE\n\n\nReaders of the', 'dozen greatest\nmasterpieces of the world.'),
         ('contents', 'CONTENTS\n\n\n', ('BEFORE', 'LIST OF MOST IMPORTANT PERSONS\n')),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n\n                           (ALPHABETICAL)',
          ('BEFORE', 'GENEALOGICAL TABLES\n')),
         ('genealogical_tables', 'GENEALOGICAL TABLES\n', ('BEFORE', 'CHAPTER I\n')),
         # Appendices I (dates) and II (the Vestal Virgins, with its note): Waley's (the brief; rules 1, 2).
         ('appendix', 'APPENDIX I\n', 'Murasaki no longer at Court and perhaps dead.'),
         ('appendix', 'APPENDIX II\n', 'which is however purely\nfictitious.'),
         ('transcribers_note', 'Transcriber’s Notes.', ('BEFORE', 'Change List:')),
         ('change_list', 'Change List:', None)],
    G2: [('title_page', 'THE SACRED TREE\n\n                       BEING THE SECOND PART',
          ('1926', '\n\n                                 To')),
         ('dedication', 'To\n\n                           MARY MacCARTHY', 'MARY MacCARTHY'),
         ('imprint', 'PRINTED IN GREAT BRITAIN', 'PRINTED IN GREAT BRITAIN'),
         ('preface', 'PREFACE\n\nSeveral critics', 'Vowels,\nas in Italian.'),
         ('contents', 'CONTENTS\n\n\n', ('BEFORE', 'LIST OF MOST IMPORTANT PERSONS\n')),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n\n                           (ALPHABETICAL)',
          ('BEFORE', 'GENEALOGICAL TABLES\n')),
         # The tables end with a note of Waley's to them (rule 2), stripped with them.
         ('genealogical_tables', 'GENEALOGICAL TABLES\n', 'I call Oborozuki for short.'),
         ('summary', 'SUMMARY OF VOLUME ONE', 'into his house and adopted.'),
         # Fiction in Japan Previous to The Tale of Genji, The Art of Murasaki, Note on the Text, and their notes
         # [1]-[11] (the brief; rules 1, 2, 7).
         ('introduction', 'INTRODUCTION\n\n\nFiction in Japan', 'I imagine this to be the _editio\nprinceps_.'),
         ('transcribers_note', 'Transcriber’s Notes.', ('BEFORE', 'Change List:')),
         ('change_list', 'Change List:', None)],
    G3: [('transcribers_note', 'Transcriber’s Notes\n\n  Misspelled', 'may be found at the end of this text.'),
         ('half_title', ('NEXT', 'may be found at the end of this text.'), ('LINE',)),
         ('title_page', 'A WREATH OF CLOUD\n\n                        BEING THE THIRD PART', ('1927', '\n\n\n ')),
         ('imprint', 'PRINTED IN GREAT BRITAIN', 'PRINTED IN GREAT BRITAIN'),
         ('dedication', 'TO\n                           RAYMOND MORTIMER', 'RAYMOND MORTIMER'),
         ('preface', 'PREFACE\n\n\nThis is the last volume', 'see below, p. 23.'),
         ('contents', 'CONTENTS\n\n\n', ('BEFORE', 'LIST OF MOST IMPORTANT PERSONS\n')),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n', ('BEFORE', 'SUMMARY OF VOLUMES I AND II\n')),
         ('summary', 'SUMMARY OF VOLUMES I AND II\n', 'of a diverting kind, between Genji and the lady with the red nose.'),
         # Murasaki, The Composition of Genji, the NOTES on Genji's household and time-scheme, and notes [1]-[20]
         # (the brief: part 3's long introduction and its Notes; rules 1, 2, 7).
         ('introduction', 'INTRODUCTION\n\n\nMurasaki\n', 'it is improbable\n        that she reached any great age.'),
         ('transcribers_note', 'Transcriber’s Notes\n\n\n 1. Italicised', None)],
    G4: [('half_title', ('NEXT', None), ('LINE',)),
         ('by_same_author', '_BY THE SAME AUTHOR_', 'Tale of Genji.”'),
         ('title_page', 'BLUE TROUSERS\n\n              BEING THE FOURTH PART', ('1928', '\n\n\n\n\n ')),
         ('imprint', '_All rights reserved_', 'UNWIN BROTHERS, LTD., WOKING'),
         ('dedication', 'TO\n\n                             R. C. TREVELYAN', 'R. C. TREVELYAN'),
         ('contents', 'CONTENTS\n\n\n', ('BEFORE', 'LIST OF MOST IMPORTANT PERSONS\n')),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n', ('BEFORE', 'SITUATION AT THE BEGINNING OF\n')),
         ('situation', 'SITUATION AT THE BEGINNING OF\n', 'there is an estrangement\nbetween Genji and Tō no Chūjō.'),
         # A row of asterisks marking a break in chapter V (rule 9); the paragraph break it marks is kept.
         ('separator', '*       *       *       *       *', '*       *       *       *       *'),
         ('transcribers_note', 'Transcriber’s Notes\n\n\n 1. Italicised', None)],
    DY: [('title_page', 'DIARIES OF\n\nCOURT LADIES OF OLD JAPAN', ('1920', '\n\n\n\n[Illustration')),
         ('frontispiece', "[Illustration: COURT LADY'S FULL DRESS IN THE HEIAN PERIOD]",
          ('(For explanation see List of Illustrations)', '\n\n\n\n\nTRANSLATORS')),
         ('translators_note', "TRANSLATORS' NOTE", 'suggestion of the\nJapanese text.'),
         ('contents', 'CONTENTS\n\nINTRODUCTION BY AMY LOWELL', ('APPENDIX', '\n\n\n\nILLUSTRATIONS')),
         ('illustrations_list', 'ILLUSTRATIONS\n\nCOURT LADY', ('BEFORE', 'INTRODUCTION\n\nBY AMY LOWELL')),
         # Amy Lowell's introduction with its one note (the brief; rules 2, 7).
         ('introduction', 'INTRODUCTION\n\nBY AMY LOWELL', 'Translation by Arthur Waley in _Japanese Poetry._'),
         ('half_title', 'DIARIES OF COURT LADIES OF OLD JAPAN', 'DIARIES OF COURT LADIES OF OLD JAPAN'),
         # Another author's pieces (rule 7): the Sarashina diary with its notes, and the Izumi Shikibu diary with its.
         ('other_diary', 'I\n\nTHE SARASHINA DIARY', 'famous for the beauty of its scenery in moonlight.'),
         # The notes [1]-[104] of section II, gathered after its text (rule 2).
         ('notes', '[1] This diary seems to have been jotted down', '[104] Paper doors.'),
         ('other_diary', 'III\n\nTHE DIARY OF IZUMI SHIKIBU', ('BEFORE', 'APPENDIX\n\nA\n\nOLD JAPANESE')),
         ('appendix', 'APPENDIX\n\nA\n\nOLD JAPANESE CALENDAR', ('BEFORE', "End of Project Gutenberg's")),
         ('producer_line', "End of Project Gutenberg's Diaries", 'by Various')],
}

# ───────────────────────── Units ─────────────────────────
# The tale: one unit per chapter, numbered in the tale's order (1-41, 38 absent). Per file: (tale number, Waley's
# numeral, the heading paragraphs exactly as printed, the title, the first note number of the chapter). Each heading
# block is a run of consecutive paragraphs found exactly once among the paragraphs no literal strip covers.
CHAPTERS = {
    G1: [(1, 'I', ['CHAPTER I', 'KIRITSUBO[1]'], 'Kiritsubo', 1),
         (2, 'II', ['CHAPTER II', 'THE BROOM-TREE'], 'The Broom-Tree', 1),
         (3, 'III', ['CHAPTER III', 'UTSUSEMI'], 'Utsusemi', 1),
         (4, 'IV', ['CHAPTER IV', 'YŪGAO'], 'Yūgao', 1),
         (5, 'V', ['CHAPTER V', 'MURASAKI'], 'Murasaki', 1),
         (6, 'VI', ['CHAPTER VI', 'THE SAFFRON-FLOWER'], 'The Saffron-Flower', 1),
         (7, 'VII', ['CHAPTER VII', 'THE FESTIVAL OF RED LEAVES'], 'The Festival of Red Leaves', 1),
         (8, 'VIII', ['CHAPTER VIII', 'THE FLOWER FEAST'], 'The Flower Feast', 1),
         (9, 'IX', ['CHAPTER IX', 'AOI'], 'Aoi', 1)],
    G2: [(10, 'X', ['THE SACRED TREE', 'CHAPTER X', 'THE SACRED TREE'], 'The Sacred Tree', 1),
         (11, 'XI', ['CHAPTER XI', 'THE VILLAGE OF FALLING FLOWERS'], 'The Village of Falling Flowers', 1),
         (12, 'XII', ['CHAPTER XII', 'EXILE AT SUMA'], 'Exile at Suma', 1),
         (13, 'XIII', ['CHAPTER XIII', 'AKASHI'], 'Akashi', 1),
         (14, 'XIV', ['CHAPTER XIV', 'THE FLOOD GAUGE'], 'The Flood Gauge', 1),
         (15, 'XV', ['CHAPTER XV', 'THE PALACE IN THE TANGLED WOODS'], 'The Palace in the Tangled Woods', 1),
         (16, 'XVI', ['CHAPTER XVI', 'A MEETING AT THE FRONTIER'], 'A Meeting at the Frontier', 1),
         (17, 'XVII', ['CHAPTER XVII', 'THE PICTURE COMPETITION'], 'The Picture Competition', 1),
         (18, 'XVIII', ['CHAPTER XVIII', 'THE WIND IN THE PINE-TREES'], 'The Wind in the Pine-Trees', 1)],
    G3: [(19, 'I', ['A WREATH OF CLOUD', 'A WREATH OF CLOUD', 'CHAPTER I', 'A WREATH OF CLOUD'], 'A Wreath of Cloud', 21),
         (20, 'II', ['CHAPTER II', 'ASAGAO'], 'Asagao', 39),
         (21, 'III', ['CHAPTER III', 'THE MAIDEN'], 'The Maiden', 55),
         (22, 'IV', ['CHAPTER IV', 'TAMAKATSURA'], 'Tamakatsura', 95),
         (23, 'V', ['CHAPTER V', 'THE FIRST SONG OF THE YEAR'], 'The First Song of the Year', 114),
         (24, 'VI', ['CHAPTER VI', 'THE BUTTERFLIES'], 'The Butterflies', 138),
         (25, 'VII', ['CHAPTER VII', 'THE GLOW-WORM'], 'The Glow-Worm', 155),
         (26, 'VIII', ['CHAPTER VIII', 'A BED OF CARNATIONS'], 'A Bed of Carnations', 175),
         (27, 'IX', ['CHAPTER IX', 'THE FLARES'], 'The Flares', 189),
         (28, 'X', ['CHAPTER X', 'THE TYPHOON'], 'The Typhoon', 191)],
    G4: [(29, 'I', ['BLUE TROUSERS', 'CHAPTER I', 'THE ROYAL VISIT'], 'The Royal Visit', 1),
         (30, 'II', ['CHAPTER II', 'BLUE TROUSERS'], 'Blue Trousers', 19),
         (31, 'III', ['CHAPTER III', 'MAKIBASHIRA'], 'Makibashira', 24),
         (32, 'IV', ['CHAPTER IV', 'THE SPRAY OF PLUM-BLOSSOM'], 'The Spray of Plum-Blossom', 48),
         (33, 'V', ['CHAPTER V', 'FUJI NO URABA'], 'Fuji no Uraba', 58),
         (34, 'VI', ['CHAPTER VI', 'WAKANA', '(‘Young Shoots’)', 'PART I'], 'Wakana, Part I', 82),
         (35, 'VII', ['CHAPTER VII', 'WAKANA', '(‘Young Shoots’)', 'PART II'], 'Wakana, Part II', 106),
         (36, 'VIII', ['CHAPTER VIII', 'KASHIWAGI'], 'Kashiwagi', 124),
         (37, 'IX', ['CHAPTER IX', 'THE FLUTE'], 'The Flute', 132),
         (39, 'X', ['CHAPTER X', 'YŪGIRI'], 'Yūgiri', 141),
         (40, 'XI', ['CHAPTER XI', 'THE LAW'], 'The Law', 158),
         (41, 'XII', ['CHAPTER XII', 'MIRAGE'], 'Mirage', 166)],
}
# The diary: divided where the text itself breaks, by size, never at an edition label (the brief). Each division is
# (unit id, title, the opening of its first paragraph, the heading paragraphs before it). Part 1 opens the diary under
# its heading; part 2 at a dated entry; part 3 at the turn to the letter-like passage (its portraits of the ladies,
# to "…closed my descriptions of others."); part 4 at a dated entry.
DIARY_HEADS = ['II', 'THE DIARY OF MURASAKI SHIKIBU[1]']
DIARY_DATELINE = 'A.D. 1007-1010'
DIARY_PARTS = [('ms-diary-1', 'Part 1: As the autumn season approaches', 'As the autumn season approaches the Tsuchimikado'),
               ('ms-diary-2', 'Part 2: The first day of the Frost month', 'The first day of the Frost month was the fiftieth'),
               ('ms-diary-3', 'Part 3: Lady Dainagon is very small', 'LADY DAINAGON is very small and refined'),
               ('ms-diary-4', 'Part 4: On the eleventh of the First month', 'On the eleventh of the First month, 1009')]
TOTAL_UNITS = {G1: 9, G2: 9, G3: 10, G4: 12, DY: 4}

# ───────────────────────── Notes (rule 2) ─────────────────────────
NOTE_MARK = re.compile(r'\[\d+\]')
NOTE_PARA = re.compile(r'\[\d+\]')  # a note body: a paragraph opening with its marker (after indentation)
# Note bodies printed inside a chapter's text, not at its end (Blue Trousers, chapter V): each pinned once.
NOTE_INLINE = {G4: ['[68] There is a proverb', '[69] A princess with whom']}
# (markers in the kept text and headings, note bodies counted in the end blocks and inline) per file.
NOTES_EXPECTED = {G1: (151, 152), G2: (167, 166), G3: (176, 175), G4: (179, 178), DY: (110, 103)}  # the diary's [95] body is printed "95\n:", unbracketed
# The diary's years in square brackets, the translators' insertions, not note markers (the notes end at [104]).
DIARY_YEARS = ['[1008]', '[1010]']
# One year printed without brackets, in a sentence of hers whose other dated entries carry their years in the
# translators' brackets: stripped, comma included, as the translators' (rules 1, 15; verifier round 2, R1).
DIARY_YEAR_INLINE = ('On the eleventh of the First month', ', 1009')

# ───────────────────────── The diary's other marks ─────────────────────────
# Square-bracket insertions of the translators (their note: "The words in square brackets have been inserted by the
# translators"), stripped (rule 1; the brief). A whole paragraph in brackets is their label (translators_label);
# every other is an insertion inside a sentence (translators_bracket), whose strip takes the white space before it
# when punctuation follows it, so no space is left before the punctuation.
DIARY_LABELS = 8
DIARY_BRACKETS = 92  # the inline insertions, the two years included
DIARY_ILLUSTRATIONS = 5
DIARY_BRACES = 2  # the two braces of the plum-branch poem's layout, which print a word's two meanings (rule 9)
FOLLOWING_PUNCTUATION = ',.;:!?'
# The producer's correction marks in A Wreath of Cloud (rule 9) and the correction line below each paragraph
# (rule 1): (the marked word as printed, the correction line), each pinned once.
CORRECTIONS = {G3: [('♦Zembō’s', '♦ “Zembo’s” replaced with “Zembō’s”'),
                    ('♦something', '♦ “someting” replaced with “something”'),
                    ('♦Nijō-in', '♦ “Nijo-in” replaced with “Nijō-in”'),
                    ('♦opportunities', '♦ “opportunites” replaced with “opportunities”')]}

# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# Kinds of text not hers, each found by guard_regions() from its own landmarks or shapes, never from the ledger:
# - envelope: outside the kit's envelope;
# - the front and back pieces: from a start landmark to the next landmark (other literals than the ledger's end
#   literals), trailing space removed (LEAK_REGIONS);
# - notes: in the tale, each chapter's trailing run of paragraphs that open with "[n]" or are indented, from the first
#   such paragraph opening with "[n]"; note: any other paragraph opening with "[n] "; note_marker: every other "[n]"
#   of at most three digits;
# - the diary's brackets, scanned bracket by bracket and classed by their content; braces; separator; the producer's
#   correction marks and lines; the diary's dateline.
# G2 takes the same regions (the envelope skipped) and adds the headings, found by shape.
LEAK_REGIONS = {
    G1: [('title_page', 'THE TALE OF GENJI\n', '                                 To\n'),
         ('dedication', 'To\n ', '                              PREFACE'),
         ('preface', 'PREFACE\n', '                              CONTENTS'),
         ('contents', 'CONTENTS\n', '                   LIST OF MOST IMPORTANT PERSONS\n'),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n', '                        GENEALOGICAL TABLES\n'),
         ('genealogical_tables', 'GENEALOGICAL TABLES\n', '                             CHAPTER I\n'),
         ('appendix', 'APPENDIX I\n', '                            APPENDIX II'),
         ('appendix', 'APPENDIX II', 'Transcriber’s'),
         ('transcribers_note', 'Transcriber’s', 'Change List:\n'),
         ('change_list', 'Change List:\n', None)],
    G2: [('title_page', 'THE SACRED TREE\n\n                       BEING', '                                 To\n'),
         ('dedication', 'To\n\n ', '                      PRINTED IN'),
         ('imprint', 'PRINTED IN', '                              PREFACE'),
         ('preface', 'PREFACE\n', '                              CONTENTS'),
         ('contents', 'CONTENTS\n', '                   LIST OF MOST IMPORTANT PERSONS\n'),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n', '                        GENEALOGICAL TABLES\n'),
         ('genealogical_tables', 'GENEALOGICAL TABLES\n', '                       SUMMARY OF VOLUME'),
         ('summary', 'SUMMARY OF VOLUME', '                            INTRODUCTION'),
         ('introduction', 'INTRODUCTION\n', '                          THE SACRED TREE\n\n                             CHAPTER X'),
         ('transcribers_note', 'Transcriber’s', 'Change List:\n'),
         ('change_list', 'Change List:\n', None)],
    G3: [('transcribers_note', 'Transcriber’s Notes\n\n ', '\nA WREATH OF CLOUD\n'),
         ('half_title', 'A WREATH OF CLOUD\n\n\n\n\n                           A WREATH OF CLOUD\n\n                        BEING', '                           A WREATH OF CLOUD\n\n                        BEING'),
         ('title_page', 'A WREATH OF CLOUD\n\n                        BEING', '                       PRINTED IN'),
         ('imprint', 'PRINTED IN', '                                  TO\n'),
         ('dedication', 'TO\n ', '                                PREFACE'),
         ('preface', 'PREFACE\n', '                               CONTENTS'),
         ('contents', 'CONTENTS\n', '                    LIST OF MOST IMPORTANT PERSONS\n'),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n', '                      SUMMARY OF VOLUMES I AND II\n'),
         ('summary', 'SUMMARY OF VOLUMES I AND II\n', '                             INTRODUCTION'),
         ('introduction', 'INTRODUCTION\n', '                          A WREATH OF CLOUD\n\n\n\n\n'),
         ('transcribers_note', 'Transcriber’s Notes\n\n\n', None)],
    G4: [('half_title', 'BLUE TROUSERS\n\n\n\n\n                          _BY', '                          _BY'),
         ('by_same_author', '_BY', '                             BLUE TROUSERS\n\n              BEING'),
         ('title_page', 'BLUE TROUSERS\n\n              BEING', '                         _All'),
         ('imprint', '_All', '                                   TO\n'),
         ('dedication', 'TO\n\n', '                                CONTENTS'),
         ('contents', 'CONTENTS\n', '                     LIST OF MOST IMPORTANT PERSONS\n'),
         ('persons_list', 'LIST OF MOST IMPORTANT PERSONS\n', '                     SITUATION AT THE BEGINNING OF\n'),
         ('situation', 'SITUATION AT THE BEGINNING OF\n', '                             BLUE TROUSERS\n\n                               CHAPTER I'),
         ('transcribers_note', 'Transcriber’s', None)],
    DY: [('title_page', 'DIARIES OF\n', '[Illustration: COURT LADY'),
         ('frontispiece', '[Illustration: COURT LADY', "TRANSLATORS'"),
         ('translators_note', "TRANSLATORS'", 'CONTENTS\n'),
         ('contents', 'CONTENTS\n', 'ILLUSTRATIONS\n'),
         ('illustrations_list', 'ILLUSTRATIONS\n', 'INTRODUCTION\n'),
         ('introduction', 'INTRODUCTION\n', 'DIARIES OF COURT LADIES OF OLD JAPAN\n'),
         ('half_title', 'DIARIES OF COURT LADIES OF OLD JAPAN\n', 'I\n\nTHE SARASHINA'),
         ('other_diary', 'I\n\nTHE SARASHINA', 'II\n\nTHE DIARY OF MURASAKI'),
         ('notes', '[1] This diary', 'III\n\nTHE DIARY OF IZUMI'),
         ('other_diary', 'III\n\nTHE DIARY OF IZUMI', 'APPENDIX\n\nA\n'),
         ('appendix', 'APPENDIX\n\nA\n', 'End of Project'),
         ('producer_line', 'End of Project', None)],
}
GUARD_CHAPTER = re.compile(r'(?m)^[ \t]*CHAPTER [IVXL]+[ \t]*$')
SEPARATOR_SHAPE = re.compile(r'\*(?:[ \t]+\*){4}')
DATELINE_SHAPE = re.compile(r'A\.D\. \d{4}-\d{4}')
# The guard's own list of the punctuation after which an insertion's strip takes the white space before it, written
# apart from FOLLOWING_PUNCTUATION so that a change to the build's list moves no guard (verifier round 1, E1).
GUARD_PUNCTUATION = ('.', ',', ';', ':', '!', '?')
DIARY_NOTES_LAST = 104  # the diary's notes run [1]-[104]: a bracketed number above it is a year
LEAK_EXPECTED = {
    G1: {'envelope': 2, 'title_page': 1, 'dedication': 1, 'preface': 1, 'contents': 1, 'persons_list': 1,
         'genealogical_tables': 1, 'appendix': 2, 'transcribers_note': 1, 'change_list': 1, 'notes': 9,
         'note_marker': 152},
    G2: {'envelope': 2, 'title_page': 1, 'dedication': 1, 'imprint': 1, 'preface': 1, 'contents': 1,
         'persons_list': 1, 'genealogical_tables': 1, 'summary': 1, 'introduction': 1, 'transcribers_note': 1,
         'change_list': 1, 'notes': 9, 'note_marker': 167},
    G3: {'envelope': 2, 'transcribers_note': 2, 'half_title': 1, 'title_page': 1, 'imprint': 1, 'dedication': 1,
         'preface': 1, 'contents': 1, 'persons_list': 1, 'summary': 1, 'introduction': 1, 'notes': 10,
         'note_marker': 176, 'correction_mark': 4, 'correction_note': 4},
    G4: {'envelope': 2, 'half_title': 1, 'by_same_author': 1, 'title_page': 1, 'imprint': 1, 'dedication': 1,
         'contents': 1, 'persons_list': 1, 'situation': 1, 'transcribers_note': 1, 'notes': 12, 'note': 2,
         'note_marker': 179, 'separator': 1},
    DY: {'envelope': 2, 'title_page': 1, 'frontispiece': 1, 'translators_note': 1, 'contents': 1,
         'illustrations_list': 1, 'introduction': 1, 'half_title': 1, 'other_diary': 2, 'notes': 1, 'appendix': 1,
         'producer_line': 1, 'note_marker': 111, 'illustration': 5, 'translators_label': 8,
         'translators_bracket': 92, 'brace': 2, 'dateline': 1, 'translators_year': 1},
}
# Headings for G2, by shape: every paragraph outside the regions with three or more letters and no lower-case
# letter, plus the mixed-case heading shapes below.
MIXED_HEADING_SHAPES = {G1: [], G2: [], G3: [], G4: [re.compile(r'\(‘Young Shoots’\)')],
                        DY: [re.compile(r'II')]}
SITE_SHAPES = {'note_marker': re.compile(r'\[\d+\]'),
               'note': re.compile(r'\[\d+\] [\s\S]+'),
               'notes': re.compile(r'\[\d+\][\s\S]+'),
               'separator': SEPARATOR_SHAPE,
               'dateline': DATELINE_SHAPE,
               'correction_mark': re.compile(r'♦'),
               'correction_note': re.compile(r'♦ “[^”]+” replaced with “[^”]+”'),
               'illustration': re.compile(r'\[Illustration: [^\[\]]+\]'),
               'translators_label': re.compile(r'\[[^\[\]]+\]'),
               'translators_bracket': re.compile(r'\s*\[[^\[\]]+\]'),
               'brace': re.compile(r'\{'), 'translators_year': re.compile(r', \d{4}')}

EXPECTED_LEDGER = {
    G1: {'envelope': 2, 'title_page': 1, 'dedication': 1, 'preface': 1, 'contents': 1, 'persons_list': 1,
         'genealogical_tables': 1, 'appendix': 2, 'transcribers_note': 1, 'change_list': 1, 'heading': 18,
         'note_marker': 152, 'notes': 9},
    G2: {'envelope': 2, 'title_page': 1, 'dedication': 1, 'imprint': 1, 'preface': 1, 'contents': 1,
         'persons_list': 1, 'genealogical_tables': 1, 'summary': 1, 'introduction': 1, 'transcribers_note': 1,
         'change_list': 1, 'heading': 19, 'note_marker': 167, 'notes': 9},
    G3: {'envelope': 2, 'transcribers_note': 2, 'half_title': 1, 'title_page': 1, 'imprint': 1, 'dedication': 1,
         'preface': 1, 'contents': 1, 'persons_list': 1, 'summary': 1, 'introduction': 1, 'heading': 22,
         'note_marker': 176, 'notes': 10, 'correction_mark': 4, 'correction_note': 4},
    G4: {'envelope': 2, 'half_title': 1, 'by_same_author': 1, 'title_page': 1, 'imprint': 1, 'dedication': 1,
         'contents': 1, 'persons_list': 1, 'situation': 1, 'separator': 1, 'transcribers_note': 1, 'heading': 29,
         'note_marker': 179, 'note': 2, 'notes': 12},
    DY: {'envelope': 2, 'title_page': 1, 'frontispiece': 1, 'translators_note': 1, 'contents': 1,
         'illustrations_list': 1, 'introduction': 1, 'half_title': 1, 'other_diary': 2, 'notes': 1, 'appendix': 1,
         'producer_line': 1, 'heading': 2, 'note_marker': 111, 'dateline': 1, 'illustration': 5,
         'translators_label': 8, 'translators_bracket': 92, 'brace': 2, 'translators_year': 1},
}

# Numeric paragraphs kept on purpose: (unit id, flattened paragraph, reason). The kit fails a stale entry.
NUMERIC_KEPT = []

# Kept as printed, each checked present as a paragraph of the kept text: verse and quotations inside her text, and
# the diary's own date lines (rules 6, 7).
KEPT_PARAGRAPHS = {
    G1: ['Strange that the music of your lute, These matchless flowers and all the beauty of the night, Have lured no '
         'other feet to linger at your door!'],
    G2: ['“The Tartar horse neighs into the northern wind; The bird of Yueh nests on the southern bough.”'],
    G3: ['O nightingale, to one that many months, While strangers heard you sing, Has waited for your voice, grudge '
         'not to-day The first song of the year!'],
    G4: ['Come you in quest of her that is no more, O Cuckoo, Who through the drenching rain did hurry from your hill?'],
    DY: ['Tenth day of the Long-moon month.',
         '_Flower-maiden in bloom--_ _Even more beautiful for the bright dew,_ _Which is partial, and never favors me._',
         'The Pleasures of Ten Thousand Ages. The Pleasures of a Peaceful Reign. The Happy Palace.',
         '_love_ _Being notorious for_ _sourness_ _I think none pass by without breaking a branch!_'],
}
# Brackets kept in the clean text, exactly: none in any file.
KEPT_BRACKETS = {G1: [], G2: [], G3: [], G4: [], DY: []}

# Source defects and the producer's changes kept as printed (PENDING, rule 10): (file, exact literal, what it is).
PENDING_NOTES = [
    (G3, '♦Zembō’s first wife', 'A Wreath of Cloud: four words corrected by the producer and marked ♦ ("Zembō’s", '
     '"something", "Nijō-in", "opportunities"); the marks and correction lines are stripped, the corrected words '
     'kept as the file prints them'),
    (G4, 'just told I me', 'Blue Trousers, chapter III: "what you have just told I me" printed with a stray "I"; kept '
     'as printed'),
]

# Terms that must not survive in the kept text, by the category whose strip they guard (plus every stripped
# heading as an exact term).
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Footnote', 'Illustration', 'Transcriber']
GENJI_TERMS = {'title_page': ['HOUGHTON', 'Riverside Press', 'Translated from the Japanese', 'TRANSLATED FROM'],
               'dedication': ['BERYL', 'MacCARTHY', 'MORTIMER', 'TREVELYAN'],
               'preface': ['Madame Omori', 'Catholic terms', 'Mr. R. C. Trevelyan', 'Note on Pronunciation'],
               'contents': ['PAGE'], 'persons_list': ['(ALPHABETICAL)'],
               'genealogical_tables': ['│', '┌', '└', '├'],
               'summary': ['SUMMARY OF', 'lady with the red nose'],
               'introduction': ['Bamboo-cutter', 'Hakubunkwan', 'Tametoki', 'Wuthering', 'Blue Cover Copy'],
               'appendix': ['Vestal Virgins of Ise and Kamo', 'Toyosuku', 'Murasaki born'],
               'transcribers_note': ['Transcriber', 'Italicized text', 'Italicised words'],
               'change_list': ['changed to'], 'notes': ['See above, p.', 'See vol.', 'Giles', 'Moto-ori', 'Nō Plays'],
               'note': ['Augo', 'morganatically'], 'note_marker': ['[1]', '[2]', '[3]'],
               'imprint': ['PRINTED IN GREAT BRITAIN', 'All rights reserved', 'UNWIN'],
               'half_title': [], 'by_same_author': ['BY THE SAME AUTHOR', 'Chapters 1 to 9'],
               'situation': ['SITUATION AT THE BEGINNING'], 'separator': ['*       *'],
               'correction_mark': ['♦'], 'correction_note': ['replaced with']}
CONTAMINATION = {
    G1: {k: GENJI_TERMS[k] for k in ('title_page', 'dedication', 'preface', 'contents', 'persons_list',
                                     'genealogical_tables', 'appendix', 'transcribers_note', 'change_list', 'notes',
                                     'note_marker')},
    G2: {k: GENJI_TERMS[k] for k in ('title_page', 'dedication', 'imprint', 'preface', 'contents', 'persons_list',
                                     'genealogical_tables', 'summary', 'introduction', 'transcribers_note',
                                     'change_list', 'notes', 'note_marker')},
    G3: {k: GENJI_TERMS[k] for k in ('transcribers_note', 'half_title', 'title_page', 'imprint', 'dedication',
                                     'preface', 'contents', 'persons_list', 'summary', 'introduction', 'notes',
                                     'note_marker', 'correction_mark', 'correction_note')},
    G4: {k: GENJI_TERMS[k] for k in ('half_title', 'by_same_author', 'title_page', 'imprint', 'dedication',
                                     'contents', 'persons_list', 'situation', 'separator', 'transcribers_note',
                                     'notes', 'note', 'note_marker')},
    DY: {'title_page': ['ANNIE SHEPLEY OMORI', 'KOCHI DOI', 'HOUGHTON'], 'frontispiece': ['FULL DRESS'],
         'translators_note': ["TRANSLATORS'", 'words in square brackets'], 'contents': ['THE SARASHINA DIARY'],
         'illustrations_list': ['Kokushi Daijiten', 'Colored Frontispiece'],
         'introduction': ['Amy Lowell', 'AMY LOWELL', 'Japanese Poetry'], 'half_title': ['COURT LADIES OF OLD JAPAN'],
         'other_diary': ['Takasué', 'Obásuté', 'Deutzia month', 'SARASHINA'],
         'notes': ['Tonearasoi:', 'Misu:', 'Paper doors', 'First meaning'],
         'appendix': ['OLD JAPANESE CALENDAR', 'Lunar Calendar'], 'producer_line': ['End of Project'],
         'note_marker': ['[1]', '[2]', '[3]'], 'dateline': ['A.D. 1007'],
         'illustration': ['List of Illustrations', 'AZUMAYA STYLE', "NOBLEMAN'S CARRIAGE"],
         'translators_label': ['Here an interval', 'The following eleven paragraphs', 'abrupt transition',
                               'Her answer', 'nearly one year elapses'],
         'translators_bracket': ['[', ']', 'i.e. the', 'literal translation', 'Japanese expression signifying'],
         'brace': ['{', '}'], 'translators_year': ['1009']},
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
        if isinstance(first, tuple) and first[0] == 'NEXT':
            anchor = start if first[1] is None else unique(s, first[1], start, end) + len(first[1])
            x = anchor + len(s[anchor:end]) - len(s[anchor:end].lstrip())
        elif isinstance(first, tuple):
            x = unique(s, first[0], unique(s, first[1], start, end), end)
        else:
            x = unique(s, first, start, end)
        if last is None:
            y = start + len(s[start:end].rstrip())
        elif last == ('LINE',):
            y = s.index('\n', x)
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

def heading_block(paras, s, literals):
    """The spans of the one run of consecutive paragraphs equal to `literals`."""
    texts = [s[x:y] for x, y in paras]
    hits = [i for i in range(len(paras) - len(literals) + 1) if texts[i:i + len(literals)] == literals]
    require(len(hits) == 1, f'Heading block found {len(hits)} times, not once: {literals}')
    return paras[hits[0]:hits[0] + len(literals)]


def unit_specs(n, s, paras):
    """[(unit id, work, division, locator tail, heading paragraph spans, start, first note)] in printed order."""
    specs = []
    if n in GENJI:
        for number, numeral, heads, title, first_note in CHAPTERS[n]:
            block = heading_block(paras, s, heads)
            specs.append((f'ms-genji-{number:02d}', W_GENJI, f'Chapter {number}: {title}',
                          f' (Waley, {VOLUME[n]}, chapter {numeral})', block, block[0][0], first_note))
    else:
        block = heading_block(paras, s, DIARY_HEADS + [DIARY_DATELINE])
        for i, (uid, division, opening) in enumerate(DIARY_PARTS):
            at = [x for x, y in paras if s.startswith(opening, x)]
            require(len(at) == 1, f'pg{n}: diary division found {len(at)} times: {opening!r}')
            specs.append((uid, W_DIARY, division, '', block[:2] if i == 0 else [], block[0][0] if i == 0 else at[0],
                          None))
    require(len(specs) == TOTAL_UNITS[n], f'pg{n}: {len(specs)} units')
    return specs


# ───────────────────────── Notes: the ledger's way ─────────────────────────

def notes_to_ledger(n, s, units, ledger, covered):
    """Each chapter's end block of notes: from the last paragraph of the chapter opening with its first note's marker
    to the last non-space before the next strip or the chapter's end. Then the inline note bodies, and the markers."""
    bodies = 0
    for u in units:
        if u['first_note'] is None:
            continue
        paras = [(x, y) for x, y in paragraph_spans(s, u['start'], u['end']) if not covered(x, y)]
        opening = f'[{u["first_note"]}]'
        at = [x for x, y in paras if s[x:x + len(opening)] == opening]
        require(at, f'{u["unit_id"]}: no note block opening {opening}')
        x = at[-1]
        nxt = min([a for a, b, r in ledger if a > x] + [u['end']])
        y = x + len(s[x:nxt].rstrip())
        require(y <= u['end'], f'{u["unit_id"]}: note block past the chapter')
        ledger.add(x, y, 'notes')
        bodies += len([1 for p, q in paragraph_spans(s, x, y) if NOTE_PARA.match(s, p)])
    for literal in NOTE_INLINE.get(n, []):
        x = unique(s, literal, units[0]['start'], units[-1]['end'])
        stop = re.compile(r'\n[ \t]*\n').search(s, x)
        ledger.add(x, stop.start(), 'note')
        bodies += 1
    if n == DY:  # the diary's notes are one literal strip; count its bodies
        a, b, _ = next(e for e in ledger if e[2]['category'] == 'notes')
        bodies += len([1 for p, q in paragraph_spans(s, a, b) if NOTE_PARA.match(s, p)])
    markers = 0
    for m in NOTE_MARK.finditer(s, units[0]['start'], units[-1]['end']):
        if covered(m.start(), m.end()):
            continue
        ledger.add(m.start(), m.end(), 'note_marker')
        markers += 1
    require((markers, bodies) == NOTES_EXPECTED[n], f'pg{n}: notes (markers, bodies) {(markers, bodies)}')
    return bodies, markers


def diary_marks_to_ledger(s, units, ledger, covered):
    """The diary's illustrations, the translators' labels and insertions (the years first), and the braces."""
    lo, hi = units[0]['start'], units[-1]['end']
    counts = Counter()
    for m in re.finditer(r'\[Illustration:', s[lo:hi]):
        x = lo + m.start()
        if not covered(x):
            ledger.add(x, balanced(s, x, '[', ']', hi), 'illustration')
            counts['illustration'] += 1
    for x, y in paragraph_spans(s, lo, hi):
        if not covered(x, y) and re.fullmatch(r'\[[^\[\]]+\]', s[x:y]):
            ledger.add(x, y, 'translators_label')
            counts['translators_label'] += 1
    def insertion(x, y):
        if s[y:y + 1] in tuple(FOLLOWING_PUNCTUATION):  # the white space before it goes with it
            x = x - (len(s[lo:x]) - len(s[lo:x].rstrip()))
        ledger.add(x, y, 'translators_bracket')
        counts['translators_bracket'] += 1

    for literal in DIARY_YEARS:
        x = unique(s, literal, lo, hi)
        insertion(x, x + len(literal))
    for m in re.finditer(r'\[[^\[\]]+\]', s[lo:hi]):
        x, y = lo + m.start(), lo + m.end()
        if not covered(x, y) and not NOTE_MARK.fullmatch(m.group()):
            insertion(x, y)
    context, year = DIARY_YEAR_INLINE
    x = unique(s, context + year, lo, hi) + len(context)
    ledger.add(x, x + len(year), 'translators_year')
    counts['translators_year'] += 1
    for m in re.finditer(r'\{', s[lo:hi]):
        if not covered(lo + m.start()):
            ledger.add(lo + m.start(), lo + m.end(), 'brace')
            counts['brace'] += 1
    require(counts == Counter(illustration=DIARY_ILLUSTRATIONS, translators_label=DIARY_LABELS, translators_year=1,
                              translators_bracket=DIARY_BRACKETS, brace=DIARY_BRACES), f'diary marks {dict(counts)}')
    return dict(counts)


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

    paras = paragraph_spans(s, start, end)
    if n in GENJI:
        # Each chapter: from its CHAPTER line to the next, or to the first region after it. Its notes: by their own
        # numbering, from the chapter's last paragraph opening with "[n]" back while each earlier such paragraph has a
        # lower number or the same (two bodies numbered [18] in chapter 7), to the chapter's last paragraph.
        lines = [m.start() for m in GUARD_CHAPTER.finditer(s, start, end)]
        for i, h in enumerate(lines):
            stop = min([a for a, b, _ in regions if a > h] + ([lines[i + 1]] if i + 1 < len(lines) else []))
            mine = [(x, y) for x, y in paras if h <= x and y <= stop]
            bodies = [(x, int(m[1])) for x, y in mine for m in [re.match(r'\[(\d+)\]', s[x:y])] if m]
            if not bodies:
                continue
            k = len(bodies) - 1
            while k > 0 and bodies[k - 1][1] <= bodies[k][1]:
                k -= 1
            regions.append((bodies[k][0], mine[-1][1], 'notes'))
        for x, y in paras:
            if outside(x, y) and re.match(r'\[\d+\] ', s[x:y]):
                regions.append((x, y, 'note'))
            elif outside(x, y) and SEPARATOR_SHAPE.fullmatch(s[x:y]):
                regions.append((x, y, 'separator'))
        # The producer's correction lines, then its marks.
        for m in re.finditer('♦', s[start:end]):
            x = start + m.start()
            if not outside(x, x + 1):
                continue
            if s[x:x + 3] == '♦ “':
                regions.append((x, s.find('\n', x) if s.find('\n', x) >= 0 else end, 'correction_note'))
            elif all(not (a <= x < b) for a, b, k in regions if k == 'correction_note'):
                regions.append((x, x + 1, 'correction_mark'))
    else:
        for x, y in paras:
            if outside(x, y) and DATELINE_SHAPE.fullmatch(s[x:y]):
                regions.append((x, y, 'dateline'))
        # A year set off by commas inside a sentence: ", 1009,".
        for m in re.finditer(r', \d{4}(?=, )', s[start:end]):
            if outside(start + m.start(), start + m.end()):
                regions.append((start + m.start(), start + m.end(), 'translators_year'))
        # Every square bracket outside the regions, to its balanced close: an illustration, a note marker (a number
        # no higher than the last note), a whole paragraph (a label), or an insertion in a sentence.
        i = start
        while True:
            x = s.find('[', i, end)
            if x < 0:
                break
            y = balanced(s, x, '[', ']', end)
            i = y
            if not outside(x, y):
                continue
            inner = s[x + 1:y - 1]
            line_start = s.rfind('\n', 0, x) + 1
            para_end = re.compile(r'\n[ \t]*\n').search(s, y)
            whole = (not s[line_start:x].strip() and s[x - 2:x] in ('\n\n',) and
                     (para_end is not None and not s[y:para_end.start()].strip()))
            if inner.startswith('Illustration:'):
                regions.append((x, y, 'illustration'))
            elif inner.isdigit() and int(inner) <= DIARY_NOTES_LAST:
                regions.append((x, y, 'note_marker'))
            elif whole:
                regions.append((x, y, 'translators_label'))
            else:
                a = x
                if y < len(s) and s[y] in GUARD_PUNCTUATION:
                    while a > 0 and s[a - 1] in ' \t\n':
                        a -= 1
                regions.append((a, y, 'translators_bracket'))
        for m in re.finditer(r'\{', s[start:end]):
            if outside(start + m.start(), start + m.end()):
                regions.append((start + m.start(), start + m.end(), 'brace'))
    if n in GENJI:
        for m in re.finditer(r'\[\d{1,3}\]', s[start:end]):
            x = start + m.start()
            if outside(x, x + len(m.group())):
                regions.append((x, x + len(m.group()), 'note_marker'))
    found = Counter(k for _, _, k in regions)
    require(dict(found) == LEAK_EXPECTED[n], f'pg{n}: guard regions {dict(found)}')
    # Headings by shape (G2 only): split around any note marker they carry.
    heads = []
    marker_spans = [(x, y) for x, y, k in regions if k == 'note_marker']
    for x, y in paras:
        t = s[x:y]
        if any(x < b and a < y for a, b, k in regions if k != 'note_marker'):
            continue
        letters = sum(c.isalpha() for c in t)
        mixed = any(p.fullmatch(t) for p in MIXED_HEADING_SHAPES[n])
        if (letters >= 3 and not any(c.islower() for c in t)) or mixed:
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

    # 2. Units and their heading paragraphs (a note marker in a heading goes to the ledger as a marker).
    paras = [(x, y) for x, y in paragraph_spans(s, start, end) if not covered(x, y)]
    units = []
    for uid, work, division, tail, heads, at, first_note in unit_specs(n, s, paras):
        printed = []
        for x, y in heads:
            cursor = x
            for m in NOTE_MARK.finditer(s, x, y):
                ledger.add(*trimmed(s, cursor, m.start()), 'heading')
                ledger.add(m.start(), m.end(), 'note_marker')
                cursor = m.end()
            if trimmed(s, cursor, y):
                ledger.add(*trimmed(s, cursor, y), 'heading')
            printed.append(s[x:y])
        title = f'{work}, {division}'
        locator = f'{work} ({DATE_LABEL}), {division}{tail}'
        units.append(dict(unit_id=uid, work=work, title=title, locator=locator, start=at, headings=printed,
                          first_note=first_note))
    if n == DY:
        x = unique(s, DIARY_DATELINE, start, end)
        ledger.add(x, x + len(DIARY_DATELINE), 'dateline')
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. The producer's correction marks and lines (A Wreath of Cloud); the separator is a literal strip.
    for word, line in CORRECTIONS.get(n, []):
        x = unique(s, word, start, end)
        ledger.add(x, x + 1, 'correction_mark')
        x = unique(s, line, start, end)
        ledger.add(x, x + len(line), 'correction_note')

    # 4. The diary's marks, before the notes (its years in brackets are not markers).
    marks = diary_marks_to_ledger(s, units, ledger, covered) if n == DY else {}

    # 5. Notes (rule 2).
    bodies, markers = notes_to_ledger(n, s, units, ledger, covered)
    ledger.check_overlap()

    # 6. Each unit's kept text: the kit's complement (the join rule and its guard inside it), the guard run again on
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
                                date=DATE, date_label=DATE_LABEL, basis=BASIS,
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], paragraphs=len(text.split('\n\n')),
                                word_count=len(text.split())))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 7. The kit's guards, over regions found apart from the ledger. The kept text goes to G1 paragraph by paragraph.
    regions, head_regions = guard_regions(n, s, start, end)
    # G1 reads the raw text with the note markers it found deleted, and every other region kept as a region: a
    # marker is a number, never a shingle of its own, but left in place it splits her sentence, and the kept text's
    # shingles across it ("The beaten stuffs were like…", printed "beaten[57] stuffs") then match only the
    # introduction that quotes them (Amy Lowell quotes the diary in this translation).
    marks = sorted((x, y) for x, y, k in regions if k == 'note_marker')

    def unmarked(p):
        return p - sum(min(y, p) - x for x, y in marks if x < p)
    s_unmarked, cursor = [], 0
    for x, y in marks:
        s_unmarked.append(s[cursor:x])
        cursor = y
    s_unmarked = ''.join(s_unmarked) + s[cursor:]
    leak = leak_guard(s_unmarked, [(unmarked(u['start']), unmarked(u['end'])) for u in units],
                      [(unmarked(x), unmarked(y), k) for x, y, k in regions if k != 'note_marker'],
                      [p for t in bodies_out for p in t.split('\n\n')])
    sites = site_exact(s, ledger, [r for r in regions if r[2] != 'envelope'] + head_regions, body, SITE_SHAPES)
    GUARD_NOTES[n] = dict(leak=leak, sites=sites)

    # 8. Ledger counts and conservation.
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

    # 9. Contamination: per-category terms, then every stripped heading (and each of its lines) as an exact term.
    terms = dict(CONTAMINATION[n], envelope=COMMON_TERMS)
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] in ('heading', 'half_title'):
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraph_set = {flat(p) for p in body.split('\n\n')}
    heading_hits = sorted(t for t in heading_terms if t in paragraph_set or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS[n]:
        require(p in paragraph_set, f'pg{n}: kept paragraph missing {p!r}')

    # 10. Brackets kept: an exact inventory (none).
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS[n] and body.count('[') == body.count(']') == len(kept_brackets)
            and '{' not in body and '♦' not in body, f'pg{n} kept brackets {kept_brackets}')
    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f == n:
            x = unique(s, literal, start, end)
            pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), unit=owner(x), kind=kind,
                                covered_by=covered(x + 1, x + len(literal)) or 'kept', preview=flat(s[x:x + 60])[:60]))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], translator=TRANSLATOR[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars),
        notes=dict(bodies=bodies, markers=markers), diary_marks=marks,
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
    require(manifest['figure_id'] == 'murasaki_shikibu', 'Manifest figure mismatch')
    require(manifest['author'] == 'Murasaki Shikibu', 'Manifest author must be exactly "Murasaki Shikibu"')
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
    chronology = [(u['unit_id'], u['date'], u['date_label'], u['basis']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c['date'], c['date_label'], c['basis']) for c in manifest['chronology']['units']] ==
            chronology, 'Manifest chronology differs')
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
              f'as hers {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {total}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
