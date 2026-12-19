"""Chunk the verified clean Nightingale texts. Run from the repository root, after acquire.py:

    python corpora/florence_nightingale/chunk.py

Reads data/clean/*.txt, data/strip_report.json, data/raw/*.txt, chunking.json and manifest.json; writes
data/chunks.jsonl and data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter: no split point lies in a section line (rule 3: the minor
subheads kept as the first line of their section in Subsidiary Notes and Lying-in Institutions, the section numerals
of the addresses). The kit's title_check then verifies every unit independently. Locators name the work, the unit's
year and the division; none is finer than the unit.

What is protected comes to this file from the strip report, which acquire.py writes. It is checked against statements
that never pass through that report or acquire.py: this file's own SECTION_LINES, found in each unit's clean text by its
own code; the third statement below (O68), literals written here from the verified build (per-unit counts of section
lines, shape tests of this file's own over every paragraph, the printed heading's words for every unit title, the unit
ids and dates, each Manifest date_label equal to its literal (O73 (c))); and a statement of the kept text that the
build does not share (O73 (a)): the first and last eight words of every unit, written here, found by this file's own
regex in the raw file in unit order, and compared with the first and last words of the unit's chunks.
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

BASE = Path('corpora/florence_nightingale')
# (Gutenberg number, clean file), in Manifest order.
SOURCES = ((52877, 'subsidiary_notes'), (17366, 'notes_on_nursing'), (52653, 'sanitary_statistics'),
           (73878, 'lying_in_institutions'), (49732, 'to_her_nurses'))
# Independent of configuration: James's list, and the hazards audited in her kept text (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Esq', 'Wm', 'M', 'Mme', 'ch', 'chap', 'c', 'II', 'III', 'IV', 'VI', 'i', 'ii', 'vi',
    'Pte', 'Fd', 'Nos', 'Lieut', 'cent', 'diem', 'VII', 'VIII', 'IX', 'XI', 'XIII', 'iii', 'iv', 'v'))
# ───── The third statement (O68): literals, written from the verified build ─────
# Neither acquire.py nor the strip report is read for these. Unit id: date, in clean-file order.
UNITS = {'fn-sn-t1': '1858',
         'fn-sn-t2': '1858',
         'fn-sn-t3': '1858',
         'fn-sn-t4': '1858',
         'fn-sn-t5': '1858',
         'fn-sn-n0': '1858',
         'fn-sn-n1': '1858',
         'fn-sn-n2': '1858',
         'fn-sn-n3-1': '1858',
         'fn-sn-n3-2': '1858',
         'fn-sn-n3-3': '1858',
         'fn-sn-n4-01': '1858',
         'fn-sn-n4-02': '1858',
         'fn-sn-n4-03': '1858',
         'fn-sn-n4-04': '1858',
         'fn-sn-n4-05': '1858',
         'fn-sn-n4-06': '1858',
         'fn-sn-n4-07': '1858',
         'fn-sn-n4-08': '1858',
         'fn-sn-n4-09': '1858',
         'fn-sn-n4-10': '1858',
         'fn-sn-n4-11': '1858',
         'fn-sn-n4-12': '1858',
         'fn-sn-n4-13': '1858',
         'fn-sn-n4-14': '1858',
         'fn-sn-n4-15': '1858',
         'fn-sn-n4-16': '1858',
         'fn-sn-n4-17': '1858',
         'fn-sn-n4-18': '1858',
         'fn-sn-n4-19': '1858',
         'fn-sn-a1-0': '1858',
         'fn-sn-a1-1': '1858',
         'fn-sn-a1-2': '1858',
         'fn-sn-a1-3': '1858',
         'fn-sn-a1-4': '1858',
         'fn-sn-a2-1': '1858',
         'fn-sn-a2-2': '1858',
         'fn-sn-a2-3': '1858',
         'fn-sn-a2-4': '1858',
         'fn-sn-a3-1': '1858',
         'fn-sn-a3-2': '1858',
         'fn-sn-a4': '1858',
         'fn-sn-a5': '1858',
         'fn-sn-a6-01': '1858',
         'fn-sn-a6-02': '1858',
         'fn-sn-a6-03': '1858',
         'fn-sn-a6-04': '1858',
         'fn-sn-a6-05': '1858',
         'fn-sn-a6-06': '1858',
         'fn-sn-a6-07': '1858',
         'fn-sn-a6-08': '1858',
         'fn-sn-a6-09': '1858',
         'fn-sn-a6-10': '1858',
         'fn-sn-a6-11': '1858',
         'fn-sn-a6-12': '1858',
         'fn-sn-a6-13': '1858',
         'fn-sn-a6-14': '1858',
         'fn-sn-a6-15': '1858',
         'fn-sn-a6-16': '1858',
         'fn-sn-a6-17': '1858',
         'fn-sn-a6-18': '1858',
         'fn-sn-m1': '1858',
         'fn-sn-m2': '1858',
         'fn-sn-m3': '1858',
         'fn-sn-h1': '1858',
         'fn-sn-h2': '1858',
         'fn-sn-h3': '1858',
         'fn-sn-contagion': '1858',
         'fn-sn-hall': '1858',
         'fn-sn-p1': '1858',
         'fn-sn-p2': '1858',
         'fn-sn-p3': '1858',
         'fn-sn-p3-2': '1858',
         'fn-sn-p3-3': '1858',
         'fn-sn-p3-3a': '1858',
         'fn-sn-p3-3b': '1858',
         'fn-sn-p3-3c': '1858',
         'fn-sn-p4': '1858',
         'fn-sn-p5': '1858',
         'fn-sn-census': '1858',
         'fn-sn-teaching': '1858',
         'fn-nn-preface': '1859',
         'fn-nn-intro': '1859',
         'fn-nn-c01': '1859',
         'fn-nn-c02': '1859',
         'fn-nn-c03': '1859',
         'fn-nn-c04': '1859',
         'fn-nn-c05': '1859',
         'fn-nn-c06': '1859',
         'fn-nn-c07': '1859',
         'fn-nn-c08': '1859',
         'fn-nn-c09': '1859',
         'fn-nn-c10': '1859',
         'fn-nn-c11': '1859',
         'fn-nn-c12': '1859',
         'fn-nn-c13': '1859',
         'fn-nn-conclusion': '1859',
         'fn-nn-census': '1859',
         'fn-ss-opening': '1863',
         'fn-ss-schools': '1863',
         'fn-ss-hospitals': '1863',
         'fn-ss-results': '1863',
         'fn-li-dedication': '1871',
         'fn-li-preface': '1871',
         'fn-li-c1-00': '1871',
         'fn-li-c1-01': '1871',
         'fn-li-c1-02': '1871',
         'fn-li-c1-03': '1871',
         'fn-li-c1-04': '1871',
         'fn-li-c1-05': '1871',
         'fn-li-c1-06': '1871',
         'fn-li-c1-07': '1871',
         'fn-li-c1-08': '1871',
         'fn-li-c1-09': '1871',
         'fn-li-c1-10': '1871',
         'fn-li-c1-11': '1871',
         'fn-li-c1-12': '1871',
         'fn-li-c1-13': '1871',
         'fn-li-c1-14': '1871',
         'fn-li-c1-14n': '1871',
         'fn-li-c1-15': '1871',
         'fn-li-c1-16': '1871',
         'fn-li-c2-00': '1871',
         'fn-li-c2-i00': '1871',
         'fn-li-c2-i01': '1871',
         'fn-li-c2-i02': '1871',
         'fn-li-c2-i03': '1871',
         'fn-li-c2-i04': '1871',
         'fn-li-c2-i05': '1871',
         'fn-li-c2-i06': '1871',
         'fn-li-c2-i07': '1871',
         'fn-li-c2-i08': '1871',
         'fn-li-c2-i09': '1871',
         'fn-li-c2-i10': '1871',
         'fn-li-c2-i11': '1871',
         'fn-li-c2-i12': '1871',
         'fn-li-c2-i13': '1871',
         'fn-li-c2-i14': '1871',
         'fn-li-c2-site': '1871',
         'fn-li-c2-ii': '1871',
         'fn-li-c2-iii': '1871',
         'fn-li-c2-sketch': '1871',
         'fn-li-appendix': '1871',
         'fn-tn-1872': '1872',
         'fn-tn-1873': '1873',
         'fn-tn-1874': '1874',
         'fn-tn-1875': '1875',
         'fn-tn-1876': '1876',
         'fn-tn-1879': '1879',
         'fn-tn-1888': '1888'}
TOTAL_UNITS = 150
# Unit id: its number of section lines. Units not listed have none.
PROTECTED_COUNTS = {'fn-sn-n4-17': 2,
                    'fn-sn-m1': 4,
                    'fn-li-c2-i03': 2,
                    'fn-li-c2-i04': 1,
                    'fn-li-c2-sketch': 3,
                    'fn-tn-1872': 3,
                    'fn-tn-1873': 3,
                    'fn-tn-1874': 2,
                    'fn-tn-1876': 1}
# A heading's shape, tested on every single-line paragraph: no lower-case letter (or no letter); wholly italic after at
# most an enumerator; a bare numeral; or one to three words, the first capitalised, ending in a stop or a colon. None may
# stand alone unless it is in STANDING (her short paragraphs, the order she quotes, date lines, signatures, asterisks).
TITLE_SHAPE = re.compile(r"[^a-z]*|(?:[IVXL]+\.(?:--)?\s*|\d+\.\s*)?_[^_]+_[.,]?(?:\s.{0,12})?|[IVXL]+\.?|\d+\.|"
                         r"[A-Z]\S*(?: \S+){0,2}[.:]")
TITLE_SHAPE_WORDS = 14
STARS = '* * * * *'
STANDING = {
    'fn-nn-intro': ['Another objection.'],
    'fn-sn-n1': ['GENERAL ORDERS.', '_March 1856._'], 'fn-sn-p5': ['_January 23, 1858._'],
    'fn-li-c2-iii': ['One matron.', 'One head midwife.', 'One assistant midwife.', 'Thirty pupil midwives.', 'One cook.',
                     'One housemaid.'],
    'fn-tn-1872': ['LONDON, _May, 1872_.', 'FLORENCE NIGHTINGALE.'],
    'fn-tn-1873': ['_May 23, 1873._', STARS, STARS, STARS, 'FLORENCE NIGHTINGALE.'],
    'fn-tn-1874': ['_July 23rd, 1874._'],
    'fn-tn-1875': ['First, then:', STARS, STARS, 'F. N.'],
    'fn-tn-1876': ['_April 28, 1876._', STARS, STARS, STARS, STARS, 'FLORENCE NIGHTINGALE.'],
    'fn-tn-1879': ['_Easter Eve, 1879_, 6 A.M.', 'FLORENCE NIGHTINGALE.'],
    'fn-tn-1888': [STARS, 'FLORENCE NIGHTINGALE.'],
}
# A section line's own shape: the body after it opens with a letter, digit, underscore, bracket or quotation mark.
RUNIN_BODY_SHAPE = re.compile(r'''[A-Za-z0-9_(\['"‘“]''')
# Per work: the SHA-256 of its section lines, read by shape, in order, joined by line breaks (the verified build's).
RUNIN_SHA = {'subsidiary_notes': '90dc5559ee418d98884cbebec4baffd9332e0c77294dc34eb89e67779e9bbbb4',
             'notes_on_nursing': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
             'sanitary_statistics': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
             'lying_in_institutions': 'c1a03b214bed2ade3729ebc450c2fba607c2338b5f5dad7923fbe832f5ab3f07',
             'to_her_nurses': 'f0e98679d0d8395c025c667fccbc16a60509e3f13f9c78c2acaecdef484ff0fd'}
# Unit id: the distinctive words of its printed heading (or of the sidenote that is its only heading), each of which its
# title, its locator and the strip report's printed headings must contain (case and underscores ignored, note markers
# and sidenote brackets removed, whole words).
HEADING_WORDS = {'fn-sn-t1': ('HOSPITAL-NURSES',),
                 'fn-sn-t2': ('NURSES IN CIVIL HOSPITALS',),
                 'fn-sn-t3': ('NURSES IN HER MAJESTY’S HOSPITALS',),
                 'fn-sn-t4': ('VARIOUS SYSTEMS OF FEMALE NURSING COMPARED',),
                 'fn-sn-t5': ('NOTE IN REGARD TO THE RUSSIAN NURSES EMPLOYED IN THE WAR-HOSPITALS OF THE CRIMEA',),
                 'fn-sn-n1': ('I',),
                 'fn-sn-n2': ('NURSES',),
                 'fn-sn-n3-1': ('LAY DOWN DISTINCTLY THE COMMUNICATION',),
                 'fn-sn-n3-2': ('STAFF-SURGEONS AND NURSES',),
                 'fn-sn-n3-3': ('ALL THE GENERAL HOSPITALS CANNOT BE UNDERTAKEN AT ONCE',),
                 'fn-sn-n4-01': ('ROMAN-CATHOLIC SISTERS?',),
                 'fn-sn-n4-02': ('ANGLICAN SISTERS?',),
                 'fn-sn-n4-03': ('WHOM IS THE NURSE TO SUMMON IN CASE OF DISORDERLINESS IN THE WARD?',),
                 'fn-sn-n4-04': ('PAY AND RATIONS',),
                 'fn-sn-n4-05': ('HOW TO BE DONE? RULE TO COMPEL THE NURSES TO PUT IT OUT',),
                 'fn-sn-n4-06': ('CLEANING THEIR OWN ROOMS',),
                 'fn-sn-n4-07': ('IN EACH WARD TO BE CLOSET',),
                 'fn-sn-n4-08': ('MATRONS',),
                 'fn-sn-n4-09': ('NURSES--BEGIN WITH FEW AT FIRST',),
                 'fn-sn-n4-10': ('HAVE THE DIETS SENT HOT AND READY-DIVIDED FROM THE KITCHEN',),
                 'fn-sn-n4-11': ('THE LESS ANY PATIENT IS MADE INTO AN ORDERLY',),
                 'fn-sn-n4-12': ('ORDERLIES’ ATTENDANCE',),
                 'fn-sn-n4-13': ('HOSPITAL FLOORS',),
                 'fn-sn-n4-14': ('VENTILATION OF WARDS',),
                 'fn-sn-n4-15': ('WHETHER DESIRABLE OR NOT',),
                 'fn-sn-n4-16': ('BY SUPERINTENDENT-GENERAL',),
                 'fn-sn-n4-17': ('NURSES’ WAGES',),
                 'fn-sn-n4-18': ('NUMBER OF NURSES TO PATIENTS',),
                 'fn-sn-n4-19': ('PRECAUTIONS IN SENDING NURSES ABROAD',),
                 'fn-sn-a1-0': ('ADDENDA', 'PAVILION OR LARIBOISIÈRE PLAN'),
                 'fn-sn-a1-1': ('PAVILION PLAN INDISPENSABLE ON SANITARY GROUNDS',),
                 'fn-sn-a1-2': ('EASY SUPERVISION TO BE PROVIDED FOR',),
                 'fn-sn-a1-3': ('MORE THAN ONE', 'SAME FLOOR'),
                 'fn-sn-a1-4': ('IMPORTANCE OF THE HEAD NURSE SLEEPING CLOSE TO HER WARD',),
                 'fn-sn-a2-1': ('ONE PAVILION WITH ONE NURSE',),
                 'fn-sn-a2-2': ('HEAD NURSE’S DAY IN A PAVILION HOSPITAL',),
                 'fn-sn-a2-3': ('RESPONSIBILITY OF NURSE FOR DISCIPLINE OF HER WARD OR WARDS',),
                 'fn-sn-a2-4': ('IMPORTANCE OF LIFTS',),
                 'fn-sn-a3-1': ('CASUALTY WARDS FOR NOISY AND OFFENSIVE CASES',),
                 'fn-sn-a3-2': ('RESTRAINT OR NON-RESTRAINT IN DELIRIUM TREMENS',),
                 'fn-sn-a4': ('SIMPLICITY OF CONSTRUCTION ESSENTIAL TO DISCIPLINE',),
                 'fn-sn-a5': ('NURSES’ MEALS',),
                 'fn-sn-a6-01': ('NURSE’S DAY-ROOM',),
                 'fn-sn-a6-02': ('WARD-MASTER’S SLEEPING-ROOM',),
                 'fn-sn-a6-03': ('WHERE SHOULD ORDERLIES SLEEP?',),
                 'fn-sn-a6-04': ('WHERE SHOULD ORDERLIES DINE?',),
                 'fn-sn-a6-05': ('SHOULD ORDERLIES BE BROUGHT TOGETHER?',),
                 'fn-sn-a6-06': ('SHOULD ORDERLIES HAVE A DAY-ROOM IN PAVILION?',),
                 'fn-sn-a6-07': ('SCULLERY TO EACH WARD',),
                 'fn-sn-a6-08': ('WHAT SHOULD BE DONE IN THE SCULLERY?',),
                 'fn-sn-a6-09': ('PRESSES IN WARD',),
                 'fn-sn-a6-10': ('NURSE’S ROOM',),
                 'fn-sn-a6-11': ('SUMMARY',),
                 'fn-sn-a6-12': ('NURSES’ SLEEPING QUARTERS',),
                 'fn-sn-a6-13': ('CLASSIFICATION OF CASES',),
                 'fn-sn-a6-14': ('NURSES TO BE CALLED BY THE NAMES OF THEIR WARDS',),
                 'fn-sn-a6-15': ('FOUL LINEN--HOW TO BE DISPOSED OF',),
                 'fn-sn-a6-16': ('WASHING BANDAGES',),
                 'fn-sn-a6-17': ('WHERE TO BE KEPT',),
                 'fn-sn-a6-18': ('CLASSIFICATION OF WOMEN',),
                 'fn-sn-m1': ('ADDENDA', 'MIXED NURSING', 'DOUBLE PAVILION PLAN'),
                 'fn-sn-m2': ('&C.',),
                 'fn-sn-m3': ('REGULATIONS',),
                 'fn-sn-h1': ('VENTILATION',),
                 'fn-sn-h2': ('OILED BOARDS VERSUS PARQUETS',),
                 'fn-sn-h3': ('CAUTIONS IN HOSPITAL-BUILDING',),
                 'fn-sn-contagion': ('NOTE ON CONTAGION AND INFECTION',),
                 'fn-sn-hall': ('NOTE',),
                 'fn-sn-p1': ('WAGES AND PROSPECTS OF NURSES',),
                 'fn-sn-p2': ('DESIRABILITY OF SOME FURTHER PROVISION',),
                 'fn-sn-p3': ('OF WHAT NATURE? 1. WITH REGARD TO KIND',),
                 'fn-sn-p3-2': ('WITH REGARD TO PERSONS',),
                 'fn-sn-p3-3': ('WITH REGARD TO OBJECTS',),
                 'fn-sn-p3-3a': ('MATERIAL OBJECTS',),
                 'fn-sn-p3-3b': ('SANITARY OBJECTS',),
                 'fn-sn-p3-3c': ('MORAL OBJECTS',),
                 'fn-sn-p4': ('RULES TO BE FOLLOWED IN GIVING ASSISTANCE',),
                 'fn-sn-p5': ('PROSPECTS OF EVENTUAL SUPPORT',),
                 'fn-sn-census': ('NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES IN GREAT BRITAIN',),
                 'fn-sn-teaching': ('NOTE AS TO TEACHING NURSING',),
                 'fn-nn-preface': ('PREFACE',),
                 'fn-nn-c01': ('VENTILATION AND WARMING',),
                 'fn-nn-c02': ('HEALTH OF HOUSES',),
                 'fn-nn-c03': ('PETTY MANAGEMENT',),
                 'fn-nn-c04': ('NOISE',),
                 'fn-nn-c05': ('VARIETY',),
                 'fn-nn-c06': ('TAKING FOOD',),
                 'fn-nn-c07': ('WHAT FOOD?',),
                 'fn-nn-c08': ('BED AND BEDDING',),
                 'fn-nn-c09': ('LIGHT',),
                 'fn-nn-c10': ('CLEANLINESS OF ROOMS AND WALLS',),
                 'fn-nn-c11': ('PERSONAL CLEANLINESS',),
                 'fn-nn-c12': ('CHATTERING HOPES AND ADVICES',),
                 'fn-nn-c13': ('OBSERVATION OF THE SICK',),
                 'fn-nn-conclusion': ('CONCLUSION',),
                 'fn-nn-census': ('NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES IN GREAT BRITAIN',),
                 'fn-ss-schools': ('COLONIAL SCHOOL RETURNS',),
                 'fn-ss-hospitals': ('COLONIAL HOSPITAL RETURNS',),
                 'fn-ss-results': ('RESULTS',),
                 'fn-li-preface': ('PREFACE',),
                 'fn-li-c1-01': ('MIDWIFERY STATISTICS',),
                 'fn-li-c1-02': ('NORMAL DEATH-RATE OF LYING-IN WOMEN IN ENGLAND',),
                 'fn-li-c1-03': ('NORMAL MORTALITY AMONG LYING-IN WOMEN IN DIFFERENT COUNTRIES',),
                 'fn-li-c1-04': ('OBJECTIONS TO THE DATA',),
                 'fn-li-c1-05': ('ESTIMATED APPROXIMATE HOME DEATH-RATE',),
                 'fn-li-c1-06': ('DEATH-RATES IN LYING-IN INSTITUTIONS',),
                 'fn-li-c1-07': ('CLASSIFICATION OF CAUSES OF MORTALITY IN LYING-IN INSTITUTIONS',),
                 'fn-li-c1-08': ('CAUSES OF HIGH DEATH-RATES IN LYING-IN INSTITUTIONS',),
                 'fn-li-c1-09': ('INFLUENCE OF CONSTRUCTION AND MANAGEMENT OF LYING-IN WARDS ON THE DEATH-RATE',),
                 'fn-li-c1-10': ('RESULTS OF IMPROVED LYING-IN WARD CONSTRUCTION',),
                 'fn-li-c1-11': ('SHOULD MEDICAL STUDENTS BE ADMITTED TO LYING-IN HOSPITAL PRACTICE?',),
                 'fn-li-c1-12': ('INFLUENCE OF TIME SPENT IN A LYING-IN WARD ON THE DEATH-RATE',),
                 'fn-li-c1-13': ('EFFECT OF GOOD MANAGEMENT ON THE SUCCESS OF LYING-IN ESTABLISHMENTS',),
                 'fn-li-c1-14': ('MANAGEMENT OF MILITARY LYING-IN WARDS',),
                 'fn-li-c1-14n': ('NOTE',),
                 'fn-li-c1-15': ('RECAPITULATION',),
                 'fn-li-c1-16': ('CAN THE ARRANGEMENT AND MANAGEMENT OF LYING-IN INSTITUTIONS BE IMPROVED?',),
                 'fn-li-c2-00': ('CONSTRUCTION AND MANAGEMENT OF A LYING-IN INSTITUTION AND TRAINING SCHOOL FOR '
                                 'MIDWIVES AND MIDWIFERY NURSES',),
                 'fn-li-c2-i00': ('CONSTRUCTION OF A LYING-IN INSTITUTION',),
                 'fn-li-c2-i01': ('HOW MANY BEDS TO A WARD?',),
                 'fn-li-c2-i02': ('HOW MANY WARDS TO A FLOOR?',),
                 'fn-li-c2-i03': ('HOW MANY FLOORS TO A PAVILION (HUT OR COTTAGE)?',),
                 'fn-li-c2-i04': ('HOW MUCH SPACE TO THE BED?',),
                 'fn-li-c2-i05': ('HOW MANY WINDOWS TO A BED?',),
                 'fn-li-c2-i06': ('WHAT ARE HEALTHY WALLS AND CEILINGS AND FLOORS?',),
                 'fn-li-c2-i07': ('WHAT IS A HEALTHY AND WELL-LIGHTED DELIVERY WARD?',),
                 'fn-li-c2-i08': ('W.C.',),
                 'fn-li-c2-i09': ('HOW TO VENTILATE LYING-IN WARDS',),
                 'fn-li-c2-i10': ('LINEN',),
                 'fn-li-c2-i11': ('WASHING',),
                 'fn-li-c2-i12': ('MEDICAL OFFICER’S ROOM AND WAITING-ROOM',),
                 'fn-li-c2-i13': ('SEGREGATION WARD',),
                 'fn-li-c2-i14': ('KITCHEN',),
                 'fn-li-c2-site': ('SITE',),
                 'fn-li-c2-ii': ('MANAGEMENT',),
                 'fn-li-c2-iii': ('TRAINING SCHOOL FOR MIDWIVES',),
                 'fn-li-c2-sketch': ('DESCRIPTION OF SKETCH-PLANS OF PROPOSED INSTITUTION',),
                 'fn-li-appendix': ('MIDWIFERY AS A CAREER FOR EDUCATED WOMEN',),
                 'fn-tn-1872': ('I',),
                 'fn-tn-1873': ('II',),
                 'fn-tn-1874': ('III',),
                 'fn-tn-1875': ('IV',),
                 'fn-tn-1876': ('V',),
                 'fn-tn-1879': ('VI',),
                 'fn-tn-1888': ('VII',)}
# Unit id: its full title, written from the verified build (round 1's M4: a wrong year in a title must fail).
TITLES = {'fn-sn-t1': 'Subsidiary Notes, Thoughts Submitted by Order, I. Hospital-Nurses',
          'fn-sn-t2': 'Subsidiary Notes, Thoughts Submitted by Order, II. Nurses in Civil Hospitals',
          'fn-sn-t3': 'Subsidiary Notes, Thoughts Submitted by Order, III. Nurses in Her Majesty’s Hospitals',
          'fn-sn-t4': 'Subsidiary Notes, Thoughts Submitted by Order, Various Systems of Female Nursing compared',
          'fn-sn-t5': 'Subsidiary Notes, Note in regard to the Russian Nurses employed in the War-Hospitals of the '
                      'Crimea',
          'fn-sn-n0': 'Subsidiary Notes, Opening (untitled)',
          'fn-sn-n1': 'Subsidiary Notes, I',
          'fn-sn-n2': 'Subsidiary Notes, II, Nurses',
          'fn-sn-n3-1': 'Subsidiary Notes, III.1, Lay down distinctly the communication between Director-General and '
                        'Superintendent-General',
          'fn-sn-n3-2': 'Subsidiary Notes, III.2, Also between Principal Medical Officer and Matron, Staff-Surgeons '
                        'and Nurses',
          'fn-sn-n3-3': 'Subsidiary Notes, III.3, All the General Hospitals cannot be undertaken at once',
          'fn-sn-n4-01': 'Subsidiary Notes, IV.1, Roman-Catholic Sisters?',
          'fn-sn-n4-02': 'Subsidiary Notes, IV.2, Anglican Sisters?',
          'fn-sn-n4-03': 'Subsidiary Notes, IV.3, Whom is the Nurse to summon in case of disorderliness in the Ward?',
          'fn-sn-n4-04': 'Subsidiary Notes, IV.4, Pay and Rations',
          'fn-sn-n4-05': 'Subsidiary Notes, IV.5, Washing, how to be done? Rule to compel the Nurses to put it out',
          'fn-sn-n4-06': 'Subsidiary Notes, IV.6, Cleaning their own Rooms',
          'fn-sn-n4-07': 'Subsidiary Notes, IV.7, In each Ward to be Closet',
          'fn-sn-n4-08': 'Subsidiary Notes, IV.8, Matrons',
          'fn-sn-n4-09': 'Subsidiary Notes, IV.9, Nurses--begin with few at first',
          'fn-sn-n4-10': 'Subsidiary Notes, IV.10, Have the Diets sent hot and ready-divided from the Kitchen',
          'fn-sn-n4-11': 'Subsidiary Notes, IV.11, The less any Patient is made into an Orderly the better',
          'fn-sn-n4-12': 'Subsidiary Notes, IV.12, Orderlies’ Attendance',
          'fn-sn-n4-13': 'Subsidiary Notes, IV.13, Hospital Floors',
          'fn-sn-n4-14': 'Subsidiary Notes, IV.14, Ventilation of Wards',
          'fn-sn-n4-15': 'Subsidiary Notes, IV.15, Special Wards, whether desirable or not',
          'fn-sn-n4-16': 'Subsidiary Notes, IV.16, Proposed Regulations as to Payments, by Superintendent-General',
          'fn-sn-n4-17': 'Subsidiary Notes, IV.17, Nurses’ Wages',
          'fn-sn-n4-18': 'Subsidiary Notes, IV.18, Number of Nurses to Patients',
          'fn-sn-n4-19': 'Subsidiary Notes, IV.19, Precautions in sending Nurses abroad',
          'fn-sn-a1-0': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, opening',
          'fn-sn-a1-1': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, I.1, Pavilion Plan '
                        'indispensable on Sanitary grounds',
          'fn-sn-a1-2': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, I.2, Easy Supervision to be '
                        'provided for',
          'fn-sn-a1-3': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, I.3, More than one Ward on the '
                        'same floor',
          'fn-sn-a1-4': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, I.4, Importance of the Head '
                        'Nurse sleeping close to her Ward',
          'fn-sn-a2-1': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, II.1, Serving one Pavilion with '
                        'one Nurse',
          'fn-sn-a2-2': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, II.2, Head Nurse’s Day in a '
                        'Pavilion Hospital',
          'fn-sn-a2-3': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, II.3, Responsibility of Nurse '
                        'for Discipline of her Ward or Wards',
          'fn-sn-a2-4': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, II.4, Importance of Lifts',
          'fn-sn-a3-1': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, III.1, Casualty Wards for noisy '
                        'and offensive cases',
          'fn-sn-a3-2': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, III.2, Restraint or '
                        'Non-restraint in Delirium Tremens',
          'fn-sn-a4': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, IV, Simplicity of Construction '
                      'essential to Discipline',
          'fn-sn-a5': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, V, Nurses’ Meals',
          'fn-sn-a6-01': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.1, Nurse’s Day-room',
          'fn-sn-a6-02': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.2, Ward-Master’s '
                         'Sleeping-room',
          'fn-sn-a6-03': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.3, Where should Orderlies '
                         'Sleep?',
          'fn-sn-a6-04': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.4, Where should Orderlies '
                         'Dine?',
          'fn-sn-a6-05': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.5, Should Orderlies be '
                         'brought together?',
          'fn-sn-a6-06': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.6, Should Orderlies have a '
                         'Day-room in Pavilion?',
          'fn-sn-a6-07': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.7, Scullery to each Ward',
          'fn-sn-a6-08': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.8, What should be done in '
                         'the Scullery?',
          'fn-sn-a6-09': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.9, Presses in Ward',
          'fn-sn-a6-10': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.10, Nurse’s Room',
          'fn-sn-a6-11': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.11, Summary',
          'fn-sn-a6-12': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.12, Nurses’ Sleeping '
                         'Quarters',
          'fn-sn-a6-13': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.13, Classification of Cases',
          'fn-sn-a6-14': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.14, Nurses to be called by '
                         'the Names of their Wards',
          'fn-sn-a6-15': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.15, Foul Linen--how to be '
                         'Disposed of',
          'fn-sn-a6-16': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.16, Washing Bandages',
          'fn-sn-a6-17': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.17, Splints--Bandages, '
                         'Lint, &c., where to be kept',
          'fn-sn-a6-18': 'Subsidiary Notes, Addenda, the Pavilion or Lariboisière Plan, VI.18, Classification of Women',
          'fn-sn-m1': 'Subsidiary Notes, Addenda, Mixed Nursing on the Double Pavilion Plan, I',
          'fn-sn-m2': 'Subsidiary Notes, Addenda, Mixed Nursing on the Double Pavilion Plan, II. Nurse’s Room, &c.',
          'fn-sn-m3': 'Subsidiary Notes, Addenda, Mixed Nursing on the Double Pavilion Plan, III. Regulations',
          'fn-sn-h1': 'Subsidiary Notes, Additional Hints as to Pavilion Hospitals, I. Ventilation',
          'fn-sn-h2': 'Subsidiary Notes, Additional Hints as to Pavilion Hospitals, II. Oiled Boards versus Parquets',
          'fn-sn-h3': 'Subsidiary Notes, Additional Hints as to Pavilion Hospitals, III. Cautions in Hospital-Building',
          'fn-sn-contagion': 'Subsidiary Notes, Note on Contagion and Infection',
          'fn-sn-hall': 'Subsidiary Notes, Note on Sir John Hall’s “Observations”',
          'fn-sn-p1': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, I. Wages and '
                      'Prospects of Nurses',
          'fn-sn-p2': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, II. Desirability '
                      'of some further Provision',
          'fn-sn-p3': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, III. Of what '
                      'Nature? 1. With regard to kind',
          'fn-sn-p3-2': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, III.2, With '
                        'regard to persons',
          'fn-sn-p3-3': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, III.3, With '
                        'regard to objects',
          'fn-sn-p3-3a': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, III.3, '
                         'Material objects',
          'fn-sn-p3-3b': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, III.3, '
                         'Sanitary objects',
          'fn-sn-p3-3c': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, III.3, Moral '
                         'objects',
          'fn-sn-p4': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, IV. Rules to be '
                      'followed in giving Assistance',
          'fn-sn-p5': 'Subsidiary Notes, Thoughts Submitted as to an Eventual Nurses’ Provident Fund, V. Prospects of '
                      'eventual Support',
          'fn-sn-census': 'Subsidiary Notes, Note as to the Number of Women employed as Nurses in Great Britain',
          'fn-sn-teaching': 'Subsidiary Notes, Note as to Teaching Nursing',
          'fn-nn-preface': 'Notes on Nursing, Preface',
          'fn-nn-intro': 'Notes on Nursing, Introductory (untitled)',
          'fn-nn-c01': 'Notes on Nursing, Ch. I, Ventilation and Warming',
          'fn-nn-c02': 'Notes on Nursing, Ch. II, Health of Houses',
          'fn-nn-c03': 'Notes on Nursing, Ch. III, Petty Management',
          'fn-nn-c04': 'Notes on Nursing, Ch. IV, Noise',
          'fn-nn-c05': 'Notes on Nursing, Ch. V, Variety',
          'fn-nn-c06': 'Notes on Nursing, Ch. VI, Taking Food',
          'fn-nn-c07': 'Notes on Nursing, Ch. VII, What Food?',
          'fn-nn-c08': 'Notes on Nursing, Ch. VIII, Bed and Bedding',
          'fn-nn-c09': 'Notes on Nursing, Ch. IX, Light',
          'fn-nn-c10': 'Notes on Nursing, Ch. X, Cleanliness of Rooms and Walls',
          'fn-nn-c11': 'Notes on Nursing, Ch. XI, Personal Cleanliness',
          'fn-nn-c12': 'Notes on Nursing, Ch. XII, Chattering Hopes and Advices',
          'fn-nn-c13': 'Notes on Nursing, Ch. XIII, Observation of the Sick',
          'fn-nn-conclusion': 'Notes on Nursing, Conclusion',
          'fn-nn-census': 'Notes on Nursing, Appendix, Note as to the Number of Women employed as Nurses in Great '
                          'Britain',
          'fn-ss-opening': 'Sanitary Statistics of Native Colonial Schools and Hospitals, Opening (untitled)',
          'fn-ss-schools': 'Sanitary Statistics of Native Colonial Schools and Hospitals, Colonial school returns',
          'fn-ss-hospitals': 'Sanitary Statistics of Native Colonial Schools and Hospitals, Colonial hospital returns',
          'fn-ss-results': 'Sanitary Statistics of Native Colonial Schools and Hospitals, Results',
          'fn-li-dedication': 'Introductory Notes on Lying-in Institutions, Dedication (untitled)',
          'fn-li-preface': 'Introductory Notes on Lying-in Institutions, Preface',
          'fn-li-c1-00': 'Introductory Notes on Lying-in Institutions, Ch. I, opening (untitled)',
          'fn-li-c1-01': 'Introductory Notes on Lying-in Institutions, Ch. I, Midwifery Statistics',
          'fn-li-c1-02': 'Introductory Notes on Lying-in Institutions, Ch. I, Normal Death-rate of Lying-in Women in '
                         'England',
          'fn-li-c1-03': 'Introductory Notes on Lying-in Institutions, Ch. I, Normal Mortality among Lying-in Women in '
                         'Different Countries',
          'fn-li-c1-04': 'Introductory Notes on Lying-in Institutions, Ch. I, Objections to the Data',
          'fn-li-c1-05': 'Introductory Notes on Lying-in Institutions, Ch. I, Estimated Approximate Home Death-rate',
          'fn-li-c1-06': 'Introductory Notes on Lying-in Institutions, Ch. I, Death-rates in Lying-in Institutions',
          'fn-li-c1-07': 'Introductory Notes on Lying-in Institutions, Ch. I, Classification of Causes of Mortality in '
                         'Lying-in Institutions',
          'fn-li-c1-08': 'Introductory Notes on Lying-in Institutions, Ch. I, Causes of High Death-rates in Lying-in '
                         'Institutions',
          'fn-li-c1-09': 'Introductory Notes on Lying-in Institutions, Ch. I, Influence of Construction and Management '
                         'of Lying-in Wards on the Death-rate',
          'fn-li-c1-10': 'Introductory Notes on Lying-in Institutions, Ch. I, Results of Improved Lying-in Ward '
                         'Construction',
          'fn-li-c1-11': 'Introductory Notes on Lying-in Institutions, Ch. I, Should Medical Students be Admitted to '
                         'Lying-in Hospital Practice?',
          'fn-li-c1-12': 'Introductory Notes on Lying-in Institutions, Ch. I, Influence of Time Spent in a Lying-in '
                         'Ward on the Death-rate',
          'fn-li-c1-13': 'Introductory Notes on Lying-in Institutions, Ch. I, Effect of Good Management on the Success '
                         'of Lying-in Establishments',
          'fn-li-c1-14': 'Introductory Notes on Lying-in Institutions, Ch. I, Management of Military Lying-in Wards',
          'fn-li-c1-14n': 'Introductory Notes on Lying-in Institutions, Ch. I, Note on altogether disconnecting '
                          'Lying-in Institutions even with the very name of Hospital',
          'fn-li-c1-15': 'Introductory Notes on Lying-in Institutions, Ch. I, Recapitulation',
          'fn-li-c1-16': 'Introductory Notes on Lying-in Institutions, Ch. I, Can the Arrangement and Management of '
                         'Lying-in Institutions be Improved?',
          'fn-li-c2-00': 'Introductory Notes on Lying-in Institutions, Ch. II, Construction and Management of a '
                         'Lying-in Institution and Training School for Midwives and Midwifery Nurses',
          'fn-li-c2-i00': 'Introductory Notes on Lying-in Institutions, Ch. II, I. Construction of a Lying-in '
                          'Institution',
          'fn-li-c2-i01': 'Introductory Notes on Lying-in Institutions, Ch. II, I.1, How many Beds to a Ward?',
          'fn-li-c2-i02': 'Introductory Notes on Lying-in Institutions, Ch. II, I.2, How many Wards to a Floor?',
          'fn-li-c2-i03': 'Introductory Notes on Lying-in Institutions, Ch. II, I.3, How many Floors to a Pavilion '
                          '(hut or cottage)?',
          'fn-li-c2-i04': 'Introductory Notes on Lying-in Institutions, Ch. II, I.4, How much space to the Bed?',
          'fn-li-c2-i05': 'Introductory Notes on Lying-in Institutions, Ch. II, I.5, How many Windows to a Bed?',
          'fn-li-c2-i06': 'Introductory Notes on Lying-in Institutions, Ch. II, I.6, What are healthy Walls and '
                          'Ceilings and Floors?',
          'fn-li-c2-i07': 'Introductory Notes on Lying-in Institutions, Ch. II, I.7, What is a healthy and '
                          'well-lighted Delivery Ward?',
          'fn-li-c2-i08': 'Introductory Notes on Lying-in Institutions, Ch. II, I.8, Scullery, Lavatory, W.C.',
          'fn-li-c2-i09': 'Introductory Notes on Lying-in Institutions, Ch. II, I.9, How to Ventilate Lying-in Wards',
          'fn-li-c2-i10': 'Introductory Notes on Lying-in Institutions, Ch. II, I.10, Furniture, Bedding, Linen',
          'fn-li-c2-i11': 'Introductory Notes on Lying-in Institutions, Ch. II, I.11, Water Supply, Drainage, Washing',
          'fn-li-c2-i12': 'Introductory Notes on Lying-in Institutions, Ch. II, I.12, Medical Officer’s Room and '
                          'Waiting-room',
          'fn-li-c2-i13': 'Introductory Notes on Lying-in Institutions, Ch. II, I.13, Segregation Ward',
          'fn-li-c2-i14': 'Introductory Notes on Lying-in Institutions, Ch. II, I.14, Kitchen',
          'fn-li-c2-site': 'Introductory Notes on Lying-in Institutions, Ch. II, I, Site',
          'fn-li-c2-ii': 'Introductory Notes on Lying-in Institutions, Ch. II, II. Management',
          'fn-li-c2-iii': 'Introductory Notes on Lying-in Institutions, Ch. II, III. Training School for Midwives',
          'fn-li-c2-sketch': 'Introductory Notes on Lying-in Institutions, Ch. II, Description of Sketch-Plans of '
                             'Proposed Institution',
          'fn-li-appendix': 'Introductory Notes on Lying-in Institutions, Appendix, Midwifery as a Career for Educated '
                            'Women',
          'fn-tn-1872': 'To Her Nurses, Address I (London, May 1872)',
          'fn-tn-1873': 'To Her Nurses, Address II (May 23, 1873)',
          'fn-tn-1874': 'To Her Nurses, Address III (July 23, 1874)',
          'fn-tn-1875': 'To Her Nurses, Address IV (London, May 26, 1875)',
          'fn-tn-1876': 'To Her Nurses, Address V (April 28, 1876)',
          'fn-tn-1879': 'To Her Nurses, Address VI (Easter Eve, 1879)',
          'fn-tn-1888': 'To Her Nurses, Address VII (London, May 16, 1888)'}
# The addresses: each title's year must be the year in the unit's date line, its first kept paragraph.
ADDRESS_DATE_LINE = re.compile(r'(?:LONDON, )?_[^_]*(\d{4})[^_]*_[^ ]*(?: .*)?')
# Untitled pieces: their title and locator say "(untitled)", and the printed headings above them are exactly these (the
# half-title over an opening; nothing over the dedication of 1871).
UNTITLED = {'fn-sn-n0': 'SUBSIDIARY NOTES AS TO THE INTRODUCTION OF FEMALE NURSING INTO MILITARY HOSPITALS IN PEACE '
                        'AND IN WAR.',
            'fn-nn-intro': 'NOTES ON NURSING: WHAT IT IS, AND WHAT IT IS NOT.',
            'fn-ss-opening': 'SANITARY STATISTICS OF NATIVE COLONIAL SCHOOLS AND HOSPITALS.',
            'fn-li-dedication': '',
            'fn-li-c1-00': 'NOTES ON LYING-IN INSTITUTIONS.'}
# ───── The statement the build does not share (O73 (a)) ─────
# Unit id: (its first eight words, its last eight words), written from the verified build. Found here in the raw file,
# by this file's own regex (any white space, a note marker, a page marker, a dagger or a sidenote between two words),
# in unit order:
# each unit's first words after the last words of the unit before it, its last words after its first. Compared with the
# first words of the unit's first chunk and the last words of its last.
FIRST_LAST = {'fn-sn-t1': ['1. It would appear desirable to consider that', 'done in earth, as it is in Heaven.'],
              'fn-sn-t2': ['1. The isolation of each head-nurse and her',
                           'Him who turneth all hearts whithersoever He will.'],
              'fn-sn-t3': ['1. If their introduction is eventually commanded by',
                           'of God and of mankind, carried into action.'],
              'fn-sn-t4': ['A very short comparison will here be made',
                           'to them. “(Signed) THOMAS LONGMORE, “_Surgeon 19th Regiment_.”'],
              'fn-sn-t5': ['The Russian nurses, in the opinion of their',
                           'medical and surgical appliances, &c., on the way.'],
              'fn-sn-n0': ['It is, perhaps, advisable first to speak of',
                           'Military Hospitals whether in peace or in war.'],
              'fn-sn-n1': ['No one ought to undertake a matter of', 'and will give his directions through that lady.”'],
              'fn-sn-n2': ['1. Our Nurses were of four sorts. Nuns.',
                           '“(Signed) 173. W. J. NORTHCOTT, “A.W.M., M S.C.”'],
              'fn-sn-n3-1': ['1. In defining the office and duties of',
                             'Principal Medical Officer and the Superintendent-General of Nurses.'],
              'fn-sn-n3-2': ['2. Also, and in the same way, there', 'will often find herself in a false position.'],
              'fn-sn-n3-3': ['3. Now, as to the introduction of Nurses',
                             'should rest with the Governor of the Hospital.'],
              'fn-sn-n4-01': ['As to some miscellaneous considerations, of no small',
                              'Sisters of Mercy, and mostly widows of officers.”'],
              'fn-sn-n4-02': ['2. The nature of the Service and Rules',
                              'Sisters, forming the Staff entirely of secular women.'],
              'fn-sn-n4-03': ['3. In Civil Hospitals there are three distinct',
                              'only attend patients severely ill or severely injured.'],
              'fn-sn-n4-04': ['4. PAY AND RATIONS.--In the great Civil Hospitals',
                              'question of how much is a serious business.'],
              'fn-sn-n4-05': ['5. WASHING.--Except in war-emergencies, this must not be',
                              'will not, if they pay for it themselves.'],
              'fn-sn-n4-06': ['6. CLEANING THEIR OWN ROOMS.--I well foresee sundry',
                              'place. This is a matter requiring some decision.'],
              'fn-sn-n4-07': ['7. Let there be in each ward a', 'and it is much better she should not.'],
              'fn-sn-n4-08': ['8. With regard to the Matrons, though as', 'our utmost, and leave the event to Him.'],
              'fn-sn-n4-09': ['9. As for the Nurses the material must',
                              'reads them aloud: the difference is very great.'],
              'fn-sn-n4-10': ['10. The Colney-Hatch Lunatic Asylum has a diet',
                              'are sent hot and divided from the kitchen.'],
              'fn-sn-n4-11': ['11. It should be distinctly settled by whom',
                              'This whole matter must be referred to men.'],
              'fn-sn-n4-12': ['12. With regard to the question of the',
                              'per cent., the calculation will be as follows:'],
              'fn-sn-n4-13': ['13. FLOORS.--In building a new Hospital or laying',
                              'Orderlies, or Nurses, as the case may be.'],
              'fn-sn-n4-14': ['14. VENTILATION.--The amount of fresh air required for',
                              'imbibe the foul air directly generated, in quiet.'],
              'fn-sn-n4-15': ['15. SPECIAL WARDS.--It may be laid down as',
                              'temperature which appear to be necessary for recovery.'],
              'fn-sn-n4-16': ['16. All salaries and wages of Matrons and',
                              'be remitted and decided on by the Superintendent-General.'],
              'fn-sn-n4-17': ['17. Generally, as to the question of wages',
                              'of each case, as represented by the Superintendent-General.'],
              'fn-sn-n4-18': ['18. Nurses should be selected and appointed by',
                              'different places. Twenty-five cases are not generally enough.'],
              'fn-sn-n4-19': ['19. It would be expedient to take the', 'women are about an Army Hospital the better.'],
              'fn-sn-a1-0': ['1. In considering the Pavilion Plan to be', 'the wards of which they are in charge.'],
              'fn-sn-a1-1': ['1. The Pavilion Plan, while it is incontestably',
                             'cost of labour. And this is perfectly possible.'],
              'fn-sn-a1-2': ['2. The Vincennes modification of the Pavilion plan',
                             'should provide for easy supervision, at unexpected times.'],
              'fn-sn-a1-3': ['3. The more we see of different systems,',
                             'avoided everywhere, most of all in Military Hospitals.'],
              'fn-sn-a1-4': ['4. The more we see of different systems,', 'low gas light in the wards at night.'],
              'fn-sn-a2-1': ['II.--1. Suppose the Lariboisière plan retained, as proposed',
                             'Pavilion, and attend the entrance of the Surgeon.'],
              'fn-sn-a2-2': ['2. Her day might be something like this',
                             'much more easily obtained. Of this more hereafter.'],
              'fn-sn-a2-3': ['3. As to the Nurse’s responsibility for the', 'in view, they are made to do it.'],
              'fn-sn-a2-4': ['4. It is very important to have the', 'cleansed and set aside for next day’s use.'],
              'fn-sn-a3-1': ['III.--1. Sanitary necessities can never be interfered with.',
                             'or bringing in his dinner, something might occur.'],
              'fn-sn-a3-2': ['2. Restraint is again a thing which must',
                             'additional patients--twenty-four or twenty-five are, indeed, too few.'],
              'fn-sn-a4': ['IV. In all Hospitals, let the construction be',
                           'less efficient and far more costly steps afterwards.'],
              'fn-sn-a5': ['V. Let us, by all means, consider as', 'warm and good till she can eat it.'],
              'fn-sn-a6-01': ['VI. Supposing that we serve each Pavilion by',
                              'Nurse’s day-room should be on the ground floor.'],
              'fn-sn-a6-02': ['2. The Ward-Master should sleep in his room',
                              'Nurses’ and Ward-Masters’ rooms would be materially diminished.'],
              'fn-sn-a6-03': ['3. I think, but am not sure, that', 'take quite their own way, as to this.'],
              'fn-sn-a6-04': ['4. I think the Orderlies had better have', 'than the ward servants go to their meals.'],
              'fn-sn-a6-05': ['5. In the case of Civil Hospitals served', 'be too much at home in their wards.'],
              'fn-sn-a6-06': ['6. If the Orderlies do not sleep in', 'the Pavilion they should not have a day-room.'],
              'fn-sn-a6-07': ['7. To each ward should be attached a', 'keep the scullery for the Nurse and Orderlies.'],
              'fn-sn-a6-08': ['8. From this scullery let the Nurse get',
                              'requires an extra mess in dressing or cleaning.'],
              'fn-sn-a6-09': ['9. A regular store closet is hardly desirable.',
                              'Vienna a tray attends each Surgeon, without basins.'],
              'fn-sn-a6-10': ['10. It is important to have the Nurse’s',
                              'This whole section is both ugly and important.'],
              'fn-sn-a6-11': ['11. To sum up. I think it would', 'be the Ward-Master’s room; _vice_ the Nurse’s room.'],
              'fn-sn-a6-12': ['12. Nurses’ quarters, if we are driven to', 'would be in all ways a worse plan.'],
              'fn-sn-a6-13': ['13. Endeavour, if possible, to obtain a classification',
                              'of the Pavilions to be served by Nurses.'],
              'fn-sn-a6-14': ['14. It will be found excellent in many',
                              'smaller London Hospitals, works excellently, in many ways.'],
              'fn-sn-a6-15': ['15. Arrangements should be made that foul linen',
                              'always is that--and is preferable to a closet.'],
              'fn-sn-a6-16': ['16. Washing bandages, a very important thing. Shall',
                              'the Nurse must see well to the matter.'],
              'fn-sn-a6-17': ['17. It would depend upon what sort of', 'and to adhere to the surface and edges.'],
              'fn-sn-a6-18': ['18. It is essential to have as few', 'be one giving many useful hints for us.'],
              'fn-sn-m1': ['I. After much anxious thought, re-consideration of all',
                           'answered, that they are to _nurse each other_!'],
              'fn-sn-m2': ['It is essential that between every two wards,',
                           'Nurse, and each ward served by three Orderlies.'],
              'fn-sn-m3': ['1. Proper military and medical advice should be',
                           'writing what I had rather not have written.'],
              'fn-sn-h1': ['The question of ventilation is so all-important, so',
                           'generally closed, and the smell is very offensive.'],
              'fn-sn-h2': ['1. They have in common the superiority over',
                           'are much more easily cleaned than on parquets.'],
              'fn-sn-h3': ['1. Wherever practicable build the hospital on arches;',
                           'above and below, or by some similar expedient.'],
              'fn-sn-contagion': ['There are no words in regard to which',
                                  'not quarantines are the real safe-guards of nations.”'],
              'fn-sn-hall': ['I have just seen a paper by Sir', 'by the number of Nurses, is simply absurd.'],
              'fn-sn-p1': ['1. The nurses of the great London hospitals',
                           'of the nurses of the non-endowed London hospitals.'],
              'fn-sn-p2': ['1. It may be safely taken for granted',
                           'their age, dependent upon these habits, would produce.'],
              'fn-sn-p3': ['There are three kinds of possible assistance. First.',
                           'their unassisted savings a provision for their age.'],
              'fn-sn-p3-2': ['Shall the Fund be open exclusively to nurses',
                             'very appearance of disfavour to other nursing institutions.'],
              'fn-sn-p3-3': ['Shall the objects be Material? Sanitary? Moral? Or',
                             'in favour of attempting to combine the three.'],
              'fn-sn-p3-3a': ['The benefit and provident societies embrace many objects:',
                              'the hospital; and discipline means a great deal.'],
              'fn-sn-p3-3b': ['A good many nurses enter hospital service who',
                              'point. Believe me, all these things are important.'],
              'fn-sn-p3-3c': ['The most difficult part of a difficult thing,', 'to me, it would be well worth trying.'],
              'fn-sn-p4': ['Lastly. With regard to rules to be followed',
                           'by whatever name the equivalent may be termed.'],
              'fn-sn-p5': ['1. I believe that many head-nurses would thoroughly',
                           'men long conversant with business. _January 23, 1858._'],
              'fn-sn-census': ['To show the importance of an Institute for',
                               'of health, would be a great national work.'],
              'fn-sn-teaching': ['There is, at Madras, an Institution called the',
                                 'well if all women underwent a similar training.'],
              'fn-nn-preface': ['The following notes are by no means intended',
                                'purpose I venture to give her some hints.'],
              'fn-nn-intro': ['Shall we begin by taking it as a', 'know when the wind is in the east.'],
              'fn-nn-c01': ['The very first canon of nursing, the first',
                            'fresh air. That would be a useful invention.'],
              'fn-nn-c02': ['There are five essential points in securing the',
                            'child would be more likely to escape altogether?'],
              'fn-nn-c03': ['All the results of good nursing, as detailed',
                            'usual, and that one shall never be missed.'],
              'fn-nn-c04': ['Unnecessary noise, or noise that creates an expectation',
                            'will do anything for such cases without quiet.'],
              'fn-nn-c05': ['To any but an old nurse, or an', 'employment (as one cause) produces in the sick.'],
              'fn-nn-c06': ['Every careful observer of the sick will agree',
                            'comfort and even to his willingness for food.'],
              'fn-nn-c07': ['I will mention one or two of the', 'the bulk which he is able to swallow.'],
              'fn-nn-c08': ['A few words upon bedsteads and bedding; and',
                            'often prevents their getting any sound sleep whatever.'],
              'fn-nn-c09': ['It is the unqualified result of all my', 'saw lying with their faces towards the wall.'],
              'fn-nn-c10': ['It cannot be necessary to tell a nurse', 'herself; culpable, if in regard to her sick.'],
              'fn-nn-c11': ['In almost all diseases, the function of the',
                            'other points of view than that of cleanliness.'],
              'fn-nn-c12': ['The sick man to his advisers. "My advisers!',
                            'able to give them real interests, not gossip.'],
              'fn-nn-c13': ['There is no more silly or universal question', 'only person who could act in the matter.'],
              'fn-nn-conclusion': ['The whole of the preceding remarks apply even',
                                   'our own Mrs. Fry have said to this?'],
              'fn-nn-census': ['25,466 were returned, at the census of 1851,', 'what may be called the theory of it?'],
              'fn-ss-opening': ['If it is said on reading this paper,',
                                'who had never hitherto been brought under education.'],
              'fn-ss-schools': ['It appeared of great importance to ascertain, if',
                                'must always include physical training and useful work.”'],
              'fn-ss-hospitals': ['Besides this statistical inquiry into the condition of',
                                  'per cent. admissions and no deaths for women.'],
              'fn-ss-results': ['These are the statistical results of this inquiry.',
                                'common one, and so should be the remedy.'],
              'fn-li-dedication': ['If I may dedicate, without ‘permission,’ these small',
                                   'respectable women, and have a character to lose’?'],
              'fn-li-preface': ['In the year 1862 the Committee of the',
                                'whose names will appear in the following pages.'],
              'fn-li-c1-00': ['The first step to be taken in the', 'more difficulty and far less chance of success.'],
              'fn-li-c1-01': ['It must be admitted, at the very outset',
                              'mortality due to childbirth in various European countries.'],
              'fn-li-c1-02': ['In the Registrar-General’s Thirtieth Annual Report, 1867, there',
                              'public health improvements both in town and country.'],
              'fn-li-c1-03': ['The next step in the enquiry is to',
                              'heart disease, 2 from pneumonia, 1 from exhaustion.'],
              'fn-li-c1-04': ['The value of the Registrar-General’s results, and of',
                              '1 per 1,000 was due to puerperal fever.'],
              'fn-li-c1-05': ['In estimating the probable accuracy of statistical data',
                              'of comparison with the death-rates in lying-in hospitals.'],
              'fn-li-c1-06': ['We shall next show approximately what are the', '1,000. In 1863 it was 70·3 per 1,000.'],
              'fn-li-c1-07': ['The next thing is to endeavour to show',
                              'are the immediate causes of these excessive death-rates?'],
              'fn-li-c1-08': ['The determining causes of these death-rates need to',
                              'not one which can be altered or reversed?'],
              'fn-li-c1-09': ['Before, however, surrendering entirely the principle of special',
                              'parts of the hospital to the midwifery wards.'],
              'fn-li-c1-10': ['A few instances of improved lying-in ward construction,',
                              'arrive at the consideration of an elementary point:—'],
              'fn-li-c1-11': ['This is a very grave question. Medical students',
                              'of our midwives’ school in King’s College Hospital?'],
              'fn-li-c1-12': ['This very important element in the question of',
                              'of management, which is next to be considered.'],
              'fn-li-c1-13': ['The most important experience which can be had',
                              'on ventilation, cleanliness, and frequent change of bedding.'],
              'fn-li-c1-14': ['The lying-in arrangements provided for soldiers’ wives are',
                              'lying-in women, as such accommodation should always be.'],
              'fn-li-c1-14n': ['_Note._—There is another reason, though it may be',
                               'would mean 2,000 deliveries, 2,000 births—[and—how many deaths?]'],
              'fn-li-c1-15': ['In summing up the evidence regarding excessive mortality',
                              'future for this arrangement among the destitute poor.'],
              'fn-li-c1-16': ['Must we, then, surrender the principle of lying-in',
                              'for this purpose, we must pay for it.'],
              'fn-li-c2-00': ['To apply all this experience to the construction',
                              'afford the means of registering the required information.'],
              'fn-li-c2-i00': ['What then, first, should be the principles of',
                               'opportunity of training for the pupil midwives? And,'],
              'fn-li-c2-i01': ['Not more than four. Or single-bed wards might',
                               'between a lying-in institution and a general hospital.'],
              'fn-li-c2-i02': ['Only one four-bed ward, or four one-bed wards',
                               'ward, or four one-bed wards in a group.'],
              'fn-li-c2-i03': ['Two, at most. In every alternate pavilion better',
                               'given, with all its cost and administrative difficulties.'],
              'fn-li-c2-i04': ['The _minimum_ of ward cubic space for a', 'space of not less than 2,400 cubic feet.'],
              'fn-li-c2-i05': ['One at least to each bed. Two beds', 'five feet of passage room on either side.'],
              'fn-li-c2-i06': ['Oak floors, polished; furniture also; impervious glazed walls',
                               'like, must frequently be spilt on the floor.'],
              'fn-li-c2-i07': ['There must be two separate delivery wards for',
                               'not less than 2,100 cubic feet of contents.'],
              'fn-li-c2-i08': ['The necessary consumption of hot and cold water',
                               'as being by far the safest and cleanest.'],
              'fn-li-c2-i09': ['The best ventilation is from opposite windows. Each',
                               'must be added to complete the natural ventilation.'],
              'fn-li-c2-i10': ['As little ward furniture as possible. As much',
                               'must of course be kept dry and aired.'],
              'fn-li-c2-i11': ['Unlimited hot and cold water supply, day and',
                               'immediately putting in water soiled linen, are necessary.'],
              'fn-li-c2-i12': ['No dispensary, especially no dispenser, is needed in',
                               'in the medical officer’s room or the waiting-room.'],
              'fn-li-c2-i13': ['A ward is unfortunately necessary, completely isolated, where',
                               'room, and a provision of sink, slop-sink, &c.'],
              'fn-li-c2-i14': ['The kitchen should be well placed, conveniently near,',
                               'by a neck of passage and intermediate offices.'],
              'fn-li-c2-site': ['The site of a lying-in institution must be',
                                'in the lying-in wards, but in separate accommodation.'],
              'fn-li-c2-ii': ['Construction, however, in a lying-in institution, holds only',
                              'mattress of course being protected by Macintosh sheeting.'],
              'fn-li-c2-iii': ['The few words which will here be added',
                               'necessary training, either in-door or outdoor, at all.'],
              'fn-li-c2-sketch': ['I know of no single building which requires',
                                  'be training accommodation and facilities for 30 pupils.'],
              'fn-li-appendix': ['MY DEAR SISTERS (or rather, Chers et très-honorés',
                                 'often wish to be always, attended by them.'],
              'fn-tn-1872': ['LONDON, _May, 1872_. For us who Nurse, our',
                             'name that is above every other,” FLORENCE NIGHTINGALE.'],
              'fn-tn-1873': ['_May 23, 1873._ MY DEAR FRIENDS,--Another year has',
                             'effort to _press forwards_--may be ours. FLORENCE NIGHTINGALE.'],
              'fn-tn-1874': ['_July 23rd, 1874._ Another year has passed over', 'for God and have God for our object.'],
              'fn-tn-1875': ['LONDON, _May 26, 1875_. MY DEAR FRIENDS,--This year',
                             'owe everything we have and are. F. N.'],
              'fn-tn-1876': ['_April 28, 1876._ MY DEAR FRIENDS,--Again another year',
                             'morn than ours”--that 17th of April. FLORENCE NIGHTINGALE.'],
              'fn-tn-1879': ['_Easter Eve, 1879_, 6 A.M. MY DEAR FRIENDS,--I',
                             'it, even in my old age. FLORENCE NIGHTINGALE.'],
              'fn-tn-1888': ['LONDON, _May 16, 1888_. MY DEAR FRIENDS,--Here, one',
                             'from your ever faithful old comrade, FLORENCE NIGHTINGALE.']}
RAW_GAP = r'(?:\s|\[\d+\]|\{\d+\}|†|\[Sidenote:[^\]]*\])+'
# The section lines, unit by unit, in order: a literal of this file's own (round 2's R3), never acquire.py's
# SECTION_LINES, the list the build joins with, nor the strip report.
SECTION_LINES = {
    'fn-sn-n4-17': ['GENERAL PRINCIPLES AS TO WAGES AND PENSIONS.', 'APPLICATIONS OF THE FOREGOING PRINCIPLES.'],
    'fn-sn-m1': ['_Orderlies._', '_Night-duty of Orderlies._', 'SCHEME FOR THREE ORDERLIES A. B. C. SERVING WARD X.',
                 '_Per contrà._'],
    'fn-li-c2-i03': ['_How many Beds to a Pavilion or Hut?_', '_How many Pavilions or Huts to a Lying-in Institution?_'],
    'fn-li-c2-i04': ['_The Delivery Ward._'],
    'fn-li-c2-sketch': ['PLAN III.', 'PLAN IV.', 'PLAN V.'],
    'fn-tn-1872': ['II', 'III', 'IV'], 'fn-tn-1873': ['II', 'III', 'IV'], 'fn-tn-1874': ['II', 'III'], 'fn-tn-1876': ['I'],
}
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')
MIN_CHUNK_WORDS = 5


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


def runin_by_shape(text):
    """The section lines of a unit, by this file's own reading: the first line of every paragraph that has more than one
    line (rendering flattens every printed paragraph to one line; only a section join adds a line break)."""
    return [p.split('\n', 1)[0] for p in text.split('\n\n') if '\n' in p]


def pinned_lines(uid, text):
    """Each pinned section line, in order, opening a paragraph, its body on the next line, found by this file's own
    search: [(line, start, end)]. Raises, naming the unit, when a pinned line is not found once."""
    out = []
    for line in SECTION_LINES.get(uid, []):
        hits = [m for m in re.finditer(r'(?:^|(?<=\n\n))' + re.escape(line) + r'\n(?=\S)', text)]
        require(len(hits) == 1, f'{uid}: section_lines: pinned line found {len(hits)} times opening a paragraph: {line!r}')
        out.append((line, hits[0].start(), hits[0].end() - 1))
    return out


def protection_check(uid, text, record, protected, ends):
    """The protected set equals what the pinned list and this file's shape reading give, line for line; no chunk ends (at
    `ends`, the offsets where a chunk other than the last ends) on or inside a section line."""
    pinned = pinned_lines(uid, text)
    by_shape = Counter(runin_by_shape(text))
    require(Counter(record['run_in_titles']) == by_shape, f'{uid}: run_in_titles: the strip report differs from the '
            f'section lines read by shape: missing {sorted(by_shape - Counter(record["run_in_titles"]))[:3]}, extra '
            f'{sorted(Counter(record["run_in_titles"]) - by_shape)[:3]}')
    require(Counter(protected.lines) == by_shape, f'{uid}: run_in_titles: protected lines differ from the shape reading')
    require(Counter(line for line, _, _ in pinned) == by_shape, f'{uid}: section_lines: the pinned list differs from the '
            f'shape reading')
    for e in ends:
        for line, a, b in pinned:
            require(not a < e <= b, f'{uid}: a chunk ends at offset {e}, on or inside {line[:60]!r}')


def _heading_form(s):
    return ' '.join(re.sub(r'\[\d+\]|\[Sidenote:|\]', ' ', s.replace('_', ' ')).upper().replace('‐', '-').split())


def third_statement_check(uid, text, record):
    """The literals above, which the build never reads: per-unit counts, shapes over every paragraph, heading words."""
    want = PROTECTED_COUNTS.get(uid, 0)
    for where, k in (('shape', len(runin_by_shape(text))), ('strip report', len(record['run_in_titles']))):
        require(k == want, f'{uid}: run_in_titles: {k} in the {where}, not the {want} the third statement pins')
    standing = [p for p in text.split('\n\n') if '\n' not in p and len(p.split()) <= TITLE_SHAPE_WORDS
                and TITLE_SHAPE.fullmatch(p)]
    require(standing == STANDING.get(uid, []), f'{uid}: run_in_titles: title-shaped lines standing alone {standing}, not '
            f'the pinned {STANDING.get(uid, [])}')
    for para in text.split('\n\n'):
        if '\n' in para:
            line, body = para.split('\n', 1)
            require(RUNIN_BODY_SHAPE.match(body) is not None and '\n' not in body,
                    f'{uid}: run_in_titles: a section line out of shape: {para[:80]!r}')
    require(record['title'] == TITLES[uid], f'{uid}: title {record["title"]!r} is not the pinned {TITLES[uid]!r}')
    if uid.startswith('fn-tn-'):
        m = ADDRESS_DATE_LINE.fullmatch(text.split('\n\n', 1)[0])
        require(m is not None and m[1] == UNITS[uid] and f'{UNITS[uid]})' in record['title'],
                f'{uid}: the title\'s year differs from the date line {text.split(chr(10), 1)[0]!r}')
    if uid in UNTITLED:
        require('(untitled)' in record['title'] and '(untitled)' in record['locator'], f'{uid}: untitled: not said')
        require(_heading_form(' '.join(record['headings'])) == UNTITLED[uid], f'{uid}: untitled: printed headings '
                f'{record["headings"]!r}')
        return
    for phrase in HEADING_WORDS[uid]:
        pat = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        # A piece opening with its run-in title (the titled note of 1871) has no printed heading: its first paragraph.
        printed = ' '.join(record['headings']) or text.split('\n\n', 1)[0][:40]
        for where, s in (('title', record['title']), ('locator', record['locator']), ('printed headings', printed)):
            require(pat.search(_heading_form(s)), f'{uid}: heading words: {phrase!r} not in its {where}: {s!r}')


def raw_statement(raw, uids):
    """O73 (a): each unit's first and last eight words found in the raw text, in unit order. Returns nothing."""
    pos = 0
    for uid in uids:
        first, last = FIRST_LAST[uid]
        found = []
        for words8 in (first, last):  # the last words searched from the first words' start: a short unit's overlap
            pattern = re.compile(RAW_GAP.join(re.escape(w) for w in words8.split()))
            m = pattern.search(raw, pos)
            require(m is not None, f'{uid}: raw statement: {words8!r} not found in the raw text after offset {pos}')
            found.append(m)
            pos = m.start()
        require(found[0].start() <= found[1].start() and found[0].end() <= found[1].end(),
                f'{uid}: raw statement: last words before first words')
        pos = found[1].end()


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'florence_nightingale', 'Manifest figure mismatch')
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
    runin_digests = {}
    for (n, name), prov in zip(SOURCES, provenance):
        raw_bytes = (BASE / f'data/raw/pg{n}.txt').read_bytes()
        require(sha(raw_bytes) == prov['sha256'], f'{name}: raw file differs from its Manifest pin')
        raw_text = raw_bytes.decode('utf-8').replace('\r\n', '\n')
        clean_bytes = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(clean_bytes)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(clean_bytes), f'{name}: hash mismatch')
        units = list(parse_units(clean_bytes.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in sr['units']] == [k for k in UNITS if k in meta],
                f'{name}: unit order or count')
        raw_statement(raw_text, [u[0] for u in units])
        lines_by_shape = [line for _, _, text in units for line in runin_by_shape(text)]
        runin_digests[name] = sha('\n'.join(lines_by_shape).encode('utf-8'))
        require(runin_digests[name] == RUNIN_SHA[name], f'{name}: section lines differ from the verified build '
                f'({len(lines_by_shape)} lines, SHA-256 {runin_digests[name]})')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and label.startswith(u['work'] + ', '), f'{uid}: unit label')
            require(u['date'] == dating['date'] == UNITS[uid] == LOCATOR_YEAR.search(u['locator'])[1]
                    and dating['date_precision'] == 'year' and dating['date_label'] == UNITS[uid]
                    and dating['basis'] == u['basis'],
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            require(locator == f'{work} ({UNITS[uid]}), {label[len(work) + 2:]}', f'{uid}: locator shape')
            protected = Protected(lines=frozenset(u['run_in_titles']))
            require(len(protected.lines) == len(u['run_in_titles']), f'{uid}: a protected text listed twice')
            protected_counts['run_in_titles'] += len(protected.lines)
            pieces = split_section(text, maximum, abbreviations, initials=True, protected=protected)
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            ends, at = [], 0
            for piece in pieces[:-1]:
                at = text.index(piece, at) + len(piece)
                ends.append(at)
            protection_check(uid, text, u, protected, ends)
            third_statement_check(uid, text, u)
            first, last = FIRST_LAST[uid]
            require(' '.join(pieces[0].split()[:8]) == first and ' '.join(pieces[-1].split()[-8:]) == last,
                    f'{uid}: the chunks\' first or last words differ from the raw statement')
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
                require(MIN_CHUNK_WORDS <= count <= maximum, f'{cid}: word count {count}')
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work,
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=locator, text=piece, word_count=count, title=label,
                                   date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=None, source=n, source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == list(UNITS) and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    for work in dict.fromkeys(c['work'] for c in chunks):
        subset = [c for c in chunks if c['work'] == work]
        per_work[work] = dict(chunk_count=len(subset), units=len({c['book'] for c in subset}),
                              words=sum(c['word_count'] for c in subset), word_counts=word_stats(subset))
    # No chunk may be a heading on its own: every stripped heading and sidenote heading, and each of its lines.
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
                  title_check_passed=True, raw_statement_passed=True, nonparagraph_splits=cuts,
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
