"""Chunk the verified clean Locke texts from repository root; no model calls."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import INITIALS, abbreviation_candidate, end_check, serialise, split_section, word_stats, words  # noqa: E402

BASE = Path('corpora/john_locke')
SOURCES = ((10615, 'essay1'), (10616, 'essay2'), (7370, 'treatise'))
# Independent of configuration: Smith's list and the hazards audited in Locke's kept text.
END_ABBREVIATIONS = frozenset((
    'Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g',
    'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch',
    'chap', 'c', 'Edw', 'EDW', 'WM', 'VOL', 'Vol', 'II', 'III', 'IV', 'Geo', 'ART', 'Plin', 'Ethic', 'Mag', 'sect',
    'v.g', 'g', 'Eccl', 'Pol', 'Chap', 'Bk', 'ST', 'VI', 'i', 'ii', 'vi', 'ix', 'xx'))
MARKER = re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')
TOTAL_UNITS = 90
# The protected short paragraphs (owner, 2026-12-12): the strip report's short_paragraphs_kept (38 kept as
# printed, 2 list labels) and the 20 unnumbered run-in titles (the joined subheads).
PROTECTED_SHORT = 60


# A run-in title is the first line of its section and is never cut from it (owner, 2026-12-12). No
# split point, sentence or semicolon, lies inside a protected zone at the opening of a paragraph:
# - an Essay run-in title, bare section number or subhead (a line of `titles` that opens its
#   paragraph), through the line break that ends it ("10. And why." would otherwise split after "10.");
# - a Treatise "Sect. n." marker through the end of its section's first sentence (the marker stays
#   inline: no chunk ends on it). A first sentence longer than max_words may split only at its own
#   semicolons (owner, 2026-12-12: never cut a title or marker from its section).
# - and no split point, paragraph break included, falls at the end of, or inside, a protected short
#   paragraph (the strip report's short_paragraphs_kept and the unnumbered run-in titles, 60 in all),
#   found by its text wherever it sits, not by line structure: no chunk ends on one.
# Off only in mutation proofs.
TITLE_EXCLUSION = True
MARKER_EXCLUSION = True
LONG_FIRST_SEMICOLONS = True
SHORT_EXCLUSION = True
SECT = re.compile(r'Sec(?:t)?[.,] ?\d+\.')
SENTENCE = re.compile(r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''')


def first_sentence_end(text, m, abbreviations, initials):
    """The end of the first sentence after a "Sect. n." marker match m (after the marker's own stop)."""
    return next((b.start() for b in SENTENCE.finditer(text, m.end()) if b.start() > m.end()
                 and not abbreviation_boundary(text, b.start(), abbreviations, initials)), len(text))


def protected(text, pos, titles, markers, abbreviations, initials, maximum, semicolon=False):
    """Whether offset pos lies in a protected zone of its paragraph (see above)."""
    start = text.rfind('\n', 0, pos) + 1
    line_end = text.find('\n', pos)
    if TITLE_EXCLUSION and line_end >= 0 and text[start:line_end] in titles:
        return True
    m = SECT.match(text, start) if markers and MARKER_EXCLUSION else None
    if m is None:
        return False
    first_end = first_sentence_end(text, m, abbreviations, initials)
    if semicolon and LONG_FIRST_SEMICOLONS and words(text[start:first_end]) > maximum:
        return pos <= m.end()  # a first sentence over max_words: its own semicolons are split points
    return pos < first_end


def short_zones(text, shorts):
    """[(a, b)]: every occurrence of a protected short paragraph's text in text, found by its text
    wherever it sits, not by line structure."""
    zones = []
    for q in shorts:
        a = text.find(q)
        while a >= 0:
            zones.append((a, a + len(q)))
            a = text.find(q, a + 1)
    return zones


def in_short(text, pos, shorts):
    """Whether offset pos lies inside, or at the end of, a protected short paragraph (a split there
    would end a chunk on it or on its leading words). A split just before one is allowed."""
    if not (SHORT_EXCLUSION and shorts):
        return False
    return any(a < pos <= b for a, b in short_zones(text, shorts))


def abbreviation_boundary(text, pos, abbreviations, initials):
    """The kit's exclusion: the boundary follows a listed abbreviation or uppercase initials."""
    candidate = abbreviation_candidate(text[:pos].split()[-1])
    return candidate is not None and (candidate in abbreviations or
                                      bool(initials and INITIALS.fullmatch(candidate + '.')))


def split_titled(text, maximum, abbreviations, initials, titles, markers, shorts=frozenset()):
    """corpus_kit.chunker.split_section, step for step, except that no split point (paragraph,
    sentence or semicolon) lies in a protected zone or ends a short paragraph. With no titles, markers
    False and no shorts it is the kit's splitter; main() checks that on every unit. The fallbacks are
    the kit's: a sentence boundary, then a semicolon."""
    if words(text) <= maximum:
        return [text]
    boundaries = [match.start() for match in re.finditer(r"\n\n", text) if not in_short(text, match.start(), shorts)]
    if not boundaries:
        boundaries = [match.start() for match in SENTENCE.finditer(text)
                      if not abbreviation_boundary(text, match.start(), abbreviations, initials)
                      and not protected(text, match.start(), titles, markers, abbreviations, initials, maximum)
                      and not in_short(text, match.start(), shorts)]
    if not boundaries:
        boundaries = [match.end() for match in re.finditer(r";(?=\s)", text)
                      if not protected(text, match.end(), titles, markers, abbreviations, initials, maximum, True)
                      and not in_short(text, match.end(), shorts)]
    if not boundaries:
        raise ValueError("A sentence exceeds max_words with no semicolon; "
                         f"no permitted split boundary: {text[:40]!r}")
    midpoint = words(text) / 2
    cut = min(boundaries, key=lambda pos: (abs(words(text[:pos]) - midpoint), pos))
    return (split_titled(text[:cut].strip(), maximum, abbreviations, initials, titles, markers, shorts)
            + split_titled(text[cut:].strip(), maximum, abbreviations, initials, titles, markers, shorts))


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
    require(manifest['figure_id'] == 'john_locke', 'Manifest figure mismatch')
    require(config['unit'] == 'printed division' and config['initials'] is True, 'Chunking config differs from design')
    maximum = config['max_words']
    require(type(maximum) is int and 0 < maximum <= 340, 'Invalid max_words')
    abbreviations = frozenset(config['abbreviations'])
    require(END_ABBREVIATIONS <= abbreviations, 'Required abbreviation protection missing')
    provenance = manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance] == [n for n, _ in SOURCES], 'Provenance order')
    dates = {r['unit_id']: r for r in manifest['chronology']['units']}
    chunks, cuts, split_units, paragraph_end_abbreviations, mid_cut, long_first, short_ends = [], [], [], [], set(), set(), []
    clean_hashes, per_work, unit_counts, seen, shorts, found_short = {}, {}, Counter(), [], {}, 0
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
            require(title.split(', ', 1)[1].startswith(u['locator'].split('), ', 1)[1]), f'{uid}: locator')
            unit_titles = set(u['run_in_titles'])
            listed_short = list(u['short_paragraphs_kept']) + [t for t in u['run_in_titles'] if not re.match(r'\d+\.', t)]
            shorts[uid] = frozenset(listed_short)
            # Every protected text occurs in its unit exactly once, as protection finds it (a short paragraph
            # by its text, a run-in title as a whole line), and the number found equals the number listed:
            # a record that matches nothing, or matches twice, would protect nothing or the wrong place.
            for q in sorted(shorts[uid]):
                k = len(short_zones(text, [q]))
                require(k == 1, f'{uid}: protected short paragraph found {k} times, not once: {q!r}')
            for q in sorted(unit_titles):
                k = len(re.findall(rf'(?m)^{re.escape(q)}$', text))
                require(k == 1, f'{uid}: protected run-in title found {k} times as a line, not once: {q!r}')
            require(len(shorts[uid]) == len(listed_short) and len(unit_titles) == len(u['run_in_titles']),
                    f'{uid}: protected texts listed {len(listed_short)} + {len(u["run_in_titles"])}, '
                    f'found {len(shorts[uid])} + {len(unit_titles)} (an entry repeated)')
            found_short += len(shorts[uid])
            markers = n == 7370
            pieces = split_titled(text, maximum, abbreviations, True, unit_titles, markers, shorts[uid])
            for para in text.split('\n\n') if markers else []:
                mm = SECT.match(para)
                if mm and words(para[:first_sentence_end(para, mm, abbreviations, True)]) > maximum:
                    long_first.add(mm.group())
            # With no protected zones the local splitter is the kit's, on every unit.
            require(split_titled(text, maximum, abbreviations, True, set(), False) ==
                    split_section(text, maximum, abbreviations, initials=True), f'{uid}: local splitter differs from the kit')
            require(' '.join(text.split()) == ' '.join(' '.join(pieces).split()), f'{uid}: text changed')
            require(len(pieces) <= 999, 'Chunk ID overflow')
            ids = [f'{uid}-{i:03d}' for i in range(1, len(pieces) + 1)]
            if len(pieces) > 1:
                split_units.append(dict(unit_id=uid, parts=len(pieces)))
            offset = 0
            for i, piece in enumerate(pieces):
                cid = ids[i]
                require(text.startswith(piece, offset), f'{cid}: source offset mismatch')
                offset += len(piece)
                # No chunk may end inside, or at the end of, a protected short paragraph, found by its text.
                if any(a < offset <= b for a, b in short_zones(text, shorts[uid])):
                    short_ends.append(cid)
                if i + 1 < len(pieces):
                    gap = re.match(r'\s+', text[offset:])
                    require(gap is not None, f'{cid}: missing split whitespace')
                    gap = gap[0]
                    if '\n\n' not in gap:
                        mid_cut.add(cid)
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
    # No chunk may end on a run-in title, bare section number or joined subhead, or on its leading words,
    # whatever its last paragraph holds: each opens its section's first paragraph, its body on the next
    # line (owner, 2026-12-12), so a chunk whose last line is a title, or the start of one, has cut it
    # from its section or carries it on the wrong side.
    titles = {t for r in strip.values() for u in r['units'] for t in u['run_in_titles']}
    leading = {' '.join(t.split()[:k]) for t in titles for k in range(1, len(t.split()) + 1)}  # each title and its leading words
    bare_title_ends = [c['chunk_id'] for c in chunks if c['text'].rsplit('\n', 1)[-1].strip() in leading]
    # The Treatise: no chunk's last paragraph is a bare "Sect. n." marker; and a chunk cut inside a
    # paragraph that opens with a marker carries at least the end of that section's first sentence,
    # or, where that sentence is longer than max_words, ends at one of its semicolons.
    for c in chunks:
        last = c['text'].split('\n\n')[-1].strip()
        m = SECT.match(last) if c['source'] == 7370 else None
        if m and (not last[m.end():].strip() or (
                c['chunk_id'] in mid_cut and not re.search(r'[.!?]["\'’”)\]]*(?:\s|$)', last[m.end():])
                and not (m.group() in long_first and last.endswith(';')))):
            bare_title_ends.append(c['chunk_id'])
    report_long_first = sorted(long_first, key=lambda k: int(re.search(r'\d+', k).group()))
    require(not bare_title_ends, f'Chunks ending on a bare run-in title: {len(bare_title_ends)}: {bare_title_ends[:10]}')
    # No chunk may end on a protected short paragraph, nor inside one (short_ends, above: found by its
    # text and the chunk's end offset in its unit, wherever it sits, not by line structure).
    require(found_short == PROTECTED_SHORT, f'Protected short paragraphs found once: {found_short}, expected {PROTECTED_SHORT}')
    require(not short_ends, f'Chunks ending on a classified short paragraph: {len(short_ends)}: {short_ends[:10]}')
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
                  end_check_passed=True, bare_title_end_check_passed=True, short_paragraph_end_check_passed=True,
                  short_paragraphs_kept=sum(len(u['short_paragraphs_kept']) for r in strip.values() for u in r['units']),
                  long_first_sentences=report_long_first, paragraph_end_abbreviations=paragraph_end_abbreviations, heading_only_chunks=heading_only,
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
