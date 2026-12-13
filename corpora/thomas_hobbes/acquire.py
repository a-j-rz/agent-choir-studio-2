"""Verify Hobbes's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/thomas_hobbes/acquire.py

Reads data/raw/pg{73906,73957,74236,77338}.txt (fetched by hand with fetch.sh), writes data/clean/<work>.txt,
one file per work in the Manifest's order, and data/strip_report.json.

Molesworth's English Works (1839-45), in Hobbes's own English:
pg74236 (vol. IV)  Human Nature; De Corpore Politico; Of Liberty and Necessity; the Answer to Bishop Bramhall
                   and the Historical Narration concerning Heresy; the Considerations upon his Reputation; the
                   Answer to Davenant's Preface before Gondibert; the Letter to Edward Howard.
pg73906 (vol. II)  Philosophical Rudiments concerning Government and Society (De Cive).
pg73957 (vol. III) Leviathan.
pg77338 (vol. VI)  A Dialogue of the Common Laws; Behemoth. The three Rhetoric pieces stripped (the brief, rule 15).

Every span is located by an audited literal context (`unique` within the envelope), or found by shape and pinned
by count; never by line number. Headings are stripped and carried in unit titles and locators. Every note, the
author's own included, every [Sidenote: ...], every chapter summary, every rule line and every table is stripped.

Two passes, written separately: the strip pass builds the ledger; the region pass finds every region of text that
is not Hobbes's from its own landmarks and shapes and never reads the ledger. The kit's leak guard (G1) and
site-exactness guard (G2) compare them.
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
                              numeric_guard, shingles, site_exact, unique)

BASE = Path('corpora/thomas_hobbes')
V2, V3, V4, V6 = 73906, 73957, 74236, 77338
ORDER = (V2, V3, V4, V6)  # Manifest provenance order (Gutenberg number)
SHA = {V2: 'ef20cea828066178bfe90c0ac5ce294f81f16435614d578c497aa3f728b7c4e0',
       V3: 'd4e5d5f4a5a7f0124b44587240fce5b56a776a5b2cbf5cc2a507fb14315e68f3',
       V4: 'e5e5fea5fb188d3fa8b7b496ed91fad2999604789366df1c540c094adbd16794',
       V6: 'b017b2cf605362b2e8f4681ec1b0e37eb682ab88e6a2a45250c530b231b6412f'}
BYTES = {V2: 639795, V3: 1282788, V4: 812566, V6: 882278}
SOURCE_NAME = {V2: 'vol2', V3: 'vol3', V4: 'vol4', V6: 'vol6'}

# ───────────────────────── Works, in the brief's order (the clean files, and the Manifest's) ─────────────────────────
# (key, source, work title, locator name)
WORKS = [
    ('human_nature', V4, 'Human Nature, or the Fundamental Elements of Policy', 'Human Nature'),
    ('de_corpore_politico', V4, 'De Corpore Politico, or the Elements of Law', 'De Corpore Politico'),
    ('de_cive', V2, 'Philosophical Rudiments concerning Government and Society', 'Philosophical Rudiments'),
    ('leviathan', V3, 'Leviathan', 'Leviathan'),
    ('liberty_and_necessity', V4, 'Of Liberty and Necessity', 'Of Liberty and Necessity'),
    ('answer_to_davenant', V4, "Answer to Sir William Davenant's Preface before Gondibert",
     "Answer to Davenant's Preface before Gondibert"),
    ('considerations', V4, 'Considerations upon the Reputation, Loyalty, Manners, and Religion of Thomas Hobbes',
     'Considerations upon the Reputation'),
    ('answer_to_bramhall', V4, 'An Answer to Bishop Bramhall\'s Book, called "The Catching of the Leviathan"',
     'Answer to Bishop Bramhall'),
    ('historical_narration', V4, 'An Historical Narration concerning Heresy, and the Punishment thereof',
     'Historical Narration concerning Heresy'),
    ('letter_to_howard', V4, 'Letter to the Right Honourable Edward Howard', 'Letter to Edward Howard'),
    ('dialogue', V6, 'A Dialogue between a Philosopher and a Student of the Common Laws of England',
     'Dialogue of the Common Laws'),
    ('behemoth', V6, 'Behemoth: the History of the Causes of the Civil Wars of England', 'Behemoth'),
]
WORK = {k: dict(source=n, title=t, short=s) for k, n, t, s in WORKS}

BASIS = {
    'hn-ded': 'The epistle dedicatory to the Earl of Newcastle, dated 9 May 1640 in the edition; first printed 1650 '
              'with Human Nature (Molesworth, vol. IV, 1840).',
    'hn': 'Written 1640 as the first part of The Elements of Law, circulated in manuscript; first printed 1650 as '
          'Human Nature (Molesworth, vol. IV, 1840).',
    'dcp': 'Written 1640 as the second part of The Elements of Law; first printed 1650 as De Corpore Politico '
           '(Molesworth, vol. IV, 1840).',
    'dc': 'First published in Latin, Paris, 1642 (De Cive); this text the English version, Philosophical Rudiments '
          'concerning Government and Society (1651), whose translator is disputed (Molesworth, vol. II, 1841).',
    'dc-preface': 'The Preface to the Reader, first printed in the enlarged Latin edition of 1647; this text the English '
                  'version of 1651, whose translator is disputed (Molesworth, vol. II, 1841).',
    'lev': 'First published London, 1651 (Molesworth, vol. III, 1839).',
    'ln': 'First published 1654, by another hand than his, with a preface not his (stripped); the edition dates the '
          'letter Rouen, 20 August 1652, and notes that the first edition printed 1646 (Molesworth, vol. IV, 1840).',
    'dav': 'Dated Paris, 10 January 1650 in the edition; first printed 1650 with Davenant\'s preface to Gondibert, '
           'which is not here (Molesworth, vol. IV, 1840).',
    'con': 'First published 1662 (Molesworth, vol. IV, 1840).',
    'bra': 'Written 1668; first printed 1682, after his death (Molesworth, vol. IV, 1840); dated as written (O58).',
    'her': 'Written 1668; first printed 1680, after his death (Molesworth, vol. IV, 1840); dated as written (O58).',
    'how': 'Dated by the letter itself, Chatsworth, 24 October 1668; printed in the edition from the autograph '
           '(Molesworth, vol. IV, 1840).',
    'dia': 'Unpublished in his life; first printed 1681 (Molesworth, vol. VI, 1840); dated as written (O58). PENDING: '
           'the brief dates it by "the blind check\'s date" and gives none; 1666 is taken provisionally.',
    'beh': 'Written 1668 and refused a licence; printed without authority 1679 and from his manuscript 1682 '
           '(Molesworth, vol. VI, 1840); dated as written (O58).',
}

# ───────────────────────── Units ─────────────────────────
# (unit id, work key, title after the work's name, date, basis key, the heading paragraphs that open it, each
# whitespace-flattened exactly as printed). Consecutive headings are separated only by whitespace and rule lines.
LEV_TITLES = [
    ('I', 1, 'Of Sense', 'OF SENSE.'),
    ('I', 2, 'Of Imagination', 'OF IMAGINATION.'),
    ('I', 3, 'Of the Consequence or Train of Imaginations', 'OF THE CONSEQUENCE OR TRAIN OF IMAGINATIONS.'),
    ('I', 4, 'Of Speech', 'OF SPEECH.'),
    ('I', 5, 'Of Reason and Science', 'OF REASON AND SCIENCE.'),
    ('I', 6, 'Of the Interior Beginnings of Voluntary Motions, commonly called the Passions',
     'OF THE INTERIOR BEGINNINGS OF VOLUNTARY MOTIONS; COMMONLY CALLED THE PASSIONS; AND THE SPEECHES BY WHICH '
     'THEY ARE EXPRESSED.'),
    ('I', 7, 'Of the Ends, or Resolutions of Discourse', 'OF THE ENDS, OR RESOLUTIONS OF DISCOURSE.'),
    ('I', 8, 'Of the Virtues commonly called Intellectual', 'OF THE VIRTUES COMMONLY CALLED INTELLECTUAL; AND THEIR '
                                                           'CONTRARY DEFECTS.'),
    ('I', 9, 'Of the Several Subjects of Knowledge', 'OF THE SEVERAL SUBJECTS OF KNOWLEDGE.'),
    ('I', 10, 'Of Power, Worth, Dignity, Honour, and Worthiness', 'OF POWER, WORTH, DIGNITY, HONOUR, AND WORTHINESS.'),
    ('I', 11, 'Of the Difference of Manners', 'OF THE DIFFERENCE OF MANNERS.'),
    ('I', 12, 'Of Religion', 'OF RELIGION.'),
    ('I', 13, 'Of the Natural Condition of Mankind', 'OF THE NATURAL CONDITION OF MANKIND AS CONCERNING THEIR '
                                                    'FELICITY, AND MISERY.'),
    ('I', 14, 'Of the First and Second Natural Laws, and of Contracts', 'OF THE FIRST AND SECOND NATURAL LAWS, AND OF '
                                                                       'CONTRACTS.'),
    ('I', 15, 'Of Other Laws of Nature', 'OF OTHER LAWS OF NATURE.'),
    ('I', 16, 'Of Persons, Authors, and Things Personated', 'OF PERSONS, AUTHORS, AND THINGS PERSONATED.'),
    ('II', 17, 'Of the Causes, Generation, and Definition of a Commonwealth', 'OF THE CAUSES, GENERATION, AND '
                                                                            'DEFINITION OF A COMMONWEALTH.'),
    ('II', 18, 'Of the Rights of Sovereigns by Institution', 'OF THE RIGHTS OF SOVEREIGNS BY INSTITUTION.'),
    ('II', 19, 'Of the Several Kinds of Commonwealth by Institution', 'OF THE SEVERAL KINDS OF COMMONWEALTH BY '
                                                                    'INSTITUTION, AND OF SUCCESSION TO THE SOVEREIGN '
                                                                    'POWER.'),
    ('II', 20, 'Of Dominion Paternal, and Despotical', 'OF DOMINION PATERNAL, AND DESPOTICAL.'),
    ('II', 21, 'Of the Liberty of Subjects', 'OF THE LIBERTY OF SUBJECTS.'),
    ('II', 22, 'Of Systems Subject, Political, and Private', 'OF SYSTEMS SUBJECT, POLITICAL, AND PRIVATE.'),
    ('II', 23, 'Of the Public Ministers of Sovereign Power', 'OF THE PUBLIC MINISTERS OF SOVEREIGN POWER.'),
    ('II', 24, 'Of the Nutrition, and Procreation of a Commonwealth', 'OF THE NUTRITION, AND PROCREATION OF A '
                                                                    'COMMONWEALTH.'),
    ('II', 25, 'Of Counsel', 'OF COUNSEL.'),
    ('II', 26, 'Of Civil Laws', 'OF CIVIL LAWS.'),
    ('II', 27, 'Of Crimes, Excuses, and Extenuations', 'OF CRIMES, EXCUSES, AND EXTENUATIONS.'),
    ('II', 28, 'Of Punishments and Rewards', 'OF PUNISHMENTS AND REWARDS.'),
    ('II', 29, 'Of those Things that Weaken, or Tend to the Dissolution of a Commonwealth',
     'OF THOSE THINGS THAT WEAKEN, OR TEND TO THE DISSOLUTION OF A COMMONWEALTH.'),
    ('II', 30, 'Of the Office of the Sovereign Representative', 'OF THE OFFICE OF THE SOVEREIGN REPRESENTATIVE.'),
    ('II', 31, 'Of the Kingdom of God by Nature', 'OF THE KINGDOM OF GOD BY NATURE.'),
    ('III', 32, 'Of the Principles of Christian Politics', 'OF THE PRINCIPLES OF CHRISTIAN POLITICS.'),
    ('III', 33, 'Of the Number, Antiquity, Scope, Authority and Interpreters of the Books of Holy Scripture',
     'OF THE NUMBER, ANTIQUITY, SCOPE, AUTHORITY AND INTERPRETERS OF THE BOOKS OF HOLY SCRIPTURE.'),
    ('III', 34, 'Of the Signification of Spirit, Angel, and Inspiration in the Books of Holy Scripture',
     'OF THE SIGNIFICATION OF SPIRIT, ANGEL, AND INSPIRATION IN THE BOOKS OF HOLY SCRIPTURE.'),
    ('III', 35, 'Of the Signification in Scripture of Kingdom of God, of Holy, Sacred, and Sacrament',
     'OF THE SIGNIFICATION IN SCRIPTURE OF KINGDOM OF GOD, OF HOLY, SACRED, AND SACRAMENT.'),
    ('III', 36, 'Of the Word of God, and of Prophets', 'OF THE WORD OF GOD, AND OF PROPHETS.'),
    ('III', 37, 'Of Miracles, and their Use', 'OF MIRACLES, AND THEIR USE.'),
    ('III', 38, 'Of the Signification in Scripture of Eternal Life, Hell, Salvation, the World to Come, and Redemption',
     'OF THE SIGNIFICATION IN SCRIPTURE OF ETERNAL LIFE, HELL, SALVATION, THE WORLD TO COME, AND REDEMPTION.'),
    ('III', 39, 'Of the Signification in Scripture of the Word Church',
     'OF THE SIGNIFICATION IN SCRIPTURE OF THE WORD CHURCH.'),
    ('III', 40, 'Of the Rights of the Kingdom of God, in Abraham, Moses, the High-Priests, and the Kings of Judah',
     'OF THE RIGHTS OF THE KINGDOM OF GOD, IN ABRAHAM, MOSES, THE HIGH-PRIESTS, AND THE KINGS OF JUDAH.'),
    ('III', 41, 'Of the Office of our Blessed Saviour', 'OF THE OFFICE OF OUR BLESSED SAVIOUR.'),
    ('III', 42, 'Of Power Ecclesiastical', 'OF POWER ECCLESIASTICAL.'),
    ('III', 43, 'Of what is Necessary for a Man’s Reception into the Kingdom of Heaven',
     'OF WHAT IS NECESSARY FOR A MAN’S RECEPTION INTO THE KINGDOM OF HEAVEN.'),
    ('IV', 44, 'Of Spiritual Darkness, from Misinterpretation of Scripture',
     'OF SPIRITUAL DARKNESS, FROM MISINTERPRETATION OF SCRIPTURE.'),
    ('IV', 45, 'Of Demonology, and other Relics of the Religion of the Gentiles',
     'OF DEMONOLOGY, AND OTHER RELICS OF THE RELIGION OF THE GENTILES.'),
    ('IV', 46, 'Of Darkness from Vain Philosophy, and Fabulous Traditions',
     'OF DARKNESS FROM VAIN PHILOSOPHY, AND FABULOUS TRADITIONS.'),
    ('IV', 47, 'Of the Benefit that Proceedeth from such Darkness, and to whom it Accrueth',
     'OF THE BENEFIT THAT PROCEEDETH FROM SUCH DARKNESS, AND TO WHOM IT ACCRUETH.'),
]
LEV_PARTS = {1: ['PART I.', 'OF MAN.'], 17: ['PART II.', 'OF COMMONWEALTH.'],
             32: ['PART III.', 'OF A CHRISTIAN COMMONWEALTH.'], 44: ['PART IV.', 'OF THE KINGDOM OF DARKNESS.']}
DC_TITLES = [  # (part, chapter, title, heading paragraphs below the CHAPTER line, or None if run into it)
    ('Liberty', 1, 'Of the State of Men without Civil Society', 'OF THE STATE OF MEN WITHOUT CIVIL SOCIETY.'),
    ('Liberty', 2, 'Of the Law of Nature concerning Contracts', 'OF THE LAW OF NATURE CONCERNING CONTRACTS.'),
    ('Liberty', 3, 'Of the Other Laws of Nature', 'OF THE OTHER LAWS OF NATURE.'),
    ('Liberty', 4, 'That the Law of Nature is a Divine Law', 'THAT THE LAW OF NATURE IS A DIVINE LAW.'),
    ('Dominion', 5, 'Of the Causes and First Beginning of Civil Government',
     'OF THE CAUSES AND FIRST BEGINNING OF CIVIL GOVERNMENT.'),
    ('Dominion', 6, 'Of the Right of him, whether Council or one Man only, who hath the Supreme Power in the City',
     'OF THE RIGHT OF HIM, WHETHER COUNCIL OR ONE MAN ONLY, WHO HATH THE SUPREME POWER IN THE CITY.'),
    ('Dominion', 7, 'Of the Three Kinds of Government, Democracy, Aristocracy, Monarchy', None),
    ('Dominion', 8, 'Of the Rights of Lords over their Servants', 'OF THE RIGHTS OF LORDS OVER THEIR SERVANTS.'),
    ('Dominion', 9, 'Of the Right of Parents over their Children, and of Hereditary Government',
     'OF THE RIGHT OF PARENTS OVER THEIR CHILDREN, AND OF HEREDITARY GOVERNMENT.'),
    ('Dominion', 10, 'Comparison between Three Kinds of Government according to their several Inconveniences',
     'COMPARISON BETWEEN THREE KINDS OF GOVERNMENT ACCORDING TO THEIR SEVERAL INCONVENIENCES.'),
    ('Dominion', 11, 'Places and Examples of Scripture of the Rights of Government',
     'PLACES AND EXAMPLES OF SCRIPTURE OF THE RIGHTS OF GOVERNMENT, AGREEABLE TO WHAT HATH BEEN SAID BEFORE.'),
    ('Dominion', 12, 'Of the Internal Causes tending to the Dissolution of any Government',
     'OF THE INTERNAL CAUSES TENDING TO THE DISSOLUTION OF ANY GOVERNMENT.'),
    ('Dominion', 13, 'Concerning the Duties of them who bear Rule', 'CONCERNING THE DUTIES OF THEM WHO BEAR RULE.'),
    ('Dominion', 14, 'Of Laws and Trespasses', 'OF LAWS AND TRESPASSES.'),
    ('Religion', 15, 'Of the Kingdom of God by Nature', 'OF THE KINGDOM OF GOD BY NATURE.'),
    ('Religion', 16, 'Of the Kingdom of God under the Old Covenant', 'OF THE KINGDOM OF GOD UNDER THE OLD COVENANT.'),
    ('Religion', 17, 'Of the Kingdom of God by the New Covenant', 'OF THE KINGDOM OF GOD BY THE NEW COVENANT.'),
    ('Religion', 18, 'Concerning those Things which are Necessary for our Entrance into the Kingdom of Heaven',
     'CONCERNING THOSE THINGS WHICH ARE NECESSARY FOR OUR ENTRANCE INTO THE KINGDOM OF HEAVEN.'),
]
DC_PARTS = {1: ['PHILOSOPHICAL ELEMENTS OF A TRUE CITIZEN.', 'LIBERTY.'], 5: ['DOMINION.'], 15: ['RELIGION']}
ROMAN = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI',
         'XVII', 'XVIII', 'XIX', 'XX', 'XXI', 'XXII', 'XXIII', 'XXIV', 'XXV', 'XXVI', 'XXVII', 'XXVIII', 'XXIX', 'XXX',
         'XXXI', 'XXXII', 'XXXIII', 'XXXIV', 'XXXV', 'XXXVI', 'XXXVII', 'XXXVIII', 'XXXIX', 'XL', 'XLI', 'XLII',
         'XLIII', 'XLIV', 'XLV', 'XLVI', 'XLVII']
# The Dialogue has no printed headings below its title. It is divided at the edition's sidenotes that open its
# topics (the brief's "by size"; the settlement, D10): each such sidenote is stripped as the unit's heading and its
# words carried in the unit's title. They are the only sidenotes in the Dialogue.
DIA_TOPICS = ['Of the law of reason.', 'Of sovereign power.', 'The King is the supreme judge.', 'Of Courts.',
              'Of crimes capital.', 'Of heresy.', 'Of premunire.', 'Of punishments.', 'Of pardoning.',
              'Of the laws of _meum_ and _tuum_.']


def _units():
    u = {V2: [], V3: [], V4: [], V6: []}
    # Vol. IV
    u[V4].append(('th-hn-dedication', 'human_nature', 'The Epistle Dedicatory, to William, Earl of Newcastle', '1650', 'hn-ded',
                  ['TO THE RIGHT HONOURABLE', 'WILLIAM, EARL OF NEWCASTLE,', 'GOVERNOR TO THE PRINCE HIS HIGHNESS,',
                   "ONE OF HIS MAJESTY'S MOST HONOURABLE PRIVY COUNCIL."]))
    for k in range(1, 14):
        heads = (['HUMAN NATURE:', 'OR THE', 'FUNDAMENTAL ELEMENTS', 'OF POLICY.'] if k == 1 else []) + \
            [f'CHAPTER {ROMAN[k]}.']
        u[V4].append((f'th-hn-c{k:02d}', 'human_nature', f'Ch. {ROMAN[k]}', '1650', 'hn', heads))
    u[V4].append(('th-hn-conclusion', 'human_nature', 'Conclusion', '1650', 'hn', ['CONCLUSION.']))
    for part, chapters in ((1, 6), (2, 10)):
        for k in range(1, chapters + 1):
            heads = [f'CHAPTER {ROMAN[k]}.']
            if k == 1:
                heads = (['DE CORPORE POLITICO.', 'PART THE FIRST.'] if part == 1 else ['THE SECOND PART.']) + heads
            if part == 1 and k == 5:
                heads.append('A Confirmation out of Holy Scripture of the principal points mentioned in the two last '
                             'Chapters concerning the Law of Nature.')
            title = f'Pt. {ROMAN[part]}, Ch. {ROMAN[k]}' + (', A Confirmation out of Holy Scripture'
                                                           if (part, k) == (1, 5) else '')
            u[V4].append((f'th-dcp-p{part}c{k:02d}', 'de_corpore_politico', title, '1650', 'dcp', heads))
    u[V4] += [
        ('th-ln-letter', 'liberty_and_necessity', 'To the Lord Marquis of Newcastle', '1654', 'ln',
         ['TO THE LORD MARQUIS OF NEWCASTLE.']),
        ('th-ln-reason', 'liberty_and_necessity', 'To the Arguments from Reason', '1654', 'ln',
         ['TO THE ARGUMENTS FROM REASON.']),
        ('th-ln-distinctions', 'liberty_and_necessity', 'Certain Distinctions Removed', '1654', 'ln',
         ['CERTAIN DISTINCTIONS, WHICH HIS LORDSHIP SUPPOSING MIGHT BE BROUGHT TO EVADE HIS ARGUMENTS, ARE BY HIM '
          'REMOVED.']),
        ('th-ln-opinion', 'liberty_and_necessity', 'My Opinion about Liberty and Necessity', '1654', 'ln',
         ['MY OPINION ABOUT LIBERTY AND NECESSITY.']),
        ('th-ln-reasons', 'liberty_and_necessity', 'My Reasons', '1654', 'ln', ['MY REASONS.']),
        ('th-bra-reader', 'answer_to_bramhall', 'To the Reader', '1668', 'bra', ['TO THE READER.']),
        ('th-bra-answer', 'answer_to_bramhall', 'The Answer', '1668', 'bra',
         ['AN ANSWER, ETC.', 'THAT THE HOBBIAN PRINCIPLES ARE DESTRUCTIVE TO CHRISTIANITY AND ALL RELIGION.']),
        ('th-her', 'historical_narration', None, '1668', 'her', ['CONCERNING HERESY, AND', 'THE PUNISHMENT THEREOF.']),
        ('th-con', 'considerations', None, '1662', 'con',
         ['CONSIDERATIONS', 'UPON THE REPUTATION, &c.', 'OF', 'THOMAS HOBBES.']),
        ('th-dav', 'answer_to_davenant', None, '1650', 'dav',
         ['THE ANSWER OF MR. HOBBES TO SIR WILLIAM DAVENANT’S PREFACE BEFORE GONDIBERT.', 'THE ANSWER',
          'TO THE PREFACE TO GONDIBERT.']),
        ('th-how', 'letter_to_howard', None, '1668', 'how',
         ['LETTER TO THE RIGHT HONOURABLE EDW. HOWARD.[B]', 'TO THE RIGHT HON. MR. EDWARD HOWARD.']),
    ]
    # Vol. II
    u[V2] += [
        ('th-dc-dedication', 'de_cive', 'The Epistle Dedicatory, to William, Earl of Devonshire', '1642', 'dc',
         ['TO THE RIGHT HONOURABLE', 'WILLIAM EARL OF DEVONSHIRE,', 'MY MOST HONOURED LORD.']),
        ('th-dc-preface', 'de_cive', 'The Author’s Preface to the Reader', '1647', 'dc-preface',
         ['THE AUTHOR’S PREFACE TO THE READER.'])]
    for part, k, title, below in DC_TITLES:
        line = f'CHAPTER {ROMAN[k]}' + ('' if k in (2, 7) else '.')
        heads = DC_PARTS.get(k, []) + ([line, below] if below else
                                       [line + ' OF THE THREE KINDS OF GOVERNMENT, DEMOCRACY, ARISTOCRACY, MONARCHY.'])
        u[V2].append((f'th-dc-c{k:02d}', 'de_cive', f'{part}, Ch. {ROMAN[k]}, {title}', '1642', 'dc', heads))
    # Vol. III
    u[V3] += [('th-lev-dedication', 'leviathan', 'The Epistle Dedicatory, to Francis Godolphin', '1651', 'lev',
               ['TO MY MOST HONOR’D FRIEND', 'MR. FRANCIS GODOLPHIN,', 'OF GODOLPHIN.']),
              ('th-lev-introduction', 'leviathan', 'The Introduction', '1651', 'lev', ['THE INTRODUCTION.'])]
    for part, k, title, below in LEV_TITLES:
        line = 'CHAP. XLVI.' if k == 46 else f'CHAPTER {ROMAN[k]}.'
        u[V3].append((f'th-lev-c{k:02d}', 'leviathan', f'Pt. {part}, Ch. {ROMAN[k]}, {title}', '1651', 'lev',
                      LEV_PARTS.get(k, []) + [line, below]))
    u[V3].append(('th-lev-review', 'leviathan', 'A Review, and Conclusion', '1651', 'lev',
                  ['A REVIEW, AND CONCLUSION.']))
    # Vol. VI
    for k, topic in enumerate(DIA_TOPICS, 1):
        heads = (['A DIALOGUE', 'OF', 'THE COMMON LAW.'] if k == 1 else []) + [f'[Sidenote: {topic}]']
        u[V6].append((f'th-dia-{k:02d}', 'dialogue', topic.rstrip('.').replace('_', ''), '1666', 'dia', heads))
    u[V6].append(('th-beh-1', 'behemoth', 'Part I', '1668', 'beh',
                  ['BEHEMOTH,', 'OR THE EPITOME OF', 'THE CIVIL WARS OF ENGLAND.']))
    for k in (2, 3, 4):
        u[V6].append((f'th-beh-{k}', 'behemoth', f'Part {ROMAN[k]}', '1668', 'beh', [f'PART {ROMAN[k]}.']))
    return u


U = _units()
TOTAL_UNITS = {V2: 20, V3: 50, V4: 42, V6: 14}

# ───────────────────────── Literal strips ─────────────────────────
# (category, start literal, end literal, next landmark). The strip pass takes the span from the start literal to the
# end of the end literal (the start unique in the envelope, the end unique from the start on). The region pass,
# separately, takes each region from the same start to its next landmark (None: the envelope's end), less the
# whitespace before it; the two must agree (G2).
TN_END = 'the handling of any textual issues encountered during its preparation.'
LITERALS = {
    V2: [('transcriber_note', 'Transcriber’s Note:', TN_END, 'THE\n                             ENGLISH WORKS'),
         ('title_page', 'THE\n                             ENGLISH WORKS', 'THOMAS HOBBES\n\n                             OF MALMESBURY.',
          'TO THE RIGHT HONOURABLE\n'),
         ('contents', 'THE INDEX.', 'entrance into the kingdom of heaven', 'PHILOSOPHICAL ELEMENTS\n'),
         ('back_matter', 'END OF VOL. II.', 'the rule over Christ[ai/ia]ns                  Transposed.', None)],
    V3: [('transcriber_note', 'Transcriber’s Note:', TN_END, 'LEVIATHAN,\n'),
         ('title_page', 'LEVIATHAN,\n', 'ECCLESIASTICAL AND CIVIL.', '[Illustration: _Non est'),
         ('illustration', '[Illustration: _Non est', 'Comparetur ei._]', 'THE\n                             ENGLISH WORKS'),
         ('title_page', 'THE\n                             ENGLISH WORKS', 'PRINTER, ST. MARTIN’S LANE.',
          'TO MY MOST HONOR’D FRIEND'),
         ('contents', 'THE CONTENTS OF THE CHAPTERS.', 'A Review and Conclusion                              701',
          'THE\n                             INTRODUCTION.'),
         ('back_matter', 'FINIS.', 'He therefore that [i]s slain                   Added.', None)],
    V4: [('transcriber_note', 'Transcriber’s Note:', TN_END, 'THE\n                             ENGLISH WORKS\n'),
         ('title_page', 'THE\n                             ENGLISH WORKS\n', 'PRINTER, ST. MARTIN\'S LANE.', 'CONTENTS OF VOL. IV.'),
         ('contents', 'CONTENTS OF VOL. IV.', 'Letter to the Right Honourable Edward Howard                       458',
          "HOBBES' TRIPOS"),
         ('title_page', "HOBBES' TRIPOS", 'AS ARE NOT COMMONLY KNOWN OR ASSERTED.\n\n                                   BY\n\n'
                                         '                             THOMAS HOBBES\n\n                             OF MALMESBURY.',
          'TO THE READER.\n\n\n                                -------\n\n\n    READER,\n\nIt was thought'),
         # "To the Reader", signed F. B. (the brief; rule 7).
         ('reader_preface', 'TO THE READER.\n\n\n                                -------\n\n\n    READER,\n\nIt was thought',
          'F. B.', 'TO THE RIGHT HONOURABLE\n'),
         # Ralph Bathurst's Latin verses (the brief; rule 7).
         ('verses_by_another', 'IN LIBELLUM PRÆSTANTISSIMI', 'COL. TRIN. OXON.', 'HUMAN NATURE:\n'),
         ('title_page', 'DE CORPORE POLITICO:\n\n                               OR THE', 'THE CHANGES AND REVOLUTIONS OF THEM.',
          'TO THE READER.\n\n\n                                -------\n\n\n    READER,\n\nYou may be pleased'),
         # The publisher's "To the Reader" before De Corpore Politico, of "Mr. Hobbes" in the third person (rule 7).
         ('reader_preface', 'TO THE READER.\n\n\n                                -------\n\n\n    READER,\n\nYou may be pleased',
          'eternal salvation.', 'DE CORPORE POLITICO.\n'),
         # A producer's stray "sp 2" after the last section of Pt. I, Ch. III, outside the text (rule 15).
         ('producer_stray', 'sp 2\n', 'sp 2',
          'CHAPTER IV.\n\n1. A law of nature, that every man'),
         ('title_page', 'OF\n                         LIBERTY AND NECESSITY:', 'ON THE SAME SUBJECT.',
          'TO THE\n                       SOBER AND DISCREET READER.'),
         # The 1654 publisher's preface "To the Sober and Discreet Reader", of "that man" in the third person (rule 7).
         ('reader_preface', 'TO THE\n                       SOBER AND DISCREET READER.', 'make the best use thou canst. Farewell.',
          'pm hrdbl'),
         # A producer's stray "pm hrdbl" between that preface and the letter, outside every unit's text (rule 15).
         ('producer_stray', 'pm hrdbl', 'pm hrdbl', 'TO THE\n                       LORD MARQUIS'),
         ('footnote', 'Footnote A:', 'In the first edition of 1654 this date is 1646.', 'AN\n                                 ANSWER\n'),
         ('title_page', 'AN\n                                 ANSWER\n', 'AND THE PUNISHMENT THEREOF.',
          'TO THE READER.\n\n\n                                -------\n\n\nAs in all things'),
         ('title_page', 'AN\n                          HISTORICAL NARRATION', 'THE PUNISHMENT THEREOF.',
          '“Nam veluti pueri'),
         # The title page's epigraph from Lucretius, and a Latin couplet of another hand in praise of "Hobbius".
         ('epigraph', '“Nam veluti pueri', 'LUCRETIUS, Lib. II. 54-57.', 'HÆRESE'),
         ('verses_by_another', 'HÆRESE', 'HOBBIUS INVICTO DISPULIT INGENIO.', 'CONCERNING HERESY,\n'),
         ('end_mark', 'FINIS.\n\n------', 'FINIS.', 'CONSIDERATIONS\n                                UPON THE\n'),
         ('title_page', 'CONSIDERATIONS\n                                UPON THE\n', '(JOHN WALLIS, D.D.)',
          'THE\n                    BOOKSELLER\'S ADVERTISEMENT.'),
         # William Crooke's advertisement, with the parts of Hobbes's letters he quotes (rule 7; settlement D24).
         ('bookseller_advertisement', 'THE\n                    BOOKSELLER\'S ADVERTISEMENT.', 'WILLIAM CROOKE.',
          'CONSIDERATIONS\n\n'),
         # An edition's reference line under a quoted verse (rule 9, rule 15; settlement D26).
         ('citation', 'GONDIBERT, Book ii. Canto 5, verse 44.', 'GONDIBERT, Book ii. Canto 5, verse 44.',
          'they grow up with them'),
         ('footnote', 'Footnote B:', 'This passage is omitted in the “_British Princes_.”', 'END OF VOL. IV.'),
         ('back_matter', 'END OF VOL. IV.', 'nor had he[ he] received                       Removed.', None)],
    V6: [('transcriber_note', 'Transcriber’s Note:', TN_END, 'THE\n\n                             ENGLISH WORKS'),
         ('title_page', 'THE\n\n                             ENGLISH WORKS', 'PRINTER, ST. MARTIN’S LANE.', 'CONTENTS.\n'),
         ('contents', 'CONTENTS.\n', 'The Art of Sophistry                                               529',
          'A\n\n                                DIALOGUE'),
         ('title_page', 'A\n\n                                DIALOGUE', 'THE COMMON LAWS OF ENGLAND.', 'A DIALOGUE\n'),
         ('title_page', 'BEHEMOTH:\n', 'Jusque datum sceleri loquimur.——”',
          'THE BOOKSELLER TO THE READER.'),
         # William Crooke's preface of 1682, with the edition's footnote on it (rule 7).
         ('bookseller_preface', 'THE BOOKSELLER TO THE READER.', 'and the _Physical Problems_.', 'BEHEMOTH,\n'),
         # The Whole Art of Rhetoric (with the 1681 preface to it and to the Dialogue, of "that great man Mr.
         # Hobbes"), The Art of Rhetoric plainly set forth, and The Art of Sophistry (the brief; rule 15).
         ('rhetoric', 'THE\n                         WHOLE ART OF RHETORIC.', 'comparing his arguments one by one with\n'
                                                                       'his adversary’s, repeating them in the same order they were spoken.',
          'THE\n\n                            ART OF RHETORIC\n'),
         ('rhetoric', 'THE\n\n                            ART OF RHETORIC\n', 'youth, and let thy heart cheer thee, &c._',
          'THE ART OF SOPHISTRY.'),
         ('rhetoric', 'THE ART OF SOPHISTRY.', 'darkness, length, and hardness, is laboured\nafter.', 'END OF VOL. VI.'),
         ('back_matter', 'END OF VOL. VI.', 'to _accuse_ and _ex[s/c]use_                   Replaced.', None)],
}

# ───────────────────────── Shapes ─────────────────────────
# Chapter summaries (the edition's lists of section contents under a chapter heading; rule 9, rule 15): the units
# whose first paragraph after the headings is one. A summary opens with section numbers and a full stop, and every
# line after its first is indented four spaces.
SUMMARY_UNITS = ({f'th-hn-c{k:02d}' for k in range(2, 10)} | {f'th-dcp-p1c{k:02d}' for k in (1, 2, 3, 4, 6)}
                 | {f'th-dcp-p2c{k:02d}' for k in range(1, 11)}
                 | {f'th-dc-c{k:02d}' for k in range(1, 19)})
SUMMARY_FIRST = re.compile(r'\d+(?:, \d+)*\.{1,2} ')
SUMMARY_LINE = re.compile(r' {4}\S')
# Tables (rule 5): (first characters, last characters) of each, as printed.
TABLES = {V3: [('{ Consequences from the accidents', '{                                    UNJUST.')],
          V6: [('For an adventure of 200_l._', '600_l._ 1,000 acres in Leinster.')]}
# The edition's own references to its volumes and pages, which Molesworth gives in place of Hobbes's (rules 1, 15;
# settlement D55): (unique context, the reference as stripped, its leading space or comma included).
EDITION_REFERENCES = {V4: [
    ('weakness, (De Cive, XV. 7: vol. II. p. 336):', ' (De Cive, XV. 7: vol. II. p. 336)'),
    ('_Leviathan_\n(vol. III. page 672).', '\n(vol. III. page 672)'),
    ('this, (_Leviathan_, vol. III. p. 493)', ' (_Leviathan_, vol. III. p. 493)'),
    ('my _Leviathan_, p. 656.', ', p. 656'),
    ('De Cive (vol. II).', ' (vol. II)'),
    ('the place (vol. iii. p. 426)', ' (vol. iii. p. 426)'),
    ('say\n(_Leviathan_, p. 625)', '\n(_Leviathan_, p. 625)'),
    ('cited (_Leviathan_, vol. iii. p. 68)', ' (_Leviathan_, vol. iii. p. 68)'),
    ('contrary (_Leviathan_, vol. iii. p. 656)', ' (_Leviathan_, vol. iii. p. 656)'),
    ('nature, (vol. iii. p.\n703)', ' (vol. iii. p.\n703)'),
    ('Leviathan (p. 438):', ' (p. 438)'),
    ('saith he (vol. I. p. 412),', ' (vol. I. p. 412)'),
    ('again (vol. I.\np. 414),', ' (vol. I.\np. 414)'),
    ('_Leviathan_ (vol.\niii. p. 160);', ' (vol.\niii. p. 160)'),
    ('_Leviathan_ (page 713),', ' (page 713)')]}
ACRE_ROW = re.compile(r'(?:For an adventure of )?\d+_l\._ 1,000 acres (?:in )?[A-Z][a-z]+\.(?: in)?')
# The edition's brackets round two passages of the Letter to Howard, which its footnotes C and D explain (rule 9):
# the bracket characters go, the words (from Hobbes's autograph, as the edition prints it) stay.
EDITION_BRACKETS = {V4: ['[The Battle of Mice and Frogs', '[I have told you my judgment']}
NOTE_MARKER = {V2: re.compile(r'\[(\d+)\]'), V4: re.compile(r'\[([A-D])\]'), V3: None, V6: None}
RULE_LINE = re.compile(r'-{3,}|={5,}')
MARK_SHAPES = {'note_marker': re.compile(r'\[(?:\d+|[A-D])\]'), 'rule': RULE_LINE,
               'sidenote': re.compile(r'\[Sidenote:[^\[\]]*\]'), 'illustration': re.compile(r'\[Illustration:[^\[\]]*\]'),
               'sidenote_marker': re.compile(r'\^†'), 'edition_bracket': re.compile(r'[\[\]]'),
               'footnote': re.compile(r'(?s)Footnote \w+:\n.*'),
               'edition_reference': re.compile(r'(?:\s\(|, )[^()]*(?:vol\.|p\.|page)\s[IVXivx\d][^()]*\)?')}

# ───────────────────────── Heading shapes (the region pass's own net) ─────────────────────────
# Each pattern fullmatches a stripped heading paragraph (whitespace flattened) and nothing else outside the literal
# strips: a heading the unit list misses, or one it lists that this net does not find, is a count error.
HEADING_NET = {
    V2: re.compile(r'TO THE RIGHT HONOURABLE|WILLIAM EARL OF DEVONSHIRE,|MY MOST HONOURED LORD\.|THE AUTHOR’S PREFACE '
                   r'TO THE READER\.|PHILOSOPHICAL ELEMENTS OF A TRUE CITIZEN\.|LIBERTY\.|DOMINION\.|RELIGION|'
                   r'CHAPTER [IVX]+\.?(?: OF THE THREE KINDS .*)?|(?:OF|THAT|COMPARISON|PLACES|CONCERNING) [A-Z ,’]+\.'),
    V3: re.compile(r'TO MY MOST HONOR’D FRIEND|MR\. FRANCIS GODOLPHIN,|OF GODOLPHIN\.|THE INTRODUCTION\.|PART [IV]+\.|'
                   r'OF (?:MAN|COMMONWEALTH|A CHRISTIAN COMMONWEALTH|THE KINGDOM OF DARKNESS)\.|CHAP(?:TER|\.) [IVXL]+\.|'
                   r'OF [A-Z ,;’-]+\.|A REVIEW, AND CONCLUSION\.'),
    V4: re.compile(r'TO THE RIGHT HONOURABLE|WILLIAM, EARL OF NEWCASTLE,|GOVERNOR TO THE PRINCE HIS HIGHNESS,|'
                   r"ONE OF HIS MAJESTY'S MOST HONOURABLE PRIVY COUNCIL\.|HUMAN NATURE:|OR THE|FUNDAMENTAL ELEMENTS|"
                   r'OF POLICY\.|CHAPTER [IVX]+\.|CONCLUSION\.|DE CORPORE POLITICO\.|PART THE FIRST\.|THE SECOND PART\.|'
                   r'A Confirmation out of Holy Scripture .*|TO THE LORD MARQUIS OF NEWCASTLE\.|TO THE ARGUMENTS FROM '
                   r'REASON\.|CERTAIN DISTINCTIONS, .*|MY OPINION ABOUT LIBERTY AND NECESSITY\.|MY REASONS\.|'
                   r'TO THE READER\.|AN ANSWER, ETC\.|THAT THE HOBBIAN PRINCIPLES .*|CONCERNING HERESY, AND|'
                   r'THE PUNISHMENT THEREOF\.|CONSIDERATIONS|UPON THE REPUTATION, &c\.|OF|THOMAS HOBBES\.|'
                   r'THE ANSWER OF MR\. HOBBES .*|THE ANSWER|TO THE PREFACE TO GONDIBERT\.|LETTER TO THE RIGHT '
                   r'HONOURABLE EDW\. HOWARD\.\[B\]|TO THE RIGHT HON\. MR\. EDWARD HOWARD\.'),
    V6: re.compile(r'A DIALOGUE|OF|THE COMMON LAW\.|\[Sidenote: (?:Of |The King ).*\]|BEHEMOTH,|OR THE EPITOME OF|'
                   r'THE CIVIL WARS OF ENGLAND\.|PART I[IV]*\.'),
}

# ───────────────────────── Kept structure ─────────────────────────
# Salutations (each the first paragraph of its letter, kept as printed, rule 6): protected so that no chunk ends on
# one. Unit id: the salutation, exactly as rendered.
SALUTATIONS = {'th-hn-dedication': 'MY MOST HONOURED LORD,', 'th-dc-dedication': 'MAY IT PLEASE YOUR LORDSHIP,',
               'th-lev-dedication': 'HONOR’D SIR,', 'th-ln-letter': 'RIGHT HONOURABLE,', 'th-dav': 'SIR,',
               'th-con': 'SIR,', 'th-how': 'SIR,'}
# Every other paragraph the net flags (indented as printed, set wholly in capitals, or of three words or fewer),
# reviewed by hand and kept as printed: signatures, date lines, quoted verses, the race of the passions.
KEPT_SHORT = {
    'th-hn-dedication': ['My most honoured Lord, Your most humble and most obliged Servant, THOMAS HOBBES.',
                         '_May 9, 1640._'],
    'th-hn-c09': ['To endeavour, is _appetite_. To be remiss, is _sensuality_. To consider them behind, is _glory_. To '
                  'consider them before, is _humility_. To lose ground with looking back, _vain glory_. To be holden, '
                  '_hatred_. To turn back, _repentance_. To be in breath, _hope_. To be weary, _despair_. To endeavour '
                  'to overtake the next, _emulation_. To supplant or overthrow, _envy_. To resolve to break through a '
                  'stop foreseen, _courage_. To break through a sudden stop, _anger_. To break through with ease, '
                  '_magnanimity_. To lose ground by little hindrances, _pusillanimity_. To fall on the sudden, is '
                  'disposition to _weep_. To see another fall, is disposition to _laugh_. To see one out-gone whom we '
                  'would not, is _pity_. To see one out-go whom we would not, is _indignation_. To hold fast by '
                  'another, is to _love_. To carry him on that so holdeth, is _charity_. To hurt one\u2019s-self for '
                  'haste, is _shame_. Continually to be out-gone, is _misery_. Continually to out-go the next before, '
                  'is _felicity_. And to forsake the course, is to _die_.'],
    'th-dc-dedication': ['Your Honour\u2019s most humble, and most devoted Servant, THOMAS HOBBES.'],
    'th-dc-c15': ['\u201cQui fingit sacros auro vel marmore vultus, Non facit ille deos; qui rogat, ille facit.\u201d'],
    'th-lev-dedication': ['SIR, Your most humble, and most obedient Servant, THOMAS HOBBES.'],
    'th-lev-c06': ['Sudden _courage_, ANGER.'],
    'th-lev-c38': ['Bis patet in pr\u00e6ceps tantum, tenditque sub umbras, Quantus ad \u00e6therium c\u0153li suspectus '
                   'Olympum:'],
    'th-ln-distinctions': ['\u201cVideo meliora, proboque, Deteriora sequor.\u201d'],
    'th-ln-reasons': ['My most noble and most obliging Lord, Your most humble servant, THOMAS HOBBES.'],
    'th-bra-reader': ['Farewell. T. HOBBES.'],
    'th-bra-answer': ['\u201c\u2014\u2014\u2014\u2014\u2014\u2014\u2014\u2014 Careat successibus opto, Quisquis ab eventu facta '
                      'notanda putat.\u201d'],
    'th-dav': ['\u201cWith terms to charm the weak and pose the wise,\u201d',
               'Sir, Your most humble and obedient servant, THOMAS HOBBES.'],
    'th-how': ['Sir, Your most humble and obedient servant, THOMAS HOBBES.', '_Chatsworth, October the 24th, 1668._'],
    'th-dia-05': ['_P._ Why so?'],
    'th-beh-1': ['_A._ Separated beings.'],
    'th-beh-2': ['_B._ What grievances?', '_A._ No.', '_A._ Nor I.'],
    'th-beh-4': ['_B._ To whom?', '_B._ That qualifies.'],
}
STRUCTURE_DRAFT = False  # True only while drafting KEPT_SHORT: dump the net instead of raising


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(t):
    return ''.join(c for c in t if not c.isspace())


def flat(t):
    return ' '.join(t.split())


def lf(s, p):
    return s.count('\n', 0, p) + 1


BLANK = re.compile(r'\n[ \t]*\n')


def paragraphs(s, lo, hi):
    """[(x, y)] of every paragraph in s[lo:hi]: from its first to its last non-space character."""
    out, pos = [], lo
    for m in list(BLANK.finditer(s, lo, hi)) + [None]:
        y = m.start() if m else hi
        t = s[pos:y]
        if t.strip():
            out.append((pos + len(t) - len(t.lstrip()), pos + len(t.rstrip())))
        pos = m.end() if m else hi
    return out


def literal_span(s, first, last, nxt, lo, hi):
    """(x, y): the unique `first` in s[lo:hi] to the end of the `last` that is unique between it and its landmark."""
    x = unique(s, first, lo, hi)
    stop = unique(s, nxt, x, hi) if nxt else hi
    y = unique(s, last, x, stop) + len(last)
    return x, y


# ═════════════════════════ The strip pass: builds the ledger ═════════════════════════

def strip_pass(n, s, start, end):
    ledger = Ledger(s)
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')

    def covered(x, y=None):
        y = x + 1 if y is None else y
        return next((r['category'] for a, b, r in ledger if a < y and x < b), None)

    # 1. Literal pieces.
    for category, first, last, nxt in LITERALS[n]:
        x, y = literal_span(s, first, last, nxt, start, end)
        ledger.add(x, y, category)
    # 2. Tables (rule 5), from their pinned first and last characters.
    for first, last in TABLES.get(n, []):
        x = unique(s, first, start, end)
        y = s.index(last, x) + len(last)
        ledger.add(x, y, 'table')
    # 3. Rule lines, line by line.
    pos = start
    for line in s[start:end].split('\n'):
        t = line.strip()
        x = pos + len(line) - len(line.lstrip())
        pos += len(line) + 1
        if t and RULE_LINE.fullmatch(t) and not covered(x, x + len(t)):
            ledger.add(x, x + len(t), 'rule')

    # 4. Units and their headings: whole paragraphs, in order, only whitespace and rule lines between.
    paras = paragraphs(s, start, end)
    units, cursor, k = [], start, 0
    for uid, work, title, date, basis, heads in U[n]:
        offsets = []
        for h in heads:
            while k < len(paras) and (paras[k][0] < cursor or covered(*paras[k]) or flat(s[paras[k][0]:paras[k][1]]) != h):
                k += 1
            require(k < len(paras), f'{uid}: heading not found: {h!r}')
            x, y = paras[k]
            require(not offsets or not complement(s, ledger, cursor, x)[0].strip(),
                    f'{uid}: text between its heading paragraphs: {h!r}')
            ledger.add(x, y, 'heading')
            offsets.append(x)
            cursor, k = y, k + 1
        w = WORK[work]
        units.append(dict(unit_id=uid, work_key=work, work=w['title'],
                          title=w['title'] if title is None else f"{w['title']}, {title}",
                          locator=f"{w['short']} ({date})" + ('' if title is None else f', {title}'), date=date,
                          basis=BASIS[basis], start=offsets[0], heading_end=cursor, headings=list(heads)))
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 5. Chapter summaries: the first paragraph after the headings of each listed unit, which must have the shape.
    for u in units:
        if u['unit_id'] not in SUMMARY_UNITS:
            continue
        x, y = next((a, b) for a, b in paras if a >= u['heading_end'] and not covered(a, b))
        lines = s[x:y].split('\n')
        require(SUMMARY_FIRST.match(lines[0]) and len(lines) > 1 and all(SUMMARY_LINE.match(ln) for ln in lines[1:]),
                f'{u["unit_id"]}: no chapter summary where the list says one is: {s[x:x + 60]!r}')
        ledger.add(x, y, 'summary')

    # 6. Footnotes by their own paragraphs (vol. II; vol. IV's are literal pieces above): "Footnote n:", then every
    # paragraph indented below it.
    bodies = []
    if n == V2:
        i = 0
        while i < len(paras):
            x, y = paras[i]
            m = re.match(r'Footnote (\d+):$', s[x:y])
            if m and not covered(x, y):
                j = i + 1
                while j < len(paras) and s[paras[j][0] - 1] == ' ' and s[s.rfind('\n', 0, paras[j][0]) + 1:paras[j][0]] == '  ':
                    j += 1
                require(j > i + 1, f'pg{n}: footnote {m[1]} has no body')
                ledger.add(x, paras[j - 1][1], 'footnote')
                bodies.append(m[1])
                i = j
            else:
                i += 1
    elif n == V4:
        bodies = re.findall(r'(?m)^Footnote ([A-D]):', '\n'.join(s[a:b] for a, b, r in ledger if r['category'] == 'footnote'))
    markers = []
    if NOTE_MARKER[n] is not None:
        for m in NOTE_MARKER[n].finditer(s, start, end):
            if not covered(m.start(), m.end()) and owner(m.start()):
                markers.append(m[1])
                ledger.add(m.start(), m.end(), 'note_marker')

    # 7. Sidenotes and the mis-tagged one, by their brackets.
    for tag, cat in (('[Sidenote:', 'sidenote'), ('[Illustration:', 'illustration')):
        p = s.find(tag, start, end)
        while p >= 0:
            q = balanced(s, p, '[', ']', end)
            if not covered(p, q):
                require('[' not in s[p + 1:q - 1], f'pg{n}: nested bracket in a {cat} at LF {lf(s, p)}')
                ledger.add(p, q, cat)
            p = s.find(tag, q, end)
    p = s.find('^†', start, end)
    while p >= 0:
        ledger.add(p, p + 2, 'sidenote_marker')
        p = s.find('^†', p + 2, end)
    # 8. The edition's references to its own volumes and pages.
    for context, ref in EDITION_REFERENCES.get(n, []):
        p = unique(s, context, start, end) + context.index(ref)
        ledger.add(p, p + len(ref), 'edition_reference')
    # 9. The edition's brackets in the Letter to Howard.
    for first in EDITION_BRACKETS.get(n, []):
        p = unique(s, first, start, end)
        q = balanced(s, p, '[', ']', end)
        ledger.add(p, p + 1, 'edition_bracket')
        ledger.add(q - 1, q, 'edition_bracket')
    ledger.check_overlap()
    return ledger, units, bodies, markers


# ═════════════════════════ The region pass: never reads the ledger ═════════════════════════

def find_regions(n, s, start, end):
    """Every region of s that is not Hobbes's text, each from its own landmark or shape: [(x, y, kind)]."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, _, nxt in LITERALS[n]:
        if kind == 'citation':
            continue  # found below by its own shape, never from the landmark the strip pass also reads
        x = unique(s, first, start, end)
        y = unique(s, nxt, x, end) if nxt else end
        piece = s[x:y].rstrip()
        while re.search(r'\n[ \t]*(?:-{3,}|={5,})$', piece):  # a rule line before the landmark is a rule region
            piece = piece[:piece.rstrip().rfind('\n')].rstrip()
        regions.append((x, x + len(piece), kind))

    def inside(x, y):
        return any(a <= x and y <= b for a, b, _ in regions)

    # The edition's reference line under a quoted verse: one line, "GONDIBERT, Book <roman>. Canto <n>, verse <n>.",
    # directly below a line of quoted verse; the region ends at that line's end.
    for m in re.finditer(r'(?m)^[ \t]*\u201c.*\n[ \t]*(GONDIBERT, Book [ivxlc]+\. Canto \d+, verse \d+\.)[ \t]*$', s[start:end]):
        regions.append((start + m.start(1), start + m.end(1), 'citation'))

    paras = [(x, y) for x, y in paragraphs(s, start, end)]
    # Tables, by shape: vol. III's chart is the run of paragraphs that hold its braces; vol. VI's the rows of acres.
    if n == V3:
        run = [(x, y) for x, y in paras if '{' in s[x:y] or '}' in s[x:y]]
        require(run and all(paras.index(b) == paras.index(a) + 1 for a, b in zip(run, run[1:])), 'pg73957: the chart')
        regions.append((run[0][0], run[-1][1], 'table'))
    if n == V6:
        run = [(x, y) for x, y in paras if ACRE_ROW.fullmatch(flat(s[x:y]))]
        require(len(run) == 4 and all(paras.index(b) == paras.index(a) + 1 for a, b in zip(run, run[1:])), 'pg77338: acres')
        regions.append((run[0][0], run[-1][1], 'table'))
    # Rule lines.
    for m in re.finditer(r'(?m)^[ \t]*(-{3,}|={5,})[ \t]*$', s[start:end]):
        x, y = start + m.start(1), start + m.end(1)
        if not inside(x, y):
            regions.append((x, y, 'rule'))
    # Headings: whole paragraphs outside the literal pieces that the net fullmatches.
    for x, y in paras:
        if HEADING_NET[n].fullmatch(flat(s[x:y])) and not inside(x, y):
            regions.append((x, y, 'heading'))
    # Chapter summaries: a paragraph opening with section numbers and a stop, every later line indented four.
    for x, y in paras:
        lines = s[x:y].split('\n')
        if (re.match(r'\d+(?:, \d+)*\.\.? ', lines[0]) and len(lines) > 1 and all(re.match(r' {4}\S', ln) for ln in lines[1:])
                and not inside(x, y)):
            regions.append((x, y, 'summary'))
    # Footnotes (vol. II): "Footnote n:" and the lines indented below it, to the last before a line at the margin.
    if n == V2:
        for m in re.finditer(r'(?m)^Footnote \d+:\n(?:(?:[ \t]*|  \S.*)\n)*', s[start:end]):
            x = start + m.start()
            regions.append((x, x + len(m[0].rstrip()), 'footnote'))
    # Note markers, sidenotes, the mis-tagged sidenote, the dagger, the edition's brackets: by shape.
    if NOTE_MARKER[n] is not None:
        for m in re.finditer(r'\[(?:\d+|[A-D])\]', s[start:end]):
            x, y = start + m.start(), start + m.end()
            if not inside(x, y):
                regions.append((x, y, 'note_marker'))
    for rx, kind in ((r'\[Sidenote:[^\[\]]*\]', 'sidenote'), (r'\[Illustration:[^\[\]]*\]', 'illustration'),
                     (r'\^†', 'sidenote_marker')):
        for m in re.finditer(rx, s[start:end]):
            x, y = start + m.start(), start + m.end()
            if not inside(x, y):
                regions.append((x, y, kind))
    # The edition's references (vol. IV): a parenthesis holding a volume of Molesworth's edition, or a page of
    # Leviathan past the 396 pages of 1651, whether in a parenthesis or after "Leviathan_,".
    if n == V4:
        for m in re.finditer(r'\s\([^()]*\bvol\.\s[IVXivx]+\b[^()]*\)|(?<=Leviathan)\s\((?:p\.|page) (\d+)\)|'
                             r'(?<=Leviathan_)\s\((?:p\.|page) (\d+)\)|\s\(_Leviathan_, p\. (\d+)\)|(?<=_Leviathan_), p\. (\d+)',
                             s[start:end]):
            page = next((int(g) for g in m.groups() if g), None)
            x, y = start + m.start(), start + m.end()
            if (page is None or page > 396) and not inside(x, y):
                regions.append((x, y, 'edition_reference'))
    for m in re.finditer(r'\[[^\[\]]+\](?=\[[CD]\])', s[start:end]):
        x, y = start + m.start(), start + m.end()
        regions += [(x, x + 1, 'edition_bracket'), (y - 1, y, 'edition_bracket')]
    return sorted(regions)


# ═════════════════════════ Rendering one unit ═════════════════════════

def net(raw):
    """The short-paragraph net: a paragraph indented as printed, set wholly in capitals, or of three words or fewer
    must be classified (salutation or reviewed kept paragraph) before the recipe will build."""
    t = flat(raw)
    return (raw[:2] == '  ' or len(t.split()) <= 3 or
            (re.search(r'[A-Za-z]', t) is not None and t.upper() == t))


DRAFT = []


def render_unit(uid, retained):
    """(text, record): the unit's paragraphs flattened, each paragraph one line, blank-line separated."""
    raws = [p for p in BLANK.split(retained) if p.strip()]
    blocks = [flat(p) for p in raws]
    salutation = SALUTATIONS.get(uid)
    if salutation is not None:
        require(blocks and blocks[0] == salutation, f'{uid}: the salutation does not open the unit')
    found, kept = Counter(), KEPT_SHORT.get(uid, [])
    for i, (raw, t) in enumerate(zip(raws, blocks)):
        raw = raw.lstrip('\n')
        if i == 0 and t == salutation:
            continue
        if net(raw):
            if t in kept:
                found[t] += 1
            elif STRUCTURE_DRAFT:
                DRAFT.append((uid, t))
            else:
                raise ValueError(f'{uid}: a short, indented or capitals paragraph no list classifies: {t[:80]!r}')
    if not STRUCTURE_DRAFT:
        require(found == Counter(kept), f'{uid}: kept short paragraphs differ: missing {sorted(Counter(kept) - found)[:3]}, '
                                        f'extra {sorted(found - Counter(kept))[:3]}')
    text = '\n\n'.join(blocks)
    require(compact(text) == compact(retained), f'{uid}: rendering changed text')
    shorts = []
    if salutation is not None:
        require(len(blocks) > 1, f'{uid}: a salutation ends the unit')
        nxt = blocks[1]
        for m in [None] + list(re.finditer(r'\S+', nxt)):
            entry = salutation if m is None else salutation + '\n\n' + nxt[:m.end()]
            if len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1:
                break
        require(len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1, f'{uid}: salutation not unique')
        shorts.append(entry)
    record = dict(salutations=[salutation] if salutation else [], kept_short=list(kept), protected_shorts=shorts)
    return text, record


# ═════════════════════════ One source ═════════════════════════

# Expected counts, pinned: every ledger category, and every region kind G1 sees.
EXPECTED_LEDGER = {
    V2: {'envelope': 2, 'rule': 24, 'transcriber_note': 1, 'title_page': 1, 'heading': 43, 'contents': 1, 'summary': 18, 'sidenote': 331, 'note_marker': 21, 'footnote': 21, 'back_matter': 1},
    V3: {'envelope': 2, 'rule': 50, 'transcriber_note': 1, 'title_page': 2, 'illustration': 2, 'heading': 107, 'contents': 1, 'sidenote': 809, 'table': 1, 'back_matter': 1},
    V4: {'envelope': 2, 'rule': 52, 'transcriber_note': 1, 'title_page': 7, 'contents': 1, 'reader_preface': 3, 'heading': 61, 'verses_by_another': 2, 'sidenote': 284, 'summary': 23, 'producer_stray': 2, 'note_marker': 3, 'footnote': 2, 'epigraph': 1, 'end_mark': 1, 'bookseller_advertisement': 1, 'citation': 1, 'edition_reference': 15, 'edition_bracket': 4, 'back_matter': 1},
    V6: {'envelope': 2, 'rule': 9, 'transcriber_note': 1, 'title_page': 3, 'contents': 1, 'heading': 19, 'bookseller_preface': 1, 'sidenote_marker': 1, 'sidenote': 1, 'table': 1, 'rhetoric': 3, 'back_matter': 1},
}
EXPECTED_REGIONS = {
    V2: {'envelope': 2, 'rule': 24, 'transcriber_note': 1, 'title_page': 1, 'heading': 43, 'contents': 1, 'summary': 18, 'sidenote': 331, 'note_marker': 21, 'footnote': 21, 'back_matter': 1},
    V3: {'envelope': 2, 'rule': 50, 'transcriber_note': 1, 'title_page': 2, 'illustration': 2, 'heading': 107, 'contents': 1, 'sidenote': 809, 'table': 1, 'back_matter': 1},
    V4: {'envelope': 2, 'rule': 52, 'transcriber_note': 1, 'title_page': 7, 'contents': 1, 'reader_preface': 3, 'heading': 61, 'verses_by_another': 2, 'sidenote': 284, 'summary': 23, 'producer_stray': 2, 'note_marker': 3, 'footnote': 2, 'epigraph': 1, 'end_mark': 1, 'bookseller_advertisement': 1, 'citation': 1, 'edition_reference': 15, 'edition_bracket': 4, 'back_matter': 1},
    V6: {'envelope': 2, 'rule': 9, 'transcriber_note': 1, 'title_page': 3, 'contents': 1, 'heading': 19, 'bookseller_preface': 1, 'sidenote_marker': 1, 'sidenote': 1, 'table': 1, 'rhetoric': 3, 'back_matter': 1},
}
EXPECTED_SITES = {
    V2: {'rule': 24, 'transcriber_note': 1, 'title_page': 1, 'heading': 43, 'contents': 1, 'summary': 18, 'sidenote': 331, 'note_marker': 21, 'footnote': 21, 'back_matter': 1},
    V3: {'rule': 50, 'transcriber_note': 1, 'title_page': 2, 'illustration': 2, 'heading': 107, 'contents': 1, 'sidenote': 809, 'table': 1, 'back_matter': 1},
    V4: {'rule': 52, 'transcriber_note': 1, 'title_page': 7, 'contents': 1, 'reader_preface': 3, 'heading': 61, 'verses_by_another': 2, 'sidenote': 284, 'summary': 23, 'producer_stray': 2, 'note_marker': 3, 'footnote': 2, 'epigraph': 1, 'end_mark': 1, 'bookseller_advertisement': 1, 'citation': 1, 'edition_reference': 15, 'edition_bracket': 4, 'back_matter': 1},
    V6: {'rule': 9, 'transcriber_note': 1, 'title_page': 3, 'contents': 1, 'heading': 19, 'bookseller_preface': 1, 'sidenote_marker': 1, 'sidenote': 1, 'table': 1, 'rhetoric': 3, 'back_matter': 1},
}
KEPT_BRACKETS = {'human_nature': 1}   # work key: square-bracketed passages kept as printed (Rule 4)
# Leaks the kit's guard reports that are Hobbes's own words: an 8-word run of his text that crosses a sidenote
# strip site and coincides with the stripped chapter summary (settlement D40). (kind, LF line, shingle)
LEAK_ACROSS_MARKS = {V2: [('summary', 6455, 'dominion but by the right of war 23')]}
MARK_KINDS = ('sidenote', 'note_marker', 'rule', 'illustration', 'sidenote_marker', 'edition_bracket')
NOTE_LIKE = re.compile(r'\[(?:Sidenote|Illustration|Footnote|\d+\]|[A-D]\])|Molesworth|Transcriber')
# Paragraphs of Hobbes's that the numeric guard flags, kept on purpose: (unit id, flattened paragraph, reason).
NUMERIC_KEPT = [('th-hn-dedication', '_May 9, 1640._', 'the dedication\'s date line, kept (rule 6)')]
# Lone brackets kept as printed (Rule 10), each the bracket character in its exact context: unit id: [literal].
STRAY_BRACKETS = {'th-dc-c17': ['poiein]']}
PENDING_LITERALS = [  # (source, exact literal, what it is): producer defects kept as printed (Rule 10)
    (V2, '\u1f00\u03c0\u03bf\u03c3\u03c5\u03ac\u03b3\u03c9\u03b3\u03bf\u03bd poiein]', 'a lone closing bracket after the '
     'transliterated "poiein", its opening bracket absent, kept as printed'),
    (V6, 'his <cite\nlang="la">Natura Brevium_', 'HTML markup "<cite lang="la">" left by the producer for an opening '
                                                   'italic mark, kept as printed'),
    (V6, 'end of his <cite lang="la">Natura Brevium_', 'HTML markup "<cite lang="la">" left by the producer for an '
                                                      'opening italic mark, kept as printed'),
]
CONTAMINATION_TERMS = {
    'envelope': ['Project Gutenberg', '*** START', '*** END'],
    'transcriber_note': ['Transcriber', 'transcriber', 'typographical effects'],
    'title_page': ['MOLESWORTH', 'Molesworth', 'JOHN BOHN', 'MALMESBURY', 'TRIPOS', 'COVENT GARDEN'],
    'contents': ['CONTENTS', 'THE INDEX', 'PAGE'],
    'illustration': ['[Illustration', 'Non est potestas'],
    'reader_preface': ['F. B.', 'It was thought good to let you know', 'You may be pleased to take notice',
                       'St. Chrysostom tremble'],
    'verses_by_another': ['BATHURST', 'LIBELLUM', 'HOBBIUS', 'INVICTO'],
    'producer_stray': ['hrdbl'],
    'footnote': ['Footnote', 'first edition of 1654', 'Arley Hall', 'British Princes', 'Born fit.]'],
    'epigraph': ['Nam veluti pueri', 'LUCRETIUS'],
    'end_mark': ['FINIS'],
    'bookseller_advertisement': ['CROOKE', 'BOOKSELLER', 'spurious brats'],
    'bookseller_preface': ['CROOKE', 'BOOKSELLER', 'Physical Problems'],
    'citation': ['Canto 5'],
    'rhetoric': ['RHETORIC', 'SOPHISTRY', 'Juvenal', 'JUVENAL', 'enthymeme'],
    'back_matter': ['END OF VOL', 'BOOKS PUBLISHED', 'RICHARDS, PRINTER'],
    'table': ['{', '}', 'PHILOSOPHIA', '1,000 acres'],
    'summary': [], 'heading': [], 'rule': ['-----', '====='],
    'sidenote': ['[Sidenote', 'Sidenote:'], 'sidenote_marker': ['^', '†'], 'note_marker': [],
    'edition_bracket': [], 'edition_reference': ['vol. iii', 'vol. III', 'vol. II', 'vol. I.', 'page 713'],
}


def strip_source(n, s):
    start, end = envelope(s)
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger, units, bodies, markers = strip_pass(n, s, start, end)

    def covered(x, y=None):
        y = x + 1 if y is None else y
        return next((r['category'] for a, b, r in ledger if a < y and x < b), None)

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # Notes: every marker has its body and every body its marker, in order; vol. IV's B is called from a heading.
    if n == V2:
        require(markers == bodies == [str(k) for k in range(1, 22)], f'pg{n}: markers and bodies differ')
        pairing = dict(paired=len(markers))
    elif n == V4:
        require(bodies == ['A', 'B', 'C', 'D'] and markers == ['A', 'C', 'D'], f'pg{n}: markers {markers} bodies {bodies}')
        pairing = dict(paired=3, called_from_heading=['B'])
    else:
        require(not markers, f'pg{n}: unexpected markers')
        pairing = {}

    # Each unit's kept text: the kit's complement (join rule and its guard), then rendering.
    head, _, _ = complement(s, ledger, start, units[0]['start'])
    require(not head.strip(), f'pg{n}: kept text before the first unit: {head.strip()[:60]!r}')
    texts, unit_report, joins, paras = {}, [], [], []
    for u in units:
        retained, seams, unit_joins = complement(s, ledger, u['start'], u['end'])
        join_guard(retained, seams, s)
        joins += [dict(unit_id=u['unit_id'], **j) for j in unit_joins]
        text, rec = render_unit(u['unit_id'], retained)
        require(text, f'{u["unit_id"]}: empty')
        for h in u['headings']:
            require(not text.startswith(h), f'{u["unit_id"]}: heading survives')
        texts[u['unit_id']] = text
        paras += [(u['unit_id'], None, p) for p in text.split('\n\n')]
        unit_report.append(dict(unit_id=u['unit_id'], work_key=u['work_key'], work=u['work'], title=u['title'],
                                locator=u['locator'], date=u['date'], basis=u['basis'],
                                lf_line_range=[lf(s, u['start']), lf(s, u['end'] - 1)], headings=u['headings'],
                                word_count=len(text.split()), **rec))
    if STRUCTURE_DRAFT:
        return texts, dict(units=unit_report)
    body = '\n\n'.join(texts.values())

    # The kit's guards.
    numeric = numeric_guard(paras, kept=NUMERIC_KEPT)
    regions = find_regions(n, s, start, end)
    region_counts = dict(Counter(k for _, _, k in regions))
    require(region_counts == EXPECTED_REGIONS[n], f'pg{n}: regions {region_counts}')
    leak = leak_guard(s, [(u['start'], u['end']) for u in units], regions, list(texts.values()), raise_on_leak=False)
    require(sorted(leak['leaks']) == sorted(LEAK_ACROSS_MARKS.get(n, [])),
            f'pg{n}: leaks differ from the pinned list: {sorted(set(leak["leaks"]) ^ set(LEAK_ACROSS_MARKS.get(n, [])))[:3]}')
    if leak['leaks']:
        # Each pinned leak must be Hobbes's own words running across an inline mark: found in his raw text once the
        # marks alone are cut out and the pieces either side joined (every other region still splits the text).
        marks = sorted((x, y) for x, y, k in regions if k in MARK_KINDS)
        others = sorted((x, y) for x, y, k in regions if k not in MARK_KINDS)
        joined = set()
        for ua, ub in [(u['start'], u['end']) for u in units]:
            cursor, pieces = ua, []
            for x, y in others:
                if y <= cursor or x >= ub:
                    continue
                pieces.append((cursor, max(cursor, x)))
                cursor = max(cursor, y)
            pieces.append((cursor, max(cursor, ub)))
            for pa, pb in pieces:
                text, c = '', pa
                for x, y in marks:
                    if pa <= x and y <= pb and x >= c:
                        text += s[c:x] + ' '
                        c = y
                joined |= shingles(text + s[c:pb])
        for kind, line, shingle in leak['leaks']:
            require(shingle in joined, f'pg{n}: a pinned leak is not his own text across a mark: {shingle!r}')
    sites = site_exact(s, ledger, regions, body, shapes=MARK_SHAPES)
    require(sites == EXPECTED_SITES[n], f'pg{n}: strip sites {sites}')
    whole, _, _ = complement(s, ledger, 0, len(s))
    require(compact(body) == compact(whole), 'Whole-source complement mismatch')

    # Ledger counts and conservation.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER[n], f'pg{n} ledger counts {dict(counts)}')
    chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside, kept_chars = nc(s[start:end]), nc(body)
    stripped = sum(v for k, v in chars.items() if k != 'envelope')
    require(inside - kept_chars - stripped == 0, 'Conservation inside the envelope')
    require(nc(s) - kept_chars - sum(chars.values()) == 0, 'Whole-source conservation')

    # Contamination: per-category terms, every stripped heading as a paragraph, the sidenote and note shapes.
    terms = {k: v for k, v in CONTAMINATION_TERMS.items() if v}  # every category's terms, held or not
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = {flat(s[a:b]) for a, b, r in ledger if r['category'] == 'heading'}
    blocks = set(body.split('\n\n'))
    heading_hits = sorted(t for t in heading_terms if t in blocks)
    stray = [m.group() for m in re.finditer(r'\[(?:\d+|[A-D])\]|\[Sidenote|\[Illustration|^Footnote|\^|\u2020|[{}]|'
                                          r'-{3,}|={5,}|\bvol\. [IVXivx]+\b', body, re.M)]
    require(not bad and not heading_hits and not stray, f'pg{n} contamination {bad} {heading_hits} {stray[:5]}')

    # Brackets kept as printed (Rule 4): counted per work, none reading as a note, every one balanced.
    kept_brackets = {}
    for u in units:
        t = texts[u['unit_id']]
        for literal in STRAY_BRACKETS.get(u['unit_id'], []):
            require(t.count(literal) == 1, f'{u["unit_id"]}: a pinned stray bracket not found once: {literal!r}')
            t = t.replace(literal, '')
        found = [flat(m.group()) for m in re.finditer(r'\[[^\[\]]*\]', t)]
        require(t.count('[') == t.count(']') == len(found), f'{u["unit_id"]}: unbalanced or nested brackets')
        kept_brackets.setdefault(u['work_key'], []).extend(found)
    for w, found in kept_brackets.items():
        require(len(found) == KEPT_BRACKETS.get(w, 0), f'{w}: kept brackets {found[:5]}')
        require(not [b for b in found if NOTE_LIKE.search(b)], f'{w}: kept brackets read as notes: {found}')

    # PENDING: producer defects kept as printed.
    pending = []
    for f, literal, kind in PENDING_LITERALS:
        if f == n:
            x = unique(s, literal, start, end)
            require(covered(x) is None, f'PENDING literal is stripped: {literal!r}')
            pending.append(dict(file=f'pg{n}.txt', lf_line=lf(s, x), unit=owner(x), kind=kind, preview=flat(literal)))
    for w in dict.fromkeys(u['work_key'] for u in units):
        italics = sum(texts[u['unit_id']].count('_') for u in units if u['work_key'] == w)
        if italics:
            pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, preview=w,
                                kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    return texts, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts), category_non_whitespace_chars=dict(chars),
        note_bodies=bodies, note_markers=markers, note_pairing=pairing,
        guards=dict(leak=dict(regions=leak['regions'], shingles=leak['shingles'], set_aside=leak['set_aside']),
                    sites_exact=sites, numeric_paragraphs=len(numeric), join_spaces=len(joins)),
        kept_brackets=kept_brackets, word_join_spaces_inserted=joins, pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values())),
        contamination=dict(passed=True, terms=terms, heading_terms=len(heading_terms)),
        word_count=len(body.split()))


def main():
    manifest = None
    if (BASE / 'manifest.json').exists():
        manifest = json.loads((BASE / 'manifest.json').read_bytes())
        require(manifest['figure_id'] == 'thomas_hobbes', 'Manifest figure mismatch')
        require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] ==
                [(n, SHA[n]) for n in ORDER], 'Manifest pins differ from recipe')
    elif not STRUCTURE_DRAFT:
        raise ValueError('manifest.json missing')
    texts, results = {}, {}
    for n in ORDER:
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        t, results[SOURCE_NAME[n]] = strip_source(n, s)
        texts.update(t)
    if STRUCTURE_DRAFT:
        for uid, t in DRAFT:
            print(f'{uid}\t{t}')
        return
    require(sum(len(r['units']) for r in results.values()) == sum(TOTAL_UNITS.values()), 'Total units')
    # One clean file per work, in the brief's order of works; each work's units in printed order.
    units = {u['unit_id']: u for r in results.values() for u in r['units']}
    order = [uid for key, *_ in WORKS for uid in units if units[uid]['work_key'] == key]
    require(sorted(order) == sorted(units), 'Every unit in one work')
    expected = [f'{name}: {cat}: {k} spans' for name, r in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(uid, units[uid]['date'], units[uid]['basis']) for uid in order]
    require([(c['unit_id'], c['date'], c['basis']) for c in manifest['chronology']['units']] == chronology,
            'Manifest chronology differs')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    clean_sha = {}
    for key, *_ in WORKS:
        mine = [uid for uid in order if units[uid]['work_key'] == key]
        payload = '\n\n'.join(f'[[unit {uid} | {units[uid]["title"]}]]\n\n{texts[uid]}' for uid in mine) + '\n'
        require(nc(payload) - sum(nc(texts[uid]) for uid in mine) ==
                sum(nc(f'[[unit {uid} | {units[uid]["title"]}]]') for uid in mine), f'{key}: structural conservation')
        (dest / f'{key}.txt').write_bytes(payload.encode('utf-8'))
        clean_sha[key] = sha(payload.encode('utf-8'))
    for name, r in results.items():
        g = r['guards']
        print(f'{name}: units {len(r["units"])}; words {r["word_count"]}; ledger {r["ledger_counts"]}; conservation '
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; PENDING '
              f'{len(r["pending"])}')
        print(f'  guards: leak regions {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside '
              f'{g["leak"]["set_aside"]}; sites exact {g["sites_exact"]}; numeric {g["numeric_paragraphs"]}; '
              f'join spaces {g["join_spaces"]}')
    report = dict(works=[dict(key=k, source=n, title=t, locator_name=sh, clean_sha256=clean_sha[k],
                              units=[uid for uid in order if units[uid]['work_key'] == k]) for k, n, t, sh in WORKS],
                  sources=results)
    out = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {sum(TOTAL_UNITS.values())}; clean {clean_sha}')
    print(f'strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    if '--draft' in sys.argv:
        STRUCTURE_DRAFT = True
    main()
