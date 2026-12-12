"""Chunk the verified clean Descartes texts. Run from the repository root, after acquire.py:

    python corpora/rene_descartes/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes
data/chunks.jsonl and data/chunk_report.json. No model calls.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import abbreviation_candidate, end_check, serialise, split_section, word_stats, words  # noqa: E402

BASE = Path('corpora/rene_descartes')
# (Gutenberg number, clean file, translator), in Manifest order.
SOURCES = ((59, 'discourse', 'John Veitch'), (70091, 'meditations', 'William Molyneux (1680)'),
           (4391, 'principles', 'John Veitch'))
# Independent of configuration: Smith's list. The survey's hazards in the kept text ('etc' before a
# capital in the letter and Part I; '&c.' in the Meditations, whose candidate is 'c') are on it; the
# Principles' article numerals ('I.', 'V.', 'X.', 'L.') are initials, protected by initials=True.
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect'))

DM = 'Discourse on the Method'
MED = 'Meditations on First Philosophy'
ANS = "Answers to Hobbes's Objections"
PR = 'Principles of Philosophy'
ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV']
# unit_id: (work, title, locator), in clean-file order. Kept here, apart from acquire.py, so the strip
# report and the Manifest's chronology are checked against a third statement.
UNITS = {
    'rd-discourse-note': (DM, f'{DM}, Prefatory Note', f'{DM} (1637), Prefatory Note'),
    **{f'rd-discourse-p{i}': (DM, f'{DM}, Pt. {r}', f'{DM} (1637), Pt. {r}') for i, r in enumerate(ROMAN[:6], 1)},
    **{f'rd-meditations-m{i}': (MED, f'Meditations, Med. {r}', f'Meditations (1641), Med. {r}')
       for i, r in enumerate(ROMAN[:6], 1)},
    **{f'rd-answers-o{i:02d}': (ANS, f'{ANS}, Answer to Obj. {r}', f'{ANS} (1641), Answer to Obj. {r}')
       for i, r in enumerate(ROMAN, 1)},
    'rd-answers-last': (ANS, f'{ANS}, Answer to the Last Objection', f'{ANS} (1641), Answer to the Last Objection'),
    'rd-principles-letter': (PR, f'{PR}, Letter to the French Translator', f'{PR}, Letter to the French Translator (1647)'),
    'rd-principles-dedication': (PR, f'{PR}, Dedication to the Princess Elizabeth', f'{PR} (1644), Dedication'),
    'rd-principles-p1': (PR, f'{PR}, Pt. I', f'{PR} (1644), Pt. I'),
}
TOTAL_UNITS = 32
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
LOCATOR_YEAR = re.compile(r'\((\d{4})\)')
# Principles Pt. I: each article opens with its number and title as printed, the first line of the article's
# first paragraph (acquire.py joins them with one line break).
ARTICLE = re.compile(r'(?m)^([IVXLC]+)\. \S')
ARTICLE_UNIT = 'rd-principles-p1'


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


def chunk_roman(i):
    out = ''
    for v, r in ((50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while i >= v:
            out += r
            i -= v
    return out


def recomputed_range(text, a, b):
    """G3, independent of article_locator: the article range of text[a:b] from the heading lines at or
    before a and within it, found line by line."""
    heads, pos = [], 0
    for line in text.split('\n'):
        m = re.match(r'([IVXLC]+)\. \S', line)
        if m:
            heads.append((pos, m[1]))
        pos += len(line) + 1
    at_or_before = [r for x, r in heads if x <= a]
    within = [r for x, r in heads if a < x < b]
    first = at_or_before[-1] if at_or_before else within[0]
    last = within[-1] if within else first
    return first if first == last else f'{first}–{last}'


def article_locator(locator, heads, a, b):
    """`locator, Art. X[–Y]`: X the article the chunk text[a:b] begins in, Y the last whose heading starts in it."""
    inside = [r for x, r in heads if x < b]
    require(inside, 'Chunk before the first article')
    first = [r for x, r in heads if x <= a][-1] if heads[0][0] <= a else inside[0]
    last = inside[-1]
    return f'{locator}, Art. {first}' + (f'–{last}' if last != first else '')


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'rene_descartes', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, *_ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations = {}, {}, []
    for (n, name, translator), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        require(sr['translator'] == translator, f'{name}: translator differs from the strip report')
        units = list(parse_units(raw.decode('utf-8')))
        mine = [k for k in UNITS if k in {u['unit_id'] for u in sr['units']}]
        require([u[0] for u in units] == mine, f'{name}: unit order or count')
        require([(u['unit_id'], u['title'], u['locator'], u['date'], u['basis']) for u in sr['units']] ==
                [(k, UNITS[k][1], UNITS[k][2], dates[k]['date'], dates[k]['basis']) for k in mine],
                f'{name}: strip report units differ')
        for uid, label, text in units:
            seen.append(uid)
            work, title, locator = UNITS[uid]
            dating = dates[uid]
            require(label == title, f'{uid}: unit label')
            require(LOCATOR_YEAR.search(locator)[1] == dating['date'] and dating['date_precision'] == 'year',
                    f'{uid}: date differs from locator')
            heads = [(m.start(), m[1]) for m in ARTICLE.finditer(text)] if uid == ARTICLE_UNIT else []
            pieces = split_section(text, maximum, abbreviations, initials=True)
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            if len(pieces) > 1:
                split_units.append(dict(unit_id=uid, parts=len(pieces)))
            offset = 0
            for i, piece in enumerate(pieces):
                cid = f'{uid}-{i + 1:03d}'
                require(text.startswith(piece, offset), f'{cid}: source offset mismatch')
                a = offset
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
                    # An article's number and title never end a chunk apart from its text.
                    require(not ARTICLE.match(piece.split('\n')[-1]) or uid != ARTICLE_UNIT,
                            f'{cid}: ends on an article heading')
                    offset += len(gap)
                count = words(piece)
                require(0 < count <= maximum, f'{cid}: word count {count}')
                loc = article_locator(locator, heads, a, a + len(piece)) if heads else locator
                if heads:
                    require(loc == f'{locator}, Art. {recomputed_range(text, a, a + len(piece))}',
                            f'{cid}: locator {loc!r} differs from the articles it holds')
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work,
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=loc, text=piece, word_count=count, title=title,
                                   date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=manifest['genre'], translator=translator, source=n,
                                   source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == list(UNITS) and len(seen) == TOTAL_UNITS, 'Total unit count or order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    # Every Pt. I article named by some chunk's locator, in order.
    named = []
    for c in chunks:
        if c['book'] == ARTICLE_UNIT:
            m = re.search(r'Art\. ([IVXLC]+)(?:–([IVXLC]+))?$', c['locator'])
            named.append((m[1], m[2] or m[1]))
    order = [chunk_roman(i) for i in range(1, 77)]
    spans = [(order.index(a), order.index(b)) for a, b in named]
    require(spans[0][0] == 0 and spans[-1][1] == 75 and all(a <= b for a, b in spans) and
            all(nxt[0] in (prev[1], prev[1] + 1) for prev, nxt in zip(spans, spans[1:])),
            f'Article locators do not cover I–LXXVI contiguously: {named}')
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
                  per_unit=dict(Counter(c['book'] for c in chunks)), nonparagraph_splits=cuts,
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
    print(f'Nonparagraph splits: {report["split_counts"]}; paragraph ends on an abbreviation: {len(paragraph_end_abbreviations)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
