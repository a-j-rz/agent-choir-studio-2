"""Chunk the verified clean Hobbes texts. Run from the repository root, after acquire.py:

    python corpora/thomas_hobbes/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes data/chunks.jsonl and
data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter. The only text kept in a protected zone is a letter's
salutation ("SIR,", "MY MOST HONOURED LORD,"): no split falls inside or at the end of one, so no chunk is a
salutation alone. The kit's title_check then verifies every unit independently. No locator is finer than its unit.

The third statement (O68): what must be protected, and what each unit's heading said, is written in this file as
literals taken from the verified build, never from the strip report, the clean files' markers, or any list
acquire.py also reads. The strip report's record and the protected sets the splitter is given are checked against
them, and shape tests of this file's own run over every paragraph.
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

BASE = Path('corpora/thomas_hobbes')
# (clean file, Gutenberg number, translator), in the Manifest's order of works.
WORKS = (('human_nature', 74236, None), ('de_corpore_politico', 74236, None),
         ('de_cive', 73906, 'the English version of 1651; translator disputed'), ('leviathan', 73957, None),
         ('liberty_and_necessity', 74236, None), ('answer_to_davenant', 74236, None), ('considerations', 74236, None),
         ('answer_to_bramhall', 74236, None), ('historical_narration', 74236, None), ('letter_to_howard', 74236, None),
         ('dialogue', 77338, None), ('behemoth', 77338, None))
# Independent of configuration: Kant's list (Smith's and his hazards), and the hazards audited in Hobbes's kept text.
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect',
    'Hen', 'Rich', 'Car', 'Chap', 'cap', 'lib', 'Lib', 'Antiq', 'Rom'))

# ───── The third statement (O68): literals, written from the verified build ─────
# Neither acquire.py nor the strip report is read for these.
# Unit id: date, in clean-file order.
UNITS = {
    'th-hn-dedication': '1650', **{f'th-hn-c{k:02d}': '1650' for k in range(1, 14)}, 'th-hn-conclusion': '1650',
    **{f'th-dcp-p1c{k:02d}': '1650' for k in range(1, 7)}, **{f'th-dcp-p2c{k:02d}': '1650' for k in range(1, 11)},
    'th-dc-dedication': '1642', 'th-dc-preface': '1647', **{f'th-dc-c{k:02d}': '1642' for k in range(1, 19)},
    'th-lev-dedication': '1651', 'th-lev-introduction': '1651', **{f'th-lev-c{k:02d}': '1651' for k in range(1, 48)},
    'th-lev-review': '1651',
    **{f'th-ln-{k}': '1654' for k in ('letter', 'reason', 'distinctions', 'opinion', 'reasons')},
    'th-dav': '1650', 'th-con': '1662', 'th-bra-reader': '1668', 'th-bra-answer': '1668', 'th-her': '1668',
    'th-how': '1668', **{f'th-dia-{k:02d}': '1666' for k in range(1, 11)}, **{f'th-beh-{k}': '1668' for k in range(1, 5)},
}
TOTAL_UNITS = 126
# Unit id: its salutation, the one protected short paragraph kind in this corpus. Every other unit has none.
SALUTATIONS = {'th-hn-dedication': 'MY MOST HONOURED LORD,', 'th-dc-dedication': 'MAY IT PLEASE YOUR LORDSHIP,',
               'th-lev-dedication': 'HONOR’D SIR,', 'th-ln-letter': 'RIGHT HONOURABLE,', 'th-dav': 'SIR,',
               'th-con': 'SIR,', 'th-how': 'SIR,'}
# A salutation's shape: up to five words in capitals, ending in a comma, standing as a paragraph.
SALUTATION_SHAPE = re.compile(r'(?:[A-Z’\']+ ){0,4}[A-Z’\']+,')
# A heading's shape, which no kept paragraph may have: a chapter, part or section line; a sidenote or note; or a
# paragraph of at most twelve words set wholly in capitals that is not a salutation.
HEADING_SHAPE = re.compile(r'(?:CHAPTER|CHAP\.|PART|Part|Chapter)\b.*|\[(?:Sidenote|Illustration)\b.*|Footnote \w+:.*|'
                           r'(?:TO THE|THE|OF|AN|A) [A-Z ,.;:’\'&-]+')
# Title-shaped paragraphs that are Hobbes's and allowed: unit id -> {text: count}. None.
HEADING_SHAPE_ALLOWED = {}
# A mark inside a paragraph that is the edition's or the producer's, never Hobbes's: a sidenote, illustration, note
# or note marker, the dagger and caret, braces, a rule, a volume of Molesworth's edition, HTML.
INLINE_MARK = re.compile(r'\[(?:Sidenote|Illustration|\d+\]|[A-D]\])|Footnote \w+:|\^|\u2020|[{}]|-{3,}|={5,}|'
                         r'\bvol\.\s[IVXivx]+\b|<[a-z]+\b')
# The producer's HTML kept as printed (PENDING): unit id -> {mark: count}.
INLINE_MARK_ALLOWED = {'th-dia-04': {'<cite': 1}, 'th-dia-08': {'<cite': 1}}
# Unit id: the distinctive words of its printed heading, each of which its title, its locator and the strip report's
# printed headings must contain (case and underscores ignored, note markers like [B] removed, whole words).
HEADING_WORDS = {
    'th-hn-dedication': ('EARL OF NEWCASTLE',),
    **{f'th-hn-c{k:02d}': (f'CHAPTER {r}',) for k, r in enumerate(
        ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII'], 1)},
    'th-hn-conclusion': ('CONCLUSION',),
    **{f'th-dcp-p1c{k:02d}': (f'CHAPTER {r}',) for k, r in enumerate(['I', 'II', 'III', 'IV', 'V', 'VI'], 1)},
    **{f'th-dcp-p2c{k:02d}': (f'CHAPTER {r}',) for k, r in enumerate(
        ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'], 1)},
    'th-dc-dedication': ('EARL OF DEVONSHIRE',),
    'th-dc-preface': ('PREFACE TO THE READER',),
    'th-dc-c01': ('OF THE STATE OF MEN WITHOUT CIVIL SOCIETY',),
    'th-dc-c02': ('OF THE LAW OF NATURE CONCERNING CONTRACTS',),
    'th-dc-c03': ('OF THE OTHER LAWS OF NATURE',),
    'th-dc-c04': ('THAT THE LAW OF NATURE IS A DIVINE LAW',),
    'th-dc-c05': ('OF THE CAUSES AND FIRST BEGINNING OF CIVIL GOVERNMENT',),
    'th-dc-c06': ('WHO HATH THE SUPREME POWER IN THE CITY',),
    'th-dc-c07': ('OF THE THREE KINDS OF GOVERNMENT',),
    'th-dc-c08': ('OF THE RIGHTS OF LORDS OVER THEIR SERVANTS',),
    'th-dc-c09': ('OF THE RIGHT OF PARENTS OVER THEIR CHILDREN',),
    'th-dc-c10': ('COMPARISON BETWEEN THREE KINDS OF GOVERNMENT',),
    'th-dc-c11': ('PLACES AND EXAMPLES OF SCRIPTURE',),
    'th-dc-c12': ('OF THE INTERNAL CAUSES TENDING TO THE DISSOLUTION',),
    'th-dc-c13': ('CONCERNING THE DUTIES OF THEM WHO BEAR RULE',),
    'th-dc-c14': ('OF LAWS AND TRESPASSES',),
    'th-dc-c15': ('OF THE KINGDOM OF GOD BY NATURE',),
    'th-dc-c16': ('OF THE KINGDOM OF GOD UNDER THE OLD COVENANT',),
    'th-dc-c17': ('OF THE KINGDOM OF GOD BY THE NEW COVENANT',),
    'th-dc-c18': ('NECESSARY FOR OUR ENTRANCE INTO THE KINGDOM OF HEAVEN',),
    'th-lev-dedication': ('FRANCIS GODOLPHIN',),
    'th-lev-introduction': ('INTRODUCTION',),
    'th-lev-c01': ('OF SENSE',), 'th-lev-c02': ('OF IMAGINATION',),
    'th-lev-c03': ('OF THE CONSEQUENCE OR TRAIN OF IMAGINATIONS',), 'th-lev-c04': ('OF SPEECH',),
    'th-lev-c05': ('OF REASON AND SCIENCE',), 'th-lev-c06': ('OF THE INTERIOR BEGINNINGS OF VOLUNTARY MOTIONS',),
    'th-lev-c07': ('OF THE ENDS, OR RESOLUTIONS OF DISCOURSE',), 'th-lev-c08': ('OF THE VIRTUES COMMONLY CALLED',),
    'th-lev-c09': ('OF THE SEVERAL SUBJECTS OF KNOWLEDGE',),
    'th-lev-c10': ('OF POWER, WORTH, DIGNITY, HONOUR, AND WORTHINESS',), 'th-lev-c11': ('OF THE DIFFERENCE OF MANNERS',),
    'th-lev-c12': ('OF RELIGION',), 'th-lev-c13': ('OF THE NATURAL CONDITION OF MANKIND',),
    'th-lev-c14': ('OF THE FIRST AND SECOND NATURAL LAWS',), 'th-lev-c15': ('OF OTHER LAWS OF NATURE',),
    'th-lev-c16': ('OF PERSONS, AUTHORS, AND THINGS PERSONATED',),
    'th-lev-c17': ('OF THE CAUSES, GENERATION, AND DEFINITION OF A COMMONWEALTH',),
    'th-lev-c18': ('OF THE RIGHTS OF SOVEREIGNS BY INSTITUTION',),
    'th-lev-c19': ('OF THE SEVERAL KINDS OF COMMONWEALTH BY INSTITUTION',),
    'th-lev-c20': ('OF DOMINION PATERNAL, AND DESPOTICAL',), 'th-lev-c21': ('OF THE LIBERTY OF SUBJECTS',),
    'th-lev-c22': ('OF SYSTEMS SUBJECT, POLITICAL, AND PRIVATE',),
    'th-lev-c23': ('OF THE PUBLIC MINISTERS OF SOVEREIGN POWER',),
    'th-lev-c24': ('OF THE NUTRITION, AND PROCREATION OF A COMMONWEALTH',), 'th-lev-c25': ('OF COUNSEL',),
    'th-lev-c26': ('OF CIVIL LAWS',), 'th-lev-c27': ('OF CRIMES, EXCUSES, AND EXTENUATIONS',),
    'th-lev-c28': ('OF PUNISHMENTS AND REWARDS',), 'th-lev-c29': ('TEND TO THE DISSOLUTION OF A COMMONWEALTH',),
    'th-lev-c30': ('OF THE OFFICE OF THE SOVEREIGN REPRESENTATIVE',), 'th-lev-c31': ('OF THE KINGDOM OF GOD BY NATURE',),
    'th-lev-c32': ('OF THE PRINCIPLES OF CHRISTIAN POLITICS',),
    'th-lev-c33': ('INTERPRETERS OF THE BOOKS OF HOLY SCRIPTURE',),
    'th-lev-c34': ('OF THE SIGNIFICATION OF SPIRIT, ANGEL, AND INSPIRATION',),
    'th-lev-c35': ('KINGDOM OF GOD, OF HOLY, SACRED, AND SACRAMENT',), 'th-lev-c36': ('OF THE WORD OF GOD, AND OF PROPHETS',),
    'th-lev-c37': ('OF MIRACLES, AND THEIR USE',), 'th-lev-c38': ('ETERNAL LIFE, HELL, SALVATION',),
    'th-lev-c39': ('OF THE WORD CHURCH',), 'th-lev-c40': ('OF THE RIGHTS OF THE KINGDOM OF GOD, IN ABRAHAM',),
    'th-lev-c41': ('OF THE OFFICE OF OUR BLESSED SAVIOUR',), 'th-lev-c42': ('OF POWER ECCLESIASTICAL',),
    'th-lev-c43': ('RECEPTION INTO THE KINGDOM OF HEAVEN',),
    'th-lev-c44': ('OF SPIRITUAL DARKNESS, FROM MISINTERPRETATION OF SCRIPTURE',),
    'th-lev-c45': ('OF DEMONOLOGY, AND OTHER RELICS OF THE RELIGION OF THE GENTILES',),
    'th-lev-c46': ('OF DARKNESS FROM VAIN PHILOSOPHY, AND FABULOUS TRADITIONS',),
    'th-lev-c47': ('OF THE BENEFIT THAT PROCEEDETH FROM SUCH DARKNESS',),
    'th-lev-review': ('A REVIEW, AND CONCLUSION',),
    'th-ln-letter': ('TO THE LORD MARQUIS OF NEWCASTLE',), 'th-ln-reason': ('TO THE ARGUMENTS FROM REASON',),
    'th-ln-distinctions': ('CERTAIN DISTINCTIONS',), 'th-ln-opinion': ('MY OPINION ABOUT LIBERTY AND NECESSITY',),
    'th-ln-reasons': ('MY REASONS',),
    'th-dav': ('DAVENANT', 'GONDIBERT'), 'th-con': ('UPON THE REPUTATION',),
    'th-bra-reader': ('TO THE READER',), 'th-bra-answer': ('ANSWER',),
    'th-her': ('CONCERNING HERESY',), 'th-how': ('EDWARD HOWARD',),
    'th-dia-01': ('OF THE LAW OF REASON',), 'th-dia-02': ('OF SOVEREIGN POWER',),
    'th-dia-03': ('THE KING IS THE SUPREME JUDGE',), 'th-dia-04': ('OF COURTS',), 'th-dia-05': ('OF CRIMES CAPITAL',),
    'th-dia-06': ('OF HERESY',), 'th-dia-07': ('OF PREMUNIRE',), 'th-dia-08': ('OF PUNISHMENTS',),
    'th-dia-09': ('OF PARDONING',), 'th-dia-10': ('OF THE LAWS OF MEUM AND TUUM',),
    'th-beh-1': ('BEHEMOTH',), 'th-beh-2': ('PART II',), 'th-beh-3': ('PART III',), 'th-beh-4': ('PART IV',),
}
# How each unit begins and ends (round 2, the escape V10): a strip that grows or shrinks at a unit's edge changes
# these. Unit id: (its first eight words, its last eight words), whitespace-separated, as the verified build has them.
UNIT_EDGES = {
    'th-hn-dedication': ('MY MOST HONOURED LORD, From the principal parts',
        'most obliged Servant, THOMAS HOBBES. _May 9, 1640._'),
    'th-hn-c01': ('1. The true and perspicuous explication of the',
        'or _conceptive_, the power of knowing or conceiving.'),
    'th-hn-c02': ('1. Having declared what I mean by the',
        '_reflection_, that colour is not in the object.'),
    'th-hn-c03': ('1. As standing water put into motion by',
        'truth, or to take it for a vision.'),
    'th-hn-c04': ('1. The _succession_ of conceptions in the mind,',
        'things to be without, that are within us.'),
    'th-hn-c05': ('1. Seeing the _succession_ of conceptions in the',
        'a precept worthy the reputation it hath gotten.'),
    'th-hn-c06': ('1. There is a story somewhere, of one',
        'of which I am to speak in general.'),
    'th-hn-c07': ('1. In the eighth section of the second',
        'and some _not_, and those are called _grief_.'),
    'th-hn-c08': ('1. Having in the first section of the',
        'we are to speak in the next chapter.'),
    'th-hn-c09': ('1. Glory, or internal gloriation or triumph of',
        'And to forsake the course, is to _die_.'),
    'th-hn-c10': ('1. Having shewed in the precedent chapters, that',
        'fears, which we commonly observe in melancholy persons.'),
    'th-hn-c11': ('1. Hitherto of the knowledge of things _natural_,',
        'discord, it be otherwise determined by common consent.'),
    'th-hn-c12': ('1. It hath been declared already, how _external_',
        'of the deliberation is called _intention_, or _purpose_.'),
    'th-hn-c13': ('1. Having spoken of the powers and acts',
        'to be presumed he would have done it.'),
    'th-hn-conclusion': ('Thus have we considered the nature of man',
        'are lastly resolved; which was my present purpose.'),
    'th-dcp-p1c01': ('1. In a former treatise of human nature',
        'do all those things which necessarily conduce thereunto.'),
    'th-dcp-p1c02': ('1. What it is we call the law',
        'of the thing promised, or in something equivalent.'),
    'th-dcp-p1c03': ('1. It is a common saying that nature',
        'men, must in the same law be comprehended.'),
    'th-dcp-p1c04': ('1. The question, which is the better man,',
        'equity, justice, and honour, contain all virtues whatsoever.'),
    'th-dcp-p1c05': ('1. The laws mentioned in the former chapters,',
        'supernaturalists now a-days, to rational and moral conversation.'),
    'th-dcp-p1c06': ('1. In chapter XII. section 6, of the',
        'and afterwards of bodies politic, patrimonial, and despotical.'),
    'th-dcp-p2c01': ('1. That _Treatise of Human Nature_, which was',
        'the commonwealth in himself, which is absolute sovereignty.'),
    'th-dcp-p2c02': ('1. Having spoken in general concerning instituted policy',
        'be obliged to obey he knoweth not whom.'),
    'th-dcp-p2c03': ('1. Having set forth in the two preceding',
        'kill a man, than a man a beast.'),
    'th-dcp-p2c04': ('1. Of three ways by which a man',
        'before the children of his father, or predecessor.'),
    'th-dcp-p2c05': ('1. Having set forth the nature of a',
        'both in the one and the other alike.'),
    'th-dcp-p2c06': ('1. Having showed, that in all commonwealths whatsoever,',
        'And this I refer to the chapter following.'),
    'th-dcp-p2c07': ('1. In the former chapter have been removed',
        'as have sovereign authority as well as they.'),
    'th-dcp-p2c08': ('1. Hitherto of the causes why, and the',
        'in combustion, they are not able to effect.'),
    'th-dcp-p2c09': ('1. Having hitherto set forth how a body',
        'be better than they have reason to expect.'),
    'th-dcp-p2c10': ('1. Thus far concerning the Nature of Man,',
        'law of nations between sovereign and sovereign, after.'),
    'th-dc-dedication': ('MAY IT PLEASE YOUR LORDSHIP, It was the',
        'most humble, and most devoted Servant, THOMAS HOBBES.'),
    'th-dc-preface': ('Reader, I promise thee here such things, which',
        'deign to receive them with an equal mind.'),
    'th-dc-c01': ('The faculties of human nature may be reduced',
        'as shall be showed in the next chapter.'),
    'th-dc-c02': ('1. All authors agree not concerning the definition',
        'they hope that no man shall see them.'),
    'th-dc-c03': ('1. Another of the laws of nature is,',
        'God commanding over all things by greatest right.'),
    'th-dc-c04': ('1. The same law which is _natural_ and',
        'out of our power, follow not the will.'),
    'th-dc-c05': ('1. It is of itself manifest that the',
        'by institution; and next, of a city natural.'),
    'th-dc-c06': ('1. We must consider, first of all, what',
        'of his authority, even without his own consent.'),
    'th-dc-c07': ('1. We have already spoken of a city',
        'is tied to observe those of the latter.'),
    'th-dc-c08': ('1. In the two foregoing chapters we have',
        'right that a man may slay a beast.'),
    'th-dc-c09': ('1. SOCRATES _is a man, and therefore a',
        'to have consented to) do not hinder them.'),
    'th-dc-c10': ('1. What _democracy_, _aristocracy_, and _monarchy_ are, hath',
        'both better and more lasting than the rest.'),
    'th-dc-c11': ('1. We have, in the sixth chapter and',
        'time was any whit less acceptable to God.'),
    'th-dc-c12': ('1. Hitherto hath been spoken, by what causes',
        'rather by those flames, than they reform it.'),
    'th-dc-c13': ('1. By what hath hitherto been said, the',
        'hear the matter debated concerning the ordinary ones.'),
    'th-dc-c14': ('1. They who less seriously consider the force',
        'sinned not, who sin at their own peril.'),
    'th-dc-c15': ('1. We have already in the foregoing chapters,',
        'might be said to be guilty of treason.'),
    'th-dc-c16': ('1. Mankind, from conscience of its own weakness',
        'but to obey the commands of his superiors.'),
    'th-dc-c17': ('1. There are many clear prophecies extant in',
        'and _a Christian city_ is but one thing.'),
    'th-dc-c18': ('1. It was ever granted, that all authority',
        'man be fully persuaded in his own mind._'),
    'th-lev-dedication': ('HONOR’D SIR, Your most worthy brother, Mr. SIDNEY',
        'obedient Servant, THOMAS HOBBES. _Paris, April 15/25, 1651._'),
    'th-lev-introduction': ('Nature, the art whereby God hath made and',
        'this kind of doctrine admitteth no other demonstration.'),
    'th-lev-c01': ('Concerning the thoughts of man, I will consider',
        'which the frequency of insignificant speech is one.'),
    'th-lev-c02': ('That when a thing lies still, unless somewhat',
        'this kind of understanding I shall speak hereafter.'),
    'th-lev-c03': ('By _Consequence_, or TRAIN of thoughts, I understand',
        'from deceived philosophers, and deceived, or deceiving schoolmen.'),
    'th-lev-c04': ('The invention of _printing_, though ingenious, compared with',
        'profess their inconstancy; which the other do not.'),
    'th-lev-c05': ('When a man _reasoneth_, he does nothing else',
        'own wit, than the success of another’s business.'),
    'th-lev-c06': ('There be in animals, two sorts of _motions_',
        'purpose, to have been said of the PASSIONS.'),
    'th-lev-c07': ('Of all _discourse_, governed by desire of knowledge,',
        'God or not, is faith in men only.'),
    'th-lev-c08': ('VIRTUE generally, in all sorts of subjects, is',
        'thus much of the virtues and defects intellectual.'),
    'th-lev-c09': ('There are of KNOWLEDGE two kinds; whereof one',
        'I have divided them in the following table.'),
    'th-lev-c10': ('The POWER _of a man_, to take it',
        'more hereafter, when I shall speak of contracts.'),
    'th-lev-c11': ('By MANNERS, I mean not here, decency of',
        'unto themselves the greatest use of their powers.'),
    'th-lev-c12': ('Seeing there are no signs, nor fruit of',
        'that church that hath presumed most of reformation.'),
    'th-lev-c13': ('Nature hath made men so equal, in the',
        'speak more particularly, in the two following chapters.'),
    'th-lev-c14': ('The RIGHT OF NATURE, which writers commonly call',
        'all; though it be confirmed with an oath.'),
    'th-lev-c15': ('From that law of nature, by which we',
        'all things; then are they properly called laws.'),
    'th-lev-c16': ('A PERSON, is he, _whose words or actions',
        'for appearance before a judge, or magistrate, _vades_.'),
    'th-lev-c17': ('The final cause, end, or design of men,',
        'I shall speak of a commonwealth by institution.'),
    'th-lev-c18': ('A _commonwealth_ is said to be _instituted_, when',
        'them, and cannot without such payments be avoided.'),
    'th-lev-c19': ('The difference of commonwealths, consisteth in the difference',
        'yet this by all men is accounted lawful.'),
    'th-lev-c20': ('A COMMONWEALTH _by acquisition_, is that, where the',
        'the curiosity, or the method to find out.'),
    'th-lev-c21': ('LIBERTY, or FREEDOM, signifieth, properly, the absence of',
        'approve those, which he himself had formerly appointed.'),
    'th-lev-c22': ('Having spoken of the generation, form, and power',
        'engendered by the unnatural conflux of evil humours.'),
    'th-lev-c23': ('In the last chapter I have spoken of',
        'itself; and gives counsel to none but themselves.'),
    'th-lev-c24': ('The NUTRITION of a commonwealth consisteth, in the',
        'by which their sovereign authorized them to plant.'),
    'th-lev-c25': ('How fallacious it is to judge of the',
        'than the jealousy lasteth of their potent neighbours.'),
    'th-lev-c26': ('By CIVIL LAWS, I understand the laws, that',
        'or else having been made, is now abrogated.'),
    'th-lev-c27': ('A SIN, is not only a transgression of',
        'the sovereign, the plea is a Public Plea.'),
    'th-lev-c28': ('A PUNISHMENT, _is an evil inflicted by public',
        'laws of nature he is bound to obey.'),
    'th-lev-c29': ('Though nothing can be immortal, which mortals make;',
        'is no possibility for the sovereignty to re-enter.'),
    'th-lev-c30': ('The office of the sovereign, be it a',
        'shall speak in the rest of this discourse.'),
    'th-lev-c31': ('That the condition of mere nature, that is',
        'truth of speculation, into the utility of practice.'),
    'th-lev-c32': ('I have derived the rights of sovereign power,',
        'books, writers, scope and authority of the Bible.'),
    'th-lev-c33': ('By the Books of Holy SCRIPTURE, are understood',
        'approve, or disapprove the interpretation of the same.'),
    'th-lev-c34': ('Seeing the foundation of all true ratiocination, is',
        'thought requisite for the performance of their apostleship.'),
    'th-lev-c35': ('The _Kingdom of God_ in the writings of',
        'New Testament, but _baptism_ and the _Lord’s Supper_.'),
    'th-lev-c36': ('When there is mention of the _word of',
        'the first chaos of violence and civil war.'),
    'th-lev-c37': ('By _miracles_ are signified the admirable works of',
        'shall be considered in its proper place hereafter.'),
    'th-lev-c38': ('The maintenance of civil society depending on justice,',
        'the Father was pleased in mercy to demand.'),
    'th-lev-c39': ('The word Church, (_Ecclesia_) signifieth in the books',
        'office, we shall see in the chapters following.'),
    'th-lev-c40': ('The father of the faithful, and first in',
        'we are to speak in the chapter following.'),
    'th-lev-c41': ('We find in Holy Scripture three parts of',
        'persons, though of one and the same substance.'),
    'th-lev-c42': ('For the understanding of POWER ECCLESIASTICAL, what, and',
        'Papacy against all other Christian Princes and States.'),
    'th-lev-c43': ('The most frequent pretext of sedition, and civil',
        'seek not the truth, but their own advantage.'),
    'th-lev-c44': ('Besides these sovereign powers, _divine_, and _human_, of',
        'cause to seek for purgatory in this text.'),
    'th-lev-c45': ('The impression made on the organs of sight',
        'will not fail in time to break them.'),
    'th-lev-c46': ('By PHILOSOPHY is understood _the knowledge acquired by',
        'they call it God’s right, is but usurpation.'),
    'th-lev-c47': ('Cicero maketh honourable mention of one of the',
        'expose it to the censure of my country.'),
    'th-lev-review': ('From the contrariety of some of the natural',
        'profit, nor pleasure, is to all men welcome.'),
    'th-ln-letter': ('RIGHT HONOURABLE, I had once resolved to answer',
        'much in answer to his places of Scripture.'),
    'th-ln-reason': ('Of the arguments from _reason_, the first is',
        'objections both out of Scripture, and from reason.'),
    'th-ln-distinctions': ('He says a man may perhaps answer, that',
        'without any terms of _art_, in plain English.'),
    'th-ln-opinion': ('First I conceive, that when it cometh into',
        '_necessary_, and yet the _effect_ shall not follow.'),
    'th-ln-reasons': ('For the first five points, wherein it is',
        'humble servant, THOMAS HOBBES. Rouen, _Aug. 20, 1652_.'),
    'th-dav': ('SIR, If to commend your poem, I should',
        'obedient servant, THOMAS HOBBES. _Paris, Jan. 10, 1650._'),
    'th-con': ('SIR, I am one of them that admire',
        'preferment any of your friends shall procure you.'),
    'th-bra-reader': ('As in all things which I have written,',
        'not examine is not just. Farewell. T. HOBBES.'),
    'th-bra-answer': ('_J. D._ The image of God is not',
        'it amongst the Grecians till this present time.'),
    'th-her': ('The word _heresy_ is Greek, and signifies a',
        'Nice to this present time, is a violation.'),
    'th-how': ('SIR, My judgment in poetry hath, you know,',
        'servant, THOMAS HOBBES. _Chatsworth, October the 24th, 1668._'),
    'th-dia-01': ('_Lawyer._ What makes you say, that the study',
        'you again, what is the end of statute-laws?'),
    'th-dia-02': ('_L._ I say then that the scope of',
        'also reason he should be sole supreme judge.'),
    'th-dia-03': ('_L._ There is no doubt of that; for',
        'nor of other nature, than a general pardon.'),
    'th-dia-04': ('_P._ Since you acknowledge that in all controversies,',
        'which is high-treason. Tell me, what is high-treason?'),
    'th-dia-05': ('_L._ The first statute that declareth what is',
        '_P._ Let us defer it till the afternoon.'),
    'th-dia-06': ('_L._ Concerning heresy, Sir Edward Coke (3 _Inst._',
        'to such causes criminal as are not capital.'),
    'th-dia-07': ('_L._ The greatest offence not capital, is that',
        'of the legal punishments to these crimes belonging.'),
    'th-dia-08': ('And in the first place I desire to',
        'equity there can be no exception at all.'),
    'th-dia-09': ('From the power of punishing, let us proceed',
        'of the war itself had not been pardoned.'),
    'th-dia-10': ('_P._ I have done with crimes and punishments;',
        'French title, which came in with the Conqueror.'),
    'th-beh-1': ('_A._ If in time, as in place, there',
        'That day I believe is not far off.'),
    'th-beh-2': ('_A._ You are welcome; yet, if you had',
        'we will talk of that at next meeting.'),
    'th-beh-3': ('_B._ We left at the preparations on both',
        'they fancy from the King or his enemies.'),
    'th-beh-4': ('_A._ You have seen the Rump in possession,',
        'the greatest stratagem that is extant in history.'),
}
# Each work's title, its locator name and its unit ids, in order (the round-3 escape V3-1): the clean files, the strip
# report's work_key and every chunk's work, title and locator are checked against it. Clean file: (title, locator name,
# unit ids).
WORK_UNITS = {
    'human_nature': ('Human Nature, or the Fundamental Elements of Policy', 'Human Nature',
                     ('th-hn-dedication', *(f'th-hn-c{k:02d}' for k in range(1, 14)), 'th-hn-conclusion')),
    'de_corpore_politico': ('De Corpore Politico, or the Elements of Law', 'De Corpore Politico',
                            (*(f'th-dcp-p1c{k:02d}' for k in range(1, 7)), *(f'th-dcp-p2c{k:02d}' for k in range(1, 11)))),
    'de_cive': ('Philosophical Rudiments concerning Government and Society', 'Philosophical Rudiments',
                ('th-dc-dedication', 'th-dc-preface', *(f'th-dc-c{k:02d}' for k in range(1, 19)))),
    'leviathan': ('Leviathan', 'Leviathan',
                  ('th-lev-dedication', 'th-lev-introduction', *(f'th-lev-c{k:02d}' for k in range(1, 48)), 'th-lev-review')),
    'liberty_and_necessity': ('Of Liberty and Necessity', 'Of Liberty and Necessity',
                              ('th-ln-letter', 'th-ln-reason', 'th-ln-distinctions', 'th-ln-opinion', 'th-ln-reasons')),
    'answer_to_davenant': ("Answer to Sir William Davenant's Preface before Gondibert",
                           "Answer to Davenant's Preface before Gondibert", ('th-dav',)),
    'considerations': ('Considerations upon the Reputation, Loyalty, Manners, and Religion of Thomas Hobbes',
                       'Considerations upon the Reputation', ('th-con',)),
    'answer_to_bramhall': ('An Answer to Bishop Bramhall\'s Book, called "The Catching of the Leviathan"',
                           'Answer to Bishop Bramhall', ('th-bra-reader', 'th-bra-answer')),
    'historical_narration': ('An Historical Narration concerning Heresy, and the Punishment thereof',
                             'Historical Narration concerning Heresy', ('th-her',)),
    'letter_to_howard': ('Letter to the Right Honourable Edward Howard', 'Letter to Edward Howard', ('th-how',)),
    'dialogue': ('A Dialogue between a Philosopher and a Student of the Common Laws of England',
                 'Dialogue of the Common Laws', tuple(f'th-dia-{k:02d}' for k in range(1, 11))),
    'behemoth': ('Behemoth: the History of the Causes of the Civil Wars of England', 'Behemoth',
                 ('th-beh-1', 'th-beh-2', 'th-beh-3', 'th-beh-4')),
}
# The words on each side of every literal strip site that lies inside a unit, not at its edge (the round-3 escape
# V3-5; today one, the reference line under the verse in the Answer to Davenant): unit id: [(the kept words before
# the site, the kept words after it)], which must stand in the unit once, with only whitespace between them.
MID_UNIT_SITES = {'th-dav': [('as it is expressed by the best poet \u201cWith terms to charm the weak and pose the wise,\u201d',
                             'they grow up with them, and gaining reputation with the ignorant, are not easily shaken off. '
                             'To this palpable darkness,')]}
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')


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


def _heading_form(s):
    return ' '.join(re.sub(r'\[(?:\d+|[A-D])\]', '', s.replace('_', ' ')).upper().split())


def third_statement_check(uid, text, record, protected, ends):
    """The literals above, which the build never reads: the salutation, shapes over every paragraph, heading words."""
    want = SALUTATIONS.get(uid)
    paras = text.split('\n\n')
    # (a) The strip report's salutations and the protected shorts the splitter was given equal the literal.
    require(record['salutations'] == ([want] if want else []),
            f'{uid}: salutations: the strip report has {record["salutations"]}, the third statement {want!r}')
    require(len(protected.shorts) == (1 if want else 0) and not protected.lines and protected.marker is None,
            f'{uid}: salutations: {len(protected.shorts)} protected shorts, the third statement pins {1 if want else 0}')
    if want:
        entry = next(iter(protected.shorts))
        require(paras[0] == want and entry.startswith(want + '\n\n') or entry == want,
                f'{uid}: salutations: the protected entry is not the pinned salutation: {entry[:60]!r}')
        require(text.startswith(entry), f'{uid}: salutations: the protected entry does not open the unit')
    # (b) Shape tests over every paragraph: a salutation-shaped paragraph is the pinned salutation opening the unit;
    # no paragraph is heading-shaped unless allowed.
    allowed, seen = Counter(HEADING_SHAPE_ALLOWED.get(uid, {})), Counter()
    for i, p in enumerate(paras):
        if SALUTATION_SHAPE.fullmatch(p):
            require(i == 0 and p == want, f'{uid}: salutations: a salutation-shaped paragraph that is not the pinned one '
                                          f'opening the unit: {p!r}')
        elif HEADING_SHAPE.fullmatch(p) and len(p.split()) <= 12 or p.startswith(('[Sidenote', 'Footnote ', 'CHAPTER ')):
            seen[p] += 1
            require(seen[p] <= allowed[p], f'{uid}: headings: a heading-shaped paragraph in the kept text: {p[:80]!r}')
    require(seen == allowed, f'{uid}: headings: allowance list not met: {dict(allowed - seen)}')
    marks = Counter(m.group() for m in INLINE_MARK.finditer(text))
    require(marks == Counter(INLINE_MARK_ALLOWED.get(uid, {})),
            f'{uid}: inline marks: found {dict(marks)}, the third statement allows {INLINE_MARK_ALLOWED.get(uid, {})}')
    # (c) No chunk ends on, inside or at the end of the salutation: every end lies beyond it and its paragraph break.
    if want:
        for e in ends:
            require(e > len(want) + 2, f'{uid}: salutations: a chunk ends at offset {e}, on the salutation')
    # (d) How the unit begins and ends.
    first, last = UNIT_EDGES[uid]
    words8 = text.split()
    require(' '.join(words8[:8]) == first and ' '.join(words8[-8:]) == last,
            f'{uid}: edges: the unit opens {" ".join(words8[:8])!r} and closes {" ".join(words8[-8:])!r}, not as pinned')
    # (e) The words on each side of every mid-unit literal strip site.
    for before, after in MID_UNIT_SITES.get(uid, []):
        pat = r'\s+'.join(map(re.escape, (before + ' ' + after).split()))
        require(len(re.findall(pat, text)) == 1, f'{uid}: mid-unit site: the pinned words either side of a strip site '
                                                 f'do not stand together once: {before[-40:]!r} | {after[:40]!r}')
    # (f) The heading's words.
    for phrase in HEADING_WORDS[uid]:
        pat = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        for where, s in (('title', record['title']), ('locator', record['locator']),
                         ('printed headings', ' '.join(record['headings']))):
            if where != 'printed headings' and phrase.startswith(('CHAPTER ',)):
                s = s.replace('Ch. ', 'CHAPTER ')
            require(pat.search(_heading_form(s)), f'{uid}: heading words: {phrase!r} not in its {where}: {s!r}')


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'thomas_hobbes', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = {p['gutenberg_number']: p for p in manifest['source_provenance']}
    require(sorted(provenance) == sorted({n for _, n, _ in WORKS}), 'Provenance numbers')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}
    meta = {u['unit_id']: u for r in strip['sources'].values() for u in r['units']}
    require([w['key'] for w in strip['works']] == [k for k, _, _ in WORKS], 'Works order')

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations, protected_counts = {}, {}, [], Counter()
    for (name, n, translator), sw in zip(WORKS, strip['works']):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        prov = provenance[n]
        sr = strip['sources'][{73906: 'vol2', 73957: 'vol3', 74236: 'vol4', 77338: 'vol6'}[n]]
        require(sr['source_sha256'] == prov['sha256'] and sw['clean_sha256'] == sha(raw) and sw['source'] == n,
                f'{name}: hash mismatch')
        units = list(parse_units(raw.decode('utf-8')))
        work_title, locator_name, work_unit_ids = WORK_UNITS[name]
        require([u[0] for u in units] == list(work_unit_ids) and sw['title'] == work_title
                and sw['locator_name'] == locator_name, f'{name}: its units, title or locator name differ from WORK_UNITS')
        require([u[0] for u in units] == sw['units'] == [k for k in UNITS if meta.get(k, {}).get('work_key') == name],
                f'{name}: unit order or count')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] and (label == u['work'] or label.startswith(u['work'] + ', ')), f'{uid}: unit label')
            require(u['work_key'] == name and u['work'] == work_title
                    and (label == work_title or label.startswith(work_title + ', '))
                    and u['locator'].startswith(locator_name + ' ('),
                    f'{uid}: its work, title or locator is not that of {name} in WORK_UNITS')
            require(u['date'] == dating['date'] == UNITS[uid] == LOCATOR_YEAR.search(u['locator'])[1]
                    and dating['date_precision'] == 'year' and dating['date_label'] == UNITS[uid]
                    and dating['basis'] == u['basis'],
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            protected = Protected(shorts=frozenset(u['protected_shorts']))
            require(len(protected.shorts) == len(u['protected_shorts']), f'{uid}: a protected text listed twice')
            protected_counts['salutations'] += len(protected.shorts)
            pieces = split_section(text, maximum, abbreviations, initials=True, protected=protected)
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            ends, at = [], 0
            for piece in pieces[:-1]:
                at = text.index(piece, at) + len(piece)
                ends.append(at)
            third_statement_check(uid, text, u, protected, ends)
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
                                   genre=manifest['genre'], translator=translator, source=n,
                                   source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == list(UNITS) and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(list(UNIT_EDGES) == list(UNITS), 'Unit edges pinned for every unit, in order')
    require([uid for _, _, ids in WORK_UNITS.values() for uid in ids] == list(UNITS) and list(WORK_UNITS) == [k for k, _, _ in WORKS],
            'WORK_UNITS covers every unit, in order')
    for c in chunks:
        key = next(k for k, (_, _, ids) in WORK_UNITS.items() if c['book'] in ids)
        title, locator_name, _ = WORK_UNITS[key]
        require(c['work'] == title and (c['title'] == title or c['title'].startswith(title + ', '))
                and c['locator'].startswith(locator_name + ' ('), f'{c["chunk_id"]}: work, title or locator not its work\'s')
    require(protected_counts['salutations'] == len(SALUTATIONS), 'Salutations protected')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    for work in dict.fromkeys(c['work'] for c in chunks):
        subset = [c for c in chunks if c['work'] == work]
        per_work[work] = dict(chunk_count=len(subset), units=len({c['book'] for c in subset}),
                              words=sum(c['word_count'] for c in subset), word_counts=word_stats(subset))
    # No chunk may be a heading on its own: every stripped heading, and each of its lines.
    headings = {' '.join(p.split()) for u in meta.values() for h in u['headings'] for p in [h, *h.split('\n')] if p.strip()}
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
