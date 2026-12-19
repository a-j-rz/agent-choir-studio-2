"""Chunk the verified clean Montessori texts. Run from the repository root, after acquire.py:

    python corpora/maria_montessori/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json, manifest.json and the pinned raw files; writes
data/chunks.jsonl and data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter: no split point lies in a run-in line (rule 3: her headings
inside a unit and her run-in titles stay the first line of their section). The kit's title_check then verifies every
unit independently. Locators name the work, the unit's year and the division; none is finer than the unit.

What is protected comes to this file from the strip report, which acquire.py writes. It is checked against
statements that never pass through that report: the recipe's pinned SECTION_LINES, found in each unit's clean text by
this file's own code; and the third statement below (O68), literals written here from the verified build: per-unit
counts of run-in lines, a digest of each work's run-in lines, shape tests of this file's own over every paragraph,
the printed heading's words for every unit title, each unit's date, and each unit's first and last eight words.
Those words are also recounted from the raw file by this file's own regexes (O73), and the three readings (the
literal, the raw file's, the clean text's) must agree.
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
from corpus_kit.source import load_pinned  # noqa: E402

BASE = Path('corpora/maria_montessori')
# (Gutenberg number, clean file, translator), in Manifest order.
SOURCES = ((39863, 'montessori_method', 'Anne E. George'), (46643, 'pedagogical_anthropology', 'Frederic Taber Cooper'),
           (29635, 'own_handbook', None), (24727, 'spontaneous_activity', 'Florence Simmonds'))
# Independent of configuration: the hazards audited in her kept text (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Esq', 'Wm', 'M', 'Mme', 'Mlle', 'ed', 'ch', 'chap', 'c', 'Vol', 'Fig', 'Figs', 'Sig',
    'cm', 'mm', 'kg', 'gr', 'cu'))
# ───── The third statement (O68): literals, written from the verified build ─────
# Neither acquire.py nor the strip report is read for these. Unit id: date, in clean-file order.
UNITS = {
    'mm-met-preface': '1912', **{f'mm-met-c{i:02d}': '1912' if i in (20, 21) else '1909' for i in range(1, 23)},
    'mm-pa-preface': '1910', 'mm-pa-intro': '1910',
    **{f'mm-pa-c01{k}': '1910' for k in 'abcd'}, 'mm-pa-c02a': '1910', 'mm-pa-c02b': '1910',
    **{f'mm-pa-c{i:02d}': '1910' for i in range(3, 11)},
    'mm-hb-note': '1914', 'mm-hb-preface': '1914', **{f'mm-hb-s{i:02d}': '1914' for i in range(1, 12)},
    **{f'mm-sa-c{i:02d}': '1916' for i in range(1, 9)}, 'mm-sa-c09a': '1916', 'mm-sa-c09b': '1916',
}
TOTAL_UNITS = 62
# The token gate's value (rule 14): at 330 two chunks ran over 512 tokens; a higher value must be swept again.
MAX_WORDS = 320
# Unit id: run-in lines; units not listed have none.
PROTECTED_COUNTS = {
    'mm-met-c03': 1, 'mm-met-c04': 2, 'mm-met-c05': 3, 'mm-met-c06': 1, 'mm-met-c07': 1, 'mm-met-c08': 12,
    'mm-met-c09': 3, 'mm-met-c10': 1, 'mm-met-c12': 4, 'mm-met-c13': 15, 'mm-met-c15': 11, 'mm-met-c16': 1,
    'mm-met-c17': 5, 'mm-met-c18': 1, 'mm-met-c19': 6, 'mm-met-c20': 6, 'mm-pa-intro': 8, 'mm-pa-c01a': 6,
    'mm-pa-c01b': 20, 'mm-pa-c01c': 28, 'mm-pa-c01d': 2, 'mm-pa-c02a': 33, 'mm-pa-c02b': 12, 'mm-pa-c03': 9,
    'mm-pa-c04': 2, 'mm-pa-c05': 19, 'mm-pa-c06': 41, 'mm-pa-c07': 46, 'mm-pa-c08': 1, 'mm-pa-c09': 10,
    'mm-pa-c10': 2, 'mm-hb-s02': 1, 'mm-hb-s03': 1, 'mm-hb-s06': 3, 'mm-hb-s08': 2, 'mm-sa-c01': 4,
    'mm-sa-c02': 9, 'mm-sa-c03': 8, 'mm-sa-c05': 1, 'mm-sa-c09a': 6, 'mm-sa-c09b': 5,
}
# Per work: the SHA-256 of its run-in lines, read by shape, in order, joined by line breaks (the verified build's).
RUNIN_SHA = {
    'montessori_method': 'd0752c1d444c33ae3730bf346d051c798ebd0bff86bf4aa9bed07d435dac7ddd',
    'pedagogical_anthropology': '824dcd2e6d6593213e1e022ce2f893936cfa22e13d3b957986770c5b4ec247cc',
    'own_handbook': '414a887e040fecd23580dead60b3920e578a06042c41b311874aec787b94a752',
    'spontaneous_activity': '77e849c85ec9ca2da1558d5909143babf81c54fd40db74a0a12763b1b7136b6b',
}
# Unit id: the distinctive words of its printed heading, each of which its printed headings (the strip report's),
# its title and its locator must contain (case, bold marks and underscores ignored, whole words).
HEADING_WORDS = {
    'mm-met-preface': ('PREFACE TO THE AMERICAN EDITION',),
    'mm-met-c01': ('A CRITICAL CONSIDERATION OF THE NEW PEDAGOGY IN ITS RELATION TO MODERN SCIENCE',),
    'mm-met-c02': ('HISTORY OF METHODS',),
    'mm-met-c03': ('INAGURAL ADDRESS DELIVERED ON THE OCCASION OF THE OPENING OF ONE OF THE "CHILDREN\'S HOUSES"',),
    'mm-met-c04': ('PEDAGOGICAL METHODS USED IN THE "CHILDREN\'S HOUSES"',),
    'mm-met-c05': ('DISCIPLINE',),
    'mm-met-c06': ('HOW THE LESSONS SHOULD BE GIVEN',),
    'mm-met-c07': ('EXERCISES OF PRACTICAL LIFE',),
    'mm-met-c08': ('REFECTION', "THE CHILD'S DIET"),
    'mm-met-c09': ('MUSCULAR EDUCATION', 'GYMNASTICS'),
    'mm-met-c10': ('NATURE IN EDUCATION', 'AGRICULTURAL LABOUR', 'CULTURE OF PLANTS AND ANIMALS'),
    'mm-met-c11': ('MANUAL LABOUR', "THE POTTER'S ART AND BUILDING"),
    'mm-met-c12': ('EDUCATION OF THE SENSES',),
    'mm-met-c13': ('EDUCATION OF THE SENSES AND ILLUSTRATIONS OF THE DIDACTIC MATERIAL', 'GENERAL SENSIBILITY; THE TACTILE, THERMIC, BARIC, AND STEREOGNOSTIC SENSES'),
    'mm-met-c14': ('GENERAL NOTES ON THE EDUCATION OF THE SENSES',),
    'mm-met-c15': ('INTELLECTUAL EDUCATION',),
    'mm-met-c16': ('METHODS FOR THE TEACHING OF READING AND WRITING',),
    'mm-met-c17': ('DESCRIPTION OF THE METHOD AND DIDACTIC MATERIAL USED',),
    'mm-met-c18': ('LANGUAGE IN CHILDHOOD',),
    'mm-met-c19': ('TEACHING OF NUMERATION; INTRODUCTION TO ARITHMETIC',),
    'mm-met-c20': ('SEQUENCE OF EXERCISES',),
    'mm-met-c21': ('GENERAL REVIEW OF DISCIPLINE',),
    'mm-met-c22': ('CONCLUSIONS AND IMPRESSIONS',),
    'mm-pa-preface': ('PREFACE',),
    'mm-pa-intro': ('INTRODUCTION', 'THE MODERN TENDENCIES OF ANTHROPOLOGY AND THE RELATION THAT THEY BEAR TO PEDAGOGY'),
    'mm-pa-c01a': ('CERTAIN PRINCIPLES OF GENERAL BIOLOGY',),
    'mm-pa-c01b': ('FORM AND TYPES OF STATURE',),
    'mm-pa-c01c': ('THE STATURE',),
    'mm-pa-c01d': ('WEIGHT',),
    'mm-pa-c02a': ('CRANIOLOGY',),
    'mm-pa-c02b': ('FACE AND VISAGE',),
    'mm-pa-c03': ('THE THORAX',),
    'mm-pa-c04': ('THE PELVIS',),
    'mm-pa-c05': ('THE LIMBS',),
    'mm-pa-c06': ('THE SKIN AND THE PIGMENTS',),
    'mm-pa-c07': ('TECHNICAL PART',),
    'mm-pa-c08': ('STATISTICAL METHODOLOGY',),
    'mm-pa-c09': ('BIOGRAPHICAL HISTORY OF THE PUPIL AND HIS ANTECEDENTS',),
    'mm-pa-c10': ('THE APPLICATION OF BIOMETRY TO ANTHROPOLOGY FOR THE PURPOSE OF DETERMINING THE MEDIAL MEN',),
    'mm-hb-note': ('NOTE BY THE AUTHOR',),
    'mm-hb-preface': ('PREFACE',),
    'mm-hb-s01': ("DR. MONTESSORI'S OWN HANDBOOK",),
    'mm-hb-s02': ('A "CHILDREN\'S HOUSE"',),
    'mm-hb-s03': ('THE METHOD',),
    'mm-hb-s04': ('MOTOR EDUCATION',),
    'mm-hb-s05': ('SENSORY EDUCATION',),
    'mm-hb-s06': ('LANGUAGE AND KNOWLEDGE OF THE WORLD',),
    'mm-hb-s07': ('FREEDOM',),
    'mm-hb-s08': ('WRITING',),
    'mm-hb-s09': ('THE READING OF MUSIC',),
    'mm-hb-s10': ('ARITHMETIC',),
    'mm-hb-s11': ('MORAL FACTORS',),
    'mm-sa-c01': ("A SURVEY OF THE CHILD'S LIFE",),
    'mm-sa-c02': ('A SURVEY OF MODERN EDUCATION',),
    'mm-sa-c03': ('MY CONTRIBUTION TO EXPERIMENTAL SCIENCE',),
    'mm-sa-c04': ('THE PREPARATION OF THE TEACHER',),
    'mm-sa-c05': ('ENVIRONMENT',),
    'mm-sa-c06': ('ATTENTION',),
    'mm-sa-c07': ('WILL',),
    'mm-sa-c08': ('INTELLIGENCE',),
    'mm-sa-c09a': ('IMAGINATION',),
    'mm-sa-c09b': ('THE MORAL QUESTION',),
}
# Unit id: the title its title and locator carry where its printed heading is not its title (the Handbook's first
# section is headed by the book's half-title; its title is the contents').
TITLE_WORDS = {'mm-hb-s01': ('Introductory Remarks',)}
# Unit id: (its first eight words, its last eight words), whitespace-delimited, of the verified build's kept text.
FIRST_LAST = {
    'mm-met-preface': ('In February, 1911, Professor Henry W. Holmes, of',
                         'expression of my gratitude. MARIA MONTESSORI. ROME, 1912.'),
    'mm-met-c01': ('It is not my intention to present a',
                     'fights for this cause, fights for human regeneration."'),
    'mm-met-c02': ('If we are to develop a system of',
                     'are also planning to annex a "communal kitchen."'),
    'mm-met-c03': ('It may be that the life lived by',
                     'bad conduct the educational work of the institution.'),
    'mm-met-c04': ('As soon as I knew that I had',
                     'as simple as the egg of Christopher Columbus.'),
    'mm-met-c05': ('The pedagogical method of _observation_ has for its',
                     'we might say, the _culture_ of human life.'),
    'mm-met-c06': ('Given the fact that, through the regime of',
                     'century the yokes of every form of slavery.'),
    'mm-met-c07': ('PROPOSED WINTER SCHEDULE OF HOURS IN THE "CHILDREN\'S',
                     'morning talk we pass to the various lessons.'),
    'mm-met-c08': ('In connection with the exercises of practical life,',
                     'larger children extended to the fork and knife).'),
    'mm-met-c09': ('The generally accepted idea of gymnastics is, I',
                     'we hold the voice upon the guttural _g_.'),
    'mm-met-c10': ('Itard, in a remarkable pedagogical treatise: "_Des premiers',
                     'was the beloved possession of their little children.'),
    'mm-met-c11': ('Manual labour is distinguished from manual gymnastics by',
                     'cook the foods yielded by the fertile earth.'),
    'mm-met-c12': ('In a pedagogical method which is experimental the',
                     'of very slight differences in length and size.'),
    'mm-met-c13': ('The education of the tactile and the thermic',
                     'the peaceful silence of a new-born human life.'),
    'mm-met-c14': ('I do not claim to have brought to',
                     'order to supply the great and universal lack.'),
    'mm-met-c15': ('The sense exercises constitute a species of auto-education,',
                     'a chestnut coat and black mane and tail.'),
    'mm-met-c16': ('_Spontaneous Development of Graphic Language._ While I was',
                     'which is obtained in the third elementary grade.'),
    'mm-met-c17': ('FIRST PERIOD: EXERCISE TENDING TO DEVELOP THE MUSCULAR',
                     'shall form the personality of these little men.'),
    'mm-met-c18': ('Graphic language, comprising dictation and reading, contains articulate',
                     'which language is being established in the child.'),
    'mm-met-c19': ('Children of three years already know how to',
                     'which the children can readily handle and divide.'),
    'mm-met-c20': ('In the practical application of the method it',
                     'the harvest from the sowing of such seed.'),
    'mm-met-c21': ('The accumulated experience we have had since the',
                     'are the two paths to all civic progress.'),
    'mm-met-c22': ('In the "Children\'s Houses," the old-time teacher, who',
                     'of Immanuel Kant: "Perfect art returns to nature."'),
    'mm-pa-preface': ('For some time past much has been said',
                        'to the advancement of the school. MARIA MONTESSORI.'),
    'mm-pa-intro': ('HUMAN HYGIENE The Old Anthropology.-- _Anthropology_ was defined',
                      'as a _species_ and as a _social unit_.'),
    'mm-pa-c01a': ('In order to _understand_ the practical researches that',
                     'is that which should constitute our guiding purpose.'),
    'mm-pa-c01b': ('A few years ago, when anthropology first began',
                     'relations between the various parts constituting the whole.'),
    'mm-pa-c01c': ('While the figure and the type of stature',
                     'normal for the actual stature of the subject.'),
    'mm-pa-c01d': ('The _weight_ is a measure which should be',
                     'children include both the studious and the non-studious.'),
    'mm-pa-c02a': ('Having finished the study of general biological questions',
                     'respects man always has yielded woman the palm.'),
    'mm-pa-c02b': ('_The Limits of the Face._-- The face is',
                     'neck is an indication of a weak constitution.'),
    'mm-pa-c03': ('We have already had occasion to point out,',
                    'while the pelvis also suffers a characteristic deformity.'),
    'mm-pa-c04': ('_Anatomical Note._-- The five lumbar, the five sacral',
                    'that extends from the individual to the species.'),
    'mm-pa-c05': ('The study of the limbs is of great',
                    'preserving papillary imprints by the aid of photography.'),
    'mm-pa-c06': ('_Pigmentation and Cutaneous Apparatus._-- The outer covering of',
                    'indeed he becomes almost a redeemer of mankind.'),
    'mm-pa-c07': ('In a book the technical part can serve',
                    'that the figures are worthless without the _signature_.'),
    'mm-pa-c08': ('Having taken measurements with the rigorous technical precision',
                    'us the laws and the phenomena of anthropology.'),
    'mm-pa-c09': ('The child, like every other individual, represents an',
                    'as pedagogy, are laying new foundations upon it.'),
    'mm-pa-c10': ('_Theory of the Medial Man._-- _Measurements_ are used',
                    'for its advent, perhaps at no distant day.'),
    'mm-hb-note': ('As a result of the widespread interest that',
                     'Montessori Method," and "Pedagogical Anthropology." [Signed: Maria Montessori]'),
    'mm-hb-preface': ('If a preface is a light which should',
                        'on the luminous path of learning. MARIA MONTESSORI.'),
    'mm-hb-s01': ('Recent years have seen a remarkable improvement in',
                    'the improvement in the physical development of children.'),
    'mm-hb-s02': ('The "Children\'s House" is the _environment_ which is',
                    'smallest, to take their places at the instrument.'),
    'mm-hb-s03': ('The technique of my method as it follows',
                    'the education of the movements of the hand.'),
    'mm-hb-s04': ('The education of the movements is very complex,',
                    'any way from the appearance of the garden.'),
    'mm-hb-s05': ('My didactic material offers to the child the',
                    'disturb the peaceful atmosphere of the small community.'),
    'mm-hb-s06': ('The special importance of the sense of hearing',
                    'that their souls find therein a divine exultation.'),
    'mm-hb-s07': ('The success of these results is closely connected',
                    'are left free and unhampered, they will come."'),
    'mm-hb-s08': ('The child who has completed all the exercises',
                    'and then of reading, see my larger works.'),
    'mm-hb-s09': ('When the child knows how to read, he',
                    'exercises with the control of the musical sounds.'),
    'mm-hb-s10': ('The children possess all the instinctive knowledge necessary',
                    'method for older children are already far advanced.'),
    'mm-hb-s11': ('A brief description such as this, of the',
                    'and unto God the things that are God\'s."'),
    'mm-sa-c01': ("The general laws which govern the child's psychical",
                    'which causes "the bones of man to exult."'),
    'mm-sa-c02': ('The precepts which govern moral education and instruction.--',
                    'system of education, which calls loudly for reform.'),
    'mm-sa-c03': ('The organization of psychical life begins with the',
                    'development of work; (_b_) to changes of conduct.'),
    'mm-sa-c04': ('The possibility of observing the developments of the',
                    'Then she will begin to become a "teacher."'),
    'mm-sa-c05': ('Not only must the teacher be transformed, but',
                    'growth of his physical organism and strengthens it.'),
    'mm-sa-c06': ('The phenomenon to be expected from the little',
                    'the minimum of strain and all possible fulness.'),
    'mm-sa-c07': ('When the child chooses from among a considerable',
                    'within him and which should operate through him.'),
    'mm-sa-c08': ('Let us pause a moment to consider what',
                    'a work worthy of so great a result.'),
    'mm-sa-c09a': ('The creative imagination of science is based upon',
                     'will not have one till he is twenty.'),
    'mm-sa-c09b': ('When we said, to begin with, that positive',
                     'the chalice filled with the blood of Peace.'),
}
# Unit id: (words, paragraphs, SHA-256) of its kept text in the verified build, so that a change anywhere inside a unit
# fails here, not only at its ends (verifier round 1, E1: a strip moved with its guard landmark lost a paragraph in
# the middle of a unit and passed every other guard).
UNIT_TEXT = {
    'mm-met-preface': (405, 6, 'c04e5c1cd69bf4fa0a29781545bb78b24f0ebba1f073d8e93e240e640661ea5e'),
    'mm-met-c01': (7778, 73, '533c440f73e2cbdfa0daff845a61cfc920168824ebcbde7b0b77386c545fb1fb'),
    'mm-met-c02': (5653, 69, '44719a16e8795aeee95559504dcef26eaf3189540e0734e8a908e23d00130d0b'),
    'mm-met-c03': (7001, 88, '33bb52a3d54aef9b75bf988721ece78bae03e88b48cde7f2ceb07eaf9a8883ba'),
    'mm-met-c04': (3151, 40, 'd4293789eb4419d24cdc2cbc128e6387e97980ad81ef48b174993570af6fe65e'),
    'mm-met-c05': (6312, 74, '48dc2b7f744f191b0c23f304ed18bb93dfa1d7607ed42fe0d0966c4014cc8094'),
    'mm-met-c06': (3434, 26, '361220f339a4794b7f047db9cbbb3bd94b3fd9bd7167eba947a9a1f7c969b8b4'),
    'mm-met-c07': (1623, 22, 'bb3872da3578c9b07c84bf60c5ab9ce94ffb776698876267be4324842a0e00c3'),
    'mm-met-c08': (3208, 62, '7a72ee2855879a8497549bc45beb1fcdccc97e76e32c13b0670c8eb7787e6f7b'),
    'mm-met-c09': (3464, 40, '495fb6b54a89c741cc1b023eb8eeb3013ab62fc11c97b59f93f2c7040ad03382'),
    'mm-met-c10': (3848, 49, '518f8ce5e72c41cd13e5f5778e1c0c429e606cd6a2333dc6fe4c7072e42a1bb1'),
    'mm-met-c11': (1338, 16, 'fddfc6b6245377d776f8ec36bf627f9f74d423bc31321da105f3838c914785b2'),
    'mm-met-c12': (5123, 76, '07b9d8041fca595e77f85ce7894ff9aa25e45c2f83d3e170d59382b521012ff2'),
    'mm-met-c13': (8895, 98, '564d4337525daa5958376f0e772fe4feaf7cbf7d61e91735b84f3b53e0a58fda'),
    'mm-met-c14': (2498, 32, '15e4889dc263c5c6f57d5a05e551c3b8b71f964422f1cef00e9844e380530ad4'),
    'mm-met-c15': (6377, 63, 'c49c1305159a2641bbbd2351106e56f607b7482ae00ee520b805c50857539d69'),
    'mm-met-c16': (7353, 93, 'df78b18bf8e6da0918c44700e8370594e9ee1cac19bb85d2c28170fdc43054ef'),
    'mm-met-c17': (11619, 124, '86dcb512828ca48dc4392d21b27d14d61bcf2c5aacc6c8d9a3ffe001a3c1cfd6'),
    'mm-met-c18': (3909, 62, '7700dd409d4f356052fcd7fa5231233c3da717e5956e94c464a0f13c80c2c456'),
    'mm-met-c19': (3106, 38, 'c0407144cbeb388332557d0dbeeb1344c5e9e0d9d0ae76e21fe57681fbf2d3d9'),
    'mm-met-c20': (2050, 55, 'ac1ee55ba7b4ed73dc5564be5104054e9c08968ae57ba1f51468b695b1fb1636'),
    'mm-met-c21': (7345, 63, '7e1ed543cdbfdbffac934e133357ee9faf7a274b8b000debb6b5570189ff2f76'),
    'mm-met-c22': (1957, 22, '25e1244487915fcc8fb31820bd0901514d834c2e58d75c8a5b4fb968a9094e0a'),
    'mm-pa-preface': (654, 8, 'eead26a2907e79976231d63d136806a843ff445e0331e83545abcd1f0a59e10f'),
    'mm-pa-intro': (14651, 134, 'e02e7cba76f6b41a07e4b017ed471ed3f56c9b8ee5ad82c6df3219fdd32c31ed'),
    'mm-pa-c01a': (10078, 136, '391e926bee0ad4d5aef9b2c87c61b3b48de9899a34296f9fdbb8ecba7ff35f48'),
    'mm-pa-c01b': (12590, 154, '6a8f4d0e0c88ad8363b671723688ff35f4736718279b8923d1b0d7c6020f42fe'),
    'mm-pa-c01c': (23935, 302, '453cc1574b108965b2d4351abb0c758a7342f6f5dbc688b51c881c1ef7a0fc48'),
    'mm-pa-c01d': (4540, 66, '11fb19eb1ddfef494ca3e2c4ee4cdbd125fd007eca3280d64ab737c095b86892'),
    'mm-pa-c02a': (20271, 309, '9edf1d0ec7ed12f34a665c8363c9a216ca1745eaf0f44186f2202b6b92db8897'),
    'mm-pa-c02b': (9457, 140, 'c4db4e1f4847ef0ef0864e5f9b0f4862821d26e26191c09f8826034816728a7d'),
    'mm-pa-c03': (7245, 99, '1dbbb0583b1b310010f1b5892d5cc5ee14ae066df866f2c36cbfa575c5dd6f93'),
    'mm-pa-c04': (1042, 11, '0a3194045968c29155f2708b5059110bf754f43993f45d279ce95f21e5813e42'),
    'mm-pa-c05': (4695, 66, '87dd1e3cba6f0bd42a5d77a91b52cb08df82adc514a5c52e39990b4e35fb241b'),
    'mm-pa-c06': (14409, 230, '795d252977f3feabd0f8a8274e89b38114fe13f6661cd12970117dcc27527158'),
    'mm-pa-c07': (9525, 263, '52dd13bd743e279d8d2470f06e870c76d5da0967a9565361fa4c89f0ca80bdc6'),
    'mm-pa-c08': (3159, 47, '61c10e8f6a76c0d03ecfe6369c883b9e1cbad158c007406b8f789d5b530a2e83'),
    'mm-pa-c09': (14189, 171, '855e83c990831246d24d4a4d002bde892998bc8ba9e46452944deae962642949'),
    'mm-pa-c10': (9108, 110, '5fdbbdc95f7d5fcd53f919b2c3e4aa7cab9e843fd0c01477184e893a5c70a19d'),
    'mm-hb-note': (92, 2, '7478221882f43633a004f154a522836ee5bcc2d9adecfeae18f38172b066070f'),
    'mm-hb-preface': (315, 5, 'a21d0a14d5d922a8c22371f5d13ac236d2e0478ff96d37b85a97453e78b63722'),
    'mm-hb-s01': (1619, 28, 'c7a4f2119baf260ce5f2e2ba5445d44cad4090b8461b2ce0a7c05eb2d35f604a'),
    'mm-hb-s02': (1579, 15, '0b3b0079a0bbcec382d255dadaba080cb4357c37c85e30a52ac69f2ceee9d046'),
    'mm-hb-s03': (306, 6, 'c5d8b1e76a88ca04cd2e8f598dbf4a1cf2dbd3626f1743c56fe7b1eb61e98313'),
    'mm-hb-s04': (1835, 18, '39902533525a3962c8e31670118a268b214d1f95d0a720ec9cf34243c1881ddf'),
    'mm-hb-s05': (7869, 120, 'fcf110ed5b9654410d246f3affa033735e2999877a6f78ed8b1fdd5745b51b43'),
    'mm-hb-s06': (1491, 19, '9a3ae2a524502b026d12920de693af7b147fc505fc6207adbec3f015c391bbf2'),
    'mm-hb-s07': (753, 9, '7cbe3b601b249c29feb11b3c5f3f242e1f6dc483aa298aa2a9559acd56b087ba'),
    'mm-hb-s08': (3308, 43, '7971a02d97d400e3949a82f4c687715d42ac1080d92bb437801f5878945fc0d8'),
    'mm-hb-s09': (785, 10, '9296b8e37519d6f3d0f2884b8472c2024a80db522d5a67bc63e9f6b73a60f3d3'),
    'mm-hb-s10': (2428, 34, 'ca2cbde4b8c07e94bffe6a72315553941c7711591a5e17543006233a9dd56a3b'),
    'mm-hb-s11': (1492, 24, '78d1ec4e61e8038c3ffb005de63d8a01342e35fd5f310c287b89d32cbd1dd010'),
    'mm-sa-c01': (7889, 66, '2d99c7ef59014fd5ec3274d0e4579255483b98705d28523f2ae454cff212037f'),
    'mm-sa-c02': (11338, 183, '2e6b47f835137ea52f23e1512ca21b94c9171ceb488df550ae75683aa9451eab'),
    'mm-sa-c03': (15401, 205, '5850684c331320ce236c457ca8115662a515cf492dbe9047bd51a1da7449b484'),
    'mm-sa-c04': (4785, 43, '62ab84bf77ad0561b7f9985dca4cbabdeb1b2e68325a979a08a84f7d58942487'),
    'mm-sa-c05': (2998, 22, '3062a1e87856cd1d7b0583ebd50bee1811fd1390f01d5952e13d803856dc014f'),
    'mm-sa-c06': (4665, 54, 'ac2cbe0f152f8dc6c61dd8b0221866ddfc434ec86a25004e5c4aa72f3d0d0ec1'),
    'mm-sa-c07': (7526, 60, '1677bfcefdf5799da44f00231551ee556d6296eca0be6824e191073d86960b9d'),
    'mm-sa-c08': (13438, 120, 'c50c58d5a3049bf4863cc81453ab11316b25900661e425fbd1e597a82dacf871'),
    'mm-sa-c09a': (10227, 130, '1925afcada2dcddee0b4ff45ceed46816bf070ef6a2de1ffd961b64664d79cfd'),
    'mm-sa-c09b': (24668, 212, '60ce515ccaa5a3b0ef40905c59eb4b0ecf51bfd27e31b6d9a06b50f760d289ee'),
}
# Unit id: its full title, as pinned from the verified build (verifier round 2, E1: a title could gain words).
UNIT_TITLES = {
    'mm-met-preface': 'The Montessori Method, Preface to the American Edition (dedicated "To her memory", Alice Hallgarten (Baroness Franchetti))',
    'mm-met-c01': 'The Montessori Method, Ch. I, A Critical Consideration of the New Pedagogy in Its Relation to Modern Science',
    'mm-met-c02': 'The Montessori Method, Ch. II, History of Methods',
    'mm-met-c03': 'The Montessori Method, Ch. III, Inagural Address Delivered on the Occasion of the Opening of One of the "Children\'s Houses"',
    'mm-met-c04': 'The Montessori Method, Ch. IV, Pedagogical Methods Used in the "Children\'s Houses"',
    'mm-met-c05': 'The Montessori Method, Ch. V, Discipline',
    'mm-met-c06': 'The Montessori Method, Ch. VI, How the Lessons Should Be Given',
    'mm-met-c07': 'The Montessori Method, Ch. VII, Exercises of Practical Life',
    'mm-met-c08': "The Montessori Method, Ch. VIII, Refection: The Child's Diet",
    'mm-met-c09': 'The Montessori Method, Ch. IX, Muscular Education: Gymnastics',
    'mm-met-c10': 'The Montessori Method, Ch. X, Nature in Education: Agricultural Labour; Culture of Plants and Animals',
    'mm-met-c11': "The Montessori Method, Ch. XI, Manual Labour: The Potter's Art and Building",
    'mm-met-c12': 'The Montessori Method, Ch. XII, Education of the Senses',
    'mm-met-c13': 'The Montessori Method, Ch. XIII, Education of the Senses and Illustrations of the Didactic Material: General Sensibility; the Tactile, Thermic, Baric, and Stereognostic Senses',
    'mm-met-c14': 'The Montessori Method, Ch. XIV, General Notes on the Education of the Senses',
    'mm-met-c15': 'The Montessori Method, Ch. XV, Intellectual Education',
    'mm-met-c16': 'The Montessori Method, Ch. XVI, Methods for the Teaching of Reading and Writing',
    'mm-met-c17': 'The Montessori Method, Ch. XVII, Description of the Method and Didactic Material Used',
    'mm-met-c18': 'The Montessori Method, Ch. XVIII, Language in Childhood',
    'mm-met-c19': 'The Montessori Method, Ch. XIX, Teaching of Numeration; Introduction to Arithmetic',
    'mm-met-c20': 'The Montessori Method, Ch. XX, Sequence of Exercises',
    'mm-met-c21': 'The Montessori Method, Ch. XXI, General Review of Discipline',
    'mm-met-c22': 'The Montessori Method, Ch. XXII, Conclusions and Impressions',
    'mm-pa-preface': 'Pedagogical Anthropology, Preface (dedicated to her mother Renilde Stoppani and her father Alessandro Montessori)',
    'mm-pa-intro': 'Pedagogical Anthropology, Introduction, The Modern Tendencies of Anthropology and the Relation That They Bear to Pedagogy',
    'mm-pa-c01a': 'Pedagogical Anthropology, Ch. I, Certain Principles of General Biology',
    'mm-pa-c01b': 'Pedagogical Anthropology, Ch. I, Certain Principles of General Biology: Form and Types of Stature',
    'mm-pa-c01c': 'Pedagogical Anthropology, Ch. I, Certain Principles of General Biology: The Stature',
    'mm-pa-c01d': 'Pedagogical Anthropology, Ch. I, Certain Principles of General Biology: Weight',
    'mm-pa-c02a': 'Pedagogical Anthropology, Ch. II, Craniology',
    'mm-pa-c02b': 'Pedagogical Anthropology, Ch. II, Craniology: Face and Visage',
    'mm-pa-c03': 'Pedagogical Anthropology, Ch. III, The Thorax',
    'mm-pa-c04': 'Pedagogical Anthropology, Ch. IV, The Pelvis',
    'mm-pa-c05': 'Pedagogical Anthropology, Ch. V, The Limbs',
    'mm-pa-c06': 'Pedagogical Anthropology, Ch. VI, The Skin and the Pigments',
    'mm-pa-c07': 'Pedagogical Anthropology, Ch. VII, Technical Part',
    'mm-pa-c08': 'Pedagogical Anthropology, Ch. VIII, Statistical Methodology',
    'mm-pa-c09': 'Pedagogical Anthropology, Ch. IX, Biographical History of the Pupil and His Antecedents',
    'mm-pa-c10': 'Pedagogical Anthropology, Ch. X, The Application of Biometry to Anthropology for the Purpose of Determining the Medial Men',
    'mm-hb-note': 'Dr. Montessori\'s Own Handbook, Note by the Author (dedicated "To my dear friend Donna Maria Maraini, Marchioness Guerrieri-Gonzaga")',
    'mm-hb-preface': "Dr. Montessori's Own Handbook, Preface",
    'mm-hb-s01': "Dr. Montessori's Own Handbook, Introductory Remarks",
    'mm-hb-s02': 'Dr. Montessori\'s Own Handbook, A "Children\'s House"',
    'mm-hb-s03': "Dr. Montessori's Own Handbook, The Method",
    'mm-hb-s04': "Dr. Montessori's Own Handbook, Motor Education",
    'mm-hb-s05': "Dr. Montessori's Own Handbook, Sensory Education",
    'mm-hb-s06': "Dr. Montessori's Own Handbook, Language and Knowledge of the World",
    'mm-hb-s07': "Dr. Montessori's Own Handbook, Freedom",
    'mm-hb-s08': "Dr. Montessori's Own Handbook, Writing",
    'mm-hb-s09': "Dr. Montessori's Own Handbook, The Reading of Music",
    'mm-hb-s10': "Dr. Montessori's Own Handbook, Arithmetic",
    'mm-hb-s11': "Dr. Montessori's Own Handbook, Moral Factors",
    'mm-sa-c01': "Spontaneous Activity in Education, Ch. I, A Survey of the Child's Life",
    'mm-sa-c02': 'Spontaneous Activity in Education, Ch. II, A Survey of Modern Education',
    'mm-sa-c03': 'Spontaneous Activity in Education, Ch. III, My Contribution to Experimental Science',
    'mm-sa-c04': 'Spontaneous Activity in Education, Ch. IV, The Preparation of the Teacher',
    'mm-sa-c05': 'Spontaneous Activity in Education, Ch. V, Environment',
    'mm-sa-c06': 'Spontaneous Activity in Education, Ch. VI, Attention',
    'mm-sa-c07': 'Spontaneous Activity in Education, Ch. VII, Will',
    'mm-sa-c08': 'Spontaneous Activity in Education, Ch. VIII, Intelligence',
    'mm-sa-c09a': 'Spontaneous Activity in Education, Ch. IX, Imagination',
    'mm-sa-c09b': 'Spontaneous Activity in Education, Ch. IX, Imagination: The Moral Question',
}
# Unit id: the stretches of the raw file, by their first and last words, between the previous unit's last words and
# this unit's first, whose paragraphs have her prose's shape but are not hers: another's piece, stripped.
BETWEEN_UNITS = {'mm-met-c01': [('INTRODUCTION\n\n\nAn audience already', 'February 22, 1912.')]}
# Kept paragraphs of a heading's shape that are not headings: her signature and date lines (rule 6).
SIGNATURES = {'MARIA MONTESSORI.', 'ROME, 1912.'}
# A heading's shape, tested on every single-line paragraph: three or more capitals and no lower-case letter; or a bare
# numeral (Roman, or Arabic with a full stop). None may stand alone: each is a run-in line's, or a signature.
TITLE_SHAPE = re.compile(r"[^a-z]*[A-Z]{3}[^a-z]*|[IVXL]+\.?|\d+\.")
TITLE_SHAPE_WORDS = 25
# A run-in line's body opens with a letter, digit, underscore, bracket or quotation mark, never with "--" or a comma.
RUNIN_BODY_SHAPE = re.compile(r'''[A-Za-z0-9_(\['"‘“]''')

# The recipe's pinned list (acquire.py's SECTION_LINES), loaded as data: never the strip report.
_spec = importlib.util.spec_from_file_location('montessori_acquire_pinned', BASE / 'acquire.py')
PINNED = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PINNED)
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')
# This file's own reading of the raw file (O73): the producer's bold marks and the note markers removed, all white
# space removed; a paragraph of the raw file is "her prose" when it opens at the margin with a letter, a quotation
# mark, an underscore or a bold mark, holds a lower-case letter and at least six words.
RAW_BOLD = re.compile(r'=(?=[A-Z_"(])|(?<=[A-Za-z.:,;?!_)"])=(?!\s?\d)(?=[\s.,;:!?-]|$)')  # opening or closing a bold span
RAW_MARK = re.compile(r'\[(?:\d+|[A-Z])\]')
RAW_PROSE = re.compile(r'''[A-Za-z"'_=(]''')
RAW_FIGURE = re.compile(r'\[Illustrations?(?::[^\]]*)?\]')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compact(t):
    return ''.join(t.split())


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
    """The run-in lines of a unit, by this file's own reading: the first line of every paragraph that has more than
    one line (rendering flattens every printed paragraph to one line; only a run-in join adds a line break)."""
    return [p.split('\n', 1)[0] for p in text.split('\n\n') if '\n' in p]


def pinned_lines(uid, text):
    """Each pinned section line (acquire.py's SECTION_LINES), found in the unit's clean text by this file's own code:
    opening a paragraph's first line (alone, or with the next pinned line or a run-in title after it on that line),
    its body on the next line. Returns the run-in lines that hold them."""
    found = []
    first_lines = [m.group(1) for m in re.finditer(r'(?:^|(?<=\n\n))([^\n]+)\n(?=\S)', text)]
    for line in PINNED.SECTION_LINES.get(uid, []):
        hits = [f for f in first_lines if f == line] or [
            f for f in first_lines if f.startswith(line + ' ') or f' {line} ' in f or f.endswith(' ' + line)]
        require(len(hits) == 1, f'{uid}: section_lines: pinned line found {len(hits)} times in a run-in line: {line!r}')
        found.append(hits[0])
    return found


def protection_check(uid, text, record, protected, ends):
    """The protected set equals the run-in lines read by shape and the strip report's, entry for entry; every pinned
    section line is inside one; no chunk ends (at `ends`) on or inside a run-in line."""
    by_shape = Counter(runin_by_shape(text))
    require(Counter(record['run_in_titles']) == by_shape, f'{uid}: run_in_titles: the strip report differs from the '
            f'run-in lines read by shape: missing {sorted(by_shape - Counter(record["run_in_titles"]))[:3]}, extra '
            f'{sorted(Counter(record["run_in_titles"]) - by_shape)[:3]}')
    require(Counter(protected.lines) == by_shape, f'{uid}: run_in_titles: protected lines differ from the shape reading')
    for line in pinned_lines(uid, text):
        require(by_shape[line] == 1, f'{uid}: section_lines: a pinned line is not in a run-in line once: {line!r}')
    spans = [(m.start(), m.start() + len(m.group(1)), m.group(1))
             for m in re.finditer(r'(?:^|(?<=\n\n))([^\n]+)\n(?=\S)', text)]
    for e in ends:
        for a, b, entry in spans:
            require(not a < e <= b, f'{uid}: a chunk ends at offset {e}, on or inside {entry[:60]!r}')


def _heading_form(s):
    return ' '.join(s.replace('=', ' ').upper().replace('_', ' ').split())


def third_statement_check(uid, text, record):
    """The literals above, which the build never reads: per-unit counts, shapes over every paragraph, heading words."""
    n = PROTECTED_COUNTS.get(uid, 0)
    for where, k in (('shape', len(runin_by_shape(text))), ('strip report', len(record['run_in_titles']))):
        require(k == n, f'{uid}: run_in_titles: {k} in the {where}, not the {n} the third statement pins')
    for para in text.split('\n\n'):
        line = para.strip()
        bare = re.sub(r'_[^_]*_', '', line)  # italic words aside: "TYPES OF NON-VIOLENT CRIMINALS (_Parasites_)"
        if ('\n' not in para and len(line.split()) <= TITLE_SHAPE_WORDS and line not in SIGNATURES
                and (TITLE_SHAPE.fullmatch(line) or TITLE_SHAPE.fullmatch(bare))):
            raise ValueError(f'{uid}: run_in_titles: a title-shaped line standing alone, cut from any body: {line[:100]!r}')
        if '\n' in para:
            line, body = para.split('\n', 1)
            require(RUNIN_BODY_SHAPE.match(body), f'{uid}: run_in_titles: a run-in line out of shape: {para[:80]!r}')
    for phrase in HEADING_WORDS[uid]:
        pat = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        require(pat.search(_heading_form(' '.join(record['headings']))),
                f'{uid}: heading words: {phrase!r} not in its printed headings')
        if uid not in TITLE_WORDS:
            for where, s in (('title', record['title']), ('locator', record['locator'])):
                require(pat.search(_heading_form(s)), f'{uid}: heading words: {phrase!r} not in its {where}: {s!r}')
    require(record['title'] == UNIT_TITLES[uid] and record['locator'] == f'{record["work"]} ({UNITS[uid]}), '
            f'{UNIT_TITLES[uid].split(", ", 1)[1].split(" (dedicated")[0]}',
            f'{uid}: title or locator differs from the pinned title: {record["title"]!r}')
    for phrase in TITLE_WORDS.get(uid, ()):
        for where, s in (('title', record['title']), ('locator', record['locator'])):
            require(phrase in s, f'{uid}: title words: {phrase!r} not in its {where}: {s!r}')
    words_, paras_, digest_ = UNIT_TEXT[uid]
    require((len(text.split()), len(text.split('\n\n')), sha(text.encode('utf-8'))) == (words_, paras_, digest_),
            f'{uid}: kept text differs from the verified build: {len(text.split())} words, '
            f'{len(text.split(chr(10) * 2))} paragraphs, not {words_}, {paras_}')
    first, last = FIRST_LAST[uid]
    w = text.split()
    require((' '.join(w[:8]), ' '.join(w[-8:])) == (first, last), f'{uid}: first and last eight words '
            f'{(" ".join(w[:8]), " ".join(w[-8:]))} differ from the third statement')
    require((record['first_words'], record['last_words']) == (w[:8], w[-8:]), f'{uid}: first and last eight words '
            f'differ from the strip report')


def raw_recount(name, raw, units):
    """O73's independent statement of the kept text, from the raw file by this file's own regexes: each unit's first and
    last eight words (FIRST_LAST, compared white space removed) are found in the raw file in unit order: the first
    words after the previous unit's, the last words as their last occurrence before the next unit's first. Between one
    unit's last words and the next unit's first, every paragraph of the raw file with her prose's shape (outside a
    figure's brackets) must lie inside a stretch pinned in BETWEEN_UNITS, and each pinned stretch must hold one: any
    other is her text lost at a unit boundary. Returns the raw offsets found."""
    cleaned = RAW_FIGURE.sub(lambda m: ' ' * len(m.group()), RAW_BOLD.sub('', RAW_MARK.sub('', raw)))
    chars, where = [], []
    for i, c in enumerate(cleaned):
        if not c.isspace():
            chars.append(c)
            where.append(i)
    flat = ''.join(chars)
    firsts, cursor = [], 0
    for uid in units:
        a = flat.find(compact(FIRST_LAST[uid][0]), cursor)
        require(a >= 0, f'{name}: {uid}: its first eight words are not in the raw file after the previous unit')
        firsts.append(a)
        cursor = a + 1
    found, prev_end = [], None
    for k, uid in enumerate(units):
        a, last = firsts[k], compact(FIRST_LAST[uid][1])
        b = flat.rfind(last, a, firsts[k + 1] if k + 1 < len(units) else len(flat))
        require(b >= 0, f'{name}: {uid}: its last eight words are not in the raw file before the next unit')
        start, end = where[a], where[b + len(last) - 1] + 1
        if prev_end is not None:
            stretches = []
            for first, final in BETWEEN_UNITS.get(uid, []):
                x = cleaned.find(first, prev_end, start)
                y = cleaned.find(final, x, start)
                require(x >= 0 and y >= 0, f'{name}: {uid}: a pinned stretch between units is not there: {first!r}')
                stretches.append([x, y + len(final), 0])
            pos = prev_end
            for para in re.split(r'(\n[ \t]*\n)', cleaned[prev_end:start]):
                if (para[:1] and RAW_PROSE.match(para) and re.search(r'[a-z]', para) and len(para.split()) >= 6
                        and not para.startswith('FOOTNOTES:')):
                    inside = [s for s in stretches if s[0] <= pos and pos + len(para) <= s[1]]
                    require(inside, f'{name}: prose between units, before {uid}: {" ".join(para.split())[:80]!r}')
                    inside[0][2] += 1
                pos += len(para)
            require(all(s[2] for s in stretches), f'{name}: {uid}: a pinned stretch between units holds no prose (stale)')
        found.append((uid, start, end))
        prev_end = end
    return found


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'maria_montessori' and manifest['author'] == 'Maria Montessori',
            'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    require(maximum == MAX_WORDS, f'max_words {maximum} is not the token gate\'s {MAX_WORDS} (verifier round 2, E2)')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, _, _ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations, protected_total = {}, {}, [], 0
    runin_digests, recount = {}, {}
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
        lines_by_shape = [line for _, _, text in units for line in runin_by_shape(text)]
        runin_digests[name] = sha('\n'.join(lines_by_shape).encode('utf-8'))
        require(runin_digests[name] == RUNIN_SHA[name], f'{name}: run-in lines differ from the verified build '
                f'({len(lines_by_shape)} lines, SHA-256 {runin_digests[name]})')
        source = load_pinned(BASE / f'data/raw/pg{n}.txt', prov['sha256'], str(BASE / 'fetch.sh'))
        recount[name] = len(raw_recount(name, source, [u[0] for u in units]))
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and label.startswith(u['work'] + ', '), f'{uid}: unit label')
            require(u['date'] == dating['date'] == UNITS[uid] == LOCATOR_YEAR.search(u['locator'])[1]
                    and dating['date_precision'] == 'year' and dating['date_label'] == UNITS[uid]
                    and dating['basis'] == u['basis'],
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            require(locator.startswith(f'{work} ({UNITS[uid]}), '), f'{uid}: locator shape')
            protected = Protected(lines=frozenset(u['run_in_titles']))
            require(len(protected.lines) == len(u['run_in_titles']), f'{uid}: a protected text listed twice')
            protected_total += len(protected.lines)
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
                                   date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=translator, source=n, source_sha256=prov['sha256']))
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
                  per_unit=dict(Counter(c['book'] for c in chunks)), protected=dict(run_in_titles=protected_total),
                  title_check_passed=True, raw_recount_units=recount, nonparagraph_splits=cuts,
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
    print(f'Protected run-in lines: {protected_total}; raw recount units: {recount}; nonparagraph splits: '
          f'{report["split_counts"]}; paragraph ends on an abbreviation: {len(paragraph_end_abbreviations)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
