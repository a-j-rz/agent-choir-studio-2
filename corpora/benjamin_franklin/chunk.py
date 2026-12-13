"""Chunk the verified clean Franklin texts. Run from the repository root, after acquire.py:

    python corpora/benjamin_franklin/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes data/chunks.jsonl and
data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter: no split point lies in a run-in title line (Rule 3: a title
stays the first line of its section). The kit's title_check then verifies every unit independently. Locators are
the unit's; none is finer.

What is protected comes to this file from the strip report, which render_unit writes. So it is checked against a
second statement that never passes through that report: the recipe's pinned TITLES, found in each unit's clean text
by this file's own code (pinned_protection). And both are checked against a third statement (O68), written here as
literals from the verified build, which neither acquire.py nor the strip report supplies: per-unit counts of run-in
titles and each title's words, a title-shape test of this file's own over every paragraph with its own allowance list, and the printed
heading's words for every unit title.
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

BASE = Path('corpora/benjamin_franklin')
# (Gutenberg number, clean file), in Manifest order.
SOURCES = ((148, 'autobiography'), (48136, 'works_vol1'), (48137, 'works_vol2'), (48138, 'works_vol3'))
# Independent of configuration: Kant's list (Smith's, with his audited hazards), and the hazards audited in
# Franklin's kept text (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Esq', 'Wm', 'M', 'c', 'Vol', 'II', 'III', 'IV', 'Geo', 'No', 'd', 's', 'l', 'Ib', 'ib',
    'Gov', 'Mons', 'Philad', 'Jun', 'Bart', 'Fig', 'fig', 'Benj', 'Ans', 'Jan', 'Feb', 'Aug', 'Sept', 'Oct', 'Nov',
    'Dec'))

# Unit id: date (None: PENDING), in clean-file order. A third statement, apart from acquire.py and the Manifest:
# the strip report and the chronology are both checked against it.
UNITS = {
    'bf-auto-1': '1771',
    'bf-auto-2': '1784',
    'bf-auto-3': '1788',
    'bf-auto-4': None,
    'bf-elec-01': '1747',
    'bf-elec-02': '1747',
    'bf-elec-03': '1747',
    'bf-elec-04': '1748',
    'bf-elec-05': None,
    'bf-elec-06': '1750',
    'bf-elec-07': None,
    'bf-elec-08': None,
    'bf-elec-09': '1750',
    'bf-elec-10': '1751',
    'bf-elec-11': None,
    'bf-elec-12': '1752',
    'bf-elec-13': '1752',
    'bf-elec-14': '1752',
    'bf-elec-15': '1752',
    'bf-elec-16': '1753',
    'bf-elec-17': '1754',
    'bf-elec-18': '1755',
    'bf-elec-19': '1755',
    'bf-elec-20': '1755',
    'bf-elec-21': '1753',
    'bf-elec-22': '1752',
    'bf-elec-23': None,
    'bf-elec-24': '1762',
    'bf-elec-25': None,
    'bf-elec-26': '1759',
    'bf-elec-27': None,
    'bf-elec-28': '1767',
    'bf-elec-29': None,
    'bf-elec-30': '1772',
    'bf-elec-31': '1787',
    'bf-elec-32': '1757',
    'bf-elec-33': '1762',
    'bf-elec-34': '1762',
    'bf-phil-01': None,
    'bf-phil-02': '1753',
    'bf-phil-03': None,
    'bf-phil-04': None,
    'bf-phil-05': '1755',
    'bf-phil-06': '1760',
    'bf-phil-07': '1784',
    'bf-phil-08': None,
    'bf-phil-09': '1757',
    'bf-phil-10': '1758',
    'bf-phil-11': '1760',
    'bf-phil-12': '1760',
    'bf-phil-13': '1760',
    'bf-phil-14': '1761',
    'bf-phil-15': '1761',
    'bf-phil-16': '1761',
    'bf-phil-17': '1748',
    'bf-phil-18': '1758',
    'bf-phil-19': '1782',
    'bf-phil-20': None,
    'bf-phil-21': None,
    'bf-phil-22': None,
    'bf-phil-23': '1774',
    'bf-phil-24': None,
    'bf-phil-25': '1780',
    'bf-phil-26': '1762',
    'bf-phil-27': '1773',
    'bf-phil-28': '1768',
    'bf-phil-29': '1785',
    'bf-phil-30': None,
    'bf-phil-31': None,
    'bf-phil-32': '1752',
    'bf-phil-33': '1786',
    'bf-phil-34': None,
    'bf-phil-35': '1785',
    'bf-phil-36': '1785',
    'bf-phil-37': None,
    'bf-phil-38': '1770',
    'bf-phil-39': '1770',
    'bf-phil-40': None,
    'bf-phil-41': None,
    'bf-phil-42': '1762',
    'bf-phil-43': '1762',
    'bf-phil-44': '1765',
    'bf-phil-45': None,
    'bf-phil-46': '1789',
    'bf-phil-47': None,
    'bf-phil-48': '1768',
    'bf-phil-49': None,
    'bf-phil-50': '1760',
    'bf-pol-01': '1751',
    'bf-pol-02': None,
    'bf-pol-03': '1769',
    'bf-pol-04': None,
    'bf-pol-05': '1784',
    'bf-pol-06': None,
    'bf-pol-07': None,
    'bf-pol-08': None,
    'bf-pol-09': '1785',
    'bf-pol-10': None,
    'bf-pol-11': None,
    'bf-pol-12': '1790',
    'bf-pol-13': None,
    'bf-am1-01': None,
    'bf-am1-02': None,
    'bf-am1-03': None,
    'bf-am1-04': '1754',
    'bf-am1-11': None,
    'bf-am1-05': None,
    'bf-am1-06': None,
    'bf-am1-07': '1764',
    'bf-am1-08': None,
    'bf-am1-09': '1764',
    'bf-am1-10': None,
    'bf-am2-01': None,
    'bf-am2-02': '1766',
    'bf-am2-03': None,
    'bf-am2-04': '1768',
    'bf-am2-05': '1769',
    'bf-am2-06': None,
    'bf-am2-07': '1773',
    'bf-am2-08': None,
    'bf-am2-09': '1773',
    'bf-am2-10': '1773',
    'bf-am2-11': None,
    'bf-am2-12': '1775',
    'bf-am2-13': '1775',
    'bf-am2-14': '1775',
    'bf-am2-15': '1775',
    'bf-am2-16': '1775',
    'bf-am2-17': '1775',
    'bf-am2-18': '1776',
    'bf-am2-19': None,
    'bf-amd-01': None,
    'bf-amd-02': None,
    'bf-amd-03': None,
    'bf-amd-04': '1783',
    'bf-amd-05': None,
    'bf-amd-06': None,
    'bf-mor-01': '1729',
    'bf-mor-02': '1729',
    'bf-mor-03': '1729',
    'bf-mor-04': '1729',
    'bf-mor-05': '1729',
    'bf-mor-06': None,
    'bf-mor-07': '1729',
    'bf-mor-08': '1758',
    'bf-mor-09': '1748',
    'bf-mor-10': '1736',
    'bf-mor-11': None,
    'bf-mor-12': '1784',
    'bf-mor-13': None,
    'bf-mor-14': '1768',
    'bf-mor-15': '1784',
    'bf-mor-16': '1779',
    'bf-mor-17': None,
    'bf-mor-18': None,
    'bf-mor-19': None,
    'bf-mor-20': None,
    'bf-mor-21': '1756',
    'bf-mor-22': None,
    'bf-app-01': '1725',
    'bf-app-02': None,
    'bf-app-03': '1779',
    'bf-app-04': '1789',
    'bf-app-06': '1747',
    'bf-app-07': '1784',
    'bf-app-08': '1785',
    'bf-app-09': '1785',
    'bf-app-10': '1787',
}
TOTAL_UNITS = 168
# ───── The third statement (O68): literals, written from the verified build ─────
# Neither acquire.py nor the strip report is read for these. Unit id: the number of run-in title lines.
PROTECTED_COUNTS = {
    'bf-auto-1': 0,
    'bf-auto-2': 0,
    'bf-auto-3': 0,
    'bf-auto-4': 0,
    'bf-elec-01': 0,
    'bf-elec-02': 0,
    'bf-elec-03': 11,
    'bf-elec-04': 0,
    'bf-elec-05': 0,
    'bf-elec-06': 0,
    'bf-elec-07': 0,
    'bf-elec-08': 0,
    'bf-elec-09': 0,
    'bf-elec-10': 0,
    'bf-elec-11': 1,
    'bf-elec-12': 0,
    'bf-elec-13': 0,
    'bf-elec-14': 0,
    'bf-elec-15': 0,
    'bf-elec-16': 0,
    'bf-elec-17': 0,
    'bf-elec-18': 5,
    'bf-elec-19': 0,
    'bf-elec-20': 0,
    'bf-elec-21': 0,
    'bf-elec-22': 0,
    'bf-elec-23': 0,
    'bf-elec-24': 0,
    'bf-elec-25': 0,
    'bf-elec-26': 0,
    'bf-elec-27': 0,
    'bf-elec-28': 0,
    'bf-elec-29': 0,
    'bf-elec-30': 12,
    'bf-elec-31': 0,
    'bf-elec-32': 0,
    'bf-elec-33': 0,
    'bf-elec-34': 0,
    'bf-phil-01': 0,
    'bf-phil-02': 0,
    'bf-phil-03': 0,
    'bf-phil-04': 0,
    'bf-phil-05': 0,
    'bf-phil-06': 0,
    'bf-phil-07': 0,
    'bf-phil-08': 0,
    'bf-phil-09': 0,
    'bf-phil-10': 0,
    'bf-phil-11': 0,
    'bf-phil-12': 0,
    'bf-phil-13': 0,
    'bf-phil-14': 0,
    'bf-phil-15': 0,
    'bf-phil-16': 0,
    'bf-phil-17': 0,
    'bf-phil-18': 0,
    'bf-phil-19': 0,
    'bf-phil-20': 0,
    'bf-phil-21': 0,
    'bf-phil-22': 0,
    'bf-phil-23': 0,
    'bf-phil-24': 0,
    'bf-phil-25': 0,
    'bf-phil-26': 0,
    'bf-phil-27': 0,
    'bf-phil-28': 0,
    'bf-phil-29': 0,
    'bf-phil-30': 0,
    'bf-phil-31': 0,
    'bf-phil-32': 0,
    'bf-phil-33': 0,
    'bf-phil-34': 4,
    'bf-phil-35': 0,
    'bf-phil-36': 4,
    'bf-phil-37': 0,
    'bf-phil-38': 0,
    'bf-phil-39': 0,
    'bf-phil-40': 0,
    'bf-phil-41': 0,
    'bf-phil-42': 0,
    'bf-phil-43': 0,
    'bf-phil-44': 0,
    'bf-phil-45': 0,
    'bf-phil-46': 0,
    'bf-phil-47': 1,
    'bf-phil-48': 0,
    'bf-phil-49': 0,
    'bf-phil-50': 0,
    'bf-pol-01': 0,
    'bf-pol-02': 0,
    'bf-pol-03': 0,
    'bf-pol-04': 0,
    'bf-pol-05': 0,
    'bf-pol-06': 0,
    'bf-pol-07': 0,
    'bf-pol-08': 0,
    'bf-pol-09': 0,
    'bf-pol-10': 0,
    'bf-pol-11': 0,
    'bf-pol-12': 0,
    'bf-pol-13': 6,
    'bf-am1-01': 28,
    'bf-am1-02': 0,
    'bf-am1-03': 0,
    'bf-am1-04': 0,
    'bf-am1-11': 0,
    'bf-am1-05': 0,
    'bf-am1-06': 0,
    'bf-am1-07': 0,
    'bf-am1-08': 0,
    'bf-am1-09': 0,
    'bf-am1-10': 0,
    'bf-am2-01': 0,
    'bf-am2-02': 0,
    'bf-am2-03': 0,
    'bf-am2-04': 0,
    'bf-am2-05': 0,
    'bf-am2-06': 0,
    'bf-am2-07': 0,
    'bf-am2-08': 0,
    'bf-am2-09': 0,
    'bf-am2-10': 0,
    'bf-am2-11': 0,
    'bf-am2-12': 0,
    'bf-am2-13': 0,
    'bf-am2-14': 0,
    'bf-am2-15': 0,
    'bf-am2-16': 0,
    'bf-am2-17': 0,
    'bf-am2-18': 0,
    'bf-am2-19': 0,
    'bf-amd-01': 0,
    'bf-amd-02': 0,
    'bf-amd-03': 0,
    'bf-amd-04': 0,
    'bf-amd-05': 0,
    'bf-amd-06': 0,
    'bf-mor-01': 0,
    'bf-mor-02': 0,
    'bf-mor-03': 0,
    'bf-mor-04': 2,
    'bf-mor-05': 0,
    'bf-mor-06': 0,
    'bf-mor-07': 0,
    'bf-mor-08': 0,
    'bf-mor-09': 0,
    'bf-mor-10': 0,
    'bf-mor-11': 0,
    'bf-mor-12': 0,
    'bf-mor-13': 0,
    'bf-mor-14': 0,
    'bf-mor-15': 0,
    'bf-mor-16': 0,
    'bf-mor-17': 0,
    'bf-mor-18': 0,
    'bf-mor-19': 0,
    'bf-mor-20': 0,
    'bf-mor-21': 0,
    'bf-mor-22': 0,
    'bf-app-01': 0,
    'bf-app-02': 0,
    'bf-app-03': 0,
    'bf-app-04': 0,
    'bf-app-06': 0,
    'bf-app-07': 0,
    'bf-app-08': 0,
    'bf-app-09': 0,
    'bf-app-10': 0,
}
# Unit id: its run-in titles, word for word (V3-01: a count alone let a title be swapped for a sentence).
TITLE_WORDS = {
    'bf-phil-47': [
        'REMARKS [_on the Alphabetical Table_.]',
    ],
    'bf-elec-03': [
        '_Experiments confirming the above._',
        'EXPERIMENT I.',
        'EXPERIMENT II.',
        'EXPERIMENT III.',
        'EXPERIMENT IV.',
        'EXPERIMENT V.',
        'EXPERIMENT VI.',
        'EXPERIMENT VII.',
        'EXPERIMENT VIII.',
        'EXPERIMENT IX.',
        'EXPERIMENT X.',
        'EXPERIMENT XI.',
    ],
    'bf-elec-11': [
        'AN EXPERIMENT TOWARDS DISCOVERING MORE OF THE QUALITIES OF THE ELECTRIC FLUID.',
    ],
    'bf-elec-18': [
        'PRINCIPLES.',
        'PREPARATION.',
        'EXPERIMENT I.',
        'EXPERIMENT II.',
        'EXPERIMENT III.',
    ],
    'bf-elec-30': [
        'EXPERIMENT I.',
        'OBSERVATION.',
        'EXPERIMENT II.',
        'OBSERVATION.',
        'EXPERIMENT III.',
        'OBSERVATION.',
        'EXPERIMENT IV.',
        'OBSERVATION.',
        'EXPERIMENT V.',
        'OBSERVATION.',
        'EXPERIMENT VI.',
        'OBSERVATION.',
    ],
    'bf-phil-34': [
        '_The Manner of using this Fire-Place._',
        '_The Advantages of this Fire-Place._',
        '_Objections answered._',
        '_Directions to the Bricklayer._',
    ],
    'bf-phil-36': [
        '_Description of the Parts._',
        '_Dimensions of the Parts._',
        '_To fix this Machine._',
        '_To use it._',
        '_The Advantages of this Stove._',
    ],
    'bf-pol-13': [
        '_Power of this Court._',
        '_Whose Favour, or for whose Emolument this Court is established._',
        '_Practice of this Court._',
        '_Foundation of its Authority._',
        '_By whom this Court is commissioned or constituted._',
        '_Of the natural Support of this Court._',
    ],
    'bf-am1-01': [
        'I. _Reasons and Motives on which the Plan of Union was formed._',
        'II. _Reasons against partial Unions._',
        "III. _Plan of a proposed Union of the several Colonies of Massachusett's Bay, New Hampshire, Connecticut, Rhode Island, New York, New Jersey, Pensylvania, Maryland, Virginia, North Carolina, and South Carolina, for their mutual Defence and Security, and for extending the British Settlements in North America, with the Reasons and Motives for each Article of the Plan [as far as could be remembered.]_",
        'PRESIDENT GENERAL, AND GRAND COUNCIL.',
        'ELECTION OF MEMBERS.',
        'PLACE OF FIRST MEETING.',
        'NEW ELECTION.',
        'PROPORTION OF MEMBERS AFTER THE FIRST THREE YEARS.',
        'MEETINGS OF THE GRAND COUNCIL, AND CALL.',
        'CONTINUANCE.',
        "MEMBERS' ALLOWANCE.",
        'ASSENT OF PRESIDENT GENERAL AND HIS DUTY.',
        'POWER OF PRESIDENT GENERAL AND GRAND COUNCIL. TREATIES OF PEACE AND WAR.',
        'INDIAN TRADE.',
        'INDIAN PURCHASES.',
        'NEW SETTLEMENTS.',
        'LAWS TO GOVERN THEM.',
        'RAISE SOLDIERS AND EQUIP VESSELS, &C.',
        'POWER TO MAKE LAWS, LAY DUTIES, &C.',
        'GENERAL TREASURER AND PARTICULAR TREASURER.',
        'MONEY HOW TO ISSUE.',
        'ACCOUNTS.',
        'QUORUM.',
        'LAWS TO BE TRANSMITTED.',
        'DEATH OF THE PRESIDENT GENERAL.',
        'OFFICERS HOW APPOINTED.',
        'VACANCIES HOW SUPPLIED.',
        'EACH COLONY MAY DEFEND ITSELF ON EMERGENCY, &C.',
    ],
    'bf-mor-04': [
        '_To the Busy-Body._',
        '_Advertisement._',
    ],
}
# Unit id: for each strip site inside the unit, the six kept words before it and the six after it (V4-01, V4-10).
# Written from the verified build; checked against the clean text alone, never against acquire.py's INNER rows.
SITE_WORDS = {
    'bf-auto-2': [
        ('I received from him the following:', 'It is some time since I'),
        ('I received from him the following:', 'It is some time since I'),
        ('that day. Form of the pages.', "I determined to give a week's"),
        ('twenty-four hours of a natural day:', "I enter'd upon the execution of"),
    ],
    'bf-auto-3': [
        ('consisted of twenty parcels, each containing', "These twenty parcels, well pack'd, were"),
    ],
    'bf-auto-4': [
        ('they were never put in execution....', ''),
    ],
    'bf-elec-14': [
        ('I am, Yours, &c. B. FRANKLIN.', ''),
    ],
    'bf-phil-04': [
        ('leave, at present, to refer you.', ''),
    ],
    'bf-phil-08': [
        ('they have continued for some time.', 'The _Auroræ Boreales_, though visible almost'),
    ],
    'bf-phil-19': [
        ('', '_Passy, September 22, 1782._ SIR, I'),
    ],
    'bf-phil-27': [
        ('', '_London Nov. 7, 1773._ DEAR SIR,'),
        ('', '_London Nov. 7, 1773._ DEAR SIR,'),
        ('', '_London Nov. 7, 1773._ DEAR SIR,'),
        ('promised me, which I afterward received.', 'On this occasion, I mentioned to'),
    ],
    'bf-phil-28': [
        ('And the following are the results.', 'I made many other experiments, but'),
    ],
    'bf-phil-30': [
        ('benefit of navigators, by B. FRANKLIN.', 'A stranger may know when he'),
    ],
    'bf-phil-34': [
        ('as warm as you desire it.', ''),
    ],
    'bf-phil-35': [
        ('friend, will be everlasting. B. FRANKLIN.', ''),
        ('What is called the Staffordshire chimney,', 'affords an example of the same'),
    ],
    'bf-phil-36': [
        ('figure 2. _Dimensions of the Parts._', '_To fix this Machine._ Spread mortar'),
    ],
    'bf-phil-47': [
        ('', 'REMARKS [_on the Alphabetical Table_.] In'),
        ('', 'REMARKS [_on the Alphabetical Table_.] In'),
        ('', 'REMARKS [_on the Alphabetical Table_.] In'),
        ('REMARKS [_on the Alphabetical Table_.]', 'In this alphabet _c_ is _omitted_'),
        ('_e_ in the words "deed, keep--."', ''),
    ],
    'bf-pol-02': [
        ('and quantity, somewhat in this manner:', 'All under sixteen are accounted children,'),
    ],
    'bf-am1-01': [
        ('', 'I. _Reasons and Motives on which'),
        ('that as the union of the', 'III. _Plan of a proposed Union'),
        ('following proportion, that is to say,_', 'It was thought, that if the'),
    ],
    'bf-am1-11': [
        ('their room and means of subsistence.', '2. The French will increase much'),
    ],
    'bf-am1-05': [
        ('of a peace; let us consider,', '_Whether we are_ to confine ourselves'),
        ('proceed to open violence and bloodshed.', 'But the remarker thinks _we shall'),
        ('with him widely upon another point.', 'I do not think, that our'),
        ('they now are on this; But,', '_I am far from entertaining on'),
        ('of being _makers_ of those goods.', 'Thus much to the apprehension of'),
        ('supported themselves: which teaches us, that', '_If the visionary danger of independence'),
        ('odious than the giving it up.', '_The objection I have often heard,'),
        ('people both in language and manners.', '_In Guadaloupe the case is somewhat'),
    ],
    'bf-am2-06': [
        ('', 'Remarks. _The settlers of colonies in'),
        ('the laws of England_. B. F.', 'Rem. _So far as they adopt'),
        ('laws or by practice._ B. F.', 'Rem. _It is doubted, whether any'),
        ('long as they could._ B. F.', 'Rem. _It is doubted, whether any'),
        ('long as they could._ B. F.', 'Rem. _It is doubted, whether any'),
        ('have and do operate_. B. F.', 'Rem. _These laws have no force'),
        ('practice in the courts._ B. F.', 'Answer. _No. The parliament has no'),
        ('king and the colonies._ B. F.', 'Rem. _Right._ B. F. Rem. _Several'),
        ('B. F. Rem. _Right._ B. F.', 'Rem. _Several of these rights are'),
        ('assent_ as of right. B. F.', 'Rem. _The king has the command'),
    ],
    'bf-amd-06': [
        ('put his name to this instrument.', ''),
    ],
    'bf-mor-01': [
        ('', 'FROM TUESDAY, JANUARY 28, TO TUESDAY,'),
    ],
    'bf-mor-09': [
        ('Written Anno 1748.', 'As you have desired it of'),
    ],
    'bf-mor-13': [
        ('the twentieth of September, there are', 'An immense sum! that the city'),
    ],
    'bf-app-03': [
        ('', 'GENTLEMEN, A ship having been fitted'),
    ],
}
# Title-shaped one-line paragraphs (this file's own shape) that stand alone and are no run-in title: unit -> {text: count}.
TITLE_SHAPE_ALLOWED = {
    'bf-auto-3': {'B. F."': 1},
    'bf-elec-18': {'_Withdraw the tube, and they will close as much._': 1, '_Withdraw it, and they will diverge as much._': 1, '_Then withdraw the tube, and they will open again._': 1, '_Withdraw it, and they will open again._': 1, '_Bring the excited tube under the threads, and they will diverge more._': 1},
    'bf-elec-21': {'DEAR FRIEND.': 1},
    'bf-phil-36': {'"CHAP. VII.': 1},
    'bf-phil-37': {'_Craven-Street, Saturday Evening, past 10._': 1},
    'bf-phil-48': {'_ųi am, mųi diir frind,_': 1, '_iurs afekԻųnetli,_': 1},
    'bf-pol-04': {'ARATOR.': 1},
    'bf-pol-06': {'F. B.': 1},
    'bf-pol-11': {'A NEW-ENGLAND-MAN.': 1},
    'bf-pol-12': {'HISTORICUS.': 1},
    'bf-am1-07': {'VERITAS.': 1},
    'bf-am2-01': {'PROV.': 1, 'F. S.': 1},
    'bf-am2-09': {'_Agent for the House of Representatives_.': 1},
    'bf-am2-10': {"_Agent for the House of Representatives of the Massachusett's Bay_.": 1},
    'bf-mor-01': {'THE BUSY-BODY.': 1},
    'bf-mor-04': {'"PATIENCE."': 1},
    'bf-mor-07': {'"TITAN PLEIADES."': 1},
    'bf-mor-08': {'RICHARD SAUNDERS.': 1},
    'bf-mor-09': {'AN OLD TRADESMAN.': 1},
    'bf-mor-17': {'THE LEFT HAND.': 1},
    'bf-mor-20': {'A GOOD CONSCIENCE.': 1},
    'bf-app-04': {'B. FRANKLIN, PRESIDENT.': 1},
    'bf-app-06': {'M. POR. CAT. IN SALUST.': 1},
    'bf-app-10': {'_Geo. Whatley, Esq._': 1},
}
# Unit id: the distinctive words of its printed heading, which its title, its locator and the strip report's printed
# headings must contain (case, underscores and note markers ignored, whole words); for a unit printed without a
# heading, the words its title and locator must contain.
HEADING_WORDS = {
    'bf-auto-1': ('AUTOBIOGRAPHY',),
    'bf-auto-2': ('PART II',),
    'bf-auto-3': ('PART III',),
    'bf-auto-4': ('PART IV',),
    'bf-elec-01': ('INTRODUCTORY LETTER', 'TO PETER COLLINSON'),
    'bf-elec-02': ('WONDERFUL EFFECT OF POINTS', 'TO PETER COLLINSON'),
    'bf-elec-03': ('OBSERVATIONS ON THE LEYDEN BOTTLE', 'TO PETER COLLINSON'),
    'bf-elec-04': ('FARTHER EXPERIMENTS CONFIRMING THE PRECEDING OBSERVATIONS', 'TO PETER COLLINSON'),
    'bf-elec-05': ('OBSERVATIONS AND SUPPOSITIONS, TOWARDS FORMING A', 'TO PETER COLLINSON'),
    'bf-elec-06': ('INTRODUCTORY LETTER TO SOME ADDITIONAL PAPERS', 'TO PETER COLLINSON'),
    'bf-elec-07': ('OPINIONS AND CONJECTURES, CONCERNING THE PROPERTIES',),
    'bf-elec-08': ('ADDITIONAL EXPERIMENTS',),
    'bf-elec-09': ('ACCUMULATION OF THE ELECTRICAL FIRE PROVED', 'TO PETER COLLINSON'),
    'bf-elec-10': ('UNLIMITED NATURE OF THE ELECTRIC FORCE', 'TO C. C'),
    'bf-elec-11': ('QUERIES AND ANSWERS REFERRED TO IN',),
    'bf-elec-12': ('MISTAKE, THAT ONLY METALS AND WATER', 'TO C. C'),
    'bf-elec-13': ('PROBABLE CAUSE OF THE DIFFERENT ATTRACTIONS', 'E. KINNERSLEY'),
    'bf-elec-14': ('REASONS FOR SUPPOSING, THAT THE GLASS', 'E. KINNERSLEY'),
    'bf-elec-15': ('ELECTRICAL KITE', 'TO PETER COLLINSON'),
    'bf-elec-16': ('HYPOTHESIS, OF THE SEA BEING THE', 'TO PETER COLLINSON'),
    'bf-elec-17': ('ADDITIONAL PROOFS OF THE POSITIVE AND', 'TO PETER COLLINSON'),
    'bf-elec-18': ('EXPERIMENTS MADE IN PURSUANCE OF THOSE',),
    'bf-elec-19': ('DIFFERENCES IN THE QUALITIES OF GLASS', 'TO DR. L----'),
    'bf-elec-20': ("BECCARIA'S WORK ON ELECTRICITY", 'TO MONS. DALIBARD'),
    'bf-elec-21': ('NOTICE OF ANOTHER PACKET OF LETTERS', 'TO PETER COLLINSON'),
    'bf-elec-22': ('OBSERVATIONS ON THE SUBJECTS OF THE', 'TO J. B. AT BOSTON'),
    'bf-elec-23': ('ANSWER TO THE FOREGOING',),
    'bf-elec-24': ('ANSWER TO SOME OF THE FOREGOING', 'TO MR. KINNERSLEY'),
    'bf-elec-25': ('REMARKS BY BENJAMIN FRANKLIN',),
    'bf-elec-26': ('ON THE ELECTRICITY OF THE TOURMALIN', 'TO DR. H. AT LONDON'),
    'bf-elec-27': ('BEST METHOD OF SECURING A POWDER', 'TO MR. P. F. NEWPORT'),
    'bf-elec-28': ('OF LIGHTNING, AND THE METHODS (NOW',),
    'bf-elec-29': ('ANSWER TO THE ABOVE',),
    'bf-elec-30': ('EXPERIMENTS, OBSERVATIONS, AND FACTS, TENDING TO',),
    'bf-elec-31': ('ON THE UTILITY OF ELECTRICAL CONDUCTORS', 'TO PROFESSOR LANDRIANI'),
    'bf-elec-32': ('ON THE EFFECTS OF ELECTRICITY IN', 'TO JOHN PRINGLE'),
    'bf-elec-33': ('ELECTRICAL EXPERIMENTS ON AMBER',),
    'bf-elec-34': ('CONCERNING THE LEYDEN BOTTLE', 'TO MISS STEPHENSON'),
    'bf-phil-01': ('PHYSICAL AND METEOROLOGICAL OBSERVATIONS, CONJECTURES AND',),
    'bf-phil-02': ('WATER-SPOUTS AND WHIRLWINDS COMPARED', 'TO DOCTOR ----'),
    'bf-phil-03': ('OBSERVATIONS IN ANSWER TO THE FOREGOING',),
    'bf-phil-04': ('ANSWER TO THE FOREGOING OBSERVATIONS',),
    'bf-phil-05': ('ACCOUNT OF A WHIRLWIND AT MARYLAND', 'TO PETER COLLINSON'),
    'bf-phil-06': ('ON THE NORTH-EAST STORMS IN NORTH', 'ALEXANDER SMALL'),
    'bf-phil-07': ('METEOROLOGICAL IMAGINATIONS AND CONJECTURES',),
    'bf-phil-08': ('SUPPOSITIONS AND CONJECTURES TOWARDS FORMING AN',),
    'bf-phil-09': ('ON COLD PRODUCED BY EVAPORATION', 'TO DR. L. AT CHARLES-TOWN'),
    'bf-phil-10': ('TO THE SAME ON THE SAME',),
    'bf-phil-11': ('ON THE SALTNESS OF SEA-WATER', 'TO MR. P. F. IN NEWPORT'),
    'bf-phil-12': ('ON THE EFFECT OF AIR ON', 'TO MISS STEPHENSON'),
    'bf-phil-13': ('ON THE BRISTOL WATERS, AND THE',),
    'bf-phil-14': ('ON THE SAME SUBJECT',),
    'bf-phil-15': ('SALT-WATER RENDERED FRESH BY DISTILLATION',),
    'bf-phil-16': ('TENDENCY OF RIVERS TO THE SEA',),
    'bf-phil-17': ('ON THE VIS INERTIÆ OF MATTER', 'TO MR. HOPKINSON'),
    'bf-phil-18': ('ON THE DIFFERENT STRATA OF THE', 'TO JOHN PRINGLE'),
    'bf-phil-19': ('TO THE ABBE SOULAVIE',),
    'bf-phil-20': ('NEW AND CURIOUS THEORY OF LIGHT', 'TO DAVID RITTENHOUSE'),
    'bf-phil-21': ('QUERIES AND CONJECTURES RELATING TO MAGNETISM', 'TO MR. BODOIN'),
    'bf-phil-22': ('EFFECT OF VEGETATION ON NOXIOUS AIR', 'TO DR. PRIESTLEY'),
    'bf-phil-23': ('ON THE INFLAMMABILITY OF THE SURFACE',),
    'bf-phil-24': ('ON THE DIFFERENT QUANTITIES OF RAIN', 'TO DR. PERCIVAL'),
    'bf-phil-25': ('PROPOSING A SLOWLY SENSIBLE HYGROMETER FOR', 'TO MR. NAIRNE'),
    'bf-phil-26': ('RELATING A CURIOUS INSTANCE OF THE', 'TO DR. P. IN LONDON'),
    'bf-phil-27': ('OF THE STILLING OF WAVES BY', 'BROWNRIGG'),
    'bf-phil-28': ('ON THE DIFFERENCE OF NAVIGATION IN', 'TO SIR JOHN PRINGLE'),
    'bf-phil-29': ('CONTAINING SUNDRY MARITIME OBSERVATIONS', 'ALPHONSUS LE ROY'),
    'bf-phil-30': ('REMARKS UPON THE NAVIGATION FROM NEWFOUNDLAND', 'TO AVOID THE GULPH STREAM'),
    'bf-phil-31': ('ON THE ART OF SWIMMING', 'TO MR. O. N'),
    'bf-phil-32': ('IN ANSWER TO THE PRECEDING',),
    'bf-phil-33': ('ON THE EFFECTS OF LEAD UPON', 'TO BENJAMIN VAUGHAN'),
    'bf-phil-34': ('AN ACCOUNT OF THE NEW-INVENTED PENSYLVANIAN',),
    'bf-phil-35': ('ON THE CAUSES AND CURE OF', 'TO DR. INGENHAUSZ'),
    'bf-phil-36': ('DESCRIPTION OF A NEW STOVE FOR',),
    'bf-phil-37': ('METHOD OF CONTRACTING CHIMNEYS. MODESTY IN', 'TO MISS STEPHENSON'),
    'bf-phil-38': ('RESPECTING COVERING HOUSES WITH COPPER', 'TO MICHAEL HILLEGRAS'),
    'bf-phil-39': ('ON THE SAME SUBJECT', 'TO SAMUEL RHOADS'),
    'bf-phil-40': ('MAGICAL SQUARE OF SQUARES', 'TO PETER COLLINSON'),
    'bf-phil-41': ('MAGICAL CIRCLE',),
    'bf-phil-42': ('DESCRIBING A NEW MUSICAL INSTRUMENT COMPOSED', 'FATHER BECCARIA'),
    'bf-phil-43': ('RESPECTING THE BEST MEDIUMS FOR CONVEYING', 'TO A FRIEND'),
    'bf-phil-44': ('ON THE HARMONY AND MELODY OF', 'TO LORD KAIMS'),
    'bf-phil-45': ('ON THE DEFECTS OF MODERN MUSIC', 'PETER FRANKLIN'),
    'bf-phil-46': ('ON MODERN INNOVATIONS IN THE ENGLISH', 'TO NOAH WEBSTER'),
    'bf-phil-47': ('A SCHEME FOR A NEW ALPHABET',),
    'bf-phil-48': ('ANSWER TO MISS S****',),
    'bf-phil-49': ('RULES FOR A CLUB FORMERLY ESTABLISHED',),
    'bf-phil-50': ('ADVICE TO YOUTH IN READING', 'TO MISS S----N'),
    'bf-pol-01': ('OBSERVATIONS CONCERNING THE INCREASE OF MANKIND',),
    'bf-pol-02': ('CONCERNING THE PROVISION MADE IN CHINA', 'TO DR. PERCIVAL'),
    'bf-pol-03': ('POSITIONS TO BE EXAMINED, CONCERNING NATIONAL',),
    'bf-pol-04': ('ON THE PRICE OF CORN, AND',),
    'bf-pol-05': ('ON LUXURY, IDLENESS, AND INDUSTRY', 'TO BENJAMIN VAUGHAN'),
    'bf-pol-06': ('ON SMUGGLING, AND ITS VARIOUS SPECIES',),
    'bf-pol-07': ('OBSERVATIONS ON WAR',),
    'bf-pol-08': ("IN THE MARGIN OF JUDGE FOSTER'S",),
    'bf-pol-09': ('ON THE CRIMINAL LAWS, AND THE', 'TO BENJAMIN VAUGHAN'),
    'bf-pol-10': ('A PARABLE AGAINST PERSECUTION, IN IMITATION',),
    'bf-pol-11': ('A LETTER CONCERNING PERSECUTION IN FORMER',),
    'bf-pol-12': ('ON THE SLAVE TRADE',),
    'bf-pol-13': ('ACCOUNT OF THE HIGHEST COURT OF',),
    'bf-am1-01': ('AND THE PLAN OF UNION',),
    'bf-am1-02': ('I. LETTER TO GOVERNOR SHIRLEY',),
    'bf-am1-03': ('II. LETTER TO',),
    'bf-am1-04': ('III. LETTER TO',),
    'bf-am1-11': ('PLAN FOR SETTLING TWO WESTERN COLONIES',),
    'bf-am1-05': ('THE INTEREST OF GREAT BRITAIN CONSIDERED',),
    'bf-am1-06': ('REMARKS AND FACTS RELATIVE TO THE',),
    'bf-am1-07': ('TO THE FREEMEN OF PENSYLVANIA, ON',),
    'bf-am1-08': ('TO THE SPEECH OF JOSEPH GALLOWAY',),
    'bf-am1-09': ('REMARKS ON A LATE PROTEST AGAINST',),
    'bf-am1-10': ('REMARKS ON A PLAN FOR THE',),
    'bf-am2-01': ('CAUSES OF THE AMERICAN DISCONTENTS BEFORE',),
    'bf-am2-02': ('LETTER CONCERNING THE GRATITUDE OF AMERICA',),
    'bf-am2-03': ('ON THE BACK OF',),
    'bf-am2-04': ('ATTEMPTS OF DR. FRANKLIN FOR CONCILIATION',),
    'bf-am2-05': ('ANSWER TO THE PRECEDING QUERIES',),
    'bf-am2-06': ('STATE OF THE CONSTITUTION OF THE',),
    'bf-am2-07': ('A PRUSSIAN EDICT, ASSUMING CLAIMS OVER',),
    'bf-am2-08': ('TO "THE VOTES AND PROCEEDINGS OF',),
    'bf-am2-09': ('THE EARL OF DARTMOUTH',),
    'bf-am2-10': ('TO THE PRINTER OF THE PUBLIC',),
    'bf-am2-11': ('RULES FOR REDUCING A GREAT EMPIRE',),
    'bf-am2-12': ("STATE OF AMERICA ON DR. FRANKLIN'S",),
    'bf-am2-13': ("REPROBATION OF MR. STRAHAN'S PARLIAMENTARY CONDUCT",),
    'bf-am2-14': ('CONCILIATION HOPELESS FROM THE CONDUCT OF',),
    'bf-am2-15': ('ACCOUNT OF THE FIRST CAMPAIGN MADE',),
    'bf-am2-16': ('PROBABILITY OF A SEPARATION',),
    'bf-am2-17': ('LETTER TO MONSIEUR DUMAS',),
    'bf-am2-18': ("DR. FRANKLIN'S ANSWER TO LORD HOWE",),
    'bf-am2-19': ('COMPARISON OF GREAT BRITAIN AND AMERICA',),
    'bf-amd-01': ('REMARKS CONCERNING THE SAVAGES OF NORTH-AMERICA',),
    'bf-amd-02': ('THE INTERNAL STATE OF AMERICA',),
    'bf-amd-03': ('INFORMATION TO THOSE WHO WOULD REMOVE',),
    'bf-amd-04': ('CONCERNING NEW SETTLEMENTS IN AMERICA', 'TO THE EARL OF BUCHAN'),
    'bf-amd-05': ('A COMPARISON OF THE CONDUCT OF',),
    'bf-amd-06': ('FINAL SPEECH OF DR. FRANKLIN IN',),
    'bf-mor-01': ('THE BUSY-BODY',),
    'bf-mor-02': ('THE BUSY-BODY',),
    'bf-mor-03': ('THE BUSY-BODY',),
    'bf-mor-04': ('THE BUSY-BODY',),
    'bf-mor-05': ('THE BUSY-BODY',),
    'bf-mor-06': ('NOLI ME TANGERE',),
    'bf-mor-07': ('THE BUSY-BODY',),
    'bf-mor-08': ('THE WAY TO WEALTH',),
    'bf-mor-09': ('ADVICE TO A YOUNG TRADESMAN',),
    'bf-mor-10': ('NECESSARY HINTS TO THOSE THAT WOULD',),
    'bf-mor-11': ('THE WAY TO MAKE MONEY PLENTY',),
    'bf-mor-12': ('NEW MODE OF LENDING MONEY',),
    'bf-mor-13': ('AN ECONOMICAL PROJECT',),
    'bf-mor-14': ('ON EARLY MARRIAGES', 'TO JOHN ALLEYNE'),
    'bf-mor-15': ('EFFECT OF EARLY IMPRESSIONS ON THE', 'TO DOCTOR MATHER'),
    'bf-mor-16': ('THE WHISTLE',),
    'bf-mor-17': ('A PETITION TO THOSE WHO HAVE',),
    'bf-mor-18': ('THE HANDSOME AND DEFORMED LEG',),
    'bf-mor-19': ('MORALS OF CHESS',),
    'bf-mor-20': ('THE ART OF PROCURING PLEASANT DREAMS',),
    'bf-mor-21': ('ON THE DEATH OF RELATIVES', 'TO MISS HUBBARD'),
    'bf-mor-22': ('THE EPHEMERA AN EMBLEM OF HUMAN', 'TO MADAME BRILLIANT'),
    'bf-app-01': ('LETTER TO SIR HANS SLOANE',),
    'bf-app-02': ('LETTER TO MICHAEL COLLINSON',),
    'bf-app-03': ('LETTER RESPECTING CAPTAIN COOK',),
    'bf-app-04': ('AN ADDRESS TO THE PUBLIC, FROM',),
    'bf-app-06': ('PLAIN TRUTH; OR SERIOUS CONSIDERATIONS ON',),
    'bf-app-07': ('FOUR LETTERS TO GEORGE WHATLEY',),
    'bf-app-08': ('LETTER II',),
    'bf-app-09': ('LETTER III',),
    'bf-app-10': ('LETTER IV',),
}

# The recipe's pinned list (acquire.py's TITLES), loaded as data: never the strip report.
_spec = importlib.util.spec_from_file_location('franklin_acquire_pinned', BASE / 'acquire.py')
PINNED = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PINNED)
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4}|n\.d\.)\)')
# This file's own title shape: a one-line paragraph of at most 12 words, not ending in a comma, not a date and not
# his signature, set wholly in capitals or wholly in italics, or a bare numeral.
OWN_DATE = re.compile(r'\b1[67]\d\d\b|January|February|March|April|May |June|July|August|Sept|October|Nov\.|Dec|Jan\.|'
                      r'Feb\.|Aug\.|Morning')
OWN_SIGNATURE = re.compile(r'(?:B\.? ?FRANKLIN|BENJ\. FRANKLIN|B\. F\.)[.,]?')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def own_title_shape(line):
    if '\n' in line or len(line.split()) > 12 or line.endswith(',') or OWN_DATE.search(line) or \
            OWN_SIGNATURE.fullmatch(line):
        return False
    letters = [c for c in line if c.isalpha()]
    return ((len(letters) >= 2 and all(c.isupper() for c in letters if c.isalpha() and c.lower() != c.upper()))
            or (line.startswith('_') and line.rstrip('.:').endswith('_') and line.count('_') == 2)
            or re.fullmatch(r'(?:No\. |Letter )?[IVXL]+\.', line) is not None)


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
    """The run-in title lines of one unit, from the recipe's pinned TITLES alone, found in its clean text by this
    file's own code: the first line of a paragraph, with its body on the next line, made wholly of pinned titles;
    every pinned title used exactly as often as it is pinned. Returns [(line, start, end)]."""
    pinned, found, used = PINNED.TITLES.get(uid, []), [], []
    for p in [0] + [m.end() for m in re.finditer(r'\n\n', text)]:
        end = text.find('\n\n', p)
        end = len(text) if end < 0 else end
        eol = text.find('\n', p)
        if 0 <= eol < end:
            parts = _titles_of(text[p:eol], set(pinned))
            if parts:
                require(text[eol + 1:].split('\n', 1)[0].strip(), f'{uid}: a title line without its body')
                found.append((text[p:eol], p, eol))
                used += parts
    missing, extra = Counter(pinned) - Counter(used), Counter(used) - Counter(pinned)
    require(not missing and not extra, f'{uid}: run_in_titles: pinned entries not found as pinned: missing '
                                       f'{sorted(missing)[:3]}, extra {sorted(extra)[:3]}')
    return found


def protection(uid, text, titles):
    """The kit's Protected for one unit: a run-in title line that occurs once is a protected line; one that recurs
    (OBSERVATION., EXPERIMENT I.) is a protected short at each place: the line, its line break, and as many opening
    words of its section as make the entry unique in the unit (Kant's labels), so no split falls between them."""
    count, lines, shorts = Counter(titles), set(), set()
    for line in count:
        if count[line] == 1:
            lines.add(line)
            continue
        for m in re.finditer(r'(?:^|(?<=\n\n))' + re.escape(line) + r'\n', text):
            for w in re.finditer(r'\S+', text[m.end():]):
                entry = text[m.start():m.end() + w.end()]
                if len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1:
                    break
            else:
                raise ValueError(f'{uid}: no unique entry for a recurring title {line!r}')
            shorts.add(entry)
        require(len([e for e in shorts if e.startswith(line + '\n')]) == count[line],
                f'{uid}: recurring title {line!r} not found as often as listed')
    return Protected(lines=frozenset(lines), shorts=frozenset(shorts))


def protection_check(uid, text, record, protected, ends):
    """The strip report's titles and the protected lines equal the pinned titles found here; no chunk ends on or
    inside a title line (at `ends`, the offsets where a chunk other than the last ends)."""
    pinned = pinned_protection(uid, text)
    want = Counter(e for e, _, _ in pinned)
    require(Counter(record['run_in_titles']) == want, f'{uid}: run_in_titles: the strip report differs from the '
                                                      f'pinned list')
    got = Counter(protected.lines) + Counter(e.split('\n', 1)[0] for e in protected.shorts)
    require(got == want, f'{uid}: run_in_titles: protected lines and shorts differ from the pinned titles')
    for e in ends:
        for line, a, b in pinned:
            require(not a < e <= b + 1, f'{uid}: a chunk ends at offset {e}, on or inside {line[:60]!r}')


def _heading_form(s):
    return ' '.join(re.sub(r'\[\d+\]', '', s.replace('_', ' ')).upper().split())


def third_statement_check(uid, text, record):
    """The literals below, which the build never reads: per-unit counts, this file's shape over every paragraph,
    heading words."""
    n = PROTECTED_COUNTS[uid]
    for where, k in (('pinned', len(pinned_protection(uid, text))), ('strip report', len(record['run_in_titles']))):
        require(k == n, f'{uid}: run_in_titles: {k} in the {where}, not the {n} the third statement pins')
    # Each title's words, pinned here: the recipe's list and the strip report's lines must both be made of exactly these.
    mine = Counter(TITLE_WORDS.get(uid, []))
    require(Counter(PINNED.TITLES.get(uid, [])) == mine, f'{uid}: run_in_titles: the recipe\'s pinned titles differ from '
                                                         f'the words the third statement pins')
    parts = []
    for line in record['run_in_titles']:
        made = _titles_of(line, set(mine))
        require(made is not None, f'{uid}: run_in_titles: a strip-report title line not made of the pinned words: {line!r}')
        parts += made
    require(Counter(parts) == mine, f'{uid}: run_in_titles: the strip report\'s titles differ from the words the third '
                                    f'statement pins')
    allowed, seen = Counter(TITLE_SHAPE_ALLOWED.get(uid, {})), Counter()
    titles = set(record['run_in_titles'])
    for para in text.split('\n\n'):
        first, _, rest = para.partition('\n')
        body = rest if rest and first in titles else para
        if own_title_shape(body):
            seen[body] += 1
            require(seen[body] <= allowed[body], f'{uid}: run_in_titles: a title-shaped line standing alone, cut '
                                                 f'from any body and in no allowance list: {body[:100]!r}')
    require(seen == allowed, f'{uid}: run_in_titles: allowance list not met: {dict(allowed - seen)}')
    for line in record['run_in_titles']:
        require('\n' not in line and line.strip() == line, f'{uid}: a run-in title not one line: {line!r}')
    # The kept words on each side of every strip site inside the unit, pinned here (V4-01, V4-10): they must stand
    # adjacent in the clean text; a site at the unit's start or end has one side only.
    squeezed = ''.join(text.split())
    for left, right in SITE_WORDS.get(uid, []):
        a, b = ''.join(left.split()), ''.join(right.split())
        ok = (a + b in squeezed) if a and b else squeezed.startswith(b) if b else squeezed.endswith(a)
        require(ok, f'{uid}: strip site: the kept words beside it are not adjacent in the clean text: '
                    f'{left!r} | {right!r}')
    for phrase in HEADING_WORDS[uid]:
        pat = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        places = [('title', record['title']), ('locator', record['locator'])]
        if record['headings']:
            places.append(('printed headings', ' '.join(record['headings'])))
        for where, s in places:
            require(pat.search(_heading_form(s)), f'{uid}: heading words: {phrase!r} not in its {where}: {s!r}')


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'benjamin_franklin', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, _ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations, protected_counts = {}, {}, [], Counter()
    for (n, name), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        units = list(parse_units(raw.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in sr['units']] == [k for k in UNITS if k in meta],
                f'{name}: unit order or count')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and label.startswith(u['work'] + ', '), f'{uid}: unit label')
            year = LOCATOR_YEAR.search(u['locator'])[1]
            require(u['date'] == dating.get('date') == UNITS[uid] and year == (UNITS[uid] or 'n.d.')
                    and dating['date_precision'] == ('year' if UNITS[uid] else None) and dating['basis'] == u['basis']
                    and dating['date_label'] == (UNITS[uid] or 'undated (PENDING)')
                    and (UNITS[uid] is not None or dating.get('date_status') == 'PENDING'),
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            protected = protection(uid, text, u['run_in_titles'])
            protected_counts['run_in_titles'] += len(u['run_in_titles'])
            pieces = split_section(text, maximum, abbreviations, initials=True, protected=protected)
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            ends, at = [], 0
            for piece in pieces[:-1]:
                at = text.index(piece, at) + len(piece)
                ends.append(at)
            protection_check(uid, text, u, protected, ends)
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
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work,
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=locator, text=piece, word_count=count, title=label,
                                   date=dating.get('date'), date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=None, source=n,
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
