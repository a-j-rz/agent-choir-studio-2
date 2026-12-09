"""Verify pinned Wollstonecraft sources and strip only authorised apparatus, from repository root."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique

BASE = Path('corpora/mary_wollstonecraft')
# Audited literal start/end contexts. Each tuple is (exact marker, left trim, right trim).
# The trims select the intended span within a unique context, never a line number.
SOURCES = \
{3420: {'name': 'woman',
        'work': 'A Vindication of the Rights of Woman',
        'short': 'A Vindication of the Rights of Woman',
        'year': 1792,
        'sha256': '7d79652f43541759d8ff0ce467372fa4a534d3f9dc32013e01ca99ea04b286a8',
        'bytes': 538225,
        'strips': [('envelope_exception', (('Ver.12.12.00*END*', 0, 0), ('Ver.12.12.00*END*', 0, 0))),
                   ('transcriber_note',
                    (('Ver.12.12.00*END*\n\n\n\n\nThis etext was produced by', 22, 0),
                     ('>\n\n\n\n\n\nA VINDICATION OF THE RIGHTS OF WOMAN,', 0, 43))),
                   ('front_matter',
                    (('A VINDICATION OF THE RIGHTS OF WOMAN,\nWI', 0, 0),
                     ('ITH A BIOGRAPHICAL SKETCH OF THE AUTHOR.', 0, 0))),
                   ('front_matter',
                    (('CONTENTS.\n\n\nINTRODUCTION.\n\nCHAPTER 1.  T', 0, 0),
                     ('RS MAY NATURALLY BE\nEXPECTED TO PRODUCE.', 0, 0))),
                   ('transcriber_note', (('8 April, 2001', 0, 0), ('8 April, 2001', 0, 0))),
                   ('editor_introduction',
                    (('A BRIEF SKETCH OF THE LIFE OF MARY WOLLS', 0, 0),
                     ('engaging sense feminine in\nher manners."', 0, 0))),
                   ('front_matter',
                    (('VINDICATION OF THE RIGHTS OF WOMAN.', 0, 0),
                     ('VINDICATION OF THE RIGHTS OF WOMAN.', 0, 0))),
                   ('chapter_heading', (('SECTION 5.1.', 0, 0), ('SECTION 5.1.', 0, 0))),
                   ('chapter_heading', (('SECTION 5.2.', 0, 0), ('SECTION 5.2.', 0, 0))),
                   ('chapter_heading', (('SECTION 5.3.', 0, 0), ('SECTION 5.3.', 0, 0))),
                   ('chapter_heading', (('SECTION 5.4.', 0, 0), ('SECTION 5.4.', 0, 0))),
                   ('chapter_heading', (('SECTION 5.5.', 0, 0), ('SECTION 5.5.', 0, 0))),
                   ('chapter_heading', (('SECTION 13.1.', 0, 0), ('SECTION 13.1.', 0, 0))),
                   ('chapter_heading', (('SECTION 13.2.', 0, 0), ('SECTION 13.2.', 0, 0))),
                   ('chapter_heading', (('SECTION 13.3.', 0, 0), ('SECTION 13.3.', 0, 0))),
                   ('chapter_heading', (('SECTION 13.4.', 0, 0), ('SECTION 13.4.', 0, 0))),
                   ('chapter_heading', (('SECTION 13.5.', 0, 0), ('SECTION 13.5.', 0, 0))),
                   ('chapter_heading', (('SECTION 13.6.', 0, 0), ('SECTION 13.6.', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  A lively writer, I cannot r', 0, 0),
                     ('urned of forty have to do in the world.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  Men of abilities scatter se', 0, 0),
                     ('of arbitrary power is not very distant.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  A respectable old man gives', 0, 0),
                     (' Day\'s "Sandford and Merton," Volume 3.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  "I once knew a young person', 0, 0),
                     ('t disgusted him."\nRousseau\'s "Emilius.")', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  What is to be the consequen', 0, 0),
                     ('\nindependent of worldly considerations.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  Can you?--Can you? would be', 0, 0),
                     ('were it drawled out in a whining voice.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  Let women once acquire good', 0, 0),
                     ('f what use will it be how to\nemploy it.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  "He is the free man, whom TRUTH makes free!"  Cowper.)', 0, 0),
                     ('(*Footnote.  "He is the free man, whom TRUTH makes free!"  Cowper.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  I mean to use a word that c', 0, 0),
                     (' more than\nchastity, the sexual virtue.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  A person is not to act in t', 0, 0),
                     ('opriety;--another word for convenience.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  Coinciding in opinion with ', 0, 0),
                     ('oting her sentiments to support my own.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  See an excellent essay on t', 0, 0),
                     ('auld, in Miscellaneous pieces in Prose.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  I have sometimes, when incl', 0, 0),
                     ('sh materials\ngiving them life and heat?)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  "Such is the country-maiden', 0, 0),
                     ('e;\nFor custom conquers fear and shame.")', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  Modesty, is the graceful ca', 0, 0),
                     ('hfulness, the charm of vivacious youth.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  The poor moth fluttering round a candle, burns its\nwings.)', 0, 0),
                     ('(*Footnote.  The poor moth fluttering round a candle, burns its\nwings.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  I remember to have met with', 0, 0),
                     ('hief;\nfor a modest woman never did so!")', 0, 0))),
                   ('note_body',
                    (('(Footnote.  The behaviour of many newly ', 0, 0),
                     (', without its\nreceiving any solid fuel.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  I allude to various biograp', 0, 0),
                     ("ticularly to Boswell's Life of Johnson.)", 0, 0))),
                   ('note_body',
                    (('(*Footnote.  I myself heard a little gir', 0, 0),
                     ('rent, without doing violence to reason?)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  Treating this part of the s', 0, 0),
                     ('te bishop\nof Autun on public Education.)', 0, 0))),
                   ('note_body',
                    (('(*Footnote.  I am not now alluding to th', 0, 0),
                     ('fy the heart without the help of fancy.)', 0, 0))),
                   ('envelope_exception',
                    (('l the ardour of youth.\n\n>From the same source flo', 24, 24),
                     ('l the ardour of youth.\n\n>From the same source flo', 24, 24))),
                   ('envelope_exception',
                    (('titious circumstances.\n\n>From whence arises the e', 24, 24),
                     ('titious circumstances.\n\n>From whence arises the e', 24, 24))),
                   ('envelope_exception',
                    (('ehaviour of a courtier?\n>From this situation, und', 24, 24),
                     ('ehaviour of a courtier?\n>From this situation, und', 24, 24))),
                   ('envelope_exception',
                    (('STABLISHED IN SOCIETY.\n\n>From the respect paid to', 24, 24),
                     ('STABLISHED IN SOCIETY.\n\n>From the respect paid to', 24, 24))),
                   ('envelope_exception',
                    (('t\nin the clear stream.\n\n>From the clear stream of', 24, 24),
                     ('t\nin the clear stream.\n\n>From the clear stream of', 24, 24))),
                   ('envelope_exception',
                    (('pretend to such power.\n\n>From the whole tenor of ', 24, 24),
                     ('pretend to such power.\n\n>From the whole tenor of ', 24, 24))),
                   ('envelope_exception',
                    (('universally respected.\n\n>From the tyranny of man,', 24, 24),
                     ('universally respected.\n\n>From the tyranny of man,', 24, 24)))],
        'brackets': [('envelope', 0, (('[eBook #3420]', 0, 0), ('[eBook #3420]', 0, 0)), None)],
        'marks': [('note_marker',
                   ((' bloom of beauty is over*, I presume that RATIONA', 24, 24),
                    (' bloom of beauty is over*, I presume that RATIONA', 24, 24))),
                  ('note_marker',
                   ((' snatched by open force.*  And this baneful\nlurki', 24, 24),
                    (' snatched by open force.*  And this baneful\nlurki', 24, 24))),
                  ('note_marker',
                   (('ble authority to reason.*\n\n(*Footnote.  A respect', 24, 24),
                    ('ble authority to reason.*\n\n(*Footnote.  A respect', 24, 24))),
                  ('note_marker',
                   (('otes of the learned\npig.*\n\n(*Footnote.  "I once k', 24, 24),
                    ('otes of the learned\npig.*\n\n(*Footnote.  "I once k', 24, 24))),
                  ('note_marker',
                   (("inality\nof their error'.*  As they are not in a c", 24, 24),
                    ("inality\nof their error'.*  As they are not in a c", 24, 24))),
                  ('note_marker',
                   ((' you find in your hearts* to despoil the gentle, ', 24, 24),
                    (' you find in your hearts* to despoil the gentle, ', 24, 24))),
                  ('note_marker',
                   (('playing your good sense.*  It will be thought you', 24, 24),
                    ('playing your good sense.*  It will be thought you', 24, 24))),
                  ('note_marker',
                   ((' free who will be\nfree!"*\n\n(*Footnote.  "He is th', 24, 24),
                    (' free who will be\nfree!"*\n\n(*Footnote.  "He is th', 24, 24))),
                  ('note_marker',
                   (('particular, whose virtue* is built on mutual prej', 24, 24),
                    ('particular, whose virtue* is built on mutual prej', 24, 24))),
                  ('note_marker',
                   (('he opinion of the world.*\n\n(*Footnote.  A person ', 24, 24),
                    ('he opinion of the world.*\n\n(*Footnote.  A person ', 24, 24))),
                  ('note_marker',
                   (('he reader to weigh them.*\n\n(*Footnote.  Coincidin', 24, 24),
                    ('he reader to weigh them.*\n\n(*Footnote.  Coincidin', 24, 24))),
                  ('note_marker',
                   (('without losing your way.*\n\n(*Footnote.  See an ex', 24, 24),
                    ('without losing your way.*\n\n(*Footnote.  See an ex', 24, 24))),
                  ('note_marker',
                   (('\nsubtile electric fluid,* how little power do we ', 24, 24),
                    ('\nsubtile electric fluid,* how little power do we ', 24, 24))),
                  ('note_marker',
                   (('anges it into assurance.*\n\n(*Footnote.  "Such is ', 24, 24),
                    ('anges it into assurance.*\n\n(*Footnote.  "Such is ', 24, 24))),
                  ('note_marker',
                   (('ng bashfulness of youth.*\n\n(*Footnote.  Modesty, ', 24, 24),
                    ('ng bashfulness of youth.*\n\n(*Footnote.  Modesty, ', 24, 24))),
                  ('note_marker',
                   (('y into folly--into vice;* and the dreadful reckon', 24, 24),
                    ('y into folly--into vice;* and the dreadful reckon', 24, 24))),
                  ('note_marker',
                   (('as childish as immodest.*\n\n(*Footnote.  I remembe', 24, 24),
                    ('as childish as immodest.*\n\n(*Footnote.  I remembe', 24, 24))),
                  ('note_marker',
                   (('on, or ingenious malice.*\n\n(*Footnote.  I allude ', 24, 24),
                    ('on, or ingenious malice.*\n\n(*Footnote.  I allude ', 24, 24))),
                  ('note_marker',
                   (('er hair was ill-dressed,* or she had lost more mo', 24, 24),
                    ('er hair was ill-dressed,* or she had lost more mo', 24, 24))),
                  ('note_marker',
                   (('and open to all\nclasses.*  A sufficient number of', 24, 24),
                    ('and open to all\nclasses.*  A sufficient number of', 24, 24))),
                  ('note_marker',
                   (('tronly grace of history,* whilst men carry the sa', 24, 24),
                    ('tronly grace of history,* whilst men carry the sa', 24, 24))),
                  ('PENDING',
                   (('o voluptuous\nenjoyments.)\n\nMen will probably stil', 24, 24),
                    ('o voluptuous\nenjoyments.)\n\nMen will probably stil', 24, 24)))],
        'units': [('dedication',
                   'Dedication',
                   'Dedication',
                   ('TO\n\nM. TALLEYRAND PERIGORD,\n\nLATE BISHOP', 0, 0),
                   None),
                  ('introduction',
                   'Introduction',
                   'Introduction',
                   ('W.\n\n\nINTRODUCTION.', 5, 0),
                   'INTRODUCTION.'),
                  ('ch01',
                   'THE RIGHTS AND INVOLVED DUTIES OF MANKIND CONSIDERED.',
                   'Ch. I',
                   ('CHAPTER 1.\n\nTHE RIGHTS AND INVOLVED DUTIES OF MANKIND CONSIDERED.', 0, 0),
                   'CHAPTER 1.\n\nTHE RIGHTS AND INVOLVED DUTIES OF MANKIND CONSIDERED.'),
                  ('ch02',
                   'THE PREVAILING OPINION OF A SEXUAL CHARACTER DISCUSSED.',
                   'Ch. II',
                   ('CHAPTER 2.\n\nTHE PREVAILING OPINION OF A SEXUAL CHARACTER DISCUSSED.', 0, 0),
                   'CHAPTER 2.\n\nTHE PREVAILING OPINION OF A SEXUAL CHARACTER DISCUSSED.'),
                  ('ch03',
                   'THE SAME SUBJECT CONTINUED.',
                   'Ch. III',
                   ('CHAPTER 3.\n\nTHE SAME SUBJECT CONTINUED.', 0, 0),
                   'CHAPTER 3.\n\nTHE SAME SUBJECT CONTINUED.'),
                  ('ch04',
                   'OBSERVATIONS ON THE STATE OF DEGRADATION TO WHICH WOMAN IS REDUCED BY VARIOUS CAUSES.',
                   'Ch. IV',
                   ('CHAPTER 4.\n'
                    '\n'
                    'OBSERVATIONS ON THE STATE OF DEGRADATION TO WHICH WOMAN IS REDUCED\n'
                    'BY VARIOUS CAUSES.',
                    0,
                    0),
                   'CHAPTER 4.\n'
                   '\n'
                   'OBSERVATIONS ON THE STATE OF DEGRADATION TO WHICH WOMAN IS REDUCED\n'
                   'BY VARIOUS CAUSES.'),
                  ('ch05',
                   'ANIMADVERSIONS ON SOME OF THE WRITERS WHO HAVE RENDERED WOMEN OBJECTS OF PITY, BORDERING '
                   'ON CONTEMPT.',
                   'Ch. V',
                   ('CHAPTER 5.\n'
                    '\n'
                    'ANIMADVERSIONS ON SOME OF THE WRITERS WHO HAVE RENDERED WOMEN\n'
                    'OBJECTS OF PITY, BORDERING ON CONTEMPT.',
                    0,
                    0),
                   'CHAPTER 5.\n'
                   '\n'
                   'ANIMADVERSIONS ON SOME OF THE WRITERS WHO HAVE RENDERED WOMEN\n'
                   'OBJECTS OF PITY, BORDERING ON CONTEMPT.'),
                  ('ch06',
                   'THE EFFECT WHICH AN EARLY ASSOCIATION OF IDEAS HAS UPON THE CHARACTER.',
                   'Ch. VI',
                   ('CHAPTER 6.\n\nTHE EFFECT WHICH AN EARLY ASSOCIATION OF IDEAS HAS UPON THE\nCHARACTER.',
                    0,
                    0),
                   'CHAPTER 6.\n\nTHE EFFECT WHICH AN EARLY ASSOCIATION OF IDEAS HAS UPON THE\nCHARACTER.'),
                  ('ch07',
                   'MODESTY COMPREHENSIVELY CONSIDERED AND NOT AS A SEXUAL VIRTUE.',
                   'Ch. VII',
                   ('CHAPTER 7.\n\nMODESTY COMPREHENSIVELY CONSIDERED AND NOT AS A SEXUAL VIRTUE.', 0, 0),
                   'CHAPTER 7.\n\nMODESTY COMPREHENSIVELY CONSIDERED AND NOT AS A SEXUAL VIRTUE.'),
                  ('ch08',
                   'MORALITY UNDERMINED BY SEXUAL NOTIONS OF THE IMPORTANCE OF A GOOD REPUTATION.',
                   'Ch. VIII',
                   ('CHAPTER 8.\n'
                    '\n'
                    'MORALITY UNDERMINED BY SEXUAL NOTIONS OF THE IMPORTANCE OF A GOOD\n'
                    'REPUTATION.',
                    0,
                    0),
                   'CHAPTER 8.\n'
                   '\n'
                   'MORALITY UNDERMINED BY SEXUAL NOTIONS OF THE IMPORTANCE OF A GOOD\n'
                   'REPUTATION.'),
                  ('ch09',
                   'OF THE PERNICIOUS EFFECTS WHICH ARISE FROM THE UNNATURAL DISTINCTIONS ESTABLISHED IN '
                   'SOCIETY.',
                   'Ch. IX',
                   ('CHAPTER 9.\n'
                    '\n'
                    'OF THE PERNICIOUS EFFECTS WHICH ARISE FROM THE UNNATURAL\n'
                    'DISTINCTIONS ESTABLISHED IN SOCIETY.',
                    0,
                    0),
                   'CHAPTER 9.\n'
                   '\n'
                   'OF THE PERNICIOUS EFFECTS WHICH ARISE FROM THE UNNATURAL\n'
                   'DISTINCTIONS ESTABLISHED IN SOCIETY.'),
                  ('ch10',
                   'PARENTAL AFFECTION.',
                   'Ch. X',
                   ('CHAPTER 10.\n\nPARENTAL AFFECTION.', 0, 0),
                   'CHAPTER 10.\n\nPARENTAL AFFECTION.'),
                  ('ch11',
                   'DUTY TO PARENTS.',
                   'Ch. XI',
                   ('CHAPTER 11.\n\nDUTY TO PARENTS.', 0, 0),
                   'CHAPTER 11.\n\nDUTY TO PARENTS.'),
                  ('ch12',
                   'ON NATIONAL EDUCATION.',
                   'Ch. XII',
                   ('CHAPTER 12.\n\nON NATIONAL EDUCATION.', 0, 0),
                   'CHAPTER 12.\n\nON NATIONAL EDUCATION.'),
                  ('ch13',
                   'SOME INSTANCES OF THE FOLLY WHICH THE IGNORANCE OF WOMEN GENERATES; WITH CONCLUDING '
                   'REFLECTIONS ON THE MORAL IMPROVEMENT THAT A REVOLUTION IN FEMALE MANNERS MIGHT NATURALLY '
                   'BE EXPECTED TO PRODUCE.',
                   'Ch. XIII',
                   ('CHAPTER 13.\n'
                    '\n'
                    'SOME INSTANCES OF THE FOLLY WHICH THE IGNORANCE OF WOMEN GENERATES;\n'
                    'WITH CONCLUDING REFLECTIONS ON THE MORAL IMPROVEMENT THAT A\n'
                    'REVOLUTION IN FEMALE MANNERS MIGHT NATURALLY BE EXPECTED TO\n'
                    'PRODUCE.',
                    0,
                    0),
                   'CHAPTER 13.\n'
                   '\n'
                   'SOME INSTANCES OF THE FOLLY WHICH THE IGNORANCE OF WOMEN GENERATES;\n'
                   'WITH CONCLUDING REFLECTIONS ON THE MORAL IMPROVEMENT THAT A\n'
                   'REVOLUTION IN FEMALE MANNERS MIGHT NATURALLY BE EXPECTED TO\n'
                   'PRODUCE.')]},
 3529: {'name': 'letters',
        'work': 'Letters Written During a Short Residence in Sweden, Norway, and Denmark',
        'short': 'Letters Written During a Short Residence in Sweden, Norway, and Denmark',
        'year': 1796,
        'sha256': '08b02c44465bed5b5e8b4920032486e7594da7d3dc874630b7ea7e49e3a4d49d',
        'bytes': 314544,
        'strips': [('front_matter',
                    (("CASSELL'S NATIONAL LIBRARY.\n\n\n\n\nLETTERS\n", 0, 0),
                     (', _PARIS_, _NEW YORK & MELBOURNE_.\n1889.', 0, 0))),
                   ('editor_introduction',
                    (('INTRODUCTION.\n\n\nMary Wollstonecraft was ', 0, 0),
                     ('oo faithful disciple of Rousseau.\n\nH. M.', 0, 0)))],
        'brackets': [('envelope', 0, (('[eBook #3529]', 0, 0), ('[eBook #3529]', 0, 0)), None)],
        'marks': [],
        'units': [('l01', 'Letter I', 'Letter I', ('LETTER I.', 0, 0), 'LETTER I.'),
                  ('l02', 'Letter II', 'Letter II', ('LETTER II.', 0, 0), 'LETTER II.'),
                  ('l03', 'Letter III', 'Letter III', ('LETTER III.', 0, 0), 'LETTER III.'),
                  ('l04', 'Letter IV', 'Letter IV', ('LETTER IV.', 0, 0), 'LETTER IV.'),
                  ('l05', 'Letter V', 'Letter V', ('LETTER V.', 0, 0), 'LETTER V.'),
                  ('l06', 'Letter VI', 'Letter VI', ('LETTER VI.', 0, 0), 'LETTER VI.'),
                  ('l07', 'Letter VII', 'Letter VII', ('LETTER VII.', 0, 0), 'LETTER VII.'),
                  ('l08', 'Letter VIII', 'Letter VIII', ('LETTER VIII.', 0, 0), 'LETTER VIII.'),
                  ('l09', 'Letter IX', 'Letter IX', ('LETTER IX.', 0, 0), 'LETTER IX.'),
                  ('l10', 'Letter X', 'Letter X', ('LETTER X.', 0, 0), 'LETTER X.'),
                  ('l11', 'Letter XI', 'Letter XI', ('LETTER XI.', 0, 0), 'LETTER XI.'),
                  ('l12', 'Letter XII', 'Letter XII', ('LETTER XII.', 0, 0), 'LETTER XII.'),
                  ('l13', 'Letter XIII', 'Letter XIII', ('LETTER XIII.', 0, 0), 'LETTER XIII.'),
                  ('l14', 'Letter XIV', 'Letter XIV', ('LETTER XIV.', 0, 0), 'LETTER XIV.'),
                  ('l15', 'Letter XV', 'Letter XV', ('LETTER XV.', 0, 0), 'LETTER XV.'),
                  ('l16', 'Letter XVI', 'Letter XVI', ('LETTER XVI.', 0, 0), 'LETTER XVI.'),
                  ('l17', 'Letter XVII', 'Letter XVII', ('LETTER XVII.', 0, 0), 'LETTER XVII.'),
                  ('l18',
                   'Letter XVIII.--COPENHAGEN',
                   'Letter XVIII',
                   ('LETTER XVIII.--COPENHAGEN.', 0, 0),
                   'LETTER XVIII.--COPENHAGEN.'),
                  ('l19', 'Letter XIX', 'Letter XIX', ('LETTER XIX.', 0, 0), 'LETTER XIX.'),
                  ('l20', 'Letter XX', 'Letter XX', ('LETTER XX.', 0, 0), 'LETTER XX.'),
                  ('l21', 'Letter XXI', 'Letter XXI', ('LETTER XXI.', 0, 0), 'LETTER XXI.'),
                  ('l22', 'Letter XXII', 'Letter XXII', ('LETTER XXII.', 0, 0), 'LETTER XXII.'),
                  ('l23', 'Letter XXIII', 'Letter XXIII', ('LETTER XXIII.', 0, 0), 'LETTER XXIII.'),
                  ('l24', 'Letter XXIV', 'Letter XXIV', ('LETTER XXIV.', 0, 0), 'LETTER XXIV.'),
                  ('l25', 'Letter XXV', 'Letter XXV', ('LETTER XXV.', 0, 0), 'LETTER XXV.'),
                  ('appendix', 'Appendix', 'Appendix', ('APPENDIX.', 0, 0), 'APPENDIX.')]},
 62757: {'name': 'men',
         'work': 'A Vindication of the Rights of Men',
         'short': 'A Vindication of the Rights of Men',
         'year': 1790,
         'sha256': 'a51dad8ea8392905e4abf1316fa6eb5e918b40076be71139f99f5834bb8ea7d5',
         'bytes': 171692,
         'strips': [('front_matter',
                     (('A\n                              VINDICAT', 0, 0),
                      ('                             M. DCC. XC.', 0, 0))),
                    ('front_matter',
                     (('           M. DCC. XC.\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24),
                      ('           M. DCC. XC.\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24))),
                    ('front_matter',
                     (('              THE END.\n\n-----\n\nFootnote 1:\n\n  As reli', 24, 24),
                      ('              THE END.\n\n-----\n\nFootnote 1:\n\n  As reli', 24, 24))),
                    ('front_matter',
                     (('at is done in France.’\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24),
                      ('at is done in France.’\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24))),
                    ('terminal_matter', (('THE END.', 0, 0), ('THE END.', 0, 0))),
                    ('note_body',
                     (('Footnote 1:\n\n  As religion is included i', 0, 0),
                      ('sh to\n  guard against misrepresentation.', 0, 0))),
                    ('note_body',
                     (('Footnote 2:\n\n  See Mr. Burke’s Bills for œconomical reform.', 0, 0),
                      ('Footnote 2:\n\n  See Mr. Burke’s Bills for œconomical reform.', 0, 0))),
                    ('note_body', (('Footnote 3:\n\n  Page 15.', 0, 0), ('Footnote 3:\n\n  Page 15.', 0, 0))),
                    ('note_body',
                     (('Footnote 4:\n\n  ‘The doctrine of _heredit', 0, 0),
                      ('t for the law is not a part of my creed.', 0, 0))),
                    ('note_body',
                     (('Footnote 5:\n\n  Page 113.', 0, 0), ('Footnote 5:\n\n  Page 113.', 0, 0))),
                    ('note_body',
                     (('Footnote 6:\n\n  As you ironically observe, p. 114.', 0, 0),
                      ('Footnote 6:\n\n  As you ironically observe, p. 114.', 0, 0))),
                    ('note_body',
                     (('Footnote 7:\n\n  In July, when he first su', 0, 0),
                      ('full scope\n  to your declamatory powers.', 0, 0))),
                    ('note_body',
                     (('Footnote 8:\n\n  This quotation is not mar', 0, 0),
                      ('ommas, because it is not\n  exact. P. 11.', 0, 0))),
                    ('note_body',
                     (('Footnote 9:\n\n  Page 106.', 0, 0), ('Footnote 9:\n\n  Page 106.', 0, 0))),
                    ('note_body',
                     (('Footnote 10:\n\n  I do not now mean to dis', 0, 0),
                      ('ife, like men, by the medium of\n  death.', 0, 0))),
                    ('note_body',
                     (('Footnote 11:\n\n  Page 128.', 0, 0), ('Footnote 11:\n\n  Page 128.', 0, 0))),
                    ('note_body',
                     (('Footnote 12:\n\n  Page 129.', 0, 0), ('Footnote 12:\n\n  Page 129.', 0, 0))),
                    ('note_body',
                     (('Footnote 13:\n\n  _Vide_ Reflections, p. 1', 0, 0),
                      ('riests; and with _respect_ to nobility.”', 0, 0))),
                    ('note_body',
                     (('Footnote 14:\n\n  Page 137.', 0, 0), ('Footnote 14:\n\n  Page 137.', 0, 0))),
                    ('note_body',
                     (('Footnote 15:\n\n  ‘When the people have em', 0, 0),
                      ('nd infirmities, is to be found.’ P. 140.', 0, 0))),
                    ('note_body',
                     (('Footnote 16:\n\n  Page 140.', 0, 0), ('Footnote 16:\n\n  Page 140.', 0, 0))),
                    ('note_body',
                     (('Footnote 17:\n\n  Page 148.', 0, 0), ('Footnote 17:\n\n  Page 148.', 0, 0))),
                    ('note_body',
                     (('Footnote 18:\n\n  Page 51. ‘If the last ge', 0, 0),
                      ('ve been taught\n  to respect yourselves.’', 0, 0))),
                    ('note_body',
                     (('Footnote 19:\n\n  Page 53. ‘If diffident o', 0, 0),
                      ('en new examples of wisdom to the world.’', 0, 0))),
                    ('note_body',
                     (('Footnote 20:\n\n  Page 49. ‘Always acting ', 0, 0),
                      ('the first acquirers of any distinction!’', 0, 0))),
                    ('note_body',
                     (('Footnote 21:\n\n  Page 6. ‘Being a citizen', 0, 0),
                      ('rable degree, by its _public will_,’ &c.', 0, 0))),
                    ('note_body',
                     (('Footnote 22:\n\n  Page 11. ‘It looks to me', 0, 0),
                      ('hat has hitherto happened in the world.’', 0, 0))),
                    ('note_body',
                     (('Footnote 23:\n\n  Page 50. ‘We procure rev', 0, 0),
                      ('magazines of our rights and privileges.’', 0, 0))),
                    ('note_body',
                     (('Footnote 24:\n\n  _Vide_ Page 210.', 0, 0),
                      ('Footnote 24:\n\n  _Vide_ Page 210.', 0, 0))),
                    ('note_body',
                     (('Footnote 25:\n\n  ‘When men are encouraged', 0, 0),
                      ('e measure of their happiness.’ Page 230.', 0, 0))),
                    ('note_body',
                     (('Footnote 26:\n\n  Page 351.', 0, 0), ('Footnote 26:\n\n  Page 351.', 0, 0))),
                    ('note_body',
                     (('Footnote 27:\n\n  The 6th of October.', 0, 0),
                      ('Footnote 27:\n\n  The 6th of October.', 0, 0))),
                    ('note_body',
                     (('Footnote 28:\n\n  Page 118. ‘It is not cle', 0, 0),
                      (' a concern\n  in what is done in France.’', 0, 0))),
                    ('transcriber_note',
                     (('TRANSCRIBER’S NOTES\n\n\n 1. P. 92, changed', 0, 0),
                      (' Enclosed italics font in _underscores_.', 0, 0)))],
         'brackets': [('envelope', 0, (('[eBook #62757]', 0, 0), ('[eBook #62757]', 0, 0)), None),
                      ('note_marker', 0, (('[1]', 0, 0), ('[1]', 0, 0)), None),
                      ('note_marker', 0, (('[2]', 0, 0), ('[2]', 0, 0)), None),
                      ('note_marker', 0, (('[3]', 0, 0), ('[3]', 0, 0)), None),
                      ('note_marker', 0, (('[4]', 0, 0), ('[4]', 0, 0)), None),
                      ('note_marker', 0, (('[5]', 0, 0), ('[5]', 0, 0)), None),
                      ('note_marker', 0, (('[6]', 0, 0), ('[6]', 0, 0)), None),
                      ('note_marker', 0, (('[7]', 0, 0), ('[7]', 0, 0)), None),
                      ('note_marker', 0, (('[8]', 0, 0), ('[8]', 0, 0)), None),
                      ('note_marker', 0, (('[9]', 0, 0), ('[9]', 0, 0)), None),
                      ('note_marker', 0, (('[10]', 0, 0), ('[10]', 0, 0)), None),
                      ('note_marker', 0, (('[11]', 0, 0), ('[11]', 0, 0)), None),
                      ('note_marker', 0, (('[12]', 0, 0), ('[12]', 0, 0)), None),
                      ('note_marker', 0, (('[13]', 0, 0), ('[13]', 0, 0)), None),
                      ('note_marker', 0, (('[14]', 0, 0), ('[14]', 0, 0)), None),
                      ('note_marker', 0, (('[15]', 0, 0), ('[15]', 0, 0)), None),
                      ('note_marker', 0, (('[16]', 0, 0), ('[16]', 0, 0)), None),
                      ('note_marker', 0, (('[17]', 0, 0), ('[17]', 0, 0)), None),
                      ('note_marker', 0, (('[18]', 0, 0), ('[18]', 0, 0)), None),
                      ('note_marker', 0, (('[19]', 0, 0), ('[19]', 0, 0)), None),
                      ('note_marker', 0, (('[20]', 0, 0), ('[20]', 0, 0)), None),
                      ('note_marker', 0, (('[21]', 0, 0), ('[21]', 0, 0)), None),
                      ('note_marker', 0, (('[22]', 0, 0), ('[22]', 0, 0)), None),
                      ('note_marker', 0, (('[23]', 0, 0), ('[23]', 0, 0)), None),
                      ('note_marker', 0, (('[24]', 0, 0), ('[24]', 0, 0)), None),
                      ('note_marker', 0, (('[25]', 0, 0), ('[25]', 0, 0)), None),
                      ('note_marker', 0, (('[26]', 0, 0), ('[26]', 0, 0)), None),
                      ('note_marker', 0, (('[27]', 0, 0), ('[27]', 0, 0)), None),
                      ('note_marker', 0, (('[28]', 0, 0), ('[28]', 0, 0)), None)],
         'marks': [],
         'units': [('advertisement',
                    'Advertisement',
                    'Advertisement',
                    ('ADVERTISEMENT.', 0, 0),
                    'ADVERTISEMENT.'),
                   ('letter',
                    'A Letter to the Right Honourable Edmund Burke',
                    'Letter',
                    ('A\n'
                     '                                 LETTER\n'
                     '                                 TO THE\n'
                     '                    _Right Honourable EDMUND BURKE_.',
                     0,
                     0),
                    'A\n'
                    '                                 LETTER\n'
                    '                                 TO THE\n'
                    '                    _Right Honourable EDMUND BURKE_.')]},
 67466: {'name': 'daughters',
         'work': 'Thoughts on the Education of Daughters',
         'short': 'Thoughts on the Education of Daughters',
         'year': 1787,
         'sha256': '15ea68540ce6de9e565eff6cc0cfadd550d70a4c3bb5ae75bb2e03df5afe3804',
         'bytes': 113575,
         'strips': [('front_matter',
                     (('THOUGHTS\n\n                              ', 0, 0),
                      ('                          M DCC LXXXVII.', 0, 0))),
                    ('front_matter',
                     (('CONTENTS\n\n PREFACE\n The NURSERY\n MORAL D', 0, 0),
                      ('CARD-PLAYING\n THE THEATRE\n PUBLIC PLACES', 0, 0))),
                    ('front_matter',
                     (('THOUGHTS\n                               ', 0, 0),
                      ('                              DAUGHTERS.', 0, 0))),
                    ('front_matter',
                     (('------------------------------------------------------------------------', 0, 0),
                      ('------------------------------------------------------------------------', 0, 0))),
                    ('terminal_matter', (('FINIS.', 0, 0), ('FINIS.', 0, 0))),
                    ('transcriber_note',
                     (('TRANSCRIBER’S NOTES\n\n\n 1. P. 97, changed', 0, 0),
                      ('   curly braces, e.g. M^r. or M^{ister}.', 0, 0)))],
         'brackets': [('envelope', 0, (('[eBook #67466]', 0, 0), ('[eBook #67466]', 0, 0)), None)],
         'marks': [],
         'units': [('preface', 'Preface', 'Preface', ('PREFACE.', 0, 0), 'PREFACE.'),
                   ('ch01', 'THE NURSERY.', 'THE NURSERY', ('THE NURSERY.', 0, 0), 'THE NURSERY.'),
                   ('ch02',
                    'MORAL DISCIPLINE.',
                    'MORAL DISCIPLINE',
                    ('MORAL DISCIPLINE.', 0, 0),
                    'MORAL DISCIPLINE.'),
                   ('ch03',
                    'EXTERIOR ACCOMPLISHMENTS.',
                    'EXTERIOR ACCOMPLISHMENTS',
                    ('EXTERIOR ACCOMPLISHMENTS.', 0, 0),
                    'EXTERIOR ACCOMPLISHMENTS.'),
                   ('ch04',
                    'ARTIFICIAL MANNERS.',
                    'ARTIFICIAL MANNERS',
                    ('ARTIFICIAL MANNERS.', 0, 0),
                    'ARTIFICIAL MANNERS.'),
                   ('ch05', 'DRESS.', 'DRESS', ('DRESS.', 0, 0), 'DRESS.'),
                   ('ch06', 'THE FINE ARTS.', 'THE FINE ARTS', ('THE FINE ARTS.', 0, 0), 'THE FINE ARTS.'),
                   ('ch07', 'READING.', 'READING', ('READING.', 0, 0), 'READING.'),
                   ('ch08',
                    'BOARDING-SCHOOLS.',
                    'BOARDING-SCHOOLS',
                    ('BOARDING-SCHOOLS.', 0, 0),
                    'BOARDING-SCHOOLS.'),
                   ('ch09', 'THE TEMPER.', 'THE TEMPER', ('THE TEMPER.', 0, 0), 'THE TEMPER.'),
                   ('ch10',
                    'UNFORTUNATE SITUATION OF FEMALES, FASHIONABLY EDUCATED, AND LEFT WITHOUT A FORTUNE.',
                    'UNFORTUNATE SITUATION OF FEMALES, FASHIONABLY EDUCATED, AND LEFT WITHOUT A FORTUNE',
                    ('UNFORTUNATE SITUATION OF FEMALES, FASHIONABLY EDUCATED, AND LEFT WITHOUT\n'
                     '                               A FORTUNE.',
                     0,
                     0),
                    'UNFORTUNATE SITUATION OF FEMALES, FASHIONABLY EDUCATED, AND LEFT WITHOUT\n'
                    '                               A FORTUNE.'),
                   ('ch11', 'LOVE.', 'LOVE', ('LOVE.', 0, 0), 'LOVE.'),
                   ('ch12', 'MATRIMONY.', 'MATRIMONY', ('MATRIMONY.', 0, 0), 'MATRIMONY.'),
                   ('ch13',
                    'DESULTORY THOUGHTS.',
                    'DESULTORY THOUGHTS',
                    ('DESULTORY THOUGHTS.', 0, 0),
                    'DESULTORY THOUGHTS.'),
                   ('ch14',
                    'THE BENEFITS WHICH ARISE FROM DISAPPOINTMENTS.',
                    'THE BENEFITS WHICH ARISE FROM DISAPPOINTMENTS',
                    ('THE BENEFITS WHICH ARISE FROM DISAPPOINTMENTS.', 0, 0),
                    'THE BENEFITS WHICH ARISE FROM DISAPPOINTMENTS.'),
                   ('ch15',
                    'ON THE TREATMENT OF SERVANTS.',
                    'ON THE TREATMENT OF SERVANTS',
                    ('ON THE TREATMENT OF SERVANTS.', 0, 0),
                    'ON THE TREATMENT OF SERVANTS.'),
                   ('ch16',
                    'THE OBSERVANCE OF SUNDAY.',
                    'THE OBSERVANCE OF SUNDAY',
                    ('THE OBSERVANCE OF SUNDAY.', 0, 0),
                    'THE OBSERVANCE OF SUNDAY.'),
                   ('ch17',
                    'ON THE MISFORTUNE OF FLUCTUATING PRINCIPLES.',
                    'ON THE MISFORTUNE OF FLUCTUATING PRINCIPLES',
                    ('ON THE MISFORTUNE OF FLUCTUATING PRINCIPLES.', 0, 0),
                    'ON THE MISFORTUNE OF FLUCTUATING PRINCIPLES.'),
                   ('ch18', 'BENEVOLENCE.', 'BENEVOLENCE', ('BENEVOLENCE.', 0, 0), 'BENEVOLENCE.'),
                   ('ch19', 'CARD-PLAYING.', 'CARD-PLAYING', ('CARD-PLAYING.', 0, 0), 'CARD-PLAYING.'),
                   ('ch20', 'THE THEATRE.', 'THE THEATRE', ('THE THEATRE.', 0, 0), 'THE THEATRE.'),
                   ('ch21', 'PUBLIC PLACES.', 'PUBLIC PLACES', ('PUBLIC PLACES.', 0, 0), 'PUBLIC PLACES.')]},
 68724: {'name': 'revolution',
         'work': 'An Historical and Moral View of the Origin and Progress of the French Revolution',
         'short': 'An Historical and Moral View of the French Revolution',
         'year': 1794,
         'sha256': 'fc063fcb642258c90962b51d2a1a1398b01dfc3f3f2cd011347594954b7125ab',
         'bytes': 645988,
         'strips': [('front_matter',
                     (('[Illustration: Mary Wollstonecraft]', 0, 0),
                      ('[Illustration: Mary Wollstonecraft]', 0, 0))),
                    ('front_matter',
                     (('AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                          O',
                       0,
                       0),
                      ('          LONDON:\n'
                       '           PRINTED FOR J. JOHNSON, IN ST. PAUL’S CHURCH-YARD.\n'
                       '\n'
                       '                                 1794.',
                       0,
                       0))),
                    ('front_matter',
                     (('CONTENTS.\n\n\n                            ', 0, 0),
                      ('                                 p. 492.', 0, 0))),
                    ('front_matter',
                     (('2.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42),
                      ('2.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42))),
                    ('front_matter',
                     (('l.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42),
                      ('l.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42))),
                    ('front_matter',
                     (('\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                              _',
                       36,
                       36),
                      ('\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                              _',
                       36,
                       36))),
                    ('front_matter',
                     (('e.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42),
                      ('e.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42))),
                    ('front_matter',
                     (('s.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42),
                      ('s.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                                   AN\n'
                       '                       HISTORICAL AND MORAL VIEW\n'
                       '                                 OF THE\n'
                       '                           FRENCH REVOLUTION.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                               _BOOK ',
                       42,
                       42))),
                    ('chapter_heading',
                     (('                        _BOOK I._\n\n\n\n\n                   ', 24, 24),
                      ('                        _BOOK I._\n\n\n\n\n                   ', 24, 24))),
                    ('chapter_heading',
                     (('                        _BOOK II._\n\n\n\n\n                   ', 24, 24),
                      ('                        _BOOK II._\n\n\n\n\n                   ', 24, 24))),
                    ('chapter_heading',
                     (('                        _BOOK III._\n\n\n\n\n                   ', 24, 24),
                      ('                        _BOOK III._\n\n\n\n\n                   ', 24, 24))),
                    ('chapter_heading',
                     (('                        _BOOK IV._\n\n\n\n\n                   ', 24, 24),
                      ('                        _BOOK IV._\n\n\n\n\n                   ', 24, 24))),
                    ('chapter_heading',
                     (('                        _BOOK V._\n\n\n\n\n                   ', 24, 24),
                      ('                        _BOOK V._\n\n\n\n\n                   ', 24, 24))),
                    ('terminal_matter',
                     (('END OF THE FIRST VOLUME.', 0, 0), ('END OF THE FIRST VOLUME.', 0, 0))),
                    ('front_matter',
                     (('D OF THE FIRST VOLUME.\n\n-----\n\nFootnote 1:\n\n  What el', 24, 24),
                      ('D OF THE FIRST VOLUME.\n\n-----\n\nFootnote 1:\n\n  What el', 24, 24))),
                    ('front_matter',
                     (('he same signification.\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24),
                      ('he same signification.\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24))),
                    ('front_matter',
                     (('CATION. 3s. 6d. bound.\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24),
                      ('CATION. 3s. 6d. bound.\n'
                       '\n'
                       '------------------------------------------------------------------------\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '                   ',
                       24,
                       24))),
                    ('note_body',
                     (('Footnote 1:\n\n  What else could be expect', 0, 0),
                      ('\n  to blush for the gospel or the king_.', 0, 0))),
                    ('note_body',
                     (('Footnote 2:\n\n  For example, the receptio', 0, 0),
                      (' rouse\n  the blunted senses of the king.', 0, 0))),
                    ('note_body',
                     (('Footnote 3:\n\n  Memoires du marechal de Richelieu.', 0, 0),
                      ('Footnote 3:\n\n  Memoires du marechal de Richelieu.', 0, 0))),
                    ('note_body',
                     (('Footnote 4:\n\n  In this reply will be fou', 0, 0),
                      ('en standing up in defence of privileges.', 0, 0))),
                    ('note_body',
                     (('Footnote 5:\n\n  It is well known, that fo', 0, 0),
                      ('like the\n  author, a model of impudence.', 0, 0))),
                    ('note_body',
                     (('Footnote 6:\n\n  Since the constituent ass', 0, 0),
                      (' reiterated and contemptuous privations.', 0, 0))),
                    ('note_body',
                     (('Footnote 7:\n\n  Importance of religious opinions.', 0, 0),
                      ('Footnote 7:\n\n  Importance of religious opinions.', 0, 0))),
                    ('note_body',
                     (('Footnote 8:\n\n  ‘The code of étiquette’, ', 0, 0),
                      ('ire of the court and privileged orders.’', 0, 0))),
                    ('note_body',
                     (('Footnote 9:\n\n  Under the reign of Louis ', 0, 0),
                      ('how far human patience can be stretched.', 0, 0))),
                    ('note_body',
                     (('Footnote 10:\n\n  Count Lally-Tolendal.', 0, 0),
                      ('Footnote 10:\n\n  Count Lally-Tolendal.', 0, 0))),
                    ('note_body',
                     (('Footnote 11:\n\n  This was written some months before the death of the queen.', 0, 0),
                      ('Footnote 11:\n\n  This was written some months before the death of the queen.',
                       0,
                       0))),
                    ('note_body',
                     (('Footnote 12:\n\n  Such is ever the conduct of _soi-disant_ patriots.', 0, 0),
                      ('Footnote 12:\n\n  Such is ever the conduct of _soi-disant_ patriots.', 0, 0))),
                    ('note_body',
                     (('Footnote 13:\n\n  This is an event much mo', 0, 0),
                      (' at Paris, than it would be in\n  London.', 0, 0))),
                    ('note_body',
                     (('Footnote 14:\n\n  The mayor.', 0, 0), ('Footnote 14:\n\n  The mayor.', 0, 0))),
                    ('note_body',
                     (('Footnote 15:\n\n  This man, the abbé Lefeb', 0, 0),
                      ('tol close by, that set fire to his hair.', 0, 0))),
                    ('note_body',
                     (('Footnote 16:\n\n  Lally-Tolendal said of L', 0, 0),
                      ('oke of\n  liberty as he had defended it.’', 0, 0))),
                    ('note_body',
                     (('Footnote 17:\n\n  The supplying of Paris w', 0, 0),
                      ('d thus be disgusted with the revolution.', 0, 0))),
                    ('note_body',
                     (('Footnote 18:\n\n  The lamp-posts, which ar', 0, 0),
                      ('much more substantial than\n  in England.', 0, 0))),
                    ('note_body',
                     (('Footnote 19:\n\n  ‘In August 1778,’ says L', 0, 0),
                      (' agreed\n  what ought to be called laws.’', 0, 0))),
                    ('note_body',
                     (('Footnote 20:\n\n  In the Bastille, it is t', 0, 0),
                      ('w creatures had been confined for years.', 0, 0))),
                    ('note_body',
                     (('Footnote 21:\n\n  The cruelties of the hal', 0, 0),
                      (' alone can make\n  men wiser and happier.', 0, 0))),
                    ('note_body',
                     (('Footnote 22:\n\n  Mirabeau appears to have', 0, 0),
                      ('  the flexible backs of habitual slaves.', 0, 0))),
                    ('note_body',
                     (('Footnote 23:\n\n  ‘Let us compare,’ he fur', 0, 0),
                      ('rendered them as cruel as\n  themselves!’', 0, 0))),
                    ('note_body',
                     (('Footnote 24:\n\n  These members seem to ha', 0, 0),
                      ('just estimate of the french\n  character.', 0, 0))),
                    ('note_body',
                     (('Footnote 25:\n\n  Some french wags have la', 0, 0),
                      ('on these decrees passing\n  after dinner.', 0, 0))),
                    ('note_body',
                     (('Footnote 26:\n\n  Lally-Tolendal, in parti', 0, 0),
                      (' of all opinions, and of\n  all hearts.’—', 0, 0))),
                    ('note_body',
                     (('Footnote 27:\n\n  ‘It is worthy of remark,', 0, 0),
                      (' on\n  this gothic idea of their origin.’', 0, 0))),
                    ('note_body',
                     (('Footnote 28:\n\n  It is observable, that t', 0, 0),
                      ('ent manifested by the privileged orders.', 0, 0))),
                    ('note_body',
                     (('Footnote 29:\n\n  See the article 10. ‘No ', 0, 0),
                      ('rb the public order established by law.’', 0, 0))),
                    ('note_body',
                     (('Footnote 30:\n\n  Calonne.', 0, 0), ('Footnote 30:\n\n  Calonne.', 0, 0))),
                    ('note_body',
                     (('Footnote 31:\n\n  In Holland almost all th', 0, 0),
                      ('ll as\n  internal consumption, (as salt).', 0, 0))),
                    ('note_body',
                     (('Footnote 32:\n\n                         ‘', 0, 0),
                      ('                 L’univers t’abandonne!’', 0, 0))),
                    ('note_body',
                     (('Footnote 33:\n\n  They used to lie to be owned in a conspicuous part of the city.',
                       0,
                       0),
                      ('Footnote 33:\n\n  They used to lie to be owned in a conspicuous part of the city.',
                       0,
                       0))),
                    ('note_body',
                     (('Footnote 34:\n\n  There are upwards of thirty scattered throughout the city.', 0, 0),
                      ('Footnote 34:\n\n  There are upwards of thirty scattered throughout the city.',
                       0,
                       0))),
                    ('note_body',
                     (('Footnote 35:\n\n  I use this word accordin', 0, 0),
                      ('ress so forcibly the same signification.', 0, 0))),
                    ('front_matter',
                     (('_Lately published_,\n\n                   ', 0, 0),
                      (' on\n    FEMALE EDUCATION. 3s. 6d. bound.', 0, 0))),
                    ('transcriber_note',
                     (('TRANSCRIBER’S NOTES\n\n\n 1. Silently corre', 0, 0),
                      (' Enclosed italics font in _underscores_.', 0, 0)))],
         'brackets': [('envelope', 0, (('[eBook #68724]', 0, 0), ('[eBook #68724]', 0, 0)), None),
                      ('front_matter (covered)',
                       0,
                       (('[Illustration: Mary Wollstonecraft]', 0, 0),
                        ('[Illustration: Mary Wollstonecraft]', 0, 0)),
                       None),
                      ('note_marker', 0, (('[1]', 0, 0), ('[1]', 0, 0)), None),
                      ('note_marker', 0, (('[2]', 0, 0), ('[2]', 0, 0)), None),
                      ('note_marker', 0, (('[3]', 0, 0), ('[3]', 0, 0)), None),
                      ('note_marker', 0, (('[4]', 0, 0), ('[4]', 0, 0)), None),
                      ('note_marker', 0, (('[5]', 0, 0), ('[5]', 0, 0)), None),
                      ('note_marker', 0, (('[6]', 0, 0), ('[6]', 0, 0)), None),
                      ('note_marker', 0, (('[7]', 0, 0), ('[7]', 0, 0)), None),
                      ('note_marker', 0, (('[8]', 0, 0), ('[8]', 0, 0)), None),
                      ('note_marker', 0, (('[9]', 0, 0), ('[9]', 0, 0)), None),
                      ('note_marker', 0, (('[10]', 0, 0), ('[10]', 0, 0)), None),
                      ('note_marker', 0, (('[11]', 0, 0), ('[11]', 0, 0)), None),
                      ('note_marker', 0, (('[12]', 0, 0), ('[12]', 0, 0)), None),
                      ('note_marker', 0, (('[13]', 0, 0), ('[13]', 0, 0)), None),
                      ('note_marker', 0, (('[14]', 0, 0), ('[14]', 0, 0)), None),
                      ('note_marker', 0, (('[15]', 0, 0), ('[15]', 0, 0)), None),
                      ('note_marker', 0, (('[16]', 0, 0), ('[16]', 0, 0)), None),
                      ('note_marker', 0, (('[17]', 0, 0), ('[17]', 0, 0)), None),
                      ('note_marker', 0, (('[18]', 0, 0), ('[18]', 0, 0)), None),
                      ('note_marker', 0, (('[19]', 0, 0), ('[19]', 0, 0)), None),
                      ('note_marker', 0, (('[20]', 0, 0), ('[20]', 0, 0)), None),
                      ('note_marker', 0, (('[21]', 0, 0), ('[21]', 0, 0)), None),
                      ('note_marker', 0, (('[22]', 0, 0), ('[22]', 0, 0)), None),
                      ('note_marker', 0, (('[23]', 0, 0), ('[23]', 0, 0)), None),
                      ('note_marker', 0, (('[24]', 0, 0), ('[24]', 0, 0)), None),
                      ('note_marker', 0, (('[25]', 0, 0), ('[25]', 0, 0)), None),
                      ('note_marker', 0, (('[26]', 0, 0), ('[26]', 0, 0)), None),
                      ('note_marker', 0, (('[27]', 0, 0), ('[27]', 0, 0)), None),
                      ('note_marker', 0, (('[28]', 0, 0), ('[28]', 0, 0)), None),
                      ('note_marker', 0, (('[29]', 0, 0), ('[29]', 0, 0)), None),
                      ('note_marker', 0, (('[30]', 0, 0), ('[30]', 0, 0)), None),
                      ('note_marker', 0, (('[31]', 0, 0), ('[31]', 0, 0)), None),
                      ('note_marker', 0, (('[32]', 0, 0), ('[32]', 0, 0)), None),
                      ('note_marker', 0, (('[33]', 0, 0), ('[33]', 0, 0)), None),
                      ('note_marker', 0, (('[34]', 0, 0), ('[34]', 0, 0)), None),
                      ('note_marker', 0, (('[35]', 0, 0), ('[35]', 0, 0)), None),
                      ('PENDING',
                       -1,
                       (('e large cities of\nEurope] to light up the sparks ', 24, 24),
                        ('e large cities of\nEurope] to light up the sparks ', 24, 24)),
                       None)],
         'marks': [],
         'units': [('advertisement',
                    'Advertisement',
                    'Advertisement',
                    ('ADVERTISEMENT.', 0, 0),
                    'ADVERTISEMENT.'),
                   ('preface', 'Preface', 'Preface', ('PREFACE.', 0, 0), 'PREFACE.'),
                   ('bk1-ch01',
                    'Bk. I, Ch. I',
                    'Bk. I, Ch. I',
                    ('CHAPTER I.\n'
                     'INTRODUCTION. PROGRESS OF SOCIETY. END OF GOVERNMENT. RISE OF POLITICAL\n'
                     ' DISCUSSION AMONGST THE FRENCH. REVOLUTION IN AMERICA. VIRTUE ATTEMPTED\n'
                     'TO BE BUILT ON FALSE PRINCIPLES. THE CROISADES, AND THE AGE OF CHIVALRY.\n'
                     '    ADMINISTRATION OF RICHELIEU, AND OF CARDINAL MAZARIN. THEATRICAL\n'
                     '               ENTERTAINMENTS, AND DRAMATIC POETS OF THE\n'
                     ' FRENCH,—MOLIERE,—CORNEILLE,—RACINE. LOUIS XIV. THE REGENCY. LOUIS XV.',
                     0,
                     0),
                    'CHAPTER I.\n'
                    'INTRODUCTION. PROGRESS OF SOCIETY. END OF GOVERNMENT. RISE OF POLITICAL\n'
                    ' DISCUSSION AMONGST THE FRENCH. REVOLUTION IN AMERICA. VIRTUE ATTEMPTED\n'
                    'TO BE BUILT ON FALSE PRINCIPLES. THE CROISADES, AND THE AGE OF CHIVALRY.\n'
                    '    ADMINISTRATION OF RICHELIEU, AND OF CARDINAL MAZARIN. THEATRICAL\n'
                    '               ENTERTAINMENTS, AND DRAMATIC POETS OF THE\n'
                    ' FRENCH,—MOLIERE,—CORNEILLE,—RACINE. LOUIS XIV. THE REGENCY. LOUIS XV.'),
                   ('bk1-ch02',
                    'Bk. I, Ch. II',
                    'Bk. I, Ch. II',
                    ('CHAPTER II.\n'
                     ' MARIE-ANTOINETTE. LOUIS XVI. ADMINISTRATION OF NECKER, AND OF CALONNE.\n'
                     ' NOTABLES CONVENED. CALONNE DISGRACED,—AND OBLIGED TO FLEE THE KINGDOM.\n'
                     '         HIS CHARACTER. CAUSES OF THE ENSLAVED STATE OF EUROPE.',
                     0,
                     0),
                    'CHAPTER II.\n'
                    ' MARIE-ANTOINETTE. LOUIS XVI. ADMINISTRATION OF NECKER, AND OF CALONNE.\n'
                    ' NOTABLES CONVENED. CALONNE DISGRACED,—AND OBLIGED TO FLEE THE KINGDOM.\n'
                    '         HIS CHARACTER. CAUSES OF THE ENSLAVED STATE OF EUROPE.'),
                   ('bk1-ch03',
                    'Bk. I, Ch. III',
                    'Bk. I, Ch. III',
                    ('CHAPTER III.\n'
                     'ADMINISTRATION OF DE BRIENNE. DISSOLUTION OF THE NOTABLES. LAND TAX AND\n'
                     '  STAMP DUTY RECOMMENDED BY THEM, BUT REFUSED TO BE SANCTIONED BY THE\n'
                     'PARLIAMENT. BED OF JUSTICE. THE PARLIAMENT BANISHED TO TROYES,—BUT SOON\n'
                     'COMPROMISED FOR IT’S RECALL. STRUGGLES OF THE COURT PARTY TO PREVENT THE\n'
                     ' CONVOCATION OF THE STATES-GENERAL. BANISHMENT OF THE DUKE OF ORLEANS,\n'
                     ' AND TWO SPIRITED MEMBERS OF THE PARLIAMENT. COUR PLENIERE. REMARKS ON\n'
                     ' THE PARLIAMENTS. IMPRISONMENT OF THE MEMBERS. DEPUTIES OF THE PROVINCE\n'
                     '   OF BRITANNY SENT TO THE BASTILLE. THE SOLDIERY LET LOOSE UPON THE\n'
                     '                                PEOPLE.',
                     0,
                     0),
                    'CHAPTER III.\n'
                    'ADMINISTRATION OF DE BRIENNE. DISSOLUTION OF THE NOTABLES. LAND TAX AND\n'
                    '  STAMP DUTY RECOMMENDED BY THEM, BUT REFUSED TO BE SANCTIONED BY THE\n'
                    'PARLIAMENT. BED OF JUSTICE. THE PARLIAMENT BANISHED TO TROYES,—BUT SOON\n'
                    'COMPROMISED FOR IT’S RECALL. STRUGGLES OF THE COURT PARTY TO PREVENT THE\n'
                    ' CONVOCATION OF THE STATES-GENERAL. BANISHMENT OF THE DUKE OF ORLEANS,\n'
                    ' AND TWO SPIRITED MEMBERS OF THE PARLIAMENT. COUR PLENIERE. REMARKS ON\n'
                    ' THE PARLIAMENTS. IMPRISONMENT OF THE MEMBERS. DEPUTIES OF THE PROVINCE\n'
                    '   OF BRITANNY SENT TO THE BASTILLE. THE SOLDIERY LET LOOSE UPON THE\n'
                    '                                PEOPLE.'),
                   ('bk1-ch04',
                    'Bk. I, Ch. IV',
                    'Bk. I, Ch. IV',
                    ('CHAPTER IV.\n'
                     '    NECKER RECALLED. HIS CHARACTER. NOTABLES CONVENED A SECOND TIME.\n'
                     '  COALITION OF THE NOBILITY AND CLERGY IN DEFENCE OF THEIR PRIVILEGES.\n'
                     'PROVINCIAL ASSEMBLIES OF THE PEOPLE. POLITICAL PUBLICATIONS IN FAVOUR OF\n'
                     ' THE TIERS-ETAT. GENERAL REFLECTIONS ON REFORM,—ON THE PRESENT STATE OF\n'
                     '                EUROPE,—AND ON THE REVOLUTION IN FRANCE.',
                     0,
                     0),
                    'CHAPTER IV.\n'
                    '    NECKER RECALLED. HIS CHARACTER. NOTABLES CONVENED A SECOND TIME.\n'
                    '  COALITION OF THE NOBILITY AND CLERGY IN DEFENCE OF THEIR PRIVILEGES.\n'
                    'PROVINCIAL ASSEMBLIES OF THE PEOPLE. POLITICAL PUBLICATIONS IN FAVOUR OF\n'
                    ' THE TIERS-ETAT. GENERAL REFLECTIONS ON REFORM,—ON THE PRESENT STATE OF\n'
                    '                EUROPE,—AND ON THE REVOLUTION IN FRANCE.'),
                   ('bk2-ch01',
                    'Bk. II, Ch. I',
                    'Bk. II, Ch. I',
                    ('CHAPTER I.\n'
                     ' RETROSPECTIVE VIEW OF GRIEVANCES IN FRANCE—THE NOBLES—THE MILITARY—THE\n'
                     'CLERGY—THE FARMERS GENERAL. ELECTION OF DEPUTIES TO THE STATES-GENERAL.\n'
                     ' ARTS OF THE COURTIERS. ASSEMBLY OF THE STATES. RIOTS EXCITED AT PARIS.\n'
                     ' OPENING OF THE STATES-GENERAL. THE KING’S SPEECH. ANSWER TO IT BY THE\n'
                     ' KEEPER OF THE SEALS. SPEECH OF MR. NECKER. CONTEST RESPECTING THE MODE\n'
                     'OF ASSEMBLING. TACIT ESTABLISHMENT OF THE LIBERTY OF THE PRESS. ATTEMPT\n'
                     'OF THE COURT TO RESTRAIN IT. THE DEPUTIES DECLARE THEMSELVES A NATIONAL\n'
                     '                               ASSEMBLY.',
                     0,
                     0),
                    'CHAPTER I.\n'
                    ' RETROSPECTIVE VIEW OF GRIEVANCES IN FRANCE—THE NOBLES—THE MILITARY—THE\n'
                    'CLERGY—THE FARMERS GENERAL. ELECTION OF DEPUTIES TO THE STATES-GENERAL.\n'
                    ' ARTS OF THE COURTIERS. ASSEMBLY OF THE STATES. RIOTS EXCITED AT PARIS.\n'
                    ' OPENING OF THE STATES-GENERAL. THE KING’S SPEECH. ANSWER TO IT BY THE\n'
                    ' KEEPER OF THE SEALS. SPEECH OF MR. NECKER. CONTEST RESPECTING THE MODE\n'
                    'OF ASSEMBLING. TACIT ESTABLISHMENT OF THE LIBERTY OF THE PRESS. ATTEMPT\n'
                    'OF THE COURT TO RESTRAIN IT. THE DEPUTIES DECLARE THEMSELVES A NATIONAL\n'
                    '                               ASSEMBLY.'),
                   ('bk2-ch02',
                    'Bk. II, Ch. II',
                    'Bk. II, Ch. II',
                    ('CHAPTER II.\n'
                     '  THE NATIONAL ASSEMBLY PROCEED TO BUSINESS. OPPOSITION OF THE NOBLES,\n'
                     '  BISHOPS, AND COURT. A SEANCE ROYALE PROCLAIMED, AND THE HALL OF THE\n'
                     '   ASSEMBLY SURROUNDED BY SOLDIERS. THE MEMBERS ADJOURN TO THE TENNIS\n'
                     '     COURT, AND VOW NEVER TO SEPARATE TILL A CONSTITUTION SHOULD BE\n'
                     '  COMPLETED. THE MAJORITY OF THE CLERGY AND TWO OF THE NOBLES JOIN THE\n'
                     '  COMMONS. SEANCE ROYALE. THE KING’S SPEECH. SPIRITED BEHAVIOUR OF THE\n'
                     '     ASSEMBLY. SPEECH OF MIRABEAU. PERSONS OF THE DEPUTIES DECLARED\n'
                     ' INVIOLABLE. MINORITY OF THE NOBLES JOIN THE COMMONS. AT THE REQUEST OF\n'
                     '  THE KING, THE MINORITY OF THE CLERGY DO THE SAME,—AND ARE AT LENGTH\n'
                     '    FOLLOWED BY THE MAJORITY OF THE NOBLES—CHARACTER OF THE QUEEN OF\n'
                     '   FRANCE,—OF THE KING,—AND OF THE NOBLES. LECTURES ON LIBERTY AT THE\n'
                     'PALAIS ROYAL. PARIS SURROUNDED BY TROOPS. SPIRIT OF LIBERTY INFUSED INTO\n'
                     'THE SOLDIERS. ELEVEN OF THE FRENCH GUARDS IMPRISONED BECAUSE THEY WOULD\n'
                     ' NOT FIRE ON THE POPULACE, AND LIBERATED BY THE PEOPLE. REMONSTRANCE OF\n'
                     '   THE NATIONAL ASSEMBLY. THE KING PROPOSES TO REMOVE THE ASSEMBLY TO\n'
                     '    NOYON, OR SOISSONS. NECKER DISMISSED. CITY MILITIA PROPOSED. THE\n'
                     '  POPULACE ATTACKED IN THE GARDEN OF THE THUILLERIES BY THE PRINCE OF\n'
                     '                LAMBESC. NOCTURNAL ORGIES AT VERSAILLES.',
                     0,
                     0),
                    'CHAPTER II.\n'
                    '  THE NATIONAL ASSEMBLY PROCEED TO BUSINESS. OPPOSITION OF THE NOBLES,\n'
                    '  BISHOPS, AND COURT. A SEANCE ROYALE PROCLAIMED, AND THE HALL OF THE\n'
                    '   ASSEMBLY SURROUNDED BY SOLDIERS. THE MEMBERS ADJOURN TO THE TENNIS\n'
                    '     COURT, AND VOW NEVER TO SEPARATE TILL A CONSTITUTION SHOULD BE\n'
                    '  COMPLETED. THE MAJORITY OF THE CLERGY AND TWO OF THE NOBLES JOIN THE\n'
                    '  COMMONS. SEANCE ROYALE. THE KING’S SPEECH. SPIRITED BEHAVIOUR OF THE\n'
                    '     ASSEMBLY. SPEECH OF MIRABEAU. PERSONS OF THE DEPUTIES DECLARED\n'
                    ' INVIOLABLE. MINORITY OF THE NOBLES JOIN THE COMMONS. AT THE REQUEST OF\n'
                    '  THE KING, THE MINORITY OF THE CLERGY DO THE SAME,—AND ARE AT LENGTH\n'
                    '    FOLLOWED BY THE MAJORITY OF THE NOBLES—CHARACTER OF THE QUEEN OF\n'
                    '   FRANCE,—OF THE KING,—AND OF THE NOBLES. LECTURES ON LIBERTY AT THE\n'
                    'PALAIS ROYAL. PARIS SURROUNDED BY TROOPS. SPIRIT OF LIBERTY INFUSED INTO\n'
                    'THE SOLDIERS. ELEVEN OF THE FRENCH GUARDS IMPRISONED BECAUSE THEY WOULD\n'
                    ' NOT FIRE ON THE POPULACE, AND LIBERATED BY THE PEOPLE. REMONSTRANCE OF\n'
                    '   THE NATIONAL ASSEMBLY. THE KING PROPOSES TO REMOVE THE ASSEMBLY TO\n'
                    '    NOYON, OR SOISSONS. NECKER DISMISSED. CITY MILITIA PROPOSED. THE\n'
                    '  POPULACE ATTACKED IN THE GARDEN OF THE THUILLERIES BY THE PRINCE OF\n'
                    '                LAMBESC. NOCTURNAL ORGIES AT VERSAILLES.'),
                   ('bk2-ch03',
                    'Bk. II, Ch. III',
                    'Bk. II, Ch. III',
                    ('CHAPTER III.\n'
                     ' PREPARATIONS OF THE PARISIANS FOR THE DEFENCE OF THE CITY. THE GUARDS,\n'
                     '    AND CITY WATCH, JOIN THE CITIZENS. THE ARMED CITIZENS APPOINT A\n'
                     '    COMMANDER IN CHIEF. CONDUCT OF THE NATIONAL ASSEMBLY DURING THE\n'
                     ' DISTURBANCES AT PARIS. THEY PUBLISH A DECLARATION OF RIGHTS,—AND OFFER\n'
                     '  THEIR MEDIATION WITH THE CITIZENS,—WHICH IS HAUGHTILY REFUSED BY THE\n'
                     '  KING. PROCEEDINGS AT PARIS ON THE FOURTEENTH OF JULY. TAKING OF THE\n'
                     '   BASTILLE. THE MAYOR SHOT. PROCEEDINGS OF THE NATIONAL ASSEMBLY AT\n'
                     '    VERSAILLES. APPEARANCE OF THE KING IN THE ASSEMBLY. HIS SPEECH.',
                     0,
                     0),
                    'CHAPTER III.\n'
                    ' PREPARATIONS OF THE PARISIANS FOR THE DEFENCE OF THE CITY. THE GUARDS,\n'
                    '    AND CITY WATCH, JOIN THE CITIZENS. THE ARMED CITIZENS APPOINT A\n'
                    '    COMMANDER IN CHIEF. CONDUCT OF THE NATIONAL ASSEMBLY DURING THE\n'
                    ' DISTURBANCES AT PARIS. THEY PUBLISH A DECLARATION OF RIGHTS,—AND OFFER\n'
                    '  THEIR MEDIATION WITH THE CITIZENS,—WHICH IS HAUGHTILY REFUSED BY THE\n'
                    '  KING. PROCEEDINGS AT PARIS ON THE FOURTEENTH OF JULY. TAKING OF THE\n'
                    '   BASTILLE. THE MAYOR SHOT. PROCEEDINGS OF THE NATIONAL ASSEMBLY AT\n'
                    '    VERSAILLES. APPEARANCE OF THE KING IN THE ASSEMBLY. HIS SPEECH.'),
                   ('bk2-ch04',
                    'Bk. II, Ch. IV',
                    'Bk. II, Ch. IV',
                    ('CHAPTER IV.\n'
                     'REFLECTIONS ON THE CONDUCT OF THE COURT AND KING. INJURIOUS CONSEQUENCES\n'
                     ' OF THE COMPLICATION OF LAWS. GENERAL DIFFUSION OF KNOWLEDGE. STATE OF\n'
                     'CIVILIZATION AMONGST THE ANCIENTS, IT’S PROGRESS. THE CROISADES, AND THE\n'
                     'REFORMATION. EARLY FREEDOM OF BRITAIN. THE BRITISH CONSTITUTION. FATE OF\n'
                     '   LIBERTY IN EUROPE. RUSSIA. DECLINE OF THE ARISTOTELIAN PHILOSOPHY.\n'
                     'DESCARTES. NEWTON. EDUCATION IMPROVED. GERMANY. FREDERIC II. OF PRUSSIA.',
                     0,
                     0),
                    'CHAPTER IV.\n'
                    'REFLECTIONS ON THE CONDUCT OF THE COURT AND KING. INJURIOUS CONSEQUENCES\n'
                    ' OF THE COMPLICATION OF LAWS. GENERAL DIFFUSION OF KNOWLEDGE. STATE OF\n'
                    'CIVILIZATION AMONGST THE ANCIENTS, IT’S PROGRESS. THE CROISADES, AND THE\n'
                    'REFORMATION. EARLY FREEDOM OF BRITAIN. THE BRITISH CONSTITUTION. FATE OF\n'
                    '   LIBERTY IN EUROPE. RUSSIA. DECLINE OF THE ARISTOTELIAN PHILOSOPHY.\n'
                    'DESCARTES. NEWTON. EDUCATION IMPROVED. GERMANY. FREDERIC II. OF PRUSSIA.'),
                   ('bk3-ch01',
                    'Bk. III, Ch. I',
                    'Bk. III, Ch. I',
                    ('CHAPTER I.\n'
                     ' A DEPUTATION OF THE NATIONAL ASSEMBLY ARRIVES AT PARIS. BAILLIE CHOSEN\n'
                     '    MAYOR, AND LA FAYETTE COMMANDER IN CHIEF OF THE NATIONAL GUARDS.\n'
                     '  RESIGNATION OF THE MINISTRY. NECKER RECALLED. THE KING VISITS PARIS.\n'
                     '    CHARACTER OF THE PARISIANS. THE REVOLUTION URGED ON PREMATURELY.\n'
                     ' EMIGRATIONS OF SEVERAL OF THE NOBILITY AND OTHERS. CALONNE ADVISES THE\n'
                     'FRENCH PRINCES TO STIR UP FOREIGN POWERS AGAINST FRANCE. FOULON KILLED.',
                     0,
                     0),
                    'CHAPTER I.\n'
                    ' A DEPUTATION OF THE NATIONAL ASSEMBLY ARRIVES AT PARIS. BAILLIE CHOSEN\n'
                    '    MAYOR, AND LA FAYETTE COMMANDER IN CHIEF OF THE NATIONAL GUARDS.\n'
                    '  RESIGNATION OF THE MINISTRY. NECKER RECALLED. THE KING VISITS PARIS.\n'
                    '    CHARACTER OF THE PARISIANS. THE REVOLUTION URGED ON PREMATURELY.\n'
                    ' EMIGRATIONS OF SEVERAL OF THE NOBILITY AND OTHERS. CALONNE ADVISES THE\n'
                    'FRENCH PRINCES TO STIR UP FOREIGN POWERS AGAINST FRANCE. FOULON KILLED.'),
                   ('bk3-ch02',
                    'Bk. III, Ch. II',
                    'Bk. III, Ch. II',
                    ('CHAPTER II.\n'
                     ' THE DUKE OF LIANCOURT CHOSEN PRESIDENT. THE PEOPLE ARM FOR THE DEFENCE\n'
                     '     OF THE COUNTRY. THE MUNICIPAL OFFICERS APPOINTED UNDER THE OLD\n'
                     'GOVERNMENT SUPERSEDED BY COMMITTEES. SOME PEOPLE TREACHEROUSLY DESTROYED\n'
                     'BY SPRINGING A MINE AT A CIVIC FEAST. THE GENEVESE RESIDENT TAKEN UP BY\n'
                     '  THE PATROL. THE FRENCH SUSPICIOUS OF THE DESIGNS OF BRITAIN. NECKER\n'
                     'RETURNS. GENERAL AMNESTY RESOLVED BY THE ELECTORS OF PARIS. DEBATE ON A\n'
                     '     DECLARATION OF RIGHTS. DECLARATION OF RIGHTS SEPARATE FROM THE\n'
                     ' CONSTITUTION DETERMINED ON. SACRIFICES MADE BY THE NOBLES, CLERGY, &C.',
                     0,
                     0),
                    'CHAPTER II.\n'
                    ' THE DUKE OF LIANCOURT CHOSEN PRESIDENT. THE PEOPLE ARM FOR THE DEFENCE\n'
                    '     OF THE COUNTRY. THE MUNICIPAL OFFICERS APPOINTED UNDER THE OLD\n'
                    'GOVERNMENT SUPERSEDED BY COMMITTEES. SOME PEOPLE TREACHEROUSLY DESTROYED\n'
                    'BY SPRINGING A MINE AT A CIVIC FEAST. THE GENEVESE RESIDENT TAKEN UP BY\n'
                    '  THE PATROL. THE FRENCH SUSPICIOUS OF THE DESIGNS OF BRITAIN. NECKER\n'
                    'RETURNS. GENERAL AMNESTY RESOLVED BY THE ELECTORS OF PARIS. DEBATE ON A\n'
                    '     DECLARATION OF RIGHTS. DECLARATION OF RIGHTS SEPARATE FROM THE\n'
                    ' CONSTITUTION DETERMINED ON. SACRIFICES MADE BY THE NOBLES, CLERGY, &C.'),
                   ('bk3-ch03',
                    'Bk. III, Ch. III',
                    'Bk. III, Ch. III',
                    ('CHAPTER III.\n'
                     '   REFLECTIONS ON THE MEMBERS OF THE NATIONAL ASSEMBLY. SECESSION OF\n'
                     'SEVERAL PSEUDO-PATRIOTS. SOCIETY RIPE FOR IMPROVEMENT THROUGHOUT EUROPE.\n'
                     'WAR NATURAL TO MEN IN A SAVAGE STATE. REMARKS ON THE ORIGIN AND PROGRESS\n'
                     ' OF SOCIETY. THE ARTS—PROPERTY—INEQUALITY OF CONDITIONS—WAR. PICTURE OF\n'
                     '                       MANNERS IN MODERN FRANCE.',
                     0,
                     0),
                    'CHAPTER III.\n'
                    '   REFLECTIONS ON THE MEMBERS OF THE NATIONAL ASSEMBLY. SECESSION OF\n'
                    'SEVERAL PSEUDO-PATRIOTS. SOCIETY RIPE FOR IMPROVEMENT THROUGHOUT EUROPE.\n'
                    'WAR NATURAL TO MEN IN A SAVAGE STATE. REMARKS ON THE ORIGIN AND PROGRESS\n'
                    ' OF SOCIETY. THE ARTS—PROPERTY—INEQUALITY OF CONDITIONS—WAR. PICTURE OF\n'
                    '                       MANNERS IN MODERN FRANCE.'),
                   ('bk4-ch01',
                    'Bk. IV, Ch. I',
                    'Bk. IV, Ch. I',
                    ('CHAPTER I.\n'
                     '    OPINIONS ON THE TRANSACTIONS OF THE FOURTH OF AUGUST. DISORDERS\n'
                     'OCCASIONED BY THOSE TRANSACTIONS. NECKER DEMANDS THE ASSEMBLY’S SANCTION\n'
                     ' TO A LOAN. A LOAN DECREED. TITHES ABOLISHED. DEBATE ON THE DECLARATION\n'
                     '  OF RIGHTS. THE FORMATION OF A CONSTITUTION. DEBATE ON THE EXECUTIVE\n'
                     '  POWER. THE SUSPENSIVE VETO ADOPTED. PRETENDED AND REAL VIEWS OF THE\n'
                     ' COMBINATION OF DESPOTS AGAINST FRANCE. DEBATE ON THE CONSTITUTION OF A\n'
                     '  SENATE. MEANS OF PEACEABLY EFFECTING A REFORM SHOULD MAKE A PART OF\n'
                     '                          EVERY CONSTITUTION.',
                     0,
                     0),
                    'CHAPTER I.\n'
                    '    OPINIONS ON THE TRANSACTIONS OF THE FOURTH OF AUGUST. DISORDERS\n'
                    'OCCASIONED BY THOSE TRANSACTIONS. NECKER DEMANDS THE ASSEMBLY’S SANCTION\n'
                    ' TO A LOAN. A LOAN DECREED. TITHES ABOLISHED. DEBATE ON THE DECLARATION\n'
                    '  OF RIGHTS. THE FORMATION OF A CONSTITUTION. DEBATE ON THE EXECUTIVE\n'
                    '  POWER. THE SUSPENSIVE VETO ADOPTED. PRETENDED AND REAL VIEWS OF THE\n'
                    ' COMBINATION OF DESPOTS AGAINST FRANCE. DEBATE ON THE CONSTITUTION OF A\n'
                    '  SENATE. MEANS OF PEACEABLY EFFECTING A REFORM SHOULD MAKE A PART OF\n'
                    '                          EVERY CONSTITUTION.'),
                   ('bk4-ch02',
                    'Bk. IV, Ch. II',
                    'Bk. IV, Ch. II',
                    ('CHAPTER II.\n'
                     '  OBSERVATIONS ON THE VETO. THE WOMEN OFFER UP THEIR ORNAMENTS TO THE\n'
                     'PUBLIC. DEBATE WHETHER THE SPANISH BRANCH OF THE BOURBONS COULD REIGN IN\n'
                     '  FRANCE. CONDUCT OF THE KING RESPECTING THE DECREES OF THE FOURTH OF\n'
                     'AUGUST. VANITY OF THE FRENCH. DEBATES ON QUARTERING A THOUSAND REGULARS\n'
                     ' AT VERSAILLES. INDIVIDUALS OFFER THEIR JEWELS AND PLATE TO MAKE UP THE\n'
                     'DEFICIENCY OF THE LOAN. THE KING SENDS HIS RICH SERVICE OF PLATE TO THE\n'
                     '  MINT. NECKER’S PROPOSAL FOR EVERY CITIZEN TO GIVE UP A FOURTH OF HIS\n'
                     '      INCOME. SPEECH OF MIRABEAU ON IT. HIS ADDRESS TO THE NATION.',
                     0,
                     0),
                    'CHAPTER II.\n'
                    '  OBSERVATIONS ON THE VETO. THE WOMEN OFFER UP THEIR ORNAMENTS TO THE\n'
                    'PUBLIC. DEBATE WHETHER THE SPANISH BRANCH OF THE BOURBONS COULD REIGN IN\n'
                    '  FRANCE. CONDUCT OF THE KING RESPECTING THE DECREES OF THE FOURTH OF\n'
                    'AUGUST. VANITY OF THE FRENCH. DEBATES ON QUARTERING A THOUSAND REGULARS\n'
                    ' AT VERSAILLES. INDIVIDUALS OFFER THEIR JEWELS AND PLATE TO MAKE UP THE\n'
                    'DEFICIENCY OF THE LOAN. THE KING SENDS HIS RICH SERVICE OF PLATE TO THE\n'
                    '  MINT. NECKER’S PROPOSAL FOR EVERY CITIZEN TO GIVE UP A FOURTH OF HIS\n'
                    '      INCOME. SPEECH OF MIRABEAU ON IT. HIS ADDRESS TO THE NATION.'),
                   ('bk4-ch03',
                    'Bk. IV, Ch. III',
                    'Bk. IV, Ch. III',
                    ('CHAPTER III.\n'
                     '   REFLECTIONS ON THE NEW MODE OF RAISING SUPPLIES. NO JUST SYSTEM OF\n'
                     '  TAXATION YET ESTABLISHED. PAPER MONEY. NECESSITY OF GRADUAL REFORM.',
                     0,
                     0),
                    'CHAPTER III.\n'
                    '   REFLECTIONS ON THE NEW MODE OF RAISING SUPPLIES. NO JUST SYSTEM OF\n'
                    '  TAXATION YET ESTABLISHED. PAPER MONEY. NECESSITY OF GRADUAL REFORM.'),
                   ('bk5-ch01',
                    'Bk. V, Ch. I',
                    'Bk. V, Ch. I',
                    ('CHAPTER I.\n'
                     ' ERROUR OF THE NATIONAL ASSEMBLY IN NEGLECTING TO SECURE THE FREEDOM OF\n'
                     '    FRANCE. IT’S CONDUCT COMPARED WITH THAT OF THE AMERICAN STATES.\n'
                     'NECESSITY OF FORMING A NEW CONSTITUTION AS SOON AS AN OLD GOVERNMENT IS\n'
                     ' DESTROYED. THE DECLARING THE KING INVIOLABLE A WRONG MEASURE. SECURITY\n'
                     '   OF THE FRENCH AGAINST A COUNTERREVOLUTION. THE FLIGHT OF THE KING\n'
                     '                               MEDITATED.',
                     0,
                     0),
                    'CHAPTER I.\n'
                    ' ERROUR OF THE NATIONAL ASSEMBLY IN NEGLECTING TO SECURE THE FREEDOM OF\n'
                    '    FRANCE. IT’S CONDUCT COMPARED WITH THAT OF THE AMERICAN STATES.\n'
                    'NECESSITY OF FORMING A NEW CONSTITUTION AS SOON AS AN OLD GOVERNMENT IS\n'
                    ' DESTROYED. THE DECLARING THE KING INVIOLABLE A WRONG MEASURE. SECURITY\n'
                    '   OF THE FRENCH AGAINST A COUNTERREVOLUTION. THE FLIGHT OF THE KING\n'
                    '                               MEDITATED.'),
                   ('bk5-ch02',
                    'Bk. V, Ch. II',
                    'Bk. V, Ch. II',
                    ('CHAPTER II.\n'
                     'ENTERTAINMENT AT VERSAILLES. THE NATIONAL COCKADE TRAMPLED UNDER FOOT. A\n'
                     'MOB OF WOMEN PROCEED TO THE HOTEL-DE-VILLE—AND THENCE TO VERSAILLES. THE\n'
                     'KING’S REPLY TO THE NATIONAL ASSEMBLY’S REQUEST, THAT HE WOULD SANCTION\n'
                     ' THE DECLARATION OF RIGHTS AND THE FIRST ARTICLES OF THE CONSTITUTION.\n'
                     '  DEBATES ON IT. ARRIVAL OF THE MOB AT VERSAILLES. THE KING RECEIVES A\n'
                     '    DEPUTATION FROM THE WOMEN, AND SANCTIONS THE DECREE FOR THE FREE\n'
                     'CIRCULATION OF GRAIN. THE ASSEMBLY SUMMONED. LA FAYETTE ARRIVES WITH THE\n'
                     ' PARISIAN MILITIA. THE PALACE ATTACKED BY THE MOB—WHO ARE DISPERSED BY\n'
                     'THE NATIONAL GUARDS. REFLECTIONS ON THE CONDUCT OF THE DUKE OF ORLEANS.',
                     0,
                     0),
                    'CHAPTER II.\n'
                    'ENTERTAINMENT AT VERSAILLES. THE NATIONAL COCKADE TRAMPLED UNDER FOOT. A\n'
                    'MOB OF WOMEN PROCEED TO THE HOTEL-DE-VILLE—AND THENCE TO VERSAILLES. THE\n'
                    'KING’S REPLY TO THE NATIONAL ASSEMBLY’S REQUEST, THAT HE WOULD SANCTION\n'
                    ' THE DECLARATION OF RIGHTS AND THE FIRST ARTICLES OF THE CONSTITUTION.\n'
                    '  DEBATES ON IT. ARRIVAL OF THE MOB AT VERSAILLES. THE KING RECEIVES A\n'
                    '    DEPUTATION FROM THE WOMEN, AND SANCTIONS THE DECREE FOR THE FREE\n'
                    'CIRCULATION OF GRAIN. THE ASSEMBLY SUMMONED. LA FAYETTE ARRIVES WITH THE\n'
                    ' PARISIAN MILITIA. THE PALACE ATTACKED BY THE MOB—WHO ARE DISPERSED BY\n'
                    'THE NATIONAL GUARDS. REFLECTIONS ON THE CONDUCT OF THE DUKE OF ORLEANS.'),
                   ('bk5-ch03',
                    'Bk. V, Ch. III',
                    'Bk. V, Ch. III',
                    ('CHAPTER III.\n'
                     '  THE MOB DEMAND THE KING’S REMOVAL TO PARIS. THIS CITY DESCRIBED. THE\n'
                     ' KING REPAIRS TO THE CAPITAL, ESCORTED BY A DEPUTATION OF THE NATIONAL\n'
                     'ASSEMBLY AND THE PARISIAN MILITIA. THE KING’S TITLE CHANGED. PROCEEDINGS\n'
                     '  OF THE NATIONAL ASSEMBLY. REFLECTIONS ON THE DECLARATION OF RIGHTS.',
                     0,
                     0),
                    'CHAPTER III.\n'
                    '  THE MOB DEMAND THE KING’S REMOVAL TO PARIS. THIS CITY DESCRIBED. THE\n'
                    ' KING REPAIRS TO THE CAPITAL, ESCORTED BY A DEPUTATION OF THE NATIONAL\n'
                    'ASSEMBLY AND THE PARISIAN MILITIA. THE KING’S TITLE CHANGED. PROCEEDINGS\n'
                    '  OF THE NATIONAL ASSEMBLY. REFLECTIONS ON THE DECLARATION OF RIGHTS.'),
                   ('bk5-ch04',
                    'Bk. V, Ch. IV',
                    'Bk. V, Ch. IV',
                    ('CHAPTER IV.\n'
                     ' PROGRESS OF REFORM. THE ENCYCLOPEDIA. LIBERTY OF THE PRESS. CAPITALS.\n'
                     ' THE FRENCH NOT PROPERLY QUALIFIED FOR THE REVOLUTION. SAVAGE COMPARED\n'
                     '     WITH CIVILIZED MAN. EFFECTS OF EXTRAVAGANCE—OF COMMERCE—AND OF\n'
                     '        MANUFACTURES. EXCUSE FOR THE FEROCITY OF THE PARISIANS.',
                     0,
                     0),
                    'CHAPTER IV.\n'
                    ' PROGRESS OF REFORM. THE ENCYCLOPEDIA. LIBERTY OF THE PRESS. CAPITALS.\n'
                    ' THE FRENCH NOT PROPERLY QUALIFIED FOR THE REVOLUTION. SAVAGE COMPARED\n'
                    '     WITH CIVILIZED MAN. EFFECTS OF EXTRAVAGANCE—OF COMMERCE—AND OF\n'
                    '        MANUFACTURES. EXCUSE FOR THE FEROCITY OF THE PARISIANS.')]}}

# Independently audited ledger counts per pinned source.
EXPECTED_LEDGER = {3420: {'envelope': 2,
         'chapter_heading': 25,
         'envelope_exception': 8,
         'transcriber_note': 2,
         'front_matter': 3,
         'editor_introduction': 1,
         'note_body': 22,
         'note_marker': 21},
 3529: {'envelope': 2,
        'chapter_heading': 26,
        'front_matter': 1,
        'editor_introduction': 1},
 62757: {'envelope': 2,
         'chapter_heading': 2,
         'front_matter': 4,
         'terminal_matter': 1,
         'note_marker': 28,
         'note_body': 28,
         'transcriber_note': 1},
 67466: {'envelope': 2,
         'chapter_heading': 22,
         'front_matter': 4,
         'terminal_matter': 1,
         'transcriber_note': 1},
 68724: {'envelope': 2,
         'chapter_heading': 25,
         'front_matter': 12,
         'terminal_matter': 1,
         'note_marker': 35,
         'note_body': 35,
         'transcriber_note': 1}}

# Expected note markers per referring unit, in printed order ('*' is an asterisk marker).
NOTE_GROUPS = {3420: [('introduction','*'),('ch01','*'),('ch03','* *'),('ch05','* * * * * * * *'),('ch06','*'),('ch07','* * * *'),('ch08','*'),('ch11','*'),('ch12','*'),('ch13','*')],
    3529: [], 62757: [('letter',' '.join(str(i) for i in range(1,29)))], 67466: [],
    68724: [('bk1-ch01','1 2 3 4 5'),('bk1-ch02','6'),('bk1-ch04','7'),('bk2-ch01','8'),('bk2-ch02','9 10 11 12 13'),('bk2-ch03','14 15 16 17 18 19 20'),
            ('bk2-ch04','21'),('bk3-ch01','22 23'),('bk3-ch02','24 25'),('bk3-ch03','26'),('bk4-ch01','27 28 29'),('bk4-ch02','30'),('bk4-ch03','31'),
            ('bk5-ch02','32 33'),('bk5-ch04','34 35')]}
# Every asterisk inside the envelope, by what it is.
ASTERISKS = {3420: {'envelope_exception': 2, 'note_marker': 21, 'note_body': 21, 'separator': 28}, 3529: {}, 62757: {}, 67466: {}, 68724: {}}
# Exact heading detection, independent of the unit table: every match outside other apparatus is a
# stripped heading. Lines in KEPT are hers: they match no heading pattern or are exempt, and must survive.
HEADING_PATTERNS = {3420: (r'(?m)^(INTRODUCTION\.)$', r'(?m)^(CHAPTER \d+\.)$', r'(?m)^(SECTION \d+\.\d+\.)$'),
    3529: (r'(?m)^(LETTER [IVXL]+\.(?:--[A-Z]+\.)?)$', r'(?m)^(APPENDIX\.)$'),
    62757: (r'(?m)^ *(ADVERTISEMENT\.)$', r'(?m)^ *(A)\n +LETTER\n +TO THE\n'),
    67466: (r'(?m)^ *([A-Z][A-Z ,’-]+(?:\n +[A-Z][A-Z ,’-]+)*\.)$',),
    68724: (r'(?m)^ *(ADVERTISEMENT\.)$', r'(?m)^ *(PREFACE\.)$', r'(?m)^ +(CHAPTER [IVX]+\.)$', r'(?m)^ +(_BOOK [IVX]+\._)$')}
KEPT = {3420: ('M. W.',), 3529: ('DOVER.', 'MARY ----.'), 62757: ('SIR,',), 67466: ('THOMSON.',), 68724: ()}
CONTAMINATION = {
    'envelope': ('*** START OF','*** END OF','Project Gutenberg','[eBook #'),
    'envelope_exception': ('Ver.12.12.00','*END*','>From'),
    'front_matter': ('CONTENTS','BIOGRAPHICAL SKETCH',"CASSELL'S NATIONAL LIBRARY",'CASSELL & COMPANY','PRINTED FOR J. JOHNSON','M. DCC. XC.','M DCC LXXXVII.',
                     'THE SECOND EDITION','VOLUME THE FIRST','_Lately published_','PRICE SIX SHILLINGS','_Where may be had_','[Illustration','-----'),
    'transcriber_note': ('etext was produced','TRANSCRIBER','8 April, 2001','@','Silently corrected'),
    'editor_introduction': ('A BRIEF SKETCH OF THE LIFE','H. M.','Mary Wollstonecraft was born','her afflicted husband'),
    'note_body': ('(*Footnote','(Footnote','Footnote '),
    'note_marker': tuple(f'[{x}]' for x in range(1,36)),
    'terminal_matter': ('THE END.','FINIS.','END OF THE FIRST VOLUME'),
    # Exact heading paragraphs are checked separately, not as prose substrings.
    'chapter_heading': (),
}
EXCEPTIONS = {3420: ['Ver.12.12.00*END* -> envelope_exception','(Footnote. -> note_body',
        '>From the same source flows -> envelope_exception','>From whence arises -> envelope_exception','>From this situation -> envelope_exception',
        '>From the respect paid -> envelope_exception','>From the clear stream -> envelope_exception','>From the whole tenor -> envelope_exception',
        '>From the tyranny of man -> envelope_exception'],3529: [],62757: ['THE END. -> terminal_matter'],
    67466: ['FINIS. -> terminal_matter'],68724: ['END OF THE FIRST VOLUME. -> terminal_matter']}
SEP = re.compile(r'(?m)^[ \t]*(?:\*[ \t]+){4,}\*[ \t]*$')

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
    inventory=[]; marker_groups={}; body_groups={}; pending=[]; unmarked=[]
    located=[]; pending_closers=[]
    for shape,depth,pair,_ in spec['brackets']:
        x,y=locate(s,pair); t=s[x:y]; located.append((x,y,depth))
        if shape=='PENDING':
            require(t==']' and depth==-1,'PENDING bracket shape'); pending_closers.append(x)
            pending.append(dict(file=f'pg{n}.txt',lf_line=ledger.line(x),kind='unmatched ]',preview=flat(s[x-30:x+30])[:60]))
        else: require(s[x]=='[' and balanced(s,x,'[',']',len(s))==y,'Balanced span mismatch')
        rec=dict(shape=shape,depth=depth,lf_line_range=[ledger.line(x),ledger.line(y-1)],preview=t[:60],end_preview=t[-60:],unit=owner(x))
        if shape=='note_marker':
            require(re.fullmatch(r'\[\d+\]',t) is not None,'Marker shape'); ledger.add(x,y,'note_marker'); marker_groups.setdefault(owner(x),[]).append(t[1:-1])
        inventory.append(rec)
    # Independent stack scan enumerates EVERY bracket, including outside the envelope; an
    # unmatched closer is depth -1 and must be a PENDING entry.
    stack=[]; observed=[]
    for i,c in enumerate(s):
        if c=='[': stack.append(i)
        elif c==']':
            if stack: x=stack.pop(); observed.append((x,i+1,len(stack)))
            else: observed.append((i,i+1,-1))
    require(not stack and sorted(observed)==sorted(located),'Bracket inventory changed')
    # Asterisk markers and other single-character marks, each located by exact context.
    for shape,pair in spec['marks']:
        x,y=locate(s,pair); t=s[x:y]
        if shape=='note_marker':
            require(t=='*','Asterisk marker shape'); ledger.add(x,y,'note_marker'); marker_groups.setdefault(owner(x),[]).append('*')
        elif shape=='PENDING':
            require(t==')','PENDING mark shape'); pending_closers.append(x)
            pending.append(dict(file=f'pg{n}.txt',lf_line=ledger.line(x),kind='unmatched )',preview=flat(s[x-30:x+30])[:60]))
    ledger.check_overlap()
    for rec,(x,y,depth) in zip(inventory,located):
        if rec['shape']=='PENDING': continue
        expected=rec['shape'].split(' (')[0]
        require(any(a<=x<y<=b and r['category']==expected for a,b,r in ledger),'Bracket not covered: '+str(rec))
    # Note bodies, each independently of its marker: its label from its own opening.
    bodies=[]
    for a,b,r in ledger:
        if r['category']!='note_body': continue
        t=s[a:b]
        if t.startswith('('):
            require(balanced(s,a,'(',')',end)==b,'Parenthesised note body not balanced')
            if t.startswith('(*Footnote.'): label='*'
            else:
                require(t.startswith('(Footnote.') and '(Footnote. -> note_body' in EXCEPTIONS[n],'Unauthorised note body opening'); label=None
                unmarked.append(a)
                pending.append(dict(file=f'pg{n}.txt',lf_line=ledger.line(a),kind='note body without marker',preview=t[:60]))
        else:
            m=re.match(r'Footnote (\d+):\n',t); require(m is not None,'Note body shape'); label=m[1]
        bodies.append((a,label))
        if label is not None: body_groups.setdefault(owner(a),[]).append(label)
    # Independent parenthesis scan inside the envelope: balanced spans opening a note are exactly
    # the parenthesised note bodies; every unmatched closer is PENDING; nothing is left open.
    stack=[]; note_spans=[]; closers=[]
    for i in range(start,end):
        c=s[i]
        if c=='(': stack.append(i)
        elif c==')':
            if not stack: closers.append(i); continue
            x=stack.pop()
            if s.startswith(('(*Footnote.','(Footnote.'),x): note_spans.append((x,i+1))
    require(not stack,'Unclosed parenthesis')
    require(sorted(closers)==sorted(c for c in pending_closers if s[c]==')'),'Unmatched parenthesis not PENDING')
    require(sorted(note_spans)==sorted((a,b) for a,b,r in ledger if r['category']=='note_body' and s[a]=='('),'Parenthesised note inventory changed')
    expected={k:v.split() for k,v in NOTE_GROUPS[n]}; require(marker_groups==expected,f'pg{n} marker groups {marker_groups}')
    nums=[v for values in marker_groups.values() for v in values]; body_nums=[v for values in body_groups.values() for v in values]
    require(nums==body_nums,f'pg{n} body sequence {body_nums}, markers {nums}')
    if n==3420:
        require(marker_groups==body_groups,'Per-chapter note mismatch')
        # Asterisk notes alternate: each marker, then its body, before the next marker.
        events=sorted([(x,'m') for x,_,r in ledger if r['category']=='note_marker']+[(a,'b' if l else 'u') for a,l in bodies])
        require(''.join(e for _,e in events).replace('u','')=='mb'*len(nums),'Asterisk note order')
    else:
        require(nums==[str(i) for i in range(1,len(nums)+1)],'Noncontiguous printed note series')
    require(len(unmarked)==sum(e.startswith('(Footnote.') for e in EXCEPTIONS[n]),'Unmarked note bodies')
    # Every asterisk in the envelope is a marker, inside a note body, in a printed separator,
    # or in the stripped envelope exception.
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
        if u['code']=='dedication':
            first=unique(s,'TO\n\nM. TALLEYRAND PERIGORD,');last=unique(s,'Yours respectfully,\n\nM. W.')+len('Yours respectfully,\n\nM. W.')
            require(text==render(s[first:last]),'Dedication contains non-dedication text')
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
    require(body.count('[')==0 and body.count(']')==sum(s[c]==']' for c in pending_closers),'Bracket contamination')
    # Her own lines that look like apparatus survive, each exactly once as a paragraph or line.
    lines=[l.strip() for l in complement(start,end).split('\n')]
    for k in KEPT[n]: require(lines.count(k)==1,f'Kept line missing or repeated: {k}')
    # Every stripped span has its exact source text checked absent where the text is
    # unambiguously apparatus, rather than a shared marker or bracket character.
    for x,y,r in ledger:
        if r['category'] in ('note_body','transcriber_note','editor_introduction','front_matter','envelope_exception'):
            term=flat(s[x:y])
            if r['category']=='front_matter' and '\n' not in s[x:y]:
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
    excluded_headings=[dict(category=r['category'],lf_line_range=r['lf_line_range'],text=s[x:y] if r['category']=='front_matter' else s[x:s.find('\n',x) if '\n' in s[x:y] else y]) for x,y,r in ledger if r['category'] in ('front_matter','editor_introduction','terminal_matter','envelope_exception','transcriber_note')]
    excluded_headings.sort(key=lambda h:h['lf_line_range'])
    pending.sort(key=lambda p:p['lf_line'])
    return payload,dict(excluded_headings=excluded_headings,source_sha256=spec['sha256'],raw_bytes=spec['bytes'],units=unit_report,headings=[dict(unit_id=owner(a),text=s[a:b],lf_line=ledger.line(a),lf_line_range=[ledger.line(a),ledger.line(b-1)],category='chapter_heading') for a,b,r in ledger if r['category']=='chapter_heading'],stripped_spans=[r for _,_,r in ledger],ledger_counts=dict(counts),category_non_whitespace_chars=dict(chars),bracket_inventory=inventory,bracket_shapes=dict(Counter(r['shape'] for r in inventory)),asterisks=dict(stars),footnotes=dict(markers=marker_groups,bodies=body_groups,count=len(nums),bodies_without_marker=len(unmarked),sequence_valid=True),kept_lines=list(KEPT[n]),carets=body.count('^'),decorative_separators=separators,exceptions=EXCEPTIONS[n],pending=pending,conservation=dict(source_non_whitespace_chars=nc(s),envelope_non_whitespace_chars=inside,clean_non_whitespace_chars=kept_chars,inside_stripped_non_whitespace_chars=stripped,all_stripped_non_whitespace_chars=sum(chars.values()),difference=inside-kept_chars-stripped,whole_source_difference=nc(s)-kept_chars-sum(chars.values()),structural_non_whitespace_chars=structural),retained_character_sequence_passed=True,contamination=dict(passed=True,matches=bad),clean_sha256=sha(payload.encode()))

def main():
    results={}
    manifest=json.loads((BASE/'manifest.json').read_bytes())
    require(manifest['figure_id']=='mary_wollstonecraft','Manifest figure mismatch')
    require([(p['gutenberg_number'],p['sha256']) for p in manifest['source_provenance']]==[(n,spec['sha256']) for n,spec in SOURCES.items()],'Manifest pins differ from recipe')
    for n,spec in SOURCES.items():
        path=BASE/f'data/raw/pg{n}.txt';s=load_pinned(path,spec['sha256'],str(BASE/'fetch.sh'))
        raw=path.read_bytes();require(len(raw)==spec['bytes'] and raw.count(b'\r\n')==raw.count(b'\n') and '\r' not in s,'Bytes/CRLF mismatch')
        results[spec['name']]=strip_source(n,s)
    require(sum(len(r['units']) for _,r in results.values())==85,'Total units')
    require(sum(len(r['bracket_inventory']) for _,r in results.values())==70,'Total brackets')
    expected_exclusions=[f'{name}: {cat}: {count} spans' for name,(_,r) in results.items() for cat,count in r['ledger_counts'].items()]
    require(manifest['exclusions']==expected_exclusions,'Manifest exclusions differ from ledger')
    dest=BASE/'data/clean';dest.mkdir(parents=True,exist_ok=True);report={}
    for name,(clean,r) in results.items():
        (dest/f'{name}.txt').write_bytes(clean.encode());report[name]=r
        print(f'{name}: raw SHA-256 {r["source_sha256"]}; conservation {r["conservation"]}; units {len(r["units"])}; footnotes {r["footnotes"]["count"]}; stripped spans {len(r["stripped_spans"])}; clean SHA-256 {r["clean_sha256"]}')
    (BASE/'data/strip_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print(f'Total units: {sum(len(r["units"]) for r in report.values())}; brackets: {sum(len(r["bracket_inventory"]) for r in report.values())}; asterisks: {sum(sum(r["asterisks"].values()) for r in report.values())}; PENDING: {sum(len(r["pending"]) for r in report.values())}')

if __name__=='__main__': main()
