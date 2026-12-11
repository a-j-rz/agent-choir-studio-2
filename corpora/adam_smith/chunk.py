"""Chunk the verified clean Smith texts from repository root; no model calls."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import abbreviation_candidate, end_check, serialise, split_section, word_stats, words  # noqa: E402

BASE = Path('corpora/adam_smith')
SOURCES = ((3300, 'wealth'), (58559, 'essays'))
# Independent of configuration: Hume's list and the hazards audited in Smith's kept text.
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect'))
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
TOTAL_UNITS = 131


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def parse_units(clean):
    """[(unit id, title, text)] from one clean file: a unit line, then its paragraphs."""
    marks = list(MARKER.finditer(clean))
    require(marks and marks[0].start() == 0, 'Clean file does not open with a unit')
    out = []
    for i, m in enumerate(marks):
        stop = marks[i + 1].start() if i + 1 < len(marks) else len(clean)
        text = clean[m.end():stop].rstrip('\n')
        require(text and '[[' not in text, f'{m[1]}: empty unit or stray marker')
        out.append((m[1], m[2], text))
    return out


def main():
    config_bytes = (BASE / 'chunking.json').read_bytes()
    config = json.loads(config_bytes)
    manifest_bytes = (BASE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    strip = json.loads((BASE / 'data/strip_report.json').read_bytes())
    require(manifest['figure_id'] == 'adam_smith', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, _ in SOURCES], 'Provenance order')
    dates = {r['unit_id']: r for r in manifest['chronology']['units']}
    chunks, cuts, split_units, paragraph_end_abbreviations = [], [], [], []
    clean_hashes, per_work, unit_counts, seen = {}, {}, Counter(), []
    for (n, name), prov in zip(SOURCES, provenance):
        raw = (BASE / f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name] = sha(raw)
        report = strip[name]
        require(report['source_sha256'] == prov['sha256'] and report['clean_sha256'] == sha(raw), f'{name}: hash mismatch')
        units = parse_units(raw.decode('utf-8'))
        meta = {u['unit_id']: u for u in report['units']}
        require([u[0] for u in units] == [u['unit_id'] for u in report['units']], f'{name}: unit order')
        for uid, title, text in units:
            seen.append(uid)
            u, dating = meta[uid], dates[uid]
            require(title == u['title'] and dating['date'] == u['date'] and dating['date_precision'] == 'year',
                    f'{uid}: title or date differs from the strip report and Manifest')
            require(u['locator'].endswith(title) or uid in ('tms-advertisement', 'considerations'), f'{uid}: locator')
            pieces = split_section(text, maximum, abbreviations, initials=True)
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            ids = [f'as-{uid}-{i:03d}' for i in range(1, len(pieces) + 1)]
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
                chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=u['work'],
                                   book=uid, section=None, part=None if len(pieces) == 1 else i + 1,
                                   parts_total=len(pieces), locator=u['locator'], text=piece, word_count=count,
                                   title=title, date=dating['date'], date_precision=dating['date_precision'],
                                   date_label=dating['date_label'], occasion=None, period=dating['date_label'],
                                   genre=u['genre'], translator=None, source=n, source_sha256=prov['sha256']))
                unit_counts[uid] += 1
            require(offset == len(text), f'{uid}: incomplete consumption')
    require(seen == [r['unit_id'] for r in manifest['chronology']['units']] and len(seen) == TOTAL_UNITS, 'Total unit count/order')
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk ID')
    for work in dict.fromkeys(c['work'] for c in chunks):
        subset = [c for c in chunks if c['work'] == work]
        per_work[work] = dict(chunk_count=len(subset), words=sum(c['word_count'] for c in subset), word_counts=word_stats(subset))
    # No chunk may be a heading on its own: every stripped heading, and each of its lines.
    headings = {' '.join(p.split()) for r in strip.values() for u in r['units'] for h in u['headings']
                for p in [h, *re.split(r'\n[ \t]*\n', h)] if p.strip()}
    heading_only = [c['chunk_id'] for c in chunks if ' '.join(c['text'].split()) in headings]
    require(not heading_only, f'Heading-only chunks: {heading_only}')
    payload, digest = serialise(chunks)
    stats = word_stats(chunks)
    kinds = Counter(c['kind'] for c in cuts)
    report = dict(schema_version=1, total_chunks=len(chunks), unit_count=len(seen), word_counts=stats, p90_method='nearest rank',
                  split_units=split_units, chunks_sha256=digest, clean_sha256=clean_hashes, config_sha256=sha(config_bytes),
                  manifest_sha256=sha(manifest_bytes), per_work=per_work, per_unit=dict(unit_counts),
                  nonparagraph_splits=cuts, split_counts={'sentence': kinds['sentence'], 'semicolon': kinds['semicolon']},
                  end_check_passed=True, paragraph_end_abbreviations=paragraph_end_abbreviations, heading_only_chunks=heading_only,
                  largest_chunks=[dict(chunk_id=c['chunk_id'], locator=c['locator'], word_count=c['word_count'])
                                  for c in sorted(chunks, key=lambda c: (-c['word_count'], c['chunk_id']))[:10]])
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; units {len(seen)}; words min/median/p90/max: '
          f'{stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per work: { {w: (v["chunk_count"], v["words"]) for w, v in per_work.items()} }')
    print(f'Nonparagraph splits: {report["split_counts"]}; paragraph ends on an abbreviation: {len(paragraph_end_abbreviations)}')
    print(f'chunks.jsonl SHA-256: {digest}')


if __name__ == '__main__':
    main()
