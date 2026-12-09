"""Verify pinned Austen sources and strip only authorised apparatus, from repository root."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique

BASE = Path('corpora/jane_austen')
# Audited literal start/end contexts. Each tuple is (exact marker, left trim, right trim).
# The trims select the intended span within a unique context, never a line number.
SOURCES = \
{105: {'name': 'persuasion',
       'work': 'Persuasion',
       'short': 'Persuasion',
       'year': 1817,
       'sha256': '7365e47089a3d63c64b011342bd00e2375cc51ee642dcf9af5aaba75cfd771bc',
       'bytes': 497555,
       'strips': [('front_matter',
                   (('Persuasion\n\n\nby Jane Austen\n\n(1818)', 0, 0),
                    ('Persuasion\n\n\nby Jane Austen\n\n(1818)', 0, 0))),
                  ('front_matter',
                   (('Contents\n\n\n CHAPTER I.\n CHAPTER II.\n CHAPTER III.\n CHAPTER I', 0, 0),
                    ('\n CHAPTER XXI.\n CHAPTER XXII.\n CHAPTER XXIII.\n CHAPTER XXIV.', 0, 0))),
                  ('edition_marks', (('(End of volume one.)', 0, 0), ('(End of volume one.)', 0, 0))),
                  ('terminal_matter', (('Finis', 0, 0), ('Finis', 0, 0)))],
       'brackets': [('envelope', 0, (('[eBook #105]', 0, 0), ('[eBook #105]', 0, 0)), None)],
       'units': [('ch01', 'Ch. I', 'Ch. I', ('CHAPTER I.\n\n', 0, 0), 'CHAPTER I.'),
                 ('ch02', 'Ch. II', 'Ch. II', ('CHAPTER II.\n\n', 0, 0), 'CHAPTER II.'),
                 ('ch03', 'Ch. III', 'Ch. III', ('CHAPTER III.\n\n', 0, 0), 'CHAPTER III.'),
                 ('ch04', 'Ch. IV', 'Ch. IV', ('CHAPTER IV.\n\n', 0, 0), 'CHAPTER IV.'),
                 ('ch05', 'Ch. V', 'Ch. V', ('CHAPTER V.\n\n', 0, 0), 'CHAPTER V.'),
                 ('ch06', 'Ch. VI', 'Ch. VI', ('CHAPTER VI.\n\n', 0, 0), 'CHAPTER VI.'),
                 ('ch07', 'Ch. VII', 'Ch. VII', ('CHAPTER VII.\n\n', 0, 0), 'CHAPTER VII.'),
                 ('ch08', 'Ch. VIII', 'Ch. VIII', ('CHAPTER VIII.\n\n', 0, 0), 'CHAPTER VIII.'),
                 ('ch09', 'Ch. IX', 'Ch. IX', ('CHAPTER IX.\n\n', 0, 0), 'CHAPTER IX.'),
                 ('ch10', 'Ch. X', 'Ch. X', ('CHAPTER X.\n\n', 0, 0), 'CHAPTER X.'),
                 ('ch11', 'Ch. XI', 'Ch. XI', ('CHAPTER XI.\n\n', 0, 0), 'CHAPTER XI.'),
                 ('ch12', 'Ch. XII', 'Ch. XII', ('CHAPTER XII.\n\n', 0, 0), 'CHAPTER XII.'),
                 ('ch13', 'Ch. XIII', 'Ch. XIII', ('CHAPTER XIII.\n\n', 0, 0), 'CHAPTER XIII.'),
                 ('ch14', 'Ch. XIV', 'Ch. XIV', ('CHAPTER XIV.\n\n', 0, 0), 'CHAPTER XIV.'),
                 ('ch15', 'Ch. XV', 'Ch. XV', ('CHAPTER XV.\n\n', 0, 0), 'CHAPTER XV.'),
                 ('ch16', 'Ch. XVI', 'Ch. XVI', ('CHAPTER XVI.\n\n', 0, 0), 'CHAPTER XVI.'),
                 ('ch17', 'Ch. XVII', 'Ch. XVII', ('CHAPTER XVII.\n\n', 0, 0), 'CHAPTER XVII.'),
                 ('ch18', 'Ch. XVIII', 'Ch. XVIII', ('CHAPTER XVIII.\n\n', 0, 0), 'CHAPTER XVIII.'),
                 ('ch19', 'Ch. XIX', 'Ch. XIX', ('CHAPTER XIX.\n\n', 0, 0), 'CHAPTER XIX.'),
                 ('ch20', 'Ch. XX', 'Ch. XX', ('CHAPTER XX.\n\n', 0, 0), 'CHAPTER XX.'),
                 ('ch21', 'Ch. XXI', 'Ch. XXI', ('CHAPTER XXI.\n\n', 0, 0), 'CHAPTER XXI.'),
                 ('ch22', 'Ch. XXII', 'Ch. XXII', ('CHAPTER XXII.\n\n', 0, 0), 'CHAPTER XXII.'),
                 ('ch23', 'Ch. XXIII', 'Ch. XXIII', ('CHAPTER XXIII.\n\n', 0, 0), 'CHAPTER XXIII.'),
                 ('ch24', 'Ch. XXIV', 'Ch. XXIV', ('CHAPTER XXIV.\n\n\nW', 0, 0), 'CHAPTER XXIV.')]},
 121: {'name': 'northanger',
       'work': 'Northanger Abbey',
       'short': 'Northanger Abbey',
       'year': 1817,
       'sha256': '273d7d35f8cc0286812bdb26ccc17f362b4f2d0d69a2ec96ca403fac8505b709',
       'bytes': 468036,
       'strips': [('front_matter',
                   (('Northanger Abbey\n\n\nby Jane Austen\n\n(1803)', 0, 0),
                    ('Northanger Abbey\n\n\nby Jane Austen\n\n(1803)', 0, 0))),
                  ('front_matter',
                   (('Contents\n\n\n ADVERTISEMENT BY THE AUTHORESS, TO NORTHANGER AB', 0, 0),
                    (' 28\n CHAPTER 29\n CHAPTER 30\n CHAPTER 31\n\n A NOTE ON THE TEXT', 0, 0))),
                  ('note_body',
                   (('[1] Vide a letter from Mr. Richardson, No. 97, Vol. ii, Ramb', 0, 0),
                    ('Vide a letter from Mr. Richardson, No. 97, Vol. ii, Rambler.', 0, 0))),
                  ('editor_notice',
                   (('A NOTE ON THE TEXT\n\n\nNorthanger Abbey was written in 1797–98', 0, 0),
                    ('n largely brought into conformity with modern British usage.', 0, 0)))],
       'brackets': [('envelope', 0, (('[eBook #121]', 0, 0), ('[eBook #121]', 0, 0)), None),
                    ('note_marker', 0, (('eclared,[1] it must', 8, 8), ('eclared,[1] it must', 8, 8)), None),
                    ('note_body (number label)',
                     0,
                     (('hire.\n\n [1] Vide a ', 8, 8), ('hire.\n\n [1] Vide a ', 8, 8)),
                     None)],
       'units': [('advertisement',
                  'ADVERTISEMENT BY THE AUTHORESS, TO NORTHANGER ABBEY',
                  'Advertisement',
                  ('ADVERTISEMENT BY THE AUTHORESS, TO NORTHANGER ABBEY\n\n\n', 0, 0),
                  'ADVERTISEMENT BY THE AUTHORESS, TO NORTHANGER ABBEY'),
                 ('ch01', 'Ch. 1', 'Ch. 1', ('CHAPTER 1\n\n', 0, 0), 'CHAPTER 1'),
                 ('ch02', 'Ch. 2', 'Ch. 2', ('CHAPTER 2\n\n', 0, 0), 'CHAPTER 2'),
                 ('ch03', 'Ch. 3', 'Ch. 3', ('CHAPTER 3\n\n', 0, 0), 'CHAPTER 3'),
                 ('ch04', 'Ch. 4', 'Ch. 4', ('CHAPTER 4\n\n', 0, 0), 'CHAPTER 4'),
                 ('ch05', 'Ch. 5', 'Ch. 5', ('CHAPTER 5\n\n', 0, 0), 'CHAPTER 5'),
                 ('ch06', 'Ch. 6', 'Ch. 6', ('CHAPTER 6\n\n', 0, 0), 'CHAPTER 6'),
                 ('ch07', 'Ch. 7', 'Ch. 7', ('CHAPTER 7\n\n', 0, 0), 'CHAPTER 7'),
                 ('ch08', 'Ch. 8', 'Ch. 8', ('CHAPTER 8\n\n', 0, 0), 'CHAPTER 8'),
                 ('ch09', 'Ch. 9', 'Ch. 9', ('CHAPTER 9\n\n', 0, 0), 'CHAPTER 9'),
                 ('ch10', 'Ch. 10', 'Ch. 10', ('CHAPTER 10\n\n', 0, 0), 'CHAPTER 10'),
                 ('ch11', 'Ch. 11', 'Ch. 11', ('CHAPTER 11\n\n', 0, 0), 'CHAPTER 11'),
                 ('ch12', 'Ch. 12', 'Ch. 12', ('CHAPTER 12\n\n', 0, 0), 'CHAPTER 12'),
                 ('ch13', 'Ch. 13', 'Ch. 13', ('CHAPTER 13\n\n', 0, 0), 'CHAPTER 13'),
                 ('ch14', 'Ch. 14', 'Ch. 14', ('CHAPTER 14\n\n', 0, 0), 'CHAPTER 14'),
                 ('ch15', 'Ch. 15', 'Ch. 15', ('CHAPTER 15\n\n', 0, 0), 'CHAPTER 15'),
                 ('ch16', 'Ch. 16', 'Ch. 16', ('CHAPTER 16\n\n', 0, 0), 'CHAPTER 16'),
                 ('ch17', 'Ch. 17', 'Ch. 17', ('CHAPTER 17\n\n', 0, 0), 'CHAPTER 17'),
                 ('ch18', 'Ch. 18', 'Ch. 18', ('CHAPTER 18\n\n', 0, 0), 'CHAPTER 18'),
                 ('ch19', 'Ch. 19', 'Ch. 19', ('CHAPTER 19\n\n', 0, 0), 'CHAPTER 19'),
                 ('ch20', 'Ch. 20', 'Ch. 20', ('CHAPTER 20\n\n', 0, 0), 'CHAPTER 20'),
                 ('ch21', 'Ch. 21', 'Ch. 21', ('CHAPTER 21\n\n', 0, 0), 'CHAPTER 21'),
                 ('ch22', 'Ch. 22', 'Ch. 22', ('CHAPTER 22\n\n', 0, 0), 'CHAPTER 22'),
                 ('ch23', 'Ch. 23', 'Ch. 23', ('CHAPTER 23\n\n', 0, 0), 'CHAPTER 23'),
                 ('ch24', 'Ch. 24', 'Ch. 24', ('CHAPTER 24\n\n', 0, 0), 'CHAPTER 24'),
                 ('ch25', 'Ch. 25', 'Ch. 25', ('CHAPTER 25\n\n', 0, 0), 'CHAPTER 25'),
                 ('ch26', 'Ch. 26', 'Ch. 26', ('CHAPTER 26\n\n', 0, 0), 'CHAPTER 26'),
                 ('ch27', 'Ch. 27', 'Ch. 27', ('CHAPTER 27\n\n', 0, 0), 'CHAPTER 27'),
                 ('ch28', 'Ch. 28', 'Ch. 28', ('CHAPTER 28\n\n', 0, 0), 'CHAPTER 28'),
                 ('ch29', 'Ch. 29', 'Ch. 29', ('CHAPTER 29\n\n', 0, 0), 'CHAPTER 29'),
                 ('ch30', 'Ch. 30', 'Ch. 30', ('CHAPTER 30\n\n', 0, 0), 'CHAPTER 30'),
                 ('ch31', 'Ch. 31', 'Ch. 31', ('CHAPTER 31\n\n\n', 0, 0), 'CHAPTER 31')]},
 158: {'name': 'emma',
       'work': 'Emma',
       'short': 'Emma',
       'year': 1815,
       'sha256': '532b122b4e6a76cc556d6fdcd729b5892f5c4ce4a1b7060b9f832adfad8680dc',
       'bytes': 933709,
       'strips': [('front_matter', (('Emma\n\nby Jane Austen', 0, 0), ('Emma\n\nby Jane Austen', 0, 0))),
                  ('front_matter',
                   (('Contents\n\n VOLUME I.\n CHAPTER I.\n CHAPTER II.\n CHAPTER III.\n', 0, 0),
                    ('.\n CHAPTER XVI.\n CHAPTER XVII.\n CHAPTER XVIII.\n CHAPTER XIX.', 0, 0))),
                  ('chapter_heading',
                   (('IX.\n\n\n\n\nVOLUME I\n\n\n\n\nCHA', 8, 8),
                    ('IX.\n\n\n\n\nVOLUME I\n\n\n\n\nCHA', 8, 8))),
                  ('chapter_heading',
                   (('er.\n\n\n\n\nVOLUME II\n\n\n\n\nCHA', 8, 8),
                    ('er.\n\n\n\n\nVOLUME II\n\n\n\n\nCHA', 8, 8))),
                  ('chapter_heading',
                   (('im.\n\n\n\n\nVOLUME III\n\n\n\n\nCHA', 8, 8),
                    ('im.\n\n\n\n\nVOLUME III\n\n\n\n\nCHA', 8, 8))),
                  ('terminal_matter', (('FINIS', 0, 0), ('FINIS', 0, 0)))],
       'brackets': [('envelope', 0, (('[eBook #158]', 0, 0), ('[eBook #158]', 0, 0)), None),
                    ('kept (hers)',
                     0,
                     (('[_To Mrs. Weston_.]', 0, 0), ('[_To Mrs. Weston_.]', 0, 0)),
                     '[_To Mrs. Weston_.]')],
       'units': [('v1-ch01', 'Vol. I, Ch. I', 'Vol. I, Ch. I', ('CHAPTER I\n\n\nEmma W', 0, 0), 'CHAPTER I'),
                 ('v1-ch02', 'Vol. I, Ch. II', 'Vol. I, Ch. II', ('CHAPTER II\n\n\nM', 0, 0), 'CHAPTER II'),
                 ('v1-ch03',
                  'Vol. I, Ch. III',
                  'Vol. I, Ch. III',
                  ('CHAPTER III\n\n\nM', 0, 0),
                  'CHAPTER III'),
                 ('v1-ch04', 'Vol. I, Ch. IV', 'Vol. I, Ch. IV', ('CHAPTER IV\n\n\nHa', 0, 0), 'CHAPTER IV'),
                 ('v1-ch05', 'Vol. I, Ch. V', 'Vol. I, Ch. V', ('CHAPTER V\n\n\n“', 0, 0), 'CHAPTER V'),
                 ('v1-ch06', 'Vol. I, Ch. VI', 'Vol. I, Ch. VI', ('CHAPTER VI\n\n\nE', 0, 0), 'CHAPTER VI'),
                 ('v1-ch07',
                  'Vol. I, Ch. VII',
                  'Vol. I, Ch. VII',
                  ('CHAPTER VII\n\n\nThe ', 0, 0),
                  'CHAPTER VII'),
                 ('v1-ch08',
                  'Vol. I, Ch. VIII',
                  'Vol. I, Ch. VIII',
                  ('CHAPTER VIII\n\n\nH', 0, 0),
                  'CHAPTER VIII'),
                 ('v1-ch09', 'Vol. I, Ch. IX', 'Vol. I, Ch. IX', ('CHAPTER IX\n\n\nM', 0, 0), 'CHAPTER IX'),
                 ('v1-ch10', 'Vol. I, Ch. X', 'Vol. I, Ch. X', ('CHAPTER X\n\n\nTho', 0, 0), 'CHAPTER X'),
                 ('v1-ch11', 'Vol. I, Ch. XI', 'Vol. I, Ch. XI', ('CHAPTER XI\n\n\nM', 0, 0), 'CHAPTER XI'),
                 ('v1-ch12',
                  'Vol. I, Ch. XII',
                  'Vol. I, Ch. XII',
                  ('CHAPTER XII\n\n\nM', 0, 0),
                  'CHAPTER XII'),
                 ('v1-ch13',
                  'Vol. I, Ch. XIII',
                  'Vol. I, Ch. XIII',
                  ('CHAPTER XIII\n\n\nTher', 0, 0),
                  'CHAPTER XIII'),
                 ('v1-ch14',
                  'Vol. I, Ch. XIV',
                  'Vol. I, Ch. XIV',
                  ('CHAPTER XIV\n\n\nS', 0, 0),
                  'CHAPTER XIV'),
                 ('v1-ch15', 'Vol. I, Ch. XV', 'Vol. I, Ch. XV', ('CHAPTER XV\n\n\nM', 0, 0), 'CHAPTER XV'),
                 ('v1-ch16',
                  'Vol. I, Ch. XVI',
                  'Vol. I, Ch. XVI',
                  ('CHAPTER XVI\n\n\nT', 0, 0),
                  'CHAPTER XVI'),
                 ('v1-ch17',
                  'Vol. I, Ch. XVII',
                  'Vol. I, Ch. XVII',
                  ('CHAPTER XVII\n\n\nMr.', 0, 0),
                  'CHAPTER XVII'),
                 ('v1-ch18',
                  'Vol. I, Ch. XVIII',
                  'Vol. I, Ch. XVIII',
                  ('CHAPTER XVIII\n\n\nM', 0, 0),
                  'CHAPTER XVIII'),
                 ('v2-ch01',
                  'Vol. II, Ch. I',
                  'Vol. II, Ch. I',
                  ('CHAPTER I\n\n\nEmma a', 0, 0),
                  'CHAPTER I'),
                 ('v2-ch02', 'Vol. II, Ch. II', 'Vol. II, Ch. II', ('CHAPTER II\n\n\nJ', 0, 0), 'CHAPTER II'),
                 ('v2-ch03',
                  'Vol. II, Ch. III',
                  'Vol. II, Ch. III',
                  ('CHAPTER III\n\n\nE', 0, 0),
                  'CHAPTER III'),
                 ('v2-ch04',
                  'Vol. II, Ch. IV',
                  'Vol. II, Ch. IV',
                  ('CHAPTER IV\n\n\nHu', 0, 0),
                  'CHAPTER IV'),
                 ('v2-ch05', 'Vol. II, Ch. V', 'Vol. II, Ch. V', ('CHAPTER V\n\n\nS', 0, 0), 'CHAPTER V'),
                 ('v2-ch06', 'Vol. II, Ch. VI', 'Vol. II, Ch. VI', ('CHAPTER VI\n\n\nT', 0, 0), 'CHAPTER VI'),
                 ('v2-ch07',
                  'Vol. II, Ch. VII',
                  'Vol. II, Ch. VII',
                  ('CHAPTER VII\n\n\nE', 0, 0),
                  'CHAPTER VII'),
                 ('v2-ch08',
                  'Vol. II, Ch. VIII',
                  'Vol. II, Ch. VIII',
                  ('CHAPTER VIII\n\n\nF', 0, 0),
                  'CHAPTER VIII'),
                 ('v2-ch09',
                  'Vol. II, Ch. IX',
                  'Vol. II, Ch. IX',
                  ('CHAPTER IX\n\n\nEmma ', 0, 0),
                  'CHAPTER IX'),
                 ('v2-ch10', 'Vol. II, Ch. X', 'Vol. II, Ch. X', ('CHAPTER X\n\n\nThe', 0, 0), 'CHAPTER X'),
                 ('v2-ch11', 'Vol. II, Ch. XI', 'Vol. II, Ch. XI', ('CHAPTER XI\n\n\nI', 0, 0), 'CHAPTER XI'),
                 ('v2-ch12',
                  'Vol. II, Ch. XII',
                  'Vol. II, Ch. XII',
                  ('CHAPTER XII\n\n\nO', 0, 0),
                  'CHAPTER XII'),
                 ('v2-ch13',
                  'Vol. II, Ch. XIII',
                  'Vol. II, Ch. XIII',
                  ('CHAPTER XIII\n\n\nE', 0, 0),
                  'CHAPTER XIII'),
                 ('v2-ch14',
                  'Vol. II, Ch. XIV',
                  'Vol. II, Ch. XIV',
                  ('CHAPTER XIV\n\n\nM', 0, 0),
                  'CHAPTER XIV'),
                 ('v2-ch15', 'Vol. II, Ch. XV', 'Vol. II, Ch. XV', ('CHAPTER XV\n\n\nE', 0, 0), 'CHAPTER XV'),
                 ('v2-ch16',
                  'Vol. II, Ch. XVI',
                  'Vol. II, Ch. XVI',
                  ('CHAPTER XVI\n\n\nE', 0, 0),
                  'CHAPTER XVI'),
                 ('v2-ch17',
                  'Vol. II, Ch. XVII',
                  'Vol. II, Ch. XVII',
                  ('CHAPTER XVII\n\n\nW', 0, 0),
                  'CHAPTER XVII'),
                 ('v2-ch18',
                  'Vol. II, Ch. XVIII',
                  'Vol. II, Ch. XVIII',
                  ('CHAPTER XVIII\n\n\n“', 0, 0),
                  'CHAPTER XVIII'),
                 ('v3-ch01', 'Vol. III, Ch. I', 'Vol. III, Ch. I', ('CHAPTER I\n\n\nA', 0, 0), 'CHAPTER I'),
                 ('v3-ch02',
                  'Vol. III, Ch. II',
                  'Vol. III, Ch. II',
                  ('CHAPTER II\n\n\nN', 0, 0),
                  'CHAPTER II'),
                 ('v3-ch03',
                  'Vol. III, Ch. III',
                  'Vol. III, Ch. III',
                  ('CHAPTER III\n\n\nT', 0, 0),
                  'CHAPTER III'),
                 ('v3-ch04',
                  'Vol. III, Ch. IV',
                  'Vol. III, Ch. IV',
                  ('CHAPTER IV\n\n\nA', 0, 0),
                  'CHAPTER IV'),
                 ('v3-ch05', 'Vol. III, Ch. V', 'Vol. III, Ch. V', ('CHAPTER V\n\n\nI', 0, 0), 'CHAPTER V'),
                 ('v3-ch06',
                  'Vol. III, Ch. VI',
                  'Vol. III, Ch. VI',
                  ('CHAPTER VI\n\n\nA', 0, 0),
                  'CHAPTER VI'),
                 ('v3-ch07',
                  'Vol. III, Ch. VII',
                  'Vol. III, Ch. VII',
                  ('CHAPTER VII\n\n\nThey', 0, 0),
                  'CHAPTER VII'),
                 ('v3-ch08',
                  'Vol. III, Ch. VIII',
                  'Vol. III, Ch. VIII',
                  ('CHAPTER VIII\n\n\nT', 0, 0),
                  'CHAPTER VIII'),
                 ('v3-ch09',
                  'Vol. III, Ch. IX',
                  'Vol. III, Ch. IX',
                  ('CHAPTER IX\n\n\nEmma’', 0, 0),
                  'CHAPTER IX'),
                 ('v3-ch10', 'Vol. III, Ch. X', 'Vol. III, Ch. X', ('CHAPTER X\n\n\nO', 0, 0), 'CHAPTER X'),
                 ('v3-ch11',
                  'Vol. III, Ch. XI',
                  'Vol. III, Ch. XI',
                  ('CHAPTER XI\n\n\n“', 0, 0),
                  'CHAPTER XI'),
                 ('v3-ch12',
                  'Vol. III, Ch. XII',
                  'Vol. III, Ch. XII',
                  ('CHAPTER XII\n\n\nT', 0, 0),
                  'CHAPTER XII'),
                 ('v3-ch13',
                  'Vol. III, Ch. XIII',
                  'Vol. III, Ch. XIII',
                  ('CHAPTER XIII\n\n\nThe ', 0, 0),
                  'CHAPTER XIII'),
                 ('v3-ch14',
                  'Vol. III, Ch. XIV',
                  'Vol. III, Ch. XIV',
                  ('CHAPTER XIV\n\n\nW', 0, 0),
                  'CHAPTER XIV'),
                 ('v3-ch15',
                  'Vol. III, Ch. XV',
                  'Vol. III, Ch. XV',
                  ('CHAPTER XV\n\n\nT', 0, 0),
                  'CHAPTER XV'),
                 ('v3-ch16',
                  'Vol. III, Ch. XVI',
                  'Vol. III, Ch. XVI',
                  ('CHAPTER XVI\n\n\nI', 0, 0),
                  'CHAPTER XVI'),
                 ('v3-ch17',
                  'Vol. III, Ch. XVII',
                  'Vol. III, Ch. XVII',
                  ('CHAPTER XVII\n\n\nMrs', 0, 0),
                  'CHAPTER XVII'),
                 ('v3-ch18',
                  'Vol. III, Ch. XVIII',
                  'Vol. III, Ch. XVIII',
                  ('CHAPTER XVIII\n\n\nT', 0, 0),
                  'CHAPTER XVIII'),
                 ('v3-ch19',
                  'Vol. III, Ch. XIX',
                  'Vol. III, Ch. XIX',
                  ('CHAPTER XIX\n', 0, 0),
                  'CHAPTER XIX')]},
 42671: {'name': 'pride',
         'work': 'Pride and Prejudice',
         'short': 'Pride and Prejudice',
         'year': 1813,
         'sha256': '3d2d320092e4b501cd0075bbc4fccac2c322d925710a9df05172e9cef86b5863',
         'bytes': 725097,
         'strips': [('transcriber_note',
                     (('Note: Project Gutenberg also has an HTML version of this\n   ', 0, 0),
                      ('or\n      (https://www.gutenberg.org/files/42671/42671-h.zip)', 0, 0))),
                    ('transcriber_note',
                     (("Transcriber's note:\n\n      Text enclosed by underscores is i", 0, 0),
                      ('ters are enclosed by curly brackets\n      (example: M^{rs}).', 0, 0))),
                    ('front_matter',
                     (('PRIDE AND PREJUDICE:\n'
                       '\n'
                       'A Novel.\n'
                       '\n'
                       'In Three Volumes.\n'
                       '\n'
                       'By the Author of "Sense and Sensibility."\n'
                       '\n'
                       'VOL. I.',
                       0,
                       0),
                      (' I.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       'London:\n'
                       'Printed for T. Egerton,\n'
                       'Military Library, Whitehall.\n'
                       '1813.',
                       0,
                       0))),
                    ('front_matter',
                     (('[Illustration: Morning Dress.\n\n_Invented by M^{rs} Bell 26 C', 0, 0),
                      ('Engraved for No. 72 of La Belle Assemblee 1^{st} July 1815_]', 0, 0))),
                    ('front_matter',
                     (('5_]\n\n\n\n\nPRIDE & PREJUDICE.\n\n\n\n\nCHA', 8, 8),
                      ('5_]\n\n\n\n\nPRIDE & PREJUDICE.\n\n\n\n\nCHA', 8, 8))),
                    ('terminal_matter', (('END OF VOL. I.', 0, 0), ('END OF VOL. I.', 0, 0))),
                    ('front_matter',
                     (('[Illustration: A VICARAGE HOUSE.]', 0, 0),
                      ('[Illustration: A VICARAGE HOUSE.]', 0, 0))),
                    ('front_matter',
                     (('PRIDE AND PREJUDICE:\n'
                       '\n'
                       'A Novel.\n'
                       '\n'
                       'In Three Volumes.\n'
                       '\n'
                       'By the Author of "Sense and Sensibility."\n'
                       '\n'
                       'VOL. II.',
                       0,
                       0),
                      (' II.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       'London:\n'
                       'Printed for T. Egerton,\n'
                       'Military Library, Whitehall.\n'
                       '1813.',
                       0,
                       0))),
                    ('front_matter',
                     (('13.\n\n\n\n\nPRIDE & PREJUDICE.\n\n\n\n\nCHA', 8, 8),
                      ('13.\n\n\n\n\nPRIDE & PREJUDICE.\n\n\n\n\nCHA', 8, 8))),
                    ('terminal_matter',
                     (('END OF THE SECOND VOLUME.', 0, 0), ('END OF THE SECOND VOLUME.', 0, 0))),
                    ('front_matter', (('[Illustration: MATLOCK]', 0, 0), ('[Illustration: MATLOCK]', 0, 0))),
                    ('front_matter',
                     (('PRIDE AND PREJUDICE:\n'
                       '\n'
                       'A Novel.\n'
                       '\n'
                       'In Three Volumes.\n'
                       '\n'
                       'By the Author of "Sense and Sensibility."\n'
                       '\n'
                       'VOL. III',
                       0,
                       0),
                      ('III.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       'London:\n'
                       'Printed for T. Egerton,\n'
                       'Military Library, Whitehall.\n'
                       '1813.',
                       0,
                       0))),
                    ('front_matter',
                     (('[Illustration: DOVE-DALE]', 0, 0), ('[Illustration: DOVE-DALE]', 0, 0))),
                    ('front_matter',
                     (('LE]\n\n\n\n\nPRIDE & PREJUDICE.\n\n\n\n\nCHA', 8, 8),
                      ('LE]\n\n\n\n\nPRIDE & PREJUDICE.\n\n\n\n\nCHA', 8, 8))),
                    ('transcriber_note',
                     (('em.\n\n\n\n\n       *       *       *       *       *\n\n\n\n\nTra', 8, 8),
                      ('em.\n\n\n\n\n       *       *       *       *       *\n\n\n\n\nTra', 8, 8))),
                    ('transcriber_note',
                     (("Transcriber's note:\n\nSpelling and hyphen changes have been m", 0, 0),
                      ('nsistencies with modern spellings have\nbeen left as printed.', 0, 0)))],
         'brackets': [('envelope', 0, (('[eBook #42671]', 0, 0), ('[eBook #42671]', 0, 0)), None),
                      ('front_matter (illustration)',
                       0,
                       (('[Illustration: Morning Dress.\n\n_Invented by M^{rs} Bell 26 C', 0, 0),
                        ('Engraved for No. 72 of La Belle Assemblee 1^{st} July 1815_]', 0, 0)),
                       None),
                      ('front_matter (illustration)',
                       0,
                       (('[Illustration: A VICARAGE HOUSE.]', 0, 0),
                        ('[Illustration: A VICARAGE HOUSE.]', 0, 0)),
                       None),
                      ('front_matter (illustration)',
                       0,
                       (('[Illustration: MATLOCK]', 0, 0), ('[Illustration: MATLOCK]', 0, 0)),
                       None),
                      ('front_matter (illustration)',
                       0,
                       (('[Illustration: DOVE-DALE]', 0, 0), ('[Illustration: DOVE-DALE]', 0, 0)),
                       None)],
         'units': [('v1-ch01', 'Vol. I, Ch. I', 'Vol. I, Ch. I', ('CHAPTER I.\n\n\nI', 0, 0), 'CHAPTER I.'),
                   ('v1-ch02',
                    'Vol. I, Ch. II',
                    'Vol. I, Ch. II',
                    ('CHAPTER II.\n\n\nM', 0, 0),
                    'CHAPTER II.'),
                   ('v1-ch03',
                    'Vol. I, Ch. III',
                    'Vol. I, Ch. III',
                    ('CHAPTER III.\n\n\nN', 0, 0),
                    'CHAPTER III.'),
                   ('v1-ch04',
                    'Vol. I, Ch. IV',
                    'Vol. I, Ch. IV',
                    ('CHAPTER IV.\n\n\nWh', 0, 0),
                    'CHAPTER IV.'),
                   ('v1-ch05', 'Vol. I, Ch. V', 'Vol. I, Ch. V', ('CHAPTER V.\n\n\nW', 0, 0), 'CHAPTER V.'),
                   ('v1-ch06',
                    'Vol. I, Ch. VI',
                    'Vol. I, Ch. VI',
                    ('CHAPTER VI.\n\n\nThe l', 0, 0),
                    'CHAPTER VI.'),
                   ('v1-ch07',
                    'Vol. I, Ch. VII',
                    'Vol. I, Ch. VII',
                    ('CHAPTER VII.\n\n\nM', 0, 0),
                    'CHAPTER VII.'),
                   ('v1-ch08',
                    'Vol. I, Ch. VIII',
                    'Vol. I, Ch. VIII',
                    ('CHAPTER VIII.\n\n\nA', 0, 0),
                    'CHAPTER VIII.'),
                   ('v1-ch09',
                    'Vol. I, Ch. IX',
                    'Vol. I, Ch. IX',
                    ('CHAPTER IX.\n\n\nElizabeth p', 0, 0),
                    'CHAPTER IX.'),
                   ('v1-ch10', 'Vol. I, Ch. X', 'Vol. I, Ch. X', ('CHAPTER X.\n\n\nT', 0, 0), 'CHAPTER X.'),
                   ('v1-ch11',
                    'Vol. I, Ch. XI',
                    'Vol. I, Ch. XI',
                    ('CHAPTER XI.\n\n\nWhen the ', 0, 0),
                    'CHAPTER XI.'),
                   ('v1-ch12',
                    'Vol. I, Ch. XII',
                    'Vol. I, Ch. XII',
                    ('CHAPTER XII.\n\n\nI', 0, 0),
                    'CHAPTER XII.'),
                   ('v1-ch13',
                    'Vol. I, Ch. XIII',
                    'Vol. I, Ch. XIII',
                    ('CHAPTER XIII.\n\n\n"', 0, 0),
                    'CHAPTER XIII.'),
                   ('v1-ch14',
                    'Vol. I, Ch. XIV',
                    'Vol. I, Ch. XIV',
                    ('CHAPTER XIV.\n\n\nD', 0, 0),
                    'CHAPTER XIV.'),
                   ('v1-ch15',
                    'Vol. I, Ch. XV',
                    'Vol. I, Ch. XV',
                    ('CHAPTER XV.\n\n\nM', 0, 0),
                    'CHAPTER XV.'),
                   ('v1-ch16',
                    'Vol. I, Ch. XVI',
                    'Vol. I, Ch. XVI',
                    ('CHAPTER XVI.\n\n\nA', 0, 0),
                    'CHAPTER XVI.'),
                   ('v1-ch17',
                    'Vol. I, Ch. XVII',
                    'Vol. I, Ch. XVII',
                    ('CHAPTER XVII.\n\n\nElizabeth ', 0, 0),
                    'CHAPTER XVII.'),
                   ('v1-ch18',
                    'Vol. I, Ch. XVIII',
                    'Vol. I, Ch. XVIII',
                    ('CHAPTER XVIII.\n\n\nTi', 0, 0),
                    'CHAPTER XVIII.'),
                   ('v1-ch19',
                    'Vol. I, Ch. XIX',
                    'Vol. I, Ch. XIX',
                    ('CHAPTER XIX.\n\n\nT', 0, 0),
                    'CHAPTER XIX.'),
                   ('v1-ch20', 'Vol. I, Ch. XX', 'Vol. I, Ch. XX', ('CHAPTER XX.', 0, 0), 'CHAPTER XX.'),
                   ('v1-ch21', 'Vol. I, Ch. XXI', 'Vol. I, Ch. XXI', ('CHAPTER XXI.', 0, 0), 'CHAPTER XXI.'),
                   ('v1-ch22',
                    'Vol. I, Ch. XXII',
                    'Vol. I, Ch. XXII',
                    ('CHAPTER XXII.', 0, 0),
                    'CHAPTER XXII.'),
                   ('v1-ch23',
                    'Vol. I, Ch. XXIII',
                    'Vol. I, Ch. XXIII',
                    ('CHAPTER XXIII.', 0, 0),
                    'CHAPTER XXIII.'),
                   ('v2-ch01', 'Vol. II, Ch. I', 'Vol. II, Ch. I', ('CHAPTER I.\n\n\nM', 0, 0), 'CHAPTER I.'),
                   ('v2-ch02',
                    'Vol. II, Ch. II',
                    'Vol. II, Ch. II',
                    ('CHAPTER II.\n\n\nA', 0, 0),
                    'CHAPTER II.'),
                   ('v2-ch03',
                    'Vol. II, Ch. III',
                    'Vol. II, Ch. III',
                    ('CHAPTER III.\n\n\nM', 0, 0),
                    'CHAPTER III.'),
                   ('v2-ch04',
                    'Vol. II, Ch. IV',
                    'Vol. II, Ch. IV',
                    ('CHAPTER IV.\n\n\nWi', 0, 0),
                    'CHAPTER IV.'),
                   ('v2-ch05', 'Vol. II, Ch. V', 'Vol. II, Ch. V', ('CHAPTER V.\n\n\nE', 0, 0), 'CHAPTER V.'),
                   ('v2-ch06',
                    'Vol. II, Ch. VI',
                    'Vol. II, Ch. VI',
                    ('CHAPTER VI.\n\n\nM', 0, 0),
                    'CHAPTER VI.'),
                   ('v2-ch07',
                    'Vol. II, Ch. VII',
                    'Vol. II, Ch. VII',
                    ('CHAPTER VII.\n\n\nS', 0, 0),
                    'CHAPTER VII.'),
                   ('v2-ch08',
                    'Vol. II, Ch. VIII',
                    'Vol. II, Ch. VIII',
                    ('CHAPTER VIII.\n\n\nC', 0, 0),
                    'CHAPTER VIII.'),
                   ('v2-ch09',
                    'Vol. II, Ch. IX',
                    'Vol. II, Ch. IX',
                    ('CHAPTER IX.\n\n\nElizabeth w', 0, 0),
                    'CHAPTER IX.'),
                   ('v2-ch10', 'Vol. II, Ch. X', 'Vol. II, Ch. X', ('CHAPTER X.\n\n\nM', 0, 0), 'CHAPTER X.'),
                   ('v2-ch11',
                    'Vol. II, Ch. XI',
                    'Vol. II, Ch. XI',
                    ('CHAPTER XI.\n\n\nWhen they', 0, 0),
                    'CHAPTER XI.'),
                   ('v2-ch12',
                    'Vol. II, Ch. XII',
                    'Vol. II, Ch. XII',
                    ('CHAPTER XII.\n\n\nE', 0, 0),
                    'CHAPTER XII.'),
                   ('v2-ch13',
                    'Vol. II, Ch. XIII',
                    'Vol. II, Ch. XIII',
                    ('CHAPTER XIII.\n\n\nI', 0, 0),
                    'CHAPTER XIII.'),
                   ('v2-ch14',
                    'Vol. II, Ch. XIV',
                    'Vol. II, Ch. XIV',
                    ('CHAPTER XIV.\n\n\nT', 0, 0),
                    'CHAPTER XIV.'),
                   ('v2-ch15',
                    'Vol. II, Ch. XV',
                    'Vol. II, Ch. XV',
                    ('CHAPTER XV.\n\n\nO', 0, 0),
                    'CHAPTER XV.'),
                   ('v2-ch16',
                    'Vol. II, Ch. XVI',
                    'Vol. II, Ch. XVI',
                    ('CHAPTER XVI.\n\n\nIt', 0, 0),
                    'CHAPTER XVI.'),
                   ('v2-ch17',
                    'Vol. II, Ch. XVII',
                    'Vol. II, Ch. XVII',
                    ("CHAPTER XVII.\n\n\nElizabeth'", 0, 0),
                    'CHAPTER XVII.'),
                   ('v2-ch18',
                    'Vol. II, Ch. XVIII',
                    'Vol. II, Ch. XVIII',
                    ('CHAPTER XVIII.\n\n\nTh', 0, 0),
                    'CHAPTER XVIII.'),
                   ('v2-ch19',
                    'Vol. II, Ch. XIX',
                    'Vol. II, Ch. XIX',
                    ('CHAPTER XIX.\n\n\nHad', 0, 0),
                    'CHAPTER XIX.'),
                   ('v3-ch01',
                    'Vol. III, Ch. I',
                    'Vol. III, Ch. I',
                    ('CHAPTER I.\n\n\nE', 0, 0),
                    'CHAPTER I.'),
                   ('v3-ch02',
                    'Vol. III, Ch. II',
                    'Vol. III, Ch. II',
                    ('CHAPTER II.\n\n\nE', 0, 0),
                    'CHAPTER II.'),
                   ('v3-ch03',
                    'Vol. III, Ch. III',
                    'Vol. III, Ch. III',
                    ('CHAPTER III.\n\n\nC', 0, 0),
                    'CHAPTER III.'),
                   ('v3-ch04',
                    'Vol. III, Ch. IV',
                    'Vol. III, Ch. IV',
                    ('CHAPTER IV.\n\n\nE', 0, 0),
                    'CHAPTER IV.'),
                   ('v3-ch05',
                    'Vol. III, Ch. V',
                    'Vol. III, Ch. V',
                    ('CHAPTER V.\n\n\n"', 0, 0),
                    'CHAPTER V.'),
                   ('v3-ch06',
                    'Vol. III, Ch. VI',
                    'Vol. III, Ch. VI',
                    ('CHAPTER VI.\n\n\nThe w', 0, 0),
                    'CHAPTER VI.'),
                   ('v3-ch07',
                    'Vol. III, Ch. VII',
                    'Vol. III, Ch. VII',
                    ('CHAPTER VII.\n\n\nT', 0, 0),
                    'CHAPTER VII.'),
                   ('v3-ch08',
                    'Vol. III, Ch. VIII',
                    'Vol. III, Ch. VIII',
                    ('CHAPTER VIII.\n\n\nM', 0, 0),
                    'CHAPTER VIII.'),
                   ('v3-ch09',
                    'Vol. III, Ch. IX',
                    'Vol. III, Ch. IX',
                    ('CHAPTER IX.\n\n\nT', 0, 0),
                    'CHAPTER IX.'),
                   ('v3-ch10',
                    'Vol. III, Ch. X',
                    'Vol. III, Ch. X',
                    ('CHAPTER X.\n\n\nE', 0, 0),
                    'CHAPTER X.'),
                   ('v3-ch11',
                    'Vol. III, Ch. XI',
                    'Vol. III, Ch. XI',
                    ('CHAPTER XI.\n\n\nM', 0, 0),
                    'CHAPTER XI.'),
                   ('v3-ch12',
                    'Vol. III, Ch. XII',
                    'Vol. III, Ch. XII',
                    ('CHAPTER XII.\n\n\nA', 0, 0),
                    'CHAPTER XII.'),
                   ('v3-ch13',
                    'Vol. III, Ch. XIII',
                    'Vol. III, Ch. XIII',
                    ('CHAPTER XIII.\n\n\nA', 0, 0),
                    'CHAPTER XIII.'),
                   ('v3-ch14',
                    'Vol. III, Ch. XIV',
                    'Vol. III, Ch. XIV',
                    ('CHAPTER XIV.\n\n\nO', 0, 0),
                    'CHAPTER XIV.'),
                   ('v3-ch15',
                    'Vol. III, Ch. XV',
                    'Vol. III, Ch. XV',
                    ('CHAPTER XV.\n\n\nT', 0, 0),
                    'CHAPTER XV.'),
                   ('v3-ch16',
                    'Vol. III, Ch. XVI',
                    'Vol. III, Ch. XVI',
                    ('CHAPTER XVI.\n\n\nIn', 0, 0),
                    'CHAPTER XVI.'),
                   ('v3-ch17',
                    'Vol. III, Ch. XVII',
                    'Vol. III, Ch. XVII',
                    ('CHAPTER XVII.\n\n\n"', 0, 0),
                    'CHAPTER XVII.'),
                   ('v3-ch18',
                    'Vol. III, Ch. XVIII',
                    'Vol. III, Ch. XVIII',
                    ('CHAPTER XVIII.\n\n\nE', 0, 0),
                    'CHAPTER XVIII.'),
                   ('v3-ch19',
                    'Vol. III, Ch. XIX',
                    'Vol. III, Ch. XIX',
                    ('CHAPTER XIX.\n\n\nHap', 0, 0),
                    'CHAPTER XIX.')]}}

# Independently audited ledger counts per pinned source.
EXPECTED_LEDGER = {105: {'envelope': 2, 'front_matter': 2, 'chapter_heading': 24, 'edition_marks': 1, 'terminal_matter': 1},
    121: {'envelope': 2, 'front_matter': 2, 'chapter_heading': 32, 'note_marker': 1, 'note_body': 1, 'editor_notice': 1},
    158: {'envelope': 2, 'front_matter': 2, 'chapter_heading': 58, 'terminal_matter': 1},
    42671: {'envelope': 2, 'transcriber_note': 4, 'front_matter': 10, 'chapter_heading': 61, 'terminal_matter': 2}}

# Expected note markers per referring unit, in printed order. Her one footnote is in Northanger Abbey.
NOTE_GROUPS = {105: [], 121: [('ch03','1')], 158: [], 42671: []}
# Every asterisk inside the envelope, by what it is.
ASTERISKS = {105: {}, 121: {}, 158: {}, 42671: {'separator': 30, 'transcriber_note': 5}}
# Exact heading detection, independent of the unit table: every match outside other apparatus is a
# stripped heading. Lines in KEPT are hers (letters, salutations, signatures, a charade, a quoted
# entry): they match no heading pattern, and each must survive exactly once.
HEADING_PATTERNS = {105: (r'(?m)^(CHAPTER [IVXL]+\.)$',),
    121: (r'(?m)^(ADVERTISEMENT BY THE AUTHORESS, TO NORTHANGER ABBEY)$', r'(?m)^(CHAPTER \d+)$'),
    158: (r'(?m)^(VOLUME [IVX]+)$', r'(?m)^(CHAPTER [IVXL]+)$'),
    42671: (r'(?m)^(CHAPTER [IVXL]+\.)$',)}
KEPT = {105: ('“ELLIOT OF KELLYNCH HALL.', '“MY DEAR ANNE,', '“MARY M——.', '“WM. ELLIOT.”', 'F. W.'),
    121: (),
    158: ('CHARADE.', '“A. W.”', '[_To Mrs. Weston_.]', 'MY DEAR MADAM,', 'F. C. WESTON CHURCHILL.'),
    42671: ('"CAROLINE BINGLEY."', 'DEAR SIR,', 'WILLIAM COLLINS."', '"FITZWILLIAM DARCY."', '"MY DEAR HARRIET,', '"LYDIA BENNET."',
            '"MY DEAR SIR,', '"MY DEAR BROTHER,', '"EDW. GARDINER."', '"E. GARDINER."', '"MY DEAR NIECE,', '"M. GARDINER."',
            '"DEAR SIR,', '"MY DEAR LIZZY,')}
CONTAMINATION = {
    'envelope': ('*** START OF','*** END OF','Project Gutenberg','[eBook #'),
    'front_matter': ('by Jane Austen','Contents','In Three Volumes','By the Author of','Printed for T. Egerton','Military Library',
                     'PRIDE & PREJUDICE.','PRIDE AND PREJUDICE:','[Illustration','Belle Assemblee','VICARAGE HOUSE','MATLOCK','DOVE-DALE','(1803)','(1818)'),
    'transcriber_note': ('Transcriber','HTML version','42671-h','superscription','^{'),
    'editor_notice': ('A NOTE ON THE TEXT','Signet Classic','Crosbie'),
    'note_body': ('Vide a letter','Rambler.'),
    'note_marker': ('[1]',),
    'edition_marks': ('End of volume one',),
    'terminal_matter': ('END OF VOL','END OF THE SECOND VOLUME','FINIS','Finis'),
    # Exact heading paragraphs are checked separately, not as prose substrings.
    'chapter_heading': (),
}
EXCEPTIONS = {105: ['(End of volume one.) -> edition_marks','Finis -> terminal_matter'],121: [],158: ['FINIS -> terminal_matter'],
    42671: ['END OF VOL. I. -> terminal_matter','END OF THE SECOND VOLUME. -> terminal_matter']}
SEP = re.compile(r'(?m)^[ \t]*(?:\*[ \t]+){4}\*[ \t]*$')

def require(ok, message):
    if not ok: raise ValueError(message)

def sha(data): return hashlib.sha256(data).hexdigest()
def compact(t): return ''.join(c for c in t if not c.isspace())
def flat(t): return ' '.join(t.split())

def locate(s, pair):
    (m,l,r),(m2,l2,r2)=pair
    x=unique(s,m)+l; y=unique(s,m2)+len(m2)-r2
    require(x<y, 'Reversed or empty marker region')
    return x,y

def render(t):
    # Preserve paragraph order and separator lines exactly; flatten other wraps.
    paras=[]
    for p in re.split(r'\n[ \t]*\n',t):
        if not p.strip(): continue
        if SEP.fullmatch(p): paras.append(p); continue
        paras.append(flat(p))
    return '\n\n'.join(paras)

def strip_source(n,s):
    spec=SOURCES[n]; start,end=envelope(s); require(start<end,'Envelope order')
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger=Ledger(s); ledger.add(0,start,'envelope'); ledger.add(end,len(s),'envelope')
    for category,pair in spec['strips']:
        x,y=locate(s,pair); require(start<=x<y<=end,category); ledger.add(x,y,category)
    units=[]
    for code,title,loc,(marker,left,right),head in spec['units']:
        x=unique(s,marker)+left
        if head is not None:
            require(s.startswith(head,x) and s[x+len(head)]=='\n',f'Heading mismatch: {head}')
            ledger.add(x,x+len(head),'chapter_heading')
        locator=f'{spec["short"]} ({spec["year"]}), {loc}'
        units.append(dict(unit_id=f'{spec["name"]}-{code}',code=code,title=title,locator=locator,start=x,heading=head))
    require([u['start'] for u in units]==sorted(set(u['start'] for u in units)), 'Unit order')
    # Exact-heading check: every pattern match outside other apparatus, and not a kept line of hers,
    # is a heading the recipe strips; every chapter_heading span is one such match.
    found=[];kept=[]
    for pattern in HEADING_PATTERNS[n]:
        for m in re.finditer(pattern,s[start:end]):
            x=start+m.start(1)
            if any(a<=x<b and r['category']!='chapter_heading' for a,b,r in ledger): continue
            if m[1] in KEPT[n]: kept.append(m[1]); continue
            found.append(x)
    expected_headings=sorted(a for a,_,r in ledger if r['category']=='chapter_heading')
    require(sorted(found)==expected_headings,f'pg{n} independent chapter heading detection')
    for i,u in enumerate(units): u['end']=units[i+1]['start'] if i+1<len(units) else end
    def owner(x): return next((u['code'] for u in units if u['start']<=x<u['end']),None)
    inventory=[]; marker_groups={}; body_groups={}; pending=[]; kept_brackets=[]
    located=[]
    for shape,depth,pair,expected_text in spec['brackets']:
        x,y=locate(s,pair); t=s[x:y]; located.append((x,y,depth))
        require(s[x]=='[' and balanced(s,x,'[',']',len(s))==y,'Balanced span mismatch')
        rec=dict(shape=shape,depth=depth,lf_line_range=[ledger.line(x),ledger.line(y-1)],preview=t[:60],end_preview=t[-60:],unit=owner(x))
        if shape=='note_marker':
            require(re.fullmatch(r'\[\d+\]',t) is not None,'Marker shape'); ledger.add(x,y,'note_marker'); marker_groups.setdefault(owner(x),[]).append(t[1:-1])
        elif shape=='note_body (number label)':
            require(re.fullmatch(r'\[\d+\]',t) is not None,'Number label shape')
        elif shape=='kept (hers)':
            require(t==expected_text and s.count(t)==1,'Kept bracket exactness'); kept_brackets.append(t)
        inventory.append(rec)
    # Independent stack scan enumerates EVERY bracket, including outside the envelope.
    stack=[]; observed=[]
    for i,c in enumerate(s):
        if c=='[': stack.append(i)
        elif c==']':
            require(bool(stack),'Unmatched closing bracket'); x=stack.pop(); observed.append((x,i+1,len(stack)))
    require(not stack and sorted(observed)==sorted(located),'Bracket inventory changed')
    ledger.check_overlap()
    for rec,(x,y,depth) in zip(inventory,located):
        if rec['shape']=='kept (hers)':
            require(not any(a<x<b or a<y<=b for a,b,_ in ledger),'Kept bracket stripped'); continue
        expected=rec['shape'].split(' (')[0]
        require(any(a<=x<y<=b and r['category']==expected for a,b,r in ledger),'Bracket not covered: '+str(rec))
    # Note bodies, each independently of its marker: its label from its own opening.
    for a,b,r in ledger:
        if r['category']!='note_body': continue
        m=re.match(r'\[(\d+)\] ',s[a:b]); require(m is not None,'Note body shape'); body_groups.setdefault(owner(a),[]).append(m[1])
    expected={k:v.split() for k,v in NOTE_GROUPS[n]}; require(marker_groups==expected,f'pg{n} marker groups {marker_groups}')
    require(marker_groups==body_groups,f'pg{n} per-chapter note mismatch {body_groups}')
    nums=[v for values in marker_groups.values() for v in values]
    require(nums==[str(i) for i in range(1,len(nums)+1)],'Noncontiguous printed note series')
    # Independent parenthesis scan inside the envelope: every parenthesis is matched.
    depth=0
    for i in range(start,end):
        if s[i]=='(': depth+=1
        elif s[i]==')': depth-=1; require(depth>=0,f'Unmatched ) at LF {ledger.line(i)}')
    require(depth==0,'Unclosed parenthesis')
    # Every asterisk in the envelope is in a printed separator or inside stripped apparatus.
    stars=Counter()
    for i in range(start,end):
        if s[i]!='*': continue
        cat=next((r['category'] for a,b,r in ledger if a<=i<b),None)
        if cat is None:
            line=s[s.rfind('\n',0,i)+1:s.find('\n',i)]; require(SEP.fullmatch(line) is not None,f'Unclassified asterisk at LF {ledger.line(i)}'); cat='separator'
        stars[cat]+=1
    require(dict(stars)==ASTERISKS[n],f'pg{n} asterisk inventory {dict(stars)}')
    def complement(a,b):
        out=[];cursor=a
        for x,y,r in ledger:
            if x>=b or y<=a:continue
            require(a<=x<y<=b,'Strip crosses unit boundary');out.append(s[cursor:x]);cursor=y
        out.append(s[cursor:b]);return ''.join(out)
    clean=[]; bodies_text=[]; unit_report=[]
    for u in units:
        retained=complement(u['start'],u['end']); text=render(retained)
        require(text and compact(text)==compact(retained),'Unit rendering changed text')
        if u['heading'] is not None:
            require(not flat(text).startswith(flat(u['heading'])),f'{u["unit_id"]}: own heading survives at unit start')
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]',text]);bodies_text.append(text)
        unit_report.append(dict(unit_id=u['unit_id'],title=u['title'],heading=u['heading'],date=str(spec['year']),locator=u['locator'],lf_line_range=[ledger.line(u['start']),ledger.line(u['end']-1)],word_count=len(text.split())))
    body='\n\n'.join(bodies_text); payload='\n\n'.join(clean)+'\n'
    require(compact(body)==compact(complement(0,len(s))),'Whole-source complement mismatch')
    counts=Counter(r['category'] for _,_,r in ledger); chars=Counter()
    require(dict(counts)==EXPECTED_LEDGER[n],f'pg{n} unexpected ledger counts: {dict(counts)}')
    for _,_,r in ledger: chars[r['category']]+=r['non_whitespace_chars']
    inside=nc(s[start:end]); kept_chars=nc(body); stripped=sum(v for k,v in chars.items() if k!='envelope')
    require(inside-kept_chars-stripped==0 and nc(s)-kept_chars-sum(chars.values())==0,'Conservation')
    structural=nc(payload)-kept_chars; require(structural==sum(nc(c) for c in clean[::2]),'Structural conservation')
    bad={k:contamination(body,v) for k,v in CONTAMINATION.items()}
    # Chapter headings and their constituent title/number paragraphs are exact
    # contamination terms. Match whole paragraphs to avoid ordinary prose hits.
    heads=[s[a:b] for a,b,r in ledger if r['category']=='chapter_heading']
    heading_terms={flat(p) for h in heads for p in re.split(r'\n[ \t]*\n',h) if p.strip()}
    heading_terms.update(flat(h) for h in heads)
    bad['chapter_heading']=sorted(heading_terms & {flat(p) for p in body.split('\n\n')})
    require(not any(bad.values()),f'pg{n} contamination {bad}')
    require(body.count('[')==body.count(']')==len(kept_brackets),'Bracket contamination')
    for t in kept_brackets: require(body.count(t)==1,'Kept bracket not exactly once')
    # Her own lines that look like apparatus survive, each exactly once as a line.
    lines=[l.strip() for l in complement(start,end).split('\n')]
    for k in KEPT[n]: require(lines.count(k)==1,f'Kept line missing or repeated: {k}')
    # Every stripped span has its exact source text checked absent where the text is
    # unambiguously apparatus, rather than a shared marker or bracket character.
    for x,y,r in ledger:
        if r['category'] in ('note_body','transcriber_note','editor_notice','front_matter','edition_marks','terminal_matter'):
            if SEP.fullmatch(s[x:y]): continue  # a stripped separator row: counted with the separators below
            term=flat(s[x:y])
            if r['category'] in ('front_matter','transcriber_note','terminal_matter') and '\n' not in s[x:y]:
                require(term not in [flat(p) for p in body.split('\n\n')], 'Standalone title survives: '+term)
            else: require(term not in flat(body),'Exact stripped apparatus survives: '+r['category'])
    for e in EXCEPTIONS[n]:
        marker,category=e.rsplit(' -> ',1); x=unique(s,marker)
        require(any(a<=x<b and r['category']==category for a,b,r in ledger),'Exception not stripped as authorised: '+e)
    separators=[]
    for m in SEP.finditer(s,start,end):
        covered=next((r['category'] for a,b,r in ledger if a<=m.start()<m.end()<=b),None)
        separators.append(dict(lf_line=ledger.line(m.start()),text=m[0],category=covered or 'retained'))
    for t,c in Counter(r['text'] for r in separators if r['category']=='retained').items(): require(body.count(t)==c,'Separator formatting/count changed')
    excluded_headings=[dict(category=r['category'],lf_line_range=r['lf_line_range'],text=s[x:y] if r['category']=='front_matter' else s[x:s.find('\n',x) if '\n' in s[x:y] else y]) for x,y,r in ledger if r['category'] in ('front_matter','editor_notice','terminal_matter','edition_marks','transcriber_note')]
    excluded_headings.sort(key=lambda h:h['lf_line_range'])
    return payload,dict(excluded_headings=excluded_headings,source_sha256=spec['sha256'],raw_bytes=spec['bytes'],units=unit_report,headings=[dict(unit_id=owner(a),text=s[a:b],lf_line=ledger.line(a),lf_line_range=[ledger.line(a),ledger.line(b-1)],category='chapter_heading') for a,b,r in ledger if r['category']=='chapter_heading'],stripped_spans=[r for _,_,r in ledger],ledger_counts=dict(counts),category_non_whitespace_chars=dict(chars),bracket_inventory=inventory,bracket_shapes=dict(Counter(r['shape'] for r in inventory)),asterisks=dict(stars),footnotes=dict(markers=marker_groups,bodies=body_groups,count=len(nums),sequence_valid=True),kept_lines=list(KEPT[n]),kept_brackets=kept_brackets,carets=body.count('^'),decorative_separators=separators,exceptions=EXCEPTIONS[n],pending=pending,conservation=dict(source_non_whitespace_chars=nc(s),envelope_non_whitespace_chars=inside,clean_non_whitespace_chars=kept_chars,inside_stripped_non_whitespace_chars=stripped,all_stripped_non_whitespace_chars=sum(chars.values()),difference=inside-kept_chars-stripped,whole_source_difference=nc(s)-kept_chars-sum(chars.values()),structural_non_whitespace_chars=structural),retained_character_sequence_passed=True,contamination=dict(passed=True,matches=bad),clean_sha256=sha(payload.encode()))

def main():
    results={}
    manifest=json.loads((BASE/'manifest.json').read_bytes())
    require(manifest['figure_id']=='jane_austen','Manifest figure mismatch')
    require([(p['gutenberg_number'],p['sha256']) for p in manifest['source_provenance']]==[(n,spec['sha256']) for n,spec in SOURCES.items()],'Manifest pins differ from recipe')
    for n,spec in SOURCES.items():
        path=BASE/f'data/raw/pg{n}.txt';s=load_pinned(path,spec['sha256'],str(BASE/'fetch.sh'))
        raw=path.read_bytes();require(len(raw)==spec['bytes'] and raw.count(b'\r\n')==raw.count(b'\n') and '\r' not in s,'Bytes/CRLF mismatch')
        results[spec['name']]=strip_source(n,s)
    require(sum(len(r['units']) for _,r in results.values())==172,'Total units')
    require(sum(len(r['bracket_inventory']) for _,r in results.values())==11,'Total brackets')
    expected_exclusions=[f'{name}: {cat}: {count} spans' for name,(_,r) in results.items() for cat,count in r['ledger_counts'].items()]
    require(manifest['exclusions']==expected_exclusions,'Manifest exclusions differ from ledger')
    dest=BASE/'data/clean';dest.mkdir(parents=True,exist_ok=True);report={}
    for name,(clean,r) in results.items():
        (dest/f'{name}.txt').write_bytes(clean.encode());report[name]=r
        print(f'{name}: raw SHA-256 {r["source_sha256"]}; conservation {r["conservation"]}; units {len(r["units"])}; footnotes {r["footnotes"]["count"]}; stripped spans {len(r["stripped_spans"])}; clean SHA-256 {r["clean_sha256"]}')
    (BASE/'data/strip_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print(f'Total units: {sum(len(r["units"]) for r in report.values())}; brackets: {sum(len(r["bracket_inventory"]) for r in report.values())}; asterisks: {sum(sum(r["asterisks"].values()) for r in report.values())}; PENDING: {sum(len(r["pending"]) for r in report.values())}')

if __name__=='__main__': main()
