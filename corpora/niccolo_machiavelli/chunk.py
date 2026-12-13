"""Chunk the verified clean Machiavelli texts. Run from the repository root, after acquire.py:

    python corpora/niccolo_machiavelli/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes data/chunks.jsonl and
data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter. Nothing in Machiavelli's kept text needs protecting: every
heading is stripped (Rule 3), no run-in title or label is kept, and the speaker names of The Art of War open whole
speeches. So the protection is empty, and the kit's title_check still verifies that the pieces reproduce each unit.
No locator is finer than its unit.

Whitehorne's longest sentence (Book III, "The artillerie of the armie, suffiseth ten Cannons …") runs to 462 words and
684 model tokens with no semicolon, so no max_words passes the token gate (Rule 14) through the kit alone, whose last
fallback is a semicolon. At max_words 290 five of his sentences are longer than that with no semicolon. A sentence longer than max_words with no semicolon is therefore cut at its colons,
by the kit's own rule one step further: recursively at the colon followed by white space nearest half its words
(Rule 15, recorded in chunking.json). Every such sentence is pinned below (LONG_SENTENCES); everything else is split
by the kit's split_section.

The third statement (O68): this file's guards take their expectations from literals written here, from the build
verified at P9-F21_04, never from what acquire.py writes and never from lists both stages read. Per unit: the number
of kept paragraphs; every paragraph of eight words or fewer, exactly; the Art of War's speaker names, by count; and
the printed heading's words, which its title, its locator and the strip report's printed headings must carry.
Shape tests of this file's own run over every paragraph, anywhere in it, one for each kind of mark the recipe strips
(credits by the stripped hands' names), and every run of two or more words in capitals is pinned per unit.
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

BASE = Path('corpora/niccolo_machiavelli')
# (Gutenberg number, clean file, translator), in Manifest order.
SOURCES = ((1232, 'prince', 'W. K. Marriott'), (10827, 'discourses', 'Ninian Hill Thomson'),
           (2464, 'history_of_florence', 'anonymous (Universal Classics Library, 1901)'),
           (15772, 'art_of_war', 'Peter Whitehorne (1560)'))
# Independent of configuration: Smith's list as Kant's chunk.py carries it, and the hazards audited in Machiavelli's
# kept text (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect',
    'S', 'Cn', 'VI', 'VII', 'VIII', 'IX', 'XI', 'XII', 'CCC', 'CL', 'v', 'vi', 'viii', 'xv', 'xx', 'xxx', 'xxiiii',
    'xl', 'xc', 'lv', 'lxxx'))
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')

# ───── The third statement (O68): literals, written from the verified build ─────
# Unit id: date, in clean-file order. The strip report and the chronology are both checked against it.
UNITS = {
    'nm-prince-dedication': '1513', **{f'nm-prince-{k:02d}': '1513' for k in range(1, 27)},
    'nm-valentino': '1503', 'nm-castruccio': '1520',
    'nm-disc-dedication': '1517', 'nm-disc-1-preface': '1517', **{f'nm-disc-1-{k:02d}': '1517' for k in range(1, 61)},
    'nm-disc-2-preface': '1517', **{f'nm-disc-2-{k:02d}': '1517' for k in range(1, 34)},
    **{f'nm-disc-3-{k:02d}': '1517' for k in range(1, 50)},
    **{f'nm-hist-{b}-{k:02d}': '1525' for b, n in enumerate((7, 9, 7, 7, 7, 7, 6, 7), 1) for k in range(1, n + 1)},
    'nm-aow-proheme': '1521', **{f'nm-aow-{k}': '1521' for k in range(1, 8)}, 'nm-aow-readers': '1521',
}
TOTAL_UNITS = 240
# Unit id: the number of kept paragraphs (To the Readers: its opening paragraph and the seven figure descriptions).
PARAGRAPHS = {
    'nm-prince-dedication': 5, 'nm-prince-01': 4, 'nm-prince-02': 3, 'nm-prince-03': 18, 'nm-prince-04': 7,
    'nm-prince-05': 3, 'nm-prince-06': 8, 'nm-prince-07': 12, 'nm-prince-08': 8, 'nm-prince-09': 7, 'nm-prince-10':
    4, 'nm-prince-11': 5, 'nm-prince-12': 9, 'nm-prince-13': 11, 'nm-prince-14': 4, 'nm-prince-15': 2,
    'nm-prince-16': 5, 'nm-prince-17': 8, 'nm-prince-18': 7, 'nm-prince-19': 23, 'nm-prince-20': 6, 'nm-prince-21':
    8, 'nm-prince-22': 4, 'nm-prince-23': 6, 'nm-prince-24': 4, 'nm-prince-25': 8, 'nm-prince-26': 11,
    'nm-valentino': 18, 'nm-castruccio': 23, 'nm-disc-dedication': 5, 'nm-disc-1-preface': 5, 'nm-disc-1-01': 11,
    'nm-disc-1-02': 10, 'nm-disc-1-03': 3, 'nm-disc-1-04': 3, 'nm-disc-1-05': 6, 'nm-disc-1-06': 10, 'nm-disc-1-07':
    6, 'nm-disc-1-08': 5, 'nm-disc-1-09': 3, 'nm-disc-1-10': 5, 'nm-disc-1-11': 7, 'nm-disc-1-12': 6,
    'nm-disc-1-13': 2, 'nm-disc-1-14': 3, 'nm-disc-1-15': 2, 'nm-disc-1-16': 5, 'nm-disc-1-17': 6, 'nm-disc-1-18':
    8, 'nm-disc-1-19': 4, 'nm-disc-1-20': 1, 'nm-disc-1-21': 2, 'nm-disc-1-22': 3, 'nm-disc-1-23': 3,
    'nm-disc-1-24': 2, 'nm-disc-1-25': 3, 'nm-disc-1-26': 2, 'nm-disc-1-27': 1, 'nm-disc-1-28': 3, 'nm-disc-1-29':
    5, 'nm-disc-1-30': 3, 'nm-disc-1-31': 4, 'nm-disc-1-32': 1, 'nm-disc-1-33': 4, 'nm-disc-1-34': 4,
    'nm-disc-1-35': 2, 'nm-disc-1-36': 1, 'nm-disc-1-37': 6, 'nm-disc-1-38': 6, 'nm-disc-1-39': 4, 'nm-disc-1-40':
    12, 'nm-disc-1-41': 1, 'nm-disc-1-42': 2, 'nm-disc-1-43': 2, 'nm-disc-1-44': 3, 'nm-disc-1-45': 3,
    'nm-disc-1-46': 3, 'nm-disc-1-47': 6, 'nm-disc-1-48': 2, 'nm-disc-1-49': 6, 'nm-disc-1-50': 3, 'nm-disc-1-51':
    1, 'nm-disc-1-52': 4, 'nm-disc-1-53': 7, 'nm-disc-1-54': 4, 'nm-disc-1-55': 8, 'nm-disc-1-56': 3,
    'nm-disc-1-57': 1, 'nm-disc-1-58': 13, 'nm-disc-1-59': 4, 'nm-disc-1-60': 2, 'nm-disc-2-preface': 9,
    'nm-disc-2-01': 9, 'nm-disc-2-02': 13, 'nm-disc-2-03': 4, 'nm-disc-2-04': 11, 'nm-disc-2-05': 6, 'nm-disc-2-06':
    6, 'nm-disc-2-07': 2, 'nm-disc-2-08': 9, 'nm-disc-2-09': 3, 'nm-disc-2-10': 8, 'nm-disc-2-11': 4,
    'nm-disc-2-12': 9, 'nm-disc-2-13': 4, 'nm-disc-2-14': 3, 'nm-disc-2-15': 5, 'nm-disc-2-16': 10, 'nm-disc-2-17':
    13, 'nm-disc-2-18': 8, 'nm-disc-2-19': 10, 'nm-disc-2-20': 4, 'nm-disc-2-21': 4, 'nm-disc-2-22': 5,
    'nm-disc-2-23': 5, 'nm-disc-2-24': 14, 'nm-disc-2-25': 3, 'nm-disc-2-26': 4, 'nm-disc-2-27': 6, 'nm-disc-2-28':
    3, 'nm-disc-2-29': 4, 'nm-disc-2-30': 7, 'nm-disc-2-31': 3, 'nm-disc-2-32': 8, 'nm-disc-2-33': 4,
    'nm-disc-3-01': 12, 'nm-disc-3-02': 3, 'nm-disc-3-03': 3, 'nm-disc-3-04': 2, 'nm-disc-3-05': 4, 'nm-disc-3-06':
    46, 'nm-disc-3-07': 3, 'nm-disc-3-08': 7, 'nm-disc-3-09': 5, 'nm-disc-3-10': 8, 'nm-disc-3-11': 6,
    'nm-disc-3-12': 6, 'nm-disc-3-13': 5, 'nm-disc-3-14': 6, 'nm-disc-3-15': 4, 'nm-disc-3-16': 2, 'nm-disc-3-17':
    2, 'nm-disc-3-18': 3, 'nm-disc-3-19': 3, 'nm-disc-3-20': 3, 'nm-disc-3-21': 5, 'nm-disc-3-22': 12,
    'nm-disc-3-23': 2, 'nm-disc-3-24': 2, 'nm-disc-3-25': 5, 'nm-disc-3-26': 4, 'nm-disc-3-27': 4, 'nm-disc-3-28':
    3, 'nm-disc-3-29': 3, 'nm-disc-3-30': 5, 'nm-disc-3-31': 7, 'nm-disc-3-32': 2, 'nm-disc-3-33': 6,
    'nm-disc-3-34': 8, 'nm-disc-3-35': 5, 'nm-disc-3-36': 5, 'nm-disc-3-37': 7, 'nm-disc-3-38': 3, 'nm-disc-3-39':
    4, 'nm-disc-3-40': 2, 'nm-disc-3-41': 2, 'nm-disc-3-42': 3, 'nm-disc-3-43': 3, 'nm-disc-3-44': 4,
    'nm-disc-3-45': 1, 'nm-disc-3-46': 2, 'nm-disc-3-47': 1, 'nm-disc-3-48': 3, 'nm-disc-3-49': 4, 'nm-hist-1-01':
    7, 'nm-hist-1-02': 12, 'nm-hist-1-03': 6, 'nm-hist-1-04': 8, 'nm-hist-1-05': 7, 'nm-hist-1-06': 8,
    'nm-hist-1-07': 11, 'nm-hist-2-01': 6, 'nm-hist-2-02': 10, 'nm-hist-2-03': 9, 'nm-hist-2-04': 14,
    'nm-hist-2-05': 9, 'nm-hist-2-06': 9, 'nm-hist-2-07': 8, 'nm-hist-2-08': 20, 'nm-hist-2-09': 11, 'nm-hist-3-01':
    20, 'nm-hist-3-02': 10, 'nm-hist-3-03': 8, 'nm-hist-3-04': 10, 'nm-hist-3-05': 8, 'nm-hist-3-06': 9,
    'nm-hist-3-07': 7, 'nm-hist-4-01': 7, 'nm-hist-4-02': 7, 'nm-hist-4-03': 9, 'nm-hist-4-04': 9, 'nm-hist-4-05':
    8, 'nm-hist-4-06': 7, 'nm-hist-4-07': 11, 'nm-hist-5-01': 8, 'nm-hist-5-02': 9, 'nm-hist-5-03': 9,
    'nm-hist-5-04': 7, 'nm-hist-5-05': 9, 'nm-hist-5-06': 7, 'nm-hist-5-07': 5, 'nm-hist-6-01': 8, 'nm-hist-6-02':
    9, 'nm-hist-6-03': 8, 'nm-hist-6-04': 10, 'nm-hist-6-05': 10, 'nm-hist-6-06': 9, 'nm-hist-6-07': 7,
    'nm-hist-7-01': 5, 'nm-hist-7-02': 8, 'nm-hist-7-03': 7, 'nm-hist-7-04': 6, 'nm-hist-7-05': 5, 'nm-hist-7-06':
    5, 'nm-hist-8-01': 6, 'nm-hist-8-02': 6, 'nm-hist-8-03': 7, 'nm-hist-8-04': 11, 'nm-hist-8-05': 6,
    'nm-hist-8-06': 12, 'nm-hist-8-07': 5, 'nm-aow-proheme': 1, 'nm-aow-1': 67, 'nm-aow-2': 35, 'nm-aow-3': 28,
    'nm-aow-4': 12, 'nm-aow-5': 18, 'nm-aow-6': 23, 'nm-aow-7': 63, 'nm-aow-readers': 8,
}
# Every kept paragraph of SHORT_WORDS words or fewer, unit by unit, exactly (a heading or label left in would be one).
SHORT_WORDS = 8
SHORT_PARAGRAPHS = {
    'nm-disc-1-21': ["“To arms shall Tullus rouse His sluggish warriors.”"],
    'nm-aow-1': ["COSIMO. What waie ought to bee used then?", "COSIMO. Why?", "COSIMO. Of what age would you choose them?", "COSIMO. I doe not understonde well this distinction.", "COSIMO. How would you choose them?"],
    'nm-aow-2': ["COSIMO. Whereof cometh so moche disavauntage?", "COSIMO. Tell therefore, how you would arme them?"],
    'nm-aow-7': ["Discipline maie doe more in warre, then furie.", "New and sudden thynges, make armies afrayde."],
}
# The Art of War's speakers, by the paragraphs each name opens (FABUICIO and COSMO as printed, PENDING).
SPEAKERS = {
    'nm-aow-proheme': {},
    'nm-aow-1': {"COSIMO": 30, "COSMO": 1, "FABRICIO": 31, "FABUICIO": 1},
    'nm-aow-2': {"COSIMO": 16, "FABRICIO": 16},
    'nm-aow-3': {"COSIMO": 3, "FABRICIO": 13, "LUIGI": 11, "ZANOBI": 1},
    'nm-aow-4': {"FABRICIO": 5, "LUIGI": 1, "ZANOBI": 5},
    'nm-aow-5': {"FABRICIO": 9, "ZANOBI": 8},
    'nm-aow-6': {"BAPTISTE": 8, "FABRICIO": 8, "ZANOBI": 1},
    'nm-aow-7': {"BAPTISTE": 5, "FABRICIO": 5},
    'nm-aow-readers': {},
}
# Unit id: the distinctive words of its printed heading, which its title, its locator and the strip report's printed
# headings must contain (case and underscores ignored, note markers like [1] removed, whole words). A pair is
# (the printed words, the words of the title and locator), where the two differ.
HEADING_WORDS = {
    'nm-prince-dedication': ("DEDICATION", "LORENZO DI PIERO DE’ MEDICI"),
    'nm-prince-01': ("CHAPTER I", "HOW MANY KINDS OF PRINCIPALITIES"),
    'nm-prince-02': ("CHAPTER II", "CONCERNING HEREDITARY PRINCIPALITIES"),
    'nm-prince-03': ("CHAPTER III", "CONCERNING MIXED PRINCIPALITIES"),
    'nm-prince-04': ("CHAPTER IV", "WHY THE KINGDOM OF DARIUS,"),
    'nm-prince-05': ("CHAPTER V", "CONCERNING THE WAY TO GOVERN"),
    'nm-prince-06': ("CHAPTER VI", "CONCERNING NEW PRINCIPALITIES WHICH ARE"),
    'nm-prince-07': ("CHAPTER VII", "CONCERNING NEW PRINCIPALITIES WHICH ARE"),
    'nm-prince-08': ("CHAPTER VIII", "CONCERNING THOSE WHO HAVE OBTAINED"),
    'nm-prince-09': ("CHAPTER IX", "CONCERNING A CIVIL PRINCIPALITY"),
    'nm-prince-10': ("CHAPTER X", "CONCERNING THE WAY IN WHICH"),
    'nm-prince-11': ("CHAPTER XI", "CONCERNING ECCLESIASTICAL PRINCIPALITIES"),
    'nm-prince-12': ("CHAPTER XII", "HOW MANY KINDS OF SOLDIERY"),
    'nm-prince-13': ("CHAPTER XIII", "CONCERNING AUXILIARIES, MIXED SOLDIERY, AND"),
    'nm-prince-14': ("CHAPTER XIV", "THAT WHICH CONCERNS A PRINCE"),
    'nm-prince-15': ("CHAPTER XV", "CONCERNING THINGS FOR WHICH MEN,"),
    'nm-prince-16': ("CHAPTER XVI", "CONCERNING LIBERALITY AND MEANNESS"),
    'nm-prince-17': ("CHAPTER XVII", "CONCERNING CRUELTY AND CLEMENCY, AND"),
    'nm-prince-18': ("CHAPTER XVIII", "CONCERNING THE WAY IN WHICH"),
    'nm-prince-19': ("CHAPTER XIX", "THAT ONE SHOULD AVOID BEING"),
    'nm-prince-20': ("CHAPTER XX", "ARE FORTRESSES, AND MANY OTHER"),
    'nm-prince-21': ("CHAPTER XXI", "HOW A PRINCE SHOULD CONDUCT"),
    'nm-prince-22': ("CHAPTER XXII", "CONCERNING THE SECRETARIES OF PRINCES"),
    'nm-prince-23': ("CHAPTER XXIII", "HOW FLATTERERS SHOULD BE AVOIDED"),
    'nm-prince-24': ("CHAPTER XXIV", "WHY THE PRINCES OF ITALY"),
    'nm-prince-25': ("CHAPTER XXV", "WHAT FORTUNE CAN EFFECT IN"),
    'nm-prince-26': ("CHAPTER XXVI", "AN EXHORTATION TO LIBERATE ITALY"),
    'nm-valentino': ("DUKE VALENTINO", "VITELLOZZO VITELLI"),
    'nm-castruccio': ("CASTRUCCIO CASTRACANI OF LUCCA", "ZANOBI BUONDELMONTI"),
    'nm-disc-dedication': ("ZANOBI BUONDELMONTI AND COSIMO RUCELLAI",),
    'nm-disc-1-preface': ("BOOK I", "PREFACE"),
    'nm-disc-1-01': ("CHAPTER I", "OF THE BEGINNINGS OF CITIES"),
    'nm-disc-1-02': ("CHAPTER II", "OF THE VARIOUS KINDS OF"),
    'nm-disc-1-03': ("CHAPTER III", "OF THE ACCIDENTS WHICH LED"),
    'nm-disc-1-04': ("CHAPTER IV", "THAT THE DISSENSIONS BETWEEN THE"),
    'nm-disc-1-05': ("CHAPTER V", "WHETHER THE GUARDIANSHIP OF PUBLIC"),
    'nm-disc-1-06': ("CHAPTER VI", "WHETHER IT WAS POSSIBLE IN"),
    'nm-disc-1-07': ("CHAPTER VII", "THAT TO PRESERVE LIBERTY IN"),
    'nm-disc-1-08': ("CHAPTER VIII", "THAT CALUMNY IS AS HURTFUL"),
    'nm-disc-1-09': ("CHAPTER IX", "THAT TO GIVE NEW INSTITUTIONS"),
    'nm-disc-1-10': ("CHAPTER X", "THAT IN PROPORTION AS THE"),
    'nm-disc-1-11': ("CHAPTER XI", "OF THE RELIGION OF THE"),
    'nm-disc-1-12': ("CHAPTER XII", "THAT IT IS OF MUCH"),
    'nm-disc-1-13': ("CHAPTER XIII", "OF THE USE THE ROMANS"),
    'nm-disc-1-14': ("CHAPTER XIV", "THAT THE ROMANS INTERPRETED THE"),
    'nm-disc-1-15': ("CHAPTER XV", "HOW THE SAMNITES, AS A"),
    'nm-disc-1-16': ("CHAPTER XVI", "THAT A PEOPLE ACCUSTOMED TO"),
    'nm-disc-1-17': ("CHAPTER XVII", "THAT A CORRUPT PEOPLE OBTAINING"),
    'nm-disc-1-18': ("CHAPTER XVIII", "HOW A FREE GOVERNMENT EXISTING"),
    'nm-disc-1-19': ("CHAPTER XIX", "AFTER A STRONG PRINCE A"),
    'nm-disc-1-20': ("CHAPTER XX", "THAT THE CONSECUTIVE REIGNS OF"),
    'nm-disc-1-21': ("CHAPTER XXI", "THAT IT IS A GREAT"),
    'nm-disc-1-22': ("CHAPTER XXII", "WHAT IS TO BE NOTED"),
    'nm-disc-1-23': ("CHAPTER XXIII", "THAT WE SHOULD NEVER HAZARD"),
    'nm-disc-1-24': ("CHAPTER XXIV", "THAT WELL-ORDERED STATES ALWAYS PROVIDE"),
    'nm-disc-1-25': ("CHAPTER XXV", "THAT HE WHO WOULD REFORM"),
    'nm-disc-1-26': ("CHAPTER XXVI", "A NEW PRINCE IN A"),
    'nm-disc-1-27': ("CHAPTER XXVII", "THAT MEN SELDOM KNOW HOW"),
    'nm-disc-1-28': ("CHAPTER XXVIII", "WHENCE IT CAME THAT THE"),
    'nm-disc-1-29': ("CHAPTER XXIX", "WHETHER A PEOPLE OR A"),
    'nm-disc-1-30': ("CHAPTER XXX", "HOW PRINCES AND COMMONWEALTHS MAY"),
    'nm-disc-1-31': ("CHAPTER XXXI", "THAT THE ROMAN CAPTAINS WERE"),
    'nm-disc-1-32': ("CHAPTER XXXII", "THAT A PRINCE OR COMMONWEALTH"),
    'nm-disc-1-33': ("CHAPTER XXXIII", "WHEN A MISCHIEF HAS GROWN"),
    'nm-disc-1-34': ("CHAPTER XXXIV", "THAT THE AUTHORITY OF THE"),
    'nm-disc-1-35': ("CHAPTER XXXV", "WHY THE CREATION OF THE"),
    'nm-disc-1-36': ("CHAPTER XXXVI", "THAT CITIZENS WHO HAVE HELD"),
    'nm-disc-1-37': ("CHAPTER XXXVII", "OF THE MISCHIEF BRED IN"),
    'nm-disc-1-38': ("CHAPTER XXXVIII", "THAT WEAK REPUBLICS ARE IRRESOLUTE"),
    'nm-disc-1-39': ("CHAPTER XXXIX", "THAT OFTEN THE SAME ACCIDENTS"),
    'nm-disc-1-40': ("CHAPTER XL", "OF THE CREATION OF THE"),
    'nm-disc-1-41': ("CHAPTER XLI", "THAT IT IS UNWISE TO"),
    'nm-disc-1-42': ("CHAPTER XLII", "HOW EASILY MEN BECOME CORRUPTED"),
    'nm-disc-1-43': ("CHAPTER XLIII", "THAT MEN FIGHTING IN THEIR"),
    'nm-disc-1-44': ("CHAPTER XLIV", "THAT THE MULTITUDE IS HELPLESS"),
    'nm-disc-1-45': ("CHAPTER XLV", "THAT IT IS OF EVIL"),
    'nm-disc-1-46': ("CHAPTER XLVI", "THAT MEN CLIMB FROM ONE"),
    'nm-disc-1-47': ("CHAPTER XLVII", "THAT THOUGH MEN DECEIVE THEMSELVES"),
    'nm-disc-1-48': ("CHAPTER XLVIII", "HE WHO WOULD NOT HAVE"),
    'nm-disc-1-49': ("CHAPTER XLIX", "THAT IF CITIES WHICH, LIKE"),
    'nm-disc-1-50': ("CHAPTER L", "THAT NEITHER ANY COUNCIL NOR"),
    'nm-disc-1-51': ("CHAPTER LI", "WHAT A PRINCE OR REPUBLIC"),
    'nm-disc-1-52': ("CHAPTER LII", "THAT TO CHECK THE ARROGANCE"),
    'nm-disc-1-53': ("CHAPTER LIII", "THAT THE PEOPLE, DECEIVED BY"),
    'nm-disc-1-54': ("CHAPTER LIV", "OF THE BOUNDLESS AUTHORITY WHICH"),
    'nm-disc-1-55': ("CHAPTER LV", "THAT GOVERNMENT IS EASILY CARRIED"),
    'nm-disc-1-56': ("CHAPTER LVI", "THAT WHEN GREAT CALAMITIES ARE"),
    'nm-disc-1-57': ("CHAPTER LVII", "THAT THE PEOPLE ARE STRONG"),
    'nm-disc-1-58': ("CHAPTER LVIII", "THAT A PEOPLE IS WISER"),
    'nm-disc-1-59': ("CHAPTER LIX", "TO WHAT LEAGUES OR ALLIANCES"),
    'nm-disc-1-60': ("CHAPTER LX", "THAT THE CONSULSHIP AND ALL"),
    'nm-disc-2-preface': ("BOOK II", "PREFACE"),
    'nm-disc-2-01': ("CHAPTER I", "WHETHER THE EMPIRE ACQUIRED BY"),
    'nm-disc-2-02': ("CHAPTER II", "WITH WHAT NATIONS THE ROMANS"),
    'nm-disc-2-03': ("CHAPTER III", "THAT ROME BECAME GREAT BY"),
    'nm-disc-2-04': ("CHAPTER IV", "THAT COMMONWEALTHS HAVE FOLLOWED THREE"),
    'nm-disc-2-05': ("CHAPTER V", "THAT CHANGES IN SECTS AND"),
    'nm-disc-2-06': ("CHAPTER VI", "OF THE METHODS FOLLOWED BY"),
    'nm-disc-2-07': ("CHAPTER VII", "OF THE QUANTITY OF LAND"),
    'nm-disc-2-08': ("CHAPTER VIII", "WHY CERTAIN NATIONS LEAVE THEIR"),
    'nm-disc-2-09': ("CHAPTER IX", "OF THE CAUSES WHICH COMMONLY"),
    'nm-disc-2-10': ("CHAPTER X", "THAT CONTRARY TO THE VULGAR"),
    'nm-disc-2-11': ("CHAPTER XI", "THAT IT WERE UNWISE TO"),
    'nm-disc-2-12': ("CHAPTER XII", "WHETHER WHEN INVASION IS IMMINENT"),
    'nm-disc-2-13': ("CHAPTER XIII", "THAT MEN RISE FROM HUMBLE"),
    'nm-disc-2-14': ("CHAPTER XIV", "THAT MEN OFTEN ERR IN"),
    'nm-disc-2-15': ("CHAPTER XV", "THAT WEAK STATES ARE ALWAYS"),
    'nm-disc-2-16': ("CHAPTER XVI", "THAT THE SOLDIERS OF OUR"),
    'nm-disc-2-17': ("CHAPTER XVII", "WHAT IMPORTANCE THE ARMIES OF"),
    'nm-disc-2-18': ("CHAPTER XVIII", "THAT THE AUTHORITY OF THE"),
    'nm-disc-2-19': ("CHAPTER XIX", "THAT ACQUISITIONS MADE BY ILL-GOVERNED"),
    'nm-disc-2-20': ("CHAPTER XX", "OF THE DANGERS INCURRED BY"),
    'nm-disc-2-21': ("CHAPTER XXI", "THAT CAPUA WAS THE FIRST"),
    'nm-disc-2-22': ("CHAPTER XXII", "THAT IN MATTERS OF MOMENT"),
    'nm-disc-2-23': ("CHAPTER XXIII", "THAT IN CHASTISING THEIR SUBJECTS"),
    'nm-disc-2-24': ("CHAPTER XXIV", "THAT, COMMONLY, FORTRESSES DO MUCH"),
    'nm-disc-2-25': ("CHAPTER XXV", "THAT HE WHO ATTACKS A"),
    'nm-disc-2-26': ("CHAPTER XXVI", "THAT TAUNTS AND ABUSE BREED"),
    'nm-disc-2-27': ("CHAPTER XXVII", "THAT PRUDENT PRINCES AND REPUBLICS"),
    'nm-disc-2-28': ("CHAPTER XXVIII", "THAT TO NEGLECT THE REDRESS"),
    'nm-disc-2-29': ("CHAPTER XXIX", "THAT FORTUNE OBSCURES THE MINDS"),
    'nm-disc-2-30': ("CHAPTER XXX", "THAT REALLY POWERFUL PRINCES AND,"),
    'nm-disc-2-31': ("CHAPTER XXXI", "OF THE DANGER OF TRUSTING"),
    'nm-disc-2-32': ("CHAPTER XXXII", "IN HOW MANY WAYS THE"),
    'nm-disc-2-33': ("CHAPTER XXXIII", "THAT THE ROMANS INTRUSTED THE"),
    'nm-disc-3-01': ("BOOK III", "CHAPTER I", "FOR A SECT OR COMMONWEALTH"),
    'nm-disc-3-02': ("CHAPTER II", "THAT ON OCCASION IT IS"),
    'nm-disc-3-03': ("CHAPTER III", "THAT TO PRESERVE A NEWLY"),
    'nm-disc-3-04': ("CHAPTER IV", "THAT AN USURPER IS NEVER"),
    'nm-disc-3-05': ("CHAPTER V", "HOW AN HEREDITARY KING MAY"),
    'nm-disc-3-06': ("CHAPTER VI", "OF CONSPIRACIES"),
    'nm-disc-3-07': ("CHAPTER VII", "WHY IT IS THAT CHANGES"),
    'nm-disc-3-08': ("CHAPTER VIII", "THAT HE WHO WOULD EFFECT"),
    'nm-disc-3-09': ("CHAPTER IX", "THAT TO ENJOY CONSTANT GOOD"),
    'nm-disc-3-10': ("CHAPTER X", "THAT A CAPTAIN CANNOT ESCAPE"),
    'nm-disc-3-11': ("CHAPTER XI", "THAT ONE WHO HAS TO"),
    'nm-disc-3-12': ("CHAPTER XII", "A PRUDENT CAPTAIN WILL DO"),
    'nm-disc-3-13': ("CHAPTER XIII", "WHETHER WE MAY TRUST MORE"),
    'nm-disc-3-14': ("CHAPTER XIV", "OF THE EFFECT PRODUCED IN"),
    'nm-disc-3-15': ("CHAPTER XV", "THAT ONE AND NOT MANY"),
    'nm-disc-3-16': ("CHAPTER XVI", "THAT IN TIMES OF DIFFICULTY"),
    'nm-disc-3-17': ("CHAPTER XVII", "THAT WE ARE NOT TO"),
    'nm-disc-3-18': ("CHAPTER XVIII", "THAT IT IS THE HIGHEST"),
    'nm-disc-3-19': ("CHAPTER XIX", "WHETHER INDULGENCE OR SEVERITY BE"),
    'nm-disc-3-20': ("CHAPTER XX", "HOW ONE HUMANE ACT AVAILED"),
    'nm-disc-3-21': ("CHAPTER XXI", "HOW IT HAPPENED THAT HANNIBAL"),
    'nm-disc-3-22': ("CHAPTER XXII", "THAT THE SEVERITY OF MANLIUS"),
    'nm-disc-3-23': ("CHAPTER XXIII", "WHY CAMILLUS WAS BANISHED FROM"),
    'nm-disc-3-24': ("CHAPTER XXIV", "THAT PROLONGED COMMANDS BROUGHT ROME"),
    'nm-disc-3-25': ("CHAPTER XXV", "OF THE POVERTY OF CINCINNATUS"),
    'nm-disc-3-26': ("CHAPTER XXVI", "HOW WOMEN ARE A CAUSE"),
    'nm-disc-3-27': ("CHAPTER XXVII", "HOW A DIVIDED CITY MAY"),
    'nm-disc-3-28': ("CHAPTER XXVIII", "THAT A REPUBLIC MUST KEEP"),
    'nm-disc-3-29': ("CHAPTER XXIX", "THAT THE FAULTS OF A"),
    'nm-disc-3-30': ("CHAPTER XXX", "THAT A CITIZEN WHO SEEKS"),
    'nm-disc-3-31': ("CHAPTER XXXI", "THAT STRONG REPUBLICS AND VALIANT"),
    'nm-disc-3-32': ("CHAPTER XXXII", "OF THE METHODS WHICH SOME"),
    'nm-disc-3-33': ("CHAPTER XXXIII", "THAT TO INSURE VICTORY IN"),
    'nm-disc-3-34': ("CHAPTER XXXIV", "BY WHAT REPORTS, RUMOURS, OR"),
    'nm-disc-3-35': ("CHAPTER XXXV", "OF THE DANGER INCURRED IN"),
    'nm-disc-3-36': ("CHAPTER XXXVI", "WHY IT HAS BEEN AND"),
    'nm-disc-3-37': ("CHAPTER XXXVII", "WHETHER A GENERAL ENGAGEMENT SHOULD"),
    'nm-disc-3-38': ("CHAPTER XXXVIII", "OF THE QUALITIES OF A"),
    'nm-disc-3-39': ("CHAPTER XXXIX", "THAT A CAPTAIN SHOULD HAVE"),
    'nm-disc-3-40': ("CHAPTER XL", "THAT FRAUD IS FAIR IN"),
    'nm-disc-3-41': ("CHAPTER XLI", "THAT OUR COUNTRY IS TO"),
    'nm-disc-3-42': ("CHAPTER XLII", "THAT PROMISES MADE ON COMPULSION"),
    'nm-disc-3-43': ("CHAPTER XLIII", "THAT MEN BORN IN THE"),
    'nm-disc-3-44': ("CHAPTER XLIV", "THAT WHERE ORDINARY METHODS FAIL,"),
    'nm-disc-3-45': ("CHAPTER XLV", "WHETHER IN BATTLE IT IS"),
    'nm-disc-3-46': ("CHAPTER XLVI", "HOW THE CHARACTERISTICS OF FAMILIES"),
    'nm-disc-3-47': ("CHAPTER XLVII", "THAT LOVE OF HIS COUNTRY"),
    'nm-disc-3-48': ("CHAPTER XLVIII", "THAT ON FINDING AN ENEMY"),
    'nm-disc-3-49': ("CHAPTER XLIX", "THAT A COMMONWEALTH TO PRESERVE"),
    'nm-hist-1-01': ("BOOK I", "CHAPTER I"),
    'nm-hist-1-02': ("CHAPTER II",),
    'nm-hist-1-03': ("CHAPTER III",),
    'nm-hist-1-04': ("CHAPTER IV",),
    'nm-hist-1-05': ("CHAPTER V",),
    'nm-hist-1-06': ("CHAPTER VI",),
    'nm-hist-1-07': ("CHAPTER VII",),
    'nm-hist-2-01': ("BOOK II", "CHAPTER I"),
    'nm-hist-2-02': ("CHAPTER II",),
    'nm-hist-2-03': ("CHAPTER III",),
    'nm-hist-2-04': ("CHAPTER IV",),
    'nm-hist-2-05': ("CHAPTER V",),
    'nm-hist-2-06': ("CHAPTER VI",),
    'nm-hist-2-07': ("CHAPTER VII",),
    'nm-hist-2-08': ("CHAPTER VIII",),
    'nm-hist-2-09': ("CHAPTER IX",),
    'nm-hist-3-01': ("BOOK III", "CHAPTER I"),
    'nm-hist-3-02': ("CHAPTER II",),
    'nm-hist-3-03': ("CHAPTER III",),
    'nm-hist-3-04': ("CHAPTER IV",),
    'nm-hist-3-05': ("CHAPTER V",),
    'nm-hist-3-06': ("CHAPTER VI",),
    'nm-hist-3-07': ("CHAPTER VII",),
    'nm-hist-4-01': ("BOOK IV", "CHAPTER I"),
    'nm-hist-4-02': ("CHAPTER II",),
    'nm-hist-4-03': ("CHAPTER III",),
    'nm-hist-4-04': ("CHAPTER IV",),
    'nm-hist-4-05': ("CHAPTER V",),
    'nm-hist-4-06': ("CHAPTER VI",),
    'nm-hist-4-07': ("CHAPTER VII",),
    'nm-hist-5-01': ("BOOK V", "CHAPTER I"),
    'nm-hist-5-02': ("CHAPTER II",),
    'nm-hist-5-03': ("CHAPTER III",),
    'nm-hist-5-04': ("CHAPTER IV",),
    'nm-hist-5-05': ("CHAPTER V",),
    'nm-hist-5-06': ("CHAPTER VI",),
    'nm-hist-5-07': ("CHAPTER VII",),
    'nm-hist-6-01': ("BOOK VI", "CHAPTER I"),
    'nm-hist-6-02': ("CHAPTER II",),
    'nm-hist-6-03': ("CHAPTER III",),
    'nm-hist-6-04': ("CHAPTER IV",),
    'nm-hist-6-05': ("CHAPTER V",),
    'nm-hist-6-06': ("CHAPTER VI",),
    'nm-hist-6-07': ("CHAPTER VII",),
    'nm-hist-7-01': ("BOOK VII", "CHAPTER I"),
    'nm-hist-7-02': ("CHAPTER II",),
    'nm-hist-7-03': ("CHAPTER III",),
    'nm-hist-7-04': ("CHAPTER IV",),
    'nm-hist-7-05': ("CHAPTER V",),
    'nm-hist-7-06': ("CHAPTER VI",),
    'nm-hist-8-01': ("BOOK VIII", "CHAPTER I"),
    'nm-hist-8-02': ("CHAPTER II",),
    'nm-hist-8-03': ("CHAPTER III",),
    'nm-hist-8-04': ("CHAPTER IV",),
    'nm-hist-8-05': ("CHAPTER V",),
    'nm-hist-8-06': ("CHAPTER VI",),
    'nm-hist-8-07': ("CHAPTER VII",),
    'nm-aow-proheme': ("PROHEME",),
    'nm-aow-1': (("FIRST BOOKE", "BOOK I"),),
    'nm-aow-2': (("SECOND BOOKE", "BOOK II"),),
    'nm-aow-3': (("THIRDE BOOKE", "BOOK III"),),
    'nm-aow-4': (("FOWERTH BOOKE", "BOOK IV"),),
    'nm-aow-5': (("FIVETH BOOKE", "BOOK V"),),
    'nm-aow-6': (("SIXTHE BOOKE", "BOOK VI"),),
    'nm-aow-7': (("SEVENTH BOOKE", "BOOK VII"),),
    'nm-aow-readers': ("TO THE READERS",),
}
# Shapes of the marks the recipe strips; no kept paragraph may match any of them.
NOT_HIS = {
    'note marker': re.compile(r'\[(?:\d+|\*)\]'),
    'sidenote': re.compile(r'Sidenote'),
    'folio reference': re.compile(r'\b[Ff]ol\.\s*\d'),
    'chapter heading': re.compile(r'(?i)^chapter [IVXL]+\b'),
    'book heading': re.compile(r'^(?:BOOK [IVX]+\b|THE [A-Z]+ BOOKE\b)'),
    'chapter summary': re.compile(r'(?:[^-]+--){5}'),
    'figure line': re.compile(r"(?m)^[.,'cvCurmkdbHGtsl()A ]{8,}$"),
    'key to the symbols': re.compile(r'\} \{|Signifieth'),
    'paragraph number': re.compile(r'^\d\. [A-Z]'),
    'producer or translator credit': re.compile(r'Project Gutenberg|Translated by|E-text|Whitehorne|Marriott|Thomson|'
                                                r'\b(?:Dacres?|Pitt|Cust|CUST|Rennert|Villari|VILLARI|Burd|Whibley|WHIBLEY|'
                                                r'Lenox|Italian Proverb)\b'),
    'separator': re.compile(r'\*\s*\*\s*\*'),
    'end mark': re.compile(r'\bTHE END\b'),
}
# A run of two or more words in capitals (numerals count as words; at least one letter), anywhere in a paragraph: a
# heading, label or dates line run into the text. The runs his text prints, unit by unit, exactly: the History's
# emphasis, and two speeches of The Art of War whose first word is printed in capitals.
CAPITAL_RUN = re.compile(r"(?<![\w’'])[A-Z0-9][A-Z0-9’'\-]*[A-Z0-9](?:[ ,;:.]+[A-Z0-9][A-Z0-9’'\-]*[A-Z0-9])+(?![\w’'])")
CAPITAL_RUNS = {
    'nm-hist-1-03': ['THAT THE POPE, BEING VICAR OF GOD, COULD NOT BE JUDGED BY MEN'],
    'nm-hist-1-04': ['THE PATRIMONY OF THE CHURCH'],
    'nm-hist-2-08': ['FOR LIFE'],
    'nm-hist-4-03': ['TO RATE'],
    'nm-hist-4-07': ['FATHER OF HIS COUNTRY'],
    'nm-hist-7-01': ['FATHER OF HIS COUNTRY'],
    'nm-aow-4': ['ZANOBI. YOU', 'FABRICIO. TO'],
}
SPEAKER = re.compile(r'([A-Z]{4,})\. ')
# Heading words in the text (verifier round 3; owner, P9-F21_05): every printed heading phrase of three or more words,
# from HEADING_WORDS, of every unit of the same work, counted in every paragraph of every unit of that work. The hits his
# own text carries, by (the unit whose text holds it, the phrase): count. Any other hit, and any paragraph opening with
# its own unit's heading words, is a heading run into the text. A work is named by its units' id prefix.
WORK_PREFIXES = ('nm-prince-', 'nm-valentino', 'nm-castruccio', 'nm-disc-', 'nm-hist-', 'nm-aow-')
HEADING_IN_TEXT = {
    ('nm-castruccio', 'CASTRUCCIO CASTRACANI OF LUCCA'): 1,
    ('nm-disc-1-06', 'THAT THE AUTHORITY OF THE'): 1,  # the titles of I.34 and II.18 open so
    ('nm-disc-2-05', 'OF THE METHODS FOLLOWED BY'): 1,  # II.6's title
    ('nm-disc-2-06', 'OF THE METHODS FOLLOWED BY'): 1,
    ('nm-disc-2-08', 'OF THE METHODS FOLLOWED BY'): 1,
    ('nm-disc-2-21', 'THAT CAPUA WAS THE FIRST'): 1,
    ('nm-disc-2-28', 'WHENCE IT CAME THAT THE'): 1,  # I.28's title
    ('nm-disc-2-31', 'IN HOW MANY WAYS THE'): 1,  # II.32's title
}
# The sentences longer than max_words with no semicolon, cut at their colons: unit id -> [their first eight words].
LONG_SENTENCES = {'nm-aow-3': ['Wherefore, I minding to ordain a field like',
                              'The artillerie of the armie, suffiseth ten Cannons,',
                              'You doubt moste prudently, and I will devise'],
                  'nm-aow-5': ['If he come on three or on fower'],
                  'nm-aow-6': ['The Romaines punished with death him that lacked']}
# A sentence boundary, as the kit's splitter finds one (a capital after terminal punctuation and white space).
SENTENCE = re.compile(r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''')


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


def long_sentences(text, maximum, abbreviations):
    """[(a, b)]: every sentence of text longer than `maximum` words with no semicolon, found paragraph by paragraph
    at the kit's sentence boundaries (a boundary after a listed abbreviation or initials is no boundary)."""
    out, p = [], 0
    for para in text.split('\n\n'):
        cuts = [0] + [m.end() for m in SENTENCE.finditer(para)
                      if not (lambda c: c is not None and (c in abbreviations or re.fullmatch(r'(?:[A-Z]\.)+', c + '.')))(
                          abbreviation_candidate(para[:m.start()].split()[-1]))] + [len(para)]
        for a, b in zip(cuts, cuts[1:]):
            sentence = para[a:b].strip()
            if words(sentence) > maximum and ';' not in sentence:
                x = p + a + (len(para[a:b]) - len(para[a:b].lstrip()))
                out.append((x, x + len(sentence)))
        p += len(para) + 2
    return out


def colon_split(sentence, maximum):
    """The kit's midpoint rule at the colons of one sentence: pieces of at most `maximum` words, each but the last
    ending in a colon. Raises if a piece over `maximum` has no colon followed by white space."""
    if words(sentence) <= maximum:
        return [sentence]
    boundaries = [m.end() for m in re.finditer(r':(?=\s)', sentence)]
    require(bool(boundaries), f'A sentence exceeds max_words with no semicolon or colon: {sentence[:40]!r}')
    midpoint = words(sentence) / 2
    cut = min(boundaries, key=lambda pos: (abs(words(sentence[:pos]) - midpoint), pos))
    return colon_split(sentence[:cut].strip(), maximum) + colon_split(sentence[cut:].strip(), maximum)


def split_unit(uid, text, maximum, abbreviations, protected):
    """The kit's split_section over the unit, except that each pinned over-long sentence is cut at its colons; the
    text before, between and after such sentences goes to split_section as it stands."""
    spans = long_sentences(text, maximum, abbreviations)
    found = [' '.join(text[a:b].split()[:8]) for a, b in spans]
    if LONG_SENTENCES is not None:
        require(found == LONG_SENTENCES.get(uid, []), f'{uid}: over-long sentences {found} differ from LONG_SENTENCES')
    pieces, cursor = [], 0
    for a, b in spans:
        before = text[cursor:a].strip()
        if before:
            pieces += split_section(before, maximum, abbreviations, initials=True, protected=protected)
        pieces += colon_split(text[a:b], maximum)
        cursor = b
    rest = text[cursor:].strip()
    if rest:
        pieces += split_section(rest, maximum, abbreviations, initials=True, protected=protected)
    return pieces, spans


def _text_form(s):
    """Upper case, underscores and punctuation to spaces (apostrophes kept), white space single."""
    return ' '.join(re.sub(r"[^\w’' ]", ' ', s.replace('_', ' ')).upper().split())


def _heading_form(s):
    return ' '.join(re.sub(r'\[\d+\]', '', s.replace('_', ' ')).upper().split())


def third_statement_check(uid, text, record):
    """The literals above, which the build never reads: paragraphs, short paragraphs, speakers, shapes, heading words."""
    paras = text.split('\n\n')
    for p in paras:
        for kind, shape in NOT_HIS.items():
            require(shape.search(p) is None, f'{uid}: a kept paragraph has the shape of a {kind}: {p[:80]!r}')
        letters = sum(c.isalpha() for c in p)
        require(letters < 3 or any(c.islower() for c in p), f'{uid}: a paragraph in capitals, as a heading: {p[:80]!r}')
    runs = [m.group() for m in CAPITAL_RUN.finditer(text) if any(c.isalpha() for c in m.group())]
    require(runs == CAPITAL_RUNS.get(uid, []), f'{uid}: words in capitals {runs[:3]!r} differ from the third statement')
    short = [p for p in paras if len(p.split()) <= SHORT_WORDS]
    require(short == SHORT_PARAGRAPHS.get(uid, []), f'{uid}: short paragraphs {short[:3]!r} differ from the third '
                                                    f'statement {SHORT_PARAGRAPHS.get(uid, [])[:3]!r}')
    if uid in SPEAKERS:
        found = dict(sorted(Counter(SPEAKER.match(p)[1] for p in paras if SPEAKER.match(p)).items()))
        require(found == SPEAKERS[uid], f'{uid}: speakers {found} differ from the third statement {SPEAKERS[uid]}')
    require(len(paras) == PARAGRAPHS[uid], f'{uid}: {len(paras)} paragraphs, not the {PARAGRAPHS[uid]} the third '
                                           f'statement pins')
    require(record['paragraphs'] == PARAGRAPHS[uid], f'{uid}: the strip report counts {record["paragraphs"]} paragraphs')
    work = next(w for w in WORK_PREFIXES if uid.startswith(w))
    phrases = sorted({_text_form(p[0] if isinstance(p, tuple) else p) for u in UNITS if u.startswith(work)
                      for p in HEADING_WORDS[u]} - {''})
    found = Counter()
    for p in paras:
        form = _text_form(p)
        for phrase in HEADING_WORDS[uid]:
            printed = _text_form(phrase[0] if isinstance(phrase, tuple) else phrase)
            require(not form.startswith(printed), f'{uid}: a paragraph opens with its heading words {printed!r}: {p[:80]!r}')
        for printed in phrases:
            if len(printed.split()) >= 3:
                found[(uid, printed)] += len(re.findall(r'(?<!\w)' + re.escape(printed) + r'(?!\w)', form))
    want = Counter({k: v for k, v in HEADING_IN_TEXT.items() if k[0] == uid})
    require(+found == want, f'{uid}: heading words inside its text {dict(+found)} differ from the third statement {dict(want)}')
    for phrase in HEADING_WORDS[uid]:
        printed, titled = phrase if isinstance(phrase, tuple) else (phrase, phrase)
        for where, s, want in (('title', record['title'], titled), ('locator', record['locator'], titled),
                               ('printed headings', ' '.join(record['headings']), printed)):
            pat = re.compile(r'(?<!\w)' + re.escape(want) + r'(?!\w)')
            require(pat.search(_heading_form(s)), f'{uid}: heading words: {want!r} not in its {where}: {s!r}')


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'niccolo_machiavelli', 'Manifest figure mismatch')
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
    protected = Protected()

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations = {}, {}, []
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
            require(dating['date_label'] == UNITS[uid], f'{uid}: the Manifest\'s date_label differs from this file')
            require(u['locator'] == (f'{u["work"]} ({UNITS[uid]})' if label == u['work'] else
                                     f'{u["work"]} ({UNITS[uid]}), {label[len(u["work"]) + 2:]}'),
                    f'{uid}: locator is not the work, its year and the division')
            locator, work = u['locator'], u['work']
            pieces, long_spans = split_unit(uid, text, maximum, abbreviations, protected)
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            third_statement_check(uid, text, u)
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            if len(pieces) > 1:
                split_units.append(dict(unit_id=uid, parts=len(pieces)))
            offset = 0
            for i, piece in enumerate(pieces):
                cid = f'{uid}-{i + 1:03d}'
                require(text.startswith(piece, offset), f'{cid}: source offset mismatch')
                offset += len(piece)
                inside_long = any(a < offset < b for a, b in long_spans)
                if i + 1 < len(pieces):
                    gap = re.match(r'\s+', text[offset:])
                    require(gap is not None, f'{cid}: missing split whitespace')
                    gap = gap[0]
                    if '\n\n' not in gap:
                        require(piece[-1] in '.!?;' or (piece[-1] == ':' and inside_long), f'{cid}: invalid split')
                        require(piece[-1] != ':' or inside_long, f'{cid}: a colon cut outside a pinned long sentence')
                        kind = {';': 'semicolon', ':': 'colon'}.get(piece[-1], 'sentence')
                        cuts.append(dict(chunk_id=cid, unit_id=uid, kind=kind,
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
                                   genre=manifest['genre'], translator=translator, source=n,
                                   source_sha256=prov['sha256']))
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
                  per_unit=dict(Counter(c['book'] for c in chunks)), protected={}, title_check_passed=True,
                  third_statement_passed=True, nonparagraph_splits=cuts,
                  split_counts={'sentence': kinds['sentence'], 'semicolon': kinds['semicolon'], 'colon': kinds['colon']},
                  long_sentences_cut_at_colons={k: v for k, v in LONG_SENTENCES.items()} if LONG_SENTENCES else {},
                  end_check_passed=True, paragraph_end_abbreviations=paragraph_end_abbreviations,
                  heading_only_chunks=heading_only,
                  largest_chunks=[dict(chunk_id=c['chunk_id'], locator=c['locator'], word_count=c['word_count'])
                                  for c in sorted(chunks, key=lambda c: (-c['word_count'], c['chunk_id']))[:10]])
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; units {len(seen)}; words min/median/p90/max: '
          f'{stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per work: { {w: (v["units"], v["chunk_count"], v["words"]) for w, v in per_work.items()} }')
    print(f'Nonparagraph splits: {report["split_counts"]}; paragraph ends on an abbreviation: '
          f'{len(paragraph_end_abbreviations)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
