"""Verify Nietzsche's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/friedrich_nietzsche/acquire.py

Reads data/raw/pg{51356,51935,52124,1998,4363,52319,52263,52190}.txt (fetched by hand with fetch.sh),
writes data/clean/<name>.txt and data/strip_report.json.

pg51356 The Birth of Tragedy (Haussmann, Levy vol. 1): the Attempt at Self-Criticism, the Foreword to
        Richard Wagner and sections 1-25; the title page, contents, E. Forster-Nietzsche's introduction, the
        appendix (late notes) and the translator's note stripped.
pg51935 Human, All-Too-Human, Part I (Zimmern, Levy vol. 6): the Preface, the nine divisions and the
        epode; the title page, contents and J. M. Kennedy's introduction stripped.
pg52124 The Joyful Wisdom (Common; verse by Cohn and Petre; Levy vol. 10): the Preface, the Prelude in
        Rhyme, Books I-V and the Songs of Prince Free-as-a-Bird; Levy's editorial note stripped.
pg1998  Thus Spake Zarathustra (Common): the Prologue, the eighty discourses and the mottoes of Parts II-IV;
        E. Forster-Nietzsche's introduction and Ludovici's appendix of notes stripped.
pg4363  Beyond Good and Evil (Zimmern, a modernised reprint): the Preface, Chapters I-IX and the aftersong;
        the transcriber's note stripped.
pg52319 The Genealogy of Morals (Samuel, Levy vol. 13): the Preface and the three essays; Levy's note and
        "Peoples and Countries (Fragment)" stripped.
pg52263 Twilight of the Idols and The Antichrist (Ludovici, Levy vol. 16); Ludovici's preface, "The End."
        and the Eternal Recurrence with the Explanatory Notes to Zarathustra stripped.
pg52190 Ecce Homo (Ludovici, Levy vol. 17): the Preface and the four chapters; Ludovici's introduction and
        the whole Poetry section with the Hymn to Life stripped.

Every note is stripped, marker and body (rule 2). Every span is located by an audited literal context
(`unique` within the envelope), or found by shape and pinned by count; never by line number. Headings
are stripped and carried in unit titles and locators; section numbers and the titles printed with them
stay in the text as the first line of their section (rule 3, owner). The kit's guards run on every file.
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

BASE = Path('corpora/friedrich_nietzsche')
BT, HAH, JW, Z, BGE, GM, TI, EH = 51356, 51935, 52124, 1998, 4363, 52319, 52263, 52190
ORDER = (BT, HAH, JW, Z, BGE, GM, TI, EH)
SHA = {BT: 'd0b6472e892b22d7ea2d2225e7bcb77cded52ed7dd81360e5f8a2b4b794f5026',
       HAH: 'fbc53b7fa392e9456763f9c8cd07c95ddeba422e0abf67fb16f417091a3da391',
       JW: '9041467a0fb77162f3092cfc66a408782040ffb7d274e4c743196d4ca8e8bb43',
       Z: '0854ebabe235d46c8e5e099418c5189b1df0848898c552009b70d924b9065d05',
       BGE: '6ee088f717d3760036086f108c03d57588036c9d344b7d71edbef4e631bd374a',
       GM: '90ab67b3c15fb8a4220f36b559514098e33f43d58e4403405575949c039c1cba',
       TI: 'bfd748bea81c996cb90ad48e90525b0aa9210433aa36f74249c1eba0da1f0fca',
       EH: '0592da1b1cba40b3634a968ca5af7ac5f96e70499e3e4f67a32b76bfefebe0c8'}
BYTES = {BT: 353566, HAH: 586246, JW: 537967, Z: 682920, BGE: 408794, GM: 358579, TI: 454385, EH: 303691}
NAME = {BT: 'birth_of_tragedy', HAH: 'human_all_too_human', JW: 'joyful_wisdom', Z: 'zarathustra',
        BGE: 'beyond_good_and_evil', GM: 'genealogy_of_morals', TI: 'twilight_antichrist', EH: 'ecce_homo'}
TRANSLATOR = {BT: 'William A. Haussmann', HAH: 'Helen Zimmern; the epode T. Common',
              JW: 'Thomas Common; verse by Paul V. Cohn and Maude D. Petre', Z: 'Thomas Common',
              BGE: 'Helen Zimmern; the aftersong L. A. Magnus', GM: 'Horace B. Samuel',
              TI: 'Anthony M. Ludovici', EH: 'Anthony M. Ludovici'}

W_BT, W_HAH, W_JW, W_Z = 'The Birth of Tragedy', 'Human, All-Too-Human', 'The Joyful Wisdom', 'Thus Spake Zarathustra'
W_BGE, W_GM, W_TI, W_AC, W_EH = ('Beyond Good and Evil', 'The Genealogy of Morals', 'Twilight of the Idols',
                                 'The Antichrist', 'Ecce Homo')
BASIS = {
    'bt': 'First published in German, Leipzig, 1872; tr. William A. Haussmann (Levy, vol. 1).',
    'bt-attempt': 'Written for the new edition of 1886 and first published in it; tr. Haussmann (Levy, vol. 1).',
    'hah': 'First published in German, Chemnitz, 1878; tr. Helen Zimmern (Levy, vol. 6).',
    'hah-preface': 'Added in the second edition, 1886; tr. Zimmern (Levy, vol. 6).',
    'hah-epode': 'Added in the second edition, 1886; tr. T. Common (Levy, vol. 6).',
    'jw': 'First published in German, Chemnitz, 1882; tr. Thomas Common, verse by Paul V. Cohn and Maude D. Petre '
          '(Levy, vol. 10).',
    'jw-1887': 'Added in the second edition, Leipzig, 1887; tr. Common, verse by Cohn and Petre (Levy, vol. 10).',
    'z1': 'Part I, first published 1883; tr. Thomas Common.',
    'z2': 'Part II, first published 1883; tr. Thomas Common.',
    'z3': 'Part III, first published 1884; tr. Thomas Common.',
    'z4': 'Part IV, privately printed 1885; tr. Thomas Common.',
    'bge': 'First published in German, Leipzig, 1886; tr. Helen Zimmern, in a modernised reprint of the Levy text; '
           'the aftersong tr. L. A. Magnus.',
    'gm': 'First published in German, Leipzig, 1887; tr. Horace B. Samuel (Levy, vol. 13).',
    'ti': 'First published in German, Leipzig, 1889; tr. Anthony M. Ludovici (Levy, vol. 16).',
    'ac': 'Written 1888, unpublished in his life; first published 1895; tr. Anthony M. Ludovici (Levy, vol. 16).',
    'eh': 'Written 1888, unpublished in his life; first published 1908; tr. Anthony M. Ludovici (Levy, vol. 17).',
}

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal or None): from the start literal's first character to the end
# literal's last, or to the last non-space before the envelope's end; the start unique in the envelope,
# the end unique from the start onward. A strip of one literal names it twice.
STRIPS = {
    BT: [('title_page', 'FRIEDRICH NIETZSCHE\n\nTHE\n\nBIRTH OF TRAGEDY', 'EDINBURGH: AND LONDON\n\n1910'),
         ('contents', 'CONTENTS.\n\n    BIOGRAPHICAL INTRODUCTION', '    FOREWORD TO RICHARD WAGNER\n    THE BIRTH OF TRAGEDY'),
         # E. Forster-Nietzsche's introduction, her signature and date, and Ludovici's note on it (rule 7).
         ('introduction', 'INTRODUCTION.[1]', 'translated and arranged by Mr. A. M. Ludovici.'),
         # Nietzsche's late notes printed from his sister's biography, the translator's preface to them, their
         # notes, the facsimile and the translator's note (rules 1, 7, 11, 15).
         ('appendix', 'APPENDIX.\n\n\n[Late in the year 1888', 'WILLIAM AUGUST HAUSSMANN, A.B., Ph.D.')],
    HAH: [('title_page', 'HUMAN\n\nALL-TOO-HUMAN\n\n_A BOOK FOR FREE SPIRITS_', 'EDINBURGH: AND LONDON\n\n1909'),
          ('contents', 'CONTENTS.\n\n\n    INTRODUCTION', '    AN EPODE--AMONG FRIENDS'),
          ('introduction', 'INTRODUCTION.\n\n\n', 'appear only on a dark\nand sombre background."--J.M.K.]'),
          # A translator credit printed as a line of the text: the edition's label (rule 9).
          ('credit', '(Translated by T. COMMON.)', '(Translated by T. COMMON.)')],
    JW: [('title_page', 'THE JOYFUL WISDOM\n\n("LA GAYA SCIENZA")', 'EDINBURGH: AND LONDON\n\n1910'),
         ('contents', 'CONTENTS\n\n    EDITORIAL NOTE', '    APPENDIX: SONGS OF PRINCE FREE-AS-A-BIRD'),
         ('editorial_note', 'EDITORIAL NOTE\n\n\n"The Joyful Wisdom," written in 1882', 'Rhyme" is borrowed from Goethe.'),
         ('producer_line', "End of Project Gutenberg's The Joyful Wisdom, by Friedrich Wilhelm Nietzsche",
          "End of Project Gutenberg's The Joyful Wisdom, by Friedrich Wilhelm Nietzsche")],
    Z: [('title_page', 'THUS SPAKE ZARATHUSTRA\n\nA BOOK FOR ALL AND NONE', 'Translated By Thomas Common'),
        ('contents', 'CONTENTS.\n\n\n     INTRODUCTION BY MRS FORSTER-NIETZSCHE.',
         '     Notes on “Thus Spake Zarathustra” by Anthony M. Ludovici.'),
        ('introduction', 'INTRODUCTION BY MRS FORSTER-NIETZSCHE.\n\nHOW ZARATHUSTRA CAME INTO BEING.',
         'Nietzsche Archives,\n\nWeimar, December 1905.'),
        ('appendix', 'APPENDIX.\n\n\nNOTES ON “THUS SPAKE ZARATHUSTRA” BY ANTHONY M. LUDOVICI.', None)],
    BGE: [('title_page', 'BEYOND GOOD AND EVIL\n\nBy Friedrich Nietzsche', 'Translated by Helen Zimmern'),
          ('transcribers_note', "TRANSCRIBER'S NOTE ABOUT THIS E-TEXT EDITION:", '"Sceptic" was changed to "skeptic."'),
          ('contents', 'TABLE OF CONTENTS', '    FROM THE HEIGHTS (POEM TRANSLATED BY L.A. MAGNUS)'),
          # The aftersong's byline and translator credit, printed as lines of the text (rule 9).
          ('credit', 'By F W Nietzsche', 'By F W Nietzsche'),
          ('credit', 'Translated by L. A. Magnus', 'Translated by L. A. Magnus')],
    GM: [('title_page', 'THE GENEALOGY OF MORALS\n\nA POLEMIC', 'EDINBURGH: AND LONDON\n\n1913'),
         ('editorial_note', "EDITOR'S NOTE.\n\n\nIn 1887", 'contributions\nto sacerdotal psychology.'),
         ('contents', 'CONTENTS.\n\nFIRST ESSAY.', 'PEOPLES AND COUNTRIES. Translated by J. M. Kennedy'),
         # Notebook fragments for Beyond Good and Evil, with Kennedy's heading and note (rules 1, 11, 15).
         ('fragment', 'PEOPLES AND COUNTRIES. Translated by J. M. KENNEDY.', None)],
    TI: [('title_page', 'THE TWILIGHT OF THE IDOLS\n\nBY', 'EDINBURGH: AND LONDON\n\n1911'),
         ('contents', 'CONTENTS\n\n    TWILIGHT OF THE IDOLS', '    NOTES TO ZARATHUSTRA'),
         ('translators_preface', 'TRANSLATOR’S PREFACE\n\n\n_The Twilight of the Idols_ was written',
          'more than a merely intellectual movement.\n\nANTHONY M. LUDOVICI.'),
         # The edition's end mark before The Hammer Speaketh (rules 9, 15).
         ('end_mark', 'THE END.', 'THE END.'),
         # The Eternal Recurrence and the Explanatory Notes to Zarathustra, notebook selections, with
         # Ludovici's preface to them (rules 1, 11, 15), to the envelope's end.
         ('notebook', 'THE ETERNAL RECURRENCE\n\nAND\n\nEXPLANATORY NOTES', None)],
    EH: [('title_page', "ECCE HOMO\n\n(_NIETZSCHE'S AUTOBIOGRAPHY_)", 'EDINBURGH: AND LONDON\n\n1911'),
         ('contents', "CONTENTS\n\n\nTRANSLATOR'S INTRODUCTION\nAUTHOR'S PREFACE", 'HYMN TO LIFE, COMPOSED BY F. NIETZSCHE'),
         ('introduction', "TRANSLATOR'S INTRODUCTION\n\n\n", 'confronted everything truly great.\n\nANTHONY M. LUDOVICI.'),
         # The Editorial Note to Poetry, the whole Poetry section and the Hymn to Life (rules 1, 7, 11, 15).
         ('poetry', 'EDITORIAL NOTE TO POETRY\n\n\nThe editor', None)],
}

# ───────────────────────── Units ─────────────────────────
# Each unit: (unit id, work, division, date, basis key, heads, numbering). heads: the heading paragraphs
# that open it, in order, each a literal alone on its lines (or (literal, the words that follow it) where
# the literal alone recurs); a unit with no heading opens at a kept literal given as ('START', literal).
# numbering: 'dot' (a number line "12."), 'bare' (a number line "12"), 'inline' ("12. text" opening the
# paragraph, rendered as the number line "12." and its text on the next line),
# paragraph), 'prelude' (a number line, then the poem's title paragraph), 'stanza' (verse stanza numbers,
# kept as run-in lines, no locator), 'songs' (unnumbered poem titles, kept as run-in lines), or None.
Z_TITLES = [
    'The Three Metamorphoses', 'The Academic Chairs of Virtue', 'Backworldsmen', 'The Despisers of the Body',
    'Joys and Passions', 'The Pale Criminal', 'Reading and Writing', 'The Tree on the Hill', 'The Preachers of Death',
    'War and Warriors', 'The New Idol', 'The Flies in the Market-place', 'Chastity', 'The Friend',
    'The Thousand and One Goals', 'Neighbour-Love', 'The Way of the Creating One', 'Old and Young Women',
    'The Bite of the Adder', 'Child and Marriage', 'Voluntary Death', 'The Bestowing Virtue',
    'The Child with the Mirror', 'In the Happy Isles', 'The Pitiful', 'The Priests', 'The Virtuous', 'The Rabble',
    'The Tarantulas', 'The Famous Wise Ones', 'The Night-Song', 'The Dance-Song', 'The Grave-Song', 'Self-Surpassing',
    'The Sublime Ones', 'The Land of Culture', 'Immaculate Perception', 'Scholars', 'Poets', 'Great Events',
    'The Soothsayer', 'Redemption', 'Manly Prudence', 'The Stillest Hour', 'The Wanderer',
    'The Vision and the Enigma', 'Involuntary Bliss', 'Before Sunrise', 'The Bedwarfing Virtue', 'On the Olive-Mount',
    'On Passing-by', 'The Apostates', 'The Return Home', 'The Three Evil Things', 'The Spirit of Gravity',
    'Old and New Tables', 'The Convalescent', 'The Great Longing', 'The Second Dance-Song', 'The Seven Seals',
    'The Honey Sacrifice', 'The Cry of Distress', 'Talk with the Kings', 'The Leech', 'The Magician',
    'Out of Service', 'The Ugliest Man', 'The Voluntary Beggar', 'The Shadow', 'Noontide', 'The Greeting',
    'The Supper', 'The Higher Man', 'The Song of Melancholy', 'Science', 'Among Daughters of the Desert',
    'The Awakening', 'The Ass-Festival', 'The Drunken Song', 'The Sign']
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']
# A discourse heading of pg1998: Common's numeral and the title, in capitals (the numeral is the edition's).
Z_HEAD = re.compile(r'(?m)^([IVXL]+)\. ([A-Z][A-Z’\'\- ]+)\.$')
Z_PARTS = [(1, 22, 'I', '1883', 'z1'), (23, 44, 'II', '1883', 'z2'), (45, 60, 'III', '1884', 'z3'),
           (61, 80, 'IV', '1885', 'z4')]
Z_PART_HEADS = {23: 'THUS SPAKE ZARATHUSTRA. SECOND PART.', 45: 'THIRD PART.', 61: 'FOURTH AND LAST PART.'}


def to_roman(i):
    out = ''
    for v, r in ((50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while i >= v:
            out += r
            i -= v
    return out


def z_units():
    units = [('fn-z-prologue', W_Z, "Pt. I, Zarathustra's Prologue", '1883', 'z1',
              ['THUS SPAKE ZARATHUSTRA.', 'FIRST PART. ZARATHUSTRA’S DISCOURSES.', 'ZARATHUSTRA’S PROLOGUE.'], 'dot')]
    for first, last, part, date, basis in Z_PARTS:
        if first in Z_PART_HEADS:
            # The Part's heading and its motto, the author's lines from the book with his citation.
            units.append((f'fn-z-p{ROMAN.index(part) + 1}', W_Z, f'Pt. {part}', date, basis, [Z_PART_HEADS[first]], None))
        for k in range(first, last + 1):
            heads = [f'{to_roman(k)}. {Z_TITLES[k - 1].upper()}.']
            if k == 1:
                heads.insert(0, 'ZARATHUSTRA’S DISCOURSES.')
            if k == 60:
                heads.append('(OR THE YE-A AND AMEN LAY.)')
            units.append((f'fn-z-d{k:02d}', W_Z, f'Pt. {part}, {Z_TITLES[k - 1]}', date, basis, heads, 'dot'))
    return units


EH_BOOKS = [('bt', '"THE BIRTH Of TRAGEDY"', 'The Birth of Tragedy'),
            ('tos', '"THOUGHTS OUT OF SEASON"', 'Thoughts out of Season'),
            ('hah', '"HUMAN, ALL-TOO-HUMAN"', 'Human, All-too-Human'),
            ('dawn', ['"THE DAWN OF DAY:', 'THOUGHTS ABOUT MORALITY AS A PREJUDICE"'],
             'The Dawn of Day: Thoughts about Morality as a Prejudice'),
            ('jw', '"JOYFUL WISDOM: LA GAYA SCIENZA"', 'Joyful Wisdom: La Gaya Scienza'),
            ('z', '"THUS SPAKE ZARATHUSTRA: A BOOK FOR ALL AND NONE"', 'Thus Spake Zarathustra: A Book for All and None'),
            ('bge', ['BEYOND GOOD AND EVIL:', '"THE PRELUDE TO A PHILOSOPHY OF THE FUTURE"'],
             'Beyond Good and Evil: The Prelude to a Philosophy of the Future'),
            ('gm', '"THE GENEALOGY OF MORALS: A POLEMIC"', 'The Genealogy of Morals: A Polemic'),
            ('ti', ['"THE TWILIGHT OF THE IDOLS:', 'HOW TO PHILOSOPHISE WITH THE HAMMER"'],
             'The Twilight of the Idols: How to Philosophise with the Hammer'),
            ('cw', '"THE CASE OF WAGNER: A MUSICIAN\'S PROBLEM"', "The Case of Wagner: A Musician's Problem")]
EH_BOOKS_NUMBERED = {'bt', 'tos', 'hah', 'dawn', 'jw', 'z', 'bge', 'ti', 'cw'}

UNITS = {
    BT: [('fn-bt-attempt', W_BT, 'An Attempt at Self-Criticism', '1886', 'bt-attempt',
          ['AN ATTEMPT AT SELF-CRITICISM.'], 'dot'),
         ('fn-bt-foreword', W_BT, 'Foreword to Richard Wagner', '1872', 'bt',
          ['THE BIRTH OF TRAGEDY', 'FROM THE SPIRIT OF MUSIC', 'FOREWORD TO RICHARD WAGNER.'], None),
         ('fn-bt-text', W_BT, 'The Birth of Tragedy', '1872', 'bt', ['THE BIRTH OF TRAGEDY.'], 'dot')],
    HAH: [('fn-hah-preface', W_HAH, 'Preface', '1886', 'hah-preface', ['PREFACE'], 'dot')] + [
        (f'fn-hah-d{i}', W_HAH, f'{ordinal.title()} Division: {title}', '1878', 'hah', heads, 'dot')
        for i, (ordinal, title, heads) in enumerate([
            ('first', 'First and Last Things', ['HUMAN, ALL-TOO-HUMAN.', 'FIRST DIVISION.', 'FIRST AND LAST THINGS.']),
            ('second', 'The History of the Moral Sentiments', ['SECOND DIVISION.', 'THE HISTORY OF THE MORAL SENTIMENTS.']),
            ('third', 'The Religious Life', ['THIRD DIVISION.', 'THE RELIGIOUS LIFE.']),
            ('fourth', 'Concerning the Soul of Artists and Authors',
             ['FOURTH DIVISION.', 'CONCERNING THE SOUL OF ARTISTS AND AUTHORS.']),
            ('fifth', 'The Signs of Higher and Lower Culture', ['FIFTH DIVISION.', 'THE SIGNS OF HIGHER AND LOWER CULTURE.']),
            ('sixth', 'Man in Society', ['SIXTH DIVISION.', 'MAN IN SOCIETY.']),
            ('seventh', 'Wife and Child', ['SEVENTH DIVISION.', 'WIFE AND CHILD.']),
            ('eighth', 'A Glance at the State', ['EIGHTH DIVISION.', 'A GLANCE AT THE STATE.']),
            ('ninth', 'Man Alone by Himself', ['NINTH DIVISION.', 'MAN ALONE BY HIMSELF.'])], start=1)] + [
        ('fn-hah-epode', W_HAH, 'An Epode: Among Friends', '1886', 'hah-epode', ['AN EPODE.', 'AMONG FRIENDS.'], 'stanza')],
    JW: [('fn-jw-preface', W_JW, 'Preface to the Second Edition', '1887', 'jw-1887', ['PREFACE TO THE SECOND EDITION.'], 'dot'),
         ('fn-jw-prelude', W_JW, 'Jest, Ruse and Revenge: A Prelude in Rhyme', '1882', 'jw',
          ['JEST, RUSE AND REVENGE.', 'A PRELUDE IN RHYME.'], 'prelude'),
         ('fn-jw-b1', W_JW, 'Book First', '1882', 'jw', ['BOOK FIRST'], 'dot'),
         ('fn-jw-b2', W_JW, 'Book Second', '1882', 'jw', ['BOOK SECOND'], 'dot'),
         ('fn-jw-b3', W_JW, 'Book Third', '1882', 'jw', ['BOOK THIRD'], 'dot'),
         ('fn-jw-b4', W_JW, 'Book Fourth: Sanctus Januarius', '1882', 'jw', ['BOOK FOURTH', 'SANCTUS JANUARIUS'], 'dot'),
         ('fn-jw-b5', W_JW, 'Book Fifth: Fearless Ones', '1887', 'jw-1887', ['BOOK FIFTH', 'FEARLESS ONES'], 'dot'),
         ('fn-jw-songs', W_JW, 'Appendix: Songs of Prince Free-as-a-Bird', '1887', 'jw-1887',
          ['APPENDIX', 'SONGS OF PRINCE FREE-AS-A-BIRD'], 'songs')],
    Z: z_units(),
    BGE: [('fn-bge-preface', W_BGE, 'Preface', '1886', 'bge', ['PREFACE'], None)] + [
        (f'fn-bge-c{i}', W_BGE, f'Ch. {ROMAN[i - 1]}, {title}', '1886', 'bge', [f'CHAPTER {ROMAN[i - 1]}. {title.upper()}'], 'inline')
        for i, title in enumerate(['Prejudices of Philosophers', 'The Free Spirit', 'The Religious Mood',
                                   'Apophthegms and Interludes', 'The Natural History of Morals', 'We Scholars',
                                   'Our Virtues', 'Peoples and Countries', 'What Is Noble?'], start=1)] + [
        ('fn-bge-aftersong', W_BGE, 'From the Heights (aftersong)', '1886', 'bge', ['FROM THE HEIGHTS'], 'stanza')],
    GM: [('fn-gm-preface', W_GM, 'Preface', '1887', 'gm', ['PREFACE.'], 'dot'),
         ('fn-gm-e1', W_GM, 'First Essay: "Good and Evil," "Good and Bad"', '1887', 'gm',
          ['FIRST ESSAY. "GOOD AND EVIL," "GOOD AND BAD."'], 'dot'),
         ('fn-gm-e2', W_GM, 'Second Essay: "Guilt," "Bad Conscience," and the Like', '1887', 'gm',
          ['SECOND ESSAY. "GUILT," "BAD CONSCIENCE," AND THE LIKE.'], 'dot'),
         ('fn-gm-e3', W_GM, 'Third Essay: What Is the Meaning of Ascetic Ideals?', '1887', 'gm',
          ['THIRD ESSAY.', 'WHAT IS THE MEANING OF ASCETIC IDEALS?'], 'dot')],
    TI: [('fn-ti-preface', W_TI, 'Preface', '1889', 'ti', [('PREFACE', 'To maintain a cheerful')], None)] + [
        (f'fn-ti-c{i:02d}', W_TI, title, '1889', 'ti', heads, numbering)
        for i, (title, heads, numbering) in enumerate([
            ('Maxims and Missiles', ['MAXIMS AND MISSILES'], 'bare'),
            ('The Problem of Socrates', ['THE PROBLEM OF SOCRATES'], 'bare'),
            ('"Reason" in Philosophy', ['“REASON” IN PHILOSOPHY'], 'bare'),
            ('How the "True World" Ultimately Became a Fable: The History of an Error',
             ['HOW THE “TRUE WORLD” ULTIMATELY BECAME A FABLE', 'THE HISTORY OF AN ERROR'], 'inline'),
            ('Morality as the Enemy of Nature', ['MORALITY AS THE ENEMY OF NATURE'], 'bare'),
            ('The Four Great Errors', ['THE FOUR GREAT ERRORS'], 'bare'),
            ('The "Improvers" of Mankind', ['THE “IMPROVERS” OF MANKIND'], 'bare'),
            ('Things the Germans Lack', ['THINGS THE GERMANS LACK'], 'bare'),
            ('Skirmishes in a War with the Age', ['SKIRMISHES IN A WAR WITH THE AGE'], 'bare'),
            ('Things I Owe to the Ancients', ['THINGS I OWE TO THE ANCIENTS'], 'bare')], start=1)] + [
        ('fn-ti-hammer', W_TI, 'The Hammer Speaketh', '1889', 'ti', ['THE HAMMER SPEAKETH'], None),
        ('fn-ac-preface', W_AC, 'Preface', '1888', 'ac',
         [('THE ANTICHRIST', 'An Attempted Criticism'), 'An Attempted Criticism of Christianity',
          ('PREFACE', 'This book belongs')], None),
        # The Antichrist's numbered sections follow the Preface's signature with no heading: one unit,
        # opening at its first section number (the brief: split at its numbered sections).
        ('fn-ac-text', W_AC, 'Sections 1-62', '1888', 'ac', [('START', '1\n\nLet us look each other in the face.')], 'bare')],
    EH: [('fn-eh-preface', W_EH, 'Preface', '1888', 'eh', ['PREFACE'], 'bare'),
         ('fn-eh-wise', W_EH, 'Why I Am So Wise', '1888', 'eh', ['ECCE HOMO', 'HOW ONE BECOMES WHAT ONE IS', 'WHY I AM SO WISE'], 'bare'),
         ('fn-eh-clever', W_EH, 'Why I Am So Clever', '1888', 'eh', ['WHY I AM SO CLEVER'], 'bare'),
         ('fn-eh-books', W_EH, 'Why I Write Such Excellent Books', '1888', 'eh', ['WHY I WRITE SUCH EXCELLENT BOOKS'], 'bare')] + [
        (f'fn-eh-books-{key}', W_EH, f'Why I Write Such Excellent Books: {title}', '1888', 'eh',
         heads if isinstance(heads, list) else [heads], 'bare' if key in EH_BOOKS_NUMBERED else None)
        for key, heads, title in EH_BOOKS] + [
        ('fn-eh-fatality', W_EH, 'Why I Am a Fatality', '1888', 'eh', ['WHY I AM A FATALITY'], 'bare')],
}
TOTAL_UNITS = {BT: 3, HAH: 11, JW: 8, Z: 84, BGE: 11, GM: 4, TI: 14, EH: 15}

# The section numbers each numbered unit holds, as printed: (first, last, numbers absent). Pinned.
SECTIONS = {
    'fn-bt-attempt': (1, 7, ()), 'fn-bt-text': (1, 25, ()),
    'fn-hah-preface': (1, 8, ()), 'fn-hah-d1': (1, 34, ()), 'fn-hah-d2': (35, 107, ()), 'fn-hah-d3': (108, 144, ()),
    'fn-hah-d4': (145, 223, ()), 'fn-hah-d5': (224, 292, ()), 'fn-hah-d6': (293, 376, ()), 'fn-hah-d7': (377, 437, ()),
    'fn-hah-d8': (438, 482, ()), 'fn-hah-d9': (483, 638, ()), 'fn-hah-epode': (2, 2, ()),
    'fn-jw-preface': (1, 4, ()), 'fn-jw-prelude': (1, 63, ()), 'fn-jw-b1': (1, 56, ()), 'fn-jw-b2': (57, 107, ()),
    'fn-jw-b3': (108, 275, ()), 'fn-jw-b4': (276, 342, ()), 'fn-jw-b5': (343, 383, ()),
    'fn-z-prologue': (1, 10, ()), 'fn-z-d22': (1, 3, ()), 'fn-z-d46': (1, 2, ()), 'fn-z-d49': (1, 3, ()),
    'fn-z-d52': (1, 2, ()), 'fn-z-d54': (1, 2, ()), 'fn-z-d55': (1, 2, ()), 'fn-z-d56': (1, 30, ()),
    'fn-z-d57': (1, 2, ()), 'fn-z-d59': (1, 3, ()), 'fn-z-d60': (1, 7, ()), 'fn-z-d63': (1, 2, ()),
    'fn-z-d65': (1, 2, ()), 'fn-z-d73': (1, 20, ()), 'fn-z-d74': (1, 3, ()), 'fn-z-d76': (1, 2, ()),
    'fn-z-d77': (1, 2, ()), 'fn-z-d78': (1, 3, ()), 'fn-z-d79': (1, 12, ()),
    'fn-bge-c1': (1, 23, ()), 'fn-bge-c2': (24, 44, ()), 'fn-bge-c3': (45, 62, ()), 'fn-bge-c4': (63, 185, ()),
    'fn-bge-c5': (186, 203, ()), 'fn-bge-c6': (204, 213, ()), 'fn-bge-c7': (214, 239, ()), 'fn-bge-c8': (240, 256, ()),
    'fn-bge-c9': (257, 296, ()), 'fn-bge-aftersong': (1, 15, ()),
    'fn-gm-preface': (1, 8, ()), 'fn-gm-e1': (1, 17, ()), 'fn-gm-e2': (1, 25, ()), 'fn-gm-e3': (1, 28, ()),
    'fn-ti-c01': (1, 44, ()), 'fn-ti-c02': (1, 12, ()), 'fn-ti-c03': (1, 6, ()), 'fn-ti-c04': (1, 6, ()),
    'fn-ti-c05': (1, 6, ()), 'fn-ti-c06': (1, 8, ()), 'fn-ti-c07': (1, 5, ()), 'fn-ti-c08': (1, 7, ()),
    'fn-ti-c09': (1, 51, ()), 'fn-ti-c10': (1, 5, ()), 'fn-ac-text': (1, 62, (61,)),
    'fn-eh-preface': (1, 4, ()), 'fn-eh-wise': (1, 7, ()), 'fn-eh-clever': (1, 10, ()), 'fn-eh-books': (1, 5, ()),
    'fn-eh-books-bt': (1, 3, (2,)), 'fn-eh-books-tos': (1, 3, ()), 'fn-eh-books-hah': (1, 6, ()),
    'fn-eh-books-dawn': (1, 2, ()), 'fn-eh-books-jw': (1, 1, ()), 'fn-eh-books-z': (1, 8, ()),
    'fn-eh-books-bge': (1, 2, ()), 'fn-eh-books-ti': (1, 3, ()), 'fn-eh-books-cw': (1, 4, ()),
    'fn-eh-fatality': (1, 9, ()),
}
# Section numbers printed otherwise (rule 10, kept as printed): (unit, printed paragraph, number).
NUMBER_EXCEPTIONS = {('fn-bt-attempt', 'I.'): '1', ('fn-jw-b2', '6l.'): '61', ('fn-gm-e1', '11'): '11',
                     ('fn-eh-clever', '2.'): '2', ('fn-hah-epode', 'II.'): '2'}
# Section labels are strings: Beyond Good and Evil prints three lettered aphorisms, 65A, 73A and 237A, each a
# section of its own after the numbered one (rule 3: run-in like the rest; locators name them "§65A").
NUMBER_SHAPE = {'dot': re.compile(r'(\d+)\.'), 'bare': re.compile(r'(\d+)'), 'prelude': re.compile(r'(\d+)\.'),
                'stanza': re.compile(r'(\d+)\.'), 'inline': re.compile(r'(\d+A?)\.(?=\s|--)')}
LETTERED = {'fn-bge-c4': ['65A', '73A'], 'fn-bge-c7': ['237A']}

# Poem titles kept as the first line of their poem (rule 3, too many to carry in unit titles): the Songs'
# fourteen, each with its printed subtitle where it has one, joined into one line.
SONG_TITLES = ['TO GOETHE.', "THE POET'S CALL.", 'IN THE SOUTH.', 'BEPPA THE PIOUS.', 'THE BOAT OF MYSTERY.',
               'AN AVOWAL OF LOVE (_during which, however, the poet fell into a pit_).',
               'SONG OF A THEOCRITEAN GOATHERD.', '"SOULS THAT LACK DETERMINATION."', "THE FOOL'S DILEMMA.",
               'RIMUS REMEDIUM (_or a Consolation to Sick Poets_).', 'MY BLISS.', 'COLUMBUS REDIVIVUS.', 'SILS-MARIA.',
               'A DANCING SONG TO THE MISTRAL WIND.']
# Titles printed as their own paragraph after a section number, joined to it into one line.
TITLED_NUMBERS = {('fn-bge-c7', '237'): 'SEVEN APOPHTHEGMS FOR WOMEN'}
# The Prelude's three poems whose title is printed as the first line of the verse paragraph (kept so).
PRELUDE_TITLE_IN_VERSE = {'17': '_The Man of Power Speaks._', '45': '_The Immortals._', '48': '_Nature Silenced_'}
# Protected short paragraphs: the bell's strokes of the Second Dance-Song, each the label of the line after
# it; never the unit's last paragraph ("_Twelve!_" ends the unit and is not listed).
SHORTS = {'fn-z-d59': ['_One!_', '_Two!_', '_Three!_', '_Four!_', '_Five!_', '_Six!_', '_Seven!_', '_Eight!_',
                       '_Nine!_', '_Ten!_', '_Eleven!_']}

# ───────────────────────── Notes (rule 2) ─────────────────────────
# Note style per file: 'line' = bodies are paragraphs opening "[n]" at a line start, at section ends;
# 'footnote' = bodies "[Footnote n: ...]" as paragraphs; 'inline' = "[Footnote: ...]" inside the text.
NOTE_STYLE = {BT: 'line', HAH: 'footnote', JW: 'line', Z: None, BGE: 'inline', GM: 'line', TI: 'line', EH: 'footnote'}
NOTE_MARK = re.compile(r'\[\d+\]')
NUMBER_LINE = re.compile(r'(?m)^[ \t]*(?:\d+\.?|6l\.|I\.)[ \t]*$')
NOTE_LINE = re.compile(r'(?m)^\[\d+\]')
FOOTNOTE = re.compile(r'\[(?:Footnote|FOOTNOTE)[ :]')
# A 'line' note's body runs over the paragraphs after its "[n]" paragraph while they are indented verse or
# one of these, exactly as printed (each pinned once): the notes' own prose continuations.
NOTE_CONTINUATIONS = {
    BT: ['Ye bow in the dust, oh millions?\n    Thy maker, mortal, dost divine?\nCf. Schiller\'s "Hymn to Joy"; and '
         'Beethoven, Ninth Symphony.--TR.',
         "(Translation in Hæckel's _History of the Evolution of Man._)"],
    JW: [],
    GM: [],
    TI: ['(Wherever people sing thou canst safely settle down without a qualm\nas to what the general faith of the '
         'land may be Wherever people sing,\nno man is ever robbed; _rascals_ have no songs.) Popular tradition,\n'
         'however, renders the lines thus:—',
         '“Father:—‘Behold, my son, how wisely Providence has arranged\neverything! This bird lays its eggs in its nest and '
         'the young will be\nhatched just about the time when there will be worms and flies with\nwhich to feed them. Then '
         'they will sing a song of praise in honour of\nthe Creator who overwhelms his creatures with blessings.’—',
         '“Son:—‘Will the worms join in the song, Dad?’”.—TR.'],
}
NOTES_EXPECTED = {BT: (28, 26), HAH: (18, 18), JW: (18, 17), Z: (0, 0), BGE: (0, 7), GM: (11, 11), TI: (27, 27),
                  EH: (27, 27)}  # (markers, bodies) stripped as note_marker and note, outside other strips

# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# G1's regions: every kind of text not his, each found by guard_regions() from its own landmarks or shapes,
# never from the ledger, each kind's count pinned (LEAK_EXPECTED):
# - envelope: the text outside the kit's envelope;
# - title_page, contents, introduction, editorial_note, translators_preface, transcribers_note, appendix,
#   fragment, notebook, poetry, producer_line: from a start landmark to the next landmark (LEAK_REGIONS below,
#   landmarks other than the ledger's end literals), trailing space removed;
# - credit, end_mark: whole paragraphs of their shape (CREDIT_SHAPE, END_MARK_SHAPE);
# - note: in 'line' files, from each "[n]" at a line start to the next such start or the next landmark (a
#   section-number line, a capitals paragraph, a front or back piece, the envelope's end), trailing space
#   removed; in 'footnote' and 'inline' files, from each "[Footnote" to its balanced "]";
# - note_marker: every "[n]" outside the regions above.
# G2 takes the same regions (the envelope skipped) and adds the headings, found by shape (KEPT_CAPS below).
# LEAK_REGIONS: (kind, start literal, next landmark or None for the envelope's end).
LEAK_REGIONS = {
    BT: [('title_page', 'FRIEDRICH NIETZSCHE\n\nTHE\n\n', '    CONTENTS.'),
         ('contents', 'CONTENTS.\n\n    BIO', 'INTRODUCTION.[1]'),
         ('introduction', 'INTRODUCTION.[1]', 'AN ATTEMPT AT SELF-CRITICISM.'),
         ('appendix', 'APPENDIX.\n\n\n[Late', None)],
    HAH: [('title_page', 'HUMAN\n\nALL-TOO-HUMAN', '    CONTENTS.'),
          ('contents', 'CONTENTS.\n\n\n    INTRO', 'INTRODUCTION.\n\n\nNietzsche'),
          ('introduction', 'INTRODUCTION.\n\n\nNietzsche', 'PREFACE\n\n\n1.')],
    JW: [('title_page', 'THE JOYFUL WISDOM\n\n(', 'CONTENTS\n\n    EDITORIAL'),
         ('contents', 'CONTENTS\n\n    EDITORIAL', 'EDITORIAL NOTE\n\n\n'),
         ('editorial_note', 'EDITORIAL NOTE\n\n\n', 'PREFACE TO THE SECOND EDITION.'),
         ('producer_line', "End of Project Gutenberg's", None)],
    Z: [('title_page', 'THUS SPAKE ZARATHUSTRA\n\nA BOOK', 'CONTENTS.\n\n\n'),
        ('contents', 'CONTENTS.\n\n\n', 'INTRODUCTION BY MRS FORSTER-NIETZSCHE.\n\nHOW'),
        ('introduction', 'INTRODUCTION BY MRS FORSTER-NIETZSCHE.\n\nHOW', 'THUS SPAKE ZARATHUSTRA.\n\n\n\n\nFIRST PART.'),
        ('appendix', 'APPENDIX.\n\n\nNOTES ON', None)],
    BGE: [('title_page', 'BEYOND GOOD AND EVIL\n\nBy', "TRANSCRIBER'S NOTE"),
          ('transcribers_note', "TRANSCRIBER'S NOTE", 'TABLE OF CONTENTS'),
          ('contents', 'TABLE OF CONTENTS', 'PREFACE\n\n\nSUPPOSING')],
    GM: [('title_page', 'THE GENEALOGY OF MORALS\n\nA POLEMIC', "EDITOR'S NOTE."),
         ('editorial_note', "EDITOR'S NOTE.", 'CONTENTS.\n\nFIRST'),
         ('contents', 'CONTENTS.\n\nFIRST', 'PREFACE.\n\n\n1.'),
         ('fragment', 'PEOPLES AND COUNTRIES. Translated by J. M. KENNEDY.', None)],
    TI: [('title_page', 'THE TWILIGHT OF THE IDOLS\n\nBY', '    CONTENTS\n'),
         ('contents', 'CONTENTS\n\n    TWILIGHT', 'TRANSLATOR’S PREFACE\n\n\n_The Twilight'),
         ('translators_preface', 'TRANSLATOR’S PREFACE\n\n\n_The Twilight', 'PREFACE\n\n\nTo maintain'),
         ('notebook', 'THE ETERNAL RECURRENCE\n\nAND', None)],
    EH: [('title_page', 'ECCE HOMO\n\n(_NIETZSCHE', 'CONTENTS\n\n\nTRANSLATOR'),
         ('contents', 'CONTENTS\n\n\nTRANSLATOR', "TRANSLATOR'S INTRODUCTION\n\n\n_Ecce"),
         ('introduction', "TRANSLATOR'S INTRODUCTION\n\n\n_Ecce", 'PREFACE\n\n\n1\n'),
         ('poetry', 'EDITORIAL NOTE TO POETRY\n\n\nThe editor', None)],
}
# Paragraph shapes for the other non-author regions: the edition's credits and end mark.
CREDIT_SHAPE = re.compile(r'\(Translated by [A-Z][^()\n]*\)|By F W Nietzsche|Translated by L\. A\. Magnus')
END_MARK_SHAPE = re.compile(r'THE END\.')
# Headings, for G2, found by shape: every paragraph outside the regions above with three or more letters
# and no lower-case letter, less the capitals kept in the text (each pinned by count) and the section
# numbers, plus the headings printed in mixed case.
KEPT_CAPS = {
    BT: {}, HAH: {}, GM: {},
    JW: {t: 1 for t in ['TO GOETHE.[1]', "THE POET'S CALL.", 'IN THE SOUTH.[2]', 'BEPPA THE PIOUS.', 'THE BOAT OF MYSTERY.',
                        'AN AVOWAL OF LOVE', 'SONG OF A THEOCRITEAN GOATHERD.', '"SOULS THAT LACK DETERMINATION."',
                        "THE FOOL'S DILEMMA.", 'RIMUS REMEDIUM', 'MY BLISS.', 'COLUMBUS REDIVIVUS.', 'SILS-MARIA.',
                        'A DANCING SONG TO THE MISTRAL WIND.[3]']},
    Z: {'FOR I LOVE THEE, O ETERNITY!': 7, 'THE DESERTS GROW: WOE HIM WHO DOTH THEM HIDE!': 2,
        'COME! COME! COME! LET US NOW WANDER! IT IS THE HOUR: LET US WANDER INTO\nTHE NIGHT!': 1, 'O MAN, TAKE HEED!': 1},
    BGE: {'SANS GENIE ET SANS ESPRIT!': 1, 'SEVEN APOPHTHEGMS FOR WOMEN': 1},
    TI: {'FRIEDRICH NIETZSCHE.': 2, 'III., 29.': 1},
    EH: {'FRIEDRICH NIETZSCHE.': 1},
}
MIXED_HEADINGS = {TI: ['An Attempted Criticism of Christianity'], EH: ['"THE BIRTH Of TRAGEDY"']}
SITE_SHAPES = {'note_marker': re.compile(r'\[\d+\]'),
               'note': re.compile(r'\[\d+\][\s\S]*|\[(?:Footnote|FOOTNOTE)(?: \d+)?:[\s\S]*\]'),
               'credit': CREDIT_SHAPE, 'end_mark': END_MARK_SHAPE,
               'producer_line': re.compile(r"End of Project Gutenberg's [^\n]+")}
LEAK_EXPECTED = {
    BT: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'appendix': 1, 'note': 26, 'note_marker': 28},
    HAH: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'credit': 1, 'note': 18, 'note_marker': 18},
    JW: {'envelope': 2, 'title_page': 1, 'contents': 1, 'editorial_note': 1, 'producer_line': 1, 'note': 17,
         'note_marker': 18},
    Z: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'appendix': 1},
    BGE: {'envelope': 2, 'title_page': 1, 'transcribers_note': 1, 'contents': 1, 'credit': 2, 'note': 7},
    GM: {'envelope': 2, 'title_page': 1, 'editorial_note': 1, 'contents': 1, 'fragment': 1, 'note': 11, 'note_marker': 11},
    TI: {'envelope': 2, 'title_page': 1, 'contents': 1, 'translators_preface': 1, 'notebook': 1, 'end_mark': 1,
         'note': 27, 'note_marker': 27},
    EH: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'poetry': 1, 'note': 27, 'note_marker': 27},
}

# Join rule at strip sites (the kit's complement); numeric-paragraph guard (the kit's numeric_guard).
NUMERIC_KEPT = []

# Kept as printed, each checked present in the kept text: signatures and date lines (rule 6), and the two
# Zarathustra citations closing quotations of it (the author quoting himself, rule 7; rule 1).
KEPT_PARAGRAPHS = {
    BT: ['SILS-MARIA, OBERENGADIN, _August_ 1886.', 'BASEL, _end of the year_ 1871.',
         '_Thus spake Zarathustra_, lxxiii. 17, 18, and 20.'],
    HAH: ['NICE, _Spring_ 1886.'],
    JW: ['RUTA, near GENOA _Autumn,_ 1886.', '_Genoa,_ January 1882.'],
    Z: [],
    BGE: ['Sils Maria Upper Engadine, JUNE, 1885.'],
    GM: ['Sils-Maria, Upper Engadine, July 1887.'],
    TI: ['FRIEDRICH NIETZSCHE.', 'TURIN, the 30th _September_ 1888. on the day when the first book of the '
         'Transvaluation of all Values was finished.', '—“Thus Spake Zarathustra,”', 'III., 29.'],
    EH: ['FRIEDRICH NIETZSCHE.'],
}
KEPT_BRACKETS = {BT: [], HAH: [], JW: [], Z: [], BGE: ['[Greek words inserted here.]', '[GREEK INSERTED HERE]'],
                 GM: [], TI: [], EH: []}
# Closing brackets with no opener, kept as printed (PENDING): the count per file.
STRAY_CLOSERS = {GM: 2, JW: 1}

# Source defects kept as printed (PENDING, rule 10): (file, exact literal, what it is).
PENDING_NOTES = [
    (BT, '\n\nI.\n\n\nWhatever may lie', 'the Attempt\'s first section number printed "I." where the others are arabic; '
     'kept as printed, read as 1'),
    (BT, 'Wehe_[21]--Yes', 'a note marker [21] with no note body (the file\'s note numbers [20] and [21] repeat); the '
     'marker stripped'),
    (HAH, '_embittered \\_ here', 'a stray backslash in the text (Fifth Division); kept as printed'),
    (HAH, '                        II.\n', 'the epode\'s second stanza numbered "II."; no "I." printed before the '
     'first; kept as printed'),
    (JW, '\n\n6l.\n', 'aphorism 61 printed "6l." (letter l for 1); kept as printed, read as 61'),
    (JW, 'succeeded] with', 'a stray "]" after "succeeded" (Book V, 356); kept as printed'),
    (JW, 'death"?[2] And', 'a note marker [2] in Book I with no note body; the marker stripped'),
    (GM, '\n\n11\n\n', 'First Essay section 11 printed "11" without its full stop; kept as printed'),
    (GM, 'μοχθηρός]; the', 'a stray "]" after the Greek words (First Essay, 10); kept as printed'),
    (GM, 'ascetic idea], that', 'a stray "]" after "ascetic idea" (Third Essay, 7); kept as printed'),
    (GM, 'Hafiz,> have', 'a stray ">" after "Hafiz,"; kept as printed'),
    (GM, '<b>marriage</b>', 'HTML bold tags around "marriage" (Third Essay); kept as printed'),
    (GM, '<b>must</b>', 'HTML bold tags around "must" (Third Essay); kept as printed'),
    (BGE, 'kurmagati [Footnote:', 'two inline footnotes stripped leave the space printed before them, so the kept text '
     'reads "kurmagati , or" (aph. 27) and "exalted.\" --But" (aph. 286); kept as printed'),
    (BGE, '[Greek words inserted here.]', "the producer's placeholder for Greek words (aph. 190); kept as printed"),
    (BGE, '[GREEK INSERTED HERE]', "the producer's placeholder for a Greek word (aph. 274); kept as printed"),
    (BGE, 'disinterested knowledge" The objective', 'lost full stops (aph. 207): five sentence ends printed without '
     'their full stop ("knowledge" The", "powerful He", "himself" The", "events He", "negligent Perhaps"); kept as '
     'printed; chunk.py may cut at them (LOST_STOPS)'),
    (BGE, 'Western\nculture It is therefore', 'lost full stops (aph. 208): five sentence ends printed without their '
     'full stop ("culture It", "skepticism The", "Russia There", "physicists) Perhaps", "breakfast I"); kept as '
     'printed; chunk.py may cut at them (LOST_STOPS)'),
    (BGE, 'from the skeptic I mean', 'lost full stops (aph. 210): "skeptic I", "bleeds They"; kept as printed; '
     'chunk.py may cut at them (LOST_STOPS)'),
    (BGE, 'least at home" In the face', 'lost full stops (aph. 212): "home" In", "selfishness In"; kept as printed; '
     'chunk.py may cut at them (LOST_STOPS)'),
    (TI, 'single night That\nwhich', 'lost full stops (The Antichrist, 58): "night That", "it The Christian"; kept as '
     'printed; chunk.py may cut at them (LOST_STOPS)'),
    (TI, 'Here it is necessary to revive a memory', 'The Antichrist, section 61: its number is not printed, so '
     'its text runs on under section 60; kept as printed, and its chunks name section 60'),
    (EH, 'habitual > reading', 'a stray ">" in the text (Why I Write Such Excellent Books, 3); kept as printed'),
    (EH, '\n\n2.\n\n\nTo the question of nutrition', 'Why I Am So Clever, section 2, printed "2." where the others have no full stop; '
     'kept as printed'),
    (EH, '3\n\n\nThe extent to which I had', 'Why I Write Such Excellent Books: The Birth of Tragedy: no section '
     'number 2 is printed (1, then 3); kept as printed'),
]

EXPECTED_LEDGER = {
    BT: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'appendix': 1, 'heading': 5, 'note': 26,
         'note_marker': 28},
    HAH: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'credit': 1, 'heading': 22, 'note': 18,
          'note_marker': 18},
    JW: {'envelope': 2, 'title_page': 1, 'contents': 1, 'editorial_note': 1, 'producer_line': 1, 'heading': 12,
         'note': 17, 'note_marker': 18},
    Z: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'appendix': 1, 'heading': 88},
    BGE: {'envelope': 2, 'title_page': 1, 'transcribers_note': 1, 'contents': 1, 'credit': 2, 'heading': 11, 'note': 7},
    GM: {'envelope': 2, 'title_page': 1, 'editorial_note': 1, 'contents': 1, 'fragment': 1, 'heading': 5, 'note': 11,
         'note_marker': 11},
    TI: {'envelope': 2, 'title_page': 1, 'contents': 1, 'translators_preface': 1, 'end_mark': 1, 'notebook': 1,
         'heading': 16, 'note': 27, 'note_marker': 27},
    EH: {'envelope': 2, 'title_page': 1, 'contents': 1, 'introduction': 1, 'poetry': 1, 'heading': 20, 'note': 27,
         'note_marker': 27},
}

# Terms that must not survive in the kept text, by the category whose strip they guard (plus every stripped
# heading as an exact term).
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Footnote', 'FOOTNOTE', '--TR.', '—TR.', '--Tr.',
                '—Tr.', 'J.M.K.', 'H.B.S.', 'H. B. S.', 'FOULIS', 'Levy']
CONTAMINATION = {
    BT: {'title_page': ['HAUSSMANN', 'Volume One'], 'contents': ['BIOGRAPHICAL INTRODUCTION'],
         'introduction': ['Röcken', 'FORSTER', 'Förster', 'my brother'], 'appendix': ['TRANSLATOR', 'Lacy', 'Facsimile'],
         'note': ['Haldane', 'Bayard Taylor', 'SWANWICK', 'Zuschauer', 'Anschaut'], 'note_marker': ['[1]', '[2]']},
    HAH: {'title_page': ['ZIMMERN', 'Volume Six'], 'contents': ['AUTHOR\'S PREFACE'],
          'introduction': ['KENNEDY', 'Kennedy'], 'credit': ['T. COMMON', 'Translated by'],
          'note': ['Paul Rée', 'Gobineau', 'Schadenfreude'], 'note_marker': ['[1]', '[2]']},
    JW: {'title_page': ['COHN', 'PETRE', 'Volume Ten'], 'contents': ['EDITORIAL NOTE'],
         'editorial_note': ['Miss Petre', 'Mr Cohn', 'The Editor'], 'producer_line': ['End of Project'],
         'note': ['Translated by', 'Miss M. D. Petre', 'Uhland', 'Handwerk'], 'note_marker': ['[1]', '[2]']},
    Z: {'title_page': ['Translated By'], 'contents': ['CONTENTS'],
        'introduction': ['FORSTER', 'Förster', 'Nietzsche Archives'],
        'appendix': ['Ludovici', 'LUDOVICI', 'Pars.']},
    BGE: {'title_page': ['Helen Zimmern'], 'transcribers_note': ['TRANSCRIBER', 'e-text'], 'contents': ['TABLE OF CONTENTS'],
          'credit': ['F W Nietzsche', 'Magnus'], 'note': ['Bullock', 'William Tell', 'tortoise', 'staccato']},
    GM: {'title_page': ['SAMUEL', 'POLEMIC'], 'editorial_note': ["EDITOR'S NOTE"], 'contents': ['CONTENTS'],
         'fragment': ['PEOPLES AND COUNTRIES', 'KENNEDY', 'twenty-seven fragments'],
         'note': ['Mistress Sly', 'Lectureships', 'Reichstag'], 'note_marker': ['[1]', '[2]']},
    TI: {'title_page': ['Volume Sixteen'], 'contents': ['CONTENTS'], 'translators_preface': ['LUDOVICI', 'Ludovici'],
         'end_mark': ['THE END'], 'notebook': ['ETERNAL RECURRENCE', 'EXPLANATORY NOTES', 'Individual instruments'],
         'note': ['Seume', 'Marie von Thilo', 'Clothilde', 'Multatuti'], 'note_marker': ['[1]', '[2]']},
    EH: {'title_page': ['SCHEFFAUER', 'WRENCH', 'Volume Seventeen'], 'contents': ['CONTENTS'],
         'introduction': ['LUDOVICI', 'Ludovici'],
         'poetry': ['EDITORIAL NOTE TO POETRY', 'DIONYSUS-DITHYRAMBS', 'HYMN TO LIFE', 'Lou Salomé', 'Bickley'],
         'note': ['Junker-Philosophie', 'De fontibus', 'Nessler'], 'note_marker': ['[1]', '[2]']},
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
    """True if s[x:y] is alone on its lines: only indentation before it, a newline after it."""
    line_start = s.rfind('\n', 0, x) + 1
    return not s[line_start:x].strip() and s[y] == '\n'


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
        if last is None:
            y = start + len(s[start:end].rstrip())
        else:
            y = unique(s, last, x, end) + len(last)
        out.append((category, x, y))
    return out


def heading_at(s, text, lo, hi, covered, follows=None):
    """The offset of heading paragraph `text`: its only occurrence in s[lo:hi] alone on its lines, outside
    the strips so far, and (when given) followed, after white space, by `follows`."""
    found, p = [], s.find(text, lo, hi)
    while p >= 0:
        y = p + len(text)
        if alone(s, p, y) and not covered(p, y) and (follows is None or s[y:].lstrip().startswith(follows)):
            found.append(p)
        p = s.find(text, p + 1, hi)
    require(len(found) == 1, f'Heading not unique outside apparatus ({len(found)}): {text[:50]!r}')
    return found[0]


# ───────────────────────── Notes: the ledger's way ─────────────────────────

def notes_to_ledger(n, s, start, end, ledger, covered, landmarks):
    """Note bodies and markers into the ledger. `landmarks`: the raw offsets of every kept section-number
    paragraph and unit heading, where a 'line' note block must stop. Returns (bodies, markers, skipped)."""
    style, bodies, skipped = NOTE_STYLE[n], 0, Counter()
    if style == 'line':
        paras = paragraph_spans(s, start, end)
        allowed = set(NOTE_CONTINUATIONS.get(n, []))
        used = Counter()
        i = 0
        while i < len(paras):
            x, y = paras[i]
            if NOTE_LINE.match(s, x) and not covered(x, y):
                last = y
                j = i + 1
                while j < len(paras):
                    px, py = paras[j]
                    t = s[px:py]
                    if NOTE_LINE.match(s, px) or px in landmarks or covered(px, py):
                        break
                    line = s[s.rfind('\n', 0, px) + 1:py]
                    indented = all(re.match(r'[ \t]{4,}\S', ln) for ln in line.split('\n') if ln.strip())
                    require(indented or t in allowed, f'pg{n}: note at LF {ledger.line(x)} runs into a paragraph '
                            f'that is neither verse nor a listed continuation: {t[:60]!r}')
                    used[t] += t in allowed
                    last = py
                    j += 1
                require(j == len(paras) or paras[j][0] in landmarks or NOTE_LINE.match(s, paras[j][0]) or
                        covered(*paras[j]),
                        f'pg{n}: note at LF {ledger.line(x)} is followed by kept text')
                ledger.add(x, last, 'note')
                bodies += 1
                i = j
            else:
                i += 1
        require(all(used[t] == 1 for t in allowed), f'pg{n}: note continuations used {dict(used)}')
    elif style in ('footnote', 'inline'):
        for m in FOOTNOTE.finditer(s, start, end):
            y = balanced(s, m.start(), '[', ']', end)
            cat = covered(m.start(), y)
            if cat:
                skipped[cat] += 1
                continue
            if style == 'footnote':  # a paragraph of its own, numbered
                require(re.match(r'\[Footnote \d+:', s[m.start():]) is not None and
                        not s[s.rfind('\n', 0, m.start()) + 1:m.start()].strip(), f'pg{n}: footnote shape at LF {ledger.line(m.start())}')
            ledger.add(m.start(), y, 'note')
            bodies += 1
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

    paras = [(x, y) for x, y in paragraph_spans(s, start, end) if outside(x, y)]
    for x, y in paras:
        t = s[x:y]
        if CREDIT_SHAPE.fullmatch(t):
            regions.append((x, y, 'credit'))
        elif END_MARK_SHAPE.fullmatch(t):
            regions.append((x, y, 'end_mark'))
    # Notes: 'line' bodies from each "[n]" at a line start to the next such start or the next landmark (a
    # section-number line, a capitals paragraph, a front or back piece), trailing space removed.
    style = NOTE_STYLE[n]
    if style == 'line':
        starts = [m.start() for m in NOTE_LINE.finditer(s, start, end) if outside(m.start(), m.end())]
        marks = sorted([m.start() for m in NUMBER_LINE.finditer(s, start, end)] +
                       [x for x, y in paras if s[x:y].upper() == s[x:y] and sum(c.isalpha() for c in s[x:y]) >= 3] +
                       [x for x, _, k in regions if k != 'envelope'] + [end])
        for i, x in enumerate(starts):
            nxt = min([q for q in starts[i + 1:i + 2]] + [q for q in marks if q > x])
            regions.append((x, x + len(s[x:nxt].rstrip()), 'note'))
    elif style in ('footnote', 'inline'):
        for m in re.finditer(r'\[(?:Footnote|FOOTNOTE)', s[start:end]):
            x = start + m.start()
            if outside(x, x + 1):
                regions.append((x, balanced(s, x, '[', ']', end), 'note'))
    for m in re.finditer(r'\[\d+\]', s[start:end]):
        x = start + m.start()
        if outside(x, x + len(m.group())):
            regions.append((x, x + len(m.group()), 'note_marker'))
    found = Counter(k for _, _, k in regions)
    require(dict(found) == LEAK_EXPECTED[n], f'pg{n}: guard regions {dict(found)}')
    # Headings by shape (G2 only: they are the author's words).
    heads, caps = [], Counter()
    kept_caps = KEPT_CAPS[n]
    for x, y in paras:  # a title may carry a note marker; any other region excludes the paragraph
        t = s[x:y]
        if any(x < b and a < y for a, b, k in regions if k != 'note_marker'):
            continue
        letters = sum(c.isalpha() for c in t)
        number = re.fullmatch(r'[0-9]+\.?|6l\.|[IVXL]+\.?', t)
        if (letters >= 3 and not any(c.islower() for c in t) and not number) or t in MIXED_HEADINGS.get(n, []):
            if t in kept_caps:
                caps[t] += 1
            else:
                heads.append((x, y, 'heading'))
    require(dict(caps) == kept_caps, f'pg{n}: capitals kept in the text {dict(caps)}')
    return sorted(regions), heads


# ───────────────────────── Rendering: run-in numbers and titles ─────────────────────────

def section_number(uid, numbering, p):
    """The section number a rendered paragraph opens with, or None."""
    if numbering in (None, 'songs'):
        return None
    if (uid, p) in NUMBER_EXCEPTIONS:
        return NUMBER_EXCEPTIONS[(uid, p)]
    if numbering == 'inline':
        m = NUMBER_SHAPE['inline'].match(p)
        if m:
            return m[1]
        m = NUMBER_SHAPE['dot'].fullmatch(p)
        return m[1] if m and (uid, m[1]) in TITLED_NUMBERS else None
    m = NUMBER_SHAPE[numbering].fullmatch(p)
    return m[1] if m else None


def join_runins(uid, numbering, text):
    """Each number paragraph joined to its section by one line break (a printed title paragraph after it
    joined to the number with one space first); each song title, with its printed subtitle, joined to its
    poem the same way. Returns (text, run-in lines, sections as (offset, number))."""
    paras = text.split('\n\n')
    out, lines, sections, i = [], [], [], 0
    songs = list(SONG_TITLES) if numbering == 'songs' else []
    while i < len(paras):
        p = paras[i]
        k = section_number(uid, numbering, p)
        if k is not None and numbering == 'inline' and (uid, k) not in TITLED_NUMBERS:
            # A number printed inline becomes the first line of its section (rule 3, owner's words: joined to
            # its text by one line break); only white space changes.
            m = NUMBER_SHAPE['inline'].match(p)
            first, rest = p[:m.end()], p[m.end():].lstrip()
            require(bool(rest), f'{uid}: section {k} has no text')
            sections.append((len('\n\n'.join(out + [''])) if out else 0, k))
            lines.append(first)
            out.append(first + '\n' + rest)
            i += 1
            continue
        if k is not None:
            first = p
            if numbering == 'prelude' and k not in PRELUDE_TITLE_IN_VERSE:
                title = paras[i + 1]
                require(re.match(r'"?_', title) is not None and len(title) < 60 and '\n' not in title,
                        f'{uid}: poem {k} title {title[:40]!r}')
                first, i = f'{p} {title}', i + 1
            elif (uid, k) in TITLED_NUMBERS:
                require(paras[i + 1] == TITLED_NUMBERS[(uid, k)], f'{uid}: title after {k}')
                first, i = f'{p} {paras[i + 1]}', i + 1
            elif numbering == 'prelude':
                require(paras[i + 1].startswith(PRELUDE_TITLE_IN_VERSE[k]), f'{uid}: poem {k} title in verse')
            require(i + 1 < len(paras) and section_number(uid, numbering, paras[i + 1]) is None,
                    f'{uid}: section {k} has no text')
            sections.append((len('\n\n'.join(out + [''])) if out else 0, k))
            lines.append(first)
            out.append(first + '\n' + paras[i + 1])
            i += 2
            continue
        if songs and (p == songs[0] or (i + 1 < len(paras) and f'{p} {paras[i + 1]}' == songs[0])):
            first = songs.pop(0)
            i += 1 if first == p else 2
            lines.append(first)
            out.append(first + '\n' + paras[i])
            i += 1
            continue
        out.append(p)
        i += 1
    require(not songs, f'{uid}: song titles not found {songs[:2]}')
    joined = '\n\n'.join(out)
    require(compact(joined) == compact(text), f'{uid}: run-in join changed text')
    return joined, lines, sections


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

    # 2. Units and their headings.
    units, lo = [], start
    for uid, work, division, date, basis, heads, numbering in UNITS[n]:
        offsets, printed = [], []
        for h in heads:
            if isinstance(h, tuple) and h[0] == 'START':
                x = unique(s, h[1], lo, end)
                offsets.append(x)
                continue
            text, follows = h if isinstance(h, tuple) else (h, None)
            x = heading_at(s, text, lo, end, covered, follows)
            ledger.add(x, x + len(text), 'heading')
            offsets.append(x)
            printed.append(text)
            lo = x + len(text)
        require(offsets == sorted(offsets), f'{uid}: headings out of order')
        # Title: the work and the division as printed; locator: the work, the unit's year, the division (the
        # Birth of Tragedy's sections and the Antichrist's sections are the work itself).
        title, locator = f'{work}, {division}', f'{work} ({date}), {division}'
        if uid in ('fn-bt-text', 'fn-ac-text'):
            title, locator = work, f'{work} ({date})'
        units.append(dict(unit_id=uid, work=work, title=title, locator=locator, date=date, basis=basis,
                          numbering=numbering, start=offsets[0], headings=printed))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')
    if n == Z:
        found = [m[1] for m in Z_HEAD.finditer(s, start, end) if not covered(m.start(), m.end()) or
                 covered(m.start(), m.end()) == 'heading']
        require(found == [to_roman(k) for k in range(1, 81)], f'Zarathustra discourse headings by shape: {len(found)}')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # Landmarks where a 'line' note block stops: each unit heading, and each section-number paragraph.
    landmarks = {x for x, _, r in ledger if r['category'] == 'heading'} | {u['start'] for u in units}
    for x, y in paragraph_spans(s, start, end):
        if re.fullmatch(r'[0-9]+\.?|6l\.|I\.', s[x:y]):
            landmarks.add(x)
    landmarks |= {x for x, _, r in ledger if r['category'] not in ('envelope', 'heading')}

    # 3. Notes, every one (rule 2): bodies and markers.
    bodies, markers, skipped = notes_to_ledger(n, s, start, end, ledger, covered, landmarks)
    ledger.check_overlap()

    # 4. Each unit's kept text: the kit's complement (the join rule and its guard inside it), the guard run
    # again on its seams, paragraphs flattened, run-in numbers and titles joined to their sections.
    require(not complement(s, ledger, start, units[0]['start'])[0].strip(), f'pg{n}: kept text before the first unit')
    clean, bodies_out, unit_report, joins, paragraphs = [], [], [], [], []
    for u in units:
        retained, seams, unit_joins = complement(s, ledger, u['start'], u['end'])
        join_guard(retained, seams, s)
        joins.extend(dict(unit_id=u['unit_id'], **j) for j in unit_joins)
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{u["unit_id"]}: rendering changed text')
        for h in u['headings']:
            require(not flat(text).startswith(flat(h)), f'{u["unit_id"]}: heading survives')
        text, lines, sections = join_runins(u['unit_id'], u['numbering'], text)
        numbers = [k for _, k in sections]
        if u['unit_id'] in SECTIONS:
            first, last, absent = SECTIONS[u['unit_id']]
            expected = [str(k) for k in range(first, last + 1) if k not in absent]
            for label in LETTERED.get(u['unit_id'], []):
                expected.insert(expected.index(label[:-1]) + 1, label)
            require(numbers == expected,
                    f'{u["unit_id"]}: sections {numbers[:3]}…{numbers[-3:]} ({len(numbers)})')
        else:
            require(not numbers, f'{u["unit_id"]}: unexpected sections {numbers[:5]}')
        for off, k in sections:
            line = text[off:].split('\n', 1)[0]
            require(off == 0 or text[off - 2:off] == '\n\n', f'{u["unit_id"]}: section {k} not at a paragraph start')
            require(line in lines, f'{u["unit_id"]}: section {k} line not a run-in line')
            body = text[off + len(line):].split('\n\n', 1)[0]  # the number joined to its text by one line break
            require(body.startswith('\n') and body[1:2].strip(), f'{u["unit_id"]}: section {k} not joined to its text')
        for line in lines:  # every run-in line, song titles included, opens its paragraph, its text on the next line
            require(len(re.findall('(?:^|\n\n)' + re.escape(line) + '\n(?=\\S)', text)) == 1,
                    f'{u["unit_id"]}: run-in line not joined to its text once: {line[:40]!r}')
        shorts = SHORTS.get(u['unit_id'], [])
        last_paragraph = text.rsplit('\n\n', 1)[-1]
        for q in shorts:  # once in the unit, a whole line ending its paragraph, not the unit's last
            require(text.count(q) == 1 and f'\n{q}\n\n' in text and q != last_paragraph,
                    f'{u["unit_id"]}: protected short paragraph {q!r}')
        require(len(set(lines)) == len(lines), f'{u["unit_id"]}: a run-in line repeats')
        cursor = u['start']
        for para in text.split('\n\n'):
            head = para.split()[0] if para.split() else ''
            at = s.find(head, cursor, u['end'])
            cursor = at + len(head) if at >= 0 else cursor
            paragraphs.append((u['unit_id'], ledger.line(at) if at >= 0 else None, para))
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        bodies_out.append(text)
        unit_report.append(dict(unit_id=u['unit_id'], work=u['work'], title=u['title'], locator=u['locator'],
                                date=u['date'], basis=BASIS[u['basis']], numbering=u['numbering'],
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()),
                                sections=[[off, k] for off, k in sections], run_in_lines=lines,
                                protected_short_paragraphs=shorts))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 5. The kit's guards, over regions found apart from the ledger.
    regions, head_regions = guard_regions(n, s, start, end)
    leak = leak_guard(s, [(u['start'], u['end']) for u in units], regions, bodies_out)
    shapes = {k: v for k, v in SITE_SHAPES.items()}
    sites = site_exact(s, ledger, [r for r in regions if r[2] != 'envelope'] + head_regions, body, shapes)
    GUARD_NOTES[n] = dict(leak=leak, sites=sites)

    # 6. Ledger counts and conservation.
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

    # 7. Contamination: per-category terms, then every stripped heading (and each of its lines) as an exact term.
    terms = dict(CONTAMINATION[n], envelope=COMMON_TERMS)
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] == 'heading':
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraph_set = {flat(p) for p in body.split('\n\n')} | {flat(ln) for p in body.split('\n\n') for ln in p.split('\n')}
    heading_hits = sorted(t for t in heading_terms if t in paragraph_set or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS[n]:
        require(p in paragraph_set, f'pg{n}: kept paragraph missing {p!r}')

    # 8. Brackets kept: an exact inventory; parentheses balanced.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS[n] and body.count('[') == len(kept_brackets) and
            body.count(']') == len(kept_brackets) + STRAY_CLOSERS.get(n, 0),
            f'pg{n} kept brackets {kept_brackets}')
    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f == n:
            x = unique(s, literal, start, end)
            pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), unit=owner(x), kind=kind,
                                covered_by=covered(x, x + len(literal)) or 'kept',
                                preview=flat(s[x:x + 60])[:60]))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    hyphen_joins = re.findall(r'\w+- \w+', body)
    raw_hyphens = [m.group() for m in re.finditer(r'\w-\n[ \t]*\w', s[start:end])]
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], translator=TRANSLATOR[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars),
        notes=dict(style=NOTE_STYLE[n], bodies=bodies, markers=markers, inside_other_strips=skipped),
        kept_brackets=kept_brackets, space_before_punctuation=gaps, word_join_spaces_inserted=joins,
        line_end_hyphens_joined_with_a_space=len(raw_hyphens), hyphen_space_forms_in_kept_text=len(hyphen_joins),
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
    require(manifest['figure_id'] == 'friedrich_nietzsche', 'Manifest figure mismatch')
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
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; kept brackets '
              f'{len(r["kept_brackets"])}; PENDING {len(r["pending"])}; clean {r["clean_sha256"]}')
    for n, g in GUARD_NOTES.items():
        print(f'pg{n} guards: leak regions by kind {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside '
              f'as his own {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {total}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
