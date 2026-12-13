"""Verify William James's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/william_james/acquire.py

Reads data/raw/pg{55262,26659,621,5116,11984,5117}.txt (fetched by hand with fetch.sh), writes
data/clean/<name>.txt and data/strip_report.json. No network access, no model calls.

pg55262 Psychology: Briefer Course (1892): the Preface, Chapters I-XXVI and the Epilogue; the title page,
        contents, index and "FOOTNOTES:" section stripped, with every figure and its caption, every table and
        list of numbers, the asterisk lines and the producer's bold marks (=...=).
pg26659 The Will to Believe, and Other Essays in Popular Philosophy (the New Impression of 1912): the Preface
        and the ten essays; the producer's line, title page, dedication, contents, index, publisher's list
        and transcriber's notes stripped, with every page marker ({n}) and note.
pg621   The Varieties of Religious Experience (the impression of 1917): the Preface, the twenty lectures as
        printed in fifteen divisions, and the Postscript; the title page and its placeholder, dedication,
        contents, index and "FOOTNOTES" section stripped, with every note marker "(n)".
pg5116  Pragmatism (1907): the Preface and Lectures I-VIII; the producer's line, title page, dedication,
        contents, half-title, end mark and every inline footnote stripped.
pg11984 A Pluralistic Universe (1909): Lectures I-VIII and Appendices A-C (his reprinted articles); the title
        page, contents, "NOTES" section and index stripped, with every note marker and footnote.
pg5117  The Meaning of Truth (1909): the Preface and Chapters I-XV; the producer's line, title page, contents,
        half-title and every footnote stripped.

Every note is stripped, marker and body (rule 2), the notes giving first printing included, their dates read
into the unit dates first (rule 13). Every span is located by an audited literal context (`unique` within the
envelope), or found by shape and pinned by count; never by line number. Headings are stripped and carried in
unit titles and locators; run-in headings, section numerals and subheads stay in the text as the first line of
their section (rule 3). The kit's guards run on every file.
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

BASE = Path('corpora/william_james')
PBC, WTB, VRE, PRAG, PU, MT = 55262, 26659, 621, 5116, 11984, 5117
ORDER = (PBC, WTB, VRE, PRAG, PU, MT)
SHA = {PBC: 'b8fcbabbb4267ee1a6ac4884be92c07b29499ceb9043f55ab653b3e075615e48',
       WTB: '21b785e714b14c53cfd41fbe3c02186fcd8520d65c7b35f9a467a0abacd852f5',
       VRE: 'bcfadbaeb796fdd8a721909409d27e42a81a9beed814b60d708a9f4559712bf2',
       PRAG: '92c8654ebc3052887740ab0ce8cd953456f63ba3f7749d31377488d807765db6',
       PU: '79d6bf5e69429694a9396405fe5ae9ef51edc3eeb94d9106a84a49d423c5b677',
       MT: '1f7b70fa18397efed9fafc6a138348589ec7eab134d954318dcb656e62eb2898'}
BYTES = {PBC: 981880, WTB: 623823, VRE: 1171335, PRAG: 330371, PU: 471340, MT: 362024}
NAME = {PBC: 'psychology_briefer_course', WTB: 'will_to_believe', VRE: 'varieties_of_religious_experience',
        PRAG: 'pragmatism', PU: 'pluralistic_universe', MT: 'meaning_of_truth'}
WORK = {PBC: 'Psychology: Briefer Course', WTB: 'The Will to Believe', VRE: 'The Varieties of Religious Experience',
        PRAG: 'Pragmatism', PU: 'A Pluralistic Universe', MT: 'The Meaning of Truth'}
EDITION = {PBC: 'New York, Henry Holt, and London, Macmillan, 1892 (the title page)',
           WTB: 'Longmans, Green, and Co., New York, the New Impression of 1912 (first edition February 1897)',
           VRE: 'Longmans, Green, and Co., New York, the impression of 1917 (first published 1902)',
           PRAG: 'Longmans, Green, and Co., 1907 (the file names no imprint)',
           PU: 'Longmans, Green, and Co., 1909 (the title page gives the year)',
           MT: 'Longmans, Green, and Co., 1909 (the preface is dated August 1909)'}

# ───────────────────────── Unit dates (rule 13) ─────────────────────────
# Each unit's basis. A note giving the first printing is read here before it is stripped; where a note gives
# no printing, or the unit gathers pieces of several years, the date is the book's year or the year all its
# words were in print, and the basis says PENDING.
BASIS = {
    'pbc': 'First published 1892 (New York, Henry Holt; London, Macmillan), his abridgement of The Principles of '
           'Psychology (1890).',
    'wtb-preface': 'Dated December 1896; first published with the book, February 1897 (this text the New Impression '
                   'of 1912).',
    'wtb-e01': 'An address to the Philosophical Clubs of Yale and Brown; first printed in the New World, June 1896 '
               '(the essay\'s note); collected 1897.',
    'wtb-e02': 'An address to the Harvard Young Men\'s Christian Association; first printed in the International '
               'Journal of Ethics, October 1895 (the essay\'s note); collected 1897.',
    'wtb-e03': 'Pieces of two printings (the essay\'s note): to its page 75, extracts from an article in Mind, July '
               '1879; thereafter an address of 1880 printed in the Princeton Review, July 1882; dated 1882, the year '
               'all its words were in print (PENDING); collected 1897.',
    'wtb-e04': 'An address to the Unitarian Ministers\' Institute, Princeton, Mass., 1881; first printed in the '
               'Unitarian Review, October 1881 (the essay\'s note); collected 1897.',
    'wtb-e05': 'An address to the Harvard Divinity Students; first printed in the Unitarian Review, September 1884 '
               '(the essay\'s note); collected 1897.',
    'wtb-e06': 'An address to the Yale Philosophical Club; first printed in the International Journal of Ethics, '
               'April 1891 (the essay\'s note); collected 1897.',
    'wtb-e07': 'A lecture before the Harvard Natural History Society; first printed in the Atlantic Monthly, October '
               '1880 (the essay\'s note); collected 1897.',
    'wtb-e08': 'No note gives a first printing; dated 1897, the book\'s first edition (PENDING).',
    'wtb-e09': 'Reprinted from Mind, April 1882 (the essay\'s note); collected 1897.',
    'wtb-e10': 'Pieces of three printings (the essay\'s note): Scribner\'s Magazine, March 1890; the Forum, July 1892; '
               'the President\'s Address to the Society for Psychical Research, Proceedings, June 1896; dated 1896, '
               'the year all its words were in print (PENDING); collected 1897.',
    'vre': 'The Gifford Lectures on Natural Religion, Edinburgh, 1901-1902; first published 1902 (this text the '
           'impression of 1917).',
    'vre-preface': 'Dated March 1902; first published 1902 (this text the impression of 1917).',
    'prag': 'Lectures at the Lowell Institute, Boston, November-December 1906, and Columbia University, January '
            '1907; first published 1907.',
    'prag-preface': 'Dated April 1907; first published 1907.',
    'pu': 'The Hibbert Lectures at Manchester College; first published 1909.',
    'pu-appa': 'Reprinted from the Journal of Philosophy, Psychology, and Scientific Methods, vol. ii, 1905 (the '
               'appendix\'s note); collected 1909.',
    'pu-appb': 'His President\'s Address before the American Psychological Association, December 1904; reprinted '
               'from the Psychological Review, vol. xii, 1905 (the appendix\'s note); collected 1909.',
    'pu-appc': 'No note gives a first printing; dated 1909, the book\'s year (PENDING).',
    'mt-preface': 'Dated August 1909; first published 1909.',
    'mt-c01': 'Read before the Aristotelian Society, December 1884; first published in Mind, vol. x (1885) (the '
              'chapter\'s note); collected 1909.',
    'mt-c02': 'From a presidential address before the American Psychological Association; first printed in the '
              'Psychological Review, vol. ii (1895) (the chapter\'s note); collected 1909.',
    'mt-c03': 'Reprinted from Mind, vol. xiii, N. S. (October 1904), with interpolations from a later article in '
              'Mind, vol. xiv (the chapter\'s note); dated 1904 (PENDING: the year of vol. xiv is not given); '
              'collected 1909.',
    'mt-c04': 'Extract from "A World of Pure Experience," Journal of Philosophy, September 29, 1904 (the chapter\'s '
              'note); collected 1909.',
    'mt-c05': 'Reprinted from the Journal of Philosophy, Psychology and Scientific Methods, March 2, 1905 (the '
              'chapter\'s note); collected 1909.',
    'mt-c06': 'Reprinted from the Journal of Philosophy, July 18, 1907 (the chapter\'s note); collected 1909.',
    'mt-c07': 'Section I reprinted from the Journal of Philosophy, August 15, 1907; section II written March 1909 '
              '(the chapter\'s notes); dated 1909, the year all its words were in print (PENDING).',
    'mt-c08': 'Reprinted from the Philosophical Review, January 1908 (the chapter\'s note); collected 1909.',
    'mt-c09': 'Remarks at the American Philosophical Association, Cornell University, December 1907 (the chapter\'s '
              'note gives no printing); dated 1909, the book\'s year (PENDING).',
    'mt-c10': 'First printed as "Truth versus Truthfulness" in the Journal of Philosophy (the chapter\'s note gives '
              'no year); dated 1909, the book\'s year (PENDING).',
    'mt-c11': 'Reprinted from the Journal of Philosophy, 1906 (the chapter\'s note); collected 1909.',
    'mt-c12': 'Reprinted from the Journal of Philosophy, December 3, 1908 (the chapter\'s note); collected 1909.',
    'mt-c13': 'No note gives a first printing; dated 1909, the book\'s year (PENDING).',
    'mt-c14': 'No note gives the chapter\'s first printing; dated 1909, the book\'s year (PENDING).',
    'mt-c15': 'No note gives a first printing (written after the proofs of the rest); dated 1909, the book\'s year '
              '(PENDING).',
}

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal or None): from the start literal's first character to the end literal's
# last, or to the last non-space before the envelope's end; the start unique in the envelope, the end unique from
# the start onward. A strip of one literal names it twice.
STRIPS = {
    PBC: [('title_page', '_BRIEFER COURSE_', '_Electrotyper and Printer_,\n                               New York.'),
          ('contents', 'CONTENTS.\n\n\nCHAPTER I.', 'States of consciousness\nthemselves are not verifiable facts, 467.'),
          # The edition's end mark after the Epilogue (rule 9).
          ('end_mark', 'THE END.', 'THE END.'),
          ('index', 'INDEX.\n\n\nAbstract ideas', 'WUNDT, 11, 18, 25, 58, 122, 123, 125, 127, 220, 281'),
          # Every note body, the author's own included (rule 2), to the envelope's end.
          ('notes_section', 'FOOTNOTES:\n', None)],
    WTB: [
          ('producer_line', 'Produced by Al Haines. (This file', 'generously made available by The Internet Archive.)'),
          ('title_page', 'THE WILL TO BELIEVE\n\n\nAND OTHER ESSAYS IN', 'November, 1911, November, 1912'),
          ('contents', 'CONTENTS.\n\n                ', '. . . . . . . . . . . . . . . . . . . . . . . . . . . . .  329'),
          # His note appended to On Some Hegelisms, printed after its numbered theses (rules 2, 15).
          ('appended_note', 'NOTE.--Since the preceding article was written', 'mood\nof vertiginous amazement at a meaningless infinity.'),
          ('index', 'INDEX.\n\n\n  ABSOLUTISM', '  Zöllner, 15.'),
          ('publisher_list', 'By the Same Author', 'Mifflin Co.  1885.'),
          ('transcribers_note', "Transcriber's notes:", None)],
    VRE: [('title_page', 'The Varieties of Religious Experience\n\n                         A Study in Human Nature',
           'Calcutta, and Madras\n\n                                   1917'),
          ('contents', 'CONTENTS\n\n\nPreface.', 'Index.\nFootnotes'),
          # The producer's placeholder for the title page (rules 1, 9).
          ('title_page', '[Title Page]', '[Title Page]'),
          # The heading of the Appendix to Lectures IV and V and the edition's page reference under it (rules 3, 9,
          # 15); the cases it prints stay, as the author quoting (rule 7).
          ('appendix_heading', 'Appendix\n\n\n(See note to p. 121.)', 'Appendix\n\n\n(See note to p. 121.)'),
          ('index', 'INDEX.\n\n\nAbsolute, oneness', 'YOUNG, 256.'),
          ('notes_section', 'FOOTNOTES\n\n\n    1 As with', None)],
    PRAG: [('producer_line', 'Produced by Steve Harris, Charles Franks', 'Distributed Proofreading Team'),
           ('title_page', 'PRAGMATISM\n\nA New Name for Some Old Ways of Thinking', 'By William James'),
           ('contents', 'Contents\n\nLecture I', "'tough' types of religion. Pragmatism mediates."),
           # The producer's placeholder for the figure he prints in Lecture VII (brief: figure placeholders stripped).
           ('illustration', "[Figure of\na 'Star of David']", "[Figure of\na 'Star of David']"),
           ('end_mark', 'The End', 'The End')],
    PU: [('title_page', 'A PLURALISTIC UNIVERSE\n\n\nHibbert Lectures', 'BY WILLIAM JAMES\n\n\n\n\n1909'),
         ('contents', 'CONTENTS\n\n\nLECTURE I\n\nTHE TYPES OF PHILOSOPHIC THINKING 1', 'INDEX 401'),
         ('notes_section', 'NOTES\n\n\nLECTURE I\n\nNote 1, page 5.', '_Annales de Philosophie Chrétienne_, June,\n1906, p. 241.'),
         ('index', 'INDEX\n\n\nINDEX TO THE LECTURES', None)],
    MT: [('producer_line', 'Produced by Steve Harris, Charles Franks', 'Distributed Proofreading Team'),
         ('title_page', "THE MEANING OF TRUTH\n\nA SEQUEL TO 'PRAGMATISM'", 'By William James'),
         ('contents', 'CONTENTS\n\nI THE FUNCTION OF COGNITION', 'XV A DIALOGUE'),
         # His notes and postscript appended to chapters I, X and XIV, printed after their text (rules 2, 15).
         ('appended_note', 'NOTE.--The reader will easily see', "The next paper represents a somewhat broader grasp of the topic on the\nwriter's part."),
         ('appended_note', "NOTE. This paper was originally followed", "status as a property of our beliefs\nand opinions, and become recognized as a technical synonym for 'fact.'"),
         ('appended_note', 'P. S. Since the foregoing rejoinder was written', 'pp. 272-280 of the said article.')],
}

# ───────────────────────── Units ─────────────────────────
# Each unit: (unit id, division, date, basis key, heads, title note). heads: the heading paragraphs that open it,
# in order, each a literal alone on its lines (a note marker or footnote may follow it on its line), as
# 'literal', (category, literal) for a dedication or address (rule 6), or ('heading', literal, the words that
# follow it) where the literal alone recurs. title note: the dedication or address the unit title carries.
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI', 'XVII',
         'XVIII', 'XIX', 'XX', 'XXI', 'XXII', 'XXIII', 'XXIV', 'XXV', 'XXVI']
PBC_CHAPTERS = [
    ('INTRODUCTORY.', 'Introductory'), ('SENSATION IN GENERAL.', 'Sensation in General'), ('SIGHT.', 'Sight'),
    ('HEARING.', 'Hearing'),
    ('TOUCH, THE TEMPERATURE SENSE, THE MUSCULAR SENSE, AND PAIN.', 'Touch, the Temperature Sense, the Muscular Sense, and Pain'),
    ('SENSATIONS OF MOTION.', 'Sensations of Motion'), ('THE STRUCTURE OF THE BRAIN.', 'The Structure of the Brain'),
    ('THE FUNCTIONS OF THE BRAIN.', 'The Functions of the Brain'),
    ('SOME GENERAL CONDITIONS OF NEURAL ACTIVITY.', 'Some General Conditions of Neural Activity'), ('HABIT.', 'Habit'),
    ('THE STREAM OF CONSCIOUSNESS.', 'The Stream of Consciousness'), ('THE SELF.', 'The Self'),
    ('ATTENTION.', 'Attention'), ('CONCEPTION.', 'Conception'), ('DISCRIMINATION.', 'Discrimination'),
    ('ASSOCIATION.', 'Association'), ('THE SENSE OF TIME.', 'The Sense of Time'), ('MEMORY.', 'Memory'),
    ('IMAGINATION.', 'Imagination'), ('PERCEPTION.', 'Perception'), ('THE PERCEPTION OF SPACE.', 'The Perception of Space'),
    ('REASONING.', 'Reasoning'), ('CONSCIOUSNESS AND MOVEMENT.', 'Consciousness and Movement'), ('EMOTION.', 'Emotion'),
    ('INSTINCT.', 'Instinct'), ('WILL.', 'Will')]
WTB_ESSAYS = [
    ('THE WILL TO BELIEVE.', 'The Will to Believe', '1896'), ('IS LIFE WORTH LIVING?', 'Is Life Worth Living?', '1895'),
    ('THE SENTIMENT OF RATIONALITY.', 'The Sentiment of Rationality', '1882'),
    ('REFLEX ACTION AND THEISM.', 'Reflex Action and Theism', '1881'),
    ('THE DILEMMA OF DETERMINISM.', 'The Dilemma of Determinism', '1884'),
    ('THE MORAL PHILOSOPHER AND THE MORAL LIFE.', 'The Moral Philosopher and the Moral Life', '1891'),
    ('GREAT MEN AND THEIR ENVIRONMENT.', 'Great Men and Their Environment', '1880'),
    ('THE IMPORTANCE OF INDIVIDUALS.', 'The Importance of Individuals', '1897'),
    ('ON SOME HEGELISMS.', 'On Some Hegelisms', '1882'),
    ('WHAT PSYCHICAL RESEARCH HAS ACCOMPLISHED.', 'What Psychical Research Has Accomplished', '1896')]
VRE_LECTURES = [
    ('l01', 'LECTURE I. RELIGION AND NEUROLOGY.', 'Lecture I, Religion and Neurology'),
    ('l02', 'LECTURE II. CIRCUMSCRIPTION OF THE TOPIC.', 'Lecture II, Circumscription of the Topic'),
    ('l03', 'LECTURE III. THE REALITY OF THE UNSEEN.', 'Lecture III, The Reality of the Unseen'),
    ('l04-05', 'LECTURES IV AND V. THE RELIGION OF HEALTHY‐MINDEDNESS.', 'Lectures IV and V, The Religion of Healthy-Mindedness'),
    ('l06-07', 'LECTURES VI AND VII. THE SICK SOUL.', 'Lectures VI and VII, The Sick Soul'),
    ('l08', 'LECTURE VIII. THE DIVIDED SELF, AND THE PROCESS OF ITS UNIFICATION.',
     'Lecture VIII, The Divided Self, and the Process of Its Unification'),
    ('l09', 'LECTURE IX. CONVERSION.', 'Lecture IX, Conversion'),
    ('l10', 'LECTURE X. CONVERSION—CONCLUDED.', 'Lecture X, Conversion—Concluded'),
    ('l11-13', 'LECTURES XI, XII, AND XIII. SAINTLINESS.', 'Lectures XI, XII, and XIII, Saintliness'),
    ('l14-15', 'LECTURES XIV AND XV. THE VALUE OF SAINTLINESS.', 'Lectures XIV and XV, The Value of Saintliness'),
    ('l16-17', 'LECTURES XVI AND XVII. MYSTICISM.', 'Lectures XVI and XVII, Mysticism'),
    ('l18', 'LECTURE XVIII. PHILOSOPHY.', 'Lecture XVIII, Philosophy'),
    ('l19', 'LECTURE XIX. OTHER CHARACTERISTICS.', 'Lecture XIX, Other Characteristics'),
    ('l20', 'LECTURE XX. CONCLUSIONS.', 'Lecture XX, Conclusions')]
PRAG_LECTURES = ['The Present Dilemma in Philosophy', 'What Pragmatism Means',
                 'Some Metaphysical Problems Pragmatically Considered', 'The One and the Many',
                 'Pragmatism and Common Sense', "Pragmatism's Conception of Truth", 'Pragmatism and Humanism',
                 'Pragmatism and Religion']
PU_LECTURES = [('THE TYPES OF PHILOSOPHIC THINKING', 'The Types of Philosophic Thinking'),
               ('MONISTIC IDEALISM', 'Monistic Idealism'), ('HEGEL AND HIS METHOD', 'Hegel and His Method'),
               ('CONCERNING FECHNER', 'Concerning Fechner'),
               ('THE COMPOUNDING OF CONSCIOUSNESS', 'The Compounding of Consciousness'),
               ('BERGSON AND HIS CRITIQUE OF INTELLECTUALISM', 'Bergson and His Critique of Intellectualism'),
               ('THE CONTINUITY OF EXPERIENCE', 'The Continuity of Experience'), ('CONCLUSIONS', 'Conclusions')]
MT_CHAPTERS = [
    ('THE FUNCTION OF COGNITION', 'The Function of Cognition', '1885'), ('THE TIGERS IN INDIA', 'The Tigers in India', '1895'),
    ('HUMANISM AND TRUTH', 'Humanism and Truth', '1904'),
    ('THE RELATION BETWEEN KNOWER AND KNOWN', 'The Relation between Knower and Known', '1904'),
    ('THE ESSENCE OF HUMANISM', 'The Essence of Humanism', '1905'), ('A WORD MORE ABOUT TRUTH', 'A Word More about Truth', '1907'),
    ('PROFESSOR PRATT ON TRUTH', 'Professor Pratt on Truth', '1909'),
    ('THE PRAGMATIST ACCOUNT OF TRUTH AND ITS MISUNDERSTANDERS', 'The Pragmatist Account of Truth and Its Misunderstanders', '1908'),
    ('THE MEANING OF THE WORD TRUTH', 'The Meaning of the Word Truth', '1909'),
    ('THE EXISTENCE OF JULIUS CAESAR', 'The Existence of Julius Caesar', '1909'),
    ('THE ABSOLUTE AND THE STRENUOUS LIFE', 'The Absolute and the Strenuous Life', '1906'),
    ('PROFESSOR HEBERT ON PRAGMATISM', 'Professor Hebert on Pragmatism', '1908'),
    ("ABSTRACTIONISM AND 'RELATIVISMUS'", "Abstractionism and 'Relativismus'", '1909'),
    ('TWO ENGLISH CRITICS', 'Two English Critics', '1909'), ('A DIALOGUE', 'A Dialogue', '1909')]

DEDICATION = {
    WTB: 'To\n\nMy Old Friend,\n\nCHARLES SANDERS PEIRCE,\n\n  To whose philosophic comradeship in old times\n'
         '  and to whose writings in more recent years\n  I owe more incitement and help than\n  I can express or repay.',
    VRE: 'To\n\nC. P. G.\n\nIN FILIAL GRATITUDE AND LOVE',
    PRAG: 'To the Memory of John Stuart Mill\n\nfrom whom I first learned the pragmatic openness of mind and whom my\n'
          'fancy likes to picture as our leader were he alive to-day.'}
ADDRESS = "MEMBERS OF THE MINISTERS' INSTITUTE:"


def build_units():
    units = {PBC: [('wj-pbc-preface', 'Preface', '1892', 'pbc', ['PREFACE.'], None)], WTB: [], VRE: [], PRAG: [], PU: [], MT: []}
    for i, (head, title) in enumerate(PBC_CHAPTERS):
        heads = ([] if i else ['PSYCHOLOGY.']) + [f'CHAPTER {ROMAN[i]}.', head]
        units[PBC].append((f'wj-pbc-c{i + 1:02d}', f'Ch. {ROMAN[i]}, {title}', '1892', 'pbc', heads, None))
    units[PBC].append(('wj-pbc-epilogue', 'Epilogue: Psychology and Philosophy', '1892', 'pbc',
                       ['EPILOGUE.', 'PSYCHOLOGY AND PHILOSOPHY.'], None))
    units[WTB].append(('wj-wtb-preface', 'Preface', '1897', 'wtb-preface', [('dedication', DEDICATION[WTB]), 'PREFACE.'],
                       'dedicated "To My Old Friend, Charles Sanders Peirce"'))
    for i, (head, title, date) in enumerate(WTB_ESSAYS):
        heads = (['ESSAYS', 'IN', 'POPULAR PHILOSOPHY.'] if i == 0 else []) + [head]
        if i == 3:
            heads.append(('address', ADDRESS))
        units[WTB].append((f'wj-wtb-e{i + 1:02d}', title, date, f'wtb-e{i + 1:02d}', heads,
                           'addressed to the "Members of the Ministers\' Institute"' if i == 3 else None))
    units[VRE].append(('wj-vre-preface', 'Preface', '1902', 'vre-preface', [('dedication', DEDICATION[VRE]), 'PREFACE.'],
                       'dedicated "To C. P. G., in filial gratitude and love"'))
    for key, head, division in VRE_LECTURES:
        units[VRE].append((f'wj-vre-{key}', division, '1902', 'vre', [head], None))
    units[VRE].append(('wj-vre-postscript', 'Postscript', '1902', 'vre', ['POSTSCRIPT.'], None))
    units[PRAG].append(('wj-prag-preface', 'Preface', '1907', 'prag-preface', [('dedication', DEDICATION[PRAG]), 'Preface'],
                        'dedicated "To the Memory of John Stuart Mill"'))
    for i, title in enumerate(PRAG_LECTURES):
        heads = (['PRAGMATISM'] if i == 0 else []) + [f'Lecture {ROMAN[i]}', title]
        units[PRAG].append((f'wj-prag-l{i + 1:02d}', f'Lecture {ROMAN[i]}, {title}', '1907', 'prag', heads, None))
    for i, (head, title) in enumerate(PU_LECTURES):
        units[PU].append((f'wj-pu-l{i + 1:02d}', f'Lecture {ROMAN[i]}, {title}', '1909', 'pu',
                          [f'LECTURE {ROMAN[i]}', head], None))
    units[PU] += [('wj-pu-appa', 'Appendix A, The Thing and Its Relations', '1905', 'pu-appa',
                   ['APPENDICES', 'APPENDIX A', 'THE THING AND ITS RELATIONS'], None),
                  ('wj-pu-appb', 'Appendix B, The Experience of Activity', '1905', 'pu-appb',
                   ['APPENDIX B', 'THE EXPERIENCE OF ACTIVITY'], None),
                  ('wj-pu-appc', 'Appendix C, On the Notion of Reality as Changing', '1909', 'pu-appc',
                   ['APPENDIX C', 'ON THE NOTION OF REALITY AS CHANGING'], None)]
    units[MT].append(('wj-mt-preface', 'Preface', '1909', 'mt-preface', ['PREFACE'], None))
    for i, (head, title, date) in enumerate(MT_CHAPTERS):
        heads = (['THE MEANING OF TRUTH'] if i == 0 else []) + [('heading', ROMAN[i], head), head]
        units[MT].append((f'wj-mt-c{i + 1:02d}', f'Ch. {ROMAN[i]}, {title}', date, f'mt-c{i + 1:02d}', heads, None))
    return units


UNITS = build_units()
TOTAL_UNITS = {PBC: 28, WTB: 11, VRE: 16, PRAG: 9, PU: 11, MT: 16}

# ───────────────────────── Run-in lines kept in the text (rule 3) ─────────────────────────
# Section numerals printed as their own paragraph, each joined to its section's first paragraph by one line
# break; the subheads of Chapter XII likewise. Pinned per unit, in order.
SECTION_LINES = {
    'wj-wtb-e01': [f'{r}.' for r in ROMAN[:10]], 'wj-wtb-e02': [f'{r}.' for r in ROMAN[:4]], 'wj-wtb-e03': ['I.'],
    'wj-wtb-e06': [f'{r}.' for r in ROMAN[:5]],
    'wj-vre-l16-17': ['1.', '2.', '3.'],
    'wj-pu-appa': ROMAN[:6],
    'wj-mt-c05': ['II', 'III', 'IV'], 'wj-mt-c06': ['II'], 'wj-mt-c07': ['I', 'II'],
    'wj-mt-c08': ['FIRST MISUNDERSTANDING: PRAGMATISM IS ONLY A RE-EDITING OF POSITIVISM.',
                  'SECOND MISUNDERSTANDING: PRAGMATISM IS PRIMARILY AN APPEAL TO ACTION.',
                  'THIRD MISUNDERSTANDING: PRAGMATISTS CUT THEMSELVES OFF FROM THE RIGHT TO BELIEVE IN EJECTIVE REALITIES.',
                  'FOURTH MISUNDERSTANDING: NO PRAGMATIST CAN BE A REALIST IN HIS EPISTEMOLOGY.',
                  'FIFTH MISUNDERSTANDING: WHAT PRAGMATISTS SAY IS INCONSISTENT WITH THEIR SAYING SO.',
                  'SIXTH MISUNDERSTANDING: PRAGMATISM EXPLAINS NOT WHAT TRUTH IS, BUT ONLY HOW IT IS ARRIVED AT.',
                  'SEVENTH MINUNDERSTANDING: PRAGMATISM IGNORES THE THEORETICAL INTEREST.',
                  'EIGHTH MISUNDERSTANDING: PRAGMATISM IS SHUT UP TO SOLIPSISM.'],
    'wj-pbc-c12': ['A) THE SELF AS KNOWN.', 'B) THE SELF AS KNOWER.'],
}
# The Briefer Course's run-in headings: a paragraph opening with the producer's bold marks (=...=), after at most an
# enumerator or a quotation mark, its consecutive bold spans and a following "--" (or the punctuation printed after the
# closing mark, up to the next space) taken as one heading line
# (rule 3); the marks are stripped (rule 9). Bold spans inside a paragraph stay where printed (rule 1).
BOLD_SPAN = r"=[^=\n]+(?:\n[^=\n]+)*="
BOLD_RUNIN = re.compile(r"(?:\d\.?\) |')?" + BOLD_SPAN + r"(?:[ \t\n](?:\d\.?\) )?" + BOLD_SPAN + r")*'?(?:--|[,;:.!?)]+(?=\s))?")
# Short paragraphs kept as printed and protected with the opening words of the paragraph they head (rule 3):
# the two column titles of Lecture I's lists.
# A run-in line's body opens with a letter, a digit, an underscore, a bracket or a quotation mark, never with "--" or a
# comma: the heading line took everything printed with it.
RUNIN_BODY = re.compile(r'''[A-Za-z0-9_(\['"‘“]''')
LABELS = {'wj-prag-l01': ['THE TENDER-MINDED', 'THE TOUGH-MINDED']}

# ───────────────────────── Notes (rule 2) ─────────────────────────
NOTE_MARK = {PBC: re.compile(r'\[\d+\]'), WTB: re.compile(r'\[\d+\]'), VRE: re.compile(r'(?<=\S)\(\d+\)'),
             PRAG: None, PU: re.compile(r'\[\d+\]'), MT: None}
# 'line': bodies are paragraphs opening "[n]" at a line start, gathered at each essay's end; 'footnote': bodies
# "[Footnote...]" anywhere, to the balanced "]"; None: the bodies sit in the notes_section strip.
NOTE_STYLE = {PBC: None, WTB: 'line', VRE: None, PRAG: 'footnote', PU: 'footnote', MT: 'footnote'}
NOTE_LINE = re.compile(r'(?m)^\[\d+\]')
FOOTNOTE = re.compile(r'\[Footnote')
# The markers' numbering, a guard that needs no count: the stripped markers, in order, fall into runs that each count
# 1, 2, 3 … without a gap; the runs' lengths are pinned (the Varieties: one run, 1…363; a book whose notes restart by
# essay, lecture or page: one run each). 'line' note bodies carry the same runs by their "[n]" labels.
MARKER_RUNS = {PBC: [55], WTB: [1, 5, 2, 5, 10, 12, 3, 17, 1, 4, 2], VRE: [363],
               PU: [4, 13, 15, 4, 4, 3, 9, 1,  # the eight lectures
                    2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1, 1, 2]}  # the appendices, by page
# A printed defect in the bodies' labels (PENDING): the body opening with this literal is read as the number given.
BODY_LABEL_EXCEPTIONS = {WTB: {'[14] Principles of Psychology': 15}}
# The guard's own shapes, wider than the ledger's (round 3's F1): what guard_regions looks for, so that a ledger shape
# that narrows leaves its guard's regions where they were. A "[n]" with spaces in it; any "(n)" in the Varieties; any
# braced token on one line; any line of asterisks.
GUARD_NOTE_MARK = {PBC: re.compile(r'\[\s*\d[\d\s]*\]'), WTB: re.compile(r'\[\s*\d[\d\s]*\]'),
                   PU: re.compile(r'\[\s*\d[\d\s]*\]'), VRE: re.compile(r'\(\d+\)')}
GUARD_PAGE_MARKER = re.compile(r'\{[^{}\n]*\}')
GUARD_ASTERISKS = re.compile(r'(?m)^[ \t]*\*[* \t]*$')
# The Varieties' "(n)" that are not notes and stay (his enumerations, and a number inside a quotation), each pinned by
# its raw context, found once; an entry that is gone, or whose "(n)" is not in the kept text, fails (stale).
KEPT_ENUMERATIONS = {VRE: [
    'four things: (1)\ndefinitely statable', 'abstract principles; (2) definite facts', 'facts of sensation;\n(3) definite',
    'such facts; and (4) definite inferences', '(1) Mystical states, when well developed', '(2) No authority emanates from them',
    '(3) They break down the authority', 'In the Itgân (103) the']}
# Braced tokens kept as printed (the producer's subscripts, PENDING), per file, in order.
KEPT_BRACES = {PBC: ['{5}', '{2}']}
NOTES_EXPECTED = {PBC: (55, 0), WTB: (62, 62), VRE: (363, 0), PRAG: (0, 13), PU: (78, 26), MT: (0, 67)}

# ───────────────────────── Shapes stripped wherever found ─────────────────────────
PAGE_MARKER = re.compile(r'\{[ivxlc\d]+\}')                 # WTB: the producer's page numbers (rule 9)
ASTERISKS = re.compile(r'(?m)^[ \t]*\*(?:[ \t]+\*){4}[ \t]*$')  # PBC, WTB: asterisk lines (rule 9)
BOLD_MARK = re.compile(r'(?<!\s)=|=(?!\s)')                 # PBC: the producer's bold marks; " = " is an equals sign
ILLUSTRATION = re.compile(r'\[Illustration')                # PBC: figures and their captions (brief)
SHAPE_FILES = {'page_marker': (WTB,), 'asterisks': (PBC, WTB), 'bold_mark': (PBC,), 'illustration': (PBC,)}

# Tables and lists of numbers (rule 5), each by (first literal, last literal), from its first character to its last.
TABLES = {PBC: [
    ('Sensation of light          1/100', '"    "  sound,    }'),
    ('Tongue-tip                             1.1 mm.', 'Middle of back                        66.0 mm. (2.64 inches)'),
    ('Hirsch.   Hankel.  Exner.    Wundt.', 'Touch     0.182    0.1546   0.1337    0.213'),
    ('0.050   0.047   0.079', '0.050   0.047   0.079'), ('0.157   0.073   0.132', '0.157   0.073   0.132'),
    ('0.030   and   0.050;', '0.030   and   0.050;'), ('0.100   and   0.110;', '0.100   and   0.110;'),
    ('0.105   and   0.117;', '0.105   and   0.117;'), ('0.142   and   0.137;', '0.142   and   0.137;'),
    ('0.119   and   0.116;', '0.119   and   0.116;'), ('0.118   to   0.158 sec.', '0.118   to   0.158 sec.'),
    ('|   MATERIAL.       |      SOCIAL.', '|  or of Guilt.\n-----------+-------------------+-----------------------+---------------------')]}

# ───────────────────────── Producer joins ─────────────────────────
# Where a stripped paragraph (a figure, a table, a page marker, a footnote) sat inside a sentence, the blank line
# around it is the producer's page break, not his paragraph: the two sides are joined by one space (rules 1, 9).
# Found by shape at every strip site (the kept text before ends without a stop, the kept text after opens in lower
# case, or with "--" and lower case), and pinned here as (unit, the last 30 characters before, flattened), so a new or lost site fails.
PARAGRAPH_JOINS = {
    'wj-pbc-c03': ["ttish sphere formed by a tough"],
    'wj-pbc-c04': ["esemble the bony, and each has"],
    'wj-pbc-c07': ["_crura_, and through the"],
    'wj-pbc-c08': ["s incoherently and confusedly,", "half of the field of view, but"],
    'wj-pbc-c09': ["ignal to be, in two observers,", "lor from another was similarly", "n color from ten other colors,", "inary print from the letter Z,", "g until that letter appeared),", "twenty-five other words, from"],
    'wj-pu-appa': ["tried my own hand sketchily at", "ion), turns his back on finite", "hark back to it as 'that same", "the very notion of relation is", "ature is irrelevant to it. Any", "that 'such external relations", ", and yet in no way themselves", "medium of external relations;", "understand a complex _AB_,' he", "_ of transition, but says that", "specially space-conjunctions),"],
    'wj-pu-appb': ["h ausgeschlossen_'; and Royce,", "e _are_ only as we are active,", "ears as the _gestalt-qualität_", "The activity is, for example,", ". It is evident from this that", "s offhand as the bare illusory"],
    'wj-pu-appc': ["ction by combining his tychism"],
}

# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# G1's regions: every kind of text not his, each found by guard_regions() from its own landmarks or shapes, never
# from the ledger, each kind's count pinned (LEAK_EXPECTED):
# - envelope: the text outside the kit's envelope;
# - the literal strips' kinds: from a start landmark to the next landmark (LEAK_REGIONS below, landmarks other than
#   the ledger's end literals), trailing space removed;
# - page_marker, asterisks, bold_mark, illustration, note_marker: by shape, outside the regions above;
# - table: maximal runs of table-shaped lines (TABLE_LINE), less the kept display lines (KEPT_DISPLAY);
# - note: 'line' files, from each "[n]" at a line start to the next such start or the next landmark (a page-marker
#   line, a capitals paragraph, a front or back piece, the envelope's end); 'footnote' files, from each "[Footnote"
#   to its balanced "]".
# G2 takes the same regions (the envelope skipped) and adds the headings, found by shape (heading_regions).
LEAK_REGIONS = {
    PBC: [('title_page', '_BRIEFER COURSE_', 'PREFACE.\n\n\nIn preparing'),
          ('contents', 'CONTENTS.\n\n\nCHAPTER I.', 'PSYCHOLOGY.\n\n\n\n\nCHAPTER I.'),
          ('end_mark', 'revisable things.\n\n\nTHE END.', 'INDEX.\n\n\nAbstract'),
          ('index', 'INDEX.\n\n\nAbstract', 'FOOTNOTES:\n'),
          ('notes_section', 'FOOTNOTES:\n', None)],
    WTB: [('producer_line', 'Produced by Al Haines.', 'THE WILL TO BELIEVE\n\n\nAND OTHER'),
          ('title_page', 'THE WILL TO BELIEVE\n\n\nAND OTHER', 'To\n\nMy Old Friend,'),
          ('contents', 'CONTENTS.\n\n     ', '{1}\n\nESSAYS'),
          ('appended_note', 'NOTE.--Since the preceding', '[1] Reprinted from Mind, April, 1882.'),
          ('index', 'INDEX.\n\n\n  ABSOLUTISM', 'By the Same Author'),
          ('publisher_list', 'By the Same Author', '      *      *      *      *      *\n\n\nTranscriber'),
          ('transcribers_note', "Transcriber's notes:", None)],
    VRE: [('title_page', 'The Varieties of Religious Experience\n\n   ', 'CONTENTS\n\n\nPreface.'),
          ('contents', 'CONTENTS\n\n\nPreface.', '[Title Page]'),
          ('title_page', '[Title Page]', 'To\n\nC. P. G.'),
          ('appendix_heading', 'Appendix\n\n\n(See', '    CASE I. “My own experience'),
          ('index', 'INDEX.\n\n\nAbsolute, oneness', 'FOOTNOTES\n\n\n    1 As'),
          ('notes_section', 'FOOTNOTES\n\n\n    1 As', None)],
    PRAG: [('producer_line', 'Produced by Steve Harris', 'PRAGMATISM\n\nA New Name'),
           ('title_page', 'PRAGMATISM\n\nA New Name', 'To the Memory of John Stuart Mill'),
           ('contents', 'Contents\n\nLecture I', 'PRAGMATISM\n\n\n\n\nLecture I'),
           ('illustration', "[Figure of\na 'Star of David']", ' as a star, as two big triangles'),
           ('end_mark', 'you require.\n\n\nThe End', None)],
    PU: [('title_page', 'A PLURALISTIC UNIVERSE\n\n\n', 'CONTENTS\n\n\nLECTURE I'),
         ('contents', 'CONTENTS\n\n\nLECTURE I', 'LECTURE I\n\n\nTHE TYPES OF PHILOSOPHIC THINKING\n\nAs these'),
         ('notes_section', 'NOTES\n\n\nLECTURE I\n\nNote 1', 'APPENDICES\n\n\nAPPENDIX A'),
         ('index', 'INDEX\n\n\nINDEX TO THE LECTURES', None)],
    MT: [('producer_line', 'Produced by Steve Harris', "THE MEANING OF TRUTH\n\nA SEQUEL"),
         ('title_page', "THE MEANING OF TRUTH\n\nA SEQUEL", 'PREFACE\n\nTHE pivotal'),
         ('contents', 'CONTENTS\n\nI THE FUNCTION', 'THE MEANING OF TRUTH\n\n\n\nI\n'),
         ('appended_note', 'NOTE.--The reader will easily see', 'II\n\nTHE TIGERS IN INDIA'),
         ('appended_note', 'NOTE. This paper was originally', 'XI\n\nTHE ABSOLUTE AND'),
         ('appended_note', 'P. S. Since the foregoing', 'XV\n\nA DIALOGUE')],
}
# A table-shaped line: a gap of three or more spaces between two printed characters, a rule line, a column bar, or a
# brace closing a bracketed group at the line's end; the asterisk lines are their own kind and excluded.
TABLE_LINE = re.compile(r'(?m)^[ \t]*(?:\S.*?\S {3,}\S.*|[-+]{10,}|.*\|.*|.*[ \t]\}[ \t]*)$')
# Display lines kept as printed, which have a table's shape but are his formula (rule 1): unit -> literal.
KEPT_DISPLAY = {PBC: ['I + E      > P.']}
LEAK_EXPECTED = {
    PBC: {'envelope': 2, 'title_page': 1, 'contents': 1, 'end_mark': 1, 'index': 1, 'notes_section': 1, 'illustration': 64, 'table': 12, 'asterisks': 11, 'bold_mark': 530, 'note_marker': 55},
    WTB: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'appended_note': 1, 'index': 1, 'publisher_list': 1, 'transcribers_note': 1, 'dedication': 1, 'address': 1, 'note': 62, 'page_marker': 333, 'asterisks': 2, 'note_marker': 62},
    VRE: {'envelope': 2, 'title_page': 2, 'contents': 1, 'appendix_heading': 1, 'index': 1, 'notes_section': 1, 'dedication': 1, 'note_marker': 363},
    PRAG: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'illustration': 1, 'end_mark': 1, 'dedication': 1, 'note': 13},
    PU: {'envelope': 2, 'title_page': 1, 'contents': 1, 'notes_section': 1, 'index': 1, 'note': 26, 'note_marker': 78},
    MT: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'contents': 1, 'appended_note': 3, 'note': 67},
}
HEADING_SHAPE = re.compile(r"[^a-z]*[A-Z]{2}[^a-z]*")
HEADING_WORDS = 12
# A mixed-case heading's shape, for the standing-alone check: one to three capitalised words with no closing
# punctuation ("Appendix"), or a bare parenthesised page reference ("(See note to p. 121.)").
MIXED_HEADING = re.compile(r"[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}|\((?:See|Cf\.|Compare) [^()]*\)\.?")

# Every ledger category's span count, per file.
EXPECTED_LEDGER = {
    PBC: {'envelope': 2, 'title_page': 1, 'heading': 56, 'note_marker': 55, 'contents': 1, 'bold_mark': 530, 'illustration': 64, 'table': 12, 'asterisks': 11, 'end_mark': 1, 'index': 1, 'notes_section': 1},
    WTB: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'dedication': 1, 'page_marker': 333, 'heading': 14, 'note_marker': 62, 'note': 62, 'contents': 1, 'asterisks': 2, 'address': 1, 'appended_note': 1, 'index': 1, 'publisher_list': 1, 'transcribers_note': 1},
    VRE: {'envelope': 2, 'title_page': 2, 'contents': 1, 'dedication': 1, 'heading': 16, 'note_marker': 363, 'appendix_heading': 1, 'index': 1, 'notes_section': 1},
    PRAG: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'dedication': 1, 'heading': 18, 'contents': 1, 'note': 13, 'illustration': 1, 'end_mark': 1},
    PU: {'envelope': 2, 'title_page': 1, 'contents': 1, 'heading': 23, 'note_marker': 78, 'notes_section': 1, 'note': 26, 'index': 1},
    MT: {'envelope': 2, 'producer_line': 1, 'title_page': 1, 'heading': 32, 'note': 67, 'contents': 1, 'appended_note': 3},
}

# Join rule at strip sites (the kit's complement); numeric-paragraph guard (the kit's numeric_guard).
NUMERIC_KEPT = []

# Kept as printed, each checked present in the kept text as a paragraph: signatures and date lines (rule 6).
KEPT_PARAGRAPHS = {
    PBC: [], WTB: ['HARVARD UNIVERSITY, CAMBRIDGE, MASSACHUSETTS, December, 1896.'],
    VRE: ['HARVARD UNIVERSITY, March, 1902.'], PRAG: ['Harvard University, April, 1907.'], PU: [],
    MT: ['95 IRVING ST., CAMBRIDGE (MASS.), August, 1909.']}
# Brackets kept as printed (rule 4), each as flattened text, in order: unit-level inventory per file.
KEPT_BRACKETS = {
    PBC: ["[see below]", "[These have not yet been ascertained anatomically. Physiologically, however, the demonstration of special spots in the skin for feeling heat and cold is one of the most interesting discoveries of recent years. If one draw a pencil-point over the palm or cheek one will notice certain spots of sudden coolness. These are the cold-spots; the heat-spots are less easy to single out. Goldscheider, Blix, and Donaldson have made minute exploration of determinate tracts of skin and found the heat-and cold-spots thick-set and permanently distinct. Between them no temperature-sensation is excited by contact with a pointed cold or hot object. Mechanical and faradic irritation also excites in these points their specific feelings respectively.]", "[as M. Janet calls the waking woman]", "[Wigan's]"],
    WTB: ["[the word 'pretend' is surely here redundant]", "[a]", "[even though the belief be true, as Clifford on the same page explains]", "[These two sentences dogmatically deny the existence of the relatively independent physiological cycle of causation.]"],
    VRE: ["[They]", "[God]", "[him]", "[Details of ill‐health are given which I omit.]", "[the distress‐turns had usually recurred about two o’clock in the night]", "[and by this he seems to mean our popular Christianity]", "[our religious]", "[Yet]", "[my]", "[he had on more than one previous occasion seen subjectively a bright blaze of light]", "[the proselyting friend]", "[What he had seen had been a vision of the Virgin.]", "[also]", "[same]", "[But]", "[after that]", "[threw it]", "[of Port Royal]", "[aimé jusqù’à la folie]", "[for relics]", "[Just what “memory” and “self‐consciousness” mean in this connection is doubtful. They cannot be the faculties familiar to us in the lower life.]", "[certain books]", "[Here follows an account of his six months’ hesitation to break away from the conditions of his life at Bagdad, at the end of which he fell ill with a paralysis of the tongue.]", "[in dreams]", "[and give his reasons]", "[Man]", "[yet]", "[existence]", "[of a certain house]", "[to]", "[Compare p. 132 above.]"],
    PRAG: ["[Mr. Swift goes on]", "[The very presence of ill in the temporal order is the condition of the perfection of the eternal order, writes Professor Royce ('The World and the Individual,' II, 385).]", "[another of the cited cases]", "[pi rho alpha gamma mu alpha]", "[I am opposing, of course, that the theories HAVE been equally successful in their explanations of what is.]", "[But]", "[u lambda nu]", "[u lambda nu]"],
    PU: ["[_i.e._ the absolute]", "[thus]", "[_s/t_]", "[Please don't raise the question here of how these changes _come to pass_. The immediate condition is probably cerebral in every instance, but it would be irrelevant now to consider it, for now we are thinking only of results, and I repeat that the natural way of thinking of them is that which intellectualist criticism finds so absurd.]", "[_doesn't it make a difference to us onlookers, at least?_]", "[_Surely the meaning is to tell the truth about their relative position_.]", "[_Is it the 'intimacy' suggested by the little word 'of,' here, which I have underscored, that is the root of Mr. Bradley's trouble?_]", "[_surely they contribute to it all there is 'of' it!_]", "[_If 'irrational' here means simply 'non-rational,' or non-deducible from the essence of either term singly, it is no reproach; if it means 'contradicting' such essence, Mr. Bradley should show wherein and how_.]", "[_Why so, if they contribute only their surface? In such relations as 'on,' 'a foot away,' 'between,' 'next,' etc., only surfaces are in question_.]", "[_inwardly altered?_]", "[_i.e., a relation which can change without forcing its terms to change their nature simultaneously_]", "[_how far? farther than externally, yet not through and through?_]", "[_qualified how?--do their external relations, situations, dates, etc., changed as these are in the new whole, fail to qualify them 'far' enough?_]", "[_the word 'beside' seems here vital, as meaning a conjunction 'external' and therefore unintelligible_]"],
    MT: ["[do]", "[may]", "[Things of an unexperienceable nature may exist ad libitum, but they form no part of the material for philosophic debate.]", "[If the reader share the current antipathy to the word 'feeling,' he may substitute for it, wherever I use it, the word 'idea,' taken in the old broad Lockian sense, or he may use the clumsy phrase 'state of consciousness,' or finally he may say 'thought' instead.]", "[missing section]", "[then]", "[discomfort?]", "[Logic, I may say in passing, would seem to require Mr. Russell to believe them both at once, but he ignores this consequence, and considers that other people exist' and 'it is useful to believe that they do EVEN IF THEY DON'T,' must be identical and therefore substitutable propositions in the pragmatist mouth.]"],
}
STRAY_CLOSERS = {}

# Source defects kept as printed (PENDING, rule 10): (file, exact literal, what it is).
PENDING_NOTES = [
    (MT, '[missing section]', 'the producer\'s placeholder "[missing section]" (Ch. I); kept as printed'),
    (WTB, '[14] Principles of Psychology', 'the note after [14] is printed "[14]" again for 15 (Great Men and Their '
     'Environment); the notes are stripped'),
    (WTB, 'THE SENTIMENT OF RATIONALITY.[1]\n\nI.\n', 'The Sentiment of Rationality prints a section numeral "I." and '
     'no other; kept as printed'),
    (PRAG, '[pi rho\nalpha gamma mu alpha]', 'the producer\'s transliteration of a Greek word in brackets (Lecture II); '
     'kept as printed'),
    (PRAG, '"is essentially [u lambda\nnu]', 'the producer\'s transliteration of a Greek word in brackets, twice '
     '(Lecture VII); kept as printed'),
    (PBC, 'them by another, but of these\n', 'a sentence broken off before Fig. 48 ("…the discharges leave them by '
     'another, but of these", Ch. VIII): words lost in the source; kept as printed'),
    (PU, "external relations\n\n[Footnote 1: Once more", 'a footnote (Appendix A, "Once more, don\'t slip from logical into '
     'physical situations…") whose marker the file does not print; the note is stripped'),
    (MT, 'SEVENTH MINUNDERSTANDING', 'the seventh of Ch. VIII\'s run-in headings printed "MINUNDERSTANDING"; kept as '
     'printed'),
    (MT, 'V\n\nTHE ESSENCE OF HUMANISM', 'Ch. V prints sections II-IV, no "I"; Ch. VI prints "II" alone; kept as '
     'printed'),
]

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
    """True if s[x:y] is alone on its lines: only indentation before it; after it a newline, or a note marker or
    footnote that runs on from it on its line."""
    line_start = s.rfind('\n', 0, x) + 1
    return not s[line_start:x].strip() and (s[y] == '\n' or re.match(r'\[\d+\]\n| ?\[Footnote', s[y:]) is not None)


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


# ───────────────────────── Notes and shapes: the ledger's way ─────────────────────────

def number_runs(numbers, what):
    """The lengths of the runs `numbers` falls into, each run counting 1, 2, 3 … without a gap; raises, naming the
    place, at a number that neither continues its run nor opens a new one at 1."""
    runs = []
    for i, k in enumerate(numbers):
        if k == 1:
            runs.append(1)
        elif runs and k == runs[-1] + 1:
            runs[-1] = k
        else:
            raise ValueError(f'{what}: number {k} at position {i + 1} neither follows {runs[-1] if runs else "nothing"} '
                             f'nor opens a run at 1')
    return runs


def notes_to_ledger(n, s, start, end, ledger, covered, landmarks):
    """Note bodies and markers into the ledger. `landmarks`: raw offsets where a 'line' note must stop (unit
    headings, page-marker lines, other strips). Returns (bodies, markers, skipped)."""
    style, bodies, skipped = NOTE_STYLE[n], 0, Counter()
    if style == 'line':
        paras = paragraph_spans(s, start, end)
        i = 0
        while i < len(paras):
            x, y = paras[i]
            if NOTE_LINE.match(s, x) and not covered(x, y):
                last, j = y, i + 1
                while j < len(paras):
                    px, py = paras[j]
                    if NOTE_LINE.match(s, px) or px in landmarks or covered(px, py):
                        break
                    last, j = py, j + 1
                require(j == len(paras) or paras[j][0] in landmarks or NOTE_LINE.match(s, paras[j][0]) or
                        covered(*paras[j]), f'pg{n}: note at LF {ledger.line(x)} is followed by kept text')
                ledger.add(x, last, 'note')
                bodies += 1
                i = j
            else:
                i += 1
    elif style == 'footnote':
        for m in FOOTNOTE.finditer(s, start, end):
            y = balanced(s, m.start(), '[', ']', end)
            cat = covered(m.start(), y)
            if cat:
                skipped[cat] += 1
                continue
            ledger.add(m.start(), y, 'note')
            bodies += 1
    markers, numbers = 0, []
    if NOTE_MARK[n] is not None:
        for m in NOTE_MARK[n].finditer(s, start, end):
            cat = covered(m.start(), m.end())
            if cat:
                skipped[cat] += 1
                continue
            ledger.add(m.start(), m.end(), 'note_marker')
            numbers.append(int(re.search(r'\d+', m.group()).group()))
            markers += 1
        require(number_runs(numbers, f'pg{n}: note markers') == MARKER_RUNS[n],
                f'pg{n}: note markers run {number_runs(numbers, "markers")}, not the pinned runs')
    if style == 'line':  # the bodies' own labels carry the same runs
        labels = []
        for x, _, r in sorted(ledger, key=lambda e: e[0]):
            if r['category'] == 'note':
                fixed = [v for k, v in BODY_LABEL_EXCEPTIONS.get(n, {}).items() if s.startswith(k, x)]
                labels.append(fixed[0] if fixed else int(NOTE_LINE.match(s, x).group()[1:-1]))
        require(number_runs(labels, f'pg{n}: note bodies') == MARKER_RUNS[n], f'pg{n}: note bodies\' labels run '
                f'{number_runs(labels, "bodies")}, not the pinned runs')
        for k in BODY_LABEL_EXCEPTIONS.get(n, {}):
            unique(s, k, start, end)
    require((markers, bodies) == NOTES_EXPECTED[n], f'pg{n}: notes (markers, bodies) {(markers, bodies)}')
    return bodies, markers, dict(skipped)


def shapes_to_ledger(n, s, start, end, ledger, covered):
    """Page markers, asterisk lines, figures and the bold marks, wherever found outside other strips."""
    found = Counter()
    if n in SHAPE_FILES['illustration']:
        for m in ILLUSTRATION.finditer(s, start, end):
            y = balanced(s, m.start(), '[', ']', end)
            if not covered(m.start(), y):
                ledger.add(m.start(), y, 'illustration')
                found['illustration'] += 1
    for cat, shape in (('page_marker', PAGE_MARKER), ('asterisks', ASTERISKS), ('bold_mark', BOLD_MARK)):
        if n not in SHAPE_FILES[cat]:
            continue
        for m in shape.finditer(s, start, end):
            x, y = m.start(), m.end()
            if cat == 'asterisks':
                x = x + len(m.group()) - len(m.group().lstrip())
                y = x + len(s[x:y].rstrip())
            if not covered(x, y):
                ledger.add(x, y, cat)
                found[cat] += 1
    for first, last in TABLES.get(n, []):
        x = unique(s, first, start, end)
        y = unique(s, last, x, end) + len(last)
        require(not covered(x, y), f'pg{n}: table overlaps a strip: {first[:30]!r}')
        ledger.add(x, y, 'table')
        found['table'] += 1
    return dict(found)


# ───────────────────────── Guard regions: found apart from the ledger ─────────────────────────

def guard_regions(n, s, start, end):
    """G1 and G2 regions, from landmarks and shapes, never from the ledger: ([(x, y, kind)], headings)."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, nxt in LEAK_REGIONS[n]:
        x = unique(s, first, start, end)
        if kind == 'end_mark':
            x = s.index(kind == 'end_mark' and ('THE END.' if n == PBC else 'The End'), x)
        y = unique(s, nxt, x + 1, end) if nxt else end
        regions.append((x, x + len(s[x:y].rstrip()), kind))

    def outside(x, y):
        return all(y <= a or x >= b for a, b, _ in regions)

    for kind, unit_id in (('dedication', None),):
        if n in DEDICATION:
            x = unique(s, DEDICATION[n], start, end)
            regions.append((x, x + len(DEDICATION[n]), 'dedication'))
    if n == WTB:
        x = unique(s, ADDRESS, start, end)
        regions.append((x, x + len(ADDRESS), 'address'))
    if n in SHAPE_FILES['illustration']:
        for m in re.finditer(r'\[Illustration[:\]]', s[start:end]):
            x = start + m.start()
            if outside(x, x + 1):
                regions.append((x, balanced(s, x, '[', ']', end), 'illustration'))
    # Notes.
    style = NOTE_STYLE[n]
    if style == 'line':
        starts = [m.start() for m in NOTE_LINE.finditer(s, start, end) if outside(m.start(), m.end())]
        paras = paragraph_spans(s, start, end)
        marks = sorted([x for x, y in paras if re.fullmatch(r'\{[ivxlc\d]+\}', s[x:y])] +
                       [x for x, y in paras if HEADING_SHAPE.fullmatch(s[x:y]) and sum(c.isalpha() for c in s[x:y]) >= 3] +
                       [x for x, _, k in regions if k != 'envelope'] + [end])
        for i, x in enumerate(starts):
            nxt = min(starts[i + 1:i + 2] + [q for q in marks if q > x])
            regions.append((x, x + len(s[x:nxt].rstrip()), 'note'))
    elif style == 'footnote':
        for m in re.finditer(r'\[Footnote', s[start:end]):
            x = start + m.start()
            if outside(x, x + 1):
                regions.append((x, balanced(s, x, '[', ']', end), 'note'))
    # Tables: maximal runs of table-shaped lines outside the regions above, less the kept display lines.
    if n in TABLES:
        kept = KEPT_DISPLAY.get(n, [])
        block = None
        for m in TABLE_LINE.finditer(s, start, end):
            text = m.group().strip()
            x = m.start() + len(m.group()) - len(m.group().lstrip())
            y = x + len(text)
            if not outside(x, y) or text in kept or ASTERISKS.fullmatch(m.group()):
                continue
            if block and s[block[1]:x].count('\n') == 1 and not s[block[1]:x].strip():
                block[1] = y
            else:
                if block:
                    regions.append((block[0], block[1], 'table'))
                block = [x, y]
        if block:
            regions.append((block[0], block[1], 'table'))
    # Page markers and asterisk lines by the guard's own, wider shapes (never the ledger's).
    for kind, shape in (('page_marker', GUARD_PAGE_MARKER), ('asterisks', GUARD_ASTERISKS)):
        if n in SHAPE_FILES[kind]:
            for m in shape.finditer(s, start, end):
                x = m.start() + len(m.group()) - len(m.group().lstrip())
                y = x + len(m.group().strip())
                if y > x and outside(x, y):
                    regions.append((x, y, kind))
    if n in SHAPE_FILES['bold_mark']:
        for m in re.finditer(r'=', s[start:end]):
            x = start + m.start()
            if outside(x, x + 1) and not (s[x - 1].isspace() and s[x + 1].isspace()):
                regions.append((x, x + 1, 'bold_mark'))
    # Note markers by the guard's own shape, less the pinned kept enumerations (each found once; stale fails).
    if n in GUARD_NOTE_MARK:
        kept_at = set()
        for context in KEPT_ENUMERATIONS.get(n, []):
            at = unique(s, context, start, end) + context.index('(')
            require(outside(at, at + 1), f'pg{n}: a kept enumeration is inside a stripped region (stale): {context!r}')
            kept_at.add(at)
        seen = set()
        for m in GUARD_NOTE_MARK[n].finditer(s, start, end):
            if m.start() in kept_at:
                seen.add(m.start())
            elif outside(m.start(), m.end()):
                regions.append((m.start(), m.end(), 'note_marker'))
        require(seen == kept_at, f'pg{n}: a kept enumeration is not a "(n)" (stale)')
    found = Counter(k for _, _, k in regions)
    want = LEAK_EXPECTED.get(n)
    require(dict(found) == want, f'pg{n}: guard regions {dict(found)}')
    GUARD_NOTES.setdefault(n, {})['regions'] = dict(found)
    return sorted(regions)


def heading_regions(n, s, units, regions):
    """G2's headings, found by shape: from each unit's start, every paragraph outside the other regions while it is a
    heading's shape: one line of at most HEADING_WORDS words, with no lower-case letter or no closing punctuation (a
    trailing note marker or footnote set aside), until the first that is not, or that is a kept section line."""
    heads = []
    for u in units:
        for x, y in paragraph_spans(s, u['start'], u['end']):
            if any(a <= x < b for a, b, _ in regions):
                continue
            t = re.sub(r'\[\d+\]$|\s*\[Footnote[\s\S]*$', '', s[x:y])
            if ('\n' in t or len(t.split()) > HEADING_WORDS or t in SECTION_LINES.get(u['unit_id'], [])
                    or (re.search(r'[a-z]', t) and re.search(r'[.,;:!?"\'”]$', t))):
                break
            heads.append((x, x + len(t), 'heading'))
    return heads


# ───────────────────────── Rendering: producer joins and run-in lines ─────────────────────────

def join_candidates(retained, seams):
    """The gaps where a blank line left by a strip falls inside a sentence: [(gap start, gap end, the last 30
    characters before, flattened)], each gap once (two strips in one gap give one gap). Inside a sentence: the kept
    text before ends in a letter, digit, comma or semicolon, and the kept text after opens with a lower-case letter,
    or with "--" and a lower-case letter."""
    out = []
    for p, _ in seams:
        lt, rt = retained[:p].rstrip(), retained[p:].lstrip()
        a, b = len(lt), len(retained) - len(rt)
        if (lt and rt and re.search(r'\n[ \t]*\n', retained[a:b]) and re.match(r'[\w,;]', lt[-1])
                and (rt[0].islower() or re.match(r'--[a-z]', rt))):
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


def join_runins(uid, text, bold_lines):
    """Each section line (SECTION_LINES) joined to its section's first paragraph by one line break; each run-in bold
    heading made the first line of its paragraph. Only white space changes. Returns (text, run-in lines)."""
    paras = text.split('\n\n')
    expected = list(SECTION_LINES.get(uid, []))
    bold = list(bold_lines)
    out, lines, i = [], [], 0
    while i < len(paras):
        p = paras[i]
        if expected and p == expected[0]:
            require(i + 1 < len(paras), f'{uid}: section line {p!r} has no text')
            line, nxt = expected.pop(0), paras[i + 1]
            if bold and nxt.startswith(bold[0]):  # a subhead and the run-in heading after it share one line
                line, nxt = line + ' ' + bold[0], nxt[len(bold.pop(0)):].lstrip()
                require(bool(nxt), f'{uid}: run-in heading without its text: {line!r}')
            lines.append(line)
            out.append(line + '\n' + nxt)
            i += 2
            continue
        if bold and p.startswith(bold[0]):
            h = bold.pop(0)
            rest = p[len(h):].lstrip()
            lines.append(h)
            if rest:
                out.append(h + '\n' + rest)
                i += 1
            else:  # a bold paragraph standing whole: joined to the paragraph after it, as a section line
                require(i + 1 < len(paras), f'{uid}: run-in heading without its text: {h!r}')
                out.append(h + '\n' + paras[i + 1])
                i += 2
            continue
        out.append(p)
        i += 1
    require(not expected and not bold, f'{uid}: run-in lines not found: {(expected + bold)[:2]}')
    for p in out:  # a run-in line's shape: "--" only at its end; its body opens with a word, a numeral or a quotation
        if '\n' in p:
            line, body = p.split('\n', 1)
            require(not re.search(r'--.', line) and RUNIN_BODY.match(body), f'{uid}: run-in line out of shape: {p[:80]!r}')
    joined = '\n\n'.join(out)
    require(compact(joined) == compact(text), f'{uid}: run-in join changed text')
    return joined, lines


def bold_headings(s, ledger, a, b, covered):
    """The run-in bold headings opening the paragraphs of s[a:b], as their flattened text with the marks removed."""
    out = []
    for x, y in paragraph_spans(s, a, b):
        cat = covered(x, x + 1)
        if cat not in (None, 'bold_mark'):
            continue
        m = BOLD_RUNIN.match(s, x, y)
        if m:
            out.append(flat(m.group().replace('=', '')))
    return out


def short_entry(text, label):
    """A protected label: the label's paragraph with as many opening words of the next paragraph as make it unique."""
    at = [m.start() for m in re.finditer(r'(?:^|(?<=\n\n))' + re.escape(label) + r'\n\n', text)]
    require(len(at) == 1, f'label {label!r} found {len(at)} times as a paragraph')
    end = at[0] + len(label)
    for m in re.finditer(r'\S+', text[end + 2:]):
        entry = text[at[0]:end + 2 + m.end()]
        if len(re.findall('(?=' + re.escape(entry) + ')', text)) == 1:
            return entry
    raise ValueError(f'no unique entry for label {label!r}')


# ───────────────────────── Contamination ─────────────────────────
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Footnote', 'FOOTNOTE', '[Illustration', 'Transcriber',
                'Produced by', 'Distributed Proofreading', 'Internet Archive']
CONTAMINATION = {
    PBC: {'title_page': ['Electrotyper', 'MACMILLAN AND CO.', 'HENRY HOLT'], 'contents': ['Psychology defined; psychology'],
          'end_mark': ['THE END'], 'index': ['Abstract ideas, 240'], 'notes_section': ['Vorlesungen', 'Golding Bird', 'Auzoux'],
          'note_marker': ['[1]', '[2]'], 'illustration': ['FIG.', 'after Huguenin'], 'bold_mark': ['=W', '=T'],
          'asterisks': ['*       *'], 'table': ['Tongue-tip', 'Hirsch.', 'MATERIAL.', '1/100', '0.1505']},
    WTB: {'producer_line': ['Al Haines'], 'title_page': ['NEW IMPRESSION', 'FOURTH AVENUE'], 'dedication': ['My Old Friend'],
          'contents': ['Pascal\'s wager, 5.'], 'appended_note': ['nitrous-oxide', 'vertiginous amazement'],
          'index': ['ABSOLUTISM, 12'], 'publisher_list': ['By the Same Author', 'Crown 8vo'],
          'transcribers_note': ['FAQ-V-99'], 'page_marker': ['{1}', '{vii}'], 'address': ["MINISTERS' INSTITUTE"],
          'note': ['Reprinted from Mind', 'New World, June', 'Liberty, Equality, Fraternity'], 'note_marker': ['[1]', '[2]'],
          'asterisks': ['*    *']},
    VRE: {'title_page': ['Gifford Lectures on Natural Religion Delivered', '[Title Page]', 'Madras'],
          'contents': ['Footnotes'], 'dedication': ['C. P. G.', 'FILIAL'], 'index': ['oneness with the, 419'],
          'notes_section': ['fons et origo', 'Tertium Quid'], 'note_marker': ['(279)', '(363)'],
          'appendix_heading': ['See note to p. 121']},
    PRAG: {'producer_line': ['Steve Harris'], 'title_page': ['A New Name for Some Old Ways'], 'dedication': ['John Stuart Mill'],
           'contents': ['Chesterton quoted.'], 'end_mark': ['The End'], 'illustration': ['Star of David'], 'note': ['Human\nSubmission', 'Personal Idealism, p. 60']},
    PU: {'title_page': ['Hibbert Lectures at Manchester'], 'contents': ['Our age is growing philosophical again, 3.'],
         'notes_section': ['Note 1, page'], 'index': ['INDEX TO THE LECTURES'], 'note': ['Reprinted from the _Journal'],
         'note_marker': ['[1]', '[2]']},
    MT: {'producer_line': ['Steve Harris'], 'title_page': ["A SEQUEL TO 'PRAGMATISM'"], 'contents': ['CONTENTS'],
         'appended_note': ['This paper was originally followed', 'P. S.', 'The defects in this earlier account'],
         'note': ['Aristotelian\nSociety', 'Albany Review']},
}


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

    # 2. Units and their headings (a dedication or address is stripped to the unit title, rule 6).
    units, lo = [], start
    for uid, division, date, basis, heads, note in UNITS[n]:
        offsets, printed = [], []
        for h in heads:
            if isinstance(h, tuple) and h[0] in ('dedication', 'address'):
                x = unique(s, h[1], lo, end)
                require(alone(s, x, x + len(h[1])), f'{uid}: {h[0]} not alone on its lines')
                ledger.add(x, x + len(h[1]), h[0])
                text = h[1]
            else:
                text, follows = (h[1], h[2]) if isinstance(h, tuple) else (h, None)
                x = heading_at(s, text, lo, end, covered, follows)
                ledger.add(x, x + len(text), 'heading')
            offsets.append(x)
            printed.append(text)
            lo = x + len(text)
        require(offsets == sorted(offsets), f'{uid}: headings out of order')
        title = f'{WORK[n]}, {division}' + (f' ({note})' if note else '')
        units.append(dict(unit_id=uid, work=WORK[n], division=division, title=title, locator=f'{WORK[n]} ({date}), {division}',
                          date=date, basis=basis, start=offsets[0], headings=printed))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. Shapes: figures, page markers, asterisk lines, bold marks, tables.
    shapes = shapes_to_ledger(n, s, start, end, ledger, covered)

    # 4. Notes, every one (rule 2): bodies and markers. A 'line' note stops at a unit heading, a page-marker line or
    # another strip.
    landmarks = {u['start'] for u in units} | {x for x, _, r in ledger if r['category'] not in ('envelope',)}
    for x, y in paragraph_spans(s, start, end):
        if PAGE_MARKER.fullmatch(s[x:y]):
            landmarks.add(x)
    bodies, markers, skipped = notes_to_ledger(n, s, start, end, ledger, covered, landmarks)
    ledger.check_overlap()

    # 5. Each unit's kept text: the kit's complement (the join rule and its guard inside it), the producer's joins,
    # paragraphs flattened, run-in lines joined.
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
        bold = bold_headings(s, ledger, u['start'], u['end'], covered) if n == PBC else []
        text, lines = join_runins(uid, text, bold)
        for line in lines:  # every run-in line opens its paragraph once, its text on the next line
            require(len(re.findall('(?:^|\n\n)' + re.escape(line) + '\n(?=\\S)', text)) == 1,
                    f'{uid}: run-in line not joined to its text once: {line[:40]!r}')
        labels = LABELS.get(uid, [])
        shorts = [short_entry(text, q) for q in labels]
        last_paragraph = text.rsplit('\n\n', 1)[-1]
        require(all(q != last_paragraph for q in labels), f'{uid}: a label ends the unit')
        # Every single-line paragraph of a heading's shape left in the text is a label (no heading survives alone).
        for p in text.split('\n\n'):
            if '\n' not in p and len(p.split()) <= HEADING_WORDS and (
                    HEADING_SHAPE.fullmatch(p) or MIXED_HEADING.fullmatch(p) or re.fullmatch(r'[IVXL]+\.?|\d+\.', p)):
                require(p in labels, f'{uid}: a heading-shaped paragraph standing alone: {p!r}')
        cursor = u['start']
        for para in text.split('\n\n'):
            head = para.split()[0] if para.split() else ''
            at = s.find(head, cursor, u['end'])
            cursor = at + len(head) if at >= 0 else cursor
            paragraphs.append((uid, ledger.line(at) if at >= 0 else None, para))
        # Block quotations (the brief): raw paragraphs of the unit, outside every strip, each of whose lines is
        # indented by two or more spaces. Counted for the Detective's later reading; they stay.
        quotes = [(x, y) for x, y in paragraph_spans(s, u['start'], u['end']) if not covered(x, y) and
                  all(re.match(r'[ \t]{2,}\S', ln) for ln in s[s.rfind('\n', 0, x) + 1:y].split('\n') if ln.strip())]
        clean.extend([f'[[unit {uid} | {u["title"]}]]', text])
        bodies_out.append(text)
        unit_report.append(dict(unit_id=uid, work=u['work'], title=u['title'], locator=u['locator'], date=u['date'],
                                basis=BASIS[u['basis']], lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()), run_in_titles=lines,
                                labels=labels, protected_shorts=shorts,
                                block_quotations=dict(count=len(quotes), words=sum(len(s[x:y].split()) for x, y in quotes))))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 6. The kit's guards, over regions found apart from the ledger.
    regions = guard_regions(n, s, start, end)
    head_regions = heading_regions(n, s, units, regions)
    leak = leak_guard(s, [(u['start'], u['end']) for u in units], regions, bodies_out)
    site_shapes = {'note_marker': re.compile(r'\(\d+\)' if n == VRE else r'\[\d+\]'), 'page_marker': PAGE_MARKER,
                   'bold_mark': re.compile('='), 'illustration': re.compile(r'\[(?:Illustration|Figure of)[\s\S]*\]'),
                   'note': re.compile(r'\[\d+\][\s\S]*|\[Footnote[\s\S]*\]'), 'asterisks': ASTERISKS}
    sites = site_exact(s, ledger, [r for r in regions if r[2] != 'envelope'] + head_regions, body, site_shapes)
    GUARD_NOTES[n].update(leak=leak, sites=sites)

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

    # 8. Contamination: per-category terms, then every stripped heading (and each of its lines) as an exact term.
    terms = dict(CONTAMINATION[n], envelope=COMMON_TERMS)
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip: {set(terms) - set(counts)}')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    heading_terms = set()
    for a, b, r in ledger:
        if r['category'] in ('heading', 'dedication', 'address'):
            h = s[a:b]
            heading_terms.add(flat(h))
            heading_terms.update(flat(p) for p in h.split('\n') if p.strip())
    paragraph_set = {flat(p) for p in body.split('\n\n')} | {flat(ln) for p in body.split('\n\n') for ln in p.split('\n')}
    # A chapter numeral stripped as a heading may also be a section numeral kept as a run-in line (rule 3).
    kept_lines = {line for u in units for line in SECTION_LINES.get(u['unit_id'], [])}
    heading_hits = sorted(t for t in heading_terms - kept_lines if t in paragraph_set or (len(t) > 25 and t in body))
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS[n]:
        require(p in paragraph_set, f'pg{n}: kept paragraph missing {p!r}')

    # 8b. None of the stripped marks' shapes survives in the kept text, outside the pinned exemptions (round 3's F1):
    # a numbered bracket, a braced token, a line of asterisks; in the Varieties, any "(n)" but the kept enumerations.
    left = re.findall(r'\[\s*\d[\d\s]*\]', body)
    require(not left, f'pg{n}: note markers left in the kept text: {left[:5]}')
    left = re.findall(r'\{[^{}\n]*\}', body)
    require(left == KEPT_BRACES.get(n, []), f'pg{n}: braced tokens in the kept text: {left[:5]}')
    left = [p for p in body.split('\n\n') if re.fullmatch(r'\*[* ]*', p)]
    require(not left, f'pg{n}: asterisk lines left in the kept text: {left[:3]}')
    if n in KEPT_ENUMERATIONS:
        flat_body = flat(body)
        left = re.findall(r'\(\d+\)', body)
        want = [re.search(r'\(\d+\)', c).group() for c in KEPT_ENUMERATIONS[n]]
        require(left == want and all(flat(c) in flat_body for c in KEPT_ENUMERATIONS[n]),
                f'pg{n}: "(n)" in the kept text {left[:12]} differ from the kept enumerations {want}')

    # 9. Brackets kept (rule 4): an exact inventory.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(n not in KEPT_BRACKETS or (kept_brackets == KEPT_BRACKETS[n] and body.count('[') == len(kept_brackets) and
            body.count(']') == len(kept_brackets) + STRAY_CLOSERS.get(n, 0)), f'pg{n} kept brackets {kept_brackets}')
    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f == n:
            x = unique(s, literal, start, end)
            pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), unit=owner(x), kind=kind,
                                covered_by=covered(x, x + len(literal)) or 'kept', preview=flat(s[x:x + 60])[:60]))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    # The brief: scanning hyphens and the hyphen-rule dividers kept as printed (PENDING), counted.
    scanning = len(re.findall(r'\w[‐-] \w', body))
    if scanning:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'line-end hyphens printed with their line break, kept as printed and so followed by a '
                                 f'space ("awe‐ struck"): {scanning}'))
    subscripts = len(re.findall(r'_\{\w+\}', body))
    if subscripts:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'the producer\'s subscript markup kept as printed ("PO_{{5}}", "H_{{2}}"): {subscripts}'))
    dividers = sum(1 for p in body.split('\n\n') if re.fullmatch(r'‐{5,}', p))
    if dividers:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'divider lines of hyphens (U+2010) between sections, kept as printed: {dividers}'))
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], edition=EDITION[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts), shapes=shapes,
        category_non_whitespace_chars=dict(chars),
        notes=dict(style=NOTE_STYLE[n], bodies=bodies, markers=markers, inside_other_strips=skipped),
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
    require(manifest['figure_id'] == 'william_james', 'Manifest figure mismatch')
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
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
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
              f'as his own {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {total}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
