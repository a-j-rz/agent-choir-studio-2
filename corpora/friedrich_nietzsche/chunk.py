"""Chunk the verified clean Nietzsche texts. Run from the repository root, after acquire.py:

    python corpora/friedrich_nietzsche/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes
data/chunks.jsonl and data/chunk_report.json. No model calls.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import (Protected, abbreviation_candidate, end_check, serialise, split_section,  # noqa: E402
                                title_check, word_stats, words)

BASE = Path('corpora/friedrich_nietzsche')
# (Gutenberg number, clean file, translator), in Manifest order.
SOURCES = ((51356, 'birth_of_tragedy', 'William A. Haussmann'),
           (51935, 'human_all_too_human', 'Helen Zimmern; the epode T. Common'),
           (52124, 'joyful_wisdom', 'Thomas Common; verse by Paul V. Cohn and Maude D. Petre'),
           (1998, 'zarathustra', 'Thomas Common'),
           (4363, 'beyond_good_and_evil', 'Helen Zimmern; the aftersong L. A. Magnus'),
           (52319, 'genealogy_of_morals', 'Horace B. Samuel'),
           (52263, 'twilight_antichrist', 'Anthony M. Ludovici'),
           (52190, 'ecce_homo', 'Anthony M. Ludovici'))
# Independent of configuration: Locke's list (Smith's, with his additions). The survey's hazard in the kept
# text, 'ST.' opening a run-in title of Human, All-Too-Human ("ST. LUKE XVIII. 14, IMPROVED."), is on it.
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect',
    'v.g', 'g', 'Eccl', 'Pol', 'Chap', 'Bk', 'ST', 'VI', 'i', 'ii', 'vi', 'ix', 'xx'))

# The units, a third statement apart from acquire.py and the Manifest: (unit id prefix, count, work).
UNIT_PLAN = [
    (['fn-bt-attempt', 'fn-bt-foreword', 'fn-bt-text'], 'The Birth of Tragedy'),
    (['fn-hah-preface'] + [f'fn-hah-d{i}' for i in range(1, 10)] + ['fn-hah-epode'], 'Human, All-Too-Human'),
    (['fn-jw-preface', 'fn-jw-prelude'] + [f'fn-jw-b{i}' for i in range(1, 6)] + ['fn-jw-songs'], 'The Joyful Wisdom'),
    (['fn-z-prologue'] + [f'fn-z-d{i:02d}' for i in range(1, 23)] + ['fn-z-p2'] + [f'fn-z-d{i:02d}' for i in range(23, 45)]
     + ['fn-z-p3'] + [f'fn-z-d{i:02d}' for i in range(45, 61)] + ['fn-z-p4'] + [f'fn-z-d{i:02d}' for i in range(61, 81)],
     'Thus Spake Zarathustra'),
    (['fn-bge-preface'] + [f'fn-bge-c{i}' for i in range(1, 10)] + ['fn-bge-aftersong'], 'Beyond Good and Evil'),
    (['fn-gm-preface', 'fn-gm-e1', 'fn-gm-e2', 'fn-gm-e3'], 'The Genealogy of Morals'),
    (['fn-ti-preface'] + [f'fn-ti-c{i:02d}' for i in range(1, 11)] + ['fn-ti-hammer'], 'Twilight of the Idols'),
    (['fn-ac-preface', 'fn-ac-text'], 'The Antichrist'),
    (['fn-eh-preface', 'fn-eh-wise', 'fn-eh-clever', 'fn-eh-books'] +
     [f'fn-eh-books-{k}' for k in ('bt', 'tos', 'hah', 'dawn', 'jw', 'z', 'bge', 'gm', 'ti', 'cw')] + ['fn-eh-fatality'],
     'Ecce Homo')]
WORK_OF = {uid: work for ids, work in UNIT_PLAN for uid in ids}
TOTAL_UNITS = 150
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')
# Locator-correctness (G3), independent of the writer: each section's number found in the chunk's unit text
# by its own reading of the printed forms, line by line. Printed otherwise: '6l.' is 61, 'I.' is 1.
# Every number is the first line of its section's paragraph (acquire.py renders inline numbers so); the
# Prelude's line, and Beyond Good and Evil 237's, carry the title after the number.
SECTION_LINE = {'dot': re.compile(r'(\d+|6l|I)\.?'), 'bare': re.compile(r'(\d+)\.?'),
                'prelude': re.compile(r'(\d+)\.(?: .*)?'), 'inline': re.compile(r'(\d+A?)\.(?: .*)?')}
PRINTED = {'6l': '61', 'I': '1'}
# Lost full stops (rule 10: kept as printed, PENDING; rule 15: the gap recorded): where the file drops a
# sentence's full stop, a run of text can exceed max_words with no permitted boundary, and the kit raises.
# Only then, and only at these sites, the recipe cuts at the lost sentence end, nearest the middle of the
# text the kit could not split: (unit, the words before the site, the words after it), found once.
LOST_STOPS = [
    ('fn-bge-c6', 'to "disinterested knowledge"', 'The objective man, who'),
    ('fn-bge-c6', 'one who is more powerful', 'He is only an instrument'),
    ('fn-bge-c6', 'no "purpose in himself"', 'The objective man is'),
    ('fn-bge-c6', 'outside forms and events', 'He calls up the'),
    ('fn-bge-c6', 'unrefined and negligent', 'Perhaps he is troubled'),
    ('fn-bge-c6', 'drapery of Western culture', 'It is therefore in'),
    ('fn-bge-c6', 'the charms of skepticism', 'The power to will'),
    ('fn-bge-c6', 'namely, in Russia', 'There the power to'),
    ('fn-bge-c6', 'from our physicists)', 'Perhaps not only Indian'),
    ('fn-bge-c6', 'newspaper at breakfast', 'I do not say'),
    ('fn-bge-c6', 'critic from the skeptic', 'I mean the certainty'),
    ('fn-bge-c6', 'even when the heart bleeds', 'They will be STERNER'),
    ('fn-bge-c6', 'YOU are least at home"', 'In the face of'),
    ('fn-bge-c6', 'and floods of selfishness', 'In the time of'),
    ('fn-ac-text', '_blighted_ in a single night', 'That which stood there'),
    ('fn-ac-text', 'to become master of it', 'The Christian and the')]
# Sentence ends the kit's boundary shape cannot see (a full stop before an opening parenthesis, or inside a
# closing one), in a run that exceeds max_words otherwise unsplit (rule 15, the same fallback): the same form.
UNSEEN_ENDS = [
    ('fn-bt-text', 'thing-in-itself of every phenomenon.', '(Schopenhauer, _Welt als Wille'),
    ('fn-bt-text', 'und Vorstellung,_ I. 310.)', 'To this most important perception')]
NO_BOUNDARY = 'no permitted split boundary'

# ───────── Independence (14-fix): a third statement, apart from acquire.py and the strip report ─────────
# Written as literals from the build verification round 3 confirmed; never loaded from acquire.py or the strip
# report. Any difference raises, naming the unit and the kind.
# (a) Per unit: its numbering, then the protected kinds, counted by chunk.py's own shape (NUMBER_HEAD below):
# run-in lines that open with a section number, run-in lines that do not (the Songs' titles), protected shorts.
PROTECTION = {
    'fn-bt-attempt': ('dot', 7, 0, 0), 'fn-bt-foreword': (None, 0, 0, 0), 'fn-bt-text': ('dot', 25, 0, 0),
    'fn-hah-preface': ('dot', 8, 0, 0), 'fn-hah-d1': ('dot', 34, 0, 0), 'fn-hah-d2': ('dot', 73, 0, 0),
    'fn-hah-d3': ('dot', 37, 0, 0), 'fn-hah-d4': ('dot', 79, 0, 0), 'fn-hah-d5': ('dot', 69, 0, 0),
    'fn-hah-d6': ('dot', 84, 0, 0), 'fn-hah-d7': ('dot', 61, 0, 0), 'fn-hah-d8': ('dot', 45, 0, 0),
    'fn-hah-d9': ('dot', 156, 0, 0), 'fn-hah-epode': ('stanza', 1, 0, 0), 'fn-jw-preface': ('dot', 4, 0, 0),
    'fn-jw-prelude': ('prelude', 63, 0, 0), 'fn-jw-b1': ('dot', 56, 0, 0), 'fn-jw-b2': ('dot', 51, 0, 0),
    'fn-jw-b3': ('dot', 168, 0, 0), 'fn-jw-b4': ('dot', 67, 0, 0), 'fn-jw-b5': ('dot', 41, 0, 0),
    'fn-jw-songs': ('songs', 0, 14, 0), 'fn-z-prologue': ('dot', 10, 0, 0), 'fn-z-d01': ('dot', 0, 0, 0),
    'fn-z-d02': ('dot', 0, 0, 0), 'fn-z-d03': ('dot', 0, 0, 0), 'fn-z-d04': ('dot', 0, 0, 0),
    'fn-z-d05': ('dot', 0, 0, 0), 'fn-z-d06': ('dot', 0, 0, 0), 'fn-z-d07': ('dot', 0, 0, 0),
    'fn-z-d08': ('dot', 0, 0, 0), 'fn-z-d09': ('dot', 0, 0, 0), 'fn-z-d10': ('dot', 0, 0, 0),
    'fn-z-d11': ('dot', 0, 0, 0), 'fn-z-d12': ('dot', 0, 0, 0), 'fn-z-d13': ('dot', 0, 0, 0),
    'fn-z-d14': ('dot', 0, 0, 0), 'fn-z-d15': ('dot', 0, 0, 0), 'fn-z-d16': ('dot', 0, 0, 0),
    'fn-z-d17': ('dot', 0, 0, 0), 'fn-z-d18': ('dot', 0, 0, 0), 'fn-z-d19': ('dot', 0, 0, 0),
    'fn-z-d20': ('dot', 0, 0, 0), 'fn-z-d21': ('dot', 0, 0, 0), 'fn-z-d22': ('dot', 3, 0, 0),
    'fn-z-p2': (None, 0, 0, 0), 'fn-z-d23': ('dot', 0, 0, 0), 'fn-z-d24': ('dot', 0, 0, 0),
    'fn-z-d25': ('dot', 0, 0, 0), 'fn-z-d26': ('dot', 0, 0, 0), 'fn-z-d27': ('dot', 0, 0, 0),
    'fn-z-d28': ('dot', 0, 0, 0), 'fn-z-d29': ('dot', 0, 0, 0), 'fn-z-d30': ('dot', 0, 0, 0),
    'fn-z-d31': ('dot', 0, 0, 0), 'fn-z-d32': ('dot', 0, 0, 0), 'fn-z-d33': ('dot', 0, 0, 0),
    'fn-z-d34': ('dot', 0, 0, 0), 'fn-z-d35': ('dot', 0, 0, 0), 'fn-z-d36': ('dot', 0, 0, 0),
    'fn-z-d37': ('dot', 0, 0, 0), 'fn-z-d38': ('dot', 0, 0, 0), 'fn-z-d39': ('dot', 0, 0, 0),
    'fn-z-d40': ('dot', 0, 0, 0), 'fn-z-d41': ('dot', 0, 0, 0), 'fn-z-d42': ('dot', 0, 0, 0),
    'fn-z-d43': ('dot', 0, 0, 0), 'fn-z-d44': ('dot', 0, 0, 0), 'fn-z-p3': (None, 0, 0, 0),
    'fn-z-d45': ('dot', 0, 0, 0), 'fn-z-d46': ('dot', 2, 0, 0), 'fn-z-d47': ('dot', 0, 0, 0),
    'fn-z-d48': ('dot', 0, 0, 0), 'fn-z-d49': ('dot', 3, 0, 0), 'fn-z-d50': ('dot', 0, 0, 0),
    'fn-z-d51': ('dot', 0, 0, 0), 'fn-z-d52': ('dot', 2, 0, 0), 'fn-z-d53': ('dot', 0, 0, 0),
    'fn-z-d54': ('dot', 2, 0, 0), 'fn-z-d55': ('dot', 2, 0, 0), 'fn-z-d56': ('dot', 30, 0, 0),
    'fn-z-d57': ('dot', 2, 0, 0), 'fn-z-d58': ('dot', 0, 0, 0), 'fn-z-d59': ('dot', 3, 0, 11),
    'fn-z-d60': ('dot', 7, 0, 0), 'fn-z-p4': (None, 0, 0, 0), 'fn-z-d61': ('dot', 0, 0, 0),
    'fn-z-d62': ('dot', 0, 0, 0), 'fn-z-d63': ('dot', 2, 0, 0), 'fn-z-d64': ('dot', 0, 0, 0),
    'fn-z-d65': ('dot', 2, 0, 0), 'fn-z-d66': ('dot', 0, 0, 0), 'fn-z-d67': ('dot', 0, 0, 0),
    'fn-z-d68': ('dot', 0, 0, 0), 'fn-z-d69': ('dot', 0, 0, 0), 'fn-z-d70': ('dot', 0, 0, 0),
    'fn-z-d71': ('dot', 0, 0, 0), 'fn-z-d72': ('dot', 0, 0, 0), 'fn-z-d73': ('dot', 20, 0, 0),
    'fn-z-d74': ('dot', 3, 0, 0), 'fn-z-d75': ('dot', 0, 0, 0), 'fn-z-d76': ('dot', 2, 0, 0),
    'fn-z-d77': ('dot', 2, 0, 0), 'fn-z-d78': ('dot', 3, 0, 0), 'fn-z-d79': ('dot', 12, 0, 0),
    'fn-z-d80': ('dot', 0, 0, 0), 'fn-bge-preface': (None, 0, 0, 0), 'fn-bge-c1': ('inline', 23, 0, 0),
    'fn-bge-c2': ('inline', 21, 0, 0), 'fn-bge-c3': ('inline', 18, 0, 0), 'fn-bge-c4': ('inline', 125, 0, 0),
    'fn-bge-c5': ('inline', 18, 0, 0), 'fn-bge-c6': ('inline', 10, 0, 0), 'fn-bge-c7': ('inline', 27, 0, 0),
    'fn-bge-c8': ('inline', 17, 0, 0), 'fn-bge-c9': ('inline', 40, 0, 0), 'fn-bge-aftersong': ('stanza', 15, 0, 0),
    'fn-gm-preface': ('dot', 8, 0, 0), 'fn-gm-e1': ('dot', 17, 0, 0), 'fn-gm-e2': ('dot', 25, 0, 0),
    'fn-gm-e3': ('dot', 28, 0, 0), 'fn-ti-preface': (None, 0, 0, 0), 'fn-ti-c01': ('bare', 44, 0, 0),
    'fn-ti-c02': ('bare', 12, 0, 0), 'fn-ti-c03': ('bare', 6, 0, 0), 'fn-ti-c04': ('inline', 6, 0, 0),
    'fn-ti-c05': ('bare', 6, 0, 0), 'fn-ti-c06': ('bare', 8, 0, 0), 'fn-ti-c07': ('bare', 5, 0, 0),
    'fn-ti-c08': ('bare', 7, 0, 0), 'fn-ti-c09': ('bare', 51, 0, 0), 'fn-ti-c10': ('bare', 5, 0, 0),
    'fn-ti-hammer': (None, 0, 0, 0), 'fn-ac-preface': (None, 0, 0, 0), 'fn-ac-text': ('bare', 61, 0, 0),
    'fn-eh-preface': ('bare', 4, 0, 0), 'fn-eh-wise': ('bare', 7, 0, 0), 'fn-eh-clever': ('bare', 10, 0, 0),
    'fn-eh-books': ('bare', 5, 0, 0), 'fn-eh-books-bt': ('bare', 2, 0, 0), 'fn-eh-books-tos': ('bare', 3, 0, 0),
    'fn-eh-books-hah': ('bare', 6, 0, 0), 'fn-eh-books-dawn': ('bare', 2, 0, 0),
    'fn-eh-books-jw': ('bare', 1, 0, 0), 'fn-eh-books-z': ('bare', 8, 0, 0), 'fn-eh-books-bge': ('bare', 2, 0, 0),
    'fn-eh-books-gm': (None, 0, 0, 0), 'fn-eh-books-ti': ('bare', 3, 0, 0), 'fn-eh-books-cw': ('bare', 4, 0, 0),
    'fn-eh-fatality': ('bare', 9, 0, 0),
}
# (b) chunk.py's own paragraph shapes. Every paragraph with a line break inside it opens with a protected
# run-in line (every other paragraph is flattened). Every paragraph shaped like a numbered aphorism head
# (NUMBER_HEAD), a run-in title (TITLE_HEAD) or a short label (two words or fewer), and not opened by a
# protected line or itself a protected short, is in this allowance list, pinned per unit as a whole.
NUMBER_HEAD = re.compile(r'(?:\d+[A-Z]?|6l)\.?(?=\s|--|$)|[IVXL]+\.(?=\s|--|$)')
TITLE_HEAD = re.compile(r'"?[A-Z][A-Z\'’\-]+(?:[ ,]+[A-Z\'’\-()]+)+[.!?"]*(?=--|\s*$)')
SHAPE_ALLOWANCE = {
    'fn-z-d59': ['_Twelve!_'],  # the twelfth stroke ends the unit and labels nothing (settlement §5)
    'fn-z-d60': ['FOR I LOVE THEE, O ETERNITY!'] * 7,  # the Seven Seals' refrain, closing each seal
    'fn-bge-c7': ['SANS GENIE ET SANS ESPRIT!'],  # the last line of the verse in aphorism 228
    'fn-gm-e1': ['Further!', 'Further!', 'Further!', 'Enough! Enough!'],  # the dialogue of the First Essay, 14
    'fn-ti-preface': ['FRIEDRICH NIETZSCHE.'],  # signatures (rule 6)
    'fn-ti-hammer': ['III., 29.'],  # the citation closing The Hammer Speaketh (owner, option a)
    'fn-ac-preface': ['FRIEDRICH NIETZSCHE.'],
    'fn-eh-preface': ['FRIEDRICH NIETZSCHE.'],
}
# (c) Per unit, the distinctive words of its printed heading (those its title carries), then the words its
# title carries from elsewhere (the Part, "Ch.", the parent division). Lower case, stop words and Roman
# numerals dropped, "Pt. II" read as "second part". The heading words must be in the strip report's printed
# headings, and the title's words must be exactly the two together. A unit titled by its work alone (fn-bt-text,
# fn-ac-text) uses the work's words; a unit with no printed heading (fn-ac-text) has no distinctive words.
UNIT_WORDS = {
    'fn-bt-attempt': ('attempt criticism self', ''),
    'fn-bt-foreword': ('foreword richard wagner', ''),
    'fn-bt-text': ('birth tragedy', ''),
    'fn-hah-preface': ('preface', ''),
    'fn-hah-d1': ('division first last things', ''),
    'fn-hah-d2': ('division history moral second sentiments', ''),
    'fn-hah-d3': ('division life religious third', ''),
    'fn-hah-d4': ('artists authors concerning division fourth soul', ''),
    'fn-hah-d5': ('culture division fifth higher lower signs', ''),
    'fn-hah-d6': ('division man sixth society', ''),
    'fn-hah-d7': ('child division seventh wife', ''),
    'fn-hah-d8': ('division eighth glance state', ''),
    'fn-hah-d9': ('alone division himself man ninth', ''),
    'fn-hah-epode': ('among epode friends', ''),
    'fn-jw-preface': ('edition preface second', ''),
    'fn-jw-prelude': ('jest prelude revenge rhyme ruse', ''),
    'fn-jw-b1': ('book first', ''),
    'fn-jw-b2': ('book second', ''),
    'fn-jw-b3': ('book third', ''),
    'fn-jw-b4': ('book fourth januarius sanctus', ''),
    'fn-jw-b5': ('book fearless fifth ones', ''),
    'fn-jw-songs': ('appendix bird free prince songs', ''),
    'fn-z-prologue': ('first part prologue zarathustra', ''),
    'fn-z-d01': ('metamorphoses three', 'first part'),
    'fn-z-d02': ('academic chairs virtue', 'first part'),
    'fn-z-d03': ('backworldsmen', 'first part'),
    'fn-z-d04': ('body despisers', 'first part'),
    'fn-z-d05': ('joys passions', 'first part'),
    'fn-z-d06': ('criminal pale', 'first part'),
    'fn-z-d07': ('reading writing', 'first part'),
    'fn-z-d08': ('hill tree', 'first part'),
    'fn-z-d09': ('death preachers', 'first part'),
    'fn-z-d10': ('war warriors', 'first part'),
    'fn-z-d11': ('idol new', 'first part'),
    'fn-z-d12': ('flies market place', 'first part'),
    'fn-z-d13': ('chastity', 'first part'),
    'fn-z-d14': ('friend', 'first part'),
    'fn-z-d15': ('goals one thousand', 'first part'),
    'fn-z-d16': ('love neighbour', 'first part'),
    'fn-z-d17': ('creating one way', 'first part'),
    'fn-z-d18': ('old women young', 'first part'),
    'fn-z-d19': ('adder bite', 'first part'),
    'fn-z-d20': ('child marriage', 'first part'),
    'fn-z-d21': ('death voluntary', 'first part'),
    'fn-z-d22': ('bestowing virtue', 'first part'),
    'fn-z-p2': ('part second', ''),
    'fn-z-d23': ('child mirror with', 'part second'),
    'fn-z-d24': ('happy isles', 'part second'),
    'fn-z-d25': ('pitiful', 'part second'),
    'fn-z-d26': ('priests', 'part second'),
    'fn-z-d27': ('virtuous', 'part second'),
    'fn-z-d28': ('rabble', 'part second'),
    'fn-z-d29': ('tarantulas', 'part second'),
    'fn-z-d30': ('famous ones wise', 'part second'),
    'fn-z-d31': ('night song', 'part second'),
    'fn-z-d32': ('dance song', 'part second'),
    'fn-z-d33': ('grave song', 'part second'),
    'fn-z-d34': ('self surpassing', 'part second'),
    'fn-z-d35': ('ones sublime', 'part second'),
    'fn-z-d36': ('culture land', 'part second'),
    'fn-z-d37': ('immaculate perception', 'part second'),
    'fn-z-d38': ('scholars', 'part second'),
    'fn-z-d39': ('poets', 'part second'),
    'fn-z-d40': ('events great', 'part second'),
    'fn-z-d41': ('soothsayer', 'part second'),
    'fn-z-d42': ('redemption', 'part second'),
    'fn-z-d43': ('manly prudence', 'part second'),
    'fn-z-d44': ('hour stillest', 'part second'),
    'fn-z-p3': ('part third', ''),
    'fn-z-d45': ('wanderer', 'part third'),
    'fn-z-d46': ('enigma vision', 'part third'),
    'fn-z-d47': ('bliss involuntary', 'part third'),
    'fn-z-d48': ('before sunrise', 'part third'),
    'fn-z-d49': ('bedwarfing virtue', 'part third'),
    'fn-z-d50': ('mount olive', 'part third'),
    'fn-z-d51': ('passing', 'part third'),
    'fn-z-d52': ('apostates', 'part third'),
    'fn-z-d53': ('home return', 'part third'),
    'fn-z-d54': ('evil things three', 'part third'),
    'fn-z-d55': ('gravity spirit', 'part third'),
    'fn-z-d56': ('new old tables', 'part third'),
    'fn-z-d57': ('convalescent', 'part third'),
    'fn-z-d58': ('great longing', 'part third'),
    'fn-z-d59': ('dance second song', 'part third'),
    'fn-z-d60': ('seals seven', 'part third'),
    'fn-z-p4': ('fourth part', ''),
    'fn-z-d61': ('honey sacrifice', 'fourth part'),
    'fn-z-d62': ('cry distress', 'fourth part'),
    'fn-z-d63': ('kings talk with', 'fourth part'),
    'fn-z-d64': ('leech', 'fourth part'),
    'fn-z-d65': ('magician', 'fourth part'),
    'fn-z-d66': ('out service', 'fourth part'),
    'fn-z-d67': ('man ugliest', 'fourth part'),
    'fn-z-d68': ('beggar voluntary', 'fourth part'),
    'fn-z-d69': ('shadow', 'fourth part'),
    'fn-z-d70': ('noontide', 'fourth part'),
    'fn-z-d71': ('greeting', 'fourth part'),
    'fn-z-d72': ('supper', 'fourth part'),
    'fn-z-d73': ('higher man', 'fourth part'),
    'fn-z-d74': ('melancholy song', 'fourth part'),
    'fn-z-d75': ('science', 'fourth part'),
    'fn-z-d76': ('among daughters desert', 'fourth part'),
    'fn-z-d77': ('awakening', 'fourth part'),
    'fn-z-d78': ('ass festival', 'fourth part'),
    'fn-z-d79': ('drunken song', 'fourth part'),
    'fn-z-d80': ('sign', 'fourth part'),
    'fn-bge-preface': ('preface', ''),
    'fn-bge-c1': ('philosophers prejudices', 'ch'),
    'fn-bge-c2': ('free spirit', 'ch'),
    'fn-bge-c3': ('mood religious', 'ch'),
    'fn-bge-c4': ('apophthegms interludes', 'ch'),
    'fn-bge-c5': ('history morals natural', 'ch'),
    'fn-bge-c6': ('scholars we', 'ch'),
    'fn-bge-c7': ('our virtues', 'ch'),
    'fn-bge-c8': ('countries peoples', 'ch'),
    'fn-bge-c9': ('is noble what', 'ch'),
    'fn-bge-aftersong': ('heights', 'aftersong'),
    'fn-gm-preface': ('preface', ''),
    'fn-gm-e1': ('bad essay evil first good', ''),
    'fn-gm-e2': ('bad conscience essay guilt like second', ''),
    'fn-gm-e3': ('ascetic essay ideals is meaning third what', ''),
    'fn-ti-preface': ('preface', ''),
    'fn-ti-c01': ('maxims missiles', ''),
    'fn-ti-c02': ('problem socrates', ''),
    'fn-ti-c03': ('philosophy reason', ''),
    'fn-ti-c04': ('became error fable history how true ultimately world', ''),
    'fn-ti-c05': ('enemy morality nature', ''),
    'fn-ti-c06': ('errors four great', ''),
    'fn-ti-c07': ('improvers mankind', ''),
    'fn-ti-c08': ('germans lack things', ''),
    'fn-ti-c09': ('age skirmishes war with', ''),
    'fn-ti-c10': ('ancients owe things', ''),
    'fn-ti-hammer': ('hammer speaketh', ''),
    'fn-ac-preface': ('preface', ''),
    'fn-ac-text': ('', 'antichrist'),
    'fn-eh-preface': ('preface', ''),
    'fn-eh-wise': ('am so why wise', ''),
    'fn-eh-clever': ('am clever so why', ''),
    'fn-eh-books': ('books excellent such why write', ''),
    'fn-eh-books-bt': ('birth tragedy', 'books excellent such why write'),
    'fn-eh-books-tos': ('out season thoughts', 'books excellent such why write'),
    'fn-eh-books-hah': ('all human too', 'books excellent such why write'),
    'fn-eh-books-dawn': ('about dawn day morality prejudice thoughts', 'books excellent such why write'),
    'fn-eh-books-jw': ('gaya joyful la scienza wisdom', 'books excellent such why write'),
    'fn-eh-books-z': ('all book none spake thus zarathustra', 'books excellent such why write'),
    'fn-eh-books-bge': ('beyond evil future good philosophy prelude', 'books excellent such why write'),
    'fn-eh-books-gm': ('genealogy morals polemic', 'books excellent such why write'),
    'fn-eh-books-ti': ('hammer how idols philosophise twilight with', 'books excellent such why write'),
    'fn-eh-books-cw': ('case musician problem wagner', 'books excellent such why write'),
    'fn-eh-fatality': ('am fatality why', ''),
}
WORD_STOP = frozenset(('the', 'of', 'and', 'a', 'an', 'in', 'on', 'at', 'to', 'by', 'as', 'for', 'from', 's'))
ORDINAL = {'I': 'first', 'II': 'second', 'III': 'third', 'IV': 'fourth'}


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


def lost_stop_sites(uid, text):
    """The offsets in `text` of the listed lost full stops and unseen sentence ends of unit `uid`, each found once."""
    sites = []
    for unit, left, right in LOST_STOPS + UNSEEN_ENDS:
        if unit == uid:
            at = [m.start() for m in re.finditer(re.escape(f'{left} {right}'), text)]
            require(len(at) <= 1, f'{uid}: lost full stop found {len(at)} times: {left!r}')
            sites += [at[0] + len(left)] if at else []
    return sites


def chunk_unit(uid, text, maximum, abbreviations, protected, forced):
    """The kit's protected splitter on `text`; where it finds no permitted boundary, a cut at the listed lost full
    stop nearest the middle of `text` (by words), and the kit again on each side. Forced cuts go in `forced`."""
    try:
        return split_section(text, maximum, abbreviations, initials=True, protected=protected)
    except ValueError as e:
        if NO_BOUNDARY not in str(e):
            raise
        sites = lost_stop_sites(uid, text)
        require(bool(sites), f'{uid}: {e}')
        middle = words(text) / 2
        cut = min(sites, key=lambda x: (abs(words(text[:x]) - middle), x))
        require(text[cut] == ' ', f'{uid}: forced cut site')
        forced.append(text[:cut].split()[-1] + ' | ' + text[cut:].split()[0])
        return (chunk_unit(uid, text[:cut].rstrip(), maximum, abbreviations, protected, forced) +
                chunk_unit(uid, text[cut:].lstrip(), maximum, abbreviations, protected, forced))


def word_set(x):
    return {w for w in re.findall(r'[a-z]+', x.lower()) if w not in WORD_STOP and not re.fullmatch(r'[ivxl]+', w)}


def title_words(title, work):
    """The words of a unit title past its work ('Pt. N' read as the Part's ordinal); the work's own when the
    title is the work alone."""
    if title == work:
        division = title
    else:
        require(title.startswith(work + ', '), f'title does not open with its work: {title!r}')
        division = title[len(work) + 2:]
    return word_set(re.sub(r'\bPt\. ([IV]+)\b', lambda m: f'{ORDINAL[m[1]]} part', division))


def independent_checks(uid, u, text):
    """The third statement (14-fix): (a) numbering and protected counts, (b) paragraph shapes, (c) unit words."""
    numbering, numbers, titles, shorts = PROTECTION[uid]
    lines, short_set = u['run_in_lines'], set(u['protected_short_paragraphs'])
    found = dict(numbering=u['numbering'], numbers=sum(1 for x in lines if NUMBER_HEAD.match(x)),
                 titles=sum(1 for x in lines if not NUMBER_HEAD.match(x)), shorts=len(u['protected_short_paragraphs']))
    for kind, pinned in zip(found, (numbering, numbers, titles, shorts)):
        require(found[kind] == pinned, f'{uid}: protected {kind}: {found[kind]!r}, pinned {pinned!r}')
    opened_by, unprotected = set(lines), []
    for p in text.split('\n\n'):
        head, brk, rest = p.partition('\n')
        if not (brk and head in opened_by):
            rest = p
        if rest in short_set:
            continue
        require('\n' not in rest, f'{uid}: shape: a line break in a paragraph no protected line opens: {p[:50]!r}')
        if (rest is p and (NUMBER_HEAD.match(rest) or TITLE_HEAD.match(rest))) or len(rest.split()) <= 2:
            unprotected.append(rest)
    require(Counter(unprotected) == Counter(SHAPE_ALLOWANCE.get(uid, [])),
            f'{uid}: shape: head-, title- or label-shaped paragraphs unprotected and not allowed: '
            f'{sorted((Counter(unprotected) - Counter(SHAPE_ALLOWANCE.get(uid, []))).elements())[:3]}, '
            f'allowed and not found: {sorted((Counter(SHAPE_ALLOWANCE.get(uid, [])) - Counter(unprotected)).elements())[:3]}')
    distinctive, extra = (set(w.split()) for w in UNIT_WORDS[uid])
    heading = word_set(' '.join(u['headings']))
    require(distinctive <= heading and (distinctive or not u['headings']),
            f'{uid}: unit words: heading {sorted(heading)} lacks {sorted(distinctive - heading)}')
    words_now = title_words(u['title'], u['work'])
    require(words_now == distinctive | extra and words_now,
            f'{uid}: unit words: title {u["title"]!r} reads {sorted(words_now)}, pinned {sorted(distinctive | extra)}')
    year = u['date']
    require(u['locator'] == (f'{u["work"]} ({year})' if u['title'] == u['work'] else
                             f'{u["work"]} ({year}), {u["title"][len(u["work"]) + 2:]}'),
            f'{uid}: unit words: locator {u["locator"]!r} differs from the title')


def section_locator(locator, sections, a, b):
    """The writer: `locator, §X[–Y]` from acquire's section offsets: X the section the chunk text[a:b] begins
    in (or, before the first, the first that starts in it), Y the last that starts before its end."""
    inside = [k for x, k in sections if x < b]
    at_or_before = [k for x, k in sections if x <= a]
    if not inside:
        return locator
    first = at_or_before[-1] if at_or_before else inside[0]
    last = inside[-1]
    return f'{locator}, §{first}' if first == last else f'{locator}, §§{first}–{last}'


def recomputed_range(text, numbering, a, b):
    """G3, independent of section_locator: the section range of text[a:b] from the numbers found in the unit
    text itself, paragraph by paragraph, by the printed forms; '' when it holds none."""
    heads, pos = [], 0
    for para in text.split('\n\n'):
        first_line = para.split('\n', 1)[0]
        m = SECTION_LINE[numbering].fullmatch(first_line) if '\n' in para else None
        if m:
            heads.append((pos, PRINTED.get(m[1], m[1])))
        pos += len(para) + 2
    within = [k for x, k in heads if a < x < b]
    before = [k for x, k in heads if x <= a]
    if not before and not within:
        return ''
    first = before[-1] if before else within[0]
    last = within[-1] if within else first
    return f'§{first}' if first == last else f'§§{first}–{last}'


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'friedrich_nietzsche', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, *_ in SOURCES], 'Provenance order')
    plan = [uid for ids, _ in UNIT_PLAN for uid in ids]
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == plan and len(plan) == TOTAL_UNITS, 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen, located, lost_stop_cuts, sites_found = [], [], [], [], Counter(), [], Counter()
    clean_hashes, per_work, paragraph_end_abbreviations, protected_counts = {}, {}, [], Counter()
    for (n, name, translator), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        require(sr['translator'] == translator, f'{name}: translator differs from the strip report')
        units = list(parse_units(raw.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        mine = [k for k in plan if k in meta]
        require([u[0] for u in units] == mine == [u['unit_id'] for u in sr['units']], f'{name}: unit order or count')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and u['work'] == WORK_OF[uid] and u['title'].startswith(WORK_OF[uid]),
                    f'{uid}: unit label or work')
            require((u['date'], u['basis']) == (dating['date'], dating['basis']) and
                    dating['date_precision'] == 'year' and LOCATOR_YEAR.search(u['locator'])[1] == dating['date'],
                    f'{uid}: date differs from the strip report, Manifest or locator')
            independent_checks(uid, u, text)  # before anything is protected or located from the record
            numbering = u['numbering']
            protected = Protected(lines=frozenset(u['run_in_lines']), shorts=frozenset(u['protected_short_paragraphs']))
            require(len(protected.lines) == len(u['run_in_lines']) and
                    len(protected.shorts) == len(u['protected_short_paragraphs']), f'{uid}: a protected text repeats')
            protected_counts.update(lines=len(protected.lines), shorts=len(protected.shorts))
            listed = [s for s in LOST_STOPS + UNSEEN_ENDS if s[0] == uid]
            listed_at = set(lost_stop_sites(uid, text))  # checked apart from chunk_unit's own record of its cuts
            require(len(listed_at) == len(listed), f'{uid}: a listed forced-cut site is not in the unit')
            sites_found['listed'] += len(listed)
            forced = []
            pieces = chunk_unit(uid, text, maximum, abbreviations, protected, forced)
            lost_stop_cuts += [dict(unit_id=uid, at=f) for f in forced]
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            if len(pieces) > 1:
                split_units.append(dict(unit_id=uid, parts=len(pieces)))
            sections = [(x, k) for x, k in u['sections']] if numbering in ('dot', 'bare', 'prelude', 'inline') else []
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
                    pair = f'{piece.split()[-1]} | {pieces[i + 1].split()[0]}'
                    lost = offset in listed_at and gap == ' '
                    require(lost == (pair in forced), f'{cid}: a forced cut not at a listed site, or a listed site cut unrecorded')
                    unseen = lost and any(pair == f'{left.split()[-1]} | {right.split()[0]}' for _, left, right in UNSEEN_ENDS)
                    if '\n\n' not in gap:
                        require(piece[-1] in '.!?;' or lost, f'{cid}: invalid split')
                        cuts.append(dict(chunk_id=cid, unit_id=uid, kind='unseen_sentence_end' if unseen else
                                         'lost_full_stop' if lost else 'semicolon' if piece[-1] == ';' else 'sentence',
                                         left=piece.split()[-12:], right=pieces[i + 1].split()[:12]))
                        end_check([(cid, piece), ('next', pieces[i + 1])], END_ABBREVIATIONS, initials=True)
                    elif abbreviation_candidate(piece.split()[-1]) in END_ABBREVIATIONS:
                        paragraph_end_abbreviations.append(dict(chunk_id=cid, last_token=piece.split()[-1]))
                    offset += len(gap)
                count = words(piece)
                require(0 < count <= maximum, f'{cid}: word count {count}')
                loc = section_locator(u['locator'], sections, a, a + len(piece))
                if sections:
                    found = recomputed_range(text, numbering, a, a + len(piece))
                    require(loc == (f'{u["locator"]}, {found}' if found else u['locator']),
                            f'{cid}: locator {loc!r} differs from the sections it holds ({found!r})')
                    located['checked'] += 1
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=u['work'],
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=loc, text=piece, word_count=count,
                                   title=u['title'], date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=translator, source=n,
                                   source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
            # Every numbered section of the unit named by some chunk's locator, in order and contiguous.
            if sections:
                spans = []
                for c in chunks:
                    if c['book'] == uid:
                        m = re.search(r'§§?(\d+A?)(?:–(\d+A?))?$', c['locator'])
                        if m:
                            spans.append((m[1], m[2] or m[1]))
                order = [k for _, k in sections]
                idx = [(order.index(x), order.index(y)) for x, y in spans]
                require(idx and idx[0][0] == 0 and idx[-1][1] == len(order) - 1 and
                        all(p[1] in (q[0], q[0] - 1) for p, q in zip(idx, idx[1:])) and all(x <= y for x, y in idx),
                        f'{uid}: section locators do not cover the sections contiguously: {spans[:6]}')
    require(seen == plan and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(set(PROTECTION) == set(UNIT_WORDS) == set(seen), 'Independence tables name every unit')
    require(set(SHAPE_ALLOWANCE) <= set(seen), 'Shape allowance names a unit not built')
    require(sites_found['listed'] == len(LOST_STOPS) + len(UNSEEN_ENDS), 'Forced-cut sites found')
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
                  per_unit=dict(Counter(c['book'] for c in chunks)), nonparagraph_splits=cuts,
                  split_counts={'sentence': kinds['sentence'], 'semicolon': kinds['semicolon'],
                                'lost_full_stop': kinds['lost_full_stop'], 'unseen_sentence_end': kinds['unseen_sentence_end']},
                  forced_cuts=lost_stop_cuts,
                  end_check_passed=True, title_check_passed=True, locators_checked=located['checked'],
                  protected=dict(protected_counts), paragraph_end_abbreviations=paragraph_end_abbreviations,
                  heading_only_chunks=heading_only,
                  largest_chunks=[dict(chunk_id=c['chunk_id'], locator=c['locator'], word_count=c['word_count'])
                                  for c in sorted(chunks, key=lambda c: (-c['word_count'], c['chunk_id']))[:10]])
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; units {len(seen)}; words min/median/p90/max: '
          f'{stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per work: { {w: (v["units"], v["chunk_count"], v["words"]) for w, v in per_work.items()} }')
    print(f'Nonparagraph splits: {report["split_counts"]}; paragraph ends on an abbreviation: '
          f'{len(paragraph_end_abbreviations)}; protected {dict(protected_counts)}; locators checked {located["checked"]}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
