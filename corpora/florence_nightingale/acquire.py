"""Verify Florence Nightingale's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/florence_nightingale/acquire.py

Reads data/raw/pg{52877,17366,52653,73878,49732}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt and
data/strip_report.json. No network access, no model calls.

pg52877 Subsidiary Notes as to the Introduction of Female Nursing into Military Hospitals (Harrison, 1858), its three
        parts: Thoughts Submitted by Order, the Subsidiary Notes with their Addenda, Additional Hints and two Notes, and
        Thoughts Submitted as to an Eventual Nurses' Provident Fund with its Note as to Teaching Nursing; the transcriber's
        note, title page, contents, Digest, the plan and key, the Bethanien note, the census note and tables, the Madras
        syllabus, every table and list of numbers, sidenote, note and printer's line stripped.
pg17366 Notes on Nursing (Harrison, 1859): the Preface, the untitled opening, Chapters I-XIII and the Conclusion; the
        producer's line, title page, contents, Appendix (tables and census note), footnotes, the five NOTE.-- blocks,
        every sidenote, printer's line and advertisements stripped.
pg52653 Sanitary Statistics of Native Colonial Schools and Hospitals (1863): the paper; the title page, page markers,
        sidenotes, dagger notes, asterisk lines, Appendix I (tables), Appendix II (others' returns and letters),
        printer's line and transcriber's notes stripped.
pg73878 Introductory Notes on Lying-in Institutions (Longmans, 1871): the dedication, Preface, Chapters I and II and the
        Appendix; title pages, contents, list of plans, every table, plan, caption and key, footnote, the publisher's
        list and transcriber's notes stripped.
pg49732 Florence Nightingale to Her Nurses (ed. Rosalind Nash, 1914): the seven addresses; the title pages, Nash's
        Preface, every note, printer's line and transcriber's corrections stripped.

Every note is stripped, marker and body (rule 2). Every span is located by an audited literal context (`unique` within
the envelope), or found by shape and pinned by count; never by line number. Headings are stripped and carried in unit
titles and locators; minor subheads and the addresses' section numerals stay in the text as the first line of their
section (rule 3). The kit's guards run on every file; their regions are found apart from the ledger.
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

BASE = Path('corpora/florence_nightingale')
SN, NN, SS, LI, TN = 52877, 17366, 52653, 73878, 49732
ORDER = (SN, NN, SS, LI, TN)
SHA = {SN: '58045984c38d340eb41763612afc6adf0f3a6acaf4740de5e870b164ee65e880',
       NN: 'bc872033339f948fc18967501b7a96b81c33a5bb5487b65dd85dc79a0586fa8e',
       SS: '924b6dc4082d8238a808b8aec98bbc9033294613beb5310ff00f907f6d43e360',
       LI: '5f7d46d270385096410d7717695c134c3aa8b93edbc2630bd86120591999efc6',
       TN: '1a6a9d5653865aee8bf7b9331d0460a6dcf371ad7c92c169d10f9a91ed924544'}
BYTES = {SN: 447587, NN: 286160, SS: 404160, LI: 275992, TN: 200797}
NAME = {SN: 'subsidiary_notes', NN: 'notes_on_nursing', SS: 'sanitary_statistics', LI: 'lying_in_institutions',
        TN: 'to_her_nurses'}
WORK = {SN: 'Subsidiary Notes', NN: 'Notes on Nursing', SS: 'Sanitary Statistics of Native Colonial Schools and Hospitals',
        LI: 'Introductory Notes on Lying-in Institutions', TN: 'To Her Nurses'}
EDITION = {SN: 'London, printed by Harrison and Sons, 1858 (the title page: "Presented by request to the Secretary of '
               'State for War")',
           NN: 'London, Harrison, 59, Pall Mall, bookseller to the Queen (the first edition, December 1859; the file '
               'prints no year)',
           SS: 'London, 1863 (the title page: M.D.CCC.LXIII.); printed by George E. Eyre and William Spottiswoode',
           LI: 'London, Longmans, Green, and Co., 1871',
           TN: 'London, Macmillan and Co., 1914, a selection edited by Rosalind Nash'}

# ───────────────────────── Unit dates (rules 13, O58) ─────────────────────────
BASIS = {
    'sn': 'Printed for the Secretary of State for War in 1858 (the title page), marked "Private and Confidential"; its '
          'Provident Fund paper is dated January 23, 1858.',
    'nn': 'First published by Harrison, London, in December 1859 (copies dated 1860); dated 1859, the year of '
          'publication.',
    'ss': 'Printed in London, 1863 (the title page).',
    'li': 'First published by Longmans, Green, and Co., 1871 (the title page).',
    'tn-1872': 'An address to the probationers and nurses of the Nightingale School, dated "London, May, 1872"; '
               'privately printed for the nurses, first published in this selection, 1914; dated as written (O58).',
    'tn-1873': 'An address dated "May 23, 1873"; privately printed for the nurses, first published in this selection, '
               '1914; dated as written (O58).',
    'tn-1874': 'An address dated "July 23rd, 1874"; privately printed for the nurses, first published in this '
               'selection, 1914; dated as written (O58).',
    'tn-1875': 'An address dated "London, May 26, 1875"; privately printed for the nurses, first published in this '
               'selection, 1914; dated as written (O58).',
    'tn-1876': 'An address dated "April 28, 1876"; privately printed for the nurses, first published in this '
               'selection, 1914; dated as written (O58).',
    'tn-1879': 'An address dated "Easter Eve, 1879, 6 A.M."; privately printed for the nurses, first published in this '
               'selection, 1914; dated as written (O58).',
    'tn-1888': 'An address dated "London, May 16, 1888"; privately printed for the nurses, first published in this '
               'selection, 1914; dated as written (O58).',
}

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal or None): from the start literal's first character to the end literal's last,
# or to the last non-space before the envelope's end; the start unique in the envelope, the end unique from the start
# onward. Tables and lists of numbers (rule 5) are strips here too, each with its caption and the note printed under it.
STRIPS = {
    SN: [
        ('transcribers_note', 'Transcriber’s Note\n\n\nWords in italics', 'easier to read\non small screens.'),
        ('title_page', 'SUBSIDIARY NOTES\n\n  AS TO THE', 'ST. MARTIN’S LANE, W.C.\n  1858.'),
        ('contents', 'CONTENTS.\n\n\n', 'Note as to Teaching Nursing                                   22, 23'),
        ('illustration_list', 'ILLUSTRATION.\n', 'Plan of the Lariboisière Hospital at Paris                     p. 63'),
        # The Digest, the edition's summary, stripped in doubt (rule 15; the brief), with the asterisk line closing it.
        ('digest', 'DIGEST.\n', 'Institution at Madras    22, 23\n\n         *       *       *       *       *'),
        ('notes_section', 'FOOTNOTES:\n\n[1] According', 'accompanied by Sisters.'),
        # Staffing displays set in her sentences, the cost calculation of IV.12 (11.), the wage table with its caption
        # "Example.", the rota of watchers, the night-nursing proportions (rule 5; the brief).
        ('table', '1 Head Nurse--Female.', '1 Head Nurse--Female.\n          3 Orderlies.'),
        ('table', '½ Head-Nurse--Female.', '3 Orderlies.'),
        ('table', '2 are on from 9 to 2, A. M.', '2  ″      ″   2 to 8.'),
        ('table', 'PATIENTS.              ATTENDANTS.', '{ 1 Helper.'),
        ('table', '1 Head Nurse,\n', '4 Orderlies.'),
        ('table', '1 Female Head Nurse }  to   { 50 Patients, in (say)', '6 Orderlies         }       {  6 Netley Wards;'),
        # IV.12 (11.), the cost calculation (P10-F27_04, ruling 1): her sentences kept; only its sums and columns
        # stripped, the Aldershot row and its marker [14] with them.
        ('table', 'Wards with 9 beds   = £427,775', '                                       £119,000'),
        ('table', 'For each ward of 25 sick, 3 Orderlies, at £1,650 = £4,950', 'For each ward of 25 sick, 3 Orderlies, at £1,650 = £4,950'),
        ('table', '825\n                                                    -------', '----              =       £231\n                              25'),
        ('table', 'Wards with 9 beds                          £427,775', 'Saving from abandoning Netley =                 £77,775'),
        ('table', 'Netley                                           £427,775', 'Difference of cost in favour of Aldershot     £163,775'),
        ('table', 'Small wards, 2 Orderlies and a third of a Nurse,', 'Saving in giving it up                      £39,000'),
        ('table', 'Example.\n\n        COMPLETED YEARS', '60        30           50   ·7   35'),
        ('table', 'A Sister watches in the female medical wards              }', '″              surgical wards and boys’ ward}'),
        ('table', 'General Hospital, Fort Pitt    {Medical Division     5', 'Garrison Hospital                                    2'),
        # The Bethanien cleaning regulation, a note under its own heading (rules 2, 7, 15).
        ('separate_note', 'NOTE.\n\n_Mode of Cleaning Ward and Room Floors at Bethanien, Berlin._',
         'cloths can be steeped in the same pail.]'),
        ('notes_section', 'FOOTNOTES:\n\n[2] As little', 'had been refused by other\nFrench authorities.'),
        ('printer', 'LONDON:\n  PRINTED BY HARRISON AND SONS,\n  ST. MARTIN’S LANE, W.C.', 'ST. MARTIN’S LANE, W.C.'),
        # The Provident Fund's list of its sections, and the outline under its section III (rules 3, 9, 15).
        ('contents', 'I. WAGES AND PROSPECTS OF NURSES.\n\nII. DESIRABILITY OF SOME FURTHER PROVISION.',
         'IV. SUGGESTIONS AS TO THE RULES TO BE FOLLOWED.\n\nV. PROSPECTS OF EVENTUAL SUPPORT.'),
        ('outline', '1. With regard to kind?\n             2.      ″         persons?', '3.      ″         objects?'),
        # The census note's tables (P10-F27_04, ruling 2): its prose is kept as unit fn-sn-census.
        ('table', 'TABLES OF AGE AND DISTRIBUTION.', '| Monmouth and Wales.        |    343   |     614  |'),
        # The Madras Asylum's syllabus, standing apart under its own heading (rule 7).
        ('syllabus', '_Course of Instruction for the Class of Sick Nurses, at the Military', '″   apply Bandages.'),
        ('notes_section', 'FOOTNOTES:\n\n[21]', None)],
    NN: [
        ('producer_line', 'Produced by Jonathan Ingram, Susan Skinner and the Online', 'by The Internet Archive/Canadian Libraries)'),
        ('title_page', 'NOTES ON NURSING:\n\nWHAT IT IS, AND WHAT IT IS NOT.\n\nBY',
         "PRINTED BY HARRISON AND SONS,\n\nST. MARTIN'S LANE, W.C."),
        ('contents', 'TABLE OF CONTENTS.', 'APPENDIX                                                              77'),
        # The Appendix's Tables A and B with the transcriber's note on them (rule 5); the census note's prose, which
        # differs in words from 52877's, is kept as unit fn-nn-census (P10-F27_04, ruling 2).
        ('table', "[Transcriber's Note: The tables below", '11th Division. Monmouth and Wales.             |       343    |      614  |\n'
                                                       '-----------------------------------------------+--------------+-----------+'),
        ('notes_section', 'FOOTNOTES\n\n[1]', 'between 5 and 20 years of age.'),
        # The printer's line, Harrison's advertisements and the transcriber's notes on them, to the envelope's end.
        ('back_matter', "PRINTED BY HARRISON AND SONS,\nST. MARTIN'S LANE, W.C.", None)],
    SS: [
        ('title_page', 'SANITARY STATISTICS\n\nOF\n\nNATIVE COLONIAL', 'M.D.CCC.LXIII.'),
        # Appendix I: the tables A-Y with their notes (rule 5); its last page marker with it.
        ('appendix_i', 'APPENDIX I.\n', '{54}'),
        # Appendix II: returns and letters of colonial officers, each signed (rule 7).
        ('appendix_ii', 'APPENDIX II.\n', 'Wellington,\n 15 June 1850.'),
        ('printer', 'LONDON\n\n Printed by GEORGE E. EYRE', 'Printers to the Queen’s most Excellent Majesty.'),
        ('transcribers_note', 'TRANSCRIBER’S NOTE\n\nScanned page images', None)],
    LI: [
        ('title_page', 'LYING-IN INSTITUTIONS.\n\n\n\n\n                           LONDON: PRINTED BY',
         'LONGMANS, GREEN, AND CO.\n\n                                 1871.'),
        ('table', '_Midwifery Statistics, King’s College Hospital._',
         '└─────┴──────────┴─────┴──────────────┴────────────────┴───────┴───────────┘'),
        ('contents', 'CONTENTS.\n', 'APPENDIX: MIDWIFERY AS A CAREER FOR EDUCATED WOMEN                  105'),
        ('plan_list', 'LIST OF PLANS.', 'WITH TRAINING SCHOOL FOR 30 PUPIL MIDWIVES       „            104'),
        ('table', 'TABLE I.—_Mortality after Childbirth in England, 1867_\n            (_Registrar-General’s Thirtieth',
         '└────────┴──────────┴─────────┴─────────┴───────────┴────────┴────────┘'),
        ('table', 'Accidents of childbirth                  3 per 1,000', 'Total                                  5·1  „    „'),
        ('table', 'Accidents of childbirth          3·22 per 1,000', 'Total, exclusive of other deaths 4·83  „    „'),
        ('table', '_Deaths from Accidents of Childbirth and Puerperal Diseases._',
         'Ditto, 11 large towns, 1,402,304 deliveries       4·9  „   „'),
        ('table', 'TABLE II.—_Table Showing the Mortality per Thousand after Delivery from',
         '└────────────────────────────────────┴──────────┴──────────┴──────────┘'),
        ('table', 'TABLE III.—_Table Showing the Death-rate from all Causes amongst Women',
         '│           Total            │           │   934,781│   4,405│     4·7│\n'
         ' └────────────────────────────┴───────────┴──────────┴────────┴────────┘'),
        ('table', 'TABLE IV.—_Return of the Number of Admissions for Parturition, and', '└───────────┴────────┴──────┘'),
        ('table', 'TABLE V.—_Statistics of Midwifery Wards in Liverpool Workhouse for',
         '└───────────┴────────┴─────────┴──────┘'),
        ('table', 'TABLE VI.—_Mortality after Childbirth in Five Years, up to the end of 1865, in',
         '└────────────────────┴─────────┴──────────┴─────────┴───────────┴──────┴──────┘'),
        ('table', 'TABLE VII.—_Mortality in Queen Charlotte’s Lying-in Hospital, 1828 to',
         '│     9,626│      138│        51│        8│         32│     15│    244│\n'
         ' └──────────┴─────────┴──────────┴─────────┴───────────┴───────┴───────┘'),
        ('table', 'TABLE VIII.—_Mortality per Thousand from all Causes after Delivery._',
         '└───────────────────────────────────┴───────────┴─────────┴───────────┘'),
        ('table', 'TABLE IX.—_Mortality after Childbirth in Lying-in Ward, King’s College',
         '└──────────┴─────────┴──────────┴─────────┴───────────┴───────┴───────┘'),
        ('table', 'TABLE X.—_Table Showing the Death-rate from all Causes amongst Women',
         '└────────────────────────────┴───────────┴──────────┴────────┴────────┘'),
        # Tables XI, XII and XIII, printed one after another, as one strip.
        ('table', 'TABLE XI.—_Mortality per Thousand among Lying-in Women at the',
         '│        Total         │     7,289│      60·6│          9·7│      70·3│\n'
         ' └──────────────────────┴──────────┴──────────┴─────────────┴──────────┘'),
        ('table', '_Mortality per 1,000._', '„           { 1863                                      60·6'),
        ('plan_key', '_A, A._ Accouchement Wards, used alternately.', '_b._ No. 4 Ward.'),
        ('table', 'Table XIV.\n ┌────────────┬────────────────────────────────────────────────────────┐',
         '└────────────┴──────────┴──────────┴────────────┴──────────┴──────────┘'),
        ('plan_key', 'A. Wards.\n', 'N. Coals.'),
        ('table', '┌────────────────┬────────────────┬─────────────────────────────────┐',
         '└────────────────┴────────────────┴────────────────┴────────────────┘'),
        ('table', 'Soldiers’ Wives’ Hospitals           10 to 12 days', 'King’s College Hospital                    16  „'),
        ('table', '_Summary of Cases Delivered in the Lying-in Wards of Liverpool',
         '└─────────────────────────────────────────┴──────┴──────┴──────┴──────┘'),
        ('table', '_Summary of Deaths and Causes of Death in the Lying-in Wards of Liverpool',
         '└────────────────────────────────────────────────────┴────┴────┴────┴────┴────┘'),
        ('table', 'TABLE XV., _abstracted from_ TABLES III. _and_ X., _showing Comparative',
         '└──────────────────────────────────────────┴──────────┴──────┴────────┘'),
        # The proposed registry form, with the note printed under it (rules 2, 5).
        ('table', 'TABLE XVI.—_Proposed Registry of Midwifery Cases._', 'influence the result of the delivery.'),
        # The draughtsman's key to Plan V (the brief).
        ('plan_key', 'REFERENCE.', 'E _Segregation Pavilion_'),
        # The untitled note after the Appendix's letter (rules 2, 15); the titled note of Ch. I is kept as its own unit.
        ('note', '_Note._—A society has already existed', '‘accoucheuses’ still better taught ‘to the English public’?'),
        ('printer', 'LONDON: PRINTED BY\n                SPOTTISWOODE AND CO., NEW-STREET SQUARE\n'
                    '                         AND PARLIAMENT STREET\n\n-----', 'AND PARLIAMENT STREET'),
        ('notes_section', '-----\n\nFootnote 1:', 'necessary breaking up was the more to be deplored by all.'),
        # The publisher's list and the transcriber's notes, to the envelope's end.
        ('back_matter', '------------------------------------------------------------------------\n\n\n\n\n'
                        '                     _MEDICAL', None)],
    TN: [
        ('title_page', 'FLORENCE NIGHTINGALE\n\n                             TO HER NURSES', 'COPYRIGHT'),
        # Rosalind Nash's Preface (rule 7; the brief).
        ('preface', 'PREFACE\n\n\nBetween 1872', 'ROSALIND NASH.'),
        ('printer', '_Printed by_ R. & R. CLARK, LIMITED, _Edinburgh_.', '_Printed by_ R. & R. CLARK, LIMITED, _Edinburgh_.'),
        ('notes_section', 'FOOTNOTES:\n\n [1]', 'yielding alone to Him _The trust He gave_.'),
        ('transcribers_note', '*       *       *       *       *\n\nTypographical errors', None)],
}

# ───────────────────────── Units ─────────────────────────
# Each unit: (unit id, division, date, basis key, heads). Every printed heading opens a unit (rule 3). heads, in order:
#   'literal'                    a heading paragraph alone on its lines, stripped (a note marker may follow it);
#   ('heading', literal, words)  the same where the literal alone recurs: the one followed, after space, by `words`;
#   ('sidenote', text)           a sidenote that is the only heading (the brief), found among the sidenotes by its
#                                flattened text; it is stripped as a sidenote, its text carried in the title;
#   ('start', literal)           an untitled piece opening at `literal`; nothing stripped.
# A unit runs from its first head to the next unit's first head (the last, to the envelope's end).
SN_IV = [  # Subsidiary Notes IV: (number, sidenote, title)
    (1, '1. Roman-Catholic Sisters?', 'Roman-Catholic Sisters?'),
    (2, '2. Anglican Sisters?', 'Anglican Sisters?'),
    (3, '3. Whom is the Nurse to summon in case of disorderliness in the Ward?',
     'Whom is the Nurse to summon in case of disorderliness in the Ward?'),
    (4, '4. Pay and Rations.', 'Pay and Rations'),
    (5, '5. Washing, how to be done? Rule to compel the Nurses to _put it out_.',
     'Washing, how to be done? Rule to compel the Nurses to put it out'),
    (6, '6. Cleaning their own Rooms. No Orderly, on any pretence, must enter a Nurse’s Room. Scrubbing the only thing '
        'the Matron may arrange for a Soldier’s Wife to do. Nurse must do nothing of her own in Ward, or Ward-kitchen, or '
        'Orderlies’ Kitchen.', 'Cleaning their own Rooms'),
    (7, '7. In each Ward to be Closet, with Shelves, Table with Drawers, Nurse with Keys. Nothing to be kept in Nurse’s '
        'Room. Linen, Dressings, Stimulants to be kept in Ward Closets.', 'In each Ward to be Closet'),
    (8, '8. Matrons 200_l._ per annum, Quarters, and a Maid. A woman for the Linen, ranking and paid as a Nurse, but never '
        'entering the wards.', 'Matrons'),
    (9, '9. Nurses--begin with few at first.', 'Nurses--begin with few at first'),
    (10, '10. Have the Diets sent hot and ready-divided from the Kitchen.',
     'Have the Diets sent hot and ready-divided from the Kitchen'),
    (11, '11. The less any Patient is made into an Orderly by the Surgeon the better. The Nurse should have Regulations '
         'to invoke to allow her to do her duty.', 'The less any Patient is made into an Orderly the better'),
    (12, '12. Orderlies’ Attendance.', 'Orderlies’ Attendance'),
    (13, '13. Hospital Floors.', 'Hospital Floors'),
    (14, '14. Ventilation of Wards.', 'Ventilation of Wards'),
    (15, 'Special Wards, whether desirable or not.', 'Special Wards, whether desirable or not'),
    (16, '16. Proposed Regulations as to Payments, by Superintendent-General.',
     'Proposed Regulations as to Payments, by Superintendent-General'),
    (17, '17. Nurses’ Wages.', 'Nurses’ Wages'),
    (18, '18. Number of Nurses to Patients.', 'Number of Nurses to Patients'),
    (19, '19. Precautions in sending Nurses abroad.', 'Precautions in sending Nurses abroad')]
SN_A1 = [  # The Lariboisière Addenda: (key, sidenote, title)
    ('1-1', '1. Pavilion Plan indispensable on Sanitary grounds. Its Difficulties, on the score of Discipline in Military '
            'Hospitals, to be openly met and guarded against.', 'I.1, Pavilion Plan indispensable on Sanitary grounds'),
    ('1-2', '2. Easy Supervision to be provided for.', 'I.2, Easy Supervision to be provided for'),
    ('1-3', '3. If from 24–30 Patients be the right Number, Sanitarily speaking, for a Ward, the Pavilion Plan should, in a '
            'Military Hospital, be so arranged that more than one such Ward should be on the same floor, for facility of '
            'Supervision.', 'I.3, More than one Ward on the same floor'),
    ('1-4', '4. Importance of the Head Nurse sleeping close to her Ward.',
     'I.4, Importance of the Head Nurse sleeping close to her Ward'),
    ('2-1', 'II.--1. Should it be necessary to serve one Pavilion with one Nurse means by which this could be effected.',
     'II.1, Serving one Pavilion with one Nurse'),
    ('2-2', '2. Head Nurse’s Day in a Pavilion Hospital.', 'II.2, Head Nurse’s Day in a Pavilion Hospital'),
    ('2-3', '3. Responsibility of Nurse for Discipline of her Ward or Wards--how Modified in Military Hospitals.',
     'II.3, Responsibility of Nurse for Discipline of her Ward or Wards'),
    ('2-4', '4. Importance of Lifts.', 'II.4, Importance of Lifts'),
    ('3-1', 'III.--1. Casualty Wards for noisy and offensive cases should be separate from the ordinary Wards, and under a '
            'completely-appointed Staff of their own--both for Sanitary and administrative reasons.',
     'III.1, Casualty Wards for noisy and offensive cases'),
    ('3-2', '2. Restraint or Non-restraint in Delirium Tremens.', 'III.2, Restraint or Non-restraint in Delirium Tremens'),
    ('4', 'IV. Simplicity of Construction essential to Discipline.', 'IV, Simplicity of Construction essential to Discipline'),
    ('5', 'V. Nurses’ Meals.', 'V, Nurses’ Meals')]
SN_A6 = [  # The Lariboisière Addenda VI, Arrangements for a Pavilion served by one Nurse: (number, sidenote, title)
    (1, '1. Nurse’s Day-room.', 'Nurse’s Day-room'), (2, '2. Ward-Master’s Sleeping-room.', 'Ward-Master’s Sleeping-room'),
    (3, '3. Where should Orderlies Sleep?', 'Where should Orderlies Sleep?'),
    (4, '4. Where should Orderlies Dine?', 'Where should Orderlies Dine?'),
    (5, '5. Should Orderlies be brought together?', 'Should Orderlies be brought together?'),
    (6, '6. Should Orderlies have a Day-room in Pavilion?', 'Should Orderlies have a Day-room in Pavilion?'),
    (7, '7. Scullery to each Ward.', 'Scullery to each Ward'),
    (8, '8. What should be done in the Scullery?', 'What should be done in the Scullery?'),
    (9, '9. Presses in Ward.', 'Presses in Ward'), (10, '10. Nurse’s Room.', 'Nurse’s Room'),
    (11, '11. Summary.', 'Summary'), (12, '12. Nurses’ Sleeping Quarters.', 'Nurses’ Sleeping Quarters'),
    (13, '13. Classification of Cases.', 'Classification of Cases'),
    (14, '14. Nurses to be called by the Names of their Wards.', 'Nurses to be called by the Names of their Wards'),
    (15, '15. Foul Linen--how to be Disposed of.', 'Foul Linen--how to be Disposed of'),
    (16, '16. Washing Bandages.', 'Washing Bandages'),
    (17, '17. Splints--Bandages, Lint, &c., where to be kept.', 'Splints--Bandages, Lint, &c., where to be kept'),
    (18, '18. Classification of Women.', 'Classification of Women')]
TBO = 'Thoughts Submitted by Order'
ADD1 = 'Addenda, the Pavilion or Lariboisière Plan'
ADD2 = 'Addenda, Mixed Nursing on the Double Pavilion Plan'
HINTS = 'Additional Hints as to Pavilion Hospitals'
FUND = 'Thoughts Submitted as to an Eventual Nurses’ Provident Fund'
UNITS = {
    SN: [('fn-sn-t1', f'{TBO}, I. Hospital-Nurses', '1858', 'sn',
          [('heading', '_PRIVATE AND CONFIDENTIAL._', 'THOUGHTS SUBMITTED BY ORDER'), 'THOUGHTS SUBMITTED BY ORDER CONCERNING',
           'I. HOSPITAL-NURSES.\n   II. NURSES IN CIVIL HOSPITALS.\n  III. NURSES IN HER MAJESTY’S HOSPITALS.',
           'I. HOSPITAL-NURSES.']),
         ('fn-sn-t2', f'{TBO}, II. Nurses in Civil Hospitals', '1858', 'sn', ['II. NURSES IN CIVIL HOSPITALS.']),
         ('fn-sn-t3', f'{TBO}, III. Nurses in Her Majesty’s Hospitals', '1858', 'sn', ['III. NURSES IN HER MAJESTY’S HOSPITALS.']),
         ('fn-sn-t4', f'{TBO}, Various Systems of Female Nursing compared', '1858', 'sn',
          [('sidenote', 'Various Systems of Female Nursing compared.')]),
         ('fn-sn-t5', 'Note in regard to the Russian Nurses employed in the War-Hospitals of the Crimea', '1858', 'sn',
          ['NOTE IN REGARD TO THE RUSSIAN NURSES EMPLOYED IN THE WAR-HOSPITALS OF\nTHE CRIMEA.']),
         ('fn-sn-n0', 'Opening (untitled)', '1858', 'sn',
          ['SUBSIDIARY NOTES AS TO THE INTRODUCTION OF FEMALE NURSING INTO MILITARY\n  HOSPITALS IN PEACE AND IN WAR.']),
         ('fn-sn-n1', 'I', '1858', 'sn', ['I.']),
         ('fn-sn-n2', 'II, Nurses', '1858', 'sn', ['II.', '_Nurses._']),
         ('fn-sn-n3-1', 'III.1, Lay down distinctly the communication between Director-General and Superintendent-General',
          '1858', 'sn', ['III.', ('sidenote', '1. Lay down distinctly the communication which is to take place between '
                                  'Director-General and Superintendent-General, and (in war and abroad) Principal Medical '
                                  'Officer and Superintendent-General, and the qualified subordination of the latter.')]),
         ('fn-sn-n3-2', 'III.2, Also between Principal Medical Officer and Matron, Staff-Surgeons and Nurses', '1858', 'sn',
          [('sidenote', '2. Also between Principal Medical Officer and Matron, Staff-Surgeons and Matron, Staff-Surgeons and '
                        'Nurses, and the qualified subordination of the Matron and Nurses.')]),
         ('fn-sn-n3-3', 'III.3, All the General Hospitals cannot be undertaken at once', '1858', 'sn',
          [('sidenote', '3. All the General Hospitals cannot be undertaken at once. (The material of Head-nurses to be '
                        'created.) Secretary of State should be made aware that the Female Service can only be introduced '
                        'gradually. Director-General must have a voice in the introduction. Director-General and '
                        'Superintendent-General differing, Secretary of State to decide.')])]
        + [(f'fn-sn-n4-{k:02d}', f'IV.{k}, {title}', '1858', 'sn', (['IV.'] if k == 1 else []) + [('sidenote', side)])
           for k, side, title in SN_IV]
        + [('fn-sn-a1-0', f'{ADD1}, opening', '1858', 'sn',
            ['ADDENDA WITH REGARD TO FEMALE NURSING IN A MILITARY HOSPITAL ON THE\nPAVILION OR LARIBOISIÈRE PLAN.'])]
        + [(f'fn-sn-a{k}', f'{ADD1}, {title}', '1858', 'sn', [('sidenote', side)]) for k, side, title in SN_A1]
        + [(f'fn-sn-a6-{k:02d}', f'{ADD1}, VI.{k}, {title}', '1858', 'sn',
            ([('sidenote', 'VI. Arrangements for a Pavilion served by one Nurse.')] if k == 1 else []) + [('sidenote', side)])
           for k, side, title in SN_A6]
        + [('fn-sn-m1', f'{ADD2}, I', '1858', 'sn',
            ['ADDENDA AS TO MIXED NURSING BY NURSES AND ORDERLIES IN MILITARY\nHOSPITALS ON THE DOUBLE PAVILION PLAN.']),
           ('fn-sn-m2', f'{ADD2}, II. Nurse’s Room, &c.', '1858', 'sn', ['II. NURSE’S ROOM, &c.']),
           ('fn-sn-m3', f'{ADD2}, III. Regulations', '1858', 'sn', ['III. REGULATIONS.']),
           ('fn-sn-h1', f'{HINTS}, I. Ventilation', '1858', 'sn',
            ['ADDITIONAL HINTS AS TO PAVILION HOSPITALS SUGGESTED BY THE CONSTRUCTION\nOF THE LARIBOISIÈRE HOSPITAL AT PARIS.',
             'I.--_Ventilation._']),
           ('fn-sn-h2', f'{HINTS}, II. Oiled Boards versus Parquets', '1858', 'sn', ['II.--_Oiled Boards_ versus _Parquets_.']),
           ('fn-sn-h3', f'{HINTS}, III. Cautions in Hospital-Building', '1858', 'sn',
            ['III.--_Cautions in Hospital-Building.--Often repeated, but oftener\nneglected._']),
           ('fn-sn-contagion', 'Note on Contagion and Infection', '1858', 'sn', ['NOTE ON CONTAGION AND INFECTION.']),
           ('fn-sn-hall', 'Note on Sir John Hall’s “Observations”', '1858', 'sn', ['NOTE.']),
           ('fn-sn-p1', f'{FUND}, I. Wages and Prospects of Nurses', '1858', 'sn',
            [('heading', '_PRIVATE AND CONFIDENTIAL._', 'THOUGHTS SUBMITTED AS TO'),
             'THOUGHTS SUBMITTED AS TO AN EVENTUAL NURSES’ PROVIDENT FUND.', 'I. WAGES AND PROSPECTS OF NURSES.']),
           ('fn-sn-p2', f'{FUND}, II. Desirability of some further Provision', '1858', 'sn',
            ['II. DESIRABILITY OF SOME FURTHER PROVISION.']),
           ('fn-sn-p3', f'{FUND}, III. Of what Nature? 1. With regard to kind', '1858', 'sn',
            ['III. OF WHAT NATURE?', '1. With regard to kind.']),
           ('fn-sn-p3-2', f'{FUND}, III.2, With regard to persons', '1858', 'sn', ['2. With regard to persons.']),
           ('fn-sn-p3-3', f'{FUND}, III.3, With regard to objects', '1858', 'sn', ['3. With regard to objects.']),
           ('fn-sn-p3-3a', f'{FUND}, III.3, Material objects', '1858', 'sn', ['Material objects.']),
           ('fn-sn-p3-3b', f'{FUND}, III.3, Sanitary objects', '1858', 'sn', ['Sanitary objects.']),
           ('fn-sn-p3-3c', f'{FUND}, III.3, Moral objects', '1858', 'sn', ['Moral objects.']),
           ('fn-sn-p4', f'{FUND}, IV. Rules to be followed in giving Assistance', '1858', 'sn',
            ['IV. RULES TO BE FOLLOWED IN GIVING ASSISTANCE.']),
           ('fn-sn-p5', f'{FUND}, V. Prospects of eventual Support', '1858', 'sn', ['V. PROSPECTS OF EVENTUAL SUPPORT.']),
           ('fn-sn-census', 'Note as to the Number of Women employed as Nurses in Great Britain', '1858', 'sn',
            ['NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES IN GREAT BRITAIN.']),
           ('fn-sn-teaching', 'Note as to Teaching Nursing', '1858', 'sn', ['NOTE AS TO TEACHING NURSING.'])],
    NN: [('fn-nn-preface', 'Preface', '1859', 'nn', ['PREFACE.']),
         ('fn-nn-intro', 'Introductory (untitled)', '1859', 'nn', ['NOTES ON NURSING:', 'WHAT IT IS, AND WHAT IT IS NOT.'])]
        + [(f'fn-nn-c{i + 1:02d}', f'Ch. {r}, {t}', '1859', 'nn', [h]) for i, (r, h, t) in enumerate([
            ('I', 'I. VENTILATION AND WARMING.', 'Ventilation and Warming'),
            ('II', 'II.--HEALTH OF HOUSES.', 'Health of Houses'), ('III', 'III. PETTY MANAGEMENT.', 'Petty Management'),
            ('IV', 'IV. NOISE.', 'Noise'), ('V', 'V. VARIETY.', 'Variety'), ('VI', 'VI. TAKING FOOD.', 'Taking Food'),
            ('VII', 'VII. WHAT FOOD?', 'What Food?'), ('VIII', 'VIII. BED AND BEDDING.', 'Bed and Bedding'),
            ('IX', 'IX. LIGHT.', 'Light'), ('X', 'X. CLEANLINESS OF ROOMS AND WALLS.', 'Cleanliness of Rooms and Walls'),
            ('XI', 'XI. PERSONAL CLEANLINESS.', 'Personal Cleanliness'),
            ('XII', 'XII. CHATTERING HOPES AND ADVICES.', 'Chattering Hopes and Advices'),
            ('XIII', 'XIII. OBSERVATION OF THE SICK.', 'Observation of the Sick')])]
        + [('fn-nn-conclusion', 'Conclusion', '1859', 'nn', ['CONCLUSION.']),
           ('fn-nn-census', 'Appendix, Note as to the Number of Women employed as Nurses in Great Britain', '1859', 'nn',
            ['APPENDIX.', 'NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES IN GREAT BRITAIN.'])],
    SS: [('fn-ss-opening', 'Opening (untitled)', '1863', 'ss', ['SANITARY STATISTICS OF NATIVE COLONIAL SCHOOLS AND HOSPITALS.']),
         ('fn-ss-schools', 'Colonial school returns', '1863', 'ss', ['Colonial school returns.']),
         ('fn-ss-hospitals', 'Colonial hospital returns', '1863', 'ss', ['Colonial hospital returns.']),
         ('fn-ss-results', 'Results', '1863', 'ss', ['Results.'])],
    LI: [('fn-li-dedication', 'Dedication (untitled)', '1871', 'li', [('start', 'If I may dedicate, without ‘permission,’')]),
         ('fn-li-preface', 'Preface', '1871', 'li', ['PREFACE.']),
         ('fn-li-c1-00', 'Ch. I, opening (untitled)', '1871', 'li', ['NOTES ON LYING-IN INSTITUTIONS.'])]
        + [(f'fn-li-c1-{i + 1:02d}', f'Ch. I, {t}', '1871', 'li', [h]) for i, (h, t) in enumerate([
            ('_MIDWIFERY STATISTICS._', 'Midwifery Statistics'),
            ('_NORMAL DEATH-RATE OF LYING-IN WOMEN IN ENGLAND._', 'Normal Death-rate of Lying-in Women in England'),
            ('_NORMAL MORTALITY AMONG LYING-IN WOMEN IN DIFFERENT COUNTRIES._',
             'Normal Mortality among Lying-in Women in Different Countries'),
            ('_OBJECTIONS TO THE DATA._', 'Objections to the Data'),
            ('_ESTIMATED APPROXIMATE HOME DEATH-RATE._', 'Estimated Approximate Home Death-rate'),
            ('_DEATH-RATES IN LYING-IN INSTITUTIONS._', 'Death-rates in Lying-in Institutions'),
            ('_CLASSIFICATION OF CAUSES OF MORTALITY IN LYING-IN INSTITUTIONS._',
             'Classification of Causes of Mortality in Lying-in Institutions'),
            ('_CAUSES OF HIGH DEATH-RATES IN LYING-IN INSTITUTIONS._', 'Causes of High Death-rates in Lying-in Institutions'),
            ('_INFLUENCE OF CONSTRUCTION AND MANAGEMENT OF LYING-IN WARDS ON THE\n                              DEATH-RATE._',
             'Influence of Construction and Management of Lying-in Wards on the Death-rate'),
            ('_RESULTS OF IMPROVED LYING-IN WARD CONSTRUCTION._', 'Results of Improved Lying-in Ward Construction'),
            ('_SHOULD MEDICAL STUDENTS BE ADMITTED TO LYING-IN HOSPITAL PRACTICE?_',
             'Should Medical Students be Admitted to Lying-in Hospital Practice?'),
            ('_INFLUENCE OF TIME SPENT IN A LYING-IN WARD ON THE DEATH-RATE._',
             'Influence of Time Spent in a Lying-in Ward on the Death-rate'),
            ('_EFFECT OF GOOD MANAGEMENT ON THE SUCCESS OF LYING-IN ESTABLISHMENTS._',
             'Effect of Good Management on the Success of Lying-in Establishments'),
            ('_MANAGEMENT OF MILITARY LYING-IN WARDS._', 'Management of Military Lying-in Wards'),
            ('_RECAPITULATION._', 'Recapitulation'),
            ('_CAN THE ARRANGEMENT AND MANAGEMENT OF LYING-IN INSTITUTIONS BE\n                               IMPROVED?_',
             'Can the Arrangement and Management of Lying-in Institutions be Improved?')])]
        + [('fn-li-c1-14n', 'Ch. I, Note on altogether disconnecting Lying-in Institutions even with the very name of Hospital',
            '1871', 'li', [('start', '_Note._—There is another reason')])]
        + [('fn-li-c2-00', 'Ch. II, Construction and Management of a Lying-in Institution and Training School for Midwives '
            'and Midwifery Nurses', '1871', 'li',
            ['CHAPTER II.\n  _CONSTRUCTION AND MANAGEMENT OF A LYING-IN INSTITUTION AND TRAINING\n'
             '               SCHOOL FOR MIDWIVES AND MIDWIFERY NURSES._']),
           ('fn-li-c2-i00', 'Ch. II, I. Construction of a Lying-in Institution', '1871', 'li',
            ['I. _CONSTRUCTION OF A LYING-IN INSTITUTION._'])]
        + [(f'fn-li-c2-i{i + 1:02d}', f'Ch. II, I.{i + 1}, {t}', '1871', 'li', [h]) for i, (h, t) in enumerate([
            ('1. _How many Beds to a Ward?_', 'How many Beds to a Ward?'),
            ('2. _How many Wards to a Floor?_', 'How many Wards to a Floor?'),
            ('3. _How many Floors to a Pavilion (hut or cottage)?_', 'How many Floors to a Pavilion (hut or cottage)?'),
            ('4. _How much space to the Bed?_', 'How much space to the Bed?'),
            ('5. _How many Windows to a Bed?_', 'How many Windows to a Bed?'),
            ('6. _What are healthy Walls and Ceilings and Floors?_', 'What are healthy Walls and Ceilings and Floors?'),
            ('7. _What is a healthy and well-lighted Delivery Ward?_', 'What is a healthy and well-lighted Delivery Ward?'),
            ('8. _Scullery, Lavatory, W.C._', 'Scullery, Lavatory, W.C.'),
            ('9. _How to Ventilate Lying-in Wards._', 'How to Ventilate Lying-in Wards'),
            ('10. _Furniture, Bedding, Linen._', 'Furniture, Bedding, Linen'),
            ('11. _Water Supply, Drainage, Washing._', 'Water Supply, Drainage, Washing'),
            ('12. _Medical Officer’s Room and Waiting-room._', 'Medical Officer’s Room and Waiting-room'),
            ('13. _Segregation Ward._', 'Segregation Ward'), ('14. _Kitchen._', 'Kitchen')])]
        + [('fn-li-c2-site', 'Ch. II, I, Site', '1871', 'li', ['_SITE._']),
           ('fn-li-c2-ii', 'Ch. II, II. Management', '1871', 'li', ['II. _MANAGEMENT._']),
           ('fn-li-c2-iii', 'Ch. II, III. Training School for Midwives', '1871', 'li', ['_III. TRAINING SCHOOL FOR MIDWIVES._']),
           ('fn-li-c2-sketch', 'Ch. II, Description of Sketch-Plans of Proposed Institution', '1871', 'li',
            ['_DESCRIPTION OF SKETCH-PLANS OF PROPOSED INSTITUTION._']),
           ('fn-li-appendix', 'Appendix, Midwifery as a Career for Educated Women', '1871', 'li',
            ['APPENDIX.', '_MIDWIFERY AS A CAREER FOR EDUCATED WOMEN._'])],
    TN: [(f'fn-tn-{y}', f'Address {r} ({place})', y, f'tn-{y}', [('heading', r, date)]) for r, y, place, date in [
        ('I', '1872', 'London, May 1872', 'LONDON, _May, 1872_.'), ('II', '1873', 'May 23, 1873', '_May 23, 1873._'),
        ('III', '1874', 'July 23, 1874', '_July 23rd, 1874._'), ('IV', '1875', 'London, May 26, 1875', 'LONDON, _May 26, 1875_.'),
        ('V', '1876', 'April 28, 1876', '_April 28, 1876._'), ('VI', '1879', 'Easter Eve, 1879', '_Easter Eve, 1879_, 6 A.M.'),
        ('VII', '1888', 'London, May 16, 1888', 'LONDON, _May 16, 1888_.')]],
}
# The titled note of 1871 stands between Ch. I's sections 14 and 15 (Management of Military Lying-in Wards; Recapitulation).
UNITS[LI].insert([u[0] for u in UNITS[LI]].index('fn-li-c1-15'),
                 UNITS[LI].pop([u[0] for u in UNITS[LI]].index('fn-li-c1-14n')))
TOTAL_UNITS = {SN: 81, NN: 17, SS: 4, LI: 41, TN: 7}

# ───────────────────────── Section lines kept in the text (rule 3) ─────────────────────────
# Minor subheads inside a unit, and the addresses' section numerals, each printed as its own paragraph: kept as the first
# line of their section, joined to its first paragraph by one line break, never split from it. Pinned per unit, in order.
SECTION_LINES = {
    'fn-sn-n4-17': ['GENERAL PRINCIPLES AS TO WAGES AND PENSIONS.', 'APPLICATIONS OF THE FOREGOING PRINCIPLES.'],
    'fn-sn-m1': ['_Orderlies._', '_Night-duty of Orderlies._', 'SCHEME FOR THREE ORDERLIES A. B. C. SERVING WARD X.',
                 '_Per contrà._'],
    'fn-li-c2-i03': ['_How many Beds to a Pavilion or Hut?_', '_How many Pavilions or Huts to a Lying-in Institution?_'],
    'fn-li-c2-i04': ['_The Delivery Ward._'],
    'fn-li-c2-sketch': ['PLAN III.', 'PLAN IV.', 'PLAN V.'],
    'fn-tn-1872': ['II', 'III', 'IV'], 'fn-tn-1873': ['II', 'III', 'IV'], 'fn-tn-1874': ['II', 'III'], 'fn-tn-1876': ['I'],
}
# A section line's body opens with a letter, a digit, an underscore, a bracket or a quotation mark.
RUNIN_BODY = re.compile(r'''[A-Za-z0-9_(\['"‘“]''')

# ───────────────────────── Notes (rule 2) ─────────────────────────
# Markers in the text: "[n]" (the bodies sit in the notes_section strips), or the dagger "†" (52653, bodies by shape).
NOTE_MARK = {SN: re.compile(r'\[\d+\]'), NN: re.compile(r'\[\d+\]'), SS: re.compile(r'†'), LI: re.compile(r'\[\d+\]'),
             TN: re.compile(r'\[\d+\]')}
# The markers' numbers outside other strips, in order (52653's daggers are unnumbered: their count). A marker inside a
# strip (a table, the census note, a preface) goes with it.
MARKER_NUMBERS = {SN: list(range(1, 14)) + list(range(15, 25)), NN: list(range(1, 41)), SS: 3,
                  LI: [1, 6, 9, 10, 11, 17, 18, 19, 20, 21, 22, 23], TN: list(range(2, 8))}
# Note bodies printed in the text: Notes on Nursing's NOTE.-- blocks (a paragraph indented four spaces opening "NOTE.--",
# with every indented paragraph after it); 52653's dagger notes (a paragraph opening "†" after at most one space).
NOTE_BLOCK = re.compile(r'(?m)^    NOTE\.--')
DAGGER_BODY = re.compile(r'(?m)^ ?† ')
NOTE_BODIES = {SN: 0, NN: 5, SS: 3, LI: 0, TN: 0}

# ───────────────────────── Shapes stripped wherever found ─────────────────────────
SIDENOTE = re.compile(r'\[Sidenote:')                       # rule 9 (the brief)
PAGE_MARKER = re.compile(r'\{\d+\}')                        # 52653: the producer's page numbers (rule 9)
ASTERISKS = re.compile(r'(?m)^[ \t]*\*(?:[ \t]+\*){4}[ \t]*$')  # rule 9; kept in 49732 (rule 10, the brief)
ILLUSTRATION = re.compile(r'\[Illustration')                # plans and their captions (rules 5, 9)
SHAPE_FILES = {'sidenote': (SN, NN, SS), 'page_marker': (SS,), 'asterisks': (SN, NN, SS), 'illustration': (SN, LI)}
# A paragraph opening as a note, in any case, italic or not, after a stop and a dash; and the one kept: Lying-in
# Institutions' note listed in its contents as a section ("NOTE on altogether disconnecting Lying-in Institutions even
# with the very name of Hospital"), kept as its own unit (the brief's exception for a titled section).
RUNIN_NOTE = re.compile(r'(?i)_?note\b_?\.?_?\s*(?:--|—|-)')
RUNIN_NOTES = {'fn-li-c1-14n': ['_Note._—There is another reason, though ']}
# 49732's asterisk lines inside the addresses, kept as printed (rule 10; the brief), per unit.
KEPT_ASTERISKS = {'fn-tn-1873': 3, 'fn-tn-1875': 2, 'fn-tn-1876': 4, 'fn-tn-1888': 1}

# ───────────────────────── Producer joins ─────────────────────────
# Where a stripped display (a table, a page marker, a sidenote) sat inside a sentence, the blank line around it is the
# producer's, not her paragraph: the two sides are joined by one space (rules 1, 9). Found by shape at every strip site
# (the kept text before ends without a stop, the kept text after opens in lower case), and pinned here as (unit, the
# last 30 characters before, flattened), so a new or lost site fails.
PARAGRAPH_JOINS = {'fn-sn-n4-12': ['be done by such a scheme as--']}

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
    """True if s[x:y] is alone on its lines: only indentation before it; after it a newline, or a note marker that runs
    on from it on its line."""
    line_start = s.rfind('\n', 0, x) + 1
    return not s[line_start:x].strip() and (s[y] == '\n' or re.match(r'\[\d+\]\n', s[y:]) is not None)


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
        y = start + len(s[start:end].rstrip()) if last is None else unique(s, last, x, end) + len(last)
        out.append((category, x, y))
    return out


def heading_at(s, text, lo, hi, covered, follows=None):
    """The offset of heading paragraph `text`: its only occurrence in s[lo:hi] alone on its lines, outside the strips
    so far, and (when given) followed, after white space, by `follows`."""
    found, p = [], s.find(text, lo, hi)
    while p >= 0:
        y = p + len(text)
        if alone(s, p, y) and not covered(p, y) and (follows is None or s[y:].lstrip().startswith(follows)):
            found.append(p)
        p = s.find(text, p + 1, hi)
    require(len(found) == 1, f'Heading not unique outside apparatus ({len(found)}): {text[:50]!r}')
    return found[0]


def sidenote_text(s, x, y):
    """A sidenote's text: what stands between "[Sidenote:" and its closing bracket, flattened."""
    return flat(s[x + len('[Sidenote:'):y - 1])


# ───────────────────────── Shapes and notes: the ledger's way ─────────────────────────

def shapes_to_ledger(n, s, start, end, ledger, covered):
    """Sidenotes, page markers, asterisk lines, plans, and the note bodies printed in the text, wherever found outside
    the literal strips."""
    found = Counter()
    for cat, shape in (('sidenote', SIDENOTE), ('illustration', ILLUSTRATION)):
        if n in SHAPE_FILES[cat]:
            for m in shape.finditer(s, start, end):
                y = balanced(s, m.start(), '[', ']', end)
                if not covered(m.start(), y):
                    ledger.add(m.start(), y, cat)
                    found[cat] += 1
    for cat, shape in (('page_marker', PAGE_MARKER), ('asterisks', ASTERISKS)):
        if n not in SHAPE_FILES[cat]:
            continue
        for m in shape.finditer(s, start, end):
            x = m.start() + len(m.group()) - len(m.group().lstrip())
            y = x + len(m.group().strip())
            if not covered(x, y):
                ledger.add(x, y, cat)
                found[cat] += 1
    bodies = 0
    if n == NN:  # NOTE.-- blocks: the opening paragraph and every following paragraph indented four spaces
        paras = paragraph_spans(s, start, end)
        for i, (x, y) in enumerate(paras):
            line_start = s.rfind('\n', 0, x) + 1
            if NOTE_BLOCK.match(s, line_start) and not covered(x, y):
                last = y
                for px, py in paras[i + 1:]:
                    lines = s[s.rfind('\n', 0, px) + 1:py].split('\n')
                    if all(ln.startswith('    ') and not ln.startswith('     ') for ln in lines):
                        last = py
                    else:
                        break
                ledger.add(x, last, 'note')
                bodies += 1
    if n == SS:  # dagger notes
        for x, y in paragraph_spans(s, start, end):
            line_start = s.rfind('\n', 0, x) + 1
            if DAGGER_BODY.match(s, line_start) and not covered(x, y):
                ledger.add(x, y, 'note')
                bodies += 1
    require(bodies == NOTE_BODIES[n], f'pg{n}: note bodies {bodies}')
    return dict(found), bodies


def markers_to_ledger(n, s, start, end, ledger, covered):
    """Every note marker outside other strips (rule 2); the numbers, in order, pinned."""
    numbers, skipped = [], Counter()
    for m in NOTE_MARK[n].finditer(s, start, end):
        cat = covered(m.start(), m.end())
        if cat:
            skipped[cat] += 1
            continue
        ledger.add(m.start(), m.end(), 'note_marker')
        numbers.append(int(m.group()[1:-1]) if m.group() != '†' else 0)
    want = MARKER_NUMBERS[n]
    require(numbers == want if isinstance(want, list) else len(numbers) == want,
            f'pg{n}: note markers {numbers}, not the pinned {want}')
    return len(numbers), dict(skipped)


# ───────────────────────── Rendering: producer joins and section lines ─────────────────────────

def join_candidates(retained, seams):
    """The gaps where a blank line left by a strip falls inside a sentence: [(gap start, gap end, the last 30
    characters before, flattened)], each gap once. Inside a sentence: the kept text before ends in a letter, digit,
    comma, semicolon or "--", and the kept text after opens with a lower-case letter."""
    out = []
    for p, _ in seams:
        lt, rt = retained[:p].rstrip(), retained[p:].lstrip()
        a, b = len(lt), len(retained) - len(rt)
        if (lt and rt and re.search(r'\n[ \t]*\n', retained[a:b]) and (re.match(r'[\w,;]', lt[-1]) or lt.endswith('--'))
                and rt[0].islower()):
            if (a, b) not in [(x, y) for x, y, _ in out]:
                out.append((a, b, flat(lt[-30:])))
    return out


def producer_joins(uid, retained, seams):
    """Each pinned gap (PARAGRAPH_JOINS) joined by one space; the gaps found must equal the pinned list."""
    found = join_candidates(retained, seams)
    require([c for _, _, c in found] == PARAGRAPH_JOINS.get(uid, []),
            f'{uid}: producer joins {[c for _, _, c in found]} differ from the pinned {PARAGRAPH_JOINS.get(uid, [])}')
    for a, b, _ in reversed(found):
        retained = retained[:a] + ' ' + retained[b:]
    return retained, len(found)


def join_runins(uid, text):
    """Each section line (SECTION_LINES) joined to its section's first paragraph by one line break. Only white space
    changes. Returns (text, section lines)."""
    paras = text.split('\n\n')
    expected = list(SECTION_LINES.get(uid, []))
    out, lines, i = [], [], 0
    while i < len(paras):
        p = paras[i]
        if expected and p == expected[0]:
            require(i + 1 < len(paras), f'{uid}: section line {p!r} has no text')
            lines.append(expected.pop(0))
            out.append(p + '\n' + paras[i + 1])
            i += 2
            continue
        out.append(p)
        i += 1
    require(not expected, f'{uid}: section lines not found: {expected[:2]}')
    for p in out:
        if '\n' in p:
            line, body = p.split('\n', 1)
            require(RUNIN_BODY.match(body) is not None, f'{uid}: section line out of shape: {p[:80]!r}')
    joined = '\n\n'.join(out)
    require(compact(joined) == compact(text), f'{uid}: section join changed text')
    return joined, lines


# A paragraph with a heading's shape, tested on every single-line paragraph of the kept text: no lower-case letter (or
# no letter at all); wholly italic after at most an enumerator; a bare numeral; or one to three words, the first
# capitalised, ending in a stop or a colon. None may stand alone unless pinned (KEPT_STANDALONE).
HEADING_SHAPE = re.compile(r"[^a-z]*|(?:[IVXL]+\.(?:--)?\s*|\d+\.\s*)?_[^_]+_[.,]?(?:\s.{0,12})?|[IVXL]+\.?|\d+\.|"
                           r"[A-Z]\S*(?: \S+){0,2}[.:]")
HEADING_WORDS = 14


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

    # 2. Shapes: sidenotes, plans, page markers, asterisk lines, note bodies printed in the text.
    shapes, bodies = shapes_to_ledger(n, s, start, end, ledger, covered)

    # 3. Units and their headings.
    sidenotes = sorted((x, y) for x, y, r in ledger if r['category'] == 'sidenote')
    units, lo = [], start
    for uid, division, date, basis, heads in UNITS[n]:
        offsets, printed = [], []
        for h in heads:
            if isinstance(h, tuple) and h[0] == 'sidenote':
                hits = [(x, y) for x, y in sidenotes if x >= lo and sidenote_text(s, x, y) == h[1]]
                require(len(hits) == 1, f'{uid}: sidenote heading found {len(hits)} times: {h[1][:50]!r}')
                x, y = hits[0]
                text = s[x:y]
            elif isinstance(h, tuple) and h[0] == 'start':
                x = unique(s, h[1], lo, end)
                require(not covered(x, x + len(h[1])), f'{uid}: start inside a strip')
                y, text = x, None
            else:
                text, follows = (h[1], h[2]) if isinstance(h, tuple) else (h, None)
                x = heading_at(s, text, lo, end, covered, follows)
                y = x + len(text)
                ledger.add(x, y, 'heading')
            offsets.append(x)
            if text is not None:
                printed.append(text)
            lo = y
        require(offsets == sorted(offsets), f'{uid}: headings out of order')
        title = f'{WORK[n]}, {division}'
        units.append(dict(unit_id=uid, work=WORK[n], division=division, title=title,
                          locator=f'{WORK[n]} ({date}), {division}', date=date, basis=basis, start=offsets[0],
                          headings=printed))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 4. Note markers (rule 2).
    markers, skipped = markers_to_ledger(n, s, start, end, ledger, covered)
    ledger.check_overlap()

    # 5. Each unit's kept text: the kit's complement (the join rule and its guard inside it), the producer's joins,
    # paragraphs flattened, section lines joined.
    require(not complement(s, ledger, start, units[0]['start'])[0].strip(), f'pg{n}: kept text before the first unit')
    clean, bodies_out, unit_report, joins, paragraphs, produced = [], [], [], [], [], 0
    for u in units:
        uid = u['unit_id']
        retained, seams, unit_joins = complement(s, ledger, u['start'], u['end'])
        join_guard(retained, seams, s)
        joins.extend(dict(unit_id=uid, **j) for j in unit_joins)
        retained, k = producer_joins(uid, retained, seams)
        produced += k
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{uid}: rendering changed text')
        for h in u['headings']:
            require(not flat(text).startswith(flat(h)), f'{uid}: heading survives')
        text, lines = join_runins(uid, text)
        for line in lines:  # every section line opens its paragraph once, its text on the next line
            require(len(re.findall('(?:^|\n\n)' + re.escape(line) + '\n(?=\\S)', text)) == 1,
                    f'{uid}: section line not joined to its text once: {line[:40]!r}')
        require(text.rsplit('\n\n', 1)[-1].split('\n', 1)[0] not in lines or '\n' in text.rsplit('\n\n', 1)[-1],
                f'{uid}: a section line ends the unit')
        # Every single-line paragraph of a heading's shape is pinned as kept on purpose (no heading survives alone).
        standing = [p for p in text.split('\n\n') if '\n' not in p and len(p.split()) <= HEADING_WORDS
                    and HEADING_SHAPE.fullmatch(p)]
        require(standing == KEPT_STANDALONE.get(uid, []),
                f'{uid}: heading-shaped paragraphs standing alone {standing}, pinned {KEPT_STANDALONE.get(uid, [])}')
        # A paragraph opening as a note ("_Note._—", "NOTE.--", …) is kept only where pinned (the titled note of 1871).
        runin_notes = [p[:40] for p in text.split('\n\n') if RUNIN_NOTE.match(p)]
        require(runin_notes == RUNIN_NOTES.get(uid, []), f'{uid}: paragraphs opening as a note {runin_notes}')
        stars = sum(1 for p in text.split('\n\n') if p == '* * * * *')
        require(stars == KEPT_ASTERISKS.get(uid, 0), f'{uid}: kept asterisk lines {stars}')
        cursor = u['start']
        for para in text.split('\n\n'):
            head = para.split()[0] if para.split() else ''
            at = s.find(head, cursor, u['end'])
            cursor = at + len(head) if at >= 0 else cursor
            paragraphs.append((uid, ledger.line(at) if at >= 0 else None, para))
        clean.extend([f'[[unit {uid} | {u["title"]}]]', text])
        bodies_out.append(text)
        unit_report.append(dict(unit_id=uid, work=u['work'], title=u['title'], locator=u['locator'], date=u['date'],
                                basis=BASIS[u['basis']], lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()), run_in_titles=lines,
                                kept_asterisk_lines=stars, raw_start=u['start'], raw_end=u['end']))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 6. The kit's guards, over regions found apart from the ledger.
    regions = guard_regions(n, s, start, end, units)
    # G1, paragraph by paragraph (O73 (b)): her own text is each unit's raw paragraphs, and the kept text its kept
    # paragraphs, so no shingle spans a paragraph break on either side.
    # A marker (a page marker, a note marker) carries no shingle of its own but splits the sentence it sits in: its
    # characters, by the guard's own regions, are masked with spaces (offsets kept) so that her own text runs across it,
    # as her kept text does, and the markers are not passed as regions.
    masked = list(s)
    for x, y, kind in regions:
        if kind in ('page_marker', 'note_marker'):
            masked[x:y] = ' ' * (y - x)
    masked = ''.join(masked)
    own = [(x, y) for u in units for x, y in paragraph_spans(s, u['start'], u['end'])]
    kept_paragraphs = [p for t in bodies_out for p in t.split('\n\n')]
    leak = leak_guard(masked, own, [r for r in regions if r[2] not in ('page_marker', 'note_marker')], kept_paragraphs)
    site_shapes = {'note_marker': NOTE_MARK[n], 'page_marker': PAGE_MARKER, 'asterisks': ASTERISKS,
                   'sidenote': re.compile(r'\[Sidenote:[^\]]*\]'), 'illustration': re.compile(r'\[Illustration[\s\S]*\]')}
    sites = site_exact(s, ledger, [r for r in regions if r[2] != 'envelope'], body, site_shapes)
    GUARD_NOTES.setdefault(n, {}).update(leak=leak, sites=sites)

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

    # 8. Contamination: per-category terms, then every stripped heading and sidenote (and each of its lines) as an
    # exact term.
    terms = dict(CONTAMINATION[n], envelope=COMMON_TERMS)
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip: {set(terms) - set(counts)}')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] in ('heading', 'sidenote'):
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraph_set = {flat(p) for p in body.split('\n\n')} | {flat(ln) for p in body.split('\n\n') for ln in p.split('\n')}
    kept_lines = {line for u in units for line in SECTION_LINES.get(u['unit_id'], [])}
    kept_lines |= {p for u in units for p in KEPT_STANDALONE.get(u['unit_id'], [])}
    heading_hits = sorted(t for t in heading_terms - kept_lines if t in paragraph_set or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    flat_body = flat(body)
    for p in KEPT_PARAGRAPHS[n]:
        require(p in flat_body, f'pg{n}: kept signature or date line missing {p!r}')

    # 8b. None of the stripped marks' shapes survives in the kept text: a numbered bracket, a braced token, a dagger,
    # a sidenote, a plan, a footnote label.
    for what, shape in (('note markers', r'\[\s*\d[\d\s]*\]'), ('braced tokens', r'\{[^{}\n]*\}'), ('daggers', '†'),
                        ('sidenotes', r'\[Sidenote'), ('plans', r'\[Illustration'), ('footnote labels', r'Footnote \d')):
        left = re.findall(shape, body)
        require(not left, f'pg{n}: {what} left in the kept text: {left[:5]}')

    # 9. Brackets kept (rule 4): an exact inventory.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS[n] and body.count('[') == len(kept_brackets) and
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
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores in '
                                 f'{WORK[n]}'))
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], edition=EDITION[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts), shapes=shapes,
        category_non_whitespace_chars=dict(chars),
        notes=dict(bodies_in_text=bodies, markers=markers, markers_inside_other_strips=skipped),
        kept_brackets=kept_brackets, space_before_punctuation=gaps, word_join_spaces_inserted=joins,
        producer_paragraph_joins=produced,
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
    require(manifest['figure_id'] == 'florence_nightingale', 'Manifest figure mismatch')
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
    require(manifest['exclusions'] == expected + EXCLUDED_WORKS, f'Manifest exclusions differ from ledger: {expected}')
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

# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# Every kind of text not hers, each found by guard_regions() from its own landmarks or shapes, never from the ledger or
# from STRIPS, UNITS or MARKER_NUMBERS, each kind's count pinned (LEAK_EXPECTED):
# - envelope: the text outside the kit's envelope;
# - each literal strip's kind: from a start landmark to the next landmark (the text that follows it), trailing space
#   removed (LEAK_REGIONS: landmarks of their own, the next landmark never one of the strips' end literals);
# - sidenote, illustration: by "[Sidenote" / "[Illustration" with space allowed after the bracket, to the bracket that
#   closes it; page_marker: any braced token on one line; asterisks: any line of asterisks; note_marker: any "[n]" with
#   space allowed, or the dagger; note: a paragraph opening "NOTE." after indentation, with the indented paragraphs
#   after it (Notes on Nursing), or a paragraph opening with the dagger (52653) - all outside the regions above;
# - heading: GUARD_HEADINGS, each heading paragraph's flattened text, found in order among the paragraphs outside the
#   regions above (a note marker ending it set aside); in To Her Nurses, by shape: a bare Roman numeral whose next
#   paragraph carries a year (the address's date line).
# The table sweep: every raw line inside a unit, outside every region, with a table's shape is a pinned display line.
LEAK_REGIONS = {
    SN: [('transcribers_note', 'Transcriber’s Note', 'SUBSIDIARY NOTES\n'), ('title_page', 'SUBSIDIARY NOTES\n\n  AS TO THE', 'CONTENTS.'),
         ('contents', 'CONTENTS.', 'ILLUSTRATION.'), ('illustration_list', 'ILLUSTRATION.', 'DIGEST.'),
         ('digest', 'DIGEST.', '_PRIVATE AND CONFIDENTIAL._\n\n\n\n\nTHOUGHTS SUBMITTED BY ORDER CONCERNING'),
         ('notes_section', 'FOOTNOTES:\n\n[1] According', 'SUBSIDIARY NOTES AS TO THE INTRODUCTION OF FEMALE '),
         ('table', '1 Head Nurse--Female.', 'With no number under 40 of patients to a ward, can'),
         ('table', '½ Head-Nurse--Female.', 'And the other ward of this Head Nurse ought to be '),
         ('table', '2 are on from 9 to 2, A. M.', 'The Head-Quarter room or ward is the one which has'),
         ('table', 'PATIENTS.              ATTENDANTS.', 'In the Lariboisière Hospital at Paris, where the w'),
         ('table', '1 Head Nurse,', 'For, as has been said, one bad case in each ward, '),
         ('table', '1 Female Head Nurse }', 'though this attendance would be more than sufficie'),
         ('table', 'Wards with 9 beds   =', 'It hence appears that, if works and site were both'),
         ('table', 'For each ward of 25 sick, 3 Orderlies', 'If two such are built in line, close to each'),
         ('table', '825\n', 'The comparative cost of wards with 9 beds and'),
         ('table', 'Wards with 9 beds        ', 'The cost of the administration per 1000 beds at Netley'),
         ('table', 'Netley                                           £', 'Some abatement would have to be made, as regards the'),
         ('table', 'Small wards, 2 Orderlies', '[Sidenote: 13. Hospital Floors.]'),
         ('table', 'Example.\n\n        COMPLETED YEARS', 'These principles, if admitted, would suggest the f'),
         ('table', 'A Sister watches in the female medical wards', 'An operation-case, or an extra bad or anxious case'),
         ('table', 'General Hospital, Fort Pitt', 'These cases are usually scattered through the ward'),
         ('separate_note', 'NOTE.\n\n_Mode of Cleaning Ward', 'III.--_Cautions in Hospital-Building.--Often repea'),
         ('notes_section', 'FOOTNOTES:\n\n[2] As little', 'LONDON:'),
         ('printer', 'LONDON:\n  PRINTED BY HARRISON AND SONS,\n  ST. MARTIN’S LANE, W.C.\n\n\n\n\n_PRIVATE',
          '_PRIVATE AND CONFIDENTIAL._'),
         ('contents', 'I. WAGES AND PROSPECTS OF NURSES.\n\nII. DESIRABILITY', 'I. WAGES AND PROSPECTS OF NURSES.'),
         ('outline', '1. With regard to kind?\n             2.', '[Sidenote: Kinds of possible assistance, three.]'),
         ('table', 'TABLES OF AGE AND DISTRIBUTION.', 'NOTE AS TO TEACHING NURSING.'),
         ('syllabus', '_Course of Instruction for the Class of Sick Nurses', 'FOOTNOTES:'),
         ('notes_section', 'FOOTNOTES:\n\n[21] If the sisters', None)],
    NN: [('producer_line', 'Produced by Jonathan Ingram', 'NOTES ON NURSING:\n\nWHAT IT IS, AND WHAT IT IS NOT.\n\nBY'),
         ('title_page', 'NOTES ON NURSING:\n\nWHAT IT IS, AND WHAT IT IS NOT.\n\nBY', 'PREFACE.'),
         ('contents', 'TABLE OF CONTENTS.', 'NOTES ON NURSING:'),
         ('table', "[Transcriber's Note: The tables below", 'NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES'),
         ('notes_section', 'FOOTNOTES\n\n[1]', 'PRINTED BY HARRISON AND SONS,'),
         ('back_matter', "PRINTED BY HARRISON AND SONS,\nST. MARTIN'S LANE, W.C.", None)],
    SS: [('title_page', 'SANITARY STATISTICS\n\nOF', '{3}'), ('appendix_i', 'APPENDIX I.', 'APPENDIX II.'),
         ('appendix_ii', 'APPENDIX II.', 'LONDON'), ('printer', 'LONDON\n\n Printed by GEORGE E. EYRE', 'TRANSCRIBER’S NOTE'),
         ('transcribers_note', 'TRANSCRIBER’S NOTE', None)],
    LI: [('title_page', 'LYING-IN INSTITUTIONS.\n\n\n\n\n                           LONDON: PRINTED BY',
          'If I may dedicate, without ‘permission,’ these sma'),
         ('table', '_Midwifery Statistics, King’s College Hospital._', 'Under these deplorable circumstances the closing o'),
         ('contents', 'CONTENTS.', 'LIST OF PLANS.'), ('plan_list', 'LIST OF PLANS.', 'NOTES ON LYING-IN INSTITUTIONS.'),
         ('table', 'TABLE I.—_Mortality after Childbirth in England, 1867_\n            (_Registrar',
          'The causes of mortality are also given in Table I.'),
         ('table', 'Accidents of childbirth                  3 per 1,000', 'The same Report gives the following puerperal deat'),
         ('table', 'Accidents of childbirth          3·22 per 1,000', 'An important element in the analysis of these deat'),
         ('table', '_Deaths from Accidents of Childbirth and Puerperal Diseases.', 'In other words, out of every 5,000 deliveries in t'),
         ('table', 'TABLE II.—_Table Showing the Mortality per Thousand after De', '_NORMAL MORTALITY AMONG LYING-IN WOMEN IN DIFFEREN'),
         ('table', 'TABLE III.—_Table Showing the Death-rate from all Causes amo', 'St. George’s Hospital Statistics for ‘the 6 years '),
         ('table', 'TABLE IV.—_Return of the Number of Admissions for Parturitio', 'In Liverpool workhouse lying-in wards (Table V.), '),
         ('table', 'TABLE V.—_Statistics of Midwifery Wards in Liverpool Workhouse for\n Thirteen',
          'And in 27 London workhouse infirmaries (Table VI.)'),
         ('table', 'TABLE VI.—_Mortality after Childbirth in Five Years, up to t', 'The City of London Lying-in Institution, during te'),
         ('table', 'TABLE VII.—_Mortality in Queen Charlotte’s Lying-in Hospital', 'The Rotunda Hospital, Dublin, with 6,521 deliverie'),
         ('table', 'TABLE VIII.—_Mortality per Thousand from all Causes after De', 'The lying-in wards of King’s College Hospital, yea'),
         ('table', 'TABLE IX.—_Mortality after Childbirth in Lying-in Ward, King', 'Lamentable as are these death-rates in many Britis'),
         ('table', 'TABLE X.—_Table Showing the Death-rate from all Causes among', 'The absolute loss of life in Parisian lying-in war'),
         ('table', 'TABLE XI.—_Mortality per Thousand among Lying-in Women at th', '_CLASSIFICATION OF CAUSES OF MORTALITY IN LYING-IN'),
         ('table', '_Mortality per 1,000._', 'We have already seen, as a result of Dr. Le Fort’s'),
         ('plan_key', '_A, A._ Accouchement Wards', 'The plan shows the relation of the delivery wards '),
         ('table', 'Table XIV.\n ┌', 'There are two camp hospitals for lying-in cases, c'),
         ('plan_key', 'A. Wards.', '_Proposed new Female Hospital at Portsmouth._—When'),
         ('table', '┌────────────────┬────────────────┬─────────────────────────', 'Is it not quite clear that some bad influence was '),
         ('table', 'Soldiers’ Wives’ Hospitals', 'This involves the question of management, which is'),
         ('table', '_Summary of Cases Delivered in the Lying-in Wards of Liverpo', 'Subjoined is also a Table of the deaths and causes'),
         ('table', '_Summary of Deaths and Causes of Death in the Lying-in Wards', 'Let us now see what the arrangements are for this '),
         ('table', 'TABLE XV., _abstracted from_ TABLES III. _and_ X., _showing ', 'The evidence is entirely in favour of home deliver'),
         ('table', 'TABLE XVI.—_Proposed Registry of Midwifery Cases._', 'For all this provision must be made. There are sca'),
         ('plan_key', 'REFERENCE.', 'APPENDIX.'),
         ('note', '_Note._—A society', 'LONDON: PRINTED BY\n                SPOTTISWOODE AND CO., NEW-STREET SQUARE\n'
                                       '                         AND PARLIAMENT STREET\n\n-----'),
         ('printer', 'LONDON: PRINTED BY\n                SPOTTISWOODE AND CO., NEW-STREET SQUARE\n'
                     '                         AND PARLIAMENT STREET\n\n-----', '-----\n\nFootnote 1:'),
         ('notes_section', '-----\n\nFootnote 1:', '------------------------------------------------------------------------\n\n\n\n\n'
                                                  '                     _MEDICAL'),
         ('back_matter', '------------------------------------------------------------------------\n\n\n\n\n'
                         '                     _MEDICAL', None)],
    TN: [('title_page', 'FLORENCE NIGHTINGALE\n\n                             TO HER NURSES', 'PREFACE'),
         ('preface', 'PREFACE', 'I\n\n\nLONDON, _May, 1872_.'), ('printer', '_Printed by_ R. & R. CLARK', 'FOOTNOTES:'),
         ('notes_section', 'FOOTNOTES:', '*       *       *       *       *'),
         ('transcribers_note', '*       *       *       *       *\n\nTypographical errors', None)],
}
GUARD_HEADINGS = {
    SN: ['_PRIVATE AND CONFIDENTIAL._', 'THOUGHTS SUBMITTED BY ORDER CONCERNING',
         'I. HOSPITAL-NURSES. II. NURSES IN CIVIL HOSPITALS. III. NURSES IN HER MAJESTY’S HOSPITALS.', 'I. HOSPITAL-NURSES.',
         'II. NURSES IN CIVIL HOSPITALS.', 'III. NURSES IN HER MAJESTY’S HOSPITALS.',
         'NOTE IN REGARD TO THE RUSSIAN NURSES EMPLOYED IN THE WAR-HOSPITALS OF THE CRIMEA.',
         'SUBSIDIARY NOTES AS TO THE INTRODUCTION OF FEMALE NURSING INTO MILITARY HOSPITALS IN PEACE AND IN WAR.',
         'I.', 'II.', '_Nurses._', 'III.', 'IV.',
         'ADDENDA WITH REGARD TO FEMALE NURSING IN A MILITARY HOSPITAL ON THE PAVILION OR LARIBOISIÈRE PLAN.',
         'ADDENDA AS TO MIXED NURSING BY NURSES AND ORDERLIES IN MILITARY HOSPITALS ON THE DOUBLE PAVILION PLAN.',
         'II. NURSE’S ROOM, &c.', 'III. REGULATIONS.',
         'ADDITIONAL HINTS AS TO PAVILION HOSPITALS SUGGESTED BY THE CONSTRUCTION OF THE LARIBOISIÈRE HOSPITAL AT PARIS.',
         'I.--_Ventilation._', 'II.--_Oiled Boards_ versus _Parquets_.',
         'III.--_Cautions in Hospital-Building.--Often repeated, but oftener neglected._', 'NOTE ON CONTAGION AND INFECTION.',
         'NOTE.', '_PRIVATE AND CONFIDENTIAL._', 'THOUGHTS SUBMITTED AS TO AN EVENTUAL NURSES’ PROVIDENT FUND.',
         'I. WAGES AND PROSPECTS OF NURSES.', 'II. DESIRABILITY OF SOME FURTHER PROVISION.', 'III. OF WHAT NATURE?',
         '1. With regard to kind.', '2. With regard to persons.', '3. With regard to objects.', 'Material objects.',
         'Sanitary objects.', 'Moral objects.', 'IV. RULES TO BE FOLLOWED IN GIVING ASSISTANCE.',
         'V. PROSPECTS OF EVENTUAL SUPPORT.', 'NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES IN GREAT BRITAIN.',
         'NOTE AS TO TEACHING NURSING.'],
    NN: ['PREFACE.', 'NOTES ON NURSING:', 'WHAT IT IS, AND WHAT IT IS NOT.', 'I. VENTILATION AND WARMING.',
         'II.--HEALTH OF HOUSES.', 'III. PETTY MANAGEMENT.', 'IV. NOISE.', 'V. VARIETY.', 'VI. TAKING FOOD.',
         'VII. WHAT FOOD?', 'VIII. BED AND BEDDING.', 'IX. LIGHT.', 'X. CLEANLINESS OF ROOMS AND WALLS.',
         'XI. PERSONAL CLEANLINESS.', 'XII. CHATTERING HOPES AND ADVICES.', 'XIII. OBSERVATION OF THE SICK.', 'CONCLUSION.',
         'APPENDIX.', 'NOTE AS TO THE NUMBER OF WOMEN EMPLOYED AS NURSES IN GREAT BRITAIN.'],
    SS: ['SANITARY STATISTICS OF NATIVE COLONIAL SCHOOLS AND HOSPITALS.', 'Colonial school returns.',
         'Colonial hospital returns.', 'Results.'],
    LI: ['PREFACE.', 'NOTES ON LYING-IN INSTITUTIONS.', '_MIDWIFERY STATISTICS._',
         '_NORMAL DEATH-RATE OF LYING-IN WOMEN IN ENGLAND._', '_NORMAL MORTALITY AMONG LYING-IN WOMEN IN DIFFERENT COUNTRIES._',
         '_OBJECTIONS TO THE DATA._', '_ESTIMATED APPROXIMATE HOME DEATH-RATE._', '_DEATH-RATES IN LYING-IN INSTITUTIONS._',
         '_CLASSIFICATION OF CAUSES OF MORTALITY IN LYING-IN INSTITUTIONS._',
         '_CAUSES OF HIGH DEATH-RATES IN LYING-IN INSTITUTIONS._',
         '_INFLUENCE OF CONSTRUCTION AND MANAGEMENT OF LYING-IN WARDS ON THE DEATH-RATE._',
         '_RESULTS OF IMPROVED LYING-IN WARD CONSTRUCTION._', '_SHOULD MEDICAL STUDENTS BE ADMITTED TO LYING-IN HOSPITAL PRACTICE?_',
         '_INFLUENCE OF TIME SPENT IN A LYING-IN WARD ON THE DEATH-RATE._',
         '_EFFECT OF GOOD MANAGEMENT ON THE SUCCESS OF LYING-IN ESTABLISHMENTS._', '_MANAGEMENT OF MILITARY LYING-IN WARDS._',
         '_RECAPITULATION._', '_CAN THE ARRANGEMENT AND MANAGEMENT OF LYING-IN INSTITUTIONS BE IMPROVED?_',
         'CHAPTER II. _CONSTRUCTION AND MANAGEMENT OF A LYING-IN INSTITUTION AND TRAINING SCHOOL FOR MIDWIVES AND MIDWIFERY '
         'NURSES._', 'I. _CONSTRUCTION OF A LYING-IN INSTITUTION._', '1. _How many Beds to a Ward?_',
         '2. _How many Wards to a Floor?_', '3. _How many Floors to a Pavilion (hut or cottage)?_',
         '4. _How much space to the Bed?_', '5. _How many Windows to a Bed?_', '6. _What are healthy Walls and Ceilings and Floors?_',
         '7. _What is a healthy and well-lighted Delivery Ward?_', '8. _Scullery, Lavatory, W.C._',
         '9. _How to Ventilate Lying-in Wards._', '10. _Furniture, Bedding, Linen._', '11. _Water Supply, Drainage, Washing._',
         '12. _Medical Officer’s Room and Waiting-room._', '13. _Segregation Ward._', '14. _Kitchen._', '_SITE._',
         'II. _MANAGEMENT._', '_III. TRAINING SCHOOL FOR MIDWIVES._', '_DESCRIPTION OF SKETCH-PLANS OF PROPOSED INSTITUTION._',
         'APPENDIX.', '_MIDWIFERY AS A CAREER FOR EDUCATED WOMEN._'],
}
ADDRESS_HEAD = re.compile(r'[IVX]+')
DATE_LINE = re.compile(r'(?:\S+ ){0,5}\S*(?<!\d)1[89]\d\d(?!\d)\S*(?: \S+){0,3}')  # at most ten words, a year among them
GUARD_SIDENOTE = re.compile(r'\[\s*Sidenote')
GUARD_ILLUSTRATION = re.compile(r'\[\s*Illustration')
GUARD_PAGE_MARKER = re.compile(r'\{[^{}\n]*\}')
GUARD_ASTERISKS = re.compile(r'(?m)^[ \t]*\*[* \t]*$')
GUARD_NOTE_MARK = re.compile(r'\[\s*\d[\d\s]*\]|†')
GUARD_NOTE_BLOCK = re.compile(r'[ \t]+NOTE\.')
GUARD_DAGGER = re.compile(r'[ \t]*†')
# A table-shaped line: a box-drawing character, a column bar, a rule line, a brace in a column, or a gap of three or
# more spaces between two printed characters.
TABLE_LINE = re.compile(r'(?m)^.*(?:[│┌├└┼┐┘┤┬┴─]|\||^[ \t]*[-—=]{3,}[ \t]*$|\S[ \t]*[{}][ \t]|\S {3,}\S).*$')
# Raw display lines kept on purpose that have a table's shape, per file (flattened): none expected but these.
KEPT_DISPLAY = {SN: ['″ in Linen Stores.'], NN: [], SS: [], LI: [], TN: ['* * * * *'] * 10}


def guard_regions(n, s, start, end, units):
    """G1 and G2 regions, from landmarks and shapes, never from the ledger: [(x, y, kind)], sorted."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, nxt in LEAK_REGIONS[n]:
        x = unique(s, first, start, end)
        y = unique(s, nxt, x + 1, end) if nxt else end
        regions.append((x, x + len(s[x:y].rstrip()), kind))

    def outside(x, y):
        return all(y <= a or x >= b for a, b, _ in regions)

    for kind, shape in (('sidenote', GUARD_SIDENOTE), ('illustration', GUARD_ILLUSTRATION)):
        for m in shape.finditer(s, start, end):
            if outside(m.start(), m.start() + 1):
                regions.append((m.start(), balanced(s, m.start(), '[', ']', end), kind))
    for kind, shape in (('page_marker', GUARD_PAGE_MARKER), ('asterisks', GUARD_ASTERISKS)):
        if kind == 'asterisks' and n == TN:
            continue  # kept as printed in the addresses (rule 10; the brief): counted per unit by the build
        for m in shape.finditer(s, start, end):
            x = m.start() + len(m.group()) - len(m.group().lstrip())
            y = x + len(m.group().strip())
            if y > x and outside(x, y):
                regions.append((x, y, kind))
    paras = paragraph_spans(s, start, end)
    for i, (x, y) in enumerate(paras):
        line_start = s.rfind('\n', 0, x) + 1
        if not outside(x, y):
            continue
        if GUARD_NOTE_BLOCK.match(s, line_start) and s[x:].startswith('NOTE.'):
            last = y
            for px, py in paras[i + 1:]:
                if all(ln.startswith('  ') for ln in s[s.rfind('\n', 0, px) + 1:py].split('\n')) and outside(px, py):
                    last = py
                else:
                    break
            regions.append((x, last, 'note'))
        elif GUARD_DAGGER.match(s, line_start) and s[x] == '†':
            regions.append((x, y, 'note'))
    # Headings.
    paras = [(x, y) for x, y in paragraph_spans(s, start, end) if outside(x, y)]
    if n == TN:
        for (x, y), (nx, ny) in zip(paras, paras[1:]):
            if ADDRESS_HEAD.fullmatch(s[x:y]) and DATE_LINE.fullmatch(flat(s[nx:ny])):
                regions.append((x, y, 'heading'))
    else:
        want, i = GUARD_HEADINGS[n], 0
        for x, y in paras:
            raw = s[x:y]
            mark = re.search(r'\[\d+\]$', raw)
            if mark:
                y, raw = x + mark.start(), raw[:mark.start()]
            if i < len(want) and flat(raw) == want[i]:
                regions.append((x, y, 'heading'))
                i += 1
        require(i == len(want), f'pg{n}: guard headings found {i} of {len(want)}; next {want[i:i + 1]}')
    for m in GUARD_NOTE_MARK.finditer(s, start, end):
        if outside(m.start(), m.end()):
            regions.append((m.start(), m.end(), 'note_marker'))
    found = Counter(k for _, _, k in regions)
    require(dict(found) == LEAK_EXPECTED[n], f'pg{n}: guard regions {dict(found)}')
    # The table sweep: no table-shaped raw line inside a unit survives outside the regions but the pinned display lines.
    lines = []
    for u in units:
        for m in TABLE_LINE.finditer(s, u['start'], u['end']):
            x = m.start() + len(m.group()) - len(m.group().lstrip())
            y = x + len(m.group().strip())
            if y > x and outside(x, y):
                lines.append(flat(m.group()))
    require(lines == KEPT_DISPLAY[n], f'pg{n}: table-shaped lines outside every region: {lines[:12]}')
    GUARD_NOTES.setdefault(n, {})['regions'] = dict(found)
    return sorted(regions)

# ───────────────────────── Pinned from the verified build, each reviewed ─────────────────────────
# Every ledger category's span count, per file.
EXPECTED_LEDGER = {
    SN: {'envelope': 2, 'transcribers_note': 1, 'title_page': 1, 'contents': 2, 'illustration_list': 1, 'digest': 1,
         'heading': 38, 'sidenote': 254, 'asterisks': 1, 'note_marker': 23, 'notes_section': 3, 'table': 16,
         'illustration': 1, 'separate_note': 1, 'printer': 1, 'outline': 1, 'syllabus': 1},
    NN: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'heading': 19, 'contents': 1, 'sidenote': 164,
         'note_marker': 40, 'note': 5, 'table': 1, 'notes_section': 1, 'back_matter': 1},
    SS: {'envelope': 2, 'title_page': 1, 'page_marker': 18, 'heading': 4, 'sidenote': 36, 'note_marker': 3, 'note': 3,
         'asterisks': 3, 'appendix_i': 1, 'appendix_ii': 1, 'printer': 1, 'transcribers_note': 1},
    LI: {'envelope': 2, 'title_page': 1, 'heading': 40, 'note_marker': 12, 'table': 23, 'contents': 1, 'plan_list': 1,
         'illustration': 8, 'plan_key': 3, 'note': 1, 'printer': 1, 'notes_section': 1, 'back_matter': 1},
    TN: {'envelope': 2, 'title_page': 1, 'preface': 1, 'heading': 7, 'note_marker': 6, 'printer': 1, 'notes_section': 1,
         'transcribers_note': 1},
}
# The guard's own region counts, per kind (written apart from EXPECTED_LEDGER; G2 then requires them equal, site by site).
LEAK_EXPECTED = {
    SN: {'envelope': 2, 'transcribers_note': 1, 'title_page': 1, 'contents': 2, 'illustration_list': 1, 'digest': 1,
         'notes_section': 3, 'table': 16, 'separate_note': 1, 'printer': 1, 'outline': 1, 'syllabus': 1,
         'sidenote': 254, 'illustration': 1, 'asterisks': 1, 'heading': 38, 'note_marker': 23},
    NN: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'table': 1, 'notes_section': 1,
         'back_matter': 1, 'sidenote': 164, 'note': 5, 'heading': 19, 'note_marker': 40},
    SS: {'envelope': 2, 'title_page': 1, 'appendix_i': 1, 'appendix_ii': 1, 'printer': 1, 'transcribers_note': 1,
         'sidenote': 36, 'page_marker': 18, 'asterisks': 3, 'note': 3, 'heading': 4, 'note_marker': 3},
    LI: {'envelope': 2, 'title_page': 1, 'table': 23, 'contents': 1, 'plan_list': 1, 'plan_key': 3, 'note': 1, 'printer': 1,
         'notes_section': 1, 'back_matter': 1, 'illustration': 8, 'heading': 40, 'note_marker': 12},
    TN: {'envelope': 2, 'title_page': 1, 'preface': 1, 'printer': 1, 'notes_section': 1, 'transcribers_note': 1,
         'heading': 7, 'note_marker': 6},
}
# Single-line paragraphs with a heading's shape kept on purpose, per unit, in order: her short paragraphs, the order
# she quotes (its heading and date), date lines and signatures (rule 6), the asterisk lines of the addresses (rule 10).
STARS = '* * * * *'
KEPT_STANDALONE = {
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
# Numeric paragraphs kept on purpose (the kit's numeric_guard): date lines (rule 6).
NUMERIC_KEPT = [('fn-sn-p5', '_January 23, 1858._', 'the Provident Fund paper\'s date line (rule 6)'),
                ('fn-tn-1873', '_May 23, 1873._', 'an address\'s date line (rule 6)'),
                ('fn-tn-1874', '_July 23rd, 1874._', 'an address\'s date line (rule 6)'),
                ('fn-tn-1876', '_April 28, 1876._', 'an address\'s date line (rule 6)')]
# Kept as printed (rule 6), each required in the kept text: signatures and date lines, the quoted statements' signatures.
KEPT_PARAGRAPHS = {
    SN: ['GENERAL ORDERS. _March 1856._', '“(Signed) THOMAS LONGMORE, “_Surgeon 19th Regiment_.”',
         '“(Signed) 173. W. J. NORTHCOTT, “A.W.M., M S.C.”', '_January 23, 1858._'],
    NN: [], SS: [],
    LI: ['MY DEAR SISTERS (or rather, Chers et très-honorés Confrères),'],
    TN: ['LONDON, _May, 1872_.', '_May 23, 1873._', '_July 23rd, 1874._', 'LONDON, _May 26, 1875_.', '_April 28, 1876._',
         '_Easter Eve, 1879_, 6 A.M.', 'LONDON, _May 16, 1888_.', 'FLORENCE NIGHTINGALE.', 'F. N.',
         'from your ever faithful old comrade,'],
}
# Brackets kept as printed (rule 4), each as flattened text, in order: her own asides and the uncertain-hand
# interpolations inside quotations.
KEPT_BRACKETS = {
    SN: ['[£31 per annum]', '[Take proper advice as to whether this maximum is too short. It is fully enough for Civil '
         'Hospitals, but Military Hospitals are in sundry respects essentially different.]',
         '[One Nurse to each ward is here allowed.]', '[_sic._]',
         '[so much the worse]', '[the inmates as]', '[the inmates]', '[the inmates]', '[The italics are not mine.]'],
    NN: [], SS: [],
    LI: ['[So also at the Midwives’ Clinique at Vienna.]',
         '[Dr. Le Fort says that the number of beds in each ward has since been reduced by a third.]',
         '[The ‘infection wards’ are nursed by ordinary nurses, and in cases of children by the parents.]',
         '[and—how many deaths?]',
         '[In ordinary army wooden huts, where the air comes in at every seam, this space may be less.]',
         '[A woman very much exhausted would be carried in the delivery bed to the bye-ward attached to each delivery '
         'ward.]', '[These lectures are given in the pupil midwives’ mess-room.]',
         '[Even those London Boards which are building their excellent new workhouse infirmaries in the country, are forced '
         'to keep their lying-in wards in the old workhouses in the town.]',
         '[Thirty-two single-bed wards, an administrator would say, would require sixteen nurses, independently of '
         'midwives!!]', '[That is, in each single-bed ward.]',
         '[Two experienced good nurses in addition might be necessary for the first year.]',
         '[For the _second_ year, if a portion of the pupils are to be made thorough midwives, and their time of training '
         'two years, possibly the deputy assistant midwife, and probably both the nurses, might be dispensed with. The '
         'second-year pupil midwives ought to be quite competent, each to be in charge of two or three first-year’s pupils '
         'and several patients, taking these patients from the beginning, and teaching pupils to handle new-born infants, '
         'look after ordinary lying-in cases, and the like; and most excellent practice it is for the young teachers.]'],
    TN: [],
}

# ───────────────────────── Contamination ─────────────────────────
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Footnote', 'FOOTNOTE', '[Illustration', 'Transcriber',
                'TRANSCRIBER', 'Produced by', 'Distributed Proofreading', 'Internet Archive', '[Sidenote']
CONTAMINATION = {
    SN: {'transcribers_note': ['Words in italics are marked', 'palpable printing errors'],
         'title_page': ['Presented by request to the Secretary of State'],
         'contents': ['Note on Observations by the Principal Medical Officer', 'SUGGESTIONS AS TO THE RULES'],
         'illustration_list': ['Lariboisière Hospital at Paris                     p. 63'],
         'digest': ['Twenty Observations on how to improve', 'Twenty-three Heads for Regulations'],
         'notes_section': ['According to Professor Pirogoff sick were almost daily sent', 'Confidential Report, which, in 1855',
                           'If the sisters and nurses, as a rule, were fed'],
         'table': ['Head Nurse--Female', 'ATTENDANTS', 'COMPLETED YEARS', '£427,775', 'Saving in giving it up', 'boys’ ward}',
                   'Medical Division', 'TABLES OF AGE AND DISTRIBUTION', 'Monmouth and Wales', 'Capitalized difference'],
         'illustration': ['Bureaux', 'Amphithèatres'], 'separate_note': ['Bethanien, Berlin', 'hair broom', 'ANNUALLY'],
         'printer': ['PRINTED BY HARRISON'], 'outline': ['″         persons?', '″ persons?'],
         'syllabus': ['Course of Instruction for the Class of Sick Nurses', 'Cutaneous Eruptions', 'apply Bandages'],
         'sidenote': ['Presumed Main Object', 'Kinds of possible assistance, three'], 'asterisks': ['*       *'],
         'note_marker': ['[1]', '[2]']},
    NN: {'producer_line': ['Jonathan Ingram'], 'title_page': ['The right of Translation is reserved', 'BOOKSELLER TO THE QUEEN'],
         'contents': ['TABLE OF CONTENTS'], 'table': ['TABLE A.', 'rotated through 90', 'Monmouth and Wales'],
         'notes_section': ['Curious deductions from an excessive death rate', 'A curious fact will be shown by Table A'],
         'back_matter': ['DESPATCHES OF VISCOUNT HARDINGE', 'EASY ANTHEMS', 'PEERAGE AND BARONETAGE'],
         'note': ['One word about pillows', 'Oh, leave these jargons', 'The effect of music upon the sick'],
         'sidenote': ['Disease a reparative process.'], 'note_marker': ['[1]', '[7]']},
    SS: {'title_page': ['M.D.CCC.LXIII.'], 'page_marker': ['{3}', '{12}'],
         'appendix_i': ['ATTENDANCE and MORTALITY at COLONIAL NATIVE SCHOOLS', 'Sub-table A1'],
         'appendix_ii': ['ROBT. BRADSHAW', 'Guardian of Aborigines', 'Remarks by the Rev. Mr. Ondoatjee'],
         'printer': ['SPOTTISWOODE'], 'transcribers_note': ['sanitarystatisti00nigh'],
         'note': ['People have been asked to assist in making', 'Meaning by “civilized,”'], 'note_marker': ['†'],
         'asterisks': ['*       *'], 'sidenote': ['Table G, p. 29']},
    LI: {'title_page': ['NEW-STREET SQUARE', 'LONGMANS, GREEN, AND CO.'],
         'contents': ['_Table of Midwifery Statistics, King’s College Hospital_'],
         'plan_list': ['QUEEN CHARLOTTE’S LYING-IN HOSPITAL, LONDON'],
         'table': ['│', 'TABLE I.—', '(_Registrar-General’s Thirtieth Annual Report_)', 'Proposed Registry of Midwifery Cases',
                   'Should any death take place in a woman discharged'],
         'illustration': ['HANHART', 'OMMANNEY', 'HÔPITAL DE LA CLINIQUE'],
         'plan_key': ['Accouchement Wards, used alternately', 'Spare Wards', 'Segregation Pavilion'],
         'printer': ['SPOTTISWOODE'], 'notes_section': ['Patient died on her way to the hospital'],
         'back_matter': ['MEDICAL and SURGICAL WORKS', 'GRAILY HEWITT', 'Typos fixed'], 'note_marker': ['[1]'],
         'note': ['A society has already existed', 'Attendance upon lectures during two winter sessions']},
    TN: {'title_page': ['MACMILLAN AND CO., LIMITED', 'A SELECTION FROM MISS NIGHTINGALE’S'],
         'preface': ['ROSALIND NASH', 'note on a prayer of St. Teresa'], 'printer': ['R. & R. CLARK'],
         'notes_section': ['EDITOR’S NOTE', 'Madame Caroline Werckner', 'Madre Santa Colomba'],
         'transcribers_note': ['Typographical errors corrected', 'heavenward=>'], 'note_marker': ['[2]', '[7]']},
}

# Source defects and the producer's interventions kept as printed (PENDING, rule 10): (file, exact literal, what it is).
PENDING_NOTES = [
    (NN, 'II. The very elements of what constitutes good nursing', 'the untitled opening of Notes on Nursing prints a '
     'numeral "II." opening a paragraph, and no "I."; kept as printed'),
    (NN, 'Their name is legion. * * *', 'asterisks inside a quotation in Ch. XII ("My advisers! Their name is legion. * * '
     '*"), her elision; kept as printed'),
    (SN, 'Variant spelling and inconsistent hyphenation are retained, a few\npalpable printing errors have been corrected.',
     'Subsidiary Notes: the producer corrected "a few palpable printing errors" (his note, stripped); his corrections '
     'stand in the kept text'),
    (SN, 'the * * officers', 'Subsidiary Notes, Mixed Nursing I: the elision "the * * officers" inside the Poor-Law '
     'regulation she quotes; kept as printed'),
    (SN, '(3.) The maximum salary shall not exceed £.', 'Subsidiary Notes IV.17 prints "The maximum salary shall not exceed '
     '£." with the sum blank; kept as printed'),
    (SS, 'Page 14. Comma was inserted', 'Sanitary Statistics: the producer\'s corrections listed in his notes (stripped) '
     'stand in the kept text'),
    (LI, '● Typos fixed; non-standard spelling and dialect retained.', 'Introductory Notes on Lying-in Institutions: the '
     'producer fixed typos (his note, stripped); his corrections stand in the kept text'),
    (TN, 'Typographical errors corrected by the etext transcriber:', 'To Her Nurses: the producer\'s listed corrections '
     '(stripped) stand in the kept text'),
    (TN, 'Amen in our hearts.\n\n\nI\n', 'the address of 1876 prints a section numeral "I" and no other; kept as printed'),
]

# Works fetched by the first fetch.sh and left out by the BUILD brief, recorded after the ledger's exclusions.
EXCLUDED_WORKS = [
    'pg12439 (Notes on Nursing, Appleton, New York, 1898): out by the BUILD brief: a New York reprint of the same work; one '
    'text per work (rule 12), the London first edition by her own publisher (pg17366) preferred.',
    'pg49833 (Directions for Cooking by Troops, Richmond, 1861): out by the BUILD brief: a Confederate pamphlet "prepared '
    'for the Army of Virginia" whose only words of hers are the chapters "Taking Food" and "What Food" of Notes on Nursing '
    '(rule 8 by analogy, a duplicate; rule 7, the rest is not hers).',
    'pg50432 (Workhouse Nursing, Macmillan, 1867): out by the BUILD brief: the Liverpool vestry\'s account of its '
    'experiment; her only words are a letter of 5 February 1864, about 600 words, inside another\'s narrative. Gutenberg '
    'credits her as author; the text names her only as that letter\'s signer. The volume is not her work (rule 7); her '
    'letter is not kept alone (rule 15). Its absence is recorded, not regretted.',
]


if __name__ == '__main__':
    main()
