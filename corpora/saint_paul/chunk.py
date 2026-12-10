"""Chunk the seven verified letters from repository root, without model calls."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import end_check, serialise, split_section, word_stats, words  # noqa: E402

BASE = Path('corpora/saint_paul')
# (unit id, label, Gutenberg number), in the New Testament's order
LETTERS = [('romans', 'Romans', 8045), ('1-corinthians', '1 Corinthians', 8046),
           ('2-corinthians', '2 Corinthians', 8047), ('galatians', 'Galatians', 8048),
           ('philippians', 'Philippians', 8050), ('1-thessalonians', '1 Thessalonians', 8052),
           ('philemon', 'Philemon', 8057)]
END_ABBREVIATIONS = frozenset(('Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g'))
SEP = '\n\n'  # verses are paragraphs: one blank line between them
UNIT = re.compile(r'\[\[unit ([a-z0-9-]+) \| ([^\n]+)\]\]')
VERSE = re.compile(r'\[\[verse (\d+):(\d+)\]\] (.+)')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verses(clean, unit_id, label):
    """[(chapter, verse, text)] from one clean letter, references consecutive from 1:1."""
    paragraphs = clean.rstrip('\n').split('\n\n')
    head = UNIT.fullmatch(paragraphs[0])
    require(head and (head[1], head[2]) == (unit_id, label), f'Unit heading {unit_id}')
    out = []
    for p in paragraphs[1:]:
        m = VERSE.fullmatch(p)
        require(m and '[[' not in m[3], f'Invalid verse paragraph in {unit_id}: {p[:40]!r}')
        c, v = int(m[1]), int(m[2])
        ok = (c, v) == (1, 1) if not out else (c, v) in ((out[-1][0], out[-1][1] + 1), (out[-1][0] + 1, 1))
        require(ok, f'Verse sequence {unit_id}: {c}:{v}')
        out.append((c, v, m[3]))
    return out


def locator(label, first, last):
    (c1, v1), (c2, v2) = first, last
    if label == 'Philemon':
        return f'Philemon {v1}' + (f'–{v2}' if v2 != v1 else '')
    if (c1, v1) == (c2, v2):
        return f'{label} {c1}:{v1}'
    if c1 == c2:
        return f'{label} {c1}:{v1}–{v2}'
    return f'{label} {c1}:{v1}–{c2}:{v2}'


def cross_verse_parens(plain, starts, ends):
    """Parenthesised spans of `plain` that run across a verse boundary: [(open, close, first verse index, last)]."""
    out = []; stack = []
    for k, ch in enumerate(plain):
        if ch == '(':
            stack.append(k)
        elif ch == ')':
            require(stack, f'Unmatched ) at {k}')
            a = stack.pop()
            i = max(j for j, s in enumerate(starts) if s <= a)
            j = max(j for j, s in enumerate(starts) if s <= k)
            if i != j:
                out.append((a, k + 1, i, j))
    require(not stack, 'Unmatched (')
    return out


def main():
    config = json.loads((BASE / 'chunking.json').read_text(encoding='utf-8'))
    manifest = json.loads((BASE / 'manifest.json').read_text(encoding='utf-8'))
    if config['unit'] != 'letter' or config['max_words'] != 340 or not config['initials']:
        raise ValueError('Chunking config differs from approved design')
    pins = {p['gutenberg_number']: p['sha256'] for p in manifest['source_provenance']}
    translator = manifest['translation_edition']['translator']
    chunks = []; counts = Counter(); split_units = []; clean_sha = {}
    boundary_failures = []; locator_checks = 0; paren_hits = []; paren_spans = []; exempt = []; cuts = []
    for unit_id, label, number in LETTERS:
        raw = (BASE / f'data/clean/{unit_id}.txt').read_bytes(); clean_sha[unit_id] = hashlib.sha256(raw).hexdigest()
        vs = verses(raw.decode('utf-8'), unit_id, label)
        refs = [(c, v) for c, v, _ in vs]
        starts = []; offset = 0
        for _, _, t in vs:
            starts.append(offset); offset += len(t) + len(SEP)
        plain = SEP.join(t for _, _, t in vs)
        verse_ends = {s + len(t) for s, (_, _, t) in zip(starts, vs)}
        pieces = split_section(plain, config['max_words'], frozenset(config['abbreviations']), initials=True)
        ids = [f'sp-{unit_id}-{i:03d}' for i in range(1, len(pieces) + 1)]
        require(' '.join(plain.split()) == ' '.join(' '.join(pieces).split()), f'Text changed {unit_id}')
        if len(pieces) > 1:
            split_units.append(dict(unit=unit_id, parts=len(pieces)))
        # Acceptance (i): every chunk boundary falls at a verse end.
        spans = []; offset = 0
        for cid, piece in zip(ids, pieces):
            a = plain.index(piece, offset); b = a + len(piece)
            require(not plain[offset:a].strip(), f'Unconsumed text before {cid}')
            if a not in starts or b not in verse_ends:
                boundary_failures.append(dict(chunk_id=cid, starts_at_verse=a in starts, ends_at_verse_end=b in verse_ends,
                                              last_12=piece.split()[-12:]))
            spans.append((cid, a, b, piece)); offset = b
        require(not plain[offset:].strip(), f'Unconsumed text {unit_id}')
        if boundary_failures:
            raise ValueError(f'Acceptance (i) failed: chunk boundaries not at a verse end: {boundary_failures[:5]} '
                             f'({len(boundary_failures)} in all)')
        # The kit's end check applies to sentence and semicolon cuts, pairwise; a cut at a verse
        # (paragraph) end is exempt and recorded, since its last token may be the pronoun "I." (O4).
        for (cid, _, b, piece), (nid, a, _, nxt) in zip(spans, spans[1:]):
            row = dict(chunk_id=cid, last_token=piece.split()[-1], left=piece.split()[-12:], right=nxt.split()[:12])
            if '\n\n' in plain[b:a]:
                exempt.append(row | dict(kind='paragraph'))
            else:
                end_check([(cid, piece), ('next', nxt)], END_ABBREVIATIONS, initials=True)
                require(piece[-1] in '.!?;', f'Unexpected split {cid}')
                cuts.append(row | dict(kind='semicolon' if piece[-1] == ';' else 'sentence'))
        # Acceptance (ii): the locator, recomputed from the chunk's own text, agrees.
        cursor = 0
        for cid, a, b, piece in spans:
            j = cursor + 1
            while j <= len(vs) and SEP.join(t for _, _, t in vs[cursor:j]) != piece:
                j += 1
            require(j <= len(vs), f'Acceptance (ii): {cid} text is not a run of whole verses')
            by_text = locator(label, refs[cursor], refs[j - 1])
            first = max(k for k, s in enumerate(starts) if s <= a); last = max(k for k, s in enumerate(starts) if s < b)
            by_offset = locator(label, refs[first], refs[last])
            require(by_text == by_offset, f'Acceptance (ii): {cid} {by_text} != {by_offset}')
            locator_checks += 1; cursor = j
            chunks.append(dict(schema_version=1, chunk_id=cid, figure_id=manifest['figure_id'], work=label, book=unit_id,
                               section=None, part=None, parts_total=1, locator=by_text, text=piece, word_count=words(piece),
                               period=manifest['period'], genre=manifest['genre'], translator=translator, speakers=None,
                               source=number, source_sha256=pins[number]))
            counts[unit_id] += 1
        require(cursor == len(vs), f'Acceptance (ii): verses left over in {unit_id}')
        # Acceptance (iii), report only: chunk boundaries inside a parenthesis that runs across verses.
        for a, b, i, j in cross_verse_parens(plain, starts, verse_ends):
            span = dict(letter=label, from_verse=locator(label, refs[i], refs[i]), to_verse=locator(label, refs[j], refs[j]),
                        words=words(plain[a:b]))
            paren_spans.append(span)
            for (cid, _, end, _), (nid, _, _, _) in zip(spans, spans[1:]):
                if a < end < b:
                    paren_hits.append(span | dict(chunk_ends=cid, next_chunk=nid))
    if len({c['chunk_id'] for c in chunks}) != len(chunks) or any(c['word_count'] > config['max_words'] for c in chunks):
        raise ValueError('Chunk IDs or word ceiling')
    payload, sha = serialise(chunks); stats = word_stats(chunks)
    report = dict(schema_version=1, total_chunks=len(chunks), unit_count=len(counts), word_counts=stats, p90_method='nearest rank',
                  split_units=split_units, chunks_sha256=sha,
                  paragraph_cuts=len(exempt), paragraph_cut_exemptions=exempt,
                  nonparagraph_splits=cuts, split_counts={k: sum(c['kind'] == k for c in cuts) for k in ('sentence', 'semicolon')}, clean_sha256=clean_sha,
                  config_sha256=hashlib.sha256((BASE / 'chunking.json').read_bytes()).hexdigest(),
                  per_work={label: counts[u] for u, label, _ in LETTERS}, per_unit=dict(counts),
                  acceptance=dict(boundaries_at_verse_end=dict(passed=True, failures=boundary_failures),
                                  locators_recomputed=dict(passed=True, checked=locator_checks),
                                  cross_verse_parentheses=paren_spans, boundaries_inside_cross_verse_parentheses=paren_hits))
    (BASE / 'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE / 'data/chunk_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; words min/median/p90/max: {stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per unit: {dict(counts)}')
    print(f'chunks.jsonl SHA-256: {sha}')
    print(f'Cuts: paragraph {len(exempt)} (end check exempt; last token "I.": {[e["chunk_id"] for e in exempt if e["last_token"] == "I."]}); sentence/semicolon {len(cuts)}')
    print(f'(i) boundaries at verse ends: all {len(chunks)} chunks; (ii) locators recomputed and agreeing: {locator_checks}')
    print(f'(iii) cross-verse parentheses: {len(paren_spans)}; chunk boundaries inside one: {len(paren_hits)} {paren_hits}')


if __name__ == '__main__':
    main()
