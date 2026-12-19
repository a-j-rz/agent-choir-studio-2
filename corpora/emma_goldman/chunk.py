"""Chunk the verified clean Goldman texts. Run from the repository root, after acquire.py:

    python corpora/emma_goldman/chunk.py

Reads data/raw/*.txt, data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes
data/chunks.jsonl and data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter: no split point lies in a run-in line (rule 3: the Afterword's
section numerals II-IV stay the first line of their section). The kit's title_check then verifies every unit
independently. Locators name the work, the unit's year and the division; none is finer than the unit.

What is protected comes to this file from the strip report, which acquire.py writes. It is checked against statements
that never pass through that report:
- the recipe's pinned SECTION_LINES, found in each unit's clean text by this file's own code;
- the third statement (O68): literals written here from the verified build, which nothing the build writes can move:
  the unit ids and dates, the per-unit count and digest of the run-in lines, shape tests of this file's own over every
  paragraph, and the printed headings of every unit;
- the raw recount (O73 a): this file reads the raw sources itself and, by its own literals and regexes, recounts each
  unit's kept words, its first and last eight words, the SHA-256 of its whole word sequence and the count and
  SHA-256 of its paragraphs (so a paragraph break lost or added is caught), compared with the clean text the build
  wrote.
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

BASE = Path('corpora/emma_goldman')
# (Gutenberg number, clean file), in Manifest order.
SOURCES = ((2162, 'anarchism_and_other_essays'), (43490, 'social_significance_of_the_modern_drama'),
           (60315, 'my_disillusionment_in_russia'), (74192, 'my_further_disillusionment_in_russia'),
           (71418, 'individual_society_and_the_state'))
# Independent of configuration: James's list (Smith's and the hazards audited since), and the hazards audited in
# Goldman's kept text ("Mfg. Co.", "Mlle.", "Co.").
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect',
    'Mfg', 'Mlle', 'Co'))
# ───── The third statement (O68): literals, written from the verified build ─────
# Neither acquire.py nor the strip report is read for these. Unit id: date, in clean-file order.
UNITS = {
    'eg-aoe-preface': '1910', **{f'eg-aoe-e{i:02d}': '1910' for i in range(1, 13)},
    **{k: '1914' for k in ('eg-smd-foreword', 'eg-smd-ibsen', 'eg-smd-p01', 'eg-smd-p02', 'eg-smd-p03', 'eg-smd-p04',
                           'eg-smd-strindberg', 'eg-smd-p05', 'eg-smd-p06', 'eg-smd-p07', 'eg-smd-sudermann',
                           'eg-smd-p08', 'eg-smd-p09', 'eg-smd-p10', 'eg-smd-p11', 'eg-smd-p12', 'eg-smd-p13',
                           'eg-smd-p14', 'eg-smd-p15', 'eg-smd-p16', 'eg-smd-p17', 'eg-smd-shaw', 'eg-smd-p18',
                           'eg-smd-p19', 'eg-smd-galsworthy', 'eg-smd-p20', 'eg-smd-p21', 'eg-smd-p22', 'eg-smd-p23',
                           'eg-smd-p24', 'eg-smd-yeats', 'eg-smd-p25', 'eg-smd-p26', 'eg-smd-p27', 'eg-smd-russian',
                           'eg-smd-tolstoy', 'eg-smd-p28', 'eg-smd-tchekhof', 'eg-smd-p29', 'eg-smd-p30', 'eg-smd-p31',
                           'eg-smd-p32')},
    'eg-mdr-preface': '1923', **{f'eg-mdr-c{i:02d}': '1923' for i in range(1, 22)},
    'eg-mfd-preface': '1924', **{f'eg-mfd-c{i:02d}': '1924' for i in range(1, 13)},
    'eg-iss': '1940',
}
TOTAL_UNITS = 91
# Unit id: run-in lines. Units not listed have none.
PROTECTED_COUNTS = {'eg-mfd-c12': 3}
# Per work: the SHA-256 of its run-in lines, read by shape, in order, joined by line breaks (the verified build's).
RUNIN_SHA = {
    'anarchism_and_other_essays': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'social_significance_of_the_modern_drama': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'my_disillusionment_in_russia': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'my_further_disillusionment_in_russia': '49339584ba960be6b2a17cfe7c05bcb3378fdab287fcbeaf0409a83e081afcdb',
    'individual_society_and_the_state': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
}
# A run-in line's own shape: a Roman numeral; its body opens with a letter or a quotation mark.
RUNIN_LINE_SHAPE = re.compile(r'[IVX]+')
RUNIN_BODY_SHAPE = re.compile(r'''[A-Za-z"“]''')
# A heading's shape, tested on every single-line paragraph: three or more capitals and no lower-case letter; a bare
# Roman numeral; or one to three capitalised words with no closing punctuation. None may stand alone but those pinned
# in KEPT_ALONE: her signatures (rule 6), Ferrer's signature to his letter, and the word she quotes from the stiletto.
TITLE_SHAPE = re.compile(r"[^a-z]*[A-Z]{3}[^a-z]*|[IVXL]+\.?|[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}")
TITLE_SHAPE_WORDS = 14
KEPT_ALONE = {'eg-aoe-preface': ['Emma Goldman'], 'eg-aoe-e03': ['VAILLANT!'], 'eg-aoe-e06': ['FERRER.'],
              'eg-smd-foreword': ['Emma Goldman'], 'eg-mdr-preface': ['EMMA GOLDMAN.'],
              'eg-mfd-preface': ['EMMA GOLDMAN.']}
# Unit id: its printed headings, as printed, in order. Each (CHAPTER read as Ch.) must be in its title, its locator and
# the strip report's headings; the raw recount finds the unit's start by them.
HEADS = {
    'eg-aoe-preface': ('PREFACE',),
    'eg-aoe-e01': ('ANARCHISM: WHAT IT REALLY STANDS FOR',),
    'eg-aoe-e02': ('MINORITIES VERSUS MAJORITIES',),
    'eg-aoe-e03': ('THE PSYCHOLOGY OF POLITICAL VIOLENCE',),
    'eg-aoe-e04': ('PRISONS: A SOCIAL CRIME AND FAILURE',),
    'eg-aoe-e05': ('PATRIOTISM: A MENACE TO LIBERTY',),
    'eg-aoe-e06': ('FRANCISCO FERRER AND THE MODERN SCHOOL',),
    'eg-aoe-e07': ('THE HYPOCRISY OF PURITANISM',),
    'eg-aoe-e08': ('THE TRAFFIC IN WOMEN',),
    'eg-aoe-e09': ('WOMAN SUFFRAGE',),
    'eg-aoe-e10': ("THE TRAGEDY OF WOMAN'S EMANCIPATION",),
    'eg-aoe-e11': ('MARRIAGE AND LOVE',),
    'eg-aoe-e12': ('THE MODERN DRAMA: A POWERFUL DISSEMINATOR OF RADICAL THOUGHT',),
    'eg-smd-foreword': ('FOREWORD',),
    'eg-smd-ibsen': ('THE SCANDINAVIAN DRAMA', 'HENRIK IBSEN'),
    'eg-smd-p01': ('THE PILLARS OF SOCIETY',),
    'eg-smd-p02': ("A DOLL'S HOUSE",),
    'eg-smd-p03': ('GHOSTS',),
    'eg-smd-p04': ('AN ENEMY OF SOCIETY',),
    'eg-smd-strindberg': ('STRINDBERG',),
    'eg-smd-p05': ('THE FATHER',),
    'eg-smd-p06': ('COUNTESS JULIE',),
    'eg-smd-p07': ('COMRADES',),
    'eg-smd-sudermann': ('THE GERMAN DRAMA', 'HERMANN SUDERMANN'),
    'eg-smd-p08': ('MAGDA',),
    'eg-smd-p09': ('THE FIRES OF ST. JOHN',),
    'eg-smd-p10': ('GERHART HAUPTMANN', 'LONELY LIVES'),
    'eg-smd-p11': ('THE WEAVERS',),
    'eg-smd-p12': ('THE SUNKEN BELL',),
    'eg-smd-p13': ('FRANK WEDEKIND', 'THE AWAKENING OF SPRING'),
    'eg-smd-p14': ('THE FRENCH DRAMA', 'MAETERLINCK'),
    'eg-smd-p15': ('ROSTAND', 'CHANTECLER'),
    'eg-smd-p16': ('BRIEUX', 'DAMAGED GOODS'),
    'eg-smd-p17': ('MATERNITY',),
    'eg-smd-shaw': ('THE ENGLISH DRAMA', 'GEORGE BERNARD SHAW'),
    'eg-smd-p18': ("MRS. WARREN'S PROFESSION",),
    'eg-smd-p19': ('MAJOR BARBARA',),
    'eg-smd-galsworthy': ('JOHN GALSWORTHY',),
    'eg-smd-p20': ('STRIFE',),
    'eg-smd-p21': ('JUSTICE',),
    'eg-smd-p22': ('THE PIGEON',),
    'eg-smd-p23': ('STANLEY HOUGHTON', 'HINDLE WAKES'),
    'eg-smd-p24': ('GITHA SOWERBY', 'RUTHERFORD AND SON'),
    'eg-smd-yeats': ('THE IRISH DRAMA', 'WILLIAM BUTLER YEATS'),
    'eg-smd-p25': ('WHERE THERE IS NOTHING',),
    'eg-smd-p26': ('LENOX ROBINSON', 'HARVEST'),
    'eg-smd-p27': ('T. G. MURRAY', 'MAURICE HARTE'),
    'eg-smd-russian': ('THE RUSSIAN DRAMA',),
    'eg-smd-tolstoy': ('TOLSTOY',),
    'eg-smd-p28': ('THE POWER OF DARKNESS',),
    'eg-smd-tchekhof': ('ANTON TCHEKHOF',),
    'eg-smd-p29': ('THE SEAGULL',),
    'eg-smd-p30': ('THE CHERRY ORCHARD',),
    'eg-smd-p31': ('MAXIM GORKI', "A NIGHT'S LODGING"),
    'eg-smd-p32': ('LEONID ANDREYEV', 'KING-HUNGER'),
    'eg-mdr-preface': ('PREFACE',),
    'eg-mdr-c01': ('CHAPTER I', 'DEPORTATION TO RUSSIA'),
    'eg-mdr-c02': ('CHAPTER II', 'PETROGRAD'),
    'eg-mdr-c03': ('CHAPTER III', 'DISTURBING THOUGHTS'),
    'eg-mdr-c04': ('CHAPTER IV', 'MOSCOW: FIRST IMPRESSIONS'),
    'eg-mdr-c05': ('CHAPTER V', 'MEETING PEOPLE'),
    'eg-mdr-c06': ('CHAPTER VI', 'PREPARING FOR AMERICAN DEPORTEES'),
    'eg-mdr-c07': ('CHAPTER VII', 'REST HOMES FOR WORKERS'),
    'eg-mdr-c08': ('CHAPTER VIII', 'THE FIRST OF MAY IN PETROGRAD'),
    'eg-mdr-c09': ('CHAPTER IX', 'INDUSTRIAL MILITARIZATION'),
    'eg-mdr-c10': ('CHAPTER X', 'THE BRITISH LABOUR MISSION'),
    'eg-mdr-c11': ('CHAPTER XI', 'A VISIT FROM THE UKRAINA'),
    'eg-mdr-c12': ('CHAPTER XII', 'BENEATH THE SURFACE'),
    'eg-mdr-c13': ('CHAPTER XIII', 'JOINING THE MUSEUM OF THE REVOLUTION'),
    'eg-mdr-c14': ('CHAPTER XIV', 'PETROPAVLOVSK AND SCHLÜSSELBURG'),
    'eg-mdr-c15': ('CHAPTER XV', 'THE TRADE UNIONS'),
    'eg-mdr-c16': ('CHAPTER XVI', 'MARIA SPIRIDONOVA'),
    'eg-mdr-c17': ('CHAPTER XVII', 'ANOTHER VISIT TO PETER KROPOTKIN'),
    'eg-mdr-c18': ('CHAPTER XVIII', 'EN ROUTE'),
    'eg-mdr-c19': ('CHAPTER XIX', 'IN KHARKOV'),
    'eg-mdr-c20': ('CHAPTER XX', 'POLTAVA'),
    'eg-mdr-c21': ('CHAPTER XXI', 'KIEV'),
    'eg-mfd-preface': ('PREFACE',),
    'eg-mfd-c01': ('CHAPTER I', 'ODESSA'),
    'eg-mfd-c02': ('CHAPTER II', 'RETURNING TO MOSCOW'),
    'eg-mfd-c03': ('CHAPTER III', 'BACK IN PETROGRAD'),
    'eg-mfd-c04': ('CHAPTER IV', 'ARCHANGEL AND RETURN'),
    'eg-mfd-c05': ('CHAPTER V', 'DEATH AND FUNERAL OF PETER KROPOTKIN'),
    'eg-mfd-c06': ('CHAPTER VI', 'KRONSTADT'),
    'eg-mfd-c07': ('CHAPTER VII', 'PERSECUTION OF ANARCHISTS'),
    'eg-mfd-c08': ('CHAPTER VIII', 'TRAVELLING SALESMEN OF THE REVOLUTION'),
    'eg-mfd-c09': ('CHAPTER IX', 'EDUCATION AND CULTURE'),
    'eg-mfd-c10': ('CHAPTER X', 'EXPLOITING THE FAMINE'),
    'eg-mfd-c11': ('CHAPTER XI', 'THE SOCIALIST REPUBLIC RESORTS TO DEPORTATION'),
    'eg-mfd-c12': ('CHAPTER XII', 'AFTERWORD'),
    'eg-iss': ('THE INDIVIDUAL, SOCIETY AND THE STATE',),
}
# Unit id: its division as its title and locator carry it after the work's name (None: the title is the work's alone).
# The country and playwright of a 43490 unit come from headings printed before it, so they are pinned here.
DIVISIONS = {
    'eg-aoe-preface': 'Preface',
    'eg-aoe-e01': 'Anarchism: What It Really Stands For',
    'eg-aoe-e02': 'Minorities Versus Majorities',
    'eg-aoe-e03': 'The Psychology of Political Violence',
    'eg-aoe-e04': 'Prisons: A Social Crime and Failure',
    'eg-aoe-e05': 'Patriotism: A Menace to Liberty',
    'eg-aoe-e06': 'Francisco Ferrer and the Modern School',
    'eg-aoe-e07': 'The Hypocrisy of Puritanism',
    'eg-aoe-e08': 'The Traffic in Women',
    'eg-aoe-e09': 'Woman Suffrage',
    'eg-aoe-e10': "The Tragedy of Woman's Emancipation",
    'eg-aoe-e11': 'Marriage and Love',
    'eg-aoe-e12': 'The Modern Drama: A Powerful Disseminator of Radical Thought',
    'eg-smd-foreword': 'Foreword',
    'eg-smd-ibsen': 'The Scandinavian Drama, Henrik Ibsen',
    'eg-smd-p01': 'The Scandinavian Drama, Henrik Ibsen, The Pillars of Society',
    'eg-smd-p02': "The Scandinavian Drama, Henrik Ibsen, A Doll's House",
    'eg-smd-p03': 'The Scandinavian Drama, Henrik Ibsen, Ghosts',
    'eg-smd-p04': 'The Scandinavian Drama, Henrik Ibsen, An Enemy of Society',
    'eg-smd-strindberg': 'The Scandinavian Drama, Strindberg',
    'eg-smd-p05': 'The Scandinavian Drama, Strindberg, The Father',
    'eg-smd-p06': 'The Scandinavian Drama, Strindberg, Countess Julie',
    'eg-smd-p07': 'The Scandinavian Drama, Strindberg, Comrades',
    'eg-smd-sudermann': 'The German Drama, Hermann Sudermann',
    'eg-smd-p08': 'The German Drama, Hermann Sudermann, Magda',
    'eg-smd-p09': 'The German Drama, Hermann Sudermann, The Fires of St. John',
    'eg-smd-p10': 'The German Drama, Gerhart Hauptmann, Lonely Lives',
    'eg-smd-p11': 'The German Drama, Gerhart Hauptmann, The Weavers',
    'eg-smd-p12': 'The German Drama, Gerhart Hauptmann, The Sunken Bell',
    'eg-smd-p13': 'The German Drama, Frank Wedekind, The Awakening of Spring',
    'eg-smd-p14': 'The French Drama, Maeterlinck',
    'eg-smd-p15': 'The French Drama, Rostand, Chantecler',
    'eg-smd-p16': 'The French Drama, Brieux, Damaged Goods',
    'eg-smd-p17': 'The French Drama, Brieux, Maternity',
    'eg-smd-shaw': 'The English Drama, George Bernard Shaw',
    'eg-smd-p18': "The English Drama, George Bernard Shaw, Mrs. Warren's Profession",
    'eg-smd-p19': 'The English Drama, George Bernard Shaw, Major Barbara',
    'eg-smd-galsworthy': 'The English Drama, John Galsworthy',
    'eg-smd-p20': 'The English Drama, John Galsworthy, Strife',
    'eg-smd-p21': 'The English Drama, John Galsworthy, Justice',
    'eg-smd-p22': 'The English Drama, John Galsworthy, The Pigeon',
    'eg-smd-p23': 'The English Drama, Stanley Houghton, Hindle Wakes',
    'eg-smd-p24': 'The English Drama, Githa Sowerby, Rutherford and Son',
    'eg-smd-yeats': 'The Irish Drama, William Butler Yeats',
    'eg-smd-p25': 'The Irish Drama, William Butler Yeats, Where There Is Nothing',
    'eg-smd-p26': 'The Irish Drama, Lenox Robinson, Harvest',
    'eg-smd-p27': 'The Irish Drama, T. G. Murray, Maurice Harte',
    'eg-smd-russian': 'The Russian Drama',
    'eg-smd-tolstoy': 'The Russian Drama, Tolstoy',
    'eg-smd-p28': 'The Russian Drama, Tolstoy, The Power of Darkness',
    'eg-smd-tchekhof': 'The Russian Drama, Anton Tchekhof',
    'eg-smd-p29': 'The Russian Drama, Anton Tchekhof, The Seagull',
    'eg-smd-p30': 'The Russian Drama, Anton Tchekhof, The Cherry Orchard',
    'eg-smd-p31': "The Russian Drama, Maxim Gorki, A Night's Lodging",
    'eg-smd-p32': 'The Russian Drama, Leonid Andreyev, King-Hunger',
    'eg-mdr-preface': 'Preface',
    'eg-mdr-c01': 'Ch. I, Deportation to Russia',
    'eg-mdr-c02': 'Ch. II, Petrograd',
    'eg-mdr-c03': 'Ch. III, Disturbing Thoughts',
    'eg-mdr-c04': 'Ch. IV, Moscow: First Impressions',
    'eg-mdr-c05': 'Ch. V, Meeting People',
    'eg-mdr-c06': 'Ch. VI, Preparing for American Deportees',
    'eg-mdr-c07': 'Ch. VII, Rest Homes for Workers',
    'eg-mdr-c08': 'Ch. VIII, The First of May in Petrograd',
    'eg-mdr-c09': 'Ch. IX, Industrial Militarization',
    'eg-mdr-c10': 'Ch. X, The British Labour Mission',
    'eg-mdr-c11': 'Ch. XI, A Visit from the Ukraina',
    'eg-mdr-c12': 'Ch. XII, Beneath the Surface',
    'eg-mdr-c13': 'Ch. XIII, Joining the Museum of the Revolution',
    'eg-mdr-c14': 'Ch. XIV, Petropavlovsk and Schlüsselburg',
    'eg-mdr-c15': 'Ch. XV, The Trade Unions',
    'eg-mdr-c16': 'Ch. XVI, Maria Spiridonova',
    'eg-mdr-c17': 'Ch. XVII, Another Visit to Peter Kropotkin',
    'eg-mdr-c18': 'Ch. XVIII, En Route',
    'eg-mdr-c19': 'Ch. XIX, In Kharkov',
    'eg-mdr-c20': 'Ch. XX, Poltava',
    'eg-mdr-c21': 'Ch. XXI, Kiev',
    'eg-mfd-preface': 'Preface',
    'eg-mfd-c01': 'Ch. I, Odessa',
    'eg-mfd-c02': 'Ch. II, Returning to Moscow',
    'eg-mfd-c03': 'Ch. III, Back in Petrograd',
    'eg-mfd-c04': 'Ch. IV, Archangel and Return',
    'eg-mfd-c05': 'Ch. V, Death and Funeral of Peter Kropotkin',
    'eg-mfd-c06': 'Ch. VI, Kronstadt',
    'eg-mfd-c07': 'Ch. VII, Persecution of Anarchists',
    'eg-mfd-c08': 'Ch. VIII, Travelling Salesmen of the Revolution',
    'eg-mfd-c09': 'Ch. IX, Education and Culture',
    'eg-mfd-c10': 'Ch. X, Exploiting the Famine',
    'eg-mfd-c11': 'Ch. XI, The Socialist Republic Resorts to Deportation',
    'eg-mfd-c12': 'Ch. XII, Afterword',
    'eg-iss': None,
}
# Clean file: the work's name, as every chunk's work, title and locator carry it.
WORKS = {'anarchism_and_other_essays': 'Anarchism and Other Essays', 'social_significance_of_the_modern_drama': 'The Social Significance of the Modern Drama', 'my_disillusionment_in_russia': 'My Disillusionment in Russia', 'my_further_disillusionment_in_russia': 'My Further Disillusionment in Russia', 'individual_society_and_the_state': 'The Individual, Society and the State'}
# ───── The raw recount (O73 a): this file's own reading of the raw sources ─────
# Per file: where the last unit's text ends (the first line of the back matter), and the raw spans that are not hers
# lying inside a unit's range (from a literal to the end of another, both included): contents, half-titles, the
# epigraph, the byline. Paragraphs that are notes ("[n] ..." or "FOOTNOTE:") or rows of asterisks are dropped by shape;
# note markers ("[n]", "[A]") and bold marks ("=") are removed where they stand.
RECOUNT_TAIL = {2162: "End of Project Gutenberg's", 43490: '  ANARCHISM\n  _AND OTHER ESSAYS_', 60315: None,
                74192: 'THE END\n', 71418: 'This pamphlet is sponsored'}
RECOUNT_CUTS = {
    2162: [('ANARCHY.\n', 'JOHN HENRY MACKAY.')],
    43490: [('TABLE OF CONTENTS', 'King-Hunger                           302'),
            ('THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA\n\n', 'THE SOCIAL SIGNIFICANCE OF THE MODERN DRAMA')],
    60315: [('CONTENTS\n', 'KIEV                                      211'),
            ('MY DISILLUSIONMENT IN RUSSIA\n\n\n\n\nCHAPTER I', 'MY DISILLUSIONMENT IN RUSSIA')],
    74192: [('CONTENTS\n', 'AFTERWORD                                              144'),
            ('MY FURTHER DISILLUSIONMENT\nIN RUSSIA', 'MY FURTHER DISILLUSIONMENT IN RUSSIA')],
    71418: [('By\n\nEMMA GOLDMAN', 'By\n\nEMMA GOLDMAN')],
}
# The recipe's pinned lists (acquire.py's SECTION_LINES), loaded as data: never the strip report.
_spec = importlib.util.spec_from_file_location('goldman_acquire_pinned', BASE / 'acquire.py')
PINNED = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PINNED)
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


def runin_by_shape(text):
    """The run-in lines of a unit, by this file's own reading: the first line of every paragraph that has more than
    one line (rendering flattens every printed paragraph to one line; only a run-in join adds a line break)."""
    return [p.split('\n', 1)[0] for p in text.split('\n\n') if '\n' in p]


def raw_recount(n, uids):
    """{unit id: (words, first eight, last eight, SHA-256 of all its words, (paragraphs, SHA-256 of them))} for one
    raw source, by this file's own reading: the envelope by its
    own pattern; each unit from its printed headings, each a whole line, consecutive with only blank lines between,
    the first such run after the last unit's; to the next unit's start or the file's tail; RECOUNT_CUTS removed; note
    and asterisk paragraphs dropped; markers and bold marks removed."""
    raw = (BASE / f'data/raw/pg{n}.txt').read_bytes().decode('utf-8').replace('\r\n', '\n')
    a = re.search(r'(?m)^\*\*\* START OF [^\n]*\n', raw).end()
    b = re.search(r'(?m)^\*\*\* END OF ', raw).start()
    body = raw[a:b]
    for first, last in RECOUNT_CUTS[n]:
        x = body.index(first)
        y = body.index(last, x) + len(last)
        require(body.count(first) == 1, f'pg{n}: recount cut not unique: {first[:30]!r}')
        body = body[:x] + '\n\n' + body[y:]
    if RECOUNT_TAIL[n]:
        body = body[:body.index(RECOUNT_TAIL[n])]
    starts, at = [], 0
    for uid in uids:
        pattern = r'(?m)^[ \t]*' + r'[ \t]*\n(?:[ \t]*\n)+[ \t]*'.join(re.escape(h) for h in HEADS[uid]) + r'[ \t]*\n'
        m = re.compile(pattern).search(body, at)
        require(m is not None, f'pg{n}: recount: {uid} heading not found')
        starts.append((m.start(), m.end()))
        at = m.end()
    out = {}
    for i, uid in enumerate(uids):
        text = body[starts[i][1]:starts[i + 1][0] if i + 1 < len(uids) else len(body)]
        paras = [p for p in re.split(r'\n[ \t]*\n', text) if p.strip()]
        paras = [p for p in paras if not re.match(r'\s*(?:\[\d+\] |FOOTNOTE:)', p) and not re.fullmatch(r'[\s*]+', p)]
        paras = [re.sub(r'\[(?:\d+|[A-D])\]', '', p) for p in paras]
        if n == 71418:
            paras = [p.replace('=', '') for p in paras]
        w = ' '.join(paras).split()
        out[uid] = (len(w), w[:8], w[-8:], sha(' '.join(w).encode('utf-8')), paragraph_digest(paras))
    return out


def paragraph_digest(paragraphs):
    """(count, SHA-256) of a unit's paragraphs, each read as its words joined by single spaces, one per line, so a
    paragraph break lost or added changes it."""
    lines = [' '.join(p.split()) for p in paragraphs]
    return len(lines), sha('\n'.join(lines).encode('utf-8'))


def pinned_protection(uid, text):
    """The section lines of one unit, from the recipe's pinned list alone, found in its clean text by this file's own
    code: each pinned line, in order, opening a paragraph, its body on the next line. Returns [(line, start, end)]."""
    lines = []
    for line in PINNED.SECTION_LINES.get(uid, []):
        hits = [m for m in re.finditer(r'(?:^|(?<=\n\n))' + re.escape(line) + r'\n(?=\S)', text)]
        require(len(hits) == 1, f'{uid}: section_lines: pinned line found {len(hits)} times opening a paragraph: {line!r}')
        lines.append((line, hits[0].start(), hits[0].end() - 1))
    return lines


def protection_check(uid, text, record, protected, ends):
    """The protected lines equal what the pinned list and this file's shape reading give; no chunk ends (at `ends`, the
    offsets where a chunk other than the last ends) on or inside a run-in line."""
    pinned = pinned_protection(uid, text)
    by_shape = Counter(runin_by_shape(text))
    require(Counter(record['run_in_titles']) == by_shape, f'{uid}: run_in_titles: the strip report differs from the '
            f'run-in lines read by shape')
    require(Counter(protected.lines) == by_shape, f'{uid}: run_in_titles: protected lines differ from the shape reading')
    require(Counter(line for line, _, _ in pinned) == by_shape, f'{uid}: run_in_titles: the pinned lines differ from '
            f'the shape reading')
    spans = [(a, b, e) for e, a, b in pinned]
    spans += [(m.start(), m.start() + len(m.group().split('\n', 1)[0]), m.group().split('\n', 1)[0])
              for m in re.finditer(r'(?:^|(?<=\n\n))[^\n]+\n(?=\S)', text)]
    for e in ends:
        for a, b, entry in spans:
            require(not a < e <= b, f'{uid}: a chunk ends at offset {e}, on or inside {entry[:60]!r}')


def _heading_form(s):
    return ' '.join(s.replace('_', ' ').upper().split())


def third_statement_check(uid, text, record):
    """The literals above, which the build never reads: per-unit counts, shapes over every paragraph, the headings."""
    n = PROTECTED_COUNTS.get(uid, 0)
    for where, k in (('shape', len(runin_by_shape(text))), ('strip report', len(record['run_in_titles']))):
        require(k == n, f'{uid}: run_in_titles: {k} in the {where}, not the {n} the third statement pins')
    alone = []
    for para in text.split('\n\n'):
        line = para.strip()
        if '\n' not in para and len(line.split()) <= TITLE_SHAPE_WORDS and TITLE_SHAPE.fullmatch(line):
            alone.append(line)
    require(alone == KEPT_ALONE.get(uid, []), f'{uid}: title-shaped lines standing alone {alone}, not the pinned '
            f'{KEPT_ALONE.get(uid, [])}')
    for para in text.split('\n\n'):
        if '\n' in para:
            line, body = para.split('\n', 1)
            require(RUNIN_LINE_SHAPE.fullmatch(line) and RUNIN_BODY_SHAPE.match(body) and '\n' not in body,
                    f'{uid}: run_in_titles: a run-in line out of shape: {para[:80]!r}')
    require(tuple(record['headings']) == HEADS[uid], f'{uid}: printed headings {record["headings"]} differ from the '
            f'third statement\'s {HEADS[uid]}')
    for head in HEADS[uid]:
        phrase = re.sub(r'^CHAPTER ', 'CH. ', head)
        pat = re.compile(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)')
        for where, s in (('title', record['title']), ('locator', record['locator'])):
            require(pat.search(_heading_form(s)), f'{uid}: heading words: {phrase!r} not in its {where}: {s!r}')


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'emma_goldman' and manifest['author'] == 'Emma Goldman', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, _ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations, protected_counts = {}, {}, [], Counter()
    recounted = 0
    for (n, name), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        units = list(parse_units(raw.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in sr['units']] == [k for k in UNITS if k in meta],
                f'{name}: unit order or count')
        lines_by_shape = [line for _, _, text in units for line in runin_by_shape(text)]
        digest = sha('\n'.join(lines_by_shape).encode('utf-8'))
        require(digest == RUNIN_SHA[name], f'{name}: run-in lines differ from the verified build ({len(lines_by_shape)} '
                f'lines, SHA-256 {digest})')
        recount = raw_recount(n, [u[0] for u in units])
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            w = text.split()
            # Kept paragraphs are one line each but for a run-in join, whose numeral line is its own raw paragraph.
            require(recount[uid] == (len(w), w[:8], w[-8:], sha(' '.join(w).encode('utf-8')),
                                     paragraph_digest(re.split(r'\n+', text))),
                    f'{uid}: the raw recount differs from the kept text: recount {recount[uid][0]} words, '
                    f'{recount[uid][1]} ... {recount[uid][2]}, {recount[uid][4][0]} paragraphs; kept {len(w)} words, '
                    f'{w[:8]} ... {w[-8:]}, {len(re.split(chr(10) + '+', text))} lines')
            recounted += 1
            require(label == u['title'] and u['work'] == WORKS[name], f'{uid}: unit label or work name')
            division = DIVISIONS[uid]
            require(label == (WORKS[name] if division is None else f'{WORKS[name]}, {division}'),
                    f'{uid}: title {label!r} differs from the pinned work and division')
            require(u['locator'] == f'{WORKS[name]} ({UNITS[uid]})' + ('' if division is None else f', {division}'),
                    f'{uid}: locator {u["locator"]!r} differs from the pinned work, date and division')
            require(u['date'] == dating['date'] == UNITS[uid] == LOCATOR_YEAR.search(u['locator'])[1]
                    and dating['date_precision'] == 'year' and dating['date_label'] == UNITS[uid]
                    and dating['basis'] == u['basis'],
                    f'{uid}: date differs among the strip report, the Manifest, the locator and this file')
            locator, work = u['locator'], u['work']
            require(locator == f'{work} ({UNITS[uid]})' or locator.startswith(f'{work} ({UNITS[uid]}), '),
                    f'{uid}: locator shape')
            protected = Protected(lines=frozenset(u['run_in_titles']))
            require(len(protected.lines) == len(u['run_in_titles']), f'{uid}: a protected text listed twice')
            protected_counts['run_in_titles'] += len(protected.lines)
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
                                   genre=manifest['genre'], translator=None, source=n, source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == list(UNITS) and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(protected_counts['run_in_titles'] == sum(PROTECTED_COUNTS.values()), 'Run-in line total')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    for work in dict.fromkeys(c['work'] for c in chunks):
        subset = [c for c in chunks if c['work'] == work]
        per_work[work] = dict(chunk_count=len(subset), units=len({c['book'] for c in subset}),
                              words=sum(c['word_count'] for c in subset), word_counts=word_stats(subset))
    # No chunk may be a heading on its own: every stripped heading.
    headings = {' '.join(h.split()) for r in strip.values() for u in r['units'] for h in u['headings']}
    heading_only = [c['chunk_id'] for c in chunks if ' '.join(c['text'].split()) in headings]
    require(not heading_only, f'Heading-only chunks: {heading_only}')

    payload, digest = serialise(chunks)
    stats = word_stats(chunks)
    kinds = Counter(c['kind'] for c in cuts)
    report = dict(schema_version=1, total_chunks=len(chunks), unit_count=len(seen), word_counts=stats,
                  p90_method='nearest rank', split_units=split_units, chunks_sha256=digest, clean_sha256=clean_hashes,
                  config_sha256=sha(config_bytes), manifest_sha256=sha(manifest_bytes), per_work=per_work,
                  per_unit=dict(Counter(c['book'] for c in chunks)), protected=dict(protected_counts),
                  raw_recount_units=recounted, title_check_passed=True, nonparagraph_splits=cuts,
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
    print(f'Protected: {dict(protected_counts)}; raw recount: {recounted} units; nonparagraph splits: '
          f'{report["split_counts"]}; paragraph ends on an abbreviation: {len(paragraph_end_abbreviations)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
