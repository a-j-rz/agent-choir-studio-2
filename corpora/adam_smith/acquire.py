"""Verify Smith's two pinned sources and strip only authorised apparatus, from repository root.

pg3300  An Inquiry into the Nature and Causes of the Wealth of Nations (kept whole, minus apparatus).
pg58559 The Essays of Adam Smith (Murray, 1872): kept are Smith's Advertisement to the sixth edition,
        The Theory of Moral Sentiments and the Considerations concerning the First Formation of
        Languages; everything else in the volume is stripped.

Every span is located by an audited literal context (`unique` within a stated region), or found
by shape and pinned by count; never by line number. Headings are stripped and carried in unit
titles and locators. Every note is stripped, Smith's own included (owner's standing rule).
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique  # noqa: E402

BASE = Path('corpora/adam_smith')
WN, ES = 3300, 58559
SHA = {WN: 'e91d52dca43fd0fd69baf7776b00a5d8e74b69675b6b608ca8a0378aaf3ae58d',
       ES: '4bc8a12726d18c53c6fda86a9120577316a33b43c7323fc14931c05d2f8d1315'}
BYTES = {WN: 2468951, ES: 1465038}
NAME = {WN: 'wealth', ES: 'essays'}

WORK_WN = 'An Inquiry into the Nature and Causes of the Wealth of Nations'
WORK_TMS = 'The Theory of Moral Sentiments'
WORK_CONS = 'Considerations concerning the First Formation of Languages'

# ───────────────────────── Units ─────────────────────────
# (unit id, title, [the heading paragraphs that open the unit, exact as printed]).
# A unit starts at its first opening heading and runs to the next unit's start. Every heading is
# stripped (category `heading`) and carried in the unit's title and locator.
D = 'Digression concerning the Variations in the value of Silver during the Course of the Four last Centuries'
WN_UNITS = [
    ('wn-intro', 'Introduction and Plan of the Work', ['INTRODUCTION AND PLAN OF THE WORK.']),
    ('wn-b1-c01', 'Bk. I, Ch. I', [
        'BOOK I.\nOF THE CAUSES OF IMPROVEMENT IN THE\nPRODUCTIVE POWERS OF LABOUR, AND OF THE ORDER ACCORDING TO WHICH ITS PRODUCE IS\n'
        'NATURALLY DISTRIBUTED AMONG THE DIFFERENT RANKS OF THE PEOPLE.',
        'CHAPTER I.\nOF THE DIVISION OF LABOUR.']),
    ('wn-b1-c02', 'Bk. I, Ch. II', ['CHAPTER II.\nOF THE PRINCIPLE WHICH GIVES OCCASION\nTO THE DIVISION OF LABOUR.']),
    ('wn-b1-c03', 'Bk. I, Ch. III', ['CHAPTER III.\nTHAT THE DIVISION OF LABOUR IS\nLIMITED BY THE EXTENT OF THE MARKET.']),
    ('wn-b1-c04', 'Bk. I, Ch. IV', ['CHAPTER IV.\nOF THE ORIGIN AND USE OF MONEY.']),
    ('wn-b1-c05', 'Bk. I, Ch. V', ['CHAPTER V.\nOF THE REAL AND NOMINAL PRICE OF\n'
                                   'COMMODITIES, OR OF THEIR PRICE IN LABOUR, AND THEIR PRICE IN MONEY.']),
    ('wn-b1-c06', 'Bk. I, Ch. VI', ['CHAPTER VI.\nOF THE COMPONENT PART OF THE PRICE OF COMMODITIES.']),
    ('wn-b1-c07', 'Bk. I, Ch. VII', ['CHAPTER VII.\nOF THE NATURAL AND MARKET PRICE OF COMMODITIES.']),
    ('wn-b1-c08', 'Bk. I, Ch. VIII', ['CHAPTER VIII.\nOF THE WAGES OF LABOUR.']),
    ('wn-b1-c09', 'Bk. I, Ch. IX', ['CHAPTER IX.\nOF THE PROFITS OF STOCK.']),
    ('wn-b1-c10', 'Bk. I, Ch. X', ['CHAPTER X.\nOF WAGES AND PROFIT IN THE DIFFERENT\nEMPLOYMENTS OF LABOUR AND STOCK.']),
    ('wn-b1-c10-p1', 'Bk. I, Ch. X, Pt. I', ['PART I. Inequalities arising from the nature of the employments\n      themselves.']),
    ('wn-b1-c10-p2', 'Bk. I, Ch. X, Pt. II', ['PART II.—Inequalities occasioned by the Policy of Europe.']),
    ('wn-b1-c11', 'Bk. I, Ch. XI', ['CHAPTER XI.\nOF THE RENT OF LAND.']),
    ('wn-b1-c11-p1', 'Bk. I, Ch. XI, Pt. I', ['PART I.—Of the Produce of Land which always affords Rent.']),
    ('wn-b1-c11-p2', 'Bk. I, Ch. XI, Pt. II', ['PART II.—Of the Produce of Land, which sometimes does, and sometimes\n'
                                               '      does not, afford Rent.']),
    ('wn-b1-c11-p3', 'Bk. I, Ch. XI, Pt. III', [
        'PART III.—Of the variations in the Proportion between the respective\n'
        '      Values of that sort of Produce which always affords Rent, and of that\n'
        '      which sometimes does, and sometimes does not, afford Rent.']),
    ('wn-b1-c11-p3-digression', f'Bk. I, Ch. XI, Pt. III, {D}', [
        '_Digression concerning the Variations in the value of Silver during the\n      Course of the Four last Centuries._']),
    ('wn-b1-c11-p3-gold', 'Bk. I, Ch. XI, Pt. III, Variations in the Proportion between the respective Values of Gold and Silver', [
        '_Variations in the Proportion between the respective Values of Gold and\n      Silver._']),
    ('wn-b1-c11-p3-suspicion', 'Bk. I, Ch. XI, Pt. III, Grounds of the suspicion that the Value of Silver still continues to decrease', [
        '_Grounds of the suspicion that the Value of Silver still continues to\n      decrease._']),
    ('wn-b1-c11-p3-rude-produce', 'Bk. I, Ch. XI, Pt. III, Different Effects of the Progress of Improvement upon three different sorts of rude Produce', [
        '_Different Effects of the Progress of Improvement upon three different\n      sorts of rude Produce._']),
    ('wn-b1-c11-p3-digression-conclusion', 'Bk. I, Ch. XI, Pt. III, Conclusion of the Digression concerning the Variations in the Value of Silver', [
        'Conclusion of the Digression concerning the Variations in the Value of\n      Silver.']),
    ('wn-b1-c11-p3-manufactures', 'Bk. I, Ch. XI, Pt. III, Effects of the Progress of Improvement upon the real Price of Manufactures', [
        '_Effects of the Progress of Improvement upon the real Price of\n      Manufactures._']),
    ('wn-b1-c11-conclusion', 'Bk. I, Ch. XI, Conclusion of the Chapter', ['Conclusion of the Chapter.']),
    ('wn-b2-intro', 'Bk. II, Introduction', ['BOOK II.\nOF THE NATURE, ACCUMULATION, AND EMPLOYMENT OF STOCK.', 'INTRODUCTION.']),
    ('wn-b2-c01', 'Bk. II, Ch. I', ['CHAPTER I.\nOF THE DIVISION OF STOCK.']),
    ('wn-b2-c02', 'Bk. II, Ch. II', ['CHAPTER II.\nOF MONEY, CONSIDERED AS A PARTICULAR\n'
                                     'BRANCH OF THE GENERAL STOCK OF THE SOCIETY, OR OF THE EXPENSE OF MAINTAINING\nTHE NATIONAL CAPITAL.']),
    ('wn-b2-c03', 'Bk. II, Ch. III', ['CHAPTER III.\nOF THE ACCUMULATION OF CAPITAL, OR OF\nPRODUCTIVE AND UNPRODUCTIVE LABOUR.']),
    ('wn-b2-c04', 'Bk. II, Ch. IV', ['CHAPTER IV.\nOF STOCK LENT AT INTEREST.']),
    ('wn-b2-c05', 'Bk. II, Ch. V', ['CHAPTER V.\nOF THE DIFFERENT EMPLOYMENTS OF CAPITALS.']),
    ('wn-b3-c01', 'Bk. III, Ch. I', ['BOOK III.\nOF THE DIFFERENT PROGRESS OF OPULENCE IN\nDIFFERENT NATIONS',
                                     'CHAPTER I.\nOF THE NATURAL PROGRESS OF OPULENCE.']),
    ('wn-b3-c02', 'Bk. III, Ch. II', ['CHAPTER II.\nOF THE DISCOURAGEMENT OF AGRICULTURE\n'
                                      'IN THE ANCIENT STATE OF EUROPE, AFTER THE FALL OF THE ROMAN EMPIRE.']),
    ('wn-b3-c03', 'Bk. III, Ch. III', ['CHAPTER III.\nOF THE RISE AND PROGRESS OF CITIES\nAND TOWNS, AFTER THE FALL OF THE ROMAN EMPIRE.']),
    ('wn-b3-c04', 'Bk. III, Ch. IV', ['CHAPTER IV.\nHOW THE COMMERCE OF TOWNS CONTRIBUTED\nTO THE IMPROVEMENT OF THE COUNTRY.']),
    ('wn-b4', 'Bk. IV', ['BOOK IV.\nOF SYSTEMS OF POLITICAL ECONOMY.']),
    ('wn-b4-c01', 'Bk. IV, Ch. I', ['CHAPTER I.\nOF THE PRINCIPLE OF THE COMMERCIAL OR\nMERCANTILE SYSTEM.']),
    ('wn-b4-c02', 'Bk. IV, Ch. II', ['CHAPTER II.\nOF RESTRAINTS UPON IMPORTATION FROM\n'
                                     'FOREIGN COUNTRIES OF SUCH GOODS AS CAN BE PRODUCED AT HOME.']),
    ('wn-b4-c03-p1', 'Bk. IV, Ch. III, Pt. I', [
        'CHAPTER III.\nOF THE EXTRAORDINARY RESTRAINTS UPON\n'
        'THE IMPORTATION OF GOODS OF ALMOST ALL KINDS, FROM THOSE COUNTRIES WITH WHICH\nTHE BALANCE IS SUPPOSED TO BE DISADVANTAGEOUS.',
        'Part I—Of the Unreasonableness of those Restraints, even upon the\n      Principles of the Commercial System.']),
    ('wn-b4-c03-p1-digression', 'Bk. IV, Ch. III, Pt. I, Digression concerning Banks of Deposit, particularly concerning that of Amsterdam', [
        'Digression concerning Banks of Deposit, particularly concerning that of\n      Amsterdam.']),
    ('wn-b4-c03-p2', 'Bk. IV, Ch. III, Pt. II', ['PART II.—Of the Unreasonableness of those extraordinary Restraints,\n      upon other Principles.']),
    ('wn-b4-c04', 'Bk. IV, Ch. IV', ['CHAPTER IV.\nOF DRAWBACKS.']),
    ('wn-b4-c05', 'Bk. IV, Ch. V', ['CHAPTER V.\nOF BOUNTIES.']),
    ('wn-b4-c05-digression', 'Bk. IV, Ch. V, Digression concerning the Corn Trade and Corn Laws', [
        'Digression concerning the Corn Trade and Corn Laws.']),
    ('wn-b4-c06', 'Bk. IV, Ch. VI', ['CHAPTER VI.\nOF TREATIES OF COMMERCE.']),
    ('wn-b4-c07-p1', 'Bk. IV, Ch. VII, Pt. I', ['CHAPTER VII.\nOF COLONIES.', 'PART I. Of the Motives for Establishing New Colonies.']),
    ('wn-b4-c07-p2', 'Bk. IV, Ch. VII, Pt. II', ['PART II. Causes of the Prosperity of New Colonies.']),
    ('wn-b4-c07-p3', 'Bk. IV, Ch. VII, Pt. III', [
        'PART III. Of the Advantages which Europe has derived From the Discovery of\n'
        '      America, and from that of a Passage to the East Indies by the Cape of Good\n      Hope.']),
    ('wn-b4-c08', 'Bk. IV, Ch. VIII', ['CHAPTER VIII.\nCONCLUSION OF THE MERCANTILE SYSTEM.']),
    ('wn-b4-c09', 'Bk. IV, Ch. IX', [
        'CHAPTER IX.\nOF THE AGRICULTURAL SYSTEMS, OR OF\n'
        'THOSE SYSTEMS OF POLITICAL ECONOMY WHICH REPRESENT THE PRODUCE OF LAND, AS\n'
        'EITHER THE SOLE OR THE PRINCIPAL SOURCE OF THE REVENUE AND WEALTH OF EVERY\nCOUNTRY.']),
    ('wn-b4-appendix', 'Bk. IV, Appendix', ['APPENDIX TO BOOK IV']),
    ('wn-b5-c01-p1', 'Bk. V, Ch. I, Pt. I', ['BOOK V.\nOF THE REVENUE OF THE SOVEREIGN OR COMMONWEALTH',
                                             'CHAPTER I.\nOF THE EXPENSES OF THE SOVEREIGN OR COMMONWEALTH.',
                                             'PART I. Of the Expense of Defence.']),
    ('wn-b5-c01-p2', 'Bk. V, Ch. I, Pt. II', ['PART II. Of the Expense of Justice']),
    ('wn-b5-c01-p3', 'Bk. V, Ch. I, Pt. III', ['PART III. Of the Expense of public Works and public Institutions.']),
    ('wn-b5-c01-p3-a1', 'Bk. V, Ch. I, Pt. III, Art. I, And, first, of those which are necessary for facilitating Commerce in general', [
        'ARTICLE I.—Of the public Works and Institutions for facilitating the\n      Commerce of the Society.',
        'And, first, of those which are necessary for facilitating Commerce in\n      general.']),
    ('wn-b5-c01-p3-a1-particular', 'Bk. V, Ch. I, Pt. III, Art. I, Of the public Works and Institution which are necessary for '
                                   'facilitating particular Branches of Commerce', [
        'Of the public Works and Institution which are necessary for facilitating\n      particular Branches of Commerce.']),
    ('wn-b5-c01-p3-a2', 'Bk. V, Ch. I, Pt. III, Art. II', ['ART. II.—Of the Expense of the Institution for the Education of\n      Youth.']),
    ('wn-b5-c01-p3-a3', 'Bk. V, Ch. I, Pt. III, Art. III', ['Art. III.—Of the Expense of the Institutions for the Instruction of\n'
                                                           '      People of all Ages.']),
    ('wn-b5-c01-p4', 'Bk. V, Ch. I, Pt. IV', ['PART IV. Of the Expense of supporting the Dignity of the Sovereign.']),
    ('wn-b5-c01-conclusion', 'Bk. V, Ch. I, Conclusion', ['CONCLUSION.']),
    ('wn-b5-c02', 'Bk. V, Ch. II', ['CHAPTER II.\nOF THE SOURCES OF THE GENERAL OR PUBLIC\nREVENUE OF THE SOCIETY.']),
    ('wn-b5-c02-p1', 'Bk. V, Ch. II, Pt. I', ['PART I. Of the Funds, or Sources, of Revenue, which may peculiarly belong\n'
                                              '      to the Sovereign or Commonwealth.']),
    ('wn-b5-c02-p2', 'Bk. V, Ch. II, Pt. II', ['PART II. Of Taxes.']),
    ('wn-b5-c02-p2-a1', 'Bk. V, Ch. II, Pt. II, Art. I', ['ARTICLE I.—Taxes upon Rent—Taxes upon the Rent of Land.']),
    ('wn-b5-c02-p2-a1-produce', 'Bk. V, Ch. II, Pt. II, Art. I, Taxes which are proportioned, not in the Rent, but to the Produce of Land', [
        'Taxes which are proportioned, not in the Rent, but to the Produce of Land.']),
    ('wn-b5-c02-p2-a1-houses', 'Bk. V, Ch. II, Pt. II, Art. I, Taxes upon the Rent of Houses', ['Taxes upon the Rent of Houses.']),
    ('wn-b5-c02-p2-a2', 'Bk. V, Ch. II, Pt. II, Art. II', ['ARTICLE II.—Taxes upon Profit, or upon the Revenue arising from\n      Stock.']),
    ('wn-b5-c02-p2-a2-employments', 'Bk. V, Ch. II, Pt. II, Art. II, Taxes upon the Profit of particular Employments', [
        'Taxes upon the Profit of particular Employments.']),
    ('wn-b5-c02-p2-appendix', 'Bk. V, Ch. II, Pt. II, Appendix to Articles I and II', [
        'APPENDIX TO ARTICLES I. AND II.—Taxes upon the Capital Value of\n      Lands, Houses, and Stock.']),
    ('wn-b5-c02-p2-a3', 'Bk. V, Ch. II, Pt. II, Art. III', ['ARTICLE III.—Taxes upon the Wages of Labour.']),
    ('wn-b5-c02-p2-a4', 'Bk. V, Ch. II, Pt. II, Art. IV', ['ARTICLE IV.—Taxes which it is intended should fall indifferently\n'
                                                          '      upon every different Species of Revenue.']),
    ('wn-b5-c02-p2-a4-capitation', 'Bk. V, Ch. II, Pt. II, Art. IV, Capitation Taxes', ['Capitation Taxes.']),
    ('wn-b5-c02-p2-a4-consumable', 'Bk. V, Ch. II, Pt. II, Art. IV, Taxes upon Consumable Commodities', ['Taxes upon Consumable Commodities.']),
    ('wn-b5-c03', 'Bk. V, Ch. III', ['CHAPTER III.\nOF PUBLIC DEBTS.']),
]

# Run-in section labels in TMS: the label is stripped as a heading, its sentence kept.
INTRO = {'1': 'INTRODUCTION.--The propriety', '2': 'INTRODUCTION.--There is another', '3': 'INTRODUCTION.--Whatever praise',
         '6': 'INTRODUCTION.--When we consider', '6.2': 'INTRODUCTION.--The character of every',
         '7.2': 'INTRODUCTION. The different accounts', '7.3': 'INTRODUCTION.--After the inquiry'}
ES_UNITS = [
    ('tms-advertisement', 'Advertisement to the sixth edition', ['ADVERTISEMENT\nTO THE SIXTH EDITION.']),
    ('tms-p1-s1-c1', 'Pt. I, Sect. I, Ch. I', ['_Part I.--Of the Propriety of Action._', 'SEC. I.--OF THE SENSE OF PROPRIETY.',
                                               'CHAP. I.--_Of Sympathy._']),
    ('tms-p1-s1-c2', 'Pt. I, Sect. I, Ch. II', ['CHAP. II.--_Of the Pleasure of mutual Sympathy._']),
    ('tms-p1-s1-c3', 'Pt. I, Sect. I, Ch. III', ['CHAP. III.--_Of the Manner in which we judge of the Propriety or\n'
                                                 'Impropriety of the Affections of other Men, by their Concord or\nDissonance with our own._']),
    ('tms-p1-s1-c4', 'Pt. I, Sect. I, Ch. IV', ['CHAP. IV.--_The same Subject continued._']),
    ('tms-p1-s1-c5', 'Pt. I, Sect. I, Ch. V', ['CHAP. V.--_Of the amiable and respectable Virtues._']),
    ('tms-p1-s2-intro', 'Pt. I, Sect. II, Introduction', ['SEC. II.--OF THE DEGREES OF THE DIFFERENT PASSIONS WHICH ARE\n'
                                                          'CONSISTENT WITH PROPRIETY.']),
    ('tms-p1-s2-c1', 'Pt. I, Sect. II, Ch. I', ['CHAP. I.--_Of the Passions which take their Origin from the\nBody._']),
    ('tms-p1-s2-c2', 'Pt. I, Sect. II, Ch. II', ['CHAP. II.--_Of those Passions which take their Origin from a\n'
                                                 'particular Turn or Habit of the Imagination._']),
    ('tms-p1-s2-c3', 'Pt. I, Sect. II, Ch. III', ['CHAP. III.--_Of the unsocial Passions._']),
    ('tms-p1-s2-c4', 'Pt. I, Sect. II, Ch. IV', ['CHAP. IV.--_Of the Social Passions._']),
    ('tms-p1-s2-c5', 'Pt. I, Sect. II, Ch. V', ['CHAP. V.--_Of the Selfish Passions._']),
    ('tms-p1-s3-c1', 'Pt. I, Sect. III, Ch. I', [
        'SEC. III.--OF THE EFFECTS OF PROSPERITY AND ADVERSITY UPON THE JUDGMENT\n'
        'OF MANKIND WITH REGARD TO THE PROPRIETY OF ACTION; AND WHY IT IS MORE\n'
        'EASY TO OBTAIN THEIR APPROBATION IN THE ONE STATE THAN IN THE OTHER.',
        'CHAP. I.--_That though our Sympathy with Sorrow is generally a more\n'
        'lively Sensation than our Sympathy with Joy, it commonly falls much\n'
        'more Short of the Violence of what is naturally felt by the Person\nprincipally concerned._']),
    ('tms-p1-s3-c2', 'Pt. I, Sect. III, Ch. II', ['CHAP. II.--_Of the Origin of Ambition, and of the Distinction of\nRanks._']),
    ('tms-p1-s3-c3', 'Pt. I, Sect. III, Ch. III', [
        'CHAP. III.--_ Of the Corruption of our Moral Sentiments, which is\n'
        'occasioned by this Disposition to admire the Rich and the Great, and\n'
        'to despise or neglect Persons of poor and mean Condition._']),
    ('tms-p2-s1-intro', 'Pt. II, Sect. I, Introduction', [
        '_Part II.--Of Merit and Demerit; or, of the Objects of Reward and\nPunishment._',
        'SEC. I.--OF THE SENSE OF MERIT AND DEMERIT.']),
    ('tms-p2-s1-c1', 'Pt. II, Sect. I, Ch. I', [
        'CHAP. I.--_That whatever appears to be the proper Object of Gratitude,\n'
        'appears to deserve Reward; and that, in the same Manner, whatever\n'
        'appears to be the proper Object of Resentment, appears to deserve\nPunishment._']),
    ('tms-p2-s1-c2', 'Pt. II, Sect. I, Ch. II', ['CHAP. II.--_Of the proper Objects of Gratitude and Resentment._']),
    ('tms-p2-s1-c3', 'Pt. II, Sect. I, Ch. III', [
        'CHAP. III.--_That where there is no Approbation of the Conduct of the\n'
        'Person who confers the Benefit, there is little Sympathy with the\n'
        'Gratitude of him who receives it: and that, on the Contrary, where\n'
        'there is no Disapprobation of the Motives of the Person who does the\n'
        'Mischief, there is no Sort of Sympathy with the Resentment of him who\nsuffers it._']),
    ('tms-p2-s1-c4', 'Pt. II, Sect. I, Ch. IV', ['CHAP. IV.--_Recapitulation of the foregoing Chapters._']),
    ('tms-p2-s1-c5', 'Pt. II, Sect. I, Ch. V', ['CHAP. V.--_The Analysis of the Sense of Merit and Demerit._']),
    ('tms-p2-s2-c1', 'Pt. II, Sect. II, Ch. I', ['SECT. II.--OF JUSTICE AND BENEFICENCE.', 'CHAP. I.--_Comparison of those two Virtues._']),
    ('tms-p2-s2-c2', 'Pt. II, Sect. II, Ch. II', ['CHAP. II.--_Of the Sense of Justice, of Remorse, and of the\nConsciousness of Merit._']),
    ('tms-p2-s2-c3', 'Pt. II, Sect. II, Ch. III', ['CHAP. III.--_Of the Utility of this Constitution of Nature._']),
    ('tms-p2-s3-intro', 'Pt. II, Sect. III, Introduction', [
        'SECT. III.--OF THE INFLUENCE OF FORTUNE UPON THE SENTIMENTS OF MANKIND,\n'
        'WITH REGARD TO THE MERIT OR DEMERIT OF THEIR ACTIONS.']),
    ('tms-p2-s3-c1', 'Pt. II, Sect. III, Ch. I', ['CHAP. I.--_Of the Causes of this Influence of Fortune._']),
    ('tms-p2-s3-c2', 'Pt. II, Sect. III, Ch. II', ['CHAP. II.--_Of the Extent of this Influence of Fortune._']),
    ('tms-p2-s3-c3', 'Pt. II, Sect. III, Ch. III', ['CHAP. III.--_Of the final Cause of this Irregularity of\nSentiments._']),
    ('tms-p3-c1', 'Pt. III, Ch. I', [
        '_Part III. Of the Foundation of our Judgments concerning our own\n'
        'Sentiments and Conduct, and of the Sense of Duty._',
        'CHAP. I.--_Of the Principle of Self-approbation and of Self\n-disapprobation._']),
    ('tms-p3-c2', 'Pt. III, Ch. II', ['CHAP. II.--_Of the Love of Praise, and of that of Praise-worthiness;\n'
                                      'and of the dread of Blame, and of that of Blame-worthiness._']),
    ('tms-p3-c3', 'Pt. III, Ch. III', ['CHAP. III.--_Of the Influence and Authority of Conscience._']),
    ('tms-p3-c4', 'Pt. III, Ch. IV', ['CHAP. IV.--_Of the Nature of Self-deceit, and of the Origin and Use\nof general Rules._']),
    ('tms-p3-c5', 'Pt. III, Ch. V', ['CHAP. V.--_Of the Influence and Authority of the general Rules of\n'
                                     'Morality, and that they are justly regarded as the Laws of the\nDeity._']),
    ('tms-p3-c6', 'Pt. III, Ch. VI', ['CHAP. VI.--_In what Cases the Sense of Duty ought to be the sole\n'
                                      'Principle of our Conduct; and in what Cases it ought to concur with\nother Motives._']),
    ('tms-p4-c1', 'Pt. IV, Ch. I', [
        '_Part IV. Of the Effect of Utility upon the Sentiment of\nApprobation._',
        'CHAP. I.--_ Of the Beauty which the Appearance of Utility bestows\n'
        'upon all the Productions of Art, and of the extensive Influence of\nthis Species of Beauty._']),
    ('tms-p4-c2', 'Pt. IV, Ch. II', [
        'CHAP. II.--_Of the Beauty which the Appearance of Utility bestows\n'
        'upon the Characters and the Actions of Men; and how far the Perception\n'
        'of this Beauty may be regarded as one of the original Principles of\nApprobation._']),
    ('tms-p5-c1', 'Pt. V, Ch. I', [
        '_Part V.--Of the Influence of Custom and Fashion upon the Sentiments\nof Moral Approbation and Disapprobation._',
        'CHAP. I.--_Of the Influence of Custom and Fashion upon our notions\nof Beauty and Deformity._']),
    ('tms-p5-c2', 'Pt. V, Ch. II', ['CHAP. II.--_Of the Influence of Custom and Fashion upon Moral\nSentiments._']),
    ('tms-p6-intro', 'Pt. VI, Introduction', ['_Part VI.--Of the Character of Virtue._']),
    ('tms-p6-s1', 'Pt. VI, Sect. I', ['SEC. I.--OF THE CHARACTER OF THE INDIVIDUAL, SO FAR AS IT AFFECTS HIS\n'
                                      'OWN HAPPINESS; OR OF PRUDENCE.']),
    ('tms-p6-s2-intro', 'Pt. VI, Sect. II, Introduction', ['SECT. II.--OF THE CHARACTER OF THE INDIVIDUAL, SO FAR AS IT CAN\n'
                                                           'AFFECT THE HAPPINESS OF OTHER PEOPLE.']),
    ('tms-p6-s2-c1', 'Pt. VI, Sect. II, Ch. I', ['CHAP. I.--_Of the Order in which Individuals are recommended by\n'
                                                 'Nature to our Care and Attention._']),
    ('tms-p6-s2-c2', 'Pt. VI, Sect. II, Ch. II', ['CHAP. II.--_Of the Order in which Societies are by Nature\n'
                                                  'recommended to our Beneficence._']),
    ('tms-p6-s2-c3', 'Pt. VI, Sect. II, Ch. III', ['CHAP. III.--_Of Universal Benevolence._']),
    ('tms-p6-s3', 'Pt. VI, Sect. III', ['SEC. III.--OF SELF-COMMAND.']),
    ('tms-p6-conclusion', 'Pt. VI, Conclusion', ['CONCLUSION OF THE SIXTH PART.']),
    ('tms-p7-s1', 'Pt. VII, Sect. I', ['_Part VII.--Of Systems of Moral Philosophy._',
                                       'SEC. I.--OF THE QUESTIONS WHICH OUGHT TO BE EXAMINED IN A THEORY OF\nMORAL SENTIMENTS.']),
    ('tms-p7-s2-intro', 'Pt. VII, Sect. II, Introduction', ['SEC. II.--OF THE DIFFERENT ACCOUNTS WHICH HAVE BEEN GIVEN OF THE\n'
                                                            'NATURE OF VIRTUE.']),
    ('tms-p7-s2-c1', 'Pt. VII, Sect. II, Ch. I', ['CHAP. I.--_Of those Systems which make Virtue consist in\nPropriety._']),
    ('tms-p7-s2-c2', 'Pt. VII, Sect. II, Ch. II', ['CHAP. II.--_Of those Systems which make Virtue consist in\nPrudence._']),
    ('tms-p7-s2-c3', 'Pt. VII, Sect. II, Ch. III', ['CHAP. III.--_Of those Systems which make Virtue consist in\nBenevolence._']),
    ('tms-p7-s2-c4', 'Pt. VII, Sect. II, Ch. IV', ['CHAP. IV.--_Of Licentious Systems._']),
    ('tms-p7-s3-intro', 'Pt. VII, Sect. III, Introduction', ['SEC. III.--OF THE DIFFERENT SYSTEMS WHICH HAVE BEEN FORMED CONCERNING\n'
                                                             'THE PRINCIPLE OF APPROBATION.']),
    ('tms-p7-s3-c1', 'Pt. VII, Sect. III, Ch. I', ['CHAP. I.--_Of those Systems which deduce the Principle of\nApprobation from Self-love._']),
    ('tms-p7-s3-c2', 'Pt. VII, Sect. III, Ch. II', ['CHAP. II.--_Of those Systems which make Reason the Principle of\nApprobation._']),
    ('tms-p7-s3-c3', 'Pt. VII, Sect. III, Ch. III', ['CHAP. III.--_Of those Systems which make Sentiment the Principle of\nApprobation._']),
    ('tms-p7-s4', 'Pt. VII, Sect. IV', ['SEC. IV.--OF THE MANNER IN WHICH DIFFERENT AUTHORS HAVE TREATED OF THE\n'
                                        'PRACTICAL RULES OF MORALITY.']),
    ('considerations', 'Considerations concerning the First Formation of Languages', [
        'CONSIDERATIONS\n\nCONCERNING THE FIRST\n\nFORMATION OF LANGUAGES, ETC., ETC.']),
]
# The run-in labels open these units' text (after the unit's own headings).
INTRO_UNITS = {'tms-p1-s2-intro': INTRO['1'], 'tms-p2-s1-intro': INTRO['2'], 'tms-p2-s3-intro': INTRO['3'],
               'tms-p6-intro': INTRO['6'], 'tms-p6-s2-intro': INTRO['6.2'], 'tms-p7-s2-intro': INTRO['7.2'],
               'tms-p7-s3-intro': INTRO['7.3']}

# ───────────────────────── Dates (manifest chronology) ─────────────────────────
TMS_1790 = {'tms-p1-s3-c3'} | {u for u, _, _ in ES_UNITS if u.startswith('tms-p6-')}
# Added in the third edition (1784): the Book IV Appendix and Ch. VIII (first-publication rule).
WN_1784 = {'wn-b4-c08', 'wn-b4-appendix'}
BASIS = {'1776': 'First published 1776; this text 1784 or later (unstated).',
         '1784': 'first published in the third edition, 1784',
         '1759': 'First published 1759; this text the sixth edition, 1790.',
         '1790': 'First published in the sixth edition, 1790.',
         'advertisement': 'Written for the sixth edition, 1790.',
         '1761': 'First printed 1761; appended to The Theory of Moral Sentiments from the third edition, 1767.'}


def unit_meta(uid, title):
    """(work, genre, date, basis key, locator) for one unit."""
    if uid.startswith('wn-'):
        date = '1784' if uid in WN_1784 else '1776'
        return WORK_WN, 'Political economy', date, date, f'Wealth of Nations (1776), {title}'
    if uid == 'tms-advertisement':
        return WORK_TMS, 'Moral philosophy', '1790', 'advertisement', \
            'Theory of Moral Sentiments, Advertisement to the sixth edition (1790)'
    if uid == 'considerations':
        return WORK_CONS, 'Philosophy of language', '1761', '1761', \
            'Considerations concerning the First Formation of Languages (1761)'
    date = '1790' if uid in TMS_1790 else '1759'
    return WORK_TMS, 'Moral philosophy', date, date, f'Theory of Moral Sentiments (1790 text), {title}'


# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal): the span runs from the start literal's first character
# to the end literal's last; both are unique within the region searched.
WN_STRIPS = [
    ('front_matter', 'An Inquiry into the Nature and Causes of the Wealth of Nations\n\nby Adam Smith',
     ' CHAPTER III. OF PUBLIC DEBTS.'),
    # The bullion-price footnote this file sets inline (in print a footnote marked at "…above
    # the mint price."): its introducing sentence, both price lists and the two paragraphs on bar
    # silver and gold that refer to them. The main text resumes "The proportions between…".
    ('bullion_footnote', 'The following are the prices at which the bank of Amsterdam at present',
     'ascertained but by a process of melting and assaying.'),
    # Smith's tables and account lists (owner's rule: in doubt, strip), each with its own title or
    # caption; a table's introducing prose sentence stays.
    ('table', '# PRICES OF WHEAT', 'Average    2   7   5½'),
    ('table', 'PRICES OF THE QUARTER OF NINE BUSHELS OF THE BEST OR HIGHEST PRICED WHEAT', 'Average  2   0    6¾'),
    ('table', 'Grain.                     Duties.', 'Buck-wheat to 32s. per qr.     to pay 16s.'),
    ('table', 'An account of Busses fitted out in Scotland for eleven Years',
     'consumption will be                                   £ 1  14   3¾'),
    ('table', 'An account of the Quantity of Foreign Salt imported into Scotland',
     'Medium for one year              85,159½              15,293¼'),
    ('table', 'In 1772, the old malt tax produced', 'foregoing by....       280,832:  1:  3'),
    ('table', 'The produce of French prizes', 'Total, .....................................£1,455,949: 18: 9'),
]
PRODUCER_NOTE = '{this was the current designation for steam engines}'

ES_STRIPS = [
    ('front_matter', 'Produced by Ed Brandon from material at the Internet Archive\n\n',
     ('BRADBURY, EVANS, AND CO., PRINTERS, WHITEFRIARS.\n\n\n\n\nBIOGRAPHICAL', 48)),
    ('biographical_notice', 'BIOGRAPHICAL NOTICE.', 'Stewart, of Edinburgh, 1793--A. M.]'),
    ('editors_advertisement', 'ESSAYS BY ADAM SMITH\n\nON\n\nPHILOSOPHICAL SUBJECTS', 'JOSEPH BLACK.\nJAMES HUTTON.'),
    ('contents', 'CONTENTS.\n', 'VERSES       .       .       .      .       .     .    468-473'),
    ('title_block', 'THE\n\nTHEORY\n\nOF\n\nMORAL SENTIMENTS', 'THE\n\nTHEORY\n\nOF\n\nMORAL SENTIMENTS'),
    ('eps_essays', 'THE PRINCIPLES\n\nWHICH LEAD AND DIRECT\n\nPHILOSOPHICAL ENQUIRIES;\n\nAS ILLUSTRATED BY\n\nTHE HISTORY OF ASTRONOMY.',
     'considered as a sort of excrescence of the verse, and are in a manner\ncounted for nothing.'),
    ('terminal_matter', 'THE END.\n', '356         perfector                     perfecter'),
]
# The footnote's first literal; each body runs to its balancing "]".
NOTE_BODIES = ['[Footnote 1: It has been objected to me', '[Footnote 2: To ascribe in this manner',
               '[Footnote 3: Vous y grillez', '[Footnote 1*: "Ah! little think', '[Footnote 4: See Robertson',
               '[Footnote 5: The distributive justice', '[Footnote 6: See Cicero', '[Footnote 7: Inquiry concerning Virtue',
               '[Footnote 8: Illustrations upon the Moral Sense', '[Footnote 1: As the far greater part of verbs']
# (literal context, the marker within it)
NOTE_MARKERS = [('reluctance.[1]', '[1]'), ('the sufferer.[2]', '[2]'), ('contemplative virtues?[3]', '[3]'),
                ('are in misery,[1*]', '[1*]'), ('beloved Philip.[4]', '[4]'), ('distributive justice,[5]', '[5]'),
                ('According to Zeno,[6]', '[6]'), ('Dr. Hutcheson[7]', '[7]'), ('he allows,[8]', '[8]'),
                ('phrase and sentence.[1]', '[1]')]
CORRECTIONS = ['smallest **advantage', 'cannot **accomplish', 'the **responsibility', 'not **the great Prince',
               '**according to the Stoics', 'insisted **upon', 'we **supposed', 'the **objects of which',
               '**instead of _I walk_', '**_venistis_']

RULE = re.compile(r'(?m)^-{5,}$')
PAGE_MARKER = re.compile(r'[ \t]*\{\d+\}')
# The join rule at strip sites (see complement in strip_source); the guard there checks it.
WORD = re.compile(r'\w')
JOIN_SPACE = True

# Numeric-paragraph guard: a kept paragraph of at least 3 whitespace tokens, at least 60% of which
# contain a digit or are a currency, fraction or measure mark, is a table row that a strip missed
# (a table ended one row early leaves its last row as a paragraph of its own). Any such paragraph
# stops the recipe unless NUMERIC_KEPT lists it: (unit id, the paragraph flattened, reason).
NUMERIC_MIN_TOKENS = 3
NUMERIC_SHARE = 0.6
NUMERIC_MARKS = {'£', 's.', 'd.', 'l.', '½', '¼', '¾', '⅓', '⅔', '⅛', '⅜', '⅝', '⅞',
                 'qr.', 'qrs.', 'oz.', 'dwt.', 'gr.', 'lb.', 'lbs.', 'cwt.'}
NUMERIC_KEPT = []

EXPECTED_LEDGER = {
    WN: {'envelope': 2, 'front_matter': 1, 'bullion_footnote': 1, 'table': 7, 'heading': 81,
         'producer_note': 1, 'note_body': 67},
    ES: {'envelope': 2, 'front_matter': 1, 'biographical_notice': 1, 'editors_advertisement': 1, 'contents': 1,
         'title_block': 1, 'eps_essays': 1, 'terminal_matter': 1, 'heading': 67, 'heading_label': 7,
         'note_body': 10, 'note_marker': 10, 'correction_mark': 10, 'rule': 54, 'page_marker': 315},
}
TOTAL_UNITS = {WN: 73, ES: 58}
# Terms that must not survive in the kept text (per file, plus every stripped heading).
CONTAMINATION = ['Project Gutenberg', 'Transcriber', 'BIOGRAPHICAL', 'ESSAYS BY ADAM SMITH', 'PHILOSOPHICAL SUBJECTS',
                 'Black and Hutton', '[Footnote', '{', '}', '**', 'Produced by', 'Ed Brandon', 'Colin Muir',
                 'David Widger', 'A. M.]', 'steam engines', 'Guilders / mark']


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


def span(s, first, last, lo, hi):
    """(x, y) from the unique `first` to the end of the next unique `last`, inside s[lo:hi].
    `last` may be (literal, k): the span then ends k characters into that literal."""
    last, k = last if isinstance(last, tuple) else (last, len(last))
    x = unique(s, first, lo, hi)
    y = unique(s, last, x, hi) + k
    return x, y


def heading_at(s, text, lo, hi, covered):
    """The offset of heading paragraph `text`: its only occurrence in s[lo:hi] outside apparatus
    already in the ledger (a contents list repeats headings), alone on its lines (only
    indentation before it, a newline after it)."""
    found, p = [], s.find(text, lo, hi)
    while p >= 0:
        if not covered(p, p + len(text)):
            found.append(p)
        p = s.find(text, p + 1, hi)
    require(len(found) == 1, f'Heading not unique outside apparatus ({len(found)}): {text[:40]!r}')
    x = found[0]
    line_start = s.rfind('\n', 0, x) + 1
    require(not s[line_start:x].strip() and s[x + len(text)] == '\n', f'Heading not a paragraph: {text[:40]!r}')
    return x


def numeric_paragraph(p):
    tokens = p.split()
    hits = sum(1 for k in tokens if any(c.isdigit() for c in k) or k in NUMERIC_MARKS)
    return len(tokens) >= NUMERIC_MIN_TOKENS and hits >= NUMERIC_SHARE * len(tokens)


def paragraph_imbalance(text):
    """Every bracket or parenthesis unmatched within its own paragraph of `text`."""
    out = []
    for k, p in enumerate(text.split('\n\n')):
        for left, right in (('(', ')'), ('[', ']')):
            depth = 0
            for i, c in enumerate(p):
                if c == left:
                    depth += 1
                elif c == right:
                    if depth:
                        depth -= 1
                    else:
                        out.append((k, f'unmatched {right}', p[max(0, i - 30):i + 30]))
            if depth:
                out.append((k, f'{depth} unmatched {left}', p[:60]))
    return out


def strip_source(n, s):
    start, end = envelope(s)
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger = Ledger(s)
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')
    units_spec = WN_UNITS if n == WN else ES_UNITS

    def covered(x, y=None):
        y = x + 1 if y is None else y
        return next((r['category'] for a, b, r in ledger if a < y and x < b), None)

    # Literal strips.
    for category, first, last in (WN_STRIPS if n == WN else ES_STRIPS):
        x, y = span(s, first, last, start, end)
        ledger.add(x, y, category)

    # Units and their headings, in order.
    units, lo = [], start
    for uid, title, heads in units_spec:
        offsets = []
        for h in heads:
            x = heading_at(s, h, lo, end, covered)
            require(not covered(x, x + len(h)), f'{uid}: heading inside other apparatus')
            ledger.add(x, x + len(h), 'heading')
            offsets.append(x)
            lo = x + len(h)
        require(offsets == sorted(offsets), f'{uid}: headings out of order')
        work, genre, date, basis, locator = unit_meta(uid, title)
        units.append(dict(unit_id=uid, title=title, work=work, genre=genre, date=date, basis=basis,
                          locator=locator, start=offsets[0], headings=list(heads)))
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    if n == WN:
        # Every brace span: Smith's notes, the producer's gloss, and the one inside the bullion
        # footnote. Each takes the spaces before it on its line, so no gap is left before
        # punctuation; braces never nest in this file.
        braces = []
        for m in re.finditer(r'\{', s[start:end]):
            x = start + m.start()
            y = balanced(s, x, '{', '}', end)
            braces.append((x, y))
        require(len(braces) == 69, f'Brace spans {len(braces)}')
        require(all(b[1] <= c[0] for b, c in zip(braces, braces[1:])), 'Nested or overlapping braces')
        require(s[start:end].count('}') == 69, 'Unmatched closing brace')
        inside_bullion = 0
        for x, y in braces:
            cat = covered(x, y)
            if cat is not None:
                require(cat == 'bullion_footnote' and s[x:y] == '{September 1775}', f'Brace inside {cat}')
                inside_bullion += 1
                continue
            a = x
            while s[a - 1] in ' \t':
                a -= 1
            ledger.add(a, y, 'producer_note' if flat(s[x:y]) == PRODUCER_NOTE else 'note_body')
        require(inside_bullion == 1, 'Bullion footnote brace')
    else:
        for first in NOTE_BODIES:
            x = unique(s, first, start, end)
            ledger.add(x, balanced(s, x, '[', ']', end), 'note_body')
        for context, marker in NOTE_MARKERS:
            x = unique(s, context, start, end) + context.index(marker)
            ledger.add(x, x + len(marker), 'note_marker')
        for context in CORRECTIONS:
            x = unique(s, context, start, end) + context.index('**')
            ledger.add(x, x + 2, 'correction_mark')
        for uid, label in INTRO_UNITS.items():
            x = unique(s, label, start, end)
            u = next(u for u in units if u['unit_id'] == uid)
            require(u['start'] < x and not s[s.rfind(u['headings'][-1], 0, x) + len(u['headings'][-1]):x].strip(),
                    f'{uid}: run-in label does not open the unit text')
            word = 'INTRODUCTION.--' if label.startswith('INTRODUCTION.--') else 'INTRODUCTION.'
            ledger.add(x, x + len(word), 'heading_label')
        # Decorative rules and page markers, by shape; those inside other apparatus go with it.
        for m in RULE.finditer(s, start, end):
            if not covered(m.start(), m.end()):
                ledger.add(m.start(), m.end(), 'rule')
        markers_total = 0
        for m in PAGE_MARKER.finditer(s, start, end):
            markers_total += 1
            x = m.start() + m.group().index('{')
            if not covered(x, m.end()):
                ledger.add(m.start(), m.end(), 'page_marker')
        require(markers_total == 467, f'Page markers in envelope {markers_total}')
        require(s[start:end].count('{') == 468 and '{}' in s[start:end], 'Brace inventory (467 markers and one "{}")')
    ledger.check_overlap()

    # Assemble each unit's kept text from the complement of the ledger. Every strip site (one span,
    # or adjacent spans) is a seam between two kept pieces. Join rule: where a word character would
    # meet a word character across the seam ('Hamburgh {note}has'), exactly one space goes in;
    # nowhere else is anything added, so no doubled space and no space before punctuation.
    # Guard, separate from the rule: after assembly no seam may have word characters on both sides.
    def complement(a, b, joins=None):
        pieces, cursor = [], a  # kept text as (text, offset); each strip as its category
        for x, y, r in ledger:
            if x >= b or y <= a:
                continue
            require(a <= x < y <= b, f'Strip crosses a unit boundary at LF {ledger.line(x)}')
            pieces += [(s[cursor:x], cursor), r['category']]
            cursor = y
        pieces.append((s[cursor:b], cursor))
        out, seams, site = '', [], []
        for piece in pieces:
            if isinstance(piece, str):
                site.append(piece)
                continue
            text, at = piece
            if not text:
                continue
            if out and site:
                if JOIN_SPACE and WORD.match(out[-1]) and WORD.match(text[0]):
                    if joins is not None:
                        joins.append(dict(lf_line=ledger.line(at), categories=site,
                                          context=flat(out[-30:]) + ' ' + flat(text[:30])))
                    out += ' '
                seams.append((len(out), at))
            out += text
            site = []
        for p, at in seams:
            require(not (WORD.match(out[p - 1]) and WORD.match(out[p])),
                    f'Word join at strip site LF {ledger.line(at)}: {flat(out[p - 30:p + 30])!r}')
        return out

    require(not complement(start, units[0]['start']).strip(), f'pg{n}: kept text before the first unit')
    clean, bodies, unit_report = [], [], []
    joins, numeric = [], []
    for u in units:
        unit_joins = []
        retained = complement(u['start'], u['end'], unit_joins)
        joins.extend(dict(unit_id=u['unit_id'], locator=u['locator'], **j) for j in unit_joins)
        text = render(retained)
        require(text and compact(text) == compact(retained), f'{u["unit_id"]}: rendering changed text')
        # The guard, on every kept paragraph; each one's LF line found from its first kept line.
        cursor = u['start']
        for raw in (q for q in re.split(r'\n[ \t]*\n', retained) if q.strip()):
            first = raw.strip().split('\n')[0].strip()
            at = s.find(first, cursor, u['end'])
            cursor = at + len(first) if at >= 0 else cursor
            if numeric_paragraph(raw):
                numeric.append(dict(unit_id=u['unit_id'], lf_line=ledger.line(at) if at >= 0 else None,
                                    paragraph=flat(raw)))
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        bodies.append(text)
        unit_report.append(dict(unit_id=u['unit_id'], title=u['title'], work=u['work'], genre=u['genre'],
                                locator=u['locator'], date=u['date'], basis=BASIS[u['basis']],
                                lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split())))
    body = '\n\n'.join(bodies)
    kept_list = {(uid, para) for uid, para, _ in NUMERIC_KEPT}
    unlisted = [q for q in numeric if (q['unit_id'], q['paragraph']) not in kept_list]
    require(not unlisted, 'Numeric paragraph(s) kept: ' + '; '.join(
        f"{q['unit_id']} LF {q['lf_line']}: {q['paragraph'][:80]!r}" for q in unlisted))
    unused = kept_list - {(q['unit_id'], q['paragraph']) for q in numeric}
    require(not unused, f'NUMERIC_KEPT entries that match no kept paragraph: {sorted(unused)}')
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(0, len(s))), 'Whole-source complement mismatch')

    # Ledger counts and conservation.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER[n], f'pg{n} ledger counts {dict(counts)}')
    chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside = nc(s[start:end])
    stripped = sum(v for k, v in chars.items() if k != 'envelope')
    kept_chars = nc(body)
    require(inside - kept_chars - stripped == 0, 'Conservation inside the envelope')
    require(nc(s) - kept_chars - sum(chars.values()) == 0, 'Whole-source conservation')
    structural = nc(payload) - kept_chars
    require(structural == sum(nc(c) for c in clean[::2]), 'Structural conservation')

    # Contamination: the fixed terms, then every stripped heading (and each of its lines) as an exact term.
    bad = contamination(body, CONTAMINATION)
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] == 'heading':
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in re.split(r'\n[ \t]*\n', h) if p.strip())
    flat_paragraphs = {flat(p) for p in body.split('\n\n')}
    heading_hits = sorted(t for t in heading_terms if t in flat_paragraphs or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    require('INTRODUCTION.--' not in body and not re.search(r'(?m)^-{3,}$', body), 'Heading label or rule survives')
    require(not re.search(r'\[\d+\*?\]', body), 'Note marker survives')

    # Brackets that remain, and paragraph-level defects (PENDING: kept as printed).
    remaining = {c: body.count(c) for c in '()[]'}
    pending = [dict(file=f'pg{n}.txt', kind=kind, preview=flat(p)[:60], unit=None)
               for k, kind, p in paragraph_imbalance(body)]
    # Space left before punctuation where a strip met it (mechanical).
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts),
        category_non_whitespace_chars=dict(chars),
        bracket_inventory=dict(remaining=remaining, paragraph_imbalance=len(pending)),
        space_before_punctuation=gaps,
        word_join_spaces_inserted=joins,
        numeric_paragraphs=dict(min_tokens=NUMERIC_MIN_TOKENS, share=NUMERIC_SHARE, flagged=numeric,
                                kept=[dict(unit_id=uid, paragraph=para, reason=why)
                                      for uid, para, why in NUMERIC_KEPT if uid in {u['unit_id'] for u in units}]),
        pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        retained_character_sequence_passed=True,
        contamination=dict(passed=True, terms=CONTAMINATION, heading_terms=len(heading_terms)),
        word_count=len(body.split()), clean_sha256=sha(payload.encode('utf-8')))


def main():
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    require(manifest['figure_id'] == 'adam_smith', 'Manifest figure mismatch')
    require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] == list(SHA.items()),
            'Manifest pins differ from recipe')
    results = {}
    for n in (WN, ES):
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        results[NAME[n]] = strip_source(n, s)
    expected = [f'{name}: {cat}: {k} spans' for name, (_, r) in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(u['unit_id'], u['date']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c['date']) for c in manifest['chronology']['units']] == chronology, 'Manifest chronology differs')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode('utf-8'))
        print(f'{name}: raw {r["source_sha256"][:12]}…; units {len(r["units"])}; words {r["word_count"]}; '
              f'ledger {r["ledger_counts"]}; conservation diff {r["conservation"]["difference"]}/'
              f'{r["conservation"]["whole_source_difference"]}; brackets {r["bracket_inventory"]}; '
              f'clean {r["clean_sha256"]}')
    (BASE / 'data/strip_report.json').write_bytes(
        (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


if __name__ == '__main__':
    main()
