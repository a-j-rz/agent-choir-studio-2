"""Aristotle C8 Stage 1: byte pins, frozen exact anchors, no fetching or models.
Run: PYTHONDONTWRITEBYTECODE=1 python corpora/aristotle/acquire.py
Owner amendments 1-3, 2026-12-07. Stage 2 is not part of this recipe.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique

BASE = Path(__file__).resolve().parent
SOURCES = {
    8438: 'a68264a6537bb58b899ed68e25d1c7d8ea1bcb3e9544b4d1b464f74d99c3d059',
    6762: '4b5f5d1bc2859780ba5954f5e98b5a8ebf0a0945ace77c861d5b164454155e9f',
    6763: '0ccc639a38f8d076ca8e86a6b210e8ccc374cf312ec374de5c141f67335b0d61',
    59058: '44c371cec84aa3c1f057ca75ca7d04fadb89e1e19b14dc43e612985ebb975127',
}
WORKS = {8438:'Nicomachean Ethics', 6762:'Politics', 6763:'Poetics', 59058:'History of Animals'}
ROMANS = 'I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII XXIV XXV XXVI XXVII XXVIII XXIX XXX XXXI XXXII XXXIII XXXIV XXXV XXXVI XXXVII'.split()
CHAPTER_COUNTS = {8438:[11,9,14,11,17,12,9,14,12,8], 6762:[13,12,18,16,12,8,17,7], 6763:[26], 59058:[14,12,17,11,28,30,11,29,37]}
CHAPTER_RE = {8438:r'(?m)^Chapter ([IVX]+)\.$',6762:r'(?m)^CHAPTER ([IVX]+)$',6763:r'(?m)^(\d{1,2})$',59058:r'(?m)^CHAPTER ([IVXL]+)\.$'}
BOOK_RE = {8438:r'(?m)^BOOK [IVX]+$',6762:r'(?m)^BOOK [IVX]+$',59058:r'(?m)^BOOK THE [A-Z]+\.$'}
NOTE = re.compile(r'\[(\d+)\]')
BODY = re.compile(r'(?m)^\[(\d+)\] ')
SECTION = re.compile(r'(?m)^(\d+)\. ')
BEKKER = re.compile(r'\[(?:Bekker )?[1I]\d{3}[ab]\]')
CONTAMINATION_TERMS = ['D. P. Chase','D P Chase','J. A. SMITH','Lindsay','LINDSAY','Gilbert Murray','G. M','Cresswell','R. C.','Schneider','Bekker','Ed. is','[Illustration','ERRONEOUSLY ASCRIBED','Posterior Analyt','TRANSCRIBER','Castor fiber','INDEX','NOTES','APPENDIX','Project Gutenberg','*** START OF','*** END OF']
CATEGORY_TERMS = {
    'gutenberg_header':['*** START OF','Project Gutenberg'], 'gutenberg_footer':['*** END OF','Project Gutenberg'],
    'front_matter':['J. A. SMITH','LINDSAY','G. M','R. C.','D. P. Chase','D P Chase','Lindsay','Gilbert Murray','Cresswell'],
    'translator_appendix':['APPENDIX','Posterior Analyt'], 'notes':['NOTES'],
    'illustration':['[Illustration'], 'edition_heading':['APPENDIX','Bekker'], 'edition_marker':['Ed. is'],
    'edition_note':['tr.:','***'], 'index':['INDEX'], 'spurious_book':['ERRONEOUSLY ASCRIBED'],
    'appendix':['APPENDIX','Schneider'], 'transcriber_corrections':['TRANSCRIBER'], 'footnote':['Castor fiber'],
    'heading':['BOOK THE FIRST.','CHAPTER I.','BOOK I\n','Chapter I.\n'],
    'note_marker':[], 'footnote_marker':[], 'section_number':[], 'bekker_marker':['Bekker'],
}
EXPECTED = {
    8438:{'heading':127,'note_marker':228,'illustration':1,'translator_appendix':1,'edition_heading':1},
    6762:{'heading':111,'bekker_marker':161,'edition_marker':1,'edition_note':1},
    6763:{'heading':26},
    59058:{'heading':198,'footnote':228,'footnote_marker':228,'section_number':962},
}
PLACEMENTS = Counter({(' ',' '):127,(' ','\n'):19,('\n',' '):12,('\n','\n'):1,(' ','.'):1,('-',' '):1})
EXCEPTIONS = {
    '[1257b]': ('value.\n[1257b]\n\nMoney','value.\n\nMoney'),
    '[1269a]': ('each [1269a]. other','each. other'),
    '[1329a]': ('husband-[1329a] men','husband-men'),
}
E_SHA = {'E1':'bb5d3e2370999fc589917041add57015e56b22c5446bc673d211a78fc783cf9f','E2':'fdd91119437abc7687f2d59719c27a56970f07d2f734da20053d0e207fb39326','E3':'7c43f1025064f2a313498e771edca239baea46e164370428c418b4b162f0e8e9'}

ENVELOPES = {
    8438: ('*** START OF THE PROJECT GUTENBERG EBOOK THE NICOMACHEAN ETHICS OF ARISTOTLE ***', '*** END OF THE PROJECT GUTENBERG EBOOK THE NICOMACHEAN ETHICS OF ARISTOTLE ***'),
    6762: ('*** START OF THE PROJECT GUTENBERG EBOOK POLITICS: A TREATISE ON GOVERNMENT ***', '*** END OF THE PROJECT GUTENBERG EBOOK POLITICS: A TREATISE ON GOVERNMENT ***'),
    6763: ('*** START OF THE PROJECT GUTENBERG EBOOK ARISTOTLE ON THE ART OF POETRY ***', '*** END OF THE PROJECT GUTENBERG EBOOK ARISTOTLE ON THE ART OF POETRY ***'),
    59058: ("*** START OF THE PROJECT GUTENBERG EBOOK ARISTOTLE'S HISTORY OF ANIMALS ***", "*** END OF THE PROJECT GUTENBERG EBOOK ARISTOTLE'S HISTORY OF ANIMALS ***"),
}
FRONT_TITLES = {8438:'\nARISTOTLE’S ETHICS\n', 6762:'\nA TREATISE ON GOVERNMENT\n\n\n\n\n', 6763:'\nARISTOTLE ON THE ART OF POETRY\n', 59058:'\nTHE HISTORY OF ANIMALS.\n'}
# Frozen exact anchors, selected from the byte-pinned texts at recipe authoring.
# Each anchor is (literal, offset within literal, strip length); no LF line inputs.
INVENTORY = {8438: {'units': [('eth-01',
                   ('BOOK I\n\nChapter I.\n\n\nEvery art, and every science ', 0, 0),
                   [('heading', ('book', 'BOOK I'), ('BOOK I', 0, 6)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4)),
                    ('note_marker', 18, ('[18]', 0, 4)),
                    ('note_marker', 19, ('[19]', 0, 4)),
                    ('note_marker', 20, ('[20]', 0, 4)),
                    ('note_marker', 21, ('[21]', 0, 4)),
                    ('note_marker', 22, ('[22]', 0, 4)),
                    ('note_marker', 23, ('[23]', 0, 4)),
                    ('note_marker', 24, ('[24]', 0, 4)),
                    ('note_marker', 25, ('[25]', 0, 4)),
                    ('note_marker', 26, ('[26]', 0, 4)),
                    ('note_marker', 27, ('[27]', 0, 4)),
                    ('note_marker', 28, ('[28]', 0, 4)),
                    ('note_marker', 29, ('[29]', 0, 4)),
                    ('note_marker', 30, ('[30]', 0, 4)),
                    ('note_marker', 31, ('[31]', 0, 4)),
                    ('note_marker', 32, ('[32]', 0, 4)),
                    ('note_marker', 33, ('[33]', 0, 4)),
                    ('note_marker', 34, ('[34]', 0, 4)),
                    ('note_marker', 35, ('[35]', 0, 4)),
                    ('note_marker', 36, ('[36]', 0, 4)),
                    ('note_marker', 37, ('[37]', 0, 4)),
                    ('note_marker', 38, ('[38]', 0, 4)),
                    ('note_marker', 39, ('[39]', 0, 4)),
                    ('note_marker', 40, ('[40]', 0, 4)),
                    ('note_marker', 41, ('[41]', 0, 4)),
                    ('note_marker', 42, ('[42]', 0, 4)),
                    ('note_marker', 43, ('[43]', 0, 4)),
                    ('note_marker', 44, ('[44]', 0, 4)),
                    ('note_marker', 45, ('[45]', 0, 4))]),
                  ('eth-02',
                   ('BOOK II\n\nChapter I.\n\n\nWell: human Excellence is of', 0, 0),
                   [('heading', ('book', 'BOOK II'), ('BOOK II', 0, 7)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4)),
                    ('note_marker', 18, ('[18]', 0, 4)),
                    ('note_marker', 19, ('[19]', 0, 4)),
                    ('note_marker', 20, ('[20]', 0, 4)),
                    ('note_marker', 21, ('[21]', 0, 4)),
                    ('note_marker', 22, ('[22]', 0, 4)),
                    ('note_marker', 23, ('[23]', 0, 4)),
                    ('note_marker', 24, ('[24]', 0, 4))]),
                  ('eth-03',
                   ('BOOK III\n\nChapter I.\n\nNow since Virtue is concerne', 0, 0),
                   [('heading', ('book', 'BOOK III'), ('BOOK III', 0, 8)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11)),
                    ('heading', ('chapter', 'XII'), ('Chapter XII.', 0, 12)),
                    ('heading', ('chapter', 'XIII'), ('Chapter XIII.', 0, 13)),
                    ('heading', ('chapter', 'XIV'), ('Chapter XIV.', 0, 12)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4)),
                    ('note_marker', 18, ('[18]', 0, 4)),
                    ('note_marker', 19, ('[19]', 0, 4)),
                    ('note_marker', 20, ('[20]', 0, 4)),
                    ('note_marker', 21, ('[21]', 0, 4)),
                    ('note_marker', 22, ('[22]', 0, 4)),
                    ('note_marker', 23, ('[23]', 0, 4)),
                    ('note_marker', 24, ('[24]', 0, 4))]),
                  ('eth-04',
                   ('BOOK IV\n\nChapter I.\n\n\nWe will next speak of Libera', 0, 0),
                   [('heading', ('book', 'BOOK IV'), ('BOOK IV', 0, 7)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11))]),
                  ('eth-05',
                   ('BOOK V\n\nChapter I.\n\n\nNow the points for our enquir', 0, 0),
                   [('heading', ('book', 'BOOK V'), ('BOOK V', 0, 6)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11)),
                    ('heading', ('chapter', 'XII'), ('Chapter XII.', 0, 12)),
                    ('heading', ('chapter', 'XIII'), ('Chapter XIII.', 0, 13)),
                    ('heading', ('chapter', 'XIV'), ('Chapter XIV.', 0, 12)),
                    ('heading', ('chapter', 'XV'), ('Chapter XV.', 0, 11)),
                    ('heading', ('chapter', 'XVI'), ('Chapter XVI.', 0, 12)),
                    ('heading', ('chapter', 'XVII'), ('Chapter XVII.', 0, 13)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4)),
                    ('note_marker', 18, ('[18]', 0, 4)),
                    ('note_marker', 19, ('[19]', 0, 4)),
                    ('note_marker', 20, ('[20]', 0, 4)),
                    ('note_marker', 21, ('[21]', 0, 4)),
                    ('note_marker', 22, ('[22]', 0, 4)),
                    ('note_marker', 23, ('[23]', 0, 4)),
                    ('note_marker', 24, ('[24]', 0, 4)),
                    ('note_marker', 25, ('[25]', 0, 4)),
                    ('note_marker', 26, ('[26]', 0, 4)),
                    ('note_marker', 27, ('[27]', 0, 4)),
                    ('note_marker', 28, ('[28]', 0, 4)),
                    ('note_marker', 29, ('[29]', 0, 4)),
                    ('note_marker', 30, ('[30]', 0, 4)),
                    ('illustration', None, ('[Illustration]', 0, 14))]),
                  ('eth-06',
                   ('BOOK VI\n\nChapter I.\n\n\nHaving stated in a former pa', 0, 0),
                   [('heading', ('book', 'BOOK VI'), ('BOOK VI', 0, 7)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11)),
                    ('heading', ('chapter', 'XII'), ('Chapter XII.', 0, 12)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4)),
                    ('note_marker', 18, ('[18]', 0, 4)),
                    ('note_marker', 19, ('[19]', 0, 4)),
                    ('note_marker', 20, ('[20]', 0, 4)),
                    ('note_marker', 21, ('[21]', 0, 4)),
                    ('note_marker', 22, ('[22]', 0, 4)),
                    ('note_marker', 23, ('[23]', 0, 4)),
                    ('note_marker', 24, ('[24]', 0, 4)),
                    ('note_marker', 25, ('[25]', 0, 4)),
                    ('note_marker', 26, ('[26]', 0, 4)),
                    ('note_marker', 27, ('[27]', 0, 4)),
                    ('note_marker', 28, ('[28]', 0, 4)),
                    ('note_marker', 29, ('[29]', 0, 4)),
                    ('note_marker', 30, ('[30]', 0, 4)),
                    ('note_marker', 31, ('[31]', 0, 4)),
                    ('note_marker', 32, ('[32]', 0, 4)),
                    ('note_marker', 33, ('[33]', 0, 4)),
                    ('note_marker', 34, ('[34]', 0, 4)),
                    ('note_marker', 35, ('[35]', 0, 4)),
                    ('note_marker', 36, ('[36]', 0, 4)),
                    ('note_marker', 37, ('[37]', 0, 4)),
                    ('note_marker', 38, ('[38]', 0, 4)),
                    ('note_marker', 39, ('[39]', 0, 4)),
                    ('note_marker', 40, ('[40]', 0, 4)),
                    ('note_marker', 41, ('[41]', 0, 4)),
                    ('note_marker', 42, ('[42]', 0, 4)),
                    ('note_marker', 43, ('[43]', 0, 4)),
                    ('note_marker', 44, ('[44]', 0, 4)),
                    ('note_marker', 45, ('[45]', 0, 4)),
                    ('note_marker', 46, ('[46]', 0, 4)),
                    ('note_marker', 47, ('[47]', 0, 4)),
                    ('note_marker', 48, ('[48]', 0, 4)),
                    ('note_marker', 49, ('[49]', 0, 4)),
                    ('note_marker', 50, ('[50]', 0, 4)),
                    ('note_marker', 51, ('[51]', 0, 4)),
                    ('note_marker', 52, ('[52]', 0, 4)),
                    ('note_marker', 53, ('[53]', 0, 4)),
                    ('note_marker', 54, ('[54]', 0, 4)),
                    ('note_marker', 55, ('[55]', 0, 4)),
                    ('note_marker', 56, ('[56]', 0, 4)),
                    ('note_marker', 57, ('[57]', 0, 4)),
                    ('note_marker', 58, ('[58]', 0, 4)),
                    ('translator_appendix',
                     None,
                     ('APPENDIX\n'
                      '\n'
                      'On ἐπισπήμη, from I. Post. Analyt. chap. i. and ii.\n'
                      '\n'
                      '\n'
                      '(Such parts only are translated as throw light on the Ethics.)\n'
                      '\n'
                      'All teaching, and all intellectual learning, proceeds on the basis of\n'
                      'previous knowledge, as will appear on an examination of all. The\n'
                      'Mathematical Sciences, and every other system, draw their conclusions\n'
                      'in this method. So too of reasonings, whether by syllogism, or\n'
                      'induction: for both teach through what is previously known, the former\n'
                      'assuming the premisses as from wise men, the latter proving universals\n'
                      'from the evidentness of the particulars. In like manner too\n'
                      'rhetoricians persuade, either through examples (which amounts to\n'
                      'induction), or through enthymemes (which amounts to syllogism).\n'
                      '\n'
                      ' CHAP. II\n'
                      '\n'
                      '\n'
                      'Well, we suppose that we _know_ things (in the strict and proper sense\n'
                      'of the word) when we suppose ourselves to know the cause by reason of\n'
                      'which the thing is to be the cause of it; and that this cannot be\n'
                      'otherwise. It is plain that the idea intended to be conveyed by the\n'
                      'term _knowing_ is something of this kind; because they who do not\n'
                      'really know suppose themselves thus related to the matter in hand and\n'
                      'they who do know really are so that of whatsoever there is properly\n'
                      'speaking Knowledge this cannot be otherwise than it is Whether or no\n'
                      'there is another way of knowing we will say afterwards, but we do say\n'
                      'that we know through demonstration, by which I mean a syllogism apt to\n'
                      'produce Knowledge, i.e. in right of which through having it, we know.\n'
                      '\n'
                      'If Knowledge then is such as we have described it, the Knowledge\n'
                      'produced by demonstrative reasoning must be drawn from premisses _true_\n'
                      'and _first_, and _incapable of syllogistic proof_, and _better known_,\n'
                      'and _prior in order of time_, and _causes of the conclusion_, for so\n'
                      'the principles will be akin to the conclusion demonstrated.\n'
                      '\n'
                      '(Syllogism, of course there may be without such premisses, but it will\n'
                      'not be demonstration because it will not produce knowledge).\n'
                      '\n'
                      '_True_, they must be, because it is impossible to know that which is\n'
                      'not.\n'
                      '\n'
                      '_First_, that is indemonstrable, because, if demonstrable, he cannot be\n'
                      'said to _know_ them who has no demonstration of them for knowing such\n'
                      'things as are demonstrable is the same as having demonstration of them.\n'
                      '\n'
                      '_Causes_ they must be, and _better known_, and _prior_ in time,\n'
                      '_causes_, because we then know when we are acquainted with the cause,\n'
                      'and _prior_, if causes, and _known beforehand_, not merely comprehended\n'
                      'in idea but known to exist (The terms prior, and better known, bear two\n'
                      'senses for _prior by nature_ and _prior relatively to ourselves_ are\n'
                      'not the same, nor _better known by nature_, and _better known to us_ I\n'
                      'mean, by _prior_ and _better known relatively to ourselves_, such\n'
                      'things as are nearer to sensation, but abstractedly so such as are\n'
                      'further Those are furthest which are most universal those nearest which\n'
                      'are particulars, and these are mutually opposed.)\n'
                      '\n'
                      'And by _first_, I mean _principles akin to the conclusion_, for\n'
                      'principle means the same as first And the principle or first step in\n'
                      'demonstration is a proposition incapable of syllogistic proof, _i.e._\n'
                      'one to which there is none prior. Now of such syllogistic principles I\n'
                      'call that a θέσις which you cannot demonstrate, and which is\n'
                      'unnecessary with a view to learning something else. That which is\n'
                      'necessary in order to learn something else is an Axiom.\n'
                      '\n'
                      'Further, since one is to believe and know the thing by having a\n'
                      'syllogism of the kind called demonstration, and what constitutes it to\n'
                      'be such is the nature of the premisses, it is necessary not merely to\n'
                      '_know before_, but to _know better than the conclusion_, either all or\n'
                      'at least some of, the principles, because that which is the cause of a\n'
                      'quality inhering in something else always inheres itself more as the\n'
                      'cause of our loving is itself more lovable. So, since the principles\n'
                      'are the cause of our knowing and behoving we know and believe them\n'
                      'more, because by reason of them we know also the conclusion following.\n'
                      '\n'
                      'Further: the man who is to have the Knowledge which comes through\n'
                      'demonstration must not merely know and believe his principles better\n'
                      'than he does his conclusion, but he must believe nothing more firmly\n'
                      'than the contradictories of those principles out of which the contrary\n'
                      'fallacy may be constructed: since he who _knows_, is to be simply and\n'
                      'absolutely infallible.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n',
                      0,
                      4389))]),
                  ('eth-07',
                   ('BOOK VII\n\nChapter I.\n\n\nNext we must take a differe', 0, 0),
                   [('heading', ('book', 'BOOK VII'), ('BOOK VII', 0, 8)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4)),
                    ('note_marker', 18, ('[18]', 0, 4)),
                    ('note_marker', 19, ('[19]', 0, 4)),
                    ('note_marker', 20, ('[20]', 0, 4)),
                    ('edition_heading',
                     '12–15 (Bekker)',
                     ('APPENDIX.\nBook VII. Chapters 12 to 15. (Bekker.)\n', 0, 49))]),
                  ('eth-08',
                   ('BOOK VIII\n\nChapter I.\n\n\nNext would seem properly t', 0, 0),
                   [('heading', ('book', 'BOOK VIII'), ('BOOK VIII', 0, 9)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11)),
                    ('heading', ('chapter', 'XII'), ('Chapter XII.', 0, 12)),
                    ('heading', ('chapter', 'XIII'), ('Chapter XIII.', 0, 13)),
                    ('heading', ('chapter', 'XIV'), ('Chapter XIV.', 0, 12)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3))]),
                  ('eth-09',
                   ('BOOK IX\n\nChapter I.\n\n\nWell, in all the Friendships', 0, 0),
                   [('heading', ('book', 'BOOK IX'), ('BOOK IX', 0, 7)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('heading', ('chapter', 'IX'), ('Chapter IX.', 0, 11)),
                    ('heading', ('chapter', 'X'), ('Chapter X.', 0, 10)),
                    ('heading', ('chapter', 'XI'), ('Chapter XI.', 0, 11)),
                    ('heading', ('chapter', 'XII'), ('Chapter XII.', 0, 12)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3))]),
                  ('eth-10',
                   ('BOOK X\n\nChapter I.\n\n\nNext, it would seem, follows ', 0, 0),
                   [('heading', ('book', 'BOOK X'), ('BOOK X', 0, 6)),
                    ('heading', ('chapter', 'I'), ('Chapter I.', 0, 10)),
                    ('heading', ('chapter', 'II'), ('Chapter II.', 0, 11)),
                    ('heading', ('chapter', 'III'), ('Chapter III.', 0, 12)),
                    ('heading', ('chapter', 'IV'), ('Chapter IV.', 0, 11)),
                    ('heading', ('chapter', 'V'), ('Chapter V.', 0, 10)),
                    ('heading', ('chapter', 'VI'), ('Chapter VI.', 0, 11)),
                    ('heading', ('chapter', 'VII'), ('Chapter VII.', 0, 12)),
                    ('heading', ('chapter', 'VIII'), ('Chapter VIII.', 0, 13)),
                    ('note_marker', 1, ('[1]', 0, 3)),
                    ('note_marker', 2, ('[2]', 0, 3)),
                    ('note_marker', 3, ('[3]', 0, 3)),
                    ('note_marker', 4, ('[4]', 0, 3)),
                    ('note_marker', 5, ('[5]', 0, 3)),
                    ('note_marker', 6, ('[6]', 0, 3)),
                    ('note_marker', 7, ('[7]', 0, 3)),
                    ('note_marker', 8, ('[8]', 0, 3)),
                    ('note_marker', 9, ('[9]', 0, 3)),
                    ('note_marker', 10, ('[10]', 0, 4)),
                    ('note_marker', 11, ('[11]', 0, 4)),
                    ('note_marker', 12, ('[12]', 0, 4)),
                    ('note_marker', 13, ('[13]', 0, 4)),
                    ('note_marker', 14, ('[14]', 0, 4)),
                    ('note_marker', 15, ('[15]', 0, 4)),
                    ('note_marker', 16, ('[16]', 0, 4)),
                    ('note_marker', 17, ('[17]', 0, 4))])],
        'end': ('NOTES\n\nBOOK I\n\n\n[1] For this term, as here employe', 0, 0),
        'trailing': [('notes', ('NOTES\n\nBOOK I\n\n\n[1] For this term, as here employe', 0, 0))],
        'extra': {'E1': 'There are people who have a notion that Reciprocation is simply just,\n'
                        'as the Pythagoreans said: for they defined the Just simply and without\n'
                        'qualification as “That which reciprocates with another.” But this\n'
                        'simple Reciprocation will not fit on either to the Distributive Just,\n'
                        'or the Corrective (and yet this is the interpretation they put on the\n'
                        'Rhadamanthian rule of Just,\n'
                        '\n'
                        'If a man should suffer what he hath done, then there would be\n'
                        'straightforward justice;”)',
                  'E2': '[Again, since a man may do unjust acts and not yet have formed a\n'
                        'character of injustice, the question arises whether a man is unjust in\n'
                        'each particular form of injustice, say a thief, or adulterer, or\n'
                        'robber, by doing acts of a given character.\n'
                        '\n'
                        'We may say, I think, that this will not of itself make any difference;\n'
                        'a man may, for instance, have had connection with another’s wife,\n'
                        'knowing well with whom he was sinning, but he may have done it not of\n'
                        'deliberate choice but from the impulse of passion: of course he acts\n'
                        'unjustly, but he has not necessarily formed an unjust character: that\n'
                        'is, he may have stolen yet not be a thief; or committed an act of\n'
                        'adultery but still not be an adulterer, and so on in other cases which\n'
                        'might be enumerated.]',
                  'E3': 'To consider the subject of Pleasure and Pain falls within the province\n'
                        'of the Social-Science Philosopher, since he it is who has to fix the\n'
                        'Master-End which is to guide us in dominating any object absolutely\n'
                        'evil or good.\n'
                        '\n'
                        'But we may say more: an enquiry into their nature is absolutely\n'
                        'necessary. First, because we maintained that Moral Virtue and Moral\n'
                        'Vice are both concerned with Pains and Pleasures: next, because the\n'
                        'greater part of mankind assert that Happiness must include Pleasure\n'
                        '(which by the way accounts for the word they use, μακάριος; χαίρειν\n'
                        'being the root of that word).\n'
                        '\n'
                        'Now some hold that no one Pleasure is good, either in itself or as a\n'
                        'matter of result, because Good and Pleasure are not identical. Others\n'
                        'that some Pleasures are good but the greater number bad. There is yet a\n'
                        'third view; granting that every Pleasure is good, still the Chief Good\n'
                        'cannot possibly be Pleasure.\n'
                        '\n'
                        'In support of the first opinion (that Pleasure is utterly not-good) it\n'
                        'is urged that:\n'
                        '\n'
                        '1. Every Pleasure is a sensible process towards a complete state; but\n'
                        'no such process is akin to the end to be attained: _e.g._ no process of\n'
                        'building to the completed house.\n'
                        '\n'
                        '2. The man of Perfected Self-Mastery avoids Pleasures.\n'
                        '\n'
                        '3. The man of Practical Wisdom aims at avoiding Pain, not at attaining\n'
                        'Pleasure.\n'
                        '\n'
                        '4. Pleasures are an impediment to thought, and the more so the more\n'
                        'keenly they are felt. An obvious instance will readily occur.\n'
                        '\n'
                        '5. Pleasure cannot be referred to any Art: and yet every good is the\n'
                        'result of some Art.\n'
                        '\n'
                        '6. Children and brutes pursue Pleasures.\n'
                        '\n'
                        'In support of the second (that not all Pleasures are good), That there\n'
                        'are some base and matter of reproach, and some even hurtful: because\n'
                        'some things that are pleasant produce disease.\n'
                        '\n'
                        'In support of the third (that Pleasure is not the Chief Good), That it\n'
                        'is not an End but a process towards creating an End.\n'
                        '\n'
                        'This is, I think, a fair account of current views on the matter.\n'
                        '\n'
                        'But that the reasons alleged do not prove it either to be not-good or\n'
                        'the Chief Good is plain from the following considerations.\n'
                        '\n'
                        'First. Good being either absolute or relative, of course the natures\n'
                        'and states embodying it will be so too; therefore also the movements\n'
                        'and the processes of creation. So, of those which are thought to be bad\n'
                        'some will be bad absolutely, but relatively not bad, perhaps even\n'
                        'choice-worthy; some not even choice-worthy relatively to any particular\n'
                        'person, only at certain times or for a short time but not in themselves\n'
                        'choice-worthy.\n'
                        '\n'
                        'Others again are not even Pleasures at all though they produce that\n'
                        'impression on the mind: all such I mean as imply pain and whose purpose\n'
                        'is cure; those of sick people, for instance.\n'
                        '\n'
                        'Next, since Good may be either an active working or a state, those\n'
                        '[κινήσεις or γενέσεις] which tend to place us in our natural state are\n'
                        'pleasant incidentally because of that tendency: but the active working\n'
                        'is really in the desires excited in the remaining (sound) part of our\n'
                        'state or nature: for there are Pleasures which have no connection with\n'
                        'pain or desire: the acts of contemplative intellect, for instance, in\n'
                        'which case there is no deficiency in the nature or state of him who\n'
                        'performs the acts.\n'
                        '\n'
                        'A proof of this is that the same pleasant thing does not produce the\n'
                        'sensation of Pleasure when the natural state is being filled up or\n'
                        'completed as when it is already in its normal condition: in this latter\n'
                        'case what give the sensation are things pleasant _per se_, in the\n'
                        'former even those things which are contrary. I mean, you find people\n'
                        'taking pleasure in sharp or bitter things of which no one is naturally\n'
                        'or in itself pleasant; of course not therefore the Pleasures arising\n'
                        'from them, because it is obvious that as is the classification of\n'
                        'pleasant things such must be that of the Pleasures arising from them.\n'
                        '\n'
                        'Next, it does not follow that there must be something else better than\n'
                        'any given pleasure because (as some say) the End must be better than\n'
                        'the process which creates it. For it is not true that all Pleasures are\n'
                        'processes or even attended by any process, but (some are) active\n'
                        'workings or even Ends: in fact they result not from our coming to be\n'
                        'something but from our using our powers. Again, it is not true that the\n'
                        'End is, in every case, distinct from the process: it is true only in\n'
                        'the case of such processes as conduce to the perfecting of the natural\n'
                        'state.\n'
                        '\n'
                        'For which reason it is wrong to say that Pleasure is “a sensible\n'
                        'process of production.” For “process etc.” should be substituted\n'
                        '“active working of the natural state,” for “sensible” “unimpeded.” The\n'
                        'reason of its being thought to be a “process etc.” is that it is good\n'
                        'in the highest sense: people confusing “active working” and “process,”\n'
                        'whereas they really are distinct.\n'
                        '\n'
                        'Next, as to the argument that there are bad Pleasures because some\n'
                        'things which are pleasant are also hurtful to health, it is the same as\n'
                        'saying that some healthful things are bad for “business.” In this\n'
                        'sense, of course, both may be said to be bad, but then this does not\n'
                        'make them out to be bad _simpliciter_: the exercise of the pure\n'
                        'Intellect sometimes hurts a man’s health: but what hinders Practical\n'
                        'Wisdom or any state whatever is, not the Pleasure peculiar to, but some\n'
                        'Pleasure foreign to it: the Pleasures arising from the exercise of the\n'
                        'pure Intellect or from learning only promote each.\n'
                        '\n'
                        'Next. “No Pleasure is the work of any Art.” What else would you expect?\n'
                        'No active working is the work of any Art, only the faculty of so\n'
                        'working. Still the perfumer’s Art or the cook’s are thought to belong\n'
                        'to Pleasure.\n'
                        '\n'
                        'Next. “The man of Perfected Self-Mastery avoids Pleasures.” “The man of\n'
                        'Practical Wisdom aims at escaping Pain rather than at attaining\n'
                        'Pleasure.”\n'
                        '\n'
                        '“Children and brutes pursue Pleasures.”\n'
                        '\n'
                        'One answer will do for all.\n'
                        '\n'
                        'We have already said in what sense all Pleasures are good _per se_ and\n'
                        'in what sense not all are good: it is the latter class that brutes and\n'
                        'children pursue, such as are accompanied by desire and pain, that is\n'
                        'the bodily Pleasures (which answer to this description) and the\n'
                        'excesses of them: in short, those in respect of which the man utterly\n'
                        'destitute of Self-Control is thus utterly destitute. And it is the\n'
                        'absence of the pain arising from these Pleasures that the man of\n'
                        'Practical Wisdom aims at. It follows that these Pleasures are what the\n'
                        'man of Perfected Self-Mastery avoids: for obviously he has Pleasures\n'
                        'peculiarly his own.\n'
                        '\n'
                        'Then again, it is allowed that Pain is an evil and a thing to be\n'
                        'avoided partly as bad _per se_, partly as being a hindrance in some\n'
                        'particular way. Now the contrary of that which is to be avoided, _quâ_\n'
                        'it is to be avoided, _i.e._ evil, is good. Pleasure then must be _a_\n'
                        'good.\n'
                        '\n'
                        'The attempted answer of Speusippus, “that Pleasure may be opposed and\n'
                        'yet not contrary to Pain, just as the greater portion of any magnitude\n'
                        'is contrary to the less but only opposed to the exact half,” will not\n'
                        'hold: for he cannot say that Pleasure is identical with evil of any\n'
                        'kind.\n'
                        '\n'
                        'Again. Granting that some Pleasures are low, there is no reason why\n'
                        'some particular Pleasure may not be very good, just as some particular\n'
                        'Science may be although there are some which are low.\n'
                        '\n'
                        'Perhaps it even follows, since each state may have active working\n'
                        'unimpeded, whether the active workings of all be Happiness or that of\n'
                        'some one of them, that this active working, if it be unimpeded, must be\n'
                        'choice-worthy: now Pleasure is exactly this. So that the Chief Good may\n'
                        'be Pleasure of some kind, though most Pleasures be (let us assume) low\n'
                        '_per se_.\n'
                        '\n'
                        'And for this reason all men think the happy life is pleasant, and\n'
                        'interweave Pleasure with Happiness. Reasonably enough: because\n'
                        'Happiness is perfect, but no impeded active working is perfect; and\n'
                        'therefore the happy man needs as an addition the goods of the body and\n'
                        'the goods external and fortune that in these points he may not be\n'
                        'fettered. As for those who say that he who is being tortured on the\n'
                        'wheel, or falls into great misfortunes is happy provided only he be\n'
                        'good, they talk nonsense, whether they mean to do so or not. On the\n'
                        'other hand, because fortune is needed as an addition, some hold good\n'
                        'fortune to be identical with Happiness: which it is not, for even this\n'
                        'in excess is a hindrance, and perhaps then has no right to be called\n'
                        'good fortune since it is good only in so far as it contributes to\n'
                        'Happiness.\n'
                        '\n'
                        'The fact that all animals, brute and human alike, pursue Pleasure, is\n'
                        'some presumption of its being in a sense the Chief Good;\n'
                        '\n'
                        '(“There must be something in what most folks say,”) only as one and the\n'
                        'same nature or state neither is nor is thought to be the best, so\n'
                        'neither do all pursue the same Pleasure, Pleasure nevertheless all do.\n'
                        'Nay further, what they pursue is, perhaps, not what they think nor what\n'
                        'they would say they pursue, but really one and the same: for in all\n'
                        'there is some instinct above themselves. But the bodily Pleasures have\n'
                        'received the name exclusively, because theirs is the most frequent form\n'
                        'and that which is universally partaken of; and so, because to many\n'
                        'these alone are known they believe them to be the only ones which\n'
                        'exist.\n'
                        '\n'
                        'It is plain too that, unless Pleasure and its active working be good,\n'
                        'it will not be true that the happy man’s life embodies Pleasure: for\n'
                        'why will he want it on the supposition that it is not good and that he\n'
                        'can live even with Pain? because, assuming that Pleasure is not good,\n'
                        'then Pain is neither evil nor good, and so why should he avoid it?\n'
                        '\n'
                        'Besides, the life of the good man is not more pleasurable than any\n'
                        'other unless it be granted that his active workings are so too.\n'
                        '\n'
                        'Some enquiry into the bodily Pleasures is also necessary for those who\n'
                        'say that some Pleasures, to be sure, are highly choice-worthy (the good\n'
                        'ones to wit), but not the bodily Pleasures; that is, those which are\n'
                        'the object-matter of the man utterly destitute of Self-Control.\n'
                        '\n'
                        'If so, we ask, why are the contrary Pains bad? they cannot be (on their\n'
                        'assumption) because the contrary of bad is good.\n'
                        '\n'
                        'May we not say that the necessary bodily Pleasures are good in the\n'
                        'sense in which that which is not-bad is good? or that they are good\n'
                        'only up to a certain point? because such states or movements as cannot\n'
                        'have too much of the better cannot have too much of Pleasure, but those\n'
                        'which can of the former can also of the latter. Now the bodily\n'
                        'Pleasures do admit of excess: in fact the low bad man is such because\n'
                        'he pursues the excess of them instead of those which are necessary\n'
                        '(meat, drink, and the objects of other animal appetites do give\n'
                        'pleasure to all, but not in right manner or degree to all). But his\n'
                        'relation to Pain is exactly the contrary: it is not excessive Pain, but\n'
                        'Pain at all, that he avoids [which makes him to be in this way too a\n'
                        'bad low man], because only in the case of him who pursues excessive\n'
                        'Pleasure is Pain contrary to excessive Pleasure.\n'
                        '\n'
                        'It is not enough however merely to state the truth, we should also show\n'
                        'how the false view arises; because this strengthens conviction. I mean,\n'
                        'when we have given a probable reason why that impresses people as true\n'
                        'which really is not true, it gives them a stronger conviction of the\n'
                        'truth. And so we must now explain why the bodily Pleasures appear to\n'
                        'people to be more choice-worthy than any others.\n'
                        '\n'
                        'The first obvious reason is, that bodily Pleasure drives out Pain; and\n'
                        'because Pain is felt in excess men pursue Pleasure in excess, _i.e._\n'
                        'generally bodily Pleasure, under the notion of its being a remedy for\n'
                        'that Pain. These remedies, moreover, come to be violent ones; which is\n'
                        'the very reason they are pursued, since the impression they produce on\n'
                        'the mind is owing to their being looked at side by side with their\n'
                        'contrary.\n'
                        '\n'
                        'And, as has been said before, there are the two following reasons why\n'
                        'bodily Pleasure is thought to be not-good.\n'
                        '\n'
                        '1. Some Pleasures of this class are actings of a low nature, whether\n'
                        'congenital as in brutes, or acquired by custom as in low bad men.\n'
                        '\n'
                        '2. Others are in the nature of cures, cures that is of some deficiency;\n'
                        'now of course it is better to have [the healthy state] originally than\n'
                        'that it should accrue afterwards.\n'
                        '\n'
                        '(But some Pleasures result when natural states are being perfected:\n'
                        'these therefore are good as a matter of result.)\n'
                        '\n'
                        'Again, the very fact of their being violent causes them to be pursued\n'
                        'by such as can relish no others: such men in fact create violent\n'
                        'thirsts for themselves (if harmless ones then we find no fault, if\n'
                        'harmful then it is bad and low) because they have no other things to\n'
                        'take pleasure in, and the neutral state is distasteful to some people\n'
                        'constitutionally; for toil of some kind is inseparable from life, as\n'
                        'physiologists testify, telling us that the acts of seeing or hearing\n'
                        'are painful, only that we are used to the pain and do not find it out.\n'
                        '\n'
                        'Similarly in youth the constant growth produces a state much like that\n'
                        'of vinous intoxication, and youth is pleasant. Again, men of the\n'
                        'melancholic temperament constantly need some remedial process (because\n'
                        'the body, from its temperament, is constantly being worried), and they\n'
                        'are in a chronic state of violent desire. But Pleasure drives out Pain;\n'
                        'not only such Pleasure as is directly contrary to Pain but even any\n'
                        'Pleasure provided it be strong: and this is how men come to be utterly\n'
                        'destitute of Self-Mastery, _i.e._ low and bad.\n'
                        '\n'
                        'But those Pleasures which are unconnected with Pains do not admit of\n'
                        'excess: _i.e._ such as belong to objects which are naturally pleasant\n'
                        'and not merely as a matter of result: by the latter class I mean such\n'
                        'as are remedial, and the reason why these are thought to be pleasant is\n'
                        'that the cure results from the action in some way of that part of the\n'
                        'constitution which remains sound. By “pleasant naturally” I mean such\n'
                        'as put into action a nature which is pleasant.\n'
                        '\n'
                        'The reason why no one and the same thing is invariably pleasant is that\n'
                        'our nature is, not simple, but complex, involving something different\n'
                        'from itself (so far as we are corruptible beings). Suppose then that\n'
                        'one part of this nature be doing something, this something is, to the\n'
                        'other part, unnatural: but, if there be an equilibrium of the two\n'
                        'natures, then whatever is being done is indifferent. It is obvious that\n'
                        'if there be any whose nature is simple and not complex, to such a being\n'
                        'the same course of acting will always be the most pleasurable.\n'
                        '\n'
                        'For this reason it is that the Divinity feels Pleasure which is always\n'
                        'one, _i.e._ simple: not motion merely but also motionlessness acts, and\n'
                        'Pleasure resides rather in the absence than in the presence of motion.\n'
                        '\n'
                        'The reason why the Poet’s dictum “change is of all things most\n'
                        'pleasant” is true, is “a baseness in our blood;” for as the bad man is\n'
                        'easily changeable, bad must be also the nature that craves change,\n'
                        '_i.e._ it is neither simple nor good.\n'
                        '\n'
                        'We have now said our say about Self-Control and its opposite; and about\n'
                        'Pleasure and Pain. What each is, and how the one set is good the other\n'
                        'bad. We have yet to speak of Friendship.',
                  'E3_heading': 'APPENDIX.\nBook VII. Chapters 12 to 15. (Bekker.)\n',
                  'note_inventory': {'I': [1,
                                           2,
                                           3,
                                           4,
                                           5,
                                           6,
                                           7,
                                           8,
                                           9,
                                           10,
                                           11,
                                           12,
                                           13,
                                           14,
                                           15,
                                           16,
                                           17,
                                           18,
                                           19,
                                           20,
                                           21,
                                           22,
                                           23,
                                           24,
                                           25,
                                           26,
                                           27,
                                           28,
                                           29,
                                           30,
                                           31,
                                           32,
                                           33,
                                           34,
                                           35,
                                           36,
                                           37,
                                           38,
                                           39,
                                           40,
                                           41,
                                           42,
                                           43,
                                           44,
                                           45],
                                     'II': [1,
                                            2,
                                            3,
                                            4,
                                            5,
                                            6,
                                            7,
                                            8,
                                            9,
                                            10,
                                            11,
                                            12,
                                            13,
                                            14,
                                            15,
                                            16,
                                            17,
                                            18,
                                            19,
                                            20,
                                            21,
                                            22,
                                            24],
                                     'III': [1,
                                             2,
                                             3,
                                             4,
                                             5,
                                             6,
                                             7,
                                             8,
                                             9,
                                             10,
                                             11,
                                             12,
                                             13,
                                             14,
                                             15,
                                             16,
                                             17,
                                             18,
                                             19,
                                             20,
                                             21,
                                             22,
                                             23,
                                             24],
                                     'V': [1,
                                           2,
                                           3,
                                           4,
                                           5,
                                           6,
                                           7,
                                           8,
                                           9,
                                           10,
                                           11,
                                           12,
                                           13,
                                           14,
                                           15,
                                           16,
                                           17,
                                           18,
                                           19,
                                           20,
                                           21,
                                           22,
                                           23,
                                           24,
                                           25,
                                           26,
                                           27,
                                           28,
                                           29,
                                           30],
                                     'VI': [1,
                                            2,
                                            3,
                                            4,
                                            5,
                                            6,
                                            7,
                                            8,
                                            9,
                                            10,
                                            11,
                                            12,
                                            13,
                                            14,
                                            15,
                                            16,
                                            17,
                                            18,
                                            19,
                                            20,
                                            21,
                                            22,
                                            23,
                                            24,
                                            25,
                                            26,
                                            27,
                                            28,
                                            29,
                                            30,
                                            31,
                                            32,
                                            33,
                                            34,
                                            35,
                                            36,
                                            37,
                                            38,
                                            39,
                                            40,
                                            41,
                                            42,
                                            43,
                                            44,
                                            45,
                                            46,
                                            47,
                                            48,
                                            49,
                                            50,
                                            51,
                                            52,
                                            53,
                                            55,
                                            56,
                                            57,
                                            58],
                                     'VII': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20],
                                     'VIII': [1, 2, 3, 4, 5, 6, 7, 8, 9],
                                     'IX': [1, 2],
                                     'X': [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17]}}},
 6762: {'units': [('pol-1',
                   ('BOOK I\n\n\n\n\nCHAPTER I\n\n\nAs we see that every city i', 0, 0),
                   [('heading', ('book', 'BOOK I'), ('BOOK I', 0, 6)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK I\n\n\n\n\nCHAPTER I\n\n\nAs we see that every city is a society, and e', 11, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     (' each of these things which are mentioned.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'Now if in this particular science any one wou',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     ('instrument for use, separate from the body.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'But whether any person is such by nature, and',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('y one, then it is just to make him a slave.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'But it is not difficult to perceive that thos',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     ('uced to\n'
                      'slavery by the law, or by conquest.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'It is evident from what has been said, that a',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('heading', ('chapter', 'IX'), ('CHAPTER IX', 0, 10)),
                    ('heading',
                     ('chapter', 'X'),
                     ('nlimited in its extent, but has its bounds.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER X\n'
                      '\n'
                      '\n'
                      'We have now determined what was before doubtf',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'XI'),
                     (' of money-making it is most\n'
                      'against nature.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XI\n'
                      '\n'
                      '\n'
                      'Having already sufficiently considered the ge',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'XII'),
                     ('s confine themselves to this province only.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XII\n'
                      '\n'
                      '\n'
                      'There are then three parts of domestic govern',
                      48,
                      11)),
                    ('heading', ('chapter', 'XIII'), ('CHAPTER XIII', 0, 12)),
                    ('bekker_marker', ('[Bekker 1252a]', '1252a'), ('[Bekker 1252a] ', 0, 15)),
                    ('bekker_marker', ('[1252b]', '1252b'), ('[1252b] ', 0, 8)),
                    ('bekker_marker', ('[1253a]', '1253a'), ('[1253a] ', 0, 8)),
                    ('bekker_marker', ('[1253b]', '1253b'), ('[1253b] ', 0, 8)),
                    ('bekker_marker', ('[1254a]', '1254a'), ('[1254a] ', 0, 8)),
                    ('bekker_marker', ('[1254b]', '1254b'), ('[1254b] ', 0, 8)),
                    ('bekker_marker', ('[1255a]', '1255a'), ('[1255a] ', 0, 8)),
                    ('bekker_marker', ('[1255b]', '1255b'), ('[1255b] ', 0, 8)),
                    ('bekker_marker', ('[1256a]', '1256a'), ('[1256a] ', 0, 8)),
                    ('bekker_marker', ('[1256b]', '1256b'), ('[1256b] ', 0, 8)),
                    ('bekker_marker', ('[1257a]', '1257a'), (' [1257a]', 0, 8)),
                    ('bekker_marker', ('[1257b]', '1257b'), ('[1257b]\n', 0, 8)),
                    ('bekker_marker', ('[1258b]', '1258b'), ('[1258b] ', 0, 8)),
                    ('bekker_marker', ('[1259b]', '1259b'), ('[1259b] ', 0, 8)),
                    ('bekker_marker', ('[I259b]', '1259b'), ('[I259b] ', 0, 8)),
                    ('bekker_marker', ('[1260a]', '1260a'), ('[1260a] ', 0, 8)),
                    ('bekker_marker', ('[1260b]', '1260b'), ('[1260b] ', 0, 8)),
                    ('edition_marker', 'Ed. ', ('Ed. ', 0, 4))]),
                  ('pol-2',
                   ('BOOK II\n\n\n\n\nCHAPTER I\n\n\nSince then we propose to i', 0, 0),
                   [('heading', ('book', 'BOOK II'), ('BOOK II', 0, 7)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK II\n\n\n\n\nCHAPTER I\n\n\nSince then we propose to inquire what civil s', 12, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     ('e laws which are proposed in that treatise?\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'Now as a community of wives is attended with ',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     ('ncerning a\n'
                      'community of wives and children.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'We proceed next to consider in what manner pr',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('d others which are\n'
                      'not of less consequence.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'It is also nearly the same in the treatise up',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     ('\n'
                      'concerning government in his book of Laws.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'There are also some other forms of government',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('heading', ('chapter', 'IX'), ('CHAPTER IX', 0, 10)),
                    ('heading',
                     ('chapter', 'X'),
                     ('nt; for these seem the chief defects in it.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER X\n'
                      '\n'
                      '\n'
                      'The government of Crete bears a near resembla',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'XI'),
                     (' And thus much for the government of\n'
                      'Crete.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XI\n'
                      '\n'
                      '\n'
                      'The government of Carthage seems well establi',
                      48,
                      10)),
                    ('heading', ('chapter', 'XII'), ('CHAPTER XII', 0, 11)),
                    ('bekker_marker', ('[1261a]', '1261a'), ('[1261a] ', 0, 8)),
                    ('bekker_marker', ('[1261b]', '1261b'), ('[1261b] ', 0, 8)),
                    ('bekker_marker', ('[1262a]', '1262a'), ('[1262a] ', 0, 8)),
                    ('bekker_marker', ('[1262b]', '1262b'), ('[1262b] ', 0, 8)),
                    ('bekker_marker', ('[1263a]', '1263a'), ('[1263a] ', 0, 8)),
                    ('bekker_marker', ('[1263b]', '1263b'), ('[1263b] ', 0, 8)),
                    ('bekker_marker', ('[1264a]', '1264a'), ('[1264a] ', 0, 8)),
                    ('bekker_marker', ('[1264b]', '1264b'), (' [1264b]', 0, 8)),
                    ('bekker_marker', ('[1265a]', '1265a'), ('[1265a] ', 0, 8)),
                    ('bekker_marker', ('[1265b]', '1265b'), ('[1265b] ', 0, 8)),
                    ('bekker_marker', ('[1266a]', '1266a'), ('[1266a] ', 0, 8)),
                    ('bekker_marker', ('[1267a]', '1267a'), ('[1267a] ', 0, 8)),
                    ('bekker_marker', ('[1268a]', '1268a'), ('[1268a] ', 0, 8)),
                    ('bekker_marker', ('[1268b]', '1268b'), ('[1268b] ', 0, 8)),
                    ('bekker_marker', ('[1269a]', '1269a'), (' [1269a]', 0, 8)),
                    ('bekker_marker', ('[1269b]', '1269b'), ('[1269b] ', 0, 8)),
                    ('bekker_marker', ('[1270a]', '1270a'), ('[1270a] ', 0, 8)),
                    ('bekker_marker', ('[1270b]', '1270b'), (' [1270b]', 0, 8)),
                    ('bekker_marker', ('[1271a]', '1271a'), ('[1271a] ', 0, 8)),
                    ('bekker_marker', ('[1271b]', '1271b'), ('[1271b] ', 0, 8)),
                    ('bekker_marker', ('[1272a]', '1272a'), ('[1272a] ', 0, 8)),
                    ('bekker_marker', ('[1272b]', '1272b'), (' [1272b]', 0, 8)),
                    ('bekker_marker', ('[1273a]', '1273a'), ('[1273a] ', 0, 8)),
                    ('bekker_marker', ('[1273b]', '1273b'), ('[1273b] ', 0, 8)),
                    ('bekker_marker', ('[1274a]', '1274a'), ('[1274a] ', 0, 8)),
                    ('bekker_marker', ('[1274b]', '1274b'), (' [1274b]', 0, 8))]),
                  ('pol-3',
                   ('BOOK III\n\n\n\n\nCHAPTER I\n\n\nEvery one who inquires in', 0, 0),
                   [('heading', ('book', 'BOOK III'), ('BOOK III', 0, 8)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK III\n\n\n\n\nCHAPTER I\n\n\nEvery one who inquires into the nature of gov', 13, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     (' in themselves to all the\n'
                      'purposes of life.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'In common use they define a citizen to be one',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     (' far it is the same, and how far\n'
                      'different.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'But with respect to citizens there is a doubt',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('either alone\n'
                      'or in conjunction with others.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'Having established these points, we proceed n',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     (', whereas a city is a community of freemen.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'Having established these particulars, we come',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('heading', ('chapter', 'IX'), ('CHAPTER IX', 0, 10)),
                    ('heading',
                     ('chapter', 'X'),
                     ('ent each party says\n'
                      'something that is just.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER X\n'
                      '\n'
                      '\n'
                      'It may also be a doubt where the supreme powe',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'XI'),
                     ('ill happen which we have already mentioned.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XI\n'
                      '\n'
                      '\n'
                      'Other particulars we will consider separately',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'XII'),
                     ('t will have good laws, a bad one, bad ones.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XII\n'
                      '\n'
                      '\n'
                      'Since in every art and science the end aimed ',
                      48,
                      11)),
                    ('heading', ('chapter', 'XIII'), ('CHAPTER XIII', 0, 12)),
                    ('heading', ('chapter', 'XIV'), ('CHAPTER XIV', 0, 11)),
                    ('heading',
                     ('chapter', 'XV'),
                     ('aster of a family in his own city or state.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XV\n'
                      '\n'
                      '\n'
                      'But the different sorts of kingly governments',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'XVI'),
                     ('nysius asked for guards, to allow\n'
                      'him such.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XVI\n'
                      '\n'
                      '\n'
                      '[1287a] We will next consider the absolute mo',
                      48,
                      11)),
                    ('heading',
                     ('chapter', 'XVII'),
                     ('s which are usually made to a kingly power.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XVII\n'
                      '\n'
                      '\n'
                      'Probably what we have said may be true of som',
                      48,
                      12)),
                    ('heading', ('chapter', 'XVIII'), ('CHAPTER XVIII', 0, 13)),
                    ('bekker_marker', ('[1275b]', '1275b'), ('[1275b] ', 0, 8)),
                    ('bekker_marker', ('[1276a]', '1276a'), ('[1276a] ', 0, 8)),
                    ('bekker_marker', ('[1276b]', '1276b'), ('[1276b] ', 0, 8)),
                    ('bekker_marker', ('[1277a]', '1277a'), ('[1277a] ', 0, 8)),
                    ('bekker_marker', ('[1277b]', '1277b'), ('[1277b] ', 0, 8)),
                    ('bekker_marker', ('[1278a]', '1278a'), ('[1278a] ', 0, 8)),
                    ('bekker_marker', ('[1278b]', '1278b'), ('[1278b] ', 0, 8)),
                    ('bekker_marker', ('[1279a]', '1279a'), (' [1279a]', 0, 8)),
                    ('bekker_marker', ('[1279b]', '1279b'), ('[1279b] ', 0, 8)),
                    ('bekker_marker', ('[1280b]', '1280b'), ('[1280b] ', 0, 8)),
                    ('bekker_marker', ('[1281a]', '1281a'), ('[1281a] ', 0, 8)),
                    ('bekker_marker', ('[1282a]', '1282a'), ('[1282a] ', 0, 8)),
                    ('bekker_marker', ('[1283a]', '1283a'), ('[1283a] ', 0, 8)),
                    ('bekker_marker', ('[1283b]', '1283b'), ('[1283b] ', 0, 8)),
                    ('bekker_marker', ('[1284a]', '1284a'), ('[1284a] ', 0, 8)),
                    ('bekker_marker', ('[1284b]', '1284b'), ('[1284b] ', 0, 8)),
                    ('bekker_marker', ('[1285a]', '1285a'), ('[1285a] ', 0, 8)),
                    ('bekker_marker', ('[1285b]', '1285b'), ('[1285b] ', 0, 8)),
                    ('bekker_marker', ('[1286a]', '1286a'), ('[1286a] ', 0, 8)),
                    ('bekker_marker', ('[1286b]', '1286b'), ('[1286b] ', 0, 8)),
                    ('bekker_marker', ('[1287a]', '1287a'), ('[1287a] ', 0, 8)),
                    ('bekker_marker', ('[1287b]', '1287b'), ('[1287b] ', 0, 8)),
                    ('bekker_marker', ('[1288a]', '1288a'), ('[1288a] ', 0, 8)),
                    ('bekker_marker', ('[1288b]', '1288b'), ('[1288b] ', 0, 8))]),
                  ('pol-4',
                   ('BOOK IV\n\n\n\n\nCHAPTER I\n\n\nIn every art and science w', 0, 0),
                   [('heading', ('book', 'BOOK IV'), ('BOOK IV', 0, 7)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK IV\n\n\n\n\nCHAPTER I\n\n\nIn every art and science which is not convers', 12, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     ('ments there are many species, not one only.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'Since, then, according to our first method in',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     ('escribe the several species of\n'
                      'democracies.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'Of the different species of oligarchies one i',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('ve\n'
                      'brought about a revolution in the state.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'It is evident from what has been said, that t',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     ('to the\n'
                      'last-mentioned class of democracies.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'There are besides two other states, a democra',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('heading', ('chapter', 'IX'), ('CHAPTER IX', 0, 10)),
                    ('heading',
                     ('chapter', 'X'),
                     ('ate or aristocracy ought to be established.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER X\n'
                      '\n'
                      '\n'
                      'It now remains to treat of a tyranny; not tha',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'XI'),
                     ('annies,\n'
                      'their principles, and their causes.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XI\n'
                      '\n'
                      '\n'
                      'We proceed now to inquire what form of govern',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'XII'),
                     (' circumstances and for particular purposes.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XII\n'
                      '\n'
                      '\n'
                      'After what has been said, it follows that we ',
                      48,
                      11)),
                    ('heading', ('chapter', 'XIII'), ('CHAPTER XIII', 0, 12)),
                    ('heading', ('chapter', 'XIV'), ('CHAPTER XIV', 0, 11)),
                    ('heading',
                     ('chapter', 'XV'),
                     (' any state, and in whose hands it\n'
                      'shall be.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XV\n'
                      '\n'
                      '\n'
                      'We now proceed to consider the choice of magi',
                      48,
                      10)),
                    ('heading', ('chapter', 'XVI'), ('CHAPTER XVI', 0, 11)),
                    ('bekker_marker', ('[1289a]', '1289a'), (' [1289a]', 0, 8)),
                    ('bekker_marker', ('[1289b]', '1289b'), ('[1289b] ', 0, 8)),
                    ('bekker_marker', ('[1290a]', '1290a'), (' [1290a]', 0, 8)),
                    ('bekker_marker', ('[1290b]', '1290b'), (' [1290b]', 0, 8)),
                    ('bekker_marker', ('[1291a]', '1291a'), ('[1291a] ', 0, 8)),
                    ('bekker_marker', ('[1291b]', '1291b'), (' [1291b]', 0, 8)),
                    ('bekker_marker', ('[1292a]', '1292a'), (' [1292a]', 0, 8)),
                    ('bekker_marker', ('[1292b]', '1292b'), ('[1292b] ', 0, 8)),
                    ('bekker_marker', ('[1293a]', '1293a'), ('[1293a] ', 0, 8)),
                    ('bekker_marker', ('[1293b]', '1293b'), ('[1293b] ', 0, 8)),
                    ('bekker_marker', ('[1294a]', '1294a'), ('[1294a] ', 0, 8)),
                    ('bekker_marker', ('[1294b]', '1294b'), ('[1294b] ', 0, 8)),
                    ('bekker_marker', ('[1295a]', '1295a'), ('[1295a] ', 0, 8)),
                    ('bekker_marker', ('[1295b]', '1295b'), ('[1295b] ', 0, 8)),
                    ('bekker_marker', ('[1296a]', '1296a'), ('[1296a] ', 0, 8)),
                    ('bekker_marker', ('[1296b]', '1296b'), ('[1296b] ', 0, 8)),
                    ('bekker_marker', ('[1297a]', '1297a'), ('[1297a] ', 0, 8)),
                    ('bekker_marker', ('[1297b]', '1297b'), ('[1297b] ', 0, 8)),
                    ('bekker_marker', ('[1298a]', '1298a'), ('[1298a] ', 0, 8)),
                    ('bekker_marker', ('[1298b]', '1298b'), ('[1298b] ', 0, 8)),
                    ('bekker_marker', ('[1299a]', '1299a'), ('[1299a] ', 0, 8)),
                    ('bekker_marker', ('[1299b]', '1299b'), ('[1299b] ', 0, 8)),
                    ('bekker_marker', ('[1300a]', '1300a'), ('[1300a] ', 0, 8)),
                    ('bekker_marker', ('[1300b]', '1300b'), ('[1300b] ', 0, 8)),
                    ('bekker_marker', ('[1301a]', '1301a'), (' [1301a]', 0, 8))]),
                  ('pol-5',
                   ('BOOK V\n\n\n\n\nCHAPTER I\n\n\nWe have now gone through th', 0, 0),
                   [('heading', ('book', 'BOOK V'), ('BOOK V', 0, 6)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK V\n\n\n\n\nCHAPTER I\n\n\nWe have now gone through those particulars we', 11, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     ('rchy, and is the safest of all such states.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'Since we are inquiring into the causes of sed',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     ('l revolutions in governments\n'
                      'brought about.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'We ought now to inquire into those events whi',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('and also the causes from whence they arise.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'There are two things which of all others most',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     ('t in the ruling party, or the contrariwise.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'Commotions also arise in aristocracies, from ',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('heading', ('chapter', 'IX'), ('CHAPTER IX', 0, 10)),
                    ('heading',
                     ('chapter', 'X'),
                     ('tates, and the means of their preservation.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER X\n'
                      '\n'
                      '\n'
                      'It now remains that we speak of monarchies, t',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'XI'),
                     ('he causes of the destruction of monarchies.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XI\n'
                      '\n'
                      '\n'
                      'Monarchies, in a word, are preserved by means',
                      48,
                      10)),
                    ('heading', ('chapter', 'XII'), ('CHAPTER XII', 0, 11)),
                    ('bekker_marker', ('[1302a]', '1302a'), ('[1302a] ', 0, 8)),
                    ('bekker_marker', ('[1302b]', '1302b'), ('[1302b] ', 0, 8)),
                    ('bekker_marker', ('[1303a]', '1303a'), ('[1303a] ', 0, 8)),
                    ('bekker_marker', ('[1303b]', '1303b'), ('[1303b] ', 0, 8)),
                    ('bekker_marker', ('[1304a]', '1304a'), ('[1304a] ', 0, 8)),
                    ('bekker_marker', ('[1304b]', '1304b'), ('[1304b] ', 0, 8)),
                    ('bekker_marker', ('[1305a]', '1305a'), ('[1305a] ', 0, 8)),
                    ('bekker_marker', ('[1305b]', '1305b'), ('[1305b] ', 0, 8)),
                    ('bekker_marker', ('[1306a]', '1306a'), ('[1306a] ', 0, 8)),
                    ('bekker_marker', ('[1306b]', '1306b'), ('[1306b] ', 0, 8)),
                    ('bekker_marker', ('[1307a]', '1307a'), ('[1307a] ', 0, 8)),
                    ('bekker_marker', ('[1307b]', '1307b'), ('[1307b] ', 0, 8)),
                    ('bekker_marker', ('[1308a]', '1308a'), ('[1308a] ', 0, 8)),
                    ('bekker_marker', ('[1308b]', '1308b'), ('[1308b] ', 0, 8)),
                    ('bekker_marker', ('[1309a]', '1309a'), ('[1309a] ', 0, 8)),
                    ('bekker_marker', ('[1309b]', '1309b'), (' [1309b]', 0, 8)),
                    ('bekker_marker', ('[1310a]', '1310a'), ('[1310a] ', 0, 8)),
                    ('bekker_marker', ('[1312a]', '1312a'), (' [1312a]', 0, 8)),
                    ('bekker_marker', ('[1313a]', '1313a'), ('[1313a] ', 0, 8)),
                    ('bekker_marker', ('[1314a]', '1314a'), (' [1314a]', 0, 8)),
                    ('bekker_marker', ('[1314b]', '1314b'), ('[1314b] ', 0, 8)),
                    ('bekker_marker', ('[1315a]', '1315a'), ('[1315a] ', 0, 8)),
                    ('bekker_marker', ('[1315b]', '1315b'), ('[1315b] ', 0, 8)),
                    ('bekker_marker', ('[1316a]', '1316a'), ('[1316a] ', 0, 8)),
                    ('edition_note',
                     '[***tr.: text is unintelligible here***]',
                     ('[***tr.: text is unintelligible here***] ', 0, 41))]),
                  ('pol-6',
                   ('BOOK VI\n\n\n\n\nCHAPTER I\n\n\nWe have already shown what', 0, 0),
                   [('heading', ('book', 'BOOK VI'), ('BOOK VI', 0, 7)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK VI\n\n\n\n\nCHAPTER I\n\n\nWe have already shown what is the nature of t', 12, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     ('hatever else a democratical state requires.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'Now the foundation of a democratical state is',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     (' any control than as\n'
                      'prudence would direct.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'It is also the business of the legislator and',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     (' which democracies\n'
                      'ought to be established.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'What has been already said will almost of its',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     ('ion of the different orders in the society.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'As the greater part of the community are divi',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('bekker_marker', ('[1317a]', '1317a'), ('[1317a] ', 0, 8)),
                    ('bekker_marker', ('[1318a]', '1318a'), ('[1318a] ', 0, 8)),
                    ('bekker_marker', ('[1318b]', '1318b'), ('[1318b] ', 0, 8)),
                    ('bekker_marker', ('[1319a]', '1319a'), (' [1319a]', 0, 8)),
                    ('bekker_marker', ('[1319b]', '1319b'), ('[1319b] ', 0, 8)),
                    ('bekker_marker', ('[1320a]', '1320a'), ('[1320a] ', 0, 8)),
                    ('bekker_marker', ('[1320b]', '1320b'), ('[1320b] ', 0, 8)),
                    ('bekker_marker', ('[1321a]', '1321a'), ('[1321a] ', 0, 8)),
                    ('bekker_marker', ('[1321b]', '1321b'), ('[1321b] ', 0, 8)),
                    ('bekker_marker', ('[1322a]', '1322a'), ('[1322a] ', 0, 8)),
                    ('bekker_marker', ('[1323a]', '1323a'), ('[1323a] ', 0, 8))]),
                  ('pol-7',
                   ('BOOK VII\n\n\n\n\nCHAPTER I\n\n\nHe who proposes to make t', 0, 0),
                   [('heading', ('book', 'BOOK VII'), ('BOOK VII', 0, 8)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK VII\n\n\n\n\nCHAPTER I\n\n\nHe who proposes to make that inquiry which is', 13, 9)),
                    ('heading',
                     ('chapter', 'II'),
                     ('l proceed according to our intended method.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'It now remains for us to say whether the happ',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     ('thus let us determine the\n'
                      'extent of a city.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'What we have said concerning a city may nearl',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('ials which may happen\n'
                      'to be in the country.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'But with respect to placing a city in the nei',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'VII'),
                     ('what that ought to be\n'
                      'we have already said.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VII\n'
                      '\n'
                      '\n'
                      'We now proceed to point out what natural disp',
                      48,
                      11)),
                    ('heading', ('chapter', 'VIII'), ('CHAPTER VIII', 0, 12)),
                    ('heading', ('chapter', 'IX'), ('CHAPTER IX', 0, 10)),
                    ('heading',
                     ('chapter', 'X'),
                     ('ose, but from each other only occasionally.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER X\n'
                      '\n'
                      '\n'
                      'It seems neither now nor very lately to have ',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'XI'),
                     ('eir services, shall be mentioned\n'
                      'hereafter.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XI\n'
                      '\n'
                      '\n'
                      'We have already mentioned, that both the city',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'XII'),
                     ('re well prepared are seldom first attacked.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XII\n'
                      '\n'
                      '\n'
                      'As the citizens in general are to eat at publ',
                      48,
                      11)),
                    ('heading', ('chapter', 'XIII'), ('CHAPTER XIII', 0, 12)),
                    ('heading', ('chapter', 'XIV'), ('CHAPTER XIV', 0, 11)),
                    ('heading',
                     ('chapter', 'XV'),
                     ('r, who never taught them how to be at rest.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XV\n'
                      '\n'
                      '\n'
                      'As there is one end common to a man both as a',
                      48,
                      10)),
                    ('heading',
                     ('chapter', 'XVI'),
                     ('he mind; the\n'
                      'body for the sake of the soul.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER XVI\n'
                      '\n'
                      '\n'
                      'If then the legislator ought to take care tha',
                      48,
                      11)),
                    ('heading', ('chapter', 'XVII'), ('CHAPTER XVII', 0, 12)),
                    ('bekker_marker', ('[1324a]', '1324a'), ('[1324a] ', 0, 8)),
                    ('bekker_marker', ('[1324b]', '1324b'), ('[1324b] ', 0, 8)),
                    ('bekker_marker', ('[1325a]', '1325a'), ('[1325a] ', 0, 8)),
                    ('bekker_marker', ('[1325b]', '1325b'), ('[1325b] ', 0, 8)),
                    ('bekker_marker', ('[1326a]', '1326a'), ('[1326a] ', 0, 8)),
                    ('bekker_marker', ('[1326b]', '1326b'), ('[1326b] ', 0, 8)),
                    ('bekker_marker', ('[1327a]', '1327a'), (' [1327a]', 0, 8)),
                    ('bekker_marker', ('[1327b]', '1327b'), ('[1327b] ', 0, 8)),
                    ('bekker_marker', ('[1328a]', '1328a'), ('[1328a] ', 0, 8)),
                    ('bekker_marker', ('[1328b]', '1328b'), (' [1328b]', 0, 8)),
                    ('bekker_marker', ('[1329a]', '1329a'), ('[1329a] ', 0, 8)),
                    ('bekker_marker', ('[1329b]', '1329b'), ('[1329b] ', 0, 8)),
                    ('bekker_marker', ('[1330a]', '1330a'), ('[1330a] ', 0, 8)),
                    ('bekker_marker', ('[1330b]', '1330b'), ('[1330b] ', 0, 8)),
                    ('bekker_marker', ('[1331b]', '1331b'), ('[1331b] ', 0, 8)),
                    ('bekker_marker', ('[1332a]', '1332a'), ('[1332a] ', 0, 8)),
                    ('bekker_marker', ('[1332b]', '1332b'), ('[1332b] ', 0, 8)),
                    ('bekker_marker', ('[1333a]', '1333a'), ('[1333a] ', 0, 8)),
                    ('bekker_marker', ('[1333b]', '1333b'), ('[1333b] ', 0, 8)),
                    ('bekker_marker', ('[1334a]', '1334a'), ('[1334a] ', 0, 8)),
                    ('bekker_marker', ('[1334b]', '1334b'), ('[1334b] ', 0, 8)),
                    ('bekker_marker', ('[1335a]', '1335a'), ('[1335a] ', 0, 8)),
                    ('bekker_marker', ('[1335b]', '1335b'), ('[1335b] ', 0, 8)),
                    ('bekker_marker', ('[1336a]', '1336a'), ('[1336a] ', 0, 8)),
                    ('bekker_marker', ('[1336b]', '1336b'), (' [1336b]', 0, 8)),
                    ('bekker_marker', ('[1337a]', '1337a'), ('[1337a] ', 0, 8))]),
                  ('pol-8',
                   ('BOOK VIII\n\n\n\n\nCHAPTER I\n\n\nNo one can doubt that th', 0, 0),
                   [('heading', ('book', 'BOOK VIII'), ('BOOK VIII', 0, 9)),
                    ('heading',
                     ('chapter', 'I'),
                     ('BOOK VIII\n\n\n\n\nCHAPTER I\n\n\nNo one can doubt that the magistrate ought gr',
                      14,
                      9)),
                    ('heading',
                     ('chapter', 'II'),
                     ('ng\n'
                      'education, and that it should be public.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER II\n'
                      '\n'
                      '\n'
                      'What education is, and how children ought to ',
                      48,
                      10)),
                    ('heading', ('chapter', 'III'), ('CHAPTER III', 0, 11)),
                    ('heading', ('chapter', 'IV'), ('CHAPTER IV', 0, 10)),
                    ('heading',
                     ('chapter', 'V'),
                     ('ress of the mind,\n'
                      'and the mind of the body.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER V\n'
                      '\n'
                      '\n'
                      'With respect to music we have already spoken ',
                      48,
                      9)),
                    ('heading',
                     ('chapter', 'VI'),
                     ('to be harmony; others, that it contains it.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CHAPTER VI\n'
                      '\n'
                      '\n'
                      'We will now determine whether it is proper th',
                      48,
                      10)),
                    ('heading', ('chapter', 'VII'), ('CHAPTER VII', 0, 11)),
                    ('bekker_marker', ('[1337b]', '1337b'), ('[1337b] ', 0, 8)),
                    ('bekker_marker', ('[1338a]', '1338a'), ('[1338a] ', 0, 8)),
                    ('bekker_marker', ('[1338b]', '1338b'), ('[1338b] ', 0, 8)),
                    ('bekker_marker', ('[1339b]', '1339b'), ('[1339b] ', 0, 8)),
                    ('bekker_marker', ('[1340a]', '1340a'), ('[1340a] ', 0, 8)),
                    ('bekker_marker', ('[1341a]', '1341a'), ('[1341a] ', 0, 8)),
                    ('bekker_marker', ('[1342a]', '1342a'), ('[1342a] ', 0, 8)),
                    ('bekker_marker', ('[1342b]', '1342b'), ('[1342b] ', 0, 8))])],
        'end': ('INDEX\n\n\n  ACHILLES, 76\n\n  Act of the city, what, 6', 0, 0),
        'trailing': [('index', ('INDEX\n\n\n  ACHILLES, 76\n\n  Act of the city, what, 6', 0, 0))],
        'extra': {'pending': ('be-These', ('be-These', 0, 8))}},
 6763: {'units': [('poe',
                   ('1\n\n\nOur subject being Poetry, I propose to speak n', 0, 0),
                   [('heading',
                     ('chapter', '1'),
                     ('1\n\n\nOur subject being Poetry, I propose to speak ', 0, 1)),
                    ('heading',
                     ('chapter', '2'),
                     ('e arts I term the means of their imitation.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '2\n'
                      '\n'
                      '\n'
                      'II. The objects the imitator represents are a',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '3'),
                     ('er better, than the men of the present day.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '3\n'
                      '\n'
                      '\n'
                      'III. A third difference in these arts is in t',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '4'),
                     (' difference\n'
                      'in the imitation of these arts.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '4\n'
                      '\n'
                      '\n'
                      'It is clear that the general origin of poetry',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '5'),
                     ('ng piece of work to go through the details.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '5\n'
                      '\n'
                      '\n'
                      'As for Comedy, it is (as has been observed) a',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '6'),
                     ('re not all of\n'
                      'them to be found in the Epic.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '6\n'
                      '\n'
                      '\n'
                      'Reserving hexameter poetry and Comedy for con',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '7'),
                     ('e a matter for the costumier than the poet.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '7\n'
                      '\n'
                      '\n'
                      'Having thus distinguished the parts, let us n',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '8'),
                     (' as a limit for the magnitude of\n'
                      'the story.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '8\n'
                      '\n'
                      '\n'
                      'The Unity of a Plot does not consist, as some',
                      48,
                      1)),
                    ('heading',
                     ('chapter', '9'),
                     ('ce or absence is\n'
                      'no real part of the whole.\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '9\n'
                      '\n'
                      '\n'
                      'From what we have said it will be seen that t',
                      48,
                      1)),
                    ('heading', ('chapter', '10'), ('10', 0, 2)),
                    ('heading', ('chapter', '11'), ('11', 0, 2)),
                    ('heading', ('chapter', '12'), ('12', 0, 2)),
                    ('heading', ('chapter', '13'), ('13', 0, 2)),
                    ('heading', ('chapter', '14'), ('14', 0, 2)),
                    ('heading', ('chapter', '15'), ('15', 0, 2)),
                    ('heading', ('chapter', '16'), ('16', 0, 2)),
                    ('heading', ('chapter', '17'), ('17', 0, 2)),
                    ('heading', ('chapter', '18'), ('18', 0, 2)),
                    ('heading', ('chapter', '19'), ('19', 0, 2)),
                    ('heading', ('chapter', '20'), ('20', 0, 2)),
                    ('heading', ('chapter', '21'), ('21', 0, 2)),
                    ('heading', ('chapter', '22'), ('22', 0, 2)),
                    ('heading', ('chapter', '23'), ('23', 0, 2)),
                    ('heading', ('chapter', '24'), ('24', 0, 2)),
                    ('heading', ('chapter', '25'), ('25', 0, 2)),
                    ('heading', ('chapter', '26'), ('26', 0, 2))])],
        'end': None,
        'trailing': [],
        'extra': {'end_text': 'and the Solutions in answer to them.', 'pending': '*te homadon*'}},
 59058: {'units': [('ha-1',
                    ('BOOK THE FIRST.\n\n\nCHAPTER I.\n\n1. Some parts of ani', 0, 0),
                    [('heading', ('book', 'BOOK THE FIRST.'), ('BOOK THE FIRST.', 0, 15)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('heading', ('chapter', 'XIII'), ('CHAPTER XIII.', 0, 13)),
                     ('heading', ('chapter', 'XIV'), ('CHAPTER XIV.', 0, 12)),
                     ('footnote', 1, ('[1] Beaver, Castor fiber.', 0, 25)),
                     ('footnote', 2, ('[2] Medusa, or perhaps Actinia, or both.', 0, 40)),
                     ('footnote',
                      3,
                      ('[3] Under the class ἔντομα are probably included all annulose animals.', 0, 70)),
                     ('footnote', 4, ('[4] Some words appear to be lost in this place.', 0, 47)),
                     ('footnote', 5, ('[5] Tabanus, gad-fly.', 0, 21)),
                     ('footnote', 6, ('[6] Perhaps some species of Zoophyte.', 0, 37)),
                     ('footnote', 7, ('[7] Cephalopods.', 0, 16)),
                     ('footnote', 8, ('[8] Perhaps Sand martin.', 0, 24)),
                     ('footnote', 9, ('[9] Swift.', 0, 10)),
                     ('footnote', 10, ('[10] Some migratory fish.', 0, 25)),
                     ('footnote', 11, ('[11] A kind of tunny, still called palamyde at Marseilles.', 0, 58)),
                     ('footnote', 12, ('[12] A kind of tunny, Les Bonitons (Camus.)', 0, 43)),
                     ('footnote',
                      13,
                      ('[13] The words in brackets should probably be excluded from the text.', 0, 69)),
                     ('footnote',
                      14,
                      ('[14] Fibres and serum, as compared with veins and blood, refer to the\n'
                       'circulation in animals without red blood.',
                       0,
                       111)),
                     ('footnote', 15, ('[15] Palinurus, Spiny Lobster.', 0, 30)),
                     ('footnote', 16, ('[16] Cartilaginous fishes.', 0, 26)),
                     ('footnote', 17, ('[17] Squalus galeus.', 0, 20)),
                     ('footnote', 18, ('[18] Raia batos.', 0, 16)),
                     ('footnote', 19, ('[19] Sparus auratus.', 0, 20)),
                     ('footnote', 20, ('[20] Perca labrax.', 0, 18)),
                     ('footnote', 21, ('[21] Lophius piscatorius and also L. barbatus.', 0, 46)),
                     ('footnote', 22, ('[22] Silurus glanis, L. (Strack).', 0, 33)),
                     ('footnote', 23, ('[23] Probably some kind of flying squirrel.', 0, 43)),
                     ('footnote',
                      24,
                      ('[24] Herodotus, ii. 76; "the form of this serpent is similar to that of\n'
                       'the water-snake; its wings are not feathered, but like those of bats:"\n'
                       'the _draco volans_ may have given rise to this story.',
                       0,
                       196)),
                     ('footnote', 25, ('[25] The Echinidæ.', 0, 18)),
                     ('footnote', 26, ('[26] Animals with long hair on their tails.', 0, 43)),
                     ('footnote',
                      27,
                      ('[27] Ginnus is the offspring of a mule and mare. Book vi. 24, 1.', 0, 64)),
                     ('footnote',
                      28,
                      ('[28] Hemionus, perhaps the foal of a horse and wild ass, and so\n'
                       'distinct from oreus, the foal of the he-ass and mare.',
                       0,
                       117)),
                     ('footnote', 29, ('[29] This mistake is again repeated in Ch. xiii.', 0, 48)),
                     ('footnote', 30, ('[30] Eustachian tube.', 0, 21)),
                     ('footnote_marker',
                      1,
                      (' furnished with feet, as the otter\n'
                       'and the latax[1] and the crocodile, or with wings, as the seagul',
                       48,
                       3)),
                     ('footnote_marker',
                      2,
                      ('ut\n'
                       'neither inhale air nor water, as the acalephe[2] and the oyster.\n'
                       '\n'
                       '[1] Beaver, Castor fiber.\n'
                       '\n'
                       '[2]',
                       48,
                       3)),
                     ('footnote_marker',
                      3,
                      ('ir, as\n'
                       'the wasp, the bee, and all other insects.[3] By insects I mean those\n'
                       'animals which have divi',
                       48,
                       3)),
                     ('footnote_marker',
                      4,
                      (' this happens to the gnat in\n'
                       'the rivers, and ...[4] which afterwards becomes an œstrum.[5]\n'
                       '\n'
                       '[3] Und',
                       48,
                       3)),
                     ('footnote_marker',
                      5,
                      (', and ...[4] which afterwards becomes an œstrum.[5]\n'
                       '\n'
                       '[3] Under the class ἔντομα are probably includ',
                       48,
                       3)),
                     ('footnote_marker',
                      6,
                      ('t, as oysters, and the animal called holothuria.[6]\n'
                       'Some aquatic animals are swimmers, as fish, and',
                       48,
                       3)),
                     ('footnote_marker',
                      7,
                      ('animals are swimmers, as fish, and the mollusca,[7] and\n'
                       'the malacostraca, as the crabs. Others cree',
                       48,
                       3)),
                     ('footnote_marker',
                      8,
                      ('and\n'
                       'imperfect feet, as the swallow and drepanis;[8] for all this class of\n'
                       'birds is alike both in ha',
                       48,
                       3)),
                     ('footnote_marker',
                      9,
                      ('their whole appearance is very similar. The apos[9] is seen at all\n'
                       'times of the year, but the drepa',
                       48,
                       3)),
                     ('footnote_marker',
                      10,
                      ('animals some fish\n'
                       'are gregarious, as the dromas,[10] tunny, pelamis,[11] amia.[12]\n'
                       '\n'
                       '[10] Some migrat',
                       48,
                       4)),
                     ('footnote_marker',
                      11,
                      ('e gregarious, as the dromas,[10] tunny, pelamis,[11] amia.[12]\n'
                       '\n'
                       '[10] Some migratory fish.\n'
                       '\n'
                       '[11] A ki',
                       48,
                       4)),
                     ('footnote_marker',
                      12,
                      ('us, as the dromas,[10] tunny, pelamis,[11] amia.[12]\n'
                       '\n'
                       '[10] Some migratory fish.\n'
                       '\n'
                       '[11] A kind of tunn',
                       48,
                       4)),
                     ('footnote_marker',
                      13,
                      ('s, (and the part by which they take their\n'
                       'food,)[13] though this does not exist in all. The part by ',
                       48,
                       4)),
                     ('footnote_marker',
                      14,
                      ('s, but these are imperfect, as fibres and\n'
                       'serum.[14] The sense of touch resides in the simple parts,',
                       48,
                       4)),
                     ('footnote_marker',
                      15,
                      ('uch marine animals as the sepia and the\n'
                       'carabus,[15] and all animals with more than four legs.\n'
                       '\n'
                       '[15]',
                       48,
                       4)),
                     ('footnote_marker',
                      16,
                      (' the dolphin and\n'
                       'those which are called selache.[16] Some of these are furnished with a\n'
                       'blow-hole, b',
                       48,
                       4)),
                     ('footnote_marker',
                      17,
                      ('ers have\n'
                       'open gills, as the selache, the galeus,[17] and the batus.[18] That\n'
                       'is called the egg of th',
                       48,
                       4)),
                     ('footnote_marker',
                      18,
                      (', as the selache, the galeus,[17] and the batus.[18] That\n'
                       'is called the egg of the perfect fœtus, fr',
                       48,
                       4)),
                     ('footnote_marker',
                      19,
                      ('he lower part of\n'
                       'their bodies, as the chrysophys[19] and labrax;[20] others, which are\n'
                       'very long and',
                       48,
                       4)),
                     ('footnote_marker',
                      20,
                      ('\n'
                       'their bodies, as the chrysophys[19] and labrax;[20] others, which are\n'
                       'very long and smooth, have on',
                       48,
                       4)),
                     ('footnote_marker',
                      21,
                      (' means of their flat\n'
                       'surfaces; but the batrachus[21] has fins, and so have all those fish\n'
                       'which are ',
                       48,
                       4)),
                     ('footnote_marker',
                      22,
                      ('hings with great) it has a tail\n'
                       'like the glanis.[22]\n'
                       '\n'
                       '[22] Silurus glanis, L. (Strack).\n'
                       '\n'
                       '4. Some win',
                       48,
                       4)),
                     ('footnote_marker',
                      23,
                      (', membranaceous wings; and others,\n'
                       'as the alopex[23] and the bat, have wings formed of skin. Both th',
                       48,
                       4)),
                     ('footnote_marker',
                      24,
                      (' say\n'
                       'that there are winged serpents in Ethiopia.[24]\n'
                       '\n'
                       '[23] Probably some kind of flying squirrel.\n'
                       '\n'
                       '[',
                       48,
                       4)),
                     ('footnote_marker',
                      25,
                      (' in marine\n'
                       'animals that are so covered, of feet.[25]\n'
                       '\n'
                       '[25] The Echinidæ.\n'
                       '\n'
                       '3. There are also many cla',
                       48,
                       4)),
                     ('footnote_marker',
                      26,
                      (' class of those that have a mane called\n'
                       'lophuri,[26] as the horse, ass, mule, ginnus,[27] hinnus, an',
                       48,
                       4)),
                     ('footnote_marker',
                      27,
                      ('ed\n'
                       'lophuri,[26] as the horse, ass, mule, ginnus,[27] hinnus, and those\n'
                       'which in Syria are called mul',
                       48,
                       4)),
                     ('footnote_marker',
                      28,
                      ('nnus, and those\n'
                       'which in Syria are called mules,[28] from their resemblance, though\n'
                       'not quite of the',
                       48,
                       4)),
                     ('footnote_marker',
                      29,
                      (' beneath the sinciput, and the occiput is empty;[29] the cranium\n'
                       'is a thin spherical bone covered wi',
                       48,
                       4)),
                     ('footnote_marker',
                      30,
                      ('; and a vein extends from the brain to\n'
                       'each ear.[30] The eyes also are connected with the brain, and',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('BOOK THE FIRST.\n\n\nCHAPTER I.\n\n1. Some parts of animals are simple, and these can ',
                       30,
                       3)),
                     ('section_number',
                      2,
                      ('ire in themselves, and made\n'
                       'up of other parts.\n'
                       '\n'
                       '2. All the compound parts also are made up of simpl',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' and there are many forms of birds\n'
                       'and fishes.\n'
                       '\n'
                       '3. Nearly all their parts differ in them according ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' in their opposites, and in excess and defect.\n'
                       '\n'
                       '4. By excess and defect I mean the greater and the ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' some are soft and moist,\n'
                       'others hard and dry.\n'
                       '\n'
                       '5. The soft parts are either entirely so, or so lon',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('arts of the body which are\n'
                       'analogous to these.\n'
                       '\n'
                       '6. Animals also differ in their manner of life, in ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('ber.\n'
                       '\n'
                       '[2] Medusa, or perhaps Actinia, or both.\n'
                       '\n'
                       '7. Different aquatic animals are found in the sea, ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      (' be lost in this place.\n'
                       '\n'
                       '[5] Tabanus, gad-fly.\n'
                       '\n'
                       '8. Again, there are some creatures which are statio',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('ps some species of Zoophyte.\n'
                       '\n'
                       '[7] Cephalopods.\n'
                       '\n'
                       '9. Of land animals some are furnished with wings, a',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('re bird.\n'
                       '\n'
                       '[8] Perhaps Sand martin.\n'
                       '\n'
                       '[9] Swift.\n'
                       '\n'
                       '10. Many animals, however, can both walk and swim. T',
                       48,
                       4)),
                     ('section_number', 11, ('11. ', 0, 4)),
                     ('section_number', 12, ('12. ', 0, 4)),
                     ('section_number', 13, ('13. ', 0, 4)),
                     ('section_number', 14, ('14. ', 0, 4)),
                     ('section_number', 15, ('15. ', 0, 4)),
                     ('section_number', 16, ('16. ', 0, 4)),
                     ('section_number',
                      1,
                      ('nd manner of life in each\n'
                       'class.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. All animals possess in common those parts by whi',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ets should probably be excluded from the text.\n'
                       '\n'
                       '2. The excrement being of two kinds, the animals wh',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' the reception of the dry is called the belly.\n'
                       '\n'
                       '3. Many animals possess both these parts, and that ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s, others in the\n'
                       'majority only.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. There is only one sense, that of touch, which is',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('mals it is the same, in others only\n'
                       'analogous.\n'
                       '\n'
                       '2. Every living creature is furnished with moisture',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' the\n'
                       'circulation in animals without red blood.\n'
                       '\n'
                       '3. The capacity of action resides in the compound p',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('\n'
                       '\n'
                       '[15] Palinurus, Spiny Lobster.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. There are also viviparous, oviparous, and vermip',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ishes.\n'
                       '\n'
                       '[17] Squalus galeus.\n'
                       '\n'
                       '[18] Raia batos.\n'
                       '\n'
                       '2. Some viviparous animals are internally oviparous',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ore accurately on these subjects.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. Some animals have feet, others have none; of the',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('e many feet; but\n'
                       'all have their feet in pairs.\n'
                       '\n'
                       '2. And among apodous swimming animals some have fin',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('[21] Lophius piscatorius and also L. barbatus.\n'
                       '\n'
                       '3. But the animals which have apparent feet, as the',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('glanis.[22]\n'
                       '\n'
                       '[22] Silurus glanis, L. (Strack).\n'
                       '\n'
                       '4. Some winged animals, as the eagle and the hawk, ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('aco volans_ may have given rise to this story.\n'
                       '\n'
                       '5. The feathered tribe of animals is called birds; ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ead, as the\n'
                       'fly, horse-fly, gad-fly, and gnat.\n'
                       '\n'
                       '6. All bloodless animals, except a few marine speci',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('ur in number,\n'
                       'or two when they have two wings.\n'
                       '\n'
                       '7. Those bloodless animals which have more than fou',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('g feet, the crab alone has four.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The following are the principal classes which in',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ic differences,\n'
                       'but the classes are anonymous.\n'
                       '\n'
                       '2. All animals with four feet and no wings have blo',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e so covered, of feet.[25]\n'
                       '\n'
                       '[25] The Echinidæ.\n'
                       '\n'
                       '3. There are also many classes of viviparous quadru',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('t from oreus, the foal of the he-ass and mare.\n'
                       '\n'
                       '4. We have now treated of these things in an outlin',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('hat\n'
                       'they are, and what we have to demonstrate.\n'
                       '\n'
                       '5. Our first subject of consideration must be the p',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('fterwards\n'
                       'of the simple, parts.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. These are the principal parts into which the who',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('is again repeated in Ch. xiii.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. The part immediately beneath the cranium is call',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('orehead is a sign of a passionate disposition.\n'
                       '\n'
                       '2. Under the forehead are two eyebrows; if they are',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ppearance, they are an evidence of wickedness.\n'
                       '\n'
                       '3. All other classes of animals have eyes, except s',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' birth, and the skin had grown over the place.\n'
                       '\n'
                       '4. The white of the eye is generally the same in al',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('here are, however, some horses with\n'
                       'grey eyes.\n'
                       '\n'
                       '5. The eyes of some persons are large, others small',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('d the other a sign of infirmity.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. The part of the head by which we hear, but do no',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('\n'
                       'is placed upon a vein.\n'
                       '\n'
                       '[30] Eustachian tube.\n'
                       '\n'
                       '2. Man is the only animal with ears that cannot mov',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' their ears, but man alone does not\n'
                       'move them.\n'
                       '\n'
                       '3. The ears (of man) lie in the same circle with hi',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ween the eye and the ear is called the temple.\n'
                       '\n'
                       '4. In the middle of the face is the nose, the passa',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('le, and not naturally immoveable like the ear.\n'
                       '\n'
                       '5. One part of the nose, namely, the division betwe',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('r dry. This is the only animal that can do so.\n'
                       '\n'
                       '6. There are also two jaws, the upper and the under',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('f taste, in common with the rest of the flesh.\n'
                       '\n'
                       '7. The flat part of the tongue is either narrow or ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('it is called a grape, and chokes.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. The neck is the part between the head and the tr',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('hick, in women it is spongy\n'
                       'and full of pores.\n'
                       '\n'
                       '2. The part below the thorax, in front, is the bell',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ated\n'
                       'between the epigastric and iliac regions.\n'
                       '\n'
                       '3. Of the hinder parts the loin forms the division ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' again, neither does the cheek nor the eyelid.\n'
                       '\n'
                       '4. Common to this and the glans is the prepuce, the',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('the nature of all these parts\n'
                       'more accurately.\n'
                       '\n'
                       '5. The pudendum muliebre is contrary to that of the',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('d buttock on the outside is called hypoglutis.\n'
                       '\n'
                       '6. We have previously treated of the trunk. The hin',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('who are said to have seven ribs.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. Man has upper and lower side, the front and the ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ose who have small feet\n'
                       'have also small hands.\n'
                       '\n'
                       '2. One of the double parts of the body is the arm. ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('hand is sinewy, and has not received any name.\n'
                       '\n'
                       '3. The other double part of the body is the leg. Th',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('\n'
                       'thigh and the leg is the knee.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. These parts are possessed in common by the male ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('imals may\n'
                       'be less likely to escape our notice.\n'
                       '\n'
                       '2. In man, the parts of the body are more naturally',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('part corresponding to the\n'
                       'order of all things.\n'
                       '\n'
                       '3. Next to the head is the neck, then the breast an',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('rms are towards each other, especially in man.\n'
                       '\n'
                       '4. The senses and the organs of sense, the eyes, no',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ar surpassed by other animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIII.\n'
                       '\n'
                       '1. The external parts of the body are arranged in t',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('of those animals which are most nearly allied.\n'
                       '\n'
                       '2. First of all, the brain is placed in the fore-pa',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('the brain both to\n'
                       'the touch and in appearance.\n'
                       '\n'
                       '3. The back of the head is empty and hollow in all ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('akest bone in the\n'
                       'head--it is called sinciput.\n'
                       '\n'
                       '4. Three passages lead from the eye to the brain; t',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ast separate from each other, and do not meet.\n'
                       '\n'
                       '5. Within the neck is the œsophagus, which also der',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' passes out of the mouth through the nostrils.\n'
                       '\n'
                       '6. Between the passages is the epiglottis, which ca',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' lobes, as in other animals, nor being smooth.\n'
                       '\n'
                       '7. In oviparous animals, such as birds and the ovip',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('lungs, always dividing from\n'
                       'greater into less.\n'
                       '\n'
                       '8. The heart is connected with the trachea by fatty',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('till that which has passed down is coughed up.\n'
                       '\n'
                       '9. The œsophagus is joined to the mouth from above,',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('d\n'
                       'from this to the seat it is short and thick.\n'
                       '\n'
                       '10. The omentum is united to the abdomen in the midd',
                       48,
                       4)),
                     ('section_number',
                      1,
                      (' parts of the abdominal cavity.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIV.\n'
                       '\n'
                       '1. The heart has three cavities: it lies above the ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('d thick, and there is a sinew in the cavities.\n'
                       '\n'
                       '2. In all other animals which have a chest the hear',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('vities downwards from its point of attachment.\n'
                       '\n'
                       '3. Near the principal cavity it is attached to the ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('rtion of our work which treats of these parts.\n'
                       '\n'
                       '4. In all animals which have lungs and are viviparo',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ut the thinnest\n'
                       'blood is in the middle cavity.\n'
                       '\n'
                       '5. Beneath the lungs is that division of the trunk ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ey are\n'
                       'joined to the abdomen near the omentum.\n'
                       '\n'
                       '6. The appearance of the human spleen is narrow and',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('n, for a vein extends from\n'
                       'this to the spleen.\n'
                       '\n'
                       '7. Next to these are the kidneys, which lie close t',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ers, strong and continuous, lead to the aorta.\n'
                       '\n'
                       '8. A hollow, sinewy vein is attached to the middle ',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('form to those upon the diaphragm of the chest.\n'
                       '\n'
                       '9. The human bladder is moderately large in size, a',
                       48,
                       3))]),
                   ('ha-2',
                    ('BOOK THE SECOND.\n\n\nCHAPTER I.\n\n1. Of the parts of ', 0, 0),
                    [('heading', ('book', 'BOOK THE SECOND.'), ('BOOK THE SECOND.', 0, 16)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('footnote',
                      31,
                      ("[31] Perhaps Nylghau (Liddel and Scott's Lexicon), or some large kind\nof Stag.",
                       0,
                       78)),
                     ('footnote', 32, ('[32] Cameleopard. (Schneider.)', 0, 30)),
                     ('footnote',
                      33,
                      ('[33] Gazelle or antelope, so named from the brightness of its eyes.', 0, 67)),
                     ('footnote', 34, ('[34] Antelope Oryx.', 0, 19)),
                     ('footnote',
                      35,
                      ('[35] Coa, the highest throw with the Astragalus with the convex side\n'
                       'uppermost, opposed to Chia, the lowest throw, sixes and aces.',
                       0,
                       130)),
                     ('footnote',
                      36,
                      ('[36] Simia rostrata, or perhaps baboon. (_The identifications of the\n'
                       'animals, unless otherwise noted, are taken from the German translation\n'
                       'by Strack_, 1816.)',
                       0,
                       158)),
                     ('footnote', 37, ('[37] Jynx torquilla, wry-neck.', 0, 30)),
                     ('footnote', 38, ('[38] Fringilla, finch.', 0, 22)),
                     ('footnote', 39, ('[39] Perhaps Corvus galgulus.', 0, 29)),
                     ('footnote', 40, ('[40] Mugil, mullet.', 0, 19)),
                     ('footnote', 41, ('[41] Muræna anguilla.', 0, 21)),
                     ('footnote', 42, ('[42] Perhaps Cepola tænia.', 0, 26)),
                     ('footnote', 43, ('[43] Raia torpedo.', 0, 18)),
                     ('footnote', 44, ('[44] Raia batos.', 0, 16)),
                     ('footnote', 45, ('[45] The shark tribe.', 0, 21)),
                     ('footnote', 46, ('[46] Lophius piscatorius.', 0, 25)),
                     ('footnote', 47, ('[47] Perhaps Cottus cataphractus.', 0, 33)),
                     ('footnote', 48, ('[48] Muræna conger.', 0, 19)),
                     ('footnote', 49, ('[49] Scarus cretensis.', 0, 22)),
                     ('footnote',
                      50,
                      ('[50] Swordfish or sturgeon (L. and S. Lexicon), or Centriscus scolopax.', 0, 71)),
                     ('footnote', 51, ('[51] A variegated fish.', 0, 23)),
                     ('footnote', 52, ('[52] Perca fluviatilis.', 0, 23)),
                     ('footnote', 53, ('[53] Silurus glanis.', 0, 20)),
                     ('footnote', 54, ('[54] Cyprinus carpis, Carp.', 0, 27)),
                     ('footnote', 55, ('[55] Xiphias gladius, Swordfish.', 0, 32)),
                     ('footnote', 56, ('[56] Nereis, or aphrodite.', 0, 26)),
                     ('footnote', 57, ('[57] Echeneis remora.', 0, 21)),
                     ('footnote', 58, ('[58] Falco milvus.', 0, 18)),
                     ('footnote', 59, ('[59] Falco palurabarius.', 0, 24)),
                     ('footnote', 60, ('[60] Stryx otus.', 0, 16)),
                     ('footnote', 61, ('[61] Testudo coriacea.', 0, 22)),
                     ('footnote', 62, ('[62] Cervus elaphus.', 0, 20)),
                     ('footnote', 63, ('[63] Cervus capreolus, or C. Dama.', 0, 34)),
                     ('footnote', 64, ('[64] Possibly Œstras nasalis.', 0, 29)),
                     ('footnote', 65, ('[65] Squalus squatina.', 0, 22)),
                     ('footnote', 66, ('[66] Raia batos.', 0, 16)),
                     ('footnote', 67, ('[67] Syngnathus acus.', 0, 21)),
                     ('footnote', 68, ('[68] Squalus zygæna.', 0, 20)),
                     ('footnote', 69, ('[69] Uranoscopus scaber.', 0, 24)),
                     ('footnote', 70, ('[70] A kind of marked scomber, mackerel?', 0, 40)),
                     ('footnote', 71, ('[71] Bos grunniens.', 0, 19)),
                     ('footnote', 72, ('[72] Felis onza, perhaps also canis aureus.', 0, 43)),
                     ('footnote', 73, ('[73] Crocodilus niloticus and Lacerta stellio.', 0, 46)),
                     ('footnote', 74, ('[74] Gobio, gudgeon.', 0, 20)),
                     ('footnote', 75, ('[75] Shark.', 0, 11)),
                     ('footnote', 76, ('[76] Cottus scorpius.', 0, 21)),
                     ('footnote', 77, ('[77] Probably Pleuronectes rhombus.', 0, 35)),
                     ('footnote', 78, ('[78] Mullus surmulentus.', 0, 24)),
                     ('footnote', 79, ('[79] Sparus maina.', 0, 18)),
                     ('footnote', 80, ('[80] Theutis hepatus.', 0, 21)),
                     ('footnote', 81, ('[81] Probably Gobio gozo.', 0, 25)),
                     ('footnote', 82, ('[82] Sparus aurata.', 0, 19)),
                     ('footnote',
                      83,
                      ('[83] Three kinds of birds are called by this name. Corvus graculus, C.\n'
                       'monedula, and Pelicanus graculus.',
                       0,
                       104)),
                     ('footnote', 84, ('[84] Falco tinnunculus.', 0, 23)),
                     ('footnote', 85, ('[85] Fulica porphyrion.', 0, 23)),
                     ('footnote', 86, ('[86] Ardea nycticorax.', 0, 22)),
                     ('footnote', 87, ('[87] Some kind of heron.', 0, 24)),
                     ('footnote', 88, ('[88] Some kind of owl.', 0, 22)),
                     ('footnote_marker',
                      31,
                      ('imals with horns, the bonassus.\n'
                       'The hipellaphus,[31] as it is called, has a mane upon the point of i',
                       48,
                       4)),
                     ('footnote_marker',
                      32,
                      ('e point of its\n'
                       'shoulder, and so has the pardium,[32] though both these have a thin\n'
                       'mane from the hea',
                       48,
                       4)),
                     ('footnote_marker',
                      33,
                      ('e hipellaphus are very like those of the dorcas:[33] the elephant\n'
                       'is the least hairy of all quadrupe',
                       48,
                       4)),
                     ('footnote_marker',
                      34,
                      ('f and one horn, as the Indian ass, and the\n'
                       'oryx.[34] Of all animals with a solid hoof, the Indian as',
                       48,
                       4)),
                     ('footnote_marker',
                      35,
                      ('and the upper part\n'
                       'inwards; the parts called Coa[35] turned inwards towards each other,\n'
                       'and the Chia',
                       48,
                       4)),
                     ('footnote_marker',
                      36,
                      ('ish; its face is like that of the chœropithecus.[36] It has a very\n'
                       'long tail; the extremity is very ',
                       48,
                       4)),
                     ('footnote_marker',
                      37,
                      ('ards and two backwards, as the bird called\n'
                       'jynx.[37] This bird is somewhat larger than the spize,[38',
                       48,
                       4)),
                     ('footnote_marker',
                      38,
                      ('37] This bird is somewhat larger than the spize,[38] and is\n'
                       'variegated in appearance. The formation ',
                       48,
                       4)),
                     ('footnote_marker',
                      39,
                      ('l. It has large claws, like those of the\n'
                       'colius,[39] and it hisses with its voice.\n'
                       '\n'
                       '[37] Jynx torqui',
                       48,
                       4)),
                     ('footnote_marker',
                      40,
                      (' the branchia, and in this respect\n'
                       'the cestreus,[40] a fish in the lake of Siphæ, is similar to the\n',
                       48,
                       4)),
                     ('footnote_marker',
                      41,
                      ('ish in the lake of Siphæ, is similar to the\n'
                       'eel,[41] and so is the fish called tænia.[42] Some of th',
                       48,
                       4)),
                     ('footnote_marker',
                      42,
                      ('to the\n'
                       'eel,[41] and so is the fish called tænia.[42] Some of these long fish\n'
                       'have no fins, as the mu',
                       48,
                       4)),
                     ('footnote_marker',
                      43,
                      (' some are broad in the lowest part, as the\n'
                       'narce[43] and the batos;[44] some very long in the sides,',
                       48,
                       4)),
                     ('footnote_marker',
                      44,
                      ('the lowest part, as the\n'
                       'narce[43] and the batos;[44] some very long in the sides, as all the\n'
                       'galeode',
                       48,
                       4)),
                     ('footnote_marker',
                      45,
                      ('ome very long in the sides, as all the\n'
                       'galeodea.[45] In the batracus,[46] although the branchia are ',
                       48,
                       4)),
                     ('footnote_marker',
                      46,
                      ('sides, as all the\n'
                       'galeodea.[45] In the batracus,[46] although the branchia are on the\n'
                       'sides, they ar',
                       48,
                       4)),
                     ('footnote_marker',
                      47,
                      (' one on each side; this is\n'
                       'double in the capros;[47] others have two on each side, sometimes these\n'
                       'a',
                       48,
                       4)),
                     ('footnote_marker',
                      48,
                      ('e\n'
                       'are single, sometimes double, as in the conger[48] and the scarus;[49]\n'
                       'others have four simple bra',
                       48,
                       4)),
                     ('footnote_marker',
                      49,
                      ('mes double, as in the conger[48] and the scarus;[49]\n'
                       'others have four simple branchia on each side, ',
                       48,
                       4)),
                     ('footnote_marker',
                      50,
                      ('our simple branchia on each side, as the ellops,[50]\n'
                       'synagris, muræna, and eel; others have four, al',
                       48,
                       4)),
                     ('footnote_marker',
                      51,
                      ('our, all divided except the\n'
                       'last, as the cichle,[51] perca,[52] glanis,[53] and cyprinus;[54] all\n'
                       'th',
                       48,
                       4)),
                     ('footnote_marker',
                      52,
                      ('vided except the\n'
                       'last, as the cichle,[51] perca,[52] glanis,[53] and cyprinus;[54] all\n'
                       'the galeodea ',
                       48,
                       4)),
                     ('footnote_marker',
                      53,
                      (' the\n'
                       'last, as the cichle,[51] perca,[52] glanis,[53] and cyprinus;[54] all\n'
                       'the galeodea have five do',
                       48,
                       4)),
                     ('footnote_marker',
                      54,
                      ('cichle,[51] perca,[52] glanis,[53] and cyprinus;[54] all\n'
                       'the galeodea have five double branchia on e',
                       48,
                       4)),
                     ('footnote_marker',
                      55,
                      ('e five double branchia on each side, the xiphias[55]\n'
                       'has eight, which are double. This is the manner',
                       48,
                       4)),
                     ('footnote_marker',
                      56,
                      ('e fishes.\n'
                       '\n'
                       '2. There are also marine scolopendræ,[56] very like those on land, but\n'
                       'rather less; they ',
                       48,
                       4)),
                     ('footnote_marker',
                      57,
                      ('lives among the rocks, which some\n'
                       'call echineis;[57] some people use it for trials and philtres; it ',
                       48,
                       4)),
                     ('footnote_marker',
                      58,
                      ('cape notice, as in most birds, the pigeon, kite,[58]\n'
                       'hawk,[59] and owl. The ægocephalus[60] has none',
                       48,
                       4)),
                     ('footnote_marker',
                      59,
                      ('e, as in most birds, the pigeon, kite,[58]\n'
                       'hawk,[59] and owl. The ægocephalus[60] has none at all. O',
                       48,
                       4)),
                     ('footnote_marker',
                      60,
                      ('on, kite,[58]\n'
                       'hawk,[59] and owl. The ægocephalus[60] has none at all. Oviparous\n'
                       'quadrupeds are of th',
                       48,
                       4)),
                     ('footnote_marker',
                      61,
                      ('have a very small spleen,\n'
                       'as the tortoise, emys,[61] phryne, lizard, crocodile, and frog.\n'
                       '\n'
                       '[58] Falc',
                       48,
                       4)),
                     ('footnote_marker',
                      62,
                      ('thers none. Among\n'
                       'viviparous quadrupeds the stag[62] has none, nor the deer,[63] horse,\n'
                       'mule, ass, s',
                       48,
                       4)),
                     ('footnote_marker',
                      63,
                      (' quadrupeds the stag[62] has none, nor the deer,[63] horse,\n'
                       'mule, ass, seal, and some swine. The Ach',
                       48,
                       4)),
                     ('footnote_marker',
                      64,
                      (' Dama.\n'
                       '\n'
                       '6. All, while they are alive, have worms[64] in the head; they are\n'
                       'produced in the hollow pa',
                       48,
                       4)),
                     ('footnote_marker',
                      65,
                      ('d upon the liver, as the galeodea, glanis, rine,[65]\n'
                       'leiobatus,[66] narce, and in some long fish, as',
                       48,
                       4)),
                     ('footnote_marker',
                      66,
                      ('r, as the galeodea, glanis, rine,[65]\n'
                       'leiobatus,[66] narce, and in some long fish, as the eel, belon',
                       48,
                       4)),
                     ('footnote_marker',
                      67,
                      ('arce, and in some long fish, as the eel, belone,[67]\n'
                       'and zygæna;[68] and the callionymus[69] has a g',
                       48,
                       4)),
                     ('footnote_marker',
                      68,
                      ('e long fish, as the eel, belone,[67]\n'
                       'and zygæna;[68] and the callionymus[69] has a gall upon the liv',
                       48,
                       4)),
                     ('footnote_marker',
                      69,
                      (' belone,[67]\n'
                       'and zygæna;[68] and the callionymus[69] has a gall upon the liver,\n'
                       'larger in proportion',
                       48,
                       4)),
                     ('footnote_marker',
                      70,
                      ('rom the liver by several thin\n'
                       'passages; the amia[70] has it stretched out upon the intestines, and\n'
                       'e',
                       48,
                       4)),
                     ('footnote_marker',
                      71,
                      ('ogether. In all its internal parts, the bonassus[71] is like the ox.\n'
                       '\n'
                       '[71] Bos grunniens.\n'
                       '\n'
                       '2. The po',
                       48,
                       4)),
                     ('footnote_marker',
                      72,
                      ('the man, dog,\n'
                       'bear, lion, and the wolf. The thos[72] has all its intestines like a\n'
                       'wolf. All these h',
                       48,
                       4)),
                     ('footnote_marker',
                      73,
                      ('toise, the\n'
                       'lizard, and both kinds of crocodiles,[73] and similar quadrupeds; for\n'
                       'they have one simpl',
                       48,
                       4)),
                     ('footnote_marker',
                      74,
                      ('omach. Some have many appendages, as the gobius,[74] galeus,[75]\n'
                       'perca, scorpios,[76] citharus,[77] ',
                       48,
                       4)),
                     ('footnote_marker',
                      75,
                      ('have many appendages, as the gobius,[74] galeus,[75]\n'
                       'perca, scorpios,[76] citharus,[77] trigla,[78] ',
                       48,
                       4)),
                     ('footnote_marker',
                      76,
                      (' as the gobius,[74] galeus,[75]\n'
                       'perca, scorpios,[76] citharus,[77] trigla,[78] and sparus.[79] But\n'
                       't',
                       48,
                       4)),
                     ('footnote_marker',
                      77,
                      (',[74] galeus,[75]\n'
                       'perca, scorpios,[76] citharus,[77] trigla,[78] and sparus.[79] But\n'
                       'the cestreus ha',
                       48,
                       4)),
                     ('footnote_marker',
                      78,
                      (',[75]\n'
                       'perca, scorpios,[76] citharus,[77] trigla,[78] and sparus.[79] But\n'
                       'the cestreus has many on on',
                       48,
                       4)),
                     ('footnote_marker',
                      79,
                      ('rpios,[76] citharus,[77] trigla,[78] and sparus.[79] But\n'
                       'the cestreus has many on one side of the st',
                       48,
                       4)),
                     ('footnote_marker',
                      80,
                      (' the\n'
                       'other. Some have only a few, as the hepatus[80] and the glaucus,[81]\n'
                       'and the chrysophrys[82] al',
                       48,
                       4)),
                     ('footnote_marker',
                      81,
                      (' only a few, as the hepatus[80] and the glaucus,[81]\n'
                       'and the chrysophrys[82] also has only a few, bu',
                       48,
                       4)),
                     ('footnote_marker',
                      82,
                      ('tus[80] and the glaucus,[81]\n'
                       'and the chrysophrys[82] also has only a few, but some individuals\n'
                       'diffe',
                       48,
                       4)),
                     ('footnote_marker',
                      83,
                      ('part extending to the stomach, as in the colœus,[83]\n'
                       'raven, and crow. The quail has the lower part o',
                       48,
                       4)),
                     ('footnote_marker',
                      84,
                      ('he stomach itself like a crop, as the\n'
                       'cenchreis;[84] and there are some which have neither œsophagus',
                       48,
                       4)),
                     ('footnote_marker',
                      85,
                      ('e are birds with a long neck, as the porphyrion.[85]\n'
                       'Almost all these emit a moister excrement than ',
                       48,
                       4)),
                     ('footnote_marker',
                      86,
                      ('the domestic fowl, partridge, duck, night-raven,[86]\n'
                       'localus,[87] ascalaphus,[88] goose, bustard, ow',
                       48,
                       4)),
                     ('footnote_marker',
                      87,
                      ('fowl, partridge, duck, night-raven,[86]\n'
                       'localus,[87] ascalaphus,[88] goose, bustard, owl. Some of th',
                       48,
                       4)),
                     ('footnote_marker',
                      88,
                      (' duck, night-raven,[86]\n'
                       'localus,[87] ascalaphus,[88] goose, bustard, owl. Some of the small\n'
                       'birds ha',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('BOOK THE SECOND.\n'
                       '\n'
                       '\n'
                       'CHAPTER I.\n'
                       '\n'
                       '1. Of the parts of other animals some are common to',
                       31,
                       3)),
                     ('section_number',
                      2,
                      ('en its internal parts are like those of a dog.\n'
                       '\n'
                       '2. Viviparous quadrupeds have fore-legs instead of ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (', but without joints, for it is\n'
                       'cartilaginous.\n'
                       '\n'
                       '3. Man is the only ambidextrous animal. All animals',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('the breast, though they are in that direction.\n'
                       '\n'
                       '4. All animals, excepting the elephant, bend both t',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ("tion, but its hind legs are bent like a man's.\n"
                       '\n'
                       '5. In oviparous quadrupeds, as the crocodile, lizar',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('rds, towards\n'
                       'the side; the legs bend forwards.\n'
                       '\n'
                       '6. No animal bends the joints both of its fore and ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('f\n'
                       'arms, or fore-legs, and these bend forwards.\n'
                       '\n'
                       '7. The seal is like a maimed quadruped, for immedia',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('n shape they are\n'
                       'very like the tail of a fish.\n'
                       '\n'
                       '8. The movements of animals, whether they have four',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('before the left, but follows\n'
                       'it.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. Whatever parts a man has before, a quadruped has',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('head is more\n'
                       'massy than that of other animals.\n'
                       '\n'
                       '2. And all creatures that have their upper part rou',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' eyelid, or only a few hairs under the\n'
                       'eyelid.\n'
                       '\n'
                       '3. But some hairy quadrupeds are rough all over, as',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' kind\n'
                       'of Stag.\n'
                       '\n'
                       '[32] Cameleopard. (Schneider.)\n'
                       '\n'
                       '4. Both of these are horned, and have a cloven hoof',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ope, so named from the brightness of its eyes.\n'
                       '\n'
                       '5. Camels have a part peculiar to themselves, calle',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('isshapen, and small in proportion to its size.\n'
                       '\n'
                       '6. The hoof is cloven; it has not teeth in both jaw',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' body, for even\n'
                       'the calf of his leg is fleshy.\n'
                       '\n'
                       '7. Some sanguineous and viviparous quadrupeds have ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('in those with a solid hoof this is\n'
                       'continuous.\n'
                       '\n'
                       '8. Some animals have horns, others have none; most ',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('a well-formed astragulus.\n'
                       '\n'
                       '[34] Antelope Oryx.\n'
                       '\n'
                       '9. Many animals with cloven hoofs have a talus; no ',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('sed to Chia, the lowest throw, sixes and aces.\n'
                       '\n'
                       '10. All animals with horns are four-footed, unless t',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('s unless destroyed by violence.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. The parts of the mammæ also, and the organs of g',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('s the females, but they are\n'
                       'exceedingly small.\n'
                       '\n'
                       '2. The bear has four, other animals have two mammæ ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' has two mammæ and four nipples, like the cow.\n'
                       '\n'
                       '3. Among animals with a solid hoof the males have n',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('is not\n'
                       'equally free in the boar and the horse.\n'
                       '\n'
                       '4. The elephant has a penis like a horse, but small',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' placed under the thighs, as in other\n'
                       'animals.\n'
                       '\n'
                       '5. The penis is very different in different animals',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' martin, for the martin also has a bony penis.\n'
                       '\n'
                       '6. Again, man being a perfect animal, has the upper',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('irst a child\n'
                       'crawls like a four-footed animal.\n'
                       '\n'
                       '7. Some animals grow in the same proportion through',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('f to the haunch never grows after their birth.\n'
                       '\n'
                       '8. There is a great difference in the teeth of anim',
                       48,
                       3)),
                     ('section_number',
                      9,
                      (' has no horns, has\n'
                       'not teeth in the upper jaw.\n'
                       '\n'
                       '9. Some animals have tusks like the boar, others ha',
                       48,
                       3)),
                     ('section_number',
                      10,
                      (' of\n'
                       'fishes, for all fishes have pointed teeth.\n'
                       '\n'
                       '10. None of these genera have a double row of teeth.',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('oot than a stag, and is\n'
                       'wild, and devours men.\n'
                       '\n'
                       '11. Man sheds his teeth, and so do other animals, as',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('e inner ones, which are similar,\n'
                       'are grown up.\n'
                       '\n'
                       '12. And it is probable that the same takes place in ',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('ow older, in the horse they become more\n'
                       'white.\n'
                       '\n'
                       '13. Those which are called canine teeth are placed b',
                       48,
                       4)),
                     ('section_number',
                      14,
                      ('ore scattered, are generally more short lived.\n'
                       '\n'
                       '14. The last molar teeth, which are called wisdom te',
                       48,
                       4)),
                     ('section_number',
                      15,
                      ('do not cut\n'
                       'their wise teeth at the proper age.\n'
                       '\n'
                       '15. The elephant has four teeth on each side, with w',
                       48,
                       4)),
                     ('section_number',
                      1,
                      (' that it is difficult to see it.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. Animals have very differently-sized mouths, for ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('are like those of a horse or ass.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. Some animals unite in their nature the character',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ("ogs' teeth, and stronger than in\n"
                       'other genera.\n'
                       '\n'
                       '2. The apes are hairy in their upper parts, so as t',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('are, however, very thin,\n'
                       'and altogether small.\n'
                       '\n'
                       '3. Upon the breast are two small mammæ, with two ni',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('is a bad and obscure\n'
                       'representation of a heel.\n'
                       '\n'
                       '4. The feet are used for both the purposes of hands',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('gers are furnished with something\n'
                       'like a palm.\n'
                       '\n'
                       '5. The ape passes more of its time as a quadruped t',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s quadrupeds\n'
                       'are of this nature.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. Oviparous and sanguineous quadrupeds (for no san',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' is visible), unless the lips are drawn aside.\n'
                       '\n'
                       '2. They have no ears, only a passage for hearing; n',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' they cannot bear\n'
                       'the cold air.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. The chameleon has the whole of its body like tha',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('from the German translation\n'
                       'by Strack_, 1816.)\n'
                       '\n'
                       '2. Each of its feet is divided into two parts, havi',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('; its whole body is\n'
                       'rough, like the crocodile.\n'
                       '\n'
                       '3. Its eyes are placed in a hollow, and are very la',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ke\n'
                       'the rest of the body, and so does the tail.\n'
                       '\n'
                       '4. Its movements are slow, like those of the tortoi',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' and even in these there is very little blood.\n'
                       '\n'
                       '5. The brain lies a little above the eyes, and is c',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('self in rocks like the\n'
                       'lizard.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. Birds also have many parts like the animals desc',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('rgest thigh, and\n'
                       'stronger breasts than others.\n'
                       '\n'
                       '2. All birds have claws and many divisions of the f',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ingilla, finch.\n'
                       '\n'
                       '[39] Perhaps Corvus galgulus.\n'
                       '\n'
                       '3. Birds have a mouth, but its construction is pecu',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('r, but feathers;\n'
                       'all the feathers have a stem.\n'
                       '\n'
                       '4. Birds have no tail, but a rump; in birds with lo',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ny heavy thing finding its way into the lungs.\n'
                       '\n'
                       '5. Some tribes of birds have spurs; this is never t',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('e which have spurs, are heavier in their make.\n'
                       '\n'
                       '6. Some birds have a crest, mostly formed of erect ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('er flesh, nor\n'
                       'very unlike flesh.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. Among aquatic animals, there is one class of fis',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' has been distinctly observed by\n'
                       'some persons.\n'
                       '\n'
                       '2. But fish, as we have observed, have neither mamm',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('] Muræna anguilla.\n'
                       '\n'
                       '[42] Perhaps Cepola tænia.\n'
                       '\n'
                       '3. Some fish with branchia have coverings over thei',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('5] The shark tribe.\n'
                       '\n'
                       '[46] Lophius piscatorius.\n'
                       '\n'
                       '4. In some fishes with branchia they are single, in',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('arpis, Carp.\n'
                       '\n'
                       '[55] Xiphias gladius, Swordfish.\n'
                       '\n'
                       '5. And fish differ in other respects besides their ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('mouth as\n'
                       'sometimes to appear without a tongue.\n'
                       '\n'
                       '6. The mouth of some fishes is wide, like viviparou',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('viviparous, except the batrachus.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. The remaining class of sanguineous animals is th',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('f the ocean. Serpents are apodal, like fishes.\n'
                       '\n'
                       '2. There are also marine scolopendræ,[56] very like',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('nd in deep places.\n'
                       '\n'
                       '[56] Nereis, or aphrodite.\n'
                       '\n'
                       '3. And there is a small fish which lives among the ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('gst them.\n'
                       '\n'
                       '[57] Echeneis remora.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. First of all we will speak of the internal parts',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' each other, as the serpent and the\n'
                       'crocodile.\n'
                       '\n'
                       '2. All viviparous quadrupeds have an œsophagus and ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e lungs alike in all, nor similar in position.\n'
                       '\n'
                       '3. All sanguineous animals have a heart, and a divi',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('here is also a bone in the heart of the horse.\n'
                       '\n'
                       '4. Not all animals have lungs, fish and those with ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ius.\n'
                       '\n'
                       '[60] Stryx otus.\n'
                       '\n'
                       '[61] Testudo coriacea.\n'
                       '\n'
                       '5. Some animals have a gall upon the liver, others ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('s elaphus.\n'
                       '\n'
                       '[63] Cervus capreolus, or C. Dama.\n'
                       '\n'
                       '6. All, while they are alive, have worms[64] in the',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('e deer are\n'
                       'fat.\n'
                       '\n'
                       '[64] Possibly Œstras nasalis.\n'
                       '\n'
                       '7. The elephant also has a liver without a gall, bu',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ber.\n'
                       '\n'
                       '[70] A kind of marked scomber, mackerel?\n'
                       '\n'
                       '8. And the same genus often appears to have the gal',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s the liver and the intestines.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. All viviparous quadrupeds have kidneys and a bla',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('assus[71] is like the ox.\n'
                       '\n'
                       '[71] Bos grunniens.\n'
                       '\n'
                       '2. The position which these parts occupy is the sam',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e heart in great fishes is a thick white tube.\n'
                       '\n'
                       '3. A few fishes, as the conger and the eel, have an',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' the\n'
                       'passages unite, as in the lungs of birds.\n'
                       '\n'
                       '4. In all animals the spleen is naturally situated ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('nes, the stomach falls forward into the mouth.\n'
                       '\n'
                       '5. All the animals that have been mentioned have a ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('es through the diaphragm to\n'
                       'the great stomach.\n'
                       '\n'
                       '6. The internal part of this is rough, and folded t',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('and smooth folds; after this are the entrails.\n'
                       '\n'
                       '7. This is the nature of the stomach of animals wit',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('.\n'
                       '\n'
                       '[72] Felis onza, perhaps also canis aureus.\n'
                       '\n'
                       '8. And the nature of the bowels differs in the befo',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('the spleen is small\n'
                       'in proportion to its size.\n'
                       '\n'
                       '9. The stomach and intestines of oviparous quadrupe',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('[73] Crocodilus niloticus and Lacerta stellio.\n'
                       '\n'
                       '10. The class of serpents in almost every part of th',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('t be mistaken for them,\n'
                       'from their similarity.\n'
                       '\n'
                       '11. For the trachea is very long, and the œsophagus ',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('in intestine, which is\n'
                       'alike to its extremity.\n'
                       '\n'
                       '12. Behind the pharynx is a small kidney-shaped hear',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('r lizards be cut off,\n'
                       'they will be reproduced.\n'
                       '\n'
                       '13. The same remarks will apply to the intestines an',
                       48,
                       4)),
                     ('section_number',
                      14,
                      ('[81] Probably Gobio gozo.\n'
                       '\n'
                       '[82] Sparus aurata.\n'
                       '\n'
                       '14. Birds have their internal parts different from e',
                       48,
                       4)),
                     ('section_number',
                      15,
                      ('re it descends into the\n'
                       'stomach it is smaller.\n'
                       '\n'
                       '15. In most birds the stomach is fleshy and thick, a',
                       48,
                       4)),
                     ('section_number', 16, ('16. ', 0, 4)),
                     ('section_number', 17, ('17. ', 0, 4))]),
                   ('ha-3',
                    ('BOOK THE THIRD.\n\n\nCHAPTER I.\n\n1. We have treated o', 0, 0),
                    [('heading', ('book', 'BOOK THE THIRD.'), ('BOOK THE THIRD.', 0, 15)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('heading', ('chapter', 'XIII'), ('CHAPTER XIII.', 0, 13)),
                     ('heading', ('chapter', 'XIV'), ('CHAPTER XIV.', 0, 12)),
                     ('heading', ('chapter', 'XV'), ('CHAPTER XV.', 0, 11)),
                     ('heading', ('chapter', 'XVI'), ('CHAPTER XVI.', 0, 12)),
                     ('heading', ('chapter', 'XVII'), ('CHAPTER XVII.', 0, 13)),
                     ('footnote',
                      89,
                      ('[89] Syennesis, a physician of Cyprus. Very little is known of him; he\n'
                       'must have lived in or before the fourth century B.C.',
                       0,
                       123)),
                     ('footnote',
                      90,
                      ('[90] Diogenes of Apollonia was an eminent natural philosopher of Crete,\n'
                       'in the fifth century B.C. He wrote a work, περὶ φύσεως, in which he\n'
                       'treated of natural philosophy in the widest sense of the words: a few\n'
                       'fragments are still extant, of which this quoted by Aristotle is the\n'
                       'longest.',
                       0,
                       287)),
                     ('footnote',
                      91,
                      ('[91] Polybus, a pupil of Hippocrates, a native of the island of Cos; he\n'
                       'lived in the fourth century B.C. Many treatises on medical subjects are\n'
                       'attributed to him.',
                       0,
                       162)),
                     ('footnote', 92, ('[92] Iliad. xiii. 546.', 0, 22)),
                     ('footnote', 93, ('[93] Cervis Capreolus, or C. dama.', 0, 34)),
                     ('footnote', 94, ('[94] Antilope gnou.', 0, 19)),
                     ('footnote', 95, ('[95] Balæna Mysticetus.', 0, 23)),
                     ('footnote', 96, ('[96] Varicose veins.', 0, 20)),
                     ('footnote', 97, ('[97] Some kind of domestic goat, but not known.', 0, 47)),
                     ('footnote', 98, ('[98] Herodotus, iii. c. 97, 101.', 0, 32)),
                     ('footnote_marker',
                      89,
                      (' of those which are\n'
                       'external.\n'
                       '\n'
                       '3. For Syennesis,[89] a Cyprian physician, speaks thus: "The larger\n'
                       'v',
                       48,
                       4)),
                     ('footnote_marker',
                      90,
                      ('n or before the fourth century B.C.\n'
                       '\n'
                       '4. Diogenes[90] of Apollonia writes thus: "The veins are thus p',
                       48,
                       4)),
                     ('footnote_marker',
                      91,
                      (' opinions of Syennesis and Diogenes.\n'
                       '\n'
                       '8. Polybus[91] writes thus: "There are four pair of veins, one',
                       48,
                       4)),
                     ('footnote_marker',
                      92,
                      ('sses up the\n'
                       'back and returns again to the neck;"[92] and from this vein branches\n'
                       'extend to each rib ',
                       48,
                       4)),
                     ('footnote_marker',
                      93,
                      ('most animals, but not in that of the stag, prox,[93] and\n'
                       'bubalis,[94] and some others; so that their',
                       48,
                       4)),
                     ('footnote_marker',
                      94,
                      (' not in that of the stag, prox,[93] and\n'
                       'bubalis,[94] and some others; so that their blood does not c',
                       48,
                       4)),
                     ('footnote_marker',
                      95,
                      ('ts cheeks, and upon its feet, and the mysticetus[95] has no\n'
                       "teeth in its mouth, but hairs, like hog'",
                       48,
                       4)),
                     ('footnote_marker',
                      96,
                      (' in the nose or anus, and a disease\n'
                       'called ixia.[96] When the blood becomes corrupted in the body, p',
                       48,
                       4)),
                     ('footnote_marker',
                      97,
                      ('iven freely to the sheep, goat, ox, and chimœra,[97]\n'
                       'for they cause the udder to be distended; and i',
                       48,
                       4)),
                     ('footnote_marker',
                      98,
                      ('en he says that the Ethiopians have black semen.[98] The\n'
                       'semen comes out white and thick if it is he',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('BOOK THE THIRD.\n\n\nCHAPTER I.\n\n1. We have treated of the other internal parts of a',
                       30,
                       3)),
                     ('section_number',
                      2,
                      ('dal animal which is not internally\n'
                       'viviparous.\n'
                       '\n'
                       '2. Birds have testicles, but they are internal and ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' in swine, in others\n'
                       'they hang down as in man.\n'
                       '\n'
                       '3. It has also been observed that neither fishes no',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('hey will each be considered more particularly.\n'
                       '\n'
                       '4. All oviparous animals, whether bipeds or quadrup',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('es more conspicuous immediately after coition.\n'
                       '\n'
                       '5. And these passages, both in fish and other anima',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('osed that they had\n'
                       'no testicles during winter.\n'
                       '\n'
                       '6. In some of those animals in which the testicles ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' external testes\n'
                       'they are placed in a scrotum.\n'
                       '\n'
                       '7. This is the nature of the testicles of all vivip',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('te upon the penis\n'
                       'towards the fore-part of it.\n'
                       '\n'
                       '8. And both these passages which are reflected back',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('m will illustrate the position of these parts.\n'
                       '\n'
                       '9. The origin of the passage from the trachea, _a_;',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('his is the\n'
                       'nature of the testicles of animals.\n'
                       '\n'
                       '10. The uterus of the females that possess this orga',
                       48,
                       4)),
                     ('section_number',
                      11,
                      (' and the vagina and os uteri are\n'
                       'called metra.\n'
                       '\n'
                       '11. In all viviparous animals, whether bipeds or qua',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('y, and\n'
                       'therefore it may be resolved into many.\n'
                       '\n'
                       '12. In the uterus of birds the vagina is below, fles',
                       48,
                       4)),
                     ('section_number',
                      13,
                      (' the ova are higher up and near the diaphragm.\n'
                       '\n'
                       '13. In those apodal creatures which are outwardly vi',
                       48,
                       4)),
                     ('section_number', 14, ('14. ', 0, 4)),
                     ('section_number', 15, ('15. ', 0, 4)),
                     ('section_number',
                      1,
                      ('\n'
                       'heterogeneous parts of animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. Of the homogeneous parts of animals, the blood i',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('legm, and bile, both the yellow and the\n'
                       'black.\n'
                       '\n'
                       '2. But inasmuch as the blood and the veins seem to ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('om the appearance of those which are\n'
                       'external.\n'
                       '\n'
                       '3. For Syennesis,[89] a Cyprian physician, speaks t',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ave lived in or before the fourth century B.C.\n'
                       '\n'
                       '4. Diogenes[90] of Apollonia writes thus: "The vein',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('which this quoted by Aristotle is the\n'
                       'longest.\n'
                       '\n'
                       '5. "The extremity of these veins is divided, one br',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('rsus of the foot, and\n'
                       'from thence to the toes.\n'
                       '\n'
                       '6. "A number of small veins are distributed on the ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('y disease in the neighbourhood of the stomach.\n'
                       '\n'
                       '7. "Other veins pass from these, beneath the breast',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('se are\n'
                       'the opinions of Syennesis and Diogenes.\n'
                       '\n'
                       '8. Polybus[91] writes thus: "There are four pair of',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('ses on medical subjects are\n'
                       'attributed to him.\n'
                       '\n'
                       '9. "The third pair of veins, from the temple throug',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('r the abdomen to the pudendum."\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. The opinions of other persons are nearly these; ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' sinewy portion which is seen in\n'
                       'dead animals.\n'
                       '\n'
                       '2. These veins have their origin in the heart, for ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('the two smaller are far less than the greater.\n'
                       '\n'
                       '3. All these are perforated towards the lungs, but ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' the body, it becomes narrow and quite\n'
                       'sinewy.\n'
                       '\n'
                       '4. A portion of the great vein is first of all exte',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('that\n'
                       'the whole lung seems to be full of blood.\n'
                       '\n'
                       '5. And the passages from the vein are above the tub',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ivided in this manner.\n'
                       '\n'
                       '[92] Iliad. xiii. 546.\n'
                       '\n'
                       '6. And above these, from that part which is continu',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('bility, with closed\n'
                       'eyes, but without choking.\n'
                       '\n'
                       '7. Extending in this manner, and receiving the trac',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('s upon the membrane which surrounds the brain.\n'
                       '\n'
                       '8. The brain never contains blood in any animal, no',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ss than those of the great\n'
                       'vein.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. The veins, then, are thus distributed in the par',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ases of the liver by\n'
                       'venesection in this vein.\n'
                       '\n'
                       '2. From the left of this there is a short and wide ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('veins\n'
                       'branch off from them around these parts.\n'
                       '\n'
                       '3. Both the aorta and the great vein continue as fa',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' the junction is formed by small sinewy veins.\n'
                       '\n'
                       '4. The aorta leaves the heart as a large hollow pas',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('t are taken up in the substance of the kidney.\n'
                       '\n'
                       '5. Two other strong and continuous passages reach f',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('t many and thick ones\n'
                       'reach it from the aorta.\n'
                       '\n'
                       '6. From the aorta and great vein branches are distr',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('nd they join with\n'
                       'other veins below the knees.\n'
                       '\n'
                       '7. The nature and origin of the veins are evident f',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('n all, even the smallest animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. The following is the nature of the sinews of ani',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ins in\n'
                       'lean persons that in fat ones is flesh.\n'
                       '\n'
                       '2. The sinews are drawn round the joints and flexur',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e contiguous are bound together by the sinews.\n'
                       '\n'
                       '3. And there are many sinews round all the bones; t',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('stroyed. Neither\n'
                       'does it unite after division.\n'
                       '\n'
                       '4. Numbness does not take place in those parts of t',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('are most distinct near the fins.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The fibres are between the sinews and the veins;',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('r C. dama.\n'
                       '\n'
                       '[94] Antilope gnou.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. The bones of animals depend upon one bone, and a',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ed the skull, the saw-like\n'
                       'part is the suture.\n'
                       '\n'
                       '2. This is not alike in all animals, for the craniu',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('he ears, and are\n'
                       'small compared with the rest.\n'
                       '\n'
                       '3. From the head the jaw-bones descend. All other a',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('se are the only bones too hard\n'
                       'to be engraved.\n'
                       '\n'
                       '4. From the spinal-column, which is the point of un',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' fore legs the nature of the bone is the same.\n'
                       '\n'
                       '5. At the extremity of the lower part of the spinal',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' whilst others, in the same animal,\n'
                       'have none.\n'
                       '\n'
                       '6. Some animals do not appear to have any marrow at',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('ine, which is like the backbone of quadrupeds.\n'
                       '\n'
                       '7. It is a peculiarity in fish that some species ha',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('rtebral column; the lesser have a spinous one.\n'
                       '\n'
                       '8. For all sanguineous animals have either a bony, ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ature of the bones of animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. Cartilage is of the same nature as bone, but it ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' and\n'
                       'extremities of their bones.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. There is another class of parts, which, though n',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('olours, the\n'
                       'nails also are of the same nature.\n'
                       '\n'
                       '2. But the teeth are like bones; wherefore, in blac',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('se that are\n'
                       'cut off, we shall speak hereafter.\n'
                       '\n'
                       '3. The horns are more nearly allied to skin than to',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('sts, and\n'
                       'the eagle amongst birds.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. This is the nature of hair and its analogues and',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (', if they are such\n'
                       'as to be covered with hair.\n'
                       '\n'
                       '2. And the case is similar in those animals which a',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' Straight\n'
                       'hair is soft, crisped hair is harsh.\n'
                       '\n'
                       '3. It is the nature of hair to split; and different',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('not different from bones in point of hardness.\n'
                       '\n'
                       '4. Man has the thinnest skin in proportion to his s',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('not hair, but those which are described above.\n'
                       '\n'
                       '5. The colour of the hair changes in men as they gr',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('d part, and\n'
                       'last of all the hair on the pubes.\n'
                       '\n'
                       '6. Some of the hair exists on the body at the perio',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('akes place before the commencement of puberty.\n'
                       '\n'
                       '7. Children, women, and eunuchs never become bald. ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ons are barren who have not hair on the pubes.\n'
                       '\n'
                       '8. The rest of the hair grows proportionally, eithe',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('omes again, but not after it has done growing.\n'
                       '\n'
                       '9. Every hair has at its root a glutinous moisture,',
                       48,
                       3)),
                     ('section_number',
                      10,
                      (' while that which comes after birth increases.\n'
                       '\n'
                       '10. Those who suffer from enlarged veins are less li',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('d the claws grow in\n'
                       'the same way as the nails.\n'
                       '\n'
                       '11. Feathered animals, like birds, do not change the',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('re not acquainted\n'
                       'with them to recognise them.\n'
                       '\n'
                       '12. And many animals change their colour with a chan',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('k that\n'
                       'Homer called the Scamander the Xanthus.\n'
                       '\n'
                       '13. Other animals have no hair internally, nor upon ',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('l dies.\n'
                       '\n'
                       '[95] Balæna Mysticetus.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. There are membranes in all sanguineous animals. ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' deprived of their membranes, become inflamed.\n'
                       '\n'
                       '2. The omentum is a membrane. All sanguineous anima',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ed in\n'
                       'the same way from the principal stomach.\n'
                       '\n'
                       '3. The bladder also is membranous, but its characte',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('age, bone, and their analogues.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. In all sanguineous animals, flesh, and that whic',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ndance of good food have fat instead of flesh.\n'
                       '\n'
                       '2. Those that have much flesh have smaller veins an',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('t flesh have small intestines.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIII.\n'
                       '\n'
                       '1. Adeps and fat differ from each other, for fat is',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('t have not cutting teeth in both jaws are\n'
                       'fat.\n'
                       '\n'
                       '2. Of the viscera in some animals the liver is full',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('specially in those which\n'
                       'take little exercise.\n'
                       '\n'
                       '3. The brain of adipose animals is unctuous, as in ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('he day, in order that they may\n'
                       'take less food.\n'
                       '\n'
                       '4. The fat around the pupil of the eye is common to',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' their proper width and length.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIV.\n'
                       '\n'
                       '1. The following is the nature of the blood. This i',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ss it\n'
                       'is vitiated either by nature or disease.\n'
                       '\n'
                       '2. In living animals it is always warm and moist, b',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ts surrounding the bones\n'
                       'are most corruptible.\n'
                       '\n'
                       '3. Man has the thinnest and purest blood, that of t',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' mass, but into separate and\n'
                       'divided portions.\n'
                       '\n'
                       '4. In sleeping animals, the blood in the extremitie',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('m than in\n'
                       'other females.\n'
                       '\n'
                       '[96] Varicose veins.\n'
                       '\n'
                       '5. When this blood is diseased, it is called a floo',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ecause it has become more fluid.\n'
                       '\n'
                       '\n'
                       'CHAPTER XV.\n'
                       '\n'
                       '1. Concerning marrow, for this is one of the fluids',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('le marrow, in some\n'
                       'none at all.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVI.\n'
                       '\n'
                       '1. These fluids are nearly always co-existent with ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('and whale, for these also have mammæ and milk.\n'
                       '\n'
                       '2. Those animals that are only externally viviparou',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' place that of the ass.\n'
                       "Cow's milk is thicker.\n"
                       '\n'
                       '3. Under the influence of cold, milk does not coagu',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('s good as that of\n'
                       'those which have young ones.\n'
                       '\n'
                       '4. The males, both of man and other animals, rarely',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('a great quantity has been produced by suction.\n'
                       '\n'
                       '5. There is a fatness in milk which becomes oily wh',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ance of\n'
                       'milk, nor will their milk make cheese.\n'
                       '\n'
                       '6. Milk is coagulated by the juice of figs, and by ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' the hare. The rennet of the fawn is the\n'
                       'best.\n'
                       '\n'
                       '7. The greater or less quantity of milk drawn from ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('hey have received this name from king Pyrrhus.\n'
                       '\n'
                       '8. Some kinds of food check the milk, as the medic ',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('97] Some kind of domestic goat, but not known.\n'
                       '\n'
                       '9. The milk lasts a long time in those that have it',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' cheese is better for infants.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVII.\n'
                       '\n'
                       '1. All sanguineous animals eject the spermatic flui',
                       48,
                       3))]),
                   ('ha-4',
                    ('BOOK THE FOURTH.\n\n\nCHAPTER I.\n\n1. We have hitherto', 0, 0),
                    [('heading', ('book', 'BOOK THE FOURTH.'), ('BOOK THE FOURTH.', 0, 16)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('footnote', 99, ('[99] The Cephalopoda.', 0, 21)),
                     ('footnote', 100, ('[100] Sepia officinalis.', 0, 24)),
                     ('footnote', 101, ('[101] Loligo vulgaris (_Owen_).', 0, 31)),
                     ('footnote', 102, ('[102] Loligo media (_Owen_).', 0, 28)),
                     ('footnote', 103, ('[103] Sepia octopodia.', 0, 22)),
                     ('footnote',
                      104,
                      ('[104] Köhler supposes the part called by Aristotle _mytis_ to have\n'
                       'been the glandular appendages on the vena cava and two visceral veins.\n'
                       "(_Owen in Todd's Cyclopedia of Anatomy, Art. Cephalopoda._)",
                       0,
                       197)),
                     ('footnote', 105, ('[105] Probably the branchia.', 0, 28)),
                     ('footnote', 106, ('[106] Eledone moschata.--_Leach._ (_Owen._)', 0, 43)),
                     ('footnote', 107, ('[107] Eledone cirrosa.--_Leach._ (_Owen._)', 0, 42)),
                     ('footnote', 108, ('[108] Argonauta argo. (_Owen._)', 0, 31)),
                     ('footnote',
                      109,
                      ('[109] This is probably the meaning of the passage. Two kinds of pectens\n'
                       'were distinguished; the one large, hollow, and of a dark colour, the\n'
                       'other broad and sweeter, but harsh.',
                       0,
                       176)),
                     ('footnote', 110, ('[110] Nautilus Pompilius (_Owen._)', 0, 34)),
                     ('footnote', 111, ("[111] Palinurus, spiny lobster (Bell's crustacea).", 0, 50)),
                     ('footnote', 112, ('[112] Lobster.', 0, 14)),
                     ('footnote', 113, ('[113] Prawns.', 0, 13)),
                     ('footnote', 114, ('[114] Crabs.', 0, 12)),
                     ('footnote', 115, ('[115] Shrimp.', 0, 13)),
                     ('footnote', 116, ('[116] Perhaps Prawn.', 0, 20)),
                     ('footnote', 117, ('[117] Perhaps Maia squinado.', 0, 28)),
                     ('footnote', 118, ('[118] Cancer paguras, Great crab.', 0, 33)),
                     ('footnote', 119, ('[119] Perhaps the liver.', 0, 24)),
                     ('footnote', 120, ('[120] Land snails.', 0, 18)),
                     ('footnote', 121, ('[121] Marine.', 0, 13)),
                     ('footnote', 122, ('[122] Bivalves.', 0, 15)),
                     ('footnote', 123, ('[123] Some small land snail with a conical shell.', 0, 49)),
                     ('footnote', 124, ('[124] Purpura.', 0, 14)),
                     ('footnote', 125, ('[125] Whelk.', 0, 12)),
                     ('footnote', 126, ('[126] Patella, limpet.', 0, 22)),
                     ('footnote', 127, ('[127] Ascidians.', 0, 16)),
                     ('footnote', 128, ('[128] Chama, L.', 0, 15)),
                     ('footnote', 129, ('[129] Ostrea edulis.', 0, 20)),
                     ('footnote', 130, ('[130] The so-called liver (_Strack_). Papaver (_Scaliger_).', 0, 59)),
                     ('footnote', 131, ('[131] Hermit crab.', 0, 18)),
                     ('footnote', 132, ('[132] Cancer Diogenes.', 0, 22)),
                     ('footnote', 133, ('[133] Echinus esculentus.', 0, 25)),
                     ('footnote', 134, ('[134] Ascidian mollusks.', 0, 24)),
                     ('footnote', 135, ('[135] Actiniæ.', 0, 14)),
                     ('footnote', 136, ('[136] Wild bee.', 0, 15)),
                     ('footnote', 137, ('[137] Chafer.', 0, 13)),
                     ('footnote', 138, ('[138] Beetle.', 0, 13)),
                     ('footnote', 139, ('[139] Phalangium Cancroides. _Linn. Schneider._', 0, 47)),
                     ('footnote', 140, ('[140] Butterfly.', 0, 16)),
                     ('footnote', 141, ('[141] Locust.', 0, 13)),
                     ('footnote', 142, ('[142] Perhaps Pennatula.', 0, 24)),
                     ('footnote',
                      143,
                      ("[143] Perhaps Cottus gobio L., miller's thumb. Salmo Fario (_Strack_).", 0, 70)),
                     ('footnote', 144, ('[144] Mullet.', 0, 13)),
                     ('footnote', 145, ('[145] Unknown.', 0, 14)),
                     ('footnote', 146, ('[146] Perca Labrax.', 0, 19)),
                     ('footnote', 147, ('[147] Scomber.', 0, 14)),
                     ('footnote', 148, ('[148] Unknown.', 0, 14)),
                     ('footnote', 149, ('[149] A fish living in shoals.', 0, 30)),
                     ('footnote', 150, ('[150] Perhaps some species of ant.', 0, 34)),
                     ('footnote', 151, ('[151] Trigla Lyra.', 0, 18)),
                     ('footnote', 152, ('[152] Cottus cataphractus.', 0, 26)),
                     ('footnote', 153, ('[153] Zeus faber.', 0, 17)),
                     ('footnote', 154, ('[154] Trigla hirundo.', 0, 21)),
                     ('footnote', 155, ('[155] Flying fish.', 0, 18)),
                     ('footnote', 156, ('[156] Pleuronectes Lingua and Rhombus.', 0, 38)),
                     ('footnote', 157, ('[157] Perca marina, or Sparus erithrinus.', 0, 41)),
                     ('footnote', 158, ('[158] Aranca tarantula.', 0, 23)),
                     ('footnote', 159, ('[159] Lacerta Gekko.', 0, 20)),
                     ('footnote_marker',
                      99,
                      ('any classes of these, first of all the mollusca.[99] These are\n'
                       'ex-sanguineous animals, which have th',
                       48,
                       4)),
                     ('footnote_marker',
                      100,
                      ('t feet, with a double row\n'
                       'of suckers. The sepia,[100] teuthis,[101] and teuthos[102] possess as a\n'
                       'cha',
                       48,
                       5)),
                     ('footnote_marker',
                      101,
                      (' double row\n'
                       'of suckers. The sepia,[100] teuthis,[101] and teuthos[102] possess as a\n'
                       'characteristic pa',
                       48,
                       5)),
                     ('footnote_marker',
                      102,
                      ('ckers. The sepia,[100] teuthis,[101] and teuthos[102] possess as a\n'
                       'characteristic part two long probo',
                       48,
                       5)),
                     ('footnote_marker',
                      103,
                      (').\n'
                       '\n'
                       '[102] Loligo media (_Owen_).\n'
                       '\n'
                       '6. The polypus[103] uses its tentacula both as feet and hands, for ',
                       48,
                       5)),
                     ('footnote_marker',
                      104,
                      ('o viscus, except that which is called the\n'
                       'mytis,[104] and the ink which is upon it. The most abundant',
                       48,
                       5)),
                     ('footnote_marker',
                      105,
                      ('opoda._)\n'
                       '\n'
                       '12. There are some appearances of hair[105] in their bodies; the sepia,\n'
                       'teuthis, and teutho',
                       48,
                       5)),
                     ('footnote_marker',
                      106,
                      (' and two others, one of which is called\n'
                       'eledone,[106] differs in the length of its feet, and is the o',
                       48,
                       5)),
                     ('footnote_marker',
                      107,
                      ('the rest have two;\n'
                       'the other is called bolitæna,[107] and sometimes ozolis.\n'
                       '\n'
                       '[106] Eledone moschata.-',
                       48,
                       5)),
                     ('footnote_marker',
                      108,
                      ('well in shells, which some persons\n'
                       'call nautilus[108] (and nauticus), and others call it the egg of t',
                       48,
                       5)),
                     ('footnote_marker',
                      109,
                      ('t like\n'
                       'that which has its shells close together.[109] This animal generally\n'
                       'feeds near the land; when',
                       48,
                       5)),
                     ('footnote_marker',
                      110,
                      ('n form, like the bolitæna; and there is\n'
                       'another,[110] which inhabits a shell like a snail. This anima',
                       48,
                       5)),
                     ('footnote_marker',
                      111,
                      ('the malocostraca, there is one genus, of carabi,[111] and\n'
                       'another, very like it, of astaci;[112] thes',
                       48,
                       5)),
                     ('footnote_marker',
                      112,
                      ('rabi,[111] and\n'
                       'another, very like it, of astaci;[112] these differ from the carabi,\n'
                       'which have no cla',
                       48,
                       5)),
                     ('footnote_marker',
                      113,
                      ('er respects. There is a third\n'
                       'genus, of carides,[113] and a fourth, of carcini.[114] There are more\n'
                       'g',
                       48,
                       5)),
                     ('footnote_marker',
                      114,
                      ('enus, of carides,[113] and a fourth, of carcini.[114] There are more\n'
                       'genera of carides, and of carcin',
                       48,
                       5)),
                     ('footnote_marker',
                      115,
                      ('of carcini; for among the carides are the\n'
                       'cyphæ,[115] the crangon,[116] and a small species, for thes',
                       48,
                       5)),
                     ('footnote_marker',
                      116,
                      ('ong the carides are the\n'
                       'cyphæ,[115] the crangon,[116] and a small species, for these never grow\n'
                       'large',
                       48,
                       5)),
                     ('footnote_marker',
                      117,
                      ('umerated;\n'
                       'the largest genus is that called maia,[117] the next to this the\n'
                       'pagurus,[118] and the Hera',
                       48,
                       5)),
                     ('footnote_marker',
                      118,
                      (' called maia,[117] the next to this the\n'
                       'pagurus,[118] and the Heracleot carcini; and, again, those th',
                       48,
                       5)),
                     ('footnote_marker',
                      119,
                      ('a place for\n'
                       'their ova, and the part called mytis[119] or mecon, which is greater\n'
                       'or less, and the pec',
                       48,
                       5)),
                     ('footnote_marker',
                      120,
                      ('ure.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. The testacea, as cochleæ,[120] and cochli,[121] and all that are\n'
                       'called ostrea',
                       48,
                       5)),
                     ('footnote_marker',
                      121,
                      ('.\n'
                       '\n'
                       '1. The testacea, as cochleæ,[120] and cochli,[121] and all that are\n'
                       'called ostrea,[122] and the fa',
                       48,
                       5)),
                     ('footnote_marker',
                      122,
                      ('and cochli,[121] and all that are\n'
                       'called ostrea,[122] and the family of echini, are composed of flesh',
                       48,
                       5)),
                     ('footnote_marker',
                      123,
                      ('d, as the land snails and those called\n'
                       'coccalia,[123] and in the sea the purpura[124] and the ceryx,[',
                       48,
                       5)),
                     ('footnote_marker',
                      124,
                      ('called\n'
                       'coccalia,[123] and in the sea the purpura[124] and the ceryx,[125] the\n'
                       'cochlus, and all the tu',
                       48,
                       5)),
                     ('footnote_marker',
                      125,
                      ('] and in the sea the purpura[124] and the ceryx,[125] the\n'
                       'cochlus, and all the turbinated shells.\n'
                       '\n'
                       '[1',
                       48,
                       5)),
                     ('footnote_marker',
                      126,
                      (' and the fleshy part is uncovered, as the lepas.[126]\n'
                       'Some of the bivalves can open, as the pectens a',
                       48,
                       5)),
                     ('footnote_marker',
                      127,
                      ('l naked flesh, as those which are called tethya.[127]\n'
                       '\n'
                       '[126] Patella, limpet.\n'
                       '\n'
                       '[127] Ascidians.\n'
                       '\n'
                       '3. A',
                       48,
                       5)),
                     ('footnote_marker',
                      128,
                      ('and some conchæ, called by some\n'
                       'persons galaces;[128] other shells are rough, as the limnostrea,[129]',
                       48,
                       5)),
                     ('footnote_marker',
                      129,
                      ('[128] other shells are rough, as the limnostrea,[129]\n'
                       'pinnæ, some kinds of conchæ, and the whelk; and',
                       48,
                       5)),
                     ('footnote_marker',
                      130,
                      ('n of the bowel is\n'
                       'around the helix of the mecon,[130] and here it is wider. The mecon is,\n'
                       'as it were,',
                       48,
                       5)),
                     ('footnote_marker',
                      131,
                      (' dissections.\n'
                       '\n'
                       '14. The creature called carcinium[131] resembles both the malacostraca\n'
                       'and the testace',
                       48,
                       5)),
                     ('footnote_marker',
                      132,
                      ('lls\n'
                       'very firmly; this animal is called cyllarus.[132] The nerita has a\n'
                       'smooth, large, round shell, in',
                       48,
                       5)),
                     ('footnote_marker',
                      133,
                      ('ea, and rare. Those which are\n'
                       'called echinometræ[133] are the largest of all. Besides this, there\n'
                       'is ',
                       48,
                       5)),
                     ('footnote_marker',
                      134,
                      ('m.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The creatures called tethya[134] have a most distinct character,\n'
                       'for in these al',
                       48,
                       5)),
                     ('footnote_marker',
                      135,
                      ('tly ochreous,\n'
                       'partly red.\n'
                       '\n'
                       '4. The class acalephe[135] is peculiar; it adheres to rocks like some\n'
                       'of t',
                       48,
                       5)),
                     ('footnote_marker',
                      136,
                      ('hat are naturally related, as the bee, anthrene,[136] and wasp,\n'
                       'and such like; again, those which hav',
                       48,
                       5)),
                     ('footnote_marker',
                      137,
                      ('eir wings enclosed in a case,\n'
                       'as the melolontha,[137] carabus,[138] cantharis, and such like. The\n'
                       'com',
                       48,
                       5)),
                     ('footnote_marker',
                      138,
                      ('osed in a case,\n'
                       'as the melolontha,[137] carabus,[138] cantharis, and such like. The\n'
                       'common parts of a',
                       48,
                       5)),
                     ('footnote_marker',
                      139,
                      ('ws, and so has the little scorpion-like\n'
                       'creature[139] found in books. The winged insects, in addition',
                       48,
                       5)),
                     ('footnote_marker',
                      140,
                      ('ome have a horn before their eyes, as the psychæ[140] and carabi.\n'
                       'Of the jumping insects, some have t',
                       48,
                       5)),
                     ('footnote_marker',
                      141,
                      ('is either simple or convoluted, as in the acris.[141]\n'
                       'The tettix (grasshopper) alone of this, or any ',
                       48,
                       5)),
                     ('footnote_marker',
                      142,
                      ('shields, of a red colour, with many fins; others[142] like the human\n'
                       'penis in appearance and size, bu',
                       48,
                       5)),
                     ('footnote_marker',
                      143,
                      ('under the stones, which\n'
                       'some persons call cotti:[143] from their dwelling beneath rocks, they\n'
                       'catch t',
                       48,
                       5)),
                     ('footnote_marker',
                      144,
                      (' which have the most acute ears are the cestreus[144]\n'
                       '(chremps),[145] labrax,[146] salpe,[147] chromi',
                       48,
                       5)),
                     ('footnote_marker',
                      145,
                      ('most acute ears are the cestreus[144]\n'
                       '(chremps),[145] labrax,[146] salpe,[147] chromis,[148] and all ',
                       48,
                       5)),
                     ('footnote_marker',
                      146,
                      ('rs are the cestreus[144]\n'
                       '(chremps),[145] labrax,[146] salpe,[147] chromis,[148] and all such\n'
                       'fishes; ',
                       48,
                       5)),
                     ('footnote_marker',
                      147,
                      ('estreus[144]\n'
                       '(chremps),[145] labrax,[146] salpe,[147] chromis,[148] and all such\n'
                       'fishes; in others th',
                       48,
                       5)),
                     ('footnote_marker',
                      148,
                      ('chremps),[145] labrax,[146] salpe,[147] chromis,[148] and all such\n'
                       'fishes; in others the sense of hea',
                       48,
                       5)),
                     ('footnote_marker',
                      149,
                      (' strong smell.\n'
                       '\n'
                       '13. And the fish called rhyades,[149] when the washings of fish or\n'
                       'of fœtid drains ar',
                       48,
                       5)),
                     ('footnote_marker',
                      150,
                      (' from a great distance, as the bee and\n'
                       'the cnips[150] scent honey, for they perceive it from a long d',
                       48,
                       5)),
                     ('footnote_marker',
                      151,
                      ('eak; these are said to\n'
                       'have a voice, as the lyra[151] and chromi,[152] for these utter, as\n'
                       'it were, a',
                       48,
                       5)),
                     ('footnote_marker',
                      152,
                      ('id to\n'
                       'have a voice, as the lyra[151] and chromi,[152] for these utter, as\n'
                       'it were, a grunt; so does t',
                       48,
                       5)),
                     ('footnote_marker',
                      153,
                      ('the capros, a fish of the Achelous, the\n'
                       'chalceus[153] and coccyx,[154] for the one utters a sound lik',
                       48,
                       5)),
                     ('footnote_marker',
                      154,
                      ('h of the Achelous, the\n'
                       'chalceus[153] and coccyx,[154] for the one utters a sound like hissing,\n'
                       'the ot',
                       48,
                       5)),
                     ('footnote_marker',
                      155,
                      ('ng, as it is called; and so do the sea-swallows,[155]\n'
                       'for they also fly through the air in the same w',
                       48,
                       5)),
                     ('footnote_marker',
                      156,
                      ('an of coition; and so\n'
                       'also in fishes the psetus,[156] erythrhinus,[157] and the channa. All\n'
                       'these app',
                       48,
                       5)),
                     ('footnote_marker',
                      157,
                      (' so\n'
                       'also in fishes the psetus,[156] erythrhinus,[157] and the channa. All\n'
                       'these appear to have ova.\n'
                       '\n',
                       48,
                       5)),
                     ('footnote_marker',
                      158,
                      ('rger than the males, as the serpent, phalangium,[158]\n'
                       'ascalabotes,[159] and frog; in fish likewise, a',
                       48,
                       5)),
                     ('footnote_marker',
                      159,
                      ('s, as the serpent, phalangium,[158]\n'
                       'ascalabotes,[159] and frog; in fish likewise, as in most of the s',
                       48,
                       5)),
                     ('section_number',
                      1,
                      ('BOOK THE FOURTH.\n'
                       '\n'
                       '\n'
                       'CHAPTER I.\n'
                       '\n'
                       '1. We have hitherto treated of sanguineous animals,',
                       31,
                       3)),
                     ('section_number',
                      2,
                      ('s of carabi and cancri.\n'
                       '\n'
                       '[99] The Cephalopoda.\n'
                       '\n'
                       '2. Another class is that of the testacea. These are',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('nails and oysters are\n'
                       'instances of this class.\n'
                       '\n'
                       '3. The fourth class is that of insects, which inclu',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('h winged and apterous, and so is the glowworm.\n'
                       '\n'
                       '4. These are the parts of animals of the class moll',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ad is placed between the feet and the abdomen.\n'
                       '\n'
                       '5. All the polypi, except one kind, have eight feet',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('lgaris (_Owen_).\n'
                       '\n'
                       '[102] Loligo media (_Owen_).\n'
                       '\n'
                       '6. The polypus[103] uses its tentacula both as feet',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('is\n'
                       'its ink is ejected.\n'
                       '\n'
                       '[103] Sepia octopodia.\n'
                       '\n'
                       '7. It swims sideways upon the part called the head,',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ls into the sand, it can no longer hold by it.\n'
                       '\n'
                       '8. The polypus and the above-mentioned malacia diff',
                       48,
                       3)),
                     ('section_number',
                      9,
                      (' polypus are as long, and\n'
                       'even larger in size.\n'
                       '\n'
                       '9. The class of the teuthos is rare, and differs in',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('s a small cartilage,\n'
                       'containing a small brain.\n'
                       '\n'
                       '10. In the mouth is a small piece of flesh, for thes',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('th. The intestine is thicker than the stomach.\n'
                       '\n'
                       '11. The malacia have no viscus, except that which is',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ("d's Cyclopedia of Anatomy, Art. Cephalopoda._)\n"
                       '\n'
                       '12. There are some appearances of hair[105] in their',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('s they grow old.\n'
                       '\n'
                       '[105] Probably the branchia.\n'
                       '\n'
                       '13. The females also differ from the males, for the ',
                       48,
                       4)),
                     ('section_number',
                      14,
                      (' a vessel larger than the head of the\n'
                       'polypus.\n'
                       '\n'
                       '14. The sepia has two capsules, and many eggs are in',
                       48,
                       4)),
                     ('section_number',
                      15,
                      (', and the extremity of the body is\n'
                       'more acute.\n'
                       '\n'
                       '15. There are many kinds of polypus; one, which is t',
                       48,
                       4)),
                     ('section_number',
                      16,
                      ('_)\n'
                       '\n'
                       '[107] Eledone cirrosa.--_Leach._ (_Owen._)\n'
                       '\n'
                       '16. There are two other kinds which dwell in shells,',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('10] Nautilus Pompilius (_Owen._)\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. Of the malocostraca, there is one genus, of cara',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('4] Crabs.\n'
                       '\n'
                       '[115] Shrimp.\n'
                       '\n'
                       '[116] Perhaps Prawn.\n'
                       '\n'
                       '2. The family of carcini is more various, and not s',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('a squinado.\n'
                       '\n'
                       '[118] Cancer paguras, Great crab.\n'
                       '\n'
                       '3. All these creatures, as I observed before, have ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('; those on the upper part are like the carabi.\n'
                       '\n'
                       '4. The crangon is different, for it has, first of a',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' is elongated, that of the carcini is rounded.\n'
                       '\n'
                       '5. The male carabus is different from the female, f',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('heir eyes, and two, smaller and smooth, below.\n'
                       '\n'
                       '6. The eyes of all these animals are hard, and capa',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('\n'
                       'the upper part three, but not close together.\n'
                       '\n'
                       '7. In both claws the upper part is moved and presse',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('he feet near the mouth have smooth appendages.\n'
                       '\n'
                       '8. It has two teeth like the carabus, above these t',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('ivided at\n'
                       'the extremity, and four not divided.\n'
                       '\n'
                       '9. The part called the neck is externally divided i',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('rger claws,\n'
                       'they are never both of them equal.\n'
                       '\n'
                       '10. All these animals take in sea-water through thei',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('y deposit\n'
                       'their ova is external in these also.\n'
                       '\n'
                       '11. All the females also, besides the intestines, ha',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('osite and one below.\n'
                       '\n'
                       '[119] Perhaps the liver.\n'
                       '\n'
                       '12. And from the side of the stomach there is a simp',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('nd in both sexes it is appended to the breast.\n'
                       '\n'
                       '13. The ova and spirals occupy the same position in ',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('ir internal and external parts.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. It happens that all the internal parts of sangui',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ded, and so is their head, and any other part.\n'
                       '\n'
                       '2. In some the eyes are placed immediately below th',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' appendages, which the carabus also possesses.\n'
                       '\n'
                       '3. They receive water through their mouth, opening ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('malacostraca are of this nature.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. The testacea, as cochleæ,[120] and cochli,[121] ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('a conical shell.\n'
                       '\n'
                       '[124] Purpura.\n'
                       '\n'
                       '[125] Whelk.\n'
                       '\n'
                       '2. Of the rest some are bivalves, others univalves.',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('127]\n'
                       '\n'
                       '[126] Patella, limpet.\n'
                       '\n'
                       '[127] Ascidians.\n'
                       '\n'
                       '3. And there is a great difference amongst the shel',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ostrea.\n'
                       '\n'
                       '[128] Chama, L.\n'
                       '\n'
                       '[129] Ostrea edulis.\n'
                       '\n'
                       '4. Some of them are capable of motion, as the pecte',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('hard shells to have them smooth in the\n'
                       'inside.\n'
                       '\n'
                       '5. Both in univalves and bivalves the fleshy part i',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' direction\n'
                       'of the helix, but the contrary way.\n'
                       '\n'
                       '6. The external parts of these creatures are thus d',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('rdness and softness, and such like affections.\n'
                       '\n'
                       '7. For all have on the outside of the shell, in the',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ail, which has small, sharp, and\n'
                       'smooth teeth.\n'
                       '\n'
                       '8. They have also a proboscis, like that of the fly',
                       48,
                       3)),
                     ('section_number',
                      9,
                      (' also exist in the sepia, but are much harder.\n'
                       '\n'
                       '9. From the stomach a long, simple intestine reache',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('called liver (_Strack_). Papaver (_Scaliger_).\n'
                       '\n'
                       '10. In the larger cochli a long white passage, conta',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('hose in the tortoise, but they are\n'
                       'less black.\n'
                       '\n'
                       '11. Both these and white bodies occur in the marine ',
                       48,
                       4)),
                     ('section_number',
                      12,
                      (' of the shell, in\n'
                       'the bivalves near the hinge.\n'
                       '\n'
                       '12. They all have hair-like appendages placed in a c',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('d these have one valve\n'
                       'flat like an operculum.\n'
                       '\n'
                       '13. The anus is placed in the side in some of these ',
                       48,
                       4)),
                     ('section_number',
                      14,
                      ('of all these parts may be seen in dissections.\n'
                       '\n'
                       '14. The creature called carcinium[131] resembles bot',
                       48,
                       4)),
                     ('section_number',
                      15,
                      ('head and thorax is larger.\n'
                       '\n'
                       '[131] Hermit crab.\n'
                       '\n'
                       '15. It has two thin red horns, and two large eyes be',
                       48,
                       4)),
                     ('section_number',
                      16,
                      (' is soft, and when laid open is\n'
                       'yellow within.\n'
                       '\n'
                       '16. From the mouth is a passage as far as the stomac',
                       48,
                       4)),
                     ('section_number',
                      17,
                      ('longer than those in the shells of the\n'
                       'nerita.\n'
                       '\n'
                       '17. The kind which inhabits the nerita is different,',
                       48,
                       4)),
                     ('section_number',
                      18,
                      (' united in the middle.\n'
                       '\n'
                       '[132] Cancer Diogenes.\n'
                       '\n'
                       '18. In fine weather they seek their food at liberty,',
                       48,
                       4)),
                     ('section_number',
                      19,
                      ('or is fleshy, and in this the mouth is placed.\n'
                       '\n'
                       '19. The nature of the hæmorrhois, the purpura, and a',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('be seen by examining dissections.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. The echini contain no flesh, but this part is pe',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('and eatable, both in the greater and the less.\n'
                       '\n'
                       '2. And there are two other kinds, the spatangus and',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' it\n'
                       'for stranguary.\n'
                       '\n'
                       '[133] Echinus esculentus.\n'
                       '\n'
                       '3. Around Torona there are white marine echini, whi',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ave always something adhering to their spines.\n'
                       '\n'
                       '4. They all contain ova, but in some they are very ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('the anus at or on the\n'
                       'upper part of the shell.\n'
                       '\n'
                       '5. The echinus has five hollow internal teeth, in t',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('r in all,\n'
                       'they are five in number, and uneven.\n'
                       '\n'
                       '6. The black substance is joined above to the origi',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('aning upon\n'
                       'them and moving them.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The creatures called tethya[134] have a most dis',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('stance called mecon.\n'
                       '\n'
                       '[134] Ascidian mollusks.\n'
                       '\n'
                       '2. When laid open, there is first of all a sinewy m',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('the anus, the one is thick, the other thinner.\n'
                       '\n'
                       '3. Internally there is a cavity at each end, and a ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('of the tethyon is partly ochreous,\n'
                       'partly red.\n'
                       '\n'
                       '4. The class acalephe[135] is peculiar; it adheres ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('alls in its way it devours it.\n'
                       '\n'
                       '[135] Actiniæ.\n'
                       '\n'
                       '5. One species is free, and feeds upon anything it ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ir external and internal parts.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. Insects must now be treated of in the same manne',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('\n'
                       '[136] Wild bee.\n'
                       '\n'
                       '[137] Chafer.\n'
                       '\n'
                       '[138] Beetle.\n'
                       '\n'
                       '2. All insects survive being divided, except those ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('se of tasting and drawing food into\n'
                       'the mouth.\n'
                       '\n'
                       '3. In some of them this organ is soft; in others ve',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('weapon by all those that have\n'
                       'no caudal sting.\n'
                       '\n'
                       '4. Those with this weapon have no small external te',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('139] Phalangium Cancroides. _Linn. Schneider._\n'
                       '\n'
                       '5. Some have a horn before their eyes, as the psych',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('e lower, like other animals.\n'
                       '\n'
                       '[140] Butterfly.\n'
                       '\n'
                       '6. The flesh of their bodies is neither testaceous ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('n. This is the\n'
                       'nature of their external parts.\n'
                       '\n'
                       '7. Internally, immediately after the mouth, there i',
                       48,
                       3)),
                     ('section_number',
                      8,
                      (', which the tettigonia has not.\n'
                       '\n'
                       '[141] Locust.\n'
                       '\n'
                       '8. There are many other creatures in the sea which ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('all.\n'
                       '\n'
                       '[142] Perhaps Pennatula.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. We must now treat of the Senses: for they are no',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('eloped in any particular kind, as in\n'
                       'the mole.\n'
                       '\n'
                       '2. For this creature has no sight, it has no appare',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('he eye, and ending\n'
                       'upon the upper sharp teeth.\n'
                       '\n'
                       '3. All other animals are endued with the perception',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('the same way the tongue is\n'
                       'the organ of taste.\n'
                       '\n'
                       '4. In aquatic animals and those called fish, the to',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('lighted in the taste and eating of such baits.\n'
                       '\n'
                       '5. They have no evident organ of hearing and smelli',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('\n'
                       'to be easily captured in their hiding-places.\n'
                       '\n'
                       '6. For if the external noise is not loud, yet to al',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('n dolphins have no\n'
                       'external organs of hearing.\n'
                       '\n'
                       '7. And again in fishing, the fishermen are careful ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('reatest silence until they have enclosed them.\n'
                       '\n'
                       '8. Sometimes, when they wish to drive them together',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('with fear when they hear the noise and\n'
                       'tumult.\n'
                       '\n'
                       '9. And when the fishers observe large shoals at a d',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ("io L., miller's thumb. Salmo Fario (_Strack_).\n"
                       '\n'
                       '10. There are persons who say that fish have more ac',
                       48,
                       4)),
                     ('section_number',
                      11,
                      (' Perca Labrax.\n'
                       '\n'
                       '[147] Scomber.\n'
                       '\n'
                       '[148] Unknown.\n'
                       '\n'
                       '11. Their nature of smelling is the same, for the gr',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('ith salted scents, to which they\n'
                       'readily come.\n'
                       '\n'
                       '12. The eel also is enticed out in this way, for the',
                       48,
                       4)),
                     ('section_number',
                      13,
                      (' their hooks for nothing but\n'
                       'its strong smell.\n'
                       '\n'
                       '13. And the fish called rhyades,[149] when the washi',
                       48,
                       4)),
                     ('section_number',
                      14,
                      ('reat distance.\n'
                       '\n'
                       '[149] A fish living in shoals.\n'
                       '\n'
                       '14. This is especially observable in what was said o',
                       48,
                       4)),
                     ('section_number',
                      15,
                      (' malacia, malacostraca, testacea, and\n'
                       'insects.\n'
                       '\n'
                       '15. Of these the malacia, the malacostraca, and inse',
                       48,
                       4)),
                     ('section_number',
                      16,
                      ('nt styrax.\n'
                       '\n'
                       '[150] Perhaps some species of ant.\n'
                       '\n'
                       '16. The sepia, also, the polypus, and the carabus ar',
                       48,
                       4)),
                     ('section_number',
                      17,
                      (' the gnat not what is sweet,\n'
                       'but what is acid.\n'
                       '\n'
                       '17. As I before observed, the sense of touch belongs',
                       48,
                       4)),
                     ('section_number',
                      18,
                      (' they\n'
                       'select by smell, they all love to taste.\n'
                       '\n'
                       '18. And all animals with mouths receive pain or plea',
                       48,
                       4)),
                     ('section_number',
                      19,
                      ('open and shut\n'
                       'themselves as if they could see.\n'
                       '\n'
                       '19. Those who seek for neritæ do not approach them w',
                       48,
                       4)),
                     ('section_number',
                      1,
                      (' organs of sense in\n'
                       'all animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. The following is the nature of the voice of anim',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('not a\n'
                       'tongue, nor if their tongue is confined.\n'
                       '\n'
                       '2. The power of uttering a sound is connected with ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('und or natural\n'
                       'voice, nor do the malacostraca.\n'
                       '\n'
                       '3. Fish also are mute, for they have neither lungs,',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('tus.\n'
                       '\n'
                       '[153] Zeus faber.\n'
                       '\n'
                       '[154] Trigla hirundo.\n'
                       '\n'
                       '4. Some of the selachea also appear to whistle, but',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('\n'
                       'make an articulate sound.\n'
                       '\n'
                       '[155] Flying fish.\n'
                       '\n'
                       '5. The oviparous quadrupeds, with a tongue and lung',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('water when they invite the females to coition.\n'
                       '\n'
                       '6. All animals utter a voice to invite the society ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('d make more use of it, than the larger\n'
                       'tribes.\n'
                       '\n'
                       '7. All birds become more noisy at the season of coi',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ot all that have a voice have also a\n'
                       'language.\n'
                       '\n'
                       '8. All that are born dumb, and all children, utter ',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('oices and language differ in\n'
                       'different places.\n'
                       '\n'
                       '9. The voice is most conspicuous in its acuteness o',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ke the hoarse sound of a trumpet.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. Concerning the sleep and wakefulness of animals.',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' dream, but it is quite plain that\n'
                       'they sleep.\n'
                       '\n'
                       '2. And so it is in aquatic animals, as fish, the ma',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' of these creatures fall upon and\n'
                       'devour them.\n'
                       '\n'
                       '3. They are found in such numbers at the bottom of ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('they start as if they were waked out of sleep.\n'
                       '\n'
                       '4. They are also taken by torchlight while asleep; ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('one of\n'
                       'them can be captured with such a spear.\n'
                       '\n'
                       '5. The selache sleep so soundly that they may be ta',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('t when the light of a\n'
                       'lamp is set before them.\n'
                       '\n'
                       '6. Man sleeps the most of all animals. Infants and ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ensation, sleep and\n'
                       'wakefulness.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. In some animals the sexes are distinct, in other',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('her an animal, an egg, or a worm from coition.\n'
                       '\n'
                       '2. In other kinds the sexes are either single or no',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('or female, nor is anything\n'
                       'produced from them.\n'
                       '\n'
                       '3. But those persons who say that some eels appear ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('d, is a generic,\n'
                       'and not a sexual distinction.\n'
                       '\n'
                       '4. There are some fish called epitragiæ, and among ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('us.\n'
                       '\n'
                       '[157] Perca marina, or Sparus erithrinus.\n'
                       '\n'
                       '5. In sanguineous animals with feet that are not ov',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('\n'
                       '[158] Aranca tarantula.\n'
                       '\n'
                       '[159] Lacerta Gekko.\n'
                       '\n'
                       '6. It is evident that female fishes have longer liv',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('more graceful, in\n'
                       'all that have these members.\n'
                       '\n'
                       '7. All females, also, have a smaller and more acute',
                       48,
                       3))]),
                   ('ha-5',
                    ('BOOK THE FIFTH.\n\n\nCHAPTER I.\n\n1. We have hitherto ', 0, 0),
                    [('heading', ('book', 'BOOK THE FIFTH.'), ('BOOK THE FIFTH.', 0, 15)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('heading', ('chapter', 'XIII'), ('CHAPTER XIII.', 0, 13)),
                     ('heading', ('chapter', 'XIV'), ('CHAPTER XIV.', 0, 12)),
                     ('heading', ('chapter', 'XV'), ('CHAPTER XV.', 0, 11)),
                     ('heading', ('chapter', 'XVI'), ('CHAPTER XVI.', 0, 12)),
                     ('heading', ('chapter', 'XVII'), ('CHAPTER XVII.', 0, 13)),
                     ('heading', ('chapter', 'XVIII'), ('CHAPTER XVIII.', 0, 14)),
                     ('heading', ('chapter', 'XIX'), ('CHAPTER XIX.', 0, 12)),
                     ('heading', ('chapter', 'XX'), ('CHAPTER XX.', 0, 11)),
                     ('heading', ('chapter', 'XXI'), ('CHAPTER XXI.', 0, 12)),
                     ('heading', ('chapter', 'XXII'), ('CHAPTER XXII.', 0, 13)),
                     ('heading', ('chapter', 'XXIII'), ('CHAPTER XXIII.', 0, 14)),
                     ('heading', ('chapter', 'XXIV'), ('CHAPTER XXIV.', 0, 13)),
                     ('heading', ('chapter', 'XXV'), ('CHAPTER XXV.', 0, 12)),
                     ('heading', ('chapter', 'XXVI'), ('CHAPTER XXVI.', 0, 13)),
                     ('heading', ('chapter', 'XXVII'), ('CHAPTER XXVII.', 0, 14)),
                     ('heading', ('chapter', 'XXVIII'), ('CHAPTER XXVIII.', 0, 15)),
                     ('footnote', 160, ('[160] A beetle living at the roots of trees, Carabus.', 0, 53)),
                     ('footnote', 161, ('[161] Clupea Sprottus.', 0, 22)),
                     ('footnote', 162, ('[162] Coryphœna hippurus.', 0, 25)),
                     ('footnote',
                      163,
                      ('[163] This probably means "to such a size as might be expected from the\n'
                       'early age of the parent."',
                       0,
                       97)),
                     ('footnote', 164, ('[164] Evidently a corrupt reading.', 0, 34)),
                     ('footnote', 165, ('[165] Star-fish.', 0, 16)),
                     ('footnote', 166, ('[166] Actinia.', 0, 14)),
                     ('footnote', 167, ('[167] Perhaps, Cancer spinosissimus.', 0, 36)),
                     ('footnote',
                      168,
                      ('[168] Cantharus tinctorius, a plant of the thistle kind. L. and S.', 0, 66)),
                     ('footnote', 169, ('[169] The larva of some species.', 0, 32)),
                     ('footnote', 170, ('[170] Some species of larva.', 0, 28)),
                     ('footnote', 171, ('[171] Geometra.', 0, 15)),
                     ('footnote', 172, ('[172] Ticks. Acarus ricinus.', 0, 28)),
                     ('footnote', 173, ('[173] Vetches, leguminous plants.', 0, 33)),
                     ('footnote', 174, ('[174] Chrysomela oleracea.', 0, 26)),
                     ('footnote', 175, ('[175] Perhaps the dog rose, or sweet briar.', 0, 43)),
                     ('footnote', 176, ('[176] Honeysuckle.', 0, 18)),
                     ('footnote', 177, ('[177] Reed.', 0, 11)),
                     ('footnote', 178, ('[178] Hornet, Apis terrestris.', 0, 30)),
                     ('footnote', 179, ('[179] Apis cementaria.', 0, 22)),
                     ('footnote', 180, ('[180] Cinex lectularius.', 0, 24)),
                     ('footnote', 181, ('[181] Perhaps Acarus Scabiei, Itch insect.', 0, 42)),
                     ('footnote', 182, ('[182] Perhaps Oniscus Ceti, or Isora.', 0, 37)),
                     ('footnote', 183, ('[183] Perhaps Lernœa branchialis.', 0, 33)),
                     ('footnote', 184, ('[184] Tinea pellionella, or T. sarcitella.', 0, 42)),
                     ('footnote', 185, ('[185] Dumestes Pellio, and D. lardarius.', 0, 40)),
                     ('footnote', 186, ('[186] Phalangium cancroides.', 0, 28)),
                     ('footnote',
                      187,
                      ('[187] Tinea graminella, Tinea lichenella, Tinea Xylophorus, or perhaps\n'
                       'larva of Phryganea.',
                       0,
                       90)),
                     ('footnote', 188, ('[188] Cynips Psenes.', 0, 20)),
                     ('footnote_marker',
                      160,
                      ('pt the same method, the fly, cantharis, spondyla[160],\n'
                       'phalangium, or any other insect that copulates',
                       48,
                       5)),
                     ('footnote_marker',
                      161,
                      ('econd fry of these are much weaker. The trichias[161] and rock fish\n'
                       'breed twice, the trigla is the on',
                       48,
                       5)),
                     ('footnote_marker',
                      162,
                      ('rease in size, as\n'
                       'do those also of the hippurus,[162] for these, from being very small,\n'
                       'rapidly incre',
                       48,
                       5)),
                     ('footnote_marker',
                      163,
                      ('h, which grew to\n'
                       'the ordinary size, and no more.[163]\n'
                       '\n'
                       '[163] This probably means "to such a size as m',
                       48,
                       5)),
                     ('footnote_marker',
                      164,
                      ('\n'
                       'pigment; the nature of the rest resembles alum.[164] The pigment is the\n'
                       'worst at the period of depos',
                       48,
                       5)),
                     ('footnote_marker',
                      165,
                      ('aration from their home. The nature of the aster[165] is\n'
                       'so hot, that if it is captured immediately a',
                       48,
                       5)),
                     ('footnote_marker',
                      166,
                      ('s that of creatures without\n'
                       'shells, as the cnidæ[166] and sponges, which inhabit the holes in\n'
                       'rocks. ',
                       48,
                       5)),
                     ('footnote_marker',
                      167,
                      ('d sometimes for the cold.\n'
                       '\n'
                       '6. Those called arcti[167] breed nearly at the same time as the carabi,\n'
                       'wh',
                       48,
                       5)),
                     ('footnote_marker',
                      168,
                      ('e a hard substance, like the seed\n'
                       'of the cnecus,[168] which is fluid within. From the worm an animal ',
                       48,
                       5)),
                     ('footnote_marker',
                      169,
                      ('piders from phalangia and spiders, and attelabi,[169] locusts, and\n'
                       'grasshoppers. Others do not origin',
                       48,
                       5)),
                     ('footnote_marker',
                      170,
                      ('ace where the\n'
                       'cell is fastened on.\n'
                       '\n'
                       '6. The penia[170] and hypera[171] also are produced from a kind o',
                       48,
                       5)),
                     ('footnote_marker',
                      171,
                      ('ll is fastened on.\n'
                       '\n'
                       '6. The penia[170] and hypera[171] also are produced from a kind of\n'
                       'campe (caterpi',
                       48,
                       5)),
                     ('footnote_marker',
                      172,
                      (' moisture at that time of the year. The crotones[172] originate in\n'
                       'the agrostis, the melolonthæ from ',
                       48,
                       5)),
                     ('footnote_marker',
                      173,
                      ('ri; and\n'
                       'from the worms which inhabit the osprea,[173] winged creatures, like\n'
                       'those already mentioned,',
                       48,
                       5)),
                     ('footnote_marker',
                      174,
                      ('nd. The myops is produced in wood.\n'
                       'The orsodacnæ[174] from the metamorphosis of worms, which originat',
                       48,
                       5)),
                     ('footnote_marker',
                      175,
                      ('e are worms on all\n'
                       'these, and on the cynacantha.[175] They assemble round strong smelling\n'
                       'things beca',
                       48,
                       5)),
                     ('footnote_marker',
                      176,
                      ('\n'
                       'collect them from the flowers of the calyntrus,[176] and others from\n'
                       'the flower of the calamus.[177]',
                       48,
                       5)),
                     ('footnote_marker',
                      177,
                      ('[176] and others from\n'
                       'the flower of the calamus.[177] Others again, say that they are found\n'
                       'in the fl',
                       48,
                       5)),
                     ('footnote_marker',
                      178,
                      ('very kind of bee.\n'
                       '\n'
                       '\n'
                       'CHAPTER XX.\n'
                       '\n'
                       '1. The anthrenæ[178] and wasps form cells for their progeny when the',
                       48,
                       5)),
                     ('footnote_marker',
                      179,
                      ('he cell.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXI.\n'
                       '\n'
                       '1. Some of the bombycia[179] form an angular cell of mud, which\n'
                       'they attach ',
                       48,
                       5)),
                     ('footnote_marker',
                      180,
                      ('ected together where there is any dry dung.\n'
                       'Bugs[180] proceed from the moisture which collects on the',
                       48,
                       5)),
                     ('footnote_marker',
                      181,
                      ('ntain matter: and\n'
                       'if these are pricked, the lice[181] escape from them. Some persons have\n'
                       'been afflic',
                       48,
                       5)),
                     ('footnote_marker',
                      182,
                      ('ich they bathe.\n'
                       '\n'
                       '3. In the sea is a kind of lice[182] growing on fish; but these do\n'
                       'not originate in ',
                       48,
                       5)),
                     ('footnote_marker',
                      183,
                      ('legs,\n'
                       'are exsanguineous, and insects. The œstrus[183] of the thynnus occurs\n'
                       'near the fins: in shape i',
                       48,
                       5)),
                     ('footnote_marker',
                      184,
                      (' I observed before, some of\n'
                       'which occur in wool,[184] and in woollen goods; as the moths, which\n'
                       'are p',
                       48,
                       5)),
                     ('footnote_marker',
                      185,
                      ('white and small. Others also\n'
                       'are found in books,[185] some of which are like those which occur in\n'
                       'gar',
                       48,
                       5)),
                     ('footnote_marker',
                      186,
                      ('ch occur in\n'
                       'garments: others are like scorpions;[186] they have no tails, and are\n'
                       'very small. And on ',
                       48,
                       5)),
                     ('footnote_marker',
                      187,
                      ('e is a little worm which is called xylophthorus,[187] which\n'
                       'is no less extraordinary than these anima',
                       48,
                       5)),
                     ('footnote_marker',
                      188,
                      ('on the fig-trees contain a creature called\n'
                       'psen;[188] this is at first a little worm, and afterwards ',
                       48,
                       5)),
                     ('section_number',
                      1,
                      ('BOOK THE FIFTH.\n\n\nCHAPTER I.\n\n1. We have hitherto treated of the external and int',
                       30,
                       3)),
                     ('section_number',
                      2,
                      ('ed of last,\n'
                       'because he is much more intricate.\n'
                       '\n'
                       '2. We shall begin with the testacea, and after thes',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('s, as it was observed when\n'
                       'treating of plants.\n'
                       '\n'
                       '3. So also some animals are produced from animals o',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' is continued as in the\n'
                       'hypenemia among birds.\n'
                       '\n'
                       '4. All these among birds are barren, (for nature is',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' same things take place in the class of birds.\n'
                       '\n'
                       '5. Whatever are produced spontaneously in living cr',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hat which is common to them all.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. Those animals in which there is a distinction of',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('female; and birds perform it in this way only.\n'
                       '\n'
                       '2. There are, however, some variations even among b',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('gs, the abdomens of both sexes are in contact.\n'
                       '\n'
                       '3. Among the large animals, the roe-deer seldom adm',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('male, and make a noise during the intercourse.\n'
                       '\n'
                       '4. Camels copulate as the female is lying down, and',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('. The males have a large penis.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. Oviparous quadrupeds with feet copulate in the s',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' as the trygon and frog, and all such animals.\n'
                       '\n'
                       '2. But the apodous long animals, as serpents and mu',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('gether in the same kind of fold.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. All fish, except the flat selache, perform the a',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('e united to the back of\n'
                       'the female, like dogs.\n'
                       '\n'
                       '2. In all those that resemble the selache, the fema',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('or neither a very\n'
                       'long, nor a very short time.\n'
                       '\n'
                       '3. The males of some of the fish which resemble the',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('pon\n'
                       'the pudendum and receptacle of the female.\n'
                       '\n'
                       '4. In viviparous animals with feet, the external pa',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ut one passage; but the tortoise is\n'
                       'oviparous.\n'
                       '\n'
                       '5. The sexual intercourse of the oviparous fish is ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('the fish are born from\n'
                       'those ova which remain.\n'
                       '\n'
                       '6. In Phœnicia they use each sex for capturing the ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ("it a fluid, and smell to each other's pudenda.\n"
                       '\n'
                       '7. And if the wind blows from the cock partridge to',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ke place in the manner described.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. All the malacia, as the polypus, sepia, and teut',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('s\n'
                       'all inserted into the nostril of the female.\n'
                       '\n'
                       '2. The sepia and loligo swim about coiled together ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' persons say\n'
                       'that they copulate.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The malacostraca, as the carabi, astaci, carides',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('d, and sometimes when the figs begin\n'
                       'to ripen.\n'
                       '\n'
                       '2. The astaci and the carides perform the act in th',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hed with an intromittent organ.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. Insects approach each other from behind, and the',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('mmon observation, as in the fly and cantharis.\n'
                       '\n'
                       '2. All adopt the same method, the fly, cantharis, s',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('t the roots of trees, Carabus.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. All animals have their proper season and age for',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('sider the best for the nurture of their\n'
                       'young.\n'
                       '\n'
                       '2. Among mankind the male is more disposed for sexu',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (', the sacred nurse of the variegated halcyon."\n'
                       '\n'
                       '3. These fine days take place wherever it happens t',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' Sicilian Sea. The halcyon produces five eggs.\n'
                       '\n'
                       '4. The æthuia and the larus hatch their young among',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('sichorus also speaks of it in the same\n'
                       'manner.\n'
                       '\n'
                       '5. The nightingale produces her young at the beginn',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('le they are nursing their young.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. Fish also generally breed once a year, as the ch',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('mes at certain places.\n'
                       '\n'
                       '[161] Clupea Sprottus.\n'
                       '\n'
                       '2. The scorpius breeds twice, and so does the sargu',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('omen, called aphareus, which the male has not.\n'
                       '\n'
                       '3. Among the selachea, the rhine alone breeds twice',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' from\n'
                       'all the ova not being perfected at once.\n'
                       '\n'
                       '4. Some fish produce ova at all seasons of the year',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('nd are often taken.\n'
                       '\n'
                       '[162] Coryphœna hippurus.\n'
                       '\n'
                       '5. The growth of all fish is rapid, and not the lea',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('d scorpides, and\n'
                       'many other kinds, in the sea.\n'
                       '\n'
                       '6. Most fish breed in March, April, and May; a few ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('n coition, but are produced from mud and\n'
                       'sand.\n'
                       '\n'
                       '7. The greater number of them contain ova in the sp',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' offspring in this place or that.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. The malacia breed in the spring, and first of al',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ition, and is not sought after at this season.\n'
                       '\n'
                       '2. The purpuræ produce their ova in the spring, the',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('\n'
                       'contain ova at the same season.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. The undomesticated birds, as it was observed, ge',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('the year round, except at the winter solstice.\n'
                       '\n'
                       '2. There are many kinds of pigeons, for the peleias',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('eather in\n'
                       'summer are the worst.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. Animals also differ in the age at which sexual i',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('inous, or from an injury\n'
                       'done to their nature.\n'
                       '\n'
                       '2. In men this period of life is shown by the chang',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('f the semen, and of the power of\n'
                       'reproduction.\n'
                       '\n'
                       '3. In almost all animals the voice of the female an',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (', both of the male and female, becomes weaker.\n'
                       '\n'
                       '4. For the most part, then, as we observed, the voi',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (', for it becomes more like that of the female.\n'
                       '\n'
                       '5. The following are the ages at which animals acqu',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ths old, and continue good to three years old.\n'
                       '\n'
                       '6. The bitch reaches puberty within a year after bi',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('rse has been known to live seventy-five\n'
                       'years.\n'
                       '\n'
                       '7. The ass reaches puberty in both sexes at the age',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('be expected from the\n'
                       'early age of the parent."\n'
                       '\n'
                       '8. These are the periods of puberty in these animal',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('in both sexes during the whole period of life.\n'
                       '\n'
                       '9. Fat goats are rarely productive, wherefore they ',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('d, produce a smaller\n'
                       'offspring than the older.\n'
                       '\n'
                       '10. A wild boar will beget till he is three years ol',
                       48,
                       4)),
                     ('section_number',
                      11,
                      (' no longer produces young,\n'
                       'but becomes fierce.\n'
                       '\n'
                       '11. If well-fed, she will be more ready for sexual i',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('she is not pregnant, she becomes\n'
                       'heated again.\n'
                       '\n'
                       '12. Bitches do not copulate during the whole of thei',
                       48,
                       4)),
                     ('section_number',
                      13,
                      ('he power of\n'
                       'reproduction, as in other animals.\n'
                       '\n'
                       '13. The camel is retroningent, and performs the act ',
                       48,
                       4)),
                     ('section_number',
                      14,
                      (' again at the end of a year\n'
                       'after parturition.\n'
                       '\n'
                       '14. The elephant arrives at puberty, the earliest at',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('s which perform this\n'
                       'function.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIII.\n'
                       '\n'
                       '1. We must now treat of the mode of reproduction, b',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' for these last also produce similar\n'
                       'capsules.\n'
                       '\n'
                       '2. The testacea which produce these capsules are ge',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('make them hang\n'
                       'together like bunches of fruit.\n'
                       '\n'
                       '3. There are many kinds of purpuræ, some of which a',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('se of the south it is red, generally speaking.\n'
                       '\n'
                       '4. They are taken in the spring, about the time tha',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' capsules.\n'
                       '\n'
                       '[164] Evidently a corrupt reading.\n'
                       '\n'
                       '5. The small ones are pounded up, shells and all, f',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ted, and there is time to procure the\n'
                       'pigment.\n'
                       '\n'
                       '6. The ancients did not let down or fasten any bask',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('that of the purpura, and so are\n'
                       'their seasons.\n'
                       '\n'
                       '7. They both have opercula, and so have all turbina',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('en in the divisions on the helix of its shell.\n'
                       '\n'
                       '8. The mya also deposits nidamental capsules; those',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('and pectens, for they are matured in one year.\n'
                       '\n'
                       '9. Very small white cancri are produced in some of ',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('have the power of locomotion, others have not.\n'
                       '\n'
                       '10. Among those that are not locomotive, the pinnæ a',
                       48,
                       4)),
                     ('section_number',
                      11,
                      (' the neighbourhood of Caria.\n'
                       '\n'
                       '[165] Star-fish.\n'
                       '\n'
                       '11. The carcinium also originates in earth and mud, ',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('t migrates into a larger shell.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIV.\n'
                       '\n'
                       '1. The nature of the testacea is the same as that o',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('n them when they\n'
                       'have entered.\n'
                       '\n'
                       '[166] Actinia.\n'
                       '\n'
                       '2. There are three kinds of sponges; one of them is',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('food from the spot to which they are\n'
                       'attached.\n'
                       '\n'
                       '3. The compact species are weaker than those which ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('nd is completed from the\n'
                       'portion that is left.\n'
                       '\n'
                       '4. The thin sponges are the largest, and they are m',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('on this side,\n'
                       'differ in softness and hardness.\n'
                       '\n'
                       '5. Neither should the heat be very great, for the s',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' are the organs by which they take their\n'
                       'food.\n'
                       '\n'
                       '6. There is also another species called aplysia, be',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('duction in sponges and\n'
                       'testacea.\n'
                       '\n'
                       '\n'
                       'CHAPTER XV.\n'
                       '\n'
                       '1. Among the malacostraca the carabi are impregnate',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('and oviparous fish, for their ova always grow.\n'
                       '\n'
                       '2. The ova of the carabi are sandy, and divided int',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('o the perforation, and the last are the least.\n'
                       '\n'
                       '3. The smallest ova are as large as millet; the ova',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('r\n'
                       'them; this, however, covers them like a lid.\n'
                       '\n'
                       '4. The female, in depositing her ova, appears to co',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('rcturus, and after\n'
                       'Arcturus they are cast off.\n'
                       '\n'
                       '5. The cyphæ among the carides contain their ova ab',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('he sake of warmth, and sometimes for the cold.\n'
                       '\n'
                       '6. Those called arcti[167] breed nearly at the same',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' Perhaps, Cancer spinosissimus.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVI.\n'
                       '\n'
                       '1. The malacia produce a white ovum after sexual in',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('d of the polypus in which they were contained.\n'
                       '\n'
                       '2. About fifty days afterwards the young polypi bur',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('hey were touched,\n'
                       'when they were seen to move.\n'
                       '\n'
                       '3. The sepia also deposits eggs, which resemble lar',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ut by the rupture of\n'
                       'the membrane of the ovum.\n'
                       '\n'
                       '4. The ovum which the female first produces is like',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('isappears, like the yolk of the eggs of\n'
                       'birds.\n'
                       '\n'
                       '5. The eyes are at first very large in these as in ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('colour, and turn from white to red from alarm.\n'
                       '\n'
                       '6. The crustaceans incubate upon their ova, which a',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('ir long and\n'
                       'united ova like branches of fruit.\n'
                       '\n'
                       '7. The ova are deposited and produced by repeated e',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' female, as I observed before.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVII.\n'
                       '\n'
                       '1. It has already been observed that the male insec',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('torius, a plant of the thistle kind. L. and S.\n'
                       '\n'
                       '2. Some of them are produced from similar animals, ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('\n'
                       'helminthes.\n'
                       '\n'
                       '[169] The larva of some species.\n'
                       '\n'
                       '3. There are three kinds of these, the flat worms, ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('icians as a proof of the presence of the worm.\n'
                       '\n'
                       '4. Butterflies are produced from caterpillars; and ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('d animal\n'
                       'escapes, which is called a butterfly.\n'
                       '\n'
                       '5. At first, while in the caterpillar state, they t',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('through a place where the\n'
                       'cell is fastened on.\n'
                       '\n'
                       '6. The penia[170] and hypera[171] also are produced',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('\n'
                       '[170] Some species of larva.\n'
                       '\n'
                       '[171] Geometra.\n'
                       '\n'
                       '7. From the worms in dry wood the insects called ca',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('rn into the winged creatures called\n'
                       'bostrychi.\n'
                       '\n'
                       '8. The empides originate in ascarides, and the asca',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('e wind enables it to move, then it flies away.\n'
                       '\n'
                       '9. The commencement of life in all other worms, and',
                       48,
                       3)),
                     ('section_number',
                      10,
                      (' oxen and asses.\n'
                       '\n'
                       '[172] Ticks. Acarus ricinus.\n'
                       '\n'
                       '10. The canthari which roll up dung, hide themselves',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('trefaction.\n'
                       '\n'
                       '[173] Vetches, leguminous plants.\n'
                       '\n'
                       '11. The origin of these worms is very small; for fir',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('.\n'
                       '\n'
                       '[175] Perhaps the dog rose, or sweet briar.\n'
                       '\n'
                       '12. The conops springs from a worm which originates ',
                       48,
                       4)),
                     ('section_number',
                      13,
                      (' fly, is seen\n'
                       'walking and leaping in the fire.\n'
                       '\n'
                       '13. The worms perish when they are taken out of the ',
                       48,
                       4)),
                     ('section_number',
                      14,
                      ('s extinguished when this animal walks over it.\n'
                       '\n'
                       '14. In the river Hypanis in the Cimmerian Bosphorus,',
                       48,
                       4)),
                     ('section_number', 15, ('15. ', 0, 4)),
                     ('section_number', 16, ('16. ', 0, 4)),
                     ('section_number', 17, ('17. ', 0, 4)),
                     ('section_number',
                      1,
                      ('usion of water in\n'
                       'their eyes.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVIII.\n'
                       '\n'
                       '1. All persons are not agreed as to the generation ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' of the bees.\n'
                       '\n'
                       '[176] Honeysuckle.\n'
                       '\n'
                       '[177] Reed.\n'
                       '\n'
                       '2. There are two kinds of rulers, the best of these',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('at the drones are males, and the bees\n'
                       'females.\n'
                       '\n'
                       '3. The other bees originate in the cells of the com',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ns suppose that they have none.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIX.\n'
                       '\n'
                       '1. There are several kinds of bees, the best are sm',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('n enter, but the drones, being larger, cannot.\n'
                       '\n'
                       '2. There are two kinds of rulers among bees, as I o',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' they perish, for thus they\n'
                       'become distracted.\n'
                       '\n'
                       '3. If the spring is late, and drought and rusts are',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('t which is gathered in the autumn is the best.\n'
                       '\n'
                       '4. Wax is made from flowers. They bring the materia',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ld make more if they\n'
                       'procured it from flowers.\n'
                       '\n'
                       '5. The honey becomes thick by ripening, for at firs',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('et taste of plants with its tongue-like organ.\n'
                       '\n'
                       '6. The honey-comb is pressed when the wild figs beg',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('omb, honey is found in that which is\n'
                       'opposite.\n'
                       '\n'
                       '7. After the grub is covered up, it has wings and f',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('es will eat off the wings of the other drones.\n'
                       '\n'
                       '8. The bee will live for six years, some have lived',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hey formed by every kind of bee.\n'
                       '\n'
                       '\n'
                       'CHAPTER XX.\n'
                       '\n'
                       '1. The anthrenæ[178] and wasps form cells for their',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' others grubs.\n'
                       '\n'
                       '[178] Hornet, Apis terrestris.\n'
                       '\n'
                       '2. The only excrementitious matter is found in the ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('m, but\n'
                       'to the side of the cell.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXI.\n'
                       '\n'
                       '1. Some of the bombycia[179] form an angular cell o',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('low\n'
                       'than that of bees.\n'
                       '\n'
                       '[179] Apis cementaria.\n'
                       '\n'
                       '2. The ants also have sexual intercourse, and produ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' season for their\n'
                       'production is in the spring.\n'
                       '\n'
                       '3. The land-scorpions also bring forth many egg-lik',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('e frequently eleven\n'
                       'in number.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXII.\n'
                       '\n'
                       '1. The arachnia copulate in the manner already desc',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('tain a thick white fluid like that of maggots.\n'
                       '\n'
                       '2. The field-spiders first of all deposit their ova',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ll-grown in about four weeks.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIII.\n'
                       '\n'
                       '1. Locusts copulate in the same manner as all other',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('like a\n'
                       'membrane, and in this they are matured.\n'
                       '\n'
                       '2. The young are so soft as to collapse if they are',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('heir young at the end of summer, and then die.\n'
                       '\n'
                       '3. For as soon as they have deposited their ova, sm',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('produced from\n'
                       'the germs of the preceding year.\n'
                       '\n'
                       '4. The young of the attelabi are produced in the sa',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('and to take\n'
                       'place by accident.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIV.\n'
                       '\n'
                       '1. There are two kinds of grasshoppers: some are sm',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('.\n'
                       'Such of these as are divided, sing a little.\n'
                       '\n'
                       '2. Grasshoppers do not appear where there are no tr',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('individual is\n'
                       'the one which receives the male.\n'
                       '\n'
                       '3. They deposit their ova in fields, piercing the s',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('test before they have ruptured their\n'
                       'covering.\n'
                       '\n'
                       '4. And when the season arrives for their appearance',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ales are sweetest, for they contain white\n'
                       'ova.\n'
                       '\n'
                       '5. If a noise is made as they fly along, they emit ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('it as if it were a moving leaf.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXV.\n'
                       '\n'
                       '1. Those insects which are not carnivorous, but liv',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('s.\n'
                       '\n'
                       '[181] Perhaps Acarus Scabiei, Itch insect.\n'
                       '\n'
                       '2. And in some diseases lice are very common. There',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('hen they\n'
                       'change the water in which they bathe.\n'
                       '\n'
                       '3. In the sea is a kind of lice[182] growing on fis',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('3] Perhaps Lernœa branchialis.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVI.\n'
                       '\n'
                       '1. There are also other minute animals, as I observ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('nd D. lardarius.\n'
                       '\n'
                       '[186] Phalangium cancroides.\n'
                       '\n'
                       '2. There is a little worm which is called xylophtho',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('nea Xylophorus, or perhaps\n'
                       'larva of Phryganea.\n'
                       '\n'
                       '3. The wild figs upon the fig-trees contain a creat',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' other.\n'
                       '\n'
                       '[188] Cynips Psenes.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVII.\n'
                       '\n'
                       '1. The sexual intercourse of sanguineous and ovipar',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('duce a\n'
                       'great many eggs, as many as an hundred.\n'
                       '\n'
                       '2. The saurians and both the land and river crocodi',
                       48,
                       3))]),
                   ('ha-6',
                    ('BOOK THE SIXTH.\n\n\nCHAPTER I.\n\n1. The above describ', 0, 0),
                    [('heading', ('book', 'BOOK THE SIXTH.'), ('BOOK THE SIXTH.', 0, 15)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('heading', ('chapter', 'XIII'), ('CHAPTER XIII.', 0, 13)),
                     ('heading', ('chapter', 'XIV'), ('CHAPTER XIV.', 0, 12)),
                     ('heading', ('chapter', 'XV'), ('CHAPTER XV.', 0, 11)),
                     ('heading', ('chapter', 'XVI'), ('CHAPTER XVI.', 0, 12)),
                     ('heading', ('chapter', 'XVII'), ('CHAPTER XVII.', 0, 13)),
                     ('heading', ('chapter', 'XVIII'), ('CHAPTER XVIII.', 0, 14)),
                     ('heading', ('chapter', 'XIX'), ('CHAPTER XIX.', 0, 12)),
                     ('heading', ('chapter', 'XX'), ('CHAPTER XX.', 0, 11)),
                     ('heading', ('chapter', 'XXI'), ('CHAPTER XXI.', 0, 12)),
                     ('heading', ('chapter', 'XXII'), ('CHAPTER XXII.', 0, 13)),
                     ('heading', ('chapter', 'XXIII'), ('CHAPTER XXIII.', 0, 14)),
                     ('heading', ('chapter', 'XXIV'), ('CHAPTER XXIV.', 0, 13)),
                     ('heading', ('chapter', 'XXV'), ('CHAPTER XXV.', 0, 12)),
                     ('heading', ('chapter', 'XXVI'), ('CHAPTER XXVI.', 0, 13)),
                     ('heading', ('chapter', 'XXVII'), ('CHAPTER XXVII.', 0, 14)),
                     ('heading', ('chapter', 'XXVIII'), ('CHAPTER XXVIII.', 0, 15)),
                     ('heading', ('chapter', 'XXIX'), ('CHAPTER XXIX.', 0, 13)),
                     ('heading', ('chapter', 'XXX'), ('CHAPTER XXX.', 0, 12)),
                     ('footnote', 189, ('[189] Falco tinnunculus.', 0, 24)),
                     ('footnote', 190, ('[190] Tetrao tetrix or Otis tetrix.', 0, 35)),
                     ('footnote', 191, ('[191] Merops apiaster.', 0, 22)),
                     ('footnote', 192, ('[192] Turdus, thrush.', 0, 21)),
                     ('footnote', 193, ('[193] Cuculus canorus.', 0, 22)),
                     ('footnote', 194, ('[194] Numida Meleagris.', 0, 23)),
                     ('footnote', 195, ('[195] Phasianus colchicus.', 0, 26)),
                     ('footnote', 196, ('[196] Œnas tadorna.', 0, 19)),
                     ('footnote', 197, ('[197] Eggs formed without sexual intercourse.', 0, 45)),
                     ('footnote', 198, ('[198] Vultur cinereus, ossifragus, osprey.', 0, 42)),
                     ('footnote', 199, ('[199] Kite.', 0, 11)),
                     ('footnote', 200, ('[200] Hawk.', 0, 11)),
                     ('footnote', 201, ('[201] Sylvia curucca, hedge sparrow.', 0, 36)),
                     ('footnote', 202, ('[202] Dog-fish. Squalus stellaris.', 0, 34)),
                     ('footnote', 203, ('[203] Squalus Acanthias.', 0, 24)),
                     ('footnote', 204, ('[204] Perhaps the Sea-bream, Sparus.', 0, 36)),
                     ('footnote', 205, ('[205] Perhaps Perca marina.', 0, 27)),
                     ('footnote', 206, ('[206] Cyprinus Phoxinus.', 0, 24)),
                     ('footnote', 207, ('[207] Mugil. Some species of mullet.', 0, 36)),
                     ('footnote', 208, ('[208] Lacerta apus.', 0, 19)),
                     ('footnote', 209, ('[209] Sardine.', 0, 14)),
                     ('footnote', 210, ('[210] Atherine epsetos.', 0, 23)),
                     ('footnote', 211, ('[211] Melanurus juvenculus.', 0, 27)),
                     ('footnote',
                      212,
                      ('[212] (Or perhaps) after parturition the discharge becomes thinner in\nconsistence.',
                       0,
                       82)),
                     ('footnote', 213, ('[213] Perhaps ferret, Mustela varo, or weasel.', 0, 46)),
                     ('footnote', 214, ('[214] Serboa, Dipus gerbillus, or D. jaculus.', 0, 45)),
                     ('footnote_marker',
                      189,
                      ('l\n'
                       'birds with crooked claws, except the cenchris,[189] lay but few eggs.\n'
                       'This bird lays the most of an',
                       48,
                       5)),
                     ('footnote_marker',
                      190,
                      ('over them over with\n'
                       'rubbish. The lark and tetrix[190] do the same.\n'
                       '\n'
                       '[189] Falco tinnunculus.\n'
                       '\n'
                       '[190] T',
                       48,
                       5)),
                     ('footnote_marker',
                      191,
                      ('rom the wind.\n'
                       'That which the Beotians call ærops[191] is the only bird that makes\n'
                       'its nests in cavern',
                       48,
                       5)),
                     ('footnote_marker',
                      192,
                      ('es\n'
                       'its nests in caverns in the earth. The cichlæ[192] make nests of mud\n'
                       'like swallows in the tops of ',
                       48,
                       5)),
                     ('footnote_marker',
                      193,
                      ('ollow trees, without\n'
                       'building at all. The coccyx[193] lays its eggs in houses and holes in\n'
                       'rocks. The',
                       48,
                       5)),
                     ('footnote_marker',
                      194,
                      ('s; others are spotted, as those of the meleagris[194] and\n'
                       'phasianus;[195] the eggs of the cenchris ar',
                       48,
                       5)),
                     ('footnote_marker',
                      195,
                      ('d, as those of the meleagris[194] and\n'
                       'phasianus;[195] the eggs of the cenchris are red like vermilion',
                       48,
                       5)),
                     ('footnote_marker',
                      196,
                      ('rtridge, pigeon, peafowl, goose, and\n'
                       'chenalopex.[196]\n'
                       '\n'
                       '[196] Œnas tadorna.\n'
                       '\n'
                       '6. Eggs are hatched more ',
                       48,
                       5)),
                     ('footnote_marker',
                      197,
                      ('frequently produced in the summer. The\n'
                       'hypenemia[197] are by some persons called zephyria, because th',
                       48,
                       5)),
                     ('footnote_marker',
                      198,
                      ('at it then becomes\n'
                       'cruel to its young. The phene[198] receives and brings up the ejected\n'
                       'young one.\n'
                       '\n',
                       48,
                       5)),
                     ('footnote_marker',
                      199,
                      ('ed birds usually sit twenty days, as the ictinus[199] and\n'
                       'hierax.[200] The ictinus usually produces t',
                       48,
                       5)),
                     ('footnote_marker',
                      200,
                      ('sit twenty days, as the ictinus[199] and\n'
                       'hierax.[200] The ictinus usually produces two young ones, an',
                       48,
                       5)),
                     ('footnote_marker',
                      201,
                      ('e egg; it lays also in the\n'
                       'nest of the hypolais,[201] which hatches and brings it up. At this\n'
                       'season ',
                       48,
                       5)),
                     ('footnote_marker',
                      202,
                      (' the uterus, as I observed before, as in scylia.[202] They\n'
                       'descend when they begin to increase, when ',
                       48,
                       5)),
                     ('footnote_marker',
                      203,
                      ('ed by the\n'
                       'rupture of the shell. In the acantheas[203] galeos the ova are attached\n'
                       'to the diaphragm ab',
                       48,
                       5)),
                     ('footnote_marker',
                      204,
                      ('rous,\n'
                       'as the labrax, cestreus, cephalus, etelis,[204] and those called white\n'
                       'fish, and all smooth fis',
                       48,
                       5)),
                     ('footnote_marker',
                      205,
                      (' though there is some doubt about the erythrinus[205]\n'
                       'and the channa, for all these are found to be p',
                       48,
                       5)),
                     ('footnote_marker',
                      206,
                      ('ble in some kinds\n'
                       'of river fish; for the phoxini[206] appear to be pregnant as soon as\n'
                       'they are born,',
                       48,
                       5)),
                     ('footnote_marker',
                      207,
                      ('oduce once in a-year, except\n'
                       'the small phycides,[207] which reproduce twice a-year. The male phyces\n'
                       'd',
                       48,
                       5)),
                     ('footnote_marker',
                      208,
                      ('h and bowels, like the serpents called typhlinæ.[208] When it has\n'
                       'produced its ova, it survives, and ',
                       48,
                       5)),
                     ('footnote_marker',
                      209,
                      ('tes in coition, about the size of small\n'
                       'mænidia,[209] but they had neither ova nor semen. In the Asia',
                       48,
                       5)),
                     ('footnote_marker',
                      210,
                      ('he sea, other small fish, of the size\n'
                       'of epseti,[210] are produced in the same manner. Some persons s',
                       48,
                       5)),
                     ('footnote_marker',
                      211,
                      ('lso the foam in sandy places produces the aphya.[211] This aphya never\n'
                       'increases in size, and is barr',
                       48,
                       5)),
                     ('footnote_marker',
                      212,
                      (' is small in proportion to the\n'
                       'size of the body.[212] Bitches generally have milk five days before\n'
                       'pa',
                       48,
                       5)),
                     ('footnote_marker',
                      213,
                      ('runs. Foxes also hunt them\n'
                       'out, and wild weasels[213] are very ready to destroy them; but they\n'
                       'cannot',
                       48,
                       5)),
                     ('footnote_marker',
                      214,
                      ('r fore feet are\n'
                       'small and their hind feet large.[214] They are very numerous. There are\n'
                       'also many oth',
                       48,
                       5)),
                     ('section_number',
                      1,
                      ('BOOK THE SIXTH.\n\n\nCHAPTER I.\n\n1. The above describes the manner of reproduction i',
                       30,
                       3)),
                     ('section_number',
                      2,
                      (' to lay so many eggs\n'
                       'that they died very soon.\n'
                       '\n'
                       '2. The domestic fowls, as I said, lay continually; ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('nunculus.\n'
                       '\n'
                       '[190] Tetrao tetrix or Otis tetrix.\n'
                       '\n'
                       '3. These birds make their nests in a place sheltere',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' thrush.\n'
                       '\n'
                       '[193] Cuculus canorus.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. The eggs of all birds are alike and have a hard ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('k bears a much larger proportion to the white.\n'
                       '\n'
                       '2. The colours of eggs vary in different kinds of b',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' Numida Meleagris.\n'
                       '\n'
                       '[195] Phasianus colchicus.\n'
                       '\n'
                       '3. They are matured by incubation. Some are hatched',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('s\n'
                       'have been matured and hatched spontaneously.\n'
                       '\n'
                       '4. The seminal fluid of all birds is white, like th',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('usually are. This has\n'
                       'been considered ominous.\n'
                       '\n'
                       '5. They are mistaken who say that the hypenemia (ba',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ose, and\n'
                       'chenalopex.[196]\n'
                       '\n'
                       '[196] Œnas tadorna.\n'
                       '\n'
                       '6. Eggs are hatched more readily in summer than in ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('\n'
                       '[197] Eggs formed without sexual intercourse.\n'
                       '\n'
                       '7. But if the change from yellow to white has alrea',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('stent and dry by boiling rather than\n'
                       'roasting.\n'
                       '\n'
                       '8. The white and yolk are separated from each other',
                       48,
                       3)),
                     ('section_number',
                      9,
                      (' incubate,\n'
                       'they are destroyed and become sick.\n'
                       '\n'
                       '9. After copulation birds ruffle and shake themselv',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('m, they retain the egg they were about to lay.\n'
                       '\n'
                       '10. This is peculiar to pigeons, and so is the follo',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('tched, but\n'
                       'they are all barren.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. The production of the bird from the egg is alike',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('sible\n'
                       'like a red spot in the white of the egg.\n'
                       '\n'
                       '2. This spot palpitates and moves as though it were',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('not at first any proportion\n'
                       'to the upper part.\n'
                       '\n'
                       '3. One of the passages from the heart extends into ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('anner of the development of the eyes and head.\n'
                       '\n'
                       '4. At the same period the viscera are visible, but ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ecome small, viscid,\n'
                       'thick, and rather yellow.\n'
                       '\n'
                       '5. This is the position of all the parts: the first',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('does not appear to be in either of\n'
                       'the fluids.\n'
                       '\n'
                       '6. About the twentieth day, if the hatching has bee',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' bird, and some of it is found in the stomach.\n'
                       '\n'
                       '7. At this period also they eject an excrementitiou',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('er of the\n'
                       'development of the chick in the egg.\n'
                       '\n'
                       '8. Birds also produce some barren eggs, as well as ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('he last, however, was monstrous.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. All the pigeon tribe, as the phatta and trygon, ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('see them in some birds, from their small size.\n'
                       '\n'
                       '2. The pigeon usually produces one male and one fem',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ar, for they do this at the end of six months.\n'
                       '\n'
                       '3. And some say that the phatta and trygon are matu',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('young, lays again in thirty days.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. The vulture builds its nest in inaccessible rock',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' and are able to see afterwards.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The eagle produces three eggs, of which two only',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('e.\n'
                       '\n'
                       '[198] Vultur cinereus, ossifragus, osprey.\n'
                       '\n'
                       '2. The eagle incubates for thirty days; this is the',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('everal turn out one.\n'
                       '\n'
                       '[199] Kite.\n'
                       '\n'
                       '[200] Hawk.\n'
                       '\n'
                       '3. All kinds of eagles do not behave in the same wa',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ood after they are able to fly.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. The cuckoo is said by some persons to be a chang',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('k are like lines, while the cuckoo is\n'
                       'spotted.\n'
                       '\n'
                       '2. Its size and manner of flight is like that of th',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('Sylvia curucca, hedge sparrow.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. In many birds the male alternates with the femal',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('; but the males bring them food and feed\n'
                       'them.\n'
                       '\n'
                       '2. The females of the pigeons begin to sit at twili',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ung as soon as they are\n'
                       'hatched.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. The peacock lives about twenty-five years, and p',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ng, and lay their eggs\n'
                       'immediately afterwards.\n'
                       '\n'
                       '2. This bird sheds its feathers when the leaves of ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ey may not get up and desert their incubation.\n'
                       '\n'
                       '3. Birds at the season of sexual intercourse have l',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('tation and reproduction of birds.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. It has been already observed that fish are not a',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('stages, and after the formation of the embryo.\n'
                       '\n'
                       '2. The development of the ovum is different in fish',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('all, and finally\n'
                       'absorbed, like that of birds.\n'
                       '\n'
                       '3. The embryo and the ovum are enclosed in a common',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('\n'
                       'division.\n'
                       '\n'
                       '[202] Dog-fish. Squalus stellaris.\n'
                       '\n'
                       '4. The uterus of these fish, and of the other galeo',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' in the same manner.\n'
                       '\n'
                       '[203] Squalus Acanthias.\n'
                       '\n'
                       '5. Most galei which are called smooth have the ova ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ounding each of the embryos, as in quadrupeds.\n'
                       '\n'
                       '6. The head of the embryo when it is just produced,',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' uterus are\n'
                       'matured and brought to perfection.\n'
                       '\n'
                       '7. The other galei both emit and receive their youn',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('nd the\n'
                       'manner of the development of their ova.\n'
                       '\n'
                       '8. At the season of sexual intercourse, the seminal',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('s of the male may be seen in works on anatomy.\n'
                       '\n'
                       '9. The selachea become pregnant again while with yo',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('ke of the warmth, and care of their offspring.\n'
                       '\n'
                       '10. No other fish but the rhine and the batos have e',
                       48,
                       4)),
                     ('section_number',
                      1,
                      (' are in this manner ovoviparous.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. The dolphin, whale, and other cetacea which have',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ons say that the phocæna is a kind of dolphin.\n'
                       '\n'
                       '2. All these creatures which have a blow-hole, brea',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('heir liberty.\n'
                       'In this way their age was known.\n'
                       '\n'
                       '3. The seal is amphibious, for it does not inhale w',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' year, but\n'
                       'especially with the earliest goats.\n'
                       '\n'
                       '4. When the young are twelve days old, it leads the',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('nally or externally viviparous.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. The oviparous fish have a divided uterus placed ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ea-bream, Sparus.\n'
                       '\n'
                       '[205] Perhaps Perca marina.\n'
                       '\n'
                       '2. Ova are found in those fish which have sexual in',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('s chance\n'
                       'may direct.\n'
                       '\n'
                       '[206] Cyprinus Phoxinus.\n'
                       '\n'
                       '3. The same thing also occurs in the malacia; for t',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('is sheltered and warm, and the water is sweet.\n'
                       '\n'
                       '4. The majority of viviparous fish reproduce once i',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('. Some species of mullet.\n'
                       '\n'
                       '[208] Lacerta apus.\n'
                       '\n'
                       '5. The development of the ovum is alike, both in th',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('continue growing, from the water of\n'
                       'the river.\n'
                       '\n'
                       '6. When the Pontus is cleansed, something is floate',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' their\n'
                       'purple from this plant.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIII.\n'
                       '\n'
                       '1. The pond and river fish begin to reproduce usual',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ces\n'
                       'three times, all the rest but once a-year.\n'
                       '\n'
                       '2. They deposit their ova in the stagnant parts of ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('me other tree, and among the\n'
                       'reeds and mosses.\n'
                       '\n'
                       '3. The fish fold themselves together, sometimes a l',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' of sea-fish, these become\n'
                       'useless and barren.\n'
                       '\n'
                       '4. From the fertile ova, as the fish increase in si',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('be devoured by fish chancing to\n'
                       'come that way.\n'
                       '\n'
                       '5. Next to this is the cyprinus. The ova, however, ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ish are produced and developed in this manner.\n'
                       '\n'
                       '6. The chalcis assembles in great numbers to deposi',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (', when, they say, that\n'
                       'this fish watches them.\n'
                       '\n'
                       '7. All the male fish have semen, except the eel, an',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s I observed, proceed from ova.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIV.\n'
                       '\n'
                       '1. Some originate in mud and sand: even of those ki',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('sand.\n'
                       '\n'
                       '[209] Sardine.\n'
                       '\n'
                       '[210] Atherine epsetos.\n'
                       '\n'
                       '2. It is evident from the following considerations ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('eir rapid growth.\n'
                       '\n'
                       '[211] Melanurus juvenculus.\n'
                       '\n'
                       '3. They are found in shady and marshy places, when ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('t abundance when the season is moist and warm.\n'
                       '\n'
                       '4. There is another aphya derived from fish, for th',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('for it lasts longer when salted.\n'
                       '\n'
                       '\n'
                       'CHAPTER XV.\n'
                       '\n'
                       '1. Eels are not produced from sexual intercourse, n',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('orms, and\n'
                       'they thought that these became eels.\n'
                       '\n'
                       '2. This, however, is not the case, but they origina',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('the mode of generation in eels.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVI.\n'
                       '\n'
                       '1. The reproductive function is not active in all f',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('y have deposited their ova, they\n'
                       'become quiet.\n'
                       '\n'
                       '2. In many fish there is a limit to their reproduct',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ut in the summer or near the autumnal equinox.\n'
                       '\n'
                       '3. The atherina produces its young first of all, ne',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ly; they oviposit in shoals\n'
                       'and near the land.\n'
                       '\n'
                       '4. The selache, as being viviparous, are less produ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ey appear to be a year older than the pelamus.\n'
                       '\n'
                       '5. The thynni and scombri copulate at the end of Fe',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('r reproduction is that which I\n'
                       'have mentioned.\n'
                       '\n'
                       '6. The conger also becomes pregnant, though this ci',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('pment, and such like subjects.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVII.\n'
                       '\n'
                       '1. We must now treat of the nature of viviparous an',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('is season,\n'
                       'although coition renders them weak.\n'
                       '\n'
                       '2. And they fight wonderfully among themselves, and',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (', and he will at all\n'
                       'times fight with a horse.\n'
                       '\n'
                       '3. The nature of wild animals is the same. For bear',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('them and reduce them to a state of\n'
                       'discipline.\n'
                       '\n'
                       '4. Those creatures which have frequent sexual inter',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('e east or the west, but either\n'
                       'north or south.\n'
                       '\n'
                       '5. When they suffer from this affection, they will ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' sport\n'
                       'together: this is the nature of horses.\n'
                       '\n'
                       '6. Cows desire the bull. They are so taken up by th',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('ome weaker, and they are rendered more gentle.\n'
                       '\n'
                       '7. The stallions recognise the mares of their own h',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('s\n'
                       'attempts to move, he bites and prevents her.\n'
                       '\n'
                       '8. At the season of sexual intercourse the bull pas',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('affection is\n'
                       'called σκυζᾳν, to desire the dog.\n'
                       '\n'
                       '9. When females are urged with desire, their genita',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('very full of blood, but becomes so\n'
                       'afterwards.\n'
                       '\n'
                       '10. In the cow, the ass, and mare, this purification',
                       48,
                       4)),
                     ('section_number', 11, ('11. ', 0, 4)),
                     ('section_number',
                      1,
                      ('ws, and all other quadrupeds.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVIII.\n'
                       '\n'
                       '1. Generally speaking, the sexual desires of animal',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ce in all, but some will also eject the semen.\n'
                       '\n'
                       '2. If any of the pigs are injured or deteriorated d',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' die in less than twenty years.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIX.\n'
                       '\n'
                       '1. Sheep become pregnant after three or four acts o',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('r thirteen years, and the goats ten or\n'
                       'eleven.\n'
                       '\n'
                       '2. Both the sheep and goat enjoy sexual intercourse',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('roduced to them late,\n'
                       'they will not endure it.\n'
                       '\n'
                       '3. The lambs are white or black according as the ve',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('st, it\n'
                       'will be a bad sheep year.\n'
                       '\n'
                       '\n'
                       'CHAPTER XX.\n'
                       '\n'
                       '1. There are many kinds of dogs. The Lacedemonian d',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('o desire the male\n'
                       'for the same length of time.\n'
                       '\n'
                       '2. The catamenia in bitches last for seven days, an',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' the discharge becomes thinner in\n'
                       'consistence.\n'
                       '\n'
                       '3. There is evidence of their having reached the ag',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('enjoy sexual intercourse as long as they live.\n'
                       '\n'
                       '4. It is a peculiarity of the Lacedemonian dog, tha',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('nes they are black and blunted.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXI.\n'
                       '\n'
                       '1. The cow is impregnated with a single act of coit',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('e inferior will\n'
                       'attack him, and often prevail.\n'
                       '\n'
                       '2. Both the male and the female commence sexual int',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' have sexual intercourse as long as she lives.\n'
                       '\n'
                       '3. The female usually lives fifteen years, and so d',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('d, for\n'
                       'both expressions have the same meaning.\n'
                       '\n'
                       '4. Oxen change their teeth at two years old, not al',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('res, but the\n'
                       'quantity is less.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXII.\n'
                       '\n'
                       '1. Both the horse and mare begin to use sexual inte',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('heir teeth, unless they were naturally barren.\n'
                       '\n'
                       '2. The horse has forty teeth. It sheds its four fir',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ing, she stands upright to part\n'
                       'with her colt.\n'
                       '\n'
                       '3. Horses generally live eighteen or twenty years; ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('hose\n'
                       'animals which produce several at a birth.\n'
                       '\n'
                       '4. They say that the mule sucks for six months, but',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('t\n'
                       'worn. In young horses it is small and sharp.\n'
                       '\n'
                       '5. The male copulates at all seasons, and as long a',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' and should pass through a\n'
                       'fallow, as it were.\n'
                       '\n'
                       '6. The horse, then, bears young at intervals, as I ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ry, but active and wandering.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIII.\n'
                       '\n'
                       '1. The male and female ass begin to copulate at thi',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' if the mare has\n'
                       'been impregnated by a he ass.\n'
                       '\n'
                       '2. The pregnant female has milk at the end of ten m',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('r union generally resembles the female parent.\n'
                       '\n'
                       '3. If the union takes place frequently, and suffici',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' in the pastures, like horses.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIV.\n'
                       '\n'
                       '1. The oreus (mule) mounts and copulates after shed',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('us, like the dwarf, has a large genital organ.\n'
                       '\n'
                       '2. The hemionus has a long life; for they have been',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ale ages more rapidly from smelling the urine.\n'
                       '\n'
                       '3. This is the manner of the reproduction of these ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ng while, the creature is aged.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXV.\n'
                       '\n'
                       '1. The camel is pregnant ten months, and always pro',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('with two or three times its\n'
                       'quantity of water.\n'
                       '\n'
                       '2. Elephants begin to copulate at twenty years old.',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('is. It can walk and see as soon as it is born.\n'
                       '\n'
                       '3. Wild swine copulate at the beginning of winter. ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('the trees and so destroy them.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVI.\n'
                       '\n'
                       '1. The female deer usually copulates, as I observed',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('nant in a few days,\n'
                       'and frequently in one day.\n'
                       '\n'
                       '2. She generally produces one fawn, though some hav',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('hemselves against\n'
                       'those who would attack them.\n'
                       '\n'
                       '3. There are fables about their long life. They do ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ion. The females have four nipples, like cows.\n'
                       '\n'
                       '4. As soon as the females are impregnated, the male',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('em, even on foot, in the second or\n'
                       'third race.\n'
                       '\n'
                       '5. They frequent the water both on account of the h',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hough the hide remains sound.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVII.\n'
                       '\n'
                       '1. Bears perform the act of sexual intercourse in t',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' the she bear when pregnant.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVIII.\n'
                       '\n'
                       '1. It has already been observed that the lion both ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ey are shed when the animal is six\n'
                       'months old.\n'
                       '\n'
                       '2. The hyæna is of the colour of the wolf, but it i',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' eleven hyænas of which only one was a female.\n'
                       '\n'
                       '3. Hares copulate backwards, as I formerly observed',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('any\n'
                       'animals with divided feet.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIX.\n'
                       '\n'
                       '1. The fox copulates, mounting on the back of the f',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ature them. She never produces\n'
                       'more than four.\n'
                       '\n'
                       '2. The periods of gestation and parturition, both i',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('s that wolves only produce once in their life.\n'
                       '\n'
                       '3. Cats and ichneumons produce their young in the s',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('s of its tissues it can leap a\n'
                       'great distance.\n'
                       '\n'
                       '4. In Syria there are animals called hemioni which ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' that at first there were nine.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXX.\n'
                       '\n'
                       '1. The reproduction of mice is more wonderful than ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ing day\n'
                       'to cut their corn, found it all eaten.\n'
                       '\n'
                       '2. The manner of their disappearance also is unacco',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('[213] Perhaps ferret, Mustela varo, or weasel.\n'
                       '\n'
                       '3. In a certain part of Persia the female fœtus of ',
                       48,
                       3))]),
                   ('ha-7',
                    ('BOOK THE SEVENTH.\n\n\nCHAPTER I.\n\n1. The circumstanc', 0, 0),
                    [('heading', ('book', 'BOOK THE SEVENTH.'), ('BOOK THE SEVENTH.', 0, 17)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('footnote',
                      215,
                      ('[215] The seventh book ends very abruptly, and hence it has been\n'
                       'thought that what is now called the tenth book, in which the subject\n'
                       'of reproduction is continued, would have its proper place here, as a\n'
                       'continuation of the seventh. Whether a portion of the genuine work\n'
                       'of Aristotle has been lost which would have completed the subject is\n'
                       'another question; but there can be little doubt that the tenth book,\n'
                       'in the form in which we have it, is no genuine work of Aristotle; some\n'
                       'of the opinions are contrary to those which he has expressed, and the\n'
                       'whole style and language is different from that of Aristotle. Schneider\n'
                       'therefore has placed the tenth book at the end of the work, that he may\n'
                       'neither entirely exclude that which in former times was considered a\n'
                       "portion of Aristotle's treatise on Animals, nor yet allow a fictitious\n"
                       'book to interrupt the genuine writings of his Author.',
                       0,
                       886)),
                     ('footnote_marker',
                      215,
                      ('e back, especially if they are advancing\n'
                       'in age.[215]\n'
                       '\n'
                       '[215] The seventh book ends very abruptly, and',
                       48,
                       5)),
                     ('section_number',
                      1,
                      ('BOOK THE SEVENTH.\n'
                       '\n'
                       '\n'
                       'CHAPTER I.\n'
                       '\n'
                       '1. The circumstances attending on the growth of man',
                       32,
                       3)),
                     ('section_number',
                      2,
                      ('called τραγίζειν, to have a voice like a goat.\n'
                       '\n'
                       '2. This is more conspicuous in those who attempt th',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' is accompanied\n'
                       'with pain as well as pleasure.\n'
                       '\n'
                       '3. About the same period also the breasts of female',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('the windpipe is\n'
                       'more acute in girls than boys.\n'
                       '\n'
                       '4. They also want especial care at this period, for',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('res causes a desire for present gratification.\n'
                       '\n'
                       '5. Some men never have hair on the pubes from their',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ch had\n'
                       'prevented health and growth is removed.\n'
                       '\n'
                       '6. Those which are of the contrary habit of body be',
                       48,
                       3)),
                     ('section_number', 7, ('7. ', 0, 3)),
                     ('section_number', 8, ('8. ', 0, 3)),
                     ('section_number',
                      1,
                      (' chin of men at\n'
                       'the same period.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. The catamenia appear when the moon is on the wan',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('on and disturbance, until they are discharged.\n'
                       '\n'
                       '2. Conception naturally takes place immediately aft',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ffspring either do\n'
                       'not grow up, or are weakly.\n'
                       '\n'
                       '3. It frequently happens that from the want of sexu',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('n of the semen takes place if it is too moist.\n'
                       '\n'
                       '4. It has already been observed that this purificat',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' of the body is directed to this\n'
                       'purification.\n'
                       '\n'
                       '5. The case of the male is the same, for in proport',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('rease this kind of intercourse.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. It is a sign that women have conceived when the ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('r with\n'
                       'ceruse, or oil mixed with frankincense.\n'
                       '\n'
                       '2. If it remain seven days, it is evident that conc',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ays, though it is not exactly the same in all.\n'
                       '\n'
                       '3. In the same number of days after conception the ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('like things, vary in a greater or less degree.\n'
                       '\n'
                       '4. About this period, also, the fœtus becomes divid',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' to the fourth\n'
                       'month, the parts appear formed.\n'
                       '\n'
                       '5. The whole completion of the parts is more slow i',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hers, as it was observed before.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. When conception has taken place, the uterus usua',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('the circumstances I have described take place.\n'
                       '\n'
                       '2. After conception, women suffer throughout their ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('of urine also frequently attacks\n'
                       'them at last.\n'
                       '\n'
                       '3. Those that are pregnant with a male fœtus, usual',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('parts on which it\n'
                       'appears subsequent to birth.\n'
                       '\n'
                       '4. A male fœtus usually moves more freely in the wo',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('ve even advanced as far as the eleventh month.\n'
                       '\n'
                       '5. If any are born before the seventh month, they n',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ception must have been mistaken by\n'
                       'the mother.\n'
                       '\n'
                       '6. Women suffer most in the fourth and eighth month',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('as the\n'
                       'commencement of gestation.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. The human subject also differs from other animal',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('iving, when one was male and the other female.\n'
                       '\n'
                       '2. The human female and the mare copulate after con',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' say, was\n'
                       'the case with Iphicles and Hercules.\n'
                       '\n'
                       '3. The possibility of the case is manifest, for an ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ild has been born\n'
                       'without nails.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. The milk that is produced before the seventh mon',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' that period, but none later than this period.\n'
                       '\n'
                       '2. The reproductive function in men usually continu',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('es, though the contrary sometimes takes place.\n'
                       '\n'
                       '3. The same is the case with the whole of the repro',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('subsequently return to\n'
                       'their former condition.\n'
                       '\n'
                       '4. Maimed parents produce maimed children; and so a',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('as not black, but her\n'
                       "daughter's child was so.\n"
                       '\n'
                       '5. For the most part the girls resemble their mothe',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('orse\n'
                       'called Dicæa in Pharsalia.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. The seminal fluid in its emission is preceded by',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ous fluid, which in women is\n'
                       'called prophorus.\n'
                       '\n'
                       '2. All animals that have a navel increase by the na',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('s of the intestine,\n'
                       'the former in the bladder.\n'
                       '\n'
                       '3. If animals have acetabula in the uterus, these a',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s rolled up near the pudendum.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. When the pains of parturition come on, they exte',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('have neither during the period of parturition.\n'
                       '\n'
                       '2. In other animals parturition is not painful, and',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' uterus being turned inside-out.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. The division of the umbilical cord often require',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (', the umbilical cord must be tied and divided.\n'
                       '\n'
                       '2. Frequently the child, if weak, has appeared as i',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('lt cases, while\n'
                       'the body is within the uterus.\n'
                       '\n'
                       '3. Those women in whom a flooding has preceded the ',
                       48,
                       3))]),
                   ('ha-8',
                    ('BOOK THE EIGHTH.\n\n\nCHAPTER I.\n\n1. The nature of an', 0, 0),
                    [('heading', ('book', 'BOOK THE EIGHTH.'), ('BOOK THE EIGHTH.', 0, 16)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('heading', ('chapter', 'XIII'), ('CHAPTER XIII.', 0, 13)),
                     ('heading', ('chapter', 'XIV'), ('CHAPTER XIV.', 0, 12)),
                     ('heading', ('chapter', 'XV'), ('CHAPTER XV.', 0, 11)),
                     ('heading', ('chapter', 'XVI'), ('CHAPTER XVI.', 0, 12)),
                     ('heading', ('chapter', 'XVII'), ('CHAPTER XVII.', 0, 13)),
                     ('heading', ('chapter', 'XVIII'), ('CHAPTER XVIII.', 0, 14)),
                     ('heading', ('chapter', 'XIX'), ('CHAPTER XIX.', 0, 12)),
                     ('heading', ('chapter', 'XX'), ('CHAPTER XX.', 0, 11)),
                     ('heading', ('chapter', 'XXI'), ('CHAPTER XXI.', 0, 12)),
                     ('heading', ('chapter', 'XXII'), ('CHAPTER XXII.', 0, 13)),
                     ('heading', ('chapter', 'XXIII'), ('CHAPTER XXIII.', 0, 14)),
                     ('heading', ('chapter', 'XXIV'), ('CHAPTER XXIV.', 0, 13)),
                     ('heading', ('chapter', 'XXV'), ('CHAPTER XXV.', 0, 12)),
                     ('heading', ('chapter', 'XXVI'), ('CHAPTER XXVI.', 0, 13)),
                     ('heading', ('chapter', 'XXVII'), ('CHAPTER XXVII.', 0, 14)),
                     ('heading', ('chapter', 'XXVIII'), ('CHAPTER XXVIII.', 0, 15)),
                     ('heading', ('chapter', 'XXIX'), ('CHAPTER XXIX.', 0, 13)),
                     ('footnote', 216, ('[216] Different species of pigeons and doves.', 0, 45)),
                     ('footnote',
                      217,
                      ('[217] Κόττυφος, Turdus merula, _Strack_, blackbird, but probably more\n'
                       'than one kind of bird is included under the same name. Compare 9, 36, 2.',
                       0,
                       142)),
                     ('footnote', 218, ('[218] The passage is altogether corrupt.', 0, 40)),
                     ('footnote', 219, ('[219] Indigestion caused by eating barley when heated.', 0, 54)),
                     ('footnote', 220, ('[220] Phrensy.', 0, 14)),
                     ('footnote', 221, ('[221] Red sulphuret of arsenic.', 0, 31)),
                     ('footnote', 222, ('[222] Probably assafœtida.', 0, 26)),
                     ('footnote_marker',
                      216,
                      (' the\n'
                       'phaps, phatta, peristera, œnas, and trygon.[216] The phatta and\n'
                       'peristera are always present, th',
                       48,
                       5)),
                     ('footnote_marker',
                      217,
                      ('lves indiscriminately; for the stork, blackbird,[217] turtle\n'
                       'dove, and lark hide themselves, and by g',
                       48,
                       5)),
                     ('footnote_marker',
                      218,
                      ('s, they are relieved by\n'
                       'bleeding and castration.[218]\n'
                       '\n'
                       '[218] The passage is altogether corrupt.\n'
                       '\n'
                       '2. T',
                       48,
                       5)),
                     ('footnote_marker',
                      219,
                      ('ease in which they\n'
                       'are said to have the crithia;[219] the softness of the roof of the\n'
                       'mouth, and heat',
                       48,
                       5)),
                     ('footnote_marker',
                      220,
                      ('s own accord. Another disease is called\n'
                       'nymphia,[220] which is relieved by the sound of a flute; it c',
                       48,
                       5)),
                     ('footnote_marker',
                      221,
                      ('burden, is destroyed by\n'
                       'the poison of sandarach.[221] It is dissolved in water and strained.\n'
                       'The preg',
                       48,
                       5)),
                     ('footnote_marker',
                      222,
                      ('oison, which is incurable. In the\n'
                       'plant silphium[222] is found a small serpent, for the bite of which',
                       48,
                       5)),
                     ('section_number',
                      1,
                      ('BOOK THE EIGHTH.\n'
                       '\n'
                       '\n'
                       'CHAPTER I.\n'
                       '\n'
                       '1. The nature of animals and their mode of reproduc',
                       31,
                       3)),
                     ('section_number',
                      2,
                      (' strongly in man, and\n'
                       'others in other animals.\n'
                       '\n'
                       '2. Others differ in proportion. For as men exhibit ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' compared with animals, they appear inanimate.\n'
                       '\n'
                       '3. The change from plants to animals, however, is g',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ars to have more life and motion than another.\n'
                       '\n'
                       '4. In the vital actions also we may observe the sam',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('se their offspring\n'
                       'in a more civilized manner.\n'
                       '\n'
                       '5. The work of reproduction is one part of their li',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ich is pleasant\n'
                       'to their nature.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. Animals are divided according to the localities ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('nged either as terrestrial or aquatic animals.\n'
                       '\n'
                       '2. Of those that breathe water, none have feet or w',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('\n'
                       'the dry land, while they reside in the water.\n'
                       '\n'
                       '3. Of all animals the most remarkable in this parti',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ater, in order that it may\n'
                       'breathe through it.\n'
                       '\n'
                       '4. It is thus impossible to arrange it under both o',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('is the same; for these swallow water for food.\n'
                       '\n'
                       '5. Those animals which breathe air, but live in the',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('s, exhibit great variations in the whole\n'
                       'body.\n'
                       '\n'
                       '6. This is evident in castrated animals; for if a s',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' animal, as I have said before.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. When animals are divided in three ways into aqua',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('rs only\n'
                       'agree with their composition and food.\n'
                       '\n'
                       '2. The testacea which are immoveable live by a flui',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('be taken up full of water, which is drinkable.\n'
                       '\n'
                       '3. The acalephe (actinia) feeds upon any small fish',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('is free, and wanders about in search of food.)\n'
                       '\n'
                       '4. Among the locomotive testacea, some are carnivor',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('urface, for they are not able to dive readily.\n'
                       '\n'
                       '5. The malacostraca are of the same nature, for the',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('heir surface; all the malacia are carnivorous.\n'
                       '\n'
                       '6. The spiny lobsters also live on small fish, whic',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('en seen in numbers as if they were gregarious.\n'
                       '\n'
                       '7. The malacostraca lead this kind of life. Among t',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('tacula eaten off by the congers.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. All fish at the season of oviposition live upon ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('e\n'
                       'only fish that can be caught with the gourd.\n'
                       '\n'
                       '2. All fish, except the cestreus, eat one another, ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('by other fish, and especially by the acharnus.\n'
                       '\n'
                       '3. The cestreus (mullet) is the most greedy and ins',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('hat they are captured with bait\n'
                       'made of flesh.\n'
                       '\n'
                       '4. The amia, tunny, and labrax generally eat flesh,',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('n and its\n'
                       'capacity for food appear incredible.\n'
                       '\n'
                       '5. A few eels in some places are fed upon mud, and ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('hem are fat, but this is not usually the case.\n'
                       '\n'
                       '6. When taken out of the water, they will live five',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s the nature\n'
                       'of the food of fish.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. All birds with crooked claws are carnivorous, no',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ll and whitish, the other large and cinereous.\n'
                       '\n'
                       '2. Some of the night birds also have crooked claws,',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('crooked claws are carnivorous, as the swallow.\n'
                       '\n'
                       '3. Some birds feed on worms, as the finch, the spar',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('birds either partly or entirely live on worms.\n'
                       '\n'
                       '4. These birds, the acanthis, thraupis, and that wh',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('its voice is weak; this bird also pecks\n'
                       'trees.\n'
                       '\n'
                       '5. There are other birds which live upon fruit and ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('\n'
                       '[216] Different species of pigeons and doves.\n'
                       '\n'
                       '6. All birds, as far as food is concerned, are eith',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('er than the former, and has a flat large bill.\n'
                       '\n'
                       '7. The pelargus also, and the gull, the latter is a',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('ull also, the cepphus, æthyia,\n'
                       'and charadrius.\n'
                       '\n'
                       '8. The heavier web-footed birds inhabit the neighbo',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('h it has been observed to do so.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. Animals covered with scaly plates, as the lizard',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('he animal. Serpents suck the juice\n'
                       'internally.\n'
                       '\n'
                       '2. The serpent swallows any food which may be prese',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('re kept by dealers in medicine.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. Among viviparous quadrupeds, those that are wild',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('or human flesh than those which hunt in packs.\n'
                       '\n'
                       '2. The animal which some persons call the glanus an',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('open graves for the sake of this kind of food.\n'
                       '\n'
                       '3. The bear is also omnivorous, for it eats fruit, ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('egs. It eats flesh\n'
                       'after it has become putrid.\n'
                       '\n'
                       '4. The lion, like all other wild animals with point',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('bowels are laid open they emit a strong scent.\n'
                       '\n'
                       '5. Some quadrupeds and wild animals seek their food',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('the seal and that of\n'
                       'the deer.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. Animals with pointed teeth drink by lapping, and',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('imal eats fruit and grass less than any other.\n'
                       '\n'
                       '2. The hog eats roots more than other animals, beca',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ree\n'
                       'days those who fatten hogs feed them well.\n'
                       '\n'
                       '3. The Thracians fatten them by giving them drink o',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' is\n'
                       'the nature of these animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. Oxen eat both fruits and grass. They become fat ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('r horns are rubbed with wax, or\n'
                       'pitch, or oil.\n'
                       '\n'
                       '2. Herds of cattle suffer less when moved in frost ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('though the attempt has been made.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. The horse, mule, and ass feed upon fruit and gra',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hich it drinks a great quantity.\n'
                       '\n'
                       '\n'
                       'CHAPTER XI.\n'
                       '\n'
                       '1. The elephant can eat more than nine Macedonian m',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('and others three hundred years.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. Sheep and goats live upon grass. Sheep pasture f',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('t after\n'
                       'parturition, the udder becomes larger.\n'
                       '\n'
                       '2. Sheep fatten on green shoots, vetches, and all k',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('move about in their weakness and shake it\n'
                       'off.\n'
                       '\n'
                       '3. The flesh of all quadrupeds which feed in marshy',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('subject to vermin than others.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIII.\n'
                       '\n'
                       '1. Those insects which have teeth are omnivorous, b',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s then use these kinds of food.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIV.\n'
                       '\n'
                       '1. All the actions of animals are employed either i',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('d, and others from the very\n'
                       'ends of the earth.\n'
                       '\n'
                       '2. The cranes do this, for they travel from Scythia',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('mountains those behind cannot see the\n'
                       'leaders.\n'
                       '\n'
                       '3. The fish also, in the same manner, migrate eithe',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('n again to the\n'
                       'mountains for fear of the heat.\n'
                       '\n'
                       '4. Those that are the most delicate are the first t',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('he spring, and when they leave warm\n'
                       'countries.\n'
                       '\n'
                       '5. Among birds, as it was previously remarked, the ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('a noise as they\n'
                       'fly, for it is a toil to them.\n'
                       '\n'
                       '6. When they come hither they have no leader, but w',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('all goose,\n'
                       'are gregarious birds.\n'
                       '\n'
                       '\n'
                       'CHAPTER XV.\n'
                       '\n'
                       '1. It has already been observed that fish migrate f',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' coccyx occupy either situation indifferently.\n'
                       '\n'
                       '2. They vary also in different places; as in the ne',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('nd\n'
                       'gregarious fish have a leader of the shoal.\n'
                       '\n'
                       '3. They all enter the Pontus for the sake of the fo',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ium, for they make no long stay in the Pontus.\n'
                       '\n'
                       '4. The other fish are seen both in their egress and',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('d entering the Adriatic, but as\n'
                       'they leave it.\n'
                       '\n'
                       '5. The tunnies, as they enter, swim with their righ',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('n quiet wherever they may be till the equinox.\n'
                       '\n'
                       '6. The coliæ are taken as they enter, but not as th',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('the nature of their migrations.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVI.\n'
                       '\n'
                       '1. Land animals have also the same disposition for ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' themselves in very\n'
                       'cold and very hot weather.\n'
                       '\n'
                       '2. Almost all insects become torpid, except those w',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hey are accustomed\n'
                       'to inhabit.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVII.\n'
                       '\n'
                       '1. Many sanguineous animals become torpid, as those',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('n which way also they prepare for their\n'
                       'young.\n'
                       '\n'
                       '2. The tunny conceals itself during winter in deep ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ud on their backs and\n'
                       'their fins pressed down.\n'
                       '\n'
                       '3. In spring, however, they begin to move and come ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('\n'
                       'difficulty of capturing them in cold weather.\n'
                       '\n'
                       '4. Some fish, as the glaucus, conceal themselves in',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ot seen at all or but seldom.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVIII.\n'
                       '\n'
                       '1. Many kinds of birds also conceal themselves, and',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('he same name. Compare 9, 36, 2.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIX.\n'
                       '\n'
                       '1. Among viviparous quadrupeds the porcupines and b',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('pen the entrail and make a passage through it.\n'
                       '\n'
                       '2. The dormouse hybernates in trees and is then ver',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('en they first\n'
                       'emerge, and again in the autumn.\n'
                       '\n'
                       '3. The viper also casts its skin both in the spring',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('t emerges as\n'
                       'the infant does from the chorion.\n'
                       '\n'
                       '4. Insects which cast their skins do it in the same',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('and after a short time they fly away and sing.\n'
                       '\n'
                       '5. Among marine creatures the carabi and astaci cas',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('their skin, and when they do so.\n'
                       '\n'
                       '\n'
                       'CHAPTER XX.\n'
                       '\n'
                       '1. Animals are not all in good health at the same s',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' abundance of drink does not agree with birds.\n'
                       '\n'
                       '2. For the birds with crooked claws, generally spea',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('not the same smoothness as when they are well.\n'
                       '\n'
                       '3. The generality of fish, as it was observed, thri',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' grow, as we may say, except in rainy weather.\n'
                       '\n'
                       '4. And this is the reason why so many fish migrate ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('largest lakes furnish the most excellent\n'
                       'fish.\n'
                       '\n'
                       '5. Of all kinds of water, summer showers agree best',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' causes\n'
                       'them to freeze and be driven on shore.\n'
                       '\n'
                       '6. Abundant rain confers health on most fish; but t',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('ther, and many also are taken with white eyes.\n'
                       '\n'
                       '7. The chrysophrys also suffers from the cold; the ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('e carnivorous find an abundant supply of fish.\n'
                       '\n'
                       '8. They are also affected by northern and southern ',
                       48,
                       3)),
                     ('section_number', 9, ('9. ', 0, 3)),
                     ('section_number', 10, ('10. ', 0, 4)),
                     ('section_number', 11, ('11. ', 0, 4)),
                     ('section_number', 12, ('12. ', 0, 4)),
                     ('section_number', 13, ('13. ', 0, 4)),
                     ('section_number', 14, ('14. ', 0, 4)),
                     ('section_number', 15, ('15. ', 0, 4)),
                     ('section_number',
                      1,
                      (' the nature of aquatic animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXI.\n'
                       '\n'
                       '1. Among quadrupeds, swine suffer from three diseas',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('of the\n'
                       'part before the disease has spread far.\n'
                       '\n'
                       '2. There are two other diseases which are both call',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('y carries them off on the third or fourth day.\n'
                       '\n'
                       '3. They suffer particularly from sore throat, when ',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('weet;\n'
                       'if many, it becomes very fluid and soft.\n'
                       '\n'
                       '4. Those which have these chalazæ are easily distin',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hich has chalazæ in its flesh.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXII.\n'
                       '\n'
                       '1. Dogs suffer from these diseases which have recei',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('r from any\n'
                       'other infirmity except flatulency.)\n'
                       '\n'
                       '2. Gregarious oxen suffer from two diseases, one ca',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('d, their lungs\n'
                       'appear putrid.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIII.\n'
                       '\n'
                       '1. Horses when grazing are free from all diseases e',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('218]\n'
                       '\n'
                       '[218] The passage is altogether corrupt.\n'
                       '\n'
                       '2. The tetanus is another disease of horses, which ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' by eating barley when heated.\n'
                       '\n'
                       '[220] Phrensy.\n'
                       '\n'
                       '3. These also are incurable if the heart is affecte',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('e colour as\n'
                       'the serpent called the blind worm.\n'
                       '\n'
                       '4. And, on the whole, those who understand horses s',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('es of horses.\n'
                       '\n'
                       '[221] Red sulphuret of arsenic.\n'
                       '\n'
                       '5. The hippomanes, as it is called, is said to be p',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('parturition eject\n'
                       'the substance called polion.\n'
                       '\n'
                       '6. Horses recognise again the voices of any with wh',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('r is\n'
                       'clean, cold, and unmixed.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIV.\n'
                       '\n'
                       '1. Asses only suffer from one disease, which is cal',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('y of the Pontus and in Scythia.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXV.\n'
                       '\n'
                       '1. Elephants suffer from flatulent diseases, for wh',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (', is the nature of quadrupeds.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVI.\n'
                       '\n'
                       '1. Insects generally thrive when the year is of the',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('d they are\n'
                       'placed in the sun.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVII.\n'
                       '\n'
                       '1. Animals also differ in their localities: for som',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('he grasshopper is found, and not on the other.\n'
                       '\n'
                       '2. In Poroselene a road divides the country, on one',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' Cyrene there\n'
                       'were formerly no croaking frogs.\n'
                       '\n'
                       '3. In all Libya there is neither wild boar, nor sta',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ts are shorn as the sheep are in other places.\n'
                       '\n'
                       '4. In Libya the horned rams are born at once with h',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('d nor soft fruits are of any long continuance.\n'
                       '\n'
                       '5. The temperature is also very influential; for in',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('long as from the first joint of the\n'
                       'finger....\n'
                       '\n'
                       '6. In Libya, the serpents, as it has been already r',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('re are leopards which are not found in Europe.\n'
                       '\n'
                       '7. On the whole, the wild animals of Asia are the f',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('without water; and if\n'
                       'the mice drink they die.\n'
                       '\n'
                       '8. Other animals are produced by the intercourse of',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('o desire sexual intercourse.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVIII.\n'
                       '\n'
                       '1. Different localities produce a variety of dispos',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('fter being stung, if they come near the water.\n'
                       '\n'
                       '2. The bite also of serpents varies much; for in Li',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('y.\n'
                       '\n'
                       '[222] Probably assafœtida.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIX.\n'
                       '\n'
                       '1. Animals also differ in being in good condition o',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('e time advances some\n'
                       'are good and some not so.\n'
                       '\n'
                       '2. The mænis thrives during gestation. The form of ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e black in\n'
                       'spring and afterwards become white.\n'
                       '\n'
                       '3. The phycis also changes its colour; for it is wh',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('eatures that swim are inferior at this season.\n'
                       '\n'
                       '4. There are a few which are good, whether pregnant',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' length of the tail was two cubits and a span.\n'
                       '\n'
                       '5. River and pond fish are most excellent, after de',
                       48,
                       3))]),
                   ('ha-9',
                    ('BOOK THE NINTH.\n\n\nCHAPTER I.\n\n1. The dispositions ', 0, 0),
                    [('heading', ('book', 'BOOK THE NINTH.'), ('BOOK THE NINTH.', 0, 15)),
                     ('heading', ('chapter', 'I'), ('CHAPTER I.', 0, 10)),
                     ('heading', ('chapter', 'II'), ('CHAPTER II.', 0, 11)),
                     ('heading', ('chapter', 'III'), ('CHAPTER III.', 0, 12)),
                     ('heading', ('chapter', 'IV'), ('CHAPTER IV.', 0, 11)),
                     ('heading', ('chapter', 'V'), ('CHAPTER V.', 0, 10)),
                     ('heading', ('chapter', 'VI'), ('CHAPTER VI.', 0, 11)),
                     ('heading', ('chapter', 'VII'), ('CHAPTER VII.', 0, 12)),
                     ('heading', ('chapter', 'VIII'), ('CHAPTER VIII.', 0, 13)),
                     ('heading', ('chapter', 'IX'), ('CHAPTER IX.', 0, 11)),
                     ('heading', ('chapter', 'X'), ('CHAPTER X.', 0, 10)),
                     ('heading', ('chapter', 'XI'), ('CHAPTER XI.', 0, 11)),
                     ('heading', ('chapter', 'XII'), ('CHAPTER XII.', 0, 12)),
                     ('heading', ('chapter', 'XIII'), ('CHAPTER XIII.', 0, 13)),
                     ('heading', ('chapter', 'XIV'), ('CHAPTER XIV.', 0, 12)),
                     ('heading', ('chapter', 'XV'), ('CHAPTER XV.', 0, 11)),
                     ('heading', ('chapter', 'XVI'), ('CHAPTER XVI.', 0, 12)),
                     ('heading', ('chapter', 'XVII'), ('CHAPTER XVII.', 0, 13)),
                     ('heading', ('chapter', 'XVIII'), ('CHAPTER XVIII.', 0, 14)),
                     ('heading', ('chapter', 'XIX'), ('CHAPTER XIX.', 0, 12)),
                     ('heading', ('chapter', 'XX'), ('CHAPTER XX.', 0, 11)),
                     ('heading', ('chapter', 'XXI'), ('CHAPTER XXI.', 0, 12)),
                     ('heading', ('chapter', 'XXII'), ('CHAPTER XXII.', 0, 13)),
                     ('heading', ('chapter', 'XXIII'), ('CHAPTER XXIII.', 0, 14)),
                     ('heading', ('chapter', 'XXIV'), ('CHAPTER XXIV.', 0, 13)),
                     ('heading', ('chapter', 'XXV'), ('CHAPTER XXV.', 0, 12)),
                     ('heading', ('chapter', 'XXVI'), ('CHAPTER XXVI.', 0, 13)),
                     ('heading', ('chapter', 'XXVII'), ('CHAPTER XXVII.', 0, 14)),
                     ('heading', ('chapter', 'XXVIII'), ('CHAPTER XXVIII.', 0, 15)),
                     ('heading', ('chapter', 'XXIX'), ('CHAPTER XXIX.', 0, 13)),
                     ('heading', ('chapter', 'XXX'), ('CHAPTER XXX.', 0, 12)),
                     ('heading', ('chapter', 'XXXI'), ('CHAPTER XXXI.', 0, 13)),
                     ('heading', ('chapter', 'XXXII'), ('CHAPTER XXXII.', 0, 14)),
                     ('heading', ('chapter', 'XXXIII'), ('CHAPTER XXXIII.', 0, 15)),
                     ('heading', ('chapter', 'XXXIV'), ('CHAPTER XXXIV.', 0, 14)),
                     ('heading', ('chapter', 'XXXV'), ('CHAPTER XXXV.', 0, 13)),
                     ('heading', ('chapter', 'XXXVI'), ('CHAPTER XXXVI.', 0, 14)),
                     ('heading', ('chapter', 'XXXVII'), ('CHAPTER XXXVII.', 0, 15)),
                     ('footnote',
                      223,
                      ("[223] To fight with each other.--See Liddell and Scott's Lexicon, s. v.\nἀλληλομάχος.",
                       0,
                       84)),
                     ('footnote', 224, ('[224] A bracket, or two year old stag.', 0, 38)),
                     ('footnote', 225, ('[225] Perhaps Aconite.', 0, 22)),
                     ('footnote', 226, ('[226] Spax lacerticida.--_Schneider._', 0, 37)),
                     ('footnote', 227, ('[227] Probably a Zoophyte, Alcyonia.', 0, 36)),
                     ('footnote',
                      228,
                      ('[228] This should probably be read "the bees only cease from their work\n'
                       'for forty days during the winter solstice."',
                       0,
                       115)),
                     ('footnote_marker',
                      223,
                      (' all birds the swans are most disposed to devour[223] each other.\n'
                       '\n'
                       '[223] To fight with each other.--S',
                       48,
                       5)),
                     ('footnote_marker',
                      224,
                      ('ent in their means\n'
                       'of defence. An Achaïnian stag[224] has been taken with a considerable\n'
                       'quantity of ',
                       48,
                       5)),
                     ('footnote_marker',
                      225,
                      ('en it has eaten the poison\n'
                       'called pardalianches,[225] seeks for human ordure, for this relieves\n'
                       'it. T',
                       48,
                       5)),
                     ('footnote_marker',
                      226,
                      (' marjoram, and many persons have\n'
                       'seen the locust[226] settle upon the neck of serpents with which it\n',
                       48,
                       5)),
                     ('footnote_marker',
                      227,
                      ('es the marine balls which\n'
                       'are called halosachnæ,[227] except in colour, for they are red; in\n'
                       'form it ',
                       48,
                       5)),
                     ('footnote_marker',
                      228,
                      ('progeny of the bees only cease from reproduction[228] for about\n'
                       'forty days after the winter solstice.',
                       48,
                       5)),
                     ('section_number',
                      1,
                      ('BOOK THE NINTH.\n\n\nCHAPTER I.\n\n1. The dispositions of obscure and short-lived anim',
                       30,
                       3)),
                     ('section_number',
                      2,
                      ('sh the\n'
                       'difference of sounds but also of signs.\n'
                       '\n'
                       '2. And in all animals in which there is a distincti',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('h braver and more capable of enduring fatigue.\n'
                       '\n'
                       '3. The females of all animals are less violent in t',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('\n'
                       'conspicuous in mankind than in other animals.\n'
                       '\n'
                       '4. Wherefore women are more compassionate and more ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('er\n'
                       'escape if the male is struck.\n'
                       '\n'
                       '\n'
                       'CHAPTER II.\n'
                       '\n'
                       '1. Animals often fight with each other, particularl',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('r, and their agreements peace with each other.\n'
                       '\n'
                       '2. When supplied with plenty of food, animals that ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' other\n'
                       'countries and in their different parts.\n'
                       '\n'
                       '3. The eagle and the dragon are enemies, for the ea',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('lers use it in hunting for all kinds of birds.\n'
                       '\n'
                       '4. The presbys contends with the weasel and crow, f',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' the calaris, from whence their enmity\n'
                       'arises.\n'
                       '\n'
                       '5. The gecko and the spider are enemies, for the ge',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('s, attacks and inflicts wounds with its\n'
                       'claws.\n'
                       '\n'
                       '6. The raven is an enemy to the bull and ass, for i',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('cause it is carnivorous, is a foe to them\n'
                       'all.\n'
                       '\n'
                       '7. The anthus is the enemy of the horse, for it dri',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('m eating, by\n'
                       'making its way into its nostrils.\n'
                       '\n'
                       '8. There are three kinds of heron, the black, the w',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('he night, and the\n'
                       'lark, which steals its eggs.\n'
                       '\n'
                       '9. The serpent is an enemy to the weasel and the ho',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ("iddell and Scott's Lexicon, s. v.\n"
                       'ἀλληλομάχος.\n'
                       '\n'
                       '10. Some animals are always ready to attack each oth',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('ve in holes; and the blackbird and the turtle.\n'
                       '\n'
                       '11. The lion and jackal are foes, for both are carni',
                       48,
                       4)),
                     ('section_number',
                      12,
                      (' feet upon them, stretches them on the ground.\n'
                       '\n'
                       '12. Elephant-hunting is conducted in the following w',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('\n'
                       'of food, and the mode of life.\n'
                       '\n'
                       '\n'
                       'CHAPTER III.\n'
                       '\n'
                       '1. Some fish are gregarious and friendly together, ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' others in the season of\n'
                       'depositing their ova.\n'
                       '\n'
                       '2. The labrax and cestreus, though most hostile, wi',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('uch concerning marine creatures.\n'
                       '\n'
                       '\n'
                       'CHAPTER IV.\n'
                       '\n'
                       '1. It has been already observed, that the dispositi',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('arry off the males, when the rest will follow.\n'
                       '\n'
                       '2. If a person takes any of the goats by the beard ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('turn\n'
                       'their backs upon each other.\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       '1. Cows pasture in herds, and in companies, and if ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' they soon die\n'
                       'for want of milk.\n'
                       '\n'
                       '\n'
                       'CHAPTER VI.\n'
                       '\n'
                       '1. Of all wild quadrupeds, the deer appears to be o',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('conceals it as if it had some medicinal power.\n'
                       '\n'
                       '2. When a year old they have no horns, but only a c',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ut all the increase of\n'
                       'their horns is upwards.\n'
                       '\n'
                       '3. They cast their horns every year about the month',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('duced.\n'
                       '\n'
                       '[224] A bracket, or two year old stag.\n'
                       '\n'
                       '4. When the stags are bitten by the phalangium or a',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('as it may be if they hang down.\n'
                       '\n'
                       '\n'
                       'CHAPTER VII.\n'
                       '\n'
                       '1. When bears are in flight, they drive their cubs ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' assists in working\n'
                       'the arrow from their body.\n'
                       '\n'
                       '2. And dogs, when they are ill, provide themselves ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ear, it catches\n'
                       'hinds.\n'
                       '\n'
                       '[225] Perhaps Aconite.\n'
                       '\n'
                       '3. The Egyptian ichneumons, when they see the serpe',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('um, and when this was done, the\n'
                       'tortoise died.\n'
                       '\n'
                       '4. The weasel eats the herb rue before it attacks a',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('nimals.\n'
                       '\n'
                       '[226] Spax lacerticida.--_Schneider._\n'
                       '\n'
                       '5. Observations have been frequently made on the in',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('t is\n'
                       'administered in shavings.\n'
                       '\n'
                       '\n'
                       'CHAPTER VIII.\n'
                       '\n'
                       '1. Many animals in their mode of life appear to imi',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('o as to\n'
                       'eject their excrement out of the nest.\n'
                       '\n'
                       '2. There are some observations which may be made on',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ve the nest, the\n'
                       'male copulates with them all.\n'
                       '\n'
                       '3. In this manner they have usually a great affecti',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('inguished, except by their\n'
                       'internal structure.\n'
                       '\n'
                       '4. The phatta is long-lived, they have been known t',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('nd the\n'
                       'turtle always build in the same places.\n'
                       '\n'
                       '5. On the whole, males also live longer than female',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('nd in cold places during\n'
                       'winter.\n'
                       '\n'
                       '\n'
                       'CHAPTER IX.\n'
                       '\n'
                       '1. The heavy birds do not make nests, for it does n',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ung under their wings,\n'
                       'like the domestic fowl.\n'
                       '\n'
                       '2. They do not lay and incubate in the same place, ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' them until they are\n'
                       'drawn away from the nest.\n'
                       '\n'
                       '3. When the hen has escaped for incubation, the coc',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('se with wild ones, and strike and\n'
                       'insult them.\n'
                       '\n'
                       '4. The leader of the wild partridges attacks the pa',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('but also utters a shrill\n'
                       'cry and other sounds.\n'
                       '\n'
                       '5. And it often happens, when the hen is sitting, t',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('and often perch\n'
                       'upon their heads.\n'
                       '\n'
                       '\n'
                       'CHAPTER X.\n'
                       '\n'
                       '1. This is the mode of the sexual intercourse of th',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' do not perch upon trees, but upon\n'
                       'the ground.\n'
                       '\n'
                       '2. The woodpecker does not settle upon the ground, ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('sh when they open their valves.\n'
                       '\n'
                       '\n'
                       'CHAPTER XII.\n'
                       '\n'
                       '1. The habitations of wild birds are contrived with',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('during the night, and escapes in the day time.\n'
                       '\n'
                       '2. The hawk also builds in precipitous places; and ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('tries. It produces one egg or two at the most.\n'
                       '\n'
                       '3. Some birds dwell in mountains and in woods, as t',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('that it fights with the eagle.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIII.\n'
                       '\n'
                       '1. There are some which live near the sea, as the c',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('hrum of ground. This bird is less than a hawk.\n'
                       '\n'
                       '2. The swan also is web-footed, and lives in ponds ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ng, and\n'
                       'have afterwards seen some of them die.\n'
                       '\n'
                       '3. The cymindis is seldom seen, for it inhabits mou',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hting. The crane lays two eggs.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIV.\n'
                       '\n'
                       '1. The jay changes its voice frequently, for it utt',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('d digs as much as four\n'
                       'cubits into the ground.\n'
                       '\n'
                       '2. The bird called chloris from being yellow beneat',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('innamon from the other material.\n'
                       '\n'
                       '\n'
                       'CHAPTER XV.\n'
                       '\n'
                       '1. The halcyon is not much larger than a sparrow; i',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' Probably a Zoophyte, Alcyonia.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVI.\n'
                       '\n'
                       '1. The hoopoe generally makes its nest of human ord',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('\n'
                       'its flight is difficult, and its colours bad.\n'
                       '\n'
                       '2. The elea, like some other birds, has an excellen',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('arshes. It\n'
                       'is a small bird, with a good voice.\n'
                       '\n'
                       '3. The bird called gnaphalus has a sweet voice, its',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ely found in places where there are no\n'
                       'houses.\n'
                       '\n'
                       '4. The disposition of the crex is pugnacious, but i',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('dness, and obtains its food by striking trees.\n'
                       '\n'
                       '5. The little owl feeds during the night, and is ra',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ad, but it has a shrill voice.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVII.\n'
                       '\n'
                       '1. Among the herons, as it was before observed, the',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' Its name indicates its very\n'
                       'idle disposition.\n'
                       '\n'
                       '2. The herons live in this manner. The bird called ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('ich lives upon the same food.\n'
                       '\n'
                       '\n'
                       'CHAPTER XVIII.\n'
                       '\n'
                       '1. There are two kinds of cottyphus. The one is bla',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('s. It has not a\n'
                       'dark beak, like the blackbird.\n'
                       '\n'
                       '2. Of thrushes there are three forms. The one is ca',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('s smaller than the others and less\n'
                       'variegated.\n'
                       '\n'
                       '3. There is a certain bird living on rocks, which i',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('semble those of the\n'
                       'woodpecker.\n'
                       '\n'
                       '\n'
                       'CHAPTER XIX.\n'
                       '\n'
                       '1. The oriole is entirely of a yellowish green. Thi',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ngs weak; it is generally\n'
                       'captured by the owl.\n'
                       '\n'
                       '2. There is another bird, called the pardalus, whic',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e, and neither migrate nor conceal themselves.\n'
                       '\n'
                       '3. Of the jackdaw there are three kinds, one called',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('kdaw in Lydia and Phrygia which is web-footed.\n'
                       '\n'
                       '4. Of the lark there are two kinds. One dwells on t',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('r bird, and has no crest. It is used for\n'
                       'food.\n'
                       '\n'
                       '5. The ascalopas is generally taken in enclosed gar',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('riegated, and is of the size of the\n'
                       'blackbird.\n'
                       '\n'
                       '6. There are two kinds of ibis in Egypt; the white ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' in Pelusium, but not in other parts of Egypt.\n'
                       '\n'
                       '7. One kind of scops, called brown owl, is seen thr',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('st wind blows. This is\n'
                       'manifest.\n'
                       '\n'
                       '\n'
                       'CHAPTER XX.\n'
                       '\n'
                       '1. The cuckoo, as it has been already observed, mak',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ects\n'
                       'the other young birds, which thus perish.\n'
                       '\n'
                       '2. Others say that the mother bird kills them, and ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('bird, kills\n'
                       'those that are brought up with it.\n'
                       '\n'
                       '3. The cuckoo appears to act prudently in thus depo',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('birds, it flies away from them.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXI.\n'
                       '\n'
                       '1. That the swift, which some persons call cypsellu',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('averns, so that it avoids both beasts and\n'
                       'men.\n'
                       '\n'
                       '2. The goatsucker, as it is called, is a mountain b',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' quick sighted\n'
                       'by day, but sees well at night.\n'
                       '\n'
                       '3. The ravens in small districts, and where they ha',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('communication with each other.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXII.\n'
                       '\n'
                       '1. There are several kinds of eagles. One which is ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('s kind Homer speaks at the departure of Priam.\n'
                       '\n'
                       '2. There is another kind, which is black. It is sma',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('s; it is always\n'
                       'hungry, and screams and cries.\n'
                       '\n'
                       '3. There is another kind of eagle called sea eagle,',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' it is seldom seen, like that called\n'
                       'cymindis.\n'
                       '\n'
                       '4. The time for the activity of the eagle, and for ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('es they have no place from whence to bring it.\n'
                       '\n'
                       '5. If they find anyone attempting to take their nes',
                       48,
                       3)),
                     ('section_number',
                      6,
                      (' they\n'
                       'will suffer no others to live near them.\n'
                       '\n'
                       '6. They do not hunt their prey near their nests, bu',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('en say that the eagle is\n'
                       'the only divine bird.\n'
                       '\n'
                       '7. All birds with crooked claws avoid sitting upon ',
                       48,
                       3)),
                     ('section_number',
                      8,
                      (' continuance of their nests in the same\n'
                       'place.\n'
                       '\n'
                       '8. In Scythia there is a kind of bird as large as a',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('th its wings, like the eagle.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIII.\n'
                       '\n'
                       '1. The owl and nycticorax, and the other birds whic',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ds, and beetles, and such other small animals.\n'
                       '\n'
                       '2. The bird called asprey produces many young, is o',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ne is dim-sighted, and its eyes are\n'
                       'imperfect.\n'
                       '\n'
                       '3. The sea-eagle is very quick-sighted, and compels',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('ive it away by sprinkling it\n'
                       'with their wings.\n'
                       '\n'
                       '4. The petrels are taken with foam, for they devour',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' of seaweed, and they are fat.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIV.\n'
                       '\n'
                       '1. The buzzard is the strongest of the hawks; next ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('rds live very easily, and fly near the ground.\n'
                       '\n'
                       '2. Some persons say that there are no less than ten',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('ut will endeavour to attack it when in flight.\n'
                       '\n'
                       '3. They say that the pigeons can distinguish each o',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('round, they do not remain still, but\n'
                       'fly away.\n'
                       '\n'
                       '4. In the city of Thrace, formerly called Cedropoli',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('f the birds,\n'
                       'and the hawks come and take them.\n'
                       '\n'
                       '5. On the Palus Mœotis, they say that wolves are ac',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (', then, is the nature of birds.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXV.\n'
                       '\n'
                       '1. Marine animals also have many artful ways of pro',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' it brings the fish within reach\n'
                       'of its mouth.\n'
                       '\n'
                       '2. The narce stupefies any fish it may wish to mast',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('e also has plainly caused stupefaction in men.\n'
                       '\n'
                       '3. The onus, batus, psetta, and rhine also bury the',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('where there are snails, for\n'
                       'they eat them all.\n'
                       '\n'
                       '4. The marine-serpent, in colour and in the form of',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('e body, like the creatures called\n'
                       'sea-nettles.\n'
                       '\n'
                       '5. The fish called alopex, when one of them has swa',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('hem have been seen to be repulsed\n'
                       'with wounds.\n'
                       '\n'
                       '6. Among river fish the male glanis is very careful',
                       48,
                       3)),
                     ('section_number',
                      7,
                      (' hard teeth it will bite and\n'
                       'destroy the hook.\n'
                       '\n'
                       '7. All creatures with fins, and stationary animals,',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('purpura and its congeners advance very slowly.\n'
                       '\n'
                       '8. All the fish except the cobius leave the Pyrrhic',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('rcourse, they are often taken united together.\n'
                       '\n'
                       '9. The sepia is the most cunning of the malacia, an',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('ng stone. It does the same thing when alarmed.\n'
                       '\n'
                       '10. Some persons say that the sepia has power to do ',
                       48,
                       4)),
                     ('section_number',
                      11,
                      (' mucus, and are not able to pursue their prey.\n'
                       '\n'
                       '11. The males become hard and shining. This appears ',
                       48,
                       4)),
                     ('section_number',
                      12,
                      (', but its neck,\n'
                       'if pressed, becomes very weak.\n'
                       '\n'
                       '12. This is the nature of the malacia. They say that',
                       48,
                       4)),
                     ('section_number',
                      1,
                      ('e when taken\n'
                       'out of its shell.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVI.\n'
                       '\n'
                       '1. The most laborious of all insects, if compared w',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('k\n'
                       'even in the night when there is a full moon.\n'
                       '\n'
                       '2. There are many kinds of spiders and phalangia. O',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (', either do not bite at all, or very slightly.\n'
                       '\n'
                       '3. There is another kind of those called wolves. On',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('d kind makes a small inferior web among trees.\n'
                       '\n'
                       '4. There is another third kind, which is very skilf',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (', and in\n'
                       'the first place mends her broken web.\n'
                       '\n'
                       '5. If anything in the meanwhile has fallen into the',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('es the prey. The\n'
                       'male only enjoys it with her.\n'
                       '\n'
                       '6. There are two kinds of graceful spiders that spi',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('itself in a small superior chamber of the web.\n'
                       '\n'
                       '7. Spiders have the power of emitting their web as ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' the nature of these animals.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVII.\n'
                       '\n'
                       '1. There is a tribe of insects which has not yet re',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('lay up a store, but only hunt\n'
                       'down their prey.\n'
                       '\n'
                       '2. Of the rest of the nine kinds already mentioned ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('carry this upon their legs as they do the wax.\n'
                       '\n'
                       '3. There is great variety in their diligence and mo',
                       48,
                       3)),
                     ('section_number',
                      4,
                      (' for\n'
                       'the drones when there is plenty of honey.\n'
                       '\n'
                       '4. They make the royal cells near their own. These ',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('eatest quantity of wax\n'
                       'contain the most honey.\n'
                       '\n'
                       '5. They spread the substance called mitys at the en',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('to the hive and feast themselves on the honey.\n'
                       '\n'
                       '6. The king bees never leave the hives, either for ',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('e no honey in them, and then they also perish.\n'
                       '\n'
                       '7. The bees collect the wax by climbing actively on',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('s makes them remain a long\n'
                       'while in this tree.\n'
                       '\n'
                       '8. After having done this they produce their young.',
                       48,
                       3)),
                     ('section_number',
                      9,
                      ('e of bees, for which reason they cut them\n'
                       'off.\n'
                       '\n'
                       '9. There are several kinds of bees, as has been alr',
                       48,
                       3)),
                     ('section_number',
                      10,
                      ('e comb, each\n'
                       'form will be elaborated in order.\n'
                       '\n'
                       '10. The long bees make their combs uneven, and the c',
                       48,
                       4)),
                     ('section_number',
                      11,
                      ('they sit, the cells become covered with a web.\n'
                       '\n'
                       '11. The thieves and the drones do not work, but only',
                       48,
                       4)),
                     ('section_number',
                      12,
                      ('ve, and are\n'
                       'often seen sitting upon the hives.\n'
                       '\n'
                       '12. The small bees fight eagerly with the long kind,',
                       48,
                       4)),
                     ('section_number', 13, ('13. ', 0, 4)),
                     ('section_number', 14, ('14. ', 0, 4)),
                     ('section_number', 15, ('15. ', 0, 4)),
                     ('section_number', 16, ('16. ', 0, 4)),
                     ('section_number', 17, ('17. ', 0, 4)),
                     ('section_number', 18, ('18. ', 0, 4)),
                     ('section_number', 19, ('19. ', 0, 4)),
                     ('section_number', 20, ('20. ', 0, 4)),
                     ('section_number', 21, ('21. ', 0, 4)),
                     ('section_number', 22, ('22. ', 0, 4)),
                     ('section_number', 23, ('23. ', 0, 4)),
                     ('section_number', 24, ('24. ', 0, 4)),
                     ('section_number', 25, ('25. ', 0, 4)),
                     ('section_number', 26, ('26. ', 0, 4)),
                     ('section_number',
                      1,
                      ('then, is the nature of bees.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXVIII.\n'
                       '\n'
                       '1. There are two kinds of wasps, of which the wild ',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('en we come to speak of the\n'
                       'more domestic kind.\n'
                       '\n'
                       '2. For there are two kinds of the domestic wasps, t',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('y\n'
                       'observed, but no one has ever seen a worker.\n'
                       '\n'
                       '3. The following is the manner of their reproductio',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('rom the workers, but\n'
                       'remaining quietly within.\n'
                       '\n'
                       '4. Whether the rulers of the previous year, when th',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' and fashions and arranges the internal parts.\n'
                       '\n'
                       '5. There are generally mother wasps in the nests, b',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('r met with eye-witnesses\n'
                       'of this circumstance.\n'
                       '\n'
                       '6. Wasps are more abundant in dry seasons and rough',
                       48,
                       3)),
                     ('section_number',
                      7,
                      ('rger than the offspring of the wasp should\n'
                       'be.\n'
                       '\n'
                       '7. If a person takes hold of the legs of a wasp, an',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' then, is\n'
                       'the nature of wasps.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXIX.\n'
                       '\n'
                       '1. The wild bees do not live by gathering honey fro',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('lso keep in the nest, like\n'
                       'those of the wasps.\n'
                       '\n'
                       '2. The wild bees make their nest under the soil, wh',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' swarm of bees,\n'
                       'or they would divide the nest.\n'
                       '\n'
                       '3. When some of the wild bees wander from the nest,',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('s, wasps, and their congeners.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXXI.\n'
                       '\n'
                       '1. It has been already observed that we can disting',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ws himself upon it\n'
                       'when he comes within reach.\n'
                       '\n'
                       '2. It is, however, true, as they say, that the lion',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('not have happened except by the lapse of time.\n'
                       '\n'
                       '3. There are two kinds of lions. One of these has a',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('f healing is the same as in the bite of a dog.\n'
                       '\n'
                       '4. The jackal is an animal attached to mankind. It ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      (' is smooth; in winter, rough.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXXII.\n'
                       '\n'
                       '1. The bonassus is found in Pæonia, in Mount Messap',
                       48,
                       3)),
                     ('section_number',
                      2,
                      (' They are never either very black or very\n'
                       'red.\n'
                       '\n'
                       '2. Their voice is like that of the ox. Their horns ',
                       48,
                       3)),
                     ('section_number',
                      3,
                      (' is excellent food, and for this it is hunted.\n'
                       '\n'
                       '3. When wounded it retreats, and stays when it can ',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('hrew himself down a precipice.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXXV.\n'
                       '\n'
                       '1. Among marine animals there are many instances re',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ht not be devoured by any other\n'
                       'wild creature.\n'
                       '\n'
                       '2. Some incredible things are also told of their sw',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('to do this without any cause.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXXVI.\n'
                       '\n'
                       '1. As the actions of all animals agree with their d',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('mit themselves to any males that desired them.\n'
                       '\n'
                       '3. Many birds at particular seasons change both the',
                       48,
                       3)),
                     ('section_number',
                      3,
                      ('tself for a\n'
                       'short time, for it lies concealed.\n'
                       '\n'
                       '3. The erithacus, and the bird called phœnicurus, a',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('nd variety of voices at the\n'
                       'season of coition.\n'
                       '\n'
                       '4. The cuckoo also changes its colour, and its voic',
                       48,
                       3)),
                     ('section_number',
                      5,
                      (' and inhabits deserted forests and\n'
                       'mountains."\n'
                       '\n'
                       '5. Some birds dust themselves, and others bathe. So',
                       48,
                       3)),
                     ('section_number',
                      1,
                      ('when they utter their voice.\n'
                       '\n'
                       '\n'
                       'CHAPTER XXXVII.\n'
                       '\n'
                       '1. Animals not only change their forms and disposit',
                       48,
                       3)),
                     ('section_number',
                      2,
                      ('ull grown, these\n'
                       'parts never reach perfection.\n'
                       '\n'
                       '2. The same is the case with the human subject, for',
                       48,
                       3)),
                     ('section_number',
                      8,
                      ('f\n'
                       'already grown, they never become any larger.\n'
                       '\n'
                       '8. If stags are castrated before they are old enoug',
                       48,
                       3)),
                     ('section_number',
                      4,
                      ('till\n'
                       'apparently capable of sexual intercourse.\n'
                       '\n'
                       '4. The capria of the sow is also cut out, so that t',
                       48,
                       3)),
                     ('section_number',
                      5,
                      ('cut\n'
                       'off a portion, and sew up the wound again.\n'
                       '\n'
                       '5. The female camels also are cut when they wish to',
                       48,
                       3)),
                     ('section_number',
                      6,
                      ('ls are longer-bodied than\n'
                       'those not castrated.\n'
                       '\n'
                       '6. All animals that ruminate, derive as much use an',
                       48,
                       3))])],
         'end': ('BOOK THE TENTH.\n\n(ERRONEOUSLY ASCRIBED TO ARISTOTL', 0, 0),
         'trailing': [('spurious_book', ('BOOK THE TENTH.\n\n(ERRONEOUSLY ASCRIBED TO ARISTOTL', 0, 0)),
                      ('appendix', ('APPENDIX.\n\n     ESSAY ON THE LITERARY AND PECUNIAR', 0, 0)),
                      ('index', ('INDEX.\n\n\n  Α.\n\n  Ἄγνος, Vitex agnus castus, a tree', 0, 0)),
                      ('transcriber_corrections',
                       ("TRANSCRIBER'S CORRECTIONS\n\n\n  page   original text", 0, 0))],
         'extra': {'inserted_222': 'plant silphium[222] is found a small serpent',
                   'corrections_222': 'footnote anchor missing          the plant silphium[222]'}}}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(t):
    return hashlib.sha256(t.encode('utf-8') if isinstance(t,str) else t).hexdigest()


def jbytes(obj):
    return (json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8')


def locate(s, spec, lo=0, hi=None):
    literal,delta,size = spec
    p=unique(s,literal,lo,hi)+delta
    require(p>=lo and p+size<=(len(s) if hi is None else hi),'Exact anchor out of region')
    return p,p+size


def check_count(report,label,found,expected):
    require(found==expected,f'{label}: found {found!r}, expected {expected!r}')
    report[label]={'found':found,'expected':expected}


def audit_heading_count(s,n,a,b,expected,counts,uid):
    ms=list(re.compile(CHAPTER_RE[n]).finditer(s,a,b))
    check_count(counts,f'{uid} chapter headings',len(ms),expected)
    check_count(counts,f'{uid} chapter sequence',[m[1] for m in ms], [str(i) for i in range(1,expected+1)] if n==6763 else ROMANS[:expected])
    return [m.span() for m in ms]


def audit_ha_pairing(s,a,b,uid,counts):
    bodies=list(BODY.finditer(s,a,b)); body_spans=[]
    for m in bodies:
        require(s[m.start()-2:m.start()]=='\n\n',f'{uid} footnote not at paragraph start')
        end=s.find('\n\n',m.end(),b)
        require(end>=0,f'{uid} unterminated footnote paragraph')
        require(balanced(s,m.start(),'[',']',end)==m.start()+len(m[0])-1,f'{uid} footnote bracket')
        body_spans.append((m.start(),end,int(m[1])))
    markers=[]
    for m in NOTE.finditer(s,a,b):
        if not any(x<=m.start()<y for x,y,_ in body_spans):
            require(not s[m.start()-1].isspace(),f'{uid} unattached footnote marker {m[0]}')
            require(balanced(s,m.start(),'[',']',b)==m.end(),f'{uid} footnote marker bracket')
            markers.append((m.start(),m.end(),int(m[1])))
    bc=Counter(x[2] for x in body_spans); mc=Counter(x[2] for x in markers)
    require(bc==mc and all(v==1 for v in bc.values()),f'{uid} footnote pairing: bodies-only {list((bc-mc).elements())}; markers-only {list((mc-bc).elements())}; multiplicity {dict(bc)}')
    expected={'ha-1':30,'ha-2':58,'ha-3':10,'ha-4':61,'ha-5':29,'ha-6':26,'ha-7':1,'ha-8':7,'ha-9':6}[uid]
    check_count(counts,f'{uid} footnote pairs',len(bodies),expected)
    first={'ha-1':1,'ha-2':31,'ha-3':89,'ha-4':99,'ha-5':160,'ha-6':189,'ha-7':215,'ha-8':216,'ha-9':223}[uid]
    labels=list(range(first,first+expected))
    check_count(counts,f'{uid} footnote body labels',[r[2] for r in body_spans],labels)
    check_count(counts,f'{uid} footnote marker labels',[r[2] for r in markers],labels)
    return body_spans,markers


def audit_sections(s,a,b,uid):
    rows=[]
    for m in SECTION.finditer(s,a,b):
        require(s[m.start()-2:m.start()]=='\n\n',f'{uid} mid-paragraph section number {m[0]!r} at LF {s.count(chr(10),0,m.start())+1}')
        rows.append((m.start(),m.end(),int(m[1])))
    return rows


def placement(s,m):
    x,y=m.span(); before=s[x-1]; after=s[y]; marker=m[0]
    require(not (before==' ' and s[x-2:x]=='  ') and not (after==' ' and s[y:y+2]=='  '),f'Unapproved adjacent spaces at {marker}')
    if marker in EXCEPTIONS:
        pre,post=EXCEPTIONS[marker]
        p=unique(s,pre)
        require(p<=x<y<=p+len(pre),'Named placement exact context '+marker)
    if before==' ' and after==' ': return x,y+1,(before,after)
    if before==' ' and after=='\n': return x-1,y,(before,after)
    if before=='\n' and after==' ': return x,y+1,(before,after)
    if marker=='[1257b]' and before==after=='\n': return x,y+1,(before,after)
    if marker=='[1269a]' and before==' ' and after=='.': return x-1,y,(before,after)
    if marker=='[1329a]' and before=='-' and after==' ': return x,y+1,(before,after)
    raise ValueError(f'Unapproved Bekker placement {marker}: {before!r}/{after!r}')


def audit_bekker_source(s,a,b,counts):
    ms=list(BEKKER.finditer(s))
    check_count(counts,'Politics source Bekker markers',len(ms),161)
    require(all(a<=m.start()<m.end()<=b for m in ms),'Bekker marker outside kept region')
    classified=[placement(s,m) for m in ms]
    require(Counter(x[2] for x in classified)==PLACEMENTS,'Politics placement inventory changed')
    check_count(counts,'Politics malformed marker',sum(m[0]=='[I259b]' for m in ms),1)
    return [(x,y,m[0],m[0].strip('[]').replace('Bekker ','').replace('I','1')) for m,(x,y,_) in zip(ms,classified)]


def audit_poetics_labels(text,counts):
    for name,p,expected,line_expected in [('Arabic',r'\(\d+\)',76,11),('Roman',r'(?<![A-Za-z])(?:III|II|I)\. ',10,10)]:
        ms=list(re.finditer(p,text))
        check_count(counts,f'Poetics {name} labels',len(ms),expected)
        check_count(counts,f'Poetics {name} labels at line start',sum(m.start()==0 or text[m.start()-1]=='\n' for m in ms),line_expected)
        dist=dict(sorted(Counter(m[0].rstrip() for m in ms).items()))
        expected_dist={'(1)':19,'(2)':19,'(3)':14,'(4)':8,'(5)':6,'(6)':5,'(7)':3,'(8)':2} if name=='Arabic' else {'I.':4,'II.':4,'III.':2}
        check_count(counts,f'Poetics {name} label distribution',dist,expected_dist)


def audit_clean(n,text):
    terms=list(dict.fromkeys(CONTAMINATION_TERMS+[term for cat,terms in CATEGORY_TERMS.items() if cat!='edition_note' or n==6762 for term in terms]))
    hits=contamination(text,terms)
    require(not hits,f'pg{n} contamination: {hits}')
    require(not NOTE.search(text),f'pg{n} numeric note marker survives')
    require(not re.search(CHAPTER_RE[n],text),f'pg{n} chapter heading survives')
    if n in BOOK_RE:
        require(not re.search(BOOK_RE[n],text),f'pg{n} book heading survives')
    if n==6762:
        require(not re.search(r'\[[1I]\d{3}[ab]\]',text),'Politics Bekker contamination')
        require(not re.search(r'\[[1I]?\d{3,4}[ab]?\]',text),'Politics broader Bekker contamination')
        require(not contamination(text,['tr.:','***']),'Politics edition note contamination')
    if n==6763:
        require('[' not in text and '{' not in text,'Poetics bracket contamination')
    if n==59058:
        require(not SECTION.search(text),'History section number survives')


def require_author_prose(text, n, uid):
    # Stage 1 structural sections must contain prose after heading removal.
    prose=re.sub(CHAPTER_RE[n],'',text)
    if n in BOOK_RE: prose=re.sub(BOOK_RE[n],'',prose)
    require(any(c.isalpha() for c in prose),f'No author prose: {uid}')


def audit_reconstruction(expected,actual,label):
    nonspace=lambda t: ''.join(c for c in t if not c.isspace())
    require(nonspace(expected)==nonspace(actual),f'{label} exact non-whitespace reconstruction')


def audit_unnumbered_openings(zero,counts):
    check_count(counts,'History unnumbered openings',len(zero),7)
    require([r['unit']+':'+r['chapter'] for r in zero]==['ha-5:XXVIII','ha-7:X','ha-7:XI','ha-9:XI','ha-9:XXX','ha-9:XXXIII','ha-9:XXXIV'],'History unnumbered opening inventory')


def check_conservation(original,kept,stripped,label):
    require(original==kept+stripped,f'Conservation failure {label}: {original} != {kept} + {stripped}')
    return {'original':original,'kept':kept,'stripped':stripped,'difference':original-kept-stripped}


def audit_e1_e3(texts,counts):
    extra=INVENTORY[8438]['extra']; out=[]
    for key,uid,description in [('E1','eth-05','Authorised retention; Aristotle quoting the Rhadamanthian rule.'),('E2','eth-05',"editorial brackets retained; words Aristotle's"),('E3','eth-07','Authorised Book VII pleasure and pain passage.')]:
        value=extra[key]; text=texts[uid]
        require(sha(value)==E_SHA[key],f'{key} frozen passage hash')
        require(text.count(value)==1,f'{key} exact retained passage guard')
        start=unique(text,value); end=start+len(value)
        require(sha(text[start:end])==E_SHA[key],f'{key} kept passage SHA-256')
        if key=='E3':
            require(value.startswith('To consider the subject of Pleasure and Pain') and value.endswith('We have yet to speak of Friendship.') and not text[end:].strip(),'E3 exact boundaries guard')
            check_count(counts,'E3 words',len(value.split()),2695)
        out.append({'id':key,'unit':uid,'description':description,'sha256':sha(value),'word_count':len(value.split()),'clean_offsets':[start,end],'text':value if key!='E3' else None})
    return out


def audit_bekker_locators(expected,rows,units,source):
    require(len(rows)==161,'Bekker locator count')
    require(len({r['source_offsets'][0] for r in rows})==161,'Bekker locator uniqueness')
    require(sum(r['exact_marker']=='[I259b]' and r['value']=='1259b' for r in rows)==1,'Bekker metadata correction count')
    require([(r['source_offsets'][0],r['source_offsets'][1],r['exact_marker'],r['value']) for r in rows]==expected,'Bekker locator inventory mismatch')
    for row in rows:
        u=units[row['unit']]; start,end=u['source_offsets']; a,b=row['source_offsets']
        require(start<=a<b<=end,'Bekker source offset outside unit')
        x,y=row['marker_source_offsets'];require(a<=x<y<=b and source[x:y]==row['exact_marker'],'Bekker exact marker offset mismatch')
        p=row['clean_offset']
        require(type(p) is int and 0<=p<=len(u['_text']),'Bekker clean offset out of range')
        # Independent offset computation: count retained characters before the marker, then trim.
        strips=u['_strips']; prefix=''.join(source[x:y] for x,y in gaps(start,a,[(x,min(y,a)) for x,y,_ in strips if x<a]))
        want=max(0,len(prefix)-u['_leading'])
        require(p==min(want,len(u['_text'])),'Bekker clean offset mapping mismatch')
        require(row['ledger_index']==next((i for i,(x,y,r) in enumerate(u['_whole_ledger']) if (x,y)==(a,b) and r['category']=='bekker_marker'),None),'Bekker ledger reference mismatch')
    for ex, (before,after) in EXCEPTIONS.items():
        start=unique(source,before)
        row=next(r for r in rows if r['exact_marker']==ex)
        u=units[row['unit']]; a,b=u['source_offsets']
        p=clean_offset(a,start,u['_strips'],u['_leading'],len(u['_text']))
        require(u['_text'][p:p+len(after)]==after,'Bekker named after assertion '+ex)


def audit_section_locators(tokens,units,source):
    actual=[r for r in tokens if r['source_offsets'] is not None]
    require(len(actual)==962,'History section locator count')
    require(len({r['source_offsets'][0] for r in actual})==962,'History section locator uniqueness')
    for row in actual:
        u=units[row['unit']]; a,b=u['source_offsets']; x,y=row['source_offsets']; p=row['clean_offset']
        require(a<=x<y<=b and source[x:y]==f"{row['value']}. ",'History section locator source label')
        require(0<=p<=len(u['_text']),'History section locator offset out of range')
        strips=u['_strips']; prefix=''.join(source[j:k] for j,k in gaps(a,x,[(j,min(k,x)) for j,k,_ in strips if j<x]))
        require(p==min(len(u['_text']),max(0,len(prefix)-u['_leading'])),'History section locator clean offset mismatch')
        li=row['ledger_index']; q,z,rec=u['_whole_ledger'][li]
        require((q,z)==(x,y) and rec['category']=='section_number','History section locator ledger mismatch')


def gaps(a,b,spans):
    p=a
    for x,y in spans:
        if y<=a or x>=b: continue
        require(a<=x<y<=b and p<=x,'Rendering overlap or cross-unit strip')
        if p<x: yield p,x
        p=y
    if p<b: yield p,b


def render(s,a,b,strips):
    raw=''.join(s[x:y] for x,y in gaps(a,b,[(x,y) for x,y,_ in strips]))
    leading=len(raw)-len(raw.lstrip())
    return raw.strip(),leading


def clean_offset(a,x,strips,leading,size):
    removed=sum(max(0,min(y,x)-max(z,a)) for z,y,_ in strips if z<x and y>a)
    return min(size,max(0,x-a-removed-leading))


def ethics_notes(s,body_end,env_end,units,counts,pending):
    tail=s[body_end:env_end]; hs=list(re.finditer(r'(?m)^BOOK ([IVX]+)$',tail)); expected=INVENTORY[8438]['extra']['note_inventory']
    check_count(counts,'Ethics excluded note book headings',[m[1] for m in hs],list(expected))
    out=[]
    for i,h in enumerate(hs):
        p=tail[h.end():hs[i+1].start() if i+1<len(hs) else len(tail)]; labs=[int(m[1]) for m in NOTE.finditer(p)]
        check_count(counts,'Ethics excluded note labels Book '+h[1],labs,expected[h[1]])
        uid=f'eth-{ROMANS.index(h[1])+1:02}'; marker_labels=[r['value'] for _,_,r in units[uid]['_strips'] if r['category']=='note_marker']
        require(len(marker_labels)==len(set(marker_labels)) and len(labs)==len(set(labs)),'Ethics duplicate note labels')
        missing_marker=sorted(set(labs)-set(marker_labels)); missing_body=sorted(set(marker_labels)-set(labs))
        row={'unit':uid,'markers':marker_labels,'note_labels':labs,'missing_inline_labels':missing_marker,'missing_note_labels':missing_body}
        out.append(row)
        for number in missing_marker+missing_body:
            # Entire note section is already excluded; no source-text repair is authorised or needed.
            if number in missing_marker:
                m=next(m for m in NOTE.finditer(p) if int(m[1])==number)
                context=p[max(0,m.start()-40):m.end()+110]
                q=body_end+h.end()+m.start()
            else:
                u=units[uid]; q=next(x for x,y,r in u['_strips'] if r['category']=='note_marker' and r['value']==number)
                context=s[max(0,q-60):q+70]
            pending.append({'source':'pg8438.txt','unit':uid,'kind':'missing inline note anchor' if number in missing_marker else 'missing numbered note label in excluded notes','label':number,'lf_line':s.count(chr(10),0,q)+1,'context':context,'status':'PENDING; no repair; existing note exclusions unchanged'})
    return out


def audit_category_counts(n,cat_counts,counts):
    for cat,expected in EXPECTED[n].items(): check_count(counts,cat+' spans',cat_counts[cat],expected)


def audit_ethics_brackets(s,a,b,ledger):
    rows=[]
    for left,right in [('(',')'),('[',']')]:
        stack=[]; spans=[]
        for p in range(a,b):
            if s[p]==left: stack.append(p)
            elif s[p]==right:
                require(stack,f'Ethics unmatched closing {right} LF {ledger.line(p)}')
                x=stack.pop()
                if '\n\n' in s[x:p+1]:
                    require(balanced(s,x,left,right,b)==p+1,'Ethics bracket scan disagreement')
                    spans.append((x,p+1))
        require(not stack,f'Ethics unmatched opening {left}')
        require(len(spans)==1,f'Ethics cross-paragraph {left} inventory count {len(spans)}')
        x,y=spans[0]; exact=INVENTORY[8438]['extra']['E1' if left=='(' else 'E2']
        require(s[x:y] in exact,'Unauthorised cross-paragraph Ethics passage')
        rows.append({'delimiters':left+right,'unmatched_open':0,'unmatched_close':0,'cross_blank_line':1,'lf_range':[ledger.line(x),ledger.line(y-1)],'text':s[x:y],'kept':True})
    return {'id':'E1-E2 bracket survey','rows':rows}


def process(n,s):
    begin,end=envelope(s); require(begin<end,'Envelope order')
    start_literal, end_literal=ENVELOPES[n]
    require(unique(s,start_literal)+len(start_literal)==begin and unique(s,end_literal)==end,'Exact Gutenberg envelope markers')
    d=INVENTORY[n]; counts={}; ledger=Ledger(s); units={}; pending=[]; heading_inventory=[]; tokens=[]; authorisations=[]
    bounds=[locate(s,spec)[0] for _,spec,_ in d['units']]
    if n==6763:
        prose_end=unique(s,d['extra']['end_text'],bounds[0],end)+len(d['extra']['end_text'])
        require(not s[prose_end:end].strip(),'Poetics nonwhitespace after authorised end')
        body_end=end  # the remaining envelope characters are only whitespace, trimmed on rendering
    else: body_end=locate(s,d['end'])[0]
    require(begin<bounds[0]<body_end<=end and bounds==sorted(set(bounds)),'Invalid source unit order')
    check_count(counts,'unit count',len(bounds),{8438:10,6762:8,6763:1,59058:9}[n])
    if n in BOOK_RE:
        scope_end=body_end
        actual=list(re.compile(BOOK_RE[n]).finditer(s,bounds[0],scope_end))
        check_count(counts,'book heading count',len(actual),len(bounds))
        require([m.start() for m in actual]==bounds,'Book heading offsets')
    else: check_count(counts,'book heading count',0,0)
    def add(a,b,cat,value=None,anchor=None,uid=None):
        ledger.add(a,b,cat); r=ledger.entries[-1][2]
        r.update(source=f'pg{n}.txt',source_offsets=[a,b],sha256=sha(s[a:b]),value=value,unit=uid)
        if anchor: r['exact_anchor_sha256']=sha(anchor[0])
        return ledger.entries[-1]
    title=FRONT_TITLES[n]
    title_start=unique(s,title,begin,bounds[0])
    require(not s[title_start+len(title):bounds[0]].strip(),'Unexpected prose between front title and body')
    add(0,begin,'gutenberg_header')
    add(begin,bounds[0],'front_matter')
    if n==6762:
        expected_bekker=audit_bekker_source(s,bounds[0],body_end,counts)
        unique(s,'every society Ed. is')
        unique(s,'[***tr.: text is unintelligible here***]')
        counts['Politics Bekker placement inventory']={str(k):{'found':v,'expected':PLACEMENTS[k]} for k,v in Counter(placement(s,m)[2] for m in BEKKER.finditer(s)).items()}
    for i,((uid,_,rows),a,b) in enumerate(zip(d['units'],bounds,bounds[1:]+[body_end])):
        # The known translator appendix in Ethics VI is outside the author's chapter scope.
        local_end=unique(s,'\nAPPENDIX\n',a,b)+1 if n==8438 and i==5 else b
        chapter_spans=audit_heading_count(s,n,a,local_end,CHAPTER_COUNTS[n][i],counts,uid)
        if n==59058:
            bodies,markers=audit_ha_pairing(s,a,b,uid,counts); sections=audit_sections(s,a,b,uid)
        strips=[]
        for category,value,spec in rows:
            x,y=locate(s,spec,a,b)
            require(s[x:y]==spec[0][spec[1]:spec[1]+spec[2]],f'Frozen strip mismatch {uid} {category}')
            strips.append(add(x,y,category,value,spec,uid))
        strips.sort(key=lambda x:x[0]); require(all(x[1]<=y[0] for x,y in zip(strips,strips[1:])),f'{uid} overlapping strips')
        actual_ch=[(x,y) for x,y,r in strips if r['category']=='heading' and r['value'][0]=='chapter']
        require(actual_ch==chapter_spans,f'{uid} exact chapter inventory mismatch')
        if n==8438:
            actual=[(x,y,r['value']) for x,y,r in strips if r['category']=='note_marker']
            expected=[(m.start(),m.end(),int(m[1])) for m in NOTE.finditer(s,a,local_end)]
            require(actual==expected,f'{uid} note marker inventory mismatch')
            expected_labels=list(range(1,({0:45,1:24,2:24,3:0,4:30,5:58,6:20,7:9,8:2,9:17}[i])+1))
            if i==0: expected_labels.remove(4)  # PENDING: no inline [4], excluded notes contain it
            check_count(counts,f'{uid} note marker sequence',[v for _,_,v in actual],expected_labels)
            for x,y,_ in actual:
                require(not s[x-1].isspace(),f'{uid} unattached note marker')
                require(balanced(s,x,'[',']',b)==y,f'{uid} note bracket mismatch')
            if i==4:
                x=unique(s,'[Illustration]',a,b); require(balanced(s,x,'[',']',b)==x+len('[Illustration]'),'Illustration bracket')
            if i==6:
                h=d['extra']['E3_heading']; x=unique(s,h);require(a<=x<x+len(h)<=b,'E3 heading outside eth-07')
                require(any((q,z)==(x,x+len(h)) and r['category']=='edition_heading' for q,z,r in strips),'E3 exact combined heading')
        if n==59058:
            for cat,expected in [('footnote',bodies),('footnote_marker',markers),('section_number',sections)]:
                require([(x,y,r['value']) for x,y,r in strips if r['category']==cat]==expected,f'{uid} {cat} exact inventory mismatch')
        text,leading=render(s,a,b,strips)
        require_author_prose(text,n,uid); audit_clean(n,text)
        unit={'unit_id':uid,'work':WORKS[n],'book':None if n==6763 else ROMANS[i], 'source':n,'source_sha256':SOURCES[n],'source_offsets':[a,b],'raw_lf_range':[ledger.line(a),ledger.line(b-1)],'word_count':len(text.split()),'clean_sha256':sha(text+'\n'),'non_whitespace_chars':nc(text),'chapters':[],'locator_tokens':[], '_text':text,'_leading':leading,'_strips':strips}
        units[uid]=unit
        current_chapter=None
        for x,y,r in strips:
            cat=r['category']; value=r['value']; pos=clean_offset(a,x,strips,leading,len(text))
            if cat=='heading':
                kind,label=value; h={'unit_id':uid,'kind':kind,'value':label,'text':s[x:y],'lf_line':ledger.line(x),'source_offsets':[x,y],'clean_offset':pos,'retained':False}; heading_inventory.append(h)
                if kind=='chapter':
                    current_chapter=label
                    unit['chapters'].append({'chapter':label,'source_offset':x,'clean_offset':pos,'heading':s[x:y]})
            elif cat=='edition_heading':
                current_chapter=value
                heading_inventory.append({'unit_id':uid,'kind':'edition_heading','value':value,'text':s[x:y],'lf_line':ledger.line(x),'source_offsets':[x,y],'clean_offset':pos,'retained':False})
                unit['chapters'].append({'chapter':value,'source_offset':x,'clean_offset':pos,'heading':s[x:y],'locator':'Ethics, Book VII, Chapters 12–15 (Bekker)'})
            elif cat=='bekker_marker':
                exact,label=value
                row={'unit':uid,'chapter':current_chapter,'kind':'bekker','exact_marker':exact,'value':label,'source_offsets':[x,y],'marker_source_offsets':[s.index(exact,x,y),s.index(exact,x,y)+len(exact)],'lf_line':ledger.line(s.index(exact,x,y)),'clean_offset':pos,'ledger_index':None}
                if exact=='[I259b]': row['correction']='OCR I to 1 in locator metadata only; source marker not repaired.'
                tokens.append(row);unit['locator_tokens'].append(row)
            elif cat=='section_number':
                row={'unit':uid,'chapter':current_chapter,'kind':'section','value':value,'source_offsets':[x,y],'lf_line':ledger.line(x),'clean_offset':pos,'ledger_index':None}; tokens.append(row);unit['locator_tokens'].append(row)
            elif cat=='edition_note':
                caveat=f'Politics, Book {ROMANS[i]}, Chapter {current_chapter}: the edition marks the text as unintelligible at this point; nothing reconstructed.'
                authorisations.append({'id':'P2','category':cat,'unit':uid,'chapter':current_chapter,'lf_line':ledger.line(x),'exact_notice':value,'context':s[max(a,x-100):min(b,y+100)],'caveat':caveat})
        # Chapter content ranges exclude their printed headings. Ensure each starts with author prose.
        chs=unit['chapters']; require(bool(chs),f'{uid} no chapters')
        require(not text[:chs[0]['clean_offset']].strip(),f'{uid} unassigned prose before first chapter')
        for j,ch in enumerate(chs):
            lo=ch['clean_offset']; hi=chs[j+1]['clean_offset'] if j+1<len(chs) else len(text)
            require(lo<hi,f'{uid} empty chapter {ch["chapter"]}')
            ch['clean_end']=hi; ch['first_prose_offset']=lo+len(text[lo:hi])-len(text[lo:hi].lstrip()); require_author_prose(text[lo:hi],n,uid+' '+ch['chapter'])
            if 'locator' not in ch:
                ch['locator']=(f'Poetics, ch. {ch["chapter"]}' if n==6763 else f'{"Ethics" if n==8438 else WORKS[n]}, Book {ROMANS[i]}, Chapter {ch["chapter"]}')
            if n==59058:
                matching=[r for r in unit['locator_tokens'] if r['chapter']==ch['chapter']]
                labels=[r['value'] for r in matching]
                ordinary=list(range(1,len(labels)+1))
                deviations={('ha-9','XXXVI'):[1,3,3,4,5],('ha-9','XXXVII'):[1,2,8,4,5,6]}
                check_count(counts,f'{uid} Chapter {ch["chapter"]} section labels',labels,deviations.get((uid,ch['chapter']),ordinary))
                if labels!=ordinary:
                    pending.append({'source':'pg59058.txt','unit':uid,'chapter':ch['chapter'],'kind':'printed section-number sequence','labels':labels,'expected_ordinary_sequence':ordinary,'exact_contexts':[{'lf_line':r['lf_line'],'text':s[r['source_offsets'][0]:s.find(chr(10),r['source_offsets'][0])]} for r in matching],'status':'PENDING; printed section numbers retained in locator metadata, no renumbering; duplicate locators disambiguated by offsets and chapter section order'})
                first=next((r for r in matching if r['clean_offset']==lo or not text[lo:r['clean_offset']].strip()),None)
                if first is None:
                    start=ch['source_offset']+len(ch['heading']); opening=start+len(s[start:b])-len(s[start:b].lstrip())
                    require(s[opening:opening+40]==text[ch['first_prose_offset']:ch['first_prose_offset']+40],'Unnumbered opening source/clean mapping')
                    row={'unit':uid,'chapter':ch['chapter'],'kind':'section','value':0,'source_offsets':None,'opening_source_offset':opening,'lf_line':ledger.line(opening),'clean_offset':ch['first_prose_offset'],'ledger_index':None,'unnumbered_opening':True}
                    tokens.append(row); unit['locator_tokens'].append(row)
        unit['locator_tokens'].sort(key=lambda x:(x['clean_offset'],x['kind'],x['value']))
    trailing=[(cat,locate(s,spec)[0]) for cat,spec in d['trailing']]
    if trailing:
        require(trailing[0][1]==body_end,'Trailing region start')
        for (cat,a),b in zip(trailing,[p for _,p in trailing[1:]]+[end]): add(a,b,cat)
    add(end,len(s),'gutenberg_footer')
    ledger.check_overlap()
    for u in units.values(): u['_whole_ledger']=ledger.entries
    by_span={(x,y):i for i,(x,y,r) in enumerate(ledger.entries)}
    for row in tokens:
        if row['source_offsets'] is not None: row['ledger_index']=by_span[tuple(row['source_offsets'])]
    if n==6762:
        ordered=[r for r in tokens if r['kind']=='bekker']
        audit_bekker_locators(expected_bekker,ordered,units,s)
        check_count(counts,'Politics Bekker locators',len(ordered),161)
        last='1252a'
        for u in units.values():
            u['initial_bekker']=last
            for ch in u['chapters']:
                applicable=[r for r in u['locator_tokens'] if r['clean_offset']<=ch['first_prose_offset']]
                ch['initial_bekker']=applicable[-1]['value'] if applicable else last
            if u['locator_tokens']: last=u['locator_tokens'][-1]['value']
        for marker,(before,after) in EXCEPTIONS.items():
            x=unique(s,before)
            authorisations.append({'id':{'[1257b]':'P4','[1269a]':'P3 punctuation','[1329a]':'P3 hyphen'}[marker],'marker':marker,'lf_line':ledger.line(s.index(marker,x,x+len(before))),'before':before,'after':after})
        pending.append({'source':'pg6762.txt','kind':'printed full stop','before':EXCEPTIONS['[1269a]'][0],'retained':EXCEPTIONS['[1269a]'][1],'status':'PENDING; kept as printed'})
        value,spec=d['extra']['pending']; x,y=locate(s,spec,*units['pol-8']['source_offsets']); require(value in units['pol-8']['_text'],'Politics PENDING retention')
        pending.append({'source':'pg6762.txt','lf_line':ledger.line(x),'kind':'source defect','exact':s[max(x-50,0):y+50],'retained':value,'status':'PENDING; kept as printed'})
    if n==8438:
        authorisations.append(audit_ethics_brackets(s,bounds[0],body_end,ledger))
        authorisations.extend(audit_e1_e3({k:v['_text'] for k,v in units.items()},counts))
        notes=ethics_notes(s,body_end,end,units,counts,pending)
    else: notes=None
    if n==6763:
        text=units['poe']['_text']; audit_poetics_labels(text,counts)
        value=d['extra']['pending']; p=unique(text,value); pending.append({'source':'pg6763.txt','kind':'stray asterisk markup','exact':text[max(0,p-45):p+len(value)+45],'retained':value,'status':'PENDING; kept as printed'})
    if n==59058:
        unit_order={uid:i for i,uid in enumerate(units)}
        tokens.sort(key=lambda r:(unit_order[r['unit']],r['clean_offset'],r['value']))
        audit_section_locators(tokens,units,s)
        zero=[r for r in tokens if r.get('unnumbered_opening')]
        audit_unnumbered_openings(zero,counts)
        inserted=unique(s,d['extra']['inserted_222'],bounds[0],body_end); correction=unique(s,d['extra']['corrections_222'],body_end,end)
        reconciliation=[]
        for label,category in [(229,'spurious_book'),(230,'appendix'),(231,'index')]:
            for x,y,rec in ledger.entries:
                if rec['category']==category:
                    for m in NOTE.finditer(s,x,y):
                        if int(m[1])==label:
                            reconciliation.append({'label':label,'category':category,'lf_line':ledger.line(m.start()),'context':s[max(x,m.start()-45):min(y,m.end()+60)]})
        reconciliation.append({'label':222,'category':'transcriber_corrections','lf_line':ledger.line(correction),'context':d['extra']['corrections_222']})
        authorisations.append({'id':'H1','scoped_footnote_bodies':228,'scoped_markers':228,'survey_whole_file_bodies':231,'survey_whole_file_markers':232,'reconciliation':'Excluded Book X [229], Schneider appendix [230], Greek index [231], and a reproduced [222] in the transcriber corrections table. Whole-file totals reported, not asserted.','inserted_222_lf_line':ledger.line(s.index('[222]',inserted)), 'correction_lf_line':ledger.line(correction),'excluded_occurrences':reconciliation})
    cat_counts=Counter(r['category'] for _,_,r in ledger.entries)
    audit_category_counts(n,cat_counts,counts)
    check_count(counts,'chapter headings total',sum(h['kind']=='chapter' for h in heading_inventory),sum(CHAPTER_COUNTS[n]))
    # Independent rendering and accounting, both envelope and entire file.
    actual_kept=sum(nc(u['_text']) for u in units.values()); whole_stripped=sum(nc(s[x:y]) for x,y,_ in ledger.entries)
    env_stripped=sum(nc(s[max(begin,x):min(end,y)]) for x,y,_ in ledger.entries if x<end and y>begin)
    whole_cons=check_conservation(nc(s),actual_kept,whole_stripped,f'pg{n} whole file')
    env_cons=check_conservation(nc(s[begin:end]),actual_kept,env_stripped,f'pg{n} envelope')
    # Ensure the ordered text, not merely its character count, is conserved.
    complement=''.join(s[x:y] for x,y in gaps(0,len(s),[(x,y) for x,y,_ in ledger.entries]))
    audit_reconstruction(complement,''.join(u['_text'] for u in units.values()),f'pg{n}')
    audit_clean(n,'\n\n'.join(u['_text'] for u in units.values()))
    words_by_category=Counter(); chars_by_category=Counter()
    for x,y,r in ledger.entries: words_by_category[r['category']]+=len(s[x:y].split()); chars_by_category[r['category']]+=nc(s[x:y])
    report={'source_sha256':SOURCES[n],'source_lf_lines':len(s.splitlines()),'envelope_lf':[ledger.line(begin),ledger.line(end)],'envelope_words':len(s[begin:end].split()),'kept_words':sum(u['word_count'] for u in units.values()),'stripped_words_by_category':dict(sorted(words_by_category.items())), 'envelope_stripped_words_by_category':{k:v for k,v in sorted(words_by_category.items()) if k not in ('gutenberg_header','gutenberg_footer')},'stripped_nonwhitespace_by_category':dict(sorted(chars_by_category.items())),'conservation':env_cons,'whole_file_conservation':whole_cons,'ledger_counts':dict(sorted(cat_counts.items())),'counts':counts,'headings':heading_inventory,'locator_tokens':tokens,'authorised_amendments':authorisations,'pending':pending,'ethics_note_reconciliation':notes,'contamination_hits':[],'word_count_note':'Whitespace-delimited words; inline strips may change token counts; only non-whitespace character conservation is additive.'}
    return units,ledger,report


def main():
    data=BASE/'data'; all_units={}; all_entries=[]; reports={}
    for n,pin in SOURCES.items():
        s=load_pinned(data/'raw'/f'pg{n}.txt',pin,BASE/'fetch.sh')
        units,ledger,report=process(n,s)
        reports[str(n)]=report; all_units.update(units)
        for index,(x,y,r) in enumerate(ledger.entries):
            r['source_ledger_index']=index; all_entries.append(r)
        print(f'pg{n}: PIN PASS envelope PASS units {len(units)} strips {len(ledger.entries)} conservation {report["conservation"]["difference"]}; words {report["kept_words"]}')
    require(len(all_units)==28,'28 unit count')
    manifest=json.loads((BASE/'manifest.json').read_bytes())
    require(manifest['figure_id']=='aristotle','Manifest figure')
    require({p['gutenberg_number']:p['sha256'] for p in manifest['source_provenance']}==SOURCES,'Manifest pin mismatch')
    exclusions=[f'pg{n}: {cat}: {count} spans' for n in SOURCES for cat,count in reports[str(n)]['ledger_counts'].items()]
    require(manifest['exclusions']==exclusions,'Manifest ledger exclusions mismatch')
    meta=[]; payloads={}
    for uid,u in all_units.items():
        meta.append({k:v for k,v in u.items() if not k.startswith('_')})
        payloads[data/'text'/f'{uid}.txt']=(u['_text']+'\n').encode('utf-8')
    report={'schema_version':1,'figure_id':'aristotle','status':'STAGE1_AMENDMENTS_1_3','per_source':reports,'units':meta,'unit_count':len(meta),'strip_count':len(all_entries),'heading_inventory':[r for v in reports.values() for r in v['headings']],'locator_inventory':[r for v in reports.values() for r in v['locator_tokens']],'locator_offset_definition':'LF Unicode character offsets into clean unit text, zero-based, exclusive end. Locator in force at chunk start uses greatest token offset <= chunk start, with inherited initial Bekker value. Ledger index is zero-based within the source.','contamination':{'literal_terms':CONTAMINATION_TERMS,'category_terms':CATEGORY_TERMS,'patterns':{'note_marker':NOTE.pattern,'footnote_marker':NOTE.pattern,'bekker_marker':r'\[[1I]\d{3}[ab]\]','bekker_broader':r'\[[1I]?\d{3,4}[ab]?\]','section_number':SECTION.pattern,'heading':CHAPTER_RE},'remaining_hits':[],'scope_note':'Edition-note tr.: and *** are checked in Politics only (Amendment 3). Heading and numbered-token patterns are scoped to their applicable source.'},'pending':[p for v in reports.values() for p in v['pending']],'stage2':'Not run; owner go required.'}
    payloads[data/'strip_ledger.json']=jbytes(all_entries)
    payloads[data/'strip_report.json']=jbytes(report)
    for path,payload in payloads.items():
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    print(f'28 units; {len(all_entries)} ledger spans; conservation PASS; contamination PASS')
    for path in [BASE/'acquire.py',BASE/'manifest.json',*payloads]:
        print(f'SHA-256 {path.relative_to(BASE)}: {sha(path.read_bytes())}')


if __name__=='__main__': main()
