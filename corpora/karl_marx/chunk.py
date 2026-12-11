"""Chunk the verified clean Marx texts. Run from the repository root, after acquire.py:

    python corpora/karl_marx/chunk.py

Reads data/clean/*.txt, data/strip_report.json, chunking.json and manifest.json; writes
data/chunks.jsonl and data/chunk_report.json. No model calls.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.chunker import abbreviation_candidate, end_check, serialise, split_section, word_stats, words

BASE = Path('corpora/karl_marx')
# (Gutenberg number, clean file, translator, genre), in Manifest order.
SOURCES = ((61, 'manifesto', 'Samuel Moore, revised by Friedrich Engels (1888)', 'Political manifesto'),
           (1346, 'brumaire', 'Daniel De Leon (1897)', 'Political history'),
           (46423, 'critique', 'N. I. Stone (1904)', 'Political economy'))
# Independent of configuration: every audited abbreviation hazard, and Kautsky's "(?)", which must
# never end a chunk that is not its unit's last.
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e',
    'e.g', 'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv',
    'ed', 'ch', 'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Chap', 'g', 'a', 'b',
    'd'))
QUERY_MARK = '(?)'

M = 'Manifesto of the Communist Party'
B = 'The Eighteenth Brumaire of Louis Bonaparte'
C = 'A Contribution to the Critique of Political Economy'
I = 'Introduction to the Critique of Political Economy'
M_LOC, B_LOC = f'{M} (1848, with Engels)', f'{B} (1852)'
C_LOC, I_LOC = f'{C} (1859)', f'{I} (1857; unpublished in his life)'
# unit_id: (work, title, locator), in clean-file order. Kept here, apart from acquire.py, so the
# strip report and the Manifest's chronology are checked against a third statement.
UNITS = {
    'manifesto-preamble': (M, 'Preamble', f'{M_LOC}, Preamble'),
    **{f'manifesto-{c}': (M, t, f'{M_LOC}, {t}') for c, t in [
        ('s1', 'Sect. I'), ('s2', 'Sect. II'), ('s3-1a', 'Sect. III, 1. A.'), ('s3-1b', 'Sect. III, 1. B.'),
        ('s3-1c', 'Sect. III, 1. C.'), ('s3-2', 'Sect. III, 2.'), ('s3-3', 'Sect. III, 3.'), ('s4', 'Sect. IV')]},
    **{f'brumaire-s{i}': (B, f'Sect. {r}', f'{B_LOC}, Sect. {r}')
       for i, r in enumerate(['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'], start=1)},
    'critique-preface': (C, 'Preface', f'{C_LOC}, Preface'),
    **{f'critique-{c}': (C, t, f'{C_LOC}, {t}') for c, t in [
        ('ch1', 'Ch. I'), ('ch1-a', 'Ch. I, §A'), ('ch2', 'Ch. II'), ('ch2-1', 'Ch. II, §1'),
        ('ch2-b', 'Ch. II, §B'), ('ch2-2', 'Ch. II, §2'), ('ch2-2a', 'Ch. II, §2a'),
        ('ch2-2b', 'Ch. II, §2b'), ('ch2-2c', 'Ch. II, §2c'), ('ch2-3', 'Ch. II, §3'),
        ('ch2-3a', 'Ch. II, §3a'), ('ch2-3b', 'Ch. II, §3b'), ('ch2-3c', 'Ch. II, §3c'),
        ('ch2-4', 'Ch. II, §4'), ('ch2-c', 'Ch. II, §C')]},
    **{f'critique-intro-{i}': (I, f'§{i}', f'{I_LOC}, §{i}') for i in range(1, 5)},
}
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
# A locator's first parenthesised year: (1848, with Engels), (1852), (1857; unpublished ...).
LOCATOR_YEAR = re.compile(r'\((\d{4})\b')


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


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest = json.loads((BASE / 'manifest.json').read_bytes())
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'karl_marx', 'Manifest figure mismatch')
    require(config['initials'] is True, 'Initials protection required')
    maximum = config['max_words']
    require(type(maximum) is int and maximum > 0, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, *_ in SOURCES], 'Provenance order')
    chronology = manifest['chronology']['units']
    require([r['unit_id'] for r in chronology] == list(UNITS), 'Chronology order')
    dates = {r['unit_id']: r for r in chronology}

    chunks, cuts, split_units, seen = [], [], [], []
    clean_hashes, per_work, paragraph_end_abbreviations = {}, {}, []
    for (n, name, translator, genre), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        sr = strip[name]
        require(sr['source_sha256'] == prov['sha256'] and sr['clean_sha256'] == sha(raw),
                f'{name}: clean or pinned hash mismatch')
        require(sr['translator'] == translator, f'{name}: translator differs from the strip report')
        units = list(parse_units(raw.decode('utf-8')))
        mine = [k for k in UNITS if k.startswith(name + '-')]
        require([u[0] for u in units] == mine, f'{name}: unit order or count')
        require([(u['unit_id'], u['locator'], u['date']) for u in sr['units']] ==
                [(k, UNITS[k][2], dates[k]['date']) for k in mine], f'{name}: strip report units differ')
        first = len(chunks)
        for uid, label, text in units:
            seen.append(uid)
            work, title, locator = UNITS[uid]
            dating = dates[uid]
            require(label == title, f'{uid}: unit label')
            require(LOCATOR_YEAR.search(locator)[1] == dating['date'] and dating['date_precision'] == 'year',
                    f'{uid}: date differs from locator')
            pieces = split_section(text, maximum, abbreviations, initials=True)
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            ids = [f'km-{uid}-{i:03d}' for i in range(1, len(pieces) + 1)]
            if len(pieces) > 1:
                split_units.append(dict(unit_id=uid, parts=len(pieces)))
            offset = 0
            for i, piece in enumerate(pieces):
                cid = ids[i]
                require(text.startswith(piece, offset), f'{cid}: source offset mismatch')
                offset += len(piece)
                if i + 1 < len(pieces):
                    gap = re.match(r'\s+', text[offset:])
                    require(gap is not None, f'{cid}: missing split whitespace')
                    gap = gap[0]
                    # Kautsky's "(?)" is never a chunk end, at a paragraph break or not.
                    require(piece.split()[-1] != QUERY_MARK, f'{cid}: ends on (?)')
                    if '\n\n' not in gap:
                        require(piece[-1] in '.!?;', f'{cid}: invalid split')
                        cuts.append(dict(chunk_id=cid, unit_id=uid,
                                         kind='semicolon' if piece[-1] == ';' else 'sentence',
                                         left=piece.split()[-12:], right=pieces[i + 1].split()[:12]))
                        end_check([(cid, piece), ('next', pieces[i + 1])], END_ABBREVIATIONS | {QUERY_MARK},
                                  initials=True)
                    elif abbreviation_candidate(piece.split()[-1]) in END_ABBREVIATIONS:
                        paragraph_end_abbreviations.append(dict(chunk_id=cid, unit_id=uid,
                                                                last_token=piece.split()[-1]))
                    offset += len(gap)
                count = words(piece)
                require(0 < count <= maximum, f'{cid}: word count {count}')
                chunks.append(dict(
                    schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=work, book=uid,
                    section=None, part=None if len(pieces) == 1 else i + 1, parts_total=len(pieces),
                    locator=locator, text=piece, word_count=count, title=title, date=dating['date'],
                    date_precision=dating['date_precision'], date_label=dating['date_label'],
                    occasion=None, period=dating['date_label'], genre=genre, translator=translator,
                    source=n, source_sha256=prov['sha256']))
            require(offset == len(text), f'{uid}: incomplete consumption')
        subset = chunks[first:]
        per_work[name] = dict(chunk_count=len(subset), words=sum(c['word_count'] for c in subset),
                              word_counts=word_stats(subset))
    require(seen == list(UNITS) and len(seen) == 36, 'Total unit count or order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    headings = {' '.join(h['text'].split()) for v in strip.values() for h in v['headings']}
    heading_only = [c['chunk_id'] for c in chunks if ' '.join(c['text'].split()) in headings]
    require(not heading_only, f'Heading-only chunks: {heading_only}')

    payload, digest = serialise(chunks)
    stats = word_stats(chunks)
    kinds = Counter(c['kind'] for c in cuts)
    largest = [dict(chunk_id=c['chunk_id'], locator=c['locator'], word_count=c['word_count'])
               for c in sorted(chunks, key=lambda c: (-c['word_count'], c['chunk_id']))[:10]]
    report = dict(schema_version=1, total_chunks=len(chunks), unit_count=len(seen), word_counts=stats,
                  p90_method='nearest rank', split_units=split_units, chunks_sha256=digest,
                  clean_sha256=clean_hashes, config_sha256=sha(config_bytes),
                  manifest_sha256=sha((BASE / 'manifest.json').read_bytes()),
                  per_unit=dict(Counter(c['book'] for c in chunks)), per_work=per_work,
                  nonparagraph_splits=cuts, split_counts=dict(sentence=kinds['sentence'],
                                                              semicolon=kinds['semicolon']),
                  end_check_passed=True, paragraph_end_abbreviations=paragraph_end_abbreviations,
                  heading_only_chunks=heading_only, largest_chunks=largest)
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes(
        (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; words min/median/p90/max: '
          f'{stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per work: { {k: (v["chunk_count"], v["words"]) for k, v in per_work.items()} }')
    print(f'Split units: {len(split_units)}; nonparagraph splits: {report["split_counts"]}')
    print(f'Paragraph ends on an abbreviation (recorded): '
          f'{[(p["chunk_id"], p["last_token"]) for p in paragraph_end_abbreviations]}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
