"""Verify Kant's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/immanuel_kant/acquire.py

Reads data/raw/pg{4280,52821,5682,5683,5684,48433,50922,46060}.txt (fetched by hand with fetch.sh), writes
data/clean/<name>.txt and data/strip_report.json.

pg4280  Critique of Pure Reason (Meiklejohn): both prefaces, the Introduction, the Doctrine of Elements and
        the Doctrine of Method; the title block and contents stripped.
pg52821 Prolegomena (Carus, 3rd ed. 1912): Kant's Introduction through the Appendix; the publishers' preface,
        every {n} note and the editor's English renderings of two Latin lines stripped.
pg5682  Fundamental Principles of the Metaphysic of Morals (Abbott): Preface, Sections I-III, Concluding Remark.
pg5683  Critique of Practical Reason (Abbott): Preface, Introduction, Parts I-II, Conclusion.
pg5684  Metaphysical Elements of Ethics (Abbott): the Preface and the Introduction only; "On Conscience" stripped.
pg48433 Critique of Judgement (Bernard, 2nd ed. 1914): Preface, Introduction, Parts I-II, General Remark on
        Teleology; the editor's matter, the endnotes and the publishers' lists stripped.
pg50922 Perpetual Peace (Campbell Smith): Kant's text from its title through Appendix II; Latta's preface, the
        translator's introduction, every note and the index stripped.
pg46060 Of the Injustice of Counterfeiting Books (1798 translation): the whole essay.

Every span is located by an audited literal context (`unique` within a stated region), or found by shape and
pinned by count; never by line number. Headings are stripped and carried in unit titles and locators; run-in
titles below a unit are kept as the first line of their section, joined to its text by one line break; Kant's
own labels and word tables are kept as printed (Rule 3; the brief's settlement).

Two passes, written separately: the strip pass builds the ledger; the region pass finds every region of text
that is not Kant's from its own landmarks and shapes and never reads the ledger. The kit's leak guard (G1) and
site-exactness guard (G2) compare them.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import (Ledger, balanced, complement, contamination, join_guard, leak_guard, nc,  # noqa: E402
                              numeric_guard, site_exact, unique)

BASE = Path('corpora/immanuel_kant')
CPR, PRO, GW, CPRR, MEE, CJ, PP, CB = 4280, 52821, 5682, 5683, 5684, 48433, 50922, 46060
ORDER = (CPR, PRO, GW, CPRR, MEE, CJ, PP, CB)
SHA = {CPR: '9e44b1bc6042da4aeb669d4f3f585037a5488a2908e7ec225f9431c43f6720fc',
       PRO: '8f3f0e6fe4a86918d2d734245d0f186ac3db4d2bda6260a845583a95652f9355',
       GW: 'a4dfea90e9dc394871bcae6069025d16b3990f83ed5f17b5a00eef0651e84758',
       CPRR: '09794f0a1f60e4e5d2a0c286b8f9f8bc65290d901d91f8596f9fb75b812dde96',
       MEE: '4b4b45e8b6f50ff372539e967c3ab76ad9b1a9ffcc3735b2f92bfe2fd23a9330',
       CJ: '8d20df25db82ec09363944c9ab0ecc396de5d478d30da2f9643d9272bd7227e3',
       PP: '832e24a28acf492d90c0e13d5f3dff9f540a6aefdfc1514f7340b03451f5babb',
       CB: 'de37839f70ec105369cc4d6dcf425b6e9f3a0c92dcbae11788c2ab478f4a669d'}
BYTES = {CPR: 1315283, PRO: 316087, GW: 199747, CPRR: 397584, MEE: 99544, CJ: 845337, PP: 349820, CB: 41702}
NAME = {CPR: 'critique_of_pure_reason', PRO: 'prolegomena', GW: 'groundwork', CPRR: 'critique_of_practical_reason',
        MEE: 'elements_of_ethics', CJ: 'critique_of_judgement', PP: 'perpetual_peace', CB: 'counterfeiting'}
TRANSLATOR = {CPR: 'J. M. D. Meiklejohn', PRO: 'Paul Carus (revision)', GW: 'T. K. Abbott', CPRR: 'T. K. Abbott',
              MEE: 'T. K. Abbott', CJ: 'J. H. Bernard', PP: 'M. Campbell Smith', CB: 'anonymous (1798)'}
W = {CPR: 'Critique of Pure Reason', PRO: 'Prolegomena to Any Future Metaphysics',
     GW: 'Fundamental Principles of the Metaphysic of Morals', CPRR: 'Critique of Practical Reason',
     MEE: 'The Metaphysical Elements of Ethics', CJ: 'Critique of Judgement', PP: 'Perpetual Peace',
     CB: 'Of the Injustice of Counterfeiting Books'}
BASIS = {
    'cpr': 'First published 1781; tr. J. M. D. Meiklejohn from the second edition (1787).',
    'cpr-a': 'First published 1781 in the first edition, which the second edition (1787) does not contain; tr. '
             'J. M. D. Meiklejohn, who prints it with his translation of the 1787 text.',
    'cpr-b': 'First published in the second edition, 1787; tr. J. M. D. Meiklejohn.',
    'cpr-intro': 'First published 1781, revised in 1787; tr. J. M. D. Meiklejohn from the second edition.',
    'cpr-deduction': 'The Transcendental Deduction as the second edition (1787) gives it; tr. J. M. D. Meiklejohn.',
    'cpr-paralogisms': 'The Paralogisms as the second edition (1787) gives them; tr. J. M. D. Meiklejohn.',
    'pro': 'First published 1783; tr. Paul Carus, revised, Open Court, 3rd ed. 1912.',
    'gw': 'First published 1785; tr. T. K. Abbott.',
    'cprr': 'First published 1788; tr. T. K. Abbott.',
    'mee': 'First published 1797 (the Preface and the Introduction only); tr. T. K. Abbott.',
    'cj': 'First published 1790; tr. J. H. Bernard, 2nd ed., Macmillan, 1914.',
    'pp': 'First published 1795; tr. M. Campbell Smith, Allen & Unwin (1903; 3rd impr. 1917).',
    'pp-supp2': 'Printed here as in the 1795 text; this edition does not say whether the Second Supplement was '
                'added in the second edition of 1796 (PENDING); tr. M. Campbell Smith.',
    'cb': 'First published 1785; an anonymous English translation from Richardson\'s Essays and Treatises, 1798, '
          'with the e-text preparer\'s changes.'}

# ───────────────────────── Units ─────────────────────────
# (unit id, title after the work's name, locator after the work's name and year, date, basis key, the heading
# paragraphs that open it, exactly as printed). The headings are consecutive, separated only by whitespace.
U = {
    CPR: [
        ('ik-cpr-preface-1', 'Preface to the First Edition', '1781', 'cpr-a', ['PREFACE TO THE FIRST EDITION 1781']),
        ('ik-cpr-preface-2', 'Preface to the Second Edition', '1787', 'cpr-b', ['PREFACE TO THE SECOND EDITION 1787']),
        ('ik-cpr-introduction', 'Introduction', '1781', 'cpr-intro', ['Introduction']),
        ('ik-cpr-aesthetic', 'Transcendental Doctrine of Elements, Pt. I, Transcendental Æsthetic', '1781', 'cpr',
         ['I. TRANSCENDENTAL DOCTRINE OF ELEMENTS.', 'FIRST PART. TRANSCENDENTAL ÆSTHETIC.']),
        ('ik-cpr-logic', 'Pt. II, Transcendental Logic, Introduction', '1781', 'cpr',
         ['Second Part—TRANSCENDENTAL LOGIC', 'INTRODUCTION. Idea of a Transcendental Logic.']),
        ('ik-cpr-analytic', 'Transcendental Logic, Div. I, Transcendental Analytic', '1781', 'cpr',
         ['FIRST DIVISION. TRANSCENDENTAL LOGIC. TRANSCENDENTAL ANALYTIC.']),
        ('ik-cpr-analytic-b1', 'Transcendental Analytic, Bk. I, Analytic of Conceptions', '1781', 'cpr',
         ['BOOK I. Analytic of Conceptions.']),
        ('ik-cpr-analytic-b1c1', 'Transcendental Analytic, Bk. I, Ch. I, Of the Transcendental Clue', '1781', 'cpr',
         ['Chapter I. Of the Transcendental Clue to the Discovery of all Pure\nConceptions of the Understanding']),
        ('ik-cpr-analytic-b1c2', 'Transcendental Analytic, Bk. I, Ch. II, Of the Deduction of the Pure Conceptions',
         '1787', 'cpr-deduction',
         ['Chapter II. Of the Deduction of the Pure Conceptions of the\nUnderstanding']),
        ('ik-cpr-analytic-b2', 'Transcendental Analytic, Bk. II, Analytic of Principles', '1781', 'cpr',
         ['BOOK II. Analytic of Principles']),
        ('ik-cpr-analytic-b2-intro', 'Transcendental Analytic, Bk. II, Introduction', '1781', 'cpr',
         ['INTRODUCTION. Of the Transcendental Faculty of judgement in General']),
        ('ik-cpr-analytic-b2c1', 'Transcendental Analytic, Bk. II, Ch. I, Of the Schematism', '1781', 'cpr',
         ['TRANSCENDENTAL DOCTRINE OF THE FACULTY OF JUDGEMENT OR, ANALYTIC OF\nPRINCIPLES',
          'Chapter I. Of the Schematism at of the Pure Conceptions of the\nUnderstanding']),
        ('ik-cpr-analytic-b2c2', 'Transcendental Analytic, Bk. II, Ch. II, System of all Principles', '1781', 'cpr',
         ['Chapter II. System of all Principles of the Pure Understanding']),
        ('ik-cpr-analytic-b2c3', 'Transcendental Analytic, Bk. II, Ch. III, Phenomena and Noumena', '1781', 'cpr',
         ['Chapter III Of the Ground of the Division of all Objects into Phenomena\nand Noumena']),
        ('ik-cpr-amphiboly', 'Transcendental Analytic, Appendix, Of the Amphiboly of the Conceptions of Reflection',
         '1781', 'cpr',
         ['APPENDIX', 'Of the Equivocal Nature or Amphiboly of the Conceptions of Reflection\nfrom the Confusion of '
                      'the Transcendental with the Empirical use of the\nUnderstanding.']),
        ('ik-cpr-dialectic', 'Transcendental Logic, Div. II, Transcendental Dialectic, Introduction', '1781', 'cpr',
         ['SECOND DIVISION—TRANSCENDENTAL LOGIC', 'TRANSCENDENTAL DIALECTIC.\nINTRODUCTION.']),
        ('ik-cpr-dialectic-b1', 'Transcendental Dialectic, Bk. I, Of the Conceptions of Pure Reason', '1781', 'cpr',
         ['TRANSCENDENTAL DIALECTIC—BOOK I—OF THE CONCEPTIONS OF PURE REASON.']),
        ('ik-cpr-dialectic-b2', 'Transcendental Dialectic, Bk. II, Of the Dialectical Procedure of Pure Reason',
         '1781', 'cpr', ['TRANSCENDENTAL DIALECTIC—BOOK II—OF THE DIALECTICAL PROCEDURE OF PURE\nREASON']),
        ('ik-cpr-dialectic-b2c1', 'Transcendental Dialectic, Bk. II, Ch. I, Of the Paralogisms of Pure Reason',
         '1787', 'cpr-paralogisms', ['Chapter I. Of the Paralogisms of Pure Reason']),
        ('ik-cpr-dialectic-b2c2', 'Transcendental Dialectic, Bk. II, Ch. II, The Antinomy of Pure Reason', '1781',
         'cpr', ['Chapter II. The Antinomy of Pure Reason']),
        ('ik-cpr-dialectic-b2c3', 'Transcendental Dialectic, Bk. II, Ch. III, The Ideal of Pure Reason', '1781',
         'cpr', ['Chapter III. The Ideal of Pure Reason']),
        ('ik-cpr-dialectic-appendix', 'Transcendental Dialectic, Appendix, Of the Regulative Employment of the Ideas',
         '1781', 'cpr', ['APPENDIX. Of the Regulative Employment of the Ideas of Pure Reason']),
        ('ik-cpr-method', 'Transcendental Doctrine of Method', '1781', 'cpr', ['II. Transcendental Doctrine of Method']),
        ('ik-cpr-method-c1', 'Transcendental Doctrine of Method, Ch. I, The Discipline of Pure Reason', '1781', 'cpr',
         ['Chapter I. The Discipline of Pure Reason']),
        ('ik-cpr-method-c2', 'Transcendental Doctrine of Method, Ch. II, The Canon of Pure Reason', '1781', 'cpr',
         ['Chapter II. The Canon of Pure Reason']),
        ('ik-cpr-method-c3', 'Transcendental Doctrine of Method, Ch. III, The Architectonic of Pure Reason', '1781',
         'cpr', ['Chapter III. The Architectonic of Pure Reason']),
        ('ik-cpr-method-c4', 'Transcendental Doctrine of Method, Ch. IV, The History of Pure Reason', '1781', 'cpr',
         ['Chapter IV. The History of Pure Reason'])],
    PRO: [
        ('ik-pro-introduction', 'Introduction', '1783', 'pro', ['INTRODUCTION.']),
        ('ik-pro-preamble', 'Preamble', '1783', 'pro',
         ['PROLEGOMENA.', 'PREAMBLE ON THE PECULIARITIES OF ALL METAPHYSICAL COGNITION.']),
        ('ik-pro-part1', 'First Part of the Transcendental Problem', '1783', 'pro',
         ['FIRST PART OF THE TRANSCENDENTAL PROBLEM.', 'HOW IS PURE MATHEMATICS POSSIBLE?']),
        ('ik-pro-part2', 'Second Part of the Transcendental Problem', '1783', 'pro',
         ['SECOND PART OF THE TRANSCENDENTAL PROBLEM.', 'HOW IS THE SCIENCE OF NATURE POSSIBLE?']),
        ('ik-pro-part2-appendix', 'Appendix to the Pure Science of Nature', '1783', 'pro',
         ['APPENDIX TO THE PURE SCIENCE OF NATURE.']),
        ('ik-pro-part3', 'Third Part of the Main Transcendental Problem', '1783', 'pro',
         ['THIRD PART OF THE MAIN TRANSCENDENTAL PROBLEM.', 'HOW IS METAPHYSICS IN GENERAL POSSIBLE?']),
        ('ik-pro-scholia', 'Scholia', '1783', 'pro',
         ['SCHOLIA.', 'SOLUTION OF THE GENERAL QUESTION OF THE PROLEGOMENA, "HOW IS\nMETAPHYSICS POSSIBLE AS A '
                      'SCIENCE?"']),
        ('ik-pro-appendix', 'Appendix', '1783', 'pro',
         ['APPENDIX.', 'ON WHAT CAN BE DONE TO MAKE METAPHYSICS ACTUAL AS A SCIENCE.'])],
    GW: [
        ('ik-gw-preface', 'Preface', '1785', 'gw', ['PREFACE']),
        ('ik-gw-s1', 'First Section', '1785', 'gw',
         ['FIRST SECTION', 'TRANSITION FROM THE COMMON RATIONAL KNOWLEDGE', 'OF MORALITY TO THE PHILOSOPHICAL']),
        ('ik-gw-s2', 'Second Section', '1785', 'gw',
         ['SECOND SECTION', 'TRANSITION FROM POPULAR MORAL PHILOSOPHY', 'TO THE METAPHYSIC OF MORALS']),
        ('ik-gw-s3', 'Third Section', '1785', 'gw',
         ['THIRD SECTION', 'TRANSITION FROM THE METAPHYSIC OF MORALS TO THE', 'CRITIQUE OF PURE PRACTICAL REASON']),
        ('ik-gw-concluding', 'Concluding Remark', '1785', 'gw', ['Concluding Remark'])],
    CPRR: [
        ('ik-cprr-preface', 'Preface', '1788', 'cprr', ['PREFACE.']),
        ('ik-cprr-introduction', 'Introduction', '1788', 'cprr',
         ['INTRODUCTION', 'INTRODUCTION.', 'Of the Idea of a Critique of Practical Reason.']),
        ('ik-cprr-p1b1c1', 'Pt. I, Bk. I, Ch. I, Of the Principles of Pure Practical Reason', '1788', 'cprr',
         ['FIRST PART.', 'ELEMENTS OF PURE PRACTICAL REASON.', 'BOOK I. The Analytic of Pure Practical Reason.',
          'CHAPTER I. Of the Principles of Pure Practical Reason.']),
        ('ik-cprr-p1b1c2', 'Pt. I, Bk. I, Ch. II, Of the Concept of an Object of Pure Practical Reason', '1788',
         'cprr', ['CHAPTER II. Of the Concept of an Object of Pure Practical Reason.']),
        ('ik-cprr-p1b1c3', 'Pt. I, Bk. I, Ch. III, Of the Motives of Pure Practical Reason', '1788', 'cprr',
         ['CHAPTER III. Of the Motives of Pure Practical Reason.']),
        ('ik-cprr-p1b2c1', 'Pt. I, Bk. II, Ch. I, Of a Dialectic of Pure Practical Reason Generally', '1788', 'cprr',
         ['BOOK II. Dialectic of Pure Practical Reason.',
          'CHAPTER I. Of a Dialectic of Pure Practical Reason Generally.']),
        ('ik-cprr-p1b2c2', 'Pt. I, Bk. II, Ch. II, Of the Dialectic of Pure Reason in defining the Summum Bonum',
         '1788', 'cprr',
         ['CHAPTER II. Of the Dialectic of Pure Reason in defining the', 'Conception of the "Summum Bonum".']),
        ('ik-cprr-p2', 'Pt. II, Methodology of Pure Practical Reason', '1788', 'cprr',
         ['SECOND PART.', 'Methodology of Pure Practical Reason.']),
        ('ik-cprr-conclusion', 'Conclusion', '1788', 'cprr', ['CONCLUSION.'])],
    MEE: [
        ('ik-mee-preface', 'Preface', '1797', 'mee', ['PREFACE']),
        ('ik-mee-introduction', 'Introduction', '1797', 'mee',
         ['INTRODUCTION', 'INTRODUCTION TO THE METAPHYSICAL ELEMENTS OF ETHICS'])],
    CJ: [
        ('ik-cj-preface', 'Preface', '1790', 'cj', ['PREFACE']),
        ('ik-cj-introduction', 'Introduction', '1790', 'cj', ['INTRODUCTION']),
        ('ik-cj-p1-m1', 'Pt. I, Div. I, Bk. I, First Moment', '1790', 'cj',
         ['THE CRITIQUE OF JUDGEMENT', 'PART I', 'CRITIQUE OF THE AESTHETICAL JUDGEMENT', 'FIRST DIVISION',
          'ANALYTIC OF THE AESTHETICAL JUDGEMENT', 'FIRST BOOK', 'ANALYTIC OF THE BEAUTIFUL', 'FIRST MOMENT',
          'OF THE JUDGEMENT OF TASTE[12] ACCORDING TO QUALITY']),
        ('ik-cj-p1-m2', 'Pt. I, Div. I, Bk. I, Second Moment', '1790', 'cj',
         ['SECOND MOMENT', 'OF THE JUDGEMENT OF TASTE, VIZ. ACCORDING TO QUANTITY']),
        ('ik-cj-p1-m3', 'Pt. I, Div. I, Bk. I, Third Moment', '1790', 'cj',
         ['THIRD MOMENT', 'OF JUDGEMENTS OF TASTE, ACCORDING TO THE RELATION OF THE PURPOSES WHICH\nARE BROUGHT '
                          'INTO CONSIDERATION THEREIN.']),
        ('ik-cj-p1-m4', 'Pt. I, Div. I, Bk. I, Fourth Moment', '1790', 'cj',
         ['FOURTH MOMENT', 'OF THE JUDGEMENT OF TASTE, ACCORDING TO THE MODALITY OF THE\nSATISFACTION IN THE OBJECT']),
        ('ik-cj-p1-remark1', 'Pt. I, Div. I, Bk. I, General Remark on the First Section of the Analytic', '1790',
         'cj', ['GENERAL REMARK ON THE FIRST SECTION OF THE ANALYTIC']),
        ('ik-cj-p1-b2', 'Pt. I, Div. I, Bk. II, Analytic of the Sublime', '1790', 'cj',
         ['SECOND BOOK', 'ANALYTIC OF THE SUBLIME']),
        ('ik-cj-p1-b2a', 'Pt. I, Div. I, Bk. II, A, Of the Mathematically Sublime', '1790', 'cj',
         ['A.--OF THE MATHEMATICALLY SUBLIME']),
        ('ik-cj-p1-b2b', 'Pt. I, Div. I, Bk. II, B, Of the Dynamically Sublime in Nature', '1790', 'cj',
         ['B.--OF THE DYNAMICALLY SUBLIME IN NATURE']),
        ('ik-cj-p1-remark2', 'Pt. I, Div. I, Bk. II, General Remark upon the Exposition of the Aesthetical '
                             'Reflective Judgement', '1790', 'cj',
         ['GENERAL REMARK UPON THE EXPOSITION OF THE AESTHETICAL REFLECTIVE\nJUDGEMENT']),
        ('ik-cj-p1-deduction', 'Pt. I, Div. I, Deduction of Pure Aesthetical Judgements', '1790', 'cj',
         ['The remaining part of the Analytic of the Aesthetical Judgement\ncontains first the',
          'DEDUCTION OF [PURE[64]] AESTHETICAL JUDGEMENTS']),
        ('ik-cj-p1-d2', 'Pt. I, Div. II, Dialectic of the Aesthetical Judgement', '1790', 'cj',
         ['SECOND DIVISION', 'DIALECTIC OF THE AESTHETICAL JUDGEMENT']),
        ('ik-cj-p1-appendix', 'Pt. I, Appendix', '1790', 'cj', ['APPENDIX']),
        ('ik-cj-p2', 'Pt. II, Critique of the Teleological Judgement', '1790', 'cj',
         ['THE CRITIQUE OF JUDGEMENT', 'PART II', 'CRITIQUE OF THE TELEOLOGICAL JUDGEMENT']),
        ('ik-cj-p2-d1', 'Pt. II, Div. I, Analytic of the Teleological Judgement', '1790', 'cj',
         ['FIRST DIVISION', 'ANALYTIC OF THE TELEOLOGICAL JUDGEMENT']),
        ('ik-cj-p2-d2', 'Pt. II, Div. II, Dialectic of the Teleological Judgement', '1790', 'cj',
         ['SECOND DIVISION', 'DIALECTIC OF THE TELEOLOGICAL JUDGEMENT']),
        ('ik-cj-p2-methodology', 'Pt. II, Methodology of the Teleological Judgement', '1790', 'cj',
         ['METHODOLOGY OF THE TELEOLOGICAL JUDGEMENT.[119]']),
        ('ik-cj-teleology-remark', 'General Remark on Teleology', '1790', 'cj', ['_General remark on Teleology_'])],
    PP: [
        ('ik-pp-opening', None, '1795', 'pp', ['“PERPETUAL PEACE”[108]']),
        ('ik-pp-s1', 'First Section, the Preliminary Articles', '1795', 'pp',
         ['_FIRST SECTION_', 'CONTAINING THE PRELIMINARY ARTICLES OF PERPETUAL PEACE BETWEEN STATES']),
        ('ik-pp-s2', 'Second Section, the Definitive Articles', '1795', 'pp',
         ['_SECOND SECTION_', 'CONTAINING THE DEFINITIVE ARTICLES OF A PERPETUAL PEACE BETWEEN STATES']),
        ('ik-pp-supplement1', 'First Supplement, Concerning the Guarantee of Perpetual Peace', '1795', 'pp',
         ['FIRST SUPPLEMENT', 'CONCERNING THE GUARANTEE OF PERPETUAL PEACE']),
        ('ik-pp-supplement2', 'Second Supplement, A Secret Article for Perpetual Peace', '1795', 'pp-supp2',
         ['SECOND SUPPLEMENT', 'A SECRET ARTICLE FOR PERPETUAL PEACE']),
        ('ik-pp-appendix1', 'Appendix I, On the Disagreement between Morals and Politics', '1795', 'pp',
         ['APPENDIX I', 'ON THE DISAGREEMENT BETWEEN MORALS AND POLITICS WITH REFERENCE TO\nPERPETUAL PEACE']),
        ('ik-pp-appendix2', 'Appendix II, Concerning the Harmony of Politics with Morals', '1795', 'pp',
         ['APPENDIX II', 'CONCERNING THE HARMONY OF POLITICS WITH MORALS ACCORDING TO THE\nTRANSCENDENTAL IDEA OF '
                         'PUBLIC RIGHT'])],
    CB: [('ik-cb', None, '1785', 'cb',
          ['Of The Injustice of Counterfeiting Books'])],
}
TOTAL_UNITS = {CPR: 27, PRO: 8, GW: 5, CPRR: 9, MEE: 2, CJ: 19, PP: 7, CB: 1}

# ───────────────────────── Literal strips ─────────────────────────
# (category, start literal, end literal, next landmark). The strip pass takes the span from the start literal to
# the end of the end literal (the start unique in the envelope, the end unique from the start on). The region
# pass, separately, takes each region from the same start to its next landmark (None: the envelope's end), less
# the whitespace before it; the two must agree (G2).
LITERALS = {
    CPR: [('title_block', '[Illustration]', 'Translated by J. M. D. Meiklejohn', 'Contents\n'),
          ('contents', 'Contents\n', ' Chapter IV. The History of Pure Reason.', 'PREFACE TO THE FIRST EDITION 1781')],
    PRO: [('title_block', "KANT'S PROLEGOMENA", '1902.', "[Transcriber's note:"),
          ('transcriber_note', "[Transcriber's note:", 'omitted from this etext. ** ]', 'Contents\n'),
          ('contents', 'Contents\n', '    ON WHAT CAN BE DONE TO MAKE METAPHYSICS ACTUAL AS A SCIENCE.',
           "PUBLISHERS' PREFACE.\n\nKant's Prolegomena,"),
          ('publishers_preface', "PUBLISHERS' PREFACE.\n\nKant's Prolegomena,", 'P.C.', 'INTRODUCTION.\n\nThese Prolegomena'),
          # The editor's English renderings of two Latin lines Kant gives in Latin only (Rule 1).
          ('translation_gloss', '"Bees are defending', 'those indolent\ncreatures."', 'PROLEGOMENA.\n'),
          ('translation_gloss', '"To all that which thou provest me thus', 'I refuse to give credence."',
           'The answer to this question, though indispensable')],
    GW: [('title_block', '1785\n', 'translated by Thomas Kingsmill Abbott', 'PREFACE\n'),
         ('end_mark', 'THE END', 'THE END', None)],
    CPRR: [('title_block', 'Produced by Matthew Stapleton', 'translated by Thomas Kingsmill Abbott', 'PREFACE.\n'),
           ('end_mark', 'THE END', 'THE END', "End of Project Gutenberg's"),
           ('end_line', "End of Project Gutenberg's", "The Critique of Practical Reason, by Immanuel Kant", None)],
    MEE: [('title_block', 'Produced by Matthew Stapleton.', 'translated by Thomas Kingsmill Abbott', 'PREFACE\n'),
          # "On Conscience", a fragment from the Elements, not a whole work (Rule 11), with its anchor.
          ('fragment', 'ON_CONSCIENCE', 'every moral self-consciousness.', 'THE END'),
          ('end_mark', 'THE END', 'THE END', None)],
    CJ: [('transcriber_note', "Transcriber's note: Boldface", 'found at the end of this eBook.', 'KANT’S\n'),
         ('title_block', 'KANT’S\n', '_Second Edition 1914_', 'CONTENTS\n'),
         ('contents', 'CONTENTS\n', '_General remark_ on Teleology                                      414',
          'EDITOR’S INTRODUCTION\n'),
         ('editors_introduction', 'EDITOR’S INTRODUCTION\n', '_May 24, 1892_.',
          '*       *       *       *       *\n\nMore than twenty-one years'),
         ('editors_note_1914', '*       *       *       *       *\n\nMore than twenty-one years', '_January 6, 1914_.',
          'GLOSSARY OF KANT’S'),
         ('glossary', 'GLOSSARY OF KANT’S', 'Zweckverbindung; _purposive combination_, etc.', 'PREFACE\n'),
         ('end_mark', 'THE END', 'THE END', '_Printed by_'),
         ('printer_line', '_Printed by_', 'R. & R. CLARK, LIMITED, _Edinburgh_.', 'WORKS ON PHILOSOPHY\n\n\nBy IMMANUEL'),
         ('publishers_list', 'WORKS ON PHILOSOPHY\n\n\nBy IMMANUEL', 'LOSSKIJ. 7s. 6d. net.\n\nLONDON: MACMILLAN AND CO., LTD.',
          'WORKS ON PHILOSOPHY\n\n\nTHE SCHOOLS'),
         ('publishers_list', 'WORKS ON PHILOSOPHY\n\n\nTHE SCHOOLS', '[_In the Press._\n\n\nLONDON: MACMILLAN AND CO., LTD.',
          'FOOTNOTES:'),
         ('endnotes', 'FOOTNOTES:', 'far more interest than mere theoretical observation can bring about.',
          'Transcriber’s Notes'),
         ('transcriber_note', 'Transcriber’s Notes', 'hoion thêriôn te morphas tôn atimotatôn kai nekrôn.',
          "End of Project Gutenberg's"),
         ('end_line', "End of Project Gutenberg's", "Kant's Critique of Judgement, by Immanuel Kant", None)],
    PP: [('transcriber_note', 'TRANSCRIBER’S NOTE', 'have been silently corrected.', 'PERPETUAL PEACE\n\n\n[Illustration]'),
         ('title_block', 'PERPETUAL PEACE\n\n\n[Illustration]', '[Illustration]', '“For I dipt'),
         ('epigraph', '“For I dipt', 'TENNYSON: _Locksley Hall_.', 'PERPETUAL PEACE\n  A PHILOSOPHICAL ESSAY'),
         ('title_block', 'PERPETUAL PEACE\n  A PHILOSOPHICAL ESSAY', '_Third       ”      February 1917_', 'PREFACE\n'),
         ('latta_preface', 'PREFACE\n', '_University of Glasgow_, May 1903.', 'CONTENTS\n'),
         ('contents', 'CONTENTS\n', 'INDEX                                                          197',
          'TRANSLATOR’S INTRODUCTION\n'),
         ('translators_introduction', 'TRANSLATOR’S INTRODUCTION\n', 'we must keep it before us as an ideal.',
          'TRANSLATION[107]'),
         ('translation_heading', 'TRANSLATION[107]', 'TRANSLATION[107]', '“PERPETUAL PEACE”[108]'),
         ('index', 'INDEX\n', 'Zwingli, Huldreich, 19.', '_Printed in Great Britain by_'),
         ('printer_line', '_Printed in Great Britain by_', 'WOKING AND LONDON', None)],
    CB: [('title_block', 'Of The Injustice of Counterfeiting Books\n\nby Immanuel Kant', 'Books\n\nby Immanuel Kant',
          '[Transcriber note:'),
         ('transcriber_note', '[Transcriber note:', 'public domain.]', '*************'),
         ('separator', '*************', '*************', 'Of The Injustice of Counterfeiting Books\n\nThose who')],
}

# ───────────────────────── Notes and marks, by shape ─────────────────────────
# Every note is stripped, the author's own included, marker and body (Rule 2). Markers inside a stripped heading
# or inside another stripped piece go with it.
NOTE_MARKER_SHAPE = {
    CPR: re.compile(r'\[\d+\]'), PRO: re.compile(r'\{\d+\}'), CJ: re.compile(r'\[\d+\]'),
    PP: re.compile(r'\[(?:\d+|[A-C])\]'), CB: re.compile(r'\*{1,4}'),
    GW: re.compile(r'\*'), CPRR: re.compile(r'\*(?:\(2\))?'), MEE: re.compile(r'\*')}
# Abbott's note bodies are single paragraphs, except where the body runs on into lines it quotes: the exact
# end of each such body (Haller's lines in the Elements of Ethics).
ABBOTT_BODY_EXTENDS = {MEE: [('* So that one might vary two well-known lines of Haller thus:',
                              'Better than angels void of will.')]}
PARAGRAPH_MARK = re.compile(r'\{[A-Z0-9_|]+ \^paragraph \d+\}')
ANCHOR = re.compile(r'(?:SEC_\d|BOOK_\d\|CHAPTER_\d|PART_\d\|[A-Z]+)')
ASTERISK_ROW = re.compile(r'\*(?:[ \t]+\*){4}')
OUTLINE_DIGIT = re.compile(r'[123]')
BOLD_MARK = re.compile(r'=')
SEPARATOR = re.compile(r'\*{13}')
END_MARK = re.compile(r'THE END')
MARK_SHAPES = {'note_marker': None, 'paragraph_mark': PARAGRAPH_MARK, 'anchor': ANCHOR,
               'asterisk_row': ASTERISK_ROW, 'outline_digit': OUTLINE_DIGIT, 'bold_mark': BOLD_MARK,
               'separator': SEPARATOR, 'end_mark': END_MARK}

# ───────────────────────── Heading shapes (the region pass's own net) ─────────────────────────
# Each pattern fullmatches a stripped heading paragraph (whitespace flattened) and nothing else outside the
# literal strips: a heading the unit list misses, or one it lists that this net does not find, is a count error.
HEADING_NET = {
    CPR: re.compile(r'PREFACE TO THE (?:FIRST|SECOND) EDITION \d{4}|Introduction|I\. TRANSCENDENTAL DOCTRINE OF '
                    r'ELEMENTS\.|(?:FIRST PART\. |Second Part—)TRANSCENDENTAL (?:ÆSTHETIC\.|LOGIC)|INTRODUCTION\. '
                    r'(?:Idea|Of) .*|(?:FIRST|SECOND) DIVISION[.—] ?TRANSCENDENTAL LOGIC.*|BOOK I+\. Analytic.*|'
                    r'Chapter [IV]+\.? (?:Of|The|System) .*|TRANSCENDENTAL DOCTRINE OF THE FACULTY .*|APPENDIX|'
                    r'Of the Equivocal Nature .*|TRANSCENDENTAL DIALECTIC.*|APPENDIX\. Of .*|'
                    r'II\. Transcendental Doctrine of Method'),
    PRO: re.compile(r'INTRODUCTION\.|PROLEGOMENA\.|PREAMBLE ON .*|(?:FIRST|SECOND|THIRD) PART OF THE .*|'
                    r'HOW IS .*\?|APPENDIX(?: TO THE PURE SCIENCE OF NATURE)?\.|SCHOLIA\.|SOLUTION OF THE GENERAL .*|'
                    r'ON WHAT CAN BE DONE .*'),
    GW: re.compile(r'PREFACE|(?:FIRST|SECOND|THIRD) SECTION|TRANSITION FROM .*|OF MORALITY TO THE PHILOSOPHICAL|'
                   r'TO THE METAPHYSIC OF MORALS|CRITIQUE OF PURE PRACTICAL REASON|Concluding Remark'),
    CPRR: re.compile(r'PREFACE\.|INTRODUCTION\.?|Of the Idea of a Critique of Practical Reason\.|(?:FIRST|SECOND) '
                     r'PART\.|ELEMENTS OF PURE PRACTICAL REASON\.|BOOK I+\. .*|CHAPTER I+\. .*|Methodology of Pure '
                     r'Practical Reason\.|Conception of the "Summum Bonum"\.|CONCLUSION\.'),
    MEE: re.compile(r'PREFACE|INTRODUCTION|INTRODUCTION TO THE METAPHYSICAL ELEMENTS OF ETHICS'),
    CJ: re.compile(r'PREFACE|INTRODUCTION|THE CRITIQUE OF JUDGEMENT|PART I+|CRITIQUE OF THE (?:AESTHETICAL|'
                   r'TELEOLOGICAL) JUDGEMENT|(?:FIRST|SECOND) (?:DIVISION|BOOK)|(?:ANALYTIC|DIALECTIC) OF THE .*|'
                   r'(?:FIRST|SECOND|THIRD|FOURTH) MOMENT|OF (?:THE JUDGEMENT|JUDGEMENTS) OF TASTE.*|'
                   r'GENERAL REMARK (?:ON|UPON) THE .*|[AB]\.--OF THE .*SUBLIME.*|The remaining part of the .*|'
                   r'DEDUCTION OF .*|APPENDIX|METHODOLOGY OF THE .*|_General remark on Teleology_'),
    PP: re.compile(r'“PERPETUAL PEACE”\[108\]|_(?:FIRST|SECOND) SECTION_|CONTAINING THE .*|(?:FIRST|SECOND) '
                   r'SUPPLEMENT|CONCERNING THE .*|A SECRET ARTICLE .*|APPENDIX I+|ON THE DISAGREEMENT .*'),
    CB: re.compile(r'Of The Injustice of Counterfeiting Books'),
}

# ───────────────────────── Kept structure ─────────────────────────
# Run-in titles (Rule 3, owner 2026-12-12): every numbered or titled section below a unit, as printed, whitespace
# flattened. Each is found exactly once as a whole kept paragraph of its unit; consecutive titles become one line;
# the line is joined to its section's first paragraph by one line break. Kant's own labels (the brief's settlement:
# THESIS, PROOF, ANTITHESIS, OBSERVATIONS, REMARK, PROBLEM, THEOREM, COROLLARY, DEFINITION and their kind) stay as
# printed paragraphs. Word tables and schemata are kept as printed, from their first line to their last.
# TITLES, LABELS and KEPT_SHORT: generated once from the net's output and reviewed by hand (see the settlement file);
# each list holds every such paragraph of its unit, with its multiplicity.
TABLES = {       # unit id: [(first lines, last lines)] of each word table, as printed from its first character
    'ik-cpr-analytic-b1c1': [('1\n                         _Quantity of judgements_', 'Apodeictical'),
                             ('TABLE OF THE CATEGORIES', 'Necessity&mdash;Contingence')],
    'ik-cpr-analytic-b2c2': [('1\n                              Axioms', 'Empirical Thought\n                           in general')],
    'ik-cpr-amphiboly': [('NOTHING\n                        AS', '_nihil negativum_')],
    'ik-cpr-dialectic-b2c1': [('1                          2\n  The Soul is SUBSTANCE',
                               'It is in relation to possible objects in space'),
                              ('1\n                      I think,', 'in every state of my thought.')],
    'ik-cpr-dialectic-b2c2': [('1\n            The absolute Completeness\n                    of the\n                 COMPOSITION',
                               'of what is changeable in a phenomenon.')],
    'ik-pro-part2': [('Logical Table of Judgments.', 'Disjunctive.                  Apodeictical.'),
                     ('Transcendental Table of the Pure Concepts of the Understanding.',
                      'Community.                    Necessity.'),
                     ('Pure Physiological Table of the Universal Principles of the Science of Nature.',
                      'Postulates of Empirical Thinking\n                                       generally.')],
    'ik-pro-part3': [('1.\n\n                           Thesis.\n    The World has',
                      'There is Nothing necessary in the World, but in this Series All is\n                         incidental.')],
    'ik-cprr-p1b1c1': [('Practical Material Principles of Determination taken as the',
                        'Stoics)                   theological Moralists)')],
    'ik-cprr-p1b1c2': [('Table of the Categories of Freedom relatively to the Notions of Good', 'Perfect and imperfect duty.')],
    'ik-mee-introduction': [('The Material Element of the Duty of Virtue', 'The Formal Element of the Duty of Virtue.')],
    'ik-cj-introduction': [('_All the faculties of the mind_', 'Nature.                         Art.                       Freedom.')],
}
TITLES = {
    'ik-cpr-analytic-b1': [
        '§ 2',
    ],
    'ik-cpr-analytic': [
        '§ 1',
    ],
    'ik-cpr-introduction': [
        'I. Of the difference between Pure and Empirical Knowledge',
        'II. The Human Intellect, even in an Unphilosophical State, is in Possession of Certain Cognitions “à priori”.',
        'III. Philosophy stands in need of a Science which shall Determine the Possibility, Principles, and Extent of Human Knowledge “à priori”',
        'IV. Of the Difference Between Analytical and Synthetical Judgements.',
        'V. In all Theoretical Sciences of Reason, Synthetical Judgements “à priori” are contained as Principles.',
        'VI. The Universal Problem of Pure Reason.',
        'VII. Idea and Division of a Particular Science, under the Name of a Critique of Pure Reason.',
    ],
    'ik-cpr-aesthetic': [
        '§ I. Introductory.',
        'SECTION I. Of Space.',
        '§ 2. Metaphysical Exposition of this Conception.',
        '§ 3. Transcendental Exposition of the Conception of Space.',
        '§ 4. Conclusions from the foregoing Conceptions.',
        'SECTION II. Of Time.',
        '§ 5. Metaphysical Exposition of this Conception.',
        '§ 6 Transcendental Exposition of the Conception of Time.',
        '§ 7. Conclusions from the above Conceptions.',
        '§ 8. Elucidation.',
        '§ 9. General Remarks on Transcendental Æsthetic.',
        '§ 10. Conclusion of the Transcendental Æsthetic.',
    ],
    'ik-cpr-logic': [
        'I. Of Logic in General.',
        'II. Of Transcendental Logic.',
        'III. Of the Division of General Logic into Analytic and Dialectic.',
        'IV. Of the Division of Transcendental Logic into Transcendental Analytic and Dialectic.',
    ],
    'ik-cpr-analytic-b1c1': [
        'Introductory § 3',
        'Section I. Of the Logical Use of the Understanding in General § 4',
        'Section II. Of the Logical Function of the Understanding in Judgements § 5',
        'Section III. Of the Pure Conceptions of the Understanding, or Categories § 6',
        '§ 7',
        '§ 8',
    ],
    'ik-cpr-analytic-b1c2': [
        'Section I. Of the Principles of a Transcendental Deduction in general § 9',
        'Transition to the Transcendental Deduction of the Categories § 10',
        'Section II Transcendental Deduction of the pure Conceptions of the Understanding',
        'Of the Possibility of a Conjunction of the manifold representations given by Sense § 11.',
        'Of the Originally Synthetical Unity of Apperception § 12',
        'The Principle of the Synthetical Unity of Apperception is the highest Principle of all exercise of the Understanding § 13',
        'What Objective Unity of Self-consciousness is § 14',
        'The Logical Form of all Judgements consists in the Objective Unity of Apperception of the Conceptions contained therein § 15',
        'All Sensuous Intuitions are subject to the Categories, as Conditions under which alone the manifold Content of them can be united in one Consciousness § 16',
        'Observation § 17',
        'In Cognition, its Application to Objects of Experience is the only legitimate use of the Category § 18',
        '§ 19',
        'Of the Application of the Categories to Objects of the Senses in general § 20',
        '§ 21',
        'Transcendental Deduction of the universally possible employment in experience of the Pure Conceptions of the Understanding § 22',
        'Result of this Deduction of the Conceptions of the Understanding § 23',
        'Short view of the above Deduction.',
    ],
    'ik-cpr-analytic-b2c2': [
        'SYSTEM OF THE PRINCIPLES OF THE PURE UNDERSTANDING',
        'Section I. Of the Supreme Principle of all Analytical Judgements',
        'Section II. Of the Supreme Principle of all Synthetical Judgements',
        'Section III. Systematic Representation of all Synthetical Principles of the Pure Understanding',
        '1. AXIOMS OF INTUITION.',
        '2. ANTICIPATIONS OF PERCEPTION.',
        '3. ANALOGIES OF EXPERIENCE.',
        'A. FIRST ANALOGY.',
        'Principle of the Permanence of Substance.',
        'B. SECOND ANALOGY.',
        'C. THIRD ANALOGY.',
        'Principle of Coexistence, According to the Law of Reciprocity or Community.',
        '4. THE POSTULATES OF EMPIRICAL THOUGHT.',
        'REFUTATION OF IDEALISM.',
        'GENERAL REMARK ON THE SYSTEM OF PRINCIPLES.',
    ],
    'ik-cpr-amphiboly': [
        'REMARK ON THE AMPHIBOLY OF THE CONCEPTIONS OF REFLECTION.',
    ],
    'ik-cpr-dialectic': [
        'I. Of Transcendental Illusory Appearance',
        'II. Of Pure Reason as the Seat of Transcendental Illusory Appearance',
        'A. OF REASON IN GENERAL.',
        'B. OF THE LOGICAL USE OF REASON.',
        'C. OF THE PURE USE OF REASON.',
    ],
    'ik-cpr-dialectic-b1': [
        'Section I—Of Ideas in General',
        'Section II. Of Transcendental Ideas',
        'Section III. System of Transcendental Ideas',
    ],
    'ik-cpr-dialectic-b2c1': [
        'Refutation of the Argument of Mendelssohn for the Substantiality or Permanence of the Soul.',
        'Conclusion of the Solution of the Psychological Paralogism.',
        'GENERAL REMARK',
        'On the Transition from Rational Psychology to Cosmology.',
    ],
    'ik-cpr-dialectic-b2c2': [
        'Section I. System of Cosmological Ideas',
        'Section II. Antithetic of Pure Reason',
        'FIRST CONFLICT OF THE TRANSCENDENTAL IDEAS. THESIS.',
        'OBSERVATIONS ON THE FIRST ANTINOMY. ON THE THESIS.',
        'SECOND CONFLICT OF TRANSCENDENTAL IDEAS. THESIS.',
        'OBSERVATIONS ON THE SECOND ANTINOMY. THESIS.',
        'THIRD CONFLICT OF THE TRANSCENDENTAL IDEAS. THESIS.',
        'OBSERVATIONS ON THE THIRD ANTINOMY. ON THE THESIS.',
        'FOURTH CONFLICT OF THE TRANSCENDENTAL IDEAS. THESIS.',
        'OBSERVATIONS ON THE FOURTH ANTINOMY. ON THE THESIS.',
        'Section III. Of the Interest of Reason in these Self-contradictions',
        'Section IV. Of the necessity imposed upon Pure Reason of presenting a Solution of its Transcendental Problems',
        'Section V. Sceptical Exposition of the Cosmological Problems presented in the four Transcendental Ideas',
        'Section VI. Transcendental Idealism as the Key to the Solution of Pure Cosmological Dialectic',
        'Section VII. Critical Solution of the Cosmological Problem',
        'Section VIII. Regulative Principle of Pure Reason in relation to the Cosmological Ideas',
        'Section IX. Of the Empirical Use of the Regulative Principle of Reason with regard to the Cosmological Ideas',
        'I. Solution of the Cosmological Idea of the Totality of the Composition of Phenomena in the Universe',
        'II. Solution of the Cosmological Idea of the Totality of the Division of a Whole given in Intuition',
        'Concluding Remark on the Solution of the Transcendental Mathematical Ideas—and Introductory to the Solution of the Dynamical Ideas.',
        'III. Solution of the Cosmological Idea of the Totality of the Deduction of Cosmical Events from their Causes',
        '_Possibility of Freedom in Harmony with the Universal Law of Natural Necessity._',
        '_Exposition of the Cosmological Idea of Freedom in Harmony with the Universal Law of Natural Necessity._',
        'IV. Solution of the Cosmological Idea of the Totality of the Dependence of Phenomenal Existences',
        'Concluding Remarks on the Antinomy of Pure Reason.',
    ],
    'ik-cpr-dialectic-b2c3': [
        'Section I. Of the Ideal in General',
        'Section II. Of the Transcendental Ideal (Prototypon Trancendentale)',
        'Section III. Of the Arguments employed by Speculative Reason in Proof of the Existence of a Supreme Being',
        'Section IV. Of the Impossibility of an Ontological Proof of the Existence of God',
        'Section V. Of the Impossibility of a Cosmological Proof of the Existence of God',
        'Detection and Explanation of the Dialectical Illusion in all Transcendental Arguments for the Existence of a Necessary Being.',
        'Section VI. Of the Impossibility of a Physico-Theological Proof',
        'Section VII. Critique of all Theology based upon Speculative Principles of Reason',
    ],
    'ik-cpr-dialectic-appendix': [
        '_Of the Ultimate End of the Natural Dialectic of Human Reason._',
    ],
    'ik-cpr-method-c1': [
        'Section I. The Discipline of Pure Reason in the Sphere of Dogmatism',
        'Section II. The Discipline of Pure Reason in Polemics',
        '_Scepticism not a Permanent State for Human Reason._',
        'Section III. The Discipline of Pure Reason in Hypothesis',
        'Section IV. The Discipline of Pure Reason in Relation to Proofs',
    ],
    'ik-cpr-method-c2': [
        'Section I. Of the Ultimate End of the Pure Use of Reason',
        'Section II. Of the Ideal of the Summum Bonum as a Determining Ground of the Ultimate End of Pure Reason',
        'Section III. Of Opinion, Knowledge, and Belief',
    ],
    'ik-pro-preamble': [
        '§ 1. Of the Sources of Metaphysics.',
        '§ 2. Concerning the Kind of Cognition which can alone be called Metaphysical.',
        '§ 3. A Remark on the General Division of Judgments into Analytical and Synthetical.',
        '§ 4. The General Question of the Prolegomena.—Is Metaphysics at all Possible?',
        'The General Problem: How is Cognition from Pure Reason Possible?',
    ],
    'ik-pro-part1': [
        '§ 6.',
    ],
    'ik-pro-part2': [
        '§ 14.',
        '§ 36. How is Nature itself possible?',
    ],
    'ik-pro-part2-appendix': [
        '§ 39. Of the System of the Categories.',
    ],
    'ik-pro-part3': [
        '§ 40.',
        'Prefatory Remark to the Dialectics of Pure Reason.',
        'I. The Psychological Idea.',
        'II. The Cosmological Idea.',
        'III. The Theological Idea.',
        'General Remark on the Transcendental Ideas.',
        'Conclusion.',
        'On the Determination of the Bounds of Pure Reason.',
    ],
    'ik-pro-appendix': [
        'ON A SPECIMEN OF A JUDGMENT OF THE CRITIQUE PRIOR TO ITS EXAMINATION.',
        'PROPOSALS AS TO AN INVESTIGATION OF THE CRITIQUE UPON WHICH A JUDGMENT MAY FOLLOW.',
    ],
    'ik-gw-s2': [
        'The Autonomy of the Will as the Supreme Principle of Morality',
        'Heteronomy of the Will as the Source of all spurious Principles',
        'of Morality',
        'Classification of all Principles of Morality which can be',
        'founded on the Conception of Heteronomy',
    ],
    'ik-gw-s3': [
        'The Concept of Freedom is the Key that explains the Autonomy of the Will',
        'Freedom must be presupposed as a Property of the Will',
        'of all Rational Beings',
        'Of the Interest attaching to the Ideas of Morality',
        'How is a Categorical Imperative Possible?',
        'Of the Extreme Limits of all Practical Philosophy.',
    ],
    'ik-cprr-p1b1c1': [
        'I. DEFINITION.',
        'II. THEOREM I.',
        'III. THEOREM II.',
        'IV. THEOREM II.',
        'V. PROBLEM I.',
        'VI. PROBLEM II.',
        'VII. FUNDAMENTAL LAW OF THE PURE PRACTICAL REASON.',
        'VIII. THEOREM IV.',
        'I. Of the Deduction of the Fundamental Principles of Pure Practical Reason.',
        'II. Of the Right that Pure Reason in its Practical use has to an Extension which is not possible to it in its Speculative Use.',
    ],
    'ik-cprr-p1b1c2': [
        'Of the Typic of the Pure Practical Judgement.',
    ],
    'ik-cprr-p1b1c3': [
        'Critical Examination of the Analytic of Pure Practical Reason.',
    ],
    'ik-cprr-p1b2c2': [
        'I. The Antinomy of Practical Reason.',
        'II. Critical Solution of the Antinomy of Practical Reason.',
        'III. Of the Primacy of Pure Practical Reason in its',
        'Union with the Speculative Reason.',
        'IV. The Immortality of the Soul as a Postulate of',
        'Pure Practical Reason.',
        'V. The Existence of God as a Postulate of Pure Practical Reason.',
        'VI. Of the Postulates of Pure Practical Reason Generally.',
        'VII. How is it possible to conceive an Extension of Pure',
        'Reason in a Practical point of view, without its',
        'Knowledge as Speculative being enlarged at',
        'the same time?',
        'VIII. Of Belief from a Requirement of Pure Reason.',
        "IX. Of the Wise Adaptation of Man's Cognitive Faculties",
        'to his Practical Destination.',
    ],
    'ik-mee-introduction': [
        'I. Exposition of the Conception of Ethics',
        'II. Exposition of the Notion of an End which is also a Duty',
        'III. Of the Reason for conceiving an End which is also a Duty',
        'IV. What are the Ends which are also Duties?',
        'V. Explanation of these two Notions',
        'A. OUR OWN PERFECTION',
        'B. HAPPINESS OF OTHERS',
        'VI. Ethics does not supply Laws for Actions (which is done by',
        'Jurisprudence), but only for the Maxims of Action',
        'VII. Ethical Duties are of indeterminate, Juridical Duties of',
        'strict, Obligation',
        'VIII. Exposition of the Duties of Virtue as Intermediate Duties',
        '(1) OUR OWN PERFECTION as an end which is also a duty',
        '(2) HAPPINESS OF OTHERS as an end which is also a duty',
        'IX. What is a Duty of Virtue?',
        'X. The Supreme Principle of Jurisprudence was Analytical; that of',
        'Ethics is Synthetical',
        'XI. According to the preceding Principles, the Scheme of Duties of',
        'Virtue may be thus exhibited',
        'XII. Preliminary Notions of the Susceptibility of the Mind for',
        'Notions of Duty generally',
        'A. THE MORAL FEELING',
        'B. OF CONSCIENCE',
        'C. OF LOVE TO MEN',
        'D. OF RESPECT',
        'XIII. General Principles of the Metaphysics of Morals in the',
        'treatment of Pure Ethics',
        'XIV. Of Virtue in General',
        'XV. Of the Principle on which Ethics is separated from',
        'Jurisprudence',
        'Of the Doctrine of Virtue on the Principle Of Internal Freedom.',
        'XVI. Virtue requires, first of all, Command over Oneself',
        'XVII. Virtue necessarily presupposes Apathy (considered as',
        'Strength)',
    ],
    'ik-cj-introduction': [
        'I. OF THE DIVISION OF PHILOSOPHY',
        'II. OF THE REALM OF PHILOSOPHY IN GENERAL',
        'III. OF THE CRITIQUE OF JUDGEMENT AS A MEANS OF COMBINING THE TWO PARTS OF PHILOSOPHY INTO A WHOLE.',
        'IV. OF JUDGEMENT AS A FACULTY LEGISLATING _A PRIORI_',
        'V. THE PRINCIPLE OF THE FORMAL PURPOSIVENESS OF NATURE IS A TRANSCENDENTAL PRINCIPLE OF JUDGEMENT.',
        'VI. OF THE COMBINATION OF THE FEELING OF PLEASURE WITH THE CONCEPT OF THE PURPOSIVENESS OF NATURE.',
        'VII. OF THE AESTHETICAL REPRESENTATION OF THE PURPOSIVENESS OF NATURE.',
        'VIII. OF THE LOGICAL REPRESENTATION OF THE PURPOSIVENESS OF NATURE',
        'IX. OF THE CONNEXION OF THE LEGISLATION OF UNDERSTANDING WITH THAT OF REASON BY MEANS OF THE JUDGEMENT',
    ],
    'ik-cj-p1-m1': [
        '§ 1. _The judgement of taste is aesthetical_',
        '§ 2. _The satisfaction which determines the judgement of taste is disinterested_',
        '§ 3. _The satisfaction in the_ PLEASANT _is bound up with interest_',
        '§ 4. _The satisfaction in the_ GOOD _is bound up with interest_',
        '§ 5. _Comparison of the three specifically different kinds of satisfaction_',
        'EXPLANATION OF THE BEAUTIFUL RESULTING FROM THE FIRST MOMENT',
    ],
    'ik-cj-p1-m2': [
        '§ 6. _The beautiful is that which apart from concepts is represented as the object of a universal satisfaction_',
        '§ 7. _Comparison of the Beautiful with the Pleasant and the Good by means of the above characteristic_',
        '§ 8. _The universality of the satisfaction is represented in a judgement of Taste only as subjective_',
        '§ 9. _Investigation of the question whether in the judgement of taste the feeling of pleasure precedes or follows the judging of the object_',
        'EXPLANATION OF THE BEAUTIFUL RESULTING FROM THE SECOND MOMENT',
    ],
    'ik-cj-p1-m3': [
        '§ 10. _Of purposiveness in general_',
        '§ 11. _The judgement of taste has nothing at its basis but the_ form of the purposiveness _of an object (or of its mode of representation)_',
        '§ 12. _The judgement of taste rests on_ a priori _grounds_',
        '§ 13. _The pure judgement of taste is independent of charm and emotion_',
        '§ 14. _Elucidation by means of examples_',
        '§ 15. _The judgement of taste is quite independent of the concept of perfection_',
        '§ 16. _The judgement of taste, by which an object is declared to be beautiful under the condition of a definite concept, is not pure_',
        '§ 17. _Of the Ideal of beauty_',
        'EXPLANATION OF THE BEAUTIFUL DERIVED FROM THIS THIRD MOMENT',
    ],
    'ik-cj-p1-m4': [
        '§ 18. _What the modality in a judgement of taste is_',
        '§ 19. _The subjective necessity, which we ascribe to the judgement of taste, is conditioned_',
        '§ 20. _The condition of necessity which a judgement of taste asserts is the Idea of a common sense_',
        '§ 21. _Have we ground for presupposing a common sense?_',
        '§ 22. _The necessity of the universal agreement that is thought in a judgement of taste is a subjective necessity, which is represented as objective under the presupposition of a common sense_',
        'EXPLANATION OF THE BEAUTIFUL RESULTING FROM THE FOURTH MOMENT',
    ],
    'ik-cj-p1-b2': [
        '§ 23. _Transition from the faculty which judges of the Beautiful to that which judges of the Sublime_',
        '§ 24. _Of the divisions of an investigation into the feeling of the sublime_',
    ],
    'ik-cj-p1-b2a': [
        '§ 25. _Explanation of the term “sublime”_',
        '§ 26. _Of that estimation of the magnitude of natural things which is requisite for the Idea of the Sublime_',
        '§ 27. _Of the quality of the satisfaction in our judgements upon the Sublime_',
    ],
    'ik-cj-p1-b2b': [
        '§ 28. _Of Nature regarded as Might_',
        '§ 29. _Of the modality of the judgement upon the sublime in nature_',
    ],
    'ik-cj-p1-deduction': [
        '§ 30. _The Deduction of aesthetical judgements on the objects of nature must not be directed to what we call Sublime in nature, but only to the Beautiful._',
        '§ 31. _Of the method of deduction of judgements of Taste_',
        '§ 32. _First peculiarity of the judgement of Taste_',
        '§ 33. _Second peculiarity of the judgement of Taste_',
        '§ 34. _There is no objective principle of Taste possible_',
        '§ 35. _The principle of Taste is the subjective principle of Judgement in general_',
        '§ 36. _Of the problem of a Deduction of judgements of Taste_',
        '§ 37. _What is properly asserted a priori of an object in a judgement of Taste_',
        '§ 38. _Deduction of judgements of Taste_',
        '§ 39. _Of the communicability of a Sensation_',
        '§ 40. _Of Taste as a kind of_ sensus communis',
        '§ 41. _Of the empirical interest in the Beautiful_',
        '§ 42. _Of the intellectual interest in the Beautiful_',
        '§ 43. _Of Art in general_',
        '§ 44. _Of beautiful Art_',
        '§ 45. _Beautiful Art is an art, in so far as it seems like nature_',
        '§ 46. _Beautiful Art is the art of genius_',
        '§ 47. _Elucidation and confirmation of the above explanation of Genius_',
        '§ 48. _Of the relation of Genius to Taste_',
        '§ 49. _Of the faculties of the mind that constitute Genius_',
        '§ 50. _Of the combination of Taste with Genius in the products of beautiful Art_',
        '§ 51. _Of the division of the beautiful arts_',
        '§ 52. _Of the combination of beautiful arts in one and the same product_',
        '§ 53. _Comparison of the respective aesthetical worth of the beautiful arts_',
        '§ 54. _Remark_',
    ],
    'ik-cj-p1-d2': [
        '§ 55',
        '§ 56. _Representation of the antinomy of Taste_',
        '§ 57. _Solution of the antinomy of Taste_',
        '§ 58. _Of the Idealism of the purposiveness of both Nature and Art as the unique principle of the aesthetical Judgement_',
        '§ 59. _Of Beauty as the symbol of Morality_',
    ],
    'ik-cj-p1-appendix': [
        '§ 60. _Of the method of Taste_',
    ],
    'ik-cj-p2': [
        '§ 61. _Of the objective purposiveness of Nature_',
    ],
    'ik-cj-p2-d1': [
        '§ 62. _Of the objective purposiveness which is merely formal as distinguished from that which is material_',
        '§ 63. _Of the relative, as distinguished from the inner, purposiveness of nature_',
        '§ 64. _Of the peculiar character of things as natural purposes_',
        '§ 65. _Things regarded as natural purposes are organised beings_',
        '§ 66. _Of the principle of judging of internal purposiveness in organised beings_',
        '§ 67. _Of the principle of the teleological judging of nature in general as a system of purposes_',
        '§ 68. _Of the principle of Teleology as internal principle of natural science_',
    ],
    'ik-cj-p2-d2': [
        '§ 69. _What is an antinomy of the Judgement?_',
        '§ 70. _Representation of this antinomy_',
        '§ 71. _Preliminary to the solution of the above antinomy_',
        '§ 72. _Of the different systems which deal with the purposiveness of nature_',
        '§ 73. _None of the above systems give what they pretend_',
        '§ 74. _The reason that we cannot treat the concept of a Technic of nature dogmatically is the fact that a natural purpose is inexplicable_',
        '§ 75. _The concept of an objective purposiveness of nature is a critical principle of Reason for the reflective Judgement_',
        '§ 76. _Remark_',
        '§ 77. _Of the peculiarity of the human Understanding, by means of which the concept of a natural purpose is possible_',
        '§ 78. _Of the union of the principle of the universal mechanism of matter with the teleological principle in the Technic of nature_',
    ],
    'ik-cj-p2-methodology': [
        '§ 79. _Whether teleology must be treated as if it belonged to the doctrine of nature_',
        '§ 80. _Of the necessary subordination of the mechanical to the teleological principle in the explanation of a thing as a natural purpose_',
        '§ 81. _Of the association of mechanism with the teleological principle in the explanation of a natural purpose as a natural product_',
        '§ 82. _Of the teleological system in the external relations of organised beings_',
        '§ 83. _Of the ultimate purpose of nature as a teleological system_',
        '§ 84. _Of the final purpose of the existence of a world, i.e. of creation itself_',
        '§ 85. _Of Physico-theology_',
        '§ 86. _Of Ethico-theology_',
        '§ 87. _Of the moral proof of the Being of God_',
        '§ 88. _Limitation of the validity of the moral proof_',
        '§ 89. _Of the use of the moral argument_',
        '§ 90. _Of the kind of belief in a teleological proof of the Being of God_',
        '§ 91. _Of the kind of belief produced by a practical faith_',
    ],
    'ik-pp-s1': [
        '1.—“No treaty of peace shall be regarded as valid, if made with the secret reservation of material for a future war.”',
        '2.—“No state having an independent existence—whether it be great or small—shall be acquired by another through inheritance, exchange, purchase or donation.”',
        '3.—“Standing armies (_miles perpetuus_) shall be abolished in course of time.”',
        '4.—“No national debts shall be contracted in connection with the external affairs of the state.”',
        '5.—“No state shall violently interfere with the constitution and administration of another.”',
        '6.—“No state at war with another shall countenance such modes of hostility as would make mutual confidence impossible in a subsequent state of peace: such are the employment of assassins (_percussores_) or of poisoners (_venefici_), breaches of capitulation, the instigating and making use of treachery (_perduellio_) in the hostile state.”',
    ],
    'ik-pp-s2': [
        'FIRST DEFINITIVE ARTICLE OF PERPETUAL PEACE',
        'I.—“The civil constitution of each state shall be republican.”',
        'SECOND DEFINITIVE ARTICLE OF PERPETUAL PEACE',
        'II.—“The law of nations shall be founded on a federation of free states.”',
        'THIRD DEFINITIVE ARTICLE OF PERPETUAL PEACE',
        'III.—“The rights of men, as citizens of the world, shall be limited to the conditions of universal hospitality.”',
    ],
    'ik-cb': [
        "I. Deduction of the Editor's Right against the Counterfeiter",
        "II. Refutation of the Counterfeiter's pretended Right against the Editor.",
    ],
}
LABELS = {
    'ik-cpr-analytic-b2c2': [
        'PROOF.',
        'PROOF.',
        'PROOF.',
        'PROOF.',
        'PROOF.',
        'PROOF.',
        'Explanation.',
        'THEOREM.',
        'PROOF',
    ],
    'ik-cpr-dialectic-b2c2': [
        'PROOF.',
        'ANTITHESIS.',
        'PROOF.',
        'ON THE ANTITHESIS.',
        'PROOF.',
        'ANTITHESIS.',
        'PROOF.',
        'ANTITHESIS.',
        'PROOF.',
        'ANTITHESIS.',
        'PROOF.',
        'ON THE ANTITHESIS.',
        'PROOF.',
        'ANTITHESIS.',
        'PROOF.',
        'ON THE ANTITHESIS.',
    ],
    'ik-pro-part1': [
        'Remark I.',
        'Remark II.',
        'Remark III.',
    ],
    'ik-cprr-p1b1c1': [
        'REMARK.',
        'COROLLARY.',
        'REMARK I.',
        'REMARK II.',
        'REMARK.',
        'REMARK.',
        'REMARK.',
        'COROLLARY.',
        'REMARK.',
        'REMARK.',
        'REMARK II.',
    ],
    'ik-mee-introduction': [
        'REMARK',
        'REMARKS',
        'REMARK',
    ],
    'ik-cj-p1-deduction': [
        '_Remark_',
    ],
    'ik-cj-p1-d2': [
        '_Remark I._',
        '_Remark II._',
    ],
    'ik-cj-p2-methodology': [
        '_Remark_',
        '_Remark_',
    ],
    'ik-cb': [
        'Proof of the Major',
        'Proof of the Minor',
        'Proof of the Major',
        'Proof of the Minor',
        'Universal Observation',
    ],
}
KEPT_SHORT = {
    'ik-cpr-preface-1': [
        'Modo maxima rerum, Tot generis, natisque potens... Nunc trahor exul, inops. —Ovid, Metamorphoses. xiii',
    ],
    'ik-cpr-preface-2': [
        '_Mathematics_ and _physics_ are the two theoretical sciences which have to determine their objects _à priori_. The former is purely _à priori_, the latter is partially so, but is also dependent on other sources of cognition.',
        'Nil actum reputans, si quid superesset agendum.',
        'Quod mecum nescit, solus vult scire videri.',
        'KÖNIGSBERG, _April_ 1787.',
    ],
    'ik-cpr-introduction': [
        'How is pure mathematical science possible?',
        'How is pure natural science possible?',
    ],
    'ik-cpr-aesthetic': [
        '1. Time is not an empirical conception. For neither coexistence nor succession would be perceived by us, if the representation of time did not exist as a foundation à priori. Without this presupposition we could not represent to ourselves that things exist together at one and the same time, or at different times, that is, contemporaneously, or in succession.',
    ],
    'ik-cpr-logic': [
        '1. As general logic, it makes abstraction of all content of the cognition of the understanding, and of the difference of objects, and has to do with nothing but the mere form of thought.',
        '2. As pure logic, it has no empirical principles, and consequently draws nothing (contrary to the common persuasion) from psychology, which therefore has no influence on the canon of the understanding. It is a demonstrated doctrine, and everything in it must be certain completely à priori.',
    ],
    'ik-cpr-analytic-b1c1': [
        'I. This table, which contains four classes of conceptions of the understanding, may, in the first instance, be divided into two classes, the first of which relates to objects of intuition—pure as well as empirical; the second, to the existence of these objects, either in relation to one another, or to the understanding.',
        'II. The number of the categories in each class is always the same, namely, three—a fact which also demands some consideration, because in all other cases division à priori through conceptions is necessarily dichotomy. It is to be added, that the third category in each triad always arises from the combination of the second with the first.',
        'III. With respect to one category, namely, that of community, which is found in the third class, it is not so easy as with the others to detect its accordance with the form of the disjunctive judgement which corresponds to it in the table of the logical functions.',
    ],
    'ik-cpr-analytic-b2c1': [
        'The schema of community (reciprocity of action and reaction), or the reciprocal causality of substances in respect of their accidents, is the coexistence of the determinations of the one with those of the other, according to a general rule.',
        'The schema of reality is existence in a determined time.',
        'The schema of necessity is the existence of an object in all time.',
    ],
    'ik-cpr-analytic-b2c2': [
        'The table of the categories is naturally our guide to the table of principles, because these are nothing else than rules for the objective employment of the former. Accordingly, all principles of the pure understanding are:',
        'The principle of these is: All Intuitions are Extensive Quantities.',
        'The principle of these is: In all phenomena the Real, that which is an object of sensation, has Intensive Quantity, that is, has a Degree.',
        'The principle of these is: Experience is possible only through the representation of a necessary connection of Perceptions.',
        '1. That which agrees with the formal conditions (intuition and conception) of experience, is possible.',
        '2. That which coheres with the material conditions of experience (sensation), is real.',
        '3. That whose coherence with the real is determined according to universal conditions of experience is (exists) necessary.',
        'The simple but empirically determined consciousness of my own existence proves the existence of external objects in space.',
    ],
    'ik-cpr-amphiboly': [
        '2. Reality is something; negation is nothing, that is, a conception of the absence of an object, as cold, a shadow (nihil privativum).',
        '3. The mere form of intuition, without substance, is in itself no object, but the merely formal condition of an object (as phenomenon), as pure space and pure time. These are certainly something, as forms of intuition, but are not themselves objects which are intuited (ens imaginarium).',
        '4. The object of a conception which is self-contradictory, is nothing, because the conception is nothing—is impossible, as a figure composed of two straight lines (nihil negativum).',
        'The table of this division of the conception of nothing (the corresponding division of the conception of something does not require special description) must therefore be arranged as follows:',
    ],
    'ik-cpr-dialectic': [
        'The above is the general conception of the faculty of reason, in so far as it has been possible to make it comprehensible in the absence of examples. These will be given in the sequel.',
        'The formal and logical procedure of reason in syllogisms gives us sufficient information in regard to the ground on which the transcendental principle of reason in its pure synthetical cognition will rest.',
    ],
    'ik-cpr-dialectic-b2c1': [
        'A thinking being, considered merely as such, cannot be cogitated otherwise than as subject.',
        'Therefore it exists also as such, that is, as substance.',
    ],
    'ik-cpr-dialectic-b2c2': [
        'The world has a beginning in time, and is also limited in regard to space.',
        'The world has no beginning, and no limits in space, but is, in relation both to time and space, infinite.',
        'An absolutely necessary being does not exist, either in the world, or out of it—as its cause.',
        'On the side of Dogmatism, or of the thesis, therefore, in the determination of the cosmological ideas, we find:',
        'On the side of the antithesis, or Empiricism, in the determination of the cosmological ideas:',
        'And this constitutes the opposition between Epicureanism and Platonism.',
    ],
    'ik-cpr-dialectic-b2c3': [
        'The attainment of absolute totality is completely impossible on the path of empiricism. And yet this is the path pursued in the physico-theological argument. What means shall we employ to bridge the abyss?',
    ],
    'ik-cpr-method-c1': [
        '_Non defensoribus istis Tempus eget._',
    ],
    'ik-cpr-method-c2': [
        'The whole interest of reason, speculative as well as practical, is centred in the three following questions:',
        '1. WHAT CAN I KNOW? 2. WHAT OUGHT I TO DO? 3. WHAT MAY I HOPE?',
        'The second question is purely practical. As such it may indeed fall within the province of pure reason, but still it is not transcendental, but moral, and consequently cannot in itself form the subject of our criticism.',
    ],
    'ik-pro-introduction': [
        '"Ignavum, fucos, pecus a praesepibus arcent."',
    ],
    'ik-pro-preamble': [
        'How are Synthetic Propositions a priori possible?',
        '"Quodcunque ostendis mihi sic, incredulus odi."',
        '1. How is pure mathematics possible? 2. How is pure natural science possible? 3. How is metaphysics in general possible? 4. How is metaphysics as a science possible?',
    ],
    'ik-pro-part1': [
        'The existence of the thing that appears is thereby not destroyed, as in genuine idealism, but it is only shown, that we cannot possibly know it by the senses as it is in itself.',
    ],
    'ik-pro-part2': [
        'A judgment of observation can never rank as experience, without the law, that "whenever an event is observed, it is always referred to some antecedent, which it follows according to a universal rule."',
        '"Everything, of which experience teaches that it happens, must have a cause."',
        'The understanding does not derive its laws (a priori) from, but prescribes them to, nature.',
    ],
    'ik-pro-part3': [
        '§ 47. But though we may call this thinking self (the soul) substance, as being the ultimate subject of thinking which cannot be further represented as the predicate of another thing; it remains quite empty and without significance, if permanence—the quality which renders the concept of substances in experience fruitful—cannot be proved of it.',
        '§ 50. This product of pure reason in its transcendent use is its most remarkable curiosity. It serves as a very powerful agent to rouse philosophy from its dogmatic slumber, and to stimulate it to the arduous task of undertaking a Critique of Reason itself.',
        '§ 52.c. The first two antinomies, which I call mathematical, because they are concerned with the addition or division of the homogeneous, are founded on such a self-contradictory concept; and hence I explain how it happens, that both the Thesis and Antithesis of the two are false.',
    ],
    'ik-pro-appendix': [
        'The principle that throughout dominates and determines my Idealism, is on the contrary: "All cognition of things merely from pure understanding or pure reason is nothing but sheer illusion, and only in experience is there truth."',
    ],
    'ik-gw-preface': [
        'SECOND SECTION. Transition from popular moral philosophy to the metaphysic of morals.',
    ],
    'ik-gw-s2': [
        'The conception of an objective principle, in so far as it is obligatory for a will, is called a command (of reason), and the formula of the command is called an imperative.',
        'To abide by the previous examples:',
        '1. A form, consisting in universality; and in this view the formula of the moral imperative is expressed thus, that the maxims must be so chosen as if they were to serve as universal laws of nature.',
        '2. A matter, namely, an end, and here the formula says that the rational being, as it is an end by its own nature and therefore an end in itself, must in every maxim serve as the condition limiting all merely relative and arbitrary ends.',
    ],
    'ik-gw-s3': [
        'The preceding definition of freedom is negative and therefore unfruitful for the discovery of its essence, but it leads to a positive conception which is so much the more full and fruitful.',
    ],
    'ik-cprr-p1b1c1': [
        'A rational being cannot regard his maxims as practical universal laws, unless he conceives them as principles which determine the will, not by their matter, but by their form only.',
        'The maxim of self-love (prudence) only advises; the law of morality commands. Now there is a great difference between that which we are advised to do and that to which we are obliged.',
        'The least attention to oneself proves that this idea really serves as the model for the determinations of our will.',
    ],
    'ik-cprr-p1b1c3': [
        'Of so great importance is the separation of time (as well as space) from the existence of things in themselves which was effected in the Critique of the Pure Speculative Reason.',
    ],
    'ik-cprr-p2': [
        'Esto bonus miles, tutor bonus, arbiter idem',
        'Integer; ambiguae si quando citabere testis',
        'Incertaeque rei, Phalaris licet imperet ut sis',
        'Falsus, et admoto dictet periuria tauro,',
        'Summum crede nefas animam praeferre pudori,',
        'Et propter vitam vivendi perdere causas.',
    ],
    'ik-mee-introduction': [
        'They are: A. OUR OWN PERFECTION, B. HAPPINESS OF OTHERS.',
        'The duty here is only to cultivate our conscience, to quicken our attention to the voice of the internal judge, and to use all means to secure obedience to it, and is thus our indirect duty.',
        '1. There is only one virtue and only one vice.',
        '2. Virtue is the observance of the mean path between two opposite vices.',
        '3. Virtue (like prudence) must be learned from experience.',
        'Insani sapiens nomen ferat, aequus uniqui',
        'Ultra quam satis est virtutem si petat ipsam.',
    ],
    'ik-cj-p1-m1': [
        '_Taste_ is the faculty of judging of an object or a method of representing it by an _entirely disinterested_ satisfaction or dissatisfaction. The object of such satisfaction is called _beautiful_.',
    ],
    'ik-cj-p1-m2': [
        'The solution of this question is the key to the Critique of Taste, and so is worthy of all attention.',
        'The _beautiful_ is that which pleases universally, without a concept.',
    ],
    'ik-cj-p1-m3': [
        '_Beauty_ is the form of the _purposiveness_ of an object, so far as this is perceived in it _without any representation of a purpose_.',
    ],
    'ik-cj-p1-m4': [
        'The _beautiful_ is that which without any concept is cognised as the object of a _necessary_ satisfaction.',
    ],
    'ik-cj-p1-remark2': [
        'The _Beautiful_ is what pleases in the mere judgement (and therefore not by the medium of sensation in accordance with a concept of the Understanding). It follows at once from this that it must please apart from all interest.',
        'The _Sublime_ is what pleases immediately through its opposition to the interest of sense.',
    ],
    'ik-cj-p1-deduction': [
        'The judgement of taste determines its object in respect of satisfaction (in its beauty) with an accompanying claim for the assent of _every one_, just as if it were objective.',
        'The judgement of taste is not determinable by grounds of proof, just as if it were merely _subjective_.',
        '(1). _Art_ is distinguished from Nature, as doing (_facere_) is distinguished from acting or working generally (_agere_), and as the product or result of the former is distinguished as _work_ (_opus_) from the working (_effectus_) of the latter.',
        'On the other hand, beautiful art is a mode of representation which is purposive for itself, and which, although devoid of [definite] purpose, yet furthers the culture of the mental powers in reference to social communication.',
        'A natural beauty is a _beautiful thing_; artificial beauty is a _beautiful representation_ of a thing.',
        '“The sun arose As calm from virtue springs.”',
        'For beautiful art, therefore, _Imagination_, _Understanding_, _Spirit_, and _Taste_ are requisite.',
        '(1) The arts of SPEECH are _rhetoric_ and _poetry_. _Rhetoric_ is the art of carrying on a serious business of the Understanding as if it were a free play of the Imagination; _poetry_, the art of conducting a free play of the Imagination as if it were a serious business of the Understanding.',
    ],
    'ik-cj-p1-d2': [
        'There emerges therefore in respect of the principle of taste the following Antinomy:--',
        '(1) _Thesis._ The judgement of taste is not based upon concepts; for otherwise it would admit of controversy (would be determinable by proofs).',
        '(2) _Antithesis._ The judgement of taste is based on concepts; for otherwise, despite its diversity, we could not quarrel about it (we could not claim for our judgement the necessary assent of others).',
    ],
    'ik-cj-p2-d2': [
        'The _first maxim_ of Judgement is the _proposition_: all production of material things and their forms must be judged to be possible according to merely mechanical laws.',
        'The _second maxim_ is the _counter-proposition_: some products of material nature cannot be judged to be possible according to merely mechanical laws. (To judge them requires quite a different law of causality, namely, that of final causes.)',
        '_Proposition_: All production of material things is possible according to merely mechanical laws.',
        '_Counter-proposition_: Some production of material things is not possible according to merely mechanical laws.',
    ],
    'ik-cj-p2-methodology': [
        'A _final purpose_ is that purpose which needs no other as condition of its possibility.',
        '_Cognisable_ things are of three kinds: _things of opinion_ (_opinabile_); _things of fact_ (_scibile_); and _things of faith_ (_mere credibile_).',
    ],
    'ik-pp-supplement2': [
        'The only article of this kind is contained in the following proposition:—“The opinions of philosophers, with regard to the conditions of the possibility of a public peace, shall be taken into consideration by states armed for war.”',
    ],
    'ik-pp-appendix2': [
        '3.—Cosmopolitan Law. We may pass over this department of right in silence, for, owing to its analogy with international law, its maxims are easily specified and estimated.',
    ],
    'ik-cb': [
        'A personal positive right against another can never be derived from the ownership of a thing only.',
        'But the right of publishing a work is a personal positive right.',
    ],
}

STRUCTURE_DRAFT = False  # True only while drafting the tables above: dump the net instead of raising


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


def span(s, first, last, lo, hi):
    """(x, y) from the unique `first` to the end of the next unique `last`, inside s[lo:hi]."""
    x = unique(s, first, lo, hi)
    y = unique(s, last, x, hi) + len(last)
    return x, y


def alone(s, x, y):
    """True if s[x:y] is alone on its lines: only indentation before it, a newline after it, or a section number
    the CPR prints at the end of two heading lines (' § 1', ' § 2'), which is kept as a run-in bare number."""
    line_start = s.rfind('\n', 0, x) + 1
    return not s[line_start:x].strip() and (s[y] == '\n' or re.match(r' § \d\n', s[y:y + 5]) is not None)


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


# ═════════════════════════ The strip pass: builds the ledger ═════════════════════════

def heading_at(s, text, lo, hi, covered):
    """The offset of heading paragraph `text`: its first occurrence in s[lo:hi] that is alone on its lines and
    outside apparatus already in the ledger (a contents list repeats headings)."""
    p = s.find(text, lo, hi)
    while p >= 0:
        if alone(s, p, p + len(text)) and not covered(p, p + len(text)):
            return p
        p = s.find(text, p + 1, hi)
    raise ValueError(f'Heading not found outside apparatus: {text[:50]!r}')


def strip_notes(n, s, start, end, ledger, covered, units):
    """Note bodies and markers, located by the strip pass's own scanning."""
    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    bodies = []
    if n == CPR:
        # Each body: a paragraph whose first line is ' [k] ', indented one space throughout.
        for x, y in paragraphs(s, start, end):
            m = re.match(r'\[(\d+)\] ', s[x:y])
            if m and s[x - 1] == ' ' and not covered(x, y):
                bodies.append((x, y, m[1]))
    elif n == PRO:
        # Each block: from a row of '=' to the next, holding one or more {k} bodies.
        rows = [i for i, ln in enumerate(s[start:end].split('\n')) if ln and set(ln) == {'='} and len(ln) >= 10]
        offs = [m.start() + start for m in re.finditer('\n', s[start:end])]
        line_start = [start] + [o + 1 for o in offs]
        require(len(rows) % 2 == 0, 'Prolegomena: unpaired rows of =')
        for i in range(0, len(rows), 2):
            x = line_start[rows[i]]
            y = s.index('\n', line_start[rows[i + 1]])
            if not covered(x, y):
                bodies.append((x, y, ','.join(re.findall(r'(?m)^\{(\d+)\}', s[x:y]))))
    elif n in (GW, CPRR, MEE):
        extends = {a: b for a, b in ABBOTT_BODY_EXTENDS.get(n, [])}
        for x, y in paragraphs(s, start, end):
            m = re.match(r'\*(\(2\))? ', s[x:y])
            if m and s[x - 1] == '\n' and not covered(x, y):
                first = s[x:y].split('\n')[0]
                if first in extends:
                    y = unique(s, extends[first], x, end) + len(extends[first])
                bodies.append((x, y, '2' if m[1] else '1'))
    elif n == PP:
        # A note: an indented paragraph opening with [k] or [A]-[C], with every indented paragraph after it (a
        # translator's note inside Kant's, its continuation), up to the next paragraph at the margin; an
        # asterisk row is never part of one.
        paras = paragraphs(s, start, end)
        i = 0
        while i < len(paras):
            x, y = paras[i]
            m = re.match(r'\[(\d+|[A-C])\] ', s[x:y])
            if m and s[x - 1] == ' ' and not covered(x, y):
                j = i
                while (j + 1 < len(paras) and s[paras[j + 1][0] - 1] == ' '
                       and not ASTERISK_ROW.fullmatch(s[paras[j + 1][0]:paras[j + 1][1]])):
                    j += 1
                bodies.append((x, paras[j][1], m[1]))
                i = j + 1
            else:
                i += 1
    elif n == CB:
        p = s.find('[*', start, end)
        while p >= 0:
            y = balanced(s, p, '[', ']', end)
            if not covered(p, y):
                require(re.match(r'\[\*{1,4}Footnote: ', s[p:y]), f'pg{n}: bracket at LF {lf(s, p)} is not a note')
                bodies.append((p, y, str(s[p:y].index('F') - 1)))
            p = s.find('[*', y, end)
    for x, y, _ in bodies:
        ledger.add(x, y, 'note')

    # Markers: every marker shape in kept text, outside every strip so far.
    markers = []
    if n in (CPR, PRO, CJ, PP):
        for m in NOTE_MARKER_SHAPE[n].finditer(s, start, end):
            if not covered(m.start(), m.end()) and owner(m.start()):
                markers.append((m.start(), m.end()))
    else:
        # Abbott and the 1798 essay: a run of asterisks (Abbott's second note '*(2)') standing after a word or a
        # stop, or a space, inside a kept paragraph.
        for tok in re.finditer(r'\S+', s[start:end]):
            x = tok.start() + start
            t = tok.group()
            k = re.search(r'\*+(?:\(2\))?$', t) if n == CB else re.fullmatch(r'\*(?:\(2\))?', t)
            if n == CB and k is None:
                k = re.search(r'\*+(?=[,.;:)])', t)
            if k and not covered(x, x + len(t)) and owner(x):
                markers.append((x + k.start(), x + k.end()))
    for x, y in markers:
        ledger.add(x, y, 'note_marker')
    return bodies, markers


def note_pairing(n, s, bodies, markers, ledger):
    """Every marker has its body and every body its marker, in order where the edition numbers them; the only
    exceptions are named and pinned. Returns what the report records."""
    mk = [s[x:y] for x, y in markers]
    if n in (CPR, PRO):
        labels = [k for _, _, ids in bodies for k in ids.split(',')]
        require([m[1:-1] for m in mk] == labels, f'pg{n}: markers and bodies differ')
        return dict(paired=len(labels))
    if n in (GW, CPRR, MEE):
        require(['2' if '(2)' in m else '1' for m in mk] == [k for _, _, k in bodies], f'pg{n}: markers and bodies differ')
        return dict(paired=len(mk))
    if n == CB:
        require([str(len(m)) for m in mk] == [k for _, _, k in bodies], f'pg{n}: markers and bodies differ')
        return dict(paired=len(mk))
    if n == CJ:
        found = [(a, b) for a, b, r in ledger if r['category'] == 'endnotes']
        require(len(found) == 1, f'pg48433: {len(found)} endnote blocks stripped, not 1')
        x, y = found[0]
        endnotes = [int(k) for k in re.findall(r'(?m)^\[(\d+)\] ', s[x:y])]
        require(endnotes == list(range(1, 161)), 'pg48433: endnotes are not [1]-[160]')
        in_heads = [int(k) for a, b, r in ledger if r['category'] == 'heading' for k in re.findall(r'\[(\d+)\]', s[a:b])]
        used = {int(m[1:-1]) for m in mk}
        require(used <= set(endnotes), 'pg48433: a marker with no endnote')
        # [1]-[7] are the Editor's Introduction's; [153] is called from inside endnote [152].
        unreferenced = sorted(set(endnotes) - used - set(in_heads))
        require(unreferenced == [1, 2, 3, 4, 5, 6, 7, 153], f'pg48433: endnotes without a marker {unreferenced}')
        return dict(markers=len(mk), endnotes=len(endnotes), in_headings=in_heads, unreferenced=unreferenced)
    if n == PP:
        labels = [k for a, b, _ in bodies for k in re.findall(r'(?m)^[ \t]*\[(\d+|[A-C])\] ', s[s.rfind('\n', 0, a) + 1:b])]
        used = [m[1:-1] for m in mk]
        require(set(used) <= set(labels), 'pg50922: a marker with no body')
        # [107] and [108] are called from the stripped headings; [B] and [C] from inside Kant's own notes.
        only = [k for k in labels if k not in used]
        require(only == ['107', '108', 'B', 'C'], f'pg50922: bodies without a marker in the kept text {only}')
        return dict(markers=len(mk), bodies=len(labels), called_from_headings_or_notes=only)


def strip_marks(n, s, start, end, ledger, covered):
    """Producer marks: located line by line by the strip pass."""
    found = Counter()
    pos = start
    for line in s[start:end].split('\n'):
        t = line.strip()
        x = pos + (len(line) - len(line.lstrip()))
        y = x + len(t)
        pos += len(line) + 1
        if not t or covered(x, y):
            continue
        if n in (CPRR, MEE) and t.startswith('{') and t.endswith('}') and '^paragraph' in t:
            ledger.add(x, y, 'paragraph_mark')
            found['paragraph_mark'] += 1
        elif n in (GW, CPRR) and re.fullmatch(r'[A-Z]+_[0-9A-Z]+(\|[A-Z]+_?[0-9A-Z]*)?', t):
            ledger.add(x, y, 'anchor')
            found['anchor'] += 1
        elif n in (CJ, PP) and set(t) == {'*', ' '} and t.count('*') == 5:
            ledger.add(x, y, 'asterisk_row')
            found['asterisk_row'] += 1
        elif n == GW and re.match(r'[123] (?:FIRST|SECOND|THIRD) SECTION\. ', t):
            ledger.add(x, x + 1, 'outline_digit')
            found['outline_digit'] += 1
    if n == PP:
        # The equals signs around =bold= run-in labels, which only mark type; the words are kept.
        for m in re.finditer(r'=([^=\n]+)=', s[start:end]):
            x = start + m.start()
            if not covered(x, x + len(m[0])):
                ledger.add(x, x + 1, 'bold_mark')
                ledger.add(x + len(m[0]) - 1, x + len(m[0]), 'bold_mark')
                found['bold_mark'] += 2
    return dict(found)


# ═════════════════════════ The region pass: never reads the ledger ═════════════════════════

def find_regions(n, s, start, end):
    """Every region of s that is not Kant's text, each from its own landmark or shape: [(x, y, kind)].

    The envelope; each literal piece from its start to its next landmark, less trailing whitespace; every
    paragraph the heading net matches; note bodies and markers by their shapes; producer marks by theirs."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, _, nxt in LITERALS.get(n, []):
        x = unique(s, first, start, end)
        y = unique(s, nxt, x, end) if nxt else end
        regions.append((x, x + len(s[x:y].rstrip()), kind))

    def inside(x, y):
        return any(a <= x and y <= b for a, b, k in regions)

    # Headings: whole paragraphs outside the literal pieces that the net fullmatches.
    for m in re.finditer(r'(?s)(?:^|(?<=\n))([ \t]*)(\S.*?)(?=\n[ \t]*\n|\Z)', s[start:end]):
        x = start + m.start(2)
        y = x + len(m[2].rstrip())
        if HEADING_NET[n].fullmatch(flat(m[2])) and not inside(x, y):
            tail = re.search(r' § \d$', s[x:y]) if n == CPR else None  # a kept section number after the heading
            regions.append((x, y - len(tail[0]) if tail else y, 'heading'))

    # Note bodies.
    if n == CPR:
        for m in re.finditer(r'(?m)^ \[\d+\] .*(?:\n .+)*', s[start:end]):
            x, y = start + m.start() + 1, start + m.start() + len(m[0].rstrip())
            if not inside(x, y):
                regions.append((x, y, 'note'))
    elif n == PRO:
        for m in re.finditer(r'(?m)^={10,}\n(?:.*\n)*?={10,}$', s[start:end]):
            x, y = start + m.start(), start + m.end()
            if not inside(x, y):
                regions.append((x, y, 'note'))
    elif n in (GW, CPRR, MEE):
        ends = dict(ABBOTT_BODY_EXTENDS.get(n, []))
        for m in re.finditer(r'(?m)^\*(?:\(2\))? .*(?:\n.+)*', s[start:end]):
            x = start + m.start()
            first = m[0].split('\n')[0]
            y = (s.index(ends[first], x) + len(ends[first])) if first in ends else x + len(m[0].rstrip())
            if not inside(x, y):
                regions.append((x, y, 'note'))
    elif n == PP:
        lines = s[start:end].split('\n')
        offs, o = [], start
        for ln in lines:
            offs.append(o)
            o += len(ln) + 1
        i = 0
        while i < len(lines):
            m = re.match(r' {2,}\[(?:\d+|[A-C])\] ', lines[i])
            if m and i and not lines[i - 1].strip():
                j, last = i, i
                while j + 1 < len(lines) and (not lines[j + 1].strip() or (lines[j + 1].startswith('  ') and
                                                                          not ASTERISK_ROW.fullmatch(lines[j + 1].strip()))):
                    j += 1
                    if lines[j].strip():
                        last = j
                x = offs[i] + len(lines[i]) - len(lines[i].lstrip())
                y = offs[last] + len(lines[last].rstrip())
                if not inside(x, y):
                    regions.append((x, y, 'note'))
                i = last + 1
            else:
                i += 1
    elif n == CB:
        for m in re.finditer(r'\[\*{1,4}Footnote:[^\[\]]*\]', s[start:end]):
            regions.append((start + m.start(), start + m.end(), 'note'))

    # Note markers: the shape anywhere outside the regions above.
    for m in NOTE_MARKER_SHAPE[n].finditer(s, start, end):
        if not inside(m.start(), m.end()):
            regions.append((m.start(), m.end(), 'note_marker'))

    # Producer marks.
    shapes = []
    if n in (CPRR, MEE):
        shapes.append(('paragraph_mark', PARAGRAPH_MARK, 0))
    if n in (GW, CPRR):
        shapes.append(('anchor', re.compile(r'(?m)^(' + ANCHOR.pattern + r') *$'), 1))
    if n in (CJ, PP):
        shapes.append(('asterisk_row', re.compile(r'(?m)^[ \t]*(' + ASTERISK_ROW.pattern + r')[ \t]*$'), 1))
    if n == GW:
        shapes.append(('outline_digit', re.compile(r'(?m)^([123]) (?:FIRST|SECOND|THIRD) SECTION\. '), 1))
    for kind, rx, g in shapes:
        for m in rx.finditer(s, start, end):
            if not inside(m.start(g), m.end(g)):
                regions.append((m.start(g), m.end(g), kind))
    if n == PP:
        for m in re.finditer(r'=[^=\n]+=', s[start:end]):
            x, y = start + m.start(), start + m.end()
            if not inside(x, y):
                regions += [(x, x + 1, 'bold_mark'), (y - 1, y, 'bold_mark')]
    return sorted(regions)


# ═════════════════════════ Rendering one unit ═════════════════════════

def net(t):
    """The short-paragraph net: a paragraph short enough, or shaped enough like a title, that it must be classified
    (run-in title, label, table, or kept short) before the recipe will build."""
    k = len(t.split())
    numbered = re.match(r'(?:§|Section |SECTION |Chapter |CHAPTER |[IVXLC]+\.|\d+\.|[A-D]\.|\(\d\)|\([a-z]\))', t)
    long_words = [w for w in re.findall(r"[A-Za-zÀ-ÿ]+", t) if len(w) >= 4]
    title_case = bool(long_words) and sum(w[0].isupper() for w in long_words) >= 0.6 * len(long_words)
    titled = re.match(r'(?:_|Of |On |The |A |An )', t) is not None or '§' in t or title_case
    return (k <= 12 or (numbered is not None and k <= 60) or
            (k <= 40 and (not re.search(r'[.!?:;,"”’)\]]$', t) or titled or t.upper() == t)))


def render_table(block):
    """A word table as printed: trailing spaces off each line, blank-line runs left by stripped marks closed to one,
    and the common indentation removed (the relative layout is kept)."""
    lines = [ln.rstrip() for ln in block.split('\n')]
    out = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    while out and not out[-1]:
        out.pop()
    return textwrap.dedent('\n'.join(out))


DRAFT = []


def render_unit(uid, retained):
    """(text, record): the unit's paragraphs flattened, its tables kept as printed, its run-in titles joined."""
    cuts = []
    for first, last in TABLES.get(uid, []):
        a = retained.find(first)
        require(a >= 0 and retained.find(first, a + 1) < 0, f'{uid}: table first line not unique: {first!r}')
        b = retained.find(last, a)
        require(b >= 0, f'{uid}: table last line not found: {last!r}')
        cuts.append((retained.rfind('\n', 0, a) + 1, b + len(last)))
    blocks, cursor = [], 0
    for a, b in sorted(cuts) + [(len(retained), len(retained))]:
        for p in BLANK.split(retained[cursor:a]):
            if p.strip():
                blocks.append(['p', flat(p)])
        if a < b:
            blocks.append(['table', render_table(retained[a:b])])
        cursor = b
    titles, labels, kept = TITLES.get(uid, []), LABELS.get(uid, []), KEPT_SHORT.get(uid, [])
    found = Counter()
    for blk in blocks:
        if blk[0] != 'p':
            continue
        if blk[1] in titles:
            blk[0] = 'title'
        elif blk[1] in labels:
            blk[0] = 'label'
        elif net(blk[1]):
            if blk[1] in kept:
                found[('kept', blk[1])] += 1
            elif STRUCTURE_DRAFT:
                DRAFT.append((uid, blk[1]))
            else:
                raise ValueError(f'{uid}: a short or title-shaped paragraph no list classifies: {blk[1][:80]!r}')
        if blk[0] in ('title', 'label'):
            found[(blk[0], blk[1])] += 1
    if not STRUCTURE_DRAFT:
        want = Counter([('title', t) for t in titles] + [('label', t) for t in labels] + [('kept', t) for t in kept])
        require(found == want, f'{uid}: classified paragraphs differ: missing {sorted(want - found)[:3]}, '
                               f'extra {sorted(found - want)[:3]}')
    # Consecutive titles become one line; the line opens its section's first block, joined by one line break.
    out, i, title_lines = [], 0, []
    while i < len(blocks):
        if blocks[i][0] == 'title':
            j = i
            while j + 1 < len(blocks) and blocks[j + 1][0] == 'title':
                j += 1
            require(j + 1 < len(blocks), f'{uid}: a run-in title ends the unit')
            line = ' '.join(b[1] for b in blocks[i:j + 1])
            title_lines.append(line)
            out.append(('titled', line + '\n' + blocks[j + 1][1], blocks[j + 1][0]))
            i = j + 2
        else:
            out.append((blocks[i][0], blocks[i][1], None))
            i += 1
    text = '\n\n'.join(b[1] for b in out)
    require(compact(text) == compact(retained), f'{uid}: rendering changed text')
    # Protected short paragraphs for the chunker: each table as rendered, and each label with as many opening
    # words of the paragraph it introduces as make it unique in the unit (labels repeat: PROOF., REMARK.).
    shorts, tables = [], []
    for k, (kind, t, nxt_kind) in enumerate(out):
        if kind == 'table' or (kind == 'titled' and nxt_kind == 'table'):
            table = t.split('\n', 1)[1] if kind == 'titled' else t
            tables.append(table)
            if k + 1 == len(out):
                # A table that ends its unit is never a protected short (no chunk could end the unit): its entry
                # runs to the end of its second-to-last line, so no split falls inside it.
                lines = table.rstrip('\n').split('\n')
                require(len([ln for ln in lines if ln.strip()]) >= 2, f'{uid}: a one-line table ends the unit')
                table = table[:table.rstrip().rfind('\n')].rstrip()
            # From its first character: the splitter strips the pieces it recurses on, so an entry opening with
            # indentation could not be found at the head of one.
            shorts.append(table.lstrip())
        if kind == 'label':
            require(k + 1 < len(out), f'{uid}: a label ends the unit')
            nxt = out[k + 1][1]
            entry = t
            for m in [None] + list(re.finditer(r'\S+', nxt)):
                entry = t if m is None else t + '\n\n' + nxt[:m.end()]
                if len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1:
                    break
            require(len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1, f'{uid}: label not unique: {t!r}')
            shorts.append(entry)
    record = dict(run_in_titles=title_lines, labels=[t for k, t, _ in out if k == 'label'],
                  tables=tables, kept_short=list(kept), protected_shorts=shorts)
    return text, record


# ═════════════════════════ One source ═════════════════════════

# Expected counts, pinned: every ledger category, and every region kind G1 sees.
EXPECTED_LEDGER = {
    CPR: {'envelope': 2, 'title_block': 1, 'contents': 1, 'heading': 32, 'note_marker': 81, 'note': 81},
    PRO: {'envelope': 2, 'title_block': 1, 'transcriber_note': 1, 'contents': 1, 'publishers_preface': 1, 'heading': 14, 'note_marker': 43, 'note': 40, 'translation_gloss': 2},
    GW: {'envelope': 2, 'title_block': 1, 'heading': 11, 'outline_digit': 3, 'anchor': 3, 'note_marker': 18, 'note': 18, 'end_mark': 1},
    CPRR: {'envelope': 2, 'title_block': 1, 'heading': 17, 'note_marker': 20, 'paragraph_mark': 84, 'note': 20, 'anchor': 7, 'end_mark': 1, 'end_line': 1},
    MEE: {'envelope': 2, 'title_block': 1, 'heading': 3, 'note_marker': 6, 'note': 6, 'paragraph_mark': 43, 'fragment': 1, 'end_mark': 1},
    CJ: {'envelope': 2, 'transcriber_note': 2, 'title_block': 1, 'contents': 1, 'editors_introduction': 1, 'editors_note_1914': 1, 'glossary': 1, 'heading': 37, 'note_marker': 153, 'asterisk_row': 4, 'end_mark': 1, 'printer_line': 1, 'publishers_list': 2, 'endnotes': 1, 'end_line': 1},
    PP: {'envelope': 2, 'transcriber_note': 1, 'title_block': 2, 'epigraph': 1, 'latta_preface': 1, 'contents': 1, 'translators_introduction': 1, 'translation_heading': 1, 'heading': 13, 'note': 33, 'note_marker': 46, 'asterisk_row': 4, 'bold_mark': 12, 'index': 1, 'printer_line': 1},
    CB: {'envelope': 2, 'title_block': 1, 'transcriber_note': 1, 'separator': 1, 'heading': 1, 'note_marker': 4, 'note': 4},
}
EXPECTED_REGIONS = {
    CPR: {'envelope': 2, 'title_block': 1, 'contents': 1, 'heading': 32, 'note_marker': 81, 'note': 81},
    PRO: {'envelope': 2, 'title_block': 1, 'transcriber_note': 1, 'contents': 1, 'publishers_preface': 1, 'heading': 14, 'note_marker': 43, 'note': 40, 'translation_gloss': 2},
    GW: {'envelope': 2, 'title_block': 1, 'heading': 11, 'outline_digit': 3, 'anchor': 3, 'note_marker': 18, 'note': 18, 'end_mark': 1},
    CPRR: {'envelope': 2, 'title_block': 1, 'heading': 17, 'note_marker': 20, 'paragraph_mark': 84, 'note': 20, 'anchor': 7, 'end_mark': 1, 'end_line': 1},
    MEE: {'envelope': 2, 'title_block': 1, 'heading': 3, 'note_marker': 6, 'note': 6, 'paragraph_mark': 43, 'fragment': 1, 'end_mark': 1},
    CJ: {'envelope': 2, 'transcriber_note': 2, 'title_block': 1, 'contents': 1, 'editors_introduction': 1, 'editors_note_1914': 1, 'glossary': 1, 'heading': 37, 'note_marker': 153, 'asterisk_row': 4, 'end_mark': 1, 'printer_line': 1, 'publishers_list': 2, 'endnotes': 1, 'end_line': 1},
    PP: {'envelope': 2, 'transcriber_note': 1, 'title_block': 2, 'epigraph': 1, 'latta_preface': 1, 'contents': 1, 'translators_introduction': 1, 'translation_heading': 1, 'heading': 13, 'note': 33, 'note_marker': 46, 'asterisk_row': 4, 'bold_mark': 12, 'index': 1, 'printer_line': 1},
    CB: {'envelope': 2, 'title_block': 1, 'transcriber_note': 1, 'separator': 1, 'heading': 1, 'note_marker': 4, 'note': 4},
}
EXPECTED_SITES = {
    CPR: {'title_block': 1, 'contents': 1, 'heading': 32, 'note_marker': 81, 'note': 81},
    PRO: {'title_block': 1, 'transcriber_note': 1, 'contents': 1, 'publishers_preface': 1, 'heading': 14, 'note_marker': 43, 'note': 40, 'translation_gloss': 2},
    GW: {'title_block': 1, 'heading': 11, 'outline_digit': 3, 'anchor': 3, 'note_marker': 18, 'note': 18, 'end_mark': 1},
    CPRR: {'title_block': 1, 'heading': 17, 'note_marker': 20, 'paragraph_mark': 84, 'note': 20, 'anchor': 7, 'end_mark': 1, 'end_line': 1},
    MEE: {'title_block': 1, 'heading': 3, 'note_marker': 6, 'note': 6, 'paragraph_mark': 43, 'fragment': 1, 'end_mark': 1},
    CJ: {'transcriber_note': 2, 'title_block': 1, 'contents': 1, 'editors_introduction': 1, 'editors_note_1914': 1, 'glossary': 1, 'heading': 37, 'note_marker': 153, 'asterisk_row': 4, 'end_mark': 1, 'printer_line': 1, 'publishers_list': 2, 'endnotes': 1, 'end_line': 1},
    PP: {'transcriber_note': 1, 'title_block': 2, 'epigraph': 1, 'latta_preface': 1, 'contents': 1, 'translators_introduction': 1, 'translation_heading': 1, 'heading': 13, 'note': 33, 'note_marker': 46, 'asterisk_row': 4, 'bold_mark': 12, 'index': 1, 'printer_line': 1},
    CB: {'title_block': 1, 'transcriber_note': 1, 'separator': 1, 'heading': 1, 'note_marker': 4, 'note': 4},
}
KEPT_BRACKETS = {CPR: 0, PRO: 30, GW: 7, CPRR: 23, MEE: 3, CJ: 186, PP: 4, CB: 5}   # source: number of square-bracketed passages kept as printed (Rule 4)
# A kept bracket must never read as a note: a reference, a translator's or editor's tag, an edition note.
NOTE_LIKE = re.compile(r'\[(?:See |Cf\.|Cp\.|Tr\.|[ABC]\]|Second Edition|First Edition|Reading )|—Ed\.|\[Tr\.\]')
PENDING_LITERALS = [  # (source, exact literal, what it is): producer defects kept as printed (Rule 10)
    (CPR, 'where, for or sake of', 'OCR slip "for or" (for "for the"), kept as printed'),
    (CPR, 'content of cognition;\nfor or logic', 'OCR slip "for or", kept as printed'),
    (CPR, 'a model for or the formation', 'OCR slip "for or", kept as printed'),
    (CPR, 'indefinite extent, for or\nthe of presenting', 'OCR slip "for or the of", a gap in the printed sense, kept as printed'),
    (CPR, 'Ideal (Prototypon Trancendentale)\n', 'misspelling "Trancendentale" in a run-in title, kept as printed'),
    (GW, 'than precepts precepts of reason', 'doubled word "precepts precepts", kept as printed'),
    (GW, 'notions); for or is\nto prepare', 'OCR slip "for or", kept as printed'),
    (CPRR, 'a rule of reason for or motive', 'OCR slip "for or", kept as printed'),
    (MEE, 'But just for or reason', 'OCR slip "for or" (for "for this"), kept as printed'),
    (MEE, 'that man a should wish', 'stray "a" in "man a should", kept as printed'),
    (MEE, 'aequus uniqui', 'Horace misprinted "uniqui" (for "iniqui"), kept as printed'),
    (CJ, 'its peculiar casuality', '"casuality", one of three the transcriber retained as printed (perhaps "causality")'),
    (CJ, 'that of the _casuality_ or', '"casuality", kept as printed'),
    (CJ, 'The system of _casuality_', '"casuality", kept as printed'),
]
CONTAMINATION_TERMS = {
    'envelope': ['Project Gutenberg', '*** START', '*** END'],
    'title_block': ['Meiklejohn', 'Kingsmill', 'OPEN COURT', 'MACMILLAN', 'BISHOP OF OSSORY', 'by Immanuel Kant'],
    'contents': ['Contents', 'CONTENTS'],
    'transcriber_note': ['Transcriber', 'transcriber', 'e-text'],
    'publishers_preface': ['PUBLISHERS', 'Mahaffy', 'Open Court Publishing'],
    'translation_gloss': ['Bees are defending', 'I refuse to give credence'],
    'end_mark': ['THE END'], 'end_line': ["End of Project Gutenberg's"],
    'fragment': ['ON CONSCIENCE', 'ON_CONSCIENCE', 'internal tribunal'],
    'editors_introduction': ['EDITOR’S INTRODUCTION', 'Bernard', 'BERNARD', 'TRINITY COLLEGE'],
    'editors_note_1914': ['OSSORY', 'KILKENNY', 'Windelband, whose'],
    'glossary': ['GLOSSARY', 'Zweckverbindung;'],
    'printer_line': ['Printed by', 'Printed in Great Britain', 'UNWIN BROTHERS'],
    'publishers_list': ['WORKS ON PHILOSOPHY', 'Gifford Lectures', '8vo.'],
    'endnotes': ['FOOTNOTES:', 'Second Edition.]', 'First Edition'],
    'epigraph': ['Locksley Hall', 'TENNYSON'], 'latta_preface': ['LATTA', 'Latta', 'University of Glasgow'],
    'translators_introduction': ['TRANSLATOR’S INTRODUCTION', 'This is an age of unions'],
    'translation_heading': ['TRANSLATION'], 'index': ['INDEX', 'Zwingli'],
    'separator': ['*************'],
    'note': ['Footnote', '[Tr.]', '—Ed.', '[See Kant'], 'note_marker': [],
    'paragraph_mark': ['^paragraph', '{'], 'anchor': ['SEC_', 'BOOK_1', 'PART_2', 'CHAPTER_'],
    'asterisk_row': ['*       *'], 'outline_digit': [], 'bold_mark': ['='],
    'heading': [],
}
MARKER_TERMS = {CPR: [], PRO: ['{', '}'], CJ: [], PP: [], CB: ['*'], GW: ['*'], CPRR: ['*'], MEE: ['*']}


def strip_source(n, s):
    start, end = envelope(s)
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger = Ledger(s)
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')

    def covered(x, y=None):
        y = x + 1 if y is None else y
        return next((r['category'] for a, b, r in ledger if a < y and x < b), None)

    # 1. Literal pieces.
    for category, first, last, _ in LITERALS.get(n, []):
        x, y = span(s, first, last, start, end)
        ledger.add(x, y, category)

    # 2. Units and their headings: consecutive paragraphs, only whitespace between.
    units, lo = [], start
    for uid, title, date, basis, heads in U[n]:
        offsets = []
        for h in heads:
            x = heading_at(s, h, lo, end, covered)
            require(not offsets or not s[lo:x].strip(), f'{uid}: text between its heading paragraphs')
            ledger.add(x, x + len(h), 'heading')
            offsets.append(x)
            lo = x + len(h)
        # A unit whose only heading is the work's own title (Perpetual Peace's opening, the 1798 essay) carries the
        # work's name alone.
        units.append(dict(unit_id=uid, work=W[n], title=W[n] if title is None else f'{W[n]}, {title}',
                          locator=f'{W[n]} ({date})' if title is None else f'{W[n]} ({date}), {title}', date=date,
                          basis=BASIS[basis], start=offsets[0], headings=list(heads)))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. Notes, markers, producer marks.
    bodies, markers = strip_notes(n, s, start, end, ledger, covered, units)
    pairing = note_pairing(n, s, bodies, markers, ledger)
    marks = strip_marks(n, s, start, end, ledger, covered)
    ledger.check_overlap()

    # 4. Each unit's kept text: the kit's complement (join rule and its guard), then rendering.
    head, _, _ = complement(s, ledger, start, units[0]['start'])
    require(not head.strip(), f'pg{n}: kept text before the first unit: {head.strip()[:60]!r}')
    clean, texts, unit_report, joins, paras = [], [], [], [], []
    for u in units:
        retained, seams, unit_joins = complement(s, ledger, u['start'], u['end'])
        join_guard(retained, seams, s)
        joins += [dict(unit_id=u['unit_id'], **j) for j in unit_joins]
        text, rec = render_unit(u['unit_id'], retained)
        require(text, f'{u["unit_id"]}: empty')
        for h in u['headings']:
            require(not flat(text).startswith(flat(h)), f'{u["unit_id"]}: heading survives')
        clean.extend([f'[[unit {u["unit_id"]} | {u["title"]}]]', text])
        texts.append(text)
        paras += [(u['unit_id'], None, p) for p in text.split('\n\n')]
        unit_report.append(dict(unit_id=u['unit_id'], work=u['work'], title=u['title'], locator=u['locator'],
                                date=u['date'], basis=u['basis'], lf_line_range=[lf(s, u['start']), lf(s, u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()), **rec))
    body = '\n\n'.join(texts)
    payload = '\n\n'.join(clean) + '\n'
    if STRUCTURE_DRAFT:
        return payload, dict(units=unit_report)

    # 5. The kit's guards.
    numeric = numeric_guard(paras)
    regions = find_regions(n, s, start, end)
    region_counts = dict(Counter(k for _, _, k in regions))
    require(region_counts == EXPECTED_REGIONS[n], f'pg{n}: regions {region_counts}')
    leak = leak_guard(s, [(u['start'], u['end']) for u in units], regions, texts)
    shapes = {k: v for k, v in MARK_SHAPES.items() if v is not None}
    shapes['note_marker'] = NOTE_MARKER_SHAPE[n]
    sites = site_exact(s, ledger, regions, body, shapes=shapes)
    require(sites == EXPECTED_SITES[n], f'pg{n}: strip sites {sites}')
    whole, _, _ = complement(s, ledger, 0, len(s))
    require(compact(body) == compact(whole), 'Whole-source complement mismatch')

    # 6. Ledger counts and conservation.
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

    # 7. Contamination: per-category terms, the markers' own characters, every stripped heading as a paragraph.
    terms = {k: v for k, v in CONTAMINATION_TERMS.items() if k in counts and v}
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    stray = contamination(body, MARKER_TERMS[n])
    if n in (CPR, CJ, PP):
        stray += [m.group() for m in NOTE_MARKER_SHAPE[n].finditer(body)]
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] == 'heading':
            heading_terms.add(flat(s[a:b]))
            heading_terms.update(flat(p) for p in s[a:b].split('\n') if p.strip())
    blocks = {flat(p) for p in re.split(r'\n\n|\n', body)}
    heading_hits = sorted(t for t in heading_terms if t in blocks)
    require(not bad and not stray and not heading_hits, f'pg{n} contamination {bad} {stray[:5]} {heading_hits}')

    # 8. Brackets kept as printed (Rule 4): counted, none reading as a note, every one balanced.
    kept_brackets = [flat(m.group()) for m in re.finditer(r'\[(?:[^\[\]]|\[[^\[\]]*\])*\]', body)]
    require(len(kept_brackets) == KEPT_BRACKETS[n] and body.count('[') == body.count(']'),
            f'pg{n}: kept brackets {len(kept_brackets)}: {kept_brackets[:5]}')
    note_like = [b for b in kept_brackets if NOTE_LIKE.search(b)]
    require(not note_like, f'pg{n}: kept brackets read as notes: {note_like}')

    # 9. PENDING: producer defects kept as printed.
    pending = []
    for f, literal, kind in PENDING_LITERALS:
        if f == n:
            x = unique(s, literal, start, end)
            require(covered(x) is None, f'PENDING literal is stripped: {literal!r}')
            pending.append(dict(file=f'pg{n}.txt', lf_line=lf(s, x), unit=owner(x), kind=kind, preview=flat(literal)))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    ents = re.findall(r'&[a-z]+;', body)
    if ents:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, preview=ents[0],
                            kind=f'HTML entities printed as text, kept as printed: {len(ents)}'))
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], translator=TRANSLATOR[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts), category_non_whitespace_chars=dict(chars),
        note_bodies=len(bodies), note_markers=len(markers), note_pairing=pairing, producer_marks=marks,
        guards=dict(leak=dict(regions=leak['regions'], shingles=leak['shingles'], set_aside=leak['set_aside']),
                    sites_exact=sites, numeric_paragraphs=len(numeric), join_spaces=len(joins)),
        kept_brackets=kept_brackets, word_join_spaces_inserted=joins, pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        contamination=dict(passed=True, terms=terms, heading_terms=len(heading_terms)),
        word_count=len(body.split()), clean_sha256=sha(payload.encode('utf-8')))


def main():
    manifest = None
    if (BASE / 'manifest.json').exists():
        manifest = json.loads((BASE / 'manifest.json').read_bytes())
        require(manifest['figure_id'] == 'immanuel_kant', 'Manifest figure mismatch')
        require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] ==
                [(n, SHA[n]) for n in ORDER], 'Manifest pins differ from recipe')
    elif not STRUCTURE_DRAFT:
        raise ValueError('manifest.json missing')
    results = {}
    for n in ORDER:
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        results[NAME[n]] = strip_source(n, s)
    if STRUCTURE_DRAFT:
        for uid, t in DRAFT:
            print(f'{uid}\t{t}')
        return
    require(sum(len(r['units']) for _, r in results.values()) == sum(TOTAL_UNITS.values()), 'Total units')
    expected = [f'{name}: {cat}: {k} spans' for name, (_, r) in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(u['unit_id'], u['date'], u['basis']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c['date'], c['basis']) for c in manifest['chronology']['units']] == chronology,
            'Manifest chronology differs')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode('utf-8'))
        g = r['guards']
        print(f'{name}: units {len(r["units"])}; words {r["word_count"]}; ledger {r["ledger_counts"]}; conservation '
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; kept brackets '
              f'{len(r["kept_brackets"])}; PENDING {len(r["pending"])}; clean {r["clean_sha256"]}')
        print(f'  guards: leak regions {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside '
              f'{g["leak"]["set_aside"]}; sites exact {g["sites_exact"]}; numeric {g["numeric_paragraphs"]}; '
              f'join spaces {g["join_spaces"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {sum(TOTAL_UNITS.values())}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    if '--draft' in sys.argv:
        STRUCTURE_DRAFT = True
    main()
