"""Verify pinned Mill sources and strip only authorised apparatus, from repository root."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique

BASE = Path('corpora/john_stuart_mill')
# Audited literal start/end contexts. Each tuple is (exact marker, left trim, right trim).
# The trims select the intended span within a unique context, never a line number.
SOURCES = \
{34901: {'name': 'liberty',
         'work': 'On Liberty',
         'short': 'On Liberty',
         'year': 1859,
         'sha256': '9ecc51191d7ba36f99b0f17b2f60ed54c3929577856f47f0616d8f198422b657',
         'bytes': 331030,
         'strips': [('front_matter',
                     (('On Liberty.\n'
                       '\n'
                       'By John Stuart Mill.\n'
                       '\n'
                       'With an Introduction by W. L. Courtney, LL.D.\n'
                       '\n'
                       'The Walt',
                       0,
                       0),
                      ('.\n'
                       '\n'
                       'The Walter Scott Publishing Co., Ltd.\n'
                       'London and Felling-on-Tyne\n'
                       'New York and Melbourne',
                       0,
                       0))),
                    ('editor_introduction',
                     (('INTRODUCTION.\n'
                       '\n'
                       '\n'
                       'I.\n'
                       '\n'
                       'John Stuart Mill was born on 20th May 1806. He was a delicate child, a',
                       0,
                       0),
                      ('Autobiography_, pp. 246, 247.\n'
                       '\n'
                       '[5] Cf. an instructive page in the _Autobiography_, p. 252.',
                       0,
                       0))),
                    ('front_matter',
                     (('CONTENTS.\n'
                       '\n'
                       '\n'
                       'CHAPTER I.\n'
                       '                                            PAGE\n'
                       'INTRODUCTORY      ',
                       0,
                       0),
                      ('                        140\n'
                       '\n'
                       '\n'
                       'CHAPTER V.\n'
                       '\n'
                       'APPLICATIONS                                 177',
                       0,
                       0))),
                    ('epigraph',
                     (('The grand, leading principle, towards which every argument\n'
                       'unfolded in these pages directl',
                       0,
                       0),
                      ('opment in its richest\n'
                       'diversity.--WILHELM VON HUMBOLDT: _Sphere and Duties of\n'
                       'Government_.',
                       0,
                       0))),
                    ('front_matter', (('ON LIBERTY.', 0, 0), ('ON LIBERTY.', 0, 0))),
                    ('note_heading',
                     (('sly strive towards it.\n\nFOOTNOTES:\n\n[6] These words had sc', 24, 24),
                      ('sly strive towards it.\n\nFOOTNOTES:\n\n[6] These words had sc', 24, 24))),
                    ('note_heading',
                     (('naccustomed to\nsee it.\n\nFOOTNOTES:\n\n[11] _The Sphere and D', 24, 24),
                      ('naccustomed to\nsee it.\n\nFOOTNOTES:\n\n[11] _The Sphere and D', 24, 24))),
                    ('note_heading', (('FOOTNOTE:', 0, 0), ('FOOTNOTE:', 0, 0))),
                    ('note_body',
                     (('[6] These words had scarcely been written, when, as if to give them an\n'
                       'emphatic contradict',
                       0,
                       0),
                      ('rcise of self-defence, can\n'
                       'legitimately punish attacks directed against its own existence.',
                       0,
                       0))),
                    ('note_body',
                     (('[7] Thomas Pooley, Bodmin Assizes, July 31, 1857. In December following,\n'
                       'he received a fre',
                       0,
                       0),
                      ('n Assizes, July 31, 1857. In December following,\n'
                       'he received a free pardon from the Crown.',
                       0,
                       0))),
                    ('note_body',
                     (('[8] George Jacob Holyoake, August 17, 1857; Edward Truelove, July, 1857.', 0, 0),
                      ('[8] George Jacob Holyoake, August 17, 1857; Edward Truelove, July, 1857.', 0, 0))),
                    ('note_body',
                     (('[9] Baron de Gleichen, Marlborough-Street Police Court, August 4, 1857.', 0, 0),
                      ('[9] Baron de Gleichen, Marlborough-Street Police Court, August 4, 1857.', 0, 0))),
                    ('note_body',
                     (('[10] Ample warning may be drawn from the large infusion of the passions\n'
                       'of a persecutor, w',
                       0,
                       0),
                      ('lay, can indulge the illusion\n'
                       'that religious persecution has passed away, never to return?',
                       0,
                       0))),
                    ('note_body',
                     (('[11] _The Sphere and Duties of Government_, from the German of Baron\n'
                       'Wilhelm von Humboldt,',
                       0,
                       0),
                      ('phere and Duties of Government_, from the German of Baron\n'
                       'Wilhelm von Humboldt, pp. 11-13.',
                       0,
                       0))),
                    ('note_body', (("[12] Sterling's _Essays_.", 0, 0), ("[12] Sterling's _Essays_.", 0, 0))),
                    ('note_body',
                     (('[13] There is something both contemptible and frightful in the sort of\n'
                       'evidence on which, ',
                       0,
                       0),
                      ('tunates, not without a\n'
                       'silent satisfaction at their having thereby obtained their deserts.',
                       0,
                       0))),
                    ('note_body',
                     (('[14] The case of the Bombay Parsees is a curious instance in point. When\n'
                       'this industrious ',
                       0,
                       0),
                      ('has\n'
                       'had time to grow into a custom of their tribe; and custom, in the East,\n'
                       'is a religion.',
                       0,
                       0)))],
         'brackets': [('envelope', 0, (('[eBook #34901]', 0, 0), ('[eBook #34901]', 0, 0)), None),
                      ('editor_introduction (covered)',
                       0,
                       (('tten in a previous work.[1] Mill\ngives us abundant ', 24, 24),
                        ('tten in a previous work.[1] Mill\ngives us abundant ', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('g was already complete,"[2] he says,\nbefore her inf', 24, 24),
                        ('g was already complete,"[2] he says,\nbefore her inf', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('economy and politics.)_"[3] If\nMill then was an ori', 24, 24),
                        ('economy and politics.)_"[3] If\nMill then was an ori', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('y my wife\'s promptings."[4] The part which is\nitali', 24, 24),
                        ('y my wife\'s promptings."[4] The part which is\nitali', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('her steadying influence,[5] or whether it added one', 24, 24),
                        ('her steadying influence,[5] or whether it added one', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('th, 1901_.\n\nFOOTNOTES:\n\n[1] _Life of John Stuart Mi', 24, 24),
                        ('th, 1901_.\n\nFOOTNOTES:\n\n[1] _Life of John Stuart Mi', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('er vi. (Walter Scott.)\n\n[2] _Autobiography_, p. 190', 24, 24),
                        ('er vi. (Walter Scott.)\n\n[2] _Autobiography_, p. 190', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('utobiography_, p. 190.\n\n[3] _Ibid._, p. 242.\n\n[4] _', 24, 24),
                        ('utobiography_, p. 190.\n\n[3] _Ibid._, p. 242.\n\n[4] _', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('\n\n[3] _Ibid._, p. 242.\n\n[4] _Autobiography_, pp. 24', 24, 24),
                        ('\n\n[3] _Ibid._, p. 242.\n\n[4] _Autobiography_, pp. 24', 24, 24)),
                       None),
                      ('editor_introduction (covered)',
                       0,
                       (('graphy_, pp. 246, 247.\n\n[5] Cf. an instructive page', 24, 24),
                        ('graphy_, pp. 246, 247.\n\n[5] Cf. an instructive page', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('es from their\npropriety;[6] and, speaking generally', 24, 24),
                        ('es from their\npropriety;[6] and, speaking generally', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('all, an unfortunate man,[7]\nsaid to be of unexcepti', 24, 24),
                        ('all, an unfortunate man,[7]\nsaid to be of unexcepti', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       ((' two separate\noccasions,[8] were rejected as juryme', 24, 24),
                        (' two separate\noccasions,[8] were rejected as juryme', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('nd a third, a foreigner,[9] for\nthe same reason, wa', 24, 24),
                        ('nd a third, a foreigner,[9] for\nthe same reason, wa', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       ((' objects of\npersecution.[10] For it is this--it is t', 24, 24),
                        (' objects of\npersecution.[10] For it is this--it is t', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('owards it.\n\nFOOTNOTES:\n\n[6] These words had scarcel', 24, 24),
                        ('owards it.\n\nFOOTNOTES:\n\n[6] These words had scarcel', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('nst its own existence.\n\n[7] Thomas Pooley, Bodmin A', 24, 24),
                        ('nst its own existence.\n\n[7] Thomas Pooley, Bodmin A', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('pardon from the Crown.\n\n[8] George Jacob Holyoake, ', 24, 24),
                        ('pardon from the Crown.\n\n[8] George Jacob Holyoake, ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       ((' Truelove, July, 1857.\n\n[9] Baron de Gleichen, Marl', 24, 24),
                        (' Truelove, July, 1857.\n\n[9] Baron de Gleichen, Marl', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('Court, August 4, 1857.\n\n[10] Ample warning may be dr', 24, 24),
                        ('Court, August 4, 1857.\n\n[10] Ample warning may be dr', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('selves in "originality."[11]\n\nLittle, however, as pe', 24, 24),
                        ('selves in "originality."[11]\n\nLittle, however, as pe', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('"Christian self-denial."[12] There is a Greek\nideal ', 24, 24),
                        ('"Christian self-denial."[12] There is a Greek\nideal ', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('iven to their relations.[13]\n\nThere is one character', 24, 24),
                        ('iven to their relations.[13]\n\nThere is one character', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('to\nsee it.\n\nFOOTNOTES:\n\n[11] _The Sphere and Duties ', 24, 24),
                        ('to\nsee it.\n\nFOOTNOTES:\n\n[11] _The Sphere and Duties ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (("n Humboldt, pp. 11-13.\n\n[12] Sterling's _Essays_.\n\n[", 24, 24),
                        ("n Humboldt, pp. 11-13.\n\n[12] Sterling's _Essays_.\n\n[", 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (("] Sterling's _Essays_.\n\n[13] There is something both", 24, 24),
                        ("] Sterling's _Essays_.\n\n[13] There is something both", 24, 24)),
                       None),
                      ('Greek gloss (keep verbatim)',
                       0,
                       (('[Greek:\npleonexia]', 0, 0), ('[Greek:\npleonexia]', 0, 0)),
                       '[Greek:\npleonexia]'),
                      ('note_marker',
                       0,
                       ((' in\nMahomedan countries.[14] Would it be a legitimat', 24, 24),
                        (' in\nMahomedan countries.[14] Would it be a legitimat', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('barbarians.\n\nFOOTNOTE:\n\n[14] The case of the Bombay ', 24, 24),
                        ('barbarians.\n\nFOOTNOTE:\n\n[14] The case of the Bombay ', 24, 24)),
                       None)],
         'units': [('dedication', 'Dedication', 'Dedication', ('_To the be', 0, 0), None),
                   ('ch01',
                    'INTRODUCTORY.',
                    'Ch. I',
                    ('CHAPTER I.\n\nINTRODUCTORY.', 0, 0),
                    'CHAPTER I.\n\nINTRODUCTORY.'),
                   ('ch02',
                    'OF THE LIBERTY OF THOUGHT AND DISCUSSION.',
                    'Ch. II',
                    ('CHAPTER II.\n\nOF THE LIBERTY OF THOUGHT AND DISCUSSION.', 0, 0),
                    'CHAPTER II.\n\nOF THE LIBERTY OF THOUGHT AND DISCUSSION.'),
                   ('ch03',
                    'OF INDIVIDUALITY, AS ONE OF THE ELEMENTS OF WELL-BEING.',
                    'Ch. III',
                    ('CHAPTER III.\n\nOF INDIVIDUALITY, AS ONE OF THE ELEMENTS OF WELL-BEING.', 0, 0),
                    'CHAPTER III.\n\nOF INDIVIDUALITY, AS ONE OF THE ELEMENTS OF WELL-BEING.'),
                   ('ch04',
                    'OF THE LIMITS TO THE AUTHORITY OF SOCIETY OVER THE INDIVIDUAL.',
                    'Ch. IV',
                    ('CHAPTER IV.\n\nOF THE LIMITS TO THE AUTHORITY OF SOCIETY OVER THE INDIVIDUAL.', 0, 0),
                    'CHAPTER IV.\n\nOF THE LIMITS TO THE AUTHORITY OF SOCIETY OVER THE INDIVIDUAL.'),
                   ('ch05',
                    'APPLICATIONS.',
                    'Ch. V',
                    ('CHAPTER V.\n\nAPPLICATIONS.', 0, 0),
                    'CHAPTER V.\n\nAPPLICATIONS.')]},
 11224: {'name': 'utilitarianism',
         'work': 'Utilitarianism',
         'short': 'Utilitarianism',
         'year': 1861,
         'sha256': '2b2e413b8df7d42790546a6c636802f10da3ee472cc94a85d3e12204b6385241',
         'bytes': 183521,
         'strips': [('front_matter',
                     (('UTILITARIANISM\n'
                       '\n'
                       '\n'
                       'BY\n'
                       '\n'
                       'JOHN STUART MILL\n'
                       '\n'
                       '\n'
                       '\n'
                       "REPRINTED FROM 'FRASER'S MAGAZINE'\n"
                       '\n'
                       'SEVENTH EDITI',
                       0,
                       0),
                      ('S\n'
                       'SUSCEPTIBLE\n'
                       '\n'
                       'CHAPTER V. OF THE CONNEXION BETWEEN JUSTICE AND UTILITY\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       'UTILITARIANISM.',
                       0,
                       0))),
                    ('note_heading',
                     ((' itself is recognized.\n\nFOOTNOTES:\n\n[Footnote A: The autho', 24, 24),
                      (' itself is recognized.\n\nFOOTNOTES:\n\n[Footnote A: The autho', 24, 24))),
                    ('terminal_matter', (('THE END.', 0, 0), ('THE END.', 0, 0))),
                    ('note_heading',
                     ((' sanctions.\n\n\nTHE END.\n\nFOOTNOTES:\n\n[Footnote C: See this ', 24, 24),
                      (' sanctions.\n\n\nTHE END.\n\nFOOTNOTES:\n\n[Footnote C: See this ', 24, 24)))],
         'brackets': [('envelope', 0, (('[eBook #11224]', 0, 0), ('[eBook #11224]', 0, 0)), None),
                      ('note_marker', 0, (('[A]', 0, 0), ('[A]', 0, 0)), None),
                      ('note_marker', 0, (('[B]', 0, 0), ('[B]', 0, 0)), None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote A: The author of this essay has reason for believing himself\n'
                         'to be the first per',
                         0,
                         0),
                        ('nguage, and offers, in many cases, a\n'
                         'convenient mode of avoiding tiresome circumlocution.]',
                         0,
                         0)),
                       None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote B: An opponent, whose intellectual and moral fairness it is a\n'
                         'pleasure to acknow',
                         0,
                         0),
                        ('a\n'
                         'bent of character from which useful, or from which hurtful actions are\n'
                         'likely to arise.]',
                         0,
                         0)),
                       None),
                      ('note_marker', 0, (('[C]', 0, 0), ('[C]', 0, 0)), None),
                      ('note_marker', 0, (('[D]', 0, 0), ('[D]', 0, 0)), None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote C: See this point enforced and illustrated by Professor Bain,\n'
                         'in an admirable ch',
                         0,
                         0),
                        ('of the second of the two treatises composing his elaborate and\n'
                         'profound work on the Mind.]',
                         0,
                         0)),
                       None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote D: This implication, in the first principle of the utilitarian\n'
                         'scheme, of perfec',
                         0,
                         0),
                        (' general proposition the kind and degree of\n'
                         'evidence which constitutes scientific proof.]]',
                         0,
                         0)),
                       None),
                      ('note_body (nested in D, covered)',
                       1,
                       (('[Mr. Herbert Spencer, in a private communication on the subject of the\n'
                         'preceding Note, obj',
                         0,
                         0),
                        ('y general proposition the kind and degree of\n'
                         'evidence which constitutes scientific proof.]',
                         0,
                         0)),
                       None)],
         'units': [('ch01',
                    'GENERAL REMARKS.',
                    'Ch. I',
                    ('CHAPTER I.\n\n\nGENERAL REMARKS.', 0, 0),
                    'CHAPTER I.\n\n\nGENERAL REMARKS.'),
                   ('ch02',
                    'WHAT UTILITARIANISM IS.',
                    'Ch. II',
                    ('CHAPTER II.\n\n\nWHAT UTILITARIANISM IS.', 0, 0),
                    'CHAPTER II.\n\n\nWHAT UTILITARIANISM IS.'),
                   ('ch03',
                    'OF THE ULTIMATE SANCTION OF THE PRINCIPLE OF UTILITY.',
                    'Ch. III',
                    ('CHAPTER III.\n\n\nOF THE ULTIMATE SANCTION OF THE PRINCIPLE OF UTILITY.', 0, 0),
                    'CHAPTER III.\n\n\nOF THE ULTIMATE SANCTION OF THE PRINCIPLE OF UTILITY.'),
                   ('ch04',
                    'OF WHAT SORT OF PROOF THE PRINCIPLE OF UTILITY IS SUSCEPTIBLE.',
                    'Ch. IV',
                    ('CHAPTER IV.\n\n\nOF WHAT SORT OF PROOF THE PRINCIPLE OF UTILITY IS SUSCEPTIBLE.', 0, 0),
                    'CHAPTER IV.\n\n\nOF WHAT SORT OF PROOF THE PRINCIPLE OF UTILITY IS SUSCEPTIBLE.'),
                   ('ch05',
                    'ON THE CONNEXION BETWEEN JUSTICE AND UTILITY.',
                    'Ch. V',
                    ('CHAPTER V.\n\n\nON THE CONNEXION BETWEEN JUSTICE AND UTILITY.', 0, 0),
                    'CHAPTER V.\n\n\nON THE CONNEXION BETWEEN JUSTICE AND UTILITY.')]},
 27083: {'name': 'subjection',
         'work': 'The Subjection of Women',
         'short': 'Subjection of Women',
         'year': 1869,
         'sha256': 'ed7238e072be4c3c4a0478c725d6d1b27698b786c0b46958e501a679fd605319',
         'bytes': 278619,
         'strips': [('front_matter',
                     (('Produced by Michael Roe and the Online Distributed\n'
                       'Proofreading Team at https://www.pgdp.n',
                       0,
                       0),
                      ('ER\n'
                       '  1869\n'
                       '\n'
                       '  LONDON:\n'
                       '  SAVILL, EDWARDS AND CO., PRINTERS, CHANDOS STREET,\n'
                       '  COVENT GARDEN.',
                       0,
                       0))),
                    ('terminal_matter', (('  THE END.', 0, 0), ('  THE END.', 0, 0))),
                    ('envelope_exception',
                     (("End of Project Gutenberg's The Subjection of Women, by John Stuart Mill", 0, 0),
                      ("End of Project Gutenberg's The Subjection of Women, by John Stuart Mill", 0, 0)))],
         'brackets': [('envelope', 0, (('[eBook #27083]', 0, 0), ('[eBook #27083]', 0, 0)), None),
                      ('note_marker',
                       0,
                       (('mme\ndoit s\'y soumettre."[1] The greater part of wha', 24, 24),
                        ('mme\ndoit s\'y soumettre."[1] The greater part of wha', 24, 24)),
                       None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote 1: Title-page of Mme. de Stael\'s "Delphine."]', 0, 0),
                        ('[Footnote 1: Title-page of Mme. de Stael\'s "Delphine."]', 0, 0)),
                       None),
                      ('note_marker',
                       0,
                       (('wells to a\ngreat length.[1] This fact is so undenia', 24, 24),
                        ('wells to a\ngreat length.[1] This fact is so undenia', 24, 24)),
                       None),
                      ('note_marker', 0, (('[2]', 0, 0), ('[2]', 0, 0)), None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote 1: Especially is this true if we take into consideration\n'
                         'Asia as well as Europe.',
                         0,
                         0),
                        ('the example they\n'
                         'afford of the natural capacity of women for government is very\n'
                         'striking.]',
                         0,
                         0)),
                       None),
                      ('note_body (bracketed)',
                       0,
                       (('[Footnote 2: "It appears to be the same right turn of mind which\n'
                         'enables a man to acquire ',
                         0,
                         0),
                        ('ect taste, in the highest\n'
                         'labours of art."--_Sir Joshua Reynolds\' Discourses_, Disc. vii.]',
                         0,
                         0)),
                       None),
                      ('Greek gloss (keep verbatim)',
                       0,
                       (('[Greek: aidos]', 0, 0), ('[Greek: aidos]', 0, 0)),
                       '[Greek: aidos]'),
                      ('Greek gloss (keep verbatim)',
                       0,
                       (('[Greek: Troadas]', 0, 0), ('[Greek: Troadas]', 0, 0)),
                       '[Greek: Troadas]'),
                      ('Greek gloss (keep verbatim)',
                       0,
                       (('[Greek: helkesipeplous]', 0, 0), ('[Greek: helkesipeplous]', 0, 0)),
                       '[Greek: helkesipeplous]')],
         'units': [('ch01', 'Ch. I', 'Ch. I', ('CHAPTER I.', 0, 0), 'CHAPTER I.'),
                   ('ch02', 'Ch. II', 'Ch. II', ('CHAPTER II.', 0, 0), 'CHAPTER II.'),
                   ('ch03', 'Ch. III', 'Ch. III', ('CHAPTER III.', 0, 0), 'CHAPTER III.'),
                   ('ch04', 'Ch. IV', 'Ch. IV', ('CHAPTER IV.', 0, 0), 'CHAPTER IV.')]},
 5669: {'name': 'representative',
        'work': 'Considerations on Representative Government',
        'short': 'Representative Government',
        'year': 1861,
        'sha256': 'addcb7676ebfc1b4b0e7ee35a4928ffe99ce0aa1d1ace5399c1c9db870ee9f9e',
        'bytes': 593448,
        'strips': [('front_matter',
                    (('Produced by Curtis A. Weyant\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      '\n'
                      'CONSIDERATIONS ON REPRESENTATIVE GOVERNMENT\n'
                      '\n'
                      'By John ',
                      0,
                      0),
                     ('VERNMENT\n'
                      '\n'
                      'By John Stuart Mill\n'
                      '\n'
                      '\n'
                      'Author Of "A System Of Logic, Ratiocinative And Inductive"',
                      0,
                      0))),
                   ('transcriber_note',
                    (("[Redactor's note: Italics are indicated by underscores surrounding the\n"
                      '_italicized text_.]',
                      0,
                      0),
                     ("[Redactor's note: Italics are indicated by underscores surrounding the\n"
                      '_italicized text_.]',
                      0,
                      0))),
                   ('transcriber_note',
                    (('[Footnotes initially found throughout the text have been numbered and\n'
                      'placed at the end of',
                      0,
                      0),
                     ('initially found throughout the text have been numbered and\n'
                      'placed at the end of the text.]',
                      0,
                      0))),
                   ('front_matter',
                    (('LIST OF CONTENTS\n'
                      '\n'
                      '\n'
                      'CHAP.  I.\n'
                      '  To What Extent Forms of Government Are a Matter of Choice.\n',
                      0,
                      0),
                     ('sentative Governments.\n'
                      '\n'
                      'CHAP.  XVIII.\n'
                      '  Of the Government of Dependencies by a Free State.',
                      0,
                      0))),
                   ('terminal_matter', (('The End', 0, 0), ('The End', 0, 0))),
                   ('note_heading', (('Footnotes:', 0, 0), ('Footnotes:', 0, 0)))],
        'brackets': [('envelope', 0, (('[eBook #5669]', 0, 0), ('[eBook #5669]', 0, 0)), None),
                     ('transcriber_note',
                      0,
                      (("[Redactor's note: Italics are indicated by underscores surrounding the\n"
                        '_italicized text_.]',
                        0,
                        0),
                       ("[Redactor's note: Italics are indicated by underscores surrounding the\n"
                        '_italicized text_.]',
                        0,
                        0)),
                      None),
                     ('transcriber_note',
                      0,
                      (('[Footnotes initially found throughout the text have been numbered and\n'
                        'placed at the end of',
                        0,
                        0),
                       ('initially found throughout the text have been numbered and\n'
                        'placed at the end of the text.]',
                        0,
                        0)),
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
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 1: I limit the expression to past time, because I would say nothing\n'
                        'derogatory o',
                        0,
                        0),
                       ('as a people are chiefly those for which freedom and industrial\n'
                        'ardor are a real specific.]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 2: Italy, which alone can be quoted as an exception, is only so in\n'
                        'regard to the',
                        0,
                        0),
                       ('or Milan,\n'
                        'to the provincial unity of Tuscany or Lombardy, took place in the\n'
                        'usual manner.]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 3: This blunder of Mr. Disraeli (from which, greatly to his credit,\n'
                        'Sir John Pak',
                        0,
                        0),
                       ('t\n'
                        'bulk of the Conservative party would rush blindly in and prevent it\n'
                        'from being carried.]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 4: "Thoughts on Parliamentary Reform," 2nd ed. p. 32-36.]', 0, 0),
                       ('[Footnote 4: "Thoughts on Parliamentary Reform," 2nd ed. p. 32-36.]', 0, 0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 5: "This expedient has been recommended both on the score of saving\n'
                        'expense and ',
                        0,
                        0),
                       ('t as one which represents the thoughts and\n'
                        'purposes of a life."--_Thoughts_, etc., p. 39.]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 6: Several of the witnesses before the Committee of the House of\n'
                        'Commons in 1860',
                        0,
                        0),
                       ('ate, but upon the locality, was upheld by two of the best\n'
                        'witnesses (pp. 20, 65-70, 277).]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 7: "As Mr. Lorimer remarks, by creating a pecuniary inducement to\n'
                        'persons of the',
                        0,
                        0),
                       ('n."--(Article in\n'
                        '_Fraser\'s Magazine_ for April, 1859, headed "Recent Writers on\n'
                        'Reform.")]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 8: Not always, however, the most recondite; for one of the latest\n'
                        'denouncers of ',
                        0,
                        0),
                       ('nt amount of high\n'
                        'scientific attainment which the Commissioners were so wild as to\n'
                        'exact.]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 9: On Liberty, concluding chapter; and, at greater length, in the\n'
                        'final chapter ',
                        0,
                        0),
                       ('apter; and, at greater length, in the\n'
                        'final chapter of "Principles of Political Economy."]',
                        0,
                        0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 10: Mr. Calhoun.]', 0, 0), ('[Footnote 10: Mr. Calhoun.]', 0, 0)),
                      None),
                     ('note_body (bracketed)',
                      0,
                      (('[Footnote 11: I am speaking here of the _adoption_ of this improved policy, not,\n'
                        'of course',
                        0,
                        0),
                       ('on. The honor of having been its\n'
                        'earliest champion belongs unquestionably to Mr. Roebuck.]',
                        0,
                        0)),
                      None)],
        'units': [('preface', 'Preface', 'Preface', ('Preface', 0, 0), 'Preface'),
                  ('ch01',
                   'To What Extent Forms of Government are a Matter of Choice.',
                   'Ch. I',
                   ('Chapter I--To What Extent Forms of Government are a Matter of Choice.', 0, 0),
                   'Chapter I--To What Extent Forms of Government are a Matter of Choice.'),
                  ('ch02',
                   'The Criterion of a Good Form of Government.',
                   'Ch. II',
                   ('Chapter II--The Criterion of a Good Form of Government.', 0, 0),
                   'Chapter II--The Criterion of a Good Form of Government.'),
                  ('ch03',
                   'That the ideally best Form of Government is Representative Government.',
                   'Ch. III',
                   ('Chapter III--That the ideally best Form of Government is Representative Government.', 0, 0),
                   'Chapter III--That the ideally best Form of Government is Representative Government.'),
                  ('ch04',
                   'Under what Social Conditions Representative Government is Inapplicable.',
                   'Ch. IV',
                   ('Chapter IV--Under what Social Conditions Representative Government is Inapplicable.', 0, 0),
                   'Chapter IV--Under what Social Conditions Representative Government is Inapplicable.'),
                  ('ch05',
                   'Of the Proper Functions of Representative Bodies.',
                   'Ch. V',
                   ('Chapter V--Of the Proper Functions of Representative Bodies.', 0, 0),
                   'Chapter V--Of the Proper Functions of Representative Bodies.'),
                  ('ch06',
                   'Of the Infirmities and Dangers to which Representative Government is Liable.',
                   'Ch. VI',
                   ('Chapter VI--Of the Infirmities and Dangers to which Representative Government is Liable.',
                    0,
                    0),
                   'Chapter VI--Of the Infirmities and Dangers to which Representative Government is Liable.'),
                  ('ch07',
                   'Of True and False Democracy; Representation of All, and Representation of the Majority only.',
                   'Ch. VII',
                   ('Chapter VII--Of True and False Democracy; Representation of All, and Representation of the '
                    'Majority only.',
                    0,
                    0),
                   'Chapter VII--Of True and False Democracy; Representation of All, and Representation of the '
                   'Majority only.'),
                  ('ch08',
                   'Of the Extension of the Suffrage.',
                   'Ch. VIII',
                   ('Chapter VIII--Of the Extension of the Suffrage.', 0, 0),
                   'Chapter VIII--Of the Extension of the Suffrage.'),
                  ('ch09',
                   'Should there be Two Stages of Election?',
                   'Ch. IX',
                   ('Chapter IX--Should there be Two Stages of Election?', 0, 0),
                   'Chapter IX--Should there be Two Stages of Election?'),
                  ('ch10',
                   'Of the Mode of Voting.',
                   'Ch. X',
                   ('Chapter X--Of the Mode of Voting.', 0, 0),
                   'Chapter X--Of the Mode of Voting.'),
                  ('ch11',
                   'Of the Duration of Parliaments.',
                   'Ch. XI',
                   ('Chapter XI--Of the Duration of Parliaments.', 0, 0),
                   'Chapter XI--Of the Duration of Parliaments.'),
                  ('ch12',
                   'Ought Pledges to be Required from Members of Parliament?',
                   'Ch. XII',
                   ('Chapter XII--Ought Pledges to be Required from Members of Parliament?', 0, 0),
                   'Chapter XII--Ought Pledges to be Required from Members of Parliament?'),
                  ('ch13',
                   'Of a Second Chamber.',
                   'Ch. XIII',
                   ('Chapter XIII--Of a Second Chamber.', 0, 0),
                   'Chapter XIII--Of a Second Chamber.'),
                  ('ch14',
                   'Of the Executive in a Representative Government.',
                   'Ch. XIV',
                   ('Chapter XIV--Of the Executive in a Representative Government.', 0, 0),
                   'Chapter XIV--Of the Executive in a Representative Government.'),
                  ('ch15',
                   'Of Local Representative Bodies.',
                   'Ch. XV',
                   ('Chapter XV--Of Local Representative Bodies.', 0, 0),
                   'Chapter XV--Of Local Representative Bodies.'),
                  ('ch16',
                   'Of Nationality, as connected with Representative Government.',
                   'Ch. XVI',
                   ('Chapter XVI--Of Nationality, as connected with Representative Government.', 0, 0),
                   'Chapter XVI--Of Nationality, as connected with Representative Government.'),
                  ('ch17',
                   'Of Federal Representative Governments.',
                   'Ch. XVII',
                   ('Chapter XVII--Of Federal Representative Governments.', 0, 0),
                   'Chapter XVII--Of Federal Representative Governments.'),
                  ('ch18',
                   'Of the Government of Dependencies by a Free State.',
                   'Ch. XVIII',
                   ('Chapter XVIII--Of the Government of Dependencies by a Free State.', 0, 0),
                   'Chapter XVIII--Of the Government of Dependencies by a Free State.')]},
 10378: {'name': 'autobiography',
         'work': 'Autobiography',
         'short': 'Autobiography',
         'year': 1873,
         'sha256': '72b2a7f2c35062e524fe6a01d9bed58eef471c389c7d3701b11cdf1345866564',
         'bytes': 464684,
         'strips': [('transcriber_note',
                     (("[Transcriber's note: between brackets [ ] some fragments are included,\n"
                       'which are  not pres',
                       0,
                       0),
                      ('and  stepdaughter (Helen Taylor)--an html ed. of this\n'
                       'e-text, including index is pending.]',
                       0,
                       0))),
                    ('front_matter',
                     (('AUTOBIOGRAPHY\n'
                       '\n'
                       'by\n'
                       '\n'
                       'JOHN STUART MILL\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       'CONTENTS\n'
                       '\n'
                       '\n'
                       'CHAPTER I   1806-1819\n'
                       '\n'
                       'CHILDHOOD AND E',
                       0,
                       0),
                      ("XAMINATION OF SIR WILLIAM HAMILTON'S PHILOSOPHY--PARLIAMENTARY LIFE\n"
                       '--REMAINDER OF MY LIFE',
                       0,
                       0))),
                    ('note_heading', (('NOTES:', 0, 0), ('NOTES:', 0, 0))),
                    ('note_body',
                     (('[1]In a subsequent stage of boyhood, when these exercises had ceased\n'
                       'to be compulsory, lik',
                       0,
                       0),
                      (' of human compositions. I still think it one of the best dramas\n'
                       'of the last two centuries.',
                       0,
                       0))),
                    ('note_body',
                     (('[2] The continuation of this article in the second number of the\n'
                       '_Review_ was written by m',
                       0,
                       0),
                      ('ect it was, to me, more useful\n'
                       'than anything else I ever wrote) was of little or no value.',
                       0,
                       0))),
                    ('note_body', (('[3] Written about 1861.', 0, 0), ('[3] Written about 1861.', 0, 0))),
                    ('note_body',
                     (('[4] The steps in my mental growth for which I was indebted to her were\n'
                       'far from being thos',
                       0,
                       0),
                      (' revise and improve, as she certainly would\n'
                       'have done, my imperfect statement of the case.',
                       0,
                       0))),
                    ('note_body',
                     (('[5] The only person from whom I received any direct assistence in the\n'
                       'preparation of the _',
                       0,
                       0),
                      ('emarks of his own in confirmation of my\n'
                       'logical views, I inserted nearly in his own words.',
                       0,
                       0))),
                    ('note_body',
                     (('[6] A few dedicatory lines acknowledging what the book owed to her, were\n'
                       'prefixed to some ',
                       0,
                       0),
                      ('it: and nothing that has since happened\n'
                       'has had any tendency to make me regret my refusal.',
                       0,
                       0))),
                    ('note_body', (('[7] In 1869.', 0, 0), ('[7] In 1869.', 0, 0))),
                    ('note_body',
                     (('[8]The saying of this true hero, after his capture, that he was worth\n'
                       'more for hanging tha',
                       0,
                       0),
                      ('se, reminds one, by its combination\n'
                       'of wit, wisdom, and self-devotion, of Sir Thomas More.',
                       0,
                       0))),
                    ('note_body',
                     (("[9] The first was in answer to Mr. Lowe's reply to Mr. Bright on the\n"
                       'Cattle Plague Bill, a',
                       0,
                       0),
                      ('fied for the loss of some of their cattle by the increased\n'
                       'selling price of the remainder.',
                       0,
                       0))),
                    ('note_body',
                     (('[10] Among the most active members of the Committee were Mr. P.A.\n'
                       'Taylor, M.P., always fai',
                       0,
                       0),
                      ('k, Mr. Chamerovzow, Mr. Shaen, and Mr. Chesson, the Honorary\n'
                       'Secretary of the Association.',
                       0,
                       0)))],
         'brackets': [('envelope', 0, (('[eBook #10378]', 0, 0), ('[eBook #10378]', 0, 0)), None),
                      ('transcriber_note',
                       0,
                       (("[Transcriber's note: between brackets [ ] some fragments are included,\n"
                         'which are  not pres',
                         0,
                         0),
                        ('and  stepdaughter (Helen Taylor)--an html ed. of this\n'
                         'e-text, including index is pending.]',
                         0,
                         0)),
                       None),
                      ('transcriber_note (nested, covered)', 1, (('[ ]', 0, 0), ('[ ]', 0, 0)), None),
                      ('note_marker',
                       0,
                       (('readiness of expression.[1] I had read, up to this ', 24, 24),
                        ('readiness of expression.[1] I had read, up to this ', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('rticle\nexcept my father.[2]\n\nIn the meantime the na', 24, 24),
                        ('rticle\nexcept my father.[2]\n\nIn the meantime the na', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('s a more hopeful\naspect.[3]\n\nBetween the time of wh', 24, 24),
                        ('s a more hopeful\naspect.[3]\n\nBetween the time of wh', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('neral system of thought.[4]\n\nThe first of my books ', 24, 24),
                        ('neral system of thought.[4]\n\nThe first of my books ', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('clear-sighted criticism.[5] The chapter of the _Pol', 24, 24),
                        ('clear-sighted criticism.[5] The chapter of the _Pol', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('tion\nseldom escapes her.[6]\n\nDuring the two years w', 24, 24),
                        ('tion\nseldom escapes her.[6]\n\nDuring the two years w', 24, 24)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[Miss Helen Taylor, the\n'
                         'inheritor of much of her wisdom, and of all her nobleness of chara',
                         0,
                         0),
                        ('Helen Taylor, the\n'
                         'inheritor of much of her wisdom, and of all her nobleness of character,]',
                         0,
                         0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[and have already made her name\n'
                         'better and more widely known than was that of her mother, ',
                         0,
                         0),
                        (' and soundness of practical judgment, it would be a\n'
                         'vain attempt to give an adequate idea]',
                         0,
                         0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[--another companion, stimulator, adviser, and\ninstructor of the rarest quality]',
                         0,
                         0),
                        ('[--another companion, stimulator, adviser, and\ninstructor of the rarest quality]',
                         0,
                         0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[, the\n'
                         'least considerable of whom, and above all the least original, is the one\n'
                         'whose name',
                         0,
                         0),
                        ('erable of whom, and above all the least original, is the one\n'
                         'whose name is attached to it]',
                         0,
                         0)),
                       None),
                      ('note_marker',
                       0,
                       (('was published\nsome years[7] later under the title o', 24, 24),
                        ('was published\nsome years[7] later under the title o', 24, 24)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (("[at my daughter's suggestion]", 0, 0), ("[at my daughter's suggestion]", 0, 0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[it was enriched with some\n'
                         "important ideas of my daughter's, and passages of her writing. ",
                         0,
                         0),
                        ('was enriched with some\n'
                         "important ideas of my daughter's, and passages of her writing. But]",
                         0,
                         0)),
                       None),
                      ('note_marker',
                       0,
                       (('wn the voluntary martyr.[8] Then, too,\nthe whole mi', 24, 24),
                        ('wn the voluntary martyr.[8] Then, too,\nthe whole mi', 24, 24)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[and I shall always feel\n'
                         'grateful to my daughter that her urgency prevailed on me to write',
                         0,
                         0),
                        ('hs in Greece and Turkey, and but for her, I should have\n'
                         'deferred writing till our return.]',
                         0,
                         0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[, who was also a man of society,]', 0, 0),
                        ('[, who was also a man of society,]', 0, 0)),
                       None),
                      ('note_marker',
                       0,
                       (('econd speech I delivered[9]\nwas on the bill to prol', 24, 24),
                        ('econd speech I delivered[9]\nwas on the bill to prol', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       ((' speeches in Parliament.[10] For\nmore than two years', 24, 24),
                        (' speeches in Parliament.[10] For\nmore than two years', 24, 24)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[The time appeared to my daughter, Miss Helen Taylor, to have\n'
                         'come for forming a Society f',
                         0,
                         0),
                        ('ge; but\n'
                         'each has its own governing body, and acts in complete independence of\n'
                         'the others.]',
                         0,
                         0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[At this time, and thenceforth, a great proportion of all my letters\n'
                         '(including many which',
                         0,
                         0),
                        ('e of my published\n'
                         'writings, not a few passages, and those the most successful, were hers.]',
                         0,
                         0)),
                       None),
                      ('edition_marks (keep words)',
                       0,
                       (('[by my daughter and myself,]', 0, 0), ('[by my daughter and myself,]', 0, 0)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('r may close.\n\n\n\nNOTES:\n\n[1]In a subsequent stage of', 24, 24),
                        ('r may close.\n\n\n\nNOTES:\n\n[1]In a subsequent stage of', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('he last two centuries.\n\n[2] The continuation of thi', 24, 24),
                        ('he last two centuries.\n\n[2] The continuation of thi', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('of little or no value.\n\n[3] Written about 1861.\n\n[4', 24, 24),
                        ('of little or no value.\n\n[3] Written about 1861.\n\n[4', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('3] Written about 1861.\n\n[4] The steps in my mental ', 24, 24),
                        ('3] Written about 1861.\n\n[4] The steps in my mental ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('statement of the case.\n\n[5] The only person from wh', 24, 24),
                        ('statement of the case.\n\n[5] The only person from wh', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('arly in his own words.\n\n[6] A few dedicatory lines ', 24, 24),
                        ('arly in his own words.\n\n[6] A few dedicatory lines ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       ((' me regret my refusal.\n\n[7] In 1869.\n\n[8]The saying', 24, 24),
                        (' me regret my refusal.\n\n[7] In 1869.\n\n[8]The saying', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('refusal.\n\n[7] In 1869.\n\n[8]The saying of this true ', 24, 24),
                        ('refusal.\n\n[7] In 1869.\n\n[8]The saying of this true ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('n, of Sir Thomas More.\n\n[9] The first was in answer', 24, 24),
                        ('n, of Sir Thomas More.\n\n[9] The first was in answer', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('rice of the remainder.\n\n[10] Among the most active m', 24, 24),
                        ('rice of the remainder.\n\n[10] Among the most active m', 24, 24)),
                       None)],
         'units': [('ch01',
                    'CHILDHOOD AND EARLY EDUCATION',
                    'Ch. I',
                    ('CHAPTER I\n\nCHILDHOOD AND EARLY EDUCATION', 0, 0),
                    'CHAPTER I\n\nCHILDHOOD AND EARLY EDUCATION'),
                   ('ch02',
                    "MORAL INFLUENCES IN EARLY YOUTH. MY FATHER'S CHARACTER AND OPINIONS",
                    'Ch. II',
                    ("CHAPTER II\n\nMORAL INFLUENCES IN EARLY YOUTH. MY FATHER'S CHARACTER AND OPINIONS", 0, 0),
                    "CHAPTER II\n\nMORAL INFLUENCES IN EARLY YOUTH. MY FATHER'S CHARACTER AND OPINIONS"),
                   ('ch03',
                    'LAST STAGE OF EDUCATION, AND FIRST OF SELF-EDUCATION',
                    'Ch. III',
                    ('CHAPTER III\n\nLAST STAGE OF EDUCATION, AND FIRST OF SELF-EDUCATION', 0, 0),
                    'CHAPTER III\n\nLAST STAGE OF EDUCATION, AND FIRST OF SELF-EDUCATION'),
                   ('ch04',
                    'YOUTHFUL PROPAGANDISM. THE "WESTMINSTER REVIEW"',
                    'Ch. IV',
                    ('CHAPTER IV\n\nYOUTHFUL PROPAGANDISM. THE "WESTMINSTER REVIEW"', 0, 0),
                    'CHAPTER IV\n\nYOUTHFUL PROPAGANDISM. THE "WESTMINSTER REVIEW"'),
                   ('ch05',
                    'CRISIS IN MY MENTAL HISTORY. ONE STAGE ONWARD',
                    'Ch. V',
                    ('CHAPTER V\n\nCRISIS IN MY MENTAL HISTORY. ONE STAGE ONWARD', 0, 0),
                    'CHAPTER V\n\nCRISIS IN MY MENTAL HISTORY. ONE STAGE ONWARD'),
                   ('ch06',
                    "COMMENCEMENT OF THE MOST VALUABLE FRIENDSHIP OF MY LIFE. MY FATHER'S DEATH. WRITINGS AND "
                    'OTHER PROCEEDINGS UP TO 1840.',
                    'Ch. VI',
                    ('CHAPTER VI.\n'
                     '\n'
                     'COMMENCEMENT OF THE MOST VALUABLE FRIENDSHIP OF MY LIFE. MY\n'
                     "FATHER'S DEATH. WRITINGS AND OTHER PROCEEDINGS UP TO 1840.",
                     0,
                     0),
                    'CHAPTER VI.\n'
                    '\n'
                    'COMMENCEMENT OF THE MOST VALUABLE FRIENDSHIP OF MY LIFE. MY\n'
                    "FATHER'S DEATH. WRITINGS AND OTHER PROCEEDINGS UP TO 1840."),
                   ('ch07',
                    'GENERAL VIEW OF THE REMAINDER OF MY LIFE.',
                    'Ch. VII',
                    ('CHAPTER VII.\n\nGENERAL VIEW OF THE REMAINDER OF MY LIFE.', 0, 0),
                    'CHAPTER VII.\n\nGENERAL VIEW OF THE REMAINDER OF MY LIFE.')]},
 38138: {'name': 'socialism',
         'work': 'Chapters on Socialism',
         'short': 'Chapters on Socialism',
         'year': 1879,
         'sha256': 'f741d8ac8a86a58831be64552fd3e352e1d22e3c06d2f132a851b8e189161ce5',
         'bytes': 177820,
         'strips': [('front_matter',
                     (('Produced by Adrian Mastronardi and the Online Distributed\n'
                       'Proofreading Team at https://www',
                       0,
                       0),
                      ('produced from images generously made available by The\n'
                       'Internet Archive/Canadian Libraries)',
                       0,
                       0))),
                    ('transcriber_note',
                     (('nadian Libraries)\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '       *       *       *       *       *\n'
                       '\n'
                       '    +-----------------------------------------------------------+\n'
                       '    | ',
                       24,
                       24),
                      ('     |\n'
                       '    +-----------------------------------------------------------+\n'
                       '\n'
                       '       *       *       *       *       *\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '  SOCIALISM.\n'
                       '\n'
                       '\n'
                       '  BY',
                       24,
                       24))),
                    ('front_matter',
                     (('  SOCIALISM.\n'
                       '\n'
                       '\n'
                       '  BY\n'
                       '  JOHN STUART MILL.\n'
                       '\n'
                       '\n'
                       '  _Reprinted from the Fortnightly Review._\n'
                       '\n'
                       '\n'
                       '  C',
                       0,
                       0),
                      ('ARKE & CO.\n'
                       '  MDCCCLXXIX.\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '  MANUFACTURED _BY_\n'
                       '  DONOHUE\n'
                       '  HENNEBERRY.\n'
                       '  _CHICAGO, ILL._',
                       0,
                       0))),
                    ('editor_notice',
                     (('PRELIMINARY NOTICE.\n'
                       '\n'
                       '\n'
                       'It was in the year 1869 that, impressed with the degree in which, ev',
                       0,
                       0),
                      ('ne.\n'
                       '\n'
                       '                                                    HELEN TAYLOR.\n'
                       '\n'
                       '  _January, 1879._',
                       0,
                       0))),
                    ('front_matter',
                     (('\n  _January, 1879._\n\n\n\n\nSOCIALISM.\n\n\n\n\nINTRODUCTORY.\n\n\nIn ', 24, 24),
                      ('\n  _January, 1879._\n\n\n\n\nSOCIALISM.\n\n\n\n\nINTRODUCTORY.\n\n\nIn ', 24, 24))),
                    ('terminal_matter', (('THE END.', 0, 0), ('THE END.', 0, 0))),
                    ('note_heading', (('FOOTNOTES:', 0, 0), ('FOOTNOTES:', 0, 0))),
                    ('corrections_table',
                     (('his industrial system.\n'
                       '\n'
                       '       *       *       *       *       *\n'
                       '\n'
                       '    +-----------------------------------------------------------+\n'
                       '    | ',
                       24,
                       24),
                      ('     |\n'
                       '    +-----------------------------------------------------------+\n'
                       '\n'
                       '       *       *       *       *       *\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '\n'
                       '*** END OF THE ',
                       24,
                       24))),
                    ('note_body',
                     (('[1] See Louis Blanc, "Organisation du Travail," 4me edition, pp. 6, 11,\n53, 57.', 0, 0),
                      ('[1] See Louis Blanc, "Organisation du Travail," 4me edition, pp. 6, 11,\n53, 57.', 0, 0))),
                    ('note_body',
                     (('[2] See Louis Blanc, "Organisation du Travail," pp. 58-61, 65-66, 4me\n'
                       'edition. Paris, 1845',
                       0,
                       0),
                      ('2] See Louis Blanc, "Organisation du Travail," pp. 58-61, 65-66, 4me\n'
                       'edition. Paris, 1845.',
                       0,
                       0))),
                    ('note_body',
                     (('[3] See Considerant, "Destinee Sociale," tome i. pp. 35, 36, 37, 3me\ned. Paris, 1848.',
                       0,
                       0),
                      ('[3] See Considerant, "Destinee Sociale," tome i. pp. 35, 36, 37, 3me\ned. Paris, 1848.',
                       0,
                       0))),
                    ('note_body',
                     (('[4] See "Destinee Sociale," par V. Considerant, tome i. pp. 38-40.', 0, 0),
                      ('[4] See "Destinee Sociale," par V. Considerant, tome i. pp. 38-40.', 0, 0))),
                    ('note_body',
                     (('[5] See Considerant, "Destinee Sociale," tome i. pp. 43-51, 3me.\nedition, Paris, 1848.',
                       0,
                       0),
                      ('[5] See Considerant, "Destinee Sociale," tome i. pp. 43-51, 3me.\nedition, Paris, 1848.',
                       0,
                       0))),
                    ('note_body',
                     (('[6] Considerant, "Destinee Sociale," tome i., pp. 59, 60.', 0, 0),
                      ('[6] Considerant, "Destinee Sociale," tome i., pp. 59, 60.', 0, 0))),
                    ('note_body',
                     (('[7] Considerant, "Destinee Sociale," tome i., pp. 60, 61.', 0, 0),
                      ('[7] Considerant, "Destinee Sociale," tome i., pp. 60, 61.', 0, 0))),
                    ('note_body',
                     (('[8] Considerant, "Destinee Sociale," tome i., p. 134.', 0, 0),
                      ('[8] Considerant, "Destinee Sociale," tome i., p. 134.', 0, 0))),
                    ('note_body',
                     (('[9] The principles of Fourierism are clearly set forth and powerfully\n'
                       'defended in the vari',
                       0,
                       0),
                      ('es, are quite independent of, and\n'
                       'separable from, the principles of his industrial system.',
                       0,
                       0)))],
         'brackets': [('envelope', 0, (('[eBook #38138]', 0, 0), ('[eBook #38138]', 0, 0)), None),
                      ('note_marker',
                       0,
                       (('ween atrocity or folly."[1]\n\nSo much for the poor. ', 24, 24),
                        ('ween atrocity or folly."[1]\n\nSo much for the poor. ', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('inciple of competition."[2]\n\nThe Fourierists, throu', 24, 24),
                        ('inciple of competition."[2]\n\nThe Fourierists, throu', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('behind his\n    counter."[3]\n\nSecondly, they assert ', 24, 24),
                        ('behind his\n    counter."[3]\n\nSecondly, they assert ', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('industrial system only."[4]\n\nOne of the leading ide', 24, 24),
                        ('industrial system only."[4]\n\nOne of the leading ide', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('   by the transaction.\'"[5]\n\nTo a similar effect Ow', 24, 24),
                        ('   by the transaction.\'"[5]\n\nTo a similar effect Ow', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       ((' to\n    come to an end!"[6]\n\nThe following is one o', 24, 24),
                        (' to\n    come to an end!"[6]\n\nThe following is one o', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('one would be abandoned."[7]\n\nIn the opinion of the ', 24, 24),
                        ('one would be abandoned."[7]\n\nIn the opinion of the ', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       ((' which is cast to them."[8]\n\nThis disastrous result', 24, 24),
                        (' which is cast to them."[8]\n\nThis disastrous result', 24, 24)),
                       None),
                      ('note_marker',
                       0,
                       (('w scheme of social life.[9]\n\nThe result of our revi', 24, 24),
                        ('w scheme of social life.[9]\n\nThe result of our revi', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('\n\nTHE END.\n\nFOOTNOTES:\n\n[1] See Louis Blanc, "Organ', 24, 24),
                        ('\n\nTHE END.\n\nFOOTNOTES:\n\n[1] See Louis Blanc, "Organ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('on, pp. 6, 11,\n53, 57.\n\n[2] See Louis Blanc, "Organ', 24, 24),
                        ('on, pp. 6, 11,\n53, 57.\n\n[2] See Louis Blanc, "Organ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('\nedition. Paris, 1845.\n\n[3] See Considerant, "Desti', 24, 24),
                        ('\nedition. Paris, 1845.\n\n[3] See Considerant, "Desti', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       ((', 3me\ned. Paris, 1848.\n\n[4] See "Destinee Sociale,"', 24, 24),
                        (', 3me\ned. Paris, 1848.\n\n[4] See "Destinee Sociale,"', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('nt, tome i. pp. 38-40.\n\n[5] See Considerant, "Desti', 24, 24),
                        ('nt, tome i. pp. 38-40.\n\n[5] See Considerant, "Desti', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('\nedition, Paris, 1848.\n\n[6] Considerant, "Destinee ', 24, 24),
                        ('\nedition, Paris, 1848.\n\n[6] Considerant, "Destinee ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('" tome i., pp. 59, 60.\n\n[7] Considerant, "Destinee ', 24, 24),
                        ('" tome i., pp. 59, 60.\n\n[7] Considerant, "Destinee ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('" tome i., pp. 60, 61.\n\n[8] Considerant, "Destinee ', 24, 24),
                        ('" tome i., pp. 60, 61.\n\n[8] Considerant, "Destinee ', 24, 24)),
                       None),
                      ('note_body (number label)',
                       0,
                       (('ale," tome i., p. 134.\n\n[9] The principles of Fouri', 24, 24),
                        ('ale," tome i., p. 134.\n\n[9] The principles of Fouri', 24, 24)),
                       None)],
         'units': [('s01', 'INTRODUCTORY', 'INTRODUCTORY', ('INTRODUCTORY.', 0, 0), 'INTRODUCTORY.'),
                   ('s02',
                    'SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY',
                    'SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY',
                    ('SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY.', 0, 0),
                    'SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY.'),
                   ('s03',
                    'THE SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY EXAMINED',
                    'THE SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY EXAMINED',
                    ('THE SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY EXAMINED.', 0, 0),
                    'THE SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY EXAMINED.'),
                   ('s04',
                    'THE DIFFICULTIES OF SOCIALISM',
                    'THE DIFFICULTIES OF SOCIALISM',
                    ('THE DIFFICULTIES OF SOCIALISM.', 0, 0),
                    'THE DIFFICULTIES OF SOCIALISM.'),
                   ('s05',
                    'THE IDEA OF PRIVATE PROPERTY NOT FIXED BUT VARIABLE',
                    'THE IDEA OF PRIVATE PROPERTY NOT FIXED BUT VARIABLE',
                    ('THE IDEA OF PRIVATE PROPERTY NOT FIXED BUT VARIABLE.', 0, 0),
                    'THE IDEA OF PRIVATE PROPERTY NOT FIXED BUT VARIABLE.')]}}

# Independently audited ledger counts per pinned source.
EXPECTED_LEDGER = {34901: {'envelope': 2,
         'chapter_heading': 5,
         'front_matter': 3,
         'editor_introduction': 1,
         'epigraph': 1,
         'note_marker': 9,
         'note_heading': 3,
         'note_body': 9},
 11224: {'envelope': 2,
         'chapter_heading': 5,
         'front_matter': 1,
         'note_marker': 4,
         'note_heading': 2,
         'note_body': 4,
         'terminal_matter': 1},
 27083: {'envelope': 2,
         'chapter_heading': 4,
         'front_matter': 1,
         'note_marker': 3,
         'note_body': 3,
         'terminal_matter': 1,
         'envelope_exception': 1},
 5669: {'envelope': 2,
         'chapter_heading': 19,
        'front_matter': 2,
        'transcriber_note': 2,
        'note_marker': 11,
        'terminal_matter': 1,
        'note_heading': 1,
        'note_body': 11},
 10378: {'envelope': 2,
         'chapter_heading': 7,
         'transcriber_note': 1,
         'front_matter': 1,
         'note_marker': 10,
         'edition_marks': 22,
         'note_heading': 1,
         'note_body': 10},
 38138: {'envelope': 2,
         'chapter_heading': 5,
         'front_matter': 3,
         'transcriber_note': 1,
         'editor_notice': 1,
         'note_marker': 9,
         'terminal_matter': 1,
         'note_heading': 1,
         'note_body': 9,
         'corrections_table': 1}}

# Expected note sequences per printed note series, plus referring-unit assignment.
NOTE_GROUPS = {34901: [('ch02','6 7 8 9 10'),('ch03','11 12 13'),('ch04','14')],
    11224: [('ch02','A B'),('ch05','C D')],27083: [('ch01','1'),('ch03','1 2')],
    5669: [('ch03','1'),('ch04','2'),('ch07','3'),('ch10','4 5 6 7'),('ch14','8'),('ch15','9'),('ch17','10'),('ch18','11')],
    10378: [('ch01','1'),('ch04','2'),('ch07','3 4 5 6 7 8 9 10')],
    38138: [('s02','1 2 3 4 5 6 7 8'),('s04','9')]}
CONTAMINATION = {
    'envelope': ('*** START OF','*** END OF','Project Gutenberg License','[eBook #'),
    'envelope_exception': ("End of Project Gutenberg's The Subjection of Women",),
    'front_matter': ('With an Introduction by','LIST OF CONTENTS','CONTENTS.','SEVENTH EDITION','Produced by Adrian Mastronardi','LONGMANS, GREEN, READER, AND DYER'),
    'transcriber_note': ('Transcriber','Redactor','Footnotes initially'),
    'editor_introduction': ('Courtney','COURTNEY','LL.D.'),
    'editor_notice': ('PRELIMINARY NOTICE','HELEN TAYLOR.'),
    'corrections_table': ('Typographical errors corrected in text:', 'founddation replaced with foundation'),
    'epigraph': ('The grand, leading principle, towards which every argument','WILHELM VON HUMBOLDT: _Sphere and Duties of'),
    'note_heading': ('FOOTNOTES:','FOOTNOTE:','Footnotes:','NOTES:'),
    'note_body': ('[Footnote ', '[Mr. Herbert Spencer, in a private communication'),
    'note_marker': tuple(f'[{x}]' for x in [*range(1,15),'A','B','C','D']),
    'edition_marks': ('[Miss Helen Taylor,', '[at my daughter\'s suggestion]', '[by my daughter and myself,]'),
    'terminal_matter': ('THE END.','The End'),
    # Exact heading paragraphs are checked separately, not as prose substrings.
    'chapter_heading': (),
}
EXCEPTIONS = {34901: ['FOOTNOTE: -> note_heading'],11224: ['THE END. -> terminal_matter'],
    27083: ['  THE END. -> terminal_matter',"End of Project Gutenberg's The Subjection of Women, by John Stuart Mill -> envelope_exception"],
    5669: ['The End -> terminal_matter'],10378: ['NOTES: -> note_heading'],38138: ['THE END. -> terminal_matter']}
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

def gloss_spans(t):
    out=[]; cursor=0
    while True:
        x=t.find('[Greek:',cursor)
        if x<0: return out
        y=balanced(t,x,'[',']',len(t));out.append(t[x:y]);cursor=y

def render(t):
    # Preserve paragraph order and exact Greek glosses and separator lines; flatten other wraps.
    paras=[]
    for p in re.split(r'\n[ \t]*\n',t):
        if not p.strip(): continue
        if SEP.fullmatch(p): paras.append(p); continue
        glosses=gloss_spans(p)
        for g in glosses: require(p.count(g)==1,'Repeated Greek gloss in paragraph')
        # The bracket spans have already been checked by a balanced scan; no bracket stripping here.
        for i,g in enumerate(glosses):
            placeholder=f'\x00G{i}\x00'; require(placeholder not in p,'Placeholder collision'); p=p.replace(g,placeholder)
        p=flat(p)
        for i,g in enumerate(glosses): p=p.replace(f'\x00G{i}\x00',g)
        paras.append(p)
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
            require(unique(s,marker)+left==x,'Heading marker mismatch')
            ledger.add(x,x+len(head),'chapter_heading')
        locator=f'{spec["short"]} ({spec["year"]}), {loc}'
        units.append(dict(unit_id=f'{spec["name"]}-{code}',code=code,title=title,locator=locator,start=x,heading=head))
    require([u['start'] for u in units]==sorted(set(u['start'] for u in units)), 'Unit order')
    first_heading=next(u['start'] for u in units if u['heading'])
    pattern={34901:r'(?m)^CHAPTER [IVX]+\.$',11224:r'(?m)^CHAPTER [IVX]+\.$',27083:r'(?m)^CHAPTER [IVX]+\.$',5669:r'(?m)^Chapter [IVX]+--[^\n]+$',10378:r'(?m)^CHAPTER [IVX]+\.?$',38138:r'(?m)^[A-Z][A-Z ,;:\-?]+\.$'}[n]
    found=[first_heading+m.start() for m in re.finditer(pattern,s[first_heading:end]) if m[0]!='THE END.']
    expected_headings=[u['start'] for u in units if u['heading'] and u['code']!='preface']
    require(found==expected_headings,f'pg{n} independent chapter heading detection')
    for i,u in enumerate(units): u['end']=units[i+1]['start'] if i+1<len(units) else end
    def owner(x): return next((u['code'] for u in units if u['start']<=x<u['end']),None)
    inventory=[]; greek=[]; variants=[]; marker_groups={}; body_groups={}; editor_markers=[]; editor_bodies=[]; pending=[]
    located=[]
    for shape,depth,pair,expected_gloss in spec['brackets']:
        x,y=locate(s,pair); require(s[x]=='[' and balanced(s,x,'[',']',len(s))==y,'Balanced span mismatch')
        t=s[x:y]; located.append((x,y,depth)); cat=shape.split(' (')[0]
        rec=dict(shape=shape,depth=depth,lf_line_range=[ledger.line(x),ledger.line(y-1)],preview=t[:60],end_preview=t[-60:],unit=owner(x))
        if shape=='note_marker':
            require(re.fullmatch(r'\[(?:\d+|[A-Z])\]',t) is not None,'Marker shape'); ledger.add(x,y,'note_marker'); marker_groups.setdefault(owner(x),[]).append(t[1:-1])
        elif shape=='note_body (bracketed)':
            m=re.match(r'\[Footnote ([0-9A-Z]+):',t); require(m is not None,'Note body shape'); ledger.add(x,y,'note_body'); body_groups.setdefault(owner(x),[]).append(m[1])
        elif shape=='note_body (number label)':
            require(re.fullmatch(r'\[\d+\]',t) is not None,'Number label shape'); body_groups.setdefault(owner(x),[]).append(t[1:-1])
        elif shape.startswith('Greek gloss'):
            require(t==expected_gloss and s.count(t)==1,'Greek gloss exactness'); greek.append(t)
        elif shape.startswith('edition_marks'):
            require(n==10378,'Variant file'); ledger.add(x,x+1,'edition_marks'); ledger.add(y-1,y,'edition_marks'); variants.append(t[1:-1])
        elif shape.startswith('editor_introduction'):
            require(re.fullmatch(r'\[\d+\]',t) is not None,'Editor apparatus shape'); (editor_bodies if s[x-1]=='\n' else editor_markers).append(t[1:-1])
        elif shape=='PENDING': pending.append(dict(file=f'pg{n}.txt',lf_line=ledger.line(x),preview=t[:60]))
        inventory.append(rec)
    # Independent stack scan enumerates EVERY bracket, including nested and outside envelope.
    stack=[]; observed=[]
    for i,c in enumerate(s):
        if c=='[': stack.append(i)
        elif c==']':
            require(bool(stack),'Unmatched closing bracket'); x=stack.pop(); observed.append((x,i+1,len(stack)))
    require(not stack and sorted(observed)==sorted(located),'Bracket inventory changed')
    ledger.check_overlap()
    for rec,(x,y,depth) in zip(inventory,located):
        if rec['shape'].startswith(('Greek gloss','edition_marks')) or rec['shape']=='PENDING': continue
        expected=rec['shape'].split(' (')[0]
        require(any(a<=x<y<=b and r['category']==expected for a,b,r in ledger),'Bracket not covered: '+str(rec))
    expected={k:v.split() for k,v in NOTE_GROUPS[n]}; require(marker_groups==expected,f'pg{n} marker groups {marker_groups}')
    nums=[v for values in marker_groups.values() for v in values]; body_nums=[v for values in body_groups.values() for v in values]
    require(nums==body_nums,f'pg{n} body sequence {body_nums}, markers {nums}')
    if n in (34901,11224,27083): require(marker_groups==body_groups,'Per-chapter note mismatch')
    if n==34901: require(editor_markers==editor_bodies==list('12345'),'Courtney notes 1-5')
    # Numbered note series are explicit above; verify contiguous sequence (Liberty continues editor 1-5).
    series=[nums] if n!=27083 else [expected['ch01'],expected['ch03']]
    for seq in series:
        wanted=list('ABCD') if n==11224 else [str(i) for i in range(6 if n==34901 else 1,(6 if n==34901 else 1)+len(seq))]
        require(seq==wanted,'Noncontiguous printed note series')
    def complement(a,b):
        out=[];cursor=a
        for x,y,r in ledger:
            if x>=b or y<=a:continue
            require(a<=x<y<=b,'Strip crosses unit boundary');out.append(s[cursor:x]);cursor=y
        out.append(s[cursor:b]);return ''.join(out)
    clean=[]; bodies=[]; unit_report=[]
    for u in units:
        retained=complement(u['start'],u['end']); text=render(retained)
        require(text and compact(text)==compact(retained),'Unit rendering changed text')
        if u['heading'] is not None:
            require(not flat(text).startswith(flat(u['heading'])),f'{u["unit_id"]}: own heading survives at unit start')
        if u['code']=='dedication':
            first=unique(s,'_To the beloved and deplored memory of her who was the inspirer, and in');last=unique(s,'write, unprompted and unassisted by her all but unrivalled wisdom._')+len('write, unprompted and unassisted by her all but unrivalled wisdom._')
            require(text==render(s[first:last]),'Dedication contains non-dedication text')
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]',text]);bodies.append(text)
        unit_report.append(dict(unit_id=u['unit_id'],title=u['title'],heading=u['heading'],date=str(spec['year']),locator=u['locator'],lf_line_range=[ledger.line(u['start']),ledger.line(u['end']-1)],word_count=len(text.split())))
    body='\n\n'.join(bodies); payload='\n\n'.join(clean)+'\n'
    require(compact(body)==compact(complement(0,len(s))),'Whole-source complement mismatch')
    counts=Counter(r['category'] for _,_,r in ledger); chars=Counter()
    require(dict(counts)==EXPECTED_LEDGER[n],f'pg{n} unexpected ledger counts: {dict(counts)}')
    for _,_,r in ledger: chars[r['category']]+=r['non_whitespace_chars']
    inside=nc(s[start:end]); kept=nc(body); stripped=sum(v for k,v in chars.items() if k!='envelope')
    require(inside-kept-stripped==0 and nc(s)-kept-sum(chars.values())==0,'Conservation')
    structural=nc(payload)-kept; require(structural==sum(nc(c) for c in clean[::2]),'Structural conservation')
    bad={k:contamination(body,v) for k,v in CONTAMINATION.items()}
    # Chapter headings and their constituent title/number paragraphs are exact
    # contamination terms. Match whole paragraphs to avoid ordinary prose hits.
    heading_terms={flat(p) for u in units if u['heading'] for p in re.split(r'\n[ \t]*\n',u['heading']) if p.strip()}
    heading_terms.update(flat(u['heading']) for u in units if u['heading'])
    bad['chapter_heading']=sorted(heading_terms & {flat(p) for p in body.split('\n\n')})
    require(not any(bad.values()),f'pg{n} contamination {bad}')
    require(sorted(gloss_spans(body))==sorted(greek),'Greek inventory changed')
    for g in greek: require(body.count(g)==1,'Greek gloss not exactly once')
    require(body.count('[')==body.count(']')==len(greek),'Bracket contamination')
    compact_body=compact(body)
    for v in variants: require(compact(v) in compact_body and '['+compact(v)+']' not in compact_body,'Variant missing or wrapped')
    # Every stripped span has its exact source text checked absent where the text is
    # unambiguously apparatus, rather than a shared marker or bracket character.
    for x,y,r in ledger:
        if r['category'] in ('note_body','transcriber_note','editor_introduction','editor_notice','corrections_table','epigraph','front_matter','envelope_exception'):
            term=flat(s[x:y])
            if r['category']=='front_matter' and '\n' not in s[x:y]:
                require(term not in [flat(p) for p in body.split('\n\n')], 'Standalone title survives: '+term)
            else: require(term not in flat(body),'Exact stripped apparatus survives: '+r['category'])
    separators=[]
    for m in SEP.finditer(s,start,end):
        covered=next((r['category'] for a,b,r in ledger if a<=m.start()<m.end()<=b),None)
        separators.append(dict(lf_line=ledger.line(m.start()),text=m[0],category=covered or 'retained'))
    for t,c in Counter(r['text'] for r in separators if r['category']=='retained').items(): require(body.count(t)==c,'Separator formatting/count changed')
    excluded_headings=[dict(category=r['category'],lf_line_range=r['lf_line_range'],text=s[x:y] if r['category']=='front_matter' else s[x:s.find('\n',x) if '\n' in s[x:y] else y]) for x,y,r in ledger if r['category'] in ('front_matter','editor_introduction','editor_notice','note_heading','terminal_matter','envelope_exception','corrections_table','transcriber_note','epigraph')]
    if n==34901:
        # The editor's own numbered divisions and note heading are inside the
        # introduction strip; inventory them without overlapping its ledger entry.
        a,b,_=next((a,b,r) for a,b,r in ledger if r['category']=='editor_introduction')
        for marker in ('I.','II.','III.','FOOTNOTES:'):
            x=unique(s,'\n'+marker+'\n',a,b)+1
            excluded_headings.append(dict(category='editor_introduction',lf_line_range=[ledger.line(x),ledger.line(x)],text=marker))
    if n==38138:
        for marker,category in (("    | Transcriber's Note:                                       |",'transcriber_note'),('    | Typographical errors corrected in text:                   |','corrections_table')):
            x=unique(s,marker);excluded_headings.append(dict(category=category,lf_line_range=[ledger.line(x),ledger.line(x)],text=marker))
    excluded_headings.sort(key=lambda h:h['lf_line_range'])
    return payload,dict(excluded_headings=excluded_headings,source_sha256=spec['sha256'],raw_bytes=spec['bytes'],units=unit_report,headings=[dict(unit_id=u['unit_id'],text=u['heading'],lf_line=ledger.line(u['start']),lf_line_range=[ledger.line(u['start']),ledger.line(u['start']+len(u['heading'])-1)],category='chapter_heading') for u in units if u['heading']],stripped_spans=[r for _,_,r in ledger],ledger_counts=dict(counts),category_non_whitespace_chars=dict(chars),bracket_inventory=inventory,bracket_shapes=dict(Counter(r['shape'] for r in inventory)),footnotes=dict(markers=marker_groups,bodies=body_groups,count=len(nums),editor_markers=editor_markers,editor_bodies=editor_bodies,sequence_valid=True),greek_glosses=greek,variants=[dict(preview=v[:60],words=len(v.split())) for v in variants],decorative_separators=separators,exceptions=EXCEPTIONS[n],pending=pending,conservation=dict(source_non_whitespace_chars=nc(s),envelope_non_whitespace_chars=inside,clean_non_whitespace_chars=kept,inside_stripped_non_whitespace_chars=stripped,all_stripped_non_whitespace_chars=sum(chars.values()),difference=inside-kept-stripped,whole_source_difference=nc(s)-kept-sum(chars.values()),structural_non_whitespace_chars=structural),retained_character_sequence_passed=True,contamination=dict(passed=True,matches=bad),clean_sha256=sha(payload.encode()))

def main():
    results={}
    manifest=json.loads((BASE/'manifest.json').read_bytes())
    require(manifest['figure_id']=='john_stuart_mill','Manifest figure mismatch')
    require([(p['gutenberg_number'],p['sha256']) for p in manifest['source_provenance']]==[(n,spec['sha256']) for n,spec in SOURCES.items()],'Manifest pins differ from recipe')
    for n,spec in SOURCES.items():
        path=BASE/f'data/raw/pg{n}.txt';s=load_pinned(path,spec['sha256'],str(BASE/'fetch.sh'))
        raw=path.read_bytes();require(len(raw)==spec['bytes'] and raw.count(b'\r\n')==raw.count(b'\n') and '\r' not in s,'Bytes/CRLF mismatch')
        results[spec['name']]=strip_source(n,s)
    require(sum(len(r['units']) for _,r in results.values())==46,'Total units')
    require(sum(len(r['bracket_inventory']) for _,r in results.values())==128,'Total brackets')
    expected_exclusions=[f'{name}: {cat}: {count} spans' for name,(_,r) in results.items() for cat,count in r['ledger_counts'].items()]
    require(manifest['exclusions']==expected_exclusions,'Manifest exclusions differ from ledger')
    dest=BASE/'data/clean';dest.mkdir(parents=True,exist_ok=True);report={}
    for name,(clean,r) in results.items():
        (dest/f'{name}.txt').write_bytes(clean.encode());report[name]=r
        print(f'{name}: raw SHA-256 {r["source_sha256"]}; conservation {r["conservation"]}; units {len(r["units"])}; footnotes {r["footnotes"]["count"]}; stripped spans {len(r["stripped_spans"])}; clean SHA-256 {r["clean_sha256"]}')
    (BASE/'data/strip_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print(f'Total units: {sum(len(r["units"]) for r in report.values())}; brackets: {sum(len(r["bracket_inventory"]) for r in report.values())}; PENDING: {sum(len(r["pending"]) for r in report.values())}')

if __name__=='__main__': main()
