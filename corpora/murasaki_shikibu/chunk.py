"""Chunk the verified clean Murasaki Shikibu texts. Run from the repository root, after acquire.py:

    python corpora/murasaki_shikibu/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json, and data/raw/*.txt for the
recount; writes data/chunks.jsonl and data/chunk_report.json. No model calls.

Every unit is split with the kit's protected splitter. Nothing in her kept text needs protecting: every heading is
stripped (Rule 3) and no run-in title or label is kept. So the protection is empty, and the kit's title_check still
verifies that the pieces reproduce each unit. No locator is finer than its unit.

The third statement (O68): this file's guards take their expectations from literals written here, from the build
verified at P10-F26, never from what acquire.py writes and never from lists both stages read. Per unit: its date and
date label, its title words and Waley's numbering, the number of kept paragraphs, every paragraph of eight words or
fewer exactly, and every run of two or more words in capitals. Shape tests of this file's own run over every
paragraph, one for each kind of mark the recipe strips.

The recount (O73): a statement of the kept text that this file does not share with the build. raw_recount() reads
the raw files itself, finds each unit by its own regexes and literals, removes the marks by its own regexes, and
gives each unit's text; the build's text must equal it with white space ignored, paragraph for paragraph, and its
first and last eight words must match.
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

BASE = Path('corpora/murasaki_shikibu')
# (Gutenberg number, clean file, translator, raw SHA-256), in Manifest order.
SOURCES = ((66057, 'genji_1', 'Arthur Waley', '5290fcd9644228c3f61eee6787533e2c9db7bc073677619facb10a127533e0a8'),
           (67111, 'genji_2', 'Arthur Waley', 'bdc7a206fefff438f6e8b27ad6d1e7c5b5457ba513bae70f6942ab1f550efd5c'),
           (75852, 'genji_3', 'Arthur Waley', '53a1e83b951a9313c2684a0f5026b1c025f28edb3f4af930daf1d954b7ca98f1'),
           (77408, 'genji_4', 'Arthur Waley', '01a44b37a494bec818d42e8ce80421b5fe31b0fb08eac5614a34f8975b783b01'),
           (47151, 'diary', 'Annie Shepley Omori and Kochi Doi',
            'bbd1f1d8aa478e3eb52722de169b897d3e6cb25e8926e02222b24f4fb2f1eff0'))
# Independent of configuration: Smith's list as Kant's chunk.py carries it, and the hazards audited in her kept text
# (see chunking.json).
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g'))
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
W_GENJI = 'The Tale of Genji'
W_DIARY = 'The Diary of Murasaki Shikibu'
GENRE = ('Court fiction and a court diary: a prose tale of the Heian court with its poems, and a diary of service to '
         'an empress')

# ───── The third statement (O68): literals, written from the verified build ─────
DATE, DATE_LABEL, PRECISION = '1010', 'c. 1010', 'year'
BASIS = ('Written by about 1010: the diary\'s entries run from 1008 into 1010, and it mentions the tale in 1008; '
         'the tale\'s composition is not dated more finely.')
# The tale's units: id -> (Waley's part and year, Waley's numeral, the title, the printed heading paragraphs' words).
GENJI_UNITS = {
    'ms-genji-01': ('The Tale of Genji, 1925', 'I', 'Kiritsubo', ('CHAPTER I', 'KIRITSUBO')),
    'ms-genji-02': ('The Tale of Genji, 1925', 'II', 'The Broom-Tree', ('CHAPTER II', 'THE BROOM-TREE')),
    'ms-genji-03': ('The Tale of Genji, 1925', 'III', 'Utsusemi', ('CHAPTER III', 'UTSUSEMI')),
    'ms-genji-04': ('The Tale of Genji, 1925', 'IV', 'Yūgao', ('CHAPTER IV', 'YŪGAO')),
    'ms-genji-05': ('The Tale of Genji, 1925', 'V', 'Murasaki', ('CHAPTER V', 'MURASAKI')),
    'ms-genji-06': ('The Tale of Genji, 1925', 'VI', 'The Saffron-Flower', ('CHAPTER VI', 'THE SAFFRON-FLOWER')),
    'ms-genji-07': ('The Tale of Genji, 1925', 'VII', 'The Festival of Red Leaves',
                    ('CHAPTER VII', 'THE FESTIVAL OF RED LEAVES')),
    'ms-genji-08': ('The Tale of Genji, 1925', 'VIII', 'The Flower Feast', ('CHAPTER VIII', 'THE FLOWER FEAST')),
    'ms-genji-09': ('The Tale of Genji, 1925', 'IX', 'Aoi', ('CHAPTER IX', 'AOI')),
    'ms-genji-10': ('The Sacred Tree, 1926', 'X', 'The Sacred Tree', ('THE SACRED TREE', 'CHAPTER X', 'THE SACRED TREE')),
    'ms-genji-11': ('The Sacred Tree, 1926', 'XI', 'The Village of Falling Flowers',
                    ('CHAPTER XI', 'THE VILLAGE OF FALLING FLOWERS')),
    'ms-genji-12': ('The Sacred Tree, 1926', 'XII', 'Exile at Suma', ('CHAPTER XII', 'EXILE AT SUMA')),
    'ms-genji-13': ('The Sacred Tree, 1926', 'XIII', 'Akashi', ('CHAPTER XIII', 'AKASHI')),
    'ms-genji-14': ('The Sacred Tree, 1926', 'XIV', 'The Flood Gauge', ('CHAPTER XIV', 'THE FLOOD GAUGE')),
    'ms-genji-15': ('The Sacred Tree, 1926', 'XV', 'The Palace in the Tangled Woods',
                    ('CHAPTER XV', 'THE PALACE IN THE TANGLED WOODS')),
    'ms-genji-16': ('The Sacred Tree, 1926', 'XVI', 'A Meeting at the Frontier', ('CHAPTER XVI', 'A MEETING AT THE FRONTIER')),
    'ms-genji-17': ('The Sacred Tree, 1926', 'XVII', 'The Picture Competition', ('CHAPTER XVII', 'THE PICTURE COMPETITION')),
    'ms-genji-18': ('The Sacred Tree, 1926', 'XVIII', 'The Wind in the Pine-Trees',
                    ('CHAPTER XVIII', 'THE WIND IN THE PINE-TREES')),
    'ms-genji-19': ('A Wreath of Cloud, 1927', 'I', 'A Wreath of Cloud',
                    ('A WREATH OF CLOUD', 'A WREATH OF CLOUD', 'CHAPTER I', 'A WREATH OF CLOUD')),
    'ms-genji-20': ('A Wreath of Cloud, 1927', 'II', 'Asagao', ('CHAPTER II', 'ASAGAO')),
    'ms-genji-21': ('A Wreath of Cloud, 1927', 'III', 'The Maiden', ('CHAPTER III', 'THE MAIDEN')),
    'ms-genji-22': ('A Wreath of Cloud, 1927', 'IV', 'Tamakatsura', ('CHAPTER IV', 'TAMAKATSURA')),
    'ms-genji-23': ('A Wreath of Cloud, 1927', 'V', 'The First Song of the Year', ('CHAPTER V', 'THE FIRST SONG OF THE YEAR')),
    'ms-genji-24': ('A Wreath of Cloud, 1927', 'VI', 'The Butterflies', ('CHAPTER VI', 'THE BUTTERFLIES')),
    'ms-genji-25': ('A Wreath of Cloud, 1927', 'VII', 'The Glow-Worm', ('CHAPTER VII', 'THE GLOW-WORM')),
    'ms-genji-26': ('A Wreath of Cloud, 1927', 'VIII', 'A Bed of Carnations', ('CHAPTER VIII', 'A BED OF CARNATIONS')),
    'ms-genji-27': ('A Wreath of Cloud, 1927', 'IX', 'The Flares', ('CHAPTER IX', 'THE FLARES')),
    'ms-genji-28': ('A Wreath of Cloud, 1927', 'X', 'The Typhoon', ('CHAPTER X', 'THE TYPHOON')),
    'ms-genji-29': ('Blue Trousers, 1928', 'I', 'The Royal Visit', ('BLUE TROUSERS', 'CHAPTER I', 'THE ROYAL VISIT')),
    'ms-genji-30': ('Blue Trousers, 1928', 'II', 'Blue Trousers', ('CHAPTER II', 'BLUE TROUSERS')),
    'ms-genji-31': ('Blue Trousers, 1928', 'III', 'Makibashira', ('CHAPTER III', 'MAKIBASHIRA')),
    'ms-genji-32': ('Blue Trousers, 1928', 'IV', 'The Spray of Plum-Blossom', ('CHAPTER IV', 'THE SPRAY OF PLUM-BLOSSOM')),
    'ms-genji-33': ('Blue Trousers, 1928', 'V', 'Fuji no Uraba', ('CHAPTER V', 'FUJI NO URABA')),
    'ms-genji-34': ('Blue Trousers, 1928', 'VI', 'Wakana, Part I', ('CHAPTER VI', 'WAKANA', '(‘Young Shoots’)', 'PART I')),
    'ms-genji-35': ('Blue Trousers, 1928', 'VII', 'Wakana, Part II', ('CHAPTER VII', 'WAKANA', '(‘Young Shoots’)', 'PART II')),
    'ms-genji-36': ('Blue Trousers, 1928', 'VIII', 'Kashiwagi', ('CHAPTER VIII', 'KASHIWAGI')),
    'ms-genji-37': ('Blue Trousers, 1928', 'IX', 'The Flute', ('CHAPTER IX', 'THE FLUTE')),
    'ms-genji-39': ('Blue Trousers, 1928', 'X', 'Yūgiri', ('CHAPTER X', 'YŪGIRI')),
    'ms-genji-40': ('Blue Trousers, 1928', 'XI', 'The Law', ('CHAPTER XI', 'THE LAW')),
    'ms-genji-41': ('Blue Trousers, 1928', 'XII', 'Mirage', ('CHAPTER XII', 'MIRAGE')),
}
# The diary's units: id -> (the part's title, the opening words of its first paragraph as the raw file prints them).
DIARY_UNITS = {
    'ms-diary-1': ('Part 1: As the autumn season approaches', 'As the autumn season approaches the Tsuchimikado'),
    'ms-diary-2': ('Part 2: The first day of the Frost month', 'The first day of the Frost month was the fiftieth'),
    'ms-diary-3': ('Part 3: Lady Dainagon is very small', 'LADY DAINAGON is very small and refined'),
    'ms-diary-4': ('Part 4: On the eleventh of the First month', 'On the eleventh of the First month, in the early'),
}
UNITS = [*GENJI_UNITS, *DIARY_UNITS]
TOTAL_UNITS = 44
# The units of each clean file, in order.
FILE_UNITS = {'genji_1': UNITS[0:9], 'genji_2': UNITS[9:18], 'genji_3': UNITS[18:28], 'genji_4': UNITS[28:40],
              'diary': UNITS[40:44]}
# BEGIN THIRD-STATEMENT COUNTS
# Unit id: the number of kept paragraphs.
PARAGRAPHS = {
    'ms-genji-01': 51, 'ms-genji-02': 103, 'ms-genji-03': 30, 'ms-genji-04': 105, 'ms-genji-05': 57,
    'ms-genji-06': 43, 'ms-genji-07': 39, 'ms-genji-08': 14, 'ms-genji-09': 67, 'ms-genji-10': 85, 'ms-genji-11': 5,
    'ms-genji-12': 60, 'ms-genji-13': 53, 'ms-genji-14': 41, 'ms-genji-15': 31, 'ms-genji-16': 12, 'ms-genji-17': 38,
    'ms-genji-18': 29, 'ms-genji-19': 37, 'ms-genji-20': 33, 'ms-genji-21': 81, 'ms-genji-22': 64, 'ms-genji-23': 26,
    'ms-genji-24': 39, 'ms-genji-25': 36, 'ms-genji-26': 34, 'ms-genji-27': 6, 'ms-genji-28': 23, 'ms-genji-29': 39,
    'ms-genji-30': 19, 'ms-genji-31': 72, 'ms-genji-32': 16, 'ms-genji-33': 30, 'ms-genji-34': 93, 'ms-genji-35': 70,
    'ms-genji-36': 22, 'ms-genji-37': 12, 'ms-genji-39': 65, 'ms-genji-40': 26, 'ms-genji-41': 25, 'ms-diary-1': 68,
    'ms-diary-2': 42, 'ms-diary-3': 28, 'ms-diary-4': 18,
}
# Every kept paragraph of SHORT_WORDS words or fewer, unit by unit, exactly (a heading or label left in would be one).
SHORT_PARAGRAPHS = {
    'ms-genji-02': ["This is apt to be very trying."],
    'ms-genji-31': ["That does not sound very kind, she thought."],
    'ms-diary-1': ["His answer:", "Nowadays people are carrying pretty folding fans.", "Tenth day of the Long-moon month.", "There were two stands for kettles."],
    'ms-diary-2': ["Lady Dainagon returned this answer:"], 'ms-diary-4': ["I wrote back:"],
}
# Every run of two or more words in capitals, unit by unit, exactly: the diary's names of ladies printed in capitals.
CAPITAL_RUNS = {
    'ms-diary-3': ["LADY DAINAGON", "LADY SENJI", "LADY KOSHOSHO", "LADY MIYA-NO-NAISHI", "LADY SHIKIBU", "LADY ATTENDANT MYAKI", "LADY GOSETCHI-NO-BEN", "LADY KOMA", "LADY CHUJO", "LADY IZUMI SHIKIBU", "MASA HIRA EMON", "LADY SEISHONAGON"],
}
# END THIRD-STATEMENT COUNTS
SHORT_WORDS = 8
# Shapes of the marks the recipe strips; no kept paragraph may match any of them.
NOT_HERS = {
    'note marker or bracket': re.compile(r'[\[\]]'),
    'brace': re.compile(r'[{}]'),
    'correction mark': re.compile(r'♦|replaced with'),
    'chapter heading': re.compile(r'(?i)\bchapter [IVXL]+\b'),
    'dateline': re.compile(r'A\.D\. \d{4}'),
    'separator': re.compile(r'\*\s*\*'),
    'illustration': re.compile(r'Illustration'),
    'transcriber or producer': re.compile(r'Transcriber|Project Gutenberg|changed to|Italici[sz]ed'),
    'translator or editor credit': re.compile(r'\b(?:Waley|Omori|Lowell|Houghton|Riverside|Trevelyan|MacCarthy|'
                                              r'MacCARTHY|Mortimer|Zoete)\b|\bDoi\b|\(‘Young Shoots’\)'),
    'genealogical table': re.compile(r'[│┌└├]'),
    # A space left before punctuation where a strip took a word but not the space (verifier round 1, E1).
    'space before punctuation': re.compile(r' [,;:!?]| \.(?=\s|$)'),
}
# A run of two or more words in capitals (numerals count as words; at least one letter), anywhere in a paragraph.
CAPITAL_RUN = re.compile(r"(?<![\w’'])[A-Z0-9][A-Z0-9’'\-]*[A-Z0-9](?:[ ,;:.]+[A-Z0-9][A-Z0-9’'\-]*[A-Z0-9])+(?![\w’'])")
# A sentence boundary, as the kit's splitter finds one (a capital after terminal punctuation and white space).
SENTENCE = re.compile(r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''')

# ───── The recount (O73): its own reading of the raw files ─────
RAW_CHAPTER = re.compile(r'(?m)^[ \t]*CHAPTER ([IVXL]+)[ \t]*$')
RAW_ATTACHED_MARKER = re.compile(r'(?<=\S)\[(\d+)\]')
RAW_PARAGRAPH_BREAK = re.compile(r'\n[ \t]*\n')
# Where each part of the tale ends: the first line after its last chapter that is not the tale's.
RAW_TALE_END = {66057: 'APPENDIX I\n', 67111: 'Transcriber’s Notes.', 75852: 'Transcriber’s Notes\n\n\n',
                77408: 'Transcriber’s Notes\n\n\n'}
RAW_DIARY = ('As the autumn season approaches', '[1] This diary seems')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def flat(t):
    return ' '.join(t.split())


def compact(t):
    return ''.join(t.split())


def raw_text(n, digest):
    data = (BASE / f'data/raw/pg{n}.txt').read_bytes()
    require(sha(data) == digest, f'pg{n}: raw SHA-256 differs')
    return data.decode('utf-8').replace('\r\n', '\n')


def raw_paragraphs(t):
    return [p for p in RAW_PARAGRAPH_BREAK.split(t) if p.strip()]


def raw_recount():
    """{unit id: [paragraph, ...]}, each paragraph flattened, read from the raw files by this function's own rules:
    a chapter runs from its CHAPTER line, past the heading paragraphs (no lower-case letter, or wholly in
    parentheses), to its notes, which begin at the last paragraph opening with the chapter's first attached marker;
    a paragraph opening "[n] " inside the text is a note; markers attached to a word, rows of asterisks, the
    producer's ♦ and the lines that open with it are removed. The diary runs from its first sentence to its notes;
    every square bracket and brace is removed, and a year set off by commas, and it divides at each part's opening
    words."""
    out = {}
    for n, name, _, digest in SOURCES:
        t = raw_text(n, digest)
        if name == 'diary':
            a, b = t.index(RAW_DIARY[0]), t.index(RAW_DIARY[1])
            body = re.sub(r'\s*\[[^\[\]]*\](?=[,.;:!?])', '', t[a:b])  # with the space before, where punctuation follows
            body = re.sub(r', \d{4}(?=, )', '', re.sub(r'\[[^\[\]]*\]', '', body).replace('{', ''))
            starts = [body.index(DIARY_UNITS[u][1]) for u in FILE_UNITS[name]] + [len(body)]
            for k, u in enumerate(FILE_UNITS[name]):
                out[u] = [flat(p) for p in raw_paragraphs(body[starts[k]:starts[k + 1]])]
            continue
        heads = list(RAW_CHAPTER.finditer(t))
        stop = t.index(RAW_TALE_END[n], heads[-1].end())
        require(len(heads) == len(FILE_UNITS[name]), f'pg{n}: {len(heads)} CHAPTER lines')
        for k, u in enumerate(FILE_UNITS[name]):
            require(heads[k][1] == GENJI_UNITS[u][1], f'{u}: CHAPTER {heads[k][1]} where {GENJI_UNITS[u][1]} belongs')
            seg = t[heads[k].end():heads[k + 1].start() if k + 1 < len(heads) else stop]
            first = RAW_ATTACHED_MARKER.search(seg)[1]
            notes = [m.start() for m in re.finditer(r'(?m)^[ \t]*\[' + first + r'\]', seg)][-1]
            paras = raw_paragraphs(seg[:notes])
            while paras and (not any(c.islower() for c in paras[0]) or re.fullmatch(r'\s*\(.*\)\s*', paras[0])):
                paras.pop(0)
            kept = []
            for p in paras:
                if re.match(r'\s*\[\d+\] ', p) or re.fullmatch(r'\s*(?:\*\s*)+', p) or p.lstrip().startswith('♦ “'):
                    continue
                kept.append(flat(re.sub(r'\[\d+\]', '', p).replace('♦', '')))
            if k + 1 < len(heads):  # the next chapter's volume heading, if any, printed before its CHAPTER line
                while kept and not any(c.islower() for c in kept[-1]):
                    kept.pop()
            out[u] = kept
    return out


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


def expected_title(uid):
    if uid in GENJI_UNITS:
        return f'{W_GENJI}, Chapter {int(uid[-2:])}: {GENJI_UNITS[uid][2]}'
    return f'{W_DIARY}, {DIARY_UNITS[uid][0]}'


def expected_locator(uid):
    if uid in GENJI_UNITS:
        part, numeral, title, _ = GENJI_UNITS[uid]
        return f'{W_GENJI} ({DATE_LABEL}), Chapter {int(uid[-2:])}: {title} (Waley, {part}, chapter {numeral})'
    return f'{W_DIARY} ({DATE_LABEL}), {DIARY_UNITS[uid][0]}'


def third_statement_check(uid, text, record):
    """The literals above, which the build never reads: paragraphs, short paragraphs, shapes, capitals, headings."""
    paras = text.split('\n\n')
    for p in paras:
        for kind, shape in NOT_HERS.items():
            require(shape.search(p) is None, f'{uid}: a kept paragraph has the shape of a {kind}: {p[:80]!r}')
        letters = sum(c.isalpha() for c in p)
        require(letters < 3 or any(c.islower() for c in p), f'{uid}: a paragraph in capitals, as a heading: {p[:80]!r}')
    runs = [m.group() for m in CAPITAL_RUN.finditer(text) if any(c.isalpha() for c in m.group())]
    require(runs == CAPITAL_RUNS.get(uid, []), f'{uid}: words in capitals {runs[:3]!r} differ from the third statement')
    short = [p for p in paras if len(p.split()) <= SHORT_WORDS]
    require(short == SHORT_PARAGRAPHS.get(uid, []), f'{uid}: short paragraphs {short[:3]!r} differ from the third '
                                                    f'statement {SHORT_PARAGRAPHS.get(uid, [])[:3]!r}')
    require(len(paras) == PARAGRAPHS[uid], f'{uid}: {len(paras)} paragraphs, not the {PARAGRAPHS[uid]} the third '
                                           f'statement pins')
    require(record['paragraphs'] == PARAGRAPHS[uid], f'{uid}: the strip report counts {record["paragraphs"]} paragraphs')
    require(record['title'] == expected_title(uid), f'{uid}: title {record["title"]!r}')
    require(record['locator'] == expected_locator(uid), f'{uid}: locator {record["locator"]!r}')
    if uid in GENJI_UNITS:
        printed = GENJI_UNITS[uid][3]
        require(tuple(re.sub(r'\[\d+\]', '', h) for h in record['headings']) == printed[:len(record['headings'])]
                and len(record['headings']) == len(printed), f'{uid}: printed headings {record["headings"]}')
        for p in paras:
            for h in printed:
                require(flat(p) != h, f'{uid}: a heading kept as a paragraph: {h!r}')
    else:
        require(record['headings'] == (['II', 'THE DIARY OF MURASAKI SHIKIBU[1]'] if uid == 'ms-diary-1' else []),
                f'{uid}: printed headings {record["headings"]}')
        require(paras[0].startswith(DIARY_UNITS[uid][1]), f'{uid}: does not open with {DIARY_UNITS[uid][1]!r}')


def recount_check(uid, text, recount):
    """O73: the build's text against the recount's, paragraph by paragraph, white space made single (a word joined or
    split is a difference; verifier round 2, E1)."""
    paras = text.split('\n\n')
    theirs = recount[uid]
    require(len(paras) == len(theirs), f'{uid}: {len(paras)} paragraphs, the recount {len(theirs)}')
    require(' '.join(text.split()[:8]) == ' '.join(' '.join(theirs).split()[:8]), f'{uid}: first eight words differ '
                                                                                 f'from the recount')
    require(' '.join(text.split()[-8:]) == ' '.join(' '.join(theirs).split()[-8:]), f'{uid}: last eight words differ '
                                                                                   f'from the recount')
    for k, (mine, other) in enumerate(zip(paras, theirs), 1):
        require(flat(mine) == flat(other), f'{uid}: paragraph {k} differs from the recount: {mine[:60]!r} / '
                                                 f'{other[:60]!r}')


def build(maximum, config, manifest, strip, check=True):
    """[chunk], [cut], [split unit], [paragraph-end abbreviation], clean hashes, units seen."""
    abbreviations = frozenset(config['abbreviations'])
    provenance = manifest['source_provenance']
    dates = {r['unit_id']: r for r in manifest['chronology']['units']}
    protected = Protected()
    recount = raw_recount() if check else None
    chunks, cuts, split_units, seen, clean_hashes, paragraph_end = [], [], [], [], {}, []
    for (n, name, translator, digest), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(prov['gutenberg_number'] == n and prov['sha256'] == digest == sr['source_sha256'], f'{name}: pins')
        require(sr['clean_sha256'] == sha(raw), f'{name}: clean hash differs from the strip report')
        require(sr['translator'] == translator, f'{name}: translator differs from the strip report')
        units = list(parse_units(raw.decode('utf-8')))
        meta = {u['unit_id']: u for u in sr['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in sr['units']] == FILE_UNITS[name],
                f'{name}: unit order or count')
        for uid, label, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(label == u['title'] == expected_title(uid), f'{uid}: unit label')
            require(u['date'] == dating['date'] == DATE and dating['date_precision'] == PRECISION
                    and dating['basis'] == u['basis'] == BASIS,
                    f'{uid}: date differs among the strip report, the Manifest and this file')
            require(dating['date_label'] == DATE_LABEL == u['date_label'],
                    f'{uid}: the Manifest\'s date_label differs from this file\'s literal {DATE_LABEL!r}')
            work = W_GENJI if uid in GENJI_UNITS else W_DIARY
            require(u['work'] == work, f'{uid}: work')
            pieces = split_section(text, maximum, abbreviations, initials=True, protected=protected)
            title_check(uid, text, pieces, protected, maximum, abbreviations, initials=True)
            if check:
                third_statement_check(uid, text, u)
                recount_check(uid, text, recount)
            require(flat(text) == flat(' '.join(pieces)), f'{uid}: text changed')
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
                        kind = 'semicolon' if piece[-1] == ';' else 'sentence'
                        cuts.append(dict(chunk_id=cid, unit_id=uid, kind=kind,
                                         left=piece.split()[-12:], right=pieces[i + 1].split()[:12]))
                        end_check([(cid, piece), ('next', pieces[i + 1])], END_ABBREVIATIONS, initials=True)
                    elif abbreviation_candidate(piece.split()[-1]) in END_ABBREVIATIONS:
                        paragraph_end.append(dict(chunk_id=cid, last_token=piece.split()[-1]))
                    offset += len(gap)
                count = words(piece)
                require(0 < count <= maximum, f'{cid}: word count {count}')
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work,
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=u['locator'], text=piece, word_count=count,
                                   title=label, date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=translator, source=n,
                                   source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == UNITS and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    return chunks, cuts, split_units, paragraph_end, clean_hashes, seen


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'murasaki_shikibu' and manifest['author'] == 'Murasaki Shikibu',
            'Manifest figure or author mismatch')
    require(manifest['genre'] == GENRE, 'Manifest genre differs from this file')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    require(END_ABBREVIATIONS <= frozenset(config['abbreviations']), 'Required abbreviation protection missing')
    require([r['unit_id'] for r in manifest['chronology']['units']] == UNITS, 'Chronology order')
    chunks, cuts, split_units, paragraph_end, clean_hashes, seen = build(maximum, config, manifest, strip)
    per_work = {}
    for work in dict.fromkeys(c['work'] for c in chunks):
        subset = [c for c in chunks if c['work'] == work]
        per_work[work] = dict(chunk_count=len(subset), units=len({c['book'] for c in subset}),
                              words=sum(c['word_count'] for c in subset), word_counts=word_stats(subset))
    # No chunk may be a heading on its own: every stripped heading, and each of its lines.
    headings = {flat(p) for r in strip.values() for u in r['units'] for h in u['headings']
                for p in [h, *h.split('\n')] if p.strip()}
    heading_only = [c['chunk_id'] for c in chunks if flat(c['text']) in headings]
    require(not heading_only, f'Heading-only chunks: {heading_only}')

    payload, digest = serialise(chunks)
    stats = word_stats(chunks)
    kinds = Counter(c['kind'] for c in cuts)
    report = dict(schema_version=1, total_chunks=len(chunks), unit_count=len(seen), word_counts=stats,
                  p90_method='nearest rank', split_units=split_units, chunks_sha256=digest, clean_sha256=clean_hashes,
                  config_sha256=sha(config_bytes), manifest_sha256=sha(manifest_bytes), per_work=per_work,
                  per_unit=dict(Counter(c['book'] for c in chunks)), protected={}, title_check_passed=True,
                  third_statement_passed=True, recount_passed=True, nonparagraph_splits=cuts,
                  split_counts={'sentence': kinds['sentence'], 'semicolon': kinds['semicolon']},
                  end_check_passed=True, paragraph_end_abbreviations=paragraph_end, heading_only_chunks=heading_only,
                  largest_chunks=[dict(chunk_id=c['chunk_id'], locator=c['locator'], word_count=c['word_count'])
                                  for c in sorted(chunks, key=lambda c: (-c['word_count'], c['chunk_id']))[:10]])
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; units {len(seen)}; words min/median/p90/max: '
          f'{stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per work: { {w: (v["units"], v["chunk_count"], v["words"]) for w, v in per_work.items()} }')
    print(f'Nonparagraph splits: {report["split_counts"]}; paragraph ends on an abbreviation: {len(paragraph_end)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
