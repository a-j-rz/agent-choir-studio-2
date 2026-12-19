"""Verify Emma Goldman's pinned sources and strip only authorised apparatus. Run from the repository root:

    python corpora/emma_goldman/acquire.py

Reads data/raw/pg{2162,43490,60315,74192,71418}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt
and data/strip_report.json. No network access, no model calls.

pg2162  Anarchism and Other Essays (Mother Earth, 1910): her Preface and the twelve essays; the producer's lines,
        title page, contents, Hippolyte Havel's Biographic Sketch (with its Holyoake epigraph, byline and date line),
        the Mackay epigraph before "Anarchism" and every note, marker and body, stripped.
pg43490 The Social Significance of the Modern Drama (Badger, 1914): her Foreword and the book by play, each
        playwright's opening prose its own unit where it stands under his heading before a play's; the title
        page, frontispiece, contents, half-title, asterisk rows and the Mother Earth advertisements stripped.
pg60315 My Disillusionment in Russia (Doubleday, Page, 1923): her Preface and Chapters I-XXI; the producer's
        note, title page, contents, half-title and both footnotes (label, marker and body) stripped.
pg74192 My Further Disillusionment in Russia (Doubleday, Page, 1924): her Preface and Chapters I-XII (XII the
        Afterword); the title page, Publishers' Note, contents, half-titles, asterisk rows, end mark and the
        footnotes [A]-[D] stripped.
pg71418 The Individual, Society and the State (Free Society Forum, Chicago, 1940), one unit; the cover, the
        Rocker advertisement, byline, sponsor lines, back-cover advertisements, transcriber's note and the
        producer's bold marks (=...=) stripped.

Every note is stripped, marker and body (rule 2). Every span is located by an audited literal context (`unique`
within the envelope), or found by shape and pinned by count; never by line number. Headings are stripped and
carried in unit titles and locators; the Afterword's section numerals stay as the first line of their section
(rule 3). The kit's guards run on every file, over regions found from their own landmarks, never the ledger.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import (Ledger, complement, contamination, join_guard, leak_guard, nc,  # noqa: E402
                              numeric_guard, site_exact, unique)

BASE = Path('corpora/emma_goldman')
AOE, SMD, MDR, MFD, ISS = 2162, 43490, 60315, 74192, 71418
ORDER = (AOE, SMD, MDR, MFD, ISS)
SHA = {AOE: 'c61730f7d74215f1c111ad23fd41fd81c93cb73761e6500966e1b2a8c6749449',
       SMD: 'f53fa6e051019b4a98940f50464ff4a9915b1f9a9da7c167f4ebb54bec0e7c52',
       MDR: '93a360462c2f9360f092321c5133386ce6ee9ece57fb0cf2e270641be1c42597',
       MFD: '75570e4c506c5437b64acdb08b60288f3c36c284488251c39e1b5c1ec249f48d',
       ISS: '77d3332a4f2d9e6164c20cd0a5a16feca3c81c8bd79542ae5772021f10781899'}
BYTES = {AOE: 432093, SMD: 451467, MDR: 323497, MFD: 248550, ISS: 54219}
NAME = {AOE: 'anarchism_and_other_essays', SMD: 'social_significance_of_the_modern_drama',
        MDR: 'my_disillusionment_in_russia', MFD: 'my_further_disillusionment_in_russia',
        ISS: 'individual_society_and_the_state'}
WORK = {AOE: 'Anarchism and Other Essays', SMD: 'The Social Significance of the Modern Drama',
        MDR: 'My Disillusionment in Russia', MFD: 'My Further Disillusionment in Russia',
        ISS: 'The Individual, Society and the State'}
EDITION = {AOE: 'Mother Earth Publishing Association, New York, 1910 (the file prints no imprint; Havel\'s sketch is '
                'dated December 1910)',
           SMD: 'Boston, Richard G. Badger; Toronto, The Copp Clark Co., 1914 (copyright 1914, The Gorham Press)',
           MDR: 'Garden City, New York, Doubleday, Page & Company, 1923, First Edition',
           MFD: 'Garden City, New York, Doubleday, Page & Company, 1924, First Edition',
           ISS: 'Chicago, Free Society Forum, 1940 (a pamphlet; cover title "The Place of the Individual in Society")'}

# ───────────────────────── Unit dates (rule 13) ─────────────────────────
BASIS = {
    'aoe-preface': 'Her preface to the book; first published with it, Mother Earth Publishing Association, New York, '
                   '1910 (PENDING: the brief dates every unit of the book 1910 and marks each PENDING).',
    'aoe': 'First published in the book, Mother Earth Publishing Association, New York, 1910; the book prints no note '
           'of an earlier printing (PENDING: several essays appeared first in Mother Earth).',
    'smd': 'First published 1914 (Boston, Richard G. Badger).',
    'mdr-preface': 'Dated Berlin, July 1922; first published with the book, 1923 (Doubleday, Page).',
    'mdr': 'First published 1923 (Doubleday, Page), the book her publisher issued without its last twelve chapters.',
    'mfd-preface': 'Dated Berlin, June 1924; first published with the book, 1924 (Doubleday, Page).',
    'mfd': 'The twelve chapters her first publisher left out of My Disillusionment in Russia (1923); first printed '
           'here, 1924 (Doubleday, Page).',
    'iss': 'First published 1940 as a pamphlet (Chicago, Free Society Forum).',
}

# ───────────────────────── Strips by literal context ─────────────────────────
# (category, start literal, end literal or None): from the start literal's first character to the end literal's last,
# or to the last non-space before the envelope's end; the start unique in the envelope, the end unique from the start
# onward. A strip of one literal names it twice.
STRIPS = {
    AOE: [('producer_line', 'Produced by Eva.  HTML version by Al Haines.', 'Produced by Eva.  HTML version by Al Haines.'),
          ('title_page', 'ANARCHISM AND OTHER ESSAYS\n\nEmma Goldman', 'With Biographic Sketch by Hippolyte Havel'),
          ('contents', 'CONTENTS\n\n\nBiographic Sketch', 'The Drama: A Powerful Disseminator of Radical Thought'),
          # Another author's piece (rule 7): Havel's sketch, its heading, the Holyoake epigraph, signature and date.
          ('biographic_sketch', 'EMMA GOLDMAN\n\n\n\n     Propagandism', 'HIPPOLYTE HAVEL.\n\nNew York, December, 1910.'),
          # The epigraph set before "Anarchism" (the brief, rule 15): the poem and its author's name.
          ('epigraph', 'ANARCHY.\n\n          Ever reviled', 'JOHN HENRY MACKAY.'),
          ('producer_line', "End of Project Gutenberg's Anarchism and Other Essays, by Emma Goldman", None)],
    SMD: [('title_page', 'THE\n           SOCIAL SIGNIFICANCE', 'THE GORHAM PRESS, BOSTON, U. S. A.'),
          ('frontispiece', '[Illustration: EMMA GOLDMAN', 'Printed by permission of S. T. Kajiwara]'),
          ('contents', 'TABLE OF CONTENTS', 'King-Hunger                           302'),
          ('half_title', 'THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA\n\n\n\n\nTHE SCANDINAVIAN DRAMA',
           'THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA'),
          # The publisher's lists (rules 1, 7), from the asterisk row that opens them to the envelope's end.
          ('advertisements', '*       *       *       *       *\n\n  ANARCHISM\n  _AND OTHER ESSAYS_', None)],
    MDR: [('producer_note', 'Note: Images of the original pages', 'mydisillusionmen00golduoft'),
          ('title_page', 'MY DISILLUSIONMENT IN RUSSIA\n\nby\n\nEMMA GOLDMAN', 'First Edition'),
          ('contents', 'CONTENTS\n\n      ', 'XXI.   KIEV                                      211'),
          ('half_title', 'MY DISILLUSIONMENT IN RUSSIA\n\n\n\n\nCHAPTER I', 'MY DISILLUSIONMENT IN RUSSIA')],
    MFD: [('title_page', 'MY FURTHER DISILLUSIONMENT\n                               IN RUSSIA', '_First Edition_'),
          # Another hand's piece (rule 7): the publishers' account of the missing chapters.
          ('publishers_note', 'PUBLISHERS’ NOTE', 'interest than that already\npublished.'),
          ('contents', 'CONTENTS\n\n\n       ', 'XII. AFTERWORD                                              144'),
          ('half_title', 'MY FURTHER DISILLUSIONMENT\nIN RUSSIA', 'MY FURTHER DISILLUSIONMENT IN RUSSIA'),
          ('end_mark', 'THE END\n\n\nFOOTNOTES:', 'THE END'),
          ('notes_section', 'FOOTNOTES:\n', None)],
    ISS: [('title_page', '_The_\n        PLACE OF THE INDIVIDUAL', 'By EMMA GOLDMAN'),
          ('advertisement', '“NATIONALISM AND ITS RELATION TO CULTURE”', 'Los Angeles, Calif.'),
          # The essay's byline under its heading (rule 1): the heading is carried in the unit title.
          ('byline', 'By\n\nEMMA GOLDMAN', 'By\n\nEMMA GOLDMAN'),
          ('sponsor_line', 'This pamphlet is sponsored by the Free Society Forum', '1241 N. California Avenue\n    Chicago, Illinois'),
          # The back cover: The Vanguard, Maximov's pamphlet with its sponsor line, Living My Life, the printer's logo.
          ('advertisement', '“The Vanguard”', '“jaybass” [Illustration: printers logo] printing'),
          ('transcribers_note', 'Transcriber’s Note', None)],
}

# ───────────────────────── Units ─────────────────────────
# Each unit: (unit id, division, date, basis key, heads). heads: the heading paragraphs that open it, in order, each a
# literal alone on its lines. The unit title is "<work>, <division>"; the locator "<work> (<date>), <division>".
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI', 'XVII',
         'XVIII', 'XIX', 'XX', 'XXI']
AOE_ESSAYS = [
    ('ANARCHISM: WHAT IT REALLY STANDS FOR', 'Anarchism: What It Really Stands For'),
    ('MINORITIES VERSUS MAJORITIES', 'Minorities Versus Majorities'),
    ('THE PSYCHOLOGY OF POLITICAL VIOLENCE', 'The Psychology of Political Violence'),
    ('PRISONS: A SOCIAL CRIME AND FAILURE', 'Prisons: A Social Crime and Failure'),
    ('PATRIOTISM: A MENACE TO LIBERTY', 'Patriotism: A Menace to Liberty'),
    ('FRANCISCO FERRER AND THE MODERN SCHOOL', 'Francisco Ferrer and the Modern School'),
    ('THE HYPOCRISY OF PURITANISM', 'The Hypocrisy of Puritanism'),
    ('THE TRAFFIC IN WOMEN', 'The Traffic in Women'),
    ('WOMAN SUFFRAGE', 'Woman Suffrage'),
    ("THE TRAGEDY OF WOMAN'S EMANCIPATION", "The Tragedy of Woman's Emancipation"),
    ('MARRIAGE AND LOVE', 'Marriage and Love'),
    ('THE MODERN DRAMA: A POWERFUL DISSEMINATOR OF RADICAL THOUGHT',
     'The Modern Drama: A Powerful Disseminator of Radical Thought')]
# The Modern Drama, in printed order: (unit id, country, playwright, play or None, heads). A unit with no play is a
# playwright's (or a country's) opening prose, printed under his heading before any play's.
SMD_UNITS = [
    ('eg-smd-ibsen', 'The Scandinavian Drama', 'Henrik Ibsen', None, ['THE SCANDINAVIAN DRAMA', 'HENRIK IBSEN']),
    ('eg-smd-p01', 'The Scandinavian Drama', 'Henrik Ibsen', 'The Pillars of Society', ['THE PILLARS OF SOCIETY']),
    ('eg-smd-p02', 'The Scandinavian Drama', 'Henrik Ibsen', "A Doll's House", ["A DOLL'S HOUSE"]),
    ('eg-smd-p03', 'The Scandinavian Drama', 'Henrik Ibsen', 'Ghosts', ['GHOSTS']),
    ('eg-smd-p04', 'The Scandinavian Drama', 'Henrik Ibsen', 'An Enemy of Society', ['AN ENEMY OF SOCIETY']),
    ('eg-smd-strindberg', 'The Scandinavian Drama', 'Strindberg', None, ['STRINDBERG']),
    ('eg-smd-p05', 'The Scandinavian Drama', 'Strindberg', 'The Father', ['THE FATHER']),
    ('eg-smd-p06', 'The Scandinavian Drama', 'Strindberg', 'Countess Julie', ['COUNTESS JULIE']),
    ('eg-smd-p07', 'The Scandinavian Drama', 'Strindberg', 'Comrades', ['COMRADES']),
    ('eg-smd-sudermann', 'The German Drama', 'Hermann Sudermann', None, ['THE GERMAN DRAMA', 'HERMANN SUDERMANN']),
    ('eg-smd-p08', 'The German Drama', 'Hermann Sudermann', 'Magda', ['MAGDA']),
    ('eg-smd-p09', 'The German Drama', 'Hermann Sudermann', 'The Fires of St. John', ['THE FIRES OF ST. JOHN']),
    ('eg-smd-p10', 'The German Drama', 'Gerhart Hauptmann', 'Lonely Lives', ['GERHART HAUPTMANN', 'LONELY LIVES']),
    ('eg-smd-p11', 'The German Drama', 'Gerhart Hauptmann', 'The Weavers', ['THE WEAVERS']),
    ('eg-smd-p12', 'The German Drama', 'Gerhart Hauptmann', 'The Sunken Bell', ['THE SUNKEN BELL']),
    ('eg-smd-p13', 'The German Drama', 'Frank Wedekind', 'The Awakening of Spring', ['FRANK WEDEKIND', 'THE AWAKENING OF SPRING']),
    # Maeterlinck's section prints no play heading; the contents list Monna Vanna, which it discusses.
    ('eg-smd-p14', 'The French Drama', 'Maeterlinck', None, ['THE FRENCH DRAMA', 'MAETERLINCK']),
    ('eg-smd-p15', 'The French Drama', 'Rostand', 'Chantecler', ['ROSTAND', 'CHANTECLER']),
    ('eg-smd-p16', 'The French Drama', 'Brieux', 'Damaged Goods', ['BRIEUX', 'DAMAGED GOODS']),
    ('eg-smd-p17', 'The French Drama', 'Brieux', 'Maternity', ['MATERNITY']),
    ('eg-smd-shaw', 'The English Drama', 'George Bernard Shaw', None, ['THE ENGLISH DRAMA', 'GEORGE BERNARD SHAW']),
    ('eg-smd-p18', 'The English Drama', 'George Bernard Shaw', "Mrs. Warren's Profession", ["MRS. WARREN'S PROFESSION"]),
    ('eg-smd-p19', 'The English Drama', 'George Bernard Shaw', 'Major Barbara', ['MAJOR BARBARA']),
    ('eg-smd-galsworthy', 'The English Drama', 'John Galsworthy', None, ['JOHN GALSWORTHY']),
    ('eg-smd-p20', 'The English Drama', 'John Galsworthy', 'Strife', ['STRIFE']),
    ('eg-smd-p21', 'The English Drama', 'John Galsworthy', 'Justice', ['JUSTICE']),
    ('eg-smd-p22', 'The English Drama', 'John Galsworthy', 'The Pigeon', ['THE PIGEON']),
    ('eg-smd-p23', 'The English Drama', 'Stanley Houghton', 'Hindle Wakes', ['STANLEY HOUGHTON', 'HINDLE WAKES']),
    ('eg-smd-p24', 'The English Drama', 'Githa Sowerby', 'Rutherford and Son', ['GITHA SOWERBY', 'RUTHERFORD AND SON']),
    ('eg-smd-yeats', 'The Irish Drama', 'William Butler Yeats', None, ['THE IRISH DRAMA', 'WILLIAM BUTLER YEATS']),
    ('eg-smd-p25', 'The Irish Drama', 'William Butler Yeats', 'Where There Is Nothing', ['WHERE THERE IS NOTHING']),
    ('eg-smd-p26', 'The Irish Drama', 'Lenox Robinson', 'Harvest', ['LENOX ROBINSON', 'HARVEST']),
    ('eg-smd-p27', 'The Irish Drama', 'T. G. Murray', 'Maurice Harte', ['T. G. MURRAY', 'MAURICE HARTE']),
    ('eg-smd-russian', 'The Russian Drama', None, None, ['THE RUSSIAN DRAMA']),
    ('eg-smd-tolstoy', 'The Russian Drama', 'Tolstoy', None, ['TOLSTOY']),
    ('eg-smd-p28', 'The Russian Drama', 'Tolstoy', 'The Power of Darkness', ['THE POWER OF DARKNESS']),
    ('eg-smd-tchekhof', 'The Russian Drama', 'Anton Tchekhof', None, ['ANTON TCHEKHOF']),
    ('eg-smd-p29', 'The Russian Drama', 'Anton Tchekhof', 'The Seagull', ['THE SEAGULL']),
    ('eg-smd-p30', 'The Russian Drama', 'Anton Tchekhof', 'The Cherry Orchard', ['THE CHERRY ORCHARD']),
    ('eg-smd-p31', 'The Russian Drama', 'Maxim Gorki', "A Night's Lodging", ['MAXIM GORKI', "A NIGHT'S LODGING"]),
    ('eg-smd-p32', 'The Russian Drama', 'Leonid Andreyev', 'King-Hunger', ['LEONID ANDREYEV', 'KING-HUNGER'])]
MDR_CHAPTERS = ['Deportation to Russia', 'Petrograd', 'Disturbing Thoughts', 'Moscow: First Impressions',
                'Meeting People', 'Preparing for American Deportees', 'Rest Homes for Workers',
                'The First of May in Petrograd', 'Industrial Militarization', 'The British Labour Mission',
                'A Visit from the Ukraina', 'Beneath the Surface', 'Joining the Museum of the Revolution',
                'Petropavlovsk and Schlüsselburg', 'The Trade Unions', 'Maria Spiridonova',
                'Another Visit to Peter Kropotkin', 'En Route', 'In Kharkov', 'Poltava', 'Kiev']
MFD_CHAPTERS = ['Odessa', 'Returning to Moscow', 'Back in Petrograd', 'Archangel and Return',
                'Death and Funeral of Peter Kropotkin', 'Kronstadt', 'Persecution of Anarchists',
                'Travelling Salesmen of the Revolution', 'Education and Culture', 'Exploiting the Famine',
                'The Socialist Republic Resorts to Deportation', 'Afterword']


def build_units():
    units = {AOE: [('eg-aoe-preface', 'Preface', '1910', 'aoe-preface', ['PREFACE'])]}
    for i, (head, title) in enumerate(AOE_ESSAYS):
        units[AOE].append((f'eg-aoe-e{i + 1:02d}', title, '1910', 'aoe', [head]))
    units[SMD] = [('eg-smd-foreword', 'Foreword', '1914', 'smd', ['FOREWORD'])]
    for uid, country, playwright, play, heads in SMD_UNITS:
        units[SMD].append((uid, ', '.join(x for x in (country, playwright, play) if x), '1914', 'smd', heads))
    units[MDR] = [('eg-mdr-preface', 'Preface', '1923', 'mdr-preface', ['PREFACE'])]
    for i, title in enumerate(MDR_CHAPTERS):
        units[MDR].append((f'eg-mdr-c{i + 1:02d}', f'Ch. {ROMAN[i]}, {title}', '1923', 'mdr', [f'CHAPTER {ROMAN[i]}', title.upper()]))
    units[MFD] = [('eg-mfd-preface', 'Preface', '1924', 'mfd-preface', ['PREFACE'])]
    for i, title in enumerate(MFD_CHAPTERS):
        units[MFD].append((f'eg-mfd-c{i + 1:02d}', f'Ch. {ROMAN[i]}, {title}', '1924', 'mfd', [f'CHAPTER {ROMAN[i]}', title.upper()]))
    # One unit, the whole essay: its heading is the work's title, so the unit title is the work's alone.
    units[ISS] = [('eg-iss', None, '1940', 'iss', ['THE INDIVIDUAL, SOCIETY AND THE STATE'])]
    return units


UNITS = build_units()
TOTAL_UNITS = {AOE: 13, SMD: 42, MDR: 22, MFD: 13, ISS: 1}

# ───────────────────────── Run-in lines kept in the text (rule 3) ─────────────────────────
# The Afterword's section numerals, each printed as its own paragraph, joined to its section's first paragraph by one
# line break (James's precedent). Pinned per unit, in order.
SECTION_LINES = {'eg-mfd-c12': ['II', 'III', 'IV']}

# ───────────────────────── Notes (rule 2) ─────────────────────────
# 'line' (pg2162): each note a paragraph opening "[n]" at a line start, gathered at the essay's end. 'label' (pg60315):
# a "FOOTNOTE:" paragraph and the "[n]" paragraph after it, one strip. pg74192: the bodies sit in the notes_section strip.
NOTE_STYLE = {AOE: 'line', SMD: None, MDR: 'label', MFD: None, ISS: None}
NOTE_MARK = {AOE: re.compile(r'\[\d+\]'), MDR: re.compile(r'\[\d+\]'), MFD: re.compile(r'\[[A-D]\]')}
NOTE_LINE = re.compile(r'(?m)^\[\d+\]')
# The markers' numbering: the stripped markers, in order, fall into runs that each count 1, 2, 3 ... (A, B, C ...)
# without a gap; the runs' lengths are pinned (pg2162 restarts by essay).
MARKER_RUNS = {AOE: [1, 4, 5, 5, 1, 6, 5, 7], MDR: [2], MFD: [4]}
NOTES_EXPECTED = {AOE: (34, 34), SMD: (0, 0), MDR: (2, 2), MFD: (4, 0), ISS: (0, 0)}

# ───────────────────────── Shapes stripped wherever found ─────────────────────────
ASTERISKS = re.compile(r'(?m)^[ \t]*\*(?:[ \t]+\*){4}[ \t]*$')   # the edition's section marks (rule 9)
BOLD_MARK = re.compile(r'(?<!\s)=|=(?!\s)')                      # pg71418: the producer's bold marks (rule 9)
SHAPE_FILES = {'asterisks': (SMD, MFD), 'bold_mark': (ISS,)}

# ───────────────────────── Guard regions (G1, G2), found apart from the ledger ─────────────────────────
# (kind, start landmark, next landmark or None): from the start landmark to the next landmark (or the envelope's end),
# trailing space removed. A start given as ('after', literal) begins at the first printed character after it.
LEAK_REGIONS = {
    AOE: [('producer_line', 'Produced by Eva.', 'ANARCHISM AND OTHER ESSAYS\n\nEmma'),
          ('title_page', 'ANARCHISM AND OTHER ESSAYS\n\nEmma', 'CONTENTS\n\n\nBiographic'),
          ('contents', 'CONTENTS\n\n\nBiographic', 'EMMA GOLDMAN\n\n\n\n     Propagandism'),
          ('biographic_sketch', 'EMMA GOLDMAN\n\n\n\n     Propagandism', 'PREFACE\n\n\nSome twenty-one'),
          ('epigraph', 'ANARCHY.\n\n', 'The history of human growth'),
          ('producer_line', "End of Project Gutenberg's", None)],
    SMD: [('title_page', ('after', 'START OF THE PROJECT GUTENBERG EBOOK THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA ***'),
           '[Illustration: EMMA'),
          ('frontispiece', '[Illustration: EMMA', 'FOREWORD\n\n\nIn order'),
          ('contents', 'TABLE OF CONTENTS', 'THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA\n\n\n\n\nTHE SCANDINAVIAN'),
          ('half_title', 'THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA\n\n\n\n\nTHE SCANDINAVIAN', 'THE SCANDINAVIAN DRAMA\n\n\n\n\nHENRIK'),
          ('advertisements', ('after', 'glorious hope the dismal horizon of the disinherited of the earth.'), None)],
    MDR: [('producer_note', 'Note: Images of the original', 'MY DISILLUSIONMENT IN RUSSIA\n\nby'),
          ('title_page', 'MY DISILLUSIONMENT IN RUSSIA\n\nby', 'PREFACE\n\n\n'),
          ('contents', 'CONTENTS\n\n ', 'MY DISILLUSIONMENT IN RUSSIA\n\n\n\n\nCHAPTER I\n'),
          ('half_title', 'MY DISILLUSIONMENT IN RUSSIA\n\n\n\n\nCHAPTER I\n', 'CHAPTER I\n\nDEPORTATION')],
    MFD: [('title_page', ('after', 'START OF THE PROJECT GUTENBERG EBOOK MY FURTHER DISILLUSIONMENT IN RUSSIA ***'),
           'PUBLISHERS’ NOTE'),
          ('publishers_note', 'PUBLISHERS’ NOTE', 'PREFACE\n\n\nThe annals'),
          ('contents', 'CONTENTS\n\n\n ', 'MY FURTHER DISILLUSIONMENT\nIN RUSSIA'),
          ('half_title', 'MY FURTHER DISILLUSIONMENT\nIN RUSSIA', 'CHAPTER I\n\nODESSA'),
          ('end_mark', ('after', 'the child that is to be the Man of\nTo-morrow.'), 'FOOTNOTES:'),
          ('notes_section', 'FOOTNOTES:', None)],
    ISS: [('title_page', ('after', 'START OF THE PROJECT GUTENBERG EBOOK THE PLACE OF THE INDIVIDUAL IN SOCIETY ***'),
           '“NATIONALISM AND ITS'),
          ('advertisement', '“NATIONALISM AND ITS', 'THE INDIVIDUAL, SOCIETY AND THE STATE'),
          ('byline', ('after', 'THE INDIVIDUAL, SOCIETY AND THE STATE'), 'The minds of men'),
          ('sponsor_line', ('after', 'It must and will go on.'), '“The Vanguard”'),
          ('advertisement', '“The Vanguard”', 'Transcriber’s Note'),
          ('transcribers_note', 'Transcriber’s Note', None)],
}
# The guard's own mark shapes, wider than the ledger's: a numbered or lettered bracket with spaces allowed; any line of
# asterisks; any "=" not between spaces.
GUARD_NOTE_MARK = {AOE: re.compile(r'\[\s*\d[\d\s]*\]'), MDR: re.compile(r'\[\s*\d[\d\s]*\]'),
                   MFD: re.compile(r'\[\s*[A-Z]\s*\]')}
GUARD_ASTERISKS = re.compile(r'(?m)^[ \t]*\*[* \t]*$')
LEAK_EXPECTED = {
    AOE: {'envelope': 2, 'producer_line': 2, 'title_page': 1, 'contents': 1, 'biographic_sketch': 1, 'epigraph': 1,
          'note': 34, 'note_marker': 34},
    SMD: {'envelope': 2, 'title_page': 1, 'frontispiece': 1, 'contents': 1, 'half_title': 1, 'advertisements': 1,
          'asterisks': 22},
    MDR: {'envelope': 2, 'producer_note': 1, 'title_page': 1, 'contents': 1, 'half_title': 1, 'note': 2, 'note_marker': 2},
    MFD: {'envelope': 2, 'title_page': 1, 'publishers_note': 1, 'contents': 1, 'half_title': 1, 'end_mark': 1,
          'notes_section': 1, 'asterisks': 6, 'note_marker': 4},
    ISS: {'envelope': 2, 'title_page': 1, 'advertisement': 2, 'byline': 1, 'sponsor_line': 1, 'transcribers_note': 1,
          'bold_mark': 44},
}
# A heading's shape: one line, at most HEADING_WORDS words, no lower-case letter.
HEADING_SHAPE = re.compile(r"[^a-z\n]*[A-Z]{2}[^a-z\n]*")
HEADING_WORDS = 12

# Every ledger category's span count, per file.
EXPECTED_LEDGER = {
    AOE: {'envelope': 2, 'producer_line': 2, 'title_page': 1, 'contents': 1, 'biographic_sketch': 1, 'epigraph': 1,
          'heading': 13, 'note': 34, 'note_marker': 34},
    SMD: {'envelope': 2, 'title_page': 1, 'frontispiece': 1, 'contents': 1, 'half_title': 1, 'advertisements': 1,
          'heading': 57, 'asterisks': 22},
    MDR: {'envelope': 2, 'producer_note': 1, 'title_page': 1, 'contents': 1, 'half_title': 1, 'heading': 43, 'note': 2,
          'note_marker': 2},
    MFD: {'envelope': 2, 'title_page': 1, 'publishers_note': 1, 'contents': 1, 'half_title': 1, 'end_mark': 1,
          'notes_section': 1, 'heading': 25, 'asterisks': 6, 'note_marker': 4},
    ISS: {'envelope': 2, 'title_page': 1, 'advertisement': 2, 'byline': 1, 'sponsor_line': 1, 'transcribers_note': 1,
          'heading': 1, 'bold_mark': 44},
}

# Where a strip sat inside a sentence, the blank line around it is the producer's, not hers: joined by one space.
# Found by shape at every strip site and pinned here as (unit, the last 30 characters before, flattened).
PARAGRAPH_JOINS = {}

# Kept paragraphs of a heading's shape (all capitals, one line): her signatures (rule 6) and words she prints in
# capitals; each pinned per unit, in order. Any other heading-shaped paragraph left standing fails.
KEPT_CAPS = {'eg-aoe-e03': ['VAILLANT!'], 'eg-aoe-e06': ['FERRER.'], 'eg-mdr-preface': ['EMMA GOLDMAN.'],
             'eg-mfd-preface': ['EMMA GOLDMAN.']}

NUMERIC_KEPT = []

# Kept as printed, each checked present in the kept text as a paragraph: signatures and date lines (rule 6).
KEPT_PARAGRAPHS = {
    AOE: ['Emma Goldman'], SMD: ['Emma Goldman'],
    MDR: ['EMMA GOLDMAN.', 'Berlin, July, 1922.'], MFD: ['EMMA GOLDMAN.', 'Berlin, June, 1924.'], ISS: []}
# Brackets kept as printed (rule 4), each as flattened text, in order, per file.
KEPT_BRACKETS = {
    AOE: [], SMD: ['[he touches his heart]'],
    MDR: ['[Baltic Fleet]', '[permit]', '[whip]', '[boiled water]', '[Alarm]', '[revolutionary peasants]',
          '[severe imprisonment, one third of the term in chains]', '[_ideyni_]', '[boiled water]', '[skinners]',
          '[iron handcuffs]', '[father]', '[people with bags]', '[Executive Committee of the Soviet]'],
    MFD: ['[about thirteen miles]', '[about ninety-nine miles]', '[about fifty miles]', '[nearly five miles]', '[Signed]',
          '[about sixty-six miles]'],
    ISS: []}

# Source defects kept as printed (PENDING, rule 10): (file, exact literal, what it is).
PENDING_NOTES = [
    (SMD, '_Fran Bergmann._ O--O God', 'a speaker\'s name printed "_Fran Bergmann._" for "Frau", twice (The Awakening of '
     'Spring); kept as printed'),
    (AOE, 'THE BALLAD OF READING GOAL', 'Wilde\'s ballad printed "THE BALLAD OF READING GOAL" (Prisons); kept as printed'),
    (ISS, 'harass the individual mast.', '"harass the individual mast" printed for "most"; kept as printed'),
    (MDR, 'At A conference of the Moscow Anarchists',
     'Ch. V opens "At A conference", the printed small capitals of its first words read as two capitals; kept as '
     'printed'),
    (MFD, 'letter to the Soviet of Defense:\n0\n',
     'a stray "0" printed on its own line before the Petrograd letter (Ch. VI), with no blank line after it, so the '
     'letter\'s address line runs on into her sentence; kept as printed'),
    (MFD, '_Petrograd_,                    ALEXANDER BERKMAN.',
     'the Petrograd letter\'s signature block, printed in two columns (place and date beside the four names), read '
     'line by line, so the columns interleave in the kept text (Ch. VI); kept as printed'),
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
    """True if s[x:y] is alone on its lines: only indentation before it, a newline after it."""
    line_start = s.rfind('\n', 0, x) + 1
    return not s[line_start:x].strip() and s[y] == '\n'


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


def heading_at(s, text, lo, hi, covered):
    """The offset of heading paragraph `text`: its first occurrence in s[lo:hi] alone on its lines, outside the strips
    so far; the next unit's heads bound the search, so the first is the one."""
    p = s.find(text, lo, hi)
    while p >= 0:
        y = p + len(text)
        if alone(s, p, y) and not covered(p, y):
            return p
        p = s.find(text, p + 1, hi)
    raise ValueError(f'Heading not found alone outside apparatus: {text[:50]!r}')


# ───────────────────────── Notes and shapes: the ledger's way ─────────────────────────

def number_runs(numbers, what):
    """The lengths of the runs `numbers` falls into, each run counting 1, 2, 3 ... without a gap; raises, naming the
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


def marker_number(token):
    inner = token.strip('[]').strip()
    return int(inner) if inner.isdigit() else ord(inner) - ord('A') + 1


def notes_to_ledger(n, s, start, end, ledger, covered, unit_starts):
    """Note bodies and markers into the ledger. Returns (bodies, markers)."""
    style, bodies = NOTE_STYLE[n], 0
    labels = []
    if style == 'line':
        paras = paragraph_spans(s, start, end)
        for i, (x, y) in enumerate(paras):
            if NOTE_LINE.match(s, x) and not covered(x, y):
                nx = paras[i + 1][0] if i + 1 < len(paras) else None
                # A note is followed by another note, a unit's heading, or a strip (the producer's end line).
                require(nx is None or NOTE_LINE.match(s, nx) or nx in unit_starts or covered(nx, nx + 1),
                        f'pg{n}: note at LF {ledger.line(x)} is followed by kept text')
                ledger.add(x, y, 'note')
                labels.append(marker_number(NOTE_LINE.match(s, x).group()))
                bodies += 1
    elif style == 'label':
        paras = paragraph_spans(s, start, end)
        for i, (x, y) in enumerate(paras):
            if s[x:y] == 'FOOTNOTE:':
                require(i + 1 < len(paras) and NOTE_LINE.match(s, paras[i + 1][0]), f'pg{n}: a FOOTNOTE label alone')
                bx, by = paras[i + 1]
                nx = paras[i + 2][0] if i + 2 < len(paras) else None
                require(nx is None or nx in unit_starts or covered(nx, nx + 1),
                        f'pg{n}: note at LF {ledger.line(x)} is followed by kept text')
                ledger.add(x, by, 'note')
                labels.append(marker_number(NOTE_LINE.match(s, bx).group()))
                bodies += 1
    markers, numbers = 0, []
    if n in NOTE_MARK:
        for m in NOTE_MARK[n].finditer(s, start, end):
            if covered(m.start(), m.end()):
                continue
            ledger.add(m.start(), m.end(), 'note_marker')
            numbers.append(marker_number(m.group()))
            markers += 1
        require(number_runs(numbers, f'pg{n}: note markers') == MARKER_RUNS[n],
                f'pg{n}: note markers run {number_runs(numbers, "markers")}, not the pinned runs')
    if style:
        require(number_runs(labels, f'pg{n}: note bodies') == MARKER_RUNS[n], f'pg{n}: note bodies\' labels run '
                f'{number_runs(labels, "bodies")}, not the pinned runs')
    require((markers, bodies) == NOTES_EXPECTED[n], f'pg{n}: notes (markers, bodies) {(markers, bodies)}')
    return bodies, markers


def shapes_to_ledger(n, s, start, end, ledger, covered):
    """Asterisk rows and the bold marks, wherever found outside other strips."""
    found = Counter()
    for cat, shape in (('asterisks', ASTERISKS), ('bold_mark', BOLD_MARK)):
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
    return dict(found)


# ───────────────────────── Guard regions: found apart from the ledger ─────────────────────────

def guard_regions(n, s, start, end):
    """G1 and G2 regions, from landmarks and shapes, never from the ledger: [(x, y, kind)]."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    for kind, first, nxt in LEAK_REGIONS[n]:
        if isinstance(first, tuple):
            a = unique(s, first[1], 0 if 'START OF' in first[1] else start, end) + len(first[1])
            x = a + len(s[a:end]) - len(s[a:end].lstrip())
        else:
            x = unique(s, first, start, end)
        y = unique(s, nxt, x + 1, end) if nxt else end
        regions.append((x, x + len(s[x:y].rstrip()), kind))

    def outside(x, y):
        return all(y <= a or x >= b for a, b, _ in regions)

    paras = paragraph_spans(s, start, end)
    heads = [x for x, y in paras if HEADING_SHAPE.fullmatch(s[x:y]) and len(s[x:y].split()) <= HEADING_WORDS]
    # Notes: from each note's opening to the next heading-shaped paragraph, the next note, or the next region.
    if NOTE_STYLE[n] in ('line', 'label'):
        opener = NOTE_LINE if NOTE_STYLE[n] == 'line' else re.compile(r'(?m)^FOOTNOTE:')
        starts = [m.start() for m in opener.finditer(s, start, end) if outside(m.start(), m.end())]
        stops = sorted(heads + [x for x, _, k in regions if k != 'envelope'] + [end])
        for i, x in enumerate(starts):
            nxt = min(starts[i + 1:i + 2] + [q for q in stops if q > x])
            regions.append((x, x + len(s[x:nxt].rstrip()), 'note'))
    # Asterisk rows by the guard's own, wider shape.
    if n in SHAPE_FILES['asterisks']:
        for m in GUARD_ASTERISKS.finditer(s, start, end):
            x = m.start() + len(m.group()) - len(m.group().lstrip())
            y = x + len(m.group().strip())
            if y > x and outside(x, y):
                regions.append((x, y, 'asterisks'))
    if n in SHAPE_FILES['bold_mark']:
        for m in re.finditer(r'=', s[start:end]):
            x = start + m.start()
            if outside(x, x + 1) and not (s[x - 1].isspace() and s[x + 1].isspace()):
                regions.append((x, x + 1, 'bold_mark'))
    if n in GUARD_NOTE_MARK:
        for m in GUARD_NOTE_MARK[n].finditer(s, start, end):
            if outside(m.start(), m.end()):
                regions.append((m.start(), m.end(), 'note_marker'))
    found = Counter(k for _, _, k in regions)
    require(dict(found) == LEAK_EXPECTED[n], f'pg{n}: guard regions {dict(found)}')
    GUARD_NOTES.setdefault(n, {})['regions'] = dict(found)
    return sorted(regions)


def heading_regions(s, units, regions):
    """G2's headings, found by shape: from each unit's start, every paragraph outside the other regions while it is a
    heading's shape (one line of at most HEADING_WORDS words with no lower-case letter), until the first that is not."""
    heads = []
    for u in units:
        for x, y in paragraph_spans(s, u['start'], u['end']):
            if any(a <= x < b for a, b, _ in regions):
                continue
            t = s[x:y]
            if not (HEADING_SHAPE.fullmatch(t) and len(t.split()) <= HEADING_WORDS) or t in SECTION_LINES.get(u['unit_id'], []):
                break
            heads.append((x, y, 'heading'))
    return heads


# ───────────────────────── Rendering: producer joins and run-in lines ─────────────────────────

def join_candidates(retained, seams):
    """The gaps where a blank line left by a strip falls inside a sentence: [(gap start, gap end, the last 30 characters
    before, flattened)]. Inside a sentence: the kept text before ends in a letter, digit, comma or semicolon, and the
    kept text after opens with a lower-case letter, or with "--" and a lower-case letter."""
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


def join_runins(uid, text):
    """Each section line (SECTION_LINES) joined to its section's first paragraph by one line break. Only white space
    changes. Returns (text, run-in lines)."""
    paras = text.split('\n\n')
    expected = list(SECTION_LINES.get(uid, []))
    out, lines, i = [], [], 0
    while i < len(paras):
        p = paras[i]
        if expected and p == expected[0]:
            require(i + 1 < len(paras), f'{uid}: section line {p!r} has no text')
            line = expected.pop(0)
            lines.append(line)
            out.append(line + '\n' + paras[i + 1])
            i += 2
            continue
        out.append(p)
        i += 1
    require(not expected, f'{uid}: section lines not found: {expected[:2]}')
    for p in out:  # a run-in line's body opens with a letter or a quotation mark
        if '\n' in p:
            line, body = p.split('\n', 1)
            require(re.fullmatch(r'[IVX]+', line) and re.match(r'''[A-Za-z"“]''', body), f'{uid}: run-in line out of shape: {p[:80]!r}')
    joined = '\n\n'.join(out)
    require(compact(joined) == compact(text), f'{uid}: run-in join changed text')
    return joined, lines


# ───────────────────────── Contamination ─────────────────────────
COMMON_TERMS = ['Project Gutenberg', '*** START', '*** END', 'Footnote', 'FOOTNOTE', '[Illustration', 'Transcriber',
                'Produced by', 'Distributed Proofreading', 'Internet Archive', 'gutenberg', 'pgdp']
CONTAMINATION = {
    AOE: {'producer_line': ['Al Haines', 'End of Project'], 'title_page': ['With Biographic Sketch'],
          'contents': ['Biographic Sketch'], 'biographic_sketch': ['HIPPOLYTE HAVEL', 'Holyoake', 'HOLYOAKE', 'Propagandism is not'],
          'epigraph': ['MACKAY', 'Ever reviled', 'grisly terror'], 'note': ['The intellectuals.', 'THE BEEHIVE', 'CRIMINALITE ET CONDITION'],
          'note_marker': ['[1]', '[2]', '[7]']},
    SMD: {'title_page': ['RICHARD G. BADGER', 'COPP CLARK', 'GORHAM PRESS'], 'frontispiece': ['Kajiwara'],
          'contents': ['TABLE OF CONTENTS'], 'half_title': ['THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA'],
          'advertisements': ['MOTHER EARTH PUBLISHING', 'By Mail', 'WORKS BY PETER KROPOTKIN', 'Voltairine de Cleyre'],
          'asterisks': ['*       *']},
    MDR: {'producer_note': ['mydisillusionmen00golduoft', 'Images of the original'], 'title_page': ['Country Life Press', 'Scandinavian'],
          'contents': ['PAGE'], 'half_title': [], 'note': ['Federal Court of New York', 'February, 1917.'], 'note_marker': ['[1]', '[2]']},
    MFD: {'title_page': ['Being a Continuation', 'COUNTRY LIFE PRESS', 'First Edition'],
          'publishers_note': ['newspaper syndicate', 'rectifying this serious error'], 'contents': ['PAGE'],
          'half_title': [], 'end_mark': [], 'notes_section': ['Political bureaus', 'Potemkin to deceive'],
          'asterisks': ['*       *'], 'note_marker': ['[A]', '[B]', '[C]', '[D]']},
    ISS: {'title_page': ['Author Photograph', 'PLACE OF THE INDIVIDUAL'], 'advertisement': ['RUDOLF ROCKER', 'SUBSCRIBE',
          'Vanguard', 'Maximov', 'jaybass', 'Garden City'], 'byline': [],
          'sponsor_line': ['sponsored by the Free Society Forum', 'California Avenue'], 'transcribers_note': ['corrected to'],
          'bold_mark': ['=']},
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

    # 2. Units and their headings.
    units, lo = [], start
    for uid, division, date, basis, heads in UNITS[n]:
        offsets = []
        for h in heads:
            x = heading_at(s, h, lo, end, covered)
            ledger.add(x, x + len(h), 'heading')
            offsets.append(x)
            lo = x + len(h)
        for a, b in zip(offsets, offsets[1:]):  # a unit's heads stand together: nothing but white space between them
            require(not s[a:b].split('\n', 1)[1].strip() or covered(a, b), f'{uid}: text between its headings')
        title = WORK[n] if division is None else f'{WORK[n]}, {division}'
        locator = f'{WORK[n]} ({date})' + ('' if division is None else f', {division}')
        units.append(dict(unit_id=uid, work=WORK[n], division=division, title=title, locator=locator, date=date,
                          basis=basis, start=offsets[0], headings=heads))
    require([u['start'] for u in units] == sorted(u['start'] for u in units), f'pg{n}: unit order')
    for i, u in enumerate(units):
        u['end'] = units[i + 1]['start'] if i + 1 < len(units) else end
    require(len(units) == TOTAL_UNITS[n], f'pg{n}: {len(units)} units')

    def owner(x):
        return next((u['unit_id'] for u in units if u['start'] <= x < u['end']), None)

    # 3. Shapes: asterisk rows, bold marks.
    shapes = shapes_to_ledger(n, s, start, end, ledger, covered)

    # 4. Notes, every one (rule 2): bodies and markers.
    bodies, markers = notes_to_ledger(n, s, start, end, ledger, covered, {u['start'] for u in units})
    ledger.check_overlap()

    # 5. Each unit's kept text: the kit's complement (the join rule and its guard inside it), the producer's joins,
    # paragraphs flattened, section lines joined.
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
        text, lines = join_runins(uid, text)
        for line in lines:  # every run-in line opens its paragraph once, its text on the next line
            require(len(re.findall('(?:^|\n\n)' + re.escape(line) + '\n(?=\\S)', text)) == 1,
                    f'{uid}: run-in line not joined to its text once: {line[:40]!r}')
        # Every single-line paragraph of a heading's shape left in the text is pinned (no heading survives alone).
        caps = [p for p in text.split('\n\n') if '\n' not in p and len(p.split()) <= HEADING_WORDS and HEADING_SHAPE.fullmatch(p)]
        require(caps == KEPT_CAPS.get(uid, []), f'{uid}: heading-shaped paragraphs standing alone {caps}, not the pinned '
                f'{KEPT_CAPS.get(uid, [])}')
        cursor = u['start']
        for para in text.split('\n\n'):
            head = para.split()[0] if para.split() else ''
            at = s.find(head, cursor, u['end'])
            cursor = at + len(head) if at >= 0 else cursor
            paragraphs.append((uid, ledger.line(at) if at >= 0 else None, para))
        # Block quotations: raw paragraphs of the unit, outside every strip, each of whose lines is indented by two or
        # more spaces (documents, dialogue, verse). Counted for the Manifest; they stay (rule 7).
        quotes = [(x, y) for x, y in paragraph_spans(s, u['start'], u['end']) if not covered(x, y) and
                  all(re.match(r'[ \t]{2,}\S', ln) for ln in s[s.rfind('\n', 0, x) + 1:y].split('\n') if ln.strip())]
        clean.extend([f'[[unit {uid} | {u["title"]}]]', text])
        bodies_out.append(text)
        unit_report.append(dict(unit_id=uid, work=u['work'], title=u['title'], locator=u['locator'], date=u['date'],
                                basis=BASIS[u['basis']], lf_line_range=[ledger.line(u['start']), ledger.line(u['end'] - 1)],
                                headings=u['headings'], word_count=len(text.split()), run_in_titles=lines,
                                block_quotations=dict(count=len(quotes), words=sum(len(s[x:y].split()) for x, y in quotes))))
    body = '\n\n'.join(bodies_out)
    numeric = numeric_guard(paragraphs, NUMERIC_KEPT)
    payload = '\n\n'.join(clean) + '\n'
    require(compact(body) == compact(complement(s, ledger, 0, len(s))[0]), 'Whole-source complement mismatch')

    # 6. The kit's guards, over regions found apart from the ledger. G1 is fed paragraph by paragraph (O73 b): "own"
    # text is taken per raw paragraph of each unit, and the kept text per kept paragraph, so no shingle on either side
    # spans a paragraph break.
    regions = guard_regions(n, s, start, end)
    head_regions = heading_regions(s, units, regions)
    raw_paragraphs = [p for u in units for p in paragraph_spans(s, u['start'], u['end'])]
    leak = leak_guard(s, raw_paragraphs, regions, [p for _, _, p in paragraphs])
    site_shapes = {'note_marker': NOTE_MARK.get(n, re.compile(r'(?!)')), 'bold_mark': re.compile('='),
                   'note': re.compile(r'(?:FOOTNOTE:\n\n)?\[\d+\][\s\S]*'), 'asterisks': ASTERISKS,
                   'heading': HEADING_SHAPE}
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

    # 8. Contamination: per-category terms, then every stripped heading as an exact term.
    terms = dict(CONTAMINATION[n], envelope=COMMON_TERMS)
    require(set(terms) <= set(counts), f'pg{n}: contamination for a category with no strip: {set(terms) - set(counts)}')
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    # Headings, half-titles and the end mark are words she also uses: each is checked as an exact kept paragraph or line.
    heading_terms = {flat(s[a:b]) for a, b, r in ledger if r['category'] in ('heading', 'half_title', 'end_mark')}
    paragraph_set = {flat(p) for p in body.split('\n\n')} | {flat(ln) for p in body.split('\n\n') for ln in p.split('\n')}
    kept_lines = {line for u in units for line in SECTION_LINES.get(u['unit_id'], [])}
    heading_hits = sorted(t for t in heading_terms - kept_lines if t in paragraph_set)
    require(not bad and not heading_hits, f'pg{n} contamination {bad} {heading_hits}')
    for p in KEPT_PARAGRAPHS[n]:
        require(p in paragraph_set, f'pg{n}: kept paragraph missing {p!r}')

    # 8b. None of the stripped marks' shapes survives in the kept text: a numbered or lettered bracket, a line of
    # asterisks, a bold mark, an illustration placeholder.
    left = re.findall(r'\[\s*(?:\d[\d\s]*|[A-Z])\s*\]', body)
    require(not left, f'pg{n}: note markers left in the kept text: {left[:5]}')
    left = [p for p in body.split('\n\n') if re.fullmatch(r'\*[* ]*', p)]
    require(not left, f'pg{n}: asterisk lines left in the kept text: {left[:3]}')
    require(n != ISS or '=' not in body, f'pg{n}: a bold mark left in the kept text')
    require('[Illustration' not in body, f'pg{n}: an illustration placeholder left in the kept text')

    # 9. Brackets kept (rule 4): an exact inventory.
    kept_brackets = [flat(b) for b in re.findall(r'\[[^\[\]]*\]', body)]
    require(kept_brackets == KEPT_BRACKETS[n] and body.count('[') == body.count(']') == len(kept_brackets),
            f'pg{n} kept brackets {kept_brackets}')
    pending = []
    for f, literal, kind in PENDING_NOTES:
        if f == n:
            x = unique(s, literal, start, end)
            pending.append(dict(file=f'pg{n}.txt', lf_line=ledger.line(x), unit=owner(x), kind=kind,
                                covered_by=covered(x, x + len(literal)) or 'kept', preview=flat(s[x:x + 60])[:60]))
    if n == AOE:  # the producer set her italics in capitals (rule 10; Austen's precedent: kept, not reversed)
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind='italics set in capitals by the producer (ATTENTATER, STURM UND DRANG, titles), kept as '
                                 'printed, not reversed (Austen\'s precedent)'))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', lf_line=None, unit=None, covered_by='kept', preview='',
                            kind=f'italic markup kept as printed (Smith\'s precedent): {italics} underscores'))
    gaps = [m.group() for m in re.finditer(r'\S{0,20} [,.;:)](?=\s|$)', body)]
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], edition=EDITION[n], units=unit_report,
        stripped_spans=[r for _, _, r in ledger], ledger_counts=dict(counts), shapes=shapes,
        category_non_whitespace_chars=dict(chars),
        notes=dict(style=NOTE_STYLE[n], bodies=bodies, markers=markers),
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
    require(manifest['figure_id'] == 'emma_goldman', 'Manifest figure mismatch')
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
              f'as her own {g["leak"]["set_aside"]}; strip sites exact {g["sites"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {total}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    main()
